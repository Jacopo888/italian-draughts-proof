> English translation of docs/APERTURA_DATABASE.md as of commit c3577c1. The Italian original is the authoritative text.

# Opening the database without paying for it: reading on first use and shared index

Log of 14 November 2026. Measurements only on the cluster, with
`scripts/cluster/sol_job.sh`, label `apri`, one job at a time, node with the
complete 2–10 piece database (`SOL_FULLDB=1`). Code changed: `egdb_raw/`
(trusted reader), `egdb/` (fast reader, not trusted), one line of `verify/`,
one solver option. The starting point is `docs/PROFILO_CATENA.md`:
with the 10-piece database, opening it cost more than using it.

## In short

- **Where the time went** (section 1): an opening of the 2–10 read,
  checked and parsed all 96 `.idx1` (528 MB of text): 3.9 s warm,
  5.2 s cold, 296 MB (trusted reader) or 708 MB (fast reader) of private
  memory. Reading with streams 0.85 s, byte-by-byte CRC-32 1.08 s, parsing
  1.88 s, construction 0.18 s; directory listing, maps of the `.cpr1` and
  manifest less than a millisecond.
- **Trusted reader**: new mode `Database::Loading::OnFirstUse`. `open()` does
  only what does not read a `.idx1` (rules on the files, maps, manifest): 1–4 ms
  and 0.3 MB. A file is read and checked — with the same checks, the
  same code and the same error message — the first time a call
  needs it; a malformed file is rejected at that point and at every later
  use, never interpreted. `Eager` remains the default
  (`egdb_tool verifica`, scan). The checker uses `OnFirstUse` (one line in
  `verify/`). The full opening is faster too: 1.9 s instead of 3.9 s
  (reading with `read`, CRC 8 bytes per step, a repeated call removed from the
  parser).
- **Fast reader**: shared image of the index (`Options::index_image`,
  in the solver `--indice-db FILE`), built once per node under a
  `flock`, tied to the manifest and to the `stat` identity of every file, never in the
  database folder: opening costs 3–6 ms and 0.6 MB, the tables (536 MB) are
  pages shared by all processes. Without the image the opening costs 2.2 s
  instead of 3.9 s.
- **Effect** (job 36624, section 5): `dama_verify cert` from 3.96 s and 393 MB to
  **0.02 s and 5 MB** (small certificate), from 4.14 s to **0.33 s** (1.7 MB,
  36 037 records); 28 verifications together from 4.8 s to 0.04 s. Start of a solver
  job from 3.93 s and 745 MB of index to **0.02 s and 1.2 MB**; 28 starts together
  from 4.87 s to 0.055 s; `classifica` from 3.92 s to 0.01 s. A long worker that
  touches all slices: pays for each file once (`egdb_raw`), or nothing
  (`egdb` with the image, 0.005 s to open and the shared index).
- **No answer changes**: same values on every position up to 5 pieces
  (291 719 288) and on 10 000 000 random positions of the 2–10 with 28 threads
  racing on first use, same messages on malformed files, same manifests
  (`7a46c08f…`, `98caf23f…`), same output of `egdb_tool verifica` on the 2–8 and
  on the 2–10, same checker verdicts, same solver certificates
  with and without image; all tests of `egdb_raw`, `egdb` and `verify`
  pass (section 4).
- **Lookup speed**: unchanged (within 1%) for `egdb_raw` in both
  modes and for `egdb` without image; with the image +2–8% CPU per lookup
  on the 9–10 piece slices, because these nodes do not give huge pages to
  file mappings; the option `index_image_huge_copy` restores the previous speed
  at the price of a private copy (5.6).
- Jobs: **36612** (measurements before), **36616** (tests), **36623** (measurements,
  interrupted by a script error), **36624** (before/after measurements),
  **36625** (huge pages and speed with the image), **36626** (tests
  on the final tree).

## 1. Where the time and memory went

Job **36612** (cpu04, load 0.1–1.7, 2–10 database on the node's local disk:
96 `.idx1` files for 528 583 534 bytes of text, 30 798 768 block lines in
3 402 `BASE` lines; 96 `.cpr1` for 126 GB). The tool `egdb_apertura passi`
repeats one by one the steps of an `Eager` opening (section 6). "Cold" = the
`.idx1` removed from the page cache with `posix_fadvise(DONTNEED)` just
before; "warm" = right after another opening.

| Step | Cold | Warm | Notes |
|---|---:|---:|---|
| directory listing (`stat` of 192 files) | 0.7 ms | 1.2 ms | |
| reading the `.idx1` with `ifstream` → `ostringstream` → `string` | 2.19 s | 0.85 s | 0.65 s system: two copies, 323 000 page faults |
| the same reading with `open`/`read` into a string of the right size | | 0.17 s | |
| CRC-32 of the text (byte by byte) | 1.09 s | 1.08 s | needed only by `verify_crc` |
| parsing (`parse_idx1`) | 1.88 s | 1.89 s | 61 ns per line; at every line it recomputed `slice_size` |
| construction of the global vectors | 0.18 s | 0.18 s | |
| `mmap` of the 96 `.cpr1` | 0.4 ms | 0.4 ms | |
| manifest (SHA-256 of ~10 KB) | < 0.1 ms | < 0.1 ms | |

