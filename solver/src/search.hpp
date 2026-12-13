// search.hpp - the df-pn session of SOLVER sections 2-6: MID (3.7), USCITA
// (3.8), RICERCA (3.9), TCA (4.2), stall guard and explicit closure (4.3),
// conditional results in PEND (4.4), table (5), witness archive (6.1-6.3),
// extraction (6.4-6.6). Not trusted: every certificate goes to dama_verify.
#pragma once

#include "certio.hpp"
#include "flatmap.hpp"
#include "instance.hpp"
#include "lemmas.hpp"
#include "prof.hpp"
#include "stats.hpp"
#include "successors.hpp"
#include "tt.hpp"
#ifdef SOLVER_PARALLEL
#include "team_archive.hpp"
#endif

#include <array>
#include <deque>
#include <functional>
#include <map>
#include <optional>
#include <set>
#include <unordered_map>
#include <unordered_set>

namespace solver {

// ---------------------------------------------------------------- laboratory 2
// Learned initial estimates (docs/worklog/LAB_2_LEARNED_ESTIMATES.md; the model files and the
// fitting tools are in solver/lab2/). A model gives, for the features of a new node (seen
// from X), three integer scores: c_p, c_d (log2 of the factor by which the proof / disproof
// number of laboratory 1 should grow, in units of 1/256) and z (logit of "X does not lose",
// 1/256). The factors applied are
//     pn: 2^(tau * (c_p + lambda * L(z)) / 256),   dn: 2^(tau * (c_d + lambda * L(-z)) / 256)
// with L(z) = -log2 sigmoid(z), read from a table of the file. Integer arithmetic only: the
// same position gives the same numbers on every run and machine.
struct Lab2Model {
    struct Term {
        int kind = 0;  // 0 linear: w[0] * f[a]; 1 table: w[clamp(f[a])]; 2 pair: w[clamp(f[a]), clamp(f[b])]
        int a = 0, lo_a = 0, hi_a = 0, b = 0, lo_b = 0, hi_b = 0;
        std::vector<std::int32_t> w;
    };
    std::vector<Term> terms[2][3];   // [orn][0 c_p, 1 c_d, 2 z]
    // the same terms merged at load (fuse()): one pass over the features gives the three
    // outputs (integer sums: the same values as raw() for each output)
    struct Fused {
        int kind = 0, a = 0, lo_a = 0, hi_a = 0, b = 0, lo_b = 0, hi_b = 0;
        std::vector<std::array<std::int64_t, 3>> w;  // sums of duplicate terms: beyond int32 (at most 4096 terms of 2^24)
    };
    std::vector<Fused> fused[2];
    void fuse();
    std::int32_t bias[2][3] = {};
    std::int32_t lambda = 0;         // in 1/16
    int sig_lo = 0, sig_hi = -1;     // L(k/16) for k in [sig_lo, sig_hi], in 1/256 log2
    std::vector<std::int32_t> sig;
    std::string hash;                // sha256 of the file, for configurazione and the reports
    unsigned need = 0;               // LAB2_NEED_* groups its terms read (instance.hpp)
    std::int64_t raw(int orn, int out, const Lab2Features& f) const;
    // log2 factors of pn and dn in 1/256 (before tau)
    std::pair<std::int64_t, std::int64_t> factors(const Lab2Features& f) const;
};
// Reads a model file (format in solver/lab2/README.md). Throws UsageError.
std::shared_ptr<const Lab2Model> load_lab2_model(const std::string& path);
// x * 2^(s / 256), with s rounded to 1/16 (a table of 16 fixed-point values), in [1, MAXF].
u64 lab2_scale(u64 x, std::int64_t s);
// The temperature: floor(s * a / b).
std::int64_t lab2_tau(std::int64_t s, std::int64_t a, std::int64_t b);

// ---------------------------------------------------------------- configuration (2.4, 2.8)
struct Config {
#ifdef SOLVER_PARALLEL
    unsigned threads = 1;
    unsigned sample_period = 256;
    std::string parallel_report;
#endif
    int goal = W;
    bool mode_certo = false;  // false = `indizi` (default, DESIGN 8 ter 2)
    bool certifica_perde = false;
    u64 max_espansioni = 0;          // 0 = unlimited
    double max_secondi = -1;         // < 0 = unlimited
    double max_secondi_totali = -1;
    u64 max_espansioni_estrazione = 0;  // 0 = default (10 % of search, >= 10^4)
    double max_secondi_estrazione = -1; // < 0 = default (10 % of search)
    u64 mib_tabella = 256;
    u64 mib_tabella_max = 0;  // > 0: mib_tabella sized from max_espansioni (table_mib_for_budget), at most this
    // > 0: the budget (expansions) that sizes the table and decides its huge pages,
    // instead of max_espansioni (--espansioni-tabella, docs/worklog/JOB_CONTINUATION.md):
    // one table for every attempt of a chain of attempts that may be continued
    u64 espansioni_tabella = 0;
    u64 tabella_crescente = 0; // first split after N expansions, then 2N, 4N, ...; 0 fixed
    u64 mib_successori = 0; // experiment: global disposable cache (slower on the cluster)
    unsigned cache_profondita = 0; // experiment: retained lists per depth (0..2), no measured win
    u64 voci_tabella = 0;     // test override: number of entries (4, 16, 256, ...)
    u64 mib_archivio = 1024;
    u64 max_pendenti = 10000000;
    u64 max_nodi_chiusura = 0;  // 0 = up to mib_archivio
    u64 memoria_dichiarata = 0;  // MiB; 0 = not declared (no check)
    u64 eps_a = 0, eps_b = 1;    // epsilon a/b
    bool immediate = true;       // valutazione immediata
    bool stati_incrementali = false; // experiment: stale open estimates in the active frame
    bool iniz_mobilita = false; // experiment: (1,bf) at OR, (bf,1) at AND
    // ---- laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md). Every knob off
    // by default: with all of them at their default the search is the spec's.
    // They change only the numbers that guide the search (INIZ, thresholds,
    // tie order), never a classification, a result or a certificate.
    struct Lab {
        // INIZ (3.4). mobilita: 0 none, 1 both node kinds, 2 OR only, 3 AND only.
        int mobilita = 0;
        u64 mob_tetto = 0;        // cap of the mobility factor (0 = none)
        u64 mob_scala = 100;      // mobility factor in percent of the move count
        // valutazione: 0 none, 1 material, 2 material + capture quiescence + database
        int valutazione = 0;
        u64 val_a = 0, val_b = 0; // additive (cheap side) and multiplicative (mobility side) weights
        u64 profondita = 0;       // D > 0: (p, q) * (1 + depth / D)
        u64 rimescolo = 0;        // R > 0: after R reversible plies on the path, dn *= rimescolo_fattore
        u64 rimescolo_fattore = 4;
        // docs/worklog/ENGINE_DIAGNOSIS.md: pn * (pezzi_a / pezzi_b)^(pieces - pezzi_soglia) for a position
        // with more than pezzi_soglia pieces (0: off). The proof number of a new node as an
        // estimate of the cost of proving it, which grows with the distance from the database.
        u64 pezzi_a = 0, pezzi_b = 1;
        u64 pezzi_soglia = 10;
        // the same for dn: dn * (pezzi_dn_a / pezzi_dn_b)^(pieces - pezzi_soglia) (0: off)
        u64 pezzi_dn_a = 0, pezzi_dn_b = 1;
        // search shape
        u64 tca_limite = 0;       // K > 0: at most K consecutive TCA threshold raises on the path
        bool tca_stretto = false; // old child iff md(c) < md(n) (spec: <=)
        bool parita_progresso = false; // ties: irreversible children first
        bool diagnosi = false;    // write diagnosi.txt (depth profile, deepest path)
        bool any_iniz() const { return mobilita || valutazione || profondita || rimescolo || pezzi_a || pezzi_dn_a; }
        bool needs_path() const { return rimescolo || diagnosi; }
    } lab;
    // ---- laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md), off by default
    struct Lab2 {
        std::shared_ptr<const Lab2Model> modello;  // --lab2-modello: learned factors on INIZ
        std::int64_t tau_a = 1, tau_b = 1;         // --lab2-tau a/b: temperature of the factors
        std::string dump;                          // --lab2-dump: training rows written after the search
        u64 dump_gruppi = 2000;                    // --lab2-dump-gruppi: expanded nodes sampled for it
    } lab2;
    // book hints (docs/worklog/BOOK_AS_GUIDE.md, libro_guida.hpp), off by default: --libro-suggerimenti
    std::shared_ptr<const struct LibroGuida> libro;
    bool invecchiamento_tt = false; // experiment: age-decayed replacement work
    bool tca = true;
    u64 guardia = 10000;         // L (default 10^4: SOLVER 13, decision 5)
    u64 chiusura_periodica = 0; // experiment: first scheduled closure, then doubling intervals
    u64 max_attivazioni = 0;     // 0 = off: optional hard cap on MID activations (13, decision 3)
    u64 espansioni_forzate = 64; // Q
    bool chiusura_finale = true;
    // What an attempt that exhausts its search budget writes (docs/worklog/ENGINE_DIAGNOSIS.md):
    //   0 completo: the final closure, the children certificates, every file (as always;
    //     a `sessione` forks a process that does it and stays paused);
    //   1 leggero: only its numbers, written at the stop point without touching the
    //     search (LightReport): no final closure, no extraction, no fork. The job is
    //     meant to be continued; started again with a larger budget it does the same search;
    //   2 finale: as completo, and a `sessione` ends there instead of pausing.
    // It never changes the search: only what is reported when the budget ends.
    int resoconto = 0;
    bool certificati_figli = false;
    // docs/worklog/ENGINE_DIAGNOSIS.md, results shared between jobs (experiment): files of NON_PERDE
    // archive records and of hint positions written by other jobs for the same goal and
    // database (comma separated), loaded before the search; and the file this job writes
    // at its end. Not trusted: a loaded record counts only through the job's certificate.
    std::string archivio_leggi, archivio_scrivi;
    std::vector<std::string> archivio_impronte;  // content, in input order; frozen at request parsing
    int profondita_dati = 1;
    std::string formato = "auto";  // testo | binario | auto
    bool controlli_interni = false;
    u64 max_profondita = 100000;
    u64 max_ricerche_supplementari = 1000;
    // ---- test-only knobs (SOLVER 10.4, 10.6, 10.7) ----
    std::int64_t iniz_casuale = -1;   // seed of a random INIZ in [1, 1000]
    double togli_archivio = 0;        // percentage of archive records removed before extraction
    u64 togli_seme = 1;
    std::string mutazione;            // "conserva" | "senza-abbassamento" (deliberately wrong solver)
    std::string errore_scrittura;     // "testimone" | "rango" | "successore" | "foglia"
    bool estrazione_ingenua = false;  // MANCANTE: emit nothing (to show what the checker rejects)
    bool check_budget() const { return max_espansioni > 0 || max_secondi >= 0; }
    // The budget that sizes the table and decides its huge pages (0 = unlimited).
    u64 table_budget() const { return espansioni_tabella ? espansioni_tabella : max_espansioni; }
};

// Table sized from the job's budget (--mib-tabella-max, docs/worklog/WORKER_PER_JOB_COST.md):
// TABLE_BYTES_PER_EXPANSION bytes of table per expansion of the budget, rounded
// up to a multiple of TABLE_MIB_STEP MiB, at least TABLE_MIB_MIN, at most
// max_mib; max_mib for a budget in seconds only. Measured with the recommended
// options (jobs 36614, 36615): about 2 entries (80 bytes) are inserted per
// expansion; down to ~20 bytes per expansion the table loses no solution
// against 4 GiB at 10^6-10^8 expansions and is 1.1-3x faster; at 13 bytes it
// starts losing them.
inline constexpr u64 TABLE_BYTES_PER_EXPANSION = 24;
inline constexpr u64 TABLE_MIB_MIN = 16;
inline constexpr u64 TABLE_MIB_STEP = 16;
inline u64 table_mib_for_budget(u64 max_espansioni, u64 max_mib) {
    if (max_espansioni == 0) return max_mib;
    __extension__ typedef unsigned __int128 Size;
    const u64 cap = u64(1) << 40;
    constexpr u64 step_bytes = TABLE_MIB_STEP << 20;
    const Size steps = (Size(max_espansioni) * TABLE_BYTES_PER_EXPANSION + step_bytes - 1) / step_bytes;
    u64 m = u64(std::min<Size>(cap, steps * TABLE_MIB_STEP));
    if (m < TABLE_MIB_MIN) m = TABLE_MIB_MIN;
    return m < max_mib ? m : max_mib;
}

// ---------------------------------------------------------------- states (3.2)
enum class Kind : std::uint8_t { Dim, ConfCerto, ConfIndizio, Aperto };

struct ChildState {  // 32 bytes: two per cache line
    u64 pn = 1, dn = 1;        // Aperto
    std::int64_t rank = 0;     // ConfCerto
    int cond = COND_INF;       // Dim
    std::uint16_t md = 0;      // Aperto
    Kind kind = Kind::Aperto;
};
static_assert(sizeof(ChildState) == 32);

struct Outcome {
    Kind kind = Kind::Aperto;
    int cond = COND_INF;
    std::int64_t rank = 0;
    bool scelta = false;  // record: `scelta w` (true) or `tutte`
    Key witness;
    u64 pn = 1, dn = 1;
    bool terminal = false;  // MID found the node terminal by classification (no expansion)
};

struct Interrupt {
    std::string reason;
};
// Config::resoconto leggero: the search budget is exhausted and the files of the attempt
// are written; the job ends here, with none of the final phases (never caught by the search).
struct LightStop {};
struct Stall {};

// ---------------------------------------------------------------- archive (6.1)
struct ArchRec {
    Key witness;
    std::int64_t rank = 0;  // PE only
    std::uint32_t comp = 0;
    bool np = true;
    bool scelta = false;
};
inline constexpr u64 ARCH_BYTES_PER_RECORD = 96;  // estimate: node + bucket of the hash map
// Bounded regular-file read, also used to freeze continuation identity before starting a job.
std::string read_external_archive(const std::string& path, u64 mib_limit);
std::string read_bounded_regular_file(const std::string& path, u64 max_bytes);

// One full-key probe for the three stores consulted by stato(). Transient
// entries are removed as soon as neither path nor PEND needs them. Archive
// iteration/size deliberately expose only committed witnesses.
struct NodeRecord : ArchRec {
    std::int64_t pending = -1;
    int path = -1;
    bool archived = false;
};
static_assert(sizeof(NodeRecord) == 48);

class Archive {
    using Map = FlatMap<NodeRecord>;
    Map nodes_;
    std::size_t size_ = 0;
public:
    class iterator {
        friend class Archive;
        Map::iterator it_, end_;
        void skip() { while (it_ != end_ && !it_->second.archived) ++it_; }
        iterator(Map::iterator i, Map::iterator e) : it_(i), end_(e) { skip(); }
    public:
        auto& operator*() const { return *it_; }
        auto* operator->() const { return it_.operator->(); }
        iterator& operator++() { ++it_; skip(); return *this; }
        bool operator==(const iterator& o) const { return it_ == o.it_; }
        bool operator!=(const iterator& o) const { return !(*this == o); }
    };
    std::size_t size() const { return size_; }
    bool empty() const { return size_ == 0; }
    // Bytes allocated by the map (archive, path and PEND index share it).
    std::size_t allocated_bytes() const { return nodes_.bytes(); }
    iterator begin() const { return {nodes_.begin(), nodes_.end()}; }
    iterator end() const { return {nodes_.end(), nodes_.end()}; }
    NodeRecord* node(const Key& k, u64 h) { return nodes_.get(k, h); }
    const NodeRecord* node(const Key& k, u64 h) const { return nodes_.get(k, h); }
    iterator find(const Key& k, u64 h) const {
        auto it = nodes_.find(k, h);
        return {it != nodes_.end() && it->second.archived ? it : nodes_.end(), nodes_.end()};
    }
    iterator find(const Key& k) const { return find(k, key_hash(k)); }
    const ArchRec* get(const Key& k, u64 h) const {
        auto* p = node(k, h);
        return p && p->archived ? p : nullptr;
    }
    std::size_t count(const Key& k, u64 h) const { return get(k, h) != nullptr; }
    std::size_t count(const Key& k) const { return count(k, key_hash(k)); }
    ArchRec& at(const Key& k) {
        const auto* p = get(k, key_hash(k));
        if (!p) throw std::out_of_range("Archive::at");
        return const_cast<ArchRec&>(*p);
    }
    std::pair<iterator, bool> emplace(const Key& k, const ArchRec& a) {
        auto it = nodes_.emplace(k, NodeRecord{}).first;
        bool added = !it->second.archived;
        if (added) {
            static_cast<ArchRec&>(it->second) = a;
            it->second.archived = true;
            ++size_;
        }
        return {{it, nodes_.end()}, added};
    }
    iterator erase(iterator it) {
        auto& r = it->second;
        r.archived = false;
        --size_;
        if (r.path < 0 && r.pending < 0) return {nodes_.erase(it.it_), nodes_.end()};
        return ++it;
    }
    void erase(const Key& k) { auto it = find(k); if (it != end()) erase(it); }
    void set_path(const Key& k, u64 h, int depth) {
        if (depth >= 0) nodes_.emplace(k, h, NodeRecord{}).first->second.path = depth;
        else {
            auto* p = node(k, h);
            p->path = -1;
            if (!p->archived && p->pending < 0) nodes_.erase(k, h);
        }
    }
    void set_pending(const Key& k, std::int64_t index) {
        u64 h = key_hash(k);
        if (index >= 0) nodes_.emplace(k, h, NodeRecord{}).first->second.pending = index;
        else if (auto* p = node(k, h)) {
            p->pending = -1;
            if (!p->archived && p->path < 0) nodes_.erase(k, h);
        }
    }
    void prefetch(u64 h) const { nodes_.prefetch(h); }
    void prefetch_ctrl(u64 h) const { nodes_.prefetch_ctrl(h); }
    // Room for n more records (before loading a file of records, load_external).
    void reserve_more(std::size_t n) { nodes_.reserve(nodes_.size() + n); }
#ifdef SOLVER_PARALLEL
    // Parallel archive merge (ParallelTeam::finish): records absent from the map and pairwise
    // distinct, from several threads at once (FlatMap::emplace_absent_concurrent); then the count.
    bool no_nodes() const { return nodes_.empty(); }
    void emplace_absent_concurrent(const Key& k, u64 h, const ArchRec& a) {
        NodeRecord r;
        static_cast<ArchRec&>(r) = a;
        r.archived = true;
        nodes_.emplace_absent_concurrent(k, h, r);
    }
    void count_absent(std::size_t n) { nodes_.add_size(n); size_ += n; }
#endif
};

// ---------------------------------------------------------------- PEND (4.4.1)
struct PendElem {
    Key key;
    bool scelta = false;
    Key witness;
    int cond = 0;
    u64 mark = 0;
};
inline constexpr u64 PEND_BYTES_PER_ELEM = 112;

class Pend {
public:
    explicit Pend(Archive* shared = nullptr) : shared_(shared) {}
    u64 next_mark() const { return next_; }
    const PendElem* find(const Key& k) const { return find(k, key_hash(k)); }
    const PendElem* find(const Key& k, u64 h) const {
        if (v_.empty()) return nullptr;
        if (shared_) {
            const NodeRecord* r = shared_->node(k, h);
            return r && r->pending >= 0 ? &v_[r->pending] : nullptr;
        }
        const std::size_t* i = idx_.get(k, h);
        return i ? &v_[*i] : nullptr;
    }
    void add(const Key& k, bool scelta, const Key& w, int cond) {
        v_.push_back(PendElem{k, scelta, w, cond, next_++});
        index(k, v_.size() - 1);
    }
    std::size_t size() const { return v_.size(); }
    bool empty() const { return v_.empty(); }
    std::size_t tail_begin(u64 s) const;
    // Removes the elements with mark >= s that satisfy pred (all of them if
    // pred is empty); returns them in order.
    template <class P>
    std::vector<PendElem> take_tail(u64 s, P pred);
    std::vector<PendElem>& raw() { return v_; }
    void clear() {
        if (shared_) for (const auto& e : v_) shared_->set_pending(e.key, -1);
        v_.clear();
        idx_.clear();
    }

private:
    void reindex_from(std::size_t i) {
        for (; i < v_.size(); ++i) index(v_[i].key, i);
    }
    void index(const Key& k, std::size_t i) {
        if (shared_) shared_->set_pending(k, i);
        else idx_[k] = i;
    }
    Archive* shared_ = nullptr;
    std::vector<PendElem> v_;
    FlatMap<std::size_t> idx_;
    u64 next_ = 0;
};

template <class P>
std::vector<PendElem> Pend::take_tail(u64 s, P pred) {
    if (v_.empty() || v_.back().mark < s) return {};
    std::size_t b = tail_begin(s);
    if (b == v_.size()) return {};  // empty tail: nothing to take, no allocation
    std::vector<PendElem> taken, kept;
    for (std::size_t i = b; i < v_.size(); ++i) {
        if (pred(v_[i])) {
            taken.push_back(v_[i]);
            if (shared_) shared_->set_pending(v_[i].key, -1);
            else idx_.erase(v_[i].key);
        } else {
            kept.push_back(v_[i]);
        }
    }
    v_.resize(b);
    for (auto& e : kept) v_.push_back(e);
    reindex_from(b);
    return taken;
}

// ---------------------------------------------------------------- results
enum class Esito { NonPerde, Perde, PerdeIndizio, Ignoto };
const char* esito_name(Esito e);

struct RootResult {
    Esito esito = Esito::Ignoto;
    std::string motivo;  // IGNOTO only
};

// Per-child data of 2.6.
struct ChildTrack {
    u64 espansioni = 0, visite = 0;
    bool ripetizione_radice = false;
};

// Terminal status of a classified node for G_X (3.1).
enum class Term : std::uint8_t { Internal, Good, BadCertain, Indizio };

// ---------------------------------------------------------------- suspension
// docs/worklog/JOB_CONTINUATION.md. Called when the search-phase expansion budget
// is exhausted, at the exact point where the search would raise INTERRUZIONE.
// false: the search raises INTERRUZIONE as always. true: the budget has been
// raised (Session::continue_budget) and the search goes on from that very point,
// as if the budget had been larger from the start.
class Session;
struct Suspender {
    virtual ~Suspender() = default;
    virtual bool pause(Session& s) = 0;
};
// Config::resoconto leggero (docs/worklog/ENGINE_DIAGNOSIS.md): writes the files of an attempt whose
// search budget is exhausted, at the stop point, reading the session only (the search
// state, its counters and the instance are left exactly as they are).
struct LightReport {
    virtual ~LightReport() = default;
    virtual void write(Session& s) = 0;
};

// ---------------------------------------------------------------- the session (2.1)
class Session {
public:
#ifdef SOLVER_PARALLEL
    friend class ParallelTeam;
    class ParallelTeam* team = nullptr;
    bool sample_search = false;
#endif
    Session(const Config& cfg, Instance& inst, const Lemmas* lemmas, Stats& st);

