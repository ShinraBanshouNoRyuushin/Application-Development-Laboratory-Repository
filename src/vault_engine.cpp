#include "vault_engine.hpp"

#include <algorithm>
#include <chrono>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <mutex>
#include <regex>
#include <sstream>
#include <thread>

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

std::string utc_file_stamp() {
    const auto now = std::chrono::system_clock::now();
    const std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
#ifdef _WIN32
    gmtime_s(&tm_buf, &tt);
#else
    gmtime_r(&tt, &tm_buf);
#endif
    std::ostringstream oss;
    oss << std::put_time(&tm_buf, "%Y%m%d_%H%M%S");
    return oss.str();
}

std::tuple<std::string, std::string, std::int64_t> extract_month_and_datetime(
    const std::string& file_name,
    const std::string& modified_time,
    std::int64_t timestamp_ms = 0) {
    if (timestamp_ms > 100000000000LL) {
        const std::time_t tt = static_cast<std::time_t>(timestamp_ms / 1000LL);
        std::tm tm_buf{};
#ifdef _WIN32
        localtime_s(&tm_buf, &tt);
#else
        localtime_r(&tt, &tm_buf);
#endif
        std::ostringstream m_oss, d_oss;
        m_oss << std::put_time(&tm_buf, "%Y-%m");
        d_oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S");
        return {m_oss.str(), d_oss.str(), timestamp_ms};
    }
    static const std::regex kDateRe(R"((20\d{2})(\d{2})(\d{2}))");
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
            const std::time_t tt = std::mktime(&tm_buf);
            std::ostringstream m_oss, d_oss;
            m_oss << std::setw(4) << std::setfill('0') << y << '-' << std::setw(2) << mo;
            d_oss << std::setw(4) << std::setfill('0') << y << '-' << std::setw(2) << mo << '-' << std::setw(2) << d << " 00:00:00";
            return {m_oss.str(), d_oss.str(), static_cast<std::int64_t>(tt) * 1000LL};
        }
    }
    if (modified_time.size() >= 19) {
        std::string dt = modified_time.substr(0, 19);
        std::replace(dt.begin(), dt.end(), 'T', ' ');
        return {dt.substr(0, 7), dt, 0};
    }
    const auto now = std::chrono::system_clock::now();
    const std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
#ifdef _WIN32
    localtime_s(&tm_buf, &tt);
#else
    localtime_r(&tt, &tm_buf);
#endif
    std::ostringstream m_oss, d_oss;
    m_oss << std::put_time(&tm_buf, "%Y-%m");
    d_oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S");
    return {m_oss.str(), d_oss.str(), static_cast<std::int64_t>(tt) * 1000LL};
}

std::string col_text(sqlite3_stmt* st, int idx) {
    const unsigned char* p = sqlite3_column_text(st, idx);
    return p ? std::string(reinterpret_cast<const char*>(p)) : std::string{};
}

void archive_db_on_drive(GDriveClient& client,
                         const std::string& vault_folder_id,
                         const DriveFileMeta& db_meta,
                         TraceLogger* logger) {
    const std::string archive_id = client.ensure_folder_path(vault_folder_id, {"_Database_Archive"});
    const auto existing = client.list_children(archive_id, false);
    if (!db_meta.md5_checksum.empty()) {
        for (const auto& e : existing) {
            if (e.md5_checksum == db_meta.md5_checksum) return;
        }
    }
    const std::string archived_name = utc_file_stamp() + "_" + db_meta.name;
    client.copy_file_server_side(db_meta.id, archive_id, archived_name);
    if (logger) logger->info("Archived database version on Drive: _Database_Archive/" + archived_name);
}

