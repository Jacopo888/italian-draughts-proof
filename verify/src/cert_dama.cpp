// Dama instance (CERTIFICATI.md 1.3): nodes are positions, keys are the
// 13-byte keys of 5.5.2, succ(q) is dv::Generator::successors sorted by key,
// the oracle is the predicate foglia(q) of 3.3 over a raw reader of 3.2.
// The fake table of 3.5 (format 5.4) is the only raw reader in phase 2.
#include "dama_verify/cert.hpp"

#include <algorithm>

namespace dv::cert {

// ------------------------------------------------------------ keys (5.5.2)
namespace {

std::uint32_t square_bit(int n) { return std::uint32_t{1} << (n - 1); }  // square n -> 2^(n-1)

void put_u32(NodeKey& k, std::size_t at, std::uint32_t v) {
    k[at] = static_cast<char>(v >> 24);
    k[at + 1] = static_cast<char>(v >> 16);
    k[at + 2] = static_cast<char>(v >> 8);
    k[at + 3] = static_cast<char>(v);
}

std::uint32_t get_u32(const NodeKey& k, std::size_t at) {
    auto b = [&](std::size_t i) { return std::uint32_t{static_cast<unsigned char>(k[i])}; };
    return (b(at) << 24) | (b(at + 1) << 16) | (b(at + 2) << 8) | b(at + 3);
}

}  // namespace

NodeKey encode_key(const Position& p) {
    std::uint32_t white = 0, black = 0, kings = 0;
    for (int n = 1; n <= kSquares; ++n) {
        const Piece q = p.board[static_cast<std::size_t>(n - 1)];
        if (is_white(q)) white |= square_bit(n);
        if (is_black(q)) black |= square_bit(n);
        if (is_king(q)) kings |= square_bit(n);
    }
    NodeKey k(13, '\0');
    k[0] = static_cast<char>(p.to_move == Side::White ? 0 : 1);
    put_u32(k, 1, white);
    put_u32(k, 5, black);
    put_u32(k, 9, kings);
    return k;
}

bool decode_key(const NodeKey& key, Position& out) {
    if (key.size() != 13) return false;
    const auto side = static_cast<unsigned char>(key[0]);
    const std::uint32_t white = get_u32(key, 1);
    const std::uint32_t black = get_u32(key, 5);
    const std::uint32_t kings = get_u32(key, 9);
    if (side > 1) return false;                        // tratto in {0, 1}
    if ((white & black) != 0) return false;            // bianchi and neri disjoint
    if ((kings & ~(white | black)) != 0) return false;  // dame within the pieces
    const std::uint32_t men = ~kings;
    const std::uint32_t row_1_4 = 0x0000000Fu;          // squares 1..4
    const std::uint32_t row_29_32 = 0xF0000000u;        // squares 29..32
    if ((white & men & row_1_4) != 0) return false;     // no white man on 1..4
    if ((black & men & row_29_32) != 0) return false;   // no black man on 29..32
    Position p;
    p.to_move = side == 0 ? Side::White : Side::Black;
    for (int n = 1; n <= kSquares; ++n) {
        const std::uint32_t b = square_bit(n);
        Piece q = Piece::Empty;
        if ((white & b) != 0) q = (kings & b) != 0 ? Piece::WhiteKing : Piece::WhiteMan;
        if ((black & b) != 0) q = (kings & b) != 0 ? Piece::BlackKing : Piece::BlackMan;
        p.board[static_cast<std::size_t>(n - 1)] = q;
    }
    if (!validate(p)) return false;  // same validity as INTERFACCIA_CLI.md (redundant check)
    out = p;
    return true;
}

namespace {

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

// ------------------------------------------------------------ instance
class DamaInstance final : public Instance {
public:
    explicit DamaInstance(std::unique_ptr<RawReader> db) : db_(std::move(db)) {}

    bool is_dama() const override { return true; }

    // A node in text is a FEN in canonical form (5.3): it must parse and be
    // printed back identically.
    bool parse_node(std::string_view text, NodeKey& key) const override {
        Position p;
        if (!parse_fen(text, p)) return false;
        if (to_fen(p) != text) return false;
        key = encode_key(p);
        return true;
    }

    bool valid_key(const NodeKey& key) const override {
        Position p;
        return decode_key(key, p);
    }

    std::string show(const NodeKey& key) const override {
        Position p;
        if (!decode_key(key, p)) return "-";
        return to_fen(p);
    }

    Player side(const NodeKey& key) const override { return position(key).to_move == Side::White ? Player::W : Player::B; }

    void successors(const NodeKey& key, std::vector<NodeKey>& out) override {
        std::string error;
        if (!generator_.successors(position(key), succ_, &error)) fail("E_INTERNO", "-", "generatore: " + error);
        out.clear();
        for (const Position& s : succ_) out.push_back(encode_key(s));
        std::sort(out.begin(), out.end(), key_less);  // order of 1.3
        if (std::adjacent_find(out.begin(), out.end()) != out.end()) {
            fail("E_INTERNO", "-", "il generatore ha prodotto un successore ripetuto");
        }
    }

