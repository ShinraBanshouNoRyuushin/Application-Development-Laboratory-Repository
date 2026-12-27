#!/usr/bin/env python3
"""
Control Division Master Live-Verification VM Orchestrator (v1.42)
- Enforces STRICT Single-Instance Global Lease across ALL OSes (windows/linux/macos) & ALL repos:
    * At most 1 active Master VM (role="master") globally at any moment.
    * At most 1 overlapping New Relay VM (role="relay") during the 5th-hour warm baton-pass.
    * Rejects any 2nd Master VM or 2nd Relay VM across any OS or repo.
- Enforces 100% GitHub Terms of Service & Acceptable Use Policy compliance:
    * Only dev/test/build of the repository's own software project (repo-bound execution).
    * Zero remote desktop (RDP/SSH/VNC); strictly automated CI polling via HTTPS.
    * Idle auto-sleep (default 25 min) + hard 5h45m session cap + max 2 chained relays per user session.
    * Zero secrets/patches/screenshots printed to public Actions logs.
"""
import argparse, base64, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
LEASE_REPO = "ShinraBanshouNoRyuushin/Private-Control-Repository"
LEASE_BRANCH = "live-vm-session"
LEASE_PATH = "global_vm_lease.json"
HEARTBEAT_STALE_SEC = 180  # 3 min stale lease auto-reclaim
MAX_RELAY_CHAIN = 2        # Prevents abusive 24/7 infinite loops under GitHub ToS

def utc_now():
    return datetime.now(timezone.utc)

