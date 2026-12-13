// NOT TRUSTED. Diagnostic tool for docs/PERFT_COMPARISON_GILBERT.md.
//
// Perft of Italian draughts under rule variants and counting conventions,
// to explain the difference between this project's perft and Ed Gilbert's
// (Kingsrow Italian) at depth 12-13. Nothing in the trusted base depends on
// this file; it does not modify any generator of core/, verify/ or ref/.
//
// Counting conventions (computed together in one traversal):
//   P  the project's convention (MOVE_GENERATOR_CLI.md 2, REGOLE.md 5.5): the
//      moves of a position are its DISTINCT RESULTING POSITIONS; perft =
//      number of paths in that graph.
//   S  every LEGAL CAPTURE SEQUENCE is a distinct move. Two sequences are the
//      same iff they have the same origin and the same landing squares in the
//      same order (with short jumps the landing squares determine the captured
//      squares, so this is also "same origin, same ordered captured squares").
//      perft = number of paths where each capture edge is one sequence, i.e.
//      S(p, d) = sum over legal sequences s of S(apply(s), d - 1).
//   T  distinct (origin, destination, set of captured squares) triples.
//      In Italian draughts the triple determines the resulting position and
//      vice versa, so T = P; the tool counts T at the last ply and checks it.
//
// Rule variants (one rule changed at a time; N = docs/REGOLE.md):
//   N        normative REGOLE.md 4-5
//   A        R4 compares only the index of the FIRST captured king (5.3, 9.1)
//   noR4     key (N, Q, D) only
//   noR3R4   key (N, Q) only
//   noR2     key (N, D, V) (R2 "capture with the king" dropped)
//   orig     origin square NOT free during a capture (9.2)
//   promo    a man reaching the promotion row during a capture continues
//            capturing as a king (4.4 / FID 1.1.6.5 dropped)
//   menK     men may capture kings (4.1 / FID 1.1.5.3 b dropped)
//
// Commands:
//   perft_varianti check <plies> <random_games>
//       cross-checks this generator (variant N, and A against an independent
//       filter written on dv::CaptureSequence) with verify/ on every distinct
//       position up to <plies> and on positions of random games.
//   perft_varianti perft <variant> <depth> [threads=4] [split_ply=5]
//       prints "<variant> <depth> P=<n> S=<n>".
//   perft_varianti diff <variant> <conv P|S> <max_ply>
//       for each ply L <= max_ply: number of distinct positions reachable at
//       ply L (under N) whose move list under (conv, variant) differs from
//       the move list under (P, N), and number of paths to them; prints a
//       shortest example with both move lists.
#include "dama_verify/rules.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <set>
#include <string>
#include <thread>
#include <unordered_set>
#include <vector>

