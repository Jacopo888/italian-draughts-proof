// `dama_verify scansione ...` (docs/SCANSIONE.md 5).
//
//   scansione esegui --db kingsrow2 <dir> | --db finta <file>  --uscita <dir>
//                    --pezzi <n>[-<m>] [--fetta <wmwkbmbk>] [--thread <t>]
//                    [--esempi <k>] [--limite-espansione <k>] [--memo <k>]
//                    [--motore veloce|riferimento] [--memoria-tabelle <MiB>]
//                    (= --memoria-piatta) [--r4-alternativa] [--senza-r4 (default, ignored)]
//                    [--unita [--collocazioni-per-unita <k>] [--scadenza-unita <minutes>]]
//                    [--simmetria] [--accetta-eseguibili-diversi]
//   scansione componi --uscita <dir> --pezzi <n>[-<m>] [--fetta <wmwkbmbk>]
//   scansione riepilogo --uscita <dir> --pezzi <N> [--accetta-eseguibili-diversi]
//                       [--accetta-derivate]
//   scansione dettaglio --db ... <fen>
//   scansione elenco --pezzi <n>
//
// --unita: units smaller than a slice (SCANSIONE 5.2), in files under
// <uscita>/unita/: a plan per slice, one report per unit, claimed with a lock
// file; several processes (several nodes on a shared file system) may run the
// same command; a slice report is composed when all its units are present.
// --simmetria: colour symmetry (SCANSIONE 1.7): self-mirrored slices with
// White to move only, mirrored pairs by scanning one member and deriving the
// other's report (the derived reports say so: line "origine").
//
// Exit codes: 0 success (esegui: every requested slice complete; riepilogo:
// complete up to N with no violation), 1 failure or violations, 2 usage.
#include "dama_verify/kingsrow2.hpp"
#include "dama_verify/scan.hpp"
#include "dama_verify/scan_fast.hpp"

#include "egdb_raw/egdb_raw.hpp"
#include "egdb_raw/fast.hpp"

#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <ostream>
#include <set>
#include <sstream>
#include <thread>

namespace dv::scan {

namespace {

namespace fs = std::filesystem;

struct Args {
    std::string db_kind, db_path, out_dir, fetta, fen;
    int n_min = 0, n_max = 0;
    SliceOptions opt;
    bool any_exe = false;
    bool units = false;              // --unita
    bool symmetry = false;           // --simmetria
    bool accept_derived = false;     // --accetta-derivate (riepilogo)
    std::uint64_t per_unit = 20'000'000'000;  // --collocazioni-per-unita
    std::uint64_t stale_minutes = 30;          // --scadenza-unita
};

// Default budget of the flat slices of the fast engine: a quarter of the physical memory.
std::uint64_t default_flat_budget() {
    const long pages = ::sysconf(_SC_PHYS_PAGES), size = ::sysconf(_SC_PAGE_SIZE);
    return pages > 0 && size > 0 ? static_cast<std::uint64_t>(pages) * static_cast<std::uint64_t>(size) / 4 : 0;
}

bool parse_uint(const std::string& s, std::uint64_t& v) {
    if (s.empty() || s.size() > 18 || s.find_first_not_of("0123456789") != std::string::npos) return false;
    v = std::stoull(s);
    return true;
}

bool parse_args(const std::vector<std::string>& a, std::size_t from, Args& r, std::string& why) {
    r.opt.threads = static_cast<int>(std::max(1u, std::thread::hardware_concurrency()));
    r.opt.flat_budget = default_flat_budget();
    for (std::size_t i = from; i < a.size(); ++i) {
        auto need = [&](int k) {
            if (i + static_cast<std::size_t>(k) >= a.size()) {
                why = "argomento mancante dopo " + a[i];
                return false;
            }
            return true;
        };
        std::uint64_t v = 0;
        if (a[i] == "--db") {
            if (!need(2)) return false;
            r.db_kind = a[i + 1];
            r.db_path = a[i + 2];
            i += 2;
        } else if (a[i] == "--uscita") {
            if (!need(1)) return false;
            r.out_dir = a[++i];
        } else if (a[i] == "--pezzi") {
            if (!need(1)) return false;
            const std::string s = a[++i];
            const std::size_t d = s.find('-');
            std::uint64_t x = 0, y = 0;
            if (!parse_uint(s.substr(0, d), x) || (d != std::string::npos && !parse_uint(s.substr(d + 1), y))) {
                why = "--pezzi non valido";
                return false;
            }
            r.n_min = static_cast<int>(x);
            r.n_max = d == std::string::npos ? static_cast<int>(x) : static_cast<int>(y);
            if (r.n_min < 2 || r.n_max > 10 || r.n_min > r.n_max) {
                why = "--pezzi fuori da 2..10";
                return false;
            }
        } else if (a[i] == "--fetta") {
            if (!need(1)) return false;
            r.fetta = a[++i];
        } else if (a[i] == "--thread") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v < 1 || v > 256) {
                why = "--thread non valido";
                return false;
            }
            r.opt.threads = static_cast<int>(v);
            ++i;
        } else if (a[i] == "--esempi") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v > 100000) {
                why = "--esempi non valido";
                return false;
            }
            r.opt.samples = static_cast<int>(v);
            ++i;
        } else if (a[i] == "--limite-espansione") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v < 1) {
                why = "--limite-espansione non valido";
                return false;
            }
            r.opt.max_expansion = v;
            ++i;
        } else if (a[i] == "--memo") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v < 1) {
                why = "--memo non valido";
                return false;
            }
            r.opt.memo_limit = v;
            ++i;
        } else if (a[i] == "--senza-r4") {
            r.opt.alt_r4 = false;  // the default; accepted for the command lines already in use
        } else if (a[i] == "--r4-alternativa") {
            r.opt.alt_r4 = true;
        } else if (a[i] == "--motore") {
            if (!need(1) || (a[i + 1] != "veloce" && a[i + 1] != "riferimento")) {
                why = "--motore veloce|riferimento";
                return false;
            }
            r.opt.engine = a[i + 1] == "veloce" ? Engine::Veloce : Engine::Riferimento;
            ++i;
        } else if (a[i] == "--memoria-piatta" || a[i] == "--memoria-tabelle") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v > (std::uint64_t{1} << 30)) {
                why = a[i] + " <MiB> non valido";
                return false;
            }
            r.opt.flat_budget = v << 20;
            ++i;
        } else if (a[i] == "--accetta-eseguibili-diversi") {
            r.any_exe = true;
        } else if (a[i] == "--unita") {
            r.units = true;
        } else if (a[i] == "--simmetria") {
            r.symmetry = true;
        } else if (a[i] == "--accetta-derivate") {
            r.accept_derived = true;
        } else if (a[i] == "--collocazioni-per-unita") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v < 1) {
                why = "--collocazioni-per-unita non valido";
                return false;
            }
            r.per_unit = v;
            ++i;
        } else if (a[i] == "--scadenza-unita") {
            if (!need(1) || !parse_uint(a[i + 1], v) || v < 1) {
                why = "--scadenza-unita <minuti> non valido";
                return false;
            }
            r.stale_minutes = v;
            ++i;
        } else if (!a[i].empty() && a[i][0] != '-' && r.fen.empty()) {
            r.fen = a[i];
        } else {
            why = "opzione sconosciuta: " + a[i];
            return false;
        }
    }
    return true;
}

