// NOT TRUSTED. Diagnostic only (docs/SCANSIONE.md 6, part D of the task):
// successors under the alternative reading of rule R4 (REGOLE.md 5.3, 9.1),
// "compare only the position of the FIRST captured king", used by some
// implementations (e.g. pydraughts). The normative reading (lexicographic
// comparison of the whole sequence V(S)) is the one of verify/src/movegen.cpp,
// which is not touched.
//
// Implementation: the complete capture sequences that the trusted generator
// already exposes (complete_capture_sequences) are filtered with the
// alternative key
//     K'(S) = ( N(S), Q(S), D(S), -first(S) )
// where first(S) is the 1-based index of the first king in V(S) (irrelevant
// when D(S) = 0, since then D is equal and no king was taken). The legal
// sequences are those with the maximal K'; each produces a position through
// apply_capture; equal positions are one move (REGOLE 5.5). Without captures
// the quiet moves are those of the trusted generator.
//
// Nothing in the trusted path (safety check, theorem of SCANSIONE.md 1)
// depends on this file.
#include "dama_verify/scan.hpp"

#include <algorithm>

namespace dv::scan {

namespace {

int first_king(const CaptureSequence& s) {
    for (int i = 0; i < s.length; ++i) {
        if (s.V(i) == 1) return i + 1;
    }
    return 0;
}

// "S beats T" under the alternative reading.
bool beats_alt(const CaptureSequence& s, const CaptureSequence& t) {
    if (s.N() != t.N()) return s.N() > t.N();  // R1
    if (s.Q() != t.Q()) return s.Q() > t.Q();  // R2
    if (s.D() != t.D()) return s.D() > t.D();  // R3
    if (s.D() == 0) return false;
    return first_king(s) < first_king(t);      // R4': the first king comes earlier
}

class AltInstance final : public Instance {
public:
    explicit AltInstance(std::unique_ptr<cert::RawReader> r) : base_(cert::make_dama_instance(std::move(r))) {}
    bool is_dama() const override { return true; }
    bool parse_node(std::string_view text, NodeKey& key) const override { return base_->parse_node(text, key); }
    bool valid_key(const NodeKey& key) const override { return base_->valid_key(key); }
    std::string show(const NodeKey& key) const override { return base_->show(key); }
    Player side(const NodeKey& key) const override { return base_->side(key); }
    void successors(const NodeKey& key, std::vector<NodeKey>& out) override {
        Position p;
        if (!cert::decode_key(key, p)) throw ScanFailure("chiave non valida (R4 alternativa)");
        successors_alt_r4(p, pos_);
        out.clear();
        for (const Position& q : pos_) out.push_back(cert::encode_key(q));
        std::sort(out.begin(), out.end(), cert::key_less);
    }
    cert::LeafAnswer leaf(const NodeKey& key) override { return base_->leaf(key); }
    cert::DbIdentity loaded_db() const override { return base_->loaded_db(); }

private:
    std::unique_ptr<Instance> base_;
    std::vector<Position> pos_;
};

}  // namespace

void successors_alt_r4(const Position& p, std::vector<Position>& out) {
    out.clear();
    std::vector<CaptureSequence> seqs;
    complete_capture_sequences(p, seqs);
    if (seqs.empty()) {
        Generator g;
        g.successors(p, out);  // quiet moves: identical under both readings
        return;
    }
    std::size_t best = 0;
    for (std::size_t i = 1; i < seqs.size(); ++i) {
        if (beats_alt(seqs[i], seqs[best])) best = i;
    }
    const CaptureSequence top = seqs[best];
    for (const CaptureSequence& s : seqs) {
        if (beats_alt(top, s)) continue;
        const Position q = apply_capture(p, s);
        if (std::find(out.begin(), out.end(), q) == out.end()) out.push_back(q);
    }
}

std::unique_ptr<Instance> make_alt_r4_instance(std::unique_ptr<cert::RawReader> reader) {
    return std::make_unique<AltInstance>(std::move(reader));
}

}  // namespace dv::scan
