// Dama instance (SOLVER 8.1, 8.2): core/ for moves, egdb_raw/ or the fake
// table of CERTIFICATE_SPEC 5.4 for the database. Not trusted.
#include "instance.hpp"
#include "prof.hpp"

#include "dama/core.hpp"
#include "dama/solver.hpp"
#include "egdb_raw/egdb_raw.hpp"
#include "egdb/egdb.hpp"
#include "../../egdb_raw/src/generated/tables.hpp"

#include <algorithm>
#include <bit>
#include <fstream>
#include <filesystem>
#include <iomanip>
#include <map>
#include <sstream>
#include <unordered_set>

namespace solver {

dama::Position key_to_pos(const Key& k) {
    dama::Position p;
    p.white = k.white;
    p.black = k.black;
    p.kings = k.kings;
    p.side = k.side == 0 ? dama::WHITE : dama::BLACK;
    return p;
}

Key pos_to_key(const dama::Position& p) {
    Key k;
    k.white = p.white;
    k.black = p.black;
    k.kings = p.kings;
    k.side = p.side == dama::WHITE ? 0 : 1;
    return k;
}

// core square n = bit n-1  ->  egdb_raw square n = bit square_to_bit(n) (8.2).
std::uint32_t core_mask_to_egdb(std::uint32_t m) {
    std::uint32_t r = 0;
    while (m) {
        int i = std::countr_zero(m);
        m &= m - 1;
        r |= std::uint32_t(1) << egdb_raw::square_to_bit(i + 1);
    }
    return r;
}

egdb_raw::Position key_to_egdb(const Key& k) {
    egdb_raw::Position e;
    e.white = core_mask_to_egdb(k.white);
    e.black = core_mask_to_egdb(k.black);
    e.kings = core_mask_to_egdb(k.kings);
    // core::WHITE = 0, egdb_raw::Color::White = 1 (SOLVER 12.3 point 5).
    e.to_move = k.side == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black;
    return e;
}

namespace {

// Laboratory 2 geometry (core/include/dama/core.hpp: bit i is on rank i/4, file
// 2*(i%4) + rank%2). The squares a man of each colour steps to without capturing.
constexpr std::uint32_t lab2_step(int i, int dr) {
    const int r = i / 4, c = 2 * (i % 4) + r % 2, r2 = r + dr;
    std::uint32_t m = 0;
    if (r2 < 0 || r2 > 7) return 0;
    for (int dc : {-1, 1}) {
        const int c2 = c + dc;
        if (c2 >= 0 && c2 <= 7 && c2 % 2 == r2 % 2) m |= std::uint32_t(1) << (4 * r2 + c2 / 2);
    }
    return m;
}
constexpr std::uint32_t lab2_fwd_white(int i) { return lab2_step(i, -1); }
constexpr std::uint32_t lab2_fwd_black(int i) { return lab2_step(i, +1); }
static_assert(lab2_fwd_white(28) == ((1u << 24) | (1u << 25)));  // square 29 -> 25, 26
static_assert(lab2_fwd_white(24) == (1u << 20));                 // square 25 -> 21 (edge)
static_assert(lab2_fwd_black(3) == ((1u << 6) | (1u << 7)));     // square 4 -> 7, 8
// The same, as tables (read per man at run time), and the four neighbours of a square (where
// a king steps: in Italian draughts a king moves one square, REGOLE).
struct Lab2Geo {
    std::uint32_t fwd[2][32], around[32];
    std::uint32_t adv_plane[2][3];  // squares whose advancement (White: 7 - rank; Black: rank) has bit k set
};
constexpr Lab2Geo lab2_geo() {
    Lab2Geo g{};
    for (int i = 0; i < 32; ++i) {
        g.fwd[0][i] = lab2_fwd_white(i), g.fwd[1][i] = lab2_fwd_black(i);
        g.around[i] = g.fwd[0][i] | g.fwd[1][i];
        for (int k = 0; k < 3; ++k) {
            if (((7 - i / 4) >> k) & 1) g.adv_plane[0][k] |= std::uint32_t(1) << i;
            if (((i / 4) >> k) & 1) g.adv_plane[1][k] |= std::uint32_t(1) << i;
        }
    }
    return g;
}
constexpr Lab2Geo LAB2_GEO = lab2_geo();
// Moves of the side to move of p when it has no capture: every quiet move gives a different
// position, so this is count_successors(p) for such a position (checked against it on every
// row of the training dump: Lab2Features with LAB2_NEED_VERIFICA).
inline int lab2_quiet_moves(const dama::Position& p) {
    const int s = p.side == dama::WHITE ? 0 : 1;
    const std::uint32_t mine = s == 0 ? p.white : p.black, empty = ~(p.white | p.black);
    int n = 0;
    for (std::uint32_t m = mine & ~p.kings; m; m &= m - 1) n += std::popcount(LAB2_GEO.fwd[s][std::countr_zero(m)] & empty);
    for (std::uint32_t m = mine & p.kings; m; m &= m - 1) n += std::popcount(LAB2_GEO.around[std::countr_zero(m)] & empty);
    return n;
}
inline int lab2_adv(std::uint32_t men, int s) {
    return std::popcount(men & LAB2_GEO.adv_plane[s][0]) + 2 * std::popcount(men & LAB2_GEO.adv_plane[s][1]) +
           4 * std::popcount(men & LAB2_GEO.adv_plane[s][2]);
}
// the 8 central squares: ranks 2-5, files 2-5 (squares 10, 11, 14, 15, 18, 19, 22, 23)
constexpr std::uint32_t LAB2_CENTRE = (1u << 9) | (1u << 10) | (1u << 13) | (1u << 14) | (1u << 17) | (1u << 18) |
                                      (1u << 21) | (1u << 22);

u64 current_rss_bytes() {
    std::ifstream in("/proc/self/status");
    std::string line;
    while (std::getline(in, line)) {
        if (line.rfind("VmRSS:", 0) == 0) {
            std::istringstream ss(line.substr(6));
            u64 kb = 0;
            ss >> kb;
            return kb * 1024;
        }
    }
    return 0;
}

class FakeTable {
public:
    explicit FakeTable(const std::string& bytes) {
        hash_ = sha256_hex(normalize_crlf(bytes));
        auto lines = split_lines(bytes);
        auto bad = [](const TextLine& l, const std::string& why) {
            throw UsageError("tabella finta, riga " + std::to_string(l.number) + ": " + why);
        };
        if (lines.size() < 3) throw UsageError("tabella finta troncata");
        if (lines[0].tok != std::vector<std::string>{"TABELLA-FINTA", "1"}) bad(lines[0], "atteso 'TABELLA-FINTA 1'");
        const auto& c = lines[1].tok;
        if (c.size() != 2 || c[0] != "copertura" || c[1].empty() || c[1].size() > 9 ||
            c[1].find_first_not_of("0123456789") != std::string::npos || (c[1].size() > 1 && c[1][0] == '0'))
            bad(lines[1], "atteso 'copertura <n>'");
        coverage_ = std::stoi(c[1]);
        bool ended = false;
        for (std::size_t i = 2; i < lines.size(); ++i) {
            const auto& t = lines[i].tok;
            if (ended) bad(lines[i], "testo dopo 'fine'");
            if (t[0] == "fine" && t.size() == 1) {
                ended = true;
                continue;
            }
            if (t.size() < 2 || t.size() > 3) bad(lines[i], "riga");
            dama::Position p;
            if (!dama::parse_fen(t[0], p) || dama::to_fen(p) != t[0]) bad(lines[i], "FEN non canonico");
            Entry e;
            if (t[1] == "V") e.value = 0;
            else if (t[1] == "P") e.value = 1;
            else if (t[1] == "S") e.value = 2;
            else if (t[1] == "?") e.value = 3;
            else bad(lines[i], "valore");
            if (t.size() == 3) {
                if (t[2] != "cert") bad(lines[i], "atteso cert");
                e.cert = true;
            }
            if (!entries_.emplace(pos_to_key(p), e).second) bad(lines[i], "posizione ripetuta");
        }
        if (!ended) throw UsageError("tabella finta: manca 'fine'");
    }
    struct Entry {
        int value = 3;  // 0 V, 1 P, 2 S, 3 unknown
        bool cert = false;
    };
    bool covers(int white_pieces, int black_pieces) const {
        return white_pieces <= coverage_ && black_pieces <= coverage_;
    }
    Entry lookup(const Key& k) const {
        auto it = entries_.find(k);
        return it == entries_.end() ? Entry{} : it->second;
    }
    const std::string& hash() const { return hash_; }

private:
    std::string hash_;
    int coverage_ = 0;
    std::map<Key, Entry> entries_;
};

class DamaInstance final : public Instance {
public:
#ifdef SOLVER_PROFILE
    ~DamaInstance() override {
        if (!leaf_reads_) return;
        std::fprintf(stderr, "COSTO-FOGLIE reads %llu distinct %zu hits256 %llu hits4096 %llu hits65536 %llu early %llu single %llu blocks %llu checkpoint_hits %llu checkpoint_builds %llu bytes %llu\n",
            (unsigned long long)leaf_reads_, leaf_seen_.size(), (unsigned long long)leaf_hits_[0],
            (unsigned long long)leaf_hits_[1], (unsigned long long)leaf_hits_[2],
            (unsigned long long)leaf_stats_.early, (unsigned long long)leaf_stats_.single_value,
            (unsigned long long)leaf_stats_.block_lookups, (unsigned long long)leaf_stats_.checkpoint_hits,
            (unsigned long long)leaf_stats_.checkpoint_builds, (unsigned long long)leaf_stats_.bytes_scanned);
    }
#endif
    explicit DamaInstance(const DamaDbConfig& cfg) : cfg_(cfg) {
        PROF_SCOPE(apertura_db);
        if (cfg.kind == "kingsrow2") {
            u64 before = current_rss_bytes();
            try {
                if (cfg.raw_reader) db_ = egdb_raw::Database::open(cfg.path);
                else {
                    egdb::Options opts;
                    opts.flat_max_pieces = 0; // no eager private decoding in 28 workers
                    opts.index_image = cfg.index_image;  // --indice-db: shared index image, no .idx1 parsed
                    fast_ = egdb::Database::open(cfg.path, opts);
                }
            } catch (const std::exception& e) {
                throw UsageError(std::string("database kingsrow2 non apribile: ") + e.what());
            }
            index_bytes_ = current_rss_bytes() - std::min(before, current_rss_bytes());
            identity_ = DbIdentity{DbKind::Kingsrow2, db_ ? db_->manifest().sha256_hex : fast_manifest()};
        } else if (cfg.kind == "finta") {
            std::string bytes;
            try {
                bytes = read_file(cfg.path);
            } catch (const std::exception& e) {
                throw UsageError(e.what());
            }
            fake_ = std::make_unique<FakeTable>(bytes);
            identity_ = DbIdentity{DbKind::Finta, fake_->hash()};
        } else if (cfg.kind != "nessuno") {
            throw UsageError("database sconosciuto: " + cfg.kind);
        }
    }

