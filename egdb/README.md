# egdb — fast, untrusted reader of the Kingsrow Italian WLD database

`egdb/` reads the same files as `egdb_raw/` (Kingsrow Italian WLD database,
version 2, `.cpr1` / `.idx1`, docs/EGDB_FORMAT.md) and returns **exactly the
same answers**, as fast as possible. It is meant for the search (`solver/`)
and for a fast pre-pass of the consistency scan. The design, the measurements
and the record of every experiment are in `docs/worklog/FAST_EGDB_READER.md`.
The subsequent cluster review and optimisations are in
`docs/worklog/EGDB_OPTIMISATION.md`.
The full-database follow-up is in `docs/worklog/EGDB_OPTIMISATION_2.md`.

C++20, g++ 13 compatible, `-Wall -Wextra -Wpedantic` clean, no dependencies
beyond the standard library, POSIX `mmap`, `egdb_raw/` and `core/`.

## Trust boundary

- **Not trusted** (DESIGN.md 2.4). Nothing that enters a certificate may rely
  on it; the trusted reader is `egdb_raw/`. Untrusted code may depend on
  trusted code, never the reverse: `egdb/` links `egdb_raw` (its `.idx1`
  parser, format constants and Tunstall tables) and `core` (positions, capture
  detection). Neither is modified.
- **Raw values.** `lookup()` returns the stored value, like
  `egdb_raw::Database::lookup`, including the meaningless values stored for
  capture positions. `lookup_checked()` is the separate convenience entry
  point that answers `Excluded` when either side has a capture (core's
  `has_capture` on the position and on the position with the side flipped).
  `egdb/` never turns an excluded position into a leaf value (DESIGN 8 ter,
  point 9: excluded positions may only seed proof numbers).
- **Equality with egdb_raw** is what the tests check (below): ≥ 5 000 000
  random positions per entry point, exhaustive cursor comparisons, a
  synthetic database with the cases the real files lack.
- **Safety.** `open()` repeats egdb_raw's structural checks (file set, BASE
  lines, stream contiguity and bounds), so no lookup reads outside the stream
  of its subslice. Every checkpoint line, when built, checks that the codes of
  its block sum to the span given by the `.idx1`; a mismatch throws
  `egdb_raw::FormatError`. Invalid positions give `Value::Invalid` (egdb_raw
  throws `std::invalid_argument`).

## API (`include/egdb/egdb.hpp`, namespace `egdb`)

```cpp
enum class Value : uint8_t { Unknown, Win, Loss, Draw,          // = egdb_raw Result / DLL codes 0..3
                             NotCovered, NotStored, Invalid,
                             NotCheap,     // lookup_if_cheap only
                             Excluded };   // lookup_checked only
struct Options { int max_pieces = 10; int flat_max_pieces = 5; bool huge_pages = true;
                 int prebuild_threads = 0; std::string index_image; /* + experimental switches */ };

class Database {
  static std::unique_ptr<Database> open(const std::string& dir, const Options& = {});
  Value lookup(const dama::Position&) const;           // 1. single (core layout)
  Value lookup(const egdb_raw::Position&) const;       //    single (egdb layout)
  Value lookup_checked(const dama::Position&) const;   //    + Excluded for capture positions
  Probe prepare(const dama::Position&) const;          // 2. two-phase: index + prefetch
  Value finish(const Probe&) const;
  void  lookup_batch(const dama::Position*, size_t, Value*) const;   // 2b. batch (successor lists)
  Value lookup_if_cheap(const dama::Position&) const;  // 3. conditional
  bool  rank(const dama::Position&, Rank&) const;      // 4. slice, colour, index
  static dama::Position unrank(const Material&, egdb_raw::Color, uint64_t index);
  void  decode_values(const Material&, egdb_raw::Color, uint64_t begin, uint64_t end, uint8_t* out) const;
  void  prebuild_checkpoints(int threads) const;
  MemoryReport memory() const;
};
class Cursor { Cursor(db, material, colour, begin = 0, end = all); bool next();
               uint64_t index(); Value value(); dama::Position position(); };
Stats& thread_stats();   // 5. per-thread counters (only in the EGDB_STATS=1 build)
```

**Positions.** `dama::Position` of `core/` (square n = bit n−1, side
`WHITE = 0`, `BLACK = 1`). The conversion to the database layout (bit order
reversed inside each nibble) is 8 instructions per mask. A position must be
valid in the sense of `egdb_raw::is_valid`; otherwise `Value::Invalid`.

