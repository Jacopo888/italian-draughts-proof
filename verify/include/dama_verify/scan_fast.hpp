// dama_verify -- fast engine of the consistency scan (docs/SCANSIONE_VELOCE.md).
//
// The fast engine proves and reports the same thing as the reference engine
// (docs/SCANSIONE.md). What it changes:
//   * representation: a position is dv::Masks (three 32-bit masks and the side
//     to move, the masks of the 13-byte key of CERTIFICATI 5.5.2);
//   * moves: positions without a capture get their successors from
//     dv::quiet_moves, positions with a capture from dv::Generator (both in
//     movegen.cpp, the trusted move generator module, SCANSIONE 1.1);
//   * classify == scan::classify(DamaInstance, p) on masks (tested);
//   * values: egdb_raw::FastReader (equal to Database::lookup, tested);
//   * the per-position computations: Solver<G> (scan_solver.hpp), the same
//     code as scan_core.cpp on masks with reused buffers;
//   * the enumeration: by configuration of the men (MenKings, SCANSIONE 4.2),
//     in UNITS = ranges of that index; each unit is scanned on its own
//     (scan_unit) with in-memory tables for its window of placements, and the
//     units of a slice are composed into the slice report (scan_units.cpp,
//     compose_units). One unit covering the whole slice is the monolithic run.
//   * optional colour symmetry (SCANSIONE 1.7): a self-mirrored slice is
//     scanned with White to move only (Mode::Meta), a mirrored pair by
//     scanning one member and deriving the other's report (Mode::Coppia).
#pragma once

#include "dama_verify/scan.hpp"
#include "dama_verify/scan_solver.hpp"

#include <atomic>
#include <cstdint>
#include <memory>
#include <unordered_map>
#include <utility>
#include <vector>

namespace egdb_raw {
class FastReader;
}  // namespace egdb_raw

