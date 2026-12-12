> English translation of docs/LIBRO_COME_GUIDA.md as of commit c3577c1. The Italian original is the authoritative text.

# Kingsrow's opening book as an untrusted guide for the proof

Ledger of the «libro» work (copy `libro/guida`, 15 and 16 November 2026). The file format is
in `docs/FORMATO_LIBRO.md`. The book **never enters a proof**: it only changes the order in which
the search tries the moves (`docs/DESIGN.md` 2.4). A wrong suggestion costs time, not
correctness; every certificate remains checked by the unmodified verifier.

## In short

- **The book is read in full.** 1 759 678 complete positions (pieces, kings, side to move), each
  with Kingsrow's score (positive good for Black, one man = 100) and the index of the
  chosen move. All reachable from the start with legal moves according to our generator; the 174
  positions at 3 plies are exactly the 174 openings of Gilbert's list.
- **Where the book ends** (the number that decides how much of the 20–24-piece wall the book can
  skip, section 3). Following for goal X the best book move for X and *all* the
  opponent's replies, the proof exits the book at 26 121 points for «White does not lose» and
  66 377 for «Black does not lose». Of these exits **about half happen with at most 18 pieces** (52%
  and 45%), **86% and 85% with at most 20**, and the rest (14–15%) between 21 and 24 pieces. Almost all the
  exits (95%) are opponent replies that the book has not analysed, not moves of X.
  In plies: peak at 18–20 for White, 17–21 for Black.
  Reading: the book carries the proof down to the 18–20-piece band along its lines, but leaves
  tens of thousands of positions to solve, a sixth of them still above 20 pieces.
- **Reliability** (section 2, job 36837, 326 single jobs between 12 and 18 pieces): where the
  book says that X is fine or level (score seen from X ≥ −3), X **never lost** in the 137
  solved cases (0 losses); where it says that X is much worse (≤ −100), X lost in **all**
  the 11 solved cases. In the intermediate band (−100, −30) 5 «hold» and 2 «fall». The book move
  for the side to move: in all the 11 solved cases in which the side to move does not lose, the book
  child does not lose either; a child taken at random outside the book loses in 7 cases out of 10 solved.
- **What was built** (off by default, deterministic, bound to the file by
  content): a reader (`tools/libro/`), a hints file, its use in the initial numbers
  of the worker (`--libro-suggerimenti`) and in the manager (`crea --libro`: estimates of the
  leaves, order of the children of a split, seed lines along the book, «simplify» preference).
- **Manager measurements** (section 5; jobs 36846, 36848, 36850, 28 cores): on 7 targets at 20–24
  pieces along book lines **none more closes** with the book; the only one that closes in
  a few minutes (L20_4, «Black does not lose») closes **more slowly**: 226 s → 240 s with the
  suggestions only, 264 s with the seed lines, 292 s with seed and «simplify». The seed lines change a lot
  the shape of the work (up to 17 times the nodes of the upper graph, redone work from 17–38% to
  9–14%, idle cores from 11–31% to 2–12%), but not the total work to close. The work outside
  the final proof stays at 97% with and without seed.
- **Recommendation for the pilot**: do not activate the book guide in the recommended
  configuration. Use it as a knowledge tool: the sign of the score is reliable (to
  choose which side and which goal to prove, and not to launch lost goals: a score ≤
  −100 for X was a loss in all the solved cases), and the skeleton of 3.1 says where the
  proof really has to search. The seed lines are useful only where the manager leaves cores idle
  (L22_0: 3.2 times the work in the same time), as a source of parallelism, not as a saving.

## 1. What is in the book (summary of FORMATO_LIBRO)

| | |
|---|---|
| Positions | 1 759 678 (8 870 with kings) |
| By number of pieces | 24: 21 748 · 22: 186 274 · 20: 582 288 · 18: 471 846 · 16: 89 821 · ≤ 14: about 19 000 (odd counts too) |
| By ply from the start | peak between 15 and 19 (≈ 220 000 each), tail up to 76 |
| Score | +1 in 52%, −1 in 44% (draw for Kingsrow), the rest almost all between −300 and +300 |
| Leaves (positions without children in the book) | 372 936; by pieces: 18 (160 034), 20 (68 199), 16 (66 128) the largest groups |
| Evaluation weights (`weights_ital_v2.bin`, `weights_nk_ital_v2.bin`) | present, outside the mandate, not read |