    // RICERCA (3.9) with the mode switch of `certifica_perde` (2.3).
    RootResult solve(const Key& r);
    // Extraction (6.4-6.6) of a certificate of type np for root r. On failure
    // returns false and sets `why` (estrazione_fallita, ...).
    bool extract(const Key& r, bool np, Certificate& out, std::string& why);
    // A certificate for a terminal or archived node (6.9): extract() handles it.

    // Data for figli.txt (2.6).
    std::string child_data(const Key& r);
    // figli.txt of a light report (Config::resoconto leggero): the same lines, from the
    // table, the archive and the activations on the stack as they are at a budget stop.
    // Read-only: no classification, no database read, no counter, no table write.
    std::string light_child_data(const Key& r);
    // Laboratory 2: training rows of the searched tree (Config::lab2.dump). Read-only on the
    // search state; the database is read without counting. Called by solve() at its end.
    void lab2_dump(const Key& r, Esito esito);
    // Search time of the activation in progress (not yet added to st.tempo_ricerca).
    u64 live_search_micros() const { return in_search_ ? active_micros_since(search_t0_) : 0; }
    // Indizio leaves and principal variation (best effort, 2.6).
    std::string indizio_report(const Key& r);
    bool root_in_archive(const Key& r, bool& np) const;

    // Public for the test/inspection code.
    const Config& cfg;
    Instance& inst;
    const Lemmas* lemmas;
    Stats& st;
    TT tt;
    Archive arch;
#ifdef SOLVER_PARALLEL
    // Archive of a parallel team, not merged into arch (docs/worklog/SERIAL_TAIL.md): the
    // team's shards, kept by ParallelTeam::finish when the team ends with a proof. The
    // extraction reads it through archived(); merge_team_archive() (parallel.cpp) moves it into
    // arch before anything else uses arch. A key lives in exactly one shard.
    struct TeamArchive {
        std::vector<CompactArchive> shards;  // built with their final count (they do not move)
        const TT* tt = nullptr;
        // parallel.cpp: the record of k in its shard, its witness key generated back with view
        bool get(const Key& k, u64 h, ArchRec& out, Instance& view, const Archive* arch, int goal) const;
        std::size_t bytes() const {
            std::size_t n = 0;
            for (const auto& s : shards) n += s.bytes();
            return n;
        }
    };
    void merge_team_archive();
    // The archive record of k, in arch or in the team archive; view generates the witness key of
    // a team record (the calling thread's instance). False if k has no record.
    bool archived(const Key& k, ArchRec& out, Instance& view) const {
        const u64 h = key_hash(k);
        if (const ArchRec* a = arch.get(k, h)) {
            out = *a;
            return true;
        }
        return team_archive && team_archive->get(k, h, out, view, &arch, cfg.goal);
    }
#endif
    Pend pend;
    Clock::time_point t_start;
    bool mode_certo;  // may switch to true with certifica_perde

