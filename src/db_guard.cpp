#include "db_guard.hpp"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <set>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <unordered_map>
#include <unordered_set>

#include <openssl/evp.h>
#include <zlib.h>

namespace wvs {

namespace {

std::mutex& db_registry_mutex() {
    static std::mutex m;
    return m;
}

std::unordered_map<std::string, std::shared_ptr<std::recursive_mutex>>& db_mutex_map() {
    static std::unordered_map<std::string, std::shared_ptr<std::recursive_mutex>> mp;
    return mp;
}

std::unordered_set<std::string>& db_initialized_set() {
    static std::unordered_set<std::string> s;
    return s;
}

std::string normalize_db_key(const std::filesystem::path& p) {
    std::error_code ec;
    auto norm = std::filesystem::weakly_canonical(p, ec);
    if (ec) norm = p.lexically_normal();
    std::string s = norm.string();
#ifdef _WIN32
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
#endif
    return s;
}

std::shared_ptr<std::recursive_mutex> get_shared_db_mutex(const std::string& key) {
    std::lock_guard<std::mutex> lk(db_registry_mutex());
    auto& mp = db_mutex_map();
    auto it = mp.find(key);
    if (it != mp.end()) return it->second;
    auto mu = std::make_shared<std::recursive_mutex>();
    mp.emplace(key, mu);
    return mu;
}

bool is_db_initialized(const std::string& key) {
    std::lock_guard<std::mutex> lk(db_registry_mutex());
    return db_initialized_set().contains(key);
}

void mark_db_initialized(const std::string& key, bool initialized) {
    std::lock_guard<std::mutex> lk(db_registry_mutex());
    if (initialized) db_initialized_set().insert(key);
    else db_initialized_set().erase(key);
}

std::string utc_now_iso() {
    const auto now = std::chrono::system_clock::now();
    const std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
#ifdef _WIN32
    gmtime_s(&tm_buf, &tt);
#else
    gmtime_r(&tt, &tm_buf);
#endif
    std::ostringstream oss;
    oss << std::put_time(&tm_buf, "%Y-%m-%dT%H:%M:%SZ");
    return oss.str();
}

std::string utc_stamp() {
    const auto now = std::chrono::system_clock::now();
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()) % 1000;
    const std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
#ifdef _WIN32
    gmtime_s(&tm_buf, &tt);
#else
    gmtime_r(&tt, &tm_buf);
#endif
    std::ostringstream oss;
    oss << std::put_time(&tm_buf, "%Y%m%d_%H%M%S_") << std::setw(3) << std::setfill('0') << ms.count();
    return oss.str();
}

std::string col_text(sqlite3_stmt* st, int idx) {
    const unsigned char* p = sqlite3_column_text(st, idx);
    return p ? std::string(reinterpret_cast<const char*>(p)) : std::string{};
}

nlohmann::json row_to_json(const SyncedFileRow& r) {
    return {
        {"file_key", r.file_key},
        {"rel_path", r.rel_path},
        {"file_name", r.file_name},
        {"chat_id", r.chat_id},
        {"chat_name", r.chat_name},
        {"category", r.category},
        {"month", r.month},
        {"timestamp_ms", r.timestamp_ms},
        {"date_time", r.date_time},
        {"size_bytes", r.size_bytes},
        {"direction", r.direction},
        {"sender_jid", r.sender_jid},
        {"mime_type", r.mime_type},
        {"caption", r.caption},
        {"media_hash", r.media_hash},
        {"message_id", r.message_id},
        {"duration_sec", r.duration_sec},
        {"width", r.width},
        {"height", r.height},
        {"drive_file_id", r.drive_file_id},
        {"drive_md5", r.drive_md5},
        {"drive_web_link", r.drive_web_link},
        {"drive_parent_id", r.drive_parent_id},
        {"local_path", r.local_path},
        {"updated_at", r.updated_at},
        {"synced_from_pending_at", r.synced_from_pending_at},
    };
}

SyncedFileRow row_from_json(const nlohmann::json& j) {
    SyncedFileRow r;
    r.file_key = j.value("file_key", "");
    r.rel_path = j.value("rel_path", "");
    r.file_name = j.value("file_name", "");
    r.chat_id = j.value("chat_id", "");
    r.chat_name = j.value("chat_name", "");
    r.category = j.value("category", "");
    r.month = j.value("month", "");
    r.timestamp_ms = j.value("timestamp_ms", std::int64_t{0});
    r.date_time = j.value("date_time", "");
    r.size_bytes = j.value("size_bytes", std::int64_t{0});
    r.direction = j.value("direction", "");
    r.sender_jid = j.value("sender_jid", "");
    r.mime_type = j.value("mime_type", "");
    r.caption = j.value("caption", "");
    r.media_hash = j.value("media_hash", "");
    r.message_id = j.value("message_id", "");
    r.duration_sec = j.value("duration_sec", std::int64_t{0});
    r.width = j.value("width", std::int64_t{0});
    r.height = j.value("height", std::int64_t{0});
    r.drive_file_id = j.value("drive_file_id", "");
    r.drive_md5 = j.value("drive_md5", "");
    r.drive_web_link = j.value("drive_web_link", "");
    r.drive_parent_id = j.value("drive_parent_id", "");
    r.local_path = j.value("local_path", "");
    r.updated_at = j.value("updated_at", "");
    r.synced_from_pending_at = j.value("synced_from_pending_at", "");
    return r;
}

SyncedFileRow row_from_stmt(sqlite3_stmt* st) {
    SyncedFileRow r;
    r.file_key = col_text(st, 0);
    r.rel_path = col_text(st, 1);
    r.file_name = col_text(st, 2);
    r.chat_id = col_text(st, 3);
    r.chat_name = col_text(st, 4);
    r.category = col_text(st, 5);
    r.month = col_text(st, 6);
    r.timestamp_ms = sqlite3_column_int64(st, 7);
    r.date_time = col_text(st, 8);
    r.size_bytes = sqlite3_column_int64(st, 9);
    r.direction = col_text(st, 10);
    r.sender_jid = col_text(st, 11);
    r.mime_type = col_text(st, 12);
    r.caption = col_text(st, 13);
    r.media_hash = col_text(st, 14);
    r.message_id = col_text(st, 15);
    r.duration_sec = sqlite3_column_int64(st, 16);
    r.width = sqlite3_column_int64(st, 17);
    r.height = sqlite3_column_int64(st, 18);
    r.drive_file_id = col_text(st, 19);
    r.drive_md5 = col_text(st, 20);
    r.drive_web_link = col_text(st, 21);
    r.drive_parent_id = col_text(st, 22);
    r.local_path = col_text(st, 23);
    r.updated_at = col_text(st, 24);
    r.synced_from_pending_at = col_text(st, 25);
    return r;
}

void exec_sql(sqlite3* conn, const char* sql) {
    for (int attempt = 0; attempt < 12; ++attempt) {
        char* err = nullptr;
        const int rc = sqlite3_exec(conn, sql, nullptr, nullptr, &err);
        if (rc == SQLITE_OK) return;
        std::string msg = err ? err : sqlite3_errmsg(conn);
        if (err) sqlite3_free(err);
        if ((rc == SQLITE_BUSY || rc == SQLITE_LOCKED) && attempt < 11) {
            std::this_thread::sleep_for(std::chrono::milliseconds(40 * (attempt + 1)));
            continue;
        }
        throw std::runtime_error("SQLite error: " + msg);
    }
}

struct SqliteTxGuard {
    sqlite3* conn = nullptr;
    bool active = false;
    explicit SqliteTxGuard(sqlite3* c) : conn(c) {
        exec_sql(conn, "BEGIN IMMEDIATE;");
        active = true;
    }
    void commit() {
        if (active) {
            exec_sql(conn, "COMMIT;");
            active = false;
        }
    }
    ~SqliteTxGuard() {
        if (active && conn) {
            sqlite3_exec(conn, "ROLLBACK;", nullptr, nullptr, nullptr);
        }
    }
};

constexpr const char* kPendingWhereClause =
    "(chat_name IS NULL OR chat_name = '' OR chat_name = '_Pending_Next_Backup' "
    "OR chat_name = '_Orphaned_Deleted_Message' OR chat_name LIKE '% [Live-Notif]')";

} // namespace