The score is not an exact minimax of the children (it is almost only for the ±1): it is the score
of Kingsrow's search on that position. It serves as sign and order of magnitude.

## 2. How reliable it is, where we can check

**Sample** (`libro.py campione --seme 20261115`): book positions without kings with 12, 14,
16 and 18 pieces, 8 per score class (draw |v| ≤ 3, small < 30, medium < 100, large ≥
100), both goals; plus 6 parents per step with the best book child for the side to
move and a legal child outside the book taken at random (goal: the side to move in the parent). One
single job per goal, mode `indizi`, recommended worker options
(`--lab-pezzi 3/2 --lab-pezzi-dn 3/2`), 3·10⁷ expansions, database 2–10. «Holds» = `NON_PERDE` ("does not lose")
with certificate `VALIDO` ("valid"); «falls» = `PERDE_INDIZIO` (loses if the database labels are
right). Job **36837** (cpu04, load at start 0.04; 16 cores; 11 minutes). No
certificate rejected.

Outcome of each goal according to the book score seen by the side that must not lose:

| score seen from X | holds | falls | unsolved |
|---|---:|---:|---:|
| < −100 | 0 | 11 | 21 |
| [−100, −30) | 5 | 2 | 24 |
| [−30, −3) | 9 | 0 | 23 |
| [−3, 4) | 45 | 0 | 19 |
| [4, 30) | 28 | 0 | 3 |
| [30, 100) | 26 | 0 | 6 |
| ≥ 100 | 29 | 0 | 3 |

- **No sign error** among the solved cases: never a side given as level or better that loses.
- Where the book gives a side as much worse, that side loses in all the solved cases; but two thirds
  of those cases are not solved at 3·10⁷ (it falls, if it falls, with a lot of work: median 3.8·10⁶
  expansions against 3.9·10⁵ for «holds»). Between −100 and −30 the book is cautious: 5 cases out of 7 hold.
- The solved positions are mostly up to 14 pieces: at 16–18 pieces the sample is little solved
  (at 18 pieces 2 out of 32): the measurement holds above all for the lower part, and its extension to 20+
  pieces is a hypothesis.
- **Moves**: 11 solved cases out of 11 in which the side to move does not lose and the book child is solved: the
  book child does not lose. The children outside the book: 7 lose, 3 hold (out of the 10 solved).

Full tables per step: `python3 -I -B tools/libro/analizza_affidabilita.py --risultati
_cluster/libro/36837/affidabilita.json --lista _libro_carico/affidabilita.txt --grafo _libro/grafo.tsv`.

## 3. Where the book ends, and the openings that would be needed

### 3.1 Exhaustion (`libro.py esaurimento`)

«Proof skeleton» of X: from the initial position, at X's nodes only the book child
best for X is followed, at the opponent's nodes all the legal replies; the book is exited when
X has no children in the book or when an opponent reply is not in the book.

| | White does not lose | Black does not lose |
|---|---:|---:|
| book positions in the skeleton | 12 728 | 34 077 |
| exits | 26 121 | 66 377 |
| of which opponent replies outside the book | 24 827 | 62 615 |
| of which X without a book move | 1 294 | 3 762 |
| exits with ≤ 16 pieces | 9% | 12% |
| exits with ≤ 18 pieces | 52% | 45% |
| exits with ≤ 20 pieces | 86% | 85% |
| exits with ≤ 22 pieces | 99.6% | 98% |

(pieces of the position from which the book is exited; plies of the exits: White 4–30, peak 18–20; Black
3–73, peak 17–21.)

### 3.2 The positions at 3 plies (`libro.py aperture`)

For «White does not lose» **one** first move is needed and, for each Black reply, **one** third
move: 7 positions. For «Black does not lose» what is needed is, for each of the 7 first moves, **one**
reply, and then **all** of White's third moves.

