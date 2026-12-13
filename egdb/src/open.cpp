// egdb::Database::open: parses the .idx1 files with egdb_raw's parser, maps
// the .cpr1 files, builds the flat lookup tables of docs/worklog/FAST_EGDB_READER.md.
// The structural checks repeat those of egdb_raw (FORMATO 2, 5.1, 5.2, 6) so
// that no lookup can read outside the stream of its subslice.
#include "internal.hpp"

#include "egdb_raw/format.hpp"
#include "generated/tables.hpp"

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <fstream>
#include <mutex>
#include <sstream>
#include <system_error>
#include <thread>

namespace egdb {

namespace raw = egdb_raw;
namespace fmt = egdb_raw::format;
using namespace detail;

// ------------------------------------------------------------ small helpers
namespace detail {

Region::Region(std::size_t bytes, bool huge) {
    if (bytes == 0) return;
    constexpr std::size_t kHuge = std::size_t{2} << 20;
    n_ = (bytes + kHuge - 1) / kHuge * kHuge;
    void* p = ::mmap(nullptr, n_, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (p == MAP_FAILED) throw std::system_error(errno, std::generic_category(), "egdb: cannot allocate tables");
#ifdef MADV_HUGEPAGE
    if (huge) ::madvise(p, n_, MADV_HUGEPAGE);
#else
    (void)huge;
#endif
    p_ = p;
}
Region& Region::operator=(Region&& o) noexcept {
    if (this != &o) {
        if (p_ != nullptr) ::munmap(p_, n_);
        p_ = o.p_, n_ = o.n_;
        o.p_ = nullptr, o.n_ = 0;
    }
    return *this;
}
Region::~Region() {
    if (p_ != nullptr) ::munmap(p_, n_);
}

const CodeTables& code_tables() {
    static const CodeTables t = [] {
        CodeTables c{};
        namespace tb = egdb_raw::tables;
        for (int cat = 0; cat < 30; ++cat) {
            for (int code = 0; code < 256; ++code) {
                c.rl[cat][code] = tb::kRunLength[cat][code];
                c.off[cat][code] = tb::kValueRunsOff[cat][code];
                const std::size_t o = tb::kValueRunsOff[cat][code];
                const std::uint32_t first = std::uint32_t{tb::kValueRuns[o + 1]} | (std::uint32_t{tb::kValueRuns[o + 2]} << 8);
                c.single[cat][code] = first >= tb::kRunLength[cat][code] ? tb::kValueRuns[o] : 0xFF;
            }
        }
        return c;
    }();
    return t;
}

SliceDesc make_slice_desc(const Material& m) {
    if (m.bm < 0 || m.bk < 0 || m.wm < 0 || m.wk < 0 || m.bm + m.bk > 5 || m.wm + m.wk > 5) {
        throw std::invalid_argument("egdb: material outside the database geometry");
    }
    const raw::Material rm{m.bm, m.bk, m.wm, m.wk};
    SliceDesc d;
    d.m = m;
    d.size = fmt::slice_size(rm);
    d.bkrange = static_cast<std::uint32_t>(fmt::bicoef(32 - rm.bm - rm.wm, rm.bk));
    d.wkrange = static_cast<std::uint32_t>(fmt::bicoef(32 - rm.bm - rm.wm - rm.bk, rm.wk));
    for (int bm0 = 0; bm0 <= std::min(rm.bm, 4); ++bm0) {
        d.bmrange[bm0] = static_cast<std::uint32_t>(fmt::bicoef(24, rm.bm - bm0));
        d.bm0range[bm0] = static_cast<std::uint32_t>(fmt::bicoef(4, bm0));
        d.mib[bm0] = fmt::man_index_base(rm.bm, rm.wm, bm0);
    }
    return d;
}

int multi_run_value(int cat, int code, std::uint32_t r) {
    namespace tb = egdb_raw::tables;
    std::size_t off = tb::kValueRunsOff[cat][code];
    std::uint32_t acc = std::uint32_t{tb::kValueRuns[off + 1]} | (std::uint32_t{tb::kValueRuns[off + 2]} << 8);
    while (acc <= r) {  // FORMATO 5.3, last loop
        off += 3;
        if (off + 2 >= tb::kValueRunsSize) throw raw::FormatError("egdb: run list outside VALUE_RUNS");
        acc += std::uint32_t{tb::kValueRuns[off + 1]} | (std::uint32_t{tb::kValueRuns[off + 2]} << 8);
    }
    return tb::kValueRuns[off];
}

}  // namespace detail

namespace {

bool file_exists(const std::string& path) {
    struct stat st{};
    return ::stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode);
}

int norm_key(const Material& m) { return ((m.bm * 6 + m.bk) * 6 + m.wm) * 6 + m.wk; }

// The whole file: one read() into a string of its size (no stream buffers).
std::string read_text(const std::string& path, const FileId& expected) {
    std::string text(static_cast<std::size_t>(expected.size), '\0');
    const int fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) throw std::system_error(errno, std::generic_category(), "cannot open " + path);
    struct Close { int fd; ~Close() { ::close(fd); } } close{fd};
    auto unchanged = [&] {
        if (!(file_id(path, fd) == expected)) throw raw::FormatError(path + ": changed since the directory was opened");
    };
    unchanged();
    std::size_t got = 0;
    while (got < text.size()) {
        const ssize_t r = ::read(fd, text.data() + got, std::min<std::size_t>(text.size() - got, 1u << 30));
        if (r < 0 && errno == EINTR) continue;
        if (r < 0) {
            const int e = errno;
            throw std::system_error(e, std::generic_category(), "cannot read " + path);
        }
        if (r == 0) break;
        got += static_cast<std::size_t>(r);
    }
    unchanged();
    if (got != text.size()) throw raw::FormatError(path + ": short read");
    return text;
}

}  // namespace

