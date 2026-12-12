> English translation of docs/USCITE_DAL_LIBRO.md as of commit a6b02e4. The Italian original is the authoritative text.

# The book exits: how much it costs to prove where the book ends

Ledger of the «uscite» work (copy `libro/uscite`, 16 November 2026). Follows
`docs/LIBRO_COME_GUIDA.md`, section 3.1. The book never enters a proof: here it serves only to
choose which positions to measure.

## The question

The «proof skeleton» of goal X («X does not lose») follows the book: at X's nodes the best child
for X, at the opponent's nodes all legal replies. The skeleton exits the book at
26 121 points for White and 66 377 for Black. 95% of them are opponent replies that the book
has not analysed.

The hypothesis to check: «a reply outside the book is usually a worse move, so
proving "X does not lose" after it costs much less than on a book position with the
same pieces». So far all measurements were on positions along the book lines, never on the
exits.

## In short

- **Yes, an exit costs less, but it is not free.** A position after a reply outside the book
  costs less than its sister in the book with the same pieces in 9 strata out of 10 (probability that it costs
  less 0.64–0.83). It closes with 10⁸ expansions in 90–100% of cases up to 22 pieces, against
  48–78% of the controls; the median is about 10 times lower (intervals from 2 to over 100). At
  21–22 pieces the median is still a few million expansions. The gain is worth two–four pieces.
- **The exits where X has no book move (5%) are not cheaper** than the controls.
- **The skeleton is never wrong in the sample**: 0 `PERDE_INDIZIO` ("loses, according to the hint") out of 1 207 single jobs
  (378 A exits and 293 B solved) and out of 13 manager closures. Error below 0.8% among the solvable
  exits; on the unsolved ones it is not known.
- **What predicts the cost**: the pieces, and «X must capture immediately» (half of the exits, costs
  less). The book score of the parent and the material predict nothing.
- **The bill for the whole skeleton.** 92–95% of the exits (≈ 23 400 out of 25 500 for White,
  ≈ 61 700 out of 64 700 for Black) close with single jobs: ≈ 2 and ≈ 5 node-hours. Of the
  rest, the manager closes about three quarters with 10⁸–2·10⁹ expansions each: a few tens
  of node-hours (interval 3–260). **There remain ≈ 600 White exits and ≈ 800 Black exits (intervals
  90–2 900 and 100–5 800) that 11 minutes of manager do not close: cost unknown, at least 6·10⁹
  each.** The total for the skeleton is therefore at least ≈ 10¹² expansions per goal plus an
  unknown part, which decides everything.
- Jobs 36863, 36874 (single), 36883, 36897, 36904 (manager); the last two on a node saturated
  by others (load ~800): their unclosed ones are not comparable.

## 1. The population of exits

`libro.py uscite` redoes the skeleton of `esaurimento` (same visit, same choice) and writes each
exit with the reference generator `ref/`. The arc counts coincide with those of
LIBRO_COME_GUIDA (24 827 and 62 615 replies outside the book; 1 294 and 3 762 positions of X without
a book move).

Three kinds of position, all with X to move and goal X:

- **A**: the position **after** an opponent reply that is not in the book;
- **B**: a book position in which X has no book move (a book leaf);
- **C** (control): a book position in the skeleton, reached with an opponent reply
  that is in the book, from an opponent node that also has at least one exit. It is the
  «sister» of an exit: the only difference is whether the reply was in the book or not.

**Distinct positions** are counted (the same exit reached from two parents is proved only
once). Arcs are slightly more (multiplicity 1.02–1.03).

**Strata by pieces** of the position to prove (after the reply). Odd counts go with the
following even one: «19-20» contains the positions with 19 and 20 pieces. Positions with at most 10
pieces are in the database: zero cost. 11–14 pieces in a single stratum.

| goal | pieces | A positions (arcs) | B | C |
|---|---|---:|---:|---:|
| W | ≤ 10 | 0 | 0 | 0 |
| W | 11-14 | 238 (241) | 46 | 1 |
| W | 15-16 | 1 903 (1 931) | 304 | 29 |
| W | 17-18 | 10 256 (10 569) | 607 | 1 409 |
| W | 19-20 | 8 342 (8 537) | 316 | 2 036 |
| W | 21-22 | 3 363 (3 441) | 21 | 1 098 |
| W | 23-24 | 105 (108) | 0 | 62 |
| W | total | 24 207 (24 827) | 1 294 | 4 635 |
| B | ≤ 10 | 204 (211) | 12 | 31 |
| B | 11-14 | 2 056 (2 101) | 131 | 222 |
| B | 15-16 | 5 099 (5 195) | 630 | 281 |
| B | 17-18 | 19 245 (19 777) | 2 206 | 2 352 |
| B | 19-20 | 24 965 (25 655) | 642 | 5 998 |
| B | 21-22 | 8 234 (8 544) | 125 | 2 761 |
| B | 23-24 | 1 086 (1 132) | 16 | 488 |
| B | total | 60 889 (62 615) | 3 762 | 12 133 |

Zero-cost features, on the whole population:

| | A, White | A, Black | C, White | C, Black |
|---|---:|---:|---:|---:|
| X must capture immediately | 52% | 53% | 28% | 27% |
| X has a single legal move | 42% | 43% | | |
| the opponent's reply was a capture | 1.8% | 2.1% | | |
| material (pieces) in favour of X | 6.3% | 6.0% | 1.9% | 2.6% |
| material against X | 1.4% | 2.2% | 2.0% | 2.3% |

Reading: half of the replies outside the book offer a piece (X is forced to capture), almost
always as an exchange: after the reply the material is level in 92% of cases. A reply outside the
book is therefore not usually a move that loses material; it is more often a move that forces an
exchange.

## 2. The sample and the measurement

**Sample** (`libro.py campione-uscite --seme 20261116`, sha256 of the list
`a842584892500b9c0b1fc45d66119e99b7066027be3582b347a736dd23399919`): for each goal × stratum ×
kind, 40 positions taken at random without repetition (20 in the 11-14 stratum; all if the stratum has
fewer). 1 207 jobs. The list is regenerated with

```
python3 -I -B tools/libro/libro.py uscite --grafo _libro/grafo.tsv --uscita _libro_carico/uscite.tsv
python3 -I -B tools/libro/libro.py campione-uscite --popolazione _libro_carico/uscite.tsv \
    --seme 20261116 --uscita _libro_carico/campione.txt
```

(`_libro/grafo.tsv` is the one of LIBRO_COME_GUIDA; data derived from the book, never in the repository.)

**Single job**: one job per position, goal X, mode `indizi`, database 2–10, recommended
options of laboratory 1 plus `--lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000`,
table cap 1 024 MiB (as in `libro_01_affidabilita.sh`), archive 2 048 MiB, budget
10⁸ expansions (time limit 1 800 s, never reached unless stated). Outcomes: `NON_PERDE` ("does not lose") with
certificate checked `VALIDO` ("valid") by the unmodified verifier; `PERDE_INDIZIO` (X loses if the
database labels are right); unsolved. Script `tools/libro/cluster/uscite_01_singoli.sh`,
tables `tools/libro/analizza_uscite.py`.

**Manager** (section 5): on the 19–22-piece positions that the single job does not solve, the
recommended configuration of `CATENA_UNICA.md` §5 (copy `dama-insieme`): `--catena 0`, growing
table, without `--catena-unica` and without `--libro`; 28 cores, 11 minutes per target. Script
`tools/libro/cluster/uscite_02_gestore.sh`.

The node load is recorded for each job; the conclusions use only outcomes, expansions and
CPU seconds.


## 3. Single jobs (jobs 36863 and 36874)

Job **36863** (strata 19-20 and 21-22, 461 jobs, 23 minutes) and **36874** (the other strata,
746 jobs, 25 minutes), cpu04, 28 cores. Load at start **24 and 26**: there were already 4
jobs of others on the node. The CPU seconds are therefore indicative and probably inflated (median 2.7 µs
per expansion); expansions and outcomes are not.

**1 207 jobs, no errors, 917 `NON_PERDE` all `VALIDO`, 0 `PERDE_INDIZIO`, 290 unsolved
at 10⁸.**

### 3.1 By stratum

Solved and cost. «median over all»: the unsolved count as «more than 10⁸»; 95% intervals
(Wilson for fractions, bootstrap for medians).

| X | pieces | kind | n | solved | exp. of the solved q1 / median / q3 | median over all (95% CI) |
|---|---|---|---:|---|---|---|
| W | 11-14 | A | 20 | 20 (100%) | 1.7·10⁴ / 1.1·10⁵ / 1.7·10⁵ | 1.1·10⁵ |
| W | 11-14 | B | 20 | 19 (95%) | 1.6·10⁵ / 7.9·10⁵ / 2.0·10⁶ | 9.5·10⁵ |
| W | 11-14 | C | 1 (all) | 1 | 2.4·10⁷ | 2.4·10⁷ |
| W | 15-16 | A | 40 | 39 (98%) | 3.6·10⁴ / 4.0·10⁵ / 3.5·10⁶ | 5.0·10⁵ (1.3·10⁵ – 2.0·10⁶) |
| W | 15-16 | B | 40 | 39 (98%) | 2.1·10⁵ / 2.1·10⁶ / 6.5·10⁶ | 2.2·10⁶ (1.1·10⁶ – 3.6·10⁶) |
| W | 15-16 | C | 29 (all) | 26 (90%) | 1.6·10⁶ / 3.9·10⁶ / 1.5·10⁷ | 6.4·10⁶ (2.7·10⁶ – 1.5·10⁷) |
| W | 17-18 | A | 40 | 39 (98%) | 4.3·10⁴ / 9.4·10⁵ / 2.8·10⁶ | 9.4·10⁵ (2.4·10⁵ – 2.2·10⁶) |
| W | 17-18 | B | 40 | 38 (95%) | 6.9·10⁵ / 2.5·10⁶ / 1.1·10⁷ | 2.6·10⁶ (1.2·10⁶ – 9.1·10⁶) |
| W | 17-18 | C | 40 | 27 (68%) | 2.9·10⁶ / 5.9·10⁶ / 1.4·10⁷ | 1.4·10⁷ (7.2·10⁶ – 6.2·10⁷) |
| W | 19-20 | A | 40 | 36 (90%) | 8.6·10⁴ / 8.0·10⁵ / 3.2·10⁶ | 9.8·10⁵ (3.3·10⁵ – 2.3·10⁶) |
| W | 19-20 | B | 40 | 35 (88%) | 1.1·10⁶ / 2.0·10⁶ / 9.2·10⁶ | 2.3·10⁶ (1.6·10⁶ – 9.2·10⁶) |
| W | 19-20 | C | 40 | 26 (65%) | 1.4·10⁶ / 3.3·10⁶ / 1.7·10⁷ | 1.7·10⁷ (4.8·10⁶ – > 10⁸) |
| W | 21-22 | A | 40 | 30 (75%) | 5.6·10⁵ / 2.8·10⁶ / 9.8·10⁶ | 8.4·10⁶ (2.3·10⁶ – 2.6·10⁷) |
| W | 21-22 | B | 21 (all) | 11 (52%) | 3.0·10⁶ / 1.1·10⁷ / 2.5·10⁷ | 4.9·10⁷ (1.2·10⁷ – > 10⁸) |
| W | 21-22 | C | 40 | 26 (65%) | 3.6·10⁶ / 1.0·10⁷ / 1.9·10⁷ | 2.3·10⁷ (1.1·10⁷ – > 10⁸) |
| W | 23-24 | A | 40 | 12 (30%) | 2.0·10⁶ / 1.1·10⁷ / 2.2·10⁷ | > 10⁸ |
| W | 23-24 | C | 40 | 1 (2%) | 3.7·10⁷ | > 10⁸ |
| B | 11-14 | A | 20 | 20 (100%) | 3 / 380 / 6.6·10³ | 380 |
| B | 11-14 | B | 20 | 20 (100%) | 1.1·10⁴ / 1.1·10⁵ / 7.1·10⁵ | 1.1·10⁵ |
| B | 11-14 | C | 20 | 20 (100%) | 3 / 253 / 1.2·10⁴ | 253 |
| B | 15-16 | A | 40 | 40 (100%) | 2.5·10⁴ / 2.8·10⁵ / 1.5·10⁶ | 2.8·10⁵ (1.1·10⁵ – 1.0·10⁶) |
| B | 15-16 | B | 40 | 38 (95%) | 2.0·10⁵ / 1.2·10⁶ / 2.7·10⁶ | 1.2·10⁶ (8.2·10⁵ – 2.3·10⁶) |
| B | 15-16 | C | 40 | 36 (90%) | 3.3·10⁵ / 2.2·10⁶ / 8.2·10⁶ | 2.5·10⁶ (1.2·10⁶ – 6.4·10⁶) |
| B | 17-18 | A | 40 | 38 (95%) | 1.2·10⁵ / 7.2·10⁵ / 1.8·10⁶ | 8.6·10⁵ (2.7·10⁵ – 1.6·10⁶) |
| B | 17-18 | B | 40 | 39 (98%) | 4.4·10⁵ / 1.8·10⁶ / 5.7·10⁶ | 1.9·10⁶ (1.1·10⁶ – 3.8·10⁶) |
| B | 17-18 | C | 40 | 31 (78%) | 1.1·10⁶ / 3.7·10⁶ / 1.2·10⁷ | 9.3·10⁶ (3.1·10⁶ – 1.5·10⁷) |
| B | 19-20 | A | 40 | 39 (98%) | 1.4·10⁵ / 6.7·10⁵ / 4.0·10⁶ | 7.7·10⁵ (3.5·10⁵ – 1.5·10⁶) |
| B | 19-20 | B | 40 | 36 (90%) | 8.2·10⁵ / 3.9·10⁶ / 1.4·10⁷ | 5.3·10⁶ (2.9·10⁶ – 1.2·10⁷) |
| B | 19-20 | C | 40 | 27 (68%) | 6.4·10⁵ / 2.0·10⁶ / 5.6·10⁶ | 5.6·10⁶ (2.1·10⁶ – 4.8·10⁷) |
| B | 21-22 | A | 40 | 36 (90%) | 6.6·10⁵ / 2.4·10⁶ / 1.1·10⁷ | 3.1·10⁶ (1.6·10⁶ – 1.0·10⁷) |
| B | 21-22 | B | 40 | 15 (38%) | 3.7·10⁶ / 6.3·10⁶ / 1.2·10⁷ | > 10⁸ (3.2·10⁷ – > 10⁸) |
| B | 21-22 | C | 40 | 19 (48%) | 5.7·10⁵ / 5.2·10⁶ / 1.7·10⁷ | > 10⁸ (1.7·10⁷ – > 10⁸) |
| B | 23-24 | A | 40 | 29 (72%) | 3.9·10⁶ / 8.6·10⁶ / 1.9·10⁷ | 1.7·10⁷ (8.3·10⁶ – 2.9·10⁷) |
| B | 23-24 | B | 16 (all) | 3 (19%) | 9.3·10⁶ / 1.3·10⁷ / 1.9·10⁷ | > 10⁸ |
| B | 23-24 | C | 40 | 6 (15%) | 2.8·10⁶ / 1.3·10⁷ / 2.5·10⁷ | > 10⁸ |

