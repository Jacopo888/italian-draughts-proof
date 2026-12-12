> English translation of docs/OTTIMIZZAZIONE_EGDB_2.md as of commit c3577c1. The Italian original is the authoritative text.

# Second optimisation: complete database, 2–10 pieces

The best result kept is a shared directory that leads from the
rank directly to the Tunstall code, with a copy of the directory on
large anonymous pages and a prefetch of two data lines. On the complete database it reduces
the cost of the batch of children from **100,4 to 69,8 ns** at one thread and increases the
throughput at 28 threads from **178,09 to 234,41 million lookups/s**: factors
1,44 and 1,32. No gain of several times was found, nor a
faster configuration that respects the memory reservation of four
simultaneous jobs on the 503 GiB node. For that case the previous
path remains recommended; the accelerator is an explicit option for jobs with more
memory available.

The reader remains untrusted: `egdb_raw` decides correctness. Only
`egdb/` and this document changed. No change to `core/`, `egdb_raw/`
or `solver/`; no commit. The wrapper present in the worktree is the version
provided by the coordinator, without patches from this review.

## Final measurements

Job **36574**, cpu04, Xeon Gold 6238R, g++ 13.3.0, native build. First line
of the log: load **0,03 / 0,08 / 0,86**, no other job at submission. Baseline/candidate
comparisons in the same job, order inverted in the second round,
three rounds of three repetitions. The tables report the median of the three
medians, from real time. The one-minute loads at the start of the invocations
of the comparison were 1,03–4,20; those for each repetition are in the TSVs.
The residual load includes the previous 28-thread tests of the same job.

The data are **warm**: sequential CRC of the complete database, sequential read of
2–8 and repetitions before the medians. No dropping of the system
cache. The cold tests are not kernel comparisons: in the first job the
cold ctest of the baseline took 3.228,60 s, the next warm one 113,09 s.

"Leaves" generates successors per node, keeps those in the requested range,
without captures for either side and with at least one legal move; it calls
`lookup_batch()` once per list. Seeds and inputs are identical between
executables. It is a synthetic workload of successors, not a trace of the solver.
In the complete profile about 52,06% of the children read compressed data; the
rest ends earlier, above all with `NotStored`. The ns are for **all** the
classified children, not only for those with a stored value.

| Leaves, final configuration 64 + THP copy + prefetch 2 | Baseline | Final | Factor |
|---|---:|---:|---:|
| 9–10 pieces, 1 thread, ns/child | 100,4 | 69,8 | 1,44 |
| 9–10 pieces, 28 threads, million/s | 178,09 | 234,41 | 1,32 |
| 2–8 pieces, 1 thread, ns/child | 99,7 | 68,2 | 1,46 |
| 2–8 pieces, 28 threads, million/s | 184,22 | 244,99 | 1,33 |
| 9–10, old search workload, ns/child | 99,9 | 70,0 | 1,43 |
| 2–8, old search workload, ns/child | 100,2 | 67,2 | 1,49 |
| 9–10, random in batches of 16, ns | 118,9 | 77,1 | 1,54 |
| 2–8, random in batches of 16, ns | 114,3 | 77,6 | 1,47 |

Each alternative has its own baseline alternated in the same round:

| Alternative, leaves | Complete 1 thread, ns baseline → candidate | Complete 28 threads, million/s | 2–8 1 thread, ns | 2–8 28 threads, million/s |
|---|---:|---:|---:|---:|
| 64, THP copy, prefetch 1 | 102,3 → 74,9 | 177,63 → 216,48 | 103,5 → 70,2 | 184,17 → 234,07 |
| 64, THP copy, prefetch 2 | 100,4 → 69,8 | 178,09 → 234,41 | 99,7 → 68,2 | 184,22 → 244,99 |
| 512, shared file, prefetch 2 | 102,1 → 133,8 | 178,52 → 135,57 | 102,6 → 116,0 | 185,43 → 167,10 |

Density 512 saves memory but lengthens the scan too much: discarded
as a recommended configuration. The second prefetch improves both one thread
and 28 threads, without enlarging the index: kept as an option, enabled
explicitly in the fast configuration. The default value remains 1.

## Baseline, memory path and instructions

