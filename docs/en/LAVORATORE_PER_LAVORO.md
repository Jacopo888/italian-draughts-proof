> English translation of docs/LAVORATORE_PER_LAVORO.md as of commit c3577c1. The Italian original is the authoritative text.

# The worker at per-job cost: table, memory, fixed costs

Ledger of 14 November 2026. Measurements only on the cluster, with
`scripts/cluster/sol_job.sh`, label `lavoratore`, one job at a time, nodes
with the complete 2–10 piece database (`SOL_FULLDB=1`). Code changed:
`solver/` (table, job exit, `servizio`, measurement tools and a
new test) and one line of `manager/bench/minipilota.py`. No change to
`core/`, `egdb/`, `egdb_raw/`, `verify/`; every measured binary was
compiled against the versions of those folders at commit `c2236c1`
(section 12), because other agents are changing them in the working copy.

## In brief

- **Before**, with the 4 GiB table of the mini-pilot, 41–72% of a worker's CPU
  was system time: zeroing the pages of the table,
  touched at scattered points (with 4 KiB an expansion costs a new page; with
  huge pages, used for long budgets, every job zeroed and kept
  all 4 GiB, even if it was solved in 10^4 expansions).
- **The table follows the budget** (`--mib-tabella-max M`, new worker option,
  no change to the manager): 24 bytes per expansion, multiples of
  16 MiB, at least 16 MiB, at most M. The rule comes from measurements of solved jobs and times
  against table size at 10^4–10^8 expansions with the
  recommended options (section 3): from ~20 bytes per expansion upward the
  same jobs as with the 4 GiB table are solved, and faster.
- **Effect** (section 7, before and after interleaved under the same load, all
  certificates `VALIDO` ("valid")): worker slot time **×2.1–3.1 lower up
  to 10^6**, ×1.4 at 10^7, ×1.14 at 10^8; time to solve ×3 up to 10^6,
  ×1.3–1.7 at 10^7, ×1.08 at 10^8; same solved jobs, except one job of the 118
  candidates at 10^7 (previously solved at 64% of the budget: the following attempt
  takes it) and one more among the 72 hard roots at 10^8. Median of a
  10^4 job: 104 → 43 ms (job 36618), then 35 ms with the service noticing
  the end of a child immediately (job 36622: 119 → 35 ms).
- **Memory per worker** (section 6): anonymous peak 3.9 → 0.35 GB at 10^6,
  5.7 → 1.7 GB at 10^7, 7.2 → 4.8 GB at 10^8. Most of the «6–9 GB» of before
  were pages of the mapped database (shared cache) and the table. At 10^8 the
  largest term is now the graph of the final closure (~2 GB, tied to
  `mib_archivio`). Model: M(B) ≈ T(B) + R(B), with tables and remainders measured
  per class; 112 workers fit on the node up to budget 10^7 for all (~200
  GB), not all at 10^8 (~550 GB).
- **Reuse of the table across jobs** (section 3.5): the service lends every
  short job an already-touched 64 MiB table, with a new *generation*
  instead of zeroing; shown and tested identical to a new table
  (816 real jobs and ~70 in the test, file by file). −10% time at 10^4, −2% at
  10^5, nothing beyond.
- **Fixed cost** (section 4): the service's database index in huge
  pages (−10 ms per job, `fork` and exit), the executable's digest
  computed once (−3.6 ms), the service waking up at the end of each
  child instead of every 20 ms (−8 ms). `fsync` (1–2 ms) and
  self-verification (0.5–2%) measured and left as they are.
- **Children's certificates** (section 5): in the worker they cost 0.1–2.8% of the
  time; their real cost is the verification in the manager (4 s each): nothing to
  remove in the worker without changing the manager's facts.
- **Mini-pilot** (section 8): same six goals closed, workers' CPU
  1 200 → 268 s, node memory peak 25.9 → 8.9 GiB.
- **Tests**: `contatori_benchmark` 14/14 identical with the usual options;
  solver suite as before (only `ablazione_A` in the admitted counts);
  new test `lavoratore`; manager suite in three modes (process, service, as before) all OK.
- Jobs: **36614**, **36615**, **36618**, **36620**, **36622** (section 1).

## 1. How it is measured

**The regime.** The manager launches jobs through `dama_solver servizio`:
one process opens the 2–10 database once and does a `fork` for each job. The
new bench `solver/tests/banco_lavoratore.py` does exactly this: it keeps
28 jobs running (one per core), reads from the service, for each child, the user
and system CPU, the page faults and the time from `fork` to exit, and
samples the child's `/proc/<pid>/smaps_rollup` every second. A *trial* is a
configuration (budget, table options, environment, possibly another
executable); the jobs of all trials of a run are interleaved
in a fixed random order, so every trial runs under the same load and the times
are comparable across trials. With `--verifica` every certificate goes to
`dama_verify cert` with the 2–10 database; with `--uguali A=B` two trials must
give the same files job by job (outcome, certificate without the
`generatore` line, children's certificates, `figli.txt`, `esito.txt`, counters of
`statistiche.txt` without times, memory and table size).

**The options.** Always those recommended for the pilot
(LABORATORIO_1, section 4): `--lab-mobilita entrambi --lab-valutazione
quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048`, plus
`--certificati-figli` as the manager requests them.

**The roots.**

| Set | Roots | What it represents |
|---|---|---|
| candidates | the 84 positions of `manager/bench/candidati.txt` (11–13 pieces, plausible play), both goals: 168 | the nodes of the mini-pilot: with these options at 10^7 expansions almost all are decided (118 NON_PERDE ("does not lose"), 47 PERDE_INDIZIO ("loses, hint")), half already at 10^4 |
| hard | the 72 roots of the groups `apertura`, `medio`, `vicino` of `solver/tests/lab1_insieme.txt` (openings, middlegame, positions close to the database), with the goal from the list | jobs that use the whole budget: at 10^8, 24 of them remain IGNOTO ("unknown") |

