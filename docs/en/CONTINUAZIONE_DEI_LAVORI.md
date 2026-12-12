> English translation of docs/CONTINUAZIONE_DEI_LAVORI.md as of commit c3577c1. The Italian original is the authoritative text.

# Continuing jobs instead of restarting them

Ledger of 14 November 2026. Code changed: `solver/` (suspension and
continuation in the `servizio`, table sized on a given budget, new
test) and `manager/` (chains of attempts in the `pn` policy, suspended sessions
kept and abandoned according to memory, new test, measurement tools).
No changes to `core/`, `egdb/`, `egdb_raw/`, `verify/`: on the cluster they are
compiled from commit `9e41bec` (archive `manager/bench/cluster/continua_base.tar`).
Measurements only on the cluster, with `scripts/cluster/sol_job.sh`, label
`continua`, one job at a time.

## In brief

- **Suspend and continue** (§2): a `servizio` job that exhausts its
  budget stops at the exact point of the budget check, spawns with `fork()`
  a process that writes the files of the attempt (identical to those of the job from
  scratch with that budget) and stays suspended with all its state intact; continued
  up to B′, it is **expansion by expansion the job from scratch with B′**. Hence the
  ledger describes the job as executed from scratch, a lost session only means
  re-executing it, and determinism and repeatability remain (§5.3).
- **The dependencies on the budget** (§3): the table (and its huge pages) followed
  the budget; now it follows a table budget N given with `--espansioni-tabella`.
  The extraction budget is recomputed on continuation. Nothing else in the
  search reads the budget.
- **Chains** (§4): N is fixed for a chain of attempts on the same node
  (`crea --continuazione si --catena H`: N = H × the first budget, at most
  `budget_max`); within the chain the next attempt is the same job with
  more budget (same lemmas, same N) and continues the session; beyond N a new
  chain begins. `esegui --sessioni S` keeps the sessions, under `--memoria-gb`.
- **Tests** (§6): 645 attempts and 273 continuations of 484 chains (abstract
  graphs, positions without database, the 2–8 in ablation, the 168 real jobs
  of the candidates with the 2–10), all **identical file by file** to the job from
  scratch (job 36652); pauses inside a closure, with
  pending conditional results, at the bottom of deep recursions. Manager: same
  jobs and same root certificate with and without sessions, with abandonments
  by number, by memory and random, sessions that die or reply badly,
  kills of the manager and of the workers; whole suite in seven modes OK
  (job 36649). `contatori_benchmark` identical; `ablazione_A` within the admitted counts.
- **Measurements** (§7, mini-pilot, 2–10, 28 slots, settings of
  GESTORE_PER_IL_PILOTA §10): the **redone** work on l2 in 15 minutes drops
  from 46% of the expansions done to 24% (H = 2), 15% (H = 4), 6% (H = 0); the
  **useful** expansions (done minus redone) rise from 5.8 to 7.1 / 7.6 / 7.3
  billion (+22% / +31% / +25%). x1 closes in 13 s instead of 28 (H = 4, half
  the CPU), the other goals as before. The price: expansions slower
  by 15–30% per CPU (tables larger than needed at the start of the chain,
  `fork` and copy-on-write) and memory: on l2 up to 224 suspended sessions,
  133 GiB (mean 118 sessions, 70 GiB) with H = 4. l2 does not close in 15
  minutes in any configuration.
- **Recommended for the pilot** (§9): `--continuazione si --catena 4`,
  `esegui --sessioni 400 --memoria-gb 180` in a 190 GB job.

## 1. The problem

With the `pn` policy (docs/GESTORE_PER_IL_PILOTA.md) a node receives longer and
longer attempts, with the budget doubling, until it is decided or reaches
`budget_max`. Every attempt that ends `IGNOTO` ("unknown") throws away everything the
worker has built (table, archive of witnesses, conditional
results) and the next attempt redoes it from zero. With doubling the
sum of the failed attempts is worth about as much as the last one: about half the work
on a node that requires several attempts is redone work. It is request 1 of
GESTORE_PER_IL_PILOTA §12.

Two properties cannot be lost:

- **determinism and repeatability**: the outcome of the manager depends neither on timing
  nor on interruptions, and a manager that restarts must be able to reproduce every
  result of a job from the ledger alone;
- **correctness never passes through the worker**: only a certificate
  accepted by the verifier counts, and nothing must make it easier to produce something
  wrong.

## 2. The idea: suspend and continue

