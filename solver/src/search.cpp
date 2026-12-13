// search.cpp - MID (3.7), USCITA (3.8), RICERCA (3.9), TCA (4.2), conditional
// results (4.4), archive writes (6.2). See search.hpp.
#include "search.hpp"
#include "libro_guida.hpp"
#ifdef SOLVER_PARALLEL
#include "parallel.hpp"
#include <optional>
#endif

#include <algorithm>
#include <bit>
#include <cerrno>
#include <tuple>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <sstream>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/resource.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/mman.h>
#include <unistd.h>
#endif

namespace solver {

__extension__ typedef unsigned __int128 u128;  // exact intermediates, 3.3

const char* esito_name(Esito e) {
    switch (e) {
        case Esito::NonPerde: return "NON_PERDE";
        case Esito::Perde: return "PERDE";
        case Esito::PerdeIndizio: return "PERDE_INDIZIO";
        case Esito::Ignoto: return "IGNOTO";
    }
    return "?";
}

std::size_t Pend::tail_begin(u64 s) const {
    auto it = std::lower_bound(v_.begin(), v_.end(), s, [](const PendElem& e, u64 m) { return e.mark < m; });
    return static_cast<std::size_t>(it - v_.begin());
}

Session::Session(const Config& c, Instance& i, const Lemmas* l, Stats& s)
    : cfg(c), inst(i), lemmas(l), st(s), pend(&arch), mode_certo(c.mode_certo) {
    if (cfg.cache_profondita > 2) throw UsageError("cache_profondita fuori da 0..2");
    batch_classification_ = inst.db_batch();
    trace_ = std::getenv("DAMA_SOLVER_TRACE") != nullptr;
    // Huge pages for the table (docs/worklog/SOLVER_OPTIMISATION.md, E2): from the
    // start for a job with a long budget (the zeroing of 2 MiB pages is then
    // negligible and every lookup saves TLB misses), never otherwise, so that
    // a short job never pays the zeroing. Promoting in place later
    // (MADV_COLLAPSE) was measured on the cluster and does not repay its copy
    // within budgets of 10^6-2*10^6 expansions. DAMA_SOLVER_PAGINE_GRANDI
    // overrides: 0 = never, 1 = from the start, N >= 2 = after N expansions.
    // The budget the table is sized for (--espansioni-tabella, else max_espansioni):
    // a continued job keeps the table and the page size of its first attempt.
    const u64 tb = cfg.table_budget();
    const bool long_budget = (tb == 0 || tb >= 4000000) && (cfg.max_secondi < 0 || cfg.max_secondi >= 30);
    hp_threshold_ = long_budget ? 0 : UINT64_MAX;
    if (cfg.tabella_crescente) hp_threshold_ = 4000000; // work done, independent of attempt/table budget
    bool no_huge = false;
    if (const char* hp = std::getenv("DAMA_SOLVER_PAGINE_GRANDI")) {
        char* end = nullptr;
        const unsigned long long v = std::strtoull(hp, &end, 10);
        if (end != hp) hp_threshold_ = v == 0 ? UINT64_MAX : v == 1 ? 0 : v;
        no_huge = end != hp && v == 0;
    }
    mutate_keep_ = cfg.mutazione == "conserva";
    mutate_nolower_ = cfg.mutazione == "senza-abbassamento";
    closure_interval_ = cfg.chiusura_periodica;
    if (closure_interval_) next_closure_ = closure_interval_;
    t_start = Clock::now();
    u64 entries = cfg.voci_tabella ? cfg.voci_tabella : (cfg.mib_tabella << 20) / TT::NOMINAL_ENTRY_BYTES;
    u64 max_entries = 0;
    if (cfg.tabella_crescente) {
        max_entries = (cfg.mib_tabella << 20) / TT::NOMINAL_ENTRY_BYTES;
        if (!cfg.voci_tabella)
            entries = (table_mib_for_budget(cfg.tabella_crescente, cfg.mib_tabella) << 20) /
                      (TT::NOMINAL_ENTRY_BYTES * TT::BUCKET) * TT::BUCKET;
        next_growth_ = cfg.tabella_crescente;
    }
    tt.init(entries, cfg.invecchiamento_tt, max_entries);
    if (no_huge) tt.forbid_huge();  // also against THP mode `always`
    else if (hp_threshold_ == 0) tt.promote_huge();  // before any page is touched
    st.tt_capacita = tt.capacity();
    st.tt_byte = tt.bytes();
    successors_.init(cfg.mib_successori);
    set_limits();
    if (cfg.lab.diagnosi) diag_ = std::make_unique<Diag>();
}

// Every limit that derives from the budget (2.4). Read again when a paused search
// continues with a larger cfg.max_espansioni (continue_budget): the extraction
// budget of a continued job is then the one of a job run from the start with the
// larger budget. Nothing else in the session reads the budget.
void Session::set_limits() {
    exp_limit_ = cfg.max_espansioni ? cfg.max_espansioni : UINT64_MAX;
    sec_limit_ = cfg.max_secondi;
    if (cfg.max_espansioni_estrazione) ex_limit_ = cfg.max_espansioni_estrazione;
    else if (cfg.max_espansioni) ex_limit_ = std::max<u64>(10000, cfg.max_espansioni / 10);
    else ex_limit_ = UINT64_MAX;
    if (cfg.max_secondi_estrazione >= 0) ex_sec_limit_ = cfg.max_secondi_estrazione;
    else if (cfg.max_secondi >= 0) ex_sec_limit_ = cfg.max_secondi / 10;
    else ex_sec_limit_ = -1;
}

void Session::continue_budget(u64 max_espansioni) {
    if (cfg.max_espansioni != max_espansioni || max_espansioni <= exp_used_ || extraction_phase_ || ex_used_ != 0)
        throw InternalError("continuazione: budget non piu' grande o fase sbagliata");
    set_limits();
}

u64 Session::release_pause_scratch() noexcept {
    const u64 bytes = scratch_bytes();
    if (bytes < (1 << 20)) return 0;
    // No USCITA/archive insertion is active at a budget check. Every use
    // clears this vector first; neither its contents nor capacity are state.
    static_assert(std::is_trivially_destructible_v<decltype(comp_scratch_)::value_type>);
    comp_scratch_.clear();
#ifdef __linux__
    // free() can retain a large buffer in the heap. Discard only whole pages
    // strictly inside its owned storage, preserving malloc's headers and all
    // neighbouring allocations. These bytes have no live objects/readers.
    const long page_size = sysconf(_SC_PAGESIZE);
    if (page_size > 0) {
        const auto page = std::uintptr_t(page_size);
        const auto first = reinterpret_cast<std::uintptr_t>(comp_scratch_.data());
        const auto begin = first + (page - first % page) % page;
        const auto end = (first + bytes) / page * page;
        if (end > begin) (void)madvise(reinterpret_cast<void*>(begin), end - begin, MADV_DONTNEED);
    }
#endif
    decltype(comp_scratch_){}.swap(comp_scratch_);
    return bytes;
}

// ---------------------------------------------------------------- laboratory 1
namespace {
// A ply a -> b is reversible when only a king moved: same pieces, same men.
// (Captures, man moves and promotions are irreversible: they can never be undone.)
inline bool reversible_ply(const Key& a, const Key& b) {
    return (a.white | a.black) != 0 && std::popcount(a.white | a.black) == std::popcount(b.white | b.black) &&
           (a.white & ~a.kings) == (b.white & ~b.kings) && (a.black & ~a.kings) == (b.black & ~b.kings);
}
}  // namespace

u64 Session::child_run(const Key& c) const {
    if (!cfg.lab.needs_path() || path_.empty() || inst.abstract()) return 0;
    const std::size_t i = path_.size() - 1;
    return reversible_ply(path_[i], c) ? (i < rev_run_.size() ? rev_run_[i] : 0) + 1 : 0;
}

// ---------------------------------------------------------------- numbers
std::pair<u64, u64> Session::iniz(const Key& k, int depth, u64 run) const {
    if (cfg.libro && cfg.iniz_casuale < 0) {  // docs/worklog/BOOK_AS_GUIDE.md: book hints on top of INIZ
        const auto [p, q] = iniz_base(k, depth, run);
        const auto [p2, q2] = cfg.libro->applica(k, cfg.goal, p, q);
        return {std::clamp<u64>(p2, 1, MAXF), std::clamp<u64>(q2, 1, MAXF)};
    }
    return iniz_base(k, depth, run);
}

std::pair<u64, u64> Session::iniz_base(const Key& k, int depth, u64 run) const {
    if (cfg.iniz_casuale < 0) {
        if (cfg.lab.any_iniz() || cfg.lab2.modello) return iniz_lab(k, depth, run);
        if (cfg.iniz_mobilita) {
            const u64 bf = std::max(1u, inst.initial_mobility(k));
            return inst.side(k) == cfg.goal ? std::pair<u64,u64>{1, bf} : std::pair<u64,u64>{bf, 1};
        }
        return {1, 1};  // base INIZ (3.4)
    }
    // Test hook: seeded by the baseline hash in every build, so that the random
    // INIZ of a seed does not depend on the table hash option.
    u64 h = mix64(legacy_key_hash(k) ^ mix64(u64(cfg.iniz_casuale) + 0x51ed27));
    return {1 + h % 1000, 1 + (h >> 20) % 1000};
}

// INIZ of laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md). Soundness: the
// result is a pair of finite numbers in [1, MAXF] (3.4, "aggancio"); it never
// says "solved" (0 or INF), it is never stored as a result and it is never
// read by classification, repetition, archive, PEND, closure or extraction.
// It only decides which open child is tried first and when MID returns.
std::pair<u64, u64> Session::iniz_lab(const Key& k, int depth, u64 run) const {
    PROF_SCOPE(iniz);
    const auto& L = cfg.lab;
    const bool orn = inst.side(k) == cfg.goal;
    const bool mobility = L.mobilita == 1 || (L.mobilita == 2 && orn) || (L.mobilita == 3 && !orn);
    const bool paired = mobility && L.valutazione == 2 && !inst.abstract();
    std::pair<unsigned, int> initial{};
    const Lab2Model* model = inst.abstract() ? nullptr : cfg.lab2.modello.get();
    const bool by_pieces = L.pezzi_a || L.pezzi_dn_a || model;
    int pieces = by_pieces ? std::popcount(k.white | k.black) : 0;
    if (paired) initial = inst.iniz_mobilita_valore(k, cfg.goal, L.valutazione, by_pieces ? &pieces : nullptr);
    u64 n = 1;
    if (mobility) {
        u64 bf = std::max(1u, paired ? initial.first : inst.initial_mobility(k));
        bf = std::max<u64>(1, (bf * L.mob_scala + 50) / 100);
        if (L.mob_tetto) bf = std::min(bf, L.mob_tetto);
        n = bf;
    }
    u64 p = orn ? 1 : n, q = orn ? n : 1;
    if (L.valutazione && !inst.abstract()) {
        const int c = paired ? initial.second : inst.iniz_valore(k, cfg.goal, L.valutazione);
        const u64 m = u64(c < 0 ? -c : c);
        if (c > 0) {  // good for X: harder to disprove
            if (orn) q *= 1 + L.val_b * m;
            else q += L.val_a * m;
        } else if (c < 0) {  // bad for X: harder to prove
            if (orn) p += L.val_a * m;
            else p *= 1 + L.val_b * m;
        }
    }
    if (L.profondita && depth > 0) {
        p = u64(std::min<u128>(MAXF, u128(p) + u128(p) * u64(depth) / L.profondita));
        q = u64(std::min<u128>(MAXF, u128(q) + u128(q) * u64(depth) / L.profondita));
    }
    if (L.rimescolo && run >= L.rimescolo) q = u64(std::min<u128>(MAXF, u128(q) * L.rimescolo_fattore));
    if (L.pezzi_a && !inst.abstract()) {
        // docs/worklog/ENGINE_DIAGNOSIS.md: the cost of a proof grows with the pieces above the database
        for (u64 i = L.pezzi_soglia; i < u64(pieces) && p < MAXF; ++i)
            p = u64(std::min<u128>(MAXF, (u128(p) * L.pezzi_a + L.pezzi_b - 1) / L.pezzi_b));
    }
    if (L.pezzi_dn_a && !inst.abstract()) {
        for (u64 i = L.pezzi_soglia; i < u64(pieces) && q < MAXF; ++i)
            q = u64(std::min<u128>(MAXF, (u128(q) * L.pezzi_dn_a + L.pezzi_dn_b - 1) / L.pezzi_dn_b));
    }
    if (model && paired) {
        // laboratory 2: the learned factors (Lab2Model), on the numbers above
        Lab2Features f;
        if (inst.lab2_features(k, cfg.goal, initial.first, initial.second, pieces, f, model->need)) {
            const auto [sp, sd] = model->factors(f);
            p = lab2_scale(p, lab2_tau(sp, cfg.lab2.tau_a, cfg.lab2.tau_b));
            q = lab2_scale(q, lab2_tau(sd, cfg.lab2.tau_a, cfg.lab2.tau_b));
        }
    }
    p = std::clamp<u64>(p, 1, MAXF);
    q = std::clamp<u64>(q, 1, MAXF);
    return {p, q};
}

// ---------------------------------------------------------------- laboratory 2
namespace {
// floor(a / b) for b > 0
inline std::int64_t fdiv(std::int64_t a, std::int64_t b) { return a >= 0 ? a / b : -((-a + b - 1) / b); }
// round(2^(j/16) * 2^16), j = 0..15
constexpr std::uint32_t LAB2_MANT[16] = {65536, 68438, 71468, 74632, 77936, 81386, 84990, 88752,
                                         92682, 96785, 101070, 105545, 110218, 115098, 120194, 125515};
constexpr std::int64_t LAB2_SMAX = std::int64_t(1) << 22;  // |score| bound, in 1/256 log2
// Model files are small (the recommended one is 5 KiB): bounded input and number of terms, so
// that the fused sums (at most 4096 * 2^24 per weight) fit easily in 64 bits.
constexpr u64 LAB2_MODEL_MAX_BYTES = u64(4) << 20;
constexpr std::size_t LAB2_MODEL_MAX_TERMS = 4096;
}  // namespace

std::int64_t lab2_tau(std::int64_t s, std::int64_t a, std::int64_t b) { return fdiv(s * a, b); }

u64 lab2_scale(u64 x, std::int64_t s) {
    x = std::clamp<u64>(x, 1, MAXF);
    s = std::clamp(s, -LAB2_SMAX, LAB2_SMAX);
    const std::int64_t s16 = fdiv(s + 8, 16);  // nearest 1/16 of log2
    const std::int64_t k = fdiv(s16, 16), j = s16 - 16 * k;
    u128 v = u128(x) * LAB2_MANT[j];  // x * 2^(j/16), Q16
    const std::int64_t sh = 16 - k;   // v / 2^sh
    if (sh > 0) {
        if (sh >= 100) return 1;
        v = (v + (u128(1) << (sh - 1))) >> sh;
    } else if (sh < 0) {
        if (-sh >= 60 || (v >> (127 + sh)) != 0) return MAXF;
        v <<= -sh;
    }
    return u64(std::clamp<u128>(v, 1, MAXF));
}

std::int64_t Lab2Model::raw(int orn, int out, const Lab2Features& f) const {
    std::int64_t s = bias[orn][out];
    for (const Term& t : terms[orn][out]) {
        const int va = std::clamp<int>(f.f[t.a], t.lo_a, t.hi_a);
        if (t.kind == 0) s += std::int64_t(t.w[0]) * f.f[t.a];
        else if (t.kind == 1) s += t.w[std::size_t(va - t.lo_a)];
        else {
            const int vb = std::clamp<int>(f.f[t.b], t.lo_b, t.hi_b);
            s += t.w[std::size_t(va - t.lo_a) * std::size_t(t.hi_b - t.lo_b + 1) + std::size_t(vb - t.lo_b)];
        }
    }
    return std::clamp(s, -LAB2_SMAX, LAB2_SMAX);
}

void Lab2Model::fuse() {
    for (int orn = 0; orn < 2; ++orn) {
        fused[orn].clear();
        for (int out = 0; out < 3; ++out)
            for (const Term& t : terms[orn][out]) {
                Fused* f = nullptr;
                for (Fused& x : fused[orn])
                    if (x.kind == t.kind && x.a == t.a && x.lo_a == t.lo_a && x.hi_a == t.hi_a && x.b == t.b &&
                        x.lo_b == t.lo_b && x.hi_b == t.hi_b) f = &x;
                if (!f) {
                    fused[orn].push_back(Fused{t.kind, t.a, t.lo_a, t.hi_a, t.b, t.lo_b, t.hi_b, {}});
                    f = &fused[orn].back();
                    f->w.assign(t.w.size(), {0, 0, 0});
                }
                for (std::size_t i = 0; i < t.w.size(); ++i) f->w[i][out] += t.w[i];
            }
    }
}

std::pair<std::int64_t, std::int64_t> Lab2Model::factors(const Lab2Features& f) const {
    const int orn = f.f[L2_ORN] ? 1 : 0;
    std::int64_t s[3] = {bias[orn][0], bias[orn][1], bias[orn][2]};
    for (const Fused& t : fused[orn]) {
        const std::array<std::int64_t, 3>* w;
        std::int64_t mul = 1;
        if (t.kind == 0) {
            w = &t.w[0];
            mul = f.f[t.a];
        } else {
            std::size_t i = std::size_t(std::clamp<int>(f.f[t.a], t.lo_a, t.hi_a) - t.lo_a);
            if (t.kind == 2) i = i * std::size_t(t.hi_b - t.lo_b + 1) + std::size_t(std::clamp<int>(f.f[t.b], t.lo_b, t.hi_b) - t.lo_b);
            w = &t.w[i];
        }
        s[0] += mul * (*w)[0], s[1] += mul * (*w)[1], s[2] += mul * (*w)[2];
    }
    std::int64_t sp = std::clamp(s[0], -LAB2_SMAX, LAB2_SMAX), sd = std::clamp(s[1], -LAB2_SMAX, LAB2_SMAX);
    if (lambda && !sig.empty()) {
        const std::int64_t z = std::clamp(s[2], -LAB2_SMAX, LAB2_SMAX);
        auto L = [&](std::int64_t zz) {
            const std::int64_t i = std::clamp<std::int64_t>(fdiv(zz, 16), sig_lo, sig_hi);
            return std::int64_t(sig[std::size_t(i - sig_lo)]);
        };
        sp += fdiv(lambda * L(z), 16);
        sd += fdiv(lambda * L(-z), 16);
    }
    return {sp, sd};
}

std::shared_ptr<const Lab2Model> load_lab2_model(const std::string& path) {
    std::string bytes;
    try {
        // a regular file of at most 4 MiB, read without blocking (no FIFO, no device, no slurp)
        bytes = read_bounded_regular_file(path, LAB2_MODEL_MAX_BYTES);
    } catch (const std::exception&) {
        throw UsageError("--lab2-modello " + path + ": non leggibile, non regolare o oltre 4 MiB");
    }
    auto m = std::make_shared<Lab2Model>();
    m->hash = sha256_hex(normalize_crlf(bytes));
    const auto lines = split_lines(bytes);
    auto bad = [&](const TextLine& l, const std::string& why) {
        throw UsageError("--lab2-modello " + path + ", riga " + std::to_string(l.number) + ": " + why);
    };
    auto num = [&](const TextLine& l, std::size_t i) -> std::int64_t {
        if (i >= l.tok.size()) bad(l, "riga troncata");
        const std::string& s = l.tok[i];
        std::size_t n = 0;
        long long v = 0;
        try { v = std::stoll(s, &n); } catch (...) { bad(l, "numero non valido: " + s); }
        if (n != s.size() || v < -(1LL << 24) || v > (1LL << 24)) bad(l, "numero non valido: " + s);
        return v;
    };
    auto feature = [&](const TextLine& l, std::size_t i) {
        const std::int64_t v = num(l, i);
        if (v < 0 || v >= LAB2_NF) bad(l, "caratteristica fuori da 0.." + std::to_string(LAB2_NF - 1));
        return int(v);
    };
    auto target = [&](const TextLine& l) {
        if (l.tok.size() < 3) bad(l, "riga troncata");
        const std::int64_t orn = num(l, 1);
        if (orn != 0 && orn != 1) bad(l, "nodo 0 (AND) o 1 (OR)");
        const std::string& o = l.tok[2];
        const int out = o == "p" ? 0 : o == "d" ? 1 : o == "z" ? 2 : -1;
        if (out < 0) bad(l, "uscita p|d|z");
        return std::pair<int, int>{int(orn), out};
    };
    if (lines.empty() || lines[0].tok != std::vector<std::string>{"LAB2-MODELLO", "1"})
        throw UsageError("--lab2-modello " + path + ": atteso 'LAB2-MODELLO 1'");
    bool ended = false;
    std::size_t term_count = 0;
    for (std::size_t li = 1; li < lines.size(); ++li) {
        const TextLine& l = lines[li];
        const std::string& w = l.tok[0];
        if (ended) bad(l, "testo dopo 'fine'");
        if (w == "fine" && l.tok.size() == 1) {
            ended = true;
        } else if (w == "nf") {
            if (num(l, 1) != LAB2_NF || l.tok.size() != 2) bad(l, "nf diverso da " + std::to_string(LAB2_NF));
        } else if (w == "lambda") {
            m->lambda = std::int32_t(num(l, 1));
            if (m->lambda < 0 || m->lambda > 1024 || l.tok.size() != 2) bad(l, "lambda 0..1024");
        } else if (w == "sigmoide") {
            m->sig_lo = int(num(l, 1)), m->sig_hi = int(num(l, 2));
            if (m->sig_hi < m->sig_lo || l.tok.size() != std::size_t(3 + m->sig_hi - m->sig_lo + 1)) bad(l, "tabella sigmoide");
            m->sig.clear();
            for (std::size_t i = 3; i < l.tok.size(); ++i) m->sig.push_back(std::int32_t(num(l, i)));
        } else if (w == "bias") {
            const auto [orn, out] = target(l);
            if (l.tok.size() != 4) bad(l, "bias <nodo> <uscita> <valore>");
            m->bias[orn][out] = std::int32_t(num(l, 3));
        } else if (w == "lineare" || w == "tabella" || w == "coppia") {
            const auto [orn, out] = target(l);
            if (++term_count > LAB2_MODEL_MAX_TERMS) bad(l, "troppi termini (al massimo 4096)");
            Lab2Model::Term t;
            t.a = feature(l, 3);
            std::size_t i = 4, n = 1;
            if (w == "lineare") {
                t.kind = 0;
            } else {
                t.kind = w == "tabella" ? 1 : 2;
                t.lo_a = int(num(l, 4)), t.hi_a = int(num(l, 5));
                if (t.hi_a < t.lo_a || t.hi_a - t.lo_a > 255) bad(l, "intervallo");
                n = std::size_t(t.hi_a - t.lo_a + 1);
                i = 6;
                if (t.kind == 2) {
                    t.b = feature(l, 6);
                    t.lo_b = int(num(l, 7)), t.hi_b = int(num(l, 8));
                    if (t.hi_b < t.lo_b || t.hi_b - t.lo_b > 255) bad(l, "intervallo");
                    n *= std::size_t(t.hi_b - t.lo_b + 1);
                    i = 9;
                }
            }
            if (l.tok.size() != i + n) bad(l, "numero di pesi");
            for (; i < l.tok.size(); ++i) t.w.push_back(std::int32_t(num(l, i)));
            m->need |= lab2_need_of(t.a) | (t.kind == 2 ? lab2_need_of(t.b) : 0u);
            m->terms[orn][out].push_back(std::move(t));
        } else {
            bad(l, "riga sconosciuta: " + w);
        }
    }
    if (!ended) throw UsageError("--lab2-modello " + path + ": manca 'fine'");
    m->fuse();
    return m;
}

u64 Session::threshold_g(u64 x) const {
    if (x >= INF) return INF;
    u64 a = x + 1;
    if (cfg.eps_a > 0) {
        u128 num = (u128)x * (u128(cfg.eps_a) + cfg.eps_b);
        u128 v = (num + cfg.eps_b - 1) / cfg.eps_b;  // ceil(x (1 + eps))
        u64 b = v > (u128)(MAXF + 1) ? MAXF + 1 : static_cast<u64>(v);
        a = std::max(a, b);
    }
    return std::min<u64>(a, MAXF + 1);
}

// ---------------------------------------------------------------- classification
Classification Session::classify_counted(const Key& k, std::uint8_t prepared) {
    PROF_SCOPE(classifica);
    Classification c = inst.classify_prepared(k, prepared);
    const int side = inst.side(k);
    const int x = cfg.goal;
    switch (c.kind) {
        case ClassKind::SenzaMosse:
            if (side == x) ++st.senza_mosse_X;
            else ++st.senza_mosse_Y;
            break;
        case ClassKind::Foglia:
            if (non_perde(side, c.value, x)) ++st.foglia_non_perde;
            else if (c.cert) ++st.foglia_perde_certificata;
            else if (mode_certo) ++st.foglia_perde_espansa;
            else ++st.foglia_perde_indizio;
            break;
        case ClassKind::NonFoglia:
            switch (c.reason) {
                case Reason::PresaAlTratto: ++st.non_foglia_presa_al_tratto; break;
                case Reason::PresaAvversaria: ++st.non_foglia_presa_avversaria; break;
                case Reason::SenzaPezzi: ++st.non_foglia_senza_pezzi; break;
                case Reason::Ablazione: ++st.non_foglia_ablazione; break;
                case Reason::NonCoperta: ++st.non_foglia_non_coperta; break;
                case Reason::Sconosciuto: ++st.non_foglia_sconosciuto; break;
                default: ++st.non_foglia_altro; break;
            }
            break;
    }
    return c;
}

// Terminal status (3.1); the lemma row is handled by the callers.
Term Session::term_of(const Key& k, const Classification& c) {
    const int side = inst.side(k);
    const int x = cfg.goal;
    switch (c.kind) {
        case ClassKind::SenzaMosse: return side == x ? Term::BadCertain : Term::Good;
        case ClassKind::Foglia:
            if (non_perde(side, c.value, x)) return Term::Good;
            if (c.cert) return Term::BadCertain;
            return mode_certo ? Term::Internal : Term::Indizio;
        case ClassKind::NonFoglia: return Term::Internal;
    }
    return Term::Internal;
}

// ---------------------------------------------------------------- budget, guard
void Session::check_time() {
    if (cfg.max_secondi_totali >= 0 && seconds_since(t_start) > cfg.max_secondi_totali) throw Interrupt{"budget_tempo"};
    if (!extraction_phase_) {
        if (sec_limit_ >= 0 && seconds_since(t_start) > sec_limit_) throw Interrupt{"budget_tempo"};
    } else {
        if (ex_sec_limit_ >= 0 && seconds_since(ex_start_) > ex_sec_limit_) throw Interrupt{"budget_tempo"};
    }
}

void Session::budget_expansion() {
#ifdef SOLVER_PARALLEL
    if (team) team->ticket();
#endif
    if (!extraction_phase_) {
        if (exp_used_ >= exp_limit_) {
            // docs/worklog/JOB_CONTINUATION.md: the pause point. A suspender may keep
            // the whole state as it is here and later raise the budget; the search
            // then goes on exactly as a search started with the larger budget.
            if (cfg.resoconto == 1 && light_report) {
                // docs/worklog/ENGINE_DIAGNOSIS.md: the attempt's files are written here, from the state
                // as it is (nothing of the search changes); then the job pauses, or ends.
                light_report->write(*this);
                if (!suspender || !suspender->pause(*this)) throw LightStop{};
            } else if (!suspender || !suspender->pause(*this)) {
                throw Interrupt{"budget_espansioni"};
            }
            if (exp_used_ >= exp_limit_) throw InternalError("continuazione senza budget in piu'");
        }
        ++exp_used_;
        if ((exp_used_ & 1023) == 0) check_time();
    } else {
        if (ex_used_ >= ex_limit_) throw Interrupt{"budget_espansioni"};
        ++ex_used_;
        ++st.espansioni_supplementari;
        if ((ex_used_ & 1023) == 0) check_time();
    }
    // Growth happens only after the stop/resume decision: a job ending at
    // N expansions does not grow merely to write its report. Both its fresh
    // larger twin and its continuation split before expansion N+1.
    if (st.espansioni >= next_growth_) {
        const auto t0 = Clock::now();
        const bool diag = std::getenv("DAMA_SOLVER_DIAGNOSI_CRESCITA") != nullptr;
        auto cpu_now = []() -> u64 {
            rusage ru{};
            getrusage(RUSAGE_SELF, &ru);
            return u64(ru.ru_utime.tv_sec + ru.ru_stime.tv_sec) * 1000000 + ru.ru_utime.tv_usec + ru.ru_stime.tv_usec;
        };
        const u64 cpu0 = diag ? cpu_now() : 0;
        const u64 before = tt.capacity();
        const bool grew = tt.grow();
        if (diag) {
            const u64 cpu1 = cpu_now();
            std::fprintf(stderr, "crescita espansioni %llu voci %llu -> %llu us %llu cpu_us %llu totale_cpu_us %llu\n",
                         (unsigned long long)st.espansioni, (unsigned long long)before,
                         (unsigned long long)tt.capacity(), (unsigned long long)micros_since(t0),
                         (unsigned long long)(cpu1 - cpu0), (unsigned long long)cpu1);
        }
        next_growth_ = grew && next_growth_ <= UINT64_MAX / 2 ? next_growth_ * 2 : UINT64_MAX;
        st.tt_capacita = tt.capacity();
        st.tt_byte = tt.bytes();
    }
    // Long jobs only: the table moves to huge pages once this many expansions
    // are done (short jobs would pay the zeroing of 2 MiB pages, tt.cpp).
    if (exp_used_ + ex_used_ == hp_threshold_) tt.promote_huge();
    if (arch_bytes() > (cfg.mib_archivio << 20)) throw Interrupt{"archivio_pieno"};
    if (pend.size() > cfg.max_pendenti) throw Interrupt{"pendenti_pieni"};
}

void Session::begin_extraction_budget() {
    extraction_phase_ = true;
    if (!ex_started_) {
        ex_started_ = true;
        ex_start_ = Clock::now();
    }
}

void Session::guard_iteration() {
    // Time is also checked here: activations that end in a terminal without an
    // expansion (deferred evaluation, entries that cannot be stored) are not
    // counted by max_espansioni (2.4), so the clock must not depend on them.
    if ((++iter_total_ & 1023) == 0) check_time();
    if (++guard_count_ > cfg.guardia) throw Stall{};
    if (st.espansioni >= next_closure_) throw Stall{};
}

// ---------------------------------------------------------------- archive (6.2)
void Session::ensure_archive_room(u64 records) const {
    const u64 limit = (cfg.mib_archivio << 20) / ARCH_BYTES_PER_RECORD;
    if (records > limit || arch.size() > limit - records || ext_hints_.size() > limit - records - arch.size())
        throw Interrupt{"archivio_pieno"};
}
void Session::tt_copy(const Key& k, TTState s) {
    TTEntry e = tt.find(k);
    if (e && !e.locked()) {
        e.set_state(s);
        e.add_flags(TTEntry::CLASSIFICATA);
    }
}

void Session::arch_add_component(const std::vector<std::tuple<Key, bool, Key>>& recs) {
#ifdef SOLVER_PARALLEL
    if (team) { team->component(recs); progress(); return; }
#endif
    PROF_SCOPE(archivio_scr);
    // Both callers provide distinct, not-yet-archived nodes. A component is
    // committed whole or not at all: never leave an open proof in ARCH.
    ensure_archive_room(recs.size());
    ++comp_id_;
    u64 added = 0;
    for (const auto& [k, scelta, w] : recs) {
        ArchRec r;
        r.np = true;
        r.scelta = scelta;
        r.witness = w;
        r.comp = comp_id_;
        if (!arch.emplace(k, r).second) continue;  // a node already present is not reinserted
        ++added;
        ++st.archivio_np;
        tt_copy(k, TTState::Dim);
    }
    if (added) {
        st.component(added);
        progress();  // E2
    }
    st.archivio_byte = arch_bytes();
    st.archivio_byte_picco = std::max(st.archivio_byte_picco, st.archivio_byte);
}

void Session::arch_add_pe(const Key& n, bool scelta, const Key& w, std::int64_t rank, const std::vector<Key>* F,
                          const std::vector<ChildState>* S) {
    PROF_SCOPE(archivio_scr);
    if (arch.count(n)) return;
    ensure_archive_room(1);
    // ARCH.aggiungi_PE refuses a record whose witness / children are not certain refutations (4.7).
    if (F && S) {
        for (std::size_t i = 0; i < F->size(); ++i) {
            const bool used = scelta ? (*F)[i] == w : true;
            if (used && (*S)[i].kind != Kind::ConfCerto)
                throw InternalError("ARCH.aggiungi_PE: figlio non confutato certo per " + inst.text(n));
            if (used && (*S)[i].rank >= rank) throw InternalError("ARCH.aggiungi_PE: rango non decrescente");
        }
    }
    ArchRec r;
    r.np = false;
    r.scelta = scelta;
    r.witness = w;
    r.rank = rank;
#ifdef SOLVER_PARALLEL
    if (team) { team->loss(n, scelta, w, rank); progress(); return; }
#endif
    r.comp = ++comp_id_;
    arch.emplace(n, r);
    ++st.archivio_pe;
    st.component(1);
    tt_copy(n, TTState::Conf);
    progress();  // E2
    st.archivio_byte = arch_bytes();
    st.archivio_byte_picco = std::max(st.archivio_byte_picco, st.archivio_byte);
}

// ---------------------------------------------------------------- results shared between jobs
// docs/worklog/ENGINE_DIAGNOSIS.md (experiment). File: "ARCHPUNTA1\n", goal (1 byte), count of NON_PERDE
// records and of hints (two u64, little endian), then per record the 13-byte key, 1 byte
// (1 = `scelta`), the 13-byte witness; then the 13-byte keys of the hints.
namespace {
constexpr char kExtMagic[] = "ARCHPUNTA1\n";
void put_u64(std::string& s, u64 v) {
    for (int i = 0; i < 8; ++i) s.push_back(char((v >> (8 * i)) & 0xff));
}
u64 get_u64(const std::string& s, std::size_t off) {
    u64 v = 0;
    for (int i = 0; i < 8; ++i) v |= u64(static_cast<unsigned char>(s[off + i])) << (8 * i);
    return v;
}
}  // namespace

std::pair<u64, u64> Session::save_external(const std::string& path) {
    std::string out(kExtMagic, sizeof(kExtMagic) - 1);
    out.push_back(char(cfg.goal));
    u64 n = 0;
    for (const auto& [k, r] : arch)
        if (r.np) ++n;
    std::vector<Key> hints;
    if (!mode_certo) tt.indizi(hints);
    put_u64(out, n);
    put_u64(out, hints.size());
    out.reserve(out.size() + n * 27 + hints.size() * 13);
    for (const auto& [k, r] : arch) {
        if (!r.np) continue;
        const auto kb = k.bytes(), wb = r.witness.bytes();
        out.append(reinterpret_cast<const char*>(kb.data()), 13);
        out.push_back(r.scelta ? 1 : 0);
        out.append(reinterpret_cast<const char*>(wb.data()), 13);
    }
    for (const Key& k : hints) {
        const auto kb = k.bytes();
        out.append(reinterpret_cast<const char*>(kb.data()), 13);
    }
    write_file_atomic(path, out);
    return {n, hints.size()};
}

std::string read_bounded_regular_file(const std::string& path, u64 max_bytes) {
    // Do not slurp a huge file, a pipe, or a device before validating its size.
    const int fd = open(path.c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) throw UsageError("archivio esterno non leggibile: " + path);
    struct Close { int fd; ~Close() { close(fd); } } closer{fd};
    struct stat sb{};
    if (fstat(fd, &sb) != 0 || !S_ISREG(sb.st_mode) || sb.st_size < 0 || u128(sb.st_size) > max_bytes ||
        u128(sb.st_size) > SIZE_MAX)
        throw UsageError("archivio esterno troppo grande o non regolare: " + path);
    std::string in(std::size_t(sb.st_size), '\0');
    std::size_t off = 0;
    while (off < in.size()) {
        const ssize_t n = read(fd, in.data() + off, std::min<std::size_t>(in.size() - off, 1 << 20));
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) throw UsageError("archivio esterno cambiato o troncato: " + path);
        off += std::size_t(n);
    }
    char extra;
    if (read(fd, &extra, 1) != 0) throw UsageError("archivio esterno cambiato: " + path);
    return in;
}

