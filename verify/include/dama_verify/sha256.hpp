// SHA-256 (FIPS 180-4), written for the certificate checker (CERTIFICATI.md
// 5.1, decision D11). No dependencies. Tested against the published vectors
// in cert_selftest.cpp.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace dv {

using Digest = std::array<std::uint8_t, 32>;

class Sha256 {
public:
    Sha256();
    void update(const void* data, std::size_t length);
    void update(std::string_view bytes) { update(bytes.data(), bytes.size()); }
    // Returns the digest. The object must not be updated afterwards.
    Digest finish();

private:
    void compress(const std::uint8_t* block);  // one 64-byte block
    std::array<std::uint32_t, 8> state_;
    std::array<std::uint8_t, 64> buffer_{};
    std::size_t buffered_ = 0;
    std::uint64_t total_bytes_ = 0;
};

Digest sha256(std::string_view bytes);
Digest sha256(const void* data, std::size_t length);

// 64 lowercase hexadecimal digits (CERTIFICATI.md 5.1).
std::string to_hex(const Digest& d);
// Accepts exactly 64 lowercase hexadecimal digits.
bool parse_hex_digest(std::string_view text, Digest& out);

// Replaces every CR LF pair with LF (CERTIFICATI.md 5.1: text content hash,
// fake table hash, rules hash). Other bytes are kept as they are.
std::string normalize_crlf(std::string_view bytes);

}  // namespace dv
