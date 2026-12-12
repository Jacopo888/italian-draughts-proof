> English translation of docs/LABORATORIO_2_STIME_IMPARATE.md as of commit c3577c1. The Italian original is the authoritative text.

# Laboratory 2: initial estimates learned from solved jobs

Ledger of 15 November 2026, copy `lab2/stime`. Code changed: `solver/src/search.*`,
`solver/src/instance*`, `solver/src/tt.hpp`, a few lines of `solver/src/main.cpp` (only the
new options), `solver/CMakeLists.txt` (one new test); new folder `solver/lab2/`
(tools, fitting scripts, models); new test `solver/tests/test_lab2.py`; cluster
job scripts `solver/cluster_jobs/lab2_*.sh`. Measurements only on the cluster, node cpu04,
label `lab2`, one job at a time.

This document is written while the work proceeds.

## In brief

- **What was built.** A job report (`--lab2-dump`) that, at the end of the
  search, writes for thousands of expanded positions their fate (proved, refuted,
  open), the work spent below them and about thirty features computed from the
  bitboards; a fitting tool outside the solver (numpy); an integer model
  (sums of linear terms and tables) that the solver reads from a file
  (`--lab2-modello`, `--lab2-tau`) and applies as factors to the initial numbers of
  laboratory 1, in place of the hand-made pieces rule.
- **The signal**: the observed cost (log2 of the expansions) of the closed positions, for the
  proved and for the refuted ones separately, **plus** the probability of being proved.
  Without the probability the model gets worse (section 7.1: selection bias); with the
  probability it is the first that beats the hand-made rule.
- **Single jobs, on the two never-seen ladders** (job 36734, 156 jobs): at 10^8
  expansions **94 solved against 88** for the hand-made rule (and 84 for laboratory 1), **6
  more and none fewer**, **1.30 times fewer expansions** on the common ones (1.28 at 10^7); cost
  per expansion +12%, so about 1.16 times in time. All 353 certificates `VALIDO` ("valid").
- **Inside the manager** (jobs 36735, 36737) the result is **irregular**: the target
  that the pieces rule slowed down becomes fast again (P18_0W 154 → 68 s), two targets never
  closed before now close (P16_2B, P16_3W, `PERDE_INDIZIO` ("loses, hint")), P18_2B 1.6 times faster; but
  six targets are slower by 2% to 24%, because of the cost per expansion. At 20–22 pieces
  neither configuration closes.
- **The wall does not move by one step**: 24 pieces remain out of reach for a 10^8
  job; the model adds about one job in twelve between 16 and 22 pieces. It is a factor of 1.2–1.3
  over the hand-made rule, not a change of scale.
- **Recommendation**: on single, long jobs the model is better than the hand-made rule;
  inside the manager it is not yet better in time. I recommend it as an option for long
  jobs and as the basis for the next step (cost per expansion, data collected with the
  new guide), not yet as a replacement for the pieces rule in the manager
  configuration (section 11).
- **Second iteration** (at the end of the document, "Second iteration"): the configuration now
  declares the model (defect closed, tested); overhead per expansion from 7% to 3–5.5%
  with identical decisions; single jobs 1.13 times faster than the pieces rule on the
  common ones at 10^8, plus 6 solved; refits (data collected with the model, open positions
  as censored) with no gain or worse; in the manager, ABBA, mean 1.07 but six targets out of
  ten slower: **the model does not yet replace the pieces rule in the manager**.

## 1. The problem in simple words

The solver (df-pn) gives every new position two numbers: how much it "costs" to prove that
side X does not lose (proof number) and how much it costs to prove the opposite (disproof
number). Among the possible moves it tries first the one that seems to cost less. Today these
numbers come from hand-made rules: mobility and material (laboratory 1) and, since yesterday, a
factor of 1.5 for every piece above 10 (`--lab-pezzi 3/2 --lab-pezzi-dn 3/2`,
PUNTA_MOTORE §5). The task of this laboratory: replace or complement the hand-made rule
with an estimate **tuned on the data** of solved jobs, and measure on positions never used to
tune it how far it moves the pieces wall.

## 2. The training signal, and why

**What the search needs.** In a node where X is to move (OR node) df-pn tries first
the child with the smallest proof number; where the opponent is to move (AND node), the child
with the smallest disproof number. To choose well the order of independent
alternatives the right rule is "cost divided by probability of success" (try first what
costs little **and** often succeeds). The proof number of a child should therefore grow with
the cost of proving it, and the disproof number with the cost of refuting it; the numbers
are then summed (in AND nodes for proof, in OR nodes for disproof) and compared
with thresholds: they must have a consistent scale across siblings and across depths.

**What finished jobs know.** At the end of a job (solved or not) the solver's
table contains hundreds of thousands of **expanded** positions with their fate: some
proved (X does not lose), others refuted, others still open; and for each one the field
`lavoro`, i.e. how many expansions were spent below it in the whole job (including
repeated visits). This is the true cost that the search paid to close that
position, with today's guide.

**Choice.** The signal is the **observed cost** (`lavoro`) of the closed positions:

- for proved positions, log2 of the cost of proving them → estimate of the proof number
  factor;
- for refuted ones, log2 of the cost of refuting them → disproof number factor;
- proved yes / no → probability of success (optional in the model, parameter λ).

The model learns the **correction** relative to the numbers of laboratory 1 (mobility and
evaluation with forced captures): the target is log2(cost) − log2(laboratory 1 number).
Thus the hand-made pieces rule is a special case of the model (a single feature,
"pieces above 10", with weight log2 1.5), and the model can only add information.

Discarded: the "true" proof numbers of the solved subtrees (one would need to rebuild the minimal
proof tree from a graph with transpositions, costly and not available for refutations
"according to the hints"); the proved/refuted outcome alone (it says nothing about the cost, which is
what df-pn sums); the expansions of the whole job (one datum per job: too few).

**Two declared limits.** (1) The observed cost depends on the guide with which it was
collected (the pieces rule): the model learns "how much it costs with today's guide".
(2) The positions still open at the end of the job are "censored" data (cost greater than the work
spent, unknown outcome): they do not enter the fit; this pushes the estimates towards the positions
that close.

**Scale.** The cost in expansions and the df-pn numbers do not have the same unit: a node
just expanded has as its number the sum (or the minimum) of the children's numbers, not the expansions
it will cost. The model gives the shape (which features matter and how much, in bits of
cost); a single number, the **temperature** τ, brings the cost bits into the scale of the numbers
(applied factor 2^(τ·c)). The hand-made rule corresponds to τ ≈ 0.35 on the pieces slope alone
(1.5 per piece against a cost that grows about 3 times per piece). τ is chosen
on **validation** positions (seeds different from those of training and from those of the
two test ladders), never on the ladders.

## 3. Tools built

- `--lab2-dump <file>` (solver): at the end of the search, for the root and for two
  samples of the expanded nodes left in the table (one uniform of about G nodes, chosen with a
  hash of the position; one with all nodes of work ≥ T, with T the smallest power of
  two that keeps at most G of them, because large subtrees are rare and a uniform sample would
  miss them), writes one line for the node and one for each child: state at the end of the job,
  presence in the archive, work, features and key. It only reads: same
  counters, same files, same certificate (tested by test `lab2`, L4). Cost: one
  scan of the table and a few thousand move generations, after the search.
- `--lab2-modello <file>`, `--lab2-tau a/b` (solver): the model's factors applied
  to the laboratory 1 numbers of every new position (`iniz_lab`, `search.cpp`). Like every
  initial estimate it decides only the order of the search: the result is always a finite pair
  in [1, MAXF], never "solved", never read by classification, archive, closure or
  extraction (same argument as LABORATORIO_1 §3); every certificate goes through the
  verifier. With the options absent the search is as before.
- `solver/lab2/`: `banco.py` (single jobs on the node, training lines, tables per
  step), `dati.py` (reading the lines), `adatta.py` (fitting and diagnostics, numpy),
  `modello.py` (exact integer evaluation of a model file, identical to the solver:
  checked by test `lab2`, L3), `README.md` (model format).

## 4. The features

All seen from side X (colours swapped when X is Black), computed with a few popcounts
on the bitboards and two move counts (`lab2_features`, `instance_dama.cpp`; the list
`enum Lab2Feature` in `instance.hpp`): X to move; pieces, and pieces at the end of the forced
captures; men and kings of X and of Y and their differences; sum of the rows advanced
by the men of X and of Y and the difference ("tempo"); men one or two rows from
promotion; men on their own back row (guard); moves of the side to move and
of the other side on the same position; capture available for one and for the other; class
of the laboratory 1 evaluation (−2..2, already computed); blocked men (no simple
forward move); pieces on the 8 central squares; pieces above 10 after captures; pieces of the
more numerous side.

