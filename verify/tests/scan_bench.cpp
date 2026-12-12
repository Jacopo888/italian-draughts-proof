// Benchmark of the two engines of the consistency scan (not a test, not
// part of the proof). Every (engine, slice) runs in its own child process,
// so that its peak memory is its own (wait4 -> ru_maxrss).
//
//   verify_scan_bench --db <kingsrow2 directory> --fette <wmwkbmbk>[,<wmwkbmbk>...]
//                     [--motori veloce,riferimento] [--thread <t>] [--ripetizioni <k>]
//                     [--memoria-tabelle <MiB>] (= --memoria-piatta) [--memo <k>] [--r4-alternativa]
//                     [--modo piena|meta|coppia] [--unita <K> [--prima <i>] [--quante <c>]]
//
// --unita K: only units i .. i + c - 1 of the K units of the slice (SCANSIONE
// 5.2; default i = 0, c = 1), in one process; the other options as in
// `scansione esegui`.
//
// Output: TSV on stdout, one row per run:
//   motore fetta pezzi thread rip posizioni prep_s scan_s pos_s_thread cpu_s rss_max_mib esito
// prep_s = construction of the fast reader's checkpoints (fast engine only;
// once per process in a real run); scan_s = the slice (flat slices included);
// pos_s_thread = posizioni / scan_s / thread; cpu_s = CPU time of the whole
// child process (opening the database included), useful on a loaded machine.
#include "dama_verify/kingsrow2.hpp"
#include "dama_verify/scan.hpp"
#include "dama_verify/scan_fast.hpp"

#include "egdb_raw/fast.hpp"

#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

#include <chrono>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace dv;
using namespace dv::scan;

namespace {

std::vector<std::string> split(const std::string& s) {
    std::vector<std::string> out;
    std::stringstream in(s);
    for (std::string x; std::getline(in, x, ',');) {
        if (!x.empty()) out.push_back(x);
    }
    return out;
}

// What to run of a slice: everything (units = 0), or units `first`.. `first + count - 1` of
// `units` (SCANSIONE 5.2), in the mode `mode` (SCANSIONE 1.7).
struct Part {
    std::uint64_t units = 0, first = 0, count = 1;
    fast::Mode mode = fast::Mode::Piena;
};

// One run in the current process; writes "posizioni prep_s scan_s esito" to fd.
void run_one(const std::string& db, const std::string& fetta, const std::string& motore, const SliceOptions& base,
             const Part& part, int fd) {
    std::string line;
    try {
        const Material m{fetta[0] - '0', fetta[1] - '0', fetta[2] - '0', fetta[3] - '0'};
        auto reader = cert::open_kingsrow2(db);
        auto raw = egdb_raw::Database::open(db);
        SliceOptions opt = base;
        opt.engine = motore == "riferimento" ? Engine::Riferimento : Engine::Veloce;
        std::unique_ptr<egdb_raw::FastReader> fr;
        double prep = 0;
        if (opt.engine == Engine::Veloce) {
            const auto t0 = std::chrono::steady_clock::now();
            fr = std::make_unique<egdb_raw::FastReader>(*raw, m.pieces(), opt.threads);
            prep = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            opt.fast_reader = fr.get();
        }
        std::uint64_t pos = 0;
        double secs = 0;
        std::string state = "COMPLETA";
        if (part.units == 0) {
            const SliceResult r = opt.engine == Engine::Veloce ? fast::scan_slice_units(m, part.mode, *reader, opt, &std::cerr).front()
                                                               : scan_slice(m, *reader, opt, &std::cerr);
            pos = r.positions[0] + r.positions[1];
            secs = r.seconds;
            if (!r.complete) state = "FALLITA:" + r.failure;
        } else {
            fast::SliceContext ctx(m, *reader, opt);
            const std::uint64_t size = ctx.mk.size();
            for (std::uint64_t i = part.first; i < part.first + part.count && i < part.units; ++i) {
                const fast::UnitResult u = fast::scan_unit(ctx, part.mode, fast::unit_bound(size, part.units, i),
                                                           fast::unit_bound(size, part.units, i + 1), opt, &std::cerr);
                pos += u.r.positions[0] + u.r.positions[1];
                secs += u.r.seconds;
                const ExpansionStats& e = u.r.exp;
                std::cerr << "  unita' " << i << ": foglie " << u.r.leaves[0] + u.r.leaves[1] << ", grafi " << e.expansions
                          << ", nodi " << e.nodes << ", max " << e.max_nodes << ", patte " << e.draw_nodes << ", violazioni "
                          << u.r.violations[0] + u.r.violations[1] << ", discordanze " << u.r.mismatches << "\n";
                if (!u.r.failure.empty()) state = "FALLITA:" + u.r.failure;
            }
        }
        std::ostringstream o;
        o << pos << '\t' << prep << '\t' << secs << '\t' << state;
        line = o.str();
    } catch (const std::exception& e) {
        line = std::string("0\t0\t0\tERRORE:") + e.what();
    }
    line += '\n';
    if (::write(fd, line.data(), line.size()) < 0) std::perror("write");
}

}  // namespace