namespace {

// ------------------------------------------------------------------ board
// Squares 0..31 (= REGOLE square n - 1). Directions 0 SS, 1 SD, 2 GS, 3 GD.
int NB[32][4];

void init_board() {
    for (int s = 0; s < 32; ++s) {
        const int r = s / 4;
        const int c = 2 * (s % 4) + (r % 2);
        const int dr[4] = {-1, -1, 1, 1};
        const int dc[4] = {-1, 1, -1, 1};
        for (int d = 0; d < 4; ++d) {
            const int rr = r + dr[d], cc = c + dc[d];
            NB[s][d] = (rr < 0 || rr > 7 || cc < 0 || cc > 7) ? -1 : 4 * rr + cc / 2;
        }
    }
    // Cross-check with the literal table of verify/ (REGOLE.md 2.3).
    const dv::Dir dirs[4] = {dv::Dir::UpLeft, dv::Dir::UpRight, dv::Dir::DownLeft, dv::Dir::DownRight};
    for (int s = 0; s < 32; ++s)
        for (int d = 0; d < 4; ++d)
            if (dv::neighbour(s + 1, dirs[d]) != NB[s][d] + 1) {
                std::fprintf(stderr, "neighbour table mismatch\n");
                std::exit(3);
            }
}

struct Pos {
    std::uint32_t w = 0, b = 0, k = 0;  // white, black, kings
    std::uint32_t stm = 0;              // 0 White, 1 Black
    bool operator==(const Pos&) const = default;
    bool operator<(const Pos& o) const {
        if (w != o.w) return w < o.w;
        if (b != o.b) return b < o.b;
        if (k != o.k) return k < o.k;
        return stm < o.stm;
    }
};

struct PosHash {
    std::size_t operator()(const Pos& p) const {
        std::uint64_t h = (std::uint64_t(p.w) << 32 | p.b) * 0x9E3779B97F4A7C15ULL;
        h ^= (std::uint64_t(p.k) << 1 | p.stm) + 0x632BE59BD9B4E019ULL + (h << 6) + (h >> 2);
        h ^= h >> 31;
        h *= 0xBF58476D1CE4E5B9ULL;
        h ^= h >> 29;
        return static_cast<std::size_t>(h);
    }
};

inline std::uint32_t bit(int s) { return 1u << s; }
inline bool promo_sq(int side, int s) { return side == 0 ? s < 4 : s >= 28; }

Pos initial() {
    Pos p;
    p.b = 0xFFFu;
    p.w = 0xFFFu << 20;
    return p;
}

Pos from_dv(const dv::Position& q) {
    Pos p;
    for (int s = 0; s < 32; ++s) {
        switch (q.board[static_cast<std::size_t>(s)]) {
            case dv::Piece::WhiteMan: p.w |= bit(s); break;
            case dv::Piece::WhiteKing: p.w |= bit(s); p.k |= bit(s); break;
            case dv::Piece::BlackMan: p.b |= bit(s); break;
            case dv::Piece::BlackKing: p.b |= bit(s); p.k |= bit(s); break;
            default: break;
        }
    }
    p.stm = q.to_move == dv::Side::White ? 0 : 1;
    return p;
}

dv::Position to_dv(const Pos& p) {
    dv::Position q;
    for (int s = 0; s < 32; ++s) {
        dv::Piece x = dv::Piece::Empty;
        if (p.w & bit(s)) x = (p.k & bit(s)) ? dv::Piece::WhiteKing : dv::Piece::WhiteMan;
        if (p.b & bit(s)) x = (p.k & bit(s)) ? dv::Piece::BlackKing : dv::Piece::BlackMan;
        q.board[static_cast<std::size_t>(s)] = x;
    }
    q.to_move = p.stm == 0 ? dv::Side::White : dv::Side::Black;
    return q;
}

std::string fen(const Pos& p) { return dv::to_fen(to_dv(p)); }

// ------------------------------------------------------------------ rules
enum class R4 { Lex, First, None };
struct Rules {
    std::string name = "N";
    bool r2 = true, r3 = true;
    R4 r4 = R4::Lex;
    bool origin_free = true;
    bool man_stops_on_promotion = true;
    bool men_take_kings = false;
};

bool parse_rules(const std::string& s, Rules& r) {
    r = Rules{};
    r.name = s;
    if (s == "N") return true;
    if (s == "A") { r.r4 = R4::First; return true; }
    if (s == "noR4") { r.r4 = R4::None; return true; }
    if (s == "noR3R4") { r.r3 = false; r.r4 = R4::None; return true; }
    if (s == "noR2") { r.r2 = false; return true; }
    if (s == "orig") { r.origin_free = false; return true; }
    if (s == "promo") { r.man_stops_on_promotion = false; return true; }
    if (s == "menK") { r.men_take_kings = true; return true; }
    return false;
}

struct Seq {
    std::int8_t origin = 0;
    bool mover_king = false;  // Q: the capturing piece was a king at the start
    bool becomes_king = false;
    std::int8_t len = 0;
    std::uint32_t vmask = 0;  // bit i set: the i-th captured piece is a king
    std::uint32_t capset = 0;
    std::array<std::int8_t, 16> land{};
    std::array<std::int8_t, 16> cap{};
    int D() const { return __builtin_popcount(vmask); }
    int first_king() const { return vmask ? __builtin_ctz(vmask) : 99; }
    std::string notation() const {
        std::string s = std::to_string(origin + 1);
        for (int i = 0; i < len; ++i) s += "x" + std::to_string(land[static_cast<std::size_t>(i)] + 1);
        return s;
    }
    std::string key() const {
        std::string v;
        for (int i = 0; i < len; ++i) v += (vmask >> i & 1) ? '1' : '0';
        return "(N=" + std::to_string(len) + ", Q=" + std::to_string(mover_king ? 1 : 0) +
               ", D=" + std::to_string(D()) + ", V=" + v + ")";
    }
};

// Returns >0 if s beats t, <0 if t beats s, 0 if equal keys (under rules).
int cmp(const Rules& R, const Seq& s, const Seq& t) {
    if (s.len != t.len) return s.len > t.len ? 1 : -1;  // R1
    if (R.r2 && s.mover_king != t.mover_king) return s.mover_king ? 1 : -1;  // R2
    if (R.r3 && s.D() != t.D()) return s.D() > t.D() ? 1 : -1;  // R3
    if (R.r4 == R4::Lex) {
        for (int i = 0; i < s.len; ++i) {
            const int a = s.vmask >> i & 1, b = t.vmask >> i & 1;
            if (a != b) return a > b ? 1 : -1;
        }
    } else if (R.r4 == R4::First) {
        if (s.D() > 0 && s.first_king() != t.first_king()) return s.first_king() < t.first_king() ? 1 : -1;
    }
    return 0;
}

class Gen {
public:
    explicit Gen(const Rules& r) : R(r) {}

