// Draughts driver of the consistency scan (docs/SCANSIONE.md 4 and 5).
//
// A slice is a material (wm, wk, bm, bk), not normalised, with both sides to
// move. Every placement of the material is generated directly (Placement:
// occupied squares x word of piece types), independently of the database
// index; the number of valid positions is then compared with the size of
// the corresponding database slice.
//
// Phase 1 classifies every position of the slice with the checker's
// functions (classify -> Instance::successors, Instance::leaf) and stores the
// answer in one byte per placement and side. Phase 2 runs the per-position
// check (check_leaf) on every valid leaf; successors of the same material are
// classified from the arrays, the others directly (bounded memo).
#include "dama_verify/scan.hpp"
#include "dama_verify/scan_fast.hpp"

#include "egdb_raw/format.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <fstream>
#include <mutex>
#include <ostream>
#include <sstream>
#include <thread>

namespace dv::scan {

std::string Material::name() const {
    return std::to_string(wm) + std::to_string(wk) + std::to_string(bm) + std::to_string(bk);
}

std::vector<Material> slices_with(int n) {
    std::vector<Material> out;
    for (int w = 1; w <= 5; ++w) {
        const int b = n - w;
        if (b < 1 || b > 5) continue;
        for (int wk = 0; wk <= w; ++wk) {
            for (int bk = 0; bk <= b; ++bk) out.push_back(Material{w - wk, wk, b - bk, bk});
        }
    }
    return out;
}

// ------------------------------------------------------------ placements
namespace {

// Pascal's triangle C(n, k), n = 0..32, k = 0..12 (built by additions only).
struct Binomials {
    std::uint64_t c[33][13] = {};
    Binomials() {
        for (int n = 0; n <= 32; ++n) {
            c[n][0] = 1;
            for (int k = 1; k <= 12; ++k) c[n][k] = n == 0 ? 0 : c[n - 1][k - 1] + c[n - 1][k];
        }
    }
};
const Binomials kBinom;

std::uint64_t binom(int n, int k) {
    if (k < 0 || n < 0 || k > n || n > 32 || k > 12) return 0;
    return kBinom.c[n][k];
}

std::uint64_t factorial(int n) {
    static const std::array<std::uint64_t, 13> f = [] {
        std::array<std::uint64_t, 13> a{};
        a[0] = 1;
        for (int i = 1; i <= 12; ++i) a[static_cast<std::size_t>(i)] = a[static_cast<std::size_t>(i - 1)] * static_cast<std::uint64_t>(i);
        return a;
    }();
    return f[static_cast<std::size_t>(n)];
}

// Number of distinct words with the given counts of the four piece types.
std::uint64_t multinomial(const int c[4]) {
    std::uint64_t r = factorial(c[0] + c[1] + c[2] + c[3]);
    for (int t = 0; t < 4; ++t) r /= factorial(c[t]);
    return r;
}

int type_index(Piece p) { return static_cast<int>(p) - 1; }  // WhiteMan 0 .. BlackKing 3

}  // namespace

Placement::Placement(const Material& m) : m_(m), n_(m.pieces()) {
    if (n_ < 1 || n_ > 12) throw ScanFailure("materiale non ammesso: " + m.name());
    combos_ = binom(32, n_);
    const int c[4] = {m.wm, m.wk, m.bm, m.bk};
    words_ = multinomial(c);
    for (int i = 0; i < m.wm; ++i) first_word_.push_back(Piece::WhiteMan);
    for (int i = 0; i < m.wk; ++i) first_word_.push_back(Piece::WhiteKing);
    for (int i = 0; i < m.bm; ++i) first_word_.push_back(Piece::BlackMan);
    for (int i = 0; i < m.bk; ++i) first_word_.push_back(Piece::BlackKing);
}

std::uint64_t Placement::rank(const Position& p) const {
    int cnt[4] = {0, 0, 0, 0};
    int squares[32];
    Piece word[32];
    int k = 0;
    for (int s = 1; s <= kSquares; ++s) {
        const Piece q = p.board[static_cast<std::size_t>(s - 1)];
        if (q == Piece::Empty) continue;
        const int t = type_index(q);
        if (t < 0 || t > 3) return UINT64_MAX;
        ++cnt[t];
        squares[k] = s;
        word[k] = q;
        ++k;
    }
    if (cnt[0] != m_.wm || cnt[1] != m_.wk || cnt[2] != m_.bm || cnt[3] != m_.bk) return UINT64_MAX;
    std::uint64_t combo = 0;  // colex rank of the 0-based squares
    for (int i = 0; i < k; ++i) combo += binom(squares[i] - 1, i + 1);
    std::uint64_t w = 0;  // lexicographic rank of the word among its permutations
    for (int i = 0; i < k; ++i) {
        const int t = type_index(word[i]);
        for (int u = 0; u < t; ++u) {
            if (cnt[u] == 0) continue;
            --cnt[u];
            w += multinomial(cnt);
            ++cnt[u];
        }
        --cnt[t];
    }
    return combo * words_ + w;
}

std::uint64_t Placement::rank_masks(std::uint32_t white, std::uint32_t black, std::uint32_t kings) const {
    if ((white & black) != 0 || (kings & ~(white | black)) != 0) return UINT64_MAX;
    int cnt[4] = {std::popcount(white & ~kings), std::popcount(white & kings), std::popcount(black & ~kings),
                  std::popcount(black & kings)};
    if (cnt[0] != m_.wm || cnt[1] != m_.wk || cnt[2] != m_.bm || cnt[3] != m_.bk) return UINT64_MAX;
    std::uint64_t combo = 0, w = 0;
    std::uint32_t occ = white | black;
    int i = 0;
    while (occ != 0) {
        const int b = std::countr_zero(occ);  // square b + 1
        occ &= occ - 1;
        combo += binom(b, i + 1);
        const std::uint32_t bit = std::uint32_t{1} << b;
        const int t = (white & bit) ? ((kings & bit) ? 1 : 0) : ((kings & bit) ? 3 : 2);
        for (int u = 0; u < t; ++u) {
            if (cnt[u] == 0) continue;
            --cnt[u];
            w += multinomial(cnt);
            ++cnt[u];
        }
        --cnt[t];
        ++i;
    }
    return combo * words_ + w;
}

void Placement::unrank_combo(std::uint64_t r, int* squares) const {
    int c = 31;
    for (int i = n_ - 1; i >= 0; --i) {
        while (binom(c, i + 1) > r) --c;
        squares[i] = c + 1;
        r -= binom(c, i + 1);
        --c;
    }
}

bool Placement::next_combo(int* squares, int n) {
    for (int i = 0; i < n; ++i) {
        const int limit = (i + 1 < n) ? squares[i + 1] : kSquares + 1;
        if (squares[i] + 1 < limit) {
            ++squares[i];
            for (int j = 0; j < i; ++j) squares[j] = j + 1;
            return true;
        }
    }
    return false;
}

// ------------------------------------------------------------ shared reader
namespace {

class SharedReader final : public cert::RawReader {
public:
    explicit SharedReader(const cert::RawReader& r) : r_(r) {}
    cert::DbIdentity identity() const override { return r_.identity(); }
    bool covers(const cert::Material& m, Player p) const override { return r_.covers(m, p); }
    cert::RawValue value(const Position& p) const override { return r_.value(p); }
    bool loss_certified(const Position& p) const override { return r_.loss_certified(p); }

private:
    const cert::RawReader& r_;
};

}  // namespace

std::unique_ptr<cert::RawReader> share_reader(const cert::RawReader& r) { return std::make_unique<SharedReader>(r); }

std::string executable_hash() {
    static const std::string id = [] {
        std::ifstream in("/proc/self/exe", std::ios::binary);
        if (!in) return std::string("sconosciuto");
        Sha256 h;
        std::vector<char> buf(1 << 16);
        while (in) {
            in.read(buf.data(), static_cast<std::streamsize>(buf.size()));
            h.update(buf.data(), static_cast<std::size_t>(in.gcount()));
        }
        return to_hex(h.finish());
    }();
    return id;
}

// ------------------------------------------------------------ slice scan
namespace {

// Classifications of the current slice from the arrays of phase 1, the rest
// directly with the checker's functions.
// Masks of a 13-byte key (CERTIFICATI 5.5.2): byte 0 = side (0 White, 1
// Black), then white, black, kings as big-endian 32-bit words, bit n-1 = square n.
struct KeyMasks {
    int side = 0;
    std::uint32_t white = 0, black = 0, kings = 0;
};
KeyMasks masks_of(const NodeKey& k) {
    if (k.size() != 13 || static_cast<unsigned char>(k[0]) > 1) throw ScanFailure("chiave non valida");
    auto u32 = [&](std::size_t at) {
        auto b = [&](std::size_t i) { return std::uint32_t{static_cast<unsigned char>(k[i])}; };
        return (b(at) << 24) | (b(at + 1) << 16) | (b(at + 2) << 8) | b(at + 3);
    };
    return KeyMasks{static_cast<unsigned char>(k[0]), u32(1), u32(5), u32(9)};
}

// Index of a key in the arrays of the current slice, or UINT64_MAX if it has
// another material.
std::uint64_t slice_index(const Placement& pl, const KeyMasks& km) { return pl.rank_masks(km.white, km.black, km.kings); }

class SliceClassifier final : public Classifier {
public:
    SliceClassifier(Instance& inst, const Placement& pl, const std::vector<std::uint8_t>* arr, std::size_t memo_limit)
        : pl_(pl), arr_(arr), direct_(inst, memo_limit) {}
    Cls get(const NodeKey& key) override {
        const KeyMasks km = masks_of(key);
        const std::uint64_t i = slice_index(pl_, km);
        if (i != UINT64_MAX) {
            if (i >= pl_.size()) throw ScanFailure("indice fuori limite");
            const std::uint8_t b = arr_[km.side][i];
            if (b == 0) throw ScanFailure("posizione non classificata nella fase 1");
            return decode(b);
        }
        return direct_.get(key);
    }
    Player side(const NodeKey& key) override { return masks_of(key).side == 0 ? Player::W : Player::B; }

private:
    const Placement& pl_;
    const std::vector<std::uint8_t>* arr_;
    DirectClassifier direct_;
};

// Solved non-leaf nodes: positions of the current slice in shared arrays
// (one byte per placement and side, written with relaxed atomics; two
// threads may solve the same node and then write the same exact byte), the
// others in a bounded per-thread hash memo.
class SliceMemo final : public SolvedMemo {
public:
    SliceMemo(const Placement& pl, std::vector<std::uint8_t>* arr, std::size_t limit) : pl_(pl), arr_(arr), hash_(limit) {}
    bool find(const NodeKey& key, std::uint8_t& b) override {
        const KeyMasks km = masks_of(key);
        const std::uint64_t i = slice_index(pl_, km);
        if (i == UINT64_MAX) return hash_.find(key, b);
        b = std::atomic_ref<std::uint8_t>(arr_[km.side][i]).load(std::memory_order_relaxed);
        return b != 0;
    }
    void put(const NodeKey& key, std::uint8_t b) override {
        const KeyMasks km = masks_of(key);
        const std::uint64_t i = slice_index(pl_, km);
        if (i == UINT64_MAX) return hash_.put(key, b);
        std::atomic_ref<std::uint8_t>(arr_[km.side][i]).store(b, std::memory_order_relaxed);
    }

private:
    const Placement& pl_;
    std::vector<std::uint8_t>* arr_;
    HashMemo hash_;
};

struct Sample {
    std::uint64_t order;  // idx * 2 + side
    std::string text;
};

void keep_sample(std::vector<Sample>& v, std::uint64_t order, std::string text, int limit) {
    if (static_cast<int>(v.size()) < limit) v.push_back(Sample{order, std::move(text)});
}

std::vector<std::string> merge_samples(std::vector<std::vector<Sample>>& per_thread, int limit) {
    std::vector<Sample> all;
    for (auto& v : per_thread) all.insert(all.end(), v.begin(), v.end());
    std::sort(all.begin(), all.end(), [](const Sample& a, const Sample& b) {
        return a.order != b.order ? a.order < b.order : a.text < b.text;
    });
    std::vector<std::string> out;
    for (const Sample& s : all) {
        if (static_cast<int>(out.size()) >= limit) break;
        out.push_back(s.text);
    }
    return out;
}

void add_stats(ExpansionStats& a, const ExpansionStats& b) {
    a.expansions += b.expansions;
    a.nodes += b.nodes;
    a.max_nodes = std::max(a.max_nodes, b.max_nodes);
    a.draw_nodes += b.draw_nodes;
    a.uncovered_nodes += b.uncovered_nodes;
}

}  // namespace

SliceResult scan_slice(const Material& m, const cert::RawReader& reader, const SliceOptions& opt,
                       std::ostream* progress) {
    if (opt.engine == Engine::Veloce) return fast::scan_slice_fast(m, reader, opt, progress);  // scan_fast.cpp
    SliceResult res;
    res.material = m;
    res.threads = std::max(1, opt.threads);
    const auto t0 = std::chrono::steady_clock::now();
    std::mutex mu;  // protects res during merges and `failure`
    std::atomic<bool> abort{false};
    auto set_failure = [&](const std::string& why) {
        std::lock_guard<std::mutex> lock(mu);
        if (res.failure.empty()) res.failure = why;
        abort = true;
    };

    std::unique_ptr<Placement> pl;
    try {
        pl = std::make_unique<Placement>(m);
    } catch (const std::exception& e) {
        res.failure = e.what();
        return res;
    }
    res.placements = pl->size();
    // Expected sizes: the database slice of the normalised material (egdb_raw
    // formula, FORMATO_EGDB 4.3), for each side to move.
    for (int s = 0; s < 2; ++s) {
        const egdb_raw::Material em{m.bm, m.bk, m.wm, m.wk};
        egdb_raw::Color c = s == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black, out_c;
        const egdb_raw::Material nm = egdb_raw::format::normalized_material(em, c, &out_c);
        res.expected[s] = egdb_raw::format::slice_size(nm);
    }

    std::vector<std::uint8_t> arr[2];
    try {
        arr[0].assign(pl->size(), 0);
        arr[1].assign(pl->size(), 0);
    } catch (const std::bad_alloc&) {
        res.failure = "memoria insufficiente per le tabelle della fetta";
        return res;
    }

    const int T = res.threads;
    const std::uint64_t combos = pl->combos();
    const std::uint64_t chunk = std::max<std::uint64_t>(1, std::min<std::uint64_t>(4096, combos / (static_cast<std::uint64_t>(T) * 64) + 1));
    const int n = m.pieces();

    // Iterates the combos [c0, c1) and every word; calls f(idx, position with White to move).
    auto for_range = [&](std::uint64_t c0, std::uint64_t c1, auto&& f) {
        int sq[32];
        pl->unrank_combo(c0, sq);
        std::vector<Piece> word;
        for (std::uint64_t c = c0; c < c1; ++c) {
            word = pl->first_word();
            std::uint64_t w = 0;
            do {
                Position p;
                for (int i = 0; i < n; ++i) p.board[static_cast<std::size_t>(sq[i] - 1)] = word[static_cast<std::size_t>(i)];
                f(c * pl->words() + w, p);
                ++w;
            } while (std::next_permutation(word.begin(), word.end()));
            if (w != pl->words()) throw ScanFailure("numero di parole errato");
            if (c + 1 < c1 && !Placement::next_combo(sq, n)) throw ScanFailure("fine delle combinazioni anticipata");
        }
    };

    // ---------------- phase 1: classify every position of the slice
    {
        std::atomic<std::uint64_t> next{0};
        std::vector<std::vector<Sample>> samples_r4(static_cast<std::size_t>(T));
        auto worker = [&](int tid) {
            try {
                auto inst = cert::make_dama_instance(share_reader(reader));
                std::unique_ptr<Instance> alt;
                if (opt.alt_r4) alt = make_alt_r4_instance(share_reader(reader));
                std::vector<NodeKey> succ, succ_alt;
                SliceResult loc;
                while (!abort) {
                    const std::uint64_t c0 = next.fetch_add(chunk);
                    if (c0 >= combos) break;
                    const std::uint64_t c1 = std::min(combos, c0 + chunk);
                    for_range(c0, c1, [&](std::uint64_t idx, Position p) {
                        for (int s = 0; s < 2; ++s) {
                            p.to_move = s == 0 ? Side::White : Side::Black;
                            if (!validate(p)) {
                                if (s == 0) ++loc.invalid_placements;
                                continue;
                            }
                            ++loc.positions[s];
                            if (pl->rank(p) != idx) ++loc.rank_errors;
                            const NodeKey key = cert::encode_key(p);
                            if (slice_index(*pl, masks_of(key)) != idx) ++loc.rank_errors;
                            const Cls c = classify(*inst, key, succ);
                            arr[s][idx] = encode(c);
                            if (c.kind == Kind::SenzaMosse) ++loc.no_moves[s];
                            if (c.kind == Kind::Foglia) {
                                ++loc.leaves[s];
                                ++loc.values[s][static_cast<int>(c.value)];
                            }
                            if (c.kind == Kind::NonFoglia) ++loc.excluded[s][static_cast<int>(c.reason)];
                            if (alt && c.kind == Kind::NonFoglia && c.reason == Reason::PresaAlTratto) {
                                alt->successors(key, succ_alt);
                                if (succ_alt != succ) {
                                    ++loc.r4_differs;
                                    keep_sample(samples_r4[static_cast<std::size_t>(tid)], idx * 2 + static_cast<std::uint64_t>(s),
                                                to_fen(p), opt.samples);
                                }
                            }
                        }
                    });
                }
                std::lock_guard<std::mutex> lock(mu);
                res.invalid_placements += loc.invalid_placements;
                res.rank_errors += loc.rank_errors;
                res.r4_differs += loc.r4_differs;
                for (int s = 0; s < 2; ++s) {
                    res.positions[s] += loc.positions[s];
                    res.no_moves[s] += loc.no_moves[s];
                    res.leaves[s] += loc.leaves[s];
                    for (int r = 0; r < kReasons; ++r) res.excluded[s][r] += loc.excluded[s][r];
                    for (int v = 0; v < 3; ++v) res.values[s][v] += loc.values[s][v];
                }
            } catch (const ScanFailure& e) {
                set_failure(e.what());
            } catch (const cert::Violation& v) {
                set_failure("violazione interna " + v.code + " " + v.detail);
            } catch (const std::exception& e) {
                set_failure(std::string("eccezione: ") + e.what());
            }
        };
        std::vector<std::thread> th;
        for (int t = 0; t < T; ++t) th.emplace_back(worker, t);
        for (auto& t : th) t.join();
        res.sample_r4 = merge_samples(samples_r4, opt.samples);
    }
    if (progress) {
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        *progress << "  fetta " << m.name() << ": fase 1 conclusa in " << s << " s\n" << std::flush;
    }
    if (!res.failure.empty()) return res;
    if (res.rank_errors != 0) {
        res.failure = "indice proprio incoerente con l'enumerazione";
        return res;
    }
    if (res.positions[0] != res.expected[0] || res.positions[1] != res.expected[1]) {
        res.failure = "conteggio delle posizioni diverso dalla dimensione della fetta del database";
        return res;
    }

    // ---------------- phase 2: per-position checks on every valid leaf
    std::vector<std::uint8_t> solved[2], solved_alt[2];
    try {
        for (int s = 0; s < 2; ++s) {
            solved[s].assign(pl->size(), 0);
            if (opt.alt_r4) solved_alt[s].assign(pl->size(), 0);
        }
    } catch (const std::bad_alloc&) {
        res.failure = "memoria insufficiente per le tabelle dei nodi risolti";
        return res;
    }
    {
        std::atomic<std::uint64_t> next{0};
        std::vector<std::vector<Sample>> sv(static_cast<std::size_t>(T)), sm(static_cast<std::size_t>(T)),
            sa(static_cast<std::size_t>(T));
        auto worker = [&](int tid) {
            try {
                auto inst = cert::make_dama_instance(share_reader(reader));
                std::unique_ptr<Instance> alt;
                if (opt.alt_r4) alt = make_alt_r4_instance(share_reader(reader));
                SliceClassifier cls(*inst, *pl, arr, opt.memo_limit);
                SliceMemo memo(*pl, solved, opt.memo_limit), memo_alt(*pl, solved_alt, opt.memo_limit);
                Expander exp(*inst, cls, memo, opt.max_expansion);
                std::unique_ptr<Expander> exp_alt;
                if (alt) exp_alt = std::make_unique<Expander>(*alt, cls, memo_alt, opt.max_expansion);
                std::vector<NodeKey> succ;
                SliceResult loc;
                while (!abort) {
                    const std::uint64_t c0 = next.fetch_add(chunk);
                    if (c0 >= combos) break;
                    const std::uint64_t c1 = std::min(combos, c0 + chunk);
                    for_range(c0, c1, [&](std::uint64_t idx, Position p) {
                        for (int s = 0; s < 2; ++s) {
                            const Cls c = decode(arr[s][idx]);
                            if (c.kind != Kind::Foglia) continue;
                            p.to_move = s == 0 ? Side::White : Side::Black;
                            const NodeKey key = cert::encode_key(p);
                            const std::uint64_t order = idx * 2 + static_cast<std::uint64_t>(s);
                            const LeafCheck r = check_leaf(*inst, cls, exp, key, c.value, succ);
                            for (int x = 0; x < 2; ++x) {
                                if (r.label_nl[x]) ++loc.label_nl[x];
                                if (r.violation[x]) {
                                    ++loc.violations[x];
                                    keep_sample(sv[static_cast<std::size_t>(tid)], order,
                                                std::string(x == 0 ? "W " : "B ") + to_fen(p) + " " + value_char(c.value),
                                                opt.samples);
                                }
                            }
                            if (r.mismatch) {
                                ++loc.mismatches;
                                keep_sample(sm[static_cast<std::size_t>(tid)], order,
                                            to_fen(p) + " " + value_char(c.value) + " " + value_char(r.recomputed), opt.samples);
                            }
                            if (alt) {
                                const LeafCheck ra = check_leaf(*alt, cls, *exp_alt, key, c.value, succ);
                                for (int x = 0; x < 2; ++x) {
                                    if (ra.violation[x]) ++loc.violations_alt[x];
                                }
                                if (ra.mismatch) {
                                    ++loc.mismatches_alt;
                                    keep_sample(sa[static_cast<std::size_t>(tid)], order,
                                                to_fen(p) + " " + value_char(c.value) + " " + value_char(ra.recomputed),
                                                opt.samples);
                                }
                            }
                        }
                    });
                }
                std::lock_guard<std::mutex> lock(mu);
                for (int x = 0; x < 2; ++x) {
                    res.label_nl[x] += loc.label_nl[x];
                    res.violations[x] += loc.violations[x];
                    res.violations_alt[x] += loc.violations_alt[x];
                }
                res.mismatches += loc.mismatches;
                res.mismatches_alt += loc.mismatches_alt;
                add_stats(res.exp, exp.stats());
                if (exp_alt) add_stats(res.exp_alt, exp_alt->stats());
            } catch (const ScanFailure& e) {
                set_failure(e.what());
            } catch (const cert::Violation& v) {
                set_failure("violazione interna " + v.code + " " + v.detail);
            } catch (const std::exception& e) {
                set_failure(std::string("eccezione: ") + e.what());
            }
        };
        std::vector<std::thread> th;
        for (int t = 0; t < T; ++t) th.emplace_back(worker, t);
        for (auto& t : th) t.join();
        res.sample_violations = merge_samples(sv, opt.samples);
        res.sample_mismatches = merge_samples(sm, opt.samples);
        res.sample_mismatches_alt = merge_samples(sa, opt.samples);
    }
    res.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (progress) *progress << "  fetta " << m.name() << ": fase 2 conclusa, totale " << res.seconds << " s\n" << std::flush;
    if (res.failure.empty()) res.complete = true;
    return res;
}

// ------------------------------------------------------------ reports
std::string format_report(const SliceResult& r, const ReportIdentity& id) {
    std::ostringstream o;
    auto wb = [&](const char* name, const std::uint64_t v[2]) { o << name << " W " << v[0] << " B " << v[1] << '\n'; };
    const Material& m = r.material;
    o << "SCANSIONE-FETTA 1\n";
    o << "strumento " << id.tool << '\n';
    o << "eseguibile " << id.executable << '\n';
    o << "regole " << id.rules << '\n';
    o << "database " << id.db << '\n';
    o << "database_ridotto " << m.pieces() << ' ' << id.db_restricted << '\n';
    o << "fetta " << m.name() << " pezzi " << m.pieces() << '\n';
    o << "stato " << (r.complete ? "COMPLETA" : "FALLITA " + r.failure) << '\n';
    o << "thread " << r.threads << '\n';
    o << "secondi " << static_cast<std::uint64_t>(r.seconds + 0.5) << '\n';
    o << "collocazioni " << r.placements << '\n';
    o << "collocazioni_non_valide " << r.invalid_placements << '\n';
    wb("posizioni", r.positions);
    wb("attese", r.expected);
    o << "conteggio " << (r.positions[0] == r.expected[0] && r.positions[1] == r.expected[1] ? "OK" : "ERRATO") << '\n';
    o << "errori_indice " << r.rank_errors << '\n';
    wb("senza_mosse", r.no_moves);
    wb("foglie", r.leaves);
    for (int k = 1; k < kReasons; ++k) {
        const std::uint64_t v[2] = {r.excluded[0][k], r.excluded[1][k]};
        wb((std::string("escluse_") + reason_name(static_cast<Reason>(k))).c_str(), v);
    }
    for (int s = 0; s < 2; ++s) {
        o << "valori_" << (s == 0 ? 'W' : 'B') << " V " << r.values[s][0] << " P " << r.values[s][1] << " S "
          << r.values[s][2] << '\n';
    }
    wb("etichette_non_perde", r.label_nl);
    wb("violazioni", r.violations);
    o << "discordanze_normativa " << r.mismatches << '\n';
    o << "discordanze_alternativa " << r.mismatches_alt << '\n';
    wb("violazioni_alternativa", r.violations_alt);
    o << "mosse_diverse_r4 " << r.r4_differs << '\n';
    auto es = [&](const char* name, const ExpansionStats& e) {
        o << name << " grafi " << e.expansions << " nodi " << e.nodes << " max " << e.max_nodes << " patte "
          << e.draw_nodes << " non_coperti " << e.uncovered_nodes << '\n';
    };
    es("espansioni_normativa", r.exp);
    es("espansioni_alternativa", r.exp_alt);
    for (const auto& s : r.sample_violations) o << "violazione " << s << '\n';
    for (const auto& s : r.sample_mismatches) o << "discordanza normativa " << s << '\n';
    for (const auto& s : r.sample_mismatches_alt) o << "discordanza alternativa " << s << '\n';
    for (const auto& s : r.sample_r4) o << "r4_diversa " << s << '\n';
    if (!r.origin.empty()) o << "origine " << r.origin << '\n';  // SCANSIONE 1.7: only in derived reports
    const std::string body = o.str();
    return body + "impronta " + to_hex(sha256(body)) + '\n';
}

bool parse_report(const std::string& text, ParsedReport& out, std::string& why) {
    out = ParsedReport{};
    const std::size_t k = text.rfind("impronta ");
    if (k == std::string::npos || (k > 0 && text[k - 1] != '\n')) {
        why = "manca la riga impronta";
        return false;
    }
    const std::string body = text.substr(0, k);
    std::string tail = text.substr(k + 9);
    while (!tail.empty() && (tail.back() == '\n' || tail.back() == '\r')) tail.pop_back();
    if (tail != to_hex(sha256(body))) {
        why = "impronta errata";
        return false;
    }
    std::istringstream in(body);
    std::string line;
    bool first = true;
    while (std::getline(in, line)) {
        if (first) {
            if (line != "SCANSIONE-FETTA 1") {
                why = "intestazione sconosciuta";
                return false;
            }
            first = false;
            continue;
        }
        out.lines.push_back(line);
        const std::size_t sp = line.find(' ');
        const std::string key = line.substr(0, sp);
        const std::string rest = sp == std::string::npos ? "" : line.substr(sp + 1);
        if (!out.fields.count(key)) out.fields[key] = rest;
    }
    if (first) {
        why = "vuoto";
        return false;
    }
    return true;
}

}  // namespace dv::scan
