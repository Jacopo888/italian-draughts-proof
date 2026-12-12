> English translation of docs/ORDINE_DELLE_MOSSE.md as of commit c3577c1. The Italian original is the authoritative text.

# The order of X's moves

17 November 2026. Working copy `dama-ordine`, branch `opus/ordine`, started from `main`.
Offline analysis of the data already on disk: no job, no change to manager or
solver. Tools in `tools/ordine_mosse/`. The positions of the pilots come from the Kingsrow
book: the per-node detail stays in `_libro_carico/ordine_mosse/` (excluded from
git); here only the names of the targets and aggregate numbers appear.

## In brief

- **The question.** At the nodes where X moves, one good move is enough. The manager launches in
  parallel all of X's moves. How much would be saved with a better order, and is the
  proposed rule (forcing and simplifying moves first) that order?
- **The ceiling is high.** The moves of X that the proof does not use absorb 87–95% of the
  expansions of the run. A perfect order, which tries first the move of the proof
  and does not open the others, would remove all this work. It is an upper bound: it assumes
  that the cores stay busy under the chosen move, and that is exactly what failed in the
  one-at-a-time variants (U, SLU, SLR, SCR).
- **The realistic orders get little more than chance.** A random order removes
  43–48% of the run. The manager's order removes 40–60%, the proposed rule
  40–46%. The best order found, «do not lose material in the forced sequence»,
  reaches 44–65%.
- **The proposed rule is not better than the manager's order.** It puts the
  move of the proof first only in 5–12% of the nodes; chance reaches 15–18%. In Italian
  draughts «forcing the opponent to capture» means offering a piece. The move
  of the proof is almost always a quiet move: it offers a capture in 11 nodes out of 74.
  Among the alternatives, instead, 42–56% offer one, and those moves are mostly lost
  according to the database or remain open.
- **The wasted work is not on bad moves.** The moves refuted or lost for the
  database cost 1–4% of the alternatives. 68–93% is on plausible moves left
  open, never proved nor refuted. A «non-losing moves» filter is of little use; an
  oracle would have to say which plausible move closes at the lowest cost.
- **Proposal.** The margin of a realistic order over the current order is about 4–10
  points of the expansions, under the optimistic hypothesis. To obtain it a
  one-at-a-time policy would be needed, already measured negative. A manager experiment
  on this basis is not worthwhile (section 6).
- **Kingsrow as an oracle (section 8).** The Kingsrow engine, at 1 second per move, is
  the best order of all. It puts first a move that closes in 47 nodes out of 74, and
  saves 61–76% of the cost of the alternatives against 46–63% for the manager's order:
  12–19 more points of the run. It covers however only 28–44% of the distance between the
  manager's order and the perfect order, and 10 seconds give nothing more than 1 second.

## 1. What was reconstructed

For every closed run: the manager graph G, the logical sequence (when every node enters
G, when every fact becomes usable), the final proof (the composition), the cost of
every job and the point at which every node leaves the proof. Sources: the last snapshot of the
ledger (nodes, jobs, outcomes, facts, verifications, `figli.txt` of every job, references
of the composition), the trace (`consumo`, `divisione`, `lancio`, `fine`,
`espansioni_fisiche`), CONFIG.

**Check.** The reconstructed composition cites exactly the same certificates as the
real composition in **95 closed runs out of 95**. Two manager rules are needed to
get there: a fact counts only when the job that produces it is consumed; for the same
node the composition cites the smallest hash among the usable facts. On the runs with
accounting the physical total coincides with `spreco.json`. The chains of the proof also
coincide with LAVORO_SPRECATO: 78.5 M on P16_1B, 69.0 M on L20_4_B.

| Set used | Runs | Configuration | X nodes of the proof with ≥2 moves | Moves per node |
|---|---|---|---:|---:|
| Ladder | 36952 B1: L20_4_B, P14_0W, P16_0W, P16_1B, P18_4W, P18_0W | CONFIG 4 recommended, accounting | 30 | 7.3 |
| Hard targets | 36983 AW_23_24_35-SL, 37016 AB_21_22_10-SL200 | CONFIG 8 (`consumo stima`, `linea dividi`), accounting | 8 | 7.8 |
| Pilots | 29 closed exits (36957, 36912, 36927, 36962, 36991) | CONFIG 4 recommended, same as the ladder; without accounting | 36 (in 24 targets) | 8.1 |

The sets do not add up: configurations and measurements are different.

- **Ladder.** B2, 36896 and 36993 B1/V0 do the same jobs as 36952 B1 (same digest
  of the list of decisions; on P14_0W the gestore6 runs have another digest, with
  the same number of jobs). The physical share of the alternatives varies by at most one
  point among these copies. I do not count them twice.
- **Other closed runs.** F, SC and the SL runs of the ladder are reconstructed but not used
  in the tables: F changes only the physical work, SL on the ladder repeats B. The
  negative variants U, SLU, SLR and SCR are in 6.3.
- **Not reconstructible** (run open, without final snapshot):
  - pilots: AB_23_24_07, AW_23_24_35 (36957), BW_19_20_03, AW_19_20_28 (36912),
    AB_21_22_10 (36947), SAW_19_20_198, SAW_21_22_044, SAW_23_24_010, SAW_23_24_017,
    SBW_17_18_031, GAB_21_22_10, SAB_21_22_117;
  - pilots without data: SAB_19_20_105, SAB_21_22_127;
  - AB_21_22_10 and SAW_23_24_017 in 36983;
  - in 37014 the open SLR and SCR and P18_0W-SC;
  - SAW_23_24_017 in 37016.
- **Pilots without useful nodes.** Five closed pilots (AW_19_20_26, AW_21_22_08,
  AW_21_22_34, SAW_21_22_071, GNB_19_20_033) have no split X nodes with at least two
  moves in the proof: there the manager's order does not matter.

**The manager graph is shallow.** The X nodes of the proof split by the manager are few:
1–7 per target on the ladder, 0–4 in the pilots. They are however the nodes where almost all the
work is (section 5). All the other choices of X happen inside the jobs.

## 2. How it is measured

- **Node.** An X node of the proof (the composition records a `scelta` ("choice") there) with at least
  two moves, split by the manager. Its moves are all in G.
- **Move of the proof.** It is the `scelta` of the composition: the first proved move
  in the order of G at closure. It is *a* proof, not the cheapest.
- **Cost of a move.** The expansions of every job whose node, going up by the
  first parent, passes through that move. For the alternatives it is the same attribution
  as in section 3; for the move of the proof it also includes the alternatives further down.
- **Cost unit.** Three units:
  - physical: execution segments of the trace;
  - physical without discarded advances: without the advances never decided or stopped as useless.
    It is the work that F does not already remove;
  - logical: the expansions of the report of every job, minus those of the predecessor
    in the chain. It is the only unit for the pilots.
- **Before and after.** The spending before or after the move of the proof is proved is
  obtained from the overlap in time with the logical instant of the proof:
  fact consumed and node in G.
