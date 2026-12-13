# The last open Black exit: where the cores go (read-only diagnosis of the attempts' traces, 21 November)

Exit `B:W17,19,22,24,25,26,27,28,30,31:B1,3,4,5,7,8,10,12,13,15` (Black = X to move, goal B, mode `indizi`), state
`campagnaB/B` on cpu05. Nothing was re-run: every number below comes from the files the attempts left
(`parallelo/<id>/u/{parallel.tsv.zst,statistiche.txt,figli.txt}`, `ambiente.txt`, `lanci.log`, `aperte.tsv`), streamed
on the login node. Tools: `tools/diagnosi/digest.py` (one pass over a trace, a small JSON), `tools/diagnosi/run_all.sh`
(the digests, one at a time, niced), `tools/diagnosi/riassunto.py` (the tables). Digests and logs in
`/work/<user>/dama/sol/_diagnosi/`. Root moves are named by Kingsrow's 1 s rank (`<id>.lista`): KR1 13–18,
KR2 12–16, KR3 7–11, KR4 15–20, KR5 5–9, KR6 10–14, KR7 3–6.

## 1. What the trace rows mean (read from `solver/src/parallel.cpp` `write_samples`, `search.cpp`)

- `sample task pos t cpu`: one expansion of a position whose hash is 0 mod `sample_period` (256): **every** expansion of
  such a position is sampled, so samples ×256 estimate expansions (checked: 29.33 G against 29.31 G in attempt 7) and
  a position seen twice in the trace was expanded twice. `t` = CLOCK_MONOTONIC start (ns); `cpu` = thread CPU of the
  expansion with the child search paused, **but** it keeps running while the thread is parked in `await_owner` and runs
  relief tasks (sums exceed the threads' CPU by ~10 %): not used as a cost share. No depth, no pn/dn in a sample.
- `task id (parent child)*`: the task's X choice edges. A split line's seed holds `(root, line child)` as first edge
  and its descendants inherit it; tasks under the leader hold `(root, leader's move)` later in the list (or first, when
  the leader donated at the root child: indistinguishable from a line by format; the classes below rely on the leader
  never entering a line's move while the line lives, and on figli.txt showing the leader did not enter the dead lines'
  moves afterwards — inference).
- `worker idx exp donations completed max_generation max_depth collisions cpu_ns` (physical threads first; then one row
  per relief context, appended by `finish()`; a physical row's cpu_ns has its relief CPU subtracted; the leader's is
  its whole thread CPU minus relief); `wait claim_sleep_ns no_inbox_ns abandoned`; `table_lock`/`scheduler_lock
  calls sampled blocked wait_ns` (one call in 1024 timed: total wait ≈ wait_ns × calls/sampled; with the bucket gate on,
  bucket waits are not in this meter — they spin and yield, so they show as CPU).
- `line k child started ended end`: started/ended in **tickets** (≈ expansions), not seconds. `cancelled id`: a task
  ended by `ChoiceChanged` (an X choice above it changed). `team_ns`: team wall.
- Not in these traces: the root's pn/dn over time (only with `DAMA_GARA_TRACCIA`, not set by the campaign), table
  occupancy over time, which task owns a claim, the per-task end kind (`ends_`).

## 2. The attempts (statistiche.txt, aperte.tsv, lanci.log)

| att | mode (lines) | G exp | M/s | re-exp (solver) | max depth | repetitions per G exp | inserts/exp | open repl./insert | archive NP G / PE M | CPU user / (wall×cores) | peak GB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 13 cores, plain | 4.06 | 4.52 | 37.2 % | 5356 | 3.0 M | 2.31 | 0.76 | 0.38 / 22 | 96.5 % | 88 |
| 2 | K2 root only | 7.76 | 8.64 | 36.0 % | 4646 | 3.6 M | 2.41 | 0.82 | 0.63 / 39 | 94.6 % | 104 |
| 3 | K2 root only | 7.73 | 8.60 | 36.5 % | 3478 | 3.2 M | 2.36 | 0.82 | 0.69 / 39 | 94.6 % | 103 |
| 4 | K2 root only | 7.61 | 8.47 | 36.4 % | 4044 | 3.4 M | 2.42 | 0.83 | 0.62 / 37 | 93.8 % | 105 |
| 5 | K2 depth 2, 30 min | 15.17 | 8.43 | 36.5 % | 5863 | 3.7 M | 2.42 | 0.86 | 1.06 / 70 | 95.5 % | 118 |
| 6 | K2 depth 2, 30 min | 15.14 | 8.41 | 36.1 % | 3474 | 3.6 M | 2.39 | 0.86 | 1.14 / 73 | 94.4 % | 125 |
| 7 | K2 depth 2 skip 1, 60 min | 29.31 | 8.14 | 35.6 % | 5657 | 4.1 M | 2.45 | 0.88 | 1.90 / 124 | 94.8 % | 147 |
| 8 | as 7 | 29.43 | 8.18 | 35.5 % | 3765 | 4.1 M | 2.49 | 0.88 | 1.63 / 110 | 95.1 % | 148 |
| C1 | control 7361e26e…-t5, closed 1467 s | 12.58 | 8.88 | 38.3 % | 4672 | **1.0 M** | 2.11 | 0.83 | 1.07 / 189 | 91.9 % | 125 |
| C2 | control 516bdb64…-t5, closed 1350 s | 11.58 | 8.93 | 38.3 % | 3902 | **0.5 M** | 2.23 | 0.85 | 1.39 / 92 | 93.7 % | 123 |

C1 (`B:W16,21,…:B1,2,…,13`) and C2 (`B:W18,20,…:B1,…,11,16`) are the two exits that closed in the same 30-minute
depth-2 mode, traces still on cpu05; both NON_PERDE with verified certificates. Every table was full at the end
(occupancy = capacity 1.288 G entries) in the failing attempts **and** in the controls.

## 3. Do the cores stall? No (measured)

Thread time = team wall × threads; from the worker/wait/lock rows (§1):

| att | CPU in tasks (incl. relief) | claim sleep | empty inbox | table-lock wait (est.) | sched.-lock wait | rest (off-CPU, unexplained) | relief share of expansions | median rate (30 s bins) |
|---|---|---|---|---|---|---|---|---|
| 1 | 97.0 % | 0.00 % | 0.01 % | 1.8 % | 0.01 % | 3.0 % | 34 % | 4.48 M/s |
| 2 | 95.2 % | 0.01 % | 0.04 % | 5.6 % | 0.05 % | 4.8 % | 45 % | 8.82 |
| 3 | 95.4 % | 0.00 % | 0.02 % | 3.8 % | 0.05 % | 4.6 % | 42 % | 8.82 |
| 4 | 94.3 % | 0.28 % | 0.58 % | 4.3 % | 0.12 % | 4.9 % | 47 % | 8.75 |
| 5 | 96.1 % | 0.00 % | 0.01 % | 2.4 % | 0.04 % | 3.9 % | 54 % | 8.51 |
| 6 | 95.0 % | 0.01 % | 0.01 % | 4.3 % | 0.05 % | 5.0 % | 48 % | 8.73 |
| 7 | 95.8 % | 0.00 % | 0.01 % | 3.6 % | 0.03 % | 4.2 % | 50 % | 8.30 |
| 8 | 95.9 % | 0.00 % | 0.00 % | 3.5 % | 0.02 % | 4.1 % | 43 % | 8.34 |
| C1 | 92.7 % | 0.91 % | 0.44 % | 5.2 % | 1.9 % | 5.9 % | 50 % | 9.37 |
| C2 | 93.8 % | 0.09 % | 0.08 % | 5.5 % | 0.20 % | 6.1 % | 49 % | 9.42 |

(The lock waits are inside the "rest" column, not added to it: a blocked mutex sleeps.) The failing attempts keep
their cores busier than the controls. The rate is flat over the hour of attempt 7 (8.6 M/s in the first 200 s, 8.0–8.3
in the last 600 s, −5 % to −8 %; C2 goes 8.8 → 9.4); a few single 30-s bins drop to 1.3–6 M/s in every attempt
and in the controls (attempt 7: at 1230, 1800, 2670 s; cause not in the trace). About half of all expansions are done
in **relief contexts** (a thread whose own task is parked on a claim runs another task) — the same half in the
controls. The leader's own expansions stop early in most attempts (it stays parked and runs relief tasks): last own
sample at 266 s of 1798 (attempt 5), 1487/1798 (6), 1818/3598 (7), 504/3598 (8), 570/898 (2); the controls 1217/1415 and 836/1295.
Not abnormal by the controls.

## 4. Where the work goes: one root move, and dead lines (measured)

**Every root move but KR1 is refuted early, in every attempt** (line rows; tickets ≈ expansions):

| att | KR2 12–16 | KR3 7–11 | KR4 | KR5 5–9 | KR6 | KR7 | level-2 lines |
|---|---|---|---|---|---|---|---|
| 2 | line, refuted at 0.20 G | line, 0.20–1.19 G | refuted at once | 1.21–1.71 G | at once | at once | – |
| 3 | 0.17 G | 0.17–1.02 | at once | 1.05–1.55 | at once | at once | – |
| 4 | 0.22 G | 0.22–1.10 | at once | 1.13–1.66 | at once | at once | – |
| 5 | 0.18 G | 0.18–1.16 | at once | 1.19–1.65 | at once | at once | under KR1 (KR's 2nd move at KR1's node) refuted at 1.36 G; under KR2 at once |
| 6 | 0.20 G | 0.20–1.07 | at once | 1.10–2.29 | at once | at once | under KR1 refuted at 1.49 G; under KR2 at once |
| 7 | leader's move: left within ~30 s (leader's tasks move to KR1) | line, 0–0.79 G | at once | 0.79–1.03 | at once | leader, early | under KR2 at once; under KR3 at 0.035 G |
| 8 | as 7 | 0–0.85 G | at once | 0.85–1.11 | at once | leader, early | under KR2 at once; under KR3 at 0.032 G |

