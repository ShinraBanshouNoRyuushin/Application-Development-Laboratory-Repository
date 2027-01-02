#!/usr/bin/env python3
"""Live Windows VM Audit: 1,000 Real Nyaa.si Pages x Entire AniList Database.

Tests the hardened nyaasi.py matching, surface extraction, season/episode parsing,
and batch detection against:
  1. ENTIRE AniList anime database (manami-project/anime-offline-database + live
     AniList GraphQL 2026-2027 seasonal anime so Winter 2027 is 100% covered).
  2. 1,000 REAL live Nyaa.si HTML pages (auto-detecting direct p=1..1000 support
     or fanning out across categories, release groups, resolutions, years, and
     sort orders if Nyaa.si caps single-query depth at p=14).
"""
import concurrent.futures
import html as html_mod
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP_ROOT = os.path.join(REPO_ROOT, "apps", "qbittorrent-nyaasi-anilist")
sys.path.insert(0, APP_ROOT)
import nyaasi  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
TARGET_PAGES = int(os.environ.get("NYAA_TARGET_PAGES", "1000"))
OUT_PATH = os.environ.get("AUDIT_REPORT_PATH", os.path.join(REPO_ROOT, "live_1000p_anilist_full_audit.json"))

ROW_TITLE_RE = re.compile(
    r'<a\s+href="/view/(\d+)"[^>]*title="([^"]+)"',
    re.IGNORECASE,
)


def http_get(url, timeout=20, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504):
                time.sleep(2.0 * (attempt + 1))
                continue
            return e.code, ""
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return 0, ""