void upload_state_backup_to_drive(GDriveClient& client,
                                  const std::string& vault_folder_id,
                                  ProtectedDatabase& db,
                                  TraceLogger* logger) {
    const auto snap = db.create_verified_snapshot();
    if (snap.empty()) return;
    try {
        const std::string backup_folder = client.ensure_folder_path(vault_folder_id, {"_Vault_State_Backup"});
        const auto existing = client.list_children(backup_folder, false);
        std::string existing_snap_id, existing_tx_id;
        for (const auto& e : existing) {
            if (e.name == "vault_index_latest.sqlite") existing_snap_id = e.id;
            if (e.name == "vault_index.txlog.jsonl") existing_tx_id = e.id;
        }
        client.upload_small_file(snap, backup_folder, "vault_index_latest.sqlite", existing_snap_id);
        std::error_code ec;
        if (std::filesystem::exists(db.txlog_path(), ec)) {
            client.upload_small_file(db.txlog_path(), backup_folder, "vault_index.txlog.jsonl", existing_tx_id);
        }
        if (logger) logger->success("Uploaded verified offsite SQLite + txlog backup to Google Drive (_Vault_State_Backup).");
    } catch (const std::exception& exc) {
        if (logger) logger->warn(std::string("Offsite state backup skipped: ") + exc.what());
    }
}

std::map<std::string, DriveFileMeta> adopt_existing_drive_vault(
    GDriveClient& client,
    const std::string& vault_folder_id,
    ProtectedDatabase& db,
    TraceLogger* logger,
    const std::atomic<bool>* stop_flag) {
    if (logger) logger->info("Scanning existing Google Drive Vault Root for zero-duplicate adoption...");
    const auto files = client.walk_folder_files(vault_folder_id, nullptr, stop_flag);
    std::map<std::string, DriveFileMeta> by_md5;
    std::vector<SyncedFileRow> batch;
    for (const auto& f : files) {
        if (f.rel_path.starts_with("_Database_Archive/") || f.rel_path.starts_with("_Vault_State_Backup/")) continue;
        if (!f.md5_checksum.empty()) by_md5[f.md5_checksum] = f;
        std::vector<std::string> parts;
        std::istringstream iss(f.rel_path);
        std::string tok;
        while (std::getline(iss, tok, '/')) parts.push_back(tok);
        const std::string chat_name = parts.size() >= 2 ? parts[0] : "_Pending_Next_Backup";
        const std::string cat = parts.size() >= 3 ? parts[1] : detect_category(f.rel_path, f.name);
        auto [month, dt_str, ts_ms] = extract_month_and_datetime(f.name, f.modified_time);
        SyncedFileRow row;
        row.file_key = "drive:" + f.id;
        row.rel_path = f.rel_path;
        row.file_name = f.name;
        row.chat_name = chat_name;
        row.category = cat;
        row.month = month;
        row.timestamp_ms = ts_ms;
        row.date_time = dt_str;
        row.size_bytes = f.size_bytes;
        row.drive_file_id = f.id;
        row.drive_md5 = f.md5_checksum;
        row.drive_web_link = f.web_view_link.empty() ? drive_file_web_url(f.id) : f.web_view_link;
        row.drive_parent_id = f.parents.empty() ? "" : f.parents.front();
        batch.push_back(std::move(row));
    }
    if (!batch.empty()) {
        db.upsert_synced_files_batch(batch);
        if (logger) logger->info("Adopted " + std::to_string(batch.size()) + " existing Drive vault files (zero duplicates).");
    }
    return by_md5;
}