    // docs/worklog/ENGINE_DIAGNOSIS.md, results shared between jobs (experiment). load: the NON_PERDE
    // records of the file become archive records (those already present are kept), its hint
    // positions go to a side set read when a node is seen for the first time; returns
    // records and hints loaded. save: the NON_PERDE archive records and the INDIZIO entries.
    std::pair<u64, u64> load_external(const std::string& path, const std::string& expected_hash = "");
    std::pair<u64, u64> save_external(const std::string& path);
    // Start the extraction phase budget (6.6, 4.3.3).
    void begin_extraction_budget();
    // Remove a percentage of archive records (test of 10.7).
    void inject_missing(double percent, u64 seed);
    Term term_of(const Key& k, const Classification& c);
    Classification classify_counted(const Key& k, std::uint8_t prepared = 255);
    u64 extraction_expansions_used() const { return ex_used_; }

    // ---- suspension and continuation (docs/worklog/JOB_CONTINUATION.md)
    Suspender* suspender = nullptr;
    LightReport* light_report = nullptr;
    // New search budget, once the owner of cfg has raised cfg.max_espansioni to it:
    // with the clock, the only state that changes when a paused search goes on.
    void continue_budget(u64 max_espansioni);
    // Wall time spent paused is not the job's: the clock moves forward by it.
    void shift_clock(Clock::duration d) { t_start += d; paused_ += d; }
    Clock::time_point active_now() const { return Clock::now() - paused_; }
    u64 active_micros_since(Clock::time_point t) const {
        return std::chrono::duration_cast<std::chrono::microseconds>(active_now() - t).count();
    }
    // Where the search stands (diagnostics of a pause; never read by the search).
    u64 search_expansions_used() const { return exp_used_; }
    std::size_t path_length() const { return path_.size(); }
    bool in_closure() const { return in_closure_ > 0; }

