// Internal layout of egdb::Database (not installed). See docs/worklog/FAST_EGDB_READER.md
// for the reasons behind every structure; FORMATO = docs/EGDB_FORMAT.md.
#pragma once

#include "egdb/egdb.hpp"

#include <atomic>
#include <bit>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#if defined(__BMI2__)
#include <immintrin.h>
#endif

#ifndef EGDB_STATS
#define EGDB_STATS 0
#endif
#if EGDB_STATS
#define EGDB_STAT(field, amount) (::egdb::thread_stats().field += (amount))
#else
#define EGDB_STAT(field, amount) ((void)0)
#endif

// Experiment switch: scan 8 code bytes per step (1) or 4 (0).
#ifndef EGDB_SCAN8
#define EGDB_SCAN8 1
#endif

// Measurement switches; defaults are selected with the cluster jobs.
#ifndef EGDB_LINE_META
#define EGDB_LINE_META 1
#endif
#ifndef EGDB_BATCH_GROUP
#define EGDB_BATCH_GROUP 32
#endif
#ifndef EGDB_PREFETCH4
#define EGDB_PREFETCH4 1
#endif
#ifndef EGDB_SCAN_PAIR
#define EGDB_SCAN_PAIR 1
#endif
#ifndef EGDB_FUSED_LAYOUT
#define EGDB_FUSED_LAYOUT 1
#endif
#ifndef EGDB_BUCKET_BITS
#define EGDB_BUCKET_BITS 1
#endif
#ifndef EGDB_SMALL_COLEX
#define EGDB_SMALL_COLEX 1
#endif

#define EGDB_LIKELY(x) __builtin_expect(!!(x), 1)
#define EGDB_UNLIKELY(x) __builtin_expect(!!(x), 0)

