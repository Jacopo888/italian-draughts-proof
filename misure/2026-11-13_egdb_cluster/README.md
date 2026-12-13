# Measurements of the fast reader `egdb/` on the cluster (13 November 2026)

PBS job 36393, queue `cpu`, node `cpu01` (2 × Xeon Gold 6238R), 28 cores requested, g++ 13.3.0, 2–8 piece database (manifest `7a46c08f…d946d`) already in memory. Commands: those of `docs/worklog/FAST_EGDB_READER.md` section 7. The `.tsv` files are the full output of `egdb_bench`.

Before the measurements: build without warnings and `ctest` with the database, 8 tests out of 8 passed (`ctest.log`).

## One thread, medians (ns per read)

| Load | `egdb_raw` | `egdb` portable | `egdb` native | Native ratio |
|---|---|---|---|---|
| Random, single read | 1,197 | 272 | 242 | ×4.9 |
| Random, batch of 16 | 1,197 | 177 | 148 | ×8.1 |
| Search-like, single read | 1,094 | 178 | 155 | ×7.0 |
| Search-like, batch per node | 1,094 | 144 | 120 | ×9.1 |
| Shape of the scan (per position, with all successors) | 7,635 | 897 | 717 | ×10.6 |
| Cursor in order, values and positions (per position) | 520–1,243 | 30–40 | 3.4–6.9 | ×110–360 |
| Cursor, values only | 520–1,243 | 1.0–4.8 | 0.9–4.1 | ×250–1,300 |

## Scalability (millions of reads per second, native)

| Threads | Random `egdb_raw` | Random batch 16 | Search `egdb_raw` | Search batch per node |
|---|---|---|---|---|
| 1 | 0.84 | 6.8 | 0.92 | 8.7 |
| 4 | 3.2 | 25.3 | 3.5 | 30.7 |
| 8 | 6.4 | 50.4 | 6.8 | 57.2 |
| 16 | 12.0 | 86.7 | 12.9 | 95.1 |
| 28 | 18.5 | 157.7 | 19.7 | 191.6 |

With `numactl --interleave=all` at 28 threads: 120.8 (random) and 145.8 (search). With the threads bound to socket 0: 107.3 and 124.3. The row without `numactl` remains the best.

## Experiments (one thread, millions of reads per second: random single / random batch / search single / search batch)

| Variant | Values |
|---|---|
| Base | 4.07 / 6.74 / 6.32 / 8.29 |
| Without checkpoint lines | 1.46 / 1.45 / 1.77 / 1.78 |
| Without bucket table | 3.81 / 3.89 / 5.97 / 5.97 |
| Without huge pages | 3.86 / 6.58 / 6.40 / 8.20 |
| Without flat tables | 3.86 / 6.38 / 5.86 / 7.49 |
| Flat tables up to 6 pieces | 4.52 / 7.68 / 6.97 / 9.78 |
| Prebuilt lines | 4.14 / 6.89 / 6.40 / 8.56 |

On the real node the batch with prefetching yields much more than on the laptop (there the gain was small): it is the interface the solver must use.
