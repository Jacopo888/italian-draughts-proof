> English translation of docs/OTTIMIZZAZIONE_EGDB.md as of commit c3577c1. The Italian original is the authoritative text.

# Optimisation of the EGDB reader

The reader stays outside the trusted base. The raw answers must coincide
with `egdb_raw`; the solver must still exclude positions with captures
for either side before using WIN, LOSS or DRAW as leaves.

## Review

The random path includes several serial dependencies: rank, bucket,
block start, checkpoint, compressed data. The batch per node is already the
right choice for the solver. Its public interface does not need to change.

The catalogue and the permutation were read from a separate table even after
reading the checkpoint line. That line's status word has
room for both: bit 0 = ready, bits 1..16 = metadata. Publication
remains release/acquire; concurrent builders write identical values
with atomic operations. The original table remains necessary to build
the lines and for the sequential decoder.

The combinatorial index performs five steps even when a mask contains
zero, one or two pieces. A variant with per-byte contributions
and a table of only 16 elements for the men in the first row were prepared.
The piece count and validity do not depend on the internal order of the
bits of each group of four: this also allows a test that merges
format conversion and flipping.

In the sequential decoder `out - next` could form a pointer before
the destination object. Even if the subsequent accesses came back into the
buffer, that subtraction is not defined by C++. The offsets are now
relative to the start of the requested interval. The tests add intervals
with a start other than zero and independent buffers.

The benchmark printed the errors of the initial check without failing.
Now a discrepancy ends the measurement with an error; the
checksums of the implementations are also compared when the number of operations coincides.
Incomplete conditional passes and sampled references are not
confused with complete passes.

## First comparison on the cluster

Job **36455**: baseline frozen from commit
`e5e17746d7eebcbb851b66758b4df5ffb657dc37`, node `cpu02`, Xeon Gold 6238R,
g++ 13.3.0, `-march=native`. Eight tests out of eight passed, without reducing the
5.000.000 positions of the differential nor the exhaustive scans.
The first differential and the first random pass had many
I/O waits: always distinguish first access and warm regime.

Job **36457**, same processor and node: three alternating rounds; for each,
three repetitions, one million positions, raw reference sampled on
20.000. The table reports the median of the three medians, thread CPU
time in ns per read. Each candidate includes the metadata in the line;
`control` still reads them from the separate table. All the initial checks
gave zero discrepancies and all the native unit tests passed.

| Variant | Random single | Random batch 16 | Search single | Search batch per node |
|---|---:|---:|---:|---:|
| Frozen baseline | 223,9 | 137,6 | 142,0 | 110,3 |
| Control with only the corrections and tools | 225,4 | 134,0 | 140,4 | 111,5 |
| Metadata in the checkpoints | 222,2 | 130,0 | 141,6 | 109,6 |
| Rank by byte | 217,4 | 130,3 | 139,6 | 105,6 |
| Table for the four bits of the first row | 220,6 | 131,4 | 140,2 | 107,0 |
| Prefetch of four rows of the segment | 224,3 | 123,7 | 140,7 | 101,4 |
| Groups of eight | 221,0 | 138,9 | 138,9 | 110,6 |
| Conversion and flipping fused | 219,0 | 131,9 | 140,6 | 108,8 |
| Double buckets | 222,6 | 127,2 | 141,1 | 109,2 |

The clearest advantage is in prefetching the segment's data.
Groups of eight are discarded. Double buckets consume another 14,56 MB
on the available data, about 2,94 MB per GB: before adopting them an
advantage is also needed in the final combination and on the per-node workload. The small
differences on the single read are not enough on their own to choose a variant.

Job **36458**: comparison of the combinations, again three alternating rounds
with three repetitions. `combo` comprises metadata in the line, prefetch of the
four rows, rank by byte and the 16-element table. The columns are
CPU time per read; the large intervals are measured separately.