The baseline is `egdb/` at commit
`0e98985287b30a11499740cb3fc24fb56a730105`, archived in
`egdb/cluster_jobs/baseline2.tar.gz`. The first job froze it with the
dependencies present in `$BUILD/frozen-egdb2-resume`, with a separate build
`$BUILD/baseline2-resume`. The same measurement harness is also compiled
against this library, without modifying the baseline.

The complete database contains 192 files, **126.138.249.158 compressed bytes**, that is
117,48 GiB. The index counts 30.798.768 block entries; two streams can
share a physical block. After the combinatorial rank the previous
path reads bucket, block start, checkpoint line and data.
The catalogue and the permutation are already in the checkpoint line. These
reads depend on one another; each 4 KiB page can moreover
require reads of the page tables. Counting only the
data lines is not enough. A batch overlaps several independent chains.

The instrumented profile 36564 on the complete database, index 128, measures
**cumulative** costs at one thread: rank only 27,4 ns, rank plus direct entry
61,2 ns, plus first data byte 138,0 ns, complete scalar lookup 196,3 ns.
The repeated lookup on 64 warm positions costs 44,1 ns. They are not additive
components of the 69,8 ns batch cost: they show how much the scattered
accesses weigh compared with the instructions. Hardware counters are missing to attribute
separate percentages to DRAM, TLB and NUMA distance.

`objdump -drwC` of the baseline/final libraries is kept in the results.
The native compiler uses `bzhi` for the residue and eight independent lengths
per scan iteration. The directory removes from the ordinary path
the checkpoint reads; one goes back to the block metadata only when crossing
a 4 KiB boundary. No assembly was added: no new assembly kernel
has demonstrated an advantage, and the difference between warm and
scattered data points first at memory accesses. The portable and native C++
variants remain, with their comparisons against the trusted reader.

## Direct directory and shared file

Each entry, **8 bytes**, contains a 32-bit code offset, a 16-bit distance between
start of the code and start of the interval, and a 16-bit catalogue/permutation.
An interval of positions has a power-of-two width: from the rank
the entry is obtained with a shift. The batch pipeline becomes: rank and
prefetch of the entry; read of the entry and prefetch of the data; scan.
Each sub-slice descriptor takes an aligned 64-byte line; the
pointer to the flat values and the one to the directory share the same
field, for distinct sub-slice types.

The ordinary minimum is one directory line plus the data lines,
in addition to the rank and the descriptor, which are generally warm. A single data line
is not guaranteed: the scan can cross more than one and also a
block boundary. `direct_prefetch_lines=2` prefetches the second line if
it stays in the stream. `lookup_if_cheap()` keeps the previous path and the
256-byte limit; the directory imposes no limit on the scan.

`target_codes` chooses intervals corresponding to about half up to all of
that quantity of average compressed bytes. The directory alone costs indicatively
between `8/target_codes` and `16/target_codes` bytes per compressed byte, with variations
due to rounding and sub-slices. `target_codes=0` shares only the
previous tables and the flat arrays. The file also contains starts,
catalogues, buckets, ready checkpoints and 2-bit values up to five
pieces. It is mapped read-only and shared between processes; the replaced
anonymous arrays are freed. Do not add `direct_bytes` to
`accelerator_bytes`: the directory is already included in the latter.

`accelerator_huge_copy=true` copies only the directory into anonymous memory
with `MADV_HUGEPAGE`. The kernel actually provided **21.944.320 KiB**
of AnonHugePages in the final job. It is not a guarantee for other nodes. The copy
belongs to the Database: share the object between threads or open it in the
parent before `fork`. Do not make 28 copies in independent processes.
`accelerator_flat_huge_copy` and `accelerator_checkpoint_huge_copy` allow
separate copies of the flat values and of the previous tables; they are not active
in the final measured configuration.

The builder reserves the file where supported, writes a temporary,
completes `msync`/`fsync`, then publishes with `rename`. It checks version,
granularity, layout, sizes and options. The quick identity includes
`.idx1` texts, sizes, device, inode, mtime and ctime of the `.cpr1` files.
The tool checks the source CRCs with `egdb_raw` before building and records
the manifest in the header and the complete list in the `.manifest` file:

`98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`.

The sources and the accelerator must remain immutable. Opening does not
recompute the CRCs: the quick identity does not replace verification of the bytes.
Another copy of the database, even identical but with different inodes, requires
rebuilding. No writes in the database area.

## Memory and construction

GB and MB here are decimal; GiB are powers of two. Real costs for the complete database:

