// sc5 -- independent second checker of the certificate format (audit 5, "secondo_controllo").
//
// Written from docs/CERTIFICATE_SPEC.md (format, local conditions), docs/REGOLE.md (move generator) and
// docs/MOVE_GENERATOR_CLI.md (FEN). Nothing is taken from verify/, core/ or ref/.
// Shared with the project's checker: the database reader egdb_raw/ (Database::open/coverage/lookup,
// called directly), the documentation, the rules file. Own: SHA-256, move generator, FEN, text and
// binary parsers, leaf predicate, local conditions, closure traversal.
//
// Modes:
//   sc5 batch                          lines "succ <fen>" on stdin -> successors (MOVE_GENERATOR_CLI 2)
//   sc5 perft <fen> <depth>
//   sc5 sha <file>                     own SHA-256 of a file (test against sha256sum)
//   sc5 check [options]                see usage()
#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cinttypes>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include <dirent.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef SC5_NO_EGDB
#include "egdb_raw/egdb_raw.hpp"
#endif

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;

// =====================================================================================  SHA-256 (FIPS 180-4)
namespace sha {
static const u32 K[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
static inline u32 ror(u32 x, int n) { return (x >> n) | (x << (32 - n)); }
struct Ctx {
    u32 h[8];
    u8 buf[64];
    u64 total = 0;
    size_t used = 0;
    Ctx() {
        static const u32 H0[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
        memcpy(h, H0, sizeof h);
    }
    void block(const u8* p) {
        u32 w[64];
        for (int i = 0; i < 16; i++)
            w[i] = (u32)p[4 * i] << 24 | (u32)p[4 * i + 1] << 16 | (u32)p[4 * i + 2] << 8 | p[4 * i + 3];
        for (int i = 16; i < 64; i++) {
            u32 s0 = ror(w[i - 15], 7) ^ ror(w[i - 15], 18) ^ (w[i - 15] >> 3);
            u32 s1 = ror(w[i - 2], 17) ^ ror(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        u32 a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 64; i++) {
            u32 S1 = ror(e, 6) ^ ror(e, 11) ^ ror(e, 25);
            u32 ch = (e & f) ^ (~e & g);
            u32 t1 = hh + S1 + ch + K[i] + w[i];
            u32 S0 = ror(a, 2) ^ ror(a, 13) ^ ror(a, 22);
            u32 mj = (a & b) ^ (a & c) ^ (b & c);
            u32 t2 = S0 + mj;
            hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }
    void update(const void* data, size_t n) {
        const u8* p = (const u8*)data;
        total += n;
        if (used) {
            size_t take = std::min(n, 64 - used);
            memcpy(buf + used, p, take);
            used += take; p += take; n -= take;
            if (used == 64) { block(buf); used = 0; }
        }
        while (n >= 64) { block(p); p += 64; n -= 64; }
        if (n) { memcpy(buf, p, n); used = n; }
    }
    void final(u8 out[32]) {
        u64 bits = total * 8;
        u8 pad = 0x80;
        update(&pad, 1);
        u8 z = 0;
        while (used != 56) update(&z, 1);
        u8 lb[8];
        for (int i = 0; i < 8; i++) lb[i] = (u8)(bits >> (56 - 8 * i));
        update(lb, 8);
        for (int i = 0; i < 8; i++) {
            out[4 * i] = (u8)(h[i] >> 24); out[4 * i + 1] = (u8)(h[i] >> 16);
            out[4 * i + 2] = (u8)(h[i] >> 8); out[4 * i + 3] = (u8)h[i];
        }
    }
};
static void digest(const void* p, size_t n, u8 out[32]) { Ctx c; c.update(p, n); c.final(out); }
}  // namespace sha

static std::string hex(const u8* p, size_t n) {
    static const char* d = "0123456789abcdef";
    std::string s;
    for (size_t i = 0; i < n; i++) { s += d[p[i] >> 4]; s += d[p[i] & 15]; }
    return s;
}
static bool unhex(const std::string& s, u8* out, size_t n) {
    if (s.size() != 2 * n) return false;
    for (size_t i = 0; i < 2 * n; i++) {
        char c = s[i];
        int v = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : -1;
        if (v < 0) return false;
        if (i % 2 == 0) out[i / 2] = (u8)(v << 4); else out[i / 2] |= (u8)v;
    }
    return true;
}

// =====================================================================================  board and rules
// Square n (1..32) <-> bit n-1 (same as the certificate key, CERTIFICATE_SPEC 5.5.2).
// Coordinates (REGOLE 2.2): r = (n-1) div 4, c = 2*((n-1) mod 4) + (r mod 2); row 0 = Black's side.
static int NB[33][4];  // direction 0 = up-left, 1 = up-right, 2 = down-left, 3 = down-right; 0 = off board
static int ROW[33];
static void init_board() {
    const int dr[4] = {-1, -1, 1, 1}, dc[4] = {-1, 1, -1, 1};
    for (int n = 1; n <= 32; n++) {
        int r = (n - 1) / 4, c = 2 * ((n - 1) % 4) + (r % 2);
        ROW[n] = r;
        for (int d = 0; d < 4; d++) {
            int r2 = r + dr[d], c2 = c + dc[d];
            NB[n][d] = (r2 < 0 || r2 > 7 || c2 < 0 || c2 > 7) ? 0 : 4 * r2 + c2 / 2 + 1;
        }
    }
    NB[0][0] = NB[0][1] = NB[0][2] = NB[0][3] = 0;
}
static inline u32 B(int n) { return 1u << (n - 1); }

struct Pos {
    u32 w = 0, b = 0, k = 0;
    int stm = 0;  // 0 = White to move, 1 = Black
};
static inline bool operator==(const Pos& x, const Pos& y) { return x.w == y.w && x.b == y.b && x.k == y.k && x.stm == y.stm; }
static inline void to_key(const Pos& p, u8 key[13]) {
    key[0] = (u8)p.stm;
    u32 v[3] = {p.w, p.b, p.k};
    for (int j = 0; j < 3; j++)
        for (int i = 0; i < 4; i++) key[1 + 4 * j + i] = (u8)(v[j] >> (24 - 8 * i));
}
static inline u32 be32(const u8* p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
static inline u64 be64(const u8* p) { u64 v = 0; for (int i = 0; i < 8; i++) v = v << 8 | p[i]; return v; }
static inline Pos from_key(const u8* key) { Pos p; p.stm = key[0]; p.w = be32(key + 1); p.b = be32(key + 5); p.k = be32(key + 9); return p; }
// CERTIFICATE_SPEC 5.5.2 validity
static bool key_valid(const u8* key) {
    if (key[0] > 1) return false;
    u32 w = be32(key + 1), b = be32(key + 5), k = be32(key + 9);
    if (w & b) return false;
    if (k & ~(w | b)) return false;
    if ((w & ~k) & 0x0000000Fu) return false;  // white man on 1..4
    if ((b & ~k) & 0xF0000000u) return false;  // black man on 29..32
    return true;
}
static inline bool key_lt(const Pos& a, const Pos& b) {
    if (a.stm != b.stm) return a.stm < b.stm;
    if (a.w != b.w) return a.w < b.w;
    if (a.b != b.b) return a.b < b.b;
    return a.k < b.k;
}

// ---- move generation (REGOLE 3, 4, 5)
struct Gen {
    // capture search state
    u32 mine, opp, kings, occ;
    int origin;
    bool king;
    int side;
    int bestN, bestQ, bestD;
    u32 bestV;
    bool have;
    std::vector<Pos>* out;

    static bool promo(int side, int sq) { return side == 0 ? ROW[sq] == 0 : ROW[sq] == 7; }

    void record(int end, u32 captured, int n, int d, u32 v, bool promote) {
        int q = king ? 1 : 0;
        int cmp;
        if (!have) cmp = 1;
        else if (n != bestN) cmp = n > bestN ? 1 : -1;
        else if (q != bestQ) cmp = q > bestQ ? 1 : -1;
        else if (d != bestD) cmp = d > bestD ? 1 : -1;
        else if (v != bestV) cmp = v > bestV ? 1 : -1;
        else cmp = 0;
        if (cmp < 0) return;
        if (cmp > 0) { out->clear(); have = true; bestN = n; bestQ = q; bestD = d; bestV = v; }
        u32 m2 = (mine & ~B(origin)) | B(end);
        u32 o2 = opp & ~captured;
        u32 k2 = kings & ~captured & ~B(origin);
        if (king || promote) k2 |= B(end);
        Pos r;
        if (side == 0) { r.w = m2; r.b = o2; } else { r.b = m2; r.w = o2; }
        r.k = k2;
        r.stm = 1 - side;
        out->push_back(r);
    }
    void dfs(int cur, u32 captured, int n, int d, u32 v) {
        bool ext = false;
        for (int dir = 0; dir < 4; dir++) {
            if (!king) {
                if (side == 0 && dir >= 2) continue;   // white men jump up only
                if (side == 1 && dir < 2) continue;    // black men jump down only
            }
            int m = NB[cur][dir];
            if (!m) continue;
            int t = NB[m][dir];
            if (!t) continue;
            u32 mb = B(m);
            if (!(opp & mb) || (captured & mb)) continue;
            if (!king && (kings & mb)) continue;      // a man never captures a king
            if (occ & B(t)) continue;                  // landing must be empty (origin is free)
            ext = true;
            int isk = (kings & mb) ? 1 : 0;
            if (!king && promo(side, t)) record(t, captured | mb, n + 1, d + isk, (v << 1) | isk, true);
            else dfs(t, captured | mb, n + 1, d + isk, (v << 1) | isk);
        }
        if (!ext && n > 0) record(cur, captured, n, d, v, false);
    }
    // successors, sorted by key, without duplicates; returns true if they are captures
    bool succ(const Pos& p, std::vector<Pos>& res) {
        res.clear();
        side = p.stm;
        mine = side == 0 ? p.w : p.b;
        opp = side == 0 ? p.b : p.w;
        kings = p.k;
        have = false;
        out = &res;
        for (int sq = 1; sq <= 32; sq++) {
            if (!(mine & B(sq))) continue;
            origin = sq;
            king = (kings & B(sq)) != 0;
            occ = (p.w | p.b) & ~B(sq);
            dfs(sq, 0, 0, 0, 0);
        }
        bool caps = have;
        if (!caps) {
            u32 all = p.w | p.b;
            for (int sq = 1; sq <= 32; sq++) {
                if (!(mine & B(sq))) continue;
                bool kk = (kings & B(sq)) != 0;
                for (int dir = 0; dir < 4; dir++) {
                    if (!kk && side == 0 && dir >= 2) continue;
                    if (!kk && side == 1 && dir < 2) continue;
                    int t = NB[sq][dir];
                    if (!t || (all & B(t))) continue;
                    Pos r;
                    u32 m2 = (mine & ~B(sq)) | B(t);
                    u32 k2 = kings & ~B(sq);
                    if (kk || promo(side, t)) k2 |= B(t);
                    if (side == 0) { r.w = m2; r.b = opp; } else { r.b = m2; r.w = opp; }
                    r.k = k2;
                    r.stm = 1 - side;
                    res.push_back(r);
                }
            }
        }
        std::sort(res.begin(), res.end(), key_lt);
        res.erase(std::unique(res.begin(), res.end()), res.end());
        return caps;
    }
};
// does `side` have at least one capture in this placement (first jump exists)
static bool has_jump(const Pos& p, int side) {
    u32 mine = side == 0 ? p.w : p.b, opp = side == 0 ? p.b : p.w, all = p.w | p.b;
    for (int sq = 1; sq <= 32; sq++) {
        if (!(mine & B(sq))) continue;
        bool kk = (p.k & B(sq)) != 0;
        for (int dir = 0; dir < 4; dir++) {
            if (!kk && side == 0 && dir >= 2) continue;
            if (!kk && side == 1 && dir < 2) continue;
            int m = NB[sq][dir];
            if (!m) continue;
            int t = NB[m][dir];
            if (!t) continue;
            if (!(opp & B(m))) continue;
            if (!kk && (p.k & B(m))) continue;
            if (all & B(t)) continue;
            return true;
        }
    }
    return false;
}

// ---- FEN (MOVE_GENERATOR_CLI 1)
static std::string fen(const Pos& p) {
    std::string s = p.stm == 0 ? "W" : "B";
    for (int c = 0; c < 2; c++) {
        s += c == 0 ? ":W" : ":B";
        u32 m = c == 0 ? p.w : p.b;
        bool first = true;
        for (int n = 1; n <= 32; n++)
            if (m & B(n)) {
                if (!first) s += ",";
                first = false;
                if (p.k & B(n)) s += "K";
                s += std::to_string(n);
            }
    }
    return s;
}
static std::string fen_key(const u8* key) { return fen(from_key(key)); }
// strict parse of a canonical FEN (used for certificate text); returns false if not canonical or invalid
static bool parse_canonical(const std::string& s, Pos& p) {
    size_t i = 0;
    if (s.size() < 5) return false;
    if (s[0] == 'W') p.stm = 0; else if (s[0] == 'B') p.stm = 1; else return false;
    i = 1;
    p.w = p.b = p.k = 0;
    for (int c = 0; c < 2; c++) {
        if (i + 1 >= s.size() + 1 || s[i] != ':') return false;
        i++;
        if (i >= s.size() || s[i] != (c == 0 ? 'W' : 'B')) return false;
        i++;
        bool first = true;
        while (i < s.size() && s[i] != ':') {
            if (!first) { if (s[i] != ',') return false; i++; }
            first = false;
            bool k = false;
            if (i < s.size() && s[i] == 'K') { k = true; i++; }
            size_t j = i;
            while (j < s.size() && s[j] >= '0' && s[j] <= '9') j++;
            if (j == i || j - i > 2 || s[i] == '0') return false;
            int n = atoi(s.substr(i, j - i).c_str());
            if (n < 1 || n > 32) return false;
            if ((p.w | p.b) & B(n)) return false;
            if (c == 0) p.w |= B(n); else p.b |= B(n);
            if (k) p.k |= B(n);
            i = j;
        }
    }
    if (i != s.size()) return false;
    u8 key[13];
    to_key(p, key);
    if (!key_valid(key)) return false;
    return fen(p) == s;  // canonical: ascending order, no extras
}
// tolerant parse for the command line / batch (any order, optional trailing dot and [FEN "..."])
static bool parse_fen_tolerant(std::string s, Pos& p) {
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t' || s.back() == '\r' || s.back() == '\n')) s.pop_back();
    size_t a = 0;
    while (a < s.size() && (s[a] == ' ' || s[a] == '\t')) a++;
    s = s.substr(a);
    if (s.rfind("[FEN \"", 0) == 0 && s.size() >= 8 && s.substr(s.size() - 2) == "\"]") s = s.substr(6, s.size() - 8);
    if (!s.empty() && s.back() == '.') s.pop_back();
    if (s.size() < 5) return false;
    if (s[0] == 'W') p.stm = 0; else if (s[0] == 'B') p.stm = 1; else return false;
    p.w = p.b = p.k = 0;
    size_t i = 1;
    for (int c = 0; c < 2; c++) {
        if (i >= s.size() || s[i] != ':') return false;
        i++;
        if (i >= s.size() || s[i] != (c == 0 ? 'W' : 'B')) return false;
        i++;
        bool first = true;
        while (i < s.size() && s[i] != ':') {
            if (!first) { if (s[i] != ',') return false; i++; }
            first = false;
            bool k = false;
            if (i < s.size() && s[i] == 'K') { k = true; i++; }
            size_t j = i;
            while (j < s.size() && s[j] >= '0' && s[j] <= '9') j++;
            if (j == i || j - i > 2 || s[i] == '0') return false;
            int n = atoi(s.substr(i, j - i).c_str());
            if (n < 1 || n > 32 || ((p.w | p.b) & B(n))) return false;
            if (c == 0) p.w |= B(n); else p.b |= B(n);
            if (k) p.k |= B(n);
            i = j;
        }
    }
    if (i != s.size()) return false;
    u8 key[13];
    to_key(p, key);
    return key_valid(key);
}

static u64 perft(Gen& g, const Pos& p, int d) {
    if (d == 0) return 1;
    std::vector<Pos> v;
    g.succ(p, v);
    if (d == 1) return v.size();
    u64 s = 0;
    for (auto& q : v) s += perft(g, q, d - 1);
    return s;
}

// =====================================================================================  database
struct Db {
    bool loaded = false;
    std::string manifest_hex;
#ifndef SC5_NO_EGDB
    std::unique_ptr<egdb_raw::Database> db;
#endif
    // leaf predicate steps 5-6 (steps 1-4 are done by the caller with the own generator)
    // returns: 0 = value (v: 'V','P','S'), 1 = not covered/not stored, 2 = unknown, 3 = exception
    int value(const Pos& p, char& v, std::string& why) const {
#ifndef SC5_NO_EGDB
        auto bitof = [](int s) { return 4 * ((s - 1) / 4) + (3 - (s - 1) % 4); };
        egdb_raw::Position e;
        egdb_raw::Material m;
        for (int s = 1; s <= 32; s++) {
            u32 bb = 1u << bitof(s);
            if (p.w & B(s)) { e.white |= bb; if (p.k & B(s)) m.wk++; else m.wm++; }
            if (p.b & B(s)) { e.black |= bb; if (p.k & B(s)) m.bk++; else m.bm++; }
            if (p.k & B(s)) e.kings |= bb;
        }
        e.to_move = p.stm == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black;
        try {
            auto c = db->coverage(m, e.to_move);
            if (c != egdb_raw::Coverage::Stored) { why = "coverage"; return 1; }
            auto r = db->lookup(e);
            switch (r) {
                case egdb_raw::Result::Win: v = 'V'; return 0;
                case egdb_raw::Result::Draw: v = 'P'; return 0;
                case egdb_raw::Result::Loss: v = 'S'; return 0;
                case egdb_raw::Result::Unknown: why = "unknown"; return 2;
                default: why = egdb_raw::result_name(r); return 1;
            }
        } catch (const std::exception& ex) {
            why = ex.what();
            return 3;
        }
#else
        (void)p; (void)v; why = "no egdb"; return 3;
#endif
    }
};

// =====================================================================================  certificates
enum Code {
    OK = 0, E_FORMATO, E_VERSIONE, E_CHECKSUM, E_ORDINE, E_DUPLICATO, E_RECORD_MALFORMATO, E_NODO_NON_VALIDO,
    E_REGOLE, E_DATABASE, E_RIF_MANCANTE, E_RIF_INCOMPATIBILE, E_USCITA_NON_COPERTA, E_RADICE_ASSENTE,
    E_TIPO_NODO, E_X_SENZA_MOSSE, E_AVVERSARIO_SENZA_MOSSE, E_TESTIMONE_ILLEGALE, E_TESTIMONE_FUORI,
    E_RISPOSTA_MANCANTE, E_RANGO_NON_DECRESCENTE, E_FOGLIA_SENZA_DATABASE, E_FOGLIA_FUORI_DOMINIO,
    E_FOGLIA_FALSA, E_SCONFITTA_NON_CERTIFICATA, E_CICLO_PERDE, E_NOME_DIGEST, U_INDECIDIBILE, NCODES
};
static const char* CODENAME[NCODES] = {
    "OK", "E_FORMATO", "E_VERSIONE", "E_CHECKSUM", "E_ORDINE", "E_DUPLICATO", "E_RECORD_MALFORMATO",
    "E_NODO_NON_VALIDO", "E_REGOLE", "E_DATABASE", "E_RIF_MANCANTE", "E_RIF_INCOMPATIBILE",
    "E_USCITA_NON_COPERTA", "E_RADICE_ASSENTE", "E_TIPO_NODO", "E_X_SENZA_MOSSE", "E_AVVERSARIO_SENZA_MOSSE",
    "E_TESTIMONE_ILLEGALE", "E_TESTIMONE_FUORI", "E_RISPOSTA_MANCANTE", "E_RANGO_NON_DECRESCENTE",
    "E_FOGLIA_SENZA_DATABASE", "E_FOGLIA_FUORI_DOMINIO", "E_FOGLIA_FALSA", "E_SCONFITTA_NON_CERTIFICATA",
    "E_CICLO_PERDE", "X_NAME_NOT_DIGEST", "U_UNDECIDED"};

struct Ref {
    u8 dig[32];
    int type = 0, goal = 0;
    u8 root[13];
    int target = -1;
};

struct Cert {
    std::string path, fname;
    bool text = false;
    u64 size = 0;
    const u8* map = nullptr;   // binary: whole file mapped
    u8 digest[32];             // content digest (binary: trailer field; text: SHA of normalised bytes)
    bool header_ok = false, integrity_ok = false, integrity_done = false;
    int type = 0, goal = 0, dbtype = 0;
    u8 root[13], rules[32], dbhash[32];
    u64 R = 0, U = 0, M = 0;
    u64 offR = 0, offU = 0, offM = 0;
    std::vector<Ref> refs;
    // record storage: binary -> in the map; text -> vectors
    std::vector<u8> tnodes, texits;
    const u8* nbase = nullptr;
    const u8* ebase = nullptr;
    int shift = 16;  // records per block = 1 << shift
    u64 nstride = 0, estride = 0;
    std::vector<std::array<u8, 13>> nfirst;  // first key of each node block
    std::vector<std::array<u8, 13>> efirst;
    bool selected = true;  // checked completely (integrity + semantics) in this run

    const u8* node(u64 i) const { return nbase + (i >> shift) * nstride + (i & ((1ull << shift) - 1)) * 32; }
    const u8* exit(u64 i) const { return ebase + (i >> shift) * estride + (i & ((1ull << shift) - 1)) * 20; }

    int64_t find_node(const u8* key) const {
        if (M == 0) return -1;
        // block: last block whose first key <= key
        size_t lo = 0, hi = nfirst.size();
        while (hi - lo > 1) {
            size_t mid = (lo + hi) / 2;
            if (memcmp(nfirst[mid].data(), key, 13) <= 0) lo = mid; else hi = mid;
        }
        u64 a = (u64)lo << shift, b = std::min<u64>(M, a + (1ull << shift));
        while (a < b) {
            u64 mid = (a + b) / 2;
            int c = memcmp(node(mid), key, 13);
            if (c == 0) return (int64_t)mid;
            if (c < 0) a = mid + 1; else b = mid;
        }
        return -1;
    }
    int64_t find_exit(const u8* key) const {
        if (U == 0) return -1;
        size_t lo = 0, hi = efirst.size();
        while (hi - lo > 1) {
            size_t mid = (lo + hi) / 2;
            if (memcmp(efirst[mid].data(), key, 13) <= 0) lo = mid; else hi = mid;
        }
        u64 a = (u64)lo << shift, b = std::min<u64>(U, a + (1ull << shift));
        while (a < b) {
            u64 mid = (a + b) / 2;
            int c = memcmp(exit(mid), key, 13);
            if (c == 0) return (int64_t)mid;
            if (c < 0) a = mid + 1; else b = mid;
        }
        return -1;
    }
    void build_index() {
        nfirst.clear(); efirst.clear();
        for (u64 i = 0; i < M; i += (1ull << shift)) { std::array<u8, 13> a; memcpy(a.data(), node(i), 13); nfirst.push_back(a); }
        for (u64 i = 0; i < U; i += (1ull << shift)) { std::array<u8, 13> a; memcpy(a.data(), exit(i), 13); efirst.push_back(a); }
    }
};

// ---- errors and statistics
struct Stats {
    u64 records = 0, scelta = 0, tutte = 0, foglia = 0, succ_checked = 0, exits = 0, exits_root = 0;
    u64 leaf_rule = 0;                       // foglia with no moves (rule)
    u64 leaf_db[11][3] = {};                 // by piece count, value V/P/S
    u64 leaf_over5 = 0;                      // db leaves with > 5 pieces on a side (should be 0)
    u64 errors[NCODES] = {};
    void add(const Stats& o) {
        records += o.records; scelta += o.scelta; tutte += o.tutte; foglia += o.foglia;
        succ_checked += o.succ_checked; exits += o.exits; exits_root += o.exits_root; leaf_rule += o.leaf_rule; leaf_over5 += o.leaf_over5;
        for (int i = 0; i < 11; i++) for (int j = 0; j < 3; j++) leaf_db[i][j] += o.leaf_db[i][j];
        for (int i = 0; i < NCODES; i++) errors[i] += o.errors[i];
    }
};
struct Report {
    std::mutex mu;
    std::vector<std::string> lines;
    std::map<std::string, int> per_file;
    void err(const Cert* c, Code code, const std::string& node, const std::string& detail, Stats& st) {
        st.errors[code]++;
        std::lock_guard<std::mutex> g(mu);
        std::string f = c ? c->fname : "-";
        if (per_file[f]++ < 30) lines.push_back(std::string(CODENAME[code]) + " " + f + " " + node + " " + detail);
    }
};
static Report REP;

// ---- binary reading (CERTIFICATE_SPEC 5.5)
static u64 section_bytes(u64 n, u64 L) { return n * L + ((n + 65535) / 65536) * 32; }

static bool map_file(Cert& c) {
    int fd = open(c.path.c_str(), O_RDONLY);
    if (fd < 0) return false;
    struct stat st;
    if (fstat(fd, &st) != 0) { close(fd); return false; }
    c.size = (u64)st.st_size;
    if (c.size == 0) { close(fd); c.map = nullptr; return true; }
    void* m = mmap(nullptr, c.size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (m == MAP_FAILED) return false;
    c.map = (const u8*)m;
    return true;
}

// header only (needed to resolve references); returns false on error (reported)
static bool read_bin_header(Cert& c, const u8* rules_expected, Stats& st) {
    const u8* h = c.map;
    if (c.size < 10 || memcmp(h, "DAMACERT", 8) != 0) { REP.err(&c, E_FORMATO, "-", "magic", st); return false; }
    if (h[8] != 0 || h[9] != 1) { REP.err(&c, E_VERSIONE, "-", "version", st); return false; }
    if (c.size < 256 + 40) { REP.err(&c, E_FORMATO, "-", "short", st); return false; }
    auto bad = [&](const char* w) { REP.err(&c, E_FORMATO, "-", w, st); return false; };
    if (h[10] != 1) return bad("instance");
    if (h[11] != 1 && h[11] != 2) return bad("type");
    if (h[12] > 1) return bad("goal");
    if (h[13] != 0) return bad("canonicalisation");
    if (h[14] > 2) return bad("dbtype");
    if (h[15] != 0) return bad("reserved15");
    if (h[29] || h[30] || h[31]) return bad("root padding");
    c.type = h[11]; c.goal = h[12]; c.dbtype = h[14];
    memcpy(c.root, h + 16, 13);
    memcpy(c.rules, h + 32, 32);
    memcpy(c.dbhash, h + 96, 32);
    if (c.dbtype == 0) for (int i = 0; i < 32; i++) if (c.dbhash[i]) return bad("dbhash with no db");
    c.R = be64(h + 128); c.U = be64(h + 136); c.M = be64(h + 144);
    if (be32(h + 152) != 65536) return bad("Bk");
    if (be32(h + 156) != 0) return bad("reserved156");
    for (int i = 192; i < 224; i++) if (h[i]) return bad("reserved192");
    if (c.R > (1ull << 40) || c.U > (1ull << 40) || c.M > (1ull << 40)) return bad("counts");
    u64 oR = 256, oU = oR + section_bytes(c.R, 64), oM = oU + section_bytes(c.U, 20), end = oM + section_bytes(c.M, 32) + 40;
    if (be64(h + 160) != oR || be64(h + 168) != oU || be64(h + 176) != oM || be64(h + 184) != end) return bad("offsets");
    if (end != c.size) return bad("length");
    u8 d[32];
    sha::digest(h, 224, d);
    if (memcmp(d, h + 224, 32) != 0) { REP.err(&c, E_CHECKSUM, "-", "header", st); return false; }
    if (memcmp(c.rules, rules_expected, 32) != 0) { REP.err(&c, E_REGOLE, "-", hex(c.rules, 32), st); return false; }
    if (!key_valid(c.root)) { REP.err(&c, E_NODO_NON_VALIDO, "-", "root " + hex(c.root, 13), st); return false; }
    c.offR = oR; c.offU = oU; c.offM = oM;
    memcpy(c.digest, c.map + c.size - 32, 32);  // content digest = trailer field (checked in integrity)
    c.shift = 16;
    c.nbase = c.map + oM; c.ebase = c.map + oU;
    c.nstride = 65536ull * 32 + 32; c.estride = 65536ull * 20 + 32;
    // references (needed for resolution; their block hash is checked in integrity)
    c.refs.clear();
    for (u64 i = 0; i < c.R; i++) {
        const u8* r = c.map + oR + (i >> 16) * (65536ull * 64 + 32) + (i & 65535) * 64;
        Ref f;
        memcpy(f.dig, r, 32);
        f.type = r[32]; f.goal = r[33];
        memcpy(f.root, r + 36, 13);
        c.refs.push_back(f);
    }
    c.header_ok = true;
    return true;
}

// sequential integrity pass of a binary certificate
static void integrity_bin(Cert& c, Stats& st) {
    c.integrity_done = true;
    if (!c.header_ok) return;
    bool ok = true;
    // whole-file digest: bytes before the trailer digest field (FINECERT included)
    {
        sha::Ctx all;
        const u64 STEP = 1 << 24;
        for (u64 p = 0; p < c.size - 32; p += STEP) all.update(c.map + p, std::min<u64>(STEP, c.size - 32 - p));
        u8 d[32];
        all.final(d);
        if (memcmp(c.map + c.size - 40, "FINECERT", 8) != 0) { REP.err(&c, E_FORMATO, "-", "trailer magic", st); ok = false; }
        if (memcmp(d, c.map + c.size - 32, 32) != 0) { REP.err(&c, E_CHECKSUM, "-", "file digest", st); ok = false; }
        std::string want = hex(c.map + c.size - 32, 32) + ".bin";
        if (c.fname != want) { REP.err(&c, E_NOME_DIGEST, "-", "name is not the digest", st); }
    }
    // block hashes of every section
    auto blocks = [&](u64 off, u64 n, u64 L, const char* what) {
        for (u64 i = 0; i < n; i += 65536) {
            u64 cnt = std::min<u64>(65536, n - i);
            const u8* b = c.map + off + (i / 65536) * (65536 * L + 32);
            u8 d[32];
            sha::digest(b, cnt * L, d);
            if (memcmp(d, b + cnt * L, 32) != 0) { REP.err(&c, E_CHECKSUM, "-", std::string("block ") + what + " " + std::to_string(i / 65536), st); ok = false; }
        }
    };
    blocks(c.offR, c.R, 64, "refs");
    blocks(c.offU, c.U, 20, "exits");
    blocks(c.offM, c.M, 32, "nodes");
    if (!ok) return;
    // refs: strictly increasing digests, reserved zero, fields
    for (u64 i = 0; i < c.R; i++) {
        const u8* r = c.map + c.offR + (i >> 16) * (65536ull * 64 + 32) + (i & 65535) * 64;
        if (i > 0) {
            const u8* p = c.map + c.offR + ((i - 1) >> 16) * (65536ull * 64 + 32) + ((i - 1) & 65535) * 64;
            int cmp = memcmp(p, r, 32);
            if (cmp == 0) { REP.err(&c, E_DUPLICATO, "-", "ref " + std::to_string(i), st); ok = false; }
            if (cmp > 0) { REP.err(&c, E_ORDINE, "-", "ref " + std::to_string(i), st); ok = false; }
        }
        bool rz = r[34] == 0 && r[35] == 0;
        for (int j = 49; j < 64; j++) rz = rz && r[j] == 0;
        if (!rz || (r[32] != 1 && r[32] != 2) || r[33] > 1) { REP.err(&c, E_RECORD_MALFORMATO, "-", "ref fields " + std::to_string(i), st); ok = false; }
        if (!key_valid(r + 36)) { REP.err(&c, E_NODO_NON_VALIDO, "-", "ref root " + hex(r + 36, 13), st); ok = false; }
    }
    // exits
    for (u64 i = 0; i < c.U; i++) {
        const u8* e = c.exit(i);
        if (i > 0) {
            int cmp = memcmp(c.exit(i - 1), e, 13);
            if (cmp == 0) { REP.err(&c, E_DUPLICATO, fen_key(e), "exit", st); ok = false; }
            if (cmp > 0) { REP.err(&c, E_ORDINE, fen_key(e), "exit", st); ok = false; }
        }
        if (e[13] || e[14] || e[15] || be32(e + 16) >= c.R) { REP.err(&c, E_RECORD_MALFORMATO, "-", "exit fields", st); ok = false; }
        if (!key_valid(e)) { REP.err(&c, E_NODO_NON_VALIDO, "-", "exit " + hex(e, 13), st); ok = false; }
    }
    // nodes
    u64 ei = 0;
    for (u64 i = 0; i < c.M; i++) {
        const u8* n = c.node(i);
        if (i > 0) {
            int cmp = memcmp(c.node(i - 1), n, 13);
            if (cmp == 0) { REP.err(&c, E_DUPLICATO, key_valid(n) ? fen_key(n) : "-", "node", st); ok = false; }
            if (cmp > 0) { REP.err(&c, E_ORDINE, key_valid(n) ? fen_key(n) : "-", "node", st); ok = false; }
        }
        while (ei < c.U && memcmp(c.exit(ei), n, 13) < 0) ei++;
        if (ei < c.U && memcmp(c.exit(ei), n, 13) == 0) { REP.err(&c, E_DUPLICATO, fen_key(n), "node = exit", st); ok = false; }
        int g = n[13];
        bool wz = true;
        for (int j = 14; j < 27; j++) wz = wz && n[j] == 0;
        bool bad = (g < 1 || g > 3) || n[27] != 0 || (g != 1 && !wz) || (c.type == 1 && be32(n + 28) != 0);
        if (bad) { REP.err(&c, E_RECORD_MALFORMATO, key_valid(n) ? fen_key(n) : "-", "fields", st); ok = false; }
        if (!key_valid(n)) { REP.err(&c, E_NODO_NON_VALIDO, "-", hex(n, 13), st); ok = false; }
        else if (g == 1 && !key_valid(n + 14)) { REP.err(&c, E_NODO_NON_VALIDO, "-", "witness " + hex(n + 14, 13), st); ok = false; }
    }
    if (!ok) return;
    c.build_index();
    c.integrity_ok = true;
}

// ---- text reading (CERTIFICATE_SPEC 5.3), draughts instance only
static bool split_ws(const std::string& line, std::vector<std::string>& tok) {
    tok.clear();
    std::string cur;
    for (char ch : line) {
        if (ch == '#') break;
        if (ch == ' ' || ch == '\t') { if (!cur.empty()) { tok.push_back(cur); cur.clear(); } continue; }
        if ((unsigned char)ch < 0x21 || (unsigned char)ch > 0x7e) return false;
        cur += ch;
    }
    if (!cur.empty()) tok.push_back(cur);
    return true;
}
static bool load_text(Cert& c, const u8* rules_expected, Stats& st) {
    c.text = true;
    c.integrity_done = true;
    std::string data((const char*)c.map, c.size);
    std::string norm;
    norm.reserve(data.size());
    for (size_t i = 0; i < data.size(); i++) {
        if (data[i] == '\r' && i + 1 < data.size() && data[i + 1] == '\n') continue;
        norm += data[i];
    }
    sha::digest(norm.data(), norm.size(), c.digest);
    if (c.fname != hex(c.digest, 32) + ".txt") REP.err(&c, E_NOME_DIGEST, "-", "text name is not the digest", st);
    std::vector<std::string> lines;
    {
        std::string cur;
        for (char ch : norm) { if (ch == '\n') { lines.push_back(cur); cur.clear(); } else cur += ch; }
        if (!cur.empty()) lines.push_back(cur);
    }
    size_t li = 0;
    std::vector<std::string> t;
    auto next = [&](std::vector<std::string>& out) -> bool {
        while (li < lines.size()) {
            if (!split_ws(lines[li++], out)) { REP.err(&c, E_FORMATO, "-", "bad byte line " + std::to_string(li), st); return false; }
            if (!out.empty()) return true;
        }
        out.clear();
        return false;
    };
    auto fail = [&](const std::string& w) { REP.err(&c, E_FORMATO, "-", w + " line " + std::to_string(li), st); return false; };
    if (!next(t) || t.size() != 2 || t[0] != "CERTIFICATO") return fail("first line");
    if (t[1] != "1") { REP.err(&c, E_VERSIONE, "-", t[1], st); return false; }
    if (!next(t)) return fail("eof");
    if (t[0] == "nome") { if (t.size() != 2) return fail("nome"); if (!next(t)) return fail("eof"); }
    if (t.size() != 2 || t[0] != "istanza" || t[1] != "dama") return fail("istanza (only dama supported)");
    if (!next(t) || t.size() != 2 || t[0] != "tipo") return fail("tipo");
    if (t[1] == "NON_PERDE") c.type = 1; else if (t[1] == "PERDE") c.type = 2; else return fail("tipo value");
    if (!next(t) || t.size() != 2 || t[0] != "obiettivo") return fail("obiettivo");
    if (t[1] == "W") c.goal = 0; else if (t[1] == "B") c.goal = 1; else return fail("obiettivo value");
    Pos rp;
    if (!next(t) || t.size() != 2 || t[0] != "radice") return fail("radice");
    if (!parse_canonical(t[1], rp)) { REP.err(&c, E_NODO_NON_VALIDO, t[1], "root", st); return false; }
    to_key(rp, c.root);
    if (!next(t) || t.size() != 2 || t[0] != "regole" || !unhex(t[1], c.rules, 32)) return fail("regole");
    if (memcmp(c.rules, rules_expected, 32) != 0) { REP.err(&c, E_REGOLE, "-", t[1], st); return false; }
    if (!next(t)) return fail("eof");
    if (t[0] == "generatore") { if (t.size() != 2) return fail("generatore"); if (!next(t)) return fail("eof"); }
    if (t[0] != "database") return fail("database");
    memset(c.dbhash, 0, 32);
    if (t.size() == 2 && t[1] == "nessuno") c.dbtype = 0;
    else if (t.size() == 3 && t[1] == "kingsrow2" && unhex(t[2], c.dbhash, 32)) c.dbtype = 1;
    else if (t.size() == 3 && t[1] == "finta" && unhex(t[2], c.dbhash, 32)) c.dbtype = 2;
    else return fail("database value");
    // refs
    bool have = next(t);
    std::set<std::string> targets;
    while (have && t[0] == "rif") {
        if (t.size() != 6 || t[1] != std::to_string(c.refs.size() + 1)) return fail("rif");
        Ref f;
        if (t[2].rfind("sha256:", 0) != 0 || !unhex(t[2].substr(7), f.dig, 32)) return fail("rif target (only sha256: supported)");
        if (!targets.insert(t[2]).second) { REP.err(&c, E_DUPLICATO, "-", "rif " + t[2], st); return false; }
        if (t[3] == "NON_PERDE") f.type = 1; else if (t[3] == "PERDE") f.type = 2; else return fail("rif tipo");
        if (t[4] == "W") f.goal = 0; else if (t[4] == "B") f.goal = 1; else return fail("rif obiettivo");
        Pos p;
        if (!parse_canonical(t[5], p)) return fail("rif radice");
        to_key(p, f.root);
        c.refs.push_back(f);
        have = next(t);
    }
    c.R = c.refs.size();
    bool ended = false;
    bool ok = true;
    while (have) {
        if (t[0] == "fine") {
            if (t.size() != 1) return fail("fine");
            ended = true;
            break;
        }
        u8 rec[32] = {0};
        Pos p, w;
        if (t[0] == "uscita") {
            if (t.size() != 3) { REP.err(&c, E_RECORD_MALFORMATO, t.size() > 1 ? t[1] : "-", "uscita", st); ok = false; }
            else {
                char* e = nullptr;
                unsigned long idx = strtoul(t[2].c_str(), &e, 10);
                if (*e || t[2][0] == '0' || idx < 1 || idx > c.refs.size()) { REP.err(&c, E_RECORD_MALFORMATO, t[1], "uscita index", st); ok = false; }
                else if (!parse_canonical(t[1], p)) { REP.err(&c, E_NODO_NON_VALIDO, t[1], "uscita", st); ok = false; }
                else {
                    u8 ex[20] = {0};
                    to_key(p, ex);
                    u32 ix = (u32)(idx - 1);
                    ex[16] = (u8)(ix >> 24); ex[17] = (u8)(ix >> 16); ex[18] = (u8)(ix >> 8); ex[19] = (u8)ix;
                    c.texits.insert(c.texits.end(), ex, ex + 20);
                }
            }
        } else if (t[0] == "scelta" || t[0] == "tutte" || t[0] == "foglia") {
            int g = t[0] == "scelta" ? 1 : t[0] == "tutte" ? 2 : 3;
            size_t need = (g == 1 ? 3 : 2) + (c.type == 2 ? 2 : 0);
            if (t.size() != need) { REP.err(&c, E_RECORD_MALFORMATO, t.size() > 1 ? t[1] : "-", "fields", st); ok = false; }
            else if (!parse_canonical(t[1], p)) { REP.err(&c, E_NODO_NON_VALIDO, t[1], "node", st); ok = false; }
            else if (g == 1 && !parse_canonical(t[2], w)) { REP.err(&c, E_NODO_NON_VALIDO, t[2], "witness", st); ok = false; }
            else {
                to_key(p, rec);
                rec[13] = (u8)g;
                if (g == 1) to_key(w, rec + 14);
                if (c.type == 2) {
                    const std::string& kw = t[need - 2];
                    const std::string& kv = t[need - 1];
                    char* e = nullptr;
                    unsigned long long r = strtoull(kv.c_str(), &e, 10);
                    if (kw != "rango" || *e || kv.empty() || (kv[0] == '0' && kv.size() > 1) || r > 0xffffffffull) {
                        REP.err(&c, E_RECORD_MALFORMATO, t[1], "rank", st); ok = false;
                    } else { rec[28] = (u8)(r >> 24); rec[29] = (u8)(r >> 16); rec[30] = (u8)(r >> 8); rec[31] = (u8)r; }
                }
                c.tnodes.insert(c.tnodes.end(), rec, rec + 32);
            }
        } else return fail("unknown keyword " + t[0]);
        have = next(t);
    }
    if (!ended) return fail("no fine");
    { std::vector<std::string> extra; if (next(extra)) return fail("text after fine"); }
    // sort, duplicates
    auto sortrecs = [](std::vector<u8>& v, size_t L) {
        size_t n = v.size() / L;
        std::vector<std::vector<u8>> tmp(n);
        for (size_t i = 0; i < n; i++) tmp[i].assign(v.begin() + i * L, v.begin() + (i + 1) * L);
        std::sort(tmp.begin(), tmp.end(), [](const std::vector<u8>& a, const std::vector<u8>& b) { return memcmp(a.data(), b.data(), 13) < 0; });
        v.clear();
        for (auto& x : tmp) v.insert(v.end(), x.begin(), x.end());
    };
    sortrecs(c.tnodes, 32);
    sortrecs(c.texits, 20);
    c.M = c.tnodes.size() / 32;
    c.U = c.texits.size() / 20;
    c.shift = 40;
    c.nbase = c.tnodes.data(); c.ebase = c.texits.data();
    c.nstride = 0; c.estride = 0;
    for (u64 i = 1; i < c.M; i++) if (memcmp(c.node(i - 1), c.node(i), 13) == 0) { REP.err(&c, E_DUPLICATO, fen_key(c.node(i)), "node", st); ok = false; }
    for (u64 i = 1; i < c.U; i++) if (memcmp(c.exit(i - 1), c.exit(i), 13) == 0) { REP.err(&c, E_DUPLICATO, fen_key(c.exit(i)), "exit", st); ok = false; }
    c.build_index();
    for (u64 i = 0; i < c.M; i++) if (c.find_exit(c.node(i)) >= 0) { REP.err(&c, E_DUPLICATO, fen_key(c.node(i)), "node = exit", st); ok = false; }
    c.header_ok = true;
    c.integrity_ok = ok;
    return ok;
}

// =====================================================================================  semantics (2.2, 2.3)
struct Ctx {
    std::vector<Cert*> certs;
    Db* db = nullptr;
    int maxp = 10;
    u64 emit_mod = 0;  // emit positions for the cross-check with ref/
    std::mutex emit_mu;
    FILE* emit = nullptr;
};

static inline bool covered(const Cert& c, const u8* key, int64_t& nodeidx) {
    nodeidx = c.find_node(key);
    if (nodeidx >= 0) return true;
    return c.find_exit(key) >= 0;
}

static void check_records(Ctx& X, Cert& c, u64 from, u64 to, Stats& st) {
    Gen g;
    std::vector<Pos> sv;
    const int Xs = c.goal;  // the claimed side
    std::string emitbuf;
    for (u64 i = from; i < to; i++) {
        const u8* r = c.node(i);
        Pos q = from_key(r);
        int gen = r[13];
        st.records++;
        bool choice = (c.type == 1) ? (q.stm == Xs) : (q.stm != Xs);
        u32 rank = be32(r + 28);
        g.succ(q, sv);
        if (X.emit_mod && ((u64)(q.w * 2654435761u ^ q.b * 40503u ^ q.k ^ (u32)i) % X.emit_mod == 0)) emitbuf += fen(q) + "\n";
        std::string nf;
        auto E = [&](Code code, const std::string& d) { REP.err(&c, code, fen(q), d, st); };
        if (gen == 1) {
            st.scelta++;
            if (!choice) { E(E_TIPO_NODO, "scelta on a non-choice node"); continue; }
            if (sv.empty()) { E(c.type == 1 ? E_X_SENZA_MOSSE : E_AVVERSARIO_SENZA_MOSSE, "scelta with no moves"); continue; }
            Pos w = from_key(r + 14);
            bool legal = std::binary_search(sv.begin(), sv.end(), w, key_lt);
            if (!legal) { E(E_TESTIMONE_ILLEGALE, fen(w)); continue; }
            int64_t ni;
            u8 wk[13];
            to_key(w, wk);
            st.succ_checked++;
            if (!covered(c, wk, ni)) { E(E_TESTIMONE_FUORI, fen(w)); continue; }
            if (c.type == 2 && ni >= 0 && !(be32(c.node(ni) + 28) < rank)) { E(E_RANGO_NON_DECRESCENTE, fen(w)); continue; }
        } else if (gen == 2) {
            st.tutte++;
            if (choice) { E(E_TIPO_NODO, "tutte on a choice node"); continue; }
            for (auto& s : sv) {
                u8 sk[13];
                to_key(s, sk);
                int64_t ni;
                st.succ_checked++;
                if (!covered(c, sk, ni)) { E(E_RISPOSTA_MANCANTE, fen(s)); break; }
                if (c.type == 2 && ni >= 0 && !(be32(c.node(ni) + 28) < rank)) { E(E_RANGO_NON_DECRESCENTE, fen(s)); break; }
            }
        } else if (gen == 3) {
            st.foglia++;
            if (c.dbtype == 0) { E(E_FOGLIA_SENZA_DATABASE, ""); continue; }
            if (sv.empty()) {
                bool xmoves = (q.stm == Xs);
                if (c.type == 1 && xmoves) { E(E_X_SENZA_MOSSE, "foglia"); continue; }
                if (c.type == 2 && !xmoves) { E(E_AVVERSARIO_SENZA_MOSSE, "foglia"); continue; }
                st.leaf_rule++;
                continue;
            }
            // 3.3 steps 2-6
            if (has_jump(q, q.stm)) { E(E_FOGLIA_FUORI_DOMINIO, "side to move can capture"); continue; }
            if (has_jump(q, 1 - q.stm)) { E(E_FOGLIA_FUORI_DOMINIO, "other side could capture"); continue; }
            int nw = __builtin_popcount(q.w), nb = __builtin_popcount(q.b);
            if (nw == 0 || nb == 0) { E(E_FOGLIA_FUORI_DOMINIO, "a side without pieces"); continue; }
            if (nw + nb > X.maxp) { E(E_FOGLIA_FUORI_DOMINIO, "more pieces than the database"); continue; }
            if (nw > 5 || nb > 5) st.leaf_over5++;
            char v = 0;
            std::string why;
            int rr = X.db->value(q, v, why);
            if (rr == 1 || rr == 2) { E(E_FOGLIA_FUORI_DOMINIO, why); continue; }
            if (rr == 3) { E(U_INDECIDIBILE, "db exception: " + why); continue; }
            st.leaf_db[nw + nb][v == 'V' ? 0 : v == 'P' ? 1 : 2]++;
            bool supports;
            if (c.type == 1) supports = (q.stm == Xs) ? (v == 'V' || v == 'P') : (v == 'P' || v == 'S');
            else supports = (q.stm == Xs) ? v == 'S' : v == 'V';
            if (!supports) { E(E_FOGLIA_FALSA, std::string("value ") + v); continue; }
            if (c.type == 2) { E(E_SCONFITTA_NON_CERTIFICATA, "kingsrow2 is never certified"); continue; }
        } else {
            E(E_RECORD_MALFORMATO, "genere");
        }
    }
    if (!emitbuf.empty() && X.emit) {
        std::lock_guard<std::mutex> lk(X.emit_mu);
        fputs(emitbuf.c_str(), X.emit);
    }
}

static void check_exits_root(Ctx& X, Cert& c, Stats& st) {
    (void)X;
    for (u64 i = 0; i < c.U; i++) {
        const u8* e = c.exit(i);
        u32 ix = be32(e + 16);
        st.exits++;
        if (ix >= c.refs.size()) { REP.err(&c, E_RECORD_MALFORMATO, fen_key(e), "exit index", st); continue; }
        const Ref& f = c.refs[ix];
        if (f.target < 0) { REP.err(&c, E_RIF_MANCANTE, fen_key(e), hex(f.dig, 32), st); continue; }
        Cert& t = *X.certs[f.target];
        if (!t.header_ok) { REP.err(&c, E_USCITA_NON_COPERTA, fen_key(e), "target unreadable " + t.fname, st); continue; }
        if (t.find_node(e) < 0) REP.err(&c, E_USCITA_NON_COPERTA, fen_key(e), "in " + t.fname, st);
        if (memcmp(e, t.root, 13) == 0) st.exits_root++;
    }
    if (c.find_node(c.root) < 0) REP.err(&c, E_RADICE_ASSENTE, fen_key(c.root), "", st);
}

// =====================================================================================  driver
static void usage() {
    fprintf(stderr,
            "sc5 check --rules <REGOLE.md> --pkg <dir> --principal <file> --request <NON_PERDE|PERDE> <W|B> <fen>\n"
            "          [--db <dir> --maxp <n>] [--dbhash <hex>] [--threads <n>] [--only <list of file names>]\n"
            "          [--chunk <records>] [--files-out <tsv>] [--emit <file> <mod>]\n");
}

static std::vector<std::string> list_dir(const std::string& d) {
    std::vector<std::string> v;
    DIR* dir = opendir(d.c_str());
    if (!dir) return v;
    while (auto* e = readdir(dir)) {
        std::string n = e->d_name;
        if (n == "." || n == "..") continue;
        v.push_back(n);
    }
    closedir(dir);
    std::sort(v.begin(), v.end());
    return v;
}

static double now() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

static int cmd_check(int argc, char** argv) {
    std::string rules_path, pkg, principal, req_type, req_goal, req_fen, dbdir, dbhash_hex, only, files_out, emit_path;
    int threads = (int)std::thread::hardware_concurrency(), maxp = 10;
    u64 chunk = 1 << 20, emit_mod = 0;
    for (int i = 2; i < argc; i++) {
        std::string a = argv[i];
        auto need = [&](int k) { if (i + k >= argc) { usage(); exit(2); } };
        if (a == "--rules") { need(1); rules_path = argv[++i]; }
        else if (a == "--pkg") { need(1); pkg = argv[++i]; }
        else if (a == "--principal") { need(1); principal = argv[++i]; }
        else if (a == "--request") { need(3); req_type = argv[++i]; req_goal = argv[++i]; req_fen = argv[++i]; }
        else if (a == "--db") { need(1); dbdir = argv[++i]; }
        else if (a == "--maxp") { need(1); maxp = atoi(argv[++i]); }
        else if (a == "--dbhash") { need(1); dbhash_hex = argv[++i]; }
        else if (a == "--threads") { need(1); threads = atoi(argv[++i]); }
        else if (a == "--only") { need(1); only = argv[++i]; }
        else if (a == "--chunk") { need(1); chunk = strtoull(argv[++i], nullptr, 10); }
        else if (a == "--files-out") { need(1); files_out = argv[++i]; }
        else if (a == "--emit") { need(2); emit_path = argv[++i]; emit_mod = strtoull(argv[++i], nullptr, 10); }
        else { usage(); return 2; }
    }
    if (rules_path.empty() || pkg.empty() || principal.empty() || req_type.empty()) { usage(); return 2; }
    double t0 = now();
    // rules digest (CR LF -> LF)
    u8 rules[32];
    {
        FILE* f = fopen(rules_path.c_str(), "rb");
        if (!f) { perror("rules"); return 2; }
        std::string d;
        char buf[65536];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0) d.append(buf, n);
        fclose(f);
        std::string norm;
        for (size_t i = 0; i < d.size(); i++) { if (d[i] == '\r' && i + 1 < d.size() && d[i + 1] == '\n') continue; norm += d[i]; }
        sha::digest(norm.data(), norm.size(), rules);
        printf("RULES %s\n", hex(rules, 32).c_str());
    }
    Pos req_root;
    if (!parse_fen_tolerant(req_fen, req_root)) { fprintf(stderr, "bad request fen\n"); return 2; }
    int rtype = req_type == "NON_PERDE" ? 1 : req_type == "PERDE" ? 2 : 0;
    int rgoal = req_goal == "W" ? 0 : req_goal == "B" ? 1 : -1;
    if (!rtype || rgoal < 0) { usage(); return 2; }

    Db db;
#ifndef SC5_NO_EGDB
    if (!dbdir.empty()) {
        try {
            db.db = egdb_raw::Database::open(dbdir, maxp, egdb_raw::Database::Loading::OnFirstUse);
            db.loaded = true;
            db.manifest_hex = db.db->manifest().sha256_hex;
            printf("DB %s manifest %s max_pieces %d\n", dbdir.c_str(), db.manifest_hex.c_str(), db.db->max_pieces_loaded());
        } catch (const std::exception& e) { fprintf(stderr, "db open: %s\n", e.what()); return 2; }
    }
#endif
    if (!dbhash_hex.empty() && db.manifest_hex != dbhash_hex) printf("WARNING db manifest differs from --dbhash\n");

    // package: every file; map and read headers; resolution by content digest
    std::vector<std::unique_ptr<Cert>> all;
    std::map<std::string, int> by_digest;
    Stats gst;
    std::set<std::string> onlyset;
    if (!only.empty()) {
        FILE* f = fopen(only.c_str(), "r");
        if (!f) { perror("only"); return 2; }
        char line[512];
        while (fgets(line, sizeof line, f)) { std::string s = line; while (!s.empty() && (s.back() == '\n' || s.back() == '\r')) s.pop_back(); if (!s.empty()) onlyset.insert(s); }
        fclose(f);
    }
    std::string pfname = principal.substr(principal.find_last_of('/') + 1);
    auto names = list_dir(pkg);
    int principal_idx = -1;
    for (auto& n : names) {
        auto c = std::make_unique<Cert>();
        c->path = pkg + "/" + n;
        c->fname = n;
        if (!map_file(*c)) { printf("UNREADABLE %s\n", n.c_str()); continue; }
        if (c->size >= 8 && memcmp(c->map, "DAMACERT", 8) == 0) {
            read_bin_header(*c, rules, gst);
        } else if (c->size >= 11 && memcmp(c->map, "CERTIFICATO", 11) == 0) {
            load_text(*c, rules, gst);
        } else { printf("NOT_A_CERT %s\n", n.c_str()); continue; }
        if (n == pfname) principal_idx = (int)all.size();
        c->selected = onlyset.empty() || onlyset.count(n) || n == pfname;
        std::string d = hex(c->digest, 32);
        if (by_digest.count(d)) printf("SAME_DIGEST %s %s\n", n.c_str(), all[by_digest[d]]->fname.c_str());
        else by_digest[d] = (int)all.size();
        all.push_back(std::move(c));
    }
    printf("PACKAGE files %zu  headers read in %.1f s\n", all.size(), now() - t0);
    if (principal_idx < 0) { printf("PRINCIPAL not found in package\n"); return 2; }
    Cert& P = *all[principal_idx];
    // J5: request
    {
        u8 rk[13];
        to_key(req_root, rk);
        printf("PRINCIPAL %s type %d goal %d root %s\n", P.fname.c_str(), P.type, P.goal, fen_key(P.root).c_str());
        if (P.type != rtype) REP.err(&P, E_FORMATO, "-", "E_TIPO_ERRATO", gst);
        if (P.goal != rgoal) REP.err(&P, E_FORMATO, "-", "E_OBIETTIVO_ERRATO", gst);
        if (memcmp(P.root, rk, 13) != 0) REP.err(&P, E_FORMATO, "-", "E_RADICE_ERRATA", gst);
    }
    // closure by BFS over references (J1, J2)
    std::vector<int> order;
    std::vector<int> seen(all.size(), 0);
    order.push_back(principal_idx);
    seen[principal_idx] = 1;
    for (size_t qi = 0; qi < order.size(); qi++) {
        Cert& c = *all[order[qi]];
        if (!c.header_ok) continue;
        if (c.dbtype != 0) {
            if (c.dbtype != 1 || !db.loaded || hex(c.dbhash, 32) != db.manifest_hex) REP.err(&c, E_DATABASE, "-", hex(c.dbhash, 32), gst);
        }
        for (auto& f : c.refs) {
            auto it = by_digest.find(hex(f.dig, 32));
            if (it == by_digest.end()) { REP.err(&c, E_RIF_MANCANTE, "-", hex(f.dig, 32), gst); continue; }
            f.target = it->second;
            Cert& t = *all[f.target];
            if (!t.header_ok) { REP.err(&t, E_FORMATO, "-", "referenced file unreadable", gst); continue; }
            bool compat = (c.type == 1) ? ((t.type == 1 && t.goal == c.goal) || (t.type == 2 && t.goal != c.goal))
                                        : (t.type == 2 && t.goal == c.goal);
            if (f.type != t.type || f.goal != t.goal || memcmp(f.root, t.root, 13) != 0 || !compat)
                REP.err(&c, E_RIF_INCOMPATIBILE, "-", t.fname, gst);
            if (!seen[f.target]) { seen[f.target] = 1; order.push_back(f.target); }
        }
    }
    printf("CLOSURE %zu certificates (package %zu); not in closure: %zu\n", order.size(), all.size(), all.size() - order.size());
    // cycles (J3 for PERDE; also reported for NON_PERDE): iterative Tarjan
    {
        int n = (int)all.size(), idx = 0;
        std::vector<int> num(n, -1), low(n, 0), onst(n, 0), stk;
        int sccs_nontrivial = 0, perde_cycle = 0;
        for (int s : order) {
            if (num[s] >= 0) continue;
            std::vector<std::pair<int, size_t>> cs;
            cs.push_back({s, 0});
            num[s] = low[s] = idx++; stk.push_back(s); onst[s] = 1;
            while (!cs.empty()) {
                int v = cs.back().first;
                size_t& k = cs.back().second;
                auto& rf = all[v]->refs;
                if (k < rf.size()) {
                    int w = rf[k++].target;
                    if (w < 0) continue;
                    if (num[w] < 0) { num[w] = low[w] = idx++; stk.push_back(w); onst[w] = 1; cs.push_back({w, 0}); }
                    else if (onst[w]) low[v] = std::min(low[v], num[w]);
                } else {
                    cs.pop_back();
                    if (!cs.empty()) low[cs.back().first] = std::min(low[cs.back().first], low[v]);
                    if (low[v] == num[v]) {
                        std::vector<int> comp;
                        int w;
                        do { w = stk.back(); stk.pop_back(); onst[w] = 0; comp.push_back(w); } while (w != v);
                        bool self = false;
                        for (auto& f : all[v]->refs) if (f.target == v) self = true;
                        if (comp.size() > 1 || self) {
                            sccs_nontrivial++;
                            bool anyp = false;
                            for (int x : comp) if (all[x]->type == 2) anyp = true;
                            if (anyp) { perde_cycle++; REP.err(all[v].get(), E_CICLO_PERDE, "-", std::to_string(comp.size()), gst); }
                            printf("CYCLE size %zu (contains PERDE: %d)\n", comp.size(), (int)anyp);
                        }
                    }
                }
            }
        }
        printf("CYCLES nontrivial strongly connected components %d, with PERDE %d\n", sccs_nontrivial, perde_cycle);
    }
    // counts per type in closure
    {
        u64 bytes = 0, recs = 0, sel = 0, selbytes = 0, selrecs = 0, bins = 0, texts = 0, np = 0, pe = 0;
        for (int i : order) {
            Cert& c = *all[i];
            bytes += c.size; recs += c.M;
            if (c.text) texts++; else bins++;
            if (c.type == 1) np++; else pe++;
            if (c.selected) { sel++; selbytes += c.size; selrecs += c.M; }
        }
        printf("CLOSURE_SIZE files %zu bytes %" PRIu64 " records %" PRIu64 " (binary %" PRIu64 ", text %" PRIu64 "; NON_PERDE %" PRIu64 ", PERDE %" PRIu64 ")\n",
               order.size(), bytes, recs, bins, texts, np, pe);
        printf("SELECTED files %" PRIu64 " bytes %" PRIu64 " records %" PRIu64 "\n", sel, selbytes, selrecs);
    }
    fflush(stdout);

    Ctx X;
    X.db = &db;
    X.maxp = maxp;
    for (auto& c : all) X.certs.push_back(c.get());
    X.emit_mod = emit_mod;
    if (!emit_path.empty()) X.emit = fopen(emit_path.c_str(), "w");

    // phase 1: integrity of selected binary files in the closure (largest first)
    std::vector<int> work;
    for (int i : order) if (all[i]->selected && !all[i]->text && all[i]->header_ok) work.push_back(i);
    std::sort(work.begin(), work.end(), [&](int a, int b) { return all[a]->size > all[b]->size; });
    std::vector<Stats> tst(threads);
    {
        std::atomic<size_t> next(0);
        std::vector<std::thread> th;
        for (int t = 0; t < threads; t++)
            th.emplace_back([&, t] {
                for (;;) {
                    size_t k = next++;
                    if (k >= work.size()) break;
                    integrity_bin(*all[work[k]], tst[t]);
                }
            });
        for (auto& x : th) x.join();
    }
    // not selected but referenced: index from header (lookups for exits); integrity not checked
    for (int i : order) {
        Cert& c = *all[i];
        if (!c.text && c.header_ok && !c.integrity_done) c.build_index();
    }
    printf("PHASE1 integrity done in %.1f s\n", now() - t0);
    fflush(stdout);
    // phase 2: semantics
    struct Task { int c; u64 a, b; };
    std::vector<Task> tasks;
    for (int i : order) {
        Cert& c = *all[i];
        if (!c.selected || !c.integrity_ok) continue;
        tasks.push_back({i, ~0ull, ~0ull});  // exits + root
        for (u64 a = 0; a < c.M; a += chunk) tasks.push_back({i, a, std::min(c.M, a + chunk)});
    }
    // big chunks first is not needed; interleave files
    std::vector<Stats> fst(all.size());
    std::mutex fmu;
    {
        std::atomic<size_t> next(0), doneRecs(0);
        std::vector<std::thread> th;
        double tlast = now();
        std::mutex pm;
        for (int t = 0; t < threads; t++)
            th.emplace_back([&, t] {
                for (;;) {
                    size_t k = next++;
                    if (k >= tasks.size()) break;
                    Task tk = tasks[k];
                    Stats s;
                    if (tk.a == ~0ull) check_exits_root(X, *all[tk.c], s);
                    else check_records(X, *all[tk.c], tk.a, tk.b, s);
                    {
                        std::lock_guard<std::mutex> g(fmu);
                        fst[tk.c].add(s);
                    }
                    if (tk.a != ~0ull) doneRecs += tk.b - tk.a;
                    if (t == 0) {
                        std::lock_guard<std::mutex> g(pm);
                        if (now() - tlast > 60) { tlast = now(); printf("PROGRESS tasks %zu/%zu records %zu  %.0f s\n", k, tasks.size(), (size_t)doneRecs, now() - t0); fflush(stdout); }
                    }
                }
            });
        for (auto& x : th) x.join();
    }
    if (X.emit) fclose(X.emit);
    printf("PHASE2 semantics done in %.1f s\n", now() - t0);
    Stats tot = gst;
    for (auto& s : tst) tot.add(s);
    for (auto& s : fst) tot.add(s);
    if (!files_out.empty()) {
        FILE* f = fopen(files_out.c_str(), "w");
        fprintf(f, "file\tbytes\ttype\tgoal\tR\tU\tM\tselected\tintegrity\trecords\tscelta\ttutte\tfoglia\tleaf_rule\tleaf_db\terrors\n");
        for (int i : order) {
            Cert& c = *all[i];
            Stats s = fst[i];
            for (int j = 0; j < (int)tst.size(); j++) (void)j;
            u64 ldb = 0, ne = 0;
            for (int a = 0; a < 11; a++) for (int b = 0; b < 3; b++) ldb += s.leaf_db[a][b];
            for (int e = 1; e < NCODES; e++) ne += s.errors[e];
            fprintf(f, "%s\t%" PRIu64 "\t%d\t%d\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\t%d\t%d\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\n",
                    c.fname.c_str(), c.size, c.type, c.goal, c.R, c.U, c.M, (int)c.selected, (int)c.integrity_ok, s.records, s.scelta, s.tutte, s.foglia, s.leaf_rule, ldb, ne);
        }
        fclose(f);
    }
    printf("TOTAL records %" PRIu64 " scelta %" PRIu64 " tutte %" PRIu64 " foglia %" PRIu64 " successors_checked %" PRIu64 " exits %" PRIu64 " exits_at_target_root %" PRIu64 " leaf_rule %" PRIu64 " leaf_over5 %" PRIu64 "\n",
           tot.records, tot.scelta, tot.tutte, tot.foglia, tot.succ_checked, tot.exits, tot.exits_root, tot.leaf_rule, tot.leaf_over5);
    for (int n = 0; n <= 10; n++)
        if (tot.leaf_db[n][0] + tot.leaf_db[n][1] + tot.leaf_db[n][2])
            printf("LEAVES pieces %d  V %" PRIu64 " P %" PRIu64 " S %" PRIu64 "\n", n, tot.leaf_db[n][0], tot.leaf_db[n][1], tot.leaf_db[n][2]);
    u64 nerr = 0;
    for (int e = 1; e < NCODES; e++) if (tot.errors[e]) { printf("ERRORS %s %" PRIu64 "\n", CODENAME[e], tot.errors[e]); nerr += tot.errors[e]; }
    for (auto& l : REP.lines) printf("ERR %s\n", l.c_str());
    printf("VERDICT %s  (%.1f s)\n", nerr == 0 ? "NO_DISAGREEMENT" : "DISAGREEMENT", now() - t0);
    return nerr == 0 ? 0 : 1;
}

int main(int argc, char** argv) {
    init_board();
    if (argc < 2) { usage(); return 2; }
    std::string cmd = argv[1];
    if (cmd == "batch") {
        Gen g;
        std::vector<Pos> v;
        char line[4096];
        while (fgets(line, sizeof line, stdin)) {
            std::string s = line;
            while (!s.empty() && (s.back() == '\n' || s.back() == '\r')) s.pop_back();
            if (s.rfind("succ ", 0) != 0) { printf("ERRORE comando\n.\n"); continue; }
            Pos p;
            if (!parse_fen_tolerant(s.substr(5), p)) { printf("ERRORE fen\n.\n"); continue; }
            g.succ(p, v);
            std::vector<std::string> out;
            for (auto& q : v) out.push_back(fen(q));
            std::sort(out.begin(), out.end());
            for (auto& o : out) printf("%s\n", o.c_str());
            printf(".\n");
        }
        return 0;
    }
    if (cmd == "perft" && argc == 4) {
        Pos p;
        if (!parse_fen_tolerant(argv[2], p)) return 2;
        Gen g;
        printf("%" PRIu64 "\n", perft(g, p, atoi(argv[3])));
        return 0;
    }
    if (cmd == "sha" && argc == 3) {
        FILE* f = fopen(argv[2], "rb");
        if (!f) return 2;
        sha::Ctx c;
        static char buf[1 << 20];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0) c.update(buf, n);
        fclose(f);
        u8 d[32];
        c.final(d);
        printf("%s\n", hex(d, 32).c_str());
        return 0;
    }
    if (cmd == "check") return cmd_check(argc, argv);
    usage();
    return 2;
}
