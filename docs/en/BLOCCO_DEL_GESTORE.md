> English translation of docs/BLOCCO_DEL_GESTORE.md as of commit c3577c1. The Italian original is the authoritative text.

# The manager's stall

17 November 2026. Working copy `dama-blocco`, branch `opus/blocco`, started from `main`
(`5c18f1b`). Changes not committed. Cluster labels `gestore6` (timed runs,
cpu02 empty) and `gestore6b` (counts-only runs, another node). Follows
`docs/LAVORO_SPRECATO.md`: it uses its results, it does not repeat them.

**First increment** (this document): diagnosis, the two remedies (`--consumo stima`,
`--linea dividi`), the trace lines, the tools and the tests. The variants measured
negative for X's alternatives are described here (section 3), but their code is not
in the tree. The clock scaled to the slots (`consumo condivisa`) and the rest of the yardstick
go into the second increment.

## In brief

- **The mechanism.** A node with a single move (forced line) is not split with
  `--dividi utile`: it receives longer and longer attempts, up to a new chain of
  4.1·10⁹ expansions that restarts from zero and lasts more than an hour on one core. With the fixed
  sequence no result decided after that attempt enters the logical state; all
  subsequent jobs have already finished, every useful leaf is marked by one of them, the
  window is not full: the policy decides nothing and 27 slots stay idle (1.3).
- **The three stalls of the pilot are the same mechanism**, as their traces settle (1.1).
  An instrumented reproduction (36982) redoes the same 217 decisions as the pilot and shows
  every detail (1.2).
- **The remedies**, CONFIG version 8 fields, off by default: `--consumo stima` (the
  results are consumed in the order of an estimated finish fixed at the decision:
  sequence still deterministic) and `--linea dividi` (the node of the forced line is
  split together with its only open child).
- **On three stalled targets** (36983, 100 minutes, empty node): AW_23_24_35 closes in
  85.8 minutes, `VALIDO` ("valid"). AB_21_22_10 and SAW_23_24_017 remain open at 100 minutes but without
  stall: 19–24 slots busy until the end, graph growing. AB_21_22_10 closes at
  116 minutes in a counts-only run (37016, `VALIDO`, 1974 jobs).
- **The default does not change**: same jobs and same certificate as the previous manager on
  six targets of the ladder (36993). With the remedies the ladder closes in the same times (±3%).
- **X's alternatives**: trying them one at a time is negative, on its own (it trades waste
  for idle cores and time) and with the splitting of the nodes under the chosen move (it fills the
  slots with discarded run-aheads). None of these rules stays in the code.
- **The `radice` line** in the trace lets an external script recognize "no
  progress for N minutes" (4).
- **Recommended configuration for the pilots**: that of CATENA_UNICA §5 plus
  `crea --consumo stima --linea dividi` (6).

## 1. The mechanism of the stall

### 1.1 The pilot's traces

The night pilot (`dama-uscite`, jobs 36947, 36957, 36962) kept for every
target the ledger, the trace and the list of decisions. The pilot's manager is
that of `main` before the previous pass; the differences touch memory, book and
accounting, not the decisions (`diff` of `continuo.py`, and 1.2). The tool
`manager/bench/blocco_diagnosi.py` reads ledger and trace and says who is at the head of the
fixed sequence, what it is waiting for and where it sits in the graph.

The three stalled runs have the same shape.

| | AB_21_22_10 (36947) | AW_23_24_35 (36957) | SAW_23_24_017 (36962) |
|---|---|---|---|
| jobs decided / with outcome / consumed | 217 / 216 / 150 | 151 / 150 / 113 | 169 / 168 / 92 |
| last decision and last consumption | 2934 s (49 min) | 2818 s (47 min) | 3018 s (50 min) |
| job at the head (c+1) | no. 151 | no. 114 | no. 93 |
| budget of the head | 4.096·10⁹ = 16 × budget_max | 4.096·10⁹ = 16 × | 4.096·10⁹ = 16 × |
| attempt, chain | 5th, new chain (table 1.6·10¹⁰, no predecessor) | 13th, new chain | 5th, new chain |
| attempts before | 256 M, 512 M, 1 G, 2 G (the last three one chain) | 1 M … 256 M, 512 M, 1 G, 2 G | 256 M, 512 M, 1 G, 2 G |
| depth of the node | 4 (OR, X moves) | 2 (OR) | 3 (AND, the opponent moves) |
| jobs after the head, already finished | 66 | 37 | 76 |
| of which on X's alternatives | 48 | 0 | 76 |
| of which on opponent replies that are all needed | 18 | 37 | 0 |
| window occupied (n − c) | 67 of 168 | 38 of 168 | 77 of 168 |
| slots busy from the 80th minute | 1.0 | 1.0 (from the 60th) | 1.0 (from the 70th) |

