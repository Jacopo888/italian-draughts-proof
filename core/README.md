# core/ — fast move generator for Italian draughts

C++20 library and the `dama_core` executable. It is written only from `docs/REGOLE.md` (rules) and `docs/INTERFACCIA_CLI.md` (CLI, FEN). No external dependencies.

## Files

| File | What it holds |
|---|---|
| `include/dama/core.hpp` | Public API. This is the only header a user needs. |
| `src/geometry.hpp` | Internal board geometry: neighbour and jump tables, bitboard shifts. |
| `src/movegen.cpp` | Successor generation, `color_swap` (T), perft. |
| `src/fen.cpp` | FEN parsing and printing. |
| `src/selftest.cpp` | All internal tests. It includes a slow coordinate-based reference generator, used only by the tests. |
| `src/main.cpp` | CLI with the subcommands `succ`, `perft`, `batch`, `selftest`, plus `bench`. |
| `tests/perft_check.cpp` | Checks the values in `PERFT.txt`. |
| `tests/benchmark.cpp`, `tests/measure.py` | Fixed-corpus TSV benchmark and alternating old/new measurements. |
| `tests/differential.cpp`, `tests/baseline_bridge.cpp` | Exact old/new successor-set comparison against frozen sources. |
| `tests/cli_test.cmake` | CLI tests: output format, exit codes, `batch`. |
| `PERFT.txt` | Reference perft counts, one `<canonical fen> <depth> <count>` per line. |

## Bit mapping

Square `n` (FID numbering, 1–32) is **bit `n-1`**. Rows are counted from Black's side: row `r = (n-1)/4`, column `c = 2*((n-1)%4) + r%2`, seen from White.

```
         c=0  c=1  c=2  c=3  c=4  c=5  c=6  c=7
  r=0     0    .    1    .    2    .    3    .     squares 1-4  (White promotes here)
  r=1     .    4    .    5    .    6    .    7
  r=2     8    .    9    .   10    .   11    .
  r=3     .   12    .   13    .   14    .   15
  r=4    16    .   17    .   18    .   19    .
  r=5     .   20    .   21    .   22    .   23
  r=6    24    .   25    .   26    .   27    .
  r=7     .   28    .   29    .   30    .   31     squares 29-32 (Black promotes here)
```

One step in each direction, as a bit-index offset:

| Direction | Even rows (0, 2, 4, 6) | Odd rows |
|---|---|---|
| up-left (SS) | −5, except column 0 | −4 |
| up-right (SD) | −4 | −3, except column 7 |
| down-left (GS) | +3, except column 0 | +4 |
| down-right (GD) | +4 | +5, except column 7 |

The 180° rotation maps square `n` to `33-n`. On the masks this is bit `i` to bit `31-i`, which is a plain 32-bit bit reversal.

## Public API (`dama/core.hpp`, namespace `dama`)

```cpp
struct Position { Bitboard white, black, kings; uint32_t side; };  // side: WHITE=0, BLACK=1
struct SuccessorList { Position pos[MAX_SUCCESSORS]; int size; };   // fixed capacity of 256, never allocates

Position      initial_position();
bool          is_valid(const Position&);
int           generate_successors(const Position&, SuccessorList&);  // distinct legal successors
int           count_successors(const Position&);                     // same count, faster
bool          has_capture(const Position&);
bool          has_legal_move(const Position&);                         // existence only, no capture DFS
bool          has_capture_either_side(const Position&);                // ignores side to move
Position      color_swap(const Position&);                           // T
std::uint64_t perft(const Position&, int depth);
bool          parse_fen(std::string_view, Position&, std::string* error = nullptr);
std::string   to_fen(const Position&);                               // canonical form
```

