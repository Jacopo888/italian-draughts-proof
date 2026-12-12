> English translation of docs/LABORATORIO_1_STIME_INIZIALI.md as of commit c3577c1. The Italian original is the authoritative text.

# Laboratory 1: initial estimates and the shape of the search

Ledger of 14 November 2026. First chapter of the algorithms laboratory
(DESIGN, phase 5). Measurements only on the cluster, with `scripts/cluster/sol_job.sh`,
label `lab1`, one job at a time. Code only in `solver/`; no default option
changed: the recommendations are for the coordinator.

## In brief

- **Why the search descends to 100,000 plies.** It is not the loose thresholds
  nor the order of the children: it is **TCA**. At the bottom of the descents there are
  kings-only endgames (4–9 pieces) in which almost every new position has at least one
  "old" child (already met higher up, by transposition). TCA then raises the
  thresholds at every level (`th := max(th, numero + 1)`) and descends further: on
  levels beyond the thousandth, 93–98% of activations are a **first
  expansion**, 99–100% enter with `inc` on and 93–99% raise the thresholds.
  The rule "raise until you expand a leaf" never stops, because the
  leaf just expanded again has old children. The guard does not fire (every
  first expansion is a progress event). The thresholds are not infinite: they are
  tight (median margin 2–4), but they are raised again at every level.
- **The proof.** Limiting to K the consecutive TCA raises along the path
  (`--lab-tca-limite`, K = 2–4), **with the (1,1) estimates of the specification**, brings the
  solved jobs of the tuning half from 20 to 36 of 64 and makes every stop for
  depth disappear, like mobility (35). Mobility breaks the chain
  indirectly (the effect goes through the AND nodes: mobility in the OR nodes alone does not
  help): it makes the search choose forced lines, which leave the kings endgames early. On
  its own, the TCA limit removes the descents but does not guide: in the held-out half
  it solves 30 jobs against 33 for mobility and is slow on the common ones.
- **The best device**: mobility + evaluation of the position for X
  (forced captures resolved and database where it covers, otherwise material) + ε = 1/4
  (`quiete_eps`). Held-out half (62 jobs, never used for choosing):
  **35 solved against 18** for the reference and 33 for mobility alone; on the 18
  jobs solved by both **21.7 → 6.3 s** (×3.4; mobility ×1.45).
  Database 2–10: the evaluation with quiescence (without ε) solves 54 jobs out of 74
  against 42, time on the common ones ×3.4.
- **No certificate rejected**: 3,750 runs, 1,769 certificates (of
  all variants, reference and exploration included), all `VALIDO` ("valid") for
  `dama_verify cert`; no errors.
- **The openings are not solved** by any device within 10^8
  expansions; the middlegame (16–20 pieces) goes from 1 to 6 solved out of 10
  in the held-out half.
- Options off = search as before: `contatori_benchmark` 14/14 identical, and the
  52 4 GiB jobs of the realistic bench of the third round give counters
  identical to those recorded in job 36575 (base and mobility).
- Jobs: **36594** (build, mechanical tests, diagnosis, set, first
  screening), **36600** (second screening), **36603** (last combinations, held-out
  half, database 2–10), **36605** (full suite and suite with
  the recommended option), **36607** (case C5 by component), **36608**
  (suite `lab1_*` without ε).

## 1. Diagnosis of the descents

### Tool

`--diagnosi si` (off by default) writes `diagnosi.txt`: first and repeated
expansions per decade of depth, activations, activations with `inc`,
TCA raises, exits (pn over threshold, dn over threshold, solved, by
exception), distinct positions expanded beyond 100, 1,000, 10,000 levels, and the
report on the deepest path (every power of two from 1,024) and on the
path at the moment of the depth stop: pieces, irreversible plies
(captures, man moves, promotions), length of the tail of
kings-only moves, and for depth stretches the share of first expansions, of
`inc` on, of raises, the thresholds and the margins `th − numero`. It does not touch the
search: the counters with and without diagnosis are identical (52 of 52).
`tests/lab1_diagnosi.py` makes the table from it.

### Data (job 36594, 26 4 GiB jobs of the third-round bench, budget 10^8)

With the options off 19 jobs out of 26 end `IGNOTO profondita` ("unknown", depth).

