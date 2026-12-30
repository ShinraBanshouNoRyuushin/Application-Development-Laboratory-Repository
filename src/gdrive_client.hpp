#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include <nlohmann/json.hpp>

namespace wvs {

struct DriveFileMeta {
    std::string id;
    std::string name;
    std::string mime_type;
    std::int64_t size_bytes = 0;
    std::string md5_checksum;
    std::string modified_time;
    std::string web_view_link;
    std::vector<std::string> parents;
    std::string rel_path;
};

std::string parse_drive_folder_id(const std::string& raw);
std::string drive_folder_web_url(const std::string& folder_id);
std::string drive_file_web_url(const std::string& file_id);
std::pair<std::string, std::string> generate_pkce_pair();
std::pair<std::string, std::string> load_client_secrets_json(const std::filesystem::path& path);

class GDriveClient {
public:
    GDriveClient(std::string client_id, std::string client_secret, std::filesystem::path token_path);

    bool is_authorized() const;
    void disconnect();

    nlohmann::json authorize_interactive(int timeout_sec = 180);
    std::string ensure_access_token();

    nlohmann::json get_about();
    DriveFileMeta get_file_meta(const std::string& file_id);
    std::vector<DriveFileMeta> list_children(const std::string& folder_id, bool folders_only = false);
    std::vector<DriveFileMeta> walk_folder_files(const std::string& root_folder_id,
                                                 std::function<void(const std::string&)> progress_cb = nullptr,
                                                 const std::atomic<bool>* stop_flag = nullptr);
    std::string ensure_folder_path(const std::string& root_folder_id, const std::vector<std::string>& path_parts);
    DriveFileMeta copy_file_server_side(const std::string& file_id,
                                        const std::string& dest_parent_id,
                                        const std::string& new_name = "");
    DriveFileMeta move_file_server_side(const std::string& file_id,
                                        const std::string& new_parent_id,
                                        const std::string& old_parent_id = "",
                                        const std::string& new_name = "");
    std::filesystem::path download_file(const std::string& file_id, const std::filesystem::path& dest_path);
    DriveFileMeta upload_small_file(const std::filesystem::path& local_path,
                                    const std::string& parent_id,
                                    const std::string& remote_name = "",
                                    const std::string& existing_file_id = "");

private:
    struct HttpResponse {
        int status = 0;
        std::string body;
    };

    void load_token();
    void save_token();
    HttpResponse http_request(const std::wstring& host,
                              const std::wstring& method,
                              const std::wstring& path_and_query,
                              const std::vector<std::pair<std::wstring, std::wstring>>& headers,
                              const std::string& body);
    nlohmann::json post_form(const std::wstring& host,
                             const std::wstring& path,
                             const std::vector<std::pair<std::string, std::string>>& fields);
    nlohmann::json request_json(const std::wstring& method,
                                const std::string& path,
                                const std::vector<std::pair<std::string, std::string>>& query = {},
                                const nlohmann::json* body = nullptr,
                                int retries = 5);

    std::string client_id_;
    std::string client_secret_;
    std::filesystem::path token_path_;
    mutable std::recursive_mutex mu_;
    std::map<std::pair<std::string, std::string>, std::string> folder_cache_;
    nlohmann::json token_;
};

} // namespace wvs
