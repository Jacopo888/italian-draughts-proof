> English translation of docs/PUNTA_MOTORE.md as of commit c3577c1. The Italian original is the authoritative text.

# The engine of the solution: diagnosis and interventions (the «punta» pass)

Ledger of 14 and 15 November 2026, copy `punta/motore`. Code changed: `solver/` and
`manager/` (plus this document and the scripts of the cluster jobs with prefix
`punta_`). No changes to `docs/REGOLE.md`, `verify/`, `egdb_raw/`, `core/`,
`egdb/`, nor to the script `scripts/cluster/sol_job.sh`. Heavy measurements and tests only
on the cluster, with the labels `punta` and `puntab`.

This document was written while the work went on: the section at the end
(«Ledger of the cluster jobs») lists every job with its number, so
that every figure below can be found again in the files reported in
`_cluster/punta/<numero>/` and `_cluster/puntab/<numero>/`.

## In brief

**What was found.**

1. `l2` did not close because it is a **lost** position for the side that had to prove it does not
   lose, and the system spent 85–92% of the expansions certifying the loss
   without the help of the database. Now the run stops in 5 seconds with the answer «lost
   according to the hints» (`--perdite indizio`).
2. The cost of continuation (the processes that reported at every pause) was 15–32%
   of the CPU per expansion: removed with the light report (`--resoconto leggero`), with identical
   decisions.
3. On the real targets up to 18 pieces the manager leaves 28% to 97% of the 28 cores idle,
   and does 5 to 15 times the expansions of a single job; **a single core closes the same
   targets in the same time as the 28**. At 20–22 pieces instead the cores are all busy
   and the limit is the total work: two targets not closed in 20–25 minutes after 14–21
   billion expansions.
4. Up to 43% of the expansions is redone work (chains that restart from scratch,
   sessions abandoned for memory).

**What was changed** (all verified by the test net, job 36715, green):
light report; stop on roots lost according to the hints; splitting only when
useful with larger jobs (`--dividi utile`, maximum budget 256 B0); guidance of the
search by number of pieces (`--lab-pezzi`); inheritance of the archives (built, small
gain, left off); the unstable check `uccisioni_lavoratori` made exact.

**What it is worth** (job 36719, node with no other jobs, baseline against final
configuration):

- mini-pilot: 38 → 33 seconds, CPU −27%; `l2` from «not closed after hours» to 5 seconds;
- ladder from 16 to 22 pieces: **seven targets out of ten from 1.4 to more than 2.3 times
  faster** (two did not close before), **one slower (0.65)**, two not closed either
  before or after; geometric mean 1.5 times;
- with a single chain per node (`--catena 0`, measured separately on three targets) another
  1.3–1.46 up to 18 pieces, at the price of a lot of memory; at 20 pieces nothing (not
  recommended).

**What was not obtained.** The piece threshold did not move: 18 pieces in
minutes, 20–22 not. Parallelism on the narrow targets remains what it was (that is,
almost none). Several things tried gave no gain (section 8).

**The next factors**, in order (section 9): do not redo the work (1.3–1.8 times: it is
the measured waste); parallel search inside a job (the cores idle today on the narrow targets:
a rewrite); estimates of the proof cost learned from solved jobs; the endgames not
covered by the database.

## 1. Diagnosis

### 1.1 Why `l2` did not close: it is a lost position, and the system was trying to certify it

`l2` is the position `W:W19,25,26,30,31,32:B3,4,7,8,9,10,24` with goal «White
does not lose». White has six men against seven, and the black man on 24
is two steps from promotion. **White, in all probability, loses**: this is
said by the endgame database (its loss labels) through the
search itself.

The evidence (job 36693, node cpu05 free):

- a **single worker**, from the root, in mode `indizi`, with the
  recommended options, answers `PERDE_INDIZIO` ("loses according to the hints") in **8 seconds** (one core); with
  the opposite goal («Black does not lose») it answers `NON_PERDE` ("does not lose") with a certificate
  in 2.4 seconds;
- in the manager runs already recorded, almost all the work was in mode
  `certo`, that is, spent **certifying a loss**:

| Run of `l2` (15 minutes) | Expansions in mode `indizi` | Expansions in mode `certo` | Share `certo` |
|---|---:|---:|---:|
| 28 workers, chains of factor 4 (job 36644) | 1.99 billion | 11.70 billion | 85% |
| 16 workers, last candidate of the previous review (job 36687) | 0.59 billion | 6.89 billion | 92% |

What was happening, in simple words. The manager explores the nine moves of
White; for each it finds in a few seconds a reply of Black leading to
positions «lost according to the database» (in all about 4·10^7 expansions are needed,
less than 1% of the run). At that point the root **can no longer be proved to
«not lose»**. The manager, by design, then switches to proving the
opposite, that is, to producing a certificate of `PERDE` ("loses"). But a certificate of
`PERDE` cannot rely on the database (its loss labels are not
certified: DESIGN 2.2): it must go down to positions where White has
no more moves, against **every** defence of White, crossing on its own all the
endgames down to the last piece. It is a problem of another order of magnitude
compared to the proofs of «does not lose», which stop at the database.

Consequences:

- `l2` does not measure the work the solution needs. In the draw scenario
  (DESIGN 1 and 2.3) the final proof is made only of certificates of «does not
  lose»; the positions lost for the side that must prove are only *hints* that
  say «do not go this way», and must never be certified. The only case in which
  loss certificates would be needed is that the initial position itself
  turns out lost for one colour, and there another tool is needed (a database with
  certified losses), not more search in mode `certo`.
- The 46% → 15% of «redone work», the 185 suspended sessions, the 54–133 GiB and the
  130 abandonments for memory measured on `l2` describe this anomalous regime
  (thousands of attempts that never close), not a normal campaign.
- The same behaviour would occur in the real campaign if, for any
  error, the root turned out «unprovable according to the hints»: the
  manager would silently burn all the machine time. It must be stopped and
  reported (intervention 2.1).

### 1.2 Where the difficulty really begins: the ladder from 12 to 24 pieces

To have real targets I built a **ladder**: six balanced positions
for every step from 12 to 24 pieces, taken from plausible games (command
`campiona-gioco` of the solver, fixed seeds), each with both goals: 84
jobs (`solver/tests/scala_posizioni.txt`). A single worker per job,
recommended options, 10^8 expansions, 4 GiB table, database 2–10 (job
36693, 26 processes in parallel on the free node; about 170–200 seconds per
job that exhausts the budget, that is about 0.55 million expansions per second
per core).

| Pieces | Jobs | `NON_PERDE` (valid certificate) | `PERDE_INDIZIO` | Unsolved at 10^8 | Median expansions of the solved |
|---:|---:|---:|---:|---:|---:|
| 12 | 12 | 10 | 2 | 0 | 15 thousand |
| 14 | 12 | 8 | 2 | 2 | 1.8 million |
| 16 | 12 | 6 | 2 | 4 | 2.1 million |
| 18 | 12 | 8 | 2 | 2 | 19 million |
| 20 | 12 | 2 | 1 | 9 | 12 million |
| 22 | 12 | 3 | 1 | 8 | 45 million |
| 24 | 12 | 0 | 0 | 12 | — |

All 37 certificates are `VALIDO` ("valid") for `dama_verify`. What one reads:

- **Up to 18 pieces a single job of 10^8 expansions solves 10 positions out of
  12**; the step breaks **between 18 and 20 pieces** (3 out of 12, then 4 out of 12, then
  none at 24).
- The cost grows by about ten times every two pieces (15 thousand → 2 million → 20
  million → over 10^8). It is a rough estimate, on few cases and with many
  «censored» data (the unsolved), but it gives the order of magnitude: a position with 24
  pieces taken from a game lies, for a single worker, between 10^10 and 10^12
  expansions.
- In the unsolved jobs at 20–24 pieces the search stays **wide and
  shallow** (maximum depth 41–67 plies after 10^8 expansions): it does not
  get lost in descents, it does not fill the archive; simply the tree to cover is
  huge and the initial estimates (mobility, material, forced captures and database)
  order it poorly when material is even and the database is far.
- The old «large» targets of the mini-pilot (`l1`, `l3`, `x1`, `x2`)
  close in 6–14 seconds with 10–34 million expansions (job 36693): they are
  **too easy** to measure the manager. A single worker would close them
  in less than a minute.

Hence the new bench for the manager (`manager/bench/minipilota_scala.txt`):
the ladder jobs that a single worker does **not** solve with 10^8
expansions, from 14 to 24 pieces.

## 2. Interventions

### 2.1 A root lost according to the hints stops the run (`crea --perdite indizio`)

**What changes.** New option of `dama_gestore crea`, recorded in CONFIG
(version 4, written only if one of the two new options is not at the usual
value): `--perdite certifica` (the previous behaviour, default value) or
`--perdite indizio`. With `indizio`, as soon as the logical state of the manager says that
the root can no longer be proved «does not lose» even if all the nodes still
open and workable turned out good, the run ends:

- with outcome `PERDE_INDIZIO` (new outcome of `rapporto.txt`, exit code 4
  like `IGNOTO` ("unknown")) if what prevents it is the hints and the losses already certified:
  the root lies in the «least fixed point of the losses» computed counting as
  lost the hint nodes (database leaves labelled lost, jobs finished
  `PERDE_INDIZIO`) besides those already certified `PERDE`;
- with outcome `IGNOTO` if only blocked or exhausted nodes are in the way.

No job in mode `certo` is launched any more. The report lists as before
the open nodes with their situation (`indizio`, `lavoro`, …), that is, the trace
of why the root is taken as lost.

**Where.** `manager/gestore/config.py` (field `perdite`), `superiore.py`
(`punto_fisso_indizi`), `continuo.py` (`radice_senza_prova`, called in
`avanza` right after the attempt to close the root; the fallback choice
of nodes no longer takes a hint node), `principale.py` (the same in the
wave manager, inside `pianifica`: it is rule C9 with another outcome).

**Why it is correct.**

- *Nothing new enters a certificate.* `PERDE_INDIZIO` is not a fact: it does not
  produce `FATTO` lines, it composes nothing, and the verifier is not
  consulted. It is, for the manager, what `PERDE_INDIZIO` already is for a
  job: a guide.
- *As long as the root can be proved, the run is identical to before.* The
  stop condition is a function of the logical state; when it is false, the
  policy decides exactly as with `--perdite certifica` (with the policy
  `pn`: hint nodes have infinite proof number and are not chosen
  as long as the root has finite proof number; with the waves: it is rule C9). The
  test checks it: on every graph in which the root is provable, **same
  jobs decided and same root certificate** with and without the option.
- *Determinism and restart.* The stop depends only on the consumed results
  (the logical state of the fixed sequence, or the state at wave end): not on
  timings, not on the number of processes. A manager that restarts on a folder
  finished in this way rereads the ledger, finds the same condition again and
  finishes at once with the same outcome, without launching the jobs left decided and
  not consumed (tested: second execution, one process against two).
- *What is lost.* The possibility of closing the root with a certificate
  of `PERDE`. For the draw proof it is never needed (1.1). Whoever wants it
  creates the folder with `--perdite certifica`.
- *When the hint can be wrong.* Only if a loss label of the
  database is false. Then the run could stop with `PERDE_INDIZIO` on a
  root that is in fact provable: completeness is lost, not correctness (it is the
  «wrong hint» case of DESIGN 2.3). The labels up to 8 pieces have
  been scanned in full.

**A defect found by the net and corrected.** In the first execution of the net (job
36695) the new test failed on `l2` in the three modes of the `pn` policy with fixed sequence:
the run ended `IGNOTO` instead of `PERDE_INDIZIO`. Cause: when a node is split, the
children that the parent's job had already found «lost according to the hints» received
as estimate the parent's number, huge but finite; the sums at the nodes above saturated to
«unprovable» without those children counting as hints, and the first version
of the stop, which looked at the proof number of the root, declared `IGNOTO`. Correction:
(i) with `--perdite indizio` a never-worked node that the job of a split parent has
found `INDIZIO` (column `stato` of `figli.txt`) **is** a hint: it is the same evidence as
a job of its own finished `PERDE_INDIZIO`; (ii) the stop no longer looks at the numbers: the run
ends `PERDE_INDIZIO` exactly when the root lies in the fixed point of the losses
according to the hints; (iii) a hint node never receives work. With `--perdite certifica`
nothing changes.