    // Pure number calculations, also inspected directly by the arithmetic tests.
    std::pair<u64, u64> iniz(const Key& k, int depth = -1, u64 run = 0) const;
    std::pair<u64, u64> iniz_base(const Key& k, int depth, u64 run) const;  // iniz without the book hints
    u64 threshold_g(u64 x) const;
    u64 scratch_bytes() const { return comp_scratch_.capacity() * sizeof(std::tuple<Key, bool, Key>); }
    u64 release_pause_scratch() noexcept;

private:
    // ---- search
    RootResult search_root(const Key& r);
    // hn == key_hash(n), passed down from the parent's list (checked by --controlli-interni).
    Outcome mid(const Key& n, u64 hn, int d, u64 thp, u64 thd, bool inc);
    ChildState child_state(const Key& c, u64 h, int dc, std::uint8_t prepared = 255);
    void exit_activation(const Key& n, u64 hn, int d, u64 s, TTEntry e, Outcome& R, u64 exp_before);
    Outcome compute_outcome(const Key& n, const std::vector<Key>& F, const std::vector<ChildState>& S, u64 p, u64 q);
    // depth: depth of k on the path (-1 unknown); run: reversible plies that
    // end in k along the path (0 unknown). Both used only by lab options.
    std::pair<u64, u64> iniz_lab(const Key& k, int depth, u64 run) const;
    bool resolved(const Key& r, RootResult& out);
    // ---- archive
    void arch_add_component(const std::vector<std::tuple<Key, bool, Key>>& recs);
    void ensure_archive_room(u64 records) const;
    void arch_add_pe(const Key& n, bool scelta, const Key& w, std::int64_t rank,
                     const std::vector<Key>* F = nullptr, const std::vector<ChildState>* S = nullptr);
    void tt_copy(const Key& k, TTState s);
    // ---- budget, guard, progress
    void set_limits();
    void budget_expansion();
    void check_time();
    void progress() { guard_count_ = 0; }
    void guard_iteration();
    // ---- closure (4.3.2), closure.cpp
    void closure(const Key& r, bool final_phase);
    // ---- extraction helpers, extract.cpp
    bool extract_np(const Key& r, Certificate& c, std::string& why);
    bool extract_pe(const Key& r, Certificate& c, std::string& why, bool& cycle);
    int supplementary(const Key& q);  // 1 NON_PERDE, 0 PERDE, -1 other
    std::uint32_t ref_index(Certificate& c, const Lemma& l);
    // ---- internal checks (10.6)
    void check_invariants();
    bool record_valid_np(const Key& q, bool scelta, const Key& w, const std::function<bool(const Key&)>& cov);

