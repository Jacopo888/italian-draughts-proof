> English translation of docs/RISERVA_DI_CORE.md as of commit c3577c1. The Italian original is the authoritative text.

# The shared core reserve

18 November 2026. Branch `sol/alternative`, base `8f0f39d`. Work started by Sol
(`docs/ALTERNATIVE_DI_X.md`, sections "Tetto elastico" and "Misura del pool"), taken
over and reviewed here. Cluster label `gestore7`.

## In short

- **What there is.** `dama_gestore esegui --tetto FILE` reads during the run how many workers
  and how much memory it may use; it writes `FILE.domanda` with the acknowledgement and its own demand.
  Only `politica pn` with `sequenza fissa`. It is a physical choice: decided jobs, verdicts and
  certificates do not change (local tests and 37081: same list of jobs and same
  certificate in series and in reserve).
- **Review.** Two real defects, corrected (section 2). Under a cap a manager could
  stop forever when the paused sessions filled the granted memory and there
  was nothing left in flight. Moreover the head of the sequence could wait for memory while
  advance work took the slots. To these are added two minor touch-ups.
- **Measurements.** The first policy (37081) is **worse than the series**: 2 closures out of 3,
  10 095 assigned core-seconds per closure against 3 044, 66% of CPU idle against 44%.
  With the head served first (37084) it closes 3 out of 3 with the same CPU as the series
  (+4–8%). It remains worse, though: +36–82% assigned core-seconds per closure, 59–64% of
  CPU idle against 44%.
- **Why it loses (traces of 37081 and 37084).** The driver grants each target only the cores
  for **decided** work, on average 11–13 out of 28, and leaves the others idle. But in series the
  engine of parallelism is advance work ("anticipo"): it covers 64–76% of the decided jobs before the
  decision, and little of it is thrown away.
- **With the head corrected and the leftovers given to the oldest target (37092)** idle CPU drops
  below the series (37,5–41% against 44%). The reserve still costs, however, +11–14% of
  assigned core-seconds and +17–27% of CPU per closure: the extra advance work is largely
  thrown away (3.3).
- **Recommendation: reserve off** (campaign CONFIG `tetto 0`).

## 1. Design

### 1.1 The cap file (written by whoever drives the node)

```text
TETTO 1
processi 7
memoria_gb 38
```

Exactly three ASCII lines, at most 1024 bytes, regular file. `processi` 1–28,
`memoria_gb` in (0, 160]. The manager rereads it in the physical loop, at most every 0,2 s.
The first must be valid (otherwise exit 2, **before** opening the state: no
`AVVIO` line in the ledger). During the run, a missing or malformed file leaves the last one
read valid. The file prevails over `--processi` and `--memoria-gb`. CONFIG does not change: window,
sequence and search parameters stay those of creation.

### 1.2 The demand file (written by the manager)

`FILE.domanda`, renamed atomically every 0,5 s and immediately after a new cap:

```text
DOMANDA 1
pid 123
istante_ns 123456789
processi 7
memoria_gb 38.0
occupati 6
domanda 10
riservata_gb 24.0
prossima_gb 28.0
```

`processi` and `memoria_gb` are the **applied** cap (the acknowledgement). `occupati` counts
workers, advance jobs and checks in progress. `domanda` counts the decided jobs active or
ready and the checks to do or in progress (not the advance jobs). `riservata_gb` is the memory
that the manager holds (jobs, paused sessions, its own process tree);
`prossima_gb` the estimate after the next useful admission.

### 1.3 What the manager does

- The cap applies to **new** admissions. Workers and checks already started
  finish; no job is killed when the cap goes down.
- With a cap, in each physical step the checks start first, then the **head** of the
  logical sequence if it is ready, then the other decided jobs, and only in the remaining slots
  advance work (without a cap the order stays as before, identical to `8f0f39d`).
- Memory: the manager's model plus its measured process tree; not the cgroup
  measurement, which on the node may include several managers. A cap that goes down does **not**
  by itself throw away the paused sessions. If a **decided** job does not fit: without open chains
  in progress it frees the least promising sessions as it does without a cap; with nothing in
  flight it starts anyway (correction of this review). Advance work always stays within
  the cap.

### 1.4 What whoever drives the node must do