int refile_drive_vault_entries(GDriveClient& client,
                               const std::string& vault_folder_id,
                               ProtectedDatabase& db,
                               const std::map<std::string, MediaIndexEntry>& media_index,
                               TraceLogger* logger,
                               const std::atomic<bool>* stop_flag) {
    const auto rows = db.query_pending_drive_files();
    int moved = 0;
    for (auto r : rows) {
        if (stop_flag && stop_flag->load()) break;
        if (r.drive_file_id.empty()) continue;
        const auto it = media_index.find(to_lower(r.file_name));
        if (it == media_index.end() || it->second.chat_name.empty()) continue;
        const std::string new_chat = sanitize_folder_name(it->second.chat_name);
        if (new_chat == "_Pending_Next_Backup") continue;
        const std::string cat = r.category.empty() ? "Other" : r.category;
        const std::string month = !it->second.month.empty() ? it->second.month : (r.month.empty() ? "Unknown" : r.month);
        try {
            const std::string new_parent = client.ensure_folder_path(vault_folder_id, {new_chat, cat, month});
            client.move_file_server_side(r.drive_file_id, new_parent, r.drive_parent_id);
            r.chat_id = it->second.chat_id;
            r.chat_name = new_chat;
            r.month = month;
            if (!it->second.date_time.empty()) r.date_time = it->second.date_time;
            if (it->second.timestamp_ms) r.timestamp_ms = it->second.timestamp_ms;
            if (!it->second.direction.empty()) r.direction = it->second.direction;
            r.sender_jid = it->second.sender_jid;
            r.caption = it->second.caption;
            r.drive_parent_id = new_parent;
            r.rel_path = new_chat + "/" + cat + "/" + month + "/" + r.file_name;
            db.upsert_synced_file(r);
            ++moved;
        } catch (const std::exception& exc) {
            if (logger) logger->warn("Refile skipped for " + r.file_name + ": " + exc.what());
        }
    }
    if (moved > 0 && logger) {
        logger->success("Server-side refiled " + std::to_string(moved) + " previously pending files into resolved chats.");
    }
    return moved;
}

} // namespace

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
        {"keep_db_archive", true},
        {"always_admin", false},
        {"gdrive_client_id", ""},
        {"gdrive_client_secret", ""},
        {"gdrive_source_folder_id", ""},
        {"gdrive_source_folder_name", ""},
        {"gdrive_vault_folder_id", ""},
        {"gdrive_vault_folder_name", ""},
        {"cloud_auto_sync", false},
        {"cloud_sync_interval_minutes", 15},
        {"cloud_workers", 6},
        {"visible_columns", nlohmann::json::array({"file_name", "chat_name", "category", "date_time", "size_bytes", "direction"})},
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
    std::filesystem::rename(tmp, p, ec);
    return p;
}

std::filesystem::path get_local_cache_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir) {
    const std::string custom = cfg.value("local_cache_dir", "");
    const auto root = !custom.empty() ? std::filesystem::path(custom)
                                      : ((base_dir.empty() ? get_app_base_dir() : base_dir) / "_local_cache");
    std::error_code ec;
    std::filesystem::create_directories(root, ec);
    return root;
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
    std::error_code ec;
    if (!wa_db_path.empty() && std::filesystem::exists(wa_db_path, ec)) {
        sqlite3* conn = nullptr;
        if (sqlite3_open(wa_db_path.string().c_str(), &conn) == SQLITE_OK) {
            sqlite3_stmt* st = nullptr;
            if (sqlite3_prepare_v2(conn, "SELECT jid, display_name, wa_name FROM wa_contacts WHERE jid IS NOT NULL;", -1, &st, nullptr) == SQLITE_OK) {
                while (sqlite3_step(st) == SQLITE_ROW) {
                    const std::string jid = col_text(st, 0);
                    const std::string dname = col_text(st, 1);
                    const std::string wname = col_text(st, 2);
                    const std::string best = !dname.empty() ? dname : wname;
                    if (!jid.empty() && !best.empty()) {
                        contacts[jid] = best;
                        const auto at = jid.find('@');
                        if (at != std::string::npos) {
                            const std::string bare = jid.substr(0, at);
                            if (!contacts.contains(bare)) contacts[bare] = best;
                        }
                    }
                }
                sqlite3_finalize(st);
            }
            sqlite3_close(conn);
        }
    }
    if (custom_map.is_object()) {
        for (const auto& [k, v] : custom_map.items()) {
            if (v.is_string() && !v.get<std::string>().empty()) contacts[k] = v.get<std::string>();
        }
    }
    return contacts;
}

