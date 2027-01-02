#pragma once

#include <cstdint>
#include <filesystem>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include <nlohmann/json.hpp>
#include <sqlite3.h>

namespace wvs {

struct SyncedFileRow {
    std::string file_key;
    std::string rel_path;
    std::string file_name;
    std::string chat_id;
    std::string chat_name;
    std::string category;
    std::string month;
    std::int64_t timestamp_ms = 0;
    std::string date_time;
    std::int64_t size_bytes = 0;
    std::string direction;
    std::string sender_jid;
    std::string mime_type;
    std::string caption;
    std::string media_hash;
    std::string message_id;
    std::int64_t duration_sec = 0;
    std::int64_t width = 0;
    std::int64_t height = 0;
    std::string drive_file_id;
    std::string drive_md5;
    std::string drive_web_link;
    std::string drive_parent_id;
    std::string local_path;
    std::string updated_at;
    std::string synced_from_pending_at;
};

struct PulledRemoteRow {
    std::string remote_id;
    std::string remote_path;
    std::string md5;
    std::int64_t size_bytes = 0;
    std::string modified_time;
    std::string synced_at;
};

struct ContactLidRow {
    std::string jid;
    std::string display_name;
    std::string phone;
    std::string lid;
    std::string source;
    std::string updated_at;
};

struct DbStats {
    std::int64_t synced_files = 0;
    std::int64_t total_bytes = 0;
    std::int64_t chat_count = 0;
    std::int64_t pulled_remote = 0;
    std::int64_t snapshot_count = 0;
    std::int64_t pending_files = 0;
};

struct HealResult {
    bool healthy = false;
    bool healed = false;
    std::string previous_error;
    std::string restored_snapshot;
    int replayed_transactions = 0;
    std::string detail;
};

bool is_pending_chat_name(const std::string& chat_name);
std::string sha256_file_hex(const std::filesystem::path& path);
std::pair<bool, std::string> check_sqlite_integrity(const std::filesystem::path& db_path);
void ensure_state_schema(sqlite3* conn);

class ProtectedDatabase {
public:
    explicit ProtectedDatabase(const std::filesystem::path& state_dir,
                               const std::string& db_name = "vault_index.sqlite",
                               int max_snapshots = 5);

    const std::filesystem::path& state_dir() const { return state_dir_; }
    const std::filesystem::path& db_path() const { return db_path_; }
    const std::filesystem::path& txlog_path() const { return txlog_path_; }

    void upsert_synced_file(const SyncedFileRow& row);
    void upsert_synced_files_batch(const std::vector<SyncedFileRow>& rows);
    int prune_stale_rows(const std::set<std::string>& valid_keys);
    void upsert_pulled_remote(const PulledRemoteRow& row);
    void upsert_pulled_remotes_batch(const std::vector<PulledRemoteRow>& rows);
    void upsert_contact_lid(const ContactLidRow& row);
    void upsert_contacts_lid_batch(const std::vector<ContactLidRow>& rows);
    int update_chat_name_by_jid(const std::string& jid_or_bare, const std::string& new_chat_name);
    void set_meta(const std::string& key, const std::string& value);
    std::string get_meta(const std::string& key, const std::string& def = "") const;

    DbStats get_stats() const;
    std::vector<std::pair<std::string, int>> get_chat_counts() const;
    std::vector<std::pair<std::string, int>> get_pending_bucket_counts() const;
    std::vector<SyncedFileRow> query_explorer_files(const std::string& chat_name = "",
                                                    const std::string& search_text = "") const;
    std::vector<SyncedFileRow> query_pending_files(const std::string& bucket = "__ALL__",
                                                   const std::string& search_text = "") const;
    std::vector<SyncedFileRow> query_pending_drive_files() const;
    std::map<std::string, std::pair<std::string, std::string>> query_existing_chat_states() const;
    std::vector<std::pair<std::string, std::string>> query_pulled_remote_md5s() const;
    std::vector<ContactLidRow> query_contacts_lid(const std::string& filter = "") const;

    std::filesystem::path create_verified_snapshot();
    HealResult verify_and_heal();
    int replay_txlog(sqlite3* conn);

private:
    sqlite3* open_connection(bool run_schema = false) const;
    void ensure_healthy_on_init();
    void append_tx(const std::string& op, const nlohmann::json& payload);
    void append_tx_batch(const std::vector<std::pair<std::string, nlohmann::json>>& entries);
    void apply_upsert_synced_file(sqlite3* conn, const SyncedFileRow& row);
    void apply_upsert_pulled_remote(sqlite3* conn, const PulledRemoteRow& row);
    void apply_upsert_contact_lid(sqlite3* conn, const ContactLidRow& row);

    std::filesystem::path state_dir_;
    std::filesystem::path db_path_;
    std::filesystem::path txlog_path_;
    std::filesystem::path snapshots_dir_;
    std::filesystem::path quarantine_dir_;
    std::string db_key_;
    int max_snapshots_;
    std::shared_ptr<std::recursive_mutex> mu_;
};

} // namespace wvs
