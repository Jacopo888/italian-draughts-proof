> English translation of docs/ALTERNATIVE_DI_X.md as of commit c3577c1. The Italian original is the authoritative text.

# The alternatives of X

18 November 2026. Branch `sol/alternative`, base `8f0f39d`.

**Outcome.** The two policies (`--alternative-x priorita` and `fronte`, CONFIG 9) stay
in the code but **off**: on the scale they give the same list of jobs as the reference,
the expansions stay within −1% and +5%, on SAB_21_22_117 and AW_23_24_35 same certificate
with 0.7–4.3% more expansions (job 37073, section «Resumption»). With the options
off the manager is identical to `8f0f39d` in CONFIG, job lists and certificates. The
elastic cap and the core reserve are in `docs/RISERVA_DI_CORE.md`. Even with
Kingsrow's scores (`--alternative-x kingsrow`) and at logical width 7 the effect is a few
points and does not beat today's manager. The chosen way is the parallel worker (final
section).

## Signal available during the search

I crossed the 574 rows of `da_sola/mosse.tsv` with stage A of the
ledger of job 37065 (cpu04, initial load 0.05, counts only).
I took only the jobs
still IGNOTO ("unknown") at 100 M. The result at 1 G serves only as a label.
The table counts the nodes in which at least one of these moves closes within
1 G. For the main measurement I excluded the nodes already closed at 100 M.
A rule wins if its first move is one of those that close.

| Set | Nodes still open with a closure within 1 G | pn | Kingsrow 1 s | pn/dn | Priority | Priority + Kingsrow |
|---|---:|---:|---:|---:|---:|---:|
| Scale | 1 | 1 | 0 | 0 | 1 | 1 |
| Hard | 2 | 0 | 2 | 0 | 0 | 0 |
| Pilots | 10 | 6 | 5 | 9 | 7 | 6 |

The comparison uses `(fen, goal)` to join the ledger to the TSV
`(mossa, x)`. It groups by `(insieme, corsa, nodo)`. From the remaining
groups it sorts only the IGNOTO moves. It labels with
`esito_da_sola == chiude`. For the correction it recomputes the gap from the
maximum score in the remaining group.

In the pilots still open, pn/dn puts a move that will close ahead of
one that will not close in 78% of pairs (18 against 158, half a point
for ties). With pn it is 67%. Including the open moves of the nodes already
closed, pn/dn gives 14/16 against 9/16 for Kingsrow in the pilots. This second
population is larger and less representative of a decision still
to be taken. In the hard ones the two remaining cases favour Kingsrow. The search
signal arrives after 100 M per move and can be weak precisely on the
targets of interest. The 286 censorings at 1 G remain censorings.
In the 19 nodes without standalone closures there is no winner to classify.
In the manager the estimates arrive at different budgets and can come from
subtrees already divided.

## Policy under test

`crea --alternative-x priorita` changes the descent to the nodes of X that are still
provable. It sorts by pn multiplied by the square root of pn/dn, with the
factor bounded between ¼ and 4. Integer arithmetic is used. One turn in every
four decided jobs uses the original order. The descent can always
move to the other moves if the preferred leaves are occupied. The opponent's
nodes keep their own order.

`crea --alternative-x fronte` also does an early division. It requires
a favoured move with pn ≤ dn, at least two new replies and a first
inherited budget of at least a quarter of the cap and above the base budget.
All replies are inserted with the normal NODO step. The workers
can split them before spending the initial budget on a single core.
The move must still have no jobs of its own. The other moves remain
available. The possible cost is losing the sharing between the replies
that a single worker would have exploited. In the comparisons already available,
the proof's moves that close on their own have a median of 129 M against
729 M in the manager on the hard ones. In the pilots the medians are 101 and 172 M.
These are subsets selected by the 1 G cap. These differences do not
isolate the cost of the division. The A–X comparison serves to measure it
together with the advantage of parallelism.