When a job exhausts its budget, the worker process **does not end**:
it stops at the exact point where the search checks the budget, with all its
state in memory as it is (table, archive, conditional results, the
path and the recursion itself on the stack). Later the manager can tell it
"continue up to budget B′" or "abandon".

The key point is a fact about the search: **nothing in the search depends on the
budget, except the moment of stopping**. Then a job suspended at B and
continued up to B′ does exactly, expansion by expansion, what
a job started from scratch with budget B′ would do: up to B the two searches are
the same (same deterministic program, same data), at B one stops and
restarts without changing anything, the other goes on. Hence:

- **the continuation gives the same files** (certificate, children, numbers,
  counters) as the job from scratch with B′;
- the **ledger** can describe the continued job as if it had been
  executed from scratch with the final budget; after a crash the suspended sessions
  are lost, and the manager that restarts executes the job from scratch and gets the
  same result, byte for byte.

### 2.1 What must happen when the budget runs out

An attempt that runs out of budget must still produce its files, because
the manager uses them at once (numbers per child of `figli.txt`, certificates of the
children already solved, any solution found by the final closure). A
normal job, at that point, exits all the activations (3.8), runs the
final closure (4.3.3), extracts the certificates of the children: all this **modifies**
the table and the archive. If the session itself did it, the continuation would no
longer be the job from scratch.

Solution: at the stopping point the session does `fork()`. The child (the
*reporter*) is an exact copy of the session at that point: it raises
the interruption like any job, runs the final closure, the extraction,
writes the files and exits. Its files are **identical to those of the job executed
from scratch with budget B**, because the reporter is that job at the point where it
stops. The session waits for the reporter and stays suspended with its state intact
(the pages written by the reporter are its own copies, *copy-on-write*). So:

- the result of every attempt is the usual one (the manager sees no
  differences in the files, not even in the suspended attempt);
- the session continues from a state that no final phase has touched.

Alternatives discarded: suspending *after* exiting the activations (the
continuation would start from a state different from the job from scratch, with the numbers
already rewritten: equivalence lost); having the manager write the "continuation"
as a new job with a warm table loaded from file (see §8: a
different job, with an equivalence to be proved separately).

### 2.2 Where the search stops

The only stopping point is the search budget check,
`Session::budget_expansion` (search.cpp), called before every expansion:
in `MID` (3.7) and in the forced expansions of the closure (4.3.2, closure.cpp).
There the previous code raised `Interrupt{"budget_espansioni"}`; now it asks
a `Suspender` object, if there is one, to pause. The pause is a function
call that **returns without having changed anything in the search**: it changes only
the limit (`exp_limit_`, and with it the extraction budget), the clock
(`t_start` advances by the time spent in pause, so the times in
`statistiche.txt` remain those of the job) and, outside the session, the
output folder and the command line written in `configurazione.txt`. Afterwards,
the search proceeds with the instruction following the check, as if the
budget had been larger from the start. Whether the pause falls inside a
closure, with pending conditional results or at the bottom of a deep
recursion makes no difference: the stack and the memory remain the same (the test
counts it, §6).

In the reporter the same call answers "no pause" and the search raises
the interruption as always.

## 3. The dependencies on the budget, one by one

Searched with `grep` for `max_espansioni`, `exp_limit_`, `ex_limit_`,
`max_secondi`, `t_start` in `solver/src` and checked by the test (§6). Each
entry: what read the budget and how the dependency was removed.

| Where | What depended on the budget | How now |
|---|---|---|
| `main.cpp`, `make_config` | size of the table with `--mib-tabella-max` (24 bytes per expansion of the budget) | new option `--espansioni-tabella N`: the table follows N (the budget of the **chain**, §4) instead of `--max-espansioni`. A continuation request must have the same N, and hence the same table |
| `search.cpp`, constructor | huge pages from the start if the budget is ≥ 4·10^6 | same rule on N. Huge pages do not change the results (only the speed): it was not needed for equivalence, it is needed so that the choice follows the true size of the table |
| `search.cpp`, `set_limits` | budget of the extraction and of the final closure = max(10^4, B/10) | recomputed when the session continues: the reporter of attempt B′ has the extraction budget of B′, like the job from scratch |
| `search.cpp`, `budget_expansion` | the stopping point | the pause point (§2.2) |
| `search.cpp`, `check_time` | limits in seconds (`max_secondi`, `max_secondi_totali`, extraction) from the start of the job | `t_start` advances by the time in pause. The manager does not use limits in seconds (C7): with a limit in seconds no job is reproducible anyway |
| `output.cpp`, `run_job` | `tempo_totale`, CPU of the job | `tempo_totale` from the shifted `t_start`; the reporter's CPU starts from the session's CPU at the `fork` (`set_cpu_base`), otherwise the child's `getrusage` would restart from zero. They are time fields, excluded from every comparison |
| `output.cpp`, `config_text` | lines `max_espansioni`, `max_espansioni_estrazione` | written from the updated configuration: identical to the job from scratch |
| `run_job`, check of `memoria_dichiarata` | size of the table | depends on N, fixed in the chain |
| `servizio`, table *pool* | the lent table is **shared** memory: the reporter would write it in the session | a `sessione` request never takes a table from the pool (private memory) |
| manager, `memoria_lavoro` | estimate T(B) of the table | estimate on N |

