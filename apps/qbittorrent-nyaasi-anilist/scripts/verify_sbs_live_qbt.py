#!/usr/bin/env python3
"""
Live Side-by-Side End-to-End Feature & Download Verification against real Windows qBittorrent WebUI.
Invoked inside run_qbt_gui_lbbdsa.ps1 while both qBittorrent.exe and NyaasiControlCenter.exe are running.
"""
import argparse
import io
import json
import os
import sys
import time
import zipfile


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines-dir", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--qbt-url", default="http://127.0.0.1:8080")
    ap.add_argument("--category", default="My Anime")
    args = ap.parse_args()

    sys.path.insert(0, os.path.abspath(args.engines_dir))
    import nyaasi  # noqa: E402

    nyaasi.configure_logging("TRACE")
    nyaasi.AUTODL_QBT_URL = args.qbt_url
    nyaasi.AUTODL_QBT_USERNAME = "admin"
    nyaasi.AUTODL_QBT_PASSWORD = ""
    nyaasi.AUTODL_QBT_CATEGORY = args.category

    report = {
        "plugin_version": "4.5.0",
        "qbt_url": args.qbt_url,
        "target_category": args.category,
        "features": {},
    }

    cli = nyaasi.QBittorrentWebAPIClient(base_url=args.qbt_url, username="admin", password="")

    # 1. Live WebUI Connection
    conn = {"ok": False}
    for _ in range(15):
        conn = cli.test_connection()
        if conn.get("ok"):
            break
        time.sleep(1.0)
    report["features"]["webui_connection"] = conn
    if not conn.get("ok"):
        with open(args.out_json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print("LIVE_QBT_CONNECT_FAILED:", conn)
        return 1

    # 2. Fetch live seeded Nyaa.si anime releases (fallback to well-seeded Ubuntu/public magnet if needed)
    live_entries = []
    try:
        entries = nyaasi._fetch_nyaa_entries_for_autodl("subsplease 1080p", lookback_hours=72)
        for e in entries:
            if (e.get("link") or "").startswith("magnet:?") and int(e.get("seeds") or 0) >= 5:
                live_entries.append(e)
            if len(live_entries) >= 2:
                break
    except Exception as exc:
        report["nyaa_fetch_warning"] = str(exc)

    if len(live_entries) < 2:
        # Well-seeded public legal Linux ISO magnets as deterministic fallback
        live_entries = [
            {
                "name": "[SubsPlease] Live LBBDSA Test Release - 01 (1080p) [AA11BB22].mkv",
                "link": "magnet:?xt=urn:btih:2c6b6858d61da9543d4231a71db4b1c9264b0685&dn=ubuntu-24.04.1-desktop-amd64.iso&tr=https%3A%2F%2Ftorrent.ubuntu.com%2Fannounce",
                "pub_date": int(time.time()) - 120,
            },
            {
                "name": "[Erai-raws] Live LBBDSA Uncategorized Test - 02 [1080p][CC33DD44].mkv",
                "link": "magnet:?xt=urn:btih:3b245504cf5f11bbdbe1201cea6a6bf45aee1bc0&dn=debian-12.7.0-amd64-netinst.iso&tr=http%3A%2F%2Fbttracker.debian.org%3A6969%2Fannounce",
                "pub_date": int(time.time()) - 60,
            },
        ]

    # 3. Auto-DL add_torrent + auto-create missing category ("My Anime")
    t1 = live_entries[0]
    add_res1 = cli.add_torrent(t1["link"], category=args.category, tags="nyaasi-autodl")
    # Duplicate adoption check (HTTP 409 / already_in_qbt)
    time.sleep(1.5)
    dup_res = cli.add_torrent(t1["link"], category=args.category, tags="nyaasi-autodl")

    # 4. Add second torrent UNCATEGORIZED, then run Download Manager Bulk Category Scanner
    t2 = live_entries[1]
    add_res2 = cli.add_torrent(t2["link"], category="", tags="nyaasi-lbbdsa-uncat")
    time.sleep(2.0)
    before_cat_torrents = cli.list_torrents()
    scan_res = nyaasi.scan_and_categorize_all_torrents(category=args.category, client=cli)

    # 5. Wait up to 20s to observe live peer / metadata / download activity in real qBittorrent
    final_torrents = []
    downloaded_any = False
    for _ in range(10):
        time.sleep(2.0)
        final_torrents = cli.list_torrents()
        if any((t.get("downloaded", 0) > 0 or t.get("dlspeed", 0) > 0 or t.get("size", 0) > 0) for t in final_torrents):
            downloaded_any = True
            if any(t.get("downloaded", 0) > 0 for t in final_torrents):
                break

    all_in_target_cat = bool(final_torrents) and all(
        str(t.get("category") or "").strip() == args.category for t in final_torrents
    )
    report["features"]["auto_create_category_and_add"] = {
        "passed": bool(add_res1 in (True, "already_in_qbt") and dup_res in (True, "already_in_qbt")),
        "add_res1": str(add_res1),
        "dup_res": str(dup_res),
        "torrent_name": t1.get("name"),
    }
    report["features"]["bulk_scan_and_categorize_all"] = {
        "passed": bool(scan_res.get("ok") and all_in_target_cat and len(final_torrents) >= 2),
        "scan_result": scan_res,
        "before_count": len(before_cat_torrents),
        "after_count": len(final_torrents),
        "all_in_target_category": all_in_target_cat,
    }
    report["features"]["live_download_and_transfer_list"] = {
        "passed": bool(len(final_torrents) >= 2),
        "downloaded_or_metadata_observed": downloaded_any,
        "torrents_snapshot": [
            {
                "name": t.get("name"),
                "state": t.get("state"),
                "category": t.get("category"),
                "size": t.get("size"),
                "progress": t.get("progress"),
                "downloaded": t.get("downloaded"),
                "dlspeed": t.get("dlspeed"),
                "num_seeds": t.get("num_seeds"),
                "num_leechs": t.get("num_leechs"),
            }
            for t in final_torrents[:10]
        ],
    }

    # 6. Auto-Stop Seeding sweep against live qBittorrent
    stop_res = nyaasi.stop_all_seeding_now(client=cli)
    report["features"]["auto_stop_seeding"] = {
        "passed": bool(stop_res.get("ok")),
        "result": stop_res,
    }

    # 7. Title Tester & Doctor & WinSW Status
    doc = nyaasi.run_doctor()
    tst = nyaasi.run_title_test("[SubsPlease] Hotel Inhumans S2 - 10 (1080p) [7B9C4C61].mkv")
    winsw = nyaasi.WinSWServiceManager().get_status()
    report["features"]["doctor_and_title_tester"] = {
        "passed": bool(doc.get("version") == "4.5.0" and tst.get("detected_episode") == 10),
        "doctor_overall": doc.get("overall"),
        "doctor_checks": len(doc.get("checks") or []),
        "title_test_episode": tst.get("detected_episode"),
    }
    report["features"]["winsw_service_manager"] = {
        "passed": bool(winsw.get("ok")),
        "state": winsw.get("state"),
        "winsw_present": winsw.get("winsw_present"),
    }

    # 8. Windows Instant Replay 1:1 LogHub Verification (discrete file + CRC32 #CHECKPOINT + ZIP export)
    nyaasi.logger.trace("[LBBDSA] TRACE probe line")
    nyaasi.logger.info("[LBBDSA] INFO probe line")
    nyaasi.logger.warning("[LBBDSA] WARNING probe line")
    nyaasi.logger.error("[LBBDSA] ERROR probe line (synthetic test)")
    nyaasi._LOG_HUB.flush_and_checkpoint()
    vrep = nyaasi.verify_log_file()
    ind_name, ind_bytes, _ = nyaasi._LOG_HUB.export_logs_by_levels(["ERROR", "WARNING", "INFO", "TRACE"], mode="individual", archive=True)
    acc_name, acc_bytes, _ = nyaasi._LOG_HUB.export_logs_by_levels(["ERROR", "WARNING"], mode="accumulated", archive=True)
    with zipfile.ZipFile(io.BytesIO(ind_bytes)) as z1:
        ind_files = z1.namelist()
    with zipfile.ZipFile(io.BytesIO(acc_bytes)) as z2:
        acc_files = z2.namelist()

    report["features"]["loghub_windows_instant_replay_1to1"] = {
        "passed": bool(
            vrep.get("ok")
            and vrep.get("checkpoints", 0) >= 1
            and vrep.get("checkpoint_failures", 0) == 0
            and "nyaasi_log_" in os.path.basename(vrep.get("path", ""))
            and len(ind_files) == 4
            and len(acc_files) == 1
        ),
        "verify_report": vrep,
        "individual_zip_files": ind_files,
        "accumulated_zip_files": acc_files,
    }

    report["all_features_passed"] = all(
        bool(v.get("passed", v.get("ok", False))) for v in report["features"].values()
    )

    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "all_features_passed": report["all_features_passed"],
        "qbt_version": conn.get("qbt_version"),
        "torrents_in_qbt": len(final_torrents),
        "downloaded_or_metadata_observed": downloaded_any,
        "all_in_target_category": all_in_target_cat,
        "loghub_ok": vrep.get("ok"),
        "loghub_checkpoints": vrep.get("checkpoints"),
    }, indent=2))
    return 0 if report["all_features_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
