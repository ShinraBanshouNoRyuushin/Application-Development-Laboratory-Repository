# Master Live-Verification VM Hub (`master-live-vm-hub`)

Canonical **Control Division SOP v1.42** blueprint for on-demand, ToS-compliant, single-instance Master & 5th-Hour Relay Live-Verification VMs.

## Core Guarantees
1. **Strict Global Single-Instance Enforcement (Cross-OS):** At most **1 Master VM** and **1 New Relay VM** (during 5th-hour warm baton-pass only) can ever run globally across `windows-latest`, `ubuntu-latest`, and `macos-latest`, enforced via `Private-Control-Repository` (`live-vm-session/global_vm_lease.json`).
2. **100% GitHub Terms of Service & Acceptable Use Compliance:**
   - **Repo-Bound Execution:** Each public project repository (`Somethinggram`, `Windows-Instant-Replay`, `Yomitan-Desktop`, `VIRUS`, `VOID`, etc.) executes its own Actions runner for its own codebase (unlimited free public minutes + 100% compliant with GitHub Actions' repository-association clause); this branch serves lab/uncategorized projects and hosts the canonical reusable blueprint.
   - **Zero Remote Desktop (RDP/SSH/VNC):** Strictly automated HTTPS polling against private queues.
   - **Idle Auto-Sleep + Max Relay Depth:** Auto-checkpoints and exits after 20–30 min idle, capped at `MAX_RELAY_CHAIN = 2` per active user session.
   - **Zero Sensitive Data in Public Logs:** Command queues, patches, tokens, and screenshots commute strictly via `Private-Control-Repository`.
3. **Mandatory Cross-Repo Issues & Releases Audit Posting:** Whenever full project compilation is triggered inside the Master VM, `scripts/master_vm_reporter.py` posts the complete Master VM Activity Ledger into the **Issues** and **Release** of the respective target repository.
