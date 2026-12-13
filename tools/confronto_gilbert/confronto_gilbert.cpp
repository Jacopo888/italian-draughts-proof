// Comparison between the trusted reader egdb_raw and Gilbert's source (egdb_8x8,
// commit 263c5700). Contains no code by Gilbert: it uses egdb_raw as it is.
// See docs/SOURCE_COMPARISON_GILBERT.md.
//
//   confronto_gilbert indici                 cases computed by hand following
//                                            Gilbert's position_to_index_slice
//   confronto_gilbert vettori <tsv> <dir>    the vectors of egdb_example.c on the database
//   confronto_gilbert colori <dir>           stored colours of every slice (coverage)
#include "egdb_raw/egdb_raw.hpp"
#include "egdb_raw/format.hpp"

#include <bit>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

using namespace egdb_raw;
using namespace egdb_raw::format;

namespace {

std::uint32_t squares(std::initializer_list<int> ss) {
    std::uint32_t m = 0;
    for (int s : ss) m |= std::uint32_t{1} << square_to_bit(s);
    return m;
}

// Value as Gilbert's dblookup would return it (egdb.h): NotStored ->
// EGDB_UNKNOWN (0) because the other colour is there; NotCovered -> EGDB_SUBDB_UNAVAILABLE (-2).
int as_egdb(Result r) {
    switch (r) {
        case Result::Win: return 1;
        case Result::Loss: return 2;
        case Result::Draw: return 3;
        case Result::Unknown: return 0;
        case Result::NotStored: return 0;
        case Result::NotCovered: return -2;
    }
    return -99;
}

struct Hand {
    const char* name;
    std::uint32_t black, white, kings;
    Color to_move;
    // expected, computed by hand from Gilbert's source
    bool reversed;
    Material slice;
    Color slice_color;
    std::uint64_t index64;
};

int cmd_indici() {
    int bad = 0;
    const Hand cases[] = {
        // A: B:WK3:BK20 -- kings only, no reversal.
        {"A B:WK3:BK20", squares({20}), squares({3}), squares({3, 20}), Color::Black, false, {0, 1, 0, 1}, Color::Black, 497},
        // B: B:W24:B11 -- one man each.
        {"B B:W24:B11", squares({11}), squares({24}), 0, Color::Black, false, {1, 0, 1, 0}, Color::Black, 381},
        // C: W:W19:BK3 -- White to move, not reversed (nw == nb, nwk <= nbk, bm != wm).
        {"C W:W19:BK3", squares({3}), squares({19}), squares({3}), Color::White, false, {0, 1, 1, 0}, Color::White, 435},
        // D: W:W28:B5 -- symmetric material, White to move: reversed, Black to move.
        {"D W:W28:B5", squares({5}), squares({28}), 0, Color::White, true, {1, 0, 1, 0}, Color::Black, 283},
        {"D' B:W28:B5", squares({5}), squares({28}), 0, Color::Black, false, {1, 0, 1, 0}, Color::Black, 283},
        // F: two black men on row 0 (bm0 = 2), interference on both king indices.
        {"F B:W23,K32:B1,2,K10", squares({1, 2, 10}), squares({23, 32}), squares({10, 32}), Color::Black, false,
         {2, 1, 1, 1}, Color::Black, 53028},
        // G: two white men, one above and one below a black man (rank_rev interference).
        {"G W:W9,21:B13,K4", squares({13, 4}), squares({9, 21}), squares({4}), Color::White, false, {1, 1, 2, 0},
         Color::White, 168751},
        // H: 0505, index above 2^31: subslice 1, index 15082.
        {"H B:WK1,K3,K6,K7,K8:BK2,K4,K10,K12,K22", squares({2, 4, 10, 12, 22}), squares({1, 3, 6, 7, 8}),
         squares({1, 2, 3, 4, 6, 7, 8, 10, 12, 22}), Color::Black, false, {0, 5, 0, 5}, Color::Black, 2147498730ull},
    };
    for (const Hand& h : cases) {
        Position p{h.black, h.white, h.kings, h.to_move};
        const Normalized n = normalize(split(p), p.to_move);
        const std::uint64_t i64 = slice_index(n.pieces);
        const bool ok = n.reversed == h.reversed && n.material == h.slice && n.to_move == h.slice_color && i64 == h.index64;
        std::printf("%-44s reversed %d  slice %d%d%d%d %c  index64 %llu (sub %llu, index %llu)  atteso %llu  %s\n", h.name,
                    n.reversed, n.material.bm, n.material.bk, n.material.wm, n.material.wk,
                    n.to_move == Color::Black ? 'b' : 'w', (unsigned long long)i64,
                    (unsigned long long)(i64 / kSubslice), (unsigned long long)(i64 % kSubslice),
                    (unsigned long long)h.index64, ok ? "OK" : "DIVERSO");
        bad += ok ? 0 : 1;
    }
    struct Size { Material m; std::uint64_t size, subs; };
    const Size sizes[] = {{{1, 0, 1, 0}, 760, 1}, {{0, 5, 0, 5}, 16257084480ull, 8}};
    for (const Size& s : sizes) {
        const bool ok = slice_size(s.m) == s.size && num_subslices(s.m) == s.subs;
        std::printf("size %d%d%d%d = %llu, subslices %llu; atteso %llu, %llu  %s\n", s.m.bm, s.m.bk, s.m.wm, s.m.wk,
                    (unsigned long long)slice_size(s.m), (unsigned long long)num_subslices(s.m),
                    (unsigned long long)s.size, (unsigned long long)s.subs, ok ? "OK" : "DIVERSO");
        bad += ok ? 0 : 1;
    }
    std::printf("casi a mano: %d diversi\n", bad);
    return bad ? 1 : 0;
}

int cmd_vettori(const std::string& tsv, const std::string& dir) {
    auto db = Database::open(dir, 10, Database::Loading::OnFirstUse);
    std::printf("database %s: fino a %d pezzi, manifesto %s\n", dir.c_str(), db->max_pieces_loaded(),
                db->manifest().sha256_hex.c_str());
    std::ifstream in(tsv);
    std::string line;
    std::map<int, std::pair<int, int>> by_n;  // pieces -> (tested, equal)
    int tested = 0, equal = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> f;
        std::stringstream ss(line);
        std::string x;
        while (std::getline(ss, x, '\t')) f.push_back(x);
        if (f.size() != 8) throw std::runtime_error("riga TSV malformata: " + line);
        Position p;
        p.black = static_cast<std::uint32_t>(std::stoul(f[5], nullptr, 16));
        p.white = static_cast<std::uint32_t>(std::stoul(f[6], nullptr, 16));
        p.kings = static_cast<std::uint32_t>(std::stoul(f[7], nullptr, 16));
        p.to_move = f[3] == "0" ? Color::Black : Color::White;
        const int expected = std::stoi(f[4]);
        const Result r = db->lookup(p);
        const Normalized n = normalize(split(p), p.to_move);
        const std::uint64_t i64 = slice_index(n.pieces);
        const int got = as_egdb(r);
        const bool ok = got == expected;
        ++tested;
        equal += ok;
        auto& c = by_n[std::stoi(f[2])];
        ++c.first;
        c.second += ok;
        std::printf("%s\t%s\t%s\tatteso %d\tottenuto %d (%s)\tfetta %d%d%d%d%c sub %llu index %llu\t%s\n", f[0].c_str(),
                    f[1].c_str(), f[2].c_str(), expected, got, result_name(r), n.material.bm, n.material.bk,
                    n.material.wm, n.material.wk, n.to_move == Color::Black ? 'b' : 'w',
                    (unsigned long long)(i64 / kSubslice), (unsigned long long)(i64 % kSubslice), ok ? "UGUALE" : "DIVERSO");
    }
    for (const auto& [n, c] : by_n) std::printf("pezzi %d: %d provati, %d uguali\n", n, c.first, c.second);
    std::printf("vettori: %d provati, %d uguali, %d diversi\n", tested, equal, tested - equal);

