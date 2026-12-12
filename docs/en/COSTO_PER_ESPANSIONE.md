> English translation of docs/COSTO_PER_ESPANSIONE.md as of commit c3577c1. The Italian original is the authoritative text.

# Cost per expansion: fourth revision of the worker

Ledger of 15 November 2026, worktree `dama-sol-costo`, branch `sol/costo`.
No commit. Measurements only through the wrapper, label
`costo`, node cpu04; on the laptop only compilation and selftest at nice 19.

Status: experiments concluded, **RETE VERDE and REVISIONE VERDE, 36822**. No
value error found in lab2; added an independent check of
all 27 features. Three simplifications of the closure kept:
−6–7% on the closure, −1.4–2% on the total with full report (36821).
No measurable gain at the manager's light pauses. DB experiment
with exact filter discarded (less than 1%); no cache added. Already
passed 280877 checks, 192 comparisons of the candidate and 109222 bytes of lab2
dump identical. **36825: eight certificates of the measured cases, all VALIDO ("valid")**;
syntax check of the reproducers passed. Work concluded.
The following sections also keep the chronological diary
of the attempts and of the fixes to the bench.

## Part 1: second iteration of laboratory 2

The adversarial reading did not find a difference in the values. The count
of simple moves is used only if the other side has no captures: for
every man it counts the free forward destinations and for every king the four
neighbours. Two different simple moves do not produce the same successor. The
masks are limited to the 32 squares; `countr_zero` is called only
on non-zero masks. The three advancement planes represent the bits of
`7-r` for White and of `r` for Black, also on the extreme rows.

The reused flag is recorded before the quiescence, on the original key,
not on the leaves reached by the recursion. It is reused only with equality
of the whole key, including the side to move. The colour swap rotates the board
and swaps the side to move: the existence of the capture stays unchanged. If the key
does not coincide, it is recomputed. The default value of the key (empty
board) correctly has capture false.

**Limit found in the existing check:** `LAB2_NEED_VERIFICA` compares
opponent mobility and capture for the side to move, but not all the features:
advancement and blocks have no twin in the dump. The Python test `lab2`
compares the model factors on the features already written by the C++,
so it is not an independent check of the latter. Addition in progress:
differential selftest of all 27 features, with geometry
rebuilt by coordinates and a reference generator; systematic cases
on edges, promotion rows, both colours and kings, then random
positions, captures and calls that invalidate the reuse of the flag.

## Part 2: measurements and interventions

Before changing the search path: profile with growing table
500000, roots from 14 to 22 pieces, pieces rule and model. The cache
of the whole evaluation of job 36660 is not proposed again. One must measure
separately the reads at the quiescence leaves, distinct positions and
possible hits of small exact caches, plus checkpoints and decoded bytes.

History consulted: REVISIONE_LAVORATORE, OTTIMIZZAZIONE_EGDB and _2,
EGDB_VELOCE, the three OTTIMIZZAZIONE_RISOLUTORE, RISOLUTORE §4–§6,
LABORATORIO_2_STIME_IMPARATE and TABELLA_CHE_CRESCE. Do not retry caches
of whole blocks, large tables of symbol pairs, SIMD gather,
TT layouts already discarded or periodic closures as a neutral optimization.

Measurements, jobs and final verification still to be run. This document does not
attest a green test net until it explicitly reports its result.

First job submitted: **36815**, cpu04 requested, 4 CPUs, 20 minutes, 16 GiB,
script `costo_01_profilo.sh`. It freezes in `$BUILD/bin/costo-base-{rel,prof}`
the reference before optimizing. Twenty validation roots (two per
step and two goals), budget one million, two guides, two Release passes
and one instrumented. The leaf counters are diagnostic, compiled
only with SOLVER_PROFILE: exact set of keys and direct-mapped simulation
of 256, 4096, 65536 entries, comparison always on the whole key.
The reader statistics are pre/post differences of each single quiescence
read. `prepare` and `finish` separate index and decoding; the time
of the diagnostic bookkeeping is attributed to a section of its own.

### First measurement, 36815

Completed on cpu04, initial load **0.10 / 0.44 / 1.74**, 4 CPUs.
Build without warnings; selftest **280877 checks, zero failed**. The filter
of the first bench also included indices 10 and 11 (prefix `V14_1`):
so there are **40 roots**, 240 runs, all with code 0 or 4.
It is not a solver error; the filter will be made exact in the repetitions.

