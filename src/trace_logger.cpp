#include "trace_logger.hpp"

#include <chrono>
#include <ctime>
#include <iomanip>
#include <regex>
#include <sstream>

namespace wvs {

std::string redact_secrets(const std::string& text) {
    if (text.empty()) return {};
    static const std::regex kSecretKv(
        R"((["']?(?:access_token|refresh_token|client_secret|crypt15_key_hex|ftp_pass|password)["']?\s*[:=]\s*["']?)([^"'\s,&}]+))",
        std::regex::icase);
    static const std::regex kBearer(R"((Bearer\s+)([A-Za-z0-9\-._~+/]+=*))", std::regex::icase);
    std::string out = std::regex_replace(text, kSecretKv, "$1***REDACTED***");
    out = std::regex_replace(out, kBearer, "$1***REDACTED***");
    return out;
}

TraceLogger::TraceLogger(const std::filesystem::path& log_file, UiCallback cb)
    : log_file_(log_file), ui_cb_(std::move(cb)) {
    if (!log_file_.empty()) {
        std::error_code ec;
        std::filesystem::create_directories(log_file_.parent_path(), ec);
        stream_.open(log_file_, std::ios::out | std::ios::app);
    }
}

TraceLogger::~TraceLogger() {
    close();
}

void TraceLogger::set_ui_callback(UiCallback cb) {
    std::lock_guard<std::mutex> lock(mu_);
    ui_cb_ = std::move(cb);
}

void TraceLogger::rotate_if_needed() {
    if (log_file_.empty()) return;
    std::error_code ec;
    if (std::filesystem::exists(log_file_, ec) && std::filesystem::file_size(log_file_, ec) >= kMaxBytes) {
        if (stream_.is_open()) stream_.close();
        auto prev = log_file_;
        prev += ".1";
        std::filesystem::remove(prev, ec);
        std::filesystem::rename(log_file_, prev, ec);
        stream_.open(log_file_, std::ios::out | std::ios::app);
    }
}

void TraceLogger::log(const std::string& level, const std::string& message) {
    const std::string safe = redact_secrets(message);
    const std::string lvl = level.empty() ? "INFO" : level;
    UiCallback cb_copy;
    {
        std::lock_guard<std::mutex> lock(mu_);
        rotate_if_needed();
        if (stream_.is_open()) {
            const auto now = std::chrono::system_clock::now();
            const std::time_t tt = std::chrono::system_clock::to_time_t(now);
            std::tm tm_buf{};
#ifdef _WIN32
            localtime_s(&tm_buf, &tt);
#else
            localtime_r(&tt, &tm_buf);
#endif
            stream_ << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S")
                    << " [" << lvl << "] " << safe << '\n';
            stream_.flush();
        }
        cb_copy = ui_cb_;
    }
    if (cb_copy) {
        try {
            cb_copy(lvl, safe);
        } catch (...) {
        }
    }
}

void TraceLogger::close() {
    std::lock_guard<std::mutex> lock(mu_);
    if (stream_.is_open()) {
        stream_.flush();
        stream_.close();
    }
    ui_cb_ = nullptr;
}

} // namespace wvs
