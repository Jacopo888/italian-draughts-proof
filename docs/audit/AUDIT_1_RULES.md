# Audit 1 — the rules of the game and their implementation

Auditor 1 (slug `regole`), 2026-11-23. Scope: is the solved game Italian draughts as the FID defines it, and do the
generators (`ref/`, `core/`, `verify/`, and what the solver uses) play exactly the game of `docs/REGOLE.md`?

## 1. Verdict in five lines

1. **Nothing found that invalidates the claim.** No class A finding.
2. `docs/REGOLE.md` agrees with the FID *Regolamento Tecnico 2025*, chapter 1.1, article by article. The text it quotes matches the official text word for word.
   Under the project's "infinite game = draw" definition, a non-losing strategy also does not lose under the federal rules, so the "draw" claim carries over to FID play.
3. All generators agree with an independent generator I wrote from `REGOLE.md` alone, and with each other, on about **1.88 billion** positions with **0 disagreements**. They also agree on 58 hand-built cases.
   Independent perft to depth 13 reproduces the project's counts and the numbers attributed to Gilbert.
4. Most serious finding (B): the multi-king reading of rule R4 (example E8) is an interpretation that the official text does not settle. The evidence that Kingsrow uses the same reading has no recorded provenance. The cases where the two readings differ are rare but certainly occur in king-rich positions.
5. Not checked: the FID's own intent on R4 with two or more kings (no official commentary found), and Kingsrow's code (not available). I did not re-run anything on the 9–10-piece database.

## 2. Findings

### B1. R4 with two or more captured kings: an interpretation, and its outside confirmation is undocumented

- **What.** FID 1.1.6.9 reads: "A parità di numero e di valore di pezzi in presa, si deve mangiare dalla parte dove, confrontando le sequenze di presa, si presentano prima i pezzi di maggior valore."
  It does not define the comparison when each sequence takes two or more kings.
  `REGOLE.md` 5.2–5.3 and 9.1 choose a lexicographic comparison of the type string V, so KKp beats KpK. The alternative reading compares only the index of the first king and keeps both moves; pydraughts and the English-language sources use it.
  The choice is reasonable: the plural in the 2025 text supports it, and so does the Treccani 1931 passage that `REGOLE.md` cites. But it is a choice.
- **Outside evidence.** `docs/COHERENCE_SCAN_RESULTS.md` (line 122) and `docs/COHERENCE_SCAN.md` (line 425) call the question "closed (2026-11-13)" because "Gilbert's perft gives 1 move" on E8.
  Nothing in the repository or its history records how that answer was obtained: no program version, no log, no message. The same is true of Gilbert's perft numbers in `docs/PERFT_COMPARISON_GILBERT.md`, whose "Gilbert" row has no source.
  A web search found no public Italian perft table with those numbers.
- **How common.** My generator counts the capture positions where the two readings give different successor sets (counter `R4alt_differs` in `tools/audit/1/diff.cpp`).
  - King-rich random positions and walks from them: about 2 in 10,000 positions (78 out of 353,927).
  - Capture-lattice positions: 6 out of 393,276.
  - Random games from the initial position and dense men-heavy positions: 0 out of more than 1.6 million.
  - In the 1.88 billion cluster positions, R4 decided 920,617 times. That run predates the `R4alt_differs` counter, so it does not split those cases by reading.

  So the pattern is rare but certainly reached among billions of proof records with kings on both sides.
- **What it affects.**
  - **Game identity.** If the FID meant the first-king reading, the mover sometimes has one more legal capture. A certificate valid under one reading need not be valid under the other, in either direction: the extra move helps the side that plays it and hurts the side that must answer it.
  - **2–8-piece leaves.** Not affected. The coherence scan uses the project's own rules, and the scan reports zero discordances with the normative reading in the slices it ran.
  - **9–10-piece leaves.** This is exactly the dependency the declared premise covers, and it is not worse than stated.
- **What would settle it.**
  - The intent: a written ruling from the FID (Commissione tecnica) on E8.
  - The undocumented evidence: a reproducible record of the Kingsrow/Gilbert E8 answer and of the depth-12/13 perft numbers (program, version, command, output).

### C1. Provenance of the "Gilbert" perft numbers is not recorded

`docs/PERFT_COMPARISON_GILBERT.md` compares against 17,761,384 / 81,647,058 / 367,917,147 / 1,655,269,811 (depths 10–13) and attributes them to Gilbert, but gives no source.
`docs/worklog/EXISTING_CODE.md` says Gilbert's `Perft-Italian` source was not found.

The reasoning of the document is otherwise correct. I re-derived both conventions with my own generator:

| Depth | Positions (P) | Sequences (S) |
|---|---|---|
| 12 | 367,911,475 | 367,917,147 |
| 13 | 1,655,211,086 | 1,655,269,811 |