| Variant | Random 2–8 single / batch | Search 2–8 single / batch | Random 8 only single / batch | Search from 8 single / batch |
|---|---:|---:|---:|---:|
| Baseline | 227,9 / 138,2 | 140,4 / 111,7 | 357,2 / 173,5 | 206,8 / 149,8 |
| Only metadata and extended prefetch | 222,8 / 121,9 | 139,3 / 106,6 | 351,1 / 152,5 | 207,3 / 139,2 |
| combo | 224,6 / 123,2 | 139,8 / 104,7 | 351,5 / 148,8 | 203,1 / 136,8 |
| combo + fused conversion | 217,0 / 117,8 | 130,1 / 100,9 | 344,3 / 145,7 | 200,5 / 134,2 |
| combo + reuse of pair sums | 214,0 / 118,2 | 132,7 / 99,4 | 345,6 / 145,3 | 199,8 / 132,3 |
| combo + groups of 16 | 223,9 / 122,5 | 138,8 / 103,7 | 353,9 / 151,3 | 207,7 / 138,7 |
| combo + double buckets | 225,4 / 121,9 | 138,5 / 104,6 | 355,5 / 146,7 | 204,4 / 137,9 |

The fused conversion and the reuse of the sums are selected for the final
verification together with the combination. The scan already sums eight lengths in
four pairs: at the last step it reuses those sums to choose the correct half
and pair with masks, then examines at most two codes.
It is not a table of symbol pairs and adds no memory.

The groups of 16 and the double buckets are discarded: the additional benefit
is small or inconsistent, above all in the batch per node. Groups of
32 and 256-byte segments remain. The rank by byte uses 24 KiB of constants and three
bit counts, without building tables at opening; the table for the
four bits adds 16 bytes. It is not a growth proportional to the blocks.

## Random read and search: final comparison

Job **36460**, `cpu02`, baseline and optimised version alternating in the
same job. Five rounds of three repetitions for 2–8 pieces, three rounds for
the eight-piece workload; median of the medians of CPU time, ns per read.
The raw reference here reads **all** the positions, including the last
group of successors which can bring the total slightly beyond one million.
The checksums are identical between raw and all the fast entry points.

Kept are the metadata in the checkpoint line, the prefetch of the
four rows, the rank by byte where POPCNT is available, the 16-element
table, the fused conversion and the reuse of the sums in the scan.

| Workload | Baseline | New | Reduction |
|---|---:|---:|---:|
| Random 2–8, single | 256,4 | 244,2 | 4,8% |
| Random 2–8, prepare/finish | 224,9 | 213,6 | 5,0% |
| Random 2–8, batch 16 | 151,2 | 125,8 | 16,8% |
| Search 2–8, single | 160,4 | 150,4 | 6,2% |
| Search 2–8, batch per node | 121,1 | 106,8 | 11,8% |
| Random 8 only, single | 415,6 | 398,2 | 4,2% |
| Random 8 only, batch 16 | 199,3 | 154,1 | 22,7% |
| Search from 8, single | 246,9 | 228,5 | 7,5% |
| Search from 8, batch per node | 171,2 | 136,2 | 20,4% |

The fluctuations between rounds are larger with eight pieces: for example the
new random batch goes from 145,3 to 160,8 ns, the base one from 193,6 to 200,9.
These values must not be compared directly with those of the previous
jobs, in which the raw reference was sampled. The advantage
reported always derives from the comparison within the same job.

The scan of slice 2222, per position with its successors,
goes from 753,7–754,5 to 703,5–704,5 ns using the batch per node.
The separate breakdown finds the index in the raw interface at 33,8–35,5 ns
against 29,6–30,5, and the complete read at 220–224 against 206,9–207,6 ns.
That breakdown still calls `Impl::locate` on masks already converted:
it does not directly measure the saving of the fused conversion of the
`dama::Position` entry point. The complete times in the tables do include it.

## Portability and 28 workers

Job **36463**, new complete round of the eight tests, all passed. The portable
build uses the five-step rank if the compiler does not enable
`POPCNT`. Comparison in the same job, CPU ns per read:

| Portable | Random single / batch | Search single / batch |
|---|---:|---:|
| Baseline | 286,2 / 175,3 | 184,0 / 144,3 |
| Forcing the rank by byte without POPCNT | 279,6 / 167,3 | 202,9 / 141,8 |
| Final default without POPCNT | 285,6 / 155,1 | 175,3 / 135,7 |

The choice avoids a regression in the search and favours the batch entry
point. The native static archive before and after this selection has exactly
the same SHA-256 (`0133b29d…cf415`): the portable choice does not change the native
code measured in job 36460.

At 28 threads in the same Database object, three alternating rounds, five
repetitions of eight million positions, millions of reads per second
from real time:

| Entry point | Baseline | New |
|---|---:|---:|
| Random, single | 97,7 | 102,1 |
| Random, batch 16 | 143,7 | 165,5 |
| Search, single | 141,0 | 151,1 |
| Search, batch per node | 174,9 | 194,0 |

For the **28 separate processes**, each opens its own tables. Three rounds,
28 distinct seeds, seven repetitions on at least 500.000 positions. Median
of the 84 per-process medians, real ns per read:

| Entry point | Baseline | New |
|---|---:|---:|
| Random, single | 307,2 | 312,2 |
| Random, batch 16 | 185,5 | 151,6 |
| Search, single | 188,7 | 175,9 |
| Search, batch per node | 142,8 | 122,3 |

The single random read does not improve in this case: the small regression
is within a wide dispersion (274–366 ns for the base, 260–347 for the
new one). The batches improve by 18,3% and 14,4%. The intervals of the processes
are not synchronised: do not sum these speeds to declare a precise aggregate
throughput. The whole run, with openings, generation,
raw checks and all the entry points, goes from a median of 8,61 to 8,07 s.

The median maximum RSS per process is 3.641 MiB base and 3.641 MiB new.
It includes shared file pages, even mapped twice by the raw and fast
readers in the benchmark: summing the RSS greatly overestimates the physical
memory. The private per-block tables keep their previous sizes.
No NUMA policy or affinity was forced; the mask allowed
by the job was 0–111, the active workers requested were 28.

## Cursor and check of the C++ correction

In job 36460 some passes of a few milliseconds suggested a
slowdown of the cursor. Job **36464** rechecks it with three alternating rounds
of five repetitions and up to **30 million** positions per
slice. It compares the baseline, the kept version with relative offsets
and an experiment with an output pointer that advances in the buffer.

Medians of CPU time, ns per position:

| Slice | Base cursor | Kept cursor | Cursor with moving pointer | Values only base / kept |
|---|---:|---:|---:|---:|
| 1111 | 6,5 | 7,8 | 5,4 | 1,9 / 1,6 |
| 1211 | 4,0 | 4,0 | 4,0 | 1,1 / 1,0 |
| 1212 | 3,2 | 3,2 | 3,3 | 0,9 / 0,9 |
| 2212 | 3,4 | 3,4 | 3,5 | 1,0 / 1,0 |
| 2222 | 3,3 | 3,3 | 3,4 | 0,9 / 1,0 |

Slice 1111 contains only 661.200 positions: it remains a short pass,
with per-round medians from 6,3 to 9,2 ns in the baseline, from 6,3 to 8,0 in the
kept version and from 5,4 to 9,0 in the experiment. No systematic regression
emerges on the large slices. The moving pointer is **discarded**: it gives
no stable advantage. The correction that keeps all pointers inside
the buffer remains, with the relative offsets already described.

The experiment also passes all eight complete tests. Its code is
confined to the copy created by the script `05_cursor.sh`; it adds no
switch or dead code to the delivered reader. The four production
files `src/*.cpp` and `src/internal.hpp` coincide byte for byte with
the SHA-256 recorded by job **36463**, which tested all the defaults
with the complete differential, cursors and concurrent stress.

## Memory and complete database

