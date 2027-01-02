#include "vault_engine.hpp"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <mutex>
#include <regex>
#include <set>
#include <sstream>

#include <sqlite3.h>
#include <zlib.h>

#include "crypt15_decrypt.hpp"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

namespace wvs {

namespace {

std::string to_lower(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return s;
}

std::string utc_now_str() {
    const auto now = std::chrono::system_clock::now();
    const std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
#ifdef _WIN32
    gmtime_s(&tm_buf, &tt);
#else
    gmtime_r(&tt, &tm_buf);
#endif
    std::ostringstream oss;
    oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S UTC");
    return oss.str();
}

std::string col_text(sqlite3_stmt* st, int idx) {
    const unsigned char* p = sqlite3_column_text(st, idx);
    return p ? std::string(reinterpret_cast<const char*>(p)) : std::string{};
}

std::set<std::string> get_table_columns(sqlite3* conn, const char* table_name) {
    std::set<std::string> cols;
    sqlite3_stmt* st = nullptr;
    const std::string sql = std::string("PRAGMA table_info(") + table_name + ");";
    if (sqlite3_prepare_v2(conn, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            cols.insert(to_lower(col_text(st, 1)));
        }
        sqlite3_finalize(st);
    }
    return cols;
}

std::int64_t parse_iso8601_utc_ms(const std::string& iso) {
    if (iso.size() < 19) return 0;
    int y = 0, mo = 0, d = 0, hh = 0, mm = 0, ss = 0;
    if (std::sscanf(iso.c_str(), "%4d-%2d-%2dT%2d:%2d:%2d", &y, &mo, &d, &hh, &mm, &ss) != 6 &&
        std::sscanf(iso.c_str(), "%4d-%2d-%2d %2d:%2d:%2d", &y, &mo, &d, &hh, &mm, &ss) != 6) {
        return 0;
    }
    if (y < 1970 || mo < 1 || mo > 12 || d < 1 || d > 31) return 0;
    std::tm tm_utc{};
    tm_utc.tm_year = y - 1900;
    tm_utc.tm_mon = mo - 1;
    tm_utc.tm_mday = d;
    tm_utc.tm_hour = hh;
    tm_utc.tm_min = mm;
    tm_utc.tm_sec = ss;
#ifdef _WIN32
    const std::time_t tt = _mkgmtime(&tm_utc);
#else
    const std::time_t tt = timegm(&tm_utc);
#endif
    if (tt <= 0) return 0;
    return static_cast<std::int64_t>(tt) * 1000LL;
}

std::tuple<std::string, std::string, std::int64_t> format_epoch_ms_local(std::int64_t ts_ms) {
    const std::time_t tt = static_cast<std::time_t>(ts_ms / 1000LL);
    std::tm tm_buf{};
#ifdef _WIN32
    localtime_s(&tm_buf, &tt);
#else
    localtime_r(&tt, &tm_buf);
#endif
    std::ostringstream m_oss, d_oss;
    m_oss << std::put_time(&tm_buf, "%Y-%m");
    d_oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S");
    return {m_oss.str(), d_oss.str(), ts_ms};
}

// Timestamp priority: 1) msgstore exact epoch ms -> 2) Google Drive modifiedTime -> 3) filename YYYYMMDD -> 4) now
std::tuple<std::string, std::string, std::int64_t> extract_month_and_datetime(
    const std::string& file_name,
    const std::string& modified_time,
    std::int64_t timestamp_ms = 0) {
    if (timestamp_ms > 100000000000LL) {
        return format_epoch_ms_local(timestamp_ms);
    }
    if (timestamp_ms > 1000000000LL && timestamp_ms <= 100000000000LL) {
        // Seconds epoch -> milliseconds
        return format_epoch_ms_local(timestamp_ms * 1000LL);
    }

    const std::int64_t drive_ms = parse_iso8601_utc_ms(modified_time);
    if (drive_ms > 100000000000LL) {
        return format_epoch_ms_local(drive_ms);
    }

    static const std::regex kDateRe(R"((20\d{2})[-_]?(\d{2})[-_]?(\d{2}))");
    std::smatch m;
    if (std::regex_search(file_name, m, kDateRe)) {
        const int y = std::stoi(m[1].str());
        const int mo = std::stoi(m[2].str());
        const int d = std::stoi(m[3].str());
        if (mo >= 1 && mo <= 12 && d >= 1 && d <= 31) {
            std::tm tm_buf{};
            tm_buf.tm_year = y - 1900;
            tm_buf.tm_mon = mo - 1;
            tm_buf.tm_mday = d;
            tm_buf.tm_hour = 12;
            const std::time_t tt = std::mktime(&tm_buf);
            if (tt > 0) return format_epoch_ms_local(static_cast<std::int64_t>(tt) * 1000LL);
        }
    }

    const auto now_ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                            std::chrono::system_clock::now().time_since_epoch())
                            .count();
    return format_epoch_ms_local(now_ms);
}

std::string digits_only(const std::string& raw) {
    std::string d;
    d.reserve(raw.size());
    for (unsigned char c : raw) {
        if (std::isdigit(c)) d.push_back(static_cast<char>(c));
    }
    return d;
}

void insert_contact_keys(std::map<std::string, std::string>& contacts,
                         const std::string& jid_or_phone,
                         const std::string& name,
                         bool high_priority = false) {
    if (jid_or_phone.empty() || name.empty()) return;
    if (high_priority || !contacts.contains(jid_or_phone)) contacts[jid_or_phone] = name;
    const auto at = jid_or_phone.find('@');
    const std::string bare = (at != std::string::npos) ? jid_or_phone.substr(0, at) : jid_or_phone;
    if (!bare.empty() && (high_priority || !contacts.contains(bare))) contacts[bare] = name;
    const std::string digs = digits_only(bare);
    if (digs.size() >= 7) {
        if (high_priority || !contacts.contains(digs)) contacts[digs] = name;
        if (high_priority || !contacts.contains(digs + "@s.whatsapp.net")) contacts[digs + "@s.whatsapp.net"] = name;
        if (digs.size() >= 10) {
            const std::string tail10 = digs.substr(digs.size() - 10);
            const std::string tkey = "tail10:" + tail10;
            if (high_priority || !contacts.contains(tkey)) contacts[tkey] = name;
        }
    }
}

std::string lookup_contact_name(const std::map<std::string, std::string>& contacts,
                                const std::string& raw_jid,
                                const std::string& bare) {
    if (!raw_jid.empty()) {
        if (const auto it = contacts.find(raw_jid); it != contacts.end() && !it->second.empty()) return it->second;
    }
    if (!bare.empty()) {
        if (const auto it = contacts.find(bare); it != contacts.end() && !it->second.empty()) return it->second;
        const std::string digs = digits_only(bare);
        if (!digs.empty()) {
            if (const auto it = contacts.find(digs); it != contacts.end() && !it->second.empty()) return it->second;
            if (digs.size() >= 10) {
                const std::string tkey = "tail10:" + digs.substr(digs.size() - 10);
                if (const auto it = contacts.find(tkey); it != contacts.end() && !it->second.empty()) return it->second;
            }
        }
    }
    return {};
}

// Merge contacts from a decrypted wa.db file into an existing contacts map (newer overrides older)
void merge_wa_contacts_into(const std::filesystem::path& wa_db_path,
                            std::map<std::string, std::string>& contacts,
                            TraceLogger* logger = nullptr) {
    std::error_code ec;
    if (wa_db_path.empty() || !std::filesystem::exists(wa_db_path, ec)) return;
    sqlite3* conn = nullptr;
    if (sqlite3_open(wa_db_path.string().c_str(), &conn) != SQLITE_OK) {
        if (conn) sqlite3_close(conn);
        return;
    }

    int loaded = 0;
    int wa_contacts_rows = 0;
    const auto cols = get_table_columns(conn, "wa_contacts");
    if (cols.contains("jid")) {
        const std::string dn_col = cols.contains("display_name") ? "display_name" : "''";
        const std::string wn_col = cols.contains("wa_name") ? "wa_name" : "''";
        const std::string gn_col = cols.contains("given_name") ? "given_name" : "''";
        const std::string fn_col = cols.contains("family_name") ? "family_name" : "''";
        const std::string sn_col = cols.contains("sort_name") ? "sort_name" : "''";
        const std::string nn_col = cols.contains("nickname") ? "nickname" : "''";
        const std::string co_col = cols.contains("company") ? "company" : "''";
        const std::string lid_col = cols.contains("lid") ? "lid" : "''";
        const std::string sql = "SELECT jid, " + dn_col + ", " + wn_col + ", " + gn_col + ", " + fn_col + ", " +
                                sn_col + ", " + nn_col + ", " + co_col + ", " + lid_col +
                                " FROM wa_contacts WHERE jid IS NOT NULL;";
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                ++wa_contacts_rows;
                const std::string jid = col_text(st, 0);
                const std::string dname = col_text(st, 1);
                const std::string wname = col_text(st, 2);
                const std::string gname = col_text(st, 3);
                const std::string fname = col_text(st, 4);
                const std::string sname = col_text(st, 5);
                const std::string nname = col_text(st, 6);
                const std::string comp = col_text(st, 7);
                const std::string lid = col_text(st, 8);
                std::string full_gf = gname;
                if (!fname.empty()) full_gf += (full_gf.empty() ? "" : " ") + fname;
                const std::string best = !dname.empty() ? dname
                                       : (!full_gf.empty() ? full_gf
                                       : (!sname.empty() ? sname
                                       : (!wname.empty() ? wname
                                       : (!nname.empty() ? nname : comp))));
                if (!jid.empty() && !best.empty()) {
                    insert_contact_keys(contacts, jid, best, !dname.empty());
                    if (!lid.empty()) insert_contact_keys(contacts, lid, best, !dname.empty());
                    ++loaded;
                }
            }
            sqlite3_finalize(st);
        }
    }

    // Fallback Table 2: wa_vnames (verified business/contact names)
    const auto vn_cols = get_table_columns(conn, "wa_vnames");
    if (vn_cols.contains("jid") && vn_cols.contains("verified_name")) {
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn, "SELECT jid, verified_name FROM wa_vnames WHERE jid IS NOT NULL AND verified_name IS NOT NULL AND verified_name != '';", -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                const std::string jid = col_text(st, 0);
                const std::string vn = col_text(st, 1);
                if (!jid.empty() && !vn.empty()) {
                    insert_contact_keys(contacts, jid, vn, false);
                    ++loaded;
                }
            }
            sqlite3_finalize(st);
        }
    }

    // Fallback Table 3: wa_biz_profiles (business_name / tag)
    const auto bp_cols = get_table_columns(conn, "wa_biz_profiles");
    if (bp_cols.contains("jid") && (bp_cols.contains("business_name") || bp_cols.contains("tag"))) {
        const std::string bcol = bp_cols.contains("business_name") ? "business_name" : "tag";
        const std::string bsql = "SELECT jid, " + bcol + " FROM wa_biz_profiles WHERE jid IS NOT NULL AND " + bcol + " IS NOT NULL AND " + bcol + " != '';";
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn, bsql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                const std::string jid = col_text(st, 0);
                const std::string bn = col_text(st, 1);
                if (!jid.empty() && !bn.empty()) {
                    insert_contact_keys(contacts, jid, bn, false);
                    ++loaded;
                }
            }
            sqlite3_finalize(st);
        }
    }

    // Fallback Tables 4-7: wa_address_book, wa_contact_details, wa_contacts_created_within_wa, wa_vnames_localized
    for (const char* extra_tbl : {"wa_address_book", "wa_contact_details", "wa_contacts_created_within_wa", "wa_vnames_localized"}) {
        const auto ecols = get_table_columns(conn, extra_tbl);
        const std::string jcol = ecols.contains("jid") ? "jid" : (ecols.contains("raw_jid") ? "raw_jid" : "");
        if (jcol.empty()) continue;
        std::string ncol;
        for (const char* cand : {"display_name", "verified_name", "full_name", "wa_name", "given_name", "name"}) {
            if (ecols.contains(cand)) { ncol = cand; break; }
        }
        if (ncol.empty()) continue;
        const std::string esql = "SELECT " + jcol + ", " + ncol + " FROM " + extra_tbl +
                                 " WHERE " + jcol + " IS NOT NULL AND " + ncol + " IS NOT NULL AND " + ncol + " != '';";
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn, esql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                const std::string jid = col_text(st, 0);
                const std::string nm = col_text(st, 1);
                if (!jid.empty() && !nm.empty()) {
                    insert_contact_keys(contacts, jid, nm, false);
                    ++loaded;
                }
            }
            sqlite3_finalize(st);
        }
    }

    // Diagnostic dump if 0 contacts merged so user/dev sees exact wa.db contents
    if (loaded == 0 && logger) {
        std::string tbls;
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;", -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                if (!tbls.empty()) tbls += ",";
                tbls += col_text(st, 0);
            }
            sqlite3_finalize(st);
        }
        logger->debug("wa.db diagnostic (" + wa_db_path.filename().string() + "): wa_contacts_rows=" +
                      std::to_string(wa_contacts_rows) + ", tables=[" + tbls +
                      "]. Tip: Import Google Contacts .vcf/.csv in Contacts & LID Mapper if Android wa.db omits address-book names.");
    }

    sqlite3_close(conn);
    if (logger) {
        logger->trace("Merged " + std::to_string(loaded) + " contacts from " + wa_db_path.filename().string());
    }
}