Reading, the same for all three:

- The head of the sequence is an attempt of 4.1·10⁹ expansions, sixteen times the maximum
  budget. It starts from scratch: the previous chain ended at 2.048·10⁹, and beyond the ceiling
  chains have factor 4. On one core it lasts more than an hour.
- The node was lengthened and not split. The attempt of 2.048·10⁹ exceeds 1.024·10⁹
  (budget_max·g²): the convergence rule (GESTORE_PER_IL_PILOTA 2.3) can no longer
  lengthen it. Only the rule of `--dividi utile` remains: fewer than two open children
  in the last report, and then the node is lengthened without limit.
- All the jobs decided after the head already have their outcome. None can be consumed
  before the head. The window is not full (38–77 of 168).
- After the last consumption the manager decides nothing more. The run-aheads continue for a
  while the chains of the finished jobs, up to the end of their chain. Then only one
  worker remains.

The final stall is the last step of a staircase. Every five minutes, who is at the head of the
sequence and how many jobs after it already have their outcome (AB_21_22_10):

| minute | decided | consumed | head: budget | jobs after the head already finished |
|---:|---:|---:|---|---:|
| 10 | 19 | 9 | 256 M (the node of the forced line, 1st attempt) | 9 |
| 20 | 44 | 28 | 512 M (same node) | 7 |
| 30 | 91 | 44 | 1 G (same node) | 25 |
| 40 | 150 | 91 | 2 G (same node) | 24 |
| 50–100 | 217 | 150 | 4 G (same node, new chain) | 10 → 66 |

From the tenth minute the logical machine waits, one after the other, for the attempts of the same
node; every attempt doubles, so every wait is longer than the previous one. On
AW_23_24_35 and SAW_23_24_017 the staircase is the same (512 M at the 10th–15th minute, 1 G at the 20th–25th,
2 G at the 30th–35th, 4 G from the 47th–50th).

The coordinator reports two other cases from the pilot on the minimum-cost skeleton:
SAW_21_22_044 (22 pieces) stalled for 180 minutes with one core working, graph of 11 nodes, 8
closed, decisions from 60 to 63; SAB_21_22_117 advancing in jerks with long waits on one
core. They look like the same mechanism; I have neither analysed nor measured them.

### 1.2 The instrumented reproduction (job 36982)

AB_21_22_10, recommended configuration (F off), 28 workers, cpu02 empty (load
at start 0.06), 75 minutes, accounting and diagnosis on (`gestore6_01_diagnosi.sh`). The
trace carries the new lines `radice`, `nessun_passo`, `diag_foglia`, `motivo_oltre`
(section 4). Every 3 minutes `dama_gestore stato`; at the end the `figli.txt` of all the jobs.

