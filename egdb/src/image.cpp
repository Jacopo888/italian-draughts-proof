// The shared index image of egdb::Database (Options::index_image,
// docs/worklog/DATABASE_OPENING.md): what read_index_files() builds from the .idx1
// files -- the subslice table, the slices' first subslices, the block starts,
// catalogs/permutations and buckets -- written once to a file and mapped
// read-only by every later open, so that no process parses the .idx1 files
// and the tables are shared by all of them through the page cache.
//
// Untrusted, like the rest of egdb. The image is used only if it was made
// from the same files: same egdb_raw manifest (names, sizes, expected CRCs),
// same stat identity of every .idx1 and .cpr1 (size, device, inode, mtime,
// ctime), same max_pieces and table layout. Its header, file list, slices and
// every subslice descriptor are checked against the directory before use, so
// that no lookup can read outside the mapped files. A checksum covers the header
// and all six sections, including the three arrays. An image
// that does not pass is not used: open() reads the .idx1 files and rewrites it.
#include "internal.hpp"
#include "crc32c.hpp"

#include "egdb_raw/format.hpp"
#include "generated/tables.hpp"

#include <fcntl.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <linux/magic.h>
#include <unistd.h>

#include <cerrno>
#include <cstdio>
#include <cstring>
#include <map>
#include <limits>
#include <system_error>