// Level (number of pieces) of a database file name: db<N>.xxx or db<N>-yyyy.xxx.
int file_level(const std::string& name) {
    if (name.rfind("db", 0) != 0) return 99;
    int n = 0;
    std::size_t i = 2;
    while (i < name.size() && std::isdigit(static_cast<unsigned char>(name[i]))) n = n * 10 + (name[i++] - '0');
    return n;
}

struct Db {
    std::unique_ptr<cert::RawReader> reader;
    std::unique_ptr<egdb_raw::Database> raw;  // kingsrow2 only: the same directory, for the fast engine
    std::string identity;                     // "kingsrow2 <hex>"
    std::vector<std::string> manifest_lines;  // kingsrow2 only: "<name> <size> <crc>"
    std::string restricted(int n) const {     // SHA-256 of the manifest of files with <= n pieces
        if (manifest_lines.empty()) return "-";
        std::vector<std::string> keep;
        for (const auto& l : manifest_lines) {
            if (file_level(l.substr(0, l.find(' '))) <= n) keep.push_back(l);
        }
        std::string text = "egdb_raw-manifest 1\nkind kingsrow2\nfiles " + std::to_string(keep.size()) + "\n";
        for (const auto& l : keep) text += l + "\n";
        return to_hex(sha256(text));
    }
};

bool open_db(const Args& a, Db& db, std::ostream& err) {
    try {
        if (a.db_kind == "kingsrow2") {
            db.reader = cert::open_kingsrow2(a.db_path);
            auto raw = egdb_raw::Database::open(a.db_path);
            std::istringstream in(raw->manifest().text);
            std::string line;
            int k = 0;
            while (std::getline(in, line)) {
                if (k++ < 3) continue;  // "egdb_raw-manifest 1", "kind kingsrow2", "files <n>"
                if (!line.empty()) db.manifest_lines.push_back(line);
            }
            if (raw->manifest().sha256_hex != to_hex(db.reader->identity().hash)) {
                err << "errore: impronta del manifesto incoerente\n";
                return false;
            }
            db.raw = std::move(raw);
        } else if (a.db_kind == "finta") {
            db.reader = cert::load_fake_table(a.db_path);
        } else {
            err << "errore: --db kingsrow2 <cartella> oppure --db finta <file>\n";
            return false;
        }
    } catch (const cert::UsageError& e) {
        err << "errore: " << e.message << '\n';
        return false;
    } catch (const std::exception& e) {
        err << "errore: " << e.what() << '\n';
        return false;
    }
    db.identity = cert::db_text(db.reader->identity());
    return true;
}

ReportIdentity identity_for(const Db& db, int n) {
    ReportIdentity id;
    id.tool = kToolVersion;
    id.executable = executable_hash();
    id.rules = to_hex(cert::rules_hash());
    id.db = db.identity;
    id.db_restricted = db.restricted(n);
    return id;
}

std::string report_path(const std::string& dir, const Material& m) {
    return dir + "/fetta_" + std::to_string(m.pieces()) + "_" + m.name() + ".txt";
}

std::string read_all(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    std::ostringstream s;
    s << in.rdbuf();
    return s.str();
}

// A report that counts as done for these identities. A derived report
// (SCANSIONE 1.7, line "origine") counts only for a run with --simmetria.
bool report_done(const std::string& path, const ReportIdentity& id, bool any_exe, bool derived_ok = false) {
    if (!fs::exists(path)) return false;
    ParsedReport r;
    std::string why;
    if (!parse_report(read_all(path), r, why)) return false;
    if (r.fields.count("origine") && !derived_ok) return false;
    return r.fields["stato"] == "COMPLETA" && r.fields["strumento"] == id.tool && r.fields["regole"] == id.rules &&
           r.fields["database"] == id.db && (any_exe || r.fields["eseguibile"] == id.executable);
}

