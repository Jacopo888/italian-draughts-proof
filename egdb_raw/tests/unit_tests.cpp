// Unit tests of egdb_raw that need no database.
//   egdb_unit_tests <tests/data> <work directory for small synthetic files>
#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"
#include "fen.hpp"
#include "generated/tables.hpp"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>

using namespace egdb_raw;
using namespace egdb_raw::format;

namespace {

int g_checks = 0, g_failures = 0;
#define CHECK(cond)                                                                    \
    do {                                                                               \
        ++g_checks;                                                                    \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::cerr << __FILE__ << ":" << __LINE__ << ": CHECK failed: " #cond "\n"; \
        }                                                                              \
    } while (0)

template <class F>
bool throws_format(F f, const std::string& must_contain = "") {
    try {
        f();
    } catch (const FormatError& e) {
        if (must_contain.empty() || std::string(e.what()).find(must_contain) != std::string::npos) return true;
        std::cerr << "  FormatError without '" << must_contain << "': " << e.what() << "\n";
        return false;
    } catch (const std::exception& e) {
        std::cerr << "  unexpected exception: " << e.what() << "\n";
        return false;
    }
    return false;
}

std::vector<std::vector<std::string>> read_tsv(const std::string& path) {
    std::ifstream in(path);
    if (!in) {
        std::cerr << "cannot open " << path << "\n";
        std::exit(2);
    }
    std::vector<std::vector<std::string>> rows;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> f;
        std::stringstream ss(line);
        std::string x;
        while (std::getline(ss, x, '\t')) f.push_back(x);
        rows.push_back(f);
    }
    return rows;
}

Material parse_material(const std::string& s, Color* c = nullptr) {  // "bm,bk,wm,wk[,b|w]"
    Material m;
    char col = 'b';
    if (c) {
        std::sscanf(s.c_str(), "%d,%d,%d,%d,%c", &m.bm, &m.bk, &m.wm, &m.wk, &col);
        *c = col == 'b' ? Color::Black : Color::White;
    } else {
        std::sscanf(s.c_str(), "%d,%d,%d,%d", &m.bm, &m.bk, &m.wm, &m.wk);
    }
    return m;
}

// Random geometrically valid placement of a material (bits in egdb convention).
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

// ------------------------------------------------------------ conventions, FEN
void test_conventions(const std::string& data) {
    std::set<int> bits;
    for (int s = 1; s <= 32; ++s) {
        const int b = square_to_bit(s);
        CHECK(b >= 0 && b < 32);
        CHECK(bit_to_square(b) == s);
        bits.insert(b);
    }
    CHECK(bits.size() == 32);
    // FORMATO 3.1 examples: square 4 -> bit 0, square 3 -> bit 1, square 29 -> bit 31.
    CHECK(square_to_bit(4) == 0 && square_to_bit(3) == 1 && square_to_bit(1) == 3 && square_to_bit(29) == 31);

    // The 377 vectors: FEN -> bitboards equal Gilbert's, and back to the canonical FEN.
    int n = 0;
    for (const auto& r : read_tsv(data + "/vectors.tsv")) {
        Position p;
        std::string why;
        CHECK(fen::parse(r[2], p, &why));
        CHECK(p.black == std::stoul(r[6], nullptr, 16));
        CHECK(p.white == std::stoul(r[7], nullptr, 16));
        CHECK(p.kings == std::stoul(r[8], nullptr, 16));
        CHECK((p.to_move == Color::Black) == (r[4] == "B"));
        CHECK(fen::format(p) == r[1]);
        ++n;
    }
    CHECK(n == 377);

    // FEN parser: accepted and rejected forms (INTERFACCIA_CLI.md 1).
    Position p;
    CHECK(fen::parse("W:W:B", p));
    CHECK(fen::parse("  [FEN \"B:WK3,K2,K1,24:BK4.\"]  ", p) && fen::format(p) == "B:WK1,K2,K3,24:BK4");
    for (const char* bad : {"w:W5:B1", "W:B1:W5", "W:W 5:B1", "W:W05:B1", "W:W5,5:B1", "W:W5:B5", "W:W33:B1", "W:W1:B9",
                            "W:W9:B30", "W:W9:B1,", "W:Wk9:B1", "W:W9:B1..", "X:W9:B1", ""}) {
        CHECK(!fen::parse(bad, p));
    }
}

