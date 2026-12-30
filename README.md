# WhatsApp Vault Studio v3.0.0 (Native C++23 + Qt 6)

Native **C++23** Windows desktop application (`-std=c++23`, Qt 6 Widgets, OpenSSL 3, SQLite3, zlib, WinHTTP, Winsock2) for organizing WhatsApp media and databases directly inside Google Drive (cloud-to-cloud server-side copy/move with zero media download bandwidth) while maintaining a fast, anti-corruption local SQLite index.

## Architecture (100% Native C++23 — Zero Python / Zero FTP / Zero rclone)
- `src/gdrive_client.hpp/.cpp`: Native WinHTTP + Winsock2 + OpenSSL 3 Google Drive API v3 & OAuth 2.0 PKCE (S256) loopback client.
- `src/crypt15_decrypt.hpp/.cpp`: Native OpenSSL 3 HMAC-SHA256 + AES-256-GCM + protobuf header + zlib `.crypt15` decryptor.
- `src/db_guard.hpp/.cpp`: Corporate-grade anti-corruption SQLite3 engine (WAL + `synchronous=FULL` + CRC32-verified JSONL transaction log + rolling SHA-256 online snapshots + 4-tier zero-data-loss self-healing).
- `src/vault_engine.hpp/.cpp`: Multi-threaded (`std::jthread`) cloud-to-cloud sync, zero-duplicate Drive adoption, non-destructive `_Database_Archive/`, server-side refiling, and offsite `_Vault_State_Backup/`.
- `src/main_window.hpp/.cpp` + `src/main.cpp`: Full dark-slate + emerald-green Qt 6 Widgets UI with custom scrollbars, dual Window + System Tray icon, UAC Admin toggle, live ETA, sortable Explorer with right-click column header checkboxes (all 14 WhatsApp DB columns), and `DriveFolderPickerDialog`.
