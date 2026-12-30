#include "vault_engine.hpp"

#include <algorithm>
#include <chrono>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <mutex>
#include <regex>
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

// Uploads ONLY the anti-corruption application database files (vault_index + txlog) to the DB-only Drive Vault folder.
// Never copies media files or archives WhatsApp .crypt15 databases.
void upload_db_only_vault_to_drive(GDriveClient& client,
                                   const std::string& vault_folder_id,
                                   ProtectedDatabase& db,
                                   TraceLogger* logger) {
    const auto snap = db.create_verified_snapshot();
    if (snap.empty() || vault_folder_id.empty()) return;
    try {
        const auto existing = client.list_children(vault_folder_id, false);
        std::string existing_snap_id, existing_tx_id;
        for (const auto& e : existing) {
            if (e.name == "vault_index_latest.sqlite") existing_snap_id = e.id;
            if (e.name == "vault_index.txlog.jsonl") existing_tx_id = e.id;
        }
        client.upload_small_file(snap, vault_folder_id, "vault_index_latest.sqlite", existing_snap_id);
        std::error_code ec;
        if (std::filesystem::exists(db.txlog_path(), ec)) {
            client.upload_small_file(db.txlog_path(), vault_folder_id, "vault_index.txlog.jsonl", existing_tx_id);
        }
        if (logger) logger->success("Synced database-only vault backup (vault_index_latest.sqlite + txlog) to Google Drive.");
    } catch (const std::exception& exc) {
        if (logger) logger->warn(std::string("Database-only Drive backup skipped: ") + exc.what());
    }
}

// Merge contacts from a decrypted wa.db file into an existing contacts map (newer overrides older)
void merge_wa_contacts_into(const std::filesystem::path& wa_db_path, std::map<std::string, std::string>& contacts) {
    std::error_code ec;
    if (wa_db_path.empty() || !std::filesystem::exists(wa_db_path, ec)) return;
    sqlite3* conn = nullptr;
    if (sqlite3_open(wa_db_path.string().c_str(), &conn) != SQLITE_OK) {
        if (conn) sqlite3_close(conn);
        return;
    }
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
                    if (!contacts.contains(bare) || !dname.empty()) contacts[bare] = best;
                }
            }
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
}

// Re-resolve pending rows purely inside local ProtectedDatabase (zero Drive moves/copies)
int reresolve_db_rows_locally(ProtectedDatabase& db,
                              const std::map<std::string, MediaIndexEntry>& media_index,
                              TraceLogger* logger,
                              const std::atomic<bool>* stop_flag) {
    const auto rows = db.query_pending_drive_files();
    std::vector<SyncedFileRow> updated_batch;
    for (auto r : rows) {
        if (stop_flag && stop_flag->load()) break;
        const auto it = media_index.find(to_lower(r.file_name));
        if (it == media_index.end() || it->second.chat_name.empty()) continue;
        const std::string new_chat = sanitize_folder_name(it->second.chat_name);
        if (new_chat == "_Pending_Next_Backup") continue;
        r.chat_id = it->second.chat_id;
        r.chat_name = new_chat;
        if (!it->second.month.empty()) r.month = it->second.month;
        if (!it->second.date_time.empty()) r.date_time = it->second.date_time;
        if (it->second.timestamp_ms) r.timestamp_ms = it->second.timestamp_ms;
        if (!it->second.direction.empty()) r.direction = it->second.direction;
        if (!it->second.sender_jid.empty()) r.sender_jid = it->second.sender_jid;
        if (!it->second.mime_type.empty()) r.mime_type = it->second.mime_type;
        if (!it->second.caption.empty()) r.caption = it->second.caption;
        if (!it->second.media_hash.empty()) r.media_hash = it->second.media_hash;
        if (!it->second.message_id.empty()) r.message_id = it->second.message_id;
        if (it->second.duration_sec) r.duration_sec = it->second.duration_sec;
        if (it->second.width) r.width = it->second.width;
        if (it->second.height) r.height = it->second.height;
        updated_batch.push_back(std::move(r));
    }
    if (!updated_batch.empty()) {
        db.upsert_synced_files_batch(updated_batch);
        if (logger) {
            logger->success("Resolved metadata locally for " + std::to_string(updated_batch.size()) + " previously pending entries (zero Drive mutations).");
        }
    }
    return static_cast<int>(updated_batch.size());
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
    merge_wa_contacts_into(wa_db_path, contacts);
    if (custom_map.is_object()) {
        for (const auto& [k, v] : custom_map.items()) {
            if (v.is_string() && !v.get<std::string>().empty()) contacts[k] = v.get<std::string>();
        }
    }
    return contacts;
}

