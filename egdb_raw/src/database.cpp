// Database: opening a directory (FORMATO_EGDB.md 2, 5.1, 5.2, 6), lookup
// (FORMATO 8), manifest and the verification passes (FORMATO 10.2).
#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include "generated/tables.hpp"

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <exception>
#include <map>
#include <limits>
#include <mutex>
#include <system_error>
#include <thread>

namespace egdb_raw {

using namespace format;

namespace {

constexpr int kKeys = 6 * 6 * 6 * 6 * 2;
int key_of(const Material& m, Color c) {
    return (((m.bm * 6 + m.bk) * 6 + m.wm) * 6 + m.wk) * 2 + static_cast<int>(c);
}

std::string hex8(std::uint32_t v) {
    char b[9];
    std::snprintf(b, sizeof b, "%08x", v);
    return b;
}

std::string material_text(const Material& m) {
    return std::to_string(m.bm) + "," + std::to_string(m.bk) + "," + std::to_string(m.wm) + "," + std::to_string(m.wk);
}

bool file_exists(const std::string& path) {
    struct stat st{};
    return ::stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode);
}

// Read a stable regular file with the identity recorded by open(). This detects
// replacement and same-size edits too; the manifest alone does not hash its bytes.
std::unique_ptr<char[]> read_whole(int dir_fd, const std::string& name, const std::string& path, const struct stat& expected) {
    const auto size = static_cast<std::uint64_t>(expected.st_size);
    if (size >= std::numeric_limits<std::size_t>::max()) throw FormatError(path + ": index too large");
    std::unique_ptr<char[]> text(new char[static_cast<std::size_t>(size) + 1]);  // no zero-fill before read
    const int fd = ::openat(dir_fd, name.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) throw std::system_error(errno, std::generic_category(), "cannot open " + path);
    struct Close { int fd; ~Close() { ::close(fd); } } close{fd};
    auto unchanged = [&] {
        struct stat now{};
        if (::fstat(fd, &now) != 0) throw std::system_error(errno, std::generic_category(), "cannot stat " + path);
        if (!S_ISREG(now.st_mode) || now.st_size != expected.st_size || now.st_dev != expected.st_dev ||
            now.st_ino != expected.st_ino || now.st_mtim.tv_sec != expected.st_mtim.tv_sec ||
            now.st_mtim.tv_nsec != expected.st_mtim.tv_nsec || now.st_ctim.tv_sec != expected.st_ctim.tv_sec ||
            now.st_ctim.tv_nsec != expected.st_ctim.tv_nsec) {
            throw FormatError(path + ": changed from the file seen when the directory was opened");
        }
    };
    unchanged();
    std::size_t got = 0;
    while (got < size + 1) {
        const ssize_t r = ::read(fd, text.get() + got, std::min<std::size_t>(size + 1 - got, 1u << 30));
        if (r < 0 && errno == EINTR) continue;
        if (r < 0) {
            const int e = errno;
            throw std::system_error(e, std::generic_category(), "cannot read " + path);
        }
        if (r == 0) break;
        got += static_cast<std::size_t>(r);
    }
    unchanged();
    if (got != size) {
        throw FormatError(path + ": " + std::to_string(got) + (got > size ? " or more" : "") + " bytes, " +
                          std::to_string(size) + " when the directory was opened");
    }
    return text;
}

}  // namespace

// ------------------------------------------------------------ the data
// Everything outside Published is fixed by open(). An Index (what one .idx1 file
// says) is built in one piece, checked, and only then published: Eager
// publishes all of them in open(); OnFirstUse publishes each one the first
// time it is needed (index()). Published also remembers failed attempts.
struct Database::Impl {
    struct Subdb {
        std::uint8_t single = kNotSingleValue;
        std::uint32_t file = 0;
        std::uint64_t positions = 0;     // positions in this subslice
        // compressed only:
        std::uint64_t first_block = 0;
        std::uint32_t startbyte = 0;
        std::uint64_t begin = 0, end = 0;  // the stream occupies bytes [begin, end) of the .cpr1
        std::uint32_t first_entry = 0;   // into indices / catalog / vmap of the same Index
        std::uint32_t num_blocks = 0;
    };
    struct Slot {  // one (normalised slice, colour)
        bool present = false;
        std::uint32_t first_subdb = 0;   // into subdbs of the same Index
        std::uint32_t num_subdbs = 0;
    };
    struct Index {  // the parsed .idx1 of one file (FORMATO 5.1, 5.2)
        std::vector<Subdb> subdbs;
        std::vector<std::uint32_t> indices;
        std::vector<std::uint8_t> catalog, vmap;
        std::vector<Slot> slots;         // 2 per slice of the file (File::slices), black then white
        std::uint32_t idx_crc = 0;       // CRC-32 of the .idx1 text that was parsed
    };
    struct File {
        std::string prefix;              // "db5", "db8-4040"
        std::string cpr_path, idx_path;
        int pieces = 0;
        std::vector<Material> slices;    // the normalised slices of this file, in normalized_slices() order
        const std::uint8_t* data = nullptr;  // read-only shared mapping of the .cpr1
        std::uint64_t size = 0;          // .cpr1 size
        std::uint64_t idx_size = 0;      // .idx1 size found by open()
        struct stat idx_stat{};         // identity for the deferred read (atime is ignored)
    };
    struct KeyRef {  // where (normalised slice, colour) lives: file and its Slot in that file's Index
        std::int32_t file = -1;          // -1: not a slice of a loaded level
        std::uint32_t slot = 0;
    };
    struct Published {  // one per file
        std::atomic<const Index*> ready{nullptr};  // set once, with release, after the Index is complete
        std::unique_ptr<const Index> owned;
        std::exception_ptr read_error, check_error;  // sticky failures, accessed only under load_mutex
    };

    std::string directory;
    int dir_fd = -1;  // pins the directory across chdir/rename; never changed after open
    int max_loaded = 0;
    std::vector<File> files;
    KeyRef keys[kKeys];
    Manifest manifest;
    std::unique_ptr<Published[]> published;
    mutable std::mutex load_mutex;      // serialises the reading of .idx1 files

    ~Impl() {
        for (File& f : files) {
            if (f.data != nullptr) ::munmap(const_cast<std::uint8_t*>(f.data), f.size);
        }
        if (dir_fd >= 0) ::close(dir_fd);
    }