The budget classes are 10^4, 10^5, 10^6, 10^7, 10^8 expansions (the manager
doubles the budget at each attempt, B0 · 2^(t−1)).

**The page tool.** `solver/tools/misura_pagine.cpp` maps anonymous
memory, touches it in randomly chosen pages (like a hash table) and measures the
first touch and the teardown, with 4 KiB or 2 MiB pages, private or
shared.

**The jobs.** **36614** (environment, pages, the worker before, tables on the
candidates), **36615** (fixed cost, tables on the hard roots at
10^6–10^8), **36618** (before and after, equality of reuse, memory, solver
suite), **36620** (mini-pilot before and after; its manager-test part did not start:
`run_all.sh` without execute permission in the archive), **36622** (final worker: quick tests, short classes, manager suite in three modes). 36613 stopped at compilation: the `egdb_raw/` of the working
copy, being modified by another agent, did not compile; from there on
everything is built on commit `c2236c1` (section 12). Load: 36614 and 36615 were alone
on the node (initial load 2–5 on 112 threads; during the benches 20–28, i.e. our
28 processes); 36618 and 36620 shared cpu05 with a job of another user (load 23–31): the before/after comparisons are interleaved in the same order and remain valid, the absolute times are pessimistic.

## 2. The worker before

**Environment** (cpu04, cpu05: 2 × Xeon Gold 6238R, 503 GiB, kernel 6.8).
Transparent huge pages (THP) in `madvise` mode (only where the process
asks for them), `defrag madvise`, **`shmem_enabled never`**: shared memory
cannot have huge pages. `max_ptes_none 511`, `use_zero_page 1`.

**The cost of touching new memory** (job 36614, one process; then 28 together):

| Map | Touched | Pages | First touch | Per page | Teardown |
|---|---:|---|---:|---:|---:|
| 4 GiB private | 16 MiB scattered | 4 KiB | 0.013 s | 3.1 µs | 0.012 s |
| 4 GiB private | 1 GiB | 4 KiB | 0.45 s | 1.7 µs | 0.12 s |
| 4 GiB private | 4 GiB | 4 KiB | 1.76 s | 1.7 µs | 0.53 s |
| 4 GiB private | **16 MiB scattered** | **2 MiB** | **0.81 s** (3.5 GiB resident) | — | 0.01 s |
| 4 GiB private | 4 GiB | 2 MiB | 0.99 s | 0.47 ms per 2 MiB | 0.01 s |
| 1 GiB shared | 1 GiB | 4 KiB (THP impossible) | 0.53 s | 2.0 µs | 0.16 s |
| 1 GiB private, **28 processes together** | 1 GiB | 4 KiB | 0.49 s | | **0.60 s** |
| 1 GiB private, 28 processes together | 1 GiB | 2 MiB | 0.57 s | | 0.05 s |

Zeroing memory costs ~0.4 ns per byte with 4 KiB pages (2.4 GB/s, almost
all in the fault) and ~0.23 ns with 2 MiB pages. With huge pages a scattered
touch zeroes the whole 2 MiB page: touching 16 MiB at random in 4 GiB
costs as much as zeroing 3.5 GiB. With 28 processes the teardown of small pages
becomes 5 times slower (contention in the kernel).

**The worker before** (job 36614, binary of `c2236c1`, 4096 MiB table as
in the mini-pilot, candidates, sums over the 168 jobs of each class):

| Class | Slot time (s) | of which search | outside the job | User CPU | System CPU | system share |
|---|---:|---:|---:|---:|---:|---:|
| 10^4 | 15.1 | 8.8 | 4.7 | 3.8 | 9.6 | **72%** |
| 10^5 | 68.4 | 50.8 | 11.6 | 20.0 | 46.3 | **70%** |
| 10^6 | 240.0 | 178.8 | 31.0 | 90.7 | 146.7 | 62% |
| 10^7 | 394.8 | 339.4 | 31.1 | 232.7 | 158.8 | 41% |

«Outside the job» is the time from `fork` to exit minus `tempo_totale`:
process creation, files written after the statistics, teardown. The system
time is almost all the table: a job of 10^5 expansions inserts
2·10^5 entries at random points of 4 GiB, i.e. it touches ~2·10^5 distinct pages and
zeroes as many (0.8 GB); with budget ≥ 4·10^6 the table is in huge
pages from the start and every job, even one solved in 10^4 expansions, zeroes
and keeps resident all 4 GiB (median resident memory of the table
at 10^7: 4096 MiB).

## 3. The table proportional to the job

### 3.1 How many entries are needed

With the recommended options an expansion inserts on average **1.9–2.5
entries** (`tt_inserimenti` / `espansioni`, over all classes and sets),
i.e. 80–100 bytes of table per expansion if nothing were ever replaced.
But there is no need to keep everything: replacement (RISOLUTORE 5.3) sacrifices first
the archive copies, then the recomputable terminals, then the open ones with less
work.

### 3.2 Candidates (job 36614)

Sums over the 168 jobs; «= ref» counts the jobs with outcome, expansions and
certificate identical to the 4096 MiB table of the same binary.