namespace detail {
FileId file_id(const std::string& path, int fd) {
    struct stat st{};
    if ((fd < 0 ? ::stat(path.c_str(), &st) : ::fstat(fd, &st)) != 0)
        throw std::system_error(errno, std::generic_category(), "cannot stat " + path);
    if (!S_ISREG(st.st_mode)) throw raw::FormatError(path + ": not a regular file");
    FileId id;
    id.size = static_cast<std::uint64_t>(st.st_size);
    id.dev = static_cast<std::uint64_t>(st.st_dev);
    id.ino = static_cast<std::uint64_t>(st.st_ino);
    id.mtime_s = static_cast<std::uint64_t>(st.st_mtim.tv_sec);
    id.mtime_ns = static_cast<std::uint64_t>(st.st_mtim.tv_nsec);
    id.ctime_s = static_cast<std::uint64_t>(st.st_ctim.tv_sec);
    id.ctime_ns = static_cast<std::uint64_t>(st.st_ctim.tv_nsec);
    return id;
}
}  // namespace detail

Database::Impl::~Impl() {
    if (accelerator_mapping) ::munmap(accelerator_mapping, accelerator_size);
    if (image_mapping) ::munmap(image_mapping, image_size);
    for (File& f : files) {
        if (f.data != nullptr) ::munmap(const_cast<std::uint8_t*>(f.data), f.size);
    }
}

void Database::Impl::check_sources() const {
    for (const File& f : files) {
        if (!(file_id(f.idx_path) == f.idx_id) || !(file_id(f.cpr_path) == f.cpr_id))
            throw raw::FormatError(f.idx_path + ": source changed while opening the database");
    }
}