| Structure | Bytes | MB per compressed GB |
|---|---:|---:|
| Previous starts, catalogues and buckets | 536.131.464 | 4,250 |
| Checkpoints, 64 bytes per block entry | 1.971.121.152 | 15,627 |
| Flat values up to 5 pieces | 29.303.578 | 0,232 |
| Directory 64 | 22.470.951.144 | 178,145 |
| Complete file 64, includes the tables above | 25.012.731.904 | 198,296 |
| Anonymous copy of directory 64, rounded | 22.470.983.680 | 178,146 |
| Directory 128 | 11.235.476.072 | 89,073 |
| Complete file 128 | 13.778.288.640 | 109,232 |
| Directory 512 | 2.808.869.768 | 22,268 |
| Complete file 512 | 5.351.931.904 | 42,429 |

The 29,3 MB of flat values are a cost of the level, not a growth proportional
to the database. The starts/catalogues alone cost about 1,465 MB/GB; the rest
of the 4,250 MB/GB is mostly in the buckets. The files include headers,
alignments and rounding. On 2–8 the file 64 is 1.065.353.216 bytes and the
private copy 931.135.488; the file 512 is 251.658.240 bytes.

In job 36574: complete CRC **263,291 s**, source opening **3,821 s**,
checkpoints at 28 threads after CRC **3,398 s**, construction/writing of 64 on
local disk **41,404 s**, 512 **14,739 s**. A single command produces both
files in **330,471 s**, reusing opening, CRC and checkpoints. Related
to the 126,138 GB: CRC 2,087 s/GB, checkpoints 0,027 s/GB, directory and writing
64 0,328 s/GB, 512 0,117 s/GB. Opening, which comprises indices and flat
values, costs overall 0,030 s/GB; the two costs were not isolated.
These are ratios of this measurement, not predictions
for other disks. The shared file avoids rebuilding these arrays at
every opening; the residual cost includes structure check,
mapping, page faults and, if requested, the anonymous copy.

Density 32 was stopped by the /work quota, without lookup measurements.
After the introduction of `$SCRATCH` 64 was measured, without insisting on 32:
its memory would be even less compatible with four jobs. All the
large files of the final job were built on the local disk and removed
by the wrapper at the end of the job. Job **36584** removed only the old indices
of this campaign from `$BUILD`, freeing about 16,4 GB; binaries and baseline
remain kept. No process left in the background.

## Recoding and locality: decisions

A 2-bit copy of about 6,7 trillion stored positions would cost
about 1,675 TB. Inventory 36545 excludes the sub-slices that are already constant:

| Level | Compressed data, bytes | Non-constant 2-bit values, bytes |
|---|---:|---:|
| 8 pieces | 4.442.514.695 | 71.093.357.136 |
| 9 pieces | 13.814.864.952 | 249.968.316.978 |
| 10 pieces | 107.363.887.046 | 1.344.791.157.342 |

Level 8 fits in the node's RAM. Level 9 fits as a single copy with the
original data, but on its own exceeds the 200 GiB limit of the builder job.
Level 10 does not fit in 503 GiB. These representations were not built.

The selective variant `flat_men_only` flattens only materials without
kings. For one normalised slice and one colour: 4 against 4 requires
241.788.751 positions, 60.447.188 bytes; 5 against 4, 998.568.024 positions,
249.642.006 bytes; 5 against 5, 3.956.576.472 positions, 989.144.118 bytes.
Count every colour present for asymmetric materials. The final probe
finds only **3.234 out of 200.001 children**, **1,617%**, without kings: the variant
is discarded for this workload before spending time on the conversion.
It is not a measurement of the solver's real distribution, which could differ.

The experimental support is covered by the exhaustive synthetic comparisons.
`egdb_index_native DB FILE 28 64 men`, if used, compares **every position**
added with `egdb_raw::Database::lookup`, before publishing, and keeps
the manifest. The cursors generate the positions, but the trusted answer uses
raw's ordinary lookup. This campaign did not build a men-only recoding
on the complete database and declares neither a speed nor a build cost for it.

