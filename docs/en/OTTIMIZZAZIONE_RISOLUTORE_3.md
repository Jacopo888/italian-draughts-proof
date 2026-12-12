> English translation of docs/OTTIMIZZAZIONE_RISOLUTORE_3.md as of commit c3577c1. The Italian original is the authoritative text.

# Third round of solver optimisation

Ledger of 13–14 November 2026. Measurements on the cluster only, with
`scripts/cluster/sol_job.sh`, label `solver3`, one job at a time.
Sources not committed. No change to `core/`, to `docs/RISOLUTORE.md` or
outside `solver/` and this document. No default option was
changed: the recommendations are for the coordinator.

## In short

- **Task 1 done.** The search now uses `generate_solver_successors` of
  `core` through `Instance::ordered_children`: no more conversion, sort and
  hash in the solver. With the historical hash the search is identical: 14/14 jobs
  and 11/11 certificates equal to the reference, 10^7 positions with 0 differences.
  Measured gain **×1,02–1,03** on search time in the production
  build, none in the portable build. The incremental hash is a build
  option, off: in the realistic regime it does not help.
- **Realistic benchmark** (`solver/tests/benchmark_realistico_3.txt`): 26
  positions (openings, near the database, database with ablation) × tables of
  4 GiB and 64 MiB, budget 10^8 expansions, 28 processes per node. New facts:
  almost every long job ends by **depth limit** (100.000), not
  by budget; with 64 MiB the search goes into **thrashing** (2 replacements per
  expansion) and loses solutions; even 4 GiB fill up in the openings.
- **Options.** Only **mobility** (`--iniz mobilita`) changes the result:
  on the 36 jobs near the database it solves 26 jobs instead of 15, without
  losing any, and on the common ones it is 5 times faster; in exchange the
  IGNOTO ("unknown") results consume the whole budget. The **row layout** (`SOLVER_TT_RIGHE`),
  rejected on the small benchmarks, is 3–13% faster with 4 GiB tables
  (confirmed in two jobs). Large pages: keep them. Incremental states,
  ageing, scheduled closures, incremental hash, compact layout and
  control byte: no general advantage; ageing helps only
  with undersized tables.
- **28 processes**: each at 78% of the speed it has alone; 14,9 million
  expansions/s per node; 4,1 GiB private per process with a 4 GiB table.
- Recommendations only: no default value was changed.
- Jobs: 36573 (build, mechanical proof, A/B, exploration), 36575 (realistic
  benchmark and load), 36591 (portable A/B, profiles, suite), 36592
  (combinations). 36572 stopped immediately because of a `cp -a` not supported
  on the node's local disk (no result).

## 1. Task 1: the new generator entry point in the search

### What changes

Before, for every expansion, the search called `generate_successors` of
`core`, converted each child into the solver's key, sorted the list
with `std::sort` and computed the hash of each child. Now the hook planned by the
second round, `Instance::ordered_children`, is implemented for draughts with
`dama::generate_solver_successors` (`core/include/dama/solver.hpp`): the
generator already returns the unique children, in the order of 3.11, with their
hash, in a single pass and without allocations. The solver only copies
keys and hashes into the frame's vectors (the generator's 8 KiB buffer is
one per instance and is never kept).

- **Hash.** The default build asks for the historical hash (`SolverHash::Legacy`),
  identical bit for bit to `key_hash`: bucket positions, replacements,
  counters and certificates stay those of the reference.
- **Node hash.** `mid` now receives the node's hash from the parent's list
  instead of recomputing it (also at exit). With `--controlli-interni` each
  activation compares the received hash with `key_hash`.
- **Signature.** `ordered_children(k, h, keys, hashes)` also receives the hash of the
  parent: it is needed by the incremental hash.
- **Old path.** `successors` (generate, convert, sort) stays as it was and
  is used by extraction, self-verification, internal checks and the trivial solver:
  it is the independent twin of the new path.