Memory: the parsed index takes 176 MB (6 bytes per block); the process
ended the opening with 296 MB anonymous (vectors grown by doubling, memory
released but not returned) and a peak of 760 MB during parsing (text and entries of
every file together). Full openings:

| | Wall time (warm) | Cold | Anonymous memory after opening |
|---|---:|---:|---:|
| `egdb_raw` `Eager` (checker, scan, `egdb_tool`) | 3.90 s | 5.15 s | 296 MB |
| `egdb` (solver, `flat 0`) | 3.85 s | 5.16 s | 708 MB (index 536 MB: starts, catalogues, buckets) |
| 28 processes together, each | 4.6 s | | same values, 28 times |

`egdb` costs as much as `egdb_raw` plus the construction of the tables (buckets,
lines) and a byte-by-byte FNV hash over the whole text (the identity of the source
for the accelerator), minus the CRC. In the solver the same opening is 3.2 s and
745 MB (`database_indice_byte`), in the checker 4.1 s and 394 MB of RSS:
PROFILO_CATENA 2.

Conclusion of the measurements: (a) almost all the time is reading, checking and
parsing text that a checker call or a short job does not use:
a certificate touches a few slices, the opening parses all 210 of them; (b) a
part (streams, byte-by-byte CRC, `slice_size` per line, doubling
vectors) was slow for no reason; (c) in the solver every process redoes the
same parsing and keeps the same private copy of the index.

## 2. What changed

### 2.1 Trusted reader (`egdb_raw/`): reading on first use

`Database::open(cartella, max_pezzi, caricamento)` has a third argument,
`Database::Loading`, with two values:

- `Eager` (the default): as before, `open()` reads and checks every
  `.idx1`. It is the mode of `egdb_tool verifica`, of the coherence scan and of
  every caller that says nothing.
- `OnFirstUse`: `open()` does everything that does not require reading a `.idx1`, and
  the `.idx1` of a file is read and checked the first time a
  call needs one of its slices.

**What `open()` still guarantees, in both modes.** The rules
on the set of files (README of `egdb_raw`, "Files and directory rules"):
`db2`…`db7` present, for 8, 9, 10 pieces all or none, no level without
the previous one, `.cpr1` and `.idx1` in pairs; the same errors with the same
messages. Every `.cpr1` is opened, measured and mapped read-only; every
`.idx1` is measured with `stat`. The manifest is computed (same text, same
digest: section 3, point 7). The table that says which file holds each normalised
slice (`slice_file_prefix`, FORMATO 2.1). The number of pieces loaded
(`max_pieces_loaded`), on which the `NOT_COVERED` answers depend.

**What moves to first use, with `OnFirstUse`.** For the file of the slice
a call needs: reading the `.idx1` (whole, with one
`read`), its CRC-32, the parsing (`parse_idx1`) with all the per-line checks,
the checks across lines and the layout of the streams with respect to the size of the
`.cpr1` (FORMATO 5.1, 5.2), the checks "every slice has at least one colour, every
stored colour has a line for every subslice" (FORMATO 6, 4.4) for the
slices of that file. They are the same functions, called with the same arguments,
as in the `Eager` opening. Only one new check: the `.idx1` must still have the
size seen by `open()`, otherwise `FormatError` (so the parsed text
is always the one the manifest describes).

These need a file: `lookup` and `coverage` of a material that the database
stores (that is, with both sides present, at most 5 pieces per side and at most
the number of pieces loaded), `load_all()`, `verify_crc()`, `verify_decode()`,
the construction of a `FastReader` (the files up to its `max_pieces`) and one of its
`lookup`s of a larger slice. These need no file, in both
modes: positions with one side without pieces, materials not covered,
invalid positions.

**Failure.** A malformed or unreadable file makes the call that
needs it throw the exception that the `Eager` opening would have thrown, with the same
message (`FormatError`, or `std::system_error` for I/O), and makes it throw again
at every later call that needs it: nothing of a file is made
visible until the file has passed all checks, and nothing remains of a failed
attempt. It is never interpreted. Calls that
need only other files do not change. `load_all()` throws what
the `Eager` opening would have thrown.

**Concurrency.** One mutex per database serialises the file reads; a file
already read is reached with a single atomic *acquire* load of its pointer,
without mutex. Many threads asking for the same file together: the first reads it,
the others wait for the mutex and then find the pointer already published; if the
file is malformed each receives the same error.