// ------------------------------------------------------------ tables
void test_tables() {
    // Tunstall catalog: 30 x 256; run lists sum to RUNLENGTH; virtual values 0..2 (FORMATO 5.4).
    for (int t = 0; t < tables::kNumCatalogs; ++t) {
        for (int c = 0; c < 256; ++c) {
            const std::uint32_t rl = run_length(static_cast<std::uint8_t>(t), static_cast<std::uint8_t>(c));
            CHECK(rl >= 1);
            std::size_t off = tables::kValueRunsOff[t][c];
            std::uint32_t tot = 0;
            while (tot < rl) {
                const std::uint32_t len = tables::kValueRuns[off + 1] | (tables::kValueRuns[off + 2] << 8);
                CHECK(len >= 1 && tables::kValueRuns[off] <= 2);
                if (len == 0) break;
                tot += len;
                off += 3;
            }
            CHECK(tot == rl);
            // virtual_value_in_code agrees with an expansion of the run list.
            std::vector<int> expanded;
            off = tables::kValueRunsOff[t][c];
            while (expanded.size() < rl) {
                const std::uint32_t len = tables::kValueRuns[off + 1] | (tables::kValueRuns[off + 2] << 8);
                for (std::uint32_t k = 0; k < len; ++k) expanded.push_back(tables::kValueRuns[off]);
                off += 3;
            }
            for (std::uint32_t r = 0; r < rl; r += 1 + rl / 7) {
                CHECK(virtual_value_in_code(static_cast<std::uint8_t>(t), static_cast<std::uint8_t>(c), r) == expanded[r]);
            }
        }
    }
    CHECK(tables::kRunLength[0][0] == 93 && tables::kRunLength[0][1] == 94);  // FORMATO 5.4
    CHECK(throws_format([] { run_length(30, 0); }));
    CHECK(throws_format([] { virtual_value_in_code(0, 0, 93); }));

    // vmap: 24 permutations among 256 bytes; virtual -> real (FORMATO 5.5).
    int perms = 0;
    for (int v = 0; v < 256; ++v) perms += vmap_is_permutation(static_cast<std::uint8_t>(v)) ? 1 : 0;
    CHECK(perms == 24);
    for (int v : {27, 30, 39, 45, 54, 57}) CHECK(vmap_is_permutation(static_cast<std::uint8_t>(v)));  // used in 2..8 pieces
    CHECK(virtual_to_real(27, 0) == 3 && virtual_to_real(27, 1) == 2 && virtual_to_real(27, 2) == 1);  // 27 = 3 + 4*2 + 16*1
    CHECK(throws_format([] { virtual_to_real(0, 0); }));

    // CRC table: 192 names = exactly the names made by the rule of FORMATO 2.1 for 2..10 pieces.
    std::set<std::string> table, rule;
    for (const auto& e : tables::kCrcTable) table.insert(e.name);
    for (int n = 2; n <= 10; ++n) {
        for (const std::string& p : file_prefixes(n)) {
            rule.insert(p + ".cpr1");
            rule.insert(p + ".idx1");
        }
    }
    CHECK(table.size() == 192);
    CHECK(table == rule);
    std::uint32_t c = 0;
    CHECK(expected_crc("db2.cpr1", c) && c == 0xa42afaaeu);
    CHECK(expected_crc("db10-5050.idx1", c) && c == 0x8d0fc3f2u);
    CHECK(!expected_crc("db11.cpr1", c));
    CHECK(file_prefixes(8).size() == 39 && file_prefixes(9).size() == 30 && file_prefixes(10).size() == 21);

    // CRC-32 and SHA-256 published vectors.
    CHECK(crc32("123456789", 9) == 0xcbf43926u);
    CHECK(crc32_update(crc32("1234", 4), "56789", 5) == 0xcbf43926u);
    CHECK(crc32(std::string(1000000, 'a').data(), 1000000) == 0xdc25bfbcu);  // published value for a million 'a'
    {
        // crc32_update (8 bytes at a time) against the byte-at-a-time definition written here:
        // every length 0..300 at every alignment 0..7, random contents and random starting CRCs,
        // and in pieces of random length.
        auto bytewise = [](std::uint32_t crc, const std::uint8_t* p, std::size_t n) {
            std::uint32_t c = ~crc;
            for (std::size_t i = 0; i < n; ++i) {
                c ^= p[i];
                for (int k = 0; k < 8; ++k) c = (c & 1u) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            }
            return ~c;
        };
        std::mt19937_64 r(17);
        std::vector<std::uint8_t> buf(400);
        int bad = 0;
        for (int round = 0; round < 20; ++round) {
            for (auto& b : buf) b = static_cast<std::uint8_t>(r());
            for (std::size_t off = 0; off < 8; ++off)
                for (std::size_t n = 0; n <= 300; ++n) {
                    const auto start = static_cast<std::uint32_t>(r());
                    bad += crc32_update(start, buf.data() + off, n) == bytewise(start, buf.data() + off, n) ? 0 : 1;
                }
            std::uint32_t whole = 0, pieces = 0;
            whole = crc32_update(0, buf.data(), buf.size());
            for (std::size_t i = 0; i < buf.size();) {
                const std::size_t n = std::min<std::size_t>(buf.size() - i, r() % 23);
                pieces = crc32_update(pieces, buf.data() + i, n);
                i += n;
            }
            bad += whole == pieces ? 0 : 1;
        }
        CHECK(bad == 0);
    }
    CHECK(sha256_hex("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    CHECK(sha256_hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    CHECK(sha256_hex("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
          "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    CHECK(sha256_hex(std::string(1000000, 'a')) == "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
}

// ------------------------------------------------------------ index function
void test_index_tables(const std::string& data) {
    // bicoef against an independent computation.
    for (int n = 0; n <= 32; ++n) {
        for (int k = 0; k <= 7; ++k) {
            unsigned long long c = 1;
            for (int i = 0; i < k; ++i) c = c * static_cast<unsigned long long>(n - i) / static_cast<unsigned long long>(i + 1);
            if (k > n) c = 0;
            CHECK(bicoef(n, k) == c);
        }
    }
    // slices.tsv (prototype): every normalised slice 2..10, file, size, subslices.
    std::map<int, std::uint64_t> per_n_positions, per_n_subslices;
    std::map<int, int> per_n_slices;
    int rows = 0;
    for (const auto& r : read_tsv(data + "/slices.tsv")) {
        const Material m{std::stoi(r[2]), std::stoi(r[3]), std::stoi(r[4]), std::stoi(r[5])};
        CHECK(slice_file_prefix(m) == r[1]);
        CHECK(slice_size(m) == std::stoull(r[6]));
        CHECK(num_subslices(m) == std::stoull(r[7]));
        const int n = std::stoi(r[0]);
        per_n_positions[n] += slice_size(m);
        per_n_subslices[n] += num_subslices(m);
        ++per_n_slices[n];
        ++rows;
    }
    CHECK(rows == 210);
    for (int n = 2; n <= 10; ++n) CHECK(static_cast<int>(normalized_slices(n).size()) == per_n_slices[n]);
    // FORMATO 2.3 table.
    const std::uint64_t positions[] = {2620, 98016, 3605970, 69725404, 1336069102, 15230104860ull, 159988100436ull,
                                       998874699888ull, 5356197564816ull};
    const std::uint64_t subs[] = {3, 6, 14, 22, 37, 38, 97, 479, 2504};
    for (int n = 2; n <= 10; ++n) {
        CHECK(per_n_positions[n] == positions[n - 2]);
        CHECK(per_n_subslices[n] == subs[n - 2]);
    }
}

// Enumerates every geometrically possible position of a material and checks
// that slice_index is a bijection onto [0, slice_size).
bool index_is_bijection(const Material& m) {
    const std::uint64_t size = slice_size(m);
    std::vector<bool> seen(size, false);
    std::uint64_t count = 0;
    bool ok = true;
    // choose `k` bits from `allowed` (ascending, starting at bit `from`)
    std::function<void(int, int, std::uint32_t, std::uint32_t, const std::function<void(std::uint32_t)>&)> choose;
    choose = [&](int k, int from, std::uint32_t allowed, std::uint32_t acc, const std::function<void(std::uint32_t)>& f) {
        if (k == 0) {
            f(acc);
            return;
        }
        for (int b = from; b < 32; ++b) {
            if ((allowed >> b) & 1u) choose(k - 1, b + 1, allowed, acc | (1u << b), f);
        }
    };
    choose(m.bm, 0, 0x0FFFFFFFu, 0, [&](std::uint32_t bm) {
        choose(m.wm, 0, 0xFFFFFFF0u & ~bm, 0, [&](std::uint32_t wm) {
            choose(m.bk, 0, ~(bm | wm), 0, [&](std::uint32_t bk) {
                choose(m.wk, 0, ~(bm | wm | bk), 0, [&](std::uint32_t wk) {
                    const std::uint64_t i = slice_index(Pieces{bm, bk, wm, wk});
                    ++count;
                    if (i >= size || seen[i]) {
                        ok = false;
                        return;
                    }
                    seen[i] = true;
                });
            });
        });
    });
    return ok && count == size;
}

void test_index_bijection() {
    const Material slices[] = {{1, 0, 1, 0}, {2, 0, 1, 0}, {1, 1, 1, 0}, {1, 1, 1, 1}, {3, 0, 2, 0}, {0, 2, 0, 1},
                               {5, 0, 0, 0}, {2, 0, 1, 1}, {4, 0, 1, 0}, {0, 3, 0, 2}, {3, 0, 3, 0}, {1, 2, 2, 0},
                               {5, 0, 1, 0}, {0, 0, 4, 0}, {2, 1, 2, 1}};
    std::uint64_t total = 0;
    for (const Material& m : slices) {
        const bool ok = index_is_bijection(m);
        CHECK(ok);
        total += slice_size(m);
        std::cout << "  index bijection " << m.bm << m.bk << m.wm << m.wk << " (" << slice_size(m) << " positions): "
                  << (ok ? "ok" : "FAILED") << "\n";
    }
    std::cout << "  " << total << " positions enumerated\n";
    // The vectors: index and subslice of all 377 positions (2..10 pieces) equal the prototype's columns.
}

void test_vectors_index(const std::string& data) {
    int n = 0, n910 = 0;
    for (const auto& r : read_tsv(data + "/vectors.tsv")) {
        Position p;
        CHECK(fen::parse(r[2], p));
        const Normalized nz = normalize(split(p), p.to_move);
        Color c;
        const Material m = parse_material(r[9], &c);
        CHECK(nz.material == m);
        CHECK(nz.to_move == c);
        CHECK(slice_file_prefix(nz.material) == r[10]);
        const std::uint64_t i = slice_index(nz.pieces);
        CHECK(i / kSubslice == std::stoull(r[11]));
        CHECK(i % kSubslice == std::stoull(r[12]));
        ++n;
        if (std::stoi(r[3]) >= 9) ++n910;
    }
    CHECK(n == 377);
    CHECK(n910 == 59);
}

// ------------------------------------------------------------ normalisation
void test_normalisation() {
    std::mt19937_64 rng(7);
    for (int i = 0; i < 100000; ++i) {
        const std::uint32_t x = static_cast<std::uint32_t>(rng());
        CHECK(rev32(rev32(x)) == x);
        CHECK(std::popcount(rev32(x)) == std::popcount(x));
    }
    CHECK(rev32(1u) == 0x80000000u && rev32(0x0000000Fu) == 0xF0000000u);
    // rev32 maps square s to square 33 - s (180 degree rotation).
    for (int s = 1; s <= 32; ++s) CHECK(rev32(1u << square_to_bit(s)) == 1u << square_to_bit(33 - s));

    std::vector<Material> all;
    for (int bm = 0; bm <= 5; ++bm)
        for (int bk = 0; bk + bm <= 5; ++bk)
            for (int wm = 0; wm <= 5; ++wm)
                for (int wk = 0; wk + wm <= 5; ++wk)
                    if (bm + bk >= 1 && wm + wk >= 1) all.push_back(Material{bm, bk, wm, wk});
    for (int i = 0; i < 200000; ++i) {
        const Material m = all[rng() % all.size()];
        const Color c = (rng() & 1) ? Color::White : Color::Black;
        const Position p = random_position(rng, m, c);
        const Normalized a = normalize(split(p), c);
        // Result is in normalised form and a second application changes nothing.
        CHECK(!needs_reversal(a.material, a.to_move));
        const Normalized again = normalize(a.pieces, a.to_move);
        CHECK(!again.reversed && again.pieces.bm == a.pieces.bm && again.pieces.wk == a.pieces.wk);
        // T(p) (colour swap + rotation) with the other side to move normalises to the same thing.
        Position t;
        t.black = rev32(p.white);
        t.white = rev32(p.black);
        t.kings = rev32(p.kings);
        t.to_move = c == Color::Black ? Color::White : Color::Black;
        CHECK(is_valid(t));
        const Normalized b = normalize(split(t), t.to_move);
        CHECK(a.material == b.material && a.to_move == b.to_move);
        CHECK(a.pieces.bm == b.pieces.bm && a.pieces.bk == b.pieces.bk && a.pieces.wm == b.pieces.wm && a.pieces.wk == b.pieces.wk);
        CHECK(slice_index(a.pieces) == slice_index(b.pieces));
        // Material-only normalisation agrees.
        Color nc;
        CHECK(normalized_material(m, c, &nc) == a.material && nc == a.to_move);
        // The normalised slice is one of the database slices.
        const int n = m.bm + m.bk + m.wm + m.wk;
        const auto sl = normalized_slices(n);
        CHECK(std::find(sl.begin(), sl.end(), a.material) != sl.end());
        // Symmetric slices are always normalised to Black to move (FORMATO 3.3).
        if (a.material.bm == a.material.wm && a.material.bk == a.material.wk) CHECK(a.to_move == Color::Black);
    }
    // Invalid positions are rejected.
    CHECK(!is_valid(Position{1u, 1u, 0u, Color::Black}));
    CHECK(!is_valid(Position{0u, 1u << 4, 1u, Color::Black}));
    CHECK(!is_valid(Position{1u << 28, 1u << 10, 0u, Color::Black}));  // black man on square 29
    CHECK(!is_valid(Position{1u << 10, 1u << 2, 0u, Color::Black}));  // white man on square 2
    CHECK(is_valid(Position{1u << 28, 1u << 2, (1u << 28) | (1u << 2), Color::White}));  // kings there are fine
}

// ------------------------------------------------------------ .idx1 parser
void test_idx1() {
    // Valid: the real first lines of db2.idx1 (FORMATO 0.1) with CR LF, and with LF.
    const std::string db2 = "BASE0,1,0,1,0,b:0/0,13,39\r\nBASE0,1,1,0,0,b:0/160,24,45\r\nBASE0,1,1,0,0,w:0/235,28,27\r\n";
    auto e = parse_idx1(db2, "t");
    CHECK(e.size() == 3);
    CHECK(e[1].material == (Material{0, 1, 1, 0}) && e[1].color == Color::Black && e[1].startbyte == 160 &&
          e[1].catalog[0] == 24 && e[1].vmap[0] == 45 && e[1].indices == std::vector<std::uint32_t>{0});
    CHECK(e[2].color == Color::White && e[2].line == 3);
    std::string lf = db2;
    lf.erase(std::remove(lf.begin(), lf.end(), '\r'), lf.end());
    CHECK(parse_idx1(lf, "t").size() == 3);
    // Continuation lines and single values; a slice with several subslices (5,0,2,1: 3 subslices? check below).
    e = parse_idx1("BASE3,0,2,0,0,b:5/17,7,39\r\n100,3,57\r\n2000,29,27\r\nBASE3,0,2,0,0,w:+\r\nBASE2,0,2,0,0,b:-\r\n"
                   "BASE2,0,1,0,0,w:=\r\nBASE2,0,1,0,0,b:.\r\n",
                   "t");
    CHECK(e.size() == 5);
    CHECK(e[0].first_block == 5 && e[0].indices == (std::vector<std::uint32_t>{0, 100, 2000}) &&
          e[0].catalog == (std::vector<std::uint8_t>{7, 3, 29}) && e[0].vmap == (std::vector<std::uint8_t>{39, 57, 27}));
    CHECK(e[1].single == 1 && e[2].single == 2 && e[3].single == 3 && e[4].single == 0);
    const Material big{1, 3, 1, 3};  // db8-1313: 5 subslices (slices.tsv)
    CHECK(num_subslices(big) == 5);
    CHECK(parse_idx1("BASE1,3,1,3,4,b:0/0,0,27\n", "t").at(0).subslice == 4);
    CHECK(throws_format([] { parse_idx1("BASE1,3,1,3,5,b:+\n", "t"); }, "subslice"));
    const std::string changing = "BASE3,0,2,0,0,b:0/0,0,27\n1000,0,27\nBASE1,0,1,0,0,b:+\n"
                                 "BASE2,0,1,0,0,b:0/0,0,27\n";
    CHECK(parse_idx1(changing + "1000,0,27\n", "t").back().indices.size() == 2);
    CHECK(throws_format([&] { parse_idx1(changing + "10000,0,27\n", "t"); }, "subslice size"));
    CHECK(parse_idx1("BASE1,0,1,0,0,b:4294967295/0,0,27\n", "t").front().first_block == 4294967295ull);
    CHECK(throws_format([] { parse_idx1("BASE1,0,1,0,0,b:4294967296/0,0,27\n", "t"); }, "out of range"));
    CHECK(throws_format([] { parse_idx1("BASE1,0,1,0,0,b:" + std::string(4096, '9') + "/0,0,27\n", "t"); }, "too long"));
    CHECK(throws_format([] { parse_idx1("BASE1,0,1,0,0,b:" + std::string(4096, '0') + "/0,0,27\n", "t"); }, "leading zero"));

    const std::pair<const char*, const char*> bad[] = {
        {"", "empty"},
        {"BASE1,0,1,0,0,b:0/0,0,27", "end of line"},               // no final EOL
        {"BASE1,0,1,0,0,x:0/0,0,27\n", "colour"},
        {"BASE1,0,1,0,0,B:0/0,0,27\n", "colour"},
        {"BASE01,0,1,0,0,b:0/0,0,27\n", "leading zero"},            // fscanf %i would read octal
        {"BASE1,0,1,0,1,b:0/0,0,27\n", "subslice"},                 // 1 subslice only
        {"BASE1,0,1,0,0,b:0/4096,0,27\n", "startbyte"},
        {"BASE1,0,1,0,0,b:0/0,30,27\n", "catalog"},
        {"BASE1,0,1,0,0,b:0/0,0,28\n", "permutation"},
        {"BASE1,0,1,0,0,b:0/0,0,27\n0,1,27\n", "increasing"},
        {"BASE1,0,1,0,0,b:0/0,0,27\n500,1,27\n400,1,27\n", "increasing"},
        {"BASE1,0,1,0,0,b:0/0,0,27\n760,1,27\n", "subslice size"},   // slice 1010 has 760 positions
        {"BASE1,0,1,0,0,b:+\n5,1,27\n", "BASE"},                    // continuation after a single value
        {"BASE1,0,1,0,0,b:*\n", "single value"},
        {"BASE1,0,1,0,0,b: 0/0,0,27\n", "single value"},             // no space after ':' (fgetc)
        {" BASE1,0,1,0,0,b:+\n", "BASE"},
        {"BASE1,0,1,0,0,b:+\n\n", "BASE"},                          // empty line
        {"#c\nBASE1,0,1,0,0,b:+\n", "BASE"},
        {"BASE1,0,1,0,0,b:+ \n", "end of line"},
        {"BASE1,0,1,0,0,b:+\rX", "end of line"},
        {"BASE0,1,1,0,0,b:+\n", ""},                                 // fine: 1 v 1
        {"BASE0,1,2,0,0,b:+\n", "normalised"},                      // white has more pieces
        {"BASE1,0,1,0,0,w:+\n", "normalised"},                      // symmetric slice stored for White
        {"BASE6,0,1,0,0,b:+\n", "out of range"},
        {"BASE0,0,1,0,0,b:+\n", "1..5"},
        {"BASE1,0,1,0,0,b:0/0,0,27,\n", "end of line"},
        {"BASE1,0,1,0,0,b:0/0,0\n", "','"},
        {"BASE1,0,1,0,0,b:-1/0,0,27\n", "end of line"},             // '-' then garbage
        {"BASE1,0,1,0,0,b:0/0,0,256\n", "out of range"},
        {"BASE1,0,1,0,0,b:99999999999999/0,0,27\n", "too long"},
    };
    for (const auto& [text, what] : bad) {
        if (std::string(what).empty()) {
            CHECK(parse_idx1(text, "t").size() == 1);
            continue;
        }
        const bool ok = throws_format([&] { parse_idx1(text, "t"); }, what);
        if (!ok) std::cerr << "  input was: " << text << "\n";
        CHECK(ok);
    }
}

// ------------------------------------------------------------ decoder, synthetic streams
// Run list of every code of a catalog.
std::vector<std::vector<std::pair<int, std::uint32_t>>> codes_of(int t) {
    std::vector<std::vector<std::pair<int, std::uint32_t>>> out(256);
    for (int c = 0; c < 256; ++c) {
        std::size_t off = tables::kValueRunsOff[t][c];
        std::uint32_t tot = 0;
        while (tot < tables::kRunLength[t][c]) {
            const std::uint32_t len = tables::kValueRuns[off + 1] | (tables::kValueRuns[off + 2] << 8);
            out[c].push_back({tables::kValueRuns[off], len});
            tot += len;
            off += 3;
        }
    }
    return out;
}

// Greedy Tunstall-like encoder written for the tests (not Gilbert's): at each
// position the longest code whose run list matches the sequence; positions past
// the end of the sequence match anything (end-of-slice padding).
struct Encoded {
    std::vector<std::uint8_t> bytes;  // codes only
    std::vector<std::uint32_t> first_index;  // per block of the stream
    std::vector<std::uint8_t> catalogs;
    std::vector<std::uint8_t> vmaps;
    std::vector<int> real;  // expected real value of every position
};

Encoded encode(const std::vector<int>& seq, std::size_t startbyte, std::mt19937_64& rng) {
    static std::vector<std::vector<std::vector<std::pair<int, std::uint32_t>>>> all;
    if (all.empty())
        for (int t = 0; t < 30; ++t) all.push_back(codes_of(t));
    const std::uint8_t vmaps[] = {27, 30, 39, 45, 54, 57, 228};
    Encoded e;
    e.real.resize(seq.size());
    std::size_t pos = 0, byte = startbyte;
    int t = 0;
    std::uint8_t vm = 0;
    while (pos < seq.size()) {
        if (e.catalogs.empty() || byte % kBlock == 0) {
            t = static_cast<int>(rng() % 30);
            vm = vmaps[rng() % 7];
            e.first_index.push_back(static_cast<std::uint32_t>(pos));
            e.catalogs.push_back(static_cast<std::uint8_t>(t));
            e.vmaps.push_back(vm);
        }
        int best = -1;
        std::uint32_t best_len = 0;
        for (int c = 0; c < 256; ++c) {
            std::size_t p = pos;
            bool ok = true;
            for (auto [v, len] : all[t][c]) {
                for (std::uint32_t k = 0; k < len && p < seq.size(); ++k, ++p) {
                    if (seq[p] != v) {
                        ok = false;
                        break;
                    }
                }
                if (!ok) break;
            }
            if (ok && tables::kRunLength[t][c] > best_len) {
                best = c;
                best_len = tables::kRunLength[t][c];
            }
        }
        if (best < 0) throw std::runtime_error("encoder: no code matches");
        for (std::size_t q = pos; q < pos + best_len && q < seq.size(); ++q) e.real[q] = virtual_to_real(vm, seq[q]);
        e.bytes.push_back(static_cast<std::uint8_t>(best));
        pos += best_len;
        ++byte;
    }
    return e;
}

std::vector<int> random_sequence(std::mt19937_64& rng, std::size_t n, bool short_runs = false) {
    std::vector<int> seq;
    const int long_runs[] = {1, 1, 2, 3, 5, 9, 40, 300}, few[] = {1, 1, 1, 1, 2, 2, 3, 4};
    const int* runs = short_runs ? few : long_runs;
    while (seq.size() < n) {
        const int v = static_cast<int>(rng() % 3);
        const int r = runs[rng() % 8];
        for (int k = 0; k < r; ++k) seq.push_back(v);
    }
    seq.resize(n);
    return seq;
}

void test_decoder() {
    std::mt19937_64 rng(11);
    const std::vector<int> seq = random_sequence(rng, 300000);
    const Encoded e = encode(seq, 1234, rng);
    // Lay the codes out as a file whose stream starts at 1234; decode every position.
    std::vector<std::uint8_t> file(1234 + e.bytes.size(), 0xAB);
    std::copy(e.bytes.begin(), e.bytes.end(), file.begin() + 1234);
    std::size_t bad = 0;
    for (std::size_t i = 0; i < seq.size(); ++i) {
        const std::size_t k = static_cast<std::size_t>(std::upper_bound(e.first_index.begin(), e.first_index.end(), i) -
                                                       e.first_index.begin()) - 1;
        const std::size_t block = k == 0 ? 0 : (1234 / kBlock) + k;
        const std::size_t begin = k == 0 ? 1234 : 0;
        const std::size_t end = std::min(kBlock, file.size() - block * kBlock);
        const int v = decode_in_block(file.data() + block * kBlock, begin, end, e.catalogs[k], e.first_index[k], i);
        if (virtual_to_real(e.vmaps[k], v) != e.real[i]) ++bad;
    }
    CHECK(bad == 0);
    CHECK(e.catalogs.size() >= 3);
    // Codes ending before the index: FormatError, not a value.
    CHECK(throws_format([&] { decode_in_block(file.data(), 1234, 1240, e.catalogs[0], 0, 59999); }, "corrupt"));
}

// ------------------------------------------------------------ synthetic database
struct SynthFile {
    std::string idx;
    std::vector<std::uint8_t> cpr;
};

void write_file(const std::string& path, const std::string& bytes) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}

// Writes db2..db7: every slice single-valued, except 1,0,1,0 (db2), 2,0,1,0 both
// colours (db3, two consecutive streams) and 2,0,2,0 (db4), encoded with the
// test encoder. Returns the expected real value of each (slice, colour) position.
std::map<std::pair<int, int>, std::vector<int>> write_synthetic(const std::string& dir, std::mt19937_64& rng,
                                                                const std::function<void(std::map<int, SynthFile>&)>& mutate = {}) {
    std::filesystem::remove_all(dir);
    std::filesystem::create_directories(dir);
    std::map<int, SynthFile> files;
    std::map<std::pair<int, int>, std::vector<int>> expected;  // (slice code, colour) -> real values
    auto code = [](const Material& m) { return ((m.bm * 6 + m.bk) * 6 + m.wm) * 6 + m.wk; };
    const char singles[] = {'+', '-', '=', '.'};
    for (int n = 2; n <= 7; ++n) {
        SynthFile& f = files[n];
        for (const Material& m : normalized_slices(n)) {
            const bool sym = m.bm == m.wm && m.bk == m.wk;
            for (int col = 0; col < (sym ? 1 : 2); ++col) {
                const bool data = m == Material{2, 0, 2, 0} || m == Material{1, 0, 1, 0} || m == Material{2, 0, 1, 0};
                for (std::uint64_t sub = 0; sub < num_subslices(m); ++sub) {
                    std::string head = "BASE" + std::to_string(m.bm) + "," + std::to_string(m.bk) + "," + std::to_string(m.wm) +
                                       "," + std::to_string(m.wk) + "," + std::to_string(sub) + "," + (col ? "w" : "b") + ":";
                    if (!data) {
                        f.idx += head + singles[(code(m) + col + sub) % 4] + "\r\n";
                        continue;
                    }
                    const std::size_t start = f.cpr.size();
                    const std::vector<int> seq = random_sequence(rng, slice_size(m), true);
                    const Encoded e = encode(seq, start % kBlock, rng);
                    f.idx += head + std::to_string(start / kBlock) + "/" + std::to_string(start % kBlock) + "," +
                             std::to_string(e.catalogs[0]) + "," + std::to_string(e.vmaps[0]) + "\r\n";
                    for (std::size_t k = 1; k < e.catalogs.size(); ++k) {
                        f.idx += std::to_string(e.first_index[k]) + "," + std::to_string(e.catalogs[k]) + "," +
                                 std::to_string(e.vmaps[k]) + "\r\n";
                    }
                    f.cpr.insert(f.cpr.end(), e.bytes.begin(), e.bytes.end());
                    expected[{code(m), col}] = e.real;
                }
            }
        }
    }
    if (mutate) mutate(files);
    for (auto& [n, f] : files) {
        write_file(dir + "/db" + std::to_string(n) + ".idx1", f.idx);
        write_file(dir + "/db" + std::to_string(n) + ".cpr1", std::string(f.cpr.begin(), f.cpr.end()));
    }
    return expected;
}

void test_synthetic_database(const std::string& work) {
    std::mt19937_64 rng(5);
    const std::string dir = work + "/synth";
    const auto expected = write_synthetic(dir, rng);
    std::unique_ptr<Database> db = Database::open(dir);
    CHECK(db->max_pieces_loaded() == 7);
    CHECK(db->manifest().files.size() == 12);
    CHECK(db->manifest().sha256_hex.size() == 64);
    for (const auto& f : db->manifest().files) {
        if (f.name == "db3.cpr1" || f.name == "db4.cpr1") std::cout << "  " << f.name << ": " << f.size << " bytes\n";
    }

    // Every position of the encoded slices, both sides to move and the colour-swapped twins.
    std::size_t bad = 0, n = 0;
    for (const Material m : {Material{2, 0, 2, 0}, Material{1, 0, 1, 0}, Material{2, 0, 1, 0}, Material{1, 0, 2, 0}}) {
        const int code = ((m.bm * 6 + m.bk) * 6 + m.wm) * 6 + m.wk;
        for (int i = 0; i < 20000; ++i) {
            const Color c = (rng() & 1) ? Color::White : Color::Black;
            const Position p = random_position(rng, m, c);
            const Normalized nz = normalize(split(p), c);
            const int col = nz.to_move == Color::White ? 1 : 0;
            const Result r = db->lookup(p);
            const int ncode = ((nz.material.bm * 6 + nz.material.bk) * 6 + nz.material.wm) * 6 + nz.material.wk;
            (void)code;
            const auto it = expected.find({ncode, col});
            if (it == expected.end()) {
                ++bad;
            } else {
                const int v = it->second[slice_index(nz.pieces)];
                const Result want = v == 1 ? Result::Win : v == 2 ? Result::Loss : v == 3 ? Result::Draw : Result::Unknown;
                bad += r == want ? 0 : 1;
            }
            ++n;
        }
    }
    CHECK(bad == 0);
    std::cout << "  synthetic database: " << n << " lookups, " << bad << " wrong\n";

    // Early returns and coverage (FORMATO 3.2, 6, 8).
    CHECK(db->lookup(Position{0, 1u << 20, 0, Color::Black}) == Result::Loss);
    CHECK(db->lookup(Position{0, 1u << 20, 0, Color::White}) == Result::Win);
    CHECK(db->lookup(Position{1u << 5, 0, 0, Color::White}) == Result::Loss);
    CHECK(db->lookup(Position{1u << 5, 0, 0, Color::Black}) == Result::Win);
    CHECK(db->lookup(Position{0, 0, 0, Color::Black}) == Result::Loss);
    CHECK(db->coverage(Material{3, 0, 3, 0}, Color::White) == Coverage::Stored);  // reversed onto black
    CHECK(db->coverage(Material{4, 0, 4, 0}, Color::Black) == Coverage::NotCovered);  // 8 pieces: not loaded
    CHECK(db->coverage(Material{6, 0, 1, 0}, Color::Black) == Coverage::NotCovered);
    CHECK(db->coverage(Material{0, 0, 1, 0}, Color::Black) == Coverage::NoPieces);
    {
        std::mt19937_64 r2(3);
        CHECK(db->lookup(random_position(r2, Material{4, 0, 4, 0}, Color::White)) == Result::NotCovered);
        CHECK(db->lookup(random_position(r2, Material{6, 0, 1, 0}, Color::White)) == Result::NotCovered);
    }
    bool threw = false;
    try {
        db->lookup(Position{1u << 28, 1u << 10, 0, Color::Black});
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);

    // Single-value lines: db3 slice 0,2,0,1 (code 13?) -> whatever singles[] gave; check against the text.
    const Material m3{0, 2, 0, 1};
    const int c3 = ((m3.bm * 6 + m3.bk) * 6 + m3.wm) * 6 + m3.wk;
    const Result want3[] = {Result::Win, Result::Loss, Result::Draw, Result::Unknown};
    CHECK(db->lookup(random_position(rng, m3, Color::Black)) == want3[c3 % 4]);

    // Verification passes: decode OK, CRC fails (these are not the real files).
    const DecodeReport d = db->verify_decode();
    for (const auto& e : d.errors) std::cerr << "  " << e << "\n";
    CHECK(d.ok());
    CHECK(d.compressed_subdbs == 4);
    std::uint64_t stored_positions = 0;
    for (int k = 2; k <= 7; ++k) {
        for (const Material& m : normalized_slices(k)) stored_positions += slice_size(m) * ((m.bm == m.wm && m.bk == m.wk) ? 1 : 2);
    }
    CHECK(d.positions == stored_positions);
    std::cout << "  synthetic verify_decode: " << d.compressed_subdbs << " streams, padding in " << d.padded_subdbs
              << " (max " << d.max_padding << ")\n";
    CHECK(!db->verify_crc().ok);

    // A corrupted code byte is found by verify_decode.
    {
        std::mt19937_64 r3(5);
        write_synthetic(dir, r3, [](std::map<int, SynthFile>& f) { f[4].cpr.erase(f[4].cpr.begin() + static_cast<std::ptrdiff_t>(f[4].cpr.size() / 2)); });
        std::unique_ptr<Database> db2 = Database::open(dir);
        CHECK(!db2->verify_decode().ok());
    }
    // Malformed directories are rejected at open.
    auto open_fails = [&](const std::function<void(std::map<int, SynthFile>&)>& mutate, const std::string& what) {
        std::mt19937_64 r4(5);
        write_synthetic(dir, r4, mutate);
        const bool ok = throws_format([&] { Database::open(dir); }, what);
        if (!ok) std::cerr << "  expected open() to fail with '" << what << "'\n";
        return ok;
    };
    CHECK(open_fails([](auto& f) { f[4].cpr.resize(f[4].cpr.size() - 4096); }, "beyond the end"));        // truncated
    CHECK(open_fails([](auto& f) { f[4].cpr.resize(f[4].cpr.size() + 4096, 0); }, "last stream"));     // extra block
    CHECK(open_fails([](auto& f) { f[5].idx.erase(0, f[5].idx.find('\n', f[5].idx.find('\n') + 1) + 1); },
                     "no BASE line"));                                                                   // both colours of a slice
    CHECK(open_fails([](auto& f) { f[5].idx += "BASE4,0,1,0,0,b:+\r\n"; }, "second line"));             // duplicate
    CHECK(open_fails([](auto& f) { f[5].idx += "BASE3,0,1,0,0,b:+\r\n"; }, "does not belong"));       // 4 pieces in db5
    CHECK(open_fails([](auto& f) { f[2].idx.replace(f[2].idx.find("BASE1,0,1,0,0,b:0/0,") + 16, 3, "0/7"); }, "0/0"));
    {
        // Second stream of db3 starting one byte late: open() cannot see it (same block),
        // verify_decode() must.
        std::mt19937_64 r7(5);
        write_synthetic(dir, r7, [](std::map<int, SynthFile>& f) {
            const std::size_t p = f[3].idx.find("BASE2,0,1,0,0,w:");
            const std::size_t slash = f[3].idx.find('/', p), comma = f[3].idx.find(',', slash);
            const int sb = std::stoi(f[3].idx.substr(slash + 1, comma - slash - 1));
            f[3].idx.replace(slash + 1, comma - slash - 1, std::to_string(sb + 1));
        });
        std::unique_ptr<Database> db3 = Database::open(dir);
        CHECK(!db3->verify_decode().ok());
    }
    {
        // A slice stored only for black: NOT_STORED for white (FORMATO 6).
        std::mt19937_64 r8(5);
        write_synthetic(dir, r8, [](std::map<int, SynthFile>& f) {
            const std::size_t p = f[3].idx.find("BASE0,2,0,1,0,w:");
            f[3].idx.erase(p, f[3].idx.find('\n', p) + 1 - p);
        });
        std::unique_ptr<Database> db4 = Database::open(dir);
        CHECK(db4->coverage(Material{0, 2, 0, 1}, Color::White) == Coverage::NotStored);
        CHECK(db4->coverage(Material{0, 1, 0, 2}, Color::Black) == Coverage::NotStored);  // reversed onto 0,2,0,1 white
        CHECK(db4->coverage(Material{0, 2, 0, 1}, Color::Black) == Coverage::Stored);
        std::mt19937_64 r9(1);
        CHECK(db4->lookup(random_position(r9, Material{0, 2, 0, 1}, Color::White)) == Result::NotStored);
        CHECK(db4->lookup(random_position(r9, Material{0, 1, 0, 2}, Color::Black)) == Result::NotStored);
    }
    {
        std::mt19937_64 r5(5);
        write_synthetic(dir, r5);
        std::filesystem::remove(dir + "/db6.cpr1");
        CHECK(throws_format([&] { Database::open(dir); }, "only one"));
        std::filesystem::remove(dir + "/db6.idx1");
        CHECK(throws_format([&] { Database::open(dir); }, "missing"));
    }
    {
        // An 8-piece file present while the others of 8 pieces are not.
        std::mt19937_64 r6(5);
        write_synthetic(dir, r6);
        write_file(dir + "/db8-4040.cpr1", "");
        write_file(dir + "/db8-4040.idx1", "BASE4,0,4,0,0,b:+\r\n");
        CHECK(throws_format([&] { Database::open(dir); }, "missing"));
        CHECK(Database::open(dir, 7)->max_pieces_loaded() == 7);  // ignored when max_pieces = 7
    }
    std::filesystem::remove_all(dir);
}

// ------------------------------------------------------------ Loading::OnFirstUse
// The lazy mode against the eager one on the synthetic database: the same
// answers everywhere; every malformed directory refused by an eager open() is
// refused by the lazy one too -- at open() for the file set, otherwise by the
// first call that needs the bad file, with exactly the message of the eager
// open(), every time, and by load_all(); calls that need only good files are
// unaffected; many threads racing on first use agree with one thread.
using Outcome = int;  // 0..5 Result, 6 invalid_argument, 7 FormatError(+message kept aside), 8 other
Outcome outcome(const std::function<Result()>& f, std::string* message = nullptr) {
    try {
        return static_cast<int>(f());
    } catch (const std::invalid_argument&) {
        return 6;
    } catch (const FormatError& e) {
        if (message) *message = e.what();
        return 7;
    } catch (const std::exception& e) {
        if (message) *message = e.what();
        return 8;
    }
}

// A material of n pieces (2..7) stored in db<n> of the synthetic database.
Material material_in_file(int n) {
    const Material ms[] = {{1, 0, 1, 0}, {2, 0, 1, 0}, {2, 0, 2, 0}, {3, 0, 2, 0}, {3, 0, 3, 0}, {4, 0, 3, 0}};
    return ms[n - 2];
}

void test_on_first_use(const std::string& work) {
    const std::string dir = work + "/synth_lazy";
    std::mt19937_64 rng(23);
    // Positions over every material up to 8 pieces (8: not covered), both orientations, some invalid.
    std::vector<Position> ps;
    for (int pieces = 2; pieces <= 8; ++pieces)
        for (int nb = 0; nb <= pieces; ++nb)
            for (int bk = 0; bk <= nb; ++bk)
                for (int wk = 0; wk <= pieces - nb; ++wk) {
                    const Material m{nb - bk, bk, pieces - nb - wk, wk};
                    if (m.bm > 7 || m.wm > 7 || m.bm + m.wm > 24) continue;
                    for (int i = 0; i < 40; ++i) ps.push_back(random_position(rng, m, (rng() & 1) ? Color::White : Color::Black));
                }
    for (int i = 0; i < 200; ++i) ps.push_back(Position{static_cast<std::uint32_t>(rng()), static_cast<std::uint32_t>(rng()), 0, Color::Black});
    std::cout << "  " << ps.size() << " positions per comparison\n";

    {
        std::mt19937_64 r(5);
        write_synthetic(dir, r);
        const auto eager = Database::open(dir);
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        CHECK(lazy->manifest().text == eager->manifest().text);
        CHECK(lazy->manifest().sha256_hex == eager->manifest().sha256_hex);
        CHECK(lazy->max_pieces_loaded() == eager->max_pieces_loaded());
        // Coverage first (a coverage call is also a first use), then every position.
        int bad = 0;
        for (int bm = 0; bm <= 7; ++bm)
            for (int bk = 0; bk <= 7; ++bk)
                for (int wm = 0; wm <= 7; ++wm)
                    for (int wk = 0; wk <= 7; ++wk)
                        for (Color c : {Color::Black, Color::White}) bad += lazy->coverage({bm, bk, wm, wk}, c) == eager->coverage({bm, bk, wm, wk}, c) ? 0 : 1;
        CHECK(bad == 0);
        const auto lazy2 = Database::open(dir, 10, Database::Loading::OnFirstUse);  // positions first, on a fresh one
        std::vector<Outcome> want;
        for (const Position& p : ps) {
            want.push_back(outcome([&] { return eager->lookup(p); }));
            bad += outcome([&] { return lazy2->lookup(p); }) == want.back() ? 0 : 1;
            bad += outcome([&] { return lazy->lookup(p); }) == want.back() ? 0 : 1;
        }
        CHECK(bad == 0);
        // Many threads racing on the first use of the same files.
        for (int round = 0; round < 5; ++round) {
            const auto fresh = Database::open(dir, 10, Database::Loading::OnFirstUse);
            std::vector<int> diffs(16, 0);
            std::vector<std::thread> th;
            for (int t = 0; t < 16; ++t) {
                th.emplace_back([&, t] {
                    if (t == 0) fresh->load_all();  // bulk publication racing individual first uses
                    for (std::size_t i = 0; i < ps.size(); ++i) {
                        const std::size_t j = (i + static_cast<std::size_t>(t) * (round % 2)) % ps.size();
                        if (outcome([&] { return fresh->lookup(ps[j]); }) != want[j]) ++diffs[static_cast<std::size_t>(t)];
                    }
                });
            }
            for (auto& x : th) x.join();
            for (int d : diffs) bad += d;
        }
        CHECK(bad == 0);
        // Verifications, FastReader: the same reports and answers.
        const auto lazy3 = Database::open(dir, 10, Database::Loading::OnFirstUse);
        const DecodeReport a = eager->verify_decode(), b = lazy3->verify_decode();
        CHECK(a.errors == b.errors && a.positions == b.positions && a.codes == b.codes &&
              a.compressed_subdbs == b.compressed_subdbs && a.single_value_subdbs == b.single_value_subdbs &&
              a.padded_subdbs == b.padded_subdbs && a.max_padding == b.max_padding);
        const auto lazy4 = Database::open(dir, 10, Database::Loading::OnFirstUse);
        const CrcReport ca = eager->verify_crc(), cb = lazy4->verify_crc();
        CHECK(ca.ok == cb.ok && ca.files.size() == cb.files.size());
        for (std::size_t i = 0; i < ca.files.size() && i < cb.files.size(); ++i) {
            CHECK(ca.files[i].name == cb.files[i].name && ca.files[i].actual == cb.files[i].actual && ca.files[i].ok == cb.files[i].ok);
        }
        const auto lazy5 = Database::open(dir, 10, Database::Loading::OnFirstUse);
        FastReader fe(*eager, 5, 2), fl(*lazy5, 5, 2);
        for (const Position& p : ps) {
            bad += outcome([&] { return fl.lookup(p); }) == outcome([&] { return fe.lookup(p); }) ? 0 : 1;
        }
        CHECK(bad == 0);
        std::cout << "  valid synthetic database: eager == on first use (coverage, lookups, 5 x 16 threads, verify_*, FastReader)\n";
    }

    // Malformed directories: (mutation, file it breaks, text the eager error contains).
    struct Bad {
        std::function<void(std::map<int, SynthFile>&)> mutate;
        int file;
        std::string what;
    };
    const std::vector<Bad> bads = {
        {[](auto& f) { f[4].cpr.resize(f[4].cpr.size() - 4096); }, 4, "beyond the end"},
        {[](auto& f) { f[4].cpr.resize(f[4].cpr.size() + 4096, 0); }, 4, "last stream"},
        {[](auto& f) { f[5].idx.erase(0, f[5].idx.find('\n', f[5].idx.find('\n') + 1) + 1); }, 5, "no BASE line"},
        {[](auto& f) { f[5].idx += "BASE4,0,1,0,0,b:+\r\n"; }, 5, "second line"},
        {[](auto& f) { f[5].idx += "BASE3,0,1,0,0,b:+\r\n"; }, 5, "does not belong"},
        {[](auto& f) { f[2].idx.replace(f[2].idx.find("BASE1,0,1,0,0,b:0/0,") + 16, 3, "0/7"); }, 2, "0/0"},
        {[](auto& f) { f[6].idx.resize(f[6].idx.size() - 3); }, 6, "expected"},                // truncated text
        {[](auto& f) { f[3].idx.insert(f[3].idx.find("BASE"), "x"); }, 3, "expected 'BASE'"},   // syntax
        {[](auto& f) { f[7].idx = ""; }, 7, "empty file"},
    };
    int n_bad = 0;
    for (const Bad& b : bads) {
        std::mt19937_64 r(5);
        write_synthetic(dir, r, b.mutate);
        std::string eager_msg;
        try {
            Database::open(dir);
        } catch (const FormatError& e) {
            eager_msg = e.what();
        }
        CHECK(!eager_msg.empty() && eager_msg.find(b.what) != std::string::npos);
        std::unique_ptr<Database> lazy;
        try {
            lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        } catch (const std::exception& e) {
            std::cerr << "  on first use: open() refused: " << e.what() << "\n";
        }
        CHECK(lazy != nullptr);
        if (!lazy) continue;
        std::mt19937_64 r2(9);
        const Material mb = material_in_file(b.file);
        for (int rep = 0; rep < 3; ++rep) {  // refused at the first use, and again at every later one
            std::string msg;
            CHECK(outcome([&] { return lazy->lookup(random_position(r2, mb, Color::Black)); }, &msg) == 7 && msg == eager_msg);
            msg.clear();
            CHECK(outcome([&] { return lazy->coverage(mb, Color::White) == Coverage::Stored ? Result::Win : Result::Loss; }, &msg) == 7 &&
                  msg == eager_msg);
        }
        // Another file: unaffected (same answer as on the valid database).
        const int other = b.file == 2 ? 3 : 2;
        std::mt19937_64 r3(5);
        write_synthetic(dir + "_ok", r3);
        const auto good = Database::open(dir + "_ok");
        for (int i = 0; i < 200; ++i) {
            const Position p = random_position(r2, material_in_file(other), (i & 1) ? Color::White : Color::Black);
            CHECK(outcome([&] { return lazy->lookup(p); }) == outcome([&] { return good->lookup(p); }));
        }
        // Races on the bad file: every thread is refused with the same message.
        const auto fresh = Database::open(dir, 10, Database::Loading::OnFirstUse);
        std::vector<int> wrong(8, 0);
        std::vector<std::thread> th;
        for (int t = 0; t < 8; ++t) {
            th.emplace_back([&, t] {
                std::mt19937_64 rt(static_cast<unsigned>(t));
                for (int i = 0; i < 50; ++i) {
                    std::string msg;
                    if (outcome([&] { return fresh->lookup(random_position(rt, mb, Color::Black)); }, &msg) != 7 || msg != eager_msg) {
                        ++wrong[static_cast<std::size_t>(t)];
                    }
                }
            });
        }
        for (auto& x : th) x.join();
        for (int w : wrong) CHECK(w == 0);
        // load_all() and the verifications throw what the eager open() threw.
        for (int k = 0; k < 3; ++k) {
            const auto l = Database::open(dir, 10, Database::Loading::OnFirstUse);
            std::string msg;
            try {
                if (k == 0) l->load_all();
                if (k == 1) l->verify_decode();
                if (k == 2) l->verify_crc();
            } catch (const FormatError& e) {
                msg = e.what();
            }
            CHECK(msg == eager_msg);
        }
        ++n_bad;
    }
    std::cout << "  " << n_bad << " malformed directories: refused at first use with the eager message\n";

    // The file set is checked at open() in both modes.
    {
        std::mt19937_64 r5(5);
        write_synthetic(dir, r5);
        std::filesystem::remove(dir + "/db6.cpr1");
        CHECK(throws_format([&] { Database::open(dir, 10, Database::Loading::OnFirstUse); }, "only one"));
        std::filesystem::remove(dir + "/db6.idx1");
        CHECK(throws_format([&] { Database::open(dir, 10, Database::Loading::OnFirstUse); }, "missing"));
        std::mt19937_64 r6(5);
        write_synthetic(dir, r6);
        write_file(dir + "/db8-4040.cpr1", "");
        write_file(dir + "/db8-4040.idx1", "BASE4,0,4,0,0,b:+\r\n");
        CHECK(throws_format([&] { Database::open(dir, 10, Database::Loading::OnFirstUse); }, "missing"));
        CHECK(Database::open(dir, 7, Database::Loading::OnFirstUse)->max_pieces_loaded() == 7);
    }
    // A .idx1 that changes size after open(): refused at first use (both longer and shorter),
    // so the text parsed is always the one the manifest describes.
    for (int grow = 0; grow < 2; ++grow) {
        std::mt19937_64 r7(5);
        write_synthetic(dir, r7);
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        std::string text;
        {
            std::ifstream in(dir + "/db4.idx1", std::ios::binary);
            std::ostringstream ss;
            ss << in.rdbuf();
            text = ss.str();
        }
        write_file(dir + "/db4.idx1", grow ? text + "BASE" : text.substr(0, text.size() - 1));
        std::mt19937_64 r8(1);
        CHECK(throws_format([&] { lazy->lookup(random_position(r8, material_in_file(4), Color::Black)); }, "when the directory was opened"));
        CHECK(lazy->lookup(random_position(r8, material_in_file(3), Color::Black)) != Result::NotCovered);  // other files fine
    }
    // Same-size edits and inode replacement after open must not supply a new index.
    for (int replacement = 0; replacement < 2; ++replacement) {
        std::mt19937_64 r(5);
        write_synthetic(dir, r);
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        const std::string path = dir + "/db4.idx1";
        // Exercise a changed stat identity deterministically: filesystem ctime
        // can be coarser than clock_gettime, so back-to-back writes may tie.
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
        std::ifstream in(path, std::ios::binary);
        std::string text((std::istreambuf_iterator<char>(in)), {});
        in.close();
        if (replacement) {
            write_file(path + ".new", text);
            std::filesystem::rename(path + ".new", path);
        } else {
            const auto mtime = std::filesystem::last_write_time(path);
            const auto at = text.find(":+");
            CHECK(at != std::string::npos);
            text[at + 1] = '-';
            write_file(path, text);
            std::filesystem::last_write_time(path, mtime);  // ctime still detects the edit
        }
        const bool rejected = throws_format([&] { lazy->coverage(material_in_file(4), Color::Black); }, "changed");
        if (!rejected) std::cerr << "  accepted changed index, replacement=" << replacement << '\n';
        CHECK(rejected);
    }
    // A malformed file must stay failed even if repaired, for lookup AND load_all.
    for (int bulk = 0; bulk < 2; ++bulk) {
        std::mt19937_64 r(5);
        write_synthetic(dir, r, [](auto& f) { f[4].idx[0] = 'X'; });
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        CHECK(throws_format([&] {
            if (bulk) lazy->load_all(); else lazy->coverage(material_in_file(4), Color::Black);
        }, "expected 'BASE'"));
        std::filesystem::copy_file(dir + "_ok/db4.idx1", dir + "/db4.idx1", std::filesystem::copy_options::overwrite_existing);
        CHECK(throws_format([&] { lazy->coverage(material_in_file(4), Color::Black); }, "expected 'BASE'"));
        CHECK(throws_format([&] { lazy->load_all(); }, "expected 'BASE'"));
    }
    // I/O errors and completeness errors are sticky too, across both entry points.
    for (bool io : {false, true}) {
        std::mt19937_64 r(5);
        write_synthetic(dir, r, [&](auto& f) {
            if (!io) f[5].idx.erase(0, f[5].idx.find('\n', f[5].idx.find('\n') + 1) + 1);
        });
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        if (io) std::filesystem::remove(dir + "/db5.idx1");
        const auto use = [&] { lazy->coverage(material_in_file(5), Color::Black); return Result::Win; };
        std::string first, again;
        const int error = outcome(use, &first);
        CHECK(error == (io ? 8 : 7));
        std::filesystem::copy_file(dir + "_ok/db5.idx1", dir + "/db5.idx1", std::filesystem::copy_options::overwrite_existing);
        CHECK(outcome(use, &again) == error && again == first);
        again.clear();
        CHECK(outcome([&] { lazy->load_all(); return Result::Win; }, &again) == error && again == first);
    }
    // Deferred opens must remain anchored to the directory supplied to open(),
    // even if a caller later changes its working directory or renames that directory.
    {
        std::mt19937_64 r(5);
        write_synthetic(dir, r);
        const auto saved = std::filesystem::current_path();
        const auto absolute = std::filesystem::absolute(dir);
        const auto elsewhere = std::filesystem::absolute(dir + "_ok");
        struct RestoreCwd {
            std::filesystem::path path;
            ~RestoreCwd() { std::error_code ec; std::filesystem::current_path(path, ec); }
        } restore{saved};
        for (bool empty : {false, true}) {
            std::filesystem::current_path(empty ? absolute : absolute.parent_path());
            const std::string relative = empty ? "" : absolute.filename().string();
            const auto eager = Database::open(relative);
            const auto lazy = Database::open(relative, 10, Database::Loading::OnFirstUse);
            const Position p = random_position(r, material_in_file(4), Color::Black);
            const auto expected = outcome([&] { return eager->lookup(p); });
            std::filesystem::current_path(elsewhere);
            const auto got = outcome([&] { return lazy->lookup(p); });
            std::filesystem::current_path(saved);
            CHECK(got == expected);
        }
        const auto eager = Database::open(dir);
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        const Position p = random_position(r, material_in_file(4), Color::Black);
        const auto expected = outcome([&] { return eager->lookup(p); });
        std::filesystem::remove_all(dir + ".renamed");
        std::filesystem::rename(dir, dir + ".renamed");
        const auto got = outcome([&] { return lazy->lookup(p); });
        std::filesystem::rename(dir + ".renamed", dir);
        CHECK(got == expected);
    }
    // Single-threaded fork, including an unopened lazy index: independent children work.
    {
        std::mt19937_64 r(5);
        write_synthetic(dir, r);
        const auto eager = Database::open(dir);
        const auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        const Position p = random_position(r, material_in_file(4), Color::Black);
        const Result expected = eager->lookup(p);
        const pid_t child = ::fork();
        CHECK(child >= 0);
        if (child == 0) {
            ::alarm(10);
            try { ::_exit(lazy->lookup(p) == expected ? 0 : 1); } catch (...) { ::_exit(2); }
        }
        if (child > 0) {
            int status = 0;
            CHECK(::waitpid(child, &status, 0) == child);
            CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 0);
            CHECK(lazy->lookup(p) == expected);
        }
    }
    std::filesystem::remove_all(dir);
    std::filesystem::remove_all(dir + "_ok");
}