    // Point 4c: the reader alone does NOT exclude the positions with a capture by the other
    // player. B:WK14:B10 (DESIGN 2.5): no capture for Black to move, but the
    // white king on 14 would capture the man on 10 if it were White's turn.
    Position q{squares({10}), squares({14}), squares({14}), Color::Black};
    const Result rq = db->lookup(q);
    std::printf("B:WK14:B10 (presa per l'altro giocatore): lookup grezzo = %s (privo di significato; il "
                "controllore la rifiuta come foglia, CERTIFICATE_SPEC 3.3 passo 3)\n", result_name(rq));
    return tested == equal ? 0 : 1;
}

int cmd_colori(const std::string& dir) {
    auto db = Database::open(dir, 10, Database::Loading::OnFirstUse);
    for (int n = 2; n <= db->max_pieces_loaded(); ++n) {
        for (const Material& m : normalized_slices(n)) {
            const Coverage b = db->coverage(m, Color::Black), w = db->coverage(m, Color::White);
            // coverage() normalises: for a symmetric slice White to move goes into
            // Black's table. What matters here is the presence of the BASE lines of the colour:
            // coverage(m, c) is reported for the already normalised slice.
            std::printf("%s %d%d%d%d b=%d w=%d\n", slice_file_prefix(m).c_str(), m.bm, m.bk, m.wm, m.wk,
                        b == Coverage::Stored ? 1 : 0, w == Coverage::Stored ? 1 : 0);
        }
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string cmd = argc > 1 ? argv[1] : "";
        if (cmd == "indici" && argc == 2) return cmd_indici();
        if (cmd == "vettori" && argc == 4) return cmd_vettori(argv[2], argv[3]);
        if (cmd == "colori" && argc == 3) return cmd_colori(argv[2]);
        std::cerr << "uso: confronto_gilbert indici | vettori <tsv> <cartella> | colori <cartella>\n";
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "ERRORE: " << e.what() << "\n";
        return 3;
    }
}
