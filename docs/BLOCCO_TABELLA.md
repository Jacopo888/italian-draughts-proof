# Reducing transposition-table lock cost

## Starting point and acceptance criteria

Worktree `sol/blocco-tt`, base `2c56f92`. Job 37531, supplied by the coordinator, measured 17–22% of thread wall time acquiring TT shard locks, about 3.4 acquisitions per expansion at 205 ns on average. Its 28-core teams ran at roughly 8–8.6 M expansions/s with a 48 GiB table. The earlier rate work and its cache-coherence measurements are in `PORTATA_PER_NODO.md` in `dama-portata`. The current call-site audit is job 37565 in `dama-raggi-lav`.

Acceptance requires a median rate gain of at least 10% at 28 cores and at 13 cores with a second 13-core team on the same socket. Compare at least three matched, alternating-socket rounds with the campaign switches and equal tables. Report RSS and independently verified wall to closure on SAB_21_22_117 and L20. Run parallel and gara fixtures in Release and ThreadSanitizer with the switch off and on, and compare the legacy executable against `2c56f92`. Keep the shipping switch off by default.

## Designs considered

1. Move routine TT writes to a bucket-local gate in existing record padding. Mark buckets that may have an archived witness, so a writer can establish a definite archive miss under the same gate. Keep archive operations and component publication under the original shard locks. This targets the lock-line transfer on both updates and new entries. Retain full-key checks, non-reused revisions, victim classes and witness publication ordering.
2. Reject stale write-backs from a lock-free revision scan. This only removes work already destined to be rejected. Its value depends on the audit's write-back frequency and rejection rate.
3. More shard locks or a different spin count. Extra shards change archive allocation, and spin tuning targets the contended fraction. Job 37565 already tests higher spin counts. The earlier write-prefetch experiment in `INDAGINE_PAVIMENTO_PARALLELA.md` regressed.

## Status

Cluster job **37575** (`sol-soltt`, cpu03) was submitted through the wrapper after the account returned to three running jobs and the node inventory confirmed an idle node with the complete database. It is the first measurement of the bucket gate. The job is isolated under the wrapper's `soltt` paths.

Job 37575 stopped during the TSan build because the instrumented `solver_rules_hash` generator hit `ThreadSanitizer: unexpected memory mapping`. The fixture runs already disabled ASLR. The job script now also runs the TSan build under `setarch ... -R`, as `tools/gara/job.sh` does. Job 37575 produced no timing rows.

Retry **37576** ran on cpu03. Both parallel fixture suites passed in Release and ThreadSanitizer with the gate off and on. `LEGACY IDENTICAL` against `2c56f92`: `a629e7e01bca43a2031afe06f1bcc160ea9f50337ac8156256809c87125fa026`. Both Release fixture suites and replay also passed locally under `nice -n 19`. Two 7-worker cyclic graphs with a single four-slot bucket passed six local Release repetitions per switch state with saturation replacement enabled. Their proofs verified and the non-loss graph replaced archived TT copies.

Job 37576 then stopped at the replay import because the submission omitted `manager/`, which supplies `gestore`. It produced no timing rows. The next submission includes `manager/`.

Job **37577** started on idle cpu03 with `manager/` included. It repeats the correctness checks and runs the paired measurements. The candidate solver source is the same as in 37575 and 37576.

37577 repeated all four fixture combinations successfully, passed replay, and confirmed `LEGACY IDENTICAL` (`99c349fe51c785a8d07f96832f538f3772dabf52b2ef7dfbbd6db6c5c7cfd211` for both builds inside that job).

## Variant under test

`DAMA_TT_BUCKET_GATE=1` enables the bucket gate in the existing versioned production layout. The serial executable and experimental layouts keep their original representations. The versioned record is still 40 bytes and the bucket is still 160 bytes. The gate, 16-bit archive hint mask, per-bucket revision and reuse-generation marker occupy former key padding. The gate holds no separately allocated memory. The replacement rule still compares age only within a bucket. The per-worker insert and replacement counts provide exact occupancy at join when the occupancy lever is enabled.

The separate call-site audit (job 37565, first 134 run with both split levels) measured 2.28 insert acquisitions per expansion at 208 ns and 1.00 write-back acquisition at 154 ns. Together these accounted for 96% of shard acquisition time. Its 16 busiest shards accounted for 6.8% of the wait versus 6.25% under uniform sharing. This supports targeting acquisitions in `state` and `update` across the table.

An unset hint bit under a bucket's gate proves that the archive has no visible witness for the key. A set bit can be a hash collision and triggers the original full-key lookup. Slow writers take the shard before the bucket. The thread releases the bucket before trying to acquire a shard on a possible hit. A single publication inserts the archive record under its shard lock, then sets the hint and exposes the mirror under the bucket gate. For components every archived member is inserted and marked before any mirror is published. The loss path still takes its rank from the archive. Lock-free TT readers retain their existing full-key and version validation.

## Measurement procedure