**Same run as the pilot.** The 217 decisions are identical, one by one, to those of
pilot 36947 (code of this pass against the pilot's code). The last decision
is at 2926 s, against 2934 s.

**The job at the head.** No. 151, node `B:W9,15,18,23,26,27,29,30,31,32:B1,2,3,4,6,7,10,11,17`,
depth 4, OR (X moves). Attempt 5, budget 4.096·10⁹ (16 times budget_max), table
1.6·10¹⁰, no predecessor: it restarts from zero. Launched at 2926 s; at 4501 s (end of the
run) it has not finished.

**Why lengthened and not split.** The `motivo_oltre` lines (1001 s and 2926 s): converges 0,
open children 1, states of the children `APERTO:1`. The node has **a single move** (a compulsory
capture). Its only child `W:W9,18,23,26,27,29,30,31,32:B1,2,3,4,6,7,10,17,20` receives
all the expansions of the job (255 999 999 out of 256 M, then 2 047 999 999 out of 2 048 M), with
pn 575 and dn 162 in both reports. With `--dividi utile` a node with fewer than two open
children is lengthened without limit: splitting it would give the same work to the only child. This way,
however, the whole search under that child stays in a single job, which doubles at every
attempt.

**What the 27 slots are waiting for.** The last `nessun_passo` line (3624 s): c = 150, n = 217,
window full 0 (67 of 168), head without outcome, 66 results waiting. The 71 relevant
leaves of the graph: 66 marked by a job decided and already finished but not consumed, 1 by the
running job (the head), 4 skipped by the descent (numbers (∞, 1): X's moves that the
database gives as lost, useless under a still provable OR node). None free.
So it is not the window; it is not memory (no decided job waits for admission:
all 216 have their outcome); it is not the run-ahead rules (they took the chains of the
finished jobs to their end, then had nothing more to run ahead: slots busy
22 → 10 → 5 between the 50th and the 75th minute). It is the fixed order of consumption: until the head is
consumed no later result enters the logical state, and every useful leaf already
has a job in flight.

**The open nodes.** In this run 71 open, all relevant; 33 nodes proved, 14
split. None is worth a job because each already has one, decided and finished, waiting for its
turn. In the pilot runs with more nodes the shape is the same (table 1.1).

**Physical accounting (open run, complete).** 36.22·10⁹ expansions: discarded run-aheads
13.18·10⁹; before the split 3.07·10⁹; the rest (19.97·10⁹) is "other" because without
closure there is no proof to attribute it to.

### 1.3 The mechanism in two sentences

A node with a single move (forced line) is never split with `--dividi utile`:
it receives longer and longer attempts (256 M, 512 M, 1 G, 2 G, then a new chain of 4.1 G
that restarts from zero and lasts more than an hour on one core), and with the fixed sequence the logical
machine waits for each of them before consuming any result decided afterwards. While
the last one runs, all the jobs decided after it have already finished but cannot be consumed,
every useful leaf of the graph is marked by one of them and the window is not full: the
policy decides nothing and 27 slots stay idle.

## 2. The remedies

Each remedy is a CONFIG version 8 field, off by default. A version 8 file
carries all the fields of the earlier versions (`libro -`, `catena_unica no`, `ferma_anticipi no`
when they are off) and the lines `consumo` and `linea`. Files of versions 1–7 are written and
read as before: without the new options `crea` writes the same CONFIG, byte for byte.

### 2.1 Consumption by estimated finish (`crea --consumo stima`)

**What changes.** With the fixed sequence results are consumed in the order of the
decisions. With `--consumo stima` they are consumed in the order of an estimated finish, fixed
when the job is decided:

    V(lavoro) = V(ultimo lavoro consumato) + espansioni che il lavoro aggiunge

The expansions added are the budget, minus the budget of the job it continues (same
chain). On equal V the order of the decisions applies. The logical machine waits for the job
with the smallest V, not the oldest. It is the sequence of a computer with one core per
job, all at the same speed: a long job decided early does not hold back the short jobs
decided after it. Jobs still start in the order of the decisions: the long one
starts at once and is consumed late.

**What stays the same.** V depends only on the ledger: budget, predecessor and number of
results consumed when the step was decided (the `PASSO k c` line). The state keeps
for every job the `c` of its step (`Stato.c_lavoro`, in the snapshots too). On
resumption the machine redoes the same interleaving of decisions and consumptions. The
guarantees of the fixed sequence therefore hold: jobs decided, facts used and root certificate are a
function of CONFIG and of the workers' results; they do not depend on P, on timing,
on the order of arrival, on interruptions; a continued run is equal to a run from
scratch. Only which deterministic sequence is followed changes: they are different jobs from
version 7, which is why it is a CONFIG field. Check on the cluster: the 1720 decisions of
AB_21_22_10 in 36983 (cpu02) are exactly the first 1720 of run 37016 (cpu04,
another time, 1974 decisions up to closure).

**What it does not do.** It does not remove every wait: if the job with the minimum V has not finished,
the machine waits. But it waits for it only when, in the model, it should have finished.
The model counts one core per job: with 168 jobs in flight on 28 cores the clock runs more
slowly than real time (2.3).

### 2.2 Forced line split (`crea --linea dividi`)

**What changes.** With `--dividi utile` a node at the maximum budget, not solved, with fewer
than two open children in the last report, receives a longer attempt, without limit. With
`--linea dividi`, if the open child is exactly one and the node does not converge, the node
is split together with that child, in the same step: the children of the node and the
children of the open child enter G. The open child becomes internal; its children are leaves and
receive jobs in parallel. If the open child is already a node of G (transposition) only the node
is split. The children already decided in the report enter as facts through their
certificates, as in every split. Trace: `linea_forzata <nodo> <figlio> <nipoti>`.

**What stays the same.** It is a rule on the logical state (report of the last consumed
attempt), like `--dividi utile`: determinism, resumption and certificates as before. The
jobs decided change, so it is a CONFIG field. It requires `--dividi utile`.

### 2.3 The three stalled targets (jobs 36983 and 37016)

36983: cpu02, no other job, load at start 0.70. Recommended configuration plus
`--consumo stima --linea dividi` ("SL"), 100 minutes per target as in the pilot,
accounting on (`gestore6_02_rimedi.sh`). One run per target: it is not an interval.

| Target | Pilot (recommended) | SL: outcome | minutes | physical expansions | jobs decided | nodes proved | slots busy (mean per 5 min, from the 15th to the 95th) | two-level splits |
|---|---|---|---:|---:|---:|---:|---:|---:|
| AW_23_24_35 | stalled from the 47th minute, open at 100 (> 1.5·10¹⁰) | **NON_PERDE, `VALIDO`** in the folder with only the closure (27 certificates) | **85.8** | 7.00·10¹⁰ | 1183 | 108 | 19–24 | 22 |
| AB_21_22_10 | stalled from the 49th, open at 100 (> 3.6·10¹⁰) | open | 100 | 7.79·10¹⁰ | 1720 | 294 | 20–24 | 10 |
| SAW_23_24_017 | stalled from the 50th, open at 100 (> 2.9·10¹⁰) | open | 100 | 7.95·10¹⁰ | 1230 | 98 | 18–24 | 16 |

The stall is gone: in all three runs the slots stay busy until the end and
the graph grows. One target out of three closes within 100 minutes. The other two remain
open but moving: by the pilot's rule "open and moving", to be continued.

**AB_21_22_10 with more time: counts only (37016).** Same configuration, label
`gestore6b`, cpu04 (empty at submission, load not checked during the run), limit
200 minutes. **It closes: NON_PERDE ("does not lose"), `VALIDO`** in the folder with only the closure (20
certificates), 1974 jobs decided, 9.09·10¹⁰ physical expansions, at 6978 s (116 minutes).
These minutes are not a proper time measurement (node not guaranteed empty, no
alternation); the jobs decided, the verdict and the certificate do not depend on load.
Accounting: producers of the proof 0.51·10⁹, IGNOTO ("unknown") prefixes on the proof 0.51·10⁹, before
the split 23.66·10⁹, X's alternatives 57.92·10⁹, discarded run-aheads 8.30·10⁹.
SAW_23_24_017 in the same run: in progress at the time of writing (second increment).

Accounting of AW_23_24_35 (36983, closed, complete): producers of the proof 1.25·10⁹,
IGNOTO prefixes on the proof 0.71·10⁹, before the split 15.29·10⁹, X's alternatives
34.83·10⁹, discarded run-aheads 17.88·10⁹. More than half of the work remains on X's
alternatives, as on L20 (LAVORO_SPRECATO).

**What limits now.** At the end of AB and SAW in 36983 the window is full (168 of 168) and
135–157 jobs already have their outcome without being consumed; 123 leaves of SAW are free but
nothing can be decided. The estimated clock advances more slowly than real time (one core per
job in the model, 28 real cores for 168 jobs in flight). A job of 1.024·10⁹ of AB,
finished at the 34th minute, at the 100th had not yet been consumed. It is the next limit, not a stall:
the slots stay full. The clock scaled to the slots is measured in the second increment.

### 2.4 The default does not change; SL on the ladder (job 36993)

cpu02, no other job, load at start between 1.3 and 12 (tail of the previous run
of the same job; the scripts wait for load ≤ 27). Accounting on. For every
target, in this order: V0 = manager frozen before this pass
(`gestore6_base.tar`, `git archive` of `main`), B1 = this manager, recommended
configuration, then SL (and U, SLU: section 3). One run per variant.

**Identity of the default: green on six targets.** V0 and B1 decide the same list of
jobs and give the same root certificate, `VALIDO` in the folder with only the
closure: L20_4_B 240 jobs, P14_0W 153, P16_0W 99, P16_1B 119, P18_4W 175, P18_0W 195
(lines `CONFRONTO ... VERDE` of the job). The reproduction 36982 too has the 217 decisions
of the pilot. These identities are counts: they do not depend on load.

| Target | V0 s | B1 s | SL s | jobs B1 / SL | phys. exp. M B1 / SL | free slots B1 / SL |
|---|---:|---:|---:|---|---|---|
| L20_4_B | 129 | 130 | 130 | 240 / 240 | 1430 / 1417 | 29% / 29% |
| P14_0W | 442 | 442 | 444 | 153 / 159 | 4376 / 4425 | 41% / 40% |
| P16_0W | 171 | 177 | 179 | 99 / 99 | 981 / 987 | 66% / 66% |
| P16_1B | 127 | 126 | 128 | 119 / 119 | 617 / 619 | 71% / 70% |
| P18_4W | 161 | 159 | 160 | 175 / 175 | 1124 / 1132 | 52% / 53% |
| P18_0W | 83 | 87 | 83 | 195 / 195 | 941 / 910 | 26% / 26% |

SL closes everything, certificates `VALIDO`, times within ±3% of B1. One run per variant does not
give an interval; the difference between V0 and B1, which run the same jobs, is of the same
order (up to 3.5% on P16_0W). SL decides the same list as B1 on five targets out of six;
on P14_0W the first 152 decisions coincide and then there is a two-level split (159
jobs). On the ladder SL neither gains nor loses.

## 3. X's alternatives

The variants below are measured and negative: their code is not in this increment
(a copy is kept outside the tree for the second).

### 3.1 One at a time (`--alternative una`, job 36993)

Rule: where X moves and the position is still provable, the descent enters the moves
in the order of the numbers, and passes to the next only when all the previous ones have
received budget_max expansions in their subtree (consumed jobs) or are decided. It is
different from the `K alternative` of PUNTA_MOTORE 4.6 (always and only the K best): here the
number of open moves grows with the work spent. U = recommended + `--alternative una`;
SLU = U + SL. Limit 12 minutes.

| Target | B1 s / exp. M / free slots | U | SLU |
|---|---|---|---|
| L20_4_B | 130 / 1430 / 29% | open at 720 s / 2855 / 79% | 393 / 2653 / 62% |
| P14_0W | 442 / 4376 / 41% | open / 4583 / 62% | open / 5118 / 57% |
| P16_0W | 177 / 981 / 66% | open / 2127 / 85% | 447 / 2211 / 74% |
| P16_1B | 126 / 617 / 71% | 249 / 998 / 78% | 248 / 998 / 78% |
| P18_4W | 159 / 1124 / 52% | 186 / 1149 / 58% | 183 / 1146 / 58% |
| P18_0W | 87 / 941 / 26% | 165 / 1484 / 43% | 169 / 1499 / 44% |

Worse everywhere, in time and in expansions. X's alternatives drop (L20: from 1309 M to
0–311 M), but the work does not disappear: it becomes discarded run-aheads (L20: from 52 M to 2016–2266 M)
and idle slots (from 29% to 62–79%). The chains of the blocked moves run ahead
in the run-ahead up to the end of the chain and are then thrown away, while the chosen move is not
enough to fill 28 slots. It is the shift between categories that the yardstick must reject, plus
lost time. Trying X's moves one at a time is only half a policy: on its own it
trades waste for idle cores.