- **Outcome of an alternative at the end of the run.** One looks at all the verified facts of the
  ledger, consumed or not, and at the child certificates of the reports. The possible outcomes:
  - proved;
  - refuted;
  - hint: lost if the database is right, or job finished `PERDE_INDIZIO` ("loses according to the hints");
  - open: worked but without verdict;
  - never worked.
- **Orders.** Smallest key first. Ties are broken at random: ranks and
  savings are expectations. The manager breaks them with the order of G, which is also the order in
  which the composition chooses among proved moves: using it would favour by construction the
  move of the proof. The orders compared:
  - perfect; random;
  - **manager at split**: the numbers (pn, dn) that the policy gives to the moves when the
    node is split. On the ladder the X nodes are born in the first wave: all moves are worth
    (1, 1), so the order is random. At the root of the pilots the pn of a move is the number
    of replies of the opponent: the order coincides with «fewer replies»;
  - **probe**: the numbers of the *first* job of every move (or aggregated from the children, if the
    move was already split). No later attempts, no facts. The cost of the probe
    is paid by every order with probe. Probe, then pn and dn together, pn only, dn only,
    or only the database hint («lost» last);
  - **owner's rule** (regola del responsabile): first the moves after which the opponent must capture, then
    fewer pieces at the end of the forced sequence, then fewer replies. Also the three
    components alone;
  - **reversed rule**: quiet moves first, with many replies;
  - **material**: the material of X at the end of the forced sequence. Captures are played
    as long as they are compulsory: X chooses the best capture for itself, the opponent the
    worst for X. Kings are worth 1.5;
  - **combinations** fixed in advance, not tuned on these data: probe filter
    (moves lost for the probe or for the database last), then material, then dn.
- **X captures / does not capture.** It distinguishes nothing inside a node: captures are
  compulsory, so at the node either all of X's moves capture or none does. X captures in 4,
  1 and 3 nodes of the three sets.
- **Saving of an order.** The cost of the alternatives placed after the move of the proof;
  those placed before remain paid.

## 3. The ceiling (point 3)

Millions of physical expansions without discarded advances. «Alternatives» is the ceiling
of the perfect order. The «sav.» columns give the saving of each order as a share
of the run.

| Target | nodes | total | alternatives | share | sav. manager at split | sav. manager after the probe | sav. owner's rule | sav. random |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_4_B | 1 | 1389 | 1320 | 95% | 37% | 59% | 37% | 48% |
| P14_0W | 7 | 1343 | 1183 | 88% | 44% | 64% | 54% | 44% |
| P16_0W | 3 | 440 | 320 | 73% | 36% | 25% | 3% | 36% |
| P16_1B | 5 | 409 | 331 | 81% | 40% | 34% | 52% | 40% |
| P18_0W | 7 | 455 | 417 | 92% | 46% | 53% | 42% | 46% |
| P18_4W | 7 | 508 | 402 | 79% | 40% | 20% | 34% | 40% |
| **ladder** | 30 | 4545 | 3973 | **87%** | 40% | 50% | 40% | 44% |
| AW_23_24_35 | 5 | 52075 | 47685 | 92% | 30% | 34% | 30% | 46% |
| AB_21_22_10 | 3 | 82635 | 80376 | 97% | 78% | 41% | 54% | 49% |
| **hard** | 8 | 134709 | 128061 | **95%** | 60% | 38% | 45% | 48% |
| **pilots** (logical) | 36 | 193809 | 178215 | **92%** | 49% | 44% | 46% | 46% |

With the discarded advances included, the ceiling of the ladder rises to 94% (8892 M out of 9465 M).
The difference is almost all P14_0W: there the advances are 3.0·10⁹ and F already removes them.

**Why more than the «95% / about half» of the accounting.** The accounting puts first
other categories: discarded advances, work before a split. Here what counts is the place in the
graph. On AW_23_24_35 the 94% physical outside the proof divides like this: 50% «alternatives
of X», 26% discarded advances, 18% before the split. Everything lies under unused moves of X:
with the perfect order this too would disappear.

**Summary: expansions saved, in % of the run.**

| Order | ladder | hard | pilots |
|---|---:|---:|---:|
| perfect (ceiling) | 87% | 95% | 92% |
| random | 44% | 48% | 46% |
| manager at split | 40% | 60% | 49% |
| manager after the probe | 50% | 38% | 44% |
| dn only (probe) | 62% | 50% | 37% |
| database hint (probe) | 42% | 46% | 45% |
| owner's rule | 40% | 45% | 46% |
| forced capture only | 36% | 31% | 41% |
| fewer pieces only | 36% | 31% | 46% |
| fewer replies only | 40% | 46% | 44% |
| reversed rule (quiet moves) | 47% | 49% | 48% |
| material after the sequence | 44% | 65% | 59% |
| filter (probe) + material | 42% | 63% | 58% |
| filter (probe) + material + dn | 50% | 53% | 59% |

Ladder and hard: physical without discarded advances. Pilots: logical. With the logical units the ladder gives
the same numbers within ±5 points.

## 4. Where the move of the proof is (point 1) and what the others cost (point 2)

**Per node.** «First» is the share of the nodes in which the move of the proof is first
in the order. «Sav.» is the part of the cost of the alternatives that the order saves.

| Order | ladder: first | ladder: sav. | hard: first | hard: sav. | pilots: first | pilots: sav. |
|---|---:|---:|---:|---:|---:|---:|
| random | 18% | 50% | 17% | 50% | 15% | 50% |
| manager at split | 18% | 46% | 12% | 63% | 29% | 53% |
| manager after the probe | 9% | 57% | 12% | 40% | 33% | 48% |
| pn only (probe) | 9% | 57% | 12% | 40% | 33% | 48% |
| dn only (probe) | 58% | 70% | 0% | 53% | 38% | 40% |
| database hint (probe) | 21% | 48% | 17% | 48% | 15% | 49% |
| owner's rule | 5% | 46% | 12% | 47% | 6% | 50% |
| forced capture only | 4% | 42% | 14% | 33% | 5% | 44% |
| fewer pieces only | 5% | 42% | 12% | 32% | 6% | 50% |
| fewer replies only | 5% | 46% | 14% | 48% | 6% | 48% |
| reversed rule (quiet moves) | 22% | 54% | 8% | 52% | 15% | 52% |
| material after the sequence | 23% | 51% | 22% | 68% | 26% | 64% |
| filter (probe) + material | 26% | 48% | 22% | 66% | 26% | 63% |
| filter (probe) + material + dn | 48% | 57% | 0% | 56% | 53% | 64% |

The mean rank of the move of the proof is 4.2–4.6 with chance and 4.9–5.8 with the
owner's rule; material brings it to 3.1–3.4. The complete distribution of the ranks is in
`tabelle.md` (section 7).

**How stable it is.** Saving per target, against chance:

- **material** does better than chance in 23 pilots out of 24 (none worse), in 5 ladder targets
  out of 6 and in 2 hard ones out of 2;