std::string classify_unmatched_bucket(std::int64_t file_ts_ms, std::int64_t max_msgstore_ts_ms) {
    constexpr std::int64_t kOneDayMs = 86400000LL;
    if (max_msgstore_ts_ms > 0 && file_ts_ms > 0 && file_ts_ms < (max_msgstore_ts_ms - kOneDayMs)) {
        return "_Orphaned_Deleted_Message";
    }
    return "_Pending_Next_Backup";
}

// Re-resolve pending & orphaned rows purely inside local ProtectedDatabase (zero Drive mutations)
int reresolve_db_rows_locally(ProtectedDatabase& db,
                              const MediaMatchBundle& bundle,
                              TraceLogger* logger,
                              const std::atomic<bool>* stop_flag) {
    const auto rows = db.query_pending_drive_files();
    std::vector<SyncedFileRow> updated_batch;
    int resolved_matched = 0;
    int reclassified_orphaned = 0;
    for (auto r : rows) {
        if (stop_flag && stop_flag->load()) break;
        std::string match_mode;
        const MediaIndexEntry* hit = lookup_media_entry(bundle, r.file_name, r.size_bytes, r.timestamp_ms, &match_mode);
        if (hit && !hit->chat_name.empty()) {
            const std::string new_chat = sanitize_folder_name(hit->chat_name);
            if (new_chat == "_Pending_Next_Backup" || new_chat == "_Orphaned_Deleted_Message") continue;
            if (is_pending_chat_name(r.chat_name) && !is_pending_chat_name(new_chat)) {
                r.synced_from_pending_at = local_now_str();
            }
            r.chat_id = hit->chat_id;
            r.chat_name = new_chat;
            if (!hit->month.empty()) r.month = hit->month;
            if (!hit->date_time.empty()) r.date_time = hit->date_time;
            if (hit->timestamp_ms) r.timestamp_ms = hit->timestamp_ms;
            if (!hit->direction.empty()) r.direction = hit->direction;
            if (!hit->sender_jid.empty()) r.sender_jid = hit->sender_jid;
            if (!hit->mime_type.empty()) r.mime_type = hit->mime_type;
            if (!hit->caption.empty()) r.caption = hit->caption;
            if (!hit->media_hash.empty()) r.media_hash = hit->media_hash;
            if (!hit->message_id.empty()) r.message_id = hit->message_id;
            if (hit->duration_sec) r.duration_sec = hit->duration_sec;
            if (hit->width) r.width = hit->width;
            if (hit->height) r.height = hit->height;
            if (logger) {
                logger->trace("Re-resolved file=" + r.file_name + " chat=" + new_chat + " via=" + match_mode);
            }
            updated_batch.push_back(std::move(r));
            ++resolved_matched;
        } else {
            const std::string bucket = classify_unmatched_bucket(r.timestamp_ms, bundle.max_msgstore_ts_ms);
            if (r.chat_name != bucket) {
                r.chat_name = bucket;
                updated_batch.push_back(std::move(r));
                ++reclassified_orphaned;
            }
        }
    }
    if (!updated_batch.empty()) {
        db.upsert_synced_files_batch(updated_batch);
        if (logger) {
            logger->success("Local re-resolve updated " + std::to_string(updated_batch.size()) +
                            " entries (" + std::to_string(resolved_matched) + " matched to chats, " +
                            std::to_string(reclassified_orphaned) + " reclassified as orphaned/pending).");
        }
    }
    return resolved_matched;
}

bool is_whatsapp_internal_junk(const DriveFileMeta& f) {
    if (f.size_bytes <= 0) return true;
    const std::string nm_low = to_lower(f.name);
    if (nm_low.empty() || nm_low.starts_with(".")) return true;
    if (nm_low == "wvs_notif_events.jsonl" || nm_low == "wvs_notif_events.csv") return true;
    if (nm_low.ends_with(".crypt15") || nm_low.ends_with(".crypt14") || nm_low.ends_with(".nomedia") ||
        nm_low.ends_with(".tmp") || nm_low.ends_with(".bak") || nm_low.ends_with(".enc") ||
        nm_low.ends_with(".thumb") || nm_low.ends_with(".db") || nm_low.ends_with(".db-wal") ||
        nm_low.ends_with(".db-shm") || nm_low.ends_with(".log")) {
        return true;
    }

    std::string rel_low = to_lower(f.rel_path);
    std::replace(rel_low.begin(), rel_low.end(), '\\', '/');
    // Skip any hidden dot-folder segment (.Shared, .Thumbs, .Statuses, .Links, .StickerThumbs, .Trash, etc.)
    {
        std::istringstream iss(rel_low);
        std::string seg;
        while (std::getline(iss, seg, '/')) {
            if (!seg.empty() && seg[0] == '.') return true;
            if (seg == "databases" || seg == "backups" || seg == "cache" || seg == "code_cache" ||
                seg == "logs" || seg == "shared_prefs" || seg == "no_backup" || seg == "app_textures" ||
                seg == "wallpaper" || seg == "whatsapp profile pictures" || seg == "profile pictures") {
                return true;
            }
        }
    }

    const std::string ext = to_lower(std::filesystem::path(f.name).extension().string());
    // Skip extensionless WhatsApp internal cache/hash blobs (e.g. -XrxLdrpAODKC54...)
    if (ext.empty()) return true;
    return false;
}

} // namespace

std::string local_now_str() {
    const auto now = std::chrono::system_clock::now();
    const std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
#ifdef _WIN32
    localtime_s(&tm_buf, &tt);
#else
    localtime_r(&tt, &tm_buf);
#endif
    std::ostringstream oss;
    oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S");
    return oss.str();
}