namespace egdb {

using namespace detail;
namespace raw = egdb_raw;
namespace fmt = egdb_raw::format;

namespace {

constexpr char kMagic[8] = {'E', 'G', 'D', 'B', 'I', 'M', 'G', '1'};
constexpr std::uint64_t kVersion = 3;
constexpr std::uint64_t kAlign = 4096;

struct Header {
    char magic[8];
    std::uint64_t version, size;
    std::uint64_t sub_rec, line_size, segment, bucket_bits, max_pieces, max_loaded;  // layout and options
    std::uint64_t files, slices, subs, blocks, buckets;                             // counts
    std::uint64_t files_at, slices_at, subs_at, starts_at, meta_at, buckets_at;     // byte offsets
    std::uint64_t identity;  // Impl::source_identity
    char manifest[64];       // SHA-256 of egdb_raw's manifest, hex
    std::uint64_t checksum;  // CRC-32C of the header (this field zeroed) and the six sections
};
struct FileRec {
    char prefix[16];
    FileId idx, cpr;
};
struct SliceRec {
    std::int32_t m[4];    // bm, bk, wm, wk
    std::int32_t sub[2];  // first subslice of each colour, -1 = not stored
};
struct SubRec {
    std::uint8_t kind, single, bucket_shift, pad;
    std::uint16_t startbyte, last_end;
    std::uint32_t nblocks, first, positions, file;
    std::uint64_t bucket_at;  // its first bucket in the bucket array
    std::uint64_t stream_begin, stream_end;
};

std::uint64_t rounded(std::uint64_t x) { return (x + kAlign - 1) / kAlign * kAlign; }

// MAP_FIXED replaces only our own reservation. Round to the system page size
// too, so trimming the gaps and the eventual munmap agree on non-4-KiB hosts.
void* map_shared_image(int fd, std::size_t size) {
    constexpr std::size_t huge = 2u << 20;
    const long page = ::sysconf(_SC_PAGESIZE);
    if (page <= 0 || huge % static_cast<std::size_t>(page) != 0)
        return ::mmap(nullptr, size, PROT_READ, MAP_SHARED, fd, 0);
    const auto unit = static_cast<std::size_t>(page);
    if (size > std::numeric_limits<std::size_t>::max() - huge - unit) return MAP_FAILED;
    const std::size_t mapped = (size + unit - 1) / unit * unit;
    void* reserve = ::mmap(nullptr, mapped + huge, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (reserve == MAP_FAILED) return reserve;
    const auto begin = reinterpret_cast<std::uintptr_t>(reserve);
    const auto aligned = (begin + huge - 1) / huge * huge;
    const std::size_t prefix = aligned - begin;
    void* p = ::mmap(reinterpret_cast<void*>(aligned), mapped, PROT_READ, MAP_SHARED | MAP_FIXED, fd, 0);
    if (p == MAP_FAILED) { ::munmap(reserve, mapped + huge); return p; }
    if (prefix) ::munmap(reserve, prefix);
    ::munmap(static_cast<char*>(p) + mapped, huge - prefix);
    return p;
}

std::uint32_t image_crc(Header h, const void* files, const void* slices, const void* subs,
                        const void* starts, const void* meta, const void* buckets) {
    h.checksum = 0;
    std::uint32_t c = image_crc_update(0, &h, sizeof h);
    c = image_crc_update(c, files, h.files * sizeof(FileRec));
    c = image_crc_update(c, slices, h.slices * sizeof(SliceRec));
    c = image_crc_update(c, subs, h.subs * sizeof(SubRec));
    c = image_crc_update(c, starts, h.blocks * 4);
    c = image_crc_update(c, meta, h.blocks * 2);
    return image_crc_update(c, buckets, h.buckets * 4);
}

void write_all(int fd, std::uint64_t offset, const void* data, std::uint64_t n, const std::string& path) {
    const auto* p = static_cast<const char*>(data);
    while (n > 0) {
        const ssize_t w = ::pwrite(fd, p, static_cast<std::size_t>(std::min<std::uint64_t>(n, 1u << 30)), static_cast<off_t>(offset));
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) throw std::system_error(errno, std::generic_category(), "egdb: cannot write " + path);
        p += w;
        offset += static_cast<std::uint64_t>(w);
        n -= static_cast<std::uint64_t>(w);
    }
}

}  // namespace

namespace detail {
ImageLock::ImageLock(const std::string& path) {
    fd_ = ::open(path.c_str(), O_CREAT | O_RDWR | O_CLOEXEC, 0644);
    if (fd_ < 0) return;
    int r;
    do r = ::flock(fd_, LOCK_EX);
    while (r != 0 && errno == EINTR);
    if (r != 0) {
        ::close(fd_);
        fd_ = -1;
    }
}
ImageLock::~ImageLock() {
    if (fd_ >= 0) ::close(fd_);  // releases the lock
}
}  // namespace detail

// The same canonical text as egdb_raw's Database::manifest() (egdb_raw/README.md).
std::string Database::Impl::manifest_of(const std::vector<File>& files) {
    std::map<std::string, std::uint64_t> sizes;
    for (const File& f : files) {
        sizes[f.prefix + ".cpr1"] = f.size;
        sizes[f.prefix + ".idx1"] = f.idx_id.size;
    }
    std::string lines;
    std::size_t count = 0;
    for (const raw::tables::CrcEntry& e : raw::tables::kCrcTable) {
        const auto it = sizes.find(e.name);
        if (it == sizes.end()) continue;
        char crc[9];
        std::snprintf(crc, sizeof crc, "%08x", e.crc);
        lines += std::string(e.name) + " " + std::to_string(it->second) + " " + crc + "\n";
        ++count;
    }
    return fmt::sha256_hex("egdb_raw-manifest 1\nkind kingsrow2\nfiles " + std::to_string(count) + "\n" + lines);
}

void Database::Impl::write_image(const std::string& path) const {
    Header h{};
    std::memcpy(h.magic, kMagic, sizeof kMagic);
    h.version = kVersion;
    h.sub_rec = sizeof(SubRec);
    h.line_size = sizeof(Line);
    h.segment = kSeg;
    h.bucket_bits = EGDB_BUCKET_BITS;
    h.max_pieces = static_cast<std::uint64_t>(options.max_pieces);
    h.max_loaded = static_cast<std::uint64_t>(max_loaded);
    h.files = files.size();
    h.slices = slices.size();
    h.subs = subs.size();
    h.blocks = total_blocks;
    h.buckets = bucket_count;
    h.identity = source_identity;
    if (manifest_hex.size() != 64) throw std::logic_error("egdb: manifest digest");
    std::memcpy(h.manifest, manifest_hex.data(), 64);
    h.files_at = rounded(sizeof(Header));
    h.slices_at = rounded(h.files_at + h.files * sizeof(FileRec));
    h.subs_at = rounded(h.slices_at + h.slices * sizeof(SliceRec));
    h.starts_at = rounded(h.subs_at + h.subs * sizeof(SubRec));
    h.meta_at = rounded(h.starts_at + h.blocks * 4);
    h.buckets_at = rounded(h.meta_at + h.blocks * 2);
    h.size = rounded(h.buckets_at + h.buckets * 4);

    std::vector<FileRec> fr(files.size());
    for (std::size_t i = 0; i < files.size(); ++i) {
        if (files[i].prefix.size() >= sizeof fr[i].prefix) throw std::logic_error("egdb: file prefix too long");
        std::memcpy(fr[i].prefix, files[i].prefix.data(), files[i].prefix.size());
        fr[i].idx = files[i].idx_id;
        fr[i].cpr = files[i].cpr_id;
    }
    std::vector<SliceRec> sr(slices.size());
    for (std::size_t i = 0; i < slices.size(); ++i) {
        const SliceDesc& d = slices[i];
        sr[i] = SliceRec{{d.m.bm, d.m.bk, d.m.wm, d.m.wk}, {d.sub[0], d.sub[1]}};
    }
    const auto* bu = static_cast<const std::uint32_t*>(bucket_region.get());
    std::vector<SubRec> br(subs.size());
    for (std::size_t i = 0; i < subs.size(); ++i) {
        const Sub& s = subs[i];
        if (s.kind != kSingle && s.kind != kCompressed) throw std::logic_error("egdb: image written after flat arrays");
        br[i] = SubRec{s.kind, s.single, s.bucket_shift, 0, s.startbyte, s.last_end, s.nblocks, s.first, s.positions, s.file,
                       s.kind == kCompressed ? static_cast<std::uint64_t>(s.bucket - bu) : 0, s.stream_begin, s.stream_end};
    }

    h.checksum = image_crc(h, fr.data(), sr.data(), br.data(), start, meta, bu);
    std::string temporary = path + ".tmp.XXXXXX";
    int fd = ::mkostemp(temporary.data(), O_CLOEXEC);  // never follow a leftover temporary symlink
    if (fd < 0) throw std::system_error(errno, std::generic_category(), "egdb: cannot create " + temporary);
    try {
        if (::ftruncate(fd, static_cast<off_t>(h.size)) != 0) throw std::system_error(errno, std::generic_category(), "egdb: size " + temporary);
        write_all(fd, h.files_at, fr.data(), fr.size() * sizeof(FileRec), temporary);
        write_all(fd, h.slices_at, sr.data(), sr.size() * sizeof(SliceRec), temporary);
        write_all(fd, h.subs_at, br.data(), br.size() * sizeof(SubRec), temporary);
        write_all(fd, h.starts_at, start, h.blocks * 4, temporary);
        write_all(fd, h.meta_at, meta, h.blocks * 2, temporary);
        write_all(fd, h.buckets_at, bu, h.buckets * 4, temporary);
        write_all(fd, 0, &h, sizeof h, temporary);  // the header last
        if (::fdatasync(fd) != 0) throw std::system_error(errno, std::generic_category(), "egdb: sync " + temporary);
        const int closing = fd;
        fd = -1;  // close must not be retried, even if it reports an error
        if (::close(closing) != 0) {
            throw std::system_error(errno, std::generic_category(), "egdb: close " + temporary);
        }
    } catch (...) {
        if (fd >= 0) ::close(fd);
        ::unlink(temporary.c_str());
        throw;
    }
    if (::rename(temporary.c_str(), path.c_str()) != 0) {
        const int e = errno;
        ::unlink(temporary.c_str());
        throw std::system_error(e, std::generic_category(), "egdb: cannot publish " + path);
    }
}

bool Database::Impl::map_image(const std::string& path) {
    const int fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) return false;
    struct stat st{};
    Header h{};
    const bool read_ok = ::fstat(fd, &st) == 0 && ::pread(fd, &h, sizeof h, 0) == static_cast<ssize_t>(sizeof h);
    auto section = [&](std::uint64_t at, std::uint64_t count, std::uint64_t each) {
        return at % 8 == 0 && at >= sizeof(Header) && at <= h.size && count <= (h.size - at) / each;
    };
    const bool header_ok =
        read_ok && std::memcmp(h.magic, kMagic, sizeof kMagic) == 0 && h.version == kVersion &&
        h.size == static_cast<std::uint64_t>(st.st_size) && h.sub_rec == sizeof(SubRec) && h.line_size == sizeof(Line) &&
        h.segment == kSeg && h.bucket_bits == EGDB_BUCKET_BITS && h.max_pieces == static_cast<std::uint64_t>(options.max_pieces) &&
        h.max_loaded == static_cast<std::uint64_t>(max_loaded) && h.files == files.size() && h.slices == slices.size() &&
        h.identity == source_identity && manifest_hex.size() == 64 && std::memcmp(h.manifest, manifest_hex.data(), 64) == 0 &&
        h.blocks < (std::uint64_t{1} << 32) && section(h.files_at, h.files, sizeof(FileRec)) &&
        section(h.slices_at, h.slices, sizeof(SliceRec)) && section(h.subs_at, h.subs, sizeof(SubRec)) &&
        section(h.starts_at, h.blocks, 4) && section(h.meta_at, h.blocks, 2) && section(h.buckets_at, h.buckets, 4) &&
        h.starts_at % 4 == 0 && h.buckets_at % 4 == 0;
    if (!header_ok) {
        ::close(fd);
        return false;
    }
    struct statfs fs{};
    const bool large_shared = options.huge_pages && !options.index_image_huge_copy &&
        ::fstatfs(fd, &fs) == 0 && fs.f_type == TMPFS_MAGIC;
    void* p = large_shared ? map_shared_image(fd, h.size) : ::mmap(nullptr, h.size, PROT_READ, MAP_SHARED, fd, 0);
    ::close(fd);
    if (p == MAP_FAILED) return false;
    const auto unmap = [&](void* q) { ::munmap(q, h.size); };
    std::unique_ptr<void, decltype(unmap)> mapping(p, unmap);
    if (large_shared) {
        ::madvise(p, h.size, MADV_HUGEPAGE);
        constexpr int kCollapse = 25;  // Linux MADV_COLLAPSE, including older libc headers
        ::madvise(p, h.size, kCollapse);  // best effort; shared backing pages, no per-process copy
    }
    const auto* base = static_cast<const std::uint8_t*>(p);
    auto reject = [] { return false; };
    if (h.checksum != image_crc(h, base + h.files_at, base + h.slices_at, base + h.subs_at,
                               base + h.starts_at, base + h.meta_at, base + h.buckets_at)) return reject();
    // Files: the same names and stat identities, in the same order.
    const auto* fr = reinterpret_cast<const FileRec*>(base + h.files_at);
    for (std::size_t i = 0; i < files.size(); ++i) {
        if (fr[i].prefix[sizeof fr[i].prefix - 1] != '\0' || files[i].prefix != fr[i].prefix || !(fr[i].idx == files[i].idx_id) ||
            !(fr[i].cpr == files[i].cpr_id)) {
            return reject();
        }
    }
    // Slices: the same materials; each stored colour owns num_subslices consecutive subslices,
    // every subslice is owned exactly once, every slice has a colour (FORMATO 6).
    std::map<std::string, std::uint32_t> file_of;
    for (std::uint32_t i = 0; i < files.size(); ++i) file_of[files[i].prefix] = i;
    const auto* sr = reinterpret_cast<const SliceRec*>(base + h.slices_at);
    struct Owner {
        std::int32_t slice = -1;
        std::uint32_t k = 0;
    };
    std::vector<Owner> owner(h.subs);
    for (std::size_t i = 0; i < slices.size(); ++i) {
        const SliceDesc& d = slices[i];
        if (sr[i].m[0] != d.m.bm || sr[i].m[1] != d.m.bk || sr[i].m[2] != d.m.wm || sr[i].m[3] != d.m.wk) return reject();
        if (sr[i].sub[0] < 0 && sr[i].sub[1] < 0) return reject();
        const std::uint64_t ns = fmt::num_subslices(raw::Material{d.m.bm, d.m.bk, d.m.wm, d.m.wk});
        for (int c = 0; c < 2; ++c) {
            if (sr[i].sub[c] < -1) return reject();
            if (sr[i].sub[c] < 0) continue;
            const auto first = static_cast<std::uint64_t>(sr[i].sub[c]);
            if (first > h.subs || ns > h.subs - first) return reject();
            for (std::uint64_t k = 0; k < ns; ++k) {
                if (owner[first + k].slice >= 0) return reject();
                owner[first + k] = Owner{static_cast<std::int32_t>(i), static_cast<std::uint32_t>(k)};
            }
        }
    }
    // Subslices: every field that a lookup uses to address memory is within its file,
    // the block arrays or the bucket array.
    const auto* br = reinterpret_cast<const SubRec*>(base + h.subs_at);
    std::vector<Sub> loaded(h.subs);
    const auto* buckets = reinterpret_cast<const std::uint32_t*>(base + h.buckets_at);
    for (std::size_t i = 0; i < h.subs; ++i) {
        const SubRec& r = br[i];
        if (owner[i].slice < 0) return reject();
        const SliceDesc& d = slices[static_cast<std::size_t>(owner[i].slice)];
        const std::uint64_t expected = std::min<std::uint64_t>(fmt::kSubslice, d.size - std::uint64_t{owner[i].k} * fmt::kSubslice);
        const auto it = file_of.find(fmt::slice_file_prefix(raw::Material{d.m.bm, d.m.bk, d.m.wm, d.m.wk}));
        if (it == file_of.end() || r.file != it->second || r.positions != expected) return reject();
        Sub& s = loaded[i];
        s.file = r.file;
        s.positions = r.positions;
        if (r.kind == kSingle) {
            if (r.single > 3) return reject();
            s.kind = kSingle;
            s.single = r.single;
            continue;
        }
        if (r.kind != kCompressed) return reject();
        const File& f = files[r.file];
        const std::uint64_t last_block_start = (r.stream_begin / kBlock + std::uint64_t{r.nblocks} - 1) * kBlock;
        const std::uint64_t nb = r.positions == 0 || r.bucket_shift > 31 ? 0 : ((std::uint64_t{r.positions} - 1) >> r.bucket_shift) + 1;
        if (r.nblocks == 0 || std::uint64_t{r.first} + r.nblocks > h.blocks || r.stream_begin >= r.stream_end ||
            r.stream_end > f.size || r.startbyte != r.stream_begin % kBlock || r.stream_end <= last_block_start ||
            r.stream_end - last_block_start != r.last_end || r.last_end > kBlock || nb == 0 || r.bucket_at > h.buckets ||
            nb > h.buckets - r.bucket_at) {
            return reject();
        }
        s.kind = kCompressed;
        s.bucket_shift = r.bucket_shift;
        s.startbyte = r.startbyte;
        s.last_end = r.last_end;
        s.nblocks = r.nblocks;
        s.first = r.first;
        s.stream_begin = r.stream_begin;
        s.stream_end = r.stream_end;
        s.data = f.data + r.stream_begin / kBlock * kBlock;
        s.bucket = buckets + r.bucket_at;
    }
    // Accepted: install.
    subs = std::move(loaded);
    for (std::size_t i = 0; i < slices.size(); ++i) {
        slices[i].sub[0] = sr[i].sub[0];
        slices[i].sub[1] = sr[i].sub[1];
    }
    total_blocks = static_cast<std::uint32_t>(h.blocks);
    bucket_count = h.buckets;
    start = reinterpret_cast<const std::uint32_t*>(base + h.starts_at);
    meta = reinterpret_cast<const std::uint16_t*>(base + h.meta_at);
    line_region = Region(h.blocks * sizeof(Line), options.huge_pages);  // private, built on use as without image
    lines = static_cast<Line*>(line_region.get());
    ::madvise(p, h.size, MADV_RANDOM);
    // Optionally a private copy of the three tables in memory eligible for THP (Options::index_image_huge_copy).
    if (options.index_image_huge_copy) {
        start_region = Region(h.blocks * 4, options.huge_pages);
        meta_region = Region(h.blocks * 2, options.huge_pages);
        bucket_region = Region(h.buckets * 4, options.huge_pages);
        if (h.blocks) std::memcpy(start_region.get(), base + h.starts_at, h.blocks * 4);
        if (h.blocks) std::memcpy(meta_region.get(), base + h.meta_at, h.blocks * 2);
        if (h.buckets) std::memcpy(bucket_region.get(), base + h.buckets_at, h.buckets * 4);
        start = static_cast<const std::uint32_t*>(start_region.get());
        meta = static_cast<const std::uint16_t*>(meta_region.get());
        const auto* bu = static_cast<const std::uint32_t*>(bucket_region.get());
        for (Sub& s : subs) {
            if (s.kind == kCompressed) s.bucket = bu + (s.bucket - buckets);
        }
    }
    image_mapping = mapping.release();
    image_size = h.size;
    return true;
}

}  // namespace egdb