    bool abstract() const override { return false; }
#ifdef SOLVER_PARALLEL
    std::unique_ptr<Instance> worker_view() const override {
        auto view = std::make_unique<DamaInstance>(DamaDbConfig{});
        view->cfg_ = cfg_;
        view->db_ = db_;
        view->fast_ = fast_;
        view->fake_ = fake_;
        view->identity_ = identity_;
        view->index_bytes_ = index_bytes_;
        return view;
    }
#endif
    int side(const Key& k) const override { return k.side; }
    unsigned initial_mobility(const Key& k) override { return dama::count_successors(key_to_pos(k)); }

    // The old conversion path (generate, convert, sort): used by extraction,
    // self-check, internal checks and the trivial solver, and as the
    // independent twin of ordered_children in the tests (`confronta-figli`).
    void successors(const Key& k, std::vector<Key>& out) override {
        dama::SuccessorList list;
        dama::generate_successors(key_to_pos(k), list);
        out.clear();
        for (const auto& p : list) out.push_back(pos_to_key(p));
        std::sort(out.begin(), out.end());  // 13-byte key order (3.11)
    }
    // Search path: core's solver-facing generator returns the children already
    // unique and in the order of 3.11 (solver_key_less == Key::operator<),
    // with their hashes, in one pass and without allocation. Default: the
    // baseline hash (SolverHash::Legacy == key_hash). SOLVER_HASH_ZOBRIST:
    // the incremental hash from the parent's context {h, material}. The
    // material field of the output is not consumed by the solver, so no
    // material is computed for the context.
    void ordered_children(const Key& k, u64 h, std::vector<Key>& out, std::vector<u64>& hashes) override {
        const dama::Position p = key_to_pos(k);
#ifdef SOLVER_HASH_ZOBRIST
        const int n = dama::generate_solver_successors(p, dama::SolverContext{h, 0}, gen_,
                                                       dama::SolverHash::Incremental);
#else
        (void)h;
        const int n = dama::generate_solver_successors(p, dama::SolverContext{0, 0}, gen_, dama::SolverHash::Legacy);
#endif
        out.resize(std::size_t(n));
        hashes.resize(std::size_t(n));
        Key* ko = out.data();
        u64* ho = hashes.data();
        for (int i = 0; i < n; ++i) {
            const dama::SolverSuccessor& c = gen_.child[i];
            ko[i].white = c.key.white;
            ko[i].black = c.key.black;
            ko[i].kings = c.key.kings;
            ko[i].side = std::uint8_t(c.key.side);
            ho[i] = c.hash;
        }
    }