Other things read by the search and independent of the budget: `guardia`,
`espansioni_forzate`, `mib_archivio` (limit of the archive, `archivio_pieno`),
`max_pendenti`, `max_nodi_chiusura`, `chiusura_periodica` (counts the
expansions done, not the budget). The database reader has no state that
changes the values; its caches depend only on the sequence of reads, which
is the same.

## 4. The table: why chains

The table today follows the budget (24 bytes per expansion): it is the choice that makes
the worker fast (LAVORATORE_PER_LAVORO §3). A continued job must
have the table of the job from scratch, which is known only if the final budget is
known at the start. The possibilities evaluated:

- **table for the maximum budget of all attempts** (`budget_max`): a
  first attempt of 10^6 with a table of 3.2·10^7 touches almost all
  pages anyway (2·10^6 insertions into 188 000 pages of 4 KiB, or all the huge
  pages), that is it zeroes 736 MiB instead of 32, and searches more slowly (less
  cache); and a session suspended at 10^6 holds 0.75 GB. It is paid on every node,
  including the many that are decided at the first attempt;
- **resizing the table at continuation**: impossible without touching
  the search, because the activations on the stack hold pointers to their entries
  (`TTEntry`); and a different table gives a different job as soon as there are
  replacements, that is almost always in the jobs that use the whole budget
  (0.1–1.2 replacements per expansion with 24–100 bytes per expansion,
  LAVORATORE §3.2);
- **chains of factor H** (chosen): the first attempt of a chain, with budget
  b, has the table for N = H·b (at most `budget_max`); the subsequent attempts
  on the same node, as long as the budget fits in N, are **the same job with more
  budget** and continue the session; beyond N a new chain begins (job
  from scratch, table for H times its budget). With H = 4 and doubling: chains
  b, 2b, 4b then 8b, 16b, 32b. The redone work drops from about half to about
  one eighth (for a node that reaches 32b: 4b redone out of 36b done, against 31b
  out of 63b today), and the table of an attempt is at most H times today's.
  H = 0 means N = `budget_max` (a single chain up to the maximum).

The table budget N is part of the definition of the job: it is in the
`LAVORO` line and in the `id`, and the worker receives it (`--espansioni-tabella`).

The lemmas: with the `pn` policy attempt t+1 received as lemmas the
certificates of the children of the previous attempts (C18). Within a chain the
job must stay the same, so the lemmas stay those of the first job
of the chain; nothing is lost, because those certificates come from the archive
of the chain itself, which the continuation (or the job from scratch with the larger
budget) has anyway. A new chain receives the lemmas as before.

## 5. The protocol and the manager

### 5.1 The worker (`dama_solver servizio`)

New requests (fields separated by TAB, beside `lavoro` and `classifica`):

```
sessione <tag> <stdout> <stderr> <opzioni di risolvi>         come lavoro, ma si sospende alla fine del budget
continua <tag> <tag della sessione> <stdout> <stderr> <opzioni>  la sessione prosegue con queste opzioni
abbandona <tag della sessione>                                  la sessione sospesa si uccide
```

New replies:

```
sospeso <tag> <codice> <utente s> <sistema s> <RSS max KiB> <s> <fault minori> <maggiori> <fork s>
        <memoria KiB> <espansioni> <lunghezza del cammino> <in chiusura 0|1> <pendenti>
rifiutato <tag> <motivo>      la continuazione non è avvenuta: il chiamante esegue il lavoro da capo
chiusa <tag> <codice>         una sessione sospesa è finita (abbandonata, morta)
```

`sospeso` means: the attempt has finished, its files are complete (written
by the reporter, exit code of the reporter), the session remains with the name
`<tag>`. The memory is `Pss_Anon` of `/proc/self/smaps_rollup` measured at the
pause (cost: one read of the file).