namespace egdb::detail {

// ------------------------------------------------------------ bit tricks
inline std::uint32_t pext32(std::uint32_t x, std::uint32_t mask) {
#if defined(__BMI2__)
    return _pext_u32(x, mask);
#else
    std::uint32_t r = 0;
    for (std::uint32_t bit = 1; mask != 0; bit <<= 1) {
        if (x & mask & (0u - mask)) r |= bit;
        mask &= mask - 1;
    }
    return r;
#endif
}

inline std::uint32_t pdep32(std::uint32_t x, std::uint32_t mask) {
#if defined(__BMI2__)
    return _pdep_u32(x, mask);
#else
    std::uint32_t r = 0;
    for (std::uint32_t bit = 1; mask != 0; bit <<= 1) {
        if (x & bit) r |= mask & (0u - mask);
        mask &= mask - 1;
    }
    return r;
#endif
}

// Bit i -> bit 31 - i (FORMATO 3.3, rev32).
inline std::uint32_t rev32(std::uint32_t x) {
    x = __builtin_bswap32(x);
    x = ((x >> 4) & 0x0F0F0F0Fu) | ((x & 0x0F0F0F0Fu) << 4);
    x = ((x >> 2) & 0x33333333u) | ((x & 0x33333333u) << 2);
    return ((x >> 1) & 0x55555555u) | ((x & 0x55555555u) << 1);
}

// Next integer with the same number of set bits (= next combination in
// colex order). x != 0.
inline std::uint32_t next_combination(std::uint32_t x) {
    const std::uint32_t c = x & (0u - x);
    const std::uint32_t r = x + c;
    return (((r ^ x) >> 2) >> std::countr_zero(x)) | r;
}

// ------------------------------------------------------------ binomials (FORMATO 4.1)
struct Binomials {
    std::uint32_t c[33][8];  // C(n, k), 0 when k > n
    constexpr Binomials() : c{} {
        for (int n = 0; n <= 32; ++n) {
            c[n][0] = 1;
            for (int k = 1; k < 8; ++k) c[n][k] = n == 0 ? 0 : c[n - 1][k - 1] + c[n - 1][k];
        }
    }
};
inline constexpr Binomials kBinom{};

// Colex rank of the set bits of x: sum over the i-th lowest bit b_i of C(b_i, i).
inline std::uint32_t colex(std::uint32_t x) {
    std::uint32_t r = 0;
    int i = 1;
    while (x != 0) {
        r += kBinom.c[std::countr_zero(x)][i++];
        x &= x - 1;
    }
    return r;
}

// The same for at most 5 bits, without branches: always 5 steps; once the
// bits are exhausted the sentinel bit 32 selects a row of zeros.
struct ColexTable {
    std::uint32_t c[33][6];
    constexpr ColexTable() : c{} {
        for (int n = 0; n < 32; ++n)
            for (int k = 0; k < 6; ++k) c[n][k] = kBinom.c[n][k];
    }
};
inline constexpr ColexTable kColex{};
inline std::uint32_t colex5(std::uint32_t x) {
    constexpr std::uint64_t kSentinel = std::uint64_t{1} << 32;
    std::uint64_t y = x | kSentinel;
    std::uint32_t r = 0;
#define EGDB_COLEX_STEP(i)                       \
    r += kColex.c[std::countr_zero(y)][i];       \
    y = (y & (y - 1)) | kSentinel;
    EGDB_COLEX_STEP(1) EGDB_COLEX_STEP(2) EGDB_COLEX_STEP(3) EGDB_COLEX_STEP(4) EGDB_COLEX_STEP(5)
#undef EGDB_COLEX_STEP
    return r;
}

// Byte contributions to colex, indexed by bit offset and the number of
// earlier pieces. At most five pieces enter a rank in this database.
struct ColexBytes {
    std::uint32_t rank[4][6][256] = {};
    constexpr ColexBytes() {
        for (int chunk = 0; chunk < 4; ++chunk)
            for (int prior = 0; prior <= 5; ++prior)
                for (int byte = 0; byte < 256; ++byte) {
                    int count = prior;
                    for (int bit = 0; bit < 8; ++bit)
                        if ((byte >> bit) & 1) {
                            ++count;
                            if (count <= 5) rank[chunk][prior][byte] += kBinom.c[chunk * 8 + bit][count];
                        }
                }
    }
};
inline constexpr ColexBytes kColexBytes{};
inline std::uint32_t colex_bytes(std::uint32_t x) {
    return kColexBytes.rank[0][0][x & 255] +
           kColexBytes.rank[1][std::popcount(x & 255)][(x >> 8) & 255] +
           kColexBytes.rank[2][std::popcount(x & 65535)][(x >> 16) & 255] +
           kColexBytes.rank[3][std::popcount(x & 16777215)][x >> 24];
}

inline constexpr std::uint8_t kColex4[16] = {0, 0, 1, 0, 2, 1, 2, 0, 3, 3, 4, 1, 5, 2, 3, 0};

// Inverse of colex for k bits.
inline std::uint32_t colex_unrank(std::uint32_t r, int k) {
    std::uint32_t x = 0;
    int c = 31;
    for (int i = k; i >= 1; --i) {
        while (kBinom.c[c][i] > r) --c;
        x |= 1u << c;
        r -= kBinom.c[c][i];
        --c;
    }
    return x;
}

// ------------------------------------------------------------ Tunstall tables (FORMATO 5.3, 5.4)
struct CodeTables {
    std::uint16_t rl[30][256];       // run length of the code
    std::uint8_t single[30][256];    // virtual value if the code is one run, else 0xFF
    std::uint16_t off[30][256];      // offset of the run list in egdb_raw::tables::kValueRuns
};
const CodeTables& code_tables();
// Virtual value (0..2) at offset r inside a multi-run code.
int multi_run_value(int cat, int code, std::uint32_t r);

// ------------------------------------------------------------ the database
inline constexpr std::uint32_t kBlock = 4096;
#ifndef EGDB_SEG_BYTES
#define EGDB_SEG_BYTES 256
#endif
inline constexpr std::uint32_t kSeg = EGDB_SEG_BYTES;  // checkpoint granularity (bytes): 128, 256, 512, 1024
inline constexpr int kSegs = kBlock / kSeg;            // default: 16 segments, 15 checkpoints
static_assert(kSegs >= 2 && (kSegs & (kSegs - 1)) == 0);

// One cache line per block: state (0 = not built, bit 0 = built, bits 1..16
// = catalog | vmap << 8) and cum[j] =
// positions coded in the block before byte (j + 1) * kSeg (counted from the
// first code of the block's stream part). Written once, idempotently;
// accessed through GCC atomics (relaxed for cum, release/acquire for state).
struct alignas(kSegs * 4 >= 64 ? 64 : kSegs * 4) Line {
    std::uint32_t state;
    std::uint32_t cum[kSegs - 1];
};
static_assert(sizeof(Line) == (kSegs * 4 >= 64 ? (kSegs * 4 + 63) / 64 * 64 : kSegs * 4));

enum : std::uint8_t { kSingle = 0, kFlat = 1, kCompressed = 2 };
enum : std::uint8_t { kStatusStored = 0, kStatusNotCovered = 1, kStatusNotStored = 2 };

struct alignas(64) Sub {  // one cache line per subslice (FORMATO 4.4)
    std::uint8_t kind = kSingle;
    std::uint8_t single = 0;          // real value 0..3 (kSingle)
    std::uint8_t bucket_shift = 31;
    std::uint8_t direct_shift = 0;
    std::uint16_t startbyte = 0;      // first byte in block 0
    std::uint16_t last_end = 0;       // end of the stream in its last block (1..4096)
    std::uint32_t nblocks = 0;
    std::uint32_t first = 0;          // global number of block 0 (into start / meta / lines)
    std::uint32_t positions = 0;      // positions of the subslice (<= 2^31)
    std::uint32_t file = 0;
    const std::uint32_t* bucket = nullptr;  // bucket[i >> bucket_shift] = a block k with start[k] <= i
    const std::uint8_t* data = nullptr;     // block 0 of the stream in the mapping
    // kFlat: packed values; kCompressed: optional directory of original codes.
    const std::uint8_t* flat = nullptr;
    const std::uint64_t* direct() const { return reinterpret_cast<const std::uint64_t*>(flat); }
    std::uint64_t stream_begin = 0, stream_end = 0;  // bytes of the .cpr1
};
static_assert(sizeof(Sub) == 64);

struct SliceDesc {  // one normalised slice (FORMATO 4.3)
    Material m;
    std::uint64_t size = 0;
    std::uint32_t bkrange = 1, wkrange = 1;
    std::uint32_t bmrange[5] = {}, bm0range[5] = {};
    std::uint64_t mib[5] = {};  // man_index_base[nbm][nwm][bm0]
    std::int32_t sub[2] = {-1, -1};  // first Sub of each colour, -1 = not stored
};

struct MatEntry {  // unnormalised material and side to move -> what to do
    std::uint8_t status = kStatusNotCovered;
    std::uint8_t reversed = 0;
    std::uint8_t color = 0;  // normalised colour
    std::uint8_t pad = 0;
    std::int32_t slice = -1;
};
inline int mat_key(int bm, int bk, int wm, int wk, int color) { return (((bm * 6 + bk) * 6 + wm) * 6 + wk) * 2 + color; }

// Anonymous memory for the auxiliary tables (optionally transparent huge pages).
class Region {
public:
    Region() = default;
    Region(std::size_t bytes, bool huge);
    Region(Region&& o) noexcept : p_(o.p_), n_(o.n_) { o.p_ = nullptr, o.n_ = 0; }
    Region& operator=(Region&& o) noexcept;
    ~Region();
    void* get() const { return p_; }
    std::size_t size() const { return n_; }

private:
    void* p_ = nullptr;
    std::size_t n_ = 0;
};

// Identity of a file as stat() sees it: a replaced or rewritten file changes it
// (ctime cannot be set back). Keys the accelerator and the index image.
struct FileId {
    std::uint64_t size = 0, dev = 0, ino = 0, mtime_s = 0, mtime_ns = 0, ctime_s = 0, ctime_ns = 0;
    friend bool operator==(const FileId&, const FileId&) = default;
};
FileId file_id(const std::string& path, int fd = -1);

// Exclusive flock() on `path` (created if needed) while the object lives;
// held() is false if the file cannot be created or locked.
class ImageLock {
public:
    explicit ImageLock(const std::string& path);
    ~ImageLock();
    ImageLock(const ImageLock&) = delete;
    ImageLock& operator=(const ImageLock&) = delete;
    bool held() const { return fd_ >= 0; }

private:
    int fd_ = -1;
};

// Result of the first stage of a lookup.
struct Located {
    const Sub* sub;      // nullptr: v is final
    std::uint32_t index; // inside the subslice
    Value v;
};

}  // namespace egdb::detail