**Tests.** `manager/tests/test_punta.py` (new, in the default list of
`run_all.sh`), on random abstract graphs with real database lines and losses
mostly not certified, in every mode of the net: root that X does not lose →
`NON_PERDE` with the same jobs and the same certificate as `--perdite
certifica`; lost root → `PERDE` (certificate) or `PERDE_INDIZIO`, never
`NON_PERDE` nor `IGNOTO`; `PERDE_INDIZIO` only where the oracle says «lost»;
no job in mode `certo`, no alarm; same jobs with one or two
processes; a second `esegui` decides nothing else; every final certificate
`VALIDO` elsewhere. On the cluster, with the database 2–10, the same test runs `l2`
and requires `PERDE_INDIZIO` without jobs in mode `certo`.

### 2.2 Light report of the attempts that will be continued (`--resoconto`)

*Errata (15 November 2026, docs/REVISIONE_GESTORE.md): «with identical decisions» (In brief, point 2, and table 7.3) does not hold with respect to `--resoconto completo`; the guarantee is that a continued session is equivalent to the job from scratch with the same options, even after an eviction.*

**The problem.** With continuation (docs/CONTINUAZIONE_DEI_LAVORI.md) an
attempt that exhausts the budget stays suspended in memory, but first it spawns with
`fork()` a process (the «reporter») that exits the whole search, performs the
final closure, extracts the certificates of the children and writes the files of the attempt.
The previous review measured that 53–58% of the CPU of a chain goes
to the reporters, and that a chain of 3 or 8 steps costs 41–68% more than the
single job (docs/REVISIONE_LAVORATORE.md). The final closure is a visit of the whole
explored and unsolved graph (up to millions of nodes), repeated at every
pause.

**The observation.** Of an attempt that *will be continued* the manager uses only
three numbers (proof number and disproof number of the root of the job,
expansions) to decide whether and when to give it more budget. The certificates of the
children and any solution found by the final closure are really needed
only when the chain ends: for the facts of the children (if the node is split),
for the lemmas of the next chain. And the last job of a chain (the one
with budget equal to the table budget, which nobody will continue) contains
everything the previous attempts had found, because it is the same
search carried forward.

**What changes in the worker.** New option of `risolvi` (and of the
requests of the `servizio`): `--resoconto completo|leggero|finale`. It says what
a job writes when the search budget runs out; **it never changes the
search**.

- `completo` (default): as always (in a `sessione`: reporter and pause).
- `leggero`: at the exact point where the budget runs out the job writes, *without
  touching the search state*, four files: `esito.txt` (`IGNOTO`,
  reason `budget_espansioni`), `figli.txt` (the numbers of the root and of its
  children as they are at that moment, the same lines as always, without
  certificates), `statistiche.txt` (the counters of the search so far) and
  `configurazione.txt`. No exit from the activations, no final closure,
  no extraction, **no `fork`**. Then: if it is a `sessione`, it stays suspended
  (the usual `sospeso` line, code 4); if it is a normal job, it ends there with
  code 4.
- `finale`: like `completo`, but a `sessione` does not suspend: it ends like a
  normal job (no reporter: the process itself does the final phases,
  since nobody will continue it).

The light report is written by the same code in both cases (session that
suspends, job from scratch that stops), from the same state: this is why the two
give the same files. The writing only reads: the table with `find`, which
modifies nothing; the archive; the frames of the activations on the stack (the
numbers of the nodes on the current path are derived from the states of the children that
the activation holds, with the same formula as MID); the counters, **on a
copy**. It classifies no position, does not read the database, does not
increment counters, does not insert entries. The session that resumes is therefore,
expansion by expansion, the search that never stopped.

**What changes in the manager.** `crea --resoconto leggero` (CONFIG version 4;
requires `--continuazione si`). The manager adds to every job of a chain
`--resoconto leggero` if its budget is less than the table budget of the
chain (that is, if a later job can continue it), `--resoconto finale`
otherwise. It is a function of the `LAVORO` line and of CONFIG: no
new information in the ledger, no change of the `id`. All the rest
(choice of nodes, budget, splits, sessions kept or abandoned) is the code
of before.

**The property, stated precisely.** The previous one («a suspended attempt
has the files of the job from scratch with the same budget; continuing is like
starting again») **remains true, with the same statement**, for every value
of the option: the job is defined by its options, `--resoconto` included, and

- (P1) a session suspended with `leggero` at B has the files of the job from scratch with
  budget B and `--resoconto leggero`;
- (P2) continued up to B′ with `finale` (or `leggero`, or `completo`), it has the files
  of the job from scratch with B′ and the same option;
- (P3) in addition, and this is new: the job with `finale` (or a `leggero` job
  that ends before the budget) has the same files as the job **without
  the option**, except for the `resoconto …` line of `configurazione.txt`. That is, neither
  the option nor the light pauses change search, closure, extraction,
  certificates.

From (P1)–(P2) it follows as before that the ledger describes every job as
executed from scratch, that a lost session means only re-running the
job, and that decided jobs and root certificate do not depend on which
sessions exist. No existing test was removed or weakened: the
old test `continuazione` runs unchanged (option absent = previous
behaviour).

**What is lost, honestly.**

- A light attempt does not report the certificates of the children already solved nor
  any solution the final closure would have found at that budget:
  they arrive with the last job of the chain. In the previous review the
  reporter solved the root in 6 pauses out of 398; in those cases the chain now takes
  one more step.
- If a chain ends before its table budget with a chain
  factor that is not a power of two, its last attempt can be
  light: the next chain restarts without its lemmas. With `--catena 4` and
  doubling it does not happen (the chains are b, 2b, 4b).
- The numbers of `figli.txt` of a light attempt are the «live» ones at the moment
  of the stop, not those rewritten by the exit and by the final closure: they are
  estimates of the same kind (usually the same values), used only to
  order the work.

**Where.** `solver/src/search.hpp`, `search.cpp` (`Config::resoconto`,
`LightReport`, `LightStop`, the branch at the pause point), `extract.cpp`
(`light_child_data`), `output.cpp` (`LightFiles`, `run_job`), `main.cpp`
(option, continuation signature that ignores the option, `SessionSuspender`);
`manager/gestore/config.py`, `principale.py` (`argv_lavoro`, reserved option).

**Tests.**

- `solver/tests/test_resoconto_leggero.py` (new, CTest `resoconto_leggero`):
  P1–P5 file by file on chains of cyclic abstract graphs (tiny budgets,
  tables from 8 entries up, guard 1 with forced expansions: pauses inside the
  closure, with pending conditional results, at the bottom of long paths; mode
  `certo` and `--certifica-perde`), on real positions without database, with the
  database 2–8 in ablation, and on the cluster on the candidates' jobs with the 2–10
  and the budgets of a manager chain (b, 2b, 4b). Protocol: light job
  outside the service equal to the suspended session, no child process at the
  pause, refusals, abandonment, end of the service with light sessions suspended,
  injected faults. Every certificate to `dama_verify`.
- `manager/tests/test_continuazione.py` runs all its scenarios with the
  light report when `DAMA_GESTORE_CREA` contains it (eighth mode of the
  net): same jobs and same root certificate with one process per
  job, with the sessions, with abandonments by number, by memory and random, with
  sessions that die or answer badly, after kills of the manager and of the
  workers.
- `manager/tests/test_punta.py`: every continuable job asked for `leggero`
  and has no certificates of the children, every last job of a chain `finale`; outcome
  of the oracle; same jobs and same certificate between the execution with one
  process per job and the one with the sessions.

### 2.3 The unstable check `uccisioni_lavoratori`

`manager/tests/test_interruzioni.py` killed with `SIGKILL` the processes of the
jobs and then demanded at least one `ALLARME lavoro_interrotto`. But a `SIGKILL`
can reach a process that has already finished the job and is exiting (a
«zombie» accepts it without any effect), or a suspended session (whose
attempt is already complete: losing it is not an interruption). If the only kill
of the test fell there, the test failed («interruzioni registrate 0, uccisi 1»):
it depended on timing.

Correction (only in the test; the manager was right): every kill first sends
`SIGSTOP` and waits to **see the process stopped**; only then does it send
`SIGKILL`. A stopped process was alive and was not exiting, it can no longer go
on, and it dies of the signal: its end is an end by signal, whatever it
had written. In addition the kill is «certain» when, with the process stopped, in the
job folder there is not yet `esito.txt` (the result had not been
written). The check is now exact and does not depend on timing: **every job
killed in a certain way either has its `ALLARME lavoro_interrotto`, or the manager never
collected it** (no `ESITO`, because the run ended earlier, or
`ESITO ANNULLATO` in the free sequence); and there is no alarm without
a kill. A process found already exiting is not counted (it only receives
a `SIGCONT`). No process stays stopped.

## 3. Measurements of interventions 2.1 and 2.2

Job **36694** (node cpu05, load at start 0.03; 28 cores; only our
processes). «base» = solver as it was before this pass (binary
`punta-base` of job 36693) with the configuration recommended before
(`--politica pn --finestra 168 --continuazione si --catena 4`, `--esecutore
servizio --memoria-gb 180 --sessioni 400`, table `--mib-tabella-max 4096`,
B0 = 10^6, maximum budget 32·B0). «nuovo» = solver of the working copy,
same configuration plus `--resoconto leggero --perdite indizio`. Release
build, without PGO, the same for both. «CPU» is the CPU of the workers (user plus
system, reporters included) summed from the lines of the service.

### 3.1 The mini-pilot targets (order base, nuovo, nuovo, base)

| Target | Run | Outcome | Time (s) | Jobs | Expansions done | CPU (s) | µs of CPU per expansion |
|---|---|---|---:|---:|---:|---:|---:|
| l1 | base | NON_PERDE | 12.6 / 12.6 | 50 / 50 | 19.3 M | 54 / 55 | 2.80 / 2.83 |
| l1 | nuovo | NON_PERDE | 10.1 / 10.0 | 51 / 50 | 20.9 / 19.3 M | 36 / 34 | 1.74 / 1.77 |
| x1 | base | NON_PERDE | 14.0 / 13.8 | 63 / 62 | 33.9 / 31.9 M | 91 / 88 | 2.68 / 2.75 |
| x1 | nuovo | NON_PERDE | 10.9 / 11.3 | 62 / 63 | 31.9 / 33.9 M | 57 / 59 | 1.78 / 1.76 |
| x2 | base | NON_PERDE | 6.3 / 6.6 | 48 / 50 | 25.4 / 25.6 M | 58 / 59 | 2.30 / 2.31 |
| x2 | nuovo | NON_PERDE | 6.2 / 6.0 | 51 / 50 | 26.6 / 26.5 M | 47 / 46 | 1.76 / 1.74 |
| l3 | base | NON_PERDE | 5.6 / 5.4 | 53 / 51 | 11.5 / 10.9 M | 22 / 21 | 1.88 / 1.88 |
| l3 | nuovo | NON_PERDE | 5.4 / 5.3 | 57 / 57 | 16.9 / 16.9 M | 30 / 30 | 1.76 / 1.77 |
| **l2** | base | not closed in 15 minutes (jobs 36644, 36687) | > 900 | — | 5–13 billion | 13 000–20 000 | — |
| **l2** | nuovo | **PERDE_INDIZIO** | **5.1 / 5.1** | 56 / 56 | 28.0 M | 45 / 45 | 1.61 / 1.62 |

Every root certificate is `VALIDO` in a folder with the closure only;
after pruning the restart gives the same certificate again without alarms. The
two repetitions per side differ by less than 3% in CPU. Reading:

- **The cost per expansion drops to 1.74–1.78 µs on all targets** (from
  2.3–2.8 where there are chains of attempts: −24% on x2, −35% on x1, −37% on l1).
  It is the cost of the reporters that disappears. For comparison: the previous review
  measured about 2.2 µs for the single job from scratch (which includes final
  closure and extraction) and 3.1–3.7 µs for the chains with the reporters.
- l1 and x1 close in 10–11 seconds instead of 13–14.
- l3 does more expansions with the light report (16.9 against 11 million, same
  time): with intermediate attempts that do not report the certificates of the children the
  manager takes another road. It is the price declared in 2.2; here it costs 9
  seconds of CPU on a 5-second target.
- **l2 ends in 5 seconds** with the right answer for what the system knows:
  «lost according to the hints», without certificate. Before, it did not end.

