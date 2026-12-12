# egdb_raw — trusted raw reader of the Kingsrow Italian WLD database

`egdb_raw/` reads Ed Gilbert's Kingsrow Italian win/loss/draw endgame database,
version 2 (files `.cpr1` / `.idx1`, type 10 of `egdb64.dll`), on Linux. It is
part of the **trusted base** of the proof (DESIGN.md 2.4): the leaves of the
certificates are read through this code. It is written from
`docs/FORMATO_EGDB.md` (cited below as *F* + section) and proved equal to the
Python prototype `third_party/kingsrow_italian/analisi/kr_egdb_proto.py` by a
differential test.

C++20, no dependencies beyond the standard library and POSIX `mmap`, g++ 13
compatible, `-Wall -Wextra -Wpedantic` clean. **No move generation.**

## Trust boundary

**What the library guarantees**

- `lookup(position)` returns exactly what the stored data say for the side to
  move, following F8 step by step, including the early returns: a side with
  no pieces gives `LOSS` (if it is to move) or `WIN` without reading any file
  (F3.2).
- The material and side-to-move coverage (`coverage()`) is the one implied by
  the `.idx1` files that were opened: at most 5 pieces per side, the piece
  counts whose files are loaded, the side to move present in a `BASE` line
  after normalisation (F3.3, F6).
- Malformed input is refused, never interpreted: invalid positions
  (`std::invalid_argument`), malformed or truncated files, out-of-range
  numbers, streams that do not lie where the index says (`FormatError` at
  `open`, or with `Loading::OnFirstUse` at the first call that needs that
  file — see "Opening on first use"), codes that end before the requested
  index (`FormatError` at lookup). A lookup never reads outside the stream of
  its subslice.
- `verify_crc()` compares the CRC-32 of every loaded file with the table
  compiled from the DLL; `verify_decode()` decodes every stream completely
  (see "Verification").

**What it leaves to the caller**