For one decimal GB of compressed data, about 244.141 blocks:

| Structure | Indicative cost per GB of data |
|---|---:|
| Block starts and metadata, 6 bytes/block | 1,465 MB |
| Checkpoints, 64 bytes/block | 15,625 MB |
| Buckets | to be measured on the content; depends on compression |
| Flat arrays up to 5 pieces | fixed cost of the level, not proportional to the GB |

On the available files: 4.959.497.160 bytes mapped, 1.211.142 block entries,
21.851.368 bytes of overall index, 77.513.088 bytes of checkpoints and
29.303.578 bytes of flat arrays. The buckets take about 14,56 MB,
2,94 MB per GB of data; starts, metadata and descriptors about 1,47 MB per GB.
Duplicating the metadata in the status word adds neither bytes nor
a scan: it publishes them during the construction that is already necessary.

A physical block shared by two streams appears twice in the indices:
the formulas are approximations; `Database::memory()` counts the real entries.
Anonymous allocations are rounded to multiples of 2 MiB. The bytes reported
by the API are useful, not an exact measurement of RSS or PSS.

With 117 GB, the complete checkpoints alone are worth about 1,83 GB per process,
about 51,2 GB for 28 independent processes. The `.cpr1` data are already shared
in the page cache; the anonymous tables are not. After `fork` the
prebuilt lines can remain shared by copy-on-write, provided that the
parent opens and prebuilds the database before creating the workers and these
do not rebuild lines. This does not hold for separately started processes.

For the latter an immutable shared checkpoint file remains advisable.
Needed are a layout version, granularity, order of the
sub-slices and identity of the verified content, temporary construction and
atomic publication. The manifest of `egdb_raw` describes expected names, sizes
and CRCs: on its own it does not verify the bytes of the `.cpr1` files. It must not be used as
a guarantee against a file modified while keeping the same size.

The complete construction reads all the compressed bytes once and writes
64 bytes per block entry; the lazy one pays a 4096-byte scan at
first access. A duration for 117 GB is not extrapolated from the 2–8 data alone.

In job 36463, after a sequential read of the `.cpr1` files to bring them into
memory, opening with prebuild at 28 threads costs **0,399 s base and 0,400 s
new**, medians of three alternating openings, including parser and flat arrays.
It publishes about 77,5 MB of checkpoints for 4,96 GB compressed. It is the cost with
resident data; the two-thread prebuild of job 36460, with pages still
to be read, had taken 100,2 s. The comparison does not separate number of
threads and I/O. For the cold prebuild of 117 GB a sequential read
or the complete verification of the trusted reader first is advisable: the mappings of the
fast reader have `MADV_RANDOM`, which does not favour the first sequential
pass. System caches were not dropped.

NUMA placement depends on first access, both for the page cache and
for the tables. It must be compared on the real search; interleaving must not be
activated automatically, given the previous cluster measurements.
`MADV_HUGEPAGE` on the tables is a request to the kernel, not a guarantee that
large pages have been assigned. Large pages for the files require
a suitable environment and a separate measurement; this review neither copies nor
recodes the data.

The four-row prefetch requires more memory traffic than the
two-row one, even when the scan ends early. With 117 GB and a larger share
of compressed reads, recheck `EGDB_PREFETCH4=0` against the
default, at 28 processes and with the planned NUMA placement. The current
measurements demonstrate the advantage on the available files, not a guaranteed
gain of the same size on the complete database.

The experiments already discarded on large tables
of symbol pairs, on SIMD gathers or on caches of whole decoded blocks
were not repeated. A cache of exact positions would make sense after having
measured the solver's real repetitions: adding hash and tag to every
read without knowing the reuse rate can worsen the batches.

An incremental index is not a simple correction for the moved square:
moving a man also changes the ranks of the pieces that follow it, and a
capture or promotion can change slice and normalisation. It requires a parent
state richer than the index alone. It is not added to the API before
measuring the saving on the solver's real path.

## Checks and limits already present