First cases read, pieces guide: V14_0W 63204 reads, 60877 distinct
keys, hit at 4096 entries 2.63%; V16_0W 1983026 reads, 994360 distinct,
hit 18.30%; V18_1W 1670537 reads, 988243 distinct, hit 7.56%;
V22_0W 1814213 reads, 1134827 distinct, hit 5.71%. A cache is not
yet justified: most reads end before the data.

**Result that guides the next experiment:** in the same cases the
reader's early answers are respectively **94.9%, 87.6%, 86.1%,
93.4%**. The quiescence checks only the total of the pieces; the reader also checks
the limit of five per side and the stored colour. Before
checking the opponent's captures and reading, one can exactly exclude the
non-stored material/colour, using `stored()` of the open database.
The heuristic result remains the material class, as after NotCovered
or NotStored. This is the next experiment, before introducing caches.

V18_1W with model: 1.087 reads/expansion; index 36.3 ns/exp,
finish 172.2 ns/exp; 25743 checkpoints built, 86.6% of the blocks already
with checkpoint, 119.3 bytes scanned per read (constructions included).
The timers add overhead: residual `database_iniz` and `db_iniz_diag`
must not be added to the natural cost of the read. Hardware counters
are missing: an exact percentage cannot be attributed to DRAM/TLB misses.

V18_0W Release, first repetition: search 1.210 s, final closure
0.495 s, one million expansions; no extraction of the certificate.
The closure is therefore an important share of the full report.

Experiment submitted: **36816**, cpu04, 8 CPUs, 25 minutes, 32 GiB,
`costo_02_copertura.sh`. Table of 2592 booleans per material and colour,
built from `normalized_material` and `stored()` without reading blocks.
Check first the total and the ablation, then the five pieces per side and
this table; only after that the opponent's captures and the lookup. No
evaluation or quiescence result is stored.

The bench uses 20 V roots (corrected filter) and 10 roots of the P ladder,
both guides, full/light report, two million expansions,
ABBA order and one physical core per lane. For each comparison it verifies the outcome
line, all non-timing/non-memory counters and digests of the
files, before considering the times. It adds the byte-for-byte comparison
of the lab2 dumps with the previous binary. The new timers also distinguish
the four phases of the closure. Outcome still to be read.

36816 stopped at the first comparison of the new bench; it is not a fault
of the wrapper. Selftest passed, equal outcomes, but the bench included among
the logical counters `database_indice_byte`, which is an RSS difference
at opening and varies between processes. Fixed the bench to treat it as a
memory measurement and to save all differences before stopping.
No pre-existing test modified; the times of 36816 are not used.
Repetition necessary before judging the experiment.

The full summary of 36815, brought back in `36816/prima.txt`, gives:

| Pieces | reads/exp p32 / model | hit 4096 p32 / model | early answers p32 / model | ns/read index+finish p32 / model |
|---|---:|---:|---:|---:|
| 14 | 2.312 / 1.504 | 6.06% / 8.97% | 83.68% / 82.36% | 151.5 / 170.6 |
| 16 | 1.933 / 1.479 | 17.88% / 44.29% | 85.53% / 78.53% | 135.0 / 136.1 |
| 18 | 1.765 / 1.230 | 14.69% / 14.76% | 83.94% / 85.37% | 131.5 / 154.4 |
| 20 | 1.723 / 1.133 | 15.62% / 33.47% | 86.84% / 89.61% | 90.5 / 102.7 |
| 22 | 1.699 / 1.176 | 9.78% / 23.09% | 91.20% / 89.35% | 86.5 / 111.2 |

They are ratios over the totals per step (eight jobs); the distinct sets
are summed per process, not deduplicated across jobs. The checkpoints already
ready serve 87–94% of the block reads. Release, medians over the cases
with at least 100000 expansions, two repetitions: p32 2.079 / 2.089 µs/exp
total, of which search 1.413 / 1.423 and closure 0.649 / 0.669; model
1.965 / 1.953 total, search 1.533 / 1.507, closure 0.479 / 0.476.
The DB opening is outside these times and counts about 2.1 s/process:
do not attribute it to the cost per expansion of the persistent service.