Checks before continuing (in the session): the new options must give the
same `configurazione.txt` as the session except for date, command line and budget
lines (hence same root, goal, mode, lemmas with the same
digest, same table, same search options), and a budget greater than
the one already spent. Otherwise `rifiutato` and the session exits. A line from the
session outside the protocol: the service kills it (`rifiutato <tag> protocollo`
if it was about to continue). The channel is one `socketpair` per session; a
session dies with the service (`PR_SET_PDEATHSIG`), the reporter with the
session; at end of input the service kills the suspended sessions.

### 5.2 The manager (`pn` policy)

- `crea --continuazione si [--catena H]` (CONFIG version 3). The policy
  decides node, budget and splits as before (GESTORE_PER_IL_PILOTA §2); only
  how the job is written changes: if the last attempt on the node (same mode)
  ended `IGNOTO` and the new budget fits in its N, the new job has the
  same lemmas and the same N and names the job it continues (fields 7 and 8 of the
  `LAVORO` line: `<N> <prec>`); otherwise a chain begins. The decision
  depends only on the logical state (the ledger), never on the live sessions.
- `esegui --esecutore servizio --sessioni S`: a job with budget < N runs as a
  `sessione`. When it ends suspended, the manager records the outcome as always and
  keeps the session if a job can continue it. When it launches a job with
  `prec` and the session of `prec` is alive, it sends `continua`; otherwise (lost,
  abandoned, rejected) the same job from scratch. None of this enters the
  ledger.
- **Which sessions to keep.** Those that no job will continue are abandoned at once:
  the next job of the node is already decided and does not continue it; the
  node is decided, split, exhausted or blocked; the policy's rule
  on the consumed node leads to a split or to a budget beyond N. Then at most S
  sessions, and with `--memoria-gb G` the memory of the running jobs (model
  M(B) of LAVORATORE §6, with the table of N), of the verifications (0.4 GB) and of the
  sessions (measured) stays below G: if a job does not fit, the least promising
  sessions are abandoned before waiting (never the one the job is about to
  continue). "Least promising": first the useless ones, then those whose node
  comes later in the order in which the policy's descent would choose the
  leaves (`politica.ordine_foglie`), on ties the largest.
- An abandonment changes nothing in the result: the job that would have continued
  the session runs from scratch and gives the same files.

### 5.3 Why determinism and repeatability remain

1. Every `LAVORO` line describes a complete job (node, goal, mode,
   budget, lemmas, N): its result is a deterministic function of these,
   with the worker deterministic with budget in expansions (3.11).
2. Executing that job from scratch, or as a continuation of a suspended session
   of the previous job of the chain, gives the same files (§2, tested
   in §6). The same holds for the suspended attempt: its files are those
   of the job from scratch with its budget.
3. Hence the set of results, and with it the manager's logical machine
   (GESTORE_PER_IL_PILOTA §4: jobs decided, facts, root certificate),
   does not depend on which sessions exist, on timing, on abandonments nor on
   crashes. After a crash the sessions are lost; the manager that restarts
   executes from scratch the jobs not yet finished, with the same result. The
   ledger suffices to reproduce every result.
4. Correctness: no data from the session enters a certificate without
   passing through the verifier; the continuation produces the same certificates
   as the job from scratch, checked as always. A session that replies badly
   is treated as a worker that errs (invalid files: `ERRORE`, as
   before), or killed and replaced by the job from scratch.

## 6. Tests

### 6.1 Worker: continuing is like restarting (CTest `continuazione`)

`solver/tests/test_continuazione.py`. For every **chain** (job J, budgets
B1 < B2 < … < Bk chosen at random, table budget N ≥ Bk): request
`sessione` with B1; at the pause the folder of the attempt must be identical,
file by file, to that of a job from scratch with B1 (same N); then `continua`
with B2, and again the comparison with the job from scratch with B2; and so on. A
chain that ends before the budget must give the job from scratch with that
budget. Comparison: every file of the folder (certificate, certificates of the
children, `figli.txt`, `esito.txt`, `indizio.txt`), `statistiche.txt` without times
and memory, `configurazione.txt` without date and command line. Every certificate
goes to `dama_verify cert`. Sets:

- random cyclic abstract graphs (13–200 nodes, `ref/generatore.py`), tiny
  budgets, tables of 8–4096 entries (continuous replacements), guard 1–10 with
  0–64 forced expansions (pauses inside the closure), deferred evaluation,
  random INIZ, TCA off, ε = 1/4, both modes;
- real positions without database (`benchmark_posizioni.txt`,
  `benchmark_realistico_3.txt`), reference options, recommended, small
  table, guard 1 with 64 forced expansions;