    // All complete capture sequences (set C) of the side to move.
    void captures(const Pos& p, std::vector<Seq>& out) {
        out.clear();
        out_ = &out;
        p_ = &p;
        const std::uint32_t own = p.stm ? p.b : p.w;
        for (std::uint32_t m = own; m; m &= m - 1) {
            const int o = __builtin_ctz(m);
            cur_ = Seq{};
            cur_.origin = static_cast<std::int8_t>(o);
            cur_.mover_king = (p.k & bit(o)) != 0;
            occ_ = p.w | p.b;
            if (R.origin_free) occ_ &= ~bit(o);
            extend(o, cur_.mover_king);
        }
    }

    // Legal sequences (maximal key).
    void legal(const Pos& p, std::vector<Seq>& out) {
        captures(p, out);
        if (out.empty()) return;
        std::size_t best = 0;
        for (std::size_t i = 1; i < out.size(); ++i)
            if (cmp(R, out[i], out[best]) > 0) best = i;
        const Seq top = out[best];
        std::erase_if(out, [&](const Seq& s) { return cmp(R, top, s) > 0; });
    }

    static Pos apply(const Pos& p, const Seq& s) {
        Pos q = p;
        const int end = s.land[static_cast<std::size_t>(s.len - 1)];
        std::uint32_t& own = p.stm ? q.b : q.w;
        std::uint32_t& opp = p.stm ? q.w : q.b;
        own &= ~bit(s.origin);
        q.k &= ~bit(s.origin);
        opp &= ~s.capset;
        q.k &= ~s.capset;
        own |= bit(end);
        if (s.mover_king || s.becomes_king || promo_sq(static_cast<int>(p.stm), end)) q.k |= bit(end);
        q.stm ^= 1;
        return q;
    }

    static void quiet(const Pos& p, std::vector<Pos>& out) {
        const std::uint32_t own = p.stm ? p.b : p.w;
        const std::uint32_t occ = p.w | p.b;
        for (std::uint32_t m = own; m; m &= m - 1) {
            const int f = __builtin_ctz(m);
            const bool king = (p.k & bit(f)) != 0;
            for (int d = 0; d < 4; ++d) {
                if (!king && (p.stm == 0 ? d >= 2 : d < 2)) continue;
                const int t = NB[f][d];
                if (t < 0 || (occ & bit(t))) continue;
                Pos q = p;
                std::uint32_t& o = p.stm ? q.b : q.w;
                o = (o & ~bit(f)) | bit(t);
                q.k &= ~bit(f);
                if (king || promo_sq(static_cast<int>(p.stm), t)) q.k |= bit(t);
                q.stm ^= 1;
                out.push_back(q);
            }
        }
    }