| Class | Table | Solved | = ref | Repl./exp. | Slot time | System CPU |
|---|---|---:|---:|---:|---:|---:|
| 10^4 | 4096 | 59 | 168 | 0 | 14.5 | 9.6 |
| | 64 | 59 | 168 | 0 | 10.3 | 5.9 |
| | 16 | 59 | 168 | 0 | **8.1** | 3.8 |
| 10^5 | 4096 | 84 | 168 | 0 | 64.4 | 43.3 |
| | 256 | 84 | 168 | 0 | 35.9 | 18.7 |
| | 64 | 84 | 168 | 0.001 | 24.8 | 9.3 |
| | 16 | 84 | 156 | 0.13 | **21.5** | 6.2 |
| 10^6 | 4096 | 104 | 168 | 0 | 222.3 | 130.2 |
| | 1024 | 104 | 168 | 0 | 137.5 | 56.8 |
| | 256 | 104 | 163 | 0.02 | 101.0 | 26.3 |
| | 64 | 104 | 150 | 0.78 | **91.0** | 16.0 |
| 10^7 | 4096 | 118 | 168 | 0.002 | 369.9 | 131.5 |
| | 2048 | 118 | 153 | 0.015 | 328.6 | 90.5 |
| | 1024 | 118 | 145 | 0.10 | **285.2** | 55.1 |
| | 256 | 115 | 139 | 1.2 | 291.3 | 33.8 |

All certificates different from the reference are `VALIDO` (413 checked).

### 3.3 Hard roots (job 36615)

72 roots; «common» are the jobs solved both with this table and with 4096
MiB, and the time is `tempo_totale` summed over them; the speed is that of the
IGNOTO jobs (which use the whole budget).

| Class | Table (bytes per expansion of the budget) | Solved | Lost / new compared to 4096 | Time on the common ones (compared to 4096) | Exp./s of the IGNOTO jobs |
|---|---|---:|---|---:|---:|
| 10^6 | 4096 MiB (4295) | 26 | — | 5.6 s | 257 k |
| | 1024 (1074) | 26 | 0 / 0 | ×1.65 faster | 490 k |
| | 256 (268) | 26 | 0 / 0 | ×2.39 | 688 k |
| | 64 (67) | 26 | 0 / 0 | ×2.74 | 749 k |
| | 16 (17) | 26 | 0 / 0 | **×3.17** | 944 k |
| 10^7 | 4096 (430) | 33 | — | 65.1 s | 582 k |
| | 2048 (215) | 34 | 0 / 1 | ×1.26 | 638 k |
| | 1024 (107) | 33 | 0 / 0 | ×1.30 | 678 k |
| | 512 (54) | 33 | 0 / 0 | ×1.55 | 709 k |
| | 256 (27) | 33 | 1 / 1 | ×1.39 | 788 k |
| | 128 (13) | 31 | **2** / 0 | ×1.82 | 980 k |
| | 64 (7) | 30 | **3** / 0 | ×1.95 | 1 129 k |
| 10^8 | 4096 (43) | 36 | — | 209 s | 684 k |
| | 2048 (21) | **37** | 0 / 1 | ×1.12 | 807 k |
| | 1024 (11) | 35 | **1** / 0 | ×1.17 | 1 034 k |
| | 512 (5) | 33 | **3** / 0 | ×1.54 | 1 186 k |

All 150 certificates different from the reference (and all those of the
reference) are `VALIDO`. Huge pages: with 512 MiB at 10^7 (huge pages
from the start, current policy) against small pages the same time (42.0
against 43.4 s on the common ones); at 10^6 with 128 MiB huge pages from the start
against small ones equal (89.3 against 90.0 s of slot time).

**Reading.** A smaller table is **faster** per expansion (less
memory zeroed, fewer cache and TLB misses) and, as long as it has at least
**~20 bytes per expansion of the budget** (a quarter of the inserted entries), it solves
the same jobs as the 4 GiB table. Below ~13 bytes it starts losing some
(thrashing: 2 replacements per expansion, as in OTTIMIZZAZIONE_RISOLUTORE_3
with 64 MiB at 10^8). Exception to keep in mind: on the candidates at 10^7 the
256 MiB table (27 bytes) leaves IGNOTO 3 jobs out of 118 that with 4 GiB were
solved between 75 and 77% of the budget (section 7: it is the «close to the
budget limit» effect).

### 3.4 The rule

`--mib-tabella-max M` (new worker option):

> table = **24 bytes per expansion of the budget**, rounded up to
> a multiple of 16 MiB, at least 16 MiB, at most M MiB (M if the budget is only in
> seconds).

| Budget | 10^4–7·10^5 | 10^6 | 2·10^6 | 4·10^6 | 10^7 | 2·10^7 | 5·10^7 | 10^8 | 2·10^8 |
|---|---|---|---|---|---|---|---|---|---|
| Table (MiB) | 16 | 32 | 48 | 96 | 240 | 464 | 1152 | 2304 | 4096 with M = 4096 |

24 bytes leave a margin above the ~20 where the hard roots lose
nothing, without rounding to powers of two that would sometimes double the
table. The table stays fixed for the whole job (RISOLUTORE 5.5): it is
sized at startup from the budget, which the job knows. The manager passes it
like the other options: `--opzioni-lavoratore "--mib-tabella-max 4096 ..."`;
no change to the manager. `configurazione.txt` writes the size used and
the rule.

**Why the result is the same when nothing is lost.** A table
entry is lost only by replacement or by a failed insertion (5.3); if a
job with the small table does none of them (`tt_sostituzioni_*` and
`inserimenti_falliti` at zero), every lookup in the table finds the same entry
it would find in a larger table (the comparison is on the full key,
the bucket index does not matter), so the search is the same expansion by
expansion and the files are identical, except `tt_capacita` and `tt_byte`. The test
`lavoratore` checks this on every job without losses; when there are losses
the job is a different deterministic job, and its certificate goes to
`dama_verify`.

### 3.5 Reuse of the table across jobs, with a generation

With the proportional table the cost of zeroing it remains for short jobs:
a job of 10^4 expansions with 16 MiB touches all 4 096 pages (2·10^4
random insertions) and pays ~7 ms of faults out of ~45 ms. The alternative is not to
zero: reuse the memory of the previous job's table.

