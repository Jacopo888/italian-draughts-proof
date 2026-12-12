> English translation of docs/REVISIONE_APERTURA_DATABASE.md as of commit c3577c1. The Italian original is the authoritative text.

# Review of the database opening

Review of 14 November 2026, branch `sol/apri`, base `c36eb3d`.
The report contains reproducers, fixes and actual results of the
`apri2` jobs. The original databases remain read-only.

## Part 1: findings and fixes

1. **High: an index modified after opening can change the answers.**
   Reproducer: open `Eager` and `OnFirstUse` on the synthetic database; change a
   `:+` into `:-` in the `.idx1`, without changing the length, before first use.
   The second reader parsed the new text, the first kept the
   old one; the manifest stayed identical. Replacing the file with
   another inode of the same size also passed. Minimal fix kept:
   record `stat` and compare device, inode, size, mtime and
   ctime with `fstat` on the descriptor actually read, before and after the read.
   No work is added to later lookups. The tests distinguish
   replacement from rewriting with restored mtime.

   **Limit of the fix:** the `stat` identity is not a digest of the bytes.
   Timestamps have finite resolution; writes close together can
   leave even the ctime unchanged. A WSL test without a gap between
   opening and rewriting showed this (a missed rejection, then not
   reproduced on repetition). The test of the guard lets 20 ms pass
   before the modification in order to check a difference of identity, not the
   clock resolution. Without reading or freezing the contents in
   `open()` a snapshot of the contents at that time cannot be promised.
   The contract therefore states explicitly that the files must stay immutable.

2. **Medium: failure was not permanent.** Reproducer: first character
   of `db4.idx1` replaced with `X`; first use rejected; restore only
   that file; second use succeeded. The same problem existed for a file
   removed and recreated and for an incomplete slice. Fix: keep
   the per-file exception under the mutex, separating the read phase and the
   completeness phase. The exception is rethrown in its original phase, also with
   `load_all()`. A failure publishes no indices. To retry a
   new `Database` is needed. The tests cover both directions first use/bulk,
   syntax error, I/O and completeness, and several threads on the malformed file.

3. **High, untrusted reader: corrupted image accepted.** The check of the
   descriptor bounds did not check the answers. Minimal reproducer:
   flip one bit of the value of a single-valued subslice leaving it
   in `0..3`. The opening accepted the image and the answer differed from
   `egdb_raw`. Starts, catalogues and buckets were not protected either;
   out-of-range catalogues or buckets could cause wrong accesses.
   Fix: image format version 3, CRC-32C of the header
   (CRC field zeroed) and of the six sections actually used. The size
   checks precede the CRC; descriptors and identity remain checked
   before installation. Corruption: the text is reread and the image rebuilt.
   The additional cost at opening is measured below. The alignment padding
   is not used and does not enter the CRC.

   The CRC detects accidental corruption, it does not authenticate an image fabricated
   with a recomputed CRC. This cache remains outside the trusted base; the
   final test rereads through `egdb_raw`. The mapped image, like the
   `.cpr1`, must stay immutable: in-place changes after the check
   are not a snapshot protected by the filesystem.

4. **Medium, untrusted reader: key and text could refer to different
   versions.** `idx_id` was taken before waiting for the lock; the read
   checked only the size. Deterministic reproducer: hold the
   image lock; start an opening; wait with `inotify` for the opening
   of the last `.cpr1`; replace a `.idx1`; release the lock. Before, it was
   possible to build an image with old identities and new text.
   Fix: `fstat` before/after the read, comparison with the recorded
   identity; check of the sources before writing and before
   returning from `open()`. The resolution limit of point 1 applies as well.

5. **Low: resources lost on exceptional paths.** The buffer of the trusted
   reader was allocated after `open`: `bad_alloc` leaked the descriptor.
   Executable reproducer `egdb_io_tests`, with the real library code and
   `--wrap` of the allocator only: make the allocation of the text fail, count
   `/proc/self/fd` before and after. It fails on the original code. Fix:
   allocate before opening, then close with a local guard. The same
   guard protects the read of `egdb`. In the image a mapping could
   stay open if a later allocation threw: now it has a guard
   until installation. The write path could moreover call
   `close` twice if the first `close` reported an error: the descriptor is
   invalidated before closing it. Retrying `close` can close a
   descriptor meanwhile reused by another thread.