- the owner's rule does better in 11 pilots and worse in 12; on the ladder better
  in 2 and worse in 4;
- «dn only» after the probe is strong on the ladder (6 out of 6) but equal to chance in the pilots (12
  and 12) and nil on the hard ones;
- the total saving depends on a few large nodes: in the pilots four targets have
  74% of the alternatives.

**What the other moves cost.** Units as above.

| Outcome of the alternative | ladder: moves | ladder: cost | hard: moves | hard: cost | pilots: moves | pilots: cost |
|---|---:|---:|---:|---:|---:|---:|
| proved | 16 | 7% | 7 | 30% | 15 | 6% |
| refuted | 0 | 0% | 0 | 0% | 0 | 0% |
| hint (lost for the database) | 69 | 4% | 3 | 2% | 38 | 1% |
| open | 104 | 89% | 44 | 68% | 202 | 93% |
| never worked | 0 | 0% | 0 | 0% | 2 | 0% |

- **The open ones.** With at least 256 M in the subtree: 3 on the ladder, 39 on the hard ones, 86 in the
  pilots.
- **Before the move of the proof.** Almost all the spending on the alternatives happens
  before the move of the proof is proved: 96% on the ladder, 97% on the hard ones, 99% in the
  pilots. With the discarded advances included, on the ladder the share drops to 48%: the
  advances run afterwards, and F removes them.
- **More than one good move.** Another move is proved in 11 nodes out of 30 (ladder), 5 out of
  8 (hard), 12 out of 36 (pilots). Of the proved alternatives, 5 out of 16, 2 out of 7 and 8 out of 15
  cost less than the move of the proof: the proof found is not the cheapest.

## 5. Does the rule choose safe moves? (point 4) Where is the waste? (point 5)

**The first move of each order**, expected counts over ties. The right-hand
column gives how much the run spent under the first moves that are not good. It is what a
one-at-a-time policy would pay at least, before moving on to the next move.

| Set, order | = proof | other proved | refuted or hint | open ≥256 M | open <256 M | cost of the first non-good moves |
|---|---:|---:|---:|---:|---:|---:|
| ladder (30), owner's rule | 1.5 | 2.5 | **19.8** | 0 | 6.2 | 230 M (6% of the alternatives) |
| ladder, manager after the probe | 2.6 | 4.7 | 8.5 | 0 | 14.2 | 562 M |
| ladder, material | 6.9 | 3.6 | 4.5 | 0.1 | 14.8 | 563 M |
| hard (8), owner's rule | 1.0 | 0 | 1.0 | 5.0 | 1.0 | 7097 M (6%) |
| hard, material | 1.7 | 1.4 | 0.2 | 4.2 | 0.5 | 7252 M |
| pilots (36), owner's rule | 2.3 | 0.5 | 8.7 | **10.0** | 14.5 | 9009 M (5%) |
| pilots, manager after the probe | 12.0 | 1.5 | 5.0 | 7.5 | 10.0 | 10495 M |
| pilots, material | 9.4 | 2.0 | 2.2 | 9.0 | 13.2 | 16635 M |

- **On the ladder.** The first move of the rule is lost for the database (or refuted) in
  2 nodes out of 3. It costs little: the worker sees it early.
- **On the hard ones and in the pilots.** The first move of the rule more often stays open after
  over 256 M: it is the «abandoned after a large budget» one.
- **Why.** The move of the proof offers a capture to the opponent in 2 nodes out of 30, 2 out of
  8 and 7 out of 36. Among the alternatives 42%, 56% and 42% offer one. Of these moves,
  59% on the ladder, 10% on the hard ones and 23% in the pilots are lost for the database; almost all the
  others remain open.

**Where the work of the alternatives is** (share of their cost):

| | ladder | hard | pilots |
|---|---|---|---|
| depth of the X node | 0: 33% (L20); 1: 67% | 2: 89%; ≥3: 11% | 0 (root): 84%; 2: 16%; ≥3: 1% |
| moves of X | 2: 0%; 3–6: 31%; 7–9: 20%; ≥10: 49% | 2: 2%; 7–9: 13%; ≥10: 84% | 2–6: 0%; 7–9: 62%; ≥10: 38% |
| pieces | ≤16: 46%; 17–20: 54% | 17–20: 65%; 21–24: 35% | 17–20: 55%; 21–24: 45% |

The waste is at the top of G, in the X nodes with 7–12 moves. There an order would matter more.
In the nodes with two moves there is almost nothing. The number of pieces separates nothing.

## 6. The answer

### 6.1 How much can be saved

- **Ceiling.** The perfect order removes 87% of the expansions of the ladder (94% with the
  discarded advances), 95% of the hard ones and 92% of the pilots. It is an upper bound for three
  reasons:
  - it assumes that the cores are used under the chosen move, and that is what was lacking in
    U and SLU (free slots from 29% to 62–79% on L20);
  - it assumes that the chosen move alone costs as much as it cost in parallel;
  - it takes the proof found, not the cheapest.
- **Realistic orders.** Chance removes 44–48% of the run. The realistic orders
  lie almost all between 36% and 65%:

| Order | ladder | hard | pilots |
|---|---:|---:|---:|
| manager's order at split | 40% | 60% | 49% |
| manager after the probe | 50% | 38% | 44% |
| owner's rule | 40% | 45% | 46% |
| material after the sequence | 44% | 65% | 59% |
| filter + material + dn | 50% | 53% | 59% |

### 6.2 The owner's rule

- **It is not better than the manager's order**: 40 against 40 (ladder), 45 against 60 (hard),
  46 against 49 (pilots). In rank it is the worst order: it puts the move of the proof first
  in 5–12% of the nodes, against 15–18% for chance.
- **The components.**
  - The forced capture and the fewer pieces bring the damage: they put the sacrifices at the head. On
    their own they remove 31–46% of the run, never more than chance.
  - The fewer replies are neutral. At the root of the pilots they are already the manager's order.
  - No component brings a gain.
- **The useful sign is the opposite.** First the moves that do not give up material: better
  than chance in 30 targets out of 31 where there is a difference. The reversed rule (quiet moves
  first) is just above chance.

### 6.3 The one-at-a-time variants as a record

U, SLU, SLR and SCR follow the order of the manager's numbers. They prove with the same moves
as B in all the common nodes of L20, P16_0W and P16_1B, and in 5–6 out of 7 on P18. The alternatives
remain 88–97% of the physical work and the total grows (P18_0W 1.5–3.0 G against 0.9 G).
With the manager's order the first move tried is often wrong: on the ladder the
manager at split puts the move of the proof first in 18% of the nodes.

### 6.4 What an oracle would have to add

- **The gap.** From the best realistic order (about 50% of the run on the ladder, 59–65%
  on the hard ones and in the pilots) to the ceiling (87–95%) there remain **30–40 points of the run**.
