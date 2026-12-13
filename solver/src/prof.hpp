// prof.hpp - optional section timers (docs/worklog/SOLVER_OPTIMISATION.md).
// Compiled in only with -DSOLVER_PROFILE=1 (CMake option SOLVER_PROFILE=ON) or
// -DSOLVER_PROFILE=2 (SOLVER_PROFILE_FINE=ON: also the per-child sections,
// PROF_FINE, whose timers cost more than what they measure: use them only to
// compare the per-child lookups among themselves); otherwise every PROF_SCOPE
// is empty and costs nothing. A scope charges the
// cycles spent in it EXCLUSIVELY of nested scopes (self time), read with rdtsc
// (or clock_gettime off x86), so the recursion of MID does not double count.
// At the end of a job the totals are printed on stderr (prof::report).
#pragma once

#include <cstdint>
#include <cstdio>

#define SOLVER_PROF_SECTIONS(X)                                                                     \
    X(mid)            /* MID bookkeeping: entry, loop control, flags, path push/pop */              \
    X(successori)     /* successor generation, conversion to keys, sort (3.11) */                   \
    X(figli)          /* states of the children (3.5), all of it except nested sections */          \
    X(hash_prefetch)  /* hashes of the children, software prefetch */                               \
    X(figlio_percorso) /* repetition check on the path (4.1) */                                     \
    X(figlio_lemmi)                                                                                 \
    X(figlio_archivio) /* archive lookup of a child */                                              \
    X(figlio_pend)    /* PEND lookup of a child */                                                  \
    X(figlio_tabella) /* table lookup of a child and its state */                                   \
    X(classifica)     /* classification without the database read */                                \
    X(database)       /* database read (egdb_raw lookup) */                                         \
    X(iniz)           /* initial numbers, excluding nested quiescence and DB */                    \
    X(quiete)         /* capture evaluation, excluding its DB reads */                             \
    X(database_iniz)  /* database reads used only by initial numbers */                            \
    X(db_iniz_indice) /* diagnostic prepare: material, rank, slice and prefetch */                 \
    X(db_iniz_decode) /* diagnostic finish: checkpoint, scan and lazy build */                     \
    X(db_iniz_diag)   /* diagnostic bookkeeping, excluded from the read */                         \
    X(chiusura_grafo) /* explicit closure graph construction */                                    \
    X(chiusura_pred)  /* compressed predecessor rows */                                            \
    X(chiusura_np)    /* greatest fixed point */                                                   \
    X(chiusura_pe)    /* least fixed points and archive */                                         \
    X(tabella_ins)    /* table insertion (replacement) */                                           \
    X(numeri)         /* pn/dn of the node, TCA, choice of the child (3.6) */                       \
    X(esito)          /* compute_outcome */                                                         \
    X(uscita)         /* USCITA: PEND discharge / lowering / truncation (3.8) */                    \
    X(archivio_scr)   /* archive writes and their table copies (6.2) */                             \
    X(chiusura)       /* CHIUSURA (4.3.2), all of it except nested sections */                      \
    X(estrazione)     /* extraction, self-check, output */                                          \
    X(apertura_db)    /* opening the database (index parse) */                                      \
    X(altro)          /* everything else (process start, parsing, ...) */

namespace solver::prof {

enum Sec : int {
#define SOLVER_PROF_ENUM(n) n,
    SOLVER_PROF_SECTIONS(SOLVER_PROF_ENUM)
#undef SOLVER_PROF_ENUM
        N_SEC
};

#ifdef SOLVER_PROFILE
std::uint64_t now();
struct State {
    std::uint64_t cyc[N_SEC] = {};
    std::uint64_t calls[N_SEC] = {};
    std::uint64_t last = 0;
    int sp = 0;
    int* stack = nullptr;  // section stack (deep: MID recursion)
    int cap = 0;
};
extern State g;
void grow();
inline void enter(int s) {
    const std::uint64_t t = now();
    g.cyc[g.stack[g.sp]] += t - g.last;
    g.last = t;
    if (g.sp + 1 >= g.cap) grow();
    g.stack[++g.sp] = s;
    ++g.calls[s];
}
inline void leave() {
    const std::uint64_t t = now();
    g.cyc[g.stack[g.sp]] += t - g.last;
    g.last = t;
    --g.sp;
}
struct Scope {
    explicit Scope(int s) { enter(s); }
    ~Scope() { leave(); }
    void next(int s) { leave(); enter(s); }
    Scope(const Scope&) = delete;
    Scope& operator=(const Scope&) = delete;
};
// Prints the table: section, cycles, share, calls, nanoseconds per expansion.
void report(std::FILE* f, std::uint64_t expansions);
#define SOLVER_PROF_CAT2(a, b) a##b
#define SOLVER_PROF_CAT(a, b) SOLVER_PROF_CAT2(a, b)
#define PROF_SCOPE(s) ::solver::prof::Scope SOLVER_PROF_CAT(prof_scope_, __LINE__)(::solver::prof::s)
#define PROF_PHASE(name, s) ::solver::prof::Scope name(::solver::prof::s)
#define PROF_NEXT(name, s) name.next(::solver::prof::s)
#if SOLVER_PROFILE >= 2
#define PROF_FINE(s) PROF_SCOPE(s)
#else
#define PROF_FINE(s) ((void)0)
#endif
#else
inline void report(std::FILE*, std::uint64_t) {}
#define PROF_SCOPE(s) ((void)0)
#define PROF_PHASE(name, s) ((void)0)
#define PROF_NEXT(name, s) ((void)0)
#define PROF_FINE(s) ((void)0)
#endif

}  // namespace solver::prof
