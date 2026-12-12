> English translation of docs/OTTIMIZZAZIONE_RISOLUTORE_2.md as of commit c3577c1. The Italian original is the authoritative text.

# Second round of optimization of the solver

Log of 13 November 2026. Measurements exclusively on the cluster, through
`scripts/cluster/sol_job.sh`, label `solver2`, one job at a time. Sources
not committed; no change to the specification. The intermediate numbers are not
a promise of final speed-up.

## Method and reference

Job **36511** froze `solver`, `core`, `egdb_raw`, `egdb`, `verify`,
documents and corpus in `$BUILD/round1-src`, with marker `FROZEN`. The later
measurements compare binaries built from those immutable copies. Compiler
g++ 13.3, Release, one search process at a time, no `perf`.

The reference is **round 1**, not the old `b9b90db`: on the 14 jobs,
5.082.073 expansions, median of three repetitions, 7,614 s of search,
11,580 s of CPU, **667.491 expansions/s**. `contatori_benchmark` passes:
14 jobs identical to the historical reference and 11 certificates accepted.

The A/B comparisons alternate the order and use per-job medians. The time
`tempo_ricerca` excludes the closure: to decide on the algorithmic options
closure, extraction, self-verification, opening and total process time are
also considered. An IGNOTO ("unknown") job is censored, it is not called solved.
The new `benchmark_varianti.py` keeps every run in JSON and verifies
with `dama_verify cert` every certain result measured.

## Experiments already measured

| Job | Experiment | Search on the small benchmark | Decision |
|---|---|---|---|
| 36512 | common index path/archive/PEND; frames in a deque; terminal reminder initialized only when needed | 7,615 → 7,468 s, **×1,020**; CPU ×1,003 | modest contribution; equivalence passed |
| 36514 | direct global cache of about 13 MiB, lists of up to 16 children with keys and hashes | 7,495 → 8,125 s, **×0,922** | off by default (`mib_successori=0`) |
| 36514 | same cache on the 2-million campaign benchmark | round 1 14,539 → 15,371 s, **×0,946** | not adopted |
| 36518 | first egdb adapter with speculative batch of the values only | index 7,489 → 7,794 s, **×0,961** | double geometry eliminated in the next step |
| 36521 | merging of TCA, numbers and selection into one scan; side to move of the parent computed once | 7,803 → 7,536 s, **×1,035** | kept; equivalence passed |
| 36521 | two successor lists resident in the frame, without copy on reuse | 7,557 → 7,674 s, **×0,985**; two against one **×0,988** | off by default (`cache_profondita=0`) |
| 36521 | SSE2 comparison of the 13-byte key against C++ | **×1,012** search, ×1,008 CPU | small difference; optional experiment |
| 36521 | `cascadelake lto` | **×1,007** search, ×0,991 CPU | no clear gain on its own |
| 36521 | `cascadelake lto pgo`, separate training | 7,669 → 7,400 s, **×1,036**; CPU ×1,037 | useful; counters and certificates equivalent |
| 36524 | TT: hot 32-byte records, work apart, same nominal space and same replacement | 7,834 → 8,041 s, **×0,974**; campaign **×0,963** | off by default |
| 36524 | single egdb against batch per node, geometry already prepared | record: 7,367 → 7,780 s, **×0,947**; compact **×0,939** | single reader default, batch optional |
| 36526 | 64-byte alignment of the cells of the common index | 7,589 → 7,489 s, **×1,013**; campaign **×1,004** | kept: capacity, hash and sequence identical |
| 36544 | second list of the frame allocated only with the two-list cache: frame of 224 instead of 288 bytes | 7,098 → 7,094 s, essentially even | kept for memory: two frames per 512-byte libstdc++ block |
| 36544 | `SOLVER_TT_CONTROL`: one conservative occupancy byte per bucket, prefetch and insertion into empty buckets | 7,118 → 7,257 s, **×0,981**; campaign **×0,997** | off; counters identical also with the two-list cache |