### 3.2 Exit against control

P = probability that an exit taken at random costs less than a control taken at random from the same
stratum (two unsolved count as half); 0.5 = no difference. The ratio of the medians often has
only a lower bound, because the median of the control is above the budget.

| X | pieces | A: P (95% CI) | A: ratio of medians C/A (95% CI) | B: P (95% CI) |
|---|---|---|---|---|
| W | 15-16 | **0.73** (0.61 – 0.85) | 13 (2 – 75) | 0.65 (0.51 – 0.78) |
| W | 17-18 | **0.83** (0.73 – 0.91) | 15 (5 – 115) | **0.72** (0.61 – 0.83) |
| W | 19-20 | **0.77** (0.67 – 0.87) | 18 (4 – ∞) | **0.67** (0.55 – 0.78) |
| W | 21-22 | 0.62 (0.49 – 0.75) | 2.8 (0.6 – ∞) | 0.42 (0.29 – 0.58) |
| W | 23-24 | **0.64** (0.57 – 0.71) | undefined (30% against 2% solved) | – |
| B | 11-14 | 0.52 (0.34 – 0.71) | ≈ 1 (both a few hundred expansions) | 0.27 (0.11 – 0.44) |
| B | 15-16 | **0.73** (0.61 – 0.83) | 9 (2.6 – 30) | 0.58 (0.46 – 0.69) |
| B | 17-18 | **0.79** (0.68 – 0.88) | 11 (3.3 – 41) | **0.70** (0.58 – 0.81) |
| B | 19-20 | **0.75** (0.65 – 0.85) | 7 (2.3 – 120) | 0.58 (0.45 – 0.70) |
| B | 21-22 | **0.74** (0.62 – 0.85) | > 32 (2.6 – ∞) | 0.44 (0.33 – 0.56) |
| B | 23-24 | **0.79** (0.70 – 0.88) | undefined (72% against 15% solved) | 0.52 (0.42 – 0.64) |

(W 11-14: a single control in the population, no comparison.)

What they say:

- **Yes: a reply outside the book costs less than its sister in the book.** In 9 strata out of 10
  with a comparison the A exit is clearly cheaper (P 0.64–0.83, interval above 0.5).
  In the one remaining (W 21-22) it goes in the same direction, but with 40 + 40 positions it cannot be
  distinguished from chance. At 11-14 pieces (Black) both cost almost nothing.
- **By how much: about an order of magnitude on the median** (ratios 7–18 where defined;
  intervals from 2 to over 100). A precise number cannot be given: the median of the controls at 19+
  pieces is near or above the budget, so the ratio has a lower bound (2–4) and often
  no upper bound. In solved fraction the difference is more readable: 90–100% of the
  exits against 65–78% of the controls at 17–20 pieces; 72% against 15% (Black) and 30% against 2%
  (White) at 23–24 pieces.
- **But an exit is not free.** At 19–22 pieces the median of an A exit is still 10⁶–10⁷
  expansions, and one in ten (one in four for White at 21-22) does not close at 10⁸. The
  saving moves the wall by about two–four pieces, it does not remove it: an exit at 21-22 costs
  more or less as much as a control at 17-18.
- **The positions of X without a book move (B) are not cheaper** than the controls, except
  slightly at 17–20 pieces; at 21–24 pieces they are as expensive or more (19–52% solved). The book stops there
  because the line is difficult, not because the opponent made a mistake. They are 5% of the exits.

### 3.3 How often the skeleton is wrong

**Never, in the sample.** No `PERDE_INDIZIO` out of 1 207 jobs: 0 out of 378 solved A exits and 0 out of
293 solved B exits (plus 0 out of 246 solved controls). With 378 solved A exits the error rate of the
book's choice for X among the solvable exits is below 0.8% (95% upper bound,
«rule of three»); per stratum, with 30–40 solved, below 7–10%.

What is not known: on the unsolved exits (62 A and 64 B in the sample) there is no outcome. If the
skeleton is wrong, it is more likely wrong there: in LIBRO_COME_GUIDA the losses cost
10 times the non-losses at the median. The sample does not exclude it.

### 3.4 What predicts the cost of an exit

Rank correlation (Spearman) between the cost of the A exits (unsolved at the bottom, tied)
and zero-cost features, within each stratum (n = 40). With n = 40 a value below
±0.31 cannot be distinguished from zero.

| X | pieces | parent score (seen from X) | material of X | X must capture | moves of X |
|---|---|---:|---:|---:|---:|
| W | 15-16 | −0.13 | – | −0.31 | +0.33 |
| W | 17-18 | +0.14 | −0.13 | −0.32 | +0.19 |
| W | 19-20 | −0.03 | −0.05 | −0.30 | +0.28 |
| W | 21-22 | +0.26 | −0.34 | −0.17 | +0.20 |
| W | 23-24 | +0.12 | +0.15 | −0.31 | +0.25 |
| B | 15-16 | −0.27 | −0.33 | −0.64 | +0.58 |
| B | 17-18 | −0.12 | −0.08 | +0.10 | +0.05 |
| B | 19-20 | −0.32 | +0.11 | −0.34 | +0.35 |
| B | 21-22 | +0.32 | +0.35 | −0.33 | +0.38 |
| B | 23-24 | −0.33 | −0.07 | −0.31 | +0.22 |

- **The number of pieces** is the strong predictor (table 3.1): the median grows by about an
  order of magnitude between 17-18 and 23-24, and at 23-24 a large part does not close.
- **«X must capture immediately»** (half of the exits) is the only feature with a stable sign:
  it costs less (about −0.3 in 8 strata out of 10). It is consistent: the reply outside the book often offers
  an exchange, and the forced exchange removes pieces and choices. The «moves of X» say the same thing.
- **The book score of the parent does not predict the cost**: the sign changes from stratum to
  stratum, never beyond ±0.33. The **material** after the reply is level in 92% of cases and predicts
  nothing. The replies that are themselves a capture are 2%: too few to say anything.
- Practical use: to order the exits (the cheap ones first) pieces and «forced capture» are enough; the
  Kingsrow score adds no information on the cost.

## 4. How much the whole skeleton costs

The skeleton of X is proved when each of its exits (A and B) is proved: the book positions
inside the skeleton close by themselves, by composition, once the exits below
them are closed. The C controls do not enter the bill.

Method: for each stratum, population × sample mean. The exits split into two parts:

- **solved part**: the exits that a single job closes within 10⁸ expansions. Their cost
  is measured; the estimate is population × (sum of the expansions of the solved / n).
- **open part**: the exits beyond 10⁸. Of these it is only known that they cost more than 10⁸ in a single
  job. Their number is estimated (unsolved fraction × population).

Node-hours = expansions × 2.7 µs / 28 cores. The 2.7 µs are the median measured on a shared
node (load 24–26 from other jobs): probably 20–30% more than the true value. The expansions
are the reliable number.

### 4.1 White does not lose (25 501 distinct exits)

| pieces | exits (A + B) | solved in the single job | expansions of the solved part (95% CI) | node-hours | exits beyond 10⁸ (95% CI) |
|---|---:|---|---|---|---|
| 11-14 | 284 | 39/40 | 3.1·10⁸ | 0.01 | 2 (0 – 50) |
| 15-16 | 2 207 | 78/80 | 6.8·10⁹ | 0.2 | 56 (9 – 280) |
| 17-18 | 10 863 | 77/80 | 3.5·10¹⁰ | 0.9 | 290 (50 – 1 400) |
| 19-20 | 8 658 | 71/80 | 2.4·10¹⁰ | 0.6 | 870 (350 – 2 000) |
| 21-22 | 3 384 | 41/61 | 2.2·10¹⁰ | 0.6 | 850 (480 – 1 370) |
| 23-24 | 105 | 12/40 | 4.6·10⁸ | 0.01 | 74 (57 – 86) |
| **total** | **25 501** | | **8.8·10¹⁰ (4.4 – 14·10¹⁰)** | **2.3 (1.2 – 3.7)** | **2 100 (950 – 5 200)** |

### 4.2 Black does not lose (64 651 distinct exits)

| pieces | exits (A + B) | solved in the single job | expansions of the solved part (95% CI) | node-hours | exits beyond 10⁸ (95% CI) |
|---|---:|---|---|---|---|
| ≤ 10 | 216 | database | 0 | 0 | 0 |
| 11-14 | 2 187 | 40/40 | 2.3·10⁹ | 0.06 | 0 (0 – 350) |
| 15-16 | 5 729 | 78/80 | 1.3·10¹⁰ | 0.35 | 32 (9 – 550) |
| 17-18 | 21 451 | 77/80 | 3.7·10¹⁰ | 1.0 | 1 000 (280 – 3 500) |
| 19-20 | 25 607 | 75/80 | 5.8·10¹⁰ | 1.5 | 690 (140 – 3 400) |
| 21-22 | 8 359 | 51/80 | 7.1·10¹⁰ | 1.9 | 900 (390 – 2 000) |
| 23-24 | 1 102 | 32/56 | 1.0·10¹⁰ | 0.27 | 310 (180 – 480) |
| **total** | **64 651** | | **1.9·10¹¹ (1.1 – 3.0·10¹¹)** | **5.1 (2.8 – 7.9)** | **2 950 (990 – 10 200)** |

(The intervals of the totals are the sum of the extremes of the strata: conservative.)

### 4.3 What it means

- **92–95% of the exits are within reach today**: about 23 400 out of 25 500 for White and
  61 700 out of 64 700 for Black close with a single job of 10⁸ expansions, with
  certificate. All together they cost a few node-hours: about **2 node-hours for White and 5 for
  Black** (intervals 1–4 and 3–8). That is little.
- **The real bill lies in the other 2 100 (White) and 2 950 (Black) exits**, with wide intervals
  (950–5 200 and 1 000–10 000): they are mostly at 17–22 pieces, plus almost all those at 23–24. Of
  these it is only known that they cost more than 10⁸ each. **Lower bound of the total:
  3.0·10¹¹ expansions (White) and 4.9·10¹¹ (Black), that is at least 8 and 13 node-hours. Above, unknown.**
- How much these open exits cost only the manager can tell (section 5).
- The per-stratum estimates rest on 40 positions: the open part of a stratum with 1–4
  unsolved out of 40 has an interval of a factor 5–20. To narrow it, more positions are needed precisely
  in the strata where the unsolved fraction is small but the population large (17–20 pieces,
  30 000–45 000 exits): 200 positions per stratum would give an interval of about a factor 2.

## 5. The manager on the positions that the single job does not close (jobs 36883, 36897, 36904)

**Targets**: among the unsolved at 10⁸ of strata 19-20 and 21-22, per goal 6 A exits and 6
C controls taken at random (seed 20261116, `analizza_uscite.py --bersagli-gestore`), alternating the
strata. For Black the unsolved A exits were only 5: all of them. 23 targets, exits and controls
alternated in the same job. Recommended configuration of CATENA_UNICA §5 (`--catena 0`,
growing table, B0 = 10⁶, maximum budget 256 B0, `--memoria-gb 160`, 28 processes), without
`--catena-unica` and without `--libro`. 11 minutes per target.

**Load**: job 36883 normal (load 17–31 from other jobs, a peak of 564 for a few
minutes); **36897 and 36904 on a node with load 780–840** (a job of others saturated cpu04
for their whole duration). In those two jobs the manager made far fewer expansions in 11
minutes (1.3–3·10⁹ instead of 5–7·10⁹ for the unclosed ones). Hence: whoever closes, closes with the
stated expansions (reliable number); whoever does not close in 36897/36904 does **not** tell how much it
would cost on a free node.

| target | stratum | job | outcome | expansions | jobs |
|---|---|---|---|---:|---:|
| AW_21_22_16 | W 21-22, exit | 36883 | **NON_PERDE** `VALIDO` | 7.1·10⁸ | 191 |
| AW_19_20_23 | W 19-20, exit | 36883 | **NON_PERDE** `VALIDO` | 5.5·10⁸ | 90 |
| AW_21_22_35 | W 21-22, exit | 36883 | not closed | > 6.0·10⁹ | 439 |
| AW_19_20_13 | W 19-20, exit | 36883 | **NON_PERDE** `VALIDO` | 5.2·10⁸ | 229 |
| AW_21_22_36 | W 21-22, exit | 36897* | **NON_PERDE** `VALIDO` | 1.7·10⁸ | 51 |
| AW_19_20_28 | W 19-20, exit | 36897* | not closed | > 2.9·10⁹ | 73 |
| AB_21_22_12 | B 21-22, exit | 36897* | **NON_PERDE** `VALIDO` | 2.2·10⁹ | 180 |
| AB_19_20_05 | B 19-20, exit | 36897* | **NON_PERDE** `VALIDO` | 7.7·10⁷ | 8 |
| AB_21_22_33 | B 21-22, exit | 36904* | **NON_PERDE** `VALIDO` | 1.0·10⁸ | 35 |
| AB_21_22_10 | B 21-22, exit | 36904* | not closed | > 1.3·10⁸ | 8 |
| AB_21_22_38 | B 21-22, exit | 36904* | **NON_PERDE** `VALIDO` | 6.8·10⁸ | 73 |
| CW_21_22_39 | W 21-22, control | 36883 | **NON_PERDE** `VALIDO` | 3.0·10⁹ | 216 |
| CW_19_20_32 | W 19-20, control | 36883 | not closed | > 5.1·10⁹ | 291 |
| CW_21_22_31 | W 21-22, control | 36883 | not closed | > 6.9·10⁹ | 413 |
| CW_19_20_22 | W 19-20, control | 36883 | **NON_PERDE** `VALIDO` | 1.0·10⁹ | 245 |
| CW_21_22_01 | W 21-22, control | 36897* | not closed | > 1.6·10⁹ | 69 |
| CW_19_20_34 | W 19-20, control | 36897* | not closed | > 1.3·10⁹ | 196 |
| CB_21_22_12 | B 21-22, control | 36897* | not closed | > 1.3·10⁸ | 9 |
| CB_19_20_02 | B 19-20, control | 36897* | **NON_PERDE** `VALIDO` | 2.2·10⁹ | 253 |
| CB_21_22_34 | B 21-22, control | 36904* | not closed | > 3.0·10⁹ | 69 |
| CB_19_20_09 | B 19-20, control | 36904* | **NON_PERDE** `VALIDO` | 5.2·10⁸ | 160 |
| CB_21_22_03 | B 21-22, control | 36904* | not closed | > 1.7·10⁹ | 168 |
| CB_19_20_16 | B 19-20, control | 36904* | **NON_PERDE** `VALIDO` | 1.7·10⁹ | 266 |

