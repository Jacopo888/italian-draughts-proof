// Tests of the kingsrow2 adapter (kingsrow2.hpp, cert_kingsrow2.cpp).
//
//   verify_kingsrow2_adapter <egdb_raw/tests/data> <work dir>        conversions (no database)
//   verify_kingsrow2_adapter <egdb_raw/tests/data> <work dir> db     with DAMA_EGDB_DIR; exit 77 if unset
#include "dama_verify/kingsrow2.hpp"
#include "egdb_raw/egdb_raw.hpp"

#include <bit>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using namespace dv;
using namespace dv::cert;

namespace {

int g_failures = 0;
#define CHECK(cond)                                                                    \
    do {                                                                               \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::cerr << __FILE__ << ":" << __LINE__ << ": CHECK failed: " #cond "\n"; \
        }                                                                              \
    } while (0)

struct Vector {
    std::string n, fen_canonical, fen_original, value;
    int pieces = 0;
    char to_move = 'B';
    std::uint32_t black = 0, white = 0, king = 0;
};

std::vector<Vector> read_vectors(const std::string& data) {
    std::ifstream in(data + "/vectors.tsv");
    std::vector<Vector> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> f;
        std::stringstream ss(line);
        std::string x;
        while (std::getline(ss, x, '\t')) f.push_back(x);
        Vector v;
        v.n = f[0];
        v.fen_canonical = f[1];
        v.fen_original = f[2];
        v.pieces = std::stoi(f[3]);
        v.to_move = f[4][0];
        v.value = f[5];
        v.black = static_cast<std::uint32_t>(std::stoul(f[6], nullptr, 16));
        v.white = static_cast<std::uint32_t>(std::stoul(f[7], nullptr, 16));
        v.king = static_cast<std::uint32_t>(std::stoul(f[8], nullptr, 16));
        out.push_back(v);
    }
    return out;
}

Material material_of(const Position& p) {
    Material m;
    for (Piece q : p.board) {
        if (q == Piece::WhiteMan) ++m.white_men;
        if (q == Piece::WhiteKing) ++m.white_kings;
        if (q == Piece::BlackMan) ++m.black_men;
        if (q == Piece::BlackKing) ++m.black_kings;
    }
    return m;
}

void test_conversions(const std::string& data) {
    // Bijection on the 32 squares: one piece on square n gives exactly one bit,
    // all bits distinct, and the bit is the one of egdb_raw's own formula.
    std::set<std::uint32_t> bits;
    std::uint32_t all = 0;
    for (int n = 1; n <= kSquares; ++n) {
        for (Piece q : {Piece::WhiteMan, Piece::WhiteKing, Piece::BlackMan, Piece::BlackKing}) {
            Position p;
            p.board[static_cast<std::size_t>(n - 1)] = q;
            if (!validate(p)) continue;  // men on their promotion row
            const egdb_raw::Position e = to_egdb(p);
            const std::uint32_t b = e.black | e.white;
            CHECK(std::popcount(b) == 1);
            CHECK(b == std::uint32_t{1} << egdb_raw::square_to_bit(n));
            CHECK((e.white != 0) == is_white(q));
            CHECK((e.kings != 0) == is_king(q));
            Position back;
            CHECK(from_egdb(e, back) && back == p);
            if (q == Piece::WhiteKing) {
                bits.insert(b);
                all |= b;
            }
        }
    }
    CHECK(bits.size() == 32 && all == 0xFFFFFFFFu);

    // Random positions: round trip, and side to move.
    std::mt19937_64 rng(4);
    for (int i = 0; i < 200000; ++i) {
        Position p;
        for (int n = 1; n <= kSquares; ++n) {
            const int r = static_cast<int>(rng() % 8);
            Piece q = r < 4 ? Piece::Empty : static_cast<Piece>(r - 3);
            p.board[static_cast<std::size_t>(n - 1)] = q;
        }
        p.to_move = (rng() & 1) ? Side::White : Side::Black;
        if (!validate(p)) continue;
        const egdb_raw::Position e = to_egdb(p);
        CHECK(egdb_raw::is_valid(e));
        Position back;
        CHECK(from_egdb(e, back) && back == p);
        CHECK((e.to_move == egdb_raw::Color::White) == (p.to_move == Side::White));
    }
    // Invalid egdb positions are refused.
    Position dummy;
    CHECK(!from_egdb(egdb_raw::Position{1u, 1u, 0u, egdb_raw::Color::Black}, dummy));

    // The 377 vectors: FEN of egdb_example.cpp read by verify/ gives Gilbert's bitboards.
    int n = 0;
    for (const Vector& v : read_vectors(data)) {
        Position p;
        CHECK(parse_fen(v.fen_original, p));
        CHECK(to_fen(p) == v.fen_canonical);
        const egdb_raw::Position e = to_egdb(p);
        CHECK(e.black == v.black && e.white == v.white && e.kings == v.king);
        CHECK((e.to_move == egdb_raw::Color::Black) == (v.to_move == 'B'));
        Position back;
        CHECK(from_egdb(egdb_raw::Position{v.black, v.white, v.king, v.to_move == 'B' ? egdb_raw::Color::Black : egdb_raw::Color::White},
                        back) &&
              back == p);
        ++n;
    }
    CHECK(n == 377);
    std::cout << "conversions: 32 squares, random round trips, " << n << " vectors\n";

    // Material and player.
    const egdb_raw::Material m = to_egdb(Material{1, 2, 3, 4});  // white men, white kings, black men, black kings
    CHECK(m.bm == 3 && m.bk == 4 && m.wm == 1 && m.wk == 2);
    CHECK(to_egdb(Player::W) == egdb_raw::Color::White && to_egdb(Player::B) == egdb_raw::Color::Black);

    // Unopenable directory: UsageError (exit code 2 of the command line).
    bool usage = false;
    try {
        open_kingsrow2("/nonexistent/egdb");
    } catch (const UsageError&) {
        usage = true;
    }
    CHECK(usage);
}