// ------------------------------------------------------------ fast paths (fast.hpp)
// rev32_fast, slice_index_fast and FastReader against the plain functions, on
// the synthetic database (which, unlike the real 2..8 piece files, contains
// UNKNOWN values, '.' lines and a colour not stored). The real files are
// covered by tests/fast_tests.cpp.
void test_fast_paths(const std::string& work) {
    std::mt19937_64 rng(11);
    // rev32_fast is linear over GF(2) like rev32 (see index.cpp): equal on the 32 single bits => equal everywhere.
    for (int b = 0; b < 32; ++b) CHECK(rev32_fast(1u << b) == rev32(1u << b));
    for (int i = 0; i < 1000000; ++i) {
        const auto x = static_cast<std::uint32_t>(rng());
        CHECK(rev32_fast(x) == rev32(x));
    }
    // slice_index_fast: every position of a few slices, and random positions of every slice up to 10 pieces.
    std::uint64_t compared = 0;
    for (const Material& m : {Material{1, 0, 1, 0}, Material{1, 1, 1, 1}, Material{3, 0, 2, 0}, Material{0, 3, 0, 2},
                              Material{5, 0, 1, 0}}) {
        std::function<void(int, int, std::uint32_t, std::uint32_t, const std::function<void(std::uint32_t)>&)> choose;
        choose = [&](int k, int from, std::uint32_t allowed, std::uint32_t acc, const std::function<void(std::uint32_t)>& f) {
            if (k == 0) return f(acc);
            for (int b = from; b < 32; ++b) {
                if ((allowed >> b) & 1u) choose(k - 1, b + 1, allowed, acc | (1u << b), f);
            }
        };
        choose(m.bm, 0, 0x0FFFFFFFu, 0, [&](std::uint32_t bm) {
            choose(m.wm, 0, 0xFFFFFFF0u & ~bm, 0, [&](std::uint32_t wm) {
                choose(m.bk, 0, ~(bm | wm), 0, [&](std::uint32_t bk) {
                    choose(m.wk, 0, ~(bm | wm | bk), 0, [&](std::uint32_t wk) {
                        const Pieces p{bm, bk, wm, wk};
                        CHECK(slice_index_fast(p) == slice_index(p));
                        ++compared;
                    });
                });
            });
        });
    }
    std::vector<Material> all;
    for (int n = 2; n <= 10; ++n)
        for (const Material& m : normalized_slices(n)) all.push_back(m);
    for (int i = 0; i < 1000000; ++i) {
        const Material m = all[rng() % all.size()];
        const Position p = random_position(rng, m, Color::Black);
        const Pieces pc = split(p);
        CHECK(slice_index_fast(pc) == slice_index(pc));
        ++compared;
    }
    std::cout << "  slice_index_fast: " << compared << " positions compared\n";

    // FastReader on the synthetic database: checkpoints only, and checkpoints + every stored slice flat.
    auto compare = [&](const std::string& dir, const char* name) {
        std::unique_ptr<Database> db = Database::open(dir);
        FastReader cp(*db, 7, 2), fl(*db, 7, 2);
        for (int n = 2; n <= 7; ++n)
            for (const Material& m : normalized_slices(n))
                for (Color c : {Color::Black, Color::White}) {
                    if (needs_reversal(m, c)) continue;
                    if (db->coverage(m, c) == Coverage::Stored) fl.keep_flat(m, c, 2);
                }
        std::uint64_t n = 0, bad = 0;
        std::map<Result, std::uint64_t> seen;
        for (int pieces = 2; pieces <= 8; ++pieces) {
            for (int nb = 0; nb <= pieces; ++nb) {
                const int nw = pieces - nb;
                for (int bk = 0; bk <= nb; ++bk)
                    for (int wk = 0; wk <= nw; ++wk) {
                        const Material m{nb - bk, bk, nw - wk, wk};
                        if (m.bm > 7 || m.wm > 7 || m.bm + m.wm > 24) continue;
                        for (int i = 0; i < 300; ++i) {
                            const Position p = random_position(rng, m, (rng() & 1) ? Color::White : Color::Black);
                            const Result r = db->lookup(p);
                            ++seen[r];
                            ++n;
                            bad += cp.lookup(p) == r ? 0 : 1;
                            bad += fl.lookup(p) == r ? 0 : 1;
                        }
                    }
            }
        }
        // The encoded slices exhaustively by index order of random positions is covered above; add
        // every position of 1,0,1,0 and 2,0,1,0 (both colours, both orientations).
        std::cout << "  FastReader on " << name << ": " << n << " positions (" << seen[Result::Win] << " win, "
                  << seen[Result::Loss] << " loss, " << seen[Result::Draw] << " draw, " << seen[Result::Unknown]
                  << " unknown, " << seen[Result::NotStored] << " not stored, " << seen[Result::NotCovered]
                  << " not covered), " << bad << " differences\n";
        CHECK(bad == 0);
        CHECK(seen[Result::Unknown] > 0);
        return seen[Result::NotStored];
    };
    const std::string dir = work + "/synth_fast";
    {
        std::mt19937_64 r(5);
        write_synthetic(dir, r);
        compare(dir, "synthetic database");
    }
    {
        std::mt19937_64 r(5);
        write_synthetic(dir, r, [](std::map<int, SynthFile>& f) {
            const std::size_t p = f[3].idx.find("BASE0,2,0,1,0,w:");
            f[3].idx.erase(p, f[3].idx.find('\n', p) + 1 - p);
        });
        CHECK(compare(dir, "synthetic database without 0,2,0,1 white") > 0);
    }
    {
        // A corrupted code byte: the checkpoint construction re-checks the spans and refuses.
        std::mt19937_64 r(5);
        write_synthetic(dir, r, [](std::map<int, SynthFile>& f) {
            f[4].cpr.erase(f[4].cpr.begin() + static_cast<std::ptrdiff_t>(f[4].cpr.size() / 2));
        });
        std::unique_ptr<Database> db = Database::open(dir);
        bool refused = false;
        try {
            FastReader fr(*db, 7, 2);
        } catch (const FormatError&) {
            refused = true;
        }
        CHECK(refused);
    }
    std::filesystem::remove_all(dir);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc == 3 && std::string(argv[1]) == "--opening") {
        std::filesystem::create_directories(argv[2]);
        test_on_first_use(argv[2]);
        std::cout << g_checks << " opening checks, " << g_failures << " failures\n";
        return g_failures == 0 ? 0 : 1;
    }
    if (argc == 3 && std::string(argv[1]) == "--write-synthetic") {
        // Synthetic db2..db7 for the differential test of the cases that the real
        // 2..8 piece files never produce: UNKNOWN in the data (vmap 228 maps virtual
        // 0 to real 0), '.' lines, and NOT_STORED (white line of 0,2,0,1 removed).
        std::mt19937_64 rng(5);
        write_synthetic(argv[2], rng, [](std::map<int, SynthFile>& f) {
            const std::size_t p = f[3].idx.find("BASE0,2,0,1,0,w:");
            f[3].idx.erase(p, f[3].idx.find('\n', p) + 1 - p);
        });
        std::cout << "synthetic database written to " << argv[2] << "\n";
        return 0;
    }
    if (argc != 3) {
        std::cerr << "usage: egdb_unit_tests <tests/data> <work dir>\n"
                     "       egdb_unit_tests --write-synthetic <dir>\n";
        return 2;
    }
    const std::string data = argv[1], work = argv[2];
    std::filesystem::create_directories(work);
    const std::pair<const char*, std::function<void()>> tests[] = {
        {"conventions and FEN", [&] { test_conventions(data); }},
        {"tables, CRC, SHA-256", [&] { test_tables(); }},
        {"index tables and slice sizes", [&] { test_index_tables(data); }},
        {"index bijection", [&] { test_index_bijection(); }},
        {"377 vectors: slice, file, subslice, index", [&] { test_vectors_index(data); }},
        {"normalisation", [&] { test_normalisation(); }},
        {".idx1 parser", [&] { test_idx1(); }},
        {"decoder on synthetic streams", [&] { test_decoder(); }},
        {"synthetic database", [&] { test_synthetic_database(work); }},
        {"loading on first use", [&] { test_on_first_use(work); }},
        {"fast paths (fast.hpp)", [&] { test_fast_paths(work); }},
    };
    for (const auto& [name, f] : tests) {
        const int before = g_failures;
        std::cout << "[" << name << "]\n" << std::flush;
        try {
            f();
        } catch (const std::exception& e) {
            ++g_failures;
            std::cerr << "  exception: " << e.what() << "\n";
        }
        std::cout << "  " << (g_failures == before ? "ok" : "FAILED") << "\n";
    }
    std::cout << g_checks << " checks, " << g_failures << " failures\n";
    return g_failures == 0 ? 0 : 1;
}