    // Children: distinct positions with multiplicity = number of legal
    // sequences producing them (1 for quiet moves). Returns number of
    // distinct (origin, destination, capset) triples in *triples.
    void children(const Pos& p, std::vector<std::pair<Pos, std::uint32_t>>& out, int* triples = nullptr) {
        out.clear();
        legal(p, seqs_);
        if (seqs_.empty()) {
            qbuf_.clear();
            quiet(p, qbuf_);
            for (const Pos& q : qbuf_) out.push_back({q, 1});
            if (triples) *triples = static_cast<int>(out.size());
            return;
        }
        for (const Seq& s : seqs_) {
            const Pos q = apply(p, s);
            bool found = false;
            for (auto& e : out)
                if (e.first == q) { ++e.second; found = true; break; }
            if (!found) out.push_back({q, 1});
        }
        if (triples) {
            std::vector<std::tuple<int, int, std::uint32_t>> tr;
            for (const Seq& s : seqs_) tr.emplace_back(s.origin, s.land[static_cast<std::size_t>(s.len - 1)], s.capset);
            std::sort(tr.begin(), tr.end());
            *triples = static_cast<int>(std::unique(tr.begin(), tr.end()) - tr.begin());
        }
    }

    const std::vector<Seq>& last_seqs() const { return seqs_; }
    const Rules R;

private:
    void extend(int at, bool king_now) {
        const int side = static_cast<int>(p_->stm);
        if (!cur_.mover_king && !king_now && cur_.len > 0 && promo_sq(side, at)) {
            if (R.man_stops_on_promotion) {
                out_->push_back(cur_);
                return;
            }
            king_now = true;  // variant "promo": continues as a king
            cur_.becomes_king = true;
        }
        const std::uint32_t opp = side ? p_->w : p_->b;
        bool jumped = false;
        for (int d = 0; d < 4; ++d) {
            if (!king_now && (side == 0 ? d >= 2 : d < 2)) continue;
            const int over = NB[at][d];
            if (over < 0) continue;
            const int to = NB[over][d];
            if (to < 0) continue;
            if (!(opp & bit(over))) continue;
            if (cur_.capset & bit(over)) continue;
            const bool victim_king = (p_->k & bit(over)) != 0;
            if (!king_now && victim_king && !R.men_take_kings) continue;
            if (occ_ & bit(to)) continue;
            jumped = true;
            const Seq saved = cur_;
            const auto i = static_cast<std::size_t>(cur_.len);
            cur_.land[i] = static_cast<std::int8_t>(to);
            cur_.cap[i] = static_cast<std::int8_t>(over);
            if (victim_king) cur_.vmask |= 1u << i;
            cur_.capset |= bit(over);
            cur_.len++;
            extend(to, king_now);
            cur_ = saved;
        }
        if (!jumped && cur_.len > 0) out_->push_back(cur_);
    }