std::map<std::string, MediaIndexEntry> build_msgstore_media_index(
    const std::filesystem::path& msgstore_path,
    const std::map<std::string, std::string>& contacts_map,
    TraceLogger* logger) {
    std::map<std::string, MediaIndexEntry> idx;
    std::error_code ec;
    if (msgstore_path.empty() || !std::filesystem::exists(msgstore_path, ec)) return idx;

    sqlite3* conn = nullptr;
    if (sqlite3_open(msgstore_path.string().c_str(), &conn) != SQLITE_OK) {
        if (conn) sqlite3_close(conn);
        return idx;
    }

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

    std::map<std::int64_t, std::pair<std::string, std::string>> chat_info;
    if (sqlite3_prepare_v2(conn, "SELECT _id, jid_row_id, subject FROM chat;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            const auto cid = sqlite3_column_int64(st, 0);
            const auto jid_id = sqlite3_column_int64(st, 1);
            const std::string subj = col_text(st, 2);
            const std::string raw_jid = jid_map.contains(jid_id) ? jid_map[jid_id] : "";
            const auto at = raw_jid.find('@');
            const std::string bare = (at != std::string::npos) ? raw_jid.substr(0, at) : (!raw_jid.empty() ? raw_jid : std::to_string(cid));
            std::string name = subj;
            if (name.empty() && contacts_map.contains(raw_jid)) name = contacts_map.at(raw_jid);
            if (name.empty() && contacts_map.contains(bare)) name = contacts_map.at(bare);
            if (name.empty()) name = bare;
            chat_info[cid] = {!raw_jid.empty() ? raw_jid : bare, name};
        }
        sqlite3_finalize(st);
    }

    const char* sql =
        "SELECT mm.file_path, mm.mime_type, mm.file_hash, mm.media_duration, mm.width, mm.height, "
        "mm.media_caption, m.chat_row_id, m.from_me, m.timestamp, m.key_id, m.sender_jid_row_id "
        "FROM message_media mm JOIN message m ON mm.message_row_id = m._id "
        "WHERE mm.file_path IS NOT NULL AND mm.file_path != '';";
    if (sqlite3_prepare_v2(conn, sql, -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            std::string fp = col_text(st, 0);
            std::replace(fp.begin(), fp.end(), '\\', '/');
            const std::string fname = std::filesystem::path(fp).filename().string();
            if (fname.empty()) continue;
            const auto chat_row = sqlite3_column_int64(st, 7);
            const auto [chat_id, chat_name] = chat_info.contains(chat_row)
                                                  ? chat_info[chat_row]
                                                  : std::make_pair(std::string{}, std::string{"_Pending_Next_Backup"});
            const auto sender_row = sqlite3_column_int64(st, 11);
            const std::int64_t ts_raw = sqlite3_column_int64(st, 9);
            auto [month, dt_str, ts_ms] = extract_month_and_datetime(fname, "", ts_raw);

            MediaIndexEntry e;
            e.chat_id = chat_id;
            e.chat_name = chat_name;
            e.timestamp_ms = ts_ms;
            e.date_time = dt_str;
            e.month = month;
            e.direction = (sqlite3_column_int(st, 8) == 1) ? "Sent" : "Received";
            e.sender_jid = jid_map.contains(sender_row) ? jid_map[sender_row] : "";
            e.mime_type = col_text(st, 1);
            e.caption = col_text(st, 6);
            e.media_hash = col_text(st, 2);
            e.message_id = col_text(st, 10);
            e.duration_sec = sqlite3_column_int64(st, 3);
            e.width = sqlite3_column_int64(st, 4);
            e.height = sqlite3_column_int64(st, 5);
            idx[to_lower(fname)] = std::move(e);
        }
        sqlite3_finalize(st);
    } else if (logger) {
        logger->warn("Could not fully query message_media from msgstore.db.");
    }
    sqlite3_close(conn);
    return idx;
}