**Parsing speed (point 3 of the task).** Three simple changes, for
both modes: (a) the file is read with `open`/`read` into a string of its
size, instead of with `ifstream` copied into an `ostringstream` and then into a
string (before 0.85 s warm for 528 MB, after 0.17 s); (b) in `parse_idx1` the
subslice size, used to check every continuation
line, is computed once per `BASE` line instead of at every line
(30.8 million fewer calls to `slice_size`; same value, because continuation
lines always belong to the preceding `BASE` line); (c) the CRC-32
processes 8 bytes per step (the 8 classic tables, "slicing by 8") instead of one.
Moreover the vectors of a file are reserved at the right size before
being filled, and there are no longer global vectors growing by doubling.
No "clever" parsing: the parser remains the previous one, line by line.

### 2.2 Fast reader (`egdb/`): shared index

In the solver, reading on first use would not be the right choice: with the
service (`dama_solver servizio`, PROFILO_CATENA 4.1) the workers are children of
a process that has already opened the database, and what a child read after the
`fork` would be private and redone at every job. What is needed instead is that the parsed
index be **one per node, shared by all processes**, and that opening it
costs nothing. It is direction 4 of the task, and it is the one implemented in `egdb/`:

- `Options::index_image = FILE` (solver option `--indice-db FILE`). If
  `FILE` exists and was made from the same files, `open()` maps it read-only
  and reads no `.idx1`: the block tables (start, catalogue and
  permutation, buckets) are pages of a file, shared by all processes
  that map it through the page cache. What stays private is the table of the
  subslices (64 bytes each) and, as without image, the lines of the
  checkpoints that every process builds when it scans a block.
- If `FILE` is not there or is not good, `open()` reads the `.idx1` as before and writes
  `FILE` (temporary file, `fdatasync`, `rename`) holding a `flock` on
  `FILE.lock`: processes that start together wait for the first one and then map its
  file. A file that cannot be written is not an error: that opening reads
  the `.idx1` and that is all.
- "The same files": the image records the manifest of `egdb_raw` (names,
  sizes, expected CRCs), the `stat` identity of every `.idx1` and `.cpr1`
  (size, device, inode, mtime, ctime: a replaced or rewritten file
  changes it, and the ctime cannot be set back), and what the tables
  depend on (`max_pieces`, structure sizes, geometry of the
  checkpoints and of the buckets). Any difference: it is not used, it is rebuilt.
  Before use every subslice descriptor is checked against the
  folder (its file, its size, its stream within the `.cpr1`, its
  block and bucket ranges within the image), so a damaged
  or foreign file is rejected instead of read; the three vectors are used
  as written (the file appears only with `rename`, when it is complete).
- It lives on the node's local disk (`$SCRATCH`) or next to the build, never in the
  database folder. The trusted reader does not depend on it in any way.

The opening without image has also become cheaper: reading with `read`
instead of streams, and the identity of the source (for the accelerator and
the image) from the `stat` of the files instead of from a hash of 528 MB of text.
The parsing is that of `egdb_raw` (`parse_idx1`), hence faster too.

Reading on first use was not done in `egdb` as well: it would require
numbering the blocks per file instead of globally (the global tables that the
hot path indexes with `Sub::first`), and with the image it would not be needed:
the opening already costs milliseconds and nothing private.

### 2.2 Fast reader (`egdb/`): shared index

<!-- SEZ22 -->

### 2.3 The lines changed outside the two readers

- `verify/src/cert_kingsrow2.cpp`, one line, in `open_kingsrow2`:
  `egdb_raw::Database::open(directory)` →
  `egdb_raw::Database::open(directory, 10, egdb_raw::Database::Loading::OnFirstUse)`.
  Effects on the checker and on the scan: section 3, point 9.
- Solver (`solver/src/`), option `--indice-db FILE`: one line in
  `make_instance` (`main.cpp`), `"--indice-db"` added to `kInstanceOptions`
  (requests to the service must have the same instance options as the
  service) and to the usage comment of `servizio`, the field `index_image` in
  `DamaDbConfig` (`instance.hpp`), one line in `instance_dama.cpp`
  (`opts.index_image = cfg.index_image`). Without the option the solver behaves
  as before (with the faster opening of 2.2).
- `egdb_raw/tool/egdb_tool.cpp`: option `--pigra` before the command.
- Tools and tests: `egdb/tool/egdb_apertura.cpp` (new), `egdb_bench
  --index-image FILE [--index-image-huge-copy]`, `egdb_raw/tests/lazy_tests.cpp`
  (new), tests added in `egdb_raw/tests/unit_tests.cpp` and
  `egdb/tests/unit_tests.cpp`, `DAMA_EGDB_INDEX_IMAGE` in
  `egdb/tests/db_tests.cpp`, `--pigra` in `egdb_raw/tests/diff_prototype.py`;
  job scripts in `egdb/cluster_jobs/apri_*.sh` and the archive of the previous
  code `egdb/cluster_jobs/apri_base.tar.gz`.