    const Pos* p_ = nullptr;
    std::vector<Seq>* out_ = nullptr;
    Seq cur_;
    std::uint32_t occ_ = 0;
    std::vector<Seq> seqs_;
    std::vector<Pos> qbuf_;
};

// ------------------------------------------------------------------ check
bool beats_first_dv(const dv::CaptureSequence& s, const dv::CaptureSequence& t) {
    auto fk = [](const dv::CaptureSequence& x) {
        for (int i = 0; i < x.length; ++i)
            if (x.V(i)) return i;
        return 99;
    };
    if (s.N() != t.N()) return s.N() > t.N();
    if (s.Q() != t.Q()) return s.Q() > t.Q();
    if (s.D() != t.D()) return s.D() > t.D();
    if (s.D() == 0) return false;
    return fk(s) < fk(t);
}

// Compares the legal sequences and successors of variant N and A with verify/.
bool check_position(const Pos& p, Gen& gN, Gen& gA, std::uint64_t& seqs_checked) {
    const dv::Position q = to_dv(p);
    std::vector<dv::CaptureSequence> all;
    dv::complete_capture_sequences(q, all);
    std::vector<dv::CaptureSequence> legN = all;
    dv::keep_legal(legN);
    std::vector<dv::CaptureSequence> legA;
    for (const auto& s : all) {
        bool beaten = false;
        for (const auto& t : all)
            if (beats_first_dv(t, s)) { beaten = true; break; }
        if (!beaten) legA.push_back(s);
    }
    for (int v = 0; v < 2; ++v) {
        Gen& g = v ? gA : gN;
        const auto& ref = v ? legA : legN;
        std::vector<Seq> mine;
        g.legal(p, mine);
        std::multiset<std::string> a, b;
        for (const auto& s : mine) a.insert(s.notation());
        for (const auto& s : ref) b.insert(s.notation());
        seqs_checked += a.size();
        if (a != b) {
            std::printf("MISMATCH (%s) sequences at %s\n", v ? "A" : "N", fen(p).c_str());
            return false;
        }
        // positions
        std::vector<std::pair<Pos, std::uint32_t>> ch;
        g.children(p, ch);
        std::set<Pos> sa, sb;
        for (auto& e : ch) sa.insert(e.first);
        if (v == 0) {
            for (const auto& x : dv::successors(q)) sb.insert(from_dv(x));
        } else {
            if (ref.empty()) {
                for (const auto& x : dv::successors(q)) sb.insert(from_dv(x));
            } else {
                for (const auto& s : ref) sb.insert(from_dv(dv::apply_capture(q, s)));
            }
        }
        if (sa != sb) {
            std::printf("MISMATCH (%s) successors at %s\n", v ? "A" : "N", fen(p).c_str());
            return false;
        }
    }
    return true;
}

int cmd_check(int plies, int games) {
    Rules rn, ra;
    parse_rules("N", rn);
    parse_rules("A", ra);
    Gen gN(rn), gA(ra);
    std::uint64_t npos = 0, nseq = 0;
    std::vector<Pos> layer{initial()};
    std::vector<std::pair<Pos, std::uint32_t>> ch;
    for (int ply = 0; ply <= plies; ++ply) {
        std::vector<Pos> next;
        for (const Pos& p : layer) {
            ++npos;
            if (!check_position(p, gN, gA, nseq)) return 1;
            if (ply < plies) {
                gN.children(p, ch);
                for (auto& e : ch) next.push_back(e.first);
            }
        }
        std::sort(next.begin(), next.end());
        next.erase(std::unique(next.begin(), next.end()), next.end());
        layer.swap(next);
    }
    std::mt19937_64 rng(12345);
    std::uint64_t kings_seen = 0;
    for (int g = 0; g < games; ++g) {
        Pos p = initial();
        for (int ply = 0; ply < 300; ++ply) {
            ++npos;
            if (p.k) ++kings_seen;
            if (!check_position(p, gN, gA, nseq)) return 1;
            gN.children(p, ch);
            if (ch.empty()) break;
            p = ch[rng() % ch.size()].first;
        }
    }
    std::printf("check OK: %llu positions (%llu with kings), %llu legal sequences compared (N and A)\n",
                (unsigned long long)npos, (unsigned long long)kings_seen, (unsigned long long)nseq);
    return 0;
}

// ------------------------------------------------------------------ perft
struct TTEntry {
    std::uint32_t w, b, k;
    std::uint8_t stm, depth, pad1, pad2;
    std::uint64_t P, S;
};
static_assert(sizeof(TTEntry) == 32);

class TT {
public:
    explicit TT(int log2) : mask_((std::size_t(1) << log2) - 1), tab_(std::size_t(1) << log2), locks_(1 << 16) {
        for (auto& e : tab_) e.depth = 0;
    }
    bool get(const Pos& p, int depth, std::uint64_t& P, std::uint64_t& S) {
        const std::size_t h = PosHash{}(p) ^ (std::size_t(depth) * 0x9E3779B97F4A7C15ULL);
        const std::size_t i = h & mask_;
        Lock l(locks_[i & 0xFFFF]);
        const TTEntry& e = tab_[i];
        if (e.depth == depth && e.w == p.w && e.b == p.b && e.k == p.k && e.stm == p.stm) {
            P = e.P;
            S = e.S;
            return true;
        }
        return false;
    }
    void put(const Pos& p, int depth, std::uint64_t P, std::uint64_t S) {
        const std::size_t h = PosHash{}(p) ^ (std::size_t(depth) * 0x9E3779B97F4A7C15ULL);
        const std::size_t i = h & mask_;
        Lock l(locks_[i & 0xFFFF]);
        TTEntry& e = tab_[i];
        e.w = p.w; e.b = p.b; e.k = p.k;
        e.stm = static_cast<std::uint8_t>(p.stm);
        e.depth = static_cast<std::uint8_t>(depth);
        e.P = P; e.S = S;
    }

private:
    struct Spin {
        std::atomic_flag f = ATOMIC_FLAG_INIT;
    };
    struct Lock {
        explicit Lock(Spin& s) : s_(s) { while (s_.f.test_and_set(std::memory_order_acquire)) {} }
        ~Lock() { s_.f.clear(std::memory_order_release); }
        Spin& s_;
    };
    std::size_t mask_;
    std::vector<TTEntry> tab_;
    std::vector<Spin> locks_;
};

struct Counts {
    std::uint64_t P = 0, S = 0, T = 0;
};

struct Worker {
    Gen g;
    TT* tt;
    std::vector<std::vector<std::pair<Pos, std::uint32_t>>> levels;
    Worker(const Rules& r, TT* t) : g(r), tt(t), levels(64) {}

