// dama_verify -- database consistency scan (docs/SCANSIONE.md).
//
// The scan establishes PREMESSA COERENZA (CERTIFICATI.md 3.4): for each
// player X, the set of valid leaves labelled "X does not lose" is closed,
// also through the positions the database excludes. It uses only:
//   * the trusted move generator, through cert::Instance::successors;
//   * the checker's valid-leaf predicate, through cert::Instance::leaf
//     (DamaInstance::leaf of cert_dama.cpp, steps 2-6 of CERTIFICATI 3.3;
//     step 1, succ(q) non-empty, is done here exactly as in the checker:
//     successors first, the oracle only for a node with moves);
//   * the egdb_raw adapter (cert_kingsrow2.cpp) as the raw reader.
//
// Layers:
//   scan_core.cpp  generic, written against cert::Instance (so that it is
//                  tested on the abstract graphs of CERTIFICATI 5.2):
//                  classification, expansion of non-leaf positions,
//                  greatest fixed point (safety), attractors (diagnostic),
//                  the per-position check of a valid leaf.
//   scan_dama.cpp  enumeration of every placement of a material (our own
//                  ranking, independent of the database index), slice
//                  arrays, threads, slice reports, resume, summary.
//   scan_r4alt.cpp NOT TRUSTED diagnostic: successors under the alternative
//                  reading of rule R4 ("first king only", REGOLE 5.3, 9.1).
//   scan_cli.cpp   the `dama_verify scansione` subcommand.
#pragma once

#include "dama_verify/cert.hpp"

#include <atomic>
#include <cstdint>
#include <iosfwd>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

namespace egdb_raw {
class FastReader;
}

