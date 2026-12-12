> English translation of docs/CONFRONTO_PERFT_GILBERT.md as of commit c3577c1. The Italian original is the authoritative text.

# Comparison of the perft with Ed Gilbert (Kingsrow Italian)

Status: 2026-11-13. Tool: `tools/perft_varianti/` (diagnostic, **not trusted**; it does not modify any generator of `core/`, `verify/`, `ref/`).

## 1. The numbers

Perft from the initial position `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`.

Counting conventions:

- **P** (the project's, INTERFACCIA_CLI.md 2, REGOLE.md 5.5): the moves are the **distinct resulting positions**.
- **S**: every **legal capture sequence** is a distinct move. Two sequences are the same if they have the same starting square and the same landing squares in the same order. With short jumps the landing squares determine the captured pieces. Perft S(p, d) = sum, over the legal sequences s, of S(apply(s), d − 1).
- **T**: distinct triples (start, destination, set of captured pieces). In Italian draughts the triple determines the position and vice versa, hence T = P. The tool checks it at every node.

Rule variants (only one rule changed at a time): **N** = REGOLE.md; **A** = R4 compares only the index of the first captured king (5.3, 9.1); **noR4** = key (N, Q, D); **noR3R4** = key (N, Q); **noR2** = key (N, D, V); **orig** = starting square not free during the capture (9.2); **promo** = the man that reaches the back row during a capture continues capturing as a king (4.4); **menK** = the man can capture the king (4.1).

| Variant | Conv. | depth 10 | depth 11 | depth 12 | depth 13 |
|---|---|---|---|---|---|
| **Gilbert** | ? | 17.761.384 | 81.647.058 | **367.917.147** | **1.655.269.811** |
| N | P | 17.761.384 | 81.647.058 | 367.911.475 | 1.655.211.086 |
| N | **S** | 17.761.384 | 81.647.058 | **367.917.147** | **1.655.269.811** |
| A, noR4, noR3R4 | P | equal to (N, P) | | | |
| A, noR4, noR3R4 | S | equal to (N, S) | | | |
| noR2 | P | 17.762.883 | 81.659.264 | 368.071.546 | 1.656.447.911 |
| noR2 | S | 17.762.883 | 81.659.264 | 368.077.218 | 1.656.506.636 |
| orig | P = S | 17.761.384 | 81.647.058 | 367.917.089 | 1.655.255.937 |
| promo | P | 17.761.173 | 81.629.411 | 368.063.413 | 1.657.349.791 |
| promo | S | 17.762.091 | 81.639.740 | 368.160.356 | 1.658.119.483 |
| menK | P | 17.761.272 | 81.617.103 | 367.614.203 | 1.651.426.779 |
| menK | S | 17.761.272 | 81.617.103 | 367.619.875 | 1.651.485.489 |

(N, P) reproduces the value of `core` at depth 12 (367.911.475). T coincides with P in all rows.

## 2. Explanation

**The difference is only the counting convention.** The project's rules (N), counted by sequences (S), reproduce exactly both of Gilbert's numbers, at depth 12 and 13. Gilbert counts capture sequences, the project counts positions.

- Up to ply 10 no reachable position has two legal sequences that give the same position.
- At ply 11 there are **162 distinct positions** (reached by **5.672 paths**) with two legal sequences that give the same position. 5.672 is exactly the difference at depth 12. **All 162 positions have a king on the board**. In all of them the equivalent sequences are those of a king that travels a loop in the two directions and returns to its starting square (as in example E13). At ply 12 the positions of this kind are 433 (25.655 paths), these too all with king loops.
- Excluded by the data: noR2, promo, menK (already different at depth 10–11) and orig (367.917.089 at depth 12, 58 fewer than Gilbert, and different at depth 13).
- **Not distinguishable by the perft:** A, noR4 and noR3R4 give the same tree as N up to and including ply 12 (verified position by position, `diff`): within 13 plies R3 and R4 never decide anything. **The comparison therefore says nothing about point 9.1 (R4 with several kings, example E8).** That point remains open and must be decided by other means (comparison on the database, or E8 asked of Gilbert).

## 3. Example (the shortest: ply 11)

Moves: `22-19 11-15 24-20 15x24 23-20 7-11 27-23 4-7 31-27 24x31 32-28`

Position: `B:W19,20,21,23,25,26,27,28,29,30:B1,2,3,5,6,7,8,9,10,11,12,K31`

| Legal sequence (N) | Key (N, Q, D, V) | Resulting position |
|---|---|---|
| `31x22x15x24x31` | (4, 1, 0, 0000) | `W:W21,23,25,26,29,30:B1,2,3,5,6,7,8,9,10,11,12,K31` |
| `31x24x15x22x31` | (4, 1, 0, 0000) | same |

- Convention P (project): **1 move**.
- Convention S (Gilbert): **2 moves**. The two sequences are the same loop travelled in the two directions (pieces captured 27, 19, 20, 28 or 28, 20, 19, 27). They have the same key, hence both are legal also under R5.

## 4. Consequences for the project

- **The project's rules and those of Gilbert's engine coincide up to depth 13**, with the convention of counting by sequences. Gilbert's numbers exclude the variants orig, promo, menK and noR2. They are therefore consistent with the choices of REGOLE.md on the starting square being free during the capture (9.2), on the end of the capture at promotion (4.4), on the prohibition for the man to capture the king (4.1) and on R2. It is an indirect confirmation: it comes from a count, not from reading the code of Kingsrow.
- The project must publish, next to the perft by positions (P), also the **perft by sequences** (S): 367.917.147 at depth 12 and 1.655.269.811 at depth 13. That way the comparison with other engines is direct.
- The perft up to 13 does not put R3 or R4 to the test: question 9.1 (R4 with more than one king) **remains open**.

## 5. Reproducing

```
cmake -S "<repo>/tools/perft_varianti" -B ~/dama-build/perft_varianti -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/perft_varianti
~/dama-build/perft_varianti/perft_varianti check 7 20000      # confronto con verify/ (N e A)
~/dama-build/perft_varianti/perft_varianti perft N 13 4 5     # stampa P, S, T
~/dama-build/perft_varianti/perft_varianti diff N S 11        # posizioni diverse ed esempio
```
