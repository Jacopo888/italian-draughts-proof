// instance.hpp - abstract instance interface (SOLVER 8.1, S16).
// The search, the closure, the extraction and the trivial solver see only this.
#pragma once

#include "common.hpp"
#include "stats.hpp"

#include <bit>
#include <memory>
#include <string>
#include <vector>

namespace solver {

enum class DbKind : std::uint8_t { Nessuno, Grafo, Kingsrow2, Finta };

// Laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md): features of a position for the goal
// side X, all small integers computed from the bitboards. The indices are part of the model
// file format (solver/lab2/): never renumber, only append (and raise LAB2_NF).
enum Lab2Feature : int {
    L2_ORN = 0,      // X to move (OR node)
    L2_PEZZI,        // pieces on the board
    L2_PEZZI_Q,      // pieces at the end of the forced captures (quiescence line)
    L2_XM, L2_XK, L2_YM, L2_YK,  // men and kings of X and of Y
    L2_DMEN, L2_DKING,           // XM - YM, XK - YK
    L2_XADV, L2_YADV, L2_TEMPO,  // sum of the ranks advanced by the men of X, of Y; XADV - YADV
    L2_XNEAR, L2_YNEAR,          // men one or two ranks from promotion
    L2_XBACK, L2_YBACK,          // men on their own back rank
    L2_MOB, L2_MOB_ALTRO,        // moves of the side to move; of the other side (same board)
    L2_PRESA, L2_PRESA_ALTRO,    // capture available for the side to move; for the other side
    L2_QCLASS,                   // quiescence class of laboratory 1, -2..2 (iniz_valore)
    L2_XBLOC, L2_YBLOC,          // men with no quiet forward move
    L2_XCENTRO, L2_YCENTRO,      // pieces on the 8 central squares (10, 11, 14, 15, 18, 19, 22, 23)
    L2_SOPRA_DB,                 // max(0, PEZZI_Q - 10)
    L2_LATO_MAX,                 // pieces of the side that has more
    LAB2_NF
};
// Groups of features with a cost of their own: the moves and captures of the other side
// (MOB_ALTRO, PRESA, PRESA_ALTRO), and the per-man geometry (advancement, near promotion, back
// rank, blocked, centre). All the others are popcounts or values the caller already has.
inline constexpr unsigned LAB2_NEED_ALTRO = 1, LAB2_NEED_GEOMETRIA = 2;
// with it, the fast computations are checked against the move generator (training dump only)
inline constexpr unsigned LAB2_NEED_VERIFICA = 4;
inline unsigned lab2_need_of(int feature) {
    switch (feature) {
        case L2_MOB_ALTRO: case L2_PRESA: case L2_PRESA_ALTRO: return LAB2_NEED_ALTRO;
        case L2_XADV: case L2_YADV: case L2_TEMPO: case L2_XNEAR: case L2_YNEAR: case L2_XBACK: case L2_YBACK:
        case L2_XBLOC: case L2_YBLOC: case L2_XCENTRO: case L2_YCENTRO: return LAB2_NEED_GEOMETRIA;
        default: return 0;
    }
}
struct Lab2Features {
    std::int16_t f[LAB2_NF];
};

struct DbIdentity {
    DbKind kind = DbKind::Nessuno;
    std::string hash_hex;  // 64 hex digits for kingsrow2 / finta
    std::string text() const;  // "nessuno", "grafo", "kingsrow2 <h>", "finta <h>"
};

class Instance {
public:
    virtual ~Instance() = default;
#ifdef SOLVER_PARALLEL
    virtual std::unique_ptr<Instance> worker_view() const = 0;
#endif
    virtual bool abstract() const = 0;
    virtual int side(const Key& k) const = 0;
    // Successors in the order of 3.11 (dama: increasing 13-byte key; abstract:
    // order of the `nodo` line). Clears `out` first.
    virtual void successors(const Key& k, std::vector<Key>& out) = 0;
    // Solver-facing seam: exact 3.11 order and hashes[i] == key_hash(keys[i]).
    // h must be key_hash(k): with the incremental hash (SOLVER_HASH_ZOBRIST)
    // the children's hashes are updated from it. The dama instance overrides
    // this with core's generate_solver_successors (dama/solver.hpp);
    // `successors` stays the independent old conversion path.
    virtual void ordered_children(const Key& k, u64 h, std::vector<Key>& keys, std::vector<u64>& hashes) {
        (void)h;
        successors(k, keys);
        hashes.resize(keys.size());
        for (std::size_t i = 0; i < keys.size(); ++i) hashes[i] = key_hash(keys[i]);
    }
    virtual unsigned initial_mobility(const Key& k) {
        std::vector<Key> children;
        successors(k, children);
        return children.size();
    }
    // Laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md): heuristic class of
    // k for the goal "`goal` does not lose", used ONLY to initialise numbers
    // (never a terminal, never a result): -2 the database says goal loses
    // (after forced captures), -1 goal behind in material, 0 even, +1 ahead,
    // +2 the database says goal does not lose. mode 1: material only; mode 2:
    // material, plus forced captures resolved and database values where covered.
    virtual int iniz_valore(const Key& k, int goal, int mode) {
        (void)k, (void)goal, (void)mode;
        return 0;
    }
    // Same two pure results; a game adapter may share move generation between
    // mobility and evaluation. No partial quiescence result is reused.
    // pieces (docs/worklog/ENGINE_DIAGNOSIS.md, --lab-pezzi): when not null, the number of pieces
    // on the board once the forced captures are resolved (the position itself when it
    // is quiet, or when the instance does not resolve captures).
    virtual std::pair<unsigned, int> iniz_mobilita_valore(const Key& k, int goal, int mode, int* pieces = nullptr) {
        const unsigned mobility = initial_mobility(k);
        if (pieces) *pieces = std::popcount(k.white | k.black);
        return {mobility, iniz_valore(k, goal, mode)};
    }
    // Laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md): the features of k for the goal
    // "`goal` does not lose", seen from X = goal (colours swapped when X is Black), used ONLY
    // by the learned initial estimates and by their training dump (never a terminal, never a
    // result). mobility, qclass and qpieces are what iniz_mobilita_valore(k, goal, 2, &qpieces)
    // returned for k (the caller has them already). Pure function of its arguments; false for
    // an instance without features (abstract graphs). need: LAB2_NEED_* groups to compute (the
    // features of the other groups are left 0: a model reads only what it uses).
    virtual bool lab2_features(const Key& k, int goal, unsigned mobility, int qclass, int qpieces, Lab2Features& out,
                               unsigned need = ~0u) {
        (void)k, (void)goal, (void)mobility, (void)qclass, (void)qpieces, (void)out, (void)need;
        return false;
    }
    // classifica(q), 8.2. Pure function. Counts database reads in the stats.
    virtual Classification classify(const Key& k) = 0;
    // Speculative raw values only; caller owns the buffer across recursion.
    // 255 = no prepared value. Logical counters are charged on consumption.
    virtual void prepare_classifications(const std::vector<Key>& keys, std::vector<std::uint8_t>& values) {
        (void)keys;
        values.clear();
    }
    virtual Classification classify_prepared(const Key& k, std::uint8_t) { return classify(k); }
    virtual std::string text(const Key& k) const = 0;  // canonical FEN or id
    // Text -> key; dama: any FEN accepted by MOVE_GENERATOR_CLI (strict=false) or
    // canonical only (strict=true).
    virtual bool parse(std::string_view s, Key& k, bool strict = false) const = 0;
    // Identity of the database to declare in a certificate with `foglia` records.
    virtual DbIdentity db_identity() const = 0;
    virtual u64 db_index_bytes() const { return 0; }
    virtual std::string db_directory() const { return "-"; }
    virtual std::string db_reader() const { return "-"; }
    virtual bool db_batch() const { return false; }

    void set_stats(Stats* s) { stats_ = s; }

protected:
    Stats* stats_ = nullptr;
    Stats dummy_;
    Stats& st() { return stats_ ? *stats_ : dummy_; }
};

// Abstract graph of CERTIFICATE_SPEC 5.2 (instance_graph.cpp).
std::unique_ptr<Instance> make_graph_instance(const std::string& text);  // throws UsageError
std::size_t graph_node_count(const Instance& inst);
Key graph_node_key(std::size_t index);

// Dama instance (instance_dama.cpp). db_kind: "nessuno", "kingsrow2", "finta".
// ablation < 0: none.
struct DamaDbConfig {
    std::string kind = "nessuno";
    std::string path;
    int ablation = -1;
    bool timing_sample = true;  // 9.3 tempo_letture_database: one read in 64 timed
    bool raw_reader = false; // differential twin, --lettore-db raw
    bool batch = false; // per-node preparation measured slower; retained for experiments
    std::string index_image; // --indice-db <file>: egdb::Options::index_image (docs/worklog/DATABASE_OPENING.md)
};
std::unique_ptr<Instance> make_dama_instance(const DamaDbConfig& cfg);  // throws UsageError

}  // namespace solver