bool is_pending_chat_name(const std::string& chat_name) {
    return chat_name.empty() ||
           chat_name == "_Pending_Next_Backup" ||
           chat_name == "_Orphaned_Deleted_Message" ||
           chat_name.ends_with(" [Live-Notif]");
}

std::string sha256_file_hex(const std::filesystem::path& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return {};
    EVP_MD_CTX* ctx = EVP_MD_CTX_new();
    if (!ctx) return {};
    EVP_DigestInit_ex(ctx, EVP_sha256(), nullptr);
    char buf[65536];
    while (f) {
        f.read(buf, sizeof(buf));
        const auto got = f.gcount();
        if (got > 0) EVP_DigestUpdate(ctx, buf, static_cast<size_t>(got));
    }
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int dlen = 0;
    EVP_DigestFinal_ex(ctx, digest, &dlen);
    EVP_MD_CTX_free(ctx);
    std::ostringstream oss;
    oss << std::hex << std::setfill('0');
    for (unsigned int i = 0; i < dlen; ++i) oss << std::setw(2) << static_cast<int>(digest[i]);
    return oss.str();
}

std::pair<bool, std::string> check_sqlite_integrity(const std::filesystem::path& db_path) {
    std::error_code ec;
    if (!std::filesystem::exists(db_path, ec)) return {false, "Database file does not exist"};
    sqlite3* conn = nullptr;
    if (sqlite3_open(db_path.string().c_str(), &conn) != SQLITE_OK) {
        std::string msg = conn ? sqlite3_errmsg(conn) : "sqlite3_open failed";
        if (conn) sqlite3_close(conn);
        return {false, msg};
    }
    sqlite3_busy_timeout(conn, 15000);
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, "PRAGMA integrity_check;", -1, &st, nullptr) != SQLITE_OK) {
        std::string msg = sqlite3_errmsg(conn);
        sqlite3_close(conn);
        return {false, msg};
    }
    std::vector<std::string> results;
    while (sqlite3_step(st) == SQLITE_ROW) {
        results.push_back(col_text(st, 0));
    }
    sqlite3_finalize(st);
    sqlite3_close(conn);
    if (results.size() == 1 && results[0] == "ok") return {true, "ok"};
    if (results.empty()) return {false, "Empty integrity_check result"};
    return {false, results[0]};
}

