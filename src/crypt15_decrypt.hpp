#pragma once

#include <filesystem>
#include <string>

#include "trace_logger.hpp"

namespace wvs {

// Pure C++23 WhatsApp .crypt15 decryptor (OpenSSL 3 HMAC-SHA256 key derivation + AES-256-GCM + zlib inflate)
bool decrypt_crypt15_file(const std::filesystem::path& enc_path,
                          const std::filesystem::path& out_db_path,
                          const std::string& key_hex,
                          TraceLogger* logger = nullptr);

} // namespace wvs