Lines in the trusted base (`egdb_raw/src`, `egdb_raw/include`, count from
`git diff --numstat`): `database.cpp` +311 −156 (of which about fifty are
`verify_decode` reindented inside the per-file loop and the body of `load_file`
moved into `read_index`), `egdb_raw.hpp` +44 −11 (almost all comments),
`decode.cpp` +23 −4 (CRC-32), `idx1.cpp` +2 −1, `fast.hpp` +6 −2; `verify/`
+1 −1.

## 3. Why no answer can change (trusted part)

The changes to `egdb_raw/src/` are in `database.cpp` (the structure of the data
read, the opening, the per-file loading), `decode.cpp` (CRC-32), `idx1.cpp`
(one line). The reasoning, point by point:

1. **Same data, split by file.** Before, the subslice descriptors, the
   block indices, the catalogues, the permutations and the "slots" (one entry per
   slice and colour) were global vectors filled file after file. Now every file
   has its own `Index` with the same fields, filled by the same code
   (`read_index` is the body of the previous `load_file`: only the
   destination vectors change). Every normalised slice belongs to a single file
   (`slice_file_prefix`, FORMATO 2.1) and a `BASE` line of a slice of another
   file is rejected ("does not belong to this file", as before): so the slot
   of a slice was already written only by the lines of its file, and keeping it
   in the `Index` of that file changes no value. Where the slot lives
   (`keys[]`: file and position) is decided in `open()` with the same two functions
   that decide membership (`normalized_slices`, `slice_file_prefix`);
   `read_index` also checks that the key of the line points to its own file.
2. **Same text, same parsing.** The `.idx1` is read whole with `read`
   (the same bytes that `ifstream` gave), with the extra check that the
   size is the one seen by `open()`. The new CRC-32 is tested equal
   to the byte-by-byte definition (section 4) and gives the 192 expected CRCs on the real
   files. In `parse_idx1` the only change is where the size of the
   subslice used in checking a continuation line comes from: computed at the
   `BASE` line instead of recomputed at every line from the same data of the same
   `BASE` line (continuation lines belong to `out.back()`, which is
   the last `BASE` line with data: the only possibility admitted by the parser).
3. **Same checks, in the same order.** `load_files(insieme)` reads and
   checks the files of the set one after the other in file order
   (`read_index`), then checks the completeness of their slices in the order of the
   levels and of `normalized_slices` (`check_slice` is the body of the final loop
   of the previous `load`). The `Eager` opening calls `load_files(tutti)`: same
   order as before, hence same first error and same message. On first use
   `load_files({file})` makes the same checks restricted to that file; if only
   that file is malformed, the error is the same that `Eager` would have given
   (tested on nine kinds of malformed files, section 4). A single difference of
   order, only between different errors: before, a `.cpr1` was opened and mapped right
   before reading the `.idx1` of the same file, now all the `.cpr1` are
   mapped in `open()` before reading any `.idx1`; if a `.cpr1` cannot
   be opened or mapped (I/O error) and a preceding `.idx1` is malformed,
   the I/O error is now reported. The rejection remains.
4. **Nothing visible halfway.** An `Index` is built in a local variable,
   checked in full and only then published (*release* store of the
   pointer, under the mutex); whoever uses it reads it with *acquire*. If a
   check fails nothing is published, and the next call redoes the
   reading and fails in the same way. A published `Index` never changes again. The
   only data written after `open()` are these pointers and the `Index`es they
   point to.
5. **Same lookup of a value.** `lookup` makes the same steps as FORMATO 8
   (valid position, early returns, coverage, normalisation, index,
   subslice, block, decoding); the only change is the vector from which it reads indices,
   catalogues and permutations (those of the `Index` of the slice's file instead of
   the global ones, with the same values by point 1).
6. **Same coverage.** The limits (side without pieces, more than 5 per side, more
   pieces than the loaded level) are decided before reading any file, in
   both modes, from the same data of `open()`. For a covered material
   the file of its slice is read and the same decision is taken
   (`Stored` / `NotStored`; `NotCovered` for a slice without colours cannot
   happen because the file would have been rejected, before as now).
7. **Same manifest.** The text is made of names (from the CRC table of the
   DLL, as before), sizes of the `.cpr1` (from `fstat`, as before),
   sizes of the `.idx1` and expected CRCs. The size of a `.idx1` was the
   length of the text read; now it is the size given by `stat` in `open()`, and
   a text read with a different length is rejected: for an unmodified regular file
   they are the same number. The value is checked on the real files (the
   two known values, section 4). It costs one `stat` per file and the SHA-256 of about
   10 KB of text: milliseconds.