// Writes a file atomically: <path>.tmp.<pid>, then rename (SCANSIONE 5.1).
bool write_atomic(const std::string& path, const std::string& text, std::ostream& err) {
    const std::string tmp = path + ".tmp." + std::to_string(::getpid());
    {
        std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
        f << text;
        f.flush();
        if (!f) {
            err << "errore: scrittura di " << tmp << '\n';
            return false;
        }
    }
    std::error_code ec;
    fs::rename(tmp, path, ec);
    if (ec) {
        err << "errore: rinomina di " << tmp << ": " << ec.message() << '\n';
        return false;
    }
    return true;
}

std::string final_hash(const std::string& report) {  // the value of the last line "impronta <h>"
    const std::size_t k = report.rfind("impronta ");
    if (k == std::string::npos) return "-";
    std::string h = report.substr(k + 9);
    while (!h.empty() && h.back() == '\n') h.pop_back();
    return h;
}

bool self_mirrored(const Material& m) { return m.wm == m.bm && m.wk == m.bk; }

// ------------------------------------------------------------ units in files (SCANSIONE 5.2)
// <uscita>/unita/piano_<n>_<M>.txt          the plan: mode, size, number of units
// <uscita>/unita/unita_<n>_<M>_<i>.txt      the report of unit i
// <uscita>/unita/unita_<n>_<M>_<i>.lock     the claim of unit i (heartbeat: its modification time)
// The plan is created once (link: the first process wins) and then only read.
// Claims only avoid duplicate work: a unit computed twice gives the same
// report; correctness rests on the composition (scan_units.cpp).
struct Plan {
    Material m;
    fast::Mode mode = fast::Mode::Piena;
    std::uint64_t size = 0, units = 0;
    std::string hash;
};

std::string unit_dir(const std::string& out) { return out + "/unita"; }
std::string plan_path(const std::string& out, const Material& m) {
    return unit_dir(out) + "/piano_" + std::to_string(m.pieces()) + "_" + m.name() + ".txt";
}
std::string unit_base(const std::string& out, const Material& m, std::uint64_t i) {
    return unit_dir(out) + "/unita_" + std::to_string(m.pieces()) + "_" + m.name() + "_" + std::to_string(i);
}

std::string plan_text(const Plan& p) {
    std::ostringstream o;
    o << "SCANSIONE-PIANO 1\nfetta " << p.m.name() << " pezzi " << p.m.pieces() << "\nmodo " << fast::mode_name(p.mode)
      << "\ncollocazioni " << p.size << "\nunita " << p.units << '\n';
    const std::string body = o.str();
    return body + "impronta " + to_hex(sha256(body)) + '\n';
}

bool parse_plan(const std::string& text, Plan& p, std::string& why) {
    std::istringstream in(text);
    std::string l[6];
    for (auto& x : l) std::getline(in, x);
    std::string name, w, n, rest;
    std::istringstream f(l[1]);
    std::uint64_t size = 0, units = 0;
    p = Plan{};
    if (l[0] != "SCANSIONE-PIANO 1" || !(f >> w >> name >> rest >> n) || w != "fetta" || name.size() != 4 || rest != "pezzi" ||
        l[2].rfind("modo ", 0) != 0 || !fast::parse_mode(l[2].substr(5), p.mode) || l[3].rfind("collocazioni ", 0) != 0 ||
        !parse_uint(l[3].substr(13), size) || l[4].rfind("unita ", 0) != 0 || !parse_uint(l[4].substr(6), units) ||
        units < 1 || l[5].rfind("impronta ", 0) != 0) {
        why = "piano illeggibile";
        return false;
    }
    p.m = Material{name[0] - '0', name[1] - '0', name[2] - '0', name[3] - '0'};
    p.size = size;
    p.units = units;
    p.hash = l[5].substr(9);
    Plan check = p;
    if (plan_text(check) != text) {
        why = "piano alterato";
        return false;
    }
    return true;
}

// The plan of slice m: read it, or create it (the first process wins).
bool get_plan(const std::string& out, const Material& m, fast::Mode mode, std::uint64_t size, std::uint64_t units, Plan& p,
              std::ostream& err) {
    const std::string path = plan_path(out, m);
    std::string why;
    if (!fs::exists(path)) {
        p = Plan{m, mode, size, units, ""};
        const std::string text = plan_text(p);
        const std::string tmp = path + ".tmp." + std::to_string(::getpid());
        {
            std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
            f << text;
        }
        const int rc = ::link(tmp.c_str(), path.c_str());  // atomic "create if absent"
        ::unlink(tmp.c_str());
        if (rc != 0 && errno != EEXIST) {
            err << "errore: creazione del piano " << path << '\n';
            return false;
        }
    }
    if (!parse_plan(read_all(path), p, why) || !(p.m == m) || p.size != size) {
        err << "errore: piano " << path << ": " << (why.empty() ? "di un'altra fetta" : why) << '\n';
        return false;
    }
    return true;
}

// A claim: the lock file created exclusively; a lock not refreshed for
// `stale` seconds belongs to a process that died, and is taken over (the
// rename lets one taker win).
bool claim(const std::string& lock, std::uint64_t stale) {
    char host[256] = {0};
    ::gethostname(host, sizeof host - 1);
    const std::string me = std::string(host) + " " + std::to_string(::getpid()) + " " + std::to_string(std::time(nullptr)) + "\n";
    for (int attempt = 0; attempt < 2; ++attempt) {
        const int fd = ::open(lock.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0644);
        if (fd >= 0) {
            const bool ok = ::write(fd, me.data(), me.size()) == static_cast<ssize_t>(me.size());
            ::close(fd);
            return ok;
        }
        if (errno != EEXIST) return false;
        struct stat st{};
        if (::stat(lock.c_str(), &st) != 0) continue;  // released meanwhile: try again
        if (static_cast<std::uint64_t>(std::time(nullptr) - st.st_mtime) < stale) return false;
        const std::string old = lock + ".scaduto." + std::string(host) + "." + std::to_string(::getpid());
        if (::rename(lock.c_str(), old.c_str()) != 0) return false;  // someone else took it over
        ::unlink(old.c_str());
    }
    return false;
}