std::string read_external_archive(const std::string& path, u64 mib_limit) {
    const u128 limit = u128(mib_limit) * (1 << 20) / ARCH_BYTES_PER_RECORD * 27 + 28;
    return read_bounded_regular_file(path, u64(std::min<u128>(limit, SIZE_MAX)));
}

std::pair<u64, u64> Session::load_external(const std::string& path, const std::string& expected_hash) {
    const std::string in = read_external_archive(path, cfg.mib_archivio);
    if (!expected_hash.empty() && sha256_hex(in) != expected_hash) throw UsageError("archivio esterno cambiato: " + path);
    const std::size_t head = sizeof(kExtMagic) - 1;
    if (in.size() < head + 17 || in.compare(0, head, kExtMagic) != 0) throw UsageError("archivio esterno malformato: " + path);
    if (int(static_cast<unsigned char>(in[head])) != cfg.goal) throw UsageError("archivio esterno di un altro obiettivo: " + path);
    const u64 n = get_u64(in, head + 1), nh = get_u64(in, head + 9);
    const u64 body = in.size() - head - 17;
    if (n > body / 27 || nh > (body - n * 27) / 13 || body != n * 27 + nh * 13)  // no product can wrap
        throw UsageError("archivio esterno troncato: " + path);
    const u64 limit = (cfg.mib_archivio << 20) / ARCH_BYTES_PER_RECORD;
    if (n > limit || nh > limit - n || arch.size() > limit - n - nh || ext_hints_.size() > limit - n - nh - arch.size())
        throw UsageError("archivio esterno oltre --mib-archivio: " + path);
    auto valid = [&](const Key& k) {
        if (inst.abstract()) return k.side == 0 && k.black == 0 && k.kings == 0 && k.white < graph_node_count(inst);
        if (k.side > 1 || (k.white & k.black) || (k.kings & ~(k.white | k.black))) return false;
        Key parsed;
        return inst.parse(inst.text(k), parsed, true) && parsed == k;
    };
    // Validate every key before exposing any record to classification/extraction.
    for (std::size_t off = head + 17, i = 0; i < n + nh; ++i) {
        const auto* p = reinterpret_cast<const std::uint8_t*>(in.data() + off);
        if (!valid(Key::from_bytes(p)) || (i < n && (p[13] > 1 || (p[13] && !valid(Key::from_bytes(p + 14))))))
            throw UsageError("chiave o scelta malformata nell'archivio esterno: " + path);
        off += i < n ? 27 : 13;
    }
    std::size_t off = head + 17;
    u64 added = 0, hints = 0;
    ++comp_id_;
    // the file is in the slot order of the map that wrote it: make room first (flatmap.hpp)
    arch.reserve_more(n);
    ext_hints_.reserve(ext_hints_.size() + nh);
    for (u64 i = 0; i < n; ++i, off += 27) {
        const auto* p = reinterpret_cast<const std::uint8_t*>(in.data() + off);
        ArchRec r;
        r.np = true;
        r.scelta = p[13] != 0;
        r.witness = Key::from_bytes(p + 14);
        r.comp = comp_id_;
        if (arch.emplace(Key::from_bytes(p), r).second) ++added;
    }
    for (u64 i = 0; i < nh; ++i, off += 13) {
        const Key k = Key::from_bytes(reinterpret_cast<const std::uint8_t*>(in.data() + off));
        if (ext_hints_.emplace(k, key_hash(k), std::uint8_t(1)).second) ++hints;
    }
    st.archivio_byte = arch_bytes();
    st.archivio_byte_picco = std::max(st.archivio_byte_picco, st.archivio_byte);
    return {added, hints};
}