6. **Medium, cache write: predictable temporary with `O_TRUNC`.**
   Reproducer: create `image.tmp.<pid>` as a symbolic link to a
   sentinel file; build the image. The original code truncated the
   sentinel. Fix: `mkostemp`, exclusive name and `O_CLOEXEC`; no
   pre-existing link followed. The test checks the sentinel and an
   abandoned partial temporary. No writes into the original databases.

7. **Medium, destructive cache configuration.** With `index_image` equal
   to a source `.idx1` or `.cpr1`, the builder could replace that file
   with the image. The subsequent check of the sources reports the error but
   comes after the replacement. The documentation forbade putting the cache
   in the database, without preventing the error. Fix: comparison of device
   and inode of the destination with all the sources before creating the lock.
   The tests use only copies of the synthetic database and check both the
   rejection and the byte-for-byte integrity of the source, for both
   extensions. No destructive tests on the real databases.

8. **Medium: first use dependent on the current directory.** Open with a
   relative path (or `""`), change directory, then read a slice not
   yet used: the deferred opening looked for the `.idx1` relative to the
   new current directory. Renaming the database directory also
   interrupted lookups that `Eager` kept doing. Fix: an
   `O_PATH` descriptor of the directory, `fstatat` for the metadata and `openat`
   for the files. The descriptor is closed immediately in `Eager`, otherwise at
   destruction; `O_CLOEXEC` stays set. `O_PATH` does not require permission
   to list the directory, preserving access to known names. Neither the paths
   in the messages nor the value of `directory()` are changed. Three new
   synthetic cases: relative path, empty path and renaming of the
   directory with unchanged files.

9. **Documentation: the absolute equivalence stated is too strong.** It
   cannot hold for every content and every change after opening.
   With two malformed `.idx1`, the first use of the second cannot know
   the error of the first; with an error in a file never used it can give a value
   where `Eager` does not even return an object. This is not fixed by
   reading all files on the lazy path: that would eliminate the benefit
   requested. The correct contract is equivalence of values on immutable
   files that pass the checks, and the same checks/messages on the file
   actually requested. If only one file is faulty, its
   error is obtained in both modes. The same first error between
   independent faults, or after changes to the sources, is not promised.

10. **Low, test-net coverage:** the non-flat branch of the differentials,
    cursors and threads ignored `DAMA_EGDB_INDEX_IMAGE`. Now it respects it without
    altering the accelerator options of the other tests. A request
    for an image must result in it being built or mapped; with
    `DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1` it must actually be mapped.
    The final tests prepare a valid cache first and enforce this state:
    a private fallback can no longer make the image test look green.

### What was checked and found correct

The review covers the whole diff of `c36eb3d^..c36eb3d` for `egdb_raw` and the
adapter line; `4b4e2e4` is not used as an implicit base. Read in full:
`APERTURA_DATABASE.md`, the file format, the current
loading code and `egdb/src/image.cpp`, and the opening callers.

- **Publication and lifetime:** no field of `Index` is modified after
  publication. Ownership and pointer are installed under the mutex;
  the release store follows all checks; the reader's acquire load makes
  them visible. The relaxed loads happen under the same mutex. There are
  no partial publications after an exception, nor double initialisations
  between first use and `load_all`. The transfer of the `unique_ptr`s and the final
  stores do not throw. Destruction requires, as before, absence of users.
- **`fork`:** correct from a single-threaded process, with no calls in
  progress: indices already ready are inherited, others read independently in the children.
  A test with a child and a safety timeout has been added. A fork while
  another thread holds the mutex can leave the child blocked; using
  the library in the child of a multithreaded fork before `exec` is not supported. I do not
  add `atfork` handlers, global state or a recovery protocol to the
  trusted base. The solver service fully opens the fast reader
  before creating the children; the image lock is already closed on return.