namespace dv::scan::fast {

// A position as masks: bit n-1 = square n (CERTIFICATI 5.5.2); k = kings.
using Bits = dv::Masks;
inline Bits from_position(const Position& p) { return to_masks(p); }
using dv::to_position;
Bits from_key(const NodeKey& key);  // a 13-byte key (CERTIFICATI 5.5.2)
NodeKey to_key(const Bits& p);
inline bool valid(const Bits& p) { return masks_valid(p); }

// copre / valore of CERTIFICATI 3.2 for the fast engine.
class Values {
public:
    virtual ~Values() = default;
    virtual bool covers(const Bits& p) const = 0;           // material and side to move of p
    virtual cert::RawValue value(const Bits& p) const = 0;  // precondition: covers(p)
};
// Through any cert::RawReader (the fake tables of the tests); covers() is tabulated.
std::unique_ptr<Values> values_from_reader(const cert::RawReader& r);
// Through egdb_raw::FastReader, with the mapping of the kingsrow2 adapter
// (cert_kingsrow2.cpp); covers() is tabulated from `r` (the adapter itself).
std::unique_ptr<Values> values_from_egdb(const cert::RawReader& r, const egdb_raw::FastReader& fr);

// classify() of scan_core.cpp on masks: succ(p) empty -> SenzaMosse; then
// the steps 2-6 of DamaInstance::leaf. Same kind, value and reason.
Cls classify(const Bits& p, const Values& v);

// Exact 57-bit code of a position with at most 12 pieces: occupied squares
// (32 bits), the kind of each occupied square in increasing order (2 bits
// each), side to move. Returns false for more than 12 pieces.
bool code57(const Bits& p, std::uint64_t& code);

// Bounded table of solved non-leaf nodes, shared by threads: one 64-bit
// atomic word per entry holding the exact code of the position and its
// result; a newer entry may replace an older one (forgetting), a lookup
// returns a result only for the exact code it was stored with.
class SharedSolved {
public:
    explicit SharedSolved(std::size_t min_entries);
    bool find(const Bits& p, std::uint8_t& b) const;
    void put(const Bits& p, std::uint8_t b);

private:
    std::vector<std::atomic<std::uint64_t>> slots_;
    std::uint64_t mask_ = 0;
};

// ------------------------------------------------------------ enumeration by men (SCANSIONE 4.2)
// The placements of a material, ordered by configuration of the men:
//   men rank  = colex rank of the set of men squares * C(m, wm)
//               + lexicographic rank of the word of men colours (white man
//                 before black man) along the men squares in increasing order;
//   king rank = colex rank of the set of king squares, numbered among the
//               32 - m squares free of men, * C(k, wk)
//               + lexicographic rank of the word of king colours;
//   index     = men rank * king_count() + king rank,
// with m = wm + bm men and k = wk + bk kings. A bijection between the
// placements of the material and [0, size()), size() = Placement::size().
class MenKings {
public:
    explicit MenKings(const Material& m);  // ScanFailure if size() != Placement(m).size()
    const Material& material() const { return m_; }
    std::uint64_t men_count() const { return men_count_; }    // C(32, m) * C(m, wm)
    std::uint64_t king_count() const { return king_count_; }  // C(32 - m, k) * C(k, wk)
    std::uint64_t size() const { return men_count_ * king_count_; }
    // Index of a position of this material (any side to move, any validity);
    // UINT64_MAX if the material differs or the masks overlap.
    std::uint64_t index(const Bits& p) const;
    // The men of the configuration with men rank r: white men and black men masks;
    // or their squares (0-based, increasing) and colours (0 white, 1 black). The
    // next men rank is the next word of colours (std::next_permutation), else
    // the next set of squares (next_subset) with the first word.
    void men(std::uint64_t r, std::uint32_t& white, std::uint32_t& black) const;
    void men(std::uint64_t r, int* sq, int* colour) const;
    // The kings with king rank r, among the squares free of `men_mask`:
    // the relative squares (0-based, increasing, among the free squares) of
    // the kings in `rel` and their colours in `colour` (0 white, 1 black).
    void kings(std::uint64_t r, int* rel, int* colour) const;
    int men_pieces() const { return nm_; }
    int king_pieces() const { return nk_; }

private:
    Material m_;
    int nm_ = 0, nk_ = 0;
    std::uint64_t men_words_ = 0, king_words_ = 0, men_count_ = 0, king_count_ = 0;
};

// Colex successor of the k-subset `s` (increasing, 0-based) of {0 .. n-1}; false at the end.
bool next_subset(int* s, int k, int n);

// ------------------------------------------------------------ in-memory tables of a window
// Solved non-leaf nodes of the window [lo, hi) of MenKings indices (the
// role of the reference's 1-byte tables, SCANSIONE 2.4), 2 bits per
// placement and side to move: 0 = not known, 1 + exact value for the side to
// move. NL_W and NL_B are not stored: Solver<G> checks on every solved node
// that NL_X is the complement of the opponent's attractor (SCANSIONE 3.2), so
// they follow from the side to move and the value (put() refuses a byte that
// does not satisfy this). Shared by the threads: values are set with an
// atomic OR, and two threads solving the same node write the same value.
class WindowSolved {
public:
    WindowSolved(const MenKings& mk, std::uint64_t lo, std::uint64_t hi);
    static std::uint64_t bytes(std::uint64_t placements);
    // 1: solved (b = encode_solved of the node); 0: a position of the window
    // not solved yet; -1: not in the window.
    int find(const Bits& p, std::uint8_t& b) const;
    bool put(const Bits& p, std::uint8_t b);  // false: not in the window

private:
    const MenKings& mk_;
    std::uint64_t lo_, hi_;
    std::vector<std::atomic<std::uint64_t>> words_;
};

// classify() of the positions of the window, kept once computed (the role
// of the reference's phase-1 tables, SCANSIONE 2.2: "classify, only
// memorised"), 4 bits per placement and side to move: 0 = not known,
// otherwise kind, value and reason. Other positions are classified every
// time. A nibble is set with an atomic OR from 0; two threads classifying the
// same position store the same nibble.
class WindowClassified {
public:
    WindowClassified(const MenKings& mk, std::uint64_t lo, std::uint64_t hi);
    static std::uint64_t bytes(std::uint64_t placements);
    Cls get(const Bits& p, const Values& v);

private:
    const MenKings& mk_;
    std::uint64_t lo_, hi_;
    std::vector<std::atomic<std::uint64_t>> words_;
};

// The graph of the scan on masks, for Solver<G>. Solved nodes go to the
// window table (if given and the node is in the window) or to `memo`;
// classifications through `cls` if given. alt_r4: successors under the
// alternative reading of R4 (scan_r4alt.cpp, NOT trusted; diagnostic).
class DamaGraph {
public:
    using Node = Bits;
    DamaGraph(const Values& v, SharedSolved& memo, WindowSolved* win = nullptr, WindowClassified* cls = nullptr,
              bool alt_r4 = false)
        : v_(v), memo_(memo), win_(win), cls_(cls), alt_(alt_r4) {}
    std::uint64_t code(const Bits& p) const;
    Player side(const Bits& p) const { return p.side == 0 ? Player::W : Player::B; }
    Cls classify(const Bits& p) const;
    void successors(const Bits& p, std::vector<Bits>& out);
    bool memo_find(const Bits& p, std::uint8_t& b) const;
    void memo_put(const Bits& p, std::uint8_t b);
    std::string show(const Bits& p) const;

private:
    const Values& v_;
    SharedSolved& memo_;
    WindowSolved* win_;
    WindowClassified* cls_;
    bool alt_;
    Generator gen_;
    std::vector<Position> pos_;
};

// Any cert::Instance (the abstract graphs of the tests) for Solver<G>, with
// a Classifier and a SolvedMemo as scan_core's Expander uses them.
class InstanceGraph {
public:
    using Node = NodeKey;
    InstanceGraph(Instance& inst, Classifier& cls, SolvedMemo& memo) : inst_(inst), cls_(cls), memo_(memo) {}
    std::uint64_t code(const NodeKey& k) { return codes_.try_emplace(k, codes_.size()).first->second; }
    Player side(const NodeKey& k) { return cls_.side(k); }
    Cls classify(const NodeKey& k) { return cls_.get(k); }
    void successors(const NodeKey& k, std::vector<NodeKey>& out) { inst_.successors(k, out); }
    bool memo_find(const NodeKey& k, std::uint8_t& b) { return memo_.find(k, b); }
    void memo_put(const NodeKey& k, std::uint8_t b) { memo_.put(k, b); }
    std::string show(const NodeKey& k) const { return inst_.show(k); }

private:
    Instance& inst_;
    Classifier& cls_;
    SolvedMemo& memo_;
    std::unordered_map<NodeKey, std::uint64_t> codes_;
};

// ------------------------------------------------------------ units
// What a unit scans (SCANSIONE 1.7):
//   Piena  : both sides to move (the default);
//   Meta   : a self-mirrored slice (wm = bm, wk = bk), White to move only;
//            the Black-to-move half follows by colour symmetry;
//   Coppia : both sides of a slice M that is not self-mirrored; the report of
//            the mirrored slice M' = (bm, bk, wm, wk) follows by colour symmetry
//            (the unit also keeps the example lines of M', in M''s order).
enum class Mode : std::uint8_t { Piena = 0, Meta = 1, Coppia = 2 };
const char* mode_name(Mode m);
bool parse_mode(const std::string& s, Mode& m);
Material mirror_material(const Material& m);  // (bm, bk, wm, wk)

// An example line with its place in the order of the slice report:
// key = own index of SCANSIONE 4.2 (Placement::rank_masks) * 2 + side to move.
// Which lines are kept (the `samples` first by operator<) follows the order in
// which a monolithic run meets them: by key, and at the same position the
// violation of White ("W ...") before that of Black ("B ..."); the report
// then prints the kept lines sorted by (key, text) (SCANSIONE 5.1).
struct Sample {
    std::uint64_t key = 0;
    std::string text;
    static int black_line(const std::string& t) { return t.size() > 1 && t[0] == 'B' && t[1] == ' ' ? 1 : 0; }
    friend bool operator<(const Sample& a, const Sample& b) {
        if (a.key != b.key) return a.key < b.key;
        if (black_line(a.text) != black_line(b.text)) return black_line(a.text) < black_line(b.text);
        return a.text < b.text;
    }
    friend bool operator==(const Sample&, const Sample&) = default;
};

// The result of one unit: the counters of SliceResult over its placements
// (example vectors of `r` unused), and the `samples` smallest example lines
// of each kind.
struct UnitResult {
    Material material;
    Mode mode = Mode::Piena;
    std::uint64_t lo = 0, hi = 0;  // MenKings indices [lo, hi)
    int samples = 20;
    SliceResult r;
    std::vector<Sample> sv, sm, sa, sr;  // violazione, discordanza normativa / alternativa, r4_diversa
    std::vector<Sample> sv2, sm2;        // Coppia: violazione, discordanza normativa of the mirrored slice
};

// Flat slices kept by the FastReader for the units of one slice in this process.
class FlatKeeper {
public:
    explicit FlatKeeper(egdb_raw::FastReader* fr) : fr_(fr) {}
    ~FlatKeeper() { release(); }
    // Keeps the flat (normalised slice, colour) loci of material w for both
    // sides, while `used` stays within `budget`.
    void keep(const Material& w, std::uint64_t budget, std::uint64_t& used, int threads);
    std::uint64_t bytes() const { return bytes_; }
    std::size_t count() const { return kept_.size(); }
    void release();

private:
    egdb_raw::FastReader* fr_;
    std::vector<std::pair<int, int>> kept_;  // packed normalised material, colour
    std::uint64_t bytes_ = 0;
};

// Everything shared by the units of one slice scanned in one process.
struct SliceContext {
    SliceContext(const Material& m, const cert::RawReader& reader, const SliceOptions& opt);
    Material m;
    MenKings mk;
    std::unique_ptr<Values> values;
    std::unique_ptr<SharedSolved> solved, solved_alt;
    FlatKeeper flats;
    std::string failure;  // non-empty: the context could not be built
};

// Scans the placements [lo, hi) of the slice of `ctx` (SCANSIONE 2, 3, 4).
// Never throws ScanFailure: a failure is returned in r.failure.
UnitResult scan_unit(SliceContext& ctx, Mode mode, std::uint64_t lo, std::uint64_t hi, const SliceOptions& opt,
                     std::ostream* progress);

// Number of units for a slice: as many as needed for the tables of one
// window (1.5 bytes per placement) to take at most three quarters of the
// budget, and, if per_unit > 0, at most per_unit placements per unit; capped at 65536.
std::uint64_t units_for(std::uint64_t size, std::uint64_t budget, std::uint64_t per_unit);
// The boundaries of K units over [0, size): unit i = [size * i / K, size * (i + 1) / K).
std::uint64_t unit_bound(std::uint64_t size, std::uint64_t k, std::uint64_t i);

// ------------------------------------------------------------ composition (scan_units.cpp)
// Composes the units of a slice into its report (SCANSIONE 5.1): the units
// must have the slice's material, one mode, one number of examples, and
// tile [0, MenKings(m).size()) exactly (sorted by lo: the first starts at 0,
// each starts where the previous ends, the last ends at the size). Counters
// add up; the example lines are the `samples` smallest by (key, text); then
// the checks of SCANSIONE 4.2-4.3 on the totals, as a monolithic run. Mode
// Meta: the Black-to-move counters follow from the White-to-move ones
// (SCANSIONE 1.7). Mode Coppia: `mirrored` receives the report of the
// mirrored slice (SCANSIONE 1.7), unless the slice failed. Returns false
// (and why) if the units do not compose.
bool compose_units(std::vector<UnitResult> units, SliceResult& out, SliceResult* mirrored, std::string& why);
// The counters of the report of the mirrored slice (SCANSIONE 1.7, mode
// Coppia), with its example lines `sv2`, `sm2`.
SliceResult mirror_result(const SliceResult& r, const std::vector<std::string>& sv2, const std::vector<std::string>& sm2);
// Expected sizes (SCANSIONE 4.3) of the database slices of material m.
void expected_sizes(const Material& m, std::uint64_t out[2]);

// Text of a unit report and its parser (strict: every field once, in order;
// final hash). `plan` = hash of the plan the unit belongs to.
std::string format_unit(const UnitResult& u, const ReportIdentity& id, const std::string& plan, std::uint64_t index,
                        std::uint64_t units);
bool parse_unit(const std::string& text, UnitResult& u, ReportIdentity& id, std::string& plan, std::uint64_t& index,
                std::uint64_t& units, std::string& why);

// ------------------------------------------------------------ whole slices
// The fast engine on a whole slice in this process: the units of
// units_for(size, flat_budget, 0), one after the other, composed in memory.
// Piena and Meta return one report; Coppia returns {M, M'} (only M if M failed).
std::vector<SliceResult> scan_slice_units(const Material& m, Mode mode, const cert::RawReader& reader,
                                          const SliceOptions& opt, std::ostream* progress);
SliceResult scan_slice_fast(const Material& m, const cert::RawReader& reader, const SliceOptions& opt,
                            std::ostream* progress);

}  // namespace dv::scan::fast