Cost at search time: the features use the mobility and the class that the
laboratory 1 evaluation already computes; in addition a count of the other side's moves,
two capture tests and about twenty popcounts (measurement of the cost per expansion in the tables
of section 7).

## 5. The data (job 36727)

- **Training**: `campiona-gioco` with new seeds (333400 + pieces), 30 positions per
  step at 12, 14, 16, 18, 20, 22 pieces, both goals: 360 jobs
  (`solver/lab2/addestramento.txt`; the positions of the two test ladders are excluded by
  construction, none coincided). One job each with the guide of PUNTA_MOTORE
  (laboratory 1 + `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`), 3·10^7 expansions, 4 GiB table,
  database 2–10, training lines with G = 400. Solved 235 out of 360 (58, 56, 49, 42, 22,
  8 per step); 184 certificates, all `VALIDO`. Lines brought back: 23 MB compressed.
- From the lines: **181 566 expanded positions with known fate** (124 702 proved, 56 864
  refuted), deduplicated per job; 235 325 sibling groups. Unsolved jobs also
  contribute: their closed subtrees are valid data.
- **Validation**: seeds 444400 + pieces, 12 positions per step at 14–22 pieces, both
  goals, 120 jobs (`solver/lab2/validazione.txt`), 3·10^7 expansions. It serves only to
  choose among models; the two ladders are never used for choosing.

The two reference guides on validation (job 36727; "solved" = `NON_PERDE` ("does not lose") with
valid certificate + `PERDE_INDIZIO`):

| Step | laboratory 1: solved | + pieces rule: solved | expansions on the common ones, lab. 1 → pieces (M) |
|---|---:|---:|---|
| 14 | 23 / 24 | 23 / 24 | 25.3 → 19.9 |
| 16 | 21 / 24 | 21 / 24 | 67.0 → 45.6 |
| 18 | 18 / 24 | 19 / 24 | 144.3 → 108.9 |
| 20 | 5 / 24 | 9 / 24 | 22.4 → 90.4 (on different sets of common ones) |
| 22 | 2 / 24 | 5 / 24 | 12.2 → 63.5 |
| all | 69 / 120 | 77 / 120 | geometric mean of the ratio 1.69 in favour of the pieces |

The pieces rule is confirmed on new positions (8 more jobs out of 120, none fewer).

## 6. The model and the first fit

**Form.** Additive model: for each node type (OR, AND) and for each output (c_p, c_d,
z) a sum of linear terms (pieces, pieces above 10, advancement sums) and of tables
indexed by a feature limited to an interval (class, mobility, captures,
material differences, kings, men near promotion, guard, blocked, centre,
tempo). It is a "linear model with tables": at search time it is about twenty reads and
integer sums. Fit: least squares with a small penalty (ridge) for c_p and c_d,
penalized logistic regression for z (`adatta.py`). The linear terms on pieces and
advancement serve to **extrapolate** to 24 pieces, which is not in the data: a table on
pieces would stay flat beyond the last value seen.

**Quality of the fit** (one fifth of the roots held out from the fit; R² of the
log2 of the cost, corrected for the laboratory 1 numbers):

| Node, output | held-out examples | R² model | R² of the pieces rule alone | cost slope per piece |
|---|---:|---:|---:|---:|
| AND, c_p | 4 000 | 0.68 | 0.25 | 1.60 bit |
| AND, c_d | 7 760 | 0.38 | 0.17 | 1.21 bit |
| OR, c_p | 15 728 | 0.48 | 0.22 | 1.26 bit |
| OR, c_d | 2 241 | 0.66 | 0.20 | 1.74 bit |

The model explains the cost of a position two or three times better than the pieces rule
alone. The observed slope (1.2–1.7 bits per piece, i.e. a cost that doubles or triples
for every extra piece) confirms the order of magnitude of the ladder (ten times every two
pieces), and shows that the hand-made rule (0.58 bits per piece) uses about a third of it: it is the
value τ ≈ 0.35 of section 2.

**An indicator that does not work: the order of siblings seen a posteriori.** I tried to
measure on the data "how often the child with the smallest number is a good one" in the nodes
where the search knew both a good child and a bad one. It is a **biased**
indicator: a bad sibling is known only because the guide that collected the data
tried it (often first) and failed; when the guide chooses well, the bad siblings
stay unexplored and do not appear. Indeed the indicator rewards what is furthest from the
collecting guide: laboratory 1 50%, pieces rule 30%, regression model 17–28%,
and a model fitted precisely on these pairs ("rank", only 1 066 + 730 pairs) 68–83%.
I do not use it for choosing: the choice is made with real searches on validation (section 7).

## 7. Iterations on validation

### 7.1 First round (job 36728): the fitted models worsen the hand-made rule

Seven candidates on the 120 validation jobs, 3·10^7 expansions, against `p32` (laboratory 1
+ pieces rule; counters identical to those of job 36727). Models fitted on all
360 training roots (`solver/lab2/candidati/`): `p1` = only "pieces above 10"
(the hand-made rule, but with estimated slopes, one per node and output); `b1` = base terms
(pieces, class, mobility, captures, material, kings); `r1` = all terms; `k1` = `r1` with
c_p of AND nodes and c_d of OR nodes fitted on the order of siblings (biased indicator
of section 6).

| Variant | solved / 120 | more / fewer than p32 | geom. mean of the ratio of expansions on the common ones (> 1 = better than p32) | µs per expansion (median) |
|---|---:|---|---:|---:|
| **p32** (reference) | **77** | — | 1.00 | 2.19 |
| p1, τ = 3/8 | 74 | 0 / 3 | 0.98 | 2.68 |
| r1, τ = 1/4 | 71 | 0 / 6 | 0.62 | 2.43 |
| r1, τ = 3/8 | 67 | 0 / 10 | 0.52 | 2.57 |
| r1, τ = 1/2 | 62 | 0 / 15 | 0.34 | 2.66 |
| b1, τ = 3/8 | 68 | 0 / 9 | 0.60 | 2.51 |
| k1, τ = 1/2 | 56 | 0 / 21 | 0.30 | 3.26 |
| k1, τ = 1 | 21 | 0 / 56 | 0.12 | 4.47 |

No certificate rejected. Reading, without extenuating circumstances:

- **No fitted model beats the hand-made rule; more features, worse.** The model
  with pieces alone (`p1`) almost equals it (0.98, three fewer jobs): it is the same rule
  with estimated slopes, and τ = 3/8 brings it back to about 0.6–0.9 bits per piece.
- The "rank" model, fitted on sibling pairs, is the worst: it confirms that
  the indicator of section 6 rewards the opposite of the guide that collected the data.
