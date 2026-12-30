#include "gdrive_client.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <queue>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <thread>

#include <openssl/evp.h>
#include <openssl/rand.h>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <shellapi.h>
#include <winhttp.h>
#endif

namespace wvs {

namespace {

constexpr const char* kDriveScope = "https://www.googleapis.com/auth/drive";
constexpr const char* kFolderMime = "application/vnd.google-apps.folder";
constexpr const wchar_t* kOAuthAuthHost = L"accounts.google.com";
constexpr const wchar_t* kOAuthTokenHost = L"oauth2.googleapis.com";
constexpr const wchar_t* kApiHost = L"www.googleapis.com";
constexpr const wchar_t* kUserAgent = L"WhatsAppVaultStudio/3.2.2 (Cpp23; GoogleDriveAPIv3)";

std::string trim_copy(const std::string& s) {
    const auto b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const auto e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

std::wstring utf8_to_wide(const std::string& s) {
#ifdef _WIN32
    if (s.empty()) return {};
    int sz = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    std::wstring out(static_cast<size_t>(sz), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), out.data(), sz);
    return out;
#else
    return std::wstring(s.begin(), s.end());
#endif
}

std::string url_encode(const std::string& value) {
    std::ostringstream oss;
    oss << std::uppercase << std::hex;
    for (unsigned char c : value) {
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
            c == '-' || c == '_' || c == '.' || c == '~') {
            oss << static_cast<char>(c);
        } else {
            oss << '%' << std::setw(2) << std::setfill('0') << static_cast<int>(c);
        }
    }
    return oss.str();
}

std::string url_decode(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (size_t i = 0; i < s.size(); ++i) {
        if (s[i] == '%' && i + 2 < s.size()) {
            const int v = std::stoi(s.substr(i + 1, 2), nullptr, 16);
            out.push_back(static_cast<char>(v));
            i += 2;
        } else if (s[i] == '+') {
            out.push_back(' ');
        } else {
            out.push_back(s[i]);
        }
    }
    return out;
}

std::string build_query(const std::vector<std::pair<std::string, std::string>>& params) {
    std::ostringstream oss;
    bool first = true;
    for (const auto& [k, v] : params) {
        if (v.empty()) continue;
        if (!first) oss << '&';
        first = false;
        oss << url_encode(k) << '=' << url_encode(v);
    }
    return oss.str();
}

std::string base64url_encode(const unsigned char* data, size_t len) {
    static constexpr const char* kAlphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    std::string out;
    out.reserve(((len + 2) / 3) * 4);
    size_t i = 0;
    while (i + 3 <= len) {
        const std::uint32_t n = (static_cast<std::uint32_t>(data[i]) << 16) |
                                (static_cast<std::uint32_t>(data[i + 1]) << 8) |
                                static_cast<std::uint32_t>(data[i + 2]);
        out.push_back(kAlphabet[(n >> 18) & 63]);
        out.push_back(kAlphabet[(n >> 12) & 63]);
        out.push_back(kAlphabet[(n >> 6) & 63]);
        out.push_back(kAlphabet[n & 63]);
        i += 3;
    }
    if (i < len) {
        std::uint32_t n = static_cast<std::uint32_t>(data[i]) << 16;
        if (i + 1 < len) n |= static_cast<std::uint32_t>(data[i + 1]) << 8;
        out.push_back(kAlphabet[(n >> 18) & 63]);
        out.push_back(kAlphabet[(n >> 12) & 63]);
        if (i + 1 < len) out.push_back(kAlphabet[(n >> 6) & 63]);
    }
    return out;
}

std::string random_urlsafe(size_t bytes_len) {
    std::vector<unsigned char> buf(bytes_len);
    RAND_bytes(buf.data(), static_cast<int>(buf.size()));
    return base64url_encode(buf.data(), buf.size());
}

DriveFileMeta parse_file_meta(const nlohmann::json& j) {
    DriveFileMeta m;
    m.id = j.value("id", "");
    m.name = j.value("name", "");
    m.mime_type = j.value("mimeType", "");
    if (j.contains("size")) {
        if (j["size"].is_string()) {
            try { m.size_bytes = std::stoll(j["size"].get<std::string>()); } catch (...) {}
        } else if (j["size"].is_number_integer()) {
            m.size_bytes = j["size"].get<std::int64_t>();
        }
    }
    m.md5_checksum = j.value("md5Checksum", "");
    m.modified_time = j.value("modifiedTime", "");
    m.web_view_link = j.value("webViewLink", "");
    if (j.contains("parents") && j["parents"].is_array()) {
        for (const auto& p : j["parents"]) {
            if (p.is_string()) m.parents.push_back(p.get<std::string>());
        }
    }
    return m;
}

std::int64_t unix_now_sec() {
    return std::chrono::duration_cast<std::chrono::seconds>(
               std::chrono::system_clock::now().time_since_epoch())
        .count();
}

} // namespace

