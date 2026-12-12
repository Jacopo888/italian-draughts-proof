// Immutable, process-shared index of the ORIGINAL compressed code bytes.
// A directory entry gives code byte, distance from the interval boundary,
// catalog and permutation. No block search or checkpoint access at lookup.
#include "internal.hpp"

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <exception>
#include <mutex>
#include <system_error>
#include <thread>

namespace egdb {
using namespace detail;
namespace {
constexpr std::uint64_t magic = 0x3149524442474545ull;
constexpr std::uint64_t align = 2ull << 20;
std::uint64_t rounded(std::uint64_t x) { return (x + align - 1) & ~(align - 1); }
struct Header {
    std::uint64_t signature, version, size, identity, blocks, subs, buckets, flat;
    std::uint64_t starts_at, meta_at, buckets_at, lines_at, flat_at, direct_at, direct_bytes;
    std::uint64_t segment, sub_size, flat_limit, flat_men, target_codes;
    char manifest[64];
};
struct Record { std::uint64_t offset, entries, shift; };
static_assert(sizeof(Record) == 24);
struct Mapping {
    void* p = nullptr;
    std::size_t size = 0;
    ~Mapping() { if (p) ::munmap(p, size); }
};
[[noreturn]] void invalid() { throw egdb_raw::FormatError("egdb: incompatible or incomplete accelerator"); }
}

void Database::build_accelerator(const std::string& path, int threads, int target_codes) const {
    if (threads < 1 || target_codes < 0 || target_codes > 4096 || path.empty())
        throw std::invalid_argument("egdb: invalid accelerator build options");
    const Impl& d = *impl_;
    if (d.accelerator_mapping) throw std::invalid_argument("egdb: build from an original reader");
    if (d.image_mapping) throw std::invalid_argument("egdb: build the accelerator from a reader opened without index_image");
    prebuild_checkpoints(threads);
    Header h{};
    h.version = 1; h.identity = d.source_identity; h.blocks = d.total_blocks;
    h.subs = d.subs.size(); h.buckets = d.bucket_count; h.flat = d.flat_bytes;
    h.segment = kSeg; h.sub_size = sizeof(Sub); h.flat_limit = d.options.flat_max_pieces;
    h.flat_men = d.options.flat_men_only;
    h.target_codes = target_codes;
    auto raw = egdb_raw::Database::open(d.directory, d.options.max_pieces);
    std::memcpy(h.manifest, raw->manifest().sha256_hex.data(), 64);
    h.starts_at = rounded(sizeof(Header) + h.subs * sizeof(Record));
    h.meta_at = rounded(h.starts_at + h.blocks * 4);
    h.buckets_at = rounded(h.meta_at + h.blocks * 2);
    h.lines_at = rounded(h.buckets_at + h.buckets * 4);
    h.flat_at = rounded(h.lines_at + h.blocks * sizeof(Line));
    h.direct_at = rounded(h.flat_at + h.flat);
    std::vector<Record> records(h.subs);
    std::uint64_t end = h.direct_at;
    for (std::size_t i = 0; i < d.subs.size(); ++i) {
        const Sub& s = d.subs[i];
        if (s.kind != kCompressed || target_codes == 0) continue;
        const std::uint64_t bytes = s.stream_end - s.stream_begin;
        // Directory space is approximately 8/target_codes bytes per code.
        const std::uint64_t interval = std::max<std::uint64_t>(1, std::uint64_t{s.positions} * target_codes / bytes);
        const unsigned shift = std::min<unsigned>(30, 63 - std::countl_zero(interval));
        const std::uint64_t entries = ((std::uint64_t{s.positions} - 1) >> shift) + 1;
        records[i] = {end, entries, shift};
        end += entries * 8;
    }
    h.direct_bytes = end - h.direct_at;
    h.size = rounded(end);
    std::string temporary = path + ".tmp-XXXXXX";
    const int fd = ::mkstemp(temporary.data());
    if (fd < 0) throw std::system_error(errno, std::generic_category(), "egdb: create accelerator");
    try {
        if (::ftruncate(fd, h.size)) throw std::system_error(errno, std::generic_category(), "egdb: size accelerator");
#ifdef SYS_fallocate
        // Reserve space when the filesystem supports it, so quota exhaustion
        // is reported before constructing a large, sparse mmap output.
        if (::syscall(SYS_fallocate, fd, 0, 0, h.size) && errno != EOPNOTSUPP && errno != ENOSYS && errno != EINVAL)
            throw std::system_error(errno, std::generic_category(), "egdb: reserve accelerator");
#endif
        Mapping map;
        map.size = h.size;
        map.p = ::mmap(nullptr, map.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (map.p == MAP_FAILED) { map.p = nullptr; throw std::system_error(errno, std::generic_category(), "egdb: map accelerator"); }
        auto* p = static_cast<std::uint8_t*>(map.p);
        auto copy = [&](std::uint64_t offset, const void* data, std::uint64_t n) { if (n) std::memcpy(p + offset, data, n); };
        copy(sizeof(Header), records.data(), records.size() * sizeof(Record));
        copy(h.starts_at, d.start, h.blocks * 4);
        copy(h.meta_at, d.meta, h.blocks * 2);
        copy(h.buckets_at, d.bucket_region.get(), h.buckets * 4);
        copy(h.lines_at, d.lines, h.blocks * sizeof(Line));
        copy(h.flat_at, d.flat_region.get(), h.flat);
        std::atomic<std::size_t> next{0};
        std::exception_ptr error;
        std::mutex mutex;
        auto work = [&] {
            try {
                for (;;) {
                    const std::size_t i = next.fetch_add(1);
                    if (i >= d.subs.size()) break;
                    const Sub& s = d.subs[i];
                    const Record& rec = records[i];
                    if (!rec.entries) continue;
                    auto* entries = reinterpret_cast<std::uint64_t*>(p + rec.offset);
                    std::uint64_t b = 0;
                    for (std::uint32_t k = 0; k < s.nblocks; ++k) {
                        const std::uint16_t meta = d.meta[s.first + k];
                        const auto* rl = d.tables->rl[meta & 255];
                        const std::uint32_t begin = k ? 0 : s.startbyte;
                        const std::uint32_t stop = k + 1 == s.nblocks ? s.last_end : kBlock;
                        std::uint64_t n = d.start[s.first + k];
                        for (std::uint32_t j = begin; j < stop; ++j) {
                            const std::uint64_t code_end = n + rl[s.data[std::size_t{k} * kBlock + j]];
                            while (b < rec.entries && (b << rec.shift) < code_end) {
                                const std::uint64_t boundary = b << rec.shift;
                                const std::uint64_t offset = std::uint64_t{k} * kBlock + j;
                                if (boundary < n || boundary - n > 65535 || offset > UINT32_MAX) invalid();
                                entries[b++] = offset | ((boundary - n) << 32) | (std::uint64_t{meta} << 48);
                            }
                            n = code_end;
                        }
                    }
                    if (b != rec.entries) invalid();
                }
            } catch (...) { std::lock_guard lock(mutex); if (!error) error = std::current_exception(); }
        };
        std::vector<std::thread> pool;
        for (int t = 1; t < threads; ++t) pool.emplace_back(work);
        work();
        for (auto& t : pool) t.join();
        if (error) std::rethrow_exception(error);
        // Publish only after the entire index is complete and durable.
        h.signature = magic;
        copy(0, &h, sizeof h);
        if (::msync(map.p, map.size, MS_SYNC) || ::fsync(fd))
            throw std::system_error(errno, std::generic_category(), "egdb: flush accelerator");
        if (::rename(temporary.c_str(), path.c_str()))
            throw std::system_error(errno, std::generic_category(), "egdb: publish accelerator");
        ::close(fd);
    } catch (...) { ::close(fd); ::unlink(temporary.c_str()); throw; }
}

void Database::Impl::map_accelerator(const std::string& path) {
    const int fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) throw std::system_error(errno, std::generic_category(), "egdb: open accelerator");
    struct stat st{};
    Header h{};
    const bool ok = !::fstat(fd, &st) && ::pread(fd, &h, sizeof h, 0) == sizeof h;
    if (!ok) { ::close(fd); invalid(); }
    if (h.signature != magic || h.version != 1 || h.size != static_cast<std::uint64_t>(st.st_size) ||
        h.identity != source_identity || h.blocks != total_blocks || h.subs != subs.size() ||
        h.buckets != bucket_count || h.flat != flat_bytes || h.segment != kSeg ||
        h.sub_size != sizeof(Sub) || h.flat_limit != static_cast<std::uint64_t>(options.flat_max_pieces) ||
        h.flat_men != options.flat_men_only || h.target_codes > 4096) {
        ::close(fd); invalid();
    }
    auto range = [&](std::uint64_t offset, std::uint64_t bytes) {
        return offset % 8 == 0 && offset >= sizeof(Header) + h.subs * sizeof(Record) &&
            offset <= h.size && bytes <= h.size - offset;
    };
    if (!range(h.starts_at, h.blocks * 4) || !range(h.meta_at, h.blocks * 2) ||
        !range(h.buckets_at, h.buckets * 4) || !range(h.lines_at, h.blocks * sizeof(Line)) ||
        !range(h.flat_at, h.flat) || !range(h.direct_at, h.direct_bytes) ||
        h.lines_at % alignof(Line) != 0) { ::close(fd); invalid(); }
    Mapping mapping;
    mapping.size = h.size;
    mapping.p = ::mmap(nullptr, h.size, PROT_READ, MAP_SHARED, fd, 0);
    const int e = errno;
    ::close(fd);
    if (mapping.p == MAP_FAILED) { mapping.p = nullptr; throw std::system_error(e, std::generic_category(), "egdb: map accelerator"); }
    auto* p = static_cast<std::uint8_t*>(mapping.p);
    const auto* rec = reinterpret_cast<const Record*>(p + sizeof(Header));
    // Validate every descriptor before changing any pointer in the reader.
    std::uint64_t end = h.direct_at;
    for (std::size_t i = 0; i < subs.size(); ++i) {
        const Sub& s = subs[i];
        if (s.kind != kCompressed) { if (rec[i].entries) invalid(); continue; }
        if (h.target_codes == 0) {
            if (rec[i].entries || rec[i].offset || rec[i].shift) invalid();
            continue;
        }
        if (rec[i].shift > 30 || rec[i].offset != end ||
            rec[i].entries != ((std::uint64_t{s.positions} - 1) >> rec[i].shift) + 1 ||
            !range(rec[i].offset, rec[i].entries * 8)) invalid();
        end += rec[i].entries * 8;
    }
    if (end != h.direct_at + h.direct_bytes) invalid();
    const auto* bu = reinterpret_cast<const std::uint32_t*>(p + h.buckets_at);
    const std::uint8_t* fl = p + h.flat_at;
    if (options.accelerator_flat_huge_copy) {
        flat_copy_region = Region(h.flat, options.huge_pages);
        if (h.flat) std::memcpy(flat_copy_region.get(), fl, h.flat);
        fl = static_cast<const std::uint8_t*>(flat_copy_region.get());
    }
    const std::uint8_t* direct = p + h.direct_at;
    if (options.accelerator_huge_copy) {
        direct_region = Region(h.direct_bytes, options.huge_pages);
        if (h.direct_bytes) std::memcpy(direct_region.get(), direct, h.direct_bytes);
        direct = static_cast<const std::uint8_t*>(direct_region.get());
    }
    for (std::size_t i = 0; i < subs.size(); ++i) {
        Sub& s = subs[i];
        if (s.bucket && !options.accelerator_checkpoint_huge_copy)
            s.bucket = bu + (s.bucket - static_cast<const std::uint32_t*>(bucket_region.get()));
        if (s.kind == kFlat) s.flat = fl + (s.flat - static_cast<const std::uint8_t*>(flat_region.get()));
        if (rec[i].entries) {
            s.flat = direct + (rec[i].offset - h.direct_at);
            s.direct_shift = static_cast<std::uint8_t>(rec[i].shift);
        }
    }
    if (options.accelerator_checkpoint_huge_copy) {
        // The original start/meta/bucket regions were already constructed
        // from the same, identity-checked .idx1. Only the lines need copying.
        if (h.blocks) std::memcpy(lines, p + h.lines_at, h.blocks * sizeof(Line));
    } else {
        start = reinterpret_cast<const std::uint32_t*>(p + h.starts_at);
        meta = reinterpret_cast<const std::uint16_t*>(p + h.meta_at);
        lines = reinterpret_cast<Line*>(p + h.lines_at);
        start_region = {}; meta_region = {}; bucket_region = {}; line_region = {};
    }
    flat_region = {};
    accelerator_mapping = mapping.p; accelerator_size = mapping.size; direct_bytes = h.direct_bytes;
    use_direct = h.target_codes != 0;
    mapping.p = nullptr;
}
} // namespace egdb