| Jobs | Expansions at the stop | Share at depth < 100 | < 1,000 | < 10,000 | Expansions ≥ 1,000 (distinct) | Bottom of the path |
|---|---|---|---|---|---|---|
| openings a01, a02, a04–a08 | 19.6–68.2 M | 94–98% | 95–98% | 95–98% | 0.46–1.25 M (94–98% distinct) | 6–9 pieces, all kings |
| near c01, c02, v01B, v04B, v06B, v11B | 2.8–4.8 M | 38–76% | 43–78% | 60–83% | 0.94–2.75 M (about 80% distinct) | 5 kings |
| ablation x06B, x09B, x11B | 1.3–2.3 M | 20–56% | 23–59% | 43–68% | 0.94–1.58 M (about 80% distinct) | 4–5 kings |
| v12W (solved after 10.8 M) | — | 6% | 33% | 75% | 7.3 M (6.3 M distinct) | 5 kings |
| x15B (`archivio_pieno`) | 41.7 M | 0.3% | 2% | 22% | 40.9 M (17.4 M distinct) | 7 kings |

On the paths at the stop (100,001 nodes, all distinct by construction):

- the last ~99,500 plies are **kings-only moves** (no capture,
  no man moved): the part with men and captures lasts a few hundred
  plies, then the search stays in a kings endgame;
- in the stretches beyond level 1,000: **93–98% first expansions, 99–100% `inc`
  on at entry, 93–99% TCA raises**; median of 4–7 open children, of
  which 1–2 "old" (md(c) ≤ md(n));
- the thresholds are finite and tight: median margin `th − pn` and `th − dn` of
  2^1–2^2. It is not an infinite threshold that propagates: it is the repeated raise.

In the openings the descent costs little work (2–6% of the expansions), but it kills
the job: it stops at 20–68 M expansions instead of using the budget. Near the
database and with ablation it weighs 25–80% of the expansions. In `certo` mode
(v12W, the near ones with a losing goal, the ablation) the case is that of D10:
the database does not certify losses, so the search must chase the
opposing kings down to "X without moves"; in `indizi` mode (openings) the kings
are 9, above the 2–8 database.

### The mechanism

