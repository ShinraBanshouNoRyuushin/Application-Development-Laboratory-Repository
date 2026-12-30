import concurrent.futures
import copy
import datetime
import json
import os
import re
import sqlite3
import sys
import threading
import time
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from db_guard import ProtectedDatabase
from gdrive_client import (
    GDriveClient,
    drive_file_web_url,
    parse_drive_folder_id,
)
from trace_logger import TraceLogger


DEFAULT_CONFIG: Dict[str, Any] = {
    "vault_root": "",
    "local_cache_dir": "",
    "crypt15_key_hex": "",
    "contacts_map": {},
    "auto_refile_pending": True,
    "include_sent_folder": True,
    "skip_stickers": False,
    "sync_media": True,
    "sync_databases": True,
    "sync_wa_db": True,
    "keep_db_archive": True,
    "always_admin": False,
    "sync_subfolders": [
        "Media/WhatsApp Images",
        "Media/WhatsApp Video",
        "Media/WhatsApp Documents",
        "Media/WhatsApp Audio",
        "Media/WhatsApp Voice Notes",
        "Media/WhatsApp Animated Gifs",
        "Media/WhatsApp Stickers",
    ],
    # v3.0.0 Native Google Drive Cloud Vault
    "gdrive_client_id": "",
    "gdrive_client_secret": "",
    "gdrive_source_folder_id": "",
    "gdrive_source_folder_name": "",
    "gdrive_vault_folder_id": "",
    "gdrive_vault_folder_name": "",
    "cloud_auto_sync": False,
    "cloud_sync_interval_minutes": 15,
    "cloud_workers": 6,
    # Explorer UI state
    "visible_columns": [
        "file_name",
        "chat_name",
        "category",
        "date_time",
        "size_bytes",
        "direction",
    ],
}


CATEGORY_MAP = {
    "whatsapp images": "Images",
    "whatsapp video": "Videos",
    "whatsapp documents": "Documents",
    "whatsapp audio": "Audio",
    "whatsapp voice notes": "Voice Notes",
    "whatsapp animated gifs": "GIFs",
    "whatsapp stickers": "Stickers",
}


def get_app_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_config_path(base_dir: Optional[str] = None) -> str:
    return os.path.join(base_dir or get_app_base_dir(), "config.json")


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    path = config_path or get_config_path()
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception:
            pass
    return cfg


def save_config(cfg: Dict[str, Any], config_path: Optional[str] = None) -> str:
    path = config_path or get_config_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
    return path