To separate the invasiveness of the diagnostics, from now on SOLVER_PROFILE without
`DAMA_SOLVER_PROFILO_FOGLIE` uses the normal lookup and does not build
simulated sets/caches. With the variable set it collects the repetitions
and the index/finish subtimers. Speed comparisons always use Release.

**36819**, cpu04 load **0.34 / 1.12 / 1.71** on 8 CPUs: the comparison
passes on all open cases, but stops on the certificates of V14_0B.
The only difference is the digest of the certificate: the format declares
`generatore <sha256 dell'eseguibile>`, which by definition changes between
builds. All other counters are equal. The bench now uses directly
`worker_files.snapshot`, the normalization already used by `raccomandate`:
generator provenance, times and memory, keeping every other byte.
It saves every ABBA block immediately, even if a later case fails.
The pre-existing tests are unchanged. Resumption without recompiling the two
binaries, with `costo_04_banco.sh`; the times of the interrupted attempts are not
used. The dump comparison will be run with the same normalization
as the certificates, keeping every byte of the dump.

Resumption submitted: **36820**, cpu04, 8 CPUs, 20 minutes, 32 GiB. Binaries of
36819 unchanged, only fixes to the bench. Meanwhile local Release
compilation at nice 19, one process, and quick selftest on the candidate
with coverage: **280877 checks, zero failed**. No local timing.
The archive `costo_base.tar` freezes only the sources at the initial commit
`cc3af7d0a78f36997673d903d6bb750b0745ceba`; `costo_00_base.sh` allows
recreating the Release baseline if the binary kept from 36815 is missing.

### Database outcome: 36820, experiment removed

cpu04, load **0.24 / 1.62 / 2.01**, 8 CPUs; **480 identical runs**
with the normalization of `raccomandate`, 120 profiles, ABBA. Median of the
candidate/base ratios over the single jobs (two times per version):

| Guide / report | search | total | min–max total |
|---|---:|---:|---:|
| pieces / full | 0.9930 | 0.9925 | 0.9695–1.0160 |
| pieces / light | 0.9924 | 0.9924 | 0.9699–1.0002 |
| model / full | 0.9964 | 0.9959 | 0.9871–1.0103 |
| model / light | 0.9966 | 0.9964 | 0.9885–1.0306 |

The sums of the total times give barely −0.64% and −0.26% with full
report. Not enough to justify a table added to the instance:
**coverage filter removed**, no change to the DB path kept.

Diagnostics after the filter, two million expansions: on the four
roots V16_0W, V18_1W, P18_0W, P22_0W, reads actually stored
0.112–0.272/exp; hit with 4096 entries **6.4–8.6%** for the pieces guide,
**10.9–19.3%** for the model. The 65536-entry cache rises only to
11–27%; the checkpoints already ready serve 88–92% of the blocks. A small
cache would eliminate few ns/exp before paying for its hash and comparison:
line stopped without implementing a cache. Batching or
prefetching of the leaves not proposed again: few stored reads per evaluation, early exit
of the quiescence and shared limit make speculative work
not very promising. No experiment already discarded in the reader repeated.

### Closure: measurement before the intervention

Non-invasive profile of P18_0W, pieces, full, two million: graph
**231.5 ns/exp**, predecessors **14.7**, greatest fixed point **14.7**,
least fixed points **18.0**: the graph is **83%** of the closure.
Heuristic DB lookups 66.6 ns/exp, extraction/report 4.5. P14_0B with
model, solved, runs no closures and pays 173 ns/exp of extraction.
The previous bench did not request children's certificates; the next one
includes them, like the manager.

Next experiment: reorder the fields of the graph node (40 instead
of 48 bytes on x86-64), a single probe/insertion in the index instead
of a search followed by insertion, reuse the prefix of the BFS queue
as visiting order. The limit counts exactly that prefix; after
the BFS the queue no longer changes. No order, classification, fixed
point, witness or counter changes. The normal growth behaviour
of FlatMap remains unchanged. Script `costo_05_chiusura.sh`, 12 roots,
both guides, full/light with children's certificates, ABBA.

Job submitted for this experiment: **36821**, cpu04 requested, 8 CPUs,
20 minutes, 32 GiB. The DB filter is already removed from the compiled sources.
The result and the final test net remain to be acquired.

### Closure outcome: 36821, intervention kept