- **Compilation.** `core/src/solver.cpp` enters the solver's `core` library
  with the default value of `core` (`DAMA_ORDER_PDEP`, active
  only if the target has BMI2, such as `-march=cascadelake`).
- **Material and classification.** The context passed to the generator does not
  contain the material, because the solver does not use it; the classification
  facts (`SolverFacts::Classify`) are not requested: they cost for all
  children at every expansion, whereas `stato` classifies only the children it does not
  find in the table, and in the realistic regime almost all expansions are
  re-expansions.

- **Other, outside the search path.** `DAMA_SOLVER_PAGINE_GRANDI=0`
  now also requests `MADV_NOHUGEPAGE`, so "never" also holds with THP in mode
  `always` (on the cluster the mode is `madvise`, so the measurements do not change);
  new subcommands `confronta-figli` (test) and `campiona` (benchmark
  positions); new tool `tests/benchmark_realistico_3.py`.

Nothing is missing from the `core` interface for this use. Two remarks for
whoever maintains it: the context requires the material even when the caller
does not use it (passing 0 works, but the output field no longer has a meaning),
and a variant that writes directly into two separate arrays (keys and hashes)
would avoid the copy that the solver still makes; the copy is small and was not
measured separately.

### Mechanical proof

Job **36573** (node cpu02). The reference is the code of `HEAD` (`460cf85`),
archived with `git archive` and frozen in `$BUILD/base_head.tar` (SHA-256
`9dfad988…`), from which `dama_verify` and the reference binaries are also
built. The candidate is the working copy.

- `test_contatori_benchmark.py`: **14/14 jobs with all non-temporal
  counters equal to the historical reference and 11/11 certificates accepted** by
  `dama_verify`, both in the portable build and in the production build
  (`cascadelake lto pgo`). The test also compares the hashes of the certificates
  (without the `generatore` line) and of `figli.txt`.
- `confronta-figli 10000000 20261113` (new CTest test `figli_generatore`):
  **10.000.000 positions, 44.413.742 children, 0 differences** in keys, order and
  hash, through the solver's instance, in the portable, production and
  incremental-hash builds. The positions come from random games from the
  initial position and from the same positions thinned out (pieces removed, men
  promoted to kings, side to move flipped): 1.590.451 positions with a capture, 1.290.655
  without moves, up to 24 children.
- In all the A/B comparisons below, every non-temporal counter of every job is
  identical between reference and candidate in every repetition.

### Measured speed

One process at a time on the node, alternating order, medians per job, search
time (`tempo_ricerca`) and process CPU:

| Build, set (job 36573) | Repetitions | Search ref. → cand. | Search factor | CPU ref. → cand. | Expansions/s ref. → cand. |
|---|---:|---:|---:|---:|---:|
| production, 14 jobs | 5 | 6,687 → 6,476 s | **×1,033** | 10,09 → 9,84 s | 760.014 → 784.768 |
| production, campaign (5 jobs) | 3 | 10,365 → 10,090 s | **×1,027** | 14,66 → 14,33 s | 729.118 → 749.017 |
| portable, 14 jobs | 3 | 7,033 → 7,063 s | ×0,996 | 10,66 → 10,73 s | 722.612 → 719.533 |

Repetition in job **36591** (same node, five repetitions for both):
production 6,711 → 6,560 s of search (**×1,023**), CPU 10,10 → 10,01 s
(×1,009), 757.231 → 774.676 exp./s; portable 7,083 → 7,091 s (×0,999).
Counters equal in all runs. The section profile (portable
build with stopwatches, invasive) shows the `successori` section going from
170,1 to 154,4 ns per expansion; the other sections vary by a few points in
both directions (children 423 → 434, exit 104 → 98 ns) and the total
timed does not change measurably (2.208 → 2.227 ns).

In summary: **×1,02–1,03 on search time in the production build, no
measurable gain in the portable build.**