    void prepare_classifications(const std::vector<Key>& keys, std::vector<std::uint8_t>& values) override {
        if (!fast_ || !cfg_.batch) return;
        values.assign(keys.size(), 255);
        batch_pos_.clear();
        batch_ids_.clear();
        for (std::size_t i = 0; i < keys.size(); ++i) {
            const Key& k = keys[i];
            const auto p = key_to_pos(k);
            if (!dama::has_legal_move(p)) { values[i] = 16; continue; }
            Reason reason = Reason::Nessuno;
            if (dama::has_capture_either_side(p))
                reason = dama::has_capture(p) ? Reason::PresaAlTratto : Reason::PresaAvversaria;
            else if (!k.white || !k.black) reason = Reason::SenzaPezzi;
            else if (cfg_.ablation >= 0 && std::popcount(k.white | k.black) > cfg_.ablation)
                reason = Reason::Ablazione;
            if (reason != Reason::Nessuno) { values[i] = 32 + std::uint8_t(reason); continue; }
            batch_pos_.push_back(p);
            batch_ids_.push_back(i);
        }
        batch_values_.resize(batch_pos_.size());
        { PROF_SCOPE(database);
          fast_->lookup_batch(batch_pos_.data(), batch_pos_.size(), batch_values_.data()); }
        for (std::size_t i = 0; i < batch_ids_.size(); ++i) values[batch_ids_[i]] = std::uint8_t(batch_values_[i]);
    }