namespace dv::scan {

using cert::Instance;
using cert::NodeKey;
using cert::Player;
using cert::Value;

// A hard failure of the scan (bound exceeded, internal inconsistency). The
// slice in progress is reported as FALLITA, never as complete.
struct ScanFailure : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// non_perde_X(q) of CERTIFICATI 1.4 (written out again; same definition as
// the checker's helper in cert_check.cpp, which is not exported).
bool non_perde(Player x, Player side, Value v);
// The value v for `from`, seen by `to` (the same player or the other one).
Value seen_by(Player from, Player to, Value v);
char value_char(Value v);  // 'V', 'P', 'S'

// ------------------------------------------------------------ classification
// Kind of a node, in the order of CERTIFICATI 1.1 / 3.3:
//   SenzaMosse : succ(q) is empty (the rule decides: the side to move loses);
//   Foglia     : succ(q) non-empty and foglia(q) = FOGLIA(v);
//   NonFoglia  : succ(q) non-empty and foglia(q) = NON_FOGLIA.
enum class Kind : std::uint8_t { Ignoto = 0, SenzaMosse = 1, Foglia = 2, NonFoglia = 3 };
// Why a node with moves is not a valid leaf (first failing step of 3.3).
enum class Reason : std::uint8_t {
    Nessuna = 0,
    PresaAlTratto = 1,     // step 2
    PresaAvversaria = 2,   // step 3
    SenzaPezzi = 3,        // step 4
    NonCoperta = 4,        // step 5 (material or side to move not covered)
    Sconosciuto = 5,       // step 6
    Altro = 6,             // any other answer (abstract graphs; "no database")
};
inline constexpr int kReasons = 7;
const char* reason_name(Reason r);  // short tokens used in the reports

struct Cls {
    Kind kind = Kind::Ignoto;
    Value value = Value::P;     // Foglia only
    Reason reason = Reason::Nessuna;  // NonFoglia only
};
std::uint8_t encode(const Cls& c);  // 0 = Ignoto
Cls decode(std::uint8_t b);

// Classifies a node with the checker's functions: inst.successors (written
// to `succ`), then, only if non-empty, inst.leaf.
Cls classify(Instance& inst, const NodeKey& key, std::vector<NodeKey>& succ);

// Source of classifications (may cache; the dama driver answers from the
// slice arrays). Must return exactly classify(inst, key, ...).
class Classifier {
public:
    virtual ~Classifier() = default;
    virtual Cls get(const NodeKey& key) = 0;
    // tratto(q); must equal Instance::side.
    virtual Player side(const NodeKey& key) = 0;
};

// Classifier without cache other than a bounded memo.
class DirectClassifier final : public Classifier {
public:
    DirectClassifier(Instance& inst, std::size_t memo_limit) : inst_(inst), memo_limit_(memo_limit) {}
    Cls get(const NodeKey& key) override;
    Player side(const NodeKey& key) override { return inst_.side(key); }

private:
    Instance& inst_;
    std::size_t memo_limit_;
    std::unordered_map<NodeKey, std::uint8_t> memo_;
    std::vector<NodeKey> succ_;
};

// ------------------------------------------------------------ expansion
// Solution of a non-leaf node on its expansion graph (SCANSIONE.md 2.3, 3):
//   nl[W], nl[B] : greatest fixed point (safety, the trusted part);
//   value        : exact value for the side to move from the two least fixed
//                  points (attractors); used by the diagnostic only.
struct Solved {
    bool nl_w = false, nl_b = false;
    Value value = Value::P;
};

struct ExpansionStats {
    std::uint64_t expansions = 0;        // expansion graphs built
    std::uint64_t nodes = 0;             // non-leaf nodes solved in total
    std::uint64_t max_nodes = 0;         // largest expansion graph (non-leaf nodes)
    std::uint64_t draw_nodes = 0;        // non-leaf nodes with exact value P (cycles)
    std::uint64_t uncovered_nodes = 0;   // non-leaf nodes with reason NonCoperta / Sconosciuto / Altro
};

// Memo of solved non-leaf nodes. Entries are exact (SCANSIONE.md 2.4), so a
// memo may forget entries at any time; it must never return a wrong one.
// Byte: 0x80 | nl_w | nl_b << 1 | value << 2.
class SolvedMemo {
public:
    virtual ~SolvedMemo() = default;
    virtual bool find(const NodeKey& key, std::uint8_t& b) = 0;
    virtual void put(const NodeKey& key, std::uint8_t b) = 0;
};
std::uint8_t encode_solved(const Solved& s);
Solved decode_solved(std::uint8_t b);

// Bounded hash memo (cleared when full).
class HashMemo final : public SolvedMemo {
public:
    explicit HashMemo(std::size_t limit) : limit_(limit) {}
    bool find(const NodeKey& key, std::uint8_t& b) override {
        auto it = m_.find(key);
        if (it == m_.end()) return false;
        b = it->second;
        return true;
    }
    void put(const NodeKey& key, std::uint8_t b) override {
        if (m_.size() >= limit_) m_.clear();
        m_[key] = b;
    }

private:
    std::size_t limit_;
    std::unordered_map<NodeKey, std::uint8_t> m_;
};

class Expander {
public:
    // max_nodes: hard bound on the non-leaf nodes of one expansion graph
    // (exceeded -> ScanFailure).
    Expander(Instance& inst, Classifier& cls, SolvedMemo& memo, std::size_t max_nodes)
        : inst_(inst), cls_(cls), memo_(memo), max_nodes_(max_nodes) {}
    // Precondition: cls.get(key).kind == NonFoglia.
    Solved solve(const NodeKey& key);
    const ExpansionStats& stats() const { return stats_; }

private:
    Instance& inst_;
    Classifier& cls_;
    SolvedMemo& memo_;
    std::size_t max_nodes_;
    ExpansionStats stats_;
    std::vector<NodeKey> succ_;
};

// ------------------------------------------------------------ per-position check
// The checks of SCANSIONE.md 2 and 3 on a valid leaf q with stored value v.
struct LeafCheck {
    bool label_nl[2] = {false, false};  // non_perde_X(q) for X = W, B
    bool violation[2] = {false, false}; // safety violated for X = W, B
    Value recomputed = Value::P;         // diagnostic: minimax from the successors
    bool mismatch = false;               // recomputed != stored
};
// Precondition: cls.get(q) is Foglia with value `stored`.
LeafCheck check_leaf(Instance& inst, Classifier& cls, Expander& exp, const NodeKey& q, Value stored,
                     std::vector<NodeKey>& succ);

// ------------------------------------------------------------ dama driver
// Material of a slice, unnormalised (white men, white kings, black men, black kings).
struct Material {
    int wm = 0, wk = 0, bm = 0, bk = 0;
    int white() const { return wm + wk; }
    int black() const { return bm + bk; }
    int pieces() const { return white() + black(); }
    std::string name() const;  // "wm wk bm bk" digits, e.g. "1021"
    friend bool operator==(const Material&, const Material&) = default;
};
// Every material with n pieces and 1..5 pieces per side (the slices that
// can contain valid leaves), in a fixed order.
std::vector<Material> slices_with(int n);

// Our own enumeration of all placements of a material (SCANSIONE.md 4):
// index = colex rank of the set of occupied squares * multinomial + lexicographic
// rank of the word of piece types along the squares in increasing order.
class Placement {
public:
    explicit Placement(const Material& m);
    std::uint64_t combos() const { return combos_; }  // C(32, n)
    std::uint64_t words() const { return words_; }    // n! / (wm! wk! bm! bk!)
    std::uint64_t size() const { return combos_ * words_; }
    // Rank of a position of this material (any validity), or UINT64_MAX if
    // the material differs.
    std::uint64_t rank(const Position& p) const;
    // The same rank from the masks of a 13-byte key (CERTIFICATI 5.5.2: bit
    // n-1 = square n), or UINT64_MAX if the material differs.
    std::uint64_t rank_masks(std::uint32_t white, std::uint32_t black, std::uint32_t kings) const;
    // Squares (1..32, increasing) of the combination with colex rank r.
    void unrank_combo(std::uint64_t r, int* squares) const;
    static bool next_combo(int* squares, int n);  // colex successor; false at the end
    const std::vector<Piece>& first_word() const { return first_word_; }

private:
    Material m_;
    int n_;
    std::uint64_t combos_, words_;
    std::vector<Piece> first_word_;
};

// Engine of a slice scan. Both prove and report the same thing (SCANSIONE.md;
// for the fast engine see SCANSIONE_VELOCE.md and scan_fast.hpp).
enum class Engine : std::uint8_t { Riferimento = 0, Veloce = 1 };

struct SliceOptions {
    int threads = 1;
    int samples = 20;                     // offending positions kept in the report
    std::size_t max_expansion = 2'000'000;    // non-leaf nodes of one expansion graph (hard failure)
    std::size_t memo_limit = 500'000;         // entries of each per-thread hash memo (fast engine: x threads, shared)
    bool alt_r4 = false;                  // also run the non-trusted R4 diagnostic (SCANSIONE 6)
    Engine engine = Engine::Veloce;
    // Fast engine only. With --db kingsrow2: a FastReader over the same
    // database as `reader` (checked by manifest); null = values through
    // `reader` (fake tables). flat_budget: bytes of flat slices it may keep.
    egdb_raw::FastReader* fast_reader = nullptr;
    std::uint64_t flat_budget = 0;
};

// Counters of a slice (both sides to move).
struct SliceResult {
    Material material;
    bool complete = false;
    std::string failure;                  // non-empty when not complete
    std::uint64_t placements = 0;         // combos * words, per side
    std::uint64_t invalid_placements = 0; // per side (man on its promotion row)
    std::uint64_t positions[2] = {0, 0};  // valid positions, side W / B to move
    std::uint64_t expected[2] = {0, 0};   // slice size from egdb_raw's formula
    std::uint64_t rank_errors = 0;
    std::uint64_t no_moves[2] = {0, 0};
    std::uint64_t leaves[2] = {0, 0};
    std::uint64_t excluded[2][kReasons] = {};
    std::uint64_t values[2][3] = {};      // leaves by stored value V, P, S
    std::uint64_t label_nl[2] = {0, 0};   // leaves labelled "X does not lose", X = W, B
    std::uint64_t violations[2] = {0, 0}; // safety, X = W, B
    std::uint64_t mismatches = 0;         // diagnostic, normative R4
    std::uint64_t mismatches_alt = 0;     // diagnostic, alternative R4 (not trusted)
    std::uint64_t violations_alt[2] = {0, 0};
    std::uint64_t r4_differs = 0;         // positions whose move set differs under the two readings
    ExpansionStats exp, exp_alt;
    std::vector<std::string> sample_violations;   // "<X> <fen> <stored>"
    std::vector<std::string> sample_mismatches;   // "<fen> <stored> <recomputed>"
    std::vector<std::string> sample_mismatches_alt;
    std::vector<std::string> sample_r4;           // "<fen>"
    double seconds = 0;
    int threads = 1;
    // SCANSIONE 1.7 (colour symmetry): empty for a scanned report (no line);
    // otherwise the text of the line "origine" ("derivata <fetta> <impronta>"
    // or "derivata_meta B").
    std::string origin;
};

// Runs one slice. `reader` must be safe for concurrent const use (both the
// fake table and the kingsrow2 adapter are). Never throws ScanFailure: a
// failure is returned in `failure`.
SliceResult scan_slice(const Material& m, const cert::RawReader& reader, const SliceOptions& opt,
                       std::ostream* progress);

// Report of a slice (SCANSIONE.md 5).
struct ReportIdentity {
    std::string tool;          // "dama_verify-scansione <version>"
    std::string executable;    // SHA-256 of /proc/self/exe
    std::string rules;         // rules hash (hex)
    std::string db;            // "kingsrow2 <hex>" or "finta <hex>"
    std::string db_restricted; // hash of the manifest restricted to files of <= n pieces ("-" if n/a)
};
std::string format_report(const SliceResult& r, const ReportIdentity& id);
// Parses a report and checks its final hash line. Returns false (and why) if malformed.
struct ParsedReport {
    std::map<std::string, std::string> fields;  // first token -> rest of the line
    std::vector<std::string> lines;
};
bool parse_report(const std::string& text, ParsedReport& out, std::string& why);

std::string executable_hash();
inline constexpr const char* kToolVersion = "dama_verify-scansione 1";

// Successors under the alternative reading of R4 (scan_r4alt.cpp, NOT trusted).
void successors_alt_r4(const Position& p, std::vector<Position>& out);
// Instance that answers like `base` except successors, which follow the
// alternative reading. Owns its own dama instance over `reader`.
std::unique_ptr<Instance> make_alt_r4_instance(std::unique_ptr<cert::RawReader> reader);

// A RawReader that forwards to a shared reader (one dama instance per thread).
std::unique_ptr<cert::RawReader> share_reader(const cert::RawReader& r);

// `dama_verify scansione ...`
int scan_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err);

}  // namespace dv::scan