- Check the demand's `pid` against the process it launched.
- Before giving a removed core to another target, wait for the acknowledgement (`processi`
  of the demand equal to the one written) **and** for `occupati` to have gone down: count as
  held the maximum among written cap, applied cap and `occupati`. The same for
  memory with `riservata_gb`.
- Only one pending write per target. The sample may stay still while the
  manager composes or checks the root: the grant remains until the manager answers
  again or exits.

The test driver `manager/bench/gestore7_elastico.py` does all of this; its
allocation (`ripartisci`) gives each target at least 2 cores, then one at a time to the
least served until it covers its `domanda`. The leftovers stay idle (`--avanzo
fermi`, 37081 and 37084) or go to the oldest target still running (`--avanzo
vecchio`, next measurement).

## 2. Review

| | Defect | Reproducer | Correction |
|---|---|---|---|
| 1 | Under a cap the paused sessions are never freed for memory. If they fill the granted memory, the jobs in flight finish (and in turn become sessions), then nothing starts any more: the manager waits forever, unless the driver raises the memory. The campaign's driver (`ripartisci` of `libcampagna/tetto.py`) gives memory proportional to the cores and does not read the demand: it would have hit this. The same for the checks of the certificates. | `test_tetto.py`: `test_niente_in_volo_non_blocca_per_sempre`, `test_verifica_con_niente_in_volo` (failed before, green after) | `continuo.py`, `memoria_libera_per` and `passo_fisico`: for a decided job that does not fit, sessions freed as without a cap (not with open chains and work in flight); with nothing in flight the decided job or the check starts anyway, as without a cap. Sol's live test now sees the head start even with 0,01 GB and the next demand waiting. |
| 2 | The refusal of `--tetto` with `sequenza libera` or with an invalid initial file happened after `avvia()`, that is after writing `AVVIO` in the ledger. | reading of the code | Checks moved into `main`, before opening the state (they also remain in `esegui`). |
| 3 | The driver left idle the cores not requested for decided work (section 3). | traces of 37081 | Phases `V` of the driver (`--fasi`), `manager/bench/cluster/gestore7_avanzo.sh`; test `test_driver_avanzo_al_piu_vecchio`. It is not the behaviour of 37084. |
| 4 | Under a cap the head of the sequence could stay stopped for memory while advance work occupied the slots that became free. Advance work continues sessions already paid for; the head opens a new chain, and the sessions are not freed as long as there is advance work in flight. In 37084 the head waited up to 85 s with no decided job running. | traces of 37084 (`gestore7_testa.py`); `test_testa_libera_sessioni_anche_con_catene`, `test_niente_anticipo_mentre_la_testa_aspetta_memoria` | `continuo.py`: for the head the least promising sessions are freed even with open chains in flight, and as long as the head waits for memory no new advance work starts. Only with `--tetto`. |

Checked and found correct: determinism (the cap changes only `self.processi`,
`self.memoria_gb` and the physical order; no logical decision reads them); reading of the file
(header, number of lines, ranges, `nan`/`inf`, non-ASCII bytes, non-regular
file, vanished file); resumption after SIGKILL under a low cap with service and advance work
(same list and certificate as the run with 2 processes, `VALIDO` ("valid")); memory with a limit that
changes (the new value applies from the next admission; `memoria.py` reads only the
cgroup, which is not used under a cap); CONFIG 1–8 are read as before; without `--tetto`
the physical loop is that of `8f0f39d`. Local comparison with `git archive 8f0f39d manager`
on the position `B:WK14,22:B5,9` without database: CONFIG 1 (waves, 1019 jobs), CONFIG 4
(light report, service, advance work, sessions by cost), CONFIG 8 with 2 processes and with 3
processes with service: CONFIG byte for byte, list of jobs and all certificates
identical.

## 3. Measurements

### 3.1 First policy (37081)

cpu02, 28 cores, 190 GB, empty node, initial load 0,04. Three exits already closed in 37061:
GNB_19_20_033, GNB_19_20_090, SAB_19_20_096 (B0 = 10⁶, R = 2, D = 2, SL). B: one at a
time with 28 workers. E: all together, starting at 7 cores each, then caps from the
demand. Order B1–E1–E2–B2, limit 12 minutes per phase. CPU from `wait4` (manager and
children). "Assigned core-s" = 28 × wall time of the batch: what the batch costs the node.