    Classification classify(const Key& k) override { return classify_prepared(k, 255); }
    Classification classify_prepared(const Key& k, std::uint8_t prepared) override {
        Stats& s = st();
        ++s.classificazioni;
        Classification c;
        const dama::Position p = key_to_pos(k);
        if (prepared != 255 && prepared >= 16) {
            c.kind = prepared == 16 ? ClassKind::SenzaMosse : ClassKind::NonFoglia;
            if (prepared != 16) c.reason = Reason(prepared - 32);
            return c;
        }
        if (prepared == 255) {
        if (!dama::has_legal_move(p)) {  // step 1 (= count_successors(p) == 0, without the list)
            c.kind = ClassKind::SenzaMosse;
            return c;
        }
        c.kind = ClassKind::NonFoglia;
        // steps 2 and 3 in their order: one test for "a capture for either
        // side" (the common answer is no), then which side
        if (dama::has_capture_either_side(p)) {
            c.reason = dama::has_capture(p) ? Reason::PresaAlTratto : Reason::PresaAvversaria;
            return c;
        }
        if (k.white == 0 || k.black == 0) {  // step 4
            c.reason = Reason::SenzaPezzi;
            return c;
        }
        if (!db_ && !fast_ && !fake_) {  // nessuno: steps 5-8 give non_coperta
            c.reason = Reason::NonCoperta;
            return c;
        }
        const int nw = std::popcount(k.white), nb = std::popcount(k.black);
        if (cfg_.ablation >= 0 && nw + nb > cfg_.ablation) {  // step 5 (8.4)
            c.reason = Reason::Ablazione;
            return c;
        }
        if (fake_) {
            if (!fake_->covers(nw, nb)) {  // step 6
                ++s.copertura_non_coperta;
                c.reason = Reason::NonCoperta;
                return c;
            }
            ++s.letture_database;
            auto e = fake_->lookup(k);  // step 7
            if (e.value == 3) {
                ++s.letture_sconosciuto;
                c.reason = Reason::Sconosciuto;
                return c;
            }
            c.kind = ClassKind::Foglia;
            c.value = e.value == 0 ? Val::V : e.value == 1 ? Val::P : Val::S;
            c.cert = e.cert;
            count_value(c.value);
            return c;
        }
        } // no prepared classification: geometry, ablation, and fake table
        // kingsrow2
        if (fast_) {
            egdb::Value v;
            u64 sampled_micros = 0;
            { PROF_SCOPE(database);
              if (cfg_.timing_sample && ((s.letture_database + 1) & 63) == 0) {
                  const auto t0 = Clock::now();
                  v = fast_->lookup(p);
                  sampled_micros = 64 * micros_since(t0);
              } else v = prepared == 255 ? fast_->lookup(p) : egdb::Value(prepared); }
            if (v == egdb::Value::NotCovered || v == egdb::Value::NotStored) {
                if (v == egdb::Value::NotStored) ++s.copertura_non_memorizzata;
                else ++s.copertura_non_coperta;
                c.reason = Reason::NonCoperta;
                return c;
            }
            s.tempo_letture_database_stima += sampled_micros;
            ++s.letture_database;
            if (v == egdb::Value::Unknown) {
                ++s.letture_sconosciuto;
                c.reason = Reason::Sconosciuto;
                return c;
            }
            if (!egdb::is_wld(v)) throw InternalError("egdb: risultato inatteso dopo i controlli geometrici");
            c.kind = ClassKind::Foglia;
            c.value = v == egdb::Value::Win ? Val::V : v == egdb::Value::Draw ? Val::P : Val::S;
            c.cert = false;
            count_value(c.value);
            return c;
        }
        egdb_raw::Material m;
        const int nw = std::popcount(k.white), nb = std::popcount(k.black);
        m.wk = std::popcount(k.white & k.kings);
        m.wm = nw - m.wk;
        m.bk = std::popcount(k.black & k.kings);
        m.bm = nb - m.bk;
        const egdb_raw::Position e = key_to_egdb(k);
        auto cov = db_->coverage(m, e.to_move);
        if (cov != egdb_raw::Coverage::Stored) {  // step 6
            if (cov == egdb_raw::Coverage::NotStored) ++s.copertura_non_memorizzata;
            else ++s.copertura_non_coperta;
            c.reason = Reason::NonCoperta;
            return c;
        }
        ++s.letture_database;
        PROF_SCOPE(database);
        egdb_raw::Result r;
        if (cfg_.timing_sample && (s.letture_database & 63) == 0) {
            auto t0 = Clock::now();
            r = db_->lookup(e);
            s.tempo_letture_database_stima += 64 * micros_since(t0);
        } else {
            r = db_->lookup(e);
        }
        switch (r) {  // step 7
            case egdb_raw::Result::Win: c.value = Val::V; break;
            case egdb_raw::Result::Draw: c.value = Val::P; break;
            case egdb_raw::Result::Loss: c.value = Val::S; break;
            case egdb_raw::Result::Unknown:
                ++s.letture_sconosciuto;
                c.reason = Reason::Sconosciuto;
                return c;
            default:
                throw InternalError("egdb_raw: risultato inatteso dopo copertura Stored");
        }
        c.kind = ClassKind::Foglia;  // step 8: Kingsrow labels are never certified
        c.cert = false;
        count_value(c.value);
        return c;
    }