    void load(const std::string& dir, int max_pieces, Loading loading);
    void map_file(File& f) const;
    std::unique_ptr<Index> read_index(std::uint32_t file_number) const;
    void check_slice(const Index& x, const Material& m) const;
    void load_files(const std::vector<std::uint32_t>& which) const;
    void load_all() const;
    const Index& index(std::uint32_t file_number) const;
    struct Where {
        const Index* index;
        const Slot* slot;
    };
    Where where(const Material& normalized, Color c) const;
    Coverage coverage(const Material& m, Color to_move, Material* nm, Color* nc) const;
    Result lookup(const Position& p) const;
    void build_manifest();
};

void Database::Impl::load(const std::string& dir, int max_pieces, Loading loading) {
    if (max_pieces < 2 || max_pieces > 10) throw std::invalid_argument("max_pieces must be in 2..10");
    if (loading != Loading::Eager && loading != Loading::OnFirstUse) throw std::invalid_argument("unknown Loading");
    directory = dir;
    auto path_of = [&](const std::string& name) { return dir.empty() || dir.back() == '/' ? dir + name : dir + "/" + name; };

    // FORMATO 2.1: db2..db7 are required; db8..db10, one file per slice, are all or nothing per N.
    std::vector<std::pair<std::string, int>> wanted;  // prefix, pieces
    for (int n = 2; n <= max_pieces; ++n) {
        const std::vector<std::string> prefixes = file_prefixes(n);
        std::vector<std::string> present, missing;
        for (const std::string& p : prefixes) {
            const bool c = file_exists(path_of(p + ".cpr1")), i = file_exists(path_of(p + ".idx1"));
            if (c != i) throw FormatError(path_of(p) + ": only one of .cpr1 / .idx1 is present");
            (c ? present : missing).push_back(p);
        }
        if (n <= kSamePiecesOneFile || !present.empty()) {
            if (!missing.empty()) {
                std::string list;
                for (std::size_t k = 0; k < missing.size() && k < 8; ++k) list += " " + missing[k] + ".cpr1";
                if (missing.size() > 8) list += " ...";
                throw FormatError("database " + dir + ": " + std::to_string(missing.size()) + " of the " +
                                  std::to_string(prefixes.size()) + " files of " + std::to_string(n) +
                                  " pieces are missing:" + list);
            }
            if (n > 2 && n > max_loaded + 1) {
                throw FormatError("database " + dir + ": files of " + std::to_string(n) + " pieces present but not those of " +
                                  std::to_string(n - 1));
            }
            max_loaded = n;
            for (const std::string& p : prefixes) wanted.emplace_back(p, n);
        }
    }
    // A file of more pieces than loaded must not be silently ignored only because an earlier level is missing.
    for (int n = max_loaded + 2; n <= max_pieces; ++n) {
        for (const std::string& p : file_prefixes(n)) {
            if (file_exists(path_of(p + ".cpr1")) || file_exists(path_of(p + ".idx1"))) {
                throw FormatError("database " + dir + ": " + p + " present but the files of " + std::to_string(n - 1) +
                                  " pieces are not");
            }
        }
    }
    dir_fd = ::open(dir.empty() ? "." : dir.c_str(), O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (dir_fd < 0) throw std::system_error(errno, std::generic_category(), "cannot open directory " + dir);
    for (const auto& [prefix, pieces] : wanted) {
        File f;
        f.prefix = prefix;
        f.pieces = pieces;
        f.cpr_path = path_of(prefix + ".cpr1");
        f.idx_path = path_of(prefix + ".idx1");
        std::uint32_t crc;
        if (!expected_crc(prefix + ".cpr1", crc) || !expected_crc(prefix + ".idx1", crc)) {
            throw FormatError(prefix + ": not in the CRC table of the DLL");  // impossible if file_prefixes is right
        }
        struct stat st{};
        if (::fstatat(dir_fd, (prefix + ".idx1").c_str(), &st, 0) != 0)
            throw std::system_error(errno, std::generic_category(), "cannot stat " + f.idx_path);
        f.idx_size = static_cast<std::uint64_t>(st.st_size);
        f.idx_stat = st;
        files.push_back(std::move(f));
        map_file(files.back());
    }
    // Which file holds each normalised slice (FORMATO 2.1, 2.2): the one named
    // by slice_file_prefix. Every file of a loaded level is present (above).
    std::map<std::string, std::uint32_t> by_prefix;
    for (std::uint32_t fn = 0; fn < files.size(); ++fn) by_prefix[files[fn].prefix] = fn;
    for (int n = 2; n <= max_loaded; ++n) {
        for (const Material& m : normalized_slices(n)) {
            const auto it = by_prefix.find(slice_file_prefix(m));
            if (it == by_prefix.end()) throw std::logic_error("no file for slice " + material_text(m));  // cannot happen
            File& f = files[it->second];
            const auto slot = static_cast<std::uint32_t>(2 * f.slices.size());
            f.slices.push_back(m);
            keys[key_of(m, Color::Black)] = KeyRef{static_cast<std::int32_t>(it->second), slot};
            keys[key_of(m, Color::White)] = KeyRef{static_cast<std::int32_t>(it->second), slot + 1};
        }
    }
    build_manifest();
    published.reset(new Published[files.size()]);
    if (loading == Loading::Eager) {
        load_all();
        ::close(dir_fd);  // no deferred opens remain
        dir_fd = -1;
    }
}

// .cpr1: read-only shared mapping (FORMATO 5.2).
void Database::Impl::map_file(File& f) const {
    {
        const int fd = ::openat(dir_fd, (f.prefix + ".cpr1").c_str(), O_RDONLY | O_CLOEXEC);
        if (fd < 0) throw std::system_error(errno, std::generic_category(), "cannot open " + f.cpr_path);
        struct stat st{};
        if (::fstat(fd, &st) != 0) {
            const int e = errno;
            ::close(fd);
            throw std::system_error(e, std::generic_category(), "cannot stat " + f.cpr_path);
        }
        f.size = static_cast<std::uint64_t>(st.st_size);
        if (f.size > 0) {
            void* p = ::mmap(nullptr, f.size, PROT_READ, MAP_SHARED, fd, 0);
            if (p == MAP_FAILED) {
                const int e = errno;
                ::close(fd);
                throw std::system_error(e, std::generic_category(), "cannot map " + f.cpr_path);
            }
            ::madvise(p, f.size, MADV_RANDOM);
            f.data = static_cast<const std::uint8_t*>(p);
        }
        ::close(fd);
    }
}

// .idx1 (FORMATO 5.1) of one file and the layout of its streams in the .cpr1
// (FORMATO 5.2). Builds a new Index; changes nothing else.
std::unique_ptr<Database::Impl::Index> Database::Impl::read_index(std::uint32_t fn) const {
    const File& f = files[fn];
    auto x = std::make_unique<Index>();
    std::vector<IdxEntry> entries;
    const std::string idx_name = f.prefix + ".idx1";
    {
        const auto text = read_whole(dir_fd, idx_name, f.idx_path, f.idx_stat);
        x->idx_crc = crc32(text.get(), f.idx_size);
        entries = parse_idx1(std::string_view(text.get(), f.idx_size), idx_name);
    }
    std::size_t blocks = 0;
    for (const IdxEntry& e : entries) blocks += e.indices.size();
    x->indices.reserve(blocks);
    x->catalog.reserve(blocks);
    x->vmap.reserve(blocks);
    x->slots.resize(2 * f.slices.size());
    const int pieces = f.pieces;
    const std::uint64_t file_blocks = (f.size + kBlock - 1) / kBlock;

    // ---- the entries, in file order
    // FORMATO 5.2: streams are contiguous, in the order of the data lines.
    constexpr std::size_t kNone = static_cast<std::size_t>(-1);
    std::size_t previous = kNone;  // index into subdbs (pointers would be invalidated by resize)
    std::vector<Subdb>& subdbs = x->subdbs;
    for (IdxEntry& e : entries) {
        auto fail = [&](const std::string& what) {
            throw FormatError(idx_name + ", line " + std::to_string(e.line) + ": " + what);
        };
        const Material& m = e.material;
        if (m.bm + m.bk + m.wm + m.wk != pieces || slice_file_prefix(m) != f.prefix) {
            fail("slice " + material_text(m) + " does not belong to this file (FORMATO 2.2)");
        }
        // m is normalised (parse_idx1) and belongs to this file: keys[] names this file.
        const KeyRef& k = keys[key_of(m, e.color)];
        if (k.file != static_cast<std::int32_t>(fn)) throw std::logic_error("slice of " + idx_name + " not in its key table");
        Slot& slot = x->slots[k.slot];
        if (!slot.present) {
            slot.present = true;
            slot.first_subdb = static_cast<std::uint32_t>(subdbs.size());
            slot.num_subdbs = static_cast<std::uint32_t>(num_subslices(m));
            subdbs.resize(subdbs.size() + slot.num_subdbs);  // positions == 0 marks "no line yet"
        }
        Subdb& s = subdbs[slot.first_subdb + e.subslice];
        if (s.positions != 0) fail("second line for the same slice, colour and subslice");
        s.file = fn;
        s.positions = std::min<std::uint64_t>(kSubslice, slice_size(m) - std::uint64_t{e.subslice} * kSubslice);
        s.single = e.single;
        if (e.single != kNotSingleValue) continue;

        s.first_block = e.first_block;
        s.startbyte = e.startbyte;
        s.num_blocks = static_cast<std::uint32_t>(e.indices.size());
        s.begin = e.first_block * kBlock + e.startbyte;
        const std::uint64_t last_block = e.first_block + s.num_blocks - 1;
        if (last_block >= file_blocks) {
            fail("blocks " + std::to_string(e.first_block) + ".." + std::to_string(last_block) + " beyond the end of " +
                 f.prefix + ".cpr1 (" + std::to_string(file_blocks) + " blocks)");
        }
        if (s.begin >= f.size) fail("start of data beyond the end of " + f.prefix + ".cpr1");
        if (previous == kNone && s.begin != 0) fail("the first stream of the file does not start at 0/0");
        if (previous != kNone) {
            // The previous stream ends in its last block L; this one starts in L (startbyte > 0)
            // or at the beginning of L + 1.
            Subdb& prev = subdbs[previous];
            const std::uint64_t prev_last = prev.first_block + prev.num_blocks - 1;
            const bool ok = (e.first_block == prev_last && e.startbyte > 0 && s.begin > prev.begin) ||
                            (e.first_block == prev_last + 1 && e.startbyte == 0);
            if (!ok) fail("stream does not start where the previous one ends (FORMATO 5.2)");
            prev.end = s.begin;
        }
        s.first_entry = static_cast<std::uint32_t>(x->indices.size());
        x->indices.insert(x->indices.end(), e.indices.begin(), e.indices.end());
        x->catalog.insert(x->catalog.end(), e.catalog.begin(), e.catalog.end());
        x->vmap.insert(x->vmap.end(), e.vmap.begin(), e.vmap.end());
        previous = static_cast<std::size_t>(&s - subdbs.data());
    }
    if (previous != kNone) {
        Subdb& prev = subdbs[previous];
        if (prev.first_block + prev.num_blocks != file_blocks) {
            throw FormatError(idx_name + ": the last stream does not end in the last block of " + f.prefix + ".cpr1");
        }
        prev.end = f.size;
    } else if (f.size != 0) {
        throw FormatError(idx_name + ": no compressed data but " + f.prefix + ".cpr1 is not empty");
    }
    return x;
}

// FORMATO 6 and 4.4 for one slice m (of the file whose Index is x): at least
// one colour, and a line for each subslice of a stored (slice, colour).
void Database::Impl::check_slice(const Index& x, const Material& m) const {
    const Slot& b = x.slots[keys[key_of(m, Color::Black)].slot];
    const Slot& w = x.slots[keys[key_of(m, Color::White)].slot];
    if (!b.present && !w.present) {
        throw FormatError(slice_file_prefix(m) + ".idx1: no BASE line for slice " + material_text(m));
    }
    for (const Slot* s : {&b, &w}) {
        if (!s->present) continue;
        for (std::uint32_t k = 0; k < s->num_subdbs; ++k) {
            if (x.subdbs[s->first_subdb + k].positions == 0) {
                throw FormatError(slice_file_prefix(m) + ".idx1: slice " + material_text(m) + " colour " +
                                  (s == &b ? "b" : "w") + " has no line for subslice " + std::to_string(k));
            }
        }
    }
}

// Reads and checks the files `which` (not yet published, in increasing
// order), then publishes them. The checks and their order are those of an
// Eager open restricted to these files: first every file in turn
// (read_index), then every slice of them in the order of the levels and of
// normalized_slices(). If anything throws, nothing is published. Caller
// holds load_mutex.
void Database::Impl::load_files(const std::vector<std::uint32_t>& which) const {
    std::vector<std::unique_ptr<Index>> read(files.size());
    std::vector<bool> selected(files.size(), false);
    for (const std::uint32_t fn : which) {
        selected[fn] = true;
        if (published[fn].read_error) std::rethrow_exception(published[fn].read_error);
        if (published[fn].check_error) continue;  // rethrow in the completeness phase, in its original order
        try { read[fn] = read_index(fn); }
        catch (...) { published[fn].read_error = std::current_exception(); throw; }
    }
    for (int n = 2; n <= max_loaded; ++n) {
        for (const Material& m : normalized_slices(n)) {
            const auto fn = static_cast<std::uint32_t>(keys[key_of(m, Color::Black)].file);
            if (!selected[fn]) continue;
            if (published[fn].check_error) std::rethrow_exception(published[fn].check_error);
            try { check_slice(*read[fn], m); }
            catch (...) { published[fn].check_error = std::current_exception(); throw; }
        }
    }
    for (const std::uint32_t fn : which) {
        published[fn].owned = std::move(read[fn]);
        published[fn].ready.store(published[fn].owned.get(), std::memory_order_release);
    }
}

void Database::Impl::load_all() const {
    std::lock_guard<std::mutex> lock(load_mutex);
    std::vector<std::uint32_t> which;
    for (std::uint32_t fn = 0; fn < files.size(); ++fn) {
        if (published[fn].ready.load(std::memory_order_relaxed) == nullptr) which.push_back(fn);
    }
    if (!which.empty()) load_files(which);
}

// The Index of a file: published already (one acquire load), or read now.
const Database::Impl::Index& Database::Impl::index(std::uint32_t fn) const {
    if (const Index* x = published[fn].ready.load(std::memory_order_acquire)) return *x;
    std::lock_guard<std::mutex> lock(load_mutex);
    if (published[fn].ready.load(std::memory_order_relaxed) == nullptr) load_files({fn});  // else: another thread did
    return *published[fn].owned;
}

// The Index and the Slot of a normalised (slice, colour) of a loaded level.
Database::Impl::Where Database::Impl::where(const Material& n, Color c) const {
    const KeyRef& k = keys[key_of(n, c)];
    if (k.file < 0) throw std::logic_error("slice " + material_text(n) + " is not in a loaded level");  // callers check counts
    const Index& x = index(static_cast<std::uint32_t>(k.file));
    return Where{&x, &x.slots[k.slot]};
}

void Database::Impl::build_manifest() {
    std::map<std::string, std::uint64_t> sizes;
    for (const File& f : files) {
        sizes[f.prefix + ".cpr1"] = f.size;
        sizes[f.prefix + ".idx1"] = f.idx_size;
    }
    std::string t = "egdb_raw-manifest 1\nkind kingsrow2\n";
    for (const tables::CrcEntry& e : tables::kCrcTable) {
        auto it = sizes.find(e.name);
        if (it == sizes.end()) continue;
        manifest.files.push_back(ManifestEntry{e.name, it->second, e.crc});
    }
    t += "files " + std::to_string(manifest.files.size()) + "\n";
    for (const ManifestEntry& m : manifest.files) t += m.name + " " + std::to_string(m.size) + " " + hex8(m.crc32) + "\n";
    manifest.text = t;
    manifest.sha256_hex = sha256_hex(t);
}

// ------------------------------------------------------------ FORMATO 3.2, 6
Coverage Database::Impl::coverage(const Material& m, Color to_move, Material* nm, Color* nc) const {
    if (m.bm < 0 || m.bk < 0 || m.wm < 0 || m.wk < 0) throw std::invalid_argument("negative piece count");
    const int nb = m.bm + m.bk, nw = m.wm + m.wk;
    if (nb == 0 || nw == 0) return Coverage::NoPieces;
    if (nb + nw > max_loaded || nb > kMaxPerSide || nw > kMaxPerSide) return Coverage::NotCovered;
    Color c;
    const Material n = normalized_material(m, to_move, &c);
    if (nm) *nm = n;
    if (nc) *nc = c;
    if (where(n, c).slot->present) return Coverage::Stored;  // reads the file of n if not read yet
    const Color other = c == Color::Black ? Color::White : Color::Black;
    return where(n, other).slot->present ? Coverage::NotStored : Coverage::NotCovered;
}

// ------------------------------------------------------------ FORMATO 8
Result Database::Impl::lookup(const Position& p) const {
    std::string why;
    if (!is_valid(p, &why)) throw std::invalid_argument("invalid position: " + why);
    const Pieces pieces = split(p);
    const Material m = count(pieces);
    if (m.bm + m.bk == 0) return p.to_move == Color::Black ? Result::Loss : Result::Win;
    if (m.wm + m.wk == 0) return p.to_move == Color::White ? Result::Loss : Result::Win;
    switch (coverage(m, p.to_move, nullptr, nullptr)) {
        case Coverage::Stored: break;
        case Coverage::NotStored: return Result::NotStored;
        case Coverage::NotCovered: return Result::NotCovered;
        case Coverage::NoPieces: throw std::logic_error("unreachable: no pieces");
    }
    const Normalized n = normalize(pieces, p.to_move);
    const Where w = where(n.material, n.to_move);  // the Index coverage() needed: already read
    const Slot& slot = *w.slot;
    const Index& x = *w.index;
    const std::uint64_t index64 = slice_index(n.pieces);
    if (index64 >= slice_size(n.material)) throw std::logic_error("slice_index out of range");  // cannot happen
    const std::uint64_t sub = index64 / kSubslice;
    const std::uint64_t index = index64 % kSubslice;
    if (sub >= slot.num_subdbs) throw std::logic_error("subslice out of range");  // cannot happen
    const Subdb& s = x.subdbs[slot.first_subdb + sub];
    if (index >= s.positions) throw std::logic_error("index beyond the subslice");  // cannot happen

    std::uint8_t real;
    if (s.single != kNotSingleValue) {
        real = s.single;
    } else {
        // k = last block whose first index is <= index (FORMATO 5.3, A7 find_block).
        const std::uint32_t* idx = x.indices.data() + s.first_entry;
        const std::uint32_t k =
            static_cast<std::uint32_t>(std::upper_bound(idx, idx + s.num_blocks, static_cast<std::uint32_t>(index)) - idx) - 1;
        const File& f = files[s.file];
        const std::uint64_t block_start = (s.first_block + k) * kBlock;
        const std::uint64_t limit = std::min({block_start + kBlock, f.size, s.end});  // never read another stream
        const std::size_t begin = k == 0 ? s.startbyte : 0;
        const int v = decode_in_block(f.data + block_start, begin, static_cast<std::size_t>(limit - block_start),
                                      x.catalog[s.first_entry + k], idx[k], index);
        real = static_cast<std::uint8_t>(virtual_to_real(x.vmap[s.first_entry + k], v));
    }
    switch (real) {
        case 0: return Result::Unknown;
        case 1: return Result::Win;
        case 2: return Result::Loss;
        case 3: return Result::Draw;
    }
    throw FormatError("stored value out of range");
}

// ------------------------------------------------------------ public wrappers
Database::Database(std::unique_ptr<Impl> impl) : impl_(std::move(impl)) {}
Database::~Database() = default;

std::unique_ptr<Database> Database::open(const std::string& directory, int max_pieces, Loading loading) {
    auto impl = std::make_unique<Impl>();
    impl->load(directory, max_pieces, loading);
    return std::unique_ptr<Database>(new Database(std::move(impl)));
}

void Database::load_all() const { impl_->load_all(); }
Result Database::lookup(const Position& p) const { return impl_->lookup(p); }
Coverage Database::coverage(const Material& m, Color to_move) const { return impl_->coverage(m, to_move, nullptr, nullptr); }
int Database::max_pieces_loaded() const { return impl_->max_loaded; }
const Manifest& Database::manifest() const { return impl_->manifest; }
const std::string& Database::directory() const { return impl_->directory; }

// ------------------------------------------------------------ verification
CrcReport Database::verify_crc(const std::function<void(const CrcReport::File&)>& progress) const {
    impl_->load_all();
    CrcReport r;
    r.ok = true;
    for (const tables::CrcEntry& e : tables::kCrcTable) {
        for (std::uint32_t fn = 0; fn < impl_->files.size(); ++fn) {
            const Impl::File& f = impl_->files[fn];
            CrcReport::File out;
            if (e.name == f.prefix + ".cpr1") {
                // CRC of the mapped bytes: exactly the bytes lookups read.
                // (madvise only changes read-ahead: advice, harmless while other threads look up.)
                if (f.size > 0) ::madvise(const_cast<std::uint8_t*>(f.data), f.size, MADV_SEQUENTIAL);
                out.actual = crc32(f.data, static_cast<std::size_t>(f.size));
                if (f.size > 0) ::madvise(const_cast<std::uint8_t*>(f.data), f.size, MADV_RANDOM);
            } else if (e.name == f.prefix + ".idx1") {
                out.actual = impl_->index(fn).idx_crc;  // CRC of the text that was parsed
            } else {
                continue;
            }
            out.name = e.name;
            out.expected = e.crc;
            out.ok = out.actual == out.expected;
            r.ok = r.ok && out.ok;
            r.files.push_back(out);
            if (progress) progress(out);
        }
    }
    if (r.files.size() != 2 * impl_->files.size()) r.ok = false;  // every loaded file must be in the table
    return r;
}

DecodeReport Database::verify_decode() const {
    const Impl& d = *impl_;
    d.load_all();
    DecodeReport r;
    // The pass reads the files almost sequentially: ask for read-ahead while it runs.
    struct Advice {
        const Impl& d;
        explicit Advice(const Impl& x) : d(x) { set(MADV_SEQUENTIAL); }
        ~Advice() { set(MADV_RANDOM); }
        void set(int a) const {
            for (const Impl::File& f : d.files) {
                if (f.size > 0) ::madvise(const_cast<std::uint8_t*>(f.data), f.size, a);
            }
        }
    } advice(d);
    auto where = [&](const Impl::Subdb& s, std::uint32_t k) {
        return d.files[s.file].prefix + ".cpr1 stream at " + std::to_string(s.first_block) + "/" + std::to_string(s.startbyte) +
               ", block " + std::to_string(k) + ": ";
    };
    // Visit the streams in file order (sequential reads).
    for (std::uint32_t fn = 0; fn < d.files.size(); ++fn) {
        const Impl::Index& x = d.index(fn);
        std::vector<std::size_t> order(x.subdbs.size());
        for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
        std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return x.subdbs[a].begin < x.subdbs[b].begin; });
        for (const std::size_t si : order) {
            const Impl::Subdb& s = x.subdbs[si];
            r.positions += s.positions;
            if (s.single != kNotSingleValue) {
                ++r.single_value_subdbs;
                continue;
            }
            ++r.compressed_subdbs;
            const Impl::File& f = d.files[s.file];
            for (std::uint32_t k = 0; k < s.num_blocks; ++k) {
                const std::uint64_t block_start = (s.first_block + k) * kBlock;
                const std::uint64_t from = block_start + (k == 0 ? s.startbyte : 0);
                const std::uint8_t cat = x.catalog[s.first_entry + k];
                const std::uint64_t first = x.indices[s.first_entry + k];
                const bool last = k + 1 == s.num_blocks;
                const std::uint64_t target = (last ? s.positions : x.indices[s.first_entry + k + 1]) - first;
                std::uint64_t sum = 0, i = from;
                if (!last) {
                    // An intermediate block is used to its last byte and ends exactly on indices[k+1].
                    const std::uint64_t to = block_start + kBlock;
                    if (to > s.end) {
                        r.errors.push_back(where(s, k) + "intermediate block extends beyond the stream");
                        break;
                    }
                    for (; i < to; ++i) sum += run_length(cat, f.data[i]);
                    r.codes += to - from;
                    if (sum != target) {
                        r.errors.push_back(where(s, k) + "codes sum to " + std::to_string(sum) + ", expected " +
                                           std::to_string(target));
                    }
                } else {
                    // The last block: codes up to the first one reaching the end of the subslice
                    // (it may overshoot: end-of-slice padding, FORMATO 0.1 / 5.2); the stream must
                    // end right after it, where the next stream (or the file) begins.
                    const std::uint64_t to = std::min(block_start + kBlock, s.end);
                    while (i < to && sum < target) sum += run_length(cat, f.data[i++]);
                    r.codes += i - from;
                    if (sum < target) {
                        r.errors.push_back(where(s, k) + "codes end after " + std::to_string(sum) + " of " + std::to_string(target) +
                                           " positions");
                    } else if (i != s.end) {
                        r.errors.push_back(where(s, k) + std::to_string(s.end - i) + " unused bytes after the last code");
                    } else if (sum > target) {
                        ++r.padded_subdbs;
                        r.max_padding = std::max(r.max_padding, sum - target);
                    }
                }
            }
        }
    }
    return r;
}

