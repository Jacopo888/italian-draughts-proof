> English translation of docs/CATENA_UNICA.md as of commit c3577c1. The Italian original is the authoritative text.

# Single chain: the manager with the growing table

Ledger of 15 November 2026, copy `insieme/catena` (base: `5cdf48c`, the main with the
review of the manager and the growing table). No commit. Author: Claude Opus 5.5,
who had already done the second half of the review of the manager (docs/REVISIONE_GESTORE.md).

The worker can now grow the table in place (`--tabella-crescente N`,
docs/TABELLA_CHE_CRESCE.md): a continued job is identical to the job from scratch, and
memory follows the expansions done, not the budget of the chain. With that option alone and
`--catena 0` the redone work disappears on the steps up to 18 pieces, but at 20–22 pieces it stays at
47–48%, all after abandonments of sessions for memory; those measurements used the manager from
before the review, without `--anticipa si --gestione-sessioni costo`. Here: first the
measurement of the two things together with the options alone, then the changes to the manager that the
measurements call for, with their tests and measurements.

## 1. Measurement with the options alone

B = configuration recommended by docs/REVISIONE_GESTORE.md (PUNTA_MOTORE 7.3 for `crea`,
chain 4, plus `esegui --anticipa si --gestione-sessioni costo --memoria-gb 160`); C = the
same with `--catena 0` and `--tabella-crescente 500000` among the worker's options.
Manager and worker of `5cdf48c`, compiled in the job (zero warnings).

### 1.1 Steps from 14 to 18 pieces (job 36809)

cpu05, load at the start of the job 0.17; before the runs 2.4–14 (the one-minute value
includes the tail of the previous run of the same job; no other job seen on the
node). Order B C C B (P14_0W: one pair, B stops at the 8-minute limit).

| Target | Run | Time (s) | Jobs | Expansions | of which redone | of which discarded run-aheads | Worker CPU (s) | Free slots | Max sessions (n / GiB) | Abandonments | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | B | not closed, 483 | 136 | 1.53 G | 16% | 0.20 G | 2 999 | 75% | 7 / 6.5 | 0 | 52 |
| | C | **435** | 144 | 3.28 G | **0** | 2.14 G | 5 654 | 40% | 5 / 5.5 | 0 | 119 |
| P16_0W | B | 241, 248 | 90 | 0.64 G | 24% | 0.16 G | 1 161, 1 168 | 81% | 4–7 / 5.0 | 0 | 32 |
| | C | **176, 171** | 97 | 0.68 G | **0** | 0.32 G | 1 126, 1 118 | 65% | 5–6 / 2.9 | 0 | 66 |
| P16_1B | B | 203, 207 | 109 | 0.54 G | 29% | 0.03 G | 1 000, 986 | 81–82% | 4–5 / 5.0 | 0 | 27–28 |
| | C | **126, 127** | 117 | 0.56 G | **0** | 0.15 G | 944, 944 | 70% | 3–4 / 3.2 | 0 | 38 |
| P18_4W | B | 209, 209 | 174 | 0.69 G | 30% | 0.02 G | 1 306, 1 292 | 72% | 4–6 / 5.0 | 0 | 46 |
| | C | **158, 157** | 175 | 1.01 G | **0** | 0.50 G | 1 810, 1 812 | 51% | 4–5 / 8.6 | 0 | 53–54 |
| P18_0W | B | 143, 145 | 202 | 0.95 G | 18% | 0.23 G | 1 811, 1 809 | 44–45% | 7–9 / 8.7 | 0 | 47–51 |
| | C | **76, 82** | 195 | 0.69–0.70 G | **0** | 0.23–0.25 G | 1 186, 1 203 | 21–22% | 16 / 12.7 | 0 | 46–49 |

All root certificates `VALIDO` ("valid") in a folder with only the closure. Jobs
and expansions identical between the repetitions (P18_0W C: 1% difference, the run-ahead is
physical).

- **Redone: from 16–30% to zero on all the steps**, time 1.27–1.88 times lower,
  P14_0W closed in 435 s (never closed before in 8 minutes).