### 3.2 The cores freed at the chosen move (`--alternative riserva`, job 37014, partial)

Direction from the person in charge after 36993: the gain must be sought in giving useful work to the
freed cores, not in removing the alternatives. Rule: like `una`, but when no
necessary leaf is free the most-proving leaf with a job in flight under
the chosen moves is split (its children are all needed); only if nothing can be split does the descent
take X's other moves. The condition "no free leaf" belongs to the logical state: the
sequence remains deterministic.

Result on L20_4_B (12 minutes), with SL: **does not close**; 2179 jobs decided, 1442
reserve splits, 8.53·10⁹ expansions of which 7.94·10⁹ discarded run-aheads, free slots
21%. The same with the scaled clock: does not close. The slots fill up, but with useless
work: splitting a node that has a job in flight makes useless the chain of that job,
which the run-ahead was carrying forward. Negative. The rest of the ladder of 37014 goes into the
second increment.

Four negative variants so far (U, SLU, SLR, SCR). Today's parallel alternatives
remain.

## 4. The `radice` line in the trace

On every new logical state that the machine evaluates, the first one and the one that closes the root
included, the trace receives:

    <s> radice <pn> <dn> <aperti> <aperti rilevanti> <dimostrati> <confutati> <divisi> <c> <n>

pn and dn are those of the root (`inf` if infinite), computed by `politica.numeri` as
for the choice of the job. "Dimostrati" (proved) and "confutati" (refuted) count the nodes of G in the fixed points;
"divisi" (split) the internal nodes; c and n the jobs consumed and decided. On the same state the numbers do not
change and the line is not repeated. In 36982 the root's pn goes down from 110 554 (617 s) to 575
(1596 s) to 59 (2926 s), then no new line until the end (4501 s).

