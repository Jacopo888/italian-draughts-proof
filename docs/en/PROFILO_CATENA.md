> English translation of docs/PROFILO_CATENA.md as of commit c3577c1. The Italian original is the authoritative text.

# Profile of the whole chain: manager, workers, certificates, verifier

Ledger of 14 November 2026. Measurements only on the cluster, with
`scripts/cluster/sol_job.sh`, label `catena`, one job at a time, node with the
complete 2–10 piece database (`SOL_FULLDB=1`). Code changed: `manager/`
(manager and measurement tools in `manager/bench/`) and, in the solver, a single
new block in `solver/src/main.cpp` (the `servizio` subcommand). No
change to `verify/`, `core/`, `egdb/`, `egdb_raw/`, `solver/src/search.cpp`.

## In brief

- **The mini-pilot** (section 1): the minimal manager with 28 slots on one node,
  the solver in the production build, the trusted verifier and the 2–10
  database, on positions with 12–13 pieces reached by plausible play from the start,
  both goals, with and without `--iniz mobilita`. Fixed set in
  `manager/bench/minipilota*.txt`; everything reproducible (section 11).
- **Before the fixes the node was working at 1%.** With the 10-piece database
  **opening it costs more than working**: 3.2 s and 0.75 GiB of private index
  for every solver process, 4.1 s for every verifier call,
  3.3 s for every manager classification. A job with B0 = 10^5
  expansions searches for 0.2–0.7 s. The manager checked the certificates one at a
  time (4 s each, almost all of it opening the database) inside its loop,
  and meanwhile neither collected nor launched: in the base mini-pilot **1%**
  of the workers' time was search, four goals out of six did not
  close within the limit (3–5 minutes).
- **Fixes** (section 4, all in untrusted code, none changes jobs,
  facts or root certificate — verified: same root certificates,
  byte for byte, in all configurations): workers that are children of a
  process that has already opened the database (`dama_solver servizio`, fork
  server); verifications in the slots and not in the manager loop; children's
  certificates checked only for the nodes of the upper graph; no database for
  certificates that do not use it; composition package reduced to the
  closure; optional early launch of subsequent attempts.
- **Effect** on the base mini-pilot (six goals, same 1 282 jobs):
  all closed in **357 s** instead of 713 s (manager fixes only) and
  instead of "two out of six in 25 minutes" before; slot time of the jobs from
  7 267 to 1 384 s; search from 13% to **69%** of the jobs' time; node
  memory (PSS) from 44 to 28 GiB. Node speed on goals m1–m3
  (expansions divided by the duration of the run): 0.02–0.03 million/s
  before, 0.21–0.34 with the manager fixes only, 0.42–0.63 after.
