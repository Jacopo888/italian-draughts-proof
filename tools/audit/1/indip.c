/* Independent Italian draughts move generator in C, written by auditor 1 from docs/REGOLE.md only.
 * Same semantics as indip.py; meant for perft (both conventions) and for large differential runs.
 *
 * Usage:
 *   indip perft <fen> <depth>          prints depth, P (distinct successor positions) and S (legal sequences)
 *   indip succ                         reads FENs on stdin, prints "<fen> -> <sorted successor fens>"
 *
 * Board: squares 1..32 as in REGOLE 2.2.  cell values: 0 empty, 1 w man, 2 W king, 3 b man, 4 B king.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define EMPTY 0
#define WM 1
#define WK 2
#define BM 3
#define BK 4

typedef struct { unsigned char c[33]; int stm; /* 0 white, 1 black */ } Pos;

static int nb[33][4];   /* neighbour in direction d: 0 up-left,1 up-right,2 down-left,3 down-right; 0 if none */

static void init_geo(void) {
    static const int dr[4] = {-1, -1, 1, 1}, dc[4] = {-1, 1, -1, 1};
    for (int n = 1; n <= 32; n++) {
        int r = (n - 1) / 4, c = 2 * ((n - 1) % 4) + (r % 2);
        for (int d = 0; d < 4; d++) {
            int rr = r + dr[d], cc = c + dc[d];
            nb[n][d] = (rr >= 0 && rr < 8 && cc >= 0 && cc < 8 && ((rr + cc) % 2 == 0)) ? 4 * rr + cc / 2 + 1 : 0;
        }
    }
}

static int is_white(int p) { return p == WM || p == WK; }
static int is_black(int p) { return p == BM || p == BK; }
static int is_king(int p) { return p == WK || p == BK; }
static int row_of(int n) { return (n - 1) / 4; }

static int own(int p, int stm) { return stm == 0 ? is_white(p) : is_black(p); }
static int enemy(int p, int stm) { return stm == 0 ? is_black(p) : is_white(p); }

/* ---- FEN ---- */
static int parse_fen(const char *s, Pos *p) {
    memset(p, 0, sizeof *p);
    while (*s == ' ' || *s == '"') s++;
    if (*s == 'W') p->stm = 0; else if (*s == 'B') p->stm = 1; else return -1;
    s++;
    while (*s) {
        if (*s != ':') { if (*s == '.' || *s == '"' || *s == '\n' || *s == '\r' || *s == ' ') { s++; continue; } return -1; }
        s++;
        int col;
        if (*s == 'W') col = 0; else if (*s == 'B') col = 1; else return -1;
        s++;
        while (*s && *s != ':' && *s != '.' && *s != '"' && *s != '\n' && *s != '\r' && *s != ' ') {
            int k = 0;
            if (*s == ',') { s++; continue; }
            if (*s == 'K') { k = 1; s++; }
            int n = 0;
            if (*s < '0' || *s > '9') return -1;
            while (*s >= '0' && *s <= '9') n = n * 10 + (*s++ - '0');
            if (n < 1 || n > 32) return -1;
            p->c[n] = col == 0 ? (k ? WK : WM) : (k ? BK : BM);
        }
    }
    return 0;
}

static void to_fen(const Pos *p, char *out) {
    char *o = out;
    o += sprintf(o, "%c:W", p->stm == 0 ? 'W' : 'B');
    int first = 1;
    for (int n = 1; n <= 32; n++) if (is_white(p->c[n])) { o += sprintf(o, "%s%s%d", first ? "" : ",", p->c[n] == WK ? "K" : "", n); first = 0; }
    o += sprintf(o, ":B");
    first = 1;
    for (int n = 1; n <= 32; n++) if (is_black(p->c[n])) { o += sprintf(o, "%s%s%d", first ? "" : ",", p->c[n] == BK ? "K" : "", n); first = 0; }
}

/* ---- captures ---- */
typedef struct {
    int origin, dest, n, king;
    int caps[16];
    /* key: N, Q, D, V (as bit string, first capture = most significant bit) */
} Seq;

#define MAXSEQ 4096
static Seq seqs[MAXSEQ];
static int nseq;