bool Session::root_in_archive(const Key& r, bool& np) const {
    auto it = arch.find(r);
    if (it == arch.end()) return false;
    np = it->second.np;
    return true;
}

// ---------------------------------------------------------------- stato (3.5)
ChildState Session::child_state(const Key& c, u64 h, int dc, std::uint8_t prepared) {
    ChildState cs;
    const NodeRecord* node = arch.node(c, h);
    {
        PROF_FINE(figlio_percorso);
        if (node && node->path >= 0) {  // repetition (4.1)
            ++st.ripetizioni;
            cs.kind = Kind::Dim;
            cs.cond = node->path;
            return cs;
        }
    }
    if (lemmas && !lemmas->empty()) {
        PROF_FINE(figlio_lemmi);
        LemmaUse use;
        if (lemmas->usable(c, cfg.goal, use)) {
            if (lemmas_seen_.insert(c).second) {
                if (use == LemmaUse::RefutesX) ++st.lemmi_usati_perde_x;
                else ++st.lemmi_usati_non_perde_x;
            }
            if (use == LemmaUse::Proves) {
                cs.kind = Kind::Dim;
                cs.cond = COND_INF;
            } else {
                cs.kind = Kind::ConfCerto;
                cs.rank = -1;
            }
            return cs;
        }
    }
    {
        PROF_FINE(figlio_archivio);
        if (const ArchRec* a = node && node->archived ? node : nullptr) {
            if (a->np) {
                cs.kind = Kind::Dim;
                cs.cond = COND_INF;
            } else {
                cs.kind = Kind::ConfCerto;
                cs.rank = a->rank;
            }
            return cs;
        }
    }
    {
        PROF_FINE(figlio_pend);
        if (const PendElem* p = node && node->pending >= 0 ? &pend.raw()[node->pending] : nullptr) {
            ++st.condizionali_riusati;
            cs.kind = Kind::Dim;
            cs.cond = p->cond;
            return cs;
        }
    }
    ++st.tt_ricerche;
#ifdef SOLVER_PARALLEL
    if (team) return team->state(*this, c, h, dc, {}, prepared);
#endif
    TTEntry e;
    {
        PROF_FINE(figlio_tabella);
        e = tt.find(c, h);
    }
    if (e) {
        switch (e.state()) {
            case TTState::TermBuono:
                ++st.tt_successi_term_buono;
                cs.kind = Kind::Dim;
                cs.cond = COND_INF;
                return cs;
            case TTState::TermCattivo:
                ++st.tt_successi_term_cattivo;
                cs.kind = Kind::ConfCerto;
                cs.rank = 0;
                return cs;
            case TTState::Indizio:
                ++st.tt_successi_indizio;
                cs.kind = Kind::ConfIndizio;
                return cs;
            case TTState::Dim:
            case TTState::Conf:
                // A copy whose archive record is gone (only with injected removals,
                // 10.7): the copy is not trusted; back to APERTO with INIZ.
                if (e.state() == TTState::Dim) ++st.tt_successi_dim;
                else ++st.tt_successi_conf;
                e.set_state(TTState::Aperto);
                e.set_pn_dn(iniz(c, dc, child_run(c)));
                [[fallthrough]];
            case TTState::Aperto:
                ++st.tt_successi_aperto;
                cs.kind = Kind::Aperto;
                cs.pn = e.pn();
                cs.dn = e.dn();
                cs.md = e.md();
                return cs;
            case TTState::Empty: break;
        }
    }
    // never seen, or entry replaced. INIZ is a pure function without side
    // effects: computed after the classification, only for internal nodes.
    if (cfg.immediate) {
        tt.prefetch_aux(h);  // read by the insertion below: overlap it with the classification
        if (!ext_hints_.empty() && !mode_certo && ext_hints_.get(c, h)) {
            // docs/worklog/ENGINE_DIAGNOSIS.md: a hint found by another job (a loss for X if the
            // database labels are right: path independent). It guides as an INDIZIO
            // leaf does and, like it, never enters a certificate.
            ++ext_hint_hits_;
            TTEntry ne;
            {
                PROF_SCOPE(tabella_ins);
                ne = tt.insert(c, h, st);
            }
            if (ne) {
                ne.set_flags(TTEntry::CLASSIFICATA);
                ne.set_state(TTState::Indizio);
                progress();
            }
            cs.kind = Kind::ConfIndizio;
            return cs;
        }
        Classification cl = classify_counted(c, prepared);
        Term t = term_of(c, cl);
        TTEntry ne;
        {
            PROF_SCOPE(tabella_ins);
            ne = tt.insert(c, h, st);
        }
        if (t != Term::Internal) {
            if (ne) {
                ne.set_flags(TTEntry::CLASSIFICATA);
                ne.set_state(t == Term::Good ? TTState::TermBuono : t == Term::BadCertain ? TTState::TermCattivo : TTState::Indizio);
                if (t == Term::Indizio) progress();  // E3: first INDIZIO of this entry
            }
            if (t == Term::Good) {
                cs.kind = Kind::Dim;
                cs.cond = COND_INF;
            } else if (t == Term::BadCertain) {
                cs.kind = Kind::ConfCerto;
                cs.rank = 0;
            } else {
                cs.kind = Kind::ConfIndizio;
            }
            return cs;
        }
        auto [p, q] = iniz(c, dc, child_run(c));
        if (ne) {
            ne.set_flags(TTEntry::CLASSIFICATA);
            ne.set_state(TTState::Aperto);
            ne.set_pn_dn(p, q);
            ne.set_md(md_sat(dc));
        }
        cs.kind = Kind::Aperto;
        cs.pn = p;
        cs.dn = q;
        cs.md = md_sat(dc);
        return cs;
    }
    auto [p, q] = iniz(c, dc, child_run(c));
    cs.kind = Kind::Aperto;
    cs.pn = p;
    cs.dn = q;
    cs.md = md_sat(dc);
    return cs;
}