P equals the project's counts exactly, and S equals the numbers attributed to Gilbert exactly. Sequences with the same key that lead to the same position are the only difference (the loop of E13). Up to depth 11, P = S (section 3.4).
The comparison is therefore only as good as the unrecorded source. The same applies to the claims that it confirms Kingsrow's handling of the starting square (9.2), promotion during a capture (4.4), a man not capturing a king, and R2.

### C2. The cited regulation file has changed at the cited URL

`REGOLE.md` F1 describes a 34-page PDF dated 2025-02-28. The same URL now serves a 268-page PDF, "Regolamento Tecnico - Gennaio 2025 – V.1.0" (sha256 prefix `671e1f5483d99906`, downloaded 2026-11-23).
Chapter 1.1 is on the same pages 16–30, and every article that `REGOLE.md` quotes or cites is word-for-word identical. This changes nothing in substance, but the trusted base cites a document that is no longer the one served.
Settle it by archiving the 34-page file, or its hash, next to `REGOLE.md`.

### C3. Two minor points in `REGOLE.md`

- **9.2, the starting square is free during a capture.** This is declared as an interpretation; FID 1.1.6.4 and 1.1.5.12 do not say it explicitly. Physically it is the only sensible reading, since the piece has left.
  The perft evidence for it ("orig" differs from Gilbert at depth 12) inherits C1. It matters only for king loops (E13, E14), which occur in reachable play from ply 11 on: PERFT_COMPARISON_GILBERT lists 162 such positions at ply 11.
- **6.2, the draw rules.** These are described correctly, including 1.1.9.3 (repetition), 1.1.10 (40 king moves each, at least one king per side, reset on a man move or a capture) and 1.1.11.
  Section 4 below adds the argument the document leaves out: why ignoring them cannot overturn the claim.

No other divergence, ambiguity resolved without basis, or missing case was found.

## 3. What I checked and found sound

### 3.1 `docs/REGOLE.md` against the official text

I downloaded the FID *Regolamento Tecnico 2025* from the URL in `REGOLE.md` F1 and extracted chapter 1.1 with `pdftotext -raw`. Then I compared it with `REGOLE.md`, article by article:

| Rule | FID 2025 article | `REGOLE.md` | Result |
|---|---|---|---|
| Board 8×8, play on the 32 dark squares | 1.1.2.1, 1.1.2.2 | 2.1 | same |
| Lower-right square dark for each player | 1.1.2.3 | 2.1 | same |
| Numbering 1–32 from the top left, row by row | 1.1.2.4 | 2.1–2.3 | same (neighbour table re-derived from coordinates, see 3.2) |
| Parts of the board | 1.1.2.8 | 2.2 | same (Black's base 1–4, White's 29–32, edges, long diagonal, "parallele", corners) |
| Initial position: Black 1–12, White 21–32 | 1.1.2.6 | 2.4 | same |
| White moves first | 1.1.3.4 | 2.4 | same |
| Man: one step diagonally forward | 1.1.4.1 | 3 | same |
| King: one step in any diagonal direction, no long moves | 1.1.4.8 | 3 | same |
| Promotion on reaching the opponent's base | 1.1.4.2, 1.1.4.5, 1.1.4.7 | 3 | same |
| Capture: man forward only, man takes only men; king both ways, takes men and kings | 1.1.5.3 a–d | 4.1 | same |
| Short jumps, "first free square after the jump" | 1.1.5.6, 1.1.5.8 | 4.1 | same |
| Must continue a multiple capture | 1.1.5.7, 1.1.5.9; 1.1.8.1 point 10 | 4.2 | same |
| Pieces removed after the capture | 1.1.5.12 | 4.3 | same |
| No capturing or passing over own pieces | 1.1.6.2, 1.1.6.3 | 4.1 | same |
| Same opponent piece never twice; a free square may be crossed again | 1.1.6.4 | 4.2 | same |
| A man promoted during a capture stops there | 1.1.6.5 | 4.4 | same (the reading is forced: a man on the last row has no forward jumps) |
| Capture is compulsory | 1.1.6.1 | 5.2 | same |
| Priorities R1–R5 | 1.1.6.6–1.1.6.10 | 5.2 | same, except R4 with several kings (B1) |
| End of the game: no move when to move, or no pieces | 1.1.9.2 points 2 and 3 | 6.1 | same |
| Draw rules | 1.1.9.3, 1.1.10, 1.1.11 | 6.2 | same |

- The 4.3 parity argument is correct: every landing square has the parity of the starting row, every captured square the opposite parity. So removing pieces at once or at the end never changes the set of capture sequences, given the ban on jumping a piece twice.
- The R2/R3 order argument (5.4) is correct.
- "A man captures at most 3 pieces" (4.2) is correct.