`lookup_if_cheap` checks whether this object has built the line, not whether
the kernel still keeps the page in RAM. With the experimental option
`experimental_checkpoints=false` the function instead walks the block
without applying that criterion: avoid that combination in real use.
The pre-existing signature and behaviour are preserved.

The cursor and slice query methods assume a valid `Color`;
an arbitrary cast can index outside the array of the two colours.
The side of `dama::Position` must also respect the contract of `core`:
the pre-existing conversion interprets every value other than BLACK as
WHITE. The overload that accepts `egdb_raw::Position` instead verifies the colour.

`prebuild_checkpoints` does not carry the threads' exceptions to the caller:
a format error in a worker can terminate the process. The problem
does not concern the verified real files, but deserves a separate correction if
one wants to promise `FormatError` also for the parallel prebuild on corrupted
data. No format discrepancies were found on the available data;
9 and 10 pieces remain to be validated on the actual files.

## Reproduction

Use only `scripts/cluster/sol_job.sh`, label `egdb`, from the
root of this working copy. The scripts are in `egdb/cluster_jobs/`.
`01_baseline.sh` keeps `core`, `egdb_raw`, `egdb` under
`$BUILD/frozen-20261113` and does not overwrite that copy. The subsequent measurements
always use `$BUILD/baseline`, alternated with the candidates in the same job.

`baseline.tar.gz` contains only the original sources of `egdb/`, extracted
with `git archive` from the commit indicated above (42.703 bytes). It allows the first
script to recreate the baseline even starting from the already optimised copy.
The candidates of scripts 02 and 02b set all the switches explicitly:
the new defaults do not silently change the individual experiment.

From PowerShell, one command at a time, waiting for the wrapper to return
the result before the next:

```powershell
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 25 12 egdb/cluster_jobs/01_baseline.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 15 12 egdb/cluster_jobs/02_experiments.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 15 12 egdb/cluster_jobs/02b_combinations.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 25 12 egdb/cluster_jobs/03_final.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 28 12 32 egdb/cluster_jobs/04_scaling.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 12 12 egdb/cluster_jobs/05_cursor.sh core egdb egdb_raw
```

The original results are in `_cluster/egdb/36455`, `36457`, `36458`,
`36460`, `36463`, `36464`. `summarize.py` reads only the returned TSVs
and groups the medians; for example, from WSL:

```sh
nice -n 19 python3 egdb/cluster_jobs/summarize.py _cluster/egdb/36463 'process-*.tsv'
```

For local tests only, without database:

```powershell
wsl -e bash -lc 'nice -n 19 bash <home>/dama-sol-egdb/egdb/cluster_jobs/local_unit.sh'
```

Both local unit suites passed, including the new comparisons of the
rank by byte, the 16 subsets of the first row, the empty batch and the
independent buffers with non-zero decoding start. No test was
weakened or removed; no performance measurement comes from the laptop.

## Use from the solver and limits

The public API and the defaults of `Options` are unchanged. Compile the
library with `-DEGDB_NATIVE=ON` on the execution node and call
`lookup_batch(posizioni, numero, valori)` once per list of successors.
The adapter must apply its own terminal conditions and check
captures for both sides before using the results as leaves.
It can collect in a contiguous vector the children that pass those checks,
keeping the correspondence with the original list.

`lookup_checked` keeps the two calls to `core::has_capture`: this
copy does not contain the new helper `has_capture_either_side`. The raw
batch path does not depend on that helper and remains usable by the adapter
that is integrating the updated `core`.

The real 9–10 piece files are not available: the rank and
unrank tests cover them geometrically, but do not validate their actual
decoding. The search workload is synthetic, not a measurement of the solver's whole
classification. The advantages of the batches are repeated on one
thread, 28 threads and 28 processes; the NUMA choices, the shared checkpoint
file and large pages for the data remain to be measured on the complete
database. No answers different from `egdb_raw` emerged, nor new
contradictions in the format document.