Profile 36564 finds, over 520.608 compressed reads, 324.841 distinct blocks
among siblings, 352.639 direct entries and 340.077 directory lines. The
scan visits 35.883.477 bytes, **68,93 bytes per compressed answer** at
density 128. There is useful locality, already partly exploited by the batch and by the
hardware caches. No software cache was added: hashing and lookups
for every child have no measured advantage. The incremental
rank from the parent is not implemented; it would also require a new contract for
material, orientation and changes of sub-slice, without eliminating the scattered
access to the data. No speed factor is attributed to these ideas.

Storing the first code in the entry would avoid the data only in
10,46% of compressed reads at density 128; at 64 the count is 17,73%.
It was not implemented. NUMA copies per socket, NUMA binding
or huge-page copies of the original data were not measured: duplicating all the data and the
directories conflicts with the budget of the four jobs. Pages of the page
cache already present do not change socket merely by setting a NUMA
policy. These remain limits, not demonstrated optimisations.

## Four jobs and processes

Distinguish shared physical memory and sum of the requests to the manager.
With mapped pages all touched, the minimum of the previous path is
**119,84 GiB per job**, before heap, page tables and solver.
The 512 file brings the minimum to **122,46 GiB**, but slows down. The 128 file
without copy requires about **130,31 GiB**. The fast 64 mode with copy
requires at least **161,70 GiB per job**. Four reservations of the latter
exceed 503 GiB. The physical memory of sources, a shared 64 file and
four copies of the directory would be about 224,48 GiB, but the conservative
per-job count imposed on the campaign does not deduplicate those requests.

For **4 × 28 workers** the recommendation is therefore the previous path,
`huge_pages=true`, one Database shared by the 28 threads and, if one wants to
prepare everything, `prebuild_threads=28`. A request of about 125 GiB leaves
only about 5 GiB for the rest of the single job: check the real memory
of the solver before assuming that four complete jobs fit. With processes,
open and prebuild in the parent before `fork`; independent openings
multiply the anonymous arrays and the page tables.
With 4 KiB source pages, the 8-byte PTEs alone cost about 1,953 MB
per GB mapped and entirely visited: about 235 MiB per address space,
6,42 GiB for 28 processes. Even after `fork` the page tables are
distinct. The 119,84 GiB minimum does not include this cost: four jobs of
28 processes with every page visited are therefore not guaranteed by requests
of 125 GiB. Threads also share these tables.

No separate measurement
of the throughput of the final mode without accelerator is available:
the recommendation keeps the baseline's architecture because of the capacity
constraint; it does not declare a new gain in this mode.

For one/two jobs with sufficient memory use the 64 mode + THP copy +
prefetch 2. The index must be built once and mapped by the workers;
`$SCRATCH` lasts as long as the producing job, so do not publish a path
destined to disappear while other jobs are opening it.

A contention check with 28 and 112 **processes** was also run,
all restricted to the **28 reserved CPUs**, in job 36574. Each child warms up
its own translations before the barrier. Nine samples per mode:

| Processes on 28 CPUs | Baseline, million/s, median [min–max] | 512 shared, million/s |
|---|---:|---:|
| 28 | 113,31 [106,80–128,25] | 108,47 [101,96–109,03] |
| 112 | 116,73 [110,89–118,21] | 101,99 [101,16–103,47] |

The inputs are 8.000.001 children of 1.675.643 nodes, checksum 27.600.692.
Every child completed with a correct checksum; all were reaped.
The load grows up to 64–94 in the overlapping test with 112 processes, as a
result of the deliberate overbooking of the 28 CPUs. These numbers are
a contention test, **not** a measurement on 112 free CPUs and not a result
of four real jobs. They are not used to estimate that throughput; the requested
test of four dedicated jobs does not fit within the wrapper's 28-CPU limits.

## Correctness and outcomes of the jobs

No pre-existing test was reduced. The whole ctest includes the two
unit suites, the portable/native differentials of 5.000.000 positions per
entry point, second pass, further check without flat arrays,
exhaustive cursors and concurrent stress. The new unit tests compare
exhaustively directory, copies and men-only variant on the synthetic slices
2–3 against raw and refuse incompatible configurations.

The new `egdb_db_tests[_native] full` checks 5.000.000 positions
of 9–10 pieces, distributed over all **51 normalised slices**, orientations and
sides to move, every public entry point, then repeats the same positions warm.
Errors of the workers during prebuild are now rethrown to the
caller after the join, instead of terminating the process.