int main(int argc, char** argv) {
    std::string db, fette, motori = "veloce,riferimento";
    int reps = 1;
    Part part;
    SliceOptions base;
    base.threads = 1;
    base.flat_budget = std::uint64_t{4096} << 20;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) {
                std::cerr << "argomento mancante dopo " << a << "\n";
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--db") db = next();
        else if (a == "--fette") fette = next();
        else if (a == "--motori") motori = next();
        else if (a == "--thread") base.threads = std::stoi(next());
        else if (a == "--ripetizioni") reps = std::stoi(next());
        else if (a == "--memoria-piatta" || a == "--memoria-tabelle") base.flat_budget = std::stoull(next()) << 20;
        else if (a == "--r4-alternativa") base.alt_r4 = true;
        else if (a == "--memo") base.memo_limit = std::stoull(next());
        else if (a == "--limite-espansione") base.max_expansion = std::stoull(next());
        else if (a == "--unita") part.units = std::stoull(next());
        else if (a == "--prima") part.first = std::stoull(next());
        else if (a == "--quante") part.count = std::stoull(next());
        else if (a == "--modo") {
            if (!fast::parse_mode(next(), part.mode)) {
                std::cerr << "--modo piena|meta|coppia\n";
                return 2;
            }
        } else {
            std::cerr << "opzione sconosciuta: " << a << "\n";
            return 2;
        }
    }
    if (db.empty() || fette.empty()) {
        std::cerr << "uso: verify_scan_bench --db <cartella> --fette <wmwkbmbk>[,...] [--motori veloce,riferimento] "
                     "[--thread t] [--ripetizioni k] [--memoria-piatta MiB] [--r4-alternativa]\n";
        return 2;
    }
    std::cout << "motore\tfetta\tpezzi\tthread\trip\tposizioni\tprep_s\tscan_s\tpos_s_thread\tcpu_s\trss_max_mib\tesito\n"
              << std::flush;
    for (int rep = 1; rep <= reps; ++rep) {
        for (const std::string& f : split(fette)) {
            if (f.size() != 4) continue;
            for (const std::string& mot : split(motori)) {
                int p[2];
                if (::pipe(p) != 0) return 1;
                const pid_t pid = ::fork();
                if (pid == 0) {
                    ::close(p[0]);
                    run_one(db, f, mot, base, part, p[1]);
                    ::close(p[1]);
                    std::_Exit(0);
                }
                ::close(p[1]);
                std::string out;
                char buf[512];
                for (ssize_t k; (k = ::read(p[0], buf, sizeof buf)) > 0;) out.append(buf, static_cast<std::size_t>(k));
                ::close(p[0]);
                int status = 0;
                rusage ru{};
                ::wait4(pid, &status, 0, &ru);
                std::istringstream in(out);
                std::uint64_t pos = 0;
                double prep = 0, secs = 0;
                std::string esito;
                in >> pos >> prep >> secs;
                std::getline(in >> std::ws, esito);
                if (esito.empty()) esito = "PROCESSO_TERMINATO(" + std::to_string(status) + ")";
                const int pieces = (f[0] - '0') + (f[1] - '0') + (f[2] - '0') + (f[3] - '0');
                const double rate = secs > 0 ? static_cast<double>(pos) / secs / base.threads : 0;
                const double cpu = static_cast<double>(ru.ru_utime.tv_sec + ru.ru_stime.tv_sec) +
                                   static_cast<double>(ru.ru_utime.tv_usec + ru.ru_stime.tv_usec) * 1e-6;
                std::cout << mot << '\t' << f << '\t' << pieces << '\t' << base.threads << '\t' << rep << '\t' << pos << '\t'
                          << prep << '\t' << secs << '\t' << static_cast<std::uint64_t>(rate) << '\t' << cpu << '\t'
                          << ru.ru_maxrss / 1024 << '\t' << esito << '\n'
                          << std::flush;
            }
        }
    }
    return 0;
}
