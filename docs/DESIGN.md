# Weak solution of Italian draughts — design document

Status: draft 2, after the first external review (Astra, `docs/worklog/EXTERNAL_REVIEW_1.md`). The outcome of the review is in section 9.
Date: 2026-11-12.

This document is the source of truth for anyone writing code in the project. It contains no duration estimates: each phase closes when its exit criteria are met, not on a fixed date.

---

## 1. Goal

Prove the theoretical value of the initial position of Italian draughts under perfect play (weak solution), producing:

1. a **proof stored on disk and verifiable by a program independent** of the one that found it, on a machine that does not have the internal state of the search;
2. the software to find it, verify it and reproduce it;
3. a report with the measured numbers.

The game studied is: **Italian draughts with the moves of the FID regulations, with no move limits, with infinite games considered draws.** This is a definition, not a claim that the federation rules on repetition and move counting are irrelevant.

Working conjecture: the value is a **draw**. A draw proved in this model also holds under the complete federation rules, because two non-losing strategies remain non-losing if one only adds conditions that end the game in a draw. A win would require an extra argument.

The project must also work if the value turns out to be a win; that branch is provided for in the types and formats, but will be designed in detail only if needed.

### Out of scope

- Strong solution (value of every position).
- A program that plays against humans, or graphical interfaces.
- Building endgame databases beyond 10 pieces (an option evaluated only on paper).
- Proving that we have found "the fastest possible algorithm": the laboratory identifies the best configuration among declared alternatives on the measured distributions.

---

## 2. Formal definitions

### 2.1 Game

- Position = (mask of **all** white pieces, mask of all black pieces, mask of kings, side to move). No counters, no history.
- The side to move with no legal moves **loses**.
- An infinite game is a **draw**.
- The value of a position does not depend on the history. Repetition appears in the search only as a proof technique (2.3).

**The FID regulations are the norm**, transcribed in `docs/REGOLE.md` with article citations and worked examples. Kingsrow is not the arbiter of the rules. Working summary, subordinate to `REGOLE.md`:

- 8×8 board with the bottom-right square dark (mirror image of English draughts), dark squares numbered 1–32. White occupies squares 21–32 and moves first.
- Man: one diagonal step forward; captures only forward; **cannot capture a king**.
- King: one diagonal step in any direction; captures in any direction, men and kings.
- A man that reaches the last rank becomes a king and the move ends, even during a capture.
- Capture is compulsory and must be continued as long as possible. A piece cannot be jumped twice; one may pass again over an empty square already crossed.
- Priorities, as an ordered comparison between complete capture sequences: (1) number of pieces captured; (2) type of the **capturing** piece (the king prevails over the man); (3) number of kings captured; (4) sequence of the captured types, compared in order (king before man). All sequences still equivalent remain legal.
- After applying the priorities, two sequences that produce the same final position are the same move.

`REGOLE.md` (FID technical regulations 2025, section 1.1) fixes point (4) as a lexicographic comparison of the sequence of captured types: first the position of the first king, then of the second, and so on. Some existing implementations compare only the first king; how Kingsrow decides is not documented. Example E8 of `REGOLE.md` distinguishes the two cases.

The common interface of the move generators is in `docs/MOVE_GENERATOR_CLI.md`.

### 2.2 What is proved

For each player X, **G_X = "X has a strategy that avoids defeat against any play by the opponent"**.

- The initial position is a draw if and only if G_White and G_Black hold.
- If G_X is false at the root, the opponent of X wins.

Every claim about a position has one of three states, distinguished in the code types and in the files:

| State | Meaning | Certificate |
|---|---|---|
| NON_PERDE | G_X holds | closed set (below) |
| PERDE | G_X does not hold, the opponent wins | graph with ranks (below) |
| IGNOTO | neither of the two is certified | — |

(`NON_PERDE` = "does not lose", `PERDE` = "loses", `IGNOTO` = "unknown".)

**Certificate of NON_PERDE** for p: a set S with p ∈ S such that for every q ∈ S one of these holds:

- q is a **valid leaf of the database** (2.5) and the database says that X does not lose;
- it is X's turn and X has at least one legal move leading into S;
- it is the opponent's turn and **all** of its legal moves lead into S (if it has none, the condition is satisfied).

