// Re-checks the lines of PERFT.txt ("<canonical fen> <depth> <count>") whose
// count is at most a given limit (default 20,000,000), so that CTest stays fast.
//   verify_perft_check <PERFT.txt> [max_count]
#include "dama_verify/rules.hpp"

#include <cstdint>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

int main(int argc, char** argv) {
    if (argc < 2 || argc > 3) {
        std::cerr << "uso: verify_perft_check <PERFT.txt> [max_count]\n";
        return 2;
    }
    std::uint64_t limit = 20000000;
    if (argc == 3) limit = std::stoull(argv[2]);
    std::ifstream in(argv[1]);
    if (!in) {
        std::cerr << "cannot open " << argv[1] << '\n';
        return 2;
    }
    std::string line;
    int checked = 0, skipped = 0, failed = 0, lineno = 0;
    while (std::getline(in, line)) {
        ++lineno;
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ls(line);
        std::string fen;
        int depth = -1;
        std::uint64_t expected = 0;
        if (!(ls >> fen >> depth >> expected)) {
            std::cerr << "line " << lineno << ": malformed\n";
            ++failed;
            continue;
        }
        dv::Position p;
        std::string err;
        if (!dv::parse_fen(fen, p, &err) || dv::to_fen(p) != fen) {
            std::cerr << "line " << lineno << ": FEN not canonical or invalid: " << err << '\n';
            ++failed;
            continue;
        }
        if (expected > limit) {
            ++skipped;
            continue;
        }
        std::uint64_t got = 0;
        if (!dv::perft(p, depth, got, &err) || got != expected) {
            std::cerr << "line " << lineno << ": " << fen << " depth " << depth << " expected "
                      << expected << " got " << got << '\n';
            ++failed;
            continue;
        }
        ++checked;
    }
    std::cout << checked << " checked, " << skipped << " skipped (count > " << limit << "), "
              << failed << " failed\n";
    return (failed == 0 && checked > 0) ? 0 : 1;
}