// ============================================================ FastReader (fast.hpp)
// Additive: nothing above this line uses it; Database::lookup() is unchanged.
// The code below follows lookup() step by step and changes only where the
// scan of a block starts (checkpoints) or where a value comes from (flat
// slices decoded with the same tables, FORMATO 5.2-5.5).
namespace {

constexpr int kSegments = 16;                         // 256-byte segments of a 4096-byte block
constexpr std::size_t kSegment = kBlock / kSegments;
constexpr int kCounts = kSegments - 1;                 // checkpoints at bytes 256, 512, ..., 3840
constexpr std::uint32_t kNoCheckpoint = 0xFFFFFFFFu;   // boundary at or beyond the end of the block data
constexpr std::uint64_t kNoCounts = ~std::uint64_t{0};  // subslice without checkpoints

// Number of pieces of the slices of a file: "db<N>" or "db<N>-xxxx".
int prefix_pieces(const std::string& prefix) {
    int n = 0;
    for (std::size_t i = 2; i < prefix.size() && prefix[i] >= '0' && prefix[i] <= '9'; ++i) n = n * 10 + (prefix[i] - '0');
    return n;
}

// fn(i) for every i in [0, n), on up to `threads` threads. fn must not throw.
template <class F>
void parallel_for(std::size_t n, int threads, F&& fn) {
    std::atomic<std::size_t> next{0};
    auto work = [&] {
        for (std::size_t i; (i = next.fetch_add(1)) < n;) fn(i);
    };
    const std::size_t t = std::min<std::size_t>(n, static_cast<std::size_t>(std::max(1, threads)));
    std::vector<std::thread> th;
    for (std::size_t i = 1; i < t; ++i) th.emplace_back(work);
    work();
    for (auto& x : th) x.join();
}

// The bytes of block k of a stream, as lookup() delimits them: data[start + begin, start + limit).
struct BlockSpan {
    std::uint64_t start = 0;
    std::size_t begin = 0, limit = 0;
};
BlockSpan block_span(const Database::Impl& d, const Database::Impl::Subdb& s, std::uint32_t k) {
    const Database::Impl::File& f = d.files[s.file];
    const std::uint64_t start = (s.first_block + k) * kBlock;
    const std::uint64_t limit = std::min({start + kBlock, f.size, s.end});  // never another stream
    return BlockSpan{start, k == 0 ? std::size_t{s.startbyte} : 0, static_cast<std::size_t>(limit - start)};
}

Result real_result(unsigned real) {
    switch (real) {
        case 0: return Result::Unknown;
        case 1: return Result::Win;
        case 2: return Result::Loss;
        case 3: return Result::Draw;
    }
    throw FormatError("stored value out of range");
}

}  // namespace

