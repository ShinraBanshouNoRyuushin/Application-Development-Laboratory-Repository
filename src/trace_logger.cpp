#include "trace_logger.hpp"

#include <algorithm>
#include <chrono>
#include <ctime>
#include <iomanip>
#include <regex>
#include <sstream>

namespace wvs {

namespace {

std::string to_upper(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
    return s;
}

int level_rank(const std::string& lvl_upper) {
    if (lvl_upper == "TRACE") return static_cast<int>(LogLevel::Trace);
    if (lvl_upper == "DEBUG") return static_cast<int>(LogLevel::Debug);
    if (lvl_upper == "INFO" || lvl_upper == "SUCCESS") return static_cast<int>(LogLevel::Info);
    if (lvl_upper == "WARN" || lvl_upper == "WARNING") return static_cast<int>(LogLevel::Warn);
    if (lvl_upper == "ERROR" || lvl_upper == "FATAL") return static_cast<int>(LogLevel::Error);
    return static_cast<int>(LogLevel::Info);
}

} // namespace

LogLevel parse_log_level(const std::string& level_str) {
    const std::string u = to_upper(level_str);
    if (u == "TRACE") return LogLevel::Trace;
    if (u == "DEBUG") return LogLevel::Debug;
    if (u == "WARN" || u == "WARNING") return LogLevel::Warn;
    if (u == "ERROR") return LogLevel::Error;
    return LogLevel::Info;
}

std::string log_level_to_string(LogLevel level) {
    switch (level) {
        case LogLevel::Trace: return "TRACE";
        case LogLevel::Debug: return "DEBUG";
        case LogLevel::Info:  return "INFO";
        case LogLevel::Warn:  return "WARN";
        case LogLevel::Error: return "ERROR";
    }
    return "INFO";
}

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

TraceLogger::TraceLogger(const std::filesystem::path& log_file, UiCallback cb, LogLevel min_level)
    : min_level_(static_cast<int>(min_level)), log_file_(log_file), ui_cb_(std::move(cb)) {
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

void TraceLogger::set_min_level(LogLevel level) {
    min_level_.store(static_cast<int>(level));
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
    const std::string lvl = level.empty() ? "INFO" : to_upper(level);
    if (level_rank(lvl) < min_level_.load()) return;

    const std::string safe = redact_secrets(message);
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