Completed: **192 identical runs**, 48 profiles, children's
certificates included. Selftest 280877/280877; **8 jobs with lab2 dumps identical
in every byte** (exact size in `identico.log`). Node/load in the
first line of `36821/job.log`; eight physical cores, ABBA order.

| Guide / report | closure candidate/base, median (min–max) | median total | sum of totals before → after |
|---|---:|---:|---:|
| pieces / full | **0.9277** (0.9071–0.9520), 9 cases | **0.9802** | 39.829 → 39.069 s |
| model / full | **0.9403** (0.9284–0.9763), 9 cases | **0.9861** | 39.925 → 39.356 s |
| pieces / light | final skipped at the budget | 1.0003 | 28.866 → 28.889 s |
| model / light | final skipped at the budget | 1.0007 | 30.136 → 30.173 s |

Every sum uses the mean of the two passes per version; closures under
10 ms do not enter the ratios. The search stays substantially the same
(median ratios 1.0000 and 0.9978 with full). The intervention is kept:
**closure −6–7%, total of the full report −1.4–2%**. No gain is attributed
to the light report: it is in the noise (about +0.1%).

Extraction without changes: a single case per guide above 10 ms,
16.71 → 18.07 ms and 20.07 → 21.43 ms. Absolute difference about 1.4 ms,
insufficient to motivate another intervention; it is not a speedup
of the extractor. The cost of the children's certificates is included in the total.

**How much it matters for the recommended manager:** with `--resoconto leggero`
at the budget neither the reporter, nor the final closure, nor the certificate extraction start,
even when requesting the children's ones. In the full bench the closure absorbs
10.87/39.83 s (27.3%) and 9.69/39.92 s (24.3%) before the change; this
final share disappears in the light pauses. What remains are the closures for stall,
the proofs actually concluded and the last full/final report. Do not
extrapolate the −6–7% to the time of the manager with light pauses.

The per-expansion path does not show another neutral opportunity
large enough to justify an experiment after these data:
children's states and table accesses remain dominant; the attempts on
layout, hash, successor caches and classification batching already
have a negative history or depend on the options. No new code
for these lines was added. The model keeps its own cost
of features and factors; no value is approximated.

36821 detail: initial load **0.94 / 3.77 / 3.48**, below the 8 cores
requested. Median dispersion between the two passes of the same version,
full total time: pieces 0.46% baseline / 0.27% candidate; model
0.40% / 0.32%. The dumps compare exactly **109222 bytes**.

Separating the outcomes of the baseline (mean of the two passes, per guide):

| Guide / outcome | cases | expansions | full total | closure | root extraction | children's certificates | light total |
|---|---:|---:|---:|---:|---:|---:|---:|
| pieces / budget | 9 | 18 M | 38.540 s | 10.869 s | 0 | 1.00 ms | 27.585 s |
| model / budget | 9 | 18 M | 38.572 s | 9.694 s | 0 | 1.02 ms | 28.797 s |
| pieces / NON_PERDE | 2 | 608384 | 1.233 s | 0 | 24.44 ms | 62.60 ms | 1.225 s |
| model / NON_PERDE | 2 | 497115 | 1.306 s | 0 | 27.79 ms | 79.35 ms | 1.292 s |

One further PERDE_INDIZIO ("loses, hint") per guide ends in 47–56 ms without closure.
On the solved ones the light reports still run the normal extraction:
they are not shortcuts for the proofs. With children included, the profile of
P14_0B/model attributes 323.9 ns/exp to the extraction/report section;
this includes writing and self-verification. No check was eliminated.

Final test net submitted: **36822**, cpu04, 24 CPUs, 60 minutes, 96 GiB,
`costo_06_rete.sh`: it uses `gestore3_04_finale.sh` in full, then compares
the dumps again between the baseline and the binary just verified. No
time of the test net will be used as a speed measurement.

## Reproduction

All commands from PowerShell in the authorized root, one job at a time:

```powershell
$env:SOL_FULLDB='1'; $env:SOL_HOST='cpu04'
& 'C:\Program Files\Git\usr\bin\bash.exe' scripts/cluster/sol_job.sh costo 4 20 16 solver/cluster_jobs/costo_01_profilo.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
& 'C:\Program Files\Git\usr\bin\bash.exe' scripts/cluster/sol_job.sh costo 8 20 32 solver/cluster_jobs/costo_05_chiusura.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
& 'C:\Program Files\Git\usr\bin\bash.exe' scripts/cluster/sol_job.sh costo 24 60 96 solver/cluster_jobs/costo_06_rete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

01 rebuilds the archived baseline and overlays on it only the timers and
the features test, without the production optimizations;
it freezes the binaries in `$BUILD/bin`. 05 compares that reference with the current
sources. To repeat the coverage negative, use 02 (8 CPUs, 25 minutes,
32 GiB) after 01: `costo_prepara.py` rebuilds it **only in the scratch**.
03/04 document the resumptions of the bench during this session. The
preparation script was added after the measurements to preserve the
reproducibility of the negative, without leaving the filter in the worker.

The digests of the measured binaries are in `36820/binari.sha256` and
`36821/binari.sha256`; Release baseline **c151484c13e39d61aadab0c32b95e9dce996ee2a9296192598933f3cbe4ad1f7**.
The JSON files keep every counter and the two passes per version; `blocco_*`
also allows recovering an interrupted bench. In comparisons between builds
the normalization of `raccomandate` is used for generator, times and memory;
in the continuations of the test net the normal byte-for-byte identity applies instead.

## Final verification of the kept code: 36822

cpu04, initial load **0.43 / 2.95 / 3.45**, 24 CPUs. Requested script
`manager/bench/cluster/gestore3_04_finale.sh` run in full:
**RETE VERDE**, **REVISIONE VERDE**. Release and ASan+UBSan compilations
without warnings. No leftover process reported by the job.

Solver **18/19**: the only exception is `ablazione_A`, exactly the one
admitted by the driver and already known: **16/20, 13/20, 13/20**, **229/229** solved
in both modes. No test weakened. Passing: `contatori_benchmark`
(options off), the kept references of `raccomandate`, `lab2`,
`continuazione`, `resoconto_leggero`, `tabella_review` and all the others.
The manager passes in the nine modes of the test net and in the tenth with early launch;
all the reproducers have the expected outcome on the initial manager and on the
current one. **ASan+UBSan 5/5**, no reports.

Selftest **280877 checks, zero failures**, also under sanitizer.
In the sanitizer log: **373 continuations** equal to the job from scratch and another
**161** in the light reports test. The separate comparison on the final
binary verifies **8 jobs / 109222 bytes** of lab2 dump identical to the
baseline, besides the normal files normalized only for provenance.

SHA-256 of the final solver:
`5cc1181d5caf685dfc7f26cf9233d33f9ea42387fde3508bc76c93c2a24f9cad`.
No change to `egdb/` or to its production read path;
the EGDB counters are enabled only in the diagnostic build of the solver.

Additional check started with `costo_07_certificati.sh`: trusted verification
of the certificates of V14_0B and P14_0B, both guides, children included;
syntax check of the rebuild in the scratch of the DB negative.

**Outcome 36825:** cpu04, load **0.62 / 1.38 / 2.58**, 4 CPUs. Four
jobs solved (V14_0B and P14_0B, pieces and model), **eight certificates all
VALIDO**, roots and children. Baseline/negative rebuilds in the scratch
both accepted by g++ 13.3 with `-Wall -Wextra`, without warnings; all the
new Python scripts pass the syntax check. No timing used.
To repeat it, same wrapper/folders, 4 CPUs, 8 minutes, 16 GiB and script
`solver/cluster_jobs/costo_07_certificati.sh`, after 06.

The sanitizer continuations also exercise **24 pauses in the closure**,
**65 with PEND**, the graph still alive after the release of the stack and three
pauses in closure during growth. Certificates accepted by the checker:
216 in the continuation test and 196 in the light reports test.

## Residual limits and handover

- Times on cpu04, eight processes and a budget of two million per case; no
  promise about hundred-million jobs, about saturation of 28 cores or
  about the overall time of a parallel manager.
- The gain concerns above all the full reports at the budget. With
  light pauses it does not improve the search; the extractor remains unchanged.
- The profile separates index, finish and checkpoint construction, not the
  hardware DRAM/TLB misses from the decoding. The full diagnostics are
  invasive and serve for attribution and frequencies, not for measuring speedups.
- The check in the lab2 dump remains partial; the new selftest verifies
  all the features independently. No value defect
  of the second iteration found.

Changes left uncommitted only in `solver/` and in this document;
no change to the other modules. No work process left
running. No download, installation, commit or branch operation.
