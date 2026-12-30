#pragma once

#include <atomic>
#include <filesystem>
#include <fstream>
#include <functional>
#include <mutex>
#include <string>

namespace wvs {

enum class LogLevel : int {
    Trace = 0,
    Debug = 1,
    Info = 2,
    Warn = 3,
    Error = 4,
};

LogLevel parse_log_level(const std::string& level_str);
std::string log_level_to_string(LogLevel level);
std::string redact_secrets(const std::string& text);

class TraceLogger {
public:
    using UiCallback = std::function<void(const std::string& level, const std::string& message)>;

    explicit TraceLogger(const std::filesystem::path& log_file = {},
                         UiCallback cb = nullptr,
                         LogLevel min_level = LogLevel::Info);
    ~TraceLogger();

    void set_ui_callback(UiCallback cb);
    void set_min_level(LogLevel level);
    LogLevel min_level() const { return static_cast<LogLevel>(min_level_.load()); }

    void log(const std::string& level, const std::string& message);
    void trace(const std::string& msg) { log("TRACE", msg); }
    void debug(const std::string& msg) { log("DEBUG", msg); }
    void info(const std::string& msg) { log("INFO", msg); }
    void success(const std::string& msg) { log("SUCCESS", msg); }
    void warn(const std::string& msg) { log("WARN", msg); }
    void error(const std::string& msg) { log("ERROR", msg); }
    void close();

private:
    void rotate_if_needed();

    std::mutex mu_;
    std::atomic<int> min_level_{static_cast<int>(LogLevel::Info)};
    std::filesystem::path log_file_;
    std::ofstream stream_;
    UiCallback ui_cb_;
    static constexpr std::uintmax_t kMaxBytes = 8ULL * 1024ULL * 1024ULL;
};

} // namespace wvs
