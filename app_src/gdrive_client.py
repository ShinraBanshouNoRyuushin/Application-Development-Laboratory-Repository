import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import socketserver
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from typing import Any, Callable, Dict, List, Optional, Tuple


DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
OAUTH_AUTH_HOST = "accounts.google.com"
OAUTH_AUTH_PATH = "/o/oauth2/v2/auth"
OAUTH_TOKEN_HOST = "oauth2.googleapis.com"
OAUTH_TOKEN_PATH = "/token"
API_HOST = "www.googleapis.com"
DRIVE_WEB_HOST = "drive.google.com"
FOLDER_MIME = "application/vnd.google-apps.folder"
USER_AGENT = "WhatsAppVaultStudio/3.0.0 (GoogleDriveAPIv3)"


def _build_url(host: str, path: str, query: str = "") -> str:
    return urllib.parse.urlunparse(("https", host, path, "", query, ""))


def parse_drive_folder_id(raw: str) -> str:
    """Extract a Google Drive folder/file ID from a raw ID or full Drive URL."""
    s = (raw or "").strip()
    if not s:
        return ""
    m = re.search(r"/folders/([A-Za-z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    m = re.search(r"/file/d/([A-Za-z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{10,}", s):
        return s
    return s


def drive_folder_web_url(folder_id: str) -> str:
    fid = parse_drive_folder_id(folder_id)
    return _build_url(DRIVE_WEB_HOST, f"/drive/folders/{fid}") if fid else ""


def drive_file_web_url(file_id: str) -> str:
    fid = parse_drive_folder_id(file_id)
    return _build_url(DRIVE_WEB_HOST, f"/file/d/{fid}/view") if fid else ""


def generate_pkce_pair() -> Tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def load_client_secrets_json(path: str) -> Tuple[str, str]:
    """Parse Google Cloud Console client_secret_*.json (installed or web)."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    block = data.get("installed") or data.get("web") or data
    cid = str(block.get("client_id", "")).strip()
    csec = str(block.get("client_secret", "")).strip()
    if not cid:
        raise ValueError("client_id not found in selected JSON file")
    return cid, csec


class GDriveClient:
    """Pure Python 3.12 stdlib Google Drive API v3 + OAuth 2.0 PKCE loopback client."""

    def __init__(self, client_id: str, client_secret: str, token_path: str):
        self.client_id = (client_id or "").strip()
        self.client_secret = (client_secret or "").strip()
        self.token_path = os.path.abspath(token_path)
        self._lock = threading.RLock()
        self._folder_cache: Dict[Tuple[str, str], str] = {}
        self._token: Dict[str, Any] = {}
        self._load_token()

    def _load_token(self) -> None:
        if os.path.exists(self.token_path):
            try:
                with open(self.token_path, "r", encoding="utf-8") as f:
                    self._token = json.load(f)
            except Exception:
                self._token = {}

    def _save_token(self) -> None:
        os.makedirs(os.path.dirname(self.token_path), exist_ok=True)
        tmp = self.token_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._token, f, indent=2)
        os.replace(tmp, self.token_path)

    def is_authorized(self) -> bool:
        return bool(self._token.get("refresh_token") or self._token.get("access_token"))

    def disconnect(self) -> None:
        with self._lock:
            self._token = {}
            self._folder_cache.clear()
            if os.path.exists(self.token_path):
                try:
                    os.remove(self.token_path)
                except OSError:
                    pass

    def authorize_interactive(self, timeout_sec: int = 180) -> Dict[str, Any]:
        if not self.client_id:
            raise ValueError("Google OAuth Client ID is required before authorizing.")

        verifier, challenge = generate_pkce_pair()
        state = secrets.token_urlsafe(24)
        result: Dict[str, Any] = {"code": "", "error": ""}
        done_event = threading.Event()

        class _CallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                qs = urllib.parse.parse_qs(parsed.query)
                if qs.get("state", [""])[0] != state:
                    result["error"] = "OAuth state mismatch"
                elif "error" in qs:
                    result["error"] = qs["error"][0]
                elif "code" in qs:
                    result["code"] = qs["code"][0]
                else:
                    result["error"] = "Missing authorization code"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                html = (
                    "<html><body style='font-family:Segoe UI,sans-serif;background:#0f172a;color:#e2e8f0;padding:40px;text-align:center;'>"
                    "<h2 style='color:#10b981;'>WhatsApp Vault Studio v3.0.0</h2>"
                    "<p>Authorization received. You can close this browser tab and return to the app.</p>"
                    "</body></html>"
                )
                self.wfile.write(html.encode("utf-8"))
                done_event.set()

            def log_message(self, format, *args):
                return

        class _ReusableTCPServer(socketserver.TCPServer):
            allow_reuse_address = True

        with _ReusableTCPServer(("127.0.0.1", 0), _CallbackHandler) as httpd:
            port = httpd.server_address[1]
            redirect_uri = f"http://127.0.0.1:{port}/callback"
            params = {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": DRIVE_SCOPE,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
            auth_url = _build_url(OAUTH_AUTH_HOST, OAUTH_AUTH_PATH, urllib.parse.urlencode(params))
            srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            srv_thread.start()
            try:
                webbrowser.open(auth_url)
                if not done_event.wait(timeout=timeout_sec):
                    raise TimeoutError("Timed out waiting for Google Drive authorization in browser.")
            finally:
                httpd.shutdown()

        if result["error"]:
            raise RuntimeError(f"Google OAuth error: {result['error']}")

        token_payload = {
            "client_id": self.client_id,
            "code": result["code"],
            "code_verifier": verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        if self.client_secret:
            token_payload["client_secret"] = self.client_secret

        tok_resp = self._post_form(_build_url(OAUTH_TOKEN_HOST, OAUTH_TOKEN_PATH), token_payload)
        with self._lock:
            self._token["access_token"] = tok_resp["access_token"]
            if tok_resp.get("refresh_token"):
                self._token["refresh_token"] = tok_resp["refresh_token"]
            self._token["expires_at"] = time.time() + int(tok_resp.get("expires_in", 3600)) - 60
            self._token["scope"] = tok_resp.get("scope", DRIVE_SCOPE)
            self._save_token()
        return self.get_about()

    def _post_form(self, url: str, fields: Dict[str, str]) -> Dict[str, Any]:
        data = urllib.parse.urlencode(fields).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def ensure_access_token(self) -> str:
        with self._lock:
            now = time.time()
            if self._token.get("access_token") and now < float(self._token.get("expires_at", 0)):
                return self._token["access_token"]
            refresh_token = self._token.get("refresh_token")
            if not refresh_token:
                raise RuntimeError("Not authorized with Google Drive. Please click 'Authorize Google Drive' in Settings.")
            payload = {
                "client_id": self.client_id,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
            if self.client_secret:
                payload["client_secret"] = self.client_secret
            tok_resp = self._post_form(_build_url(OAUTH_TOKEN_HOST, OAUTH_TOKEN_PATH), payload)
            self._token["access_token"] = tok_resp["access_token"]
            self._token["expires_at"] = time.time() + int(tok_resp.get("expires_in", 3600)) - 60
            self._save_token()
            return self._token["access_token"]

    def _request_json(
        self,
        method: str,
        path: str,
        query: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
        retries: int = 5,
    ) -> Dict[str, Any]:
        qs = urllib.parse.urlencode({k: v for k, v in (query or {}).items() if v is not None})
        url = _build_url(API_HOST, path, qs)
        raw_body = json.dumps(body).encode("utf-8") if body is not None else None

        for attempt in range(retries):
            token = self.ensure_access_token()
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            }
            if raw_body is not None:
                headers["Content-Type"] = "application/json; charset=utf-8"
            req = urllib.request.Request(url, data=raw_body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    text = resp.read().decode("utf-8")
                    return json.loads(text) if text else {}
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and attempt == 0 and self._token.get("refresh_token"):
                    with self._lock:
                        self._token["expires_at"] = 0
                    continue
                if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    time.sleep(min(16.0, (2 ** attempt) + secrets.randbelow(100) / 100.0))
                    continue
                err_txt = exc.read().decode("utf-8", errors="replace")[:400]
                raise RuntimeError(f"Drive API {method} {path} failed ({exc.code}): {err_txt}") from exc
            except urllib.error.URLError as exc:
                if attempt < retries - 1:
                    time.sleep(min(10.0, 2 ** attempt))
                    continue
                raise RuntimeError(f"Network error during Drive API call: {exc}") from exc
        raise RuntimeError("Drive API request exhausted retries")

    def get_about(self) -> Dict[str, Any]:
        return self._request_json("GET", "/drive/v3/about", {"fields": "user(displayName,emailAddress),storageQuota"})

    def get_file_meta(self, file_id: str) -> Dict[str, Any]:
        fid = parse_drive_folder_id(file_id)
        return self._request_json(
            "GET",
            f"/drive/v3/files/{fid}",
            {"fields": "id,name,mimeType,size,md5Checksum,modifiedTime,parents,webViewLink", "supportsAllDrives": "true"},
        )

    def list_children(self, folder_id: str, folders_only: bool = False) -> List[Dict[str, Any]]:
        fid = parse_drive_folder_id(folder_id) or "root"
        q_parts = [f"'{fid}' in parents", "trashed = false"]
        if folders_only:
            q_parts.append(f"mimeType = '{FOLDER_MIME}'")
        query_str = " and ".join(q_parts)
        items: List[Dict[str, Any]] = []
        page_token: Optional[str] = None
        while True:
            resp = self._request_json(
                "GET",
                "/drive/v3/files",
                {
                    "q": query_str,
                    "fields": "nextPageToken,files(id,name,mimeType,size,md5Checksum,modifiedTime,parents,webViewLink)",
                    "pageSize": 1000,
                    "orderBy": "folder,name",
                    "pageToken": page_token,
                    "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true",
                },
            )
            items.extend(resp.get("files") or [])
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return items

    def walk_folder_files(
        self,
        root_folder_id: str,
        progress_cb: Optional[Callable[[str], None]] = None,
        stop_event: Optional[threading.Event] = None,
    ) -> List[Dict[str, Any]]:
        root_id = parse_drive_folder_id(root_folder_id)
        if not root_id:
            return []
        collected: List[Dict[str, Any]] = []
        queue: List[Tuple[str, str]] = [(root_id, "")]
        while queue:
            if stop_event and stop_event.is_set():
                break
            cur_id, cur_rel = queue.pop(0)
            if progress_cb:
                progress_cb(cur_rel or "/")
            children = self.list_children(cur_id, folders_only=False)
            for child in children:
                name = child.get("name", "")
                rel = f"{cur_rel}/{name}" if cur_rel else name
                if child.get("mimeType") == FOLDER_MIME:
                    queue.append((child["id"], rel))
                else:
                    item = dict(child)
                    item["rel_path"] = rel
                    item["size_bytes"] = int(child.get("size") or 0)
                    collected.append(item)
        return collected

    def ensure_folder_path(self, root_folder_id: str, path_parts: List[str]) -> str:
        parent_id = parse_drive_folder_id(root_folder_id)
        for raw_part in path_parts:
            part = raw_part.strip()
            if not part:
                continue
            cache_key = (parent_id, part.lower())
            with self._lock:
                cached = self._folder_cache.get(cache_key)
                if cached:
                    parent_id = cached
                    continue
                escaped = part.replace("\\", "\\\\").replace("'", "\\'")
                q = f"'{parent_id}' in parents and name = '{escaped}' and mimeType = '{FOLDER_MIME}' and trashed = false"
                resp = self._request_json(
                    "GET",
                    "/drive/v3/files",
                    {"q": q, "fields": "files(id,name)", "pageSize": 5, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"},
                )
                found = resp.get("files") or []
                if found:
                    fid = found[0]["id"]
                else:
                    created = self._request_json(
                        "POST",
                        "/drive/v3/files",
                        {"fields": "id,name", "supportsAllDrives": "true"},
                        {"name": part, "mimeType": FOLDER_MIME, "parents": [parent_id]},
                    )
                    fid = created["id"]
                self._folder_cache[cache_key] = fid
                parent_id = fid
        return parent_id

    def copy_file_server_side(self, file_id: str, dest_parent_id: str, new_name: Optional[str] = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {"parents": [parse_drive_folder_id(dest_parent_id)]}
        if new_name:
            body["name"] = new_name
        return self._request_json(
            "POST",
            f"/drive/v3/files/{parse_drive_folder_id(file_id)}/copy",
            {"fields": "id,name,size,md5Checksum,parents,webViewLink", "supportsAllDrives": "true"},
            body,
        )

    def move_file_server_side(
        self,
        file_id: str,
        new_parent_id: str,
        old_parent_id: Optional[str] = None,
        new_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        fid = parse_drive_folder_id(file_id)
        if not old_parent_id:
            meta = self.get_file_meta(fid)
            old_parent_id = ",".join(meta.get("parents") or [])
        query: Dict[str, Any] = {
            "addParents": parse_drive_folder_id(new_parent_id),
            "fields": "id,name,parents,webViewLink",
            "supportsAllDrives": "true",
        }
        if old_parent_id:
            query["removeParents"] = old_parent_id
        body = {"name": new_name} if new_name else {}
        return self._request_json("PATCH", f"/drive/v3/files/{fid}", query, body)

    def download_file(
        self,
        file_id: str,
        dest_path: str,
        progress_cb: Optional[Callable[[int, int], None]] = None,
        retries: int = 4,
    ) -> str:
        fid = parse_drive_folder_id(file_id)
        url = _build_url(API_HOST, f"/drive/v3/files/{fid}", "alt=media&supportsAllDrives=true")
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
        part_path = dest_path + ".part"

        for attempt in range(retries):
            token = self.ensure_access_token()
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    total = int(resp.headers.get("Content-Length") or 0)
                    done = 0
                    with open(part_path, "wb") as out:
                        while True:
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            out.write(chunk)
                            done += len(chunk)
                            if progress_cb:
                                progress_cb(done, total)
                os.replace(part_path, dest_path)
                return dest_path
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and attempt == 0:
                    with self._lock:
                        self._token["expires_at"] = 0
                    continue
                if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(f"Drive download failed ({exc.code})") from exc
        raise RuntimeError("Drive download exhausted retries")

    def upload_small_file(
        self,
        local_path: str,
        parent_id: str,
        remote_name: Optional[str] = None,
        existing_file_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        name = remote_name or os.path.basename(local_path)
        with open(local_path, "rb") as f:
            content = f.read()
        boundary = f"wa_vault_{uuid.uuid4().hex}"
        meta: Dict[str, Any] = {"name": name}
        if not existing_file_id:
            meta["parents"] = [parse_drive_folder_id(parent_id)]
        body_parts = [
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode("utf-8"),
            json.dumps(meta).encode("utf-8"),
            f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n".encode("utf-8"),
            content,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        payload = b"".join(body_parts)
        method = "PATCH" if existing_file_id else "POST"
        path = f"/upload/drive/v3/files/{parse_drive_folder_id(existing_file_id)}" if existing_file_id else "/upload/drive/v3/files"
        url = _build_url(API_HOST, path, "uploadType=multipart&fields=id,name,size,md5Checksum,webViewLink&supportsAllDrives=true")
        token = self.ensure_access_token()
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
                "User-Agent": USER_AGENT,
            },
            method=method,
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