- The cost per expansion rises by 10–22% (the features computed for every child:
  above all the count of the other side's moves). Corrected after this round: the
  solver computes only the feature groups that the model reads
  (`LAB2_NEED_*`).

**Why the rich model gets worse: a testable hypothesis.** The cost is fitted only on
**proved** positions. But among the proved positions, those in which X seems to be at a
disadvantage (negative class, material down) do not cost more than the others: they were
proved precisely because the disadvantage was only apparent. The model then learns to remove
the penalty that laboratory 1 gives to positions that look lost (+32 to the proof
number) and the search goes back to trying first moves that usually fail. It is the
selection bias of the "cost given success" signal: the cost must be combined with the
probability of success (λ = 1, the −log2 P term of section 2), or the
features that predict success must be kept out of the cost regression.
The second round tries both.

### 7.2 Second round (job 36730): with the probability of success the model beats the rule

Same 120 jobs. New candidates: `r1l` = `r1` with λ = 1 (the proof number grows also
with −log2 P(proved), the disproof number with −log2 P(refuted), P estimated by the
logistic regression on the same terms); `c1` = only "cost" features (pieces,
mobility of both sides, captures, advancement, men near promotion, guard, blocked,
centre: no class or material); `c1l` = `c1` with λ = 1; `r1p` = `r1` applied to the proof
number only. (The solver of this round computes only the features that the
model reads. The wrapper of job 36730 broke off on the local side after submission; the
files were brought back by a one-core recovery job, 36732, which only copies
them.)

| Variant | solved / 120 | more / fewer than p32 | geom. mean ratio of expansions on the common ones | µs per expansion |
|---|---:|---|---:|---:|
| **p32** | 77 | — | 1.00 | 2.19 |
| p1, τ = 1/4 / 3/8 / 1/2 | 76 / 74 / 72 | 0/1, 0/3, 0/5 | 0.85 / 0.98 / 0.85 | 2.30 / 2.35 / 2.38 |
| c1, τ = 3/8 | 73 | 0 / 4 | 0.81 | 2.51 |
| r1p, τ = 1/4 | 71 | 0 / 6 | 0.56 | 2.46 |
| r1l, τ = 1/4 | 76 | 0 / 1 | 0.99 | 2.43 |
| r1l, τ = 3/8 | 76 | 1 / 2 | 1.09 | 2.65 |
| **c1l, τ = 3/8** | **78** | **1 / 0** | **1.17** | 2.47 |

Per step, `c1l` τ = 3/8 against `p32`: 14 pieces 23 and 23, 16 pieces 21 and 21, 18 pieces 20
and 19, 20 pieces 9 and 9, 22 pieces 5 and 5 (ratio of expansions on the common ones at 22 pieces 1.26).

Reading:

- **The hypothesis is confirmed.** The same rich model goes from 67 to 76 solved by adding
  the probability (`r1` → `r1l`), and the model without the features that predict
  success, with the probability apart, is the first that beats the hand-made rule: one more job,
  none fewer, 1.17 times fewer expansions on the common jobs.
- **The gain is small and must be paid for**: the cost per expansion rises by 13% (2.47 against
  2.19 µs: the count of the other side's moves and the geometric features for
  every new position). In time, 1.17 / 1.13 ≈ 1.04: almost even.
- The sign matters more than the form: the same terms, with or without the
  probability term, separate the worst (r1, 0.52) from the best (c1l, 1.17).

### 7.3 Third round (job 36733): temperature, weight of the probability, light features

| Variant | solved / 120 | more / fewer than p32 | geom. mean ratio | µs per expansion |
|---|---:|---|---:|---:|
| p32 | 77 | — | 1.00 | 2.18 |
| c1l, τ = 1/4 | 77 | 0 / 0 | 1.18 | 2.40 |
| c1l, τ = 3/8 (round 2) | 78 | 1 / 0 | 1.17 | 2.47 |
| c1l, τ = 1/2 | 69 | 0 / 8 | 0.72 | 2.45 |
| c1l with λ = 2, τ = 3/8 | 76 | 0 / 1 | 1.11 | 2.52 |
| l1l (without moves and captures of the other side), λ = 1, τ = 3/8 | 77 | 1 / 1 | 1.14 | 2.42 |
| pz1 (cost: pieces only; probability: all terms), τ = 3/8 | 75 | 1 / 3 | 1.20 | 2.58 |
| r1l, τ = 1/2 | 68 | 0 / 9 | 0.72 | 2.88 |

- τ between 1/4 and 3/8 is a plateau (77–78 solved, 1.17–1.18); at 1/2 eight jobs are lost:
  the same threshold as the hand-made rule (×3 per piece was ruinous, PUNTA_MOTORE §5).
- λ = 1 is enough; λ = 2 does not help.
- Removing the other side's moves does not measurably reduce the cost per
  expansion (2.42 against 2.40–2.47): the 10–13% overhead comes from the rest (reading the
  model, geometric features, three outputs for every new position).

**Choice, with the rule fixed before looking at the ladders (most solved on validation,
on ties fewer expansions; no job lost relative to p32):** `c1l`, τ = 3/8, i.e.
`--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8` on top of the laboratory 1 options
(without `--lab-pezzi`). It is the model copied into `solver/lab2/modello.txt` (fitted on all
360 training roots).

## 8. The two test ladders, single jobs (job 36734)

First and only time the model sees the ladders. All 156 jobs (84 of the ladder,
72 of the held-out ladder), one worker each, 4 GiB table, database 2–10, 26
processes on the node (cpu04, no other job; load 5–21 = the processes themselves). Three guides:
`racc` (laboratory 1), `p32` (+ pieces rule), `modello` (laboratory 1 +
`--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8`). 936 runs, 353 certificates,
**all `VALIDO`**, no errors.

**Solved** (`NON_PERDE` with valid certificate + `PERDE_INDIZIO`), per step; `P` = ladder,
`Q` = held-out ladder, 12 jobs per cell:

| Step | 10^7: racc | p32 | modello | 10^8: racc | p32 | modello |
|---|---:|---:|---:|---:|---:|---:|
| P 12 | 12 | 12 | 12 | 12 | 12 | 12 |
| P 14 | 10 | 10 | 10 | 10 | 10 | 10 |
| P 16 | 7 | 7 | 7 | 8 | 9 | **11** |
| P 18 | 5 | 5 | **6** | 10 | 11 | **12** |
| P 20 | 1 | 2 | **3** | 3 | 3 | **4** |
| P 22 | 0 | 1 | 1 | 4 | 4 | **5** |
| P 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q 14 | 10 | 10 | 10 | 11 | 11 | 11 |
| Q 16 | 7 | 7 | 7 | 9 | 9 | 9 |
| Q 18 | 5 | 5 | 5 | 8 | 9 | 9 |
| Q 20 | 2 | 3 | 3 | 6 | 6 | 6 |
| Q 22 | 1 | 1 | 1 | 3 | 4 | **5** |
| Q 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| **all (156)** | 60 | 63 | **65** | 84 | 88 | **94** |

**Against p32** (the hand-made rule), on the jobs solved by both:

| Budget | more / fewer | expansions on the common ones, p32 → modello | geom. mean of the ratio (common ones ≥ 10^6 expansions) | µs per expansion (median), p32 → modello |
|---|---|---|---:|---|
| 10^7 | 2 / 0 | 84.0 → 67.8 M | 1.28 (22 jobs) | 2.81 → 2.97 |
| 10^8 | **6 / 0** | 1 010 → 788 M | **1.30** (47 jobs) | 1.98 → 2.21 |

Per step at 10^8 (geometric mean of the ratio of expansions on the common ones, model
against p32): P14 1.17, P16 1.22, P18 1.27, P20 1.25, P22 1.09; Q14 2.68, Q16 1.33, Q18 1.33,
Q20 1.24, Q22 1.47. Laboratory 1 alone (`racc`) against p32: 0.63 and 4 fewer jobs,
as in PUNTA_MOTORE.

Reading:

- **The learned model beats the hand-made rule on both never-seen ladders**: six
  more jobs at 10^8 (P16 ×2, P18, P20, P22, Q22), none fewer, and 1.3 times fewer
  expansions on the common jobs, uniformly from 14 to 22 pieces. It is consistent with the
  validation (1.17), a little better.
- **The price**: the cost per expansion rises by 11–12% (2.21 against 1.98 µs at 10^8). In
  time the gain on the common ones is therefore about 1.3 / 1.12 ≈ 1.16 times; the six extra jobs
  remain.
- **Dispersion**: at 10^8, on the 47 common ones, the ratio ranges from 0.78 (the model slower, one
  job) to 3.0; no job costs the model more than 1.5 times p32. By outcome: on the
  proofs (`NON_PERDE`, 35 jobs) 1.22; on the refutations according to the hints
  (`PERDE_INDIZIO`, 12) 1.58. The same imbalance is there on validation (1.07 and 1.50): the
  model helps above all to recognize early the positions lost for X, thanks to the
  probability term. Of the six extra jobs, three close near the budget (97–99 million
  expansions): P16_1B, P18_4W, Q22_4W; the other three with margin (P16_3W 81, P20_2B 59, P22_2B
  76 million).
- **The wall does not move by one step**: at 24 pieces no guide solves a job in
  10^8 expansions; between 18 and 22 pieces the model adds about one job in twelve per
  step. It is a factor, not a change of scale: the same order of magnitude as the hand-made rule
  relative to laboratory 1.

## 9. Inside the manager

Recommended configuration of PUNTA_MOTORE §7.3 (`finale`: pn policy, window 168,
continuation, factor-4 chains, light report, `--perdite indizio`, `--dividi utile`,
maximum budget 256 B0, `--memoria-gb 160`, service, 28 processes, workers with
`--lab-pezzi 3/2 --lab-pezzi-dn 3/2`) against the same with the model in place of the pieces
rule (`modello`: `--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8`). For each
target first `finale`, then `modello`; time limit that of the manager's lists.
Script `solver/cluster_jobs/lab2_04_gestore.sh`.

### 9.1 The 16 to 22 piece targets that close in minutes (job 36735)

Node cpu04 with no other jobs (load at the start 3.0: the tail of the previous job, finished
a minute before; then 1–9, the processes of the runs themselves).

| Target (limit) | finale: time (s) | modello: time (s) | ratio | finale: jobs, expansions, CPU (s), µs/exp. | modello: jobs, expansions, CPU (s), µs/exp. |
|---|---:|---:|---:|---|---|
| **P18_0W** (180) | 154 | **68** | **2.26** | 204, 778 M, 1 482, 1.91 | 188, 501 M, 1 041, 2.08 |
| P18_2B (240) | 173 | 107 | 1.62 | 36, 111 M, 216, 1.94 | 29, 60 M, 135, 2.25 |
| **P16_2B** (180) | not closed | **177, `PERDE_INDIZIO`** | > 1.0 | 39, 111 M, 183 | 41, 106 M, 200 |
| **P16_3W** (180) | not closed | **172, `PERDE_INDIZIO`** | > 1.0 | 75, 234 M, 404 | 67, 165 M, 326 |
| P16_0W (480) | 239 | 245 | 0.98 | 90, 481 M, 849, 1.77 | 87, 457 M, 912, 2.00 |
| P16_1B (480) | 211 | 241 | 0.88 | 109, 508 M, 911, 1.79 | 108, 505 M, 1 052, 2.08 |
| P18_4W (480) | 209 | 237 | 0.88 | 174, 664 M, 1 268, 1.91 | 159, 679 M, 1 376, 2.03 |
| P18_5W (240) | 102 | 114 | 0.89 | 254, 688 M, 1 397, 2.03 | 241, 620 M, 1 344, 2.17 |
| P22_0B (240) | 92 | 114 | 0.81 | 125, 345 M, 703, 2.04 | 120, 327 M, 726, 2.22 |
| P22_2W (240) | 53 | 70 | 0.76 | 119, 314 M, 612, 1.95 | 117, 311 M, 686, 2.21 |

(After job 36734 the model evaluation was rewritten in a single pass
over the features for the three outputs, `Lab2Model::fuse`: same integers, hence same
decisions — test `lab2`, L3, compares the factors with the independent evaluation of
`modello.py` — but a little less work; the manager runs and the test net use this version.)

All certificates `VALIDO` (verifier unmodified, folder with the closure only).
The `finale` times repeat those of PUNTA_MOTORE §7.1 within 6% (P18_0W 145 → 154,
P16_0W 242 → 239, P16_1B 209 → 211, P18_4W 212 → 209, P18_5W 102, P22_0B 88 → 92,
P22_2W 52 → 53): it is the run-to-run dispersion.

Reading:

- **The target that the pieces rule slowed down becomes fast again**: P18_0W from 154 to 68
  seconds (before the pieces rule: 74). The two targets that no configuration
  closed in three minutes (P16_2B, P16_3W: positions lost for the goal) now close,
  narrowly, with `PERDE_INDIZIO`. P18_2B 1.6 times faster.
- **On the other six it is slower by 2% to 24%**, while generally doing fewer expansions
  (P18_5W −10%, P22_0B −5%, P16_0W −5%): the difference is the **cost per expansion**,
  7–16% higher (CPU µs per expansion 2.00–2.22 against 1.77–2.04). Inside the manager the
  jobs are short and the model's gain in expansions (1.3 on long single jobs)
  is small here, so the overhead weighs.
- Geometric mean of the times on the eight that both close: 1.05 in favour of the model;
  plus the two closed only by the model. Like the pieces rule (PUNTA §7.2), the result
  inside the manager is **irregular**: it changes which targets do better, not all of them.

### 9.2 The 20 and 22 piece targets that do not close (job 36737)

Node cpu04 with no other jobs (load at the start 0.7; during the runs 21–25 = the 28
workers).

| Target (limit) | Run | Outcome | Jobs | Expansions | of which redone | Worker CPU (s) | µs/exp. | Free slots | Abandons for memory | Peak PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W (20 min) | finale | not closed | 322 | 14.3 billion | 46% | 25 233 | 1.77 | 13% | 74 | 156 |
| | modello | not closed | 314 | 12.7 billion | 50% | 25 007 | 1.96 | 12% | 69 | 158 |
| P22_3B (25 min) | finale | not closed | 384 | 18.2 billion | 46% | 31 203 | 1.72 | 12% | 95 | 142 |
| | modello | not closed | 382 | 16.6 billion | 48% | 31 670 | 1.90 | 12% | 94 | 147 |

**Neither configuration closes these targets**, as in PUNTA §6.2. With the
model, in the same time, 9–11% fewer expansions are done (the cost per
expansion); memory and redone work (46–50%) are the same. From these runs one cannot
say whether the model is closer to closure: the manager gives no measure of "how much is
missing".

## 10. Test net and determinism

Job **36739** (cpu04), `solver/cluster_jobs/punta_03_rete.sh` on the final code:
**`RETE VERDE`**.

- Compilation `-Wall -Wextra` without warnings (solver, verifier, `egdb_tool`); locally
  the two experimental table layouts also compile without warnings
  (`SOLVER_TT_COMPATTA`, `SOLVER_TT_RIGHE`), because of `TT::for_each_entry`.
- Solver suite: 17 tests out of 18; only `ablazione_A` fails, as admitted, with the
  k = 5 PERDE layers at 16/20, 13/20, 13/20 (and 16/20 for m = 2 B) and 229/229 solved with m = 1
  and m = 2. **`contatori_benchmark` and `raccomandate` pass**: with the new options off the
  search is as before.
- New test **`lab2`: passed** (malformed models rejected; three identical runs
  for every job with the model, without and with the 2–8 database; applied factors equal to the
  independent evaluation of `modello.py` for τ = 1 and 3/8; with the training report alone
  counters, `figli.txt` and certificate identical; certificates `VALIDO`).
- Manager suite: 9 modes out of 9 without failures.
- ASan+UBSan: 5 tests out of 5.

Determinism: besides test `lab2`, the runs are repeatable by construction (integer
arithmetic, no source of randomness); the `p32` counters of job 36727 were
found identical in jobs 36728, 36730 and 36733 (same solved, same expansions on the
common ones, 328.3 M).

Certificates of the measurements: 184 + 107 (36727), 1 242 in the three validation rounds (369, 496, 377), 353 on the
ladders (36734), those of the manager runs: **all `VALIDO`** for the unmodified
verifier, no run with an error.

## 11. Recommendation

- **Long single jobs** (isolated worker, budget ≥ 10^7): `--lab-mobilita entrambi
  --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --lab2-modello
  solver/lab2/modello.txt --lab2-tau 3/8` (without `--lab-pezzi`). On two never-seen ladders:
  more solved, none lost, 1.3 times fewer expansions, about 1.16 times in time.
- **Inside the manager**: for now **the configuration of PUNTA_MOTORE §7.3 stays** (pieces
  rule). The model loses no targets there, closes two more and solves the case
  P18_0W, but is slower on six targets out of ten: in time it is worth about 1.05 in geometric
  mean, i.e. it is not a solid choice. Whoever wants to try the model in the manager changes
  only `--opzioni-lavoratore` (same options as the previous point, with the absolute path
  of the model file).
- The pieces rule remains the most predictable choice in the manager; the model is the basis
  to work on (section 12).

## 12. What would be needed to go further

1. **Lower the model's cost per expansion** (today +7–16%). It is what separates the
   gain in expansions (1.2–1.3) from a gain in time also in the manager. The
   features use a count of the other side's moves and loops over the men for every
   new position; a version with incremental features (updated from parent to
   child, like the hash) or tables indexed by square masks would cost little. Exit
   criterion: cost per expansion within 3% of the pieces rule, same decisions.
2. **Collect the data with the new guide and refit** (a second training
   round). The observed cost depends on the guide that produced it; today's data
   come from the pieces rule. Repeating the cycle data → model → data is the normal
   way to remove this dependence; here there was no machine time to do it and
   measure it.
3. **Also use the open positions** (the censored data: cost > work spent, outcome
   unknown), with a censored likelihood instead of discarding them: today the model learns
   only from the positions that close, so it underestimates the hard ones.
4. **More data on the high steps** (20–24 pieces, budget 10^8): the linear terms extrapolate
   beyond 22 pieces without data to confirm it.
5. The true limit remains that of PUNTA_MOTORE §9: redone work (46–50% at 20–22 pieces,
   section 9.2), idle cores on narrow targets, endgames not covered by the database. No
   initial estimate alone moves the wall by one step; this one is worth a fraction of it.

## Residual risks

1. **Inside the manager the model is irregular** like the pieces rule, with the opposite
   sign on different targets (section 9.1).
2. **The model is fitted on positions of 12–22 pieces**: at 24 pieces and beyond it works by
   linear extrapolation (not verified: no guide solves jobs at 24 pieces).
3. **The data come from the pieces rule**: the model learns the cost with that guide.
4. **`configurazione.txt` does not declare the model** (the lines of that file are written by
   `solver/src/output.cpp`, outside my perimeter): the recorded command line
   contains it, but the signature that the service uses to decide whether a job can continue
   another (`continuation_signature`, which excludes the command line) does not see
   `--lab2-modello` and `--lab2-tau`. If within the same manager run the model
   or the temperature were changed between an attempt and its continuation, the service would not
   notice. In normal runs the worker options are fixed; the fix is
   three lines in `config_text` (declare the digest of the model file and τ when
   the option is used), to be done by whoever owns that file.
5. The time measurements are of 26–28 processes on one node: the cost per expansion is
   indicative (dispersion between runs 2–10%, PUNTA §7.1).

## Ledger of the cluster jobs

All with `scripts/cluster/sol_job.sh`, label `lab2`, `SOL_FULLDB=1 SOL_HOST=cpu04`
(except the recovery, one core). Files brought back in `_cluster/lab2/<numero>/`.

| Number | Script | What | Times used? |
|---|---|---|---|
| 36727 | `lab2_01_dati.sh` | binaries; 360 training jobs with lines; validation with `racc` and `p32` | no (counts) |
| 36728 | `lab2_02_validazione.sh` | first round: p1, r1, b1, k1 | cost per expansion indicative |
| 36730 | `lab2_02_validazione.sh` | second round: p1, c1, c1l, r1l, r1p (brought back by 36732) | as above |
| 36732 | `lab2_00_recupera.sh` | copies the files of 36730 (the local wrapper of 36730 had broken off after submission) | no |
| 36733 | `lab2_02_validazione.sh` | third round: τ, λ, light features | as above |
| 36734 | `lab2_03_scala.sh` | the two ladders at 10^7 and 10^8, racc / p32 / modello | as above |
| 36735 | `lab2_04_gestore.sh` (GIRO=1) | manager, ten targets 16–22 pieces | yes (node with no other jobs) |
| 36737 | `lab2_04_gestore.sh` (GIRO=2) | manager, P20_0W and P22_3B | yes |
| 36739 | `punta_03_rete.sh` | test net on the final code | no |

## Tried and discarded

| What | Measurement | Outcome |
|---|---|---|
| Cost fitted on proved positions only, with class and material among the features (`r1`, `b1`) | 7.1, job 36728: 67–71 solved against 77, ratio 0.52–0.62 | negative: removes the penalty from positions that look lost (selection bias) |
| Order of siblings as signal ("rank", `k1`) | 6 and 7.1: biased indicator; 21–56 solved | negative, left in `adatta.py --rango` only as a tool |
| The model on the proof number only (`r1p`) | 7.2: 71 | negative |
| Pieces only with estimated slopes (`p1`) | 7.1, 7.2: 72–76, ratio 0.85–0.98 | equal to or worse than the hand-made rule: the hand-made rule is already well tuned |
| Double weight of the probability (λ = 2) | 7.3: 76, 1.11 | not better than λ = 1 |
| Temperature τ = 1/2 | 7.3: 68–69 | negative (push too strong, like ×3 per piece) |
| Features without the other side's moves (`l1l`) | 7.3: 77, 1.14, cost per expansion unchanged | not useful: that is not where the cost is |

## Options introduced

| Option | What | Default |
|---|---|---|
| `--lab2-modello <file>` | model factors on the laboratory 1 initial numbers (requires `--lab-mobilita entrambi --lab-valutazione quiete`) | off |
| `--lab2-tau a/b` | temperature of the factors | 1/1 |
| `--lab2-dump <file>`, `--lab2-dump-gruppi G` | training lines at the end of the search (does not change the search) | off, G = 2000 |

With all of them off the search is as before (test `lab2` L4; `contatori_benchmark` and
`raccomandate` in the test net, section 10).

## How to reproduce

From the root of the working copy, with Git Bash, one job at a time:

```sh
W="scripts/cluster/sol_job.sh"; D="solver manager core egdb egdb_raw verify ref corpus scripts docs"
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 60 190 solver/cluster_jobs/lab2_01_dati.sh $D          # dati, validazione di riferimento
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 75 190 solver/cluster_jobs/lab2_02_validazione.sh $D   # candidati (variabile LAB2_VARIANTI)
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 115 190 solver/cluster_jobs/lab2_03_scala.sh $D        # le due scale, 10^7 e 10^8
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 120 190 solver/cluster_jobs/lab2_04_gestore.sh $D      # gestore (GIRO=1, poi GIRO=2)
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 120 190 solver/cluster_jobs/punta_03_rete.sh $D        # rete dei test
```

Local fitting (WSL, numpy), from the pack brought back by the first job:

```sh
python3 -I -B solver/lab2/adatta.py _cluster/lab2/36727/righe/p32.pacco.gz --termini costo --lambda 1 \
    --tutti --modello solver/lab2/modello.txt          # il modello raccomandato (= candidati/c1l.txt)
python3 -I -B solver/lab2/adatta.py _cluster/lab2/36727/righe/p32.pacco.gz --termini ricchi --valuta   # diagnostica
python3 -I -B solver/lab2/banco.py --riassunto _cluster/lab2/36734/scale_100000000.json --riferimento p32 --insieme
```

## Files changed

| File | What |
|---|---|
| `solver/src/instance.hpp`, `instance_dama.cpp` | `enum Lab2Feature`, `Lab2Features`, `lab2_features` (features seen from X, groups computed only if the model reads them) |
| `solver/src/search.hpp`, `search.cpp` | `Lab2Model` (reading, fused terms, factors), `lab2_scale`, `lab2_tau`, `Config::lab2`, factors in `iniz_lab`, `Session::lab2_dump` (training lines, called at the end of `solve`) |
| `solver/src/tt.hpp` | `TT::for_each_entry` (reading of all entries, for the lines) |
| `solver/src/main.cpp` | the four `--lab2-*` options (option reading only) |
| `solver/CMakeLists.txt`, `solver/tests/test_lab2.py` | new test `lab2` |
| `solver/lab2/` | `README.md`, `dati.py`, `modello.py`, `adatta.py`, `banco.py`, `modello.txt`, `candidati/`, `addestramento.txt`, `validazione.txt` |
| `solver/cluster_jobs/lab2_*.sh` | the cluster jobs |
| `docs/LABORATORIO_2_STIME_IMPARATE.md` | this document |

The two test ladders (`solver/tests/scala_posizioni.txt`, `scala_tenuta_da_parte.txt`) were
not touched. `_cluster/lab2/` contains the files brought back by the jobs.

---

# Second iteration

Ledger of 15 November 2026, same copy, on top of commit `c013902` (first iteration,
merged into the main branch; test net rerun by the coordinator, job 36740, green). Goal:
turn the gain in expansions (1.30) into a gain in time inside the manager, and
solve more at 20–24 pieces. Same rules: cluster only with the wrapper, label
`lab2`, node cpu04, one job at a time; the two ladders remain test sets.

## S1. The configuration declares the model (defect closed)

**The defect** (Residual risks, point 4): `configurazione.txt` did not contain `--lab2-modello`
nor `--lab2-tau`, so the signature with which the service decides whether an attempt can continue
another did not see them.

**Fix** (authorized, three lines in `config_text`, `solver/src/output.cpp`): when the
model is used, `configurazione.txt` has the line

```
lab2_modello <sha256 del contenuto del file> tau <a>/<b>
```

The model is identified by its **content** (the digest computed when the file is read),
not by its path: the same file copied elsewhere gives the same line, a file changed at the
same path does not. Without a model the line is absent (files as before unchanged). `--lab-pezzi` and
`--lab-pezzi-dn` were already declared (`lab_pezzi 3/2 soglia 10`, `lab_pezzi_dn ...`): no
fix needed, but now they are tested.

**Test** (test `lab2`, new point L5): a `servizio` with a suspended `sessione` receives a
`continua`; accepted if the options are the same, rejected with `configurazione_diversa`
if only the content of the model file changes (same path, one more term), only
τ, if the model is missing, if `--lab-pezzi` or `--lab-pezzi-dn` changes. Six cases out of six right
locally.

## S2. The model's cost per expansion

**Measurement** (`solver/cluster_jobs/lab2_06_costo.sh`): 24 validation jobs at 18–22 pieces,
2·10^7 expansions, p32 and model on the same binary, two repetitions, 24 processes one per
physical core, node with no other jobs; ratio of CPU µs per expansion model / p32
**on the same position** (geometric mean), and a binary with the section timers
(`SOLVER_PROFILE`).

**Where the time went** (job 36742, first-iteration code): section `iniz` 478 ns
per expansion with the model against 124 with the pieces rule; per-job ratio **1.070**
(two repetitions: 1.070 and 1.070; from 0.89 to 1.21). The rest of the 2.5–2.7 µs per expansion is
the same (the differences in `figli`, `quiete`, `hash_prefetch` come from the different tree).
Computing the features cost more than the factors: for every new position a
full count of the other side's moves (`count_successors`), two capture tests of
which one already done by the evaluation, loops per row and a geometric function redone
for every man.

**Interventions, with bit-for-bit identical results:**

- the capture of the side to move is the one that the laboratory 1 evaluation has just
  computed on the same position (remembered in the instance, with the key);
- the other side's moves, when it has no captures, are counted from the bitboards (free squares
  in front of the men, around the kings: in Italian draughts the king moves one square; every
  quiet move gives a different position, so it is exactly `count_successors`); with
  a capture the generator is used as before;
