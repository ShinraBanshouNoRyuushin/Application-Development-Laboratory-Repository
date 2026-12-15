# -*- coding: utf-8 -*-
#VERSION: 4.5.0
#AUTHORS: Joost Bremmer (toost.b@gmail.com)
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program.  If not, see <https://www.gnu.org/licenses/>.

# USAGE (date filtering, all times are UTC, exactly as shown on nyaa.si):
#   <query> -f 29-09-2026 -t 30-09-2026          range, whole days
#   <query> -f 29-09-2026 14:30 -t 30-09-2026 09:00   range with time of day
#   <query> -f 29-09-2026                         a single day only
#   ISO dates (2026-09-29) work too, and -f / -t may be given in either order.
#
# USAGE (AniList "Currently Watching", "Completed" & "Plan to Watch" filter):
#   1. Run `python nyaasi.py` once to authorize your AniList account automatically
#      and sync all titles of your configured AniList categories (default:
#      "Currently Watching" + "Completed Watching" + "Plan to Watch").
#   2. Pass `-al` anywhere in the qBittorrent search box to show ONLY torrents
#      matching your AniList anime titles:
#        -al
#        -al -f 29-09-2026 -t 30-09-2026
#        subsplease 1080p -al

# ============================================================================
#  USER SETTINGS  -  ALL modifiable parameters are gathered in this single block
# ============================================================================

# --- Nyaa.si Search & Display Settings ---

# Use magnet links (True) or .torrent file links (False)
USE_MAGNET_LINKS = True

# Show Nyaa.si's own UTC date/time in the "Published On" column (True), or
# qBittorrent's local-time conversion (False). Date filtering is always UTC.
SHOW_NYAA_UTC_TIME = True

# Prefix each selected/emitted torrent name with its 1-based sequential order
# in square brackets: [1] ..., [2] ..., [3] ..., ..., [N] ...
# This shows selection order and total selected count ([N]) directly inside
# qBittorrent's torrent list. Set False to disable numbering.
SHOW_RESULT_INDEX = True

# Automatically select/mark torrents matching your AniList titles POST-search
# and retrieval even when `-al` is NOT passed in the search box.
#   True  = Unfiltered searches still display every retrieved torrent, while
#           auto-selecting every AniList-matched torrent with AUTO_SELECT_BADGE
#           (and [1]..[N] when SHOW_RESULT_INDEX is True) so you can sort by Name
#           or type `[★]` in "Filter search results..." + Ctrl+A to grab them all.
#   False = Only run AniList matching when `-al` is explicitly in the query.
AUTO_SELECT_MATCHED = True

# Badge prepended to auto-selected AniList matches when AUTO_SELECT_MATCHED is True
# on unfiltered searches (without `-al`). No brackets — uses vivid full-color glowing star
# emoji (🌟) so it stands out immediately in qBittorrent's Search table.
AUTO_SELECT_BADGE = "🌟"

# Render sequential numbers in bold Unicode digits (e.g. [𝟎𝟏], [𝟎𝟐], ..., [𝟑𝟕],
# zero-padded so qBittorrent's Name sort keeps exact numeric order) for maximum visibility.
# Set False for plain ASCII digits ([1], [2], ...).
BOLD_RESULT_INDEX = True

# Sort retrieved/auto-selected torrents using Windows Explorer Natural Naming Sort Order
# (native shlwapi.dll StrCmpLogicalW on Windows; zero-padded natural sort fallback on
# Linux/macOS) before assigning sequential numbers [𝟎𝟏]..[𝐍].
NATURAL_SORT_ORDER = True

# Explicitly pin auto-selected AniList matches to the VERY TOP of qBittorrent's
# Name-sorted torrent list (ascending A -> Z) by leading with '#' (U+0023):
#   True  = "# [𝟎𝟏] 🌟 <torrent>" -> sorts strictly BEFORE '[', '0-9', and 'A-Z'
#           under Windows CompareStringEx / Qt QCollator (while staying below '!' alarms).
#   False = "🌟 [𝟎𝟏] <torrent>"   -> emoji collation sorts after 'Z' on Windows.
PIN_SELECTED_TO_TOP = True

# Number of result pages downloaded at the same time.
# The first round downloads this many pages at once, so a date range that lives in
# the first N pages needs only ONE network round trip. Lower it if nyaa.si rate-limits you.
PARALLEL_FETCHES = 6

# Retries for a page that fails to download, and a hard cap on pages per search
FETCH_RETRIES = 3
MAX_PAGES = 300

# Nyaa category used for every search (1_2 = Anime - English-translated)
NYAA_CATEGORY = "1_2"

# Query used when the search box contains only -f / -t date tokens (or only -al)
DEFAULT_QUERY = "erai-raws | subsplease | toonshub | varyg 1080p"

# --- Logging & Diagnostics Settings ---

# Logging verbosity written to nyaasi_plugin.log (default: "TRACE").
# Available levels (from most verbose to silent):
#   "TRACE"    (5)  = Everything: per-HTML-tag/cell parser trace + DEBUG + INFO + WARNING + ERROR + CRITICAL
#   "DEBUG"    (10) = Detailed diagnostics WITHOUT raw HTML parser noise: query/date parsing, AniList cache
#                     hit/miss & per-chunk GraphQL latency, matcher build time, per-page Nyaa.si HTTP latency,
#                     seek/bisect steps, and per-torrent AniList match/skip scores
#   "INFO"     (20) = Concise lifecycle summaries only (AniList refresh summary + 1-line search timing summary)
#   "WARNING"  (30) = Recoverable issues only (HTTP 429 rate-limits, retries, cache fallback, invalid date tokens)
#   "ERROR"    (40) = Non-fatal errors (failed API calls, parser/emission failures)
#   "CRITICAL" (50) = Fatal errors only
#   "OFF"           = Disable file logging completely
LOG_LEVEL = "DEBUG"

# Rotating log file size limit (bytes) and backup file count for nyaasi_plugin.log
LOG_MAX_BYTES = 10 * 1024 * 1024
LOG_BACKUP_COUNT = 3

# --- AniList Categories & Title Matching Settings ---

# AniList anime list categories to extract and match when `-al` is passed.
# Default includes "Currently Watching" (CURRENT), "Completed Watching" (COMPLETED),
# and "Plan to Watch" (PLANNING).
# Valid AniList MediaListStatus values:
#   "CURRENT"   = Currently Watching
#   "COMPLETED" = Completed Watching
#   "REPEATING" = Rewatching
#   "PAUSED"    = Paused
#   "PLANNING"  = Plan to Watch
#   "DROPPED"   = Dropped
ANILIST_STATUSES = ("CURRENT", "COMPLETED")

# Minimum title similarity percentage (0 to 100) required for a Nyaa.si torrent
# to match an AniList title when `-al` is passed.
#   90  = show 100% exact matches AND >= 90% fuzzy matches (default; handles
#         minor differences like "wo" vs "o", spelling/punctuation variations)
#   100 = require 100% exact normalized title match only
ANILIST_MATCH_THRESHOLD = 90

# Normalize Japanese romaji spelling variants (e.g. "wo"/"o", "ou"/"oo"/"o",
# "uu"/"u", "shi"/"si", "chi"/"ti", "tsu"/"tu", "fu"/"hu", "ji"/"zi") when
# ANILIST_MATCH_THRESHOLD < 100. Set False to rely purely on raw similarity %.
ANILIST_ROMAJI_EQUIVALENCE = True

# Prevent cross-season franchise bleed (e.g. a COMPLETED Season 1 entry matching
# an un-added Season 6 / new arc release like JoJo Steel Ball Run). When True,
# explicit Season N (N >= 2) torrents only match entries that cover Season N.
ANILIST_STRICT_SEASON_MATCH = True

# Optional custom aliases / shorthand titles (case-insensitive) to ALWAYS allow
# when `-al` is passed — useful if a release group invents a shorthand before
# AniList adds it as a synonym. Example: ("My Custom Alias", "Short Name")
ANILIST_CUSTOM_ALIASES = ()

# Optional blocklist of titles or noisy AniList synonyms to NEVER match when `-al`
# is passed. Example: ("Some Noisy Synonym", "Unwanted Show")
ANILIST_BLOCKLIST = ()

# --- Fail-Fast qBittorrent UI Alarm System Settings ---

# When True, any critical problem (Nyaa.si outage/rate-limit, HTML schema change or
# Cloudflare block, missing AniList auth/cache, AniList API outage with no cache,
# malformed -f/-t date filter, or unexpected runtime exception) IMMEDIATELY stops
# fetching and displays a big alarm banner right inside the qBittorrent Search UI.
ENABLE_UI_ALARM_SYSTEM = True

# When True, also display a prominent advisory banner inside qBittorrent UI during
# `-al` searches when skipped torrents look like close near-misses (80%..89.9%) or
# un-added newer seasons of a franchise already in your AniList.
ENABLE_UNMATCHED_ADVISORY_ALARM = True

# When True, halt all further page fetching immediately upon any critical alarm.
ALARM_ABORT_ON_CRITICAL = True

# --- AniList OAuth2 & Sync Settings ---

# Your AniList OAuth2 Client ID from https://anilist.co/settings/developer
# Redirect URI in AniList Developer Settings: http://127.0.0.1:8765/callback
# Leave empty ("") on first run: launching `python nyaasi.py` will automatically
# open AniList Developer Settings, save your Client ID, and complete OAuth2 login.
ANILIST_CLIENT_ID = ""

# Optional: only needed if you prefer Authorization Code Grant instead of Implicit Grant.
ANILIST_CLIENT_SECRET = ""

# Local loopback port used during automatic browser OAuth2 authorization.
ANILIST_REDIRECT_PORT = 8765

# Seconds to wait for browser OAuth2 approval when running `python nyaasi.py`.
ANILIST_OAUTH_TIMEOUT = 300

# Seconds to reuse cached AniList titles during -al searches before
# refreshing from the AniList GraphQL API (0 = refresh on every -al search).
ANILIST_CACHE_TTL = 300

# HTTP timeout (seconds) for AniList GraphQL API requests.
ANILIST_API_TIMEOUT = 15

# Filenames (stored beside nyaasi.py, or in user home if plugin dir is read-only).
ANILIST_AUTH_FILENAME = "nyaasi_anilist_auth.json"
ANILIST_CACHE_FILENAME = "nyaasi_anilist_cache.json"
ANILIST_CONFIG_FILENAME = "nyaasi_config.json"

# --- Domain 1: AniList Relations, Progress & Fast N-Gram Matching ---

# Fetch AniList media relations (PREQUEL/SEQUEL/SIDE_STORY), progress, and episode count.
ANILIST_FETCH_RELATIONS = True

# When True, only match/highlight episodes strictly greater than your AniList watched progress.
ANILIST_UNWATCHED_ONLY = False

# When True, append a compact watched-progress cue (e.g. [Ep 9/12]) to matched torrents.
ANILIST_SHOW_PROGRESS_BADGE = False

# Use length-bucketed 3-gram inverted index pre-filtering before fuzzy matching (10x+ faster).
ANILIST_NGRAM_PREFILTER = True

# Enable two-pass Anitomy-style release tokenizer (cleans v2/v3, OVA/SP, batch ranges, Dual-Audio).
ANILIST_ENHANCED_TOKENIZER = True

# --- Domain 2: Adaptive Networking, Backoff & Mirror Failover ---

# Ordered list of Nyaa.si mirror base URLs for automatic failover on connection/DNS error.
NYAA_MIRRORS = ("https://nyaa.si",)

# Per-request socket timeout (seconds) for direct mirror fallback fetches.
NYAA_REQUEST_TIMEOUT = 15

# Automatically downshift concurrent fetches (6 -> 3 -> 1) on HTTP 429 rate-limits.
NYAA_ADAPTIVE_RATE_LIMIT = True

# Base delay (seconds) for jittered exponential retry backoff.
NYAA_BACKOFF_BASE_SEC = 0.5

# Immediately cancel speculative look-ahead page fetches once min_ts date bound is reached.
NYAA_CANCEL_LOOKAHEAD = True

# --- Domain 3: Inline Query Operators, Group Deduplication & Status-Tier Badges ---

# Parse inline operators from qBittorrent search box (-al:current, -min, -size, -dedup, -unwatched, -pin:off).
ENABLE_INLINE_OPERATORS = True

# Collapse duplicate releases of the same show+episode using GROUP_PRIORITY (or pass -dedup).
ENABLE_GROUP_DEDUP = False

# Preferred release group priority order for deduplication (highest priority first).
GROUP_PRIORITY = ("SubsPlease", "Erai-raws", "ToonsHub", "VARYG", "Judas", "EMBER")

# Use distinct visual badges per AniList list status (CURRENT/PLANNING/COMPLETED/REPEATING/PAUSED).
ENABLE_STATUS_TIER_BADGES = False
STATUS_BADGE_CURRENT = "🌟"
STATUS_BADGE_PLANNING = "📌"
STATUS_BADGE_COMPLETED = "✅"
STATUS_BADGE_REPEATING = "🔁"
STATUS_BADGE_PAUSED = "⏸️"

# --- Domain 4: Security (Windows DPAPI), SWR Parallel Cache & Log Redaction ---

# Encrypt saved AniList OAuth2 token with native Windows DPAPI (crypt32.dll) when on Windows.
ANILIST_ENCRYPT_TOKEN_DPAPI = True

# Stale-While-Revalidate: return cached AniList titles immediately while refreshing in background.
ANILIST_SWR_CACHE = True

# Kick off AniList refresh asynchronously so expired caches do not stall Nyaa Page 1.
ANILIST_PARALLEL_REFRESH = True

# Use cross-process file locking around AniList cache writes to prevent concurrent tab races.
ANILIST_CACHE_LOCK = True

# Automatically redact Bearer tokens and OAuth secrets from nyaasi_plugin.log at all log levels.
LOG_REDACT_SECRETS = True

# --- Domain 5: Zero-Future-Error Auto-Downloader, Optional Supersede Cleanup, Auto-Stop Seeding & WinSW Service ---

# Enable background AniList Auto-Downloader polling loop when running in --daemon / WinSW service mode.
AUTODL_ENABLED = False

# Nyaa.si search query scanned by the background Auto-Downloader.
AUTODL_QUERY = "erai-raws | subsplease | toonshub | varyg 1080p -batch"

# Seconds between background Auto-Downloader Nyaa.si poll cycles.
AUTODL_POLL_INTERVAL_SEC = 600

# Optional holdback delay (seconds) after upload before grabbing (e.g. 900 = 15 min skips rapid re-uploads).
AUTODL_GRAB_DELAY_SEC = 0

# Rolling Nyaa.si UTC lookback window (hours) scanned per poll cycle.
AUTODL_LOOKBACK_HOURS = 48

# qBittorrent WebUI API base URL.
AUTODL_QBT_URL = "http://127.0.0.1:8080"

# qBittorrent WebUI username (leave empty if localhost authentication bypass is enabled in qBittorrent).
AUTODL_QBT_USERNAME = "admin"

# qBittorrent WebUI password (stored DPAPI-encrypted on Windows; never written to logs).
AUTODL_QBT_PASSWORD = ""

# Target qBittorrent category assigned to auto-downloaded torrents.
AUTODL_QBT_CATEGORY = "Anime"

# Optional custom save path passed to qBittorrent WebUI (blank uses qBittorrent default/category path).
AUTODL_QBT_SAVE_PATH = ""

# OPTIONAL: Enable Automatic Supersede & Cleanup Policy when a REPACK/REPACK2/v2 or replacement CRC32
# collides on an already-grabbed canonical release slot (default False = keep prior torrents untouched).
AUTODL_SUPERSEDE_ENABLED = False

# Action applied to superseded torrents when AUTODL_SUPERSEDE_ENABLED is True:
#   "quarantine" = tag 'superseded', stop, and move to AUTODL_QUARANTINE_SUBDIR
#   "tag_only"   = tag 'superseded' in qBittorrent without moving or deleting
#   "delete"     = permanently delete the superseded torrent + files via WebUI API
AUTODL_SUPERSEDE_POLICY = "quarantine"

# Subfolder name used when AUTODL_SUPERSEDE_POLICY is "quarantine".
AUTODL_QUARANTINE_SUBDIR = "_Superseded"

# Check qBittorrent WebUI seeding status and stop all seeding torrents immediately.
AUTODL_STOP_SEEDING_ENABLED = True

# Seconds between qBittorrent WebUI seeding-status sweeps in daemon/service mode.
AUTODL_STOP_SEEDING_INTERVAL_SEC = 60

# Windows Service ID registered via WinSW (NyaasiAutoDownloaderService.exe / .xml).
AUTODL_SERVICE_NAME = "NyaasiAutoDownloader"

# --- Function-Based Service Manager & Per-Action Time Triggers (v4.5.0) ---
SERVICE_FUNC_STOP_SEEDING = True
SERVICE_FUNC_AUTO_DOWNLOAD = True
SERVICE_STOP_SEEDING_VALUE = 60
SERVICE_STOP_SEEDING_UNIT = "seconds"      # "seconds", "minutes", "hours"
SERVICE_AUTODL_VALUE = 15
SERVICE_AUTODL_UNIT = "minutes"            # "seconds", "minutes", "hours"

# --- 100% Complete WinSW v2/v3 XML Configuration Options (v4.5.0) ---
WINSW_ID = "NyaasiAutoDownloader"
WINSW_NAME = "Nyaa.si AniList Service Manager (v4.5.0)"
WINSW_DESCRIPTION = "Function-based background Service Manager (Stop Seeding, Auto-Download, Supersede Cleanup) for qBittorrent."
WINSW_EXECUTABLE = ""                      # Blank = auto-resolve current Python executable
WINSW_ARGUMENTS = ""                       # Blank = auto-resolve '-u "<nyaasi.py>" --daemon'
WINSW_STARTARGUMENTS = ""
WINSW_STOPEXECUTABLE = ""
WINSW_STOPARGUMENTS = ""
WINSW_WORKINGDIRECTORY = ""                # Blank = auto-resolve script directory
WINSW_STARTMODE = "Automatic"              # Automatic | Manual | Boot | System
WINSW_DELAYED_AUTO_START = False
WINSW_DEPEND = ""                          # Comma or newline-separated Windows service names
WINSW_PRIORITY = "Normal"                  # Normal | Idle | High | RealTime | BelowNormal | AboveNormal
WINSW_STOPTIMEOUT = "15 sec"
WINSW_STOP_PARENT_PROCESS_FIRST = False
WINSW_WAITHINT = "15 sec"
WINSW_SLEEPTIME = "1 sec"
WINSW_HIDEWINDOW = True
WINSW_INTERACTIVE = False
WINSW_BEEP_ON_SHUTDOWN = False
WINSW_ONFAILURE_1_ACTION = "restart"       # restart | reboot | none
WINSW_ONFAILURE_1_DELAY = "10 sec"
WINSW_ONFAILURE_2_ACTION = "restart"       # restart | reboot | none
WINSW_ONFAILURE_2_DELAY = "30 sec"
WINSW_ONFAILURE_3_ACTION = "none"          # none | restart | reboot
WINSW_ONFAILURE_3_DELAY = "60 sec"
WINSW_RESETFAILURE = "1 hour"
WINSW_LOGPATH = ""                         # Blank = <base_dir>/service_logs
WINSW_LOG_MODE = "roll-by-size"            # append | reset | none | rotate | roll-by-size | roll-by-time | roll-by-size-time
WINSW_LOG_SIZE_THRESHOLD = 10240
WINSW_LOG_KEEP_FILES = 8
WINSW_LOG_PATTERN = "yyyyMMdd"
WINSW_LOG_AUTO_ROLL_AT_TIME = ""
WINSW_LOG_ZIP_OLDER_THAN_DAYS = 0
WINSW_LOG_ZIP_DATE_FORMAT = "yyyyMMdd"
WINSW_LOG_OUT_DISABLED = False
WINSW_LOG_ERR_DISABLED = False
WINSW_SERVICEACCOUNT_DOMAIN = ""
WINSW_SERVICEACCOUNT_USERNAME = ""
WINSW_SERVICEACCOUNT_PASSWORD = ""
WINSW_SERVICEACCOUNT_ALLOW_LOGON = True
WINSW_SERVICEACCOUNT_PROMPT = ""           # "" | dialog | console
WINSW_SECURITY_DESCRIPTOR = ""
WINSW_ENV_VARS = ""                        # Newline-separated KEY=VALUE entries
WINSW_DOWNLOADS_JSON = ""                  # Optional JSON array of {from, to, failOnError, auth, username, password}
WINSW_SHARED_DIRS_JSON = ""                # Optional JSON array of {label, uncpath}
WINSW_EXTENSIONS_XML = ""                  # Optional raw <extension ...> XML block

# Persistent canonical release-slot ledger filename (stored beside nyaasi.py).
AUTODL_STATE_FILENAME = "nyaasi_autodl_state.json"

# ============================================================================

import argparse
import base64
import calendar
import contextlib
import gzip
import random
import secrets
import subprocess
import datetime
import difflib
import errno
import http.cookiejar
import http.server
import signal
from xml.sax.saxutils import escape as _xml_escape
import json
import logging
import logging.handlers
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import atexit
import collections
import io
import zipfile
import zlib
import webbrowser

# Initialize Centralized Multi-Level Logging Engine (TRACE, DEBUG, INFO, WARNING, ERROR, CRITICAL, OFF)
TRACE_LEVEL_NUM = 5
OFF_LEVEL_NUM = logging.CRITICAL + 10
logging.addLevelName(TRACE_LEVEL_NUM, "TRACE")
logging.addLevelName(OFF_LEVEL_NUM, "OFF")

_LOG_LEVEL_MAP = {
    "TRACE": TRACE_LEVEL_NUM,
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARN": logging.WARNING,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
    "FATAL": logging.CRITICAL,
    "OFF": OFF_LEVEL_NUM,
    "NONE": OFF_LEVEL_NUM,
}


def resolve_log_level(level_spec):
    """Resolve a level name ('TRACE', 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL', 'OFF') or int."""
    if isinstance(level_spec, bool):
        return TRACE_LEVEL_NUM if level_spec else logging.INFO
    if isinstance(level_spec, int):
        return level_spec
    key = str(level_spec or "TRACE").strip().upper()
    return _LOG_LEVEL_MAP.get(key, TRACE_LEVEL_NUM)


def logger_trace(self, message, *args, **kws):
    if self.isEnabledFor(TRACE_LEVEL_NUM):
        self._log(TRACE_LEVEL_NUM, message, args, **kws)


logging.Logger.trace = logger_trace

logger = logging.getLogger("nyaasi_plugin")
logger.propagate = False


# --- Windows Instant Replay (v9.1.0-cpp23) 1:1 LogHub Architecture ---
_LOGHUB_LEVEL_MAP = {
    "TRACE": "TRACE",
    "DEBUG": "TRACE",
    "INFO": "INFO",
    "WARNING": "WARNING",
    "WARN": "WARNING",
    "ERROR": "ERROR",
    "CRITICAL": "ERROR",
}
_LOGHUB_RING_SIZE = 20000
_CHECKPOINT_RE = re.compile(r"#CHECKPOINT lines=(\d+) crc32=([0-9a-f]{8})")
_PIPE_LOG_RE = re.compile(r"^(\d{2}-\d{2}-\d{4} \d{2}:\d{2}:\d{2}\.\d{3})\s*\|\s*(\w+)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*(.*)$")


def _format_loghub_ts(ts_epoch=None, with_date=True):
    t = time.time() if ts_epoch is None else float(ts_epoch)
    secs = int(t)
    ms = max(0, min(999, int((t - secs) * 1000.0)))
    lt = time.localtime(secs)
    if with_date:
        return "{0:02d}-{1:02d}-{2:04d} {3:02d}:{4:02d}:{5:02d}.{6:03d}".format(
            lt.tm_mday, lt.tm_mon, lt.tm_year, lt.tm_hour, lt.tm_min, lt.tm_sec, ms
        )
    return "{0:02d}:{1:02d}:{2:02d}.{3:03d}".format(lt.tm_hour, lt.tm_min, lt.tm_sec, ms)


def _make_startup_log_filename(ts_epoch=None):
    t = time.time() if ts_epoch is None else float(ts_epoch)
    secs = int(t)
    ms = max(0, min(999, int((t - secs) * 1000.0)))
    lt = time.localtime(secs)
    return "nyaasi_log_{0:02d}-{1:02d}-{2:04d}_{3:02d}-{4:02d}-{5:02d}-{6:03d}.log".format(
        lt.tm_mday, lt.tm_mon, lt.tm_year, lt.tm_hour, lt.tm_min, lt.tm_sec, ms
    )


def verify_log_file(path=None):
    """Exact 1:1 port of Windows Instant Replay wir::verify_log_file() with IEEE 802.3 CRC32 #CHECKPOINT verification."""
    target = path or _get_log_file_path()
    rep = {
        "path": str(target),
        "ok": True,
        "lines": 0,
        "checkpoints": 0,
        "checkpoint_failures": 0,
        "nul_bytes": 0,
        "bad_utf8": 0,
        "partial_last_line": False,
        "size": 0,
        "problems": [],
    }
    if not target or not os.path.isfile(target):
        rep["ok"] = False
        rep["problems"].append("log file does not exist")
        return rep
    rep["size"] = os.path.getsize(target)
    crc = 0
    count = 0
    last_raw = b""
    with open(target, "rb") as fh:
        for raw in fh:
            last_raw = raw
            rep["lines"] += 1
            rep["nul_bytes"] += raw.count(b"\x00")
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                rep["bad_utf8"] += 1
                text = raw.decode("utf-8", errors="replace")
            m = _CHECKPOINT_RE.search(text) if "#CHECKPOINT" in text else None
            if m:
                rep["checkpoints"] += 1
                exp_lines = int(m.group(1))
                exp_crc = int(m.group(2), 16)
                if exp_lines != count or exp_crc != crc:
                    rep["checkpoint_failures"] += 1
                crc = 0
                count = 0
            else:
                crc = zlib.crc32(raw, crc) & 0xFFFFFFFF
                count += 1
    if last_raw and not last_raw.endswith(b"\n"):
        rep["partial_last_line"] = True
    if rep["nul_bytes"] > 0:
        rep["problems"].append("{0} NUL byte(s)".format(rep["nul_bytes"]))
    if rep["checkpoint_failures"] > 0:
        rep["problems"].append("{0} integrity checkpoint mismatch(es)".format(rep["checkpoint_failures"]))
    if rep["partial_last_line"]:
        rep["problems"].append("file ends mid-line (unclean shutdown)")
    rep["ok"] = len(rep["problems"]) == 0
    return rep