The gain is small, and it must be said clearly: the `core` microbenchmark
measured about 70 ns saved per expansion (126 → 54 ns in the opening),
but a solver expansion costs about 1.300 ns, dominated by the states of the
children, MID, closure and table. In the portable build (without BMI2, hence without
PDEP and PEXT) the new generator uses the C++ twin and the saving disappears in the
noise: jobs with many captures and kings (b12–b14) get worse by 1–2%, those
with quiet moves improve slightly, consistently with the table of
`OTTIMIZZAZIONE_CORE_2.md` (on endgames with captures the new path does not gain).

## 2. The incremental hash as an option

`SOLVER_HASH_INCREMENTALE=ON` (CMake, off) makes all the tables
(transposition table, common index of archive/path/PEND, closure
graph) use `core`'s Zobrist hash (`dama::solver_context(p).hash`); the
generator updates it move by move from the parent's hash. Keys, order and
rules do not change; the positions in the buckets change, and therefore the victims of
replacement: it is an algorithmic option and is judged by time to solve.
The random INIZ of the tests remains seeded by the historical hash in every build.
`figli_generatore` and the selftest, in that build, compare every incremental
hash with the full recomputation.

In the realistic regime (section 5) the incremental hash brings no advantage:
speed per expansion changes by a few points in both directions (×0,96
in the openings with 4 GiB, ×1,06 with 64 MiB) and the different victims of
replacement worsen the longest job solved (v12W 24,2 → 29,8 s).
It remains available as a build option, off. The full behavioural
suite also passes with this build (section 7).

## 3. The realistic benchmark

`solver/tests/benchmark_realistico_3.txt`, frozen: 26 positions, each
with two tables, hence 52 jobs. Budget **10^8 expansions** per job (the
counters are deterministic), plus a safety cap of 600 s of search
that never triggered. Complete 2–8 database (`kingsrow2`).

| Group | Positions | Origin | Goal, mode |
|---|---:|---|---|
| `apertura` | 8 | 6–12 plies from the initial position, 20–24 pieces (`campiona 8 6 12 33 20 24`) | side to move, `indizi` |
| `vicino` | 12 | 9–14 pieces, complete database: 8 from `campiona 24 30 100 31 9 12` and c01, c02, c03, c05 of `benchmark_campagna.txt` | as in the campaign, mostly `certo` |
| `ablazione` | 6 | 7–9 pieces, database with ablation 6 (`campiona 16 40 120 32 7 9`) | `certo` |

Tables: **4096 MiB** (`…g`, group `…4g`: 107 million entries, cache and TLB
misses dominate) and **64 MiB** (`…p`, group `…64m`: 1,7 million
entries, replacement dominates). `campiona` (new subcommand) plays games
with uniform random moves from a seed, keeps only roots without captures for
either side and without duplicates; the exact command is in the header
of the file. The `vicino` and `ablazione` positions were chosen by the
exploration job 36573 (93 candidates, `cluster_jobs/r3_esplorazione.txt`, 28
processes, one run): 51 candidates solved, 42 of them in fewer than
25.000 expansions (discarded as trivial); 42 IGNOTO, of which 34 by
`profondita`. Positions solved with more work and positions
that stop without being solved were kept.

Run (`tests/benchmark_realistico_3.py`): **28 simultaneous processes**,
each pinned with `taskset` to a CPU of a different physical core (the node has
2 × 28 cores with two threads each), that is, the regime of a campaign with 28
workers per node. The order of the (job, variant) pairs is shuffled with
a fixed seed per repetition, so that every variant meets the same
mix of neighbours. Three repetitions, medians. Every NON_PERDE ("does not lose")/PERDE ("loses") is
verified by `dama_verify cert` (VALIDO ("valid") required). The IGNOTO are
censored: they have no time to solution. Job **36575**, node cpu02, initial
load 0,20; 1.560 runs, **480 certificates, all VALIDO, no errors**.

