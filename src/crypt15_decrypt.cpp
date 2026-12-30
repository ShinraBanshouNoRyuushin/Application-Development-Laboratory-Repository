#include "crypt15_decrypt.hpp"

#include <array>
#include <cctype>
#include <cstdint>
#include <fstream>
#include <vector>

#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <zlib.h>

namespace wvs {

namespace {

bool hex_to_bytes(const std::string& hex, std::vector<std::uint8_t>& out) {
    std::string clean;
    clean.reserve(hex.size());
    for (unsigned char ch : hex) {
        if (std::isxdigit(ch)) clean.push_back(static_cast<char>(ch));
    }
    if (clean.size() != 64) return false;
    out.resize(32);
    for (size_t i = 0; i < 32; ++i) {
        auto val = [](char c) -> std::uint8_t {
            if (c >= '0' && c <= '9') return static_cast<std::uint8_t>(c - '0');
            if (c >= 'a' && c <= 'f') return static_cast<std::uint8_t>(c - 'a' + 10);
            return static_cast<std::uint8_t>(c - 'A' + 10);
        };
        out[i] = static_cast<std::uint8_t>((val(clean[i * 2]) << 4) | val(clean[i * 2 + 1]));
    }
    return true;
}

// WhatsApp Crypt15 Key15 derivation:
// Intermediate = HMAC-SHA256(key=0x00*32, data=root_key)
// EncryptionKey = HMAC-SHA256(key=Intermediate, data="backup encryption\x01")
std::array<std::uint8_t, 32> derive_crypt15_aes_key(const std::vector<std::uint8_t>& root_key) {
    std::array<std::uint8_t, 32> zero_key{};
    std::array<std::uint8_t, 32> intermediate{};
    unsigned int len1 = 0;
    HMAC(EVP_sha256(), zero_key.data(), static_cast<int>(zero_key.size()),
         root_key.data(), root_key.size(), intermediate.data(), &len1);

    static constexpr const char kInfo[] = "backup encryption\x01";
    std::array<std::uint8_t, 32> aes_key{};
    unsigned int len2 = 0;
    HMAC(EVP_sha256(), intermediate.data(), static_cast<int>(intermediate.size()),
         reinterpret_cast<const unsigned char*>(kInfo), sizeof(kInfo) - 1, aes_key.data(), &len2);
    return aes_key;
}

bool read_varint(const std::uint8_t* data, size_t len, size_t& pos, std::uint64_t& val) {
    val = 0;
    int shift = 0;
    while (pos < len && shift < 64) {
        std::uint8_t b = data[pos++];
        val |= static_cast<std::uint64_t>(b & 0x7F) << shift;
        if ((b & 0x80) == 0) return true;
        shift += 7;
    }
    return false;
}

// Recursively locate the 16-byte GCM IV inside WhatsApp Crypt15 BackupPrefix protobuf header
bool extract_iv_from_protobuf(const std::uint8_t* data, size_t len, std::vector<std::uint8_t>& iv_out) {
    size_t pos = 0;
    while (pos < len) {
        std::uint64_t tag = 0;
        if (!read_varint(data, len, pos, tag)) return false;
        const auto wire = tag & 0x07;
        const auto field = tag >> 3;
        if (wire == 0) {
            std::uint64_t dummy = 0;
            if (!read_varint(data, len, pos, dummy)) return false;
        } else if (wire == 2) {
            std::uint64_t slen = 0;
            if (!read_varint(data, len, pos, slen) || pos + slen > len) return false;
            if (field == 1 && slen == 16) {
                iv_out.assign(data + pos, data + pos + slen);
                return true;
            }
            if (slen >= 18) {
                if (extract_iv_from_protobuf(data + pos, static_cast<size_t>(slen), iv_out)) return true;
            }
            pos += static_cast<size_t>(slen);
        } else if (wire == 1) {
            if (pos + 8 > len) return false;
            pos += 8;
        } else if (wire == 5) {
            if (pos + 4 > len) return false;
            pos += 4;
        } else {
            return false;
        }
    }
    return false;
}

} // namespace

bool decrypt_crypt15_file(const std::filesystem::path& enc_path,
                          const std::filesystem::path& out_db_path,
                          const std::string& key_hex,
                          TraceLogger* logger) {
    std::vector<std::uint8_t> root_key;
    if (!hex_to_bytes(key_hex, root_key)) {
        if (logger) logger->warn("64-digit crypt15 backup key is missing or invalid; skipping decryption.");
        return false;
    }
    std::ifstream in(enc_path, std::ios::binary);
    if (!in) {
        if (logger) logger->warn("Unable to open encrypted crypt15 file: " + enc_path.filename().string());
        return false;
    }
    std::vector<std::uint8_t> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    in.close();
    if (raw.size() < 64) {
        if (logger) logger->warn("crypt15 file too small (" + std::to_string(raw.size()) + " B): " + enc_path.filename().string());
        return false;
    }

    const size_t pb_size = raw[0];
    if (logger) {
        logger->trace("crypt15 header inspect: file=" + enc_path.filename().string() +
                      " bytes=" + std::to_string(raw.size()) +
                      " pb_size=" + std::to_string(pb_size) +
                      " b1=" + std::to_string(static_cast<int>(raw[1])));
    }

    const auto aes_key = derive_crypt15_aes_key(root_key);
    const std::array<size_t, 2> offset_candidates = (raw[1] == 0x01) ? std::array<size_t, 2>{2, 1} : std::array<size_t, 2>{1, 2};
    const std::array<size_t, 3> footer_candidates = {0, 16, 32};

    for (size_t hdr_offset : offset_candidates) {
        if (hdr_offset + pb_size + 32 > raw.size()) continue;
        std::vector<std::uint8_t> iv;
        if (!extract_iv_from_protobuf(raw.data() + hdr_offset, pb_size, iv) || iv.size() != 16) continue;
        const size_t ct_start = hdr_offset + pb_size;

        for (size_t footer_trim : footer_candidates) {
            if (ct_start + 16 + footer_trim >= raw.size()) continue;
            const size_t ct_len = raw.size() - ct_start - 16 - footer_trim;
            const std::uint8_t* ct_ptr = raw.data() + ct_start;
            const std::uint8_t* tag_ptr = ct_ptr + ct_len;

            EVP_CIPHER_CTX* ctx = EVP_CIPHER_CTX_new();
            if (!ctx) continue;
            std::vector<std::uint8_t> compressed(ct_len + 32);
            int out_len1 = 0, out_len2 = 0;
            bool ok = EVP_DecryptInit_ex(ctx, EVP_aes_256_gcm(), nullptr, nullptr, nullptr) == 1 &&
                      EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, static_cast<int>(iv.size()), nullptr) == 1 &&
                      EVP_DecryptInit_ex(ctx, nullptr, nullptr, aes_key.data(), iv.data()) == 1 &&
                      EVP_DecryptUpdate(ctx, compressed.data(), &out_len1, ct_ptr, static_cast<int>(ct_len)) == 1 &&
                      EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_TAG, 16, const_cast<std::uint8_t*>(tag_ptr)) == 1 &&
                      EVP_DecryptFinal_ex(ctx, compressed.data() + out_len1, &out_len2) == 1;
            EVP_CIPHER_CTX_free(ctx);
            if (!ok) continue;

            compressed.resize(static_cast<size_t>(out_len1 + out_len2));
            std::error_code ec;
            std::filesystem::create_directories(out_db_path.parent_path(), ec);
            const auto tmp_out = std::filesystem::path(out_db_path.string() + ".tmp");
            std::ofstream out(tmp_out, std::ios::binary);
            if (!out) return false;

            z_stream zs{};
            if (inflateInit(&zs) != Z_OK) return false;
            zs.next_in = compressed.data();
            zs.avail_in = static_cast<uInt>(compressed.size());
            std::uint8_t chunk[65536];
            int zret = Z_OK;
            size_t total_out = 0;
            while (zret == Z_OK) {
                zs.next_out = chunk;
                zs.avail_out = sizeof(chunk);
                zret = inflate(&zs, Z_NO_FLUSH);
                const size_t produced = sizeof(chunk) - zs.avail_out;
                if (produced > 0) {
                    out.write(reinterpret_cast<const char*>(chunk), static_cast<std::streamsize>(produced));
                    total_out += produced;
                }
            }
            inflateEnd(&zs);
            out.close();
            if (zret == Z_STREAM_END) {
                std::filesystem::remove(out_db_path, ec);
                std::filesystem::rename(tmp_out, out_db_path, ec);
                if (logger) {
                    logger->trace("crypt15 decrypted OK: offset=" + std::to_string(hdr_offset) +
                                  " footer_trim=" + std::to_string(footer_trim) +
                                  " inflated_bytes=" + std::to_string(total_out));
                }
                return true;
            }
            std::filesystem::remove(tmp_out, ec);
        }
    }

    if (logger) logger->warn("crypt15 AES-GCM verification failed for " + enc_path.filename().string());
    return false;
}

} // namespace wvs
