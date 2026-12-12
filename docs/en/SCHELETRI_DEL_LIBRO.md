> English translation of docs/SCHELETRI_DEL_LIBRO.md as of commit c3577c1. The Italian original is the authoritative text.

# Which book skeleton leaves the least work

Ledger of the «scheletri» work (copy `libro/scheletri`, 16 November 2026). Follows
`docs/USCITE_DAL_LIBRO.md`. Sections 1–8: local analysis on data already computed. Section 9: the
confirmation sample, approved by the coordinator and launched (jobs 36946, …). The book never enters
a proof: here it serves only to choose which positions to prove.

> **Update after the confirmation sample and the comparison at equal cap (sections 9 and 10).**
> The transfer hypothesis **does not hold**: the new exits of the minimum-cost skeleton are
> much harder than those of the current skeleton at equal stratum. No loss out of 894 solved.
> At equal table cap (4 096 MiB, section 10) the expected exits beyond 10⁸ are: **White 409
> (278–643) against 1 125 (548–2 741) for the current skeleton; Black 1 171 (857–1 603) against 2 114
> (904–6 703)**: 2.8 and 1.8 times fewer, not 15–20. Decision (rule fixed beforehand, 10.2): **White:
> prove the minimum-cost skeleton closed −3. Black: stay on the current skeleton.** The
> counts of sections 1–8 remain true; their costs must be read together with sections 9 and 10.

## The question

The proof skeleton of X («X does not lose») follows the book: at X's nodes **one** book
child, at the opponent's nodes **all** the legal replies. The book is exited in two ways: A
(an opponent reply that the book does not have) and B (X to move with no children in the book). The
skeleton is proved when each exit is.

Today at X's nodes the child with the best score for X is chosen. It is the rule of playing
strength, not of the cost of the proof. Question of the person in charge: **which choice rule leaves
the least work?** In particular: is it worth choosing the line that simplifies first?

## In short

- **Yes, and by a lot.** The **minimum-cost** skeleton (dynamic programming on the book
  graph, section 1.5), with the reliability floor **closed at −3**, has:
  - White: **2 097 exits** instead of 25 501 (12 times fewer); **201 above 20 pieces** instead of
    3 489 (17 times fewer); **≈ 40 expected hard exits** instead of ≈ 600 (15 times fewer).
  - Black: **3 912 exits** instead of 64 651 (17 times fewer); **387 above 20 pieces** instead of
    9 461 (24 times fewer); **≈ 39 expected hard exits** instead of ≈ 770 (20 times fewer).
- **The price in reliability is nil, indeed negative, according to the book score.** With the
  floor closed no X position in the skeleton has a score below −3 (White: the
  worst is −3; Black: −2). The current skeleton passes through X positions at −16 (White) and −26
  (Black). The real price is another: X often gives up better lines (at 1 X node out of 7–8,
  usually +1 → −1; in the worst case a child lower by 69 (White) and 201 (Black) hundredths
  of a man, always ≥ −3). For
  «X does not lose» it does not matter; for a proof of a win it does.
- **What is robust and what is not.** The counts (exits, pieces, kind) do not depend on
  any hypothesis. The costs do: they are measured on the exits of the current skeleton and here they are
  applied to exits that are largely **new** (84% for White, 97% for Black). The advantage
  holds even if the new exits were 15 (White) or 19 (Black) times more often «hard» than
  those measured: a wide margin, but to be confirmed (section 6).
- **The choice does not depend on the cost of the hard exits.** From 10¹⁰ to 10¹² expansions per hard
  exit the minimum-cost skeleton is the same (White identical; Black changes 20 exits out of 3 900).
  The cost is dominated by the expected number of exits beyond 10⁸, and the dynamic programming
  in fact minimizes that.
- **The simple rules help less.** The best without a cost model is «minimax18» (the line
  that X can force, within the book, towards ≤ 18 pieces): 14 900 exits for White (480 above
  20) and 18 700–23 000 for Black (500–1 500 above 20), but with X positions down to −24 and −48.
  «The opponent must capture» halves the exits above 20 pieces for Black and divides them by 10 for
  White. «X captures immediately» changes nothing (section 3). Gilbert's difficulty in the first
  three plies always makes things worse.
- **Recommendation**: the minimum-cost skeleton with floor closed −3, after a confirmation
  sample of 1 476 single jobs on its new exits (section 7). No job launched.

## 1. The rules, defined precisely

Notation: «score seen from X» = Kingsrow score with X's sign (positive = good for
X). At X's node u with book children F(u), `migliore` (best) = the child with the highest score
for X (ties broken by the lowest index: today's rule).

**Admitted children** with margin D and floor P: the children with score seen from X ≥ max(P,
migliore − D). If none reaches the floor, `migliore` is taken (**open** floor). The
**closed** floor (only for minimum cost, 1.5) instead forbids the node: the skeleton must
avoid it.

Among the admitted ones each rule takes the child with the lowest key; at equal key the best
score, then the index. D ∈ {0, 10, 20, 40, 80, «pav» = no margin}, P ∈ {−3, −10, −30}.

1. **base**: `migliore`. Must reproduce the published counts.
2. **presa_x** («X captures immediately»): fewest pieces after X's move.
3. **forza** («the opponent must capture»): first the children in which the opponent has a capture.
4. **presa_o_forza** (rule c of the question): first the children in which X captures or the opponent must
   capture, then fewest pieces.
5. **forzata**: fewest pieces after the forced sequence: the child is followed as long as the side to move has a
   single legal move and its result is in the book (at most 12 plies).
6. **dist18**: shortest distance in the book (along any line, moves of both sides) from a
   position with ≤ 18 pieces.
7. **minimax18**: plies that X can *force* within the book to reach ≤ 18 pieces: 0 if already
   there; at X's nodes 1 + minimum over the children that pass the floor (or `migliore`); at the
   opponent's nodes 1 + maximum over its book children (the replies outside the book are exits and
   do not count); leaves and repetitions = 999.
8. **gilbert+R**: in the first three plies the choice of `libro.py aperture` with Gilbert's
   difficulty (White: first move with the minimum sum, third move with the minimum difficulty; Black:
   reply with the minimum maximum and then sum), among the children that pass the floor; below,
   the rule R (base, presa_o_forza D 40, minimax18 D 40, minimum cost).
9. **minimum cost** (section 1.5).

Among the definitions of «simplifies» the data support these: the capture is in the graph (fewer pieces),
the obligation to capture is computed from the position, the forced sequence from the number of legal moves
(column of the graph). There is no book datum on «how easy» a line is beyond these.

### 1.5 The minimum-cost skeleton

Dynamic programming on the book graph, from the start:

- cost(X node with children) = minimum over the admitted children (floor P, no margin);
- cost(X node without children) = expected cost of a B exit (pieces, X's capture);
- cost(opponent node) = sum over the book replies of the cost of the child + sum over the
  replies outside the book of the expected cost of an A exit (pieces after the reply, X's capture).

Expected cost of an exit of cell c (goal × piece stratum × kind, and X's capture where the
data suffice, 2): `m_c + p_c · (10⁸ + q · 6,3·10⁸ + (1 − q) · H)`, with m_c = mean expansions
of the solved in the single job (unsolved counted 0), p_c = fraction unsolved at 10⁸, q = 8/11
the fraction closed by the manager (USCITE §5, mean cost 6.3·10⁸), H = cost of a hard exit,
parameter: 10¹⁰, 3·10¹⁰, 10¹¹, 3·10¹¹, 10¹². Exits with ≤ 10 pieces cost 0 (database).

**Transpositions.** The book is a graph with transpositions. The dynamic programming sums
over the unrolled tree: a position reached from two parents is paid twice. It is
an approximation **only for choosing**. The chosen skeleton is then rebuilt and evaluated
exactly: exits counted once per position (64-bit digest of the FEN), cost summed
over the distinct exits. The double counting of the dynamic programming with respect to the
exact evaluation is 17% (White) and 34% (Black): the choice can be slightly
wrong where two children have close costs, no more.

**Repetitions.** A child still on the stack of the visit (a cycle, possible only with kings)
costs 0 in the dynamic programming. In the chosen skeletons there is no cycle (checked:
0 back arcs in all the skeletons of section 5).

**Open and closed floor.** With the open floor (like the other rules) X chooses a child
≥ P, but the opponent can then bring it, with book replies, into positions where all of X's children
are below P: the minimum-cost skeleton passes through them (White P −3: a position at −38; P −30:
−246, that is a position lost according to the book). The closed floor forbids it: an X node with all
the children below P, or an X leaf below P, costs infinity.

## 2. The base reproduces the published counts

`scheletri.py confronta --verifica-base` builds the base skeleton and compares the exits
with `_libro_carico/uscite.tsv` (same FEN, same kind, same pieces, same capture of X):

| | White | Black |
|---|---:|---:|
| distinct exits | **25 501** (24 207 A + 1 294 B) | **64 651** (60 889 A + 3 762 B) |
| A arcs | 24 827 | 62 615 |
| book positions in the skeleton | 12 728 | 34 077 |
| identical to `uscite.tsv` | yes | yes |

The replies outside the book were computed once and for all for the 1 170 964 book positions
that have them (7 925 953 replies, reference generator `ref/`, 32 minutes at low
priority, incremental file). The fast capture test used in their place was compared with
`ref/` on 27 108 positions: 0 differences.

## 3. The cost model

From the single jobs of USCITE §3 (36863, 36874, table cap 1 024 MiB): for each cell
goal × stratum × kind, n, solved, sum of the expansions of the solved. **X's capture**: the cell
is split into «X must capture» / «no» only where both halves have at least 15 positions (W
17-18, 19-20, 21-22, 23-24 A; B 15-16, 17-18, 19-20, 21-22 A; elsewhere the data are not enough). Cells
never measured (White, B at 23-24) take the cell of the other goal. The intervals are as in
USCITE §4: sum of the extremes of the cells (bootstrap of the mean, Wilson for the fraction beyond
10⁸, 43–90% for the manager): conservative.

With the split by capture the model gives the base 2 191 exits beyond 10⁸ for White and 2 811 for
Black (published without the split: 2 100 and 2 950). Without the split the recommended skeletons
change by 0–3 exits beyond 10⁸ (column in table 5.2).

**Caveat that applies to every cost figure of this document**: the costs per cell are
measured on the exits of the **current skeleton**. Applying them to the exits of another skeleton
presumes that, at equal pieces, kind and capture, an exit costs the same. A line chosen to
simplify may have exits of a different nature (section 6).

## 4. What the simple rules do

- **presa_x changes nothing**, at every margin and floor: capture is compulsory and, with the
  rule of the greater capture, all of X's legal moves in that position capture the same
  number of pieces. The key never distinguishes two children.
- **D = 0 already changes something** (forza: 24 655 exits instead of 25 501 for White): ties
  are frequent, because more than 95% of the scores are ±1.
- **forza / presa_o_forza** (the two are almost identical): with D 20–40 and P −3 the exits above 20
  pieces go from 3 489 to 333 (White) and from 9 461 to 3 266–3 421 (Black). With the floor −30 and
  no margin the rule enters worse lines (X positions at −136, −192, −276) with no
  gain.
- **forzata** and **dist18** are of no use: dist18 increases the exits (up to 57 000 for White).
  The distance «along any line» rewards lines where it is the opponent who has to cooperate.
- **minimax18** is the best rule without a model: it takes into account that the opponent chooses.
- **gilbert** always makes things worse: Gilbert's less «difficult» openings lead to more exits (base
  with Gilbert: 39 985 and 77 328). Gilbert's difficulty measures the imbalance of the game, not the
  cost of the proof.

## 5. The tables

Columns: distinct exits (A / B); by piece band of the position to prove; **> 20** = 21–24
pieces; «X captures» = share of exits in which X must capture immediately; «X nodes with loss» = X nodes
of the skeleton in which the chosen child has a lower score than the best, over the total;
«loss» in hundredths of a man; «worst choice» = the lowest score (seen from X) of a
chosen child; «ply» of the exits; «in common with the base» = exits that are also exits of the
current skeleton. D = margin, F = floor («pav» = no margin). costo = minimum cost with
open floor, chiuso = with closed floor, both at H = 10¹¹ (the same at every H, 5.3).

### 5.1 White does not lose

| rule | D | F | exits (A / B) | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | **>20** | X captures | X nodes with loss | loss mean / max | worst choice | ply q1/med/q3 | book pos. | in common with the base |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---:|---:|
| base | - | - | 25 501 (24 207 / 1 294) | 2 491 | 10 863 | 8 658 | 3 384 | 105 | **3 489** | 50% | 0 / 5 824 | 0 / 0 | −16 | 16/18/20 | 12 728 | 25 501 |
| presa_x | every | every | = base | | | | | | **3 489** | | 0 | | | | | |
| forza | 20 | −3 | 19 183 (18 052 / 1 131) | 3 155 | 9 836 | 5 859 | 277 | 56 | **333** | 45% | 87 / 4 204 | 2 / 19 | −48 | 16/18/20 | 9 403 | 4 092 |
| forza | pav | −10 | 32 296 (30 380 / 1 916) | 5 209 | 16 582 | 9 018 | 1 487 | 0 | **1 487** | 45% | 114 / 7 394 | 2 / 19 | −136 | 16/18/20 | 16 426 | 2 759 |
| presa_o_forza | 40 | −3 | 19 243 (18 111 / 1 132) | 3 121 | 9 912 | 5 877 | 277 | 56 | **333** | 46% | 87 / 4 214 | 2 / 19 | −48 | 16/18/20 | 9 423 | 4 117 |
| presa_o_forza | pav | −30 | 28 000 (26 290 / 1 710) | 4 893 | 15 059 | 7 141 | 907 | 0 | **907** | 44% | 108 / 6 337 | 2 / 19 | −192 | 16/18/20 | 14 137 | 2 784 |
| forzata | 0 | −3 | 21 066 (19 983 / 1 083) | 2 455 | 9 786 | 6 390 | 2 314 | 121 | **2 435** | 48% | 0 / 4 947 | 0 / 0 | −16 | 16/18/20 | 10 823 | 17 645 |
| forzata | 40 | −3 | 26 231 (24 671 / 1 560) | 3 690 | 11 985 | 9 307 | 1 177 | 72 | **1 249** | 46% | 107 / 6 088 | 2 / 19 | −48 | 16/18/20 | 13 535 | 4 763 |
| dist18 | 40 | −3 | 44 888 (42 327 / 2 561) | 6 500 | 28 105 | 7 546 | 2 516 | 221 | **2 737** | 46% | 193 / 9 990 | 2 / 39 | −48 | 16/18/20 | 22 119 | 7 329 |
| minimax18 | 10 | −3 | 14 605 (13 954 / 651) | 2 487 | 10 790 | 638 | 543 | 147 | **690** | 45% | 76 / 2 909 | 2 / 9 | −24 | 16/18/20 | 6 375 | 5 299 |
| minimax18 | 40 | −3 | 14 914 (14 143 / 771) | 2 781 | 11 156 | 497 | 327 | 153 | **480** | 44% | 76 / 2 955 | 2 / 39 | −24 | 16/18/20 | 6 585 | 4 873 |
| minimax18 | 40 | −10 | 14 187 (13 470 / 717) | 2 953 | 10 452 | 321 | 316 | 145 | **461** | 44% | 73 / 2 794 | 2 / 39 | −24 | 16/18/20 | 6 218 | 4 533 |
| minimax18 | 40 | −30 | 13 739 (12 999 / 740) | 2 837 | 10 141 | 294 | 322 | 145 | **467** | 43% | 73 / 2 754 | 2 / 39 | −28 | 16/18/20 | 6 157 | 4 524 |
| gilbert+base | - | −3 | 39 985 (37 503 / 2 482) | 4 026 | 18 892 | 12 884 | 3 827 | 356 | **4 183** | 48% | 2 / 9 202 | 7 / 7 | −82 | 16/18/20 | 20 546 | 14 110 |
| gilbert+presa_o_forza | 40 | −3 | 23 404 (21 927 / 1 477) | 3 771 | 12 857 | 6 207 | 469 | 100 | **569** | 45% | 97 / 5 278 | 2 / 39 | −50 | 16/18/20 | 11 859 | 1 766 |
| gilbert+minimax18 | 40 | −3 | 21 152 (19 861 / 1 291) | 3 850 | 15 247 | 1 256 | 577 | 222 | **799** | 43% | 109 / 4 298 | 2 / 35 | −42 | 16/18/20 | 9 727 | 4 084 |
| costo (open) | pav | −3 | 2 471 (2 335 / 136) | 567 | 1 319 | 436 | 125 | 24 | **149** | 40% | 65 / 641 | 2 / 69 | −38 | 14/16/18 | 1 408 | 230 |
| costo (open) | pav | −10 | 2 058 (1 930 / 128) | 442 | 1 120 | 404 | 68 | 24 | **92** | 40% | 65 / 533 | 2 / 69 | −38 | 14/16/18 | 1 184 | 221 |
| costo (open) | pav | −30 | 1 478 (1 396 / 82) | 357 | 749 | 262 | 86 | 24 | **110** | 38% | 55 / 378 | 2 / 69 | −246 | 14/16/18 | 834 | 210 |
| gilbert+costo | pav | −3 | 3 388 (3 202 / 186) | 847 | 1 823 | 553 | 127 | 38 | **165** | 40% | 89 / 854 | 2 / 69 | −38 | 14/16/18 | 1 876 | 87 |
| **chiuso** | pav | **−3** | **2 097** (1 991 / 106) | 491 | 1 059 | 346 | 149 | 52 | **201** | 40% | 66 / 540 | 2 / 69 | **−3** | 14/16/18 | 1 176 | 329 |
| chiuso | pav | −10 | 2 058 (1 930 / 128) | 442 | 1 120 | 404 | 68 | 24 | **92** | 40% | 66 / 533 | 2 / 69 | −8 | 14/16/18 | 1 184 | 221 |
| chiuso | pav | −30 | 1 911 (1 788 / 123) | 423 | 1 029 | 367 | 68 | 24 | **92** | 40% | 65 / 490 | 2 / 69 | −12 | 14/16/18 | 1 094 | 210 |

Estimated cost (**measured on the exits of the current skeleton: for the other skeletons it holds only
if the cost per cell transfers**, section 6). «hard» = beyond 10⁸ and not closed by the manager in
11 minutes.

| rule | D | F | solved part, expansions (CI) | exits beyond 10⁸ (CI) | hard exits (CI) | expected total at H = 10¹⁰ / 10¹¹ / 10¹² |
|---|---|---|---|---|---|---|
| base | - | - | 9.0·10¹⁰ (3.7–15·10¹⁰) | **2 191** (794–6 731) | **597** (79–3 837) | 7.3·10¹² / 6.1·10¹³ / 6.0·10¹⁴ |
| forza | 20 | −3 | 6.0·10¹⁰ (2.5–10·10¹⁰) | **1 057** (320–4 287) | **288** (32–2 444) | 3.5·10¹² / 2.9·10¹³ / 2.9·10¹⁴ |
| presa_o_forza | 40 | −3 | 6.0·10¹⁰ (2.5–10·10¹⁰) | **1 060** (321–4 303) | **289** (32–2 453) | 3.5·10¹² / 3.0·10¹³ / 2.9·10¹⁴ |
| forzata | 0 | −3 | 7.3·10¹⁰ (3.0–12·10¹⁰) | **1 666** (601–5 359) | **454** (60–3 054) | 5.5·10¹² / 4.6·10¹³ / 4.6·10¹⁴ |
| dist18 | 40 | −3 | 1.5·10¹¹ (0.6–2.5·10¹¹) | **2 477** (821–10 034) | **675** (82–5 719) | 8.3·10¹² / 6.9·10¹³ / 6.8·10¹⁴ |
| minimax18 | 40 | −3 | 4.7·10¹⁰ (2.1–7.9·10¹⁰) | **599** (197–3 006) | **163** (20–1 714) | 2.0·10¹² / 1.7·10¹³ / 1.6·10¹⁴ |
| minimax18 | 40 | −10 | 4.5·10¹⁰ (1.9–7.5·10¹⁰) | **552** (182–2 824) | **151** (18–1 609) | 1.9·10¹² / 1.5·10¹³ / 1.5·10¹⁴ |
| gilbert+base | - | −3 | 1.4·10¹¹ (0.6–2.4·10¹¹) | **3 220** (1 180–10 251) | **878** (118–5 843) | 1.1·10¹³ / 9.0·10¹³ / 8.8·10¹⁴ |
| gilbert+minimax18 | 40 | −3 | 6.9·10¹⁰ (3.0–11·10¹⁰) | **914** (308–4 346) | **249** (31–2 477) | 3.1·10¹² / 2.6·10¹³ / 2.5·10¹⁴ |
| costo (open) | pav | −3 | 8.3·10⁹ (3.5–14·10⁹) | **136** (49–539) | **37** (5–307) | 4.6·10¹¹ / 3.8·10¹² / 3.7·10¹³ |
| gilbert+costo | pav | −3 | 1.1·10¹⁰ (0.5–1.9·10¹⁰) | **174** (62–720) | **48** (6–410) | 5.8·10¹¹ / 4.9·10¹² / 4.8·10¹³ |
| **chiuso** | pav | **−3** | 7.1·10⁹ (3.0–12·10⁹) | **147** (62–489) | **40** (6–279) | 4.9·10¹¹ / 4.1·10¹² / 4.0·10¹³ |
| chiuso | pav | −10 | 6.8·10⁹ (2.9–12·10⁹) | **112** (40–448) | **31** (4–255) | 3.8·10¹¹ / 3.1·10¹² / 3.1·10¹³ |
| chiuso | pav | −30 | 6.4·10⁹ (2.7–11·10⁹) | **107** (39–418) | **29** (4–238) | 3.6·10¹¹ / 3.0·10¹² / 2.9·10¹³ |

### 5.2 Black does not lose

| rule | D | F | exits (A / B) | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | **>20** | X captures | X nodes with loss | loss mean / max | worst choice | ply q1/med/q3 | book pos. | in common with the base |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---:|---:|
| base | - | - | 64 651 (60 889 / 3 762) | 8 132 | 21 451 | 25 607 | 8 359 | 1 102 | **9 461** | 50% | 0 / 15 440 | 0 / 0 | −26 | 17/19/21 | 34 077 | 64 651 |
| presa_x | every | every | = base | | | | | | **9 461** | | 0 | | | | | |
| forza | 20 | −3 | 35 770 (33 699 / 2 071) | 5 611 | 14 581 | 12 157 | 2 899 | 522 | **3 421** | 47% | 210 / 8 514 | 2 / 20 | −46 | 17/19/21 | 18 839 | 15 500 |
| forza | pav | −10 | 31 702 (29 712 / 1 990) | 5 500 | 14 571 | 9 478 | 1 880 | 273 | **2 153** | 46% | 192 / 7 402 | 2 / 303 | −46 | 17/19/21 | 16 590 | 9 096 |
| presa_o_forza | 40 | −3 | 35 476 (33 397 / 2 079) | 5 400 | 14 628 | 12 182 | 2 744 | 522 | **3 266** | 47% | 207 / 8 472 | 2 / 27 | −46 | 17/19/21 | 18 761 | 15 060 |
| presa_o_forza | pav | −30 | 39 640 (37 032 / 2 608) | 7 645 | 18 750 | 12 156 | 1 089 | 0 | **1 089** | 45% | 191 / 9 330 | 2 / 27 | −276 | 17/19/19 | 20 927 | 2 821 |
| forzata | 0 | −3 | 55 617 (52 458 / 3 159) | 8 300 | 19 506 | 19 970 | 6 915 | 926 | **7 841** | 49% | 0 / 13 557 | 0 / 0 | −46 | 17/19/21 | 29 853 | 46 352 |
| forzata | 40 | −3 | 40 650 (38 414 / 2 236) | 5 844 | 16 856 | 14 094 | 3 302 | 554 | **3 856** | 47% | 258 / 9 723 | 2 / 33 | −62 | 17/19/21 | 21 397 | 17 236 |
| dist18 | 40 | −3 | 58 441 (54 360 / 4 081) | 10 115 | 31 325 | 11 274 | 4 818 | 909 | **5 727** | 44% | 375 / 13 752 | 2 / 40 | −116 | 17/19/21 | 31 102 | 6 888 |
| minimax18 | 10 | −3 | 25 219 (23 510 / 1 709) | 5 640 | 15 201 | 2 220 | 1 892 | 266 | **2 158** | 43% | 164 / 5 243 | 2 / 9 | −48 | 15/17/19 | 12 053 | 7 608 |
| minimax18 | 40 | −3 | 23 024 (21 394 / 1 630) | 5 037 | 14 943 | 1 561 | 1 214 | 269 | **1 483** | 42% | 180 / 4 774 | 2 / 39 | −48 | 15/17/19 | 11 055 | 5 260 |
| minimax18 | 40 | −10 | 18 685 (17 391 / 1 294) | 4 719 | 12 964 | 486 | 359 | 157 | **516** | 41% | 142 / 3 700 | 2 / 40 | −48 | 15/17/19 | 8 572 | 1 119 |
| minimax18 | 40 | −30 | 18 255 (16 969 / 1 286) | 4 466 | 12 790 | 431 | 397 | 171 | **568** | 41% | 137 / 3 635 | 2 / 40 | −60 | 15/17/19 | 8 432 | 1 262 |
| gilbert+base | - | −3 | 77 328 (72 768 / 4 560) | 8 317 | 27 195 | 33 472 | 7 751 | 593 | **8 344** | 50% | 5 / 18 236 | 2 / 4 | −40 | 17/19/21 | 40 277 | 30 155 |
| gilbert+presa_o_forza | 40 | −3 | 39 011 (36 649 / 2 362) | 7 154 | 16 580 | 12 299 | 2 676 | 302 | **2 978** | 47% | 220 / 9 024 | 2 / 40 | −46 | 17/19/21 | 20 140 | 9 563 |
| gilbert+minimax18 | 40 | −3 | 33 484 (31 318 / 2 166) | 5 818 | 21 836 | 3 401 | 1 963 | 466 | **2 429** | 43% | 267 / 7 005 | 2 / 39 | −16 | 15/17/19 | 15 967 | 4 426 |
| costo (open) | pav | −3 | 3 805 (3 628 / 177) | 1 508 | 790 | 1 212 | 218 | 77 | **295** | 39% | 163 / 1 144 | 2 / 1 789 | −26 | 13/15/17 | 2 442 | 456 |
| costo (open) | pav | −10 | 3 609 (3 459 / 150) | 1 960 | 825 | 714 | 103 | 7 | **110** | 35% | 144 / 903 | 2 / 1 789 | −28 | 13/15/17 | 1 938 | 351 |
| costo (open) | pav | −30 | 2 012 (1 939 / 73) | 1 016 | 405 | 461 | 104 | 26 | **130** | 36% | 102 / 589 | 2 / 39 | −172 | 13/15/17 | 1 242 | 21 |
| gilbert+costo | pav | −3 | 6 812 (6 475 / 337) | 2 459 | 1 512 | 1 994 | 708 | 139 | **847** | 40% | 218 / 1 846 | 2 / 1 789 | −14 | 13/15/17 | 3 989 | 453 |
| **chiuso** | pav | **−3** | **3 912** (3 726 / 186) | 1 355 | 836 | 1 334 | 220 | 167 | **387** | 40% | 186 / 1 228 | 2 / 201 | **−2** | 13/15/17 | 2 613 | 121 |
| chiuso | pav | −10 | 3 642 (3 492 / 150) | 1 951 | 829 | 752 | 103 | 7 | **110** | 35% | 143 / 912 | 2 / 1 789 | −10 | 13/15/17 | 1 956 | 351 |
| chiuso | pav | −30 | 3 069 (2 943 / 126) | 1 626 | 646 | 651 | 131 | 15 | **146** | 35% | 146 / 822 | 2 / 1 789 | −28 | 13/15/17 | 1 753 | 322 |

(Maximum loss 1 789: Black leaves a child scored +1 786 — a win according to Kingsrow — for
one scored −3. For «Black does not lose» it makes no difference.)

Estimated cost (same caveat: measured on the current skeleton).

| rule | D | F | solved part, expansions (CI) | exits beyond 10⁸ (CI) | hard exits (CI) | expected total at H = 10¹⁰ / 10¹¹ / 10¹² |
|---|---|---|---|---|---|---|
| base | - | - | 1.9·10¹¹ (1.1–3.0·10¹¹) | **2 811** (952–11 823) | **767** (95–6 739) | 9.4·10¹² / 7.8·10¹³ / 7.7·10¹⁴ |
| forza | 20 | −3 | 9.5·10¹⁰ (5.1–15·10¹⁰) | **1 433** (463–6 653) | **391** (46–3 792) | 4.8·10¹² / 4.0·10¹³ / 3.9·10¹⁴ |
| presa_o_forza | 40 | −3 | 9.4·10¹⁰ (5.0–15·10¹⁰) | **1 417** (456–6 600) | **387** (46–3 762) | 4.8·10¹² / 4.0·10¹³ / 3.9·10¹⁴ |
| forzata | 0 | −3 | 1.6·10¹¹ (0.9–2.6·10¹¹) | **2 388** (811–10 297) | **651** (81–5 869) | 8.0·10¹² / 6.7·10¹³ / 6.5·10¹⁴ |
| dist18 | 40 | −3 | 1.5·10¹¹ (0.8–2.5·10¹¹) | **2 484** (805–11 631) | **677** (81–6 630) | 8.3·10¹² / 6.9·10¹³ / 6.8·10¹⁴ |
| minimax18 | 40 | −3 | 5.4·10¹⁰ (2.7–8.9·10¹⁰) | **916** (293–4 780) | **250** (29–2 724) | 3.1·10¹² / 2.6·10¹³ / 2.5·10¹⁴ |
| minimax18 | 40 | −10 | 3.9·10¹⁰ (1.8–6.6·10¹⁰) | **669** (201–3 899) | **183** (20–2 222) | 2.2·10¹² / 1.9·10¹³ / 1.8·10¹⁴ |
| gilbert+base | - | −3 | 2.1·10¹¹ (1.2–3.3·10¹¹) | **3 050** (939–13 784) | **832** (94–7 857) | 1.0·10¹³ / 8.5·10¹³ / 8.3·10¹⁴ |
| gilbert+minimax18 | 40 | −3 | 7.9·10¹⁰ (4.0–13·10¹⁰) | **1 417** (456–6 960) | **386** (46–3 967) | 4.7·10¹² / 4.0·10¹³ / 3.9·10¹⁴ |
| costo (open) | pav | −3 | 1.1·10¹⁰ (0.5–1.8·10¹⁰) | **114** (39–681) | **31** (4–388) | 3.8·10¹¹ / 3.2·10¹² / 3.1·10¹³ |
| gilbert+costo | pav | −3 | 2.1·10¹⁰ (1.0–3.5·10¹⁰) | **238** (86–1 254) | **65** (9–715) | 8.0·10¹¹ / 6.7·10¹² / 6.5·10¹³ |
| **chiuso** | pav | **−3** | 1.2·10¹⁰ (0.6–1.9·10¹⁰) | **145** (55–719) | **39** (6–410) | 4.9·10¹¹ / 4.0·10¹² / 4.0·10¹³ |
| chiuso | pav | −10 | 9.3·10⁹ (3.9–17·10⁹) | **75** (21–652) | **20** (2–372) | 2.6·10¹¹ / 2.1·10¹² / 2.0·10¹³ |
| chiuso | pav | −30 | 8.2·10⁹ (3.5–14·10⁹) | **67** (21–551) | **18** (2–314) | 2.3·10¹¹ / 1.9·10¹² / 1.8·10¹³ |

Without the split by capture (3) the closed skeletons have 147 / 114 / 107 (White) and 148 / 75 /
69 (Black) exits beyond 10⁸: the split does not change the conclusion.

All the combinations (6 rules × 6 margins × 3 floors × 2 goals, plus cost and Gilbert: 284 skeletons)
are in `_libro/confronto.json` and `_libro/confronto.log`; the rows here are the most useful.

### 5.3 Sensitivity to the cost of a hard exit

One minimum-cost skeleton for each H (dynamic programming once per floor, all
the H together):

| goal, floor | H = 10¹⁰ | 3·10¹⁰ | 10¹¹ | 3·10¹¹ | 10¹² |
|---|---|---|---|---|---|
| White, closed −3: exits / > 20 / hard | 2 097 / 201 / 40 | = | = | = | = |
| White, closed −3: expected total | 4.9·10¹¹ | 1.3·10¹² | 4.1·10¹² | 1.2·10¹³ | 4.0·10¹³ |
| White, base: expected total | 7.3·10¹² | 1.9·10¹³ | 6.1·10¹³ | 1.8·10¹⁴ | 6.0·10¹⁴ |
| Black, closed −3: exits / > 20 / hard | 3 892 / 387 / 39 | 3 912 / 387 / 39 | = | = | = |
| Black, closed −3: expected total | 4.9·10¹¹ | 1.3·10¹² | 4.0·10¹² | 1.2·10¹³ | 4.0·10¹³ |
| Black, base: expected total | 9.4·10¹² | 2.5·10¹³ | 7.8·10¹³ | 2.3·10¹⁴ | 7.7·10¹⁴ |

The chosen skeleton does not change (Black: 20 exits out of 3 900 between 10¹⁰ and 3·10¹⁰). The reason: for every
H ≥ 10¹⁰ the term p · H dominates the cost of an exit by a few orders of magnitude, so
minimizing the cost means minimizing the expected number of exits beyond 10⁸; H changes only the
scale. The same holds for the open floor (White identical; Black 3 619 → 3 805). The ratio
base / closed of the total is 15 (White) and 19 (Black) at every H.

## 6. What depends on the transfer of the costs

**They do not depend on any hypothesis**: the number of exits, their split by pieces, kind and
capture, the depth, the book positions, the scores (loss, worst position). So it is a
fact that the closed −3 skeleton has 201 + 387 exits above 20 pieces against 3 489 + 9 461, and 346
+ 1 334 at 19–20 against 8 658 + 25 607.

**They depend on the transfer**: the solved part, the exits beyond 10⁸, the hard ones, the totals, and the
very choice of the dynamic programming (which uses the model).

How different the new exits are (zero-cost hints):

| | White base | White closed −3 | Black base | Black closed −3 |
|---|---:|---:|---:|---:|
| exits that are not exits of the base | – | 84% | – | 97% |
| X must capture immediately | 50% | 40% | 50% | 40% |
| men not level after the reply (A) | 7.6% | 3.8% | 8.1% | 7.1% |
| with kings (A) | 0.5% | 0% | 2.6% | 0% |
| ply of the exits, median | 18 | 16 | 19 | 15 |

Reading: the chosen lines simplify early (exits two–four plies earlier, 23% of
White's and 35% of Black's with ≤ 16 pieces against 10% and 13%). Fewer «X must capture» exits
(which cost less): the model takes this into account where the data allow. No gross
difference of material.

**Safety margin.** The closed skeleton stays better than the base as long as its exits
are not, at equal stratum, more than **15 times (White) and 19 times (Black)** more often beyond 10⁸ than
those measured. It is enough that they are less than 7–9 times so to still have half of the hard exits
of the base. A difference that large is not plausible for pieces and kind alone, but it is not
measured.

**A specific risk of the dynamic programming**: it chooses where the model says «cheap»,
even where it says so by chance. Example: Black 15-16 A has 0 unsolved out of 40 in the sample, and the
closed skeleton of Black has 1 126 exits in that stratum. If the true rate were 3%, that is 34
more exits beyond 10⁸. The confirmation sample measures precisely these strata.

## 7. Recommendation

**The minimum-cost skeleton with floor closed −3** (rule `chiuso_H1e+11_F-3`; the same at every
H), for both goals:

- exits above 20 pieces: **201 instead of 3 489** (White), **387 instead of 9 461** (Black);
- expected exits beyond 10⁸: **147 instead of 2 191**, **145 instead of 2 811**;
- expected hard exits: **40 instead of 597**, **39 instead of 767** (intervals 6–280 and 6–410 against
  79–3 800 and 95–6 700);
- reliability: no X position below −3 in the skeleton (the base has 2 and 11, down to −16
  and −26). With score ≥ −3 X never lost in the 137 solved cases of LIBRO_COME_GUIDA §2 (12–18
  pieces; at 20+ pieces it is a hypothesis, as for the base).

The floor −10 gives even fewer exits above 20 (92 and 110) and fewer hard exits (31 and 20), with 5 and
8 X positions between −10 and −3 (in LIBRO §2 the band [−30, −3) has 9 hold and 0 fall). The floor
−30 adds almost nothing and takes Black to −28. I recommend −3; −10 is the second choice if the
confirmation justifies it.

Among the rules without a model, if a simple rule is wanted: **minimax18, D 40, P −10** (White
14 187 exits, 461 above 20; Black 18 685, 516 above 20), from 3 to 5 times fewer hard exits than the
base, but with X positions down to −24 and −48.

**How sure I am.** On the counts: certain (exact reconstruction, the base reproduces the published
numbers position by position). On the cost: the direction is very likely (margin 15–19
times), the size is not (the transfer is not measured).

### 7.1 Confirmation sample (designed, **not launched**)

Purpose: to measure whether the **new** exits of the closed −3 skeleton cost, at equal stratum, as much as
those of the current skeleton. Same settings as the enlarged sample of USCITE §8.2: one
single job per position, goal X, mode `indizi`, budget 10⁸ expansions, table
cap 4 096 MiB, archive 2 048 MiB, limit 1 800 s, the other worker options as in
`uscite_01_singoli.sh`. Direct comparison with the 200 exits per stratum of the base at 4 096 MiB of
§8.2.

Only exits that are not exits of the base, chosen at random with the seed 20261120:

| goal | stratum | kind | new population | sample |
|---|---|---|---:|---:|
| W | 15-16 | A | 322 | 50 |
| W | 17-18 | A | 808 | 100 |
| W | 19-20 | A | 283 | 283 (all) |
| W | 21-22 | A | 136 | 136 (all) |
| W | 23-24 | A | 29 | 29 (all) |
| W | 17–22 | B | 42 | 42 (all) |
| B | 15-16 | A | 1 126 | 100 |
| B | 17-18 | A | 741 | 100 |
| B | 19-20 | A | 1 260 | 200 |
| B | 21-22 | A | 190 | 190 (all) |
| B | 23-24 | A | 125 | 125 (all) |
| B | 17–22 | B | 121 | 121 (all) |
| | | | **total** | **1 476** |

List: `_libro_carico/conferma_scheletro.txt` (sha256
`632a8c98c31d546678cdd91c2410f9c4efc5405b36d9fa5c59b1821794c3d58c`), format of `banco.py`.
With 24 jobs in parallel as in §8.2 it is two cluster jobs, like the enlarged sample.

**Decision rule** (fixed before the results):

1. Every `PERDE_INDIZIO` ("loses, according to the hint") is an error of the skeleton: the row is removed (infinite cost) and the
   dynamic programming is redone. More than 2 errors: the recommendation falls.
2. With the unsolved fractions measured on the new exits the exits beyond 10⁸ and
   hard of the closed skeleton are recomputed. The recommendation is confirmed if the expected hard ones stay below
   **half** of those of the base (with the numbers of §8.2 for the base, when available).
3. The W 19–24 strata are complete: the sample is already the work of the proof for 84% of White's exits
   above 18 pieces.

Alternative for White: the 2 097 exits are few; launching them all (≈ 2 100 single jobs)
is at the same time the confirmation and the first real part of the proof.

## 8. How to reproduce

From the copy, Python 3 with numpy, low priority, one process:

```
python3 -I -B tools/libro/scheletri.py prepara --grafo <dama-libro>/_libro/grafo.tsv \
    --cache _libro/grafo_compatto.npz                                   # 1 min
python3 -I -B tools/libro/scheletri.py successori --cache _libro/grafo_compatto.npz \
    --testo _libro/fuori.txt --succ _libro/fuori.npz                    # 32 min, incrementale
U=<dama-uscite>
python3 -I -B tools/libro/scheletri.py confronta --cache _libro/grafo_compatto.npz \
    --succ _libro/fuori.npz --risultati $U/_cluster/uscite/36863/singoli_a.json \
    $U/_cluster/uscite/36874/singoli_b.json --popolazione $U/_libro_carico/uscite.tsv \
    --verifica-base --gilbert papers/gil_ital_book.txt --uscita _libro/confronto.json   # circa un'ora
python3 -I -B tools/libro/scheletri.py dettagli ... --uscita _libro/dettagli.json \
    --elenco _libro/elenco_uscite.tsv                                   # ~20 min
python3 -I -B tools/libro/scheletri.py campione --elenco _libro/elenco_uscite.tsv \
    --seme 20261120 --uscita _libro_carico/conferma_scheletro.txt
python3 -I -B tools/libro/test_scheletri.py
```

Peak memory about 2 GB (the compact graph and the replies outside the book in numpy arrays; the
exits are identified by a 64-bit digest of the FEN, the FENs are regenerated only for the
skeletons whose list is needed). The dynamic programming visits up to 1.75 million
positions (almost the whole book: with many ±1 scores almost every child passes the floor):
3–23 minutes per goal and floor.

Data derived from the book (never in the repository): `_libro/` (compact graph, replies outside the book,
results, list of the exits with FEN for base, minimax18 and closed skeletons), `_libro_carico/`
(sample list).

## Files changed

- `tools/libro/scheletri.py` (new): subcommands `prepara`, `successori`, `confronta`,
  `dettagli`, `campione`, `tabelle`; rules, skeleton, cost model, dynamic programming.
- `tools/libro/test_scheletri.py` (new): capture test against `ref/`, admitted children, skeleton and
  distinct exits with transposition, rules with margin and floor, dynamic programming
  (open, closed, several H), cost per cell, true replies outside the book on the initial position.
- this document.

No change to `libro.py`, `analizza_uscite.py`, the worker, the manager or the verifier.
No commit.

## 9. The confirmation sample (approved and launched)

List `_libro_carico/conferma_scheletro.txt` (7.1), split by goal into
`tools/libro/_carico_uscite/singoli_conferma_{w,b}.txt` (git-ignored). Script
`tools/libro/cluster/scheletri_01_conferma.sh`: it is `uscite_01_singoli.sh` with its own binary names
and 24 jobs in parallel (table cap 4 096 MiB and budget 10⁸ from the list; mode `indizi`,
recommended worker options plus the growing table, archive 2 048 MiB, database 2–10,
every `NON_PERDE` ("does not lose") to the unmodified verifier). Label `scheletri`, node cpu02, 28 cores, 120
minutes, 190 GB.

**Load.** On cpu02 a 24-core job of another user was running: load at start 24.4, at the
end 30–45. Our 24 jobs plus its 24 exceed the 28 cores: the expansions and outcomes do not
depend on it (budget in expansions, the 1 800 s limit never reached: maximum 308 s), the CPU
seconds are indicative (median 2.7 µs per expansion).

**Comparison.** The enlarged sample at 4 096 MiB of the base (USCITE §8.2) does not exist yet. The
comparison is therefore with the rates of the base at **1 024 MiB** (USCITE §3, 40 positions per stratum). The
higher cap helps the new sample (fewer redone expansions, more solved at 10⁸): **the
true difference between the new exits and those of the base is at least the one shown here**, not less.

### 9.1 Job 36946: White half (640 jobs, 64 minutes)

640 jobs, no errors, **397 `NON_PERDE` all `VALIDO` ("valid"), 0 `PERDE_INDIZIO`, 243 unsolved at
10⁸** (all stopped by the expansion budget).

| X | pieces | kind | n | solved at 10⁸ (95% CI) | exp. of the solved q1 / med / q3 | X captures: solved | X does not capture: solved | base 1 024 MiB: solved (n) |
|---|---|---|---:|---|---|---|---|---|
| W | 15-16 | A | 50 | 92% (81–97%) | 6.4·10⁵ / 6.2·10⁶ / 2.7·10⁷ | 18/18 | 28/32 | 98% (40) |
| W | 17-18 | A | 100 | 84% (76–90%) | 8.2·10⁵ / 8.9·10⁶ / 2.9·10⁷ | 42/44 | 42/56 | 98% (40) |
| W | 19-20 | A | 283 (all) | 68% (62–73%) | 2.5·10⁶ / 1.7·10⁷ / 4.0·10⁷ | 137/170 | 55/113 | 90% (40) |
| W | 21-22 | A | 136 (all) | 35% (27–43%) | 5.7·10⁶ / 2.8·10⁷ / 4.5·10⁷ | 28/70 | 19/66 | 75% (40) |
| W | 23-24 | A | 29 (all) | 17% (8–35%) | 2.5·10⁷ / 3.4·10⁷ / 4.6·10⁷ | 2/16 | 3/13 | 30% (40) |
| W | 17-18 | B | 32 (all) | 59% (42–74%) | 3.7·10⁶ / 8.5·10⁶ / 4.3·10⁷ | 2/4 | 17/28 | 95% (40) |
| W | 19-20 | B | 7 (all) | 29% (8–64%) | 9.4·10⁵ / 4.0·10⁷ / 4.0·10⁷ | 1/1 | 1/6 | 88% (40) |
| W | 21-22 | B | 3 (all) | 67% (21–94%) | 1.7·10⁷ / 7.9·10⁷ / 7.9·10⁷ | – | 2/3 | 52% (21) |

What they say:

- **The new exits are much harder** than those of the current skeleton at equal stratum and kind, in
  every stratum: the unsolved fraction is 3–8 times higher (17-18: 16% against 2%; 19-20: 32% against
  10%; 21-22: 65% against 25%), and the solved ones also cost more (median 1.7·10⁷ against 8·10⁵ at
  19-20: about 20 times). The intervals do not touch in strata 17–22.
- «X must capture» stays cheaper (19-20: 81% against 49% solved), as in USCITE §3.4.
- No losses: the closed −3 skeleton holds on the 397 solved (error below 0.8%).
- Why, in one sentence: the dynamic programming looks for the lines in which the opponent has **few
  replies**; they are narrow, tactical lines, and the few exits they leave are difficult positions.
  The cost model, which sees only pieces, kind and capture, could not know it.

The consequences on the bill (re-optimization with these rates) are in 9.3, after the Black half.

### 9.2 Job 36954: Black half (836 jobs, 79 minutes)

Load of cpu02 at start 24.2 (same 24-core job of another user), at the end 19–34.
836 jobs, no errors, **497 `NON_PERDE` all `VALIDO`, 0 `PERDE_INDIZIO`, 339 unsolved at
10⁸** (all stopped by the budget; maximum 354 s per job).

| X | pieces | kind | n | solved at 10⁸ (95% CI) | exp. of the solved q1 / med / q3 | X captures: solved | X does not capture: solved | base 1 024 MiB: solved (n) |
|---|---|---|---:|---|---|---|---|---|
| B | 15-16 | A | 100 | 83% (74–89%) | 5.8·10⁵ / 4.2·10⁶ / 2.2·10⁷ | 41/41 | 42/59 | 100% (40) |
| B | 17-18 | A | 100 | 77% (68–84%) | 1.1·10⁶ / 6.6·10⁶ / 1.8·10⁷ | 53/57 | 24/43 | 95% (40) |
| B | 19-20 | A | 200 | 62% (55–68%) | 2.3·10⁶ / 9.9·10⁶ / 2.6·10⁷ | 80/106 | 43/94 | 98% (40) |
| B | 21-22 | A | 190 (all) | 42% (35–49%) | 9.1·10⁶ / 2.3·10⁷ / 5.5·10⁷ | 53/97 | 27/93 | 90% (40) |
| B | 23-24 | A | 125 (all) | 52% (43–61%) | 1.2·10⁷ / 3.5·10⁷ / 7.7·10⁷ | 45/66 | 20/59 | 72% (40) |
| B | 17-18 | B | 86 (all) | 67% (57–76%) | 9.2·10⁶ / 2.4·10⁷ / 4.3·10⁷ | 10/15 | 48/71 | 98% (40) |
| B | 19-20 | B | 32 (all) | 31% (18–49%) | 1.6·10⁷ / 4.4·10⁷ / 4.6·10⁷ | 1/9 | 9/23 | 90% (40) |
| B | 21-22 | B | 3 (all) | 33% (6–79%) | 2.9·10⁷ | 0/1 | 1/2 | 38% (40) |

Same picture as White, more marked: the unsolved fraction is from 1.7 (23-24) to 19 times (19-20:
38% against 2%) that of the base; 15-16 A, which in the base sample had 0 unsolved out of 40
and which the dynamic programming used most (1 126 exits), has 17 out of 100. The risk pointed out
in 6 came true.

**Decision rule, point 1**: 0 `PERDE_INDIZIO` out of 1 476 jobs (894 solved): no exit to
remove. Point 2 is in 9.3.

### 9.3 The decision rule and the redone dynamic programming

Four variants of the minimum-cost skeleton with floor closed −3 (`scheletri.py conferma`):

- **original**: the one recommended in 7 (model of the base);
- **a, new rates**: the exits that are not exits of the base have the rates of the confirmation
  sample (per goal × stratum × kind, split by capture where both halves have ≥ 15
  measurements; new cells with fewer than 10 measurements: rates of the base); the exits of the base their own;
- **b, pessimistic**: for each cell the 95% upper bound (bootstrap of the mean of the solved,
  Wilson for the fraction beyond 10⁸) in place of the point estimate; rates of the base;
- **ab**: both.

Each chosen skeleton is then **evaluated with the same model**, the best we have: new rates
for the new exits, rates of the base for the others, point estimates. No exit forbidden
(0 `PERDE_INDIZIO`). Base for comparison: 2 191 (White) and 2 811 (Black) exits beyond 10⁸, 597 and 767
hard (model of the base, 1 024 MiB).

| X | variant | exits (A / B) | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | > 20 | in common with the original | measured (unsolved) | expected beyond 10⁸ (CI) | expected hard (CI) | total at H = 10¹¹ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|
| W | original | 2 097 (1 991 / 106) | 491 | 1 059 | 346 | 149 | 52 | 201 | 2 097 | 640 (243) | **414** (279–684) | **113** (28–390) | 1.2·10¹³ |
| W | a | 2 055 (1 962 / 93) | 471 | 895 | 401 | 236 | 52 | 288 | 904 | 333 (155) | 352 (233–650) | 96 (23–370) | 9.8·10¹² |
| W | b | 1 582 (1 508 / 74) | 277 | 640 | 377 | 224 | 64 | 288 | 1 040 | 390 (164) | 393 (276–598) | 107 (28–341) | 1.1·10¹³ |
| W | ab | 1 571 (1 504 / 67) | 280 | 597 | 355 | 280 | 59 | 339 | 860 | 347 (154) | 390 (276–595) | 106 (28–339) | 1.1·10¹³ |
| B | original | 3 912 (3 726 / 186) | 1 355 | 836 | 1 334 | 220 | 167 | 387 | 3 912 | 836 (339) | **1 172** (857–1 609) | **320** (86–917) | 3.3·10¹³ |
| B | a | 4 155 (3 888 / 267) | 739 | 1 184 | 1 102 | 707 | 423 | 1 130 | 744 | 175 (79) | 830 (563–1 357) | 226 (56–774) | 2.3·10¹³ |
| B | b | 3 599 (3 359 / 240) | 555 | 808 | 1 440 | 485 | 311 | 796 | 1 546 | 380 (172) | 1 292 (970–1 690) | 352 (97–963) | 3.6·10¹³ |
| B | ab | 3 362 (3 151 / 211) | 649 | 891 | 878 | 507 | 437 | 944 | 798 | 186 (82) | 913 (656–1 314) | 249 (66–749) | 2.5·10¹³ |

With the model of the base the original skeleton had 147 (White) and 145 (Black) exits beyond 10⁸:
the sample brings them to 414 and 1 172 (2.8 and 8 times). The chosen skeleton does not depend on the cost of
a hard exit here either (between 10¹⁰ and 10¹² at most 61 exits change). In all the variants the
worst X position is −2 or −3.

**What they say:**

- **(a) and (b) move the skeleton a lot, the bill little.** Half or more of the exits change, but the
  expected number of exits beyond 10⁸ stays in the same interval: White 352–414, Black 830–1 292.
  The optimum is flat: there are many nearly equivalent skeletons.
- **The pessimistic one (b) improves nothing** (White 393 against 414, Black 1 292 against 1 172). The
  risk of the strata «free by chance» was real in the single stratum (Black's 15-16), but it does not
  decide the total.
- **Black's variant (a) looks better (830)**, but it has 1 130 exits above 20 pieces instead of
  387 and only 175 of its exits are measured: its advantage lies in the exits that the sample has not
  seen. It is the same kind of extrapolation that the sample has just disproved.

**Decision rule, point 2** (expected hard ones below half of those of the base):

- **White: met, with margin.** 113 (28–390) against 597: 19%. It would still be met even
  if the base measured at 4 096 MiB dropped to 226 hard exits, that is if the higher cap
  solved more than half of its exits beyond 10⁸: unlikely (at 19-20 the base already solves
  90%).
- **Black: met by a narrow margin.** 320 (86–917) against 767: 42%. The different cap favours the
  new exits; if the base at 4 096 MiB dropped below 640 hard exits (−17%), the rule would no longer
  be met. **To be reviewed with the enlarged sample of USCITE §8.2.**

### 9.4 Updated recommendation

(Superseded by section 10, which compares the two skeletons at equal table cap.)

- **White: prove the original closed −3 skeleton** (2 097 exits). It is the most measured (640
  exits, all the new ones at 19–24 pieces), the variants are not better beyond the noise, the rule
  is met with margin. Compared with the base: about 5 times fewer expected exits beyond 10⁸ (414
  against 2 191) and 17 times fewer exits above 20 pieces (201 against 3 489).
- **Black: do not decide yet.** The original skeleton has 2.4 times fewer exits beyond 10⁸ than the
  base (1 172 against 2 811) and 24 times fewer exits above 20 pieces; but the margin on the rule is
  small and the comparison is distorted by the cap. With the §8.2 sample: redo `conferma` with `--grande`
  and apply the rule. If it passes, prove the original; if not, stay on the base or measure
  variant (a).
- The initial estimate («15–20 times fewer hard exits») **does not hold**: the real gain on the difficult
  exits is about 5 times for White and 2–2.5 for Black. The gain on the **counts** (total
  exits, exits above 20 pieces) stays large and is certain.
- Lesson: the dynamic programming chooses the lines with few opponent replies, and
  those have difficult exits. A model that sees only pieces, kind and capture does not know it. Every
  skeleton chosen with a model must be measured on its exits before being used.

### 9.5 The final lists (original closed −3 skeleton)

Measured exits: outcome known. The others: expected with the best model (new rates for the new
exits, those of the base for the others).

| | White | Black |
|---|---:|---:|
| exits of the skeleton | 2 097 | 3 912 |
| measured: solved with a single job | 397 | 497 |
| measured: beyond 10⁸ | 243 | 339 |
| not measured | 1 457 | 3 076 |
| not measured, expected beyond 10⁸ | 174 (95–379) | 834 (598–1 181) |
| **solved with a single job, expected in all** | **≈ 1 680** (1 475–1 760) | **≈ 2 740** (2 390–2 980) |
| **beyond 10⁸, expected in all** | **≈ 417** (338–622) | **≈ 1 173** (937–1 520) |
| above 20 pieces | 201 | 387 |

**The 582 sample exits unsolved at 10⁸** (candidates for the manager) are in
`_libro_carico/candidati_gestore.txt` (name, goal, kind, pieces, FEN; sha256
`83dd770f6e9260af667721b570eddd718fc03620cf63ddf720ff049a59be59b4`; derived from the book, not in the
repository). By pieces:

| X | ≤ 16 | 17-18 | 19-20 | 21-22 | 23-24 | total |
|---|---:|---:|---:|---:|---:|---:|
| W (A / B) | 4 / 0 | 16 / 13 | 91 / 5 | 89 / 1 | 24 / 0 | 243 |
| B (A / B) | 17 / 0 | 23 / 28 | 77 / 22 | 110 / 2 | 60 / 0 | 339 |

### 9.6 Where what was computed

- **Cluster** (label `scheletri`, cpu02): only the single jobs of the sample, 36946 and 36954.
- **Locally** (Python 3.11 with numpy, low priority, one process): everything else, including the
  redone dynamic programming and the evaluation (`scheletri.py conferma`: eight optimizations,
  about 10 minutes in all). The coordinator allowed moving the heavy computations to the cluster;
  it was not needed: this part lasts a few minutes, and checking numpy on the nodes would have required one
  more job in the queue (one job at a time).

Reproduce 9.1–9.5 (U = folder of `dama-uscite`):

```
python3 -I -B tools/libro/scheletri.py conferma \
    --conferma _cluster/scheletri/36946/singoli_conferma_w.json _cluster/scheletri/36954/singoli_conferma_b.json \
    --risultati $U/_cluster/uscite/36863/singoli_a.json $U/_cluster/uscite/36874/singoli_b.json \
    [--grande <json di USCITE §8.2>] --popolazione $U/_libro_carico/uscite.tsv \
    --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
    --uscita _libro/conferma.json --uscita-md _libro/conferma.md --elenco _libro/elenco_conferma.tsv
```

Launch of the jobs (from the root of the copy, Git Bash; `tools/libro/_carico_uscite/liste_singoli`
contains `singoli_conferma_w.txt`, then `singoli_conferma_b.txt`; `paralleli` = 24):

```
SOL_FULLDB=1 SOL_HOST=cpu02 scripts/cluster/sol_job.sh scheletri 28 120 190 \
    tools/libro/cluster/scheletri_01_conferma.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

### 9.7 Ledger of the jobs on the cluster (label `scheletri`, node cpu02)

| Job | Load at start | Cores / min / GB | Content | Outcome |
|---|---|---|---|---|
| 36946 | 24.4 (24-core job of another user) | 28 / 120 / 190 | confirmation sample, White, 640 single jobs, 24 in parallel | complete in 64 min; 397 `VALIDO`, 0 `PERDE_INDIZIO`, 243 unsolved |
| 36954 | 24.2 (same) | 28 / 120 / 190 | confirmation sample, Black, 836 single jobs | complete in 79 min; 497 `VALIDO`, 0 `PERDE_INDIZIO`, 339 unsolved |

## 10. The comparison at equal cap (enlarged sample of the base, job 36984)

The enlarged sample of the **current** skeleton (USCITE §8.2, job 36984 of the other copy: 200
A exits per goal × stratum 17-18, 19-20, 21-22, that is the 40 old ones redone plus 160 new ones,
budget 10⁸, cap 4 096 MiB, same settings as the confirmation sample) has finished. Local
recomputation (`scheletri.py conferma --grande …`, about 10 minutes, no job on the cluster). In the model
of the base the A 17–22 cells are now those at 4 096 MiB (200 measurements, split by capture where possible);
the other cells of the base (≤ 16, 23-24, kind B) stay at 1 024 MiB because they were not redone.

### 10.1 The rates, at equal cap

| X | pieces | kind | current skeleton, 4 096 MiB: solved (n) | minimum-cost skeleton, new exits, 4 096 MiB: solved (n) |
|---|---|---|---|---|
| W | 17-18 | A | 98% (200) | 84% (100) |
| W | 19-20 | A | 98% (200) | 68% (283) |
| W | 21-22 | A | 86% (200) | 35% (136) |
| B | 17-18 | A | 99% (200) | 77% (100) |
| B | 19-20 | A | 96% (200) | 62% (200) |
| B | 21-22 | A | 94% (200) | 42% (190) |

The higher cap also helps the base (W 19-20: from 90% to 98%; W 21-22: from 75% to 86%): at equal cap
the difference between the two populations is **larger** than that of 9.1–9.2, not smaller. The
new exits remain unsolved 6 to 16 times more often in strata 17–22.

### 10.2 The totals at equal cap and the decision rule

Each skeleton is evaluated with the same model: rates at 4 096 MiB of the base for the exits that
are also exits of the base (strata 17–22 A), rates of the confirmation sample for the new exits,
rates at 1 024 MiB for the rest of the base. «Hard» = beyond 10⁸ and not closed by the manager, with the
share of USCITE §5 (8/11 closed), for both.

| X | skeleton | exits | > 20 pieces | solved part, expansions (CI) | **expected beyond 10⁸ (CI)** | expected hard (CI) |
|---|---|---:|---:|---|---|---|
| W | current | 25 501 | 3 489 | 1.5·10¹¹ (0.9–2.2·10¹¹) | **1 125** (548–2 741) | 307 (55–1 562) |
| W | minimum cost closed −3 | 2 097 | 201 | 2.8·10¹⁰ (1.8–3.9·10¹⁰) | **409** (278–643) | 111 (28–366) |
| W | variant a (new rates) | 2 515 | 343 | 2.3·10¹⁰ | 314 (211–532) | 86 (21–303) |
| W | variant b (pessimistic) | 1 593 | 287 | 2.1·10¹⁰ | 405 (295–565) | 110 (29–322) |
| B | current | 64 651 | 9 461 | 3.7·10¹¹ (2.2–5.4·10¹¹) | **2 114** (904–6 703) | 576 (90–3 821) |
| B | minimum cost closed −3 | 3 912 | 387 | 4.9·10¹⁰ (3.1–7.0·10¹⁰) | **1 171** (857–1 603) | 319 (86–914) |
| B | variant a (new rates) | 5 228 | 1 261 | 4.5·10¹⁰ | 753 (519–1 252) | 205 (52–714) |
| B | variant b (pessimistic) | 3 771 | 626 | 4.5·10¹⁰ | 1 224 (883–1 647) | 334 (88–939) |

(Variants a and b are redone with the cells of the base at 4 096 MiB; the «minimum cost
closed −3» skeleton is the sampled one, unchanged.)

**Decision rule, point 2** (expected hard ones of the minimum-cost skeleton below half of those
of the current one, at equal cap):

- **White: met.** 111 against 307: **36%** (with the base at 1 024 MiB it was 19%). The margin
  is narrower but it is there. One piece is still not at equal cap: the cells of the base at 23-24 A and of kind B
  are still at 1 024 MiB (about 210 exits beyond 10⁸ out of 1 125, 58 hard). Even if the higher cap
  halved them, the base would drop to about 280 hard and the minimum cost would stay at 40%.
- **Black: not met.** 319 against 576: **55%**. The piece not at equal cap weighs against the
  minimum-cost skeleton: the base has 1 086 exits at 23-24 A and 3 762 of kind B still evaluated at
  1 024 MiB (about 540 of the 2 114 beyond 10⁸, 147 hard); if the higher cap improves them as it improved
  strata 17–22, the base drops further and the ratio rises. **The recommendation for Black
  falls.**
- Black's variant a (753, 36%) would meet the rule, but only 148 of its 5 228 exits
  are measured and it has 1 261 exits above 20 pieces: it is the extrapolation that the sample disproved
  once. I do not recommend it without its own confirmation sample (its new exits at 19–24
  pieces), which was not launched.

### 10.3 What the pilot test of the manager says about the two populations

Data from the coordinator and from USCITE §8.11 and §9 (jobs 36957 and 36962, 100–200 minutes per target).
The stalls are a defect of the manager under repair: they count as **open**.

| | current skeleton | minimum-cost skeleton |
|---|---|---|
| targets finished | 20 | 11 |
| closed (`NON_PERDE`, `VALIDO`) | 16 (80%, CI 58–92%) | 8 (73%, CI 43–90%) |
| open (stalled + moving at 200 min) | 3 + 1 | 2 + 1 |
| expansions of the closed | median ~9·10⁸, mean 8.8·10⁹, maximum 7.2·10¹⁰ | 2.1·10⁹, 1.6·10¹⁰, 6.2·10¹⁰ and five in 3–59 minutes |

What these numbers **can** say:

- neither of the two populations is a wall for the manager: three quarters or more of the exits beyond 10⁸
  close, in both;
- no loss in either (24 closures, all `NON_PERDE`).

What they **cannot** say:

- **whether the hard exits of the minimum-cost skeleton close less often**: 16/20 against 8/11
  cannot be distinguished (Fisher's exact test p = 0.68; the intervals overlap almost
  entirely). To see a difference of 20 points about a hundred targets per side would be needed;
- **whether they cost more when they close**: two of the three known expansions of the minimum-cost
  skeleton are between 10¹⁰ and 10¹¹, above the median of the current one (~9·10⁸) but within its tail (four
  out of sixteen between 7·10⁹ and 7·10¹⁰); with 3 known values and 5 known only by duration it cannot be said;
- how much the open ones cost, in either;
- moreover the two queues are not comparable piece by piece: that of the current one was chosen among the
  exits unsolved **at 1 024 MiB** (some would be solved at 4 096: a somewhat easier
  population) and weighted towards White at 21–24 pieces; that of the minimum cost among those unsolved at 4 096 MiB,
  in all bands.

Consequence: **the manager does not change the decision**. There is no proof of a difference in the cost per
hard exit, so the comparison stays that of the number of exits beyond 10⁸ (10.2). With the same
closing share for both (24/31 = 77%, CI 60–89%) about 260
exits of the current one remain open after the manager against 95 of the minimum cost for White, 490 against 270 for Black: the same
ratio as in 10.2. If the hard exits of the minimum-cost skeleton were also more expensive for the
manager, White's advantage would shrink further: it is the next datum to look at (the other 7
targets of the queue of USCITE §9).

### 10.4 Decision and final lists

- **White: prove the minimum-cost skeleton closed −3** (2 097 exits, 201 above 20 pieces,
  no X position below −3).
- **Black: stay on the current skeleton** (64 651 exits). Black's minimum-cost skeleton has
  1.8 times fewer exits beyond 10⁸ in point estimate, but it does not pass the rule fixed beforehand, and the
  piece of the comparison not yet at equal cap goes against it.

| | White, minimum cost closed −3 | Black, current skeleton |
|---|---:|---:|
| exits | 2 097 | 64 651 |
| already measured: solved / beyond 10⁸ | 397 / 243 (confirmation sample) | in the samples of the other copy |
| **solved with a single job, expected** | **≈ 1 685** (1 516–1 760) | **≈ 62 540** (57 950–63 750) |
| **beyond 10⁸, expected** | **≈ 412** (337–581) = 243 known + 169 (94–338) | **≈ 2 114** (904–6 703) |
| of which still open after the manager (77% close) | ≈ 95 | ≈ 490 |
| candidates already known for the manager | 243 (White rows of `_libro_carico/candidati_gestore.txt`) | list of the other copy |

(The 339 Black exits unsolved in the confirmation sample belong to Black's minimum-cost
skeleton, which is not being proved: they stay in `candidati_gestore.txt` only as data of the pilot
test.)

Reproduce:

```
python3 -I -B tools/libro/scheletri.py conferma \
    --conferma _cluster/scheletri/36946/singoli_conferma_w.json _cluster/scheletri/36954/singoli_conferma_b.json \
    --risultati $U/_cluster/uscite/36863/singoli_a.json $U/_cluster/uscite/36874/singoli_b.json \
    --grande $U/_cluster/uscite/36984/grande_W.json $U/_cluster/uscite/36984/grande_B.json \
    --popolazione $U/_libro_carico/uscite.tsv --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
    --uscita _libro/conferma4096.json --uscita-md _libro/conferma4096.md
```

With `--grande` the «original» variant stays the sampled skeleton (model of the base at 1 024
MiB, to reproduce it); the other variants and the evaluation use the cells at 4 096 MiB. The reader of the
results recognizes the names `GA…`/`GN…` of the enlarged sample (all of kind A).
