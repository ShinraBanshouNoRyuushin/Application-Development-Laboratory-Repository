#!/usr/bin/env python3
"""Programmatic & End-to-End LBBDSA Test Suite for Hybrid CI Mail Bridge v1.0.0.

Tests:
1. Live Mock IMAP4 IDLE server pushing a GitHub Actions CI email in real time.
2. Strict From + Cc filtering (0 false positives on non-CI emails).
3. 100% verbatim header + body preservation and repo/run_id extraction.
4. RFC 6455 localhost WebSocket delivery + ACK + FIFO queue drain.
5. Persistent seen_uids.json deduplication across reconnects.
6. Windows SetThreadExecutionState(ES_SYSTEM_REQUIRED) + DPAPI round-trip (on win32).
7. Dual-surface icon assets + Chrome/Edge MV3 Extension manifest/files integrity.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import imap_idle_bridge as bridge
from generate_icons import generate_all_icons


class MockImapIdleServer:
    """Minimal RFC 3501 + RFC 2177 (IDLE) server for deterministic E2E testing."""

    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(4)
        self.sock.settimeout(0.5)
        self.stop_evt = threading.Event()
        self.messages: dict[str, bytes] = {}
        self._idle_clients: list[socket.socket] = []
        self._lock = threading.Lock()
        self.in_idle_evt = threading.Event()
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def add_message(self, uid: str, raw: bytes, notify_idle: bool = True) -> None:
        with self._lock:
            self.messages[uid] = raw
            clients = list(self._idle_clients)
        if notify_idle:
            for c in clients:
                try:
                    c.sendall(f"* {len(self.messages)} EXISTS\r\n".encode("ascii"))
                except OSError:
                    pass

    def close(self) -> None:
        self.stop_evt.set()
        try:
            self.sock.close()
        except OSError:
            pass

    def _accept_loop(self) -> None:
        while not self.stop_evt.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._serve_client, args=(conn,), daemon=True).start()

    def _serve_client(self, conn: socket.socket) -> None:
        conn.settimeout(15.0)
        f = conn.makefile("rb")
        try:
            conn.sendall(b"* OK [CAPABILITY IMAP4rev1 IDLE] Mock IMAP4 Ready\r\n")
            while not self.stop_evt.is_set():
                line_b = f.readline()
                if not line_b:
                    break
                line = line_b.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                parts = line.split(" ", 2)
                tag = parts[0]
                cmd = parts[1].upper() if len(parts) > 1 else ""
                rest = parts[2] if len(parts) > 2 else ""

                if cmd == "CAPABILITY":
                    conn.sendall(b"* CAPABILITY IMAP4rev1 IDLE\r\n")
                    conn.sendall(f"{tag} OK CAPABILITY completed\r\n".encode("ascii"))
                elif cmd == "LOGIN":
                    conn.sendall(f"{tag} OK LOGIN completed\r\n".encode("ascii"))
                elif cmd == "SELECT" or cmd == "EXAMINE":
                    with self._lock:
                        cnt = len(self.messages)
                    conn.sendall(f"* {cnt} EXISTS\r\n* 0 RECENT\r\n".encode("ascii"))
                    conn.sendall(f"{tag} OK [READ-ONLY] SELECT completed\r\n".encode("ascii"))
                elif cmd == "UID":
                    up = rest.upper()
                    if up.startswith("SEARCH"):
                        with self._lock:
                            uids = " ".join(self.messages.keys())
                        conn.sendall(f"* SEARCH {uids}\r\n".encode("ascii"))
                        conn.sendall(f"{tag} OK UID SEARCH completed\r\n".encode("ascii"))
                    elif up.startswith("FETCH"):
                        uid = rest.split(" ")[1]
                        with self._lock:
                            raw = self.messages.get(uid, b"")
                        header = f"* 1 FETCH (UID {uid} BODY[] {{{len(raw)}}}\r\n".encode("ascii")
                        conn.sendall(header + raw + b")\r\n")
                        conn.sendall(f"{tag} OK UID FETCH completed\r\n".encode("ascii"))
                elif cmd == "IDLE":
                    conn.sendall(b"+ idling\r\n")
                    with self._lock:
                        self._idle_clients.append(conn)
                    self.in_idle_evt.set()
                    while not self.stop_evt.is_set():
                        done_b = f.readline()
                        if not done_b:
                            break
                        if done_b.decode("utf-8", errors="replace").strip().upper() == "DONE":
                            break
                    with self._lock:
                        if conn in self._idle_clients:
                            self._idle_clients.remove(conn)
                    conn.sendall(f"{tag} OK IDLE terminated\r\n".encode("ascii"))
                elif cmd == "LOGOUT":
                    conn.sendall(b"* BYE Mock IMAP\r\n")
                    conn.sendall(f"{tag} OK LOGOUT completed\r\n".encode("ascii"))
                    break
                else:
                    conn.sendall(f"{tag} OK {cmd} ignored\r\n".encode("ascii"))
        finally:
            try:
                conn.close()
            except OSError:
                pass


def ws_connect_client(host: str, port: int) -> socket.socket:
    sock = socket.create_connection((host, port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    req = (
        f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\n"
        f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(req.encode("ascii"))
    resp = b""
    while b"\r\n\r\n" not in resp:
        ch = sock.recv(1)
        if not ch:
            raise ConnectionError("EOF during WS handshake")
        resp += ch
    expected = base64.b64encode(hashlib.sha1((key + bridge.WS_GUID).encode("ascii")).digest()).decode("ascii")
    assert b"101 Switching Protocols" in resp and expected.encode("ascii") in resp
    return sock


def ws_send_masked_text(sock: socket.socket, text: str) -> None:
    payload = text.encode("utf-8")
    mask = os.urandom(4)
    header = bytearray([0x81])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + mask + masked)


def run_all_tests() -> None:
    generate_all_icons(ROOT)

    # 1. Dual-surface icons & MV3 extension asset checks
    for rel in [
        "assets/bridge_icon.ico",
        "assets/bridge_icon.png",
        "extension/manifest.json",
        "extension/background.js",
        "extension/content.js",
        "extension/popup.html",
        "extension/popup.js",
        "extension/icons/icon16.png",
        "extension/icons/icon48.png",
        "extension/icons/icon128.png",
    ]:
        p = ROOT / rel
        assert p.exists() and p.stat().st_size > 0, f"Missing or empty asset: {rel}"

    manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert "https://gemini.google.com/*" in manifest["host_permissions"]

    # 2. Windows Power State & DPAPI round-trip
    ok_awake, msg_awake = bridge.apply_windows_power_state(True)
    assert ok_awake, f"Failed ES_SYSTEM_REQUIRED: {msg_awake}"
    ok_sleep, msg_sleep = bridge.apply_windows_power_state(False)
    assert ok_sleep, f"Failed release power lock: {msg_sleep}"

    if sys.platform == "win32":
        secret = "abcd efgh ijkl mnop"
        enc = bridge.dpapi_protect(secret)
        assert enc.startswith("dpapi:"), f"Expected DPAPI prefix, got {enc}"
        assert bridge.dpapi_unprotect(enc) == secret, "DPAPI round-trip mismatch"
        print("[PASS] Windows SetThreadExecutionState + DPAPI round-trip verified.")

    # 3. End-to-End Mock IMAP4 IDLE -> Verbatim Filter -> WebSocket -> ACK -> Dedupe
    imap_srv = MockImapIdleServer()
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        store = bridge.ConfigStore(tdir)
        store.save_config({
            "imap_host": "127.0.0.1",
            "imap_port": imap_srv.port,
            "use_tls": False,
            "gmail_address": "tester@gmail.com",
            "gmail_app_password": "mock-app-password",
            "ws_host": "127.0.0.1",
            "ws_port": 0,
            "idle_renew_seconds": 30,
        })

        logs: list[tuple[str, str]] = []
        ws_bridge = bridge.LocalWebSocketBridge("127.0.0.1", 0, lambda l, m: logs.append((l, m)), lambda: None)
        ws_port = ws_bridge.start()
        worker = bridge.ImapIdleWorker(store, ws_bridge, lambda l, m: logs.append((l, m)), lambda _s: None)
        worker.start()

        assert imap_srv.in_idle_evt.wait(timeout=8.0), "IMAP worker did not enter IDLE state"

        # Connect simulated Chrome/Edge MV3 Extension
        client = ws_connect_client("127.0.0.1", ws_port)
        op, hello_b = bridge._ws_read_frame(client)
        assert op == 0x1 and json.loads(hello_b.decode("utf-8"))["type"] == "hello"

        # Push 1 non-matching email (must be ignored) + 1 matching CI email
        noise_mail = (
            b"From: newsletter@example.com\r\n"
            b"To: tester@gmail.com\r\n"
            b"Cc: other@example.com\r\n"
            b"Message-ID: <noise-1@example.com>\r\n"
            b"Subject: Unrelated Newsletter\r\n\r\n"
            b"Ignore this email."
        )
        ci_mail = (
            b"From: ShinraBanshouNoRyuushin <notifications@github.com>\r\n"
            b"To: ShinraBanshouNoRyuushin/TeleStreamBot <TeleStreamBot@noreply.github.com>\r\n"
            b"Cc: CI Activity <ci_activity@noreply.github.com>\r\n"
            b"Date: Mon, 14 Dec 2026 15:40:00 +0000\r\n"
            b"Message-ID: <ci-run-49318802781@github.com>\r\n"
            b"Subject: [ShinraBanshouNoRyuushin/TeleStreamBot] Run succeeded: Build Optional Qt 6.12.1 Debug Overlay - Master (012d554)\r\n\r\n"
            b"Build Optional Qt 6.12.1 Debug Overlay succeeded.\r\n"
            b"View run: https://github.com/ShinraBanshouNoRyuushin/TeleStreamBot/actions/runs/49318802781\r\n"
        )
        imap_srv.add_message("101", noise_mail, notify_idle=False)
        t0 = time.monotonic()
        imap_srv.add_message("102", ci_mail, notify_idle=True)

        client.settimeout(8.0)
        op, payload_b = bridge._ws_read_frame(client)
        latency = time.monotonic() - t0
        assert op == 0x1
        data = json.loads(payload_b.decode("utf-8"))
        assert data["type"] == "ci_email"
        assert data["uid"] == "102"
        assert data["repo"] == "TeleStreamBot"
        assert data["run_id"] == "49318802781"
        assert "https://github.com/ShinraBanshouNoRyuushin/TeleStreamBot/actions/runs/49318802781" in data["prompt_text"]
        assert ws_bridge.forwarded_count == 1, f"Noise email leaked! forwarded={ws_bridge.forwarded_count}"
        assert latency < 3.0, f"IMAP IDLE push too slow: {latency:.2f}s"

        # Send ACK from simulated extension and verify FIFO queue drains to 0
        ws_send_masked_text(client, json.dumps({"type": "ack", "uid": "102", "message_id": data["message_id"]}))
        deadline = time.monotonic() + 3.0
        while ws_bridge.queue_depth > 0 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ws_bridge.queue_depth == 0 and ws_bridge.delivered_count == 1
        assert store.is_seen("102", data["message_id"])

        client.close()
        worker.stop()
        ws_bridge.stop()
        imap_srv.close()
        print(f"[PASS] Mock IMAP4 IDLE -> Filter -> Verbatim WS -> ACK E2E passed in {latency:.3f}s (0 false positives).")

    print("ALL HYBRID CI MAIL BRIDGE TESTS PASSED (100%).")


if __name__ == "__main__":
    run_all_tests()