| goal, choice | positions at 3 plies | outside the book | notes |
|---|---:|---:|---|
| White, best book move | 7 | 0 | first move 23-19; scores −6…−1; book depth below 36–51 |
| White, minimum Gilbert difficulty | 7 | 0 | first move 23-19; difficulty 2…98 |
| Black, best book move | 47 | 10 | 4 of the 37 in the book are "probable loss" for White (difficulty 3692, 3384, 3198, 1002) |
| Black, minimum Gilbert difficulty | 7 | 0 | replies that offer the exchange: White has a single move (forced capture), 23 pieces |

The second way of choosing for Black is the «simplify» preference in miniature: replies after
which White is forced to capture. It is a hypothesis to be measured (the price: book scores
slightly favourable to White, −14…−1), not a fact. Gilbert's difficulty measures how
unbalanced an opening is for play, not the cost of a proof: it is used here only as an
a priori ordering. Full tables in `_libro/aperture3.txt` (derived data, not in the
repository).

## 4. The guide built

### 4.1 The hints file

`libro.py suggerimenti --radici <bersagli>` writes the book positions reachable from the
targets along book moves:

```
SUGGERIMENTI 1
fonte kr_italian.odb <sha256 del libro>
valore kingsrow_nero_positivo
pezzi minimo_entro 8 semimosse
pos <FEN canonico> <punteggio> [<pezzi>]
...
fine
```

`<pezzi>` (optional) is the minimum number of pieces of a book position within 8
plies below that one, along book moves: how quickly the line simplifies.

### 4.2 In the worker (`solver/src/libro_guida.*`)

`--libro-suggerimenti F [--libro-passo T] [--libro-fattore Fa] [--libro-livelli K]` (defaults
30, 4, 3). For a position of the file, with s = score seen from X and k = min(K, |s| div T):
s ≥ T ⇒ dn × Fa^k (hard to refute); s ≤ −T ⇒ pn × Fa^k (hard to prove). On top of
the initial numbers of all the other options; integer arithmetic, values in [1, MAXF]; never a
result. `configurazione.txt` declares `libro_suggerimenti <sha256> voci n passo T fattore Fa
livelli K`; the continuation of a session with another file is therefore refused. Without
the option the search code is the previous one (same function, no lookup in the file).

### 4.3 In the manager (`manager/gestore/libro_guida.py`, pn policy)

`crea --libro F [--libro-passo --libro-fattore --libro-livelli] [--libro-lavoratore si|no]
[--libro-seme S] [--libro-semplifica D]`. The file is copied as `libro.txt`; CONFIG moves to
version 5 with the line `libro <sha256> passo T fattore F livelli K lavoratore si|no seme S
semplifica D`; at every start the content of `libro.txt` is compared with the digest (otherwise
ALLARME ("alarm"), no job). Effects:

1. **estimate** of the open leaves: the same factor as the worker; finite numbers stay
   finite, decided or exhausted nodes do not change. A node that the book gives as lost is tried later,
   never removed.
2. **order** of the children of a split: first the choice of the side to move according to the book (for X the
   book move, for the opponent the most likely refutation); children outside the file
   count 0; at a tie the order of the generator.
3. **seed lines** (`--libro-seme S`): the initial wave continues S levels along the book: at the nodes
   of X it splits and follows only the first child in the order of 2; at the opponent's nodes it
   splits and follows all the children that are in the book. Each split adds *all* the
   successors: nothing is removed from the graph.
4. **simplify** (`--libro-semplifica D`): at X's nodes, among the book children within D points
   of the best, first the one with the minimum `<pezzi>` (the line that simplifies first).
5. `--libro-lavoratore si` (default) passes the same file to the jobs.

What it does not do: it never removes a child, never declares a node solved, never changes any
check. With `--libro` absent no function of the module is called.

### 4.4 Tests

- `solver/tests/test_libro.py` (CTest `libro`): good and bad hints files; same
  job twice = same files; hints that do not act (positions never met,
  `--libro-livelli 0`) = the previous search, byte for byte; with right, wrong and
  mixed hints the solved outcomes do not change and the certificates are `VALIDO`; `configurazione.txt` declares
  the file by content. Green in WSL.
- `manager/tests/test_libro.py`: CONFIG version 5 (writing, re-reading, refusals), `libro.txt`
  altered ⇒ no job; on real positions without database, with hints in favour of Black,
  of White and mixed (plus seed 4 and simplify 40) the same outcome as the run without book, two
  identical runs, certificates `VALIDO` elsewhere, second `esegui` without new decisions; the jobs receive
  the hints only with `--libro-lavoratore si`; the pure functions of the order and of the estimate. Green
  in WSL (12 runs with book, 10 with jobs different from those without).