- **Files and keys:** for loaded levels the rules of presence, pairing,
  completeness and continuity have stayed the same. Foreign files and levels
  beyond `max_pieces` remain ignored as before. Every normalised material
  belongs to a single prefix; parser and loader reject non-normalised material or
  colour and lines of another file. The local slots preserve
  the old number of subslices and the same vectors. An absent colour
  remains `NotStored`, a `.` line remains `Unknown`, a single value requires no
  compressed bytes. Completeness is checked for the whole file, not
  only for the subslice looked up.
- **Order of errors:** on a new full load, reading/local checks
  in file order, then completeness in material order, as
  before. There is however an inaccuracy in the old document: before, the
  `.idx1` text was read and parsed *before* mapping the `.cpr1` of the same
  file (the diff shows it); now all mappings precede any parsing.
  The I/O/format precedence difference therefore concerns also two errors
  in the same prefix, not only different prefixes. The rejection does not change.
- **CRC:** the subsequent tables apply the reflected step to one further
  null byte; linearity of the register justifies the eight XOR contributions.
  The assembly of the first group uses the bytes explicitly, without misaligned
  casts or dependence on endianness. Initial/final complements and
  byte-by-byte tail match the definition. The tests on alignments,
  lengths, initial CRCs and piecewise updates and the CRCs of the real files are
  independent confirmations, not the only argument.
- **`read`:** loops to the end, accumulates positive `ssize_t` in `size_t`,
  retries after `EINTR`, accepts short reads; an early end or growth
  is not parsed. Now every request is at most 1 GiB, with no casts to
  32-bit integers even beyond 2 GiB. The I/O test injects an `EINTR` and reads
  of seven bytes and compares the CRC of the text actually parsed.
- **Computation moved into the parser:** `sub_size` is assigned at every `BASE` with
  data after the same checks; only a continuation of that `BASE` can
  use it. After a single-value line a continuation is rejected before
  use. The value is the same as the original computation, even when
  material and subslice number change.
- **Manifest, verifications and fast paths:** names, sizes and expected CRCs
  produce the same text on immutable files; `max_pieces_loaded` depends
  only on the presence of the levels. `verify_*` load everything; the CRC of the
  indices is that of the parsed text. `FastReader` keeps the block numbers
  per file and skips the checkpoints for files beyond its limit; a
  larger lookup passes correctly to the ordinary path. Reordering of the
  streams and sums of the reports remain equivalent.
- **Image and processes:** `flock` is on a separate descriptor per opening,
  handles `EINTR` and is released at close. The second check after
  the lock avoids duplicate constructions. Temporary, `fdatasync`, then `rename`
  avoid publishing an interrupted construction. An `fsync` of the
  folder is missing: after a power failure the new name can disappear;
  it is rebuilt. No correctness is lost. The atomic replacement of a
  cache or of a `.cpr1` leaves the mappings of already open processes on the old
  inode; the new process checks the new identity. There are tests with
  eight processes, eight threads, an abandoned temporary and an image replaced
  while the old reader keeps comparing itself with `egdb_raw`.

Structures, lookup and coverage (points 1, 5, 6 of section 3 of the old
document) thus have a direct argument on the code. The publication
of point 4 is correct, while its statement about retrying was false.
Points 2 and 7 require immutability; point 3 did not give a global
equivalence of the first error. Points 8 and 9 are confirmed also by the integrated
tests. Failed allocations before the start of an attempt can
be retried: they are not file errors and publish no data. Access
to the indices must remain permitted until first use: open descriptors of all
indices are not kept after a possible change of credentials.
A manifest does not by itself authenticate the content: it contains **expected** CRCs.
The initial verification with `verifica` and the preservation of the
verified files remain necessary. Not even `Eager` freezes the mapped `.cpr1`: in-place writes
are visible and a truncation can produce `SIGBUS`. I do not attribute this
pre-existing property to the new lazy path.

## Part 2: measurements and choices

