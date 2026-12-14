# Changelog

## [v4.2.2] — 2026-12-14
### Fixed
- **Crash-Proof Auto-DL Logging & ThreadingHTTPServer:** `run_autodl_cycle()` now logs start, early-return reasons, per-torrent WebUI failures, and completion summaries directly to `nyaasi_plugin.log`, catches per-torrent errors cleanly instead of crashing `/api/autodl/run`, and upgrades Control Center to `ThreadingHTTPServer` (#40).
- **qBittorrent v5.x CSRF Headers:** `QBittorrentWebAPIClient._request()` now sends `Origin` and `Referer` matching `AUTODL_QBT_URL` so qBittorrent v5.x CSRF protection never rejects `POST /api/v2/torrents/add` or `/stop` with `HTTP 403` (#41).
- **GUI Error Toast Visibility:** `runAutoDlNow()` now displays the exact `res.error` reason in the red toast notification when `!res.ok` (#42).

## [v4.2.1] — 2026-12-14
### Fixed
- **qBittorrent v5.x Localhost Auth Bypass (`HTTP 204`):** `QBittorrentWebAPIClient.login()` now probes `GET /api/v2/app/version` first (auto-detecting localhost/whitelisted-IP auth bypass without calling `/api/v2/auth/login`) and accepts `HTTP 204 No Content` from `/api/v2/auth/login` as authenticated (#38).
- **WinSW Pre-XML Status Timestamp Display:** `WinSWServiceManager.get_status()` now returns `NOT_INSTALLED` immediately when `NyaasiAutoDownloaderService.xml` is not yet generated and filters timestamped `FATAL`/`ERROR` diagnostic lines out of status badge parsing (#39).

## [v4.2-lbbdsa-verified] — 2026-12-14
- Upgraded `apps/qbittorrent-nyaasi-anilist/nyaasi.py` (`#VERSION: 4.2`) and `NyaasiControlCenter.exe` (`v4.2`) (fixes #34, #35, #36, #37):
  - **Zero-Future-Error AniList Auto-Downloader Engine (#34):** Pure-stdlib daemon (`--daemon` / `--autodl-once`) reusing `AniListTitleMatcher`, Nyaa.si mirror fetcher, DPAPI (`CRYPTPROTECT_LOCAL_MACHINE`) credentials, and canonical Release-Slot ledger `(anilist_id, episode, group, stream_source, codec, audio_profile)` pushing directly to qBittorrent WebUI API (`/api/v2/*`).
  - **Optional Automatic Supersede & Cleanup Policy (#35):** Strictly **OPTIONAL** (`AUTODL_SUPERSEDE_ENABLED = False` by default) in `nyaasi_config.json` and `NyaasiControlCenter` GUI, supporting `quarantine` (`_Superseded`), `tag_only`, and `delete` when enabled while leaving prior torrents untouched when disabled.
  - **Auto-Stop Seeding Policy (#36):** Automatically detects seeding states (`uploading`, `stalledUP`, `queuedUP`, `forcedUP`, `checkingUP`) via qBittorrent WebUI API and invokes `/api/v2/torrents/stop` (with automatic qBittorrent v4 `/api/v2/torrents/pause` fallback), plus a 1-click `Stop All Seeds Now` action in the GUI.
  - **Integrated WinSW Windows Service Manager (#37):** Built directly into `NyaasiControlCenter.exe` (`Auto-DL & WinSW` tab: Install, Start, Stop, Restart, Uninstall, Refresh, auto-generated `NyaasiAutoDownloaderService.xml`, UAC elevation) and bundled with official `WinSW-x64.exe` (`v2.15.0`) as `NyaasiAutoDownloaderService.exe`.

## [v3.3-lbbdsa-verified] — 2026-12-06
- Hardened `apps/qbittorrent-nyaasi-anilist/nyaasi.py` (`v3.3`): routed single-word Latin titles (`Another`, `Monster`, `Orange`, `Gate`, etc.) into exact-only head/segment matching (`[exact-word]`) to eliminate multi-word isekai substring collisions (#5).
- Verified 12/12 Windows qBittorrent `v5.3.1` LBBDSA stress scenarios (471 live torrents, 0 FP / 0 FN) and removed stale root report from `Master`.

## [2026-12-06]
- Structured `Application-Development-Laboratory-Repository` as a general-purpose multi-application development & LBBDSA testing laboratory (`apps/<app-slug>/` modular layout + path-scoped CI/CD + permanent cache branches).
- Added Module #1: `apps/qbittorrent-nyaasi-anilist/` (`nyaasi.py` v3.2) with Windows VM qBittorrent LBBDSA workflow (`qbt_windows_lbbdsa.yml`) and permanent branches (`qbt-install-cache`, `qbt-settings-cache`, `qbt-lbbdsa-logs`).
- Upgraded `apps/qbittorrent-nyaasi-anilist/` to **`v3.4`** (fixes #11): fixed `NyaasiParser` HTML title truncation when Nyaa.si serves unescaped quotes in `<a title="...">` (recovering all 5 `[Judas] Kashita Maryoku wa ...` releases) and sanitized literal `|` characters before `prettyPrinter()`.
- Upgraded `apps/qbittorrent-nyaasi-anilist/` to **`v3.5`** (fixes #13): added 7-trigger Fail-Fast qBittorrent UI Alarm System (`ENABLE_UI_ALARM_SYSTEM`, `ENABLE_UNMATCHED_ADVISORY_ALARM`, `ALARM_ABORT_ON_CRITICAL`) that halts fetching immediately and renders prominent alarm/action banners directly inside qBittorrent's Search UI on outages, rate limits, HTML schema changes, Cloudflare blocks, missing AniList auth/cache, malformed date filters, un-added franchise seasons, close near-misses, or unexpected runtime exceptions.