`tools/tt_lock/job.sh` builds Release binaries from the candidate and `2c56f92` at identical paths for the legacy hash comparison. It checks both fixture suites in Release and TSan with the gate off and on, and runs the replay test. `tools/tt_lock/measure.py` compares separate base and candidate Release binaries in three alternating-socket rounds for 134 and W18. Each team runs to an equal-work cap of 1.25 G expansions at 28 cores (48 GiB TT) or 750 M expansions at 13 cores (24 GiB TT). At 13 cores both teams on a socket run the same arm. The 1 s Kingsrow root lists come from `tools/gara`, and the matching second-level lists were copied from job 37534's results in `dama-raggi-lav`. The four-team row uses the same 96 GiB total TT allocation as the two-team row.

Closure checks use the existing 117 and L20 inputs, the saturation lever and the ordinary conditional root split. These two checks use the established closure setup without forcing a move order. The full two-level campaign setup is measured on the hard exits and exercised by the gara fixtures. The test records wall to acceptance by the unmodified verifier, team rate from worker expansions and `team_ns`, and peak RSS. Profile runs separately compare shard acquisition plus bucket acquisition time with the release rate measured independently. The profile baseline uses the candidate executable with the switch off so time categories match.

From the worktree root in Git Bash, prepare and submit after checking account slots and the full-DB node inventory.

```bash
git archive 2c56f92 solver | gzip > tools/tt_lock/base-solver.tar.gz
SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh soltt 28 120 200 tools/tt_lock/job.sh core egdb egdb_raw docs solver verify tools manager
```

## Initial bucket gate, job 37577 on cpu03

All 36 Release rate runs stayed open at their matched expansion caps. Rates are in M expansions/s. At 13 cores the three round figures are the means of the two teams on the socket. The ranges in the median columns cover individual teams. The raw data record affinity, occupancy, cap, line status and timings for each team in `runs.jsonl`.

| Exit | Cores per team | Base rounds | Gate rounds | Base median (range) | Gate median (range) | Gain |
|---|---:|---|---|---|---|---:|
| 134 | 28 | 8.825, 7.733, 8.770 | 9.424, 10.335, 9.673 | 8.770 (7.733–8.825) | 9.673 (9.424–10.335) | +10.3% |
| 134 | 13 | 4.716, 4.467, 4.688 | 5.136, 5.327, 5.189 | 4.688 (4.358–4.757) | 5.189 (5.095–5.394) | +10.7% |
| W18 | 28 | 7.756, 7.796, 7.676 | 6.365, 7.547, 7.952 | 7.756 (7.676–7.796) | 7.547 (6.365–7.952) | −2.7% |
| W18 | 13 | 4.566, 4.291, 4.558 | 4.895, 5.060, 4.619 | 4.558 (4.174–4.573) | 4.895 (4.282–5.162) | +7.4% |

The geometric mean of the exit speedups was **+3.6% at 28** and **+9.0% at 13**. The initial design misses the target. The largest slowdown was W18 round 1 at 28 cores (−17.9%). A second-level line proved its move at 662 M tickets in that base run and 1.135 G in the gate run. The matching round 2 line proved its move at 584 M and 908 M tickets. The 134 round 1 tables reached 97.6% occupancy in both arms.

| Exit | Cores per team | Median shard calls per expansion, base → gate | Base peak RSS GiB, median (range) | Gate peak RSS GiB, median (range) |
|---|---:|---:|---|---|
| 134 | 28 | 3.248 → 0.312 | 71.73 (71.46–71.79) | 71.77 (70.36–72.05) |
| 134 | 13 | 3.297 → 0.286 | 42.28 (41.90–42.49) | 41.72 (41.51–42.33) |
| W18 | 28 | 3.409 → 0.570 | 60.53 (60.46–61.24) | 60.34 (60.03–61.48) |
| W18 | 13 | 3.401 → 0.418 | 33.42 (33.00–34.21) | 33.22 (32.94–33.59) |

All 12 closure certificates were accepted by the unmodified verifier. Wall to acceptance includes solver startup, search, certificate output and independent verification. L20's median increased 0.55 s, within the 0.66 s baseline spread. Median 117 wall was comparable. The gate used 0.74 GiB more median peak RSS on 117, with a wider spread in expansions to closure. These rows do not establish the memory criterion.

| Exit | Base wall, rounds (s) | Gate wall, rounds (s) | Base median (range), s | Gate median (range), s | Base peak RSS GiB, median (range) | Gate peak RSS GiB, median (range) |
|---|---|---|---|---|---|---|
| SAB_21_22_117 | 90.34, 83.63, 72.08 | 83.39, 102.57, 56.52 | 83.63 (72.08–90.34) | 83.39 (56.52–102.57) | 42.33 (42.19–42.44) | 43.07 (40.35–44.37) |
| L20 | 16.75, 16.58, 17.24 | 17.86, 17.31, 16.43 | 16.75 (16.58–17.24) | 17.31 (16.43–17.86) | 10.81 (10.29–11.12) | 11.06 (10.85–11.25) |

Two alternating profile rounds on W18 used 750 M expansions per 28-core team or 500 M per 13-core team. The timing shares sum the categories of all physical threads and report medians across the teams. The indicated ranges cover individual teams.