Job **36630**, cpu04, initial load `0.01 0.24 1.28`, final
`0.99 0.57 1.29`, eight cores requested. No measurement on an overloaded node.
Complete database, manifest
`98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`.

Reference before the review, warm: text read 0.17 s,
CRC 0.177 s, parsing 1.218 s, construction 0.175 s. First use on 1/3/51 slices
of 9–10 pieces: about 0.040/0.342/1.721 s; lazy opening about 3.5 ms.
Image already present, without flat: about 1.5 ms, 536 104 960 bytes shared.

The alternated comparison confirms the image penalty: random single
343–350 ns without image, 379–392 ns mapped, 343–351 ns with THP copy;
batches of 16: 124.4–124.5 / 131.2–133.1 / 123.1–124.6 ns. These are CPU times per
lookup, internal medians of three repetitions, two separate starts. There is
no added indirection on the hot path: they are the same pointers
`start`, `meta` and `Sub::bucket`; what changes is the memory that holds them.

The nodes observed have kernel 6.8, anonymous THP `madvise`, shmem `never`,
no reserved hugetlb pages (pool zero). The subsequent experiments
separate anonymous copy without THP, mapped memory, bucket size
and actual capability of `MADV_COLLAPSE` on shared memory without privileges.

### First use and opening: changes kept

**36634**, cpu05, initial load `0.05 0.55 1.63`, final
`1.11 1.13 1.47`, three alternated repetitions on the same node. Medians:

| Wall time | Reference `c36eb3d` | Digits in one pass only | Digits and owned buffer |
|---|---:|---:|---:|
| First use, 1 slice | 40.4 ms | 37.9 ms | 35.6 ms |
| First use, 3 slices | 341.1 ms | 308.8 ms | 300.5 ms |
| First use, all 51 slices of 9–10 | 1.7289 s | 1.5520 s | **1.5069 s** |
| `Eager`, complete database | 1.8212 s | 1.6392 s | **1.5964 s** |

The first change accumulates the digits in the loop that already visited them,
eliminating the second pass; order of leading zeros, length and numeric
limit unchanged. The accumulator is unsigned: on more than 12 digits the value
can wrap around but is always rejected; up to 12 it cannot overflow.
The second uses `unique_ptr<char[]>` instead of zeroing a string before
filling it with `read()`. The bytes are used only after checking
`got == dimensione` and the final identity: no unwritten byte is parsed.
The failed-allocation test covers both the allocator of the old string
and that of the new array. Added numeric cases at the `uint32_t` limit,
numbers of 4 096 digits and `BASE` changes between data and single values.

Not kept: prefetch of checkpoints or halved buckets: the small
advantages were not stable across repetitions and query types.

### Where the image slowdown comes from

In job **36634**, random batches: private THP tables 122.2 ns, image at
4 KiB 129.7 ns, anonymous tables with only indices at 4 KiB 130.3 ns. It is a
direct check of the page type with the same lookup code: the
penalty in the batches follows the small pages. Without `perf` I do not attribute a
number of TLB events; the conclusion about translations is an inference from
this experiment and from the absence of a different indirection in the code.

The previous document was too pessimistic about shared memory:
**`MADV_COLLAPSE` works on read-only shmem even with
`shmem_enabled=never`**. The probe allocates a `memfd`, reopens it read-only,
maps it aligned to 2 MiB and obtains `ShmemPmdMapped: 16384 kB`. Explicit hugetlb
pages are instead not available (`mmap`: `ENOMEM`, pool zero).

**36637**, cpu05, initial load `0.10 0.10 0.44`, final
`1.14 0.91 0.73`, complete image in a single `memfd` inherited by processes
that execute new executables; no named file in `/dev/shm` and no
private copy of the tables. Three separate starts, five million additional
comparisons on 9–10 pieces, all entry points and two passes: zero differences.

| CPU per lookup, median | Private THP | Image on disk | Image shmem THP |
|---|---:|---:|---:|
| Random, single | 330.9 ns | 351.8 ns | 341.8 ns |
| Random, batch 16 | 120.0 ns | 129.4 ns | **119.5 ns** |
| Search, single | 200.0 ns | 204.3 ns | 200.5 ns |
| Search, batch per node | 100.8 ns | 104.5 ns | 102.0 ns |