- `tools/libro/test_libro.py`: the reader on tiny hand-built books (with `--vero` also
  facts of the real file).

## 5. Manager measurements

**Configuration** (docs/REVISIONE_GESTORE.md, «Configurazione raccomandata»): `crea --politica pn
--finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio --dividi
utile`, B0 = 10⁶, R = 2, D = 2, maximum budget 256 B0; `esegui --esecutore servizio --sessioni
400 --memoria-gb 160 --anticipa si --gestione-sessioni costo`; worker `--mib-tabella-max 4096
--lab-pezzi 3/2 --lab-pezzi-dn 3/2` plus the recommended options of laboratory 1; database 2–10;
28 processes; 12 minutes per run. Variant **libro** = the same plus `--libro <file> --libro-seme
6` (estimates, order, seed lines for 6 levels, the same hints to the worker; step 30,
factor 4, levels 3). Script `tools/libro/cluster/libro_02_gestore.sh`, targets chosen from the book
(`libro.py bersagli`: positions at 20, 22, 24 pieces with at least 300 descendants in the book), hints
file = the 22 357 book positions below the targets.

**How much book there is below the targets** (skeleton of 3.1 starting from the target):

| target | pieces | score | book positions below | depth | exits from the skeleton | of which ≤ 18 pieces |
|---|---:|---:|---:|---:|---:|---:|
| L20_0, goal W | 20 | −1 | 602 | 12 | 73 | 30% |
| L20_4, goal B | 20 | +1 | 900 | 13 | 15 | 100% |
| L22_0, goal W | 22 | −22 | 512 | 15 | 2 | 50% |
| L24_5, goal B | 24 | +28 | 20 385 | 83 | 1 981 | 62% |

**Job 36846** (cpu04, load at start 1.75; the load at the start of the following runs, up to
24, is the tail of the previous run on the same node: no other job was running there).

| target | variant | outcome | time (s) | jobs | expansions | redone | µs CPU / expansion | free slots | nodes of G | X nodes split | X alternatives per node |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_0_W | base | not closed | 734 | 583 | 8.88·10⁹ | 19% | 1.82 | 11% | 95 | 8 | 10.8 |
| L20_0_W | libro | not closed | 731 | 1 793 | 8.67·10⁹ | 14% | 2.06 | 4% | 681 | 63 | 7.4 |
| L20_4_B | base | **NON_PERDE** | **217** | 230 | 2.15·10⁹ | 38% | 1.85 | 29% | 62 | 1 | 10.0 |
| L20_4_B | libro | **NON_PERDE** | **266** | 1 273 | 2.64·10⁹ | 11% | 2.26 | 4% | 737 | 59 | 7.2 |
| L22_0_W | base | not closed | 722 | 36 | 1.45·10⁹ | 5% | 1.59 | 86% | 15 | 2 | 6.0 |
| L22_0_W | libro | not closed | 723 | 192 | 4.58·10⁹ | 13% | 1.69 | 59% | 47 | 5 | 6.8 |
| L24_5_B | base | not closed | 729 | 381 | 9.15·10⁹ | 17% | 1.67 | 20% | 58 | 1 | 10.0 |
| L24_5_B | libro | not closed | 732 | 1 815 | 8.54·10⁹ | 9% | 2.18 | 2% | 1 013 | 82 | 6.4 |

(«X alternatives per node»: children of a split node where X moves that had at least one job
or were split in turn. Both certificates of L20_4_B `VALIDO` in the folder with the
closure only.)

What they say:

- **No additional target closes.** The three that did not close do not close with the
  book either; the one that closes closes **more slowly** (266 s against 217, 1.23 times; 23% more
  expansions).
- The seed does what it should on the shape of the graph: many more nodes already split along the book (up
  to 17 times), fewer X alternatives tried per node (6–7 instead of 10), much less redone work
  (9–14% instead of 17–38%) and the cores almost always busy (free slots 2–4% instead of 11–29%). On
  L22_0_W, where the base run leaves 86% of the cores idle, the seed gives parallel work: 3.2 times
  the expansions in the same time (but the root does not close anyway).
