// FEN parsing and printing (INTERFACCIA_CLI.md section 1).
#include <string>
#include <string_view>

#include "dama/core.hpp"
#include "geometry.hpp"

namespace dama {

namespace {

// Whitespace allowed around the whole string (INTERFACCIA_CLI.md 1).
inline bool is_space(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

std::string_view trim(std::string_view s) {
    while (!s.empty() && is_space(s.front())) s.remove_prefix(1);
    while (!s.empty() && is_space(s.back())) s.remove_suffix(1);
    return s;
}

// Parses a (possibly empty) piece list: item (',' item)*, item = ['K'] number,
// number = 1..32 in decimal without leading zeros. Nothing else is allowed, in
// particular no whitespace.
bool parse_list(std::string_view s, Bitboard& pieces, Bitboard& kings, Bitboard& all, std::string& err) {
    if (s.empty()) return true;  // empty list
    std::size_t i = 0;
    for (;;) {
        bool king = false;
        if (i < s.size() && s[i] == 'K') {
            king = true;
            ++i;
        }
        const std::size_t start = i;
        unsigned v = 0;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') {
            if (v < 1000) v = v * 10 + unsigned(s[i] - '0');
            ++i;
        }
        if (i == start) {
            err = "square number expected";
            return false;
        }
        if (s[start] == '0') {
            err = "square number with a leading zero (or zero)";
            return false;
        }
        if (v < 1 || v > 32) {
            err = "square out of range 1-32";
            return false;
        }
        const Bitboard b = Bitboard(1) << (v - 1);
        if (all & b) {
            err = "two pieces on square " + std::to_string(v);
            return false;
        }
        all |= b;
        pieces |= b;
        if (king) kings |= b;
        if (i == s.size()) return true;
        if (s[i] != ',') {
            err = "unexpected character in piece list";
            return false;
        }
        ++i;
    }
}

}  // namespace

// Accepted input (INTERFACCIA_CLI.md 1):
//   ws* ( F | '[FEN "' F '"]' ) ws*        F = fen, optionally followed by one '.'
//   fen = ('W' | 'B') ':W' list ':B' list
// Everything else is rejected: lower case, the black list first, any space
// inside the FEN (or inside the wrapper other than the one after "FEN"),
// leading zeros, repeated squares, men on their promotion row.
bool parse_fen(std::string_view text, Position& out, std::string* error) {
    auto fail = [&](const std::string& why) {
        if (error) *error = why;
        return false;
    };
    std::string_view s = trim(text);
    // Optional [FEN "..."] wrapper, written exactly like that.
    if (!s.empty() && s.front() == '[') {
        constexpr std::string_view open = "[FEN \"", close = "\"]";
        if (s.size() < open.size() + close.size() || s.substr(0, open.size()) != open ||
            s.substr(s.size() - close.size()) != close)
            return fail("bad [FEN \"...\"] wrapper");
        s = s.substr(open.size(), s.size() - open.size() - close.size());
    }
    // Optional final dot.
    if (!s.empty() && s.back() == '.') s.remove_suffix(1);
    if (s.empty()) return fail("empty FEN");

    Position p{0, 0, 0, WHITE};
    if (s[0] == 'W')
        p.side = WHITE;
    else if (s[0] == 'B')
        p.side = BLACK;
    else
        return fail("side to move must be W or B");
    if (s.substr(1, 2) != ":W") return fail("expected ':W' (white piece list)");
    s.remove_prefix(3);
    const std::size_t colon = s.find(':');
    if (colon == std::string_view::npos) return fail("expected ':B' (black piece list)");
    const std::string_view white_list = s.substr(0, colon);
    s.remove_prefix(colon + 1);
    if (s.empty() || s[0] != 'B') return fail("expected ':B' (black piece list)");
    const std::string_view black_list = s.substr(1);
    if (black_list.find(':') != std::string_view::npos) return fail("trailing characters");
    Bitboard all = 0;
    std::string err;
    if (!parse_list(white_list, p.white, p.kings, all, err)) return fail(err);
    if (!parse_list(black_list, p.black, p.kings, all, err)) return fail(err);
    if (p.white & ~p.kings & geo::PROMO_WHITE) return fail("white man on squares 1-4");
    if (p.black & ~p.kings & geo::PROMO_BLACK) return fail("black man on squares 29-32");
    out = p;
    return true;
}

std::string to_fen(const Position& p) {
    std::string s;
    s.reserve(120);
    s += p.side == WHITE ? 'W' : 'B';
    auto list = [&](char tag, Bitboard pieces) {
        s += ':';
        s += tag;
        bool first = true;
        for (int i = 0; i < 32; ++i) {
            const Bitboard b = Bitboard(1) << i;
            if (!(pieces & b)) continue;
            if (!first) s += ',';
            first = false;
            if (p.kings & b) s += 'K';
            s += std::to_string(i + 1);
        }
    };
    list('W', p.white);
    list('B', p.black);
    return s;
}

}  // namespace dama