nlohmann::json default_config() {
    return {
        {"vault_root", ""},
        {"local_cache_dir", ""},
        {"crypt15_key_hex", ""},
        {"contacts_map", nlohmann::json::object()},
        {"auto_refile_pending", true},
        {"include_sent_folder", true},
        {"skip_stickers", false},
        {"sync_media", true},
        {"sync_databases", true},
        {"sync_wa_db", true},
        {"always_admin", false},
        {"log_level", "INFO"},
        {"gdrive_client_id", ""},
        {"gdrive_client_secret", ""},
        {"gdrive_source_folder_id", ""},
        {"gdrive_source_folder_name", ""},
        {"close_to_tray", true},
        {"start_minimized_to_tray", false},
        {"tray_notifications", true},
        {"cloud_auto_sync", false},
        {"cloud_sync_interval_minutes", 15},
        {"cloud_workers", 6},
        {"window_width", 1240},
        {"window_height", 780},
        {"window_x", -1},
        {"window_y", -1},
        {"window_maximized", false},
        {"explorer_splitter_sizes", nlohmann::json::array({260, 920})},
        {"pending_splitter_sizes", nlohmann::json::array({260, 920})},
        {"visible_columns", nlohmann::json::array({"file_name", "chat_name", "category", "date_time", "synced_from_pending_at", "size_bytes", "direction"})},
        {"column_order", nlohmann::json::array()},
        {"column_widths", nlohmann::json::object()},
        {"sort_column", "date_time"},
        {"sort_order", "desc"},
        {"pending_visible_columns", nlohmann::json::array({"file_name", "chat_name", "category", "date_time", "size_bytes", "direction"})},
        {"pending_column_order", nlohmann::json::array()},
        {"pending_column_widths", nlohmann::json::object()},
        {"pending_sort_column", "date_time"},
        {"pending_sort_order", "desc"},
        {"hover_preview_enabled", true},
        {"hover_preview_delay_ms", 450},
        {"hover_preview_width", 360},
        {"hover_preview_height", 320},
        {"default_download_dir", ""},
        {"download_create_subfolders", true},
    };
}

std::filesystem::path get_app_base_dir() {
#ifdef _WIN32
    wchar_t buf[MAX_PATH];
    const DWORD n = GetModuleFileNameW(nullptr, buf, MAX_PATH);
    if (n > 0) return std::filesystem::path(buf).parent_path();
#endif
    return std::filesystem::current_path();
}

std::filesystem::path get_config_path(const std::filesystem::path& base_dir) {
    return (base_dir.empty() ? get_app_base_dir() : base_dir) / "config.json";
}

nlohmann::json load_config(const std::filesystem::path& config_path) {
    const auto p = config_path.empty() ? get_config_path() : config_path;
    nlohmann::json cfg = default_config();
    std::error_code ec;
    if (std::filesystem::exists(p, ec)) {
        try {
            std::ifstream f(p);
            const auto loaded = nlohmann::json::parse(f);
            if (loaded.is_object()) {
                for (auto& [k, v] : loaded.items()) cfg[k] = v;
            }
        } catch (...) {
        }
    }
    return cfg;
}

std::filesystem::path save_config(const nlohmann::json& cfg, const std::filesystem::path& config_path) {
    const auto p = config_path.empty() ? get_config_path() : config_path;
    std::error_code ec;
    std::filesystem::create_directories(p.parent_path(), ec);
    const auto tmp = std::filesystem::path(p.string() + ".tmp");
    std::ofstream f(tmp);
    f << cfg.dump(2);
    f.close();
    std::filesystem::remove(p, ec);
    std::filesystem::rename(tmp, p, ec);
    return p;
}

std::filesystem::path get_local_cache_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    const std::string custom = cfg.value("local_cache_dir", "");
    const auto root = !custom.empty() ? std::filesystem::path(custom)
                                      : ((base_dir.empty() ? get_app_base_dir() : base_dir) / "_local_cache");
    std::error_code ec;
    auto norm = root;
    norm.make_preferred();
    std::filesystem::create_directories(norm, ec);
    return norm;
}

std::filesystem::path get_state_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    const auto p = get_local_cache_dir(cfg, base_dir) / "_state";
    std::error_code ec;
    std::filesystem::create_directories(p, ec);
    return p;
}

std::filesystem::path get_staging_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    const auto p = get_local_cache_dir(cfg, base_dir) / "_staging";
    std::error_code ec;
    std::filesystem::create_directories(p, ec);
    return p;
}

std::filesystem::path get_preview_cache_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    const auto p = get_local_cache_dir(cfg, base_dir) / "_preview_cache";
    std::error_code ec;
    std::filesystem::create_directories(p, ec);
    return p;
}

std::filesystem::path get_gdrive_token_path(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    return get_local_cache_dir(cfg, base_dir) / "_gdrive_token.json";
}

GDriveClient build_gdrive_client(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    return GDriveClient(cfg.value("gdrive_client_id", ""),
                        cfg.value("gdrive_client_secret", ""),
                        get_gdrive_token_path(cfg, base_dir));
}

ProtectedDatabase get_protected_db(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    return ProtectedDatabase(get_state_dir(cfg, base_dir));
}

std::string sanitize_folder_name(const std::string& name) {
    std::string out;
    out.reserve(name.size());
    for (unsigned char c : name) {
        if (c < 0x20 || c == '<' || c == '>' || c == ':' || c == '"' || c == '/' || c == '\\' || c == '|' || c == '?' || c == '*') {
            out.push_back('_');
        } else {
            out.push_back(static_cast<char>(c));
        }
    }
    while (!out.empty() && (out.front() == ' ' || out.front() == '.')) out.erase(out.begin());
    while (!out.empty() && (out.back() == ' ' || out.back() == '.')) out.pop_back();
    if (out.size() > 96) out.resize(96);
    return out.empty() ? "_Pending_Next_Backup" : out;
}

std::string detect_category(const std::string& rel_path, const std::string& file_name) {
    const std::string low = to_lower(rel_path);
    if (low.find("whatsapp images") != std::string::npos) return "Images";
    if (low.find("whatsapp video") != std::string::npos) return "Videos";
    if (low.find("whatsapp documents") != std::string::npos) return "Documents";
    if (low.find("whatsapp audio") != std::string::npos) return "Audio";
    if (low.find("whatsapp voice notes") != std::string::npos) return "Voice Notes";
    if (low.find("whatsapp animated gifs") != std::string::npos) return "GIFs";
    if (low.find("whatsapp stickers") != std::string::npos) return "Stickers";

    const std::string ext = to_lower(std::filesystem::path(file_name).extension().string());
    if (ext == ".jpg" || ext == ".jpeg" || ext == ".png" || ext == ".webp" || ext == ".heic" || ext == ".bmp") return "Images";
    if (ext == ".mp4" || ext == ".mov" || ext == ".mkv" || ext == ".3gp" || ext == ".avi" || ext == ".webm") return "Videos";
    if (ext == ".opus" || ext == ".mp3" || ext == ".m4a" || ext == ".aac" || ext == ".ogg" || ext == ".wav") return "Audio";
    if (ext == ".pdf" || ext == ".doc" || ext == ".docx" || ext == ".xls" || ext == ".xlsx" || ext == ".ppt" ||
        ext == ".pptx" || ext == ".txt" || ext == ".zip" || ext == ".rar" || ext == ".7z" || ext == ".apk" || ext == ".csv")
        return "Documents";
    if (ext == ".was") return "Stickers";
    return "Other";
}

std::map<std::string, std::string> load_wa_contacts_map(const std::filesystem::path& wa_db_path,
                                                        const nlohmann::json& custom_map) {
    std::map<std::string, std::string> contacts;
    merge_wa_contacts_into(wa_db_path, contacts);
    if (custom_map.is_object()) {
        for (const auto& [k, v] : custom_map.items()) {
            if (v.is_string() && !v.get<std::string>().empty()) insert_contact_keys(contacts, k, v.get<std::string>(), true);
        }
    }
    return contacts;
}

static std::vector<std::string> split_csv_line(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    bool in_q = false;
    for (size_t i = 0; i < line.size(); ++i) {
        char c = line[i];
        if (in_q) {
            if (c == '"' && i + 1 < line.size() && line[i + 1] == '"') {
                cur.push_back('"');
                ++i;
            } else if (c == '"') {
                in_q = false;
            } else {
                cur.push_back(c);
            }
        } else {
            if (c == '"') in_q = true;
            else if (c == ',') { out.push_back(cur); cur.clear(); }
            else if (c != '\r') cur.push_back(c);
        }
    }
    out.push_back(cur);
    return out;
}