// All values of a stored (slice, colour): 32 real values (2 bits each, FORMATO 5.5) per word.
struct FastReader::Flat {
    std::uint64_t size = 0;
    std::vector<std::uint64_t> words;
    Result get(std::uint64_t i) const {
        if (i >= size) throw std::logic_error("flat slice: index out of range");
        return real_result(static_cast<unsigned>((words[i >> 5] >> (2 * (i & 31))) & 3u));
    }
};

FastReader::FastReader(const Database& db, int max_pieces, int threads) : db_(db) {
    const Database::Impl& d = *db.impl_;
    flat_.resize(kKeys);
    // Checkpoints only for the compressed streams of the files with at most
    // max_pieces pieces (read now if the Database was opened OnFirstUse):
    // cp_at_[file][subslice] = where its blocks' counts start in cp_.
    cp_at_.resize(d.files.size());
    struct Todo {
        const Database::Impl::Index* index;
        std::size_t sub;
    };
    std::vector<Todo> todo;
    std::uint64_t total = 0;
    for (std::uint32_t fn = 0; fn < d.files.size(); ++fn) {
        if (prefix_pieces(d.files[fn].prefix) > max_pieces) continue;  // cp_at_[fn] stays empty: no checkpoints
        const Database::Impl::Index& x = d.index(fn);
        cp_at_[fn].assign(x.subdbs.size(), kNoCounts);
        for (std::size_t i = 0; i < x.subdbs.size(); ++i) {
            const Database::Impl::Subdb& s = x.subdbs[i];
            if (s.single != kNotSingleValue) continue;
            todo.push_back(Todo{&x, i});
            cp_at_[fn][i] = total;
            total += std::uint64_t{s.num_blocks} * kCounts;
        }
    }
    cp_.assign(total, kNoCheckpoint);
    // One full pass over each stream, as verify_decode() does: ask for read-ahead meanwhile.
    for (const Database::Impl::File& f : d.files) {
        if (f.size > 0 && prefix_pieces(f.prefix) <= max_pieces) ::madvise(const_cast<std::uint8_t*>(f.data), f.size, MADV_SEQUENTIAL);
    }
    std::vector<std::string> errors(todo.size());
    parallel_for(todo.size(), threads, [&](std::size_t t) {
        const Database::Impl::Index& x = *todo[t].index;
        const Database::Impl::Subdb& s = x.subdbs[todo[t].sub];
        const Database::Impl::File& f = d.files[s.file];
        try {
            for (std::uint32_t k = 0; k < s.num_blocks; ++k) {
                const BlockSpan b = block_span(d, s, k);
                const std::uint8_t cat = x.catalog[s.first_entry + k];
                const bool last = k + 1 == s.num_blocks;
                const std::uint64_t target =
                    (last ? s.positions : std::uint64_t{x.indices[s.first_entry + k + 1]}) - x.indices[s.first_entry + k];
                std::uint32_t* out = &cp_[cp_at_[s.file][todo[t].sub] + std::uint64_t{k} * kCounts];
                std::uint64_t sum = 0;
                std::size_t i = b.begin;
                for (int j = 1; j < kSegments; ++j) {
                    const std::size_t boundary = static_cast<std::size_t>(j) * kSegment;
                    if (boundary >= b.limit) break;  // stays kNoCheckpoint
                    for (; i < boundary; ++i) sum += run_length(cat, f.data[b.start + i]);
                    if (sum >= kNoCheckpoint) throw FormatError("block span beyond 32 bits");
                    out[j - 1] = static_cast<std::uint32_t>(sum);
                }
                // The checks of verify_decode() on this block.
                if (!last) {
                    if (b.start + kBlock > s.end) throw FormatError("intermediate block extends beyond the stream");
                    for (; i < b.limit; ++i) sum += run_length(cat, f.data[b.start + i]);
                    if (sum != target) throw FormatError("codes of an intermediate block do not sum to its span");
                } else {
                    for (; i < b.limit && sum < target; ++i) sum += run_length(cat, f.data[b.start + i]);
                    if (sum < target) throw FormatError("codes end before the end of the subslice");
                    if (b.start + i != s.end) throw FormatError("unused bytes after the last code");
                }
            }
        } catch (const std::exception& e) {
            errors[t] = f.prefix + ".cpr1 stream at " + std::to_string(s.first_block) + "/" + std::to_string(s.startbyte) +
                        ": " + e.what();
        }
    });
    for (const Database::Impl::File& f : d.files) {
        if (f.size > 0 && prefix_pieces(f.prefix) <= max_pieces) ::madvise(const_cast<std::uint8_t*>(f.data), f.size, MADV_RANDOM);
    }
    for (const std::string& e : errors) {
        if (!e.empty()) throw FormatError(e);
    }
}