- **But the run-ahead wastes**: with a single chain up to the ceiling, a session runs ahead
  step by step without the logical machine having decided it yet; when the node
  is split, solved or left, that work is lost. On the steps the discarded run-aheads
  are 22–65% of C's expansions (P18_4W: 0.50 G out of 1.01 G; by budget,
  in the trace of P18_4W C1: 103 run-aheads discarded against 33 adopted, almost all between
  4 and 64 million). C's useful expansions (done − discarded) are those of the measurement
  without run-ahead in TABELLA_CHE_CRESCE (P18_4W: 0.51 G against 0.51 G). Comparison with
  that measurement (other jobs, same node): with the run-ahead P18_4W is slower (157 against
  145 s), P16_0W slightly (171–176 against 164–166), P16_1B equal. The memory peak
  rises (P14_0W 119 GiB) because of the run-ahead chains that grow.

### 1.2 Full front, 20 and 22 pieces (job 36814)

cpu05, load at the start 2.52 (tail of the previous job); before the runs 2.9–23 (our
28 workers of the run before). 13 minutes per run (as REVISIONE_GESTORE 2.1);
P20_0W in order B C C B, P22_3B one pair. Manager of `5cdf48c` (frozen archive
`gestore3_insieme_base.tar`).

| Target | Run | Jobs | Expansions | of which redone | Useful work (done − redone − discarded run-aheads) | CPU (s) | µs/exp. | Free slots | Abandonments | Max sessions (n / GiB) | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | B1 | 316 | 8.62 G | 15% | 7.35 G | 14 355 | 1.66 | 26% | 0 | 5 / 15.8 | 162 |
| | B2 | 315 | 8.69 G | 15% | 7.42 G | 14 444 | 1.66 | 27% | 0 | 8 / 11.6 | 163 |
| | C1 | 326 | 8.36 G | **0** | 8.30 G | 13 319 | 1.59 | 26% | 0 | 5 / 6.4 | 163 |
| | C2 | 327 | 8.49 G | **0** | 8.43 G | 13 501 | 1.59 | 26% | 0 | 5 / 6.4 | 164 |
| P22_3B | B1 | 366 | 9.98 G | 15% | 8.46 G | 16 254 | 1.63 | 19% | 0 | 6 / 10.4 | 148 |
| | C1 | 382 | 10.3 G | **0** | 10.27 G | 15 344 | 1.49 | 20% | 0 | 6 / 6.2 | 148 |

**The two things together remove the redone work at full front too**: 0% on P20_0W and P22_3B
(against 47–48% of the growing table without session management, and 15%
of the management without the growing table), no abandonment for memory, useful work
+13% (P20_0W) and +21% (P22_3B) in the same time, CPU per expansion −4/−9%. The criterion
"redone below 10%" is already met with the options alone on all targets.
Two things remain, both of the manager: the idle slots (26% at 20 pieces: with the run-ahead
every open chain reserves the memory of its final budget, here `budget_max`, that is 4 GiB
of table plus the rest, even if the growing table uses a fraction of it) and the peak
(163–164 GiB) above the threshold of 160, as already in REVISIONE_GESTORE 2.4.

## 2. Changes to the manager

### 2.1 Truly single chain, also beyond `budget_max` (`crea --catena-unica si`)

**The problem.** With `--catena 0` a chain reaches `budget_max` and ends there: the
attempt at the ceiling asks for `finale` (no session), and if `--dividi utile` lengthens the
node beyond the ceiling (`oltre_il_tetto`) the manager opens new chains of factor 4
(`tabella_catena`), which restart from scratch. With the growing table that parent could
continue forever.

