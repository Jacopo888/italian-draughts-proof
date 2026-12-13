# Results of the differential comparison (2026-11-12)

Tool: `scripts/confronta.py`. Three long-running `batch` processes per worker, outputs compared byte by byte. Machine: i5-8350U laptop, WSL2, 8 workers. Executables built in Release by `scripts/test_all.sh`, after the FEN reading was aligned with `docs/MOVE_GENERATOR_CLI.md`.

**Outcome: no disagreement on the rules.** 2,000,000 positions `core` against `verify` and 100,000 positions with all three implementations, all with identical `succ`; no difference in `perft`. The input conformity table (112 `batch` lines and 16 command-line cases per implementation) is passed by all three.

## Campaigns

| Campaign | Command | Seed | Positions per generator | Total | Time |
|---|---|---|---|---|---|
| A: core, verify | `confronta.py --seed campagna-cv-2026-11-12 --n 500000 --impls core,verify --jobs 8 --no-conformity` | `campagna-cv-2026-11-12` | uniform, playout, capture, stress: 500,000 each | 2,000,000 | 267 s |
| B: core, verify, ref | `confronta.py --seed campagna-tutti-2026-11-12 --n 25000 --impls core,verify,ref --jobs 8` | `campagna-tutti-2026-11-12` | 25,000 each | 100,000 | 28 s |

The campaigns are reproduced with the same seed and the same `--jobs`. Default perft parameters: `--perft-frac 0.05` (perft 1, 2, 3 compared on about 5% of the positions, among all the implementations included), `--deep-frac 0.2` (of these, about one in five also at depth 4–6, only `core` against `verify`, with the depth chosen so that the tree stays below about 2·10⁶ leaves).

## Coverage (counted on the agreeing outputs)

|  | A: core-verify | B: three implementations |
|---|---:|---:|
| positions tested | 2,000,000 | 100,000 |
| no kings | 383,954 | 21,976 |
| kings only | 200,170 | 8,270 |
| no legal move | 39,967 | 1,945 |
| quiet moves only | 606,997 | 29,528 |
| capture compulsory | 1,353,036 | 68,527 |
| capture with 2+ legal successors | 296,025 | 14,988 |
| capture of 2+ pieces | 865,373 | 43,475 |
| capture of 3+ pieces | 576,749 | 28,806 |
| capture of 4+ pieces | 364,199 | 18,235 |
| capture of 5+ pieces | 224,082 | 11,146 |
| capture made by a king | 921,474 | 45,834 |
| capture made by a man | 431,562 | 22,693 |
| king capturing at least 1 king | 703,354 | 34,838 |
| king capturing at least 2 kings | 379,845 | 18,837 |
| mixed capture (kings and men) | 370,498 | 18,358 |
| capture by a king with N ≥ 2 and 2+ legal successors | 111,125 | 5,621 |
| capture ending on its starting square | 108,278 | 5,486 |
| man promoted at the end of a capture | 195,968 | 9,947 |
| man promoted by a quiet move | 111,909 | 5,273 |
| positions with perft 1..3 compared | 99,545 | 5,122 |
| positions with deep perft (4–6) compared | 19,892 | 1,029 |
| leaves counted in the deep perfts | 212,546,779 | 11,790,827 |
| largest number of pieces captured in one move | 9 | 9 |
| complete random games (playout) | 6,743 | 257 |

Breakdown by generator in campaign A (positions with a capture / with 3+ pieces captured / king capturing a king / capture returning to its origin):

| generator | capture | 3+ pieces | king takes king | loop |
|---|---:|---:|---:|---:|
| uniform | 265,881 | 11,167 | 141,764 | 561 |
| playout | 114,363 | 830 | 7,628 | 3 |
| capture | 472,792 | 295,227 | 278,275 | 46,924 |
| stress | 500,000 | 269,525 | 275,687 | 60,790 |

## Input conformity

The `CONFORMITY` table of `confronta.py` (112 `batch` lines) and `CLI_CASES` (16 exit-code cases per implementation) pass for all three. Where `MOVE_GENERATOR_CLI.md` is not literal, the three implementations adopt the same reading (marked "choice" in the table):

- the wrapper is exactly `[FEN "..."]`: one space after `FEN`, no space between the quotes and the FEN nor before `]`; the final full stop goes inside the quotes (`[FEN "..."].` is rejected);
- spaces allowed only around the whole string: space, tab, CR, LF; a `batch` line ending with CR is accepted;
- depth: digits only, value 0..1000, leading zeros allowed (`03` is 3); `1001` is rejected;
- in `batch` lines leading spaces are ignored, and command and arguments may be separated by several spaces or tabs.