- advancement with three popcounts on precomputed masks, blocked men with a table;
- the model terms summed in a single pass for the three outputs (already in the version
  measured by the manager runs of the first iteration).

**Identity checks:** (1) every line of the training report recomputes the two
fast values with the generator and stops with an error if they differ (`LAB2_NEED_VERIFICA`);
(2) `solver/lab2/identico.py` runs the same jobs with the binary of commit `c013902` and
with the new one and compares outcome line, counters, `figli.txt`, certificate and every byte
of the training lines: 16 jobs out of 16 identical, 34 875 lines (locally, without
database); (3) test `lab2` (L2, L3).

**Result** (job 36744): section `iniz` from 478 to 387 ns per expansion; per-job ratio
**1.031 and 1.030** in the two repetitions (from 0.86 to 1.17), against 1.070 before. The
model's overhead dropped from 7% to 3% in the per-position measurement (the "+12%" measurement
of the first iteration compared different trees, medians over different jobs).

## S3. Data collected with the model's guide, and open positions as censored data

**Data 2** (job 36746, `lab2_07_dati2.sh`; node cpu04, load at the start 1.3, tail of the
previous job). Guide: the first-iteration model (`m1` = `modello.txt`, τ = 3/8)
instead of the pieces rule. Jobs: the 240 training jobs at 12–18 pieces (3·10^7
expansions), **new positions at 20 and 22 pieces** (seeds 555400 + pieces, 40 per step,
both goals, 10^8), **6 new positions at 24 pieces at 10^9** (both
goals). 412 jobs, 226 certificates, all `VALIDO`.