### 3.2 The ladder, steps from 14 to 18 pieces, three minutes per target

Targets that a single job does not close with 10^8 expansions. For each target
first «base», then «nuovo».

| Target | Run | Outcome | Time (s) | Jobs | Expansions done | Redone | CPU (s) | µs CPU / expansion | Free slots | Suspended sessions, maximum (n / GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | base | not closed | 182 | 158 | 646 M | 12% | 1 659 | 2.57 | 63% | 25 / 16.7 |
| P14_0W | nuovo | not closed | 182 | 164 | 698 M | 11% | 1 346 | 1.93 | 68% | 29 / 18.5 |
| P14_2B | base | not closed | 181 | 184 | 936 M | 15% | 2 311 | 2.47 | 52% | 26 / 19.6 |
| P14_2B | nuovo | not closed | 181 | 185 | 944 M | 15% | 1 734 | 1.84 | 63% | 26 / 19.6 |
| P16_0W | base | not closed | 181 | 101 | 425 M | 15% | 957 | 2.25 | 79% | 14 / 12.3 |
| P16_0W | nuovo | not closed | 181 | 101 | 425 M | 15% | 707 | 1.66 | 84% | 18 / 13.4 |
| P16_1B | base | not closed | 181 | 131 | 572 M | 13% | 1 317 | 2.30 | 70% | 21 / 12.4 |
| P16_1B | nuovo | not closed | 181 | 132 | 636 M | 16% | 1 105 | 1.74 | 76% | 20 / 11.5 |
| P16_2B | base | not closed | 180 | 46 | 112 M | 4% | 195 | 1.75 | **96%** | 6 / 2.3 |
| P16_2B | nuovo | not closed | 180 | 46 | 112 M | 4% | 167 | 1.49 | **96%** | 6 / 2.3 |
| P16_3W | base | not closed | 181 | 106 | 267 M | 9% | 512 | 1.91 | 88% | 15 / 3.4 |
| P16_3W | nuovo | not closed | 181 | 110 | 307 M | 8% | 495 | 1.61 | 89% | 19 / 3.4 |
| P18_0W | base | NON_PERDE | **93** | 213 | 696 M | 24% | 1 832 | 2.63 | 20% | 24 / 21.1 |
| P18_0W | nuovo | NON_PERDE | **74** | 213 | 696 M | 24% | 1 241 | 1.78 | 29% | 24 / 21.1 |
| P18_4W | base | not closed | 182 | 321 | 1 030 M | 8% | 2 169 | 2.10 | 52% | 43 / 18.8 |
| P18_4W | nuovo | not closed | 183 | 358 | 1 240 M | 7% | 2 021 | 1.63 | 54% | 43 / 18.9 |

Reading:

- **CPU per expansion: −15% / −32%** on every target (from 1.75–2.63 to
  1.49–1.93 µs). On P18_0W the two managers decide the same 213 jobs and do
  the same 696 million expansions: the CPU drops from 1 832 to 1 241 seconds
  (−32%) and the time from 93 to 74 seconds.
- **The new and biggest fact is the «free slots» column: from 52% to 96% of the
  28 cores stay idle** on all the targets that do not close. The manager
  has no work to give. It is the theme of section 4.
- Memory: up to 43 suspended sessions and 21 GiB; no abandonment for memory
  (on the real targets, unlike `l2`, the sessions are few).

## 4. Where work is lost on the real targets, and the interventions that follow

### 4.1 Diagnosis: idle slots, work redone at every split, narrow lines

The ladder runs (3.2) and their ledgers show three things that on `l2` could not
be seen, because there the manager always had thousands of (useless) jobs to
distribute.

**(a) From 52% to 96% of the cores stay idle.** The manager gives work only to the open
nodes that matter for the root, one at a time per node. At the top of the tree
of a real position the nodes that matter are few: many moves close
at once (hints, small proofs), one or two per level remain. On
P16_2B (job 36694) for 96% of the time there is **a single active job**; on
P14_0W usually six. The 28 cores are useful only where the proof tree is wide
(P18_0W: 20–29% free slots, closed in 74 seconds).

**(b) Every split redoes the work of the split node.** A node receives attempts
of 1, 2, 4, 8, 16, 32 million expansions; if it does not close it is split and its
children start again **from zero**: the table and the archive of the 32-million
job (everything it had proved below itself) are lost, except the
certificates of the direct children. On P16_2B the hard node has a single open
child: the manager splits it, launches on the child a 32-million job that
redoes the same search one ply lower, splits it again (one open
child), and so on: three splits in three minutes, each costing 45 seconds of
one core to gain one ply.

**(c) How much the jobs repeat one another.** Inside a job the table
shows that over half of the generated children are positions already met by
another road (at 24 pieces: 3.6 insertions per expanded position, on 8–9
moves). Jobs on nearby nodes therefore explore largely the same
positions, each on its own. The direct measurement is in 4.2.

The cost of a proof, for comparison: in the solved jobs of the ladder
the ratio between expansions done and records of the final certificate is 50–125
(median 86), constant from 14 to 22 pieces. The search inside a job therefore wastes
a factor of a hundred with respect to the proof it finds, not more; the rest
of the difficulty is the size of the proofs (10^5–10^6 records at 18–22 pieces
with 10^7–10^8 expansions).

### 4.2 How much would be gained by sharing what the jobs prove: little (negative result)

The hypothesis was the most promising on paper: if nearby jobs explore the same
positions, a common store of what each has already proved should avoid a lot of
work. Before building a shared store (common memory, generations, protocol)
I measured it with a small tool: two experimental options of the worker
(`--archivio-scrivi`, `--archivio-leggi`: the `NON_PERDE` records of the archive and the positions
«lost according to the hints» of a job, written at the end and loaded by another job
before the search; a loaded record enters the certificate of whoever uses it, which is
verified as always) and the script `manager/bench/condivisione.py`.

Job **36697** (cpu05; deterministic counts), 16 ladder targets that a single job
does not close, database 2–10, recommended options.

**Between sibling and cousin nodes.** For each target, every node two plies below the root
is a job of 8 million expansions: on its own («without», as the manager runs them),
or loading what all the previous jobs of the same target have proved
(«with»). In all 667 jobs per regime.

| Target | Jobs | Solved without / with | Expansions without / with (millions) | Ratio |
|---|---:|---:|---:|---:|
| P16_0W | 28 | 13 / 13 | 127 / 124 | 1.03 |
| P16_1B | 35 | 20 / 19 | 155 / 152 | 1.02 |
| P16_2B | 29 | 26 / 27 | 40 / 37 | 1.09 |
| P16_3W | 42 | 33 / 35 | 113 / 95 | 1.19 |
| P18_0W | 55 | 16 / 22 | 333 / 307 | 1.08 |
| P18_4W | 64 | 35 / 39 | 307 / 276 | 1.11 |
| P20_0W | 37 | 0 / 0 | 296 / 296 | 1.00 |
| P20_1B | 50 | 7 / 6 | 363 / 360 | 1.01 |
| P20_2W | 36 | 7 / 8 | 244 / 237 | 1.03 |
| P20_3B | 43 | 0 / 1 | 344 / 342 | 1.00 |
| P22_0W | 39 | 23 / 23 | 182 / 175 | 1.04 |
| P22_3B | 43 | 0 / 0 | 344 / 344 | 1.00 |
| P22_4W | 43 | 5 / 5 | 319 / 316 | 1.01 |
| P24_0W | 32 | 0 / 0 | 256 / 256 | 1.00 |
| P24_2B | 47 | 0 / 0 | 376 / 376 | 1.00 |
| P24_4W | 44 | 1 / 1 | 345 / 345 | 1.00 |

All 81 certificates produced in the «with» regime (which contain loaded records) are
`VALIDO`.

**From the split node to its children.** The target itself with a 32-million job (not
solved, like the last attempt before a split), then each of its successors with 8
million, on its own and loading the parent's file (15 targets completed out of 16: the job
reached the time limit):

| | Children solved without / with | Expansions of the children without / with | Ratio |
|---|---:|---:|---:|
| 14–18 pieces (P16_1B, P16_2B, P16_3W, P18_0W, P18_4W) | 26 / 27 out of 41 | 157 / 143 million | 1.10 (from 1.00 to 1.29) |
| 20–24 pieces (10 targets) | 5 / 6 out of 74 | 563 / 553 million | 1.02 (from 1.00 to 1.16) |

The 32-million parent leaves from 55 thousand (at 24 pieces) to 1.2 million (at 16–18 pieces)
proved records.

**Reading.** Sharing the *proved* results saves from 0 to 20% of the
expansions: it is not a factor. The reason is that a job that does not close spends almost
all its expansions on positions still **open** (the proved records are 3–6%
of the expansions, and are mostly small proofs near the database, which is cheap
to redo); what the next job lacks is not knowing what is already proved, but the
state of the search on the open positions, that is, the table. That is kept only
by **continuing the same job** (4.4), not by passing files. Consequently:

- the store shared among all jobs **was not built**: the measurement says that
  it would not repay its complexity;
- the inheritance along the tree (4.3), which uses the same mechanism, was built and
  tested in full, but its gain must be judged on the manager runs (4.5).

Measurement note: in this job the CPU times of the «with» regime are inflated by a
defect of the loading, found right here and corrected immediately after (the records of a file
are in the order of the positions of the map that wrote them; inserted in that order into
a still small map they pile up: 34 seconds to load 534 thousand records instead of
0.1; now the space is reserved first). The expansion counts do not depend on it.

### 4.3 Inheritance: what an unsolved job has proved passes to the jobs that come after (`crea --eredita si`)

**What changes.**

- *Worker.* Two new options of `risolvi`: `--archivio-scrivi <file>` writes, at the
  end of a job that does the full report, what the job has proved: the
  `NON_PERDE` records of its archive of witnesses (position, record type, witness move:
  27 bytes each) and the positions it found «lost according to the hints» (13 bytes each);
  `--archivio-leggi <file>[,<file>...]` loads these files before the search: the records
  become records of the job's archive (a position already present stays as it is), the
  hints go into a separate set consulted the first time the search meets a
  position. A file of another goal, truncated or foreign is a usage error.
- *Manager.* With `crea --eredita si` (policy `pn`, CONFIG version 4) every job that does
  the full report receives `--archivio-scrivi`; if it ends `IGNOTO` the manager moves the
  file to `archivi/<sha256>.bin` (durable write) and records it with a new line of the
  ledger, `ARCHIVIO <id del lavoro> <sha>`, **before** the `ESITO` line. When a
  new chain begins on a node, the manager passes it: the archive of the last attempt of the
  same node that wrote one (the previous chain), and those of the last attempt
  of every parent of the node in the upper graph (the node that was split). The list is a
  content-addressed file (`eredita/<sha>.txt`), made durable before the
  `LAVORO` line that names it; its digest is the ninth field of the `LAVORO` line and enters
  the `id` of the job, exactly as for the lemmas. Inside a chain the list remains that
  of the first job (it is the same job with more budget).

**Why it is correct.** A loaded record is worth as much as a record the job found by
itself: it is untrusted material from which extraction builds the certificate, and the certificate
(which contains in full the records used, not a reference) goes through self-verification and
`dama_verify` like any other. A wrong file can only make the extraction fail or make the
certificate be rejected: never produce a false fact. The loaded hints count like the
leaves «lost according to the database»: they guide, they enter no certificate; a
loss «according to the hints» does not depend on the path by which the position is reached,
so it holds for any job with the same goal and the same database. The
`NON_PERDE` records of the archive are unconditional by construction (RISOLUTORE 4.4: only
discharged results enter the archive) and the set is closed with respect to moves
(invariant (c)), so merging archives of different jobs still gives a closed set.

**Determinism and restart.** The file written by a job is a function of the job (same
archive, same order): the continued session and the job from scratch write the same
file, byte for byte (test P6). The list a job receives is a function of the logical state
(of the consumed jobs only) and is named by digest in the `LAVORO` line: the decided jobs
and the root certificate remain a function of CONFIG and of the results, as before. On
resumption: the file is in `archivi/` before the `ESITO` line of its job exists; a
manager that dies between the two finds the job folder still in place and
redoes the copy. If a named archive is missing when the job must start: `ALLARME
archivi_mancanti`, `ESITO ERRORE` for that job (as for the lemmas), no job starts
with a list different from the recorded one. `esporta` also copies `archivi/` and `eredita/`;
the final pruning removes them.