    // path (4.4.1)
    std::vector<Key> path_;
    // Per-depth scratch of MID, reused: no allocation per expansion. Indexed by
    // the length of the path at entry, so a nested search never shares a frame.
    struct Frame {
        struct Children {
            Key parent;
            bool valid = false;
            std::vector<Key> F;
            std::vector<u64> H;
        } primary;
        std::unique_ptr<Children> secondary;
        Children& children(unsigned i) {
            if (!i) return primary;
            if (!secondary) secondary = std::make_unique<Children>();
            return *secondary;
        }
        unsigned recent = 0;
        std::vector<ChildState> S;  // their states
        std::vector<std::int8_t> term_seen;
        std::vector<ChildState> term_state;
        std::vector<std::uint8_t> db_values;
        TTLocal local;  // MID's entry when the bucket is all locked
    };
#if !defined(SOLVER_TT_RIGHE) && !defined(_GLIBCXX_DEBUG)
    static_assert(sizeof(Frame) <= 256, "two frames per libstdc++ 512-byte block");
#endif
    std::deque<Frame> frames_;
    Frame& frame(std::size_t level) {
        while (frames_.size() <= level) frames_.emplace_back();
        return frames_[level];
    }
    bool mutate_keep_ = false, mutate_nolower_ = false;
    bool batch_classification_ = false;
    u64 hp_threshold_ = UINT64_MAX;  // expansions before the table goes to huge pages (0: at once)
    u64 next_growth_ = UINT64_MAX;
    SuccessorCache successors_;
    std::vector<std::tuple<Key, bool, Key>> comp_scratch_;
    FlatMap<std::uint8_t> ext_hints_;  // hint positions of other jobs (load_external)
    u64 ext_hint_hits_ = 0;
    // budget
    bool extraction_phase_ = false;
    bool ex_started_ = false;
    int in_closure_ = 0;  // > 0 inside closure(): diagnostics of a pause only
    bool trace_ = false;  // DAMA_SOLVER_TRACE: MID entries and exits on stderr
    u64 exp_limit_ = 0, exp_used_ = 0;  // search phase
    u64 ex_limit_ = 0, ex_used_ = 0;    // extraction phase
    double sec_limit_ = -1, ex_sec_limit_ = -1;
    Clock::time_point ex_start_;
    Clock::duration paused_{};  // also subtract pauses from timers already on the stack
    u64 guard_count_ = 0;
    u64 closure_interval_ = 0, next_closure_ = UINT64_MAX;
    u64 iter_total_ = 0;
    std::uint32_t comp_id_ = 0;
    u64 supp_done_ = 0;
    std::unordered_set<Key, KeyHash> lemmas_seen_;
    // per-child tracking for 2.6
    std::unordered_map<Key, ChildTrack, KeyHash> track_;
    u64 live_child_before_ = 0;  // st.espansioni when the depth-1 activation on the path was entered
    bool in_search_ = false;     // inside MID(root): search_t0_ is its start (light reports)
    Clock::time_point search_t0_{};
    Key root_;
    std::vector<Key> scratch_;