    // Laboratory 1: heuristic class for INIZ only (instance.hpp). Never a
    // terminal: the search classifies with classify() as always. The database
    // is read without counting (the counters of 9.1 describe the search).
    int iniz_valore(const Key& k, int goal, int mode) override {
        if (mode <= 1) return material_class(key_to_pos(k), goal);
        PROF_SCOPE(quiete);
        qnodes_ = 0;
        return quiesce(key_to_pos(k), goal, 0);
    }

    std::pair<unsigned, int> iniz_mobilita_valore(const Key& k, int goal, int mode, int* pieces) override {
        if (mode != 2) return Instance::iniz_mobilita_valore(k, goal, mode, pieces);
        PROF_SCOPE(quiete);
        const dama::Position p = key_to_pos(k);
        qnodes_ = 0;
        const bool cap = dama::has_capture(p);
        lab2_key_ = k, lab2_cap_ = cap;  // read by lab2_features (laboratory 2)
        if (pieces) {
            // docs/worklog/ENGINE_DIAGNOSIS.md: the same quiescence, which also reports the pieces left
            // at the end of its line (same visits, same values, same qnodes_ limit)
            if (cap) {
                dama::SuccessorList captures;
                dama::generate_successors(p, captures);
                return {unsigned(captures.size), quiesce_pieces(p, goal, 0, *pieces, &captures)};
            }
            *pieces = std::popcount(p.white | p.black);
            const unsigned mobility = dama::count_successors(p);
            return {mobility, quiet_value(p, goal, mobility != 0)};
        }
        if (cap) {
            // count_successors would generate these captures just to count
            // them, and quiescence would generate them again immediately.
            dama::SuccessorList captures;
            dama::generate_successors(p, captures);
            return {unsigned(captures.size), quiesce(p, goal, 0, &captures)};
        }
        const unsigned mobility = dama::count_successors(p);
        return {mobility, quiet_value(p, goal, mobility != 0)};
    }