**Declared limits.** Inheritance is along the tree (same node, parent → children), not between
sibling or cousin nodes. The files grow going down (a job also rewrites what it
loaded). The manager's memory admission does not yet count the loaded records (about
100 bytes per record in memory). The «open» information of the table (the numbers of the
unsolved positions) is not inherited: that is kept only by continuing the same
job, which is the purpose of 4.4.

### 4.4 Split only when useful (`crea --dividi utile`)

With `--dividi sempre` (before) a node unsolved at the maximum budget is split. With
`--dividi utile` it is split **only if its last attempt left at least two open
children**, that is, if the split creates work that can run in parallel. Otherwise (a single
open child: a forced line) the node receives a longer attempt, without ceiling: the
attempts beyond the maximum budget form chains of the same factor (64, 128, 256 million;
then 512, …) that continue one another and, with inheritance, every new chain starts from
what the previous one proved. A split is always decided on a full report
(the last job of a chain). An attempt that stopped before its budget
(archive full, depth) is not lengthened: it is split.

It is a rule on the logical state (the data of `figli.txt` of the last consumed attempt):
determinism and restart as before. It touches no certificate.

### 4.5 Measurements on the manager: what splitting the work costs (job 36705)

Four targets that **a single job** closes with 41–95 million expansions (P18_0W only
with the piece guidance), that is in 70–175 seconds on **one** core. Node cpu05 free (load
0.05), 28 cores, configurations stacked one on the other: `base` (before this pass),
`nuovo` (light report), `ered` (plus inheritance), `utile` (plus `--dividi utile`), `spec`
(plus `--speculazione si`: the idle slots split the best node that has a job in flight).

| Target | A single job: expansions, seconds on one core | Manager | Time (s) | Jobs | Expansions done | CPU of the workers (s) | Free slots |
|---|---|---|---:|---:|---:|---:|---:|
| P18_0W | not closed at 100 M (42 M with the piece guidance) | base | 95 | 213 | 696 M | 1 839 | 21% |
| | | nuovo | 75 | 213 | 696 M | 1 249 | 29% |
| | | ered | 66 | 209 | 665 M | 1 199 | 29% |
| | | utile | 66 | 209 | 665 M | 1 200 | 29% |
| | | spec | 102 | 1 085 | 1 110 M | 2 016 | 7% |
| P18_5W | 93 M, 162 s | base | 148 | 287 | 959 M | 2 569 | 34% |
| | | nuovo | 119 | 288 | 975 M | 1 800 | 42% |
| | | ered | 121 | 286 | 936 M | 1 773 | 42% |
| | | utile | 120 | 287 | 952 M | 1 821 | 41% |
| | | spec | 148 | 1 083 | 1 390 M | 2 697 | 25% |
| P22_0B | 95 M, 175 s | base | 156 | 160 | 602 M | 1 332 | 64% |
| | | nuovo | 138 | 161 | 634 M | 1 040 | 69% |
| | | ered | 120 | 148 | 494 M | 868 | 73% |
| | | utile | 120 | 147 | 476 M | 836 | 72% |
| | | spec | 131 | 1 119 | 1 050 M | 2 061 | 22% |
| P22_2W | 41 M, 72 s | base | 95 | 154 | 629 M | 1 417 | 38% |
| | | nuovo | 75 | 155 | 633 M | 1 043 | 41% |
| | | ered | 77 | 155 | 604 M | 1 019 | 41% |
| | | utile | 76 | 152 | 572 M | 977 | 40% |
| | | spec | 106 | 794 | 1 310 M | 2 369 | 4% |

All root certificates `VALIDO` in a folder with the closure only.

Reading:

- **The light report** (`nuovo` against `base`) removes from 12% to 21% of the time and from 22%
  to 32% of the CPU, as in 3.2.
- **Inheritance** adds little: between −13% and +2% of time, between −2% and −17% of CPU. Consistent with
  the measurement of 4.2. It is not a factor; it remains an option, it does not enter the recommended
  configuration (it costs disk and one more line in the ledger).
- **`--dividi utile`** on these targets changes nothing (there are no nodes with a single
  open child at the maximum budget): its effect is on the narrow lines of 4.1.
- **Speculation makes everything worse** (negative result): it fills the idle slots (4–25% of
  free slots instead of 29–73%) but with work that is not needed: from 5 to 7 times the jobs, double
  the CPU, times 10–40% longer. It stays off.
- **The most important figure is the second column.** A single job closes P22_2W with 41
  million expansions in 72 seconds on one core; the manager, with 28 cores, takes 75–95
  seconds and does 570–630 million expansions: **fifteen times the work, no gain in
  time**. On P22_0B and P18_5W: from 5 to 10 times the work to finish in 120–150 seconds
  instead of 160–175. Splitting a target into jobs therefore costs about **an order of
  magnitude** in expansions compared to a single job with a single table, and 28 cores
  barely recover that cost. The causes are the two of 4.1: the jobs on nearby nodes
  redo the same positions (and sharing what is already proved is not enough, 4.2), and where
  it is the turn of the side that must prove, **one** good move suffices, but the manager works in parallel
  on all of them (in P22_2W: eight moves of White, each with seven replies).

### 4.6 Two tests on the cost of splitting: «only the best moves» and «first a job from the root» (jobs 36710 and 36712)

Same four targets as 4.5, same configuration `nuovo`, node cpu05 free (load
at the start of every run between 0.5 and 4.5: it is the tail of the previous run of the same
job). Two variants:

- **`alt1`, `alt2`, `alt3`**: an option tried and then **removed from the code**
  (`crea --alternative K`): where it is the turn of the side that must prove and the position is still
  provable, only the K moves with the smallest proof number receive work.
- **`radice`**: no new option, only configuration: initial depth 0 (a single
  job, from the root), a single chain up to 256 B0, splitting only when useful. In
  practice **a single core** as long as the target fits in a job.

| Target | Run | Outcome | Time (s) | Jobs | Expansions | CPU workers (s) | Free slots |
|---|---|---|---:|---:|---:|---:|---:|
| P18_0W | nuovo (36705) | NON_PERDE | 75 | 213 | 696 M | 1 249 | 29% |
| | alt1 | not closed in 180 s | – | 105 | 296 M | 454 | 90% |
| | alt2 | not closed in 180 s | – | 143 | 432 M | 718 | 85% |
| | alt3 | NON_PERDE | 119 | 135 | 402 M | 683 | 78% |
| | radice | not closed in 180 s | – | 8 | 128 M | 139 | 96% |
| P18_5W | nuovo (36705) | NON_PERDE | 119 | 288 | 975 M | 1 800 | 42% |
| | alt1 | NON_PERDE | 92 | 96 | 170 M | 271 | 88% |
| | alt2 | NON_PERDE | 87 | 126 | 229 M | 381 | 83% |
| | alt3 | NON_PERDE | 94 | 157 | 344 M | 586 | 77% |
| | radice | NON_PERDE | 154 | 8 | 93 M | 138 | 97% |
| P22_0B | nuovo (36705) | NON_PERDE | 138 | 161 | 634 M | 1 040 | 69% |
| | alt1, alt2, alt3 | not closed in 240 s | – | 73–107 | 203–335 M | 329–558 | 91–95% |
| | radice | NON_PERDE | 155 | 8 | 95 M | 141 | 97% |
| P22_2W | nuovo (36705) | NON_PERDE | 75 | 155 | 633 M | 1 043 | 41% |
| | alt1 | NON_PERDE | 142 | 60 | 125 M | 186 | 95% |
| | alt2 | NON_PERDE | 113 | 71 | 173 M | 266 | 91% |
| | alt3 | NON_PERDE | 93 | 90 | 204 M | 331 | 87% |
| | radice | NON_PERDE | 66 | 7 | 41 M | 58 | 97% |

Reading:

- **`--alternative` is a negative result on time, and it was removed.** It cuts the CPU by
  three to six times (the «extra» work of `nuovo` is largely work on the alternative
  moves), but leaves 77% to 95% of the cores idle and the time gets worse on three
  targets out of four; on P22_0B none of the three variants closes in the given time. The
  reason is simple: `nuovo` already gives work **first** to the best moves (the order is by
  proof number) and uses for the others only cores that would otherwise be idle. When
  the front is wider than the cores (real run), `nuovo` behaves by itself like `alt`:
  the option adds nothing.
- **What `alt1` does teach, however**: the *intrinsic* cost of splitting, with the work
  on the alternatives removed, is **from 1.3 to 3 times** the expansions of a single job (P18_5W 170 M
  against 93 M; P22_2W 125 M against 41 M), not ten. The «ten times» of 4.5 is for the
  most part speculative use of idle cores, which in a run with a full front will not
  be there.
- **`radice` is the figure that matters most.** A single core closes P22_2W in 66 seconds (28
  cores: 75), P22_0B in 155 (28 cores: 138), P18_5W in 154 (28 cores: 119). **On targets
  that fit in a job, 28 cores split by the manager are worth as much as one core**: the
  critical path is a chain of jobs on a single line, and the rest of the cores work on
  things that do not shorten that chain. P18_0W is the exception that confirms it: a single
  job without the piece guidance does not close it (128 M in 180 s), the manager does.
- Practical consequence: the **grain** of the split (the maximum budget of a job) is the
  parameter that decides how much work is redone; and the missing parallelism must be sought
  **inside** the job (section 9), not in other manager policies.

**Dispersion.** Job 36712 repeated `nuovo`, `alt1`, `alt2`, `alt3` on the other node
(cpu04, free): same jobs and same expansions run by run (the logical machine is
deterministic) and times within 3% (P18_0W `nuovo` 75 s and 75 s; P18_5W 119 and 123; P22_0B
138 and 140; P22_2W 75 and 76; `alt3` on P18_0W 119 and 119). The differences in the table are
therefore well above the noise.

## 5. Search guidance: the cost of a proof grows with the pieces (`--lab-pezzi`)

**The idea.** The recommended initial estimates (LABORATORIO_1) tell df-pn how much a
new position «weighs» by looking at mobility, material, forced captures and database. When
material is even and the database is far (all the ladder steps above 12 pieces) they
distinguish almost nothing. But the ladder (1.2) says that the cost of a proof grows by about
ten times every two pieces: a position with fewer pieces is, all else being equal, much
closer to the proof. `--lab-pezzi a/b` multiplies the proof number of a new position
by a/b for every piece beyond 10 (the database threshold, `--lab-pezzi-soglia`), counting
the pieces **with forced captures resolved**: the small search of captures only that the
`quiete` evaluation already does for every new position now also reports how many pieces remain at the end
of its line (same visits, same values as before: the selftest checks it on 2000
positions). So an offered exchange is seen at once, before expanding it. The effect: among the
moves of the side that must prove «I do not lose», the search tries first those that simplify.

Like every device on the estimates, it decides only the order: it does not classify, it does not enter the
certificates (same argument as LABORATORIO_1 §3). Off by default; with the option
absent the search is the previous one (reference counters unchanged in the net).

**Measurement** (job **36698**, node cpu04; deterministic counters): the 52 non-trivial jobs
of the ladder from 14 to 24 pieces (those that a single job does not close within 5 million
expansions), one job each, 10^8 expansions, 4 GiB table, database 2–10. `racc` =
recommended options; `p32`, `p21`, `p31` = plus `--lab-pezzi 3/2`, `2/1`, `3/1`; `e12` =
recommended with ε = 1/2 instead of 1/4. No errors, no certificate rejected.

| Variant | Solved out of 52 | `NON_PERDE` | `PERDE_INDIZIO` | Expansions on the 15 jobs solved both by `racc` and by the variant | Geometric mean of the ratio to `racc` |
|---|---:|---:|---:|---:|---:|
| `racc` | 15 | 11 | 4 | 515 M | 1.00 |
| **`p32` (×1.5 per piece)** | **16** | 12 | 4 | **339 M** | **1.51** |
| `p21` (×2 per piece) | 16 | 12 | 4 | 348 M | 1.55 |
| `p31` (×3 per piece) | 10 | 7 | 3 | (worse) | — |
| `e12` (ε = 1/2) | 14 | 10 | 4 | 457 M against 420 M on 14 | 0.93 |

Job by job (millions of expansions; `IG` = unsolved at 10^8):

