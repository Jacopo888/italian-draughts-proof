> English translation of docs/INTERFACCIA_CLI.md as of commit c3577c1. The Italian original is the authoritative text.

# Command-line interface common to the move generators

The three independent implementations of the rules (`core/`, `verify/`, `ref/`) expose the same textual interface, so they can be compared with each other without sharing code. The normative rules are `docs/REGOLE.md`.

## 1. Position format

FEN in the CheckerBoard style (REGOLE.md 7.3), without square brackets or quotation marks:

```
<tratto>:W<pezzi bianchi>:B<pezzi neri>
```

- `<tratto>`: `W` (White to move) or `B` (Black to move).
- Each list: square numbers 1–32 separated by commas; `K` in front of the number indicates a king.
- A list can be empty: `W:W:B1`.

**On input** the following are accepted: pieces in any order within each list, a final full stop, the wrapper `[FEN "..."]`, whitespace around the whole string.

Everything else is **rejected**, identically in the three implementations:

- lowercase letters (`w`, `b`, `k`);
- the list of black pieces before that of the white pieces;
- whitespace inside the FEN (around `:` or `,`, inside a number, between `K` and the number);
- leading zeros (`05`);
- a repeated square, even in the same list.

`W:W:B` (both lists empty) is valid.

**On output** only the **canonical form** is used: no whitespace, no final full stop, no wrapper; in each list the pieces are in increasing order of square, men and kings mixed according to the square (example: `W:W7,K14,28:B1`).

A position is **invalid** if: a square is outside 1–32; two pieces are on the same square; a white man is on squares 1–4 or a black man on squares 29–32; the syntax is wrong. Nothing else is checked (for example the number of pieces).

## 2. Commands

Each implementation provides an executable with these subcommands.

| Command | Output |
|---|---|
| `succ <fen>` | The legal successor positions, one per line, in canonical form, **without duplicates**, sorted as byte strings in increasing order. No line if there are no moves. |
| `perft <fen> <profondità>` | A single integer: the number of paths of length exactly `profondità` (depth) in the graph in which the edges are the distinct successors of `succ`. Depth 0 gives 1. A position without moves at remaining depth > 0 contributes 0. |
| `batch` | Reads lines from standard input, each `succ <fen>` or `perft <fen> <profondità>`. For each line it writes the output of the command followed by a line containing only `.`. For an invalid line it writes `ERRORE <motivo>` followed by `.` and continues. |
| `selftest` | Runs the internal tests (at least all the examples E1–E16 of REGOLE.md). Exit code 0 if they all pass, 1 otherwise. |

Exit codes for `succ` and `perft`: 0 success; 2 invalid input or wrong use of the command, with a message on standard error; 3 internal error (for example a capacity exceeded: never truncate silently).

Details:

- The depth is written with decimal digits only, from 0 to 1000. Signs and other characters are invalid input. Counts beyond 2^64 − 1 are outside the contract.
- `batch` lines: the first word is the command. For `succ` the FEN is the rest of the line. For `perft` the depth is the last word and the FEN is what lies in between (the wrapper `[FEN "..."]` contains a space). An empty line gives `ERRORE <motivo>` followed by `.`.
- The text of the reason after `ERRORE` ("error") is free: in the comparisons between implementations only the prefix `ERRORE` counts.
- `batch` writes immediately after each `.` (no accumulation in memory) and exits with code 0.
- The wrapper is exactly `[FEN "..."]`; the final full stop, if present, is inside the quotation marks.
- Only space, tab, CR and LF count as surrounding whitespace. A `batch` line ending with CR is accepted; leading whitespace and multiple spaces between the arguments are ignored.
- A depth with leading zeros is accepted (`03` is 3).

The tool `scripts/confronta.py` contains the table of anomalous inputs with the expected outcome; the three implementations must respect it.

A move is identified by the position it produces (REGOLE.md 5.5): two legal capture sequences with the same result count once.

## 3. Where the executables are

| Implementation | Sources | How to invoke |
|---|---|---|
| `core` | `core/` (C++20, standalone CMake project) | `~/dama-build/core/dama_core` |
| `verify` | `verify/` (C++20, standalone CMake project) | `~/dama-build/verify/dama_verify` |
| `ref` | `ref/` (Python 3, standard library only) | `python3 ref/dama_ref.py` |

## 4. Compilation

- Compiling and testing are done inside WSL (`wsl -e bash -lc '...'`). The sources are in the project folder, visible in WSL under `<repo>/`. The path contains spaces: it must always be quoted.
- The build folder is **outside** the sources, in the WSL home: `~/dama-build/<modulo>`.
- `cmake -S "<progetto>/<modulo>" -B ~/dama-build/<modulo> -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build ~/dama-build/<modulo>`, then `ctest --test-dir ~/dama-build/<modulo>`.
- C++20 limited to what g++ 13.3 supports (the cluster has g++ 13.3, WSL has g++ 15). No external dependencies. `-Wall -Wextra` without warnings.