- **Capture positions.** The database stores meaningless values ("whatever
  makes the compression work best") for positions where the side to move has
  a capture *or where the other side would have one if it were to move*. The
  library does not and cannot know: it contains no move generator. The caller
  must establish, with the trusted generator of `verify/`, that neither side
  has a capture before reading a value as a result (CERTIFICATI.md 3.1, 3.3
  steps 2–4; DESIGN.md 2.5). The adapter in `verify/` calls `lookup` only after
  those checks.
- **Which files these are.** `open()` checks structure only. That the files
  are the ones the DLL expects is established by `verify_crc()`, that they
  decode consistently by `verify_decode()` (both: `egdb_tool verifica <dir>`).
  The manifest (identity) is computed from names, sizes and the *expected*
  CRCs; a premise citing it is dischargeable only on a directory where
  `verifica` passed.
- **Meaning of the values.** `WIN`/`LOSS`/`DRAW` are Kingsrow's labels, not
  proved facts; the consistency scan of DESIGN.md 2.5 is what discharges them.

## API (`include/egdb_raw/egdb_raw.hpp`)

```cpp
namespace egdb_raw {
// square s = 1..32 (FID numbering), r = (s-1) div 4, c = (s-1) mod 4:
constexpr int square_to_bit(int s);   // 4r + (3 - c)   (F3.1, EGDB_NORMAL)
constexpr int bit_to_square(int b);
enum class Color { Black = 0, White = 1 };
struct Position { uint32_t black, white, kings; Color to_move; };
bool is_valid(const Position&, std::string* why = nullptr);
enum class Result { Win, Loss, Draw, Unknown, NotCovered, NotStored };
struct Material { int bm, bk, wm, wk; };    // black men, black kings, white men, white kings
enum class Coverage { Stored, NoPieces, NotCovered, NotStored };

class Database {
  enum class Loading { Eager, OnFirstUse };          // see "Opening on first use"
  static std::unique_ptr<Database> open(const std::string& dir, int max_pieces = 10,
                                        Loading = Loading::Eager);
  void load_all() const;                              // read every .idx1 not read yet
  Result lookup(const Position&) const;               // thread-safe
  Coverage coverage(const Material&, Color) const;
  int max_pieces_loaded() const;
  const Manifest& manifest() const;
  CrcReport verify_crc(progress = {}) const;
  DecodeReport verify_decode() const;
};
}
```

`include/egdb_raw/format.hpp` exposes each piece of the format (index
function, normalisation, `.idx1` parser, decoder, CRC-32, SHA-256) for tests
and review; `Database` is built only from them.

**Position convention.** Three masks in the square→bit layout above (the
`EGDB_NORMAL` layout of the DLL, which is also its internal order, F3.1/A3)
plus the side to move. Black men start on squares 1–12 (bits 0–11) and promote
on 29–32 (bits 28–31); White men promote on 1–4 (bits 0–3). `Color::Black` is
the Black of the project FEN (`B:` = Black to move). Valid = colours disjoint,
kings within the pieces, no black man on 29–32, no white man on 1–4; nothing
else is checked.

**Results.**

| `Result` | meaning | DLL (`egdb.h`) |
|---|---|---|
| `Win`, `Loss`, `Draw` | stored value for the side to move | 1, 2, 3 |
| `Unknown` | stored value is "unknown" (real value 0 in the data, or a `.` line) | 0 |
| `NotCovered` | material outside the database (a side > 5 pieces, more pieces than loaded, no `BASE` line for either colour) | −2 `EGDB_SUBDB_UNAVAILABLE` |
| `NotStored` | the slice is stored, but not for this side to move (F6) | 0 (the DLL does not distinguish it from `Unknown`) |

Up to 8 pieces no `Unknown` and no `NotStored` occur in the real files (F0.1).

**Threads and memory.** Opened `Eager`, a `Database` is immutable after
`open()`; opened `OnFirstUse`, the only thing that changes afterwards is that
the parsed index or remembered failure of a file appears under a mutex. Ready
indices are published with release/acquire. There is no global mutable state
(the only statics are tables built once by thread-safe static initialisation)
and no cache: each lookup reads at most one 4096-byte block directly from the
shared read-only mapping. Every `.cpr1` is mapped with `mmap(PROT_READ,
MAP_SHARED)`, so all processes on a machine share the page cache. Memory owned
by the library: the parsed index of each file read (4 + 1 + 1 bytes per
4096-byte block plus ~80 bytes per subslice: about 7 MB for 2–8 pieces, 176 MB
for 2–10), bounded by the size of the `.idx1` files. The `.idx1` text of a file
is read whole (one `read()`) when the file is read, and released.

## Opening on first use (`Loading::OnFirstUse`)

With 2–10 pieces an `Eager` open reads and parses 528 MB of `.idx1` text
(96 files): about 4 s and 300 MB, more than a certificate check costs. With
`OnFirstUse` (`docs/APERTURA_DATABASE.md`):

- **`open()` still does**: the file-set rules of "Files and directory rules"
  (presence, all-or-nothing per level, no level without the previous one; the
  same errors), `stat` of every `.idx1`, open + `fstat` + `mmap` of every
  `.cpr1`, the manifest (names and sizes: the same text and SHA-256), the
  table that says which file holds each normalised slice (`slice_file_prefix`).
  No `.idx1` is read. Cost: about 1 ms.
- **Moved to the first use of a file** (the first `lookup` or `coverage` of a
  material stored in it, `load_all`, `verify_crc`, `verify_decode`, a
  `FastReader`): reading the `.idx1` (whole), its CRC-32, `parse_idx1`, the
  per-line and cross-line checks, the stream layout against the `.cpr1` size,
  and the checks "every slice has a colour, every stored colour a line for each
  subslice" for the slices of that file. They are the same functions with the
  same arguments as in an `Eager` open. Device, inode, size, mtime and ctime
  must match those recorded by `open()`, before and after the actual read
  (otherwise `FormatError`). These checks detect changes, not a snapshot of
  mutable files: the source files must remain immutable while in use.
  The directory is pinned by a descriptor: later `chdir()` or renaming that
  directory does not redirect deferred reads. Error paths keep the spelling
  supplied to `open()`.
- **Failure**: a malformed file makes that call throw — the exception an
  `Eager` open would have thrown, with the same message — and every later call
  that needs the file throws again (nothing is published until a file passed
  every check, and the original exception is remembered). It is never
  interpreted. Calls that need only other files are unaffected. `load_all()`
  throws what `open(..., Eager)` would have thrown on the unread, unchanged
  files. Independent malformed files can produce different first errors
  when requested separately; reopen the Database to retry a failed file.
- **Why no answer can change**: an answer depends only on the parsed index of
  the file of its slice, which is built by the same code from the same text in
  both modes; the coverage limits (levels loaded, ≤ 5 per side) are decided in
  `open()` in both modes; the early answers read no file in either mode.
- **What is not checked at `open()` any more** is therefore exactly the
  content of the `.idx1` files not yet used. A certificate premise that cites
  the manifest is still dischargeable only where `egdb_tool verifica` (Eager,
  every file) passed — unchanged.

`Eager` stays the default: `egdb_tool verifica`, the consistency scan and every
existing caller behave as before. The checker (`dama_verify cert`) opens
`OnFirstUse` (one line in `verify/src/cert_kingsrow2.cpp`).

Fork from a single-threaded process with no library call in progress is
supported. A child of a multithreaded fork must exec before using the library;
an inherited mutex or C++ runtime lock may otherwise remain locked.
See `docs/REVISIONE_APERTURA_DATABASE.md` for the precise equivalence limits.

## Manifest (identity)

```
egdb_raw-manifest 1
kind kingsrow2
files <count>
<name> <size in bytes> <expected CRC-32, 8 hex digits>      one line per loaded file,
...                                                         in the order of the DLL table
```

Lines end with LF. The identity is the SHA-256 of this text. For the real
2–8 piece files (90 files, 4 980 079 304 bytes):
`7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d`.

## Files and directory rules

- `db2` … `db7` (`.cpr1` and `.idx1`) are required (as in the DLL, F2.1).
- For N = 8, 9, 10 (N ≤ `max_pieces`): the files of N pieces (39, 30, 21
  slices) are **all present or all absent**, and N may be present only if N−1
  is. (The DLL accepts any subset; a partial copy is refused here.)
- Each `BASE` line must describe a normalised slice of the file it is in
  (F2.2: `db<N>` for N ≤ 7, `db<N>-<bm><bk><wm><wk>` otherwise).
- Every slice of a loaded level must have at least one colour; a stored
  (slice, colour) must have a line for each of its subslices. (The DLL would
  return `UNKNOWN` for a missing subslice line, F6; here `open()` fails.)

### `.idx1` syntax accepted (F5.1)

Exactly the syntax of the real files; everything else is a `FormatError`
naming file and line:

```
BASE<bm>,<bk>,<wm>,<wk>,<sub>,<b|w>:<first_block>/<startbyte>,<catalog>,<vmap><EOL>
<index>,<catalog>,<vmap><EOL>            zero or more continuation lines
BASE<bm>,<bk>,<wm>,<wk>,<sub>,<b|w>:<+|-|=|.><EOL>
```

`<EOL>` is CR LF or LF; numbers are decimal without sign or leading zeros
(the DLL's `%i` would read `010` as octal); no spaces, empty lines or comments.
Checked per line: 0–5 of each piece type with 1–5 per side; slice and colour
in normalised form (F3.3; e.g. a symmetric slice only with `b`); `sub` <
number of subslices (F4.4); `startbyte` < 4096; `catalog` < 30; `vmap` a
permutation (F5.5); block indices strictly increasing and below the subslice
size.

Checked across lines at `open()`: no duplicate (slice, colour, subslice); the
streams of a file are contiguous in the order of their lines (F5.2): the first
starts at `0/0`, each next one starts in the last block of the previous one
(`startbyte` > 0) or at byte 0 of the following block, the last one ends in
the last block of the file, and no stream has blocks beyond the end of the
file.

## Verification

- `verify_crc()`: CRC-32 (IEEE, as zlib) of the mapped `.cpr1` bytes and of
  the `.idx1` text that `open()` parsed, against the 192-entry table of the DLL
  (F2.3, A10).
- `verify_decode()`: for every compressed subslice, every block is decoded
  with its catalog: an intermediate block must be used to its last byte and its
  run lengths must sum exactly to `indices[k+1] − indices[k]`; in the last
  block the codes are summed up to the first one that reaches the size of the
  subslice (that code may overshoot: end-of-slice padding, F0.1/F5.2), and the
  stream must end right after it — exactly where the next stream of the file
  (or the file) begins. So every byte of every `.cpr1` is accounted for.

Result on the real 2–8 piece files (`egdb_tool verifica`): 90/90 CRCs equal;
351 compressed and 56 single-valued subslices; 322 393 146 161 positions;
4 959 497 160 code bytes (= the total size of the 45 `.cpr1` files); padding
in 325 subslices, at most 7 668 positions — all as in F0.1.

## Tool

```
egdb_tool verifica <dir>        CRCs + full decode; exit 0 only if all pass
egdb_tool valore <dir> <fen>    raw value for the side to move
egdb_tool batch <dir>           FENs on stdin, one value per line (ERRORE <reason> for a bad FEN)
egdb_tool manifesto <dir>       manifest text and its SHA-256
egdb_tool velocita <dir> [n]    random lookups per second, single thread
egdb_tool --pigra <command> ... the same, opened Loading::OnFirstUse (same output;
                                `--pigra manifesto` costs milliseconds on 2-10)
```

FENs as in `docs/INTERFACCIA_CLI.md`. Values: `WIN LOSS DRAW UNKNOWN
NOT_COVERED NOT_STORED`. Exit codes: 0 success, 1 verification failed,
2 usage / invalid input / database not openable, 3 internal error.

## Building and testing

```sh
cmake -S egdb_raw -B ~/dama-build/egdb_raw -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/egdb_raw -j
cd ~/dama-build/egdb_raw && ctest                       # without the database
DAMA_EGDB_DIR=/path/to/db ctest                         # with it
```

Without `DAMA_EGDB_DIR` the database tests exit with 77 and CTest reports them
as **Skipped** (never as passed).

| test | needs db | content |
|---|---|---|
| `unit` | no | square→bit bijection; FEN parser; the 377 vectors' FENs give Gilbert's bitboards; Tunstall tables (run lists sum to `RUNLENGTH`, virtual values 0–2, 24 permutations); CRC table names = the file-name rule for 2–10 pieces; CRC-32 and SHA-256 published vectors; `bicoef`, slice sizes and subslice counts of all 210 slices (and F2.3 totals); index function a **bijection** on 15 whole slices (114 M positions, e.g. 2121, 3030, 0302); slice, file, subslice and index of all 377 vectors (including the 59 with 9–10 pieces) equal the columns of `vettori_italiani.tsv`; normalisation (involution, T-invariance, normal form) on 200 000 random positions; `.idx1` parser on valid and ~30 malformed inputs; decoder against streams made by an independent test encoder (several blocks, catalogs, vmaps, end padding); a synthetic `db2`…`db7` directory: every lookup right, early returns, coverage, `NotStored`, malformed directories refused at `open`, corruption found by `verify_decode` |
| `unit` (cont.) | no | CRC-32 (8 bytes at a time) equal to the byte-at-a-time definition on every length 0–300 at every alignment and in pieces, and on a million `a`; **loading on first use** on the synthetic directory: `OnFirstUse` = `Eager` for coverage of every material, ~20 000 positions of every material up to 8 pieces (and invalid ones), 5 × 16 threads racing on first use, `verify_decode`/`verify_crc` reports, `FastReader`; 9 malformed directories (truncated `.cpr1`, extra block, missing `BASE` lines, duplicate line, slice in the wrong file, first stream not at 0/0, truncated text, syntax error, empty file): `open` succeeds, the first lookup and coverage of the bad file throw the **same message** as the `Eager` open, again on every later call, also from 8 racing threads; other files unaffected; `load_all`/`verify_*` throw the same message; file-set errors still at `open`; a `.idx1` that changes size after `open` refused |
| `db_tool_verifica` | yes | `egdb_tool verifica`: CRCs + full decode |
| `db_lazy_vs_eager` | yes | `tests/lazy_tests.cpp`: `OnFirstUse` = `Eager` on the real files: same manifest (and the known SHA-256 of the 2–8 and 2–10 files), coverage of every material, every valid position up to `DAMA_EGDB_LAZY_EXH` pieces (default 4), `DAMA_EGDB_LAZY_N` random positions (default 10 000 000: stored materials, no pieces, not covered, invalid) with all threads racing on first use, `FastReader` over each, `load_all`, and (2–8) the same `verify_*` reports |
| `db_diff_prototype_pigra`, `diff_prototype_synthetic_pigra` | as above | the two differential tests with `egdb_tool --pigra` |
| `db_diff_prototype` | yes (+ python3, `third_party/…/analisi`) | `tests/diff_prototype.py`: `DAMA_EGDB_DIFF_N` (default 2 000 000) random positions over every material ≤ 8 pieces (both orientations of all 159 slices, both sides to move) plus ~8 % outside coverage (no pieces, > 5 per side, 9–10 pieces); `egdb_tool batch` against the prototype's `Database.lookup`; zero mismatches required |

| `diff_prototype_synthetic` | no (python3 + prototype) | the same harness, 200 000 positions, on a synthetic `db2`…`db7` written by `egdb_unit_tests --write-synthetic`, which contains what the real 2–8 files never produce: `UNKNOWN` in the data and in `.` lines, and a colour not stored (`NOT_STORED`) |

The differential harness replaces only the prototype's block reader
(`_read_block`, open/seek/read → `mmap` slice of the same 4096 bytes); parser,
normalisation, index and decoding are the prototype's own code. Prototype
codes map as: −2 → `NOT_COVERED`; 1/2/3 → `WIN/LOSS/DRAW`; 0 → `NOT_STORED`
when the normalised (slice, colour) has no `BASE` line, else `UNKNOWN`.

## Embedded tables

`src/generated/` is produced by `python3 -I egdb_raw/tools/gen_tables.py`
(standard library only) from `third_party/kingsrow_italian/analisi/`:
`kr_tun_tables.py` (Tunstall catalog: 30 × 256 run lengths and run-list
offsets, 5 041 bytes of run lists; F5.4) and `crc_italian_wld_tun.txt` (CRC
table of type 10, cross-checked against the raw dump `crc_tables.txt` at
`0x18006a900`). Both were extracted by static reading of `egdb64.dll`
(Kingsrow Italian 1.19e). The generator parses the Python file as data
(`ast.literal_eval`), never executes it, re-checks the run lists, and records
the SHA-256 of each input in the output. It also writes
`tests/data/vectors.tsv` (the 377 vectors of `egdb_example.cpp` with
Gilbert's bitboards and the prototype's slice/file/subslice/index columns) and
`tests/data/slices.tsv`.

## Review guide: FORMATO_EGDB.md → code

| F | What | Where |
|---|---|---|
| 2.1 | file names; `db2`–`db7` required; one file per slice from 8 pieces | `format::slice_file_prefix`, `file_prefixes`, `normalized_slices` (index.cpp); `Database::Impl::load` (database.cpp) |
| 2.2 | slice → file through the `BASE` lines | `Impl::read_index` (slice must belong to the file), `Impl::keys` (file and slot of each slice, fixed by `load`), `Index::slots` |
| — | when a file is read (Eager / OnFirstUse) | `Impl::load_files` (read, check, then publish), `Impl::index` (published, or read now), `Impl::where`, `read_whole` |
| 2.3, A10 | CRC table, CRC-32 | `generated/crc_table.cpp`, `format::expected_crc`, `crc32` (decode.cpp), `Database::verify_crc` |
| 3.1 | square → bit, `bm = black & ~king`, … | `square_to_bit` (egdb_raw.hpp), `format::split`, `is_valid` (index.cpp) |
| 3.2 | early returns, > 5 per side, too many pieces | `Impl::lookup`, `Impl::coverage` |
| 3.3 | `needs_reversal`, `rev32`, colour swap | `format::needs_reversal`, `rev32`, `normalize`, `normalized_material` |
| 4.1 | `bicoef`, `man_index_base` | `Tables` in index.cpp, `format::bicoef`, `man_index_base` |
| 4.2 | `rank_fwd`, `rank_off`, `rank_rev` | same names in index.cpp |
| 4.3 | slice index and size | `format::slice_index`, `slice_size` |
| 4.4 | subslices of 2^31 | `format::num_subslices`; `index64 / 2^31`, `% 2^31` in `Impl::lookup` |
| 5.1 | `.idx1` parser | `format::parse_idx1` (idx1.cpp) |
| 5.2 | blocks of 4096, layout of streams, end padding | `Impl::map_file` (mmap), `Impl::read_index` (bounds, contiguity), `Database::verify_decode` |
| 5.3 | block search, scan, run list | `Impl::lookup` (`upper_bound` = last `indices[k] <= index`), `format::decode_in_block`, `virtual_value_in_code` (decode.cpp) |
| 5.4 | Tunstall tables | `generated/tunstall_tables.cpp`, `format::run_length` |
| 5.5 | virtual → real values | `format::vmap_is_permutation`, `virtual_to_real` |
| 6 | colour not stored | `Impl::coverage` (`NotStored`); `Impl::check_slice` (every slice has a colour, every subslice a line) |
| 7 | cache, autoload | not implemented (not needed: F7 last line) |
| 8 | complete lookup | `Impl::lookup` |
| 10.2 | checks with the real files | `verify_crc`, `verify_decode`, `egdb_tool verifica`, `tests/` |

**Deliberate differences from the DLL** (all stricter, none changes a value
the DLL would return on valid files): invalid positions are refused; the
`.idx1` syntax is a strict subset of what `fscanf` accepts and `vmap` must be a
permutation; a missing subslice line, a slice in the wrong file, a duplicate
line, a partial set of 8/9/10-piece files are errors at `open` (with
`OnFirstUse`, those about the content of a `.idx1` at the first use of that file); streams must
be contiguous; a scan that would leave the block or the stream is an error
(the DLL returns 0 with "db block array index outside block bounds" only when
it leaves its 64-byte sub-block); `NotStored` is distinguished from
`Unknown`; the piece limit is the highest loaded level (the DLL uses the
`pieces` argument of `egdb_open`, which `egdb_identify` sets the same way).

## Measured speed

`egdb_tool velocita <dir> 1000000`: one million random valid positions,
uniform over the 159 normalised slices of 2–8 pieces, random side to move,
single thread, Release build (g++ 15.2 `-O3`), WSL 2 on the development PC
(8 cores, 7 GB RAM), files on the Windows drive (`/mnt/c`, 9P):

| pass | lookups/s |
|---|---|
| first (pages faulted in from `/mnt/c`) | 8 837 |
| second, warm page cache | **321 605** (3.1 µs per lookup) |

A warm lookup is dominated by the linear scan of up to 4096 code bytes from
the start of the block (F5.3; the DLL's 64-byte sub-indices are a speed-up
only and are not reproduced, to keep the reader small). Cold numbers on
`/mnt/c` measure the 9P file system, not the reader.

## Fast paths (`include/egdb_raw/fast.hpp`, additive)

`FastReader` answers exactly what `Database::lookup` answers, for the
consistency scan (`docs/SCANSIONE_VELOCE.md`). `Database` and `lookup()` are
unchanged and remain the reference; the new code is at the end of
`database.cpp` (and `rev32_fast`, `slice_index_fast` at the end of
`index.cpp`).

```cpp
FastReader fr(db, max_pieces, threads);  // checkpoints for the files of <= max_pieces pieces
Result fr.lookup(position);             // == db.lookup(position)
bool   fr.locate(position, locus, early); // normalised slice, colour, index (or the early answer)
fr.keep_flat(material, colour, threads); // all values of a stored (slice, colour), 2 bits each
fr.drop_flat(material, colour);
```

- **Checkpoints** (F5.3): for every block of a compressed stream, the number
  of positions covered by the codes before bytes 256, 512, …, 3840 (15 ×
  4 bytes per 4096-byte block). `lookup` picks the last checkpoint not beyond
  the index and calls the same `decode_in_block` from there; at most 256 bytes
  are scanned instead of ~2000 on average. Construction is one pass over the
  streams that repeats the span checks of `verify_decode` (refuses a corrupt
  stream).
- **Flat slices** (F5.2–5.5): every value of a (normalised slice, colour)
  decoded in order through the run lists, 2 bits per position.
- **Index**: the same decisions as `coverage()` + `normalize()` +
  `slice_index()`, with `rev32_fast` (swap network; linear like `rev32`, equal
  on the 32 single bits) and `slice_index_fast` (the same formulas without
  argument checks).

Tests: `unit` (`rev32_fast`, `slice_index_fast` on whole slices and 1 M
random positions up to 10 pieces; `FastReader` with and without flat slices
on the synthetic database, which has `UNKNOWN`, `.` lines and `NOT_STORED`;
a corrupted byte refused) and `db_fast_paths` (`tests/fast_tests.cpp`,
`DAMA_EGDB_DIR`: every valid position of 2–4 pieces, every index of every
flat slice reached, 5 000 000 random positions up to the largest level,
invalid positions refused, 8 threads; and the colour symmetry used by the
scan, `docs/SCANSIONE.md` 1.7: `lookup(T p) == lookup(p)` for the plain and the
checkpoint lookup on all those positions, T = 180° rotation (`rev32`, the same
rotation in this bit order) with colours and side to move exchanged).
Variables: `DAMA_EGDB_FAST_MAXP`, `DAMA_EGDB_FAST_FLAT`, `DAMA_EGDB_FAST_EXH`.

Why `lookup` is symmetric (read from `normalize`, FORMATO 3.3): for p and T p
exactly one of the two needs the reversal (`needs_reversal`: more white
pieces, or as many with more white kings, or a self-mirrored material with
White to move), and reversing that one gives the other; both read the same
(normalised slice, colour, index). The answers without data (a side without
pieces, coverage) are symmetric in the same way. Nothing was changed in
`egdb_raw/` for this: only the test was added.

Speed and memory are in `docs/SCANSIONE_VELOCE.md` (60 bytes per block of
checkpoints, 1.5 % of the compressed data).

## Not testable until the 9–10 piece files are available

Written for 9 and 10 pieces (file names, subslices up to 2 504 per level,
`NotStored`), but only the following is tested without the files: names
against the CRC table, sizes and subslice counts, and slice/file/subslice/index
of the 59 vectors with 9–10 pieces against the prototype. Still to run on the
real files: CRCs, the `.idx1` syntax and stream layout, the full decode, the 59
vector values, which slices store one colour only (F6, F11 point 1), and the
differential test on 9–10 pieces.
