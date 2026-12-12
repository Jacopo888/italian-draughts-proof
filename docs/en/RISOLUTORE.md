> English translation of docs/RISOLUTORE.md as of commit c3577c1. The Italian original is the authoritative text.

# Basic solver (worker `solver/`) — specification

Status: draft 1 with the errata of section 13 (after the basic solver), phase 4 of `docs/DESIGN.md`. Date: 2026-11-13.

This document is enough to write the **basic solver** (the worker of DESIGN 4.5), its fast access to the database, its tests and the **minimal manager** of phase 4. It is overridden, in this order, by `docs/DESIGN.md`, `docs/CERTIFICATI.md` and `docs/SCANSIONE.md`. Where these leave room, the choices made here are marked **[S*n*]** and listed in 12.1; the departures from and interpretations of DESIGN are in 12.2.

The document contains no code. The forms "must", "must not", "may" are binding. The pseudocode is normative in behaviour, not in form.

---

## 0. Conventions and sources

- W = White, B = Black, X the player of the goal G_X (DESIGN 2.2), Y their opponent. Values V/P/S for the side to move (CERTIFICATI 0).
- The search for G_X is an AND/OR graph: **OR nodes** are those with X to move, **AND nodes** those with Y to move. "Proved" = NON_PERDE ("does not lose": G_X holds), "disproved" = PERDE ("loses": G_X does not hold). pn/dn = proof/disproof numbers in Allis's sense.
- `succ(q)`, `non_perde_X`, `perde_X`, `foglia(q)`, records `scelta`/`tutte`/`foglia` ("choice"/"all"/"leaf"), exits, references, ranks: as in CERTIFICATI 1–5.
- d(n) = depth of a node on the current path of the search (root of the job: 0).

Literature (files in `papers/`, cited with page or section):

| Tag | Work | File |
|---|---|---|
| [PL07] | Pawlewicz, Lew, "Improving Depth-first PN-Search: 1+ε Trick", CG 2006 | `pawlewicz2007_eps.txt` |
| [KM04] | Kishimoto, Müller, "A General Solution to the Graph History Interaction Problem", AAAI-04, pp. 644–649 | `kishimoto2004_ghi_aaai.txt` |
| [K05] | Kishimoto, PhD thesis, Alberta 2005 | `kishimoto2005_thesis.txt` |
| [K10] | Kishimoto, "Dealing with Infinite Loops, Underestimation, and Overestimation of Depth-First Proof-Number Search", AAAI-10, pp. 108–113 | `kishimoto2010_tca_snda.txt` |
| [S12] | Kishimoto, Winands, Müller, Saito, "Game-Tree Search Using Proof Numbers: The First Twenty Years", ICGA J. 35(3), 2012 | `survey2012_pn20years.txt` |
| [S05] | Schaeffer et al., "Solving Checkers", IJCAI 2005 | `schaeffer2005_ijcai.txt` |
| [S07] | Schaeffer et al., "Checkers Is Solved", Science 317, 2007 | `schaeffer2007_science.txt` |
| [Ka10] | Kaneko, "Parallel Depth First Proof Number Search", AAAI-10 | `kaneko2010_pdfpn.txt` |

The completeness result for df-pn with TCA attributed to Franz et al. (IJCAI 2022) by the review (point 11) **is not in `papers/`** and DESIGN 8 point 5 still lists it as to be checked. This document does not use it: the guarantee of progress on cycles (4.3) is proved here, with a mechanism of its own.

---

## 1. Scope

### 1.1 What it does

The solver receives a position, a goal G_X, a budget and a set of lemmas; it searches with serial df-pn for a proof or a refutation of G_X; it returns an outcome and, when the outcome is certain, a **certificate** in the format of CERTIFICATI 5 that `dama_verify cert` must accept.

### 1.2 Required properties, in order of priority

1. **Correctness.** Every certificate produced is valid; no hint enters a certificate; no conditional result leaves the job. The solver is not trusted (DESIGN 2.4): the correctness of the proof is decided by `dama_verify`. A rejected certificate is a solver bug to be fixed, not a case to be tolerated.
2. **Termination** of every call within the budget (2.4), always; **completeness** on finite graphs with enough memory (4.3).
3. Complete **instrumentation** from day one (section 9), so that the laboratory of phase 5 starts from measurements.
4. **Reproducibility**: with the same configuration and with a budget in expansions, repeated runs give the same outcome, the same counters and the same certificate byte for byte.
5. Speed is **not** a goal of the basic solver. Every optimization that complicates the invariants of 4.4 belongs to the laboratory.

### 1.3 What is left out, on purpose

| Excluded | Where it goes |
|---|---|
| Parallelism (threads, parallel df-pn [Ka10], SPDFPN, job-level) | phase 5 |
| Corrections of overestimation on DAGs (SNDA, WPNS, [K10] pp. 110–111; [S12] §6.1) | phase 5 |
| Heuristic initialization of the numbers (a hook is left, 3.4), df-pn+, edge costs [Ka10] | phase 5 |
| Kishimoto–Müller GHI solution with twin entries and simulation [KM04] | not needed here: 4.1 explains why |
| Colour canonicalization in the table (section 7) | phase 5, with the tests of 7.2 |
| Database cache, re-encoding, prefetch | phase 5 (fast `egdb/`) |
| PN², DeepPN, EWS, focused df-pn, auxiliary searches | phase 5 |
| Archive eviction policies during a job (6.3) | phase 5 |
| Jobs with external hypotheses, certificates with an exit towards the root of the job | extension (DESIGN 4.5; question 12.4 D6) |
| Full manager (MF-VE selection, PBS, NUMA, several nodes) | phase 6 |

### 1.4 Modules and dependencies

- `solver/`: solver library, executable `dama_solver`, elementary comparison solver (10.5), tests.
- `egdb/`: fast access to the database for the search (section 8). Not trusted.
- The solver links `core/` (moves) and `egdb_raw/` (raw reading, already trusted and linkable by anyone). It does **not** link `verify/` or `ref/`: it uses them only as external processes in the tests and in the manager (DESIGN 4.2: the separation is intended).
- C++20, standard library only, buildable with g++ 13.3 and g++ 15 (DESIGN 3.3).

---

## 2. Interface

### 2.1 The call

```
risolvi(sessione, radice p, obiettivo X, budget B, lemmi L) → Risultato
```

- A **session** contains configuration (2.8), instance (8.1), transposition table (section 5), witness archive (section 6) and loaded lemmas. A call uses and enriches the table and archive of its session. The executable creates a new session for every job; the tests may make several calls in the same session (for example 4.6, case 1, step 6).
- **Self-contained job** (DESIGN 4.5): no history from the global root, no external hypothesis. The search path starts empty at every call.
- Sessions with different goals share neither table nor archive (section 7).

### 2.2 Outcomes

| Outcome | Meaning | Attachments |
|---|---|---|
| `NON_PERDE` | G_X holds | NON_PERDE certificate with root p (6.4) |
| `PERDE` | G_X does not hold, proved on valid bases (positions without moves, leaves with certified loss, PERDE lemmas) | PERDE certificate with ranks (6.5) |
| `PERDE_INDIZIO` | the refutation found rests on at least one non-certified loss label of the database | no certificate; list of the hint leaves used (best effort, 2.6) |
| `IGNOTO` | none of the three | reason (2.4, 6.6, 6.8), per-child data (2.6) |

With respect to the three states of DESIGN 2.2, `PERDE_INDIZIO` ("loses, by hint") is an **IGNOTO** ("unknown") state (no certificate) with one more piece of information for the manager; in files and types it is distinct from `PERDE` and from `IGNOTO` so that it cannot be confused with either (DESIGN 2.3, second point; review, answer 2).

In every outcome the result also contains the statistics (section 9) and the full configuration (9.5).

### 2.3 Treatment modes for loss labels

A valid database leaf with `perde_X` true and `sconfitta_certificata` false (always so for Kingsrow, CERTIFICATI D6) is treated in one of two ways, fixed for the whole call **[S1]**:

- **`indizi`** ("hints", default): the leaf is a **hint terminal** (disproved, hint type). It serves the draw scenario: a refutation based on hints tells the manager "this line is probably lost for X" without claiming to prove it. A wrong hint can only lose completeness (DESIGN 2.3).
- **`certo`** ("certain"): the leaf is an **ordinary internal node**, expanded with its moves like a position outside the domain. It serves to obtain `PERDE` certified down to positions without moves (set A, 10.3; "win" branch of the project). In this mode `PERDE_INDIZIO` cannot occur.

The `non_perde_X` leaves are proved terminals in both modes (under the coherence premise, CERTIFICATI 3.4). The `perde_X` leaves with `sconfitta_certificata` true (only abstract graphs and fake tables, today) are certain disproved terminals in both.

Option `certifica_perde` (default no): in `indizi` mode, if the root comes out `PERDE_INDIZIO` and budget remains, the search is relaunched on the same session in `certo` mode with the remaining budget. On the switch to `certo` all `INDIZIO` entries of the table are removed (in `certo` `stato` cannot return `CONF(indizio)`, 3.10); the certain NON_PERDE and PERDE records of the archive stay, because they hold in both modes (13, decision 6).

### 2.4 Budget

The budget is a tuple of limits; **at least one of `max_espansioni` and `max_secondi` must be finite**, otherwise the call is rejected as a usage error (termination with a bounded table depends on the budget, 4.3.4).

| Field | Exact definition |
|---|---|
| `max_espansioni` | maximum number of **expansions** of the search phase. An expansion is a generation of the list of successors of a non-terminal position done by `MID` (3.7) or by the forced expansion of the closure (4.3). Every activation counts 1, even if the position had already been expanded (re-expansion). The classifications of the children (3.5) are not expansions and are counted separately. The check happens at every expansion: the limit is exact and reproducible |
| `max_secondi` | real time (monotonic clock) from the start of `risolvi` to the end of the search phase. Checked every 1024 expansions, every 1024 iterations of the loop of `MID` (counted across all activations) and every 1024 nodes visited by the closure: no loop of the solver can run long without looking at the clock, even without expansions (13, decision 3). Not reproducible |
| `max_attivazioni` | optional, off by default: maximum number of activations of `MID` (calls, including those that end on a terminal without expanding). Exceeded: `INTERRUZIONE(budget_attivazioni)`. It is a hard ceiling against unforeseen cycles of activations without expansions (13, decision 3); with a budget in expansions and activations only, the result stays reproducible |
| `max_espansioni_estrazione`, `max_secondi_estrazione` | separate budget for the supplementary searches of extraction (6.6) and for the final closure (4.3.3). Defaults: 10 % of the search budget, at least 10^4 expansions |
| `max_secondi_totali` | limit on everything (search, closures, extraction, writing, self-verification) |
| `mib_tabella` | **fixed** size of the transposition table, allocated at start-up (5.5) |
| `mib_archivio` | limit on the memory of the archive (6.1) |
| `max_pendenti` | maximum number of elements in PEND (4.4) |
| `max_nodi_chiusura` | maximum number of nodes of the explicit graph built by the closure (4.3); default: unlimited up to `mib_archivio` |
| `memoria_dichiarata` | memory that the job declares to the manager. At start-up the solver checks that table + archive + pending + database index + estimated margin do not exceed it; if they do, it rejects the configuration (DESIGN 3.1: OpenPBS does not confine memory) |

When a limit is reached the search stops at a clean point (3.9): every activation on the path exits as "not solved" (3.8). The outcome is `IGNOTO` with reason `budget_espansioni`, `budget_tempo`, `archivio_pieno` or `pendenti_pieni`, unless the final closure (4.3.3) solves the root. Per-child data and certificates of the solved children (6.9) are produced anyway, within the extraction budget.

### 2.5 Lemmas

A lemma is an unconditional result already verified (CERTIFICATI 4.5): (type, goal, node) plus the digest of a certificate C, with the node in N(C) and the closure of C verified. Input file:

```
LEMMI 1
lemma <NON_PERDE|PERDE> <W|B> <nodo> sha256:<impronta di C> <tipo di C> <obiettivo di C> <radice di C>
...
fine
```

`<nodo>` and `<radice di C>` as in CERTIFICATI 5.3 (canonical FEN or id). The files of the cited certificates are in a folder `--pacchetto-lemmi`. The solver does **not** verify the lemmas: that is the task of whoever supplies them (the manager, 11); a false lemma produces a certificate that the checker rejects.

**Lemma on the root.** A lemma whose node is the root of the job **is ignored**: the root is searched normally. A certificate cannot have the root as an exit (the root must have a record, CERTIFICATI 2.5, `E_RADICE_ASSENTE`); whoever already has the lemma of the root does not need the job (13, decision 2). The type and goal that determine the effect of a lemma (table below) are those of the cited certificate C; a line whose type/goal is not implied by those of C is a usage error.

Use in a job for G_X (CERTIFICATI 4.2):

| Lemma | Effect in the search | In the certificate |
|---|---|---|
| NON_PERDE for G_X | proved terminal | `uscita` (exit) towards C (only in NON_PERDE certificates) |
| PERDE for G_Y | proved terminal (X wins, so does not lose) | `uscita` towards C (only in NON_PERDE certificates) |
| PERDE for G_X | certain disproved terminal, rank −1 (6.5) | `uscita` towards C (only in PERDE certificates) |
| NON_PERDE for G_Y | ignored | — |

### 2.6 Per-child data

Answers the review, point 10: the manager receives distinct data for the children actually explored, not just the numbers of the root. For every successor c of the root (in the order of 3.11), and, if `profondita_dati` = 2, for every successor of the children:

| Field | Content |
|---|---|
| `nodo` | canonical FEN (or id) |
| `classe` | `SENZA_MOSSE`, `FOGLIA <V|P|S> <cert|-|>`, `NON_FOGLIA <motivo>` (8.2), `LEMMA`, or `-` if never classified |
| `stato` | `DIMOSTRATO` (unconditional), `CONFUTATO` (certain), `INDIZIO`, `APERTO`, `NON_VISITATO` |
| `certificato` | digest of the certificate extracted for c (6.9), if `stato` is `DIMOSTRATO`/`CONFUTATO` and the option `certificati_figli` is active; otherwise `-` |
| `pn`, `dn` | last values in the table, in the units of this job (initialization of 3.4) |
| `md` | minimum distance (4.2) |
| `espansioni` | expansions done while c was on the path (sum over all activations) |
| `visite` | number of activations of c |
| `ripetizione_radice` | 1 if at least once c was proved **conditionally on the root** (result with cond = 0, 4.4): "c is NON_PERDE if the root is". Information for the manager, with no proof value |

For the root itself: `pn`, `dn`, `espansioni`. For `PERDE_INDIZIO` the list of hint leaves reachable by following the witnesses in the table is added (best effort: the entries may have been replaced).

### 2.7 Statistics

Section 9. They are returned in every outcome, `IGNOTO` included.

### 2.8 Executable, files and configuration

```
dama_solver risolvi --obiettivo <W|B> (--fen <FEN> | --grafo <file> --radice <id>)
             [--db kingsrow2 <cartella> | --db finta <file>] [--ablazione <k>]
             [--modo indizi|certo] [--certifica-perde]
             [--lemmi <file> --pacchetto-lemmi <cartella>]
             [--max-espansioni N] [--max-secondi S] [--max-secondi-totali S]
             [--max-espansioni-estrazione N] [--max-secondi-estrazione S]
             [--mib-tabella M] [--mib-archivio M] [--max-pendenti N] [--max-nodi-chiusura N]
             [--memoria-dichiarata M] [--max-attivazioni N] [--max-profondita N]
             [--epsilon <a>/<b>] [--valutazione immediata|differita] [--tca si|no]
             [--guardia L] [--espansioni-forzate Q] [--chiusura-finale si|no]
             [--certificati-figli] [--profondita-dati 1|2] [--formato testo|binario|auto]
             [--controlli-interni] --uscita <cartella>
```