## 4. Results on the realistic benchmark

### The reference (build of task 1, options off)

Medians per job, then median across the jobs of the group:

| Group | Outcomes | Exp./s per process | Re-exp. per first exp. | Replacements per exp. | Failed insertions per exp. | Share of time in closure | Peak RSS |
|---|---|---:|---:|---:|---:|---:|---:|
| apertura 4 GiB | 7 IGNOTO `profondita` (20–68 M exp.), 1 IGNOTO budget | 719.333 | 0,908 | 0,518 | 0 | 5,6% | 5.676 MiB |
| apertura 64 MiB | 8 IGNOTO budget | 1.671.263 | **0,015** | **2,04** | 0 | 3,3% | 772 MiB |
| vicino 4 GiB | 6 solved, 6 IGNOTO `profondita` (2,8–4,8 M exp.) | 462.519 | 0,826 | 0,000 | 0 | 19,9% | 4.889 MiB |
| vicino 64 MiB | 5 solved, 7 IGNOTO budget | 1.558.608 | 0,018 | 1,98 | 0 | 2,5% | 670 MiB |
| ablazione 4 GiB | 2 solved, 3 `profondita`, 1 `archivio_pieno` | 348.914 | 0,715 | 0,000 | 0 | 21,7% | 4.083 MiB |
| ablazione 64 MiB | 2 solved, 4 IGNOTO budget | 1.486.897 | 2,428 | 0,009 | **0,280** | 1,4% | 450 MiB |

Extraction time is negligible (at most 0,01 s); verification of the
certificates takes 0,18–0,26 s. Reference solution times with 4 GiB:
c05 0,38 s, v18W 0,50 s, v06W 0,27 s, v09W 2,20 s, c03 4,78 s, **v12W 24,22 s**
(10,8 M expansions); x05W 0,11 s and x16B 0,27 s in the ablation.

Four facts that the small benchmark did not show:

1. **The depth limit ends almost all long jobs.** With the
   large table, 7 openings out of 8 end `IGNOTO profondita` (path beyond
   `max_profondita` = 100.000 plies) after 20–68 million expansions, and
   all the unsolved `vicino`/`ablazione` jobs stop like this after 1–5
   million expansions (5–13 s), except x15B (`archivio_pieno`). The budget of 10^8 is reached by
   only one opening. In the campaign the typical stopping condition will be this one, not
   the budget.
2. **With 64 MiB the search goes into thrashing.** Two replacements per expansion
   and 0,015 re-expansions per first expansion: entries are replaced before
   being revisited, so almost every expansion appears to be a "first". The
   speed rises to 1,5–1,9 million exp./s (all in cache) but the work is
   lost: c03 is solved in 2,16 M expansions with 4 GiB and is not solved with
   10^8 expansions in 64 MiB; v12W requires 10,8 M expansions with 4 GiB and
   the whole budget (solved only by the final closure) with 64 MiB. In
   deep endgames with ablation, 28% of insertions fail because the
   bucket is entirely locked by the path.
3. **The 4 GiB table fills up in the openings**: 0,52 replacements per
   expansion at the median; a03 makes 155 million replacements in 10^8 expansions.
   Replacements grow quickly beyond 30 million expansions (a06:
   7 million over 34 million expansions; a08: 51 million over 64 million).
4. **Closure weighs 20% in the jobs near the database** (above all the
   final closure after interruption), 5% in the openings. x15B (ablation)
   spends 34 s out of 120 in 16 closures before `archivio_pieno`.

## 5. Re-evaluation of the options in the realistic regime

Same job 36575, same conditions, each option alone against the
reference. For the pure options (pages, layout) the check is that **all
non-temporal counters are identical to the reference on all 52 jobs**
(they are, for all four) and the sum of search times is compared over the
jobs in which the reference searches at least 5 s (8 openings per table, 7–8
`vicino`, 3–4 with ablation; the long `vicino` jobs with 4 GiB are those stopped
by depth, with the table still almost empty). All the tables of this
section are regenerated with `benchmark_realistico_3.py --riassunto realistico.json
--riferimento base`. For the algorithmic options
certified outcomes and total process time to solve are compared.