### 3.2 The implementations: code reading

- **`verify/src/movegen.cpp`** is the checker's generator.
  - `PieceCaptureSearch` treats the starting square as free, keeps captured pieces on the board and marks them `taken_`, forbids a man from taking a king, and stops a man on its promotion row.
  - `beats` is R1–R4 literally, and `keep_legal` is a correct linear maximum.
  - `apply_capture` empties the starting square before placing the piece, so a loop that ends on the starting square (E13) works.
  - The mask fast paths `has_capture`, `quiet_moves` and `mirror` are also used by the scan and by the leaf predicate in `cert_dama.cpp`.
  - `decode_key` and `validate` reject men on their own promotion row.
- **`core/src/movegen_kernels.hpp`, `movegen.cpp`, `solver_impl.hpp`** are what the solver uses.
  - The packed key (N bits 45–50, Q bit 44, D bits 38–43, V left-aligned in bits 0–31) orders sequences exactly as K = (N, Q, D, V).
  - The king DFS and the BMI2 PEXT path have the same semantics: midpoint and landing bits are in the same direction order.
- **`ref/rules.py`** is a literal transcription of `REGOLE.md` 4–5.
- The checker uses only `dv::Generator::successors` and `complete_capture_sequences`, plus the mask functions in the scan. The solver uses `dama::generate_successors` and `generate_solver_successors`. Solver errors cannot create a false proof, because the checker regenerates every move; I compared the solver's generators anyway.

### 3.3 Differential testing

**My generator.** `tools/audit/1/indip.py` and `tools/audit/1/indip.c` were written from `REGOLE.md` alone, before I opened any generator of the project.

**Hand-built cases.** `tools/audit/1/test_esempi.py` checks indip against all of E1–E16 and against each case mirrored (colour swap plus 180° rotation): 0 failures.
`tools/audit/1/cases.fen` holds those 36 positions and 22 extra corner and edge cases. Every generator below agrees on them, and between them they use every priority level (R1 12 times, R2 2, R3 8, R4 4, with 2 cases where the two R4 readings differ).

**What `tools/audit/1/diff.cpp` compares on each position:**
1. indip;
2. `verify` `Generator::successors`;
3. `core` `generate_successors`;
4. `core` `generate_solver_successors` in three variants, checking set equality, `solver_key_less` order without duplicates, legacy and incremental hash, material, and the `FactsValid` / `NoLegalMove` / `CaptureToMove` / `CaptureOther` flags of every child;
5. `core` `count_successors`, `has_capture`, `has_capture_either_side`, `has_legal_move`, `color_swap`;
6. `verify` `has_capture` for both sides, `has_quiet_move`, `quiet_moves` and `mirror`;
7. the symmetry succ(mirror p) = mirror(succ p).

**Position families:**
- random material up to 12 per side;
- dense men-heavy positions;
- king-rich positions;
- exotic material up to 16 per side, to stress capacity and long sequences;
- random games from the initial position, up to 200 plies;
- capture lattices with an attacking king among alternating enemy pieces;
- 40-ply random walks from each of the above.

Both colours are to move, and core is built with and without PEXT. A third build has no `-march`, so it uses the non-BMI2 paths of `solver_impl.hpp`.

| Run | Positions | Disagreements |
|---|---|---|
| WSL, local runs (all builds and modes, solver checks included) | more than 4 million | 0 |
| Cluster job 37772 (28 cores, cpu02, BMI2; PEXT and no-PEXT; without the solver-generator check, which was added after submission) | 1,875,840,977 (22 of 26 processes finished; the 4 slowest, 2 dense and 2 walk, were stopped with the job, `qdel` after 22 minutes, and their buffered output was lost; the dense and walk modes are also inside the finished `all` runs) | 0 |
| `ref/rules.py` against `indip.py` (`tools/audit/1/test_ref.py`, seed 7, 3000 walks) | 77,095 | 0 |

**How often each rule decides.** In the cluster run, among 398,622,196 capture positions, rules R1/R2/R3/R4 removed a successor position 34,357,141 / 14,281,722 / 17,845,426 / 920,617 times. Locally (king-rich, capture-lattice and walk modes, counting positions where a rule removed a successor position): R1 0.8–2.4 %, R2 0.2–2.6 %, R3 0.03–1.4 %, R4 up to 0.1 %. These are the frequencies behind the "how common" assessments above.

### 3.4 Perft

| Depth | indip P (positions) | indip S (sequences) |
|---|---|---|
| 1 | 7 | 7 |
| 2 | 49 | 49 |
| 3 | 302 | 302 |
| 4 | 1,469 | 1,469 |
| 5 | 7,361 | 7,361 |
| 6 | 36,473 | 36,473 |
| 7 | 177,532 | 177,532 |
| 8 | 828,783 | 828,783 |
| 9 | 3,860,875 | 3,860,875 |
| 10 | 17,761,384 | 17,761,384 |
| 11 | 81,647,058 | 81,647,058 |
| 12 | 367,911,475 | 367,917,147 |
| 13 | 1,655,211,086 | 1,655,269,811 |