void Database::Impl::load(const std::string& dir, const Options& o) {
    const auto t0 = std::chrono::steady_clock::now();
    options = o;
    use_checkpoints = o.experimental_checkpoints;
    use_buckets = o.experimental_buckets;
    tables = &code_tables();
    if (o.max_pieces < 2 || o.max_pieces > 10) throw std::invalid_argument("max_pieces must be in 2..10");
    if (o.direct_prefetch_lines < 1 || o.direct_prefetch_lines > 2)
        throw std::invalid_argument("direct_prefetch_lines must be 1 or 2");
    if (!o.index_image.empty() && !o.accelerator_path.empty())
        throw std::invalid_argument("egdb: index_image and accelerator_path exclude each other");
    directory = dir;
    auto path_of = [&](const std::string& name) { return dir.empty() || dir.back() == '/' ? dir + name : dir + "/" + name; };

    // ---- which files (FORMATO 2.1; same rules as egdb_raw)
    std::vector<std::pair<std::string, int>> wanted;
    for (int n = 2; n <= o.max_pieces; ++n) {
        const std::vector<std::string> prefixes = fmt::file_prefixes(n);
        std::size_t present = 0;
        for (const std::string& p : prefixes) {
            const bool c = file_exists(path_of(p + ".cpr1")), i = file_exists(path_of(p + ".idx1"));
            if (c != i) throw raw::FormatError(path_of(p) + ": only one of .cpr1 / .idx1 is present");
            present += c ? 1 : 0;
        }
        if (n <= fmt::kSamePiecesOneFile || present > 0) {
            if (present != prefixes.size()) {
                throw raw::FormatError("database " + dir + ": " + std::to_string(prefixes.size() - present) + " of the " +
                                       std::to_string(prefixes.size()) + " files of " + std::to_string(n) + " pieces are missing");
            }
            if (n > 2 && n > max_loaded + 1) {
                throw raw::FormatError("database " + dir + ": files of " + std::to_string(n) + " pieces present but not those of " +
                                       std::to_string(n - 1));
            }
            max_loaded = n;
            for (const std::string& p : prefixes) wanted.emplace_back(p, n);
        }
    }

    // ---- slices: descriptors of every normalised slice up to max_loaded
    std::fill(std::begin(slice_of), std::end(slice_of), -1);
    for (int n = 2; n <= max_loaded; ++n) {
        for (const raw::Material& rm : fmt::normalized_slices(n)) {
            const SliceDesc d = make_slice_desc(Material{rm.bm, rm.bk, rm.wm, rm.wk});
            slice_of[norm_key(d.m)] = static_cast<std::int32_t>(slices.size());
            slices.push_back(d);
        }
    }

    // ---- every file: identity (stat) and read-only mapping of the .cpr1; no .idx1 is read here
    auto hash_bytes = [&](const void* bytes, std::size_t n) {
        const auto* p = static_cast<const unsigned char*>(bytes);
        for (std::size_t i = 0; i < n; ++i) source_identity = (source_identity ^ p[i]) * 1099511628211ull;
    };
    for (const auto& [prefix, pieces] : wanted) {
        File f;
        f.prefix = prefix;
        f.pieces = pieces;
        f.idx_path = path_of(prefix + ".idx1");
        const std::string cpr = path_of(prefix + ".cpr1");
        f.cpr_path = cpr;
        f.idx_id = file_id(f.idx_path);
        {
            const int fd = ::open(cpr.c_str(), O_RDONLY | O_CLOEXEC);
            if (fd < 0) throw std::system_error(errno, std::generic_category(), "cannot open " + cpr);
            struct stat st{};
            if (::fstat(fd, &st) != 0) {
                const int e = errno;
                ::close(fd);
                throw std::system_error(e, std::generic_category(), "cannot stat " + cpr);
            }
            f.size = static_cast<std::uint64_t>(st.st_size);
            f.cpr_id = FileId{f.size, static_cast<std::uint64_t>(st.st_dev), static_cast<std::uint64_t>(st.st_ino),
                              static_cast<std::uint64_t>(st.st_mtim.tv_sec), static_cast<std::uint64_t>(st.st_mtim.tv_nsec),
                              static_cast<std::uint64_t>(st.st_ctim.tv_sec), static_cast<std::uint64_t>(st.st_ctim.tv_nsec)};
            if (f.size > 0) {
                void* p = ::mmap(nullptr, f.size, PROT_READ, MAP_SHARED, fd, 0);
                if (p == MAP_FAILED) {
                    const int e = errno;
                    ::close(fd);
                    throw std::system_error(e, std::generic_category(), "cannot map " + cpr);
                }
                ::madvise(p, f.size, MADV_RANDOM);
                f.data = static_cast<const std::uint8_t*>(p);
            }
            ::close(fd);
        }
        // Identity of the source (accelerator, index image): names and the stat identity of both
        // files (size, device, inode, mtime, ctime): a replaced or rewritten file changes it.
        hash_bytes(prefix.data(), prefix.size());
        hash_bytes(&f.idx_id, sizeof f.idx_id);
        hash_bytes(&f.cpr_id, sizeof f.cpr_id);
        files.push_back(f);
    }
    manifest_hex = manifest_of(files);

    // Reject a cache path that aliases a source file before creating even its lock.
    if (!o.index_image.empty()) {
        struct stat target{};
        if (::stat(o.index_image.c_str(), &target) == 0) {
            for (const File& f : files) {
                const auto aliases = [&](const FileId& id) {
                    return id.dev == static_cast<std::uint64_t>(target.st_dev) && id.ino == static_cast<std::uint64_t>(target.st_ino);
                };
                if (aliases(f.idx_id) || aliases(f.cpr_id))
                    throw std::invalid_argument("egdb: index_image names a source database file");
            }
        }
    }

    // ---- the index: from the shared image (docs/worklog/DATABASE_OPENING.md), or from the .idx1 files
    if (o.index_image.empty()) {
        read_index_files();
    } else if (map_image(o.index_image)) {
        image_state = 1;
    } else {
        // One process builds the image, the others wait for it (lock next to the image).
        ImageLock lock(o.index_image + ".lock");
        if (lock.held() && map_image(o.index_image)) {
            image_state = 1;
        } else {
            read_index_files();
            check_sources();  // a source may have changed while this process waited on the image lock
            image_state = 3;
            if (lock.held()) {
                try {
                    write_image(o.index_image);
                    image_state = 2;
                } catch (const std::exception&) {
                    // An image that cannot be written changes nothing but the cost of the next open.
                }
            }
        }
    }
    check_sources();
    build_material_table();

    // ---- flat 2-bit arrays for the small slices
    if (o.flat_max_pieces > 0 || o.flat_men_only) {
        std::uint64_t bytes = 0;
        std::vector<Sub*> flat;
        for (const SliceDesc& d : slices) {
            if (d.m.bm + d.m.bk + d.m.wm + d.m.wk > o.flat_max_pieces &&
                !(o.flat_men_only && d.m.bk == 0 && d.m.wk == 0)) continue;
            for (int c = 0; c < 2; ++c) {
                if (d.sub[c] < 0) continue;
                const raw::Material rm{d.m.bm, d.m.bk, d.m.wm, d.m.wk};
                for (std::uint64_t k = 0; k < fmt::num_subslices(rm); ++k) {
                    Sub& s = subs[static_cast<std::size_t>(d.sub[c]) + k];
                    if (s.kind != kCompressed) continue;
                    flat.push_back(&s);
                    bytes += (std::uint64_t{s.positions} + 3) / 4 + 8;  // 8 bytes of slack per array
                }
            }
        }
        flat_region = Region(bytes, o.huge_pages);
        auto* out = static_cast<std::uint8_t*>(flat_region.get());
        std::vector<std::uint8_t> tmp;
        for (Sub* s : flat) {
            const std::uint64_t n = (std::uint64_t{s->positions} + 3) / 4;
            if (o.accelerator_path.empty()) {
                tmp.resize(s->positions);
                decode_sub(*s, 0, s->positions, tmp.data());
                for (std::uint64_t i = 0; i < n; ++i) {
                    std::uint8_t b = 0;
                    for (int j = 0; j < 4 && 4 * i + j < s->positions; ++j) b |= static_cast<std::uint8_t>(tmp[4 * i + j] << (2 * j));
                    out[i] = b;
                }
            }
            s->flat = out;
            s->kind = kFlat;
            out += n + 8;
            ++flat_subs;
        }
        flat_bytes = bytes;
    }
    if (!o.accelerator_path.empty()) map_accelerator(o.accelerator_path);
    open_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

// Parses every .idx1 (egdb_raw's parser) and builds subs, the slices' sub[]
// and the block arrays (start, meta, buckets, lines).
void Database::Impl::read_index_files() {
    struct Pending {  // a compressed subslice, waiting for the global block arrays
        std::uint32_t sub;
        raw::format::IdxEntry entry;
    };
    std::vector<Pending> pending;
    // subs are allocated per (slice, colour) when its first line is seen
    std::vector<std::uint8_t> seen;  // per sub: has a line
    for (std::uint32_t fn = 0; fn < files.size(); ++fn) {
        const File& f = files[fn];
        const std::string& prefix = f.prefix;
        const int pieces = f.pieces;
        std::vector<fmt::IdxEntry> entries;
        {
            const std::string text = read_text(f.idx_path, f.idx_id);
            if (text.size() != f.idx_id.size) throw raw::FormatError(f.idx_path + ": size changed since the directory was opened");
            entries = fmt::parse_idx1(text, prefix + ".idx1");
        }
        const std::uint64_t file_blocks = (f.size + kBlock - 1) / kBlock;

        std::int64_t previous = -1;  // sub index of the previous compressed stream in this file
        for (fmt::IdxEntry& e : entries) {
            auto fail = [&](const std::string& what) {
                throw raw::FormatError(prefix + ".idx1, line " + std::to_string(e.line) + ": " + what);
            };
            const raw::Material& rm = e.material;
            if (rm.bm + rm.bk + rm.wm + rm.wk != pieces || fmt::slice_file_prefix(rm) != prefix) {
                fail("slice does not belong to this file (FORMATO 2.2)");
            }
            const std::int32_t si = slice_of[norm_key(Material{rm.bm, rm.bk, rm.wm, rm.wk})];
            if (si < 0) fail("slice is not normalised");
            SliceDesc& d = slices[static_cast<std::size_t>(si)];
            const int c = static_cast<int>(e.color);
            if (d.sub[c] < 0) {
                d.sub[c] = static_cast<std::int32_t>(subs.size());
                const std::uint64_t ns = fmt::num_subslices(rm);
                subs.resize(subs.size() + ns);
                seen.resize(subs.size(), 0);
            }
            const std::size_t sidx = static_cast<std::size_t>(d.sub[c]) + e.subslice;
            if (seen[sidx]) fail("second line for the same slice, colour and subslice");
            seen[sidx] = 1;
            Sub& s = subs[sidx];
            s.file = fn;
            s.positions = static_cast<std::uint32_t>(
                std::min<std::uint64_t>(fmt::kSubslice, d.size - std::uint64_t{e.subslice} * fmt::kSubslice));
            if (e.single != fmt::kNotSingleValue) {
                s.kind = kSingle;
                s.single = e.single;
                continue;
            }
            s.kind = kCompressed;
            s.nblocks = static_cast<std::uint32_t>(e.indices.size());
            s.startbyte = static_cast<std::uint16_t>(e.startbyte);
            s.stream_begin = e.first_block * kBlock + e.startbyte;
            const std::uint64_t last_block = e.first_block + s.nblocks - 1;
            if (last_block >= file_blocks) fail("blocks beyond the end of " + prefix + ".cpr1");
            if (s.stream_begin >= f.size) fail("start of data beyond the end of " + prefix + ".cpr1");
            if (previous < 0 && s.stream_begin != 0) fail("the first stream of the file does not start at 0/0");
            if (previous >= 0) {
                Sub& prev = subs[static_cast<std::size_t>(previous)];
                const std::uint64_t prev_first = prev.stream_begin / kBlock;
                const std::uint64_t prev_last = prev_first + prev.nblocks - 1;
                const bool ok = (e.first_block == prev_last && e.startbyte > 0 && s.stream_begin > prev.stream_begin) ||
                                (e.first_block == prev_last + 1 && e.startbyte == 0);
                if (!ok) fail("stream does not start where the previous one ends (FORMATO 5.2)");
                prev.stream_end = s.stream_begin;
            }
            s.data = f.data + e.first_block * kBlock;
            previous = static_cast<std::int64_t>(sidx);
            pending.push_back(Pending{static_cast<std::uint32_t>(sidx), std::move(e)});
        }
        if (previous >= 0) {
            Sub& prev = subs[static_cast<std::size_t>(previous)];
            if (prev.stream_begin / kBlock + prev.nblocks != file_blocks) {
                throw raw::FormatError(prefix + ".idx1: the last stream does not end in the last block of " + prefix + ".cpr1");
            }
            prev.stream_end = f.size;
        } else if (f.size != 0) {
            throw raw::FormatError(prefix + ".idx1: no compressed data but " + prefix + ".cpr1 is not empty");
        }
    }

    // ---- coverage (FORMATO 6, 4.4)
    for (const SliceDesc& d : slices) {
        if (d.sub[0] < 0 && d.sub[1] < 0) throw raw::FormatError("slice without BASE line");
        for (int c = 0; c < 2; ++c) {
            if (d.sub[c] < 0) continue;
            const raw::Material rm{d.m.bm, d.m.bk, d.m.wm, d.m.wk};
            for (std::uint64_t k = 0; k < fmt::num_subslices(rm); ++k) {
                if (!seen[static_cast<std::size_t>(d.sub[c]) + k]) throw raw::FormatError("missing subslice line");
            }
        }
    }

    // ---- global block arrays: start, meta, buckets, checkpoint lines
    std::uint64_t nblocks = 0, nbuckets = 0;
    for (const Pending& p : pending) {
        Sub& s = subs[p.sub];
        nblocks += s.nblocks;
        // bucket of about a quarter to a half of the mean block span
        const std::uint64_t mean = std::max<std::uint64_t>(1, s.positions / s.nblocks);
        int shift = 63 - std::countl_zero(mean) - EGDB_BUCKET_BITS;
        shift = std::clamp(shift, 0, 31);
        s.bucket_shift = static_cast<std::uint8_t>(shift);
        nbuckets += ((std::uint64_t{s.positions} - 1) >> shift) + 1;
    }
    if (nblocks >= (std::uint64_t{1} << 32)) throw raw::FormatError("egdb: too many blocks");
    total_blocks = static_cast<std::uint32_t>(nblocks);
    bucket_count = nbuckets;
    start_region = Region(nblocks * 4, options.huge_pages);
    meta_region = Region(nblocks * 2, options.huge_pages);
    bucket_region = Region(nbuckets * 4, options.huge_pages);
    line_region = Region(nblocks * sizeof(Line), options.huge_pages);
    auto* st = static_cast<std::uint32_t*>(start_region.get());
    auto* me = static_cast<std::uint16_t*>(meta_region.get());
    auto* bu = static_cast<std::uint32_t*>(bucket_region.get());
    lines = static_cast<Line*>(line_region.get());
    start = st;
    meta = me;
    std::uint32_t g = 0;
    std::uint64_t b0 = 0;
    for (const Pending& p : pending) {
        Sub& s = subs[p.sub];
        s.first = g;
        const std::uint64_t end_in_file = s.stream_end;
        const std::uint64_t last_block_start = (s.stream_begin / kBlock + s.nblocks - 1) * kBlock;
        if (end_in_file <= last_block_start || end_in_file - last_block_start > kBlock) {
            throw raw::FormatError("egdb: stream end outside its last block");
        }
        s.last_end = static_cast<std::uint16_t>(end_in_file - last_block_start);
        if (s.nblocks == 1 && s.last_end <= s.startbyte) throw raw::FormatError("egdb: empty stream");
        for (std::uint32_t k = 0; k < s.nblocks; ++k) {
            if (p.entry.indices[k] >= s.positions) throw raw::FormatError("egdb: block index beyond the subslice");
            st[g + k] = p.entry.indices[k];
            me[g + k] = static_cast<std::uint16_t>(p.entry.catalog[k] | (p.entry.vmap[k] << 8));
        }
        g += s.nblocks;
        // buckets: bucket[b] = last block k with start[k] <= b << shift
        s.bucket = bu + b0;
        const std::uint64_t nb = ((std::uint64_t{s.positions} - 1) >> s.bucket_shift) + 1;
        std::uint32_t k = 0;
        for (std::uint64_t b = 0; b < nb; ++b) {
            const std::uint64_t lo = b << s.bucket_shift;
            while (k + 1 < s.nblocks && st[s.first + k + 1] <= lo) ++k;
            bu[b0 + b] = k;
        }
        b0 += nb;
    }
}

// What to do for each (material, side to move): FORMATO 3.2, 3.3, 6, from the slices' sub[].
void Database::Impl::build_material_table() {
    for (int bm = 0; bm <= 5; ++bm)
        for (int bk = 0; bk <= 5; ++bk)
            for (int wm = 0; wm <= 5; ++wm)
                for (int wk = 0; wk <= 5; ++wk)
                    for (int c = 0; c < 2; ++c) {
                        MatEntry& e = mat[mat_key(bm, bk, wm, wk, c)];
                        e = MatEntry{};
                        const int nb = bm + bk, nw = wm + wk;
                        if (nb == 0 || nw == 0 || nb > 5 || nw > 5 || nb + nw > max_loaded) continue;  // NotCovered
                        raw::Color nc;
                        const raw::Material nm = fmt::normalized_material(raw::Material{bm, bk, wm, wk}, static_cast<raw::Color>(c), &nc);
                        const std::int32_t si = slice_of[norm_key(Material{nm.bm, nm.bk, nm.wm, nm.wk})];
                        if (si < 0) continue;
                        e.slice = si;
                        e.reversed = fmt::needs_reversal(raw::Material{bm, bk, wm, wk}, static_cast<raw::Color>(c)) ? 1 : 0;
                        e.color = static_cast<std::uint8_t>(nc);
                        const SliceDesc& d = slices[static_cast<std::size_t>(si)];
                        e.status = d.sub[static_cast<int>(nc)] >= 0 ? kStatusStored
                                   : d.sub[1 - static_cast<int>(nc)] >= 0 ? kStatusNotStored
                                                                           : kStatusNotCovered;
                    }
}

// ------------------------------------------------------------ public wrappers
Database::Database(std::unique_ptr<Impl> impl) : impl_(std::move(impl)) {}
Database::~Database() = default;

std::unique_ptr<Database> Database::open(const std::string& directory, const Options& options) {
    auto impl = std::make_unique<Impl>();
    impl->load(directory, options);
    std::unique_ptr<Database> db(new Database(std::move(impl)));
    if (options.prebuild_threads > 0) {
        const auto t0 = std::chrono::steady_clock::now();
        db->prebuild_checkpoints(options.prebuild_threads);
        db->impl_->open_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    }
    return db;
}

void Database::prebuild_checkpoints(int threads) const {
    const Impl& d = *impl_;
    std::vector<const Sub*> order;  // one work item per compressed subslice
    for (const Sub& s : d.subs) {
        if (s.kind == kCompressed) order.push_back(&s);
    }
    std::atomic<std::size_t> next{0};
    std::exception_ptr error;
    std::mutex error_mutex;
    auto worker = [&] {
      try {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= order.size()) return;
            const Sub& s = *order[i];
            for (std::uint32_t k = 0; k < s.nblocks; ++k) {
                if (__atomic_load_n(&d.lines[s.first + k].state, __ATOMIC_ACQUIRE) == 0) {
                    d.build_line(s, k);
                }
            }
        }
      } catch (...) { std::lock_guard lock(error_mutex); if (!error) error = std::current_exception(); }
    };
    std::vector<std::thread> pool;
    for (int t = 1; t < threads; ++t) pool.emplace_back(worker);
    worker();
    for (std::thread& t : pool) t.join();
    if (error) std::rethrow_exception(error);
}