    // Laboratory 2: features seen from X (colours swapped when X is Black, so that X is White
    // and its men move towards rank 0). Popcounts and two move counts; no database read.
    bool lab2_features(const Key& k, int goal, unsigned mobility, int qclass, int qpieces, Lab2Features& o,
                       unsigned need) override {
        o = Lab2Features{};
        dama::Position p = key_to_pos(k);
        if (goal != W) p = dama::color_swap(p);
        const std::uint32_t x = p.white, y = p.black, kings = p.kings, occ = x | y;
        const std::uint32_t xm = x & ~kings, ym = y & ~kings;
        auto pc = [](std::uint32_t m) { return std::popcount(m); };
        auto F = [&](int i, int v) { o.f[i] = std::int16_t(v); };
        const bool orn = p.side == dama::WHITE;
        F(L2_ORN, orn);
        F(L2_PEZZI, pc(occ));
        F(L2_PEZZI_Q, qpieces);
        F(L2_XM, pc(xm)), F(L2_XK, pc(x & kings)), F(L2_YM, pc(ym)), F(L2_YK, pc(y & kings));
        F(L2_DMEN, pc(xm) - pc(ym)), F(L2_DKING, pc(x & kings) - pc(y & kings));
        F(L2_MOB, int(std::min(mobility, 255u)));
        F(L2_QCLASS, qclass);
        F(L2_SOPRA_DB, std::max(0, qpieces - 10));
        F(L2_LATO_MAX, std::max(pc(x), pc(y)));
        if (need & LAB2_NEED_ALTRO) {
            dama::Position other = p;
            other.side = p.side == dama::WHITE ? dama::BLACK : dama::WHITE;
            // a capture for the side to move is invariant under the colour swap: known from
            // iniz_mobilita_valore when it has just evaluated the same key
            const bool cap = k == lab2_key_ ? lab2_cap_ : dama::has_capture(p);
            const bool cap_other = dama::has_capture(other);
            const int mob_other = cap_other ? dama::count_successors(other) : lab2_quiet_moves(other);
            if ((need & LAB2_NEED_VERIFICA) &&
                (mob_other != dama::count_successors(other) || cap != dama::has_capture(p)))
                throw InternalError("lab2: mosse dell'altro lato o presa diverse dal generatore");
            F(L2_MOB_ALTRO, std::min(mob_other, 255));
            F(L2_PRESA, cap), F(L2_PRESA_ALTRO, cap_other);
        }
        if (!(need & LAB2_NEED_GEOMETRIA)) return true;
        const int xadv = lab2_adv(xm, 0), yadv = lab2_adv(ym, 1);
        F(L2_XADV, xadv), F(L2_YADV, yadv), F(L2_TEMPO, xadv - yadv);
        F(L2_XNEAR, pc(xm & 0x00000ff0u)), F(L2_YNEAR, pc(ym & 0x0ff00000u));  // ranks 1-2; ranks 5-6
        F(L2_XBACK, pc(xm & 0xf0000000u)), F(L2_YBACK, pc(ym & 0x0000000fu));
        int xb = 0, yb = 0;
        for (std::uint32_t m = xm; m; m &= m - 1) xb += (LAB2_GEO.fwd[0][std::countr_zero(m)] & ~occ) == 0;
        for (std::uint32_t m = ym; m; m &= m - 1) yb += (LAB2_GEO.fwd[1][std::countr_zero(m)] & ~occ) == 0;
        F(L2_XBLOC, xb), F(L2_YBLOC, yb);
        F(L2_XCENTRO, pc(x & LAB2_CENTRE)), F(L2_YCENTRO, pc(y & LAB2_CENTRE));
        return true;
    }