("Refuted" = the line's seed ended with a non-proof outcome (`EndDisproved`: certain or hint); figli.txt cannot confirm
it at the end: the refuted moves show no table entry, only their initial numbers 453/93, 41/41, …) Attempt 1 (no
Kingsrow, free leader) moves between KR3, KR5, KR2 and KR1 for its first ~5 minutes, then stays on KR1 (all of
its expansions from 330 s to 420 s, 95 % at 510–540 s). So after ≤ 2.3 G tickets
(≤ ~4.5 minutes) **only KR1 13–18 is open**, and it never closes. Kingsrow's 1 s scores agree: 13–18 is White +4
(level), the other six White +80 to +404 (`<id>.radice.tsv`).

Expansions by class of task (samples ×256; `lead:k` = under the leader on KRk; `line…` = a split line's tasks):

| att | KR1 (leader) | dead root lines (after the line ended refuted) | other line / level-2 work | cancelled tasks (all classes) |
|---|---|---|---|---|
| 1 | 76.4 % (3.10 G) | – | KR3/KR5/KR2 under the leader 21 % | 21.0 % |
| 2 | 67.8 % (5.25 G) | 20.9 % | 11 % | 14.9 % |
| 3 | 85.7 % (6.63 G) | 3.1 % | 11 % | 15.9 % |
| 4 | 55.7 % (4.25 G) | 33.1 % | 11 % | 17.3 % |
| 5 | 55.6 % (8.44 G) | 37.6 % | 7 % | 16.6 % |
| 6 | 68.2 % (10.34 G) | 19.6 % | 12 % | 16.7 % |
| 7 | 71.7 % (21.03 G) | 24.7 % | 4 % | 17.1 % |
| 8 | 72.6 % (21.37 G) | 24.2 % | 3 % | 15.9 % |
| C1 | lines proved/live till the end | 0 % | – | 5.7 % |
| C2 | lines proved/live till the end | 0 % | – | 3.7 % |

**Dead lines.** When a root line's seed ends refuted, `task_done` marks the line not live and returns its move to the
leader's mask, but does not set the line's cancel token (only a "bad" line is cancelled, `split_review`). Its other
tasks keep running with their own windows, and since `donate()` still counts them against the dead line's quota
(`line_cap` uses `lines_[k].quota` whether live or not), they keep receiving helpers: in attempt 7 the KR3 line
(refuted at 0.79 G, ~90 s) holds 17–34 % of all expansions for the whole hour (still 5 % in the last 30 s), and its
biggest task runs from 87 s to 3617 s (1.1 % of all expansions); attempt 8 repeats it (KR3 line refuted at 0.85 G,
24 % of the hour's expansions after that, its biggest task from 71 s to 3623 s with 2.3 %); in attempt 5 the same move takes 40 % (6.1 G) after
its refutation at ~130 s, new tasks being born in the dead line 20+ minutes later. That work is useful to KR1 only
through transpositions, which the trace cannot measure. The controls have no dead line (their lines prove or live to
the end). The amount varies from 3 % (attempt 3) to 38 % (attempt 5); attempt 3 put 86 % on KR1 and failed all the same.

**Cancelled tasks** (an X choice above them changed): 15–21 % of expansions in the failing attempts, 4–6 % in the
controls; that work stays in the table, not necessarily lost.

## 5. Is there a sink? KR1's subtree is a king endgame, and it re-expands more as time grows (measured)

Kingsrow's level-2 node under KR1 (`<id>.livello2-n2`) is `B:WK2,17,24,25,27,28,30,31:B1,3,4,5,7,8,12,K29`: after
13–18 and the expected reply **both sides have crowned at ply 2** (8 against 8, one king each). The samples show the
whole search sits there:

| att | kings per expanded position | positions with no king | mean pieces | ≤ 10 pieces | most common (White/Black kings) | re-expansion share, first → last tenth (subset) | expansions per distinct position (subset) |
|---|---|---|---|---|---|---|---|
| 1 | 2.05 | 3 % | 10.7 | 46 % | 1/1 50 % | 49 % → 45 % | 1.80 |
| 2 | 2.15 | 1 % | 10.7 | 47 % | 1/1 50 % | 50 % → 53 % | 2.03 |
| 3 | 2.14 | 1 % | 10.7 | 46 % | 1/1 51 % | 51 % → 51 % | 2.05 |
| 4 | 2.14 | 2 % | 10.7 | 47 % | 1/1 48 % | 53 % → 51 % | 2.03 |
| 5 | 2.19 | 1 % | 10.7 | 46 % | – (first digest version) | 54 % → 58 % | 2.42 |
| 6 | 2.17 | 1 % | 10.7 | 45 % | 1/1 51 % | 56 % → 60 % | 2.45 |
| 7 | 2.29 | 0 % | 10.7 | 46 % | 1/1 49 % | 59 % → 65 % (56 % in the first 200 s, 68 % at 1900 s) | 2.84 |
| 8 | 2.26 | 1 % | 10.7 | 45 % | 1/1 48 % | 59 % → 67 % (72 % at 1700 s) | 3.01 |
| C1 | 0.83 | 39 % | 11.0 | 43 % | 0/0 39 % (1/1 8 %) | 56 % → 51 % | 2.28 |
| C2 | 0.88 | 35 % | 11.3 | 38 % | 0/0 35 % (1/1 7 %) | 56 % → 50 % | 2.17 |

("Subset": positions with hash ≡ 0 mod 32 within the samples, counted exactly; a repeat is any later expansion of a
position already expanded in the same attempt, by any thread. The solver's own `riespansioni` (35.6–37.2 %, controls
38.3 %) counts only re-expansions whose table entry still said "expanded"; the gap to the trace's 50–68 % is
re-expansion of positions whose entry had been replaced, or concurrent expansion by two threads — the trace does not
separate the two.) In attempt 7, 36.5 % of expansions fall on positions expanded 5–16 times and 12.5 % on positions
expanded 17–64 times (attempt 8: 37.2 % and 14.9 %; controls: 29–31 % and 3–4 %); the most re-expanded
sampled positions (~100–160 times in the hour) are all king positions of 7–10 pieces (e.g. `B:WK5,17,23,24,25,28,30,31:B1,3,4,7,8,9,15,K29`, 163 times).
Repetitions met (`ripetizioni`, path repetitions closed as conditional proofs) run at 3.0–4.1 M per G expansions
against 0.5–1.0 M in the controls (3–8×), and rise with attempt length. `profondita_max` (3474–5863) is no different
from the controls (3902–4672).

So the sink is **KR1's subtree itself**: a level king endgame where Black must show that White cannot win. Within it
the work spreads over many repetition-heavy king positions rather than one task: the biggest single task holds
≤ 2.7 % of the expansions (attempt 5; 1.3 % in 7), and the leader's own task ≤ 2.5 %.

**The best root move's pn over time: not measurable** from these traces (no `DAMA_GARA_TRACCIA`). figli.txt gives KR1
pn 18 dn 383 at the end of attempts 2–8 alike; in 2–6 the leader entered KR1 once (`visite 1`) and never came back to
the root, so that is the entry's value from its first expansion, not progress. In attempt 7 the leader came back 22
times and the end value is again 18/383 (the entry was rewritten; with the table full, possibly re-created).

## 6. Did the modes change the picture? Not where it matters (measured)

Root-only (2–4), depth 2 (5–6), skip 1 (7–8) and the plain attempt 1 all end with KR2–KR7 refuted within ~2.3 G
tickets and KR1 open; the leader is on KR1 from ≤ 30 s (attempt 7: its listed KR2 is lost at once, the root opens and
the leader picks KR1 itself, as attempt 1 does). Depth 2 added a level-2 line under KR1 on Kingsrow's second move at
the KR1 node: refuted (1.36 G, 1.49 G). Skipping KR1 (7, 8) only delays KR1 by seconds and loses nothing else. The
modes change how much goes to dead lines (3–38 %), not what is left to prove. More time did not show progress in any
measured quantity: KR1 received 3.1 (13 cores), 4.3–6.6, 8.4–10.3 and 21.0–21.4 G in the 15-, 15-, 30- and 60-minute attempts;
the re-expansion share and the expansions per position grow with the attempt's length (2.03 → 2.42 → 2.84–3.01),
unlike the controls. Attempts 7 and 8, same mode, agree to within a few per cent on every quantity above.

## 7. Options the evidence supports (the owner decides)

1. **Cancel a root line's tasks when the line ends refuted** (set `l.cancel` in `task_done`, or let `line_cap` of a
   dead line be 0). On these attempts it would give KR1 the 3–38 % (median 24 %) now spent under refuted moves. It is
   a change of code, with the usual tests; whether that 20 % closes KR1 is not shown (attempt 3 had 86 % on KR1 for
   15 minutes; attempt 7 21 G on KR1 for an hour).