### Summary table

| Option | 4 GiB table | 64 MiB table | Recommendation |
|---|---|---|---|
| `--iniz mobilita` | vicino: **10/12 solved against 6/12**; on the 6 common ones **32,3 → 6,3 s (×5,1)**; ablation 4/6 against 2/6. Openings: none solved, but none stops by depth any more: they use the whole budget | vicino 8/12 against 5/12; v12W 64,7 → 0,3 s; ablation 4/6 against 2/6 | **the only option with a large effect: to be tried as the default** (see below) |
| `--stati-incrementali si` | vicino common 32,3 → 25,6 s (×1,26, almost all v12W 24,2 → 17,7 s); openings exp./s ×1,05; no new solved | exp./s ×0,61 (openings), ×0,80 (vicino); c03 solved but v12W lost | small advantage only with a large table; stays off |
| `--invecchiamento-tt si` | no gain on times (32,5 against 32,3 s); exp./s ×0,80 openings, ×0,90 vicino; +400 MiB of RSS | vicino 6/12 against 5/12; v12W 64,7 → 0,5 s, c03 solved in 5,1 s; re-expansions/first 0,62 against 0,015 in the openings (much less thrashing), exp./s ×0,48 | useful only with an undersized table; off if every process has a few GiB |
| `--chiusura-periodica 1000` | vicino common 32,3 → 20,6 s (v12W 24,2 → 4,2 s), but short jobs get much worse: x16B 0,3 → 13,2 s, v18W 0,5 → 2,6 s | vicino 3/12 against 5/12 (v09W and v12W lost) | no, with N = 1000 |
| incremental hash (`SOLVER_HASH_INCREMENTALE`) | vicino common 32,3 → 38,1 s (×0,85, v12W 24,2 → 29,8 s); exp./s ×0,96 openings | exp./s ×1,06 openings, ×0,91 vicino; same solved | no |
| small pages (`DAMA_SOLVER_PAGINE_GRANDI=0`) | **slower without large pages**: openings ×0,986, vicino ×0,931, ablation ×0,964 | no difference (≤0,3%) | keep the current policy (large pages from the start for long budgets) |
| layout `SOLVER_TT_RIGHE` | **faster**: openings ×1,031, vicino ×1,128, ablation ×1,081 (per job 1,004–1,174) | slower: openings ×0,965, vicino ×0,976; ablation ×1,042 | to be reconsidered for the campaign with large tables (see below) |
| layout `SOLVER_TT_COMPATTA` | openings ×0,956, vicino ×1,023, ablation ×0,995 | ×0,97–1,03 | no |
| `SOLVER_TT_CONTROL` | openings ×0,954, vicino **×1,201** (table almost empty), ablation ×0,988 | ×0,97–1,05 | not as default: it helps only when the table is almost empty |

The factors are "reference time / variant time" (greater than 1 =
the variant is faster). Every certain result of every variant was
accepted by `dama_verify`.

### Mobility, in detail

It is the only option that changes the picture, and it changes it on the jobs that matter:
those near the database that the reference abandons by depth.