- `white` and `black` hold **all** the pieces of each colour. `kings` holds the kings of both colours. There is no other state.
- `generate_successors` returns each legal successor position once. A move is identified by the position it produces (REGOLE 5.5), and the order of the list is unspecified.
- With at most 12 pieces per side the list can never fill up. If an unusual FEN position ever produced more than 256 successors, the function throws `std::length_error`. It never truncates the list silently.
- The library allocates nothing on the heap while generating moves.
- Prefer `has_legal_move(p)` to `count_successors(p) != 0` for terminal detection.
- `has_capture_either_side(p)` checks the quiet-position condition for database lookup without constructing a second position.

### How generation works

1. **Is a capture available?** Masked shifts by 7 or 9 bits identify possible landings and one-step shifts check opposing pieces. A man may only jump an opposing man; a king may jump any opposing piece.
2. **No capture: quiet moves.** Directions and side are specialized at compile time. A table supplies the origin/destination XOR mask. A man that reaches the far row is promoted. `count_successors` counts forward moves of all pieces and backward moves of kings, using popcount.
3. **Capture: search.** A depth-first search runs from each piece that can capture.
   - The origin square counts as empty once the piece has left it (REGOLE 4.2, E13 and E14).
   - Captured pieces stay on the board until the move ends. They block landing squares and cannot be jumped a second time (REGOLE 4.3).
   - A man that reaches the far row stops there (REGOLE 4.4).
   - Each complete sequence gets the key `K = (N, Q, D, V)`, packed into a single 64-bit integer: `N<<45 | Q<<44 | D<<38 | V`, where V is left-aligned with v1 at bit 31. For equal N, comparing these integers gives exactly the lexicographic order of REGOLE 5.2.
   - Only the sequences with the maximum key are kept. Their resulting positions are de-duplicated. Priorities are applied to sequences before positions are merged (REGOLE 5.5).
   - Men and kings have specialized DFS routines. With BMI2, two PEXT instructions encode a king's available jumps. Other targets use unrolled tests of precomputed masks. Recursive inlining is bounded to keep the instruction working set small.

## Build, test, run (inside WSL)

```bash
P="<home>/dama-sol-core"
cmake -S "$P/core" -B ~/dama-build/sol-core -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/sol-core -j2
ctest --test-dir ~/dama-build/sol-core --output-on-failure

~/dama-build/sol-core/dama_core succ  "W:W10:B6,7"           # -> B:WK3:B7
~/dama-build/sol-core/dama_core perft "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12" 9
~/dama-build/sol-core/dama_core batch < commands.txt
~/dama-build/sol-core/dama_core selftest
~/dama-build/sol-core/dama_core bench <fen> <depth>          # perft, with timing on stderr
~/dama-build/sol-core/core_bench --repeats 5 --rounds 2048   # TSV, wall and CPU time
```

- `-DDAMA_NATIVE=ON` adds `-march=native`; the binary may not run on other machines. BMI2 targets use PEXT unless `-DDAMA_PEXT=OFF` is set. Direct compilations can disable it with `-DDAMA_NO_PEXT=1`.
- Optional `-DDAMA_LTO=ON` and GCC `-DDAMA_PGO=GENERATE` / `USE` support whole-program and profile-guided optimization. Profile training and use must share a build directory. See [the measurement report](../docs/OTTIMIZZAZIONE_CORE.md) for complete commands, results, and limitations.
- The code compiles warning-free with `-Wall -Wextra` under g++ 15.2 and clang 21.1.8. g++ 13.3 is not installed in this WSL, so that build is untested, but the code uses only C++20 features that g++ 13 supports.
- `succ` and `perft` exit with 0 on success, 2 on invalid input, and 3 on an internal error (the capacity overflow above).

### FEN input details

The reader follows INTERFACCIA_CLI.md section 1 exactly (the same grammar is used by `verify` and `ref`, and `scripts/confronta.py` checks all three against a table of odd inputs):

```
ws* ( F | [FEN "F"] ) ws*        F = fen, optionally followed by one '.'
fen  = ('W'|'B') ':W' list ':B' list
list = empty | item (',' item)*        item = ['K'] number, number 1..32, no leading zero
```