8. **Verifications and fast paths.** `verify_crc` and `verify_decode` call
   `load_all()` and then walk the same data in the same order (file by
   file, streams in order of position): same reports, tested equal on 2–8
   and equal to the previous program on 2–8 and 2–10 (`egdb_tool verifica`).
   `FastReader` builds the same checkpoints, now with one index per
   file.
9. **The checker.** `dama_verify cert` opens the database with `OnFirstUse`
   (one line in `verify/src/cert_kingsrow2.cpp`). With a valid database its
   lookups and its coverage are those of before (points 5 and 6), hence the
   same verdicts. With a malformed `.idx1` that the certificate uses, before the
   checker exited with code 2 ("database non apribile", "database cannot be opened"), now the lookup
   throws and the checker answers `NON_VALIDO E_INTERNO` ("not valid", internal error) with the message and
   code 3: never `VALIDO` ("valid"). With a malformed `.idx1` that the certificate does not use,
   before it exited with 2, now it can answer `VALIDO`: the verdict depends only on the
   values read, and the premise that cites the manifest remains dischargeable only where
   `egdb_tool verifica` (which opens `Eager` and reads everything) has passed, as before.
   The scan opens with `open_kingsrow2` (now `OnFirstUse`) and right after, in the
   same function, with `Database::open` `Eager`: a malformed database is
   rejected at opening as before; only the error text changes, without the
   prefix "--db kingsrow2: database non apribile:".

## 4. Tests

On the cluster, job **36616** (all the new code, g++ 13.3, 2–8 and
2–10 databases), repeated on the final tree in job **36626** (section 6). Locally (WSL,
g++ 15) the tests without database.

| Request | Test | Outcome |
|---|---|---|
| (a) lazy = immediate, exhaustive | `egdb_lazy_tests` (`db_lazy_vs_eager`): every valid position up to 5 pieces, both sides to move, 28 threads on a just-opened `OnFirstUse` database | 291 719 288 positions on the 2–10 (and on the 2–8), 0 differences |
| (a) lazy = immediate, random | same program: 10 000 000 positions over all slices of the 2–10 (8 398 390 of stored materials in both orientations and sides to move, captures included; 500 586 with one side without pieces; 600 789 not covered; 500 235 invalid); answers: WIN 3 652 761, LOSS 2 751 597, DRAW 1 635 381, NOT_COVERED 600 789, **NOT_STORED 859 237**, invalid 500 235 | 0 differences; also the coverage of every material (8 192 pairs), `FastReader` on both (2 000 000), after `load_all` |
| (a) synthetic | `unit` (`loading on first use`): the synthetic folder of `egdb_raw` with `UNKNOWN`, `.` lines and a non-stored colour; ~20 000 positions of every material up to 8 pieces, coverage, `verify_*`, `FastReader` | equal |
| (b) malformed files | `unit`: the existing negative tests unchanged (`Eager` mode), plus the same 6 cases and 3 new ones (truncated text, syntax error, empty file) with `OnFirstUse`: opening succeeds, first `lookup` and `coverage` of the file rejected with **the same message** as the `Eager` opening, again at every call, `load_all`/`verify_*` the same; the other files untouched; the rules on the set of files still at opening; a `.idx1` that changes size after opening rejected | everything passes |
| (c) concurrency | `unit`: 5 × 16 threads on the first use of the same files; 8 threads on a malformed file (all the same error); `egdb_lazy_tests`: 28 threads walking the same positions in the same order on a just-opened database, then all the same 100 000 | 0 differences |
| (d) manifest | `egdb_lazy_tests`, `egdb_tool manifesto` before/after/`--pigra` | `7a46c08f…949d946d` (2–8, 90 files) and `98caf23f…2a09c985` (2–10, 192 files) in all modes |
| (e) `egdb_tool verifica` | before / after / after `--pigra` on 2–8; before / after on 2–10 | identical output text (section 5.7) |
| CRC-32 | `unit`: every length 0–300 at every alignment 0–7, random content and initial CRC, in pieces; a million `a` (0xdc25bfbc, verified also with zlib); the 192 CRCs of the real files | equal |
| whole `egdb_raw` | `ctest` (units, vectors, fast paths, `verifica`, lazy) on the 2–8; `egdb_fast_tests` on the 2–10 (5 000 000 positions, checkpoints up to 10) | 9/9 (4 skipped: the Python prototype is not on the cluster; they pass locally also in `--pigra` mode), 0 differences |
| whole `egdb` | `ctest` on the 2–8 without and with `DAMA_EGDB_INDEX_IMAGE`; `egdb_db_tests_native full` on the 2–10 with the image built and then mapped (5 000 000 positions of 9–10 pieces, every entry point, two passes) | 8/8, 6/6, 0 differences |
| `egdb` image | `unit`: built, mapped, rebuilt if the magic is damaged, if it is truncated, if the descriptors point outside the files, if a `.idx1` is rewritten, if `max_pieces` changes; not written where it cannot be (status 3, equal answers); 8 threads together: a single construction; THP copy: equal answers | passes |
| whole `verify/` | `ctest` on the 2–8: checker (corpus, command line, `kingsrow2` adapter with the database), scan (`scan_tests`, `scan_cli_units`, `scan_tests_database`, `scan_engines_database` 202 s), `egdb_fast_paths_database` | 26/26 (1 skipped: stored reports not on the cluster) |
| checker before/after | `dama_verify cert` of the two certificates on the 2–10 with the previous binary and the new one | identical outputs except the `INFO verificatore` line (the digest of the binary) |
| solver | `selftest`; `classifica` of 5 positions before/after/with image; `risolvi` with and without `--indice-db` | identical (5.4) |