    // ---- laboratory 1: path context (only when a lab option needs it)
    std::vector<u64> rev_run_;            // reversible plies ending at path_[i]
    std::vector<std::uint32_t> tca_run_;  // consecutive TCA raises ending at depth i
    u64 child_run(const Key& c) const;    // reversible plies ending in a child of path_.back()

public:
    // Diagnostics of laboratory 1 (--diagnosi si): never read by the search.
    struct DiagLevel {
        u64 p = 0, q = 0, thp = 0, thd = 0;  // at the last descent from this depth
        std::uint32_t open = 0, old = 0, nf = 0;
        std::uint8_t first = 0, inc_in = 0, raised = 0, orn = 0;
    };
    struct Diag {
        static constexpr int NB = 7;  // depth buckets: 0-9, 10-99, ..., >= 10^6
        u64 exp_first[NB] = {}, exp_re[NB] = {}, act[NB] = {}, act_inc[NB] = {}, raises[NB] = {};
        u64 exit_p[NB] = {}, exit_q[NB] = {}, exit_solved[NB] = {}, exit_thrown[NB] = {};
        u64 reached[NB] = {};  // activations entered exactly at depth 10^k
        std::unordered_set<u64> seen[3];  // hashes expanded at depth >= 100, 1000, 10000
        u64 deep_exp[3] = {};
        std::vector<DiagLevel> lev;
        std::string deepest;   // report of the deepest path seen (powers of two from 1024)
        u64 deepest_d = 0, next_report = 1024;
        std::string interrupt_path;  // report of the path at an interrupt for depth
        static int bucket(u64 d) { int b = 0; while (d >= 10 && b < NB - 1) d /= 10, ++b; return b; }
    };
    std::unique_ptr<Diag> diag_;
    std::string diag_text() const;
    std::string path_report(const char* why) const;

public:
    std::unordered_map<Key, ChildTrack, KeyHash>& track() { return track_; }
    std::unordered_map<Key, std::string, KeyHash> child_certs_;  // 6.9: child -> certificate hash
    u64 arch_bytes() const { return (arch.size() + ext_hints_.size()) * ARCH_BYTES_PER_RECORD; }
#ifdef SOLVER_PARALLEL
public:
    // Last member (Session::TeamArchive): placed after every member of the search, so that their
    // layout, and the team's rate, stay those of the build without it.
    std::unique_ptr<TeamArchive> team_archive;
    // Root of the team's leader (docs/worklog/X_MOVE_RACE.md), read only at the activation of path index 0
    // of the session the team marks as the leader's. root_only_: text of the only root move the
    // leader considers (measurement option, empty = every move); root_allow_: its mask over the root
    // frame's children, built at the first expansion; root_watch_: report the root's child numbers
    // to the team at every root iteration.
    std::string root_only_;
    std::vector<std::uint8_t> root_allow_;
    bool root_watch_ = false;
    int watch_line_ = 0;  // > 0: this session runs the search task of that split line
    unsigned line_ = 0;   // the split line of the task this session runs (second-level masks)
    u64 recall_seen_ = 0; // last second-level recall this session checked
    const std::uint8_t* root_filter(const Key& n, const std::vector<Key>& F, bool orn);
#endif
};

}  // namespace solver
