#include "fen.hpp"

namespace egdb_raw::fen {

namespace {

bool is_space(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

bool fail(std::string* error, const std::string& why) {
    if (error) *error = why;
    return false;
}

// One list "<n>,K<n>,..." (possibly empty) into the colour mask and kings.
bool parse_list(std::string_view s, std::uint32_t& colour, std::uint32_t& kings, std::uint32_t& used, std::string* error) {
    if (s.empty()) return true;
    std::size_t i = 0;
    for (;;) {
        bool king = false;
        if (i < s.size() && s[i] == 'K') {
            king = true;
            ++i;
        }
        const std::size_t start = i;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
        const std::size_t len = i - start;
        if (len == 0 || len > 2) return fail(error, "bad square number");
        if (len == 2 && s[start] == '0') return fail(error, "leading zero");
        const int sq = len == 1 ? s[start] - '0' : (s[start] - '0') * 10 + (s[start + 1] - '0');
        if (sq < 1 || sq > 32) return fail(error, "square outside 1..32");
        const std::uint32_t bit = std::uint32_t{1} << square_to_bit(sq);
        if (used & bit) return fail(error, "square " + std::to_string(sq) + " repeated");
        used |= bit;
        colour |= bit;
        if (king) kings |= bit;
        if (i == s.size()) return true;
        if (s[i] != ',') return fail(error, "unexpected character in a list");
        ++i;
    }
}

}  // namespace

bool parse(std::string_view text, Position& out, std::string* error) {
    while (!text.empty() && is_space(text.front())) text.remove_prefix(1);
    while (!text.empty() && is_space(text.back())) text.remove_suffix(1);
    if (text.size() >= 8 && text.substr(0, 6) == "[FEN \"" && text.substr(text.size() - 2) == "\"]") {
        text = text.substr(6, text.size() - 8);
    }
    if (!text.empty() && text.back() == '.') text.remove_suffix(1);
    // <W|B>:W<list>:B<list>
    if (text.size() < 5 || (text[0] != 'W' && text[0] != 'B') || text[1] != ':' || text[2] != 'W') {
        return fail(error, "expected '<W|B>:W...:B...'");
    }
    const std::size_t colon = text.find(':', 3);
    if (colon == std::string_view::npos || colon + 1 >= text.size() || text[colon + 1] != 'B') {
        return fail(error, "expected ':B' after the white list");
    }
    Position p;
    p.to_move = text[0] == 'W' ? Color::White : Color::Black;
    std::uint32_t used = 0;
    if (!parse_list(text.substr(3, colon - 3), p.white, p.kings, used, error)) return false;
    if (!parse_list(text.substr(colon + 2), p.black, p.kings, used, error)) return false;
    std::string why;
    if (!is_valid(p, &why)) return fail(error, why);
    out = p;
    return true;
}

std::string format(const Position& p) {
    auto list = [&](std::uint32_t colour) {
        std::string s;
        for (int sq = 1; sq <= 32; ++sq) {
            const std::uint32_t bit = std::uint32_t{1} << square_to_bit(sq);
            if (!(colour & bit)) continue;
            if (!s.empty()) s += ',';
            if (p.kings & bit) s += 'K';
            s += std::to_string(sq);
        }
        return s;
    };
    return std::string(p.to_move == Color::White ? "W" : "B") + ":W" + list(p.white) + ":B" + list(p.black);
}

}  // namespace egdb_raw::fen