// Refreshes the modification time of the lock every minute while a unit runs.
class Heartbeat {
public:
    explicit Heartbeat(std::string lock) : lock_(std::move(lock)), th_([this] { run(); }) {}
    ~Heartbeat() {
        {
            std::lock_guard<std::mutex> g(mu_);
            stop_ = true;
        }
        cv_.notify_all();
        th_.join();
        ::unlink(lock_.c_str());
    }

private:
    void run() {
        std::unique_lock<std::mutex> g(mu_);
        while (!cv_.wait_for(g, std::chrono::seconds(60), [this] { return stop_; })) ::utimensat(AT_FDCWD, lock_.c_str(), nullptr, 0);
    }
    std::string lock_;
    std::mutex mu_;
    std::condition_variable cv_;
    bool stop_ = false;
    std::thread th_;
};

// A unit report usable for this plan and these identities (same executable: a
// composed report names one).
bool read_unit(const std::string& path, const Plan& p, std::uint64_t i, const ReportIdentity* id, fast::UnitResult& u,
               ReportIdentity& uid, std::string& why) {
    if (!fs::exists(path)) {
        why = "mancante";
        return false;
    }
    std::string plan;
    std::uint64_t index = 0, units = 0;
    if (!fast::parse_unit(read_all(path), u, uid, plan, index, units, why)) return false;
    if (plan != p.hash || index != i || units != p.units || !(u.material == p.m) || u.mode != p.mode ||
        u.lo != fast::unit_bound(p.size, p.units, i) || u.hi != fast::unit_bound(p.size, p.units, i + 1)) {
        why = "non appartiene al piano";
        return false;
    }
    if (id && (uid.tool != id->tool || uid.rules != id->rules || uid.db != id->db || uid.db_restricted != id->db_restricted ||
               uid.executable != id->executable)) {
        why = "identita' diversa";
        return false;
    }
    return true;
}

// Composes the slice reports of a plan whose units are all present
// (SCANSIONE 5.2); writes them. Returns false (and why) if not composable.
bool compose_plan(const std::string& out, const Plan& p, const ReportIdentity* id, std::vector<SliceResult>& done,
                  std::string& why, std::ostream& err) {
    std::vector<fast::UnitResult> units;
    ReportIdentity first;
    // Unit files beyond the plan are an error (a different plan was used).
    const std::string prefix = "unita_" + std::to_string(p.m.pieces()) + "_" + p.m.name() + "_";
    for (const auto& e : fs::directory_iterator(unit_dir(out))) {
        const std::string n = e.path().filename().string();
        if (n.rfind(prefix, 0) != 0 || n.size() < prefix.size() + 5 || n.substr(n.size() - 4) != ".txt") continue;
        std::uint64_t i = 0;
        if (!parse_uint(n.substr(prefix.size(), n.size() - prefix.size() - 4), i) || i >= p.units) {
            why = "rapporto di unita' fuori dal piano: " + n;
            return false;
        }
    }
    for (std::uint64_t i = 0; i < p.units; ++i) {
        fast::UnitResult u;
        ReportIdentity uid;
        std::string w;
        if (!read_unit(unit_base(out, p.m, i) + ".txt", p, i, id, u, uid, w)) {
            why = "unita' " + std::to_string(i) + ": " + w;
            return false;
        }
        if (i == 0) first = uid;
        if (uid.tool != first.tool || uid.rules != first.rules || uid.db != first.db || uid.db_restricted != first.db_restricted ||
            uid.executable != first.executable) {
            why = "unita' con identita' diverse";
            return false;
        }
        units.push_back(std::move(u));
    }
    SliceResult r, mir;
    if (!fast::compose_units(std::move(units), r, p.mode == fast::Mode::Coppia ? &mir : nullptr, why)) return false;
    const std::string text = format_report(r, first);
    if (!write_atomic(report_path(out, p.m), text, err)) {
        why = "scrittura";
        return false;
    }
    done.push_back(r);
    if (p.mode == fast::Mode::Coppia && r.complete) {
        mir.origin = "derivata " + p.m.name() + " " + final_hash(text);
        if (!write_atomic(report_path(out, mir.material), format_report(mir, first), err)) {
            why = "scrittura";
            return false;
        }
        done.push_back(mir);
    }
    return true;
}