| Job (4 GiB) | Reference | Mobility |
|---|---|---|
| v12W | PERDE, 10,8 M exp., 24,2 s | PERDE, 0,33 M exp., **0,7 s** |
| c03 | NON_PERDE, 2,2 M exp., 4,8 s | NON_PERDE, 1,8 M exp., 4,0 s |
| v09W | PERDE, 0,60 M exp., 2,2 s | PERDE, 0,42 M exp., 1,0 s |
| v01B | IGNOTO `profondita`, 9,5 s | **PERDE**, 6,4 M exp., 8,5 s |
| v06B | IGNOTO `profondita`, 10,5 s | **PERDE**, 38 M exp., 47,6 s |
| c01 | IGNOTO `profondita`, 8,6 s | **NON_PERDE**, 6,0 M exp., 8,7 s |
| c02 | IGNOTO `profondita`, 9,3 s | **NON_PERDE**, 50 M exp., 63,2 s |
| x06B (ablation) | IGNOTO `profondita`, 6,8 s | **PERDE**, 4,4 M exp., 5,7 s |
| x15B (ablation) | IGNOTO `archivio_pieno`, 119,9 s | **NON_PERDE**, 0,05 M exp., 0,1 s |
| v11B, v04B, x11B, x09B | IGNOTO `profondita`, 5–13 s | IGNOTO budget, 123–144 s |

The cost: the jobs that remain IGNOTO no longer stop by depth after
a few seconds, but consume the whole budget (here 10^8 expansions, about
130 s with 28 processes). In the openings this happens to all eight: with
mobility none exceeds 100.000 levels. For the campaign manager this
means more time for every IGNOTO, at equal budget: the budget per job
must be chosen knowing it. The second round had seen b08 go from solved to
IGNOTO in the small benchmark; here, on the 36 `vicino` and `ablazione` jobs (18
positions times two tables), mobility loses none of the 15 solved by the
reference and adds 11 (vicino: 4 with 4 GiB and 3 with 64 MiB; ablation:
2 with each table). Proposal: try it as the default on a sample of the real campaign
before deciding; the normative change already indicated in the second round is needed
(a parameter in §2.8/9.5 for the heuristic of §3.4).

### Row layout, in detail

With the 4 GiB table the split-row variant is faster than the 40-byte
record in every group and in every long job (minimum ×1,004, maximum ×1,174),
the opposite of what was measured on the small benchmarks (×0,97). Two explanations
compatible with the data: it takes 144 bytes per bucket instead of 160 (RSS
5,3 against 5,7 GiB, hence fewer pages and fewer TLB entries) and the 64-byte key
row is enough to answer "absent" with a single cache line, which matters
when lookups miss the cache. With 64 MiB, all in cache, the cost
of the extra instructions prevails again. It is a pure choice (identical
counters): if the campaign uses tables of a few GiB, it must be remeasured in the
production build on a wider sample and could become the default
layout.

### Combinations with mobility (job 36592)

Given the result, a second job (**36592**, same benchmark, 28 processes, two
repetitions, 624 runs, all certificates VALIDO) compared
mobility alone with mobility combined with the other options, and scheduled
closures with a first interval of 10^5. The job reproduces exactly the outcomes
of mobility in 36575 (the counters are deterministic) and on the 6 `vicino`
4 GiB jobs solved by both it again measures 32,7 → 6,4 s.

| Variant, relative to mobility alone | 4 GiB | 64 MiB | Judgement |
|---|---|---|---|
| mobility + rows (`SOLVER_TT_RIGHE`) | identical counters; search openings ×1,044, vicino ×1,055, ablation ×1,035; time to solve the 10 vicino 135,6 → 129,8 s (×1,045) | ×0,98–0,99 | independent confirmation of the advantage of rows with a large table |
| mobility + incremental states | same solved; vicino 135,6 → 139,5 s (×0,97); exp./s in the openings +7% | exp./s ×0,6 in the openings | adds nothing |
| mobility + ageing | same solved; vicino ×0,84 | one more solved (v06B, 49,7 s); exp./s ×0,70 | only for small tables |
| closures every 10^5 (without mobility) | loses v12W (IGNOTO `profondita`); vicino 5/12 | v12W 64,6 → 3,2 s, c03 solved; 6/12 | no |

## 6. Twenty-eight processes on the same node

Job 36575, load test: the same job (a01, 4 GiB table, 20,3 M
expansions up to `profondita`) in 1, 7, 14, 28 processes started together,
each on a different physical core.