`--oracolo-x FILE` is optional. It adds a penalty from 1× to 2×
proportional to the gap from the best. It applies if all the useful
moves of that node have a score. The manager copies the file and records
its digest in CONFIG 9. It also exports the copy. The decisions use
the consumed reports, the graph, the number of decided jobs and the frozen
file. The number of physical slots, load and time of day stay out. The moves
and certificates enter the graph with the same checks as before.

## Why the cap on expansions does not give the cap on wall time

On the SL reference of L20_4_B (36983, cpu02), 1.311 G of the 1.435 G
physical expansions are alternatives of X. Yet the longest chain
included in the proof sums 68.5 CPU seconds for 35.3 M expansions,
out of 130.7 seconds of wall time. The estimate sums `user + sys` from the
`fine` events of the trace for the segments `prova_finale` and
`ignoto_prova_superato` of the same node. With that same chain and
the same CPU cost, even removing all the alternatives more than
half of the observed wall time remains. Parallelizing its replies can change
the chain and that cost. On AW_23_24_35 the same estimate gives 328 s out of
5149 s. There, 15.3 G expansions before the divisions also remain.

I also counted the opportunities for cold division in the SL ledgers.
I cross `decisione` (first attempt under an X node with several moves)
with the last `figli.txt` of the parent already consumed. With at least a
quarter of the maximum budget and pn ≤ dn there are 38 moves in AW and 11 in
AB, before the filters on priority and number of new replies. Of
these moves, 2 in AW and 0 in AB belong to the proofs found by
SL. On L20 there are no candidates. Cold division is therefore an
attempt at reaching a different proof, especially in AB.

Two open moves can have the same signal and very different closure
costs. Every slot moved can delay the one that would have
closed first. The policy does not promise equal time for
every position. The tests at 28 cores must also measure the regressions
and the free slots. The structural limit is the number of independent jobs
available. The other limit is the deterministic order of consumption.

## Previous attempts

| Job | Node | Variant | L20_4_B, seconds / exp. M / free slots |
|---|---|---|---|
| 36993 | cpu02, no other job, load at the start of the runs 1.3–12 | SL | 130 / 1417 / 29% |
| 36993 | cpu02 | U | open at 720 / 2855 / 79% |
| 36993 | cpu02 | SLU | 393 / 2653 / 62% |
| 37014 | cpu02, initial load 3.12, a single run | SLR | open at 720 / 8528 / 21% |
| 37014 | cpu02 | SCR | open at 720 / 8485 / 21% |

U and SLU left cores idle. SLR on L20 discarded 7.94 G
run-ahead expansions. The new variant divides only before launching
the first job of the move. The Kingsrow order alone gave 12–19
points of advantage in the offline estimates. The group within half a man
saved 4–14% of the expansions in the model of §8.9.

## Ledger of the measurements

**37073, gestore7b, cpu03, 28 cores, 190 GB**, shared node (load 6–33): counts
only. Measures B, A (`priorita`) and X (`fronte`); on L20 also O, with the 10 scores
already available. Results in the section «Resumption». The wall-time job was not
submitted: the counts do not justify it.

| Target | SL reference | Seconds | Physical exp. M | Verification | A / X |
|---|---|---:|---:|---|---|
| L20_4_B | 36993 | 130 | 1417 | VALIDO ("valid") | pending |
| P14_0W | 36993 | 444 | 4425 | VALIDO | pending |
| P16_0W | 36993 | 179 | 987 | VALIDO | pending |
| P16_1B | 36993 | 128 | 619 | VALIDO | pending |
| P18_4W | 36993 | 160 | 1132 | VALIDO | pending |
| P18_0W | 36993 | 83 | 910 | VALIDO | pending |
| SAB_21_22_117 | 37061, cpu05, initial load 0.18 | 1280 | 8900 | VALIDO | pending |
| AW_23_24_35 | 36983, cpu02, initial load 0.70 | 5149 | 69957 | VALIDO | pending |
| AB_21_22_10 | 37016, cpu04, initial load 0.11, counts only | 6978 | 90931 | VALIDO | pending |
| SAW_23_24_017 | 37016, open at the limit, counts only | 12003 | 171492 | — | pending |