The penalty in the random batches is eliminated. The residual on random singles
is about 3%; to distinguish it from migration across CPUs/NUMA and alignment
of the sections the pinned-affinity check of job 36640 was done.
In the separate sharing test, six of the eight complete mappings were
observed simultaneously: total RSS 3 141 240 KiB, maximum total PSS
observed 496 537 KiB, total `ShmemPmdMapped` 3 133 440 KiB. The
snapshots are not atomic across processes; they show about half a GiB of physical
memory shared instead of one copy per reader.

The library recognises tmpfs/shmem with `fstatfs`, reserves its own range,
aligns it to 2 MiB and maps the file only inside that range. Prefix
and tail are removed respecting the system page size.
`MAP_FIXED` does not overwrite foreign mappings. `MADV_HUGEPAGE` and `MADV_COLLAPSE`
are attempts: if the kernel refuses, the normal pages remain. There is
no new branch on the hot path. On an ordinary disk these nodes stay
at 4 KiB; to use the large shared pages the file chosen for
`index_image` must be on tmpfs. The existing option `--indice-db FILE`
is sufficient; neither the solver nor the node settings are changed.

### The cost of checking the cache

Rejecting internal corruption requires checking the vectors too. The existing IEEE
CRC would have taken the image opening from 4.6 to 213 ms.
The new CRC-32C uses the SSE4.2 instruction when available and a software
reference otherwise; three independent chains are combined with a matrix
over GF(2). It is code of `egdb` only, outside the trusted base. The IEEE CRC of the
database and of its manifests has not changed. Tests with known value,
alignments, initial CRCs, lengths beyond one MiB and piecewise updates.

In job 36637: serial hardware checksum and disk 102.3 ms; three chains and
disk **72.5 ms**; prepared shmem **53.8 ms**. The first process that prepares
a new shmem backend also pays for the compaction (about 0.27 s), the following ones
reuse it. This is a real integrity cost compared with the few ms without
the check: it is not hidden in the statistics. The check makes the
image pages resident; the RSS rises by about 511 MiB even though the pages are
shared. The solver statistic based on the RSS difference can therefore
count them as «database_indice_byte»; PSS and anonymous memory are the
appropriate measures to distinguish sharing and private copies.

### Pinned-CPU check and final choices

**36640**, cpu05, CPU 0 pinned with `taskset` for allocation, preparation and
measurement; initial load `0.08 0.24 0.45`, final `1.13 0.91 0.71`. Three
alternated starts, five internal repetitions, one million positions:

| CPU per lookup, median | Private THP | Image disk 4 KiB | Image shmem THP |
|---|---:|---:|---:|
| Random, single | 315.1 ns | 326.5 ns | **315.0 ns** |
| Random, batch 16 | 117.7 ns | 126.1 ns | **117.7 ns** |
| Search, single | 193.1 ns | 197.7 ns | **193.1 ns** |
| Search, batch per node | 98.0 ns | 101.9 ns | **98.2 ns** |

On cpu05 the residual difference of the unpinned measurements is therefore not
reproducible with the same CPU and the same initial memory placement.
Here the large shared pages recover the speed of the private ones without
a copy per process; the final check on cpu04, reported below,
still shows a residual in the random singles. Also bringing the start of the
three sections to multiples of 2 MiB gives
314.9 / 117.5 / 193.2 / 98.2 ns: no significant advantage, almost 5 MB
of additional padding. This variant **is not kept**. Even the
discarded variant passes the additional comparison of five million
positions, two passes, all entry points.

Only these are kept: decimal conversion in one pass, buffer read
without zeroing, image integrity with CRC-32C and three hardware chains,
alignment of the shmem mapping and explicit request of shared THP.
The geometry of blocks, checkpoints and buckets does not change. A cache on
an ordinary filesystem remains usable and shared, with the penalty of
4 KiB pages; the tmpfs/shmem route eliminates it in batches on the nodes tried.