- with `DAMA_EGDB_DIR` the positions of the 2–8 database in ablation;
- with `DAMA_CONTINUA_ELENCO` and `DAMA_CONTINUA_DB`: the 84 positions of the candidates
  of the mini-pilot (`manager/bench/candidati.txt`), both goals, with
  the recommended options and the 2–10 database (on the cluster).

Coverage counted from the `sospeso` lines (and required by the test): pauses inside a
closure, with pending conditional results, at depth ≥ 10, chains solved
after a continuation, chains never solved. Then the protocol: incompatible
continuations rejected (other mode, other N, other option, budget not
greater), non-existent session, `abbandona`, session that dies while suspended and
that replies outside the protocol (`DAMA_SOLVER_GUASTO_SESSIONE`), end of the
service with suspended sessions (no process remains), `lavoro` unchanged.

### 6.2 Manager (`manager/tests/test_continuazione.py` and the suite in a seventh mode)

On abstract graphs and on a real position whose nodes require several attempts,
with `--continuazione si`, against the execution with one process per job (no
session): **same jobs decided and same root certificate** with
active sessions (and real continuations, counted from the trace), with
`--sessioni 0`, `--sessioni 1` (abandonments by number), tiny `--memoria-gb`
(abandonments by memory), random abandonments (`DAMA_GESTORE_PROVA_ABBANDONI`),
sessions that die while suspended or reply outside the protocol, a single
process; then random kills of the manager and of the children of the service (jobs and
suspended sessions), no process left; every `LAVORO` with a predecessor is
the predecessor with more budget; `--continuazione no` and `--catena 2` give
the oracle's outcome. In addition the whole suite (`grafi`, `reali`, `invarianti`,
`interruzioni`) runs with `DAMA_GESTORE_CREA="--politica pn --finestra 4
--continuazione si"` and `DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20"`:
among other things up to 100 executions with armed crash points and up to 100 kills of the manager
with live sessions, always the same root certificate.

### 6.3 Outcomes on the cluster

| Test | Job | Outcome |
|---|---|---|
| manager suite in seven modes (the six of GESTORE_PER_IL_PILOTA §11 plus `--continuazione si` / `--esecutore servizio --sessioni 20`), with `test_continuazione.py` | 36642 | 6/7 modes OK at the first round; `test_continuazione.py` failed because of a defect of the test (scenario on a graph that closes at the first attempt: no chain to test), corrected and passed again locally and in 36649 |
| solver suite | 36642 | not valid: the build tree did not contain `ref/` and `corpus/` (Python modules of the tests); repeated in 36649. `contatori_benchmark` (14/14 identical), `lavoratore`, `selftest` passed; `ablazione_A` with the admitted counts (16/20, 13/20, 13/20, 229/229) |
| solver suite with the final code (`ctest -j6`, 15 tests) | 36649 | 13/15: `ablazione_A` with the admitted counts (16/20, 13/20, 13/20, 229/229); `continuazione` with 366 attempts and 130 continuations identical to the job from scratch, 110 certificates `VALIDO` ("valid"), 33 pauses inside a closure, 38 with pending results, but the 168 jobs of the list rejected by the worker (usage error: the test read as FEN the position name in `candidati.txt`); corrected and repeated in 36651–36652. `contatori_benchmark` 14/14 identical, `lavoratore` OK |
| manager suite in seven modes, including `test_continuazione.py` | 36649 | 7/7 OK |
| CTest `continuazione` with the list of candidates and the 2–10 (all sets) | 36651, 36652 | OK: 484 chains (240 on the graphs, 64 on positions without database, 12 with the 2–8 in ablation, 168 real jobs of the candidates with the 2–10), **645 attempts and 273 continuations identical to the job from scratch**, 404 pauses (33 inside a closure, 43 with pending results, 205 at depth ≥ 10), 28 chains solved after a continuation, 128 never solved, 215 certificates `VALIDO`, protocol and faults OK (36651 without `-V`, 36652 the same with the counts) |

## 7. Measurements

Job 36644 (current manager and chains of factor 4 and 0) and 36649 (factor 2), same
node cpu05, only our processes (load up to 28–29 during l2), database
2–10, 28 slots, `--esecutore servizio --istantanea 20000 --memoria-gb 180`,
`pn` policy with window 168 and `budget_max` 32·B0, worker with
`--mib-tabella-max 4096` and the recommended options (GESTORE_PER_IL_PILOTA §10,
LAVORATORE_PER_LAVORO §9). "attuale" (current) is the previous manager and worker (the
new worker without sessions does the same things); "Hk" is `--continuazione si
--catena k` with `--sessioni 400`. Same worker source in all
runs; the binary of 36649 was recompiled (cascadelake, lto, pgo: sha256
`cb6808f2…` instead of `db12a161…`, the pgo training is not reproducible
byte for byte), so H2 has an extra uncertainty on speed.