| Phase | Closures | Wall s | CPU s / closure | Assigned core-s / closure | Idle CPU | Advance work discarded M |
|---|---:|---:|---:|---:|---:|---:|
| B1 | 3/3 | 326 | 1 713 | 3 044 | 43,7% | 382 |
| E1 | 2/3 | 721 | 3 414 | 10 095 | 66,2% | 2 733 |
| E2 | 2/3 | 721 | 3 398 | 10 095 | 66,3% | 2 708 |
| B2 | 3/3 | 328 | 1 713 | 3 058 | 44,0% | 391 |

The closures of E have the same list of jobs and the same certificate as B.

From the traces (`manager/bench/gestore7_attese.py`: wait = from decision to launch):

| Target | | decided jobs | covered by advance work | total wait s | max wait s | head stopped max s | mean cores |
|---|---|---:|---:|---:|---:|---:|---:|
| GNB_19_20_090 | B1 | 246 | 158 | 575 | 41 | 2 | 19,3 |
| | E1 | 246 | 144 | 4 105 | 329 | 57 | 7,1 |
| SAB_19_20_096 | B1 | 212 | 149 | 221 | 43 | 8 | 16,4 |
| | E1 (open) | 135 | 68 | 4 406 | 587 | 165 | 5,4 |

Reading. In the first 40 s the two large targets request 36–57 decided jobs and
share the 28 cores. Then their decided demand drops to 2–8 (the fixed sequence decides at the
pace of consumption) and the driver lowers the caps accordingly: for hundreds of seconds
GNB_19_20_090 and SAB_19_20_096 run on 2–8 cores while 15–20 cores stay idle. In series
the same targets use on average 16–19 cores, almost all for advance work, which arrives
before the decision for 64–70% of the jobs and is thrown away little (123 M out of 1 073 M for
GNB_19_20_090). With the first policy, moreover, advance work went ahead of the head: a
10⁶ job at the head waited 165 s.

**What the cap does to advance work.** The expectation was that with fewer workers less of it
would be thrown away. Here it is the opposite: in E the discarded advance work rises from 0,4 to 2,7 G. On GNB_19_20_090,
closed with the same list, from 123 to 617 M; on SAB_19_20_096 2,1 G, partly work in
flight at the stop at 721 s. In the first policy advance work had precedence: it occupied
the few slots while the logical sequence went elsewhere. The account for the second policy
is given by 37084.

### 3.2 Head served first (37084)

Same alternation, cpu04 (at start-up there was another 28-core job out of 112, load 24,6:
indicative times, alternation B–E–E–B), driver with leftovers idle, manager with the head and
the decided jobs before advance work.

Hypothesis declared before the result: the waits of the head drop to the levels of the
series (a few seconds), but the reserve **remains worse** than the series in assigned core-seconds
per closure and in idle CPU, because the leftover cores stay idle and advance work,
which in series does most of the work, no longer has slots.

| Phase | Closures | Wall s | CPU s / closure | Assigned core-s / closure | Idle CPU | Advance work discarded M | Cores granted on average |
|---|---:|---:|---:|---:|---:|---:|---:|
| B1 | 3/3 | 395 | 2 073 | 3 683 | 43,7% | 373 | 28 |
| E1 | 3/3 | 535 | 2 059 | 4 997 | 58,8% | 674 | 12,8 |
| E2 | 3/3 | 664 | 2 218 | 6 193 | 64,2% | 932 | 10,9 |
| B2 | 3/3 | 365 | 1 894 | 3 403 | 44,4% | 388 | 28 |

Same list of jobs and same certificate in all twelve closures, `VALIDO`.

Reading. Compared with 37081 the reserve now closes everything and spends the same CPU as the series
(+4–8%). It costs, however, 36–82% more assigned core-seconds and leaves 59–64%
of the CPU idle. The main cause is confirmed: on average the driver grants only 11–13 cores
out of 28, and those granted are used almost entirely (mean CPU 10,0–11,5). This is the confirmed part
of the hypothesis. The other part is not: the head still waits up to 85 s (sum
164–230 s per target, against 6–30 s in series). From the trace (`manager/bench/gestore7_testa.py`): during
those waits no decided job runs, the slots that become free go to advance work and
the head does not start. The reason is memory. The head opens a new chain and the model charges it
the memory of the maximum budget. The paused sessions occupy the rest, and under a
cap they were not freed as long as something was in flight. Advance work instead continues a
session already paid for and therefore fits. Corrected (defect 4 of section 2).