std::map<std::string, std::string> parse_contacts_file(const std::filesystem::path& path) {
    std::map<std::string, std::string> out;
    std::ifstream f(path);
    if (!f) return out;
    const std::string ext = to_lower(path.extension().string());
    if (ext == ".vcf" || ext == ".vcard") {
        std::string line, cur_name;
        std::vector<std::string> cur_phones;
        auto flush = [&]() {
            if (!cur_name.empty()) {
                for (const auto& ph : cur_phones) {
                    const std::string d = digits_only(ph);
                    if (d.size() >= 7) out[d] = cur_name;
                }
            }
            cur_name.clear();
            cur_phones.clear();
        };
        while (std::getline(f, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            const std::string low = to_lower(line);
            if (low == "begin:vcard") {
                cur_name.clear();
                cur_phones.clear();
            } else if (low == "end:vcard") {
                flush();
            } else if (low.starts_with("fn:") || low.starts_with("fn;")) {
                const auto col = line.find(':');
                if (col != std::string::npos) {
                    const std::string val = line.substr(col + 1);
                    if (!val.empty()) cur_name = val;
                }
            } else if (cur_name.empty() && (low.starts_with("n:") || low.starts_with("n;"))) {
                const auto col = line.find(':');
                if (col != std::string::npos) {
                    std::string val = line.substr(col + 1);
                    std::replace(val.begin(), val.end(), ';', ' ');
                    while (!val.empty() && val.front() == ' ') val.erase(val.begin());
                    while (!val.empty() && val.back() == ' ') val.pop_back();
                    if (!val.empty()) cur_name = val;
                }
            } else if (low.starts_with("tel:") || low.starts_with("tel;")) {
                const auto col = line.find(':');
                if (col != std::string::npos) cur_phones.push_back(line.substr(col + 1));
            }
        }
        flush();
    } else {
        // Google Contacts CSV or generic Name,Phone CSV
        std::string hdr_line;
        if (!std::getline(f, hdr_line)) return out;
        if (hdr_line.size() >= 3 && static_cast<unsigned char>(hdr_line[0]) == 0xEF &&
            static_cast<unsigned char>(hdr_line[1]) == 0xBB && static_cast<unsigned char>(hdr_line[2]) == 0xBF) {
            hdr_line.erase(0, 3);
        }
        const auto hdrs = split_csv_line(hdr_line);
        int name_idx = -1, first_idx = -1, last_idx = -1;
        std::vector<int> phone_idxs;
        for (int i = 0; i < static_cast<int>(hdrs.size()); ++i) {
            const std::string h = to_lower(hdrs[static_cast<size_t>(i)]);
            if (h == "name" || h == "full name" || h == "display name") name_idx = i;
            else if (h == "first name" || h == "given name") first_idx = i;
            else if (h == "last name" || h == "family name") last_idx = i;
            else if (h.find("phone") != std::string::npos && h.find("type") == std::string::npos && h.find("label") == std::string::npos) {
                phone_idxs.push_back(i);
            }
        }
        std::string line;
        while (std::getline(f, line)) {
            if (line.empty()) continue;
            const auto cols = split_csv_line(line);
            std::string cname;
            if (name_idx >= 0 && name_idx < static_cast<int>(cols.size())) cname = cols[static_cast<size_t>(name_idx)];
            if (cname.empty()) {
                std::string fn = (first_idx >= 0 && first_idx < static_cast<int>(cols.size())) ? cols[static_cast<size_t>(first_idx)] : "";
                std::string ln = (last_idx >= 0 && last_idx < static_cast<int>(cols.size())) ? cols[static_cast<size_t>(last_idx)] : "";
                cname = fn + (!fn.empty() && !ln.empty() ? " " : "") + ln;
            }
            if (cname.empty()) continue;
            for (int pi : phone_idxs) {
                if (pi >= static_cast<int>(cols.size())) continue;
                std::istringstream pss(cols[static_cast<size_t>(pi)]);
                std::string seg;
                while (std::getline(pss, seg, ':')) {
                    const std::string d = digits_only(seg);
                    if (d.size() >= 7) out[d] = cname;
                }
            }
        }
    }
    return out;
}

static std::string infer_notif_category(const std::string& raw_cat, const std::string& text) {
    const std::string c = to_lower(raw_cat);
    if (c == "images" || c == "image" || c == "photo") return "Images";
    if (c == "videos" || c == "video") return "Videos";
    if (c == "documents" || c == "document" || c == "doc") return "Documents";
    if (c == "voice notes" || c == "voice" || c == "ptt") return "Voice Notes";
    if (c == "audio") return "Audio";
    if (c == "gifs" || c == "gif") return "GIFs";
    if (c == "stickers" || c == "sticker") return "Stickers";
    const std::string t = to_lower(text);
    if (t.find("photo") != std::string::npos || t.find("image") != std::string::npos || t.find("ð·") != std::string::npos) return "Images";
    if (t.find("video") != std::string::npos || t.find("ð¥") != std::string::npos) return "Videos";
    if (t.find("voice") != std::string::npos || t.find("ð¤") != std::string::npos) return "Voice Notes";
    if (t.find("audio") != std::string::npos || t.find("ðµ") != std::string::npos) return "Audio";
    if (t.find("gif") != std::string::npos) return "GIFs";
    if (t.find("sticker") != std::string::npos) return "Stickers";
    if (t.find("document") != std::string::npos || t.find(".pdf") != std::string::npos ||
        t.find(".docx") != std::string::npos || t.find(".xlsx") != std::string::npos ||
        t.find(".zip") != std::string::npos || t.find("ð") != std::string::npos) return "Documents";
    return "";
}

std::vector<NotifMediaEvent> load_notif_events_file(const std::filesystem::path& path) {
    std::vector<NotifMediaEvent> out;
    std::ifstream f(path);
    if (!f) return out;
    const std::string ext = to_lower(path.extension().string());
    std::string line;
    bool first_line = true;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        if (ext == ".csv") {
            if (first_line && to_lower(line).find("chat") != std::string::npos) { first_line = false; continue; }
            first_line = false;
            const auto cols = split_csv_line(line);
            if (cols.size() < 2) continue;
            NotifMediaEvent ev;
            try {
                ev.ts_ms = std::stoll(cols[0]);
                if (ev.ts_ms > 0 && ev.ts_ms < 100000000000LL) ev.ts_ms *= 1000LL;
            } catch (...) {
                ev.ts_ms = parse_iso8601_utc_ms(cols[0]);
            }
            ev.chat_name = cols[1];
            if (cols.size() > 2) ev.sender = cols[2];
            if (cols.size() > 3) ev.category = cols[3];
            if (cols.size() > 4) ev.text = cols[4];
            ev.category = infer_notif_category(ev.category, ev.text);
            if (ev.ts_ms > 0 && !ev.chat_name.empty()) out.push_back(std::move(ev));
        } else {
            first_line = false;
            try {
                const auto j = nlohmann::json::parse(line);
                if (!j.is_object()) continue;
                NotifMediaEvent ev;
                if (j.contains("ts_ms") && j["ts_ms"].is_number_integer()) ev.ts_ms = j["ts_ms"].get<std::int64_t>();
                else if (j.contains("ts") && j["ts"].is_number_integer()) ev.ts_ms = j["ts"].get<std::int64_t>();
                else if (j.contains("ts") && j["ts"].is_string()) ev.ts_ms = parse_iso8601_utc_ms(j["ts"].get<std::string>());
                if (ev.ts_ms > 0 && ev.ts_ms < 100000000000LL) ev.ts_ms *= 1000LL;
                ev.chat_name = j.value("chat", j.value("title", ""));
                ev.sender = j.value("sender", "");
                ev.text = j.value("text", j.value("body", ""));
                ev.category = infer_notif_category(j.value("category", ""), ev.text);
                if (ev.ts_ms > 0 && !ev.chat_name.empty()) out.push_back(std::move(ev));
            } catch (...) {}
        }
    }
    return out;
}

const NotifMediaEvent* match_notif_event(const std::vector<NotifMediaEvent>& events,
                                         const std::string& category,
                                         std::int64_t file_ts_ms,
                                         const std::string& file_name,
                                         std::int64_t max_window_ms) {
    if (events.empty() || file_ts_ms <= 0) return nullptr;
    const std::string fn_low = to_lower(file_name);
    const NotifMediaEvent* best = nullptr;
    std::int64_t best_score = max_window_ms + 1000000LL;
    for (const auto& ev : events) {
        const std::int64_t delta = std::llabs(ev.ts_ms - file_ts_ms);
        if (delta > max_window_ms) continue;
        // Exact document filename hit inside notification text wins immediately
        if (!fn_low.empty() && fn_low.size() >= 6 && to_lower(ev.text).find(fn_low) != std::string::npos) {
            return &ev;
        }
        std::int64_t penalty = 0;
        if (!ev.category.empty() && !category.empty() && ev.category != category) {
            // Audio vs Voice Notes are compatible; other category mismatches get skipped
            const bool audio_compat = (ev.category == "Audio" || ev.category == "Voice Notes") &&
                                      (category == "Audio" || category == "Voice Notes");
            if (!audio_compat) continue;
            penalty = 5000LL;
        } else if (ev.category.empty()) {
            penalty = 15000LL; // prefer category-confirmed notification over generic text notification
        }
        const std::int64_t score = delta + penalty;
        if (score < best_score) {
            best_score = score;
            best = &ev;
        }
    }
    return best;
}

static std::string image_stem_key(const std::string& file_name) {
    const std::string low = to_lower(file_name);
    const auto dot = low.rfind('.');
    if (dot == std::string::npos || dot == 0) return {};
    const std::string ext = low.substr(dot);
    if (ext == ".jpg" || ext == ".jpeg" || ext == ".webp" || ext == ".png" || ext == ".heic") {
        return low.substr(0, dot);
    }
    return {};
}