    std::string text(const Key& k) const override { return dama::to_fen(key_to_pos(k)); }
    bool parse(std::string_view s, Key& k, bool strict) const override {
        dama::Position p;
        if (!dama::parse_fen(s, p)) return false;
        if (strict && dama::to_fen(p) != s) return false;
        k = pos_to_key(p);
        return true;
    }
    DbIdentity db_identity() const override { return identity_; }
    u64 db_index_bytes() const override { return index_bytes_; }
    std::string db_directory() const override { return cfg_.path.empty() ? "-" : cfg_.path; }
    std::string db_reader() const override { return fast_ ? "egdb" : db_ ? "raw" : "-"; }
    bool db_batch() const override { return fast_ && cfg_.batch; }

private:
    // Material in half men (man 2, king 5) for goal: +1 ahead by at least a
    // man, -1 behind by at least a man, 0 otherwise.
    static int material_class(const dama::Position& p, int goal) {
        const std::uint32_t mine = goal == W ? p.white : p.black, theirs = goal == W ? p.black : p.white;
        const int m = 2 * (std::popcount(mine & ~p.kings) - std::popcount(theirs & ~p.kings)) +
                      5 * (std::popcount(mine & p.kings) - std::popcount(theirs & p.kings));
        return m >= 2 ? 1 : m <= -2 ? -1 : 0;
    }
    // Forced captures resolved by minimax (captures are compulsory, so a
    // position with a capture has only captures), quiet positions valued by the
    // database where it covers them (respecting the ablation), else material.
    int quiesce(const dama::Position& p, int goal, int ply, const dama::SuccessorList* known = nullptr) {
        const int x_to_move = (p.side == dama::WHITE ? W : B) == goal;
        if (known || dama::has_capture(p)) {
            if (ply >= 16 || ++qnodes_ > 256) return material_class(p, goal);
            dama::SuccessorList list;
            if (!known) {
                dama::generate_successors(p, list);
                known = &list;
            }
            int best = x_to_move ? -3 : 3;
            for (const auto& c : *known) {
                const int v = quiesce(c, goal, ply + 1);
                best = x_to_move ? std::max(best, v) : std::min(best, v);
                if (best == (x_to_move ? 2 : -2)) break;
            }
            return best;
        }
        // A capture already implies a legal move. Here only quiet moves can
        // exist; there is no reason to probe the opponent's captures unless
        // the database can cover this position.
        return quiet_value(p, goal, dama::has_legal_move(p));
    }
    // quiesce() that also gives the pieces on the board at the end of the line it values:
    // among the captures with the best value, the side to move takes the line that leaves
    // the fewest pieces if it is X (a cheaper proof), the most if it is the opponent. The
    // value returned and the positions visited are those of quiesce().
    int quiesce_pieces(const dama::Position& p, int goal, int ply, int& pieces, const dama::SuccessorList* known = nullptr) {
        const int x_to_move = (p.side == dama::WHITE ? W : B) == goal;
        pieces = std::popcount(p.white | p.black);
        if (known || dama::has_capture(p)) {
            if (ply >= 16 || ++qnodes_ > 256) return material_class(p, goal);
            dama::SuccessorList list;
            if (!known) {
                dama::generate_successors(p, list);
                known = &list;
            }
            int best = x_to_move ? -3 : 3, best_pieces = pieces;
            for (const auto& c : *known) {
                int cp = 0;
                const int v = quiesce_pieces(c, goal, ply + 1, cp);
                const bool better = x_to_move ? v > best : v < best;
                if (better || (v == best && (x_to_move ? cp < best_pieces : cp > best_pieces))) best_pieces = cp;
                best = x_to_move ? std::max(best, v) : std::min(best, v);
                if (best == (x_to_move ? 2 : -2)) break;
            }
            pieces = best_pieces;
            return best;
        }
        return quiet_value(p, goal, dama::has_legal_move(p));
    }
    int quiet_value(const dama::Position& p, int goal, bool legal) {
        const bool x_to_move = (p.side == dama::WHITE ? W : B) == goal;
        if (!legal) return x_to_move ? -2 : 2;
        if (!fast_ || !p.white || !p.black) return material_class(p, goal);
        const int pieces = std::popcount(p.white | p.black);
        if (pieces > fast_->max_pieces_loaded() || (cfg_.ablation >= 0 && pieces > cfg_.ablation))
            return material_class(p, goal);
        dama::Position opponent = p;
        opponent.side = p.side == dama::WHITE ? dama::BLACK : dama::WHITE;
        if (dama::has_capture(opponent)) return material_class(p, goal);
        PROF_SCOPE(database_iniz);
#ifdef SOLVER_PROFILE
        egdb::Probe probe;
        egdb::Value v;
        if (!leaf_diag_) v = fast_->lookup(p);
        else {
            const auto before = egdb::thread_stats();
            { PROF_SCOPE(db_iniz_indice); probe = fast_->prepare(p); }
            { PROF_SCOPE(db_iniz_decode); v = fast_->finish(probe); }
            {
                PROF_SCOPE(db_iniz_diag);
                const auto after = egdb::thread_stats();
                leaf_stats_.early += after.early - before.early;
                leaf_stats_.single_value += after.single_value - before.single_value;
                leaf_stats_.block_lookups += after.block_lookups - before.block_lookups;
                leaf_stats_.checkpoint_hits += after.checkpoint_hits - before.checkpoint_hits;
                leaf_stats_.checkpoint_builds += after.checkpoint_builds - before.checkpoint_builds;
                leaf_stats_.bytes_scanned += after.bytes_scanned - before.bytes_scanned;
                ++leaf_reads_;
                const Key key = pos_to_key(p);
                leaf_seen_.insert(key);
                const u64 h = key_hash(key);
                for (int i = 0; i < 3; ++i) {
                    auto& c = leaf_cache_[i][h & (leaf_cache_[i].size() - 1)];
                    if (c.second && c.first == key) ++leaf_hits_[i];
                    c = {key, true};
                }
            }
        }
#else
        const egdb::Value v = fast_->lookup(p);
#endif
        if (!egdb::is_wld(v)) return material_class(p, goal);
        const bool x_wins_or_draws = x_to_move ? v != egdb::Value::Loss : v != egdb::Value::Win;
        return x_wins_or_draws ? 2 : -2;
    }
    u64 qnodes_ = 0;
#ifdef SOLVER_PROFILE
    const bool leaf_diag_ = std::getenv("DAMA_SOLVER_PROFILO_FOGLIE") != nullptr;
    u64 leaf_reads_ = 0, leaf_hits_[3]{};
    egdb::Stats leaf_stats_{};
    std::unordered_set<Key, KeyHash> leaf_seen_;
    std::vector<std::pair<Key, bool>> leaf_cache_[3] = {
        std::vector<std::pair<Key, bool>>(leaf_diag_ ? 256 : 0), std::vector<std::pair<Key, bool>>(leaf_diag_ ? 4096 : 0),
        std::vector<std::pair<Key, bool>>(leaf_diag_ ? 65536 : 0)};
#endif
    Key lab2_key_{};        // the last key evaluated by iniz_mobilita_valore with mode 2,
    bool lab2_cap_ = false; // and whether its side to move has a capture

