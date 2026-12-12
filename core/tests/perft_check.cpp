// Checks every line "<fen> <depth> <count>" of PERFT.txt whose count is
// at most the given limit. Usage: perft_check <PERFT.txt> <max_count>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

#include "dama/core.hpp"

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: perft_check <PERFT.txt> <max_count>\n";
        return 2;
    }
    std::ifstream in(argv[1]);
    if (!in) {
        std::cerr << "cannot open " << argv[1] << "\n";
        return 2;
    }
    const std::uint64_t limit = std::strtoull(argv[2], nullptr, 10);
    std::string line;
    int checked = 0, failed = 0, skipped = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ss(line);
        std::string fen;
        int depth;
        std::uint64_t count;
        if (!(ss >> fen >> depth >> count)) {
            std::cerr << "bad line: " << line << "\n";
            ++failed;
            continue;
        }
        if (count > limit) {
            ++skipped;
            continue;
        }
        dama::Position p;
        if (!dama::parse_fen(fen, p) || dama::to_fen(p) != fen) {
            std::cerr << "non-canonical or invalid FEN: " << fen << "\n";
            ++failed;
            continue;
        }
        const std::uint64_t got = dama::perft(p, depth);
        ++checked;
        if (got != count) {
            std::cerr << "MISMATCH " << fen << " depth " << depth << ": expected " << count << " got " << got << "\n";
            ++failed;
        }
    }
    std::cout << "perft_check: " << checked << " checked, " << skipped << " skipped (above limit), " << failed
              << " failed\n";
    return failed == 0 && checked > 0 ? 0 : 1;
}