In the output folder:

| File | Content |
|---|---|
| `esito.txt` | `ESITO-RISOLUTORE 1`, `radice`, `obiettivo`, `modo`, `esito <...>`, `motivo <...>` (if `IGNOTO`), `certificato <file> sha256 <hex> record <n> uscite <u> formato <testo|binario>`, `autoverifica OK|FALLITA <dettaglio>`, `impronta <SHA-256 dei byte precedenti>` |
| `certificato.txt` or `.bin` | the certificate (6.7) |
| `figli.txt` | per-child data (2.6), one line per node, `chiave valore` separated by spaces |
| `figli/<impronta>.txt|.bin` | certificates of the children (6.9) |
| `statistiche.txt` | section 9 |
| `configurazione.txt` | 9.5 |
| `indizio.txt` | only for `PERDE_INDIZIO`: hint leaves and principal variation |

Every file is written as `<nome>.tmp`, synced and renamed. Exit codes: 0 certain outcome (`NON_PERDE`, `PERDE`), 4 `PERDE_INDIZIO` or `IGNOTO`, 2 usage error, 3 internal error (including failed self-verification, 6.8).

Default values of the **reference configuration**: `modo indizi`, `epsilon 0/1`, `valutazione immediata`, `tca si`, `guardia 10^4`, `espansioni-forzate 64`, `chiusura-finale si`, `profondita-dati 1`, `formato auto` (text up to 10^6 records, then binary). L and Q are **laboratory parameters** (DESIGN, phase 5), to be tuned on measurements; the values here are only the starting point (13, decision 5). `max-profondita 100000`; `max-attivazioni` off.

### Clarifications after the continuation of jobs

`docs/CONTINUAZIONE_DEI_LAVORI.md` makes it possible to continue a job stopped at the end of its budget instead of restarting it. The sentences of 2.1, 2.4 and 2.8 are made precise as follows; no rule of the search (sections 3–6) changes.

| # | Clarification | Reason |
|---|---|---|
| L1 | 2.1: «the executable creates a new session for every job» holds for `risolvi` and for the `lavoro` request of `servizio`. With the `sessione` request a job that exhausts `max_espansioni` stays **suspended** at the exact point of the budget check (no exit from the activations, no extraction); a child process, spawned at that point, performs the interruption of 3.9 and writes the files of the job. The `continua` request raises the budget of the same session: the job proceeds from there and gives the same files as the job run from scratch with the larger budget | Every attempt restarted from zero: with doubled budgets about half of the work was redone (GESTORE_PER_IL_PILOTA §12, request 1) |
| L2 | 2.4: apart from the stopping point, the budget in expansions determines only the extraction budget (10 %), which is recomputed when the job continues. `mib_tabella` (with `--mib-tabella-max`) and large pages follow `--espansioni-tabella` if given (budget for which the table is sized), otherwise `max_espansioni` | For a continued job to be, expansion by expansion, the job from scratch, nothing in the search may read the budget at start-up |
| L3 | 2.8: new line `espansioni_tabella N` in `configurazione.txt`, only with the option | Old files stay the same |
| L4 | 3.9: suspension is not a new outcome: the suspended attempt ends `IGNOTO budget_espansioni` (or solved by the final closure) like a job with that budget; the suspended session writes nothing and trusts nothing | The files of an attempt do not depend on whether the session remains or not |

---

## 3. The search

### 3.1 Classification and terminals

Every position is classified with `classifica(q)` (8.2), which returns `SENZA_MOSSE` ("no moves"), `FOGLIA(v, cert)` ("leaf") or `NON_FOGLIA(motivo)` ("not a leaf", with reason). Classification is a pure function: it can be recomputed at will (5.4). In order of precedence:

| Case | Initial state in the graph for G_X |
|---|---|
| `SENZA_MOSSE`, X to move | **certain disproved** terminal, rank 0 (X to move without moves loses; rule, never database: DESIGN 2.2, CERTIFICATI D3) |
| `SENZA_MOSSE`, Y to move | **proved** terminal |
| usable lemma (2.5) | proved or certain disproved terminal, as in 2.5 |
| `FOGLIA(v, ·)` with `non_perde_X` | **proved** terminal (`foglia` record) |
| `FOGLIA(v, sì)` with `perde_X` | **certain disproved** terminal, rank 0 (`foglia` record) |
| `FOGLIA(v, no)` with `perde_X` | `indizi` mode: **hint** terminal; `certo` mode: internal node |
| `NON_FOGLIA(·)` | internal node (positions outside the domain are never leaves: DESIGN 2.5, SCANSIONE 1.1) |

### 3.2 States that the search assigns to a node

| State | (pn, dn) | Where it lives |
|---|---|---|
| `DIM(∞)` — unconditionally proved | (0, INF) | archive (6), terminals, lemmas |
| `DIM(j)` — proved **conditionally** on the ancestors of depth ≥ j of the current path | (0, INF) | path (repetition) or PEND (4.4) |
| `CONF(certo, r)` — disproved on valid bases, rank r | (INF, 0) | archive, terminals, lemmas |
| `CONF(indizio)` — disproved using at least one hint terminal | (INF, 0) | table (state `INDIZIO`) |
| `APERTO(p, q, md)` | (p, q) | table, or initial values if the node is not in the table |

A `DIM(j)` with finite j is never written in the table or in the archive as proved (4.5).

### 3.3 Arithmetic

- pn, dn and thresholds are 64-bit unsigned integers. **INF** = 2^63 means "infinite" (solved node); **MAXF** = 2^62 is the largest finite value.
- Saturated sum: `a ⊕ b` = INF if a or b is INF, otherwise min(a + b, MAXF). A sum of finite values never becomes INF. Every saturation increments the counter `saturazioni` (9.1). [K10] p. 112 reports the case of root numbers beyond the value used as ∞ with 32-bit integers; the separation between MAXF and INF at 64 bits avoids it **[S2]**.
- `x + 1` with x ≤ MAXF is exact (≤ MAXF + 1 < INF). Thresholds can take values from 0 to MAXF + 1, or INF.
- Threshold differences (`th − v + w` in 3.6): if th = INF the result is INF; otherwise it is computed exactly, and it is always well defined because it is computed only when v < th (loop condition of 3.7).
- 1+ε: ε = a/b rational (`--epsilon a/b`), `⌈x·(1+ε)⌉` = ⌈x·(a+b)/b⌉ computed with 128-bit integers and capped at MAXF + 1. Default ε = 0 **[S3]**; [PL07] §4.1 uses ε = 1/4 for df-pn.

### 3.4 Initialization of new nodes

An internal node never seen (or whose entry has been replaced) receives (pn, dn) = **INIZ(c)**.

- **Base:** INIZ(c) = (1, 1) for every c ([S12] §3.2 and §7.1, p. 145; [PL07] §2.2: "we initialize the node's PN and DN the same way as we do it for a leaf").
- **Hook:** INIZ is a replaceable function with signature `INIZ(c, contesto) → (p, q)`, where the context contains position, side to move, goal, classification already computed, depth and the parent. Constraint: 1 ≤ p, q ≤ MAXF (0 and INF mean "solved" and cannot be returned). Candidates for phase 5: mobility ([S12] §7.1, p. 145: (1, bf) in OR nodes, (bf, 1) in AND nodes), evaluation with threshold (Winands–Schadd; the initialization of [S05] §4.1 with material and kings), edge costs of df-pn+ ([Ka10], fig. 2, p. 97). The hook cannot change correctness: 10.6 tests it with a random initialization.
- The same INIZ is used for the **reinitialization** of a node whose conditional result is discarded (3.8), by analogy with [KM04] p. 647 and [K05] §3.1.6 p. 47 (the base entries are reset to 1 when the proof moves to a twin entry) **[S4]**.

### 3.5 The state of a child

```
funzione stato(c, dc) → Stato                      // dc = profondità che c avrebbe sul percorso
  se c è sul percorso a profondità j:   ritorna DIM(j)                      // ripetizione (4.1)
  se c è un lemma utilizzabile:         ritorna DIM(∞) | CONF(certo, −1)    // 2.5
  se c ∈ ARCH:                          ritorna DIM(∞) | CONF(certo, ARCH[c].rango)
  se c ∈ PEND:                          ritorna DIM(PEND[c].cond)            // 4.4
  se c ∈ TT:
      TERM_BUONO  → DIM(∞)      TERM_CATTIVO → CONF(certo, 0)      INDIZIO → CONF(indizio)
      APERTO      → APERTO(pn, dn, md)
  // posizione mai vista, o voce sostituita
  se valutazione immediata:
      cl := classifica(c)                                                    // 8.2
      se cl è terminale secondo 3.1: TT.inserisci(c, TERM_BUONO | TERM_CATTIVO | INDIZIO); ritorna lo stato
      (p, q) := INIZ(c); TT.inserisci(c, APERTO, p, q, md = dc); ritorna APERTO(p, q, dc)
  altrimenti (valutazione differita):
      (p, q) := INIZ(c); ritorna APERTO(p, q, dc)                            // nessun inserimento
```

The order of the checks is normative: path, lemmas, archive, PEND, table, new. An implementation may change it only if it always gives the same result. `TT.inserisci` may fail (bucket all locked, 5.3): then the state is returned without storing it.

**Immediate or deferred evaluation [S5].** In immediate mode every new child is classified when the parent is expanded ("immediate evaluation", [S12] §5.2, p. 141); in deferred mode it is classified when `MID` visits it for the first time ([S12] fig. 5, p. 139: `IsTerminal` at the entry of `MID`). Default: immediate, because a terminal discovered at once gives pn = 0 or dn = 0 to the parent without visiting it; it costs one database read per child (about 3 µs, `egdb_raw/README.md`). The choice is a laboratory hypothesis.

### 3.6 Numbers, outcome, choice of the child, thresholds

Let S be the current state of every child of n. For solved children (pn, dn) of 3.2 is used.

**Numbers** ([K10] p. 109; [S12] fig. 5, p. 139):

| | pn(n) | dn(n) |
|---|---|---|
| OR node (X to move) | min_c pn(c) | ⊕_c dn(c) |
| AND node (Y to move) | ⊕_c pn(c) | min_c dn(c) |

**Outcome of n**, computed from the states S:

| Node | Condition | Outcome | Record | cond / rank / type |
|---|---|---|---|---|
| OR | some child `DIM` | `DIM` | `scelta w` | w = child `DIM` with **maximum** cond (∞ is maximum); on a tie the first in the order of 3.11. cond(n) = cond(w) |
| OR | all children `CONF` | `CONF` | `tutte` | certain type if all certain, otherwise hint; if certain: rank = 1 + max rank of the children |
| AND | some child `CONF` | `CONF` | `scelta w` | w = certain `CONF` child of minimum rank if one exists, otherwise the first hint `CONF`; on a tie the order of 3.11. Type = type(w); if certain: rank = 1 + rank(w) |
| AND | all children `DIM` | `DIM` | `tutte` | cond(n) = **min** of the conds of the children |
| — | otherwise | `APERTO(pn, dn)` | — | — |

An OR node without children does not exist here (it would be `SENZA_MOSSE`, terminal). The rank of a PERDE lemma is −1, so a parent that uses it has rank 0 (exits have no rank, CERTIFICATI 2.3).

**Choice of the child** (only among the `APERTO` ("open") children; if n is open at least one exists): OR node: c1 = minimum pn, x2 = second minimum pn (INF if c1 is the only open one); AND node: c1 = minimum dn, x2 = second minimum dn. Ties: order of 3.11.

**Thresholds of the child** ([K10] p. 109 and fig. 3, p. 111; [PL07] §2.2 for the derivation, §3.2 for 1+ε; [S12] §7.3, pp. 146–147 for the symmetric application to the disproof thresholds):

| Node | th_p(c1) | th_d(c1) |
|---|---|---|
| OR | min(th_p, g(x2)) | th_d − dn(n) + dn(c1) |
| AND | th_p − pn(n) + pn(c1) | min(th_d, g(x2)) |

with g(x) = INF if x = INF, otherwise max(x + 1, ⌈x·(1+ε)⌉). With ε = 0 the standard formula x + 1 is obtained.

### 3.7 The recursion `MID`

```
funzione MID(n, d, th_p, th_d, inc) → Esito
  // Precondizione: n non è sul percorso, né in ARCH, PEND, lemmi; non è noto come terminale.
  ATTIVAZIONI.conta()                                        // max_attivazioni (2.4), se attivo
  se d > max_profondita: solleva INTERRUZIONE(profondita)
  e := TT.trova_o_crea(n, md = d, (pn, dn) = INIZ(n))
  se e non è classificata (valutazione differita, o voce sostituita dopo `stato`):
      cl := classifica(n); registra cl in e
      se cl è terminale (3.1): registra lo stato terminale in e; ritorna l'esito terminale, marcato «terminale»
  e.md := min(e.md, d)
  prima_volta := non e.espanso
  F := succ(n) nell'ordine di 3.11                          // un'espansione (9.1)
  e.espanso := vero
  PERCORSO.spingi(n, d);  s := PEND.prossima_marca();  TT.blocca(n)
  BUDGET.espansione()                                        // può sollevare INTERRUZIONE
  primo := vero;  T := ∅                                     // terminali visti in questa attivazione
  ripeti:
      S := [ stato(c, d + 1) per c in F ]                    // 3.5
      per ogni c con S[c] APERTO e c ∈ T: S[c] := T[c]       // terminali non memorizzabili
      se prima_volta: inc := falso; prima_volta := falso                 // [K10] fig. 3: "if (n is a leaf) inc_flag = false"
      se TCA e esiste c APERTO con md(c) ≤ e.md: inc := vero              // figlio "vecchio" non risolto, [K10] p. 109–110
      (p, q) := numeri(n, S)
      se TCA e c'è almeno un figlio APERTO e ognuno ha md(c) ≤ e.md:      // solo figli vecchi
          e.md := min{ md(c) : c APERTO }                                 // [K05] §4.2 p. 76; [K10] p. 111
      se TCA e primo e inc:
          th_p := max(th_p, p + 1);  th_d := max(th_d, q + 1)             // [K10] fig. 3 e p. 110
      se p ≥ th_p o q ≥ th_d: esci dal ciclo
      primo := falso
      (c1, x2) := scegli(n, S)
      (th_p1, th_d1) := soglie_figlio(n, th_p, th_d, p, q, c1, x2)        // 3.6
      GUARDIA.iterazione()                                                 // può sollevare STALLO (4.3)
      R1 := MID(c1, d + 1, th_p1, th_d1, inc)
      se R1 è marcato «terminale»: T[c1] := R1
  R := esito(n, S)                                           // 3.6, con (p, q) dell'ultima iterazione
  USCITA(n, d, s, R)                                         // 3.8
  ritorna R
```