| Cores per team | Base shard wait | Gate shard wait | Gate bucket wait | Base → gate total TT lock time | Base → gate scheduler wait |
|---|---|---|---|---|---|
| 28 | 13.48% (13.29–13.67) | 2.14% (1.99–2.29) | 2.40% (2.38–2.43) | 13.48% → 4.54% (4.37–4.71) | 18.48% → 23.39% |
| 13 | 13.58% (13.39–13.71) | 1.34% (1.28–1.39) | 3.46% (3.44–3.49) | 13.58% → 4.81% (4.72–4.84) | 0.63% → 0.89% |

Profile rates were 5.882 → 6.732 M/s at 28 cores and 3.894 → 4.634 M/s at 13. The shorter instrumented runs measure the lock cost. The preceding Release runs are the throughput decision. Job 37577 completed and the wrapper returned all 60 rows under `_cluster/soltt/37577/`. PBS last reported about 164 GiB peak memory for the whole job.

The extra one-bucket cyclic cases also passed locally under TSan with saturation replacement, six repetitions per switch state. Every result verified and each switch state exercised archive-copy eviction. A first TSan probe used a per-run eviction assertion, which failed on a verified baseline run whose schedule evicted open entries only. The repeated check requires archive-copy eviction across the set and exact final occupancy in each non-loss graph run.

## Follow-up prototype

The first job runs the initial solver snapshot. A follow-up is being checked locally while its remaining pairs run. A write-back first locates its revision with atomic reads in the bucket. Retired revisions cannot reappear during the team, so the search can discard a missing revision before acquiring a gate. On a candidate hit it takes the gate and checks the full key, revision and open state. It avoids loading the old proof numbers, which the activation supplies. A post-classification lookup under the gate uses the existing stable full-key lookup. The upper half of the bucket revision is written on carry. Donation scans use the same negative archive-hint test as classification misses, removing shard acquisitions from the scheduler critical section when the bucket proves absence. The original snapshot is saved locally under `build/soltt-v1` until the median rate decision.

The follow-up retains atomic payload loads even under the gate because optimistic readers can hold `atomic_ref`s on the same fields. A locked snapshot needs only its first revision read. The final follow-up passed the local parallel and gara suites and the one-bucket saturation checks in Release and ThreadSanitizer with the switch off and on. The gara suite passed again with the gate and saturation replacement enabled under both builds.

Cluster job **37587** began on cpu03 after 37577 completed. The inventory showed two other account jobs and an idle cpu03 with the full database. It repeats the same matched rate, closure and profile plan with the follow-up source. The driver also records worker CPU time and scheduler lock samples. The job writes hashes of the exact solver sources and binaries and rebuilds the TSan and profile targets from scratch.

37587 passed the parallel and gara fixtures in Release and TSan with the switch off and on, plus replay. `LEGACY IDENTICAL` matched `ce00d51024f7bd7df43d95d8cf6ff92b869ee984f983f09dd9e0dce895d4cc8c` inside the job. Paired timings started with both physical sockets available.

### Release rates on cpu03

All 36 Release rate runs reached the matched caps and stayed open. Both split levels appeared in the output. Round means and medians use the same method as 37577. Rates are in M expansions/s.

| Exit | Cores per team | Base rounds | Gate rounds | Base median (range) | Gate median (range) | Gain |
|---|---:|---|---|---|---|---:|
| 134 | 28 | 8.685, 7.972, 8.800 | 10.037, 10.932, 9.759 | 8.685 (7.972–8.800) | 10.037 (9.759–10.932) | +15.6% |
| 134 | 13 | 4.690, 4.541, 4.578 | 5.198, 5.428, 5.164 | 4.578 (4.459–4.702) | 5.198 (5.150–5.490) | +13.6% |
| W18 | 28 | 7.426, 7.123, 7.446 | 8.635, 7.452, 9.412 | 7.426 (7.123–7.446) | 8.635 (7.452–9.412) | +16.3% |
| W18 | 13 | 4.370, 4.278, 4.499 | 4.970, 5.240, 4.987 | 4.370 (4.237–4.519) | 4.987 (4.936–5.282) | +14.1% |

The geometric mean of exit speedups was **+15.9% at 28 cores** and **+13.8% at 13**. Both exits cleared 10% at each size. W18 still showed schedule-dependent spread. At 28 cores in round 2, a second-level line proved its move after 832 M tickets in the base run and stayed open in the gate run. The round's rate gain was 4.6%.

| Exit | Cores per team | Median shard calls per expansion, base → gate | Base peak RSS GiB, median (range) | Gate peak RSS GiB, median (range) |
|---|---:|---:|---|---|
| 134 | 28 | 3.252 → 0.234 | 71.24 (71.19–71.25) | 71.65 (70.88–72.31) |
| 134 | 13 | 3.314 → 0.238 | 42.05 (41.47–42.42) | 41.87 (41.52–42.15) |
| W18 | 28 | 3.448 → 0.263 | 60.48 (59.56–60.60) | 60.35 (59.61–61.48) |
| W18 | 13 | 3.459 → 0.252 | 33.32 (33.23–33.47) | 33.30 (32.85–33.51) |

### Verified closures on cpu03

The unmodified verifier accepted all 12 certificates. Median verified wall rose 4.39 s on 117, within the 24.53 s baseline spread, and fell 2.86 s on L20. The gate's 117 runs reached closure after 535–655 M expansions versus 458–556 M in the base, so their RSS comparison mixes allocation and the amount of search work.