## Configuration and reproduction

For the pilot CATENA_UNICA §5 remains recommended, with
`crea --consumo stima --linea dividi`. The base of this branch accepts
`decisione` and `stima`. `condivisa` appears in the copy `dama-blocco`.
Leave `--alternative-x parallele` until the alternating runs
measure an advantage and regressions within the dispersion.

The new job uses the private lists `blocco.txt` (four targets
above) and `l20.txt`. They are in `manager/bench/_privati/`, outside git.
The physical counter includes the stopped jobs. The verifier checks
the closure in a second folder. The runs stop after 25 minutes
without a new `radice` line, or at the target's limit.

```sh
scripts/cluster/sol_ritira.sh gestore7b 37073
```

To repeat the counts once 37073 has ended, choose a
node with the complete database and launch this command from Git Bash.

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7b 28 1440 190 \
    manager/bench/cluster/gestore7_conti.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

If the counts justify the wall-time test, use the command
below from Git Bash, with an empty node. The load of each run is in
`job.log` and in the samples. A time obtained on a shared node
remains indicative.

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 1290 190 \
    manager/bench/cluster/gestore7_parete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

To prepare the oracle, `oracolo_x.py posizioni CORSA...` reads the
divisions of a previous run. It produces the FENs after X's moves.
`oracolo_x.py importa-tsv mosse.tsv CACHE --posizioni ELENCO` uses
the existing scores. For new FENs, use `kingsrow_guida.py
--eseguo-kingsrow posizioni --posizioni ELENCO --uscita CACHE` with the
host options and the validated conventions of KINGSROW_SUL_CLUSTER.
The guide keeps the first exact score at 1 s per FEN and
settings. New FENs found during search use the rule without
oracle until a new file is prepared for a new folder.

## Local tests

Built the three binaries in `~/dama-build/sol-alt-*`. Six targeted tests
green. They cover CONFIG 9, partial cache, copy and export, rejection
of an altered cache, cold division, resumption after SIGKILL and
resumption of the oracle batch after a truncated line with a fake engine.
Resumption with service and three processes gave the same jobs and
certificate as a run with one process. The verifier accepted
the certificate. The policy changed the list of jobs compared to
the reference on the same graph.

Reduced test `test_blocco.py` green with `DAMA_GESTORE_SCALA=0.1`.
With the new options off, the local comparison with `git archive
8f0f39d manager` gave identical CONFIG, jobs and certificates on
a real position without database, both with CONFIG 1 and with CONFIG 8.
Repeated at hand-over on the final code (with the cap): CONFIG 1
(waves, 1019 jobs), CONFIG 4 with light report, service and run-ahead,
CONFIG 8 with 2 processes and CONFIG 8 with service at 3 processes. CONFIG byte for
byte, list of jobs and content of all certificates identical to `8f0f39d`.

## Resumption. Measuring the cost per closure

Job 37073 runs on cpu03, initial load 18.39. The runs can
be compared by counts. The times are indicative. Scale and
SAB_21_22_117 are complete, all `VALIDO`. The SAB row gives 156
jobs and 9862 M expansions with B, 157 and 10 272 M with A, 157 and
10 288 M with X. On the scale A and X stay between about −1% and +5%
expansions. On L20 the Kingsrow file brings it from 1417 M to 1428 M.
P14 leaves 40% of the slots free and discards 3040 M run-ahead
expansions. The advantage of the two variants remains indistinguishable on
these targets. On AW_23_24_35, B and A close with the same
certificate. B does 1183 jobs and 69.917 G, A 1194 and 70.404 G
(+0.7%). The indicative times are 5715 and 5833 s, with load at
the start of the run 6.69 and 12.58. X closes too, `VALIDO`, but with a
different certificate (34 certificates against 27): 1320 jobs and 70.082 G
(+0.2%), discarded run-ahead 20.5 G against 17.8 G, 5958 s (load 25.4
at the start). `allarga_mossa` triggers 5 times on AW. I keep the
reference policy and move on to the elastic cap.

