// Adapter RawReader -> egdb_raw (see kingsrow2.hpp). Contains no move
// generation and no logic of the checker: conversions and value mapping only.
#include "dama_verify/kingsrow2.hpp"

#include <stdexcept>

namespace dv::cert {

namespace {

// Square n (1..32) -> egdb_raw bit, written out from egdb_raw.hpp / FORMATO_EGDB.md 3.1.
std::uint32_t egdb_bit(int n) {
    const int r = (n - 1) / 4, c = (n - 1) % 4;
    return std::uint32_t{1} << (4 * r + (3 - c));
}

class Kingsrow2Reader final : public RawReader {
public:
    explicit Kingsrow2Reader(std::unique_ptr<egdb_raw::Database> db) : db_(std::move(db)) {
        identity_.kind = DbKind::Kingsrow2;
        if (!parse_hex_digest(db_->manifest().sha256_hex, identity_.hash)) {
            throw std::logic_error("egdb_raw: manifest digest is not 64 hex digits");
        }
    }

    DbIdentity identity() const override { return identity_; }

    bool covers(const Material& m, Player to_move) const override {
        return db_->coverage(to_egdb(m), to_egdb(to_move)) == egdb_raw::Coverage::Stored;
    }

    RawValue value(const Position& p) const override {
        switch (db_->lookup(to_egdb(p))) {
            // CERTIFICATI.md 0: V = vince, P = patta, S = sconfitta (for the side to move).
            case egdb_raw::Result::Win: return RawValue::V;
            case egdb_raw::Result::Draw: return RawValue::P;
            case egdb_raw::Result::Loss: return RawValue::S;
            case egdb_raw::Result::Unknown: return RawValue::Sconosciuto;
            case egdb_raw::Result::NotCovered:
            case egdb_raw::Result::NotStored:
                break;
        }
        throw std::logic_error("kingsrow2: valore() su una posizione non coperta (precondizione di 3.2 violata): " + to_fen(p));
    }

    bool loss_certified(const Position&) const override { return false; }

private:
    std::unique_ptr<egdb_raw::Database> db_;
    DbIdentity identity_;
};

}  // namespace

egdb_raw::Position to_egdb(const Position& p) {
    egdb_raw::Position e;
    for (int n = 1; n <= kSquares; ++n) {
        const Piece q = p.board[static_cast<std::size_t>(n - 1)];
        if (is_white(q)) e.white |= egdb_bit(n);
        if (is_black(q)) e.black |= egdb_bit(n);
        if (is_king(q)) e.kings |= egdb_bit(n);
    }
    e.to_move = p.to_move == Side::White ? egdb_raw::Color::White : egdb_raw::Color::Black;
    return e;
}

bool from_egdb(const egdb_raw::Position& e, Position& out) {
    if (!egdb_raw::is_valid(e)) return false;
    Position p;
    for (int n = 1; n <= kSquares; ++n) {
        const std::uint32_t b = egdb_bit(n);
        Piece q = Piece::Empty;
        if (e.white & b) q = (e.kings & b) ? Piece::WhiteKing : Piece::WhiteMan;
        if (e.black & b) q = (e.kings & b) ? Piece::BlackKing : Piece::BlackMan;
        p.board[static_cast<std::size_t>(n - 1)] = q;
    }
    p.to_move = e.to_move == egdb_raw::Color::White ? Side::White : Side::Black;
    if (!validate(p)) return false;
    out = p;
    return true;
}

egdb_raw::Material to_egdb(const Material& m) {
    return egdb_raw::Material{m.black_men, m.black_kings, m.white_men, m.white_kings};
}

egdb_raw::Color to_egdb(Player p) { return p == Player::W ? egdb_raw::Color::White : egdb_raw::Color::Black; }

std::unique_ptr<RawReader> open_kingsrow2(const std::string& directory) {
    std::unique_ptr<egdb_raw::Database> db;
    try {
        db = egdb_raw::Database::open(directory, 10, egdb_raw::Database::Loading::OnFirstUse);
    } catch (const std::exception& e) {
        usage_error("--db kingsrow2: database non apribile: " + std::string(e.what()));
    }
    return std::make_unique<Kingsrow2Reader>(std::move(db));
}

}  // namespace dv::cert