std::string parse_drive_folder_id(const std::string& raw) {
    const std::string s = trim_copy(raw);
    if (s.empty()) return {};
    static const std::regex kFolders(R"(/folders/([A-Za-z0-9_-]{10,}))");
    static const std::regex kFileD(R"(/file/d/([A-Za-z0-9_-]{10,}))");
    static const std::regex kQueryId(R"([?&]id=([A-Za-z0-9_-]{10,}))");
    std::smatch m;
    if (std::regex_search(s, m, kFolders)) return m[1].str();
    if (std::regex_search(s, m, kFileD)) return m[1].str();
    if (std::regex_search(s, m, kQueryId)) return m[1].str();
    return s;
}

std::string drive_folder_web_url(const std::string& folder_id) {
    const std::string fid = parse_drive_folder_id(folder_id);
    return fid.empty() ? std::string{} : ("https://drive.google.com/drive/folders/" + fid);
}

std::string drive_file_web_url(const std::string& file_id) {
    const std::string fid = parse_drive_folder_id(file_id);
    return fid.empty() ? std::string{} : ("https://drive.google.com/file/d/" + fid + "/view");
}

std::pair<std::string, std::string> generate_pkce_pair() {
    const std::string verifier = random_urlsafe(48);
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int dlen = 0;
    EVP_Digest(verifier.data(), verifier.size(), digest, &dlen, EVP_sha256(), nullptr);
    const std::string challenge = base64url_encode(digest, dlen);
    return {verifier, challenge};
}

std::pair<std::string, std::string> load_client_secrets_json(const std::filesystem::path& path) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("Cannot open client secrets JSON: " + path.string());
    const auto data = nlohmann::json::parse(f);
    const auto& block = data.contains("installed") ? data["installed"]
                        : (data.contains("web") ? data["web"] : data);
    const std::string cid = trim_copy(block.value("client_id", ""));
    const std::string csec = trim_copy(block.value("client_secret", ""));
    if (cid.empty()) throw std::runtime_error("client_id not found in selected JSON file");
    return {cid, csec};
}

GDriveClient::GDriveClient(std::string client_id, std::string client_secret, std::filesystem::path token_path)
    : client_id_(trim_copy(client_id)),
      client_secret_(trim_copy(client_secret)),
      token_path_(std::filesystem::absolute(token_path)),
      token_(nlohmann::json::object()) {
    load_token();
}

void GDriveClient::load_token() {
    std::error_code ec;
    if (!std::filesystem::exists(token_path_, ec)) return;
    try {
        std::ifstream f(token_path_);
        token_ = nlohmann::json::parse(f);
    } catch (...) {
        token_ = nlohmann::json::object();
    }
}