// ---------------------------------------------------------------- outcome (3.6)
Outcome Session::compute_outcome(const Key& n, const std::vector<Key>& F, const std::vector<ChildState>& S, u64 p, u64 q) {
    PROF_SCOPE(esito);
    Outcome R;
    const bool orn = inst.side(n) == cfg.goal;
    if (orn) {
        int best = -1;
        for (std::size_t i = 0; i < S.size(); ++i)
            if (S[i].kind == Kind::Dim && (best < 0 || S[i].cond > S[best].cond)) best = int(i);
        if (best >= 0) {
            R.kind = Kind::Dim;
            R.scelta = true;
            R.witness = F[best];
            R.cond = S[best].cond;
            return R;
        }
        bool all_conf = true, all_certo = true;
        std::int64_t mx = -1;
        for (const auto& s : S) {
            if (s.kind == Kind::ConfCerto) mx = std::max(mx, s.rank);
            else if (s.kind == Kind::ConfIndizio) all_certo = false;
            else all_conf = false;
        }
        if (all_conf) {
            R.kind = all_certo ? Kind::ConfCerto : Kind::ConfIndizio;
            R.scelta = false;
            R.rank = 1 + mx;
            return R;
        }
    } else {
        int best = -1, first_ind = -1;
        for (std::size_t i = 0; i < S.size(); ++i) {
            if (S[i].kind == Kind::ConfCerto && (best < 0 || S[i].rank < S[best].rank)) best = int(i);
            if (S[i].kind == Kind::ConfIndizio && first_ind < 0) first_ind = int(i);
        }
        if (best >= 0) {
            R.kind = Kind::ConfCerto;
            R.scelta = true;
            R.witness = F[best];
            R.rank = 1 + S[best].rank;
            return R;
        }
        if (first_ind >= 0) {
            R.kind = Kind::ConfIndizio;
            R.scelta = true;
            R.witness = F[first_ind];
            return R;
        }
        bool all_dim = true;
        int mn = COND_INF;
        for (const auto& s : S) {
            if (s.kind == Kind::Dim) mn = std::min(mn, s.cond);
            else all_dim = false;
        }
        if (all_dim) {
            R.kind = Kind::Dim;
            R.scelta = false;
            R.cond = mn;
            return R;
        }
    }
    R.kind = Kind::Aperto;
    R.pn = p;
    R.dn = q;
    return R;
}