2. **All cores on KR1 from the start** (the root is decided by KR1 alone: every other move is refuted early in all
   eight attempts). The split's only product here is the early refutation of KR2–KR7; a forced single move (as `DAMA_GARA_RADICE`
   does for measurement) would give KR1 the whole team. Same caveat as 1.
3. **Table size.** The table is full in the controls too and the open replacements per insert are the same
   (0.83–0.88), so saturation alone does not separate failing from closing. What differs is the re-expansion of the
   same king positions, which a bigger table could reduce (docs/worklog/TABLE_SATURATION.md §12: 96 GiB closed 134 4/4,
   48 GiB 2/4). Peak RSS is 148 GB at 48 GiB of table after an hour (the size's declared peak in `taglia.txt` is 190 GB);
   whether 96 GiB of table fits with an hour's archive is not checked here.
4. **More time alone**: the evidence does not support it (no measured quantity improves with time; the redundancy
   grows); it does not exclude it either, because KR1's pn over time was not recorded.
5. **Measure before deciding**: a KR1-only run with `DAMA_GARA_TRACCIA` would give the pn/dn of KR1 and of the level-2
   node over time — the one missing quantity.
6. **Kingsrow lower in KR1**: the level-2 node under KR1 is already a king position at ply 2; Kingsrow's second move
   there was refuted (attempts 5, 6). Whether a Kingsrow-guided order deeper in the king ending would help is not
   something these traces can show.

## 8. What the evidence does not tell

- Whether KR1 13–18 is provable at all (Black not losing) — only that Kingsrow scores it level at 1 s (shallow:
  depth 5) and that eight attempts spent 3–21 G each on it without closing it.
- Whether the refutations of KR2–KR7 are certain or hints (`EndDisproved` covers both).
- Who held the claims the leader waited on; whether dead-line tasks ever transposed into KR1's tree.
- When the table became full (no occupancy series; from 2.4 inserts per expansion and 1.29 G entries it would be
  within the first ~0.5 G expansions if nothing were replaced earlier — an estimate, not a measurement).
- Why ~46 % of the expanded positions have ≤ 10 pieces although the database is `db_2_10`: they are not database
  leaves when expanded (capture pending, or material the database does not store); the trace has no classification.
- The cause of the short whole-team rate drops (single 30-s bins at 1.3–6 M/s).