namespace egdb {

struct Database::Impl {
    struct File {
        std::string prefix;
        int pieces = 0;
        std::string idx_path, cpr_path;
        detail::FileId idx_id, cpr_id;  // stat() at open
        const std::uint8_t* data = nullptr;
        std::uint64_t size = 0;
    };
    Options options;
    std::string directory;
    std::string manifest_hex;  // egdb_raw's manifest of the files (names, sizes, expected CRCs)
    int max_loaded = 0;
    std::vector<File> files;
    std::vector<detail::SliceDesc> slices;
    std::vector<detail::Sub> subs;
    detail::MatEntry mat[6 * 6 * 6 * 6 * 2];
    std::int32_t slice_of[6 * 6 * 6 * 6];  // normalised material key -> slice, -1 if none

    std::uint32_t total_blocks = 0;
    detail::Region start_region, meta_region, bucket_region, line_region, flat_region;
    detail::Region direct_region;
    detail::Region flat_copy_region;
    const std::uint32_t* start = nullptr;  // start[g] = first index of global block g (FORMATO 5.1 indices[])
    const std::uint16_t* meta = nullptr;   // catalog | vmap << 8
    detail::Line* lines = nullptr;
    std::uint64_t bucket_count = 0, flat_bytes = 0, flat_subs = 0;
    double open_seconds = 0;
    void* accelerator_mapping = nullptr;
    std::uint64_t accelerator_size = 0, direct_bytes = 0;
    std::uint64_t source_identity = 14695981039346656037ull;
    bool use_checkpoints = true, use_buckets = true;  // Options::experimental_*
    bool use_direct = false;
    const detail::CodeTables* tables = nullptr;       // = &code_tables(), no static-init guard on the hot path
    // Index image (image.cpp): 0 not requested, 1 mapped, 2 built by this open,
    // 3 requested but not written (the index was read from the .idx1 files).
    int image_state = 0;
    void* image_mapping = nullptr;
    std::uint64_t image_size = 0;