**How to read it from outside.** The first column is in seconds from the manager's start; the
`inizio` line carries the absolute time (epoch) of the start. It is enough:

    ultimo = secondi dell'ultima riga `radice` completa (0 se non ce ne sono)
    fermo da = ora − (epoch della riga `inizio` + ultimo)

A new line comes out at every change of the logical state: consumption of a result, new
fact, split, exhausted node; also with the window full. A decision that launches a
job without splitting does not change the evaluated state and gives no line. **Every run writes
at least one line**: the first evaluation, before any decision. Even a root closed
by the initial wave, without any job (the abstract graph of seed 7 in the test), writes
its line, with the root decided. In a closed run the last line has pn 0 (NON_PERDE) or dn 0
(PERDE ("loses")). A watchdog that arms itself at the first line therefore always arms, within the first
evaluation after start (or resumption). "No `radice` line for N
minutes" means "no change of the logical state for N minutes": the stall of 1.3.
In run 36982 the last line is at 2926 s: with N = 20 the stall is recognized at the 69th
minute instead of the 100th. There is no need to read anything else or redo the logical machine. An
incomplete line at the end of the file (write in progress) must be ignored. With several `esegui` in the same
trace the last `inizio` line applies.

Alongside: `nessun_passo` (the policy finds no step and waits: head, results
waiting, reason for every relevant leaf), `motivo_oltre` (why a node at the ceiling is
lengthened), `linea_forzata`, `diag_foglia` (one line per leaf, only with
`DAMA_GESTORE_DIAGNOSI=1`). List of the fields in `manager/gestore/traccia.py`.