(* node with load 780–840. No losses: all the closed ones are `NON_PERDE`, certificate
`VALIDO` in the folder with the closure only. Two unclosed ones, AB_21_22_10 and CB_21_22_12,
made 8–9 jobs with 96% of the slots idle: the manager was waiting for a single long job, on the saturated
node.)

What they say:

- **Exits: 8 closed out of 11** (73%, 95% CI 43–90%), with 0.8–22·10⁸ expansions, median
  5.4·10⁸, mean 6.3·10⁸ (bootstrap CI 2.7–11·10⁸). **Controls: 5 out of 12** (42%, CI 19–68%), with
  5–30·10⁸, median 1.7·10⁹. Same direction as the single jobs: even among the «hard» positions
  the exit closes more often and with less work, but with 11 + 12 cases the difference is not
  proved (the fractions 8/11 and 5/12 cannot be distinguished at 95%).
- **A position that is «hard» for the single job is almost never a wall for the manager**: three
  quarters of the exits beyond 10⁸ close with 1–20 times that work. Those that do not close in 11
  minutes on a free node (AW_21_22_35, and the controls CW_19_20_32, CW_21_22_31) cost more than
  5–7·10⁹: there the truly unknown part begins.
- No losses here either: the skeleton holds also on the hard exits that were closed (8 out of 8).

### 5.1 The open part of the skeleton, with the manager