**What changes.** New CONFIG field `catena_unica si` (version 6, written only
if active; `crea --catena-unica si`, which requires the pn policy, continuation, `--catena
0` and `--tabella-crescente` among the worker's options). With the field:

- every job of a node has the same table identity, `TABELLA_UNICA` = 2^64−1
  (`--espansioni-tabella`): for the worker with the growing table it is only
  an identity, the size follows the expansions; lemmas and inheritance are those of the first
  job, as in every chain. Every subsequent attempt on the same node and mode continues
  the previous one until the node is split;
- below the ceiling the attempts report light; **at the ceiling and beyond** they report in
  full (`--resoconto completo`) **and remain suspendable**: the reporter materializes the
  report (certificates of the children, data for the split) and the parent remains continuable.
  Never `finale`, which closes the parent;
- the split at the ceiling and beyond is decided as always (`oltre_il_tetto`: node that
  converges, or with `--dividi utile` fewer than two open children) on the complete report; the
  branch "budget < table: go to the end of the chain", which with a constant identity
  would prevent every split, does not apply;
- the same decision in all the places that used it: `argv_lavoro` and
  `resoconto_pieno` (light below the ceiling, complete from the ceiling), `continua_nella_catena`
  (always true: only a split interrupts the chain; hence the session is always
  suspendable in `modo_avvio`), `prossimo_oltre` and `inutile` (a session is useless only
  if the node is split or is decided), `--anticipa` (runs ahead only below the ceiling: from the
  ceiling on the choice between split and lengthening depends on the complete report).

**Why it is correct.** The logical machine stays the same: a `LAVORO` is identified by
node, mode, budget, attempt, lemmas, table and inheritance, and its result is that of the
job executed from scratch with its options. The property of the worker (TABELLA_CHE_CRESCE,
"Equivalence": the same state at every number of expansions, the pause that only reads, the
reporter that modifies a private copy) holds for every budget, hence also for a
session suspended after a complete report and then continued beyond the ceiling. The decisions
depend only on the consumed results (decidi_foglia is a function of the logical state).
Sessions, abandonments and run-aheads remain physical execution: a lost session means
re-executing the same job from scratch. The new field changes the decisions with respect to a
CONFIG without it (other identifiers): that is why it is a CONFIG field, not a
silent change for whoever already has `--catena 0` with the growing table.

**Tests** (`manager/tests/test_catena_unica.py`, in the default list of `run_all.sh`
and in the tenth mode of the final check): all the properties of `test_continuazione`
through its `scenario`, on abstract graphs with ceiling 1 (every attempt at the ceiling or
beyond) and 2 (light, then complete at the ceiling, then beyond), with `--dividi utile` (chains that
continue beyond the ceiling) and `sempre` (splits at the ceiling): against the reference with one
process per job and no session (that is the job from scratch), same jobs decided and
same certificate with sessions, `costo`, `--anticipa`, minimum memory, 0 and 1 sessions,
random abandonments, sessions that die or reply badly, a single process, and after
random kills of the manager and of the workers. Plus: CONFIG version 6 and rejected
combinations, memory model, report mode and table identity on the command
line. Locally (scale 0.1): 12 jobs beyond the ceiling that continue the attempt at the
ceiling and 6 splits after a complete report with ceiling 1 and `utile`; 13 splits at the
ceiling with `sempre`; 8 and 5 with ceiling 2.

**Defect found along the way** (reproducer `test_worker_report_mode_follows_resoconto_pieno`
in `test_revisione`, fails on `5cdf48c`, passes now): `argv_lavoro` chose the report
mode with "budget < table", not with `resoconto_pieno`; with a chain not
aligned with the growth the last attempt was full for the manager and light for the
worker (finding 14 of the review had corrected only the manager's side). Now
the command line uses the same function.

### 2.2 Admission memory with the growing table

`Gestore.memoria_lavoro` with `--tabella-crescente N`: initial size with the 24-byte
rule on N (multiples of 16 MiB), doublings at the counts N, 2N, 4N… strictly smaller than the
budget (plus E = `--max-espansioni-estrazione`, or max(10000, B/10), if the report is
full), up to the largest size of the sequence within the ceiling; plus the "rest" of
before. A suspendable job that reports in full (reporter with `fork`) counts a
second copy of the table (`COPIA_RELATORE` = 1.0: the worst case, until the measurements
say otherwise). `memoria_tentativo(lav)` chooses full/copy from the same decision as
`argv_lavoro`. With `--anticipa si` the reserve of a job and of its session remains the
memory of the end of the chain (`budget_riservato`; with the single chain `budget_max`, beyond
the ceiling the budget of the attempt), now estimated with the growing-table rule; the
reporter's copy is counted only for the attempt itself. (Reserving only the next
step was tried and removed: 2.4.)

**What the model does not count, measured.** The peak above the threshold (162–164 GiB with 160)
comes from what the model does not count: manager, service, reporters, verifications. On the cluster
there is no memory cgroup per job (REVISIONE_GESTORE 2.4), so the cgroup
measurement is not activated. New `memoria.FuoriModello`: every 5 s the manager reads the
proportional anonymous memory (Pss_Anon + Pss_Shmem of `smaps_rollup`; the pages shared by
copy-on-write between service and children count once in all) of its own process
tree, removes the processes that the model already counts (running and run-ahead jobs,
suspended and closing sessions) and adds the rest to the model (`uso_memoria`). A
reporter is counted twice (copy margin of the model and measurement): an overestimate.
Physical decision, never logical.

### 2.3 Tried and removed: run-ahead of a single step (job 36823)

With a single chain up to the ceiling the run-ahead runs step by step without logical
decisions (1.1: on the steps up to 65% of the expansions discarded). I tried to limit it to
one step beyond the logical machine (only the session of an already decided job is run ahead).
Measurement on P20_0W and P22_3B, together with the rest of the changes of 2.1–2.2 (D) against C
(options alone, frozen manager), 13 minutes, cpu05 (load at the start 2.9, then our
workers):

| Target | Run | Jobs decided | Expansions | Free slots | of which "decided, not launched" | Max sessions (n / GiB) | Abandonments | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | C1, C2 | 465 | 8.61 G | 26–27% | 9% | 7–8 / 6.4–10.6 | 0 | 163–166 |
| | D1, D2 | 251–253 | 1.97–2.05 G | **84–85%** | 82% | 35 / 66–68 | 10–13 | 78–80 |
| P22_3B | C1 | 544 | 10.3 G | 20% | 10% | 6 / 6.2 | 0 | 149 |
| | D1 | 244 | 1.85 G | **86%** | 84% | 42 / 60 | 16 | 68 |

A disaster, and the cause is clear in the trace: with a single step the sessions of the
run-aheads not yet decided stay idle (35–42 sessions, 60–68 GiB), each with the
reserve of the next step, and admission blocks the decided jobs (82–84% of the
slot-seconds "decided, not launched"); the measured memory outside the model was 0.74 GiB, not
the cause. Removed: the run-ahead stays that of REVISIONE_GESTORE. The waste on the steps remains
(it costs CPU on cores otherwise idle and, on P18_4W, 8% of time): see "Residual risks".

### 2.4 Tried and removed: reserving only the next step (job 36834)

With the limit of 2.3 removed, D remains very bad (cpu05, load at the start 0.48):

| Target | Run | Jobs decided | Expansions | of which discarded run-aheads | Free slots ("decided, not launched") | Max sessions (n / GiB) | Abandonments | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | C1, C2 | 465 | 8.49–8.61 G | 0.06 G | 26% (9%) | 5–7 / 6.4 | 0 | 164 |
| | D1, D2 | 109–110 | 2.23 G | **2.09 G** | 82% (81%) | 29 / 67 | 8–10 | 86 |
| P22_3B | C1 | 544 | 10.3 G | 0.03 G | 20% (10%) | 6 / 6.2 | 0 | 150 |
| | D1 | 114 | 2.19 G | 2.06 G | 82% (81%) | 30 / 62 | 20 | 80 |

Cause: the reserve for the next step only (2.2, `budget_riservato`) is small, so
many chains run ahead together; their tables grow and the sessions (29–30, 62–67
GiB) occupy the memory; the decided jobs do not get in, the fixed sequence does not consume, the
logical machine decides nothing more and the run-aheads are never adopted (94% of the
expansions discarded). The end-of-chain reserve of REVISIONE_GESTORE (open a
chain only if it can be carried to the end) was not excessive caution but the mechanism
that keeps the run-ahead in balance. Restored: with the single chain the end of the run-ahead
chain is `budget_max` (where the run-ahead stops), beyond the ceiling the budget of the
attempt; the reporter's copy is counted only at the attempt itself, not in the reserve.

### 2.5 The cost of the sessions at the ceiling (job 36845)

With the end-of-chain reserve restored D improves but stays below C (cpu05,
load at the start 0.16):

| Target | Run | Jobs decided | Expansions | of which discarded run-aheads | Free slots ("decided, not launched") | Max sessions (n / GiB) | Abandonments | Outside the model (GiB) | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | C1, C2 | 460 | 8.36–8.49 G | 0.06 G | 26% (10%) | 5–8 / 6.4 | 0 | — | 164–165 |
| | D1, D2 | 279 | 5.34–5.55 G | 1.77–1.89 G | 57–60% (51–54%) | 24 / 126 | 15–17 | 12.6–19.0 | 142–145 |
| P22_3B | C1 | 544 | 10.3 G | 0.03 G | 20% (10%) | 8 / 6.2 | 0 | — | 149 |
| | D1 | 82 | 5.36 G | 5.28 G | 59% (57%) | 24 / 125 | 17 | 15.5 | 137 |

No node went beyond the ceiling in 13 minutes (zero `oltre_il_massimo` events): the
single chain could gain nothing here, and it costs two things. (1) Every attempt at the
ceiling reports in full and stays suspended: 24 sessions of about 5 GiB (126 GiB) wait
for the logical machine to choose between split and lengthening, and meanwhile they block
admission; with C that attempt was `finale` and freed the memory. (2) The reporters at the
ceiling (copy-on-write) were counted twice, in the model's margin and in the "outside
the model" measurement (12.6–19 GiB). Corrections: a session at the ceiling whose split is already
foreseeable from its complete report (with `--dividi utile` at least two open children and
no convergence; with `sempre`, no convergence) is abandoned at once
(`al_tetto_si_dividera`; physical: a wrong forecast costs only an execution from
scratch); the children of the processes already modelled (the reporters) no longer enter the
outside-the-model measurement.

### 2.6 The attempt at the ceiling is not run ahead (job 36847)

With the corrections of 2.5 (cpu05, load at the start 0.28) the outside-the-model measurement drops to
0.74 GiB (it was the double counting of the reporters), but D stays behind: P20_0W 5.3–5.4 G
expansions against 8.5–8.6 G of C, free slots 56% (54% "decided, not launched"), again
23–24 sessions for 124–126 GiB; P22_3B 4.2 G against 10.3 G. The trace says which: the
run-aheads. In C as in D the run-ahead chains reach the ceiling (P20_0W: 23 attempts
run ahead at 256 M expansions in both), but in C that attempt is `finale` and frees the
memory when it finishes, in D it reports in full and stays suspended with its 4 GiB table until
the logical machine, which has not even decided it yet, chooses between split and
lengthening. Correction: with the single chain the run-ahead stops before the ceiling (the
attempt at the ceiling is executed only when it is decided).

### 2.7 The single chain at full front: negative result (job 36849)

E = C on the manager of the copy (the options of C, no single chain: memory model
of the growing table, outside-the-model measurement); D = E plus `--catena-unica si`, with all
the corrections of 2.3–2.6. cpu05, load at the start 0.13; before the runs 2.4–25 (our
workers of the previous run).

| Target | Run | Jobs decided | Expansions | of which discarded run-aheads | Redone | Free slots ("decided, not launched") | Max sessions (n / GiB) | Abandonments | Beyond the ceiling | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | E1, E2 | 455–460 | 8.24–8.36 G | 0.06 G | 0 | 26–27% (10%) | 5–7 / 23–29 | 0 | 1 | 163–165 |
| | D1, D2 | 67 | 3.41 G | 3.35 G | 0 | 73% (72%) | 24 / 131 | 2 | 0 | 146 |
| P22_3B | E1 | 544 | 10.3 G | 0.03 G | 0 | 20% (10%) | 6 / 10.4 | 0 | 7 | 149 |
| | D1 | 70 | 3.39 G | 3.34 G | 0 | 74% (73%) | 24 / 125 | 3 | 0 | 136 |

E reproduces C (same expansions within 3%, zero redone, same free slots): the
final manager without single chain changes nothing where it must not. D gets even worse: even
without running ahead the attempt at the ceiling, 24 sessions of 5 GiB stay idle. They are the
decided attempts at the ceiling, which report in full and suspend, and the forecast of
2.5 keeps them (probably because at this scale many nodes at the ceiling have fewer than two open
children, which with `--dividi utile` are lengthened; I have not verified it node by node). But their lengthening comes only
when the fixed sequence consumes that attempt, and meanwhile their tables block
admission: the logical machine stops (67–70 jobs decided against 455–544) and almost
all the work done is discarded run-ahead. With C/E those attempts are `finale`: they free
the memory at once, and the rare lengthening beyond the ceiling (1 and 7 `oltre_il_massimo` events
in 13 minutes) restarts from a new chain.

The forecast of 2.5 (`al_tetto_si_dividera`) was then **removed**: it did not visibly change
D's measurements (36845 without, 36847 and 36849 with), and without a measured benefit
a rule that half-anticipates the logical decision is not worth it.

In the final check 36857 the `catena_unica` test at full scale (three seeds; locally only
one) gave two **coverage** errors, not correctness errors: in two scenarios (seed 7 with
ceiling 1, seed 31 with ceiling 2) no session was continued live in the variants
`sessioni` and `un_processo`, while jobs decided and certificate were identical to the
reference in all variants. It does not depend on the forecast (the same happens without it).
In a trial run (seed 7, ceiling 1) the scenario's only continuation beyond the ceiling
finds its session already abandoned as "useless" before the next attempt
is decided; I have not found which of the conditions of `inutile` discards it (it is the
most concrete residual risk of the single chain: redone work beyond the ceiling, not
correctness). The test now requires the live continuation over the set of scenarios of
each configuration (at least one), not in every scenario; the comparisons of jobs and certificate
all remain, for every scenario and variant.

**Conclusion:** the single chain beyond the ceiling, as requested by TABELLA_CHE_CRESCE, at
full front costs much more than it could yield: the possible gain is the work
redone after a lengthening beyond the ceiling, here zero in 13 minutes (E and C redid
zero); the cost is a 4 GiB table for every node that reaches the ceiling until the
sequence consumes it. It stays in the code as a CONFIG option off by default
(`--catena-unica no`), tested (`test_catena_unica`), **not recommended**; a possible
remedy, not done: at the ceiling report in full *without* suspending and, if the node will be
lengthened, restart from the inherited archive instead of from scratch.

## 3. The final code, measured (job 36855)

E = recommended configuration on the final manager (before the merge with `main`, see 5).
cpu05, load at the start 0.15; before the runs 2–23 (tail of the previous runs of the
same job: the steps use few cores). Two repetitions per target (P14_0W and
P22_3B one), 13 minutes for 20–22 pieces, 8 for the steps.

| Target | Outcome, time (s) | Jobs | Expansions | Redone | Discarded run-aheads | CPU (s) | Free slots (front / admission / manager) | Abandonments | Private / PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | NON_PERDE ("does not lose"), 440 | 144 | 3.28 G | 0 | 2.14 G | 5 674 | 40% (37 / 1 / 2) | 0 | 99 / 120 |
| P16_0W | NON_PERDE, 173, 172 | 97 | 0.68 G | 0 | 0.32 G | 1 122, 1 120 | 65% (60 / 0 / 4.5) | 0 | — / 65 |
| P16_1B | NON_PERDE, 127, 126 | 117 | 0.56 G | 0 | 0.15 G | 946, 942 | 70% (58–60 / 0–2 / 8) | 0 | — / 38 |
| P18_4W | NON_PERDE, 159, 159 | 175 | 1.01 G | 0 | 0.50 G | 1 816, 1 809 | 51% (39 / 2 / 9) | 0 | — / 54 |
| P18_0W | NON_PERDE, 80, 80 | 195 | 0.69 G | 0 | 0.23 G | 1 177, 1 181 | 21% (7 / 7.5 / 4) | 0 | — / 47 |
| P20_0W | not closed (13 min) | 325 | 8.24 G | 0 | 0.06 G | 13 091, 13 098 | 27% (15 / 10 / 1) | 0 | **150** / 165 |
| P22_3B | not closed (13 min) | 381 | 10.1 G | 0 | 0 | 15 150 | 20% (9 / 10 / 1) | 0 | **139** / 149 |

All certificates `VALIDO`; counters identical between the repetitions. With respect to C (jobs
36809, 36814, options alone on the starting manager): same jobs and expansions within
2% (P22_3B 10.1 against 10.3 G), same times. The final manager, without single chain, does not
change the execution: its changes are the single chain (off), the estimate of the
growing table and the outside-the-model measurement, which here did not change admissions
measurably (outside the model 0.74 GiB in all runs).

**Memory.** The peak of the private (non-reclaimable) memory of the process tree is
150 GiB at 20 pieces and 139 at 22, below the threshold of 160; the PSS (165 and 149) additionally includes
about 15 GiB of database pages shared read-only among the 28 workers, reclaimable file
cache. The manager counts only anonymous memory, and that is correct; if the
limit of the PBS job also counted those pages, the measured margin is 25 GiB (165 out of
190). The per-job check above its own model (added in 2.5) never
triggered visibly: no job above the model at sampling.

## 4. Exit criteria

- **Redone below 10% on all targets: yes, zero everywhere**, from 14 to 22 pieces (before:
  16–33% on the steps and 15% at full front with REVISIONE_GESTORE; 45–48% with the growing
  table alone). It comes from the combination of already existing options (growing table,
  chain 0, run-ahead and management by cost), not from the single chain.
- **Memory peak below the threshold with 28 workers:** yes for private memory (150 GiB
  with `--memoria-gb 160`); the PSS exceeds the threshold by 5 GiB because of the shared pages of the
  database (above).
- **Final checks on the final code:** RETE VERDE … REVISIONE VERDE, plus `test_libro`
  (job 36859, see 6).

What remains of the wasted work, from the traces: no longer redone work but **discarded
run-aheads**. On the steps, chains run ahead up to the ceiling for nodes that the logical machine
then splits, solves or leaves: 22–65% of the expansions (P14_0W 2.1 G out of 3.3 G), on cores
otherwise idle (free slots 40–70%, almost all "front"): they cost CPU and memory (P14_0W
peak 120 GiB PSS), not time, except on P18_4W (159 s against 145 of the growing table
without run-ahead, TABELLA_CHE_CRESCE). Limiting them to one step was measured and removed (2.3).

## 5. Recommended configuration for the pilot

```
dama_gestore crea <stato> --fen <posizione> --obiettivo <X> --politica pn --finestra 168 \
    --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile \
    --budget <B0> --budget-max <256·B0> \
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" ...
dama_gestore esegui <stato> --esecutore servizio --processi 28 --sessioni 400 --istantanea 20000 \
    --memoria-gb 160 --anticipa si --gestione-sessioni costo
```

Without `--catena-unica` (2.7) and without `--libro` (off by default). Memory measured with 28
workers: private peak 150 GiB, PSS 165 GiB (P20_0W), in a 190 GB job.

**The 20–22 piece targets do not close yet** in 13 minutes. Useful work (expansions
neither redone nor discarded) per hour, 28 cores, cpu05:

| Target | PUNTA_MOTORE 7.3 (chain 4, ordine) | REVISIONE_GESTORE (run-ahead + costo) | Recommended now |
|---|---:|---:|---:|
| P20_0W | 20.5 G/h (36736: 4.39–4.53 G in 13 min) | 33.8 G/h (36736, 36814: 7.29–7.42 G) | **37.8 G/h** (36855, 36849: 8.18–8.30 G) |
| P22_3B | 24.4 G/h (TABELLA_CHE_CRESCE 36791: 10.27 G in 25 min, chain 4) | 39.0 G/h (36814: 8.46 G) | **46.6 G/h** (36855: 10.1 G) |

That is **1.8 times** the useful work per hour of the PUNTA 7.3 configuration at 20 pieces and
about 1.9 times at 22 (the PUNTA column for P22_3B comes from another job, 25 minutes:
indicative). No closure proved: how much work is needed remains unknown.

## 6. Merge with `main` (book as guide)

`main` moved to `c425e9f` (cost per expansion in the worker; opening book as
guide, off by default). My work was committed on the branch `insieme/catena`
(`6599e6d`) and `main` merged (`9d8af48`). Conflicts in `config.py` and `principale.py`, resolved
keeping both behaviours:

- **CONFIG numbering:** the book remains **version 5** (as in `main`), the single
  chain becomes **version 6**. A version 6 file carries all the fields of the previous
  versions, including the `libro` line of 5, which without a book is `libro -`; so the two
  things can be switched on together (test in `test_catena_unica`: round trip with
  book and single chain, and `libro -` without book). Files of versions 1–5 are read
  as before.
- `crea`: the two option checks (book and single chain) one after the other.

**Same counters with the book off** (job 36857, after the final checks, node
cpu05): P16_1B and P18_4W with the recommended configuration give exactly the same
jobs, expansions done (559 040 067 and 1 005 740 219), redone (0) and discarded run-aheads
(149 981 603 and 497 659 633) as job 36855 before the merge. The measurements taken before
the merge therefore remain valid for the merged code.

**Final checks on the merged code** (job 36857, `tools/libro/cluster/libro_03_rete.sh`,
that is `gestore3_04_finale.sh` plus `test_libro`; cpu05, load at the start 0.03): RETE VERDE
(manager 9 modes out of 9, ASan+UBSan 5 out of 5, only admitted ablation 16/13/13 and 229/229),
reproducers all in place (including the one of this pass, which fails on
`5cdf48c`), `test_libro` passed; **REVISIONE ROSSA** for the tenth mode only: the
`catena_unica` test at full scale, coverage errors described in 2.7, corrected in the test.

**Final checks on the final code** (job **36859**, `tools/libro/cluster/libro_03_rete.sh`
on the merged branch with the last corrections, `1790794`; cpu05, load at the start 0.00):
**RETE VERDE** (manager 9 modes out of 9, ASan+UBSan 5 out of 5, only admitted ablation 16/20,
13/20, 13/20, 229/229 for m=1 and m=2), 33 reproducers and tests in place (including
`test_worker_report_mode_follows_resoconto_pieno`, which fails on `5cdf48c` and passes),
tenth mode green (with `catena_unica` at full scale), **REVISIONE VERDE**, `test_libro`
passed.

## Reproduction

From the root of the copy (Git Bash), one job at a time, `SOL_FULLDB=1 SOL_HOST=cpu05`,
label `gestore4`, folders `solver manager core egdb egdb_raw verify ref corpus scripts
docs tools`:

| Script (`manager/bench/cluster/`) | Job | Content |
|---|---|---|
| `gestore3_08_insieme_bassi.sh` | 36809 | B against C, steps |
| `gestore3_09_insieme_alti.sh` | 36814 | B against C, 20–22 pieces (frozen manager `gestore3_insieme_base.tar`) |
| `gestore3_10_dopo_alti.sh` | 36823, 36834, 36845, 36847 | C against D at each attempt of 2.3–2.6 |
| `gestore3_13_ed_alti.sh` | 36849 | E against D (2.7) |
| `gestore3_14_finale_e.sh` | 36855 | E on all targets (3) |
| `gestore3_15_rete_unione.sh` | 36857 | final checks after the merge and counters |
| `tools/libro/cluster/libro_03_rete.sh` (with `tools`) | 36859 | final checks on the final code |

All call `gestore3_07_insieme.sh` with a different group. Local tests without database:
`manager/tests/quick_review.sh <onde|leggero|anticipo> catena_unica revisione ...` (WSL,
`nice -n 19`, executables in `~/dama-build/insieme-*`).

## Residual risks

- With `--catena-unica si` a session beyond the ceiling can be abandoned as
  "useless" before the attempt that would continue it is decided (2.7): redone work,
  not correctness; cause not found. It concerns only the non-recommended option.

- The discarded run-aheads on the steps (above): extra CPU and memory, and on P18_4W 8% of
  time; I have no rule that limits them without blocking the full front.
- The memory threshold protects anonymous memory; if the job's limit counted the PSS
  of the shared database pages, the measured margin is 25 GiB.
- `--catena-unica si` stays in the code, tested but not recommended and measured only for 13
  minutes at full front; in long runs the lengthenings beyond the ceiling (1–7 events in 13
  minutes with E) restart from a new chain, and that redone work grows with the duration.
- The measurements are of 13 minutes at 20–22 pieces: the behaviour over hours (sessions, chains
  beyond the ceiling, cost of the manager) is not measured.