### 3.3 Corrected head and leftovers to the oldest (37092)

`manager/bench/cluster/gestore7_avanzo.sh`, phases B1–F1–V1–V2–F2–B2 in the same job.
F: like E of 37084 (leftovers idle) with the head correction. V: like F, but the cores that
nobody requests for decided work go to the oldest target still running.

Hypotheses declared beforehand:
- F against E of 37084: the head stopped at most as in series (maximum under 15 s), wall time and
  assigned core-seconds somewhat below E. Idle CPU still above the series, because the leftovers
  stay idle.
- V against B: 3 out of 3, CPU per closure within 10% of the series, cores granted on average
  close to 28, wall time of the batch and assigned core-seconds per closure **below** the series,
  idle CPU below 44%. If instead the discarded advance work rises far beyond the series, the leftover
  rule must be changed (for example to the target with the most sessions to continue).

cpu02, no other job, initial load 0,07.

| Phase | Closures | Wall s | CPU s / closure | Assigned core-s / closure | Idle CPU | Advance work discarded M | Cores granted on average | Head stopped max s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B1 | 3/3 | 324 | 1 701 | 3 025 | 43,8% | 367 | 28 | 10 |
| F1 | 3/3 | 428 | 1 985 | 3 992 | 50,3% | 664 | 14,7 | 29 |
| V1 | 3/3 | 370 | 2 155 | 3 450 | 37,5% | 1 133 | 27,9 | 2,5 |
| V2 | 3/3 | 363 | 1 988 | 3 384 | 41,3% | 688 | 27,7 | 4,0 |
| F2 | 3/3 | 519 | 1 957 | 4 843 | 59,6% | 653 | 12,2 | 1,6 |
| B2 | 3/3 | 326 | 1 706 | 3 044 | 44,0% | 384 | 28 | 10 |

Same list of jobs and same certificate in all eighteen closures, `VALIDO`.

Outcome of the hypotheses.
- F: the head correction works. The maximum waits drop from 29–85 s (37084) to
  1–7 s, with a single case at 29 s, and the sum per target from 164–230 s to 1–41 s. The other
  predictions are confirmed: with leftovers idle the reserve remains worse than the series
  (CPU per closure +15–17%, assigned core-seconds +32–59%).
- V: only the points on cores granted (almost 28) and on idle CPU (37,5–41,3%
  against 44%) are confirmed. The others are refuted. CPU per closure +17–27% and assigned core-seconds
  +11–14% compared with the series, and the wall time of the batch (363–370 s) stays above the series
  (324–326 s). The discarded advance work rises (688–1 133 M against 367–384) and the physical expansions
  of SAB_19_20_096 grow by up to +37%.

Why V loses too. For each target the decided jobs wait much longer than in series:
2 611–4 043 s in all against 217–577 s. Fewer decided jobs find advance work already ready
(106–127 against 153–161). The cores go en bloc to the oldest target: the other two
are left with the decided demand only and lose their advance work. The oldest, instead,
works ahead more than needed. The series at 28 leaves 44% of the CPU idle, but the extra CPU
that the reserve fills is largely wasted work.

### 3.4 What this test can say and what it cannot

Three short targets, all started together: the tail of the phase is the last target, which
in the last seconds leaves many cores idle anyway. In the campaign the leftover cores
can serve a new target; here they cannot. A reserve that wins on this batch wins all the
more with the queue; one that loses can still win with the queue only if the
new target uses the cores better than advance work, something that 37070 (17.1 of
`docs/CAMPAGNA.md`) suggests only for quick targets.

## 4. Alignment with the campaign

Contract: `campagna/libcampagna/tetto.py` of branch `sol/campagna` (`2451205`).