The global cache adds a random probe and copies the lists into the frames.
With this already fast generator the cost exceeds the saving. The experiment
remains reproducible with `--mib-successori 16`, without changing the search.
All counters and certificate hashes of step 36514 are identical.

Job 36524 confirms the problem already seen in the first round: saving cache
lines is not enough when instructions and pointers are added to the handles of the
table. The compact variant also keeps the reserved bytes, so capacity
and nominal memory are the same; it only separates the work. It passes all the
counters and certificates but loses on both benchmarks. It remains available with
`SOLVER_TT_COMPATTA=ON` for future comparisons, never as an automatic selection.

No assembly was introduced: the SSE2 twin compares exactly 13 bytes
and ignores the three padding bytes. The selftest compares it with the C++ on 100.000
pairs, also with different padding. The gain of the comparison alone does not prove
an advantage over the best C++ with PGO; the default path stays C++.

## Profile of the reference

Job 36511, section timers, portable g++ 13.3. The timers are invasive;
the durations per section serve to locate the cost, while the speed
ratios come from the binaries without timers. Opening separate from the search.

| Section | ns per expansion | Share of the timed total |
|---|---:|---:|
| states of the children | 536,0 | 21,5% |
| closure | 395,6 | 15,9% |
| MID | 372,7 | 15,0% |
| TT insertion | 173,0 | 7,0% |
| extraction/writing/self-verification | 163,5 | 6,6% |
| numbers and selection | 147,9 | 5,9% |
| hash and prefetch | 119,0 | 4,8% |
| successors | 118,7 | 4,8% |
| exit | 93,4 | 3,8% |
| database | 62,2 | 2,5% |
| classification excluding database | 45,2 | 1,8% |
| archive | 45,1 | 1,8% |
| outcome | 30,0 | 1,2% |
| opening | 183,7 | 7,4% |

5.082.073 expansions; about 2.304 ns/expansion timed without opening,
against 1.498 ns/expansion of `tempo_ricerca` in the binary without timers
(which also excludes the closures). They are different denominators, not two measurements
of the same duration.

## Structures and boundary of the generator

`Instance::ordered_children(key, keys, hashes)` is the only point to replace
when the new `core` entry point arrives. The generic version calls
`successors`, keeps the normative order and computes `key_hash` only once.
For draughts `successors` still sorts the full key; for graphs it keeps
the order written in the file. The future override must return the same hashes:
as long as index and TT policy remain those of the specification, changing the hash is
an algorithmic change.

The common index always compares the whole key. A record contains presence
in the archive, depth on the path and index in PEND; `stato` still applies
path, lemmas, archive, PEND, TT. No pointer to the cells of the map
survives an insertion or a deletion. The views of the archive
exclude the transient entries also from size and iteration. The selftest
checks overlap of the three uses, deletion, regrowth and iteration.

The frames are in a deque: stable references during the recursion,
allocations by blocks instead of one allocation per frame. It is not a single
contiguous arena: depth up to 100.000 requires that growth does not
invalidate the references of the parents. The terminal reminder is initialized
only at the first terminal return, keeping the rule of decision 13.3.

## Database reader

The fast path uses `egdb`, with the twin `--lettore-db raw`. The identity
of the database is reconstructed in the same order as the CRC table of the raw
reader, with the actual sizes of the files already validated by `egdb`: a
second copy of the reader is not opened just to obtain the manifest. The hashes of the
certificates of the benchmark are also a check of this identity.

`flat_max_pieces=0` avoids the private early decoding in every process;
the compressed data remain read-only file mappings shareable through the
kernel cache. Indices, checkpoints and search structures stay private.
The reader is not reopened between the jobs of `lotto`: a new Session per
job, a single Instance/database per process. This is the path intended
for a worker that runs thousands of jobs, instead of thousands of `risolvi`
invocations.

The batch per node prepares pure values for the successors at the first expansion.
The buffer belongs to the frame and remains valid across the recursion.
Geometric steps and ablation are checked before the read; the logical counters
are charged only when `stato` consumes the classification.
TT replacements remain sequential in the original order: no precomputed list
of misses is mistaken for the current state of the table.
A single read every 64 keeps the sampling of the database time.

