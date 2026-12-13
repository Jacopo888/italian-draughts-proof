/* kr_ospite.c -- Windows host for the Kingsrow Italian engine (docs/worklog/KINGSROW_ON_THE_CLUSTER.md).
 *
 * Loads the UNMODIFIED kr_italian64.dll and exposes it on stdin/stdout with a line protocol.
 * Runs under Wine on the cluster (or natively on Windows).  Uses only the documented interface of
 * CheckerBoard: getmove and enginecommand (same signatures as tools/ordine_mosse/kingsrow_guida.py).
 *
 * Build (inside the container, see wine/cluster/compila_ospite.sh):
 *   x86_64-w64-mingw32-gcc -O2 -Wall -Wextra -mconsole -o kr_ospite.exe kr_ospite.c
 *
 * Usage:   kr_ospite.exe <app folder>
 *   <app folder> contains egdb64.dll and engines\kr_italian64.dll (Windows path, e.g. Z:\kr\app).
 *
 * Start-up, before loading anything:
 *   1. SHA-256 digests of the two files equal to the expected ones (written below), otherwise refusal;
 *   2. working folder = <app>\engines (the engine finds its weights only from there);
 *   3. SetDllDirectory(<app>) (egdb64.dll is imported by kr_italian64.dll), then LoadLibraryEx.
 *
 * Protocol.  One request per line (ASCII, final '\n', '\r' ignored), one reply per line.
 * Every reply starts with "@kr " followed by a JSON object on one line; lines without that
 * prefix (possible Wine messages) must be ignored by the reader.  Engine strings: bytes
 * >= 0x80 and control characters are written as \u00XX (i.e. as latin-1).
 *
 *   at start-up -> {"stato":"pronto","versione":1,"pid":N,"cwd":"..."}
 *                  or {"stato":"errore","motivo":"..."} and exit with code 2
 *   PING        -> {"ok":true,"pong":true,"versione":1}
 *   ENGINECOMMAND <text>
 *               -> {"ok":true,"ritorno":R,"risposta":"..."}       (text truncated to 255 bytes)
 *   GETMOVE <colour> <maxtime> <info> <moreinfo> <64 integers: board[0][0] board[0][1] ... board[7][7]>
 *               -> {"ok":true,"ritorno":R,"str":"...","board":[[8 integers] x 8],
 *                   "mossa":{"jumps":..,"newpiece":..,"oldpiece":..,"from":[x,y],"to":[x,y],
 *                            "path":[[x,y] x 12],"del":[[x,y] x 12],"delpiece":[12 integers]},
 *                   "secondi_ospite":S}
 *   ESCI        -> {"ok":true,"addio":true} and exit with code 0
 *   invalid request -> {"ok":false,"errore":"..."} (the host keeps listening)
 *   unhandled exception (also inside the DLL)
 *               -> {"ok":false,"fatale":true,"errore":"eccezione","codice":"0x...","indirizzo":"0x..."}
 *                  and exit with code 3
 *   end of input (EOF) -> exit with code 0, no reply.
 *
 * The program writes no files, opens no network connection, creates no windows.
 */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define VERSIONE_PROTOCOLLO 1

/* Expected digests.  The tests (test_kingsrow.py) build a variant with the digests of the fake
 * DLLs; the cluster executable is built WITHOUT these -D. */
#ifndef KR_ATTESO_KR
#define KR_ATTESO_KR "91fbbd16ce36c2997493318b3ee9872bd564930d3fd6c2586d1bb82442e05de3"
#endif
#ifndef KR_ATTESO_EGDB
#define KR_ATTESO_EGDB "eb3dadda930cd4215f8c658c1683bbecd38391953aacfd2ff2c39f40b7d772f3"
#endif

/* ------------------------------------------------------------ CheckerBoard interface (x64) */

typedef struct {
    int x, y;
} coor;

typedef struct {
    int jumps, newpiece, oldpiece;
    coor from, to;
    coor path[12];
    coor del[12];
    int delpiece[12];
} CBmove;

/* int getmove(int board[8][8], int color, double maxtime, char str[1024], int *playnow,
 *             int info, int moreinfo, struct CBmove *move);
 * int enginecommand(char str[256], char reply[1024]);
 * On x64 there is a single calling convention (WINAPI/__stdcall are ignored). */