Definitions. *Expansions done*: those actually executed; a continued job
counts only its budget minus that of the attempt it continued. *Redone*:
for every job executed from scratch after an `IGNOTO` attempt on the same node and
mode, the expansions of that attempt (at most its own): it is the repeated work.
For the current manager it is the right measure of the "60–80% in `IGNOTO`
jobs" share: that share also counts the work of the last unsolved attempt,
which is not repeated. *Useful*: done minus redone.

### 7.1 The goals that close

| Goal | Manager | Time (s) | Jobs | Expansions done | Redone | Continued | Sessions, maximum (n / GiB) | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| x1 | attuale | 28 | 73 | 82.0 M | 38.7 M (47%) | 0 | — | 7 |
| x1 | H2 | 19 | 63 | 46.5 M | 9.4 M (20%) | 11 | 9 / 1.0 | 7 |
| x1 | **H4** | **13** | 63 | **33.9 M** | **0** | 16 | 10 / 1.6 | 8 |
| x1 | H0 | 15 | 63 | 34.9 M | 0 | 16 | 11 / 8.7 | 17 |
| l1 | attuale | 10 | 49 | 24.9 M | 7.0 M (28%) | 0 | — | 4 |
| l1 | H2 | 8 | 49 | 18.1 M | 0 | 7 | 4 / 0.6 | 5 |
| l1 | H4 | 12 | 50 | 19.3 M | 0 | 8 | 4 / 0.9 | 7 |
| l1 | H0 | 13 | 51 | 19.7 M | 0 | 9 | 7 / 6.1 | 11 |
| l3 | attuale / H2 / H4 / H0 | 5 / 5 / 5 / 6 | 53 / 60 / 51 / 50 | 12.4 / 18.9 / 10.9 / 10.3 M | 0 | 0 | ≤ 4 / 0.5 | 3 / 5 / 6 / 13 |
| x2 | attuale / H2 / H4 / H0 | 6 / 6 / 6 / 7 | 47 / 49 / 49 / 47 | 25.4 / 27.3 / 25.5 / 26.6 M | 0 | 0–1 | ≤ 11 / 7.8 | 3 / 5 / 7 / 16 |
| s1, s2, m1–m4 | all | 2–3 | 7–32 | equal or almost (m1: 2.4 → 2.0–2.2 M) | ≤ 0.4 M | 0–6 | ≤ 12 / 1.6 | 1–2 |

Every root certificate `VALIDO` in a folder with only the closure,
pruning and restart without alarms, in all configurations. The root
certificates change with the chains (the jobs are different: different table,
different lemmas) but remain of the same order of magnitude (x1: 8.4 → 7.4 MB).

### 7.2 The hard goal: l2, 15 minutes

| Manager | Jobs finished | Expansions done | Redone | Useful | Free slots | Expansions per CPU s | Sessions: maximum, mean (n / GiB) | Abandonments | PSS peak (GiB) |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| attuale | 1 969 | 10.69 G | 4.89 G (46%) | 5.80 G | 13% | 498 000 | — | — | 41 |
| H2 | 2 159 | 9.36 G | 2.29 G (24%) | 7.07 G (+22%) | 9% | 424 000 | 145 / 72; 77 / 32 | 126 at end of run | 107 |
| **H4** | 2 519 | 8.95 G | **1.34 G (15%)** | **7.61 G (+31%)** | 8% | 397 000 | 224 / 133; 118 / 70 | 52 for memory, 162 at end of run | 166 |
| H0 | 2 578 | 7.71 G | 0.46 G (6%) | 7.25 G (+25%) | 9% | 347 000 | 195 / 156; 118 / 98 | 286 for memory, 134 at end of run | 163 |

With H4, 1 152 jobs out of 2 519 continued a session; 1 883 attempts
ended suspended, 1 382 sessions kept (the others immediately useless: the next
job of the node was a split or beyond N). No session lost.

Reading:

- **Redone work drops as foreseen** (§4): from 46% to 15% with H = 4 and to
  6% with H = 0; the part that remains with H = 2 and 4 is the first attempt of every
  new chain, plus the sessions abandoned for memory.
