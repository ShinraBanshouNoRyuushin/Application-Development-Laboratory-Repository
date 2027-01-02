#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include <nlohmann/json.hpp>

#include "db_guard.hpp"
#include "gdrive_client.hpp"
#include "trace_logger.hpp"

namespace wvs {

struct IndexSummary {
    bool cancelled = false;
    int total = 0;
    int indexed = 0;
    int unchanged = 0;
    int errors = 0;
    int databases_processed = 0;
};

struct MediaIndexEntry {
    std::string chat_id;
    std::string chat_name;
    std::int64_t timestamp_ms = 0;
    std::string date_time;
    std::string month;
    std::string direction;
    std::string sender_jid;
    std::string mime_type;
    std::string caption;
    std::string media_hash;
    std::string message_id;
    std::int64_t duration_sec = 0;
    std::int64_t width = 0;
    std::int64_t height = 0;
    std::int64_t file_size = 0;
};

struct NotifMediaEvent {
    std::int64_t ts_ms = 0;
    std::string chat_name;
    std::string sender;
    std::string category;
    std::string text;
};

struct MediaMatchBundle {
    std::map<std::string, MediaIndexEntry> by_name;
    std::map<std::string, MediaIndexEntry> by_stem;
    std::unordered_map<std::int64_t, std::vector<MediaIndexEntry>> by_size;
    std::vector<ContactLidRow> discovered_contacts;
    std::int64_t max_msgstore_ts_ms = 0;
};

nlohmann::json default_config();
std::filesystem::path get_app_base_dir();
std::filesystem::path get_config_path(const std::filesystem::path& base_dir = {});
nlohmann::json load_config(const std::filesystem::path& config_path = {});
std::filesystem::path save_config(const nlohmann::json& cfg, const std::filesystem::path& config_path = {});

std::filesystem::path get_local_cache_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
std::filesystem::path get_state_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
std::filesystem::path get_staging_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
std::filesystem::path get_preview_cache_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
std::filesystem::path get_default_download_dir(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
std::filesystem::path get_gdrive_token_path(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});

GDriveClient build_gdrive_client(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
ProtectedDatabase get_protected_db(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});

std::string local_now_str();
std::string sanitize_folder_name(const std::string& name);
std::string detect_category(const std::string& rel_path, const std::string& file_name);
std::string resolve_download_subfolder(const SyncedFileRow& row, bool create_subfolders);
std::filesystem::path find_existing_local_or_cached_file(const nlohmann::json& cfg,
                                                         const SyncedFileRow& row,
                                                         const std::filesystem::path& base_dir = {});
std::filesystem::path save_vault_file_to_downloads(const nlohmann::json& cfg,
                                                   const SyncedFileRow& row,
                                                   const std::filesystem::path& base_dir = {});

std::map<std::string, std::string> load_wa_contacts_map(const std::filesystem::path& wa_db_path,
                                                        const nlohmann::json& custom_map);
std::map<std::string, std::string> parse_contacts_file(const std::filesystem::path& path);
std::vector<NotifMediaEvent> load_notif_events_file(const std::filesystem::path& path);
const NotifMediaEvent* match_notif_event(const std::vector<NotifMediaEvent>& events,
                                         const std::string& category,
                                         std::int64_t file_ts_ms,
                                         const std::string& file_name,
                                         std::int64_t max_window_ms = 180000LL);
void merge_msgstore_media_index(const std::filesystem::path& msgstore_path,
                                const std::map<std::string, std::string>& contacts_map,
                                std::map<std::string, MediaIndexEntry>& idx,
                                TraceLogger* logger = nullptr);

void merge_msgstore_media_index_bundle(const std::filesystem::path& msgstore_path,
                                       const std::map<std::string, std::string>& contacts_map,
                                       MediaMatchBundle& bundle,
                                       TraceLogger* logger = nullptr);

const MediaIndexEntry* lookup_media_entry(const MediaMatchBundle& bundle,
                                          const std::string& file_name,
                                          std::int64_t size_bytes,
                                          std::int64_t file_ts_ms,
                                          std::string* match_mode_out = nullptr);

// Read-only Master Folder indexer -> populates perpetual Anti-Corruption DB (zero media duplication, zero DB archiving)
IndexSummary index_google_drive_master(
    const nlohmann::json& cfg,
    TraceLogger* logger = nullptr,
    std::function<void(int done, int total, const std::string& msg, double eta_sec)> progress_cb = nullptr,
    const std::atomic<bool>* stop_flag = nullptr,
    const std::filesystem::path& base_dir = {});

// Purely local DB metadata re-resolution from all decrypted msgstore/wa DBs (zero Drive mutations)
int reresolve_pending_metadata(const nlohmann::json& cfg,
                               TraceLogger* logger = nullptr,
                               const std::atomic<bool>* stop_flag = nullptr,
                               const std::filesystem::path& base_dir = {});

std::filesystem::path download_drive_file_for_preview(const nlohmann::json& cfg,
                                                      const std::string& drive_file_id,
                                                      const std::string& file_name,
                                                      const std::filesystem::path& base_dir = {});

} // namespace wvs
