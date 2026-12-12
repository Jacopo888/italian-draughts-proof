// FORMATO_EGDB.md 5.1: the .idx1 text files.
//
// The DLL reads them with fscanf (A8). This parser accepts a strict subset of
// what fscanf would accept -- exactly the syntax found in the real 2..8 piece
// files -- and rejects everything else (see README ".idx1 syntax accepted").
// In particular it rejects numbers with leading zeros: fscanf("%i") of the
// DLL would read "010" as octal 8.
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <string>

namespace egdb_raw::format {

namespace {

class Cursor {
public:
    Cursor(std::string_view text, const std::string& name) : t_(text), name_(name) {}

    [[noreturn]] void fail(const std::string& what) const {
        throw FormatError(name_ + ", line " + std::to_string(line_) + ": " + what);
    }
    bool at_end() const { return pos_ == t_.size(); }
    int line() const { return line_; }
    char peek() const { return at_end() ? '\0' : t_[pos_]; }

    void expect(char c) {
        if (peek() != c) fail(std::string("expected '") + c + "'" + found());
        ++pos_;
    }
    void expect(std::string_view s) {
        if (t_.substr(pos_, s.size()) != s) fail("expected '" + std::string(s) + "'" + found());
        pos_ += s.size();
    }
    // Decimal number: "0" or [1-9][0-9]*, value <= max.
    std::uint64_t number(std::uint64_t max, const char* what) {
        const std::size_t start = pos_;
        std::uint64_t v = 0;
        while (!at_end() && t_[pos_] >= '0' && t_[pos_] <= '9') {
            v = v * 10 + static_cast<std::uint64_t>(t_[pos_] - '0');
            ++pos_;
        }
        const std::size_t len = pos_ - start;
        if (len == 0) fail(std::string("expected a decimal number (") + what + ")" + found());
        if (len > 1 && t_[start] == '0') fail(std::string("number with a leading zero (") + what + ")");
        if (len > 12) fail(std::string("number too long (") + what + ")");
        if (v > max) fail(std::string(what) + " = " + std::to_string(v) + " out of range (max " + std::to_string(max) + ")");
        return v;
    }
    // Line terminator: CR LF or LF.
    void end_of_line() {
        if (peek() == '\r') ++pos_;
        if (peek() != '\n') fail("expected end of line" + found());
        ++pos_;
        ++line_;
    }
    char get() {
        if (at_end()) fail("unexpected end of file");
        return t_[pos_++];
    }
    std::string found() const {
        if (at_end()) return ", found end of file";
        const unsigned char c = static_cast<unsigned char>(t_[pos_]);
        if (c >= 0x20 && c < 0x7f) return std::string(", found '") + static_cast<char>(c) + "'";
        return ", found byte " + std::to_string(c);
    }

private:
    std::string_view t_;
    const std::string& name_;
    std::size_t pos_ = 0;
    int line_ = 1;
};

}  // namespace

std::vector<IdxEntry> parse_idx1(std::string_view text, const std::string& name) {
    std::vector<IdxEntry> out;
    std::uint64_t sub_size = 0;  // positions of the subslice of the last data BASE line (out.back())
    Cursor c(text, name);
    if (c.at_end()) c.fail("empty file");
    while (!c.at_end()) {
        // A line is either a BASE line or a continuation line of the previous data BASE line.
        if (c.peek() != 'B') {
            if (out.empty() || out.back().single != kNotSingleValue) {
                c.fail("expected 'BASE'" + c.found());
            }
            IdxEntry& e = out.back();
            const std::uint64_t idx = c.number(0xFFFFFFFFu, "block first index");
            c.expect(',');
            const std::uint64_t cat = c.number(255, "catalog");
            c.expect(',');
            const std::uint64_t vm = c.number(255, "vmap");
            c.end_of_line();
            if (idx <= e.indices.back()) c.fail("block first index not increasing");
            if (idx >= sub_size) c.fail("block first index beyond the subslice size " + std::to_string(sub_size));
            if (cat >= 30) c.fail("catalog " + std::to_string(cat) + " >= 30");
            if (!vmap_is_permutation(static_cast<std::uint8_t>(vm))) c.fail("vmap " + std::to_string(vm) + " is not a permutation");
            e.indices.push_back(static_cast<std::uint32_t>(idx));
            e.catalog.push_back(static_cast<std::uint8_t>(cat));
            e.vmap.push_back(static_cast<std::uint8_t>(vm));
            continue;
        }
        IdxEntry e;
        e.line = c.line();
        c.expect("BASE");
        e.material.bm = static_cast<int>(c.number(kMaxPerSide, "black men"));
        c.expect(',');
        e.material.bk = static_cast<int>(c.number(kMaxPerSide, "black kings"));
        c.expect(',');
        e.material.wm = static_cast<int>(c.number(kMaxPerSide, "white men"));
        c.expect(',');
        e.material.wk = static_cast<int>(c.number(kMaxPerSide, "white kings"));
        c.expect(',');
        const std::uint64_t sub = c.number(0xFFFFFFFFu, "subslice");
        c.expect(',');
        const char col = c.get();
        if (col == 'b') e.color = Color::Black;
        else if (col == 'w') e.color = Color::White;
        else c.fail(std::string("colour must be 'b' or 'w'"));
        c.expect(':');

        const Material& m = e.material;
        const int nb = m.bm + m.bk, nw = m.wm + m.wk;
        if (nb < 1 || nw < 1 || nb > kMaxPerSide || nw > kMaxPerSide) c.fail("material outside 1..5 pieces per side");
        if (needs_reversal(m, e.color)) c.fail("slice and colour not in normalised form (FORMATO 3.3)");
        if (sub >= num_subslices(m)) {
            c.fail("subslice " + std::to_string(sub) + " >= number of subslices " + std::to_string(num_subslices(m)));
        }
        e.subslice = static_cast<std::uint32_t>(sub);

        const char first = c.peek();
        if (first >= '0' && first <= '9') {
            e.first_block = c.number(0xFFFFFFFFu, "first block");
            c.expect('/');
            e.startbyte = static_cast<std::uint32_t>(c.number(kBlock - 1, "startbyte"));
            c.expect(',');
            const std::uint64_t cat = c.number(255, "catalog");
            c.expect(',');
            const std::uint64_t vm = c.number(255, "vmap");
            c.end_of_line();
            if (cat >= 30) c.fail("catalog " + std::to_string(cat) + " >= 30");
            if (!vmap_is_permutation(static_cast<std::uint8_t>(vm))) c.fail("vmap " + std::to_string(vm) + " is not a permutation");
            e.single = kNotSingleValue;
            sub_size = std::min<std::uint64_t>(kSubslice, slice_size(m) - sub * kSubslice);
            e.indices.push_back(0);
            e.catalog.push_back(static_cast<std::uint8_t>(cat));
            e.vmap.push_back(static_cast<std::uint8_t>(vm));
        } else {
            const char v = c.get();
            switch (v) {
                case '+': e.single = 1; break;  // WIN
                case '-': e.single = 2; break;  // LOSS
                case '=': e.single = 3; break;  // DRAW
                case '.': e.single = 0; break;  // UNKNOWN
                default: c.fail("bad single value line");
            }
            c.end_of_line();
        }
        out.push_back(std::move(e));
    }
    return out;
}

}  // namespace egdb_raw::format