typedef int (*getmove_t)(int board[8][8], int color, double maxtime, char str[1024], int *playnow, int info,
                         int moreinfo, CBmove *move);
typedef int (*enginecommand_t)(char str[256], char reply[1024]);

static getmove_t gm;
static enginecommand_t ec;

/* ------------------------------------------------------------ output: one line per reply */

static void inizio(void) { fputs("@kr {", stdout); }

static void fine(void) {
    fputs("}\n", stdout);
    fflush(stdout);
}

static void stringa(const char *s) {
    const unsigned char *p = (const unsigned char *)s;
    putchar('"');
    for (; *p; p++) {
        unsigned c = *p;
        if (c == '"' || c == '\\') {
            putchar('\\');
            putchar((int)c);
        } else if (c < 0x20 || c >= 0x7f) {
            printf("\\u%04x", c);
        } else {
            putchar((int)c);
        }
    }
    putchar('"');
}

static void campo_s(const char *nome, const char *v, int primo) {
    printf("%s\"%s\":", primo ? "" : ",", nome);
    stringa(v);
}

static void errore(const char *motivo) {
    inizio();
    printf("\"ok\":false,");
    campo_s("errore", motivo, 1);
    fine();
}

static void rifiuto(const char *motivo) {
    inizio();
    printf("\"stato\":\"errore\",");
    campo_s("motivo", motivo, 1);
    fine();
}

/* Any unhandled exception (also in the DLL): one line, then exit.  Never a silent crash. */
static LONG WINAPI filtro(EXCEPTION_POINTERS *e) {
    char buf[64];
    inizio();
    printf("\"ok\":false,\"fatale\":true,\"errore\":\"eccezione\",");
    snprintf(buf, sizeof buf, "0x%08lx", (unsigned long)e->ExceptionRecord->ExceptionCode);
    campo_s("codice", buf, 1);
    snprintf(buf, sizeof buf, "%p", e->ExceptionRecord->ExceptionAddress);
    campo_s("indirizzo", buf, 0);
    fine();
    ExitProcess(3);
    return EXCEPTION_EXECUTE_HANDLER;
}

/* ------------------------------------------------------------ SHA-256 (FIPS 180-4) */

typedef struct {
    uint32_t h[8];
    uint64_t n;
    unsigned char b[64];
    size_t k;
} sha256;