int run_cert(const std::vector<std::string>& args, std::string& out) {
    std::ostringstream o, e;
    const int rc = cert_command(args, o, e);
    out = o.str() + e.str();
    return rc;
}

void test_database(const std::string& data, const std::string& work, const std::string& dir) {
    std::unique_ptr<RawReader> r = open_kingsrow2(dir);
    std::unique_ptr<egdb_raw::Database> raw = egdb_raw::Database::open(dir);
    CHECK(r->identity().kind == DbKind::Kingsrow2);
    CHECK(to_hex(r->identity().hash) == raw->manifest().sha256_hex);
    const int maxp = raw->max_pieces_loaded();

    int tested = 0, wrong = 0;
    for (const Vector& v : read_vectors(data)) {
        Position p;
        CHECK(parse_fen(v.fen_canonical, p));
        const Player side = p.to_move == Side::White ? Player::W : Player::B;
        const bool cov = r->covers(material_of(p), side);
        CHECK(cov == (v.pieces <= maxp));
        CHECK(!r->loss_certified(p));
        if (!cov) continue;
        const RawValue x = r->value(p);
        // CERTIFICATI.md 0: V vince, P patta, S sconfitta.
        const char* name = x == RawValue::V ? "WIN" : x == RawValue::P ? "DRAW" : x == RawValue::S ? "LOSS" : "UNKNOWN";
        ++tested;
        if (v.value != name) {
            ++wrong;
            std::cerr << "vector " << v.n << ": expected " << v.value << ", adapter " << name << "\n";
        }
    }
    std::cout << "adapter on the vectors: " << tested << " tested, " << wrong << " wrong\n";
    CHECK(wrong == 0);
    if (maxp == 8) CHECK(tested == 318);

    // Precondition of 3.2: valore() outside copre() is an internal error, never a value.
    Position big;
    CHECK(parse_fen("W:W21,22,23,24,25,26:B1", big));
    CHECK(!r->covers(material_of(big), Player::W));
    bool threw = false;
    try {
        r->value(big);
    } catch (const std::logic_error&) {
        threw = true;
    }
    CHECK(threw);

    // End to end through `dama_verify cert --db kingsrow2`: a certificate whose
    // only record is a database leaf.
    std::filesystem::create_directories(work);
    auto write_cert = [&](const std::string& name, const std::string& root) {
        const std::string path = work + "/" + name + ".txt";
        std::ofstream f(path, std::ios::binary | std::ios::trunc);
        f << "CERTIFICATO 1\nnome " << name << "\nistanza dama\ntipo NON_PERDE\nobiettivo W\nradice " << root << "\nregole "
          << to_hex(rules_hash()) << "\ndatabase kingsrow2 " << raw->manifest().sha256_hex << "\nfoglia " << root << "\nfine\n";
        return path;
    };
    std::string out;
    // Vector 1: W:WK3:BK20, White to move, DRAW -> White does not lose.
    int rc = run_cert({"--richiesta", "NON_PERDE", "W", "W:WK3:BK20", "--db", "kingsrow2", dir, write_cert("k2draw", "W:WK3:BK20")}, out);
    std::cout << "cert (draw leaf): exit " << rc << "\n" << out;
    CHECK(rc == 0);
    CHECK(out.rfind("VALIDO\n", 0) == 0);
    CHECK(out.find("PREMESSA COERENZA kingsrow2 " + raw->manifest().sha256_hex + " obiettivo W") != std::string::npos);
    // Vector 3: W:W19:BK3, White to move, LOSS -> the leaf does not prove NON_PERDE W.
    rc = run_cert({"--richiesta", "NON_PERDE", "W", "W:W19:BK3", "--db", "kingsrow2", dir, write_cert("k2loss", "W:W19:BK3")}, out);
    std::cout << "cert (loss leaf): exit " << rc << "\n" << out;
    CHECK(rc == 1 && out.rfind("NON_VALIDO ", 0) == 0);
    // Unopenable directory: exit 2.
    rc = run_cert({"--richiesta", "NON_PERDE", "W", "W:WK3:BK20", "--db", "kingsrow2", "/nonexistent/egdb",
                   write_cert("k2none", "W:WK3:BK20")},
                  out);
    CHECK(rc == 2);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 3 && !(argc == 4 && std::string(argv[3]) == "db")) {
        std::cerr << "usage: verify_kingsrow2_adapter <egdb_raw/tests/data> <work dir> [db]\n";
        return 2;
    }
    try {
        if (argc == 3) {
            test_conversions(argv[1]);
        } else {
            const char* dir = std::getenv("DAMA_EGDB_DIR");
            if (dir == nullptr || *dir == '\0') {
                std::cout << "SKIPPED: DAMA_EGDB_DIR is not set\n";
                return 77;
            }
            test_database(argv[1], argv[2], dir);
        }
    } catch (const UsageError& e) {
        std::cerr << "usage error: " << e.message << "\n";
        return 1;
    } catch (const std::exception& e) {
        std::cerr << "exception: " << e.what() << "\n";
        return 1;
    }
    std::cout << (g_failures == 0 ? "ALL PASSED" : "FAILED") << "\n";
    return g_failures == 0 ? 0 : 1;
}