- The price: the jobs are 3–6 times more numerous and smaller, and the CPU per expansion grows
  by 6–22% (shorter jobs: more start-up and wind-down per expansion; the lookup in the hints
  file is a table with a filter, its cost was not isolated).
- Jobs outside the final proof: in this run the closed folders were pruned before the
  count, which is therefore not reliable; see the next job.

**Job 36848** (cpu04, load at start 0.85; then the tail of the previous runs; 8 minutes per
run). The target that closes with four variants; three targets at 20 pieces with three variants.
**senzaseme** = hints to estimates, order and worker, without seed lines; **semplifica** =
libro (seed 6) plus `--libro-semplifica 40`. Hints file: 23 806 positions.

| target | variant | outcome | time (s) | jobs | expansions | redone | µs CPU / expansion | free slots | nodes of G | X alternatives per node |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_4_B | base | NON_PERDE | **226** | 232 | 2.16·10⁹ | 38% | 1.85 | 31% | 62 | 10.0 |
| L20_4_B | senzaseme | NON_PERDE | 240 | 233 | 2.16·10⁹ | 38% | 1.95 | 32% | 62 | 10.0 |
| L20_4_B | libro | NON_PERDE | 264 | 1 272 | 2.61·10⁹ | 11% | 2.28 | 4% | 737 | 7.2 |
| L20_4_B | semplifica | NON_PERDE | 292 | 1 277 | 2.91·10⁹ | 11% | 2.26 | 6% | 773 | 7.1 |
| L20_4_W | base | not closed | 492 | 283 | 4.89·10⁹ | 23% | 1.87 | 17% | 62 | 5.1 |
| L20_4_W | senzaseme | not closed | 492 | 283 | 4.89·10⁹ | 23% | 1.95 | 17% | 62 | 5.1 |
| L20_4_W | libro | not closed | 485 | 2 099 | 5.32·10⁹ | 9% | 2.26 | 6% | 1 996 | 4.5 |
| L20_5_B | base | not closed | 489 | 299 | 4.82·10⁹ | 27% | 1.82 | 22% | 54 | 8.0 |
| L20_5_B | senzaseme | not closed | 493 | 299 | 4.92·10⁹ | 28% | 1.86 | 20% | 54 | 8.0 |
| L20_5_B | libro | not closed | 482 | 1 481 | 5.18·10⁹ | 13% | 2.13 | 12% | 660 | 6.6 |
| L20_7_B | base | not closed | 497 | 376 | 5.27·10⁹ | 21% | 1.87 | 11% | 64 | 7.0 |
| L20_7_B | senzaseme | not closed | 496 | 375 | 5.04·10⁹ | 21% | 1.96 | 11% | 64 | 7.0 |
| L20_7_B | libro | not closed | 495 | 937 | 4.95·10⁹ | 12% | 2.09 | 5% | 217 | 7.2 |

- **senzaseme** changes almost nothing: same nodes, same jobs (232 against 233 on L20_4_B,
  identical on L20_4_W): at the high levels of the graph the children of a split already have the numbers of the
  parent's job (`seme` of continuo.py), and the hints act only on the leaves that
  do not have them; in the worker the book positions are a tiny fraction of the nodes. It costs
  3–5% of CPU per expansion (the lookup in the hints table at every new node, here
  isolated because the jobs are the same) and 6% of time on the target that closes.
- **semplifica** on L20_4_B is slower than plain libro (292 s against 264): on this target
  the line that simplifies first is not the cheapest to prove.
- Reproducibility: L20_4_B base and libro give the same jobs and the same numbers in
  jobs 36846, 36848 and 36850 (230–232 and 1 272–1 273 jobs in the summaries, which also count the
  jobs decided and not yet consumed at the end), as expected with the fixed sequence.

**Work outside the final proof** (job 36850, cpu04, load at start 5.1 — tail of 36848;
L20_4_B, folders not pruned; `tools/libro/analizza_corsa.py`). A chain of continued jobs is
«in the proof» if one of its jobs has the certificate, or a certificate of a child, in the
closure of the root certificate; a chain costs the expansions of its largest job (a
continued job counts from the start).