void ensure_state_schema(sqlite3* conn) {
    exec_sql(conn, "PRAGMA journal_mode=WAL;");
    exec_sql(conn, "PRAGMA synchronous=NORMAL;");
    exec_sql(conn, "PRAGMA foreign_keys=ON;");
    exec_sql(conn, "PRAGMA temp_store=MEMORY;");
    exec_sql(conn, "PRAGMA busy_timeout=15000;");

    exec_sql(conn, "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);");
    exec_sql(conn,
             "CREATE TABLE IF NOT EXISTS synced_files ("
             "id INTEGER PRIMARY KEY AUTOINCREMENT,"
             "file_key TEXT UNIQUE NOT NULL,"
             "rel_path TEXT DEFAULT '',"
             "file_name TEXT DEFAULT '',"
             "chat_id TEXT DEFAULT '',"
             "chat_name TEXT DEFAULT '',"
             "category TEXT DEFAULT '',"
             "month TEXT DEFAULT '',"
             "timestamp_ms INTEGER DEFAULT 0,"
             "date_time TEXT DEFAULT '',"
             "size_bytes INTEGER DEFAULT 0,"
             "direction TEXT DEFAULT '',"
             "sender_jid TEXT DEFAULT '',"
             "mime_type TEXT DEFAULT '',"
             "caption TEXT DEFAULT '',"
             "media_hash TEXT DEFAULT '',"
             "message_id TEXT DEFAULT '',"
             "duration_sec INTEGER DEFAULT 0,"
             "width INTEGER DEFAULT 0,"
             "height INTEGER DEFAULT 0,"
             "drive_file_id TEXT DEFAULT '',"
             "drive_md5 TEXT DEFAULT '',"
             "drive_web_link TEXT DEFAULT '',"
             "drive_parent_id TEXT DEFAULT '',"
             "local_path TEXT DEFAULT '',"
             "updated_at TEXT DEFAULT '',"
             "synced_from_pending_at TEXT DEFAULT '');");
    exec_sql(conn,
             "CREATE TABLE IF NOT EXISTS pulled_remote ("
             "remote_id TEXT PRIMARY KEY,"
             "remote_path TEXT DEFAULT '',"
             "md5 TEXT DEFAULT '',"
             "size_bytes INTEGER DEFAULT 0,"
             "modified_time TEXT DEFAULT '',"
             "synced_at TEXT DEFAULT '');");
    exec_sql(conn,
             "CREATE TABLE IF NOT EXISTS contacts_lid ("
             "jid TEXT PRIMARY KEY,"
             "display_name TEXT DEFAULT '',"
             "phone TEXT DEFAULT '',"
             "lid TEXT DEFAULT '',"
             "source TEXT DEFAULT '',"
             "updated_at TEXT DEFAULT '');");

    auto get_cols = [&](const char* tbl) -> std::set<std::string> {
        std::set<std::string> out;
        sqlite3_stmt* st = nullptr;
        const std::string pragma = std::string("PRAGMA table_info(") + tbl + ");";
        if (sqlite3_prepare_v2(conn, pragma.c_str(), -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) out.insert(col_text(st, 1));
            sqlite3_finalize(st);
        }
        return out;
    };

    auto migrate_table = [&](const char* tbl, const std::vector<std::pair<std::string, std::string>>& defs) {
        auto existing = get_cols(tbl);
        for (const auto& [name, def] : defs) {
            if (!existing.contains(name)) {
                exec_sql(conn, (std::string("ALTER TABLE ") + tbl + " ADD COLUMN " + name + " " + def + ";").c_str());
                existing.insert(name);
            }
        }
        return existing;
    };

    const auto synced_cols = migrate_table("synced_files", {
        {"file_key", "TEXT DEFAULT ''"},
        {"rel_path", "TEXT DEFAULT ''"},
        {"file_name", "TEXT DEFAULT ''"},
        {"chat_id", "TEXT DEFAULT ''"},
        {"chat_name", "TEXT DEFAULT ''"},
        {"category", "TEXT DEFAULT ''"},
        {"month", "TEXT DEFAULT ''"},
        {"timestamp_ms", "INTEGER DEFAULT 0"},
        {"date_time", "TEXT DEFAULT ''"},
        {"size_bytes", "INTEGER DEFAULT 0"},
        {"direction", "TEXT DEFAULT ''"},
        {"sender_jid", "TEXT DEFAULT ''"},
        {"mime_type", "TEXT DEFAULT ''"},
        {"caption", "TEXT DEFAULT ''"},
        {"media_hash", "TEXT DEFAULT ''"},
        {"message_id", "TEXT DEFAULT ''"},
        {"duration_sec", "INTEGER DEFAULT 0"},
        {"width", "INTEGER DEFAULT 0"},
        {"height", "INTEGER DEFAULT 0"},
        {"drive_file_id", "TEXT DEFAULT ''"},
        {"drive_md5", "TEXT DEFAULT ''"},
        {"drive_web_link", "TEXT DEFAULT ''"},
        {"drive_parent_id", "TEXT DEFAULT ''"},
        {"local_path", "TEXT DEFAULT ''"},
        {"updated_at", "TEXT DEFAULT ''"},
        {"synced_from_pending_at", "TEXT DEFAULT ''"},
    });

    // Non-destructively backfill from legacy v2.x column names if present
    if (synced_cols.contains("filename")) {
        exec_sql(conn, "UPDATE synced_files SET file_name = filename WHERE (file_name IS NULL OR file_name = '') AND filename IS NOT NULL AND filename != '';");
    }
    if (synced_cols.contains("chat")) {
        exec_sql(conn, "UPDATE synced_files SET chat_name = chat WHERE (chat_name IS NULL OR chat_name = '') AND chat IS NOT NULL AND chat != '';");
    }
    if (synced_cols.contains("size")) {
        exec_sql(conn, "UPDATE synced_files SET size_bytes = size WHERE (size_bytes IS NULL OR size_bytes = 0) AND size IS NOT NULL AND size > 0;");
    }
    if (synced_cols.contains("vault_path")) {
        exec_sql(conn, "UPDATE synced_files SET rel_path = vault_path WHERE (rel_path IS NULL OR rel_path = '') AND vault_path IS NOT NULL AND vault_path != '';");
    }
    if (synced_cols.contains("dest_path")) {
        exec_sql(conn, "UPDATE synced_files SET local_path = dest_path WHERE (local_path IS NULL OR local_path = '') AND dest_path IS NOT NULL AND dest_path != '';");
    }
    exec_sql(conn, "UPDATE synced_files SET file_key = COALESCE(NULLIF(drive_file_id, ''), NULLIF(rel_path, ''), 'legacy:' || rowid) WHERE file_key IS NULL OR file_key = '';");
    exec_sql(conn, "UPDATE synced_files SET file_key = file_key || '#' || rowid WHERE rowid NOT IN (SELECT MIN(rowid) FROM synced_files GROUP BY file_key);");
    exec_sql(conn, "UPDATE synced_files SET month = substr(date_time, 1, 7) WHERE (month IS NULL OR month = '') AND length(date_time) >= 7;");

    migrate_table("pulled_remote", {
        {"remote_id", "TEXT DEFAULT ''"},
        {"remote_path", "TEXT DEFAULT ''"},
        {"md5", "TEXT DEFAULT ''"},
        {"size_bytes", "INTEGER DEFAULT 0"},
        {"modified_time", "TEXT DEFAULT ''"},
        {"synced_at", "TEXT DEFAULT ''"},
    });
    exec_sql(conn, "UPDATE pulled_remote SET remote_id = COALESCE(NULLIF(remote_path, ''), 'legacy_remote:' || rowid) WHERE remote_id IS NULL OR remote_id = '';");
    exec_sql(conn, "UPDATE pulled_remote SET remote_id = remote_id || '#' || rowid WHERE rowid NOT IN (SELECT MIN(rowid) FROM pulled_remote GROUP BY remote_id);");

    migrate_table("contacts_lid", {
        {"jid", "TEXT DEFAULT ''"},
        {"display_name", "TEXT DEFAULT ''"},
        {"phone", "TEXT DEFAULT ''"},
        {"lid", "TEXT DEFAULT ''"},
        {"source", "TEXT DEFAULT ''"},
        {"updated_at", "TEXT DEFAULT ''"},
    });
    exec_sql(conn, "UPDATE contacts_lid SET jid = 'legacy_jid:' || rowid WHERE jid IS NULL OR jid = '';");
    exec_sql(conn, "UPDATE contacts_lid SET jid = jid || '#' || rowid WHERE rowid NOT IN (SELECT MIN(rowid) FROM contacts_lid GROUP BY jid);");

    exec_sql(conn, "CREATE UNIQUE INDEX IF NOT EXISTS idx_synced_file_key_u ON synced_files(file_key);");
    exec_sql(conn, "CREATE UNIQUE INDEX IF NOT EXISTS idx_pulled_remote_id_u ON pulled_remote(remote_id);");
    exec_sql(conn, "CREATE UNIQUE INDEX IF NOT EXISTS idx_contacts_lid_jid_u ON contacts_lid(jid);");
    exec_sql(conn, "CREATE INDEX IF NOT EXISTS idx_synced_chat ON synced_files(chat_name);");
    exec_sql(conn, "CREATE INDEX IF NOT EXISTS idx_synced_month ON synced_files(month);");
    exec_sql(conn, "CREATE INDEX IF NOT EXISTS idx_synced_filename ON synced_files(file_name);");
    exec_sql(conn, "CREATE INDEX IF NOT EXISTS idx_synced_drive_md5 ON synced_files(drive_md5);");
    exec_sql(conn, "CREATE INDEX IF NOT EXISTS idx_synced_drive_id ON synced_files(drive_file_id);");
}