On the scale the lists B, A and X are identical, target by target.
In total they do 9470, 9498 and 9522 M expansions. On SAB the lists
diverge from job 19 and the root has the same certificate.
`allarga_mossa` does not appear in these seven X runs. Kingsrow changes
the order on L20 from job 10 and gives the same certificate.

The unit for the campaign is the CPU second per closed root. I also measure
the physical expansions, the free slots and the time of the individual
targets. Job 37070 measured on the fast targets 64%
fewer core-seconds with 7 workers, against 1.45 times
the wall time. The certificates are identical between 7, 14 and 28 workers.

## Kingsrow on the hard exits (declared before launch)

User's request: the oracle was turned on only once, on L20_4_B (1417 → 1428 M,
no gain). On the hard exits it was never tried, and it is there that the offline analysis
gave a signal (on the hard ones: the move chosen during the run closes 0 times out of 2, Kingsrow 2 out of 2;
tiny sample).

**Weight of the oracle.** In `priorita` the score enters as a multiplicative penalty between 1×
and 2× (gap from the best, at most 100 points, i.e. one man) on a key
`pn · fattore`, in which the factor goes from ¼ to 4 and pn varies by orders of magnitude between
moves. The score changes the order only between moves with pn already close. A null outcome with
this weight would say little about Kingsrow. I therefore add a variant in which it really weighs:
`crea --alternative-x kingsrow --oracolo-x FILE` (off by default, requires the file,
integer arithmetic). The moves are split into bands by distance from the best score, in
steps of half a man (50 points). A better band always comes first, and within a band
the `priorita` key decides. The one-turn-in-four with the original order remains. Without
scores for all the siblings of a node, the order is that of `priorita`.

**Variants**, on the same targets and at two logical widths: B (today's manager,
recommended configuration with `--consumo stima --linea dividi`), A (`priorita`), O
(`priorita` with oracle), K (`kingsrow` with oracle).

**What «7» means.** In the `pn` manager the only logical width is the window (jobs
decided and not yet consumed); `processi` of CONFIG is only the default number of
workers.
- *7 physical*: CONFIG with P = 28 and window 168, `esegui --processi 7`. By construction
  decided jobs and certificates are those at 28; run-ahead and time change. I check it once
  (SAB_21_22_117 B, list of decisions against 37073) and no further.
- *7 logical*: `crea --processi 7 --finestra 42` (42 = 6 × 7, as 168 = 6 × 28) with 7
  workers. The manager works on fewer moves of X together: here the order really matters. Four
  runs of 7 workers share a 28-core job (`--memoria-gb 38` each).

**Targets** (hard exits of the pilot): at width 28 SAB_21_22_117 (~21 min),
AW_23_24_35 (~95 min), AB_21_22_10 (same position as GAB_21_22_10, ~116 min),
SAB_21_22_061 (~78 min). At width 7 the two shortest, SAB_21_22_117 and SAB_21_22_061: AW and
AB would require 8–9 hours per run. References already done, not repeated (decisions
identical with options off): B and A of SAB_21_22_117 and AW_23_24_35, B of AB_21_22_10
(job 37073). Those open at 200 minutes stay out.

**Same cap for all variants, in assigned core-seconds**: a run at 28
workers has L minutes (SAB_21_22_117 35, SAB_21_22_061 100, AW 125, AB 140), one at 7 has
4 L. Same stopping rule for all: 30 minutes without a new `radice` line.

**Scores.** Kingsrow under Wine on the cluster, 1 s per position, `max_dbpieces 8`, with the
conventions validated in the same job (`valida`). The positions are the children of the X nodes
divided in the B and A (and X) runs already done at the same width: 193 from 37073 for
SAB_21_22_117 and AW_23_24_35, then those of AB_21_22_10 B, of SAB_21_22_061 B and A, and at
width 7 those of its B and A runs. The engine's ledger acts as cache. The positions
that appear only with the policy on have no score: there the siblings stay
in the order of `priorita`. I count them at the end of the run (`oracolo_x.py posizioni` on the O and K runs
minus the file used).