const MediaIndexEntry* lookup_media_entry(const MediaMatchBundle& bundle,
                                          const std::string& file_name,
                                          std::int64_t size_bytes,
                                          std::int64_t file_ts_ms,
                                          std::string* match_mode_out) {
    const std::string low = to_lower(file_name);
    // Tier 1: exact lowercase filename match
    if (const auto it = bundle.by_name.find(low); it != bundle.by_name.end()) {
        if (match_mode_out) *match_mode_out = "exact";
        return &it->second;
    }

    // Tier 2: .jpeg <-> .jpg / normalized image stem fallback
    if (low.ends_with(".jpeg")) {
        const std::string swapped = low.substr(0, low.size() - 5) + ".jpg";
        if (const auto it = bundle.by_name.find(swapped); it != bundle.by_name.end()) {
            if (match_mode_out) *match_mode_out = "stem_ext";
            return &it->second;
        }
    } else if (low.ends_with(".jpg")) {
        const std::string swapped = low.substr(0, low.size() - 4) + ".jpeg";
        if (const auto it = bundle.by_name.find(swapped); it != bundle.by_name.end()) {
            if (match_mode_out) *match_mode_out = "stem_ext";
            return &it->second;
        }
    }
    const std::string stem = image_stem_key(low);
    if (!stem.empty()) {
        if (const auto it = bundle.by_stem.find(stem); it != bundle.by_stem.end()) {
            if (match_mode_out) *match_mode_out = "stem_ext";
            return &it->second;
        }
    }

    // Tier 3: exact file_size + timestamp proximity fallback (handles NULL/renamed file_path in msgstore)
    if (size_bytes > 0) {
        if (const auto sit = bundle.by_size.find(size_bytes); sit != bundle.by_size.end() && !sit->second.empty()) {
            constexpr std::int64_t kMaxDeltaMs = 7LL * 86400000LL; // +/- 7 days
            const MediaIndexEntry* best_ts = nullptr;
            std::int64_t best_delta = kMaxDeltaMs + 1;
            std::string unique_chat;
            bool chat_unique = true;
            const MediaIndexEntry* unique_entry = nullptr;

            for (const auto& cand : sit->second) {
                if (cand.chat_name.empty() || cand.chat_name == "_Pending_Next_Backup") continue;
                if (unique_chat.empty()) {
                    unique_chat = cand.chat_name;
                    unique_entry = &cand;
                } else if (unique_chat != cand.chat_name) {
                    chat_unique = false;
                }
                if (file_ts_ms > 0 && cand.timestamp_ms > 0) {
                    const std::int64_t delta = std::llabs(cand.timestamp_ms - file_ts_ms);
                    if (delta < best_delta) {
                        best_delta = delta;
                        best_ts = &cand;
                    }
                }
            }
            if (best_ts && best_delta <= kMaxDeltaMs) {
                if (match_mode_out) *match_mode_out = "size_ts";
                return best_ts;
            }
            if (chat_unique && unique_entry && size_bytes >= 10240) {
                if (match_mode_out) *match_mode_out = "size_unique";
                return unique_entry;
            }
        }
    }

    if (match_mode_out) *match_mode_out = "none";
    return nullptr;
}

void merge_msgstore_media_index_bundle(
    const std::filesystem::path& msgstore_path,
    const std::map<std::string, std::string>& contacts_map,
    MediaMatchBundle& bundle,
    TraceLogger* logger) {
    std::error_code ec;
    if (msgstore_path.empty() || !std::filesystem::exists(msgstore_path, ec)) return;

    sqlite3* conn = nullptr;
    if (sqlite3_open(msgstore_path.string().c_str(), &conn) != SQLITE_OK) {
        if (logger) logger->warn("Failed to open decrypted msgstore SQLite: " + msgstore_path.filename().string());
        if (conn) sqlite3_close(conn);
        return;
    }

    // 1. Load JID table + LID->JID map (jid_map) so @lid chats resolve to real phone/contact names
    std::map<std::int64_t, std::string> jid_map;
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, "SELECT _id, raw_string, user FROM jid;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            const auto id = sqlite3_column_int64(st, 0);
            const std::string raw = col_text(st, 1);
            const std::string usr = col_text(st, 2);
            jid_map[id] = !raw.empty() ? raw : usr;
        }
        sqlite3_finalize(st);
    }

    std::map<std::int64_t, std::int64_t> lid_to_jid_row;
    const auto jm_cols = get_table_columns(conn, "jid_map");
    if (jm_cols.contains("lid_row_id") && jm_cols.contains("jid_row_id")) {
        if (sqlite3_prepare_v2(conn, "SELECT lid_row_id, jid_row_id FROM jid_map;", -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                lid_to_jid_row[sqlite3_column_int64(st, 0)] = sqlite3_column_int64(st, 1);
            }
            sqlite3_finalize(st);
        }
    }

    auto resolve_jid_row = [&](std::int64_t jid_id) -> std::string {
        if (lid_to_jid_row.contains(jid_id)) {
            const auto mapped = lid_to_jid_row[jid_id];
            if (jid_map.contains(mapped) && !jid_map[mapped].empty()) return jid_map[mapped];
        }
        return jid_map.contains(jid_id) ? jid_map[jid_id] : std::string{};
    };

    // Build reverse JID->LID map for Contacts & LID Mapper seeding
    std::map<std::int64_t, std::string> jid_row_to_lid;
    for (const auto& [lid_row, jid_row] : lid_to_jid_row) {
        if (jid_map.contains(lid_row)) jid_row_to_lid[jid_row] = jid_map[lid_row];
    }

    // 2. Load chat table
    std::map<std::int64_t, std::pair<std::string, std::string>> chat_info;
    if (sqlite3_prepare_v2(conn, "SELECT _id, jid_row_id, subject FROM chat;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            const auto cid = sqlite3_column_int64(st, 0);
            const auto jid_id = sqlite3_column_int64(st, 1);
            const std::string subj = col_text(st, 2);
            const std::string raw_jid = resolve_jid_row(jid_id);
            const auto at = raw_jid.find('@');
            const std::string bare = (at != std::string::npos) ? raw_jid.substr(0, at) : (!raw_jid.empty() ? raw_jid : std::to_string(cid));
            std::string name = subj;
            if (name.empty()) name = lookup_contact_name(contacts_map, raw_jid, bare);
            if (name.empty()) name = bare;
            const std::string eff_jid = !raw_jid.empty() ? raw_jid : bare;
            chat_info[cid] = {eff_jid, name};
            // Seed 1:1 chats into discovered_contacts so Contacts & LID Mapper is always populated
            if (subj.empty() && eff_jid.find("@g.us") == std::string::npos &&
                eff_jid.find("status@broadcast") == std::string::npos && !bare.empty()) {
                std::string lid_str;
                if (jid_row_to_lid.contains(jid_id)) lid_str = jid_row_to_lid[jid_id];
                else if (lid_to_jid_row.contains(jid_id) && jid_map.contains(jid_id)) lid_str = jid_map[jid_id];
                const bool resolved = (name != bare);
                bundle.discovered_contacts.push_back({eff_jid, name, bare, lid_str, resolved ? "wa.db" : "msgstore", ""});
            }
        }
        sqlite3_finalize(st);
    }

    // 2b. Track newest message timestamp in this msgstore DB for orphaned-vs-pending separation
    const auto m_cols = get_table_columns(conn, "message");
    if (m_cols.contains("timestamp")) {
        if (sqlite3_prepare_v2(conn, "SELECT MAX(timestamp) FROM message;", -1, &st, nullptr) == SQLITE_OK) {
            if (sqlite3_step(st) == SQLITE_ROW) {
                std::int64_t mx = sqlite3_column_int64(st, 0);
                if (mx > 0 && mx < 100000000000LL) mx *= 1000LL;
                if (mx > bundle.max_msgstore_ts_ms) bundle.max_msgstore_ts_ms = mx;
            }
            sqlite3_finalize(st);
        }
    }

    // 3. Dynamically inspect message_media + message columns (handles ALL WhatsApp schema versions!)
    const auto mm_cols = get_table_columns(conn, "message_media");
    int extracted = 0;

    if (!mm_cols.empty() && !m_cols.empty() && mm_cols.contains("message_row_id")) {
        const std::string fp_expr = mm_cols.contains("file_path") ? "mm.file_path" : "''";
        const std::string fn_expr = mm_cols.contains("file_name") ? "mm.file_name"
                                  : (mm_cols.contains("media_name") ? "mm.media_name" : "''");
        const std::string mime_expr = mm_cols.contains("mime_type") ? "mm.mime_type" : "''";
        const std::string hash_expr = mm_cols.contains("file_hash") ? "mm.file_hash" : "''";
        const std::string dur_expr = mm_cols.contains("media_duration") ? "mm.media_duration" : "0";
        const std::string w_expr = mm_cols.contains("width") ? "mm.width" : "0";
        const std::string h_expr = mm_cols.contains("height") ? "mm.height" : "0";
        const std::string size_expr = mm_cols.contains("file_size") ? "mm.file_size" : "0";
        const std::string cap_expr = mm_cols.contains("media_caption") ? "mm.media_caption"
                                   : (m_cols.contains("text_data") ? "m.text_data" : "''");
        const std::string chat_expr = m_cols.contains("chat_row_id") ? "m.chat_row_id" : "0";
        const std::string from_expr = m_cols.contains("from_me") ? "m.from_me" : "0";
        const std::string ts_expr = m_cols.contains("timestamp") ? "m.timestamp" : "0";
        const std::string key_expr = m_cols.contains("key_id") ? "m.key_id" : "''";
        const std::string sender_expr = m_cols.contains("sender_jid_row_id") ? "m.sender_jid_row_id" : "0";

        const std::string sql =
            "SELECT " + fp_expr + ", " + fn_expr + ", " + mime_expr + ", " + hash_expr + ", " +
            dur_expr + ", " + w_expr + ", " + h_expr + ", " + cap_expr + ", " +
            chat_expr + ", " + from_expr + ", " + ts_expr + ", " + key_expr + ", " + sender_expr + ", " + size_expr + " "
            "FROM message_media mm JOIN message m ON mm.message_row_id = m._id "
            "WHERE (" + fp_expr + " IS NOT NULL AND " + fp_expr + " != '') "
            "   OR (" + fn_expr + " IS NOT NULL AND " + fn_expr + " != '') "
            "   OR (" + size_expr + " > 0);";

        if (sqlite3_prepare_v2(conn, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                std::string fp = col_text(st, 0);
                std::string fn_alt = col_text(st, 1);
                std::replace(fp.begin(), fp.end(), '\\', '/');
                const std::string fname = !fp.empty() ? std::filesystem::path(fp).filename().string() : fn_alt;
                const std::int64_t fsize = sqlite3_column_int64(st, 13);
                if (fname.empty() && fn_alt.empty() && fsize <= 0) continue;

                const auto chat_row = sqlite3_column_int64(st, 8);
                const auto [chat_id, chat_name] = chat_info.contains(chat_row)
                                                      ? chat_info[chat_row]
                                                      : std::make_pair(std::string{}, std::string{"_Pending_Next_Backup"});
                const auto sender_row = sqlite3_column_int64(st, 12);
                const std::int64_t ts_raw = sqlite3_column_int64(st, 10);
                auto [month, dt_str, ts_ms] = extract_month_and_datetime(fname.empty() ? fn_alt : fname, "", ts_raw);
                if (ts_ms > bundle.max_msgstore_ts_ms) bundle.max_msgstore_ts_ms = ts_ms;

                MediaIndexEntry e;
                e.chat_id = chat_id;
                e.chat_name = chat_name;
                e.timestamp_ms = ts_ms;
                e.date_time = dt_str;
                e.month = month;
                e.direction = (sqlite3_column_int(st, 9) == 1) ? "Sent" : "Received";
                e.sender_jid = resolve_jid_row(sender_row);
                e.mime_type = col_text(st, 2);
                e.caption = col_text(st, 7);
                e.media_hash = col_text(st, 3);
                e.message_id = col_text(st, 11);
                e.duration_sec = sqlite3_column_int64(st, 4);
                e.width = sqlite3_column_int64(st, 5);
                e.height = sqlite3_column_int64(st, 6);
                e.file_size = fsize;

                if (!fname.empty()) {
                    const std::string low = to_lower(fname);
                    bundle.by_name[low] = e;
                    const std::string stem = image_stem_key(low);
                    if (!stem.empty()) bundle.by_stem[stem] = e;
                }
                if (!fn_alt.empty() && to_lower(fn_alt) != to_lower(fname)) {
                    const std::string low_alt = to_lower(fn_alt);
                    bundle.by_name[low_alt] = e;
                    const std::string stem_alt = image_stem_key(low_alt);
                    if (!stem_alt.empty()) bundle.by_stem[stem_alt] = e;
                }
                if (fsize > 0 && !chat_name.empty() && chat_name != "_Pending_Next_Backup") {
                    bundle.by_size[fsize].push_back(e);
                }
                ++extracted;
            }
            sqlite3_finalize(st);
        } else if (logger) {
            logger->warn("SQL query failed on " + msgstore_path.filename().string() + ": " + sqlite3_errmsg(conn));
        }
    } else if (logger) {
        logger->warn("msgstore schema missing message_media/message tables: " + msgstore_path.filename().string());
    }

    sqlite3_close(conn);
    if (logger) {
        logger->debug("Extracted " + std::to_string(extracted) + " media metadata records from " + msgstore_path.filename().string());
    }
}