**No effect on the decisions.** The lines come out only with `--traccia`; the trace is
never synced nor reread. The functions are read-only on the logical state.
`manager/tests/test_blocco.py`, part 1: on abstract graphs (pn, continuation, run-ahead,
`dividi` always and useful) same jobs decided and same certificate without trace, with
trace, with trace and diagnosis; no file of the state folder names these events;
well-formed lines (c ≤ n, c non-decreasing, numbers ≥ 1 or `inf`, no repeated line).
On a long real case: run 36982 (with trace and diagnosis) has the same 217 decisions
as pilot 36947 (without the new lines). Runs 36982–37016 have the first version of the
line, emitted only when the policy looks for a step: a run closed by the initial wave did not
write any (the net 37050 found it: "nessuna riga radice" on the graph of seed 7,
zero jobs decided). Now the line comes out at every evaluated state; same function, trace only;
the test requires at least one line per run and the root decided in the last line of a closed
run.

In the test, the "two-level splits" counter is printed only for the scenarios with
`--linea dividi` (before it also appeared, at 0, for the `stima` scenarios, which do not use it). At
full scale (37050) the `linea` scenarios made 26 two-level splits and the
`entrambi` ones 15, with all variants equal to the reference: sessions, run-ahead and not,
minimum memory, abandonments, one process, kills of the manager and of the workers with resumption.