    Counts rec(const Pos& p, int depth) {
        Counts c;
        if (depth == 0) { c.P = c.S = c.T = 1; return c; }
        auto& ch = levels[static_cast<std::size_t>(depth)];
        if (depth == 1) {
            int tr = 0;
            g.children(p, ch, &tr);
            c.P = ch.size();
            for (auto& e : ch) c.S += e.second;
            c.T = static_cast<std::uint64_t>(tr);
            return c;
        }
        if (tt->get(p, depth, c.P, c.S)) { c.T = c.P; return c; }
        g.children(p, ch);
        // ch = levels[depth]; deeper calls use levels[depth - 1] and below.
        for (auto& e : ch) {
            const Counts s = rec(e.first, depth - 1);
            c.P += s.P;
            c.T += s.T;
            c.S += static_cast<std::uint64_t>(e.second) * s.S;
        }
        tt->put(p, depth, c.P, c.S);
        if (c.T != c.P) { std::fprintf(stderr, "T != P at %s\n", fen(p).c_str()); std::exit(3); }
        return c;
    }
};

int cmd_perft(const Rules& R, int depth, int threads, int split) {
    if (split > depth - 1) split = std::max(0, depth - 1);
    // Frontier at ply `split` with path weights under P and S.
    Gen g(R);
    std::map<Pos, std::pair<std::uint64_t, std::uint64_t>> layer{{initial(), {1, 1}}};
    std::vector<std::pair<Pos, std::uint32_t>> ch;
    for (int ply = 0; ply < split; ++ply) {
        std::map<Pos, std::pair<std::uint64_t, std::uint64_t>> next;
        for (auto& [p, w] : layer) {
            g.children(p, ch);
            for (auto& e : ch) {
                auto& x = next[e.first];
                x.first += w.first;
                x.second += w.second * e.second;
            }
        }
        layer.swap(next);
    }
    std::vector<std::pair<Pos, std::pair<std::uint64_t, std::uint64_t>>> work(layer.begin(), layer.end());
    TT tt(depth >= 12 ? 25 : 22);
    std::atomic<std::size_t> next{0};
    std::mutex mu;
    Counts total;
    auto run = [&]() {
        Worker wk(R, &tt);
        Counts local;
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= work.size()) break;
            const Counts c = wk.rec(work[i].first, depth - split);
            local.P += work[i].second.first * c.P;
            local.T += work[i].second.first * c.T;
            local.S += work[i].second.second * c.S;
        }
        std::lock_guard<std::mutex> l(mu);
        total.P += local.P;
        total.S += local.S;
        total.T += local.T;
    };
    std::vector<std::thread> th;
    for (int t = 0; t < threads; ++t) th.emplace_back(run);
    for (auto& t : th) t.join();
    std::printf("%s %d P=%llu S=%llu T=%llu\n", R.name.c_str(), depth, (unsigned long long)total.P,
                (unsigned long long)total.S, (unsigned long long)total.T);
    std::fflush(stdout);
    return 0;
}