TCA (RISOLUTORE 4.2, [K10] fig. 3): if a node has an "old" open child,
`inc` becomes true and at the first iteration `th_p := max(th_p, pn + 1)`,
`th_d := max(th_d, dn + 1)` are raised; the node therefore does not exit, it chooses the best
child and passes `inc` to it. [K10] p. 110 justifies the rule with
the observation that "most nodes have only normal children". In
kings endgames this is false: positions with few kings are reached by many
roads, so the child of a new node is often already in the table with a smaller
md. The new node, just expanded, has `inc := falso` (line "if n is a
leaf"), but the next line turns it on again because it has an old child. So
every level raises its own thresholds one above its own numbers and the descent
continues as long as it finds new positions; no event stops it before
`max_profondita`. The stall guard does not intervene because every level is
a first expansion (event E1).

### What makes the search come back (verified)

| Variant ((1,1) estimates unless indicated) | Tuning half: solved / 64 | Depth stops | Comment |
|---|---|---|---|
| reference | 20 | 41 | |
| `--lab-tca-limite 1` / `2` / `4` | 34 / 36 / 35 | 0 | at most K consecutive raises on the path |
| `--lab-tca-limite 16` / `64` | 25 / 20 | 13 / 40 | too wide: the descent restarts |
| `--tca no` | 24 | 0 | no descents, but cycles: many closures, 13 jobs stopped by the 600 s cap with few expansions |
| `--lab-tca-stretto si` (old if md(c) < md(n)) | 21 | 38 | not enough |
| `--lab-parita progresso` (on ties, irreversible moves first) | 17 | 44 | the order of the children is not the cause |
| mobility only in OR nodes / only in AND nodes | 18 / 28 | 41 / 15 | the effect of mobility goes through the AND nodes |
| mobility (`--iniz mobilita`) | 35 | 0 | |

Conclusion: the descent is produced by the TCA raise repeated without limit;
anything that breaks the chain (a limit K, or numbers that grow
in the AND nodes as with mobility) brings the search back. Mobility
does not eliminate the mechanism, it makes it rare: it makes TCA choose forced lines,
which reach captures and therefore new positions with normal children.

## 2. Evaluation set

`solver/tests/lab1_insieme.txt`, frozen (job 36594), reproducible:

| Group | Positions | Origin | Mode, database |
|---|---:|---|---|
| `apertura` | 10 | `campiona-gioco 30 6 12 101 20 24 4 0`: 6–12 plies, 20–24 pieces, equal material | `indizi`, 2–8 |
| `medio` | 10 | `campiona-gioco 30 20 60 202 16 20 4 0`: 16–20 pieces, equal material | `indizi`, 2–8 |
| `vicino` | 16 | `campiona-gioco 40 30 140 303 9 12 4 1`: 9–12 pieces, at most one piece of difference | `indizi`, 2–8 |
| `ablazione` | 10 | `campiona-gioco 30 40 160 404 7 9 4 1` | `certo`, 2–8 with ablation 6 |
| `r3vicino`, `r3ablazione` | 11 + 6 | the 4 GiB rows near the database and with ablation of `benchmark_realistico_3.txt` (v06W and v06B are the same position) | as in the third round |

Every position with **both goals** (W and B): 126 jobs. Budget
10^8 expansions, 4 GiB table, safety cap of 600 s of search, 28
pinned processes, one per physical core.

- `campiona-gioco` (new subcommand): games from the initial position in which
  every move is chosen by a short alpha-beta (4 plies, extended captures) on
  material with a small advancement term and seeded noise on the
  root moves; it stops after P plies (P in the interval) when the
  pieces are at most t (t in the interval), then continues up to a position
  without captures; it keeps only positions without captures for either side, with moves,
  balanced, not duplicated. Deterministic per seed.
- Selection (`tests/lab1_scegli.py`): candidates in the sampler's order,
  discarding the trivial ones (both goals solved by the reference and
  by mobility in fewer than 25,000 expansions in an exploration at 10^7),
  keeping the first 10/10/16/10.
- **Halves**: positions alternated, in order, into half `T` (tuning) and
  `V` (held out); both goals of a position are in the
  same half. 64 jobs in T, 62 in V. Selection rule fixed before
  looking at V: most solved in T, on ties the time on the jobs solved by all.
- Database 2–10 (job 36603): the same positions of the groups `medio`, `vicino`,
  `r3vicino`, with the complete database (74 jobs, both halves).

All times are of the whole process (`tempo_totale`: search, closures,
extraction). The IGNOTO and the `PERDE_INDIZIO` ("loses, hint") are censored: they have no
solution time. "Solved" = `NON_PERDE` ("does not lose") or `PERDE` ("loses") with a `VALIDO` certificate.

## 3. Devices

All behind options off by default (`solver/README.md`, laboratory 1
section). They are all devices on the **numbers**: they decide which open
child is tried and when `MID` returns, never what is solved.

**Why none of them can make a result wrong.** (1) INIZ always returns
a finite pair in [1, MAXF] (`iniz_lab` limits explicitly): never 0 or INF,
so it never declares a node solved (3.3, 3.4 "clamp"). (2) The
classifications (3.1), repetition (4.1), the archive, PEND with discharge,
lowering and truncation (4.4), the closure (4.3.2) and the extraction (6) never
read the numbers. (3) The thresholds (TCA limit, ε, definition of
"old") only decide when an activation exits open; termination is
guaranteed by the budget, completeness with unlimited memory by the guard with
closure (4.3.4), which does not change. (4) The `quiete` evaluation reads the
database **without** producing terminals: a database value serves only to
choose a number; the position stays an internal node until `classifica`
says otherwise. (5) The tie rule only changes which open child is
chosen between two with equal number. (6) In any case, every result goes through
`dama_verify cert`: **1,769 certificates, all `VALIDO`** (36594: 47 in the
diagnosis, 155 in the exploration, 239 in the first screening; 36600: 562; 36603:
187 + 327 + 252), no run with an error out of 3,750.

| Option | What it does |
|---|---|
| `--lab-mobilita entrambi|or|and`, `--lab-mob-tetto K`, `--lab-mob-scala P` | INIZ by mobility: (1, n) in OR nodes, (n, 1) in AND nodes, n = moves (cut at K, scaled to P%), only in one node type if requested |
| `--lab-valutazione materiale|quiete`, `--lab-val-a A`, `--lab-val-b B` | class c ∈ {−2..+2} of the position for X: material (man 2, king 5 half-units: ±1 from one man of difference); with `quiete` forced captures are resolved with a captures-only minimax (at most 256 nodes) and quiet positions covered by the database (respecting the ablation) give ±2. c > 0: in OR nodes dn ×(1 + B·c), in AND nodes dn + A·c; c < 0: in OR nodes pn + A·|c|, in AND nodes pn ×(1 + B·|c|). With c = 0 mobility remains (EF-PN of Winands–Schadd, adapted to "X does not lose") |
| `--lab-profondita D` | (p, q) × (1 + d/D): penalty for length |
| `--lab-rimescolo R`, `--lab-rimescolo-fattore F` | after R kings-only plies on the path, dn × F (the one who must make progress is X's opponent) |
| `--lab-tca-limite K` | at most K consecutive TCA raises along the path |
| `--lab-tca-stretto si` | old child if md(c) < md(n) instead of ≤ |
| `--lab-parita progresso` | on equal number, an irreversible child first |
| `--epsilon 1/4` (already existing) | child threshold ⌈x2·(1 + ε)⌉ ([PL07]) |

### Results on the tuning half (T, 64 jobs; jobs 36594, 36600, 36603)

The reference is rerun in every job (identical counters). Time on the common ones:
sum of the times on the jobs solved both by the reference and by the variant.

| Variant | Solved | Depth stops / archive full | Common: ref. → var. (s) | Geometric mean of the ratios |
|---|---:|---|---|---:|
| reference | 20 | 41 / 0 | — | 1.00 |
| mobility | 35 | 0 / 1 | 32.8 → 3.7 | 1.61 |
| `tca-limite 2` | 36 | 0 / 1 | 32.2 → 6.1 | 1.18 |
| mobility + `tca-limite 1` / `16` | 36 / 35 | 0 | 32.2 → 4.2 / 3.6 | 1.58 / 1.60 |
| mobility + tie progress | 37 | 0 / 1 | 32.8 → 3.9 | 1.56 |
| mobility with cap 4 | 36 | 0 / 1 | 32.2 → 4.2 | 1.51 |
| mobility + depth D = 200 | 36 | 0 / 1 | 32.2 → 3.8 | 1.59 |
| mobility + reshuffle 16 × 4 | 36 | 0 / 1 | 32.2 → 4.4 | 1.54 |
| ε = 1/4 alone | 16 | 43 / 1 | 1.6 → 2.0 | 0.99 |
| mobility + ε | 38 | 0 / 9 | 32.2 → 2.7 | 1.74 |
| mobility + ε, archive 2 GiB | 38 | 0 / 1 | 33.4 → 2.7 | 1.74 |
| mobility + ε + `tca-limite 2` | 38 | 0 / 10 | 33.4 → 4.2 | 1.57 |
| `tca-limite 2` + ε | 37 | 0 / 3 | 33.4 → 7.3 | 1.11 |
| material (a 8, b 2) | 36 | 0 / 1 | 32.2 → 3.2 | 1.75 |
| quiescence (a 8, b 2) | 35 | 0 / 1 | 32.8 → 3.2 | 1.87 |
| quiescence (a 2, b 1) / (a 32, b 4) | 36 / 36 | 0 | 32.2 → 3.7 / 4.3 | 1.63 / 1.80 |
| quiescence (a 8, b 2) + `tca-limite 4` | 35 | 0 / 1 | 32.2 → 3.3 | 1.85 |
| **quiescence (a 32, b 4) + ε** | **38** | 0 / 3 | 33.4 → 5.8 | 1.74 |

On the 16 jobs solved by all variants of job 36603 (T): reference 1.6 s,
mobility + ε with 2 GiB archive 1.0 s, **quiescence + ε 0.6 s** (0.08 M expansions
against 0.50 M). By group (T): openings 0/10 for all; middlegame: 0 for
the reference, 2–3 for the best devices; ablation 1 → 7 out of 10;
`vicino` 10 → 12 out of 16; `r3vicino` 7 → 10–11 out of 12.

Choice according to the rule: **quiescence (a 32, b 4) + ε = 1/4** and mobility + ε
(2 GiB archive) tied on 38, the former faster on the common ones.

### Results on the held-out half (V, 62 jobs; job 36603)

| Variant | Solved | apertura | medio | vicino | ablazione | r3vicino | r3ablazione | Common ref. → var. (s) | Geom. mean | Archive full |
|---|---:|---|---|---|---|---|---|---|---:|---:|
| reference | 18 | 0/10 | 1/10 | 5/16 | 4/10 | 6/10 | 2/6 | — | 1.00 | 1 |
| mobility | 33 | 0 | 4 | 9 | 6 | 9 | 5 | 21.7 → 15.0 | 1.39 | 5 |
| `tca-limite 2` | 30 | 0 | 1 | 9 | 6 | 9 | 5 | 21.7 → 23.4 | 0.96 | 1 |
| mobility + ε | 33 | 0 | 4 | 9 | 6 | 9 | 5 | 21.7 → 14.0 | 1.39 | 16 |
| mobility + ε, archive 2 GiB | 34 | 0 | 5 | 9 | 6 | 9 | 5 | 21.7 → 16.5 | 1.42 | 3 |
| material | 32 | 0 | 3 | 9 | 6 | 9 | 5 | 21.7 → 10.8 | 1.38 | 1 |
| quiescence (a 32, b 4) | 32 | 0 | 3 | 9 | 6 | 9 | 5 | 21.7 → 10.0 | 1.46 | 0 |
| **quiescence + ε** | **35** | 0 | **6** | 9 | 6 | 9 | 5 | **21.7 → 6.3** | **1.61** | 4 |

On the 16 jobs solved by all variants (V): reference 10.6 s, mobility
6.5 s, quiescence 4.2 s, **quiescence + ε 3.7 s** (0.80 M expansions against 3.62 M);
median 0.02 s for all (many short jobs), 75th percentile 0.23 → 0.14 s,
maximum 5.3 → 2.6 s. The gain on the held-out half confirms the ordering
of the tuning; the TCA limit alone, which in tuning tied with
mobility, here solves fewer (30) and is slower on the common ones: it removes the descents but
does not guide the search.

Secondary quantities (V, medians per group): re-expansions per first
expansion 0.92 → 0.71 in the openings and 0.80 → 0.72 in the middlegame with
quiescence + ε (mobility alone rises to 2.6 and 1.7: ε compensates); replacements per
expansion in the openings 0.15 → 1.02 (with ε the 4 GiB table fills up:
more distinct nodes are explored); closures: the reference does one (the
final one, 7–23% of the time in the near jobs), the devices almost none;
median maximum depth: 100,000 → 44–133 (absolute maximum 3,217). Speed per expansion:
no measurable cost of the evaluation (openings: reference 533,000
exp./s, quiescence + ε 546,000; node cpu04 had another job, so the
speeds are indicative, the counters are not).

### Database 2–10 (job 36603, 74 jobs, both halves)

| Variant | Solved | medio (20) | vicino (32) | r3vicino (22) | Common ref. → var. (s) | Geom. mean |
|---|---:|---|---|---|---|---:|
| reference | 42 | 2 | 24 | 16 | — | 1.00 |
| mobility | 52 | 9 | 24 | 19 | 48.3 → 28.6 | 1.27 |
| `tca-limite 2` | 49 | 6 | 24 | 19 | 48.3 → 44.7 | 1.01 |
| mobility + ε | 55 | 11 | 24 | 20 | 48.3 → 25.4 | 1.31 |
| quiescence (a 32, b 4) | 54 | 11 | 24 | 19 | 48.3 → 14.3 | 1.63 |

With the complete database the `quiete` evaluation is the fastest (×3.4 on the
42 common ones, maximum 16.4 → 7.5 s): forced captures lead more often into
the database. The combination with ε was not run with the 2–10 (still to
do in the pilot).

## 4. Recommendation for the pilot

**Initialization:** `--lab-mobilita entrambi --lab-valutazione quiete
--lab-val-a 32 --lab-val-b 4 --epsilon 1/4`. Accompanying settings:

- **`--mib-archivio 2048`** (at least): with ε the 1 GiB archive fills up more
  often (mobility + ε: 16 jobs out of 62 `archivio_pieno`; 3 with 2 GiB). With 28
  workers and a 4 GiB table they fit in the node's 503 GB.
- **4 GiB table** as in the third round (not remeasured: with ε the
  openings replace about one entry per expansion, so in the openings
  a larger table, up to ~10 GiB with 28 workers, must be measured in the
  pilot).
- **`max_profondita` 10^5 unchanged**: with the device the median maximum
  depth is a few tens of levels and the maximum observed 3,217
  (with mobility alone 656); the limit remains a safety net.
- **Guard 10^4 unchanged**: it was not the limiting factor (with the
  devices the closure is almost never needed).
- **Budget**: the IGNOTO now consume the whole budget (10^8 expansions are
  about 140–170 s with 28 processes) instead of stopping at 2–60 M for
  depth. The per-job budget must be chosen knowing this.

**Risks.** (1) The evaluation is hand-made (material, weights a = 32, b = 4 chosen
on a small grid): wrong weights can make the search worse
than mobility ([WS10]); in tuning all the weights tried are between 35 and 38
solved. (2) ε increases distinct work: table and archive fill
sooner (above). (3) The sample is small (126 jobs, 18 old positions) and
the openings do not distinguish the devices: no data on what happens at
10^9–10^10 expansions. (4) The recommended combination was not run
with the 2–10 database. (5) With ε, case C5 of `grafi_obbligatori`, which assumes ε = 0, no longer
finds the cycle it must prove (section 7): a decision on the test is needed.
(6) TCA keeps its descent mechanism: the
evaluation makes it rare, not impossible; if depth stops reappear in the pilot,
the tested cure is `--lab-tca-limite 2–4`, which does not worsen the
tuning half when combined with mobility.

### Changes to the specification that the recommendation would require (proposals)

1. RISOLUTORE 3.4: default INIZ = mobility × evaluation class for X
   (definition of `iniz_valore` and of the two formulas of `iniz_lab`), with the
   parameters a, b as declared parameters in `configurazione.txt` (2.8, 9.5).
2. RISOLUTORE 3.3 and 12.1 S3: default ε 1/4 instead of 0.
3. RISOLUTORE 2.8: default `mib_archivio` 2048.
4. RISOLUTORE 4.2: note that the argument of [K10] ("most
   nodes have only normal children") does not hold in kings endgames, with the measurement of
   this document; optionally the limit K of consecutive raises as a
   laboratory parameter (default off).
5. RISOLUTORE 12.4 D10: the descents beyond 10^5 were TCA, not the natural
   depth of the `PERDE` in `certo` mode: with mobility the `PERDE` in `certo`
   of the bench (v01B, v06B, v12W, x06B, Rx16W, X08B…) are solved with paths
   of 100–200 levels.

## 5. Tests

- `contatori_benchmark` (job 36594): 14/14 jobs with counters equal to the
  reference, 11 certificates accepted. Selftest: 16,573 checks, 0 failed.
- Third-round bench with the diagnosis on: 52/52 jobs (base and mobility)
  with counters identical to job 36575.
- Full suite and suite with the recommended option: section 7.

## 6. Reproduction

From the root, with Git Bash, one job at a time:

```sh
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 28 120 200 solver/cluster_jobs/lab1_01_diagnosi.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 28 120 200 solver/cluster_jobs/lab1_02_vaglio.sh solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 28 120 200 solver/cluster_jobs/lab1_03_verifica.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 16 100 64 solver/cluster_jobs/lab1_04_suite.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 8 30 16 solver/cluster_jobs/lab1_05_c5.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 16 60 64 solver/cluster_jobs/lab1_06_suite_senza_eps.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

The first builds `dama_verify` and `dama_solver` (`cascadelake lto`, without
PGO so that every option runs the same compiled code) in `$BUILD/bin`; the
following ones reuse them. Summaries without rerunning anything:

```sh
python3 -I -B solver/tests/lab1_banco.py --riassunto _cluster/lab1/36603/verifica.json --riferimento base
python3 -I -B solver/tests/lab1_diagnosi.py _cluster/lab1/36594/diagnosi.json base
```

Raw results in `_cluster/lab1/<id>/` (`diagnosi.json`, `vaglio1.json`,
`vaglio2.json`, `taratura3.json`, `verifica.json`, `completo.json`, `.tsv`,
`ctest.log`). On the laptop: only single-thread compilation and selftest.

## 7. Suite

Job **36605** (cpu02, 16 cores, Release build on ``,
`DAMA_SOLVER_PROCESSI=4`, `DAMA_SOLVER_A_PROCESSI=2`, `ctest -j4`), with
`-DSOLVER_TEST_LAB1_OPZIONI="--lab-mobilita entrambi --lab-valutazione quiete
--lab-val-a 32 --lab-val-b 4 --epsilon 1/4"`:

| Test | Options off | With the recommended option (`lab1_*`) |
|---|---|---|
| selftest, figli_generatore, grafi_corpus, grafi_obbligatori, grafi_casuali, differenziale, robustezza, reali_V, classifica_database, lettori_database, lettori_sintetici, contatori_benchmark | all PASS | grafi_corpus, grafi_casuali, differenziale, robustezza, reali: PASS; **grafi_obbligatori: only case C5 FAILED** (below) |
| ablazione_A | only the three admitted PERDE k = 5 layers fail: **16/20, 13/20, 13/20**, solved **229** (m = 1) and **229** (m = 2), as in the reference | **solved 238 (m = 1) and 239 (m = 2)**; PERDE k = 5: 20/20 and 18/20 (m = 1, B and W), 20/20 and 19/20 (m = 2); a single layer below quota (m = 1 W loses k = 5, 18/20 against 95%) |

The ablation test, which measures precisely the proofs that the reference does not
close within 60 s, improves by 9–10 jobs out of 240 for each m; the PERDE
k = 5 layers go from 16/13/16/13 to 20/18/20/19.

**Case C5 of `grafi_obbligatori`.** It is an 8-node graph built so that
df-pn **with ε = 0 and TCA off** cycles endlessly, and the test requires that with TCA
off the root be solved through a stall and the closure. Job
**36607** ran it with each component: reference, mobility
(`--iniz mobilita` and `--lab-mobilita entrambi`), `quiete` evaluation:
2 stalls, PASS; **`--epsilon 1/4` alone**: solved in 12 expansions without a
stall, so the test fails (the same with mobility + ε and with the
complete recommendation). It is not a wrong result (correct PERDE outcome,
certificate accepted): with ε the premise of the case (the infinite cycle) is no longer
there. The test was not touched. Proposal for the coordinator: fix
`--epsilon 0/1` in the command line of case C5 (which speaks of ε = 0), or
accept this case as expected in the runs with ε. The guard with
closure remains tested by case C5 in the default run.

Job **36608**: the `lab1_*` suite with the evaluation **without** ε
(`--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b
4`): grafi_obbligatori (including C5), grafi_corpus, grafi_casuali,
differenziale, robustezza, reali: **all PASS**; ablation: solved 236 (m = 1)
and 237 (m = 2), PERDE k = 5 18/18/19/18, only PERDE k = 5 layers fail
(admitted); `check_ctest.py` accepts. So the evaluation without ε passes
the entire suite; ε, already a parameter of the specification, is the only component that
clashes with case C5.

## 8. Open problems and next steps

- **Openings.** No device solves a 20–24 piece position within
  10^8 expansions, so there the devices are compared only through indirect
  quantities. Pilot budgets (10^9–10^10) and the manager, which splits
  the openings into smaller jobs, are needed.
- **Learning the estimates.** Solved jobs produce certificates with the work
  per child (`figli.txt`): they are data for tuning a and b, or a small function
  of the pieces (men, kings, advancement, distance from the database), on the observed
  costs, with the censoring of the IGNOTO declared. It is the natural step after
  a hand-made evaluation that is already worth ×3.
- **Kingsrow book as a guide.** To choose which side to try first and
  which move of X to attempt first (DESIGN phase 5, "book as an untrusted
  suggestion"): in the openings the order of the children matters more than the estimates.
- **TCA.** The limit K is a measured patch; a cleaner version would be
  to raise the thresholds only when an old child is on the path of a real
  cycle (SNDA/[K10]) or to use the discovery depth in a less crude way.
- **ε with the 2–10 database and larger tables**: to be measured in the pilot.
- **Noise.** A single run per variant (deterministic counters); the
  times have the noise of 28 processes and, in job 36603, of another job
  on the node.