Batch preparation remains selectable (`--batch-db si`) but is off:
in job 36524 the values read in advance do not compensate for the work prepared
for children that `stato` already finds in the table. The single path avoids all
the preparation when the Instance declares that batching is disabled.
`lettori_database` compares the three paths with the real database;
`lettori_sintetici` uses the generator already present in `egdb_raw/tests` to
also cover UNKNOWN, `.` rows and a colour not stored, which the real
2–8 database does not exercise. The code of the generator stays in `egdb_raw` unchanged.

## Algorithmic option: incremental states

`--stati-incrementali si`, **off by default**. Every frame keeps the
open estimates of the siblings; it rereads the child just visited and all the conditional
proofs at every iteration. Before entering MID it always rereads the
selected child: if it has changed, it updates the state and reselects. The estimates
of the other open children may not see recent transpositions: order, TCA and
thresholds change, so this path does not qualify as pure speed.

The first attempt (36518) passed the certificates but not the negative check
C4: the mutation without lowering no longer produced the required counterexample
in the 600 trials. The test was not touched. The conservative version (36521)
goes back to the literal reconstruction of all states for the rest of the activation
as soon as a descent meets a repetition or creates PEND. Both negative
checks pass, with rejection by `dama_verify` and `ref`.

Revision 36550 tried to keep the estimates also after the cycles: it reread
the conditional proofs and probed the common index to invalidate the open siblings
that had become path, archive or PEND. The default equivalence and the
non-mutated certificates passed, but it still failed the negative check C4 on the 600
trials. Discarded before the measurements: the conservative version was restored,
without modifying or circumventing the test. It is not a proof of an error in the
non-mutated solver, but it does not satisfy the required admission criterion.

36521, medians of three repetitions: b08 certain in 2,117 → 1,985 s overall;
b09 1,054 → 1,028 s. b12–b14 stay IGNOTO; the other gains are small
or absent. Campaign: c01 3,809 → 3,701 s (both IGNOTO), c02 4,067 → 3,972
(IGNOTO), c03 3,988 → 3,905 (IGNOTO), c04 4,378 → 4,373 (IGNOTO), c05 solved
0,546 → 0,540 s. Not enough to recommend it as default behaviour.

Correctness argument: the path of the parent before and after a descent is
identical. Unconditional proofs, certain refutations and terminals are
independent of the path and stay valid during the activation. Proofs with
finite cond are always reread after every exit, so lowering and
truncation are observed before building a new record. An old open
estimate stays positive and finite: it can misguide the search, but it does not
justify a solved result. The chosen child is validated before
MID so as not to enter a node now in archive/PEND. Discharge and rank
checks do not change; hints and conditional results never become
certain records in TT or archive. Guard, closure and budget stay active.

Proposed normative change if adopted: §3.7, line of reconstruction of S;
§3.5 to allow open estimates kept in the frame; §3.6/4.2 to say
that numbers and TCA may use these estimates. No change proposed to the
rules of §4.4–4.7, to the archive or to the checker.

## Algorithmic option: mobility initialization

`--iniz mobilita`, off by default. INIZ returns `(1,bf)` in OR nodes
and `(bf,1)` in AND nodes, with bf at least 1. Draughts uses `count_successors`, graphs
the size of the list already loaded. The random hook of the tests keeps
the precedence foreseen for the INIZ seeds. Reinitializations after a
discard use the same INIZ, as in the specification.

Correctness: all initial values are positive and finite; they are never
solved. No change to PEND, ranks, discharge rules, archive,
leaves or verification. It is the heuristic already proposed in §3.4, made selectable.
The parameter would need to be added to §2.8/9.5, without changing the theorems of §4.