void merge_msgstore_media_index(
    const std::filesystem::path& msgstore_path,
    const std::map<std::string, std::string>& contacts_map,
    std::map<std::string, MediaIndexEntry>& idx,
    TraceLogger* logger) {
    MediaMatchBundle bundle;
    bundle.by_name = std::move(idx);
    merge_msgstore_media_index_bundle(msgstore_path, contacts_map, bundle, logger);
    idx = std::move(bundle.by_name);
}

IndexSummary index_google_drive_master(
    const nlohmann::json& cfg,
    TraceLogger* logger,
    std::function<void(int, int, const std::string&, double)> progress_cb,
    const std::atomic<bool>* stop_flag,
    const std::filesystem::path& base_dir) {
    const std::string src_id = parse_drive_folder_id(cfg.value("gdrive_source_folder_id", ""));
    if (src_id.empty()) {
        throw std::runtime_error("Please select your Google Drive FolderSync Master Folder in Settings.");
    }

    GDriveClient client = build_gdrive_client(cfg, base_dir);
    ProtectedDatabase db = get_protected_db(cfg, base_dir);
    const auto staging_dbs = get_staging_dir(cfg, base_dir) / "dbs";
    std::error_code ec;
    std::filesystem::create_directories(staging_dbs, ec);

    const auto t0 = std::chrono::steady_clock::now();
    if (logger) logger->info("Scanning Google Drive FolderSync Master Folder (100% read-only, local-only DB vault)...");
    const auto src_files = client.walk_folder_files(
        src_id,
        [logger](const std::string& folder_rel) {
            if (logger) logger->trace("Walking Drive folder: " + folder_rel);
        },
        stop_flag);
    if (stop_flag && stop_flag->load()) return {true, 0, 0, 0, 0, 0};
    if (logger) logger->info("Discovered " + std::to_string(src_files.size()) + " files in Master Folder.");

    // 1. Collect ALL persisted WhatsApp .crypt15 databases (oldest -> newest) for perpetual metadata accumulation.
    std::vector<DriveFileMeta> wa_dbs;
    std::vector<DriveFileMeta> msgstore_dbs;
    for (const auto& dbf : src_files) {
        const std::string nm = to_lower(dbf.name);
        if (!nm.ends_with(".crypt15")) continue;
        if (nm.find("increment") != std::string::npos) {
            if (logger) logger->debug("Skipping WhatsApp incremental delta file (not a standalone SQLite DB): " + dbf.name);
            continue;
        }
        if (nm.starts_with("wa") && nm.find(".db.crypt15") != std::string::npos) {
            wa_dbs.push_back(dbf);
        } else if (nm.starts_with("msgstore") && nm.find(".db.crypt15") != std::string::npos) {
            msgstore_dbs.push_back(dbf);
        }
    }
    auto oldest_first = [](const DriveFileMeta& a, const DriveFileMeta& b) {
        if (a.modified_time != b.modified_time) return a.modified_time < b.modified_time;
        return a.name < b.name;
    };
    std::sort(wa_dbs.begin(), wa_dbs.end(), oldest_first);
    std::sort(msgstore_dbs.begin(), msgstore_dbs.end(), oldest_first);

    if (logger) {
        logger->debug("Found " + std::to_string(wa_dbs.size()) + " wa*.db.crypt15 and " +
                      std::to_string(msgstore_dbs.size()) + " msgstore*.db.crypt15 files on Drive.");
    }

    std::map<std::string, std::string> known_remote_md5s;
    for (const auto& [rid, md5] : db.query_pulled_remote_md5s()) known_remote_md5s[rid] = md5;

    const std::string key_hex = cfg.value("crypt15_key_hex", "");
    int dbs_processed = 0;

    auto ensure_decrypted_db = [&](const DriveFileMeta& dbf) -> std::filesystem::path {
        const std::string safe_id = dbf.id.substr(0, std::min<size_t>(12, dbf.id.size()));
        const auto enc_local = staging_dbs / (safe_id + "_" + sanitize_folder_name(dbf.name));
        const auto dec_local = staging_dbs / (safe_id + "_" + sanitize_folder_name(dbf.name) + ".sqlite");
        const bool already_cached = known_remote_md5s.contains(dbf.id) &&
                                    !dbf.md5_checksum.empty() &&
                                    known_remote_md5s[dbf.id] == dbf.md5_checksum &&
                                    std::filesystem::exists(dec_local, ec) &&
                                    std::filesystem::file_size(dec_local, ec) > 0;
        if (already_cached) {
            if (logger) logger->trace("Using cached decrypted DB: " + dbf.name);
            return dec_local;
        }

        if (logger) logger->info("Downloading WhatsApp DB for local decryption: " + dbf.name);
        client.download_file(dbf.id, enc_local);
        if (decrypt_crypt15_file(enc_local, dec_local, key_hex, logger)) {
            db.upsert_pulled_remote({dbf.id, dbf.rel_path, dbf.md5_checksum, dbf.size_bytes, dbf.modified_time, ""});
            ++dbs_processed;
            if (logger) logger->success("Decrypted " + dbf.name + " via native C++23 OpenSSL 3.");
            std::filesystem::remove(enc_local, ec);
            return dec_local;
        }
        std::filesystem::remove(enc_local, ec);
        return {};
    };

    // 2. Perpetual contact & LID resolution across all persisted wa*.db.crypt15 files
    std::map<std::string, std::string> contacts_map;
    if (cfg.value("sync_databases", true) && cfg.value("sync_wa_db", true)) {
        for (const auto& dbf : wa_dbs) {
            if (stop_flag && stop_flag->load()) break;
            const auto dec = ensure_decrypted_db(dbf);
            if (!dec.empty()) merge_wa_contacts_into(dec, contacts_map, logger);
        }
    }
    if (cfg.contains("contacts_map") && cfg["contacts_map"].is_object()) {
        for (const auto& [k, v] : cfg["contacts_map"].items()) {
            if (v.is_string() && !v.get<std::string>().empty()) insert_contact_keys(contacts_map, k, v.get<std::string>(), true);
        }
    }
    {
        std::vector<ContactLidRow> wa_contact_batch;
        wa_contact_batch.reserve(contacts_map.size());
        for (const auto& [jid, name] : contacts_map) {
            if (jid.starts_with("tail10:")) continue;
            const auto at = jid.find('@');
            wa_contact_batch.push_back({jid, name, at != std::string::npos ? jid.substr(0, at) : jid, "", "wa.db", ""});
        }
        db.upsert_contacts_lid_batch(wa_contact_batch);
    }

    // 3. Perpetual media metadata accumulation across ALL persisted msgstore*.db.crypt15 files (oldest -> newest)
    MediaMatchBundle media_bundle;
    if (cfg.value("sync_databases", true)) {
        for (const auto& dbf : msgstore_dbs) {
            if (stop_flag && stop_flag->load()) break;
            const auto dec = ensure_decrypted_db(dbf);
            if (!dec.empty()) merge_msgstore_media_index_bundle(dec, contacts_map, media_bundle, logger);
        }
        // Seed 1:1 chats from msgstore into contacts_lid in a single deduplicated batch (fixes 10m41s freeze)
        std::map<std::string, ContactLidRow> existing_contacts;
        for (const auto& ec_row : db.query_contacts_lid()) existing_contacts[ec_row.jid] = ec_row;
        std::map<std::string, ContactLidRow> dedup_contacts;
        for (const auto& dc : media_bundle.discovered_contacts) {
            auto& slot = dedup_contacts[dc.jid];
            if (slot.jid.empty() || (!dc.lid.empty() && slot.lid.empty()) ||
                (dc.source == "wa.db" && slot.source != "wa.db")) {
                slot = dc;
            }
        }
        std::vector<ContactLidRow> msgstore_contact_batch;
        msgstore_contact_batch.reserve(dedup_contacts.size());
        for (const auto& [jid, dc] : dedup_contacts) {
            if (const auto it = existing_contacts.find(jid); it != existing_contacts.end()) {
                if (it->second.source == "override" || it->second.source == "imported") {
                    if (!dc.lid.empty() && it->second.lid.empty()) {
                        auto upd = it->second;
                        upd.lid = dc.lid;
                        msgstore_contact_batch.push_back(std::move(upd));
                    }
                    continue;
                }
            }
            msgstore_contact_batch.push_back(dc);
        }
        db.upsert_contacts_lid_batch(msgstore_contact_batch);
        if (logger) {
            logger->info("Perpetual metadata index loaded " + std::to_string(media_bundle.by_name.size()) +
                         " named + " + std::to_string(media_bundle.by_size.size()) +
                         " size-indexed media keys across " + std::to_string(msgstore_dbs.size()) + " msgstore database(s).");
        }
    }

    // 3b. Optional real-time Android Notification Event Log ingestion (wvs_notif_events.jsonl / .csv)
    std::vector<NotifMediaEvent> notif_events;
    for (const auto& f : src_files) {
        const std::string nm = to_lower(f.name);
        if (nm == "wvs_notif_events.jsonl" || nm == "wvs_notif_events.csv") {
            try {
                const auto local_nf = staging_dbs / ("notif_" + sanitize_folder_name(f.name));
                const bool nf_cached = known_remote_md5s.contains(f.id) &&
                                       !f.md5_checksum.empty() &&
                                       known_remote_md5s[f.id] == f.md5_checksum &&
                                       std::filesystem::exists(local_nf, ec);
                if (!nf_cached) {
                    client.download_file(f.id, local_nf);
                    db.upsert_pulled_remote({f.id, f.rel_path, f.md5_checksum, f.size_bytes, f.modified_time, ""});
                }
                auto loaded_ev = load_notif_events_file(local_nf);
                notif_events.insert(notif_events.end(), loaded_ev.begin(), loaded_ev.end());
            } catch (const std::exception& exc) {
                if (logger) logger->warn("Could not read notification event log " + f.name + ": " + exc.what());
            }
        }
    }
    if (!notif_events.empty() && logger) {
        logger->info("Loaded " + std::to_string(notif_events.size()) + " real-time Android notification events for instant pending attribution.");
    }

    // 4. Filter media files from Master Folder & index directly into Local Anti-Corruption SQLite DB
    const bool include_sent = cfg.value("include_sent_folder", true);
    const bool skip_stickers = cfg.value("skip_stickers", false);
    std::vector<DriveFileMeta> candidates;
    int skipped_internal = 0;
    if (cfg.value("sync_media", true)) {
        for (const auto& f : src_files) {
            if (is_whatsapp_internal_junk(f)) {
                ++skipped_internal;
                continue;
            }
            const std::string low = to_lower(f.rel_path);
            const std::string nm_low = to_lower(f.name);
            if (!include_sent && low.find("/sent/") != std::string::npos) continue;
            if (skip_stickers && (low.find("stickers") != std::string::npos || nm_low.ends_with(".was") || nm_low.starts_with("stk-"))) continue;
            candidates.push_back(f);
        }
    }
    if (logger && skipped_internal > 0) {
        logger->debug("Filtered out " + std::to_string(skipped_internal) +
                      " WhatsApp internal/cache/0-byte/DB files before indexing.");
    }

    const int total = static_cast<int>(candidates.size());
    int indexed = 0;
    int unchanged = 0;
    int errors = 0;
    int matched_count = 0;
    int matched_exact = 0;
    int matched_stem = 0;
    int matched_size = 0;
    int pending_count = 0;
    int orphaned_count = 0;
    const auto existing_states = db.query_existing_chat_states();
    std::vector<SyncedFileRow> batch;
    batch.reserve(256);
    std::vector<PulledRemoteRow> pulled_batch;
    pulled_batch.reserve(256);

    auto flush_batch = [&]() {
        if (!batch.empty()) {
            db.upsert_synced_files_batch(batch);
            batch.clear();
        }
        if (!pulled_batch.empty()) {
            db.upsert_pulled_remotes_batch(pulled_batch);
            pulled_batch.clear();
        }
    };

    for (int i = 0; i < total; ++i) {
        if (stop_flag && stop_flag->load()) break;
        const auto& f = candidates[static_cast<size_t>(i)];
        try {
            auto [fallback_month, fallback_dt, fallback_ts] = extract_month_and_datetime(f.name, f.modified_time, 0);
            std::string match_mode;
            const MediaIndexEntry* hit = lookup_media_entry(media_bundle, f.name, f.size_bytes, fallback_ts, &match_mode);
            const bool has_m = (hit != nullptr);

            const bool already_indexed = known_remote_md5s.contains(f.id) &&
                                         (f.md5_checksum.empty() || known_remote_md5s[f.id] == f.md5_checksum);

            const std::string cat = detect_category(f.rel_path, f.name);
            std::string chat_name;
            const NotifMediaEvent* notif_hit = nullptr;
            if (has_m) {
                ++matched_count;
                if (match_mode == "exact") ++matched_exact;
                else if (match_mode == "stem_ext") ++matched_stem;
                else ++matched_size;
                chat_name = sanitize_folder_name(hit->chat_name);
            } else {
                chat_name = classify_unmatched_bucket(fallback_ts, media_bundle.max_msgstore_ts_ms);
                if (chat_name == "_Pending_Next_Backup" && !notif_events.empty()) {
                    notif_hit = match_notif_event(notif_events, cat, fallback_ts, f.name);
                    if (notif_hit) {
                        chat_name = sanitize_folder_name(notif_hit->chat_name) + " [Live-Notif]";
                        ++matched_count;
                    } else {
                        ++pending_count;
                    }
                } else if (chat_name == "_Orphaned_Deleted_Message") {
                    ++orphaned_count;
                } else {
                    ++pending_count;
                }
            }

            std::string month = has_m ? hit->month : fallback_month;
            std::string dt_str = has_m ? hit->date_time : fallback_dt;
            std::int64_t ts_ms = has_m ? hit->timestamp_ms : fallback_ts;
            if (month.empty() || dt_str.empty() || ts_ms <= 0) {
                month = fallback_month;
                dt_str = fallback_dt;
                ts_ms = fallback_ts;
            }

            if (logger) {
                const std::string mlabel = has_m ? ("yes(" + match_mode + ")")
                                                 : (notif_hit ? "yes(live_notif)"
                                                              : (chat_name == "_Orphaned_Deleted_Message" ? "no(orphaned)" : "no(pending)"));
                logger->trace("Index file=" + f.name + " chat=" + chat_name + " dt=" + dt_str +
                              " matched=" + mlabel);
            }

            SyncedFileRow row;
            row.file_key = "drive:" + f.id;
            row.rel_path = f.rel_path;
            row.file_name = f.name;
            row.chat_id = has_m ? hit->chat_id : "";
            row.chat_name = chat_name;
            row.category = cat;
            row.month = month;
            row.timestamp_ms = ts_ms;
            row.date_time = dt_str;
            row.size_bytes = f.size_bytes;
            row.direction = has_m ? hit->direction : (to_lower(f.rel_path).find("/sent/") != std::string::npos ? "Sent" : "Received");
            row.sender_jid = has_m ? hit->sender_jid : "";
            row.mime_type = (has_m && !hit->mime_type.empty()) ? hit->mime_type : f.mime_type;
            row.caption = has_m ? hit->caption : (notif_hit ? notif_hit->text : "");
            row.media_hash = has_m ? hit->media_hash : "";
            row.message_id = has_m ? hit->message_id : "";
            row.duration_sec = has_m ? hit->duration_sec : 0;
            row.width = has_m ? hit->width : 0;
            row.height = has_m ? hit->height : 0;
            row.drive_file_id = f.id;
            row.drive_md5 = f.md5_checksum;
            row.drive_web_link = !f.web_view_link.empty() ? f.web_view_link : drive_file_web_url(f.id);
            row.drive_parent_id = f.parents.empty() ? "" : f.parents.front();
            if (const auto sit = existing_states.find(row.file_key); sit != existing_states.end()) {
                const std::string& prev_chat = sit->second.first;
                const std::string& prev_synced_at = sit->second.second;
                if (is_pending_chat_name(prev_chat) && has_m && !is_pending_chat_name(row.chat_name)) {
                    row.synced_from_pending_at = local_now_str();
                } else if (!prev_synced_at.empty()) {
                    row.synced_from_pending_at = prev_synced_at;
                }
                // Preserve manual chat assignment if file is still unmatched in msgstore
                if (!has_m && !notif_hit && !prev_chat.empty() && !is_pending_chat_name(prev_chat)) {
                    row.chat_name = prev_chat;
                }
            }
            batch.push_back(std::move(row));
            if (!already_indexed) {
                pulled_batch.push_back({f.id, f.rel_path, f.md5_checksum, f.size_bytes, f.modified_time, ""});
                ++indexed;
            } else {
                ++unchanged;
            }
            if (batch.size() >= 250) flush_batch();
        } catch (const std::exception& exc) {
            ++errors;
            if (logger) logger->error(std::string("Index error for ") + f.name + ": " + exc.what());
        }

        const int d = i + 1;
        if (progress_cb && (d % 25 == 0 || d == total)) {
            const double elapsed = std::max(0.01, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
            const double rate = static_cast<double>(d) / elapsed;
            const double eta = rate > 0.0 ? static_cast<double>(total - d) / rate : 0.0;
            progress_cb(d, total,
                        "Indexed " + std::to_string(d) + "/" + std::to_string(total) +
                        " (" + std::to_string(indexed) + " new, " + std::to_string(unchanged) + " updated)",
                        eta);
        }
    }
    flush_batch();

    if (!(stop_flag && stop_flag->load()) && !candidates.empty()) {
        std::set<std::string> valid_keys;
        for (const auto& f : candidates) valid_keys.insert("drive:" + f.id);
        const int pruned = db.prune_stale_rows(valid_keys);
        if (pruned > 0 && logger) {
            logger->info("Pruned " + std::to_string(pruned) + " stale duplicate / internal-cache rows from local DB.");
        }
    }

    if (cfg.value("auto_refile_pending", true) && !(stop_flag && stop_flag->load())) {
        reresolve_db_rows_locally(db, media_bundle, logger, stop_flag);
    }

    if (logger) {
        logger->debug("Match summary: matched_in_msgstore=" + std::to_string(matched_count) +
                      " (exact=" + std::to_string(matched_exact) +
                      ", stem_ext=" + std::to_string(matched_stem) +
                      ", size_ts=" + std::to_string(matched_size) + ")" +
                      ", pending_next_backup=" + std::to_string(pending_count) +
                      ", orphaned_deleted_msg=" + std::to_string(orphaned_count));
    }

    db.set_meta("last_master_index", utc_now_str());
    db.create_verified_snapshot();
    if (logger) logger->success("Local anti-corruption database vault verified & snapshotted (zero Drive uploads).");
    return {stop_flag && stop_flag->load(), total, indexed, unchanged, errors, dbs_processed};
}

int reresolve_pending_metadata(const nlohmann::json& cfg,
                               TraceLogger* logger,
                               const std::atomic<bool>* stop_flag,
                               const std::filesystem::path& base_dir) {
    ProtectedDatabase db = get_protected_db(cfg, base_dir);
    const auto staging_dbs = get_staging_dir(cfg, base_dir) / "dbs";
    std::error_code ec;
    std::vector<std::filesystem::path> wa_files, msg_files;
    if (std::filesystem::exists(staging_dbs, ec)) {
        for (const auto& entry : std::filesystem::directory_iterator(staging_dbs, ec)) {
            if (!entry.is_regular_file()) continue;
            const std::string nm = to_lower(entry.path().filename().string());
            if (!nm.ends_with(".sqlite")) continue;
            if (nm.find("increment") != std::string::npos) {
                if (logger) logger->debug("Skipping & removing incremental delta SQLite: " + entry.path().filename().string());
                std::filesystem::remove(entry.path(), ec);
                continue;
            }
            if (nm.find("wa") != std::string::npos) wa_files.push_back(entry.path());
            else if (nm.find("msgstore") != std::string::npos) msg_files.push_back(entry.path());
        }
    }
    std::sort(wa_files.begin(), wa_files.end());
    std::sort(msg_files.begin(), msg_files.end());

    std::map<std::string, std::string> contacts;
    for (const auto& wf : wa_files) merge_wa_contacts_into(wf, contacts, logger);
    if (cfg.contains("contacts_map") && cfg["contacts_map"].is_object()) {
        for (const auto& [k, v] : cfg["contacts_map"].items()) {
            if (v.is_string() && !v.get<std::string>().empty()) insert_contact_keys(contacts, k, v.get<std::string>(), true);
        }
    }
    MediaMatchBundle media_bundle;
    for (const auto& mf : msg_files) merge_msgstore_media_index_bundle(mf, contacts, media_bundle, logger);
    return reresolve_db_rows_locally(db, media_bundle, logger, stop_flag);
}

std::filesystem::path download_drive_file_for_preview(const nlohmann::json& cfg,
                                                      const std::string& drive_file_id,
                                                      const std::string& file_name,
                                                      const std::filesystem::path& base_dir) {
    GDriveClient client = build_gdrive_client(cfg, base_dir);
    const std::string safe_name = sanitize_folder_name(file_name.empty() ? (drive_file_id + ".bin") : file_name);
    auto dest = get_preview_cache_dir(cfg, base_dir) / (drive_file_id.substr(0, std::min<size_t>(10, drive_file_id.size())) + "_" + safe_name);
    dest.make_preferred();
    std::error_code ec;
    if (std::filesystem::exists(dest, ec) && std::filesystem::file_size(dest, ec) > 0) return dest;
    auto downloaded = client.download_file(drive_file_id, dest);
    downloaded.make_preferred();
    return downloaded;
}

std::filesystem::path get_default_download_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    const std::filesystem::path anchor = base_dir.empty() ? get_app_base_dir() : base_dir;
    std::string raw = cfg.value("default_download_dir", "");
    while (!raw.empty() && std::isspace(static_cast<unsigned char>(raw.front()))) raw.erase(raw.begin());
    while (!raw.empty() && std::isspace(static_cast<unsigned char>(raw.back()))) raw.pop_back();
    std::filesystem::path root = raw.empty() ? (anchor / "saved_files") : std::filesystem::path(raw);
    if (root.is_relative()) {
        root = (anchor / root).lexically_normal();
    }
    root.make_preferred();
    std::error_code ec;
    std::filesystem::create_directories(root, ec);
    return root;
}