It is not enough to look for the requested `BASE` and ignore the rest of the text: there is
no directory of offsets and the checks of duplication, completeness and
contiguity of the streams span lines of other subslices. A partial
parser would let through errors that `Eager` rejects. `mmap` of the text
would avoid a copy but would introduce `SIGBUS` in case of truncation during
parsing; reading into an owned buffer keeps the bytes stable while
the parser works. The two optimisations kept are small: accumulating
the digits in the already existing scan and avoiding the zeroing of the buffer
before `read()`.

The callers were checked without modifying them. In the solver the ordinary
route already sets `flat_max_pieces=0` and passes `index_image`; the raw route
remains `Eager`. In the service the instance is built in the parent before the forks.
The scan opens both the lazy adapter and a second complete `egdb_raw`
for manifest and `FastReader`; the adapter is used also for coverage,
so it parses again indices already parsed by the other object. In
`scan_fast.cpp`, the constructor of `CoverTable` queries all 2 592
materials/colours: it forces all files to be loaded, even for a small scan
on a complete database. This explains why the lazy mode alone does not
eliminate the double opening in the scan.
Sharing that object would eliminate double work, but would require changing
the interface of the adapter and other parts of `verify`, excluded from the task.
I do not change the checker line: on immutable sources it uses the same
checks on the needed files and keeps the advantage of the lazy opening.

## Tests, size of the trusted base and reproduction

WSL, synthetic only, `nice -n 19`, `-j1` builds: before the fixes
six new assertions failed in `egdb_raw`, three on the image tables,
and a descriptor leak in the failed-allocation test. No test
or measurement with the real database was run on the laptop.

**36632**, cpu05, initial load `0.06 1.28 9.29`, final
`1.28 1.28 2.17`: `egdb` differentials 8/8 without and with image on
both databases; three additional comparisons of five million 9–10 positions,
all entry points and two passes, zero differences. `verify` 27/27 on
both databases, including the stored reports. `verifica` identical to the
reference on both. All real tests of `egdb_raw` pass, including
the two exhaustive lazy/immediate tests up to five pieces and of ten million
positions; only `unit` fails, on four assertions of the new
reproducer that wrongly repaired also the healthy files. That reproducer
now repairs only the faulty file. The complete suite is therefore not declared
green in this job. Four Python differentials are skipped: prototype
not present among the authorised/copied directories, nor in this working copy.

In job 36632 ASan+UBSan reports no sanitizer errors, but meets the
same four assertions of the reproducer. TSan compiles and does not start with
ASLR active (`FATAL: ThreadSanitizer: unexpected memory mapping`). The final
job below also resolves this limitation of the environment.

Count `git diff --numstat -- egdb_raw/src egdb_raw/include`, with respect to
`c36eb3d`: **+72 −31**, net +41 lines in the trusted base, comments included
(`database.cpp` +59 −24; `idx1.cpp` +5 −3; public header +8 −4).
With respect to before the on-demand opening (`c36eb3d^`), opening and review
together: **+431 −178**. No line of `verify` modified in this review.
CRC-32C, alignment and shmem collapse remain entirely in `egdb`, outside
the trusted base. Tests and scripts are not part of this count.

**36643, final test net on the kept tree**, cpu04, initial load
`0.13 0.08 0.08`, final `1.39 1.48 2.04`: **zero failures**, no warnings
in the Release or sanitizer builds.

- `egdb_raw`: 6 tests run, 6 passed, on each database; the other
  4 are the Python differentials skipped because the prototype mentioned
  above is missing. The unit test ends with **9 918 167 checks, zero errors**;
  `unit_io_faults` passes too. Lazy/immediate: **291 719 288 positions** exhaustive
  up to five pieces and **10 000 000 random** per database, with **8 threads**
  racing on first use, zero differences; coverage, manifest and two million
  `FastReader` comparisons included.
- `egdb`: **8/8** without image and **8/8** with the image actually mapped,
  on each database. With shmem, differentials, cursors and
  threads also pass on both. Four additional 9–10 comparisons (without image,
  construction, mapping from disk, shmem mapping), each of five million
  positions, all entry points and two passes: zero differences.
