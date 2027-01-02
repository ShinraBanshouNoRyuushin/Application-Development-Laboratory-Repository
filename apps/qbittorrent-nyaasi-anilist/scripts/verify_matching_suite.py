#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12-Scenario Absolute-Limit Stress Test & Programmatic LBBDSA Suite for nyaasi.py."""

import concurrent.futures
import json
import os
import subprocess
import sys
import time
import urllib.parse


import re

_BOLD_TO_ASCII = str.maketrans("𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗", "0123456789")
_BADGE_ALT = r'(?:\[\u2605\]|🌟|⭐|★|✅|📌|⏸️|⏸|🔁|❌)'
_DISPLAY_PREFIX_RE = re.compile(
    r'^(?:#\s+(?:\[([0-9𝟎-𝟗]+)\]\s+)?' + _BADGE_ALT + r'\s+|'
    r'(?:' + _BADGE_ALT + r'\s+)?\[([0-9𝟎-𝟗]+)\]\s+|'
    + _BADGE_ALT + r'\s+)'
)
_PROGRESS_SUFFIX_RE = re.compile(r'\s+\[Ep\s+\d+/[^\]]+\]$')

def strip_display_prefix(name):
    s = _DISPLAY_PREFIX_RE.sub('', name or '', count=1)
    return _PROGRESS_SUFFIX_RE.sub('', s)

def extract_seq_index(name):
    m = _DISPLAY_PREFIX_RE.match(name or '')
    if not m:
        return None
    raw_num = m.group(1) or m.group(2)
    return int(raw_num.translate(_BOLD_TO_ASCII)) if raw_num else None

def is_auto_selected_row(name, badge, pin_top=True):
    s = name or ''
    badges = (badge, '🌟', '✅', '📌', '⏸️', '🔁', '❌', '⭐', '★')
    if pin_top:
        return s.startswith('# ') and any((b + ' ') in s[:28] for b in badges if b)
    return any(s.startswith(b + ' ') for b in badges if b)

def run_nova2_query(nova2_path, engines_dir, query, timeout_sec=180):
    """Run a real live search through qBittorrent's native nova2.py engine."""
    cmd = [sys.executable, nova2_path, "nyaasi", "all", query]
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    t0 = time.time()
    proc = subprocess.run(
        cmd,
        cwd=engines_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        env=env,
    )
    elapsed = time.time() - t0
    rows = []
    for line in proc.stdout.splitlines():
        if "|" in line:
            parts = line.split("|")
            if len(parts) >= 2:
                rows.append({
                    "link": parts[0].strip(),
                    "name": urllib.parse.unquote(parts[1].strip()),
                    "size": parts[2].strip() if len(parts) > 2 else "",
                    "pub_date": parts[7].strip() if len(parts) > 7 else "",
                })
    return {
        "query": query,
        "returncode": proc.returncode,
        "elapsed_sec": round(elapsed, 2),
        "count": len(rows),
        "names": [r["name"] for r in rows],
        "stderr": proc.stderr.strip()[:1000],
    }