By always choosing a successor inside S, X never reaches a turn with no legal moves. A finite game cannot end in X's defeat, and an infinite one is a draw. S may contain cycles. The check is local and does not depend on the path. The verifier **regenerates the opponent's moves itself**: it does not trust the list supplied by the producer.

**Certificate of PERDE** for p: a graph with an integer rank per position, strictly decreasing along the edges of the opponent's winning strategy, ending in positions where X is to move with no legal moves, or in database leaves whose loss label has itself been certified with ranks. No loss label in the Kingsrow database is currently certified, so a PERDE certificate must be expanded down to positions with no legal moves.

A position in which the side to move has no moves is always judged by the rule, never by the database.

The complete specification of the certificates (conditions, composition, formats, errors, test suite) is `docs/CERTIFICATE_SPEC.md`.

### 2.3 Consequences for the search

The search for G_X is boolean AND/OR (OR nodes where it is X's turn) and produces results of three kinds:

- **PERDE from a finite proof on valid bases** (absence of moves, or other PERDE of the same type): independent of the path, reusable anywhere.
- **PERDE that rests on an uncertified loss label of the database, or on a search limit**: a *hint*. It guides the search and enters no certificate. In the draw scenario no final certificate needs it; a wrong hint can only cause wasted work or loss of completeness.
- **Conditional NON_PERDE**: every result that depends, directly or through other results, on the assumption that an ancestor on the current path is NON_PERDE. The dependency **propagates** upwards through the AND and OR nodes together with the set of assumptions. A result becomes unconditional only when all its assumptions are closed, that is when the candidate subgraph satisfies the conditions of 2.2. Only unconditional results enter the shared table as proved and can pass between jobs; the assumptions on a worker's stack never leave that worker.

From the start, the base solver includes a progress mechanism for cycles (TCA). Whether theoretical completeness guarantees carry over to limited memory, table replacements and parallelism is not taken for granted; it is checked by tests.

### 2.4 Trusted base

The search **is not trusted**: it can be slow or incomplete because of an error, but it cannot make the proof false, because a result is accepted only if its certificate passes the verifier.

Explicit boundary of the trusted base:

1. `docs/REGOLE.md`;
2. the **independent move generator** (`verify/`), used for *every* semantic check: certificates, resolution of the positions excluded from the database, coherence scan of the database;
3. the **raw database reader**: from position to stored value, plus coverage of the material and stored colour to move. It contains no move generation. The part of the domain that depends on move generation (no capture for either colour) is evaluated by the checker with the independent generator;
4. the closure and rank **checker**;
5. position enumeration, index conversion, side-to-move interpretation, colour transformations and file reading: everything the verifier uses. Incomplete files, out-of-range indices and malformed positions are rejected.

Outside the trusted base: search, manager, construction of the certificates, heuristics, all of `core/`.

Checksums protect against hardware errors, not against a shared logical error: that is why the rules have three independent implementations (4.2).

### 2.5 What is needed from the database

**Domain.** The database does not contain meaningful values for all positions up to 10 pieces. At a minimum, this excludes positions where the side to move has a capture, and positions where the opponent would have a capture if it were their turn. In the second case the side to move may have only quiet moves (example: white king on 14, black man on 10, Black to move), so **a capture-only search is not enough**. A value decoded outside the domain does not count as a result.

Definitions to be fixed in phase 3 by reading the documentation and sources of the library:

- the predicate "valid leaf": position in the domain, with a meaningful value read;
- the semantics of "unknown", "not available" and any partial results;
- positions outside the domain **are not leaves**: in the certificates they are expanded with all legal moves down to valid leaves, like any other position.

**Coherence.** For a draw, the terminal leaves use only "X does not lose". It is therefore enough that, for each X, the set of positions labelled "X does not lose" is closed in the sense of 2.2, **including through excluded positions**. The coherence scan checks this with the independent move generator and **the exact same valid-leaf predicate used by the certificate checker** (otherwise the argument does not hold): for every valid leaf, the successors are valid leaves with a compatible label or excluded positions that are expanded (handling cycles among excluded positions with a small fixed-point computation) down to compatible leaves.

Two consequences:

- Positions labelled as wins need not be true wins. Local coherence would not guarantee it (two positions that refer to each other can be labelled won/lost coherently while being draws).
- If the scan passes in full with our rules, the result does not depend on which rules Kingsrow used to build the data.

If the value of the game turned out to be a win, loss labels certified with ranks would be needed. In that case the Kingsrow MTC database (2–10 pieces) would be a resource to study, not a ready-made certification.

---

## 3. Constraints

### 3.1 Computing (a computing cluster, `<login-node>`)

| Resource | Value |
|---|---|
| CPU nodes | 5 (cpu01–05), each 2 × Xeon Gold 6238R = 56 physical cores, 112 threads, 503 GiB |
| `cpu` queue | at most 28 threads per job, 48 hours, 4 running jobs per user |
| Our capacity | 112 threads, the equivalent of one node |
| Scheduler | OpenPBS. It reserves but does not confine: it does not assign distinct CPUs to jobs and does not limit memory |
| Tools present | gcc/g++ 13.3, clang 18, cmake 3.28, ninja, Python 3.12, git, numactl, Open MPI 4.1. Rust absent |
| Disk | `/home` 10 GB (already over quota: **do not write there**); `/work` 50 GB; local scratch of each node, 8.7 TB, visible from the others over the network; `/beegfs` 14 TB |

Still to be determined: deletion policy of scratch and `/beegfs`; whether the nodes can connect to each other; size of the Italian 10-piece database (the English one was estimated at 150 GB by the author).

### 3.2 Rules of conduct on the cluster

- Only the `cpu` queue. The `gpu` queue and the user's jobs running there (an unrelated job of the same user) are not to be touched.
- Every job declares real threads and memory; the thread budget includes search, verification and service.
- **No subagent has access to the cluster.** Every command goes through the coordinator.
- No persistent process on the login node.

Authorisation from the client (2026-11-13): the cluster may be used **only for the optimisation work** (compilation, data needed for the measurements, speed tests and comparisons between variants). The real campaign requires a separate go-ahead, after the optimisation.

Optimisation principle: optimisation is the project's main investment. We do not stop at standard algorithms; for every measured bottleneck we look for the best solution, going down to low-level code where needed (processor-specific instructions, memory layout, custom data formats). Every fast variant stays outside the trusted base and is compared with the simple version on the same cases.

State on the cluster: sources in `/work/<user>/dama/src`, compiled with g++ 13.3 without warnings; tests that do not require the database all passed.

### 3.3 Development

- The code is written by Opus 5.5 subagents; the coordinator does not write code.
- Local environment: WSL Ubuntu (g++ 15, cmake, ninja, Python 3; 8 threads, 7 GB of RAM). Everything that requires the 10-piece database runs on the cluster.
- The code compiles with g++ 13.3 (cluster) and g++ 15 (local).

---

## 4. Architecture

### 4.1 Languages and dependencies

- **C++20**, CMake + Ninja, no external dependencies. Tests as executables launched by CTest.
- **Python 3, standard library only**, for the reference implementation, the oracles on small graphs and the tools.

### 4.2 Modules

| Module | Task | Trusted |
|---|---|---|
| `core/` | Bitboard position, fast move generator, perft | no |
| `ref/` (Python) | Rules from the specification alone, slow and obvious; elementary fixed-point solver for small graphs | no (third opinion) |
| `verify/` | Independent move generator; certificate checker; resolution of excluded positions; database coherence scan | **yes** |
| `egdb_raw/` | Raw database reader and domain predicate. No move generation | **yes** |
| `egdb/` | Fast access for the search (cache, heuristic resolution of excluded positions) | no |
| `retro/` | Our own retrograde analysis for small piece counts | no (independent oracle) |
| `solver/` | Worker: search for G_X with budget; witness archive | no |
| `manager/` | Persistent proof graph, distribution of jobs, restart | no |
| `lab/` | Test bench and comparison between variants | no |
| `ops/` | PBS scripts, backups, monitoring | no |

`core/`, `ref/` and `verify/` are written by different agents, each starting from `REGOLE.md` alone, without seeing the others' code. `verify/` and `egdb_raw/` link nothing from `core/`, `egdb/`, `solver/`.

### 4.3 Representation and symmetry

- The transposition table stores the whole position (96 bits + side to move), not a truncated hash.
- Colour swap with 180° rotation, T: **G_X(p) = G_X̄(T(p))** holds, not G_X(p) = G_X(T(p)). One therefore canonicalises the **position–goal pair**. Mandatory tests: T commutes with move generation, promotion and database reading.
- Symmetry does not yield one goal from the other at the root, because the side to move changes too.
- In its first version, the verifier works on non-canonical positions.

### 4.4 Endgame database

Source: 10-piece W/L/D database of Kingsrow Italian (Ed Gilbert) with the `egdb_library` library published by the author.

Facts ascertained on 2026-11-12 by reading the author's package `egdb_library.zip` (in `third_party/egdb_library/`, 99 KB: `egdb.h`, `Readme.pdf`, an example program, two import libraries):

- **The package does not contain the sources of the reader.** The reader is a Windows DLL (`egdb64.dll`) distributed with Kingsrow. Nothing ready-made exists for Linux.
- No licence stated in the package.
- The Italian 10-piece W/L/D database is "version 2" (files `.cpr1`, `.idx1`).
- **Coverage: at most 5 pieces per side.** Positions such as 6 against 4 are not included.
- Positions with a capture for the side to move, or with a capture for the other side if it were its turn: the value returned is **meaningless and not flagged** ("whatever makes the compression work best"). The caller must exclude them itself.
- In some 9- and 10-piece subsets **only one colour to move** is stored; for the other the library returns "unknown" and one must go through the successors.
- Bit convention for Italian draughts: rows inverted with respect to English draughts (details in `egdb.h`).
- The library has a function that checks the CRC of every file.

To be resolved in phase 3, in this order:

1. Write to the author: permission to use the database for research, sources of the 8×8 reader or a description of the format, rule used for the fourth capture priority, and size of the data.
2. Extracting the data on Linux, as it is distributed as a Windows installer plus `.bin` files. The disk of the development PC has about 15 GB free, so the 9- and 10-piece data go directly to the cluster.
3. Reading on Linux. Without the sources, the options are: writing our own reader from the format (the author has published the reader sources for 10×10 international draughts, to be studied as a format reference) and validating it against the DLL on Windows for the piece counts that fit on the local disk; or running the DLL under a compatibility layer in a container, strictly for comparison. `egdb_raw/` is in any case our own code, small and reviewed.
4. Validity domain (2.5): quiescence with respect to captures of both colours, at most 5 pieces per side, stored colour to move.
5. Memory: memory-mapped files share file pages across processes, but not private caches, indices or decompressed blocks. "A single copy in memory with four processes" is a property **to be measured**.

Cross-validation: `retro/` builds from scratch, with the rules of `core/`, the database up to N pieces and compares it position by position with Kingsrow, including the excluded positions (which `retro/` computes). Every difference must be explained before proceeding. This comparison is a coherence test between implementations, not the final guarantee: that is the scan of 2.5.

Fallback if the database is not usable: extend `retro/` to build our own database. That would change the entire schedule.

### 4.5 Worker (`solver/`)

```
risolvi(position, goal G_X, budget, lemmas already verified)
  → NON_PERDE + certificate | PERDE (+ certificate with ranks if the bases are valid, otherwise a hint) | IGNOTO + data for the explored children
```

- A job is **self-sufficient**: it receives neither the history from the root nor external assumptions. It can receive lemmas (unconditional results already verified). Jobs with external assumptions are a possible extension, only with obligations that the global verifier closes.
- **Witness archive separate from the search table.** The table is replaceable; the subproofs and closed cyclic components are recorded, as they are found, in an archive with an explicit deletion policy. Reconstruction at the end of the search is not the primary mechanism.
- The costs of discovery, extraction and verification are measured separately.
- Starting point: **serial** df-pn with TCA and explicit dependencies, checkable; parallelism comes later.

### 4.6 Manager (`manager/`)

- Persistent graph of the upper part, with merged transpositions, state for each goal, and clean separation between **estimates, assumptions and verified results**.
- An IGNOTO job returns distinct data for the children it explored; the unexplored children are initialised with a declared heuristic.
- The manager's graph may contain cycles. Closure is obtained **by verifying closed candidate sets** in the graph, not only by propagating from the leaves. Circular references between jobs do not count as mutual attestations: the union and all the exits are checked.
- Choice of nodes: proof-number search at the level of jobs with pre-update (reference: MF-VE, Wu et al. 2013).
- State on disk: append-only ledger with checksums and snapshots. Repeatable operations. Every manager has a generation identifier; a new manager excludes the previous ones; publication of results is durable (atomic rename alone is not enough).
- It works with a variable number of jobs, from one to four, on the same node or on different nodes.

Topology: the first configuration to measure is same node, separate processes, explicit affinity on disjoint CPUs, NUMA placement and total memory measured. We also compare running more lightly parallel jobs against fewer highly parallel jobs at the same total thread count, as well as per-NUMA-node replicas of the most used parts of the database. Running across separate nodes remains supported from the start.

### 4.7 Certificates and preservation

- Versioned format, defined in phase 2: initial position, goal, identification of rules and database (with digests), complete nodes, witness move in X's nodes, references to subproofs, ranks where needed.
- **All the certificates on which the final proof depends are preserved**, compressed and deduplicated. Exploratory ones no longer referenced may be deleted. A digest does not replace a certificate.
- Regeneration is a recovery mechanism: the regenerated certificate passes through the verifier again in full, and the references are updated.
- Scratch is a working copy. Authoritative preservation requires storage with a confirmed policy and quota.

---

## 5. Roadmap

Every phase has exit criteria. "Every certificate produced passes" is never enough on its own: the criteria include quotas of cases actually solved.

### Phase 0 — Foundations

Repository, compilation, single script that compiles and runs all the tests in WSL.
Exit: the script passes from scratch.

### Phase 1 — Rules

- `docs/REGOLE.md` from the FID regulations, with normative examples solved by hand.
- Three independent generators: `core/` (C++), `ref/` (Python), `verify/` (C++).
- Exit: the normative examples pass in all three; identical perft from the initial position and from positions built for each rule; move-by-move comparison on random positions; tests of the transformation T.

### Phase 2 — Semantics of the proof

- Format of the two types of certificate; checker in `verify/`.
- Elementary fixed-point oracle in `ref/` for small graphs.
- Hand-written graphs with cycles and transpositions, including the two counterexamples of the review (cycle with a losing exit; won/lost pair coherent but drawn).
- Exit: the checker accepts the right certificates and rejects those with **semantic** errors: omitted opponent reply, swapped colour, non-existent reference, false database leaf, cycle with a losing exit, non-decreasing rank.

### Phase 3 — Database

- Points of 4.4; `egdb_raw/`; `retro/` and comparison with Kingsrow.
- Coherence scan: first on few pieces, then speed measurement, then **start on the whole database as soon as the reader is stable**. No final result is accepted before it is complete.
- First tests on the cluster: real memory, behaviour with several processes.
- Exit: total agreement with `retro/` up to N pieces; Linux reader working up to 10 pieces; domain specified and tested; complete scan in progress or concluded.

### Phase 4 — Base solver and minimal manager

- Serial df-pn with TCA, explicit dependencies, witness archive.
- Minimal manager, backups, proof archive; restart with duplicate or obsolete results.
- Sets with independent truth: small positions solved by `retro/` and by the fixed-point oracle; database ablation (positions with k pieces with database limited to k−m).
- Exit: both outcomes (NON_PERDE and PERDE) certified on the sets; preset quota of solved cases; no discrepancy; a small subtree proved from scratch to the certificate, verified on a machine without the search state, surviving forced interruptions.

### Phase 5 — Algorithm laboratory

Purpose: find, by measuring, the fastest configuration that remains correct, and measure the parameters that determine the cost of the whole proof. This is the phase with the largest investment in experimentation. It includes small test cycles on the cluster from the start.

**Test sets**

| Name | Content | Role |
|---|---|---|
| V — independent truth | Small positions with value from `retro/` and from the oracle | correctness |
| A — ablation | Positions with k pieces with database limited to k−m | correctness and adjustable difficulty |
| B — frontier | Real positions from 11 to 16 pieces with complete database | closure cost near the endgames |
| C — real obligations | True proof obligations from the root, also far from 10 pieces and with opponent replies unfavourable to the guide | validity of the choices for the whole proof |
| H — held out | Sample like B and C, never used to choose variants | final judgement |

Stratification: goal, type of result, captures and threats, mobility, kings, cycles, transpositions, observed cost. The samples are separated by opening and by families of transpositions and symmetries, to avoid contamination between sets. Agreement between variants is not truth: a verified certificate is.

**Measurements**

- Main: time to the **verified** certificate, including extraction and real data reads, on the same hardware and with the same memory.
- Curves of positions solved within budget, and total resource consumption. Unsolved positions stay in the count; any penalties for timeouts are declared as such.
- Secondary: nodes, nodes per second per core, database reads, memory, speedup at 1/7/14/28/56/112 threads, discarded work, certificate size.
- Cold and warm caches distinguished; parallel experiments repeated; uncertainty estimated by families of positions, not by single positions.

**Hypotheses and candidates** (each one measured, or discarded with a written justification)

| Hypothesis | Candidates |
|---|---|
| Better ordering | heuristic initialisation of the numbers (df-pn+); short auxiliary searches; hand-written evaluation against a small network on CPU; Kingsrow book as untrusted suggestion; Expected Work Search (probability of success and expected cost) as a competitor of df-pn; focused df-pn with progressive widening |
| Less re-exploration | 1+ε; table replacement policy; reuse of subproofs between jobs; reuse of similar proofs by simulation; PN²; DeepPN |
| Better cycle handling | complete GHI scheme (Kishimoto–Müller); explicit closure of cyclic components; SNDA and weighted counts |
| Lower cost of reads | database cache and decompression; in-memory re-encoding of the most used parts; cost of excluded positions at the boundary; move generator; table layout; huge pages; prefetch |
| Better work distribution | virtual proof numbers (Kaneko); SPDFPN; job level with MF-VE; Čížek 2025 scheme; adaptive job granularity; two levels of parallelism; NUMA; 56 against 112 threads |
| Family alternatives | exact alpha-beta for some classes of jobs; hybrid as in Chinook; two goals together against two separate searches; MCTS with a proof-cost network |

Initial priorities (from the review): cheap ordering with 1+ε; reuse of subproofs and table policy; job granularity with NUMA and cache; EWS. A learned network has a target consistent with its hypothesis: W/L/D value, distance from the database and certification cost are different quantities, and the observed costs are censored.

Discarded from the outset: heuristic pruning treated as proved facts; exact computation of minimal proof numbers on general graphs as the core; reductions specific to other games; a large system with continuous training on GPU.

**Protocol**

- Every experiment: hypothesis written beforehand, reproducible configuration, results in `lab/risultati/`.
- Interactions between changes are also tested, not only single changes.
- A change enters the baseline if it improves the main metric above noise without breaking correctness tests.
- All certificates produced pass through the verifier.
- Closure: list exhausted, or gains of the latest changes below a threshold fixed at the start; then a concluding check on C and H.

Exit: laboratory report; frozen configuration; measured values of speed, parallel efficiency and closure cost as a function of the distance from the database.

### Phase 6 — Complete manager and operations

- Complete manager, tested with injected faults (lost jobs, duplicate results, truncated files, two simultaneous managers).
- PBS scripts: declared resources, orderly stop before the limit, controlled relaunch with stop file and cap on relaunches.
- Data layout and authoritative preservation of the certificates.
- Exit: complete proof of a subtree on the cluster with real interruptions.

### Phase 7 — Pilot and decision

Measurements on the cluster with the frozen configuration. Exit: report with a cost projection and an explicit decision on whether to proceed, seek more computing power, return to the laboratory, or stop.

### Phase 8 — Campaign

Proof of G_White and G_Black from the initial position. Monitoring: closed parts against open ones, closure rate, discarded work. No "completion percentage" derived from the proof numbers.

### Phase 9 — Final verification and publication

Complete recheck on a different machine, without the search state; reproducibility package; report; citation of the cluster as requested by those who run it.

---

## 6. How we work with the agents

- Every task has a brief: purpose, files it may touch, acceptance tests, and restrictions (cluster, downloads, deletions outside its own folder).
- The acceptance tests are oracles external to the author.
- The code of the trusted base is reviewed by a second agent that receives specification and code, not the author's explanation.
- Independent implementations are written by agents that do not see each other's code.
- External review (Astra) of code and results: only when the client asks for it. The coordinator proposes it at the end of a phase and does not start it on its own.
- Version control with local git.

---

## 7. Main risks

| Risk | Effect | Countermeasure |
|---|---|---|
| Wrong rules | Proof of another game | FID norm with examples; three implementations; database scan with our rules |
| Database not readable on Linux or not usable | Blockage | Own reader; contact with the author; as a last resort own database |
| Positions excluded from the database handled badly | False certificates or useless scan | Explicit domain; excluded positions never leaves; dedicated tests |
| Error in the search | Wasted work | Certificates and verifier |
| Error in the trusted base | False proof | Small base, explicit boundary, independent implementations, review |
| Hardware errors | Corrupted data | Checksums; final recheck on a different machine |
| Certificates too large for the disk | Proof not preservable | Early measurement of the size; deduplication; authoritative space to be ascertained |
| Total cost too high | Project not concluded | Laboratory and pilot before the campaign; explicit decision |
| A few difficult branches dominate | Wrong projections | Sets C and H; censored data; closure rate |
| Scratch deleted | Data loss | Scratch only as a working copy |

---

## 8. Points still open

1. Fourth capture priority with several kings: `REGOLE.md` adopts the lexicographic comparison. It remains to be determined which rule Kingsrow used to build the database; the scan in section 2.5 will settle it, possibly alongside an inquiry to the FID or the author.
2. Exact domain of the Kingsrow database and behaviour of the library outside the domain.
3. Size of the final certificates relative to the available disk.
4. Authoritative preservation space.
5. To be verified against the original papers before implementation: the completeness result of df-pn with TCA (Franz et al., IJCAI 2022) and Expected Work Search (Randall et al., IJCAI 2024), both flagged by the review and not yet read by the coordinator.

---

## 8 bis. Decisions taken after the certificate specification

1. `REGOLE.md` is frozen at the end of phase 3, when the comparison with the database has clarified the fourth capture priority. From then on the certificates carry its digest; every later change is a new version of the rules.
2. The format of the coherence scan report is defined in phase 3. In version 1 the checker prints the premises on which the result rests and does not read the report.
3. How to certify the database losses (needed only if the game turned out to be won) is deferred.
4. The digests of the database files are recomputed only in the complete verification; in ordinary checks the recorded manifest is enough.
5. The identity of the producer's move generator is only informative.
6. No binary format for abstract graphs; compression of the witness is evaluated after measuring the size of the certificates; the ledger for incremental mode is defined with the manager; certificates of the same set declare the same database.
7. The external-sort checking mode, for certificates larger than memory, is specified and will be implemented when the measured sizes make it necessary.

---

## 8 ter. Decisions taken after the solver specification (`docs/SOLVER.md`)

1. Progress on cycles is guaranteed by the stall guard with explicit closure of the explored graph; TCA is used for efficiency. The completeness result attributed by the review to Franz et al. 2022 remains unverified and is not used.
2. Default mode of the jobs: `indizi`. `PERDE_INDIZIO` ("loses, as a hint") only guides the search and enters no certificate. The `certo` mode is used for the ablation set.
3. Minimum thresholds of solved cases in phase 4: 100% on set V; at least 95% and 80% per stratum on set A with m = 1 and m = 2; at least 1000 NON_PERDE and 300 PERDE certificates.
4. Ablation certificates declare the identity of the complete database: expanding a valid leaf is always allowed, so the checker with the complete database accepts them.
5. The exit criterion of phase 4 does not require coherence premises to be discharged beforehand: certificates with leaves beyond the point reached by the scan carry the declared premise.
6. Certificates conditional on the root of the job: later extension, not in the base.
7. If the witness archive exceeds the memory budget, the job ends with IGNOTO; a deletion policy is evaluated in the laboratory.
8. Threshold between text and binary format of the certificates: 10^6 records. One manager state folder for each goal.
9. `egdb/` (untrusted fast access) uses the excluded positions only to initialise the proof numbers: it never treats them as leaves.

---

## 8 quater. Decisions on the verification of the database (14 November 2026)

Measured facts (details in `docs/COHERENCE_SCAN_FAST.md` and `docs/COHERENCE_SCAN_RESULTS.md`):

- Up to 8 pieces the complete coherence scan is feasible in hours (500,000–1,000,000 positions per second per thread).
- At 9 and 10 pieces it is not: in the slices with men and kings the zones of excluded positions (captures possible) form expansion graphs of millions of nodes; the speed drops to about 11,000 positions per second per thread, which means months of cluster time for 10 pieces, with units exceeding the limits.
- No published independent verification of Gilbert's Italian database is known.

Decisions of the user:

1. **2–8 pieces: complete scan**, on the complete database, mode without symmetry. It discharges the coherence premise up to 8 pieces.
2. **9–10 pieces: only what the proof uses is verified.** The Kingsrow labels at 9 and 10 pieces remain hints: a leaf of the proof with 9 or 10 pieces must be supported by a certificate that continues inside the 9–10 piece zone (guided by the labels, without search) down to positions with at most 8 pieces, where coherence is discharged. The size of this set will be measured in the pilot test (phase 7).
3. **Fallback**: if the set referred to in point 2 turns out to be too large, the result is stated with the explicit premise "the Kingsrow labels at 9 and 10 pieces are coherent", not discharged, and coherence is verified up to 8 pieces. The premise stays declared in the certificates and can be discharged later.
4. The complete scan at 9–10 pieces with a different procedure (resolving the excluded zones of each window only once, in the order of the man configurations) and restricting the proof to the 8-piece database alone are not being pursued for now.

**Update on the same day (user decision, replacing points 2 and 3 regarding the order of work):** during the search for the solution **the 9- and 10-piece database is trusted**. The proof stops at leaves with at most 10 pieces and carries the explicit premise "the Kingsrow labels at 9 and 10 pieces are coherent", not discharged; coherence is verified up to 8 pieces. Verifying the 9–10 piece leaves actually used (point 2) will be evaluated **after** the solution is found, and only then will the tool to carry it out be written.

Consequences for the project: the tool that extends the certificates inside the 9–10 piece zone **is not scheduled before the solution**; the certificates continue to declare the coherence premise with the identity of the complete database, so that it remains clear what is assumed; the manager keeps count of the 9–10 piece leaves used by the proof (it costs nothing and provides data for the later decision); the scan's `riepilogo` must be used with `--pezzi 8`; the final result is stated as "draw, with the coherence of the database verified up to 8 pieces and assumed at 9 and 10", until the later verification removes the premise.

---

## 9. Outcome of review 1 (Astra)

All sixteen points were accepted. In summary:

| # | Finding | Change |
|---|---|---|
| 1 | The FALSE branch had no guarantees; database loss labels not certified | Three states; certificate with ranks for PERDE; uncertified PERDE only as a hint (2.2, 2.3) |
| 2 | Excluded positions are not resolved with captures alone | Explicit domain; excluded positions never leaves; scan through the excluded ones (2.5) |
| 3 | Conditionality must propagate | Explicit propagated dependencies; only unconditional results shared (2.3) |
| 4 | Ambiguous capture priorities; Kingsrow is not the arbiter | FID norm; priorities as an ordered comparison (2.1) |
| 5 | The colour swap also transforms the goal | Canonicalisation of the position–goal pair (4.3) |
| 6 | Counter-free variant to be declared | Definition of the game and transfer of the draw (1) |
| 7 | Independence of the verifier circumventable through the adapter | `egdb_raw/` without moves; every semantic check with `verify/` (2.4, 4.2) |
| 8 | Digests are not certificates | Preservation of all final certificates (4.7) |
| 9 | Extraction at the end of the search fragile | Separate witness archive (4.5) |
| 10 | Manager–workers contract insufficient for a graph | Per-child data; verification of closed sets in the graph (4.6) |
| 11 | Cycles not to be postponed to the laboratory | TCA in the base solver (2.3, phase 4) |
| 12 | Topology: sharing not guaranteed | Properties to be measured; explicit affinity; variable jobs (4.4, 4.6) |
| 13 | Test sets without independent truth or final sample | Sets V and H; stratification (phase 5) |
| 14 | Measurements of the unsolved and acceptance criterion | Curves within budget; equal memory; interactions (phase 5) |
| 15 | Missing candidates | EWS, focused df-pn, reuse of proofs, DeepPN; laboratory by hypothesis (phase 5) |
| 16 | Order of the phases | Semantics of the proof before the solver; verifier with the rules; database scan brought forward; minimal manager before the laboratory (5) |

A clarification by the coordinator on point 4: agreement with Kingsrow on the values does not decide the rules, but the complete scan of section 2.5, run under our rules, makes the proof independent of the rules used by Kingsrow.