class NyaasiLogHub(object):
    """Centralized LogHub matching Windows Instant Replay (v9.1.0-cpp23):
    - Discrete logs/nyaasi_log_DD-MM-YYYY_HH-MM-SS-MS.log per launch
    - Dedicated background writer thread with fsync, size rotation, and IEEE 802.3 CRC32 #CHECKPOINTs
    - Per-level ring buffers (20,000 entries each for TRACE/INFO/WARNING/ERROR)
    - 1:1 GUI console parity & Individual/Accumulated ZIP level export
    """

    def __init__(self, log_path=None, max_bytes=10 * 1024 * 1024, backups=3, fsync_s=5.0, checkpoint_s=60.0):
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._pending = collections.deque()
        self._ring = collections.deque(maxlen=_LOGHUB_RING_SIZE)
        self._per_level = {k: collections.deque(maxlen=_LOGHUB_RING_SIZE) for k in ("TRACE", "INFO", "WARNING", "ERROR")}
        self._counts = {"TRACE": 0, "INFO": 0, "WARNING": 0, "ERROR": 0}
        self._seq = 0
        self._rotations = 0
        self._io_errors = 0
        self._current_size = 0
        self._cp_crc = 0
        self._cp_lines = 0
        self._checkpoints_written = 0
        self._last_fsync = time.time()
        self._last_cp = time.time()
        self._max_bytes = max(1024 * 1024, int(max_bytes))
        self._backups = max(0, int(backups))
        self._fsync_s = float(fsync_s)
        self._checkpoint_s = float(checkpoint_s)
        self._fp = None
        self._running = True
        self.path = log_path or self._pick_startup_path()
        self._open_file(append=False)
        self._writer = threading.Thread(target=self._writer_loop, name="log-writer", daemon=True)
        self._writer.start()
        atexit.register(self.shutdown)
        self.emit("INFO", "log", "=== Nyaa.si AniList Control Center v4.5.0 LogHub started (file={0}) ===".format(os.path.basename(self.path)))

    def _pick_startup_path(self):
        candidate_bases = []
        if "__file__" in globals():
            candidate_bases.append(os.path.dirname(os.path.abspath(__file__)))
        candidate_bases.append(os.path.expanduser("~"))
        fname = _make_startup_log_filename()
        for base in candidate_bases:
            try:
                logs_dir = os.path.join(base, "logs")
                os.makedirs(logs_dir, exist_ok=True)
                return os.path.join(logs_dir, fname)
            except Exception:
                continue
        return os.path.join(os.path.expanduser("~"), fname)

    def _open_file(self, append=True):
        try:
            parent = os.path.dirname(self.path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            self._fp = open(self.path, "ab" if append else "wb")
            self._cp_crc = 0
            self._cp_lines = 0
            self._current_size = os.path.getsize(self.path) if os.path.isfile(self.path) else 0
        except Exception:
            self._fp = None
            self._io_errors += 1

    def _rotate_files(self):
        if self._fp is not None:
            try:
                self._fp.flush()
                self._fp.close()
            except Exception:
                pass
            self._fp = None
        if self._backups > 0 and os.path.isfile(self.path):
            root, ext = os.path.splitext(self.path)
            for i in range(self._backups, 0, -1):
                dst = "{0}.{1}{2}".format(root, i, ext)
                src = self.path if i == 1 else "{0}.{1}{2}".format(root, i - 1, ext)
                try:
                    if i == self._backups and os.path.exists(dst):
                        os.remove(dst)
                    if os.path.exists(src):
                        os.replace(src, dst)
                except OSError:
                    pass
            self._rotations += 1
        self._open_file(append=False)

    @staticmethod
    def _format_disk_line(entry):
        ts_str = _format_loghub_ts(entry["ts"], with_date=True)
        return "{0} | {1:<7} | {2:<10} | {3:<14} | {4}\n".format(
            ts_str,
            entry["level"][:7],
            entry["component"][:10],
            entry["thread"][:14],
            entry["msg"],
        )

    def _write_raw(self, raw_bytes, is_checkpoint=False, force_flush=False):
        if self._fp is None:
            self._open_file(append=True)
        if self._fp is None:
            self._io_errors += 1
            return
        try:
            self._fp.write(raw_bytes)
            self._current_size += len(raw_bytes)
        except Exception:
            self._io_errors += 1
            return
        if not is_checkpoint:
            for line_b in raw_bytes.splitlines(True):
                self._cp_crc = zlib.crc32(line_b, self._cp_crc) & 0xFFFFFFFF
                self._cp_lines += 1
        else:
            self._cp_crc = 0
            self._cp_lines = 0
            self._checkpoints_written += 1
        now = time.time()
        if force_flush or (now - self._last_fsync >= self._fsync_s):
            try:
                self._fp.flush()
                os.fsync(self._fp.fileno())
            except Exception:
                pass
            self._last_fsync = now
        if not is_checkpoint and self._cp_lines > 0 and (now - self._last_cp >= self._checkpoint_s):
            self._emit_checkpoint_internal(now)
        if self._max_bytes > 0 and self._current_size >= self._max_bytes:
            self._rotate_files()

    def _emit_checkpoint_internal(self, now=None):
        if self._cp_lines <= 0:
            return
        t = time.time() if now is None else now
        cp_line = "{0} | INFO    | log        | log-writer     | #CHECKPOINT lines={1} crc32={2:08x}\n".format(
            _format_loghub_ts(t, with_date=True), self._cp_lines, self._cp_crc
        )
        self._last_cp = t
        self._write_raw(cp_line.encode("utf-8"), is_checkpoint=True, force_flush=True)

    def _writer_loop(self):
        while True:
            batch = []
            with self._cond:
                if not self._pending and self._running:
                    self._cond.wait(timeout=0.15)
                while self._pending:
                    batch.append(self._pending.popleft())
                stopping = (not self._running) and (not batch)
            if batch:
                for entry in batch:
                    if entry is None:
                        self._emit_checkpoint_internal()
                        continue
                    self._write_raw(self._format_disk_line(entry).encode("utf-8", errors="replace"), is_checkpoint=False, force_flush=False)
            if stopping:
                break

    def emit(self, level_name, component, message, thread_name=None):
        lvl = _LOGHUB_LEVEL_MAP.get(str(level_name or "INFO").upper(), "INFO")
        comp = str(component or "core")[:10]
        tname = str(thread_name or threading.current_thread().name or "main")[:14]
        clean_msg = str(message or "").replace("\r", "").replace("\n", " | ")
        with self._cond:
            self._seq += 1
            entry = {
                "seq": self._seq,
                "ts": time.time(),
                "ts_str": _format_loghub_ts(None, with_date=True),
                "level": lvl,
                "component": comp,
                "thread": tname,
                "msg": clean_msg,
            }
            self._ring.append(entry)
            self._per_level[lvl].append(entry)
            self._counts[lvl] = self._counts.get(lvl, 0) + 1
            self._pending.append(entry)
            self._cond.notify()
        return entry

    def flush_and_checkpoint(self):
        with self._cond:
            self._pending.append(None)
            self._cond.notify()
        deadline = time.time() + 2.0
        while time.time() < deadline:
            with self._lock:
                if not self._pending:
                    break
            time.sleep(0.02)
        if self._fp is not None:
            try:
                self._fp.flush()
                os.fsync(self._fp.fileno())
            except Exception:
                pass

    def shutdown(self):
        if not self._running:
            return
        try:
            self.flush_and_checkpoint()
        except Exception:
            pass
        with self._cond:
            self._running = False
            self._cond.notify()
        if self._writer.is_alive():
            self._writer.join(timeout=1.5)
        if self._fp is not None:
            try:
                self._fp.flush()
                self._fp.close()
            except Exception:
                pass
            self._fp = None

    def clear(self):
        with self._lock:
            self._ring.clear()
            for dq in self._per_level.values():
                dq.clear()
            for k in self._counts:
                self._counts[k] = 0
        self.flush_and_checkpoint()
        self._open_file(append=False)
        self.emit("INFO", "log", "Log buffer and active session log file cleared by user.")

    def query_entries(self, levels=None, query="", tail=400):
        q_low = str(query or "").strip().lower()
        if levels is None or levels == "ALL":
            allowed = {"TRACE", "INFO", "WARNING", "ERROR"}
        elif isinstance(levels, str):
            parts = [x.strip().upper() for x in levels.split(",") if x.strip()]
            allowed = {_LOGHUB_LEVEL_MAP.get(x, x) for x in parts} if parts and "ALL" not in parts else {"TRACE", "INFO", "WARNING", "ERROR"}
        else:
            allowed = {_LOGHUB_LEVEL_MAP.get(str(x).upper(), str(x).upper()) for x in levels}
        with self._lock:
            if len(allowed) == 1:
                only = next(iter(allowed))
                source = list(self._per_level.get(only, ()))
            else:
                merged = []
                for lv in allowed:
                    merged.extend(self._per_level.get(lv, ()))
                merged.sort(key=lambda e: e["seq"])
                source = merged
            counts = dict(self._counts)
            total_lines = sum(counts.values())
            cps = self._checkpoints_written
            sz = os.path.getsize(self.path) if os.path.isfile(self.path) else self._current_size
        out = []
        for e in source:
            if q_low and q_low not in e["msg"].lower() and q_low not in e["level"].lower() and q_low not in e["component"].lower():
                continue
            out.append({
                "seq": e["seq"],
                "ts": e["ts_str"],
                "level": e["level"],
                "component": e["component"],
                "thread": e["thread"],
                "msg": e["msg"],
            })
        return {
            "path": self.path,
            "filename": os.path.basename(self.path),
            "size_bytes": sz,
            "total_lines": total_lines,
            "counts": counts,
            "checkpoints": cps,
            "entries": out[-int(tail):],
        }

    def export_logs_by_levels(self, levels=None, mode="individual", archive=True):
        """1:1 port of Windows Instant Replay export_logs_by_levels() supporting Individual/Accumulated + ZIP."""
        sel = [l for l in (levels or ["ERROR", "WARNING", "INFO", "TRACE"]) if l in ("ERROR", "WARNING", "INFO", "TRACE")]
        if not sel:
            sel = ["ERROR", "WARNING", "INFO", "TRACE"]
        mode_l = str(mode or "individual").strip().lower()
        stamp = _make_startup_log_filename().replace("nyaasi_log_", "").replace(".log", "")
        with self._lock:
            per_data = {}
            for lv in sel:
                lines = [self._format_disk_line(e) for e in self._per_level.get(lv, ())]
                per_data[lv] = "".join(lines)
            if mode_l == "accumulated":
                merged = []
                for lv in sel:
                    merged.extend(self._per_level.get(lv, ()))
                merged.sort(key=lambda e: e["seq"])
                acc_text = "".join(self._format_disk_line(e) for e in merged)
        if archive:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                if mode_l == "accumulated":
                    zf.writestr("nyaasi_accumulated_{0}.log".format(stamp), acc_text.encode("utf-8"))
                else:
                    for lv in sel:
                        zf.writestr("nyaasi_{0}_{1}.log".format(lv.lower(), stamp), per_data[lv].encode("utf-8"))
            fname = "nyaasi_logs_{0}_{1}.zip".format(mode_l, stamp)
            return fname, buf.getvalue(), "application/zip"
        if mode_l == "accumulated":
            return "nyaasi_accumulated_{0}.log".format(stamp), acc_text.encode("utf-8"), "text/plain; charset=utf-8"
        combined = []
        for lv in sel:
            combined.append("=== LEVEL: {0} ===\n{1}".format(lv, per_data[lv]))
        return "nyaasi_individual_{0}.log".format(stamp), "\n".join(combined).encode("utf-8"), "text/plain; charset=utf-8"


_LOG_HUB = None


class _LogHubHandler(logging.Handler):
    def emit(self, record):
        global _LOG_HUB
        if _LOG_HUB is None:
            return
        try:
            msg = self.format(record)
            comp = "core"
            m = re.match(r"^\[([^\]]{1,18})\]\s*(.*)$", msg)
            if m:
                comp = m.group(1).lower().replace(" ", "-")[:10]
            _LOG_HUB.emit(record.levelname, comp, msg, thread_name=record.threadName)
        except Exception:
            pass


def configure_logging(level_spec=None):
    """Configure the plugin logger and attach the Windows Instant Replay 1:1 LogHub handler."""
    global _LOG_HUB
    target_level = resolve_log_level(LOG_LEVEL if level_spec is None else level_spec)
    logger.setLevel(target_level)
    if target_level >= OFF_LEVEL_NUM:
        logger.disabled = True
        return target_level
    logger.disabled = False

    if _LOG_HUB is None:
        _LOG_HUB = NyaasiLogHub(
            max_bytes=max(1024 * 1024, int(LOG_MAX_BYTES)),
            backups=max(0, int(LOG_BACKUP_COUNT)),
        )
    if not any(isinstance(h, _LogHubHandler) for h in logger.handlers):
        handler = _LogHubHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    return target_level


_SECRET_REDACT_PATTERNS = (
    (re.compile(r'("AUTODL_QBT_PASSWORD"\s*:\s*")([^"]+)(")'), r'\1[REDACTED]\3'),
    (re.compile(r'(password=)([^&\s]+)', re.I), r'\1[REDACTED]'),
    (re.compile(r'(Bearer\s+)[A-Za-z0-9._\-]{12,}', re.IGNORECASE), r'\1[REDACTED]'),
    (re.compile(r'((?:access_token|client_secret|refresh_token)\s*[=:]\s*["\']?)[^\s&"\',}]+', re.IGNORECASE), r'\1[REDACTED]'),
)


class _SecretRedactingFilter(logging.Filter):
    def filter(self, record):
        if not LOG_REDACT_SECRETS:
            return True
        try:
            msg = record.getMessage()
            redacted = msg
            for pat, repl in _SECRET_REDACT_PATTERNS:
                redacted = pat.sub(repl, redacted)
            if redacted != msg:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


logger.addFilter(_SecretRedactingFilter())

CONFIG_SCHEMA = [
    # Search & Display
    {"key": "USE_MAGNET_LINKS", "group": "search", "type": "bool", "desc": "Use magnet links (True) or .torrent file links (False)."},
    {"key": "SHOW_NYAA_UTC_TIME", "group": "search", "type": "bool", "desc": "Display Nyaa.si UTC timestamps in Published On column."},
    {"key": "SHOW_RESULT_INDEX", "group": "search", "type": "bool", "desc": "Prefix selected/emitted torrents with 1-based sequential numbering [01]..[N]."},
    {"key": "AUTO_SELECT_MATCHED", "group": "search", "type": "bool", "desc": "Auto-select AniList matches on unfiltered searches without -al."},
    {"key": "AUTO_SELECT_BADGE", "group": "search", "type": "str", "desc": "Badge icon used for auto-selected AniList matches (default: 🌟)."},
    {"key": "BOLD_RESULT_INDEX", "group": "search", "type": "bool", "desc": "Render sequential numbers in zero-padded bold Unicode digits ([𝟎𝟏]..[𝐍])."},
    {"key": "NATURAL_SORT_ORDER", "group": "search", "type": "bool", "desc": "Sort results in Windows Explorer Natural Naming Sort Order (StrCmpLogicalW)."},
    {"key": "PIN_SELECTED_TO_TOP", "group": "search", "type": "bool", "desc": "Lead auto-selected rows with '#' so they always pin at the top of Name sort."},
    {"key": "PARALLEL_FETCHES", "group": "search", "type": "int", "min": 1, "max": 16, "desc": "Concurrent Nyaa.si page fetches per wave."},
    {"key": "FETCH_RETRIES", "group": "search", "type": "int", "min": 1, "max": 10, "desc": "Retry attempts per failed Nyaa.si page."},
    {"key": "MAX_PAGES", "group": "search", "type": "int", "min": 1, "max": 500, "desc": "Hard cap on Nyaa.si pages scanned per search."},
    {"key": "NYAA_CATEGORY", "group": "search", "type": "str", "desc": "Nyaa.si category code (1_2 = Anime - English-translated)."},
    {"key": "DEFAULT_QUERY", "group": "search", "type": "str", "desc": "Fallback query when search box contains only -f/-t or -al flags."},
    {"key": "NYAA_MIRRORS", "group": "search", "type": "list", "desc": "Ordered Nyaa.si mirror base URLs for automatic connection failover."},
    # AniList & Matching
    {"key": "ANILIST_STATUSES", "group": "anilist", "type": "list", "desc": "AniList categories to sync (CURRENT, COMPLETED, PLANNING, REPEATING, PAUSED, DROPPED)."},
    {"key": "ANILIST_MATCH_THRESHOLD", "group": "anilist", "type": "int", "min": 50, "max": 100, "desc": "Minimum title similarity % (90 = exact + >=90% fuzzy; 100 = exact only)."},
    {"key": "ANILIST_ROMAJI_EQUIVALENCE", "group": "anilist", "type": "bool", "desc": "Normalize Japanese romaji variants (wo/o, ou/oo/o, shi/si, etc.)."},
    {"key": "ANILIST_STRICT_SEASON_MATCH", "group": "anilist", "type": "bool", "desc": "Block cross-season franchise bleed (e.g. S1 matching un-added S6)."},
    {"key": "ANILIST_CUSTOM_ALIASES", "group": "anilist", "type": "list", "desc": "Custom shorthand titles always allowed during AniList matching."},
    {"key": "ANILIST_BLOCKLIST", "group": "anilist", "type": "list", "desc": "Noisy titles or synonyms to never match."},
    {"key": "ANILIST_FETCH_RELATIONS", "group": "anilist", "type": "bool", "desc": "Fetch AniList PREQUEL/SEQUEL relations, progress, and total episodes."},
    {"key": "ANILIST_UNWATCHED_ONLY", "group": "anilist", "type": "bool", "desc": "Only match/highlight episodes strictly greater than your AniList progress."},
    {"key": "ANILIST_SHOW_PROGRESS_BADGE", "group": "anilist", "type": "bool", "desc": "Append compact [Ep X/Y] progress tag to matched AniList torrents."},
    {"key": "ANILIST_NGRAM_PREFILTER", "group": "anilist", "type": "bool", "desc": "Use length-bucketed 3-gram pre-filtering for 10x+ faster fuzzy matching."},
    {"key": "ANILIST_ENHANCED_TOKENIZER", "group": "anilist", "type": "bool", "desc": "Use two-pass release tokenizer (strips v2/v3, OVA/SP, batch ranges, Dual-Audio)."},
    # Network & Mirrors
    {"key": "NYAA_REQUEST_TIMEOUT", "group": "network", "type": "int", "min": 3, "max": 120, "desc": "Per-request socket timeout (seconds) for mirror fallback fetches."},
    {"key": "NYAA_ADAPTIVE_RATE_LIMIT", "group": "network", "type": "bool", "desc": "Automatically downshift concurrency on HTTP 429 and recover gradually."},
    {"key": "NYAA_BACKOFF_BASE_SEC", "group": "network", "type": "float", "min": 0.1, "max": 30.0, "desc": "Base delay (seconds) for jittered exponential retry backoff."},
    {"key": "NYAA_CANCEL_LOOKAHEAD", "group": "network", "type": "bool", "desc": "Immediately cancel speculative look-ahead threads when min_ts is reached."},
    # Query, Dedup & Tiers
    {"key": "ENABLE_INLINE_OPERATORS", "group": "query", "type": "bool", "desc": "Enable inline search operators (-al:status, -min, -size, -dedup, -unwatched, -pin:off)."},
    {"key": "ENABLE_GROUP_DEDUP", "group": "query", "type": "bool", "desc": "Deduplicate identical show+episode torrents by GROUP_PRIORITY."},
    {"key": "GROUP_PRIORITY", "group": "query", "type": "list", "desc": "Preferred release group priority order (highest priority first)."},
    {"key": "ENABLE_STATUS_TIER_BADGES", "group": "query", "type": "bool", "desc": "Use distinct icons per AniList list status instead of a single star."},
    {"key": "STATUS_BADGE_CURRENT", "group": "query", "type": "str", "desc": "Badge for CURRENT (Currently Watching) entries."},
    {"key": "STATUS_BADGE_PLANNING", "group": "query", "type": "str", "desc": "Badge for PLANNING (Plan to Watch) entries."},
    {"key": "STATUS_BADGE_COMPLETED", "group": "query", "type": "str", "desc": "Badge for COMPLETED entries."},
    {"key": "STATUS_BADGE_REPEATING", "group": "query", "type": "str", "desc": "Badge for REPEATING (Rewatching) entries."},
    {"key": "STATUS_BADGE_PAUSED", "group": "query", "type": "str", "desc": "Badge for PAUSED entries."},
    # Auth, DPAPI, Cache, Alarms & Logging
    {"key": "ENABLE_UI_ALARM_SYSTEM", "group": "security", "type": "bool", "desc": "Display fail-fast alarm banners directly inside qBittorrent Search UI."},
    {"key": "ENABLE_UNMATCHED_ADVISORY_ALARM", "group": "security", "type": "bool", "desc": "Show advisory banners for 80%-89.9% near-misses and un-added seasons."},
    {"key": "ALARM_ABORT_ON_CRITICAL", "group": "security", "type": "bool", "desc": "Immediately halt fetching upon any critical alarm."},
    {"key": "ANILIST_CLIENT_ID", "group": "security", "type": "str", "desc": "AniList OAuth2 Client ID from anilist.co/settings/developer."},
    {"key": "ANILIST_CLIENT_SECRET", "group": "security", "type": "str", "secret": True, "desc": "Optional AniList OAuth2 Client Secret (for Authorization Code Grant)."},
    {"key": "ANILIST_REDIRECT_PORT", "group": "security", "type": "int", "min": 1024, "max": 65535, "desc": "Local loopback port for AniList OAuth2 callback."},
    {"key": "ANILIST_OAUTH_TIMEOUT", "group": "security", "type": "int", "min": 30, "max": 1800, "desc": "Seconds to wait for AniList browser OAuth2 approval."},
    {"key": "ANILIST_CACHE_TTL", "group": "security", "type": "int", "min": 0, "max": 86400, "desc": "Seconds before AniList title cache triggers refresh (0 = always refresh)."},
    {"key": "ANILIST_API_TIMEOUT", "group": "security", "type": "int", "min": 3, "max": 120, "desc": "HTTP timeout (seconds) for AniList GraphQL API requests."},
    {"key": "ANILIST_ENCRYPT_TOKEN_DPAPI", "group": "security", "type": "bool", "desc": "Encrypt AniList OAuth token with Windows DPAPI (crypt32.dll)."},
    {"key": "ANILIST_SWR_CACHE", "group": "security", "type": "bool", "desc": "Stale-While-Revalidate: use cached titles immediately while refreshing."},
    {"key": "ANILIST_PARALLEL_REFRESH", "group": "security", "type": "bool", "desc": "Refresh AniList in background thread so Page 1 never stalls."},
    {"key": "ANILIST_CACHE_LOCK", "group": "security", "type": "bool", "desc": "Use cross-process file lock around AniList cache refresh writes."},
    {"key": "LOG_LEVEL", "group": "security", "type": "choice", "choices": ["TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "OFF"], "desc": "Centralized plugin logging verbosity written to nyaasi_plugin.log."},
    {"key": "LOG_MAX_BYTES", "group": "security", "type": "int", "min": 1048576, "max": 104857600, "desc": "Maximum rotating log file size in bytes."},
    {"key": "LOG_BACKUP_COUNT", "group": "security", "type": "int", "min": 0, "max": 20, "desc": "Number of rotated log backup files to retain."},
    {"key": "LOG_REDACT_SECRETS", "group": "security", "type": "bool", "desc": "Redact Bearer tokens and OAuth secrets in nyaasi_plugin.log."},
    # Auto-Downloader, Optional Supersede Cleanup, Auto-Stop Seeding & WinSW Service
    {"key": "AUTODL_ENABLED", "group": "autodl", "type": "bool", "desc": "Enable background AniList Auto-Downloader polling loop in --daemon / WinSW service mode."},
    {"key": "AUTODL_QUERY", "group": "autodl", "type": "str", "desc": "Nyaa.si search query scanned by the Auto-Downloader on each poll cycle."},
    {"key": "AUTODL_POLL_INTERVAL_SEC", "group": "autodl", "type": "int", "min": 30, "max": 86400, "desc": "Seconds between Auto-Downloader Nyaa.si poll cycles."},
    {"key": "AUTODL_GRAB_DELAY_SEC", "group": "autodl", "type": "int", "min": 0, "max": 7200, "desc": "Optional holdback delay (seconds) after upload before grabbing (e.g. 900s skips rapid re-uploads)."},
    {"key": "AUTODL_LOOKBACK_HOURS", "group": "autodl", "type": "int", "min": 1, "max": 720, "desc": "Rolling Nyaa.si UTC lookback window (hours) scanned per poll cycle."},
    {"key": "AUTODL_QBT_URL", "group": "autodl", "type": "str", "desc": "qBittorrent WebUI API base URL (e.g. http://127.0.0.1:8080)."},
    {"key": "AUTODL_QBT_USERNAME", "group": "autodl", "type": "str", "desc": "qBittorrent WebUI username (leave blank if localhost auth bypass is enabled)."},
    {"key": "AUTODL_QBT_PASSWORD", "group": "autodl", "type": "str", "secret": True, "desc": "qBittorrent WebUI password (DPAPI-encrypted on Windows; never logged)."},
    {"key": "AUTODL_QBT_CATEGORY", "group": "autodl", "type": "str", "desc": "Target qBittorrent category assigned to auto-downloaded torrents."},
    {"key": "AUTODL_QBT_SAVE_PATH", "group": "autodl", "type": "str", "desc": "Optional custom save path for auto-downloaded torrents (blank = qBittorrent default)."},
    {"key": "AUTODL_SUPERSEDE_ENABLED", "group": "autodl", "type": "bool", "desc": "OPTIONAL: Automatically act on prior torrents when a REPACK/REPACK2/v2 or replacement CRC32 hits the same canonical slot."},
    {"key": "AUTODL_SUPERSEDE_POLICY", "group": "autodl", "type": "choice", "choices": ["quarantine", "tag_only", "delete"], "desc": "Supersede action when enabled: quarantine (tag + move to _Superseded), tag_only, or delete."},
    {"key": "AUTODL_QUARANTINE_SUBDIR", "group": "autodl", "type": "str", "desc": "Subfolder name used when AUTODL_SUPERSEDE_POLICY is set to quarantine."},
    {"key": "AUTODL_STOP_SEEDING_ENABLED", "group": "autodl", "type": "bool", "desc": "Check qBittorrent WebUI seeding status and stop all seeding torrents immediately."},
    {"key": "AUTODL_STOP_SEEDING_INTERVAL_SEC", "group": "autodl", "type": "int", "min": 10, "max": 3600, "desc": "Seconds between WebUI seeding-status sweeps in daemon/service mode."},
    {"key": "AUTODL_SERVICE_NAME", "group": "autodl", "type": "str", "desc": "Windows Service ID managed via WinSW (NyaasiAutoDownloaderService.exe / .xml)."},
    # --- Function-Based Service Manager & Per-Action Triggers (v4.5.0) ---
    {"key": "SERVICE_FUNC_STOP_SEEDING", "group": "service_func", "type": "bool", "desc": "Enable Stop Seeding function in the background Windows service."},
    {"key": "SERVICE_STOP_SEEDING_VALUE", "group": "service_func", "type": "int", "min": 1, "max": 86400, "desc": "Numeric interval for the Stop Seeding trigger."},
    {"key": "SERVICE_STOP_SEEDING_UNIT", "group": "service_func", "type": "choice", "choices": ["seconds", "minutes", "hours"], "desc": "Time unit for Stop Seeding trigger (seconds, minutes, hours)."},
    {"key": "SERVICE_FUNC_AUTO_DOWNLOAD", "group": "service_func", "type": "bool", "desc": "Enable Auto-Download function in the background Windows service."},
    {"key": "SERVICE_AUTODL_VALUE", "group": "service_func", "type": "int", "min": 1, "max": 86400, "desc": "Numeric interval for the Auto-Download trigger."},
    {"key": "SERVICE_AUTODL_UNIT", "group": "service_func", "type": "choice", "choices": ["seconds", "minutes", "hours"], "desc": "Time unit for Auto-Download trigger (seconds, minutes, hours)."},
    # --- 100% Complete WinSW v2/v3 XML Options ---
    {"key": "WINSW_ID", "group": "winsw", "type": "str", "desc": "<id> Unique Windows service identifier (default: NyaasiAutoDownloader)."},
    {"key": "WINSW_NAME", "group": "winsw", "type": "str", "desc": "<name> Display name shown in Windows Services (services.msc)."},
    {"key": "WINSW_DESCRIPTION", "group": "winsw", "type": "str", "desc": "<description> Service description shown in Windows Services."},
    {"key": "WINSW_EXECUTABLE", "group": "winsw", "type": "str", "desc": "<executable> Executable to run (leave blank to auto-use current Python)."},
    {"key": "WINSW_ARGUMENTS", "group": "winsw", "type": "str", "desc": "<arguments> Command-line arguments (leave blank for '-u nyaasi.py --daemon')."},
    {"key": "WINSW_STARTARGUMENTS", "group": "winsw", "type": "str", "desc": "<startarguments> Optional arguments passed only on service start."},
    {"key": "WINSW_STOPEXECUTABLE", "group": "winsw", "type": "str", "desc": "<stopexecutable> Optional executable invoked to stop the service."},
    {"key": "WINSW_STOPARGUMENTS", "group": "winsw", "type": "str", "desc": "<stoparguments> Optional arguments passed to stopexecutable."},
    {"key": "WINSW_WORKINGDIRECTORY", "group": "winsw", "type": "str", "desc": "<workingdirectory> Working directory (blank = plugin folder)."},
    {"key": "WINSW_STARTMODE", "group": "winsw", "type": "choice", "choices": ["Automatic", "Manual", "Boot", "System"], "desc": "<startmode> Windows SCM startup mode."},
    {"key": "WINSW_DELAYED_AUTO_START", "group": "winsw", "type": "bool", "desc": "<delayedAutoStart> Delay Automatic start until after boot completes."},
    {"key": "WINSW_DEPEND", "group": "winsw", "type": "str", "desc": "<depend> Comma or newline-separated Windows service names this service depends on."},
    {"key": "WINSW_PRIORITY", "group": "winsw", "type": "choice", "choices": ["Normal", "Idle", "High", "RealTime", "BelowNormal", "AboveNormal"], "desc": "<priority> Process scheduling priority class."},
    {"key": "WINSW_STOPTIMEOUT", "group": "winsw", "type": "str", "desc": "<stoptimeout> Timeout before force-killing process on stop (e.g. '15 sec')."},
    {"key": "WINSW_STOP_PARENT_PROCESS_FIRST", "group": "winsw", "type": "bool", "desc": "<stopparentprocessfirst> Stop parent process before child processes."},
    {"key": "WINSW_WAITHINT", "group": "winsw", "type": "str", "desc": "<waithint> SCM wait hint duration during start/stop (e.g. '15 sec')."},
    {"key": "WINSW_SLEEPTIME", "group": "winsw", "type": "str", "desc": "<sleeptime> Sleep interval between status updates during stop (e.g. '1 sec')."},
    {"key": "WINSW_HIDEWINDOW", "group": "winsw", "type": "bool", "desc": "<hidewindow> Hide console window when launching child process."},
    {"key": "WINSW_INTERACTIVE", "group": "winsw", "type": "bool", "desc": "<interactive> Allow service to interact with desktop (legacy Windows)."},
    {"key": "WINSW_BEEP_ON_SHUTDOWN", "group": "winsw", "type": "bool", "desc": "<beeponshutdown> Emit system beep when service shuts down."},
    {"key": "WINSW_ONFAILURE_1_ACTION", "group": "winsw", "type": "choice", "choices": ["restart", "reboot", "none"], "desc": "<onfailure #1> First failure recovery action."},
    {"key": "WINSW_ONFAILURE_1_DELAY", "group": "winsw", "type": "str", "desc": "<onfailure #1 delay> Delay before first recovery action (e.g. '10 sec')."},
    {"key": "WINSW_ONFAILURE_2_ACTION", "group": "winsw", "type": "choice", "choices": ["restart", "reboot", "none"], "desc": "<onfailure #2> Second failure recovery action."},
    {"key": "WINSW_ONFAILURE_2_DELAY", "group": "winsw", "type": "str", "desc": "<onfailure #2 delay> Delay before second recovery action (e.g. '30 sec')."},
    {"key": "WINSW_ONFAILURE_3_ACTION", "group": "winsw", "type": "choice", "choices": ["none", "restart", "reboot"], "desc": "<onfailure #3> Subsequent failure recovery action."},
    {"key": "WINSW_ONFAILURE_3_DELAY", "group": "winsw", "type": "str", "desc": "<onfailure #3 delay> Delay before third/subsequent recovery action (e.g. '60 sec')."},
    {"key": "WINSW_RESETFAILURE", "group": "winsw", "type": "str", "desc": "<resetfailure> Time after which failure count resets (e.g. '1 hour')."},
    {"key": "WINSW_LOGPATH", "group": "winsw", "type": "str", "desc": "<logpath> Directory for WinSW wrapper logs (blank = <base_dir>/service_logs)."},
    {"key": "WINSW_LOG_MODE", "group": "winsw", "type": "choice", "choices": ["roll-by-size", "roll-by-time", "roll-by-size-time", "append", "reset", "rotate", "none"], "desc": "<log mode> WinSW log rotation strategy."},
    {"key": "WINSW_LOG_SIZE_THRESHOLD", "group": "winsw", "type": "int", "min": 64, "max": 1048576, "desc": "<sizeThreshold> Log roll size threshold in KB (roll-by-size / roll-by-size-time)."},
    {"key": "WINSW_LOG_KEEP_FILES", "group": "winsw", "type": "int", "min": 1, "max": 999, "desc": "<keepFiles> Number of rolled log files to retain."},
    {"key": "WINSW_LOG_PATTERN", "group": "winsw", "type": "str", "desc": "<pattern> Timestamp pattern for roll-by-time / roll-by-size-time (e.g. 'yyyyMMdd')."},
    {"key": "WINSW_LOG_AUTO_ROLL_AT_TIME", "group": "winsw", "type": "str", "desc": "<autoRollAtTime> Optional daily roll time HH:mm:ss (e.g. '00:00:00')."},
    {"key": "WINSW_LOG_ZIP_OLDER_THAN_DAYS", "group": "winsw", "type": "int", "min": 0, "max": 3650, "desc": "<zipOlderThanNumDays> Compress rolled logs older than N days (0 = disabled)."},
    {"key": "WINSW_LOG_ZIP_DATE_FORMAT", "group": "winsw", "type": "str", "desc": "<zipDateFormat> Date format for zipped log archives (e.g. 'yyyyMMdd')."},
    {"key": "WINSW_LOG_OUT_DISABLED", "group": "winsw", "type": "bool", "desc": "<outFileDisabled> Disable stdout wrapper log file."},
    {"key": "WINSW_LOG_ERR_DISABLED", "group": "winsw", "type": "bool", "desc": "<errFileDisabled> Disable stderr wrapper log file."},
    {"key": "WINSW_SERVICEACCOUNT_DOMAIN", "group": "winsw", "type": "str", "desc": "<serviceaccount><domain> Optional Windows domain for custom service account."},
    {"key": "WINSW_SERVICEACCOUNT_USERNAME", "group": "winsw", "type": "str", "desc": "<serviceaccount><username> Optional Windows username (blank = LocalSystem)."},
    {"key": "WINSW_SERVICEACCOUNT_PASSWORD", "group": "winsw", "type": "secret", "desc": "<serviceaccount><password> Optional service account password (never logged)."},
    {"key": "WINSW_SERVICEACCOUNT_ALLOW_LOGON", "group": "winsw", "type": "bool", "desc": "<allowservicelogon> Automatically grant SeServiceLogonRight to service account."},
    {"key": "WINSW_SERVICEACCOUNT_PROMPT", "group": "winsw", "type": "choice", "choices": ["", "dialog", "console"], "desc": "<prompt> Credential prompt mode if password omitted ('', 'dialog', 'console')."},
    {"key": "WINSW_SECURITY_DESCRIPTOR", "group": "winsw", "type": "str", "desc": "<securityDescriptor> Optional SDDL security descriptor string."},
    {"key": "WINSW_ENV_VARS", "group": "winsw", "type": "str", "desc": "<env> Custom environment variables (one KEY=VALUE per line or semicolon-separated)."},
    {"key": "WINSW_DOWNLOADS_JSON", "group": "winsw", "type": "str", "desc": "<download> Optional JSON array of download directives [{from, to, failOnError, auth, username, password}]."},
    {"key": "WINSW_SHARED_DIRS_JSON", "group": "winsw", "type": "str", "desc": "<sharedDirectoryMapping> Optional JSON array of [{label, uncpath}] network share mappings."},
    {"key": "WINSW_EXTENSIONS_XML", "group": "winsw", "type": "str", "desc": "<extensions> Optional raw WinSW <extension ...> XML elements."},
]

_CONFIG_DEFAULTS = {item["key"]: globals()[item["key"]] for item in CONFIG_SCHEMA}
_ACTIVE_CONFIG_OVERRIDES = {}


def _coerce_config_value(item, raw_val):
    t = item["type"]
    if t == "bool":
        if isinstance(raw_val, bool):
            return raw_val
        if isinstance(raw_val, str):
            return raw_val.strip().lower() in ("1", "true", "yes", "on")
        return bool(raw_val)
    if t == "int":
        v = int(raw_val)
        if "min" in item:
            v = max(item["min"], v)
        if "max" in item:
            v = min(item["max"], v)
        return v
    if t == "float":
        v = float(raw_val)
        if "min" in item:
            v = max(item["min"], v)
        if "max" in item:
            v = min(item["max"], v)
        return v
    if t == "list":
        if isinstance(raw_val, str):
            return tuple(x.strip() for x in raw_val.split(",") if x.strip())
        if isinstance(raw_val, (list, tuple)):
            return tuple(str(x).strip() for x in raw_val if str(x).strip())
        return tuple(_CONFIG_DEFAULTS[item["key"]])
    if t == "choice":
        s = str(raw_val).strip().upper()
        return s if s in (item.get("choices") or ()) else _CONFIG_DEFAULTS[item["key"]]
    return str(raw_val)


def _load_external_config(config_path=None):
    """Load optional nyaasi_config.json overrides and apply validated values to module globals."""
    global _ACTIVE_CONFIG_OVERRIDES
    path = config_path or _find_data_file(ANILIST_CONFIG_FILENAME)
    data = _read_json_file(path)
    if not data:
        _ACTIVE_CONFIG_OVERRIDES = {}
        return {}
    schema_by_key = {item["key"]: item for item in CONFIG_SCHEMA}
    applied = {}
    for k, raw_v in data.items():
        if k not in schema_by_key:
            continue
        try:
            if k == "AUTODL_QBT_PASSWORD" and isinstance(raw_v, str) and raw_v.startswith("dpapi:"):
                dec = _dpapi_unprotect(raw_v[6:])
                raw_v = dec if dec is not None else ""
            coerced = _coerce_config_value(schema_by_key[k], raw_v)
            globals()[k] = coerced
            applied[k] = coerced
        except Exception as exc:
            logger.warning("Ignoring invalid config override '%s': %s", k, exc)
    _ACTIVE_CONFIG_OVERRIDES = applied
    if "LOG_LEVEL" in applied:
        configure_logging(applied["LOG_LEVEL"])
    return applied


def _save_external_config(values_dict, config_path=None):
    """Validate and atomically persist user settings to nyaasi_config.json."""
    path = config_path or _find_data_file(ANILIST_CONFIG_FILENAME)
    schema_by_key = {item["key"]: item for item in CONFIG_SCHEMA}
    clean = {}
    for k, raw_v in (values_dict or {}).items():
        if k not in schema_by_key:
            continue
        coerced = _coerce_config_value(schema_by_key[k], raw_v)
        globals()[k] = coerced
        val_to_store = list(coerced) if isinstance(coerced, tuple) else coerced
        if k == "AUTODL_QBT_PASSWORD" and isinstance(val_to_store, str) and val_to_store and not val_to_store.startswith("dpapi:") and ANILIST_ENCRYPT_TOKEN_DPAPI and _dpapi_available():
            enc_pw = _dpapi_protect(val_to_store, local_machine=True)
            if enc_pw:
                val_to_store = "dpapi:" + enc_pw
        clean[k] = val_to_store
    _atomic_write_json(path, clean, restrict_perms=False)
    _load_external_config(path)
    return path, len(clean)


def _reset_external_config(config_path=None):
    """Remove nyaasi_config.json and restore all module globals to built-in v4.0 defaults."""
    global _ACTIVE_CONFIG_OVERRIDES
    path = config_path or _find_data_file(ANILIST_CONFIG_FILENAME)
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass
    for k, v in _CONFIG_DEFAULTS.items():
        globals()[k] = v
    _ACTIVE_CONFIG_OVERRIDES = {}
    configure_logging(LOG_LEVEL)
    return path


configure_logging(LOG_LEVEL)

from html.parser import HTMLParser

# import qBT modules
try:
    from novaprinter import prettyPrinter
    from helpers import retrieve_url
except ModuleNotFoundError:
    pass


# ============================================================================
#  ANILIST OAUTH2, GRAPHQL EXTRACTION & FUZZY TITLE MATCHING ENGINE
# ============================================================================

_ANILIST_GRAPHQL_URL = "https://graphql.anilist.co"
_ANILIST_AUTH_URL = "https://anilist.co/api/v2/oauth/authorize"
_ANILIST_TOKEN_URL = "https://anilist.co/api/v2/oauth/token"
_ANILIST_DEV_SETTINGS_URL = "https://anilist.co/settings/developer"
_ANILIST_USER_AGENT = "nyaasi-qbt-plugin/4.5.0"

_AL_RE = re.compile(r'(?:^|\s)-al(?=\s|$)', re.IGNORECASE)

_ANILIST_VIEWER_QUERY = """
query {
  Viewer {
    id
    name
  }
}
"""

_VALID_ANILIST_STATUSES = ("CURRENT", "COMPLETED", "REPEATING", "PAUSED", "PLANNING", "DROPPED")
_STATUS_DISPLAY_NAMES = {
    "CURRENT": "Currently Watching",
    "COMPLETED": "Completed Watching",
    "REPEATING": "Rewatching",
    "PAUSED": "Paused",
    "PLANNING": "Plan to Watch",
    "DROPPED": "Dropped",
}

_ANILIST_MEDIA_LIST_QUERY = """
query ($userId: Int!, $statuses: [MediaListStatus!]!, $chunk: Int!, $perChunk: Int!) {
  MediaListCollection(
    userId: $userId,
    type: ANIME,
    status_in: $statuses,
    chunk: $chunk,
    perChunk: $perChunk
  ) {
    hasNextChunk
    lists {
      name
      isCustomList
      status
      entries {
        id
        status
        progress
        media {
          id
          episodes
          title {
            romaji
            english
            native
            userPreferred
          }
          synonyms
        }
      }
    }
  }
}
"""

_ANILIST_MEDIA_LIST_QUERY_WITH_RELATIONS = """
query ($userId: Int!, $statuses: [MediaListStatus!]!, $chunk: Int!, $perChunk: Int!) {
  MediaListCollection(
    userId: $userId,
    type: ANIME,
    status_in: $statuses,
    chunk: $chunk,
    perChunk: $perChunk
  ) {
    hasNextChunk
    lists {
      name
      isCustomList
      status
      entries {
        id
        status
        progress
        media {
          id
          episodes
          title {
            romaji
            english
            native
            userPreferred
          }
          synonyms
          relations {
            edges {
              relationType
              node {
                id
                type
                title {
                  romaji
                  english
                }
              }
            }
          }
        }
      }
    }
  }
}
"""


def _normalize_anilist_statuses(statuses=None):
    """Normalize configured AniList MediaListStatus values into a deduplicated tuple."""
    raw = ANILIST_STATUSES if statuses is None else statuses
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",")]
    else:
        try:
            items = list(raw)
        except TypeError:
            items = [raw]
    valid_set = set(_VALID_ANILIST_STATUSES)
    cleaned = []
    seen = set()
    for item in items:
        s = str(item or "").strip().upper()
        if s in valid_set and s not in seen:
            seen.add(s)
            cleaned.append(s)
    return tuple(cleaned) if cleaned else ("CURRENT", "COMPLETED", "PLANNING")


def _format_statuses_label(statuses):
    """Return a human-readable label for a sequence of AniList statuses."""
    norm = _normalize_anilist_statuses(statuses)
    return " + ".join(_STATUS_DISPLAY_NAMES.get(s, s) for s in norm)


def _resolve_data_dir():
    """Return a writable directory for AniList auth/cache files (plugin dir, fallback to home)."""
    candidates = []
    if '__file__' in globals():
        candidates.append(os.path.dirname(os.path.abspath(__file__)))
    candidates.append(os.getcwd())
    candidates.append(os.path.expanduser('~'))

    for path in candidates:
        if not path:
            continue
        try:
            if os.path.isdir(path) and os.access(path, os.W_OK):
                return path
        except Exception:
            continue
    return os.path.expanduser('~')


def _find_data_file(filename):
    """Find an existing data file in plugin dir, cwd, or home dir; otherwise return writable default."""
    candidates = []
    if '__file__' in globals():
        candidates.append(os.path.dirname(os.path.abspath(__file__)))
    candidates.append(os.getcwd())
    candidates.append(os.path.expanduser('~'))

    seen_dirs = set()
    for d in candidates:
        if not d or d in seen_dirs:
            continue
        seen_dirs.add(d)
        fp = os.path.join(d, filename)
        if os.path.isfile(fp):
            return fp
    return os.path.join(_resolve_data_dir(), filename)


def _atomic_write_json(filepath, payload, restrict_perms=False):
    """Write JSON atomically to disk, optionally restricting POSIX permissions to 0600."""
    parent = os.path.dirname(os.path.abspath(filepath))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    tmp_path = filepath + ".tmp.{0}".format(os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    if restrict_perms and os.name == "posix":
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
    os.replace(tmp_path, filepath)
    if restrict_perms and os.name == "posix":
        try:
            os.chmod(filepath, 0o600)
        except OSError:
            pass


def _read_json_file(filepath):
    """Read and return parsed JSON dict, or None if missing/corrupt."""
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _dpapi_available():
    return os.name == "nt"


def _dpapi_protect(plaintext, local_machine=False):
    """Encrypt UTF-8 string using native Windows DPAPI (crypt32.dll::CryptProtectData)."""
    if os.name != "nt" or not plaintext:
        return None
    import ctypes
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]
    raw = str(plaintext).encode("utf-8")
    in_buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = DATA_BLOB(len(raw), in_buf)
    out_blob = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    flags = 0x01 | (0x04 if local_machine else 0x00)
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "nyaasi-anilist-token", None, None, None, flags, ctypes.byref(out_blob)):
        return None
    try:
        enc = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return base64.b64encode(enc).decode("ascii")
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(b64_cipher):
    """Decrypt base64 DPAPI blob using native Windows crypt32.dll::CryptUnprotectData."""
    if os.name != "nt" or not b64_cipher:
        return None
    import ctypes
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]
    raw = base64.b64decode(str(b64_cipher).encode("ascii"))
    in_buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = DATA_BLOB(len(raw), in_buf)
    out_blob = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)):
        return None
    try:
        dec = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return dec.decode("utf-8")
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _save_auth_payload(auth_path, payload):
    """Persist AniList auth JSON, encrypting access_token via Windows DPAPI when enabled."""
    to_save = dict(payload or {})
    tok = to_save.get("access_token")
    if tok and ANILIST_ENCRYPT_TOKEN_DPAPI and _dpapi_available():
        enc = _dpapi_protect(tok, local_machine=True)
        if enc:
            to_save.pop("access_token", None)
            to_save["access_token_dpapi"] = enc
            to_save["dpapi_protected"] = True
    _atomic_write_json(auth_path, to_save, restrict_perms=True)


