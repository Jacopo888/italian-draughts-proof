// egdb_apertura -- what opening the database costs, and where (docs/worklog/DATABASE_OPENING.md).
// A measurement tool, not part of either library.
//
//   egdb_apertura passi <dir> [max_pezzi]       the steps of an eager open, one by one
//   egdb_apertura raw  <dir> [opzioni]          egdb_raw::Database: open, then lookups
//   egdb_apertura egdb <dir> [opzioni]          egdb::Database:     open, then lookups
//
// opzioni:
//   --pigra            raw only: open with Database::Loading::OnFirstUse
//   --indice <file>    egdb only: shared index image (Options::index_image)
//   --flat <p>         egdb only: Options::flat_max_pieces (default 0, as the solver)
//   --posizioni <n>    random lookups after the open (default 1000)
//   --fette <k>        ... spread over k random slices (default 3; 0 = every slice)
//   --pezzi <a>-<b>    ... of a..b pieces (default 9-10, or up to the largest level)
//   --seme <s>         random seed (default 1)
//   --scarta-cache     posix_fadvise(DONTNEED) on every .idx1 before opening (cold index text)
//
// Every phase prints one line: name, wall/user/sys seconds, minor/major page
// faults, and the process's RSS, PSS, private and anonymous memory (MiB) at
// its end (/proc/self/smaps_rollup; "private" also counts file pages that only
// this process has mapped, "anonymous" is memory that belongs to it alone).
// Compiled with -DAPRI_BASE against the libraries before
// docs/worklog/DATABASE_OPENING.md (no lazy mode, no index image).
#include "egdb/egdb.hpp"
#include "egdb_raw/format.hpp"

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace raw = egdb_raw;
namespace fmt = egdb_raw::format;