## 5. Numbers, before and after

Job **36624** (cpu04, load 1–5, before and after alternated in the same job,
previous binaries from job 36612), except where stated. Wall times; "anonymous" is the
memory that belongs only to the process (`Anonymous` of `smaps_rollup`),
"maxrss" that of `/usr/bin/time` (it includes the pages of the `.cpr1` read).

### 5.1 The steps of the `Eager` opening (warm)

| Step | Before | After |
|---|---:|---:|
| reading the `.idx1` | 0.89 s (stream) | 0.18 s (`read`) |
| CRC-32 | 1.12 s | 0.18 s |
| parsing | 1.94 s | 1.28 s |
| construction | 0.18 s | 0.18 s |

### 5.2 Opening, once

| Reader and mode | Time, warm | Time, cold | Anonymous after opening |
|---|---:|---:|---:|
| `egdb_raw` `Eager`, before | 3.9–4.7 s | 5.3 s | 296 MB |
| `egdb_raw` `Eager`, after | 1.86–1.90 s | 3.23 s | 224 MB |
| `egdb_raw` `OnFirstUse` | **1–4 ms** | 4 ms | **0.3 MB** |
| `egdb`, before | 3.9–4.6 s | 4.6 s | 708 MB |
| `egdb`, after, without image | 2.17–2.21 s | 3.08 s | 694 MB |
| `egdb`, after, builds the image | | 3.57 s | 694 MB (writes 536 MB) |
| `egdb`, after, mapped image | **3–6 ms** | 6 ms | **0.6 MB** (shared tables) |
| `egdb`, image + private THP copy | 0.23 s | | 515 MB |

On first use (`OnFirstUse`) one pays for reading the files touched. 1000 random
lookups on k slices chosen at random:

| k slices | 9–10 pieces: lookup time | anonymous | 
|---:|---:|---:|
| 1 | 0.04 s | 7 MB |
| 3 | 0.35–0.57 s | 63–75 MB |
| 10 | 0.41 s | 71 MB |
| 30 | 0.98 s | 113 MB |
| 51 (all the 9 and 10 piece slices) | 1.80 s | 196 MB |
| 8 slices of 2–8 pieces | 0.026 s | 3 MB |

The 9 and 10 piece files have very different sizes (a 10-piece slice
can have tens of MB of index): the cost depends on which slices are touched,
not on how many.

### 5.3 (i) The checker, `dama_verify cert`

Two `NON_PERDE` ("does not lose") certificates produced by the solver on the 2–10 database (job
36612): "small" 475 bytes, 3 records (p076); "large" 1 725 456 bytes, 36 037
records (p026, mobility initialisation). Same verdict and same lines
before and after (job 36616: `VALIDO`, `PREMESSA COERENZA kingsrow2 98caf23f…` (coherence premise)).

| | Before | After |
|---|---:|---:|
| small, warm | 3.96 s, 3.25 s CPU, maxrss 393 MB | **0.02 s**, 0.01 s CPU, maxrss **5.4 MB** |
| large, warm | 4.14 s, 4.1 s CPU, maxrss 394 MB | **0.33 s**, 0.33 s CPU, maxrss **114 MB** |
| small / large, cold (`.idx1` out of cache) | 5.2 s / — | 0.02 s / 0.48 s |
| 28 verifications together, small | 4.81 s the group, 4.74 s and 394 MB each (job 36612) | **0.042 s** the group, 0.019 s and 5.4 MB each |
| 28 verifications together, large | | **0.43 s** the group, 0.40 s and 111 MB each |

The large certificate touches many 9–10 piece slices: of its 0.33 s about
0.1–0.2 s are the actual check (PROFILO_CATENA 2: ~0.12 s per MB) and the rest the
reading of the files it uses. In the mini-pilot of PROFILO_CATENA the verifications were
67% of the total CPU and 98% of their CPU was the opening: now that part
is milliseconds for small certificates (the median was 5 KB).

### 5.4 (ii) and (iii) The solver: starting a job and classification

`risolvi` with one expansion and a 64 MiB table (all the time is start-up);
`classifica` of one position.

