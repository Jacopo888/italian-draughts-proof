// Internal test suite, run by `dama_verify selftest` and by CTest.
//
// Expected results come from REGOLE.md only. Moves are written in the
// notation of REGOLE.md 7.1/8 ("21-17", "29x22x13x6") and turned into
// positions by `apply_notation`, which uses the coordinate formulas of
// REGOLE.md 2.2 (not the neighbour table, not the generator): the captured
// piece of a jump is the square midway between two landing squares.
#include "dama_verify/rules.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <initializer_list>
#include <ostream>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace dv {

namespace {

class Checker {
public:
    explicit Checker(std::ostream& log) : log_(log) {}
    void check(bool ok, const std::string& what) {
        ++checks_;
        if (!ok) {
            ++failures_;
            log_ << "FAIL: " << what << '\n';
        }
    }
    int failures() const { return failures_; }
    int checks() const { return checks_; }
    std::ostream& log() { return log_; }

private:
    std::ostream& log_;
    int failures_ = 0;
    int checks_ = 0;
};

std::string join(const std::vector<std::string>& v) {
    std::string s;
    for (const auto& x : v) {
        if (!s.empty()) s += ' ';
        s += x;
    }
    return s;
}

Position must_parse(const std::string& fen) {
    Position p;
    std::string err;
    if (!parse_fen(fen, p, &err)) {
        // A FEN copied from REGOLE.md that does not parse is a test bug.
        std::ostringstream os;
        os << "internal: cannot parse test FEN " << fen << ": " << err;
        throw std::runtime_error(os.str());
    }
    return p;
}

// Applies a move written in REGOLE.md notation; see the file comment.
bool apply_notation(const Position& p, const std::string& move, Position& out, std::string& err) {
    std::vector<int> squares;
    char sep = 0;
    std::string num;
    for (char ch : move + '\0') {
        if (ch >= '0' && ch <= '9') {
            num += ch;
            continue;
        }
        if (num.empty()) {
            err = "bad notation";
            return false;
        }
        squares.push_back(std::stoi(num));
        num.clear();
        if (ch == '\0') break;
        if (sep != 0 && sep != ch) {
            err = "mixed separators";
            return false;
        }
        sep = ch;
    }
    if (squares.size() < 2 || (sep != '-' && sep != 'x') || (sep == '-' && squares.size() != 2)) {
        err = "bad notation";
        return false;
    }
    for (int s : squares) {
        if (s < 1 || s > 32) {
            err = "square out of range";
            return false;
        }
    }
    Position q = p;
    const Piece mover = q.board[static_cast<std::size_t>(squares[0] - 1)];
    if (!belongs_to(mover, p.to_move)) {
        err = "no piece of the side to move on the first square";
        return false;
    }
    q.board[static_cast<std::size_t>(squares[0] - 1)] = Piece::Empty;
    for (std::size_t i = 0; i + 1 < squares.size(); ++i) {
        const int r1 = square_row(squares[i]), c1 = square_col(squares[i]);
        const int r2 = square_row(squares[i + 1]), c2 = square_col(squares[i + 1]);
        const int step = (sep == '-') ? 1 : 2;
        if (std::abs(r2 - r1) != step || std::abs(c2 - c1) != step) {
            err = "not a diagonal step of the right length";
            return false;
        }
        if (sep == 'x') {
            const int mid = square_at((r1 + r2) / 2, (c1 + c2) / 2);
            if (!belongs_to(q.board[static_cast<std::size_t>(mid - 1)], opponent(p.to_move))) {
                err = "no opponent piece to capture";
                return false;
            }
            q.board[static_cast<std::size_t>(mid - 1)] = Piece::Empty;
        }
    }
    const int end = squares.back();
    Piece placed = mover;
    if (mover == Piece::WhiteMan && square_row(end) == 0) placed = Piece::WhiteKing;
    if (mover == Piece::BlackMan && square_row(end) == 7) placed = Piece::BlackKing;
    q.board[static_cast<std::size_t>(end - 1)] = placed;
    q.to_move = opponent(p.to_move);
    out = q;
    return true;
}

std::vector<std::string> sorted_fens(const std::vector<Position>& v) {
    std::vector<std::string> s;
    for (const auto& p : v) s.push_back(to_fen(p));
    std::sort(s.begin(), s.end());
    return s;
}

// ---------------------------------------------------------------- tests

void test_neighbour_table(Checker& c) {
    // REGOLE.md 2.3 must agree with the coordinate formulas of 2.2.
    for (int n = 1; n <= 32; ++n) {
        const int r = square_row(n), col = square_col(n);
        c.check((r + col) % 2 == 0, "square " + std::to_string(n) + " is dark");
        c.check(square_at(r, col) == n, "coordinate round trip of square " + std::to_string(n));
        const int dr[4] = {-1, -1, +1, +1};  // SS, SD, GS, GD
        const int dc[4] = {-1, +1, -1, +1};
        for (int k = 0; k < 4; ++k) {
            const int expected = square_at(r + dr[k], col + dc[k]);
            c.check(neighbour(n, kAllDirs[static_cast<std::size_t>(k)]) == expected,
                    "neighbour table, square " + std::to_string(n) + " direction " + std::to_string(k));
        }
    }
    // REGOLE.md 2.2 checks: borders and the main diagonal.
    for (int n : {1, 9, 17, 25}) c.check(square_col(n) == 0, "left border " + std::to_string(n));
    for (int n : {8, 16, 24, 32}) c.check(square_col(n) == 7, "right border " + std::to_string(n));
    for (int n : {1, 5, 10, 14, 19, 23, 28, 32})
        c.check(square_row(n) == square_col(n), "main diagonal " + std::to_string(n));
    // Every square counted once.
    std::set<int> all;
    for (int r = 0; r < 8; ++r)
        for (int col = 0; col < 8; ++col)
            if (int n = square_at(r, col); n != 0) all.insert(n);
    c.check(all.size() == 32 && *all.begin() == 1 && *all.rbegin() == 32, "32 dark squares");
}

void test_fen(Checker& c) {
    const char* canonical[] = {
        "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
        "W:W7,K14,28:B1", "W:WK21,31:B10,18,27", "W:WK30:BK10,12,K18,20,26,K27",
        "B:WK3:B7", "W:W:B1", "B:WK5:B", "W:W:B", "B:W14,15,23:B11",
    };
    for (const char* f : canonical) {
        Position p;
        std::string err;
        const bool ok = parse_fen(f, p, &err);
        c.check(ok, std::string("parse ") + f + " (" + err + ")");
        if (ok) c.check(to_fen(p) == f, std::string("round trip ") + f + " -> " + to_fen(p));
    }
    // Accepted non-canonical forms (INTERFACCIA_CLI.md 1, REGOLE.md 7.3).
    const std::pair<const char*, const char*> lenient[] = {
        {"W:W28,K14,7:B1", "W:W7,K14,28:B1"},
        {"  W:W7,K14,28:B1  ", "W:W7,K14,28:B1"},
        {"B:WK32:BK1.", "B:WK32:BK1"},
        {"[FEN \"B:WK32:BK1.\"]", "B:WK32:BK1"},
        {"[FEN \"W:WK12:BK4,K3\"]", "W:WK12:BK3,K4"},
        {" [FEN \"W:W:B1\"] ", "W:W:B1"},
        {"W:W32,31,30,29,28,27,26,25,24,23,22,21:B12,11,10,9,8,7,6,5,4,3,2,1",
         "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"},
    };
    for (const auto& [in, out] : lenient) {
        Position p;
        std::string err;
        const bool ok = parse_fen(in, p, &err);
        c.check(ok && to_fen(p) == out, std::string("lenient parse '") + in + "' (" + err + ")");
    }
    c.check(to_fen(initial_position()) ==
                "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
            "initial position FEN");
    // Rejected inputs (INTERFACCIA_CLI.md 1).
    const char* invalid[] = {
        "", " ", "W", "W:W:", "X:W1:B2", "w:W5:B6", "W:B5:W6", "W:W5", "W:W5:B6:", "W:W5:B6:B7",
        "W:W0:B6", "W:W33:B6", "W:W100:B6", "W:W05:B6", "W:W-5:B6", "W:W+5:B6",
        "W:W5,5:B6", "W:W5:B5", "W:WK5:B5", "W:W5,K5:B6",
        "W:W1:B6", "W:W4:B6", "W:W5:B29", "W:W5:B32", "B:W1:B", "B:W:B30",
        "W:WK:B6", "W:Wk5:B6", "W:W5,:B6", "W:W,5:B6", "W:W5,,6:B7", "W:W 5:B6", "W:W5 :B6",
        "W:W5:B6..", "W :W5:B6", "[FEN W:W5:B6]", "[FEN \"W:W5:B6\"", "[FEN \"W:W5:B6]",
        "FEN \"W:W5:B6\"]", "W:W5:B6x", "W:W5:B6,", "W:W5;B6", "WW5:B6", "W:W5:BB6",
        "W:W99999999999999999999:B6",
        // The wrapper is exactly [FEN "..."]; the final dot goes inside it.
        "[FEN \"W:W5:B6\"].", "[FEN  \"W:W5:B6\"]", "[FEN\"W:W5:B6\"]", "[FEN \" W:W5:B6\"]",
        "[FEN \"W:W5:B6 \"]", "[FEN \"W:W5:B6\" ]", "[ FEN \"W:W5:B6\"]", "[fen \"W:W5:B6\"]",
        "[FEN \"\"]",
    };
    for (const char* f : invalid) {
        Position p;
        std::string err;
        const bool ok = parse_fen(f, p, &err);
        c.check(!ok && !err.empty(), std::string("must reject '") + f + "'");
    }
    // validate() on positions built directly.
    Position p;
    p.board[0] = Piece::WhiteMan;
    c.check(!validate(p), "white man on square 1 is invalid");
    p.board[0] = Piece::BlackMan;
    c.check(validate(p), "black man on square 1 is valid");
    p.board[31] = Piece::BlackMan;
    c.check(!validate(p), "black man on square 32 is invalid");
    p.board[31] = static_cast<Piece>(7);
    c.check(!validate(p), "unknown piece code is invalid");
    p.board[31] = Piece::Empty;
    p.to_move = static_cast<Side>(5);
    c.check(!validate(p), "unknown side to move is invalid");
    std::vector<Position> out;
    Generator g;
    c.check(!g.successors(p, out) && out.empty(), "generator refuses an invalid position");
    std::uint64_t n = 0;
    c.check(!perft(p, 2, n), "perft refuses an invalid position");
}

struct Example {
    const char* name;
    const char* fen;
    std::vector<std::string> legal;  // complete list of legal moves (notation)
};

// REGOLE.md 8, examples E1..E16 with their complete lists of legal moves.
const std::vector<Example>& examples() {
    static const std::vector<Example> ex = {
        {"E1", "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
         {"21-17", "21-18", "22-18", "22-19", "23-19", "23-20", "24-20"}},
        {"E2", "W:W7,K14,28:B1",
         {"7-3", "7-4", "14-10", "14-11", "14-18", "14-19", "28-23", "28-24"}},
        {"E3", "W:W29:B10,18,19,26", {"29x22x13x6"}},
        {"E4", "W:WK21,31:B10,18,27", {"31x22x13x6"}},
        {"E5", "W:WK23,31:B19,26,27", {"23x30x21"}},
        {"E6", "W:WK23:B19,K28", {"23x32"}},
        {"E7", "W:WK30:B10,12,18,K20,K26,27", {"30x21x14x5"}},
        {"E8", "W:WK30:B10,K12,K18,20,K26,K27", {"30x21x14x5"}},
        {"E9", "W:WK30:BK10,12,K18,20,26,K27", {"30x21x14x5"}},
        {"E10", "W:WK31:B18,20,K27,K28", {"31x22x13", "31x24x15"}},
        {"E11a", "W:W22:BK18", {"22-19"}},
        {"E11b", "B:W22:BK18", {"18x27"}},
        {"E12", "W:W10:B6,7", {"10x3"}},
        {"E13", "W:WK27:B1,14,15,22,K23", {"27x20x11x18x27"}},
        {"E14", "W:WK22:B4,10,11,18,19,26", {"22x13x6x15x22x29", "22x15x6x13x22x29"}},
        {"E15a", "W:W30:BK26,K27", {}},
        {"E15b", "W:W29:B22,25,26", {}},
        {"E16", "B:W14,15,23:B11", {"11x20x27"}},
    };
    return ex;
}

void test_examples(Checker& c) {
    Generator g;
    for (const Example& e : examples()) {
        const Position p = must_parse(e.fen);
        c.check(to_fen(p) == e.fen, std::string(e.name) + ": FEN in REGOLE.md is canonical");
        std::vector<Position> expected;
        for (const std::string& m : e.legal) {
            Position q;
            std::string err;
            if (!apply_notation(p, m, q, err)) {
                c.check(false, std::string(e.name) + ": cannot apply expected move " + m + ": " + err);
                continue;
            }
            if (std::find(expected.begin(), expected.end(), q) == expected.end()) expected.push_back(q);
        }
        std::vector<Position> got;
        const bool ok = g.successors(p, got);
        c.check(ok, std::string(e.name) + ": generator accepts the position");
        const auto want = sorted_fens(expected);
        const auto have = sorted_fens(got);
        c.check(want == have, std::string(e.name) + ": successors\n  expected: " + join(want) +
                                  "\n  got:      " + join(have));
        c.check(have.size() == got.size(), std::string(e.name) + ": no duplicate successors");
    }
    // Resulting positions stated explicitly in REGOLE.md.
    const std::pair<const char*, const char*> results[] = {
        {"W:W10:B6,7", "B:WK3:B7"},                 // E12
        {"W:WK27:B1,14,15,22,K23", "B:WK27:B1"},    // E13
        {"W:WK22:B4,10,11,18,19,26", "B:WK29:B4"},  // E14
    };
    for (const auto& [from, to] : results) {
        const auto have = sorted_fens(successors(must_parse(from)));
        c.check(have == std::vector<std::string>{to}, std::string("result of ") + from + " is " + to +
                                                          ", got " + join(have));
    }
}

std::vector<std::string> notations(const std::vector<CaptureSequence>& v) {
    std::vector<std::string> s;
    for (const auto& x : v) s.push_back(x.notation());
    std::sort(s.begin(), s.end());
    return s;
}

// Sequence-level checks: the complete sequences (the set C) and the legal
// ones, where REGOLE.md 8 lists them.
void test_sequences(Checker& c) {
    struct Case {
        const char* name;
        const char* fen;
        std::vector<std::string> complete;  // the whole of C
        std::vector<std::string> legal;     // sequences, not positions
        std::vector<std::string> captured;  // captured squares of the legal ones, "a,b,c"
    };
    const Case cases[] = {
        {"E3", "W:W29:B10,18,19,26", {"29x22x13x6", "29x22x15"}, {"29x22x13x6"}, {"26,18,10"}},
        {"E4", "W:WK21,31:B10,18,27", {"21x14x5", "31x22x13x6"}, {"31x22x13x6"}, {"27,18,10"}},
        {"E5", "W:WK23,31:B19,26,27", {"23x14", "23x30x21", "31x22x15"}, {"23x30x21"}, {"27,26"}},
        {"E6", "W:WK23:B19,K28", {"23x14", "23x32"}, {"23x32"}, {"28"}},
        {"E7", "W:WK30:B10,12,18,K20,K26,27", {"30x21x14x5", "30x23x16x7"}, {"30x21x14x5"}, {"26,18,10"}},
        {"E8", "W:WK30:B10,K12,K18,20,K26,K27", {"30x21x14x5", "30x23x16x7"}, {"30x21x14x5"}, {"26,18,10"}},
        {"E9", "W:WK30:BK10,12,K18,20,26,K27", {"30x21x14x5", "30x23x16x7"}, {"30x21x14x5"}, {"26,18,10"}},
        {"E10", "W:WK31:B18,20,K27,K28", {"31x22x13", "31x24x15"}, {"31x22x13", "31x24x15"},
         {"27,18", "28,20"}},
        {"E11a", "W:W22:BK18", {}, {}, {}},
        {"E11b", "B:W22:BK18", {"18x27"}, {"18x27"}, {"22"}},
        {"E12", "W:W10:B6,7", {"10x3"}, {"10x3"}, {"6"}},
        {"E14", "W:WK22:B4,10,11,18,19,26", {"22x13x6x15x22x29", "22x15x6x13x22x29", "22x29"},
         {"22x13x6x15x22x29", "22x15x6x13x22x29"}, {"18,10,11,19,26", "19,11,10,18,26"}},
        {"E15a", "W:W30:BK26,K27", {}, {}, {}},
        {"E15b", "W:W29:B22,25,26", {}, {}, {}},
        {"E16", "B:W14,15,23:B11", {"11x18", "11x20x27"}, {"11x20x27"}, {"15,23"}},
    };
    std::vector<CaptureSequence> seqs;
    for (const Case& k : cases) {
        const Position p = must_parse(k.fen);
        complete_capture_sequences(p, seqs);
        auto want_c = k.complete;
        std::sort(want_c.begin(), want_c.end());
        c.check(notations(seqs) == want_c, std::string(k.name) + ": complete sequences, expected " +
                                               join(want_c) + ", got " + join(notations(seqs)));
        keep_legal(seqs);
        auto want_l = k.legal;
        std::sort(want_l.begin(), want_l.end());
        c.check(notations(seqs) == want_l, std::string(k.name) + ": legal sequences, expected " +
                                               join(want_l) + ", got " + join(notations(seqs)));
        std::vector<std::string> caps;
        for (const auto& s : seqs) {
            std::string t;
            for (int i = 0; i < s.length; ++i) {
                if (i) t += ',';
                t += std::to_string(s.captured[static_cast<std::size_t>(i)]);
            }
            caps.push_back(t);
        }
        std::sort(caps.begin(), caps.end());
        auto want_k = k.captured;
        std::sort(want_k.begin(), want_k.end());
        c.check(caps == want_k, std::string(k.name) + ": captured pieces, in order");
    }
    // E13: the sequences with 4 captures (the maximum) are P1 and P2; the one
    // to execute is P1 (R4), and both give the same position.
    {
        const Position p = must_parse("W:WK27:B1,14,15,22,K23");
        complete_capture_sequences(p, seqs);
        std::vector<std::string> four;
        int max_n = 0;
        for (const auto& s : seqs) max_n = std::max(max_n, s.N());
        for (const auto& s : seqs)
            if (s.N() == 4) four.push_back(s.notation());
        std::sort(four.begin(), four.end());
        c.check(max_n == 4, "E13: maximum N is 4");
        c.check(four == std::vector<std::string>{"27x18x11x20x27", "27x20x11x18x27"},
                "E13: P1 and P2 are the 4-capture sequences, got " + join(four));
        keep_legal(seqs);
        c.check(notations(seqs) == std::vector<std::string>{"27x20x11x18x27"},
                "E13: legal sequence is P1, got " + join(notations(seqs)));
    }
    // Keys stated in REGOLE.md: E10 K = (2, 1, 1, 10) for both sequences.
    {
        complete_capture_sequences(must_parse("W:WK31:B18,20,K27,K28"), seqs);
        bool ok = seqs.size() == 2;
        for (const auto& s : seqs) ok = ok && s.N() == 2 && s.Q() == 1 && s.D() == 1 && s.V(0) == 1 && s.V(1) == 0;
        c.check(ok, "E10: both keys are (2,1,1,10)");
    }
}

// REGOLE.md 5.3: KKp beats KpK, KpK beats pKK; R1..R3 ordering.
void test_comparator(Checker& c) {
    auto make = [](Piece mover, std::initializer_list<int> v) {
        CaptureSequence s;
        s.origin = 30;
        s.mover = mover;
        for (int x : v) {
            s.captured_piece[static_cast<std::size_t>(s.length)] = x ? Piece::BlackKing : Piece::BlackMan;
            s.length += 1;
        }
        return s;
    };
    const auto K = Piece::WhiteKing;
    const auto M = Piece::WhiteMan;
    c.check(beats(make(K, {1, 1, 0}), make(K, {1, 0, 1})), "R4: KKp beats KpK");
    c.check(!beats(make(K, {1, 0, 1}), make(K, {1, 1, 0})), "R4: KpK does not beat KKp");
    c.check(beats(make(K, {1, 0, 1}), make(K, {0, 1, 1})), "R4: KpK beats pKK");
    c.check(beats(make(K, {1, 0, 0}), make(K, {0, 1, 0})), "R4: Kpp beats pKp");
    c.check(beats(make(K, {0, 1, 1}), make(K, {1, 0, 0})), "R3 before R4");
    c.check(beats(make(K, {0, 0}), make(M, {0, 0})), "R2: king beats man at equal N");
    c.check(beats(make(M, {0, 0, 0}), make(K, {1, 1})), "R1 before R2 and R3");
    c.check(!beats(make(K, {1, 0}), make(K, {1, 0})), "R5: equal keys");
    c.check(!beats(make(M, {0}), make(M, {0})), "R5: equal keys (men)");
}

// Literal definition of REGOLE.md 5.2 point 3 (quadratic), used to cross-check keep_legal.
std::vector<std::string> legal_by_definition(const std::vector<CaptureSequence>& all) {
    std::vector<std::string> out;
    for (std::size_t i = 0; i < all.size(); ++i) {
        bool beaten = false;
        for (std::size_t j = 0; j < all.size(); ++j)
            if (j != i && beats(all[j], all[i])) beaten = true;
        if (!beaten) out.push_back(all[i].notation());
    }
    std::sort(out.begin(), out.end());
    return out;
}

bool man_on_own_promotion_row(const Position& p) {
    for (int n = 1; n <= 4; ++n)
        if (p.board[static_cast<std::size_t>(n - 1)] == Piece::WhiteMan) return true;
    for (int n = 29; n <= 32; ++n)
        if (p.board[static_cast<std::size_t>(n - 1)] == Piece::BlackMan) return true;
    return false;
}

// Random valid positions: successors are valid, never contain a white man on
// 1..4 nor a black man on 29..32, have the opposite side to move, have no
// duplicates, round-trip through FEN; keep_legal agrees with the definition.
void test_random(Checker& c) {
    std::mt19937 rng(12345);
    Generator g;
    std::vector<Position> succ;
    std::vector<CaptureSequence> seqs;
    int bad_valid = 0, bad_promo = 0, bad_side = 0, bad_dup = 0, bad_fen = 0, bad_legal = 0, bad_mat = 0;
    std::size_t max_succ = 0;
    for (int iter = 0; iter < 20000; ++iter) {
        Position p;
        const int density = 1 + static_cast<int>(rng() % 9);  // 10%..90% occupied
        for (int n = 1; n <= 32; ++n) {
            if (static_cast<int>(rng() % 10) >= density) continue;
            Piece q = static_cast<Piece>(1 + rng() % 4);
            if (q == Piece::WhiteMan && n <= 4) q = Piece::WhiteKing;
            if (q == Piece::BlackMan && n >= 29) q = Piece::BlackKing;
            p.board[static_cast<std::size_t>(n - 1)] = q;
        }
        p.to_move = (rng() % 2) ? Side::White : Side::Black;
        Position back;
        if (!parse_fen(to_fen(p), back) || !(back == p)) ++bad_fen;

        g.successors(p, succ);
        max_succ = std::max(max_succ, succ.size());
        auto fens = sorted_fens(succ);
        if (std::adjacent_find(fens.begin(), fens.end()) != fens.end()) ++bad_dup;
        int own_before = 0, opp_before = 0;
        for (Piece q : p.board) {
            own_before += belongs_to(q, p.to_move);
            opp_before += belongs_to(q, opponent(p.to_move));
        }
        for (const Position& q : succ) {
            if (!validate(q)) ++bad_valid;
            if (man_on_own_promotion_row(q)) ++bad_promo;
            if (q.to_move != opponent(p.to_move)) ++bad_side;
            int own = 0, opp = 0;
            for (Piece x : q.board) {
                own += belongs_to(x, p.to_move);
                opp += belongs_to(x, opponent(p.to_move));
            }
            if (own != own_before || opp > opp_before) ++bad_mat;
        }
        complete_capture_sequences(p, seqs);
        const auto by_def = legal_by_definition(seqs);
        keep_legal(seqs);
        if (notations(seqs) != by_def) ++bad_legal;
    }
    c.check(bad_fen == 0, "random: FEN round trip");
    c.check(bad_valid == 0, "random: successors are valid");
    c.check(bad_promo == 0, "random: no white man on 1-4, no black man on 29-32");
    c.check(bad_side == 0, "random: side to move alternates");
    c.check(bad_dup == 0, "random: no duplicate successors");
    c.check(bad_mat == 0, "random: material of the mover is kept, opponent never grows");
    c.check(bad_legal == 0, "random: keep_legal equals the literal definition of 5.2");
    c.log() << "  random positions: max successors seen = " << max_succ << '\n';
}

// Walks the game tree from the initial position and from every example to a
// small depth: no successor ever has a man on its own promotion row.
void test_tree_walk(Checker& c) {
    Generator g;
    int bad = 0;
    std::uint64_t visited = 0;
    std::vector<std::vector<Position>> levels(8);
    auto walk = [&](auto&& self, const Position& p, int depth) -> void {
        ++visited;
        if (!validate(p) || man_on_own_promotion_row(p)) ++bad;
        if (depth == 0) return;
        auto& succ = levels[static_cast<std::size_t>(depth)];
        g.successors(p, succ);
        for (const Position& q : succ) self(self, q, depth - 1);
    };
    walk(walk, initial_position(), 6);
    for (const Example& e : examples()) walk(walk, must_parse(e.fen), 5);
    c.check(bad == 0, "tree walk: no man ever on its own promotion row");
    c.log() << "  tree walk: " << visited << " positions checked\n";
}

void test_perft_small(Checker& c) {
    std::uint64_t n = 0;
    const Position start = initial_position();
    c.check(perft(start, 0, n) && n == 1, "perft depth 0 is 1");
    c.check(perft(start, 1, n) && n == 7, "perft depth 1 of the initial position is 7 (E1)");
    c.check(perft(must_parse("W:W30:BK26,K27"), 1, n) && n == 0, "perft of a position without moves");
    c.check(perft(must_parse("W:W30:BK26,K27"), 0, n) && n == 1, "perft depth 0 without moves");
    c.check(!perft(start, -1, n), "negative depth refused");
}

}  // namespace

int run_selftest(std::ostream& log) {
    Checker c(log);
    try {
        log << "neighbour table\n";
        test_neighbour_table(c);
        log << "FEN\n";
        test_fen(c);
        log << "examples E1-E16 (successors)\n";
        test_examples(c);
        log << "examples (capture sequences)\n";
        test_sequences(c);
        log << "comparator\n";
        test_comparator(c);
        log << "random positions\n";
        test_random(c);
        log << "tree walk\n";
        test_tree_walk(c);
        log << "perft\n";
        test_perft_small(c);
    } catch (const std::exception& e) {
        c.check(false, std::string("exception: ") + e.what());
    }
    log << c.checks() << " checks, " << c.failures() << " failures\n";
    return c.failures();
}

}  // namespace dv