- `verify`: **27/27** on each database, corpus and stored reports
  included. `egdb_tool verifica` matches byte for byte the reference
  `c36eb3d`, on both databases; manifests unchanged.
- **ASan+UBSan and TSan pass on both readers**, including concurrent first
  uses, permanent errors and concurrent image builders.
  TSan requires `setarch x86_64 -R` for the process only; the first start with
  ASLR fails before `main`, the second ends without reports.
  No system setting modified. The four positive logs are
  `san_addressundefined_egdb_raw.log`, `san_addressundefined_egdb.log`,
  `san_thread_egdb_raw_noaslr.log`, `san_thread_egdb_noaslr.log`.

Final measurements of the same job, CPU 0, three external and three internal repetitions,
one million positions; CPU medians in ns/lookup:

| Database and load | Private THP | Image disk | Image shmem |
|---|---:|---:|---:|
| 2–8, random single | 204.9 | 209.6 | 205.8 |
| 2–8, random batch 16 | 111.7 | 114.1 | 112.5 |
| 2–8, search single | 126.0 | 126.8 | 126.4 |
| 2–8, node batch | 93.8 | 94.2 | 93.8 |
| 9–10, random single | 287.3 | 305.8 | 294.5 |
| 9–10, random batch 16 | 116.4 | 124.1 | 116.0 |
| 9–10, search single | 175.3 | 178.9 | 175.1 |
| 9–10, node batch | 96.6 | 100.2 | 96.8 |

On cpu04 there therefore remains **+2.5%** in the random single shmem compared with
private, against +6.4% on disk; in the other loads the difference is within
1%. On cpu05 the pinned comparison of job 36640 was equivalent also
in the random single. I do not promise universal elimination of the penalty:
there is no `perf` to attribute the residual among TLB, cache and physical placement.
The three external disk medians for the 9–10 batch are 115.5/124.1/124.5 ns:
the table keeps the median, without hiding this variability.

Pure lookups of the trusted reader, second pass of one million positions,
CPU median of three alternated old/new processes: **1.1356/1.1346 s**
on 2–8; **1.1673/1.1675 s** on the complete 2–10. No measurable
regression. The times of the suites with four concurrent tests are
correctness tests, not performance measurements.

Scripts with prefix `apri2_` in `egdb/cluster_jobs`. From the root of the working
copy, PowerShell, one job at a time:

```powershell
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 15 16 egdb/cluster_jobs/apri2_01_base.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 90 24 egdb/cluster_jobs/apri2_02_correttezza.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 20 16 egdb/cluster_jobs/apri2_03_esperimenti.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 20 16 egdb/cluster_jobs/apri2_05_condivisa.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 15 16 egdb/cluster_jobs/apri2_06_allineamento.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 90 24 egdb/cluster_jobs/apri2_04_finale.sh egdb_raw egdb core verify solver ref corpus scripts docs
```

The builds and the large images are in `$SCRATCH`; `$BUILD/apri2-base` and
`$BUILD/apri2-fix` keep only three small executables for alternated
comparisons. The scan reports are copied into `$SCRATCH/rapporti` and
passed with `DAMA_SCAN_REPORTS`. The original wrapper remains unchanged.
Script 01 uses `apri2_base.tar.gz`, a `git archive c36eb3d` archive of the two
readers, of `core` and of the rules: the reference remains reproducible even
after the uncommitted changes of the review.
`apri2_correzioni.tar.gz` keeps the corrected state before the optimisations
to repeat the comparisons of job 03; `apri2_prima_shmem.tar.gz` keeps the
state with serial hardware checksum before the large mappings and the three
chains, for job 05. They contain no database. Script 06 explicitly normalises
the alignment of the sections in the test copies.
Script 04 uses the current code and redoes the whole test net, the comparisons with
memfd and pinned measurements on one CPU. The processes started by the memfd runner are
waited for and end with the parent in case of error. The unnamed backends
disappear when the last mapping is closed; no service remains running.