def get_local_cache_dir(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> str:
    custom = (cfg.get("local_cache_dir") or "").strip()
    root = custom if custom else os.path.join(base_dir or get_app_base_dir(), "_local_cache")
    os.makedirs(root, exist_ok=True)
    return root


def get_state_dir(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> str:
    p = os.path.join(get_local_cache_dir(cfg, base_dir), "_state")
    os.makedirs(p, exist_ok=True)
    return p


def get_staging_dir(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> str:
    p = os.path.join(get_local_cache_dir(cfg, base_dir), "_staging")
    os.makedirs(p, exist_ok=True)
    return p


def get_preview_cache_dir(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> str:
    p = os.path.join(get_local_cache_dir(cfg, base_dir), "_preview_cache")
    os.makedirs(p, exist_ok=True)
    return p


def get_gdrive_token_path(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> str:
    return os.path.join(get_local_cache_dir(cfg, base_dir), "_gdrive_token.json")


def build_gdrive_client(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> GDriveClient:
    return GDriveClient(
        client_id=cfg.get("gdrive_client_id", ""),
        client_secret=cfg.get("gdrive_client_secret", ""),
        token_path=get_gdrive_token_path(cfg, base_dir),
    )


def get_protected_db(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> ProtectedDatabase:
    return ProtectedDatabase(get_state_dir(cfg, base_dir))


def sanitize_folder_name(name: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (name or "").strip())
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:96] if s else "_Pending_Next_Backup"


def detect_category(rel_path: str, file_name: str) -> str:
    low_rel = (rel_path or "").replace("\\", "/").lower()
    for key, cat in CATEGORY_MAP.items():
        if key in low_rel:
            return cat
    ext = os.path.splitext(file_name or "")[1].lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp"):
        return "Images"
    if ext in (".mp4", ".mov", ".mkv", ".3gp", ".avi", ".webm"):
        return "Videos"
    if ext in (".opus", ".mp3", ".m4a", ".aac", ".ogg", ".wav"):
        return "Audio"
    if ext in (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".zip", ".rar", ".7z", ".apk", ".csv"):
        return "Documents"
    if ext in (".was",):
        return "Stickers"
    return "Other"


def extract_month_and_datetime(file_name: str, modified_time: str = "", timestamp_ms: int = 0) -> Tuple[str, str, int]:
    if timestamp_ms and timestamp_ms > 100000000000:
        dt = datetime.datetime.fromtimestamp(timestamp_ms / 1000.0)
        return dt.strftime("%Y-%m"), dt.strftime("%Y-%m-%d %H:%M:%S"), int(timestamp_ms)
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", file_name or "")
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            dt = datetime.datetime(y, mo, d, 0, 0, 0)
            return f"{y:04d}-{mo:02d}", dt.strftime("%Y-%m-%d %H:%M:%S"), int(dt.timestamp() * 1000)
    if modified_time:
        try:
            iso = modified_time.replace("Z", "+00:00")
            dt = datetime.datetime.fromisoformat(iso).astimezone()
            return dt.strftime("%Y-%m"), dt.strftime("%Y-%m-%d %H:%M:%S"), int(dt.timestamp() * 1000)
        except Exception:
            pass
    now = datetime.datetime.now()
    return now.strftime("%Y-%m"), now.strftime("%Y-%m-%d %H:%M:%S"), int(now.timestamp() * 1000)


def decrypt_crypt15_file(enc_path: str, out_db_path: str, key_hex: str, logger: Optional[TraceLogger] = None) -> bool:
    key_clean = re.sub(r"[^0-9a-fA-F]", "", key_hex or "")
    if len(key_clean) != 64:
        if logger:
            logger.warn("64-digit crypt15 backup key is missing or invalid; skipping decryption.")
        return False
    try:
        from wa_crypt_tools.lib.db.db15 import Database15
        from wa_crypt_tools.lib.key.key15 import Key15

        key = Key15(keyarray=bytes.fromhex(key_clean))
        with open(enc_path, "rb") as enc_f:
            db15 = Database15(key=key, encrypted=enc_f)
            os.makedirs(os.path.dirname(os.path.abspath(out_db_path)), exist_ok=True)
            tmp_out = out_db_path + ".tmp"
            with open(tmp_out, "wb") as dec_f:
                db15.decrypt(key, enc_f, dec_f)
            os.replace(tmp_out, out_db_path)
        return True
    except Exception as exc:
        if logger:
            logger.warn(f"crypt15 decrypt failed for {os.path.basename(enc_path)}: {exc}")
        return False


def load_wa_contacts_map(wa_db_path: str, custom_map: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    contacts: Dict[str, str] = {}
    if wa_db_path and os.path.exists(wa_db_path):
        try:
            conn = sqlite3.connect(wa_db_path, timeout=10)
            try:
                cur = conn.execute("SELECT jid, display_name, wa_name FROM wa_contacts WHERE jid IS NOT NULL")
                for jid, dname, wname in cur.fetchall():
                    best = (dname or wname or "").strip()
                    if jid and best:
                        contacts[str(jid)] = best
                        bare = str(jid).split("@")[0]
                        if bare and bare not in contacts:
                            contacts[bare] = best
            finally:
                conn.close()
        except Exception:
            pass
    for k, v in (custom_map or {}).items():
        if k and v:
            contacts[str(k)] = str(v)
    return contacts


def build_msgstore_media_index(
    msgstore_path: str,
    contacts_map: Dict[str, str],
    logger: Optional[TraceLogger] = None,
) -> Dict[str, Dict[str, Any]]:
    """Index WhatsApp media metadata keyed by lowercased filename."""
    media_idx: Dict[str, Dict[str, Any]] = {}
    if not msgstore_path or not os.path.exists(msgstore_path):
        return media_idx
    try:
        conn = sqlite3.connect(msgstore_path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            # Resolve JID table
            jid_map: Dict[int, str] = {}
            try:
                for r in conn.execute("SELECT _id, raw_string, user FROM jid"):
                    jid_map[int(r["_id"])] = r["raw_string"] or r["user"] or ""
            except Exception:
                pass

            # Resolve Chat table
            chat_info: Dict[int, Tuple[str, str]] = {}
            try:
                for r in conn.execute("SELECT _id, jid_row_id, subject FROM chat"):
                    raw_jid = jid_map.get(int(r["jid_row_id"] or 0), "")
                    bare = raw_jid.split("@")[0] if raw_jid else str(r["_id"])
                    name = (r["subject"] or "").strip() or contacts_map.get(raw_jid) or contacts_map.get(bare) or bare
                    chat_info[int(r["_id"])] = (raw_jid or bare, name)
            except Exception:
                pass

            sql = """
                SELECT
                    mm.file_path,
                    mm.mime_type,
                    mm.file_hash,
                    mm.media_duration,
                    mm.width,
                    mm.height,
                    mm.media_caption,
                    m.chat_row_id,
                    m.from_me,
                    m.timestamp,
                    m.key_id,
                    m.sender_jid_row_id
                FROM message_media mm
                JOIN message m ON mm.message_row_id = m._id
                WHERE mm.file_path IS NOT NULL AND mm.file_path != ''
            """
            for r in conn.execute(sql):
                fp = str(r["file_path"] or "").replace("\\", "/")
                fname = os.path.basename(fp)
                if not fname:
                    continue
                chat_id, chat_name = chat_info.get(int(r["chat_row_id"] or 0), ("", "_Pending_Next_Backup"))
                sender_jid = jid_map.get(int(r["sender_jid_row_id"] or 0), "")
                ts_ms = int(r["timestamp"] or 0)
                month, dt_str, ts_ms = extract_month_and_datetime(fname, "", ts_ms)
                media_idx[fname.lower()] = {
                    "chat_id": chat_id,
                    "chat_name": chat_name,
                    "timestamp_ms": ts_ms,
                    "date_time": dt_str,
                    "month": month,
                    "direction": "Sent" if int(r["from_me"] or 0) == 1 else "Received",
                    "sender_jid": sender_jid,
                    "mime_type": str(r["mime_type"] or ""),
                    "caption": str(r["media_caption"] or ""),
                    "media_hash": str(r["file_hash"] or ""),
                    "message_id": str(r["key_id"] or ""),
                    "duration_sec": int(r["media_duration"] or 0),
                    "width": int(r["width"] or 0),
                    "height": int(r["height"] or 0),
                }
        finally:
            conn.close()
    except Exception as exc:
        if logger:
            logger.warn(f"Could not fully index msgstore.db: {exc}")
    return media_idx


def _archive_db_on_drive(
    client: GDriveClient,
    vault_folder_id: str,
    db_file_meta: Dict[str, Any],
    logger: Optional[TraceLogger] = None,
) -> None:
    """Keep older WhatsApp database files intact in _Database_Archive/ on Google Drive."""
    archive_id = client.ensure_folder_path(vault_folder_id, ["_Database_Archive"])
    existing = client.list_children(archive_id, folders_only=False)
    md5 = db_file_meta.get("md5Checksum") or ""
    if md5 and any((e.get("md5Checksum") or "") == md5 for e in existing):
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
    base_name = db_file_meta.get("name", "database.crypt15")
    archived_name = f"{stamp}_{base_name}"
    client.copy_file_server_side(db_file_meta["id"], archive_id, new_name=archived_name)
    if logger:
        logger.info(f"Archived database version on Drive: _Database_Archive/{archived_name}")


def _upload_state_backup_to_drive(
    client: GDriveClient,
    vault_folder_id: str,
    db: ProtectedDatabase,
    logger: Optional[TraceLogger] = None,
) -> None:
    """Upload compressed verified snapshot + txlog to <VaultRoot>/_Vault_State_Backup/."""
    snap = db.create_verified_snapshot()
    if not snap or not os.path.exists(snap):
        return
    zip_path = os.path.join(db.state_dir, "vault_state_backup_latest.zip")
    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(snap, arcname="vault_index.sqlite")
            if os.path.exists(db.txlog_path):
                zf.write(db.txlog_path, arcname="vault_index.txlog.jsonl")
        backup_folder_id = client.ensure_folder_path(vault_folder_id, ["_Vault_State_Backup"])
        existing = client.list_children(backup_folder_id, folders_only=False)
        existing_id = next((e["id"] for e in existing if e.get("name") == "vault_state_backup_latest.zip"), None)
        client.upload_small_file(zip_path, backup_folder_id, remote_name="vault_state_backup_latest.zip", existing_file_id=existing_id)
        if logger:
            logger.success("Uploaded verified offsite SQLite + txlog backup to Google Drive (_Vault_State_Backup).")
    except Exception as exc:
        if logger:
            logger.warn(f"Offsite state backup skipped: {exc}")
    finally:
        try:
            if os.path.exists(zip_path):
                os.remove(zip_path)
        except OSError:
            pass


def _adopt_existing_drive_vault(
    client: GDriveClient,
    vault_folder_id: str,
    db: ProtectedDatabase,
    logger: Optional[TraceLogger] = None,
    stop_event: Optional[threading.Event] = None,
) -> Dict[str, Dict[str, Any]]:
    """Index existing files already inside the Drive Vault Root so zero duplicates are ever copied."""
    if logger:
        logger.info("Scanning existing Google Drive Vault Root for zero-duplicate adoption...")
    files = client.walk_folder_files(vault_folder_id, stop_event=stop_event)
    by_md5: Dict[str, Dict[str, Any]] = {}
    batch_rows: List[Dict[str, Any]] = []
    for f in files:
        rel = f.get("rel_path", "")
        if rel.startswith("_Database_Archive/") or rel.startswith("_Vault_State_Backup/"):
            continue
        md5 = f.get("md5Checksum") or ""
        if md5:
            by_md5[md5] = f
        parts = rel.split("/")
        chat_name = parts[0] if len(parts) >= 2 else "_Pending_Next_Backup"
        category = parts[1] if len(parts) >= 3 else detect_category(rel, f.get("name", ""))
        month, dt_str, ts_ms = extract_month_and_datetime(f.get("name", ""), f.get("modifiedTime", ""))
        batch_rows.append(
            {
                "file_key": f"drive:{f['id']}",
                "rel_path": rel,
                "file_name": f.get("name", ""),
                "chat_id": "",
                "chat_name": chat_name,
                "category": category,
                "month": month,
                "timestamp_ms": ts_ms,
                "date_time": dt_str,
                "size_bytes": int(f.get("size_bytes") or 0),
                "direction": "",
                "drive_file_id": f["id"],
                "drive_md5": md5,
                "drive_web_link": f.get("webViewLink") or drive_file_web_url(f["id"]),
                "drive_parent_id": (f.get("parents") or [""])[0],
            }
        )
    if batch_rows:
        db.upsert_synced_files_batch(batch_rows)
        if logger:
            logger.info(f"Adopted {len(batch_rows)} existing Drive vault files (zero duplicates).")
    return by_md5


def sync_google_drive_vault(
    cfg: Dict[str, Any],
    logger: Optional[TraceLogger] = None,
    progress_cb: Optional[Callable[[int, int, str, float], None]] = None,
    stop_event: Optional[threading.Event] = None,
    base_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Full cloud-to-cloud Google Drive sync: downloads only crypt15 DBs, copies media server-side."""
    src_id = parse_drive_folder_id(cfg.get("gdrive_source_folder_id", ""))
    vault_id = parse_drive_folder_id(cfg.get("gdrive_vault_folder_id", ""))
    if not src_id or not vault_id:
        raise ValueError("Please select both a Google Drive Source Folder and Vault Root Folder in Settings.")

    client = build_gdrive_client(cfg, base_dir)
    db = get_protected_db(cfg, base_dir)
    staging_dir = get_staging_dir(cfg, base_dir)

    t0 = time.monotonic()
    if logger:
        logger.info("Walking Google Drive FolderSync source folder...")
    src_files = client.walk_folder_files(src_id, stop_event=stop_event)
    if stop_event and stop_event.is_set():
        return {"cancelled": True, "copied": 0, "skipped": 0, "errors": 0}

    # 1. Process Databases (msgstore.db.crypt15 & wa.db.crypt15)
    msgstore_dec = os.path.join(staging_dir, "_decrypted_msgstore.db")
    wa_dec = os.path.join(staging_dir, "_decrypted_wa.db")
    db_files = [
        f for f in src_files
        if f.get("name", "").lower().endswith(".crypt15")
        or "databases/" in f.get("rel_path", "").lower()
        or "backups/" in f.get("rel_path", "").lower()
    ]
    if cfg.get("sync_databases", True):
        for dbf in db_files:
            if stop_event and stop_event.is_set():
                break
            nm = dbf.get("name", "").lower()
            if not nm.endswith(".crypt15"):
                continue
            if cfg.get("keep_db_archive", True):
                try:
                    _archive_db_on_drive(client, vault_id, dbf, logger)
                except Exception as exc:
                    if logger:
                        logger.warn(f"DB archive skipped for {dbf.get('name')}: {exc}")
            if nm == "msgstore.db.crypt15" or (nm.startswith("msgstore") and not os.path.exists(msgstore_dec)):
                local_enc = os.path.join(staging_dir, dbf["name"])
                client.download_file(dbf["id"], local_enc)
                if decrypt_crypt15_file(local_enc, msgstore_dec, cfg.get("crypt15_key_hex", ""), logger):
                    if logger:
                        logger.success(f"Decrypted {dbf['name']} locally.")
            elif cfg.get("sync_wa_db", True) and nm == "wa.db.crypt15":
                local_enc = os.path.join(staging_dir, dbf["name"])
                client.download_file(dbf["id"], local_enc)
                if decrypt_crypt15_file(local_enc, wa_dec, cfg.get("crypt15_key_hex", ""), logger):
                    if logger:
                        logger.success(f"Decrypted {dbf['name']} locally.")

    contacts_map = load_wa_contacts_map(wa_dec, cfg.get("contacts_map"))
    for jid, name in contacts_map.items():
        db.upsert_contact_lid({"jid": jid, "display_name": name, "phone": jid.split("@")[0], "lid": "", "source": "wa.db"})
    media_index = build_msgstore_media_index(msgstore_dec, contacts_map, logger)

    # 2. Adopt existing Drive Vault files so zero duplicates are ever created
    existing_by_md5 = _adopt_existing_drive_vault(client, vault_id, db, logger, stop_event)
    pulled_rows = db.query_all("SELECT remote_id, md5 FROM pulled_remote")
    known_remote_ids = {r["remote_id"]: r["md5"] for r in pulled_rows}

    # 3. Filter media candidates
    include_sent = bool(cfg.get("include_sent_folder", True))
    skip_stickers = bool(cfg.get("skip_stickers", False))
    candidates: List[Dict[str, Any]] = []
    if cfg.get("sync_media", True):
        for f in src_files:
            rel = f.get("rel_path", "")
            low = rel.lower()
            nm = f.get("name", "")
            if nm.startswith(".") or nm.lower().endswith(".crypt15") or nm.lower().endswith(".nomedia"):
                continue
            if "databases/" in low or "backups/" in low:
                continue
            if not include_sent and "/sent/" in low:
                continue
            if skip_stickers and ("stickers" in low or nm.lower().endswith(".was") or nm.upper().startswith("STK-")):
                continue
            candidates.append(f)

    total = len(candidates)
    copied = 0
    skipped = 0
    errors = 0
    done = 0
    lock = threading.Lock()
    workers = max(1, min(16, int(cfg.get("cloud_workers", 6) or 6)))

    def _process_one(f: Dict[str, Any]) -> Tuple[str, Optional[Dict[str, Any]]]:
        if stop_event and stop_event.is_set():
            return "cancelled", None
        rid = f["id"]
        md5 = f.get("md5Checksum") or ""
        if rid in known_remote_ids and (not md5 or known_remote_ids[rid] == md5):
            return "skipped", None
        if md5 and md5 in existing_by_md5:
            db.upsert_pulled_remote(
                {
                    "remote_id": rid,
                    "remote_path": f.get("rel_path", ""),
                    "md5": md5,
                    "size_bytes": int(f.get("size_bytes") or 0),
                    "modified_time": f.get("modifiedTime", ""),
                }
            )
            return "skipped", None

        fname = f.get("name", "")
        meta = media_index.get(fname.lower(), {})
        chat_name = sanitize_folder_name(meta.get("chat_name") or "_Pending_Next_Backup")
        category = detect_category(f.get("rel_path", ""), fname)
        month = meta.get("month")
        dt_str = meta.get("date_time")
        ts_ms = meta.get("timestamp_ms", 0)
        if not month or not dt_str:
            month, dt_str, ts_ms = extract_month_and_datetime(fname, f.get("modifiedTime", ""))

        dest_parent = client.ensure_folder_path(vault_id, [chat_name, category, month])
        copied_meta = client.copy_file_server_side(rid, dest_parent, new_name=fname)
        new_id = copied_meta["id"]
        rel_vault = f"{chat_name}/{category}/{month}/{fname}"

        row = {
            "file_key": f"drive:{new_id}",
            "rel_path": rel_vault,
            "file_name": fname,
            "chat_id": meta.get("chat_id", ""),
            "chat_name": chat_name,
            "category": category,
            "month": month,
            "timestamp_ms": ts_ms,
            "date_time": dt_str,
            "size_bytes": int(copied_meta.get("size") or f.get("size_bytes") or 0),
            "direction": meta.get("direction", "Sent" if "/sent/" in f.get("rel_path", "").lower() else "Received"),
            "sender_jid": meta.get("sender_jid", ""),
            "mime_type": meta.get("mime_type") or f.get("mimeType", ""),
            "caption": meta.get("caption", ""),
            "media_hash": meta.get("media_hash", ""),
            "message_id": meta.get("message_id", ""),
            "duration_sec": int(meta.get("duration_sec") or 0),
            "width": int(meta.get("width") or 0),
            "height": int(meta.get("height") or 0),
            "drive_file_id": new_id,
            "drive_md5": copied_meta.get("md5Checksum") or md5,
            "drive_web_link": copied_meta.get("webViewLink") or drive_file_web_url(new_id),
            "drive_parent_id": dest_parent,
        }
        db.upsert_synced_file(row)
        db.upsert_pulled_remote(
            {
                "remote_id": rid,
                "remote_path": f.get("rel_path", ""),
                "md5": md5,
                "size_bytes": int(f.get("size_bytes") or 0),
                "modified_time": f.get("modifiedTime", ""),
            }
        )
        return "copied", row

    if total > 0:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_process_one, f) for f in candidates]
            for fut in concurrent.futures.as_completed(futs):
                try:
                    status, _ = fut.result()
                except Exception as exc:
                    status = "error"
                    if logger:
                        logger.error(f"Cloud copy error: {exc}")
                with lock:
                    done += 1
                    if status == "copied":
                        copied += 1
                    elif status == "skipped":
                        skipped += 1
                    elif status == "error":
                        errors += 1
                    elapsed = max(0.01, time.monotonic() - t0)
                    rate = done / elapsed
                    eta_sec = (total - done) / rate if rate > 0 else 0.0
                    if progress_cb:
                        progress_cb(done, total, f"Synced {done}/{total} ({copied} copied, {skipped} skipped)", eta_sec)

    if cfg.get("auto_refile_pending", True) and not (stop_event and stop_event.is_set()):
        _refile_drive_vault_entries(client, vault_id, db, media_index, logger, stop_event)

    db.set_meta("last_cloud_sync", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
    _upload_state_backup_to_drive(client, vault_id, db, logger)
    return {"cancelled": bool(stop_event and stop_event.is_set()), "total": total, "copied": copied, "skipped": skipped, "errors": errors}


def _refile_drive_vault_entries(
    client: GDriveClient,
    vault_folder_id: str,
    db: ProtectedDatabase,
    media_index: Dict[str, Dict[str, Any]],
    logger: Optional[TraceLogger] = None,
    stop_event: Optional[threading.Event] = None,
) -> int:
    rows = db.query_all("SELECT * FROM synced_files WHERE chat_name = '_Pending_Next_Backup' AND drive_file_id != ''")
    moved = 0
    for r in rows:
        if stop_event and stop_event.is_set():
            break
        meta = media_index.get((r.get("file_name") or "").lower())
        if not meta or not meta.get("chat_name"):
            continue
        new_chat = sanitize_folder_name(meta["chat_name"])
        if new_chat == "_Pending_Next_Backup":
            continue
        new_parent = client.ensure_folder_path(vault_folder_id, [new_chat, r.get("category") or "Other", meta.get("month") or r.get("month") or "Unknown"])
        try:
            client.move_file_server_side(r["drive_file_id"], new_parent, old_parent_id=r.get("drive_parent_id") or None)
            updated = dict(r)
            updated.update(
                {
                    "chat_id": meta.get("chat_id", ""),
                    "chat_name": new_chat,
                    "month": meta.get("month") or r.get("month", ""),
                    "date_time": meta.get("date_time") or r.get("date_time", ""),
                    "timestamp_ms": meta.get("timestamp_ms") or r.get("timestamp_ms", 0),
                    "direction": meta.get("direction") or r.get("direction", ""),
                    "sender_jid": meta.get("sender_jid", ""),
                    "caption": meta.get("caption", ""),
                    "drive_parent_id": new_parent,
                    "rel_path": f"{new_chat}/{r.get('category') or 'Other'}/{meta.get('month') or r.get('month') or 'Unknown'}/{r.get('file_name')}",
                }
            )
            db.upsert_synced_file(updated)
            moved += 1
        except Exception as exc:
            if logger:
                logger.warn(f"Refile skipped for {r.get('file_name')}: {exc}")
    if moved and logger:
        logger.success(f"Server-side refiled {moved} previously pending files into their resolved chats.")
    return moved


def recategorize_google_drive_vault(
    cfg: Dict[str, Any],
    logger: Optional[TraceLogger] = None,
    stop_event: Optional[threading.Event] = None,
    base_dir: Optional[str] = None,
) -> int:
    vault_id = parse_drive_folder_id(cfg.get("gdrive_vault_folder_id", ""))
    if not vault_id:
        raise ValueError("Google Drive Vault Root Folder is not configured.")
    client = build_gdrive_client(cfg, base_dir)
    db = get_protected_db(cfg, base_dir)
    staging = get_staging_dir(cfg, base_dir)
    contacts = load_wa_contacts_map(os.path.join(staging, "_decrypted_wa.db"), cfg.get("contacts_map"))
    media_index = build_msgstore_media_index(os.path.join(staging, "_decrypted_msgstore.db"), contacts, logger)
    return _refile_drive_vault_entries(client, vault_id, db, media_index, logger, stop_event)


def download_drive_file_for_preview(
    cfg: Dict[str, Any],
    drive_file_id: str,
    file_name: str,
    base_dir: Optional[str] = None,
) -> str:
    client = build_gdrive_client(cfg, base_dir)
    safe_name = re.sub(r'[<>:"/\\|?*]', "_", file_name or f"{drive_file_id}.bin")
    dest = os.path.join(get_preview_cache_dir(cfg, base_dir), f"{drive_file_id[:10]}_{safe_name}")
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    return client.download_file(drive_file_id, dest)


def get_explorer_chats(cfg: Dict[str, Any], base_dir: Optional[str] = None) -> List[Tuple[str, int]]:
    db = get_protected_db(cfg, base_dir)
    rows = db.query_all(
        "SELECT COALESCE(NULLIF(chat_name, ''), '_Pending_Next_Backup') AS cname, COUNT(*) AS cnt "
        "FROM synced_files GROUP BY cname ORDER BY cname COLLATE NOCASE ASC"
    )
    return [(r["cname"], int(r["cnt"])) for r in rows]


def get_explorer_files(
    cfg: Dict[str, Any],
    chat_name: Optional[str] = None,
    search_text: str = "",
    base_dir: Optional[str] = None,
) -> List[Dict[str, Any]]:
    db = get_protected_db(cfg, base_dir)
    clauses: List[str] = []
    params: List[Any] = []
    if chat_name and chat_name != "__ALL__":
        clauses.append("COALESCE(NULLIF(chat_name, ''), '_Pending_Next_Backup') = ?")
        params.append(chat_name)
    if search_text and search_text.strip():
        like = f"%{search_text.strip()}%"
        clauses.append("(file_name LIKE ? OR chat_name LIKE ? OR category LIKE ? OR date_time LIKE ? OR caption LIKE ?)")
        params.extend([like, like, like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT
            file_key, rel_path, file_name, chat_id, chat_name, category, month,
            timestamp_ms, date_time, size_bytes, direction, sender_jid, mime_type,
            caption, media_hash, message_id, duration_sec, width, height,
            drive_file_id, drive_md5, drive_web_link, drive_parent_id, local_path, updated_at
        FROM synced_files
        {where}
        ORDER BY timestamp_ms DESC, file_name ASC
    """
    return db.query_all(sql, tuple(params))
