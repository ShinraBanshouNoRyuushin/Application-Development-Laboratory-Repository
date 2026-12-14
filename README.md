# Control Division — Hybrid CI Mail Bridge v1.0.0

Zero-cooldown **Windows IMAP IDLE Daemon + Chrome/Edge MV3 Extension** that partners with your existing cloud Gemini email trigger:

- **Desktop Active or Screen-Off (`ES_SYSTEM_REQUIRED` default):** Gmail `IMAP IDLE` pushes matching `from:notifications@github.com cc:ci_activity@noreply.github.com` emails to your pinned Control Division Gemini tab in **< 1–3 seconds** — completely bypassing the ~10–15 minute internal schedule cooldown.
- **Desktop Offline / True S3 Sleep:** The daemon disconnects cleanly, auto-reconnects on wake, and your existing cloud Gemini email trigger stays alive as automatic fallback.
- **Zero Duplicates:** Local `seen_uids.json` + shared Control Division dedupe ledger (`ci_routed_ledger.py`) ensure no CI email is ever routed twice.

## Quick Setup (Windows)

1. **Create a Google App Password** at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) (requires 2-Step Verification enabled; make sure IMAP is enabled in Gmail Settings -> Forwarding and POP/IMAP).
2. **Run `setup_and_run.bat`** — creates `.venv`, installs `Pillow` + `pystray`, generates dual-surface icons, and launches the Control Division Hybrid Bridge dashboard (encrypted via Windows DPAPI when saved).
3. **Load the Browser Extension (`extension/`):**
   - Open `chrome://extensions` or `edge://extensions` -> enable **Developer Mode** -> click **Load unpacked** -> select the `extension/` folder.
   - Open your **Chat - GitHub - Google Drive Control Division** tab -> click the extension icon -> click **Pin Current Tab as Control Division**.
4. **Power Mode Toggle:** Defaults to **Display-Off System-Awake (`ES_SYSTEM_REQUIRED`)** so your monitor can turn off and lock while IMAP IDLE stays live. Toggle to **Allow S3 Sleep (Cloud Fallback)** anytime from the dashboard or system tray menu.