def main():
    app_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    engines_dir = os.environ.get("QBT_ENGINES_DIR", "")
    nova2_path = os.environ.get("QBT_NOVA2_PATH", "")
    out_report = os.environ.get("LBBDSA_REPORT_PATH", os.path.join(app_root, "lbbdsa_programmatic_report.json"))

    if engines_dir and os.path.isdir(engines_dir):
        sys.path.insert(0, engines_dir)
    else:
        sys.path.insert(0, app_root)

    import nyaasi

    report = {
        "plugin_version": getattr(nyaasi, "_ANILIST_USER_AGENT", "unknown"),
        "python_version": sys.version,
        "platform": sys.platform,
        "deterministic_replay": {},
        "edge_case_unit_tests": {},
        "adversarial_and_concurrency": {},
        "live_stress_searches": [],
        "live_pair_audits": {},
        "all_passed": False,
    }

    with open(os.path.join(app_root, "test_data", "nyaasi_anilist_cache.json"), encoding="utf-8") as f:
        cache = json.load(f)
    with open(os.path.join(app_root, "test_data", "logged_torrents_2026_12_05_06.json"), encoding="utf-8") as f:
        gt = json.load(f)

    t0 = time.time()
    matcher = nyaasi.AniListTitleMatcher(cache)
    build_ms = round((time.time() - t0) * 1000, 1)

    # 1. Deterministic 170-torrent replay (2026-12-05 + 2026-12-06)
    t1 = time.time()
    failures = []
    match_cnt = 0
    skip_cnt = 0
    for item in gt:
        sc, term = matcher.match_details(item["name"])
        actual = "MATCH" if sc >= matcher.threshold_pct else "SKIP"
        if actual == "MATCH":
            match_cnt += 1
        else:
            skip_cnt += 1
        if actual != item["expected"]:
            failures.append({
                "day": item["day"], "name": item["name"],
                "expected": item["expected"], "actual": actual,
                "score": sc, "term": term,
            })
    report["deterministic_replay"] = {
        "total": len(gt), "matches": match_cnt, "skips": skip_cnt,
        "failures": failures, "passed": len(failures) == 0,
        "matcher_build_ms": build_ms, "replay_ms": round((time.time() - t1) * 1000, 1),
    }

    # 2. S07-S09 Edge-Case & Adversarial Unit Tests
    u = {}
    sc_mrm, t_mrm = matcher.match_details("[ToonsHub] Magic Repo Man S01E10 1080p BILI WEB-DL AAC2.0 H.265 (Multi-Subs)")
    u["S07_colon_prefix_magic_repo_man"] = {"passed": sc_mrm == 100.0, "score": sc_mrm, "term": t_mrm}

    m_alias = nyaasi.AniListTitleMatcher(cache, custom_aliases=("BrandNewShorthandX",))
    sc_al, t_al = m_alias.match_details("[SubsPlease] BrandNewShorthandX - 01 (1080p) [ABCDEF12].mkv")
    u["S07_custom_alias_override"] = {"passed": sc_al == 100.0, "score": sc_al, "term": t_al}

    sc_jj1, _ = matcher.match_details("[Erai-raws] JoJo no Kimyou na Bouken: Steel Ball Run - 12 [1080p NF WEB-DL AVC AAC][MultiSub][26992A95]")
    sc_jj2, _ = matcher.match_details("[ToonsHub] JoJos Bizarre Adventure S06E12 1080p NF WEB-DL MULTi AAC2.0 H.264 (JoJo no Kimyou na Bouken: Steel Ball Run, Multi-Audio, Multi-Subs)")
    sc_tr4, _ = matcher.match_details("[ToonsHub] Tokyo Revengers S04E10 1080p UNCENSORED DSNP WEB-DL MULTi AAC2.0 H.264 (Multi-Audio, Multi-Subs)")
    u["S07_multi_season_franchise_guard"] = {
        "passed": sc_jj1 < 90.0 and sc_jj2 < 90.0 and sc_tr4 < 90.0,
        "jojo_erai": sc_jj1, "jojo_toonshub": sc_jj2, "tokyo_revengers_s04": sc_tr4,
    }

    sc_ap, _ = matcher.match_details("[ToonsHub] The Apothecary Diaries S03E10 1080p CR WEB-DL AAC2.0 H.264 (Kusuriya no Hitorigoto, Multi-Subs)")
    sc_cote, _ = matcher.match_details("[ToonsHub] Classroom of the Elite S04E04 1080p CR WEB-DL MULTi DDP2.0 H.264 (Youkoso Jitsuryoku Shijou Shugi no Kyoushitsu e, Multi-Audio, Multi-Subs)")
    u["S07_current_multi_season_preserved"] = {"passed": sc_ap == 100.0 and sc_cote == 100.0, "apothecary": sc_ap, "cote": sc_cote}

    sc_ranma, _ = matcher.match_details("[Erai-raws] Ranma 1/2 (2024) 3rd Season - 10 [1080p NF WEB-DL AVC AAC][MultiSub][EA776D26]")
    sc_sao_ok, _ = matcher.match_details("[SubsPlease] SAO - 01 (1080p) [ABCDEF12].mkv")
    sc_sao_no, _ = matcher.match_details("[SubsPlease] Tales of Sao Paulo - 01 (1080p) [ABCDEF12].mkv")
    sc_mao_no, _ = matcher.match_details("[SubsPlease] Mao Zedong Documentary - 01 (1080p) [ABCDEF12].mkv")
    sc_crc_no, _ = matcher.match_details("[Unknown] Random Unrelated Show - 02 [1080p H.265 AAC2.0][26E92830].mkv")
    u["S08_short_numeric_crc_collision_guard"] = {
        "passed": (sc_ranma == 0.0 and "2" not in matcher._latin_short and sc_sao_ok == 100.0
                   and sc_sao_no == 0.0 and sc_mao_no == 0.0 and sc_crc_no == 0.0),
        "ranma": sc_ranma, "sao_ok": sc_sao_ok, "sao_no": sc_sao_no, "mao_no": sc_mao_no, "crc_no": sc_crc_no,
    }

    m_block = nyaasi.AniListTitleMatcher(cache, blocklist=("Magical Explorer",))
    sc_blk, _ = m_block.match_details("[SubsPlease] Magical Explorer - 10 (1080p) [ABCDEF12].mkv")
    u["S08_blocklist_override"] = {"passed": sc_blk == 0.0, "score": sc_blk}

    # Edge Case 3C (discovered in Phase 1 Stress Sniffing): Single-word Latin titles ('Another')
    sc_an_ok, _ = matcher.match_details("[SubsPlease] Another - 01 (1080p) [ABCDEF12].mkv")
    sc_an_fp, _ = matcher.match_details("[Judas] Unrelated Cooking Adventure in Another World - S01E01 [1080p].mkv")
    sc_shinja, term_shinja = matcher.match_details("[Judas] Shinja Zero no Megami-sama to Hajimeru Isekai Kouryaku (Full Clearing Another World under a Goddess with Zero Believers) - S01E04 [1080p].mkv")
    u["S08_single_word_another_collision_guard"] = {
        "passed": (sc_an_ok == 100.0 and sc_an_fp == 0.0 and sc_shinja == 100.0 and "205896" in term_shinja),
        "another_exact": sc_an_ok, "another_unrelated_fp": sc_an_fp, "shinja_term": term_shinja,
    }

    m_uni = nyaasi.AniListTitleMatcher([
        "Hyouken no Majutsushi ga Sekai wo Suberu II",
        "Dan Da Dan",
        "Tōkyō Ghoul",
    ])
    sc_u1, _ = m_uni.match_details("[Erai-raws] Hyouken no Majutsushi ga Sekai o Suberu II - 09 [1080p CR WEB-DL AVC AAC][678DDCE5]")
    sc_u2, _ = m_uni.match_details("[SubsPlease] DanDaDan - 05 (1080p) [1234ABCD].mkv")
    sc_u3, _ = m_uni.match_details("[Judas] Tokyo Ghoul - 01 [1080p][HEVC x265 10bit].mkv")
    u["S09_romaji_diacritic_compact_unicode"] = {
        "passed": sc_u1 == 100.0 and sc_u2 == 100.0 and sc_u3 == 100.0,
        "wo_vs_o": sc_u1, "dandadan_compact": sc_u2, "diacritic_macron": sc_u3,
    }
    report["edge_case_unit_tests"] = u

    # 3. S10 Concurrency Load Stress (8 threads x 1,000 torrents) + S11 Adversarial Input Resilience
    stress_names = [item["name"] for item in gt] * 6  # 1,020 torrents
    fresh_matcher = nyaasi.AniListTitleMatcher(cache)
    t_conc = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        res_cold = list(ex.map(fresh_matcher.match_score, stress_names))
    cold_ms = round((time.time() - t_conc) * 1000, 1)
    t_warm = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        res_warm = list(ex.map(fresh_matcher.match_score, stress_names))
    warm_ms = round((time.time() - t_warm) * 1000, 1)

    # S11: Malformed dates, shell metacharacters, 500-char title, empty cache
    q_bad, min_bad, max_bad = nyaasi.parse_search_filters("subsplease -f 99-99-2026 -t notadate")
    q_rev, min_rev, max_rev = nyaasi.parse_search_filters("subsplease -t 2026-12-06 06:00 -f 2026-12-05 18:00")
    long_title = "[Group] " + ("VeryLongUnrelatedTitleWord " * 20) + "- 01 [1080p].mkv"
    sc_long = matcher.match_score(long_title)
    sc_meta = matcher.match_score("; | & $ () [] {} ' \" \\ <script>alert(1)</script>")
    empty_m = nyaasi.AniListTitleMatcher({})
    sc_empty = empty_m.match_score("[SubsPlease] Magical Explorer - 10 (1080p).mkv")

    adv_ok = (
        res_cold == res_warm
        and len(res_cold) == len(stress_names)
        and min_rev is not None and max_rev is not None and min_rev < max_rev
        and sc_long == 0.0 and sc_meta == 0.0 and (not empty_m) and sc_empty == 0.0
    )
    report["adversarial_and_concurrency"] = {
        "S10_threads": 8, "S10_torrents": len(stress_names),
        "S10_cold_ms": cold_ms, "S10_warm_ms": warm_ms,
        "S10_deterministic_equal": res_cold == res_warm,
        "S11_invalid_date_safe": (min_bad is None and max_bad is None),
        "S11_reversed_iso_subday_ok": (min_rev is not None and max_rev is not None and min_rev < max_rev),
        "S11_500char_and_metachar_safe": (sc_long == 0.0 and sc_meta == 0.0),
        "S11_empty_cache_safe": (not empty_m and sc_empty == 0.0),
        "passed": adv_ok,
    }

    # 4. S01-S06 Live Complex Searches through real Windows qBittorrent nova2.py
    live_ok = True
    if nova2_path and os.path.isfile(nova2_path) and engines_dir and os.path.isdir(engines_dir):
        from datetime import datetime, timedelta, timezone
        _now_utc = datetime.now(timezone.utc)
        _d0 = _now_utc.strftime("%d-%m-%Y")
        _d1 = (_now_utc - timedelta(days=1)).strftime("%d-%m-%Y")
        _d2 = (_now_utc - timedelta(days=2)).strftime("%d-%m-%Y")
        _d7 = (_now_utc - timedelta(days=7)).strftime("%d-%m-%Y")
        _d30 = (_now_utc - timedelta(days=30)).strftime("%d-%m-%Y")
        _d35 = (_now_utc - timedelta(days=35)).strftime("%d-%m-%Y")
        _iso_hi = _now_utc.strftime("%Y-%m-%d 06:00")
        _iso_lo = (_now_utc - timedelta(days=1)).strftime("%Y-%m-%d 18:00")
        live_queries = [
            ("S01_7day_no_al", f"erai-raws | subsplease | toonshub | varyg 1080p -batch -f {_d0} -t {_d7}"),
            ("S01_7day_with_al", f"erai-raws | subsplease | toonshub | varyg 1080p -al -batch -f {_d0} -t {_d7}"),
            ("S02_batch_no_al", f"erai-raws | subsplease | toonshub | varyg 1080p batch -f {_d0} -t {_d30}"),
            ("S02_batch_with_al", f"erai-raws | subsplease | toonshub | varyg 1080p -al batch -f {_d0} -t {_d30}"),
            ("S03_subday_iso_reversed_al", f"erai-raws | subsplease | toonshub | varyg 1080p -al -batch -t {_iso_hi} -f {_iso_lo}"),
            ("S04_today_no_al", f"-f {_d0}"),
            ("S04_bare_al_default", f"-al -f {_d0}"),
            ("S05_deep_30d_bisect_al", f"subsplease 1080p -al -f {_d30} -t {_d35}"),
            ("S06_judas_ember_asw_no_al", f"judas | ember | asw 1080p -f {_d0} -t {_d30}"),
            ("S06_judas_ember_asw_with_al", f"judas | ember | asw 1080p -al -f {_d0} -t {_d30}"),
            ("I14_dec6_7_with_al", f"erai-raws | subsplease | toonshub | varyg 1080p -al -batch -f {_d0} -t {_d1}"),
            ("I14_dec5_6_with_al", f"erai-raws | subsplease | toonshub | varyg 1080p -al -batch -f {_d1} -t {_d2}"),
            ("I14_dec5_6_no_al", f"erai-raws | subsplease | toonshub | varyg 1080p -batch -f {_d1} -t {_d2}"),
        ]
        by_key = {}
        for idx_q, (key, q) in enumerate(live_queries):
            if idx_q > 0:
                time.sleep(2.0)
            res = run_nova2_query(nova2_path, engines_dir, q)
            if "Too Many Requests" in (res.get("stderr") or ""):
                time.sleep(10.0)
                res = run_nova2_query(nova2_path, engines_dir, q)
            res["key"] = key
            report["live_stress_searches"].append({
                "key": key, "query": q, "returncode": res["returncode"],
                "elapsed_sec": res["elapsed_sec"], "count": res["count"],
                "stderr": res["stderr"],
            })
            by_key[key] = res
            if res["returncode"] != 0:
                live_ok = False

        # Full-corpus anomaly sniffer on every no_al vs with_al pair
        pairs = [
            ("S01_7day", "S01_7day_no_al", "S01_7day_with_al"),
            ("S02_batch", "S02_batch_no_al", "S02_batch_with_al"),
            ("S04_today", "S04_today_no_al", "S04_bare_al_default"),
            ("S06_judas_ember_asw", "S06_judas_ember_asw_no_al", "S06_judas_ember_asw_with_al"),
            ("I14_dec5_6", "I14_dec5_6_no_al", "I14_dec5_6_with_al"),
        ]
        for pname, k_off, k_on in pairs:
            s_off = {strip_display_prefix(n) for n in by_key[k_off]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")}
            s_on = {strip_display_prefix(n) for n in by_key[k_on]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")}
            advisory_rows = [n for n in by_key[k_on]["names"] if n.startswith("!!! [NYAASI ") or n.startswith("!!! [ACTION REQUIRED")]
            subset_ok = s_on.issubset(s_off) if s_off else True
            # Annotate every matched item with its exact trigger term
            matched_details = []
            for nm in sorted(s_on):
                sc, term = matcher.match_details(nm)
                matched_details.append({"name": nm, "score": round(sc, 1), "via": term})
            # Sniff skipped items for any near-misses (65%..89.9% fuzzy score)
            near_misses = []
            skipped_list = sorted(s_off - s_on)
            for nm in skipped_list:
                sc, term = matcher.match_details(nm)
                if sc >= 65.0:
                    near_misses.append({"name": nm, "score": round(sc, 1), "closest": term})
            # Deep Token-Overlap False-Negative Hunter (>=2 shared >=5-char non-generic tokens with any AniList title)
            _stop = {"season", "world", "story", "magic", "magic", "multi", "audio", "subs", "webrip", "bluray",
                     "another", "strongest", "knight", "kingdom", "chronicle", "academy", "school", "adventure",
                     "reincarnated", "fantasy", "monster", "dragon", "princess", "queen", "blade", "sword",
                     "shadow", "saint", "witch", "demon", "angel", "ghost", "hunter", "slayer", "chronicles",
                     "second", "third", "fourth", "final", "movie", "special", "uncensored", "english"}
            if not hasattr(matcher, "_token_index_built"):
                tok_idx = {}
                for ent in cache.get("anime", []):
                    for fld in ("romaji", "english"):
                        val = ent.get(fld) or ""
                        toks = {t for t in nyaasi._normalize_title_text(val).split() if len(t) >= 5 and t not in _stop}
                        for tk in toks:
                            tok_idx.setdefault(tk, []).append((ent.get("id"), ent.get("status"), val, toks))
                matcher._token_index = tok_idx
                matcher._token_index_built = True

            token_overlap_suspects = []
            for nm in skipped_list:
                head_norm, _, _, _ = nyaasi._extract_torrent_surfaces(nm)
                htoks = {t for t in head_norm.split() if len(t) >= 5 and t not in _stop}
                if len(htoks) < 2:
                    continue
                cand_hits = {}
                for tk in htoks:
                    for eid, est, eval_t, etoks in matcher._token_index.get(tk, ()):
                        shared = htoks & etoks
                        if len(shared) >= 2 and (eid, eval_t) not in cand_hits:
                            cand_hits[(eid, eval_t)] = (est, sorted(shared))
                if cand_hits:
                    best_k, (best_st, best_sh) = max(cand_hits.items(), key=lambda x: len(x[1][1]))
                    token_overlap_suspects.append({
                        "torrent": nm, "anilist_id": best_k[0], "status": best_st,
                        "anilist_title": best_k[1], "shared_tokens": best_sh,
                    })

            report["live_pair_audits"][pname] = {
                "no_al_count": len(s_off),
                "with_al_count": len(s_on),
                "skipped_count": len(skipped_list),
                "strict_subset": subset_ok,
                "advisory_rows": advisory_rows,
                "matched_items": matched_details,
                "near_misses_65_to_89": near_misses,
                "token_overlap_suspects": token_overlap_suspects[:30],
                "sample_skipped_first_40": skipped_list[:40],
            }
            if not subset_ok:
                live_ok = False

        # Check specific high-signal assertions on S01_7day (date-agnostic across seasons)
        s01_off = set(by_key["S01_7day_no_al"]["names"])
        s01_on = set(by_key["S01_7day_with_al"]["names"])
        ranma_leaks = [n for n in s01_on if "ranma" in n.lower()]
        jojo_leaks = [n for n in s01_on if "steel ball run" in n.lower()]
        report["live_stress_assertions"] = {
            "S01_7day_no_al_count": len(s01_off),
            "S01_7day_with_al_count": len(s01_on),
            "S01_ranma_leaks": ranma_leaks,
            "S01_jojo_steel_ball_run_leaks": jojo_leaks,
            "S03_subday_count": by_key["S03_subday_iso_reversed_al"]["count"],
            "S04_bare_al_count": by_key["S04_bare_al_default"]["count"],
            "S05_deep_30d_bisect_count": by_key["S05_deep_30d_bisect_al"]["count"],
        }
        if ranma_leaks or jojo_leaks or len(s01_off) == 0:
            live_ok = False

    # 5. A01-A07 Fail-Fast qBittorrent UI Alarm System Tests (all 7 triggers verified)
    alarm_tests = {}
    orig_pp = getattr(nyaasi, "prettyPrinter", None)
    orig_ret = getattr(nyaasi, "retrieve_url", None)
    orig_load = nyaasi._load_anilist_titles_for_search
    eng = nyaasi.nyaasi()

    orig_load_cfg = getattr(nyaasi, "_load_external_config", None)

    def _run_with_mocks(query_str, mock_ret=None, mock_load=None):
        emitted = []
        fetch_calls = []
        nyaasi.prettyPrinter = lambda item: emitted.append(dict(item))
        if orig_load_cfg is not None:
            nyaasi._load_external_config = lambda *a, **kw: {}
        if mock_ret is not None:
            def _wrapped_ret(u_arg):
                fetch_calls.append(u_arg)
                return mock_ret(u_arg)
            nyaasi.retrieve_url = _wrapped_ret
        else:
            def _wrapped_ret(u_arg):
                fetch_calls.append(u_arg)
                return orig_ret(u_arg)
            nyaasi.retrieve_url = _wrapped_ret
        if mock_load is not None:
            nyaasi._load_anilist_titles_for_search = mock_load
        try:
            eng.search(query_str)
        finally:
            nyaasi.prettyPrinter = orig_pp
            nyaasi.retrieve_url = orig_ret
            nyaasi._load_anilist_titles_for_search = orig_load
            if orig_load_cfg is not None:
                nyaasi._load_external_config = orig_load_cfg
        return emitted, fetch_calls

    # A01: Missing AniList auth/cache -> 0 network fetches + big alarm
    def _mock_missing_al():
        nyaasi._LAST_ANILIST_LOAD_STATUS.update({"state": "missing_auth_or_cache", "message": "No auth"})
        return {}
    em1, fc1 = _run_with_mocks("subsplease 1080p -al", mock_ret=lambda u: "", mock_load=_mock_missing_al)
    alarm_tests["A01_anilist_auth_or_cache_missing"] = {
        "passed": len(fc1) == 0 and any("ANILIST_AUTH_OR_CACHE_MISSING" in r["name"] for r in em1) and any("ACTION REQUIRED" in r["name"] for r in em1),
        "fetch_calls": len(fc1), "emitted_names": [r["name"] for r in em1],
    }

    # A02: AniList API outage with no cache -> 0 network fetches + big alarm
    def _mock_api_err():
        nyaasi._LAST_ANILIST_LOAD_STATUS.update({"state": "api_error", "message": "HTTP 429 Too Many Requests"})
        return {}
    em2, fc2 = _run_with_mocks("subsplease 1080p -al", mock_ret=lambda u: "", mock_load=_mock_api_err)
    alarm_tests["A02_anilist_api_outage_or_ratelimit"] = {
        "passed": len(fc2) == 0 and any("ANILIST_API_OUTAGE_OR_RATELIMIT" in r["name"] for r in em2),
        "fetch_calls": len(fc2), "emitted_names": [r["name"] for r in em2],
    }

    # A03: Nyaa.si HTTP 429 / outage -> halts fetching + big alarm
    def _mock_nyaa_429(u_arg):
        raise RuntimeError("HTTP Error 429: Too Many Requests")
    em3, fc3 = _run_with_mocks("subsplease 1080p", mock_ret=_mock_nyaa_429)
    alarm_tests["A03_nyaa_outage_or_ratelimit"] = {
        "passed": any("NYAA_OUTAGE_OR_RATELIMIT" in r["name"] for r in em3) and any("ACTION REQUIRED" in r["name"] for r in em3),
        "fetch_calls": len(fc3), "emitted_names": [r["name"] for r in em3],
    }

    # A04: Nyaa.si HTML schema redesign & Cloudflare challenge -> halts immediately + big alarm
    fake_redesign = "<html><body><div class='new-redesign'>" + ("x" * 2000) + "</div></body></html>"
    em4a, fc4a = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: fake_redesign)
    fake_cf = "<html><head><title>Just a moment...</title></head><body>Cloudflare cf-browser-verification</body></html>"
    em4b, fc4b = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: fake_cf)
    alarm_tests["A04_nyaa_html_schema_and_cloudflare"] = {
        "passed": any("NYAA_HTML_SCHEMA_CHANGED" in r["name"] for r in em4a) and any("NYAA_OUTAGE_OR_RATELIMIT" in r["name"] for r in em4b),
        "redesign_names": [r["name"] for r in em4a], "cf_names": [r["name"] for r in em4b],
    }

    # A05: Malformed date filter (-f 99-99-2026) -> 0 network fetches + big alarm
    em5, fc5 = _run_with_mocks("subsplease 1080p -f 99-99-2026", mock_ret=lambda u: "")
    alarm_tests["A05_invalid_date_filter"] = {
        "passed": len(fc5) == 0 and any("INVALID_DATE_FILTER" in r["name"] for r in em5) and any("99-99-2026" in r["name"] for r in em5),
        "fetch_calls": len(fc5), "emitted_names": [r["name"] for r in em5],
    }

    # A06: Un-added franchise season advisory (Cyberpunk Edgerunners Season 2)
    blk_s, blk_t = matcher.detect_season_blocked_franchise("[Judas] Cyberpunk Edgerunners (Season 2) [1080p][HEVC x265 10bit] (Batch)")
    alarm_tests["A06_unadded_new_season_advisory"] = {
        "passed": (blk_s == 2 and "cyberpunk" in blk_t),
        "detected_season": blk_s, "detected_franchise": blk_t,
    }

    # A07: Unexpected runtime exception top-level fail-safe -> emits alarm, never crashes uncaught
    orig_impl = eng._search_impl
    def _boom(w, cat="all"):
        raise ZeroDivisionError("synthetic_crash_test")
    eng._search_impl = _boom
    try:
        em7, _ = _run_with_mocks("subsplease 1080p")
    finally:
        eng._search_impl = orig_impl
    alarm_tests["A07_unexpected_runtime_exception"] = {
        "passed": any("UNEXPECTED_RUNTIME_EXCEPTION" in r["name"] for r in em7) and any("ZeroDivisionError" in r["name"] for r in em7),
        "emitted_names": [r["name"] for r in em7],
    }

    report["alarm_system_tests"] = alarm_tests
    all_alarms_ok = all(v["passed"] for v in alarm_tests.values())

    all_unit_ok = all(v["passed"] for v in u.values())
    # 6. Issue #15 Discrete Verification: Sequential [1]..[N] Result Numbering (N01-N03)
    n_tests = {}
    orig_show_idx = nyaasi.SHOW_RESULT_INDEX
    try:
        live_num_ok = True
        live_num_details = {}
        if nova2_path and os.path.isfile(nova2_path):
            for lkey in ("I14_dec6_7_with_al", "I14_dec5_6_with_al", "I14_dec5_6_no_al"):
                if lkey in by_key:
                    raw_names = [n for n in by_key[lkey]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")]
                    if lkey.endswith("_no_al") and getattr(nyaasi, "AUTO_SELECT_MATCHED", False):
                        badge = str(getattr(nyaasi, "AUTO_SELECT_BADGE", "🌟")).strip()
                        pin_top = bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False))
                        target_names = [n for n in raw_names if is_auto_selected_row(n, badge, pin_top)]
                    else:
                        target_names = raw_names
                    idxs = [extract_seq_index(n) for n in target_names]
                    expected_seq = list(range(1, len(target_names) + 1))
                    seq_ok = (len(target_names) > 0 and idxs == expected_seq)
                    live_num_details[lkey] = {
                        "count": len(raw_names),
                        "first": raw_names[0][:60] if raw_names else "",
                        "last": raw_names[-1][:60] if raw_names else "",
                        "monotonic_1_to_N": seq_ok,
                    }
                    if not seq_ok:
                        live_num_ok = False
        n_tests["N01_live_nova2_monotonic_1_to_N"] = {"passed": live_num_ok, "details": live_num_details}

        # N02: Default USER SETTING check
        n_tests["N02_user_setting_default_true"] = {
            "passed": hasattr(nyaasi, "SHOW_RESULT_INDEX") and bool(orig_show_idx) is True,
            "default": orig_show_idx,
        }

        # N03: Toggle SHOW_RESULT_INDEX=False emits unnumbered names while True emits [1], [2]
        sample_html = (
            '<table><tbody>'
            '<tr class="default"><td></td><td><a href="/view/1" title="[SubsPlease] Hotel Inhumans S2 - 10 (1080p).mkv">t1</a></td>'
            '<td><a href="magnet:?xt=urn:btih:111">m</a></td><td>1.2 GiB</td><td data-timestamp="1796578740">d</td><td>100</td><td>5</td></tr>'
            '<tr class="default"><td></td><td><a href="/view/2" title="[SubsPlease] Tempal - Item no Chikara - 11 (1080p).mkv">t2</a></td>'
            '<td><a href="magnet:?xt=urn:btih:222">m</a></td><td>1.2 GiB</td><td data-timestamp="1796578700">d</td><td>100</td><td>5</td></tr>'
            '</tbody></table>'
        )
        orig_auto_sel = nyaasi.AUTO_SELECT_MATCHED
        nyaasi.AUTO_SELECT_MATCHED = False
        try:
            nyaasi.SHOW_RESULT_INDEX = True
            em_on, _ = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: sample_html if "&p=1" in u else "<table><tbody></tbody></table>")
            nyaasi.SHOW_RESULT_INDEX = False
            em_off, _ = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: sample_html if "&p=1" in u else "<table><tbody></tbody></table>")
        finally:
            nyaasi.AUTO_SELECT_MATCHED = orig_auto_sel
        n_tests["N03_toggle_on_vs_off_unit"] = {
            "passed": (
                len(em_on) == 2 and extract_seq_index(em_on[0]["name"]) == 1 and extract_seq_index(em_on[1]["name"]) == 2
                and len(em_off) == 2 and extract_seq_index(em_off[0]["name"]) is None and extract_seq_index(em_off[1]["name"]) is None
            ),
            "on_names": [r["name"] for r in em_on],
            "off_names": [r["name"] for r in em_off],
        }
    finally:
        nyaasi.SHOW_RESULT_INDEX = orig_show_idx

    all_num_ok = all(v["passed"] for v in n_tests.values())
    report["numbering_feature_tests"] = {"passed": all_num_ok, "cases": n_tests}

    # 7. Issue #16 Discrete Verification: Post-Search Auto-Selection of AniList-Matched Torrents (AS01-AS04)
    as_tests = {}
    orig_auto = nyaasi.AUTO_SELECT_MATCHED
    orig_idx = nyaasi.SHOW_RESULT_INDEX
    badge = str(getattr(nyaasi, "AUTO_SELECT_BADGE", "[★]")).strip()
    try:
        as_tests["AS01_user_settings_exist_and_default_true"] = {
            "passed": hasattr(nyaasi, "AUTO_SELECT_MATCHED") and bool(orig_auto) is True and bool(badge),
            "AUTO_SELECT_MATCHED": orig_auto,
            "AUTO_SELECT_BADGE": badge,
        }

        live_as_ok = True
        as_live_info = {}
        if nova2_path and os.path.isfile(nova2_path) and "I14_dec5_6_no_al" in by_key and "I14_dec5_6_with_al" in by_key:
            raw_no_al = [n for n in by_key["I14_dec5_6_no_al"]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")]
            raw_with_al = [n for n in by_key["I14_dec5_6_with_al"]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")]
            pin_top = bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False))
            auto_sel_rows = [n for n in raw_no_al if is_auto_selected_row(n, badge, pin_top)]
            unbadged_rows = [n for n in raw_no_al if not is_auto_selected_row(n, badge, pin_top)]
            set_auto = {strip_display_prefix(n) for n in auto_sel_rows}
            set_al = {strip_display_prefix(n) for n in raw_with_al}
            idxs_auto = [extract_seq_index(n) for n in auto_sel_rows]
            parity_ok = (len(auto_sel_rows) == len(raw_with_al) and set_auto == set_al and idxs_auto == list(range(1, len(auto_sel_rows) + 1)) and len(unbadged_rows) > 0)
            as_live_info = {
                "total_unfiltered": len(raw_no_al),
                "auto_selected_count": len(auto_sel_rows),
                "with_al_count": len(raw_with_al),
                "unbadged_non_match_count": len(unbadged_rows),
                "exact_1_to_1_set_parity": set_auto == set_al,
                "monotonic_1_to_N": idxs_auto == list(range(1, len(auto_sel_rows) + 1)),
                "sample_auto_selected": auto_sel_rows[:3],
                "sample_unbadged": unbadged_rows[:2],
            }
            live_as_ok = parity_ok
        as_tests["AS02_live_nova2_post_search_auto_select_parity"] = {"passed": live_as_ok, "details": as_live_info}

        mix_html = (
            '<table><tbody>'
            '<tr class="default"><td></td><td><a href="/view/10" title="[SubsPlease] Hotel Inhumans S2 - 10 (1080p).mkv">t1</a></td>'
            '<td><a href="magnet:?xt=urn:btih:aaa">m</a></td><td>1.2 GiB</td><td data-timestamp="1796578740">d</td><td>100</td><td>5</td></tr>'
            '<tr class="default"><td></td><td><a href="/view/11" title="[SubsPlease] Detective Conan - 1222 (1080p).mkv">t2</a></td>'
            '<td><a href="magnet:?xt=urn:btih:bbb">m</a></td><td>1.2 GiB</td><td data-timestamp="1796578700">d</td><td>100</td><td>5</td></tr>'
            '</tbody></table>'
        )
        nyaasi.AUTO_SELECT_MATCHED = True
        nyaasi.SHOW_RESULT_INDEX = True
        em_as_on, _ = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: mix_html if "&p=1" in u else "<table><tbody></tbody></table>", mock_load=lambda: cache)
        nyaasi.AUTO_SELECT_MATCHED = True
        nyaasi.SHOW_RESULT_INDEX = False
        em_as_noidx, _ = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: mix_html if "&p=1" in u else "<table><tbody></tbody></table>", mock_load=lambda: cache)
        as_tests["AS03_unit_mixed_matched_and_unmatched_toggles"] = {
            "passed": (
                len(em_as_on) == 2
                and is_auto_selected_row(em_as_on[0]["name"], badge, bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False)))
                and extract_seq_index(em_as_on[0]["name"]) == 1
                and not is_auto_selected_row(em_as_on[1]["name"], badge, bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False)))
                and len(em_as_noidx) == 2
                and is_auto_selected_row(em_as_noidx[0]["name"], badge, bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False)))
                and strip_display_prefix(em_as_noidx[0]["name"]) == "[SubsPlease] Hotel Inhumans S2 - 10 (1080p).mkv" and extract_seq_index(em_as_noidx[0]["name"]) is None
                and not is_auto_selected_row(em_as_noidx[1]["name"], badge, bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False)))
            ),
            "auto_on_idx_on": [r["name"] for r in em_as_on],
            "auto_on_idx_off": [r["name"] for r in em_as_noidx],
        }

        nyaasi.AUTO_SELECT_MATCHED = True
        nyaasi.SHOW_RESULT_INDEX = True
        em_fb, _ = _run_with_mocks("subsplease 1080p", mock_ret=lambda u: mix_html if "&p=1" in u else "<table><tbody></tbody></table>", mock_load=lambda: {})
        as_tests["AS04_graceful_fallback_empty_cache_unfiltered"] = {
            "passed": (len(em_fb) == 2 and not any("NYAASI ALARM" in r["name"] for r in em_fb) and extract_seq_index(em_fb[0]["name"]) == 1),
            "emitted": [r["name"] for r in em_fb],
        }
    finally:
        nyaasi.AUTO_SELECT_MATCHED = orig_auto
        nyaasi.SHOW_RESULT_INDEX = orig_idx

    all_as_ok = all(v["passed"] for v in as_tests.values())
    report["auto_select_feature_tests"] = {"passed": all_as_ok, "cases": as_tests}

    # 8. Issue #19 (Windows Explorer Natural Sort Order) & Issue #20 (Bracketless Star + Bold Index)
    v38_tests = {}
    # NS01: Verify natural sort helper matches Windows Explorer order (ep 2 < ep 10, [Erai-raws] < [SubsPlease] < [ToonsHub] < Blue Box)
    sample_unsorted = [
        "Overgeared S01E11",
        "[ToonsHub] Blue Box S02E09",
        "[Erai-raws] Show - 10",
        "[Erai-raws] Show - 2",
        "[SubsPlease] Dark Summoner - 10",
        "Blue Box S02E09",
    ]
    sorted_nat = nyaasi._windows_natural_sort(sample_unsorted, key_fn=lambda x: x)
    v38_tests["NS01_natural_sort_order_unit"] = {
        "passed": (
            sorted_nat.index("[Erai-raws] Show - 2") < sorted_nat.index("[Erai-raws] Show - 10")
            and sorted_nat.index("[Erai-raws] Show - 10") < sorted_nat.index("[SubsPlease] Dark Summoner - 10")
            and sorted_nat.index("[SubsPlease] Dark Summoner - 10") < sorted_nat.index("[ToonsHub] Blue Box S02E09")
            and sorted_nat.index("[ToonsHub] Blue Box S02E09") < sorted_nat.index("Blue Box S02E09")
            and sorted_nat.index("Blue Box S02E09") < sorted_nat.index("Overgeared S01E11")
        ),
        "win32_strcmp_active": nyaasi._WIN_STRCMP_LOGICAL is not None,
        "sorted_sample": sorted_nat,
    }

    # NS02: Live Windows nova2.py auto-selected entries are in exact Windows Explorer Natural Sort Order!
    ns_live_ok = True
    ns_live_info = {}
    if nova2_path and os.path.isfile(nova2_path) and "I14_dec5_6_no_al" in by_key:
        raw_no_al = [n for n in by_key["I14_dec5_6_no_al"]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")]
        auto_rows = [n for n in raw_no_al if is_auto_selected_row(n, badge, bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False)))]
        stripped_auto = [strip_display_prefix(n) for n in auto_rows]
        expected_nat = nyaasi._windows_natural_sort(stripped_auto, key_fn=lambda x: x)
        ns_live_ok = (len(stripped_auto) > 0 and stripped_auto == expected_nat)
        ns_live_info = {
            "count": len(stripped_auto),
            "exact_natural_order": ns_live_ok,
            "first_3": auto_rows[:3],
            "last_2": auto_rows[-2:],
        }
    v38_tests["NS02_live_nova2_natural_sort_order"] = {"passed": ns_live_ok, "details": ns_live_info}

    # BV01: Bracketless star badge & bold Unicode digit formatting
    v38_tests["BV01_bracketless_star_and_bold_digits"] = {
        "passed": (
            "[" not in badge and "]" not in badge
            and bool(getattr(nyaasi, "BOLD_RESULT_INDEX", False)) is True
            and nyaasi._format_seq_number(1, 37, True) == "𝟎𝟏"
            and nyaasi._format_seq_number(37, 37, True) == "𝟑𝟕"
            and nyaasi._format_seq_number(1, 37, False) == "1"
        ),
        "badge": badge,
        "bold_1_of_37": nyaasi._format_seq_number(1, 37, True),
        "bold_37_of_37": nyaasi._format_seq_number(37, 37, True),
    }

    all_v38_ok = all(v["passed"] for v in v38_tests.values())
    report["v38_natural_sort_and_visual_tests"] = {"passed": all_v38_ok, "cases": v38_tests}

    # 9. Issue #21 (v3.9): Explicit Top-Pinning Under Windows CompareStringEx / Qt QCollator
    v39_tests = {}
    win_compare_ex = None
    if os.name == "nt":
        try:
            import ctypes as _ct
            _k32 = _ct.windll.kernel32
            _k32.CompareStringEx.argtypes = [
                _ct.c_wchar_p, _ct.c_uint32,
                _ct.c_wchar_p, _ct.c_int,
                _ct.c_wchar_p, _ct.c_int,
                _ct.c_void_p, _ct.c_void_p, _ct.c_ssize_t,
            ]
            _k32.CompareStringEx.restype = _ct.c_int
            def _win_cmp_ex(a, b):
                # NORM_IGNORECASE=0x1, SORT_DIGITSASNUMBERS=0x8 (exact Qt 6 QCollator Windows flags)
                r = _k32.CompareStringEx("en-US", 0x00000001 | 0x00000008, str(a), -1, str(b), -1, None, None, 0)
                return r - 2  # CSTR_LESS_THAN=1 -> -1, EQUAL=2 -> 0, GREATER=3 -> +1
            win_compare_ex = _win_cmp_ex
        except Exception:
            win_compare_ex = None

    from functools import cmp_to_key as _cmp_to_key
    def _qbt_name_sort(items):
        if win_compare_ex is not None:
            return sorted(items, key=_cmp_to_key(win_compare_ex))
        return sorted(items)

    alarm_row = "!!! [NYAASI ALARM - TEST] Critical Alert"
    sel_1 = nyaasi._format_auto_selected_name("[Erai-raws] Ao no Hako Season 2 - 09", nyaasi._format_seq_number(1, 37, True))
    sel_2 = nyaasi._format_auto_selected_name("[SubsPlease] Dark Summoner - 10", nyaasi._format_seq_number(2, 37, True))
    sel_37 = nyaasi._format_auto_selected_name("Overgeared S01E11", nyaasi._format_seq_number(37, 37, True))
    unm_1 = "[Erai-raws] Ao Ashi Season 2 - 10"
    unm_2 = "001 Numeric Title"
    unm_3 = "Uncles Obsession with Cute Things S01E10"
    mixed_sample = [unm_3, sel_37, unm_1, sel_2, unm_2, alarm_row, sel_1]
    sorted_qbt = _qbt_name_sort(mixed_sample)
    v39_tests["TOP01_win32_collation_pin_above_all_unmatched"] = {
        "passed": (
            bool(getattr(nyaasi, "PIN_SELECTED_TO_TOP", False)) is True
            and sorted_qbt[0] == alarm_row
            and sorted_qbt[1] == sel_1
            and sorted_qbt[2] == sel_2
            and sorted_qbt[3] == sel_37
            and set(sorted_qbt[4:]) == {unm_1, unm_2, unm_3}
        ),
        "win32_compare_string_ex_active": win_compare_ex is not None,
        "sorted_order": sorted_qbt,
    }

    top_live_ok = True
    top_live_info = {}
    if nova2_path and os.path.isfile(nova2_path) and "I14_dec5_6_no_al" in by_key:
        raw_no_al = [n for n in by_key["I14_dec5_6_no_al"]["names"] if not n.startswith("!!! [NYAASI ") and not n.startswith("!!! [ACTION REQUIRED")]
        qbt_sorted_live = _qbt_name_sort(raw_no_al)
        n_sel = sum(1 for n in qbt_sorted_live if is_auto_selected_row(n, badge, True))
        top_slice = qbt_sorted_live[:n_sel]
        bottom_slice = qbt_sorted_live[n_sel:]
        all_top_selected = (n_sel > 0 and all(is_auto_selected_row(n, badge, True) for n in top_slice))
        none_bottom_selected = all(not is_auto_selected_row(n, badge, True) for n in bottom_slice)
        top_idxs = [extract_seq_index(n) for n in top_slice]
        top_live_ok = bool(all_top_selected and none_bottom_selected and top_idxs == list(range(1, n_sel + 1)))
        top_live_info = {
            "total": len(qbt_sorted_live),
            "pinned_top_count": n_sel,
            "all_top_selected": all_top_selected,
            "none_bottom_selected": none_bottom_selected,
            "monotonic_1_to_N": top_idxs == list(range(1, n_sel + 1)),
            "top_3": top_slice[:3],
            "boundary_last_selected": top_slice[-1] if top_slice else "",
            "boundary_first_unmatched": bottom_slice[0] if bottom_slice else "",
        }
    v39_tests["TOP02_live_nova2_pin_top_and_natural_order"] = {"passed": top_live_ok, "details": top_live_info}

    all_v39_ok = all(v["passed"] for v in v39_tests.values())
    report["v39_pin_top_tests"] = {"passed": all_v39_ok, "cases": v39_tests}

    # 10. Issues #22-#28 (v4.0): All 6 Domains + Self-Contained Control Center REST API & Centralized Logs
    v40_tests = {}
    import tempfile, urllib.request as _ureq, urllib.error as _uerr

    # D1 (Issue #22): External nyaasi_config.json override & reset
    with tempfile.TemporaryDirectory() as td:
        cfg_p = os.path.join(td, "nyaasi_config.json")
        orig_par = nyaasi.PARALLEL_FETCHES
        try:
            nyaasi._save_external_config({"PARALLEL_FETCHES": 3, "ANILIST_MATCH_THRESHOLD": 92}, cfg_p)
            ov_ok = (nyaasi.PARALLEL_FETCHES == 3 and nyaasi.ANILIST_MATCH_THRESHOLD == 92)
            nyaasi._reset_external_config(cfg_p)
            rs_ok = (nyaasi.PARALLEL_FETCHES == orig_par and not os.path.exists(cfg_p))
        finally:
            nyaasi._reset_external_config(cfg_p)
            nyaasi._load_external_config()
        v40_tests["V40_D1_external_config_override_and_reset"] = {
            "passed": bool(ov_ok and rs_ok and len(nyaasi.CONFIG_SCHEMA) >= 50),
            "schema_count": len(nyaasi.CONFIG_SCHEMA),
            "override_ok": ov_ok,
            "reset_ok": rs_ok,
        }

    # D2 (Issue #23): Relations, progress-aware unwatched verdict & 3-gram pre-filter
    prog_cache = {
        "anime": [{
            "id": 999001, "status": "CURRENT", "progress": 8, "episodes": 12,
            "romaji": "Hotel Inhumans 2nd Season", "english": "Hotel Inhumans Season 2",
            "native": None, "userPreferred": "Hotel Inhumans 2nd Season",
            "synonyms": ["Hotel Inhumans S2"],
            "relations": [{"type": "PREQUEL", "id": 999000, "romaji": "Hotel Inhumans", "english": "Hotel Inhumans"}],
            "all_titles": ["Hotel Inhumans 2nd Season", "Hotel Inhumans Season 2", "Hotel Inhumans S2"],
        }],
        "all_titles": ["Hotel Inhumans 2nd Season", "Hotel Inhumans Season 2", "Hotel Inhumans S2"],
    }
    pm = nyaasi.AniListTitleMatcher(prog_cache)
    sc_w, _, meta_w = pm.match_full_info("[SubsPlease] Hotel Inhumans S2 - 05 (1080p).mkv")
    sc_u, _, meta_u = pm.match_full_info("[SubsPlease] Hotel Inhumans S2 - 10 (1080p).mkv")
    v40_tests["V40_D2_relations_progress_unwatched_and_ngram"] = {
        "passed": bool(sc_w == 100.0 and meta_w["is_unwatched"] is False and sc_u == 100.0 and meta_u["is_unwatched"] is True and meta_u["progress"] == 8 and meta_u["episodes"] == 12),
        "ep5_unwatched": meta_w["is_unwatched"],
        "ep10_unwatched": meta_u["is_unwatched"],
    }

    # D3 (Issue #24): Adaptive rate-limit concurrency downshift & recovery
    rc = nyaasi._AdaptiveRateController(6)
    _, w1 = rc.on_rate_limit()
    _, w2 = rc.on_rate_limit()
    for _ in range(4):
        rc.on_success()
    w3 = rc.current_workers
    v40_tests["V40_D3_adaptive_rate_limit_controller"] = {
        "passed": bool(w1 == 3 and w2 == 1 and w3 == 2),
        "downshift_1": w1, "downshift_2": w2, "recovered": w3,
    }

    # D4 (Issue #25): Inline query operators, group dedup & status-tier badges
    q_cl, ops = nyaasi.parse_inline_operators("subsplease 1080p -al:current,plan -min 20 -size 200M..2G -dedup -unwatched -pin:off")
    dedup_in = [
        ({"seeds": 50}, "[Erai-raws] Hotel Inhumans S2 - 10 [1080p].mkv", True, {}),
        ({"seeds": 40}, "[SubsPlease] Hotel Inhumans S2 - 10 (1080p).mkv", True, {}),
        ({"seeds": 90}, "[ToonsHub] Hotel Inhumans S2 - 10 1080p.mkv", True, {}),
    ]
    dedup_out = nyaasi._dedup_entries_by_group(dedup_in, ("SubsPlease", "Erai-raws", "ToonsHub"))
    orig_tier = nyaasi.ENABLE_STATUS_TIER_BADGES
    nyaasi.ENABLE_STATUS_TIER_BADGES = True
    try:
        b_cur = nyaasi._resolve_status_badge("CURRENT")
        b_pln = nyaasi._resolve_status_badge("PLANNING")
        b_cmp = nyaasi._resolve_status_badge("COMPLETED")
    finally:
        nyaasi.ENABLE_STATUS_TIER_BADGES = orig_tier
    v40_tests["V40_D4_inline_operators_dedup_and_status_tiers"] = {
        "passed": bool(
            q_cl == "subsplease 1080p"
            and ops["al_statuses"] == ("CURRENT", "PLANNING")
            and ops["min_seeds"] == 20
            and ops["min_size_bytes"] == 200 * 1024 * 1024
            and ops["max_size_bytes"] == 2 * 1024 * 1024 * 1024
            and ops["dedup"] is True and ops["unwatched_only"] is True and ops["pin_override"] is False
            and len(dedup_out) == 1 and "[SubsPlease]" in dedup_out[0][1]
            and b_cur == nyaasi.STATUS_BADGE_CURRENT and b_pln == nyaasi.STATUS_BADGE_PLANNING and b_cmp == nyaasi.STATUS_BADGE_COMPLETED
        ),
        "clean_query": q_cl, "dedup_winner": dedup_out[0][1] if dedup_out else "",
    }

    # D5 (Issue #26): Windows DPAPI token encryption, cross-process lock & log secret redaction
    dpapi_rt = True
    if os.name == "nt":
        enc = nyaasi._dpapi_protect("secret-test-token-v40")
        dpapi_rt = bool(enc and enc != "secret-test-token-v40" and nyaasi._dpapi_unprotect(enc) == "secret-test-token-v40")
    rec = nyaasi.logging.LogRecord("nyaasi_plugin", nyaasi.logging.INFO, "", 0, "Auth Bearer abcdef1234567890xyz access_token=tok999999", (), None)
    nyaasi._SecretRedactingFilter().filter(rec)
    redact_ok = ("abcdef1234567890xyz" not in rec.msg and "tok999999" not in rec.msg and "[REDACTED]" in rec.msg)
    v40_tests["V40_D5_dpapi_lock_and_log_redaction"] = {
        "passed": bool(dpapi_rt and redact_ok),
        "dpapi_roundtrip_ok": dpapi_rt, "log_redaction_ok": redact_ok,
    }

    # D6 (Issue #27): --doctor & --test
    doc_rep = nyaasi.run_doctor()
    tst_rep = nyaasi.run_title_test("[SubsPlease] Hotel Inhumans S2 - 10 (1080p) [7B9C4C61].mkv")
    v40_tests["V40_D6_cli_doctor_and_title_test"] = {
        "passed": bool(doc_rep.get("version") == "4.8.0" and len(doc_rep.get("checks") or []) >= 5 and tst_rep.get("detected_episode") == 10 and tst_rep.get("release_group") == "SubsPlease"),
        "doctor_overall": doc_rep.get("overall"),
        "test_matched": tst_rep.get("matched"),
    }

    # D7 (Issue #28): Self-contained Control Center loopback server REST API & Centralized Logs
    gui_api_ok = False
    gui_api_info = {}
    nyaasi_script_file = os.path.abspath(nyaasi.__file__)
    srv_proc = subprocess.Popen(
        [sys.executable, "-u", nyaasi_script_file, "--gui-server", "--port", "0", "--token", "lbbdsatok40"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8"
    )
    try:
        ready_line = ""
        t_wait = time.time()
        while time.time() - t_wait < 10.0:
            ln = srv_proc.stdout.readline()
            if ln.startswith("READY http://"):
                ready_line = ln.strip()
                break
        if ready_line:
            base_url = ready_line.split(" ", 1)[1].split("/?")[0]
            # 1. GET / HTML
            html_body = _ureq.urlopen(base_url + "/", timeout=5).read().decode("utf-8")
            # 2. Unauthorized check -> 403
            unauth_403 = False
            try:
                _ureq.urlopen(base_url + "/api/config", timeout=5)
            except _uerr.HTTPError as he:
                unauth_403 = (he.code == 403)
            # 3. Authorized GET /api/config, /api/doctor, /api/logs, POST /api/test
            def _authed(path, payload=None):
                data = json.dumps(payload).encode("utf-8") if payload is not None else None
                rq = _ureq.Request(base_url + path, data=data, method="POST" if data is not None else "GET")
                rq.add_header("X-Control-Token", "lbbdsatok40")
                if data is not None:
                    rq.add_header("Content-Type", "application/json")
                return json.loads(_ureq.urlopen(rq, timeout=5).read().decode("utf-8"))
            cfg_res = _authed("/api/config")
            doc_res = _authed("/api/doctor")
            log_res = _authed("/api/logs?level=ALL&tail=50")
            tst_res = _authed("/api/test", {"title": "[SubsPlease] Hotel Inhumans S2 - 10 (1080p) [7B9C4C61].mkv"})
            gui_api_ok = bool(
                "Nyaa.si AniList Control Center v4.8.0" in html_body
                and unauth_403
                and len(cfg_res.get("schema") or []) >= 50
                and doc_res.get("version") == "4.8.0"
                and "entries" in log_res
                and tst_res.get("detected_episode") == 10
            )
            gui_api_info = {
                "html_loaded": "Nyaa.si AniList Control Center v4.8.0" in html_body,
                "unauth_403_enforced": unauth_403,
                "schema_fields": len(cfg_res.get("schema") or []),
                "doctor_overall": doc_res.get("overall"),
                "log_total_lines": log_res.get("total_lines"),
            }
    finally:
        srv_proc.terminate()
        try:
            srv_proc.wait(timeout=5)
        except Exception:
            srv_proc.kill()
    v40_tests["V40_D7_gui_server_rest_api_and_centralized_logs"] = {"passed": gui_api_ok, "details": gui_api_info}


    # v4.1 (Issue #29): Sequel/Prequel Status & Progress Disambiguation (Season + Part + CURRENT priority)
    seq_cache = {
        "anime": [
            {
                "id": 170942, "status": "COMPLETED", "progress": 25, "episodes": 25,
                "romaji": "Ao no Hako", "english": "Blue Box",
                "native": "アオのハコ", "userPreferred": "Ao no Hako",
                "synonyms": [], "relations": [],
            },
            {
                "id": 189123, "status": "CURRENT", "progress": 3, "episodes": 12,
                "romaji": "Ao no Hako Season 2", "english": "Blue Box Season 2",
                "native": "アオのハコ 第2期", "userPreferred": "Ao no Hako Season 2",
                "synonyms": [], "relations": [{"type": "PREQUEL", "id": 170942}],
            },
            {
                "id": 184034, "status": "COMPLETED", "progress": 13, "episodes": 13,
                "romaji": "Hotel Inhumans", "english": "Hotel Inhumans",
                "native": "ホテル・インヒューマンズ", "userPreferred": "Hotel Inhumans",
                "synonyms": [], "relations": [],
            },
            {
                "id": 199426, "status": "CURRENT", "progress": 1, "episodes": 13,
                "romaji": "Hotel Inhumans 2nd Season", "english": "Hotel Inhumans Season 2",
                "native": "ホテル・インヒューマンズ 第2期", "userPreferred": "Hotel Inhumans 2nd Season",
                "synonyms": ["Hotel Inhumans S2"], "relations": [{"type": "PREQUEL", "id": 184034}],
            },
            {
                "id": 158898, "status": "COMPLETED", "progress": 27, "episodes": 27,
                "romaji": "Yozakura-san Chi no Daisakusen", "english": "Mission: Yozakura Family",
                "native": "夜桜さんちの大作戦", "userPreferred": "Yozakura-san Chi no Daisakusen",
                "synonyms": [], "relations": [],
            },
            {
                "id": 182578, "status": "CURRENT", "progress": 1, "episodes": 12,
                "romaji": "Yozakura-san Chi no Daisakusen 2nd Season", "english": "Mission: Yozakura Family Season 2",
                "native": "夜桜さんちの大作戦 第2期", "userPreferred": "Yozakura-san Chi no Daisakusen 2nd Season",
                "synonyms": [], "relations": [{"type": "PREQUEL", "id": 158898}],
            },
            {
                "id": 213657, "status": "CURRENT", "progress": 0, "episodes": None,
                "romaji": "Yozakura-san Chi no Daisakusen 2nd Season Part 2", "english": None,
                "native": None, "userPreferred": "Yozakura-san Chi no Daisakusen 2nd Season Part 2",
                "synonyms": [], "relations": [{"type": "PREQUEL", "id": 182578}],
            },
        ],
    }
    sm = nyaasi.AniListTitleMatcher(seq_cache)
    _, _, m_an_s2 = sm.match_full_info("[Erai-raws] Ao no Hako Season 2 - 09 [1080p NF WEB-DL AVC EAC3][MultiSub][69ACF036]")
    _, _, m_an_th = sm.match_full_info("[ToonsHub] Blue Box S02E09 1080p AMZN WEB-DL DUAL DDP2.0 H.264 (Ao no Hako, Dual-Audio, Multi-Subs)")
    _, _, m_an_s1 = sm.match_full_info("[SubsPlease] Ao no Hako - 15 (1080p) [12345678].mkv")
    v40_tests["V41_SEQ01_ao_no_hako_s2_vs_s1"] = {
        "passed": bool(
            m_an_s2["id"] == 189123 and m_an_s2["status"] == "CURRENT" and m_an_s2["progress"] == 3 and m_an_s2["episodes"] == 12 and m_an_s2["torrent_ep"] == 9
            and m_an_th["id"] == 189123 and m_an_th["status"] == "CURRENT" and m_an_th["progress"] == 3
            and m_an_s1["id"] == 170942 and m_an_s1["status"] == "COMPLETED" and m_an_s1["progress"] == 25
        ),
        "erai_s2": m_an_s2, "toonshub_s2": m_an_th, "s1_preserved": m_an_s1,
    }

    _, _, m_hi_er = sm.match_full_info("[Erai-raws] Hotel Inhumans Season 2 - 10 [1080p CR WEB-DL AVC AAC][MultiSub][A9FACE09]")
    _, _, m_hi_sp = sm.match_full_info("[SubsPlease] Hotel Inhumans S2 - 10 (1080p) [7B9C4C61].mkv")
    _, _, m_hi_th = sm.match_full_info("[ToonsHub] HOTEL INHUMANS S02E10 1080p CR WEB-DL AAC2.0 H.264 (Multi-Subs)")
    _, _, m_hi_s1 = sm.match_full_info("[SubsPlease] Hotel Inhumans - 05 (1080p) [12345678].mkv")
    v40_tests["V41_SEQ02_hotel_inhumans_s2_vs_s1"] = {
        "passed": bool(
            m_hi_er["id"] == 199426 and m_hi_er["status"] == "CURRENT" and m_hi_er["progress"] == 1 and m_hi_er["episodes"] == 13 and m_hi_er["torrent_ep"] == 10
            and m_hi_sp["id"] == 199426 and m_hi_sp["status"] == "CURRENT"
            and m_hi_th["id"] == 199426 and m_hi_th["status"] == "CURRENT"
            and m_hi_s1["id"] == 184034 and m_hi_s1["status"] == "COMPLETED"
        ),
        "erai_s2": m_hi_er, "subsplease_s2": m_hi_sp, "toonshub_s2": m_hi_th, "s1_preserved": m_hi_s1,
    }

    _, _, m_yz_p2 = sm.match_full_info("[Erai-raws] Yozakura-san Chi no Daisakusen 2nd Season Part 2 - 09 [1080p DSNP WEB-DL AVC AAC][MultiSub][08A0FF28]")
    _, _, m_yz_th = sm.match_full_info("[ToonsHub] Mission Yozakura Family S02E21 1080p DSNP WEB-DL AAC2.0 H.264 (Yozakura-san Chi no Daisakusen, Multi-Subs)")
    v40_tests["V41_SEQ03_yozakura_s2_part2_vs_s1"] = {
        "passed": bool(
            m_yz_p2["id"] == 213657 and m_yz_p2["status"] == "CURRENT" and m_yz_p2["torrent_ep"] == 9 and nyaasi._extract_episode_number_from_torrent("[Judas] Ao no Hako (Season 1) [01-25] [Batch]") is None
            and m_yz_th["id"] == 182578 and m_yz_th["status"] == "CURRENT"
        ),
        "erai_s2_part2": m_yz_p2, "toonshub_s2": m_yz_th,
    }

    # v4.1 Live Windows nova2.py sequel badge verification (requires live user config + synced cache)
    live_seq_ok = True
    live_seq_rows = []
    live_seq_bad = []
    if nova2_path and os.path.isfile(nova2_path) and "I14_dec5_6_no_al" in by_key:
        seq_patterns = (
            "ao no hako season 2",
            "blue box s02",
            "hotel inhumans season 2",
            "hotel inhumans s2",
            "hotel inhumans s02",
            "yozakura-san chi no daisakusen 2nd season part 2",
        )
        for row in by_key["I14_dec5_6_no_al"]["names"]:
            rl = row.lower()
            if any(pat in rl for pat in seq_patterns):
                live_seq_rows.append(row)
                if "✅" in row or "[Ep 25/25]" in row or "[Ep 13/13]" in row or "[Ep 27/27]" in row:
                    live_seq_bad.append(row)
        live_seq_ok = (len(live_seq_rows) > 0 and len(live_seq_bad) == 0)
    v40_tests["V41_LIVE_sequel_rows_never_hijacked_by_s1_completed"] = {
        "passed": live_seq_ok,
        "checked_rows": len(live_seq_rows),
        "hijacked_rows": live_seq_bad,
        "sample_rows": live_seq_rows[:6],
    }


    # --- v4.2 Tests: Auto-Downloader, Canonical Slots, Optional Supersede Cleanup, Auto-Stop Seeding & WinSW ---
    slot_a1 = nyaasi._parse_release_slot("[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][0E3FA497].mkv", {"id": 189123, "torrent_ep": 10})
    slot_a2 = nyaasi._parse_release_slot("[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][303B2E4C].mkv", {"id": 189123, "torrent_ep": 10})
    slot_hevc = nyaasi._parse_release_slot("[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEBRip HEVC EAC3][MultiSub][022FF1DE].mkv", {"id": 189123, "torrent_ep": 10})
    slot_rep1 = nyaasi._parse_release_slot("[ToonsHub] My Girlfriends Friend S01E10 REPACK 1080p UNCENSORED ADN WEB-DL AAC2.0 H.264 (Kanojo no Tomodachi, Multi-Subs)", {"id": 211877, "torrent_ep": 10})
    slot_rep2 = nyaasi._parse_release_slot("[ToonsHub] My Girlfriends Friend S01E10 REPACK2 1080p UNCENSORED ADN WEB-DL AAC2.0 H.264 (Kanojo no Tomodachi, Multi-Subs)", {"id": 211877, "torrent_ep": 10})
    v40_tests["V42_T01_canonical_release_slots_and_supersede_logic"] = {
        "passed": bool(
            slot_a1["slot_key"] == slot_a2["slot_key"]
            and slot_a1["slot_key"] != slot_hevc["slot_key"]
            and slot_rep1["slot_key"] == slot_rep2["slot_key"]
            and slot_rep2["revision_rank"] > slot_rep1["revision_rank"]
            and nyaasi._is_superseding_release(
                {"name": "old", "infohash": "a"*40, "crc32": "0E3FA497", "revision_rank": 0, "pub_ts": 1000},
                {"name": "new", "infohash": "b"*40, "crc32": "303B2E4C", "revision_rank": 0, "pub_ts": 2000},
            )
            and nyaasi._is_superseding_release(
                {"name": "rep1", "infohash": "c"*40, "crc32": "", "revision_rank": 10, "pub_ts": 1000},
                {"name": "rep2", "infohash": "d"*40, "crc32": "", "revision_rank": 20, "pub_ts": 2000},
            )
        ),
        "slot_a1": slot_a1["slot_key"], "slot_hevc": slot_hevc["slot_key"], "slot_rep1": slot_rep1["slot_key"],
    }

    # Mock qBittorrent WebUI API server (tests login, v5 /stop + v4 /pause fallback, add, optional supersede OFF vs ON, stop_all_seeding)
    import http.server as _hs
    import threading as _th
    mock_state = {"added": [], "stopped": [], "paused": [], "tagged": [], "moved": [], "deleted": [], "use_v4_pause": False}
    mock_torrents = [
        {"hash": "1"*40, "name": "Seed_Uploading.mkv", "state": "uploading"},
        {"hash": "2"*40, "name": "Seed_StalledUP.mkv", "state": "stalledUP"},
        {"hash": "3"*40, "name": "Downloading_Active.mkv", "state": "downloading"},
    ]

    class _MockQbtHandler(_hs.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path.startswith("/api/v2/app/version"):
                b = b"v5.3.1"
            elif self.path.startswith("/api/v2/app/webapiVersion"):
                b = b"2.11.4"
            elif self.path.startswith("/api/v2/torrents/info"):
                b = json.dumps(mock_torrents).encode("utf-8")
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(n).decode("utf-8", errors="replace")
            if self.path == "/api/v2/auth/login":
                self.send_response(200); self.send_header("Set-Cookie", "SID=mock_sid; Path=/"); self.end_headers(); self.wfile.write(b"Ok."); return
            if self.path == "/api/v2/torrents/stop":
                if mock_state["use_v4_pause"]:
                    self.send_response(404); self.end_headers(); return
                mock_state["stopped"].append(raw)
            elif self.path == "/api/v2/torrents/pause":
                mock_state["paused"].append(raw)
            elif self.path == "/api/v2/torrents/add":
                mock_state["added"].append(raw)
            elif self.path == "/api/v2/torrents/addTags":
                mock_state["tagged"].append(raw)
            elif self.path == "/api/v2/torrents/setLocation":
                mock_state["moved"].append(raw)
            elif self.path == "/api/v2/torrents/delete":
                mock_state["deleted"].append(raw)
            self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")

    _qsrv = _hs.HTTPServer(("127.0.0.1", 0), _MockQbtHandler)
    _qport = _qsrv.server_address[1]
    _qt = _th.Thread(target=_qsrv.serve_forever, daemon=True)
    _qt.start()
    try:
        qcli = nyaasi.QBittorrentWebAPIClient(base_url=f"http://127.0.0.1:{_qport}", username="admin", password="secret")
        conn = qcli.test_connection()
        s_v5 = qcli.stop_all_seeding_torrents()
        mock_state["use_v4_pause"] = True
        s_v4 = qcli.stop_all_seeding_torrents()
        mock_state["use_v4_pause"] = False
        v40_tests["V42_T02_qbt_webui_stop_seeding_v5_and_v4_fallback"] = {
            "passed": bool(
                conn["ok"] and conn["seeding_count"] == 2
                and s_v5["stopped_count"] == 2 and len(mock_state["stopped"]) == 1
                and s_v4["stopped_count"] == 2 and len(mock_state["paused"]) == 1
            ),
            "conn": conn, "v5_stopped": s_v5["stopped_count"], "v4_paused_fallback": len(mock_state["paused"]),
        }

        # Test Optional Supersede Policy: OFF (must NOT tag/move/delete) vs ON (quarantine)
        tmp_state = os.path.join(os.path.dirname(out_report), "test_autodl_state.json")
        if os.path.exists(tmp_state):
            os.remove(tmp_state)
        old_sup_en, old_sup_pol = nyaasi.AUTODL_SUPERSEDE_ENABLED, nyaasi.AUTODL_SUPERSEDE_POLICY
        try:
            nyaasi.AUTODL_SUPERSEDE_ENABLED = False
            e1 = [{"name": "[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][0E3FA497].mkv", "link": "magnet:?xt=urn:btih:" + "a"*40, "pub_date": 1797200000}]
            e2 = [{"name": "[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][303B2E4C].mkv", "link": "magnet:?xt=urn:btih:" + "b"*40, "pub_date": 1797201000}]
            e3 = [{"name": "[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][DEADBEEF].mkv", "link": "magnet:?xt=urn:btih:" + "c"*40, "pub_date": 1797202000}]
            r1 = nyaasi.run_autodl_cycle(dry_run=False, client=qcli, entries_override=e1, matcher_override=sm, state_path=tmp_state)
            r2_off = nyaasi.run_autodl_cycle(dry_run=False, client=qcli, entries_override=e2, matcher_override=sm, state_path=tmp_state)
            tags_when_off = len(mock_state["tagged"])
            moves_when_off = len(mock_state["moved"])
            nyaasi.AUTODL_SUPERSEDE_ENABLED = True
            nyaasi.AUTODL_SUPERSEDE_POLICY = "quarantine"
            r3_on = nyaasi.run_autodl_cycle(dry_run=False, client=qcli, entries_override=e3, matcher_override=sm, state_path=tmp_state)
            v40_tests["V42_T03_optional_supersede_off_vs_on_quarantine"] = {
                "passed": bool(
                    r1["added_count"] == 1
                    and r2_off["superseded_count"] == 1 and tags_when_off == 0 and moves_when_off == 0
                    and r3_on["superseded_count"] == 1 and len(mock_state["tagged"]) == 1 and len(mock_state["moved"]) == 1
                ),
                "off_tags": tags_when_off, "on_tags": len(mock_state["tagged"]), "on_moves": len(mock_state["moved"]),
            }
        finally:
            nyaasi.AUTODL_SUPERSEDE_ENABLED, nyaasi.AUTODL_SUPERSEDE_POLICY = old_sup_en, old_sup_pol
            if os.path.exists(tmp_state):
                os.remove(tmp_state)
    finally:
        _qsrv.shutdown()
        _qsrv.server_close()

    # WinSW XML generation & status check
    wmgr = nyaasi.WinSWServiceManager(base_dir=os.path.dirname(out_report))
    xml_out = wmgr.render_xml()
    wst = wmgr.get_status()
    v40_tests["V42_T04_winsw_xml_and_service_status"] = {
        "passed": bool("<id>NyaasiAutoDownloader</id>" in xml_out and "--daemon" in xml_out and "onfailure" in xml_out and wst["ok"]),
        "state": wst["state"], "service_name": wst["service_name"],
    }


    # --- v4.2.1 Tests: Localhost Auth Bypass (HTTP 204 + /api/v2/app/version probe) & WinSW Pre-XML Sanitization ---
    class _MockQbtBypass204Handler(_hs.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path == "/api/v2/app/version":
                self.send_response(200); self.end_headers(); self.wfile.write(b"v5.3.1")
            elif self.path == "/api/v2/app/webapiVersion":
                self.send_response(200); self.end_headers(); self.wfile.write(b"2.11.4")
            elif self.path.startswith("/api/v2/torrents/info"):
                self.send_response(200); self.end_headers(); self.wfile.write(b"[]")
            else:
                self.send_response(404); self.end_headers()
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n: self.rfile.read(n)
            if self.path == "/api/v2/auth/login":
                self.send_response(204); self.end_headers(); return
            self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")

    class _MockQbtDirect204LoginHandler(_hs.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.send_response(403); self.end_headers()
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n: self.rfile.read(n)
            if self.path == "/api/v2/auth/login":
                self.send_response(204); self.end_headers(); return
            self.send_response(404); self.end_headers()

    _bsrv = _hs.HTTPServer(("127.0.0.1", 0), _MockQbtBypass204Handler)
    _bport = _bsrv.server_address[1]
    _th.Thread(target=_bsrv.serve_forever, daemon=True).start()
    _dsrv = _hs.HTTPServer(("127.0.0.1", 0), _MockQbtDirect204LoginHandler)
    _dport = _dsrv.server_address[1]
    _th.Thread(target=_dsrv.serve_forever, daemon=True).start()
    try:
        bcli = nyaasi.QBittorrentWebAPIClient(base_url=f"http://127.0.0.1:{_bport}", username="admin", password="")
        bconn = bcli.test_connection()
        dcli = nyaasi.QBittorrentWebAPIClient(base_url=f"http://127.0.0.1:{_dport}", username="admin", password="")
        dlogin_ok = dcli.login()
        v40_tests["V421_T01_qbt_webui_localhost_bypass_and_http204"] = {
            "passed": bool(bconn.get("ok") and bconn.get("qbt_version") == "v5.3.1" and dlogin_ok is True),
            "bypass_conn": bconn,
            "direct_204_login": dlogin_ok,
        }
    finally:
        _bsrv.shutdown(); _bsrv.server_close()
        _dsrv.shutdown(); _dsrv.server_close()

    # WinSW pre-XML guard & timestamped FATAL log-line filter
    _pre_xml_dir = os.path.join(os.path.dirname(out_report), "test_winsw_pre_xml")
    os.makedirs(_pre_xml_dir, exist_ok=True)
    _fake_exe = os.path.join(_pre_xml_dir, "NyaasiAutoDownloaderService.exe")
    _fake_xml = os.path.join(_pre_xml_dir, "NyaasiAutoDownloaderService.xml")
    if os.path.exists(_fake_xml):
        os.remove(_fake_xml)
    with open(_fake_exe, "wb") as _fx:
        _fx.write(b"MZ")
    try:
        _wm_pre = nyaasi.WinSWServiceManager(base_dir=_pre_xml_dir)
        _st_pre = _wm_pre.get_status()
        _parsed_fatal = nyaasi.WinSWServiceManager._parse_winsw_status_output(
            "2026-12-14 08:39:12,343 FATAL - Unhandled exception\nSystem.IO.FileNotFoundException: Unable to locate xml"
        )
        _parsed_run = nyaasi.WinSWServiceManager._parse_winsw_status_output("Started")
        _parsed_stop = nyaasi.WinSWServiceManager._parse_winsw_status_output("Stopped")
        _expected_pre = "NOT_INSTALLED" if os.name == "nt" else "UNSUPPORTED"
        v40_tests["V421_T02_winsw_pre_xml_and_fatal_log_sanitization"] = {
            "passed": bool(
                _st_pre.get("state") == _expected_pre
                and _parsed_fatal == "NOT_INSTALLED"
                and _parsed_run == "RUNNING"
                and _parsed_stop == "STOPPED"
            ),
            "pre_xml_state": _st_pre.get("state"),
            "parsed_fatal": _parsed_fatal,
        }
    finally:
        if os.path.exists(_fake_exe):
            os.remove(_fake_exe)
        try:
            os.rmdir(_pre_xml_dir)
        except OSError:
            pass


    # --- v4.2.2 Tests: CSRF Origin/Referer Headers, Crash-Proof Auto-DL Error Capture & GUI Toast ---
    _csrf_seen = {"origin": "", "referer": ""}
    class _MockQbtCsrfHandler(_hs.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path == "/api/v2/app/version":
                self.send_response(200); self.end_headers(); self.wfile.write(b"v5.3.1")
            elif self.path.startswith("/api/v2/torrents/info"):
                self.send_response(200); self.end_headers(); self.wfile.write(b"[]")
            else:
                self.send_response(404); self.end_headers()
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n: self.rfile.read(n)
            _csrf_seen["origin"] = self.headers.get("Origin", "")
            _csrf_seen["referer"] = self.headers.get("Referer", "")
            if not _csrf_seen["origin"] or not _csrf_seen["referer"]:
                self.send_response(403); self.end_headers(); self.wfile.write(b"CSRF Forbidden"); return
            self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")

    _csrv = _hs.HTTPServer(("127.0.0.1", 0), _MockQbtCsrfHandler)
    _cport = _csrv.server_address[1]
    _th.Thread(target=_csrv.serve_forever, daemon=True).start()
    try:
        ccli = nyaasi.QBittorrentWebAPIClient(base_url=f"http://127.0.0.1:{_cport}", username="admin", password="")
        add_ok = ccli.add_torrent("magnet:?xt=urn:btih:" + "d"*40, category="My Anime")
        v40_tests["V422_T01_qbt_csrf_origin_referer_headers"] = {
            "passed": bool(add_ok and _csrf_seen["origin"] == f"http://127.0.0.1:{_cport}" and _csrf_seen["referer"] == f"http://127.0.0.1:{_cport}/"),
            "seen": dict(_csrf_seen),
        }
    finally:
        _csrv.shutdown(); _csrv.server_close()

    # Verify per-torrent WebUI failure is captured cleanly into errors[] instead of crashing run_autodl_cycle
    class _FailingClient:
        def add_torrent(self, *a, **kw):
            raise RuntimeError("Simulated WebUI 403 Forbidden")
        def stop_all_seeding_torrents(self):
            return {"ok": True, "stopped_count": 0}
    _err_state = os.path.join(os.path.dirname(out_report), "test_autodl_err_state.json")
    if os.path.exists(_err_state): os.remove(_err_state)
    try:
        _e_fail = [{"name": "[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][0E3FA497].mkv", "link": "magnet:?xt=urn:btih:" + "e"*40, "pub_date": 1797200000}]
        _rf = nyaasi.run_autodl_cycle(dry_run=False, client=_FailingClient(), entries_override=_e_fail, matcher_override=sm, state_path=_err_state)
        v40_tests["V422_T02_autodl_crash_proof_error_capture"] = {
            "passed": bool(_rf.get("ok") is False and _rf.get("error_count") == 1 and "Simulated WebUI 403 Forbidden" in str(_rf.get("error") or "")),
            "error_count": _rf.get("error_count"),
            "error": _rf.get("error"),
        }
    finally:
        if os.path.exists(_err_state): os.remove(_err_state)

    v40_tests["V422_T03_gui_error_toast_displays_res_error"] = {
        "passed": bool("Auto-DL failed: " in html_body and "res.error" in html_body),
    }

    # --- v4.2.3 Tests: Auto-Create Missing Category & Existing Infohash / HTTP 409 Adoption ---
    _v423_state = {"categories": {}, "created": [], "existing_hash": "a" * 40, "dup_hash": "b" * 40, "add_calls": 0}
    class _MockQbt409Handler(_hs.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path == "/api/v2/app/version":
                self.send_response(200); self.end_headers(); self.wfile.write(b"v5.3.1")
            elif self.path == "/api/v2/torrents/categories":
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(_v423_state["categories"]).encode("utf-8"))
            elif self.path.startswith("/api/v2/torrents/info?hashes="):
                h_req = self.path.split("hashes=", 1)[1].lower()
                if h_req in (_v423_state["existing_hash"], _v423_state["dup_hash"]):
                    self.send_response(200); self.end_headers(); self.wfile.write(json.dumps([{"hash": h_req, "name": "Existing"}]).encode("utf-8"))
                else:
                    self.send_response(200); self.end_headers(); self.wfile.write(b"[]")
            elif self.path.startswith("/api/v2/torrents/info"):
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps([{"hash": _v423_state["existing_hash"], "name": "Existing", "state": "stoppedUP"}]).encode("utf-8"))
            else:
                self.send_response(404); self.end_headers()
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(n).decode("utf-8", errors="replace") if n else ""
            if self.path == "/api/v2/torrents/createCategory":
                qs = urllib.parse.parse_qs(body)
                cat = (qs.get("category") or [""])[0]
                if cat:
                    _v423_state["categories"][cat] = {"name": cat, "savePath": ""}
                    _v423_state["created"].append(cat)
                self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")
                return
            if self.path == "/api/v2/torrents/add":
                _v423_state["add_calls"] += 1
                if "My Anime" not in _v423_state["categories"]:
                    self.send_response(409); self.end_headers(); self.wfile.write(b"Conflict: missing category")
                    return
                if _v423_state["dup_hash"] in body.lower():
                    self.send_response(409); self.end_headers(); self.wfile.write(b"Conflict: duplicate")
                    return
                self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")
                return
            self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")

    _s409 = _hs.HTTPServer(("127.0.0.1", 0), _MockQbt409Handler)
    _p409 = _s409.server_address[1]
    _th.Thread(target=_s409.serve_forever, daemon=True).start()
    _st423 = os.path.join(os.path.dirname(out_report), "test_autodl_v423_state.json")
    if os.path.exists(_st423): os.remove(_st423)
    try:
        cli423 = nyaasi.QBittorrentWebAPIClient(base_url=f"http://127.0.0.1:{_p409}", username="admin", password="")
        r_new = cli423.add_torrent("magnet:?xt=urn:btih:" + "c"*40, category="My Anime")
        v40_tests["V423_T01_auto_create_missing_category"] = {
            "passed": bool(r_new is True and "My Anime" in _v423_state["created"]),
            "created": list(_v423_state["created"]),
        }
        r_dup = cli423.add_torrent("magnet:?xt=urn:btih:" + _v423_state["dup_hash"], category="My Anime")
        _e423 = [
            {"name": "[Erai-raws] Ao no Hako Season 2 - 10 [1080p NF WEB-DL AVC EAC3][MultiSub][0E3FA497].mkv", "link": "magnet:?xt=urn:btih:" + _v423_state["existing_hash"], "pub_date": 1797200000},
            {"name": "[Erai-raws] Ao no Hako Season 2 - 11 [1080p NF WEB-DL AVC EAC3][MultiSub][1E3FA498].mkv", "link": "magnet:?xt=urn:btih:" + _v423_state["dup_hash"], "pub_date": 1797200010},
        ]
        _prev_cat = nyaasi.AUTODL_QBT_CATEGORY
        nyaasi.AUTODL_QBT_CATEGORY = "My Anime"
        try:
            _res423 = nyaasi.run_autodl_cycle(dry_run=False, client=cli423, entries_override=_e423, matcher_override=sm, state_path=_st423)
        finally:
            nyaasi.AUTODL_QBT_CATEGORY = _prev_cat
        v40_tests["V423_T02_adopt_existing_infohash_and_409"] = {
            "passed": bool(r_dup == "already_in_qbt" and _res423.get("ok") is True and _res423.get("error_count") == 0 and _res423.get("already_in_qbt_count") == 2),
            "r_dup": r_dup,
            "already_in_qbt_count": _res423.get("already_in_qbt_count"),
            "error_count": _res423.get("error_count"),
        }
    finally:
        _s409.shutdown(); _s409.server_close()
        if os.path.exists(_st423): os.remove(_st423)

    # --- v4.3.0 Tests: Download Manager Tab, All qBittorrent Columns, Multi-Sort, Search & Bulk Category Scanner ---
    _dm_state = {
        "categories": {},
        "torrents": [
            {"hash": "1"*40, "name": "[Erai-raws] Show A - 01.mkv", "category": "", "state": "stoppedUP", "size": 500000000, "progress": 1.0, "added_on": 1797200001},
            {"hash": "2"*40, "name": "[SubsPlease] Show B - 02.mkv", "category": "My Anime", "state": "downloading", "size": 600000000, "progress": 0.5, "added_on": 1797200002},
            {"hash": "3"*40, "name": "[ToonsHub] Show C - 03.mkv", "category": "Other", "state": "error", "size": 700000000, "progress": 0.0, "added_on": 1797200003},
        ],
        "set_cat_batches": [],
    }
    class _MockQbtDmHandler(_hs.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path == "/api/v2/app/version":
                self.send_response(200); self.end_headers(); self.wfile.write(b"v5.3.1")
            elif self.path == "/api/v2/torrents/categories":
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(_dm_state["categories"]).encode("utf-8"))
            elif self.path.startswith("/api/v2/torrents/info"):
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(_dm_state["torrents"]).encode("utf-8"))
            else:
                self.send_response(404); self.end_headers()
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(n).decode("utf-8", errors="replace") if n else ""
            qs = urllib.parse.parse_qs(body)
            if self.path == "/api/v2/torrents/createCategory":
                cat = (qs.get("category") or [""])[0]
                if cat: _dm_state["categories"][cat] = {"name": cat, "savePath": ""}
                self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")
                return
            if self.path == "/api/v2/torrents/setCategory":
                hs = [x for x in (qs.get("hashes") or [""])[0].split("|") if x]
                cat = (qs.get("category") or [""])[0]
                _dm_state["set_cat_batches"].append({"hashes": hs, "category": cat})
                for t in _dm_state["torrents"]:
                    if t["hash"] in hs:
                        t["category"] = cat
                self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")
                return
            self.send_response(200); self.end_headers(); self.wfile.write(b"Ok.")

    _sdm = _hs.HTTPServer(("127.0.0.1", 0), _MockQbtDmHandler)
    _pdm = _sdm.server_address[1]
    _th.Thread(target=_sdm.serve_forever, daemon=True).start()
    try:
        dm_cli = nyaasi.QBittorrentWebAPIClient(base_url=f"http://127.0.0.1:{_pdm}", username="admin", password="")
        res_scan = nyaasi.scan_and_categorize_all_torrents(category="My Anime", client=dm_cli)
        v40_tests["V430_T01_bulk_scan_and_categorize_all_torrents"] = {
            "passed": bool(
                res_scan.get("ok") is True
                and res_scan.get("total_scanned") == 3
                and res_scan.get("already_categorized") == 1
                and res_scan.get("updated_count") == 2
                and all(t["category"] == "My Anime" for t in _dm_state["torrents"])
                and "My Anime" in _dm_state["categories"]
            ),
            "result": res_scan,
        }
        # Verify chunking on set_category
        chunk_cnt = dm_cli.set_category(["h" + str(i) for i in range(12)], "My Anime", chunk_size=5)
        v40_tests["V430_T02_set_category_chunking"] = {
            "passed": bool(chunk_cnt == 3),
            "chunks": chunk_cnt,
        }
    finally:
        _sdm.shutdown(); _sdm.server_close()

    _dm_required_tokens = [
        'data-tab="downloads"',
        'Download Manager',
        'id="tab-downloads"',
        'id="dm-search"',
        'id="dm-sort-add-col"',
        'id="dm-multisort-mode"',
        'categorizeAllTorrents()',
        '/api/qbt/torrents',
        '/api/qbt/categorize-all',
        'infohash_v1',
        'infohash_v2',
        'downloaded_session',
        'seeding_time',
        'availability',
        'content_path',
    ]
    _dm_missing = [tok for tok in _dm_required_tokens if tok not in html_body]
    v40_tests["V430_T03_download_manager_ui_columns_multisort_search"] = {
        "passed": len(_dm_missing) == 0,
        "missing_tokens": _dm_missing,
    }

    # --- v4.4.0 Tests: Windows Instant Replay 1:1 LogHub (Discrete File, CRC32 #CHECKPOINT, Per-Level Rings & ZIP Export) ---
    import zipfile as _zf
    import io as _io
    nyaasi.configure_logging("TRACE")
    nyaasi.logger.trace("[V440] trace line")
    nyaasi.logger.info("[V440] info line")
    nyaasi.logger.warning("[V440] warn line")
    nyaasi.logger.error("[V440] err line")
    nyaasi._LOG_HUB.flush_and_checkpoint()
    _vrep = nyaasi.verify_log_file()
    v40_tests["V440_T01_loghub_discrete_file_and_crc32_checkpoint"] = {
        "passed": bool(
            _vrep.get("ok") is True
            and _vrep.get("checkpoints", 0) >= 1
            and _vrep.get("checkpoint_failures", 0) == 0
            and _vrep.get("nul_bytes", 0) == 0
            and "nyaasi_log_" in os.path.basename(_vrep.get("path", ""))
        ),
        "verify_report": _vrep,
    }
    _inm, _ibytes, _ict = nyaasi._LOG_HUB.export_logs_by_levels(["ERROR", "WARNING", "INFO", "TRACE"], mode="individual", archive=True)
    _anm, _abytes, _act = nyaasi._LOG_HUB.export_logs_by_levels(["ERROR", "WARNING"], mode="accumulated", archive=True)
    with _zf.ZipFile(_io.BytesIO(_ibytes)) as _z1:
        _ifiles = _z1.namelist()
    with _zf.ZipFile(_io.BytesIO(_abytes)) as _z2:
        _afiles = _z2.namelist()
    _q_err = nyaasi._LOG_HUB.query_entries(levels="ERROR", tail=50)
    v40_tests["V440_T02_loghub_per_level_rings_and_export_zip"] = {
        "passed": bool(len(_ifiles) == 4 and len(_afiles) == 1 and any("[V440] err line" in e["msg"] for e in _q_err["entries"])),
        "individual_files": _ifiles,
        "accumulated_files": _afiles,
    }
    _lh_tokens = ["Filter Levels v", "Export Levels v", "Verify CRC32", "/api/logs/verify", "/api/logs/export-levels", "const esc = s => escapeHtml(s);"]
    _lh_missing = [tok for tok in _lh_tokens if tok not in html_body]
    v40_tests["V440_T03_gui_loghub_filter_export_popovers"] = {
        "passed": len(_lh_missing) == 0,
        "missing_tokens": _lh_missing,
    }


    # --- v4.5.0 Tests: Live GUI, 'All torrents', Strict Seeding Filter, Calendar Filter, Nyaa.si Search, Function-Based Service Manager & 100% WinSW XML ---
    v40_tests["V450_T01_compute_trigger_seconds"] = {
        "passed": bool(
            nyaasi.compute_trigger_seconds(30, "seconds", 5) == 30
            and nyaasi.compute_trigger_seconds(15, "minutes", 10) == 900
            and nyaasi.compute_trigger_seconds(2, "hours", 10) == 7200
            and nyaasi.compute_trigger_seconds(1, "seconds", 5) == 5
        ),
    }

    _orig_vals = (
        nyaasi.WINSW_ID, nyaasi.WINSW_NAME, nyaasi.WINSW_STARTMODE, nyaasi.WINSW_DELAYED_AUTO_START,
        nyaasi.WINSW_DEPEND, nyaasi.WINSW_PRIORITY, nyaasi.WINSW_STOPTIMEOUT, nyaasi.WINSW_STOP_PARENT_PROCESS_FIRST,
        nyaasi.WINSW_WAITHINT, nyaasi.WINSW_SLEEPTIME, nyaasi.WINSW_HIDEWINDOW, nyaasi.WINSW_INTERACTIVE,
        nyaasi.WINSW_BEEP_ON_SHUTDOWN, nyaasi.WINSW_RESETFAILURE, nyaasi.WINSW_LOG_MODE, nyaasi.WINSW_LOG_PATTERN,
        nyaasi.WINSW_LOG_AUTO_ROLL_AT_TIME, nyaasi.WINSW_LOG_ZIP_OLDER_THAN_DAYS, nyaasi.WINSW_LOG_OUT_DISABLED,
        nyaasi.WINSW_LOG_ERR_DISABLED, nyaasi.WINSW_SERVICEACCOUNT_DOMAIN, nyaasi.WINSW_SERVICEACCOUNT_USERNAME,
        nyaasi.WINSW_SECURITY_DESCRIPTOR, nyaasi.WINSW_ENV_VARS, nyaasi.WINSW_DOWNLOADS_JSON,
        nyaasi.WINSW_SHARED_DIRS_JSON, nyaasi.WINSW_EXTENSIONS_XML,
        nyaasi.SERVICE_FUNC_STOP_SEEDING, nyaasi.SERVICE_FUNC_AUTO_DOWNLOAD,
        nyaasi.SERVICE_STOP_SEEDING_VALUE, nyaasi.SERVICE_STOP_SEEDING_UNIT,
        nyaasi.SERVICE_AUTODL_VALUE, nyaasi.SERVICE_AUTODL_UNIT,
    )
    try:
        nyaasi.WINSW_ID = "NyaasiTestSvc"
        nyaasi.WINSW_NAME = "Nyaasi Test Service"
        nyaasi.WINSW_STARTMODE = "Automatic"
        nyaasi.WINSW_DELAYED_AUTO_START = True
        nyaasi.WINSW_DEPEND = "Tcpip,Dnscache"
        nyaasi.WINSW_PRIORITY = "AboveNormal"
        nyaasi.WINSW_STOPTIMEOUT = "20 sec"
        nyaasi.WINSW_STOP_PARENT_PROCESS_FIRST = True
        nyaasi.WINSW_WAITHINT = "15 sec"
        nyaasi.WINSW_SLEEPTIME = "2 sec"
        nyaasi.WINSW_HIDEWINDOW = True
        nyaasi.WINSW_INTERACTIVE = False
        nyaasi.WINSW_BEEP_ON_SHUTDOWN = True
        nyaasi.WINSW_RESETFAILURE = "2 hours"
        nyaasi.WINSW_LOG_MODE = "roll-by-size-time"
        nyaasi.WINSW_LOG_PATTERN = "yyyyMMdd"
        nyaasi.WINSW_LOG_AUTO_ROLL_AT_TIME = "00:00:00"
        nyaasi.WINSW_LOG_ZIP_OLDER_THAN_DAYS = 7
        nyaasi.WINSW_LOG_OUT_DISABLED = False
        nyaasi.WINSW_LOG_ERR_DISABLED = False
        nyaasi.WINSW_SERVICEACCOUNT_DOMAIN = "WORKGROUP"
        nyaasi.WINSW_SERVICEACCOUNT_USERNAME = "svc_user"
        nyaasi.WINSW_SECURITY_DESCRIPTOR = "D:(A;;GA;;;SY)"
        nyaasi.WINSW_ENV_VARS = "FOO=BAR\nBAZ=123"
        nyaasi.WINSW_DOWNLOADS_JSON = '[{"from":"https://example.com/a","to":"a.bin","failOnError":false}]'
        nyaasi.WINSW_SHARED_DIRS_JSON = json.dumps([{"label": "Z:", "uncpath": r"\\srv\share"}])
        nyaasi.WINSW_EXTENSIONS_XML = '<extension enabled="true" id="killOnStartup" className="winsw.Plugins.RunawayProcessKiller.RunawayProcessKillerExtension" />'
        nyaasi.SERVICE_FUNC_STOP_SEEDING = True
        nyaasi.SERVICE_FUNC_AUTO_DOWNLOAD = False
        nyaasi.SERVICE_STOP_SEEDING_VALUE = 45
        nyaasi.SERVICE_STOP_SEEDING_UNIT = "seconds"
        nyaasi.SERVICE_AUTODL_VALUE = 2
        nyaasi.SERVICE_AUTODL_UNIT = "hours"
        _xml_out = nyaasi.WinSWServiceManager(base_dir=tempfile.gettempdir()).render_xml()
        _req_xml_tags = [
            "<id>NyaasiTestSvc</id>",
            "<delayedAutoStart>true</delayedAutoStart>",
            "<depend>Tcpip</depend>",
            "<depend>Dnscache</depend>",
            "<priority>AboveNormal</priority>",
            "<stoptimeout>20 sec</stoptimeout>",
            "<stopparentprocessfirst>true</stopparentprocessfirst>",
            "<waithint>15 sec</waithint>",
            "<sleeptime>2 sec</sleeptime>",
            "<hidewindow>true</hidewindow>",
            "<beeponshutdown>true</beeponshutdown>",
            "<resetfailure>2 hours</resetfailure>",
            'mode="roll-by-size-time"',
            "<autoRollAtTime>00:00:00</autoRollAtTime>",
            "<zipOlderThanNumDays>7</zipOlderThanNumDays>",
            "<serviceaccount>",
            "<securityDescriptor>D:(A;;GA;;;SY)</securityDescriptor>",
            'name="NYAASI_SERVICE_FUNCTIONS" value="stop_seeding"',
            'name="NYAASI_STOP_SEEDING_TRIGGER" value="45 seconds"',
            'name="NYAASI_AUTODL_TRIGGER" value="2 hours"',
            'name="FOO" value="BAR"',
            "<download ",
            "<sharedDirectoryMapping>",
            "<extensions>",
        ]
        _xml_missing = [t for t in _req_xml_tags if t not in _xml_out]
        v40_tests["V450_T02_winsw_100pct_xml_and_function_deployment"] = {
            "passed": len(_xml_missing) == 0,
            "missing_tags": _xml_missing,
        }
    finally:
        (
            nyaasi.WINSW_ID, nyaasi.WINSW_NAME, nyaasi.WINSW_STARTMODE, nyaasi.WINSW_DELAYED_AUTO_START,
            nyaasi.WINSW_DEPEND, nyaasi.WINSW_PRIORITY, nyaasi.WINSW_STOPTIMEOUT, nyaasi.WINSW_STOP_PARENT_PROCESS_FIRST,
            nyaasi.WINSW_WAITHINT, nyaasi.WINSW_SLEEPTIME, nyaasi.WINSW_HIDEWINDOW, nyaasi.WINSW_INTERACTIVE,
            nyaasi.WINSW_BEEP_ON_SHUTDOWN, nyaasi.WINSW_RESETFAILURE, nyaasi.WINSW_LOG_MODE, nyaasi.WINSW_LOG_PATTERN,
            nyaasi.WINSW_LOG_AUTO_ROLL_AT_TIME, nyaasi.WINSW_LOG_ZIP_OLDER_THAN_DAYS, nyaasi.WINSW_LOG_OUT_DISABLED,
            nyaasi.WINSW_LOG_ERR_DISABLED, nyaasi.WINSW_SERVICEACCOUNT_DOMAIN, nyaasi.WINSW_SERVICEACCOUNT_USERNAME,
            nyaasi.WINSW_SECURITY_DESCRIPTOR, nyaasi.WINSW_ENV_VARS, nyaasi.WINSW_DOWNLOADS_JSON,
            nyaasi.WINSW_SHARED_DIRS_JSON, nyaasi.WINSW_EXTENSIONS_XML,
            nyaasi.SERVICE_FUNC_STOP_SEEDING, nyaasi.SERVICE_FUNC_AUTO_DOWNLOAD,
            nyaasi.SERVICE_STOP_SEEDING_VALUE, nyaasi.SERVICE_STOP_SEEDING_UNIT,
            nyaasi.SERVICE_AUTODL_VALUE, nyaasi.SERVICE_AUTODL_UNIT,
        ) = _orig_vals

    _v450_html_tokens = [
        'data-lbl="All torrents">All torrents</option>',
        'ACTIVE_SEEDING_STATES',
        'dm-date-from',
        'dm-date-to',
        'dm-date-field',
        'data-tab="nyaasearch"',
        'Nyaa.si search',
        'id="tab-nyaasearch"',
        'nyaa-inspector-body',
        'Service Manager',
        'chk-func-stop-seeding',
        'chk-func-auto-download',
        'sel-stop-seed-unit',
        'sel-autodl-unit',
        'fields-winsw',
        'winsw-xml-preview',
        'btn-live-toggle',
        'LIVE_AUTO_REFRESH',
    ]
    _v450_missing = [tok for tok in _v450_html_tokens if tok not in html_body]
    v40_tests["V450_T03_gui_v450_all_7_features_verified"] = {
        "passed": len(_v450_missing) == 0 and "Status: All Torrents" not in html_body and "Auto-DL &amp; WinSW" not in html_body,
        "missing_tokens": _v450_missing,
    }


    # --- v4.8.0 Tests: Total Centralized Byte-Level TRACE Logging, Uncrippled Nyaa.si Search & 1:1 qBT Status Parity ---
    import logging as _std_log
    _ext_lg = _std_log.getLogger("v460_external_module_probe")
    _ext_lg.info("[V460_EXT_MOD] routed through root bridge")
    _tmp_json = os.path.join(tempfile.gettempdir(), "v460_io_probe.json")
    with open(_tmp_json, "w", encoding="utf-8") as _fj:
        _fj.write('{"probe": 460}')
    _ = nyaasi._read_json_file(_tmp_json)
    try:
        os.remove(_tmp_json)
    except OSError:
        pass
    _hub_ref = nyaasi._LOG_HUB
    _q_all = _hub_ref.query_entries(levels=["TRACE", "INFO", "WARNING", "ERROR"], tail=2000) if _hub_ref else {"entries": []}
    _msgs = [e.get("msg", "") for e in _q_all.get("entries", [])]
    v40_tests["V460_T01_total_centralized_trace_io_logging"] = {
        "passed": bool(
            nyaasi._CONFIG_DEFAULTS.get("LOG_LEVEL") == "TRACE"
            and any("[V460_EXT_MOD] routed through root bridge" in m for m in _msgs)
            and any("READ_JSON" in m and "bytes=" in m for m in _msgs)
            and any("SYS_OPEN" in m for m in _msgs)
        ),
        "default_log_level": nyaasi._CONFIG_DEFAULTS.get("LOG_LEVEL"),
    }

    _nyaa_src_txt = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nyaasi.py"), encoding="utf-8").read()
    _v460_nyaa_ok = (
        'id="nyaa-al-only"' not in html_body
        and 'id="nyaa-batch-only"' not in html_body
        and "Engine Operators (type in query)" not in html_body
        and 'id="nyaa-exec-info"' in html_body
        and "engine_backed" in _nyaa_src_txt
    )
    v40_tests["V460_T02_uncrippled_nyaa_search_engine_backed"] = {"passed": bool(_v460_nyaa_ok)}

    _dm_status_tokens = [
        'value="all" data-lbl="All torrents"',
        'value="downloading" data-lbl="Downloading"',
        'value="seeding" data-lbl="Seeding"',
        'value="completed" data-lbl="Completed"',
        'value="running" data-lbl="Running"',
        'value="stopped" data-lbl="Stopped"',
        'value="active" data-lbl="Active"',
        'value="inactive" data-lbl="Inactive"',
        'value="stalled" data-lbl="Stalled"',
        'value="stalled_uploading" data-lbl="Stalled Uploading"',
        'value="stalled_downloading" data-lbl="Stalled Downloading"',
        'value="checking" data-lbl="Checking"',
        'value="moving" data-lbl="Moving"',
        'value="errored" data-lbl="Errored"',
        'function dmUpdateStatusDropdownCounts(',
        'QBT_STATE_LABELS',
        'function clientLog(',
    ]
    _dm_missing = [t for t in _dm_status_tokens if t not in html_body]
    v40_tests["V460_T03_download_manager_1to1_qbt_status_parity"] = {
        "passed": len(_dm_missing) == 0 and callable(getattr(nyaasi, "_dm_matches_status", None)),
        "missing_tokens": _dm_missing,
    }

    # --- v4.8.0 Tests: retrieve_url Standalone Fix, 15k-Torrent Server-Side Delta/Paging Perf, Sentinel-Safe Calendar Sort & Removable Chip ---
    _v470_ret_ok = callable(getattr(nyaasi, "retrieve_url", None))
    _v470_mock_html = '<tbody><tr class="default"><td></td><td><a href="/view/999001" title="[SubsPlease] Test Anime - 01 (1080p) [ABCDEF12].mkv">[SubsPlease] Test Anime - 01 (1080p) [ABCDEF12].mkv</a></td><td><a href="magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"></a></td><td>1.4 GiB</td><td data-timestamp="1765700000">2025-12-14</td><td>120</td><td>10</td><td>500</td></tr></tbody>'
    _v470_sres = nyaasi.search_nyaa_detailed(query="erai-raws | subsplease 1080p", html_override=_v470_mock_html)
    v40_tests["V470_T01_standalone_retrieve_url_and_nyaa_search"] = {
        "passed": bool(
            _v470_ret_ok
            and _v470_sres.get("ok")
            and len(_v470_sres.get("results") or []) == 1
            and "Engine Operators (type in query)" not in html_body
        ),
        "retrieve_url_callable": _v470_ret_ok,
        "result_count": len(_v470_sres.get("results") or []),
    }

    import time as _t470
    _synth_15k = [
        {
            "hash": f"h{i:05d}",
            "name": f"[Erai-raws] Show {i % 500} - {i % 24:02d} [1080p].mkv",
            "state": "uploading" if i % 100 == 0 else ("stoppedUP" if i % 10 == 0 else "error"),
            "category": "My Anime" if i % 5 != 0 else "",
            "size": 1000000 + i * 1024,
            "progress": 1.0 if i % 10 == 0 else 0.0,
            "amount_left": 0 if i % 10 == 0 else 500000,
            "dlspeed": 0,
            "upspeed": 1024 if i % 100 == 0 else 0,
            "added_on": 1700000000 + i * 60,
            "completion_on": (1700000500 + i * 60) if i % 10 == 0 else -1,
        }
        for i in range(15000)
    ]
    _t0_15k = _t470.perf_counter()
    _q15 = nyaasi.query_download_manager_torrents(
        _synth_15k, target_cat="My Anime", status_filter="all",
        sort_spec="added_on:desc,name:asc", page=2, page_size=100,
    )
    _ms_15k = round((_t470.perf_counter() - _t0_15k) * 1000.0, 2)
    v40_tests["V470_T02_server_side_15k_torrent_query_perf_and_pagination"] = {
        "passed": bool(
            _q15["total"] == 15000
            and _q15["filtered_total"] == 15000
            and _q15["page"] == 2
            and _q15["total_pages"] == 150
            and len(_q15["torrents"]) == 100
            and _q15["status_counts"]["seeding"] == 150
            and _ms_15k < 1500.0
        ),
        "elapsed_ms": _ms_15k,
        "total_pages": _q15["total_pages"],
        "page2_rows": len(_q15["torrents"]),
    }

    _cal_rows = [
        {"hash": "a", "name": "UncompletedNeg1", "completion_on": -1, "added_on": 1700000100},
        {"hash": "b", "name": "CompletedOld", "completion_on": 1700001000, "added_on": 1700000200},
        {"hash": "c", "name": "SentinelMax", "completion_on": 4294967295, "added_on": 1700000300},
        {"hash": "d", "name": "CompletedNew", "completion_on": 1700009000, "added_on": 1700000400},
        {"hash": "e", "name": "UncompletedZero", "completion_on": 0, "added_on": 1700000500},
    ]
    _asc = nyaasi.query_download_manager_torrents(_cal_rows, sort_spec="completion_on:asc")["torrents"]
    _desc = nyaasi.query_download_manager_torrents(_cal_rows, sort_spec="completion_on:desc")["torrents"]
    _swapped = nyaasi.query_download_manager_torrents(_cal_rows, date_field="completion_on", date_from=1700009500, date_to=1700000500)["torrents"]
    v40_tests["V470_T03_sentinel_safe_calendar_sorting_and_date_bounds"] = {
        "passed": bool(
            [_r["name"] for _r in _asc[:2]] == ["CompletedOld", "CompletedNew"]
            and [_r["name"] for _r in _desc[:2]] == ["CompletedNew", "CompletedOld"]
            and len(_swapped) == 2
        ),
        "asc_top2": [_r["name"] for _r in _asc[:2]],
        "desc_top2": [_r["name"] for _r in _desc[:2]],
        "swapped_range_count": len(_swapped),
    }

    _v470_html_tokens = [
        'id="dm-page-buttons"',
        'id="dm-page-jump"',
        'function dmJumpToPage()',
        'id="dm-cal-active-chip"',
        'function dmClearDateFilter()',
        'value="last_activity"',
        'value="seen_complete"',
        'params.set("paged", "1")',
    ]
    _v470_html_missing = [t for t in _v470_html_tokens if t not in html_body]
    v40_tests["V470_T04_html_page_selector_jump_and_removable_cal_chip"] = {
        "passed": len(_v470_html_missing) == 0,
        "missing_tokens": _v470_html_missing,
    }

    # --- v4.8.0 Tests: Permanent Seasonal-Transition Hardening ---
    # V480_T01: Comma-truncated & word-truncated seasonal LN titles (e.g. SubsPlease Odebu Akujo)
    _v480_cache = {
        "all_titles": [
            "Odebu Akujo ni Tensei Shitara, Naze ka Last Boss Ouji-sama ni Shuuchaku Sareteimasu",
            "The Final-Boss Prince is Somehow Obsessed with the Chubby Villainess Reincarnated Me",
            "Majutsu wo Kiwamete Tabi ni Deta Tensei Elf Moteamashita Jumyou de Ikeru Densetsu to Naru",
            "Kusuriya no Hitorigoto 3rd Season",
            "The Apothecary Diaries Season 3",
        ],
        "anime": [
            {
                "id": 207782,
                "status": "CURRENT",
                "progress": 0,
                "episodes": 12,
                "romaji": "Odebu Akujo ni Tensei Shitara, Naze ka Last Boss Ouji-sama ni Shuuchaku Sareteimasu",
                "english": "The Final-Boss Prince is Somehow Obsessed with the Chubby Villainess Reincarnated Me",
            },
            {
                "id": 209001,
                "status": "CURRENT",
                "progress": 0,
                "episodes": 12,
                "romaji": "Majutsu wo Kiwamete Tabi ni Deta Tensei Elf Moteamashita Jumyou de Ikeru Densetsu to Naru",
            },
            {
                "id": 195516,
                "status": "COMPLETED",
                "progress": 12,
                "episodes": 12,
                "romaji": "Kusuriya no Hitorigoto 3rd Season",
                "english": "The Apothecary Diaries Season 3",
            },
        ]
    }
    _m480 = nyaasi.AniListTitleMatcher(_v480_cache)
    _sc_comma, _lbl_comma = _m480.match_details("[SubsPlease] Odebu Akujo ni Tensei Shitara - 01 (1080p) [1E8C7780].mkv")
    _sc_trunc, _lbl_trunc = _m480.match_details("[SubsPlease] Majutsu wo Kiwamete Tabi ni Deta Tensei Elf - 01 (1080p).mkv")
    _sc_unrel, _lbl_unrel = _m480.match_details("[SubsPlease] Completely Unrelated Seasonal Anime - 01 (1080p).mkv")
    _sc_wrong_s, _lbl_wrong_s = _m480.match_details("[SubsPlease] Odebu Akujo ni Tensei Shitara S02E01 (1080p).mkv")
    v40_tests["V480_T01_comma_and_truncated_seasonal_title_matching"] = {
        "passed": bool(
            _sc_comma >= 100.0
            and _sc_trunc >= 100.0
            and _sc_unrel < 50.0
            and _sc_wrong_s < 50.0
        ),
        "comma_score": _sc_comma,
        "comma_label": _lbl_comma,
        "trunc_score": _sc_trunc,
        "trunc_label": _lbl_trunc,
        "unrelated_score": _sc_unrel,
        "wrong_season_score": _sc_wrong_s,
    }

    # V480_T02: SWR hard staleness ceiling forces sync refresh & _wait_for_swr_refresh joins thread
    import tempfile, shutil
    _td480 = tempfile.mkdtemp(prefix="nyaasi_v480_swr_")
    _orig_find = nyaasi._find_data_file
    _orig_fetch = nyaasi.fetch_anilist_anime_lists
    _orig_swr_max = nyaasi.ANILIST_SWR_MAX_STALE_SEC
    _orig_ttl = nyaasi.ANILIST_CACHE_TTL
    _orig_swr = nyaasi.ANILIST_SWR_CACHE
    try:
        _auth_f = os.path.join(_td480, "auth.json")
        _cache_f = os.path.join(_td480, "cache.json")
        with open(_auth_f, "w", encoding="utf-8") as _af:
            json.dump({"access_token": "tok_v480", "user_id": 1, "username": "u"}, _af)
        with open(_cache_f, "w", encoding="utf-8") as _cf:
            json.dump({
                "fetched_at": time.time() - 427250,
                "statuses": ["CURRENT", "COMPLETED"],
                "anime_count": 1,
                "all_titles": ["Old Show"],
                "entries": [{"id": 1, "status": "CURRENT", "titles": ["Old Show"]}],
            }, _cf)
        def _mock_find(fn):
            return _auth_f if "auth" in fn else _cache_f
        def _mock_fetch_sync(*args, **kwargs):
            return {
                "fetched_at": time.time(),
                "statuses": ["CURRENT", "COMPLETED"],
                "anime_count": 2,
                "title_count": 2,
                "status_counts": {"CURRENT": 2, "COMPLETED": 0},
                "all_titles": ["Old Show", "Brand New Winter 2027 Anime"],
                "anime": [
                    {"id": 1, "status": "CURRENT", "all_titles": ["Old Show"]},
                    {"id": 2, "status": "CURRENT", "all_titles": ["Brand New Winter 2027 Anime"]},
                ],
            }
        nyaasi._find_data_file = _mock_find
        nyaasi.fetch_anilist_anime_lists = _mock_fetch_sync
        nyaasi.ANILIST_CACHE_TTL = 300
        nyaasi.ANILIST_SWR_CACHE = True
        nyaasi.ANILIST_SWR_MAX_STALE_SEC = 3600
        _res_sync = nyaasi._load_anilist_titles_for_search()
        _sync_has_new = "Brand New Winter 2027 Anime" in (_res_sync.get("all_titles") or [])

        with open(_cache_f, "w", encoding="utf-8") as _cf:
            json.dump({
                "fetched_at": time.time() - 600,
                "statuses": ["CURRENT", "COMPLETED"],
                "anime_count": 1,
                "all_titles": ["Old Show"],
                "entries": [{"id": 1, "status": "CURRENT", "titles": ["Old Show"]}],
            }, _cf)
        def _mock_fetch_bg(*args, **kwargs):
            time.sleep(0.15)
            return {
                "fetched_at": time.time(),
                "statuses": ["CURRENT", "COMPLETED"],
                "anime_count": 2,
                "all_titles": ["Old Show", "BG Refreshed Show"],
                "entries": [
                    {"id": 1, "status": "CURRENT", "titles": ["Old Show"]},
                    {"id": 3, "status": "CURRENT", "titles": ["BG Refreshed Show"]},
                ],
            }
        nyaasi.fetch_anilist_anime_lists = _mock_fetch_bg
        _res_swr = nyaasi._load_anilist_titles_for_search()
        nyaasi._wait_for_swr_refresh(timeout=5.0)
        with open(_cache_f, "r", encoding="utf-8") as _cf:
            _disk_after = json.load(_cf)
        _bg_persisted = "BG Refreshed Show" in (_disk_after.get("all_titles") or [])
        v40_tests["V480_T02_swr_hard_stale_sync_and_thread_join"] = {
            "passed": bool(_sync_has_new and _bg_persisted),
            "sync_has_new_seasonal_show": _sync_has_new,
            "swr_bg_persisted_after_join": _bg_persisted,
        }
    finally:
        nyaasi._find_data_file = _orig_find
        nyaasi.fetch_anilist_anime_lists = _orig_fetch
        nyaasi.ANILIST_SWR_MAX_STALE_SEC = _orig_swr_max
        nyaasi.ANILIST_CACHE_TTL = _orig_ttl
        nyaasi.ANILIST_SWR_CACHE = _orig_swr
        shutil.rmtree(_td480, ignore_errors=True)

    # V480_T03: Speculative look-ahead empty HTTP response must NOT abort search or lose Page 1 results
    _orig_ret = nyaasi.retrieve_url
    _orig_pp = nyaasi.prettyPrinter
    _orig_as = nyaasi.AUTO_SELECT_BADGE
    _emitted_480 = []
    try:
        _now_ts = int(time.time())
        _p1_html = (
            '<table><tbody><tr class="default">'
            '<td><a href="/?c=1_2"></a></td>'
            '<td><a href="/view/999001" title="[SubsPlease] Seasonal Show - 01 (1080p).mkv">[SubsPlease] Seasonal Show - 01 (1080p).mkv</a></td>'
            '<td><a href="/download/999001.torrent"></a><a href="magnet:?xt=urn:btih:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"></a></td>'
            '<td>500.0 MiB</td>'
            '<td data-timestamp="{ts}">2027-01-02 01:00</td>'
            '<td>100</td><td>5</td><td>500</td>'
            '</tr></tbody></table>'
        ).format(ts=_now_ts)
        def _mock_ret_480(u):
            if "&p=1" in u:
                return _p1_html
            return ""
        nyaasi.retrieve_url = _mock_ret_480
        nyaasi.prettyPrinter = lambda item: _emitted_480.append(item)
        nyaasi.AUTO_SELECT_BADGE = False
        _eng480 = nyaasi.nyaasi()
        _eng480.search("Seasonal%20Show")
        _has_alarm = any("ALARM" in str(it.get("name", "")) or "OUTAGE" in str(it.get("name", "")) for it in _emitted_480)
        _has_p1 = any("Seasonal Show - 01" in str(it.get("name", "")) for it in _emitted_480)
        v40_tests["V480_T03_speculative_empty_page_no_false_abort"] = {
            "passed": bool(_has_p1 and not _has_alarm),
            "emitted_count": len(_emitted_480),
            "has_page1_result": _has_p1,
            "false_alarm_emitted": _has_alarm,
        }
    finally:
        nyaasi.retrieve_url = _orig_ret
        nyaasi.prettyPrinter = _orig_pp
        nyaasi.AUTO_SELECT_BADGE = _orig_as

    all_v40_ok = all(v["passed"] for v in v40_tests.values())
    report["v40_all_domains_and_gui_tests"] = {"passed": all_v40_ok, "cases": v40_tests}

    report["all_passed"] = bool(report["deterministic_replay"]["passed"] and all_unit_ok and adv_ok and live_ok and all_alarms_ok and all_num_ok and all_as_ok and all_v38_ok and all_v39_ok and all_v40_ok)

    with open(out_report, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "plugin_version": report["plugin_version"],
        "deterministic_170": report["deterministic_replay"]["passed"],
        "unit_tests_passed": all_unit_ok,
        "concurrency_and_adversarial": report["adversarial_and_concurrency"],
        "live_stress_searches": report["live_stress_searches"],
        "live_stress_assertions": report.get("live_stress_assertions"),
        "all_passed": report["all_passed"],
    }, indent=2))

    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