def _load_auth_payload(auth_path):
    """Load AniList auth JSON, transparently decrypting Windows DPAPI-protected tokens."""
    data = _read_json_file(auth_path)
    if not data:
        return None
    if data.get("access_token_dpapi") and not data.get("access_token"):
        dec = _dpapi_unprotect(data["access_token_dpapi"])
        if dec:
            data = dict(data)
            data["access_token"] = dec
    return data


@contextlib.contextmanager
def _cross_process_lock(lock_path, timeout_sec=10.0):
    """Lightweight cross-process file lock (msvcrt on Windows, fcntl on POSIX)."""
    if not ANILIST_CACHE_LOCK:
        yield
        return
    fh = None
    locked = False
    try:
        parent = os.path.dirname(os.path.abspath(lock_path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        fh = open(lock_path, "a+b")
        deadline = time.time() + float(timeout_sec)
        while time.time() < deadline:
            try:
                if os.name == "nt":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                time.sleep(0.05)
        yield
    finally:
        if fh is not None:
            if locked:
                try:
                    if os.name == "nt":
                        import msvcrt
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            try:
                fh.close()
            except OSError:
                pass


_load_external_config()


def parse_anilist_flag(text):
    """Detect and strip standalone '-al' flag tokens from the search query.

    Returns (clean_query, anilist_enabled).
    """
    if not _AL_RE.search(text):
        return text, False
    clean = _AL_RE.sub(" ", text)
    clean = " ".join(clean.split())
    return clean, True


class AniListAPIError(RuntimeError):
    """Raised when an AniList API or OAuth2 request fails."""


def _anilist_graphql(query, variables=None, access_token=None, timeout=ANILIST_API_TIMEOUT):
    """Execute a POST request against the AniList GraphQL API using Python stdlib."""
    body = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": _ANILIST_USER_AGENT,
    }
    if access_token:
        headers["Authorization"] = "Bearer " + access_token.strip()

    for attempt in range(1, 4):
        req = urllib.request.Request(
            _ANILIST_GRAPHQL_URL,
            data=body,
            headers=headers,
            method="POST",
        )
        t_req = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            elapsed = time.time() - t_req
            logger.debug("AniList GraphQL POST succeeded in %.2fs (attempt %d/3, %d bytes).", elapsed, attempt, len(raw))
            parsed = json.loads(raw)
            if parsed.get("errors"):
                msgs = [str(e.get("message", e)) for e in parsed["errors"]]
                logger.error("AniList GraphQL returned errors: %s", "; ".join(msgs))
                raise AniListAPIError("AniList GraphQL error: " + "; ".join(msgs))
            return parsed.get("data") or {}
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            if exc.code == 429 and attempt < 3:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    wait_s = min(60.0, max(1.0, float(retry_after)))
                except (TypeError, ValueError):
                    wait_s = 2.0 * attempt
                logger.warning("AniList rate-limited (HTTP 429); retrying in %.1fs.", wait_s)
                time.sleep(wait_s)
                continue
            raise AniListAPIError("AniList HTTP {0}: {1}".format(exc.code, err_body or exc.reason))
        except urllib.error.URLError as exc:
            if attempt < 3:
                wait_s = 1.0 * attempt
                logger.warning("AniList network error (%s); retrying in %.1fs (attempt %d/3).", exc.reason, wait_s, attempt)
                time.sleep(wait_s)
                continue
            logger.error("AniList network error after 3 attempts: %s", exc.reason)
            raise AniListAPIError("AniList network error: {0}".format(exc.reason))
        except Exception as exc:
            if isinstance(exc, AniListAPIError):
                raise
            raise AniListAPIError("AniList request failed: {0}".format(exc))
    raise AniListAPIError("AniList GraphQL request exhausted retries.")


def fetch_anilist_viewer(access_token, timeout=ANILIST_API_TIMEOUT):
    """Fetch the authenticated AniList user's id and name."""
    data = _anilist_graphql(_ANILIST_VIEWER_QUERY, access_token=access_token, timeout=timeout)
    viewer = data.get("Viewer")
    if not viewer or not viewer.get("id"):
        raise AniListAPIError("Could not resolve authenticated AniList Viewer profile.")
    return {"id": int(viewer["id"]), "name": str(viewer.get("name") or "")}


def _collect_media_titles(media):
    """Extract ALL anime titles exposed by the AniList API for a Media object.

    Captures:
      - title.romaji
      - title.english
      - title.native
      - title.userPreferred
      - synonyms (every entry)
    """
    title_obj = media.get("title") or {}
    raw_candidates = [
        title_obj.get("romaji"),
        title_obj.get("english"),
        title_obj.get("native"),
        title_obj.get("userPreferred"),
    ]
    synonyms = media.get("synonyms") or []
    if isinstance(synonyms, list):
        raw_candidates.extend(synonyms)

    unique_titles = []
    seen_exact = set()
    for candidate in raw_candidates:
        if not isinstance(candidate, str):
            continue
        cleaned = candidate.strip()
        if cleaned and cleaned not in seen_exact:
            seen_exact.add(cleaned)
            unique_titles.append(cleaned)

    rel_edges = ((media.get("relations") or {}).get("edges") or [])
    relations = []
    for edge in rel_edges:
        rtype = edge.get("relationType")
        node = edge.get("node") or {}
        if rtype in ("PREQUEL", "SEQUEL", "SIDE_STORY", "ALTERNATIVE") and node.get("type", "ANIME") == "ANIME":
            nt = node.get("title") or {}
            relations.append({
                "type": rtype,
                "id": node.get("id"),
                "romaji": (nt.get("romaji") or "").strip() or None,
                "english": (nt.get("english") or "").strip() or None,
            })

    return {
        "id": media.get("id"),
        "episodes": media.get("episodes"),
        "romaji": (title_obj.get("romaji") or "").strip() or None,
        "english": (title_obj.get("english") or "").strip() or None,
        "native": (title_obj.get("native") or "").strip() or None,
        "userPreferred": (title_obj.get("userPreferred") or "").strip() or None,
        "synonyms": [s.strip() for s in synonyms if isinstance(s, str) and s.strip()],
        "relations": relations,
        "all_titles": unique_titles,
    }


def fetch_anilist_anime_lists(access_token, user_id=None, username=None, statuses=None, timeout=ANILIST_API_TIMEOUT):
    """Extract all anime across the configured AniList categories (default: CURRENT + COMPLETED + PLANNING) and all API titles."""
    allowed_statuses = _normalize_anilist_statuses(statuses)
    allowed_set = set(allowed_statuses)

    if not user_id:
        viewer = fetch_anilist_viewer(access_token, timeout=timeout)
        user_id = viewer["id"]
        username = viewer["name"]

    anime_by_id = {}
    chunk = 1
    per_chunk = 500

    while True:
        t_chunk = time.time()
        gql_doc = _ANILIST_MEDIA_LIST_QUERY_WITH_RELATIONS if ANILIST_FETCH_RELATIONS else _ANILIST_MEDIA_LIST_QUERY
        try:
            data = _anilist_graphql(
                gql_doc,
                variables={
                    "userId": int(user_id),
                    "statuses": list(allowed_statuses),
                    "chunk": chunk,
                    "perChunk": per_chunk,
                },
                access_token=access_token,
                timeout=timeout,
            )
        except AniListAPIError:
            if gql_doc is _ANILIST_MEDIA_LIST_QUERY_WITH_RELATIONS:
                data = _anilist_graphql(
                    _ANILIST_MEDIA_LIST_QUERY,
                    variables={
                        "userId": int(user_id),
                        "statuses": list(allowed_statuses),
                        "chunk": chunk,
                        "perChunk": per_chunk,
                    },
                    access_token=access_token,
                    timeout=timeout,
                )
            else:
                raise
        collection = data.get("MediaListCollection") or {}
        lists = collection.get("lists") or []
        chunk_entries = sum(len(lst.get("entries") or []) for lst in lists)
        logger.debug(
            "AniList MediaListCollection chunk %d fetched in %.2fs (%d entries across %d lists, hasNextChunk=%s).",
            chunk, time.time() - t_chunk, chunk_entries, len(lists), bool(collection.get("hasNextChunk")),
        )
        for lst in lists:
            list_status = lst.get("status")
            entries = lst.get("entries") or []
            for entry in entries:
                entry_status = entry.get("status") or list_status
                if entry_status and entry_status not in allowed_set:
                    continue
                media = entry.get("media")
                if not media or not media.get("id"):
                    continue
                mid = int(media["id"])
                if mid not in anime_by_id:
                    info = _collect_media_titles(media)
                    info["status"] = entry_status or ""
                    info["progress"] = int(entry.get("progress") or 0)
                    anime_by_id[mid] = info

        if not collection.get("hasNextChunk"):
            break
        chunk += 1

    anime_list = list(anime_by_id.values())
    status_counts = {s: 0 for s in allowed_statuses}
    for item in anime_list:
        st = item.get("status")
        if st in status_counts:
            status_counts[st] += 1

    all_titles = []
    seen_titles = set()
    for item in anime_list:
        for t in item["all_titles"]:
            if t not in seen_titles:
                seen_titles.add(t)
                all_titles.append(t)

    return {
        "fetched_at": int(time.time()),
        "user_id": int(user_id),
        "username": username or "",
        "statuses": list(allowed_statuses),
        "status_counts": status_counts,
        "anime_count": len(anime_list),
        "title_count": len(all_titles),
        "anime": anime_list,
        "all_titles": all_titles,
    }


def fetch_anilist_currently_watching(access_token, user_id=None, username=None, timeout=ANILIST_API_TIMEOUT):
    """Backward-compatible alias for fetch_anilist_anime_lists using configured ANILIST_STATUSES."""
    return fetch_anilist_anime_lists(
        access_token,
        user_id=user_id,
        username=username,
        statuses=ANILIST_STATUSES,
        timeout=timeout,
    )


def _exchange_auth_code(client_id, client_secret, redirect_uri, code, timeout=ANILIST_API_TIMEOUT):
    """Exchange an OAuth2 authorization code for an AniList access token."""
    payload = json.dumps({
        "grant_type": "authorization_code",
        "client_id": str(client_id),
        "client_secret": str(client_secret),
        "redirect_uri": redirect_uri,
        "code": code,
    }).encode("utf-8")
    req = urllib.request.Request(
        _ANILIST_TOKEN_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": _ANILIST_USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise AniListAPIError("Token exchange failed (HTTP {0}): {1}".format(exc.code, err_body or exc.reason))
    if not data.get("access_token"):
        raise AniListAPIError("Token exchange response missing access_token.")
    return data


_OAUTH_CALLBACK_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AniList Authorization &mdash; Nyaa.si qBittorrent Plugin</title>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
         background: #0b1622; color: #edf1f5; display: flex; align-items: center;
         justify-content: center; min-height: 100vh; margin: 0; }
  .card { background: #151f2e; border-radius: 10px; padding: 28px 34px; max-width: 480px;
          box-shadow: 0 12px 32px rgba(0,0,0,0.4); text-align: center; }
  h1 { margin: 0 0 10px; font-size: 20px; color: #3db4f2; }
  p { margin: 8px 0; font-size: 14px; color: #9fadbd; line-height: 1.5; }
  .ok { color: #68d639; font-weight: 600; }
  .err { color: #e85d75; font-weight: 600; }
</style>
</head>
<body>
<div class="card">
  <h1>Nyaa.si qBittorrent Plugin</h1>
  <p id="status">Completing AniList authorization&hellip;</p>
</div>
<script>
(function () {
  var statusEl = document.getElementById("status");
  var hash = window.location.hash ? window.location.hash.substring(1) : "";
  var params = new URLSearchParams(hash);
  var token = params.get("access_token");
  var expiresIn = params.get("expires_in");
  var err = params.get("error") || new URLSearchParams(window.location.search).get("error");
  var errDesc = params.get("error_description") || new URLSearchParams(window.location.search).get("error_description");

  if (token) {
    fetch("/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        access_token: token,
        expires_in: expiresIn ? parseInt(expiresIn, 10) : null
      })
    }).then(function (r) {
      if (!r.ok) throw new Error("Local server returned " + r.status);
      statusEl.className = "ok";
      statusEl.textContent = "AniList authorization complete! You can close this tab.";
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", "/callback");
      }
    }).catch(function (e) {
      statusEl.className = "err";
      statusEl.textContent = "Failed to hand off token to local script: " + e.message;
    });
  } else {
    var msg = err ? (err + (errDesc ? ": " + errDesc : "")) : "No access token found in redirect URL.";
    fetch("/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ error: msg })
    }).catch(function () {});
    statusEl.className = "err";
    statusEl.textContent = "Authorization failed: " + msg;
  }
})();
</script>
</body>
</html>
"""

_OAUTH_STATIC_RESULT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AniList Authorization &mdash; Nyaa.si qBittorrent Plugin</title>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
         background: #0b1622; color: #edf1f5; display: flex; align-items: center;
         justify-content: center; min-height: 100vh; margin: 0; }
  .card { background: #151f2e; border-radius: 10px; padding: 28px 34px; max-width: 480px;
          box-shadow: 0 12px 32px rgba(0,0,0,0.4); text-align: center; }
  h1 { margin: 0 0 10px; font-size: 20px; color: #3db4f2; }
  p { margin: 8px 0; font-size: 14px; line-height: 1.5; color: %s; font-weight: 600; }
</style>
</head>
<body>
<div class="card">
  <h1>Nyaa.si qBittorrent Plugin</h1>
  <p>%s</p>
</div>
</body>
</html>
"""


class _ReusableHTTPServer(http.server.HTTPServer):
    allow_reuse_address = True


def authorize_anilist(client_id, client_secret="", port=ANILIST_REDIRECT_PORT, timeout=ANILIST_OAUTH_TIMEOUT, open_browser=True):
    """Run an automatic local loopback OAuth2 flow with AniList and return the token payload."""
    client_id = str(client_id).strip()
    client_secret = str(client_secret or "").strip()
    if not client_id:
        raise AniListAPIError("ANILIST_CLIENT_ID is required for OAuth2 authorization.")

    redirect_uri = "http://127.0.0.1:{0}/callback".format(int(port))
    use_code_grant = bool(client_secret)
    oauth_state = secrets.token_urlsafe(24)
    result_box = {}
    done_event = threading.Event()

    class OAuthCallbackHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            logger.trace("OAuth loopback server: " + format, *args)

        def _send_html(self, html_str, code=200):
            raw = html_str.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_json(self, obj, code=200):
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path not in ("/callback", "/"):
                self.send_error(404, "Not Found")
                return

            qs = urllib.parse.parse_qs(parsed.query)
            if use_code_grant:
                if "code" in qs and qs["code"]:
                    try:
                        tok_data = _exchange_auth_code(
                            client_id, client_secret, redirect_uri, qs["code"][0]
                        )
                        result_box["access_token"] = tok_data["access_token"]
                        result_box["expires_in"] = tok_data.get("expires_in")
                        self._send_html(_OAUTH_STATIC_RESULT_HTML % (
                            "#68d639",
                            "AniList authorization complete! You can close this tab."
                        ))
                    except Exception as exc:
                        result_box["error"] = str(exc)
                        self._send_html(_OAUTH_STATIC_RESULT_HTML % (
                            "#e85d75",
                            "Authorization failed: " + str(exc)
                        ), code=500)
                    finally:
                        done_event.set()
                elif "error" in qs:
                    err_msg = qs["error"][0]
                    if "error_description" in qs and qs["error_description"]:
                        err_msg += ": " + qs["error_description"][0]
                    result_box["error"] = err_msg
                    self._send_html(_OAUTH_STATIC_RESULT_HTML % (
                        "#e85d75",
                        "Authorization denied: " + err_msg
                    ), code=400)
                    done_event.set()
                else:
                    self._send_html(_OAUTH_CALLBACK_HTML)
            else:
                # Implicit grant returns access_token in the URL #fragment, which JS posts to /token.
                self._send_html(_OAUTH_CALLBACK_HTML)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/token":
                self.send_error(404, "Not Found")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            raw = self.rfile.read(max(0, length)).decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw else {}
            except ValueError:
                payload = {}

            if payload.get("access_token"):
                result_box["access_token"] = str(payload["access_token"]).strip()
                result_box["expires_in"] = payload.get("expires_in")
                self._send_json({"ok": True})
            else:
                result_box["error"] = str(payload.get("error") or "Missing access_token in callback.")
                self._send_json({"ok": False, "error": result_box["error"]}, code=400)
            done_event.set()

    server = _ReusableHTTPServer(("127.0.0.1", int(port)), OAuthCallbackHandler)
    server.timeout = 0.5

    def _serve():
        while not done_event.is_set():
            server.handle_request()

    srv_thread = threading.Thread(target=_serve, daemon=True)
    srv_thread.start()

    try:
        if use_code_grant:
            query_str = urllib.parse.urlencode({
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "state": oauth_state,
            })
        else:
            query_str = urllib.parse.urlencode({
                "client_id": client_id,
                "response_type": "token",
                "state": oauth_state,
            })
        auth_url = _ANILIST_AUTH_URL + "?" + query_str
        print("[AniList] Listening on {0}".format(redirect_uri))
        print("[AniList] Opening browser for authorization:\n  {0}".format(auth_url))
        if open_browser:
            try:
                webbrowser.open(auth_url, new=2)
            except Exception as exc:
                print("[AniList] Could not auto-open browser ({0}). Please open the URL above manually.".format(exc))

        if not done_event.wait(timeout=timeout):
            raise AniListAPIError("Timed out waiting for AniList browser authorization ({0}s).".format(timeout))
    finally:
        done_event.set()
        try:
            server.server_close()
        except Exception:
            pass

    if "error" in result_box:
        raise AniListAPIError("AniList authorization failed: " + result_box["error"])

    access_token = result_box.get("access_token")
    if not access_token:
        raise AniListAPIError("AniList authorization did not return an access token.")

    now = int(time.time())
    expires_in = result_box.get("expires_in")
    try:
        expires_at = now + int(expires_in) if expires_in else now + 31536000
    except (TypeError, ValueError):
        expires_at = now + 31536000

    return {
        "access_token": access_token,
        "expires_at": expires_at,
        "authorized_at": now,
        "client_id": client_id,
    }


_LAST_ANILIST_LOAD_STATUS = {"state": "ok", "message": "", "cache_age_sec": 0}


def _load_anilist_titles_for_search():
    """Load AniList titles for configured categories (default: CURRENT + COMPLETED) for a '-al' search.

    Refreshes live from AniList if the cache is missing, older than ANILIST_CACHE_TTL,
    or does not match the currently configured ANILIST_STATUSES, and falls back gracefully
    to the cached titles if the API is temporarily unreachable.
    """
    auth_path = _find_data_file(ANILIST_AUTH_FILENAME)
    cache_path = _find_data_file(ANILIST_CACHE_FILENAME)
    target_statuses = _normalize_anilist_statuses(ANILIST_STATUSES)

    auth = _load_auth_payload(auth_path)
    cache = _read_json_file(cache_path)

    cached_statuses = (
        _normalize_anilist_statuses(cache.get("statuses"))
        if (cache is not None and cache.get("statuses"))
        else ()
    )
    statuses_match = sorted(cached_statuses) == sorted(target_statuses)

    now = time.time()
    cache_fresh = (
        cache is not None
        and isinstance(cache.get("all_titles"), list)
        and statuses_match
        and ANILIST_CACHE_TTL > 0
        and (now - float(cache.get("fetched_at", 0))) < float(ANILIST_CACHE_TTL)
    )
    _LAST_ANILIST_LOAD_STATUS.update({"state": "ok", "message": "", "cache_age_sec": 0})
    if cache_fresh:
        logger.debug(
            "AniList cache HIT [%s] (%d anime, %d titles, age %.0fs / TTL %ds).",
            ", ".join(target_statuses),
            cache.get("anime_count", 0),
            len(cache["all_titles"]),
            now - float(cache.get("fetched_at", 0)),
            ANILIST_CACHE_TTL,
        )
        return cache

    if cache is None:
        miss_reason = "cache file missing"
    elif not statuses_match:
        miss_reason = "configured statuses changed ({0} -> {1})".format(
            ",".join(cached_statuses) or "none", ",".join(target_statuses)
        )
    elif ANILIST_CACHE_TTL <= 0:
        miss_reason = "ANILIST_CACHE_TTL=0"
    else:
        miss_reason = "cache expired (age %.0fs >= TTL %ds)" % (
            now - float(cache.get("fetched_at", 0)), ANILIST_CACHE_TTL
        )
    logger.debug("AniList cache MISS (%s); refreshing live from AniList GraphQL API.", miss_reason)

    # Stale-While-Revalidate (SWR): return expired cache immediately and refresh asynchronously
    if (
        ANILIST_SWR_CACHE
        and cache is not None
        and isinstance(cache.get("all_titles"), list)
        and statuses_match
        and auth
        and auth.get("access_token")
    ):
        def _bg_swr_refresh():
            try:
                with _cross_process_lock(cache_path + ".lock"):
                    fresh_bg = fetch_anilist_anime_lists(
                        auth["access_token"],
                        user_id=auth.get("user_id"),
                        username=auth.get("username"),
                        statuses=target_statuses,
                        timeout=ANILIST_API_TIMEOUT,
                    )
                    _atomic_write_json(cache_path, fresh_bg, restrict_perms=False)
                    logger.info("AniList SWR background refresh complete (%d anime).", fresh_bg.get("anime_count", 0))
            except Exception as bg_exc:
                logger.warning("AniList SWR background refresh failed: %s", bg_exc)

        threading.Thread(target=_bg_swr_refresh, daemon=True).start()
        _LAST_ANILIST_LOAD_STATUS.update({
            "state": "swr_revalidating",
            "message": "Using cached AniList while refreshing in background",
            "cache_age_sec": int(now - float(cache.get("fetched_at", now))),
        })
        return cache

    if auth and auth.get("access_token"):
        t_al = time.time()
        try:
            fresh = fetch_anilist_anime_lists(
                auth["access_token"],
                user_id=auth.get("user_id"),
                username=auth.get("username"),
                statuses=target_statuses,
                timeout=ANILIST_API_TIMEOUT,
            )
            al_elapsed = time.time() - t_al
            try:
                with _cross_process_lock(cache_path + ".lock"):
                    _atomic_write_json(cache_path, fresh, restrict_perms=False)
            except Exception as exc:
                logger.warning("Could not persist AniList cache: %s", exc)
            counts_str = ", ".join(
                "{0}={1}".format(s, fresh.get("status_counts", {}).get(s, 0))
                for s in target_statuses
            )
            logger.info(
                "Refreshed AniList [%s] lists for '%s' in %.2fs: %d anime (%s), %d titles.",
                ", ".join(target_statuses),
                fresh.get("username") or auth.get("user_id"),
                al_elapsed,
                fresh["anime_count"],
                counts_str,
                fresh["title_count"],
            )
            return fresh
        except Exception as exc:
            _LAST_ANILIST_LOAD_STATUS.update({"state": "api_error", "message": str(exc), "cache_age_sec": int(now - float((cache or {}).get("fetched_at", now)))})
            logger.warning("AniList live refresh failed after %.2fs (%s); checking local cache fallback.", time.time() - t_al, exc)

    if cache and isinstance(cache.get("all_titles"), list):
        if _LAST_ANILIST_LOAD_STATUS.get("state") == "api_error":
            _LAST_ANILIST_LOAD_STATUS["state"] = "stale_fallback"
        logger.info(
            "Using cached AniList list (%d titles).",
            len(cache["all_titles"]),
        )
        return cache

    if _LAST_ANILIST_LOAD_STATUS.get("state") != "api_error":
        _LAST_ANILIST_LOAD_STATUS.update({"state": "missing_auth_or_cache", "message": "No AniList authorization or cached title list found."})
    logger.warning(
        "AniList '-al' filter requested, but no authorization or cached list was found. "
        "Run 'python nyaasi.py' once to authorize your AniList account."
    )
    return {}


# --- Torrent Title Matching Engine (Exact + Romaji Equivalence + Configurable Fuzzy %) ---

_CJK_RE = re.compile(r'[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]')
_FILE_EXT_RE = re.compile(r'\.(?:mkv|mp4|avi|webm|mov|ts|m4v|srt|ass|ssa|flac|zip|7z|rar)$', re.IGNORECASE)
_LEAD_BRACKET_RE = re.compile(r'^(?:\[[^\]]*\]|\([^)]*\))\s*')
_CRC_BRACKET_RE = re.compile(r'[\[(][0-9a-fA-F]{8}[\])]')
_TECH_BRACKET_RE = re.compile(
    r'[\[(][^\]\)]*(?:\b(?:1080p|720p|480p|2160p|4k|web-?dl|webrip|bdrip|bluray|blu-ray|'
    r'hevc|x264|x265|h\.?264|h\.?265|av1|avc|10-?bit|8-?bit|aac|flac|opus|eac3|ac3|ddp|'
    r'multi-?sub|multiple\s+subtitle|dual[- ]?audio|sub|subs|raw|batch|cr|amzn|nf|b-global|'
    r'eng|jpn|por-br|spa|fre|ger|ita|rus|ara)\b)[^\]\)]*[\])]',
    re.IGNORECASE,
)
_PAREN_SEGMENT_RE = re.compile(r'\(([^()]{3,})\)')
_EP_SPLIT_RE = re.compile(
    r'(?:\s+-\s+\d+(?:\.\d+)?(?:v\d+)?(?:\s|$|\(|\[)|'
    r'\s+s\d{1,2}e\d{1,3}(?:v\d+)?(?:\s|$|\(|\[)|'
    r'\s+(?:ep|episode)\s*\d+(?:\s|$|\(|\[)|'
    r'\s+\b(?:1080p|720p|480p|2160p|4k|web-?dl|webrip|bdrip|bluray)\b)',
    re.IGNORECASE,
)
_SEASON_TAIL_RE = re.compile(
    r'^(?P<base>.+?)\s+(?:(?P<ord>\d+)(?:st|nd|rd|th)\s+season|season\s+(?P<snum>\d+)|s0?(?P<sshort>\d+)|(?P<roman>ii|iii|iv|v))$'
)
_PART_TAIL_RE = re.compile(r'^(?P<base>.+?)\s+(?:part|cour)\s+\d+$')
_ROMAN_TO_INT = {"ii": 2, "iii": 3, "iv": 4, "v": 5}
_INT_TO_ROMAN = {2: "ii", 3: "iii", 4: "iv", 5: "v"}