**Two-phase and batch.** `prepare()` computes slice, subslice and index and
prefetches the bucket entry (or the flat byte); `finish()` completes. The
benchmark uses a lookahead of 8 probes. `lookup_batch()` runs a 4-stage
software pipeline over groups of 32 positions (index → bucket → block and
checkpoint line → segment bytes → decode), prefetching all four cache lines of a 256-byte segment and each stage's cache
line for all positions before the next stage reads any of them. This is the
entry point for "all successors of a node".

**Conditional lookup.** Answers when this is cheap, otherwise
`Value::NotCheap`. "Cheap" means: no scan of a 4 KB block and no access to a
data page this process has not already decoded. Concretely it answers the
early returns (no pieces, not covered, not stored, invalid), single-valued
subslices, flat arrays (RAM), and blocks whose checkpoint line is already
built — a built line proves this process scanned that block, so the page was
resident then. It does not detect pages evicted since (on the cluster nodes
the database fits in RAM; see FAST_EGDB_READER.md). It never issues a system call.

**Sequential access.** `Cursor` visits a normalised (slice, colour) in index
order: values are decoded run by run straight from the stream into a
4096-value buffer; the position is updated incrementally (next combination
of the white kings, then black kings, then men; `pdep` to place them on the
free squares), with a full unrank only at a change of the number of black men
on the first row. `decode_values()` gives only the values. `rank()` /
`unrank()` convert in both directions. Positions come in the normalised
orientation, with the stored colour to move.

**Statistics.** `Stats` counts lookups, early answers, single values, flat
hits, block lookups, checkpoint hits and builds, code bytes scanned,
conditional refusals and cursor values, per thread (`thread_local`). The
counters exist only in the library compiled with `EGDB_STATS=1` (targets
`egdb_stats`, `egdb_native_stats`); in the normal build the code that would
update them is not compiled.

**Threads and memory.** Lock-free. After `open()` the only shared writes are
the checkpoint lines: each is written by whoever needs it first (relaxed
stores of identical values, then a release store of its state word (including catalog/vmap); readers
use acquire), so concurrent builders are harmless. Memory owned by the
library:

| table | bytes | 2–8 pieces |
|---|---|---|
| block starts + catalog/vmap | 6 per 4 KB block | 7.3 MB |
| bucket table | ~4–16 per block | ~14 MB |
| checkpoint lines (including hot decoding metadata) | 64 per block, virtual: a page appears when first written | ≤ 78 MB |
| flat 2-bit arrays (≤ 5 pieces) | 1/4 per position | 29 MB |

Byte-wise ranking adds 24 KiB of read-only constants, plus a 16-byte rank table;
there is no extra memory per block. The byte-wise rank is enabled by default
when the compiler target has POPCNT; other targets retain the five-step rank.

The `.cpr1` files are mapped `PROT_READ, MAP_SHARED` (shared page cache, as
egdb_raw) with `MADV_RANDOM`; the tables use anonymous memory with
`MADV_HUGEPAGE`.

## Shared index image (`Options::index_image`)

Opening the 2–10 piece database parses 528 MB of `.idx1` text: about 4 s and
0.7 GB of private tables in every process (`docs/worklog/DATABASE_OPENING.md`). With
`Options::index_image = FILE` the tables are kept in a file and mapped instead:

- If `FILE` exists and was made from the same files, `open()` maps it
  read-only and reads no `.idx1`: a few milliseconds, and the block starts,
  catalogs/permutations and buckets are pages of one file, shared by every
  process that maps it (page cache), not private copies. Private memory: the
  subslice table (64 bytes per subslice, about 0.6 MB for 2–10) and, as
  without the image, the checkpoint lines each process builds when it scans a
  block.
- Otherwise `open()` reads the `.idx1` files as usual and writes `FILE`
  (temporary file, `fdatasync`, `rename`), holding an `flock` on `FILE.lock`:
  processes that start together wait for the first one and then map its file,
  so the 2–10 index is parsed once per node, not 28 times. A file that cannot
  be written (no space, no directory) is not an error: that open just reads the
  `.idx1` files (`MemoryReport::image_state` 3).