| | Before | After, without options | After, `--indice-db` (existing image) |
|---|---:|---:|---:|
| `risolvi`, 1 expansion | 3.93 s, maxrss 830 MB, `database_indice_byte` 745 MB | 2.22 s, 792 MB, 772 MB | **0.02 s**, maxrss **6–7 MB**, `database_indice_byte` **1.2 MB** |
| `classifica`, 1 position | 3.92 s, 830 MB | 2.22 s, 792 MB | **0.01 s**, 4.5 MB |
| 28 `risolvi` together | 4.87 s the group, 2.38 s and 415 MB each | | **0.055 s** the group, 0.011 s and 3.3 MB each |
| 28 `egdb` openings together, image to be built | | | 2.64 s the group: one builds it, 27 wait and map it (25 MB anonymous on average) |

Certificates, `esito.txt`, `figli.txt` and certificates of the children **byte-for-byte
equal** with and without `--indice-db` (image just built and mapped image),
on the same binary (job 36624; the comparison with the previous binary differs
only in the `generatore` line, the digest of the binary).

### 5.5 (iv) A long worker

2 000 000 random lookups over all slices from 2 to 10 pieces, one process:

| | Opening | Lookups (first pass) | Second pass | Anonymous at the end |
|---|---:|---:|---:|---:|
| `egdb_raw` `Eager`, before | 3.99 s | 2.98 s | 2.33 s | 296 MB |
| `egdb_raw` `OnFirstUse` | 0.004 s | 4.87 s (includes reading all the files) | 2.37 s | 247 MB |
| `egdb`, before | 3.94 s | 2.27 s | 0.57 s | 1 159 MB |
| `egdb`, image | 0.005 s | 5.12 s (*) | 0.68 s | 481 MB |

(*) The pages of the image had just been evicted from the cache by the
"cold" measurement: 86 907 major page faults, that is 340 MB reread from the local disk. In
normal use the image stays in the cache, shared by all processes of the node.
The anonymous memory of `egdb` is mostly the checkpoint lines (64 bytes per
block touched, huge pages): they stay private as before. With 28 workers
the index (536 MB) is one per node instead of 28.

### 5.6 Lookup speed

`egdb_tool velocita` (`egdb_raw`, one thread, 10^6 random positions, warm,
two repetitions): 2–8 pieces 908 836 / 905 071 lookups/s before, 902 067 / 900 592
after `Eager`, 900 282 / 900 609 after `OnFirstUse`; 2–10 pieces 858 527 / 857 173
before, 856 801 / 854 803 after, 858 426 / 855 115 `OnFirstUse`. Equal within
1%: looking up a value is the same code; in place of a global
vector there is a pointer read with *acquire* (on x86 a normal load).

`egdb_bench_native` (`egdb`, job **36625**, cpu04 at load 0.1–1, three
alternated repetitions, CPU nanoseconds per lookup, medians):

| 9–10 pieces | Before | After, without image | Mapped image | Image + THP copy |
|---|---:|---:|---:|---:|
| random, single | 352–355 | 347–357 | 379–385 | 351–373 |
| random, batches of 16 | 123–125 | 123–126 | 131–132 | 123 |
| search, batch per node | 105–107 | 104–107 | 108–111 | 105–107 |
| search, single | 205–208 | 208–215 | 211–215 | 209–210 |

On the 2–8 no measurable difference in any variant (e.g. batch per node
98–107 ns everywhere). Without image the speed is the previous one; with
the image the 9–10 piece lookups cost 2 to 8% more (batch per node
+3.5%): the mapped tables are 4 KiB pages of a file, the private ones
huge pages (THP). These nodes do not allow huge pages for files or for
shared memory (kernel 6.8 without `CONFIG_READ_ONLY_THP_FOR_FS`,
`shmem_enabled` = `never`: `MADV_COLLAPSE` on the image answers `EINVAL`, job
36625). Whoever wants the previous speed with the instant opening can ask for
`Options::index_image_huge_copy` (private copy of the tables, 0.23 s and 515 MB):
it makes sense in the service, whose children share the copy.

### 5.7 `egdb_tool verifica`

On 2–10 pieces (job 36616): same output text before and after (192 equal CRCs,
3 346 compressed subslices and 56 single-valued, 6 701 431 043 441 positions,
126 138 249 158 bytes of code, final padding in 2 975 subslices, at most
7 711 positions, `VERIFICA OK`); time 621 s before, 403 s after (the CRC of the
`.cpr1` is the bulk of the work). On 2–8: same text before, after and with `--pigra`.

## 6. How to reproduce

From the root of the working copy, with Git Bash, one job at a time, label
`apri`, node with the complete database:

```sh
W="/c/Program Files/Git/usr/bin/bash.exe"
D="egdb_raw egdb core verify solver ref corpus scripts docs"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 90 100 egdb/cluster_jobs/apri_01_base.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 120 150 egdb/cluster_jobs/apri_02_test.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 120 150 egdb/cluster_jobs/apri_03_misure.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 60 120 egdb/cluster_jobs/apri_04_huge.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 90 150 egdb/cluster_jobs/apri_05_finale.sh $D
```