**How.** The service keeps a *pool* of tables: one **shared** anonymous
map of 64 MiB for each running job, created at the first request
that finds it all occupied, lent to the child at `fork` and returned when
the child is reaped (even if it was killed). A job whose table fits
in 64 MiB (with the rule: budget up to ~2.8·10^6) uses it instead of new
memory; larger tables stay fresh and private as before. Shared
memory has no huge pages on these nodes (`shmem_enabled never`): for
tables above 64 MiB reuse would lose the huge pages and the gain
on zeroing would be under 1% of the job (section 3.3).

**Generation instead of zeroing.** In the default entry format
(40 bytes, RISOLUTORE 5.2) the state byte uses 3 bits for `TTState`; the other
5 bits now carry the table's *generation*. A new (zeroed) table
has generation 0; a reused table takes a new one (1..31, and when the 5
bits would run out the memory is zeroed once and it restarts from 1, i.e. one
zeroing every 31 jobs). An entry is **live** if its generation is that
of the table and its state is not `Empty` (`TT::live`); with generation 0
the condition is exactly the previous one, `stato != Empty`.

**Why a job gives exactly the files of a new table.** (1) Whoever reads
the table reaches it only through `find`, `insert` and the three scans
(`occupancy_scan`, `locked_count`, `drop_indizi`); all of them consider an entry
only if it is live, and every `TTEntry` handle returned points to a live entry
(or a local one). (2) In a reused table, at the start of the job no entry is
live (the previous generations are all different from the new one, and after the
wrap-around of the 5 bits the memory is zero), i.e. the observable state is that of a
new table; `occupied_` starts from 0 as in a new table. (3)
`insert` chooses as victim the first non-live entry of the bucket (in a new
table: the first `Empty`), then rewrites it entirely (`reset`) and assigns it the
current generation: afterwards, its fields are those it would have in a new
table. The fields of a non-live entry are never read before being
rewritten. (4) Therefore the sequence of live entries, and everything the search
reads, is the same with reused or zeroed memory: same expansions, same
files. The other structures (archive, PEND, frames) stay new for every job,
because every job is still a new child process; only the memory
of the table is reused. A child killed in the middle of a write leaves entries of a generation
that the following job does not see.

**Tested** (section 8): the test `lavoratore` sends ~70 jobs one at a time
(each one reuses the table of the previous one, the generation wraps around) in random
order, with tables of 16, 32, 64 MiB and from the rule, and compares every file with
a `risolvi` with a new table; on the cluster 816 real jobs (168 candidates × 4
classes and 72 hard roots × 2 classes, 2–10 database, in random order and 28
at a time) give identical files with and without pool (`--uguali`, job 36618).

**Measured gain** (job 36618, same tables, with and without pool):

| Class | Slot time without → with pool | System CPU | Per job (median) |
|---|---|---|---|
| 10^4 | 8.1 → 7.3 s (−10%) | 3.1 → 2.0 s | 50 → 43 ms; system 20.6 → 10.7 ms; minor faults 9 213 → 1 647 |
| 10^5 | 21.6 → 21.1 s (−2%) | 5.4 → 4.3 s | |
| 10^6, 10^7 | equal (±1%) | | |

A real gain only for short jobs, which however are many: with B0 = 10^5
the first attempt of every node is of this class. Memory cost: 64 MiB
shared per running job, i.e. 1.8 GB per service of 28 workers,
counted once. It is switched off with `DAMA_SOLVER_SERVIZIO_TABELLE_MIB=0`.

**The discarded alternatives.** A persistent worker without `fork` (one
session after another in the same process) would also reuse archive and
frames, but would lose the isolation that the manager gets today from one process
per job (PROFILO_CATENA 4.1), and the gain above says that beyond the table
there is nothing else to take. `MAP_POPULATE` on the fresh table zeroes everything in
advance: it pays only if the job touches all of it. «Table created in the
child» was already the case: the map has always belonged to the child.

## 4. The fixed cost of a job

Job 36615, candidates, sums over 168 jobs at 10^4 (16 MiB table):

| | Slot time | outside the job | System CPU |
|---|---:|---:|---:|
| before (`c2236c1`, 4096 MiB) | 14.3 s | 4.4 s | 8.8 s |
| 16 MiB table, service index in small pages | 9.0 s | 4.5 s | 3.7 s |
| 16 MiB table, index in huge pages | **7.4 s** | **2.9 s** | **2.8 s** |

- **Database index in huge pages.** The service keeps ~0.75 GB of
  private index of the 2–10 database (PROFILO_CATENA 2). Every `fork` copies one
  page-table entry for each 4 KiB page (~190 000) and every
  exit of the child tears them all down. The service now moves into huge pages,
  before the first `fork`, its large private anonymous regions that are resident
  almost entirely (`MADV_COLLAPSE`, same addresses and same content):
  `fork` and exit handle one entry every 2 MiB. Gain: ~10 ms per job
  (−36% of «outside the job» time, −18% of slot time at 10^4). No
  extra memory (only regions at least 90% resident). It is switched off with
  `DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=0`.
- **The service noticed the end of a job late.** The loop of the
  service looked at finished children only when a 20 ms `poll` expired:
  on average 10 ms more per job, on the manager's critical path. Now a
  `SIGCHLD` handler writes a byte to a pipe that the `poll` listens to: the
  service answers `fine` as soon as the child exits. Job 36622 (same random
  order, same load): median of a 10^4 job 42.8 → 35.2 ms (time
  «outside the job» 16.8 → 8.9 ms), of a 10^5 job 55.5 → 49.3 ms; slot time
  −21% at 10^4, −8% at 10^5. The child resets `SIGCHLD` to the default
  behaviour and closes the pipe.