static void dfs(Pos *b, int origin, int king, int cur, int *caps, int ncap, int *capped) {
    int ext = 0;
    if (!king && ncap > 0 && row_of(cur) == (b->stm == 0 ? 0 : 7)) goto leaf;
    for (int d = 0; d < 4; d++) {
        if (!king) { if (b->stm == 0 && d >= 2) continue; if (b->stm == 1 && d < 2) continue; }
        int m = nb[cur][d]; if (!m) continue;
        int t = nb[m][d]; if (!t) continue;
        int q = b->c[m];
        if (!enemy(q, b->stm)) continue;
        if (capped[m]) continue;
        if (!king && is_king(q)) continue;
        if (b->c[t] != EMPTY) continue; /* captured pieces stay on the board until the end */
        ext = 1;
        capped[m] = 1; caps[ncap] = m;
        dfs(b, origin, king, t, caps, ncap + 1, capped);
        capped[m] = 0;
    }
    if (ext) return;
leaf:
    if (ncap == 0) return;
    if (nseq >= MAXSEQ) { fprintf(stderr, "too many sequences\n"); exit(3); }
    Seq *s = &seqs[nseq++];
    s->origin = origin; s->dest = cur; s->n = ncap; s->king = king;
    memcpy(s->caps, caps, ncap * sizeof(int));
}

static void gen_caps(const Pos *p) {
    nseq = 0;
    for (int o = 1; o <= 32; o++) {
        if (!own(p->c[o], p->stm)) continue;
        Pos b = *p;
        int king = is_king(b.c[o]);
        b.c[o] = EMPTY;
        int caps[16], capped[33] = {0};
        dfs(&b, o, king, o, caps, 0, capped);
    }
}

/* compare keys: returns >0 if a better than b */
static int keycmp(const Pos *p, const Seq *a, const Seq *b) {
    if (a->n != b->n) return a->n - b->n;
    if (a->king != b->king) return a->king - b->king;
    int da = 0, db = 0;
    for (int i = 0; i < a->n; i++) { da += is_king(p->c[a->caps[i]]); db += is_king(p->c[b->caps[i]]); }
    if (da != db) return da - db;
    for (int i = 0; i < a->n; i++) {
        int va = is_king(p->c[a->caps[i]]), vb = is_king(p->c[b->caps[i]]);
        if (va != vb) return va - vb;
    }
    return 0;
}

static void apply_seq(const Pos *p, const Seq *s, Pos *q) {
    *q = *p;
    int pc = q->c[s->origin];
    q->c[s->origin] = EMPTY;
    for (int i = 0; i < s->n; i++) q->c[s->caps[i]] = EMPTY;
    if (!s->king && row_of(s->dest) == (p->stm == 0 ? 0 : 7)) pc = (pc == WM) ? WK : BK;
    q->c[s->dest] = pc;
    q->stm = 1 - p->stm;
}

/* key comparison truncated to the first `level` components (1 = N, 2 = N,Q, 3 = N,Q,D, 4 = all) */
static int keycmp_level(const Pos *p, const Seq *a, const Seq *b, int level) {
    if (a->n != b->n) return a->n - b->n;
    if (level < 2) return 0;
    if (a->king != b->king) return a->king - b->king;
    if (level < 3) return 0;
    int da = 0, db = 0;
    for (int i = 0; i < a->n; i++) { da += is_king(p->c[a->caps[i]]); db += is_king(p->c[b->caps[i]]); }
    if (da != db) return da - db;
    if (level < 4) return 0;
    return keycmp(p, a, b);
}
/* statistics: indip_stats[L] = number of capture positions where rule level L (1=R1..4=R4) removed at least one
   successor POSITION that the previous levels kept (level 0 = all complete sequences). */