static const uint32_t K256[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha_blocco(sha256 *s, const unsigned char *p) {
    uint32_t w[64], a, b, c, d, e, f, g, h;
    int i;
    for (i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (i = 16; i < 64; i++) {
        uint32_t s0 = ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = s->h[0], b = s->h[1], c = s->h[2], d = s->h[3], e = s->h[4], f = s->h[5], g = s->h[6], h = s->h[7];
    for (i = 0; i < 64; i++) {
        uint32_t t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i];
        uint32_t t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g, g = f, f = e, e = d + t1, d = c, c = b, b = a, a = t1 + t2;
    }
    s->h[0] += a, s->h[1] += b, s->h[2] += c, s->h[3] += d;
    s->h[4] += e, s->h[5] += f, s->h[6] += g, s->h[7] += h;
}

static void sha_inizio(sha256 *s) {
    static const uint32_t h0[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                   0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    memcpy(s->h, h0, sizeof h0);
    s->n = 0;
    s->k = 0;
}

static void sha_dati(sha256 *s, const unsigned char *p, size_t n) {
    s->n += n;
    while (n--) {
        s->b[s->k++] = *p++;
        if (s->k == 64) {
            sha_blocco(s, s->b);
            s->k = 0;
        }
    }
}

static void sha_fine(sha256 *s, char esa[65]) {
    uint64_t bit = s->n * 8;
    unsigned char uno = 0x80, zero = 0, lun[8];
    int i;
    sha_dati(s, &uno, 1);
    while (s->k != 56)
        sha_dati(s, &zero, 1);
    for (i = 0; i < 8; i++)
        lun[i] = (unsigned char)(bit >> (56 - 8 * i));
    sha_dati(s, lun, 8);
    for (i = 0; i < 8; i++)
        snprintf(esa + 8 * i, 9, "%08x", (unsigned)s->h[i]);
    esa[64] = 0;
}

/* 0 if the file has the expected digest; otherwise writes the reason into motivo[]. */
static int controlla(const char *percorso, const char *atteso, char *motivo, size_t nm) {
    static unsigned char buf[1 << 16];
    char esa[65];
    sha256 s;
    size_t n;
    FILE *f = fopen(percorso, "rb");
    if (!f) {
        snprintf(motivo, nm, "manca %s", percorso);
        return 1;
    }
    sha_inizio(&s);
    while ((n = fread(buf, 1, sizeof buf, f)) > 0)
        sha_dati(&s, buf, n);
    fclose(f);
    sha_fine(&s, esa);
    if (strcmp(esa, atteso) != 0) {
        snprintf(motivo, nm, "impronta diversa per %s: %s invece di %s", percorso, esa, atteso);
        return 1;
    }
    return 0;
}

/* ------------------------------------------------------------ requests */

static double adesso(void) {
    static LARGE_INTEGER fr;
    LARGE_INTEGER t;
    if (!fr.QuadPart)
        QueryPerformanceFrequency(&fr);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)fr.QuadPart;
}

static void fai_comando(const char *testo) {
    char cmd[256], reply[1024];
    int r;
    size_t n = strlen(testo);
    memset(cmd, 0, sizeof cmd);
    memset(reply, 0, sizeof reply);
    memcpy(cmd, testo, n < 255 ? n : 255);
    r = ec(cmd, reply);
    reply[1023] = 0;
    inizio();
    printf("\"ok\":true,\"ritorno\":%d,", r);
    campo_s("risposta", reply, 1);
    fine();
}

static void coppia(coor c) { printf("[%d,%d]", c.x, c.y); }

static void fai_mossa(const char *resto) {
    int board[8][8], colore, info, moreinfo, playnow = 0, r, i, j;
    double maxtime, t0, t1;
    char str[1024], *fine_n;
    const char *p = resto;
    long v;
    CBmove mv;

    colore = (int)strtol(p, &fine_n, 10);
    if (fine_n == p) {
        errore("GETMOVE: colore mancante");
        return;
    }
    p = fine_n;
    maxtime = strtod(p, &fine_n);
    if (fine_n == p) {
        errore("GETMOVE: maxtime mancante");
        return;
    }
    p = fine_n;
    info = (int)strtol(p, &fine_n, 10);
    if (fine_n == p) {
        errore("GETMOVE: info mancante");
        return;
    }
    p = fine_n;
    moreinfo = (int)strtol(p, &fine_n, 10);
    if (fine_n == p) {
        errore("GETMOVE: moreinfo mancante");
        return;
    }
    p = fine_n;
    for (i = 0; i < 8; i++)
        for (j = 0; j < 8; j++) {
            v = strtol(p, &fine_n, 10);
            if (fine_n == p) {
                errore("GETMOVE: servono 64 interi per la damiera");
                return;
            }
            board[i][j] = (int)v;
            p = fine_n;
        }
    while (*p == ' ' || *p == '\t')
        p++;
    if (*p) {
        errore("GETMOVE: testo in piu' dopo la damiera");
        return;
    }
    memset(str, 0, sizeof str);
    memset(&mv, 0, sizeof mv);
    t0 = adesso();
    r = gm(board, colore, maxtime, str, &playnow, info, moreinfo, &mv);
    t1 = adesso();
    str[1023] = 0;
    inizio();
    printf("\"ok\":true,\"ritorno\":%d,", r);
    campo_s("str", str, 1);
    printf(",\"board\":[");
    for (i = 0; i < 8; i++) {
        printf("%s[", i ? "," : "");
        for (j = 0; j < 8; j++)
            printf("%s%d", j ? "," : "", board[i][j]);
        putchar(']');
    }
    printf("],\"mossa\":{\"jumps\":%d,\"newpiece\":%d,\"oldpiece\":%d,\"from\":", mv.jumps, mv.newpiece,
           mv.oldpiece);
    coppia(mv.from);
    printf(",\"to\":");
    coppia(mv.to);
    printf(",\"path\":[");
    for (i = 0; i < 12; i++) {
        if (i)
            putchar(',');
        coppia(mv.path[i]);
    }
    printf("],\"del\":[");
    for (i = 0; i < 12; i++) {
        if (i)
            putchar(',');
        coppia(mv.del[i]);
    }
    printf("],\"delpiece\":[");
    for (i = 0; i < 12; i++)
        printf("%s%d", i ? "," : "", mv.delpiece[i]);
    printf("]},\"secondi_ospite\":%.6f", t1 - t0);
    fine();
}

/* ------------------------------------------------------------ start-up */

int main(int argc, char **argv) {
    static char riga[8192];
    char kr[MAX_PATH * 2], egdb[MAX_PATH * 2], eng[MAX_PATH * 2], motivo[1024], cwd[MAX_PATH * 2];
    HMODULE h;
    size_t n;

    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    SetUnhandledExceptionFilter(filtro);

    if (argc != 2) {
        rifiuto("uso: kr_ospite.exe <cartella app con egdb64.dll e engines\\kr_italian64.dll>");
        return 2;
    }
    n = strlen(argv[1]);
    if (n == 0 || n > MAX_PATH) {
        rifiuto("cartella app non valida");
        return 2;
    }
    snprintf(egdb, sizeof egdb, "%s\\egdb64.dll", argv[1]);
    snprintf(eng, sizeof eng, "%s\\engines", argv[1]);
    snprintf(kr, sizeof kr, "%s\\engines\\kr_italian64.dll", argv[1]);

    /* 1. digests, before loading anything */
    if (controlla(egdb, KR_ATTESO_EGDB, motivo, sizeof motivo) || controlla(kr, KR_ATTESO_KR, motivo, sizeof motivo)) {
        rifiuto(motivo);
        return 2;
    }
    /* 2. working folder: the engine's */
    if (!SetCurrentDirectoryA(eng)) {
        snprintf(motivo, sizeof motivo, "SetCurrentDirectory(%s) fallita, errore %lu", eng, GetLastError());
        rifiuto(motivo);
        return 2;
    }
    /* 3. loading */
    SetDllDirectoryA(argv[1]);
    h = LoadLibraryExA(kr, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!h) {
        snprintf(motivo, sizeof motivo, "LoadLibrary(%s) fallita, errore %lu", kr, GetLastError());
        rifiuto(motivo);
        return 2;
    }
    gm = (getmove_t)(void (*)(void))GetProcAddress(h, "getmove");
    ec = (enginecommand_t)(void (*)(void))GetProcAddress(h, "enginecommand");
    if (!gm || !ec) {
        rifiuto("la DLL non esporta getmove ed enginecommand");
        return 2;
    }
    GetCurrentDirectoryA(sizeof cwd, cwd);
    inizio();
    printf("\"stato\":\"pronto\",\"versione\":%d,\"pid\":%lu,", VERSIONE_PROTOCOLLO, GetCurrentProcessId());
    campo_s("cwd", cwd, 1);
    fine();

    while (fgets(riga, sizeof riga, stdin)) {
        n = strlen(riga);
        if (n && riga[n - 1] != '\n' && !feof(stdin)) {
            int c;
            while ((c = getchar()) != EOF && c != '\n')
                ;
            errore("riga troppo lunga");
            continue;
        }
        while (n && (riga[n - 1] == '\n' || riga[n - 1] == '\r'))
            riga[--n] = 0;
        if (strncmp(riga, "ENGINECOMMAND ", 14) == 0) {
            fai_comando(riga + 14);
        } else if (strncmp(riga, "GETMOVE ", 8) == 0) {
            fai_mossa(riga + 8);
        } else if (strcmp(riga, "PING") == 0) {
            inizio();
            printf("\"ok\":true,\"pong\":true,\"versione\":%d", VERSIONE_PROTOCOLLO);
            fine();
        } else if (strcmp(riga, "ESCI") == 0) {
            inizio();
            printf("\"ok\":true,\"addio\":true");
            fine();
            ExitProcess(0);
        } else {
            errore("richiesta sconosciuta");
        }
    }
    fflush(stdout);
    ExitProcess(0);
    return 0;
}