**Measurements**, in this order: occupied core-seconds (`occupati_s` of `programmazione`,
i.e. CPU received) and physical expansions per closed exit, then wall time (indicative, node
possibly shared), then share of free slots; closed and open within the cap; verdict of the
certificate. Every comparison is on the same exit and at the same width; between the two
widths I compare B with B (how much the narrow logic costs) and the difference O, K − A.

**Reading rule.** Between runs that change only the order of the moves, the difference per
target already seen is up to 4–5% (SAB_21_22_117 A +4.2%, X +4.3%; AW +0.2–0.7%; L20 O
+0.8%). Therefore:
- a difference counts as **real** if it is at least 10% in core-seconds per closed exit,
  in the same direction on all targets of the width (4 out of 4 at 28, 2 out of 2 at 7), with no
  fewer closed exits;
- under 5%, or with discordant signs, **no effect**;
- in between, **undecided**.

This sample sees a 10–15% only if the effect is consistent across targets. A 10–15%
concentrated on a single exit, or a 5%, cannot be distinguished from the noise of the order; at
width 7, with two targets, the sample is even weaker. I report each target
separately, because at 28 the total is made by AW and AB.

**Launched** on 18 November: 37096 (width 7, `gestore7`, cpu02, no other job
at submission) and 37099 (width 28, `gestore7b`, cpu03, empty at submission). `valida` in 37096:
mapping `t4n` and sign `nero`, as on the PC. Reference AB_21_22_10 B of 37073: 6878 s,
1945 jobs, `VALIDO`; A and X of AB and all of SAW_23_24_017 of 37073 were not run
(job stopped after B).