FastReader::~FastReader() = default;

std::uint64_t FastReader::checkpoint_bytes() const {
    std::uint64_t at = 0;
    for (const std::vector<std::uint64_t>& v : cp_at_) at += v.size();
    return cp_.size() * sizeof(std::uint32_t) + at * sizeof(std::uint64_t);
}

bool FastReader::locate(const Position& p, Locus& at, Result& early) const {
    if (!is_valid(p)) {
        std::string why;
        is_valid(p, &why);
        throw std::invalid_argument("invalid position: " + why);
    }
    const Pieces pieces = split(p);
    const Material m = count(pieces);
    if (m.bm + m.bk == 0) {
        early = p.to_move == Color::Black ? Result::Loss : Result::Win;
        return false;
    }
    if (m.wm + m.wk == 0) {
        early = p.to_move == Color::White ? Result::Loss : Result::Win;
        return false;
    }
    // Impl::coverage() followed by normalize() (FORMATO 3.2, 3.3, 6), with the
    // same decisions; rev32_fast and slice_index_fast are the tested fast
    // variants of rev32 and slice_index.
    const Database::Impl& d = *db_.impl_;
    const int nb = m.bm + m.bk, nw = m.wm + m.wk;
    if (nb + nw > d.max_loaded || nb > kMaxPerSide || nw > kMaxPerSide) {
        early = Result::NotCovered;
        return false;
    }
    Pieces np = pieces;
    Material nm = m;
    Color nc = p.to_move;
    if (needs_reversal(m, p.to_move)) {
        np = Pieces{rev32_fast(pieces.wm), rev32_fast(pieces.wk), rev32_fast(pieces.bm), rev32_fast(pieces.bk)};
        nm = Material{m.wm, m.wk, m.bm, m.bk};
        nc = p.to_move == Color::Black ? Color::White : Color::Black;
    }
    if (!d.where(nm, nc).slot->present) {
        const Color other = nc == Color::Black ? Color::White : Color::Black;
        early = d.where(nm, other).slot->present ? Result::NotStored : Result::NotCovered;
        return false;
    }
    at.material = nm;
    at.color = nc;
    at.index = slice_index_fast(np);  // range checked by the reader of the value
    return true;
}