`apri_04_huge.sh` is the measurement of the speed with the image (5.6); it uses two
experimental options (`--senza-huge`, `--no-index-image-huge`) removed afterwards, because
`MADV_COLLAPSE` does not work on these nodes: to repeat it today it is enough to remove the
lines that use them. `apri_05_finale.sh` repeats the tests on the final tree.

- `apri_01_base.sh`: compiles the previous code (archive
  `egdb/cluster_jobs/apri_base.tar.gz`, that is `git archive` of commit `c2236c1`
  for `egdb_raw egdb core verify solver docs/REGOLE.md`) and measures the steps
  of the opening, the full openings, the long worker, 28 openings together, the
  checker on two certificates that it produces with the previous solver
  (`$BUILD/cert/piccolo.txt`, `grande.txt`), the solver start-up and the
  classification. It leaves the previous binaries in `$BUILD/bin/base-*`.
- `apri_02_test.sh`: compiles the new code and runs all the tests of
  section 4.
- `apri_03_misure.sh`: the measurements of section 5, before and after on the same
  node, alternated.

The measuring tool is `egdb_apertura` (`egdb/tool/egdb_apertura.cpp`, in the
`egdb` build):

```sh
egdb_apertura passi <cartella>                       # i passi di un'apertura Eager, uno per uno
egdb_apertura raw  <cartella> [--pigra] [--posizioni n] [--fette k] [--pezzi a-b] [--scarta-cache]
egdb_apertura egdb <cartella> [--indice FILE] [--flat p] [--posizioni n] [--fette k] [--pezzi a-b]
```

Every phase prints wall, user and system time, page faults, and the memory of the
process at the end of the phase (`/proc/self/smaps_rollup`: RSS, PSS, private,
anonymous; "private" also counts the file pages mapped only by this
process, "anonymous" is the memory that belongs only to it). Compiled with
`-DAPRI_BASE` it links to the previous libraries (`apri_03_misure.sh` does this).

Locally (WSL) the tests without database are run:

```sh
cmake -S egdb_raw -B ~/dama-build/apri-raw -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/apri-raw && (cd ~/dama-build/apri-raw && ctest)
cmake -S egdb -B ~/dama-build/apri-egdb -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/apri-egdb --target egdb_unit_tests egdb_raw_synthetic_writer
~/dama-build/apri-egdb/egdb_raw_synthetic_writer --write-synthetic /tmp/syn && ~/dama-build/apri-egdb/egdb_unit_tests --synthetic /tmp/syn
```

## 7. Limits and open problems

- **First use still costs** as much as parsing the files used: from 0.04 s for
  one slice to 1.8 s for all the 9–10 piece ones (5.2). The large certificate
  pays about 0.2 s of it. A faster parsing would be possible (the parser
  checks character by character with bounds at every step), but it would be "clever"
  trusted code; not done.
- **The checker in service mode** (PROFILO_CATENA 9.1) is no longer needed
  for the cost of opening; what remains is the process start-up (~10 ms) and reading
  the files used at every call.
- **Image and speed** (5.6): +2–8% CPU per lookup on the 9–10 piece slices
  with the mapped image, for the lack of shared huge pages on
  these nodes. For the solver service the image with the THP copy
  (`index_image_huge_copy`) is probably preferable: the solver today exposes only
  `--indice-db`; adding the copy for `servizio` is one line in
  `instance_dama.cpp` and one option, to be decided with whoever works on the solver.
- **The image is rebuilt per job**: it lives on `$SCRATCH`, which the job
  deletes (4 s once per job per node). On `/work` (536 MB) it would cost
  quota; on a copy of the database on another node the `stat` identity is different
  and the image would be rebuilt, as it must.
- **`database_indice_byte`** without image is 772 MB instead of 745 MB (different memory
  peak during opening, same data); with the image 1.2 MB.
- **The scan** now opens the reference reader in `OnFirstUse` mode (the
  same `open_kingsrow2` as the checker) and the fast reader `Eager`: with a
  malformed database the rejection is at opening as before, but the message no longer
  has the prefix "--db kingsrow2: database non apribile:" (3, point 9).
- **Double error**: with an unreadable `.cpr1` and a malformed `.idx1` in a
  preceding file, the `Eager` opening now reports the I/O error instead of
  the format error (3, point 3).
- **`egdb` has no lazy mode**: with the image it is not needed; without it, the opening
  of `egdb` costs 2.2 s and 694 MB, like the previous one minus the useless slowness.
- **The state of the solver**: the measured solver binary also contains
  the in-progress changes of other agents in `solver/src/`; the equivalence
  tests (5.4) compare the same binary with and without image.