- **Digest of the executable.** Every child computed the SHA-256 of its own
  executable (for `configurazione.txt` and the `generatore` line of the
  certificates); now the service computes it once before opening
  requests and the children inherit it: −3.6 ms per job («outside» time at 10^4
  from 4.7 to 4.1 s over 168 jobs in job 36614, same binary and same table
  apart from this). The file is the same for the whole life of the service
  (the child's `/proc/self/exe` is the parent's).
- **`fsync` of the job's files** (`tempo_fsync`, new): 1.2–2.2 ms per
  job on local disk (~6–10 files). Less than 1% of slot time even at
  10^4: not touched (RISOLUTORE 2.8 requires synchronizing every file).
- **Self-verification** (`tempo_autoverifica`): 0.5–1.8% of slot time depending on
  the class; it stays (6.8).
- **Huge pages for small tables**: at 10^4 and 10^5 with 16 and 64 MiB,
  huge pages from the start against small ones: ±4%, in the noise. The current
  policy (huge pages from the start only with budget ≥ 4·10^6, i.e. tables
  of 96 MiB and up with the rule) stays.

## 5. The children's certificates

Measured separately for the first time (`tempo_figli`: extraction,
writing with `fsync`, rereading and self-verification of every certificate of a
child):

| Set, class | Share of the job's slot time |
|---|---:|
| candidates, 10^4–10^7 (job 36614, table 4096) | 0.6–1.5% |
| candidates, 10^5–10^7 with small tables | 1.9–2.8% |
| hard, 10^6–10^8 (job 36615) | 0.1–0.5% |

In the worker they cost little: the 6% of «internal remainder» of PROFILO_CATENA was
mostly the final closure. Their real cost is outside the worker:
**every certificate of a child that the manager checks costs ~4 s of
`dama_verify`** (opening the database) and takes up half the bytes of the
`lavori/` folder. The manager already avoids this with `--figli grafo`
(it checks only the children that are nodes of the upper graph) and proposal 9.1
of PROFILO_CATENA (verifier in service mode) removes almost all of it.
On the worker's side there is nothing measurable to remove without
changing the manager's facts: a child that the job does not certify today does not
become a fact if its node enters the graph later (division), and the
plans would change. Proposal for the manager (not done here, section 11): do not
copy or keep `figli/` of solved jobs whose node will not be divided.

## 6. Memory per worker and per node

**What is counted.** The `smaps_rollup` sample of each child separates
**anonymous** memory (`Pss_Anon`: table, archive, PEND, frames, graph
of the closure, pages copied from the service) from **file** memory
(`Pss_File`: the pages of the mapped database read by the job). The latter are
system cache, shared by all processes of the node and reclaimable: they are not
memory of the worker. The «6–9 GB per worker» of PROFILO_CATENA were
partly these (`Private_Clean` of the database touched by a single child, which
counts as private in the PSS) and the resident memory inherited from the service
(`ru_maxrss` of a child starts from that of the parent).

**Measurements** (job 36618, jobs longer than 3 s, peaks per job, MiB):

| Class | Set | Anonymous before: maximum | Anonymous after: median / p90 / maximum | of which table | remainder after: p90 / maximum | File: p90 / maximum |
|---|---|---:|---:|---:|---:|---:|
| 10^6 | hard | 3 889 | — / — / 345 | 32 | — / 313 | — / 284 |
| 10^7 | hard | 5 686 | 1 271 / 1 562 / 1 664 | 240 | 1 322 / 1 424 | 1 210 / 3 905 |
| 10^7 | candidates | 5 583 | 516 / 1 391 / 1 638 | 240 | 1 151 / 1 398 | 1 453 / 2 301 |
| 10^8 | hard | 7 198 | 3 630 / 4 511 / 4 810 | 2 304 | 2 205 / 2 504 | 3 804 / 5 252 |

Jobs up to 10^5 finish between one sample and the next: 16 MiB table,
archive under 1 MiB.

**Where the remainder goes.** Besides the table, at 10^8: archive (the map
of the archive is 130–520 MiB: 65 bytes per slot, load between 3/8 and 3/4, plus
the transient copy when it doubles) and above all the **final closure**
(4.3.3) of the IGNOTO jobs, which builds the explicit graph up to
`max_nodi_chiusura` nodes, by default `mib_archivio`·2^20/256 = 8.4 million with
2048 MiB (~150–250 bytes per node between node, index and successors: up to ~2 GB).
The remainder is the same before and after (median 1.9 GB at 10^8 in both cases): the
table was the part that depended on the configuration. PEND stays under 0.1
MiB, the frames a few MiB.

**The model.** For a worker with budget B, in GB:

> M(B) ≈ T(B) + R(B), with T(B) = the table of the rule (0.016 up to 7·10^5,
> 0.24 at 10^7, 2.3 at 10^8) and R(B) the remainder: ≤ 0.35 up to 10^6, ≤ 1.4 at 10^7,
> ≤ 2.5 at 10^8 (measured maxima), with the structural limit R ≤ ~2.2·`mib_archivio`
> (archive up to ~1.07× plus the closure graph up to ~1×).

The same service adds, once: ~0.75 GB of index of the 2–10 database
(shared copy-on-write by all children, now in huge pages) and the
table pool, 64 MiB per running job (1.8 GB with 28). The verifier
today costs ~0.4 GB per running check (PROFILO_CATENA 6). The page cache
of the database is shared and reclaimable: a 10^8 job touches up to
5 GB of it, but the total on the node is bounded by the size of the files read.

**The node** (503 GiB, plan: 4 jobs × 28 workers = 112):

| Class of all 112 workers | Before (maximum per worker) | After | Total after + 4 services (4 × 2.6 GB) |
|---|---:|---:|---:|
| ≤ 10^6 | 3.9 GB → 437 GB | 0.35 GB | 50 GB |
| 10^7 | 5.7 GB → 638 GB | 1.7 GB | 200 GB |
| 10^8 | 7.2 GB → 806 GB | 4.8 GB | 548 GB |

