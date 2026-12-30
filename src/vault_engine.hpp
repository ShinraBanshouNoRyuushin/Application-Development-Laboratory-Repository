#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include <nlohmann/json.hpp>

#include "db_guard.hpp"
#include "gdrive_client.hpp"
#include "trace_logger.hpp"

namespace wvs {

struct SyncSummary {
    bool cancelled = false;
    int total = 0;
    int copied = 0;
    int skipped = 0;
    int errors = 0;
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
std::filesystem::path get_gdrive_token_path(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});

GDriveClient build_gdrive_client(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});
ProtectedDatabase get_protected_db(const nlohmann::json& cfg, const std::filesystem::path& base_dir = {});

std::string sanitize_folder_name(const std::string& name);
std::string detect_category(const std::string& rel_path, const std::string& file_name);

std::map<std::string, std::string> load_wa_contacts_map(const std::filesystem::path& wa_db_path,
                                                        const nlohmann::json& custom_map);
std::map<std::string, MediaIndexEntry> build_msgstore_media_index(const std::filesystem::path& msgstore_path,
                                                                  const std::map<std::string, std::string>& contacts_map,
                                                                  TraceLogger* logger = nullptr);

SyncSummary sync_google_drive_vault(
    const nlohmann::json& cfg,
    TraceLogger* logger = nullptr,
    std::function<void(int done, int total, const std::string& msg, double eta_sec)> progress_cb = nullptr,
    const std::atomic<bool>* stop_flag = nullptr,
    const std::filesystem::path& base_dir = {});

int recategorize_google_drive_vault(const nlohmann::json& cfg,
                                    TraceLogger* logger = nullptr,
                                    const std::atomic<bool>* stop_flag = nullptr,
                                    const std::filesystem::path& base_dir = {});

std::filesystem::path download_drive_file_for_preview(const nlohmann::json& cfg,
                                                      const std::string& drive_file_id,
                                                      const std::string& file_name,
                                                      const std::filesystem::path& base_dir = {});

} // namespace wvs