def _strip_diacritics(text):
    """Strip combining accent/macron marks from Latin letters while keeping CJK intact."""
    if _CJK_RE.search(text):
        out = []
        for ch in text:
            if ord(ch) < 0x3000:
                decomp = unicodedata.normalize("NFKD", ch)
                out.append("".join(c for c in decomp if not unicodedata.combining(c)))
            else:
                out.append(ch)
        return "".join(out)
    decomp = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomp if not unicodedata.combining(c))


def _normalize_title_text(text):
    """Normalize a title or torrent name for reliable cross-format matching."""
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", str(text))
    s = _strip_diacritics(s)
    s = s.replace("\u00d7", " x ").replace("\u2715", " x ").replace("\u2716", " x ")
    s = re.sub(r"['\u2019`]", "", s)
    s = re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)
    return " ".join(s.lower().split())


def _romaji_canonical(norm_text):
    """Canonicalize common Japanese romaji spelling/particle differences.

    Maps e.g. 'wo' <-> 'o', 'ou'/'oo' <-> 'o', 'uu' <-> 'u', 'shi' <-> 'si',
    'chi' <-> 'ti', 'tsu' <-> 'tu', 'fu' <-> 'hu', 'ji' <-> 'zi'.
    """
    if not norm_text or _CJK_RE.search(norm_text):
        return norm_text
    tokens = []
    for tok in norm_text.split():
        if tok == "wo":
            tokens.append("o")
            continue
        t = tok
        t = t.replace("ou", "o").replace("oo", "o").replace("uu", "u")
        t = t.replace("shi", "si").replace("chi", "ti").replace("tsu", "tu")
        t = t.replace("fu", "hu").replace("ji", "zi")
        t = re.sub(r"n([bmp])", r"m\1", t)
        tokens.append(t)
    return " ".join(tokens)


def _has_cjk(text):
    return bool(_CJK_RE.search(text))


def _expand_title_variants(raw_title):
    """Generate normalized exact, Roman-numeral, and season-equivalent variants (longest first)."""
    norm = _normalize_title_text(raw_title)
    if not norm:
        return []

    variants = {norm}

    # Handle season designators: "2nd season" / "season 2" / "s2" / "ii" <-> all equivalents
    m = _SEASON_TAIL_RE.match(norm)
    if m:
        base = m.group("base").strip()
        roman = m.group("roman")
        if roman:
            n = _ROMAN_TO_INT.get(roman)
        else:
            num_str = m.group("ord") or m.group("snum") or m.group("sshort")
            try:
                n = int(num_str)
            except (TypeError, ValueError):
                n = None
        if base and n and n >= 1:
            suffix = "st" if n == 1 else ("nd" if n == 2 else ("rd" if n == 3 else "th"))
            variants.add("{0} season {1}".format(base, n))
            variants.add("{0} {1}{2} season".format(base, n, suffix))
            variants.add("{0} s{1}".format(base, n))
            variants.add("{0} s{1:02d}".format(base, n))
            variants.add("{0} {1}".format(base, n))
            if n in _INT_TO_ROMAN:
                variants.add("{0} {1}".format(base, _INT_TO_ROMAN[n]))
            # Continuous-numbered releases often omit "2nd Season" (only allow for distinctive bases)
            if (len(base.split()) >= 2 and len(base) >= 5) or len(base) >= 8:
                variants.add(base)

    pm = _PART_TAIL_RE.match(norm)
    if pm:
        base = pm.group("base").strip()
        if (len(base.split()) >= 2 and len(base) >= 5) or len(base) >= 8:
            variants.add(base)

    # Order longest/exact original first so full titles match before shortened base forms
    ordered = sorted((v for v in variants if v), key=lambda x: (x != norm, -len(x), x))
    return ordered


def _extract_torrent_surfaces(torrent_name):
    """Return (core_head_norm, core_norm, full_norm, candidate_segments) for a Nyaa.si torrent name."""
    s = _FILE_EXT_RE.sub("", str(torrent_name or "").strip())
    # Strip CRC32 hashes like [A1B2C3D4] from all surfaces so hex hashes never false-match
    s_no_crc = _CRC_BRACKET_RE.sub(" ", s)

    # Strip leading [ReleaseGroup] / (ReleaseGroup) tags
    s_no_lead = s_no_crc
    while True:
        updated = _LEAD_BRACKET_RE.sub("", s_no_lead, count=1)
        if updated == s_no_lead:
            break
        s_no_lead = updated

    # Full surface keeps parenthesized alternate titles while removing leading group and CRC
    full_norm = _normalize_title_text(s_no_lead)

    # Core surface removes technical tags like [1080p], [Multiple Subtitle], (Web 1080p)
    core_raw = _TECH_BRACKET_RE.sub(" ", s_no_lead)
    core_norm = _normalize_title_text(core_raw)

    # Head surface stops before episode / SxxExx / resolution tokens
    ep_m = _EP_SPLIT_RE.search(core_raw)
    head_raw = core_raw[:ep_m.start()] if ep_m else core_raw
    core_head_norm = _normalize_title_text(head_raw) or core_norm

    # Build clean title segments for percentage similarity matching (main head, dual-title splits, paren alt titles)
    segments = []
    seen_seg = set()

    def _add_seg(val):
        if val and val not in seen_seg:
            seen_seg.add(val)
            segments.append(val)

    _add_seg(core_head_norm)
    for part in re.split(r'\s*(?:/|\|)\s*', head_raw):
        _add_seg(_normalize_title_text(part))
    for pm in _PAREN_SEGMENT_RE.finditer(core_raw):
        _add_seg(_normalize_title_text(pm.group(1)))

    return core_head_norm, core_norm, full_norm, segments


def _fuzzy_similarity_pct(target, candidate, min_ratio):
    """Return whole-segment similarity percentage (0..100) between target and candidate.

    Compares the full normalized segment rather than sliding sub-windows so trailing
    arc/season subtitles (e.g. 'Steel Ball Run', '3rd Season') are never silently
    truncated into false-positive matches against earlier seasons.
    """
    if not target or not candidate:
        return 0.0
    if target == candidate:
        return 100.0

    t_len, c_len = len(target), len(candidate)
    if min(t_len, c_len) / float(max(t_len, c_len)) < min_ratio:
        return 0.0
    sm = difflib.SequenceMatcher(None, target, candidate)
    if sm.real_quick_ratio() < min_ratio or sm.quick_ratio() < min_ratio:
        return 0.0
    return sm.ratio() * 100.0


_SUBTITLE_SPLIT_RE = re.compile(r'\s*[:\uff1a]\s*|\s+[~\uff5e]\s+')
_ENTRY_SEASON_RE = re.compile(
    r'(?:\b(?P<ord>\d{1,2})(?:st|nd|rd|th)\s+season\b|'
    r'\bseason\s+(?P<snum>\d{1,2})\b|'
    r'\bs0?(?P<sshort>\d{1,2})\b|'
    r'\s+(?P<roman>ii|iii|iv|v)$)',
    re.IGNORECASE,
)
_GENERIC_SYNONYM_STOPWORDS = frozenset({
    "ova", "oad", "ona", "special", "specials", "movie", "film", "part",
    "season", "episode", "extra", "extras", "bonus", "recap", "preview",
    "tv", "the", "and", "plus", "new", "remake", "reboot", "final", "end",
})
_FRAGMENT_SYNONYM_RE = re.compile(r'^\d+\s*(?:&|\+|and)\s*', re.IGNORECASE)


_STATUS_PRIORITY = {
    "CURRENT": 6,
    "REPEATING": 5,
    "PLANNING": 4,
    "PAUSED": 3,
    "COMPLETED": 2,
    "DROPPED": 1,
    "ALIAS": 0,
}
_PART_NUM_RE = re.compile(r'\b(?:part|cour)\s+(\d{1,2})\b', re.IGNORECASE)


def _extract_part_number_from_text(text):
    """Return explicit Part/Cour integer (e.g. 2) from a title or torrent name, or None."""
    if not text:
        return None
    m = _PART_NUM_RE.search(str(text))
    if m:
        try:
            n = int(m.group(1))
            return n if n >= 1 else None
        except ValueError:
            return None
    return None


def _extract_season_number_from_torrent(torrent_name):
    """Return explicit season integer (e.g. 2, 3, 6) from torrent_name, or None if unnumbered/S01."""
    if not torrent_name:
        return None
    s = _FILE_EXT_RE.sub("", str(torrent_name))
    s = _CRC_BRACKET_RE.sub(" ", s)
    m_sxe = re.search(r'\bS0?(\d{1,2})E\d{1,3}\b', s, re.IGNORECASE)
    if m_sxe:
        n = int(m_sxe.group(1))
        return n if n >= 1 else None
    m_ord = re.search(r'\b(\d{1,2})(?:st|nd|rd|th)\s+season\b', s, re.IGNORECASE)
    if m_ord:
        return int(m_ord.group(1))
    m_snum = re.search(r'\bseason\s+(\d{1,2})\b', s, re.IGNORECASE)
    if m_snum:
        return int(m_snum.group(1))
    m_s = re.search(r'\bS0?(\d{1,2})(?:\s*[-\(\[\.]|\s|$)', s, re.IGNORECASE)
    if m_s:
        n = int(m_s.group(1))
        if 1 <= n <= 20:
            return n
    core_head, _, _, _ = _extract_torrent_surfaces(torrent_name)
    m_rom = re.search(r'\s+(ii|iii|iv|v)$', core_head)
    if m_rom:
        return _ROMAN_TO_INT.get(m_rom.group(1))
    return None


_EP_NUM_PATTERNS = (
    re.compile(r'\bS\d{1,2}E(\d{1,3})(?:v\d+)?\b', re.IGNORECASE),
    re.compile(r'\s-\s(\d{1,3})(?:\.\d+)?(?:v\d+)?(?:\s|$|\(|\[)'),
    re.compile(r'\b(?:ep|episode)\s*(\d{1,3})(?:v\d+)?\b', re.IGNORECASE),
)
_BATCH_RANGE_RE = re.compile(r'\b(?:batch|\d{1,3}\s*(?:-|~)\s*\d{1,3}|complete\s+series)\b', re.IGNORECASE)


_SEASON_PART_NUM_STRIP_RE = re.compile(r'\b(?:season|part|cour)\s+\d{1,2}\b', re.IGNORECASE)


def _extract_episode_number_from_torrent(torrent_name):
    """Extract integer episode number from a single-episode torrent name, or None for batches/movies."""
    if not torrent_name:
        return None
    s_batch_chk = _SEASON_PART_NUM_STRIP_RE.sub(" ", str(torrent_name))
    if _BATCH_RANGE_RE.search(s_batch_chk):
        return None
    s = _CRC_BRACKET_RE.sub(" ", _FILE_EXT_RE.sub("", str(torrent_name)))
    for pat in _EP_NUM_PATTERNS:
        m = pat.search(s)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                return None
    return None


def _trigrams(text):
    """Return set of 3-character n-grams for fast fuzzy candidate pre-filtering."""
    s = "  " + str(text or "") + "  "
    if len(s) < 3:
        return {s}
    return {s[i:i + 3] for i in range(len(s) - 2)}


def _extract_season_number_from_title(norm_title):
    """Return explicit season integer from a normalized AniList title, or None if Season 1/unnumbered."""
    if not norm_title:
        return None
    m = _ENTRY_SEASON_RE.search(norm_title)
    if not m:
        return None
    if m.group("roman"):
        return _ROMAN_TO_INT.get(m.group("roman").lower())
    num_str = m.group("ord") or m.group("snum") or m.group("sshort")
    try:
        n = int(num_str)
        return n if n >= 1 else None
    except (TypeError, ValueError):
        return None


def _is_valid_short_latin_term(variant):
    """Return True iff a <=3-char Latin/digit variant is a safe short title/acronym."""
    if not variant:
        return False
    compact = variant.replace(" ", "")
    if len(compact) < 2:
        return False
    if compact.isdigit():
        return False
    if variant in _GENERIC_SYNONYM_STOPWORDS:
        return False
    return True


def _is_safe_synonym(raw_synonym):
    """Deterministic quality gate for community-contributed AniList synonyms.

    Rejects pure-numeric fragments ('2', '3'), 1-char Latin tokens, comma-split
    garbage ('3 & Plus 1'), and generic single-word dictionary stopwords ('ova', 'special').
    Official romaji/english/native/userPreferred titles bypass this filter.
    """
    if not raw_synonym:
        return False
    raw_s = str(raw_synonym).strip()
    if not raw_s:
        return False
    if _FRAGMENT_SYNONYM_RE.match(raw_s):
        return False
    norm = _normalize_title_text(raw_s)
    if not norm:
        return False
    if _has_cjk(norm):
        return True
    compact = norm.replace(" ", "")
    if compact.isdigit() or len(compact) < 2:
        return False
    if norm in _GENERIC_SYNONYM_STOPWORDS:
        return False
    return True


def _extract_subtitle_prefixes(raw_title):
    """Extract a distinctive main-title prefix before a subtitle delimiter (':' / '~')."""
    if not raw_title:
        return []
    parts = _SUBTITLE_SPLIT_RE.split(str(raw_title).strip(), maxsplit=1)
    if len(parts) != 2:
        return []
    left, right = parts[0].strip(), parts[1].strip()
    if not left or not right:
        return []
    pre_norm = _normalize_title_text(left)
    if not pre_norm:
        return []
    if _has_cjk(pre_norm):
        return [pre_norm] if len(pre_norm) >= 4 else []
    compact = pre_norm.replace(" ", "")
    if compact.isdigit() or pre_norm in _GENERIC_SYNONYM_STOPWORDS:
        return []
    words = pre_norm.split()
    if (len(words) >= 2 and len(pre_norm) >= 10) or len(pre_norm) >= 12:
        return [pre_norm]
    return []


class AniListTitleMatcher(object):
    """Matches Nyaa.si torrent names against configured AniList anime titles.

    v3.2 Hardened Architecture (3-Edge-Case Defense):
      1. Missing/unofficial shorthand -> Safe distinctive colon-prefix extraction +
         user-editable ANILIST_CUSTOM_ALIASES.
      2. Multi-season franchise overlap -> Whole-segment fuzzy matching (no arc-truncating
         sliding window), franchise-aware prefix deduplication, and explicit Season N
         conflict rejection (ANILIST_STRICT_SEASON_MATCH).
      3. Dirty community synonyms -> Deterministic Synonym Quality Gate, exact-only
         <=3-char acronym matching, ANILIST_BLOCKLIST, and traceable DEBUG match logging.
    """

    def __init__(self, titles_or_cache, threshold_pct=None, romaji_equivalence=None,
                 strict_season_match=None, custom_aliases=None, blocklist=None):
        self._score_cache = {}
        self._cache_lock = threading.Lock()

        raw_thresh = ANILIST_MATCH_THRESHOLD if threshold_pct is None else threshold_pct
        try:
            self.threshold_pct = max(0.0, min(100.0, float(raw_thresh)))
        except (TypeError, ValueError):
            self.threshold_pct = 90.0
        self.min_ratio = self.threshold_pct / 100.0
        self.romaji_equivalence = (
            ANILIST_ROMAJI_EQUIVALENCE if romaji_equivalence is None else bool(romaji_equivalence)
        )
        self.strict_season_match = (
            ANILIST_STRICT_SEASON_MATCH if strict_season_match is None else bool(strict_season_match)
        )

        raw_blocklist = ANILIST_BLOCKLIST if blocklist is None else blocklist
        self._blocklist_norm = set()
        for b in (raw_blocklist or ()):
            bn = _normalize_title_text(b)
            if bn:
                self._blocklist_norm.add(bn)

        raw_aliases = ANILIST_CUSTOM_ALIASES if custom_aliases is None else custom_aliases
        alias_list = []
        if isinstance(raw_aliases, dict):
            for k, v in raw_aliases.items():
                if k:
                    alias_list.append(str(k))
                if v:
                    alias_list.append(str(v))
        elif raw_aliases:
            alias_list = [str(a) for a in raw_aliases if a]

        structured_entries = []
        self.raw_titles = []
        if isinstance(titles_or_cache, dict) and isinstance(titles_or_cache.get("anime"), list):
            for entry in titles_or_cache["anime"]:
                if not isinstance(entry, dict):
                    continue
                official = []
                for field in ("romaji", "english", "native", "userPreferred"):
                    val = entry.get(field)
                    if val and str(val).strip():
                        official.append(str(val).strip())
                syns = []
                for syn in (entry.get("synonyms") or []):
                    if _is_safe_synonym(syn):
                        syns.append(str(syn).strip())
                entry_titles = official + syns
                self.raw_titles.extend(entry_titles)
                entry_seasons = set()
                for t in official:
                    sn = _extract_season_number_from_title(_normalize_title_text(t))
                    if sn is not None:
                        entry_seasons.add(sn)
                if not entry_seasons:
                    entry_seasons.add(1)
                entry_part = None
                for t in official:
                    pn = _extract_part_number_from_text(_normalize_title_text(t))
                    if pn is not None:
                        entry_part = pn
                        break
                structured_entries.append({
                    "id": entry.get("id"),
                    "status": entry.get("status") or "",
                    "progress": int(entry.get("progress") or 0),
                    "episodes": entry.get("episodes"),
                    "relations": entry.get("relations") or [],
                    "titles": entry_titles,
                    "seasons": entry_seasons,
                    "part": entry_part,
                })
        elif isinstance(titles_or_cache, dict) and isinstance(titles_or_cache.get("all_titles"), list):
            for t in titles_or_cache["all_titles"]:
                if _is_safe_synonym(t):
                    self.raw_titles.append(str(t).strip())
                    sn = _extract_season_number_from_title(_normalize_title_text(t))
                    structured_entries.append({
                        "id": None,
                        "status": "",
                        "titles": [str(t).strip()],
                        "seasons": {sn} if sn is not None else {1},
                    })
        elif isinstance(titles_or_cache, (list, tuple, set)):
            for t in titles_or_cache:
                if _is_safe_synonym(t):
                    self.raw_titles.append(str(t).strip())
                    sn = _extract_season_number_from_title(_normalize_title_text(t))
                    structured_entries.append({
                        "id": None,
                        "status": "",
                        "titles": [str(t).strip()],
                        "seasons": {sn} if sn is not None else {1},
                    })

        for alias in alias_list:
            alias_s = alias.strip()
            if alias_s:
                self.raw_titles.append(alias_s)
                structured_entries.append({
                    "id": "custom",
                    "status": "ALIAS",
                    "titles": [alias_s],
                    "seasons": None,
                })

        self._cjk_short = {}
        self._cjk_terms = {}
        self._latin_short = {}
        self._latin_terms = {}
        self._latin_compact = {}
        self._prefix_exact = {}
        self._prefix_compact = {}
        self._prefix_romaji_exact = {}
        self._fuzzy_latin = []
        self._fuzzy_romaji = []
        self._fuzzy_romaji_map = {}
        self._fuzzy_cjk = []
        self._variant_meta = {}
        self._variant_entries = {}

        def _merge_seasons(store, key, seasons):
            if key not in store:
                store[key] = None if seasons is None else set(seasons)
            elif store[key] is None or seasons is None:
                store[key] = None
            else:
                store[key].update(seasons)

        # Count how many distinct anime entries share each extracted colon prefix
        prefix_entry_count = {}
        for ent in structured_entries:
            ent_prefixes = set()
            for raw in ent["titles"]:
                for pre in _extract_subtitle_prefixes(raw):
                    ent_prefixes.add(pre)
            for pre in ent_prefixes:
                prefix_entry_count[pre] = prefix_entry_count.get(pre, 0) + 1

        for ent in structured_entries:
            ent_seasons = ent["seasons"]
            ent_part = ent.get("part")
            ent_id_int = int(ent["id"]) if isinstance(ent.get("id"), int) else 0
            ent_rank = (_STATUS_PRIORITY.get(ent.get("status") or "", 0), ent_part or 0, ent_id_int)
            meta_tag = ""
            if ent["id"] is not None:
                meta_tag = "id={0}, {1}".format(ent["id"], ent["status"]) if ent["status"] else "id={0}".format(ent["id"])

            for raw in ent["titles"]:
                for variant in _expand_title_variants(raw):
                    if variant in self._blocklist_norm:
                        continue
                    v_season = _extract_season_number_from_title(variant)
                    eff_seasons = ent_seasons if v_season is None else ({v_season} if ent_seasons is not None else None)
                    if meta_tag:
                        if variant not in self._variant_meta:
                            self._variant_meta[variant] = meta_tag
                        self._variant_entries.setdefault(variant, []).append((eff_seasons, ent_part, ent_rank, meta_tag))

                    if _has_cjk(variant):
                        if len(variant) <= 1:
                            _merge_seasons(self._cjk_short, variant, eff_seasons)
                        else:
                            is_new = variant not in self._cjk_terms
                            _merge_seasons(self._cjk_terms, variant, eff_seasons)
                            if is_new and len(variant) >= 3:
                                self._fuzzy_cjk.append(variant)
                    else:
                        if len(variant) <= 3:
                            if _is_valid_short_latin_term(variant):
                                _merge_seasons(self._latin_short, variant, eff_seasons)
                        elif " " not in variant:
                            # Single-word Latin titles (e.g. 'Another', 'Monster', 'Orange', 'Gate')
                            # must match ONLY by exact full head/segment equality, NEVER as a loose
                            # substring inside unrelated multi-word titles like '... in Another World'.
                            is_new = variant not in self._latin_short
                            _merge_seasons(self._latin_short, variant, eff_seasons)
                            if is_new:
                                self._fuzzy_latin.append(variant)
                        else:
                            is_new = variant not in self._latin_terms
                            _merge_seasons(self._latin_terms, variant, eff_seasons)
                            if is_new:
                                self._fuzzy_latin.append(variant)
                            compact = variant.replace(" ", "")
                            if len(compact) >= 5:
                                if compact not in self._latin_compact:
                                    self._latin_compact[compact] = (variant, None if eff_seasons is None else set(eff_seasons))
                                else:
                                    old_v, old_s = self._latin_compact[compact]
                                    if old_s is not None:
                                        if eff_seasons is None:
                                            self._latin_compact[compact] = (old_v, None)
                                        else:
                                            old_s.update(eff_seasons)
                            if self.romaji_equivalence:
                                rc = _romaji_canonical(variant)
                                if rc and len(rc) >= 4 and rc not in self._fuzzy_romaji_map:
                                    self._fuzzy_romaji_map[rc] = variant
                                    self._fuzzy_romaji.append(rc)

                for pre in _extract_subtitle_prefixes(raw):
                    if pre in self._blocklist_norm or pre in self._latin_terms:
                        continue
                    if prefix_entry_count.get(pre, 0) > 1:
                        continue
                    _merge_seasons(self._prefix_exact, pre, ent_seasons)
                    if meta_tag:
                        if pre not in self._variant_meta:
                            self._variant_meta[pre] = meta_tag
                        self._variant_entries.setdefault(pre, []).append((ent_seasons, ent_part, ent_rank, meta_tag))
                    if not _has_cjk(pre):
                        pcompact = pre.replace(" ", "")
                        if len(pcompact) >= 5 and pcompact not in self._prefix_compact:
                            self._prefix_compact[pcompact] = (pre, None if ent_seasons is None else set(ent_seasons))
                        if self.romaji_equivalence:
                            prc = _romaji_canonical(pre)
                            if prc and len(prc) >= 4 and prc not in self._prefix_romaji_exact:
                                self._prefix_romaji_exact[prc] = (pre, None if ent_seasons is None else set(ent_seasons))

        self._latin_terms_list = sorted(
            [(" " + v + " ", v, s) for v, s in self._latin_terms.items()],
            key=lambda x: (-len(x[1]), x[1]),
        )
        self._cjk_terms_list = sorted(
            list(self._cjk_terms.items()),
            key=lambda x: (-len(x[0]), x[0]),
        )
        self._entry_meta_by_id = {
            str(ent["id"]): {
                "id": ent["id"],
                "status": ent.get("status") or "",
                "progress": int(ent.get("progress") or 0),
                "episodes": ent.get("episodes"),
                "relations": ent.get("relations") or [],
            }
            for ent in structured_entries if ent.get("id") is not None
        }
        self._trigram_latin = {}
        self._trigram_romaji = {}
        if ANILIST_NGRAM_PREFILTER:
            for idx_l, lv in enumerate(self._fuzzy_latin):
                for tg in _trigrams(lv):
                    self._trigram_latin.setdefault(tg, []).append(idx_l)
            for idx_r, rv in enumerate(self._fuzzy_romaji):
                for tg in _trigrams(rv):
                    self._trigram_romaji.setdefault(tg, []).append(idx_r)

    def _season_compatible(self, torrent_season, allowed_seasons):
        """Return True iff torrent_season is compatible with allowed_seasons under strict_season_match."""
        if not self.strict_season_match:
            return True
        if torrent_season is None or torrent_season <= 1:
            return True
        if allowed_seasons is None:
            return True
        return torrent_season in allowed_seasons

    def _format_label(self, term, tag="", torrent_season=None, torrent_part=None):
        entries = self._variant_entries.get(term)
        if entries:
            best_key = None
            best_meta = ""
            for eff_seasons, ent_part, ent_rank, mtag in entries:
                if torrent_season is not None:
                    if eff_seasons is not None and torrent_season in eff_seasons:
                        s_score = 2
                    elif eff_seasons is None:
                        s_score = 0
                    else:
                        s_score = -1
                else:
                    if eff_seasons is not None and 1 in eff_seasons:
                        s_score = 2
                    elif eff_seasons is None:
                        s_score = 0
                    else:
                        s_score = 1
                if torrent_part is not None:
                    p_score = 2 if ent_part == torrent_part else (0 if ent_part is None else -1)
                else:
                    p_score = 2 if ent_part is None else 0
                cand_key = (s_score, p_score, ent_rank)
                if best_key is None or cand_key > best_key:
                    best_key = cand_key
                    best_meta = mtag
            meta = best_meta
        else:
            meta = self._variant_meta.get(term, "")
        label = "{0} [{1}]".format(term, tag) if tag else term
        return "{0} ({1})".format(label, meta) if meta else label

    def __bool__(self):
        return bool(
            self._cjk_short or self._cjk_terms or self._latin_short
            or self._latin_terms or self._prefix_exact
        )


    def match_details(self, torrent_name):
        """Return (score_pct, matched_term) for torrent_name against AniList titles."""
        if not self or not torrent_name:
            return 0.0, ""

        with self._cache_lock:
            cached = self._score_cache.get(torrent_name)
        if cached is not None:
            return cached

        result = self._compute_match_details(torrent_name)
        with self._cache_lock:
            self._score_cache[torrent_name] = result
        return result

    def match_score(self, torrent_name):
        """Return best match percentage (0.0 to 100.0) for torrent_name against AniList titles."""
        return self.match_details(torrent_name)[0]

    def match_full_info(self, torrent_name):
        """Return (score_pct, matched_term, meta_dict) including status, progress, episodes, and unwatched verdict."""
        sc, term = self.match_details(torrent_name)
        meta = {"id": None, "status": "", "progress": 0, "episodes": None, "torrent_ep": _extract_episode_number_from_torrent(torrent_name), "is_unwatched": True}
        m_id = re.search(r'id=(\d+)', term or "")
        if m_id and m_id.group(1) in self._entry_meta_by_id:
            em = self._entry_meta_by_id[m_id.group(1)]
            meta.update({
                "id": em["id"],
                "status": em["status"],
                "progress": em["progress"],
                "episodes": em["episodes"],
            })
            if meta["torrent_ep"] is not None and em["progress"] > 0:
                meta["is_unwatched"] = (meta["torrent_ep"] > em["progress"])
        return sc, term, meta

    def _ngram_candidates(self, query_str, pool, index_map):
        """Shortlist fuzzy candidates via 3-gram overlap + length ratio bound."""
        if not ANILIST_NGRAM_PREFILTER or not index_map or len(pool) <= 64:
            return pool
        qlen = len(query_str)
        if qlen < 3:
            return pool
        min_len = int(qlen * self.min_ratio)
        max_len = int(qlen / max(0.01, self.min_ratio)) + 1
        hits = {}
        q_tgs = _trigrams(query_str)
        for tg in q_tgs:
            for idx in index_map.get(tg, ()):
                hits[idx] = hits.get(idx, 0) + 1
        min_shared = max(1, int(len(q_tgs) * max(0.25, self.min_ratio - 0.35)))
        out = []
        for idx, cnt in hits.items():
            if cnt >= min_shared:
                cand = pool[idx]
                if min_len <= len(cand) <= max_len:
                    out.append(cand)
        return out

    def _compute_match_details(self, torrent_name):
        core_head_norm, core_norm, full_norm, segments = _extract_torrent_surfaces(torrent_name)

        if self._blocklist_norm:
            for seg in segments:
                if seg in self._blocklist_norm:
                    return 0.0, ""

        torrent_season = _extract_season_number_from_torrent(torrent_name)
        torrent_part = _extract_part_number_from_text(torrent_name)
        core_pad = " " + core_norm + " "
        full_pad = " " + full_norm + " "

        # 1. Exact 100% fast-path checks (season-aligned)
        for term, seasons in self._cjk_terms_list:
            if (term in core_norm or term in full_norm) and self._season_compatible(torrent_season, seasons):
                return 100.0, self._format_label(term, torrent_season=torrent_season, torrent_part=torrent_part)
        if core_head_norm in self._cjk_short and self._season_compatible(torrent_season, self._cjk_short[core_head_norm]):
            return 100.0, self._format_label(core_head_norm, torrent_season=torrent_season, torrent_part=torrent_part)
        for padded, variant, seasons in self._latin_terms_list:
            if (padded in core_pad or padded in full_pad) and self._season_compatible(torrent_season, seasons):
                return 100.0, self._format_label(variant, torrent_season=torrent_season, torrent_part=torrent_part)
        for seg in segments:
            if seg in self._latin_short and self._season_compatible(torrent_season, self._latin_short[seg]):
                return 100.0, self._format_label(seg, "exact-word", torrent_season=torrent_season, torrent_part=torrent_part)
        for seg in segments:
            if seg in self._prefix_exact and self._season_compatible(torrent_season, self._prefix_exact[seg]):
                return 100.0, self._format_label(seg, "prefix", torrent_season=torrent_season, torrent_part=torrent_part)
        for seg in segments:
            seg_compact = seg.replace(" ", "")
            if seg_compact in self._latin_compact:
                var, seasons = self._latin_compact[seg_compact]
                if self._season_compatible(torrent_season, seasons):
                    return 100.0, self._format_label(var, "compact", torrent_season=torrent_season, torrent_part=torrent_part)
            if seg_compact in self._prefix_compact:
                pre, seasons = self._prefix_compact[seg_compact]
                if self._season_compatible(torrent_season, seasons):
                    return 100.0, self._format_label(pre, "prefix", torrent_season=torrent_season, torrent_part=torrent_part)

        if self.threshold_pct >= 100.0:
            return 0.0, ""

        best_pct = 0.0
        best_term = ""

        # 2. Romaji-canonical exact & whole-segment fuzzy checks
        if self.romaji_equivalence and (self._fuzzy_romaji or self._prefix_romaji_exact):
            romaji_segments = [_romaji_canonical(seg) for seg in segments if seg and not _has_cjk(seg)]
            for rseg in romaji_segments:
                if rseg in self._fuzzy_romaji_map:
                    orig_var = self._fuzzy_romaji_map[rseg]
                    if self._season_compatible(torrent_season, (self._latin_terms.get(orig_var) if orig_var in self._latin_terms else self._latin_short.get(orig_var))):
                        return 100.0, self._format_label(orig_var, "romaji", torrent_season=torrent_season, torrent_part=torrent_part)
                if rseg in self._prefix_romaji_exact:
                    pre, seasons = self._prefix_romaji_exact[rseg]
                    if self._season_compatible(torrent_season, seasons):
                        return 100.0, self._format_label(pre, "prefix-romaji", torrent_season=torrent_season, torrent_part=torrent_part)
            for rseg in romaji_segments:
                if not rseg:
                    continue
                for rvar in self._ngram_candidates(rseg, self._fuzzy_romaji, self._trigram_romaji):
                    orig_var = self._fuzzy_romaji_map.get(rvar, rvar)
                    if not self._season_compatible(torrent_season, (self._latin_terms.get(orig_var) if orig_var in self._latin_terms else self._latin_short.get(orig_var))):
                        continue
                    pct = _fuzzy_similarity_pct(rvar, rseg, self.min_ratio)
                    if pct > best_pct:
                        best_pct = pct
                        best_term = self._format_label(orig_var, "fuzzy-romaji", torrent_season=torrent_season, torrent_part=torrent_part)
                        if best_pct >= self.threshold_pct:
                            return best_pct, best_term

        # 3. Direct normalized whole-segment fuzzy percentage checks (Latin + CJK)
        for seg in segments:
            if not seg:
                continue
            if _has_cjk(seg):
                for cvar in self._fuzzy_cjk:
                    if not self._season_compatible(torrent_season, self._cjk_terms.get(cvar)):
                        continue
                    pct = _fuzzy_similarity_pct(cvar, seg, self.min_ratio)
                    if pct > best_pct:
                        best_pct = pct
                        best_term = self._format_label(cvar, "fuzzy-cjk", torrent_season=torrent_season, torrent_part=torrent_part)
                        if best_pct >= self.threshold_pct:
                            return best_pct, best_term
            else:
                for lvar in self._ngram_candidates(seg, self._fuzzy_latin, self._trigram_latin):
                    if not self._season_compatible(torrent_season, (self._latin_terms.get(lvar) if lvar in self._latin_terms else self._latin_short.get(lvar))):
                        continue
                    pct = _fuzzy_similarity_pct(lvar, seg, self.min_ratio)
                    if pct > best_pct:
                        best_pct = pct
                        best_term = self._format_label(lvar, "fuzzy", torrent_season=torrent_season, torrent_part=torrent_part)
                        if best_pct >= self.threshold_pct:
                            return best_pct, best_term

        return best_pct, best_term

    def detect_season_blocked_franchise(self, torrent_name):
        """If torrent_name was skipped ONLY because its explicit Season N is not in AniList, return (season, matched_title)."""
        if not self.strict_season_match or not torrent_name:
            return None, ""
        t_season = _extract_season_number_from_torrent(torrent_name)
        if not t_season or t_season <= 1:
            return None, ""
        core_head_norm, core_norm, full_norm, segments = _extract_torrent_surfaces(torrent_name)
        core_pad = " " + core_norm + " "
        full_pad = " " + full_norm + " "
        for padded, variant, seasons in self._latin_terms_list:
            if (padded in core_pad or padded in full_pad) and seasons is not None and t_season not in seasons:
                return t_season, variant
        for seg in segments:
            if seg in self._prefix_exact:
                seasons = self._prefix_exact[seg]
                if seasons is not None and t_season not in seasons:
                    return t_season, seg
        return None, ""

    def matches(self, torrent_name):
        """Return True iff torrent_name matches at least one AniList title at >= threshold_pct."""
        return self.match_score(torrent_name) >= self.threshold_pct