Before, 112 workers did not fit in the node already with 10^6 jobs at the
4 GiB table; after, they fit up to 10^7 with a wide margin. With jobs all of
10^8 they do not fit yet: the dominant term is the graph of the final closure
(~2 GB), tied to `mib_archivio`. For the manager's admission rule:
launch a job only if the sum of the M(B) of the running jobs, plus the
services and the verifications, stays under ~460 GB; or, for budgets from 10^8
up, an explicit `--max-nodi-chiusura` (proposal, section 13: not measured).

## 7. Before and after

Job 36618 (cpu05; load during the benches 23–31, i.e. our 28 processes
plus a job of another user started earlier). **Before**: binary of `c2236c1`,
`--mib-tabella 4096`, the service of that time. **After**: `--mib-tabella-max 4096`,
table pool, index in huge pages, digest computed once. The two
configurations are interleaved in the same random order. Every certificate
`prima` and every certificate `dopo` different from the `prima` one was checked
by `dama_verify cert` with the 2–10 database: all `VALIDO` (Table: solved
before → after; slot time and CPU summed over all jobs of the class; «time
to solve» = `tempo_totale` summed over the jobs solved by both).

| Set, class | Solved | Slot time | CPU (of which system) | Time to solve | Maximum anonymous memory |
|---|---|---|---|---|---|
| candidates, 10^4 | 59 → 59 | 15.4 → 7.3 s (**×2.1**) | 13.4 (9.4) → 4.8 (2.0) s | ×2.1 | — |
| candidates, 10^5 | 84 → 84 | 65.9 → 21.1 s (**×3.1**) | 64.0 (43.6) → 18.7 (4.3) s | ×3.2 | 0.66 → < 0.1 GB |
| candidates, 10^6 | 104 → 104 | 223.1 → 85.1 s (**×2.6**) | 220.4 (129.3) → 82.6 (10.0) s | ×3.0 | 4.0 → 0.33 GB |
| candidates, 10^7 | 118 → **117** | 381.1 → 270.2 s (×1.41) | 377.9 (136.7) → 267.4 (26.8) s | ×1.29 | 5.6 → 1.6 GB |
| hard, 10^6 | 26 → 26 | 218.9 → 85.4 s (**×2.6**) | 217.5 (124.2) → 84.4 (9.7) s | ×3.6 | 3.9 → 0.35 GB |
| hard, 10^7 | 33 → 33 | 785.4 → 560.3 s (×1.40) | 781.9 (174.5) → 558.9 (47.6) s | ×1.69 | 5.7 → 1.7 GB |
| hard, 10^8 | 36 → **37** | 4 473 → 3 936 s (×1.14) | 4 466 (322) → 3 930 (210) s | ×1.08 | 7.2 → 4.8 GB |

Per job at 10^4 (medians): 104 → 43 ms; system time 64 → 11 ms. With
the immediate wake-up of the service (section 4, job 36622) 119 → 35 ms, and at
10^5 149 → 49 ms (same jobs, before and after interleaved).

**The job lost and the one gained.** Candidates at 10^7: p069 B, which before was
solved with 6.4 M expansions out of 10 M, after ends IGNOTO due to budget; with the
256 MiB table of job 36614 this happened to three jobs solved between 7.5 and 7.7 M.
They are jobs solved close to the budget limit: the small table costs a few
more re-expansions. In the manager the following attempt has double budget (and
double table) and solves them; the cost is one more attempt for about 1% of the
jobs of that class, against 30–40% less time on all of them. Hard at
10^8: M06W, IGNOTO before, is solved after with 92 M expansions. With 24 bytes per
expansion none of the classes loses jobs on the hard roots.

**The gain is where the system time was the table**: up to 10^6 the
worker costs 2 to 3 times less, at 10^7 30–40% less, at 10^8 10–14%
less, and memory per worker drops from 4–7 GB to 0.3–4.8 GB depending on the
class.

## 8. Tests

**New test `lavoratore`** (`solver/tests/test_lavoratore.py`, in CTest): (1)
the rule: for 12 budgets and 5 caps `configurazione.txt` gives the size
recomputed by the test with the constants the file declares, the table does not
exceed that size, and `--mib-tabella-max` is rejected together with
`--mib-tabella`, with `--voci-tabella` or with 0; (2) every job with the table
of the rule that has not lost entries gives the same files as the 1 GiB table, and
every certificate of the two goes to `dama_verify`; (3) `servizio` = `risolvi`, file
by file, including the `eseguibile` and `generatore` lines; (4) table reuse
(section 3.5): ~70 jobs one at a time in random order, files equal to
those of a new table, at least 40 with the pool table, the generation
wraps around. Positions without database and, with `DAMA_EGDB_DIR`, those with the 2–8 in
ablation.

**On the cluster:**

| Test | Job | Outcome |
|---|---|---|
| `contatori_benchmark` (usual options: 14 jobs, counters and certificates identical to the reference) | 36615, 36618, 36622 | 14/14 equal, every time |
| `lavoratore` | 36618, 36622 | OK (36615 had found an error in the test: the ablation jobs sent to a service opened without `--ablazione`; corrected) |
| complete solver suite (14 tests, `ctest -j6`) | 36618 | 13/14; only `ablazione_A` fails, in the layers k = 5 PERDE ("loses") under the 60 s cap, with 16/20, 13/20, 13/20 and 229/229 solved: the same admitted counts |
| reuse = new table on real jobs (`--uguali`) | 36618 | 816 jobs, 0 different |
| all `prima` certificates and the different `dopo` ones (`dama_verify cert`, 2–10 database) | 36614, 36615, 36618 | all `VALIDO` (413 + 150 + 2 × 51 + …; no rejection in any job) |
| manager suite (`manager/tests/run_all.sh` of the commit, final worker) | 36622 | normal mode 5/5 OK (graphs, real, injections, invariants, interruptions); `--esecutore servizio` 4/4 OK (without `iniezioni`, whose fake worker has no `servizio`); `--verifica seriale --figli tutti` 5/5 OK |
| final worker = job 36618 (`--uguali`, 336 jobs) | 36622 | certificates without `generatore`, children's certificates, expansions identical; only the files containing the executable's digest differ (`figli.txt`, `esito.txt`, `certificato_impronta`) |