int run_esegui(const Args& a, std::ostream& out, std::ostream& err) {
    if (a.out_dir.empty() || a.n_min == 0) {
        err << "uso: scansione esegui --db ... --uscita <cartella> --pezzi <n>[-<m>]\n";
        return 2;
    }
    Db db;
    if (!open_db(a, db, err)) return 2;
    if (a.opt.engine == Engine::Riferimento && (a.units || a.symmetry)) {
        err << "errore: --unita e --simmetria richiedono il motore veloce\n";
        return 2;
    }
    if (a.symmetry && a.opt.alt_r4) {
        err << "errore: --simmetria e --r4-alternativa non vanno insieme (SCANSIONE 1.7)\n";
        return 2;
    }
    std::error_code ec;
    fs::create_directories(a.out_dir, ec);
    if (a.units) fs::create_directories(unit_dir(a.out_dir), ec);
    int failures = 0, violations = 0, done = 0, skipped = 0, pending = 0;
    SliceOptions opt = a.opt;
    std::unique_ptr<egdb_raw::FastReader> fast;  // built on the first slice that needs it
    out << "motore " << (opt.engine == Engine::Veloce ? "veloce" : "riferimento") << ", thread " << opt.threads
        << (opt.alt_r4 ? ", diagnostico R4 alternativo" : "") << (a.units ? ", unita' in file" : "")
        << (a.symmetry ? ", simmetria dei colori" : "") << '\n'
        << std::flush;
    auto need_fast = [&]() {
        if (opt.engine != Engine::Veloce || !db.raw || fast) return true;
        // Checkpoints for the files up to the largest slice requested (Lemma 1: nothing larger is read).
        const auto t0 = std::chrono::steady_clock::now();
        try {
            fast = std::make_unique<egdb_raw::FastReader>(*db.raw, a.n_max, opt.threads);
        } catch (const std::exception& e) {
            err << "errore: lettore veloce: " << e.what() << '\n';
            return false;
        }
        opt.fast_reader = fast.get();
        out << "  lettore veloce: punti di controllo fino a " << a.n_max << " pezzi, " << fast->checkpoint_bytes() / 1048576
            << " MiB, " << std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() << " s\n"
            << std::flush;
        return true;
    };
    auto summary = [&](const SliceResult& r) {
        const std::uint64_t pos = r.positions[0] + r.positions[1];
        out << "  fetta " << r.material.name() << ' ' << (r.complete ? "COMPLETA" : "FALLITA " + r.failure)
            << (r.origin.empty() ? "" : " (" + r.origin + ")") << ": posizioni " << pos << ", foglie "
            << r.leaves[0] + r.leaves[1] << ", violazioni W " << r.violations[0] << " B " << r.violations[1] << ", discordanze "
            << r.mismatches << " / alt " << r.mismatches_alt << ", r4 diverse " << r.r4_differs << ", "
            << (r.seconds > 0 ? static_cast<double>(pos) / r.seconds / r.threads : 0.0) << " pos/s/thread\n"
            << std::flush;
        ++done;
        if (!r.complete) ++failures;
        if (r.violations[0] + r.violations[1] > 0) ++violations;
    };
    for (int n = a.n_min; n <= a.n_max; ++n) {
        const ReportIdentity id = identity_for(db, n);
        // What to scan: (material, mode). With --simmetria a mirrored pair is one
        // job on its member with the smaller name, a self-mirrored slice is Meta.
        std::vector<std::pair<Material, fast::Mode>> jobs;
        std::set<std::string> seen;
        for (const Material& m : slices_with(n)) {
            if (!a.fetta.empty() && a.fetta != m.name()) continue;
            Material x = m;
            fast::Mode mode = fast::Mode::Piena;
            if (a.symmetry) {
                if (self_mirrored(m)) {
                    mode = fast::Mode::Meta;
                } else {
                    const Material y = fast::mirror_material(m);
                    if (y.name() < m.name()) x = y;
                    mode = fast::Mode::Coppia;
                }
            }
            if (seen.insert(x.name()).second) jobs.emplace_back(x, mode);
        }
        for (auto [m, mode] : jobs) {
            const bool d1 = report_done(report_path(a.out_dir, m), id, a.any_exe, a.symmetry);
            if (mode == fast::Mode::Coppia) {
                const Material y = fast::mirror_material(m);
                const bool d2 = report_done(report_path(a.out_dir, y), id, a.any_exe, a.symmetry);
                if (d1 && d2) {
                    skipped += 2;
                    continue;
                }
                // One of the two already scanned: the other one is scanned in full.
                if (d1 || d2) {
                    ++skipped;
                    if (d1) m = y;
                    mode = fast::Mode::Piena;
                }
            } else if (d1) {
                ++skipped;
                continue;
            }
            out << "fetta " << m.name() << " (" << n << " pezzi, " << fast::mode_name(mode) << ")\n" << std::flush;
            if (!need_fast()) return 1;
            if (!a.units) {
                // In this process: the units of the memory budget, composed in memory.
                std::vector<SliceResult> rs;
                if (opt.engine == Engine::Riferimento) rs.push_back(scan_slice(m, *db.reader, opt, &out));
                else rs = fast::scan_slice_units(m, mode, *db.reader, opt, &out);
                std::string first_text;
                for (SliceResult& r : rs) {
                    if (&r != &rs.front()) r.origin = "derivata " + m.name() + " " + final_hash(first_text);
                    const std::string text = format_report(r, id);
                    if (first_text.empty()) first_text = text;
                    if (!write_atomic(report_path(a.out_dir, r.material), text, err)) return 1;
                    summary(r);
                }
                continue;
            }
            // Units in files, shared with other processes.
            const std::uint64_t size = fast::MenKings(m).size();
            Plan plan;
            if (!get_plan(a.out_dir, m, mode, size, fast::units_for(size, opt.flat_budget, a.per_unit), plan, err)) {
                ++failures;
                continue;
            }
            if (plan.mode != mode && !(a.symmetry && plan.mode == fast::Mode::Piena)) {
                err << "errore: il piano di " << m.name() << " ha il modo " << fast::mode_name(plan.mode)
                    << " (questa esecuzione: " << fast::mode_name(mode) << "); cancellare il piano o cambiare le opzioni\n";
                ++failures;
                continue;
            }
            std::unique_ptr<fast::SliceContext> ctx;  // built at the first unit claimed here
            std::uint64_t present = 0;
            for (std::uint64_t i = 0; i < plan.units; ++i) {
                const std::string base = unit_base(a.out_dir, m, i);
                fast::UnitResult u;
                ReportIdentity uid;
                std::string why;
                if (read_unit(base + ".txt", plan, i, &id, u, uid, why) && u.r.failure.empty()) {
                    ++present;
                    continue;
                }
                if (!claim(base + ".lock", a.stale_minutes * 60)) continue;  // another process has it
                // Claimed: check again (another process may have finished it meanwhile).
                Heartbeat hb(base + ".lock");
                if (read_unit(base + ".txt", plan, i, &id, u, uid, why) && u.r.failure.empty()) {
                    ++present;
                    continue;
                }
                if (!ctx) {
                    try {
                        ctx = std::make_unique<fast::SliceContext>(m, *db.reader, opt);
                    } catch (const std::exception& e) {
                        err << "errore: " << e.what() << '\n';
                        return 1;
                    }
                }
                out << "  unita' " << i << " di " << plan.units << '\n' << std::flush;
                const fast::UnitResult r = fast::scan_unit(*ctx, plan.mode, fast::unit_bound(plan.size, plan.units, i),
                                                           fast::unit_bound(plan.size, plan.units, i + 1), opt, &out);
                if (!write_atomic(base + ".txt", fast::format_unit(r, id, plan.hash, i, plan.units), err)) return 1;
                if (r.r.failure.empty()) ++present;
                else out << "  unita' " << i << " FALLITA: " << r.r.failure << '\n' << std::flush;
            }
            if (ctx) ctx->flats.release();
            if (present < plan.units) {
                out << "  fetta " << m.name() << ": " << present << " unita' di " << plan.units
                    << " complete; le altre sono in corso altrove o da rifare\n"
                    << std::flush;
                ++pending;
                continue;
            }
            std::vector<SliceResult> rs;
            std::string why;
            if (!compose_plan(a.out_dir, plan, &id, rs, why, err)) {
                // Another process may have changed the files meanwhile; the next run composes.
                out << "  fetta " << m.name() << ": composizione non riuscita: " << why << '\n' << std::flush;
                ++failures;
                continue;
            }
            for (const SliceResult& r : rs) summary(r);
        }
    }
    out << "eseguite " << done << ", gia' complete " << skipped << ", fallite " << failures << ", con violazioni " << violations
        << (a.units ? ", in corso altrove " + std::to_string(pending) : "") << '\n';
    return failures + violations + pending == 0 ? 0 : 1;
}