ProtectedDatabase::ProtectedDatabase(const std::filesystem::path& state_dir,
                                     const std::string& db_name,
                                     int max_snapshots)
    : state_dir_(std::filesystem::absolute(state_dir)),
      db_path_(state_dir_ / db_name),
      txlog_path_(state_dir_ / (std::filesystem::path(db_name).stem().string() + ".txlog.jsonl")),
      snapshots_dir_(state_dir_ / "_snapshots"),
      quarantine_dir_(state_dir_ / "_quarantine"),
      db_key_(normalize_db_key(db_path_)),
      max_snapshots_(std::max(2, max_snapshots)),
      mu_(get_shared_db_mutex(db_key_)) {
    std::filesystem::create_directories(state_dir_);
    std::filesystem::create_directories(snapshots_dir_);
    std::filesystem::create_directories(quarantine_dir_);
    ensure_healthy_on_init();
}

sqlite3* ProtectedDatabase::open_connection(bool run_schema) const {
    sqlite3* conn = nullptr;
    if (sqlite3_open(db_path_.string().c_str(), &conn) != SQLITE_OK) {
        std::string msg = conn ? sqlite3_errmsg(conn) : "sqlite3_open failed";
        if (conn) sqlite3_close(conn);
        throw std::runtime_error(msg);
    }
    sqlite3_busy_timeout(conn, 15000);
    if (run_schema) {
        ensure_state_schema(conn);
    } else {
        exec_sql(conn, "PRAGMA foreign_keys=ON;");
        exec_sql(conn, "PRAGMA temp_store=MEMORY;");
    }
    return conn;
}

void ProtectedDatabase::ensure_healthy_on_init() {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::error_code ec;
    const bool exists = std::filesystem::exists(db_path_, ec);
    if (exists && is_db_initialized(db_key_)) {
        return; // Already integrity-checked and schema-migrated in this process
    }
    if (!exists) {
        sqlite3* conn = open_connection(true);
        if (std::filesystem::exists(txlog_path_, ec)) {
            replay_txlog(conn);
        }
        sqlite3_close(conn);
        create_verified_snapshot();
        mark_db_initialized(db_key_, true);
        return;
    }
    auto [ok, _] = check_sqlite_integrity(db_path_);
    if (ok) {
        sqlite3* conn = open_connection(true);
        sqlite3_close(conn);
        mark_db_initialized(db_key_, true);
    } else {
        const auto heal = verify_and_heal();
        if (heal.healthy) mark_db_initialized(db_key_, true);
    }
}

void ProtectedDatabase::append_tx(const std::string& op, const nlohmann::json& payload) {
    append_tx_batch({{op, payload}});
}

void ProtectedDatabase::append_tx_batch(const std::vector<std::pair<std::string, nlohmann::json>>& entries) {
    if (entries.empty()) return;
    const std::string ts = utc_now_iso();
    std::ostringstream buf;
    for (const auto& [op, payload] : entries) {
        nlohmann::json rec = {{"ts", ts}, {"op", op}, {"payload", payload}};
        const std::string raw = rec.dump();
        const uLong crc = ::crc32(0L, reinterpret_cast<const Bytef*>(raw.data()), static_cast<uInt>(raw.size()));
        buf << std::hex << std::setw(8) << std::setfill('0') << crc << '|' << raw << '\n';
    }
    std::ofstream f(txlog_path_, std::ios::out | std::ios::app);
    f << buf.str();
    f.flush();
}

int ProtectedDatabase::replay_txlog(sqlite3* conn) {
    std::error_code ec;
    if (!std::filesystem::exists(txlog_path_, ec)) return 0;
    std::ifstream f(txlog_path_);
    std::string line;
    int applied = 0;
    SqliteTxGuard tx(conn);
    while (std::getline(f, line)) {
        if (line.empty()) continue;
        const auto sep = line.find('|');
        if (sep == std::string::npos) continue;
        const std::string crc_hex = line.substr(0, sep);
        const std::string raw = line.substr(sep + 1);
        const uLong calc = ::crc32(0L, reinterpret_cast<const Bytef*>(raw.data()), static_cast<uInt>(raw.size()));
        std::ostringstream oss;
        oss << std::hex << std::setw(8) << std::setfill('0') << calc;
        if (crc_hex != oss.str()) continue;
        try {
            const auto rec = nlohmann::json::parse(raw);
            const std::string op = rec.value("op", "");
            const auto& p = rec["payload"];
            if (op == "upsert_synced_file") {
                apply_upsert_synced_file(conn, row_from_json(p));
                ++applied;
            } else if (op == "upsert_pulled_remote") {
                PulledRemoteRow pr;
                pr.remote_id = p.value("remote_id", "");
                pr.remote_path = p.value("remote_path", "");
                pr.md5 = p.value("md5", "");
                pr.size_bytes = p.value("size_bytes", std::int64_t{0});
                pr.modified_time = p.value("modified_time", "");
                pr.synced_at = p.value("synced_at", "");
                apply_upsert_pulled_remote(conn, pr);
                ++applied;
            } else if (op == "upsert_contact_lid") {
                ContactLidRow cr;
                cr.jid = p.value("jid", "");
                cr.display_name = p.value("display_name", "");
                cr.phone = p.value("phone", "");
                cr.lid = p.value("lid", "");
                cr.source = p.value("source", "");
                cr.updated_at = p.value("updated_at", "");
                apply_upsert_contact_lid(conn, cr);
                ++applied;
            } else if (op == "set_meta") {
                sqlite3_stmt* st = nullptr;
                sqlite3_prepare_v2(conn,
                                   "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value;",
                                   -1, &st, nullptr);
                const std::string k = p.value("key", "");
                const std::string v = p.value("value", "");
                sqlite3_bind_text(st, 1, k.c_str(), -1, SQLITE_TRANSIENT);
                sqlite3_bind_text(st, 2, v.c_str(), -1, SQLITE_TRANSIENT);
                sqlite3_step(st);
                sqlite3_finalize(st);
                ++applied;
            }
        } catch (...) {
        }
    }
    tx.commit();
    return applied;
}