- **A safety filter is not enough.** The lost or refuted moves cost 1–4% of the
  alternatives: a «non-losing moves» filter, even a perfect one, would remove only those.
  The cost is on the plausible moves left open (68–93%).
- **What would be needed.** A useful oracle would have to order the quiet moves by the
  cost of closing them, not by value. Often there is more than one good move:
  of the 38 proved alternatives, 15 cost less than the move of the proof.
- **Where.** Nodes at the top of G with 7–12 moves, 17–24 pieces: the root of the pilots, the
  depth 2 of the hard ones.

### 6.5 Proposal

**The margin is too small for a manager experiment based on the order.**

- **The possible gain.** Material gains 4–10 points of the expansions
  over the current order (ladder +4, hard +5, pilots +10) and 0–17 points over chance. «dn only»
  after the probe reaches +22 on the ladder, but does not hold on the other two sets.
- **Under which conditions.** Even this holds only under the optimistic hypothesis, and only
  by holding back the alternatives. Holding them back was measured negative four times: idle
  cores, advances thrown away, time doubled.
- **The first shot.** With material the first move is the move of the proof in 22–26% of the
  nodes; with the combination, at most in half. In most nodes a sequential
  policy would still try several moves one after the other.

If one nevertheless wants a cheap measurement without risk of stalling, the only signal of
constant sign is material. The possible experiment:

- **What.** Use «material of X after the forced sequence» as the second criterion
  of the policy at the X nodes, after (pn, dn) and before the order of G. It is the case of the first
  wave, where all the numbers are equal. The parallelism stays the same.
- **Where.** The ladder of six targets and the 24 closed pilots with useful nodes.
- **What to measure.** Physical expansions, `alternative_x`, time, same outcomes and
  `VALIDO` ("valid") certificates.
- **Threshold.** That of the yardstick: −10% expansions and −5% time.

I expect little: with 28 slots almost all the moves start anyway. The step that matters is
an oracle of the cost, which does not exist today.

## 7. What the data do not say

- **A single proof.** One proof per target was found. The open alternatives have no
  verdict: we do not know whether they held.
- **The counterfactual is not measured.** The cost of a move tried alone, with all
  the cores, is not in the data. The savings count expansions, not time.
- **Small sample.** 74 nodes in all, and a few large nodes dominate the sums. The
  combinations are exploratory: they must be confirmed on other targets.
- **Pilots in logical units.** No advances; the jobs in flight at closure without
  a report are not counted. On the ladder logical and physical without advances give the
  same orderings.
- **Attribution by first parent.** A transposition can be counted under the
  wrong move. The nodes under an alternative with several parents are 0 out of 334 nodes of G
  on the ladder, 55 out of 1186 on the hard ones and 147 out of 2633 in the pilots.
- **The U/SLU variants.** CONFIG does not record the option `--alternative`, whose code is not
  in the tree: I read them only as a record.
- **The database.** In the nodes of G there are no database leaves: the only database
  hints are the `INDIZIO` ("hint") entries of the job reports.

## 8. Kingsrow as an oracle

**The engine's answers are hints.** They order the moves to try; no certificate,
no fact and no verification of the proof chain depends on them.

### 8.1 What was run and how

- **The engine.** Kingsrow Italian 1.19e, unmodified, loaded where it is, on the
  Windows PC of the project owner, who authorized it only for this experiment.
  The coordinator ran it; this work wrote the tools and read the ledgers.
- **The files.** Before every loading the program checks two SHA-256 digests:
  - `egdb64.dll` `eb3dadda930cd4215f8c658c1683bbecd38391953aacfd2ff2c39f40b7d772f3`;
  - `engines\kr_italian64.dll` `91fbbd16ce36c2997493318b3ee9872bd564930d3fd6c2586d1bb82442e05de3`.
- **Only the documented CheckerBoard interface:** `getmove` and `enginecommand`. No
  other exported function, no disassembly, no installer, no network.
- **Settings:** opening book off (`set book 0`), hash 256 MB, one search
  thread, database 2–8 pieces on (`set enable_wld 1`, cache 256 MB), `info 0`, and
  `set gamehist <FEN>` before every search, as CheckerBoard does.
- **The score.** For every move of X the engine evaluates the position after the move, with
  the opponent to move. The score is read from the status line («value=…»), turned
  to X's point of view. Budget of 1 s and of 10 s per position.
- **The program.** `tools/ordine_mosse/kingsrow_guida.py`, which refuses to start without
  `--eseguo-kingsrow` and without the two digests. Every engine runs in a child process at
  low priority, bound to one logical CPU, with a time limit per call; the child
  is killed if it exceeds the limit or hangs. Every call is recorded in
  `_libro_carico/ordine_mosse/kingsrow/` (excluded from git).
- **Effects on the PC.** No file created in the engine folders. The log that the
  engine declares it writes in `Documenti\Ed Gilbert` was not created.
- **The batch.** 574 positions (the moves of X of the 74 nodes, without duplicates), at 1 s and at 10 s,
  plus 20 control calls. 1168 calls all successful. About 80 minutes of search,
  26 minutes of wall time.

**Two different stretches.** The first 443 calls (the 20 control ones and 423 at 1 s) were
made with a single engine; the other 725 with four engines together (`--paralleli 4`), on
four distinct physical cores. With four engines every search went at about half
speed:

| budget | engines | calls | median nominal depth | mean leaf depth | thousands of nodes per second |
|---:|---:|---:|---:|---:|---:|
| 1 s | 1 | 423 | 20 | 17.7 | 2108 |
| 1 s | 4 | 151 | 18 | 16.6 | 1133 |
| 10 s | 4 | 574 | 23 | 20.4 | 1090 |

The causes are shared cache and memory, thermal limits and the PC being in use. So the
«10 seconds» are worth about 5 seconds of a single engine, and 151 positions at 1 s were
searched about two moves less deep than the others. The wall times of the two stretches are not
comparable. It weighs little on the conclusion: 1 s and 10 s give the same result (8.4).

### 8.2 The conventions, validated before any conclusion

