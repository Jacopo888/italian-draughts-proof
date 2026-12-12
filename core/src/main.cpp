// dama_core: command-line interface (docs/INTERFACCIA_CLI.md).
//
//   dama_core succ <fen>
//   dama_core perft <fen> <depth>
//   dama_core batch            (commands on stdin)
//   dama_core selftest
//   dama_core bench <fen> <depth>   (extra: perft with timing on stderr)
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <exception>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

#include "dama/core.hpp"
#include "selftest.hpp"

namespace {

using dama::Position;

// Depth: decimal digits only, value 0..1000 (INTERFACCIA_CLI.md 2).
bool parse_depth(std::string_view s, int& depth) {
    if (s.empty()) return false;
    int v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + (c - '0');
        if (v > 1000) return false;
    }
    depth = v;
    return true;
}

std::string succ_output(const Position& p) {
    dama::SuccessorList l;
    dama::generate_successors(p, l);
    std::vector<std::string> v;
    v.reserve(static_cast<std::size_t>(l.size));
    for (const Position& q : l) v.push_back(dama::to_fen(q));
    std::sort(v.begin(), v.end());  // byte order
    v.erase(std::unique(v.begin(), v.end()), v.end());
    std::string out;
    for (const std::string& s : v) {
        out += s;
        out += '\n';
    }
    return out;
}

std::string join(char** argv, int from, int to) {
    std::string s;
    for (int i = from; i < to; ++i) {
        if (i > from) s += ' ';
        s += argv[i];
    }
    return s;
}

std::string_view trim(std::string_view s) {
    while (!s.empty() && (s.front() == ' ' || s.front() == '\t' || s.front() == '\r')) s.remove_prefix(1);
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t' || s.back() == '\r')) s.remove_suffix(1);
    return s;
}

// Executes one batch line; returns false with a reason on invalid input.
bool run_line(std::string_view line, std::string& out, std::string& why) {
    line = trim(line);
    const std::size_t sp = line.find_first_of(" \t");
    const std::string_view cmd = line.substr(0, sp);
    const std::string_view rest = sp == std::string_view::npos ? std::string_view{} : trim(line.substr(sp + 1));
    Position p;
    if (cmd == "succ") {
        if (rest.empty()) return why = "missing FEN", false;
        if (!dama::parse_fen(rest, p, &why)) return false;
        out = succ_output(p);
        return true;
    }
    if (cmd == "perft") {
        const std::size_t ls = rest.find_last_of(" \t");
        if (ls == std::string_view::npos) return why = "usage: perft <fen> <depth>", false;
        int depth;
        if (!parse_depth(rest.substr(ls + 1), depth)) return why = "invalid depth", false;
        if (!dama::parse_fen(rest.substr(0, ls), p, &why)) return false;
        out = std::to_string(dama::perft(p, depth)) + "\n";
        return true;
    }
    why = line.empty() ? "empty line" : "unknown command";
    return false;
}

int usage() {
    std::cerr << "usage: dama_core succ <fen> | perft <fen> <depth> | batch | selftest | bench <fen> <depth>\n";
    return 2;
}

int run(int argc, char** argv) {
    if (argc < 2) return usage();
    const std::string_view cmd = argv[1];
    if (cmd == "selftest") {
        if (argc != 2) return usage();
        return dama::run_selftest(std::cout) == 0 ? 0 : 1;
    }
    if (cmd == "batch") {
        if (argc != 2) return usage();
        std::ios::sync_with_stdio(false);
        std::string line, out, why;
        while (std::getline(std::cin, line)) {
            bool ok;
            try {
                ok = run_line(line, out, why);
            } catch (const std::exception& e) {
                ok = false;
                why = std::string("internal error: ") + e.what();
            }
            if (ok)
                std::cout << out;
            else
                std::cout << "ERRORE " << why << "\n";
            std::cout << ".\n" << std::flush;  // answer at once: the caller may be waiting on a pipe
        }
        std::cout.flush();
        return 0;
    }
    if (cmd == "succ") {
        if (argc < 3) return usage();
        Position p;
        std::string why;
        if (!dama::parse_fen(join(argv, 2, argc), p, &why)) {
            std::cerr << "invalid FEN: " << why << "\n";
            return 2;
        }
        std::cout << succ_output(p);
        return 0;
    }
    if (cmd == "perft" || cmd == "bench") {
        if (argc < 4) return usage();
        int depth;
        if (!parse_depth(argv[argc - 1], depth)) {
            std::cerr << "invalid depth\n";
            return 2;
        }
        Position p;
        std::string why;
        if (!dama::parse_fen(join(argv, 2, argc - 1), p, &why)) {
            std::cerr << "invalid FEN: " << why << "\n";
            return 2;
        }
        const auto t0 = std::chrono::steady_clock::now();
        const std::uint64_t n = dama::perft(p, depth);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::cout << n << "\n";
        if (cmd == "bench")
            std::cerr << "depth " << depth << ": " << n << " leaves in " << sec << " s = " << (sec > 0 ? n / sec / 1e6 : 0)
                      << " M leaves/s\n";
        return 0;
    }
    return usage();
}

}  // namespace

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << "\n";
        return 3;
    }
}