| Exit | Base wall, rounds (s) | Gate wall, rounds (s) | Base median (range), s | Gate median (range), s | Base peak RSS GiB, median (range) | Gate peak RSS GiB, median (range) |
|---|---|---|---|---|---|---|
| SAB_21_22_117 | 93.34, 71.48, 68.82 | 88.19, 75.87, 74.67 | 71.48 (68.82–93.34) | 75.87 (74.67–88.19) | 41.17 (40.21–44.15) | 43.23 (43.23–43.74) |
| L20 | 17.61, 15.32, 20.11 | 14.15, 16.85, 14.74 | 17.61 (15.32–20.11) | 14.74 (14.15–16.85) | 10.63 (9.80–11.79) | 10.46 (10.41–11.44) |

The RSS medians on 134 at 28 cores and 117 at closure increased by 0.41 and 2.06 GiB. The TT and archive have the same configured capacities.

### Lock acquisition profile on W18

The smaller diagnostic caps and two balanced pairs are the same as in 37577. Ranges cover individual teams.

| Cores per team | Base shard wait | Gate shard wait | Gate bucket wait | Base → gate total TT lock time | Base → gate scheduler wait |
|---|---|---|---|---|---|
| 28 | 15.18% (13.64–16.73) | 2.02% (1.99–2.06) | 2.79% (2.76–2.81) | 15.18% → 4.81% (4.75–4.87) | 14.69% → 10.81% |
| 13 | 13.57% (13.26–14.10) | 1.20% (1.19–1.22) | 3.31% (3.27–3.39) | 13.57% → 4.52% (4.47–4.58) | 0.47% → 0.60% |

The profile rates were 6.299 → 7.866 M/s at 28 cores and 3.907 → 4.648 M/s at 13. The more expensive scheduler path from job 37577 was not reproduced in the follow-up. Job 37587 completed and the wrapper returned all 60 rows, the fixture logs and source hashes under `_cluster/soltt/37587/`. Its solver sources match the worktree.

## Matched-work memory check

The targeted check repeats 134 at the same cap and runs 117 at an equal-work cap of 350 M before closure. It records resident TT bytes and archive allocated bytes and records as well as peak RSS. Each exit gets four alternating pairs to balance sockets. The test uses the solver source from 37587. Submit through the standard wrapper with `tools/tt_lock/memory_job.sh` as the job body and the same source directories.

Job **37589** was submitted after 37587 ended, with two other account jobs and cpu03 idle with the full database. It is the matched-work memory check.

All 16 runs reached their caps. Resident TT and archive allocation matched exactly in every run of each exit. Peak RSS fell in all four 134 pairs and rose in three of the four 117 pairs. The median 117 increase was 0.32 GiB and falls within the baseline spread. The four balanced 134 pairs independently reproduced the 28-core speedup. Job 37589 repeated the successful Release and TSan checks and legacy hash comparison, and the wrapper returned `_cluster/soltt/37589/runs.jsonl`.

| Exit | Base peak RSS rounds (GiB) | Gate peak RSS rounds (GiB) | Base → gate median peak RSS (GiB) | Resident TT bytes, both | Allocated archive bytes, both | Base → gate median M expansions/s (ranges) |
|---|---|---|---|---:|---:|---|
| 134 | 71.31, 72.11, 71.65, 71.49 | 70.94, 70.63, 71.22, 70.85 | 71.57 → 70.89 | 51,541,704,704 | 3,075,332,096 | 8.613 (8.065–8.869) → 9.922 (9.668–10.562) |
| SAB_21_22_117 | 37.81, 38.48, 38.57, 39.08 | 38.83, 39.46, 38.86, 38.24 | 38.53 → 38.84 | 34,363,932,672 | 800,537,344 | 9.265 (9.057–9.466) → 11.239 (10.917–11.502) |

The follow-up diagnostic at the 117 cap uses the profile build for both arms and inspects the existing anonymous and file-backed RSS counters in `fasi.txt`. Use `tools/tt_lock/memory_profile_job.sh` as the wrapper job body. This separates mapped file RSS and anonymous RSS at phase boundaries. The peak of each subcategory is not measured by these marks.

Cluster job **37590** was submitted after 37589 ended, with cpu03 idle and the full database present. It runs four alternating 117 pairs with the same 350 M cap and 32 GiB TT as the matched-work memory check.

All eight runs reached the cap. At `files_written`, the larger RSS changes were in file-backed pages, and the sign changed across the pairs. Median peak RSS across phases was 38.09 GiB (37.70–38.63) base and 38.14 GiB (38.02–38.35) gate. At the same cap the profile rates were 8.227 M/s (7.942–8.506) and 10.236 M/s (9.972–10.491). The wrapper returned the phase counters and logs under `_cluster/soltt/37590/`.

| RSS at `files_written` (MiB) | Base rounds | Gate rounds | Base median (range) | Gate median (range) |
|---|---|---|---|---|
| Anonymous | 34,668, 34,721, 34,702, 34,651 | 34,690, 34,638, 34,688, 34,659 | 34,685 (34,651–34,721) | 34,674 (34,638–34,690) |
| File-backed | 4,053, 4,834, 4,591, 3,953 | 4,580, 4,351, 4,245, 4,457 | 4,322 (3,953–4,834) | 4,404 (4,245–4,580) |