| Job | Outcome | `racc` | `p32` | `p21` |
|---|---|---:|---:|---:|
| P14_2W | NON_PERDE | 9.7 | 6.9 | 5.6 |
| P14_3W | NON_PERDE | 6.8 | 5.6 | 4.8 |
| P16_1W | NON_PERDE | 9.7 | 6.2 | 7.2 |
| P18_0B | NON_PERDE | 40.7 | 20.7 | 19.8 |
| P18_0W | NON_PERDE | IG | **41.8** | **36.4** |
| P18_2B | NON_PERDE | 58.7 | 51.3 | 53.3 |
| P18_4B | NON_PERDE | 19.3 | 11.6 | 11.2 |
| P18_5W | NON_PERDE | 93.3 | 55.8 | 47.0 |
| P20_4W | NON_PERDE | 12.4 | 5.8 | 4.9 |
| P22_0B | NON_PERDE | 95.1 | 47.7 | 38.9 |
| P22_1W | NON_PERDE | 14.4 | 7.0 | 5.9 |
| P22_2W | NON_PERDE | 41.0 | 15.4 | 12.5 |
| P16_4B | PERDE_INDIZIO | 19.2 | 19.0 | 20.1 |
| P18_3B | PERDE_INDIZIO | 23.3 | 21.9 | 22.0 |
| P20_5W | PERDE_INDIZIO | 25.9 | 25.2 | 37.4 |
| P22_1B | PERDE_INDIZIO | 45.3 | 39.0 | 57.1 |

Reading:

- On the **proofs of «does not lose»** (those the solution needs) the gain is
  systematic: from 1.1 to 2.7 times with ×1.5 (geometric mean 1.7 over 11 jobs), from 1.1 to 3.3
  times with ×2 (mean 1.9); P18_0W, which a 10^8 job did not close, closes with 36–42
  million.
- On the positions lost for the goal (where the search must reach `PERDE_INDIZIO`)
  ×1.5 is neutral (from 1.01 to 1.16 times better), ×2 sometimes worsens (up to 1.45 times).
- Too much push (×3) ruins things: the search chases exchanges even when they do not hold.
- ε = 1/2 does not help (confirms ε = 1/4).
- At 24 pieces no variant solves a job in 10^8 expansions: the device moves
  the threshold by half a notch, it does not change the order of magnitude.

**Second round: the same for the disproof number** (job **36702**, cpu04, same 52
jobs). `--lab-pezzi-dn a/b` multiplies the disproof number in the same way: a
refutation «according to the hints» too (the opponent must bring the game into the
database) costs more the more pieces remain.

| Variant (`--lab-pezzi` / `--lab-pezzi-dn`) | Solved out of 52 | `NON_PERDE` | `PERDE_INDIZIO` | Expansions on the 15 jobs solved also by `racc` (515 M for `racc`) | Geometric mean of the ratio to `racc`: all / `NON_PERDE` / `PERDE_INDIZIO` | Additionally solved |
|---|---:|---:|---:|---:|---|---|
| `racc` (none) | 15 | 11 | 4 | 515 M | 1.00 | — |
| 3/2 / — | 16 | 12 | 4 | 339 M | 1.51 / 1.72 / 1.06 | P18_0W |
| 2/1 / — | 16 | 12 | 4 | 348 M | 1.55 / 1.91 / 0.86 | P18_0W |
| **3/2 / 3/2** | 17 | 12 | 5 | **297 M** | **1.76 / 1.85 / 1.54** | P18_0W, P16_2B |
| 3/2 / 2/1 | 18 | 13 | 5 | 345 M | 1.53 / 1.61 / 1.33 | P18_0W, P20_2B, P22_2B |
| 2/1 / 3/2 | 17 | 13 | 4 | 296 M | 1.75 / 1.88 / 1.42 | P18_0W, **P24_0B** |
| **2/1 / 2/1** | **19** | 13 | 6 | 344 M | 1.57 / 1.78 / 1.11 | P18_0W, P16_2B, P16_3W, **P24_0B** |

No variant loses a job that `racc` solves. With the factor also on the disproof
number the lost positions no longer get worse, they actually improve; and for the first time
**a single job closes a position with 24 pieces** (P24_0B: `NON_PERDE` with 76–80 million
expansions, certificate `VALIDO`). Two targets that the manager did not close in three minutes
(P16_2B, P16_3W: 3.2) turn out in fact **lost** for the goal (`PERDE_INDIZIO` with
70–93 million expansions): they were hard because they had to be refuted, not proved.

The differences among the four variants with both factors are of one or two jobs out of 52 and of
±15% on the expansions: not enough to choose one on this set, which is also the one
on which they were tried. For this reason the choice was postponed to a new ladder, never
used before (below).

**Judgement on a held-out ladder** (job **36706**, cpu04). A new ladder, same
commands and other seeds (`campiona-gioco` with seeds 222414–222424), never used to choose
anything: 6 positions per step from 14 to 24 pieces, two goals, **all** 72 jobs (including
the easy ones), 10^8 expansions (`solver/tests/scala_tenuta_da_parte.txt`). Rule fixed in advance:
most solved; on a tie, fewest expansions on the common ones. 88 certificates, all `VALIDO`.

| Variant | Solved out of 72 | `NON_PERDE` | `PERDE_INDIZIO` | Expansions on the jobs solved also by `racc` | Geometric mean of the ratio on the common ones with at least 10^6 expansions: all / `NON_PERDE` / `PERDE_INDIZIO` | Gained | Lost |
|---|---:|---:|---:|---:|---|---|---|
| `racc` | 37 | 28 | 9 | — | 1.00 | — | — |
| **3/2 and 3/2** | **39** | 30 | 9 | 615 → **374 M** on 37 | **1.51 / 1.57 / 1.35** (21 jobs) | Q18_1W, Q22_5B | none |
| 2/1 and 2/1 | 38 | 30 | 8 | 556 → 313 M on 36 | 1.66 / 1.83 / 1.25 (20 jobs) | Q18_1W, Q22_5W | Q22_2B |

Per step, solved `racc` / `3/2 and 3/2`: 14 pieces 11 / 11, 16 pieces 9 / 9, 18 pieces 8 / 9,
20 pieces 6 / 6, 22 pieces 3 / 4, 24 pieces 0 / 0 (out of 12 each).

**Choice: `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`.** It is the variant with the most solved on the held-out
ladder and the only one that in neither of the two sets loses a job solved by the
previous options; it reduces the expansions by about one and a half times (1.5–1.8 depending on
the set and the measure). The variant 2/1 and 2/1 is a bit faster on the proofs and a
bit less safe on the refutations. It is a real gain confirmed on new data, but it is a
factor of 1.5, not a change of scale: at 24 pieces a 10^8 job remains almost always
insufficient (with the chosen variant none of the 24 jobs at 24 pieces of the two sets
closes; with 2/1 only one, P24_0B).

**Risks.** (1) The two factors were tried only at 3/2 and 2/1; the threshold is fixed at 10
pieces. (2) The device pushes towards simplifying: in positions where the only defence is *not*
to exchange it could delay the right move (in the two sets it never made a
job be lost, with 3/2). (3) Inside the manager it must be used together with the coarse grain: alone, with the fine grain, it lost one target out of three (section 6.1).

## 6. The grain of the split and the piece guidance inside the manager

### 6.1 The hard steps from 14 to 18 pieces, eight minutes per target (jobs 36714 and 36717)

Four targets that neither a 10^8-expansion job nor the manager in three minutes
closed (3.2). Node cpu05 with no other jobs (load at the start 0.13; between one run
and the next from 0.4 to 13, tail of the previous run of the same job). Two things changed
one at a time, four combinations:

- **guidance**: recommended options («before») or plus `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`;
- **grain**: maximum budget of a job 32 B0 and split always («fine», as it was)
  or 256 B0 with `--dividi utile` («coarse»).

All with light report and `--perdite indizio`.

Time in seconds up to the root certificate (– = not closed in 480 seconds):

| Target | fine grain, previous guidance | fine grain, piece guidance | coarse grain, previous guidance | **coarse grain, piece guidance** |
|---|---:|---:|---:|---:|
| P14_0W | – | – | – | – |
| P16_0W | 390 | – | 254 | **269** |
| P16_1B | – | 477 | – | **214** |
| P18_4W | 296 | 222 | 260 | **208** |

Jobs, expansions and CPU of the same runs:

| Target | Configuration | Jobs | Expansions | of which redone | CPU workers (s) | Free slots | Suspended sessions (n / GiB) | Peak PSS memory (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P16_0W | fine, before | 116 | 720 M | 22% | 1 185 | 89% | 18 / 14.4 | 32 |
| | fine, pieces | 306 | 1 720 M (not closed) | 6% | 2 962 | 74% | 32 / 20.9 | 54 |
| | coarse, before | 102 | 568 M | 28% | 1 003 | 84% | 18 / 14.4 | 39 |
| | coarse, pieces | 90 | 481 M | 32% | 891 | 86% | 15 / 21.6 | 39 |
| P16_1B | fine, before | 195 | 1 170 M (not closed) | 17% | 2 002 | 84% | 18 / 13.4 | 24 |
| | fine, pieces | 165 | 900 M | 17% | 1 549 | 88% | 16 / 10.0 | 27 |
| | coarse, before | 136 | 1 310 M (not closed) | 15% | 1 981 | 84% | 18 / 21.0 | 47 |
| | coarse, pieces | 109 | 508 M | 30% | 930 | 84% | 16 / 9.5 | 31 |
| P18_4W | fine, before | 398 | 1 600 M | 8% | 2 614 | 66% | 43 / 18.9 | 38 |
| | fine, pieces | 264 | 919 M | 9% | 1 635 | 68% | 31 / 16.0 | 32 |
| | coarse, before | 196 | 1 050 M | 31% | 1 719 | 73% | 30 / 20.9 | 51 |
| | coarse, pieces | 175 | 728 M | 33% | 1 352 | 74% | 26 / 17.0 | 47 |
| P14_0W | all four | 135–209 | 1 140–1 250 M (not closed) | 9–20% | 2 235–2 364 | 79–81% | ≤ 33 / 27.9 | ≤ 63 |

All certificates `VALIDO` in a folder with the closure only.

Reading:

- **The combination coarse grain + piece guidance is the only one that closes three targets out of
  four**, and it is the fastest or a whisker from the fastest on each. Compared to the
  configuration «fine, before» (which is `nuovo` of sections 3 and 4): P16_0W from 390 to 269
  seconds (1.45 times), P18_4W from 296 to 208 (1.42 times), P16_1B from not closed in 480
  seconds to 214 (more than 2.2 times); CPU of the workers from 1.3 to more than 2.2 times lower.
- **The coarse grain always helps or does no harm** (with the previous guidance: 390 → 254, 296 →
  260; with the piece guidance: not closed → 269, 477 → 214, 222 → 208). Fewer splits
  means less work redone by the children: the jobs go down from 116–398 to 90–196.
- **The piece guidance alone, with the fine grain, is not reliable in the manager**: it helps
  on two targets and loses one (P16_0W not closed). With the coarse grain it helps on two
  (one of which otherwise does not close) and costs 6% on the third. It is recommended
  **together** with the coarse grain, not alone.
- **Price of the coarse grain**: the share of redone expansions rises from 6–22% to 28–33%
  (longer chains restart from scratch when they exceed the table of the chain: it is
  point 2 of section 9), and peak memory rises (up to 63 GiB PSS over the 28 processes,
  against 47). It fits in the memory model of section 7.
- P14_0W remains out of reach in eight minutes with every combination (1.2 billion
  expansions): it is the case of the endgames not covered by the database (section 9, point 5).
- The free slots remain between 73% and 89%: none of these choices touches the underlying
  limit (4.6), that is, that the critical path is a chain on one core.

### 6.2 How far it reaches: 20 and 22 pieces, 20–25 minutes on 28 cores (job 36716)

Two targets that a 10^8-expansion job does not close, with the piece guidance,
light report, `--perdite indizio`, `--dividi utile`, and the two grains. Node cpu04 with no
other jobs (load at the start 0.02; during the runs 17–27, that is the 28 workers).

| Target | Grain | Outcome | Time (s) | Jobs | Expansions | of which redone | CPU workers (s) | Free slots | Suspended sessions (n / GiB) | Sessions abandoned for memory | Peak PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W (20 pieces) | 32 B0 | not closed in 20 minutes | 1 213 | 1 075 | 14.0 billion | 19% | 26 421 | 17% | 132 / 114.8 | 314 | 155 |
| | 256 B0 | not closed in 20 minutes | 1 219 | 349 | 15.7 billion | 42% | 28 074 | 4% | 17 / 22.1 | 79 | 176 |
| P22_3B (22 pieces) | 32 B0 | not closed in 25 minutes | 1 510 | 1 052 | 16.2 billion | 23% | 28 772 | 28% | 121 / 99.0 | 292 | 150 |
| | 256 B0 | not closed in 25 minutes | 1 517 | 403 | 21.1 billion | 43% | 36 996 | 2% | 19 / 15.0 | 104 | 159 |

Reading (it is a negative result on the reach, and must be said so):

- **At 20–22 pieces the system does not close these targets in 20–25 minutes on 28 cores**, with
  neither of the two grains, after 14–21 billion expansions. In the steps of 16–18 pieces
  the manager closes with 0.5–1 billion (6.1): these two targets (chosen among those
  that a job does not close) cost more than fifteen times as much, and I do not know how much more,
  because no run got to the end. The ladder
  of 1.2 (a single job) said the same thing: 10 steps solved out of 12 at 18 pieces, 3 and
  4 out of 12 at 20 and 22, none at 24.
- **Here the cores do not stay idle** (free slots 2–4% with the coarse grain, 17–28% with the
  fine): at this scale the front is wider than the cores, and the limit is not
  parallelism but the total work. Factor 1 of section 9 (parallel search
  inside the job) therefore applies to the targets up to 18 pieces and to the narrow
  subproblems; for the large ones what counts are the factors that reduce the expansions (guidance, redone
  work, uncovered endgames).
- **The redone work with the coarse grain is 42–43%** (19–23% with the fine): almost half
  of the expansions redo things already done by a previous chain of the same node or by
  an abandoned session. With the redone work removed, the two grains did about the same
  new work (9–12 billion). It is the biggest measured waste remaining (section 9, point
  2; see also 6.3).
- **Memory: it is at the limit.** With the coarse grain the peak is 176 GiB (PSS of the 28 processes
  plus the sessions), with `--memoria-gb 180` in a 190 GB job; the manager
  abandoned 79–104 sessions to stay below the threshold (with the fine grain: 292–314
  abandonments, and up to 132 suspended sessions for 115 GiB). No process was killed
  for memory, but the margin is a few GiB: for a long run the threshold must be lowered
  (section 7).

### 6.3 Longer chains: less redone work, more memory (jobs 36722 and 36724)

A zero-cost test on the redone work, with the options that already exist. With
`--catena 4` a node makes chains of factor 4 (budgets b, 2b, 4b with a table for 4b;
then 8b, 16b, 32b from scratch with a larger table; then 64b, 128b, 256b from scratch). With
`--catena 16` the restarts from scratch go down from two to one; with `--catena 0` there is a
single chain up to the maximum budget, with the table sized from the first job for
256 B0 (4 GiB). Configuration «coarse grain, piece guidance» of 6.1, node cpu04 with no
other jobs (load at the start 3.7: tail of the previous job).

| Target | Chain | Time (s) | Jobs | Expansions | of which redone | CPU workers (s) | Suspended sessions (n / GiB) | Abandonments for memory | Peak PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P16_0W | 4 (36719, 36714) | 242, 269 | 90 | 481 M | 32% | 860 | 11 / 16.7 | 0 | 39 |
| | 16 | 206 | 89 | 366 M | 13% | 627 | 17 / 13.4 | 0 | 36 |
| | 0 | **175** | 96 | 364 M | 0% | 691 | 16 / 55.9 | 0 | 69 |
| P16_1B | 4 (36719, 36714) | 209, 214 | 109 | 508 M | 30% | 925 | 15 / 10.0 | 0 | 32 |
| | 16 | 174 | 116 | 561 M | 27% | 1 079 | 22 / 16.1 | 0 | 49 |
| | 0 | **143** | 117 | 405 M | 0% | 795 | 16 / 65.0 | 0 | 93 |
| P18_4W | 4 (36719, 36714) | 212, 208 | 175 | 728 M | 33% | 1 365 | 26 / 17.0 | 0 | 48 |
| | 16 | 189 | 172 | 624 M | 18% | 1 196 | 30 / 37.8 | 0 | 56 |
| | 0 | **163** | 172 | 549 M | 7% | 1 237 | 28 / 116.1 | 39 | 133 |

All certificates `VALIDO` in a folder with the closure only. The runs with chain 4
are on the other node (cpu05); between the two nodes the measured difference is within 3% (4.6).

Reading:

- **Without redone work the time drops by 1.3–1.46 times** (242 → 175, 209 → 143, 212 →
  163 seconds) and the expansions by 1.25–1.33 times. It is the direct confirmation of point 1
  of section 9: the redone work is real waste, not an artefact of the counting.
- **The price is memory**: every suspended session holds a 4 GiB table (16
  sessions = 56–65 GiB; 28 sessions = 116 GiB with 39 abandonments and a peak of 133 GiB),
  against 10–17 GiB with chain 4.
- `--catena 16` is a middle way: 1.1–1.2 times, memory almost unchanged.
**The same test at 20 pieces** (job 36724, P20_0W, 20 minutes, node cpu04 with no other
jobs, load at the start 1.7):

| Chain | Outcome | Jobs | Expansions | of which redone | Free slots | Suspended sessions (n / GiB) | Abandonments for memory | Peak PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4 (36716) | not closed | 349 | 15.7 billion | 42% | 4% | 17 / 22.1 | 79 | 176 |
| 16 | not closed | 345 | 15.7 billion | 44% | 3% | 17 / 34.1 | 108 | 178 |
| 0 | not closed | 337 | 14.8 billion | 44% | 3% | 31 / 128.0 | 141 | **182** |

- **With a full front the length of the chains changes nothing: the redone work stays at
  42–44%.** With `--catena 0` there are no restarts from scratch, and yet the redone work is the
  same: here therefore it comes from the **sessions abandoned for memory** (79–141 per run),
  not from the chains. A suspended session is a stopped process with its table; when
  memory runs out the manager abandons it and that job must be redone.
- With `--catena 0` the peak is **182 GiB, above the threshold `--memoria-gb 180`** (the threshold
  is an estimate) and 8 GB from the job limit. No process was killed, but it is not
  a configuration for a long run.
- Conclusion: `--catena 0` (or 16) pays off when the target leaves memory free
  (up to 18 pieces: 1.3–1.46 times); with a full front it gives nothing and risks memory.
  The recommended configuration remains `--catena 4`.

## 7. Before and after, recommended configuration, memory

### 7.1 The final comparison (job 36719)

Node cpu05 with no other jobs (load at the start 1.1: tail of the previous job, finished
one minute before; between one run and the next from 1 to 14, always tail of the previous run).

- **base**: the solver as it was before this pass (commit `984fc63`), with the
  configuration recommended then: policy pn, window 168, chains of factor 4,
  maximum budget 32 B0, every attempt reports in full.
- **finale**: the solver of the working copy with the configuration of 7.3.

**Mini-pilot** (order base, finale, finale, base; the four targets that close):

| Target | Time base (s) | Time finale (s) | Expansions base | Expansions finale | CPU base (s) | CPU finale (s) |
|---|---:|---:|---:|---:|---:|---:|
| l1 | 13 / 13 | 7 / 7 | 19.3 M / 20.9 M | 15.9 M | 54 / 58 | 29 / 29 |
| l3 | 5 / 5 | 6 / 6 | 10.9 M | 15.3 M | 20 / 21 | 29 / 29 |
| x1 | 14 / 14 | 13 / 13 | 31.9 M / 33.9 M | 34.1 M | 87 / 91 | 62 / 62 |
| x2 | 6 / 6 | 7 / 7 | 25.4 M | 24.2 M | 58 / 59 | 44 / 44 |
| sum | 38 / 38 | 33 / 33 | 87.5 M / 91.1 M | 89.5 M | 219 / 229 | 164 / 164 |

The two repetitions coincide to the second. CPU per expansion: from 1.88–2.79 to 1.80–1.88
microseconds. These are targets of a few seconds: the gain is 13% of the time and 27%
of the CPU, with l3 and x2 one second slower.

**`l2`** (the target that did not close): `PERDE_INDIZIO` in **5 seconds**, 55 jobs,
25.3 million expansions, twice the same. Before: not closed after hours (jobs 36644 and
36687 of the starting diagnosis), because the system was trying to certify a loss.
It is not a certificate: it is the answer «according to the hints it is lost, I do not try to prove
the opposite» (2.1).

**Ladder** (for each target first base, then finale; time limit in parentheses):

| Target | Base: time (s) | Finale: time (s) | Ratio | Base: jobs, expansions, CPU (s) | Finale: jobs, expansions, CPU (s) |
|---|---:|---:|---:|---|---|
| P16_0W (480) | 404 | 242 | 1.67 | 117, 720 M, 1 467 | 90, 481 M, 860 |
| P16_1B (480) | not closed | 209 | > 2.3 | 169, 1 040 M, 2 138 | 109, 508 M, 925 |
| P18_4W (480) | 318 | 212 | 1.50 | 404, 1 600 M, 3 219 | 175, 728 M, 1 365 |
| P18_5W (240) | 150 | 102 | 1.47 | 288, 975 M, 2 609 | 254, 688 M, 1 385 |
| P22_0B (240) | 159 | 88 | 1.81 | 161, 634 M, 1 393 | 125, 345 M, 694 |
| P18_2B (240) | not closed | 172 | > 1.4 | 52, 186 M, 360 | 36, 111 M, 214 |
| P22_2W (240) | 93 | 52 | 1.79 | 153, 613 M, 1 387 | 119, 314 M, 596 |
| **P18_0W** (180) | 94 | **145** | **0.65** | 213, 696 M, 1 847 | 203, 748 M, 1 412 |
| P16_2B (180) | not closed | not closed | – | 46, 112 M, 195 | 39, 111 M, 183 |
| P16_3W (180) | not closed | not closed | – | 106, 267 M, 512 | 74, 170 M, 295 |

All certificates `VALIDO` in a folder with the closure only.

Reading:

- **Seven targets out of ten improve, from 1.5 to more than 2.3 times** in time (two of
  these did not close in the given time before) and from 1.3 to 2.4 times in CPU.
- **One gets worse: P18_0W, from 94 to 145 seconds** (0.65). It must be said clearly: the
  final configuration is not better on every target. The breakdown is in 7.2.
- **Two close neither before nor after** (P16_2B and P16_3W): they are positions that a
  single job with the piece guidance declares `PERDE_INDIZIO` (section 5); the manager,
  starting from depth 2, does not get there in three minutes and keeps 92–96% of the
  cores idle. It remains open (section 9).
- Geometric mean of the ratio over the eight targets that at least one of the two closes,
  counting the two «not closed» of the base at the time limit (hence an underestimate): **1.5
  times**.
- **Dispersion.** The logical machine is deterministic: the `finale` runs of P16_0W,
  P16_1B and P18_4W decide the same jobs and the same expansions as the runs «coarse
  grain, piece guidance» of job 36714 (90, 109, 175 jobs). The times of the two
  executions: 242 and 269, 209 and 214, 212 and 208 seconds: from 2% to 10% (the 269 run
  started with load 13 left by the previous run). Between the two nodes, 4.6: within
  3%. The ratios above are therefore well beyond the noise, the gain of the mini-pilot
  (13%) is just above.

### 7.2 The target that gets worse: it is the piece guidance (job 36723)

P18_0W, the four combinations of 6.1, node cpu05 with no other jobs (load at the start
4.7, tail of the previous job):

| Configuration | Time (s) | Jobs | Expansions | CPU workers (s) | Free slots |
|---|---:|---:|---:|---:|---:|
| fine grain, previous guidance (`nuovo`) | 74 | 213 | 696 M | 1 234 | 28% |
| coarse grain, previous guidance | 75 | 213 | 696 M | 1 239 | 30% |
| fine grain, piece guidance | 157 | 242 | 927 M | 1 702 | 57% |
| coarse grain, piece guidance (= `finale`) | 144 | 203 | 748 M | 1 419 | 56% |

(Repeatability: `nuovo` 74 seconds here, 75 in job 36705 and 75 in 36712; `finale` 144
here and 145 in 36719.)

The grain has nothing to do with it (no node reaches the maximum budget: the same 213 jobs). **It is the
piece guidance that on this target doubles the time**, while doing almost the
same number of expansions: it changes the order in which the manager sees the nodes close, and
the free cores rise from 28% to 57%. It is the same target that a single job closes
only *with* the piece guidance (42 million expansions, against over 100 without).

Balance of the piece guidance inside the manager, at equal grain (6.1 and here): it helps
a lot on P16_1B (not closed → 214 seconds) and on P18_4W (260 → 208), costs 6% on
P16_0W and **double on P18_0W**. In geometric mean over these four it is about even
(1.1, an underestimate); on single jobs it is worth 1.5 (section 5). I still recommend it, because
the two targets it makes close count more than the time lost on one that closes
anyway, but it is **the least solid piece of the configuration**: whoever wants the most
predictable behaviour removes it and keeps the rest.

### 7.3 Recommended configuration

```
dama_gestore crea ... --politica pn --finestra 168 --continuazione si --catena 4 \
    --resoconto leggero --perdite indizio --dividi utile \
    --budget <B0> --budget-max <256 B0> \
    --opzioni-lavoratore "<opzioni raccomandate> --mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
dama_gestore esegui ... --esecutore servizio --processi 28 --sessioni 400 --memoria-gb 160
```

It is the `finale` configuration of 7.1, with a single unmeasured difference: `--memoria-gb
160` instead of 180 (see 7.4).

| Choice | How solid it is | Where it is measured |
|---|---|---|
| `--resoconto leggero` | solid: same decisions, CPU per expansion −15% / −32% | 3 |
| `--perdite indizio` | solid for the root (`l2`: from not closed to 5 seconds); does not certify the loss | 2.1, 7.1 |
| `--dividi utile` with maximum budget 256 B0 | solid up to 18 pieces: always better or equal (1.1–1.5 times); at 20–22 pieces neither better nor worse, but memory at the limit | 6.1, 6.2 |
| `--lab-pezzi 3/2 --lab-pezzi-dn 3/2` | **irregular inside the manager**: two targets additionally closed or faster, one 6% worse, one at half speed; 1.5 times on single jobs. To be kept only together with the previous row | 5, 6.1, 7.2 |
| `--catena 4` | unchanged. `--catena 0` gives 1.3–1.46 times up to 18 pieces if there is free memory; with a full front nothing, and it exceeds the memory threshold | 6.3 |
| `--eredita`, `--speculazione` | off | 4.5, 8 |

### 7.4 Memory model for 28 workers

Per active worker, with the recommended options:

- table: 24 bytes per expansion of the chain budget, rounded to 16 MiB, at most
  `--mib-tabella-max` = 4 096 MiB (reached from 1.8 × 10^8 expansions upward, that is from the
  last chains with maximum budget 256 B0);
- archive: grows with the work, at most `--mib-archivio` = 2 048 MiB;
- the rest (read-only database shared among the processes, stack, structures): tenths
  of a GiB.

So a job at the maximum budget takes up to about 6 GiB, and **28 jobs all at the
maximum up to about 170 GiB**, to which the suspended sessions are added (stopped processes
with their table: 0.1–1.5 GiB each with the coarse grain in the measurements, up to 4 GiB
in the worst case). The manager keeps the total below `--memoria-gb`: it delays launches and
abandons the suspended sessions (which must then be redone).

Measurements (PSS of all processes, maximum during the run):

| Case | Busy slots | Suspended sessions (n / GiB) | Abandonments for memory | Peak (GiB) |
|---|---:|---:|---:|---:|
| mini-pilot, finale (36719) | 21–37% | ≤ 13 / 2.3 | 0 | ≤ 6 |
| ladder 16–22 pieces, finale, 1–4 minutes (36719) | 4–57% | ≤ 36 / 29 | 0 | ≤ 55 |
| hard steps, coarse grain, 8 minutes (36714) | 14–26% | ≤ 26 / 27.9 | 0 | ≤ 63 |
| 20–22 pieces, coarse grain, 20–25 minutes (36716) | 96–98% | ≤ 19 / 22 | 79–104 | **176** |
| 20–22 pieces, fine grain, 20–25 minutes (36716) | 72–83% | ≤ 132 / 115 | 292–314 | 155 |

The model holds: with a full front the coarse grain reaches 176 GiB, that is the threshold
`--memoria-gb 180` used in the measurements. **It is too close to the job limit (190 GB)**:
no process was killed, but for a long run I recommend `--memoria-gb 160`
(it costs a few more abandonments) or `--mib-tabella-max 3072` (28 × 5 GiB = 140 GiB).
Neither of the two variants was measured.

## 8. Tried and discarded (negative results)

| What | Measurement | Outcome | What became of it |
|---|---|---|---|
| Archive shared among the jobs (the results proved by one job visible to the others) | 4.2, job 36697: the expansions would drop by 1.00–1.19 times horizontally and 1.00–1.29 vertically | too little for a shared store | not built; the measurement tool `manager/bench/condivisione.py` remains |
| Inheritance (`crea --eredita si`) | 4.5, job 36705: time between −13% and +2%, CPU between −2% and −17% | small gain, never a significant loss | **remains as an option, off**, outside the recommended configuration: it is tested by the net (mode `pn_eredita`) but costs disk and one ledger line per job. If less code to maintain is wanted it is the first thing to remove |
| Speculation (`--speculazione si`, option that already existed) | 4.5, job 36705: from 5 to 7 times the jobs, double the CPU, times +10% / +40% | negative | stays off (no change to the code) |
| Only the K best moves (`crea --alternative K`) | 4.6, jobs 36710 and 36712: CPU from 3 to 6 times lower, but time worse on 3 targets out of 4 and one target not closed | negative on time; in a run with a full front it coincides with the order that already exists | **removed from the code** |
| A single job from the root (`--profondita 0`, single chain) | 4.6, job 36710 | equal to 28 cores on targets that fit in a job, but one target not closed | it is a configuration, not code: not recommended as a rule, it is the measure of how much parallelism is worth today |
| Stronger piece guidance (`--lab-pezzi 3/1`) | 5, job 36698: 10 solved out of 52 against 15 at the start | negative | the value is not recommended; the option accepts any ratio |
| ε = 1/2 instead of 1/4 | 5, job 36698: 14 solved against 15 | negative | no change |
| Piece guidance alone, with maximum budget at 32 B0 | 6.1, 7.2, jobs 36714 and 36723: on four targets two better, one not closed, one at half speed | irregular | recommended only together with maximum budget at 256 B0, and flagged as the least solid piece (7.3) |
| A single chain per node (`--catena 0`) with a full front | 6.3, job 36724: same redone work (44%), memory peak 182 GiB | negative at 20 pieces (positive up to 18: 1.3–1.46 times) | it is a configuration, not code: not recommended |
| Piece guidance 2/1 (also on the disproof number) | 5, jobs 36702 and 36706: equal to 3/2 on the working set, one job lost on the held-out set | discarded in favour of 3/2 | remains a value of the option |

## 9. What remains: the next factors, in order of estimated size

Honest premise: the factors of this pass (1.5 times on the ladder targets, the
`l2` case solved) do not move the piece threshold. The cost rises by more than fifteen
times between the hard steps of 16–18 pieces and those of 20–22 (6.2): none of the points
below, alone, is worth that much. I list them for what the measurements allow one to say.

1. **Do not redo the work.** It is the biggest measured waste remaining, and it is where I would go
   first. The redone expansions are 28–33% on the hard steps with the recommended
   configuration (6.1) and **42–44% at 20 pieces** (6.2, 6.3). They have two distinct causes, and
   the measurements separate them:
   - *the chains that restart from scratch* (the table is sized for the last budget
     of the chain, the next chain starts again): they count up to 18 pieces, where removing them
     is worth 1.3–1.46 times (6.3, `--catena 0`), but today they can be removed only by giving
     every job a 4 GiB table. The real remedy is a table that doubles in
     place at fixed expansions (every entry stays in its bucket or goes to the twin; the
     entries locked on the stack are rearranged on exit): a single chain per node, with
     memory proportional to the work done. The job from scratch would do the same
     doublings at the same points, so «continuing is like starting again» would remain.
   - *the sessions abandoned for memory*: with a full front they are almost all of the
     redone work (6.3: same share with and without restarts). A suspended session keeps
     a whole table idle waiting for the manager to decide whether to continue it. The possible
     remedies: do not suspend (the worker reports and goes on until the manager
     stops it: almost all unsolved attempts are continued), or make
     the suspension cheap (table in a mapped file that the system can page out
     to disk). It requires revising how the fixed sequence consumes the outcomes.
   Expected gain: from 1.3 to 1.8 times (today's redone work), at every scale. Exit
   criterion: same net green, «redone» below 10% in the runs of 6.1, 6.2 and 6.3, memory
   peak below the threshold.
2. **Parallel search inside a job (shared memory).** On the targets up to 18
   pieces the manager leaves 43% to 97% of the 28 cores idle (3.2, 4.5, 6.1, 7.1); on
   targets that fit in a job **a single core takes the same time as 28** (4.6);
   splitting costs from 1.3 to 3 times the expansions even without speculative work (4.6); and
   sharing only the proved results does not help (4.2), because what counts is the state of the
   search on the open positions. To use the cores on a narrow proof one needs several
   threads on the **same table** (parallel df-pn with virtual numbers). It requires a table
   and archive safe for several threads and a revision of the conditional results, which today
   live on the stack of a single worker: it is a rewrite of the heart of the worker,
   not an intervention, and for this reason I did not start it. Possible gain: the cores idle
   today, that is from 2 to 25 times on the targets up to 18 pieces; how much is actually
   obtained depends on how much the parallel search wastes, and must be measured. **At 20–22 pieces
   instead the cores are already all busy** (6.2): there this point helps only because a
   job with a single table wastes less than splitting (the factor 1.3–3 of 4.6).
   Exit criterion: an N-thread job that closes the same ladder targets with
   valid certificates and a time at least N/2 times lower.
3. **Estimates learned from the solved jobs.** `--lab-pezzi` is a hand-made rule with a single
   number (the pieces): it is worth 1.5 times on a single job (section 5), but inside the manager it is
   irregular (it helps on two targets, loses two: 6.1, 7.2). The certificates of the solved
   jobs say how much every position cost: they are the data to calibrate an estimate of the
   proof cost with some more features (advanced men, kings, blocked
   columns, material not covered by the database). It is where so far the biggest factors
   per line of code have appeared, and it is also the only point that can grow with the pieces.
4. **The positions not covered by the database at 11–14 pieces.** In the hard low steps
   (P14_0W: not closed with 1.2 billion expansions in every configuration, 6.1) the
   search spends its time in positions with at most 10 pieces but more than 5 per side, or with
   11–14 pieces and kings, where the database does not answer and the lines become very long.
   A database of unbalanced endgames, or a search dedicated to king endgames,
   would move the threshold.
5. **The positions lost according to the hints below the root.** P16_2B and P16_3W: a single
   job with the piece guidance declares them `PERDE_INDIZIO`, the manager does not get there in
   three minutes and keeps 92–96% of the cores idle (7.1). The lost root is solved (2.1);
   the same thing at greater depth, along a narrow line, is not. It goes together with the
   next point.
6. **Split in depth along the forced lines.** When a job leaves a single
   open child for many plies in a row, the point where it pays to split is the first
   node with several open children. The worker can write that line in its report
   and the manager insert it all at once in the upper graph. With `--dividi utile`
   today the node receives longer jobs on one core.
7. **Certify the losses**, if it were ever needed: it needs a database with losses
   certified by ranks, not the search in mode `certo` (1.1).
8. **The manager at campaign scale.** The limits already written in
   GESTORE_PER_IL_PILOTA §14 remain (cost per decision linear in the graph, state in memory,
   Python), the head-of-line block of the fixed sequence with very long jobs (with the
   maximum budget at 256 B0 a job lasts minutes: the window must be kept wide, or the
   sequence made free), and the verifier as a service.

## Conclusions

**State of the tests on the final code** (job 36715, cpu04, `solver/cluster_jobs/punta_03_rete.sh`):
`RETE VERDE`. Solver suite 16 out of 17: only `ablazione_A` fails, as admitted,
with the counts 16/20, 13/20, 13/20 in the layers k = 5 PERDE and 229/229 solved with m = 1 and
m = 2. Manager suite: 9 modes out of 9 without failures (the previous seven plus
`pn_leggero` and `pn_eredita`), including the new test `punta`. ASan+UBSan: 5 tests out of 5.
Build `-Wall -Wextra` without warnings. After that job only scripts
of the cluster jobs, target lists and documents changed; no file of `solver/src`,
`manager/gestore` or of the tests.

**Invariants.** Every certificate accepted in the runs of this document went through the
unmodified `dama_verify` (column «certificato altrove: VALIDO» of every table of the
reported files). `--perdite indizio` produces no certificates: the outcome `PERDE_INDIZIO` is
declared as such in the report, with exit code 4. The runs remain
resumable and the final proof checkable from the files (net tests: `interruzioni`,
`continuazione`, `punta` in the nine modes). No file of the trusted base was touched.

**Residual risks.**

1. **Memory with a full front.** With the recommended configuration the measured peak is
   176 GiB on a 190 GB job (182 with `--catena 0`). I recommend `--memoria-gb 160`,
   but that threshold was not measured. It is the most concrete risk for a long run.
2. **The piece guidance is irregular inside the manager**: one target out of ten
   became slower (0.65), because of it (7.2). On single jobs and on the held-out
   set it never made a job be lost, but it is calibrated on two sets of random
   positions, not on game positions.
3. **`--perdite indizio` trusts the hints**: a root declared lost according to the
   hints is not proved lost. It is the right choice so as not to throw away the run (2.1), but
   it must be remembered when reading the outcome.
4. **The maximum budget at 256 B0 lengthens the jobs** (minutes instead of tens of seconds):
   with the fixed sequence a long job at the head blocks the consumption of the outcomes behind
   it. In the measurements the window at 168 was enough; it is not tested on runs of hours.
5. **The measurements are on random ladder targets and on runs of minutes.** Dispersion
   of times between repetitions: 0–3% as a rule, up to 10% when a run starts with the
   load left by the previous one. No run of hours with the final configuration.
6. **Code left but off**: the inheritance of the archives (`--eredita si`, with
   `--archivio-leggi` / `--archivio-scrivi` in the worker) is tested by the net but not
   recommended; if one does not want to maintain it, it is the first to remove.
7. The test `uccisioni_lavoratori` is now exact (it kills with the process stopped and checks every
   case); it passed in all the nets, but a check that was unstable must be kept an
   eye on for a few more executions.

## Ledger of the cluster jobs

All launched with `scripts/cluster/sol_job.sh` (never `ssh`, `qsub`, `qdel` directly), with
`SOL_FULLDB=1`, on 14 and 15 November 2026. The reported files are in
`_cluster/<etichetta>/<numero>/`. The timing jobs always ran alone on their
node; a timing job and a counting job were never on the same node.

| Number | Label, node | Script | What | Times used? |
|---|---|---|---|---|
| 36693 | punta, cpu05 | `solver/cluster_jobs/punta_01_diagnosi.sh` | starting binaries; `l2` from the root; ladder 12–24 pieces with one job; starting mini-pilot | yes (free node) |
| 36694 | punta, cpu05 | `manager/bench/cluster/punta_02_scala_ab.sh` | before / after: mini-pilot in order base nuovo nuovo base, `l2`, ladder 14–18 | yes (load 0.03) |
| 36695 | puntab, cpu04 | `solver/cluster_jobs/punta_03_rete.sh` | test net: **red** (defect of 2.1 found here) | no |
| 36697 | punta, cpu05 | `manager/bench/cluster/punta_05_condivisione.sh` | how much sharing the results would be worth (stopped by the time limit at 15 targets out of 16) | no (counts) |
| 36698 | puntab, cpu04 | `solver/cluster_jobs/punta_04_pezzi.sh` (round 1) | piece guidance: 3/2, 2/1, 3/1, ε 1/2 | no (counts) |
| 36702 | puntab, cpu04 | `punta_04_pezzi.sh` (round 2) | piece guidance also on the disproof number | no (counts) |
| 36705 | punta, cpu05 | `manager/bench/cluster/punta_07_politiche.sh` (round 1) | base, nuovo, inheritance, dividi utile, speculation | yes (load 0.05) |
| 36706 | puntab, cpu04 | `punta_04_pezzi.sh` (round 3) | piece guidance on the held-out set | no (counts) |
| 36707 | puntab, cpu04 | `punta_03_rete.sh` | test net: **green** (before the option `--alternative`, later removed) | no |
| 36710 | punta, cpu05 | `punta_07_politiche.sh` (round 2 at the time) | `--alternative` 1, 2, 3 and a job from the root | yes |
| 36712 | puntab, cpu04 | `punta_07_politiche.sh` (round 3 at the time) | repetition of nuovo and `--alternative` on the other node (dispersion) | yes |
| 36714 | punta, cpu05 | `manager/bench/cluster/punta_08_grana.sh` (round 1) | piece guidance inside the manager and grain of the split on the hard steps | yes (load 0.13) |
| 36715 | puntab, cpu04 | `punta_03_rete.sh` | **test net on the final code: green** | no |
| 36716 | puntab, cpu04 | `manager/bench/cluster/punta_06_alti.sh` (grains 32 and 256, chain 4) | reach: 20 and 22 pieces, 20–25 minutes | yes (load 0.02) |
| 36717 | punta, cpu05 | `punta_08_grana.sh` (round 2) | coarse grain without piece guidance | yes |
| 36719 | punta, cpu05 | `manager/bench/cluster/punta_09_finale.sh` | **final comparison base / finale** | yes (load 1.1) |
| 36722 | puntab, cpu04 | `punta_08_grana.sh` (round 3) | chains of factor 16 and single chain | yes (load 3.7) |
| 36723 | punta, cpu05 | `punta_08_grana.sh` (round 4) | breakdown on P18_0W | yes (load 4.7) |
| 36724 | puntab, cpu04 | `punta_06_alti.sh` (grain 256, chains 16 and 0) | chains at 20 pieces | yes (load 1.7) |

«Load» is the one-minute load average of the node, read at the start of the job; the values
above 1 are the tail of the previous job of the same label, finished one or two
minutes before (the wrapper reported «lavori già presenti sul nodo: 0» at every launch). The jobs
36644 and 36687 cited for `l2` are runs prior to this pass, given in the mandate.

## How to reproduce

From the root of the working copy, with Git Bash, one job per label at a time
(`punta` and `puntab`; the timings must be taken on a node with no other jobs, the counts need not):

```sh
W="scripts/cluster/sol_job.sh"
D="solver manager core egdb egdb_raw verify ref corpus scripts docs"
# 1. binari di partenza (verificatore, egdb_tool, risolutore com'era prima) e diagnosi:
#    da lanciare sul codice di partenza, vedi sotto
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 60 190 solver/cluster_jobs/punta_01_diagnosi.sh $D
# 2. rete completa dei test sul codice della copia di lavoro (verdetto: RETE VERDE)
SOL_FULLDB=1 SOL_HOST=cpu04 $W puntab 28 120 190 solver/cluster_jobs/punta_03_rete.sh $D
# 3. prima / dopo finale (sezione 7): mini-pilota, l2, scala
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 115 190 manager/bench/cluster/punta_09_finale.sh $D
# 4. le misure intermedie
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 80 190 manager/bench/cluster/punta_02_scala_ab.sh $D     # sezione 3
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 110 190 manager/bench/cluster/punta_07_politiche.sh $D   # 4.5 (GIRO=1)
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 115 190 manager/bench/cluster/punta_08_grana.sh $D       # 6.1, 6.3, 7.2 (GIRO=1..4)
SOL_FULLDB=1 SOL_HOST=cpu04 $W puntab 28 105 190 manager/bench/cluster/punta_06_alti.sh $D       # 6.2, 6.3
SOL_FULLDB=1 $W puntab 28 60 190 solver/cluster_jobs/punta_04_pezzi.sh $D                        # 5 (GIRO=1, 2, 3)
SOL_FULLDB=1 $W punta 28 50 150 manager/bench/cluster/punta_05_condivisione.sh $D                # 4.2
```

The scripts with several rounds have at the top a variable `GIRO` that chooses the configurations
(the value left in the file is that of the last launch; the comments say which round
produced which job).

`punta_01_diagnosi.sh` must be run first and **on the starting code** (commit
`984fc63`): it builds in `$BUILD/bin` of the label `punta` the reference solver
`punta-base`, the verifier and `egdb_tool` that the other jobs reuse (the small binaries
stay in `$BUILD/bin` between one job and the next; they are there today). To redo it after the
merge it is enough to launch it from a working copy stopped at that commit. The scripts that do not
use `punta-base` also work on the label `puntab`, with the verifier
built by `punta_03_rete.sh`.

The tables of this document are regenerated from the files reported in `_cluster/`:

```sh
python3 -I -B manager/bench/riassunto_punta.py _cluster/punta/<lavoro>/<cartelle delle corse>
```

`manager/bench/riassunto_punta.py` reads only the JSON summaries written by `minipilota.py`.
Locally (WSL, low priority, at most two workers): build of `solver/`, then
`solver/tests/test_resoconto_leggero.py` with `DAMA_SOLVER_SCALA=0.2`, and
`manager/tests/test_punta.py` with `DAMA_GESTORE_SCALA=0.3` (also with
`DAMA_GESTORE_CREA="--politica pn --finestra 4"` and with the other options of the net modes).

## Files changed

| File | What |
|---|---|
| `solver/src/search.hpp`, `search.cpp` | `Config::resoconto`, `LightReport`, `LightStop`, branch of the light report at the pause point; `--lab-pezzi`, `--lab-pezzi-dn` (piece estimate); external archives (`load_external`, `save_external`, loaded hints) |
| `solver/src/extract.cpp` | `light_child_data` (figli.txt of a light report, read-only) |
| `solver/src/output.cpp` | `LightFiles`, `esito_text`, new lines of `configurazione.txt` (only when the options are used), reading and writing of the archives in `run_job` |
| `solver/src/main.cpp` | options `--resoconto`, `--lab-pezzi`, `--lab-pezzi-dn`, `--lab-pezzi-soglia`, `--archivio-leggi`, `--archivio-scrivi`; light and final session; the continuation signature ignores `--resoconto` |
| `solver/src/instance.hpp`, `instance_dama.cpp` | the quiescence reports the pieces left at the end of the line (only with `--lab-pezzi`) |
| `solver/src/tt.hpp`, `tt.cpp` | `TT::indizi` (list of the INDIZIO entries) |
| `solver/src/flatmap.hpp` | `reserve` (loading of the archives in linear time) |
| `solver/src/selftest.cpp` | checks of the arithmetic of the piece guidance and of the quiescence with the pieces |
| `solver/tests/test_resoconto_leggero.py`, `solver/CMakeLists.txt` | new test `resoconto_leggero` |
| `solver/tests/scala_posizioni.txt`, `scala_tenuta_da_parte.txt` | the ladder from 12 to 24 pieces; the held-out set for the guidance |
| `manager/gestore/config.py` | CONFIG version 4: `perdite`, `resoconto`, `eredita`, `dividi` |
| `manager/gestore/superiore.py` | `punto_fisso_indizi` |
| `manager/gestore/continuo.py` | stop with `PERDE_INDIZIO`; hint from the parent; inheritance (`eredita_per`); `dividi utile`; check of the archives at launch |
| `manager/gestore/principale.py` | options of `crea`; `--resoconto`, `--archivio-*` to the jobs; `ARCHIVIO` line; field 9 of `LAVORO`; stop with `PERDE_INDIZIO` in the wave manager |
| `manager/gestore/registro.py` | line type `ARCHIVIO` |
| `manager/tests/test_punta.py`, `run_all.sh` | new test `punta` |
| `manager/tests/test_interruzioni.py` | kills of the workers with the process stopped (exact check) |
| `manager/tests/test_continuazione.py` | the same scenarios with light report, inheritance and `dividi utile` when `DAMA_GESTORE_CREA` contains them |
| `manager/bench/minipilota_scala.txt`, `minipilota_scala_dure.txt`, `minipilota_scala_lunga.txt`, `riassunto_punta.py`, `condivisione.py` | ladder targets for the manager, tables, measurement of sharing |
| `solver/cluster_jobs/punta_*.sh`, `manager/bench/cluster/punta_*.sh` | cluster jobs |
| `solver/README.md`, `manager/README.md` | new sections |

The folder `_punta/` contains only notes and service scripts of this pass (it is not
part of the delivery and can be deleted); `_cluster/` contains the files reported by the
jobs.