// ---------------------------------------------------------------- MID (3.7)
Outcome Session::mid(const Key& n, u64 hn, int d, u64 thp, u64 thd, bool inc) {
    PROF_SCOPE(mid);
    ++st.attivazioni;
    if (trace_)
        std::fprintf(stderr, "MID %s d=%d thp=%llu thd=%llu inc=%d\n", inst.text(n).c_str(), d, (unsigned long long)thp,
                     (unsigned long long)thd, int(inc));
    if (u64(d) > cfg.max_profondita) {
        if (diag_) diag_->interrupt_path = path_report("interruzione_profondita");
        throw Interrupt{"profondita"};
    }
    if (cfg.max_attivazioni && st.attivazioni > cfg.max_attivazioni) throw Interrupt{"budget_attivazioni"};
    if (u64(d) > st.profondita_max) st.profondita_max = u64(d);
    ++st.tt_ricerche;
    if (cfg.controlli_interni && hn != key_hash(n)) throw InternalError("MID: hash del nodo diverso da key_hash");
#ifdef SOLVER_PARALLEL
    TTEntry e;
    if (team) {
        team->await_owner(n, hn);
        e = frame(path_.size()).local.entry();
        auto state = team->state(*this, n, hn, d, e);
        if (state.kind != Kind::Aperto) {
            Outcome out;
            out.kind = state.kind;
            out.rank = state.rank;
            out.cond = state.cond;
            out.terminal = true;
            return out;
        }
    } else e = tt.find(n, hn);
#else
    TTEntry e = tt.find(n, hn);
#endif
    if (e && e.state() != TTState::Aperto) {
        // Only a stale archive copy can get here (precondition of MID).
        if ((e.state() == TTState::Dim || e.state() == TTState::Conf) && !arch.count(n, hn)) {
            e.set_state(TTState::Aperto);
            e.set_pn_dn(iniz(n, d, child_run(n)));
        } else {
            throw InternalError("MID su un nodo risolto: " + inst.text(n));
        }
    }
    if (!e) {
        {
            PROF_SCOPE(tabella_ins);
            e = tt.insert(n, hn, st);
        }
        if (!e) {  // bucket all locked: a local entry for this activation (5.3)
            e = frame(path_.size()).local.entry();
            e.reset(n);
        }
        e.set_key(n);
        e.set_state(TTState::Aperto);
        e.set_md(md_sat(d));
        e.set_pn_dn(iniz(n, d, child_run(n)));
    }
    if (!e.classified()) {  // deferred evaluation (or an entry replaced meanwhile)
        Classification cl = classify_counted(n);
        e.add_flags(TTEntry::CLASSIFICATA);
        Term t = term_of(n, cl);
        if (t != Term::Internal) {
            Outcome R;
            R.terminal = true;
            if (t == Term::Good) {
                e.set_state(TTState::TermBuono);
                R.kind = Kind::Dim;
                R.cond = COND_INF;
            } else if (t == Term::BadCertain) {
                e.set_state(TTState::TermCattivo);
                R.kind = Kind::ConfCerto;
                R.rank = 0;
            } else {
                e.set_state(TTState::Indizio);
                progress();  // E3
                R.kind = Kind::ConfIndizio;
            }
            return R;
        }
    }
    e.set_md(std::min<std::uint16_t>(e.md(), md_sat(d)));
    bool first_time = !e.expanded();
    const bool inc_in = inc;
    const bool lab_path = cfg.lab.needs_path() || cfg.lab.tca_limite;
    const u64 run_n = lab_path ? child_run(n) : 0;

    Frame& fr = frame(path_.size());
    path_.push_back(n);
    const std::size_t pi = path_.size() - 1;  // index of n on the path
    if (lab_path) {
        if (rev_run_.size() <= pi) rev_run_.resize(pi + 1), tca_run_.resize(pi + 1);
        rev_run_[pi] = run_n;
        tca_run_[pi] = 0;
    }
    // TCA limit (lab): no raise after K consecutive raises on the path above n
    const bool tca_ok = !cfg.lab.tca_limite || pi == 0 || tca_run_[pi - 1] < cfg.lab.tca_limite;
    if (diag_) {
        const int b = Diag::bucket(u64(d));
        ++diag_->act[b];
        if (inc) ++diag_->act_inc[b];
        if (d > 0 && (u64(d) == 10 || u64(d) == 100 || u64(d) == 1000 || u64(d) == 10000 || u64(d) == 100000)) ++diag_->reached[b];
        if (u64(d) >= diag_->next_report) {
            diag_->deepest = path_report("percorso_piu_profondo");
            diag_->deepest_d = u64(d);
            while (diag_->next_report <= u64(d)) diag_->next_report *= 2;
        }
    }
    arch.set_path(n, hn, d);
    const u64 s = pend.next_mark();
    e.add_flags(TTEntry::BLOCCATA);
    TT::Pin pinned(tt, e);
    const u64 exp_before = st.espansioni;
    ChildTrack* tr = nullptr;
    if (d >= 1 && d <= cfg.profondita_dati) {
        tr = &track_[n];
        ++tr->visite;
        if (d == 1) live_child_before_ = exp_before;
    }
    u64 p = 0, q = 0;  // numbers of the last iteration (INIZ(n) if none, see the handler)
    bool have_pq = false;
    unsigned ci = 0;
    bool cached = false;
    for (unsigned i = 0; i < cfg.cache_profondita; ++i) {
        const auto& candidate = fr.children(i);
        if (candidate.valid && candidate.parent == n) { ci = i; cached = true; break; }
    }
    if (!cached && cfg.cache_profondita == 2) ci = 1 - fr.recent;
    fr.recent = ci;
    auto& children = fr.children(ci);
    std::vector<Key>& F = children.F;
    std::vector<u64>& H = children.H;
    std::vector<ChildState>& S = fr.S;
    Outcome R;
    try {
        budget_expansion();  // may throw INTERRUZIONE (before the expansion: exact limit)
        ++st.espansioni;
#ifdef SOLVER_PARALLEL
        std::optional<ParallelTeam::Meter> meter;
        if (sample_search && !(mix64(hn) & (cfg.sample_period - 1))) meter.emplace(n);
#ifdef SOLVER_PAR_PROFILE
        if (team) team->sat_expand(n, hn, first_time);
#endif
#endif
        if (first_time) {
            ++st.prime_espansioni;
            progress();  // E1
        } else {
            ++st.riespansioni;
        }
        if (diag_) {
            static constexpr u64 lim[3] = {100, 1000, 10000};
            const int b = Diag::bucket(u64(d));
            ++(first_time ? diag_->exp_first : diag_->exp_re)[b];
            for (int t = 0; t < 3; ++t)
                if (u64(d) >= lim[t]) ++diag_->deep_exp[t], diag_->seen[t].insert(hn);
        }
        e.add_flags(TTEntry::ESPANSO);
        {
            PROF_SCOPE(successori);
            if (!cached) {
                children.valid = false;
                successors_.children(inst, n, hn, F, H); // one logical expansion (9.1)
                children.parent = n;
                children.valid = true;
            }
        }
        const std::size_t nf = F.size();
        S.resize(nf);
        fr.db_values.clear();
        if (batch_classification_ && cfg.immediate && first_time) {
            PROF_SCOPE(classifica);
            inst.prepare_classifications(F, fr.db_values);
        }
        // Terminal results returned by MID for a child whose entry could not be
        // stored (full bucket): terminals are path-independent pure functions of
        // the position (3.1), so they are remembered for this activation; without
        // this the parent would select the same child forever (no expansion, so
        // no budget is consumed).
        std::vector<std::int8_t>& term_seen = fr.term_seen;
        std::vector<ChildState>& term_state = fr.term_state;
        term_seen.clear();  // allocate and initialise only after a terminal return
        bool primo = true;
        bool primo_diag = true;
        const bool was_first = first_time;
        bool states_ready = false;
        int returned_child = -1;
        const bool orn = inst.side(n) == cfg.goal;
#ifdef SOLVER_PARALLEL
        ParallelTeam::Choice parallel_choice;
        // Root of the leader (docs/worklog/X_MOVE_RACE.md): path index 0 of the session marked as the leader's.
        const std::uint8_t* root_allow = team && pi == 0 && !root_only_.empty() ? root_filter(n, F, orn) : nullptr;
        // Second level (docs/worklog/X_MOVE_RACE.md §6): an X node listed in DAMA_GARA_LIVELLO2, not the leader's root.
        bool level2 = team && orn && team->level2_on() && !(pi == 0 && root_watch_) && team->level2_listed(n);
        std::vector<std::uint8_t> node_allow;
        const bool root_watch = team && pi == 0 && root_watch_;
        // Live numbers of a root move being searched: the leader's at path index 1, a split line's
        // search task at its own root. Their table entries change only when the activation returns.
        const int line_watch = !team ? -1 : pi == 1 && root_watch_ ? 0 : pi == 0 && watch_line_ > 0 ? watch_line_ : -1;
#endif
        bool incremental = cfg.stati_incrementali;
        const std::uint8_t* prepared_values = fr.db_values.empty() ? nullptr : fr.db_values.data();
        const u64 repetitions_at_entry = st.ripetizioni;
        const u64 pending_at_entry = st.condizionali_creati;
        for (;;) {
            ++st.iterazioni_mid;
            // Once this activation has encountered cyclic work, return to
            // the literal state refresh for the rest of the activation.
            if (incremental && (st.ripetizioni != repetitions_at_entry ||
                                st.condizionali_creati != pending_at_entry)) incremental = false;
#ifndef SOLVER_SENZA_PREFETCH
            {
                // The lookups below are independent: start all their memory
                // accesses first, so that the cache misses overlap.
                PROF_SCOPE(hash_prefetch);
#ifdef SOLVER_PARALLEL
                if (team) {
                    for (u64 h : H) team->prefetch(h);
                } else {
#endif
                for (std::size_t i = 0; i < nf; ++i) tt.prefetch_ctrl(H[i]);
                for (std::size_t i = 0; i < nf; ++i) {
                    tt.prefetch(H[i]);
#ifdef SOLVER_PREFETCH_SLOT_ARCHIVIO  // experiment: also the archive slot (hits only)
                    arch.prefetch(H[i]);
#else
                    arch.prefetch_ctrl(H[i]);
#endif
                }
#ifdef SOLVER_PARALLEL
                }
#endif
            }
#endif
            {
                PROF_SCOPE(figli);
                for (std::size_t i = 0; i < nf; ++i) {
                    // Only open estimates may be stale. Conditional proofs are
                    // always reread after an exit (lowering/truncation); certain
                    // results are persistent and the parent's path is fixed.
                    if (incremental && states_ready && int(i) != returned_child &&
                        !(S[i].kind == Kind::Dim && S[i].cond != COND_INF)) continue;
                    S[i] = child_state(F[i], H[i], d + 1, prepared_values ? prepared_values[i] : 255);
                    if (!term_seen.empty() && term_seen[i] >= 0 && S[i].kind == Kind::Aperto) S[i] = term_state[i];
                }
                states_ready = true;
                returned_child = -1;
            }
            if (first_time) {  // [K10] fig. 3: "if (n is a leaf) inc_flag = false"
                inc = false;
                first_time = false;
            }
#ifdef SOLVER_PARALLEL
            if (root_watch && root_only_.empty() && team->split_on()) {
                // Moves given to other lines of the team (docs/worklog/X_MOVE_RACE.md §3); all of them when
                // no open move is left to the leader.
                root_allow = team->root_mask(root_allow_);
                bool any = false;
                for (std::size_t i = 0; root_allow && i < S.size(); ++i) any |= root_allow[i] && S[i].kind == Kind::Aperto;
                if (!any) root_allow = nullptr;
            }
            if (level2) root_allow = team->node_mask(n, F, line_, node_allow);
#endif
            int c1 = -1;
            u64 thp1, thd1;
            std::uint32_t n_open = 0, n_old = 0;  // diagnostics only
            bool raised = false;
            {
            PROF_SCOPE(numeri);
            bool any_open = false, all_old = true;
            std::uint16_t min_md = 65535;
            // numbers (3.6)
            u64 pp = orn ? INF : 0, qq = orn ? 0 : INF;
            u64 v1 = INF, x2 = INF;
            for (std::size_t i = 0; i < S.size(); ++i) {
#ifdef SOLVER_PARALLEL
                // A move left out at an X node (forced root, or an open move given to a split line) counts as
                // a lost child (pn INF, dn 0): nothing.
                if (root_allow && !root_allow[i] && (S[i].kind == Kind::Aperto || (!root_only_.empty() && S[i].kind != Kind::Dim)))
                    continue;
#endif
                const auto& c = S[i];
                u64 cp, cd;
                if (c.kind == Kind::Dim) cp = 0, cd = INF;
                else if (c.kind == Kind::Aperto) {
                    cp = c.pn; cd = c.dn;
                    any_open = true;
                    ++n_open;
                    if (cfg.lab.tca_stretto ? c.md < e.md() : c.md <= e.md()) {
                        if (cfg.tca) inc = true;
                        ++n_old;
                    } else all_old = false;
                    min_md = std::min(min_md, c.md);
                    const u64 v = orn ? cp : cd;
                    if (c1 < 0 || v < v1) {
                        if (c1 >= 0) x2 = std::min(x2, v1);
                        c1 = int(i); v1 = v;
                    } else if (cfg.lab.parita_progresso && v == v1 && !inst.abstract() &&
                               !reversible_ply(n, F[i]) && reversible_ply(n, F[c1])) {
                        x2 = std::min(x2, v1);  // lab: on a tie an irreversible child goes first
                        c1 = int(i);
                    } else x2 = std::min(x2, v);
                }
                else cp = INF, cd = 0;
                if (orn) {
                    pp = std::min(pp, cp);
                    qq = sat_add(qq, cd, st.saturazioni);
                } else {
                    pp = sat_add(pp, cp, st.saturazioni);
                    qq = std::min(qq, cd);
                }
            }
            p = pp;
            q = qq;
            have_pq = true;
            if (cfg.tca && any_open && all_old && min_md != e.md()) {  // [K05] 4.2; [K10] p. 111
                e.set_md(min_md);
                ++st.md_aggiornamenti;
            }
            if (cfg.tca && primo && inc && tca_ok) {
                u64 a = std::max(thp, p >= INF ? INF : p + 1), b = std::max(thd, q >= INF ? INF : q + 1);
                if (a != thp || b != thd) ++st.tca_incrementi, raised = true;
                thp = a;
                thd = b;
            }
            if (primo && lab_path) tca_run_[pi] = raised ? (pi ? tca_run_[pi - 1] : 0) + 1 : 0;
#ifdef SOLVER_PARALLEL
            if (root_watch) team->root_numbers(F, S, c1);
            if (line_watch >= 0) team->line_numbers(unsigned(line_watch), n, p, q);
            // The only allowed move is lost: the root is not decided (the other moves were not searched).
            if (level2 && root_allow && p >= INF) {
                if (team->node_refuted(n, line_)) throw LineRefuted{};
                level2 = false;  // the first move is refuted: this node is open to every move
                root_allow = nullptr;
                continue;
            }
            if (root_allow && p >= INF && !root_only_.empty()) {
                if (!team->split_on()) throw Interrupt{"mossa_forzata_confutata"};
                root_only_.clear();  // DAMA_GARA_KR: the leader's listed move is lost, every move is open again
                root_allow_.clear();
                root_allow = nullptr;
                continue;
            }
#endif
            if (p >= thp || q >= thd) break;
            primo = false;
            if (c1 < 0) throw InternalError("MID: nessun figlio aperto in un nodo aperto");
            if (orn) {
                thp1 = std::min(thp, threshold_g(x2));
                thd1 = thd >= INF ? INF : thd - q + S[c1].dn;
            } else {
                thp1 = thp >= INF ? INF : thp - p + S[c1].pn;
                thd1 = std::min(thd, threshold_g(x2));
            }
            }
            if (diag_) {
                if (diag_->lev.size() <= pi) diag_->lev.resize(pi + 1);
                DiagLevel& L = diag_->lev[pi];
                L.p = p, L.q = q, L.thp = thp, L.thd = thd, L.open = n_open, L.old = n_old, L.nf = std::uint32_t(nf);
                if (primo_diag) L.first = was_first, L.inc_in = inc_in, L.raised = raised, L.orn = orn;
                if (raised) ++diag_->raises[Diag::bucket(u64(d))];
                primo_diag = false;
            }
            if (incremental) {
                // A transposition may have solved / made pending this child
                // since its last read. Never enter MID using a stale estimate.
                const ChildState fresh = child_state(F[c1], H[c1], d + 1);
                const auto& old = S[c1];
                if (fresh.kind != old.kind || fresh.pn != old.pn || fresh.dn != old.dn ||
                    fresh.cond != old.cond || fresh.rank != old.rank || fresh.md != old.md) {
                    S[c1] = fresh;
                    continue;
                }
            }
            guard_iteration();  // may throw STALLO (4.3)
#ifdef SOLVER_PARALLEL
            std::optional<ParallelTeam::Descent> offer;
            if (team) {
                offer.emplace(*team, n, F, S, c1, orn, parallel_choice, thp == INF ? INF : thp - p);
            }
            if (meter) meter->pause();
#endif
#ifdef SOLVER_PARALLEL
            Outcome rc;
            try {
                rc = mid(F[c1], H[c1], d + 1, thp1, thd1, inc);
            } catch (const NodeRecall& r) {
                if (r.index != pi) throw;
                // A second-level line proved one of this node's moves: read the children again.
                offer.reset();
                if (meter) meter->resume();
                returned_child = c1;
                continue;
            }
            offer.reset();
            if (meter) meter->resume();
#else
            Outcome rc = mid(F[c1], H[c1], d + 1, thp1, thd1, inc);
#endif
            returned_child = c1;
            if (rc.terminal) {
                if (term_seen.empty()) {
                    term_seen.assign(nf, -1);
                    term_state.resize(nf);
                }
                ChildState ts;
                ts.kind = rc.kind;
                ts.cond = rc.cond;
                ts.rank = rc.rank;
                term_state[c1] = ts;
                term_seen[c1] = 1;
            }
        }
        R = compute_outcome(n, F, S, p, q);
        if (R.kind == Kind::Dim && R.cond >= d) {
            // Check inside MID's try, before USCITA pops this activation. On
            // refusal the usual interruption path truncates its PEND tail.
            const auto begin = pend.tail_begin(s);
            const u64 limit = (cfg.mib_archivio << 20) / ARCH_BYTES_PER_RECORD;
            const u64 used = arch.size() + ext_hints_.size();
            if (used > limit || pend.size() - begin + 1 > limit - used) {
                u64 records = 1;
                for (std::size_t i = begin; i < pend.size(); ++i)
                    if (pend.raw()[i].cond >= d) ++records;
                ensure_archive_room(records);
            }
        } else if (R.kind == Kind::Dim && pend.size() >= cfg.max_pendenti) {
            throw Interrupt{"pendenti_pieni"};
        }
        if (diag_) {
            const int b = Diag::bucket(u64(d));
            if (R.kind != Kind::Aperto) ++diag_->exit_solved[b];
            else if (p >= thp) ++diag_->exit_p[b];
            else ++diag_->exit_q[b];
        }
        if (R.kind == Kind::ConfCerto) {
            // The witness / children must be certain refutations (4.7). The record
            // enters the archive here, with the check; USCITA finds it present.
            arch_add_pe(n, R.scelta, R.witness, R.rank, &F, &S);
        }
    } catch (...) {
        if (!have_pq || p == 0 || q == 0 || p >= INF || q >= INF) std::tie(p, q) = iniz(n, d, run_n);
        if (diag_) ++diag_->exit_thrown[Diag::bucket(u64(d))];
        Outcome A;
        A.kind = Kind::Aperto;
        A.pn = p;
        A.dn = q;
        exit_activation(n, hn, d, s, e, A, exp_before);
        if (tr) tr->espansioni += st.espansioni - exp_before;
        throw;
    }
    exit_activation(n, hn, d, s, e, R, exp_before);
    if (tr) {
        tr->espansioni += st.espansioni - exp_before;
        if (R.kind == Kind::Dim && R.cond == 0 && d >= 1) tr->ripetizione_radice = true;
    }
    return R;
}

