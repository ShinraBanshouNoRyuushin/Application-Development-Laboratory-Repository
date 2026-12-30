import datetime
import hashlib
import json
import os
import shutil
import sqlite3
import threading
import zlib
from typing import Any, Dict, List, Optional, Tuple


SYNCED_FILE_COLUMNS = [
    "file_key",
    "rel_path",
    "file_name",
    "chat_id",
    "chat_name",
    "category",
    "month",
    "timestamp_ms",
    "date_time",
    "size_bytes",
    "direction",
    "sender_jid",
    "mime_type",
    "caption",
    "media_hash",
    "message_id",
    "duration_sec",
    "width",
    "height",
    "drive_file_id",
    "drive_md5",
    "drive_web_link",
    "drive_parent_id",
    "local_path",
    "updated_at",
]


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_state_schema(conn: sqlite3.Connection) -> None:
    """Create or migrate vault_index.sqlite schema (idempotent, v3.0.0 Google Drive columns)."""
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=FULL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA busy_timeout=15000;")

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS synced_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_key TEXT UNIQUE NOT NULL,
            rel_path TEXT DEFAULT '',
            file_name TEXT DEFAULT '',
            chat_id TEXT DEFAULT '',
            chat_name TEXT DEFAULT '',
            category TEXT DEFAULT '',
            month TEXT DEFAULT '',
            timestamp_ms INTEGER DEFAULT 0,
            date_time TEXT DEFAULT '',
            size_bytes INTEGER DEFAULT 0,
            direction TEXT DEFAULT '',
            sender_jid TEXT DEFAULT '',
            mime_type TEXT DEFAULT '',
            caption TEXT DEFAULT '',
            media_hash TEXT DEFAULT '',
            message_id TEXT DEFAULT '',
            duration_sec INTEGER DEFAULT 0,
            width INTEGER DEFAULT 0,
            height INTEGER DEFAULT 0,
            drive_file_id TEXT DEFAULT '',
            drive_md5 TEXT DEFAULT '',
            drive_web_link TEXT DEFAULT '',
            drive_parent_id TEXT DEFAULT '',
            local_path TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pulled_remote (
            remote_id TEXT PRIMARY KEY,
            remote_path TEXT DEFAULT '',
            md5 TEXT DEFAULT '',
            size_bytes INTEGER DEFAULT 0,
            modified_time TEXT DEFAULT '',
            synced_at TEXT DEFAULT ''
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contacts_lid (
            jid TEXT PRIMARY KEY,
            display_name TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            lid TEXT DEFAULT '',
            source TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        """
    )

    # Non-destructive column migration for pre-v3.0.0 databases
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(synced_files);").fetchall()}
    migrations = [
        ("timestamp_ms", "INTEGER DEFAULT 0"),
        ("date_time", "TEXT DEFAULT ''"),
        ("direction", "TEXT DEFAULT ''"),
        ("sender_jid", "TEXT DEFAULT ''"),
        ("mime_type", "TEXT DEFAULT ''"),
        ("caption", "TEXT DEFAULT ''"),
        ("media_hash", "TEXT DEFAULT ''"),
        ("message_id", "TEXT DEFAULT ''"),
        ("duration_sec", "INTEGER DEFAULT 0"),
        ("width", "INTEGER DEFAULT 0"),
        ("height", "INTEGER DEFAULT 0"),
        ("drive_file_id", "TEXT DEFAULT ''"),
        ("drive_md5", "TEXT DEFAULT ''"),
        ("drive_web_link", "TEXT DEFAULT ''"),
        ("drive_parent_id", "TEXT DEFAULT ''"),
        ("local_path", "TEXT DEFAULT ''"),
        ("updated_at", "TEXT DEFAULT ''"),
    ]
    for col_name, col_def in migrations:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE synced_files ADD COLUMN {col_name} {col_def};")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_synced_chat ON synced_files(chat_name);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_synced_month ON synced_files(month);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_synced_filename ON synced_files(file_name);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_synced_drive_md5 ON synced_files(drive_md5);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_synced_drive_id ON synced_files(drive_file_id);")
    conn.commit()


def check_sqlite_integrity(db_path: str) -> Tuple[bool, str]:
    if not os.path.exists(db_path):
        return False, "Database file does not exist"
    try:
        conn = sqlite3.connect(db_path, timeout=15)
        try:
            res = conn.execute("PRAGMA integrity_check;").fetchall()
            if len(res) == 1 and res[0][0].lower() == "ok":
                return True, "ok"
            return False, "; ".join(str(r[0]) for r in res[:5])
        finally:
            conn.close()
    except Exception as exc:
        return False, str(exc)


class ProtectedDatabase:
    """
    Corporate-grade anti-corruption SQLite manager:
    - WAL + synchronous=FULL
    - Append-only CRC32-protected JSONL transaction log (zero-data-loss replay)
    - Verified rolling SHA-256 snapshots via SQLite Online Backup API
    - 4-tier automatic corruption quarantine & self-healing
    """

    def __init__(self, state_dir: str, db_name: str = "vault_index.sqlite", max_snapshots: int = 5):
        self.state_dir = os.path.abspath(state_dir)
        os.makedirs(self.state_dir, exist_ok=True)
        self.db_path = os.path.join(self.state_dir, db_name)
        self.txlog_path = os.path.join(self.state_dir, f"{os.path.splitext(db_name)[0]}.txlog.jsonl")
        self.snapshots_dir = os.path.join(self.state_dir, "_snapshots")
        self.quarantine_dir = os.path.join(self.state_dir, "_quarantine")
        os.makedirs(self.snapshots_dir, exist_ok=True)
        os.makedirs(self.quarantine_dir, exist_ok=True)
        self.max_snapshots = max(2, int(max_snapshots))
        self._lock = threading.RLock()
        self._ensure_healthy_on_init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        ensure_state_schema(conn)
        return conn

    def _ensure_healthy_on_init(self) -> None:
        with self._lock:
            if not os.path.exists(self.db_path):
                conn = self._connect()
                try:
                    if os.path.exists(self.txlog_path):
                        self.replay_txlog(conn)
                finally:
                    conn.close()
                self.create_verified_snapshot()
                return
            ok, _ = check_sqlite_integrity(self.db_path)
            if ok:
                conn = self._connect()
                conn.close()
            else:
                self.verify_and_heal()

    def _append_tx(self, op: str, payload: Dict[str, Any]) -> None:
        rec = {"ts": _utc_now_iso(), "op": op, "payload": payload}
        raw = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        crc = zlib.crc32(raw.encode("utf-8")) & 0xFFFFFFFF
        line = f"{crc:08x}|{raw}\n"
        with open(self.txlog_path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

    def replay_txlog(self, conn: sqlite3.Connection) -> int:
        if not os.path.exists(self.txlog_path):
            return 0
        applied = 0
        with open(self.txlog_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or "|" not in line:
                    continue
                crc_hex, raw = line.split("|", 1)
                expected = f"{zlib.crc32(raw.encode('utf-8')) & 0xFFFFFFFF:08x}"
                if crc_hex.lower() != expected:
                    continue
                try:
                    rec = json.loads(raw)
                except Exception:
                    continue
                op = rec.get("op")
                p = rec.get("payload") or {}
                if op == "upsert_synced_file":
                    self._apply_upsert_synced_file(conn, p)
                    applied += 1
                elif op == "upsert_pulled_remote":
                    self._apply_upsert_pulled_remote(conn, p)
                    applied += 1
                elif op == "upsert_contact_lid":
                    self._apply_upsert_contact_lid(conn, p)
                    applied += 1
                elif op == "set_meta":
                    conn.execute(
                        "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (str(p.get("key", "")), str(p.get("value", ""))),
                    )
                    applied += 1
        conn.commit()
        return applied

    def _apply_upsert_synced_file(self, conn: sqlite3.Connection, row: Dict[str, Any]) -> None:
        data = {col: row.get(col, 0 if col in ("timestamp_ms", "size_bytes", "duration_sec", "width", "height") else "") for col in SYNCED_FILE_COLUMNS}
        if not data["updated_at"]:
            data["updated_at"] = _utc_now_iso()
        cols_sql = ", ".join(SYNCED_FILE_COLUMNS)
        placeholders = ", ".join("?" for _ in SYNCED_FILE_COLUMNS)
        updates = ", ".join(f"{c}=excluded.{c}" for c in SYNCED_FILE_COLUMNS if c != "file_key")
        vals = [data[c] for c in SYNCED_FILE_COLUMNS]
        conn.execute(
            f"INSERT INTO synced_files ({cols_sql}) VALUES ({placeholders}) "
            f"ON CONFLICT(file_key) DO UPDATE SET {updates}",
            vals,
        )

    def _apply_upsert_pulled_remote(self, conn: sqlite3.Connection, row: Dict[str, Any]) -> None:
        conn.execute(
            """
            INSERT INTO pulled_remote(remote_id, remote_path, md5, size_bytes, modified_time, synced_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(remote_id) DO UPDATE SET
                remote_path=excluded.remote_path,
                md5=excluded.md5,
                size_bytes=excluded.size_bytes,
                modified_time=excluded.modified_time,
                synced_at=excluded.synced_at
            """,
            (
                str(row.get("remote_id", "")),
                str(row.get("remote_path", "")),
                str(row.get("md5", "")),
                int(row.get("size_bytes", 0) or 0),
                str(row.get("modified_time", "")),
                str(row.get("synced_at", "") or _utc_now_iso()),
            ),
        )

    def _apply_upsert_contact_lid(self, conn: sqlite3.Connection, row: Dict[str, Any]) -> None:
        conn.execute(
            """
            INSERT INTO contacts_lid(jid, display_name, phone, lid, source, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(jid) DO UPDATE SET
                display_name=excluded.display_name,
                phone=excluded.phone,
                lid=excluded.lid,
                source=excluded.source,
                updated_at=excluded.updated_at
            """,
            (
                str(row.get("jid", "")),
                str(row.get("display_name", "")),
                str(row.get("phone", "")),
                str(row.get("lid", "")),
                str(row.get("source", "")),
                str(row.get("updated_at", "") or _utc_now_iso()),
            ),
        )

    def upsert_synced_file(self, row: Dict[str, Any]) -> None:
        with self._lock:
            self._append_tx("upsert_synced_file", row)
            conn = self._connect()
            try:
                self._apply_upsert_synced_file(conn, row)
                conn.commit()
            finally:
                conn.close()

    def upsert_synced_files_batch(self, rows: List[Dict[str, Any]]) -> None:
        if not rows:
            return
        with self._lock:
            for row in rows:
                self._append_tx("upsert_synced_file", row)
            conn = self._connect()
            try:
                for row in rows:
                    self._apply_upsert_synced_file(conn, row)
                conn.commit()
            finally:
                conn.close()

    def upsert_pulled_remote(self, row: Dict[str, Any]) -> None:
        with self._lock:
            self._append_tx("upsert_pulled_remote", row)
            conn = self._connect()
            try:
                self._apply_upsert_pulled_remote(conn, row)
                conn.commit()
            finally:
                conn.close()

    def upsert_contact_lid(self, row: Dict[str, Any]) -> None:
        with self._lock:
            self._append_tx("upsert_contact_lid", row)
            conn = self._connect()
            try:
                self._apply_upsert_contact_lid(conn, row)
                conn.commit()
            finally:
                conn.close()

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._append_tx("set_meta", {"key": key, "value": value})
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, value),
                )
                conn.commit()
            finally:
                conn.close()

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
                return row["value"] if row else default
            finally:
                conn.close()

    def query_all(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                files = conn.execute("SELECT COUNT(*) AS c, COALESCE(SUM(size_bytes), 0) AS s FROM synced_files").fetchone()
                chats = conn.execute("SELECT COUNT(DISTINCT chat_name) AS c FROM synced_files WHERE chat_name != ''").fetchone()
                pulled = conn.execute("SELECT COUNT(*) AS c FROM pulled_remote").fetchone()
                snaps = sorted(f for f in os.listdir(self.snapshots_dir) if f.endswith(".sqlite"))
                return {
                    "synced_files": int(files["c"]),
                    "total_bytes": int(files["s"]),
                    "chat_count": int(chats["c"]),
                    "pulled_remote": int(pulled["c"]),
                    "snapshot_count": len(snaps),
                }
            finally:
                conn.close()

    def create_verified_snapshot(self) -> Optional[str]:
        with self._lock:
            ok, _ = check_sqlite_integrity(self.db_path)
            if not ok:
                return None
            ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
            snap_path = os.path.join(self.snapshots_dir, f"vault_index_{ts}.sqlite")
            tmp_path = snap_path + ".tmp"
            src = sqlite3.connect(self.db_path, timeout=15)
            dst = sqlite3.connect(tmp_path, timeout=15)
            try:
                src.backup(dst)
                dst.commit()
            finally:
                dst.close()
                src.close()
            snap_ok, _ = check_sqlite_integrity(tmp_path)
            if not snap_ok:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
                return None
            os.replace(tmp_path, snap_path)
            sha = _sha256_file(snap_path)
            with open(snap_path + ".sha256", "w", encoding="utf-8") as f:
                f.write(sha)
            # Prune old snapshots
            snaps = sorted(f for f in os.listdir(self.snapshots_dir) if f.endswith(".sqlite"))
            while len(snaps) > self.max_snapshots:
                old = snaps.pop(0)
                for p in (os.path.join(self.snapshots_dir, old), os.path.join(self.snapshots_dir, old + ".sha256")):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            return snap_path

    def verify_and_heal(self) -> Dict[str, Any]:
        with self._lock:
            ok, msg = check_sqlite_integrity(self.db_path)
            if ok:
                snap = self.create_verified_snapshot()
                return {"healthy": True, "healed": False, "detail": "PRAGMA integrity_check = ok", "snapshot": snap or ""}

            # Quarantine corrupt DB and WAL/SHM sidecars
            ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
            for suffix in ("", "-wal", "-shm"):
                src = self.db_path + suffix
                if os.path.exists(src):
                    shutil.move(src, os.path.join(self.quarantine_dir, f"corrupt_{ts}_{os.path.basename(src)}"))

            # Tier 2: Restore newest SHA-256-verified snapshot
            restored_from = ""
            snaps = sorted((f for f in os.listdir(self.snapshots_dir) if f.endswith(".sqlite")), reverse=True)
            for snap_name in snaps:
                sp = os.path.join(self.snapshots_dir, snap_name)
                sha_p = sp + ".sha256"
                if os.path.exists(sha_p):
                    expected = open(sha_p, "r", encoding="utf-8").read().strip()
                    if _sha256_file(sp) != expected:
                        continue
                s_ok, _ = check_sqlite_integrity(sp)
                if s_ok:
                    shutil.copy2(sp, self.db_path)
                    restored_from = snap_name
                    break

            # Replay CRC32-verified transaction log for 0 data loss
            conn = self._connect()
            try:
                replayed = self.replay_txlog(conn)
            finally:
                conn.close()

            post_ok, post_msg = check_sqlite_integrity(self.db_path)
            if post_ok:
                self.create_verified_snapshot()
            return {
                "healthy": post_ok,
                "healed": post_ok,
                "previous_error": msg,
                "restored_snapshot": restored_from,
                "replayed_transactions": replayed,
                "detail": f"Healed via {'snapshot ' + restored_from if restored_from else 'fresh rebuild'} + {replayed} txlog entries ({post_msg})",
            }