    std::string fast_manifest() const {
        // The fast reader has already validated the file set. Identity uses
        // the raw reader's canonical order/CRC constants and actual file sizes,
        // without parsing the same indices a second time.
        std::ostringstream lines;
        std::size_t count = 0;
        for (const auto& e : egdb_raw::tables::kCrcTable) {
            if (std::atoi(e.name + 2) > fast_->max_pieces_loaded()) continue;
            auto bytes = std::filesystem::file_size(std::filesystem::path(cfg_.path) / e.name);
            lines << e.name << ' ' << bytes << ' ' << std::hex << std::setw(8) << std::setfill('0') << e.crc << std::dec << '\n';
            ++count;
        }
        return sha256_hex("egdb_raw-manifest 1\nkind kingsrow2\nfiles " + std::to_string(count) + "\n" + lines.str());
    }
    void count_value(Val v) {
        if (v == Val::V) ++st().letture_V;
        else if (v == Val::P) ++st().letture_P;
        else ++st().letture_S;
    }
    DamaDbConfig cfg_;
    // Output buffer of generate_solver_successors (8 KiB, one per instance):
    // copied into the caller's vectors before the next call, never retained.
    dama::SolverSuccessorList gen_;
#ifdef SOLVER_PARALLEL
    std::shared_ptr<egdb_raw::Database> db_;
    std::shared_ptr<egdb::Database> fast_;
#else
    std::unique_ptr<egdb_raw::Database> db_;
    std::unique_ptr<egdb::Database> fast_;
#endif
    std::vector<dama::Position> batch_pos_;
    std::vector<std::size_t> batch_ids_;
    std::vector<egdb::Value> batch_values_;
#ifdef SOLVER_PARALLEL
    std::shared_ptr<FakeTable> fake_;
#else
    std::unique_ptr<FakeTable> fake_;
#endif
    DbIdentity identity_;
    u64 index_bytes_ = 0;
};

}  // namespace

std::unique_ptr<Instance> make_dama_instance(const DamaDbConfig& cfg) {
    return std::make_unique<DamaInstance>(cfg);
}

}  // namespace solver
