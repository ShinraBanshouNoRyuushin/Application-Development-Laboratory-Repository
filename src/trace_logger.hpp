#pragma once

#include <filesystem>
#include <fstream>
#include <functional>
#include <mutex>
#include <string>

namespace wvs {

std::string redact_secrets(const std::string& text);

class TraceLogger {
public:
    using UiCallback = std::function<void(const std::string& level, const std::string& message)>;

    explicit TraceLogger(const std::filesystem::path& log_file = {}, UiCallback cb = nullptr);
    ~TraceLogger();

    void set_ui_callback(UiCallback cb);
    void log(const std::string& level, const std::string& message);
    void info(const std::string& msg) { log("INFO", msg); }
    void success(const std::string& msg) { log("SUCCESS", msg); }
    void warn(const std::string& msg) { log("WARN", msg); }
    void error(const std::string& msg) { log("ERROR", msg); }
    void close();

private:
    void rotate_if_needed();

    std::mutex mu_;
    std::filesystem::path log_file_;
    std::ofstream stream_;
    UiCallback ui_cb_;
    static constexpr std::uintmax_t kMaxBytes = 5ULL * 1024ULL * 1024ULL;
};

} // namespace wvs