void merge_msgstore_media_index(
    const std::filesystem::path& msgstore_path,
    const std::map<std::string, std::string>& contacts_map,
    std::map<std::string, MediaIndexEntry>& idx,
    TraceLogger* logger) {
    std::error_code ec;
    if (msgstore_path.empty() || !std::filesystem::exists(msgstore_path, ec)) return;

    sqlite3* conn = nullptr;
    if (sqlite3_open(msgstore_path.string().c_str(), &conn) != SQLITE_OK) {
        if (conn) sqlite3_close(conn);
        return;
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
        logger->warn("Could not fully query message_media from " + msgstore_path.filename().string());
    }
    sqlite3_close(conn);
}

IndexSummary index_google_drive_master(
    const nlohmann::json& cfg,
    TraceLogger* logger,
    std::function<void(int, int, const std::string&, double)> progress_cb,
    const std::atomic<bool>* stop_flag,
    const std::filesystem::path& base_dir) {
    const std::string src_id = parse_drive_folder_id(cfg.value("gdrive_source_folder_id", ""));
    const std::string vault_id = parse_drive_folder_id(cfg.value("gdrive_vault_folder_id", ""));
    if (src_id.empty()) {
        throw std::runtime_error("Please select your Google Drive FolderSync Master Folder in Settings.");
    }

    GDriveClient client = build_gdrive_client(cfg, base_dir);
    ProtectedDatabase db = get_protected_db(cfg, base_dir);
    const auto staging_dbs = get_staging_dir(cfg, base_dir) / "dbs";
    std::error_code ec;
    std::filesystem::create_directories(staging_dbs, ec);

    const auto t0 = std::chrono::steady_clock::now();
    if (logger) logger->info("Reading Google Drive FolderSync Master Folder (read-only, zero media duplication)...");
    const auto src_files = client.walk_folder_files(src_id, nullptr, stop_flag);
    if (stop_flag && stop_flag->load()) return {true, 0, 0, 0, 0, 0};
    if (logger) logger->info("Discovered " + std::to_string(src_files.size()) + " files in Master Folder.");

    // 1. Collect ALL persisted WhatsApp .crypt15 databases (oldest -> newest) for perpetual metadata accumulation.
    //    FolderSync preserves all older DBs unidirectionally, so we NEVER copy/archive them on Drive.
    std::vector<DriveFileMeta> wa_dbs;
    std::vector<DriveFileMeta> msgstore_dbs;
    for (const auto& dbf : src_files) {
        const std::string nm = to_lower(dbf.name);
        if (!nm.ends_with(".crypt15")) continue;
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
        if (already_cached) return dec_local;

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
            if (!dec.empty()) merge_wa_contacts_into(dec, contacts_map);
        }
    }
    if (cfg.contains("contacts_map") && cfg["contacts_map"].is_object()) {
        for (const auto& [k, v] : cfg["contacts_map"].items()) {
            if (v.is_string() && !v.get<std::string>().empty()) contacts_map[k] = v.get<std::string>();
        }
    }
    for (const auto& [jid, name] : contacts_map) {
        const auto at = jid.find('@');
        db.upsert_contact_lid({jid, name, at != std::string::npos ? jid.substr(0, at) : jid, "", "wa.db", ""});
    }

    // 3. Perpetual media metadata accumulation across ALL persisted msgstore*.db.crypt15 files (oldest -> newest)
    std::map<std::string, MediaIndexEntry> media_index;
    if (cfg.value("sync_databases", true)) {
        for (const auto& dbf : msgstore_dbs) {
            if (stop_flag && stop_flag->load()) break;
            const auto dec = ensure_decrypted_db(dbf);
            if (!dec.empty()) merge_msgstore_media_index(dec, contacts_map, media_index, logger);
        }
        if (logger) {
            logger->info("Perpetual metadata index loaded " + std::to_string(media_index.size()) +
                         " media records across " + std::to_string(msgstore_dbs.size()) + " msgstore database(s).");
        }
    }

    // 4. Filter media files from Master Folder & index directly into Anti-Corruption SQLite DB (ZERO Drive copies!)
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
    int indexed = 0;
    int unchanged = 0;
    int errors = 0;
    std::vector<SyncedFileRow> batch;
    batch.reserve(256);

    auto flush_batch = [&]() {
        if (!batch.empty()) {
            db.upsert_synced_files_batch(batch);
            batch.clear();
        }
    };

    for (int i = 0; i < total; ++i) {
        if (stop_flag && stop_flag->load()) break;
        const auto& f = candidates[static_cast<size_t>(i)];
        try {
            const auto mit = media_index.find(to_lower(f.name));
            const bool has_m = (mit != media_index.end());
            const bool already_indexed = known_remote_md5s.contains(f.id) &&
                                         (f.md5_checksum.empty() || known_remote_md5s[f.id] == f.md5_checksum);

            // If already indexed and we have no new metadata enrichment, skip rapidly
            if (already_indexed && !has_m) {
                ++unchanged;
            } else {
                const std::string chat_name = sanitize_folder_name(has_m ? mit->second.chat_name : "_Pending_Next_Backup");
                const std::string cat = detect_category(f.rel_path, f.name);
                std::string month = has_m ? mit->second.month : "";
                std::string dt_str = has_m ? mit->second.date_time : "";
                std::int64_t ts_ms = has_m ? mit->second.timestamp_ms : 0;
                if (month.empty() || dt_str.empty()) {
                    auto [m2, d2, t2] = extract_month_and_datetime(f.name, f.modified_time);
                    month = m2;
                    dt_str = d2;
                    ts_ms = t2;
                }

                SyncedFileRow row;
                row.file_key = "drive:" + f.id;
                row.rel_path = f.rel_path;
                row.file_name = f.name;
                row.chat_id = has_m ? mit->second.chat_id : "";
                row.chat_name = chat_name;
                row.category = cat;
                row.month = month;
                row.timestamp_ms = ts_ms;
                row.date_time = dt_str;
                row.size_bytes = f.size_bytes;
                row.direction = has_m ? mit->second.direction : (to_lower(f.rel_path).find("/sent/") != std::string::npos ? "Sent" : "Received");
                row.sender_jid = has_m ? mit->second.sender_jid : "";
                row.mime_type = (has_m && !mit->second.mime_type.empty()) ? mit->second.mime_type : f.mime_type;
                row.caption = has_m ? mit->second.caption : "";
                row.media_hash = has_m ? mit->second.media_hash : "";
                row.message_id = has_m ? mit->second.message_id : "";
                row.duration_sec = has_m ? mit->second.duration_sec : 0;
                row.width = has_m ? mit->second.width : 0;
                row.height = has_m ? mit->second.height : 0;
                row.drive_file_id = f.id;
                row.drive_md5 = f.md5_checksum;
                row.drive_web_link = !f.web_view_link.empty() ? f.web_view_link : drive_file_web_url(f.id);
                row.drive_parent_id = f.parents.empty() ? "" : f.parents.front();
                batch.push_back(std::move(row));
                if (!already_indexed) {
                    db.upsert_pulled_remote({f.id, f.rel_path, f.md5_checksum, f.size_bytes, f.modified_time, ""});
                    ++indexed;
                } else {
                    ++unchanged;
                }
                if (batch.size() >= 250) flush_batch();
            }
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
                        " (" + std::to_string(indexed) + " new, " + std::to_string(unchanged) + " unchanged)",
                        eta);
        }
    }
    flush_batch();

    if (cfg.value("auto_refile_pending", true) && !(stop_flag && stop_flag->load())) {
        reresolve_db_rows_locally(db, media_index, logger, stop_flag);
    }

    db.set_meta("last_master_index", utc_now_str());
    if (!vault_id.empty()) {
        upload_db_only_vault_to_drive(client, vault_id, db, logger);
    } else {
        db.create_verified_snapshot();
    }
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
            if (nm.find("wa") != std::string::npos) wa_files.push_back(entry.path());
            else if (nm.find("msgstore") != std::string::npos) msg_files.push_back(entry.path());
        }
    }
    std::sort(wa_files.begin(), wa_files.end());
    std::sort(msg_files.begin(), msg_files.end());

    std::map<std::string, std::string> contacts;
    for (const auto& wf : wa_files) merge_wa_contacts_into(wf, contacts);
    if (cfg.contains("contacts_map") && cfg["contacts_map"].is_object()) {
        for (const auto& [k, v] : cfg["contacts_map"].items()) {
            if (v.is_string() && !v.get<std::string>().empty()) contacts[k] = v.get<std::string>();
        }
    }
    std::map<std::string, MediaIndexEntry> media_index;
    for (const auto& mf : msg_files) merge_msgstore_media_index(mf, contacts, media_index, logger);
    return reresolve_db_rows_locally(db, media_index, logger, stop_flag);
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