// `componi`: the slice reports of every plan whose units are all present.
int run_componi(const Args& a, std::ostream& out, std::ostream& err) {
    if (a.out_dir.empty() || a.n_min == 0) {
        err << "uso: scansione componi --uscita <cartella> --pezzi <n>[-<m>]\n";
        return 2;
    }
    int composed = 0, missing = 0;
    for (int n = a.n_min; n <= a.n_max; ++n) {
        for (const Material& m : slices_with(n)) {
            if (!a.fetta.empty() && a.fetta != m.name()) continue;
            if (!fs::exists(plan_path(a.out_dir, m))) continue;
            Plan p;
            std::string why;
            if (!parse_plan(read_all(plan_path(a.out_dir, m)), p, why) || !(p.m == m)) {
                err << "errore: piano di " << m.name() << ": " << why << '\n';
                ++missing;
                continue;
            }
            std::vector<SliceResult> rs;
            if (!compose_plan(a.out_dir, p, nullptr, rs, why, err)) {
                out << "fetta " << m.name() << ": " << why << '\n';
                ++missing;
                continue;
            }
            for (const SliceResult& r : rs) {
                out << "fetta " << r.material.name() << ' ' << (r.complete ? "COMPLETA" : "FALLITA " + r.failure)
                    << (r.origin.empty() ? "" : " (" + r.origin + ")") << '\n';
            }
            ++composed;
        }
    }
    out << "composte " << composed << ", non componibili " << missing << '\n';
    return missing == 0 ? 0 : 1;
}

// "W a B b" -> {a, b}
bool two(const std::string& s, std::uint64_t v[2]) {
    std::istringstream in(s);
    std::string w, b;
    return static_cast<bool>(in >> w >> v[0] >> b >> v[1]) && w == "W" && b == "B";
}

std::uint64_t one(const std::string& s) {
    std::uint64_t v = 0;
    std::istringstream in(s);
    in >> v;
    return v;
}

// "W a B b" -> "W b B a"
std::string swap_wb(const std::string& s) {
    std::uint64_t v[2];
    if (!two(s, v)) return "?";
    return "W " + std::to_string(v[1]) + " B " + std::to_string(v[0]);
}