36521, three repetitions: b03 solved 0,114 → 0,066 s overall; b09 1,054 →
0,714 s; b11 0,216 → 0,176 s. b13 goes from IGNOTO to certified NON_PERDE ("does not lose")
in 1,392 s, but b08 goes from NON_PERDE to IGNOTO with the same budget: its smaller
time cannot be called a speed-up. b04 and b05 get worse.
In the campaign c03 goes from IGNOTO to NON_PERDE, certificate verified, in
2,858 s; c05 is solved in 0,356 against 0,546 s (round 1: 0,633 s).
c01, c02 and c04 stay IGNOTO. It is promising for some positions, not a
general choice on the basis of this small set alone.

## Algorithmic option: ageing of the replacement

`--invecchiamento-tt si`, off by default. The sacrifice classes stay
copies, terminals/hints, open. Among the open ones the work divided
by 2 for every epoch elapsed since insertion is compared. An epoch is the power of
two immediately above capacity/32 insertions, at least one insertion.
After 32 epochs the numerical priority is zero even for a saturated work value. Ties
always go to the first entry of the bucket. Ages are not updated on reads.

Four bytes of age per entry are private, allocated only with the option
active and included in `tt_byte` and in the check of the declared memory. The
comparison must therefore be read with this additional declared memory; there
are no more useful entries than in the reference.

Correctness: only the victims among unlocked APERTO entries change. No
conditional result enters TT as solved, the archive is not evicted,
PEND is not touched. All reused data have the same semantics.
An explicit variant of §5.3 and the declaration of the bytes in §5.5/9.4 would be needed.
The selftest forces the expiry of a saturated work value and checks that a locked
entry survives even after many epochs.

36524, two-million campaign, three repetitions: c01 4,002 → 4,225 s,
c02 4,245 → 4,590 s, c03 4,229 → 4,554 s, c04 4,522 → 4,689 s
(always IGNOTO); c05 solved 0,649 → 0,702 s. The early allocation
of the ages costs about 100 MiB for the 1 GiB table and weighs on short
jobs. This benchmark does not fill the table: the 8 MiB case is needed to
evaluate the policy. Both negative checks C3/C4 pass.

## Algorithmic option: scheduled closures

`--chiusura-periodica N`, default 0 (off). First closure after N
expansions; after every ordinary closure the interval doubles and restarts
from the current expansion, forced ones included. The stall guard stays
active. The same STALLO ("stall") exception path empties path and PEND, then
runs the already existing closure. With this option `stalli` also counts
the scheduled stops; `chiusure` keeps its usual meaning.

Correctness: bringing it forward changes the explored graph, not the criterion that
closes it. The frontier is never good or bad. The greatest fixed point
archives only closed sets; refutations follow decreasing ranks;
no path information enters the closure. The emptying uses
the same truncation as the guard and keeps no hypotheses. The growth
of the intervals limits the repetition of the scans without changing those
invariants. Normative proposal: variant of §4.3.1/3.9 and the corresponding parameter
in §2.8/9.5; no change to §4.4–4.7 or to the certificate format.

36524, 14 jobs, three repetitions: N=1000 reduces b01 from 0,060 to 0,047 s,
b04 from 0,326 to 0,242 s, b05 from 0,147 to 0,095 s. b08 is solved in
2,198 against 2,123 s; b12/b13 stay IGNOTO and add closure time;
b14 stays IGNOTO and goes from 2,107 to 3,784 s. N=10000 does not improve the picture.
No general recommendation in favour on the basis of the small benchmark.
Here too C3/C4 pass without modifying the tests.

## Realistic load and reproduction

`tests/benchmark_realistico.txt` fixes two positions in the opening region,
10^8 expansions, ceiling of 60 seconds of search, 2–8 database with ablation at 6,
table 2 GiB or 8 MiB.
The first case puts cache/TLB under pressure; the second the replacement.
Solved cases, overall time, search, closure, expansions/s,
replacements and RSS are reported, without attributing a solution time to the IGNOTO cases.

The reproducible jobs are in `solver/cluster_jobs/`. From the root of the worktree,
in PowerShell:

```powershell
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 4 18 10 solver/cluster_jobs/04_database.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

The copies `$BUILD/*-src` and their binaries separate the steps. Do not rerun
`01_baseline.sh` to update the reference: the marker keeps it frozen.
The local tests are exclusively single-thread compilation with `nice -n 19`
and selftest; no local measurement, no copy of the database in WSL.

## Recovery of the validation and last pure experiment

The full job 36527 had been started before the interruption. The local
wrapper was no longer attached on resumption; job 36544 (`12_resume.sh`)
recovers its results folder, then recompiles the current sources and
reruns the equivalence before the new experiments. No direct access to the
cluster and no concurrent job with the same label.

Two pure changes had been left halfway: the frame with the second list
allocated only with `cache_profondita=2` (224 bytes on the target, two frames
per 512-byte libstdc++ block), and `SOLVER_TT_CONTROL`, one conservative byte per
bucket. The second stays off after the measured regression. The byte avoids reading
entries that are certainly empty and guides the prefetch; state and full key are
always checked. A certainly empty bucket chooses entry zero directly,
exactly like the scan. Insertions and removal of the hints
keep the indication; a bit set can overestimate the occupancy. The
twin `find_reference` reads all four entries. The selftest adds
60.000 operations with resets, locks and removals and compares the two lookups,
with ageing off and on. Current local compilation and selftest:
16.572 checks, zero errors. The comparison on the cluster is in job 36544.

Job 36527 did not finish the suite: the recovered log contains 35
tests completed out of 40, without final JUnit. The exact cause of the interruption
was not recovered and those five tests are not considered passed.
The twelve default tests appear completed, `contatori_benchmark` included;
the seven incremental runs and the seven mobility runs were also completed.
Remaining were `invecchiamento_grafi_casuali`, `invecchiamento_reali` and
`periodica_grafi_casuali`, `periodica_reali`, `periodica_ablazione`.
Job 36551 recompiles the final source and repeats the twelve default tests,
the seven incremental ones and these five: 24 runs, without reducing
samples, quotas, budgets or verifications. The other options have the same logic
already tested; the residual changes concern the frame and the TT experiment that is off.
The actual outcome, incomplete because of write errors, is reported below.

## Database opening and 28 processes on the node

Job 36527, results recovered in `36544/previous-full`: nine warm openings
of the empty `classifica` process, median **0,13984 s raw → 0,11048 s egdb**.
It is not a measurement of the slow file system of the laptop nor of the whole
118 GB database. The batch of 1.000 terminal problems uses a single instance and a
single opening: **3,662 s overall**, with all 1.000 certificates verified
separately. For a worker that handles thousands of problems, `lotto` is the
boundary already available for sharing database and classifier within the process;
every problem has a new Session, without sharing TT or conditional proofs.

The test with 28 processes, each with a nominal 2 GiB table and one million
expansions on the same opening, terminates for all processes and collects them:

| Build | Group time | Aggregate expansions/s | Group peak PSS | Maximum RSS per worker |
|---|---:|---:|---:|---:|
| round 1 | 5,537 s | 5.056.628 | 60,67 GiB | 2,32 GiB |
| pure with PGO | 5,316 s | 5.267.021 | 59,65 GiB | 2,34 GiB |

It is a test of coexistence and memory pressure with identical work,
not a forecast of the throughput of 28 different problems. Compressed data of the
database mapped read-only are shareable by the kernel; the decoded indices and
checkpoints are private. The private peak of the candidate group
is 59,65 GiB: memory is therefore needed for the TTs of all the workers, not only
for the mapping of the database. No daemon or worker process is left
running by the tool `worker_load.py`.

## Final pure comparison and profile after

Job **36551**, on node cpu04, compares the frozen round 1 with the final
source, `cascadelake lto pgo`. Five alternating repetitions on the small benchmark,
three on the campaign; per-job medians and their sum. The campaign stays the
existing two-million one, not to be confused with the one-minute realistic load.

| Set | Round 1 search | Final search | Round 1 → final expansions/s | Search factor | Total CPU round 1 → final |
|---|---:|---:|---:|---:|---:|
| 14 jobs | 7,797 s | 6,879 s | 651.817 → 738.795 | **×1,133** | 11,980 → 10,570 s |
| 5 campaign jobs | 15,249 s | 10,777 s | 495.615 → 701.276 | **×1,415** | 20,380 → 15,280 s |

All non-time counters coincide in both A/Bs. On the small
benchmark the 5.082.073 expansions are identical; the three IGNOTO stay IGNOTO.
The historical check `contatori_benchmark` passes both in the portable build
and in the PGO build: **14/14 jobs, 11/11 certificates verified**, including the
hashes of the certificates and of `figli.txt`. The portable build with the previous frame,
36527, measured ×1,077 search and ×1,068 CPU; the frame change isolated in
36544 is neutral. There is no new final portable A/B measurement in 36551.

Final portable section profile, 36551, compared with 36511; ns per
expansion. The instrumentation is invasive and does not serve for the speed ratio:

| Section | Round 1 | Final |
|---|---:|---:|
| states of the children | 536,0 | 444,3 |
| closure | 395,6 | 401,0 |
| MID | 372,7 | 383,6 |
| TT insertion | 173,0 | 177,4 |
| numbers and selection | 147,9 | 110,1 |
| hash/prefetch | 119,0 | 94,3 |
| successors | 118,7 | 177,5 |
| exit | 93,4 | 108,5 |
| database | 62,2 | 16,1 |
| archive | 45,1 | 42,7 |
| extraction/writing/self-verification | 163,5 | 525,0 |
| opening | 183,7 | 154,6 |

The hash of the successors is now produced in the `ordered_children` interface,
timed with the successors: the variation of that row includes a
shift of attribution. The extraction of 36527 was 163,4 ns/expansion;
36551 precedes the write errors described below, so its anomalous extraction
cost is not attributed to a regression of the kernel.
Children, MID and closure remain the main costs. No
large general factor over round 1 was obtained; the small ratios of the
individual experiments are not multiplied together to estimate one.

## Balance of the algorithmic options

The following are sums of the medians of the overall process time
(`wall`, including opening, closure, extraction and self-verification), over three
alternating repetitions. The external verifiers are excluded from the time, but every
certain result measured was accepted. These jobs precede the final PGO
build; they are not a comparison between a PGO option and round 1.

| Option / job | Set | Solved reference → option | Overall time reference → option |
|---|---|---:|---:|
| incremental / 36521 | 14 jobs | 11 → 11 | 11,840 → 11,728 s |
| incremental / 36521 | campaign | 1 → 1 | 16,787 → 16,491 s |
| mobility / 36521 | 14 jobs | 11 → 11, different set | 11,840 → 7,301 s |
| mobility / 36521 | campaign | 1 → 2 | 16,787 → 12,315 s |
| ageing / 36524 | campaign | 1 → 1 | 17,646 → 18,760 s |
| closure N=1000 / 36524 | 14 jobs | 11 → 11 | 12,230 → 14,476 s |
| closure N=10000 / 36524 | 14 jobs | 11 → 11 | 12,230 → 15,080 s |

These sums include censored jobs: **they are not times to solve
the whole set**. The times of the individual solutions and the changes of coverage
are in the sections of the options above. In particular mobility loses b08 and
gains b13: the lower total does not prove a uniform speed-up.
The historical JSONs do not have the CPU time of the process; the new meter
records it separately with `getrusage`, but it was not possible to run it
after the block. CPU is not derived from the search time alone.

Recommendation: **all four stay off**. Mobility deserves a trial
as a variant of a campaign, given the newly solved c03, but not as default.
Conservative incremental reuse gives small gains on the cases already measured;
the one-minute open case without cycles is needed to evaluate it. Ageing
must be judged with a full table, not with this opening penalty. Periodic
closures improve some small cycles, but the global cost increases here.
Moreover the full validation of the last two options remains to be completed.

## Outcome of the tests and block of the cluster

Job 36551 finishes CTest after 2.596,72 s: 15 tests PASS, two ablation
failures admitted by the brief, **seven runs invalid because of write
errors**. The check `check_ctest.py` correctly fails; this run is not
presented as a passed suite.

| Group in 36551 | Outcome |
|---|---|
| default | selftest, mandatory C1–C5/C3–C4, corpus, differential, robustness, real V, DB classification, both readers, counters: PASS; random: write failed |
| default ablation | only PERDE quotas k=5 below threshold; 229/229, B16/W13 for both m: admitted |
| incremental | mandatory including C3/C4, corpus, differential, robustness, real: PASS; random: write failed |
| incremental ablation | only PERDE quotas k=5; 229/230, m1 B16/W13, m2 B16/W14: admitted |
| ageing | random and real: write failed; the other five were completed in 36527 |
| periodic | random, real, ablation: write failed; the other four were completed in 36527 |

Examples from the log: `grafi_casuali` cannot create
`grafi_casuali_b3evgy33/g02390/j20_certificato.txt.tmp`;
`invecchiamento_reali` cannot create `reali_nyanssaq/finta/j7279_certificato.txt.tmp`.
The subsequent missing summary is a consequence of the interrupted batch.
No accepted wrong certificate or reproducible defect of the
non-mutated search emerged. These errors are, however, not a proof of correctness of the
cases not completed.

After 36551, **two invocations of the wrapper end with code 1 before
printing node and id of the job**, without diagnostics: first with the full folders,
then with `solver` only, to submit the job for diagnosis and cleanup of our
temporaries. No new id is assigned. A space/inode/quota problem is
plausible given the write errors, but **it has not been established**: the job
`15_storage.sh` did not manage to start. That file checks the resolved
path under the `$BUILD` of solver2 only and removes only the leftovers of
`test_tmp` of jobs already finished. No direct ssh, qsub, scp or qdel
were used. As requested, after the failed attempt at correction use of the
cluster is stopped. No local compilation or wrapper process remains active.

**The requested realistic load was not run.** There are no numbers to
report for 10^8 expansions/one minute, nor solution times, nor replacements
with a full table for these options. The two-million campaign benchmark and the
one-million test with 28 workers do not replace them. It is a mandatory part
left incomplete because of the block, together with the seven tests to be repeated.

## Reproducible resumption and limits

When the access/write problem is solved, always use the same
wrapper and label, one job at a time:

```powershell
# Diagnosi/pulizia esclusivamente dei nostri temporanei remoti
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 1 8 2 solver/cluster_jobs/15_storage.sh solver
# Sette esecuzioni non valide del 36551, senza ridurre i test
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 16 115 32 solver/cluster_jobs/16_retest.sh solver core egdb egdb_raw verify ref corpus scripts docs
# Tutte le varianti, tre ripetizioni alternate, certificati verificati
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 1 115 16 solver/cluster_jobs/09_realistic.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

`09_realistic.sh` uses the final binary already built in `$BUILD/release-opt`;
`14_validation.sh` rebuilds it if needed, with separate PGO training
and mechanical checks before the tests. Do not rerun 01 to replace round 1.
The results are under `_cluster/solver2/<id>`; 36527 is recovered under
`36544/previous-full`. `cluster_jobs/summarize.py` reads the JSONs, without launching
the solver. The new meter keeps command, outcome and reason, CPU, wall,
counters, RSS and answers of the checker; the IGNOTO stay censored.

Last local check allowed: build `sol-solver-dev`, one thread with
`nice -n 19`, selftest 16.572 checks and zero errors; no long suite or
local measurement. Changes only in `solver/` and in this document,
not committed. No change to `docs/RISOLUTORE.md`.

Limits: the database measured is 2–8, not the whole 118 GB; the behaviour
of the private checkpoints and the memory of 28 workers with 10 pieces must be measured.
I do not recommend changes of algorithmic defaults before completing the tests and the
realistic load. The next step on the kernel is to integrate the new entry point
of the generator into the `DamaInstance::ordered_children` override only: produce
the same keys, in the same order, and the required hashes; material and
optional classification will be able to feed the already separate hook of the reader.
For a large factor what is then needed is to reduce the re-expansions and the repetition of
cyclic work, with explicit invalidations of the dependencies and verified local
closures, not further touch-ups of the key comparison. This is a
direction to experiment with, not a result obtained.