## Delivery status

The follow-up meets the Release rate target on both hard exits at both team sizes and cuts TT lock time on W18. The verified closure results meet the wall-time criterion. Across the first design and follow-up, the unmodified verifier accepted all 24 measured root closures. Job 37590 repeated the fixture, replay and byte-identical legacy checks. The worktree solver hashes match jobs 37587, 37589 and 37590.

The matched-work jobs found equal resident TT and allocated archive sizes. The 117 profile measured comparable anonymous RSS, with larger variation in file-backed pages. A strict guarantee of equal or lower total peak RSS per team remains unverified. The hard exits were capped before root closure. Their time to a complete proof is also unverified. The enabled change remains opt-in through `DAMA_TT_BUCKET_GATE=1`; the default selects the base shard-lock path. The work is uncommitted at `2c56f92`.

## Review and integration (Claude Opus, branch `opus/blocco-tt-rev`)

Independent review of bb38ced made from the code before reading the sections above, then integration onto
`opus/gara-satura` 390e063 (soft shares of 91a7f98 and later), tests, and a paired measurement to verified
closure. In this section "measured" means a number from a run named here; "proved" means an argument from the
code given here; everything else is marked as inference.

### Locking protocol as read from the code

Bucket state lives in former key padding of the versioned 40-byte record: `slots[0].key.gate` is the gate byte
(CAS 0→1 with acquire, store 0 with release, spin with `pause`, yield every 64 spins, no parking);
`slots[0].key.bucket_data` the 16-bit archive hint mask (bit `(h >> 8) & 15`); `slots[1..2].key.bucket_data`
a 32-bit per-bucket revision counter; `slots[1].key.gate` a table-generation stamp. All of them are read and
written only by a thread holding the gate, except the gate byte itself (atomic).

Holders, with the switch on (`DAMA_TT_BUCKET_GATE=1`), in `solver/src/parallel.cpp`:

| Path | Locks | Table access |
|---|---|---|
| `state()` first probe (l. 607) | none | seqlock `snapshot` (unchanged) |
| `state()` miss, hint bit clear (l. 626-632, 659-691) | gate | stable `snapshot`, `insert_record` (victim choice, `next_revision`) |
| `state()` miss, hint bit set or published loss (l. 633-657) | gate released, then shard, then gate | archive lookup under shard; insert under shard + gate |
| `update()` direct (gen 0, not a profile-sampled key; l. 723-740) | gate only | lock-free `revision_slot` pre-scan, recheck of revision, state, full key under gate, `store_record` |
| `update()` otherwise (l. 741-752) | shard, then gate | `snapshot`, `store_record` |
| `mark_copy` (from `publish_one` and `component`, both under shard) | shard(s), then gate | sets hint bit, marks the mirror Dim/Conf |
| `component` hint loop (l. 878-884) | shard locks (sorted), then each gate in turn | sets hint bit |
| `locked_snapshot` (`split_review`, trace thread) | shard, then gate | `snapshot` |
| `donate` (l. 1033-1048) | scheduler, then gate; hint set: gate released, shard, gate | `snapshot` |

Ordering is scheduler → shard → gate everywhere; a thread never holds two gates, and never waits for a shard,
the scheduler or another gate while holding a gate (the hint-set paths of `state` and `donate` drop the gate
first). The gate is therefore the innermost lock and adds no cycle: deadlock-free (proved from the list above;
the profile build also calls the saturation registry under a gate, which takes no table lock).

Lock-free readers keep the old seqlock argument: it needs only that the writers of one slot are serialised and
that a slot never shows the same nonzero revision twice. Both hold with the gate (one gate per bucket; a
monotone per-bucket counter). Inside one bucket, the per-bucket revisions order writes exactly as the shard
counter did, so the oldest-open victim and the `DAMA_SATURA_RIMPIAZZO` classes choose the same victims for the
same bucket history; the victim scan is stable under the gate.

Archive hint: a publication inserts the record under its shard lock, then, under the gate, sets the bit and
marks the mirror (`mark_copy`); `component` sets the bits in an earlier gate section and marks later. A writer
that sees the bit clear holds the gate before the publisher's section, so its insert or open answer is ordered
before the publication, and the publisher's later `mark_copy` (same gate) turns that entry into the mirror.
The table state is the one of the old protocol with the reader just before the publication; the cost is at
most a stale open answer, i.e. lost work, never a wrong table state (proved). Every archive insertion during a
team goes through these two paths (the only other `emplace_new`, `parallel_tail.cpp:256`, is the
`DAMA_SERA_REPLAY` loader, which runs no team).

Split lines and claims live under `scheduler_` / `root_m_` and never touch table records; their table reads go
through `locked_snapshot`, which takes the gate when the switch is on.