- **But every expansion costs more**: 15% (H2), 20% (H4), 30% (H0)
  fewer expansions per CPU second, and the workers' system time
  doubles (1 432 → 2 826 s with H4). The causes: (a) the table of an attempt is
  sized for the end of the chain, up to H times today's, and a
  larger table is slower per expansion (more zeroing, less cache:
  LAVORATORE §3.3, ×1.3–1.9 between 4 and 16 times the size); (b) every pause
  costs a `fork` and the pages copied on write by the reporter, and after the pause
  the session finds its pages protected (one fault per page at the first
  write). With H = 0 (a) dominates: every job has a table of 736 MiB.
- **The balance is positive in useful work** (+22–31% on l2, half the CPU on
  x1), not in raw expansions. H = 4 is the best compromise measured;
  H = 2 costs less memory (peak 107 GiB against 166) and leaves more redone
  work.
- **Memory.** A suspended session holds on average 0.6 GiB with H4 (the touched
  table, the archive), 0.8 with H0. With `--memoria-gb 180` the manager kept
  up to 224 sessions (133 GiB) and abandoned 52 to make room for jobs;
  the PSS peak of the manager's tree (workers, sessions, verifications)
  reached 166 GiB out of 190. Without `--memoria-gb` the node would go into crisis.
- **l2 does not close** in 15 minutes with any configuration: the gain there
  is measured as useful work, not as closing time.
- One run per configuration: differences of a few seconds on the small
  goals are in the noise; those of x1 (28 → 13 s) and of l2 are not.

## 9. Recommended settings for the pilot

| What | Value | Why |
|---|---|---|
| continuation | `crea --continuazione si --catena 4` | §7: redone work from 46% to 15%, +31% useful work on l2, x1 in half the time; with 4 the table of an attempt is at most 4 times today's |
| sessions | `esegui --sessioni 400` | on l2 the measured maximum is 224; the real limit is memory |
| memory | `esegui --memoria-gb 180` in a 190 GB job (mandatory with sessions) | sessions hold 0.6 GiB on average; the manager abandons the least promising to let jobs start |
| executor | `--esecutore servizio` | sessions exist only in the service; with `processo` everything runs from scratch, with the same results |
| the rest | as GESTORE_PER_IL_PILOTA §10 and LAVORATORE_PER_LAVORO §9 | unchanged |

With a whole node (4 jobs of 28 slots, 503 GiB) the memory per job remains the
limit: 4 × `--memoria-gb 110` roughly, that is fewer sessions per job; to be measured
in the pilot with `stato` and the trace (`sessioni`, `abbandono`).

## 10. Open problems

- **Slower expansions** by 20% with H = 4 (§7.2). Possible remedies, not
  tried: separating the cost of the larger table from that of the pause
  (a run with `--catena 4` and `--sessioni 0` measures it: same jobs, no
  pause); huge pages for the table only from the first continuation
  (`MADV_COLLAPSE` at the moment of continuation: it does not change the results);
  a rule for N that grows less than factor 4 for the first attempts.
- **Cost of the pause**: every pause pays the `fork` and the final closure of the
  reporter (up to 10% of the budget, as before); the reporter's final closure
  is repeated at every pause of the chain.
- **Memory of the sessions**: measured at the pause (`Pss_Anon`); when a
  session continues, admission counts only the model M(B′) of the job (with the
  table of N), not the already measured memory of the session, which should fit inside M(B′)
  but this is not checked. A better model of the memory of a session
  (touched table ≈ the whole table of N) would allow deciding earlier.
- **Choice of the sessions to abandon**: the policy's leaf order
  is a heuristic; how much work is lost with a different order is not measured.
- **A single run** per configuration on l2; the measurements must be repeated in the
  pilot, also on goals longer than 15 minutes (where long chains and
  sessions weigh more).
- **Lemmas**: within a chain the job does not receive the certificates of the children of the
  previous attempts (they are already in its archive), but not those of other
  jobs that arrived in the meantime either; with `--catena 4` chains are short and
  new chains receive them.
- **Session on disk**: evaluated and not done (§8).

## 11. How to reproduce

From the root of the working copy, with Git Bash, one job at a time:

```sh
git archive --format=tar -o manager/bench/cluster/continua_base.tar 9e41bec core egdb egdb_raw verify docs/REGOLE.md
W="/c/Program Files/Git/usr/bin/bash.exe"
D="manager solver core egdb egdb_raw verify ref corpus scripts docs"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 110 120 manager/bench/cluster/continua_01_test.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 115 190 manager/bench/cluster/continua_02_minipilota.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 90 190 manager/bench/cluster/continua_03_finale.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 40 120 manager/bench/cluster/continua_04_elenco.sh $D
```

