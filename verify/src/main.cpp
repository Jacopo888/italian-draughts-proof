// dama_verify command line (INTERFACCIA_CLI.md 2).
//
//   dama_verify succ <fen>
//   dama_verify perft <fen> <depth>
//   dama_verify maschere <fen> (the mask functions used by the scan: captures of
//                               both sides, moves without capture; for confronta.py)
//   dama_verify batch          (lines "succ <fen>" / "perft <fen> <depth>" /
//                               "maschere <fen>" on stdin)
//   dama_verify selftest
//   dama_verify cert ... | converti ... | impronta <file> | impronta-regole
//                              (certificate checker, CERTIFICATI.md 7.3; see cert_cli.cpp)
//   dama_verify scansione ...  (database consistency scan, docs/SCANSIONE.md; see scan_cli.cpp)
//
// Exit codes: succ/perft 0 = ok, 2 = invalid input (message on stderr);
// selftest 0 = all passed, 1 = some failure; usage errors 2.
#include "dama_verify/cert.hpp"
#include "dama_verify/rules.hpp"
#include "dama_verify/scan.hpp"

#include <algorithm>
#include <cstdint>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

namespace {

constexpr int kMaxDepth = 1000;

bool is_space(char ch) { return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n'; }

std::string_view trim(std::string_view s) {
    while (!s.empty() && is_space(s.front())) s.remove_prefix(1);
    while (!s.empty() && is_space(s.back())) s.remove_suffix(1);
    return s;
}

bool parse_depth(std::string_view s, int& depth, std::string& error) {
    s = trim(s);
    if (s.empty()) {
        error = "profondita mancante";
        return false;
    }
    int value = 0;
    for (char ch : s) {
        if (ch < '0' || ch > '9') {
            error = "profondita non valida: " + std::string(s);
            return false;
        }
        value = value * 10 + (ch - '0');
        if (value > kMaxDepth) {
            error = "profondita oltre " + std::to_string(kMaxDepth);
            return false;
        }
    }
    depth = value;
    return true;
}

// Output of `succ`: canonical FENs, no duplicates, sorted as byte strings.
bool run_succ(std::string_view fen, std::string& out, std::string& error) {
    dv::Position p;
    if (!dv::parse_fen(fen, p, &error)) return false;
    dv::Generator g;
    std::vector<dv::Position> succ;
    if (!g.successors(p, succ, &error)) return false;
    std::vector<std::string> lines;
    lines.reserve(succ.size());
    for (const auto& q : succ) lines.push_back(dv::to_fen(q));
    std::sort(lines.begin(), lines.end());  // std::string compares as unsigned bytes for ASCII
    lines.erase(std::unique(lines.begin(), lines.end()), lines.end());
    out.clear();
    for (const auto& l : lines) {
        out += l;
        out += '\n';
    }
    return true;
}

// Output of `maschere` (the mask functions of movegen.cpp used by the scan,
// for scripts/confronta.py): whether the side to move and the other side have
// a capture, then the moves without capture (canonical FENs, sorted).
bool run_masks(std::string_view fen, std::string& out, std::string& error) {
    dv::Position p;
    if (!dv::parse_fen(fen, p, &error)) return false;
    const dv::Masks m = dv::to_masks(p);
    std::vector<dv::Masks> quiet;
    dv::quiet_moves(m, quiet);
    std::vector<std::string> lines;
    for (const auto& q : quiet) lines.push_back(dv::to_fen(dv::to_position(q)));
    std::sort(lines.begin(), lines.end());
    out = "presa_al_tratto " + std::to_string(dv::has_capture(m, m.side) ? 1 : 0) + "\npresa_avversaria " +
          std::to_string(dv::has_capture(m, 1 - m.side) ? 1 : 0) + "\nmosse_semplici " + std::to_string(lines.size()) + "\n";
    for (const auto& l : lines) out += l + '\n';
    return true;
}

bool run_perft(std::string_view fen, std::string_view depth_text, std::string& out, std::string& error) {
    dv::Position p;
    if (!dv::parse_fen(fen, p, &error)) return false;
    int depth = 0;
    if (!parse_depth(depth_text, depth, error)) return false;
    std::uint64_t count = 0;
    if (!dv::perft(p, depth, count, &error)) return false;
    out = std::to_string(count) + '\n';
    return true;
}

// One batch line: "succ <fen>" or "perft <fen> <depth>". The FEN may contain
// spaces (wrapper [FEN "..."]), so for perft the depth is the last token.
bool run_batch_line(std::string_view line, std::string& out, std::string& error) {
    line = trim(line);
    std::size_t cmd_end = 0;
    while (cmd_end < line.size() && !is_space(line[cmd_end])) ++cmd_end;
    const std::string_view cmd = line.substr(0, cmd_end);
    const std::string_view args = trim(line.substr(cmd_end));
    if (cmd == "succ") return run_succ(args, out, error);
    if (cmd == "maschere") return run_masks(args, out, error);
    if (cmd == "perft") {
        std::size_t last = args.size();
        while (last > 0 && !is_space(args[last - 1])) --last;
        if (last == 0) {
            error = "uso: perft <fen> <profondita>";
            return false;
        }
        return run_perft(args.substr(0, last), args.substr(last), out, error);
    }
    error = line.empty() ? "riga vuota" : "comando sconosciuto: " + std::string(cmd);
    return false;
}

int usage() {
    std::cerr << "uso: dama_verify succ <fen> | perft <fen> <profondita> | batch | selftest\n";
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    if (argc < 2) return usage();
    const std::string cmd = argv[1];
    std::string out, error;

    if (cmd == "succ") {
        if (argc != 3) return usage();
        if (!run_succ(argv[2], out, error)) {
            std::cerr << "errore: " << error << '\n';
            return 2;
        }
        std::cout << out << std::flush;
        return 0;
    }
    if (cmd == "maschere") {
        if (argc != 3) return usage();
        if (!run_masks(argv[2], out, error)) {
            std::cerr << "errore: " << error << '\n';
            return 2;
        }
        std::cout << out << std::flush;
        return 0;
    }
    if (cmd == "perft") {
        if (argc != 4) return usage();
        if (!run_perft(argv[2], argv[3], out, error)) {
            std::cerr << "errore: " << error << '\n';
            return 2;
        }
        std::cout << out << std::flush;
        return 0;
    }
    if (cmd == "batch") {
        if (argc != 2) return usage();
        std::string line;
        while (std::getline(std::cin, line)) {
            if (run_batch_line(line, out, error)) {
                std::cout << out;
            } else {
                std::cout << "ERRORE " << error << '\n';
            }
            std::cout << ".\n" << std::flush;  // flush: the caller may be waiting on a pipe
        }
        return 0;
    }
    if (cmd == "selftest") {
        if (argc != 2) return usage();
        const int failures = dv::run_selftest(std::cout) + dv::cert::run_cert_selftest(std::cout);
        std::cout << (failures == 0 ? "selftest: OK\n" : "selftest: FAILED\n") << std::flush;
        return failures == 0 ? 0 : 1;
    }
    if (cmd == "cert" || cmd == "converti" || cmd == "impronta" || cmd == "impronta-regole") {
        const std::vector<std::string> args(argv + 2, argv + argc);
        int code = 0;
        if (cmd == "cert") code = dv::cert::cert_command(args, std::cout, std::cerr);
        if (cmd == "converti") code = dv::cert::convert_command(args, std::cout, std::cerr);
        if (cmd == "impronta") code = dv::cert::hash_command(args, std::cout, std::cerr);
        if (cmd == "impronta-regole") code = dv::cert::rules_hash_command(args, std::cout, std::cerr);
        std::cout << std::flush;
        return code;
    }
    if (cmd == "scansione") {
        const std::vector<std::string> args(argv + 2, argv + argc);
        const int code = dv::scan::scan_command(args, std::cout, std::cerr);
        std::cout << std::flush;
        return code;
    }
    return usage();
}