def _safe_print(text=""):
    """Print safely even on Windows legacy cp1252/cp437 consoles."""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(str(text).encode(enc, errors="replace").decode(enc, errors="replace"))


def run_anilist_setup_and_sync(argv=None):
    """Automatic CLI entry point when launching `python nyaasi.py` directly.

    1. Authorizes the user with their AniList account automatically via localhost OAuth2.
    2. Extracts all 'Currently Watching' (CURRENT) anime and ALL titles exposed by AniList.
    3. Saves credentials & title cache locally so `-al` works immediately in qBittorrent.
    """
    parser = argparse.ArgumentParser(
        description="Authorize AniList and sync configured anime categories (Currently Watching + Completed + Plan to Watch) for the Nyaa.si qBittorrent plugin."
    )
    parser.add_argument("--reauth", action="store_true", help="Force a fresh AniList OAuth2 browser login.")
    parser.add_argument("--logout", action="store_true", help="Remove saved AniList token and cached titles.")
    parser.add_argument("--list", action="store_true", help="Display cached AniList titles without re-authorizing.")
    parser.add_argument("--client-id", default="", help="AniList OAuth2 Client ID (overrides USER SETTINGS).")
    parser.add_argument("--port", type=int, default=ANILIST_REDIRECT_PORT, help="Local OAuth2 callback port.")
    parser.add_argument(
        "--log-level",
        default="",
        help="Override LOG_LEVEL for this run (TRACE, DEBUG, INFO, WARNING, ERROR, CRITICAL, OFF).",
    )
    parser.add_argument("--doctor", action="store_true", help="Run full self-diagnostics and print health report.")
    parser.add_argument("--test", default="", help="Test a torrent title against your AniList cache and explain the match.")
    parser.add_argument("--gui", action="store_true", help="Open the self-contained Nyaa.si AniList Control Center GUI.")
    parser.add_argument("--gui-tk", action="store_true", help="Open the built-in pure-Python tkinter desktop fallback GUI.")
    parser.add_argument("--gui-server", action="store_true", help="Run loopback Control Center HTTP/API server for native WebView2 host.")
    parser.add_argument("--token", default="", help="CSRF session token for --gui-server.")
    parser.add_argument("--daemon", action="store_true", help="Run background Auto-Downloader & Auto-Stop Seeding daemon (used by WinSW service).")
    parser.add_argument("--autodl-once", action="store_true", help="Run a single Auto-Downloader + Auto-Stop Seeding pass and exit.")
    parser.add_argument("--autodl-dry-run", action="store_true", help="Preview Auto-Downloader matches & supersede decisions without modifying qBittorrent.")
    parser.add_argument("--stop-seeds-once", action="store_true", help="Immediately stop all seeding torrents via qBittorrent WebUI API and exit.")
    parser.add_argument("--service", choices=["status", "install", "start", "stop", "restart", "uninstall"], default="", help="Manage the WinSW Windows Service from CLI.")
    args = parser.parse_args(argv)
    if args.log_level:
        configure_logging(args.log_level)
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    auth_path = _find_data_file(ANILIST_AUTH_FILENAME)
    cache_path = _find_data_file(ANILIST_CACHE_FILENAME)

    if args.doctor:
        rep = run_doctor()
        _safe_print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep.get("overall") != "FAIL" else 1

    if args.test:
        res = run_title_test(args.test)
        _safe_print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.gui_server:
        return run_gui_server(port=args.port if args.port != ANILIST_REDIRECT_PORT else 0, token=args.token or secrets.token_hex(16))

    if args.gui_tk:
        return run_gui_tk()

    if args.gui:
        return launch_control_center_gui()

    if args.service:
        mgr = WinSWServiceManager()
        res = mgr.get_status() if args.service == "status" else mgr.run_action(args.service)
        _safe_print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok", True) else 1

    if args.stop_seeds_once:
        _load_external_config()
        res = stop_all_seeding_now()
        _safe_print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.autodl_dry_run or args.autodl_once:
        _load_external_config()
        res = run_autodl_cycle(dry_run=bool(args.autodl_dry_run))
        _safe_print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.daemon:
        return run_daemon_loop()

    if args.logout:
        for fp in (auth_path, cache_path):
            if os.path.isfile(fp):
                os.remove(fp)
                print("[AniList] Removed: {0}".format(fp))
        print("[AniList] Logged out successfully.")
        return 0

    if args.list:
        cache = _read_json_file(cache_path)
        if not cache:
            print("[AniList] No cached anime list found. Run `python nyaasi.py` to authorize and sync.")
            return 1
        _print_sync_summary(cache, cache_path)
        return 0

    auth = _load_auth_payload(auth_path) or {}
    access_token = None if args.reauth else auth.get("access_token")
    viewer = None

    if access_token:
        try:
            viewer = fetch_anilist_viewer(access_token, timeout=ANILIST_API_TIMEOUT)
            print("[AniList] Existing authorization valid for user: {0} (ID: {1})".format(
                viewer["name"], viewer["id"]
            ))
        except Exception as exc:
            print("[AniList] Saved token is invalid or expired ({0}). Starting automatic re-authorization...".format(exc))
            access_token = None

    if not access_token:
        client_id = (
            str(args.client_id or "").strip()
            or str(ANILIST_CLIENT_ID or "").strip()
            or str(auth.get("client_id") or "").strip()
        )
        client_secret = str(ANILIST_CLIENT_SECRET or "").strip()

        if not client_id:
            redirect_uri = "http://127.0.0.1:{0}/callback".format(args.port)
            print("=" * 72)
            print("  AniList One-Time OAuth2 Client Setup")
            print("=" * 72)
            print("AniList requires a Client ID from your AniList Developer Settings.")
            print("Opening {0} in your browser...".format(_ANILIST_DEV_SETTINGS_URL))
            print("")
            print("  1. Click 'Create New Client'.")
            print("  2. Set Redirect URL to EXACTLY:  {0}".format(redirect_uri))
            print("  3. Click Save and paste the numeric Client ID below:")
            print("")
            try:
                webbrowser.open(_ANILIST_DEV_SETTINGS_URL, new=2)
            except Exception:
                pass
            try:
                client_id = input("AniList Client ID: ").strip()
            except EOFError:
                client_id = ""
            if not client_id:
                print("[AniList] Aborted: no Client ID provided.")
                return 1

        tok_info = authorize_anilist(
            client_id=client_id,
            client_secret=client_secret,
            port=args.port,
            timeout=ANILIST_OAUTH_TIMEOUT,
        )
        access_token = tok_info["access_token"]
        viewer = fetch_anilist_viewer(access_token, timeout=ANILIST_API_TIMEOUT)
        tok_info["user_id"] = viewer["id"]
        tok_info["username"] = viewer["name"]
        _save_auth_payload(auth_path, tok_info)
        print("[AniList] Authorized as '{0}' (ID: {1}). Saved token to: {2}".format(
            viewer["name"], viewer["id"], auth_path
        ))

    statuses_label = _format_statuses_label(ANILIST_STATUSES)
    print("[AniList] Fetching {0} anime and all API titles...".format(statuses_label))
    cache_data = fetch_anilist_anime_lists(
        access_token,
        user_id=viewer["id"] if viewer else auth.get("user_id"),
        username=viewer["name"] if viewer else auth.get("username"),
        statuses=ANILIST_STATUSES,
        timeout=ANILIST_API_TIMEOUT,
    )
    _atomic_write_json(cache_path, cache_data, restrict_perms=False)
    _print_sync_summary(cache_data, cache_path)
    return 0


def _print_sync_summary(cache_data, cache_path):
    """Print a concise summary of extracted AniList anime categories and all titles."""
    statuses = cache_data.get("statuses") or list(_normalize_anilist_statuses(ANILIST_STATUSES))
    status_counts = cache_data.get("status_counts") or {}
    counts_detail = ", ".join(
        "{0}: {1}".format(_STATUS_DISPLAY_NAMES.get(s, s), status_counts.get(s, 0))
        for s in statuses
    ) if status_counts else ", ".join(statuses)
    print("=" * 72)
    print("  AniList Sync Complete ({0})".format(_format_statuses_label(statuses)))
    print("=" * 72)
    print("User        : {0} (ID: {1})".format(cache_data.get("username", ""), cache_data.get("user_id", "")))
    print("Categories  : {0}".format(counts_detail))
    print("Anime count : {0}".format(cache_data.get("anime_count", 0)))
    print("Total titles: {0}".format(cache_data.get("title_count", 0)))
    print("Match thresh: {0}% (romaji equivalence: {1})".format(ANILIST_MATCH_THRESHOLD, ANILIST_ROMAJI_EQUIVALENCE))
    print("Cache file  : {0}".format(cache_path))
    print("-" * 72)
    for idx, item in enumerate(cache_data.get("anime") or [], 1):
        primary = item.get("userPreferred") or item.get("romaji") or item.get("english") or item.get("native") or str(item.get("id"))
        st_tag = "[{0}] ".format(item.get("status")) if item.get("status") else ""
        _safe_print("{0:3d}. {1}{2} ({3} titles)".format(idx, st_tag, primary, len(item.get("all_titles") or [])))
        for t in item.get("all_titles") or []:
            _safe_print("      - {0}".format(t))
    print("=" * 72)
    print("Ready! In qBittorrent search, add '-al' to show ONLY torrents matching these titles.")


# ============================================================================
#  ORIGINAL NYAA.SI DATE FILTERING & SEARCH ENGINE (1:1 PRESERVED)
# ============================================================================

_DATE_PAT = r'(\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})(?:[ ]|T)?(\d{1,2}:\d{2})?\b'
_F_RE = re.compile(r'(?:^|\s)-?f[:\s]+' + _DATE_PAT, re.IGNORECASE)
_T_RE = re.compile(r'(?:^|\s)-?t[:\s]+' + _DATE_PAT, re.IGNORECASE)


def _read_token(match):
    """Return (midnight datetime, (hour, minute) or None) for a matched token, or None if invalid."""
    date_s, time_s = match.group(1), match.group(2)
    fmt = "%Y-%m-%d" if date_s[4] == '-' else "%d-%m-%Y"
    try:
        day = datetime.datetime.strptime(date_s, fmt)
        hm = None
        if time_s:
            hour, minute = (int(x) for x in time_s.split(':'))
            if not (0 <= hour < 24 and 0 <= minute < 60):
                raise ValueError("time out of range")
            hm = (hour, minute)
        return day, hm
    except ValueError as e:
        logger.warning("Ignoring invalid date token '%s': %s", match.group(0), str(e))
        return None


def _epoch(day, hm=None, seconds=0):
    """UTC epoch for a midnight datetime plus optional (hour, minute) and seconds."""
    if hm:
        day = day + datetime.timedelta(hours=hm[0], minutes=hm[1], seconds=seconds)
    return calendar.timegm(day.utctimetuple())


def parse_search_filters(text):
    """Split '-f' / '-t' date tokens (UTC) out of the query.

    Returns (clean_query, min_epoch, max_epoch); the epochs are None when no valid token was given.
    """
    f_match = _F_RE.search(text)
    t_match = _T_RE.search(text)
    f_tok = _read_token(f_match) if f_match else None
    t_tok = _read_token(t_match) if t_match else None

    # Remove the tokens (valid or not) from the query text.
    clean = text
    for m in sorted([m for m in (f_match, t_match) if m], key=lambda m: m.start(), reverse=True):
        clean = clean[:m.start()] + " " + clean[m.end():]
    clean = " ".join(clean.split())

    # Allow the two dates in either order.
    if f_tok and t_tok and _epoch(*f_tok) > _epoch(*t_tok):
        f_tok, t_tok = t_tok, f_tok

    def start_of(tok):                      # from 00:00, or from the given time
        return _epoch(tok[0], tok[1])

    def end_of(tok):                        # to 23:59:59, or to the end of the given minute
        return _epoch(tok[0], tok[1], 59) if tok[1] else _epoch(tok[0]) + 86399

    if f_tok and t_tok:
        return clean, start_of(f_tok), end_of(t_tok)
    if f_tok:                               # only -f: from that moment to the end of that day
        return clean, start_of(f_tok), _epoch(f_tok[0]) + 86399
    if t_tok:                               # only -t: from the start of that day to that moment
        return clean, _epoch(t_tok[0]), end_of(t_tok)
    return clean, None, None


_RAW_DATE_FLAG_RE = re.compile(r'(?:^|\s)(-[ft])(?:\s+(\S+))?', re.IGNORECASE)


def _find_invalid_date_tokens(text):
    """Return list of malformed '-f' / '-t' date arguments in text (empty list if all valid)."""
    if not text:
        return []
    bad = []
    f_match = _F_RE.search(text)
    t_match = _T_RE.search(text)
    f_tok = _read_token(f_match) if f_match else None
    t_tok = _read_token(t_match) if t_match else None
    if f_match and f_tok is None:
        bad.append(f_match.group(0).strip())
    if t_match and t_tok is None:
        bad.append(t_match.group(0).strip())
    # Also catch '-f notadate' or bare '-f' that _F_RE/_T_RE did not even match
    stripped = text
    for m in sorted([m for m in (f_match, t_match) if m], key=lambda m: m.start(), reverse=True):
        stripped = stripped[:m.start()] + " " + stripped[m.end():]
    for m in _RAW_DATE_FLAG_RE.finditer(stripped):
        flag = m.group(1)
        arg = m.group(2) or "<missing>"
        bad.append("{0} {1}".format(flag, arg))
    return bad


def _detect_nyaa_html_anomaly(html_text, parsed_hits):
    """Detect Nyaa.si Cloudflare blocks, rate-limit pages, or HTML schema changes.

    Returns (alarm_code, detail_message) if an anomaly is detected, else (None, None).
    """
    if parsed_hits:
        return None, None
    if not html_text or not str(html_text).strip():
        return "NYAA_OUTAGE_OR_RATELIMIT", "Nyaa.si returned an empty HTTP response."
    low = str(html_text).lower()
    if "no results found" in low or "no torrents" in low:
        return None, None
    if ("cloudflare" in low and ("just a moment" in low or "cf-browser-verification" in low or "attention required" in low)) or "429 too many requests" in low or "rate limit" in low:
        return "NYAA_OUTAGE_OR_RATELIMIT", "Nyaa.si returned a rate-limit or Cloudflare/anti-bot challenge page."
    if len(low) > 1500 and "torrent-list" not in low:
        return "NYAA_HTML_SCHEMA_CHANGED", "Nyaa.si returned non-empty HTML without expected 'torrent-list' table (site redesign or proxy/ISP block page)."
    if len(low) > 2500 and "torrent-list" in low and "/view/" in low:
        return "NYAA_HTML_SCHEMA_CHANGED", "Nyaa.si HTML contains '/view/' links but NyaasiParser extracted 0 rows (HTML structure changed)."
    return None, None


def _spawn(fn, *args):
    """Run fn(*args) on a daemon thread; returns a callable that waits for and returns the result.

    Daemon threads (unlike ThreadPoolExecutor workers) never keep the plugin process alive,
    so qBittorrent sees the search finish as soon as the last needed page has been handled,
    even if speculative look-ahead downloads are still in flight.
    """
    box = {}
    done = threading.Event()

    def run():
        try:
            box['value'] = fn(*args)
        except Exception as e:      # propagate to whoever asks for the result
            box['error'] = e
        finally:
            done.set()

    threading.Thread(target=run, daemon=True).start()

    def result():
        done.wait()
        if 'error' in box:
            raise box['error']
        return box['value']
    return result


_BOLD_DIGIT_MAP = str.maketrans("0123456789", "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗")
_NATURAL_SPLIT_RE = re.compile(r'(\d+)')
_WIN_STRCMP_LOGICAL = None
if os.name == 'nt':
    try:
        import ctypes as _ctypes
        _shlwapi = _ctypes.windll.shlwapi
        _shlwapi.StrCmpLogicalW.argtypes = [_ctypes.c_wchar_p, _ctypes.c_wchar_p]
        _shlwapi.StrCmpLogicalW.restype = _ctypes.c_int
        _WIN_STRCMP_LOGICAL = _shlwapi.StrCmpLogicalW
    except Exception:
        _WIN_STRCMP_LOGICAL = None


def _natural_sort_fallback_key(name):
    """Cross-platform Windows Explorer natural sort key (mirrors animanif.ps1 Get-NaturalSortKey)."""
    parts = _NATURAL_SPLIT_RE.split(str(name or ""))
    out = []
    for part in parts:
        if part.isdigit():
            out.append(part.zfill(20))
        else:
            out.append(part.lower())
    return "".join(out)


def _windows_natural_sort(entries, key_fn):
    """Sort entries in exact Windows Explorer Natural Naming Sort Order (StrCmpLogicalW on Windows)."""
    if _WIN_STRCMP_LOGICAL is not None:
        from functools import cmp_to_key
        def _cmp(a, b):
            na = str(key_fn(a) or "")
            nb = str(key_fn(b) or "")
            r = _WIN_STRCMP_LOGICAL(na, nb)
            if r != 0:
                return r
            return -1 if na < nb else (1 if na > nb else 0)
        return sorted(entries, key=cmp_to_key(_cmp))
    return sorted(entries, key=lambda x: (_natural_sort_fallback_key(key_fn(x)), str(key_fn(x) or "")))


def _format_seq_number(num, total_count=0, use_bold=None):
    """Format 1-based sequence number; zero-padded bold Unicode digits when BOLD_RESULT_INDEX=True."""
    bold = BOLD_RESULT_INDEX if use_bold is None else bool(use_bold)
    if bold:
        width = max(2, len(str(max(1, int(total_count or num)))))
        return str(int(num)).zfill(width).translate(_BOLD_DIGIT_MAP)
    return str(int(num))


def _format_auto_selected_name(raw_name, num_str=None, badge=None, pin_top=None):
    """Format an auto-selected torrent name, pinning it to the top of Name sort when PIN_SELECTED_TO_TOP=True."""
    b = str(AUTO_SELECT_BADGE if badge is None else badge or "🌟").replace('|', ' ').strip() or "🌟"
    pin = bool(PIN_SELECTED_TO_TOP if pin_top is None else pin_top)
    if pin:
        if num_str:
            return "# [{0}] {1} {2}".format(num_str, b, raw_name)
        return "# {0} {1}".format(b, raw_name)
    if num_str:
        return "{0} [{1}] {2}".format(b, num_str, raw_name)
    return "{0} {1}".format(b, raw_name)


_INLINE_AL_STATUS_RE = re.compile(r'(?:^|\s)-al:([a-z,]+)(?=\s|$)', re.IGNORECASE)
_INLINE_MIN_SEEDS_RE = re.compile(r'(?:^|\s)-min\s+(\d+)(?=\s|$)', re.IGNORECASE)
_INLINE_SIZE_RE = re.compile(r'(?:^|\s)-size\s+([<>]?[0-9.]+[kmgt]?i?b?(?:\.\.[0-9.]+[kmgt]?i?b?)?)(?=\s|$)', re.IGNORECASE)
_INLINE_FLAG_DEDUP_RE = re.compile(r'(?:^|\s)-dedup(?=\s|$)', re.IGNORECASE)
_INLINE_FLAG_UNWATCHED_RE = re.compile(r'(?:^|\s)-(?:unwatched|new)(?=\s|$)', re.IGNORECASE)
_INLINE_FLAG_PIN_RE = re.compile(r'(?:^|\s)-pin:(on|off)(?=\s|$)', re.IGNORECASE)
_SIZE_UNIT_MULT = {
    "": 1, "b": 1,
    "k": 1024, "kb": 1000, "kib": 1024,
    "m": 1024 ** 2, "mb": 1000 ** 2, "mib": 1024 ** 2,
    "g": 1024 ** 3, "gb": 1000 ** 3, "gib": 1024 ** 3,
    "t": 1024 ** 4, "tb": 1000 ** 4, "tib": 1024 ** 4,
}
_AL_STATUS_SHORTHAND = {
    "current": "CURRENT", "watching": "CURRENT",
    "plan": "PLANNING", "planning": "PLANNING", "ptw": "PLANNING",
    "completed": "COMPLETED", "done": "COMPLETED",
    "repeating": "REPEATING", "rewatch": "REPEATING",
    "paused": "PAUSED", "dropped": "DROPPED",
}


def _parse_human_size_bytes(size_str):
    """Parse human-readable size ('1.40 GiB', '500M', '200 MiB') into integer bytes, or None."""
    m = re.match(r'^\s*([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]*)\s*$', str(size_str or ""))
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    mult = _SIZE_UNIT_MULT.get(unit)
    return int(val * mult) if mult else None


def parse_inline_operators(text):
    """Extract v4.0 inline query operators (-al:status, -min, -size, -dedup, -unwatched, -pin:off)."""
    ops = {
        "al_statuses": None,
        "use_anilist": False,
        "min_seeds": None,
        "min_size_bytes": None,
        "max_size_bytes": None,
        "dedup": bool(ENABLE_GROUP_DEDUP),
        "unwatched_only": bool(ANILIST_UNWATCHED_ONLY),
        "pin_override": None,
    }
    if not ENABLE_INLINE_OPERATORS or not text:
        return text, ops
    clean = str(text)

    m_al = _INLINE_AL_STATUS_RE.search(clean)
    if m_al:
        parts = [p.strip().lower() for p in m_al.group(1).split(",") if p.strip()]
        mapped = [_AL_STATUS_SHORTHAND.get(p, p.upper()) for p in parts]
        valid = [s for s in mapped if s in _VALID_ANILIST_STATUSES]
        if valid:
            ops["al_statuses"] = tuple(dict.fromkeys(valid))
            ops["use_anilist"] = True
        clean = _INLINE_AL_STATUS_RE.sub(" ", clean)

    m_min = _INLINE_MIN_SEEDS_RE.search(clean)
    if m_min:
        ops["min_seeds"] = int(m_min.group(1))
        clean = _INLINE_MIN_SEEDS_RE.sub(" ", clean)

    m_sz = _INLINE_SIZE_RE.search(clean)
    if m_sz:
        spec = m_sz.group(1).strip()
        if ".." in spec:
            lo_s, hi_s = spec.split("..", 1)
            ops["min_size_bytes"] = _parse_human_size_bytes(lo_s) if lo_s else None
            ops["max_size_bytes"] = _parse_human_size_bytes(hi_s) if hi_s else None
        elif spec.startswith(">"):
            ops["min_size_bytes"] = _parse_human_size_bytes(spec[1:])
        elif spec.startswith("<"):
            ops["max_size_bytes"] = _parse_human_size_bytes(spec[1:])
        clean = _INLINE_SIZE_RE.sub(" ", clean)

    if _INLINE_FLAG_DEDUP_RE.search(clean):
        ops["dedup"] = True
        clean = _INLINE_FLAG_DEDUP_RE.sub(" ", clean)

    if _INLINE_FLAG_UNWATCHED_RE.search(clean):
        ops["unwatched_only"] = True
        clean = _INLINE_FLAG_UNWATCHED_RE.sub(" ", clean)

    m_pin = _INLINE_FLAG_PIN_RE.search(clean)
    if m_pin:
        ops["pin_override"] = (m_pin.group(1).lower() == "on")
        clean = _INLINE_FLAG_PIN_RE.sub(" ", clean)

    return " ".join(clean.split()), ops


def _extract_release_group(torrent_name):
    """Extract release group name from '[Group] Title' or 'Title-VARYG'."""
    s = str(torrent_name or "").strip()
    m = re.match(r'^\[([^\]]{2,24})\]', s)
    if m:
        return m.group(1).strip()
    m2 = re.search(r'-([A-Za-z0-9]{3,16})(?:\s*\(|\s*\[|\.[a-z0-9]{2,4}$|$)', s)
    if m2:
        return m2.group(1).strip()
    return ""


def _dedup_entries_by_group(entries, priority_list=None):
    """Keep highest-priority release group per (show_head, season, episode) while preserving unmatched order."""
    prio = [str(g).strip().lower() for g in (GROUP_PRIORITY if priority_list is None else priority_list) if g]
    def _rank(raw_name, item):
        grp = _extract_release_group(raw_name).lower()
        try:
            g_idx = prio.index(grp)
        except ValueError:
            g_idx = len(prio) + 1
        seeds = int(item.get("seeds") or 0) if isinstance(item.get("seeds"), int) else 0
        return (g_idx, -seeds)

    best_by_key = {}
    passthrough = []
    for entry in entries:
        item, raw_name, is_sel, meta = entry
        ep = _extract_episode_number_from_torrent(raw_name)
        head, _, _, _ = _extract_torrent_surfaces(raw_name)
        season = _extract_season_number_from_torrent(raw_name) or 1
        if not head or ep is None:
            passthrough.append(entry)
            continue
        dkey = (head, season, ep)
        cur_rank = _rank(raw_name, item)
        if dkey not in best_by_key or cur_rank < best_by_key[dkey][0]:
            best_by_key[dkey] = (cur_rank, entry)
    return [v[1] for v in best_by_key.values()] + passthrough


def _resolve_status_badge(status):
    """Return status-tier badge when ENABLE_STATUS_TIER_BADGES=True, else AUTO_SELECT_BADGE."""
    if not ENABLE_STATUS_TIER_BADGES:
        return str(AUTO_SELECT_BADGE or "🌟").replace('|', ' ').strip() or "🌟"
    st_map = {
        "CURRENT": STATUS_BADGE_CURRENT,
        "PLANNING": STATUS_BADGE_PLANNING,
        "COMPLETED": STATUS_BADGE_COMPLETED,
        "REPEATING": STATUS_BADGE_REPEATING,
        "PAUSED": STATUS_BADGE_PAUSED,
    }
    return str(st_map.get(str(status or "").upper(), AUTO_SELECT_BADGE) or "🌟").replace('|', ' ').strip() or "🌟"