void GDriveClient::save_token() {
    std::error_code ec;
    std::filesystem::create_directories(token_path_.parent_path(), ec);
    const auto tmp = std::filesystem::path(token_path_.string() + ".tmp");
    std::ofstream f(tmp);
    f << token_.dump(2);
    f.close();
    std::filesystem::remove(token_path_, ec);
    ec.clear();
    std::filesystem::rename(tmp, token_path_, ec);
}

bool GDriveClient::is_authorized() const {
    std::lock_guard<std::recursive_mutex> lock(mu_);
    return !token_.value("refresh_token", "").empty() || !token_.value("access_token", "").empty();
}

void GDriveClient::disconnect() {
    std::lock_guard<std::recursive_mutex> lock(mu_);
    token_ = nlohmann::json::object();
    folder_cache_.clear();
    std::error_code ec;
    std::filesystem::remove(token_path_, ec);
}

GDriveClient::HttpResponse GDriveClient::http_request(
    const std::wstring& host,
    const std::wstring& method,
    const std::wstring& path_and_query,
    const std::vector<std::pair<std::wstring, std::wstring>>& headers,
    const std::string& body) {
#ifdef _WIN32
    HttpResponse res;
    HINTERNET hSession = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
                                     WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!hSession) throw std::runtime_error("WinHttpOpen failed");
    WinHttpSetTimeouts(hSession, 15000, 15000, 60000, 120000);

    HINTERNET hConnect = WinHttpConnect(hSession, host.c_str(), INTERNET_DEFAULT_HTTPS_PORT, 0);
    if (!hConnect) {
        WinHttpCloseHandle(hSession);
        throw std::runtime_error("WinHttpConnect failed");
    }

    HINTERNET hRequest = WinHttpOpenRequest(hConnect, method.c_str(), path_and_query.c_str(),
                                            nullptr, WINHTTP_NO_REFERER,
                                            WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE);
    if (!hRequest) {
        WinHttpCloseHandle(hConnect);
        WinHttpCloseHandle(hSession);
        throw std::runtime_error("WinHttpOpenRequest failed");
    }

    for (const auto& [k, v] : headers) {
        const std::wstring line = k + L": " + v + L"\r\n";
        WinHttpAddRequestHeaders(hRequest, line.c_str(), static_cast<DWORD>(line.size()),
                                 WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE);
    }

    const BOOL sent = WinHttpSendRequest(
        hRequest, WINHTTP_NO_ADDITIONAL_HEADERS, 0,
        body.empty() ? WINHTTP_NO_REQUEST_DATA : const_cast<char*>(body.data()),
        static_cast<DWORD>(body.size()), static_cast<DWORD>(body.size()), 0);
    if (!sent || !WinHttpReceiveResponse(hRequest, nullptr)) {
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        WinHttpCloseHandle(hSession);
        throw std::runtime_error("WinHTTP send/receive failed");
    }

    DWORD status = 0;
    DWORD status_sz = sizeof(status);
    WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                        WINHTTP_HEADER_NAME_BY_INDEX, &status, &status_sz, WINHTTP_NO_HEADER_INDEX);
    res.status = static_cast<int>(status);

    DWORD avail = 0;
    while (WinHttpQueryDataAvailable(hRequest, &avail) && avail > 0) {
        std::string chunk(avail, '\0');
        DWORD read_bytes = 0;
        if (WinHttpReadData(hRequest, chunk.data(), avail, &read_bytes) && read_bytes > 0) {
            res.body.append(chunk.data(), read_bytes);
        }
    }

    WinHttpCloseHandle(hRequest);
    WinHttpCloseHandle(hConnect);
    WinHttpCloseHandle(hSession);
    return res;
#else
    (void)host; (void)method; (void)path_and_query; (void)headers; (void)body;
    throw std::runtime_error("WinHTTP client is Windows-only");
#endif
}