## 5. What each mode guarantees

| Mode | Jobs decided and root certificate | Continued run = run from scratch | Outcome |
|---|---|---|---|
| `sequenza fissa`, `consumo decisione` (default) | function of CONFIG and of the results | yes | that of the checked proof |
| `sequenza fissa`, `consumo stima` | function of CONFIG and of the results (another sequence) | yes | as above |
| `sequenza libera` (existing) | depend on the order of arrival | no: valid state, not the same | the same outcome, certificate possibly different |

`--linea dividi` is a rule of the logical state and applies in every mode. In every mode the
root certificate is checked in full by the verifier: correctness does not
depend on the order. I have not added a mode that consumes in order of arrival: it already exists
(`sequenza libera`) and gives up reproducibility; `consumo stima` removes the stall
without giving it up.

## 6. Recommended configuration for the pilots

```
dama_gestore crea <stato> --fen <posizione> --obiettivo <X> --politica pn --finestra 168 \
    --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile \
    --consumo stima --linea dividi \
    --budget <B0> --budget-max <256·B0> \
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" ...
dama_gestore esegui <stato> --esecutore servizio --processi 28 --sessioni 400 --istantanea 20000 \
    --memoria-gb 160 --anticipa si --gestione-sessioni costo --traccia <file>
```

That is CATENA_UNICA §5 plus `--consumo stima --linea dividi`; F (`--ferma-anticipi`) off,
as in the previous pass. Measurements in favour: AW_23_24_35 closed in 85.8 minutes instead of
stalled; AB_21_22_10 closed (116 minutes, counts only); no stall in the three targets; the
ladder from 14 to 20 pieces in the same times. Limits: one run per target; the four
regression targets of the pilot (48–79 minutes) and the P20/P22 yardstick are not yet
measured with SL (second increment). With `--traccia` a script can stop a target
after N minutes without `radice` lines (section 4).

## 7. Tried and discarded

- `--alternative una` (3.1): negative, code removed.
- `--alternative riserva` (3.2), with the `stima` clock and with the scaled one: negative
  on L20, code removed from this increment.
- Giving the idle slots to the children of the lengthened node, to be adopted only if the lengthening
  fails: not tried. With exact adoption of the run-ahead the run-ahead work is useful only
  if the machine then decides the very same job; after a failed lengthening the children
  receive budgets from the new report, hence other jobs: it would all be discarded.
  `--linea dividi` removes the lengthening itself.
- Extending the run-ahead beyond the end of the chains (deciding the splits earlier): already
  measured negative in CATENA_UNICA 2.3–2.6 (memory and decided jobs blocked).
  `--consumo stima` lets the new job start by logical means.

## 8. What remains (second increment)

- The clock scaled to the slots (`consumo condivisa`): on L20 one run 119 s against 130,
  1366 M against 1430 M expansions, free slots 26% against 29%; the rest of the ladder in
  37014. It must be measured on the large targets before recommending it.
- SAW_23_24_017 with 200 minutes (37016, in progress).
- The four regression targets of the pilot, B against SL timed on an empty node
  (`gestore6_05_metro.sh`), and the P20_0W/P22_3B yardstick.
- The other cases of the pilot (SAW_21_22_044, SAB_21_22_117).

## 9. Reproduction and tests

Scripts in `manager/bench/cluster/` (Git Bash, root of the copy, one job per label,
`SOL_FULLDB=1 SOL_HOST=cpu02`, folders `solver manager core egdb egdb_raw verify ref corpus
scripts docs tools`; the private lists in `manager/bench/_privati/`, excluded from git):

| Script | Job | Content |
|---|---|---|
| `gestore6_01_diagnosi.sh` (`sol_lungo.sh gestore6 28 100 190`) | 36982 | instrumented reproduction of AB_21_22_10 |
| `gestore6_02_rimedi.sh` (`sol_lungo.sh gestore6 28 330 190`) | 36983 | L20 and the three stalled targets with SL |
| `gestore6_03_scala.sh` (`sol_lungo.sh gestore6 28 200 190`) | 36993 | V0, B1, SL on the ladder and L20 (in 36993 also U, SLU) |
| `gestore6_07_conti.sh` (`sol_lungo.sh gestore6b 28 420 190`, another node) | 37016 | AB and SAW with SL, 200 minutes, counts only |
| `gestore6_05_metro.sh` | — | second increment: B/SL regression and P20/P22 |