| Point | Campaign | Manager | What to change in `campagna/` |
|---|---|---|---|
| Format of `tetto.txt` | `TETTO 1`, `processi %d`, `memoria_gb %g`, atomic write | identical; the manager wants **exactly** three lines (the campaign's `leggi` tolerates extra lines) | nothing; keep three lines |
| Ranges | 1–28, (0, 160] | identical | nothing |
| First file | written if missing, before the launch | mandatory and valid, otherwise exit 2 | nothing |
| Configuration | `tetto 1` with any `crea2` | only `politica pn`, `sequenza fissa` (CREA2 is) | refuse `tetto 1` if `crea2` is not pn with a fixed sequence |
| `--processi`, `--memoria-gb` | passed together with `--tetto` | ignored: the file applies | nothing (or do not pass them) |
| Acknowledgement | absent | `tetto.txt.domanda` (`DOMANDA 1`, nine fields, pid) | read it; do not reassign a removed core before the acknowledgement and the draining (1.4) |
| Allocation | `ripartisci`: 7 each in order of start, the rest to the oldest, memory in proportion; no target beyond 28 // 7 | the test driver uses the demand and leaves the leftovers idle (F) or gives them to the oldest (V) | neither of the two beats the series (3.3); the campaign's "the rest to the oldest" rule is close to V, which stays at +11–14% in assigned core-seconds: do not switch on `tetto 1` with this rule |
| Memory | "the manager's model already suspends sessions under its limit" | under a cap the sessions are freed only when a decided job does not fit (and not with open chains and work in flight); the manager can exceed the memory cap by one job if it has nothing in flight; it does not read the cgroup | count as held `max(memoria_gb, riservata_gb)` of the demand; keep a margin for `prossima_gb`; the guard on the node's memory remains the campaign's |
| Cap going down | "the cap goes down only for new starts" | identical: no job killed | nothing |
| Reading | "at every admission" | at every physical step, at most every 0,2 s; stopped during composition and the check of the root | nothing |
| `gestore_finto.py` | reads lines 1–2 | — | add the writing of `tetto.txt.domanda` if the campaign will use it |

## 5. Recommended configuration

**Without reserve**: campaign CONFIG `tetto 0`, steps as in `docs/CAMPAGNA.md` 18.1.
Over three measurements (37081, 37084, 37092) and three allocation rules none beats the series in
assigned core-seconds per closure. The best, V, stays at +11–14%. `--tetto` remains
available and safe (it changes neither jobs nor certificates), with the two memory
corrections. To be retried only with a new and declared rule, for example one that gives the
leftovers in proportion to each target's sessions to continue, or with a real queue
of targets instead of a batch of three (3.4).

**Direction chosen by the user.** No further measurements on the reserve for now. The leftover cores
will go into the job that is the bottleneck (parallel search with a shared
table), not into advance work. The proposal of a test with
a real queue remains here, not launched: a batch of 10–20 exits of the pilot, the freed cores given to a new exit
of the queue instead of to advance work. It is measured in assigned core-seconds per closed exit
against the same exits in series at 28 and at 7 cores.

## 6. Limits

- The demand does not count advance work: a driver that follows only the demand starves the main
  engine of parallelism (3.1).
- The cap does not take cores from jobs already in flight: a long advance job keeps its slot until
  the end (up to 256 B0 expansions).
- Under a cap the manager does not read the cgroup: the node's real memory must be
  watched by whoever drives the node.
- With nothing in flight a decided job starts even above the memory cap (at most its
  model): the driver sees it in `riservata_gb`.

## 7. Reproduction

```sh
# prove locali (WSL)
wsl -e bash -lc "nice -n 19 python3 -I -B manager/tests/test_tetto.py"
# misure (Git Bash, radice della copia di lavoro; lista privata manager/bench/_privati/gestore7_elastico.txt)
scripts/cluster/sol_ritira.sh gestore7 37081
scripts/cluster/sol_ritira.sh gestore7 37084
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 115 190 \
    manager/bench/cluster/gestore7_avanzo.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

Analysis (root of the working copy, WSL; `C=_cluster/gestore7/<id>`):

```sh
python3 manager/bench/gestore7_attese.py $C/*/*.traccia.gz   # attese dei decisi e della testa, anticipo
python3 manager/bench/gestore7_testa.py $C/E1/X.traccia.gz   # le attese più lunghe della testa: slot e lanci
python3 manager/bench/gestore7_concessi.py $C/E1            # core concessi in media contro CPU media
```