Result FastReader::lookup(const Position& p) const {
    Locus at;
    Result early;
    if (!locate(p, at, early)) return early;
    const int key = key_of(at.material, at.color);
    if (const Flat* fl = flat_[static_cast<std::size_t>(key)].get()) return fl->get(at.index);
    const Database::Impl& d = *db_.impl_;
    const Database::Impl::Where w = d.where(at.material, at.color);  // read by locate()
    const Database::Impl::Slot& slot = *w.slot;
    const Database::Impl::Index& x = *w.index;
    const std::uint64_t sub = at.index / kSubslice;
    const std::uint64_t index = at.index % kSubslice;
    if (sub >= slot.num_subdbs) throw std::logic_error("subslice out of range");  // cannot happen
    const std::size_t si = slot.first_subdb + sub;
    const Database::Impl::Subdb& s = x.subdbs[si];
    if (index >= s.positions) throw std::logic_error("index beyond the subslice");  // cannot happen
    if (s.single != kNotSingleValue) return real_result(s.single);
    // k = last block whose first index is <= index (as in lookup()).
    const std::uint32_t* idx = x.indices.data() + s.first_entry;
    const std::uint32_t k =
        static_cast<std::uint32_t>(std::upper_bound(idx, idx + s.num_blocks, static_cast<std::uint32_t>(index)) - idx) - 1;
    const BlockSpan b = block_span(d, s, k);
    std::size_t begin = b.begin;
    std::uint64_t first = idx[k];
    const std::vector<std::uint64_t>& at_file = cp_at_[s.file];  // empty: no checkpoints for this file
    if (!at_file.empty() && at_file[si] != kNoCounts) {
        // The last checkpoint that does not pass the index: the scan starts there.
        const std::uint32_t* c = &cp_[at_file[si] + std::uint64_t{k} * kCounts];
        for (int j = kCounts; j >= 1; --j) {
            if (c[j - 1] != kNoCheckpoint && c[j - 1] <= index - idx[k]) {
                begin = std::max(begin, static_cast<std::size_t>(j) * kSegment);
                first = idx[k] + c[j - 1];
                break;
            }
        }
    }
    const int v = decode_in_block(d.files[s.file].data + b.start, begin, b.limit, x.catalog[s.first_entry + k], first, index);
    return real_result(static_cast<unsigned>(virtual_to_real(x.vmap[s.first_entry + k], v)));
}