`gestore6_comune.sh` is the common part (binaries by digest of the sources in `$BUILD/bin6`,
list, sampling of `stato` every 3 minutes, `figli.txt` of every job at the end).
Analysis: `manager/bench/blocco_diagnosi.py <cartella>` (head of the sequence, history of the
node, slots), `manager/bench/blocco_tabella.py <lavoro>...` (one line per run: outcome,
time, verification, jobs, categories, free slots), `manager/bench/blocco_figli.py`.

**Local tests** (WSL, `nice -n 19`, without database; binaries in `~/dama-build/blocco-*`,
`manager/bench/cluster/gestore6_locale.sh`):

```sh
wsl -e bash -lc "nice -n 19 bash manager/bench/cluster/gestore6_locale.sh"
wsl -e bash -lc "DAMA_GESTORE_SCALA=0.34 bash manager/tests/blocco_locale.sh onde blocco"
wsl -e bash -lc "bash manager/tests/blocco_locale.sh anticipo blocco continuazione catena_unica"
wsl -e bash -lc "bash manager/tests/blocco_locale.sh onde spreco_review spreco_contabilita revisione continuo grafi invarianti interruzioni"
wsl -e bash -lc "bash manager/tests/blocco_locale.sh spreco continuazione"
```

`blocco_locale.sh` is `quick_review.sh` with the `blocco-*` folders. `test_blocco` is in the
default list of `manager/tests/run_all.sh`: in the default mode it runs everything (parts 1
and 2 and the unit tests of CONFIG 8); in the other modes, where parts 2 would repeat
identically, only the unit tests and part 1.

**Complete net** (the coordinator runs it on the final code; I have not run it):

```sh
SOL_FULLDB=1 SOL_HOST=cpu02 bash scripts/cluster/sol_lungo.sh gestore6 28 300 190 \
    manager/bench/cluster/gestore6_04_rete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

`gestore6_04_rete.sh` runs `test_blocco` at full scale, then `gestore5_04_rete.sh` unchanged
(which includes the original net, where `test_blocco` runs in the nine modes); green if
`BLOCCO VERDE` (requires `blocco: OK` and `SPRECO VERDE`).

## Ledger of the jobs

| Job | Label, node | Outcome acquired |
|---|---|---|
| 36982 | gestore6, cpu02, load 0.06 | reproduction of AB: 217 decisions equal to the pilot, stall from the 49th minute, complete diagnosis |
| 36983 | gestore6, cpu02, load 0.70 | SL: L20 closed (131 s), AW_23_24_35 closed (85.8 min, `VALIDO`), AB and SAW open at 100 minutes without stall |
| 36993 | gestore6, cpu02 | identity of the default on six targets; SL neutral on the ladder; U, SLU negative |
| 37014 | gestore6, cpu02 | in progress: SLR, SC, SCR on the ladder (SLR and SCR negative on L20; SC promising on L20) |
| 37016 | gestore6b, cpu04 | in progress: AB with SL closed at 116 minutes, `VALIDO` (counts only); SAW in progress |

## Files changed

- `manager/gestore/config.py`: CONFIG version 8 (`consumo`, `linea`).
- `manager/gestore/continuo.py`: consumption by estimated finish (queue, clock, resumption), forced
  line split, trace lines.
- `manager/gestore/principale.py`: `Stato.c_lavoro` (in the snapshots too), options of `crea`.
- `manager/gestore/traccia.py`: list of the new events.
- `manager/tests/test_blocco.py` (new), `manager/tests/run_all.sh` (list),
  `manager/tests/blocco_locale.sh` (new).
- `manager/bench/blocco_diagnosi.py`, `blocco_tabella.py`, `blocco_figli.py` (new).
- `manager/bench/cluster/gestore6_*.sh`, `gestore6_base.tar` (frozen manager).
- `manager/README.md`, this document.

No change in `solver/`, `verify/`, `egdb_raw/`, `core/`, `docs/REGOLE.md`,
`third_party/`, in the cluster scripts.