**The mini-pilot, from start to finish** (job 36620, `manager/bench/minipilota.txt`,
six goals, `--esecutore servizio`, 28 slots; node with another job: load
23–28 during «before», 17–26 during «after»). «Before»: worker of
`c2236c1` with 4 GiB; «after»: this worker with `--mib-tabella-max 4096`
(at B0 = 10^5 the table is 16 MiB). The manager is the one of the commit.

| | before | after |
|---|---:|---:|
| goals closed (root certificate checked in full) | 6/6 NON_PERDE | 6/6 NON_PERDE |
| wall time m1 / m2 / m3 / m4 / s1 / s2 | 124 / 76 / 55 / 23 / 13 / 33 s | 92 / 63 / 52 / 25 / 12 / 31 s |
| jobs (sum) | 1 282 | 1 357 |
| slot time of the jobs | 1 253 s | **291 s** |
| CPU of the jobs (system share) | 1 200 s (75%) | **268 s (18%)** |
| outside the job | 320 s | 33 s |
| CPU of the verifications | 2 497 s | 2 344 s |
| PSS peak of the manager's tree | 25.9 GiB | **8.9 GiB** |

The smaller tables change some job results (at 10^5 the 16 MiB table
replaces), so the plans are not the same (m3: 199 jobs against
145); the root certificate changes but is checked in full by the
manager. The worker now costs **4.5 times less CPU** and a third of the memory;
wall time changes much less (from −26% to +9% per goal, with different load) because now the verifier dominates (876% of the
CPU of the jobs) and the free slots between waves (64%): PROFILO_CATENA 9, items 1 and 4.

## 9. Recommended worker configuration for the pilot

- **Execution**: `dama_gestore esegui --esecutore servizio` (fork server, with the
  table pool and the index in huge pages, both active by default).
- **Worker options** (`crea --opzioni-lavoratore`):
  `--mib-tabella-max 4096 --lab-mobilita entrambi --lab-valutazione quiete
  --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048`. The table
  follows the budget (24 bytes per expansion: 16 MiB up to 7·10^5, 240 MiB at
  10^7, 2.3 GiB at 10^8); 4096 is the cap for budgets from 1.8·10^8 up.
- **Huge pages**: no setting; they stay from the start for budgets from
  4·10^6 (tables of 96 MiB and up), never for shorter ones;
  `DAMA_SOLVER_PAGINE_GRANDI` must not be set.
- **Archive**: 2048 MiB as LABORATORIO_1 recommends; here the archive
  map did not exceed 520 MiB at 10^8, but `mib_archivio` also sets
  the limit of the final closure graph, which dominates memory at 10^8
  (section 6).
- **How many workers**: with the model of section 6. 4 × 28 = 112
  workers fit on the node up to budgets of ~10^7 for all (≤ 1.7 GB
  each); with many 10^8 jobs (up to 4.8 GB) the sum must be kept under
  ~460 GB: about 90 workers at 10^8 together, or fewer jobs.
- **B0**: PROFILO_CATENA 8 advises B0 ≥ 10^6; with the current worker a
  10^5 job costs ~50 ms instead of ~150 (median), and a 10^4 one 35 ms
  instead of ~110: short jobs weigh less, but the real cost of a short job
  remains in the manager (a 4 s verification per certificate, as long as `dama_verify`
  opens the database at every call).

## 10. What changed

| File | What |
|---|---|
| `solver/src/search.hpp` | `Config::mib_tabella_max`; `table_mib_for_budget` (the rule, 3.4); `Archive::allocated_bytes` |
| `solver/src/main.cpp` | `--mib-tabella-max`; in `servizio`: executable digest before the `fork`s, index in huge pages (`collapse_resident_anonymous`), pool of reused tables, wake-up with `SIGCHLD` (pipe), three more fields in the `fine` line |
| `solver/src/tt.hpp`, `tt.cpp` | generation in the state byte (default format), `TT::live`, lent memory (`TTStorage`, `tt_set_storage`), `resident_bytes` |
| `solver/src/output.cpp` | new counters; `mib_tabella_max` line in `configurazione.txt` only with the option |
| `solver/src/stats.hpp` | `tempo_figli`, `tempo_fsync`, `tempo_cpu_utente`, `tempo_cpu_sistema`, `memoria_tabella_residente`, `memoria_archivio_allocata`, `memoria_tabella_condivisa` |
| `solver/src/common.*` | `fsync_micros` |
| `solver/tests/test_lavoratore.py`, `CMakeLists.txt` | new test `lavoratore` (section 8) |
| `solver/tests/banco_lavoratore.py`, `solver/tools/misura_pagine.cpp` | measurement tools |
| `solver/cluster_jobs/lav_0*.sh`, `lav_solo_lavoratore.sh`, `lavoratore_base.tar` | cluster jobs and build on `c2236c1` (section 12) |
| `solver/README.md` | section «Worker per job» |
| `manager/bench/minipilota.py` | one line: `--mib-tabella 0` does not pass the table option (to use `--mib-tabella-max` in `--opzioni-lavoratore`) |