// ---------------------------------------------------------------- USCITA (3.8)
void Session::exit_activation(const Key& n, u64 hn, int d, u64 s, TTEntry e, Outcome& R, u64 exp_before) {
    PROF_SCOPE(uscita);
    e.prefetch_aux();  // `lavoro` is updated at the end
    path_.pop_back();
    arch.set_path(n, hn, -1);
    e.clear_flags(TTEntry::BLOCCATA);
    const bool mutate_keep = mutate_keep_;
    const bool mutate_nolower = mutate_nolower_;
    if (R.kind == Kind::Dim && R.cond >= d) {
        // discharge (lemma A): elements with cond >= d plus n form a closed component
        auto K = pend.take_tail(s, [d](const PendElem& x) { return x.cond >= d; });
        std::vector<std::tuple<Key, bool, Key>>& comp = comp_scratch_;
        comp.clear();
        comp.reserve(K.size() + 1);
        for (const auto& x : K) comp.emplace_back(x.key, x.scelta, x.witness);
        comp.emplace_back(n, R.scelta, R.witness);
        if (cfg.controlli_interni) {
            // invariant (b): no element created before s has cond >= d
            for (std::size_t i = 0; i < pend.tail_begin(s); ++i)
                if (pend.raw()[i].cond >= d) throw InternalError("invariante (b) violato allo scarico");
        }
        arch_add_component(comp);
        ++st.scarichi;
        st.nodi_scaricati += comp.size();
        if (e.state() == TTState::Aperto) e.set_state(TTState::Dim);
        R.cond = COND_INF;
        if (cfg.controlli_interni) check_invariants();
    } else if (R.kind == Kind::Dim) {
        // lowering (lemma B)
        const int c = R.cond;
        if (!mutate_nolower) {
            auto& v = pend.raw();
            for (std::size_t i = pend.tail_begin(s); i < v.size(); ++i) {
                if (v[i].cond > c) {
                    v[i].cond = c;
                    ++st.abbassamenti;
                }
            }
        }
        pend.add(n, R.scelta, R.witness, c);
        ++st.condizionali_creati;
        st.pendenti_max = std::max<u64>(st.pendenti_max, pend.size());
        st.pendenti_byte_picco = std::max<u64>(st.pendenti_byte_picco, pend.size() * PEND_BYTES_PER_ELEM);
        const std::size_t pi = path_.size();  // n's index on the path before the pop
        e.set_pn_dn(iniz(n, d, cfg.lab.needs_path() && pi < rev_run_.size() ? rev_run_[pi] : 0));  // fallback value (3.4)
    } else {
        // truncation (lemma C)
        std::vector<PendElem> V;
        if (mutate_keep) V = pend.take_tail(s, [d](const PendElem& x) { return x.cond >= d; });  // WRONG on purpose
        else V = pend.take_tail(s, [](const PendElem&) { return true; });
        if (!V.empty()) {
            ++st.troncamenti;
            st.condizionali_scartati += V.size();
            for (const auto& x : V) {
                if (TTEntry xe = tt.find(x.key)) xe.set_pn_dn(iniz(x.key, xe.md()));
            }
        }
        if (R.kind == Kind::ConfCerto) {
            arch_add_pe(n, R.scelta, R.witness, R.rank);
            if (e.state() == TTState::Aperto) e.set_state(TTState::Conf);
        } else if (R.kind == Kind::ConfIndizio) {
            if (e.state() != TTState::Indizio) progress();  // E3
            e.set_state(TTState::Indizio);
        } else {
            e.set_pn_dn(R.pn, R.dn);  // values computed before the truncation (S6)
        }
        if (cfg.controlli_interni && !mutate_keep) check_invariants();
    }
    if (trace_)
        std::fprintf(stderr, "USCITA %s d=%d kind=%d cond=%d pn=%llu dn=%llu pend=%zu arch=%zu\n", inst.text(n).c_str(), d,
                     int(R.kind), R.cond, (unsigned long long)R.pn, (unsigned long long)R.dn, pend.size(), arch.size());
    u64 work = st.espansioni - exp_before;
#ifdef SOLVER_PARALLEL
    if (team) { team->update(e, hn, e.lavoro(), work); return; }
#endif
    e.set_lavoro(static_cast<std::uint32_t>(std::min<u64>(u64(e.lavoro()) + work, 0xffffffffULL)));
}