Switch off: behaviour identical. Differences in the compiled default path: `TTRecord::key` is `TTRecordKey`
(same 16 bytes, padding now zero-initialised and copied); `snapshot` goes through `same_key` (same loads);
`insert_record` has an extra `count_globally` argument equal to the old branch; one more predictable branch on
`levers_.bucket_gate` in `state`, `update`, `mark_copy`, `component`, `donate`, `return_tickets`; `<thread>` and
`<immintrin.h>` included in the parallel build; profile build: evicted record copied with atomic loads, a
`bucket_wait` category not printed when the switch is off. The serial `dama_solver` does not see any of it
(`TTRecordKey` exists only under `SOLVER_PARALLEL`), and was measured byte-identical (below).

### Defects and doubts, ranked

No correctness defect found. Doubts, none blocking:

1. `tt.hpp:507-524` (`BucketGate::lock`). Pure spin, no parking. Its generation reset is dead code in
   `dama_solver_par`, which accepts only `risolvi` (`main.cpp:1706`), so fork-server table reuse never happens
   and `gen3_` is 0. If table reuse were ever enabled for the parallel binary, a job killed while holding a
   gate would leave the byte at 1 in the shared mapping and the next job would hang on that bucket (latent).
2. `parallel.cpp:616/636`. With the gate on, the archive prefetch is issued just before the shard lock on the
   hint-set path and no longer overlaps classification (`DAMA_PORTATA_PREFETCH_ARCHIVIO` is effectively off).
   Rate only.
3. `tt.hpp:504/534`. The hint mask is never cleared within a job; misses on buckets with a colliding bit take
   shard and gate, slower than the old path. Inference, not measured: with 1e9 archived records and a 48 GiB
   table (3.2e8 buckets) about 18 % of bits are set.
4. `parallel.cpp:936-962`. With gate and occupancy lever on, the final occupancy is rebuilt from per-context
   insert and replacement counts (same arithmetic as before; relies on every context being folded; `relief` is
   folded and never recreated). Reporting only.
5. `tt.hpp:23-24`. `immintrin.h` / `_mm_pause` unconditional in the parallel build (x86 only).

No change was made to the solver code relative to bb38ced.

### Integration