- **Same files**: the image records egdb_raw's manifest (SHA-256 of names,
  sizes, expected CRCs), the stat identity of every `.idx1` and `.cpr1` (size,
  device, inode, mtime, ctime: a replaced or rewritten file changes it), the
  options and table layout it depends on (`max_pieces`, structure sizes,
  checkpoint and bucket geometry). Any difference: not used, rebuilt. Before
  use, every subslice descriptor is checked against the directory (its file,
  its size, its stream inside the `.cpr1`, its block and bucket ranges inside
  the image), so a damaged or foreign file is refused rather than read; the
  three arrays themselves are used as written (the file appears only by
  `rename` once complete).
- Put it on node-local scratch (or next to the build), never in the database
  directory; it is 536 MB for 2–10 pieces (22 MB for 2–8). It excludes
  `accelerator_path` (the accelerator is built from a reader without image).
- **Lookup speed.** The mapped tables are 4 KiB file pages (these nodes have
  no huge pages for file or shared memory: `MADV_COLLAPSE` is refused),
  while the private tables use transparent huge pages: on 9–10 pieces
  lookups cost 2–8 % more CPU (batch per node +3.5 %, single +8 %), on 2–8
  nothing measurable (job 36625). `Options::index_image_huge_copy = true`
  copies the three tables into private THP memory after mapping (0.23 s,
  515 MB): the old speed exactly, for a process that forks its workers
  (`servizio`), whose children share the copy.
- `MemoryReport::image_state` (1 mapped, 2 built by this open, 3 not usable
  and not written) and `image_bytes`; `Database::manifest_sha256()` gives the
  manifest identity without egdb_raw.

The solver selects it with `--indice-db FILE` (also for `servizio` and
`classifica`). The plain open itself also got cheaper: whole-file `read()`
instead of a stream copy, and the source identity from `stat` instead of a
hash of the 528 MB of text.

## Shared accelerators

An optional immutable accelerator can be built once on the cluster with
`egdb_index_native DB FILE 28 64`, then selected with
`Options::accelerator_path`. It shares the block indices, checkpoints and
packed values between independent processes, and adds an 8-byte directory
entry that goes straight to the original compressed codes. Existing lookup
signatures and default options remain available.

`egdb_index_native DB FILE 28 64 men` also packs every stored men-only slice
into 2-bit arrays, checking every added position against the plain trusted
`egdb_raw::Database::lookup` before publishing. Open this file with
`Options::flat_men_only=true`. Loading an existing accelerator never rebuilds
its packed values. The file header and `.manifest` record its source identity;
the command checks source CRCs at construction. Source and accelerator files
must remain immutable while readers use them.

Set the target to `0` to share only the existing tables and packed values.
`accelerator_huge_copy`, `accelerator_flat_huge_copy` and
`accelerator_checkpoint_huge_copy` independently copy the direct directory,
packed values and original block tables into anonymous memory eligible for
THP. These copies belong to one Database object: share it among threads, or
open it before `fork`. `MemoryReport::copied_bytes` counts the private copies;
`direct_bytes` is already included in `accelerator_bytes`. The cluster report
documents the measured tradeoffs and NUMA policies.

The extra differential command is `egdb_db_tests[_native] full`, with
`DAMA_EGDB_DIR` pointing to the full database. It checks at least five million
9–10-piece positions across every slice and every entry point, twice.
`DAMA_EGDB_ACCELERATOR`, `DAMA_EGDB_FLAT_MEN`, `DAMA_EGDB_ACCELERATOR_COPY` and
`DAMA_EGDB_FLAT_COPY`, `DAMA_EGDB_CHECKPOINT_COPY` and `DAMA_EGDB_PREFETCH_LINES`
select accelerator test configurations. They affect the
test program only; applications configure `Options` explicitly.

On the full database, target `64`, `accelerator_huge_copy=true` and
`direct_prefetch_lines=2` gave the best measured successor batches: 100.4 →
69.8 ns per lookup, or 178.09 → 234.41 M lookups/s with 28 threads (job 36574,
warm). The shared file costs 23.29 GiB and its private THP directory copy
20.93 GiB per Database. Build large files under the job's `$SCRATCH`:

```sh
egdb_index_native "$DAMA_EGDB_FULL" "$SCRATCH/full-64" 28 64
```