nlohmann::json GDriveClient::post_form(const std::wstring& host,
                                       const std::wstring& path,
                                       const std::vector<std::pair<std::string, std::string>>& fields) {
    const std::string body = build_query(fields);
    const auto resp = http_request(
        host, L"POST", path,
        {{L"Content-Type", L"application/x-www-form-urlencoded"}},
        body);
    if (resp.status < 200 || resp.status >= 300) {
        throw std::runtime_error("OAuth token endpoint failed (" + std::to_string(resp.status) + "): " + resp.body.substr(0, 300));
    }
    return nlohmann::json::parse(resp.body);
}

nlohmann::json GDriveClient::authorize_interactive(int timeout_sec) {
#ifdef _WIN32
    if (client_id_.empty()) {
        throw std::runtime_error("Google OAuth Client ID is required before authorizing.");
    }
    WSADATA wsa{};
    WSAStartup(MAKEWORD(2, 2), &wsa);

    SOCKET srv = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (srv == INVALID_SOCKET) {
        WSACleanup();
        throw std::runtime_error("Failed to create loopback OAuth socket.");
    }
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = 0;
    if (bind(srv, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0 || listen(srv, 1) != 0) {
        closesocket(srv);
        WSACleanup();
        throw std::runtime_error("Failed to bind loopback OAuth server.");
    }
    int alen = sizeof(addr);
    getsockname(srv, reinterpret_cast<sockaddr*>(&addr), &alen);
    const unsigned short port = ntohs(addr.sin_port);
    const std::string redirect_uri = "http://127.0.0.1:" + std::to_string(port) + "/callback";

    const auto [verifier, challenge] = generate_pkce_pair();
    const std::string state = random_urlsafe(24);
    const std::string qs = build_query({
        {"client_id", client_id_},
        {"redirect_uri", redirect_uri},
        {"response_type", "code"},
        {"scope", kDriveScope},
        {"access_type", "offline"},
        {"prompt", "consent"},
        {"state", state},
        {"code_challenge", challenge},
        {"code_challenge_method", "S256"},
    });
    const std::string auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + qs;
    ShellExecuteW(nullptr, L"open", utf8_to_wide(auth_url).c_str(), nullptr, nullptr, SW_SHOWNORMAL);

    fd_set fds;
    FD_ZERO(&fds);
    FD_SET(srv, &fds);
    timeval tv{};
    tv.tv_sec = timeout_sec;
    tv.tv_usec = 0;
    const int sel = select(0, &fds, nullptr, nullptr, &tv);
    if (sel <= 0) {
        closesocket(srv);
        WSACleanup();
        throw std::runtime_error("Timed out waiting for Google Drive authorization in browser.");
    }

    SOCKET cli = accept(srv, nullptr, nullptr);
    std::string req_buf(4096, '\0');
    const int got = (cli != INVALID_SOCKET) ? recv(cli, req_buf.data(), static_cast<int>(req_buf.size()) - 1, 0) : 0;
    if (got > 0) req_buf.resize(static_cast<size_t>(got));

    const std::string html =
        "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n"
        "<html><body style='font-family:Segoe UI,sans-serif;background:#0f172a;color:#e2e8f0;padding:40px;text-align:center;'>"
        "<h2 style='color:#10b981;'>WhatsApp Vault Studio v3.2.2 (C++23)</h2>"
        "<p>Authorization received. You can close this browser tab and return to the application.</p>"
        "</body></html>";
    if (cli != INVALID_SOCKET) {
        send(cli, html.data(), static_cast<int>(html.size()), 0);
        closesocket(cli);
    }
    closesocket(srv);
    WSACleanup();

    std::string code, err, got_state;
    const auto qpos = req_buf.find('?');
    const auto sp2 = req_buf.find(' ', qpos == std::string::npos ? 0 : qpos);
    if (qpos != std::string::npos && sp2 != std::string::npos && sp2 > qpos) {
        std::istringstream iss(req_buf.substr(qpos + 1, sp2 - qpos - 1));
        std::string pair;
        while (std::getline(iss, pair, '&')) {
            const auto eq = pair.find('=');
            if (eq == std::string::npos) continue;
            const std::string k = url_decode(pair.substr(0, eq));
            const std::string v = url_decode(pair.substr(eq + 1));
            if (k == "code") code = v;
            else if (k == "error") err = v;
            else if (k == "state") got_state = v;
        }
    }
    if (got_state != state) throw std::runtime_error("OAuth state mismatch");
    if (!err.empty()) throw std::runtime_error("Google OAuth error: " + err);
    if (code.empty()) throw std::runtime_error("Missing authorization code from Google");

    std::vector<std::pair<std::string, std::string>> fields = {
        {"client_id", client_id_},
        {"code", code},
        {"code_verifier", verifier},
        {"grant_type", "authorization_code"},
        {"redirect_uri", redirect_uri},
    };
    if (!client_secret_.empty()) fields.emplace_back("client_secret", client_secret_);
    const auto tok = post_form(kOAuthTokenHost, L"/token", fields);
    {
        std::lock_guard<std::recursive_mutex> lock(mu_);
        token_["access_token"] = tok.value("access_token", "");
        if (!tok.value("refresh_token", "").empty()) token_["refresh_token"] = tok["refresh_token"];
        token_["expires_at"] = unix_now_sec() + tok.value("expires_in", 3600) - 60;
        token_["scope"] = tok.value("scope", std::string(kDriveScope));
        save_token();
    }
    return get_about();
#else
    (void)timeout_sec;
    throw std::runtime_error("Interactive OAuth loopback is Windows-only");
#endif
}

std::string GDriveClient::ensure_access_token() {
    std::lock_guard<std::recursive_mutex> lock(mu_);
    const auto now = unix_now_sec();
    if (!token_.value("access_token", "").empty() && now < token_.value("expires_at", std::int64_t{0})) {
        return token_["access_token"].get<std::string>();
    }
    const std::string refresh = token_.value("refresh_token", "");
    if (refresh.empty()) {
        throw std::runtime_error("Not authorized with Google Drive. Click 'Authorize Google Drive' in Settings.");
    }
    std::vector<std::pair<std::string, std::string>> fields = {
        {"client_id", client_id_},
        {"refresh_token", refresh},
        {"grant_type", "refresh_token"},
    };
    if (!client_secret_.empty()) fields.emplace_back("client_secret", client_secret_);
    const auto tok = post_form(kOAuthTokenHost, L"/token", fields);
    token_["access_token"] = tok.value("access_token", "");
    token_["expires_at"] = unix_now_sec() + tok.value("expires_in", 3600) - 60;
    save_token();
    return token_["access_token"].get<std::string>();
}

nlohmann::json GDriveClient::request_json(const std::wstring& method,
                                          const std::string& path,
                                          const std::vector<std::pair<std::string, std::string>>& query,
                                          const nlohmann::json* body,
                                          int retries) {
    const std::string qs = build_query(query);
    const std::wstring full_path = utf8_to_wide(qs.empty() ? path : (path + "?" + qs));
    const std::string raw_body = body ? body->dump() : std::string{};

    for (int attempt = 0; attempt < retries; ++attempt) {
        const std::string tok = ensure_access_token();
        std::vector<std::pair<std::wstring, std::wstring>> headers = {
            {L"Authorization", L"Bearer " + utf8_to_wide(tok)},
            {L"Accept", L"application/json"},
        };
        if (body) headers.emplace_back(L"Content-Type", L"application/json; charset=utf-8");

        const auto resp = http_request(kApiHost, method, full_path, headers, raw_body);
        if (resp.status >= 200 && resp.status < 300) {
            return resp.body.empty() ? nlohmann::json::object() : nlohmann::json::parse(resp.body);
        }
        if (resp.status == 401 && attempt == 0 && !token_.value("refresh_token", "").empty()) {
            std::lock_guard<std::recursive_mutex> lock(mu_);
            token_["expires_at"] = 0;
            continue;
        }
        const bool is_rate_limit_403 =
            (resp.status == 403) &&
            (resp.body.find("rateLimitExceeded") != std::string::npos ||
             resp.body.find("userRateLimitExceeded") != std::string::npos ||
             resp.body.find("RATE_LIMIT_EXCEEDED") != std::string::npos);
        if ((is_rate_limit_403 || resp.status == 429 || resp.status >= 500) && attempt < retries - 1) {
            std::this_thread::sleep_for(std::chrono::seconds(std::min(16, 1 << attempt)));
            continue;
        }
        throw std::runtime_error("Drive API " + path + " failed (" + std::to_string(resp.status) + "): " + resp.body.substr(0, 350));
    }
    throw std::runtime_error("Drive API request exhausted retries");
}

nlohmann::json GDriveClient::get_about() {
    return request_json(L"GET", "/drive/v3/about", {{"fields", "user(displayName,emailAddress),storageQuota"}});
}

DriveFileMeta GDriveClient::get_file_meta(const std::string& file_id) {
    const std::string fid = parse_drive_folder_id(file_id);
    const auto j = request_json(L"GET", "/drive/v3/files/" + fid, {
        {"fields", "id,name,mimeType,size,md5Checksum,modifiedTime,parents,webViewLink"},
        {"supportsAllDrives", "true"},
    });
    return parse_file_meta(j);
}

std::vector<DriveFileMeta> GDriveClient::list_children(const std::string& folder_id, bool folders_only) {
    const std::string fid = folder_id.empty() ? "root" : parse_drive_folder_id(folder_id);
    std::string q = "'" + fid + "' in parents and trashed = false";
    if (folders_only) q += std::string(" and mimeType = '") + kFolderMime + "'";

    std::vector<DriveFileMeta> out;
    std::string page_token;
    while (true) {
        const auto j = request_json(L"GET", "/drive/v3/files", {
            {"q", q},
            {"fields", "nextPageToken,files(id,name,mimeType,size,md5Checksum,modifiedTime,parents,webViewLink)"},
            {"pageSize", "1000"},
            {"orderBy", "folder,name"},
            {"pageToken", page_token},
            {"supportsAllDrives", "true"},
            {"includeItemsFromAllDrives", "true"},
        });
        if (j.contains("files") && j["files"].is_array()) {
            for (const auto& f : j["files"]) out.push_back(parse_file_meta(f));
        }
        page_token = j.value("nextPageToken", "");
        if (page_token.empty()) break;
    }
    return out;
}

std::vector<DriveFileMeta> GDriveClient::walk_folder_files(const std::string& root_folder_id,
                                                           std::function<void(const std::string&)> progress_cb,
                                                           const std::atomic<bool>* stop_flag) {
    const std::string root_id = parse_drive_folder_id(root_folder_id);
    if (root_id.empty()) return {};
    std::vector<DriveFileMeta> collected;
    std::queue<std::pair<std::string, std::string>> q;
    q.push({root_id, ""});
    while (!q.empty()) {
        if (stop_flag && stop_flag->load()) break;
        auto [cur_id, cur_rel] = q.front();
        q.pop();
        if (progress_cb) progress_cb(cur_rel.empty() ? "/" : cur_rel);
        for (auto& ch : list_children(cur_id, false)) {
            const std::string rel = cur_rel.empty() ? ch.name : (cur_rel + "/" + ch.name);
            if (ch.mime_type == kFolderMime) {
                q.push({ch.id, rel});
            } else {
                ch.rel_path = rel;
                collected.push_back(std::move(ch));
            }
        }
    }
    return collected;
}

std::string GDriveClient::ensure_folder_path(const std::string& root_folder_id,
                                             const std::vector<std::string>& path_parts) {
    std::string parent_id = parse_drive_folder_id(root_folder_id);
    for (const auto& raw_part : path_parts) {
        const std::string part = trim_copy(raw_part);
        if (part.empty()) continue;
        std::string low = part;
        std::transform(low.begin(), low.end(), low.begin(), ::tolower);
        const auto cache_key = std::make_pair(parent_id, low);
        std::lock_guard<std::recursive_mutex> lock(mu_);
        if (auto it = folder_cache_.find(cache_key); it != folder_cache_.end()) {
            parent_id = it->second;
            continue;
        }
        std::string escaped;
        for (char c : part) {
            if (c == '\\' || c == '\'') escaped.push_back('\\');
            escaped.push_back(c);
        }
        const std::string q = "'" + parent_id + "' in parents and name = '" + escaped +
                              "' and mimeType = '" + kFolderMime + "' and trashed = false";
        const auto resp = request_json(L"GET", "/drive/v3/files", {
            {"q", q}, {"fields", "files(id,name)"}, {"pageSize", "5"},
            {"supportsAllDrives", "true"}, {"includeItemsFromAllDrives", "true"},
        });
        std::string fid;
        if (resp.contains("files") && !resp["files"].empty()) {
            fid = resp["files"][0].value("id", "");
        } else {
            nlohmann::json body = {{"name", part}, {"mimeType", kFolderMime}, {"parents", nlohmann::json::array({parent_id})}};
            const auto created = request_json(L"POST", "/drive/v3/files", {{"fields", "id,name"}, {"supportsAllDrives", "true"}}, &body);
            fid = created.value("id", "");
        }
        folder_cache_[cache_key] = fid;
        parent_id = fid;
    }
    return parent_id;
}

DriveFileMeta GDriveClient::copy_file_server_side(const std::string& file_id,
                                                  const std::string& dest_parent_id,
                                                  const std::string& new_name) {
    nlohmann::json body = {{"parents", nlohmann::json::array({parse_drive_folder_id(dest_parent_id)})}};
    if (!new_name.empty()) body["name"] = new_name;
    const auto j = request_json(L"POST", "/drive/v3/files/" + parse_drive_folder_id(file_id) + "/copy",
                                {{"fields", "id,name,size,md5Checksum,parents,webViewLink"}, {"supportsAllDrives", "true"}},
                                &body);
    return parse_file_meta(j);
}

DriveFileMeta GDriveClient::move_file_server_side(const std::string& file_id,
                                                  const std::string& new_parent_id,
                                                  const std::string& old_parent_id,
                                                  const std::string& new_name) {
    const std::string fid = parse_drive_folder_id(file_id);
    std::string rem = old_parent_id;
    if (rem.empty()) {
        const auto m = get_file_meta(fid);
        for (size_t i = 0; i < m.parents.size(); ++i) {
            if (i) rem += ",";
            rem += m.parents[i];
        }
    }
    nlohmann::json body = nlohmann::json::object();
    if (!new_name.empty()) body["name"] = new_name;
    const auto j = request_json(L"PATCH", "/drive/v3/files/" + fid, {
        {"addParents", parse_drive_folder_id(new_parent_id)},
        {"removeParents", rem},
        {"fields", "id,name,parents,webViewLink"},
        {"supportsAllDrives", "true"},
    }, &body);
    return parse_file_meta(j);
}

std::filesystem::path GDriveClient::download_file(const std::string& file_id, const std::filesystem::path& dest_path) {
    const std::string fid = parse_drive_folder_id(file_id);
    constexpr int kMaxRetries = 5;
    for (int attempt = 0; attempt < kMaxRetries; ++attempt) {
        const std::string tok = ensure_access_token();
        const auto resp = http_request(
            kApiHost, L"GET",
            utf8_to_wide("/drive/v3/files/" + fid + "?alt=media&supportsAllDrives=true"),
            {{L"Authorization", L"Bearer " + utf8_to_wide(tok)}},
            {});
        if (resp.status >= 200 && resp.status < 300) {
            std::error_code ec;
            std::filesystem::create_directories(dest_path.parent_path(), ec);
            const auto part = std::filesystem::path(dest_path.string() + ".part");
            std::ofstream out(part, std::ios::binary | std::ios::trunc);
            if (!out) throw std::runtime_error("Cannot open local file for write: " + part.string());
            out.write(resp.body.data(), static_cast<std::streamsize>(resp.body.size()));
            out.close();
            std::filesystem::remove(dest_path, ec);
            ec.clear();
            std::filesystem::rename(part, dest_path, ec);
            if (ec) {
                std::filesystem::copy_file(part, dest_path, std::filesystem::copy_options::overwrite_existing, ec);
                std::filesystem::remove(part, ec);
            }
            return dest_path;
        }
        if (resp.status == 401 && attempt == 0 && !token_.value("refresh_token", "").empty()) {
            std::lock_guard<std::recursive_mutex> lock(mu_);
            token_["expires_at"] = 0;
            continue;
        }
        const bool is_rate_limit_403 =
            (resp.status == 403) &&
            (resp.body.find("rateLimitExceeded") != std::string::npos ||
             resp.body.find("userRateLimitExceeded") != std::string::npos ||
             resp.body.find("RATE_LIMIT_EXCEEDED") != std::string::npos);
        if ((is_rate_limit_403 || resp.status == 429 || resp.status >= 500) && attempt < kMaxRetries - 1) {
            std::this_thread::sleep_for(std::chrono::seconds(std::min(16, 1 << attempt)));
            continue;
        }
        throw std::runtime_error("Drive download failed (" + std::to_string(resp.status) + "): " + resp.body.substr(0, 240));
    }
    throw std::runtime_error("Drive download exhausted retries");
}

DriveFileMeta GDriveClient::upload_small_file(const std::filesystem::path& local_path,
                                              const std::string& parent_id,
                                              const std::string& remote_name,
                                              const std::string& existing_file_id) {
    std::ifstream in(local_path, std::ios::binary);
    if (!in) throw std::runtime_error("Cannot read local file for upload: " + local_path.string());
    const std::string content((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    const std::string name = remote_name.empty() ? local_path.filename().string() : remote_name;
    const std::string boundary = "wvs_cpp23_" + random_urlsafe(12);

    nlohmann::json meta = {{"name", name}};
    if (existing_file_id.empty()) meta["parents"] = nlohmann::json::array({parse_drive_folder_id(parent_id)});

    std::string payload;
    payload += "--" + boundary + "\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n";
    payload += meta.dump();
    payload += "\r\n--" + boundary + "\r\nContent-Type: application/octet-stream\r\n\r\n";
    payload += content;
    payload += "\r\n--" + boundary + "--\r\n";

    const std::string tok = ensure_access_token();
    const std::wstring method = existing_file_id.empty() ? L"POST" : L"PATCH";
    const std::string path = existing_file_id.empty()
                                 ? "/upload/drive/v3/files?uploadType=multipart&fields=id,name,size,md5Checksum,webViewLink&supportsAllDrives=true"
                                 : ("/upload/drive/v3/files/" + parse_drive_folder_id(existing_file_id) +
                                    "?uploadType=multipart&fields=id,name,size,md5Checksum,webViewLink&supportsAllDrives=true");
    const auto resp = http_request(
        kApiHost, method, utf8_to_wide(path),
        {
            {L"Authorization", L"Bearer " + utf8_to_wide(tok)},
            {L"Content-Type", utf8_to_wide("multipart/related; boundary=" + boundary)},
        },
        payload);
    if (resp.status < 200 || resp.status >= 300) {
        throw std::runtime_error("Drive upload failed (" + std::to_string(resp.status) + ")");
    }
    return parse_file_meta(nlohmann::json::parse(resp.body));
}

} // namespace wvs
