// Tests on the real database files. Run only when DAMA_EGDB_DIR names the
// directory; otherwise the program prints SKIPPED and exits with 77, which
// CTest reports as "Skipped" (never as passed).
//   egdb_db_tests <tests/data>
#include "egdb_raw/format.hpp"
#include "fen.hpp"

#include <cstdlib>
#include <fstream>
#include <iostream>
#include <random>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

using namespace egdb_raw;
using namespace egdb_raw::format;

namespace {

int g_failures = 0;
#define CHECK(cond)                                                                    \
    do {                                                                               \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::cerr << __FILE__ << ":" << __LINE__ << ": CHECK failed: " #cond "\n"; \
        }                                                                              \
    } while (0)

Position random_position(std::mt19937_64& rng, const Material& m, Color to_move) {
    Position p;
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
    p.to_move = to_move;
    return p;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: egdb_db_tests <tests/data>\n";
        return 2;
    }
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    if (dir == nullptr || *dir == '\0') {
        std::cout << "SKIPPED: DAMA_EGDB_DIR is not set\n";
        return 77;
    }
    std::unique_ptr<Database> db = Database::open(dir);
    const int maxp = db->max_pieces_loaded();
    std::cout << "database " << dir << ": pieces up to " << maxp << ", " << db->manifest().files.size() << " files, manifest "
              << db->manifest().sha256_hex << "\n";

    // 1. Test vectors of egdb_example.cpp.
    {
        std::ifstream in(std::string(argv[1]) + "/vectors.tsv");
        std::string line;
        int tested = 0, wrong = 0, beyond = 0;
        while (std::getline(in, line)) {
            if (line.empty() || line[0] == '#') continue;
            std::vector<std::string> f;
            std::stringstream ss(line);
            std::string x;
            while (std::getline(ss, x, '\t')) f.push_back(x);
            Position p;
            CHECK(fen::parse(f[2], p));
            const Result r = db->lookup(p);
            if (std::stoi(f[3]) > maxp) {
                ++beyond;
                CHECK(r == Result::NotCovered);
                continue;
            }
            ++tested;
            if (f[5] != result_name(r)) {
                ++wrong;
                std::cerr << "vector " << f[0] << " " << f[1] << ": expected " << f[5] << ", got " << result_name(r) << "\n";
            }
        }
        std::cout << "vectors: " << tested << " tested, " << wrong << " wrong; " << beyond << " beyond " << maxp
                  << " pieces (NOT_COVERED)\n";
        CHECK(wrong == 0);
        if (maxp == 8) CHECK(tested == 318 && beyond == 59);
    }

    // 2. Coverage of every material (both orientations, both sides to move).
    {
        int stored = 0, not_stored = 0, not_covered = 0;
        for (int bm = 0; bm <= 7; ++bm)
            for (int bk = 0; bk <= 7; ++bk)
                for (int wm = 0; wm <= 7; ++wm)
                    for (int wk = 0; wk <= 7; ++wk)
                        for (Color c : {Color::Black, Color::White}) {
                            const Material m{bm, bk, wm, wk};
                            const int nb = bm + bk, nw = wm + wk;
                            const Coverage cv = db->coverage(m, c);
                            if (nb == 0 || nw == 0) {
                                CHECK(cv == Coverage::NoPieces);
                                continue;
                            }
                            const bool in = nb <= 5 && nw <= 5 && nb + nw <= maxp;
                            if (!in) CHECK(cv == Coverage::NotCovered);
                            if (cv == Coverage::Stored) ++stored;
                            if (cv == Coverage::NotStored) ++not_stored;
                            if (cv == Coverage::NotCovered) ++not_covered;
                            if (in && maxp <= 8) CHECK(cv == Coverage::Stored);  // FORMATO 0.1: both colours up to 8 pieces
                        }
        std::cout << "coverage: " << stored << " (material, side) stored, " << not_stored << " not stored, " << not_covered
                  << " not covered\n";
    }

    // 3. Full decode of every stream (FORMATO 10.2 point 2) with the counts of FORMATO 0.1.
    {
        const DecodeReport d = db->verify_decode();
        for (const auto& e : d.errors) std::cerr << "decode: " << e << "\n";
        std::cout << "decode: " << d.compressed_subdbs << " compressed, " << d.single_value_subdbs << " single-valued, "
                  << d.positions << " positions, padding in " << d.padded_subdbs << " (max " << d.max_padding << ")\n";
        CHECK(d.ok());
        if (maxp == 8) {
            CHECK(d.compressed_subdbs == 351);
            CHECK(d.single_value_subdbs == 56);
            CHECK(d.positions == 322393146161ull);
            CHECK(d.padded_subdbs == 325);
            CHECK(d.max_padding == 7668);
        }
    }

    // 4. Thread safety: 8 threads repeat the same random lookups and agree with one thread.
    {
        std::mt19937_64 rng(99);
        std::vector<Material> slices;
        for (int n = 2; n <= maxp; ++n)
            for (const Material& m : normalized_slices(n)) slices.push_back(m);
        std::vector<Position> ps;
        for (int i = 0; i < 30000; ++i) {
            const Material m = slices[rng() % slices.size()];
            const Material twin{m.wm, m.wk, m.bm, m.bk};
            ps.push_back(random_position(rng, (rng() & 1) ? m : twin, (rng() & 1) ? Color::White : Color::Black));
        }
        std::vector<Result> ref;
        for (const Position& p : ps) ref.push_back(db->lookup(p));
        std::vector<int> diffs(8, 0);
        std::vector<std::thread> th;
        for (int t = 0; t < 8; ++t) {
            th.emplace_back([&, t] {
                for (std::size_t i = 0; i < ps.size(); ++i) {
                    const std::size_t j = (i * 7919 + static_cast<std::size_t>(t) * 104729) % ps.size();
                    if (db->lookup(ps[j]) != ref[j]) ++diffs[static_cast<std::size_t>(t)];
                }
            });
        }
        for (auto& x : th) x.join();
        int total = 0;
        for (int d : diffs) total += d;
        std::cout << "threads: 8 x " << ps.size() << " lookups, " << total << " differences\n";
        CHECK(total == 0);
    }

    std::cout << (g_failures == 0 ? "ALL PASSED" : "FAILED") << "\n";
    return g_failures == 0 ? 0 : 1;
}
