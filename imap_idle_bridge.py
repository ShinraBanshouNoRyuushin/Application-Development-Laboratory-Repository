#!/usr/bin/env python3
"""Control Division — Hybrid CI Mail Bridge v1.0.0.

Zero-cooldown Windows IMAP IDLE daemon + localhost RFC 6455 WebSocket bridge
+ Dual-Icon (Window + System Tray) Control Center UI.

Hybrid Architecture:
- Desktop awake / screen-off (ES_SYSTEM_REQUIRED default):
    Gmail IMAP IDLE pushes matching GitHub Actions CI emails in <1-3s ->
    localhost WebSocket -> Chrome/Edge MV3 Extension -> pinned Control Division tab.
- Desktop offline / true S3 sleep / hibernated:
    Daemon disconnects cleanly, auto-reconnects on wake, and the existing
    cloud Gemini email schedule automatically serves as fallback.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import email
import email.header
import email.policy
import hashlib
import html
import imaplib
import json
import os
import queue
import re
import select
import socket
import ssl
import struct
import sys
import threading
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Callable

APP_VERSION = "1.0.0"
APP_TITLE = f"Control Division — Hybrid CI Mail Bridge v{APP_VERSION}"
IST_TZ = timezone(timedelta(hours=5, minutes=30))

DEFAULT_CONFIG: dict[str, Any] = {
    "imap_host": "imap.gmail.com",
    "imap_port": 993,
    "use_tls": True,
    "gmail_address": "",
    "gmail_app_password": "",
    "filter_from": "notifications@github.com",
    "filter_cc": "ci_activity@noreply.github.com",
    "ws_host": "127.0.0.1",
    "ws_port": 8765,
    "idle_renew_seconds": 1440,  # 24 min (Gmail drops IDLE at 29 min)
    "keep_system_awake": True,   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED (screen turns off normally)
    "control_division_url_hint": "gemini.google.com/app",
}

# Windows SetThreadExecutionState constants
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def ist_now_str() -> str:
    return datetime.now(IST_TZ).strftime("%Y-%m-%d %H:%M:%S IST")


# ---------------------------------------------------------------------------
# Windows Power Management (Display-Off System-Awake vs. Allow S3 Sleep)
# ---------------------------------------------------------------------------
def apply_windows_power_state(keep_system_awake: bool) -> tuple[bool, str]:
    """Set Windows execution state.
    - True:  ES_CONTINUOUS | ES_SYSTEM_REQUIRED (screen turns off/locks normally,
             CPU + NIC + IMAP IDLE + browser tab stay active).
    - False: ES_CONTINUOUS (releases wake lock; allows full S3 sleep -> cloud fallback).
    """
    if sys.platform != "win32":
        mode = "Display-Off System-Awake (simulated)" if keep_system_awake else "Allow S3 Sleep (simulated)"
        return True, mode
    try:
        flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) if keep_system_awake else ES_CONTINUOUS
        res = ctypes.windll.kernel32.SetThreadExecutionState(flags)
        if res == 0:
            return False, "SetThreadExecutionState returned 0"
        mode = "Display-Off System-Awake (ES_SYSTEM_REQUIRED)" if keep_system_awake else "Allow S3 Sleep (Cloud Fallback)"
        return True, mode
    except Exception as exc:
        return False, f"Win32 power error: {exc}"


# ---------------------------------------------------------------------------
# Windows DPAPI Secret Encryption (Zero Plaintext App Password on Windows)
# ---------------------------------------------------------------------------
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def dpapi_protect(plaintext: str) -> str:
    if not plaintext or sys.platform != "win32":
        return plaintext
    raw = plaintext.encode("utf-8")
    in_buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw)
    in_blob = _DATA_BLOB(len(raw), in_buf)
    out_blob = _DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "HybridCIMailBridge", None, None, None, 0, ctypes.byref(out_blob)):
        return plaintext
    try:
        protected = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return "dpapi:" + base64.b64encode(protected).decode("ascii")
    finally:
        kernel32.LocalFree(out_blob.pbData)


def dpapi_unprotect(stored: str) -> str:
    if not stored or not stored.startswith("dpapi:"):
        return stored
    if sys.platform != "win32":
        return ""
    raw = base64.b64decode(stored[6:])
    in_buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw)
    in_blob = _DATA_BLOB(len(raw), in_buf)
    out_blob = _DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        return ""
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8")
    finally:
        kernel32.LocalFree(out_blob.pbData)


# ---------------------------------------------------------------------------
# Config & Persistent Dedupe Store (seen_uids.json)
# ---------------------------------------------------------------------------
class ConfigStore:
    def __init__(self, base_dir: Path, config_path: Path | None = None):
        self.base_dir = base_dir
        self.config_path = config_path or (base_dir / "bridge_config.json")
        self.seen_path = base_dir / "seen_uids.json"
        self.lock = threading.Lock()
        self.config = self.load_config()
        self.seen = self.load_seen()

    def load_config(self) -> dict[str, Any]:
        cfg = dict(DEFAULT_CONFIG)
        if self.config_path.exists():
            try:
                loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        if os.environ.get("GMAIL_ADDRESS"):
            cfg["gmail_address"] = os.environ["GMAIL_ADDRESS"].strip()
        if os.environ.get("GMAIL_APP_PASSWORD"):
            cfg["gmail_app_password"] = os.environ["GMAIL_APP_PASSWORD"].strip()
        return cfg

    def get_app_password(self) -> str:
        raw = str(self.config.get("gmail_app_password", "")).strip()
        return dpapi_unprotect(raw) if raw.startswith("dpapi:") else raw

    def save_config(self, updates: dict[str, Any]) -> None:
        with self.lock:
            self.config.update(updates)
            to_write = dict(self.config)
            pw = str(to_write.get("gmail_app_password", "")).strip()
            if pw and not pw.startswith("dpapi:") and sys.platform == "win32":
                to_write["gmail_app_password"] = dpapi_protect(pw)
                self.config["gmail_app_password"] = to_write["gmail_app_password"]
            tmp = self.config_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(to_write, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.config_path)
            if sys.platform != "win32":
                try:
                    os.chmod(self.config_path, 0o600)
                except OSError:
                    pass

    def load_seen(self) -> dict[str, list[str]]:
        if self.seen_path.exists():
            try:
                data = json.loads(self.seen_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {
                        "uids": list(data.get("uids", [])),
                        "message_ids": list(data.get("message_ids", [])),
                    }
            except Exception:
                pass
        return {"uids": [], "message_ids": []}

    def is_seen(self, uid: str, message_id: str) -> bool:
        with self.lock:
            norm_mid = message_id.strip().lower()
            if uid and uid in self.seen["uids"]:
                return True
            if norm_mid and norm_mid in self.seen["message_ids"]:
                return True
            return False

    def mark_seen(self, uid: str, message_id: str) -> None:
        with self.lock:
            norm_mid = message_id.strip().lower()
            if uid and uid not in self.seen["uids"]:
                self.seen["uids"].append(uid)
                self.seen["uids"] = self.seen["uids"][-1000:]
            if norm_mid and norm_mid not in self.seen["message_ids"]:
                self.seen["message_ids"].append(norm_mid)
                self.seen["message_ids"] = self.seen["message_ids"][-1000:]
            tmp = self.seen_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.seen, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.seen_path)


# ---------------------------------------------------------------------------
# Verbatim RFC 5322 Email Parser & Filter Verifier
# ---------------------------------------------------------------------------
def decode_mime_header(val: str | None) -> str:
    if not val:
        return ""
    parts = email.header.decode_header(val)
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out).strip()


def extract_email_body(msg: email.message.Message) -> str:
    text_parts: list[str] = []
    html_parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if ctype == "text/plain":
                text_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if (msg.get_content_type() or "").lower() == "text/html":
                html_parts.append(decoded)
            else:
                text_parts.append(decoded)

    if text_parts:
        return "\n".join(text_parts).strip()
    if html_parts:
        raw_html = "\n".join(html_parts)
        stripped = re.sub(r"<[^>]+>", " ", raw_html)
        return re.sub(r"[ \t]+", " ", html.unescape(stripped)).strip()
    return ""


def parse_and_filter_ci_email(
    uid: str,
    raw_bytes: bytes,
    filter_from: str,
    filter_cc: str,
) -> dict[str, Any] | None:
    """Strictly verify From + Cc headers and build a 100% verbatim payload."""
    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)
    hdr_from = decode_mime_header(msg.get("From", ""))
    hdr_to = decode_mime_header(msg.get("To", ""))
    hdr_cc = decode_mime_header(msg.get("Cc", ""))
    hdr_date = decode_mime_header(msg.get("Date", ""))
    hdr_subject = decode_mime_header(msg.get("Subject", ""))
    hdr_message_id = decode_mime_header(msg.get("Message-ID", ""))

    if filter_from.lower() not in hdr_from.lower():
        return None
    if filter_cc.lower() not in hdr_cc.lower():
        return None

    body = extract_email_body(msg)
    run_match = re.search(r"https://github\.com/([^/\s]+)/([^/\s]+)/actions/runs/(\d+)", body)
    repo_name = run_match.group(2) if run_match else ""
    run_id = run_match.group(3) if run_match else ""

    prompt_text = (
        "[HYBRID-IMAP-IDLE CI EMAIL WAKEUP]\n"
        f"Source: Local Windows IMAP IDLE Bridge v{APP_VERSION} ({ist_now_str()})\n"
        f"UID: {uid}\n"
        f"Message-ID: {hdr_message_id}\n"
        f"From: {hdr_from}\n"
        f"To: {hdr_to}\n"
        f"Cc: {hdr_cc}\n"
        f"Date: {hdr_date}\n"
        f"Subject: {hdr_subject}\n"
        "--- VERBATIM EMAIL BODY START ---\n"
        f"{body}\n"
        "--- VERBATIM EMAIL BODY END ---\n\n"
        "Action: Check the Control Division dedupe ledger for this Message-ID / Run ID. "
        "If not yet routed, follow @control-division-dev-gate rules, query live GitHub Actions "
        "diagnostics + annotations, and deliver this email 100% verbatim AS IS to its bound monitored chat."
    )

    return {
        "type": "ci_email",
        "uid": uid,
        "message_id": hdr_message_id,
        "from": hdr_from,
        "to": hdr_to,
        "cc": hdr_cc,
        "date": hdr_date,
        "subject": hdr_subject,
        "repo": repo_name,
        "run_id": run_id,
        "body": body,
        "prompt_text": prompt_text,
        "received_ist": ist_now_str(),
    }


# ---------------------------------------------------------------------------
# Pure-Stdlib RFC 6455 Localhost WebSocket Server (Zero External Deps)
# ---------------------------------------------------------------------------
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _ws_encode_frame(text: str, opcode: int = 0x1) -> bytes:
    payload = text.encode("utf-8")
    header = bytearray([0x80 | opcode])
    n = len(payload)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    return bytes(header) + payload


def _ws_recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("WebSocket EOF")
        buf.extend(chunk)
    return bytes(buf)


def _ws_read_frame(sock: socket.socket) -> tuple[int, bytes]:
    b1, b2 = _ws_recv_exact(sock, 2)
    opcode = b1 & 0x0F
    masked = (b2 & 0x80) != 0
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", _ws_recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _ws_recv_exact(sock, 8))[0]
    mask_key = _ws_recv_exact(sock, 4) if masked else b""
    payload = bytearray(_ws_recv_exact(sock, length))
    if masked:
        for i in range(length):
            payload[i] ^= mask_key[i % 4]
    return opcode, bytes(payload)


class LocalWebSocketBridge:
    def __init__(
        self,
        host: str,
        port: int,
        on_log: Callable[[str, str], None],
        on_state: Callable[[], None],
    ):
        self.host = host
        self.port = port
        self.on_log = on_log
        self.on_state = on_state
        self._stop = threading.Event()
        self._srv_sock: socket.socket | None = None
        self._clients_lock = threading.Lock()
        self._clients: list[socket.socket] = []
        self._queue_lock = threading.Lock()
        self.pending_queue: list[dict[str, Any]] = []
        self.delivered_count = 0
        self.forwarded_count = 0
        self.bound_port = port

    @property
    def client_count(self) -> int:
        with self._clients_lock:
            return len(self._clients)

    @property
    def queue_depth(self) -> int:
        with self._queue_lock:
            return len(self.pending_queue)

    def start(self) -> int:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(16)
        srv.settimeout(0.5)
        self._srv_sock = srv
        self.bound_port = srv.getsockname()[1]
        threading.Thread(target=self._accept_loop, daemon=True, name="ws-accept").start()
        self.on_log("INFO", f"WebSocket bridge listening on ws://{self.host}:{self.bound_port}")
        return self.bound_port

    def stop(self) -> None:
        self._stop.set()
        if self._srv_sock:
            try:
                self._srv_sock.close()
            except OSError:
                pass
        with self._clients_lock:
            for c in list(self._clients):
                try:
                    c.close()
                except OSError:
                    pass
            self._clients.clear()

    def enqueue_and_broadcast(self, item: dict[str, Any]) -> None:
        with self._queue_lock:
            self.pending_queue.append(item)
            self.forwarded_count += 1
        self._flush_to_clients()
        self.on_state()

    def _flush_to_clients(self) -> None:
        with self._clients_lock:
            targets = list(self._clients)
        if not targets:
            return
        with self._queue_lock:
            items = list(self.pending_queue)
        for item in items:
            frame = _ws_encode_frame(json.dumps(item, ensure_ascii=False))
            dead: list[socket.socket] = []
            for c in targets:
                try:
                    c.sendall(frame)
                except OSError:
                    dead.append(c)
            if dead:
                with self._clients_lock:
                    for d in dead:
                        if d in self._clients:
                            self._clients.remove(d)
                self.on_state()

    def _accept_loop(self) -> None:
        assert self._srv_sock is not None
        while not self._stop.is_set():
            try:
                conn, addr = self._srv_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True).start()

    def _handle_client(self, conn: socket.socket, addr: tuple[str, int]) -> None:
        conn.settimeout(10.0)
        try:
            req = b""
            while b"\r\n\r\n" not in req and len(req) < 16384:
                chunk = conn.recv(4096)
                if not chunk:
                    conn.close()
                    return
                req += chunk
            headers_text = req.decode("utf-8", errors="replace")
            m = re.search(r"Sec-WebSocket-Key:\s*([^\r\n]+)", headers_text, re.IGNORECASE)
            if not m:
                conn.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                conn.close()
                return
            ws_key = m.group(1).strip()
            accept_val = base64.b64encode(hashlib.sha1((ws_key + WS_GUID).encode("ascii")).digest()).decode("ascii")
            handshake = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_val}\r\n\r\n"
            )
            conn.sendall(handshake.encode("ascii"))
            conn.settimeout(1.0)
            with self._clients_lock:
                self._clients.append(conn)
            self.on_log("OK", f"Extension client connected from {addr[0]}:{addr[1]}")
            self.on_state()
            # Send hello + flush any queued emails
            conn.sendall(_ws_encode_frame(json.dumps({"type": "hello", "version": APP_VERSION, "time_ist": ist_now_str()})))
            self._flush_to_clients()

            while not self._stop.is_set():
                try:
                    opcode, payload = _ws_read_frame(conn)
                except socket.timeout:
                    continue
                except Exception:
                    break
                if opcode == 0x8:  # Close
                    break
                if opcode == 0x9:  # Ping -> Pong
                    conn.sendall(_ws_encode_frame(payload.decode("utf-8", errors="ignore"), opcode=0xA))
                    continue
                if opcode == 0x1:
                    self._on_client_message(payload.decode("utf-8", errors="replace"))
        finally:
            with self._clients_lock:
                if conn in self._clients:
                    self._clients.remove(conn)
            try:
                conn.close()
            except OSError:
                pass
            self.on_log("WARN", f"Extension client disconnected ({addr[0]}:{addr[1]})")
            self.on_state()

    def _on_client_message(self, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except Exception:
            return
        mtype = msg.get("type")
        if mtype == "ack":
            ack_uid = str(msg.get("uid", ""))
            ack_mid = str(msg.get("message_id", "")).strip().lower()
            removed = False
            with self._queue_lock:
                before = len(self.pending_queue)
                self.pending_queue = [
                    it for it in self.pending_queue
                    if not (
                        (ack_uid and str(it.get("uid", "")) == ack_uid)
                        or (ack_mid and str(it.get("message_id", "")).strip().lower() == ack_mid)
                    )
                ]
                if len(self.pending_queue) < before:
                    removed = True
                    self.delivered_count += (before - len(self.pending_queue))
            if removed:
                self.on_log("OK", f"Delivered & ACKed by Control Division tab (UID={ack_uid})")
                self.on_state()
        elif mtype == "ping":
            pass


# ---------------------------------------------------------------------------
# True IMAP IDLE Worker (Persistent Push + Auto-Reconnect)
# ---------------------------------------------------------------------------
class ImapIdleWorker:
    def __init__(
        self,
        store: ConfigStore,
        ws_bridge: LocalWebSocketBridge,
        on_log: Callable[[str, str], None],
        on_status: Callable[[str], None],
    ):
        self.store = store
        self.ws_bridge = ws_bridge
        self.on_log = on_log
        self.on_status = on_status
        self._stop = threading.Event()
        self._reconnect_now = threading.Event()
        self.status = "STANDBY"
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="imap-idle")
        self._thread.start()

    def trigger_reconnect(self) -> None:
        self._reconnect_now.set()

    def stop(self) -> None:
        self._stop.set()
        self._reconnect_now.set()

    def _set_status(self, st: str) -> None:
        self.status = st
        self.on_status(st)

    def _connect(self) -> imaplib.IMAP4:
        cfg = self.store.config
        host = str(cfg.get("imap_host", "imap.gmail.com")).strip()
        port = int(cfg.get("imap_port", 993))
        use_tls = bool(cfg.get("use_tls", True))
        if use_tls:
            ctx = ssl.create_default_context()
            conn = imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=20)
        else:
            conn = imaplib.IMAP4(host, port, timeout=20)
        return conn

    def _fetch_matching(self, conn: imaplib.IMAP4) -> int:
        cfg = self.store.config
        f_from = str(cfg.get("filter_from", "notifications@github.com")).strip()
        f_cc = str(cfg.get("filter_cc", "ci_activity@noreply.github.com")).strip()

        # Search unseen messages matching GitHub notifications
        criteria = f'(UNSEEN FROM "{f_from}")'
        typ, data = conn.uid("SEARCH", None, criteria)
        if typ != "OK" or not data or not data[0]:
            return 0
        uids = data[0].decode("ascii", errors="ignore").split()
        pushed = 0
        for uid in uids:
            if self.store.is_seen(uid, ""):
                continue
            ftyp, fdata = conn.uid("FETCH", uid, "(BODY.PEEK[])")
            if ftyp != "OK" or not fdata:
                continue
            raw_bytes = b""
            for part in fdata:
                if isinstance(part, tuple) and len(part) >= 2 and isinstance(part[1], (bytes, bytearray)):
                    raw_bytes = bytes(part[1])
                    break
            if not raw_bytes:
                continue
            parsed = parse_and_filter_ci_email(uid, raw_bytes, f_from, f_cc)
            if parsed is None:
                continue
            if self.store.is_seen(uid, parsed["message_id"]):
                continue
            self.store.mark_seen(uid, parsed["message_id"])
            self.on_log("OK", f"IMAP IDLE caught CI mail UID={uid} | {parsed['subject']}")
            self.ws_bridge.enqueue_and_broadcast(parsed)
            pushed += 1
        return pushed

    def _run_idle_once(self, conn: imaplib.IMAP4, renew_seconds: int) -> bool:
        """Enter RFC 2177 IDLE and return True if new mail arrived."""
        tag = conn._new_tag().decode("ascii")
        conn.send(f"{tag} IDLE\r\n".encode("ascii"))
        line = conn.readline().decode("utf-8", errors="replace").strip()
        if not line.startswith("+"):
            raise RuntimeError(f"IMAP IDLE rejected: {line}")

        got_new = False
        deadline = time.monotonic() + renew_seconds
        sock = conn.socket()
        while not self._stop.is_set() and not self._reconnect_now.is_set() and time.monotonic() < deadline:
            rlist, _, _ = select.select([sock], [], [], 1.0)
            if not rlist:
                continue
            resp = conn.readline().decode("utf-8", errors="replace").strip()
            if not resp:
                raise ConnectionError("IMAP socket closed during IDLE")
            if "EXISTS" in resp.upper() or "RECENT" in resp.upper():
                got_new = True
                break
        # Exit IDLE cleanly
        conn.send(b"DONE\r\n")
        for _ in range(32):
            done_line = conn.readline().decode("utf-8", errors="replace").strip()
            if done_line.startswith(tag):
                break
        return got_new

    def _run_loop(self) -> None:
        backoff = 2.0
        while not self._stop.is_set():
            self._reconnect_now.clear()
            addr = str(self.store.config.get("gmail_address", "")).strip()
            pw = self.store.get_app_password()
            if not addr or not pw:
                self._set_status("NEEDS_CONFIG")
                self._reconnect_now.wait(timeout=2.0)
                continue

            conn: imaplib.IMAP4 | None = None
            try:
                self._set_status("CONNECTING")
                self.on_log("INFO", f"Connecting to {self.store.config['imap_host']}:{self.store.config['imap_port']}...")
                conn = self._connect()
                conn.login(addr, pw)
                typ, _ = conn.select("INBOX", readonly=True)
                if typ != "OK":
                    raise RuntimeError("Failed to select INBOX")
                backoff = 2.0
                self._set_status("IMAP_IDLE_ACTIVE")
                self.on_log("OK", f"IMAP IDLE live for {addr} (filter: notifications@github.com + ci_activity)")

                self._fetch_matching(conn)
                renew_sec = int(self.store.config.get("idle_renew_seconds", 1440))
                while not self._stop.is_set() and not self._reconnect_now.is_set():
                    has_new = self._run_idle_once(conn, renew_sec)
                    if has_new and not self._stop.is_set():
                        self._fetch_matching(conn)
            except Exception as exc:
                self._set_status("RECONNECTING")
                self.on_log("WARN", f"IMAP link interrupted ({exc}); retrying in {int(backoff)}s (cloud fallback active)")
                self._reconnect_now.wait(timeout=backoff)
                backoff = min(30.0, backoff * 2.0)
            finally:
                if conn is not None:
                    try:
                        conn.logout()
                    except Exception:
                        try:
                            conn.shutdown()
                        except Exception:
                            pass


# ---------------------------------------------------------------------------
# Dual-Icon Desktop Dashboard UI (Tkinter + System Tray via pystray)
# ---------------------------------------------------------------------------
class HybridBridgeApp:
    BG = "#0B1020"
    CARD = "#131B2E"
    BORDER = "#1E2B4A"
    TEXT = "#E2E8F0"
    MUTED = "#94A3B8"
    CYAN = "#00E5FF"
    EMERALD = "#10B981"
    AMBER = "#F59E0B"
    RED = "#EF4444"
    INDIGO = "#6366F1"

    def __init__(self, base_dir: Path, config_path: Path | None = None, demo_mode: bool = False):
        self.base_dir = base_dir
        self.demo_mode = demo_mode
        self.store = ConfigStore(base_dir, config_path)
        self.log_queue: queue.Queue[tuple[str, str, str]] = queue.Queue()
        self.ws_bridge = LocalWebSocketBridge(
            self.store.config["ws_host"],
            int(self.store.config["ws_port"]),
            self._enqueue_log,
            self._schedule_refresh,
        )
        self.imap_worker = ImapIdleWorker(
            self.store,
            self.ws_bridge,
            self._enqueue_log,
            self._on_imap_status,
        )
        self._tray_icon = None
        self._refresh_pending = False
        self._closing = False

    def _enqueue_log(self, level: str, msg: str) -> None:
        self.log_queue.put((ist_now_str(), level, msg))

    def _on_imap_status(self, _status: str) -> None:
        self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        self._refresh_pending = True

    def _ensure_icons(self) -> tuple[Path, Path]:
        ico = self.base_dir / "assets" / "bridge_icon.ico"
        png = self.base_dir / "assets" / "bridge_icon.png"
        if not ico.exists() or not png.exists():
            try:
                from generate_icons import generate_all_icons
                generate_all_icons(self.base_dir)
            except Exception:
                pass
        return ico, png

    def run_gui(self) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.geometry("980x660")
        self.root.minsize(880, 600)
        self.root.configure(bg=self.BG)

        # Dual-icon Surface #1: Window titlebar / taskbar / Alt-Tab
        ico_path, png_path = self._ensure_icons()
        if sys.platform == "win32" and ico_path.exists():
            try:
                self.root.iconbitmap(str(ico_path))
            except Exception:
                pass
        if png_path.exists():
            try:
                self._tk_icon = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self._tk_icon)
            except Exception:
                pass

        # Apply configured Windows Power Mode on startup
        ok_p, msg_p = apply_windows_power_state(bool(self.store.config.get("keep_system_awake", True)))
        self._enqueue_log("OK" if ok_p else "WARN", f"Power policy active: {msg_p}")

        # Start WS bridge + IMAP worker (unless demo mode with mock state)
        self.ws_bridge.start()
        if not self.demo_mode:
            self.imap_worker.start()
        else:
            self.imap_worker.status = "IMAP_IDLE_ACTIVE"
            self._enqueue_log("OK", "IMAP IDLE live for Control Division (filter: notifications@github.com + ci_activity)")
            self._enqueue_log("OK", "Extension client connected from 127.0.0.1 (Control Division Tab Pinned)")

        self._build_ui(tk)
        self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self._poll_ui()
        self.root.mainloop()

    def _build_ui(self, tk: Any) -> None:
        # Top Header Bar
        hdr = tk.Frame(self.root, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        hdr.pack(fill="x", padx=16, pady=(14, 10))

        left = tk.Frame(hdr, bg=self.CARD)
        left.pack(side="left", padx=14, pady=12)
        tk.Label(
            left,
            text="CONTROL DIVISION  •  HYBRID CI MAIL BRIDGE",
            font=("Segoe UI", 13, "bold"),
            fg=self.CYAN,
            bg=self.CARD,
        ).pack(anchor="w")
        tk.Label(
            left,
            text="Instant IMAP IDLE Push (<3s)  |  Localhost Extension Bridge  |  Cloud Email Fallback Active",
            font=("Segoe UI", 9),
            fg=self.MUTED,
            bg=self.CARD,
        ).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(hdr, bg=self.CARD)
        right.pack(side="right", padx=14, pady=12)
        self.status_pill = tk.Label(
            right,
            text="  ●  INITIALIZING  ",
            font=("Segoe UI", 9, "bold"),
            fg="#041318",
            bg=self.CYAN,
            padx=10,
            pady=4,
        )
        self.status_pill.pack(side="right")

        # KPI Cards Row
        kpi_row = tk.Frame(self.root, bg=self.BG)
        kpi_row.pack(fill="x", padx=16, pady=(0, 10))
        for col in range(4):
            kpi_row.columnconfigure(col, weight=1, uniform="kpi")

        self.kpi_imap = self._make_kpi_card(kpi_row, 0, "IMAP IDLE LINK", "STANDBY", self.CYAN)
        self.kpi_ws = self._make_kpi_card(kpi_row, 1, "BROWSER EXTENSION", "0 Connected", self.INDIGO)
        self.kpi_fwd = self._make_kpi_card(kpi_row, 2, "CI MAILS FORWARDED", "0 Sent / 0 ACK", self.EMERALD)
        self.kpi_power = self._make_kpi_card(kpi_row, 3, "POWER MODE", "Screen-Off Awake", self.AMBER)

        # Config & Controls Panel
        cfg_card = tk.Frame(self.root, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        cfg_card.pack(fill="x", padx=16, pady=(0, 10))

        row1 = tk.Frame(cfg_card, bg=self.CARD)
        row1.pack(fill="x", padx=14, pady=(12, 6))

        tk.Label(row1, text="Gmail Address:", font=("Segoe UI", 9, "bold"), fg=self.TEXT, bg=self.CARD).pack(side="left")
        self.var_email = tk.StringVar(value=str(self.store.config.get("gmail_address", "")))
        tk.Entry(
            row1, textvariable=self.var_email, width=28, bg="#0F172A", fg=self.TEXT,
            insertbackground=self.CYAN, relief="flat", highlightbackground=self.BORDER, highlightthickness=1,
        ).pack(side="left", padx=(6, 16), ipady=4)

        tk.Label(row1, text="Google App Password:", font=("Segoe UI", 9, "bold"), fg=self.TEXT, bg=self.CARD).pack(side="left")
        self.var_pass = tk.StringVar(value=self.store.get_app_password())
        tk.Entry(
            row1, textvariable=self.var_pass, width=22, show="•", bg="#0F172A", fg=self.TEXT,
            insertbackground=self.CYAN, relief="flat", highlightbackground=self.BORDER, highlightthickness=1,
        ).pack(side="left", padx=(6, 12), ipady=4)

        tk.Button(
            row1, text="Save & Connect", command=self._on_save_connect,
            font=("Segoe UI", 9, "bold"), bg=self.CYAN, fg="#041318",
            activebackground="#22D3EE", relief="flat", padx=14, pady=4, cursor="hand2",
        ).pack(side="right")

        row2 = tk.Frame(cfg_card, bg=self.CARD)
        row2.pack(fill="x", padx=14, pady=(4, 12))

        self.var_awake = tk.BooleanVar(value=bool(self.store.config.get("keep_system_awake", True)))
        self.power_btn = tk.Button(
            row2,
            text="",
            command=self._toggle_power_mode,
            font=("Segoe UI", 9, "bold"),
            bg="#1E293B",
            fg=self.AMBER,
            activebackground="#334155",
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
        )
        self.power_btn.pack(side="left")

        tk.Button(
            row2, text="Send Test CI Push", command=self._send_test_push,
            font=("Segoe UI", 9, "bold"), bg=self.INDIGO, fg="#FFFFFF",
            activebackground="#818CF8", relief="flat", padx=12, pady=5, cursor="hand2",
        ).pack(side="left", padx=(10, 0))

        tk.Button(
            row2, text="Minimize to Tray", command=self._hide_to_tray,
            font=("Segoe UI", 9), bg="#1E293B", fg=self.TEXT,
            activebackground="#334155", relief="flat", padx=12, pady=5, cursor="hand2",
        ).pack(side="right")

        # Live Telemetry Log Console
        log_card = tk.Frame(self.root, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        log_card.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        tk.Label(
            log_card,
            text="LIVE IMAP IDLE & ROUTING TELEMETRY (IST)",
            font=("Segoe UI", 9, "bold"),
            fg=self.CYAN,
            bg=self.CARD,
        ).pack(anchor="w", padx=12, pady=(10, 4))

        self.log_text = tk.Text(
            log_card,
            bg="#070B16",
            fg=self.TEXT,
            font=("Consolas", 9),
            relief="flat",
            state="disabled",
            wrap="word",
            padx=10,
            pady=8,
        )
        self.log_text.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.log_text.tag_configure("OK", foreground=self.EMERALD)
        self.log_text.tag_configure("INFO", foreground=self.CYAN)
        self.log_text.tag_configure("WARN", foreground=self.AMBER)
        self.log_text.tag_configure("ERR", foreground=self.RED)
        self.log_text.tag_configure("TS", foreground=self.MUTED)

        self._refresh_widgets()

    def _make_kpi_card(self, parent: Any, col: int, title: str, value: str, accent: str) -> Any:
        import tkinter as tk
        card = tk.Frame(parent, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0 if col == 3 else 6))
        bar = tk.Frame(card, bg=accent, height=3)
        bar.pack(fill="x")
        tk.Label(card, text=title, font=("Segoe UI", 8, "bold"), fg=self.MUTED, bg=self.CARD).pack(anchor="w", padx=12, pady=(10, 2))
        val_lbl = tk.Label(card, text=value, font=("Segoe UI", 12, "bold"), fg=self.TEXT, bg=self.CARD)
        val_lbl.pack(anchor="w", padx=12, pady=(0, 12))
        return val_lbl

    def _on_save_connect(self) -> None:
        self.store.save_config({
            "gmail_address": self.var_email.get().strip(),
            "gmail_app_password": self.var_pass.get().strip(),
            "keep_system_awake": bool(self.var_awake.get()),
        })
        self._enqueue_log("INFO", "Configuration saved (DPAPI-protected on Windows); reconnecting IMAP IDLE...")
        self.imap_worker.trigger_reconnect()

    def _toggle_power_mode(self) -> None:
        new_val = not bool(self.var_awake.get())
        self.var_awake.set(new_val)
        self.store.save_config({"keep_system_awake": new_val})
        ok, msg = apply_windows_power_state(new_val)
        self._enqueue_log("OK" if ok else "WARN", f"Power mode toggled -> {msg}")
        self._refresh_widgets()

    def _send_test_push(self) -> None:
        test_item = {
            "type": "ci_email",
            "uid": f"test-{int(time.time())}",
            "message_id": f"<hybrid-test-{int(time.time())}@local>",
            "from": "notifications@github.com",
            "to": self.store.config.get("gmail_address") or "user@gmail.com",
            "cc": "ci_activity@noreply.github.com",
            "date": ist_now_str(),
            "subject": "[ShinraBanshouNoRyuushin/TeleStreamBot] Hybrid Bridge Connectivity Self-Test",
            "repo": "TeleStreamBot",
            "run_id": "0",
            "body": "Hybrid IMAP IDLE Bridge connectivity test payload.",
            "prompt_text": "[HYBRID-IMAP-IDLE SELF-TEST] Local Windows Bridge -> Control Division Tab connection verified.",
            "received_ist": ist_now_str(),
        }
        self.ws_bridge.enqueue_and_broadcast(test_item)
        self._enqueue_log("INFO", "Queued test CI push to localhost WebSocket bridge.")

    def _refresh_widgets(self) -> None:
        st = self.imap_worker.status
        pill_map = {
            "IMAP_IDLE_ACTIVE": ("  ●  IMAP IDLE LIVE  ", self.EMERALD, "#031A12"),
            "CONNECTING": ("  ●  CONNECTING  ", self.CYAN, "#041318"),
            "RECONNECTING": ("  ●  CLOUD FALLBACK  ", self.AMBER, "#1F1202"),
            "NEEDS_CONFIG": ("  ●  SETUP REQUIRED  ", self.AMBER, "#1F1202"),
        }
        txt, bg, fg = pill_map.get(st, (f"  ●  {st}  ", self.CYAN, "#041318"))
        self.status_pill.configure(text=txt, bg=bg, fg=fg)
        self.kpi_imap.configure(text=st.replace("_", " "))
        self.kpi_ws.configure(text=f"{self.ws_bridge.client_count} Connected (:{self.ws_bridge.bound_port})")
        self.kpi_fwd.configure(text=f"{self.ws_bridge.forwarded_count} Sent / {self.ws_bridge.delivered_count} ACK (Q:{self.ws_bridge.queue_depth})")
        awake = bool(self.var_awake.get())
        self.kpi_power.configure(text="Screen-Off Awake" if awake else "S3 Sleep Allowed")
        self.power_btn.configure(
            text=("⚡ Power: Display-Off System-Awake (Click for S3 Sleep)" if awake else "🌙 Power: S3 Sleep Allowed / Cloud Fallback (Click for Awake)"),
            fg=self.EMERALD if awake else self.AMBER,
        )

    def _poll_ui(self) -> None:
        if self._closing:
            return
        while True:
            try:
                ts, lvl, msg = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.log_text.configure(state="normal")
            self.log_text.insert("end", f"[{ts}] ", "TS")
            self.log_text.insert("end", f"[{lvl}] ", lvl if lvl in ("OK", "INFO", "WARN", "ERR") else "INFO")
            self.log_text.insert("end", f"{msg}\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        if self._refresh_pending:
            self._refresh_pending = False
            self._refresh_widgets()
        self.root.after(250, self._poll_ui)

    def _start_tray(self) -> None:
        try:
            import pystray
            from PIL import Image
            _, png_path = self._ensure_icons()
            img = Image.open(png_path) if png_path.exists() else Image.new("RGBA", (64, 64), (0, 229, 255, 255))
            menu = pystray.Menu(
                pystray.MenuItem("Open Control Division Bridge", lambda: self.root.after(0, self._show_window), default=True),
                pystray.MenuItem("Toggle Power Mode (Awake / S3 Sleep)", lambda: self.root.after(0, self._toggle_power_mode)),
                pystray.MenuItem("Quit Bridge", lambda: self.root.after(0, self._quit_all)),
            )
            self._tray_icon = pystray.Icon("hybrid_ci_mail_bridge", img, APP_TITLE, menu)
            threading.Thread(target=self._tray_icon.run, daemon=True, name="tray-icon").start()
        except Exception as exc:
            self._enqueue_log("WARN", f"System tray unavailable in this session ({exc})")

    def _hide_to_tray(self) -> None:
        self.root.withdraw()

    def _show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()

    def _on_window_close(self) -> None:
        self._quit_all()

    def _quit_all(self) -> None:
        self._closing = True
        apply_windows_power_state(False)
        self.imap_worker.stop()
        self.ws_bridge.stop()
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--config", type=Path, default=None, help="Path to bridge_config.json")
    parser.add_argument("--headless", action="store_true", help="Run without GUI/tray (daemon mode)")
    parser.add_argument("--demo", action="store_true", help="Launch GUI in live demo state for visual verification")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    app = HybridBridgeApp(base_dir, config_path=args.config, demo_mode=args.demo)
    if args.headless:
        ok, msg = apply_windows_power_state(bool(app.store.config.get("keep_system_awake", True)))
        print(f"[{ist_now_str()}] Power: {msg} (ok={ok})", flush=True)
        app.ws_bridge.start()
        app.imap_worker.start()
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            apply_windows_power_state(False)
            app.imap_worker.stop()
            app.ws_bridge.stop()
        return 0

    app.run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