// ------------------------------------------------------------------ diff
// Move list of p under (conv, rules) as a sorted multiset of resulting positions.
// Under P: each distinct position once. Under S: one entry per legal sequence.
std::vector<Pos> move_list(Gen& g, const Pos& p, char conv) {
    std::vector<std::pair<Pos, std::uint32_t>> ch;
    g.children(p, ch);
    std::vector<Pos> v;
    for (auto& e : ch)
        for (std::uint32_t i = 0; i < (conv == 'S' ? e.second : 1u); ++i) v.push_back(e.first);
    std::sort(v.begin(), v.end());
    return v;
}

void print_moves(Gen& g, const Pos& p, const char* title) {
    std::vector<Seq> seqs;
    g.legal(p, seqs);
    std::printf("  %s:\n", title);
    if (seqs.empty()) {
        std::vector<Pos> q;
        Gen::quiet(p, q);
        std::printf("    (no captures) %zu quiet moves\n", q.size());
        return;
    }
    std::vector<std::string> lines;
    for (const Seq& s : seqs) lines.push_back(s.notation() + "  " + s.key() + "  -> " + fen(Gen::apply(p, s)));
    std::sort(lines.begin(), lines.end());
    for (auto& l : lines) std::printf("    %s\n", l.c_str());
    std::set<Pos> distinct;
    for (const Seq& s : seqs) distinct.insert(Gen::apply(p, s));
    std::printf("    %zu legal sequences, %zu distinct resulting positions\n", seqs.size(), distinct.size());
}

std::string move_text(const Pos& p, const Pos& q, Gen& g) {
    std::vector<Seq> seqs;
    g.legal(p, seqs);
    for (const Seq& s : seqs)
        if (Gen::apply(p, s) == q) return s.notation();
    const std::uint32_t a = p.stm ? p.b : p.w, b = q.stm == 1 ? q.w : q.b;
    (void)b;
    const std::uint32_t own_after = p.stm ? q.b : q.w;
    const int f = __builtin_ctz(a & ~own_after), t = __builtin_ctz(own_after & ~a);
    return std::to_string(f + 1) + "-" + std::to_string(t + 1);
}

struct DiffSearch {
    Gen gN, gX;
    char conv;
    TT tt{22};
    std::set<Pos> diffset;
    std::vector<std::vector<std::pair<Pos, std::uint32_t>>> levels{64};
    DiffSearch(const Rules& n, const Rules& x, char c) : gN(n), gX(x), conv(c) {}

    bool differs(const Pos& p) {
        return move_list(gN, p, 'P') != move_list(gX, p, conv);
    }
    // number of N-paths of length rem from p to positions that differ
    std::uint64_t rec(const Pos& p, int rem) {
        if (rem == 0) {
            if (differs(p)) { diffset.insert(p); return 1; }
            return 0;
        }
        std::uint64_t P, S;
        if (tt.get(p, rem, P, S)) return P;
        auto& ch = levels[static_cast<std::size_t>(rem)];
        gN.children(p, ch);
        std::uint64_t c = 0;
        for (auto& e : ch) c += rec(e.first, rem - 1);
        tt.put(p, rem, c, 0);
        return c;
    }
    bool find_path(const Pos& p, int rem, std::vector<Pos>& path, const Pos& target) {
        path.push_back(p);
        if (rem == 0) {
            if (p == target) return true;
            path.pop_back();
            return false;
        }
        std::vector<std::pair<Pos, std::uint32_t>> ch;
        gN.children(p, ch);
        for (auto& e : ch)
            if (find_path(e.first, rem - 1, path, target)) return true;
        path.pop_back();
        return false;
    }
};

