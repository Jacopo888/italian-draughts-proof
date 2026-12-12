// Shift a CRC-32C by n zero bytes over GF(2), then XOR the CRC of the suffix.
inline std::uint32_t image_crc_times(const std::uint32_t* op, std::uint32_t v) {
    std::uint32_t out = 0;
    for (; v; v >>= 1, ++op) if (v & 1u) out ^= *op;
    return out;
}
inline std::uint32_t image_crc_join(std::uint32_t first, std::uint32_t second, std::size_t bytes) {
    std::uint32_t op[32], square[32];
    for (int bit = 0; bit < 32; ++bit) {
        std::uint32_t c = std::uint32_t{1} << bit;
        for (int i = 0; i < 8; ++i) c = (c >> 1) ^ (0x82f63b78u & (0u - (c & 1u)));
        op[bit] = c;
    }
    while (bytes) {
        if (bytes & 1u) first = image_crc_times(op, first);
        bytes >>= 1;
        if (!bytes) break;
        for (int bit = 0; bit < 32; ++bit) square[bit] = image_crc_times(op, op[bit]);
        for (int bit = 0; bit < 32; ++bit) op[bit] = square[bit];
    }
    return first ^ second;
}