| variant | jobs | chains | chains in the proof | expansions of the chains | in the proof | outside the proof |
|---|---:|---:|---:|---:|---:|---:|
| base | 237 | 106 | 7 (6.6%) | 2.15·10⁹ | 7.1·10⁷ (3.3%) | **96.7%** |
| libro (seed 6) | 1 336 | 720 | 28 (3.9%) | 1.94·10⁹ | 4.6·10⁷ (2.4%) | **97.6%** |
| semplifica | 1 338 | 778 | 15 (1.9%) | 2.01·10⁹ | 5.0·10⁷ (2.5%) | **97.5%** |

The waste is even higher than that of Chinook's manager (78% of the searches outside the proof),
and **the seed along the book does not reduce it**: the part that ends up in the proof is small in both
cases (the closed proof tree of L20_4_B costs 5–7·10⁷ expansions, the run 2·10⁹). The main
cause is not the order of X's moves at the high levels (there the book and the manager choose
well early: 10 or 7 alternatives per X node, but almost all closed quickly), but the IGNOTO ("unknown")
attempts before the splits and the jobs on nodes later closed by the job of an ancestor: the work
that the continuation and the splits redo or abandon.

## 6. What the book can and cannot do

- **It can** tell which side is better (reliable where we could check) and which move
  a strong engine plays; give the proof a skeleton of lines already explored; indicate the 7
  positions at 3 plies that «White does not lose» needs (with 23-19) and the 47 (or 7, with the
  choice of the replies that force a capture) of «Black does not lose».
- **It cannot** make a difficult position cheaper: the book lines are those in which
  the opponent plays the strongest replies, at level material, and there the proof costs as much as before. The
  exits from the skeleton are tens of thousands, a sixth of them above 20 pieces.
- «Outside the book» means «not analysed», not «bad»: 95% of the exits are opponent replies
  that the book has not looked at, and they must all be proved.

## 7. Discarded, risks, questions for the author

- The book's move indices (`mossa`, `mossa2`) are not used: Kingsrow's move order
  is not reconstructed with certainty (FORMATO_LIBRO 5.3). The guide uses the children present
  in the book and their scores.
- The positions with kings (0.5%) are read with their score like the others.
- Risk: reliability is measured up to 16 pieces (at 18 little is solved); at 20+ it is a hypothesis.
- Risk: the worker's CPU per expansion grows by 3–5% with the hints active (lookup
  in the table for every new node); off, the cost is nil (no lookup).
- Not tried: factors other than step 30 / factor 4 / levels 3; seed of depth other than 6;
  simplify with thresholds other than 40; Gilbert's difficulty as an ordering in the manager (only
  as analysis of the openings, 3.2).
- Questions for Ed Gilbert: in FORMATO_LIBRO 7.

## 8. Ledger of the jobs on the cluster (label `libro`, node cpu04)

| Job | Load at start | Cores | Content | Outcome |
|---|---|---:|---|---|
| 36835 | 0.09 | 16 | reliability, first attempt | build failed (`docs/` was missing from the copied folders) |
| 36837 | 0.04 | 16 | reliability: 326 single jobs, 12–18 pieces | complete; no certificate rejected |
| 36846 | 1.75 | 28 | manager base / libro, 4 targets, 12 min | complete; L20_4_B `VALIDO` in both |
| 36848 | 0.85 | 28 | manager, 4 targets at 20 pieces, 3–4 variants, 8 min | complete; L20_4_B `VALIDO` in all |
| 36850 | 5.1 (tail of 36848) | 28 | L20_4_B without pruning: work outside the proof | complete; `VALIDO` |
| 36851 | 7.8 (tail of 36850) | 28 | correctness net: `gestore3_04_finale.sh` unchanged + `manager/tests/test_libro.py` (`tools/libro/cluster/libro_03_rete.sh`) | **RETE VERDE** ("net green"), **REVISIONE VERDE** ("review green") (out-of-place reproducers 0, anticipation mode green); worker suite 20/20 including the new CTest `libro`; 0 compiler warnings; manager `test_libro` OK |

With the book options off the search and manager decisions are the previous ones: the
full net passes with no change to its tests, and the B3 tests (worker) show that with the file
present but without effect the job files are identical byte for byte.