std::string resolve_download_subfolder(const SyncedFileRow& row, bool create_subfolders) {
    if (!create_subfolders) return {};
    if (is_pending_chat_name(row.chat_name)) return "Awaiting Backup";
    if (!row.chat_name.empty()) {
        return sanitize_folder_name(row.chat_name);
    }
    if (!row.chat_id.empty()) {
        const auto at = row.chat_id.find('@');
        const std::string bare = (at != std::string::npos) ? row.chat_id.substr(0, at) : row.chat_id;
        if (!bare.empty()) return sanitize_folder_name(bare);
    }
    return "Awaiting Backup";
}

std::filesystem::path find_existing_local_or_cached_file(const nlohmann::json& cfg,
                                                         const SyncedFileRow& row,
                                                         const std::filesystem::path& base_dir) {
    std::error_code ec;
    if (!row.local_path.empty()) {
        std::filesystem::path lp(row.local_path);
        if (std::filesystem::exists(lp, ec) && std::filesystem::file_size(lp, ec) > 0) {
            lp.make_preferred();
            return lp;
        }
    }
    if (!row.drive_file_id.empty()) {
        const std::string safe_name = sanitize_folder_name(row.file_name.empty() ? (row.drive_file_id + ".bin") : row.file_name);
        auto cached = get_preview_cache_dir(cfg, base_dir) /
                      (row.drive_file_id.substr(0, std::min<size_t>(10, row.drive_file_id.size())) + "_" + safe_name);
        if (std::filesystem::exists(cached, ec) && std::filesystem::file_size(cached, ec) > 0) {
            cached.make_preferred();
            return cached;
        }
    }
    return {};
}