`git cherry-pick bb38ced` onto 390e063 applied without conflicts (the soft-share rule of 91a7f98 touches the
refusal before the fork scan in `donate`; the gate touches the fork scan's table read). Commits on
`opus/blocco-tt-rev`: 0df23ad (bb38ced unchanged), 24bb42e (`tools/tt_lock/stress_small.py`, `rev_pairs.py`,
`rev_job.sh`), then this section.

### Tests (measured)

Local (WSL, 8 cores, g++ 15.2) and cluster job 37591 (cpu04, g++ 13.3, 26-28 threads), same sources:

- `parallel_fixtures.py` and `test_gara.py` (which covers the conditional split, the external list, `KR=2` and the
  second level): Release and ThreadSanitizer, gate off and on, each without and with the campaign switches in
  the environment (`DAMA_SATURA_RIMPIAZZO=1 DAMA_GARA_MORBIDE=1`, plus `DAMA_GARA_DIVISA=1
  DAMA_GARA_RIESAME=50` for the parallel fixtures; the gara fixtures set the split themselves and their forced
  root cases exclude `DIVISA`): 16 suite runs, all green on both machines. `tools/par/test_replay.py` green.
- `tools/tt_lock/stress_small.py`: the three cyclic fixtures and random cyclic graphs (fixed seeds), 1, 2 and 4
  buckets (`--voci-tabella 4/8/16`), `DAMA_SATURA_RIMPIAZZO=1`, gate off and on, every result checked against a
  1-thread reference and every certificate checked by the verifier. Job 37591, Release, 26 threads, 25
  repetitions: 1350 runs, gate off 550 proved / 125 at the cap, gate on 552 / 123, 0 failures, 2209 and 2199
  evictions of archive copies. TSan, 26 threads, 4 repetitions: 168 runs, 0 failures, 0 TSan reports. Locally
  (7 threads) 1080 Release and 162 TSan runs, 0 failures. No hang (timeout 300 s per run).
- Legacy `dama_solver` built from 390e063 and from this branch at the same paths: byte-identical
  (`8842d0f81fcef040d82eefcc0cd8b9f026086b5cc377547fd74e3e17ca86feaa`, job 37591).

### Time to verified closure, gate off against gate on (job 37591)

Declared before the run: accepted if no pair fails verification, no run hangs or crashes, the median rate gain
is at least 10 %, and the median time to verified closure is not worse than the gate-off median beyond the
run-to-run spread (taken as the gate-off range of the same exit).

Setup: cpu04 alone, two 26-core teams side by side (one per socket, first 26 physical cores), each pair
started together and waited for; the gate-off side alternates from pair to pair (`tools/tt_lock/rev_pairs.py`
over `tools/gara/gara.py`, same options as plan13). Hard exits: `DAMA_SATURA_RIMPIAZZO=1 DAMA_GARA_DIVISA=1
DAMA_GARA_KR=2 DAMA_GARA_MORBIDE=1 DAMA_GARA_RIESAME=1000000 DAMA_GARA_ELENCO=tools/gara/kr_ordine_<exit>_1s.txt`,
root-only split, 48 GiB table and archive, cap 12 G expansions. SAB_21_22_117: no Kingsrow list exists for it,
so `c117` = the same switches without `KR` and the list (conditional split), `p117` = plain worker; both with
117's established 32 GiB table / 40 GiB archive. Wall = solver start to the verifier's verdict. Rate = sum of
worker expansions over `team_ns`. 30 runs.

| Config | Arm | Runs | Closed | Verified | Wall to verified closure, median (range) s | Expansions to closure, median (G) | Rate median (range) M/s | Peak RSS median (range) GB |
|---|---|---:|---:|---:|---|---:|---|---|
| 134 | off | 3 | 3 | 3 | 852 (767-873) | 6.19 | 7.957 (7.844-8.005) | 103.8 (102.8-109.0) |
| 134 | on | 3 | 3 | 3 | 547 (391-689) | 4.48 | 9.523 (9.408-9.657) | 101.1 (93.6-102.2) |
| 178 | off | 3 | 3 | 3 | 649 (638-745) | 4.60 | 8.233 (8.094-8.394) | 93.2 (93.1-100.3) |
| 178 | on | 3 | **2** | 2 | 740 (526-955) over the 2 closures; **955** counting the open run as ≥ 1366 | 6.31 | 9.477 (9.337-9.709) | 111.2 (87.7-260.9) |
| W18 | off | 3 | 3 | 3 | 874 (819-954) | 5.35 | 7.951 (7.950-7.983) | 95.1 (88.9-96.4) |
| W18 | on | 3 | 3 | 3 | 783 (698-795) | 5.38 | 9.235 (9.215-9.493) | 94.9 (89.2-95.1) |
| 117 campaign | off | 3 | 3 | 3 | 110 (66-118) | 0.67 | 8.373 (8.333-8.461) | 46.5 (43.9-49.4) |
| 117 campaign | on | 3 | 3 | 3 | 74 (62-79) | 0.48 | 10.440 (9.927-10.582) | 45.8 (43.1-46.9) |
| 117 plain | off | 3 | 3 | 3 | 80 (67-83) | 0.46 | 8.458 (8.427-8.590) | 44.2 (43.5-45.0) |
| 117 plain | on | 3 | 3 | 3 | 63 (60-84) | 0.44 | 10.351 (10.337-10.535) | 44.3 (43.9-45.7) |

Per-pair rate gains (gate on / gate off − 1), hard exits: 134 +20.6, +21.4, +18.2 %; 178 +15.4, +15.7,
+15.1 %; W18 +15.7, +19.4, +15.9 %; median **+15.9 %** (9 pairs). 117: campaign +17.3, +27.0, +24.7 %;
plain +20.5, +25.0, +22.2 %. All 29 closures were accepted by the unmodified verifier; the root move proved
was the same in every closed run of an exit (134 7-11, 178 10-14, W18 27-23, 117 19-26). The one open run,
178 pair 1 gate on, stopped at the 12 G cap (`budget_espansioni`, 1366 s, rate 9.34 M/s) while its gate-off
partner closed at 5.19 G; it is not a hang or a crash. Verified certificates of the hard exits are kept on
cpu04 under `/scratch_local/<user>/bloccorev_certificati/<label>/`; job outputs in
`_cluster/bloccorev/37591/` (not committed).

Verdict against the declared criteria:

1. No pair failed verification: met (29/29 accepted, 0 rejected).
2. No hang or crash: met (30 runs, 0 errors; 1 run at the expansion cap).
3. Median rate gain ≥ 10 %: met, +15.9 % over the 9 hard-exit pairs (every one of the 15 pairs ≥ +15.1 %).
4. Time to verified closure not worse than the gate-off median beyond the gate-off range: met on 134 (547 vs
   852 s), W18 (783 vs 874 s), 117 campaign (74 vs 110 s), 117 plain (63 vs 80 s). **Not met on 178**: with the
   open run counted as censored at ≥ 1366 s, the gate-on median is ≥ 955 s against 649 + 107 s; over the two
   closures alone it is 740 s, within. The gate-on 178 runs needed more expansions (4.39, 8.23 and > 12 G
   against 4.44-5.19 G), not a lower rate.

So on job 37591 alone the gate is **not accepted on all four criteria as declared**: criterion 4 fails on 178
(superseded by six more 178 pairs, section "178 settled" below). Inference, not
measured: the extra 178 work looks like schedule-dependent search variance (the gate-on runs of 134 needed
fewer expansions than their partners, those of W18 the same), and three pairs cannot separate it from an
effect of the gate on what the search explores; a decision needs more 178 pairs (or the other exits' rows
pooled, where the gate-on median wall over the 9 hard pairs is 698 s against 852 s, with the open run counted
at its cap).

Memory: peak RSS medians are equal within the ranges except the open 178 run, which peaked at 260.9 GB
(team ended at 1285 s, process at 1366 s). That run is the only one that reached the 12 G cap, so there is no
gate-off run at the cap to compare with; job 37584 (gara, gate off) recorded 183 GB for a 134 run that ended
on `archivio_pieno`. The cause of the peak at the cap was not investigated. PBS did not stop the job although
the two teams together exceeded the 200 GB request during that pair.

### What was not verified

- No other code change than bb38ced: the doubts above remain open (they cost rate or are latent, not
  correctness, by the argument above, which is a code reading, not a formal proof or a model check).
- The archive-hint occupancy and the share of misses that take both locks on long runs (doubt 3) were not
  measured; no profile build was run in this review.
- 178's time to closure (criterion 4) is unresolved with 3 pairs; the 260.9 GB peak at the cap is unexplained.
- 117 was measured without a Kingsrow root list (none exists) and with its own 32 GiB table.
- 13-core teams and the second level (`DAMA_GARA_LIVELLO2`) were not part of this measurement (the second
  level is covered only by the gara fixtures).

### 178 settled (job 37599, coordinator's follow-up)

Job 37599 (cpu04 alone, same sources, the same checks green again: fixtures Release/TSan × gate off/on ×
campaign off/on, replay, legacy `dama_solver` byte-identical inside the job) ran six more 178 pairs with the
campaign's attempt caps: 900 s search cap (`--max-secondi 900`) and `--mib-archivio 40960`, same switches,
26-core teams, gate-off side alternating (socket 0 first). The decision uses all nine pairs; a run counts as
closed when the verifier accepted it and its team searched at most 900 s (applied afterwards to pairs 1-3 of
job 37591, which had a 12 G cap and no time cap). Shard calls per expansion = all shard-lock acquisitions
(`table_lock` calls in `parallel.tsv`) over the run's expansions. `tools/tt_lock/rev178.py`.

| Pair | Gate-off socket | Gate off: closed, wall s, G exp, M/s, shard calls/exp | Gate on: closed, wall s, G exp, M/s, shard calls/exp |
|---:|---:|---|---|
| 1 | 1 | yes, 745, 5.19, 8.094, 3.299 | **no** (12 G cap, 1285 s search), 1366, 12.00, 9.337, 0.598 |
| 2 | 0 | yes, 649, 4.60, 8.394, 3.272 | yes, 526, 4.39, 9.709, 0.417 |
| 3 | 1 | yes, 638, 4.44, 8.233, 3.274 | yes, 955, 8.23, 9.477, 0.516 |
| 4 | 0 | yes, 614, 4.51, 8.395, 3.281 | yes, 468, 3.86, 9.787, 0.385 |
| 5 | 1 | yes, 790, 5.56, 8.144, 3.315 | yes, 591, 4.93, 9.828, 0.430 |
| 6 | 0 | yes, 571, 4.01, 8.344, 3.259 | yes, 480, 3.94, 9.793, 0.383 |
| 7 | 1 | yes, 710, 5.05, 8.297, 3.293 | yes, 502, 4.14, 9.788, 0.403 |
| 8 | 0 | yes, 595, 4.24, 8.352, 3.280 | yes, 454, 3.69, 9.759, 0.377 |
| 9 | 1 | yes, 657, 4.88, 8.260, 3.292 | yes, 559, 4.45, 9.786, 0.405 |

| Arm | Closed within 900 s | Median wall of closures (range) s | Median expansions to closure | Median rate | Median shard calls / exp |
|---|---:|---|---:|---:|---:|
| gate off | 9/9 | 649 (571-790) | 4.60 G | 8.297 M/s | 3.281 |
| gate on | 8/9 | 514 (454-955) | 4.27 G | 9.786 M/s | 0.405 |

Median per-pair rate gain +16.8 % (9 pairs). All 17 closures verified and all proved 10-14. In the six new
pairs the gate-on run closed first every time (wall 454-591 s against 571-790 s), with fewer expansions in
every pair. Peak RSS of the new runs 89.2-99.6 GB per team. Wall includes 60-80 s of certificate output and
verification.

Verdict: the gate does not close 178 less often in any way the data can show: 8/9 against 9/9, the single
miss being pair 1 of the first job, and the gate-on median wall of the closures is 135 s lower. Criterion 4,
recomputed on the nine pairs with the campaign's 900 s rule, is met (gate-on median ≤ gate-off median). With
criteria 1-3 met in job 37591 (and again here: 0 rejected, 0 crashes, +16.8 % rate), **all four declared
criteria are met**. Inference: the pair-1 and pair-3 gate-on runs that needed 8-12 G were schedule-dependent
outliers; nine pairs are not enough to exclude a small effect of the gate on how often such runs occur.

Doubt 3 (hint fallbacks): there is no counter for misses that fell back to both locks, in the profile build or
elsewhere, and none was added. The trace (`DAMA_PAR_TRACE`) has no lock columns. The only existing counter is
the per-worker count of shard-lock acquisitions over the whole run; with the gate on it counts hint-set misses
together with publications, write-backs of profile-sampled keys, split reviews and donation fallbacks, so it is
an upper bound on the fallbacks, with no early/late split. Measured: 0.18-0.20 shard acquisitions per expansion
on 117 runs of 0.38-0.59 G expansions, 0.30-0.47 on 134/W18 closures of 3.2-5.7 G, 0.38-0.52 on 178 closures of
3.7-8.2 G and 0.598 on the 12 G run (gate off: 3.14-3.50 throughout). The count grows with run length, as doubt
3 predicts, but at 12 G it is still about a fifth of the gate-off rate; separating hint fallbacks from
publications would need new instrumentation.