- Whitespace (space, tab, CR, LF) is accepted only around the whole string. Any space inside the FEN is rejected, and so is any space inside the wrapper other than the single one after `FEN`.
- The letters `W`, `B` and `K` must be upper case; the white list comes first.
- Leading zeros (`05`), repeated squares and men on their promotion row are rejected.
- The final dot of Gilbert's files goes inside the wrapper (`[FEN "B:WK32:BK1."]`); `[FEN "..."].` is rejected.

The `perft` depth is decimal digits only, with a value from 0 to 1000 (`03` reads as 3).

### `batch` details

- On a `perft` line, the depth is the last whitespace-separated token, so a FEN written with the `[FEN "..."]` wrapper (which contains a space) still works.
- An empty line gets the answer `ERRORE empty line`.
- Standard output is flushed after every `.`, so a caller can keep one `batch` process open and wait for each answer.

## Tests

`ctest` runs the three original tests and, when `DAMA_BASE_SOURCE` is set, a differential smoke test. `dama_core selftest` runs the internal suite.

1. **`selftest`**:
   - **Geometry.** Neighbour and jump tables and bitboard shifts are compared with the table in REGOLE 2.3. T is checked to map square n to 33−n.
   - **Worked examples.** E1–E16 (including E11a/b and E15a/b) are compared with their **complete** legal-move lists. A small helper used only by the tests converts the FID notation, e.g. `27x20x11x18x27`, into the resulting position. The resulting FENs stated in E12, E13 and E14 are checked too. Each example is also checked in its colour-swapped form.
   - **FEN.** Canonical output, the accepted input forms, and 52 invalid strings that must be rejected.
   - **About 8,000 pseudo-random positions** (fixed seed). These are random placements, including king-heavy and crowded boards, plus every position from 60 random games. For each position the tests check that:
     - the fast generator matches the slow reference generator, which applies REGOLE 5.2 literally on (row, column) coordinates;
     - there are no duplicate successors;
     - `count_successors` agrees with the length of the list;
     - `has_capture` agrees with the reference;
     - `has_legal_move` and `has_capture_either_side` agree with the reference;
     - `succ(T(p)) == T(succ(p))` as sets, and `T(T(p)) == p`;
     - the FEN round-trips.
   - **perft symmetry.** `perft(p, d) == perft(T(p), d)` on 5 positions, depths 1–5.
2. **`perft_regression`**: every line of `PERFT.txt` with a count of at most 2·10⁷.
3. **`cli`**: `succ`/`perft` output and exit codes, and a `batch` session that includes invalid lines.

The tests do catch rule bugs. Each of the following was injected on purpose, and each made `selftest` fail:

- keeping the origin square occupied during a capture;
- dropping V from the key;
- ignoring captured kings.

## perft and original speed

The initial position, White to move (`PERFT.txt` holds these values and depths 1–6 for every example):

| depth | count |
|---|---|
| 1 | 7 |
| 2 | 49 |
| 3 | 302 |
| 4 | 1,469 |
| 5 | 7,361 |
| 6 | 36,473 |
| 7 | 177,532 |
| 8 | 828,783 |
| 9 | 3,860,875 |
| 10 | 17,761,384 |
| 11 | 81,647,058 |
| 12 | 367,911,475 |

Speed was measured on a single thread on an Intel i5-8350U laptop, under WSL2, using the portable build (no `-march=native`). The last ply is bulk-counted with `count_successors`.

- Depth 11 takes 2.5 s and depth 12 takes 11.4 s: about **32–38 million leaf nodes per second**.
- That is about 9 million full successor generations per second at interior nodes.

These are the original measurements. Current old/new comparisons, fixed corpora,
portable/native builds, PEXT, LTO, and PGO are in
[`docs/OTTIMIZZAZIONE_CORE.md`](../docs/OTTIMIZZAZIONE_CORE.md).