    ~Impl();
    void load(const std::string& dir, const Options& o);
    void read_index_files();
    void check_sources() const;
    void build_material_table();
    void map_accelerator(const std::string& path);
    bool map_image(const std::string& path);          // false: no usable image (absent, stale, other layout)
    void write_image(const std::string& path) const;  // atomically (temporary file + rename)
    static std::string manifest_of(const std::vector<File>& files);

    // ---- hot path (lookup.cpp)
    detail::Located locate(std::uint32_t B, std::uint32_t W, std::uint32_t K, int color) const;
    Value value_in_sub(const detail::Sub& s, std::uint32_t index, bool cheap_only) const;
    std::uint32_t find_block(const detail::Sub& s, std::uint32_t index) const;
    void build_line(const detail::Sub& s, std::uint32_t k) const;
    Value decode_in_block(const detail::Sub& s, std::uint32_t k, std::uint32_t index, int seg) const;
    int find_segment(const detail::Line& line, std::uint32_t r) const;
    Value decode_direct(const detail::Sub& s, std::uint32_t index, std::uint64_t entry) const;

    // ---- sequential decoding (cursor.cpp)
    void seq_seek(Cursor::Stream& st, const detail::Sub& s, std::uint32_t index) const;
    void seq_fill(Cursor::Stream& st, std::uint32_t count, std::uint8_t* out) const;
    void decode_sub(const detail::Sub& s, std::uint32_t begin, std::uint32_t end, std::uint8_t* out) const;
    const detail::SliceDesc& desc(const Material& m) const;  // loaded slice (throws otherwise)
};

namespace detail {
// Experiment switch: 1 = branchless colex5 in the lookup path, 0 = loop.
#ifndef EGDB_BRANCHLESS_COLEX
#define EGDB_BRANCHLESS_COLEX 1
#endif
#ifndef EGDB_BYTE_COLEX
#if defined(__POPCNT__)
#define EGDB_BYTE_COLEX 1
#else
#define EGDB_BYTE_COLEX 0
#endif
#endif
#if EGDB_BYTE_COLEX
#define EGDB_COLEX colex_bytes
#elif EGDB_BRANCHLESS_COLEX
#define EGDB_COLEX colex5
#else
#define EGDB_COLEX colex
#endif
SliceDesc make_slice_desc(const Material& m);  // any normalised slice with <= 5 pieces per side
#if defined(__BMI2__)
// rank of bb among the squares not in interf: colex of the compressed set.
inline std::uint32_t rank_free(std::uint32_t bb, std::uint32_t interf) { return EGDB_COLEX(pext32(bb, ~interf)); }
#else
inline std::uint32_t rank_free(std::uint32_t bb, std::uint32_t interf) {
    std::uint32_t r = 0;
    int i = 1;
    while (bb != 0) {
        const int b = std::countr_zero(bb);
        bb &= bb - 1;
        const std::uint32_t below = (1u << b) - 1u;  // b <= 31
        r += kBinom.c[b - std::popcount(interf & below)][i++];
    }
    return r;
}
#endif

// bm, bk, wm, wk: normalised masks; rbm = rev32(bm), rwm = rev32(wm).
inline std::uint64_t slice_index(const SliceDesc& d, std::uint32_t bm, std::uint32_t bk, std::uint32_t wm, std::uint32_t wk,
                                 std::uint32_t rbm, std::uint32_t rwm) {
    const std::uint32_t bm0mask = bm & 0xFu;
    const int bm0 = std::popcount(bm0mask);
    const std::uint32_t bmindex = EGDB_COLEX(bm >> 4);
    const std::uint32_t bm0index = EGDB_SMALL_COLEX ? kColex4[bm0mask] : EGDB_COLEX(bm0mask);
    const std::uint32_t wmindex = rank_free(rwm, rbm);     // rank_rev(wm, bm) of FORMATO 4.2
    const std::uint32_t bkindex = rank_free(bk, bm | wm);
    const std::uint32_t wkindex = rank_free(wk, bm | wm | bk);
    const std::uint64_t men =
        (std::uint64_t{wmindex} * d.bmrange[bm0] + bmindex) * d.bm0range[bm0] + d.mib[bm0] + bm0index;
    return (men * d.bkrange + bkindex) * d.wkrange + wkindex;
}

}  // namespace detail

}  // namespace egdb