| Processes | Duration of the group | Aggregate exp./s | Exp./s per process (median) | Relative to 1 | PSS of the group | Private | Max RSS per process |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 26,2 s | 774.751 | 896.781 | 1,000 | 5,33 GiB | 5,33 GiB | 5,43 GiB |
| 7 | 30,1 s | 4.714.972 | 779.427 | 0,869 | 33,1 GiB | 32,7 GiB | 5,42 GiB |
| 14 | 32,1 s | 8.845.452 | 746.007 | 0,832 | 63,8 GiB | 63,4 GiB | 5,42 GiB |
| 28 | 38,2 s | **14.898.880** | 697.920 | **0,778** | 115,8 GiB | 115,4 GiB | 5,42 GiB |

With 28 processes each runs at 78% of the speed it would have alone: the
sum of the search speeds is about 22 times that of an isolated
process (16,6 times if divided by the duration of the group, which includes
opening the database and final closure).
Memory is almost all private: 4,1 GiB per process (4 GiB table
partly touched, archive, PEND, frames); the shared mapped database is
a negligible fraction. The node has 503 GB: with 28 workers there is room for
tables up to about 12 GiB each. The measurements of the options were also
done with 28 processes, so they include the real contention for memory bandwidth
and L3 cache.

## 7. Tests

Job **36591**, temporary tests on `$SCRATCH`, `DAMA_SOLVER_PROCESSI=4`,
`DAMA_SOLVER_A_PROCESSI=2`, `ctest -j4`, checker of `HEAD`.

| Build | Outcome |
|---|---|
| candidate, `cascadelake lto pgo` (whole suite, 13 tests) | 12 PASS: `selftest` (16.573 checks), `figli_generatore` (new, 10^7 positions), `grafi_obbligatori`, `grafi_corpus`, `grafi_casuali`, `differenziale`, `robustezza`, `reali_V`, `classifica_database`, `lettori_database`, `lettori_sintetici`, `contatori_benchmark` |
| | `ablazione_A`: only the three admitted PERDE layers k = 5 fail, with **16/20, 13/20, 13/20** and **229/229** solved for m = 1 and m = 2, as in the reference; `check_ctest.py` accepts |
| incremental hash, Release (behavioural suite, 12 tests) | the same 11 PASS (without `contatori_benchmark`, which by construction compares the counters of the historical hash); `ablazione_A` with the same counts 16/13/13 and 229/229 |

`contatori_benchmark` also passes in the portable and production builds of job
36573 (section 1). No test was weakened; the new checks are
`figli_generatore`, the 20.000-position comparison inside `selftest` and the
check of the node hash in `mid` under `--controlli-interni` (exercised
by the tests that use the internal checks).

## 8. Reproduction

From the root of the working copy, with Git Bash, one job at a time.
The first job requires the reference archive (`HEAD` of 13 November,
`460cf85`), which it copies once only into `$BUILD/base_head.tar` and never
overwrites again:

```sh
git archive --format=tar -o solver/cluster_jobs/base_head.tar 460cf85 solver verify core egdb egdb_raw docs/REGOLE.md
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 28 115 160 solver/cluster_jobs/r3_01_base_task1.sh solver core egdb egdb_raw verify ref corpus scripts docs
rm solver/cluster_jobs/base_head.tar
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 28 115 200 solver/cluster_jobs/r3_03_realistico.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 16 100 64 solver/cluster_jobs/r3_02_suite.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 28 100 200 solver/cluster_jobs/r3_04_combinazioni.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

Do not modify files in the copied folders while the wrapper is uploading them: `tar`
interrupts the copy ("file changed as we read it") and the job does not start.

- `r3_01_base_task1.sh`: checker and binaries (reference and candidate, portable
  and `cascadelake lto pgo`; incremental hash; layouts `righe`, `compatta`,
  `controllo`) in `$BUILD/bin`, mechanical proof, single-process A/B,
  exploration to choose the benchmark (`cluster_jobs/r3_esplorazione.txt`).
- `r3_03_realistico.sh`: load test (1, 7, 14, 28 processes) and realistic
  benchmark for all variants, 28 pinned processes, three repetitions.
- `r3_02_suite.sh`: portable A/B with five repetitions, section profiles,
  full suite on the candidate and behavioural suite with incremental hash.
- `r3_04_combinazioni.sh`: mobility alone and combined, closures every 10^5.

The benchmark can also be run by hand, on a reserved node:

```sh
python3 -I -B solver/tests/benchmark_realistico_3.py --lista solver/tests/benchmark_realistico_3.txt \
    --verify <dama_verify> --variante base=<dama_solver> \
    --variante "mobilita=<dama_solver>;--iniz mobilita" \
    --variante "pagine4k=<dama_solver>;env:DAMA_SOLVER_PAGINE_GRANDI=0" \
    --paralleli 28 --ripetizioni 3 --json out.json
python3 -I -B solver/tests/benchmark_realistico_3.py --riassunto out.json --riferimento base
python3 -I -B solver/tests/benchmark_realistico_3.py --lista solver/tests/benchmark_realistico_3.txt \
    --verify <dama_verify> --variante base=<dama_solver> --solo a01g --carico 1,7,14,28 --json carico.json
```

The summary reads only the recorded JSON files, without launching the solver.
The raw results are in `_cluster/solver3/<id>/` (`realistico.json`,
`carico.json`, `esplorazione.json`, `ab_*.txt`, `contatori_*.txt`, `ctest_*.log`).
On the laptop: only single-threaded compilation with `nice -n 19` and selftest.

```sh
wsl -e bash -lc 'P="<repo>"; nice -n 19 cmake -S "$P/solver" -B ~/dama-build/solver3-dev -G Ninja -DCMAKE_BUILD_TYPE=Release && nice -n 19 cmake --build ~/dama-build/solver3-dev -j1 --target dama_solver && ~/dama-build/solver3-dev/dama_solver selftest "$P/egdb_raw/tests/data/vectors.tsv"'
```

## 9. Limits and open problems

- **The depth limit.** With the options off almost every long job
  ends `IGNOTO profondita` (paths beyond 100.000 plies), both
  in the opening and near the database. It is not a speed problem and nothing
  was changed: it is question D10 of RISOLUTORE that the campaign makes
  concrete. Mobility works around it in practice (no path that long in the
  benchmark), at the price of using the whole budget on the IGNOTO.
- **Small tables.** With 64 MiB per process the search goes into thrashing and
  loses solutions that arrive in a few seconds with 4 GiB. The campaign must
  give each worker a few GiB (the node allows about 12 with 28
  workers); ageing helps only if memory forces small
  tables.
- **Measurement conditions.** All the realistic measurements are with 28
  simultaneous processes: it is the regime of the campaign, but contention for bandwidth and cache
  makes comparisons of a few percentage points noisy (this is why
  minimum and maximum per job are reported). The node is chosen free by the
  wrapper but PBS can assign the remaining 84 threads to others: the load is
  noted at the start of each `job.log`.
- **Benchmark.** The positions come from random games: more unbalanced than the
  positions the manager will generate. The openings are not solved with 10^8
  expansions, so there the algorithmic options are compared only through
  indirect quantities (speed, re-expansions, replacements), not through time
  to solve. The group with ablation has six positions. The database is the
  2–8, not the 2–10.
- **Load test.** It uses the same job in all processes; it does not measure the
  memory of 28 processes with the 10-piece database.
- **Task 1.** The gain is 2–3% in the production build and zero in the
  portable build: the generator was a small part of the cost of
  an expansion. Large factors need fewer re-expansions and less repeated
  work, that is, algorithmic choices such as mobility, not touch-ups of the
  generator.