    // foglia(q) of 3.3; step 1 (succ(q) non-empty) is done by the caller.
    LeafAnswer leaf(const NodeKey& key) override {
        const Position q = position(key);
        LeafAnswer a;
        // Step 2: the side to move has no capture.
        complete_capture_sequences(q, seqs_);
        if (!seqs_.empty()) {
            a.reason = "chi muove ha una presa";
            return a;
        }
        // Step 3: the other side would have no capture if it were to move.
        Position flipped = q;
        flipped.to_move = opponent(q.to_move);
        complete_capture_sequences(flipped, seqs_);
        if (!seqs_.empty()) {
            a.reason = "l'altro giocatore avrebbe una presa";
            return a;
        }
        // Step 4: each player has at least one piece.
        const Material m = material_of(q);
        if (m.white_men + m.white_kings == 0 || m.black_men + m.black_kings == 0) {
            a.reason = "un giocatore non ha pezzi";
            return a;
        }
        if (!db_) {
            a.reason = "nessun database caricato";
            return a;
        }
        // Step 5: copre(material, tratto).
        if (!db_->covers(m, side(key))) {
            a.reason = "materiale o tratto non coperto";
            return a;
        }
        // Step 6: the stored value is known. valore() is called only here.
        const RawValue v = db_->value(q);
        if (v == RawValue::Sconosciuto) {
            a.reason = "valore sconosciuto";
            return a;
        }
        a.leaf = true;
        a.value = v == RawValue::V ? Value::V : (v == RawValue::P ? Value::P : Value::S);
        a.certified = db_->loss_certified(q);
        return a;
    }

    DbIdentity loaded_db() const override { return db_ ? db_->identity() : DbIdentity{}; }

private:
    Position position(const NodeKey& key) const {
        Position p;
        if (!decode_key(key, p)) fail("E_INTERNO", "-", "chiave non valida passata all'istanza");
        return p;
    }

    std::unique_ptr<RawReader> db_;
    Generator generator_;
    std::vector<Position> succ_;
    std::vector<CaptureSequence> seqs_;
};

// ------------------------------------------------------------ fake table
//   TABELLA-FINTA 1
//   copertura <n>
//   <fen canonico> <V|P|S|?> [cert]
//   fine
class FakeTable final : public RawReader {
public:
    explicit FakeTable(std::string_view bytes) {
        identity_.kind = DbKind::Finta;
        identity_.hash = sha256(normalize_crlf(bytes));  // 3.5, 5.1
        const std::vector<TextLine> lines = split_text_lines(bytes);
        auto bad = [](const TextLine& l, const std::string& why) {
            usage_error("tabella finta, riga " + std::to_string(l.number) + ": " + why);
        };
        for (const TextLine& l : lines) {
            if (!l.error.empty()) bad(l, l.error);
        }
        if (lines.size() < 3) usage_error("tabella finta troncata");
        if (lines[0].tokens != std::vector<std::string>{"TABELLA-FINTA", "1"}) bad(lines[0], "atteso 'TABELLA-FINTA 1'");
        const auto& c = lines[1].tokens;
        if (c.size() != 2 || c[0] != "copertura" || c[1].empty() || c[1].size() > 9 ||
            c[1].find_first_not_of("0123456789") != std::string::npos || (c[1].size() > 1 && c[1][0] == '0')) {
            bad(lines[1], "atteso 'copertura <n>'");
        }
        coverage_ = std::stoi(c[1]);
        bool ended = false;
        for (std::size_t i = 2; i < lines.size(); ++i) {
            const auto& t = lines[i].tokens;
            if (ended) bad(lines[i], "testo dopo 'fine'");
            if (t[0] == "fine" && t.size() == 1) {
                ended = true;
                continue;
            }
            if (t.size() < 2 || t.size() > 3) bad(lines[i], "attesa '<fen> <V|P|S|?> [cert]'");
            Position p;
            if (!parse_fen(t[0], p) || to_fen(p) != t[0]) bad(lines[i], "FEN non valido o non canonico: " + t[0]);
            Entry e;
            if (t[1] == "V") {
                e.value = RawValue::V;
            } else if (t[1] == "P") {
                e.value = RawValue::P;
            } else if (t[1] == "S") {
                e.value = RawValue::S;
            } else if (t[1] == "?") {
                e.value = RawValue::Sconosciuto;
            } else {
                bad(lines[i], "valore non valido: " + t[1]);
            }
            if (t.size() == 3) {
                if (t[2] != "cert") bad(lines[i], "atteso 'cert': " + t[2]);
                e.certified = true;
            }
            if (!entries_.emplace(encode_key(p), e).second) bad(lines[i], "posizione ripetuta: " + t[0]);
        }
        if (!ended) usage_error("tabella finta: manca 'fine'");
    }

    DbIdentity identity() const override { return identity_; }

    // `copertura n`: both sides have at most n pieces, for both sides to move.
    bool covers(const Material& m, Player) const override {
        return m.white_men + m.white_kings <= coverage_ && m.black_men + m.black_kings <= coverage_;
    }

    // Listed positions give their value; covered positions not listed are unknown.
    RawValue value(const Position& p) const override {
        auto it = entries_.find(encode_key(p));
        return it == entries_.end() ? RawValue::Sconosciuto : it->second.value;
    }

    bool loss_certified(const Position& p) const override {
        auto it = entries_.find(encode_key(p));
        return it != entries_.end() && it->second.certified;
    }

private:
    struct Entry {
        RawValue value = RawValue::Sconosciuto;
        bool certified = false;
    };
    DbIdentity identity_;
    int coverage_ = 0;
    std::map<NodeKey, Entry> entries_;
};

}  // namespace

std::unique_ptr<Instance> make_dama_instance(std::unique_ptr<RawReader> db) {
    return std::make_unique<DamaInstance>(std::move(db));
}

std::unique_ptr<RawReader> parse_fake_table(std::string_view bytes) { return std::make_unique<FakeTable>(bytes); }

std::unique_ptr<RawReader> load_fake_table(const std::string& path) { return parse_fake_table(read_file(path)); }

}  // namespace dv::cert