- `inc` passes to the child: [K10] p. 110 requires it ("thpn(c) and thdn(c) are also increased even if c has only unproven normal children").
- The increase of the thresholds happens only at the first iteration of an activation (`primo`), as in fig. 3 of [K10].
- If during the loop `INTERRUZIONE` ("interruption") or `STALLO` ("stall") is raised (by `BUDGET`, `GUARDIA` or by a child), the function performs `USCITA(n, d, s, APERTO(p, q))` with the last (p, q) computed (or `INIZ(n)` if there are none) and rethrows the exception.
- The recursion has depth at most |R(p)| (repetition prevents passing again through a node of the path), but it can be deep: the implementation must use an explicit stack or a thread with a sized stack, and a configurable `max_profondita` (default 100 000) whose overrun is an `INTERRUZIONE(profondita)`: like every interruption (3.9) it gives, unless a final closure solves it, the outcome `IGNOTO` with reason `profondita` (13, decision 7). The limit is actually reached: 13 of the 720 jobs of set A (5 pieces, `certo` mode) exceeded it.
- **Zero-cost terminals (`T`).** An activation that finds the child terminal by classification (deferred evaluation, or replaced entry) returns without expanding, hence without consuming `max_espansioni`. If the table cannot store that terminal (bucket full or locked), the parent would recompute `APERTO(INIZ)` and reselect the same child endlessly. The parent therefore remembers, for the rest of its own activation, the terminals returned by the children: this is correct because the terminals of 3.1 are pure functions of the position, independent of the path. Measurement that motivated the rule: 4-entry table, deferred evaluation, 1 114 780 activations for 5 004 expansions in a single job; with the rule, 5 006 activations (13, decision 3). The clock is also checked every 1024 iterations of the loop (2.4), and `max_attivazioni` is an optional hard ceiling.

### 3.8 The exit from an activation

```
procedura USCITA(n, d, s, R)
  PERCORSO.togli(n);  TT.sblocca(n);  e := voce di n
  caso R di
    DIM con cond c ≥ d (anche ∞):                                            // scarico, 4.4 lemma A
        K := { x ∈ PEND : x.cond ≥ d }  (tolti da PEND)
        ARCH.aggiungi_componente(K ∪ { (n, R.record) })                       // 6.2
        per ogni nodo della componente presente in TT: stato := DIM (copia)
        R.cond := ∞
    DIM con cond c < d:                                                      // 4.4 lemma B
        per ogni x ∈ PEND con x.marca ≥ s: x.cond := min(x.cond, c)
        PEND.aggiungi(n, R.record, cond = c)
        e.(pn, dn) := INIZ(n)                                                 // valore di ripiego (3.4)
    altrimenti:                                                              // 4.4 lemma C
        V := { x ∈ PEND : x.marca ≥ s };  PEND.togli(V)
        per ogni x ∈ V presente in TT: (pn, dn) := INIZ(x.nodo)
        CONF certo   → ARCH.aggiungi_PE(n, R.record, R.rango); e.stato := CONF (copia)
        CONF indizio → e.stato := INDIZIO
        APERTO(p, q) → e.(pn, dn) := (p, q)
  e.lavoro := e.lavoro ⊕ (espansioni fatte durante questa attivazione)
```

For a node that exits `APERTO` the values **computed before** removing the discarded elements from PEND are stored **[S6]**: they are the ones that caused the exit (p ≥ th_p or q ≥ th_d), so the parent does not reselect it at once with the same thresholds. The discarded elements, instead, restart from INIZ.

### 3.9 The outer loop

```
funzione RICERCA(r)
  cl := classifica(r)
  se r è terminale secondo 3.1: ritorna l'esito corrispondente (certificato di un record)
  // un lemma sulla radice si ignora (2.5): la radice si cerca normalmente
  ripeti:
      prova:
          R := MID(r, 0, INF, INF, falso)
          // con soglie INF, MID(r) esce solo con r risolto (3.3): un R APERTO è un errore interno
          ritorna R
      in caso di STALLO:
          CHIUSURA(r)                                    // 4.3.2; percorso e PEND sono vuoti
          se r è risolto: ritorna il suo esito
          GUARDIA.azzera()
      in caso di INTERRUZIONE(motivo):
          se chiusura finale: CHIUSURA(r) con il budget di estrazione
          se r è risolto: ritorna il suo esito
          ritorna IGNOTO(motivo)
```

For a proved root, d = 0 and cond ≥ 0: the exit of the root is always a discharge (3.8), so at the end every `DIM` result of the root is in the archive.

### 3.10 Two modes of the same search

The `indizi` and `certo` modes change only the line of 3.1 on the non-certified `perde_X` leaves. Everything else is identical. In `certo` mode the function `stato` never returns `CONF(indizio)`.

### 3.11 Order and determinism

- Draughts instance: successors are ordered by **increasing 13-byte key** (CERTIFICATI 5.5.2), the same order as the checker. `core::generate_successors` returns an unspecified order: the solver sorts.
- Abstract instance: the order of the `nodo` line of the graph (CERTIFICATI 5.2).
- All ties (3.6) are broken with this order. The search uses no random numbers. With the same configuration, the same instance and a budget in expansions only, two runs produce the same counters (except the times) and the same certificate.

---

## 4. Cycles

### 4.1 Semantics of repetition

In the game studied an infinite game is a draw (DESIGN 2.1), and a draw is favourable to X for G_X. So, when the search reaches a node already on the current path, the child is treated as **proved conditionally** on that ancestor: `DIM(j)` with j its depth (3.5). It is never treated as disproved.

Justification (own argument). The game on G_X is a finite safety game for X (staying out of the positions "X to move without moves"). These games have positional strategies (CERTIFICATI 6.4: NON_PERDE set = greatest fixed point, complement = attractor with ranks). In the **first-cycle game**, which stops at the first repetition declaring X the winner, the same player wins: if p is in the greatest fixed point, X's positional strategy never reaches "X without moves", and a game that does not end repeats a position within |R(p)| moves; if p is in the attractor, following Y's strategy the rank decreases strictly at every move, so no position repeats before "X without moves". The same holds with terminals given by database leaves. So evaluating a repetition as favourable to X gives the true value; what remains is to guarantee that these results, which depend on the path, are not reused outside their context (4.4).

Consequence, already in DESIGN 2.3: **refutations** never use repetitions and are independent of the path; only **proofs** can be conditional. It is the scenario that [KM04] p. 644 calls "first-player-loss", with the roles swapped: there repetition is unfavourable to the player looking for the proof and only *refutations* can be wrong; here repetition is favourable to X and only NON_PERDE *proofs* can be. [KM04] p. 644 notes that in this scenario "not storing any disproofs caused by repetitions" is enough; the review (point 3) shows that not storing the node of the repetition is not enough: no result that depends on it may be stored. 4.4 does exactly this.

