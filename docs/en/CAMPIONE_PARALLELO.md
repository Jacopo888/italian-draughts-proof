> English translation of docs/CAMPIONE_PARALLELO.md as of commit a6b02e4. The Italian original is the authoritative text.

# Wide sample: the hard exits as single parallel jobs

Ledger of the «campione parallelo» ("parallel sample") work (copy `dama-campione`, branch `opus/campione-par`, 18
November 2026). So far the parallel worker (`dama_solver_par`, several cores inside the same
job, shared table; `docs/INDAGINE_PAVIMENTO_PARALLELA.md`) has been measured on 5 exits.
Here it runs on the **50 exits of the pilot queue** (`USCITE_DAL_LIBRO.md` §11, branch `libro/uscite`):
42 hard exits of Black from the two skeletons (C current, N minimum-cost) plus 8 stalled or open exits
of tests 1 and 2. It is a measurement, not the campaign.

## 1. What is measured and how

**Queue**: `pilota_nuovo.txt` of the copy `dama-uscite` (sha256
`69a1eb063361bbd70b03f8365cd67c8b96bf82453193f785f4fcd601744aa440`), copied into
`tools/camp/_carico/coda.txt` (data derived from the book, outside git), same order.

**Campaign configuration** (decided by the coordinator and the user):

| | round 1 | round 2 |
|---|---|---|
| exits | all 50 | those not closed in round 1 (`IGNOTO`, "unknown") |
| cores per exit | 14 (two exits together in a 28-core job, one per socket) | 28, one at a time |
| table | 24 GiB | 48 GiB |
| archive | 24 GiB | 48 GiB |
| declared search cap | 20 minutes (`--max-secondi 1200`, total 1 800) | 60 minutes (`--max-secondi 3600`, total 4 500) |