SyncSummary sync_google_drive_vault(
    const nlohmann::json& cfg,
    TraceLogger* logger,
    std::function<void(int, int, const std::string&, double)> progress_cb,
    const std::atomic<bool>* stop_flag,
    const std::filesystem::path& base_dir) {
    const std::string src_id = parse_drive_folder_id(cfg.value("gdrive_source_folder_id", ""));
    const std::string vault_id = parse_drive_folder_id(cfg.value("gdrive_vault_folder_id", ""));
    if (src_id.empty() || vault_id.empty()) {
        throw std::runtime_error("Please select both a Google Drive Source Folder and Vault Root Folder in Settings.");
    }

    GDriveClient client = build_gdrive_client(cfg, base_dir);
    ProtectedDatabase db = get_protected_db(cfg, base_dir);
    const auto staging = get_staging_dir(cfg, base_dir);

    const auto t0 = std::chrono::steady_clock::now();
    if (logger) logger->info("Walking Google Drive FolderSync source folder...");
    const auto src_files = client.walk_folder_files(src_id, nullptr, stop_flag);
    if (stop_flag && stop_flag->load()) return {true, 0, 0, 0, 0};

    // 1. Download & decrypt crypt15 DBs + archive old DBs on Drive
    const auto msgstore_dec = staging / "_decrypted_msgstore.db";
    const auto wa_dec = staging / "_decrypted_wa.db";
    if (cfg.value("sync_databases", true)) {
        for (const auto& dbf : src_files) {
            if (stop_flag && stop_flag->load()) break;
            const std::string nm = to_lower(dbf.name);
            if (!nm.ends_with(".crypt15")) continue;
            if (cfg.value("keep_db_archive", true)) {
                try { archive_db_on_drive(client, vault_id, dbf, logger); } catch (...) {}
            }
            if (nm == "msgstore.db.crypt15" || (nm.starts_with("msgstore") && !std::filesystem::exists(msgstore_dec))) {
                const auto enc_local = staging / dbf.name;
                client.download_file(dbf.id, enc_local);
                if (decrypt_crypt15_file(enc_local, msgstore_dec, cfg.value("crypt15_key_hex", ""), logger)) {
                    if (logger) logger->success("Decrypted " + dbf.name + " locally via native C++23 OpenSSL 3.");
                }
            } else if (cfg.value("sync_wa_db", true) && nm == "wa.db.crypt15") {
                const auto enc_local = staging / dbf.name;
                client.download_file(dbf.id, enc_local);
                if (decrypt_crypt15_file(enc_local, wa_dec, cfg.value("crypt15_key_hex", ""), logger)) {
                    if (logger) logger->success("Decrypted " + dbf.name + " locally via native C++23 OpenSSL 3.");
                }
            }
        }
    }

    const auto contacts_map = load_wa_contacts_map(wa_dec, cfg.contains("contacts_map") ? cfg["contacts_map"] : nlohmann::json::object());
    for (const auto& [jid, name] : contacts_map) {
        const auto at = jid.find('@');
        db.upsert_contact_lid({jid, name, at != std::string::npos ? jid.substr(0, at) : jid, "", "wa.db", ""});
    }
    const auto media_index = build_msgstore_media_index(msgstore_dec, contacts_map, logger);

    // 2. Adopt existing Drive Vault files (zero duplicates)
    const auto existing_by_md5 = adopt_existing_drive_vault(client, vault_id, db, logger, stop_flag);
    std::map<std::string, std::string> known_remote_ids;
    for (const auto& [rid, md5] : db.query_pulled_remote_md5s()) known_remote_ids[rid] = md5;

    // 3. Filter media candidates
    const bool include_sent = cfg.value("include_sent_folder", true);
    const bool skip_stickers = cfg.value("skip_stickers", false);
    std::vector<DriveFileMeta> candidates;
    if (cfg.value("sync_media", true)) {
        for (const auto& f : src_files) {
            const std::string low = to_lower(f.rel_path);
            const std::string nm_low = to_lower(f.name);
            if (nm_low.starts_with(".") || nm_low.ends_with(".crypt15") || nm_low.ends_with(".nomedia")) continue;
            if (low.find("databases/") != std::string::npos || low.find("backups/") != std::string::npos) continue;
            if (!include_sent && low.find("/sent/") != std::string::npos) continue;
            if (skip_stickers && (low.find("stickers") != std::string::npos || nm_low.ends_with(".was") || nm_low.starts_with("stk-"))) continue;
            candidates.push_back(f);
        }
    }

    const int total = static_cast<int>(candidates.size());
    std::atomic<int> next_idx{0};
    std::atomic<int> done{0}, copied{0}, skipped{0}, errors{0};
    std::mutex cb_mu;
    const int workers = std::clamp(cfg.value("cloud_workers", 6), 1, 16);

    auto worker_fn = [&]() {
        while (true) {
            if (stop_flag && stop_flag->load()) break;
            const int i = next_idx.fetch_add(1);
            if (i >= total) break;
            const auto& f = candidates[static_cast<size_t>(i)];
            try {
                if (known_remote_ids.contains(f.id) && (f.md5_checksum.empty() || known_remote_ids[f.id] == f.md5_checksum)) {
                    ++skipped;
                } else if (!f.md5_checksum.empty() && existing_by_md5.contains(f.md5_checksum)) {
                    db.upsert_pulled_remote({f.id, f.rel_path, f.md5_checksum, f.size_bytes, f.modified_time, ""});
                    ++skipped;
                } else {
                    const auto mit = media_index.find(to_lower(f.name));
                    const bool has_m = (mit != media_index.end());
                    const std::string chat_name = sanitize_folder_name(has_m ? mit->second.chat_name : "_Pending_Next_Backup");
                    const std::string cat = detect_category(f.rel_path, f.name);
                    std::string month = has_m ? mit->second.month : "";
                    std::string dt_str = has_m ? mit->second.date_time : "";
                    std::int64_t ts_ms = has_m ? mit->second.timestamp_ms : 0;
                    if (month.empty() || dt_str.empty()) {
                        auto [m2, d2, t2] = extract_month_and_datetime(f.name, f.modified_time);
                        month = m2; dt_str = d2; ts_ms = t2;
                    }
                    const std::string dest_parent = client.ensure_folder_path(vault_id, {chat_name, cat, month});
                    const auto copied_meta = client.copy_file_server_side(f.id, dest_parent, f.name);

                    SyncedFileRow row;
                    row.file_key = "drive:" + copied_meta.id;
                    row.rel_path = chat_name + "/" + cat + "/" + month + "/" + f.name;
                    row.file_name = f.name;
                    row.chat_id = has_m ? mit->second.chat_id : "";
                    row.chat_name = chat_name;
                    row.category = cat;
                    row.month = month;
                    row.timestamp_ms = ts_ms;
                    row.date_time = dt_str;
                    row.size_bytes = copied_meta.size_bytes ? copied_meta.size_bytes : f.size_bytes;
                    row.direction = has_m ? mit->second.direction : (to_lower(f.rel_path).find("/sent/") != std::string::npos ? "Sent" : "Received");
                    row.sender_jid = has_m ? mit->second.sender_jid : "";
                    row.mime_type = (has_m && !mit->second.mime_type.empty()) ? mit->second.mime_type : f.mime_type;
                    row.caption = has_m ? mit->second.caption : "";
                    row.media_hash = has_m ? mit->second.media_hash : "";
                    row.message_id = has_m ? mit->second.message_id : "";
                    row.duration_sec = has_m ? mit->second.duration_sec : 0;
                    row.width = has_m ? mit->second.width : 0;
                    row.height = has_m ? mit->second.height : 0;
                    row.drive_file_id = copied_meta.id;
                    row.drive_md5 = !copied_meta.md5_checksum.empty() ? copied_meta.md5_checksum : f.md5_checksum;
                    row.drive_web_link = !copied_meta.web_view_link.empty() ? copied_meta.web_view_link : drive_file_web_url(copied_meta.id);
                    row.drive_parent_id = dest_parent;
                    db.upsert_synced_file(row);
                    db.upsert_pulled_remote({f.id, f.rel_path, f.md5_checksum, f.size_bytes, f.modified_time, ""});
                    ++copied;
                }
            } catch (const std::exception& exc) {
                ++errors;
                if (logger) logger->error(std::string("Cloud copy error: ") + exc.what());
            }
            const int d = ++done;
            if (progress_cb) {
                std::lock_guard<std::mutex> lk(cb_mu);
                const double elapsed = std::max(0.01, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
                const double rate = static_cast<double>(d) / elapsed;
                const double eta = rate > 0.0 ? static_cast<double>(total - d) / rate : 0.0;
                progress_cb(d, total,
                            "Synced " + std::to_string(d) + "/" + std::to_string(total) +
                            " (" + std::to_string(copied.load()) + " copied, " + std::to_string(skipped.load()) + " skipped)",
                            eta);
            }
        }
    };

    if (total > 0) {
        std::vector<std::jthread> pool;
        pool.reserve(static_cast<size_t>(workers));
        for (int w = 0; w < workers; ++w) pool.emplace_back(worker_fn);
    }

    if (cfg.value("auto_refile_pending", true) && !(stop_flag && stop_flag->load())) {
        refile_drive_vault_entries(client, vault_id, db, media_index, logger, stop_flag);
    }

    db.set_meta("last_cloud_sync", utc_now_str());
    upload_state_backup_to_drive(client, vault_id, db, logger);
    return {stop_flag && stop_flag->load(), total, copied.load(), skipped.load(), errors.load()};
}

int recategorize_google_drive_vault(const nlohmann::json& cfg,
                                    TraceLogger* logger,
                                    const std::atomic<bool>* stop_flag,
                                    const std::filesystem::path& base_dir) {
    const std::string vault_id = parse_drive_folder_id(cfg.value("gdrive_vault_folder_id", ""));
    if (vault_id.empty()) throw std::runtime_error("Google Drive Vault Root Folder is not configured.");
    GDriveClient client = build_gdrive_client(cfg, base_dir);
    ProtectedDatabase db = get_protected_db(cfg, base_dir);
    const auto staging = get_staging_dir(cfg, base_dir);
    const auto contacts = load_wa_contacts_map(staging / "_decrypted_wa.db",
                                               cfg.contains("contacts_map") ? cfg["contacts_map"] : nlohmann::json::object());
    const auto media_index = build_msgstore_media_index(staging / "_decrypted_msgstore.db", contacts, logger);
    return refile_drive_vault_entries(client, vault_id, db, media_index, logger, stop_flag);
}

std::filesystem::path download_drive_file_for_preview(const nlohmann::json& cfg,
                                                      const std::string& drive_file_id,
                                                      const std::string& file_name,
                                                      const std::filesystem::path& base_dir) {
    GDriveClient client = build_gdrive_client(cfg, base_dir);
    const std::string safe_name = sanitize_folder_name(file_name.empty() ? (drive_file_id + ".bin") : file_name);
    const auto dest = get_preview_cache_dir(cfg, base_dir) / (drive_file_id.substr(0, std::min<size_t>(10, drive_file_id.size())) + "_" + safe_name);
    std::error_code ec;
    if (std::filesystem::exists(dest, ec) && std::filesystem::file_size(dest, ec) > 0) return dest;
    return client.download_file(drive_file_id, dest);
}

} // namespace wvs