long indip_stats[5];
static int alt_count;
static void level_stats(const Pos *p, int best) {
    int prev = -1;
    for (int L = 0; L <= 4; L++) {
        Pos tmp[512]; int n = 0;
        for (int i = 0; i < nseq; i++) {
            if (L > 0 && keycmp_level(p, &seqs[i], &seqs[best], L) != 0) continue;
            Pos q; apply_seq(p, &seqs[i], &q);
            int dup = 0;
            for (int j = 0; j < n; j++) if (memcmp(&tmp[j], &q, sizeof q) == 0) { dup = 1; break; }
            if (!dup && n < 512) tmp[n++] = q;
        }
        if (L > 0 && n < prev) indip_stats[L]++;
        if (L == 3) {
            /* alternative reading of R4 (only the index of the first captured king counts): positions kept */
            int fb = -1;
            for (int i = 0; i < seqs[best].n; i++) if (is_king(p->c[seqs[best].caps[i]])) { fb = i; break; }
            Pos alt[512]; int na = 0;
            for (int i = 0; i < nseq; i++) {
                if (keycmp_level(p, &seqs[i], &seqs[best], 3) != 0) continue;
                int fi = -1;
                for (int j = 0; j < seqs[i].n; j++) if (is_king(p->c[seqs[i].caps[j]])) { fi = j; break; }
                if (fi != fb) continue;
                Pos q; apply_seq(p, &seqs[i], &q);
                int dup = 0;
                for (int j = 0; j < na; j++) if (memcmp(&alt[j], &q, sizeof q) == 0) { dup = 1; break; }
                if (!dup && na < 512) alt[na++] = q;
            }
            alt_count = na;
        }
        if (L == 4 && alt_count != n) indip_stats[0]++; /* the two readings of R4 give different successor sets */
        prev = n;
    }
}
int indip_collect_stats = 0;

/* generate successors; returns number of distinct positions in out[], *nseq_legal gets number of legal sequences */
static int successors(const Pos *p, Pos *out, int *nseq_legal) {
    int n = 0;
    gen_caps(p);
    if (nseq > 0) {
        int best = 0;
        for (int i = 1; i < nseq; i++) if (keycmp(p, &seqs[i], &seqs[best]) > 0) best = i;
        if (indip_collect_stats) level_stats(p, best);
        int legal = 0;
        for (int i = 0; i < nseq; i++) {
            if (keycmp(p, &seqs[i], &seqs[best]) != 0) continue;
            legal++;
            Pos q; apply_seq(p, &seqs[i], &q);
            int dup = 0;
            for (int j = 0; j < n; j++) if (memcmp(&out[j], &q, sizeof q) == 0) { dup = 1; break; }
            if (!dup) { if (n >= 256) { fprintf(stderr, "too many successors\n"); exit(3); } out[n++] = q; }
        }
        *nseq_legal = legal;
        return n;
    }
    for (int o = 1; o <= 32; o++) {
        int pc = p->c[o];
        if (!own(pc, p->stm)) continue;
        for (int d = 0; d < 4; d++) {
            if (!is_king(pc)) { if (p->stm == 0 && d >= 2) continue; if (p->stm == 1 && d < 2) continue; }
            int t = nb[o][d]; if (!t || p->c[t] != EMPTY) continue;
            Pos q = *p;
            q.c[o] = EMPTY;
            int np = pc;
            if (!is_king(pc) && row_of(t) == (p->stm == 0 ? 0 : 7)) np = (pc == WM) ? WK : BK;
            q.c[t] = np; q.stm = 1 - p->stm;
            out[n++] = q;
        }
    }
    *nseq_legal = n;
    return n;
}

static void perft(const Pos *p, int depth, uint64_t *P, uint64_t *S) {
    Pos out[256];
    int ns;
    int n = successors(p, out, &ns);
    if (depth == 1) { *P += n; *S += ns; return; }
    /* S convention: each legal sequence is a separate path; sequences with the same result lead to the same subtree,
       so weight by multiplicity. */
    if (n == ns) {
        for (int i = 0; i < n; i++) perft(&out[i], depth - 1, P, S);
    } else {
        /* recompute multiplicities */
        gen_caps(p);
        int best = 0;
        for (int i = 1; i < nseq; i++) if (keycmp(p, &seqs[i], &seqs[best]) > 0) best = i;
        Seq bs = seqs[best];
        int mult[256] = {0};
        Seq local[MAXSEQ]; int nl = nseq; memcpy(local, seqs, nseq * sizeof(Seq));
        for (int i = 0; i < nl; i++) {
            if (keycmp(p, &local[i], &bs) != 0) continue;
            Pos q; apply_seq(p, &local[i], &q);
            for (int j = 0; j < n; j++) if (memcmp(&out[j], &q, sizeof q) == 0) { mult[j]++; break; }
        }
        for (int i = 0; i < n; i++) {
            uint64_t p0 = 0, s0 = 0;
            perft(&out[i], depth - 1, &p0, &s0);
            *P += p0; *S += s0 * (uint64_t)mult[i];
        }
    }
}