// ---------------------------------------------------------------- RICERCA (3.9)
bool Session::resolved(const Key& r, RootResult& out) {
    auto it = arch.find(r);
    if (it != arch.end()) {
        out.esito = it->second.np ? Esito::NonPerde : Esito::Perde;
        return true;
    }
    if (TTEntry e = tt.find(r); e && e.state() == TTState::Indizio) {
        out.esito = Esito::PerdeIndizio;
        return true;
    }
    return false;
}

RootResult Session::search_root(const Key& r) {
    RootResult out;
    Classification cl = classify_counted(r);
    Term t = term_of(r, cl);
    if (t == Term::Good) return RootResult{Esito::NonPerde, ""};
    if (t == Term::BadCertain) return RootResult{Esito::Perde, ""};
    if (t == Term::Indizio) return RootResult{Esito::PerdeIndizio, ""};
    // A lemma at the root is not used: a certificate cannot have its root as an
    // exit (CERTIFICATE_SPEC 2.5, E_RADICE_ASSENTE); the root is searched normally.
    if (resolved(r, out)) return out;
    guard_count_ = 0;
    for (;;) {
        std::string interrupt;
        try {
            auto t0 = active_now();
            search_t0_ = t0;
            in_search_ = true;
            Outcome R;
            try {
                R = mid(r, key_hash(r), 0, INF, INF, false);
            } catch (...) {
                in_search_ = false;
                st.tempo_ricerca += active_micros_since(t0);
                throw;
            }
            in_search_ = false;
            st.tempo_ricerca += active_micros_since(t0);
            if (R.kind == Kind::Aperto) throw InternalError("MID(radice) con soglie INF uscito aperto");
            if (!path_.empty() || !pend.empty()) throw InternalError("percorso o PEND non vuoti dopo la radice");
            if (R.kind == Kind::Dim) return RootResult{Esito::NonPerde, ""};
            if (R.kind == Kind::ConfCerto) return RootResult{Esito::Perde, ""};
            return RootResult{Esito::PerdeIndizio, ""};
        } catch (Stall&) {
            ++st.stalli;
            if (!path_.empty() || !pend.empty()) throw InternalError("percorso o PEND non vuoti dopo lo stallo");
            try {
                closure(r, false);
                if (closure_interval_) {
                    closure_interval_ = closure_interval_ > UINT64_MAX / 2 ? UINT64_MAX : 2 * closure_interval_;
                    next_closure_ = closure_interval_ > UINT64_MAX - st.espansioni ? UINT64_MAX : st.espansioni + closure_interval_;
                }
            } catch (Interrupt& i) {
                interrupt = i.reason;
            }
            if (interrupt.empty()) {
                if (resolved(r, out)) return out;
                guard_count_ = 0;
                continue;
            }
        } catch (Interrupt& i) {
            interrupt = i.reason;
        }
        // INTERRUZIONE
        if (!path_.empty() || !pend.empty()) throw InternalError("percorso o PEND non vuoti dopo l'interruzione");
        if (cfg.controlli_interni && tt.locked_count() != 0) throw InternalError("voci bloccate in tabella dopo l'interruzione");
        if (cfg.chiusura_finale) {
            const bool was = extraction_phase_;
            begin_extraction_budget();
            try {
                closure(r, true);
            } catch (Interrupt&) {
            }
            extraction_phase_ = was;
        }
        if (resolved(r, out)) return out;
        return RootResult{Esito::Ignoto, interrupt};
    }
}

RootResult Session::solve(const Key& r) {
    root_ = r;
    if (!cfg.check_budget()) throw UsageError("budget: almeno uno tra max_espansioni e max_secondi deve essere finito");
#ifdef SOLVER_PARALLEL
    RootResult res = ParallelTeam(*this).run(r);
#else
    RootResult res = search_root(r);
#endif
    if (res.esito == Esito::PerdeIndizio && cfg.certifica_perde && !mode_certo) {
        // 2.3: relaunch in mode `certo` on the same session with the residual
        // budget. The INDIZIO entries are meaningless in mode `certo` (3.10):
        // they are dropped first.
        mode_certo = true;
        tt.drop_indizi();
        RootResult again = search_root(r);
        if (again.esito != Esito::Ignoto) res = again;
    }
    if (!cfg.lab2.dump.empty()) lab2_dump(r, res.esito);
    return res;
}

// Laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md, solver/lab2/README.md): training rows.
// A text header line, then fixed 88-byte little-endian rows: for the root and for two samples
// of the expanded nodes left in the table (chosen by a hash of the position and by their work,
// so the same job gives the same file), one row for the node and one for each of its children,
// with what the search knows of each one at the end (state, flags, work below it, numbers),
// its features and its key.
void Session::lab2_dump(const Key& r, Esito esito) {
    if (inst.abstract()) return;
    inst.set_stats(nullptr);  // the counters describe the search: nothing below is counted
    struct Restore {
        Instance& i;
        Stats* s;
        ~Restore() { i.set_stats(s); }
    } restore{inst, &st};
    auto expanded_node = [](TTEntry e) {
        const TTState s = e.state();
        return e.expanded() && (s == TTState::Aperto || s == TTState::Dim || s == TTState::Conf || s == TTState::Indizio);
    };
    // Two samples of the expanded nodes: (a) uniform, about G of them (by a hash of the
    // position); (b) every node whose work is at least T, the smallest power of two that
    // keeps them at most G (the rare large subtrees, which a uniform sample would miss).
    u64 n_exp = 0, by_log[34] = {};
    tt.for_each_entry([&](TTEntry e) {
        if (!expanded_node(e)) return;
        ++n_exp;
        ++by_log[64 - std::countl_zero(u64(e.lavoro()) | 1)];
    });
    const u64 G = cfg.lab2.dump_gruppi;
    int tlog = 33;  // T = 2^(tlog - 1): count of entries with work >= T, from the top
    for (u64 above = by_log[33]; tlog > 1 && above + by_log[tlog - 1] <= G; above += by_log[--tlog]) {}
    const u64 T = u64(1) << (tlog - 1);
    std::vector<std::pair<Key, std::uint8_t>> nodes{{r, 2}};
    tt.for_each_entry([&](TTEntry e) {
        if (!expanded_node(e) || e.key() == r) return;
        const Key k = e.key();
        if (e.lavoro() >= T) nodes.push_back({k, 3});
        else if (n_exp <= G || mix64(key_hash(k) ^ 0x1ab2ULL) % n_exp < G) nodes.push_back({k, 0});
    });
    std::sort(nodes.begin() + 1, nodes.end());  // table order depends on the hash layout: sort
    std::string out;
    out += "LAB2-DUMP 1 nf " + std::to_string(LAB2_NF) + " riga 88 obiettivo " + (cfg.goal == W ? "W" : "B") +
           " esito " + esito_name(esito) + " espansioni " + std::to_string(st.espansioni) + " espansi_in_tabella " +
           std::to_string(n_exp) + " soglia_lavoro " + std::to_string(T) + " gruppi " + std::to_string(nodes.size()) +
           " radice " + inst.text(r) + "\n";
    auto put = [&](const void* p, std::size_t n) { out.append(static_cast<const char*>(p), n); };
    auto lg = [](u64 x) -> std::uint8_t { return x == 0 ? 0 : x >= INF ? 255 : std::uint8_t(64 - std::countl_zero(x)); };
    std::vector<Key> children;
    auto row = [&](std::uint8_t tipo, const Key& k, std::uint32_t group) {
        const u64 h = key_hash(k);
        std::uint8_t stato = 0, flags = 0, pnl = 0, dnl = 0, term = 0;
        std::uint16_t md = 0;
        std::uint32_t lavoro = 0;
        if (const ArchRec* a = arch.get(k, h)) flags |= a->np ? 0x80 : 0x40;
        if (TTEntry e = tt.find_reference(k, h)) {
            stato = std::uint8_t(e.state());
            flags |= std::uint8_t(e.flags() & 7);
            md = e.md();
            lavoro = e.lavoro();
            if (e.state() == TTState::Aperto) pnl = lg(e.pn()), dnl = lg(e.dn());
        }
        if (stato == 0 && !(flags & 0xc0)) {  // never kept: what is it by classification?
            const Term t = term_of(k, inst.classify(k));
            term = t == Term::Internal ? 1 : t == Term::Good ? 2 : t == Term::BadCertain ? 3 : 4;
        }
        int qpieces = 0;
        const auto [mob, qclass] = inst.iniz_mobilita_valore(k, cfg.goal, 2, &qpieces);
        Lab2Features f{};
        inst.lab2_features(k, cfg.goal, mob, qclass, qpieces, f);
        std::uint8_t head[8] = {tipo, stato, flags, pnl, dnl, term, std::uint8_t(md & 0xff), std::uint8_t(md >> 8)};
        put(head, 8);
        for (std::uint32_t v : {lavoro, group})
            for (int b = 0; b < 4; ++b) out.push_back(char((v >> (8 * b)) & 0xff));
        for (int i = 0; i < LAB2_NF; ++i) {
            const auto v = std::uint16_t(f.f[i]);
            out.push_back(char(v & 0xff)), out.push_back(char(v >> 8));
        }
        for (std::uint32_t v : {k.white, k.black, k.kings})
            for (int b = 0; b < 4; ++b) out.push_back(char((v >> (8 * b)) & 0xff));
        out.push_back(char(k.side));
        // with a model: its two log2 factors (after tau) on the 1/16 grid, for the fitting tools
        std::int64_t s16[2] = {0, 0};
        if (const Lab2Model* m = cfg.lab2.modello.get()) {
            const auto [sp, sd] = m->factors(f);
            s16[0] = fdiv(lab2_tau(sp, cfg.lab2.tau_a, cfg.lab2.tau_b) + 8, 16);
            s16[1] = fdiv(lab2_tau(sd, cfg.lab2.tau_a, cfg.lab2.tau_b) + 8, 16);
        }
        for (std::int64_t s : s16) {
            const auto v = std::uint16_t(std::int16_t(std::clamp<std::int64_t>(s, -32768, 32767)));
            out.push_back(char(v & 0xff)), out.push_back(char(v >> 8));
        }
        for (int i = 16 + 2 * LAB2_NF + 13 + 4; i < 88; ++i) out.push_back(0);
    };
    static_assert(16 + 2 * LAB2_NF + 13 + 4 <= 88, "row of 88 bytes");
    for (std::size_t g = 0; g < nodes.size(); ++g) {
        row(nodes[g].second, nodes[g].first, std::uint32_t(g));
        inst.successors(nodes[g].first, children);
        for (const Key& c : children) row(1, c, std::uint32_t(g));
    }
    write_file_atomic(cfg.lab2.dump, out);
}