// A derived report follows from its source by SCANSIONE 1.7 (lemma 3),
// field by field (the statistics excepted).
bool check_derived(const std::string& dir, const Material& m, ParsedReport& d, std::string& why) {
    auto& f = d.fields;
    const std::vector<std::string> per_side = {"posizioni", "attese", "senza_mosse", "foglie", "escluse_presa_al_tratto",
                                               "escluse_presa_avversaria", "escluse_senza_pezzi", "escluse_non_coperta",
                                               "escluse_sconosciuto", "escluse_altro", "etichette_non_perde", "violazioni"};
    if (f["discordanze_alternativa"] != "0" || f["violazioni_alternativa"] != "W 0 B 0" || f["mosse_diverse_r4"] != "0") {
        why = "diagnostico R4 alternativo in un rapporto derivato";
        return false;
    }
    if (f["origine"] == "derivata_meta B") {
        if (!self_mirrored(m)) {
            why = "meta su una fetta non speculare a se stessa";
            return false;
        }
        for (const auto& k : per_side) {
            if (f[k] != swap_wb(f[k])) {
                why = "campo " + k + ": le due meta' differiscono";
                return false;
            }
        }
        if (f["valori_W"] != f["valori_B"]) {
            why = "valori: le due meta' differiscono";
            return false;
        }
        return true;
    }
    std::istringstream in(f["origine"]);
    std::string word, src, hash;
    const Material y = fast::mirror_material(m);
    if (!(in >> word >> src >> hash) || word != "derivata" || src != y.name()) {
        why = "origine non riconosciuta";
        return false;
    }
    const std::string path = report_path(dir, y), text = fs::exists(path) ? read_all(path) : "";
    ParsedReport s;
    std::string w;
    if (!parse_report(text, s, w) || final_hash(text) != hash) {
        why = "rapporto sorgente " + y.name() + " mancante, illeggibile o diverso da quello citato";
        return false;
    }
    auto& g = s.fields;
    if (g.count("origine") || g["stato"] != "COMPLETA") {
        why = "la sorgente non e' una fetta scansionata e completa";
        return false;
    }
    for (const char* k : {"strumento", "regole", "database", "database_ridotto", "collocazioni", "collocazioni_non_valide",
                          "conteggio", "errori_indice", "discordanze_normativa"}) {
        if (f[k] != g[k]) {
            why = std::string("campo ") + k;
            return false;
        }
    }
    for (const auto& k : per_side) {
        if (f[k] != swap_wb(g[k])) {
            why = "campo " + k;
            return false;
        }
    }
    if (f["valori_W"] != g["valori_B"] || f["valori_B"] != g["valori_W"]) {
        why = "campo valori";
        return false;
    }
    return true;
}

int run_riepilogo(const Args& a, std::ostream& out, std::ostream& err) {
    if (a.out_dir.empty() || a.n_max == 0 || a.n_min != a.n_max) {
        err << "uso: scansione riepilogo --uscita <cartella> --pezzi <N>\n";
        return 2;
    }
    const int N = a.n_max;
    std::set<std::string> dbs, rules, tools, exes;
    std::uint64_t expected_slices = 0, complete = 0, viol_w = 0, viol_b = 0, derived = 0;
    std::vector<std::string> problems;
    struct Tot {
        std::uint64_t slices = 0, positions = 0, leaves = 0, viol = 0, mism = 0, mism_alt = 0, r4 = 0, seconds = 0,
                      thread_seconds = 0, label_w = 0, label_b = 0;
    };
    std::map<int, Tot> tot;
    std::string restricted;
    for (int n = 2; n <= N; ++n) {
        for (const Material& m : slices_with(n)) {
            ++expected_slices;
            const std::string path = report_path(a.out_dir, m);
            if (!fs::exists(path)) {
                problems.push_back("mancante " + m.name());
                continue;
            }
            ParsedReport r;
            std::string why;
            if (!parse_report(read_all(path), r, why)) {
                problems.push_back("illeggibile " + m.name() + ": " + why);
                continue;
            }
            auto& f = r.fields;
            if (f["stato"] != "COMPLETA") {
                problems.push_back("non completa " + m.name() + ": " + f["stato"]);
                continue;
            }
            if (f["fetta"] != m.name() + " pezzi " + std::to_string(n)) {
                problems.push_back("fetta inattesa nel file di " + m.name());
                continue;
            }
            if (f["conteggio"] != "OK" || f["errori_indice"] != "0") {
                problems.push_back("conteggio errato " + m.name());
                continue;
            }
            if (r.fields.count("origine")) {
                // A derived report (SCANSIONE 1.7): only with --accetta-derivate, and only if it
                // follows from its source by the lemma, field by field.
                std::string w;
                if (!a.accept_derived) {
                    problems.push_back("derivata " + m.name() + " (serve --accetta-derivate)");
                    continue;
                }
                if (!check_derived(a.out_dir, m, r, w)) {
                    problems.push_back("derivata " + m.name() + " non coerente con la sorgente: " + w);
                    continue;
                }
                ++derived;
            }
            dbs.insert(f["database"]);
            rules.insert(f["regole"]);
            tools.insert(f["strumento"]);
            exes.insert(f["eseguibile"]);
            if (n == N) restricted = f["database_ridotto"];
            std::uint64_t pos[2], leaves[2], viol[2], lab[2];
            if (!two(f["posizioni"], pos) || !two(f["foglie"], leaves) || !two(f["violazioni"], viol) ||
                !two(f["etichette_non_perde"], lab)) {
                problems.push_back("campi mancanti " + m.name());
                continue;
            }
            ++complete;
            viol_w += viol[0];
            viol_b += viol[1];
            Tot& t = tot[n];
            ++t.slices;
            t.positions += pos[0] + pos[1];
            t.leaves += leaves[0] + leaves[1];
            t.viol += viol[0] + viol[1];
            t.label_w += lab[0];
            t.label_b += lab[1];
            t.mism += one(f["discordanze_normativa"]);
            t.mism_alt += one(f["discordanze_alternativa"]);
            t.r4 += one(f["mosse_diverse_r4"]);
            t.seconds += one(f["secondi"]);
            t.thread_seconds += one(f["secondi"]) * one(f["thread"]);
        }
    }
    if (dbs.size() > 1) problems.push_back("database diversi tra le fette");
    if (rules.size() > 1) problems.push_back("regole diverse tra le fette");
    if (tools.size() > 1) problems.push_back("versioni dello strumento diverse");
    if (exes.size() > 1 && !a.any_exe) problems.push_back("eseguibili diversi tra le fette");
    out << "RIEPILOGO-SCANSIONE 1\n";
    out << "pezzi_max " << N << '\n';
    for (const auto& d : dbs) out << "database " << d << '\n';
    for (const auto& r : rules) out << "regole " << r << '\n';
    for (const auto& t : tools) out << "strumento " << t << '\n';
    for (const auto& e : exes) out << "eseguibile " << e << '\n';
    out << "database_ridotto " << N << ' ' << (restricted.empty() ? "-" : restricted.substr(restricted.find(' ') + 1))
        << '\n';
    out << "fette attese " << expected_slices << " complete " << complete << '\n';
    if (derived > 0) out << "fette derivate " << derived << '\n';  // SCANSIONE 1.7
    for (const auto& [n, t] : tot) {
        out << "pezzi " << n << " fette " << t.slices << " posizioni " << t.positions << " foglie " << t.leaves
            << " etichette_non_perde W " << t.label_w << " B " << t.label_b << " violazioni " << t.viol
            << " discordanze_normativa " << t.mism << " discordanze_alternativa " << t.mism_alt << " mosse_diverse_r4 "
            << t.r4 << " secondi " << t.seconds << " posizioni_per_secondo_per_thread "
            << (t.thread_seconds > 0 ? t.positions / t.thread_seconds : 0) << '\n';
    }
    for (const auto& p : problems) out << "problema " << p << '\n';
    const bool all = problems.empty() && complete == expected_slices;
    if (all && viol_w == 0 && viol_b == 0 && dbs.size() == 1) {
        out << "esito COMPLETA_FINO_A " << N << '\n';
        for (const char* x : {"W", "B"}) {
            out << "SCARICATA COERENZA " << *dbs.begin() << " obiettivo " << x << " pezzi_max " << N << '\n';
        }
        return 0;
    }
    if (viol_w + viol_b > 0) out << "esito VIOLAZIONI W " << viol_w << " B " << viol_b << '\n';
    else out << "esito INCOMPLETA\n";
    return 1;
}