static int cmpstr(const void *a, const void *b) { return strcmp(*(char *const *)a, *(char *const *)b); }

/* ---- mask API for the differential harness: bit n-1 = square n ---- */
static void from_masks(uint32_t w, uint32_t b, uint32_t k, int side, Pos *p) {
    memset(p, 0, sizeof *p);
    p->stm = side;
    for (int n = 1; n <= 32; n++) {
        uint32_t bit = (uint32_t)1 << (n - 1);
        if (w & bit) p->c[n] = (k & bit) ? WK : WM;
        else if (b & bit) p->c[n] = (k & bit) ? BK : BM;
    }
}
static void to_masks4(const Pos *p, uint32_t m[4]) {
    m[0] = m[1] = m[2] = 0; m[3] = (uint32_t)p->stm;
    for (int n = 1; n <= 32; n++) {
        uint32_t bit = (uint32_t)1 << (n - 1);
        if (is_white(p->c[n])) m[0] |= bit;
        if (is_black(p->c[n])) m[1] |= bit;
        if (is_king(p->c[n])) m[2] |= bit;
    }
}
static int indip_inited = 0;
/* returns number of distinct successor positions written to out (max 256); *has_cap = 1 if captures exist;
   *nlegal = number of legal sequences (or quiet moves) */
int indip_succ_masks(uint32_t w, uint32_t b, uint32_t k, int side, uint32_t out[][4], int *has_cap, int *nlegal) {
    if (!indip_inited) { init_geo(); indip_inited = 1; }
    Pos p; from_masks(w, b, k, side, &p);
    Pos o[256]; int ns;
    int n = successors(&p, o, &ns);
    gen_caps(&p);
    *has_cap = nseq > 0;
    *nlegal = ns;
    for (int i = 0; i < n; i++) to_masks4(&o[i], out[i]);
    return n;
}
/* fen of a mask position, for reports */
void indip_fen(uint32_t w, uint32_t b, uint32_t k, int side, char *buf) {
    if (!indip_inited) { init_geo(); indip_inited = 1; }
    Pos p; from_masks(w, b, k, side, &p); to_fen(&p, buf);
}

#ifndef INDIP_NO_MAIN
int main(int argc, char **argv) {
    init_geo();
    if (argc >= 4 && !strcmp(argv[1], "perft")) {
        Pos p;
        if (parse_fen(argv[2], &p)) { fprintf(stderr, "bad fen\n"); return 2; }
        int D = atoi(argv[3]);
        for (int d = 1; d <= D; d++) {
            uint64_t P = 0, S = 0;
            perft(&p, d, &P, &S);
            printf("%d P=%llu S=%llu\n", d, (unsigned long long)P, (unsigned long long)S);
            fflush(stdout);
        }
        return 0;
    }
    if (argc >= 2 && !strcmp(argv[1], "succ")) {
        char line[1024];
        while (fgets(line, sizeof line, stdin)) {
            line[strcspn(line, "\r\n")] = 0;
            if (!line[0]) continue;
            Pos p;
            if (parse_fen(line, &p)) { printf("%s -> ERROR\n", line); continue; }
            Pos out[256]; int ns;
            int n = successors(&p, out, &ns);
            static char buf[256][128];
            char *ptr[256];
            for (int i = 0; i < n; i++) { to_fen(&out[i], buf[i]); ptr[i] = buf[i]; }
            qsort(ptr, n, sizeof(char *), cmpstr);
            printf("%s ->", line);
            for (int i = 0; i < n; i++) printf(" %s", ptr[i]);
            printf("\n");
        }
        return 0;
    }
    fprintf(stderr, "usage: indip perft <fen> <depth> | indip succ\n");
    return 2;
}

#endif