int cmd_diff(const Rules& X, char conv, int maxply) {
    Rules N;
    parse_rules("N", N);
    bool printed = false;
    for (int L = 0; L <= maxply; ++L) {
        DiffSearch ds(N, X, conv);
        const std::uint64_t paths = ds.rec(initial(), L);
        std::size_t with_kings = 0;
        for (const Pos& p : ds.diffset)
            if (p.k) ++with_kings;
        // Positions where two legal N sequences give the same position: is the
        // duplicate always a king closing a loop on its own origin square?
        std::size_t dup = 0, dup_loop = 0;
        for (const Pos& p : ds.diffset) {
            std::vector<Seq> seqs;
            ds.gN.legal(p, seqs);
            bool has_dup = false, all_loops = true;
            for (std::size_t i = 0; i < seqs.size(); ++i)
                for (std::size_t j = i + 1; j < seqs.size(); ++j)
                    if (Gen::apply(p, seqs[i]) == Gen::apply(p, seqs[j])) {
                        has_dup = true;
                        for (const Seq* s : {&seqs[i], &seqs[j]})
                            if (!s->mover_king || s->land[static_cast<std::size_t>(s->len - 1)] != s->origin)
                                all_loops = false;
                    }
            if (has_dup) { ++dup; if (all_loops) ++dup_loop; }
        }
        std::printf("ply %d: %zu distinct positions differ (%zu with a king on the board), %llu paths;"
                    " %zu with equivalent N sequences, %zu of them only king loops back to the origin\n", L,
                    ds.diffset.size(), with_kings, (unsigned long long)paths, dup, dup_loop);
        std::fflush(stdout);
        if (!printed && !ds.diffset.empty()) {
            printed = true;
            const Pos target = *ds.diffset.begin();
            std::vector<Pos> path;
            ds.find_path(initial(), L, path, target);
            std::string line;
            for (std::size_t i = 0; i + 1 < path.size(); ++i) line += move_text(path[i], path[i + 1], ds.gN) + " ";
            std::printf("EXAMPLE (shortest, ply %d)\n  moves: %s\n  FEN: %s\n", L, line.c_str(), fen(target).c_str());
            print_moves(ds.gN, target, "rules N (legal sequences; moves under P = distinct positions)");
            print_moves(ds.gX, target, ("rules " + X.name + " (legal sequences)").c_str());
            std::fflush(stdout);
        }
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    init_board();
    const std::string cmd = argc > 1 ? argv[1] : "";
    if (cmd == "check" && argc >= 4) return cmd_check(std::atoi(argv[2]), std::atoi(argv[3]));
    if (cmd == "perft" && argc >= 4) {
        Rules R;
        if (!parse_rules(argv[2], R)) { std::fprintf(stderr, "unknown variant\n"); return 2; }
        const int threads = argc > 4 ? std::atoi(argv[4]) : 4;
        const int split = argc > 5 ? std::atoi(argv[5]) : 5;
        return cmd_perft(R, std::atoi(argv[3]), std::clamp(threads, 1, 4), split);
    }
    if (cmd == "diff" && argc >= 5) {
        Rules R;
        if (!parse_rules(argv[2], R)) { std::fprintf(stderr, "unknown variant\n"); return 2; }
        return cmd_diff(R, argv[3][0], std::atoi(argv[4]));
    }
    std::fprintf(stderr,
                 "usage: perft_varianti check <plies> <games>\n"
                 "       perft_varianti perft <N|A|noR4|noR3R4|noR2|orig|promo|menK> <depth> [threads<=4] [split]\n"
                 "       perft_varianti diff <variant> <P|S> <max_ply>\n");
    return 2;
}