The general solution of [KM04] (twin entries with path signature and Kawano's simulation, pp. 646–647) is not needed: in this one-sided scenario explicit propagation of the dependencies is enough, and it also produces closed components to be archived (6.2), which is what the certificate requires **[S7]**.

### 4.2 Progress: TCA

The solver includes **TCA** ([K10] pp. 110–111, fig. 3), as required by DESIGN 2.3 and by the review, point 11.

- **Minimum distance** md(n) ([K05] §4.2, p. 75; [K10] p. 109): stored in the entry of n. It is the depth at first discovery (the depth at which the node enters the table, 3.5) and is updated to min(md, d) at every activation. When all the unsolved children of n are old, md(n) becomes the minimum of their md ([K05] p. 76: "It is set to the minimum of the md fields of the currently unsolved old children"; [K10] p. 111). md(root) = 0.
- **Old child**: `APERTO` child c with md(c) ≤ md(n); normal if md(c) > md(n) ([K10] p. 109). A child on the path is never "old unsolved": it is `DIM(j)` (4.1).
- **Threshold increase**: at the first iteration of an activation in which `inc` is true, th_p := max(th_p, pn(n) + 1) and th_d := max(th_d, dn(n) + 1); `inc` becomes true when n has an unsolved old child and is passed on to the children; it is false at the first expansion of a node ([K10] fig. 3).
- TCA computes the numbers in the standard way, without ignoring the old children as df-pn(r) did ([K10] p. 110; [K05] §4.2).

What it gives and what it does not. [K10] p. 110 argues that TCA "continues the procedure of increasing thresholds until either expanding a leaf, or detecting a new cyclic path", and shows experimentally that it solves more problems than df-pn(r) (p. 112, table 1); but in the conclusions (p. 113) completeness on finite cyclic graphs remains an open question, as in [S12] §6.3, p. 145. Moreover the argument of [K10] presupposes that a detected cycle produces a stored (dis)proof ([KM04]), while here a conditional proof can be discarded (4.4, lemma C) and found again several times. So **TCA is here an efficiency mechanism**, not the guarantee. The guarantee is 4.3.

`--tca no` exists only for the laboratory experiments; the correctness and completeness tests are done with TCA on and off.

### 4.3 Progress guarantee: stall guard and explicit closure

#### 4.3.1 Progress events and guard

A **progress event** is one of the following:

- E1: a position is expanded for the first time in this session (its entry did not have `espanso`);
- E2: a new record enters the archive (NON_PERDE or certain PERDE);
- E3: a position receives the state `INDIZIO` for the first time.

The **guard** counts the iterations of the loop of `MID` (3.7) across all activations, since the last progress event. When the count exceeds `guardia` = L (default 10^4; it was 10^6 in draft 1, 13 decision 5), it raises `STALLO`: all activations on the path exit as in 3.7 (PEND is emptied by lemma C) and the outer loop calls `CHIUSURA` **[S8]**.

L and Q are laboratory parameters (DESIGN, phase 5), to be tuned on measurements. Measurement that motivated the default 10^4: `B:WK1:B17`, goal B, `certo` mode, without database, TCA on: 947 first expansions, then 1 038 058 re-expansions and 607 169 conditional results discarded before the guard with L = 10^6 triggered; the closure then solved the root. With L = 10^3, 10^4, 10^5 the same job requires 12 604, 32 955, 139 005 expansions.

#### 4.3.2 The closure

```
procedura CHIUSURA(r)                              // percorso e PEND sono vuoti
  // grafo esplicito
  U := visita in ampiezza da r che attraversa solo nodi non risolti
       (non in ARCH, non lemmi, non terminali, non INDIZIO);
       per ogni u visitato con voce `espanso` si rigenerano i successori con core e si classificano quelli nuovi;
       i nodi visitati senza voce o senza `espanso` formano la frontiera Φ e non si attraversano.
       (Con `max_nodi_chiusura` raggiunto la visita si ferma: i nodi non visitati contano come frontiera.)
  buono(t)          := t terminale dimostrato (3.1) ∨ t ∈ ARCH come NON_PERDE ∨ lemma che dimostra
  cattivo_certo(t)  := t terminale confutato certo ∨ t ∈ ARCH come PERDE ∨ lemma PERDE per G_X
  cattivo(t)        := cattivo_certo(t) ∨ t ha stato INDIZIO ∨ (modo indizi ∧ t foglia perde_X non certificata)
  // NON_PERDE: massimo punto fisso
  Z := U \ Φ
  ripeti finché Z cambia: togli da Z ogni u con
      (tratto X e nessun successore in Z ∪ buono) oppure (tratto Y e qualche successore fuori da Z ∪ buono)
  archivia Z come una componente NON_PERDE (6.2); testimone di un nodo di X: primo successore in Z ∪ buono (ordine 3.11)
  // PERDE certo: minimo punto fisso con ranghi
  A := ∅;  ripeti finché A cresce: aggiungi ad A ogni u ∈ U \ Φ, u ∉ A, con
      (tratto X e ogni successore in A ∪ cattivo_certo) oppure (tratto Y e qualche successore in A ∪ cattivo_certo)
  archivia A come PERDE in ordine d'ingresso, con il rango-altezza di 6.5 (testimone: successore di rango minimo)
  // indizi
  lo stesso minimo punto fisso con `cattivo` al posto di `cattivo_certo`: i nodi nuovi ricevono stato INDIZIO in TT
  se nessun nodo è stato risolto e r non è risolto:
      espandi i primi Q nodi di Φ nell'ordine della visita (Q = `espansioni_forzate`, almeno 1):
          generazione dei successori (conta come espansione), classificazione, voci TT, `espanso` := vero
      se Φ è vuota: errore interno (impossibile per il lemma di dualità sotto)
```

Correctness: Z satisfies the local conditions of DESIGN 2.2 with "covered" = Z ∪ good, so Z ∪ ARCH is closed; A is built by induction on the order of entry, so the height ranks decrease strictly. No frontier node is treated as good or as bad: the closure is conservative in both directions. No path information enters the computation.

**Duality lemma.** If every node of U is expanded (Φ = ∅), every node of U is in Z or in the least fixed point computed with `cattivo`. It is CERTIFICATI 6.4 on the graph U, whose external successors are all solved or terminal and therefore good or bad. In particular r is solved.

#### 4.3.3 Final closure

With `chiusura-finale si`, when the search is interrupted for budget (3.9) a `CHIUSURA` is run within the extraction budget: it can solve the root with the cyclic components already explored and not yet discharged.

#### 4.3.4 Termination and completeness theorem (with unlimited memory)

**Hypotheses.** The reachable graph R(p) is finite (true for draughts: SCANSIONE 1.2, lemma 1, and finite number of positions per material); the table never replaces entries (capacity ≥ |R(p)|); archive and PEND without limit; `max_nodi_chiusura` unlimited; L and Q finite; no budget.

**Statement.** `RICERCA(p)` terminates with the root solved: outcome `NON_PERDE`, `PERDE` or `PERDE_INDIZIO`.

**Proof.**
1. Without replacements, E1, E2, E3 happen at most once per position: at most 3|R(p)| events.
2. Between two consecutive events there are at most L iterations of `MID` before a `STALLO`. An activation does finite work before its loop and at every iteration (at most |succ| lookups and one call); the depth is at most |R(p)|.
3. Every `CHIUSURA` produces at least one event if r is not solved. Let U be as in 4.3.2. If Φ ≠ ∅, the forced expansion produces E1. If Φ = ∅, by the duality lemma r is solved by the closure, so E2 or E3 is produced.
4. So the total number of iterations is at most (3|R(p)| + 1)(L + 1), plus the finite work of the closures. The algorithm terminates; since the outer loop terminates only with the root solved or for budget, and the budget is infinite, it terminates with the root solved. ∎

**With bounded memory (the real case).** Guaranteed: (a) **correctness** always (4.4, 6, self-verification, verifier); (b) **termination** always, because the budget is mandatory (2.4); (c) the archive loses nothing during the job (6.3), so every discharged or closed component stays acquired. Not guaranteed: completeness. A replaced `espanso` entry can be re-expanded and produce E1 again, so the count of point 1 no longer holds; the waste through reconstruction described by [PL07] §3.1 can repeat endlessly. The review (point 11) and DESIGN 2.3 ask not to extend the theorem to bounded memory, replacements and saturated arithmetic: it is measured with the tests of 10.6 and with the counter `stalli`.

Saturation: with values saturated at MAXF the order of the children can become arbitrary, but the theorem does not use the values of the numbers, only the events; it remains valid.

### 4.4 Conditional results: structure and rules

#### 4.4.1 Data structure

- **Path** Π = (π_0, …, π_D): stack of activations, with a hash table position → depth to recognize repetitions. Every activation records the **mark** s of PEND at its entry.
- **PEND**: sequence of elements (node, record, cond, mark) with increasing marks in insertion order, plus a hash table node → element. `record` is `scelta w` or `tutte` (3.6). `cond` is a depth of the current path (integer) and means: "this node is NON_PERDE provided that the nodes of the path of depth ≥ cond are". Unconditional elements are never in PEND.
- The choice is to represent the hypotheses with **a single minimum depth per element** plus the **creation mark** **[S9]**. The minimum depth alone is not enough (it loses the information "also depends on a deeper ancestor": 4.6, case 5); the mark recovers the information needed, because an element can depend on π_e only if it was created during the activation of π_e. An explicit set of open ancestors per element would be more precise (it would discard less), but more costly; it is a laboratory candidate.

#### 4.4.2 Propagation rules

1. **Repetition.** A child c on the path at depth j is `DIM(j)`.
2. **Reuse.** A child c in PEND is `DIM(PEND[c].cond)`: whoever uses it inherits its condition.
3. **Proved OR node:** cond = cond of the witness, chosen with maximum cond (3.6). **Proved AND node:** cond = minimum of the conds of the children.
4. **Exit** of the activation of π_d (3.8):
   - proved with cond ≥ d: **discharge**. The elements of PEND with cond ≥ d and π_d form a closed component that enters the archive as unconditional NON_PERDE;
   - proved with cond c < d: **lowering**. Every element created during the activation (mark ≥ s) receives cond := min(cond, c); π_d enters PEND with cond c;
   - not proved (disproved, open, interrupted): **truncation**. Every element with mark ≥ s leaves PEND and is discarded; their entries in the table go back to INIZ.

The elements with mark < s always have cond ≤ d − 1 (invariant (b) below), so the operations of 3.8 touch only the tail of PEND from mark s onwards.

#### 4.4.3 Invariant and proof

For every k, let Cop_k = ARCH ∪ TB ∪ LEM ∪ { x.nodo : x ∈ PEND, x.cond ≥ k } ∪ { π_j : j ≥ k }, where TB are the proved terminals of 3.1 and LEM the lemmas that prove. A NON_PERDE record is **locally valid with respect to a set C** if: `scelta w` on a node of X with w ∈ succ and w ∈ C; `tutte` on a node of Y with succ ⊆ C.

**Invariant.** At every moment in which no activation is halfway through an exit:
- (a) for every k ≤ D, every x ∈ PEND with x.cond ≥ k has a record locally valid with respect to Cop_k;
- (b) every x ∈ PEND has x.cond ≤ D; in particular, for every activation π_d on the path, every element created before the entry of π_d has cond ≤ d − 1;
- (c) the set of NON_PERDE records of the archive is closed: every record is locally valid with respect to ARCH ∪ TB ∪ LEM.

At the start PEND and ARCH are empty. The states read by `stato` in the last iteration of an activation were computed with the path equal to π_0..π_d, and between that computation and the exit no other exit happens.

**Lemma A (discharge).** At the exit of π_d proved with cond ≥ d, let K = { x : cond ≥ d } ∪ {π_d}. Then K ∪ ARCH ∪ TB ∪ LEM is closed in the sense of DESIGN 2.2, and every node of K is NON_PERDE.
*Proof.* The path is π_0..π_d, so Cop_d = ARCH ∪ TB ∪ LEM ∪ K. The record of π_d is valid with respect to Cop_d: the children used are `DIM(∞)` (in ARCH, TB, LEM), elements of PEND with cond ≥ cond(π_d) ≥ d, or repetitions π_j with j ≥ d, that is π_d itself. The elements with cond ≥ d are valid with respect to Cop_d by (a). After the move into ARCH, (c) holds; (a) holds for k ≤ d − 1 because Cop_k still contains everything it contained (π_d is now in ARCH). ∎

**Lemma B (lowering).** At the exit of π_d proved with cond c < d, after the operations of 3.8, (a) and (b) hold with the path π_0..π_{d−1}.
*Proof.* (b): c < d and the minima do not increase. (a) for π_d (cond c) and k ≤ c: the children used are in ARCH/TB/LEM, or elements of PEND with cond j ≥ c (after the lowering they have cond ≥ min(j, c) = c ≥ k if created during the activation, cond j ≥ k otherwise), or π_j with j ≥ c: if j ≤ d − 1 it is still on the path, if j = d it is π_d itself, now in PEND with cond c ≥ k. For an element x created during the activation, with new cond c' = min(cond_vecchia, c), and k ≤ c': before the exit x was valid with respect to Cop_k (because k ≤ cond_vecchia); afterwards, Cop_k still contains everything: π_d is in PEND with cond c ≥ k, the elements created during the activation have cond ≥ k, the others do not change, π_0..π_{d−1} stay on the path. The elements created before the activation cite neither π_d nor more recent elements. ∎

**Lemma C (truncation).** At the exit of π_d not proved, after removing the elements with mark ≥ s, (a) and (b) hold with the path π_0..π_{d−1}.
*Proof.* An element can cite π_d (as a repetition) or an element created after s only if it was created during the activation of π_d, that is with mark ≥ s: these are all removed. The remaining elements were created when π_d was not on the path and cite only remaining nodes; by (b) they have cond ≤ d − 1. ∎

**Reuse** (rule 2) is consistent with (a): whoever uses x inherits cond(x), so its record is valid with respect to Cop_k for every k ≤ cond(x).

**Theorem.** The NON_PERDE archive is always a closed set (with TB and LEM); every node of it satisfies G_X under the premises of the lemmas and of the leaves used (CERTIFICATI 3.4). No result with finite cond enters the archive or the table as proved. ∎

Certain refutations enter the archive as soon as they are found: the children used are certain disproved terminals, PERDE lemmas for G_X or PERDE records already in the archive, with smaller rank; none depends on PEND, on the path or on hints.

#### 4.4.4 What happens when a hypothesis fails

If the ancestor π_e on which some elements rest exits not proved (disproved, or open for thresholds, budget or stall), all the elements created during its activation are discarded (lemma C), even those that perhaps did not depend on π_e: it is a loss of work, not of correctness. Their entries in the table go back to INIZ (3.4). The counter `condizionali_scartati` (9.1) measures how much work is lost this way; [S05] §4.3 describes the same choice in Chinook's manager ("not saving any value in the proof tree that is unsafely influenced by a draw-by-repetition score"), which costs time but not correctness.

### 4.5 What can enter the table and the archive as solved

| Result | Archive | Table | Certificates |
|---|---|---|---|
| Unconditional NON_PERDE (discharge, closure) | yes | `DIM` copy (replaceable) | yes |
| Certain PERDE | yes, with rank | `CONF` copy (replaceable) | yes |
| Conditional `DIM(j)` | **never** | **never** as `DIM`; the entry stays `APERTO` with INIZ | never |
| `CONF(indizio)` | **never** | state `INDIZIO`, distinct from `CONF` | **never** |
| Terminals | no (they are recomputed, 6.1) | `TERM_BUONO`/`TERM_CATTIVO` | as `foglia` or `tutte` (6.4–6.5) |

### 4.6 The counterexample of the review, step by step

Graph (review, point 3), goal G_X. In the text the nodes are called A, B, T; in the test file (CERTIFICATI 5.2: lower-case ids, sides to move `W`/`B`), with X = W:

```
GRAFO 1
nodo a B -> b t        # A: tocca a Y (Nero), che può andare in B o in T
nodo b W -> a          # B: tocca a X (Bianco), unica mossa verso A
nodo t W ->            # T: tocca a X, senza mosse: sconfitta di X
fine
```

True values (oracle, CERTIFICATI 6.3): T disproved (rank 0), A disproved (Y plays T), B disproved (only move towards A). The risk is storing B as proved after A → B → A.

**Case 1: root A, deferred evaluation, order (B, T).**

| Step | Action | Path | PEND | Archive |
|---|---|---|---|---|
| 1 | `MID(A, 0, INF, INF)`, mark s_A = 0. Children: B and T new, `APERTO(1,1)`. AND: pn = 2, dn = 1. B is chosen (minimum dn, first in the order); thresholds th_p = INF, th_d = min(INF, 1 + 1) = 2 | A@0 | — | — |
| 2 | `MID(B, 1, INF, 2)`, s_B = 0. Only child A: on the path at depth 0 → `DIM(0)`. OR: pn = 0, exits. Outcome `DIM`, witness A, cond 0 < 1: **lowering** (no element with mark ≥ 0), B enters PEND with cond 0. In the table B stays `APERTO` with INIZ = (1,1) | A@0 | (B, scelta A, cond 0, mark 0) | — |
| 3 | A recomputes: B → `DIM(0)` (from PEND), T → `APERTO(1,1)`. pn = 0 ⊕ 1 = 1, dn = min(INF, 1) = 1. Continues; chooses T | A@0 | same | — |
| 4 | `MID(T, 1, …)`: deferred classification, `SENZA_MOSSE` with X to move → certain disproved terminal, rank 0, `TERM_CATTIVO` in the table | A@0 | same | — |
| 5 | A: one child `CONF(certo, 0)` → A certain disproved, witness T, rank 1. Exit not proved: **truncation** of the elements with mark ≥ s_A = 0 → **B is discarded** (`condizionali_scartati` = 1). A enters the archive as PERDE | — | — | A: PERDE, scelta T, rank 1 |

Outcome `PERDE`. Certificate:

```
CERTIFICATO 1
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
scelta a t rango 1
tutte t rango 0
fine
```

B was never written as proved, neither in the table nor in the archive.

6. **Second question in the same session, root B.** `MID(B, 0)`: only child A, in the archive as `CONF(certo, 1)` → B certain disproved, rank 2. Certificate: `tutte B rango 2`, `scelta A T rango 1`, `tutte T rango 0`. It is exactly the reuse from another path that the review feared: it gives the right value because the conditional result of B did not survive.

**Case 2: root A, immediate evaluation.** At the expansion of A, T is classified at once as a disproved terminal: dn(A) = 0 at the first iteration, A disproved without visiting B.

**Case 3: root B.** `MID(B, 0)` → new child A → `MID(A, 1)`: children B (on the path at depth 0 → `DIM(0)`) and T (disproved terminal) → A certain disproved, rank 1, truncation (PEND empty), A in the archive. B: only child disproved → B disproved, rank 2.

**Case 4: variant without exit** (T replaced by T' with Y to move and without moves, hence a proved terminal). From A: B → `DIM(0)` as in step 2; T' → `DIM(∞)`. A is an AND node with all children proved: cond = min(0, ∞) = 0 ≥ d(A) = 0 → **discharge**: the component {B (cond 0 ≥ 0), A} enters the archive. NON_PERDE certificate: `tutte A`, `scelta B A`, `tutte T'`. It is the closed set {A, B, T'} of DESIGN 2.2.

**Case 5: trap for those who use only the minimum depth.** Graph:

```
GRAFO 1
nodo a W -> b m        # X = W al tratto
nodo b B -> m t
nodo m B -> a b
nodo t W ->
fine
```

True values: t, b (Y plays t), m (Y plays b), a (both children lost): all PERDE.

*When the order of the trap occurs* (corrected after the implementation, 13 decision 1). With INIZ = (1, 1) the first entry into b exits at once: a gives it th_p = g(pn(m)) = 2 and b, an AND node with two open children, has pn = 2 ≥ 2. The same holds with any INIZ at the **first** entry into b, because pn(b) = pn(m) + pn(t) > pn(m) = th_p − 1. The order a → b → m therefore occurs only at a later entry into b, with higher thresholds. Example reproduced by the basic solver with deferred evaluation and random INIZ (`--test-iniz-casuale 1`): a@0 → m@1 → b@2 (b exits open for threshold), m@1 exits open; then a@0 → b@1 (thresholds increased by TCA, inc = true) → m@2, that is the order described below. The mandatory test C3 looks for the order by trying seeds of random INIZ.

Run in the order of the trap, with m before t in the line of b: a@0 → b@1 → m@2. The children of m are a (`DIM(0)`) and b (`DIM(1)`), both on the path: m is proved with cond = min(0, 1) = 0 < 2 and enters PEND with mark ≥ s_b. b then finds t disproved: b disproved, **truncation** from mark s_b → m discarded. In a, m is no longer in PEND: it is visited again, its children are a (`DIM(0)`) and b (`CONF` in the archive) → m disproved; a disproved. An implementation that kept m because "it depends only on depth 0 < 1" would find in a the child m as `DIM(0)`, would discharge {a, m} as NON_PERDE and would write a certificate that `dama_verify` rejects with `E_RISPOSTA_MANCANTE` (the successor b of m is not covered). This graph is a mandatory test (10.4).

**Case 6: why lowering is needed** (added after the implementation, 13 decision 1). Graph of test C4 (`solver/tests/test_grafi.py`), X = W:

```
GRAFO 1
nodo r0 W -> r s
nodo r B -> p u
nodo p W -> q w
nodo q B -> x r
nodo x B -> q w
nodo w B ->
nodo u W -> u2
nodo u2 B -> u3
nodo u3 W ->
nodo s B -> x
fine
```

True values: all nodes except w and p are PERDE (u loses for X, hence r, q, x, s, r0). Mechanism: inside the subtree of q (conditional on r, lower depth) x is proved conditionally on q; meanwhile the sibling w of q becomes proved, p exits proved with witness w and cond ∞ and **discharges** the elements with cond ≥ d(p). Without lowering x keeps the cond of q (higher than that of q itself) and enters the archive without q; then r exits not proved and q is discarded; s uses x from the archive and r0 comes out NON_PERDE with a certificate in which the successor q of x is not covered (`E_RISPOSTA_MANCANTE`). With lowering x receives the cond of q, stays in PEND and is discarded with q. The order depends on the numbers: with deferred evaluation the basic solver reproduces it with `--test-iniz-casuale 14`; test C4 tries 600 seeds and requires at least one rejection. On 900 random graphs the mutation without lowering never produced a wrong certificate: the case requires this structure.

### 4.7 The asymmetry of the database labels

DESIGN 2.3: a "loss" label of the database is not a certified loss. In the types:

- the classification distinguishes `FOGLIA(v, sì)` from `FOGLIA(v, no)` (8.2); for Kingsrow it is always `no`;
- the state `CONF` carries the type `certo` or `indizio`; propagation is that of 3.6: an OR node is certain disproved only if all children are; an AND node is if it has a certain disproved child, preferred as witness to a hint;
- the archive accepts only certain `CONF` (`ARCH.aggiungi_PE` rejects a record whose witness or whose children are not certain disproved: it is an internal error, not a choice);
- PERDE extraction (6.5) walks only the archive, and self-verification (6.8) rejects a PERDE `foglia` record whose leaf is not certified;
- `PERDE_INDIZIO` has no certificate; the file `indizio.txt` does not have the form of a certificate and must never be put in a package;
- a `DIM` node is never disproved later, and a hint never enters a NON_PERDE proof (proofs use only proved children).

---

## 5. Transposition table

### 5.1 Key

The **whole position**, never a truncated hash (DESIGN 4.3): mask of the whites, mask of the blacks, mask of the kings (3 × 32 bits), side to move (1 bit), plus 1 goal bit reserved for future canonicalization (section 7; in the basic solver it is always X). In the abstract instance the key is the index of the node in the graph. The hash serves only to choose the bucket; the comparison is on the whole key.

### 5.2 Entry (40 bytes) [S10]

| Field | Bytes | Content |
|---|---|---|
| key | 13 | whites, blacks, kings (u32 each), side to move and goal in one byte |
| state | 1 | `APERTO`, `TERM_BUONO`, `TERM_CATTIVO`, `INDIZIO`, `DIM` (archive copy), `CONF` (archive copy); bits `espanso`, `bloccata`, `classificata` |
| md | 2 | minimum distance, saturated at 65 535 (beyond that, the comparison of 4.2 uses 65 535: it is conservative for TCA, which is only efficiency) |
| pn | 8 | |
| dn | 8 | |
| work | 4 | expansions in the subtree (sum of the activations), saturated: replacement measure |
| reserved | 4 | |

### 5.3 Buckets and replacement (reference)

- Buckets of 4 contiguous entries; bucket index = hash of the key modulo the number of buckets. It is the multi-probe scheme used by Pawlewicz's Hex solver, which replaces the entry with the smallest subtree among four ([S12] §5.1, p. 140) **[S11]**.
- Insertion: a free entry if there is one; otherwise one replaces, among the unlocked entries, in order of preference: (1) `DIM`/`CONF` copies (the archive keeps them), (2) `TERM_BUONO`/`TERM_CATTIVO`/`INDIZIO` (recomputable), (3) `APERTO` with minimum `lavoro`; on a tie the first of the bucket.
- **Locked** entries (nodes on the path) are never replaced. If all four are locked, the insertion fails, is counted (`inserimenti_falliti`) and the value is used without storing it.
- [S12] §5.1 also cites SmallTreeGC ([K05] §2.1.11, p. 26) as an alternative: it is a laboratory candidate.

### 5.4 What is never lost and what can be overwritten

| Never lost during the job | Overwritable |
|---|---|
| archive (section 6) | all unlocked table entries |
| PEND (until its elements are discharged or discarded by the rules of 4.4) | |
| entries of the nodes on the path (locked) | |
| loaded lemmas | |

Correctness never depends on the table: every certain piece of information is in the archive, PEND or lemmas; every table value is an estimate or a recomputable copy. A lost entry costs only work (re-expansion, reclassification).

### 5.5 Sizing

Number of buckets = ⌊`mib_tabella` · 2^20 / 160⌋, allocated at start-up. The table does not grow. No allocation during the search other than those of archive and PEND, which are controlled by their limits.

---

## 6. Witness archive and certificates

Answers the review, point 9 and DESIGN 4.5: subproofs and closed cyclic components are recorded as they come in an archive separate from the table; reconstruction at the end of the search is not the basic mechanism. [K05] §3.2.2, pp. 50–53, shows that with replacements of solved nodes the value stays right but the reconstructed proof tree can be wrong (fig. 3.2) and proposes a reconstruction with a new search from the root; here reconstruction is only a recovery (6.6).

### 6.1 Record

Hash table key → record:

| Field | Content |
|---|---|
| key | 13 bytes |
| type | `NP` (unconditional NON_PERDE) or `PE` (certain PERDE) |
| kind | `scelta` or `tutte` |
| witness | key of the chosen successor (only `scelta`) |
| rank | u32, only `PE` (6.5) |
| component | identifier of the component or of the event that produced it (discharge, closure, single refutation, supplementary search) |

Terminals (`SENZA_MOSSE`, valid leaves) and lemmas are not archived: they are recomputed with `classifica` during extraction, which is deterministic and independent of the path. Every component records its own size (statistics).

### 6.2 When it is written

- **Discharge** (3.8, lemma A): a NON_PERDE component of one or more records, inserted as a block. In an implementation with `--controlli-interni`, after every insertion the local validity of every new record with respect to archive ∪ TB ∪ LEM is rechecked (10.6).
- **Certain refutation** (3.8): a PE record, with children already in the archive, terminals or lemmas.
- **Closure** (4.3.2): a NON_PERDE component and PE records in order of entry.
- **Supplementary search** of extraction (6.6).

A node already present is not reinserted.

### 6.3 Eviction policy

Explicit, as DESIGN 4.5 requires: **no eviction during a job** (additions only) **[S12]**. If the archive exceeds `mib_archivio`, the search stops with `IGNOTO(archivio_pieno)`; a record is never discarded silently. At the end of the job the archive is discarded after extraction; with `--salva-archivio` it is written to a file for diagnosis. Compaction policies (for example keeping only the records reachable from the witnesses of the root) are a phase 5 candidate: they will have to pass the tests of 6.6 with injected missing records.

### 6.4 NON_PERDE extraction

```
procedura ESTRAI_NP(r)
  coda := [r]; emessi := ∅
  finché la coda non è vuota:
    q := primo della coda; se q ∈ emessi: continua; emessi += q
    se q è un lemma che dimostra: emetti `uscita q <rif del lemma>`; continua
    cl := classifica(q)
    se cl = SENZA_MOSSE:
        se tratto(q) = Y: emetti `tutte q`; altrimenti: ERRORE INTERNO (X senza mosse in una prova)
        continua
    se cl = FOGLIA(v, ·) e non_perde_X(v): emetti `foglia q`; continua
    se q ∈ ARCH come NP:
        `scelta w`: emetti `scelta q w`; accoda w
        `tutte`:    emetti `tutte q`; accoda ogni s ∈ succ(q) (rigenerati con core)
        continua
    MANCANTE(q)                                                   // 6.6
```

Order of the records in the text: order of emission (root first). In the binary: sorting by key (CERTIFICATI 5.5.4). A node that is a terminal is emitted as a terminal even if the archive contains it (smaller certificate).

### 6.5 PERDE extraction with recomputed ranks

```
procedura ESTRAI_PE(r)
  1. Raccolta, in ampiezza da r, analoga a 6.4:
       lemma PERDE per G_X              → `uscita`
       SENZA_MOSSE con tratto X          → `tutte q`, terminale
       SENZA_MOSSE con tratto Y          → ERRORE INTERNO
       FOGLIA(v, sì) con perde_X(v)      → `foglia q`, terminale
       q ∈ ARCH come PE, `scelta w`      → nodo di Y; si accoda w
       q ∈ ARCH come PE, `tutte`         → nodo di X; si accodano tutti i successori
       altrimenti                        → MANCANTE(q) (6.6)
  2. Ranghi: si calcola l'altezza h sul grafo raccolto con una visita in profondità:
       h(terminale) = 0;  uscita: non è un record, contributo −1;
       nodo di X: h = 1 + max(−1, h dei successori che sono record);
       nodo di Y: h = 1 + h'(testimone), con h'(uscita) = −1.
     Se la visita trova un ciclo: estrazione fallita in questa forma → RICOSTRUZIONE_PE (6.6).
  3. Si emettono i record con `rango h`. Il rango d'archivio deve essere ≥ h (controllo interno, solo diagnostico).
```

Recomputing the ranks makes extraction independent of the order in which the records entered the archive and of the supplementary searches. With the append-only archive a cycle is impossible (every PE record cites only older records); it can appear only after a supplementary search (6.6). Ranks fit in 32 bits (CERTIFICATI D13): a height beyond 2^32 − 1 is an internal error.

### 6.6 Missing pieces

With the append-only archive a piece cannot be missing if the code is correct: every NP record cites only nodes archived with it or before, terminals or lemmas (lemma A); every PE record cites only nodes archived before. A missing piece is therefore an anomaly (counter `pezzi_mancanti`, which in the tests must be 0) or the consequence of a future compaction policy. The recovery must exist anyway and be tested with injected omissions (10.7):

- **MANCANTE(q) in NON_PERDE.** Supplementary search: `RICERCA(q)` (3.9) in the same session, with empty path and PEND, with the remaining extraction budget divided in equal parts among the missing pieces still possible, at most `max_ricerche_supplementari` (default 1000). If the outcome is `NON_PERDE`, q is in the archive (the root of a search always discharges, 3.9): q is put back in the queue. If it is another outcome, extraction fails. It is correct even if the new proof of q uses archived nodes that cite q: the validity of a closed set is local, and at the end every emitted record has its necessary successors present; self-verification checks it.
- **MANCANTE(q) in PERDE.** First, a supplementary search as above; then, if step 2 of 6.5 finds a cycle (the new refutation of q passes through a record that depended on the old q), **RICOSTRUZIONE_PE**: a new `RICERCA(r)` in the same session with an empty PE archive (the NPs are kept: PERDE proofs do not use them), with the remaining extraction budget, then a new `ESTRAI_PE`. It is the same idea as [K05] §3.2.2, p. 52 ("Df-pn is invoked at the root node to construct another proof tree").
- If the recovery fails or exhausts the budget: outcome `IGNOTO(estrazione_fallita)`. A supplementary search that gives `PERDE` for a node that the archive gave as NON_PERDE (or the opposite) is an **internal inconsistency**: internal error with diagnosis, never a certificate.

### 6.7 Writing the certificate

- Header CERTIFICATI 5.3/5.5: `istanza dama` (or `astratta`), type, goal, root, `regole <impronta>` (the digest of `docs/REGOLE.md` with CR LF → LF, computed when the solver is compiled as in the checker, CERTIFICATI 5.1), `generatore <SHA-256 dell'eseguibile del risolutore>` (informative, CERTIFICATI D9).
- `database`: if the certificate contains at least one `foglia` record, the identity of the opened database (`kingsrow2 <impronta del manifesto>`, `finta <impronta>`, `grafo`); otherwise `nessuno` **[S13]**: a certificate without leaves can be verified without a database. In ablation the identity is that of the full database opened (8.4).
- `rif`: one reference for every lemma certificate cited by at least one exit, with the fields of the lemma file (2.5); in the binary sorted by digest (5.5.4).
- Nodes without moves: always `tutte` (never `foglia`, which would require a declared database; CERTIFICATI 2.5 admits both) **[S14]**.
- Format `auto`: text up to 10^6 records, binary beyond. The binary writer produces the canonical form of CERTIFICATI 5.5.5; it is acceptance-tested by comparing it with `dama_verify converti` on the same contents (10.7).

### 6.8 Self-verification (not trusted)

Before delivering the certificate the solver **rereads it from the file** with a reader of its own and checks it with `core` and with `classifica` (not with `verify/`):

1. header: type, goal, root coincide with the request; declared database consistent with the presence of `foglia` records; `rif` lines unique;
2. no key repeated among records and exits; root present as a record;
3. every record satisfies the local conditions of CERTIFICATI 2.2 or 2.3 (kind compatible with side to move and type; witness legal and covered; every successor of `tutte` covered; ranks strictly decreasing; NON_PERDE `foglia` with `non_perde_X`; PERDE `foglia` with certified leaf; X without moves never in NON_PERDE, Y without moves never in PERDE);
4. every exit cites a lemma of the lemma file whose node coincides and whose certificate has the declared type and goal.

If self-verification fails: outcome `IGNOTO(autoverifica_fallita)`, exit code 3, full diagnosis (record, condition, context) in `esito.txt`, certificate kept as `certificato.rifiutato.*` for analysis. Self-verification serves to find the errors of the solver with a useful message before the verifier; it **does not replace** `dama_verify cert`, which whoever uses the result (tests, manager) must always run.

### 6.9 Certificates of the children

With `--certificati-figli`, for every child of the root solved unconditionally (in the archive or terminal) a certificate with that root is extracted, within the extraction budget, and written in `figli/`. They serve the manager as lemmas and as per-child results (2.6). Self-verification applies to these too.

---

## 7. Colour symmetry

**Decision for the basic solver: no canonicalization [S15].** The table, the archive and the certificates use non-canonical positions; the goal bit of the key (5.1) is always X.

Reasons:
1. In a job there is a single goal and a private table. The canonicalization of DESIGN 4.3 identifies (q, X) with (T(q), X̄), that is questions about different goals: inside a job for G_X the pairs (T(q), X̄) never appear, so canonicalization would merge nothing.
2. Format version 1 forbids `canonizzazione ≠ 0` (CERTIFICATI 5.7, D15): extraction would in any case have to go back to the real positions.
3. It makes the comparison with the checker and with `ref/` simpler.

The gain comes when tables, archives or lemmas are **shared between jobs of different goals** (manager, phases 5–6). If it is adopted, these tests are needed, in addition to the already existing ones of `core` (`succ(T(p)) = T(succ(p))`, `T(T(p)) = p`, symmetric perft):

- **7.2.1** canonical key: key(q, X) = min(enc(q, X), enc(T(q), X̄)) is an involution-invariant: key(T(q), X̄) = key(q, X) on 10^6 random positions;
- **7.2.2** classification: `classifica(T(q))` is `SENZA_MOSSE` if and only if `classifica(q)` is; `FOGLIA(v, c)` if and only if `FOGLIA(v, c)` with the same v (value for the side to move) and the same reason of `NON_FOGLIA`, on the real database for all slices up to 8 pieces (sampled) and on all slices up to 4 (in full); with the fake table, only if the table itself is symmetric;
- **7.2.3** labels: `non_perde_X(q)` ⇔ `non_perde_X̄(T(q))`;
- **7.2.4** promotion: the positions with promotion and capture with promotion (examples of REGOLE) commute with T;
- **7.2.5** search: solving (p, X) and (T(p), X̄) gives the same outcome; the two certificates, each in its own non-canonical form, pass `dama_verify`; with and without canonicalization the outcome coincides on the whole set V and on a sample of A;
- **7.2.6** extraction: a canonical record is brought back to the real position with the right transformation (witness included); tests with lemmas and exits.

---

## 8. Database for the search (fast path, not trusted)

### 8.1 Instance

The search is written against an abstract interface, like the checker (CERTIFICATI 1.1) **[S16]**:

| Function | Draughts instance | Abstract instance |
|---|---|---|
| `chiave(q)` | 13 bytes (5.1) | index of the node |
| `tratto(q)` | from the field `side` | from the `nodo` line |
| `succ(q)` | `core::generate_successors`, sorted (3.11) | list of the `nodo` line |
| `classifica(q)` | 8.2 | `SENZA_MOSSE` if the list is empty; otherwise the `db` lines (`fuori` or absent → `NON_FOGLIA(altro)`) |
| `testo(q)` | canonical FEN (`core::to_fen`) | id |
| `identita_database()` | `kingsrow2 <h>`, `finta <h>` or `nessuno` | `grafo` |

The abstract instance assumes neither alternating sides to move nor absence of self-loops (CERTIFICATI 1.1): a self-loop is a repetition (`DIM(d)`) and a `scelta q q` is valid.

### 8.2 Valid leaf, operationally

`classifica(q)` performs **the same steps, in the same order, as the predicate of the checker** (CERTIFICATI 3.3, `DamaInstance::leaf` of `verify/`) and of the scan (SCANSIONE 1.1, `classify`), but with `core` in place of the trusted generator:

1. `succ(q) = ∅` → `SENZA_MOSSE` (`core::count_successors(q) = 0`). The database is not consulted.
2. the side to move has a capture (`core::has_capture(q)`) → `NON_FOGLIA(presa_al_tratto)`;
3. the other side would have a capture if it were their turn (`core::has_capture(q')`, q' = q with the side to move inverted) → `NON_FOGLIA(presa_avversaria)`;
4. a player without pieces → `NON_FOGLIA(senza_pezzi)`;
5. **(only in ablation)** more than k pieces in all → `NON_FOGLIA(ablazione)` (8.4);
6. `copre(materiale, tratto)` false → `NON_FOGLIA(non_coperta)` (Kingsrow: `egdb_raw::Database::coverage` ≠ `Stored`; distinguish `NotCovered` and `NotStored` only in the counters);
7. `v = valore(q)`; `Unknown` → `NON_FOGLIA(sconosciuto)`;
8. otherwise `FOGLIA(v, sconfitta_certificata(q))` (Kingsrow: always `no`).

Conversions for Kingsrow: square n of `core` = bit n − 1; square n of `egdb_raw` = bit `square_to_bit(n)` = 4r + (3 − c) with r = (n−1) div 4, c = (n−1) mod 4; `core::WHITE = 0` while `egdb_raw::Color::White = 1`. Values: `Win → V`, `Draw → P`, `Loss → S` for the side to move (like the adapter of `verify/`). `valore` is never called on a position that has not passed steps 1–6.

Implementations of the reader:
- `kingsrow2`: `egdb_raw::Database` opened with the number of pieces available (identity = SHA-256 of the manifest, `egdb_raw/README.md`). No cache in the basic solver: a read costs about 3 µs warm (`egdb_raw/README.md`, "Measured speed"); it is counted.
- `finta`: table of CERTIFICATI 5.4, reimplemented in the solver with the same semantics (coverage by number of pieces per side; positions not listed `SCONOSCIUTO`; `cert` → `sconfitta_certificata`), identity = SHA-256 of the normalized file.
- `nessuno`: steps 5–8 always give `NON_FOGLIA(non_coperta)`.

The module `egdb/` of DESIGN 4.2 contains this classification. The "heuristic resolution of excluded positions" that DESIGN 4.2 attributes to it can serve **only** the initialization of the numbers (3.4): an excluded position never becomes a terminal.

### 8.3 Why "the same predicate" is enough

If `classifica` gives `FOGLIA` where the checker would say `NON_FOGLIA`, the certificate contains a `foglia` outside the domain and the checker rejects it (`E_FOGLIA_FUORI_DOMINIO`). In the opposite case the solver expands a valid leaf: it is allowed (CERTIFICATI 2.5) and costs only work. An error of `classifica` therefore cannot make a proof false, but it must show up in the tests (8.5) and not in the jobs.

### 8.4 Ablation

`--ablazione k`: the database behaves as if it contained only the positions with at most k pieces in all (step 5 of 8.2). The solver nevertheless opens the full database available and declares its identity in the certificates: every leaf used has at most k pieces, and it is a valid leaf for the full database too (same steps 1–4, material covered, same value), so `dama_verify --db kingsrow2 <stessa cartella>` accepts it. With k < 2 no position is a leaf; the certificates that contain no leaves declare `database nessuno` (6.7). The premise `PREMESSA COERENZA` ("coherence premise") printed by the checker is that of the full database (12.4, D4).

### 8.5 Equivalence tests with the checker

Mandatory before any use in the jobs:
- **8.5.1** differential with `dama_verify scansione dettaglio --db kingsrow2 <dir> <fen>` (prints the classification of the checker): 10^5 random valid positions for every number of pieces from 2 to 8 (also with captures, threats, material not covered, one colour without pieces), same class, same reason, same value;
- **8.5.2** counts per slice: for every slice with 2–4 pieces, the classification of all enumerated positions gives the same counts as the scan reports (`senza_mosse`, `foglie`, `escluse_*`, `valori_W/B`; `docs/RISULTATI_SCANSIONE.md`, "Dettagli");
- **8.5.3** fake table: the same cases of CERTIFICATI 8.3 (R4-1…R4-6 included: `B:WK14:B10` must give `NON_FOGLIA(presa_avversaria)`) give the classification the checker uses;
- **8.5.4** ablation: with k fixed, no position with more than k pieces is `FOGLIA`; those with at most k pieces give the same class as with `--ablazione` absent.

---

## 9. Instrumentation

All counters are 64-bit integers, written in `statistiche.txt` as `chiave valore` lines in a fixed order, with first line `STATISTICHE-RISOLUTORE 1` and last `impronta <SHA-256 dei byte precedenti>`. They are required from day one.

### 9.1 Search

| Counter | Definition |
|---|---|
| `espansioni`, `prime_espansioni`, `riespansioni` | 2.4; first = entry without `espanso`; re-expansion = otherwise |
| `attivazioni`, `iterazioni_mid` | calls to `MID`; iterations of its loop |
| `profondita_max` | maximum depth of the path |
| `classificazioni` by outcome | `senza_mosse_X`, `senza_mosse_Y`, `foglia_non_perde`, `foglia_perde_certificata`, `foglia_perde_indizio`, `foglia_perde_espansa` (`certo` mode), `non_foglia_<motivo>` for each reason of 8.2 |
| `letture_database` by outcome | calls to `valore`, split into `V`, `P`, `S`, `sconosciuto`; plus `copertura_non_coperta`, `copertura_non_memorizzata` |
| table | `tt_ricerche`, `tt_successi` by state, `tt_inserimenti`, `tt_sostituzioni` by class of 5.3, `inserimenti_falliti`, `tt_occupazione_finale`, `tt_capacita` |
| `ripetizioni` | children found on the path |
| conditionals | `condizionali_creati` (lowerings with entry into PEND), `condizionali_riusati` (reads from PEND), `abbassamenti` (elements whose cond decreased), `scarichi` (events), `nodi_scaricati`, `troncamenti` (events with at least one element removed), `condizionali_scartati`, `pendenti_max` |
| TCA | `tca_incrementi` (activations with increased thresholds), `md_aggiornamenti` |
| `saturazioni` | 3.3 |
| guard | `stalli`, `chiusure`, `chiusura_nodi_grafo` (sum and maximum), `chiusura_risolti_np`, `chiusura_risolti_pe`, `chiusura_indizi`, `espansioni_forzate` |
| `lemmi_usati` | by type |
| archive | `archivio_np`, `archivio_pe`, `archivio_componenti`, `archivio_componente_max`, histogram of the sizes of the components (powers of 2), `archivio_byte` |

### 9.2 Extraction, self-verification, certificate

`estrazione_record` by kind (`scelta`, `tutte`, `foglia`), `estrazione_uscite`, `estrazione_rif`, `pezzi_mancanti`, `ricerche_supplementari`, `espansioni_supplementari`, `ricostruzioni_pe`, `rango_max`; `autoverifica_record`, `autoverifica_esito`; `certificato_byte`, `certificato_formato`, `certificato_impronta`; the same quantities for the certificates of the children.

### 9.3 Times

Monotonic clock, in microseconds: `tempo_ricerca` (closures excluded), `tempo_chiusure`, `tempo_estrazione`, `tempo_scrittura`, `tempo_autoverifica`, `tempo_totale`; `tempo_letture_database` measured by sampling (one read every 64, multiplied, declared as an estimate). The time of `dama_verify` is measured by whoever runs it (test or manager) and recorded next to the statistics: DESIGN 4.5 asks for discovery, extraction and verification to be separate.

### 9.4 Memory

`memoria_picco_rss` (from `/proc/self/status`, VmHWM), `tt_byte`, `archivio_byte_picco`, `pendenti_byte_picco`, `database_indice_byte`.

### 9.5 Reproducibility

`configurazione.txt` contains: every parameter of 2.8 with the effective value (default ones included); root, goal, mode; embedded digest of the rules; identity of the database and folder; `--ablazione`; SHA-256 of the executable; compiler and compilation options (embedded at compile time); digest of the lemma file; machine name; date. The search uses no random seeds (3.11); the test generators record their own seed in their own reports.

---

## 10. Test plan

General rule: every certificate produced by any test goes through `dama_verify cert` (with `--grafo`, `--db finta` or `--db kingsrow2` as the case may be, and `--pacchetto` for the lemmas), and the test fails if the first line is not `VALIDO` ("valid"). For the abstract instance and for the fake tables the checker of `ref/` is also used (`python3 ref/dama_ref.py cert`), which must give the same verdict. Since "every certificate produced passes" is also satisfied by a solver that solves nothing (review, point 16; DESIGN 5), every set has a **minimum quota of solved cases** (10.8).

### 10.1 Set V1 — abstract graphs with truth from the oracle

- **Cases:** all the graphs of the corpus of CERTIFICATI 8.2 (`corpus/certificati/grafi/`), every node, both goals, both modes; at least 3000 random graphs of 1 to 12 nodes generated like `ref/dama_ref.py genera` (self-loops, nodes without moves of both colours, `db` lines true, false, `fuori`, certified or not); at least 500 random cyclic graphs of 13 to 200 nodes generated by the same procedure.
- **Truth:** `ref/oracolo.py` (CERTIFICATI 6.6): true sets NP_X/PE_X and certifiable sets NPc_X/PEc_X.
- **Expectations, sufficient budget:**
  - graphs without `db`: `NON_PERDE` ⇔ node in NP_X; `PERDE` ⇔ node in PE_X; in both modes;
  - `certo` mode: `NON_PERDE` ⇒ node in NPc_X; `PERDE` ⇒ node in PEc_X; node in NPc_X \ PEc_X ⇒ `NON_PERDE`; node in PEc_X \ NPc_X ⇒ `PERDE`; node in both (inconsistent database, like G10) ⇒ one of the two, with a valid certificate;
  - `indizi` mode: `NON_PERDE` ⇒ NPc_X; `PERDE` ⇒ PEc_X; with true labels (consistent with the true values): `NON_PERDE` ⇔ NP_X and `PERDE` or `PERDE_INDIZIO` ⇔ PE_X;
  - never `IGNOTO`.

### 10.2 Set V2 — small real positions with truth from the rules

- **Cases:** all valid positions with 2 and 3 pieces and a stratified sample (side to move, kings, captures, threats) of positions with 4 pieces and, where the reachable graph stays under 10^5 positions, with 5 pieces; the positions R1–R5 of CERTIFICATI 8.3. Both goals.
- **Truth:** oracle of `ref/` on the explicit reachable graph of the position (`ref/generatore.py`, already used up to 20 146 positions for R5), without database. When `retro/` exists (DESIGN 4.4), its values too.
- **Runs:** `database nessuno` (everything down to the positions without moves); then a fake table built with the true values of the positions up to 2 pieces (like SCANSIONE 7, "fake table with those values").
- **Expectations:** outcome equal to the truth, no `IGNOTO` with the test budget.

### 10.3 Set A — ablation

- **Cases:** positions with k pieces, 3 ≤ k ≤ 8 locally (the available database has 2–8 pieces), up to 10 on the cluster when the files are there. Roots: valid leaves of the full database, stratified by goal, label (`non_perde_X` or `perde_X`), side to move, kings, material balance; plus a stratum of positions excluded from the domain (capture or threat) with exact value from the diagnostic of the scan (`dama_verify scansione dettaglio`, SCANSIONE 3.2). Separate samples for transposition families (DESIGN 5, phase 5).
- **Runs:** database limited to k − m pieces, m ∈ {1, 2, 3} (with k − m < 2: no database); for every case both modes: `indizi` (NON_PERDE stratum) and `certo` (both strata; it is the only way to obtain certified `PERDE`, which go down to the positions without moves: CERTIFICATI 9.2 point 3).
- **Expectations and alarms:**

| Label of the full database | Outcome | Interpretation |
|---|---|---|
| `non_perde_X` | `NON_PERDE` | expected |
| `non_perde_X` | `PERDE` (valid certificate) | **alarm**: a proof of loss, which does not use the database, contradicts the label. If the scan is complete for that slice (SCANSIONE 5.3) it is an error of the trusted base and everything stops; otherwise it is a violation of the database that the scan will have to find |
| `non_perde_X` | `PERDE_INDIZIO` | possible only with a wrong hint among the smaller leaves: reported as a database discrepancy |
| `perde_X` | `PERDE` or `PERDE_INDIZIO` | expected |
| `perde_X` | `NON_PERDE` | optimistic win label (SCANSIONE 2.5, 3.3): **result on the database**, to be reported in full; it is not an error of the solver |
| any | `IGNOTO` | counts against the quota (10.8) |

### 10.4 Cycles: adversarial tests

- **C1** the counterexample of the review (4.6, cases 1–4) as an abstract graph: roots A and B, both goals, all permutations of the order of the successors, immediate and deferred evaluation, TCA yes and no, ε ∈ {0, 1/4}, table of 4 and of 2^16 entries; plus the second question in the same session (case 1, step 6). Checks: outcomes PERDE; with `--controlli-interni`, no NP record for B in the archive at any moment; `condizionali_scartati` ≥ 1 in the deferred (B, T) order.
- **C2** variant without exit (case 4): NON_PERDE with component {A, B}.
- **C3** the trap of the minimum depth alone (case 5) and its generated variants (chains of 2–6 ancestors with crossed dependencies). The test must fail with an implementation that keeps the elements with cond < d at truncation: this is tested by injecting that modification (mutation of the solver) and checking that `dama_verify` rejects. Since the order of the trap depends on the numbers (4.6, case 5), the test tries random INIZ with recorded seeds until it finds it.
- **C4** lowering (4.4.2): the graph of case 6 of 4.6, mandatory, with the correct solver (40 INIZ seeds, all certificates valid) and with the mutation without lowering, which must produce at least one certificate rejected by `dama_verify` trying random INIZ seeds. Random graphs are not enough (13, decision 1).
- **C5** graphs that send df-pn into a loop. Mandatory: `solver/tests/grafi/c5_ciclo_senza_tca.txt` (8 nodes, found among the random graphs): with TCA off df-pn runs endlessly on n0, G_W, `certo` mode, and the test requires that it be solved through at least one `STALLO` and the `CHIUSURA`; with TCA on 7 expansions are enough. To do: transcribe from the PDFs in `papers/` figure 1 of `kishimoto2010_tca_snda.pdf` (Kishimoto–Müller 2008 graph) and figure 4.2 of the thesis (`kishimoto2005_thesis.pdf`, appendix A). With TCA off and guard on they must be solved through `STALLO` and `CHIUSURA`; with TCA on it is recorded whether stalls are needed.
- **C6** real positions: in real draughts a cycle has at least 4 plies (every move changes only the pieces of the side moving), so the two-node counterexample does not exist as such. Among the positions with 3–5 pieces and at least one king, those in which a search without database gives `condizionali_scartati` > 0 and a certain outcome are searched for automatically; the first 50 by number of discards become regression tests with the truth of 10.2.
- **C7** completeness with unlimited memory (4.3.4): all graphs of 10.1 and 10.2 with guard L ∈ {1, 10, 10^6}, Q ∈ {1, 64}, table large enough not to replace: no `IGNOTO`, outcome equal to the oracle. It is not required that with L = 1 every case goes through the closure: the guard counts the iterations since the last progress event and on small graphs almost every iteration expands a new node (E1), so many cases are solved without stalls (on the corpus with L = 1: 44 cases out of 1 136 went through the closure). Guaranteed and checked: termination with the root solved (4.3.4) for every L and Q; the test counts and reports the cases that went through the closure (13, decision 4).

### 10.5 Comparison with an elementary solver

A second solver, trivial and independent of the df-pn logic (separate file, no code in common with `MID`, table, archive, PEND; it uses only the instance of 8.1):

```
valore(n, percorso):                       // ricorsione esplicita in profondità
  se n ∈ percorso: NON_PERDE               // gioco del primo ciclo (4.1)
  classifica n: terminali secondo 3.1 (con la modalità scelta)
  nodo di X: NON_PERDE se qualche figlio vale NON_PERDE, altrimenti PERDE
  nodo di Y: PERDE se qualche figlio vale PERDE, altrimenti NON_PERDE
```

Without memory (at most it stores the refutations obtained without hints, which do not depend on the path). For the certain/hint distinction v1 is computed in `indizi` mode and v2 in `certo` mode.

Expectations, on all the cases of 10.1 and 10.2 (where it is fast enough: graphs up to 30 nodes, positions up to 4 pieces): df-pn gives `NON_PERDE` ⇔ v1 = NON_PERDE; `PERDE` ⇒ v2 = PERDE; `PERDE_INDIZIO` ⇒ v1 = PERDE. The elementary solver is in turn compared with the oracle of `ref/`.

### 10.6 Robustness and invariants

On V1, V2 and a sample of A:
- tiny table (4, 16, 256 entries), medium, large; ε ∈ {0, 1/4, 1}; immediate and deferred evaluation; TCA yes and no; random INIZ within [1, 1000] with recorded seed (the outcome must stay the same when it is certain, and every certificate must pass);
- `--controlli-interni`: after every exit the invariant (a)–(c) of 4.4.3, the local validity of every new archive record and the decrease of the ranks are checked by brute force; any violation is an internal error;
- determinism: two runs with a budget in expansions give statistics (except the times) and certificates identical byte for byte;
- budget: interruptions at every value of `max_espansioni` from 1 to 200 on 20 cases: no crash, no invalid certificate, PEND empty and no residual lock in the table after the interruption.

### 10.7 Extraction and self-verification

- Injected omissions: 1, 10 and 50 % of the records are removed at random from the archive before extraction; extraction must recover (6.6) or give `IGNOTO(estrazione_fallita)`, never an invalid certificate; for PERDE the cycle case is also provoked (remove a record used by another and let the supplementary search pass through the second).
- Errors injected in writing (a wrong witness, a lowered rank, an omitted successor, a non-certified PERDE `foglia` record): self-verification finds them, and `dama_verify` gives the expected code (CERTIFICATI 7.2).
- Binary: for every certificate of V1/V2 of the draughts instance, the text → binary conversion of the solver's writer is identical byte for byte to `dama_verify converti`.

### 10.8 Minimum quotas and exit criteria of phase 4

The numbers below are the proposal of this document; the coordinator fixes them **before** running (question 12.4 D3).

| Set | Budget per case | Required quota |
|---|---|---|
| V1, V2 | `max_espansioni` 10^7, table 256 MiB | 100 % solved; 100 % in agreement with the truth |
| A, m = 1 | 10^7 expansions | for every stratum (goal × label × k) with at least 20 cases: ≥ 95 % solved with a certain outcome in the appropriate mode |
| A, m = 2 | 10^8 expansions | ≥ 80 % per stratum |
| A, m = 3 | 10^8 expansions | measured and reported, without quota |
| A, overall | — | at least 1000 verified `NON_PERDE` certificates and at least 300 verified `PERDE` certificates, with at least 50 `PERDE` for every k ≥ 4 |
| C1–C7 | — | 100 % |

Exit of phase 4 as far as the worker is concerned (DESIGN 5, phase 4): all quotas; no unexplained discrepancy; 10.5–10.7 passed; statistics and configurations archived with the test reports.

---

## 11. Minimal manager (phase 4)

Limited purpose (DESIGN 5, phase 4): split a small subtree into jobs, keep the results, restart after an interruption, tolerate duplicate or stale results, compose a certificate of the root with references to the certificates of the jobs. The full manager (proof-number selection with MF-VE pre-update, PBS, several nodes, DESIGN 4.6) is phase 6. The manager is not trusted: every result it uses goes through the verifier.

### 11.1 State folder

```
<stato>/
  CONFIG                  immutabile dopo la creazione
  GENERAZIONE             intero g
  LOCK                    file per il blocco esclusivo
  registro/registro.<n>.log
  certificati/<sha256>.txt|.bin
  lavori/<id>/            richiesta.txt, esito.txt, statistiche.txt, figli.txt, figli/, configurazione.txt, stdout, stderr
  composizione/           certificati di composizione (anche in certificati/)
```

- `CONFIG`: format version, root (FEN), goal, mode, digest of the rules, type and digest of the database and its folder, path and SHA-256 of `dama_verify` and of `dama_solver`, initial split depth D, initial budget B0, maximum number of attempts R, parallelism P (local processes). A change of configuration requires a new folder.
- **Durable writing** of every file: write to `<nome>.tmp`, `fsync` of the file, rename, `fsync` of the folder (DESIGN 4.6: the rename alone is not enough).
- **Ledger**: ASCII lines `<seq> <g> <tipo> <campi> <crc32 della riga in esadecimale>`; `fsync` after every group of lines. Types: `NODO <fen> <genitore|->`, `LAVORO <id> <fen> <modo> <budget> <tentativo>`, `ESITO <id> <esito> <sha certificato|-> <sha esito.txt>`, `VERIFICA <sha certificato> <VALIDO|NON_VALIDO> <sha verificatore> <premesse>`, `FATTO <fen> <NON_PERDE|PERDE> <sha certificato>`, `COMPOSIZIONE <sha> <radice>`, `ALLARME <descrizione>`. On resumption, a final line with a wrong CRC or truncated is discarded (it is the tail of an interruption); a wrong line in the middle of the ledger is an error that stops the manager.
- `id` of a job = SHA-256 of (FEN, goal, mode, budget, attempt): rerunning the same job produces the same `id` and the same folder.
- `certificati/` is content-addressed: a duplicate has the same name and is not rewritten.

### 11.2 Invariants

- **M1** A **fact** (solved node) exists only after a `VERIFICA ... VALIDO` line for a certificate with the right root, type and goal, verified in full mode with the database and the rules of `CONFIG`, followed by `FATTO`. Outcomes `IGNOTO` and `PERDE_INDIZIO` are **estimates**, never facts (DESIGN 4.6: estimates, hypotheses and verified results stay separate).
- **M2** Every certificate cited in the ledger exists in `certificati/` with the right digest; on resumption the digest is rechecked, and a missing or altered file brings the fact back to "not solved" with an `ALLARME` line.
- **M3** Every operation is idempotent: replaying the ledger twice gives the same state; a job run twice produces at most a duplicate `ESITO`, ignored.
- **M4** A stale result (from a previous generation, or for an already solved node) is accepted if its certificate is valid: one more fact does no harm. A fact is never overwritten.
- **M5** Two opposite facts for the same (node, goal) are an **alarm of the trusted base or of the premises**: the manager stops.
- **M6** A single active manager: at start-up it takes the exclusive lock on `LOCK` (`flock`); if it does not manage, it exits. Then it increments `GENERAZIONE` (durable write) and writes every line with its generation; before every write it rereads `GENERAZIONE` and stops if it finds a higher one (DESIGN 4.6: a new manager excludes the previous ones).
- **M7** The certificate of the root is written only from facts and passes a full verification (`dama_verify cert --pacchetto certificati/`) before the `FATTO` line of the root. Incremental verification and verification with open obligations (CERTIFICATI 4.6) are not implemented in `verify/` and are not used.

### 11.3 Algorithm

1. **Start.** Upper graph G: breadth-first visit from the root down to depth D, with transpositions merged (key = position); the terminals of 3.1 are leaves of G. The nodes at depth D (non-terminal) are the **frontier**.
2. **Jobs.** For every frontier node without a fact: a job with the mode of `CONFIG`, budget B0, `--certificati-figli`, lemmas = all the facts that concern it (optional). Run in at most P local processes.
3. **Collection.** For every outcome: if there is a certificate, `dama_verify cert` (with `--pacchetto` of the cited lemmas), recording of `VERIFICA` and, if valid, `FATTO`. The certificates of the children (6.9) also become facts if valid. An invalid certificate is a solver bug: `ALLARME`, the job is marked failed and is not retried automatically.
4. **Evaluation of G** with the facts as terminals: NON_PERDE greatest fixed point and PERDE least fixed point with ranks, like the closure of 4.3.2, where frontier without fact = neither good nor bad; the hints are used only to choose what to do next.
5. **Composition.** If the root is in the greatest fixed point: NON_PERDE composition certificate (CERTIFICATI 4.7) with one record for every upper node of the component (`scelta`: first good successor in the order of 3.11; `tutte`), one exit for every node solved by a job, towards the certificate that contains it; cycles in G are admitted (CERTIFICATI 4.4). If the root is in the PERDE least fixed point: PERDE certificate with height ranks and exits towards PERDE certificates (the references stay acyclic because the certificates of the jobs do not cite the composition). Full verification, `COMPOSIZIONE`, `FATTO` of the root.
6. **Otherwise**, for every frontier node with outcome `IGNOTO`: new attempt with double budget up to R attempts; then **split**: the node enters G as an internal node, its children become frontier (the per-child data, 2.6, tell which are already solved and give estimates for the others). A node with `PERDE_INDIZIO`: in `indizi` mode it stays frontier with the estimate "probably lost"; if the composition needs it (a node of Y that prevents the NON_PERDE fixed point), it is relaunched in `certo` mode or split.
7. **End**: root solved, or no job possible any more within the limits: report with closed and open nodes and estimates.

### 11.4 Restart

At start-up: lock, generation, reading of `CONFIG`, rereading of the ledger (discarding the broken tail), check of the digests of the cited certificates (M2), verification of the certificates with `ESITO` but without `VERIFICA`, requeueing of the jobs with `LAVORO` but without `ESITO` (any `.tmp` files left are deleted). Then it resumes from step 3.

### 11.5 Tests of the manager

- forced interruption (`kill -9`) at random points: during a job, during the addition of a line, during the writing of a certificate, between `VERIFICA` and `FATTO`; 100 interruptions per run; the final state and the certificate of the root must be valid and have the same outcome as a run without interruptions;
- jobs run twice; outcomes of a previous generation; an altered certificate in `certificati/` (M2); an outcome with an invalid certificate (M1, alarm); a second manager on the same folder (it must exit; with the lock removed by hand, the first stops at the first write after the change of `GENERAZIONE`);
- exit of phase 4: a small subtree proved from zero to the certificate of the root, copied (only `certificati/`) to a machine or a folder without the state of the search and verified there with full `dama_verify`.

### Clarifications after the implementation of the minimal manager

Choices made while writing `manager/` (`manager/README.md`) where sections 11.1–11.5 were silent. They do not change the invariants M1–M7.

| # | Clarification | Reason |
|---|---|---|
| C1 | The minimal manager is in Python 3 with the standard library only | DESIGN 4.1 (Python for the tools); the manager is not trusted |
| C2 | A fact concerns only the **root** of a certificate (of the job or of a child, 6.9). Several valid certificates for the same (node, type) all remain facts; the composition uses the one with the smallest digest | M4 ("a fact is never overwritten"); the outcome does not depend on the order of arrival of the results |
| C3 | New line type `ONDA <k> <n>`: the n following lines (`NODO`, `LAVORO`) of a planning step form an all-or-nothing group; a group truncated at the end of a file is discarded on resumption. Evaluation, composition and planning happen only between one wave and the next | Without groups, a resumption halfway through writing a wave would plan from a different state: result and certificate of the root would depend on the interruptions |
| C4 | `NODO c p` is written for **every** successor c of every expanded node p; a node is internal if and only if it appears as a parent. The graph G is reconstructed from the ledger and the rules | The format of 11.1 did not say which nodes are expanded |
| C5 | The worker writes in `lavori/<id>.g<g>.tmp/`; once the process is over, the manager writes the exit code in `codice` and renames the folder to `lavori/<id>/`; then it copies the certificate into `certificati/` and writes `ESITO`. On resumption a folder `lavori/<id>/` without `ESITO` is a result of a previous generation and is accepted (M4); the `.tmp` folders are deleted. The local workers die with the manager (`PR_SET_PDEATHSIG`) | An orphan worker cannot mix its files with those of a new run of the same job |
| C6 | No lemmas to the jobs (11.3 point 2 made them optional) | With P > 1 the set of facts at launch time depends on the order of arrival, and `id` (11.1) does not contain the lemmas: the same `id` would give different results. To use them, the `id` must include the digest of the lemma file and the lemmas must be fixed at the start of the wave |
| C7 | Budget in expansions only: attempt t = B0·2^(t−1), t = 1..R per mode; a maximum time per job (`secondi_lavoro`, off by default) is only a protection and counts as an interruption | Reproducibility (1.2 point 4) |
| C8 | Jobs only for the open nodes reachable from the root through internal nodes not yet decided | A decided node needs nothing else; the set only shrinks |
| C9 | Hints (`PERDE_INDIZIO`, or hint leaf of G in `indizi` mode): they are relaunched in `certo` mode (attempts 1..R from B0, then split) only if the root is not in the NON_PERDE greatest fixed point computed considering good all the other open nodes still workable and bad the hints, the blocked and the exhausted ones | Operational reading of "if the composition needs it" (11.3 point 6) |
| C10 | Worker killed (signal or manager time): `ALLARME lavoro_interrotto` and new run of the same `id`, up to 3 times, then `ESITO <id> ERRORE`. Non-conforming output files (wrong digest of `esito.txt` or of the certificate, different root/goal/mode, code 2 or 3, code inconsistent with the outcome): `ALLARME esito_non_valido`, `ESITO <id> ERRORE`. `ERRORE` and main certificate `NON_VALIDO` block the node (no new automatic attempt, 11.3 point 3) | A deterministic worker would repeat the same error |
| C11 | `VERIFICA <sha> <VALIDO\|NON_VALIDO> <sha verificatore> <campo>`: for `VALIDO` the premises joined by `;` with `_` in place of spaces (or `-`), for `NON_VALIDO` the error code. The certificates of the jobs are verified without `--pacchetto` (without lemmas they have no references), the composition with `--pacchetto certificati/` | Format of `<premesse>` not defined in 11.1 |
| C12 | M2 extended: an altered certificate is restored from an intact copy in `lavori/` (`ALLARME certificato_ripristinato`); a certificate that refers to an excluded one is excluded too. M5 also holds between a fact and a terminal of G (rule or database label) | Otherwise a composition certificate with a broken reference would remain a fact |
| C13 | If the root has a fact (D = 0, or certificate of a child in a cycle), the certificate of the root is that of the fact and nothing is composed | The fact has already passed full verification (M7) |
| C14 | `CONFIG` also contains: instance (`dama`/`astratta`), copy of the abstract graph or of the fake table in the state folder, ablation, `max_nodi` of G, `max_interruzioni`, `secondi_lavoro`, additional worker options. The digest of the `kingsrow2` database is obtained with `egdb_tool manifesto` (neither `dama_solver` nor `dama_verify` prints it) | Jobs reproducible from `CONFIG` alone |
| C15 | Two managers alive for a moment on the same folder (M6, `LOCK` removed by hand): (a) the temporary files have names specific to each process, `<nome>.<pid>.<g>.<n>.tmp`, never shared; (b) the generation is taken by creating `registro/registro.<g>.log` exclusively, then `GENERAZIONE` is written; a manager owns the folder if `GENERAZIONE` is its own, if `LOCK` is still the file it locked and if no ledger of a higher generation exists; (c) ownership is checked before every group of lines and before every rename, and after every system error in a durable write: if it is no longer its own, the manager stops with code 5, even when the first symptom is an error such as a vanished temporary file; (d) new line type `AVVIO <g> <pid>`, first line of every generation: the lines that an excluded manager adds to its ledger after the `AVVIO` of the next one (check and write are not atomic) have sequence numbers ≥ that of the `AVVIO` and are discarded on rereading | Repeating the M6 test on a faster machine, the first manager died with code 1 (rename of a shared `.tmp`, deleted by the second) instead of stopping with 5 |

### Clarifications after the manager for the pilot

`docs/GESTORE_PER_IL_PILOTA.md` adds a second policy, `crea --politica pn`; the policy of 11.3 remains, as `onde`, and is the default. The sentences of 11.1–11.4 and of C3, C6, C7, C11 below no longer hold **for the `pn` policy** (for `onde` they still hold); the invariants M1–M7 remain, with the precisions of C21–C23.

| # | Clarification | Reason |
|---|---|---|
| C16 | `pn` policy: no waves (against C3). A logical machine consumes the results in the order of the `LAVORO` lines (`sequenza fissa`) and decides one step at a time, at most L jobs decided and not consumed (`finestra`, in CONFIG); every step is an all-or-nothing group `PASSO <k> <c> <n>` (n `NODO`/`LAVORO` lines, c = jobs consumed when it was decided). Decided jobs and certificate of the root depend only on CONFIG and on the results of the workers, not on P nor on the times nor on the interruptions. With `sequenza libera` the results are consumed on arrival: same outcome, certificate that can change | The barrier between the waves left up to 54% of the slots free (PROFILO_CATENA 3) |
| C17 | `pn` policy: work is done on the open node chosen by the proof numbers of the upper graph (estimates from the `figli.txt` of the jobs, nodes with a job in flight excluded); budget of the first attempt from the work already spent under the node by the parent, then × `crescita` up to `budget_max`, then split (against C7 and 11.3 point 6: no longer B0·2^(t−1) and R attempts). The hints are worked in `certo` mode only when the root can no longer be closed NON_PERDE (the same condition as C9, obtained from the numbers) | Splitting by depth and short attempts: 89–96% of the expansions in IGNOTO jobs (PROFILO_CATENA 3, 5.1, 8) |
| C18 | `pn` policy, `lemmi si`: attempt t+1 of a node receives as lemmas (2.5) the certificates of the children of its previous attempts (against C6). The `id` of the job is SHA-256 of (FEN, goal, mode, budget, attempt, digest of the lemma file) (against 11.1); the lemma file `lemmi/<sha>.txt` and the certificates it cites are durable before the `LAVORO` line, which carries the digest as sixth field | It is the condition that C6 set; the lemma is not a fact: the certificate that cites it is verified with its closure |
| C19 | A certificate of a job that has references (lemmas) is verified with `--pacchetto` of its closure (against C11, which always verified them without package) | CERTIFICATI 4.3, 4.5: the verifier rechecks every certificate of the closure |
| C20 | `pn` policy: a fact used by the evaluation is a verified certificate that is the main one of a consumed job, or the certificate of a child of a consumed job for a node of G, or the composition of the root; M5 instead looks at every verified fact of the ledger | The logical state must not depend on the times of the early verifications |
| C21 | Packed job folders (`esegui --pacchi si`, default with `pn`): after `ESITO` and the copies, `lavori/<id>/` becomes a compressed record of `pacchi/pacco.<g>.<k>.dat` and is removed (against 11.1, which kept them). M2 restores a certificate from a pack too | Disk: ~10 files per job (PROFILO_CATENA 7) |
| C22 | New line `POTATURA <sha>`: a certificate removed on purpose (final pruning at the closing of the root: only the closure of the certificate of the root remains). A pruned certificate is no longer cited for the purposes of M2 and is no longer a fact (makes M2 precise) | DESIGN 4.7: the certificates on which the final proof depends are kept |
| C23 | Restart (11.4) from a snapshot of the state plus the subsequent lines (`esegui --istantanea N`); the ledger files covered by two snapshots are removed; the ledger of a generation can continue in segments `registro.<g>.<k>.log`. The M2 check on resumption skips the certificates whose size and date coincide with the snapshot (`--controllo-completo` rereads them all); M7 remains the full verification of the closure of the composition, with the package reduced to the closure (no longer the whole `certificati/`) | Cost of the restart at campaign scale (PROFILO_CATENA 9, item 8) |
| C24 | `pn` policy with `crea --continuazione si` (CONFIG version 3): the attempts of a node form **chains**; an attempt that follows an `IGNOTO` with a budget that fits in the table budget of the chain (`catena`·first budget, at most `budget_max`) is the same job with more budget: same lemmas (those of the first job of the chain, against C18 which gave the certificates of the children of the previous attempts: they are already in the archive of the chain), same `--espansioni-tabella`. The `LAVORO` line has two more fields, `<budget della tabella> <lavoro continuato|->`; the table budget enters the `id` (against 11.1) | Determinism: the `LAVORO` line describes the job as if it were run from scratch, and it is; continuing it or not gives the same files (L1) |
| C25 | `esegui --esecutore servizio --sessioni N`: a job that can still grow in its chain runs as `sessione`; its suspended session is kept as long as a job can continue it (at most N, and with `--memoria-gb` within the memory limit); the next job of the chain continues it instead of starting again. Losing a session (interruption of the manager or of the service, abandonment, refusal) only means rerunning the job from scratch. Sessions do not enter the ledger | Like P, `--sessioni` changes when and at what cost the jobs run, never which ones nor their results |
| C26 | The `ESITO` line and the job folder are the usual ones for a continued job too; M1–M7 do not change | Continuation is only a cheaper way of producing the same files |

---

## 12. Choices, departures, inconsistencies, questions

### 12.1 Choices made here where the literature and DESIGN did not decide

| # | Choice | Reason |
|---|---|---|
| S1 | Two modes for the non-certified loss labels: `indizi` (hint terminal) and `certo` (internal node) | DESIGN 2.3 wants the hints as guidance; DESIGN phase 4 wants certified PERDE on the sets, which cannot stop at the Kingsrow labels (CERTIFICATI D6, 9.2) |
| S2 | 64-bit integers, MAXF = 2^62 distinct from INF = 2^63, saturated sum | Avoids the case of [K10] p. 112 (numbers beyond the value used as ∞) and never confuses a large value with a solved node |
| S3 | ε = 0 in the reference configuration, rational parameter | [PL07] §4.1 finds ε = 1/4 on Atari Go and LOA; the gain on draughts is to be measured (DESIGN phase 5); the tests run with several values |
| S4 | Reinitialization to INIZ of the nodes whose conditional results are discarded | Analogous to the reinitialization of the base entries of [KM04] p. 647, [K05] p. 47 |
| S5 | Immediate evaluation of the children as reference, deferred as alternative | [S12] §5.2 p. 141 (immediate evaluation) and fig. 5 p. 139 (`IsTerminal` at the entry); terminals discovered at once halve useless visits, at the cost of one read per child |
| S6 | The node that exits open stores the numbers computed before the truncation | Consistency with the exit condition; avoids an immediate reselection without progress |
| S7 | Explicit dependencies (PEND) instead of the GHI solution with twin entries and simulation | In the one-sided scenario (4.1) they are enough; they produce closed components to be archived; [KM04] requires keeping all solved nodes in the table (p. 649), which does not hold with bounded memory |
| S8 | Stall guard with explicit closure and forced expansion as progress guarantee; TCA as efficiency | Without a verifiable completeness result for TCA ([K10] p. 113; [S12] §6.3), the guarantee must come from a proved mechanism (4.3.4). Nagai's rule "increase the thresholds when no new nodes are expanded for a while" ([S12] §6.3, p. 145) is close, but without proof |
| S9 | Hypotheses represented by minimum depth plus creation mark | Minimal information that makes discharge, lowering and truncation correct (4.4.3); more precise than "store nothing that touches a repetition", less costly than explicit sets |
| S10 | 40-byte table entry with md, work and state | Fields needed by TCA (md) and by replacement (work, [S12] §5.1) |
| S11 | 4-entry buckets, replacement of the entry with minimum work, archive copies sacrificed first | Scheme cited by [S12] §5.1 p. 140; the copies are redundant with the archive |
| S12 | Append-only archive during a job; terminals not archived | Explicit and simple policy (DESIGN 4.5); terminals are recomputed with a pure function |
| S13 | `database nessuno` in certificates without `foglia` | PERDE certificates and certificates without leaves verifiable without database; no useless `E_DATABASE` |
| S14 | `tutte` for every node without moves | Does not require a declared database (`foglia` requires it: `E_FOGLIA_SENZA_DATABASE`) |
| S15 | No colour canonicalization in the basic solver | Section 7 |
| S16 | Search written against an abstract instance interface | Same tests as the checker on hand-made graphs, exact counterexamples, oracle of `ref/` |
| S17 | PERDE ranks recomputed as heights at extraction | Makes extraction independent of the archiving order and of the supplementary searches (6.5) |

### 12.2 Departures from DESIGN.md and interpretations

1. **DESIGN 2.3 and phase 4** indicate TCA as the progress mechanism on cycles. Here TCA is present, but the guarantee of termination and completeness comes from the stall guard with closure (4.3), because the result of Franz et al. (review, point 11) is not available and its model (stored repeated proofs) does not coincide with this one (discardable conditional proofs).
2. **DESIGN 4.5**, interface: "PERDE (+ certificate with ranks if the bases are valid, otherwise hint)" becomes two distinct outcomes, `PERDE` and `PERDE_INDIZIO` (2.2), plus the modes of 2.3.
3. **DESIGN 4.3**: "the position–goal pair is canonicalized" is read as "when canonicalizing, the pair is canonicalized". The basic solver does not canonicalize (section 7).
4. **DESIGN 4.2**, `egdb/`: "heuristic resolution of excluded positions" is admitted only as initialization of the numbers, never as a terminal value (8.2).
5. **DESIGN 4.5**, "lemmas already verified": the format of the lemma file was not defined; it is defined in 2.5.
6. **DESIGN 4.6** (data for the children, initialization with a declared heuristic): the part of the worker is 2.6; the choice of the heuristic in the minimal manager is "estimates of the job for the explored children, INIZ for the others" (11.3, step 6).
7. **DESIGN 4.6**, verification of candidate sets with jobs in progress: the minimal manager verifies only complete packages, because `--aperti` and `--registro` are not implemented in `verify/` (`verify/README.md`).
8. **DESIGN phase 4**, "both outcomes certified on the sets": for set A, the PERDE are obtained only in `certo` mode, expanding down to the positions without moves (as already noted in CERTIFICATI 9.2 point 3); the quotas of 10.8 take this into account.
9. **DESIGN phase 4**, set V "small positions solved by `retro/`": `retro/` does not exist yet; the truth comes for now from the oracle of `ref/` on the explicit reachable graph (10.2).
10. **DESIGN 4.4 point 5 and 3.1** (memory not confined by PBS): the memory budget is declared and checked by the solver itself (`memoria_dichiarata`, 2.4).

### 12.3 Inconsistencies or points to correct in the existing documents

1. **DESIGN 8 point 5 and 9 (point 11)** are in tension: the table of the accepted review says that Franz et al. proved the completeness of df-pn with TCA, while 8.5 still lists it as to be checked; the text is not in `papers/`, and [K10] p. 113 and [S12] §6.3 give it as open. It must be clarified, and the theorem must not be cited until it has been read.
2. **DESIGN 2.3** says that hypotheses "never leave the worker"; **DESIGN 4.5** foresees as an extension jobs with external hypotheses. Compatible, but CERTIFICATI 4.5 says that conditional results have no representation in format 1: an extension would have to use NON_PERDE certificates with an exit towards the certificate of the root of the job (cycles of NON_PERDE references admitted, CERTIFICATI 4.4) and the `--aperti` mode, which does not exist today.
3. **DESIGN 4.2** attributes to `egdb/` a "heuristic resolution of excluded positions", which read literally would contradict DESIGN 2.5 ("positions outside the domain are not leaves"). It must be made precise as in 12.2 point 4.
4. **SCANSIONE 5.5**: the premise `COERENZA` of the 2–8 piece database is discharged only with `COMPLETA_FINO_A 8`; today the scan is complete up to 5 (`RISULTATI_SCANSIONE.md`). All certificates with leaves produced in phase 4 will have premises not yet discharged: fine for the tests, but the exit criterion of phase 4 does not say whether it requires it.
5. **Colour conventions**: `core` uses `WHITE = 0`, `egdb_raw` uses `Color::Black = 0, White = 1`. It is not an error, but it is a trap for the adapter (8.2) that the tests 8.5 must cover.
6. **DESIGN 4.4 point 5** calls page sharing "to be measured"; `egdb_raw` has no private cache: the property holds by construction for the mapped data, not for possible future caches of `egdb/`.

### 12.4 Open questions for the coordinator

| # | Question | Proposal |
|---|---|---|
| D1 | Accept stall guard + closure (4.3) as progress guarantee, with TCA as efficiency? Obtain and read Franz et al. (IJCAI 2022) to understand whether TCA alone would be enough in our model? | Yes to the guard; read the paper before phase 5 |
| D2 | Default mode of the manager's jobs and use of `PERDE_INDIZIO` | `indizi`; hints guide the choice of lines, they never close anything |
| D3 | Minimum quotas and budgets of 10.8; default values of L, Q, ε, archive | The proposed ones, to be fixed before the runs |
| D4 | Ablation: is declaring the identity of the full database enough, or is the `database_ridotto` of SCANSIONE 5.5 wanted to discharge the premises of the small leaves with the slices already scanned? | Full identity now; decide `database_ridotto` together with the scan |
| D5 | Does the exit criterion of phase 4 require discharged premises? | No: it requires `VALIDO` with the premises printed and recorded |
| D6 | Extension with certificates conditional on the root of the job (12.3 point 2) | After phase 5, if the measurements show many `ripetizione_radice` |
| D7 | Archive eviction policy when memory is not enough | Phase 5, with the tests of 10.7 |
| D8 | Text/binary threshold and maximum size of the certificates of the children returned with `IGNOTO` | 10^6 records; certificates of the children within the extraction budget |
| D9 | Must the minimal manager handle two goals in the same state folder? | No: one folder per goal |
| D10 | The `PERDE` in `certo` mode on positions with kings are deep by nature: without certified loss labels the proof goes down to "X without moves" (CERTIFICATI 9.2 point 3), with paths beyond 10^5 plies at 5 pieces (13, decision 7) and quotas of set A missed at k = 5 within 60 s per job. How to treat them in the laboratory (heuristic initialization, depth, budget)? | They are not on the critical path: for the final draw result only NON_PERDE certificates are needed (DESIGN 2.2); the PERDE in `certo` count for diagnosis and for the case in which the game turns out not to be a draw. Measure with the runs of set A on the cluster before deciding |

---

## 13. Errata and decisions after the basic implementation

Decisions of the coordinator (2026-11-13) on the problems found while writing and testing `solver/` (basic solver, `solver/README.md`). The text of the sections indicated is already corrected accordingly.

| # | Change | Where | Reason |
|---|---|---|---|
| 1 | The step-by-step of case 5 of 4.6 is corrected: the order of the trap occurs only at a later entry into b (example reproduced with random INIZ); case 6 added, mandatory graph for lowering (C4) | 4.6, 10.4 C3/C4 | With the thresholds of 3.6 the first entry into b exits at once; the mutation without lowering does not fail on random graphs |
| 2 | A lemma on the root is ignored; the root is searched normally | 2.5, 3.9 | A certificate cannot have the root as an exit (CERTIFICATI 2.5, `E_RADICE_ASSENTE`) |
| 3 | The parent remembers for the whole activation the terminals returned by the children; the clock is also checked every 1024 iterations of `MID` and of the closure; new optional ceiling `max_attivazioni` (`--max-attivazioni`, off) | 2.4, 2.8, 3.7 | Activations that end on a terminal do not expand and do not consume budget: with a tiny table a job made 1 114 780 activations for 5 004 expansions |
| 4 | Removed from C7 the requirement "with L = 1 every case goes through the closure"; written what is guaranteed and checked | 10.4 C7 | False: the guard is reset at every first expansion; on the corpus only 44 cases out of 1 136 |
| 5 | Default guard L = 10^4 (it was 10^6); L and Q are laboratory parameters (phase 5) | 2.8, 4.3.1 | Measurement on `B:WK1:B17`: with 10^6, 10^6 expansions are wasted per stall; 10^4 solves with 32 955 |
| 6 | With `certifica_perde`, on the switch to `certo` the `INDIZIO` entries of the table are removed | 2.3 | In `certo` `stato` must never return `CONF(indizio)` (3.10) |
| 7 | `max_profondita` stays 10^5; exceeding it explicitly gives `IGNOTO` with reason `profondita`; question D10 added | 3.7, 12.4 | The limit is reached on king endgames in `certo` mode (13 jobs out of 720 of set A) |

Moreover the executable is called `dama_solver` (1.4, 2.8, 11.1).
