// FEN parsing and printing (INTERFACCIA_CLI.md 1, REGOLE.md 7.3).
//
// Grammar accepted after removing the optional wrapper and final dot:
//   fen   := side ':' 'W' list ':' 'B' list
//   side  := 'W' | 'B'
//   list  := empty | item (',' item)*
//   item  := ['K'] number          number = 1..32, decimal, no leading zero
// Nothing else is accepted (no inner spaces, no lowercase, no empty items).
#include "dama_verify/rules.hpp"

#include <array>
#include <initializer_list>
#include <string>
#include <string_view>

namespace dv {

namespace {

bool is_space(char ch) { return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n'; }

std::string_view trim(std::string_view s) {
    while (!s.empty() && is_space(s.front())) s.remove_prefix(1);
    while (!s.empty() && is_space(s.back())) s.remove_suffix(1);
    return s;
}

bool set_error(std::string* error, const std::string& why) {
    if (error != nullptr) *error = why;
    return false;
}

// Strips `[FEN "..."]` if present. The wrapper must be written exactly like
// that: one space after FEN, no space inside the quotes or before the `]`
// (a space inside the quotes would be a space inside the FEN). Returns false
// on a malformed wrapper.
bool strip_wrapper(std::string_view& s, std::string* error) {
    if (s.empty() || s.front() != '[') return true;
    constexpr std::string_view kOpen = "[FEN \"";
    constexpr std::string_view kClose = "\"]";
    if (s.size() < kOpen.size() + kClose.size() || s.substr(0, kOpen.size()) != kOpen ||
        s.substr(s.size() - kClose.size()) != kClose) {
        return set_error(error, "involucro [FEN \"...\"] malformato");
    }
    s = s.substr(kOpen.size(), s.size() - kOpen.size() - kClose.size());
    return true;
}

// Parses one piece list into `p` for colour `white`. `s` is the text of the
// list only (between the colour letter and the next ':' or the end).
bool parse_list(std::string_view s, bool white, Position& p, std::array<bool, kSquares + 1>& used,
                std::string* error) {
    if (s.empty()) return true;  // an empty list is allowed
    std::size_t i = 0;
    while (true) {
        bool king = false;
        if (i < s.size() && s[i] == 'K') {
            king = true;
            ++i;
        }
        const std::size_t start = i;
        int value = 0;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') {
            if (i - start >= 2) return set_error(error, "numero di casella fuori da 1-32");
            value = value * 10 + (s[i] - '0');
            ++i;
        }
        const std::size_t digits = i - start;
        if (digits == 0) return set_error(error, "atteso un numero di casella");
        if (digits == 2 && s[start] == '0') return set_error(error, "numero di casella con zero iniziale");
        if (value < 1 || value > kSquares) return set_error(error, "numero di casella fuori da 1-32");
        if (used[static_cast<std::size_t>(value)]) {
            return set_error(error, "due pezzi sulla casella " + std::to_string(value));
        }
        used[static_cast<std::size_t>(value)] = true;
        Piece piece;
        if (white) {
            piece = king ? Piece::WhiteKing : Piece::WhiteMan;
        } else {
            piece = king ? Piece::BlackKing : Piece::BlackMan;
        }
        p.board[static_cast<std::size_t>(value - 1)] = piece;
        if (i == s.size()) return true;
        if (s[i] != ',') return set_error(error, std::string("carattere inatteso '") + s[i] + "'");
        ++i;
        if (i == s.size()) return set_error(error, "virgola finale");
    }
}

}  // namespace

bool parse_fen(std::string_view text, Position& out, std::string* error) {
    std::string_view s = trim(text);
    if (!strip_wrapper(s, error)) return false;
    if (!s.empty() && s.back() == '.') s.remove_suffix(1);  // one final dot (REGOLE.md 7.3)

    Position p;
    if (s.size() < 5) return set_error(error, "FEN troppo corta");
    if (s[0] == 'W') {
        p.to_move = Side::White;
    } else if (s[0] == 'B') {
        p.to_move = Side::Black;
    } else {
        return set_error(error, "tratto deve essere W o B");
    }
    if (s[1] != ':' || s[2] != 'W') return set_error(error, "atteso ':W' dopo il tratto");
    const std::string_view rest = s.substr(3);
    const std::size_t colon = rest.find(':');
    if (colon == std::string_view::npos) return set_error(error, "manca la lista ':B'");
    const std::string_view white_list = rest.substr(0, colon);
    const std::string_view after = rest.substr(colon + 1);
    if (after.empty() || after[0] != 'B') return set_error(error, "atteso ':B' dopo la lista dei bianchi");
    const std::string_view black_list = after.substr(1);
    if (black_list.find(':') != std::string_view::npos) return set_error(error, "':' in eccesso");

    std::array<bool, kSquares + 1> used{};
    if (!parse_list(white_list, true, p, used, error)) return false;
    if (!parse_list(black_list, false, p, used, error)) return false;
    if (!validate(p, error)) return false;
    out = p;
    return true;
}

std::string to_fen(const Position& p) {
    if (!validate(p)) return "INVALID";
    std::string s;
    s += (p.to_move == Side::White) ? 'W' : 'B';
    for (const Side colour : {Side::White, Side::Black}) {
        s += ':';
        s += (colour == Side::White) ? 'W' : 'B';
        bool first = true;
        for (int n = 1; n <= kSquares; ++n) {  // increasing square order
            const Piece q = p.board[static_cast<std::size_t>(n - 1)];
            if (!belongs_to(q, colour)) continue;
            if (!first) s += ',';
            first = false;
            if (is_king(q)) s += 'K';
            s += std::to_string(n);
        }
    }
    return s;
}

}  // namespace dv
