> English translation of docs/EGDB_VELOCE.md as of commit c3577c1. The Italian original is the authoritative text.

# Fast database reader (`egdb/`)

This document describes `egdb/`, the **fast, untrusted** reader of the Kingsrow database, the measurements made to build it and the next steps. The code and the interface reference are in `egdb/README.md` (in English).

## 1. What it is for

The solver and a future fast version of the coherence scan ask the database for a great many values. The trusted reader `egdb_raw/` is deliberately simple and measures about 320 000 random lookups per second on one thread of the idle laptop. `egdb/` must give **exactly the same answers**, much faster.

**Trust boundary.** `egdb/` lies outside the trusted base (DESIGN 2.4). It may use trusted code (`egdb_raw`: reading of the `.idx1`, format constants, Tunstall tables) and `core/` (positions, capture detection); `egdb_raw/` and `core/` were not modified. No certificate relies on `egdb/`.

**Raw values.** `lookup()` returns the stored value, like `egdb_raw`, also in positions with a capture (where the value has no meaning). The separate function `lookup_checked()` answers `Excluded` if either side has a capture. `egdb/` never turns an excluded position into a leaf (DESIGN 8 ter, point 9).

## 2. How a lookup works

Almost all the cost of an `egdb_raw` lookup is in the **linear scan of the** 4096-byte **block**: to find position number *i* one must sum the code lengths from the start of the block, on average about 2000 bytes. The rest (index, binary search of the block) costs little by comparison. `egdb/` attacks this term first.

The path of a lookup in `egdb/`:

1. **Conversion** from the format of `core` (square *n* = bit *n*−1) to that of the database (bit order reversed within every group of 4): 8 instructions per mask.
2. **Material table.** A fixed table of 2 592 entries, indexed by (black men, black kings, white men, white kings, side to move), says at once: not covered, colour not stored, or which normalised slice and whether the position must be reversed. No map lookups.
3. **Index** (FORMATO 4.3). The three combinatorial ranks use `pext` (BMI2) to remove the occupied squares and a **branchless** colex rank: always 5 steps, and a sentinel bit selects a row of zeros when the pieces run out. The 180° reversal is branchless too: both orientations are computed and one is selected.
4. **Subslice** = index divided by 2^31.
5. **Block: bucket table.** For every subslice, a table `secchiello[indice >> s] = primo blocco possibile`, with buckets from a quarter to half the average span of a block wide; then 0–2 comparisons with the starts of the nearby blocks. It replaces the binary search of `egdb_raw` (up to 17 steps, each a possible cache miss).
6. **Checkpoint line.** For every block a 64-byte cache line: 15 counters that say how many positions precede bytes 256, 512, …, 3840 of the block. A branchless binary search on these 15 values gives the **256-byte segment** that contains the position. The line is built the first time it is needed (a full scan of the block) and then stays. It is the "sub-index" that the Kingsrow DLL also builds in memory (FORMATO 5.2), only sparser.
7. **Segment scan**: at most 256 bytes instead of 4096, 8 bytes per step (one 64-bit load, 8 independent accesses to the length table, a single comparison).
8. **Value** within the code: for codes made of a single run (the great majority) a table gives the virtual value at once; otherwise the run list is walked (FORMATO 5.3), then the `vmap` permutation (FORMATO 5.5).

Additional structures:

- **Small slices in the clear.** Subslices with at most 5 pieces are decoded at opening into arrays of 2 bits per position (29 MB, 60 compressed subslices). The lookup is a single memory access.
- **Batch lookup** (`lookup_batch`, for all successors of a node): a 4-stage software pipeline on groups of 32 positions (index → bucket → block and line → segment byte → decoding). Every stage prefetches the cache lines for all positions before the next stage reads them, so the cache misses of different positions overlap.
- **Two-phase lookup** (`prepare` / `finish`): `prepare` computes index and subslice and prefetches the bucket; `finish` completes.
- **Conditional lookup** (`lookup_if_cheap`): answers only if it is cheap, otherwise `NotCheap`. "Cheap" means: no scan of a 4 KB block and no access to a data page that this process has not already decoded. In practice: immediate answers (no pieces, not covered, not stored, invalid), single values, arrays in the clear, and blocks whose checkpoint line is already built. A built line proves that the process has already read that block, so the page was resident. It does not notice pages evicted in the meantime: on the cluster nodes the database is entirely in RAM, so it does not happen; `mincore()` for every lookup would cost a system call and was not used. It is the same spirit as Gilbert's conditional lookup (block in cache yes/no), adapted to the fact that we map everything.
- **Sequential cursor** (`Cursor`, `decode_values`): walks a slice in index order. Values are decoded by whole runs directly into the buffer (`memset` per run), without searches. The position is updated incrementally: one moves to the next combination of the white kings (Gosper's trick + `pdep` on the free squares), then of the black kings, then of the men; a full `unrank` is needed only when the number of black men on the first row changes. The most frequent step is inline in the header. `rank()` and `unrank()` convert in both directions.
- **Per-thread counters** (`thread_stats`): they exist only in the library compiled with `EGDB_STATS=1` (targets `*_stats`). In the normal build the code that would update them is not compiled.

**Threads.** No locks. After `open()` the only shared write is the construction of the checkpoint lines: whoever needs one first writes it (identical values, relaxed atomic stores, then the state with `release`; readers use `acquire`). Two threads building the same line write the same numbers: it is harmless.

**Memory** (2–8 pieces): block starts + catalogue/vmap 7.3 MB; buckets about 14 MB; checkpoint lines at most 78 MB (virtual memory: a page exists only when someone writes it); arrays in the clear 29 MB. The tables are in anonymous memory with `MADV_HUGEPAGE`; the `.cpr1` are mapped `MAP_SHARED` as in `egdb_raw` (a single copy in the page cache for all processes).

**Safety.** `open()` repeats the structural checks of `egdb_raw` (set of files, `BASE` lines, contiguity and bounds of the streams), so no lookup leaves the stream of its subslice. Every checkpoint line, when it is built, checks that the codes of the block sum exactly to the span declared by the `.idx1`; if not, `FormatError`.

## 3. How it was measured

**The laptop was shared** (a database scan with 8 threads, solver tests): average load 12–14 on 8 logical CPUs, CPU at 1.9 GHz. The absolute times are therefore **inflated by a factor of 3–5** compared with the idle machine (`egdb_raw` measures 7–10 µs per lookup against the 3.1 µs of its README) and fluctuate by ±30 % between one repetition and another. For this reason:

- `egdb_bench` reports, besides wall time, the **thread CPU time** (`CLOCK_THREAD_CPUTIME_ID`), which excludes the time spent waiting for a CPU (but not the contention of the caches and of the hyperthread);
- every measurement is repeated 3 times, the median is reported;
- the A/B comparisons are done in alternating turns (A, B, A, B) and are valid only as ratios;
- to avoid measuring the 9P file system of `/mnt/c` a copy of the 90 files in `~/dama-build/egdb-data` was used (WSL ext4; identical `egdb_raw` manifest: `7a46c08f…d946d`); the tests and measurements use slices up to 7 pieces (515 MB of data) where everything needs to fit in the page cache.

The authoritative measurements will be made by the coordinator on the cluster with the commands of section 7.

## 4. Breakdown of the cost of a lookup

Random lookups on slices from 2 to 7 pieces, `native` build, one thread, CPU time per lookup (median). "L1" = always the same 64 positions (everything in cache: cost of instructions only).

The phases are cumulative (every row measures the path up to that point); in parentheses the increase with respect to the previous row. Column "before": the first working version (v1: colex with loop, reversal with branch, 4-byte scan), same day, same machine but at another time. Column "after": final version (`final_native.tsv`). The step from v1 to the final version on the complete lookup (962 → 604 ns) is **largely laptop noise**: the alternating-turn comparison (experiment 5) shows no significant differences on the random complete lookup. The real jump is the one from `egdb_raw` to `egdb/` (checkpoint lines, buckets, material table, slices in the clear).

| Phase (cumulative) | `egdb_raw` | `egdb/` before (v1) | `egdb/` after |
|---|---|---|---|
| empty loop (measurement) | — | 10 ns | 10 ns |
| conversion core → database | — | 31 ns | 19 ns |
| + normalisation + index | 872 ns | 212 ns | 124 ns (+105) |
| + block (bucket) | (binary search) | 251 ns (+39) | 199 ns (+75) |
| + segment (checkpoint line) | — | 377 ns (+126) | 227 ns (+28) |
| + scan and value = **complete lookup, random** | **6 127 ns** (≈ 2 000 bytes scanned) | 962 ns (+585) | **604 ns** (+377; 127 bytes scanned) |
| complete lookup, always the same 64 positions (L1) | 6 305 ns | — | 287 ns |

Reading the numbers:

- In `egdb_raw` the block scan is about 85 % of the time, and the same time is measured with everything in cache (6 305 against 6 127 ns): it is computation, not memory. The checkpoint lines remove almost all of it: the bytes scanned per block lookup drop from about 2 000 to 127 (counter `bytes_scanned` / `block_lookups` = 65 131 545 / 512 331).
- In `egdb/` three similar terms remain: the index (≈ 105 ns), the segment scan with the decoding of the code (≈ 150 ns of computation, see the L1 row), and the memory waits (≈ 300 ns: difference between random and L1, mostly the segment line and the checkpoint line).
- With the loaded laptop the twin hyperthread is always busy: all computation numbers suffer from it. On the cluster less computation and more memory is expected (much larger data).

## 5. Experiments

All in CPU time per lookup, medians, alternating turns, random lookups 2–7 pieces except where stated. The noise between two turns is ±20–30 %: differences below 20 % are not significant.

| # | Experiment | Result | Outcome |
|---|---|---|---|
| 1 | Checkpoint lines (256-byte segments) against scan from the start of the block (`--no-checkpoints`) | 590–620 ns against 2 290 ns | **kept** (×3.7) |
| 2 | Segment granularity: 128 / 256 / 512 bytes | 577–654 / 588–623 / 673–799 ns | **256 kept**: 128 is not measurably better and doubles the memory of the lines (2 cache lines per block) |
| 3 | Bucket table against binary search on the block starts (`--no-buckets`) | 590–620 against 715–830 ns | **kept** (≈ −20 %) |
| 4 | Huge pages for the tables (`--no-huge-pages`) | 590–620 against 630–690 ns | **kept** (≈ −8 %, at the limit of the noise) |
| 5 | Three builds in alternating turns (3 turns, `breakdown` phase): final (branchless colex + 8-byte scan); 4-byte scan only (`-DEGDB_SCAN8=0`); colex loop + 4-byte scan (`-DEGDB_SCAN8=0 -DEGDB_BRANCHLESS_COLEX=0`) | index on random positions: 137–153 / 158–175 / 162–191 ns. Complete random lookup: 622–773 / 597–662 / 564–598 ns. L1 lookup: 305–338 / 355–501 / 254–287 ns | **mixed**. The branchless index is faster on random positions (−15 %); the 8-byte scan is faster in L1; on the complete random lookup the three variants are within the noise (the loop version even seems a little better). In the L1 case the loop is artificially favoured: with always the same 64 positions the branch predictor learns them. The final version was kept; **to be repeated on the cluster** (the build switches are left in on purpose) |
| 6 | Branchless colex only against colex loop (the rest equal) | simulated search 418–447 against 396–415 ns; random 669–719 against 704–776 ns | even: the branchless one **kept** (it does not depend on the shape of the workload) |
| 7 | Slices in the clear up to 5 pieces against none (`--flat 0`) | search 418–447 against 491–560 ns; random 669–719 against 740–770 ns | **kept** (≈ −12 %, 29 MB) |
| 8 | Slices in the clear up to 6 pieces (`--flat 6`) | random 494–628 ns, search 433–470 ns; 559 MB and 20 s of opening | **option**, not default (see 8) |
| 9 | Batch lookup (4-stage pipeline) against single lookup | random 476–640 against 581–720 ns; search 422–452 against 418–447 ns | **kept** as interface; small gain here because the loaded laptop is limited by computation, not by memory; to be remeasured on the cluster with the 9–10 piece data |
| 10 | `prepare`/`finish` with 8 lookups ahead | random 588 against 718 ns (final measurement; in the A/B tests 545–650 against 580–720); search equal | **kept**, small gain (≈ −15 % on random) |
| 11 | Cursor: most frequent step inline in the header | 37–44 → 19–21 ns per position | **kept** |
| 12 | Direct pointer to the Tunstall tables instead of the local static (`code_tables()`, with initialisation guard) | not separable from the noise | kept (fewer instructions) |

**An error found during the experiments.** The first draft of the branchless reversal (experiment 5) chose the wrong mask for `rev32` of the normalised men; for reversed positions the index left the slice and the lookup answered `Invalid`. It was found by the sample check that `egdb_bench` makes at the start of every workload (`# self-check … mismatches`, 4 586 out of 16 667) and by the difference of the checksums; the unit tests did not see it because they test the index function on already normalised masks. Fixed before all the measurements reported here; the measurements made with the error were redone. Since then the sample check is always active in the benchmark.

**Ideas evaluated and discarded without implementing them** (with the reason):

- *Per-thread cache of decoded blocks*: a block covers on average 266 000 positions, that is 66 KB at 2 bits: a few blocks would fill the L2, and with the checkpoint lines decoding already costs only ~120 bytes of scan.
- *Multi-symbol decoding with byte-pair tables*: 65 536 entries × 30 catalogues = 7.8 MB, does not fit in cache.
- *SIMD with `gather` for the lengths*: on Skylake/Cascade Lake an 8-element `vpgatherdd` costs more than 8 independent scalar loads, which the 8-byte scan already does in parallel.
- *`mincore()` for the conditional lookup*: one system call per lookup, more expensive than the lookup itself.

## 6. Results per workload

Final version, slices from 2 to 7 pieces, `--n 1000000 --reps 3`, medians, CPU time per operation (wall time in parentheses). Files: `~/dama-build/egdb/final_native.tsv`, `final_portable.tsv`, `final_scaling.tsv`, `final_stats.tsv`. **Reminder: shared laptop, absolute times inflated 3–5 times, noise ±30 %; the ratios are what count.**

| Workload | `egdb_raw` | `egdb/` native | speed-up | `egdb/` portable | speed-up |
|---|---|---|---|---|---|
| `random`, single lookup | 6 625 ns (9 068) | 718 ns (1 092) | **×9.2** | 999 ns | ×7.3 |
| `random`, two phases (8 ahead) | | 588 ns (906) | ×11.3 | 973 ns | ×7.5 |
| `random`, batches of 16 | | 624 ns (824) | ×10.6 | 864 ns | ×8.4 |
| `random`, conditional (after the first pass it always answers) | | 747 ns | ×8.9 | 999 ns | ×7.3 |
| `search`, single lookup | 7 739 ns (10 324) | 419 ns (681) | **×18.5** | 630 ns | ×10.6 |
| `search`, batch per node (5.45 successors) | | 422 ns (497) | ×18.3 | 638 ns | ×10.5 |
| `cursor`, values only (`decode_values`) | 3 770–9 820 ns | **3.2–5.7 ns** | ×660–3 100 | 4.6–7.2 ns | ×550–2 200 |
| `cursor`, values and positions (`Cursor`) | | **17–24 ns** | ×155–565 | 107–127 ns | ×31–90 |
| `cursor`, `unrank` + single lookup | | 830–1 270 ns | ×3.8–11 | 1 490–2 010 ns | |
| `scan` (slice 2212: cursor + successors of the positions without captures) | 50 932 ns per position | 2 742–2 771 ns | **×18.4** | 4 339–4 634 ns | ×12 |

In the `search` workload (random walks from 7-piece positions): 183 417 nodes, 5.45 successors per node; 27.6 % of the lookups is served by the slices in the clear, 16.7 % by single-valued subslices, 55.3 % by a block (counters of `final_stats.tsv`).

The cursor in the portable build is 5 times slower because without BMI2 `pdep` is a loop; on the cluster the native build is used.

**Two threads** (`final_scaling.tsv`, wall time per lookup, native): `random` single lookup 1 019 → 552 ns, `egdb_raw` 8 384 → 5 533 ns; `search` 637 → 393 ns, `egdb_raw` 9 652 → 5 562 ns. With 2 threads the ratio stays ×10 (`random`) and ×14–15 (`search`). More than 2 threads on the laptop makes no sense tonight; scalability up to 28 threads must be measured on the cluster (section 7).

**With 8 pieces** (`final_native_8.tsv`: `--pieces 2-8 --n 500000 --raw-n 200000`, all 4.6 GiB in the page cache, which on the laptop barely fits): `random` `egdb_raw` 10 084 ns CPU (11 345 wall), `egdb/` single lookup 708 ns (868), batches of 16 640 ns (704): **×14–16**. `search` from 8-piece positions (5.73 successors per node): `egdb_raw` 7 904 ns, `egdb/` 435 ns single, 452 ns (wall) in batches per node: **×17–20**. With larger data the advantage grows, because `egdb_raw` also pays more cache misses in the binary search and in the whole block.

## 7. How to run the benchmark (cluster)

Build and tests (everything in a build folder outside the sources):

```sh
cmake -S egdb -B ~/dama-build/egdb -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/egdb -j 8
cd ~/dama-build/egdb
DAMA_EGDB_DIR=/percorso/db_2_8 ctest --output-on-failure      # unit, unit_native, db_* (portable e native)
```

`egdb_bench` (portable), `egdb_bench_native` (`-march=native`), `egdb_bench_native_stats` (with the counters). TSV output on stdout; `#` comment lines (configuration, memory, equality check with `egdb_raw`, counters). Columns: `workload impl variant threads rep ops seconds ops_per_s ns_per_op speedup_vs_raw cpu_seconds cpu_ns_per_op cpu_speedup_vs_raw checksum extra`. The `checksum` (sum of the values) must be equal for all implementations of the same workload; every workload starts with a sample check `# self-check … 0 mismatches`.

Before the measurements it is advisable to bring the files into the page cache (`cat /percorso/db_2_8/*.cpr1 > /dev/null`), otherwise the first repetition measures the disk.

```sh
DB=/percorso/db_2_8; B=~/dama-build/egdb
# 1. un thread, tutti i carichi, portabile e native (semi fissi, mediane di 5)
$B/egdb_bench        --db $DB --n 2000000 --reps 5 --workloads random,search,cursor,scan,breakdown > portable.tsv
$B/egdb_bench_native --db $DB --n 2000000 --reps 5 --workloads random,search,cursor,scan,breakdown > native.tsv
# 2. scalabilità 1, 2, 4, 8, 16, 28 thread (random e search, egdb_raw compreso)
$B/egdb_bench_native --db $DB --n 4000000 --reps 3 --threads 28 --workloads scaling > scaling.tsv
# 3. contatori (byte scanditi, linee costruite, risposte condizionali)
$B/egdb_bench_native_stats --db $DB --n 1000000 --reps 2 --workloads random,search > stats.tsv
# 4. esperimenti della sezione 5 sull'hardware vero
for x in "" --no-checkpoints --no-buckets --no-huge-pages "--flat 0" "--flat 6" "--prebuild 28"; do
  $B/egdb_bench_native --db $DB --n 2000000 --reps 3 --workloads random,search $x > exp_${x//[- ]/}.tsv
done
# 5. con NUMA: stesso carico con i thread su un solo socket e intercalati
numactl --cpunodebind=0 --membind=0 $B/egdb_bench_native --db $DB --n 4000000 --threads 28 --workloads scaling > numa0.tsv
numactl --interleave=all            $B/egdb_bench_native --db $DB --n 4000000 --threads 28 --workloads scaling > numa_il.tsv
```

Useful options: `--pieces MIN-MAX` (slices considered), `--raw-n` (lookups of `egdb_raw`, which is slow: by default as many as `--n`), `--cursor-n` (positions per slice in the `cursor` workload), `--walk-len` (length of the random walks), `--seed`.

The workloads: `random` = uniform random positions over the stored slices (random orientation and side to move, like `egdb_tool velocita`); `search` = random walks with `core` from positions without captures with the maximum number of pieces, looking up all successors of every node (single, two phases, batch per node, conditional); `cursor` = the largest slice for every number of pieces, values only (`decode_values`), values and positions (`Cursor`), and `unrank` + lookup; `scan` = shape of the coherence scan: cursor over a slice and, for every position without captures, lookup of all successors; `scaling` = `random` and `search` with 1, 2, 4, … N threads; `breakdown` = time of every phase of the lookup.

## 8. Open questions and next steps (10 pieces, cluster)

1. **The real measurements.** On the loaded laptop the reader turns out to be limited by computation; on the cluster, with 117 GB of data and 28 threads, memory latency will count much more. There above all the batch lookup (experiment 9) and the huge pages must be remeasured.
2. **Memory with 9 and 10 pieces.** About 28.7 million blocks: starts and catalogue 172 MB, buckets about 350 MB (resident, per process), checkpoint lines up to 1.8 GB per process (virtual: only the blocks touched). With several jobs per node a **shared checkpoint-line file** is advisable: built once (`prebuild_checkpoints`, 28 threads) and mapped `MAP_SHARED` read-only by all jobs, tied to the identity of the database (manifest). It is not implemented: the interface allows it without changing the lookup path. The same holds for the slices in the clear up to 6 pieces (559 MB per process today).
3. **NUMA.** The page cache puts every page on the node of the thread that read it first; with 2 sockets half of the lookups cross the link between the sockets. To try: warm the cache with `numactl --interleave=all`, or a per-node copy of the hot tables (buckets, lines, slices in the clear), which are small. The checkpoint lines today end up on the node of the first thread that writes them.
4. **TLB.** The auxiliary tables are already in huge pages. The data mapped from the file are not: the page cache of ext4/xfs uses 4 KB pages, and with 117 GB almost every random lookup also misses in the TLB. To try on the cluster: copy the database into a `tmpfs` mounted with `huge=always` (2 MB pages also for files), if the node's memory allows it.
5. **Prebuild or lazy construction.** With lazy construction the first access to a block costs a full scan (4 KB). In the search blocks are reused a lot, so this is fine; for short jobs a `--prebuild 28` (or the shared file of point 2) avoids the initial cost. To be measured: how long the prebuild of 117 GB already in cache takes.
6. **Index.** About 150 ns remain for the index on the loaded laptop. A more aggressive idea: compute the index of the successors incrementally from that of the parent (a move changes 2–3 squares), instead of from scratch.
7. **Non-stored colours at 9–10 pieces** (FORMATO 6): the reader treats them like `egdb_raw` (`NotStored`), but with the real files the differential test must be redone.

## 9. Remarks on `egdb_raw/` and `FORMATO_EGDB.md`

No error found: on 5 000 000 + 5 000 000 + 1 000 000 positions per variant (portable and native) and on 45.6 million positions walked with the cursor, `egdb/` and `egdb_raw` always give the same answer. Some notes, none of which requires a fix:

1. `egdb_raw::Database::lookup` calls `is_valid(p, &why)` with a local `std::string` at every lookup: it costs a little (it does not count compared with the block scan). Performance only.
2. FORMATO 2.3 says that the 2^31 subslices appear already at 7–8 pieces; according to the same table (38 subslices for 38 slices at 7 pieces) no 7-piece slice exceeds 2^31: the first ones are at 8 pieces (97 subslices for 39 slices). The test of the cursor across index 2^31 therefore uses an 8-piece slice. FORMATO 0.1 too ("subslices with indices above 2^31 … under 8 pieces … already exist: for example db8-1313") is consistent with this; only the sentence of 4 ("they already exist at 7–8 pieces") is inaccurate.
3. The 64-byte sub-indices of the DLL (FORMATO 5.2) are the same idea as the checkpoint lines of `egdb/`; `egdb/` uses 15 per block instead of 64, so that they fit in one cache line.
4. The `unit` test of `egdb/` compiles `egdb_raw/tests/unit_tests.cpp` without modifications to use its `--write-synthetic` mode; if that file changes interface, the test of `egdb/` must be adapted.