def fetch_entire_anilist_db():
    """Load entire AniList DB from anime-offline-database + live AniList GraphQL 2026-2027."""
    t0 = time.time()
    db_url = "https://github.com/manami-project/anime-offline-database/releases/latest/download/anime-offline-database-minified.json"
    req = urllib.request.Request(db_url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw_db = json.loads(r.read().decode("utf-8"))["data"]

    al_re = re.compile(r"anilist\.co/anime/(\d+)")
    by_id = {}
    for item in raw_db:
        al_id = None
        for src in item.get("sources", []):
            m = al_re.search(src)
            if m:
                al_id = int(m.group(1))
                break
        if al_id is None or al_id in by_id:
            continue
        title = (item.get("title") or "").strip()
        syns = [s.strip() for s in (item.get("synonyms") or []) if s and s.strip()]
        if not title:
            continue
        by_id[al_id] = {
            "id": al_id,
            "status": "CURRENT",
            "progress": 0,
            "episodes": item.get("episodes") or 12,
            "romaji": title,
            "english": syns[0] if syns else "",
            "synonyms": syns[1:],
            "all_titles": [title] + syns,
        }
    offline_count = len(by_id)

    # Supplement with live AniList GraphQL for 2026-2027 seasonal anime (full romaji/english/native/synonyms)
    gql_added = 0
    gql_updated = 0
    gql_query = """
    query ($page: Int) {
      Page(page: $page, perPage: 50) {
        pageInfo { hasNextPage }
        media(type: ANIME, startDate_greater: 20251201, sort: ID) {
          id
          episodes
          title { romaji english native userPreferred }
          synonyms
          relations {
            edges {
              relationType
              node { id type title { romaji english } }
            }
          }
        }
      }
    }
    """
    for page in range(1, 85):
        try:
            req = urllib.request.Request(
                "https://graphql.anilist.co",
                data=json.dumps({"query": gql_query, "variables": {"page": page}}).encode("utf-8"),
                headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": UA},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as r:
                payload = json.loads(r.read().decode("utf-8"))
            pg = (payload.get("data") or {}).get("Page") or {}
            media = pg.get("media") or []
            for m in media:
                mid = m.get("id")
                if not mid:
                    continue
                t = m.get("title") or {}
                romaji = (t.get("romaji") or "").strip()
                english = (t.get("english") or "").strip()
                native = (t.get("native") or "").strip()
                upref = (t.get("userPreferred") or "").strip()
                syns = [s.strip() for s in (m.get("synonyms") or []) if s and s.strip()]
                all_t = list(dict.fromkeys([x for x in [romaji, english, native, upref] + syns if x]))
                if not all_t:
                    continue
                prev = by_id.get(mid)
                if prev is not None:
                    gql_updated += 1
                    merged_syns = list(dict.fromkeys(syns + list(prev.get("synonyms") or ())))
                    merged_all = list(dict.fromkeys(all_t + list(prev.get("all_titles") or ())))
                else:
                    gql_added += 1
                    merged_syns = syns
                    merged_all = all_t
                rels = []
                for edge in ((m.get("relations") or {}).get("edges") or []):
                    rtype = edge.get("relationType")
                    node = edge.get("node") or {}
                    if rtype in ("PREQUEL", "SEQUEL") and node.get("type") == "ANIME" and node.get("id"):
                        nt = node.get("title") or {}
                        rels.append({"type": rtype, "id": int(node["id"]), "romaji": nt.get("romaji") or "", "english": nt.get("english") or ""})
                by_id[mid] = {
                    "id": mid,
                    "status": "CURRENT",
                    "progress": 0,
                    "episodes": m.get("episodes") or (prev.get("episodes") if prev else 12) or 12,
                    "romaji": romaji or upref,
                    "english": english,
                    "native": native,
                    "userPreferred": upref,
                    "synonyms": merged_syns,
                    "all_titles": merged_all,
                    "relations": rels,
                }
            if not (pg.get("pageInfo") or {}).get("hasNextPage"):
                break
            time.sleep(0.75)
        except Exception as exc:
            print(f"[AniList GQL] Stopped at page {page}: {exc}", flush=True)
            break

    entries = list(by_id.values())
    all_titles = [t for e in entries for t in e.get("all_titles", [])]
    print(
        f"[AniList DB] Loaded {len(entries)} total AniList anime ({len(all_titles)} titles) "
        f"[offline={offline_count}, gql_added={gql_added}, gql_updated={gql_updated}] in {time.time()-t0:.1f}s",
        flush=True,
    )
    return {"anime": entries, "all_titles": all_titles}, {
        "total_anime": len(entries),
        "total_titles": len(all_titles),
        "offline_count": offline_count,
        "gql_added": gql_added,
        "gql_updated": gql_updated,
    }


def fetch_1000_real_nyaa_pages(target_pages=1000):
    """Fetch up to 1,000 real Nyaa.si HTML pages using direct depth or smart query fan-out."""
    t0 = time.time()
    # Probe if Nyaa.si allows deep direct pagination (p=100) on c=1_2
    st100, html100 = http_get("https://nyaa.si/?f=0&c=1_2&p=100")
    rows100 = ROW_TITLE_RE.findall(html100)
    print(f"[Nyaa Probe] p=100 HTTP={st100}, rows={len(rows100)}", flush=True)

    urls = []
    strategy = "hybrid_c1_2_100p_plus_multi_query_fanout"
    query_streams = [
        ("c=1_2", 100),
        ("c=1_2&s=seeders&o=desc", 40),
        ("c=1_2&s=downloads&o=desc", 40),
        ("c=1_2&f=2", 40),
        ("c=1_3", 30),
    ]
    terms = [
        "SubsPlease", "Erai-raws", "ToonsHub", "VARYG", "Judas", "EMBER", "ASW",
        "Tsundere-Raws", "DKB", "Yameii", "Bilibili", "Moozzi2", "Beatrice-Raws",
        "HorribleSubs", "GJM", "MTBB", "Kaleido-subs", "SSA", "Vodes",
        "1080p", "2160p", "HEVC", "AV1", "Batch", "Dual Audio", "Multi-Subs",
        "2027", "2026", "2025", "2024", "2023", "2022", "2021", "2020",
        "Season 2", "Season 3", "2nd Season", "3rd Season", "Part 2", "Movie", "OVA",
        "S01E01", "S02E01", "S03E01", "Complete", "Special",
    ]
    for term in terms:
        q_enc = urllib.parse.quote_plus(term)
        query_streams.append((f"f=0&c=1_2&q={q_enc}", 14))

    pages_fetched = 0
    pages_nonempty = 0
    http_errors = Counter()
    torrents_by_id = {}

    def _fetch_one(u):
        st, body = http_get(u, timeout=18, retries=2)
        if st != 200 or not body:
            return st, []
        found = [(tid, html_mod.unescape(ttl).strip()) for tid, ttl in ROW_TITLE_RE.findall(body)]
        return st, found

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for q_params, max_p in query_streams:
            if pages_fetched >= target_pages:
                break
            stream_urls = [f"https://nyaa.si/?{q_params}&p={p}" for p in range(1, max_p + 1)]
            stopped_stream = False
            for i in range(0, len(stream_urls), 8):
                if pages_fetched >= target_pages or stopped_stream:
                    break
                chunk = stream_urls[i:i + 8]
                futs = [ex.submit(_fetch_one, u) for u in chunk]
                for fut in futs:
                    st, items = fut.result()
                    pages_fetched += 1
                    if st != 200:
                        http_errors[str(st)] += 1
                        if st in (403, 404):
                            stopped_stream = True
                    elif not items:
                        stopped_stream = True
                    else:
                        pages_nonempty += 1
                        for tid, ttl in items:
                            if tid not in torrents_by_id:
                                torrents_by_id[tid] = ttl
                if pages_fetched % 100 < 8 or pages_fetched >= target_pages:
                    print(
                        f"[Nyaa Crawl] {pages_fetched}/{target_pages} pages | "
                        f"nonempty={pages_nonempty} | unique_torrents={len(torrents_by_id)} | "
                        f"errors={dict(http_errors)} | elapsed={time.time()-t0:.1f}s",
                        flush=True,
                    )
                time.sleep(0.12)

    return list(torrents_by_id.items()), {
        "strategy": strategy,
        "pages_fetched": pages_fetched,
        "pages_nonempty": pages_nonempty,
        "unique_torrents": len(torrents_by_id),
        "http_errors": dict(http_errors),
        "crawl_sec": round(time.time() - t0, 2),
    }

    if False:
        # Nyaa.si caps single-query pagination at ~14 pages (1,000 results); fan out across real queries
        strategy = "multi_query_fanout_1000_pages"
        base_queries = [
            ("c=1_2", ""),
            ("c=1_2&s=seeders&o=desc", ""),
            ("c=1_2&s=downloads&o=desc", ""),
            ("c=1_2&s=size&o=desc", ""),
            ("c=1_2&s=id&o=asc", ""),
            ("c=1_2&f=2", ""),
            ("c=1_3", ""),
            ("c=1_4", ""),
        ]
        terms = [
            "SubsPlease", "Erai-raws", "ToonsHub", "VARYG", "Judas", "EMBER", "ASW",
            "Tsundere-Raws", "DKB", "Yameii", "Bilibili", "Moozzi2", "Beatrice-Raws",
            "HorribleSubs", "GJM", "MTBB", "Kaleido-subs", "SSA", "New-raws", "Vodes",
            "1080p", "720p", "2160p", "HEVC", "x265", "AV1", "Batch", "Dual Audio",
            "Multi-Subs", "WEB-DL", "WEBRip", "BluRay", "BD", "FLAC", "UNCENSORED",
            "2027", "2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018",
            "Season 2", "Season 3", "2nd Season", "3rd Season", "Part 2", "Movie", "OVA",
            "S01E01", "S01E02", "S01E12", "S02E01", "S03E01", "Complete", "Special",
            "Isekai", "Tensei", "Maou", "Yuusha", "Mahou", "Kishi", "Gakuen", "Akujo",
            "Senki", "Monogatari", "Shoujo", "Shounen", "Koi", "Sora", "Yume", "Hoshi",
            "Kaze", "Mori", "Kimi", "Boku", "Ore", "Watashi", "Sekai", "Kami", "Oni",
            "Tantei", "Neko", "Inu", "Ryu", "Ken", "Ai", "Kuro", "Shiro", "Aka", "Ao",
        ]
        for params, q in base_queries:
            for p in range(1, 15):
                urls.append(f"https://nyaa.si/?{params}&p={p}")
        for term in terms:
            q_enc = urllib.parse.quote_plus(term)
            for p in range(1, 15):
                urls.append(f"https://nyaa.si/?f=0&c=1_2&q={q_enc}&p={p}")
                if len(urls) >= target_pages + 150:
                    break
            if len(urls) >= target_pages + 150:
                break

    pages_fetched = 0
    pages_nonempty = 0
    http_errors = Counter()
    torrents_by_id = {}

    def _fetch_one(u):
        st, body = http_get(u, timeout=18, retries=3)
        if st != 200 or not body:
            return st, []
        found = [(tid, html_mod.unescape(ttl).strip()) for tid, ttl in ROW_TITLE_RE.findall(body)]
        return st, found

    # Use 4 polite concurrent workers (fast enough for 1,000 pages in ~2-4 min without tripping Nyaa 429)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        batch_size = 40
        for i in range(0, len(urls), batch_size):
            if pages_fetched >= target_pages:
                break
            chunk = urls[i:i + batch_size]
            futs = [ex.submit(_fetch_one, u) for u in chunk]
            for fut in futs:
                st, items = fut.result()
                pages_fetched += 1
                if st != 200:
                    http_errors[str(st)] += 1
                if items:
                    pages_nonempty += 1
                    for tid, ttl in items:
                        if tid not in torrents_by_id:
                            torrents_by_id[tid] = ttl
            if pages_fetched % 100 == 0 or pages_fetched >= target_pages:
                print(
                    f"[Nyaa Crawl] {pages_fetched}/{target_pages} pages fetched | "
                    f"nonempty={pages_nonempty} | unique_torrents={len(torrents_by_id)} | "
                    f"errors={dict(http_errors)} | elapsed={time.time()-t0:.1f}s",
                    flush=True,
                )
            time.sleep(0.15)

    return list(torrents_by_id.items()), {
        "strategy": strategy,
        "pages_fetched": pages_fetched,
        "pages_nonempty": pages_nonempty,
        "unique_torrents": len(torrents_by_id),
        "http_errors": dict(http_errors),
        "crawl_sec": round(time.time() - t0, 2),
    }


def main():
    t_all = time.time()
    print(f"=== LIVE WINDOWS VM AUDIT: {getattr(nyaasi, 'USER_AGENT', 'nyaasi-qbt-plugin/4.8.0')} ===", flush=True)

    # 1. Fetch Entire AniList DB + 1,000 Real Nyaa.si Pages
    full_al_cache, al_stats = fetch_entire_anilist_db()
    real_torrents, nyaa_stats = fetch_1000_real_nyaa_pages(TARGET_PAGES)

    # 2. Build Full-AniList Matcher (ALL ~21,000+ anime)
    t_idx = time.time()
    full_matcher = nyaasi.AniListTitleMatcher(full_al_cache)
    full_idx_sec = round(time.time() - t_idx, 2)
    print(f"[Full Matcher] Built over {al_stats['total_anime']} anime in {full_idx_sec}s", flush=True)

    # 3. Run ALL real Nyaa.si torrents against the ENTIRE AniList DB
    t_m1 = time.time()
    major_groups = ("subsplease", "erai-raws", "toonshub", "varyg", "judas", "ember", "asw", "dkb", "yameii")
    full_matched = 0
    full_unmatched = 0
    major_total = 0
    major_matched = 0
    major_unmatched_samples = []
    parse_exceptions = 0
    batch_count = 0
    season_extracted = 0
    ep_extracted = 0

    for tid, tname in real_torrents:
        try:
            _ = nyaasi._extract_torrent_surfaces(tname)
            if nyaasi._extract_season_number_from_torrent(tname) is not None:
                season_extracted += 1
            if nyaasi._extract_episode_number_from_torrent(tname) is not None:
                ep_extracted += 1
            if nyaasi._BATCH_RANGE_RE.search(nyaasi._SEASON_PART_NUM_STRIP_RE.sub(" ", tname)):
                batch_count += 1
            sc, lbl = full_matcher.match_details(tname)
        except Exception as exc:
            parse_exceptions += 1
            if parse_exceptions <= 10:
                print(f"[EXCEPTION] tid={tid} name={tname!r}: {exc}", flush=True)
            continue

        tl = tname.lower()
        is_major = any(f"[{g}]" in tl or f"-{g}" in tl for g in major_groups)
        if is_major:
            major_total += 1
        if sc >= 90.0:
            full_matched += 1
            if is_major:
                major_matched += 1
        else:
            full_unmatched += 1
            if is_major and len(major_unmatched_samples) < 80:
                major_unmatched_samples.append({"tid": tid, "name": tname, "score": round(sc, 1), "closest": lbl})

    full_match_sec = round(time.time() - t_m1, 2)
    print(
        f"[Full-DB x Real-Nyaa] {full_matched}/{len(real_torrents)} ({100*full_matched/max(1,len(real_torrents)):.2f}%) matched | "
        f"Major Groups: {major_matched}/{major_total} ({100*major_matched/max(1,major_total):.2f}%) | "
        f"Exceptions: {parse_exceptions} | Time: {full_match_sec}s",
        flush=True,
    )

    # 4. Run ALL real Nyaa.si torrents against real user AniList cache (test_data/nyaasi_anilist_cache.json)
    with open(os.path.join(APP_ROOT, "test_data", "nyaasi_anilist_cache.json"), encoding="utf-8") as f:
        user_cache = json.load(f)
    user_matcher = nyaasi.AniListTitleMatcher(user_cache)

    t_m2 = time.time()
    user_matched = []
    user_near_misses = []
    user_exceptions = 0
    for tid, tname in real_torrents:
        try:
            sc, lbl = user_matcher.match_details(tname)
        except Exception:
            user_exceptions += 1
            continue
        if sc >= 90.0:
            if len(user_matched) < 120:
                user_matched.append({"tid": tid, "name": tname, "score": round(sc, 1), "via": lbl})
        elif sc >= 70.0:
            if len(user_near_misses) < 80:
                user_near_misses.append({"tid": tid, "name": tname, "score": round(sc, 1), "closest": lbl})
    user_match_sec = round(time.time() - t_m2, 2)

    report = {
        "plugin_version": getattr(nyaasi, 'USER_AGENT', 'nyaasi-qbt-plugin/4.8.0'),
        "anilist_db": al_stats,
        "nyaa_crawl": nyaa_stats,
        "full_db_audit": {
            "index_sec": full_idx_sec,
            "match_sec": full_match_sec,
            "torrents_per_sec": round(len(real_torrents) / max(0.01, full_match_sec), 1),
            "total_torrents": len(real_torrents),
            "matched": full_matched,
            "unmatched": full_unmatched,
            "match_pct": round(100.0 * full_matched / max(1, len(real_torrents)), 2),
            "major_groups_total": major_total,
            "major_groups_matched": major_matched,
            "major_groups_match_pct": round(100.0 * major_matched / max(1, major_total), 2),
            "parse_exceptions": parse_exceptions,
            "season_extracted_count": season_extracted,
            "episode_extracted_count": ep_extracted,
            "batch_detected_count": batch_count,
            "major_unmatched_samples": major_unmatched_samples,
        },
        "user_cache_audit": {
            "user_anime_count": len(user_cache.get("anime", [])),
            "match_sec": user_match_sec,
            "user_exceptions": user_exceptions,
            "matched_samples_count": len(user_matched),
            "near_misses_70_to_89_count": len(user_near_misses),
            "matched_samples": user_matched[:60],
            "near_misses_70_to_89": user_near_misses[:60],
        },
        "total_elapsed_sec": round(time.time() - t_all, 2),
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"=== AUDIT REPORT SAVED TO {OUT_PATH} (total {report['total_elapsed_sec']}s) ===", flush=True)
    return 0 if (parse_exceptions == 0 and user_exceptions == 0 and nyaa_stats["unique_torrents"] >= 5000) else 1


if __name__ == "__main__":
    sys.exit(main())