std::uint64_t FastReader::flat_bytes(const Material& m) { return (slice_size(m) + 31) / 32 * sizeof(std::uint64_t); }

std::uint64_t FastReader::keep_flat(const Material& m, Color c, int threads) {
    const Database::Impl& d = *db_.impl_;
    if (!stored(m, c)) throw std::invalid_argument("keep_flat: slice not stored for this colour");
    const int key = key_of(m, c);
    if (flat_[static_cast<std::size_t>(key)]) return flat_bytes(m);
    const Database::Impl::Where w = d.where(m, c);
    const Database::Impl::Slot& slot = *w.slot;
    const Database::Impl::Index& x = *w.index;
    auto fl = std::make_unique<Flat>();
    fl->size = slice_size(m);
    fl->words.assign((fl->size + 31) / 32, 0);
    std::uint64_t* words = fl->words.data();
    // Sets values [from, to) to `real`. Words shared with another range are
    // written with an atomic OR (the array starts at 0 and every value is
    // written once); words entirely inside the range belong to this call only.
    auto fill = [words](std::uint64_t from, std::uint64_t to, unsigned real) {
        if (real == 0) return;  // 0 = UNKNOWN is the initial content
        auto set_one = [&](std::uint64_t i) {
            std::atomic_ref<std::uint64_t>(words[i >> 5]).fetch_or(std::uint64_t{real} << (2 * (i & 31)), std::memory_order_relaxed);
        };
        for (; from < to && (from & 31) != 0; ++from) set_one(from);
        for (; to - from >= 32 && from < to; from += 32) words[from >> 5] = std::uint64_t{real} * 0x5555555555555555ull;
        for (; from < to; ++from) set_one(from);
    };
    struct Task {
        std::uint32_t sub, k;  // k = UINT32_MAX: single-valued subslice
    };
    std::vector<Task> tasks;
    for (std::uint32_t sub = 0; sub < slot.num_subdbs; ++sub) {
        const Database::Impl::Subdb& s = x.subdbs[slot.first_subdb + sub];
        if (s.single != kNotSingleValue) {
            tasks.push_back(Task{sub, UINT32_MAX});
        } else {
            for (std::uint32_t k = 0; k < s.num_blocks; ++k) tasks.push_back(Task{sub, k});
        }
    }
    std::vector<std::string> errors(tasks.size());
    parallel_for(tasks.size(), threads, [&](std::size_t t) {
        const Task task = tasks[t];
        const Database::Impl::Subdb& s = x.subdbs[slot.first_subdb + task.sub];
        const std::uint64_t base = std::uint64_t{task.sub} * kSubslice;
        try {
            if (task.k == UINT32_MAX) {
                fill(base, base + s.positions, s.single);
                return;
            }
            const std::uint32_t k = task.k;
            const BlockSpan b = block_span(d, s, k);
            const std::uint8_t cat = x.catalog[s.first_entry + k];
            const std::uint8_t vm = x.vmap[s.first_entry + k];
            const bool last = k + 1 == s.num_blocks;
            const std::uint64_t first = x.indices[s.first_entry + k];
            const std::uint64_t end = last ? s.positions : std::uint64_t{x.indices[s.first_entry + k + 1]};
            const std::uint8_t* data = d.files[s.file].data + b.start;
            std::uint64_t n = first;  // index (in the subslice) of the first position of the current code
            for (std::size_t i = b.begin; i < b.limit && n < end; ++i) {
                const std::uint8_t code = data[i];
                const std::uint32_t len = run_length(cat, code);
                // The run list of the code (FORMATO 5.3): triples (virtual value, length lo, length hi).
                std::size_t off = tables::kValueRunsOff[cat][code];
                std::uint32_t acc = 0;
                while (acc < len) {
                    if (off + 2 >= tables::kValueRunsSize) throw FormatError("run list outside VALUE_RUNS");
                    const int v = tables::kValueRuns[off];
                    const std::uint32_t l = std::uint32_t{tables::kValueRuns[off + 1]} | (std::uint32_t{tables::kValueRuns[off + 2]} << 8);
                    if (v > 2) throw FormatError("virtual value > 2 in VALUE_RUNS");
                    const std::uint64_t from = n + acc, to = std::min<std::uint64_t>(n + std::min(len, acc + l), end);
                    if (from < to) fill(base + from, base + to, static_cast<unsigned>(virtual_to_real(vm, v)));
                    acc += l;
                    off += 3;
                }
                n += len;
            }
            if (n < end) throw FormatError("codes end before the end of the block's span");
            if (!last && n != end) throw FormatError("codes of an intermediate block do not sum to its span");
        } catch (const std::exception& e) {
            errors[t] = std::string("keep_flat: ") + e.what();
        }
    });
    for (const std::string& e : errors) {
        if (!e.empty()) throw FormatError(e);
    }
    flat_[static_cast<std::size_t>(key)] = std::move(fl);
    return flat_bytes(m);
}

void FastReader::drop_flat(const Material& m, Color c) {
    if (stored(m, c)) flat_[static_cast<std::size_t>(key_of(m, c))].reset();
}

bool FastReader::is_flat(const Material& m, Color c) const {
    return stored(m, c) && flat_[static_cast<std::size_t>(key_of(m, c))] != nullptr;
}

bool FastReader::stored(const Material& m, Color c) const {
    if (m.bm < 0 || m.bk < 0 || m.wm < 0 || m.wk < 0 || m.bm > 5 || m.bk > 5 || m.wm > 5 || m.wk > 5) return false;
    const Database::Impl& d = *db_.impl_;
    if (d.keys[key_of(m, c)].file < 0) return false;  // not a normalised slice of a loaded level
    return d.where(m, c).slot->present;
}

const std::string& FastReader::manifest_hex() const { return db_.impl_->manifest.sha256_hex; }

Result FastReader::flat_value(const Material& m, Color c, std::uint64_t i) const {
    if (!is_flat(m, c)) return Result::NotStored;
    return flat_[static_cast<std::size_t>(key_of(m, c))]->get(i);
}

}  // namespace egdb_raw