class _AdaptiveRateController(object):
    """Thread-safe adaptive concurrency & jittered backoff controller for Nyaa.si fetches."""

    def __init__(self, initial_workers):
        self._lock = threading.Lock()
        self.max_workers = max(1, int(initial_workers))
        self.current_workers = self.max_workers
        self.clean_streak = 0
        self.rate_limit_hits = 0

    def on_rate_limit(self, retry_after=None):
        with self._lock:
            self.rate_limit_hits += 1
            self.clean_streak = 0
            if NYAA_ADAPTIVE_RATE_LIMIT and self.current_workers > 1:
                self.current_workers = max(1, self.current_workers // 2)
            base = float(NYAA_BACKOFF_BASE_SEC or 0.5)
            wait = float(retry_after) if retry_after else min(30.0, base * (2 ** min(5, self.rate_limit_hits)))
            wait += random.uniform(0.05, 0.35)
            return wait, self.current_workers

    def on_success(self):
        with self._lock:
            self.clean_streak += 1
            if NYAA_ADAPTIVE_RATE_LIMIT and self.clean_streak >= 4 and self.current_workers < self.max_workers:
                self.current_workers += 1
                self.clean_streak = 0


class nyaasi(object):
    """Class used by qBittorrent to search for torrents."""

    url = 'https://nyaa.si'
    name = 'Nyaa.si'

    use_magnet_links = USE_MAGNET_LINKS
    use_magent_links = USE_MAGNET_LINKS

    show_nyaa_utc_time = SHOW_NYAA_UTC_TIME
    max_pages = MAX_PAGES
    fetch_retries = FETCH_RETRIES
    parallel_fetches = PARALLEL_FETCHES

    # defines which search categories are supported by this search engine
    # and their corresponding id. Possible categories are:
    # 'all', 'movies', 'tv', 'music', 'games', 'anime', 'software', 'pictures',
    # 'books'
    supported_categories = {
            'all': '0_0',
            'anime': '1_0',
            'books': '3_0',
            'music': '2_0',
            'pictures': '5_0',
            'software': '6_0',
            'tv': '4_0',
            'movies': '4_0'}

    class NyaasiParser(HTMLParser):
        """Parses Nyaa.si browse page for search results and stores them."""

        def __init__(self, res, url, use_magnet=True):
            """Construct a nyaasi html parser."""
            try:
                super().__init__()
            except TypeError:
                HTMLParser.__init__(self)

            self.engine_url = url
            self.use_magnet_links = use_magnet
            self.results = res
            self.curr = None
            self.td_counter = -1
            self._in_title_a = False
            self._title_chunks = []

        def handle_starttag(self, tag, attr):
            """Tell the parser what to do with which tags."""
            if tag == 'a':
                self.start_a(attr)
            elif tag == 'td' and self.td_counter == 2 and self.curr is not None:
                attr_dict = dict(attr)
                self.curr['pub_date'] = attr_dict.get('data-timestamp', -1)
                logger.trace("Extracted raw epoch data-timestamp: %s", self.curr['pub_date'])

        def handle_endtag(self, tag):
            """Handle the closing of anchor and table cell tags."""
            if tag == 'a' and self._in_title_a:
                self._in_title_a = False
                inner_title = " ".join("".join(self._title_chunks).split()).strip()
                self._title_chunks = []
                if self.curr and inner_title and len(inner_title) > len(self.curr.get('name') or ''):
                    self.curr['name'] = inner_title
            elif tag == 'td':
                self.start_td()

        def start_a(self, attr):
            """Handle the opening of anchor tags."""
            params = dict(attr)
            if 'title' in params and 'class' not in params \
                    and params['href'].startswith('/view/'):
                hit = {
                        'name': params['title'],
                        'desc_link': self.engine_url + params['href']}
                if not self.curr:
                    hit['engine_url'] = self.engine_url
                    self.curr = hit
                    self._in_title_a = True
                    self._title_chunks = []
                logger.trace("Parser matched release view node: name='%s'", params['title'])
            elif 'href' in params and self.curr:
                if not params['href'].startswith("magnet:?") and \
                        not params['href'].endswith(".torrent"):
                    return

                if not self.use_magnet_links and \
                        params['href'].endswith(".torrent"):
                    self.curr['link'] = self.engine_url + params['href']
                    self.td_counter += 1
                    logger.trace("Matched transport element .torrent link: %s", self.curr['link'])

                elif params['href'].startswith("magnet:?") \
                        and self.use_magnet_links:
                    self.curr['link'] = params['href']
                    self.td_counter += 1
                    logger.trace("Matched transport element Magnet URI link: %s", self.curr['link'])

        def start_td(self):
            """Handle the opening of a table cell tag."""
            if self.td_counter >= 0:
                self.td_counter += 1

            if self.td_counter >= 5:
                if self.curr and 'pub_date' in self.curr:
                    try:
                        ts = int(self.curr['pub_date'])
                        if ts > 0:
                            # Map the explicit timestamp cleanly inside native properties
                            self.curr['date'] = ts
                    except Exception as e:
                        logger.trace("Exception occurred mapping pub_date parameter: %s", str(e))
                        pass

                logger.trace("Appending finalized parsing metadata payload to internal tracking pool: %s", self.curr)
                self.results.append(self.curr)
                self.curr = None
                self.td_counter = -1

        def handle_data(self, data):
            """Extract data about the torrent."""
            if self._in_title_a:
                self._title_chunks.append(data)
                return
            if self.td_counter > 0 and self.td_counter <= 5:
                stripped_data = data.strip()
                logger.trace("Parser payload data extraction: td_counter=%d, string='%s'", self.td_counter, stripped_data)
                if self.td_counter == 1:
                    self.curr['size'] = stripped_data
                elif self.td_counter == 3:
                    try:
                        self.curr['seeds'] = int(stripped_data)
                    except ValueError:
                        self.curr['seeds'] = -1
                elif self.td_counter == 4:
                    try:
                        self.curr['leech'] = int(stripped_data)
                    except ValueError:
                        self.curr['leech'] = -1

    def _parse_page(self, html):
        """Parse one Nyaa result page into a list of hits."""
        hits = []
        parser = self.NyaasiParser(hits, self.url, self.use_magent_links)
        try:
            parser.feed(html)
        except Exception as e:
            logger.error("Parser raised an unexpected error: %s. Using whatever entries were collected before the error.", str(e))
        try:
            parser.close()
        except Exception:
            pass
        return hits

    def _emit_ui_alarm(self, code, headline, action, critical=True, desc_url=None):
        """Emit a high-visibility alarm or advisory banner directly inside qBittorrent's Search UI."""
        if not ENABLE_UI_ALARM_SYSTEM:
            return
        now_ts = int(time.time())
        if self.show_nyaa_utc_time:
            try:
                now_ts = now_ts - time.localtime(now_ts).tm_gmtoff
            except (AttributeError, OverflowError, OSError, ValueError):
                pass
        safe_code = str(code).replace("|", " ").strip()
        safe_head = str(headline).replace("|", " ").strip()
        safe_act = str(action).replace("|", " ").strip()
        ref_url = desc_url or self.url
        if critical:
            logger.critical("UI ALARM [%s] (FETCH STOPPED): %s | ACTION: %s", safe_code, safe_head, safe_act)
            rows = [
                {
                    "link": ref_url + "#alarm-" + safe_code.lower(),
                    "name": "!!! [NYAASI ALARM - {0} - FETCH STOPPED] {1}".format(safe_code, safe_head),
                    "size": "0 B",
                    "seeds": 999999,
                    "leech": 0,
                    "engine_url": self.url,
                    "desc_link": ref_url,
                    "pub_date": now_ts,
                },
                {
                    "link": ref_url + "#action-" + safe_code.lower(),
                    "name": "!!! [ACTION REQUIRED - {0}] {1}".format(safe_code, safe_act),
                    "size": "0 B",
                    "seeds": 999998,
                    "leech": 0,
                    "engine_url": self.url,
                    "desc_link": ref_url,
                    "pub_date": now_ts,
                },
            ]
        else:
            logger.warning("UI ADVISORY [%s]: %s | ACTION: %s", safe_code, safe_head, safe_act)
            rows = [
                {
                    "link": ref_url + "#advisory-" + safe_code.lower(),
                    "name": "!!! [NYAASI ADVISORY - {0}] {1} | {2}".format(safe_code, safe_head, safe_act),
                    "size": "0 B",
                    "seeds": 999990,
                    "leech": 0,
                    "engine_url": self.url,
                    "desc_link": ref_url,
                    "pub_date": now_ts,
                }
            ]
        for row in rows:
            try:
                prettyPrinter(row)
            except Exception as exc:
                logger.error("Failed to emit UI alarm row [%s]: %s", safe_code, exc)

    def search(self, what, cat='all'):
        """Retrieve and parse engine search results with Fail-Fast UI Alarm protection."""
        try:
            self._search_impl(what, cat=cat)
        except Exception as exc:
            logger.exception("Unhandled runtime exception in nyaasi.search(): %s", exc)
            self._emit_ui_alarm(
                "UNEXPECTED_RUNTIME_EXCEPTION",
                "Plugin encountered an unexpected error ({0}: {1}) and stopped fetching.".format(type(exc).__name__, str(exc)),
                "Open nyaasi_plugin.log for the full stack trace and report it on GitHub Issues.",
                critical=True,
            )

    def _search_impl(self, what, cat='all'):
        """Internal implementation of search() wrapped by Fail-Fast UI Alarm protection."""
        logger.debug("Initializing lookup profile. Arguments - query content: '%s', target category: '%s' | log_level=%s",
                     what, cat, logging.getLevelName(logger.level))
        t_start = time.time()
        t_al_load = 0.0
        req_times = []
        first_result = []
        import urllib.parse as urlparse
        _load_external_config()

        unquoted_what = urlparse.unquote(what.replace('+', ' '))
        without_ops, inline_ops = parse_inline_operators(unquoted_what)
        without_al, use_anilist_flag = parse_anilist_flag(without_ops)
        use_anilist = bool(use_anilist_flag or inline_ops.get("use_anilist"))

        # ALARM 5: Fail-fast on malformed -f / -t date tokens BEFORE fetching anything
        bad_dates = _find_invalid_date_tokens(without_al)
        if bad_dates:
            self._emit_ui_alarm(
                "INVALID_DATE_FILTER",
                "Invalid date filter token(s) detected: {0}. Fetch stopped to prevent unfiltered results.".format(", ".join(bad_dates)),
                "Use DD-MM-YYYY or YYYY-MM-DD (optional HH:MM), e.g. -f 06-12-2026 -t 05-12-2026.",
                critical=True,
            )
            if ALARM_ABORT_ON_CRITICAL:
                return

        query_processed, min_ts, max_ts = parse_search_filters(without_al)
        logger.debug("Clean query: '%s' | UTC epoch window: min=%s max=%s | AniList filter: %s",
                     query_processed, min_ts, max_ts, use_anilist)

        anilist_matcher = None
        auto_select_active = (not use_anilist) and bool(AUTO_SELECT_MATCHED)
        if use_anilist or auto_select_active:
            t_al_start = time.time()
            al_titles = _load_anilist_titles_for_search()
            if inline_ops.get("al_statuses") and isinstance(al_titles, dict) and isinstance(al_titles.get("anime"), list):
                allowed_st = set(inline_ops["al_statuses"])
                al_titles = dict(al_titles)
                al_titles["anime"] = [a for a in al_titles["anime"] if (a.get("status") or "").upper() in allowed_st]
            t_match_start = time.time()
            anilist_matcher = AniListTitleMatcher(al_titles)
            t_al_load = time.time() - t_al_start
            logger.debug(
                "AniList matcher ready in %.2fs (load+build total %.2fs, mode=%s): %d raw titles -> %d exact latin, %d romaji, %d CJK terms (threshold=%.1f%%).",
                time.time() - t_match_start,
                t_al_load,
                "FILTER(-al)" if use_anilist else "AUTO_SELECT",
                len(anilist_matcher.raw_titles),
                len(anilist_matcher._latin_terms),
                len(anilist_matcher._fuzzy_romaji),
                len(anilist_matcher._cjk_terms),
                anilist_matcher.threshold_pct,
            )
            al_state = _LAST_ANILIST_LOAD_STATUS.get("state", "ok")
            al_msg = _LAST_ANILIST_LOAD_STATUS.get("message", "")
            # ALARM 1 & 2: AniList API failure or missing auth/cache (strict abort only when -al is requested)
            if not anilist_matcher:
                if use_anilist:
                    if al_state == "api_error":
                        self._emit_ui_alarm(
                            "ANILIST_API_OUTAGE_OR_RATELIMIT",
                            "AniList API failed ({0}) and no local cache is available. Fetch stopped.".format(al_msg or "unreachable"),
                            "Check your internet/AniList status, or run 'python nyaasi.py --reauth' if your token expired.",
                            critical=True,
                            desc_url="https://anilist.co",
                        )
                    else:
                        self._emit_ui_alarm(
                            "ANILIST_AUTH_OR_CACHE_MISSING",
                            "'-al' filter requested but 0 AniList titles are loaded (missing auth or empty cache). Fetch stopped.",
                            "Run 'python nyaasi.py' once in terminal to authorize AniList and sync your list.",
                            critical=True,
                            desc_url="https://anilist.co",
                        )
                    return
                else:
                    logger.warning("AUTO_SELECT_MATCHED is enabled, but 0 AniList titles are loaded; continuing unfiltered without auto-selection.")
                    anilist_matcher = None
                    auto_select_active = False
            elif use_anilist and al_state == "stale_fallback":
                age_h = round(_LAST_ANILIST_LOAD_STATUS.get("cache_age_sec", 0) / 3600.0, 1)
                self._emit_ui_alarm(
                    "ANILIST_API_OUTAGE_OR_RATELIMIT",
                    "AniList live refresh failed ({0}); continuing with stale local cache (~{1}h old).".format(al_msg or "API error", age_h),
                    "Newly added AniList shows may be missing until AniList recovers or you re-run 'python nyaasi.py'.",
                    critical=False,
                    desc_url="https://anilist.co",
                )

        if query_processed:
            query = urlparse.quote_plus(query_processed)
        else:
            query = urlparse.quote_plus(DEFAULT_QUERY)
            logger.debug("Query resolved empty after token stripping. Using default composite query.")

        url = str("{0}/?f=0&c={1}&q={2}&s=id&o=desc".format(self.url, NYAA_CATEGORY, query))
        logger.debug("Constructed query baseline endpoint index URI: %s", url)

        page_cache = {}
        out_lock = threading.Lock()
        seen = set()
        abort_event = threading.Event()
        cancel_event = threading.Event()
        rate_ctrl = _AdaptiveRateController(self.parallel_fetches)
        alarm_emitted = {"done": False}
        advisory_near_misses = []
        advisory_new_seasons = {}
        state = {'shown': 0, 'selected': 0, 'pipe_closed': False}
        buffered_entries = []
        eff_pin_top = PIN_SELECTED_TO_TOP if inline_ops.get("pin_override") is None else bool(inline_ops["pin_override"])
        eff_dedup = bool(inline_ops.get("dedup"))
        eff_unwatched = bool(inline_ops.get("unwatched_only"))
        use_buffered_natural_sort = (bool(NATURAL_SORT_ORDER) or eff_dedup) and (bool(SHOW_RESULT_INDEX) or bool(auto_select_active) or bool(use_anilist) or eff_dedup)

        def trigger_critical_alarm(code, headline, action, desc_url=None):
            with out_lock:
                if alarm_emitted["done"]:
                    return
                alarm_emitted["done"] = True
            if ALARM_ABORT_ON_CRITICAL:
                abort_event.set()
            self._emit_ui_alarm(code, headline, action, critical=True, desc_url=desc_url)

        def deliver(each, real_ts):
            """Print one result (once). Works on a copy so the cached page keeps its real timestamp."""
            if state['pipe_closed'] or abort_event.is_set():
                return
            key = each.get('desc_link')
            with out_lock:
                if key in seen or state['pipe_closed'] or abort_event.is_set():
                    return
            if inline_ops.get("min_seeds") is not None:
                try:
                    if int(each.get("seeds", 0)) < int(inline_ops["min_seeds"]):
                        return
                except (TypeError, ValueError):
                    pass
            if inline_ops.get("min_size_bytes") is not None or inline_ops.get("max_size_bytes") is not None:
                sz_b = _parse_human_size_bytes(each.get("size", ""))
                if sz_b is not None:
                    if inline_ops.get("min_size_bytes") is not None and sz_b < inline_ops["min_size_bytes"]:
                        return
                    if inline_ops.get("max_size_bytes") is not None and sz_b > inline_ops["max_size_bytes"]:
                        return

            is_auto_selected = False
            match_meta = {}
            if anilist_matcher is not None:
                t_name = each.get('name', '')
                score, matched_term, match_meta = anilist_matcher.match_full_info(t_name)
                if use_anilist:
                    if score < anilist_matcher.threshold_pct or (eff_unwatched and not match_meta.get("is_unwatched", True)):
                        logger.debug("AniList SKIP (%.1f%% < %.1f%%): %s", score, anilist_matcher.threshold_pct, t_name)
                        if ENABLE_UNMATCHED_ADVISORY_ALARM:
                            if 80.0 <= score < anilist_matcher.threshold_pct:
                                with out_lock:
                                    if len(advisory_near_misses) < 5:
                                        advisory_near_misses.append((score, t_name, matched_term))
                            else:
                                blk_s, blk_title = anilist_matcher.detect_season_blocked_franchise(t_name)
                                if blk_s is not None and blk_title:
                                    with out_lock:
                                        advisory_new_seasons.setdefault((blk_title, blk_s), t_name)
                        with out_lock:
                            seen.add(key)
                        return
                    logger.debug("AniList MATCH (%.1f%% via '%s'): %s", score, matched_term, t_name)
                elif auto_select_active:
                    if score >= anilist_matcher.threshold_pct and (not eff_unwatched or match_meta.get("is_unwatched", True)):
                        is_auto_selected = True
                        logger.debug("AniList AUTO-SELECT (%.1f%% via '%s'): %s", score, matched_term, t_name)
            with out_lock:
                if key in seen or state['pipe_closed'] or abort_event.is_set():
                    return
                seen.add(key)
                item = dict(each)
                if real_ts > 0:
                    item['pub_date'] = real_ts
                    if self.show_nyaa_utc_time:
                        try:
                            item['pub_date'] = real_ts - time.localtime(real_ts).tm_gmtoff
                        except (AttributeError, OverflowError, OSError, ValueError):
                            pass
                if isinstance(item.get('name'), str) and '|' in item['name']:
                    item['name'] = item['name'].replace('|', ' ')
                raw_name = item.get('name', '')
                if ANILIST_SHOW_PROGRESS_BADGE and (is_auto_selected or use_anilist) and match_meta.get("progress"):
                    ep_tot = match_meta.get("episodes") or "?"
                    raw_name = "{0} [Ep {1}/{2}]".format(raw_name, match_meta["progress"], ep_tot)
                    item["name"] = raw_name
                if use_buffered_natural_sort:
                    buffered_entries.append((item, raw_name, bool(is_auto_selected), match_meta))
                    return
                if auto_select_active:
                    if is_auto_selected:
                        sel_num = _format_seq_number(state['selected'] + 1) if SHOW_RESULT_INDEX else None
                        sel_badge = _resolve_status_badge(match_meta.get("status"))
                        item['name'] = _format_auto_selected_name(raw_name, num_str=sel_num, badge=sel_badge, pin_top=eff_pin_top)
                elif SHOW_RESULT_INDEX:
                    seq_num = _format_seq_number(state['shown'] + 1)
                    item['name'] = "[{0}] {1}".format(seq_num, raw_name)
                try:
                    prettyPrinter(item)
                    state['shown'] += 1
                    if is_auto_selected or use_anilist:
                        state['selected'] += 1
                    if not first_result:
                        first_result.append(time.time() - t_start)
                except (BrokenPipeError, OSError) as e:
                    if isinstance(e, BrokenPipeError) or getattr(e, 'errno', None) in (errno.EPIPE, errno.EINVAL):
                        state['pipe_closed'] = True
                        logger.debug("Output pipe closed by qBittorrent (%s); stopping result emission.", str(e))
                    else:
                        logger.error("Skipping malformed entry '%s': %s", each.get('name'), str(e))
                except Exception as e:
                    logger.error("Skipping malformed entry '%s': %s", each.get('name'), str(e))

        def in_window(real_ts):
            if real_ts > 0:
                if max_ts is not None and real_ts > max_ts:
                    return False
                if min_ts is not None and real_ts < min_ts:
                    return False
            return True

        def emit(hits):
            """Print every in-range result of a page the moment it arrives, whatever order pages finish in."""
            if abort_event.is_set():
                return
            for each in hits:
                if abort_event.is_set():
                    break
                try:
                    real_ts = int(each.get('pub_date', -1))
                except (ValueError, TypeError):
                    real_ts = -1
                if in_window(real_ts):
                    deliver(each, real_ts)

        def get_page(page_num, attempts):
            """Fetch + parse a page (cached). Triggers critical UI alarm on outage/rate-limit/schema change."""
            if abort_event.is_set():
                return None
            if page_num in page_cache:
                return page_cache[page_num]
            target = url + "&p={}".format(page_num)
            last_err = ""
            mirrors = tuple(NYAA_MIRRORS) if NYAA_MIRRORS else (self.url,)
            for attempt in range(1, attempts + 1):
                if abort_event.is_set() or (NYAA_CANCEL_LOOKAHEAD and cancel_event.is_set()):
                    return None
                t_req = time.time()
                res = None
                try:
                    res = retrieve_url(target)
                    req_elapsed = time.time() - t_req
                    req_times.append(req_elapsed)
                    rate_ctrl.on_success()
                except Exception as e:
                    res = None
                    last_err = str(e)
                    req_elapsed = time.time() - t_req
                    if "429" in last_err or "Too Many Requests" in last_err:
                        w_s, new_w = rate_ctrl.on_rate_limit()
                        logger.warning("Nyaa.si rate-limit (429) on page %d; downshifted workers=%d, sleeping %.2fs.", page_num, new_w, w_s)
                        if attempt < attempts:
                            time.sleep(w_s)
                            continue
                    if len(mirrors) > 1 and not abort_event.is_set():
                        for mir in mirrors[1:]:
                            mir_url = target.replace(self.url, mir.rstrip("/"), 1)
                            try:
                                req_m = urllib.request.Request(mir_url, headers={"User-Agent": _ANILIST_USER_AGENT})
                                with urllib.request.urlopen(req_m, timeout=int(NYAA_REQUEST_TIMEOUT or 15)) as resp_m:
                                    res = resp_m.read().decode("utf-8", errors="replace")
                                logger.info("Mirror failover succeeded via %s for page %d.", mir, page_num)
                                break
                            except Exception as me:
                                last_err = str(me)
                if res is not None:
                    hits = self._parse_page(res)
                    # ALARM 3 & 4: Detect Cloudflare/rate-limit page or Nyaa.si HTML schema redesign
                    anom_code, anom_msg = _detect_nyaa_html_anomaly(res, hits)
                    if anom_code:
                        act = (
                            "Wait 30-60s, lower PARALLEL_FETCHES in nyaasi.py, or verify Nyaa.si in your browser."
                            if anom_code == "NYAA_OUTAGE_OR_RATELIMIT"
                            else "Nyaa.si changed its HTML layout or ISP/proxy injected a block page; check nyaasi_plugin.log and update nyaasi.py."
                        )
                        trigger_critical_alarm(anom_code, anom_msg, act, desc_url=target)
                        return None
                    logger.debug("Fetched page %d in %.2fs (%d entries).", page_num, req_elapsed, len(hits))
                    page_cache[page_num] = hits
                    emit(hits)
                    return hits
                if attempt < attempts:
                    time.sleep(0.5 * attempt)
            if attempts >= self.fetch_retries:
                trigger_critical_alarm(
                    "NYAA_OUTAGE_OR_RATELIMIT",
                    "Nyaa.si page {0} failed after {1} attempts ({2}). Fetch stopped to prevent incomplete results.".format(
                        page_num, attempts, last_err or "HTTP/network error"
                    ),
                    "Check internet/DPI bypass/Nyaa.si status or lower PARALLEL_FETCHES in nyaasi.py.",
                    desc_url=target,
                )
            return None

        workers = max(1, int(self.parallel_fetches))
        futures = {}

        def request(page_num):
            """Start (or reuse) a background download of a page. One download per page, ever."""
            if abort_event.is_set():
                return lambda: None
            if page_num not in futures:
                futures[page_num] = _spawn(get_page, page_num, 1)
            return futures[page_num]

        def oldest_of(hits):
            """Oldest timestamp on a page; 0 for an empty page; None if unknown/failed."""
            if hits is None:
                return None
            if not hits:
                return 0
            stamps = []
            for h in hits:
                try:
                    ts = int(h.get('pub_date', -1))
                except (ValueError, TypeError):
                    continue
                if ts > 0:
                    stamps.append(ts)
            return min(stamps) if stamps else None

        def scan(pages):
            pages = [p for p in pages if 1 <= p <= self.max_pages]
            for p in pages:
                if abort_event.is_set():
                    return None, None
                request(p)
            last_newer = None
            for p in pages:
                if abort_event.is_set():
                    return last_newer, None
                oldest = oldest_of(futures[p]())
                if oldest is not None and oldest > max_ts:
                    last_newer = p
                else:
                    return last_newer, p
            return last_newer, None

        def find_start_page():
            if max_ts is None or abort_event.is_set():
                return 1
            newer, hi = 0, None

            def stamps_of(page_num):
                out = []
                for h in page_cache.get(page_num) or []:
                    try:
                        t = int(h.get('pub_date', -1))
                    except (ValueError, TypeError):
                        continue
                    if t > 0:
                        out.append(t)
                return out

            def estimate_page():
                top, bottom = stamps_of(1), stamps_of(newer)
                if not top or not bottom or max(top) <= min(bottom):
                    return None
                pages_per_sec = newer / float(max(top) - min(bottom))
                return int(newer + (min(bottom) - max_ts) * pages_per_sec) + 1

            wave = list(range(1, workers + 1))
            estimated = False
            while wave and not abort_event.is_set():
                wave = [p for p in wave if p <= self.max_pages]
                if not wave:
                    break
                last_newer, first_not_newer = scan(wave)
                if last_newer is not None:
                    newer = last_newer
                if first_not_newer is not None:
                    hi = first_not_newer
                    break
                if not estimated:
                    estimated = True
                    est = estimate_page()
                    if est:
                        start = max(newer + 1, est - workers // 2)
                        wave = list(range(start, start + workers))
                        continue
                wave = [newer * 2, newer * 4, newer * 8, newer * 16]
            if hi is None:
                return newer + 1
            while hi - newer > 1 and not abort_event.is_set():
                gap = hi - newer - 1
                k = min(gap, max(1, workers - 1))
                picks = sorted({newer + (j * (gap + 1)) // (k + 1) for j in range(1, k + 1)} - {newer, hi})
                if not picks:
                    break
                last_newer, first_not_newer = scan(picks)
                if last_newer is not None:
                    newer = last_newer
                if first_not_newer is not None:
                    hi = first_not_newer
            logger.debug("Seek complete: starting at page %d", hi)
            return hi

        stop_searching = False
        pending = {}

        t_seek_start = time.time()
        first_page = find_start_page()
        t_seek = time.time() - t_seek_start
        next_submit = first_page
        next_process = first_page

        while not stop_searching and not abort_event.is_set() and next_process <= self.max_pages:
            while len(pending) < workers and next_submit <= self.max_pages and not abort_event.is_set():
                pending[next_submit] = request(next_submit)
                next_submit += 1

            p_num = next_process
            hits = pending.pop(p_num)()
            if hits is None and not abort_event.is_set():
                hits = get_page(p_num, self.fetch_retries)
            if hits is None:
                if not abort_event.is_set():
                    trigger_critical_alarm(
                        "NYAA_OUTAGE_OR_RATELIMIT",
                        "Page {0} could not be retrieved after {1} attempts. Fetch stopped.".format(p_num, self.fetch_retries),
                        "Check Nyaa.si availability or lower PARALLEL_FETCHES in nyaasi.py.",
                        desc_url=url + "&p={0}".format(p_num),
                    )
                break

            logger.debug("Processing %d entries from page %d", len(hits), p_num)
            for each in hits:
                if abort_event.is_set():
                    break
                try:
                    real_ts = int(each.get('pub_date', -1))
                except (ValueError, TypeError):
                    real_ts = -1

                if real_ts > 0:
                    if max_ts is not None and real_ts > max_ts:
                        continue
                    if min_ts is not None and real_ts < min_ts:
                        logger.debug("Entry '%s' [%d] is older than the lower bound [%d]; ending search.", each.get('name'), real_ts, min_ts)
                        stop_searching = True
                        if NYAA_CANCEL_LOOKAHEAD:
                            cancel_event.set()
                        break

                deliver(each, real_ts)

            if stop_searching or abort_event.is_set():
                break
            if len(hits) < 75:
                logger.debug("Page %d returned %d entries (<75): last page.", p_num, len(hits))
                break
            next_process += 1

        # Emit buffered entries in exact Windows Explorer Natural Naming Sort Order
        if use_buffered_natural_sort and buffered_entries and not abort_event.is_set():
            work_entries = _dedup_entries_by_group(buffered_entries) if eff_dedup else buffered_entries
            if auto_select_active:
                matched_buf = _windows_natural_sort([e for e in work_entries if e[2]], key_fn=lambda e: e[1]) if NATURAL_SORT_ORDER else [e for e in work_entries if e[2]]
                unmatched_buf = _windows_natural_sort([e for e in work_entries if not e[2]], key_fn=lambda e: e[1]) if NATURAL_SORT_ORDER else [e for e in work_entries if not e[2]]
                ordered_entries = matched_buf + unmatched_buf
                total_numbered = len(matched_buf)
            else:
                ordered_entries = _windows_natural_sort(work_entries, key_fn=lambda e: e[1]) if NATURAL_SORT_ORDER else work_entries
                total_numbered = len(ordered_entries)

            for item, raw_name, is_sel, m_meta in ordered_entries:
                if state['pipe_closed'] or abort_event.is_set():
                    break
                if auto_select_active:
                    if is_sel:
                        num_str = _format_seq_number(state['selected'] + 1, total_numbered) if SHOW_RESULT_INDEX else None
                        sel_badge = _resolve_status_badge((m_meta or {}).get("status"))
                        item['name'] = _format_auto_selected_name(raw_name, num_str=num_str, badge=sel_badge, pin_top=eff_pin_top)
                elif SHOW_RESULT_INDEX:
                    num_str = _format_seq_number(state['shown'] + 1, total_numbered)
                    item['name'] = "[{0}] {1}".format(num_str, raw_name)
                try:
                    prettyPrinter(item)
                    state['shown'] += 1
                    if is_sel or use_anilist:
                        state['selected'] += 1
                    if not first_result:
                        first_result.append(time.time() - t_start)
                except (BrokenPipeError, OSError) as e:
                    if isinstance(e, BrokenPipeError) or getattr(e, 'errno', None) in (errno.EPIPE, errno.EINVAL):
                        state['pipe_closed'] = True
                        logger.debug("Output pipe closed by qBittorrent (%s); stopping result emission.", str(e))
                    else:
                        logger.error("Skipping malformed entry '%s': %s", raw_name, str(e))
                except Exception as e:
                    logger.error("Skipping malformed entry '%s': %s", raw_name, str(e))

        # ALARM 6 (Advisory): Surface any close near-misses (80%..89.9%) or un-added franchise seasons
        if ENABLE_UNMATCHED_ADVISORY_ALARM and not abort_event.is_set() and use_anilist and anilist_matcher is not None:
            if advisory_near_misses:
                sample = "; ".join("{0} ({1:.0f}% vs {2})".format(nm[:45], sc, trm[:30]) for sc, nm, trm in advisory_near_misses[:3])
                self._emit_ui_alarm(
                    "UNMATCHED_NEAR_MISS",
                    "{0} skipped release(s) scored 80%-89.9%: {1}".format(len(advisory_near_misses), sample),
                    "If one is your show, add it to ANILIST_CUSTOM_ALIASES in nyaasi.py.",
                    critical=False,
                )
            if advisory_new_seasons:
                sample_ns = ", ".join("{0} S{1:02d}".format(bt, bs) for (bt, bs) in sorted(advisory_new_seasons.keys())[:4])
                self._emit_ui_alarm(
                    "NEW_SEASON_NOT_IN_ANILIST",
                    "Skipped {0} franchise season(s) not on your AniList ({1}).".format(len(advisory_new_seasons), sample_ns),
                    "Add those season(s) to AniList (CURRENT/PLANNING) to include them automatically.",
                    critical=False,
                    desc_url="https://anilist.co",
                )

        total = time.time() - t_start
        reqs = list(req_times)
        logger.info("Search done in %.2fs | al_load %.2fs | seek %.2fs | first result at %s | %d results | al=%s | aborted=%s | q='%s' | %d requests, avg %.2fs, slowest %.2fs",
                    total, t_al_load, t_seek,
                    ("%.2fs" % first_result[0]) if first_result else "n/a",
                    state['shown'], "ON" if use_anilist else "OFF",
                    "YES" if abort_event.is_set() else "NO",
                    query_processed if query_processed else "<DEFAULT>",
                    len(reqs),
                    (sum(reqs) / len(reqs)) if reqs else 0.0,
                    max(reqs) if reqs else 0.0)



# ============================================================================
#  DOMAIN 5 & 6: SELF-DIAGNOSTICS (--doctor), TITLE DEBUGGER (--test) &
#  SELF-CONTAINED CONTROL CENTER GUI + CENTRALIZED LOG VIEWER
# ============================================================================

_CONTROL_CENTER_HTML_GZ_B64 = (
    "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"
)
_LOG_LINE_RE = re.compile(r'^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2},\d{3})\s+\[([A-Z]+)\]\s+(.*)$')


def _get_log_file_path():
    if _LOG_HUB is not None and _LOG_HUB.path:
        return _LOG_HUB.path
    for h in logger.handlers:
        bf = getattr(h, "baseFilename", None)
        if bf:
            return bf
    return _find_data_file("nyaasi_plugin.log")


def _read_parsed_logs(level_filter="ALL", query="", tail=400):
    if _LOG_HUB is not None:
        return _LOG_HUB.query_entries(levels=level_filter, query=query, tail=tail)
    return {"path": _get_log_file_path(), "filename": "", "size_bytes": 0, "total_lines": 0, "counts": {}, "checkpoints": 0, "entries": []}


def run_doctor():
    """Run full self-diagnostics across Python, Win32 APIs, DPAPI, Config, AniList, Mirrors, and Logs."""
    _load_external_config()
    checks = []
    checks.append({
        "name": "Python Runtime",
        "status": "PASS",
        "detail": "{0} on {1}".format(sys.version.split()[0], sys.platform),
    })
    if os.name == "nt":
        checks.append({
            "name": "Windows Explorer Natural Sort (StrCmpLogicalW)",
            "status": "PASS" if _WIN_STRCMP_LOGICAL is not None else "WARN",
            "detail": "shlwapi.dll::StrCmpLogicalW active" if _WIN_STRCMP_LOGICAL is not None else "Using fallback natural sort",
        })
        dpapi_ok = False
        try:
            probe = _dpapi_protect("nyaasi-doctor-probe")
            dpapi_ok = (probe is not None and _dpapi_unprotect(probe) == "nyaasi-doctor-probe")
        except Exception:
            dpapi_ok = False
        checks.append({
            "name": "Windows DPAPI Token Encryption (crypt32.dll)",
            "status": "PASS" if dpapi_ok else "WARN",
            "detail": "CryptProtectData/CryptUnprotectData round-trip verified" if dpapi_ok else "DPAPI unavailable",
        })
    else:
        checks.append({"name": "Platform Collation", "status": "PASS", "detail": "POSIX natural sort fallback active"})

    cfg_path = _find_data_file(ANILIST_CONFIG_FILENAME)
    checks.append({
        "name": "External Config (nyaasi_config.json)",
        "status": "PASS",
        "detail": "{0} ({1} active overrides)".format(cfg_path, len(_ACTIVE_CONFIG_OVERRIDES)),
    })

    auth_path = _find_data_file(ANILIST_AUTH_FILENAME)
    auth = _load_auth_payload(auth_path)
    checks.append({
        "name": "AniList OAuth2 Token",
        "status": "PASS" if (auth and auth.get("access_token")) else "WARN",
        "detail": "Authorized as {0} (DPAPI={1})".format(auth.get("username") or "user", bool(auth.get("dpapi_protected"))) if (auth and auth.get("access_token")) else "No saved token (run Sync/Authorize)",
    })

    cache_path = _find_data_file(ANILIST_CACHE_FILENAME)
    cache = _read_json_file(cache_path)
    if cache and isinstance(cache.get("all_titles"), list):
        age_s = int(max(0, time.time() - float(cache.get("fetched_at", 0))))
        checks.append({
            "name": "AniList Title Cache",
            "status": "PASS",
            "detail": "{0} anime, {1} titles (age {2}s, TTL {3}s)".format(
                cache.get("anime_count", 0), len(cache["all_titles"]), age_s, ANILIST_CACHE_TTL
            ),
        })
    else:
        checks.append({"name": "AniList Title Cache", "status": "WARN", "detail": "Cache missing or empty"})

    log_path = _get_log_file_path()
    log_sz = os.path.getsize(log_path) if os.path.isfile(log_path) else 0
    checks.append({
        "name": "Centralized Logger",
        "status": "PASS",
        "detail": "Level={0}, Redact={1}, Size={2:.1f} KB ({3})".format(
            LOG_LEVEL, LOG_REDACT_SECRETS, log_sz / 1024.0, os.path.basename(log_path)
        ),
    })

    overall = "PASS" if all(c["status"] == "PASS" for c in checks) else ("FAIL" if any(c["status"] == "FAIL" for c in checks) else "WARN")
    return {"overall": overall, "version": "4.5.0", "checks": checks}


def run_title_test(torrent_title):
    """Debug how nyaasi.py v4.0 parses and scores a single torrent title against your AniList cache."""
    _load_external_config()
    cache_path = _find_data_file(ANILIST_CACHE_FILENAME)
    cache = _read_json_file(cache_path) or {}
    matcher = AniListTitleMatcher(cache)
    head, core, full, segs = _extract_torrent_surfaces(torrent_title)
    season = _extract_season_number_from_torrent(torrent_title)
    ep = _extract_episode_number_from_torrent(torrent_title)
    grp = _extract_release_group(torrent_title)
    sc, term, meta = matcher.match_full_info(torrent_title)
    matched = bool(sc >= matcher.threshold_pct)
    return {
        "input_title": torrent_title,
        "matched": matched,
        "score_pct": round(sc, 2),
        "threshold_pct": matcher.threshold_pct,
        "matched_via": term,
        "release_group": grp,
        "detected_season": season,
        "detected_episode": ep,
        "anilist_meta": meta,
        "formatted_preview": _format_auto_selected_name(torrent_title, _format_seq_number(1, 37), _resolve_status_badge(meta.get("status"))) if matched else torrent_title,
        "surfaces": {"head": head, "core": core, "segments": segs},
    }



# ============================================================================
#  DOMAIN 5: AUTO-DOWNLOADER, OPTIONAL SUPERSEDE, AUTO-STOP SEEDING & WINSW
# ============================================================================

_SEEDING_STATES = frozenset({"uploading", "stalledUP", "queuedUP", "forcedUP", "checkingUP"})
_WINSW_DOWNLOAD_URL = "https://github.com/winsw/winsw/releases/download/v2.15.0/WinSW-x64.exe"
_STREAM_SOURCE_RE = re.compile(r"\b(AMZN|NF|NETFLIX|CR|CRUNCHYROLL|DSNP|DISNEY|ADN|HIDIVE|BILI|BILIBILI|ABEMA|AT-X|SENTAI|HULU|ADN)\b", re.I)
_CODEC_HEVC_RE = re.compile(r"\b(HEVC|H\.?265|x265)\b", re.I)
_CODEC_AVC_RE = re.compile(r"\b(AVC|H\.?264|x264)\b", re.I)
_AUDIO_MULTI_RE = re.compile(r"\b(MULTi|Multi-Audio)\b", re.I)
_AUDIO_DUAL_RE = re.compile(r"\b(DUAL|Dual-Audio)\b", re.I)
_AUDIO_JPN_RE = re.compile(r"\b(JPN|Japanese)\b", re.I)
_REV_REPACK_RE = re.compile(r"\b(REPACK|PROPER)(\d*)\b", re.I)
_REV_V_RE = re.compile(r"(?:\b|(?<=\d))v([2-9])\b", re.I)
_CRC32_BRACKET_RE = re.compile(r"\[([0-9A-Fa-f]{8})\]")
_BTIH_RE = re.compile(r"btih:([0-9A-Fa-f]{40}|[A-Za-z2-7]{32})", re.I)


def _extract_infohash_from_link(link):
    m = _BTIH_RE.search(str(link or ""))
    if not m:
        return ""
    raw = m.group(1)
    if len(raw) == 40:
        return raw.lower()
    try:
        return base64.b32decode(raw.upper()).hex().lower()
    except Exception:
        return raw.lower()


def _parse_release_slot(torrent_name, match_info=None):
    """Build a canonical Release Slot key separating multi-group/encode variants while colliding REPACKs & CRC32 swaps."""
    name = str(torrent_name or "")
    info = match_info or {}
    media_id = int(info.get("id") or info.get("media_id") or 0)
    if media_id <= 0:
        core_key = _normalize_title_text(info.get("matched_term") or name)[:48]
    else:
        core_key = str(media_id)

    ep = info.get("torrent_ep")
    if ep is None:
        ep = _extract_episode_number_from_torrent(name)

    group = (_extract_release_group(name) or "unknown").lower()

    ms = _STREAM_SOURCE_RE.search(name)
    src_tok = ms.group(1).upper() if ms else "GENERIC"
    src_map = {"NETFLIX": "NF", "CRUNCHYROLL": "CR", "DISNEY": "DSNP", "BILIBILI": "BILI"}
    stream_source = src_map.get(src_tok, src_tok)

    if _CODEC_HEVC_RE.search(name):
        codec = "HEVC"
    elif _CODEC_AVC_RE.search(name):
        codec = "AVC"
    else:
        codec = "DEFAULT"

    if _AUDIO_MULTI_RE.search(name):
        audio = "MULTI"
    elif _AUDIO_DUAL_RE.search(name):
        audio = "DUAL"
    elif _AUDIO_JPN_RE.search(name):
        audio = "JPN"
    else:
        audio = "DEFAULT"

    rev_rank = 0
    rm = _REV_REPACK_RE.search(name)
    if rm:
        num = int(rm.group(2)) if rm.group(2) else 1
        rev_rank = max(rev_rank, 10 * num)
    vm = _REV_V_RE.search(name)
    if vm:
        rev_rank = max(rev_rank, int(vm.group(1)))

    cm = _CRC32_BRACKET_RE.search(name)
    crc32 = cm.group(1).upper() if cm else ""

    slot_key = "{0}|ep:{1}|{2}|{3}|{4}|{5}".format(
        core_key, ep if ep is not None else "batch", group, stream_source, codec, audio
    )
    return {
        "slot_key": slot_key,
        "media_id": media_id,
        "episode": ep,
        "group": group,
        "stream_source": stream_source,
        "codec": codec,
        "audio_profile": audio,
        "revision_rank": rev_rank,
        "crc32": crc32,
    }


def _is_superseding_release(old_rec, new_rec):
    """Return True if new_rec supersedes old_rec on the same canonical release slot."""
    if not old_rec or not new_rec:
        return False
    old_hash = (old_rec.get("infohash") or "").lower()
    new_hash = (new_rec.get("infohash") or "").lower()
    if old_hash and new_hash and old_hash == new_hash:
        return False
    if (old_rec.get("name") or "").strip() == (new_rec.get("name") or "").strip():
        return False
    old_rev = int(old_rec.get("revision_rank") or 0)
    new_rev = int(new_rec.get("revision_rank") or 0)
    if new_rev > old_rev:
        return True
    old_crc = (old_rec.get("crc32") or "").upper()
    new_crc = (new_rec.get("crc32") or "").upper()
    old_ts = int(old_rec.get("pub_ts") or 0)
    new_ts = int(new_rec.get("pub_ts") or 0)
    if old_crc and new_crc and old_crc != new_crc and new_ts >= old_ts:
        return True
    return False


class QBittorrentWebAPIClient(object):
    """Zero-dependency qBittorrent WebUI API v2 client (v5+ /stop with automatic v4 /pause fallback)."""

    def __init__(self, base_url=None, username=None, password=None, timeout=15):
        self.base_url = str(base_url or AUTODL_QBT_URL or "http://127.0.0.1:8080").rstrip("/")
        self.username = AUTODL_QBT_USERNAME if username is None else str(username)
        self.password = AUTODL_QBT_PASSWORD if password is None else str(password)
        self.timeout = int(timeout)
        self._jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))
        self._logged_in = False
        self._verified_categories = set()

    def _request(self, method, path, data=None, content_type=None, retry_auth=True):
        url = self.base_url + path
        headers = {"User-Agent": "NyaasiControlCenter/4.5.0", "Origin": self.base_url, "Referer": self.base_url + "/"}
        body = None
        if data is not None:
            if isinstance(data, dict):
                body = urllib.parse.urlencode(data).encode("utf-8")
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                body = data
                if content_type:
                    headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code == 403 and retry_auth and self.username:
                self._logged_in = False
                self.login()
                return self._request(method, path, data=data, content_type=content_type, retry_auth=False)
            return e.code, e.read().decode("utf-8", errors="replace")

    def login(self):
        # Probe /api/v2/app/version first: if localhost/whitelisted-IP auth bypass is enabled,
        # qBittorrent responds HTTP 200 immediately without needing /api/v2/auth/login.
        probe_code, probe_txt = self._request("GET", "/api/v2/app/version", retry_auth=False)
        if probe_code == 200 and probe_txt.strip():
            self._logged_in = True
            return True
        if not self.username:
            self._logged_in = True
            return True
        code, txt = self._request(
            "POST", "/api/v2/auth/login",
            data={"username": self.username, "password": self.password},
            retry_auth=False,
        )
        # qBittorrent v5.x returns HTTP 204 No Content on /api/v2/auth/login when localhost bypass is active
        if (code == 200 and "Ok" in txt) or code == 204:
            self._logged_in = True
            return True
        raise RuntimeError("qBittorrent WebUI login failed (HTTP {0}: {1})".format(code, txt.strip()))

    def ensure_login(self):
        if not self._logged_in:
            self.login()

    def test_connection(self):
        try:
            self.ensure_login()
            c1, qver = self._request("GET", "/api/v2/app/version")
            if c1 != 200:
                return {"ok": False, "error": "HTTP {0} on /api/v2/app/version".format(c1)}
            _, wver = self._request("GET", "/api/v2/app/webapiVersion")
            torrents = self.list_torrents()
            seeding = [t for t in torrents if t.get("state") in _SEEDING_STATES]
            return {
                "ok": True,
                "qbt_version": qver.strip(),
                "webapi_version": wver.strip(),
                "torrent_count": len(torrents),
                "seeding_count": len(seeding),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def list_torrents(self, status_filter=None):
        self.ensure_login()
        qs = "?filter=" + urllib.parse.quote(status_filter) if status_filter else ""
        code, txt = self._request("GET", "/api/v2/torrents/info" + qs)
        if code != 200:
            raise RuntimeError("qBittorrent /api/v2/torrents/info failed (HTTP {0})".format(code))
        return json.loads(txt) if txt.strip() else []

    def stop_torrents(self, hashes):
        if not hashes:
            return True
        self.ensure_login()
        joined = "|".join(hashes)
        code, txt = self._request("POST", "/api/v2/torrents/stop", data={"hashes": joined})
        if code == 404:
            code, txt = self._request("POST", "/api/v2/torrents/pause", data={"hashes": joined})
        if code != 200:
            raise RuntimeError("Failed to stop torrents (HTTP {0}: {1})".format(code, txt.strip()))
        return True

    def stop_all_seeding_torrents(self):
        torrents = self.list_torrents()
        seeding = [t for t in torrents if t.get("state") in _SEEDING_STATES]
        hashes = [t.get("hash") for t in seeding if t.get("hash")]
        if hashes:
            self.stop_torrents(hashes)
            logger.info("[Auto-Stop Seeding] Stopped %d seeding torrent(s): %s", len(hashes), [t.get("name", "")[:60] for t in seeding[:8]])
        return {
            "ok": True,
            "checked": len(torrents),
            "stopped_count": len(hashes),
            "stopped": [{"hash": t.get("hash"), "name": t.get("name"), "state": t.get("state")} for t in seeding],
        }

    def ensure_category(self, category, save_path=""):
        cat = str(category or "").strip()
        if not cat:
            return True
        if cat in self._verified_categories:
            return True
        self.ensure_login()
        code, txt = self._request("GET", "/api/v2/torrents/categories")
        if code == 200 and txt.strip():
            try:
                cats = json.loads(txt)
                if isinstance(cats, dict) and cat in cats:
                    self._verified_categories.add(cat)
                    return True
            except Exception:
                pass
        c2, t2 = self._request(
            "POST",
            "/api/v2/torrents/createCategory",
            data={"category": cat, "savePath": str(save_path or "")},
        )
        if c2 in (200, 409):
            self._verified_categories.add(cat)
            if c2 == 200:
                logger.info("[Auto-DL] Auto-created missing qBittorrent category %r", cat)
            return True
        logger.warning("[Auto-DL] Could not ensure qBittorrent category %r (HTTP %s: %s)", cat, c2, t2.strip())
        return False

    def get_existing_infohashes(self):
        hashes = set()
        for t in (self.list_torrents() or []):
            for hk in ("hash", "infohash_v1", "infohash_v2"):
                hv = str(t.get(hk) or "").strip().lower()
                if hv:
                    hashes.add(hv)
        return hashes

    def has_torrent(self, infohash):
        ih = str(infohash or "").strip().lower()
        if not ih:
            return False
        self.ensure_login()
        code, txt = self._request("GET", "/api/v2/torrents/info?hashes=" + urllib.parse.quote(ih))
        if code == 200 and txt.strip():
            try:
                arr = json.loads(txt)
                return isinstance(arr, list) and len(arr) > 0
            except Exception:
                return False
        return False

    def add_torrent(self, url_or_magnet, category="", save_path="", tags=""):
        self.ensure_login()
        if category:
            self.ensure_category(category, save_path=save_path)
        boundary = "----NyaasiBoundary" + secrets.token_hex(8)
        parts = []
        fields = {"urls": str(url_or_magnet)}
        if category:
            fields["category"] = str(category)
        if save_path:
            fields["savepath"] = str(save_path)
        if tags:
            fields["tags"] = str(tags)
        for k, v in fields.items():
            parts.append(("--{0}\r\nContent-Disposition: form-data; name=\"{1}\"\r\n\r\n{2}\r\n").format(boundary, k, v).encode("utf-8"))
        parts.append(("--{0}--\r\n").format(boundary).encode("utf-8"))
        body = b"".join(parts)
        code, txt = self._request("POST", "/api/v2/torrents/add", data=body, content_type="multipart/form-data; boundary=" + boundary)
        if code == 409:
            ih = _extract_infohash_from_link(url_or_magnet)
            if ih and (self.has_torrent(ih) or ih.lower() in self.get_existing_infohashes()):
                return "already_in_qbt"
        if code != 200:
            raise RuntimeError("Failed to add torrent (HTTP {0}: {1})".format(code, txt.strip()))
        return True

    def add_tags(self, hashes, tags):
        if not hashes or not tags:
            return True
        self.ensure_login()
        code, txt = self._request("POST", "/api/v2/torrents/addTags", data={"hashes": "|".join(hashes), "tags": str(tags)})
        if code != 200:
            raise RuntimeError("addTags failed (HTTP {0}: {1})".format(code, txt.strip()))
        return True

    def set_category(self, hashes, category, chunk_size=500):
        if not hashes:
            return 0
        self.ensure_login()
        cat = str(category or "").strip()
        if cat:
            self.ensure_category(cat)
        chunks = 0
        step = max(1, int(chunk_size or 500))
        for i in range(0, len(hashes), step):
            batch = hashes[i:i + step]
            code, txt = self._request(
                "POST",
                "/api/v2/torrents/setCategory",
                data={"hashes": "|".join(batch), "category": cat},
            )
            if code != 200:
                raise RuntimeError("setCategory failed (HTTP {0}: {1})".format(code, txt.strip()))
            chunks += 1
        return chunks

    def set_location(self, hashes, location):
        if not hashes or not location:
            return True
        self.ensure_login()
        code, txt = self._request("POST", "/api/v2/torrents/setLocation", data={"hashes": "|".join(hashes), "location": str(location)})
        if code != 200:
            raise RuntimeError("setLocation failed (HTTP {0}: {1})".format(code, txt.strip()))
        return True

    def delete_torrents(self, hashes, delete_files=False):
        if not hashes:
            return True
        self.ensure_login()
        code, txt = self._request("POST", "/api/v2/torrents/delete", data={"hashes": "|".join(hashes), "deleteFiles": "true" if delete_files else "false"})
        if code != 200:
            raise RuntimeError("delete failed (HTTP {0}: {1})".format(code, txt.strip()))
        return True


def _load_autodl_state(state_path=None):
    path = state_path or _find_data_file(AUTODL_STATE_FILENAME)
    data = _read_json_file(path)
    if not isinstance(data, dict):
        return {"version": 1, "slots": {}, "last_run_utc": 0, "total_superseded": 0}
    data.setdefault("slots", {})
    data.setdefault("total_superseded", 0)
    return data


def _save_autodl_state(state, state_path=None):
    path = state_path or _find_data_file(AUTODL_STATE_FILENAME)
    lock_path = path + ".lock"
    with _cross_process_lock(lock_path, timeout_sec=10.0):
        _atomic_write_json(path, state, restrict_perms=False)
    return path


def stop_all_seeding_now(client=None):
    try:
        cli = client or QBittorrentWebAPIClient()
        return cli.stop_all_seeding_torrents()
    except Exception as exc:
        logger.error("[Auto-Stop Seeding] Failed: %s", exc)
        return {"ok": False, "error": str(exc), "stopped_count": 0}


def scan_and_categorize_all_torrents(category=None, client=None):
    """Scan all torrents in qBittorrent and assign them to the configured AUTODL_QBT_CATEGORY."""
    try:
        _load_external_config()
        target_cat = str(category if category is not None else (AUTODL_QBT_CATEGORY or "My Anime")).strip() or "My Anime"
        cli = client or QBittorrentWebAPIClient()
        cli.ensure_category(target_cat)
        torrents = cli.list_torrents() or []
        to_update = []
        already = 0
        for t in torrents:
            h = str(t.get("hash") or "").strip()
            if not h:
                continue
            if str(t.get("category") or "").strip() == target_cat:
                already += 1
            else:
                to_update.append(h)
        chunks = cli.set_category(to_update, target_cat) if to_update else 0
        logger.info(
            "[Download Manager] Scanned %d torrent(s); assigned %d to category %r (%d already categorized, %d batch(es)).",
            len(torrents), len(to_update), target_cat, already, chunks
        )
        return {
            "ok": True,
            "category": target_cat,
            "total_scanned": len(torrents),
            "already_categorized": already,
            "updated_count": len(to_update),
            "chunks_sent": chunks,
        }
    except Exception as exc:
        logger.error("[Download Manager] Bulk category scan failed: %s", exc)
        return {"ok": False, "error": str(exc), "total_scanned": 0, "updated_count": 0}


def _fetch_url_standalone(url, timeout=None):
    """Pure-stdlib Nyaa.si page fetcher (works in headless --daemon / WinSW service without qBittorrent helpers)."""
    to = int(timeout or NYAA_REQUEST_TIMEOUT or 15)
    retries = max(1, int(FETCH_RETRIES or 3))
    base_delay = float(NYAA_BACKOFF_BASE_SEC or 0.5)
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    "Accept-Encoding": "gzip",
                },
            )
            with urllib.request.urlopen(req, timeout=to) as resp:
                raw = resp.read()
                if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", errors="replace")
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(base_delay * (2 ** attempt))
    logger.warning("[Auto-DL] Standalone fetch failed for %s: %s", url, last_err)
    return ""


def _fetch_nyaa_entries_for_autodl(query, lookback_hours=48):
    """Fetch live Nyaa.si entries within the rolling UTC lookback window using pure-stdlib HTTP + plugin parser."""
    engine = nyaasi()
    now_ts = int(time.time())
    min_ts = now_ts - max(1, int(lookback_hours)) * 3600
    encoded_q = urllib.parse.quote_plus(str(query or DEFAULT_QUERY))
    mirrors = list(NYAA_MIRRORS) if NYAA_MIRRORS else [engine.url]
    collected = []
    for page in range(1, min(15, int(MAX_PAGES)) + 1):
        html_text = ""
        for mirror in mirrors:
            m_base = str(mirror).rstrip("/")
            url = "{0}/?f=0&c={1}&q={2}&s=id&o=desc{3}".format(
                m_base, NYAA_CATEGORY, encoded_q, "" if page == 1 else "&p={0}".format(page)
            )
            html_text = _fetch_url_standalone(url)
            if html_text:
                break
        if not html_text:
            break
        hits = engine._parse_page(html_text)
        if not hits:
            break
        reached_old = False
        for item in hits:
            ts = int(item.get("pub_date") or 0)
            if ts and ts < min_ts:
                reached_old = True
                continue
            collected.append(item)
        if reached_old:
            break
    return collected


def run_autodl_cycle(dry_run=False, client=None, entries_override=None, matcher_override=None, state_path=None):
    """Execute one zero-future-error Auto-Downloader + Optional Supersede + Auto-Stop Seeding cycle."""
    _load_external_config()
    now_ts = int(time.time())
    logger.info("[Auto-DL] Starting cycle (dry_run=%s, query=%r, lookback=%sh, qbt=%s)",
                bool(dry_run), AUTODL_QUERY, AUTODL_LOOKBACK_HOURS, AUTODL_QBT_URL)
    state = _load_autodl_state(state_path)
    slots = state["slots"]

    matcher = matcher_override
    if matcher is None:
        cache_path = _find_data_file(ANILIST_CACHE_FILENAME)
        cache_data = _read_json_file(cache_path)
        if not cache_data:
            err = "AniList cache not found ({0}). Click 'Sync AniList Now' or copy nyaasi_anilist_cache.json into this folder first.".format(cache_path)
            logger.error("[Auto-DL] %s", err)
            return {"ok": False, "error": err}
        matcher = AniListTitleMatcher(cache_data)

    try:
        entries = list(entries_override) if entries_override is not None else _fetch_nyaa_entries_for_autodl(AUTODL_QUERY, AUTODL_LOOKBACK_HOURS)
    except Exception as exc:
        err = "Nyaa.si fetch failed: " + str(exc)
        logger.error("[Auto-DL] %s", err)
        return {"ok": False, "error": err}

    cli = client or (None if dry_run else QBittorrentWebAPIClient())
    existing_hashes = set()
    if not dry_run and cli is not None:
        try:
            if hasattr(cli, "get_existing_infohashes"):
                existing_hashes = cli.get_existing_infohashes()
            elif hasattr(cli, "list_torrents"):
                for _t in (cli.list_torrents() or []):
                    for _hk in ("hash", "infohash_v1", "infohash_v2"):
                        _hv = str(_t.get(_hk) or "").strip().lower()
                        if _hv:
                            existing_hashes.add(_hv)
        except Exception as exc:
            logger.warning("[Auto-DL] Could not pre-fetch existing qBittorrent infohashes: %s", exc)
    added = []
    already_in_qbt = []
    superseded = []
    deferred = []
    errors = []
    skipped = 0

    for item in entries:
        raw_name = item.get("name") or ""
        matched, score, meta = matcher.match_full_info(raw_name)
        if not matched:
            skipped += 1
            continue
        if ANILIST_UNWATCHED_ONLY and meta.get("is_watched"):
            skipped += 1
            continue

        pub_ts = int(item.get("pub_date") or now_ts)
        if AUTODL_GRAB_DELAY_SEC > 0 and (now_ts - pub_ts) < int(AUTODL_GRAB_DELAY_SEC):
            deferred.append({"name": raw_name, "wait_sec": int(AUTODL_GRAB_DELAY_SEC) - (now_ts - pub_ts)})
            continue

        slot = _parse_release_slot(raw_name, meta)
        slot_key = slot["slot_key"]
        link = item.get("link") or ""
        infohash = item.get("infohash") or _extract_infohash_from_link(link)
        new_rec = {
            "name": raw_name,
            "link": link,
            "infohash": infohash,
            "pub_ts": pub_ts,
            "added_utc": now_ts,
            "revision_rank": slot["revision_rank"],
            "crc32": slot["crc32"],
            "media_id": slot["media_id"],
            "episode": slot["episode"],
            "group": slot["group"],
        }

        ih_low = str(infohash or "").strip().lower()
        prev = slots.get(slot_key)
        if prev is None:
            if not dry_run:
                if ih_low and ih_low in existing_hashes:
                    new_rec["history"] = []
                    slots[slot_key] = new_rec
                    already_in_qbt.append({"slot": slot_key, "name": raw_name, "infohash": infohash, "action": "already_in_qbt"})
                    continue
                try:
                    add_res = cli.add_torrent(link, category=AUTODL_QBT_CATEGORY, save_path=AUTODL_QBT_SAVE_PATH, tags="nyaasi-autodl")
                except Exception as exc:
                    err_msg = "{0}: {1}".format(raw_name[:80], exc)
                    logger.error("[Auto-DL] add_torrent failed — %s", err_msg)
                    errors.append(err_msg)
                    continue
                if ih_low:
                    existing_hashes.add(ih_low)
                new_rec["history"] = []
                slots[slot_key] = new_rec
                if add_res == "already_in_qbt":
                    already_in_qbt.append({"slot": slot_key, "name": raw_name, "infohash": infohash, "action": "already_in_qbt"})
                    continue
            added.append({"slot": slot_key, "name": raw_name, "infohash": infohash, "action": "add"})
            continue

        if _is_superseding_release(prev, new_rec):
            policy_action = "none (AUTODL_SUPERSEDE_ENABLED=False)"
            old_hash = prev.get("infohash") or ""
            if not dry_run:
                try:
                    if not (ih_low and ih_low in existing_hashes):
                        cli.add_torrent(link, category=AUTODL_QBT_CATEGORY, save_path=AUTODL_QBT_SAVE_PATH, tags="nyaasi-autodl")
                        if ih_low:
                            existing_hashes.add(ih_low)
                    if AUTODL_SUPERSEDE_ENABLED and old_hash:
                        pol = str(AUTODL_SUPERSEDE_POLICY or "quarantine").lower()
                        if pol == "delete":
                            cli.delete_torrents([old_hash], delete_files=True)
                            policy_action = "delete"
                        elif pol == "tag_only":
                            cli.add_tags([old_hash], "superseded")
                            policy_action = "tag_only"
                        else:
                            cli.add_tags([old_hash], "superseded")
                            cli.stop_torrents([old_hash])
                            base_loc = AUTODL_QBT_SAVE_PATH or ""
                            q_sub = AUTODL_QUARANTINE_SUBDIR or "_Superseded"
                            q_loc = os.path.join(base_loc, q_sub) if base_loc else q_sub
                            cli.set_location([old_hash], q_loc)
                            policy_action = "quarantine:" + q_loc
                except Exception as exc:
                    err_msg = "supersede {0}: {1}".format(raw_name[:80], exc)
                    logger.error("[Auto-DL] %s", err_msg)
                    errors.append(err_msg)
                    continue
                hist = list(prev.get("history") or [])
                hist.append({"name": prev.get("name"), "infohash": old_hash, "replaced_utc": now_ts, "policy": policy_action})
                new_rec["history"] = hist[-10:]
                slots[slot_key] = new_rec
                state["total_superseded"] = int(state.get("total_superseded") or 0) + 1
            else:
                if AUTODL_SUPERSEDE_ENABLED:
                    policy_action = "would:" + str(AUTODL_SUPERSEDE_POLICY or "quarantine")
            superseded.append({"slot": slot_key, "old_name": prev.get("name"), "new_name": raw_name, "policy": policy_action})

    stopped_seeds = 0
    if AUTODL_STOP_SEEDING_ENABLED and not dry_run and cli is not None:
        try:
            sres = cli.stop_all_seeding_torrents()
            stopped_seeds = int(sres.get("stopped_count") or 0)
        except Exception as exc:
            logger.warning("[Auto-DL] Auto-Stop Seeding sweep failed: %s", exc)

    if not dry_run:
        state["last_run_utc"] = now_ts
        _save_autodl_state(state, state_path)

    ok_flag = len(errors) == 0
    logger.info("[Auto-DL] Completed cycle (ok=%s, dry_run=%s, scanned=%d, added=%d, already_in_qbt=%d, superseded=%d, errors=%d, seeds_stopped=%d)",
                ok_flag, bool(dry_run), len(entries), len(added), len(already_in_qbt), len(superseded), len(errors), stopped_seeds)
    res_obj = {
        "ok": ok_flag,
        "dry_run": bool(dry_run),
        "scanned": len(entries),
        "skipped": skipped,
        "deferred_count": len(deferred),
        "added_count": len(added),
        "already_in_qbt_count": len(already_in_qbt),
        "superseded_count": len(superseded),
        "error_count": len(errors),
        "errors": errors[:20],
        "supersede_enabled": bool(AUTODL_SUPERSEDE_ENABLED),
        "supersede_policy": str(AUTODL_SUPERSEDE_POLICY),
        "stopped_seeds": stopped_seeds,
        "added": added,
        "already_in_qbt": already_in_qbt,
        "superseded": superseded,
        "deferred": deferred,
    }
    if errors:
        res_obj["error"] = errors[0]
    return res_obj


def compute_trigger_seconds(value, unit="seconds", minimum=5):
    """Convert a user-configured (value, unit) trigger in seconds/minutes/hours to integer seconds."""
    try:
        v = float(value)
    except Exception:
        v = float(minimum)
    u = str(unit or "seconds").strip().lower()
    mult = 3600.0 if u.startswith("h") else (60.0 if u.startswith("m") else 1.0)
    return max(int(minimum), int(round(v * mult)))


def search_nyaa_detailed(
    query="",
    category="1_2",
    filter_mode="0",
    sort_by="id",
    order="desc",
    page=1,
    al_only=False,
    batch_only=False,
    date_from="",
    date_to="",
    html_override=None,
):
    """Search Nyaa.si and return rich parsed torrent metadata + AniList match info for the GUI Nyaa.si Search tab."""
    _load_external_config()
    engine = nyaasi()
    q_str = str(query or "").strip()
    cat = str(category or NYAA_CATEGORY or "1_2").strip()
    flt = str(filter_mode if filter_mode is not None else "0").strip()
    srt = str(sort_by or "id").strip()
    ord_dir = "asc" if str(order or "desc").strip().lower() == "asc" else "desc"
    pg = max(1, min(15, int(page or 1)))

    # Parse optional YYYY-MM-DD date bounds
    from_ts = 0
    to_ts = 0
    if date_from:
        try:
            dt = datetime.datetime.strptime(str(date_from).strip()[:10], "%Y-%m-%d")
            from_ts = int(dt.replace(tzinfo=datetime.timezone.utc).timestamp())
        except Exception:
            pass
    if date_to:
        try:
            dt = datetime.datetime.strptime(str(date_to).strip()[:10], "%Y-%m-%d") + datetime.timedelta(days=1) - datetime.timedelta(seconds=1)
            to_ts = int(dt.replace(tzinfo=datetime.timezone.utc).timestamp())
        except Exception:
            pass

    html_text = html_override
    used_mirror = ""
    search_url = ""
    if html_text is None:
        encoded_q = urllib.parse.quote_plus(q_str)
        mirrors = list(NYAA_MIRRORS) if NYAA_MIRRORS else [engine.url]
        for mirror in mirrors:
            m_base = str(mirror).rstrip("/")
            url = "{0}/?f={1}&c={2}&q={3}&s={4}&o={5}{6}".format(
                m_base,
                urllib.parse.quote_plus(flt),
                urllib.parse.quote_plus(cat),
                encoded_q,
                urllib.parse.quote_plus(srt),
                ord_dir,
                "" if pg == 1 else "&p={0}".format(pg),
            )
            html_text = _fetch_url_standalone(url)
            if html_text:
                used_mirror = m_base
                search_url = url
                break
        if not html_text:
            return {
                "ok": False,
                "error": "All Nyaa.si mirrors failed to respond. Check Network & Mirrors settings.",
                "results": [],
                "page": pg,
                "query": q_str,
            }

    raw_hits = engine._parse_page(html_text)

    # Optional AniList matcher from local cache
    matcher = None
    try:
        cache_path = _find_data_file(ANILIST_CACHE_FILENAME)
        cache_data = _read_json_file(cache_path)
        if cache_data:
            matcher = AniListMatcher(cache_data)
    except Exception:
        matcher = None

    results = []
    for item in raw_hits:
        raw_title = str(item.get("name") or "")
        pub_ts = int(item.get("pub_date") or 0)
        if from_ts and pub_ts and pub_ts < from_ts:
            continue
        if to_ts and pub_ts and pub_ts > to_ts:
            continue

        parsed_meta = parse_release_title(raw_title) if "parse_release_title" in globals() else {}
        is_batch = bool(parsed_meta.get("is_batch") or re.search(r"\b(batch|complete|s\d{1,2}\s*complete|01-\d{2})\b", raw_title, re.I))
        if batch_only and not is_batch:
            continue

        al_match = None
        if matcher is not None:
            try:
                m = matcher.match_title(raw_title)
                if m:
                    al_match = {
                        "title": m.get("title") or m.get("romaji") or m.get("english") or "",
                        "status": m.get("status") or "",
                        "progress": m.get("progress") or 0,
                        "episodes": m.get("episodes") or 0,
                        "score": m.get("score") or 0,
                        "media_id": m.get("media_id") or m.get("id") or 0,
                    }
            except Exception:
                al_match = None

        if al_only and not al_match:
            continue

        link = str(item.get("link") or "")
        desc_link = str(item.get("desc_link") or "")
        infohash = ""
        m_hash = re.search(r"btih:([a-fA-F0-9]{32,40})", link, re.I)
        if m_hash:
            infohash = m_hash.group(1).lower()

        torrent_url = ""
        if desc_link:
            m_vid = re.search(r"/view/(\d+)", desc_link)
            if m_vid:
                base_m = used_mirror or (NYAA_MIRRORS[0].rstrip("/") if NYAA_MIRRORS else "https://nyaa.si")
                torrent_url = "{0}/download/{1}.torrent".format(base_m, m_vid.group(1))

        pub_iso = ""
        if pub_ts > 0:
            try:
                pub_iso = datetime.datetime.fromtimestamp(pub_ts, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            except Exception:
                pub_iso = ""

        # Extract resolution / codec / source / crc32 cleanly
        m_res = re.search(r"\b(2160p|4K|1080p|720p|480p|576p)\b", raw_title, re.I)
        m_codec = re.search(r"\b(HEVC|x265|H\.?265|AV1|x264|H\.?264|AVC)\b", raw_title, re.I)
        m_src = re.search(r"\b(WEB-DL|WEBRip|BluRay|BDRip|BD|CR|NF|AMZN|HIDIVE|AT-X|HDTV)\b", raw_title, re.I)
        m_crc = re.search(r"\[([0-9A-Fa-f]{8})\]", raw_title)
        m_grp = re.match(r"^\s*\[([^\]]{1,48})\]", raw_title)

        results.append({
            "name": raw_title,
            "clean_title": parsed_meta.get("title") or raw_title,
            "group": parsed_meta.get("group") or (m_grp.group(1).strip() if m_grp else ""),
            "season": parsed_meta.get("season"),
            "episode": parsed_meta.get("episode"),
            "resolution": parsed_meta.get("resolution") or (m_res.group(1) if m_res else ""),
            "codec": m_codec.group(1) if m_codec else "",
            "source": m_src.group(1) if m_src else "",
            "crc32": parsed_meta.get("crc32") or (m_crc.group(1).upper() if m_crc else ""),
            "is_batch": is_batch,
            "size": str(item.get("size") or ""),
            "seeders": int(item.get("seeds") or 0),
            "leechers": int(item.get("leech") or 0),
            "downloads": int(item.get("downloads") or 0),
            "pub_date": pub_ts,
            "pub_iso": pub_iso,
            "magnet": link if link.startswith("magnet:") else "",
            "link": link,
            "torrent_url": torrent_url,
            "nyaa_url": desc_link,
            "infohash": infohash,
            "category": cat,
            "anilist": al_match,
        })

    return {
        "ok": True,
        "query": q_str,
        "category": cat,
        "filter": flt,
        "sort": srt,
        "order": ord_dir,
        "page": pg,
        "mirror": used_mirror,
        "search_url": search_url,
        "total": len(results),
        "raw_total": len(raw_hits),
        "results": results,
    }


def run_daemon_loop():
    """Headless background daemon executed by WinSW Windows Service (function-based deployment with per-action s/m/h triggers)."""
    stop_flag = {"stop": False}

    def _on_signal(signum, frame):
        stop_flag["stop"] = True
        logger.info("[Daemon] Received signal %s; shutting down cleanly.", signum)

    for sig_name in ("SIGINT", "SIGTERM"):
        if hasattr(signal, sig_name):
            try:
                signal.signal(getattr(signal, sig_name), _on_signal)
            except Exception:
                pass

    logger.info("[Daemon] Starting Nyaa.si AniList v4.5.0 Function-Based Service Manager loop.")
    last_autodl = 0.0
    last_seed_sweep = 0.0
    while not stop_flag["stop"]:
        try:
            _load_external_config()
            now = time.time()
            seed_interval = compute_trigger_seconds(SERVICE_STOP_SEEDING_VALUE, SERVICE_STOP_SEEDING_UNIT, minimum=5)
            autodl_interval = compute_trigger_seconds(SERVICE_AUTODL_VALUE, SERVICE_AUTODL_UNIT, minimum=10)
            if SERVICE_FUNC_STOP_SEEDING and (now - last_seed_sweep) >= seed_interval:
                stop_all_seeding_now()
                last_seed_sweep = now
            if SERVICE_FUNC_AUTO_DOWNLOAD and (now - last_autodl) >= autodl_interval:
                res = run_autodl_cycle(dry_run=False)
                logger.info(
                    "[Daemon] Auto-DL cycle: ok=%s added=%s superseded=%s seeds_stopped=%s",
                    res.get("ok"), res.get("added_count"), res.get("superseded_count"), res.get("stopped_seeds"),
                )
                last_autodl = now
        except Exception as exc:
            logger.error("[Daemon] Loop error (recovering): %s", exc)
        time.sleep(1)
    logger.info("[Daemon] Exited cleanly.")
    return 0


class WinSWServiceManager(object):
    """Manage the WinSW (https://github.com/winsw/winsw) Windows Service directly from NyaasiControlCenter."""

    def __init__(self, base_dir=None, service_name=None):
        self.base_dir = base_dir or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
        self.service_name = str(service_name or AUTODL_SERVICE_NAME or "NyaasiAutoDownloader").strip()
        self.exe_name = self.service_name + "Service.exe"
        self.xml_name = self.service_name + "Service.xml"
        self.exe_path = os.path.join(self.base_dir, self.exe_name)
        self.xml_path = os.path.join(self.base_dir, self.xml_name)

    def _is_admin(self):
        if os.name != "nt":
            return False
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def render_xml(self, python_exe=None, script_path=None):
        """Generate a 100% WinSW v2/v3 compliant XML configuration from all WINSW_* & SERVICE_FUNC_* settings."""
        sid = str(WINSW_ID or self.service_name or AUTODL_SERVICE_NAME or "NyaasiAutoDownloader").strip()
        sname = str(WINSW_NAME or "Nyaa.si AniList Service Manager (v4.5.0)").strip()
        sdesc = str(WINSW_DESCRIPTION or "Function-based background Service Manager for qBittorrent.").strip()
        py = str(WINSW_EXECUTABLE or "").strip() or (python_exe or sys.executable)
        sc = script_path or os.path.abspath(__file__)
        args = str(WINSW_ARGUMENTS or "").strip() or '-u "{0}" --daemon'.format(sc)
        wd = str(WINSW_WORKINGDIRECTORY or "").strip() or self.base_dir
        log_dir = str(WINSW_LOGPATH or "").strip() or os.path.join(self.base_dir, "service_logs")

        lines = [
            "<service>",
            "  <id>{0}</id>".format(_xml_escape(sid)),
            "  <name>{0}</name>".format(_xml_escape(sname)),
            "  <description>{0}</description>".format(_xml_escape(sdesc)),
            "  <executable>{0}</executable>".format(_xml_escape(py)),
            "  <arguments>{0}</arguments>".format(_xml_escape(args)),
        ]
        if str(WINSW_STARTARGUMENTS or "").strip():
            lines.append("  <startarguments>{0}</startarguments>".format(_xml_escape(str(WINSW_STARTARGUMENTS).strip())))
        if str(WINSW_STOPEXECUTABLE or "").strip():
            lines.append("  <stopexecutable>{0}</stopexecutable>".format(_xml_escape(str(WINSW_STOPEXECUTABLE).strip())))
        if str(WINSW_STOPARGUMENTS or "").strip():
            lines.append("  <stoparguments>{0}</stoparguments>".format(_xml_escape(str(WINSW_STOPARGUMENTS).strip())))
        lines.append("  <workingdirectory>{0}</workingdirectory>".format(_xml_escape(wd)))

        # Startup & Scheduling
        startmode = str(WINSW_STARTMODE or "Automatic").strip()
        lines.append("  <startmode>{0}</startmode>".format(_xml_escape(startmode)))
        if bool(WINSW_DELAYED_AUTO_START):
            lines.append("  <delayedAutoStart>true</delayedAutoStart>")
        for dep in re.split(r"[,\r\n]+", str(WINSW_DEPEND or "")):
            dep = dep.strip()
            if dep:
                lines.append("  <depend>{0}</depend>".format(_xml_escape(dep)))
        prio = str(WINSW_PRIORITY or "Normal").strip()
        if prio:
            lines.append("  <priority>{0}</priority>".format(_xml_escape(prio)))
        if str(WINSW_STOPTIMEOUT or "").strip():
            lines.append("  <stoptimeout>{0}</stoptimeout>".format(_xml_escape(str(WINSW_STOPTIMEOUT).strip())))
        if bool(WINSW_STOP_PARENT_PROCESS_FIRST):
            lines.append("  <stopparentprocessfirst>true</stopparentprocessfirst>")
        if str(WINSW_WAITHINT or "").strip():
            lines.append("  <waithint>{0}</waithint>".format(_xml_escape(str(WINSW_WAITHINT).strip())))
        if str(WINSW_SLEEPTIME or "").strip():
            lines.append("  <sleeptime>{0}</sleeptime>".format(_xml_escape(str(WINSW_SLEEPTIME).strip())))
        if bool(WINSW_HIDEWINDOW):
            lines.append("  <hidewindow>true</hidewindow>")
        if bool(WINSW_INTERACTIVE):
            lines.append("  <interactive>true</interactive>")
        if bool(WINSW_BEEP_ON_SHUTDOWN):
            lines.append("  <beeponshutdown>true</beeponshutdown>")

        # Failure recovery (<onfailure> & <resetfailure>)
        for act, dly in (
            (WINSW_ONFAILURE_1_ACTION, WINSW_ONFAILURE_1_DELAY),
            (WINSW_ONFAILURE_2_ACTION, WINSW_ONFAILURE_2_DELAY),
            (WINSW_ONFAILURE_3_ACTION, WINSW_ONFAILURE_3_DELAY),
        ):
            a = str(act or "").strip().lower()
            d = str(dly or "").strip()
            if a and a != "none":
                if d:
                    lines.append('  <onfailure action="{0}" delay="{1}" />'.format(_xml_escape(a), _xml_escape(d)))
                else:
                    lines.append('  <onfailure action="{0}" />'.format(_xml_escape(a)))
            elif a == "none" and d:
                lines.append('  <onfailure action="none" />')
        if str(WINSW_RESETFAILURE or "").strip():
            lines.append("  <resetfailure>{0}</resetfailure>".format(_xml_escape(str(WINSW_RESETFAILURE).strip())))

        # Logging (<logpath> & <log mode="...">)
        lines.append("  <logpath>{0}</logpath>".format(_xml_escape(log_dir)))
        lmode = str(WINSW_LOG_MODE or "roll-by-size").strip()
        log_children = []
        if lmode in ("roll-by-size", "roll-by-size-time"):
            log_children.append("    <sizeThreshold>{0}</sizeThreshold>".format(max(64, int(WINSW_LOG_SIZE_THRESHOLD or 10240))))
            log_children.append("    <keepFiles>{0}</keepFiles>".format(max(1, int(WINSW_LOG_KEEP_FILES or 8))))
        if lmode in ("roll-by-time", "roll-by-size-time"):
            pat = str(WINSW_LOG_PATTERN or "yyyyMMdd").strip()
            if pat:
                log_children.append("    <pattern>{0}</pattern>".format(_xml_escape(pat)))
        if str(WINSW_LOG_AUTO_ROLL_AT_TIME or "").strip():
            log_children.append("    <autoRollAtTime>{0}</autoRollAtTime>".format(_xml_escape(str(WINSW_LOG_AUTO_ROLL_AT_TIME).strip())))
        if int(WINSW_LOG_ZIP_OLDER_THAN_DAYS or 0) > 0:
            log_children.append("    <zipOlderThanNumDays>{0}</zipOlderThanNumDays>".format(int(WINSW_LOG_ZIP_OLDER_THAN_DAYS)))
            if str(WINSW_LOG_ZIP_DATE_FORMAT or "").strip():
                log_children.append("    <zipDateFormat>{0}</zipDateFormat>".format(_xml_escape(str(WINSW_LOG_ZIP_DATE_FORMAT).strip())))
        if bool(WINSW_LOG_OUT_DISABLED):
            log_children.append("    <outFileDisabled>true</outFileDisabled>")
        if bool(WINSW_LOG_ERR_DISABLED):
            log_children.append("    <errFileDisabled>true</errFileDisabled>")
        if log_children:
            lines.append('  <log mode="{0}">'.format(_xml_escape(lmode)))
            lines.extend(log_children)
            lines.append("  </log>")
        else:
            lines.append('  <log mode="{0}" />'.format(_xml_escape(lmode)))

        # Service Account & Security Descriptor
        sa_user = str(WINSW_SERVICEACCOUNT_USERNAME or "").strip()
        sa_dom = str(WINSW_SERVICEACCOUNT_DOMAIN or "").strip()
        sa_pwd = str(WINSW_SERVICEACCOUNT_PASSWORD or "")
        sa_prompt = str(WINSW_SERVICEACCOUNT_PROMPT or "").strip()
        if sa_user or sa_dom or sa_prompt:
            lines.append("  <serviceaccount>")
            if sa_dom:
                lines.append("    <domain>{0}</domain>".format(_xml_escape(sa_dom)))
            if sa_user:
                lines.append("    <username>{0}</username>".format(_xml_escape(sa_user)))
            if sa_pwd:
                lines.append("    <password>{0}</password>".format(_xml_escape(sa_pwd)))
            if bool(WINSW_SERVICEACCOUNT_ALLOW_LOGON):
                lines.append("    <allowservicelogon>true</allowservicelogon>")
            if sa_prompt in ("dialog", "console"):
                lines.append("    <prompt>{0}</prompt>".format(_xml_escape(sa_prompt)))
            lines.append("  </serviceaccount>")
        if str(WINSW_SECURITY_DESCRIPTOR or "").strip():
            lines.append("  <securityDescriptor>{0}</securityDescriptor>".format(_xml_escape(str(WINSW_SECURITY_DESCRIPTOR).strip())))

        # Function-Based Service Manager metadata env vars + user custom <env>
        active_funcs = []
        if SERVICE_FUNC_STOP_SEEDING:
            active_funcs.append("stop_seeding")
        if SERVICE_FUNC_AUTO_DOWNLOAD:
            active_funcs.append("auto_download")
        lines.append('  <env name="NYAASI_SERVICE_FUNCTIONS" value="{0}" />'.format(_xml_escape(",".join(active_funcs) or "none")))
        lines.append('  <env name="NYAASI_STOP_SEEDING_TRIGGER" value="{0} {1}" />'.format(
            int(SERVICE_STOP_SEEDING_VALUE or 60), _xml_escape(str(SERVICE_STOP_SEEDING_UNIT or "seconds"))
        ))
        lines.append('  <env name="NYAASI_AUTODL_TRIGGER" value="{0} {1}" />'.format(
            int(SERVICE_AUTODL_VALUE or 15), _xml_escape(str(SERVICE_AUTODL_UNIT or "minutes"))
        ))
        for raw_env in re.split(r"[\r\n;]+", str(WINSW_ENV_VARS or "")):
            raw_env = raw_env.strip()
            if "=" in raw_env:
                ek, ev = raw_env.split("=", 1)
                if ek.strip():
                    lines.append('  <env name="{0}" value="{1}" />'.format(_xml_escape(ek.strip()), _xml_escape(ev.strip())))

        # Optional <download> directives
        if str(WINSW_DOWNLOADS_JSON or "").strip():
            try:
                dl_items = json.loads(str(WINSW_DOWNLOADS_JSON))
                if isinstance(dl_items, list):
                    for item in dl_items:
                        if isinstance(item, dict) and item.get("from") and item.get("to"):
                            attrs = [
                                'from="{0}"'.format(_xml_escape(str(item["from"]))),
                                'to="{0}"'.format(_xml_escape(str(item["to"]))),
                            ]
                            if "failOnError" in item:
                                attrs.append('failOnError="{0}"'.format("true" if item["failOnError"] else "false"))
                            if item.get("auth"):
                                attrs.append('auth="{0}"'.format(_xml_escape(str(item["auth"]))))
                            if item.get("username"):
                                attrs.append('username="{0}"'.format(_xml_escape(str(item["username"]))))
                            if item.get("password"):
                                attrs.append('password="{0}"'.format(_xml_escape(str(item["password"]))))
                            lines.append("  <download {0} />".format(" ".join(attrs)))
            except Exception:
                pass

        # Optional <sharedDirectoryMapping>
        if str(WINSW_SHARED_DIRS_JSON or "").strip():
            try:
                sd_items = json.loads(str(WINSW_SHARED_DIRS_JSON))
                if isinstance(sd_items, list) and sd_items:
                    maps = [
                        '    <map enabled="true" label="{0}" uncpath="{1}" />'.format(
                            _xml_escape(str(m.get("label", ""))), _xml_escape(str(m.get("uncpath", "")))
                        )
                        for m in sd_items
                        if isinstance(m, dict) and m.get("label") and m.get("uncpath")
                    ]
                    if maps:
                        lines.append("  <sharedDirectoryMapping>")
                        lines.extend(maps)
                        lines.append("  </sharedDirectoryMapping>")
            except Exception:
                pass

        # Optional <extensions>
        ext_raw = str(WINSW_EXTENSIONS_XML or "").strip()
        if ext_raw:
            lines.append("  <extensions>")
            for eln in ext_raw.splitlines():
                lines.append("    " + eln.strip())
            lines.append("  </extensions>")

        lines.append("</service>")
        return "\n".join(lines) + "\n"

    def write_xml(self):
        os.makedirs(os.path.join(self.base_dir, "service_logs"), exist_ok=True)
        xml_txt = self.render_xml()
        with open(self.xml_path, "w", encoding="utf-8") as f:
            f.write(xml_txt)
        return self.xml_path

    @staticmethod
    def _parse_winsw_status_output(out):
        raw = str(out or "").strip()
        if not raw:
            return "NOT_INSTALLED"
        lines = []
        for ln in raw.splitlines():
            s = ln.strip()
            if not s:
                continue
            # Ignore WinSW timestamped diagnostic/exception lines (e.g. "2026-12-14 08:39:12,343 FATAL - ...")
            if re.match(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}", s):
                continue
            if any(tok in s.upper() for tok in ("FATAL", "EXCEPTION", "SYSTEM.IO.", "   AT WINSW.")):
                continue
            lines.append(s)
        low = " ".join(lines).lower()
        if "started" in low or "running" in low:
            return "RUNNING"
        if "stopped" in low:
            return "STOPPED"
        if "nonexistent" in low or "not installed" in low:
            return "NOT_INSTALLED"
        return "NOT_INSTALLED"

    def get_status(self):
        winsw_present = os.path.isfile(self.exe_path)
        xml_present = os.path.isfile(self.xml_path)
        state = "UNSUPPORTED" if os.name != "nt" else ("NOT_INSTALLED" if winsw_present else "WINSW_MISSING")
        detail = ""
        if os.name == "nt" and winsw_present and not xml_present:
            detail = "Service XML not yet generated (click Install Service to register)."
        elif os.name == "nt" and winsw_present and xml_present:
            try:
                p = subprocess.run([self.exe_path, "status"], cwd=self.base_dir, capture_output=True, text=True, timeout=10)
                out = (p.stdout or p.stderr or "").strip()
                detail = out
                state = self._parse_winsw_status_output(out)
            except Exception as exc:
                detail = str(exc)
        return {
            "ok": True,
            "platform": os.name,
            "service_name": self.service_name,
            "winsw_exe_name": self.exe_name,
            "winsw_exe": self.exe_path,
            "winsw_present": winsw_present,
            "xml_path": self.xml_path,
            "xml_present": xml_present,
            "state": state,
            "is_admin": self._is_admin(),
            "detail": detail,
        }

    def download_winsw(self):
        tmp = self.exe_path + ".part"
        req = urllib.request.Request(_WINSW_DOWNLOAD_URL, headers={"User-Agent": "NyaasiControlCenter/4.5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        os.replace(tmp, self.exe_path)
        self.write_xml()
        return {"ok": True, "path": self.exe_path, "size_bytes": os.path.getsize(self.exe_path), "message": "Downloaded WinSW-x64.exe -> " + self.exe_name}

    def run_action(self, action):
        act = str(action or "").strip().lower()
        if act not in ("install", "start", "stop", "restart", "uninstall"):
            return {"ok": False, "error": "Unsupported service action: " + act}
        if os.name != "nt":
            return {"ok": False, "error": "WinSW Windows Service control is only available on Windows."}
        if not os.path.isfile(self.exe_path):
            return {"ok": False, "error": self.exe_name + " not found. Click 'Download WinSW-x64.exe' first."}
        if act in ("install", "start", "restart"):
            self.write_xml()
        if self._is_admin():
            p = subprocess.run([self.exe_path, act], cwd=self.base_dir, capture_output=True, text=True, timeout=30)
            out = ((p.stdout or "") + " " + (p.stderr or "")).strip()
            return {"ok": p.returncode == 0, "action": act, "returncode": p.returncode, "output": out, "message": "WinSW " + act + (" succeeded" if p.returncode == 0 else " failed: " + out)}
        import ctypes
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", self.exe_path, act, self.base_dir, 0)
        ok = int(rc) > 32
        return {"ok": ok, "action": act, "elevated": True, "message": ("UAC elevation launched for WinSW " + act) if ok else ("UAC elevation declined (code=" + str(rc) + ")")}


def run_gui_server(port=0, token=""):
    """Run the self-contained loopback HTTP + REST API server for NyaasiControlCenter.exe."""
    _load_external_config()
    session_token = str(token or secrets.token_hex(16))
    html_bytes = gzip.decompress(base64.b64decode(_CONTROL_CENTER_HTML_GZ_B64))

    class ControlCenterHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            logger.trace("ControlCenter: " + format, *args)

        def _authorized(self, parsed):
            hdr = self.headers.get("X-Control-Token", "")
            qs = urllib.parse.parse_qs(parsed.query)
            qtok = (qs.get("token") or [""])[0]
            return secrets.compare_digest(hdr, session_token) or secrets.compare_digest(qtok, session_token)

        def _send_json(self, obj, code=200):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self):
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                n = 0
            raw = self.rfile.read(max(0, n)).decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html_bytes)
                return

            if not self._authorized(parsed):
                self._send_json({"error": "Unauthorized"}, code=403)
                return

            if parsed.path == "/api/config":
                _load_external_config()
                vals = {}
                for item in CONFIG_SCHEMA:
                    v = globals().get(item["key"])
                    vals[item["key"]] = list(v) if isinstance(v, tuple) else v
                cache = _read_json_file(_find_data_file(ANILIST_CACHE_FILENAME))
                al_summary = None
                if cache:
                    al_summary = {
                        "anime_count": cache.get("anime_count", 0),
                        "title_count": cache.get("title_count", 0),
                        "username": cache.get("username", ""),
                        "fetched_at": cache.get("fetched_at", 0),
                    }
                self._send_json({
                    "version": "4.5.0",
                    "python": sys.version.split()[0],
                    "config_filename": ANILIST_CONFIG_FILENAME,
                    "override_count": len(_ACTIVE_CONFIG_OVERRIDES),
                    "schema": CONFIG_SCHEMA,
                    "values": vals,
                    "anilist": al_summary,
                })
                return

            if parsed.path == "/api/doctor":
                self._send_json(run_doctor())
                return

            if parsed.path == "/api/service/status":
                _load_external_config()
                self._send_json(WinSWServiceManager().get_status())
                return

            if parsed.path == "/api/service/xml":
                _load_external_config()
                mgr = WinSWServiceManager()
                xml_txt = mgr.render_xml()
                self._send_json({
                    "ok": True,
                    "xml_path": mgr.xml_path,
                    "xml": xml_txt,
                    "functions": {
                        "stop_seeding": bool(SERVICE_FUNC_STOP_SEEDING),
                        "auto_download": bool(SERVICE_FUNC_AUTO_DOWNLOAD),
                    },
                    "triggers": {
                        "stop_seeding": {"value": int(SERVICE_STOP_SEEDING_VALUE), "unit": str(SERVICE_STOP_SEEDING_UNIT), "seconds": compute_trigger_seconds(SERVICE_STOP_SEEDING_VALUE, SERVICE_STOP_SEEDING_UNIT, 5)},
                        "auto_download": {"value": int(SERVICE_AUTODL_VALUE), "unit": str(SERVICE_AUTODL_UNIT), "seconds": compute_trigger_seconds(SERVICE_AUTODL_VALUE, SERVICE_AUTODL_UNIT, 10)},
                    },
                })
                return

            if parsed.path == "/api/qbt/torrents":
                _load_external_config()
                cli = QBittorrentWebAPIClient()
                target_cat = str(AUTODL_QBT_CATEGORY or "My Anime").strip() or "My Anime"
                try:
                    torrents = cli.list_torrents() or []
                    self._send_json({
                        "ok": True,
                        "qbt_url": cli.base_url,
                        "target_category": target_cat,
                        "total": len(torrents),
                        "torrents": torrents,
                    })
                except Exception as exc:
                    logger.warning("[Download Manager] /api/qbt/torrents failed: %s", exc)
                    self._send_json({
                        "ok": False,
                        "error": str(exc),
                        "qbt_url": cli.base_url,
                        "target_category": target_cat,
                        "total": 0,
                        "torrents": [],
                    })
                return

            if parsed.path == "/api/autodl/status":
                _load_external_config()
                st = _load_autodl_state()
                self._send_json({
                    "ok": True,
                    "enabled": bool(AUTODL_ENABLED),
                    "supersede_enabled": bool(AUTODL_SUPERSEDE_ENABLED),
                    "supersede_policy": str(AUTODL_SUPERSEDE_POLICY),
                    "stop_seeding_enabled": bool(AUTODL_STOP_SEEDING_ENABLED),
                    "last_run_utc": st.get("last_run_utc", 0),
                    "superseded_count": st.get("total_superseded", 0),
                    "slots": st.get("slots", {}),
                })
                return

            if parsed.path == "/api/logs":
                qs = urllib.parse.parse_qs(parsed.query)
                lvl = (qs.get("levels") or qs.get("level") or ["ALL"])[0]
                q = (qs.get("q") or [""])[0]
                tail = int((qs.get("tail") or ["400"])[0])
                self._send_json(_read_parsed_logs(lvl, q, tail))
                return

            if parsed.path == "/api/logs/verify":
                if _LOG_HUB is not None:
                    _LOG_HUB.flush_and_checkpoint()
                self._send_json(verify_log_file(_get_log_file_path()))
                return

            if parsed.path == "/api/logs/export":
                if _LOG_HUB is not None:
                    _LOG_HUB.flush_and_checkpoint()
                lp = _get_log_file_path()
                raw = open(lp, "rb").read() if os.path.isfile(lp) else b""
                fname = os.path.basename(lp) or "nyaasi_log.log"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="{0}"'.format(fname))
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            self._send_json({"error": "Not found"}, code=404)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if not self._authorized(parsed):
                self._send_json({"error": "Unauthorized"}, code=403)
                return
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"error": "Invalid JSON: " + str(exc)}, code=400)
                return

            if parsed.path == "/api/save":
                cfg_path, cnt = _save_external_config(body.get("values") or {})
                xml_path = ""
                xml_txt = ""
                try:
                    mgr = WinSWServiceManager()
                    xml_path = mgr.write_xml()
                    xml_txt = mgr.render_xml()
                except Exception as xml_exc:
                    logger.warning("Auto-generating WinSW XML on save failed: %s", xml_exc)
                logger.info("Control Center saved %d settings to %s (WinSW XML updated: %s).", cnt, cfg_path, xml_path)
                self._send_json({"ok": True, "config_path": cfg_path, "override_count": cnt, "xml_path": xml_path, "xml": xml_txt})
                return

            if parsed.path == "/api/service/generate-xml":
                if isinstance(body.get("values"), dict) and body.get("values"):
                    _save_external_config(body.get("values"))
                else:
                    _load_external_config()
                mgr = WinSWServiceManager()
                xml_path = mgr.write_xml()
                xml_txt = mgr.render_xml()
                self._send_json({"ok": True, "xml_path": xml_path, "xml": xml_txt})
                return

            if parsed.path == "/api/nyaa/search":
                res = search_nyaa_detailed(
                    query=body.get("query", ""),
                    category=body.get("category", NYAA_CATEGORY),
                    filter_mode=body.get("filter", "0"),
                    sort_by=body.get("sort", "id"),
                    order=body.get("order", "desc"),
                    page=body.get("page", 1),
                    al_only=bool(body.get("al_only", False)),
                    batch_only=bool(body.get("batch_only", False)),
                    date_from=body.get("date_from", ""),
                    date_to=body.get("date_to", ""),
                )
                self._send_json(res)
                return

            if parsed.path == "/api/qbt/add":
                _load_external_config()
                url_or_mag = str(body.get("magnet") or body.get("url") or body.get("torrent_url") or "").strip()
                cat = str(body.get("category") or AUTODL_QBT_CATEGORY or "My Anime").strip()
                if not url_or_mag:
                    self._send_json({"ok": False, "error": "Missing magnet or torrent URL."}, code=400)
                    return
                try:
                    cli = QBittorrentWebAPIClient()
                    cli.add_torrent(url_or_mag, category=cat, save_path=AUTODL_QBT_SAVE_PATH, tags=AUTODL_QBT_TAGS)
                    logger.info("[Nyaa Search -> qBT] Added torrent to category '%s': %s", cat, str(body.get("name") or url_or_mag)[:80])
                    self._send_json({"ok": True, "category": cat, "name": str(body.get("name") or "")})
                except Exception as exc:
                    logger.error("[Nyaa Search -> qBT] Failed to add torrent: %s", exc)
                    self._send_json({"ok": False, "error": str(exc)}, code=500)
                return

            if parsed.path == "/api/reset":
                cfg_path = _reset_external_config()
                logger.info("Control Center reset settings to v4.0 defaults (%s).", cfg_path)
                self._send_json({"ok": True, "config_path": cfg_path})
                return

            if parsed.path == "/api/test":
                self._send_json(run_title_test(body.get("title") or ""))
                return

            if parsed.path == "/api/service/action":
                _load_external_config()
                self._send_json(WinSWServiceManager().run_action(body.get("action") or ""))
                return

            if parsed.path == "/api/service/download-winsw":
                _load_external_config()
                try:
                    self._send_json(WinSWServiceManager().download_winsw())
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, code=500)
                return

            if parsed.path == "/api/qbt/categorize-all":
                _load_external_config()
                cat_override = body.get("category")
                self._send_json(scan_and_categorize_all_torrents(category=cat_override))
                return

            if parsed.path == "/api/autodl/test-qbt":
                _load_external_config()
                self._send_json(QBittorrentWebAPIClient().test_connection())
                return

            if parsed.path == "/api/autodl/stop-seeds":
                _load_external_config()
                self._send_json(stop_all_seeding_now())
                return

            if parsed.path == "/api/autodl/run":
                try:
                    _load_external_config()
                    self._send_json(run_autodl_cycle(dry_run=bool(body.get("dry_run", False))))
                except Exception as exc:
                    logger.error("[ControlCenter] /api/autodl/run crashed: %s", exc, exc_info=True)
                    self._send_json({"ok": False, "error": str(exc)}, code=500)
                return

            if parsed.path == "/api/logs/level":
                lvl = str(body.get("level") or "DEBUG").strip().upper()
                cur = dict(_ACTIVE_CONFIG_OVERRIDES)
                cur["LOG_LEVEL"] = lvl
                _save_external_config(cur)
                logger.info("Centralized log level changed via Control Center -> %s", lvl)
                self._send_json({"ok": True, "level": lvl})
                return

            if parsed.path == "/api/logs/export-levels":
                if _LOG_HUB is None:
                    self._send_json({"ok": False, "error": "LogHub not initialized"}, code=500)
                    return
                lvls = body.get("levels") or ["ERROR", "WARNING", "INFO", "TRACE"]
                mode = body.get("mode") or "individual"
                arch = bool(body.get("archive", True))
                fname, payload, ctype = _LOG_HUB.export_logs_by_levels(levels=lvls, mode=mode, archive=arch)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Disposition", 'attachment; filename="{0}"'.format(fname))
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if parsed.path == "/api/logs/clear":
                if _LOG_HUB is not None:
                    _LOG_HUB.clear()
                else:
                    lp = _get_log_file_path()
                    try:
                        open(lp, "w", encoding="utf-8").close()
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, code=500)
                        return
                self._send_json({"ok": True})
                return

            if parsed.path == "/api/anilist/sync":
                auth = _load_auth_payload(_find_data_file(ANILIST_AUTH_FILENAME))
                if not auth or not auth.get("access_token"):
                    self._send_json({"error": "Not authorized yet. Run `python nyaasi.py` once to authorize AniList."}, code=400)
                    return
                try:
                    fresh = fetch_anilist_anime_lists(
                        auth["access_token"],
                        user_id=auth.get("user_id"),
                        username=auth.get("username"),
                        statuses=ANILIST_STATUSES,
                        timeout=ANILIST_API_TIMEOUT,
                    )
                    _atomic_write_json(_find_data_file(ANILIST_CACHE_FILENAME), fresh, restrict_perms=False)
                    self._send_json({"ok": True, "anime_count": fresh["anime_count"], "title_count": fresh["title_count"]})
                except Exception as exc:
                    self._send_json({"error": str(exc)}, code=500)
                return

            if parsed.path == "/api/anilist/logout":
                for fn in (ANILIST_AUTH_FILENAME, ANILIST_CACHE_FILENAME):
                    fp = _find_data_file(fn)
                    if os.path.isfile(fp):
                        try:
                            os.remove(fp)
                        except OSError:
                            pass
                self._send_json({"ok": True})
                return

            self._send_json({"error": "Not found"}, code=404)

    class _ReusableThreadingHTTPServer(http.server.ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
    srv = _ReusableThreadingHTTPServer(("127.0.0.1", int(port)), ControlCenterHandler)
    actual_port = srv.server_address[1]
    url = "http://127.0.0.1:{0}/?token={1}".format(actual_port, session_token)
    print("READY " + url, flush=True)
    logger.info("Control Center loopback server listening on 127.0.0.1:%d", actual_port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def run_gui_tk():
    """Zero-dependency pure-Python tkinter desktop fallback Control Center (no web browser)."""
    import tkinter as tk
    from tkinter import ttk, messagebox
    _load_external_config()
    root = tk.Tk()
    root.title("Nyaa.si AniList Control Center v4.5.0 (Fallback Desktop GUI)")
    root.geometry("920x660")
    root.configure(bg="#0b111b")

    nb = ttk.Notebook(root)
    nb.pack(fill="both", expand=True, padx=10, pady=10)
    vars_map = {}
    group_titles = {
        "autodl": "Auto-DL & WinSW",
        "search": "Search & Display",
        "anilist": "AniList & Matching",
        "network": "Network & Mirrors",
        "query": "Query & Dedup",
        "security": "Auth, Security & Logs",
    }
    for gkey, gtitle in group_titles.items():
        frame = tk.Frame(nb, bg="#111927")
        nb.add(frame, text=gtitle)
        canvas = tk.Canvas(frame, bg="#111927", highlightthickness=0)
        sb = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#111927")
        inner.bind("<Configure>", lambda e, c=canvas: c.configure(scrollregion=c.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for item in CONFIG_SCHEMA:
            if item["group"] != gkey:
                continue
            row = tk.Frame(inner, bg="#162133", padx=8, pady=6)
            row.pack(fill="x", padx=8, pady=3)
            tk.Label(row, text=item["key"], fg="#f1f5f9", bg="#162133", font=("Consolas", 10, "bold")).pack(anchor="w")
            tk.Label(row, text=item["desc"], fg="#8ea0ba", bg="#162133", font=("Segoe UI", 9)).pack(anchor="w")
            cur = globals().get(item["key"])
            if item["type"] == "bool":
                v = tk.BooleanVar(value=bool(cur))
                tk.Checkbutton(row, variable=v, bg="#162133", fg="#e6edf7", selectcolor="#0b111b").pack(anchor="w")
            else:
                txt = ", ".join(cur) if isinstance(cur, (list, tuple)) else str(cur)
                v = tk.StringVar(value=txt)
                tk.Entry(row, textvariable=v, width=60, bg="#0b111b", fg="#e6edf7", insertbackground="#38bdf8").pack(anchor="w", pady=2)
            vars_map[item["key"]] = (item, v)

    def _on_save():
        out = {}
        for k, (item, v) in vars_map.items():
            out[k] = v.get()
        p, cnt = _save_external_config(out)
        messagebox.showinfo("Saved", "Saved {0} settings to {1}".format(cnt, p))

    bar = tk.Frame(root, bg="#0b111b")
    bar.pack(fill="x", padx=10, pady=(0, 10))
    tk.Button(bar, text="Save to nyaasi_config.json", command=_on_save, bg="#0284c7", fg="#ffffff", padx=14, pady=6).pack(side="right")
    root.mainloop()
    return 0


def launch_control_center_gui():
    """Launch NyaasiControlCenter.exe (self-contained native WebView2 window) or tkinter fallback."""
    script_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    exe_path = os.path.join(script_dir, "NyaasiControlCenter.exe")
    if os.name == "nt" and os.path.isfile(exe_path):
        subprocess.Popen([exe_path, "--script", os.path.abspath(__file__)])
        return 0
    return run_gui_tk()


if __name__ == '__main__':
    sys.exit(run_anilist_setup_and_sync())