| Check | Result |
|---|---|
| Game type | `get gametype` = 22, Italian |
| Numbering | `get movelist` gives our moves with our numbering (initial position and three forced captures) |
| Board | sixteen combinations tried (8 symmetries × 2 colour conventions). Only `board[colonna][riga]` passes, with row 0 on Black's side, White = White (t4n), plus its rotated equivalent with the colours swapped: legal and forced move in 65 positions out of 65, mirror answers in 32 pairs out of 32. The others are «Illegal position.» |
| Sign | positive = good for Black, whoever moves (as the engine's guide says): 40 positions out of 40 with two men more or fewer; medians +2723 and −2717 (over ±2000 = win seen) |
| Opening book (independent) | 100 positions of the decoded book, book off: sign agrees 50 out of 50 where the book is worth at least 30, Spearman 0.919, Pearson 0.452 |

- **The slope against the book (0.054) is not a scale.** It is dragged by the extremes: the
  book reaches ±2047, the engine gives over ±2000 to the wins seen. The scale is that
  of the guide: 100 = one man. What counts is the agreement of the ranks.
- **The forms of the answers in the batch:** 1145 exact scores and 3 bounds (`value<`), all
  at 10 s and all on alternatives. I used the bound as an approximate score. In all
  three nodes the first move of Kingsrow is in any case the move of the proof: no «first
  move» result changes.
- **The diagnoses before the batch.** Without the engine folder as working folder,
  every search stopped on an invalid access: the engine does not find its weights.
  With `info 3` (exact time) the engine gives bounds instead of scores. The program therefore uses
  the engine folder and `info 0`.

### 8.3 The tables

**Per node and per run.** Same 74 nodes, same runs, same units as sections 3–4.
«Sav. alt.» is the share of the cost of the alternatives that the order saves; «sav. run»
the same thing as a share of all the expansions of the run.

| Order | ladder: first | ladder: sav. alt. | ladder: sav. run | hard: first | hard: sav. alt. | hard: sav. run | pilots: first | pilots: sav. alt. | pilots: sav. run |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| perfect | 100% | 100% | 87% | 100% | 100% | 95% | 100% | 100% | 92% |
| random | 18% | 50% | 44% | 17% | 50% | 48% | 15% | 50% | 46% |
| manager at split (current) | 18% | 46% | 40% | 12% | 63% | 60% | 29% | 53% | 49% |
| owner's rule | 5% | 46% | 40% | 12% | 47% | 45% | 6% | 50% | 46% |
| material after the sequence | 23% | 51% | 44% | 22% | 68% | 65% | 26% | 64% | 59% |
| filter (probe) + material + dn | 48% | 57% | 50% | 0% | 56% | 53% | 53% | 64% | 59% |
| **Kingsrow 1 s** | 48% | **61%** | **53%** | 62% | **76%** | **72%** | 49% | **74%** | **68%** |
| **Kingsrow 10 s** | 45% | 61% | 54% | 54% | 74% | 70% | 47% | 76% | 70% |

Kingsrow with material as second criterion gives the same numbers: the scores are almost
never equal.

**The first move of Kingsrow and the moves that close.**

| budget | nodes | first = move of the proof | first = another move that closes | first = a move that closes | mean rank of the move of the proof |
|---:|---:|---:|---:|---:|---:|
| 1 s | 74 | 38 | 9 | **47** | 2.32 |
| 10 s | 74 | 37 | 7 | 44 | 2.35 |

Per set, at 1 s: ladder 20 out of 30, hard 6 out of 8, pilots 21 out of 36 (mean rank 2.05, 1.88 and
2.65; chance gives 4.2–4.6). When the first choice does not close it is almost always a move
left open: 9 + 1 on the ladder, 2 on the hard ones, 14 in the pilots. It is never a move lost
for the database.

**By piece band and by colour of X** (the three sets together; share of the nodes):

| Group | nodes | random: first | manager: first | Kingsrow 1 s: first | Kingsrow 10 s: first | Kingsrow 1 s: sav. alt. | random: sav. alt. |
|---|---:|---:|---:|---:|---:|---:|---:|
| ≤16 pieces | 15 | 18% | 18% | 57% | 57% | 51% | 50% |
| 17–20 pieces | 35 | 17% | 29% | 37% | 33% | 72% | 50% |
| 21–24 pieces | 24 | 15% | 16% | 65% | 60% | 79% | 50% |
| X = White | 58 | 17% | 27% | 52% | 47% | 77% | 50% |
| X = Black | 16 | 16% | 6% | 44% | 47% | 69% | 50% |

Below 16 pieces Kingsrow puts the move of the proof first in 57% of the nodes, but the
saving remains that of chance (51%): there the alternatives it chooses first weigh as much as
those it discards. The data do not say why. There is no clear difference between the colours; 16
nodes with Black are few.

**The candidates within a margin of the best** (1 s; 100 = one man):

| Set | margin | candidates per node (out of moves) | proof inside | at least one closing move inside | sav. alt. |
|---|---:|---:|---:|---:|---:|
| ladder | 5 | 1.5 out of 7.3 | 18/30 | 24/30 | 64% |
| ladder | 20 | 2.3 out of 7.3 | 23/30 | 25/30 | 53% |
| hard | 5 | 1.6 out of 7.8 | 7/8 | 7/8 | 86% |
| hard | 20 | 3.1 out of 7.8 | 7/8 | 8/8 | 79% |
| pilots | 5 | 1.5 out of 8.1 | 19/36 | 23/36 | 74% |
| pilots | 20 | 2.6 out of 8.1 | 26/36 | 26/36 | 78% |

An oracle that says «these two are fine, leave the others» keeps on average 1.5–2.6 moves
out of 7–8. It contains a move that closes in 54 nodes out of 74 with margin 5, in 59 with margin 20.

**Does the engine separate the outcomes of the alternatives?** Distance from the best at 1 s, median:

| Outcome | ladder | hard | pilots |
|---|---:|---:|---:|
| move of the proof | 2 | 0 | 4 |
| other proved move | 10 | 42 | 30 |
| lost for the database | 152 | 92 | 213 |
| open, costly (≥256 M) | 0 (3 moves) | 36 | 44 |
| open, less costly | 42 | 48 | 50 |

- **It discards all the lost moves**, at more than 20 points from the best. They were already cheap.
- **The open and costly alternatives** lie at a median of 36–44 points, less than half a
  man. 20–33% are within 20 points of the best: for the engine they are plausible moves.
  No order «by quality» avoids them all.

**The `allscores` check.** A search on the node itself gives the score of all the
moves at once. With the sign «good for Black» the ranking coincides with that of
one call per move (Spearman 0.74–1.00; same first move in 18 nodes out of 20). It
was only a check; the tables use one call per move.

### 8.4 1 second against 10 seconds

The gain is already all there at 1 s. On the alternatives 61% against 61% (ladder), 76% against 74%
(hard), 74% against 76% (pilots); the first move closes in 47 nodes at 1 s and 44 at 10 s.
The scores of the moves at 1 s and at 10 s have Spearman 0.99; the first choice is the same in
61 nodes out of 74. With the caveat of 8.1 (the «10 s» are worth about 5 s of a single engine), more
time does not improve the order. For a campaign the oracle therefore costs about 1 s of one core
per move, 7–8 s per split node.

### 8.5 What can be expected on the manager

- **The gain, optimistic.** If the manager tried first the move preferred by
  Kingsrow and opened the others only if this one fails, and if the cores all stayed in use,
  on the observed nodes it would save:
  - in % of the run: 53% against 40% on the ladder, 72% against 60% on the hard ones, 68% against 49%
    in the pilots, that is **12–19 points** more than the current order;
  - in expansions: about 0.6 G of the 4.5 G of the ladder (physical without advances),
    16 G of the 135 G of the hard ones, 37 G of the 194 G of the pilots (logical).
- **The rest remains a ceiling.** Between Kingsrow and the perfect order there remain 34, 23 and 24 points
  of the run: in 27 nodes out of 74 the engine's first choice does not close.
- **The caveats:**
  - **only closed runs.** The exits that do not close today are not in the sample; about
    them this analysis says nothing, neither for better nor for worse;
  - **only the X nodes of the proof that the manager split.** The nodes outside the final proof
    and the choices of X inside the jobs are not observed;
  - **a single proof per run.** The open alternatives have no verdict: a move
    left open and preferred by Kingsrow might close, or not;
  - **the counterfactual is not measured.** The cost of a move tried alone, with all
    the cores under it, is not in the data; nor are the wall times. The one-at-a-time
    variants (U, SLU, SLR, SCR) showed that holding back the alternatives leaves cores idle
    and throws away advance work;
  - **small sample:** 74 nodes, and a few large nodes weigh a lot in the sums.
- **What it means for an experiment.** The oracle gives a short list (1.5–2.6 moves out of
  7–8 within 5–20 points) that contains a move that closes in 7–8 hard nodes out of 8, in 24–25
  out of 30 of the ladder and in 23–26 out of 36 of the pilots. A sensible experiment in the manager would not hold back all the
  alternatives. It would give the cores first to the moves within the margin, and to the others only the free
  cores. It must be measured in wall time, not only in expansions, on the same closed
  targets and on some exits open today.

### 8.6 Using it in a campaign (note, nothing started)

- **On the cluster.** Kingsrow is a Windows DLL: there Wine inside a
  container would be needed. The user decided to do it. The preparation (host, container, scripts,
  validation) is in `docs/KINGSROW_SUL_CLUSTER.md`; nothing has been downloaded or launched yet.
- **Alternatively, on the PC.** The evaluations can be computed in advance for the X
  positions of the skeleton only (the known exits): about 1 s per move. The positions that the
  manager creates by splitting the nodes during the run are not known in advance; for those
  the engine would be needed during the run.
- **In any case** the scores remain order hints, outside the chain of certificates.

### 8.7 The second, third, fourth move of Kingsrow

**The question.** Instead of the engine's best move, is it better to try first the
second, the third or the fourth? A move that simplifies might reach the
database sooner even if the engine puts it third.

**The answer, flatly: no.** Node by node the first of Kingsrow costs less than the others in
four cases out of six. The cheapest closing move is not always the first, but it is not at
a fixed rank and no simple feature recognizes it. The data however are few:
only 28 nodes out of 74 have two known closing moves.

**The model of the cost paid at the node.** One tries first the k-th, then the others
in Kingsrow's order, up to the first move that closes; one pays the observed cost of
every move tried. It is a different model from the metric of 8.3, because here another
closing move also counts as a success, with its cost. The open moves have no verdict,
so there is a range:
- **pessimistic:** the open move does not close and its cost, which is partial, is wasted;
- **optimistic:** the nodes in which the k-th is open are excluded.

All at 1 s; at 10 s the picture is the same, with the differences stated below.

**What is at each rank** (the three sets together, counts of nodes; for «5+» counts
of moves):

| rank k | move of the proof | another that closes | open | lost | fewer than k moves |
|---|---:|---:|---:|---:|---:|
| 1 | 38 | 9 | 27 | 0 | 0 |
| 2 | 8 | 9 | 53 | 4 | 0 |
| 3 | 13 | 6 | 47 | 0 | 8 |
| 4 | 5 | 6 | 46 | 9 | 8 |
| 5+ (moves) | 10 | 8 | 179 | 97 | — |

The first closes in 47 nodes out of 74; the second in 17 out of 74, the third in 19 out of 66, the fourth
in 11 out of 66. When the move of rank k closes, its median cost is about that of the
cheapest known in the node (median ratio 1.0–1.6). The exception is the hard ones from rank 3
down: from 4 to 10 times, and without limit where the cheapest was proved for free.

**«I always try the k-th first»**: saving on the cost of all the moves of the node,
pessimistic / optimistic (in parentheses the nodes of the optimistic case):

| strategy | ladder | hard | pilots |
|---|---|---|---|
| k = 1 (Kingsrow) | 59% / 79% (20) | 79% / 79% (6) | 77% / 92% (21) |
| k = 2 | 50% / 79% (10) | 89% / 87% (4) | 69% / 84% (7) |
| k = 3 | 65% / 90% (14) | 75% / 77% (2) | 72% / 63% (11) |
| k = 4 | 67% / 76% (15) | 66% / 71% (2) | 65% / 76% (11) |
| random order (expected) | 52% | 60% | 53% |
| cheapest closing move first (ceiling) | 88% | 91% | 90% |

- **In the pilots** the first of Kingsrow is the best in both cases and at both budgets.
- **On the ladder and on the hard ones** k = 2, 3 or 4 sometimes win in the total, but the winners
  change with the budget: on the ladder at 10 s k = 4 wins with 78%; on the hard ones at 1 s k = 2 wins,
  at 10 s k = 3. They are sums of a few large nodes. The optimistic case, moreover, keeps from 2 to 21
  nodes.

**The same, node by node**, which does not depend on the large nodes:

| I try first the | nodes | costs less than the first | equal | costs more | where both have a verdict: less / equal / more |
|---|---:|---:|---:|---:|---|
| second | 74 | 11 | 21 | 42 | 4 / 1 / 9 |
| third | 66 | 15 | 10 | 41 | 3 / 0 / 4 |
| fourth | 66 | 10 | 7 | 49 | 2 / 0 / 7 |

At 10 s: 15 / 20 / 39, 13 / 13 / 40 and 10 / 8 / 48.

**Where the cheapest closing move is.** In the 28 nodes with at least two moves that
close, its Kingsrow rank is:

| | rank 1 | rank 2 | rank 3 | rank 4 or beyond |
|---|---:|---:|---:|---:|
| 1 s | 13 | 4 | 4 | 7 |
| 10 s | 9 | 7 | 6 | 6 |

The first of Kingsrow:
- in 13 nodes is the cheapest;
- in 7 closes but costs more (2.8 times at the median);
- in 8 does not close.

**For the move of the proof the rank does not tell the cost.** Its cost is 11–16% of the cost
of the node, at rank 1 as at rank 4 or beyond.

**The user's hypothesis, partly true.** The cheapest closing move is often not the
first of Kingsrow (15 nodes out of 28 at 1 s, 19 out of 28 at 10 s). But it is not at a fixed rank.
Always choosing the second, the third or the fourth loses more often than it wins.

**Who the cheap move is when it is not the first** (34 nodes, at 1 s):
- **pieces at the end of the forced sequence:** equal to the first of Kingsrow in 27 nodes,
  fewer in 5, more in 2;
- **material:** equal in 31;
- **replies of the opponent:** fewer in 11, equal in 18, more in 5;
- **offers a capture:** in 9 nodes, against 5 for the first of Kingsrow;
- **distance from the first:** within 20 points in 16 nodes out of 34.

It is not a move «that simplifies»: almost always it has the same pieces and the same material.

**The combined rule does not help.** «Among the moves within N points of the best, first the one
with fewer pieces after the sequence» was chosen by looking at these same data, with the
risk of fitting the sample. It does not beat pure Kingsrow:

| | ladder | hard | pilots |
|---|---:|---:|---:|
| pure Kingsrow | 61% | 76% | 74% |
| combined rule, N = 5, 10 or 20 | 61% | 74–75% | 74% |

It is the metric of 8.3; with the pessimistic model the rule loses 0–3 points.

**Piece bands.** With 28 nodes with two closing moves, split by band, the numbers do not
hold; I do not report them.

**What the data cannot say.**
- **The manager does not finish the moves.** It closes a node of X as soon as one move closes; the
  others stay open with a partial cost.
- **Moves proved for free.** In 6 of the 28 nodes the cheapest closing move cost
  less than 1 M in its subtree: it was proved almost for free, by the work of other
  branches. Its «alone» cost is not known.
- **The measurement that would be needed.** On the same nodes, run every move of X up to
  closure or to a fixed ceiling, one by one. It would give the true cost of every move and therefore the
  exact answer for every rank. It requires the cluster: it is a proposal, not started.

### 8.8 The «alone» cost of every move (measurement on the cluster)

**Why.** 8.7 could not answer: the manager closes a node as soon as one move
closes, and the others stay open with a partial cost. Here every move of X of the 74 nodes was
measured alone.

**What was run.**
- **The job:** 37065, label `ordine`, cpu04, 28 cores, script
  `tools/ordine_mosse/cluster/da_sola.sh`, ran to the end.
- **The targets:** 574, one per move: the position after the move, with the opponent to
  move and goal «X does not lose».
  - Before the launch it was checked that every position is a legal move of its
    node, with the right colour, and that the list coincides with the positions evaluated by Kingsrow.
  - None has 10 pieces or fewer: none was already decided by the database.
- **The work on every target:** a single solver job (`risolvi`, hint mode,
  worker options of the recommended configuration, database 2–10).
- **The ceiling:** 10⁹ expansions, in two stages: 10⁸ for all, then 10⁹ for the 333 targets
  still open.
  - At 10⁸ almost all the closing moves of the pilots and
    of the hard ones would have remained without verdict (inside the manager they cost 171 M and 729 M at the median).
  - The two stages are equivalent to a single ceiling of 10⁹: 4 targets closed at 10⁸, redone at
    10⁹, give the same expansions, 4 out of 4.
- **What counts:** only the number of expansions. No repetitions; the certificates were not
  verified.

**Outcomes:**
- **closes within 10⁹:** 134 moves;
- **lost for the database** (`PERDE_INDIZIO`): 154;
- **censored:** 286, still open at 10⁹. Their cost is unknown: one only knows that it is
  over 10⁹.

In 19 nodes out of 74 (0 of the ladder, 5 of the hard ones, 14 of the pilots) no move closes alone
within the ceiling. The manager closed them by splitting and using 28 cores; a single job does not
manage within 10⁹.

**Alone against inside the manager.**
- **Ladder: identical costs.** There every move was a leaf with its own job, and a
  deterministic job with the same options redoes the same search: it is also a check of the
  measurement.
- **Hard and pilots.** When the move of the proof closes alone, it costs less than in the manager:
  129 M against 729 M on the hard ones, 101 M against 172 M in the pilots, at the median. But 5 of the 8
  moves of the proof of the hard ones and 17 of the 36 of the pilots remain censored.
- **The moves «proved for free» of 8.7**, almost zero inside the manager, cost alone
  0.1 M on the ladder (5 moves), 169 M on the hard ones and 69 M in the pilots. There the manager had
  got them from the work of other branches.

**By Kingsrow rank (1 s).** Share of the moves that close alone within 10⁹:

| rank k | ladder | hard | pilots | all (closing moves / moves) |
|---|---:|---:|---:|---:|
| 1 | 90% | 38% | 42% | 45/74 |
| 2 | 67% | 0% | 22% | 28/74 |
| 3 | 58% | 14% | 24% | 24/66 |
| 4 | 46% | 0% | 18% | 18/66 |
| 5 or beyond | 6% | 3% | 8% | 22/294 |

Median cost, among those that close:
- **ladder:** 7.8 M at rank 1, 11.8 M at rank 2, 18.0 M at rank 3, 14.9 M at rank 4;
- **pilots:** 95, 92, 101 and 162 M;
- **hard:** too few moves close to say.

**Try one move at a time, up to the first that closes.** A censored move costs the
ceiling and does not close. «Ratio» = cost / cost of the theoretical ceiling (cheapest closing
move first):

| strategy | ladder | hard | pilots |
|---|---:|---:|---:|
| Kingsrow's order | 12.3 | 1.00 | 1.16 |
| Kingsrow's 2nd first | 18.8 | 1.08 | 1.21 |
| the 3rd first | 21.8 | 1.06 | 1.18 |
| the 4th first | 18.2 | 1.08 | 1.22 |
| current manager order | 18.3 | 1.26 | 1.24 |
| random order (expected) | 27.3 | 1.24 | 1.29 |
| the move of the proof found by the manager first | 1.04 | 1.00 | 1.05 |

- **On the ladder the ratio is large for one reason only.** It is enough that the first move
  tried does not close within the ceiling in 3 nodes out of 30 to pay 1 G each, against 0.5 G
  of the ceiling of the whole ladder. It is the risk of trying one move at a time.
- **The move of the proof found by the manager** is almost always the cheapest closing
  move (ratio 1.00–1.05).

**Where the cheapest closing move is.** In the 55 nodes in which at least one move closes
within 10⁹, its Kingsrow rank is:

| rank | 1 | 2 | 3 | 4 | 5 or beyond |
|---|---:|---:|---:|---:|---:|
| nodes | 28 | 5 | 10 | 4 | 8 |

**Probability of closing by gap from Kingsrow's first** (1 s, 100 = one man):

| gap | moves | closes within 10⁹ | lost | censored | median cost if it closes (M) |
|---|---:|---:|---:|---:|---:|
| 0 | 78 | 59% | 0 | 32 | 43 |
| 1–10 | 68 | 37% | 1 | 42 | 57 |
| 11–20 | 40 | 32% | 0 | 27 | 90 |
| 21–50 | 107 | 22% | 12 | 71 | 87 |
| 51–100 | 110 | 15% | 25 | 68 | 24 |
| over 100 | 171 | 5% | 116 | 46 | 10 |

The cheapest closing move is within a gap S in 28 nodes (S = 0), 31 (S = 5),
36 (S = 10), 40 (S = 20) and 50 (S = 50), out of 74. In 19 nodes no move closes.

**Answer to the user.** No: trying first Kingsrow's 2nd, 3rd or 4th does not
get closer to the ceiling than the 1st.
- **The three measurements say so:** the 1st closes more often than any other rank, it is the
  cheapest move in 51% of the nodes that close (28 out of 55), and Kingsrow's order costs less than
  every «k-th first» in all three sets.
- **The 3rd** is the cheapest in 10 nodes out of 55, the 2nd in 5, the 4th in 4.
- **To keep the cheapest in the group in half of the nodes** a gap of about 10
  points is needed (36 out of 74); for two thirds about 50 points (50 out of 74).

**For the rest, references:** Kingsrow now also runs on the cluster under Wine (validation
passed, branch `opus/wine`); how it is done and how it was validated is in
`docs/KINGSROW_SUL_CLUSTER.md` of that branch.

### 8.9 Data for whoever designs the manager policy

**The per-move table,** machine-readable: `_libro_carico/ordine_mosse/da_sola/mosse.tsv`
(outside git: the positions of the pilots come from the book). One line for each of the 574
moves of the 74 nodes, with:
- set, run, node, X, move (position after the move);
- Kingsrow score 1 s and 10 s, rank and gap from the first at 1 s;
- outcome, cost and ceiling alone, final pn and dn alone;
- outcome and cost inside the manager, with its unit;
- whether it is the move of the proof;
- capture, pieces after the sequence, replies and material (`caratteristiche.py`);
- number of moves of the node.

It is regenerated by `analizza.py --da-sola _cluster/ordine`.

**Three numbers for S = 0, 5, 10, 20, 50.** Costs alone, in millions of expansions:
- **(a)** all the moves within S of Kingsrow's best in parallel, the others never;
- **(b)** the same, but when a move of the group ends without closing its place
  passes to the next in Kingsrow's order;
- **reference:** all the moves in parallel, with the same rules;
- **(c) the actual cost of the nodes in the manager**, in its unit: physical without advances
  for ladder and hard, logical for the pilots.

| Set | S | moves in the group per node | (a) cost | (a) nodes not closed | (b) cost | (b) nodes not closed | all in parallel | (c) manager |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ladder | 0 | 1.1 | 4500 | 3 | 6814 | 0 | 2749 | 4518 |
| ladder | 5 | 1.5 | 1991 | 1 | 4121 | 0 | 2749 | 4518 |
| ladder | 10 | 1.9 | 2248 | 1 | 4377 | 0 | 2749 | 4518 |
| ladder | 20 | 2.3 | 2472 | 1 | 4601 | 0 | 2749 | 4518 |
| ladder | 50 | 3.3 | 2332 | 0 | **2376** | 0 | 2749 | 4518 |
| hard | 0 | 1.0 | 5386 | 5 | 35397 | 5 | 38143 | 141788 |
| hard | 10 | 2.0 | 10858 | 5 | 35869 | 5 | 38143 | 141788 |
| hard | 50 | 4.8 | 23188 | 5 | 37198 | 5 | 38143 | 141788 |
| pilots | 0 | 1.1 | 23588 | 21 | 128892 | 14 | 123554 | 200491 |
| pilots | 10 | 2.0 | 38056 | 18 | 125875 | 14 | 123554 | 200491 |
| pilots | 50 | 4.3 | 77179 | 14 | **118566** | 14 | 123554 | 200491 |

(Complete rows, also for S = 5 and 20, in `tabelle_da_sola.md`.)

**How to read it.**
- **(a) costs little but leaves nodes open.** In the pilots, at S = 0, 7 nodes remain open
  beyond the 14 in which no move closes; at S = 50 none more. On the ladder, up to
  S = 20, 1–3 nodes. The good moves are outside the group. In the hard ones the 5 open nodes are
  those in which no move closes anyway.
- **(b) closes as much as all in parallel, but with small S it costs more.** Trying a single
  move at a time pays the ceiling when the chosen move does not close.
- **With S = 50 (b) costs less than all in parallel,** 4% less in the pilots and 14%
  on the ladder, and closes the same nodes.
- **The useful margin is wide:** about half a man and 3–5 moves per node. A narrow margin
  does not pay.

**The assumptions.**
- A move alone is a job with one worker, not the manager with 28 cores that splits and
  continues the chains.
- The cores are divided in equal parts and the work is perfectly divisible: the model
  counts expansions, not wall time nor idle cores.
- The cost in the manager (c) has another unit, and includes splits and prefixes: it is not
  compared on equal terms.

**What remains censored.** 286 moves out of 574 are open at 10⁹, and in 19 nodes no
move closes. There the costs of the model are at most what was seen: a censored move
is counted 10⁹ and «does not close», while with more expansions it might close. The figures of the
hard ones and of the pilots depend heavily on this ceiling.

## Reproduction

All at low priority, one process, read-only on the data:

```sh
python -I -B tools/ordine_mosse/test_ordine_mosse.py      # corsa minuscola fatta a mano
python -I -B tools/ordine_mosse/estrai.py                 # una volta per corsa, incrementale
python -I -B tools/ordine_mosse/analizza.py --uscita _libro_carico/ordine_mosse/tabelle.md
```

- `estrai.py` reads the job folders listed in `RADICI`. It writes one JSON per run in
  `_libro_carico/ordine_mosse/estratti/` and skips those already done (`--forza` to
  redo them). The longest run takes less than a minute.
- `analizza.py` prints all the tables and writes the per-node detail, with the positions,
  in `_libro_carico/ordine_mosse/nodi.tsv`.
- The modules:
  - `corsa.py`: the reconstruction of a run;
  - `caratteristiche.py`: the features of the moves, with the generator of `ref/`.

Kingsrow (section 8). The tables are redone from the ledgers alone, without the engine:

```sh
python -I -B tools/ordine_mosse/test_kingsrow.py          # strumenti del motore, con un motore finto
python -I -B tools/ordine_mosse/analizza.py --kingsrow --uscita _libro_carico/ordine_mosse/tabelle.md
```

The engine itself is run only with the authorization of the project owner, on his
PC, in the order `sonda`, `diagnosi`, `valida`, `lotto [--stima] [--paralleli N]`:

```sh
python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow valida
python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow lotto --paralleli 4
```

- `kingsrow_guida.py`: the program that runs the engine; no other tool imports it;
- `kingsrow_lettura.py`: mappings, reading of the answers, samples, resumption (without engine);
- `kingsrow_analisi.py`: the tables of section 8 from the ledgers.

«Alone» cost (8.8–8.9). List of the targets, test of the executor, launch on the cluster (a single
job, automatic resumption), retrieval and tables:

```sh
python -I -B tools/ordine_mosse/da_sola_lista.py --stima     # controlli e tools/ordine_mosse/_carico_da_sola/ (fuori da git)
python3 -I -B tools/ordine_mosse/test_da_sola.py               # Linux: esecutore con un risolutore finto
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh ordine 28 1500 190 tools/ordine_mosse/cluster/da_sola.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
scripts/cluster/sol_ritira.sh ordine <id>
python -I -B tools/ordine_mosse/analizza.py --da-sola _cluster/ordine --uscita _libro_carico/ordine_mosse/tabelle_da_sola.md
```
