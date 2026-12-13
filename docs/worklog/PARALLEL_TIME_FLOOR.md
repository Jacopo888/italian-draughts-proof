# Parallel worker: time floor, contention and memory (investigation and corrections)

## For Astra (read this first)

**Already corrected — do not redo.** `consegna_astra.patch` = `git diff a93251a 4f75e4c -- solver tools/par`
(branch `consegna-astra`, experiment scripts excluded). It applies cleanly on `a93251a`; the legacy
`dama_solver` stays byte-identical; parallel fixtures pass in release and under TSan; `test_replay.py` passes;
every closing measurement run was accepted by the unmodified verifier. Contents:
1. shared counters on their own cache lines (`spent_`, `stop_`/`idle_`, `scheduler_`, `archive_size_`,
   `claim_filter_`, `TT::occupied_`, `Worker`): the false sharing that capped every team at ~2 M exp/s;
2. `ShardMutex` (short spin, then futex) for the TT shards; 3. archive merge with prefetch, shards freed as copied;
4. `donate()` with `try_lock` on the scheduler; 5. certificate self-check with the job's threads;
7. merged archive map allocated with `calloc` in the parallel build (no full write at reservation: −24 to −49 GB
   of peak on slow exits); 8. the shared table backed by huge pages before the team starts (populate +
   `MADV_COLLAPSE`, split over the threads; +15 % team rate on a 32 GiB table). Measurement build `-DSOLVER_PAR_PROFILE=ON` (off by default): per-thread time
   categories, 10 s trace (`DAMA_PAR_TRACE=<file>`), process phases with memory (`fasi.txt`).
   Result (medians of 3 runs, §11): L20 at 28 cores 47.4 → 27.2 s; SAB_21_22_117 294 → 163 s (7.8× today's
   manager); SAB_21_22_061 closes in 434 s (10.8×), AW_23_24_35 in 626 s (9.1×).

**The one design point left to you: access to the shared table.** At 28 cores a thread spends ~33 % of its time
acquiring TT shard locks and ~48 % inside them (profile build, §9); from 14 to 28 cores the team rate grows only
9–16 % while CPU per expansion goes 4.0 → 6.1 µs. Each child lookup takes a shard mutex and then misses the TT
line, one child at a time, so the serial solver's overlap of misses (prefetch all children, then read) is lost.
Directions: lock-free/versioned reads of TT entries, or the lock in the bucket line. (A write-prefetch of the lock
line was tried and measured worse: correction 6, reverted.)

**Not tasks:** run-to-run variance of the expansion count is accepted by the user; the TT entry size (§10.3) is an
observation.

**Who does what next.** The serial tail after the team (merge, extraction, self-check, writes, verification,
process start/exit) is being reworked by two other agents (`dama-seriale-a`, `dama-seriale-b`) on top of commit
`4f3aaba`; corrections 3, 5 and 7 are their starting point. This line (`opus/indagine-par`) covers the running team,
the table, memory during the search and the profiling tools.

---

## 0. Original investigation (Astra's code, before corrections)

