# WhatsApp Vault Studio v3.0.0 (Native Google Drive Cloud Vault)

Native Windows desktop application for organizing WhatsApp media and databases directly inside Google Drive (cloud-to-cloud server-side copy/move with zero media download bandwidth) while maintaining a fast, anti-corruption local SQLite index.

## Highlights
- **Zero FTP / Zero `G:\` rclone mount:** Connects directly to Google Drive API v3 using OAuth 2.0 PKCE (`gdrive_client.py`).
- **Cloud-to-Cloud Server-Side Organization:** Downloads only `msgstore.db.crypt15` and `wa.db.crypt15` locally for 64-digit key decryption; copies/moves media directly on Google Drive servers (`vault_engine.py`).
- **Zero-Duplicate Adoption & Non-Destructive DB Archive:** Adopts existing Drive Vault files by MD5 and preserves older WhatsApp databases in `_Database_Archive/`.
- **Corporate Anti-Corruption Local SQLite (`db_guard.py`):** WAL + `synchronous=FULL` + CRC32-verified append-only JSONL transaction log + rolling SHA-256 online snapshots + automatic zero-data-loss self-healing + offsite backup to `_Vault_State_Backup/`.
- **Polished PySide6 Dark GUI (`whatsapp_vault_gui.py`):** 4 tabs (`Dashboard & Sync`, `Vault Explorer`, `Contacts & LID Mapper`, `Settings & Google Drive`), live ETA, sortable Explorer with right-click column header checkboxes, custom scrollbars, UAC admin option, and dual Window + System Tray icon.