Applying these numbers to the open part of section 4 (exits beyond 10⁸ in the single
job; node-hours with 2.5 µs CPU per expansion, the manager's at normal load, / 28 cores):

| | White | Black |
|---|---|---|
| exits beyond 10⁸ (section 4) | 2 100 (950 – 5 200) | 2 950 (990 – 10 200) |
| of which the manager closes, at 73% (43–90%) | ~1 560 | ~2 150 |
| their cost, at 6.3·10⁸ each | **~1·10¹² expansions, ~24 node-hours** (interval 0.1–5·10¹², 3–130 node-hours) | **~1.4·10¹² expansions, ~34 node-hours** (interval 0.1–10·10¹², 3–260 node-hours) |
| that the manager does not close in 11 minutes, at 27% (10–57%) | **~580 (90 – 2 900)** | **~800 (100 – 5 800)** |
| their cost | **unknown**: more than ~6·10⁹ each on a free node, that is **at least 3.5·10¹² (≥ 90 node-hours)** at the central value | **unknown**: at least 4.8·10¹² (≥ 120 node-hours) at the central value |

(The intervals are the product of the extremes: wide, because the factors have 8–11 observations.
The bound of 6·10⁹ comes from a single unclosed exit target at normal load: it is
an indication, not a measurement.)

## 6. Answer, limits and next measurements

**Answer to the question.** The claim is **true in direction, exaggerated in size**.
An exit of the kind «reply outside the book» costs less than its sister in the book with the same
pieces in 9 strata out of 10 (P 0.64–0.83), with an advantage of about an order of magnitude on the
median (intervals from 2 to over 100 times). It is not «much cheaper» in the sense of free: at
21–22 pieces the median is still a few million expansions and one in ten (one in four for
White) exceeds 10⁸. The saving is worth about two–four pieces. The exits in which it is X that has
no book move (5% of the total) are not cheaper.

**The skeleton as a plan is reliable**: 0 losses out of 378 solved A exits, 293 B and 8 closed
by the manager. The error, if there is one, lies in the unsolved exits.

**What is within reach today**: 92–95% of the exits (about 23 400 for White, 61 700 for
Black), with single jobs, in about 2 + 5 node-hours. Another ~1 500 + 2 150 with the manager in
a few tens of node-hours (interval 3–260). **There remain about 600 White exits and 800
Black exits (intervals 90–2 900 and 100–5 800)** that not even 11 minutes of manager close: their cost
is unknown, at least 6·10⁹ each, and the proof of the whole skeleton depends on them.

**What the sample cannot say**:

- the exact number of exits beyond 10⁸ in the large strata (17–20 pieces): 1–5 unsolved out of 40
  give intervals of a factor 5–20; about 200 positions per stratum are needed for a factor 2;
- whether the exits are cheaper than the controls also among the hard positions: 8/11 against 5/12
  cannot be distinguished from chance; about 40 + 40 manager targets would be needed;
- the cost of the exits that the manager does not close in 11 minutes: no measurement.

**Next measurements, in order of usefulness**:

1. **The ~600 + 800 hard exits**: 10–20 of them with the manager on a long time (60–120 minutes) on a
   free node, to know whether they are 10¹⁰ or 10¹² each. It is the number that decides the total cost.
2. **A sample of 200 A exits per stratum at 17–22 pieces** (≈ 1 600 single jobs, two jobs
   of 28 cores): narrows the number of hard exits to a factor 2.
3. **Forced capture first**: «X must capture immediately» is the only feature that predicts a
   lower cost; a manager that orders the exits by pieces and forced capture closes the easy mass
   first. The Kingsrow score is of no use for this.
4. Repeat 36897/36904 on a free node: the unclosed ones of those two jobs are not comparable
   with 36883.

## 7. Ledger of the jobs on the cluster (label `uscite`, node cpu04)

| Job | Load at start | Cores / min / GB | Content | Outcome |
|---|---|---|---|---|
| 36863 | 24 (4 jobs of others) | 28 / 120 / 150 | single jobs, strata 19-20 and 21-22, 461 positions | complete in 23 min; 336 `VALIDO`, 0 `PERDE_INDIZIO` |
| 36874 | 26 (tail of the others) | 28 / 120 / 150 | single jobs, the other strata, 746 positions | complete in 25 min; 581 `VALIDO`, 0 `PERDE_INDIZIO` |
| 36883 | 17 (peak 564 for a few minutes) | 28 / 110 / 190 | manager, 8 targets × 11 min | complete; 5 closed `VALIDO` |
| 36897 | 8, then **780–840** for almost the whole run | 28 / 110 / 190 | manager, 8 targets × 11 min | complete; 4 closed `VALIDO`; unclosed not comparable |
| 36904 | **785–795** for the whole run | 28 / 100 / 190 | manager, 7 targets × 11 min | complete; 4 closed `VALIDO`; unclosed not comparable |

Tables of the single jobs: `python3 -I -B tools/libro/analizza_uscite.py --risultati
_cluster/uscite/36863/singoli_a.json _cluster/uscite/36874/singoli_b.json --popolazione
_libro_carico/uscite.tsv --strati _libro_carico/campione.txt.strati.tsv`. Tables of the manager:
`_cluster/uscite/<lavoro>/riassunto.md`.

## How to reproduce

1. `libro.py uscite` and `libro.py campione-uscite --seme 20261116` (section 2).
2. Split the list: strata 19-20 and 21-22 into `tools/libro/_carico_uscite/singoli_a.txt`, the rest
   into `singoli_b.txt` (one file per job: the script runs every `singoli*.txt` present);
   `SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_job.sh uscite 28 120 150
   tools/libro/cluster/uscite_01_singoli.sh solver manager core egdb egdb_raw verify ref corpus
   scripts docs tools`.
3. `analizza_uscite.py ... --bersagli-gestore _libro_carico/gestore_tutti.txt` (seed 20261116),
   exits and controls alternated, 8 + 8 + 7 lines in `tools/libro/_carico_uscite/gestore.txt` one
   run at a time; `... sol_job.sh uscite 28 110 190 tools/libro/cluster/uscite_02_gestore.sh ...`.

`tools/libro/_carico_uscite/` and `_libro_carico/` are ignored by git: the lists are derived from the
book and do not enter the repository; they are regenerated from the scripts and the seed.

## Files changed

- `tools/libro/libro.py`: subcommands `uscite` and `campione-uscite` (functions `scheletro`,
  `tratti_ref`, `materiale`, `strato`).
- `tools/libro/analizza_uscite.py` (new): tables by stratum, comparisons, predictors,
  extrapolation, choice of the manager targets.
- `tools/libro/cluster/uscite_01_singoli.sh`, `tools/libro/cluster/uscite_02_gestore.sh` (new).
- `.gitignore`: `tools/libro/_carico_uscite/`.
- this document.

No change to `verify/`, `egdb_raw/`, `core/`, `solver/src`, `manager/gestore`.

## 8. Pilot test on the hard exits

Section 5.1 leaves open the question that decides the cost of the skeleton: how much does
an exit that the manager does not close in 11 minutes cost, tens or thousands of billions of expansions? And does the
manager advance or stall? Here each target has up to 100 minutes on 28 cores.

### 8.1 The rules, fixed before the first run

**Queue** (`tools/libro/pilota_uscite.py coda --seme 20261117`, sha256 of the list
`e1de5534a6d02d1721e6ab4ceaf066ef676a8ca239ce88d834bcacedff95e246`). Twenty targets, in this order:

| # | target | X | kind | pieces | why |
|---:|---|---|---|---:|---|
| 1 | AW_21_22_35 | W | A | 22 | open after 6.0·10⁹ in the manager, normal node |
| 2 | AW_19_20_28 | W | A | 20 | open in the manager, saturated node |
| 3 | AB_21_22_10 | B | A | 22 | open in the manager, saturated node |
| 4–11 | AW_21_22_27, _34, _07, _08, _12, _00, AW_19_20_26, AW_21_22_02 | W | A | 19–22 | the 8 White A exits unsolved at 10⁸ never given to the manager (random order with the seed) |
| 12–17 | AW_23_24_27, AB_23_24_25, AW_23_24_35, AB_23_24_37, AW_23_24_10, AB_23_24_07 | W/B alternated | A | 23–24 | 3 + 3 unsolved at 10⁸, at random with the seed |
| 18–20 | BB_21_22_12, BW_19_20_03, BW_21_22_12 | B, W, W | B | 19–22 | 3 positions of X without a book move unsolved at 10⁸, at random with the seed |

**Configuration**: that of CATENA_UNICA §5 as in the copy: `crea --politica pn --finestra 168
--continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile`, B0 = 10⁶,
maximum budget 256 B0, worker `--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi
3/2 --lab-pezzi-dn 3/2` plus the recommended options of laboratory 1; `esegui --esecutore
servizio --sessioni 400 --istantanea 20000 --memoria-gb 160 --anticipa si --gestione-sessioni
costo`, 28 processes, 190 GB job. No `--catena-unica`, no `--libro`. Script
`tools/libro/cluster/uscite_03_pilota.sh`; binaries kept in `$BUILD/bin/pilota-*` with the digest
of the sources (recompiled only if they change).

**Time**: one cluster job = 120 minutes. The first target runs up to 100 minutes. If it
closes and at least 25 minutes remain, the next one starts with the remaining time: if it does not close,
the run is **partial** and the target goes back to the head of the queue for a full run. A
target that runs 100 minutes without closing is **open** and leaves the queue.

**Starved**: I measure the CPU received by our whole process tree (exact sum of the
reaped children, `pilota_uscite.py misura`) and the occupied slots (from the manager trace). A
run is **starved** if the running workers received on average less than half a core
each (CPU received < 0.5 × occupied slot-seconds). It is the rule «less than half of 28 cores»
corrected for the slots that the manager leaves idle by itself (section 5: up to 96% on a saturated
node), which are not the load's fault. I also report the plain fraction of 28 cores. A starved
run goes back in the queue once.

**Trajectory**: every 3 minutes, beside the manager (`pilota_uscite.py traiettoria`, read-only
on the state folder): CPU received, memory (RSS of the tree), `/proc/loadavg`, jobs decided
and with an outcome, nodes of the manager graph (split, closed, open), children of the root closed. After
the run, from the trace and the jobs: expansions done over time (counted at the end of each job)
and occupied slots. **Not available without changing the manager**: the proof and disproof numbers
of the root. The manager computes them in memory at every decision (`politica.numeri`) but does not
write them either in the ledger or in the trace; reconstructing them from outside means redoing the logical
machine of the manager. A trace line in the manager would be enough (see 8.9).

**Resumption in a later job**: after each open run I measure the state folder by
parts, the copy of `dama_gestore esporta` with and without packs (and compressed), and restart the copy for
90 seconds to see whether it starts again. Nothing is copied into `/work`.

### 8.2 The enlarged sample (fixed before the results)

200 A exits per goal × stratum 17-18, 19-20, 21-22: the 40 already measured plus 160 new ones at random
(`pilota_uscite.py campione --seme 20261118`), **all** redone with table cap 4 096 MiB
(the recommended worker line), same other options and budget 10⁸. The measurements at 1 024 MiB
stay as they are; for the 40 old ones the two caps are compared. Memory: up to ~4 GiB of table
+ 2 GiB of archive per job, hence **24 jobs in parallel** on 28 cores in a 190 GB job.
Two cluster jobs (one per goal), after the first four jobs of the pilot test.

**Rule for extending the queue**: among the exits of the enlarged sample unsolved at 10⁸ with the
cap 4 096, in strata 19-20 and 21-22, not already in the queue: 3 per goal, the first of a random
order with the seed 20261119 (`pilota_uscite.py estendi`), at the end of the queue, White first.

### 8.3 Job 36912 (cpu05, shared node)

The two submission attempts on cpu04 were refused by the wrapper without a message (code 1 at the
moment of `qsub`, no job created). The coordinator moved the test to cpu05, then to
cpu03 (empty node) from the second job. **36912 ran on cpu05 beside 6 jobs of others**
(load 25–65 during the runs, ours included): its results stand, marked as «shared
node». Binaries compiled in 34 s and kept in `$BUILD/bin` (5.7 MB).

| target | run | outcome | minutes | expansions done | CPU received | share of 28 cores | µs CPU / exp. | jobs | peak PSS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| AW_21_22_35 | full | **NON_PERDE**, certificate `VALIDO` in the folder with the closure only | 66 | **3.86·10¹⁰** | 93 060 s | 84% | 2.41 | 706 | 143 GiB |
| AW_19_20_28 | **partial** (34 min) | not closed | 34 | > 2.23·10¹⁰ | 47 468 s | 83% | 2.13 | 515 | 130 GiB |

No starved run: 83–84% of 28 cores received, with 17–19% of slots left free by the
manager (about one core per running worker). AW_19_20_28 goes back to the head of the queue for a
full run.

Trajectory of AW_21_22_35 (every 6 minutes; «expansions»: counted at the end of each job, hence
late and without the anticipations; the CPU received is the continuous measurement):

| min | expansions | CPU received (s) | load | jobs decided / with outcome | graph nodes (split / closed / open) |
|---:|---:|---:|---:|---|---|
| 6 | 2.2·10⁹ | 8 653 | 67 | 105 / 90 | 70 (9 / 2 / 59) |
| 12 | 5.1·10⁹ | 16 909 | 51 | 425 / 407 | 70 (9 / 28 / 33) |
| 24 | 1.0·10¹⁰ | 32 394 | 65 | 563 / 485 | 193 (26 / 44 / 123) |
| 36 | 1.4·10¹⁰ | 50 227 | 52 | 639 / 517 | 248 (31 / 53 / 164) |
| 48 | 1.9·10¹⁰ | 68 155 | 46 | 669 / 557 | 261 (32 / 56 / 173) |
| 60 | 2.3·10¹⁰ | 86 047 | 45 | 686 / 638 | 262 (33 / 75 / 154) |
| 66 | 2.5·10¹⁰ | 92 953 | 34 | 744 / 689 | 293 (36 / 86 / 172) — root closed |

Trajectory of AW_19_20_28 (partial run):

| min | expansions | CPU received (s) | jobs decided / with outcome | graph nodes (split / closed / open) |
|---:|---:|---:|---|---|
| 6 | 3.1·10⁹ | 8 658 | 94 / 73 | 65 (10 / 1 / 54) |
| 12 | 7.1·10⁹ | 16 497 | 424 / 410 | 65 (10 / 22 / 33) |
| 18 | 9.8·10⁹ | 23 739 | 598 / 448 | 250 (35 / 29 / 186) |
| 24 | 1.2·10¹⁰ | 32 585 | 623 / 466 | 250 (35 / 29 / 186) |
| 34 | 1.4·10¹⁰ | 45 886 | 623 / 496 | 250 (35 / 29 / 186) |

What they say:

- **The first hard exit costs tens of billions, not thousands**: AW_21_22_35, open after
  6·10⁹ in job 36883, closes with 3.9·10¹⁰ expansions done (66 minutes, ~26 core-hours).
  The manager advanced steadily: the closed nodes of its graph grow from 28 to 86, the CPU
  is spent at a constant rate, no stalled stretch.
- AW_19_20_28 in its 34 minutes gave a different trajectory: after the 18th minute the graph is
  still (250 nodes, 29 closed, 623 jobs decided) while the CPU continues: the manager works on
  long chains inside the same nodes. It cannot yet be said whether it is «advancing slowly» or «stalled»:
  the full run is needed.
- The column «children of the root closed» stays 0 even when the root closes: the root is an
  X node, which closes with the certificate of a job on the root itself or on a grandchild, not
  through the recorded children. It is not a useful indicator; it stays in the trajectory file.
- The memory (RSS of the tree) counts the shared pages of the database several times: the reliable
  number is the peak PSS of the summary (130–143 GiB out of 160 allowed).

**Resumption in a later job** (measured on AW_19_20_28 after 34 minutes): the state folder
is 2.05 GB (certificates 1.05 GB, job folders 0.68 GB, packs 0.32 GB, ledger 0.3 MB).
`esporta` without packs: **1.05 GB, 180 MB compressed**; with the packs 2.05 GB. Restarted for 90
seconds, the exported copy **starts again** (generation 2, same graph, new jobs launched). For
AW_21_22_35 after 66 minutes: 6.9 GB (certificates 2.9 GB). So after 100 minutes one can
expect about 3–4 GB of certificates, that is **0.5–0.7 GB compressed without packs** per target.
`$BUILD` (small quota) is not enough; `/work` (50 GB shared, 28.8 GB used) is, for two or three
targets. I did not do it: it is for the coordinator to decide.

### 8.4 Resumption across jobs: rules (decided by the coordinator after 36912, before 36927)

- A target that ends a full run (≥ 95 minutes) open keeps its exported copy
  without packs, compressed, in `$BUILD/ripresa/<bersaglio>/exp.tgz` (on `/work`): at most 3 targets
  and 3 GB in all; no saving if `/work` exceeds 40 GB used. The copy is deleted as soon as the
  target closes or is abandoned.
- After each open target: continue **once** (another 100 minutes) before moving on to the
  queue only if the trajectory was moving in the last third of the run (closed graph nodes or
  jobs decided still growing); otherwise move on and call it «stalled». A third run
  only if the second was moving too.
- Continued runs are counted separately: total expansions of the pieces, work redone by the resumption
  (suspended sessions do not survive the end of a job: the next attempt of a node
  redoes the interrupted one; `pilota_uscite.py riprendi` measures it from the ledger), and whether the resumption is
  the same search (same ledger replayed: same graph, same facts, same decisions already
  taken) or in fact a new one.
- The proof and disproof numbers of the root: the manager is not changed; the coordinator asks
  whoever works on the manager for a trace line.

### 8.5 Job 36927 (cpu03, empty node)

Load at start 0.08: our runs are the only load, so the times are reliable too.
Binaries reused (same digest of the sources).

| target | run | outcome | minutes | expansions done | CPU received | share of 28 cores | µs CPU / exp. | jobs | peak PSS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| AW_19_20_28 | full (second run: the first, partial, in 36912) | **NON_PERDE**, certificate `VALIDO` in the folder with the closure only | 79 | **7.17·10¹⁰** | 110 648 s | 84% | 1.54 | 1 006 | 141 GiB |

The run restarted from zero (the partial one of 36912 was not kept): the cost is that of
this run alone. The next target (AB_21_22_10) did not start: 22 minutes remained, fewer
than the 25 of the rule. No starved run.

| min | expansions | CPU received (s) | load | jobs decided / with outcome | graph nodes (split / closed / open) |
|---:|---:|---:|---:|---|---|
| 12 | 8.6·10⁹ | 15 222 | 21 | 580 / 435 | 223 (30 / 28 / 165) |
| 24 | 1.7·10¹⁰ | 32 862 | 24 | 623 / 486 | 250 (35 / 29 / 186) |
| 36 | 2.4·10¹⁰ | 50 524 | 24 | 683 / 535 | 283 (39 / 32 / 212) |
| 48 | 2.9·10¹⁰ | 68 132 | 24 | 738 / 584 | 311 (42 / 38 / 231) |
| 60 | 3.6·10¹⁰ | 85 667 | 22 | 775 / 766 | 321 (43 / 69 / 209) |
| 72 | 4.3·10¹⁰ | 101 433 | 25 | 1 003 / 946 | 414 (53 / 113 / 248) |
| 79 | 4.5·10¹⁰ | 110 119 | 6 | 1 031 / 967 | 424 (54 / 117 / 254) — root closed |

What it says:

- **Second hard exit closed, again tens of billions**: 7.2·10¹⁰ expansions, 79 minutes,
  ~31 core-hours. The first partial run (34 minutes, 2.2·10¹⁰) had stopped right in the flat
  stretch: here too between the 18th and the 30th minute the graph stays at 250 nodes and 29 closed, then starts
  growing again (32, 38, 69, 113 closed nodes) until the closure. **A flat stretch of 10–15 minutes
  in the graph does not mean «stalled»**: the manager works with long jobs (budget up to 256·10⁶)
  inside the same nodes, and the closed ones arrive in waves. To judge «stalled» one needs the CPU spent
  and at least a third of the run without growth.
- On the empty node the CPU per expansion is 1.54 µs, against 2.1–2.4 µs on the shared cpu05: the shared
  memory bandwidth weighs about 40–55%. The expansions remain the measurement that counts.

**Changes of plan (coordinator, after 36927)**: from the job after 36927-bis the node is cpu05
(empty); a job already submitted on cpu03 stays there, with its load recorded (24 cores of others out of
112). An analysis delivered today (`SCHELETRI_DEL_LIBRO.md`, copy `dama-scheletri`) proposes a
different skeleton with 2 097 + 3 912 exits instead of 25 501 + 64 651: from here on what matters most is
**how much a hard exit costs and whether the manager keeps advancing**, less the count of the hard
exits of this skeleton. Therefore the enlarged sample of 8.2 moves **to the end** of the plan, after the
long runs and a continuation of an open target still moving.

**Refused submissions, the cause** (found by the coordinator): not a limit, but the Windows line endings
(CRLF) in the job script after a change of mine: `qsub` answers «script contains cr, lf» and the
wrapper hides the message. All my files rewritten with LF only; before every submission I check
that the script does not contain `\r`. Job 3 = **36947** on cpu05 (empty).

**Change of method (coordinator and person in charge, during 36947)**: after 36947 the rest of the queue
runs in **a single long job** (up to 1 800 minutes, `scripts/cluster/sol_lungo.sh`, script
`tools/libro/cluster/uscite_04_pilota_lungo.sh`), with no laptop or VPN between one target and the next.
Each target runs up to 100 minutes; at 100 minutes, if it is open and its trajectory was moving
in the last third (closed nodes or jobs decided growing), **the same run continues up to 200
minutes** (`pilota_uscite.py sorveglia`); otherwise it stops as «open, stalled». This replaces
the resumption in a later job (8.4): no copies, no redone work. A target starts
only if at least 25 minutes remain; a run cut by the end of the job is partial.
`$OUT/avanzamento.txt` has a line at the start and at the end of each target; the partial results are
collected with `scripts/cluster/sol_ritira.sh`. The enlarged sample (8.2) stays at the end, with
`sol_job.sh` on cpu05, after the end of the long job.

### 8.6 Job 36947 (cpu05, empty)

| target | run | outcome | minutes | expansions done | CPU received | share of 28 cores | free slots | µs CPU / exp. | jobs | peak PSS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AB_21_22_10 | full | **open, stalled** | 100 | > 3.61·10¹⁰ | 48 371 s | 29% | **72%** | 1.34 | 216 | 145 GiB |

| min | expansions | CPU received (s) | jobs decided / with outcome | graph nodes (split / closed / open) |
|---:|---:|---:|---|---|
| 12 | 2.2·10⁹ | 3 518 | 28 / 25 | 15 (4 / 0 / 11) |
| 24 | 3.6·10⁹ | 5 653 | 44 / 43 | 26 (5 / 8 / 13) |
| 36 | 9.7·10⁹ | 17 668 | 112 / 106 | 74 (10 / 20 / 44) |
| 48 | 1.5·10¹⁰ | 27 132 | 150 / 149 | 96 (12 / 31 / 53) |
| 60 | 2.0·10¹⁰ | 39 206 | 217 / 214 | 118 (14 / 44 / 60) |
| 72 | 2.1·10¹⁰ | 44 352 | 217 / 216 | 118 (14 / 44 / 60) |
| 84 | 2.1·10¹⁰ | 47 270 | 217 / 216 | 118 (14 / 44 / 60) |
| 100 | 2.1·10¹⁰ | 48 309 | 217 / 216 | 118 (14 / 44 / 60) |

- **The first truly stalled target.** Up to the 60th minute it advances like the others (44 closed nodes);
  from the 60th to the 100th no new job decided, no node closed, and the CPU drops to ~2.6 cores out of 28:
  the manager waits for a single long job (or very few), with 72% of the slots idle. It is the same
  target that in 36904 had made 8 jobs with 96% of the slots idle: **the problem is the
  shape of the graph, not the node** (this run was on an empty node). By the rule it leaves the queue
  as «open, stalled» (it is not resumed). Known cost: more than 3.6·10¹⁰ expansions.
- Not starved (CPU per occupied slot 1.04 cores): the low CPU comes from the slots that the manager does not
  fill. For the manager: an open node with a single job running and no alternative to
  try leaves 27 cores idle; splitting it or launching the children in parallel would improve these cases.
- The copy for the resumption was not saved: `quota` does not answer on the compute node (no
  measurement of the use of `/work`), and anyway the target was stalled. With the long job the resumption is no longer
  needed.

### 8.7 The long job 36957 (cpu05)

Submitted with `sol_lungo.sh uscite 28 1800 190` at ~21:30 on 16 November; remaining queue: 17
targets from AW_21_22_27 (rows 4–20 of table 8.1). Results at each collection below.

## 9. Hard exits of the minimum-cost skeleton

The analysis `SCHELETRI_DEL_LIBRO.md` (copy `dama-scheletri`, section 9) proposes a
minimum-cost skeleton (floor −3) with 2 097 exits for White and 3 912 for Black; its exits are
harder at equal pieces. Question: **do its exits beyond 10⁸ close with the manager, and at what
cost?** It is a different population from that of section 8: the results stay separate.

**Queue fixed before any run** (`pilota_uscite.py coda2 --seme 20261120`, from the 582 unsolved
exits of `candidati_gestore.txt`, sha256 `83dd770f…59b4`; queue sha256
`9e19347031f063e0526f3984349bc2fd57642d64cd8d3ef336183e9557231e1a`). At random within each cell,
White first, piece bands alternated:

| # | target | X | kind | pieces |
|---:|---|---|---|---|
| 1 | SAW_19_20_022 | W | A | 19-20 |
| 2 | SAW_21_22_116 | W | A | 21-22 |
| 3 | SAW_17_18_032 | W | A | 17-18 |
| 4 | SAW_23_24_017 | W | A | 23-24 |
| 5 | SAW_19_20_198 | W | A | 19-20 |
| 6 | SAW_21_22_018 | W | A | 21-22 |
| 7 | SAW_17_18_001 | W | A | 17-18 |
| 8 | SAW_23_24_010 | W | A | 23-24 |
| 9 | SAW_19_20_077 | W | A | 19-20 |
| 10 | SAW_21_22_071 | W | A | 21-22 |
| 11 | SBW_17_18_031 | W | B | 17-18 |
| 12 | SAW_19_20_182 | W | A | 19-20 |
| 13 | SAW_21_22_044 | W | A | 21-22 |
| 14 | SAB_19_20_177 | B | A | 19-20 |
| 15 | SAB_21_22_138 | B | A | 21-22 |
| 16 | SAB_23_24_029 | B | A | 23-24 |
| 17 | SAB_19_20_082 | B | A | 19-20 |
| 18 | SAB_21_22_127 | B | A | 21-22 |

Same configuration, same script (`uscite_04_pilota_lungo.sh`, the queue depends on the label)
and same rules as job 36957: 100 minutes, up to 200 in the same run if it is still moving
in the last third, root certificate checked in the folder with the closure only,
trajectory every 3 minutes. Label **`uscite2`**, node **cpu03** (with a job of others of 24
cores out of 112: times indicative), 28 cores, 1 800 minutes, 190 GB. Own binaries in
`/work/.../sol/uscite2/build/bin` (the label separates everything).

Submitted: job **36962** (`sol_lungo.sh uscite2`), cpu03 with 1 job of others present.

### 8.8 Long job 36957, first collection (17 November, 00:30)

Ten targets finished, **all `NON_PERDE`, all with the root certificate `VALIDO` in the
folder with the closure only** (from the `riassunto.json` of each). In the «fine» line of
`avanzamento.txt` the field `certificato` is `-` because of an error in my script: it looked for the word
«isolata», while minipilota writes «…con la sola chiusura: {'verdetto': 'VALIDO', …}». The
check was done every time; only the summary line does not report it (fixed in the script
for the next submissions; the two running jobs have the old copy). None reached 100 minutes.

Node cpu05, load 1–11 (only our job).

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | certificates in the closure | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| AW_21_22_27 | 22 | NON_PERDE, `VALIDO` | 2.6 | 1.1·10⁹ | 2 588 | 39% | 8 | 47 GiB |
| AW_21_22_34 | 22 | NON_PERDE, `VALIDO` | 5.2 | 3.5·10⁸ | 648 | 93% | 8 | 17 GiB |
| AW_21_22_07 | 22 | NON_PERDE, `VALIDO` | 2.0 | 1.3·10⁸ | 244 | 94% | 2 | 12 GiB |
| AW_21_22_08 | 22 | NON_PERDE, `VALIDO` | 3.0 | 2.4·10⁸ | 486 | 91% | 10 | 12 GiB |
| AW_21_22_12 | 22 | NON_PERDE, `VALIDO` | 4.1 | 1.9·10⁹ | 3 996 | 38% | 2 | 67 GiB |
| AW_21_22_00 | 22 | NON_PERDE, `VALIDO` | 47.7 | **1.4·10¹⁰** | 20 864 | 75% | 10 | 83 GiB |
| AW_19_20_26 | 20 | NON_PERDE, `VALIDO` | 1.4 | 1.3·10⁸ | 275 | 89% | 9 | 9 GiB |
| AW_21_22_02 | 21 | NON_PERDE, `VALIDO` | 1.2 | 5.7·10⁸ | 1 187 | 41% | 6 | 37 GiB |
| AW_23_24_27 | 24 | NON_PERDE, `VALIDO` | 32.9 | **7.1·10⁹** | 13 717 | 76% | 20 | 120 GiB |
| AB_23_24_25 | 24 | NON_PERDE, `VALIDO` | 1.1 | 3.7·10⁸ | 1 052 | 34% | 8 | 34 GiB |

What they say:

- **Most of the exits «beyond 10⁸» are not hard for the manager**: 7 out of 10 close in
  1–5 minutes with 1.3·10⁸–1.9·10⁹ expansions, that is 1–20 times the budget of the single job that had
  left them open (at 1 024 MiB of table). Two cost 10¹⁰ (AW_21_22_00: 1.4·10¹⁰;
  AW_23_24_27: 7·10⁹).
- Many short runs have 85–94% of free slots: the manager cannot give work to 28 cores
  on a target that closes in a couple of minutes. The expansions remain the measurement of the cost.

**Bill for the current skeleton (section 8, 13 targets finished out of 20)**: closed 12 (3.9·10¹⁰,
7.2·10¹⁰ and the 10 above), open and stalled 1 (AB_21_22_10, beyond 3.6·10¹⁰), open and moving 0.
The expansions of the closed ones: median ~1·10⁹, maximum 7.2·10¹⁰.

### 9.1 Long job 36962, first collection (17 November, 00:30)

Node cpu03, load 4–12 at the start of the targets (the job of others of 24 cores plus ours).

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | certificates in the closure | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SAW_19_20_022 | 20 | NON_PERDE, `VALIDO` | 4.4 | 2.1·10⁹ | 4 495 | 37% | 9 | 58 GiB |
| SAW_21_22_116 | 22 | NON_PERDE, `VALIDO` | 40.1 | **1.6·10¹⁰** | 25 338 | 64% | 21 | 136 GiB |

Bill for the minimum-cost skeleton (2 targets finished out of 18): closed 2, open 0, stalled 0. Running:
SAW_17_18_032 (since 23:15). With 2 targets nothing can yet be said about the comparison.

### 8.9 Long job 36957, second collection (17 November, 03:30)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|
| AW_23_24_35 | 24 | **open, stalled** (at 100 min: closed 26 → 26, decided 151 → 151 between the 66th and the 99th minute) | 100 | > 1.5·10¹⁰ | 24 616 | 86% | 121 GiB |
| AB_23_24_37 | 24 | NON_PERDE, `VALIDO` | 2.3 | 1.2·10⁹ | 2 593 | 35% | 84 GiB |
| AW_23_24_10 | 24 | NON_PERDE, `VALIDO` | 4.0 | 1.7·10⁹ | 3 336 | 52% | 77 GiB |

Running: AB_23_24_07 since 00:58, extended beyond 100 minutes (it was still moving).

**What a stall looks like** (the three stalled targets so far, from the trajectory):

- AB_21_22_10 (36947): from the 72nd to the 100th minute the CPU received equals ~1.15 cores, node
  load ~1.2: **a single worker running, 27 slots idle**, no new decision for 40
  minutes. The manager waits for a single long job.
- AW_23_24_35 (36957): from the 66th to the 99th minute ~1.1 cores, load 1.1: **a single job**, 86% of
  free slots over the whole run; no new decision for 33 minutes.
- SAW_23_24_017 (36962, section 9): from the 72nd to the 100th minute ~1.15 cores, load 1.3: **a single
  job**, 74% of free slots; no new decision.

All three are the same phenomenon: the manager has no other nodes to give to the free cores and waits for
the end of a long chain on a single node. It is not the cluster node (cpu05 and cpu03 empty or nearly)
and it is not memory. Work on the manager is needed here (splitting the remaining node, or launching its children
in parallel with the long job); the pilot test cannot say whether these targets would close.

**Bill for the current skeleton (16 targets finished out of 20)**: closed 14, open and stalled 2
(AB_21_22_10 > 3.6·10¹⁰, AW_23_24_35 > 1.5·10¹⁰), open and moving 0 (AB_23_24_07 running).

### 9.2 Long job 36962, second collection (17 November, 03:30)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | jobs | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SAW_17_18_032 | 18 | NON_PERDE, `VALIDO` | 72.6 | **6.2·10¹⁰** | 104 377 | 15% | 1 005 | 139 GiB |
| SAW_23_24_017 | 24 | **open, stalled** (at 100 min: closed 6 → 6, decided 169 → 169 between the 66th and the 99th minute) | 100 | > 2.9·10¹⁰ | 45 310 | 74% | 168 | 151 GiB |

Running: SAW_19_20_198 since 02:10. The stall of SAW_23_24_017 is described in 8.9 (a single job
running, 27 cores idle).

**Bill for the minimum-cost skeleton (4 finished out of 18)**: closed 3 (2.1·10⁹, 1.6·10¹⁰, 6.2·10¹⁰),
open and stalled 1 (> 2.9·10¹⁰), open and moving 0.

### 8.10 Long job 36957, end (17 November, 06:06)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|
| AB_23_24_07 | 24 | **open, moving at 200 min** (extended: closed 11 → 24, decided 676 → 871 between the 66th and the 99th minute) | 200 | > 1.76·10¹¹ | 236 242 | 31% | 152 GiB |
| BB_21_22_12 | 22 | NON_PERDE, `VALIDO` | 3.6 | 3.0·10⁸ | 545 | 92% | 18 GiB |
| BW_19_20_03 | 19 | **open, stalled** (at 100 min: closed 3 → 3, decided 24 → 24) | 100 | > 2.4·10⁹ | 6 790 | **96%** | 25 GiB |
| BW_21_22_12 | 22 | NON_PERDE, `VALIDO` | 2.2 | 6.1·10⁸ | 1 544 | 59% | 48 GiB |

The job ended by itself with an empty queue (06:06), after 8 h 40 min.

### 8.11 Balance of the pilot test on the current skeleton (20 targets)

**Final counts**: **closed 16** (all `NON_PERDE`, all with the root certificate `VALIDO`
in the folder with the closure only), **open and stalled 3** (AB_21_22_10, AW_23_24_35, BW_19_20_03),
**open and still moving at 200 minutes 1** (AB_23_24_07). No loss (`PERDE_INDIZIO`).
Fifteen targets were White's, five Black's; three of kind B (X without a book move).

**The stalls are a defect of the manager, not proof that the positions are out of reach.**
BW_19_20_03 has the same shape as the other three (8.9), indeed sharper: from the 20th minute a single
worker (load 1.1–1.2), 96% of the slots free, 8 nodes in the graph and no new decision for 80
minutes. Whoever works on the manager found the cause: a node on a forced line (a single legal
move) is extended without limit instead of being split, its attempts double
(256 M … 4 G, the last one starting again from zero), and since the results are consumed in a fixed order, everything
decided afterwards waits. A remedy is being measured. In the counts these targets stay
**open**: we do not know how much they would cost with the corrected manager.

**Cost of the 16 closed** (expansions done, single run from the start):

| minimum | first quartile | median | third quartile | maximum | mean (95% bootstrap CI) |
|---:|---:|---:|---:|---:|---:|
| 1.3·10⁸ | ~3·10⁸ | **~9·10⁸** | ~5·10⁹ | 7.2·10¹⁰ | 8.8·10⁹ (1.4·10⁹ – 1.9·10¹⁰) |

Ten out of sixteen close in less than 2·10⁹ and in a few minutes; four cost 7·10⁹–7·10¹⁰
(33–79 minutes). The distribution has a long tail: the mean is ten times the median.

**The two open and moving** (AB_23_24_07 here; SAW_19_20_198 of the minimum-cost skeleton, 9.3):
the closed nodes grow roughly linearly, in waves, without accelerating: AB_23_24_07 3 → 11 → 26 →
39 → 66 → 67 at minutes 21, 63, 105, 126, 168, 200 (about 0.35 per minute), with two flat stretches of
20–30 minutes in which the load drops to 7–8 (the same wait on a long job, shorter). In the
same time the graph grows faster: the open leaves go from 126 to 298. **No sign
of convergence in 200 minutes**: it moves, but one cannot see how much is missing. I give no point estimates.

**The whole skeleton, updated.** Exits beyond 10⁸ in a single job (section 4): about 2 100
for White (950–5 200) and 2 950 for Black (990–10 200). From the pilot test, 80% close
(16/20, CI 58–92%) with a mean of 8.8·10⁹ expansions:

| | White | Black |
|---|---|---|
| part already within reach (single jobs, section 4) | 8.8·10¹⁰ exp. (~2 node-hours) | 1.9·10¹¹ exp. (~5 node-hours) |
| hard exits that the manager closes | ~1 700 | ~2 350 |
| their cost | **~1.5·10¹³ exp.** (CI 8·10¹¹ – 9·10¹³) | **~2.1·10¹³ exp.** (CI 8·10¹¹ – 2·10¹⁴) |
| in node-hours (1.5 µs CPU per expansion, 28 cores full) | ~220 (12 – 1 400) | ~310 (12 – 2 700) |
| hard exits still open (20%, CI 8–42%) | **~430 (80 – 2 200)**, cost unknown, almost all beyond 10¹⁰ | **~590 (80 – 4 200)**, cost unknown |

The node-hours are a minimum: the manager leaves 15 to 96% of the slots free on these targets, and
the real wall-clock time is longer. The intervals are the product of the extremes: wide.

**What 20 targets cannot say**:

- the mean cost of the hard exits: it depends on a few cases of the tail (two targets make 80% of the
  sum); the interval goes from 1.4·10⁹ to 1.9·10¹⁰;
- the fraction that closes: 16/20 gives 58–92%;
- Black: only 5 targets out of 20; Black's figures are White's applied to Black;
- the representativeness by pieces: the queue was weighted towards White at 21–22 pieces (rule 8.1), not
  towards the population;
- what the open ones cost: three wait for the fix of the manager, one grows with no sign of
  an end.

### 9.3 Long job 36962, third collection (17 November, 06:30)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|
| SAW_19_20_198 | 20 | **open, moving at 200 min** (extended: closed 67 → 125, decided 914 → 1 121 between the 66th and the 99th minute) | 200 | > 1.45·10¹¹ | 208 989 | 39% | 142 GiB |

Trajectory: closed nodes 16 → 20 → 66 → 105 → 125 → 125 → 127 → 144 → 150 at minutes 21, 42, 63, 84,
105, 126, 147, 168, 200; open leaves 176 → 420. Fast between the 42nd and the 105th minute, then slower
with flat stretches (load 4–8): it slows down, it does not accelerate.

Running: SAW_21_22_018 since 05:30.

**Bill for the minimum-cost skeleton (5 finished out of 18)**: closed 3, open and stalled 1, open and
moving 1.

### 8.12 Enlarged sample submitted (17 November, ~06:45)

Job **36984** on cpu05 (empty), 28 cores, 120 minutes, 190 GB, script `uscite_01_singoli.sh` with
the lists `grande_W.txt` and `grande_B.txt` (600 + 600 lines of `campione_grande.txt`, sha256
`526f693a…d3ff`, seed 20261118), table cap 4 096 MiB, **24 jobs in parallel**. Submitted
with `sol_lungo.sh` (same rules as `sol_job.sh`, but returns immediately) instead of `sol_job.sh`, so
no process stays open on the laptop. Guard at 105 minutes: if it does not finish, the missing jobs
are reported.

**News on the stalls (after 8.11)**: the two remedies of whoever works on the manager (splitting a node on a
forced line together with its only child; consuming the results in a deterministic order by estimated
end) were tried on the first two stalled targets: **AW_23_24_35 now closes** (NON_PERDE,
`VALIDO`, 86 minutes, 1 169 jobs, 26% of free slots); AB_21_22_10 is still open at 100 minutes but
**no longer stalled** (1 709 jobs instead of 216, 24% of free slots). The stalled targets must be redone with
the new manager when it is verified and merged; until then they stay counted as open.

### 8.13 The enlarged sample (job 36984)

Job **36984**, cpu05 empty, 24 jobs in parallel, table cap 4 096 MiB, budget 10⁸.
**All 1 200 jobs were run** (finished in ~65 minutes, before the guard); no
errors, **1 141 `NON_PERDE` all `VALIDO`, 0 `PERDE_INDIZIO`**, 59 unsolved. Analysis:
`pilota_uscite.py grande`.

| X | pieces | n | solved at 10⁸ (95% CI) | exp. of the solved q1 / median / q3 | X must capture: solved | X need not capture: solved | A population | A exits beyond 10⁸ (95% CI) |
|---|---|---:|---|---|---|---|---:|---|
| W | 17-18 | 200 | 196 (98%; 95–99%) | 7.5·10⁴ / 9.4·10⁵ / 3.5·10⁶ | 94/94 | 102/106 | 10 256 | 205 (80 – 516) |
| W | 19-20 | 200 | 195 (98%; 94–99%) | 9.4·10⁴ / 8.4·10⁵ / 3.7·10⁶ | 125/127 | 70/73 | 8 342 | 209 (89 – 477) |
| W | 21-22 | 200 | 171 (86%; 80–90%) | 5.8·10⁵ / 3.3·10⁶ / 1.1·10⁷ | 112/124 | 59/76 | 3 363 | 488 (346 – 674) |
| B | 17-18 | 200 | 198 (99%; 96–100%) | 5.8·10⁴ / 3.9·10⁵ / 3.0·10⁶ | 102/102 | 96/98 | 19 245 | 192 (53 – 687) |
| B | 19-20 | 200 | 193 (96%; 93–98%) | 1.0·10⁵ / 8.4·10⁵ / 4.5·10⁶ | 117/120 | 76/80 | 24 965 | 874 (426 – 1 759) |
| B | 21-22 | 200 | 188 (94%; 90–97%) | 6.8·10⁵ / 3.1·10⁶ / 1.3·10⁷ | 116/125 | 72/75 | 8 234 | 494 (285 – 839) |

**1 024 against 4 096 MiB on the same 40 positions per stratum**: of the 22 exits unsolved at 1 024
MiB, **8 are solved at 4 096** (W: 1/1, 2/4, 2/10; B: 1/2, 1/1, 1/4 at 17-18, 19-20, 21-22); none
solved at 1 024 is lost at 4 096. The small table therefore inflated the count of exits beyond 10⁸
by about a third, more at 21-22 pieces for White (75% solved at 1 024 against 86% at 4 096).

**Forced capture**: among the exits in which X must capture immediately, the unsolved are 0–10%; among the
others 2–22%. Same sign in 5 strata out of 6 (not for Black at 21-22: 93% against 96%), sharpest difference at 21-22 for White (90% against
78% solved).

**Exits beyond 10⁸ of the current skeleton, redone** (A at 17–22 pieces with 4 096 MiB and 200
positions per stratum; the rest, that is A at 11–16 and 23–24 pieces and all the B, from section 4 at 1 024
MiB):

| X | A 17–22 (4 096 MiB) | rest (section 4) | **total (95% CI)** | before (section 4, 1 024 MiB) |
|---|---|---|---|---|
| W | 901 (515 – 1 666) | 210 (99 – 616) | **1 112 (614 – 2 283)** | 2 142 (952 – 5 212) |
| B | 1 560 (763 – 3 286) | 540 (286 – 1 910) | **2 100 (1 050 – 5 196)** | 2 950 (989 – 10 200) |

These are the numbers to use for the comparison with the minimum-cost skeleton (its estimates, 417 and
1 173, come from jobs at 4 096 MiB). The «rest» is still at 1 024 MiB and therefore somewhat inflated; the
23–24 pieces (74 + 299 estimated exits) and the B were not redone.

### 9.4 Long job 36962, fourth collection (17 November, 10:00)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | jobs | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SAW_21_22_018 | 22 | NON_PERDE, `VALIDO` | 58.2 | **5.2·10¹⁰** | 80 528 | 20% | 611 | 134 GiB |
| SAW_17_18_001 | 18 | NON_PERDE, `VALIDO` | 7.8 | 5.3·10⁹ | 10 545 | 19% | 422 | 127 GiB |
| SAW_23_24_010 | 24 | **open, stalled** (at 100 min: closed 24 → 24, decided 291 → 291) | 100 | > 2.9·10¹⁰ | 36 500 | 79% | 290 | 99 GiB |
| SAW_19_20_077 | 20 | NON_PERDE, `VALIDO` | 6.6 | 3.4·10⁹ | 5 655 | 50% | 152 | 88 GiB |
| SAW_21_22_071 | 22 | NON_PERDE, `VALIDO` | 3.3 | 1.4·10⁸ | 262 | 96% | 14 | 10 GiB |

The stall of SAW_23_24_010 is a little different from the others: in the last third the CPU received equals
~4 cores (load 4.3), not one; no new decision for 33 minutes, 79% of free slots. It is
still a manager waiting for a few long jobs. Running: SBW_17_18_031 since 08:28.

**Counts compared (open and stalled counted as open: manager defect being fixed)**:

| | finished | closed | open stalled | open moving | median of the closed | maximum of the closed |
|---|---:|---:|---:|---:|---:|---:|
| current skeleton (final) | 20 | 16 | 3 | 1 | ~9·10⁸ | 7.2·10¹⁰ |
| minimum-cost skeleton (so far) | 10 of 18 | 7 | 2 | 1 | 5.3·10⁹ | 6.2·10¹⁰ |

The closed ones of the minimum-cost skeleton: 1.4·10⁸, 2.1·10⁹, 3.4·10⁹, 5.3·10⁹, 1.6·10¹⁰, 5.2·10¹⁰,
6.2·10¹⁰. The median is about 6 times higher, but with 7 against 16 closed the difference is not
proved; the closed fractions (7/10 against 16/20) cannot be distinguished.

## 10. Black: hard exits of the two skeletons compared (third pilot test)

The choice of the skeleton for Black had been made only on the number of exits beyond 10⁸. Here we
measure, with the manager and on equal terms, how much Black's hard exits cost in the two skeletons.

**The two populations, defined in the same way**: Black exits of kind A, not solved by a
single job of 10⁸ expansions with table cap 4 096 MiB, in the bands 17–18, 19–20,
21–22 pieces.

- **C (current skeleton)**: all the Black A exits unsolved in the enlarged sample (job
  36984): 2 at 17–18, 7 at 19–20, 12 at 21–22 = 21.
- **N (minimum-cost skeleton)**: from `candidati_gestore.txt` (copy `dama-scheletri`, sha256
  `83dd770f…59b4`), Black A exits, drawn at random with the seed **20261121** so as to have in
  each band the same number as C, excluding the four already in the queue of section 9 (SAB_19_20_177,
  SAB_21_22_138, SAB_19_20_082, SAB_21_22_127): 2 + 7 + 12 = 21.

**Not covered**: the exits at 23–24 pieces and those of kind B (X without a book move), where the
current skeleton has no sample at 4 096 MiB.

**Queue fixed before any run** (`pilota_uscite.py coda3 --seme 20261121`, sha256
`304c8f16f7a7fd4c88ecedb90718b2f3d6690de1bc14254809e4fdc861f2f14e`, 42 targets): C and N alternated,
bands in rotation 21–22, 19–20, 17–18 as long as there are any; so, when the job stops, the two
populations and the bands are balanced among the finished targets.

| # | C | N | band |
|---:|---|---|---|
| 1–2 | GAB_21_22_10 | SAB_21_22_117 | 21–22 |
| 3–4 | GNB_19_20_033 | SAB_19_20_105 | 19–20 |
| 5–6 | GAB_17_18_35 | SAB_17_18_054 | 17–18 |
| 7–8 | GAB_21_22_12 | SAB_21_22_039 | 21–22 |
| 9–10 | GNB_19_20_090 | SAB_19_20_096 | 19–20 |
| 11–12 | GNB_17_18_077 | SAB_17_18_082 | 17–18 |
| 13–14 | GAB_21_22_38 | SAB_21_22_061 | 21–22 |
| 15–16 | GNB_19_20_092 | SAB_19_20_041 | 19–20 |
| 17–18 | GNB_21_22_071 | SAB_21_22_076 | 21–22 |
| 19–20 | GNB_19_20_117 | SAB_19_20_181 | 19–20 |
| 21–22 | GNB_21_22_072 | SAB_21_22_178 | 21–22 |
| 23–24 | GNB_19_20_134 | SAB_19_20_196 | 19–20 |
| 25–26 | GNB_21_22_074 | SAB_21_22_140 | 21–22 |
| 27–28 | GNB_19_20_139 | SAB_19_20_120 | 19–20 |
| 29–30 | GNB_21_22_078 | SAB_21_22_024 | 21–22 |
| 31–32 | GNB_19_20_153 | SAB_19_20_187 | 19–20 |
| 33–34 | GNB_21_22_094 | SAB_21_22_073 | 21–22 |
| 35–36 | GNB_21_22_097 | SAB_21_22_023 | 21–22 |
| 37–38 | GNB_21_22_120 | SAB_21_22_000 | 21–22 |
| 39–40 | GNB_21_22_123 | SAB_21_22_040 | 21–22 |
| 41–42 | GNB_21_22_131 | SAB_21_22_037 | 21–22 |

**Execution**: long job **36991**, label `uscite`, cpu05 (at submission time with a
job of others present), 28 cores, 1 800 minutes, 190 GB; same manager, same script and same
rules as jobs 36957 and 36962 (100 minutes, up to 200 if still moving; certificate in the
folder with the closure only; trajectory; `avanzamento.txt`, now with the outcome of the check in the
«fine» line). The manager is the previous one (the remedy for the stalls is not yet merged), for
comparability; the stalled targets stay open and go into a list to be redone. The five
Black targets of section 9 (drawn with the rule of the second pilot test) will also be
reported here, marked as such.

**Quantity needed for the decision**, per skeleton: (Black exits beyond 10⁸) × (cost of the
manager on them), plus the open part. Black exits beyond 10⁸: current skeleton ~2 114
(904–6 703); minimum-cost skeleton ~1 171 (857–1 603).

### 9.5 Long job 36962, fifth collection (17 November, 13:00)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | jobs | peak PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SBW_17_18_031 | 17 | **open, moving at 200 min** (extended: closed 33 → 58, decided 921 → 1 124 between the 66th and the 99th minute) | 200 | > 1.29·10¹¹ | 190 680 | 44% | 1 287 | 136 GiB |
| SAW_19_20_182 | 20 | NON_PERDE, `VALIDO` | 5.6 | 6.2·10⁸ | 1 124 | 89% | 55 | 27 GiB |

SBW_17_18_031 is the only target of kind B (X without a book move) in this queue: 17 pieces, but
over 1.3·10¹¹ expansions without closing. Running: SAW_21_22_044 since 11:55.

**Bill for the minimum-cost skeleton (12 finished out of 18)**: closed 8, open stalled 2
(SAW_23_24_017, SAW_23_24_010), open moving 2 (SAW_19_20_198, SBW_17_18_031). Current
skeleton (final, section 8): closed 16, stalled 3, moving 1.

**Check of the N population** (17 November, 13:00): the 21 N targets of the queue are all in the
confirmation sample of the minimum-cost skeleton (job 36954, list `conferma_scheletro.txt`
with `tabella=4096`, budget 10⁸), with the same FEN, and all with outcome `IGNOTO` ("unknown") at 10⁸ expansions.
The definition of N is therefore respected.

### 10.1 Long job 36991, first collection (17 November, 13:00)

| # | target | pop. | band | outcome | minutes | expansions done | CPU received (s) | free slots | jobs | peak PSS |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | GAB_21_22_10 | C | 21–22 | **open, stalled** (at 100 min: closed 44 → 44, decided 217 → 217) | 100 | > 3.6·10¹⁰ | 50 160 | 71% | 216 | 145 GiB |

**It is the same position as AB_21_22_10** of the first pilot test (same FEN: it is one of the 40
old Black exits at 21–22 redone at 4 096 MiB in the enlarged sample, still unsolved).
The manager, being deterministic, redid the same run: 3.61·10¹⁰ expansions, 216 jobs, 44 closed
nodes, stall from the 60th minute, in both. With the repaired manager (8.13, news) it no longer
stalls (1 709 jobs, 24% of free slots) but at 100 minutes it was not yet closed. It goes into the list to
redo with the repaired manager. Running: SAB_21_22_117 since 12:10.

### 9.6 Long job 36962, sixth collection (17 November, 16:00)

| target | pieces | outcome | minutes | expansions done | CPU received (s) | free slots | jobs |
|---|---:|---|---:|---:|---:|---:|---:|
| SAW_21_22_044 | 22 | **open; extended by the rule but in fact stalled** (see below) | 200 | > 1.1·10¹⁰ | 13 641 | 96% | 62 |
| SAB_19_20_177 | 20 | NON_PERDE, `VALIDO` | 3.8 | 1.6·10⁹ | 3 509 | 38% | 301 |
| SAB_21_22_138 | 22 | NON_PERDE, `VALIDO` | 4.1 | 1.0·10⁹ | 2 107 | 71% | 131 |
| SAB_23_24_029 | 24 | NON_PERDE, `VALIDO` | 8.0 | 4.3·10⁹ | 7 948 | 42% | 234 |
| SAB_19_20_082 | 20 | NON_PERDE, `VALIDO` | 2.2 | 8.5·10⁸ | 1 767 | 52% | 221 |

**SAW_21_22_044: the extension rule let a near-stall through.** From the 20th to the 200th
minute: a single core (load 1.1–1.2), 11 nodes in the graph, 8 closed, 1 open, and the jobs decided
go from 60 to 63 in 180 minutes (one every 40–60 minutes: the doubling attempts on a
forced-line node, the defect described in 8.11). The rule «closed nodes **or** jobs decided
growing» saw 61 → 62 and extended. In the counts I treat it as **stalled**. For the next
runs the rule should be made stricter (for example: closed nodes growing, or at least 10
more jobs decided, or mean CPU above 2 cores); I did not change it in the running jobs.

The four Black targets of this queue all closed in 2–8 minutes. Running:
SAB_21_22_127 since 15:35, the last one.

**Bill for the minimum-cost skeleton (17 finished out of 18)**: closed 12, open stalled 3
(SAW_23_24_017, SAW_23_24_010, SAW_21_22_044), open moving at 200 minutes 2 (SAW_19_20_198,
SBW_17_18_031).

### 10.2 Long job 36991, second collection (17 November, 16:00)

| # | target | pop. | band | outcome | minutes | expansions done | CPU received (s) | free slots | jobs |
|---:|---|---|---|---|---:|---:|---:|---:|---:|
| 2 | SAB_21_22_117 | N | 21–22 | **open, moving at 200 min** in jerks (extended: closed 22 → 30, decided 138 → 167) | 200 | > 3.7·10¹⁰ | 48 320 | 86% | 191 |
| 3 | GNB_19_20_033 | C | 19–20 | NON_PERDE, `VALIDO` | 0.6 | 3.0·10⁷ | 91 | 93% | 24 |

SAB_21_22_117 advances in jerks: closed nodes 10, 16, 22, 22, 30, 30, 30, 35, 35 at minutes 21–200, with
long stretches at one core (load 1.2) between one jerk and the next: the same defect of the manager, which
unblocks at times. GNB_19_20_033, not solved by a single job of 10⁸, closes with 3·10⁷
expansions in the manager (the split search is different from that of the single job). Running:
SAB_19_20_105 since 15:31.

**Everything known so far about Black, per skeleton** (no conclusion: the person in charge decides,
and the queue of the third test must be redone with the repaired manager):

| skeleton | from where | target | band | outcome | expansions |
|---|---|---|---|---|---:|
| current | test 3 (C) | GAB_21_22_10 = AB_21_22_10 | 21–22 | stalled | > 3.6·10¹⁰ |
| current | test 3 (C) | GNB_19_20_033 | 19–20 | closed | 3.0·10⁷ |
| current | test 1 (list at 1 024 MiB) | AB_23_24_25 | 23–24 | closed | 3.7·10⁸ |
| current | test 1 (list at 1 024 MiB) | AB_23_24_37 | 23–24 | closed | 1.2·10⁹ |
| current | test 1 (list at 1 024 MiB) | AB_23_24_07 | 23–24 | open moving | > 1.8·10¹¹ |
| current | test 1 (list at 1 024 MiB) | BB_21_22_12 (kind B) | 21–22 | closed | 3.0·10⁸ |
| minimum cost | test 3 (N) | SAB_21_22_117 | 21–22 | open moving | > 3.7·10¹⁰ |
| minimum cost | test 2 (rule of test 2) | SAB_19_20_177 | 19–20 | closed | 1.6·10⁹ |
| minimum cost | test 2 | SAB_21_22_138 | 21–22 | closed | 1.0·10⁹ |
| minimum cost | test 2 | SAB_23_24_029 | 23–24 | closed | 4.3·10⁹ |
| minimum cost | test 2 | SAB_19_20_082 | 19–20 | closed | 8.5·10⁸ |

Summary: **current skeleton** 6 distinct targets (AB_21_22_10 and GAB_21_22_10 are the same
position): 4 closed (3·10⁷ – 1.2·10⁹), 1 stalled, 1 open moving. **Minimum-cost skeleton**
5 targets: 4 closed (8.5·10⁸ – 4.3·10⁹), 0 stalled, 1 open moving.

What these numbers can say: that in both skeletons most of Black's hard exits
close in a few minutes and with 10⁸–10⁹ expansions, and that in both there is at least one exit
that goes beyond 3·10¹⁰. What they cannot say: which of the two costs less; with 4 + 4 closed and
targets taken with three different rules, no difference is distinguishable from chance.

## 11. The hard exits with the repaired manager (prepared, not yet launched)

The manager with the two remedies for the stalls (`crea --consumo stima --linea dividi`,
`BLOCCO_DEL_GESTORE.md` of the copy `dama-blocco`) redoes the queue of the third test, target by
target, to compare old and new manager; then the stalled or open targets of tests 1 and 2.

**Rules, fixed before the first run** (script `tools/libro/cluster/uscite_05_pilota_nuovo.sh`,
supervision `pilota_uscite.py sorveglia2`):

- recommended configuration (as 8.1) plus `--consumo stima --linea dividi`; the manager trace
  carries the `radice` line (pn, dn, open, proved, refuted, split, jobs consumed and decided);
- **early stop**: a target stops after **30 minutes without a new `radice` line**
  (no change of the logical state), whatever the slots are doing; «fermato:
  nessun avanzamento da 30 minuti» ("stopped: no progress for 30 minutes") is recorded with the minute. Active only after the first `radice` line (with a
  manager that does not write it, off);
- **stricter extension at 100 minutes** (after SAW_21_22_044, 9.6): one goes beyond only if,
  in the last third of the run, the closed nodes grew, **or** at least 10
  more jobs were decided, **or** the run used on average more than 2 cores; otherwise it stops as open;
- **cap** of a run: 200 minutes, a parameter (`tools/libro/_carico_uscite/tetto_minuti`), so that a
  later run can give more time to the few that keep moving;
- everything else as 36957/36962: root certificate checked in the folder with the closure
  only, trajectory every 3 minutes, CPU received, `avanzamento.txt` (with the outcome of the check and the
  decisions of the supervision in the «fine» line).

**Queue** (`pilota_nuovo.txt`, sha256 `69a1eb063361bbd70b03f8365cd67c8b96bf82453193f785f4fcd601744aa440`,
50 targets): rows 1–42 are exactly the queue of the third test (same order; the 42 rows
have the sha256 `304c8f16…f14e` of 10); then AW_23_24_35, BW_19_20_03, AB_23_24_07 (test 1; AB_21_22_10
is already in the queue as GAB_21_22_10) and SAW_23_24_017, SAW_23_24_010, SAW_21_22_044, SAW_19_20_198,
SBW_17_18_031 (test 2). SAB_21_22_127 (test 2, running) is added at the end if it ends open.

The supervision was tested on synthetic traces (stop after old `radice` lines, incomplete
trailing line ignored; off without `radice` lines; extension granted for +12 jobs
decided and for 4.4 cores, denied with one more job and one core).

**Launched** (17 November, ~16:40): long job **37061**, cpu05 empty, 28 cores, 1 800 minutes,
190 GB, on the branch with the repaired manager (HEAD aa52e65 = main + `opus/blocco` edeca48). The queue is
the fixed one (50 targets, sha256 `69a1eb06…a440`); SAB_21_22_127 was not added (at the time
of submission it was still running in the second test). Before submission the supervision was
checked on a real local run of the manager (without database): the `radice` line has the
documented format (11 fields, the `inizio` ("start") line with the epoch of the launch); fixed the index of the decided jobs
in the stop message, and with several `esegui` ("run") in the same trace the last `inizio` line now applies.

Baseline of the old manager for this queue: 36991 (stopped by the coordinator at 16:20) finished
GAB_21_22_10 (stalled), SAB_21_22_117 (open moving at 200 minutes) and GNB_19_20_033 (closed);
the fourth, SAB_19_20_105, was interrupted. For the other targets of the queue the comparison is with
tests 1 and 2.

### 9.7 Long job 36962, end: balance of the second test

The last target, SAB_21_22_127 (Black, 22 pieces), remained **open and moving at 200 minutes**
(extended: closed 32 → 102, decided 769 → 1 077 between the 66th and the 99th minute): over 1.47·10¹¹
expansions, 239 986 s of CPU, 1 241 jobs, 30% of free slots. The job ended by itself with the queue
empty (17 November, 18:56).

**Final counts of the minimum-cost skeleton (18 targets, old manager)**: **closed 12** (all
`NON_PERDE`, all `VALIDO` in the folder with the closure only), **stalled 3** (SAW_23_24_017,
SAW_23_24_010, SAW_21_22_044), **open moving at 200 minutes 3** (SAW_19_20_198, SBW_17_18_031,
SAB_21_22_127). Cost of the closed: 1.4·10⁸, 6.2·10⁸, 8.5·10⁸, 1.0·10⁹, 1.6·10⁹, 2.1·10⁹, 3.4·10⁹,
4.3·10⁹, 5.3·10⁹, 1.6·10¹⁰, 5.2·10¹⁰, 6.2·10¹⁰ (median ~2.7·10⁹). Current skeleton (test 1, same
manager): closed 16, stalled 3, moving 1, median of the closed ~9·10⁸.

### 11.1 Repaired manager, job 37061: first collection (18 November, ~00:40)

The job started at 17:53 on the 17th (one hour of waiting in the queue), cpu05, node load 1–20 (ours).
13 targets finished: **12 closed, all `NON_PERDE` with certificate `VALIDO`** in the
folder with the closure only, **1 open moving at 200 minutes**; no stop for lack of
progress, no `PERDE_INDIZIO`. Running: SAB_21_22_061.

| # | target | pop. | band | outcome | wall minutes | expansions done | CPU received (s) | mean cores | idle cores | jobs |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | GAB_21_22_10 | C | 21–22 | NON_PERDE, `VALIDO` (extended at 100 min: closed 116 → 338) | 114.7 | 8.9·10¹⁰ | 150 022 | 21.8 | 22% | 1 944 |
| 2 | SAB_21_22_117 | N | 21–22 | NON_PERDE, `VALIDO` | 21.3 | 8.9·10⁹ | 15 534 | 12.1 | 57% | 149 |
| 3 | GNB_19_20_033 | C | 19–20 | NON_PERDE, `VALIDO` | 0.6 | 3.0·10⁷ | 91 | 2.5 | 91% | 24 |
| 4 | SAB_19_20_105 | N | 19–20 | **open, moving at 200 min** (extended: closed 40 → 116, decided 1 382 → 1 923) | 200.1 | > 1.83·10¹¹ | 294 262 | 24.5 | 12% | 3 921 |
| 5 | GAB_17_18_35 | C | 17–18 | NON_PERDE, `VALIDO` | 9.9 | 6.8·10⁹ | 11 661 | 19.6 | 30% | 412 |
| 6 | SAB_17_18_054 | N | 17–18 | NON_PERDE, `VALIDO` | 8.9 | 6.5·10⁹ | 11 061 | 20.8 | 26% | 427 |
| 7 | GAB_21_22_12 | C | 21–22 | NON_PERDE, `VALIDO` | 4.2 | 2.1·10⁹ | 4 380 | 17.3 | 38% | 178 |
| 8 | SAB_21_22_039 | N | 21–22 | NON_PERDE, `VALIDO` | 4.8 | 1.7·10⁸ | 326 | 1.1 | 96% | 14 |
| 9 | GNB_19_20_090 | C | 19–20 | NON_PERDE, `VALIDO` | 1.7 | 7.9·10⁸ | 2 052 | 19.9 | 29% | 239 |
| 10 | SAB_19_20_096 | N | 19–20 | NON_PERDE, `VALIDO` | 3.1 | 1.3·10⁹ | 3 103 | 16.8 | 40% | 209 |
| 11 | GNB_17_18_077 | C | 17–18 | NON_PERDE, `VALIDO` | 4.3 | 2.2·10⁹ | 4 688 | 18.2 | 35% | 271 |
| 12 | SAB_17_18_082 | N | 17–18 | NON_PERDE, `VALIDO` | 14.2 | 1.0·10¹⁰ | 17 727 | 20.7 | 26% | 628 |
| 13 | GAB_21_22_38 | C | 21–22 | NON_PERDE, `VALIDO` | 3.6 | 6.8·10⁸ | 1 217 | 5.6 | 80% | 73 |

(«mean cores» = CPU received / wall seconds; «idle cores» = 1 − CPU received / (28 × wall).
For GAB_21_22_12 and SAB_21_22_039 the line of `avanzamento.txt` has the supervision empty: the manager
finished before the first check of the supervision, which samples every 15 s.)

**Old manager against repaired manager, same targets**:

| target | old manager | repaired manager |
|---|---|---|
| GAB_21_22_10 (= AB_21_22_10) | stalled from the ~60th minute, open at 100 (> 3.6·10¹⁰; twice, 36947 and 36991) | **closed** in 114.7 min, 8.9·10¹⁰ expansions, 22% idle cores |
| SAB_21_22_117 | open at 200 min, in jerks, 86% of free slots (> 3.7·10¹⁰) | **closed** in 21.3 min, 8.9·10⁹ |
| GNB_19_20_033 | closed in 0.6 min, 3.0·10⁷ | closed in 0.6 min, 3.0·10⁷ (identical) |
| SAB_19_20_105 | interrupted after ~49 minutes (36991 stopped) | open moving at 200 min (> 1.83·10¹¹), 12% idle cores |

On the other targets of the queue the old manager has no comparable runs. From the measurements of those
working on the manager (BLOCCO_DEL_GESTORE 2.3): AW_23_24_35 closed in 86 minutes (old: stalled);
SAW_23_24_017 open but moving at 100 minutes (old: stalled). Where the old manager
stalled, the new one keeps the cores busy (12–22% of idle cores in the long runs, against 71–96%).

**Black, current skeleton (C) against minimum-cost skeleton (N), repaired manager, same
definition** (section 10; no conclusion: the choice is up to the person in charge):

| | finished | closed | stopped without progress | open advancing | cost of the closed (expansions) |
|---|---:|---:|---:|---:|---|
| C | 7 | 7 | 0 | 0 | 3·10⁷, 6.8·10⁸, 7.9·10⁸, 2.1·10⁹, 2.2·10⁹, 6.8·10⁹, 8.9·10¹⁰ (median 2.1·10⁹) |
| N | 6 | 5 | 0 | 1 | 1.7·10⁸, 1.3·10⁹, 6.5·10⁹, 8.9·10⁹, 1.0·10¹⁰ (median 6.5·10⁹) |

Comparison with the exact Mann–Whitney test (open ones counted as the most expensive): probability that a
C target costs less than an N one 0.67, two-sided p **0.37**; closed fractions 7/7 against 5/6
indistinguishable. **What they can say**: with the repaired manager Black's hard exits in
both skeletons almost all close, mostly in 1–15 minutes, with 10⁸–10¹⁰ expansions; in
each there is at least one much more expensive target (8.9·10¹⁰ in C, over 1.8·10¹¹ in N). **What they cannot
say**: which skeleton costs less per hard exit; with 7 + 6 targets the difference cannot be
distinguished from chance. The rest of the queue is needed (42 targets in all).

**Distribution of the closing minutes on the repaired manager** (for the fallback rule of the
campaign; the 12 closed of 37061, sorted): 0.6 · 1.7 · 3.1 · 3.6 · 4.2 · 4.3 · 4.8 · 8.9 · 9.9 · 14.2 ·
21.3 · 114.7. **Gap between 21.3 and 114.7 minutes**: ten targets within 15 minutes, one at 21, then a
jump up to 115 (with the measurements of the manager, AW_23_24_35 at 86 minutes would fall in the gap). The open
target (SAB_19_20_105) was still moving at 200.

| initial threshold | closed within the threshold | within 2× | within 4× | within 8× |
|---:|---:|---:|---:|---:|
| 15 min | 10 of 12 | 11 (30 min) | 11 (60 min) | 12 (120 min) |
| 20 min | 10 | 11 (40 min) | 11 (80 min) | 12 (160 min) |
| 30 min | 11 | 11 (60 min) | 12 (120 min) | 12 (240 min) |

With 12 closed it is an indication, not a distribution: the long tail (1 in 12 beyond 100 minutes, plus
the open ones) decides how much work goes to the doublings.

**`radice` lines in the results**: they are already saved. minipilota copies the whole trace, compressed, into
`$OUT/<bersaglio>/<bersaglio>/traccia.tsv.gz` (for GAB_21_22_10: 1 902 `radice` lines, the last at
6 769 s with pn 0). To read them without unpacking the trace, the script of the next launches
(`uscite_05_pilota_nuovo.sh`) now also extracts the `radice` lines alone into `$OUT/<bersaglio>/<bersaglio>.radice.tsv`
before deleting the target's folder (one `grep | awk` line); the running job is not touched.

### 11.2 Repaired manager, job 37061: second collection (18 November, ~03:30)

21 targets finished: **20 closed, all `NON_PERDE` with certificate `VALIDO`** in the folder with the
closure only, 1 open moving (SAB_19_20_105, 11.1); no stop for lack of progress,
no `PERDE_INDIZIO`. Running: SAB_21_22_178 since 03:10. New rows:

| # | target | pop. | band | outcome | wall minutes | expansions done | CPU received (s) | mean cores | idle cores | jobs |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 14 | SAB_21_22_061 | N | 21–22 | NON_PERDE, `VALIDO` | 78.1 | 6.7·10¹⁰ | 108 815 | 23.2 | 17% | 1 751 |
| 15 | GNB_19_20_092 | C | 19–20 | NON_PERDE, `VALIDO` | 24.0 | 9.9·10⁹ | 17 636 | 12.2 | 56% | 305 |
| 16 | SAB_19_20_041 | N | 19–20 | NON_PERDE, `VALIDO` | 20.5 | 1.0·10¹⁰ | 16 795 | 13.6 | 51% | 201 |
| 17 | GNB_21_22_071 | C | 21–22 | NON_PERDE, `VALIDO` | 6.0 | 2.3·10⁹ | 5 522 | 15.3 | 45% | 300 |
| 18 | SAB_21_22_076 | N | 21–22 | NON_PERDE, `VALIDO` | 3.3 | 1.7·10⁹ | 3 831 | 19.5 | 30% | 256 |
| 19 | GNB_19_20_117 | C | 19–20 | NON_PERDE, `VALIDO` | 4.6 | 3.0·10⁹ | 6 313 | 22.9 | 18% | 351 |
| 20 | SAB_19_20_181 | N | 19–20 | NON_PERDE, `VALIDO` | 4.2 | 1.9·10⁹ | 4 071 | 16.0 | 43% | 227 |
| 21 | GNB_21_22_072 | C | 21–22 | NON_PERDE, `VALIDO` | 9.6 | 1.4·10⁹ | 2 598 | 4.5 | 84% | 32 |

**Old manager against repaired**: none of the eight new targets has a run on the old
manager (36991 had stopped at the fourth target); the table of 11.1 stands.

**Black, C against N, repaired manager** (no conclusion: the choice is up to the person in charge):

| | finished | closed | stopped without progress | open advancing | expansions of the closed: median (min – max) | CPU of the closed: median / sum (core-s) | CPU of all the finished (core-s) |
|---|---:|---:|---:|---:|---|---|---:|
| C | 11 | 11 | 0 | 0 | 2.2·10⁹ (3·10⁷ – 8.9·10¹⁰) | 4 688 / 206 182 | 206 182 |
| N | 10 | 9 | 0 | 1 | 6.5·10⁹ (1.7·10⁸ – 6.7·10¹⁰) | 11 061 / 181 264 | 475 526 |

Expansions of the closed, sorted. C: 3·10⁷, 6.8·10⁸, 7.9·10⁸, 1.4·10⁹, 2.1·10⁹, 2.2·10⁹, 2.3·10⁹,
3.0·10⁹, 6.8·10⁹, 9.9·10⁹, 8.9·10¹⁰. N: 1.7·10⁸, 1.3·10⁹, 1.7·10⁹, 1.9·10⁹, 6.5·10⁹, 8.9·10⁹,
1.0·10¹⁰, 1.0·10¹⁰, 6.7·10¹⁰.

Exact Mann–Whitney test (open ones as the most expensive), 11 + 10 targets: probability that a C target
costs less than an N one **0.64**, two-sided p **0.31**. Closed fractions 11/11 against 9/10:
indistinguishable. **What they can say**: with the repaired manager Black's hard exits in both
skeletons almost all close; in both one or two cost 10¹⁰–10¹¹, the rest 10⁸–10¹⁰. The
sum of the CPU is dominated by a few targets (in C a single one, GAB_21_22_10, makes 73%; in N the open
SAB_19_20_105 makes 62% of all the work of N). **What they cannot say**: which skeleton costs
less per hard exit: the median of N is higher, but not distinguishably from chance, and the sum
depends on which target of the long tail happens to be in the sample. With the complete queue (21 + 21) a
factor 3 on the median would probably remain at the limit of distinguishability.

**Total work (core-seconds) per closed hard exit**: median 4 688 (C) and 11 061 (N), i.e. 1.3 and 3.1
core-hours; but the mean is dominated by the tail: 18 744 (C, 5.2 core-hours) and 20 140 (N, 5.6 core-hours) over the
closed ones, much more counting the open ones.

**Closing minutes on the repaired manager** (20 closed, sorted): 0.6 · 1.7 · 3.1 · 3.3 · 3.6 · 4.2 ·
4.2 · 4.3 · 4.6 · 4.8 · 6.0 · 8.9 · 9.6 · 9.9 · 14.2 · 20.5 · 21.3 · 24.0 · 78.1 · 114.7. **Gap between
24 and 78 minutes**: 18 within 24 minutes, then two at 78 and 115 (plus the open one, still moving at 200).

| initial threshold | closed within the threshold | within 2× | within 4× | within 8× |
|---:|---:|---:|---:|---:|
| 15 min | 15 of 20 | 18 (30 min) | 18 (60 min) | 20 (120 min) |
| 20 min | 15 | 18 (40 min) | 19 (80 min) | 20 (160 min) |
| 30 min | 18 | 18 (60 min) | 20 (120 min) | 20 (240 min) |

### 11.3 Repaired manager, job 37061: third collection (18 November, ~12:30)

31 targets finished: **28 closed, all `NON_PERDE` with certificate `VALIDO`** in the folder with the
closure only, **3 open moving at 200 minutes**; no stop for lack of progress,
no `PERDE_INDIZIO`. Running: SAB_19_20_187 since 12:13. New rows:

| # | target | pop. | band | outcome | minutes | expansions done | CPU received (s) | mean cores | idle cores | jobs |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 22 | SAB_21_22_178 | N | 21–22 | **open, moving at 200 min** (extended: closed 49 → 131, decided 997 → 1 930) | 200.1 | > 1.80·10¹¹ | 293 960 | 24.5 | 13% | 3 650 |
| 23 | GNB_19_20_134 | C | 19–20 | **open, moving at 200 min** (extended: closed 196 → 268, decided 1 765 → 2 116) | 200.1 | > 1.73·10¹¹ | 289 789 | 24.1 | 14% | 5 029 |
| 24 | SAB_19_20_196 | N | 19–20 | NON_PERDE, `VALIDO` | 4.9 | 1.7·10⁸ | 323 | 1.1 | 96% | 9 |
| 25 | GNB_21_22_074 | C | 21–22 | NON_PERDE, `VALIDO` | 8.6 | 1.3·10⁹ | 2 257 | 4.4 | 84% | 37 |
| 26 | SAB_21_22_140 | N | 21–22 | NON_PERDE, `VALIDO` | 3.3 | 3.6·10⁸ | 703 | 3.5 | 87% | 48 |
| 27 | GNB_19_20_139 | C | 19–20 | NON_PERDE, `VALIDO` | 5.1 | 1.8·10⁸ | 371 | 1.2 | 96% | 23 |
| 28 | SAB_19_20_120 | N | 19–20 | NON_PERDE, `VALIDO` | 4.3 | 1.5·10⁸ | 282 | 1.1 | 96% | 9 |
| 29 | GNB_21_22_078 | C | 21–22 | NON_PERDE, `VALIDO` | 1.9 | 1.8·10⁸ | 463 | 4.0 | 86% | 49 |
| 30 | SAB_21_22_024 | N | 21–22 | NON_PERDE, `VALIDO` (extended at 100 min: closed 89 → 138) | 105.2 | 9.5·10¹⁰ | 152 286 | 24.1 | 14% | 2 179 |
| 31 | GNB_19_20_153 | C | 19–20 | NON_PERDE, `VALIDO` | 2.5 | 1.4·10⁹ | 3 011 | 20.4 | 27% | 279 |

Several small targets (SAB_19_20_196, SAB_19_20_120, GNB_19_20_139) close with 9–23 jobs and
a single core for 4–5 minutes: the wall time counts for little, the work (core-seconds) is minimal.

**Black, C against N, repaired manager** (no conclusion: the choice is up to the person in charge):

| | finished | closed | stopped without progress | open advancing at 200 min | expansions of the closed: median / sum | CPU of the closed: median / sum (core-s) | CPU of all the finished (core-s) | weight of the two most expensive |
|---|---:|---:|---:|---:|---|---|---:|---:|
| C | 16 | 15 | 0 | 1 | 1.4·10⁹ / 1.2·10¹¹ | 3 011 / 212 284 | 502 073 | 88% |
| N | 15 | 13 | 0 | 2 | 1.9·10⁹ / 2.0·10¹¹ | 4 071 / 334 857 | 923 079 | 64% |

Mann–Whitney test (open ones as the most expensive; Monte Carlo permutations, 20 000), 16 + 15 targets:
probability that a C target costs less than an N one **0.58**, two-sided p **0.45**. Closed fractions
15/16 against 13/15: indistinguishable. **What they can say**: in both skeletons most
of Black's hard exits close in 2–25 minutes with 10⁸–10¹⁰ expansions; the total work is
done almost entirely by a few targets of the tail (in C the two most expensive make 88% of the CPU, in N 64%),
and in both there are open ones that at 200 minutes are still moving. **What they cannot say**: which
skeleton costs less per hard exit. The medians now get closer (1.4 against 1.9·10⁹), and the
difference in the sum depends on how many targets of the long tail happen to be in the sample: 1 or 2 out of 15.

**Closing minutes** (28 closed of 37061, sorted): 0.6 · 1.7 · 1.9 · 2.5 · 3.1 · 3.3 · 3.3 · 3.6 ·
4.2 · 4.2 · 4.3 · 4.3 · 4.6 · 4.8 · 4.9 · 5.1 · 6.0 · 8.6 · 8.9 · 9.6 · 9.9 · 14.2 · 20.5 · 21.3 · 24.0 ·
78.1 · 105.2 · 114.7. In 37061 there is still no closure between 24 and 78 minutes, but **the
gap is not real**: the separate measurement by the coordinator (job 37076, six exits resumed from the saved
state) has closures at 31, 36, 49 and 61 minutes. With 28 points in a long tail such a gap is
compatible with chance; the distribution should be read as «many closures under 25 minutes, then a
continuous tail up to beyond 200».

| initial threshold | closed within the threshold (of 28) | within 2× | within 4× | within 8× |
|---:|---:|---:|---:|---:|
| 15 min | 22 | 25 (30 min) | 25 (60 min) | 28 (120 min) |
| 20 min | 22 | 25 (40 min) | 26 (80 min) | 28 (160 min) |
| 30 min | 25 | 25 (60 min) | 28 (120 min) | 28 (240 min) |

(With the closures of 37076 at 31–61 minutes, the thresholds 15 and 20 with one doubling would catch more.)

**Simple estimate of the work for Black's hard exits** (for the choice, which remains with the person in charge).
Assumptions: (1) the hard exits of each skeleton cost on average like the targets of this queue (kind A,
17–22 pieces, not solved at 10⁸ with 4 096 MiB); the exits at 23–24 pieces and of kind B are not
represented; (2) the targets open at 200 minutes are counted with the CPU already spent: they are **censored**,
so the mean is a **lower bound**; (3) interval: bootstrap of the mean per exit multiplied
by the extremes of the number of hard exits.

| | hard exits (beyond 10⁸) | core-hours per exit, mean (95% CI) | **expected core-hours** (range) | of which from the closed alone | weight of the tail |
|---|---:|---|---|---:|---|
| current skeleton | 2 114 (904 – 6 703) | ≥ 8.7 (0.9 – 20.9) | **≥ 18 400** (850 – 140 000) | 8 300 | the two most expensive: 88% |
| minimum cost | 1 171 (857 – 1 603) | ≥ 17.1 (4.2 – 33.0) | **≥ 20 000** (3 600 – 53 000) | 8 400 | the two most expensive: 64% |

Reading: with today's numbers **the two skeletons have the same order of magnitude of expected work for
Black's hard exits** (about 2·10⁴ core-hours, i.e. ~700 node-hours of 28 cores, as a lower bound): the
minimum-cost skeleton has half the hard exits, but in the sample its exits cost on average twice as much
(two open at 200 minutes instead of one). The range of the current skeleton is much wider, because
the number of its hard exits is uncertain. What decides are the open ones: how much they really cost when they
close, and how many there are.

### 11.4 End of the test on the repaired manager

**Final state.** The coordinator stopped job 37061 on 18 November at 14:10 to free the
slot. **31 targets out of 50 had finished: 28 closed** (all `NON_PERDE`, root certificate
`VALIDO` in the folder with the closure only) and **3 open moving at 200 minutes**; no stop
for lack of progress, no `PERDE_INDIZIO`. The 32nd (SAB_19_20_187, started at 12:13) was
lost with the interruption. **Not run (19)**: SAB_19_20_187 (interrupted), GNB_21_22_094, SAB_21_22_073,
GNB_21_22_097, SAB_21_22_023, GNB_21_22_120, SAB_21_22_000, GNB_21_22_123, SAB_21_22_040,
GNB_21_22_131, SAB_21_22_037 (the last ten of the C/N queue, all at 21–22 pieces), and the eight
stalled or open targets of tests 1 and 2: AW_23_24_35, BW_19_20_03, AB_23_24_07, SAW_23_24_017,
SAW_23_24_010, SAW_21_22_044, SAW_19_20_198, SBW_17_18_031.

**Decision of the user on Black's skeleton: the minimum-cost skeleton.** Reason: «tighter
estimate, and the work on parallel search tackles precisely the difficult positions». With the numbers of
11.3 the expected work for the hard exits is of the same order in the two skeletons (≥ 18 400 against
≥ 20 000 core-hours), but the range of the minimum-cost skeleton is much narrower (3 600 – 53 000
against 850 – 140 000), because the number of its hard exits is better known; the cost remains
concentrated in a few difficult positions, which are the target of the work on parallel search.

**Fallback threshold in the campaign: 30 minutes, with doubling without limit.** On the 28 closed of 37061: 25
within 30 minutes, all within 120 (4×); plus the closures at 31–61 minutes of measurement 37076.

**Test bench for parallel search**: the slow or open exits on the repaired manager.

| target | skeleton | pieces | outcome | minutes | expansions done | CPU received (core-s) |
|---|---|---:|---|---:|---:|---:|
| SAB_21_22_061 | minimum cost (N) | 22 | NON_PERDE | 78.1 | 6.7·10¹⁰ | 108 815 |
| SAB_21_22_024 | minimum cost (N) | 22 | NON_PERDE | 105.2 | 9.5·10¹⁰ | 152 286 |
| GAB_21_22_10 | current (C) | 22 | NON_PERDE | 114.7 | 8.9·10¹⁰ | 150 022 |
| SAB_19_20_105 | minimum cost (N) | 20 | open moving | 200.1 | > 1.83·10¹¹ | 294 262 |
| SAB_21_22_178 | minimum cost (N) | 22 | open moving | 200.1 | > 1.80·10¹¹ | 293 960 |
| GNB_19_20_134 | current (C) | 20 | open moving | 200.1 | > 1.73·10¹¹ | 289 789 |

The FENs are in `tools/libro/_carico_uscite/pilota_nuovo.txt` (data derived from the book, outside the
repository; they are regenerated with `pilota_uscite.py coda3 --seme 20261121`). Results, traces (with the
`radice` lines) and trajectories in `_cluster/uscite/37061/<bersaglio>/`.