This configuration exceeds the per-job memory share for four simultaneous
full-database jobs on a 503 GiB node. Retain the existing checkpoint path
for that deployment; the smaller target-512 directory was slower. The
report gives the memory accounting and limits. The optional men-only
conversion was rejected for the measured workload (1.62% eligible leaves);
it is covered by synthetic tests and verifies every new value when built,
but no full-database men-only conversion was built in this campaign.

## Files

| file | content |
|---|---|
| `include/egdb/egdb.hpp` | public API |
| `src/internal.hpp` | internal layout: bit tricks (pext/pdep/rev32/next combination), binomials, Tunstall tables, `Sub`, `SliceDesc`, `Line`, `Impl` |
| `src/open.cpp` | `open()`: file set, `.idx1` (egdb_raw's parser), mappings, block arrays, buckets, flat arrays, prebuild |
| `src/image.cpp` | the shared index image: write, check, map; the manifest; the build lock |
| `tool/egdb_apertura.cpp` | what an open costs, for both readers (`docs/worklog/DATABASE_OPENING.md`) |
| `src/lookup.cpp` | lookup path, two-phase, batch, conditional, checked, rank |
| `src/cursor.cpp` | unrank, stream decoder, `decode_values`, `Cursor` |
| `tool/egdb_bench.cpp` | benchmark (below) |
| `tests/unit_tests.cpp` | tests without the database (+ synthetic database) |
| `tests/db_tests.cpp` | tests on the real database |

## Building and testing

```sh
cmake -S egdb -B ~/dama-build/egdb -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/egdb -j
cd ~/dama-build/egdb && ctest                    # without the database: db_* tests Skipped
DAMA_EGDB_DIR=/path/to/db ctest                  # with it
```

`-DEGDB_NATIVE=ON` compiles the `egdb` library itself with `-march=native`
(for the solver on the cluster). Independently of that option, the
benchmark/test variants `*_native` are always compiled with `-march=native`
and the plain ones without it.

Compile-time switches kept for the experiments of FAST_EGDB_READER.md (defaults
are the measured best): `EGDB_SEG_BYTES` (checkpoint granularity, 256),
`EGDB_SCAN8` (8 code bytes per scan step, 1), `EGDB_BRANCHLESS_COLEX` (1), e.g.
`-DCMAKE_CXX_FLAGS=-DEGDB_SEG_BYTES=128` in a separate build directory.

Additional measured switches (defaults on): `EGDB_LINE_META`,
`EGDB_PREFETCH4`, `EGDB_FUSED_LAYOUT`, `EGDB_SCAN_PAIR`, `EGDB_SMALL_COLEX`.
`EGDB_BYTE_COLEX` defaults on with POPCNT and off otherwise. Set it to 0
before comparing `EGDB_BRANCHLESS_COLEX=0` with the five-step rank.
`EGDB_BATCH_GROUP=32` and `EGDB_BUCKET_BITS=1` retain the original geometry.
The cluster scripts reset these switches explicitly for individual experiments.

| test | needs db | content |
|---|---|---|
| `unit`, `unit_native` | no | core↔egdb layout square by square; rev32, pext, pdep against reference loops; binomials; colex rank/unrank/next combination for all k-subsets of n ≤ 12; index function equal to egdb_raw's and unrank its inverse on 630 000 random positions of all 210 slices (2–10 pieces); a synthetic db2..db7 written by egdb_raw's own test program (`--write-synthetic`), with UNKNOWN in the data, `.` lines and a colour not stored: every position of every slice ≤ 3 pieces and of 2020 through the cursor and all entry points, random positions of 4–7 pieces, with and without flat arrays — compared with egdb_raw |
| `db_diff`, `db_diff_native` | yes | `DAMA_EGDB_FAST_DIFF_N` (default 5 000 000) positions: 78 % stored materials in both orientations and both sides to move (captures included), 8 % arbitrary material (no pieces, > 5 per side), 4 % 9–10 pieces, 9 % at block / subslice / slice boundaries (made with `unrank`, checked against egdb_raw's index function), 1 % invalid; every entry point (`lookup` core and egdb layout, `prepare`/`finish`, `lookup_batch` in groups of 1–70, `lookup_if_cheap` before and after, `lookup_checked`) against egdb_raw, two passes; then N/5 more positions with flat arrays off (`DAMA_EGDB_FAST_PREBUILD=T`: also every checkpoint prebuilt) |
| `db_cursor`, `db_cursor_native` | yes | every position of every slice ≤ 4 pieces, of 3020, 1112, 0302, 2120 and (`DAMA_EGDB_FAST_CURSOR_6`, default on) 0303, 3030, both colours, flat arrays on and off: position ranks back with egdb_raw's index function, value = egdb_raw, `decode_values` = cursor; a cursor across the subslice boundary 2^31 of the first 8-piece slice larger than 2^31 (when 8 pieces are loaded); rank∘unrank = identity on 2000 indices of every slice of 2–10 pieces, colour-swapped twins included |
| `db_threads`, `db_threads_native` | yes | 8 threads on a fresh database (checkpoint lines built concurrently), all entry points, plus a cursor thread, against single-thread answers; flat arrays off and on |
| `unit` (index image) | no | the synthetic test above with `index_image` (built by the first open, mapped by the second: every entry point = egdb_raw); manifest = egdb_raw's; a damaged magic, a truncated file, subslice records pointing outside the files, a rewritten `.idx1` (new ctime), another `max_pieces`: never used, rebuilt; an unwritable place: state 3, answers unchanged; 8 threads opening together: exactly one builds; with `accelerator_path`: refused |

With `DAMA_EGDB_INDEX_IMAGE=FILE` every `db_*` test (and `egdb_db_tests full`)
opens through the image: the first open builds it, the others map it.

Without `DAMA_EGDB_DIR` the database tests exit with 77 and CTest reports
them as **Skipped**.

## Benchmark

```
egdb_bench --db DIR [--n COUNT] [--threads N] [--reps R] [--seed S] [--pieces MIN-MAX]
           [--workloads random,search,cursor,scan,scaling,breakdown] [--flat P] [--prebuild T]
           [--raw-n COUNT] [--cursor-n COUNT] [--walk-len L]
           [--no-checkpoints] [--no-buckets] [--no-huge-pages]
```

TSV on stdout (comment lines start with `#`). Every workload runs through
egdb_raw first and reports the speed-up of each egdb entry point against it,
both on wall time and on the threads' CPU time (`cpu_*` columns: robust on a
shared machine). Each measurement is repeated `--reps` times and followed by a
`median` line; the first repetition of an egdb entry point also builds the
checkpoint lines it needs. Binaries: `egdb_bench` (portable),
`egdb_bench_native` (`-march=native`), `egdb_bench_stats`,
`egdb_bench_native_stats` (with counters, printed as `# stats` lines).
See `docs/worklog/FAST_EGDB_READER.md` for the command lines used and the results.

## Measured speed (cluster)

Xeon Gold 6238R, g++ 13.3.0, `-march=native`, one worker, 2–8 pieces.
Job **36460**, baseline and candidate alternated in the same job, five
rounds of three repetitions; medians of thread CPU time, ns per lookup:

| Workload | Frozen baseline | Optimised |
|---|---:|---:|
| Random, single | 256.4 | 244.2 |
| Random, batch of 16 | 151.2 | 125.8 |
| Search-like, single | 160.4 | 150.4 |
| Search-like, batch per node | 121.1 | 106.8 |
| Random, only 8 pieces, batch of 16 | 199.3 | 154.1 |
| Search from 8-piece positions, batch per node | 171.2 | 136.2 |

Job **36463**, 28 threads: random batches **143.7 → 165.5 M lookups/s**;
search batches **174.9 → 194.0 M lookups/s**. With 28 separate processes,
median time per process: random batch **185.5 → 151.6 ns**, search batch
**142.8 → 122.3 ns**. These process intervals overlap but are not synchronised
throughput measurements.

All eight database/unit tests passed in both jobs, with 5,000,000 random
positions per differential test, exhaustive cursors and concurrent stress.
The full-size raw/fast checksums in job 36460 agree; benchmark mismatches and
checksum disagreements now terminate with an error. `parallel` is an
additional benchmark workload running only the requested thread count.

The longer cursor comparison (job 36464, up to 30 million positions per slice)
confirms 3.2–4.0 ns per position for both baseline and retained implementation
on the large 5–8 piece slices.

The public API is unchanged. Use `lookup_batch()` once per successor list;
the solver must still exclude captures on either side before treating stored
values as leaves. Measurements, sequential access, memory costs, discarded
experiments and reproducible job scripts are documented in
`docs/worklog/EGDB_OPTIMISATION.md`. Full 9–10-piece validation and the second
optimisation campaign are documented in `docs/worklog/EGDB_OPTIMISATION_2.md`.