| Job | Node and initial load | Outcome |
|---|---|---|
| 36545 | cpu03, 1,03 | baseline 8/8; candidate without accelerator 8/8; full portable/native, two passes, zero discrepancies; 32 stopped by the quota |
| 36564 | cpu03, 0,26 | 128 + copy: 8/8; full portable/native, two passes, zero discrepancies |
| 36574 | cpu04, 0,03 | final code, 64 + copy + PF2: 8/8 in 115,76 s; 512 + PF2: 8/8 in 114,49 s; full portable/native for both, 5 million × two passes, zero discrepancies |
| 36584 | cpu03, 0,02 | cleanup of only the old derived files of the campaign, completed |

The benchmarks' self-checks pass. The checksums between
executables of 2.304 measurement rows of the final comparison were also verified; no divergence.
The SHA-256 hashes of the delivered reader sources coincide with those
measured in 36574. Local portable/native unit tests passed, one thread,
low priority, without the real database. The results are in
`_cluster/egdb2/<job>/`; no measurement from cpu01 is used. Job 36510 was
cancelled by the coordinator; 36564 was retrieved by the coordinator after the
replacement of the wrapper during the wait. The proposed recovery patch
was deleted without being applied.

For completeness, 36564 had measured 128 on the complete database: 107,9 → 96,3 ns
with file, → 87,2 ns with copy; 28 threads 186,53 → 199,08 → 207,09 million/s.
On 2–8: 105,3 → 84,5 → 81,8 ns and 185,51 → 220,03 → 223,21 million/s.
Three alternating rounds of three repetitions, initial load of the invocations
1,25–3,77. The copy occupied 11.236.540.416 bytes, really THP for
10.973.184 KiB. The comparison proves the usefulness of the copy in that mode;
we do not isolate copy, THP and NUMA placement separately. The choice of 64
is based on the final paired comparison, not on the ratio between different jobs.

## API and reproduction

Previous APIs source-compatible. Added at the end of `Options`:
`accelerator_path`, `accelerator_huge_copy`, `flat_men_only`,
`accelerator_flat_huge_copy`, `accelerator_checkpoint_huge_copy`,
`direct_prefetch_lines`. Added `Database::build_accelerator(path,
threads, target_codes)` and `MemoryReport::{accelerator_bytes,direct_bytes,
copied_bytes}`. The direct construction API requires the caller to verify
the sources; the tool does it automatically. No change to the solver.

Compile the application on the node with `-DEGDB_NATIVE=ON`. Build on local
disk, outside the database, and open the fast mode like this:

```sh
egdb_index_native "$DAMA_EGDB_FULL" "$SCRATCH/full-64" 28 64
```

```cpp
egdb::Options o;
o.accelerator_path = percorso_indice_64;
o.accelerator_huge_copy = true;
o.direct_prefetch_lines = 2;
auto db = egdb::Database::open(percorso_database, o);
// Un Database comune ai thread; una chiamata per la lista dei figli ammessi.
db->lookup_batch(figli, numero_figli, valori);
```

The adapter must handle the terminal conditions and exclude captures
for both sides before using an answer as a leaf. `NotStored` and
`NotCovered` are not WLD values. No new cost is hidden in the
solver. For four jobs omit the accelerator options and set
`prebuild_threads=28` if desired before starting the workers.

From PowerShell, reproduce the final comparison and the whole test net:

```powershell
Remove-Item Env:SOL_HOST -ErrorAction SilentlyContinue
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb2 28 90 200 egdb/cluster_jobs/25_final.sh core egdb egdb_raw
```

Script 25 now also initialises the frozen baseline if absent, without
overwriting an existing one. The rest is the measured script. It uses `$SCRATCH`
for the indices and `$BUILD` only for frozen sources and binaries. Scripts
23/24 keep the historical procedure on /work: **do not rerun them** for the
current campaign. `summarize2.py CARTELLA_RISULTATI` reads the TSVs and compares
the checksums, without accessing the database. `profile.tsv`, `loads.txt`,
`index-sizes.txt`, test logs and assembly document the details.

For local unit tests only:

```powershell
wsl -e bash -lc 'nice -n 19 bash <home>/dama-sol-egdb2/egdb/cluster_jobs/local_unit2.sh'
```

Use only the wrapper, label `egdb2`, one job at a time. Today
`SOL_FULLDB=1` chooses the least busy verified copy between cpu04/cpu05;
do not pin `SOL_HOST=cpu01`. No database is copied to the laptop.