**Change of plan (user's decision).** 37099, width 28, was stopped by the
coordinator a few minutes after the start: it will be redone on the solver with parallel search inside
the job, where it will be shorter and more meaningful. 37096 remains, width 7, which does not
depend on the new solver. The comparison with width 28 is made on the references of
37073: B and A of SAB_21_22_117. SAB_21_22_061 at width 28 has no references. The 426
positions with a score from 37099 (engine ledger, list and file `oracolo.426.txt`)
are in `manager/bench/_privati/gestore7_kr_cache/`, outside git. `gestore7_kr_comune.sh`
copies them into the job's folder: a relaunch asks the engine only for the new positions.

Analysis at the end of the job:

```sh
python3 manager/bench/gestore7_kr_tabella.py --larghezza 7 _cluster/gestore7/37096     --larghezza 28 _cluster/gestore7b/37073 --oracolo _cluster/gestore7/37096/kingsrow/oracolo.txt
```

**Launch and repetition.** Two jobs, labels `gestore7b` (width 28) and `gestore7`
(width 7). Private lists in `manager/bench/_privati/`: `gestore7_duri.txt`
(SAB_21_22_061) and `gestore7_kr_posizioni.txt` (positions from 37073). To repeat on the
manager with shared memory it is enough to relaunch the same commands. If the B and A references
of 37073 no longer hold for that manager, they must be redone at the same width (variable
`PRIMA` in `gestore7_kr_comune.sh`).

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7b 28 1500 190     manager/bench/cluster/gestore7_kr28.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 1200 190     manager/bench/cluster/gestore7_kr7.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

## Outcome of the Kingsrow measurement (partial) and closure

The coordinator stopped 37096 (logical width 7, cpu02) by the user's decision.
A new parallel worker, with more cores inside the same job and a shared table
(`docs/INDAGINE_PAVIMENTO_PARALLELA.md`, worktree `dama-indagine`), closes SAB_21_22_117
as a single job in 516 s at 7 cores: about 3 600 core-seconds and 0.85 G expansions. To
matter, the Kingsrow order in the manager would have to give a factor of 4–7. The question about the
alternatives of X is superseded by that route.

Partials, retrieved into `_cluster/gestore7/37096/`. Scores: 341 positions, all with an
exact score. The O and K runs divided 20 X nodes on SAB_21_22_117 and 82 on
SAB_21_22_061, all with a score: no missing position. «Occupied core-s» is the CPU
received (occupied slots per second); «assigned» is workers × wall time.

| Width | Target | Variant | Outcome | Occupied core-s | Assigned core-s | Expansions G | Minutes | Free slots |
|---|---|---|---|---:|---:|---:|---:|---:|
| 28 (37073) | SAB_21_22_117 | B | `VALIDO` | 15 041 | 35 472 | 9.86 | 21.1 | 58% |
| 28 (37073) | SAB_21_22_117 | A | `VALIDO` | 15 730 | 36 163 | 10.27 | 21.5 | 56% |
| 7 (37096) | SAB_21_22_117 | B | `VALIDO` | 16 644 | 25 104 | 11.57 | 59.8 | 34% |
| 7 (37096) | SAB_21_22_117 | A | `VALIDO` | 17 899 | 26 941 | 12.47 | 64.1 | 34% |
| 7 (37096) | SAB_21_22_117 | O | `VALIDO` | 16 523 | 24 970 | 11.20 | 59.5 | 34% |
| 7 (37096) | SAB_21_22_117 | K | `VALIDO` | 16 468 | 24 894 | 11.19 | 59.3 | 34% |
| 7 (37096) | SAB_21_22_061 | B | `VALIDO` | 47 108 | 66 408 | 32.82 | 158.1 | 29% |
| 7 (37096) | SAB_21_22_061 | A | stopped at 67 min | 19 896 | 28 285 | 13.61 | 67.3 | 30% |
| 7 (37096) | SAB_21_22_061 | O | stopped at 72 min | 21 247 | 30 178 | 14.10 | 71.9 | 30% |
| 7 (37096) | SAB_21_22_061 | K | did not run to the end, no summary | | | | | |

A and O on SAB_21_22_061 were not stopped by the stop of the job. They were stopped by the
measurement rule: 30 minutes without a new `radice` line. At 7 workers that pause can happen
even in a run that closes (B closed in 158 minutes). For a repetition the rule is
off below 28 workers and only the cap in core-seconds remains (`gestore7_kr_comune.sh`).

**What the partials say.** There is only one complete target, so the declared rule
(same sign on all targets) cannot give a «real» effect.
- **The narrow logic costs CPU but fewer assigned cores.** B at width 7 against 28 on
  SAB_21_22_117: +11% occupied core-seconds and +17% expansions, but −29% assigned
  core-seconds (34% free slots against 58%), with 2.8 times the wall time.
- **`priorita` without oracle does not help even at width 7.** Compared to B it costs +7.5%
  core-seconds and +7.8% expansions, as at 28 (+4.6% and +4.2%).
- **Kingsrow cancels that cost but does not go beyond B.** O and K stand at −0.7% and −1.1%
  core-seconds and at −3.2% and −3.3% expansions compared to B: according to the rule, no
  effect. Compared to A they save 8% of core-seconds and 10% of expansions, but A is
  worse than B.
- **Not measured to the end:** the variant with Kingsrow on a second target, and
  any long exit at width 7.

**Conclusion.** On this target the order of X's moves, even guided by Kingsrow and
even at width 7, is worth a few percentage points. The parallel worker is worth a factor of
4–7. The X policies (`priorita`, `fronte`, `kingsrow`) stay in the code, off by
default; in the campaign no configuration change. The core reserve stays off
(`docs/RISERVA_DI_CORE.md`).

**To repeat** (for example on the manager with the parallel worker): the same two jobs
of the previous section, with the private score cache already prepared. If the
manager changes, the B and A references of 37073 must also be redone at the same width (variable
`PRIMA`).

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 1200 190     manager/bench/cluster/gestore7_kr7.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
python3 manager/bench/gestore7_kr_tabella.py --larghezza 7 _cluster/gestore7/<id>     --larghezza 28 _cluster/gestore7b/37073 --oracolo _cluster/gestore7/<id>/kingsrow/oracolo.txt
```

## Elastic cap and core reserve

Moved to `docs/RISERVA_DI_CORE.md` (design, review, measurements 37081 and 37084,
alignment with the campaign).