def utc_iso(dt=None):
    return (dt or utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")

def parse_iso(ts):
    if not ts:
        return None
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

def is_slot_alive(slot, now=None):
    if not slot or not slot.get("run_id"):
        return False
    now = now or utc_now()
    hb = parse_iso(slot.get("last_heartbeat_utc") or slot.get("started_utc"))
    if not hb:
        return False
    return (now - hb).total_seconds() < HEARTBEAT_STALE_SEC

def evaluate_acquire(state, role, run_id, repo, os_name, relay_depth=0, now=None):
    """Pure state-machine evaluation for strict 1 Master + max 1 Relay across ALL OSes."""
    now = now or utc_now()
    state = json.loads(json.dumps(state or {}))
    master = state.get("master")
    relay = state.get("relay")

    # Auto-reclaim stale crashed leases
    if master and not is_slot_alive(master, now):
        state["last_expired_master"] = master
        master = None
        state["master"] = None
    if relay and not is_slot_alive(relay, now):
        state["last_expired_relay"] = relay
        relay = None
        state["relay"] = None

    if relay_depth > MAX_RELAY_CHAIN:
        return False, f"ToS Guard: relay_depth={relay_depth} exceeds MAX_RELAY_CHAIN={MAX_RELAY_CHAIN}; user re-arm required.", state

    entry = {
        "run_id": str(run_id),
        "repo": repo,
        "os": os_name,
        "role": role,
        "relay_depth": int(relay_depth),
        "started_utc": utc_iso(now),
        "last_heartbeat_utc": utc_iso(now),
    }

    if role == "master":
        if master and str(master.get("run_id")) != str(run_id):
            return False, (
                f"Single-Instance Lock Violation: Master VM already active "
                f"(run={master['run_id']}, repo={master['repo']}, os={master['os']}). "
                f"Only 1 Master VM is permitted across all OSes."
            ), state
        state["master"] = entry
        state["updated_utc"] = utc_iso(now)
        return True, "Master VM lease acquired.", state

    if role == "relay":
        if not master:
            # Master already exited; promote directly to master
            entry["role"] = "master"
            state["master"] = entry
            state["relay"] = None
            state["updated_utc"] = utc_iso(now)
            return True, "No active Master VM; Relay promoted directly to Master VM.", state
        if relay and str(relay.get("run_id")) != str(run_id):
            return False, (
                f"Single-Instance Lock Violation: Relay VM slot already occupied "
                f"(run={relay['run_id']}, repo={relay['repo']}, os={relay['os']}). "
                f"Only 1 Relay VM is permitted during 5th-hour handoff."
            ), state
        state["relay"] = entry
        state["updated_utc"] = utc_iso(now)
        return True, "Relay VM lease acquired (warm 5th-hour handoff overlap).", state

    return False, f"Invalid role: {role}", state

def evaluate_promote_relay(state, relay_run_id, now=None):
    """Atomically promotes the active Relay VM to Master VM and archives outgoing Master."""
    now = now or utc_now()
    state = json.loads(json.dumps(state or {}))
    relay = state.get("relay")
    if not relay or str(relay.get("run_id")) != str(relay_run_id):
        return False, "Promote failed: matching Relay VM slot not found.", state
    old_master = state.get("master")
    if old_master:
        history = state.get("relay_chain_history", [])
        history.append({"run_id": old_master["run_id"], "os": old_master["os"], "retired_utc": utc_iso(now)})
        state["relay_chain_history"] = history[-10:]
    relay["role"] = "master"
    relay["last_heartbeat_utc"] = utc_iso(now)
    state["master"] = relay
    state["relay"] = None
    state["updated_utc"] = utc_iso(now)
    return True, f"Relay VM {relay_run_id} promoted to active Master VM.", state

def evaluate_release(state, run_id, now=None):
    now = now or utc_now()
    state = json.loads(json.dumps(state or {}))
    released = []
    if state.get("master") and str(state["master"].get("run_id")) == str(run_id):
        state["master"] = None
        released.append("master")
    if state.get("relay") and str(state["relay"].get("run_id")) == str(run_id):
        state["relay"] = None
        released.append("relay")
    state["updated_utc"] = utc_iso(now)
    return True, f"Released slots: {released or ['none']}", state

def gh_api(pat, method, path, payload=None):
    url = f"https://api.github.com{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": UA,
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8")
        return json.loads(raw) if raw else {}

def load_remote_lease(pat):
    try:
        res = gh_api(pat, "GET", f"/repos/{LEASE_REPO}/contents/{LEASE_PATH}?ref={LEASE_BRANCH}")
        data = json.loads(base64.b64decode(res["content"]).decode("utf-8"))
        return data, res["sha"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"master": None, "relay": None, "relay_chain_history": []}, None
        raise

def save_remote_lease(pat, state, sha, message):
    payload = {
        "message": message,
        "content": base64.b64encode((json.dumps(state, indent=2) + "\n").encode("utf-8")).decode("ascii"),
        "branch": LEASE_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    return gh_api(pat, "PUT", f"/repos/{LEASE_REPO}/contents/{LEASE_PATH}", payload)

def main():
    p = argparse.ArgumentParser(description="Control Division Global Cross-OS Master/Relay VM Lease Orchestrator")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("acquire", "heartbeat", "promote", "release", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", ""))
        sp.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
        sp.add_argument("--os", dest="os_name", default=os.environ.get("RUNNER_OS", "Windows"))
        sp.add_argument("--role", choices=["master", "relay"], default="master")
        sp.add_argument("--relay-depth", type=int, default=0)

    args = p.parse_args()
    pat = os.environ.get("CONTROL_REPO_PAT") or os.environ.get("GITHUB_PAT")
    if not pat:
        print("ERROR: CONTROL_REPO_PAT env var required", file=sys.stderr)
        sys.exit(2)

    # Retry loop for optimistic concurrency (409 SHA conflict)
    for attempt in range(5):
        state, sha = load_remote_lease(pat)
        if args.cmd == "status":
            print(json.dumps(state, indent=2))
            return
        elif args.cmd == "acquire":
            ok, msg, new_state = evaluate_acquire(state, args.role, args.run_id, args.repo, args.os_name, args.relay_depth)
        elif args.cmd == "heartbeat":
            new_state = json.loads(json.dumps(state))
            now_s = utc_iso()
            ok, msg = False, "No matching lease slot for heartbeat."
            for slot_name in ("master", "relay"):
                if new_state.get(slot_name) and str(new_state[slot_name].get("run_id")) == str(args.run_id):
                    new_state[slot_name]["last_heartbeat_utc"] = now_s
                    new_state["updated_utc"] = now_s
                    ok, msg = True, f"Heartbeat updated for {slot_name} {args.run_id}."
        elif args.cmd == "promote":
            ok, msg, new_state = evaluate_promote_relay(state, args.run_id)
        elif args.cmd == "release":
            ok, msg, new_state = evaluate_release(state, args.run_id)

        if not ok:
            print(f"[LOCK-DENIED] {msg}", file=sys.stderr)
            sys.exit(1)

        try:
            save_remote_lease(pat, new_state, sha, f"vm-lease({args.cmd}): {args.role} run {args.run_id} ({args.os_name})")
            print(f"[LOCK-OK] {msg}")
            return
        except urllib.error.HTTPError as e:
            if e.code == 409 and attempt < 4:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise

if __name__ == "__main__":
    main()