std::filesystem::path save_vault_file_to_downloads(const nlohmann::json& cfg,
                                                   const SyncedFileRow& row,
                                                   const std::filesystem::path& base_dir) {
    std::filesystem::path target_dir = get_default_download_dir(cfg, base_dir);
    const std::string sub = resolve_download_subfolder(row, cfg.value("download_create_subfolders", true));
    if (!sub.empty()) {
        target_dir /= sub;
    }
    std::error_code ec;
    std::filesystem::create_directories(target_dir, ec);

    const std::string fallback_name = row.drive_file_id.empty() ? "vault_file.bin" : (row.drive_file_id + ".bin");
    const std::string safe_name = sanitize_folder_name(row.file_name.empty() ? fallback_name : row.file_name);
    std::filesystem::path dest = target_dir / safe_name;
    if (std::filesystem::exists(dest, ec)) {
        const std::string stem = dest.stem().string();
        const std::string ext = dest.extension().string();
        for (int n = 1; n < 10000; ++n) {
            auto candidate = target_dir / (stem + " (" + std::to_string(n) + ")" + ext);
            if (!std::filesystem::exists(candidate, ec)) {
                dest = std::move(candidate);
                break;
            }
        }
    }
    dest.make_preferred();

    const auto existing = find_existing_local_or_cached_file(cfg, row, base_dir);
    if (!existing.empty()) {
        std::filesystem::copy_file(existing, dest, std::filesystem::copy_options::overwrite_existing);
        return dest;
    }
    if (!row.drive_file_id.empty()) {
        GDriveClient client = build_gdrive_client(cfg, base_dir);
        auto downloaded = client.download_file(row.drive_file_id, dest);
        downloaded.make_preferred();
        return downloaded;
    }
    throw std::runtime_error("No local file or Google Drive File ID available for: " + safe_name);
}

} // namespace wvs