- Depths 1–12 ran in WSL; depth 13 ran in cluster job 37772.
- P matches `ref/PERFT.txt`, `core/PERFT.txt` and `verify/PERFT.txt` at every depth they list.
- S matches the "Gilbert" row of `docs/PERFT_COMPARISON_GILBERT.md` at depths 10–13.
- The explanation in that document (counting sequences rather than positions) is confirmed.

## 4. Does "infinite game = draw" change who does not lose? (argued in both directions)

The project's game (DESIGN 2.1): positions without history; the player to move with no legal move loses; an infinite game is a draw. The federal game: the same moves, plus draw by agreement, by threefold repetition (claimed, or verified by the arbiter), and by the move count. The move count needs at least one king per side; after 40 king moves by each player with no change in the number of pieces, the game is drawn; the count is reset by any man move or capture.

- **From the project's game to FID play.** Suppose X has a strategy that never reaches a position where X is to move without moves, which is what a NON_PERDE certificate gives. Playing it under FID rules, X never meets 1.1.9.2 points 2 or 3. Every additional federal rule (agreement, repetition, move count) can only end the game as a **draw**; none of them declares a loss. So X does not lose under FID rules either, leaving out resignation, time and irregularities, which are not about the game's value.
  An infinite line is in fact always cut by the move count. A side with only men must advance one man per move, so it cannot play forever. In an infinite line both sides therefore eventually have kings, and from some point on men moves and captures stop. After that, 40 king moves each without a change occur, and a draw can be requested by either player.
  Hence: G_White and G_Black in the project's game together imply that the initial position is a federal draw. **The claim transfers.**
- **From FID play to the project's game.** The federal draw rules can turn a win of the infinite game into a draw. Example: a forced win that needs more than 40 king moves each without a man move or a capture, with a king on each side; the defender requests the count.
  Repetition cannot do this, because a winner who follows a rank-decreasing strategy never repeats a position. So the set of positions where X does not lose can only be **larger** under FID rules than under the project's definition.
  This direction would matter only for a claimed *win*. For the claimed draw it means the project proves a statement at least as strong as the federal one.
- **One caveat, outside the rules of play.** In FID competition the opening moves are drawn by lot (1.1.7.1, chapter 2.2). The claim is about the initial position with White to move, as `REGOLE.md` 2.4 says; it says nothing about the assigned openings.

## 5. What I did not or could not check

- I could not determine the FID's intent on R4 with two or more kings (B1). I found no official commentary, decision or worked example beyond the diagrams of 1.1.6.6–1.1.6.10, which have one king each.
- I did not obtain Gilbert's perft program, its outputs, or Kingsrow's rule code. Every statement that "Kingsrow uses the same rules" rests on the unrecorded numbers (C1) and, for 2–8 pieces, on the coherence scan, which I did not re-run.
- I did not read the old FID regulation F2 (fid.it) or the Treccani entry F3. Only the 2025 text was checked against the primary source.
- I did not re-run `verify/` or `core/` on the certificates' own positions. My differential families are synthetic or come from random games, not samples of the proof records.
- Reading or applying the database (the leaf predicate beyond its move-generation parts) and the certificate checker logic are left to the other auditors. I checked only that the checker's terminal rule (no moves = loss for the player to move, an empty answer set satisfies "all moves") matches `REGOLE.md` 6.1 (`verify/src/cert_check.cpp` lines 304–366).

## 6. Files and reproduction

All under `tools/audit/1/`:

| File | Purpose |
|---|---|
| `indip.py` | Independent generator in Python. `python indip.py perft 8` runs a perft. |
| `test_esempi.py` | E1–E16 and their mirrors against indip. |
| `indip.c` | Independent generator in C. `indip perft <fen> <d>` prints P and S; `indip succ` reads FENs on stdin. |
| `diff.cpp` | Differential harness: `diff_<pext|nopext> <seed> <count> [all|rand|dense|kings|exotic|walk|caps]`, or `diff_pext 0 verbose fen < cases.fen`. |
| `cases.fen` | Hand-built cases. |
| `build.sh` | `build.sh <repo root> <build dir> [-march=native]`. |
| `test_ref.py` | `python test_ref.py <repo root> <seed> <count>`: `ref/` against indip. |
| `job_diff.sh` | The cluster job: `SOL_HOST=… scripts/cluster/sol_lungo.sh audit1 28 110 8 tools/audit/1/job_diff.sh tools core verify`. |

Job 37772 output is in `/work/<user>/dama/sol/audit1/out/37772/`.