int run_dettaglio(const Args& a, std::ostream& out, std::ostream& err) {
    Db db;
    if (!open_db(a, db, err)) return 2;
    Position p;
    std::string why;
    if (!parse_fen(a.fen, p, &why)) {
        err << "errore: " << why << '\n';
        return 2;
    }
    auto inst = cert::make_dama_instance(share_reader(*db.reader));
    auto alt = make_alt_r4_instance(share_reader(*db.reader));
    DirectClassifier cls(*inst, 1'000'000);
    HashMemo mn(10'000'000), ma(10'000'000);
    Expander en(*inst, cls, mn, 50'000'000), ea(*alt, cls, ma, 50'000'000);
    auto describe = [&](const NodeKey& k, bool with_values) {
        const Cls c = cls.get(k);
        std::string s = inst->show(k) + " ";
        switch (c.kind) {
            case Kind::SenzaMosse: s += "senza_mosse"; break;
            case Kind::Foglia: s += std::string("foglia ") + value_char(c.value); break;
            case Kind::NonFoglia: {
                s += std::string("non_foglia ") + reason_name(c.reason);
                if (with_values) {
                    const Solved n = en.solve(k), al = ea.solve(k);
                    s += std::string(" esatto_normativa ") + value_char(n.value) + " esatto_alternativa " + value_char(al.value);
                }
                break;
            }
            case Kind::Ignoto: s += "?"; break;
        }
        return s;
    };
    try {
        const NodeKey key = cert::encode_key(p);
        out << "posizione " << describe(key, false) << '\n';
        for (int r = 0; r < 2; ++r) {
            Instance& I = r == 0 ? *inst : *alt;
            std::vector<NodeKey> succ;
            I.successors(key, succ);
            out << (r == 0 ? "mosse_normativa " : "mosse_alternativa ") << succ.size() << '\n';
            for (const auto& s : succ) out << "  " << describe(s, true) << '\n';
        }
        const Cls c = cls.get(key);
        if (c.kind == Kind::Foglia) {
            std::vector<NodeKey> succ;
            const LeafCheck n = check_leaf(*inst, cls, en, key, c.value, succ);
            const LeafCheck al = check_leaf(*alt, cls, ea, key, c.value, succ);
            out << "memorizzato " << value_char(c.value) << " ricalcolato_normativa " << value_char(n.recomputed)
                << " ricalcolato_alternativa " << value_char(al.recomputed) << '\n';
            out << "violazione_normativa W " << n.violation[0] << " B " << n.violation[1] << '\n';
        }
    } catch (const std::exception& e) {
        err << "errore: " << e.what() << '\n';
        return 1;
    } catch (const cert::Violation& v) {
        err << "errore: " << v.code << ' ' << v.detail << '\n';
        return 1;
    }
    return 0;
}

int run_elenco(const Args& a, std::ostream& out) {
    for (int n = a.n_min; n <= a.n_max; ++n) {
        std::uint64_t tot = 0;
        for (const Material& m : slices_with(n)) {
            Placement pl(m);
            out << n << ' ' << m.name() << " collocazioni " << pl.size() << '\n';
            tot += pl.size();
        }
        out << n << " totale_collocazioni_per_lato " << tot << '\n';
    }
    return 0;
}

}  // namespace

int scan_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err) {
    if (args.empty()) {
        err << "uso: dama_verify scansione esegui|riepilogo|dettaglio|elenco ...\n";
        return 2;
    }
    Args a;
    std::string why;
    if (!parse_args(args, 1, a, why)) {
        err << "errore: " << why << '\n';
        return 2;
    }
    if (args[0] == "esegui") return run_esegui(a, out, err);
    if (args[0] == "riepilogo") return run_riepilogo(a, out, err);
    if (args[0] == "componi") return run_componi(a, out, err);
    if (args[0] == "dettaglio") return run_dettaglio(a, out, err);
    if (args[0] == "elenco") {
        if (a.n_min == 0) return 2;
        return run_elenco(a, out);
    }
    err << "sottocomando sconosciuto: " << args[0] << '\n';
    return 2;
}

}  // namespace dv::scan