18 November 2026, branch `opus/indagine-par`. Astra's worker is snapshot `a93251a`; instrumentation and declared
experiments are in `4df7a2d` and later (all under `#ifdef IND_EXP`, so the default build is Astra's code).
Jobs: **37112** (Astra, input data), **37123** (ablation, cpu05 empty), **37125** (hardware control + SAB_21_22_117 as one job).
Facts only; one line per cause on where to look.

## 1. Short answer

The floor was **not** a lack of parallel work, **not** a critical chain, and **not** quiescence or closure (none
happened). Every worker was busy for the whole team phase, but the whole team could not exceed **~2 M
expansions/s** at 7, 14 or 28 cores, because the CPU cost of one expansion grew linearly with the thread count.
The main reason is **false sharing of two cache lines touched on every expansion**:

- `ParallelTeam::spent_` (CAS on every expansion in `ticket()`) shares a line with `stop_` (read on every
  expansion) and `idle_` (read on every descent) and the `scheduler_` mutex (`parallel.hpp:100-103`);
- `TT::occupied_` (`std::atomic`, incremented on every fresh insert, ~1.7 per expansion) shares a line with
  `mod_`, `n_`, `buckets_` and the table pointers that **every** TT probe reads (`tt.hpp:588-596`).

Putting those two counters on their own cache lines (experiment `pad`, nothing else changed) **doubles the team
throughput at 14 and 28 cores** (2.2 → 3.7–4.6 M exp/s) and halves the team phase (23–29 s → 12–14 s). With that,
28 cores closed the L20 job in **26.7–30.3 s** wall (2.6–3.0× legacy) instead of 41–43 s.

What remains after the padding: a **serial frame of ~15 s** outside the team (start, archive merge, extraction,
self-check, child certificate, verification), which is now more than half of the wall time, and a residual
per-expansion inflation at 28 cores (5.6 µs vs 1.8 µs single-thread; shard-mutex and futex traffic). Also, the
number of expansions varies ±20 % from run to run (41–64 M), so single runs are noisy and the 64 M cap is hit at
28 cores (2 of 4 runs in 37123 ended `IGNOTO` on `budget_espansioni`).

**Long job (user's hypothesis).** The worker holds a whole exit as one job: SAB_21_22_117 closed and verified at
7, 14 and 28 cores (32 GiB fixed TT, 64–68 GB peak RSS). Astra's code: 516 / 288 / 415 s wall, at the **same
~2–2.7 M exp/s ceiling** as on the 80 s job, so the ceiling is not a start-up cost. The padded binary at 28 cores:
**212 s wall, 4.55 M exp/s, 6.0× today's 28-core manager (1 267 s)**. Fixed costs do shrink in relative terms
(serial frame 21–30 % of wall instead of 39 %), so that half of the hypothesis holds; the other half does not:
without the padding, 28 cores were no faster than 14.

## 2. Wall-time decomposition (L20 costliest job, 4 GiB TT, cpu05 empty)

From `result.json`/`ablation.jsonl` (`wall_s`, `solver_wall_s`, `diagnostics.team_ns`, `archive_merge_ns`) and each
run's `statistiche.txt` (`tempo_*`). "Start" = `solver_wall − tempo_totale` (exec, DB open, 4 GiB TT map; the TT
pages are first touched inside the team's first second). "Post" = `tempo_totale − tempo_ricerca` (extraction,
writes, self-check, child certificate). "Verify" = `wall − solver_wall` (unmodified verifier on root + child).

| run (job) | outcome | wall | start | team | merge | post | verify | serial sum | expansions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| legacy (37112) | NON_PERDE | 78.8 | – | 66.6 search | – | 4.2 | 5.6 | ≈12 | 43.6 M |
| one thread (37112) | NON_PERDE | 80.4 | 2.6 | 67.9 | 0 | 4.3 | 5.6 | 12.5 | 43.6 M |
| 7, Astra (37112) | NON_PERDE | 42.3 | 2.7 | 28.5 | 0.8 | 4.4 | 5.8 | 13.8 | 54.1 M |
| 14, Astra (37112) | NON_PERDE | 40.8 | 2.7 | 25.0 | 1.4 | 5.1 | 6.4 | 15.6 | 56.3 M |
| 28, Astra (37112) | NON_PERDE | 43.3 | 2.8 | 26.6 | 1.4 | 5.4 | 6.8 | 16.7 | 52.8 M |
| 7, Astra (37123) | NON_PERDE | 42.6 | 2.5 | 27.2 | 0.8 | 5.3 | 6.8 | 15.4 | 51.2 M |
| 14, Astra (37123) | NON_PERDE | 36.1 | 2.6 | 22.9 | 0.8 | 4.2 | 5.6 | 13.2 | 50.7 M |
| 28, Astra (37123) | IGNOTO (64 M cap) | 33.7 | 2.7 | 29.3 | 1.4 | – | – | – | 64.0 M |
| 28, pad (37123) | NON_PERDE | 30.3 | 2.7 | 13.9 | 1.5 | 5.5 | 6.8 | 16.4 | 58.2 M |
| 28, pad+batch+noocc (37123) | NON_PERDE | 26.7 | 2.7 | 12.2 | 1.4 | 4.6 | 5.9 | 14.6 | 52.3 M |
| 14, pad (37123) | NON_PERDE | 26.5 | 2.6 | 12.4 | 0.8 | 4.7 | 6.1 | 14.2 | 45.3 M |
| 7, pad+batch (37123) | NON_PERDE | 31.5 | 2.6 | 18.0 | 0.8 | 4.3 | 5.8 | 13.5 | 41.1 M |

All closing runs were accepted by the unmodified verifier (`pilot.trial`). No run had a stall, a fixed-point
closure or a quiescence (`stalli 0`, `chiusure 0`, `tempo_chiusure 0`): the "At a stall, quiesce the team" path
is not exercised by this job.

**Sequential parts and Amdahl.** Start (2.5–2.8 s), merge (0.8–1.5 s), post (4.2–5.5 s) and verify (5.6–6.8 s)
are all single-threaded today: **13–17 s**, growing slightly with certificate size (34 → 41 MB). With 14 s
serial and 67.9 s of single-thread search, perfect scaling would give 14 + 67.9/28 = 16.4 s at 28 cores, a ceiling of
**4.8×** against legacy. At the padded team rate (≈4.3 M exp/s at 28) the model gives 14 + 52/4.3 ≈ 26 s, which is
what was measured. Note that `verify` would be paid once per *exit* in a campaign; `post` and `start` once per job.

## 3. Inside the team phase

Per-second profile from the 1/256 key samples in `parallel.tsv` (sample = start time + exclusive thread CPU of the
expansion; rate = samples × 256). "Contexts" = physical workers plus their relief contexts that produced samples.

| | 1 thr | 7 Astra | 14 Astra | 28 Astra | 7 pad | 14 pad | 28 pad |
|---|---:|---:|---:|---:|---:|---:|---:|
| team rate, expansions / team s (M/s) | 0.64 | 1.88–1.90 | 2.22–2.25 | 1.99–2.18 | 2.27–2.33 | 3.66–3.92 | 4.20–4.62 |
| steady seconds (M/s) | 0.6–0.7 | 1.8–2.2 | 2.0–3.0 | 1.8–3.2 | 2.3–2.6 | 3.8–4.4 | 4.8–5.4 |
| linear target 0.65 × N (M/s) | – | 4.5 | 9.1 | 18.2 | 4.5 | 9.1 | 18.2 |
| mean exclusive CPU / expansion (µs) | 1.83 | 3.75–3.76 | 5.69–5.86 | 10.7–11.3 | 3.20–3.28 | 3.61–3.75 | 5.53–5.59 |
| contexts sampling in a second | 1 | 10–14/14 | 25–28/28 | 54–56/56 | – | – | 54–56/56 |
| helper time with empty inbox (thread-s) | – | 0.1 | 0.3 | 0.9–3.1 | 0.1 | 0.3–0.6 | 0.8–2.9 |
| table-lock sleep, est. (thread-s) | – | 2.7–4.0 | 14–18 | 71–83 | 3.3 | 5.6–12.6 | 25–36 |
| scheduler-lock sleep, est. (thread-s) | – | 0.4 | 2.5–3.1 | 23–37 | 0.4 | 2.7–4.7 | 15–30 |
| system CPU (s) | 4.1 | 12.1–12.4 | 24.7–27.4 | 68–73 | 11–12 | 17–19 | 46–48 |

Ranges cover 37112 and 37123 and, for "pad", the three padded variants (pad, pad+batch, pad+batch+noocc).

Reading:
- **Occupancy is full.** At 28 cores helpers waited for work 1–3 s out of 744 thread-seconds (≤ 0.4 %); claim sleep
  was 0.27 s. Every context produced expansions in every second. The queue is not empty, nothing waits on a chain.
- **≥ 92 % of worker CPU is inside expansions** (sampled exclusive CPU / thread CPU = 0.92–1.03), and team
  thread-time is 87–98 % CPU. The cores were not waiting; each expansion became slower.
- **Exclusive cost ≈ 1.5 µs + 0.35 µs × threads** (Astra's layout). The shard-lock acquisitions per expansion are
  constant (13.4–13.6 at 7, 14, 28), so it is the cost per shared memory operation that grows: the classic
  signature of a contended or falsely shared line touched on every expansion.
- **Ablation (37123).** Padding alone removes about half the inflation at 28 cores (10.7 → 5.6 µs) and at 14
  (5.9 → 3.7 µs). Drawing tickets 256 at a time (bit 0) and skipping the occupancy counter (bit 1) on top of padding
  change the exclusive cost by < 5 % and the rate by ≤ 10 %, i.e. within run noise: the **false sharing** of the
  read-mostly fields was the problem, not the atomic RMWs themselves. The two lines were padded together, so the
  experiment does not split the gain between `spent_`/`stop_`/`idle_` and `occupied_`/`mod_`.
- **What is left at 28 after padding:** 5.6 µs per expansion (3× single thread), ~50–65 thread-s of table- and
  scheduler-mutex sleep out of ~370, 46 s system CPU (futex), the first second at 1.0–1.6 M/s (thread start and first
  touch of the TT) and a 1–2 s tail at the end where the rate falls to 0.2–2 M/s while all contexts are still alive.
- **Hardware control** (37125): N independent single-thread legacy solvers at once, one per physical core of the
  same socket, same options, own 4 GiB TT each, 12 M expansion cap. N = 1: 0.62 M exp/s; N = 7: 0.55 each,
  **3.86 M/s** aggregate; N = 14: 0.53 each, **7.42 M/s** aggregate. The node itself loses only 11–15 % per core
  from memory/L3 sharing. Astra's team reached 1.9 / 2.2 M/s at 7 / 14 cores (49 % / 30 % of that), the padded team
  2.3 / 3.9 M/s (60 % / 53 %). The ceiling was in the software, not the machine.

**Expansion count is not where the loss is, but it is noisy.** Team runs expanded 41–64 M against 43.6 M for one
thread (37112: 54.1/56.3/52.8 M; 37123: 41.1–64 M). The one-thread run already has 32 % "duplicated" CPU, which
is df-pn re-expansion (`riespansioni` 18.3 M of 43.6 M), not parallel duplication. CPU-weighted shares
(duplicated, discarded) are shares of an inflated CPU per expansion.

**Critical chain.** No evidence of one in this job: the rate is flat from second 1 to the last 1–2 s, all
contexts sample every second, and max task depth/generation is 40–78 / 7–20 (`worker_stats`) with thousands of
donations per worker. The df-pn threshold re-descents exist (re-expansions ≈ 41 % of expansions with 1, 7, 14 or
28 threads) but they are spread over all contexts, not serialised.

## 4. Why "idle" rises 29 → 39 → 45 % and "discarded" stays at 26–29 % (37112)

- **Idle** = 1 − CPU / (cores × wall). At 28 cores: 27 idle cores × 16.7 s serial frame = 451 core-s, plus
  ~99 core-s of lock sleep inside the team = 550 of the 549 measured. At 7: 6 × 13.8 = 83 + 3 = 86 of 86.
  **Idle is Amdahl on the serial frame** (plus mutex sleep at 28) and grows with (cores − 1). In the padded runs
  idle is even higher (52–59 % at 14/28) because the team got shorter and the serial frame did not.
- **Discarded** = sampled CPU in tasks whose X choices differ from the final proof and whose key is off-proof.
  The fraction of *expansions* in such tasks is a property of donation (help below opponent replies of the current
  X line); CPU per expansion inflates equally for every category, so the CPU share stays flat at 21–32 % (37123).

## 5. Long job: SAB_21_22_117 as one job (37125)

Plan, as frozen by Astra in `tools/par/_privati/whole.json` (32 GiB fixed TT, 40 GiB archive, sample period
65 536, no final closure, no child certificates): Astra's binary at 28, 14 and 7 cores with a declared search cap
of 900 s each, then the padded binary (`DAMA_IND_EXP=3`) at 28 cores with 1 800 s. Reference: today's manager
closes this exit in 1 267 s at 28 cores with 9.9 G expansions (37073 B).

**The worker holds the job and closes it.** Astra's unmodified binary at 28 cores closed SAB_21_22_117 as one job:
`NON_PERDE`, root certificate (306 MB) accepted by the unmodified verifier, **415 s wall, 0.87 G expansions**,
peak RSS 68 GB. That is **3.05× faster than today's 28-core manager with 11× fewer expansions**. The fixed 32 GiB
table ended 98 % full (840 M of 859 M entries) with 707 M open-entry replacements; no insert failed, no stall,
no closure. Archive: 88.7 M + 11.7 M records (8.7 GB allocated of the 40 GiB allowance).

| SAB_21_22_117, one job | cores | outcome | wall | start | team | merge | post | verify | serial | expansions | team rate | excl CPU/exp | idle |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Astra (37125) | 28 | NON_PERDE, verified | 415.0 | 6.1 | 326.2 | 15.9 | 31.4 | 35.4 | 88.8 | 868 M | 2.66 M/s | 9.3 µs | 28 % |
| Astra (37125) | 14 | NON_PERDE, verified | 287.7 | 6.1 | 233.7 | 12.2 | 16.1 | 19.7 | 54.1 | 542 M | 2.32 M/s | 5.9 µs | 22 % |
| Astra (37125) | 7 | NON_PERDE, verified | 516.4 | 6.1 | 439.9 | 14.6 | 26.2 | 29.8 | 76.7 | 849 M | 1.93 M/s | 3.9 µs | 15 % |
| padded, `DAMA_IND_EXP=3` (37125) | 28 | NON_PERDE, verified | 211.8 | 6.1 | 149.3 | 13.4 | 20.4 | 22.5 | 62.4 | 680 M | 4.55 M/s | 5.8 µs | 36 % |

**The team rate is 1.93 / 2.32 / 2.66 M exp/s at 7 / 14 / 28 cores**: the same ceiling as on the 80 s job
(1.9 / 2.2 / 2.0–2.2), so it is structural to the code, not a start-up cost. The expansion count varies by 1.6×
between runs (542–868 M; one run per core count, so the 14-core run being fastest, 287.7 s = 4.4× today's
manager, may be luck). Open-entry replacements follow the expansion count (242 M at 14, 675–707 M at 7/28; the
32 GiB table is 98 % full at the end). Helpers with empty inbox: 0.1 / 0.6 / 7.6 thread-s, i.e. occupancy stays
full on the long job too. Table-lock sleep: 109 / 193 / 906 thread-s (906 = 10 % of team thread-time at 28).
Shares (CPU-weighted): discarded 36–40 %, duplicated 27–34 %, final proof < 1 %.

**Padded at 28 cores: 211.8 s wall, 6.0× today's manager**, team rate 4.55 M/s (1.7× Astra's binary at 28),
table- and scheduler-lock sleep 270 and 145 thread-s, 425 M open replacements. Here the serial frame (62 s) is
30 % of wall.

**Where it stops.** It did not stop: no insert failed, archive used 8.7 of 40 GiB, RSS ≤ 68 GB. The limits to
watch on longer exits are the fixed 32 GiB table (98 % full after 0.87 G expansions, 707 M open-entry
replacements) and the serial merge/extraction/verification, which grow with the proof (12–16 s merge, 20–35 s
verification of a 300 MB certificate).

(Post for the 28-core Astra run = extraction 10.0 + self-check 14.7 + writes 4.9 s; no child certificates in this setup.)

Reading for the user's hypothesis: on a 7-minute job the serial frame is 21 % of wall instead of 39 %, so the
fixed-cost part of the hypothesis holds. But the team phase still runs at the **same ~2–3 M exp/s ceiling** with
9.3 µs per expansion (5× single-thread); the throughput ceiling of §3 is not a start-up cost and does not go away
on long jobs. The serial frame grows with the job (merge 15.9 s, verification 35.4 s for a 306 MB certificate).

## 5b. Slow exits as one job (37129)

Padded binary (`-DIND_EXP`, `DAMA_IND_EXP=1`: padding + tickets in blocks of 256; occupancy counted so that the
fill can be traced), 28 cores, cpu05 empty. A trace thread appends every 10 s: tickets, TT occupancy, archive
records, summed worker counters (expansions, re-expansions, replacements, inserts), root pn/dn and RSS
(`<label>_trace.csv`).

**Memory choice.** The archive, not the table, sets the memory: SAB_21_22_117 stored ≈ 0.115 archive records per
expansion (≈ 11 B/expansion at 87–96 B/record), and `ParallelTeam::finish()` copies every sharded record into
`main_.arch` while the shards are still alive, so the archive is held **twice** at the merge. Peak ≈ TT + 2 ×
archive + ~20–25 GB (DB, extraction, certificate). Within the 200 GB job: **48 GiB TT + 48 GiB archive cap**
(worst case ≈ 170 GB). A 48 GiB archive holds ≈ 4.5 G expansions' worth of records; beyond that the job stops
with `archivio_pieno` (reported as such).

Plan (declared caps): SAB_21_22_061 at 28 cores, 2 400 s search (today's manager: 78.1 min = 4 686 s, 6.7·10¹⁰
expansions); then AW_23_24_35 at 28 cores, 2 400 s (manager 5 715 s); then SAB_21_22_117 again with padding at
28 and 14 cores (900 s caps) to have two runs per row.

**SAB_21_22_061 closed as one job at 28 cores: `NON_PERDE`, verified, 754.5 s wall** against 4 686 s for today's
28-core manager (**6.2×**), with 2.73 G expansions against 67 G (25× fewer).

| SAB_21_22_061 (37129) | wall | start | team | merge | post | verify | serial | expansions | rate | excl CPU/exp | idle | peak RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| padded, 28 cores, 48 GiB TT | 754.5 | 9.2 | 569.8 | 65.9 | 52.7 | 56.9 | 184.7 | 2 726 M | 4.78 M/s | 5.7 µs | 31 % | 158 GB |
| AW_23_24_35, padded, 28 cores, 48 GiB TT | 625.9 | 8.9 | 401.8 | 55.6 | 76.3 | 83.4 | 224.2 | 1 816 M | 4.52 M/s | 6.0 µs | 41 % | 149 GB |

**AW_23_24_35 also closed: `NON_PERDE`, verified, 625.9 s** against 5 715 s for today's manager (**9.1×**), 1.82 G
expansions, certificate 719 MB; post = extraction 24.8 + writes 11.4 + self-check 35.2 s. Its serial frame
(224 s) is **36 % of wall**: on slow exits the sequential tail, not the team, is the next limit.

SAB_21_22_061: archive at the end: 267.6 M + 41.1 M records, 34.9 GB allocated for the merged copy (the shards hold the same again
until the team is destroyed: hence the 158 GB peak against 48 GiB of table). Certificate 462 MB (14.4 M records,
binary). Open-entry replacements 3.43 G (1.26 per expansion). Re-expansions 1.05 G (38 %). Table-lock sleep 1 439
thread-s, scheduler 339 thread-s, system CPU 1 794 s (11 % of team thread-time). The serial frame is now 25 % of
wall and the merge alone is 66 s.

**SAB_21_22_061, first 6 minutes (trace, 37129):**

| t (s) | expansions | rate (M/s, last 30 s) | re-expansion share | TT fill | open repl. / insert | archive records (GiB at 96 B) | root pn/dn | RSS |
|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 60 | 0.25 G | 4.8 | 0.39 | 39 % | 0.03 | 25 M (2.3) | 210/1233 | 57 GB |
| 120 | 0.54 G | 4.5 | 0.40 | 71 % | 0.25 | 59 M (5.2) | not in TT | 66 GB |
| 180 | 0.85 G | 5.2 | 0.37 | 89 % | 0.58 | 96 M (8.6) | not in TT | 67 GB |
| 240 | 1.13 G | 5.3 | 0.37 | 95 % | 0.72 | 126 M (11.2) | not in TT | 75 GB |
| 300 | 1.44 G | 5.2 | 0.38 | 98.5 % | 0.80 | 164 M (14.7) | not in TT | 77 GB |
| 360 | 1.76 G | 5.2 | 0.39 | 99.5 % | 0.84 | 200 M (17.9) | not in TT | 79 GB |

- **The search does not degrade when the table is full**: the rate stays at 5.2 M exp/s and the re-expansion share
  at 0.37–0.39 from 39 % to 99.5 % fill, while open-entry replacements go from 3 % to 84 % of inserts.
- **The root's own TT entry is evicted** after ~100 s (the trace reads it under the shard lock and finds nothing).
  In the parallel worker no entry is pinned, so `update()` of a missing entry is dropped
  (`parallel.cpp:117`): the leader keeps its numbers in its frame, but the shared view loses the root's pn/dn.
  Root pn/dn at 90 s: 210/1233.
- **The archive grows ~50 MB/s (≈ 0.11 records per expansion) and will hit the 48 GiB cap at ~950 s**, well before
  the 2 400 s search cap. On an exit of this size the archive, not the table, is the memory limit.


## 6. Causes by weight (28 cores, Astra's code)

L20 job: 43.3 s wall (37112). SAB_21_22_117 as one job: 415 s wall (37125).

1. **False sharing of `spent_`/`stop_`/`idle_` and of `TT::occupied_`/`mod_`.** It caps the team at ~2–2.7 M
   exp/s on both jobs. Padding alone removed ≈ 13–15 s of the 26.6–29.3 s L20 team phase, and on the long job
   moved the rate from 2.66 to 4.55 M/s (team 326 s → 149 s, with 680 M vs 868 M expansions). Look at:
   `parallel.hpp:100-103`, `tt.hpp:588-596`, and any other per-expansion shared write next to read-mostly data.
2. **Serial frame outside the team.** L20: 14.6–16.7 s (verify 5.6–6.8, post 4.2–5.5, start 2.5–2.8, merge
   0.8–1.5). SAB_21_22_117: 54–89 s (verify 20–35, post 16–31, merge 12–16, start 6.1). After cause 1 it is
   > 50 % of wall on L20 and 30 % on SAB_21_22_117 (62 of 212 s). Look at: merge of the sharded archives,
   extraction + self-check, overlap of verification.
3. **Residual per-expansion inflation.** After padding, still 5.6–5.8 µs per expansion at 28 cores vs 3.2 at 7
   and 1.8 single-thread; the node itself sustains 0.53 M exp/s per core at 14 independent processes. On the long
   padded run: 270 thread-s table-lock sleep, 145 scheduler-lock sleep, 478 s system CPU. Look at: the 13.5
   shard-mutex acquisitions per expansion (futex), the scheduler mutex, hot TT buckets near task roots.
4. **Run-to-run expansion variance.** 41–64 M on L20 (cap 64 M hit in 2 of 4 runs at 28 cores), 542–868 M on
   SAB_21_22_117. With one run per point, single comparisons (e.g. 14 cores beating 28) are within this noise.
   Look at: speculative help below X lines that later change (discarded 21–40 % of CPU); budget headroom for
   replays; medians over repeats.
5. **Team start and tail.** ≈ 1 s at 1.0–1.6 M/s (thread start, TT first touch) and a 1–2 s tail at low rate
   before the root closes. Negligible on long jobs.

## 7. What was not measured / not split

- Padding moved both lines at once; the experiment does not say how much each line contributes.
- One run per configuration on SAB_21_22_117; L20 has 2 runs for Astra's binary at 7/14/28 and 3 padded variants.
- No `perf` on the nodes (`perf_event_paranoid = 4`); attributions come from the 1/256 (L20) and 1/65 536
  (SAB_21_22_117) key samples, lock meters and the ablation.
- Quiescence/closure (`At a stall …`) never triggered in these jobs, so its cost is unmeasured here.

## 8. Reproduce

`SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh ind 28 75 200 tools/par/ind_ablation.sh solver manager core egdb egdb_raw verify docs tools`
(L20 ablation) and `… sol_lungo.sh ind 28 130 200 tools/par/ind_whole.sh …` (control + long job). Both need
`tools/par/_privati/{job,whole}.json` copied from Astra's tree. The experiment build is the same source with
`-DCMAKE_CXX_FLAGS=-DIND_EXP`; `DAMA_IND_EXP` = 0 padding only, 1 + tickets in blocks of 256, 3 + no occupancy counter.

## 9. Corrections (second mandate: fix, then hand over)

Commits on `opus/indagine-par` on top of `a93251a` (one correction per commit; the experiment code of §5 was
removed again in `1cc6694`; the corrections below are plain code):

| # | commit | what | where |
|---|---|---|---|
| – | `a3af809`, `7eb890e`, later | measurement build `-DSOLVER_PAR_PROFILE=ON`: per-thread time by category (rdtsc), 10 s trace, process phases with RSS (`fasi.txt`); off by default | `par_profile.hpp`, `parallel.*`, `main.cpp`, `output.cpp` |
| 1 | `c90c06b` | shared counters on their own cache lines: `spent_`, `stop_`/`idle_`, `scheduler_`, `archive_size_`, `claim_filter_`, `TT::occupied_`; `Worker` 64-byte aligned | `parallel.hpp`, `tt.hpp` |
| 2 | `0b53f98` | shard lock `ShardMutex`: 64 spins with `pause`, then futex (three-state mutex) instead of `std::mutex` | `parallel.hpp` |
| 3 | `637f5a9` | archive merge: prefetch of the destination slot 16 records ahead, each shard freed once copied | `parallel.cpp`, `flatmap.hpp` (`free_memory`, parallel build only) |
| 4 | `84e372a` | `donate()` takes the scheduler with `try_lock`; if another donor holds it, offer again at the next descent | `parallel.cpp` |
| 5 | `4861822` | self-check of the certificate with the job's threads (local conditions by record ranges, same first error) | `selfcheck.*`, `output.cpp` (parallel build only) |
| 6 | `3193a6b`, **reverted** in `a915fe5` | prefetch-for-write of the child's shard-lock line together with its TT line. Measured worse (37144, L20 at 28, 3 + 3 runs, 128 M cap): 6.4 vs 5.6 µs per expansion, 3.75 vs 4.37 M exp/s. The write prefetch steals the lock lines from their holders. | – |

Checks (37131): the legacy `dama_solver` built from `a93251a` and from the corrected tree in the same path has the
same SHA-256 (`3f1c0416…5a0c`); `parallel_fixtures.py` passes under ThreadSanitizer (corrections 1–5) and in
release; `test_replay.py` passes; a certificate damaged before writing (`--test-errore-scrittura testimone`) is
rejected by the self-check with the same message at 1 and 7 threads. Every closing run in 37131 was accepted
by the unmodified verifier.

**L20, 3 runs per row (37131, cpu05).** Medians; wall/serial over closing runs, rate and CPU per expansion over all
runs. At 28 cores the frozen 64 M cap was hit in 10 of 18 runs (`IGNOTO`), so the walls at 28 rest on 1–2 runs;
the rate and the CPU per expansion do not depend on closing.

| row | runs (closed) | wall s | expansions M | team rate M/s | excl. CPU/exp µs | serial s | system CPU s |
|---|---|---:|---:|---:|---:|---:|---:|
| Astra, 28 | 3 (2) | 37.0 | 44.5 | 1.97 | 11.6 | 14.2 | 61 |
| + correction 1, 28 | 3 (1) | 27.2 | 53.7 | 4.56 | 5.4 | 15.0 | 47 |
| + 2, 28 | 3 (2) | 29.0 | 54.5 | 4.07 | 5.9 | 15.3 | 27 |
| + 3, 28 | 3 (0) | – | 64 (cap) | 4.23 | 5.8 | – | 24 |
| + 4, 28 | 3 (1) | 28.9 | 55.6 | 4.22 | 5.8 | 15.6 | 15 |
| + 5, 28 | 3 (1) | 29.9 | 60.1 | 4.31 | 5.8 | 15.7 | 15 |
| Astra, 14 | 3 (1) | 39.9 | 57.7 | 2.36 | 5.5 | 14.3 | 28 |
| corrected (1–5), 14 | 3 (3) | 29.5 | 58.5 | 3.81 | 3.6 | 13.5 | 10 |
| Astra, 7 | 3 (3) | 36.8 | 43.5 | 1.87 | 3.8 | 14.1 | 11 |
| corrected (1–5), 7 | 3 (3) | 29.0 | 39.7 | 2.42 | 3.1 | 13.0 | 7 |

Reading: correction 1 carries the speed (rate ×2.3 at 28, ×1.6 at 14, ×1.3 at 7). Corrections 2 and 4 do not
change the rate at L20 scale but cut system CPU from 47 to 15 s (futex) and scheduler sleep 5× (profile
`sched_wait` 5 % → 1 % of thread time at 28). Corrections 3 and 5 act on the serial frame of large certificates; on
L20 (1.6 M records) they are within noise (post 4.8 → 3.8 s at 7 cores). Their effect on slow exits is measured in
37144 (running).

**L20 with a 128 M cap (37144, Astra's binary, 3 runs per row, all closed and verified):** 28 cores 47.4 s
(expansions 56–119 M), 14 cores 45.5 s (44–92 M), 7 cores 43.0 s (50–57 M); team rate 2.2 / 2.4 / 1.9 M/s. With
the 64 M cap lifted, a third of Astra's 28-core runs needed up to 119 M expansions (2.7× one thread): the
expansion count of the team is unstable run to run, and that, not the rate, now sets the spread of the walls.

**Where the team's thread time goes (profile build, L20, one run each, shares of thread time):**

| | search proper | shard-lock acquire | under shard lock (TT probe/insert/update, archive lookup) | classification (DB) | ticket | scheduler | publish | idle |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Astra 28 | 5 % | 33 % | 52 % | 4 % | 1 % | 2 % | 1 % | 0 % |
| corrected (1–5) 28 | 8 % | 33 % | 48 % | 7 % | 2 % | 2 % | 1 % | 0 % |
| corrected 14 | 11 % | 30 % | 45 % | 10 % | 2 % | 0 % | 1 % | 0 % |
| corrected 7 | 16 % | 26 % | 41 % | 13 % | 3 % | 0 % | 1 % | 0 % |

The profile build itself roughly doubles the CPU per expansion at 28 cores (10.4 vs 5.8 µs), so these shares
overstate the lock categories; the ordering is the finding. **Three quarters of a parallel thread's time is spent
getting to and inside the TT shard critical sections**: each child lookup pays the shard-lock line miss, then the TT
and, on a TT miss, the archive-shard miss, one child at a time. The serial solver overlaps those misses by
prefetching all children first; the parallel path loses that overlap behind the lock. Correction 6 tried to restore part of
it in principle (prefetch of the lock line) but measured worse and was reverted. What would remove the rest is a design change
for Astra (see §11): lookups that do not take a lock (versioned reads of TT entries), or the lock bit inside the TT
bucket line so that the lock and the data come in one miss.

## 10. Memory

### 10.1 Budget by phase (SAB_21_22_061, 28 cores, corrections 1–5, profile build, 37151)

`fasi.txt` marks with resident memory; trace every 10 s during the team. 48 GiB table (51.5 GB), 1.04 G expansions,
115.8 M archive records; 24 GiB table run: 2.08 G expansions, 205.8 M records.

| phase (48 GiB TT) | t (s) | RSS (GB) |
|---|---:|---:|
| process start → DB open, TT mapped | 2.0 | 0.7 |
| team at 60 / 120 / 180 / 240 s | | 57 / 61 / 69 / 80 |
| team end, merge start (TT 51.5 + archive shards + DB pages) | 278.8 | 80.9 |
| **between merge start and merge end: peak** (`memoria_picco_rss`) | | **112.6** |
| merge end (shards freed by correction 3, merged map 17.4 GB) | 305.1 | 88.5 |
| extraction end | 318.2 | 85.4 |
| certificate written and self-checked | 333.6 | 85.4 |
| session destroyed (TT and archive freed) | 341.1 | 20.8 |
| exit | 341.4 | 1.3 |

24 GiB table: merge start 75.8 GB, peak 132.9 GB, merge end 84.3 GB (merged map 34.9 GB).

- **The peak was a transient at the start of the merge**, not the doubled archive of §5b: `reserve_more` sizes the
  merged map in one go, and with `SOLVER_MAP_ALLINEATA` (on by default) the 64-byte-slot map is allocated with
  `aligned_alloc` + `memset`, so its whole capacity (and the half-size array of the last growth step) is written
  while every shard is still alive: +24 GB at 48 GiB, +49 GB at 24 GiB of table (the smaller table expanded twice
  as much and stored twice the archive). **Correction 7** (`65329af`): in the parallel build the map uses `calloc`
  (fresh untouched pages), so pages are touched only as records arrive while correction 3 frees the shards. To be
  measured in 37157 (plain build, 3 runs per row, peak = `memoria_picco_rss`): 48 GiB table **102–105 GB** for
  1.05–1.71 G expansions (before: 111–113 GB for 1.04–1.48 G); 24 GiB table **76–78 GB** for 1.44–1.86 G and 110 GB
  for 2.21 G (before: 133 GB for 2.08 G). The reservation transient is gone; the peak now follows the archive size.
- **A smaller merge transient remains** (profile build with peak per interval, 37157, 48 GiB, 2.50 G expansions,
  282.6 M records): merge start 99.4 GB (anonymous 79.5 = TT 51.5 + shards ≈ 28; file 20.0 = DB pages), **peak
  during the merge 128.7 GB**, merge end 108.0 GB. The merged map (34.9 GB) has its pages touched almost at once,
  because records arrive in random order of its home slots, while the shards are freed only one by one: about
  +29 GB for ~40 s. The merge now belongs to the agents working on the serial tail; what would remove it is
  not merging (extracting from the shards) or a merged map filled in its own slot order.
- **DB pages confirmed**: 20.0 GB of the resident set are file pages (`RssFile`) from the endgame DB, constant from
  the first minutes to the end; anonymous memory after the session is destroyed is 4.4 GB.
- **About 20 GB of the resident set is the endgame DB**: after the session is destroyed 20.8 GB remain until exit.
  These are DB file pages mapped by the reader (`RssFile`, page cache shared by every process on the node), not
  anonymous memory; the next profile build separates anonymous and file pages to confirm.
- Correction 3 (shards freed during the merge) shows in the merge-end figure: 88.5 GB = 80.9 − shards + merged map.
- Per record: shard slot `pair<Key, ArchRec>` 48 B, merged slot `pair<Key, NodeRecord>` 64 B + 1 control byte, at
  37–75 % load (power-of-two capacity): 0.11 records per expansion on all exits measured.

### 10.2 Table size and behaviour when full (SAB_21_22_061, 28 cores)

| table | run (job) | wall s | expansions | team rate | re-exp. share | open repl. / expansion | archive records | peak RSS |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 48 GiB | padded (37129) | 754.5 | 2.73 G | 4.78 | 0.38 | 1.26 | 309 M | 158 GB |
| 48 GiB | corrected (37151) | 433.7 | 1.48 G | 4.58 | – | 0.87 | 169 M | 111 GB |
| 48 GiB | corrected, profile build (37151) | 383.2 | 1.04 G | 3.7 | 0.39 | 0.63 | 116 M | 113 GB |
| 24 GiB | corrected, profile build (37151) | 691.4 | 2.08 G | 3.9 | 0.38 | 1.50 | 206 M | 133 GB |
| 16 GiB | corrected, profile build (37151) | 1 102.7 | 3.74 G | 3.8 | 0.38 | 1.74 | 344 M | 125 GB |

- The table fills in 2–5 minutes; afterwards the search keeps its rate and its re-expansion share (0.38–0.39) at
  every fill level measured. "Full" does not degrade the rate; it degrades the **amount of work** in some runs
  (more replacements, more expansions), but run-to-run variance at fixed table size is of the same order
  (1.04–2.73 G at 48 GiB), so one run per size cannot separate the two.
- SAB_21_22_061 closes with every table tried: 48 GiB 383–754 s, 24 GiB 691 s, 16 GiB 1 103 s (still 4.2× today's
  manager). The work grows as the table shrinks (1.0–2.7 G → 2.1 G → 3.7 G expansions) at an unchanged rate
  (3.8–4.8 M/s) and unchanged re-expansion share: a small table costs expansions, not speed.
- **The archive, not the table, sets the peak**: more expansions means more archive (0.09–0.11 records per expansion),
  so the 16 GiB run peaked at 125 GB, above the 48 GiB run (113 GB). Memory per exit is roughly
  table + 2.5 × (archive slots) + DB pages; the archive term grows with the work.


### 10.3 Size of a table entry (analysis; not changed)

User decision (18 Nov): slow exits run with a **48 GiB** table. A 48 GiB table holds 1.29 G entries of 40 B
(`TTRecord`, `tt.hpp:122-130`), 4 per bucket, bucket = 160 B (2.5 cache lines, so a probe touches 3 lines in
half the buckets):

| field | bytes | use in the parallel worker |
|---|---:|---|
| `key` (side + white/black/kings) | 13 | identity; compared on every probe; used by `update()` and the copy into the worker's frame |
| `st` (state + generation) | 1 | state; generation only for tables reused by the fork server (not in the parallel pilot) |
| `flags` | 1 | `ESPANSO`, `CLASSIFICATA` (`BLOCCATA` is never set in the shared table) |
| `md` | 2 | minimum depth; in the parallel worker it is task-relative (depth below the task root), so not comparable across tasks |
| `lavoro` | 4 | **shard revision**: stale-write check in `update()` and recency for replacement (not subtree work, unlike the serial solver) |
| `pn`, `dn` | 16 | df-pn numbers, `u64` with `MAXF = 2^62`, `INF = 2^63` |
| padding | 3 | |

What could shrink without touching extraction or the archive (neither reads the TT for the certificate: the
extractor walks the archive; closure and supplementary searches read pn/dn and state):

- **32 B entry** (2 per line, bucket = 128 B = exactly 2 lines): `pn`/`dn` as 32-bit values saturated at 2^31 − 2 with
  `MAXF`/`INF` mapped to the top codes (−8 B), padding removed. +25 % entries in 48 GiB (1.61 G), and every probe
  touches 2 aligned lines instead of 2–3.
- **24 B entry**: in addition a 64-bit fingerprint of the key instead of the 13-byte key. 1.67× entries, but a
  fingerprint collision gives a wrong pn/dn (the proof stays sound because the verifier checks it, but the search
  can be misled) and the worker's frame copy needs the full key from elsewhere.

What it would buy: on SAB_21_22_061 a table half as large doubled the expansions (48 → 24 GiB, single runs) at the
same rate; by that slope +25 % entries could save on the order of 10–20 % of the expansions on slow exits. **Left to
Astra** because narrowing pn/dn changes the search's arithmetic (thresholds `thp − p`, sums with `MAXF`
saturation in `search.cpp`) and the key/fingerprint choice is a correctness-of-search decision, shared with the
serial solver's layouts (`SOLVER_TT_COMPATTA`, `SOLVER_TT_RIGHE` are existing 40 B-equivalent variants).

### 10.4 Replacement when the table is full (trial 8, not adopted)

Today, among open entries the parallel table evicts the least recently written one (`lavoro` holds the shard
revision, `parallel.cpp` `update()`), expanded or not. Trial 8 (`28a342e`, `tt.cpp`, parallel build only) evicted
open entries **never expanded** first (one classification to rebuild), then the least recent. SAB_21_22_061 at
28 cores, 3 runs per row, 37157:

| table | policy | wall s, median (runs) | expansions G, median | open repl. / exp. | re-exp. share | rate M/s |
|---|---|---|---:|---:|---:|---:|
| 24 GiB | today | 499 (408, 499, 615) | 1.86 | 1.45 | 0.381 | 4.63 |
| 24 GiB | trial 8 | 472 (391, 472, 677) | 1.59 | 1.46 | 0.401 | 4.56 |
| 48 GiB | today | 446 (338, 446, 499) | 1.48 | 0.90 | 0.392 | 4.54 |
| 48 GiB | trial 8 | 463 (355, 463, 731) | 1.55 | 0.95 | 0.397 | 4.54 |

Indistinguishable from run-to-run noise in three runs (the ranges overlap almost entirely, and the medians move in
opposite directions at the two sizes). Today's policy stays; trial 8 is not in the delivery. The replacement
policy does not look like a lever: the re-expansion share is 0.38–0.40 at every table size from 16 to 48 GiB and
with either policy.

### 10.5 An exit open at 200 minutes, as one job

**SAB_19_20_105** (today's 28-core manager: still open after 200 minutes and > 1.8·10¹¹ expansions, 37061):
corrected code (corrections 1–5 and 7, profile build), 28 cores, 48 GiB table, 48 GiB archive, declared search cap
60 min, 37157. **Closed: `NON_PERDE`, accepted by the unmodified verifier, 250.9 s wall**, 0.74 G expansions
(team 199.6 s at 3.7 M/s in the profile build), certificate 168 MB (5.24 M records), archive 82.4 M records.
Memory: 69.4 GB at team end (anonymous 58.0 + DB file pages 11.5), peak 77.7 GB during the merge. Root pn/dn
read from the shared table at 190 s: 93/548. Serial frame 51 s (merge 10.4, extraction 5.1, self-check 4.6,
verification 19.7).

**SAB_21_22_178** (also open at 200 minutes with the manager), same settings, 37176: **stopped by the archive, not
closed**: `IGNOTO`, motive `archivio_pieno` at 1 202 s of search (536.9 M records = the 48 GiB record budget at
96 B/record), 4.77 G expansions at ~4.0 M/s, table full since ~10 min (1.36 open-entry replacements per
expansion), RSS 121 GiB at the end. The root's own table entry had been evicted (pn/dn not readable). On this exit
the **archive budget is the limit**, at about 0.11 records per expansion: with 200 GB per job, a 48 GiB table
leaves room for roughly 60–70 GiB of archive budget (peak ≈ table + 1.3 × archive + 20 GB of DB pages after
correction 7), i.e. ~6 G expansions. Beyond that the archive must leave memory (design, §12).

**GNB_19_20_134** (open at 200 minutes with the manager), same settings, 37176: also **stopped by
`archivio_pieno`**, at 1 489 s of search, 5.74 G expansions (3.9 M/s), 536.9 M records, RSS 139 GiB. Both exits are
retried with 140 GiB of archive budget in a 440 GB job (`sol_grande.sh`).

**SAB_21_22_178 with 2.9× the archive (37200, cpu02, 440 GB job, 48 GiB table, 140 GiB archive budget, 90 min
cap; binary without correction 8): not closed.** `archivio_pieno` again, at 4 908 s of search, after **19.4 G
expansions** (3.96 M/s) and 1.566 G records (1.373 G NON_PERDE + 0.193 G PERDE). The root as the leader sees it
(recomputed from its depth-0 frame) stood at **pn 822, dn 491 032, 9 open children from ~2 900 s to the end**: no
visible progress at the root in the last 33 minutes. Re-expansion share 0.375, 1.71 open-entry replacements per
expansion. The merge of 1.57 G records took **378 s** and peaked at **313 GiB** (merge transient of §10.1 at this
scale); peak RSS before the merge 193 GiB.

For comparison, another agent's run (37184, `dama-campione`, read only) closed SAB_21_22_178 at 28 cores with
48 GiB table and archive in 1 032 s and 4.22 G expansions (verified), while GNB_19_20_134 stopped again for
archive full at 5.91 G. So SAB_21_22_178 is within reach of a 48 GiB archive in some runs and out of reach of a 140
GiB one in others: on these exits the **run-to-run spread of the search path**, not the archive size, decides
whether the job closes. GNB_19_20_134 with 140 GiB is running in the same job (37200; retrieve with
`scripts/cluster/sol_ritira.sh ind 37200`).

**The table was not on huge pages.** The trace of these runs reads `AnonHugePages`: 0.5 GB of the 48 GiB table were
huge pages; the rest fell back to 4 KiB pages although the mapping is `MADV_HUGEPAGE` (the node's memory is
fragmented after many jobs; THP `enabled=madvise`). Every probe then pays a TLB miss and a page walk. Trial with
`MADV_COLLAPSE` before the team (`d063b16`, `DAMA_PAR_HUGE=1`) is queued.

### 10.6 NUMA: one socket against two (37176, cpu05, corrected code, 28 threads, 3 runs per row)

| job | placement | wall s (median) | team rate M/s | CPU/exp µs | system CPU s |
|---|---|---:|---:|---:|---:|
| L20 (128 M cap) | 28 cores of socket 0 (default of `pilot.py`) | 29.3 | 4.46 | 5.6 | 15 |
| L20 | 14 + 14 cores on the two sockets | 32.3 | 2.89 | 7.9 | 26 |
| L20 | 14 + 14, memory interleaved (`numactl --interleave=all`) | 35.9 | 2.91 | 7.8 | 24 |
| SAB_21_22_117 | 28 cores of socket 0 | 222.4 | 4.36 | 6.0 | 122 |
| SAB_21_22_117 | 14 + 14 | 277.3 | 3.02 | 7.8 | 341 |
| SAB_21_22_117 | 14 + 14, interleaved | 369.2 | 2.85 | 8.1 | 169 |

Spreading the team over the two sockets costs **~33 % of the team rate**; interleaving the memory does not recover
it (the cost is the cross-socket traffic on the shard-lock and TT lines, not where the pages live). A 28-core job
must be pinned to one socket (as the pilot harness does); two such jobs fit a node, one per socket, each on its own
NUMA node's memory (first touch). With threads on one socket every anonymous page of the job was on that node
(trace, `numa_maps`).

### 10.7 Huge pages for the table (correction 8)

The table is mapped with `MADV_HUGEPAGE` (THP `enabled=madvise`, `defrag=madvise`, kernel 6.8), but on nodes whose
memory is fragmented by earlier jobs the faults fell back to 4 KiB pages: 0.5 GB of the 48 GiB table were huge
pages in 37176. `MADV_COLLAPSE` alone on untouched ranges fails (37188: 0 of 2 050 chunks); **populating each
2 MiB range (`MADV_POPULATE_WRITE`) and then collapsing it** works (37189: 2 050 of 2 050 chunks for 4 GiB in
0.32–0.36 s; the 32 GiB table fully on huge pages per the trace). Correction 8 (`35cbf84`) does this before the team
starts, the job's threads splitting the ranges; `DAMA_PAR_HUGE=0` turns it off. 37189 (cpu04, 3 runs per row,
28 cores, same binary):

| job | huge pages | wall s (median) | team rate M/s | CPU/exp µs | system CPU s | start/exit s |
|---|---|---:|---:|---:|---:|---:|
| L20 (128 M cap) | off | 33.4 | 4.09 | 5.2 | 18.0 | 2.9 |
| L20 | **on** | 33.4 | **4.29** | 5.2 | **7.9** | 2.5 |
| SAB_21_22_117 | off | 211.4 | 3.63 | 6.4 | 122.0 | 6.4 |
| SAB_21_22_117 | **on** | **189.3** | **4.16** | 6.2 | **56.7** | **3.1** |

+5 % team rate on the 4 GiB table, **+15 % on the 32 GiB table**, half the system CPU (page faults and TLB
shootdowns), and a faster process exit (fewer pages to unmap). The gain grows with the table, so on the 48 GiB
slow-exit tables it should be at least as large.

## 11. Result table: Astra's code against the corrected code (cpu05 empty, medians of 3 runs)

Corrected = corrections 1–5 (`4861822`; correction 7 changes only memory). L20: Astra's rows 37144, corrected rows
37151, cap 128 M expansions (the frozen 64 M cap is hit too often at 28 cores to measure closing time).
SAB_21_22_117: both in 37151, interleaved, 32 GiB table. All 36 runs closed and were accepted by the unmodified
verifier. Rate = expansions / team seconds; CPU/exp = exclusive thread CPU per sampled expansion; serial = wall − team.

| job | cores | code | wall s (range) | expansions M (range) | rate M/s | CPU/exp µs | serial s | idle | duplicated | discarded |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L20 | 1 | legacy worker (37112) | 78.8 | 43.6 | 0.64 | 1.8 | 12 | 0 % | – | – |
| L20 | 28 | Astra | 47.4 (44.5–62.6) | 65 (57–119) | 2.21 | 10.5 | 17.9 | 43 % | 19 % | 27 % |
| L20 | 28 | corrected | **27.2** (23.2–29.3) | 54 (40–58) | 4.24 | 5.8 | 14.5 | 55 % | 13 % | 23 % |
| L20 | 14 | Astra | 45.5 (33.6–50.2) | 74 (44–92) | 2.43 | 5.4 | 15.1 | 34 % | 23 % | 32 % |
| L20 | 14 | corrected | **32.3** (28.0–36.2) | 70 (52–95) | 3.91 | 3.5 | 14.5 | 44 % | 18 % | 28 % |
| L20 | 7 | Astra | 43.0 (39.8–43.6) | 54 (50–57) | 1.90 | 3.7 | 13.5 | 30 % | 23 % | 28 % |
| L20 | 7 | corrected | **32.1** (30.5–33.6) | 46 (41–48) | 2.43 | 3.0 | 13.6 | 36 % | 21 % | 24 % |
| SAB_21_22_117 | 28 | Astra | 294.0 (290.5–323.4) | 547 (537–655) | 2.25 | 10.6 | 49.5 | 25 % | 27 % | 39 % |
| SAB_21_22_117 | 28 | corrected | **163.4** (130.2–174.5) | 512 (409–523) | 4.35 | 6.1 | 43.7 | 31 % | 22 % | 39 % |
| SAB_21_22_117 | 14 | Astra | 262.9 (230.2–284.9) | 468 (436–526) | 2.28 | 5.8 | 55.0 | 23 % | 27 % | 34 % |
| SAB_21_22_117 | 14 | corrected | **149.1** (147.4–239.8) | 422 (417–672) | 3.73 | 4.0 | 37.1 | 26 % | 26 % | 40 % |
| SAB_21_22_117 | 7 | Astra | 376.7 (326.3–519.1) | 577 (511–837) | 1.83 | 4.0 | 62.4 | 16 % | 32 % | 34 % |
| SAB_21_22_117 | 7 | corrected | **262.8** (199.5–408.7) | 476 (373–788) | 2.27 | 3.4 | 53.2 | 17 % | 32 % | 32 % |
| SAB_21_22_061 | 28 | corrected, 48 GiB (37151) | 433.7 | 1 480 | 4.58 | 5.7 | 110.9 | 29 % | 24 % | 37 % |

Speed-ups of the corrected code: L20 1.74× / 1.41× / 1.34× at 28 / 14 / 7 cores against Astra's code, **2.9×
against the legacy worker at 28 cores**; SAB_21_22_117 1.80× / 1.76× / 1.43×, **7.8× against today's 28-core
manager (1 267 s)**; SAB_21_22_061 10.8× against the manager (4 686 s), AW_23_24_35 9.1× (padded only, 37129).

**Amdahl, updated.** Serial frame of the corrected code: L20 14.5 s, SAB_21_22_117 37–53 s, SAB_21_22_061 111 s.
Wall = serial + expansions / team rate.
At 28 cores the serial frame is 53 % of the wall on L20, 27 % on SAB_21_22_117 and 26 % on SAB_21_22_061. Even with
an infinitely fast team the walls could not go below 14.5 / 44 / 111 s; the next gains are, in order, the serial
frame (verification by the unmodified verifier 6–42 s, merge 1.4–32 s, extraction + writes + self-check 4–29 s,
process start/exit 2.7–8.4 s), the run-to-run expansion count, and the team rate at 28 cores.

**One thread on SAB_21_22_117** (37157, `--threads 1`, i.e. the serial search inside the parallel binary, 32 GiB
table, 2 400 s cap): **not closed** after 2.56 G expansions at 1.07 M/s. The teams close the same exit with 0.41–0.84 G
expansions. On this exit the team does not just divide the work: it needs 3–6× fewer expansions than one thread
(more than 14× faster at 28 cores).

**Profile on SAB_21_22_117** (profile build, one run each, 37157, shares of team thread time):

| | search | shard-lock acquire | under shard lock | classification | ticket | scheduler |
|---|---:|---:|---:|---:|---:|---:|
| Astra 28 | 5 % | 35 % | 53 % | 4 % | 1 % | 2 % |
| corrected 28 | 13 % | 32 % | 38 % | 12 % | 3 % | 1 % |
| corrected 14 | 14 % | 29 % | 41 % | 11 % | 3 % | 0 % |
| corrected 7 | 16 % | 25 % | 43 % | 12 % | 3 % | 0 % |

Same picture as L20: after the corrections ~70 % of team thread time is the shard-locked table access.

**28 against 14 cores.** With the corrections the team rate still grows only 9–16 % from 14 to 28 cores (L20 3.91 →
4.24, SAB_21_22_117 3.73 → 4.35 M/s) while the CPU per expansion grows 4.0 → 6.1 µs: the shard-locked TT
lookups (§9 profile) remain the limit of the 28-core team.

## 12. Design points left open (for Astra and for the serial-tail agents)

### 12.1 Archive out of memory

On slow exits the archive, not the table, bounds a job (SAB_21_22_178 stopped at 537 M records, §10.5). What the
**search** reads from the archive while the team runs (`parallel.cpp` at `a93251a` + corrections):

| where | when | what it needs |
|---|---|---|
| `state()` | every child lookup whose TT entry is missing or a `Conf` copy (≈ 2 per expansion, the inserts, plus TT misses) | presence of the key, and `np` (Dim or ConfCerto) and `rank` |
| `state()` re-check before insert | same | presence only |
| `publish_one()`, `component()` | every publication (≈ 0.11 per expansion) | presence and `np` (contradiction check), then append |
| `donate()` | each candidate child considered for donation | presence only |

So the team needs, per lookup, **presence + `np` + `rank`** (rank only for losses), at a rate of the order of
10 M lookups/s at 28 cores, almost all of them misses. The witness and the choice bit are needed only by the
extractor (and closure) after the team. Proven nodes are also mirrored into the TT as `Dim`/`Conf` copies
(`mark_copy`), which serve most hits while they survive replacement.

Hence a disk archive would not slow the team if it kept in memory a **presence index** (key → np, rank; or a
filter plus the small `Conf` subset) and appended the full records (key, witness, rank, flags; 32–48 B) to a
node-local log on `$SCRATCH`, written sequentially, read back at extraction. Memory would fall from ≈ 220 B per
record at the merge peak (shard slot 48 B + merged slot 64 B at 37–75 % load) to the index alone. The extractor
then needs either the log loaded into a map (memory again, but after the TT is freed) or an on-disk index; that
choice belongs to the serial-tail work, which owns the merge and the extractor.

### 12.2 Shared-table access (§9, Astra)

~70 % of a team thread's time is spent acquiring and holding TT shard locks; from 14 to 28 cores the rate grows
only 9–16 %. Directions in §9.

### 12.3 Huge pages

Settled by correction 8 (§10.7).