`continua_01_test.sh` builds the binaries (`$BUILD/bin/c3-*`) and passes the two
suites; `continua_02_minipilota.sh` the mini-pilot (`CONFS="attuale cont4 cont0"`,
or `cont2`); `continua_03_finale.sh` both things with the final code and `cont2`;
`continua_04_elenco.sh` the `continuazione` test on the candidates with the 2–10. The
tables of §7 come from
`CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py _cluster/continua/<job>/{base,grandi,l2}_*`
(new columns of `bench/analizza.py`: expansions done and redone, sessions over
time, abandonments). Locally (WSL, at most 2 workers):
`solver/tests/test_continuazione.py` with `DAMA_SOLVER_SCALA=0.15
DAMA_SOLVER_PROCESSI=1`, `manager/tests/test_continuazione.py`, and
`manager/tests/run_all.sh` with `DAMA_GESTORE_CREA="--politica pn --finestra 4
--continuazione si" DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20"`.

## 12. What has changed

| File | What |
|---|---|
| `solver/src/search.hpp`, `search.cpp` | `Config::espansioni_tabella`, `table_budget()`; `Suspender`; the pause point in `budget_expansion`; `set_limits`, `continue_budget`, `shift_clock`; huge pages from N |
| `solver/src/closure.cpp` | "inside a closure" counter (diagnostics of the pause only) |
| `solver/src/output.cpp`, `job.hpp` | `JobOptions::suspender`; base CPU of the reporter; `tempo_totale` from the shifted clock; `espansioni_tabella` line |
| `solver/src/main.cpp` | `--espansioni-tabella`; `servizio` requests `sessione`, `continua`, `abbandona`, `SessionSuspender` (reporter, compatibility check, test faults) |
| `solver/tests/test_continuazione.py`, `solver/CMakeLists.txt` | `continuazione` test |
| `manager/gestore/config.py` | CONFIG version 3: `continuazione`, `catena` |
| `manager/gestore/principale.py` | fields 7–8 of `LAVORO` (N, continued job), N in the `id` and in the snapshot, `--espansioni-tabella` to the jobs, memory model with N, options `crea --continuazione --catena`, `esegui --sessioni` |
| `manager/gestore/continuo.py` | chains in the decision of the job; sessions kept, continued, abandoned; admission by memory with the sessions; trace events |
| `manager/gestore/esecutore.py` | `Sessione`, requests `sessione`/`continua`/`abbandona`, relaunch from scratch after a rejection |
| `manager/gestore/politica.py` | `ordine_foglie` (same descent as `seleziona`) |
| `manager/tests/test_continuazione.py`, `run_all.sh` | new test, in the default list |
| `manager/bench/analizza.py`, `confronto.py`, `cluster/continua_0*.sh` | expansions done and redone, sessions; cluster jobs |
| `docs/RISOLUTORE.md` | clarifications L1–L4 at the end of §2, C24–C26 at the end of §11 |
| `solver/README.md`, `manager/README.md` | new sections |

## 8. A session on disk? Evaluation

When a session cannot stay in memory, part of it could be saved
to disk (for example the table entries with a lot of work under them and the archive)
and reloaded by the next attempt. Evaluation:

- **Reproducibility.** The attempt that starts from a warm table is no longer the
  job from scratch: its result is a deterministic function of (job, session
  file), and the session file is in turn a function of the attempt that
  wrote it, that is of its stopping moment. The ledger would have to name the
  file with its digest (like the lemmas, C18) and the file would have to become
  durable before the `LAVORO` line that cites it: tens or hundreds of MB per
  job (the table at 10^7 expansions is 240 MiB, the archive up to 0.5 GB),
  against the ~20 KB of today (GESTORE_PER_IL_PILOTA §5.3). A lost session
  would become an error of the ledger, no longer a simple job to redo.
- **Benefit.** Only the nodes whose session cannot be kept in memory; with
  chains of factor 4 the redone work is already about one eighth in the worst
  case (§4), and the measured memory of the sessions (§7) fits in the limit of the
  node with the number of sessions needed.
- **Correctness.** The table entries are estimates, the archive is untrusted:
  nothing new for the verifier, but an altered file would be a new way
  to make the worker do a different job.

Conclusion: not implemented. The gap it should close (sessions
abandoned for memory) is small in the measurements of §7, and the cost for the
ledger, the disk and the resumption is large.