int Database::max_pieces_loaded() const { return impl_->max_loaded; }
const std::string& Database::manifest_sha256() const { return impl_->manifest_hex; }

Database::MemoryReport Database::memory() const {
    const Impl& d = *impl_;
    MemoryReport r;
    for (const Impl::File& f : d.files) r.mapped_data += f.size;
    r.blocks = d.total_blocks;
    r.index_bytes = std::uint64_t{d.total_blocks} * 6 + d.bucket_count * 4 + d.subs.size() * sizeof(Sub);
    if (d.image_state == 1 && !d.options.index_image_huge_copy) r.index_bytes = d.subs.size() * sizeof(Sub);  // the rest is in the shared image
    r.image_state = d.image_state;
    r.image_bytes = d.image_size;
    r.checkpoint_bytes = std::uint64_t{d.total_blocks} * sizeof(Line);
    r.flat_bytes = d.flat_bytes;
    r.flat_subslices = d.flat_subs;
    r.open_seconds = d.open_seconds;
    r.accelerator_bytes = d.accelerator_size;
    r.direct_bytes = d.direct_bytes;
    r.copied_bytes = d.direct_region.size() + d.flat_copy_region.size();
    if (d.accelerator_mapping && d.options.accelerator_checkpoint_huge_copy)
        r.copied_bytes += d.start_region.size() + d.meta_region.size() + d.bucket_region.size() + d.line_region.size();
    return r;
}

}  // namespace egdb