void ProtectedDatabase::apply_upsert_synced_file(sqlite3* conn, const SyncedFileRow& row) {
    static constexpr const char* kSql =
        "INSERT INTO synced_files ("
        "file_key, rel_path, file_name, chat_id, chat_name, category, month, timestamp_ms, date_time, "
        "size_bytes, direction, sender_jid, mime_type, caption, media_hash, message_id, duration_sec, "
        "width, height, drive_file_id, drive_md5, drive_web_link, drive_parent_id, local_path, updated_at, "
        "synced_from_pending_at"
        ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(file_key) DO UPDATE SET "
        "rel_path=excluded.rel_path, file_name=excluded.file_name, chat_id=excluded.chat_id, "
        "chat_name=excluded.chat_name, category=excluded.category, month=excluded.month, "
        "timestamp_ms=excluded.timestamp_ms, date_time=excluded.date_time, size_bytes=excluded.size_bytes, "
        "direction=excluded.direction, sender_jid=excluded.sender_jid, mime_type=excluded.mime_type, "
        "caption=excluded.caption, media_hash=excluded.media_hash, message_id=excluded.message_id, "
        "duration_sec=excluded.duration_sec, width=excluded.width, height=excluded.height, "
        "drive_file_id=excluded.drive_file_id, drive_md5=excluded.drive_md5, "
        "drive_web_link=excluded.drive_web_link, drive_parent_id=excluded.drive_parent_id, "
        "local_path=excluded.local_path, updated_at=excluded.updated_at, "
        "synced_from_pending_at=COALESCE(NULLIF(excluded.synced_from_pending_at, ''), synced_files.synced_from_pending_at);";

    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, kSql, -1, &st, nullptr) != SQLITE_OK) {
        throw std::runtime_error(sqlite3_errmsg(conn));
    }
    const std::string upd = row.updated_at.empty() ? utc_now_iso() : row.updated_at;
    sqlite3_bind_text(st, 1, row.file_key.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 2, row.rel_path.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 3, row.file_name.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 4, row.chat_id.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 5, row.chat_name.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 6, row.category.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 7, row.month.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_int64(st, 8, row.timestamp_ms);
    sqlite3_bind_text(st, 9, row.date_time.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_int64(st, 10, row.size_bytes);
    sqlite3_bind_text(st, 11, row.direction.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 12, row.sender_jid.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 13, row.mime_type.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 14, row.caption.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 15, row.media_hash.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 16, row.message_id.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_int64(st, 17, row.duration_sec);
    sqlite3_bind_int64(st, 18, row.width);
    sqlite3_bind_int64(st, 19, row.height);
    sqlite3_bind_text(st, 20, row.drive_file_id.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 21, row.drive_md5.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 22, row.drive_web_link.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 23, row.drive_parent_id.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 24, row.local_path.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 25, upd.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 26, row.synced_from_pending_at.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_step(st);
    sqlite3_finalize(st);
}

void ProtectedDatabase::apply_upsert_pulled_remote(sqlite3* conn, const PulledRemoteRow& row) {
    static constexpr const char* kSql =
        "INSERT INTO pulled_remote(remote_id, remote_path, md5, size_bytes, modified_time, synced_at) "
        "VALUES (?,?,?,?,?,?) ON CONFLICT(remote_id) DO UPDATE SET "
        "remote_path=excluded.remote_path, md5=excluded.md5, size_bytes=excluded.size_bytes, "
        "modified_time=excluded.modified_time, synced_at=excluded.synced_at;";
    sqlite3_stmt* st = nullptr;
    sqlite3_prepare_v2(conn, kSql, -1, &st, nullptr);
    const std::string sat = row.synced_at.empty() ? utc_now_iso() : row.synced_at;
    sqlite3_bind_text(st, 1, row.remote_id.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 2, row.remote_path.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 3, row.md5.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_int64(st, 4, row.size_bytes);
    sqlite3_bind_text(st, 5, row.modified_time.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 6, sat.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_step(st);
    sqlite3_finalize(st);
}

void ProtectedDatabase::apply_upsert_contact_lid(sqlite3* conn, const ContactLidRow& row) {
    static constexpr const char* kSql =
        "INSERT INTO contacts_lid(jid, display_name, phone, lid, source, updated_at) "
        "VALUES (?,?,?,?,?,?) ON CONFLICT(jid) DO UPDATE SET "
        "display_name=excluded.display_name, phone=excluded.phone, lid=excluded.lid, "
        "source=excluded.source, updated_at=excluded.updated_at;";
    sqlite3_stmt* st = nullptr;
    sqlite3_prepare_v2(conn, kSql, -1, &st, nullptr);
    const std::string upd = row.updated_at.empty() ? utc_now_iso() : row.updated_at;
    sqlite3_bind_text(st, 1, row.jid.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 2, row.display_name.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 3, row.phone.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 4, row.lid.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 5, row.source.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_bind_text(st, 6, upd.c_str(), -1, SQLITE_TRANSIENT);
    sqlite3_step(st);
    sqlite3_finalize(st);
}

void ProtectedDatabase::upsert_synced_file(const SyncedFileRow& row) {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    append_tx("upsert_synced_file", row_to_json(row));
    sqlite3* conn = open_connection();
    try {
        SqliteTxGuard tx(conn);
        apply_upsert_synced_file(conn, row);
        tx.commit();
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
}

void ProtectedDatabase::upsert_synced_files_batch(const std::vector<SyncedFileRow>& rows) {
    if (rows.empty()) return;
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<std::pair<std::string, nlohmann::json>> tx_entries;
    tx_entries.reserve(rows.size());
    for (const auto& r : rows) tx_entries.emplace_back("upsert_synced_file", row_to_json(r));
    append_tx_batch(tx_entries);
    sqlite3* conn = open_connection();
    try {
        SqliteTxGuard tx(conn);
        for (const auto& r : rows) apply_upsert_synced_file(conn, r);
        tx.commit();
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
}

int ProtectedDatabase::prune_stale_rows(const std::set<std::string>& valid_keys) {
    if (valid_keys.empty()) return 0;
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    sqlite3* conn = open_connection();
    std::vector<std::string> to_delete;
    try {
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn, "SELECT file_key FROM synced_files;", -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                const unsigned char* p = sqlite3_column_text(st, 0);
                const std::string k = p ? std::string(reinterpret_cast<const char*>(p)) : std::string{};
                if (!valid_keys.contains(k)) to_delete.push_back(k);
            }
            sqlite3_finalize(st);
        }
        if (!to_delete.empty()) {
            SqliteTxGuard tx(conn);
            sqlite3_stmt* del = nullptr;
            if (sqlite3_prepare_v2(conn, "DELETE FROM synced_files WHERE file_key = ?;", -1, &del, nullptr) == SQLITE_OK) {
                for (const auto& k : to_delete) {
                    sqlite3_reset(del);
                    sqlite3_bind_text(del, 1, k.c_str(), -1, SQLITE_TRANSIENT);
                    sqlite3_step(del);
                }
                sqlite3_finalize(del);
            }
            tx.commit();
        }
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
    return static_cast<int>(to_delete.size());
}

void ProtectedDatabase::upsert_pulled_remote(const PulledRemoteRow& row) {
    upsert_pulled_remotes_batch({row});
}

void ProtectedDatabase::upsert_pulled_remotes_batch(const std::vector<PulledRemoteRow>& rows) {
    if (rows.empty()) return;
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<std::pair<std::string, nlohmann::json>> tx_entries;
    tx_entries.reserve(rows.size());
    for (const auto& row : rows) {
        tx_entries.emplace_back("upsert_pulled_remote", nlohmann::json{
            {"remote_id", row.remote_id},
            {"remote_path", row.remote_path},
            {"md5", row.md5},
            {"size_bytes", row.size_bytes},
            {"modified_time", row.modified_time},
            {"synced_at", row.synced_at},
        });
    }
    append_tx_batch(tx_entries);
    sqlite3* conn = open_connection();
    try {
        SqliteTxGuard tx(conn);
        for (const auto& row : rows) apply_upsert_pulled_remote(conn, row);
        tx.commit();
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
}

void ProtectedDatabase::upsert_contact_lid(const ContactLidRow& row) {
    upsert_contacts_lid_batch({row});
}

void ProtectedDatabase::upsert_contacts_lid_batch(const std::vector<ContactLidRow>& rows) {
    if (rows.empty()) return;
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<std::pair<std::string, nlohmann::json>> tx_entries;
    tx_entries.reserve(rows.size());
    for (const auto& row : rows) {
        tx_entries.emplace_back("upsert_contact_lid", nlohmann::json{
            {"jid", row.jid},
            {"display_name", row.display_name},
            {"phone", row.phone},
            {"lid", row.lid},
            {"source", row.source},
            {"updated_at", row.updated_at},
        });
    }
    append_tx_batch(tx_entries);
    sqlite3* conn = open_connection();
    try {
        SqliteTxGuard tx(conn);
        for (const auto& row : rows) apply_upsert_contact_lid(conn, row);
        tx.commit();
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
}

void ProtectedDatabase::set_meta(const std::string& key, const std::string& value) {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    append_tx("set_meta", {{"key", key}, {"value", value}});
    sqlite3* conn = open_connection();
    try {
        SqliteTxGuard tx(conn);
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(conn,
                               "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value;",
                               -1, &st, nullptr) == SQLITE_OK) {
            sqlite3_bind_text(st, 1, key.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 2, value.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_step(st);
            sqlite3_finalize(st);
        }
        tx.commit();
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
}

std::string ProtectedDatabase::get_meta(const std::string& key, const std::string& def) const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    std::string out = def;
    if (sqlite3_prepare_v2(conn, "SELECT value FROM meta WHERE key=?;", -1, &st, nullptr) == SQLITE_OK) {
        sqlite3_bind_text(st, 1, key.c_str(), -1, SQLITE_TRANSIENT);
        if (sqlite3_step(st) == SQLITE_ROW) out = col_text(st, 0);
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

DbStats ProtectedDatabase::get_stats() const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    DbStats s;
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, "SELECT COUNT(*), COALESCE(SUM(size_bytes), 0) FROM synced_files;", -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) {
            s.synced_files = sqlite3_column_int64(st, 0);
            s.total_bytes = sqlite3_column_int64(st, 1);
        }
        sqlite3_finalize(st);
    }
    if (sqlite3_prepare_v2(conn, "SELECT COUNT(DISTINCT chat_name) FROM synced_files WHERE chat_name != '';", -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) s.chat_count = sqlite3_column_int64(st, 0);
        sqlite3_finalize(st);
    }
    if (sqlite3_prepare_v2(conn, "SELECT COUNT(*) FROM pulled_remote;", -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) s.pulled_remote = sqlite3_column_int64(st, 0);
        sqlite3_finalize(st);
    }
    const std::string p_sql = std::string("SELECT COUNT(*) FROM synced_files WHERE ") + kPendingWhereClause + ";";
    if (sqlite3_prepare_v2(conn, p_sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) s.pending_files = sqlite3_column_int64(st, 0);
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    std::error_code ec;
    for (const auto& entry : std::filesystem::directory_iterator(snapshots_dir_, ec)) {
        if (entry.path().extension() == ".sqlite") ++s.snapshot_count;
    }
    return s;
}

std::vector<std::pair<std::string, int>> ProtectedDatabase::get_chat_counts() const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<std::pair<std::string, int>> out;
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    const char* sql =
        "SELECT COALESCE(NULLIF(chat_name, ''), '_Pending_Next_Backup') AS cname, COUNT(*) AS cnt "
        "FROM synced_files GROUP BY cname ORDER BY cname COLLATE NOCASE ASC;";
    if (sqlite3_prepare_v2(conn, sql, -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            out.emplace_back(col_text(st, 0), sqlite3_column_int(st, 1));
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

std::vector<std::pair<std::string, int>> ProtectedDatabase::get_pending_bucket_counts() const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<std::pair<std::string, int>> out;
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    const std::string sql =
        std::string("SELECT COALESCE(NULLIF(chat_name, ''), '_Pending_Next_Backup') AS cname, COUNT(*) AS cnt "
                    "FROM synced_files WHERE ") +
        kPendingWhereClause +
        " GROUP BY cname ORDER BY cname COLLATE NOCASE ASC;";
    if (sqlite3_prepare_v2(conn, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            out.emplace_back(col_text(st, 0), sqlite3_column_int(st, 1));
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

std::vector<SyncedFileRow> ProtectedDatabase::query_explorer_files(const std::string& chat_name,
                                                                   const std::string& search_text) const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<SyncedFileRow> out;
    sqlite3* conn = open_connection();
    std::string sql =
        "SELECT file_key, rel_path, file_name, chat_id, chat_name, category, month, "
        "timestamp_ms, date_time, size_bytes, direction, sender_jid, mime_type, caption, "
        "media_hash, message_id, duration_sec, width, height, drive_file_id, drive_md5, "
        "drive_web_link, drive_parent_id, local_path, updated_at, synced_from_pending_at FROM synced_files";
    std::vector<std::string> clauses;
    std::vector<std::string> binds;
    if (!chat_name.empty() && chat_name != "__ALL__") {
        clauses.push_back("COALESCE(NULLIF(chat_name, ''), '_Pending_Next_Backup') = ?");
        binds.push_back(chat_name);
    }
    if (!search_text.empty()) {
        clauses.push_back(
            "(file_name LIKE ? OR chat_name LIKE ? OR category LIKE ? OR date_time LIKE ? "
            "OR caption LIKE ? OR synced_from_pending_at LIKE ?)");
        const std::string like = "%" + search_text + "%";
        for (int i = 0; i < 6; ++i) binds.push_back(like);
    }
    if (!clauses.empty()) {
        sql += " WHERE ";
        for (size_t i = 0; i < clauses.size(); ++i) {
            if (i) sql += " AND ";
            sql += clauses[i];
        }
    }
    sql += " ORDER BY timestamp_ms DESC, file_name ASC;";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
        for (size_t i = 0; i < binds.size(); ++i) {
            sqlite3_bind_text(st, static_cast<int>(i + 1), binds[i].c_str(), -1, SQLITE_TRANSIENT);
        }
        while (sqlite3_step(st) == SQLITE_ROW) {
            out.push_back(row_from_stmt(st));
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

std::vector<SyncedFileRow> ProtectedDatabase::query_pending_files(const std::string& bucket,
                                                                  const std::string& search_text) const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<SyncedFileRow> out;
    sqlite3* conn = open_connection();
    std::string sql =
        "SELECT file_key, rel_path, file_name, chat_id, chat_name, category, month, "
        "timestamp_ms, date_time, size_bytes, direction, sender_jid, mime_type, caption, "
        "media_hash, message_id, duration_sec, width, height, drive_file_id, drive_md5, "
        "drive_web_link, drive_parent_id, local_path, updated_at, synced_from_pending_at FROM synced_files WHERE ";
    sql += kPendingWhereClause;
    std::vector<std::string> binds;
    if (!bucket.empty() && bucket != "__ALL__") {
        sql += " AND COALESCE(NULLIF(chat_name, ''), '_Pending_Next_Backup') = ?";
        binds.push_back(bucket);
    }
    if (!search_text.empty()) {
        sql += " AND (file_name LIKE ? OR chat_name LIKE ? OR category LIKE ? OR date_time LIKE ? OR caption LIKE ?)";
        const std::string like = "%" + search_text + "%";
        for (int i = 0; i < 5; ++i) binds.push_back(like);
    }
    sql += " ORDER BY timestamp_ms DESC, file_name ASC;";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
        for (size_t i = 0; i < binds.size(); ++i) {
            sqlite3_bind_text(st, static_cast<int>(i + 1), binds[i].c_str(), -1, SQLITE_TRANSIENT);
        }
        while (sqlite3_step(st) == SQLITE_ROW) {
            out.push_back(row_from_stmt(st));
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

std::vector<SyncedFileRow> ProtectedDatabase::query_pending_drive_files() const {
    return query_pending_files("__ALL__", "");
}

std::map<std::string, std::pair<std::string, std::string>> ProtectedDatabase::query_existing_chat_states() const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::map<std::string, std::pair<std::string, std::string>> out;
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, "SELECT file_key, chat_name, synced_from_pending_at FROM synced_files;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            out[col_text(st, 0)] = {col_text(st, 1), col_text(st, 2)};
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

int ProtectedDatabase::update_chat_name_by_jid(const std::string& jid_or_bare, const std::string& new_chat_name) {
    if (jid_or_bare.empty() || new_chat_name.empty()) return 0;
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    const auto at = jid_or_bare.find('@');
    const std::string bare = (at != std::string::npos) ? jid_or_bare.substr(0, at) : jid_or_bare;
    const std::string full_s = bare + "@s.whatsapp.net";
    sqlite3* conn = open_connection();
    int changed = 0;
    try {
        SqliteTxGuard tx(conn);
        sqlite3_stmt* st = nullptr;
        const char* sql =
            "UPDATE synced_files SET chat_name = ?, updated_at = ? "
            "WHERE chat_id = ? OR chat_id = ? OR chat_id = ? OR chat_name = ? OR chat_name = ?;";
        if (sqlite3_prepare_v2(conn, sql, -1, &st, nullptr) == SQLITE_OK) {
            const std::string now = utc_now_iso();
            sqlite3_bind_text(st, 1, new_chat_name.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 2, now.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 3, jid_or_bare.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 4, bare.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 5, full_s.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 6, jid_or_bare.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_bind_text(st, 7, bare.c_str(), -1, SQLITE_TRANSIENT);
            sqlite3_step(st);
            changed = sqlite3_changes(conn);
            sqlite3_finalize(st);
        }
        tx.commit();
    } catch (...) {
        sqlite3_close(conn);
        throw;
    }
    sqlite3_close(conn);
    return changed;
}

std::vector<std::pair<std::string, std::string>> ProtectedDatabase::query_pulled_remote_md5s() const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<std::pair<std::string, std::string>> out;
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(conn, "SELECT remote_id, md5 FROM pulled_remote;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            out.emplace_back(col_text(st, 0), col_text(st, 1));
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

std::vector<ContactLidRow> ProtectedDatabase::query_contacts_lid(const std::string& filter) const {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    std::vector<ContactLidRow> out;
    sqlite3* conn = open_connection();
    sqlite3_stmt* st = nullptr;
    const char* sql = "SELECT jid, display_name, phone, lid, source, updated_at FROM contacts_lid ORDER BY display_name COLLATE NOCASE ASC;";
    if (sqlite3_prepare_v2(conn, sql, -1, &st, nullptr) == SQLITE_OK) {
        std::string low_f = filter;
        std::transform(low_f.begin(), low_f.end(), low_f.begin(), ::tolower);
        while (sqlite3_step(st) == SQLITE_ROW) {
            ContactLidRow r;
            r.jid = col_text(st, 0);
            r.display_name = col_text(st, 1);
            r.phone = col_text(st, 2);
            r.lid = col_text(st, 3);
            r.source = col_text(st, 4);
            r.updated_at = col_text(st, 5);
            if (!low_f.empty()) {
                std::string hay = r.jid + " " + r.display_name + " " + r.lid;
                std::transform(hay.begin(), hay.end(), hay.begin(), ::tolower);
                if (hay.find(low_f) == std::string::npos) continue;
            }
            out.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }
    sqlite3_close(conn);
    return out;
}

std::filesystem::path ProtectedDatabase::create_verified_snapshot() {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    auto [ok, _] = check_sqlite_integrity(db_path_);
    if (!ok) return {};

    const auto snap_path = snapshots_dir_ / ("vault_index_" + utc_stamp() + ".sqlite");
    const auto tmp_path = std::filesystem::path(snap_path.string() + ".tmp");

    sqlite3* src = nullptr;
    sqlite3* dst = nullptr;
    if (sqlite3_open(db_path_.string().c_str(), &src) != SQLITE_OK) {
        if (src) sqlite3_close(src);
        return {};
    }
    sqlite3_busy_timeout(src, 15000);
    if (sqlite3_open(tmp_path.string().c_str(), &dst) != SQLITE_OK) {
        if (dst) sqlite3_close(dst);
        sqlite3_close(src);
        return {};
    }
    sqlite3_busy_timeout(dst, 15000);
    sqlite3_backup* b = sqlite3_backup_init(dst, "main", src, "main");
    if (b) {
        int rc = SQLITE_OK;
        do {
            rc = sqlite3_backup_step(b, 256);
            if (rc == SQLITE_BUSY || rc == SQLITE_LOCKED) {
                sqlite3_sleep(50);
            }
        } while (rc == SQLITE_OK || rc == SQLITE_BUSY || rc == SQLITE_LOCKED);
        sqlite3_backup_finish(b);
    }
    sqlite3_close(dst);
    sqlite3_close(src);

    auto [snap_ok, __] = check_sqlite_integrity(tmp_path);
    if (!snap_ok) {
        std::error_code ec;
        std::filesystem::remove(tmp_path, ec);
        return {};
    }
    std::error_code ec;
    std::filesystem::rename(tmp_path, snap_path, ec);
    const std::string sha = sha256_file_hex(snap_path);
    std::ofstream sf(snap_path.string() + ".sha256");
    sf << sha;
    sf.close();

    std::vector<std::filesystem::path> snaps;
    for (const auto& entry : std::filesystem::directory_iterator(snapshots_dir_, ec)) {
        if (entry.path().extension() == ".sqlite") snaps.push_back(entry.path());
    }
    std::sort(snaps.begin(), snaps.end());
    while (static_cast<int>(snaps.size()) > max_snapshots_) {
        std::filesystem::remove(snaps.front(), ec);
        std::filesystem::remove(snaps.front().string() + ".sha256", ec);
        snaps.erase(snaps.begin());
    }
    return snap_path;
}

HealResult ProtectedDatabase::verify_and_heal() {
    std::lock_guard<std::recursive_mutex> lock(*mu_);
    HealResult res;
    auto [ok, msg] = check_sqlite_integrity(db_path_);
    if (ok) {
        create_verified_snapshot();
        mark_db_initialized(db_key_, true);
        res.healthy = true;
        res.healed = false;
        res.detail = "PRAGMA integrity_check = ok";
        return res;
    }
    mark_db_initialized(db_key_, false);
    res.previous_error = msg;
    const std::string stamp = utc_stamp();
    std::error_code ec;
    for (const char* suf : {"", "-wal", "-shm"}) {
        const auto p = std::filesystem::path(db_path_.string() + suf);
        if (std::filesystem::exists(p, ec)) {
            std::filesystem::rename(p, quarantine_dir_ / ("corrupt_" + stamp + "_" + p.filename().string()), ec);
        }
    }

    std::vector<std::filesystem::path> snaps;
    for (const auto& entry : std::filesystem::directory_iterator(snapshots_dir_, ec)) {
        if (entry.path().extension() == ".sqlite") snaps.push_back(entry.path());
    }
    std::sort(snaps.begin(), snaps.end(), std::greater<>());
    for (const auto& sp : snaps) {
        const auto sha_p = std::filesystem::path(sp.string() + ".sha256");
        if (std::filesystem::exists(sha_p, ec)) {
            std::ifstream sf(sha_p);
            std::string expected;
            sf >> expected;
            if (sha256_file_hex(sp) != expected) continue;
        }
        auto [s_ok, __] = check_sqlite_integrity(sp);
        if (s_ok) {
            std::filesystem::copy_file(sp, db_path_, std::filesystem::copy_options::overwrite_existing, ec);
            res.restored_snapshot = sp.filename().string();
            break;
        }
    }

    sqlite3* conn = open_connection(true);
    res.replayed_transactions = replay_txlog(conn);
    sqlite3_close(conn);

    auto [post_ok, post_msg] = check_sqlite_integrity(db_path_);
    res.healthy = post_ok;
    res.healed = post_ok;
    if (post_ok) {
        create_verified_snapshot();
        mark_db_initialized(db_key_, true);
    }
    res.detail = "Healed via " +
                 (res.restored_snapshot.empty() ? std::string("fresh rebuild") : ("snapshot " + res.restored_snapshot)) +
                 " + " + std::to_string(res.replayed_transactions) + " txlog entries (" + post_msg + ")";
    return res;
}

} // namespace wvs