Worker options: those of the whole jobs of the investigation (`--lab-mobilita entrambi --lab-valutazione
quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --sample-period 65536
--chiusura-finale no`, no certificates of the children, `--resoconto leggero`), plus `--indice-db` (image
of the database index in the node's scratch, built by the first process). Mode `indizi` ("hints").

Memory of round 1: two processes with a 24 GiB table and an archive of up to 24 GiB each, plus the
database pages (about 20 GB, shared). With the transient at the merge (§10.1 of the investigation:
up to +29 GB for ~40 s) the worst case is around 165–180 GB, within the 200 GB of the job. A full
archive stops the exit with `archivio_pieno` ("archive full"): it goes to round 2.

**Campaign rule, tested here**: an exit is finished for its lane when `esito.txt` appears;
from that moment the lane launches the next exit and the certificate is checked by the
unmodified verifier (`dama_verify cert … --memoria 4096`) in the background. A closure counts
only if the verifier answers `VALIDO` ("valid"). A rejected certificate is kept
(`$BUILD/camp/rifiutati/`) and reported at once, like every `PERDE` ("loses") or `PERDE_INDIZIO` ("loses, hint").

**For each exit**: outcome, verified yes/no, wall seconds (up to `esito.txt`), core-seconds
occupied (cores of the lane × wall time) and CPU consumed (rusage), expansions, peak memory, time
of the team and of the stretch after the team, size of the certificate; for those not closed, the first
lines of `figli.txt` (numbers of the root). Persistent ledger (`$BUILD/camp/registro_<nome>.jsonl`):
an exit already recorded is not redone if the job restarts.

Tools: `tools/camp/campione.py` (the round), `tools/camp/camp.sh` (the cluster job: compiles
`dama_solver_par` and `dama_verify` of this tree, reuses them as long as the sources do not change).
Tested locally with a fake solver and a fake verifier (two lanes, round 2, resumption without redoing).

## 2. Test of the chain on two short exits (job 37171)

cpu04 empty (load 0.13), 18 November 22:47. Reduced caps to test round 2 as well: round 1 at 30 s,
round 2 at 300 s. Compilation of the two binaries in ~20 s.

| exit | round | outcome | wall (s) | process (s) | CPU (core-s) | expansions | peak RSS | after the team (s) | certificate | verification |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| GNB_19_20_033 | 1 (14 cores) | NON_PERDE | 14 | 17 | 135 | 1.9·10⁷ | 34 GB | 4.3 | 25 MB | `VALIDO`, 4.4 s |
| SAB_19_20_120 | 1 (14 cores) | IGNOTO (cap of 30 s) | 34 | 37 | 407 | 1.0·10⁸ | 32 GB | 4.0 | – | – |
| SAB_19_20_120 | 2 (28 cores) | NON_PERDE | 72 | 78 | 1 558 | 2.4·10⁸ | 68 GB | 9.7 | 68 MB | `VALIDO`, 8.5 s |

The chain works: two lanes on different sockets, the lane is freed as soon as `esito.txt` appears (the
process exits 3–6 s later), verification in the background, round 2 for the one not closed, ledger written. For
those not closed `figli.txt` gives the numbers of the root (here pn 41, dn 41 at 30 s).

## 3. The first long round (job 37172): cancelled, the results do not count

37172 (cpu04, 18 November 22:53) did not respect the two lanes: all 50 exits started within
36 minutes, with up to tens of solver processes alive together and the node load risen to
~300 on a 28-core job; the coordinator stopped it. Cause: in `run_one` the lane was
freed **twice** per exit, when `esito.txt` appeared and again when the process exited;
the second release came when the lane had already taken up another exit, which thus launched
a third one, and so on. Its outcomes (slow exits, `IGNOTO` with few expansions, processes killed with
memory 0) come from the overload, not from the exits: **no data of 37172 enters the tables**.

Fixes (`tools/camp/campione.py`): the lane is freed **at a single point, when the process exits**
(the wall time up to `esito.txt` is recorded all the same; the process exits 3–6 s later); a hard cap
counts the solver processes not yet reaped (never more than the lanes) and the admitted memory
(table + archive + 30 GiB of margin per process, at most 185 000 MiB); a guard stops the round
if the live processes exceed the lanes or if the node load exceeds 2 × the cores of the job; at start-up
the ledger writes the cores of each lane (disjoint, checked) and the affinity read from the solver
process (`Cpus_allowed_list`), and each exit records start and end: at the end of the round the
maximum overlap is written, which must be at most the number of lanes.

**Test of the fixes on 6 exits with 2 lanes (job 37180, cpu04, caps of 120 s in both rounds)**:
the two lanes are the even physical cores 0–26 (socket 0) and the odd ones 1–27 (socket 1), disjoint; the
solver process has exactly those 14 cores (`Cpus_allowed_list`), and in round 2 the 28 cores of
socket 0; never more than 2 live processes (maximum overlap 2 in round 1, 1 in round 2); 6 closures
`VALIDO` from the verifier across the two rounds. The job sees all 112 cpus of the node: the lanes
restrict themselves to the 28 chosen cores. The speeds of this test **do not count as a measurement**: the node
was coming out of 37172 (5-minute load average 116 at start-up) and the first runs used 1.6–8 cores out of 14
(GNB_19_20_033: 125 s without closing, against 14 s in 37171), a sign of database pages to be reread
after the memory pressure of 37172. The long round goes on another empty node.

## 4. The long round (job 37184)

Submitted on 19 November at 00:00 on **cpu03** (empty: load 0.16, no other job), 28 cores,
1 800 minutes, 200 GB, new ledger (`registro_campione2.jsonl`: nothing of 37172 is reused). First
check after 6 minutes: lanes respected (never more than 2 live processes, even and odd cores as in the
test), and speeds in line with the previous measurements: GNB_19_20_033 closed in 14 s (37171: 14 s),
SAB_21_22_117 in 235 s at 14 cores (investigation: 147–240 s), GAB_21_22_10 in 320 s; all `VALIDO`.
Collection: `scripts/cluster/sol_ritira.sh camp 37184`.

## 5. Results of the wide sample (job 37184)

cpu03, 19 November 00:00–04:34 (4 h 34 min), no other job on the node; no `ATTENZIONE` ("warning") or
`ARRESTO` ("stop") line; maximum overlap 2 in round 1 and 1 in round 2. **No `PERDE`, no `PERDE_INDIZIO`,
no rejected certificate**: all 46 closures are `VALIDO` for the unmodified verifier.
Tables from `tools/camp/analisi.py` (ledger of 37184 and, for the manager, the folders of the pilots in
`dama-uscite`; numbers with the decimal point). Groups: C = current skeleton, N = minimum-cost
skeleton (Black's A exits, queue of the third pilot test), P = the 8 stalled or open targets of tests
1 and 2. «Core-s occupied» = cores of the lane × wall seconds up to `esito.txt`; for the manager the
column is the CPU received (core-s). The manager figure is that of the repaired manager (37061) for the 31
exits that ran there; for P it is that of the old manager (36957, 36962: all stalled or open); for
AW_23_24_35 there is also the measurement of the repaired manager by those working on it (closed in 86 minutes).

### 5.1 Per exit

| # | exit | group | round 1 (14 cores) | s | core-s occupied | expansions | peak RSS GB | after the team s | certificate MB | round 2 (28 cores) | s | expansions | manager today |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1 | GAB_21_22_10 | C | NON_PERDE, VALIDO | 320 | 4474 | 1.1e+09 | 78 | 42 | 259 |  |  |  | closed, 115 min, 8.9e+10 exp., 150022 core-s (37061) |
| 2 | SAB_21_22_117 | N | NON_PERDE, VALIDO | 235 | 3284 | 7.7e+08 | 50 | 33 | 245 |  |  |  | closed, 21 min, 8.9e+09 exp., 15534 core-s (37061) |
| 3 | GNB_19_20_033 | C | NON_PERDE, VALIDO | 14 | 189 | 2.3e+07 | 34 | 3 | 38 |  |  |  | closed, 1 min, 3e+07 exp., 91 core-s (37061) |
| 4 | SAB_19_20_105 | N | NON_PERDE, VALIDO | 427 | 5972 | 1.5e+09 | 69 | 34 | 177 |  |  |  | open, 200 min, 1.8e+11 exp., 294262 core-s (37061) |
| 5 | GAB_17_18_35 | C | NON_PERDE, VALIDO | 426 | 5959 | 1.5e+09 | 72 | 43 | 246 |  |  |  | closed, 10 min, 6.8e+09 exp., 11661 core-s (37061) |
| 6 | SAB_17_18_054 | N | NON_PERDE, VALIDO | 124 | 1730 | 4e+08 | 48 | 15 | 124 |  |  |  | closed, 9 min, 6.5e+09 exp., 11061 core-s (37061) |
| 7 | GAB_21_22_12 | C | NON_PERDE, VALIDO | 134 | 1884 | 4.5e+08 | 64 | 8 | 38 |  |  |  | closed, 4 min, 2.1e+09 exp., 4380 core-s (37061) |
| 8 | SAB_21_22_039 | N | NON_PERDE, VALIDO | 74 | 1044 | 2.4e+08 | 43 | 6 | 42 |  |  |  | closed, 5 min, 1.7e+08 exp., 326 core-s (37061) |
| 9 | GNB_19_20_090 | C | NON_PERDE, VALIDO | 44 | 623 | 1.3e+08 | 39 | 6 | 51 |  |  |  | closed, 2 min, 7.9e+08 exp., 2052 core-s (37061) |
| 10 | SAB_19_20_096 | N | NON_PERDE, VALIDO | 68 | 959 | 2.1e+08 | 42 | 9 | 83 |  |  |  | closed, 3 min, 1.3e+09 exp., 3103 core-s (37061) |
| 11 | GNB_17_18_077 | C | NON_PERDE, VALIDO | 54 | 749 | 1.7e+08 | 40 | 6 | 49 |  |  |  | closed, 4 min, 2.2e+09 exp., 4688 core-s (37061) |
| 12 | SAB_17_18_082 | N | NON_PERDE, VALIDO | 193 | 2696 | 6.4e+08 | 51 | 23 | 163 |  |  |  | closed, 14 min, 1e+10 exp., 17727 core-s (37061) |
| 13 | GAB_21_22_38 | C | NON_PERDE, VALIDO | 46 | 651 | 1.4e+08 | 35 | 5 | 39 |  |  |  | closed, 4 min, 6.8e+08 exp., 1217 core-s (37061) |
| 14 | SAB_21_22_061 | N | NON_PERDE, VALIDO | 507 | 7093 | 1.8e+09 | 76 | 60 | 390 |  |  |  | closed, 78 min, 6.7e+10 exp., 108815 core-s (37061) |
| 15 | GNB_19_20_092 | C | NON_PERDE, VALIDO | 120 | 1688 | 3.8e+08 | 42 | 16 | 131 |  |  |  | closed, 24 min, 9.9e+09 exp., 17636 core-s (37061) |
| 16 | SAB_19_20_041 | N | NON_PERDE, VALIDO | 186 | 2598 | 5.9e+08 | 48 | 27 | 197 |  |  |  | closed, 21 min, 1e+10 exp., 16795 core-s (37061) |
| 17 | GNB_21_22_071 | C | NON_PERDE, VALIDO | 685 | 9585 | 2.3e+09 | 115 | 78 | 444 |  |  |  | closed, 6 min, 2.3e+09 exp., 5522 core-s (37061) |
| 18 | SAB_21_22_076 | N | NON_PERDE, VALIDO | 46 | 651 | 1.2e+08 | 36 | 8 | 73 |  |  |  | closed, 3 min, 1.7e+09 exp., 3831 core-s (37061) |
| 19 | GNB_19_20_117 | C | NON_PERDE, VALIDO | 58 | 806 | 1.9e+08 | 41 | 5 | 33 |  |  |  | closed, 5 min, 3e+09 exp., 6313 core-s (37061) |
| 20 | SAB_19_20_181 | N | NON_PERDE, VALIDO | 190 | 2654 | 6.3e+08 | 53 | 28 | 210 |  |  |  | closed, 4 min, 1.9e+09 exp., 4071 core-s (37061) |
| 21 | GNB_21_22_072 | C | NON_PERDE, VALIDO | 88 | 1226 | 2.7e+08 | 41 | 10 | 78 |  |  |  | closed, 10 min, 1.4e+09 exp., 2598 core-s (37061) |
| 22 | SAB_21_22_178 | N | IGNOTO (archivio_pieno) | 752 | 10524 | 2.8e+09 | 102 | 38 | - | NON_PERDE, VALIDO | 1032 | 4.2e+09 | open, 200 min, 1.8e+11 exp., 293960 core-s (37061) |
| 23 | GNB_19_20_134 | C | IGNOTO (archivio_pieno) | 828 | 11588 | 3.1e+09 | 110 | 41 | - | IGNOTO (archivio_pieno) | 1369 | 5.9e+09 | open, 200 min, 1.7e+11 exp., 289789 core-s (37061) |
| 24 | SAB_19_20_196 | N | NON_PERDE, VALIDO | 62 | 862 | 1.9e+08 | 38 | 8 | 71 |  |  |  | closed, 5 min, 1.7e+08 exp., 323 core-s (37061) |
| 25 | GNB_21_22_074 | C | NON_PERDE, VALIDO | 72 | 1002 | 2.3e+08 | 41 | 9 | 86 |  |  |  | closed, 9 min, 1.3e+09 exp., 2257 core-s (37061) |
| 26 | SAB_21_22_140 | N | NON_PERDE, VALIDO | 105 | 1464 | 3.2e+08 | 49 | 17 | 142 |  |  |  | closed, 3 min, 3.6e+08 exp., 703 core-s (37061) |
| 27 | GNB_19_20_139 | C | NON_PERDE, VALIDO | 90 | 1254 | 2.8e+08 | 49 | 7 | 57 |  |  |  | closed, 5 min, 1.8e+08 exp., 371 core-s (37061) |
| 28 | SAB_19_20_120 | N | NON_PERDE, VALIDO | 68 | 959 | 2.2e+08 | 36 | 7 | 55 |  |  |  | closed, 4 min, 1.5e+08 exp., 282 core-s (37061) |
| 29 | GNB_21_22_078 | C | NON_PERDE, VALIDO | 60 | 834 | 1.6e+08 | 38 | 13 | 123 |  |  |  | closed, 2 min, 1.8e+08 exp., 463 core-s (37061) |
| 30 | SAB_21_22_024 | N | NON_PERDE, VALIDO | 478 | 6687 | 1.5e+09 | 65 | 76 | 602 |  |  |  | closed, 105 min, 9.5e+10 exp., 152286 core-s (37061) |
| 31 | GNB_19_20_153 | C | NON_PERDE, VALIDO | 48 | 679 | 1.5e+08 | 38 | 6 | 44 |  |  |  | closed, 2 min, 1.3e+09 exp., 3011 core-s (37061) |
| 32 | SAB_19_20_187 | N | IGNOTO (archivio_pieno) | 732 | 10244 | 2.7e+09 | 102 | 41 | - | IGNOTO (archivio_pieno) | 1203 | 5.2e+09 | - |
| 33 | GNB_21_22_094 | C | NON_PERDE, VALIDO | 94 | 1324 | 2.6e+08 | 48 | 19 | 184 |  |  |  | - |
| 34 | SAB_21_22_073 | N | NON_PERDE, VALIDO | 42 | 595 | 1.1e+08 | 37 | 6 | 51 |  |  |  | - |
| 35 | GNB_21_22_097 | C | NON_PERDE, VALIDO | 146 | 2038 | 4.6e+08 | 53 | 18 | 108 |  |  |  | - |
| 36 | SAB_21_22_023 | N | IGNOTO (archivio_pieno) | 676 | 9460 | 2.5e+09 | 105 | 40 | - | NON_PERDE, VALIDO | 1120 | 4.4e+09 | - |
| 37 | GNB_21_22_120 | C | IGNOTO (archivio_pieno) | 695 | 9726 | 2.6e+09 | 97 | 40 | - | IGNOTO (archivio_pieno) | 1267 | 4.8e+09 | - |
| 38 | SAB_21_22_000 | N | NON_PERDE, VALIDO | 145 | 2024 | 4.7e+08 | 48 | 16 | 87 |  |  |  | - |
| 39 | GNB_21_22_123 | C | NON_PERDE, VALIDO | 72 | 1002 | 2.2e+08 | 39 | 9 | 83 |  |  |  | - |
| 40 | SAB_21_22_040 | N | NON_PERDE, VALIDO | 74 | 1044 | 2.4e+08 | 43 | 8 | 71 |  |  |  | - |
| 41 | GNB_21_22_131 | C | NON_PERDE, VALIDO | 40 | 568 | 1.1e+08 | 39 | 7 | 60 |  |  |  | - |
| 42 | SAB_21_22_037 | N | NON_PERDE, VALIDO | 54 | 764 | 1.8e+08 | 40 | 5 | 37 |  |  |  | - |
| 43 | AW_23_24_35 | P | NON_PERDE, VALIDO | 676 | 9461 | 2.1e+09 | 96 | 105 | 745 |  |  |  | open, 100 min, 1.5e+10 exp., 24616 core-s (36957) |
| 44 | BW_19_20_03 | P | NON_PERDE, VALIDO | 62 | 876 | 1.7e+08 | 51 | 6 | 45 |  |  |  | open, 100 min, 2.4e+09 exp., 6790 core-s (36957) |
| 45 | AB_23_24_07 | P | IGNOTO (archivio_pieno) | 683 | 9559 | 2.4e+09 | 93 | 41 | - | IGNOTO (archivio_pieno) | 1438 | 5.5e+09 | open, 200 min, 1.8e+11 exp., 236242 core-s (36957) |
| 46 | SAW_23_24_017 | P | IGNOTO (archivio_pieno) | 570 | 7975 | 2e+09 | 95 | 42 | - | NON_PERDE, VALIDO | 339 | 1.2e+09 | open, 100 min, 2.9e+10 exp., 45310 core-s (36962) |
| 47 | SAW_23_24_010 | P | IGNOTO (archivio_pieno) | 831 | 11631 | 3.2e+09 | 108 | 42 | - | NON_PERDE, VALIDO | 1076 | 4.5e+09 | open, 100 min, 2.9e+10 exp., 36500 core-s (36962) |
| 48 | SAW_21_22_044 | P | NON_PERDE, VALIDO | 133 | 1856 | 4e+08 | 49 | 23 | 179 |  |  |  | open, 200 min, 1.1e+10 exp., 13641 core-s (36962) |
| 49 | SAW_19_20_198 | P | IGNOTO (archivio_pieno) | 826 | 11560 | 3.1e+09 | 97 | 41 | - | NON_PERDE, VALIDO | 491 | 1.8e+09 | open, 200 min, 1.5e+11 exp., 208989 core-s (36962) |
| 50 | SBW_17_18_031 | P | NON_PERDE, VALIDO | 315 | 4405 | 1e+09 | 52 | 43 | 361 |  |  |  | open, 200 min, 1.3e+11 exp., 190680 core-s (36962) |


### 5.2 Times, rounds and work

**Round 1** (14 cores, table and archive of 24 GiB, cap 20 minutes): **41 closed out of 50** (82%, 95% CI
69–90%). Times of the closed: **median 90 s**, quartiles 60–190 s, 90th percentile 427 s, maximum 685 s;
within 1 / 5 / 10 / 20 minutes: **11 / 33 / 39 / 41**. **The 9 not closed did not hit the time
cap**: they all stopped with `archivio_pieno` between 570 and 831 s, at 2.0–3.2·10⁹ expansions. In round 1
the limit is the 24 GiB archive, not the time.

**Round 2** (28 cores, 48 GiB, cap 60 minutes): **5 closed out of 9** (56%, CI 27–81%): SAB_21_22_178 1 032 s,
SAB_21_22_023 1 120 s, SAW_23_24_017 339 s, SAW_23_24_010 1 076 s, SAW_19_20_198 491 s (1.2–4.5·10⁹
expansions). The 4 not closed (GNB_19_20_134, SAB_19_20_187, GNB_21_22_120, AB_23_24_07) again with
`archivio_pieno`, at 4.8–5.9·10⁹ expansions and 1 203–1 438 s, below the cap of 60 minutes. Peak memory
in round 2: up to 206 GB (192 GiB), at the limit of the 200 GiB job.

**Work per exit** (core-s occupied, sum over the rounds) against the manager (CPU received):

| group | exits | closed parallel | parallel work: median / sum (core-s) | closed manager | manager: median / sum (core-s) | same exits closed by both: parallel / manager (sum) | weight of the two most expensive (parallel) |
|---|---:|---:|---|---:|---|---|---:|
| C | 21 | 19 | 1226 / 131642 | 15 of 16 | 3696 / 502071 | 31601 / 212282 on 15 (ratio 6.7) | 72% |
| N | 21 | 20 | 2024 / 167229 | 13 of 15 | 11061 / 923079 | 32680 / 334857 on 13 (ratio 10.2) | 51% |
| P | 8 | 7 | 13458 / 150924 | 0 of 8 | 40905 / 762768 | - | 61% |
| all | 50 | 46 | 1793 / 449795 | 28 of 39 | 6790 / 2187918 | 64280 / 547139 on 28 (ratio 8.5) | 22% |


- On the 28 exits closed by both, the parallel worker uses **8.5 times less work** than the repaired manager
  (64 280 against 547 139 core-s; 6.7× on the C, 10.2× on the N), and does so in minutes instead of tens of
  minutes. Of the 11 that the manager left open or stalled, the parallel worker closes 9.
- **The tail still weighs, but less**: the median is 1 793 core-s per exit (0.5 core-hours), the sum
  449 795 core-s over 50. In group C the two most expensive exits (the two not closed, two rounds each) make
  72% of the group's work, in group N 51%; over all 50 the two most expensive make 22% (with the
  manager 62–88%, section 11.3 of `USCITE_DAL_LIBRO.md`).
- **C against N**: 19/21 against 20/21 closed; median work 1 226 against 2 024 core-s. The choice for
  Black (N) has already been made; the data do not contradict it: N closes like C, with a somewhat higher median.
- **The 8 exits of tests 1–2 (P)**: 7 closed out of 8 (in round 1: AW_23_24_35 in 676 s, BW_19_20_03 62 s,
  SAW_21_22_044 133 s, SBW_17_18_031 315 s; in round 2: SAW_23_24_017, SAW_23_24_010, SAW_19_20_198).
  Not closed: AB_23_24_07 (24 pieces; with the manager open at 200 minutes with over 1.8·10¹¹ expansions).

### 5.3 The 4 exits not closed

| exit | group | round 1 | round 2 | other runs |
|---|---|---|---|---|
| GNB_19_20_134 | C | archive full at 3.1·10⁹ (828 s) | archive full at 5.9·10⁹ (1 369 s) | repaired manager: open at 200 min (> 1.7·10¹¹); investigation 37176: archive full at 5.7·10⁹ |
| SAB_19_20_187 | N | archive full at 2.7·10⁹ (732 s) | archive full at 5.2·10⁹ (1 203 s) | manager: not run (37061 interrupted) |
| GNB_21_22_120 | C | archive full at 2.6·10⁹ (695 s) | archive full at 4.8·10⁹ (1 267 s) | manager: not run |
| AB_23_24_07 | P | archive full at 2.4·10⁹ (683 s) | archive full at 5.5·10⁹ (1 438 s) | old manager: open at 200 min (> 1.8·10¹¹) |

The rate is that of the others (3.8–4.3·10⁶ expansions per second at 28 cores). The trend of the root
is not available: the light report of a run stopped for a full archive writes pn 1, dn 1 for the
root (placeholder values, not measurements), and the entry of the root in the shared table is replaced
after a few minutes (investigation §10.5).

**The distribution has a heavy tail and the path of the search changes from run to run**:
SAB_21_22_178 closed here in round 2 with 4.2·10⁹ expansions, while in the investigation (37200) it did not
close with 19.4·10⁹ expansions and an archive of 140 GiB. **A third attempt from scratch** would yield, if
each attempt had the probability of round 2 (5 out of 9, CI 27–81%), about 2 of the 4 (from 1 to 3); but
these 4 have already failed twice (GNB_19_20_134 three times, with 37176), so it is more prudent to expect
**0–2 closures**, and no guarantee for any particular exit. A larger archive alone is not
enough (SAB_21_22_178 at 140 GiB); what counts is the variance of the path.

### 5.4 Estimate for the 1 171 hard exits of Black (minimum-cost skeleton)

Assumptions: (1) the hard exits of skeleton N cost like the 21 N exits of this sample (A exits,
17–22 pieces, not solved by a single job of 10⁸ with 4 096 MiB); the exits at 23–24 pieces and of kind B
are not represented in group N (in group P they are: 7 out of 8 closed, but with more work); (2) work =
core-s occupied, with two rounds as here; the only N exit not closed (SAB_19_20_187) counts with the work already
spent: for that part the mean is a **lower bound**; (3) interval: bootstrap of the mean per
exit (5 000 resamplings) multiplied by the extremes of the number of hard exits (857–1 603).

| | per exit (core-hours) | 1 171 exits: core-hours | node-hours of 28 cores |
|---|---|---:|---:|
| mean (95% CI) | 2.21 (0.69 – 4.03) | **~2 600** (590 – 6 500) | **~93** (21 – 231) |
| median | 0.56 | | |

Exits that go beyond two rounds: 1 out of 21 in group N, 4 out of 50 in all (8%, CI 3–19%): out of 1 171 about
**95** (35–220), cost unknown. With the manager the same quantity was estimated at no less than 20 000 core-hours
(section 11.3 of `USCITE_DAL_LIBRO.md`): with the parallel worker the expected work drops by about an
order of magnitude, and the unknown part shrinks to the exits that do not close in two rounds.

### 5.5 What the sample says for White's campaign

- **First attempt** (14 cores, table and archive of 24 GiB): all the closures of round 1 are within
  11.4 minutes (685 s); those that do not close stop for a full archive between 9.5 and 14 minutes. A time
  cap **around 15 minutes** removes no closures: the archive decides. With 10 minutes 2 of the
  41 closures would be lost.
- **Second attempt** (28 cores, 48 GiB): closures between 6 and 19 minutes; archive full between 20 and 24 minutes.
  A cap **around 25–30 minutes** is enough; beyond it, with no more archive, nothing is gained.
- **Expected share beyond the two attempts**: 4 out of 50 (**8%**, CI 3–19%). On the ~417 hard exits of White
  (minimum-cost skeleton) they would be about 35 (13–80) to be handled in another way (third attempt from scratch,
  archive outside memory, or the manager). The sample is mostly Black's (42 out of 50; 6 of White,
  all in group P and all closed): for White this share is an indication, not a measurement.