With the usual options (no `--mib-tabella-max`, fresh table) the
search is the one of before: `contatori_benchmark` 14/14 identical (section 8).

## 11. Proposals

**For the specification (`docs/RISOLUTORE.md`)**, none applied:

1. 2.4 and 5.5: `mib_tabella` can be derived from the budget
   (`--mib-tabella-max M`: 24 bytes per expansion, multiples of 16 MiB, at least
   16, at most M); the table stays fixed for the job. Recommended value for
   the campaign in section 9.
2. 5.2: the state byte carries a generation in bits 3–7 (0 in a new
   table); an entry of another generation is free. 5.5: «allocated
   at startup» becomes «allocated, or reused with a new generation,
   at startup». 2.1 does not change: every job has its own session; only
   the memory is reused.
3. 9.3–9.4: the new counters (`tempo_figli`, `tempo_fsync`,
   `tempo_cpu_*`, `memoria_tabella_residente`, `memoria_archivio_allocata`,
   `memoria_tabella_condivisa`).
4. `memoria_dichiarata` (2.4): today it sums the table, `mib_archivio` and the
   pending ones; the model of section 6 says how much is really used.
5. The subcommand `servizio` (PROFILO_CATENA 4.1) is not in the specification: it should be
   described in 2.8 with the protocol, the table pool and the huge pages
   of the index.

**For the manager** (not done here; another agent is working on it): with
`--figli grafo` do not copy and prune `figli/` of solved jobs (section 5);
use the memory model (section 6) to choose how many workers per
node; pass `--mib-tabella-max` in `--opzioni-lavoratore`.


## 12. How to reproduce

The binaries are built on commit `c2236c1`: the archive
`solver/cluster_jobs/lavoratore_base.tar` (3.7 MB, not left in the working
copy) contains `solver core egdb egdb_raw verify ref corpus manager
docs/REGOLE.md` of that commit and is regenerated before the jobs with

```sh
git archive --format=tar -o solver/cluster_jobs/lavoratore_base.tar c2236c1 \
    solver core egdb egdb_raw verify ref corpus manager docs/REGOLE.md
```

On top of that tree goes the `solver/` of the working copy;
`lav_solo_lavoratore.sh` removes from it the lines of another work in progress
(opening the database with `--indice-db`, which requires its changes to
`egdb/`). Jobs 1 and 2 were run with the code of that time (the rule
was still on trial: the tables are given explicitly there with
`--mib-tabella`, so their numbers do not depend on the rule).

```sh
W="/c/Program Files/Git/usr/bin/bash.exe"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 110 190 solver/cluster_jobs/lav_01_misure.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 115 190 solver/cluster_jobs/lav_02_tabelle.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 118 190 solver/cluster_jobs/lav_03_finale.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 118 190 solver/cluster_jobs/lav_04_gestore.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 118 190 solver/cluster_jobs/lav_05_servizio.sh solver manager scripts
```

`lav_02`–`lav_05` use the binaries left in `$BUILD/bin` by the previous jobs
(`lav-verify`, `lav-solver-base`, `lav-solver-3`, `lav-egdb_tool`).

The summaries are regenerated from the TSVs brought back in `_cluster/lavoratore/<job>/`:

```sh
python3 -I -B solver/tests/banco_lavoratore.py --riassunto _cluster/lavoratore/<job>/<file>.tsv --riferimento _prima \
    [--uguali e5_dopo=e5_dopoNP ...]
```

A bench by hand, on a reserved node:

```sh
python3 -I -B solver/tests/banco_lavoratore.py --solver <dama_solver> --verify <dama_verify> --db <2-10> \
    --lista manager/bench/candidati.txt --obiettivi W,B --opzioni "<opzioni raccomandate>" \
    --prova "prima|1e5|--mib-tabella 4096|SOLVER=<vecchio dama_solver>" --prova "dopo|1e5|--mib-tabella-max 4096|" \
    --paralleli 28 --tmp <disco locale> --tsv out.tsv --memoria --verifica --riferimento prima
```

## 13. Open problems

- **The final closure at 10^8.** The explicit graph of the final closure of the
  IGNOTO jobs reaches ~2 GB (limit derived from `mib_archivio`) and is now the
  largest term of memory at 10^8. An explicit `--max-nodi-chiusura`
  (for example 4·10^6 nodes, ~1 GB) would halve it; it is not measured how
  often the final closure solves the root with a lower limit.
- **Jobs solved close to the budget limit** (section 7): with the rule
  ~1% of the candidates' jobs at 10^7 moves to the next attempt. If the
  pilot shows more, 32 bytes per expansion instead of 24.
- **Sets.** The candidates are easy with the recommended options and the
  2–10 database (at 10^7 almost all decided); the hard roots are 72. The
  rule is measured at 10^6, 10^7, 10^8; budgets from 10^9 up (pilot)
  give tables at the cap M and are not measured.
- **Memory sampled every second**: the peaks of jobs shorter than one
  second are not seen (they are small: 16 MiB table). The transient
  peak when the archive map doubles (old + new)
  can fall between two samples.
- **The table pool** is sized at 64 MiB per running job; with many
  running jobs and few short ones it is idle shared memory (1.8 GB per service
  of 28). It can be reduced with `DAMA_SOLVER_SERVIZIO_TABELLE_MIB`.
- **The file `main.cpp` also contains the work of another agent** (the lines
  of `--indice-db`, docs/APERTURA_DATABASE.md, in progress): the binaries of this
  document lack them (`lav_solo_lavoratore.sh`); when both works
  are accepted they must be compiled together and the tests `lavoratore` and
  `contatori_benchmark` run again.
- **The certificate verifications** (4 s each, opening the database) remain
  the largest cost per short job in the chain (PROFILO_CATENA 9.1): outside
  the worker.