- **What remains** (section 9, ordered list): (1) **the verifier opens the
  database for every certificate**: now the verifications consume **206%** of the
  jobs' CPU and, since they are on the critical path between one wave and the
  next, they leave 54% of the slots free "between waves" — the fix
  is a service mode in `dama_verify` (trusted code: precise proposal
  in 9.1); (2) zeroing the pages of the 4 GiB table for every
  short job (73% of the jobs' CPU is system time); (3) the barrier
  between waves and attempts that restart from zero (89% of the expansions
  are in IGNOTO ("unknown") jobs repeated or split); (4) the disk: 0.5–1.3 GB and up to
  370 000 files per hour per job, i.e. the `/work` quota in less than a day
  with four jobs: the state must be on the node's local disk or on
  `/beegfs`, with pruning and compression (2–5% of the bytes are kept).
- **Granularity** (section 8): on a goal that a single job solves in
  12 s, the manager with B0 = 10^5 takes 135 s and 45 times the expansions; with
  B0 = 10^4 it does not close in 5 minutes. Long jobs (B0 ≥ 10^6) and more attempts
  before splitting. A 256 MiB table instead of 4 GiB, for short jobs,
  divides the jobs' CPU by three without changing the root certificate.
- Jobs: **36599** (build, unit costs, exploration), **36602** (equivalence
  of `servizio`, mini-pilot before/manager/after), **36604** (large goals,
  granularity, small table, early launch), **36606** (a variant later removed and
  the manager tests), **36609** (the manager tests on the final code, in three
  modes). Job 36601 stopped after the comparison because of a
  false negative of the script (section 4.1).

**Caveat about the load.** In jobs 36602 and 36604 node cpu04 was shared
with a 28-process job of another agent (laboratory, `lab1`): load
30–50 on 112 hardware threads. Each of the two jobs had its own physical cores (the
node has 56), but memory bandwidth and cache are shared: absolute times
are pessimistic by a few tens of percent (in OTTIMIZZAZIONE_RISOLUTORE_3
28 processes ran at 78% of the speed of a single one). The ratios between
configurations are 2–50 times and do not depend on this; the configurations
were measured in sequence in the same job. In job 36599 (unit costs)
the load was 5–13, in 36606 7–22.

## 1. The mini-pilot

**What runs.** For each goal of a list: `dama_gestore crea` (root,
goal, B0, R, D, database 2–10, `--opzioni-lavoratore "--mib-tabella 4096
[--iniz mobilita]"`), then `dama_gestore esegui --processi 28 --traccia ...`
until the root closes or the time limit (then `SIGTERM`: the manager
stops with code 5 and kills the workers). The manager launches the jobs
(`dama_solver risolvi` or the children of `dama_solver servizio`), collects the
folders, checks the certificates with `dama_verify cert --db kingsrow2`,
composes the root certificate and checks it in full. Everything on the node's local
disk (`$SCRATCH`). Tools (`manager/bench/`):

| File | Role |
|---|---|
| `genera_posizioni.py` | candidate positions: seeded games from the initial position with a plausible policy (three plies of material), keeping the quiet positions (no capture for either side) with 11–13 pieces, equal material (±1 piece, ±1 king); 80 games, 84 positions in `candidati.txt` |
| `esplora.py` | each candidate as a single job (10^7 expansions, two goals, two initializations), with CPU and memory per process, and every certificate checked with its cost |
| `minipilota.py` | the mini-pilot: `crea` + `esegui --traccia`, samples every 2 s of memory (RSS, PSS, private, shared from `/proc/<pid>/smaps_rollup` of the manager's process tree), node load and CPU, every 20 s bytes and files of the state folder |
| `analizza.py`, `tabelle.py` | the breakdown: job phases, startup outside the job, verifications, manager phases, free slots and why, repeated and unused work, disk, memory |
| `confronta_servizio.py` | `servizio` against `risolvi`: same files, and the cost of each |

**The positions.** The exploration (job 36599, 336 single jobs, all
1 202 certificates `VALIDO` ("valid")) chose positions that a single job solves with
0.4–2 million expansions, so that with B0 = 10^5–2·10^5 the manager has to
repeat and split, and positions that a 10^7 job does not solve:

| Set | Goals |
|---|---|
| base (`minipilota.txt`) | s1 p072 Black constant B0=10^5 D=1; s2 p072 White mobility B0=10^5 D=1; m1 p052 White constant B0=10^5 D=2; m2 p052 Black mobility B0=10^5 D=2; m3 p016 White constant B0=2·10^5 D=1; m4 p064 White mobility B0=2·10^5 D=1; R = 2 everywhere |
| large (`minipilota_grandi.txt`) | l1 p041 White mobility, l2 p033 White constant, l3 p016 Black mobility; B0 = 10^6, R = 2, D = 2, 15 minutes |
| granularity (`minipilota_granularita.txt`) | m1 with B0 ∈ {10^4, 10^5, 10^6, 10^7}, R ∈ {1, 2, 3}, D ∈ {0, 1, 2, 3} |

The outcomes of the positions in the exploration: of the 336 triples (position,
goal, initialization) 207 NON_PERDE ("does not lose"), 81 PERDE_INDIZIO ("loses, hint"), 48 IGNOTO (11 for
the depth limit, all with the constant initialization). They are balanced
positions: most are drawn for both sides.

**Configurations** (options of `esegui`, same code):

| Name | Options | What it represents |
|---|---|---|
| prima | `--esecutore processo --verifica seriale --figli tutti` | the manager as it was before this work |
| gestore | `--esecutore processo` | only the manager fixes (verifications in the slots, children only for G, no database where not needed) |
| dopo | `--esecutore servizio` | in addition the workers as children of the service that opened the database once |

## 2. Unit costs (job 36599, cpu04, database 2–10 on the node's local disk)

One process at a time, except where stated. "Opening" = everything a process
does before starting the real work.

| Operation | Wall time | CPU (user + system) | Resident memory |
|---|---:|---:|---:|
| `dama_solver risolvi`, 1 expansion, database 2–10 | 3.22 s | 2.25 + 0.96 s | 830 MB, of which 745 MB of private index (`database_indice_byte`) |
| same, database 2–8 | 0.13 s | 0.10 + 0.03 s | 42 MB (index 40 MB) |
| same, without database | 0.02 s | 0.01 s | 5 MB |
| same, table 64 MiB against 4096 MiB | equal | equal | the table is allocated lazily: it costs when the search touches it |
| 28 simultaneous openings (2–10) | 6.05 s for the group | 1.53 + 0.69 s each | 415 MB each |
| `dama_solver classifica`, 1 position, 2–10 | 3.27 s | 2.30 + 0.95 s | 830 MB |
| `dama_verify cert`, 475-byte certificate, 2–10 | 4.1 s | 3.36 + 0.79 s | 394 MB |
| `dama_verify cert`, 1.7 MB certificate (36 037 records) | 4.3 s | 3.54 + 0.78 s | 394 MB |
| 28 simultaneous `dama_verify cert` | 5.25 s for the group | 4.08 + 1.09 s each | 394 MB each |
| `dama_verify converti` of 1.7 MB (read and write, without database) | 0.15 s | 0.14 s | 45 MB |
| `egdb_tool manifesto` (used by `crea`) | 4.0 s | 3.3 + 0.7 s | 430 MB |

Reading: with the 10-piece database **opening costs more than working**, for
the solver as for the verifier. The real check of a certificate
costs about 0.12 s per MB (1.7 MB: 4.3 − 4.1 s), i.e. ~2.4 µs per record;
the rest (4.1 s out of 4.3) is the opening of the database in the trusted reader.

## 3. Where time, CPU and slots go: prima, gestore, dopo

Base mini-pilot, job 36602, 28 slots, 4 GiB table. Limits: 3 minutes
for s1, s2 and 5 minutes for the others.

| Goal | prima | gestore | dopo |
|---|---:|---:|---:|
| s1 (9 jobs) | 86 s | 25 s | **14 s** |
| s2 (24 jobs) | not closed in 180 s | 69 s | **37 s** |
| m1 (804 jobs) | not closed in 300 s (91 jobs) | 294 s | **135 s** |
| m2 (281 jobs) | not closed in 300 s (61 jobs) | 167 s | **84 s** |
| m3 (145 jobs) | not closed in 300 s (30 jobs) | 108 s | **61 s** |
| m4 (19 jobs) | 288 s | 50 s | **26 s** |
| total | — (2 of 6 in 1 455 s) | 713 s | **357 s** |

The root certificate is **the same**, byte for byte, in all
configurations in which the root closes (s1 and m4 also in `prima`), and the
jobs launched are the same (same number, same `id`s): the fixes
change only where and when the work runs.

Sums over the six goals (slot-seconds are 28 × the duration):

| | prima | gestore | dopo |
|---|---:|---:|---:|
| jobs finished | 231 | 1 282 | 1 282 |
| slot time of the jobs (s) | 10 697 | 7 267 | 1 384 |
| of which search | 128 (**1%**) | 915 (13%) | 950 (**69%**) |
| of which final closure, children's certificates and other inside the job | 9 | 58 (1%) | 82 (6%) |
| of which extraction, writing, self-check of the main certificate | < 1 | 3 | 3 |
| of which outside the job (process startup, database opening, exit, waiting for the manager to notice) | 10 559 (**99%**) | 6 291 (87%) | 349 (25%) |
| CPU of the jobs (user + system) | 1 056 s | 7 248 s | 1 307 s (system 73%) |
| verifications (number) | 290 | 475 | 475 |
| CPU of the verifications | 1 267 s (120% of that of the jobs) | 2 673 s (37%) | 2 696 s (**206%**) |
| slots occupied by verifications | — (outside the slots) | 13% | 27% |
| free slots: jobs queued but manager busy | 6% | 0% | 0% |
| free slots: tail of the wave (other jobs still running) | 41% | 12% | 5% |
| free slots: between waves (no job running) | 10% | 38% | **54%** |
| node memory, peak PSS of the manager's tree | 16 GiB | 44 GiB | 28 GiB |

How to read the rows:

- **Prima**, "outside the job" is not only the opening: the manager noticed
  the end of a job only between one verification and the next (each of 4 s), and
  a slot remained occupied by a process already finished. Per job: 24–77 s of
  slot against 0.2–0.7 s of search. 41% of the slots were free at the wave tail
  because the manager, busy verifying, did not collect the results that
  would have closed the wave.
- **Gestore**: every job still pays the database opening (4.9 s
  median outside the job, against 0.7 s inside); the verifications no longer block.
- **Dopo**: outside the job 0.20 s median remain (fork of the service,
  writing the job's files, exit); the job is almost all search.
  But 73% of the jobs' CPU is system time: it is the zeroing of the
  pages of the 4 GiB table, touched sparsely by a short job
  (section 5.2).

**The verifier.** Every call costs 4.1–5.2 s of CPU (in parallel with
the other processes), almost all of it database opening; the real check
costs ~0.12 s per MB of certificate. In the "dopo" mini-pilot the certificates
checked are 475 for 1 282 jobs (in m1: 82 main, 136 of children, 1
composition, 4 MB in all): **checking costs twice the CPU that was
needed to find them**, and 98% of that CPU is database opening. In the exploration
(larger single jobs, every certificate checked) the ratio was 1.9.
Per certificate: checking a 5 KB certificate (median) costs ~4 s
against ~1 s of CPU to produce it in a 10^5-expansion job; a 1.7 MB one
costs 4.3 s against ~20 s to produce it. Without the opening the check would cost
about 1–3% of the production.

**Why slots stay free between waves.** The waves are the minimal manager's
guarantee of determinism: one evaluates and plans only when all
the jobs of the wave are finished and their certificates checked. After the
fixes every transition from one wave to the next contains in series: the verification
of the last certificates (≥ 4 s, not compressible because it is opening
latency), the verification of the certificates of the children of the nodes just entered into G
(another ≥ 4 s; anticipating it did not help, 4.3), the classification of the new nodes (now
0.1 s thanks to the service) and, at the last one, the full verification of the
composition (5 s). m1 has 14 waves: about 8–10 s of latency each, i.e. half
of the 135 s. It is the verifier's database opening that, from a CPU
cost, becomes latency on the critical path.

**The manager itself** costs little: in m1 2 294 ledger groups (each with
an `fsync`) in 0.6 s in all, 3 057 durable writes (temporary file,
`fsync`, rename, `fsync` of the folder) in 2.5 s; planning and
evaluation of the upper graph milliseconds; the manager's wait loop
is not measurable. On the node's local disk an `fsync` costs ~0.3–1
ms: **durable writes are not a bottleneck** and were not
reduced. Building the initial upper graph (successors and
classification of the nodes, then reconstruction of G with another
classification) cost ~11 s per goal before (every classification opens
the database) and ~4 s after (almost all of it the service startup).

**Redone and unused work** (dopo, six goals, expansions):

| Jobs | Number | Expansions |
|---|---:|---:|
| cited by the root certificate | 57 | 5.6 M (3.4%) |
| solved but not cited (the root closed another way, or another certificate of the same node has a smaller digest) | 110 | 10.9 M (6.7%) |
| IGNOTO then repeated with double budget | 448 | 50.7 M (31%) |
| IGNOTO at the last attempt (node then split, or hint) | 667 | 94.9 M (58%) |

The work that ends up in the proof is 3.4% of the expansions. Much of the
rest is the price of splitting by depth with small budgets (already
noted in `manager/README.md`): every attempt restarts from zero, and a split
node throws away its two attempts. There is no work duplicated between
configurations nor launched twice: the deterministic `id`s prevent it.
With `--anticipa si` the attempts launched early and then not
planned are added (section 4.6).

## 4. The fixes

All in untrusted code. None changes the jobs launched, the facts
available to an evaluation or the root certificate: they change only
**where** and **when** the work runs. They are options of `esegui` (not of
`CONFIG`), so "prima" is reproduced with the same code:
`--esecutore processo --verifica seriale --figli tutti`.

### 4.1 Workers served by a process that has already opened the database (`--esecutore servizio`)

New subcommand `dama_solver servizio` (`solver/src/main.cpp`, a new block
of ~190 lines plus one dispatch line; no other change to the
solver): it opens instance and database once, then for every request read
from stdin it does `fork` and the child runs exactly the path of `risolvi`
(same functions `make_config`, `make_lemmas`, `run_job`, same files
in the job folder). Since the child starts from the state of the process
right after the opening, like a freshly launched `risolvi`, there is no state that
passes from one job to the next; the pages of the database index are
shared copy-on-write among all the children. The same requests
also serve `classifica` (the manager classifies the new nodes at every wave).
The child receives `SIGKILL` if the service dies, the service if the
manager dies (`PR_SET_PDEATHSIG`): no orphans, as before. A job lost
because the service died is an interruption (C10): it is relaunched.

Manager side: `esecutore.EsecutoreServizio`, same interface as
`EsecutoreLocale` (`avvia`, `controlla`, `annulla`), plus `classifica` used
by `istanza.Dama`.

Equivalence test (`bench/confronta_servizio.py`, job 36602): 80 real
jobs (20 positions, two goals, two initializations, 10^6 expansions,
4 GiB table, database 2–10), run with `risolvi` and with `servizio`:
**80 out of 80 with all files equal byte for byte** (`esito.txt`, certificates,
`figli.txt`, `figli/`, `indizio.txt`, `statistiche.txt` except times, memory
and `database_indice_byte`, `configurazione.txt` except date and command line).
The same group of 80 jobs costs 32.0 s and 776 s of CPU with `risolvi`,
22.9 s (of which 3.3 s to open the service) and 458 s of CPU with `servizio`. The
first attempt (job 36601) had found 68 "different" jobs: it was only
`database_indice_byte`, a measurement that varies from one process to another;
the script now excludes it and prints the differing lines.

### 4.2 Verifications in the slot pool, without stopping the manager (`--verifica parallela`, default)

Before, every `dama_verify` ran inside the manager loop, one at a time:
while it was checking (4 s per certificate) it neither collected nor launched
anything. Now the verifications are queued, they run in the same P slots as the
workers (with priority over new jobs, because the CPU budget of the PBS
job includes them too), and the `VERIFICA` line and then `FATTO` are written
when they finish. Before every evaluation the queue is drained: the facts
available to an evaluation are the same. The order of the lines in the
ledger may change, their set does not (M3). Interruptions: a verification
queued or running when the manager dies is redone on resumption, as before
(ESITO without VERIFICA, 11.4); the crash point "between VERIFICA and FATTO" remains.

### 4.3 Children's certificates only for the nodes of the upper graph (`--figli grafo`, default)

A job returns on average from 1.5 (m1) to 3 (exploration) children's certificates
(6.9), in addition to its own;
before, they were all copied into `certificati/` and checked immediately. But a
fact about a node that is not in G never enters an evaluation nor a
composition. Now a child's certificate is copied and checked only
if its node is in G at the time of collection, or when it enters it (a
split adds the children of the split node: right after, before the
next evaluation, the certificates already known for those nodes are checked).
The facts of the nodes of G are therefore the same as before at every evaluation.
Only difference: a conflict (M5) between two facts of nodes outside G is no longer
seen, because those facts do not exist; it would be seen if the node entered G.

Variant tried and removed (job 36606): check immediately, during the wave, the
children's certificates of the jobs finished IGNOTO at the last attempt (the nodes that
will be split). On goals m1–m3 the verifications rose from 446 to 782
(many of those nodes are not then split, because an ancestor gets decided) and the
time did not improve in a way distinguishable from the load (m1 159 s against 135 s
with lower load): the code was removed.

### 4.4 No database for certificates that do not use it

A text certificate that declares `database nessuno` and cites no other
certificates cannot contain `foglia` ("leaf") records (`E_FOGLIA_SENZA_DATABASE`):
the checker does not need the database and the manager does not pass it,
so `dama_verify` does not open it (0.01 s instead of 4 s). The verdict is the
same (no premise in either case). These are the PERDE ("loses") certificates and the
NON_PERDE ones that reach only positions without moves; how many there are in the
campaign was not counted (in `indizi` mode the PERDE are rare).

### 4.5 Composition package reduced to the closure

The full verification of the composition (M7) passed `--pacchetto
certificati/`: the checker computes the digest of every file in the folder,
including the exploratory certificates that nobody cites. Now the package is a
temporary folder with hard links only to the certificates reachable
from the composition through the `rif` lines (the closure that the checker
visits anyway). At campaign scale `certificati/` will have millions of files;
here the gain is small.

### 4.6 Early launch of subsequent attempts (`--anticipa si`, optional)

At the end of a wave the slots free up while the last jobs finish.
With `--anticipa si` a free slot, when the wave queue is empty, launches
the next attempt (double budget) of a node whose last job
finished IGNOTO before the last attempt: it is the job that the next wave
will very probably plan. It writes no `LAVORO` line: its
folder `lavori/<id>` (same `id`, hence same deterministic job) is
used only if a later wave plans that `id`, through the already
existing path of results found in the folder (M4); if it is still running
it is adopted; if the next wave does not contain it, it is stopped. Ledger,
facts and root certificate do not change. Cost: the attempts launched and
then not planned (work thrown away in slots that would have stayed free).
Measurement in 5.3.

### 4.7 Measurement

`esegui --traccia FILE` (module `gestore/traccia.py`): events with times,
CPU and memory of every process (collected with `os.wait4`), never synced
to disk and never reread by the manager.

## 5. After the fixes: large goals and variants (job 36604)

Configuration "dopo", 28 slots, shared node (load 31–50).

### 5.1 Goals that a 10^7-expansion job does not solve

B0 = 10^6, R = 2, D = 2, limit 15 minutes:

| Goal | Outcome | Time | Jobs | Expansions | Node exp./s | Free slots | Verifications |
|---|---|---:|---:|---:|---:|---:|---:|
| l1 p041 White, mobility | NON_PERDE | 361 s | 1 201 | 1.59 G | 4.4 M | 15% | 215 |
| l2 p033 White, constant | not closed in 15 min | 906 s | 3 886 | 3.73 G | 4.1 M | 6% | 588 |
| l3 p016 Black, mobility | NON_PERDE | 120 s | 395 | 0.48 G | 4.0 M | 26% | 43 |

With jobs of 1–2 million expansions the picture changes: search is 74%
of the jobs' time, verifications cost 17% of the jobs' CPU, the
free slots are 10% (5% at wave tail, 5% between waves). Still visible:
the **system time** (61% of the jobs' CPU: the table), 16% of the
slot time outside the job (0.9 s per job: above all tearing down
a 4 GiB table touched in full), 10% "inside the job but outside
the search" (final closure and children's certificates). The node does 4.0–4.4
million expansions per second in all; alone (OTTIMIZZAZIONE_RISOLUTORE_3)
28 processes did 14.9 million with long jobs: the difference is the
shared node, the system time and the short jobs. The work cited by the
proof is 0.2% of the expansions (l1–l3: 11 M out of 5.8 G); 96% is in IGNOTO
jobs repeated or split. Memory: peak PSS 82 GiB, 6.2 GB per worker.

### 5.2 256 MiB table instead of 4 GiB

Goals m1 and m3 of the base mini-pilot:

| | m1, 4 GiB (36602) | m1, 256 MiB | m3, 4 GiB | m3, 256 MiB |
|---|---:|---:|---:|---:|
| wall time | 135 s | 100 s | 61 s | 42 s |
| jobs, expansions | 804, 84 996 793 | 804, 84 996 794 | 145, 36 421 822 | 145, 36 421 857 |
| CPU of the jobs, user + system | 190 + 558 s | 113 + 145 s | 85 + 246 s | 48 + 39 s |
| `tempo_ricerca` summed | 548 s | 186 s | 226 s | 58 s |
| node peak PSS | 16.7 GiB | 9.0 GiB | 28.5 GiB | 8.0 GiB |
| root certificate | equal | equal | equal | equal |

With budgets of 10^5–4·10^5 expansions the small table **reduces the jobs' CPU
three to four times** (system from 558 to 145 s in m1): it is the cost of zeroing and then
freeing the pages of a 4 GiB table that the job touches sparsely.
The nearly identical counters (one expansion of difference out of 85 million)
show that at these budgets the 256 MiB table almost never replaces.
The two runs did not have the same load (44 against 17): wall time
and search are favoured by this, system time much less.

### 5.3 Early launch (`--anticipa si`)

| | m1 (36602) | m1, early launch | m2 (36602) | m2, early launch |
|---|---:|---:|---:|---:|
| wall time | 135 s | 102 s | 84 s | 66 s |
| attempts launched early / adopted while running / stopped | — | 299 / 49 / 12 | — | 102 / 25 / 0 |
| free slots between waves (share) | 42% | 38% | 48% | 49% |
| root certificate | equal | equal | equal | equal |

The ledger and the root certificate are the same. The gain cannot be
separated from the different load (44 against 16–18): m1 with the small table alone, at
similar load, closes in 100 s. The share of free slots between waves changes by
a few points. **`--anticipa` stays off**: it helps only when the waves are
small and the verifier slow; after proposal 9.1 the possible gain is
even smaller. The attempts launched early and never planned are work thrown away
in slots that would have stayed free.

## 6. Memory

| | per process | node (28 slots) |
|---|---|---|
| solver, opening of the 2–10 database | 830 MB resident, of which 745 MB of **private** index (`database_indice_byte`) | 28 × 0.75 = 21 GB duplicated with one process per job |
| solver, table | `--mib-tabella 4096`: with 4 KiB pages the table becomes resident as it is touched; a 10^5–2·10^5 expansion job reaches 1–3 GB, a 10^7 one 6–9 GB (THP from the start) | peak 28 × 3 GB in the mini-pilot, up to 28 × 9 GB with long jobs: beyond the memory of a 200 GB job |
| verifier | 394 MB, almost all database index, private | with the verifications in the slots: up to 28 × 0.4 = 11 GB |
| manager (Python) | 22 MB | — |
| mapped database | file pages shared among all processes (system cache) | does not count in the tree's PSS beyond the share read |

Measured (PSS of the manager's tree, peak over six goals): prima 16 GiB
(few jobs alive at a time), gestore 44 GiB, **dopo 28 GiB**: with the
service the 0.75 GB index is a single one, shared copy-on-write by
all the children (private PSS of the node from 33 to 16 GiB in m1). What remains private is the
table and the archive of every job, and the index of every verifier.

For the campaign: with long jobs (10^7 expansions and beyond) and a
4 GiB table every worker reaches 6–9 GB resident (exploration: median 6.1 GB
for jobs of 10^6–10^7 expansions, maximum 9.4 GB). 28 workers: 170–260
GB, more than the 200 GB that a job can request. The table must be sized on the
job's memory (OTTIMIZZAZIONE_RISOLUTORE_3 advised "a few GiB"): with
28 workers in 190 GB there are ~5 GB per worker in all, i.e. a
3 GiB table, or fewer workers.

## 7. Disk: how much, where, for how long

Mini-pilot "dopo", six goals: 1 282 jobs, **44.5 MB in 13 103 files**
in the state folder in 357 s. For m1 (804 jobs, 135 s):

| Part | Bytes | Files | Per job |
|---|---:|---:|---:|
| `lavori/` (job folders: `esito.txt`, `statistiche.txt` 2.5 KB, `configurazione.txt` 1.2 KB, `figli.txt`, `richiesta.txt`, `codice`, `stdout`, `stderr`, certificate and `figli/`) | 16.5 MB | 7 940 | 20 KB, 10 files |
| `certificati/` (copies of the checked certificates) | 4.0 MB | 219 | — |
| `registro/` | 0.4 MB | 1 | 0.5 KB |
| certificates cited by the root certificate | 0.96 MB (38 files) | | 4.6% of the total |

The rate for a 28-slot job, measured:

| Run | MB per hour | files per hour | bytes per job |
|---|---:|---:|---:|
| m1, B0 = 10^5 | 560 | 218 000 | 26 KB |
| m1, B0 = 10^4 | 500 | 366 000 | 14 KB |
| m1, B0 = 10^6 | 1 000 | 52 000 | 240 KB |
| l1, B0 = 10^6 | 1 290 | 121 000 | 107 KB |
| l2, B0 = 10^6 | 880 | 139 000 | 57 KB |

That is **0.5–1.3 GB per hour and 50 000–370 000 files per hour per job**: with larger
jobs the files decrease and the bytes grow (larger certificates). In l1 the
certificates cited by the proof are 2.4 MB out of 129 MB (1.8%).

Extrapolation for a campaign of months, four 28-slot jobs (the capacity
of one node):

| Duration | At the measured rate (0.5–1.3 GB/h per job) | Keeping only the certificates that become facts (~5–20% of the bytes) and compressed (~5×, not measured) |
|---|---:|---:|
| 1 month | 1.4–3.7 TB, 150–1 000 million files | 15–150 GB |
| 6 months | 9–22 TB | 0.1–0.9 TB |

The number of files is a limit before the bytes: hundreds of millions of files in
a few folders are not manageable by any shared file system; the job
folders must be compacted (one archive per wave) or pruned.

Where it can live:

- `/work` (50 GB, shared by the project, 27 GB used today): enough for
  **less than a day** of state of four jobs. Only binaries, summaries and at the end the
  compressed certificates of the proof.
- The node's local disk (8.7 TB, 4.3 TB free on cpu04): it holds the state of
  months, but it is per node and the manager must run on the node that hosts it; a PBS
  job on another node sees it only via the network (`/scratch_cpuNN`). There is no
  ascertained retention policy (DESIGN 3.1, 4.7): **working copy**.
- `/beegfs` (14 TB): shared space, policy to be ascertained.

What is really needed: DESIGN 4.7 requires keeping **all the certificates
on which the final proof depends**; here they are 4.6% of the bytes of the state
folder. The rest are job folders (statistics, configuration,
children's certificates) and exploratory certificates: they serve for restart and
diagnosis, but can be pruned (item 5 of the list, section 9). Text certificates
cost ~49 bytes per record; compressed (gzip, not measured here) typically
5–10 times less; the binary format already exists beyond 10^6 records.

## 8. Granularity: B0, R, D (job 36604, goal m1)

Same position (p052, White, constant initialization), configuration
"dopo", 4 GiB table:

| B0 | R | D | Outcome | Time | Jobs | Expansions | Verifications | Free slots | Disk |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 10^4 | 2 | 2 | not closed in 300 s | 300 s | 3 018 | 35 M | 1 220 | 20% | 42 MB, 30 516 files |
| 10^5 | 1 | 2 | NON_PERDE | 211 s | 1 979 | 114 M | 836 | 21% | 46 MB, 20 219 files |
| 10^5 | 2 | 1 | NON_PERDE | 112 s | 812 | 86 M | 219 | 48% | 21 MB |
| 10^5 | 2 | 2 (ref., 36602) | NON_PERDE | 135 s | 804 | 85 M | 219 | 46% | 21 MB, 8 165 files |
| 10^5 | 2 | 3 | NON_PERDE | 97 s | 781 | 73 M | 228 | 42% | 19 MB |
| 10^5 | 3 | 2 | NON_PERDE | 99 s | 406 | 75 M | 177 | 53% | 16 MB |
| 10^6 | 2 | 2 | NON_PERDE | 25 s | 29 | 22 M | 10 | 81% | 7 MB, 363 files |
| 10^7 | 1 | 0 (one job) | NON_PERDE | **12 s** | 1 | 1.9 M | 1 | 97% | 1.6 MB, 21 files |

On this goal, which a single job solves with 1.9 million
expansions, every split costs: with B0 = 10^5 the manager spends 45 times
the necessary expansions and 11 times the time; with 10^4 it does not close. More
attempts (R = 3) cost less than more splits (R = 1). D changes little. The
rules that follow for the campaign, measured here on a single goal:

- **long jobs**: the fixed cost per job (fork, files, tearing down the
  table ~0.2–0.9 s, a 4 s verification, ~20–240 KB and 10 files) must be
  amortized over at least a few seconds of search, i.e. B0 ≥ 10^6; and the
  cost of splitting too early is much larger than that of a long
  attempt that fails;
- **more attempts before splitting** (R ≥ 3 with doubling);
- all else equal, almost all the work of small jobs is lost
  (section 3: 3.4% of the expansions ends up in the proof).

The minimal manager splits by depth, blindly: it is the limit already written
in `manager/README.md`, and measured here. A choice guided by proof numbers
(phase 6) is the real lever of granularity (item 3 of the list).

## 9. Bottlenecks that remain, in order

Shares measured on the "dopo" mini-pilot (job 36602, six goals, 357 s,
28 slots = 9 987 slot-seconds; total CPU 4 003 s = 1 307 of the jobs + 2 696
of the verifications). "Gain" is an estimate for the campaign, declared as such.

| # | Bottleneck | Measured share | What removes it | Where | Risk | Expected gain |
|---|---|---|---|---|---|---|
| 1 | **The verifier opens the database for every certificate** (4.1 s of CPU, 0.4 GB) | 67% of the total CPU; latency ≥ 4 s for every transition between waves, up to 3 transitions per wave: much of the 54% of free slots between waves | service mode of `dama_verify` (9.1) | `verify/` — **trusted code** | low–medium (a new entry point of the checker; the check stays identical) | CPU of the verifications from ~4 s to ~0.05 s per certificate (about ×50 on the verifications, ×3 on the mini-pilot's total CPU); 8–10 s less per wave; in the mini-pilot about ×2 on wall time |
| 2 | **Zeroing the table** at every job (4 KiB pages touched sparsely in a 4 GiB table) | 73% of the jobs' CPU is system time (61% with B0 = 10^6); with 256 MiB the jobs' CPU of m1 drops from 748 to 258 s (5.2) | table proportional to the job's budget, or a table already touched and reused among the jobs of a service, emptied with a generation counter | `solver/src/tt.*` (search, another agent) or the job configuration (`--opzioni-lavoratore`) | medium: changes the results (replacements), deterministically; the time to solve must be remeasured | up to ×3 on the CPU of short jobs; nothing on long jobs, which fill the table anyway |
| 3 | **Attempts that restart from zero and splits** | 89% of the expansions is in IGNOTO jobs (31% repeated with double budget, 58% at the last attempt and then split); 3.4% ends up in the proof | budgets guided by the jobs' estimates (proof numbers, MF-VE) instead of B0·2^t and splitting by depth; or attempts that continue the previous session | `manager/` (phase 6 manager) and `solver/` | high (manager algorithm) | the largest in absolute terms, not estimable here: it depends on the policy; section 8 shows how much the work changes with B0, R, D |
| 4 | **The barrier between waves** (determinism of the minimal manager) | 54% of the slots free between waves, 5% at wave tail (as long as item 1 remains it is mostly verifier latency) | after 1: per-node planning without waves (MF-VE, phase 6), or larger waves; `--anticipa si` recovers little (5.3) | `manager/` | medium (determinism must be re-proved) | 10–30% of wall time with waves of a few tens of jobs; little with waves of thousands |
| 5 | **Disk** | 14–240 KB and ~10 files per job; 0.5–1.3 GB and up to 370 000 files per hour per job; 2–5% of the bytes cited by the proof | prune the folders of IGNOTO jobs after collection (keeping `esito.txt` and `statistiche.txt`), do not copy into `certificati/` the certificates that do not become facts, compress closed archives; state on local disk or `/beegfs`, never on `/work` | `manager/` | low (M2 uses the copies in `lavori/` only for the cited certificates) | ~10× fewer bytes and files |
| 6 | **Children's certificates extracted and written** at every job | m1: 1 233 children's certificates for 804 jobs, 136 checked; 6% of the jobs' time (`resto_interno`), half the bytes of `lavori/` | `--certificati-figli` only at the last attempt (the only ones the manager needs when it splits) | `manager/` (argv of the job) | low–medium: fewer facts on transposed nodes, hence different plans (always deterministic) | ~5% of the jobs' time, half of the folders' disk |
| 7 | **Memory per worker** | 1–3 GB in the mini-pilot, 6–9 GB with 10^7 jobs (4 GiB table) | table sized on the job's memory (28 × 5 GB in 190 GB); with the service the index is already shared | configuration | low | allows 28 workers per job with long jobs |
| 8 | **Manager startup and restart** | small here (startup 0.1 s, initial graph 4 s) | at campaign scale rereading the ledger and checking all the digests (M2) grow with the number of certificates: snapshots (DESIGN 4.6) | `manager/` | low | minutes at every restart at campaign scale |

### 9.1 Proposal for the trusted code: `dama_verify` in service mode

The same scheme as `dama_solver servizio`, which here gave identical files on
80 jobs and removed 3.2 s per job.

- **Interface.** `dama_verify servizio [--db kingsrow2 <dir> | --db finta <file> | --grafo <file>] [--memoria MiB]`
  opens the database (or the table, or the graph) exactly like `cert`, prints
  `pronto <pid>`. Every line of stdin: `cert <tag> <file stdout> <file stderr>
  <argomenti di cert separati da TAB>`. For every line the service does `fork`;
  the child runs the entry function of `cert` with the same arguments,
  using the database object already opened instead of opening it, writes the output of
  `cert` into the two files and exits with the code of `cert`; the service prints
  `fine <tag> <codice>`. The instance arguments of the request must
  coincide with those of the service, otherwise code 2.
- **Why the review is small.** Every check remains a separate process
  (isolation by construction, no state shared between checks);
  the only shared thing is the `Database` of `egdb_raw`, immutable after
  `open()` (egdb_raw/README.md), mapped read-only. At the time of the
  `fork` the process has a single thread. The check code is the same.
  To review: the injection of the database into the `cert` path, the comparison
  of the instance arguments, the handling of the children.
- **Expected gain.** From 4.1 s of CPU and 0.4 GB private to ~0.01 s + 0.12 s/MB
  per certificate; in the "dopo" mini-pilot the verifications would go from 2 696 s
  of CPU to ~10 s and the latency of a transition between waves from ≥ 4 s to tenths of a
  second. The manager would use it like `EsecutoreServizio` (same code).
- **More invasive alternative**: a binary copy of the already parsed `.idx1` index,
  mapped at opening and validated with a digest. More new trusted
  code (a format and its reader), same gain on CPU,
  none on the shared per-process memory.
- **Alternatives without touching `verify/`, discarded here**: (a) a "container
  certificate" that cites many certificates of the manager and has them checked in
  a single call (joint validity checks them all); it works by
  the theorem of CERTIFICATI 4.3, but changes the meaning of a
  `VERIFICA` line (merged premises) and requires copying the root record of
  one of them; (b) "provisional" facts used for planning and verified
  all together by the composition: it changes M1 and M7. Both are
  specification decisions, not safe optimizations.

## 10. Tests

Full `manager/tests/run_all.sh` (graphs, real positions also with the
2–8 database under ablation, injections, invariants M2–M6, interruptions), with the
binaries of this work, in job **36609** (cpu03, load 0.1), in three modes
(`DAMA_GESTORE_ESEGUI`):

| Mode | Outcome |
|---|---|
| new defaults (`--esecutore processo`, verifications in the slots, children only for G) | 5/5 OK: 224 runs on the graphs (146 NON_PERDE, 78 PERDE, 191 closed by composition, all final certificates `VALIDO` elsewhere), real, 7 injections, invariants (M2–M6, five deterministic variants of M6 and 30 repetitions under stress), interruptions (56 + 82 runs with crash points armed on all six points, random kills, 42 workers killed): always the reference outcome and root certificate, no orphans |
| `--esecutore servizio` | 4/4 OK (without `test_iniezioni`, whose fake worker has no `servizio`): same 224 runs, same outcomes; in the interruptions the service's children are found and killed through their `stdout` (`comune.processi_lavoro`) and none remains orphaned after the manager is killed |
| `--verifica seriale --figli tutti` (the behaviour of before) | 5/5 OK |

Two things found by the tests and fixed: (1) the corrupted-ledger check
(`test_invarianti.py`) wrote `0` on the last digit of the CRC of the middle
line, which sometimes was already `0`: the line did not change and the test failed by
chance (job 36606, because the new order of the `VERIFICA` lines had put
such a line there); now it writes a different digit. (2) Skipping the database for
`database nessuno` certificates also removed `--grafo` in the abstract instance
(found locally by `test_grafi`): now it applies only to draughts.

Locally (WSL, scale 0.1) the same suites passed during development.
The solver of the working copy, with the `servizio` block added on top of
the other agent's ongoing changes, compiles without warnings (g++ 15, Release).

## 11. How to reproduce

From the root of the working copy, with Git Bash, one job at a time, always
with the label `catena` and `SOL_FULLDB=1` (node with the complete database).
The solver measured is that of commit `512337a` plus the subcommand
`servizio`: the archive `manager/bench/cluster/head.tar` is regenerated with

```sh
git archive --format=tar -o manager/bench/cluster/head.tar 512337a solver core egdb egdb_raw docs/REGOLE.md
```

and the patch `manager/bench/cluster/servizio.patch` adds `servizio` to that
`main.cpp` (the same block is in the working copy of `solver/src/main.cpp`).

```sh
W="/c/Program Files/Git/usr/bin/bash.exe"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 75 190 manager/bench/cluster/catena_01_esplora.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 115 190 manager/bench/cluster/catena_02_pilota.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 115 190 manager/bench/cluster/catena_03_grandi.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 110 96 manager/bench/cluster/catena_04_test.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
"$W" scripts/cluster/sol_job.sh catena 8 60 32 manager/bench/cluster/catena_05_test.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
```

- `catena_01_esplora.sh`: builds `dama_verify`, `egdb_tool` and the solver
  (`cascadelake lto pgo`) in `$BUILD/bin`, measures the unit costs (section 2),
  runs `bench/esplora.py` on `bench/candidati.txt` and checks every certificate.
- `catena_02_pilota.sh`: builds the solver with `servizio`, tests
  the equivalence `servizio` = `risolvi` (`bench/confronta_servizio.py`), then the
  base mini-pilot in the three configurations `prima`, `gestore`, `dopo`.
- `catena_03_grandi.sh`: large goals, granularity, small table,
  `--anticipa si`, all in the `dopo` configuration.
- `catena_04_test.sh`: the variant later removed (4.3) on m1–m3 and the tests in three modes.
- `catena_05_test.sh`: `manager/tests/run_all.sh` on the final code in three modes.

`head.tar` is not in the working copy (2 MB): it is regenerated with the command
above before job 1 or 2 (the following jobs use the binaries in `$BUILD/bin`).

The tables of this document are regenerated from the summaries brought back in
`_cluster/catena/<job>/mp_*` with

```sh
python3 -I -B manager/bench/tabelle.py _cluster/catena/<job>/mp_prima _cluster/catena/<job>/mp_gestore _cluster/catena/<job>/mp_dopo
```

The mini-pilot can also be launched by hand, on a reserved node:

```sh
python3 -I -B manager/bench/minipilota.py --lista manager/bench/minipilota.txt \
    --solver <dama_solver con servizio> --verify <dama_verify> --egdb-tool <egdb_tool> --db <database 2-10> \
    --processi 28 --mib-tabella 4096 --tmp <disco locale> --uscita <riassunti> \
    --esegui-opzioni "--esecutore servizio" --etichetta dopo
```

The candidate positions are regenerated (deterministically) with
`python3 -I -B manager/bench/genera_posizioni.py --verify <dama_verify> --partite 80 --seme 1`.

## 12. Limits and open problems

- **Shared node** in jobs 36602 and 36604 (see "In brief"): absolute times
  pessimistic, ratios reliable.
- **Small goals.** The mini-pilot uses B0 = 10^5–10^6 to have tens of
  waves in a few minutes; the campaign will use longer jobs, where the opening
  weighs less proportionally (section 8). The conclusions on the verifier do not
  change: a check costs 4 s whatever the certificate.
- **The 2–10 is not verified beyond 8 pieces** (DESIGN 8 quater): the
  premises remain declared; it has no effect on the costs.
- **`database_indice_byte`** is the increase of RSS during the opening: it varies from
  one `risolvi` to another (745 095 168–745 107 456 bytes) and in the children of the
  service it is that of the service. It is the only counter that `confronta_servizio.py`
  excludes besides the times.
- **An observation about the manager, not fixed**: `verifica` reuses a
  `VERIFICA VALIDO` already written for the same digest even if the request
  names another node (a line of `figli.txt` with a node different from the
  root of the cited certificate would become a fact of that node). It is not a
  correctness problem: the composition is checked in full and
  an uncovered exit fails (`E_USCITA_NON_COPERTA`); but the verified root could be
  recorded in the fact.
- **`--esecutore servizio` is not the default value**: it requires the new
  solver subcommand, which the fake worker of the injection tests
  does not have. For the campaign it must be used.