| Step | jobs | solved | NON_PERDE | PERDE_INDIZIO |
|---|---:|---:|---:|---:|
| 12 | 60 | 59 | 47 | 12 |
| 14 | 60 | 56 | 43 | 13 |
| 16 | 60 | 51 | 42 | 9 |
| 18 | 60 | 44 | 34 | 10 |
| 20 (10^8) | 80 | 52 | 40 | 12 |
| 22 (10^8) | 80 | 23 | 20 | 3 |
| 24 (10^9) | 12 | **0** | 0 | 0 |

At 24 pieces **no job closes even with 10^9 expansions**: nine exhaust the
budget (1 100–1 500 seconds), three stop earlier because the 2 GiB archive fills up
(`archivio_pieno`, after 1.7–2.4·10^8 expansions). Their lines (closed subtrees inside
open jobs) enter the data anyway.

**Open positions as censored data** (`adatta.py --censurati K`). In the first
iteration only closed positions were used (181 566); those still open at the end of the job
were discarded (631 152 in the first-iteration data alone: three and a half times more). An
open position says two things: its cost is **greater** than the work already spent, and it is not known
whether it will be proved or refuted. The fit now does K rounds of EM: every open position is
split between "will be proved" and "will be refuted" in proportion to P·S_p(work) and
(1 − P)·S_d(work) (S = probability that the cost exceeds the work, with log2 of the cost
normal around the model's prediction), and enters each cost regression with
the expected value of the log2 of the cost beyond the work spent, weighted by its share; in the
logistic regression with the share as label. Without open positions (K = 0) the fit
reproduces the first-iteration model (up to one unit in 256 in three weights: the
deduplication of the lines is now done over all expanded positions). With the
first-iteration data and K = 3 the form changes little but not uniformly: for c_p of AND nodes the
pieces weight goes from 0.91 to 1.25 bits per piece below 10 and from 1.24 to 1.15 above; the
constant term goes down (the open positions, numerous and with low work, weigh on the
mean). Whether this helps the search only validation can tell.

## S4. The first-iteration model, faster, inside the manager (job 36755)

Same ten targets and same configuration as 9.1, order `finale` then `modello` for each
target (the "A B" half of an ABBA), with the solver of S2 (fast features; same
decisions as the first-iteration model). Node cpu04; load at the start 2.9 (5-minute
average 8.8: a previous job, not mine, finished shortly before); during the runs 1–11, i.e.
the processes of the runs themselves (below the 28 cores).

| Target | finale (s) | modello (s) | ratio | CPU µs/exp. finale → modello | expansions finale → modello |
|---|---:|---:|---:|---|---|
| P18_0W | 154 | **70** | 2.20 | 1.95 → 2.04 | 778 → 501 M |
| P18_2B | 171 | **103** | 1.66 | 1.93 → 2.13 | 111 → 60 M |
| P16_2B | not closed | **169** (`PERDE_INDIZIO`) | > 1.07 | 1.66 → 1.80 | 111 → 106 M |
| P16_3W | not closed | **162** (`PERDE_INDIZIO`) | > 1.12 | 1.71 → 1.86 | 234 → 165 M |
| P16_0W | 251 | 241 | 1.04 | 1.82 → 1.93 | 481 → 457 M |
| P16_1B | 208 | 233 | 0.89 | 1.83 → 2.06 | 508 → 505 M |
| P18_4W | 214 | 242 | 0.88 | 1.96 → 1.95 | 664 → 679 M |
| P18_5W | 101 | 113 | 0.89 | 2.03 → 2.08 | 688 → 620 M |
| P22_0B | 92 | 110 | 0.84 | 2.03 → 2.14 | 345 → 327 M |
| P22_2W | 51 | 68 | 0.75 | 1.90 → 2.08 | 314 → 311 M |

Compared with 9.1 (same decisions, hence same jobs and expansions) the CPU overhead
per expansion inside the manager drops from 7–16% to 0–12% (median 5%), and the times of
`finale` repeat those of 9.1 within 6%. **But the model's times change little**
(P16_0W 245 → 241, P16_1B 241 → 233, P22_2W 70 → 68): on the targets where the model is
slower the CPU does not explain the difference. Example: P22_2W, same expansions (311 against 314
million), worker CPU +8%, time +33%. The time inside the manager depends on **which
jobs finish when** (the critical path, PUNTA §4.6), not on the cost per expansion:
the model changes the order in which the manager's jobs close, and on these targets for the
worse. Reducing the cost per expansion further is not enough to make the model better in
time inside the manager.

## S5. Refit: with the model's guide and with the open positions (job 36763)

Candidates, all with the "cost" features and λ = 1 like the first-iteration
model (`m1`), fitted locally:

- `n0`: only the new data (collected with the model's guide, job 36746), closed positions;
- `a0`: old and new data together, closed positions;
- `n3`, `o3`, `a3`: as above (new, old, together) with the open positions as
  censored data (three EM rounds, S3); `a3` also with τ = 1/4.

Validation (the 120 jobs, 3·10^7 expansions; node cpu04, load at the start 0.7):

| Variant | solved / 120 | more / fewer than p32 | geom. mean ratio of expansions on the common ones | µs per expansion (median) |
|---|---:|---|---:|---:|
| p32 (pieces rule) | 77 | — | 1.00 | 2.18 |
| **m1** (first iteration, fast features) | **78** | 1 / 0 | **1.17** | 2.30 |
| n0 (new data) | 77 | 1 / 1 | 1.08 | 2.31 |
| a0 (old + new data) | 76 | 0 / 1 | 1.17 | 2.32 |
| n3 (new, censored) | 67 | 0 / 10 | 0.21 | 2.99 |
| o3 (old, censored) | 68 | 0 / 9 | 0.24 | 2.80 |
| a3 (together, censored) | 69 | 0 / 8 | 0.23 | 2.90 |
| a3, τ = 1/4 | 75 | 0 / 2 | 0.36 | 2.66 |

The counters of `m1` and of `p32` are identical to those of jobs 36730 and 36727 (same
decisions: the fast features change nothing), so the comparisons between jobs
are homogeneous.

Reading, without extenuating circumstances:

- **The open positions as censored data make things much worse** (from 1.17 to 0.21–0.36, from 8
  to 10 jobs lost). The most likely reason is the same as the bias of the first
  iteration, reversed: a position is still open because the search neglected it,
  i.e. because its numbers were already high; the model learns that "positions that look
  costly cost even more" and pushes too hard. The code (EM in `adatta.py`) **was
  removed**, as were the three models.
- **The data collected with the model's guide bring no gain**: `n0` 77 and 1.08, `a0` 76
  and 1.17, against 78 and 1.17 for `m1`. One round of "data → model → data" moves nothing
  measurable on this set; I did not do the second round, because the first did not give a
  signal to follow.
- The recommended model remains `m1` (`solver/lab2/modello.txt`, unchanged byte for byte;
  the fit reproduces it exactly).
- At 24 pieces the new data confirm the wall: none of the 12 runs at 10^9 closes (S3).

## S6. The two ladders, single jobs, with the final solver (job 36764)

Same job as 8 (`lab2_03_scala.sh`), on the final code: `racc` (laboratory 1), `p32`
(pieces rule), `modello` (= `m1`, the first-iteration model with the fast
features; it is the "first model" and also the final candidate, because no refit
beat it, S5). Node cpu04; load at the start 3.5 (5-minute average 17: the tail of my
validation job, finished a minute before), during the runs 20–22 = the 26 processes.

**Identity**: the 936 runs give the same outcome and the same expansions as job 36734
(0 differences, with the 2–10 database): the faster solver makes the same decisions.
The solved per step are therefore those of 8: at 10^8 **94 against 88 (p32) and 84 (racc)**, at
10^7 65 against 63 and 60. 353 certificates, all `VALIDO`.

**Time**, now measured per position (same position, same budget, ratios as geometric
mean): "cost per exp." = CPU µs per expansion of the model / of p32 over all
jobs with at least 10^6 expansions; "time" = CPU of p32 / CPU of the model on the jobs solved
by both (> 1 = the model is faster).

| Step | 10^7: cost per exp. | 10^7: time | 10^8: cost per exp. | 10^8: time | 10^8 solved racc / p32 / modello |
|---|---:|---:|---:|---:|---|
| P14 | 1.14 | 0.99 | 1.15 | 0.97 | 10 / 10 / 10 |
| P16 | 1.04 | 1.02 | 1.06 | 1.13 | 8 / 9 / 11 |
| P18 | 0.98 | 1.12 | 1.08 | 1.13 | 10 / 11 / 12 |
| P20 | 1.01 | 0.94 | 1.02 | 1.09 | 3 / 3 / 4 |
| P22 | 1.03 | 0.81 | 1.04 | 0.98 | 4 / 4 / 5 |
| P24 | 0.98 | — | 1.03 | — | 0 / 0 / 0 |
| Q14 | 1.28 | 1.67 | 1.29 | 1.82 | 11 / 11 / 11 |
| Q16 | 1.04 | 1.05 | 1.08 | 1.16 | 9 / 9 / 9 |
| Q18 | 1.05 | 1.17 | 1.07 | 1.15 | 8 / 9 / 9 |
| Q20 | 0.99 | 1.05 | 1.01 | 1.10 | 6 / 6 / 6 |
| Q22 | 1.02 | 1.15 | 1.08 | 1.24 | 3 / 4 / 5 |
| Q24 | 0.99 | — | 0.99 | — | 0 / 0 / 0 |
| **all** | **1.026** (112) | **1.06** (22) | **1.055** (112) | **1.13** (47) | **84 / 88 / 94** |

(In parentheses the number of jobs. At 12 pieces all jobs are below 10^6 expansions.)

Reading:

- The model's overhead per expansion is now **3% at 10^7 and 5.5% at 10^8** on the
  same position (in the first iteration, measured the same way on the code of that time,
  it was 7%: S2). From 16 to 24 pieces it is between 0 and 8%; at 14 pieces it is higher (14–29%: shorter
  jobs, near the database, where computing the features weighs more relative to the
  rest of the expansion).
- **In time**, on the jobs solved by both, the model is faster than the pieces
  rule by **1.13 times at 10^8** (1.06 at 10^7), plus the six extra solved jobs. The
  24-piece wall does not move.

## S7. Inside the manager, ABBA (jobs 36755 and 36769)

Configuration `finale` = PUNTA_MOTORE §7.3 (pieces rule), `modello` = the same with
`--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8` in place of the pieces rule, on the
final solver. Job 36755: for each target `finale` then `modello` (A B); job 36769:
`modello` then `finale` (B A). Node cpu04, load at the start 2.9 and 3.7 (tails of
previous jobs, the second one mine), during the runs between 1 and 22, i.e. the processes of the runs themselves
(never above the 28 cores). Times in seconds, A B / B A, and ratio of the means (> 1 = the model
is faster):

| Target | finale | modello | ratio | expansions finale → modello |
|---|---|---|---:|---|
| **P18_0W** | 154 / 151 | **70 / 66** | **2.24** | 778 → 493–501 M |
| **P18_2B** | 171 / 174 | **103 / 101** | **1.69** | 111 → 60 M |
| **P16_2B** | not closed (181) ×2 | **169 / 171**, `PERDE_INDIZIO` | > 1.06 | 111 → 106 M |
| **P16_3W** | not closed (181) ×2 | **162 / 163**, `PERDE_INDIZIO` | > 1.11 | 234 → 165 M |
| P16_0W | 251 / 243 | 241 / 236 | 1.04 | 481 → 457 M |
| P16_1B | 208 / 203 | 233 / 236 | 0.88 | 508 → 505 M |
| P18_4W | 214 / 207 | 242 / 221 | 0.91 | 664 → 617–679 M |
| P18_5W | 101 / 100 | 113 / 114 | 0.89 | 688 → 620 M |
| P22_0B | 92 / 90 | 110 / 110 | 0.83 | 345 → 327 M |
| P22_2W | 51 / 53 | 68 / 67 | 0.77 | 314 → 311 M |

All certificates `VALIDO`. Dispersion between the two repetitions: 0–3% on the times of
`finale`, 0–9% on those of `modello` (P18_4W 242 and 221: there the expansions also change,
679 and 617 million, i.e. the order of the manager's jobs depends on the times). Geometric mean
over the eight targets that both close: **1.07 in favour of the model**, plus the two that only
the model closes.

**The targets that do not close** (job 36780; node cpu04, load at the start 0.8; during
the runs 21–25 = the 28 workers):

| Target (limit) | Run | Outcome | Jobs | Expansions | of which redone | Worker CPU (s) | µs/exp. | Abandons for memory | Peak PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W (20 min) | finale | not closed | 328 | 14.3 billion | 45% | 25 280 | 1.77 | 73 | 159 |
| | modello | not closed | 325 | 13.5 billion | 47% | 25 055 | 1.86 | 74 | 158 |
| P22_3B (25 min) | finale | not closed | 384 | 18.2 billion | 46% | 31 159 | 1.71 | 95 | 144 |
| | modello | not closed | 394 | 17.9 billion | 47% | 32 540 | 1.82 | 103 | 145 |

Neither closes, as in the first iteration and in PUNTA §6.2. The overhead per
expansion with a full front dropped from 10–11% (9.2) to 5–6%: in the same time the model now does
2–6% fewer expansions instead of 9–11%.

## S8. Should the model replace the pieces rule in the manager? No, not yet.

- **For**: on single jobs it is better on both never-seen ladders (94 against 88
  solved at 10^8, none lost, 1.30 times fewer expansions, now **1.13 times less time**
  on the common ones). In the manager it closes two targets that the pieces rule does not close
  (P16_2B, P16_3W), and does two much faster (P18_0W 2.24 times, P18_2B 1.69).
- **Against**: in the manager it is slower on **six targets out of ten**, by 4% to 23% (ABBA,
  dispersion 0–9%). Geometric mean of the times 1.07: within the dispersion of a single
  target, and it is the same irregularity that PUNTA §7.2 held against the pieces rule,
  with the sign changed on different targets.
- **Why the second iteration did not change the picture**: the cost per expansion was
  only part of the loss. With an overhead down to 3–6% the model's times on the
  six slow targets stayed almost the same (S4): what matters is the order in which the
  manager's jobs close (the critical path), not the CPU. And no refit gave a
  better model (S5).

Recommendation: in the manager **the configuration of PUNTA §7.3 stays**; the model is used
for long single jobs (`--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a
32 --lab-val-b 4 --epsilon 1/4 --lab2-modello <percorso>/solver/lab2/modello.txt --lab2-tau
3/8`), and it is a manager option (`--opzioni-lavoratore`) to prefer only when
the targets lost for the goal (P16_2B, P16_3W) matter more than the time on the others.

## S9. What would be needed to go further (second iteration)

1. **The behaviour inside the manager, not the estimate.** The measurements now separate the two
   things: the model reduces expansions and closes more targets, but changes which jobs of the
   manager finish first. One would need to measure, for the six slowest targets, the critical
   path (which chain of jobs decides the end) with the two guides: that is where time is lost.
2. **A training signal that does not depend on the guide.** Both the cost given
   success (first iteration) and the open positions (S5) carry the bias of the
   guide that collected the data. A better signal would be the cost measured with an
   **independent** search on the sample positions (for example a df-pn with mobility
   alone, at fixed budget), i.e. data collected on purpose and not recycled from the jobs.
3. **24 pieces**: no job closes even with 10^9 expansions (12 out of 12, S3), and three
   stop because of the full 2 GiB archive. At this scale the interventions of PUNTA §9 are needed
   (redone work: 45–47% at 20–22 pieces, S7; parallel search inside a job), not an
   initial estimate.

## Residual risks (second iteration)

1. The model remains irregular inside the manager (S7, S8).
2. The overhead per expansion is higher at 14 pieces (14–29%, S6), where the jobs are
   short; it does not weigh on throughput but it weighs on small targets.
3. With the model, the order of the manager's jobs and therefore the expansions vary between
   repetitions (P18_4W 617 and 679 million): comparisons inside the manager must be repeated.
4. The continuation signature defect is closed (S1). It remains that the path of the model
   file must be given as absolute in `--opzioni-lavoratore` (the worker reads it at every job).

## Ledger of the jobs (second iteration)

| Number | Script | What |
|---|---|---|
| 36742 | `lab2_06_costo.sh` | cost per expansion, first-iteration code (ratio 1.070) |
| 36744 | `lab2_06_costo.sh` | cost per expansion, fast features (1.031) |
| 36746 | `lab2_07_dati2.sh` | data collected with the model's guide, 20–22 new at 10^8, 24 at 10^9 |
| 36755 | `lab2_04_gestore.sh` (GIRO=1, A B) | manager, ten targets |
| 36763 | `lab2_02_validazione.sh` | refitted candidates (n0, a0, censored) |
| 36764 | `lab2_03_scala.sh` | the two ladders, final solver |
| 36769 | `lab2_04_gestore.sh` (GIRO=1, B A) | manager, ten targets |
| 36780 | `lab2_04_gestore.sh` (GIRO=2) | P20_0W, P22_3B |
| 36804 | `punta_03_rete.sh` | test net on the final code (S10) |

## Files changed in the second iteration

| File | What |
|---|---|
| `solver/src/output.cpp` | `config_text`: the line `lab2_modello <sha256> tau a/b` (three lines, authorized) |
| `solver/src/instance.hpp`, `instance_dama.cpp` | fast features: capture remembered from the evaluation, other side's moves from the bitboards, geometric tables, check `LAB2_NEED_VERIFICA` |
| `solver/tests/test_lab2.py` | point L5 (continuation rejected if model, τ, pieces rule change) |
| `solver/lab2/adatta.py` | weighted regressions (used only by the removed experiment: they remain as an optional parameter); the EM of the censored data was removed |
| `solver/lab2/banco.py` | reading of the section timers from a job's log |
| `solver/lab2/identico.py` | A/B comparison of two binaries (identical decisions and lines) |
| `solver/lab2/candidati/n0.txt`, `a0.txt` | the two refitted models tried in S5 |
| `solver/cluster_jobs/lab2_06_costo.sh`, `lab2_07_dati2.sh`, `lab2_04_gestore.sh` | cluster jobs (the third with ABBA order and model as parameters) |

No change to the transposition table nor to `search.*` in this iteration
(the single-pass version of `Lab2Model::factors` and `TT::for_each_entry` are from the first
iteration, already in commit `c013902`).

## S10. Test net on the final code (job 36804)

`solver/cluster_jobs/punta_03_rete.sh`: **`RETE VERDE`**. Compilation `-Wall -Wextra` without
warnings; solver suite 17 out of 18, only `ablazione_A` fails as admitted (16/20,
13/20, 13/20; 229/229 with m = 1 and m = 2); `contatori_benchmark` and `raccomandate` pass
(options off = search as before); `lab2` passes, with the new point L5 on continuation;
manager 9 modes out of 9; ASan+UBSan 5 out of 5. All certificates of the measurements of the second
iteration `VALIDO`.

## Integration with the `sol/tabella` branch

Merge prepared by the coordinator (on top of `72bebc9`); the fixes in the laboratory 2 files:

- **Duplicate line in the configuration.** Both branches had added to `config_text` the
  line `lab2_modello <sha256> tau a/b`, which was therefore written twice. One remains,
  inside the block of the laboratory options (next to `lab_pezzi`, `lab_pezzi_dn`);
  the continuation signature (`continuation_signature`, which compares all lines of
  `configurazione.txt` except date, digest, budget and report) sees it as before. Both
  point L5 of test `lab2` and `test_tabella_review.py` pass (five option changes
  rejected, continuation dump identical to the job from scratch).
- **Defects found by the review in the model code** (TABELLA_CHE_CRESCE, part 1,
  point 3), proposal `solver/lab2_proposta.patch` applied after verification: the weights of equal
  terms summed in `fuse()` now in 64 bits (128 lines `lineare 1 p 1 16777216` exceeded
  INT32_MAX: undefined behaviour, factor −32768 instead of saturation); the model
  file read with `read_bounded_regular_file` (regular files only, at most 4 MiB, without
  blocking on a FIFO), with an error message that mentions the model; at most 4 096
  terms, which keep the sums well within 64 bits. The reproducer became point L6
  of test `lab2`: on the binary of `72bebc9` it gives 4 errors (sum −32768, read blocked on
  FIFO, file over 4 MiB and 4 097 terms accepted), on the merged code it passes; a model of
  4 096 terms is still accepted. Removed `solver/lab2_proposta.patch` and
  `solver/tests/tab_lab2_repro.py` (cited only by the old scripts `tab_02_rete.sh`,
  `tab_05_gestore.sh`, which document the runs already done).
- **The other review fixes that touch laboratory 2 are intact**:
  `--lab2-tau` validated before conversion (in `main.cpp`), destination and
  sampling of the dump updated for continuation (in `main.cpp`); the second
  iteration does not touch those points.
- **Model results unchanged**: `identico.py` between the binary of `72bebc9` and the
  merged one, with the recommended model: 16 jobs out of 16 identical, 34 875 training
  lines equal byte for byte. Local compilation `-Wall -Wextra` without warnings,
  selftest 41 836 checks without errors.
- **Test net on the merged tree** (job **36810**, cpu04, `manager/bench/cluster/gestore3_04_finale.sh`):
  **`RETE VERDE`** (compilation without warnings; 18 tests out of 19, only `ablazione_A` fails
  as admitted, 16/13/13 and 229/229; `lab2`, `tabella_review`, `contatori_benchmark`,
  `raccomandate` pass; manager 9 modes out of 9; ASan+UBSan 5 out of 5) and **`REVISIONE VERDE`**
  (all the reproducers of the manager review: they fail on the initial code where
  expected, pass on the final code).