namespace {

struct Snap {
    double wall = 0, user = 0, sys = 0;
    long minflt = 0, majflt = 0;
};
Snap snap() {
    Snap s;
    s.wall = std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
    rusage u{};
    getrusage(RUSAGE_SELF, &u);
    s.user = u.ru_utime.tv_sec + u.ru_utime.tv_usec * 1e-6;
    s.sys = u.ru_stime.tv_sec + u.ru_stime.tv_usec * 1e-6;
    s.minflt = u.ru_minflt;
    s.majflt = u.ru_majflt;
    return s;
}
std::string memory() {
    std::ifstream in("/proc/self/smaps_rollup");
    std::string line;
    long rss = 0, pss = 0, priv = 0, anon = 0;
    while (std::getline(in, line)) {
        long v = 0;
        char key[64];
        if (std::sscanf(line.c_str(), "%63s %ld", key, &v) != 2) continue;
        const std::string k = key;
        if (k == "Rss:") rss = v;
        else if (k == "Pss:") pss = v;
        else if (k == "Private_Clean:" || k == "Private_Dirty:") priv += v;
        else if (k == "Anonymous:") anon = v;
    }
    char b[160];
    std::snprintf(b, sizeof b, "rss_mib %.1f pss_mib %.1f privata_mib %.1f anonima_mib %.1f", rss / 1024.0, pss / 1024.0, priv / 1024.0,
                  anon / 1024.0);
    return b;
}
void report(const char* phase, const Snap& a, const std::string& extra = "") {
    const Snap b = snap();
    std::printf("fase %-16s wall_s %.4f user_s %.4f sys_s %.4f minflt %ld majflt %ld %s%s%s\n", phase, b.wall - a.wall,
                b.user - a.user, b.sys - a.sys, b.minflt - a.minflt, b.majflt - a.majflt, memory().c_str(),
                extra.empty() ? "" : " ", extra.c_str());
    std::fflush(stdout);
}

std::string path_of(const std::string& dir, const std::string& name) {
    return dir.empty() || dir.back() == '/' ? dir + name : dir + "/" + name;
}
bool exists(const std::string& p, std::uint64_t* size = nullptr) {
    struct stat st{};
    if (::stat(p.c_str(), &st) != 0 || !S_ISREG(st.st_mode)) return false;
    if (size) *size = static_cast<std::uint64_t>(st.st_size);
    return true;
}
std::vector<std::string> present_prefixes(const std::string& dir, int maxp) {
    std::vector<std::string> out;
    for (int n = 2; n <= maxp; ++n)
        for (const std::string& p : fmt::file_prefixes(n))
            if (exists(path_of(dir, p + ".cpr1")) && exists(path_of(dir, p + ".idx1"))) out.push_back(p);
    return out;
}
void drop_cache(const std::string& dir) {
    for (const std::string& p : present_prefixes(dir, 10)) {
        const int fd = ::open(path_of(dir, p + ".idx1").c_str(), O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        ::posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED);
        ::close(fd);
    }
}

int passi(const std::string& dir, int maxp) {
    Snap t = snap();
    std::vector<std::string> prefixes = present_prefixes(dir, maxp);
    report("elenco_stat", t, "file " + std::to_string(prefixes.size()));

    t = snap();
    std::vector<std::string> texts;
    std::uint64_t bytes = 0;
    for (const std::string& p : prefixes) {
        std::ifstream in(path_of(dir, p + ".idx1"), std::ios::binary);
        std::ostringstream ss;
        ss << in.rdbuf();
        texts.push_back(ss.str());
        bytes += texts.back().size();
    }
    report("lettura_flusso", t, "byte " + std::to_string(bytes));

    t = snap();
    std::uint32_t x = 0;
    for (const std::string& s : texts) x ^= fmt::crc32(s.data(), s.size());
    report("crc32", t, "controllo " + std::to_string(x));

    // Parse and build, file by file, as egdb_raw's load_file (entries freed after each file).
    double parse_s = 0, build_s = 0;
    std::uint64_t entries = 0, blocks = 0;
    std::vector<std::uint32_t> indices;
    std::vector<std::uint8_t> catalog, vmap;
    t = snap();
    for (std::size_t i = 0; i < texts.size(); ++i) {
        const auto a = std::chrono::steady_clock::now();
        std::vector<fmt::IdxEntry> e = fmt::parse_idx1(texts[i], prefixes[i] + ".idx1");
        const auto b = std::chrono::steady_clock::now();
        for (const fmt::IdxEntry& x2 : e) {
            ++entries;
            blocks += x2.indices.size();
            indices.insert(indices.end(), x2.indices.begin(), x2.indices.end());
            catalog.insert(catalog.end(), x2.catalog.begin(), x2.catalog.end());
            vmap.insert(vmap.end(), x2.vmap.begin(), x2.vmap.end());
        }
        e.clear();
        e.shrink_to_fit();
        build_s += std::chrono::duration<double>(std::chrono::steady_clock::now() - b).count();
        parse_s += std::chrono::duration<double>(b - a).count();
    }
    char b[160];
    std::snprintf(b, sizeof b, "analisi_s %.3f costruzione_s %.3f righe_base %llu blocchi %llu", parse_s, build_s,
                  static_cast<unsigned long long>(entries), static_cast<unsigned long long>(blocks));
    report("analisi+costr", t, b);
    std::snprintf(b, sizeof b, "capacita_mib %.1f dimensione_mib %.1f",
                  (indices.capacity() * 4 + catalog.capacity() + vmap.capacity()) / 1048576.0,
                  (indices.size() * 4 + catalog.size() + vmap.size()) / 1048576.0);
    std::printf("indice_globale %s\n", b);

    t = snap();
    texts.clear();
    texts.shrink_to_fit();
    report("libera_testo", t);

    t = snap();
    bytes = 0;
    for (const std::string& p : prefixes) {
        const int fd = ::open(path_of(dir, p + ".idx1").c_str(), O_RDONLY | O_CLOEXEC);
        struct stat st{};
        ::fstat(fd, &st);
        std::string s(static_cast<std::size_t>(st.st_size), '\0');
        std::size_t got = 0;
        while (got < s.size()) {
            const ssize_t r = ::read(fd, s.data() + got, s.size() - got);
            if (r <= 0) break;
            got += static_cast<std::size_t>(r);
        }
        ::close(fd);
        bytes += got;
    }
    report("lettura_read", t, "byte " + std::to_string(bytes));

    t = snap();
    std::uint64_t mapped = 0;
    std::vector<std::pair<void*, std::size_t>> maps;
    for (const std::string& p : prefixes) {
        const int fd = ::open(path_of(dir, p + ".cpr1").c_str(), O_RDONLY | O_CLOEXEC);
        struct stat st{};
        ::fstat(fd, &st);
        if (st.st_size > 0) {
            void* m = ::mmap(nullptr, static_cast<std::size_t>(st.st_size), PROT_READ, MAP_SHARED, fd, 0);
            if (m != MAP_FAILED) maps.emplace_back(m, static_cast<std::size_t>(st.st_size));
        }
        ::close(fd);
        mapped += static_cast<std::uint64_t>(st.st_size);
    }
    report("mmap_cpr1", t, "byte " + std::to_string(mapped));
    for (auto& [m, n] : maps) ::munmap(m, n);

    t = snap();
    std::string text = "egdb_raw-manifest 1\nkind kingsrow2\n";
    for (const std::string& p : prefixes) text += p + ".cpr1 1234567890 01234567\n" + p + ".idx1 1234567 01234567\n";
    const std::string h = fmt::sha256_hex(text);
    report("sha256_manif", t, h.substr(0, 8));
    return 0;
}

struct Opt {
    bool lazy = false, drop = false;
    bool copy = false;  // --copia-thp (egdb with --indice: Options::index_image_huge_copy)
    std::string index;
    int flat = 0;
    long positions = 1000;
    int slices = 3, from = 9, to = 10;
    unsigned long long seed = 1;
};

raw::Position random_position(std::mt19937_64& rng, const raw::Material& m, raw::Color c) {
    raw::Position p;
    std::uint32_t used = 0;
    auto place = [&](int count, std::uint32_t allowed, std::uint32_t& colour, bool king) {
        for (int i = 0; i < count; ++i) {
            int b;
            do b = static_cast<int>(rng() % 32);
            while (((used >> b) & 1u) || !((allowed >> b) & 1u));
            used |= 1u << b;
            colour |= 1u << b;
            if (king) p.kings |= 1u << b;
        }
    };
    place(m.bm, 0x0FFFFFFFu, p.black, false);
    place(m.wm, 0xFFFFFFF0u, p.white, false);
    place(m.bk, 0xFFFFFFFFu, p.black, true);
    place(m.wk, 0xFFFFFFFFu, p.white, true);
    p.to_move = c;
    return p;
}

std::vector<raw::Position> positions(const Opt& o, int maxp) {
    std::mt19937_64 rng(o.seed);
    std::vector<raw::Material> all, chosen;
    for (int n = std::max(2, o.from); n <= std::min(maxp, o.to); ++n)
        for (const raw::Material& m : fmt::normalized_slices(n)) all.push_back(m);
    if (all.empty()) return {};
    if (o.slices <= 0 || static_cast<std::size_t>(o.slices) >= all.size()) chosen = all;
    else {
        std::shuffle(all.begin(), all.end(), rng);
        chosen.assign(all.begin(), all.begin() + o.slices);
    }
    std::vector<raw::Position> ps;
    for (long i = 0; i < o.positions; ++i) {
        raw::Material m = chosen[rng() % chosen.size()];
        if (rng() & 1) m = raw::Material{m.wm, m.wk, m.bm, m.bk};
        ps.push_back(random_position(rng, m, (rng() & 1) ? raw::Color::White : raw::Color::Black));
    }
    return ps;
}

int run_raw(const std::string& dir, const Opt& o) {
    if (o.drop) drop_cache(dir);
    Snap t = snap();
    std::unique_ptr<raw::Database> db;
#ifdef APRI_BASE
    if (o.lazy) throw std::invalid_argument("--pigra: not in the baseline library");
    db = raw::Database::open(dir);
#else
    db = raw::Database::open(dir, 10, o.lazy ? raw::Database::Loading::OnFirstUse : raw::Database::Loading::Eager);
#endif
    report("apertura", t, "manifesto " + db->manifest().sha256_hex);
    const std::vector<raw::Position> ps = positions(o, db->max_pieces_loaded());
    t = snap();
    unsigned long long sum = 0;
    for (const raw::Position& p : ps) sum = sum * 7 + static_cast<unsigned>(db->lookup(p));
    report("letture", t, "n " + std::to_string(ps.size()) + " controllo " + std::to_string(sum));
    t = snap();
    sum = 0;
    for (const raw::Position& p : ps) sum = sum * 7 + static_cast<unsigned>(db->lookup(p));
    report("letture_2", t, "n " + std::to_string(ps.size()) + " controllo " + std::to_string(sum));
    return 0;
}

int run_egdb(const std::string& dir, const Opt& o) {
    if (o.drop) drop_cache(dir);
    egdb::Options opt;
    opt.flat_max_pieces = o.flat;
#ifdef APRI_BASE
    if (o.lazy || !o.index.empty()) throw std::invalid_argument("--pigra/--indice: not in the baseline library");
#else
    if (o.lazy) throw std::invalid_argument("--pigra: egdb has no lazy mode (use --indice)");
    opt.index_image = o.index;
    opt.index_image_huge_copy = o.copy;
#endif
    Snap t = snap();
    std::unique_ptr<egdb::Database> db = egdb::Database::open(dir, opt);
    const egdb::Database::MemoryReport m = db->memory();
#ifdef APRI_BASE
    report("apertura", t, "index_bytes " + std::to_string(m.index_bytes));
#else
    report("apertura", t, "index_bytes " + std::to_string(m.index_bytes) + " immagine " + std::to_string(m.image_state) + " " +
                              std::to_string(m.image_bytes) + " manifesto " + db->manifest_sha256());
#endif
    const std::vector<raw::Position> ps = positions(o, db->max_pieces_loaded());
    t = snap();
    unsigned long long sum = 0;
    for (const raw::Position& p : ps) {
        egdb::Value v = db->lookup(p);
        if (v == egdb::Value::Invalid) v = egdb::Value::Invalid;
        sum = sum * 7 + static_cast<unsigned>(v);
    }
    report("letture", t, "n " + std::to_string(ps.size()) + " controllo " + std::to_string(sum));
    t = snap();
    sum = 0;
    for (const raw::Position& p : ps) sum = sum * 7 + static_cast<unsigned>(db->lookup(p));
    report("letture_2", t, "n " + std::to_string(ps.size()) + " controllo " + std::to_string(sum));
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc < 3) {
            std::cerr << "uso: egdb_apertura passi|raw|egdb <cartella> [opzioni]\n";
            return 2;
        }
        const std::string mode = argv[1], dir = argv[2];
        if (mode == "passi") return passi(dir, argc > 3 ? std::atoi(argv[3]) : 10);
        Opt o;
        for (int i = 3; i < argc; ++i) {
            const std::string a = argv[i];
            auto next = [&]() -> std::string {
                if (i + 1 >= argc) throw std::invalid_argument(a + ": valore mancante");
                return argv[++i];
            };
            if (a == "--pigra") o.lazy = true;
            else if (a == "--scarta-cache") o.drop = true;
            else if (a == "--copia-thp") o.copy = true;
            else if (a == "--indice") o.index = next();
            else if (a == "--flat") o.flat = std::stoi(next());
            else if (a == "--posizioni") o.positions = std::stol(next());
            else if (a == "--fette") o.slices = std::stoi(next());
            else if (a == "--seme") o.seed = std::stoull(next());
            else if (a == "--pezzi") {
                const std::string v = next();
                const auto dash = v.find('-');
                o.from = std::stoi(v.substr(0, dash));
                o.to = dash == std::string::npos ? o.from : std::stoi(v.substr(dash + 1));
            } else throw std::invalid_argument("opzione sconosciuta: " + a);
        }
        if (mode == "raw") return run_raw(dir, o);
        if (mode == "egdb") return run_egdb(dir, o);
        std::cerr << "modo sconosciuto: " << mode << "\n";
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "errore: " << e.what() << "\n";
        return 3;
    }
}