// ---------------------------------------------------------------- diagnostics (laboratory 1)
std::string Session::path_report(const char* why) const {
    std::ostringstream o;
    const std::size_t L = path_.size();
    o << "percorso " << why << " lunghezza " << L << " espansioni " << st.espansioni << "\n";
    if (L == 0 || inst.abstract()) return o.str();
    u64 irr = 0, last_irr = 0, longest = 0, run = 0, captures = 0;
    int pmin = 99;
    for (std::size_t i = 0; i < L; ++i) pmin = std::min(pmin, std::popcount(path_[i].white | path_[i].black));
    for (std::size_t i = 1; i < L; ++i) {
        if (reversible_ply(path_[i - 1], path_[i])) {
            longest = std::max(longest, ++run);
        } else {
            ++irr, last_irr = i, run = 0;
            if (std::popcount(path_[i - 1].white | path_[i - 1].black) != std::popcount(path_[i].white | path_[i].black)) ++captures;
        }
    }
    const Key& z = path_[L - 1];
    o << "pezzi radice " << std::popcount(path_[0].white | path_[0].black) << " fondo " << std::popcount(z.white | z.black)
      << " minimo " << pmin << " dame_fondo " << std::popcount(z.kings) << "\n";
    o << "semimosse_irreversibili " << irr << " prese " << captures << " ultima_irreversibile_a " << last_irr
      << " coda_reversibile " << (L - 1 - last_irr) << " serie_reversibile_max " << longest << "\n";
    // distinct positions per reversible segment = path length (positions on the path are all distinct)
    if (diag_) {
        const auto& lev = diag_->lev;
        static constexpr std::size_t cut[] = {0, 10, 100, 1000, 10000, 100000, 1000000};
        o << "tratto da a livelli prima_espansione inc_ingresso innalzati thp_inf thd_inf mediana_aperti mediana_vecchi "
             "mediana_log2_margine_p mediana_log2_margine_d\n";
        for (std::size_t s = 0; s + 1 < std::size(cut) && cut[s] + 1 < L; ++s) {
            const std::size_t a = cut[s], b = std::min(L - 1, std::min(cut[s + 1], lev.size()));
            if (a >= b) break;
            u64 nfirst = 0, ninc = 0, nraised = 0, pinf = 0, dinf = 0;
            std::vector<u64> op, ol, mp, md;
            for (std::size_t i = a; i < b; ++i) {
                const DiagLevel& v = lev[i];
                nfirst += v.first, ninc += v.inc_in, nraised += v.raised;
                pinf += v.thp >= INF, dinf += v.thd >= INF;
                op.push_back(v.open), ol.push_back(v.old);
                auto lg = [](u64 x) -> u64 { return x ? 64 - std::countl_zero(x) : 0; };
                mp.push_back(v.thp >= INF ? 99 : lg(v.thp > v.p ? v.thp - v.p : 0));
                md.push_back(v.thd >= INF ? 99 : lg(v.thd > v.q ? v.thd - v.q : 0));
            }
            auto med = [](std::vector<u64> x) { std::nth_element(x.begin(), x.begin() + x.size() / 2, x.end()); return x[x.size() / 2]; };
            o << "tratto " << a << ' ' << b << ' ' << (b - a) << ' ' << nfirst << ' ' << ninc << ' ' << nraised << ' ' << pinf
              << ' ' << dinf << ' ' << med(op) << ' ' << med(ol) << ' ' << med(mp) << ' ' << med(md) << "\n";
        }
    }
    auto line = [&](std::size_t i) {
        o << "  d " << i << ' ' << inst.text(path_[i]);
        if (diag_ && i < diag_->lev.size() && i + 1 < L) {
            const DiagLevel& v = diag_->lev[i];
            o << " or " << int(v.orn) << " p " << v.p << " q " << v.q << " thp " << (v.thp >= INF ? std::string("INF") : std::to_string(v.thp))
              << " thd " << (v.thd >= INF ? std::string("INF") : std::to_string(v.thd)) << " figli " << v.nf << " aperti " << v.open
              << " vecchi " << v.old << " prima " << int(v.first) << " inc " << int(v.inc_in) << " innalzato " << int(v.raised);
        }
        o << "\n";
    };
    std::size_t last = 0;
    auto show = [&](std::size_t from, std::size_t to) {
        for (std::size_t i = std::max(from, last); i < std::min(to, L); ++i) line(i);
        last = std::max(last, std::min(to, L));
    };
    show(0, 6);
    if (last_irr > 3) show(last_irr - 3, last_irr + 3);
    for (std::size_t m = 1000; m < L; m *= 10) show(m, m + 2);
    show(L >= 8 ? L - 8 : 0, L);
    return o.str();
}

std::string Session::diag_text() const {
    if (!diag_) return "";
    const Diag& g = *diag_;
    std::ostringstream o;
    o << "DIAGNOSI-LAB1 1\n";
    o << "secchi_profondita 0-9 10-99 100-999 1000-9999 10^4-10^5 10^5-10^6 >=10^6\n";
    auto row = [&](const char* name, const u64* v) {
        o << name;
        for (int i = 0; i < Diag::NB; ++i) o << ' ' << v[i];
        o << "\n";
    };
    row("espansioni_prime", g.exp_first);
    row("espansioni_ripetute", g.exp_re);
    row("attivazioni", g.act);
    row("attivazioni_con_inc", g.act_inc);
    row("innalzamenti_tca", g.raises);
    row("uscite_pn_oltre_soglia", g.exit_p);
    row("uscite_dn_oltre_soglia", g.exit_q);
    row("uscite_risolte", g.exit_solved);
    row("uscite_per_eccezione", g.exit_thrown);
    row("ingressi_a_10^k", g.reached);
    static constexpr u64 lim[3] = {100, 1000, 10000};
    for (int t = 0; t < 3; ++t)
        o << "espansioni_da_profondita " << lim[t] << ' ' << g.deep_exp[t] << " posizioni_distinte " << g.seen[t].size() << "\n";
    o << "profondita_massima " << st.profondita_max << "\n";
    if (!g.deepest.empty()) o << g.deepest;
    if (!g.interrupt_path.empty()) o << g.interrupt_path;
    return o.str();
}

// ---------------------------------------------------------------- internal checks (10.6)
bool Session::record_valid_np(const Key& q, bool scelta, const Key& w, const std::function<bool(const Key&)>& cov) {
    std::vector<Key> F;
    inst.successors(q, F);
    const bool xnode = inst.side(q) == cfg.goal;
    if (scelta) {
        if (!xnode) return false;
        return std::find(F.begin(), F.end(), w) != F.end() && cov(w);
    }
    if (xnode) return false;
    for (const auto& s : F)
        if (!cov(s)) return false;
    return true;
}

void Session::check_invariants() {
    // (c): the NON_PERDE records of the archive are closed w.r.t. ARCH u TB u LEM.
    auto good_base = [&](const Key& k) -> bool {
        auto it = arch.find(k);
        if (it != arch.end()) return it->second.np;
        if (lemmas && !lemmas->empty()) {
            LemmaUse u;
            if (lemmas->usable(k, cfg.goal, u) && u == LemmaUse::Proves) return true;
        }
        Classification c = inst.classify(k);
        return term_of(k, c) == Term::Good;
    };
    for (const auto& [k, r] : arch) {
        if (r.np) {
            if (!record_valid_np(k, r.scelta, r.witness, good_base))
                throw InternalError("invariante (c) violato: record NON_PERDE non chiuso in " + inst.text(k));
        } else {
            std::vector<Key> F;
            inst.successors(k, F);
            auto rank_of = [&](const Key& c, std::int64_t& rk) -> bool {
                auto it = arch.find(c);
                if (it != arch.end()) {
                    if (it->second.np) return false;
                    rk = it->second.rank;
                    return true;
                }
                if (lemmas && !lemmas->empty()) {
                    LemmaUse u;
                    if (lemmas->usable(c, cfg.goal, u) && u == LemmaUse::RefutesX) {
                        rk = -1;
                        return true;
                    }
                }
                Classification cl = inst.classify(c);
                if (term_of(c, cl) == Term::BadCertain) {
                    rk = 0;
                    return true;
                }
                return false;
            };
            std::int64_t rk = 0;
            if (r.scelta) {
                if (!rank_of(r.witness, rk) || rk >= r.rank)
                    throw InternalError("record PERDE non valido in " + inst.text(k));
            } else {
                for (const auto& c : F)
                    if (!rank_of(c, rk) || rk >= r.rank) throw InternalError("record PERDE non valido in " + inst.text(k));
            }
        }
    }
    // (a), (b): every PEND element is locally valid w.r.t. Cop_k for k <= cond.
    const int D = int(path_.size()) - 1;
    for (const auto& x : pend.raw()) {
        if (x.cond > D) throw InternalError("invariante (b) violato: cond oltre il percorso");
        const int k = x.cond;
        auto cop = [&](const Key& c) -> bool {
            if (good_base(c)) return true;
            if (const PendElem* p = pend.find(c); p && p->cond >= k) return true;
            if (const auto* nr = arch.node(c, key_hash(c)); nr && nr->path >= k) return true;
            return false;
        };
        if (!record_valid_np(x.key, x.scelta, x.witness, cop))
            throw InternalError("invariante (a) violato per l'elemento pendente " + inst.text(x.key));
    }
}

}  // namespace solver
