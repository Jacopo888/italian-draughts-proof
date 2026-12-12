# Racing X's root moves only when the exit is late

Branch `opus/gara-mosse`, from `main` `9afbe45`. Question: does the long tail of the parallel worker (the same
exit closing at 3–5 G expansions in one run and staying open at 16–30 G in another) come from the leader's
choice of X's move at the root? If so, a **signal** that an exit is late could send part of the team to the
second (maybe third) strongest X move, in the same team and table, and the first move that closes is kept.

## 1. Step 1: what each root move costs when taken alone

**Instrument (parallel worker only, off unless the environment asks; `dama_solver` unchanged).**

- `DAMA_GARA_RADICE=<child position>`: the leader's root considers only that move. The other moves count as lost
  children in the root's numbers (pn ∞, dn 0) and are never descended. The certificate stays valid (X needs one
  move): a proof of the forced child proves the root. If the forced child is refuted the run stops with `IGNOTO
  mossa_forzata_confutata` (nothing is claimed about the root).
- `DAMA_GARA_TRACCIA=<file>` (`DAMA_GARA_PASSO` seconds, default 2): every step one line with the tickets drawn,
  archive records, root iterations and changes of the leader's root move, how the team's tasks ended (proved,
  proved conditionally, disproved, open at a threshold, cancelled by a change of X choice above, yield or stop,
  other; counts and expansions), and kind/pn/dn of every root move as the leader last computed them.
- `tools/gara/test_gara.py`: forced good move (verified), forced lost move (`mossa_forzata_confutata`), unknown
  move refused. `tools/gara/gara.py`: runner (two teams, one per socket, 28 physical cores each), `job.sh`.

**Settings.** As the 37253/37299/37370 references: 48 GiB table, 48 GiB archive, `--chiusura-finale no`, 6 G
expansion cap, 28 cores per team. Exits: SAB_21_22_178 and GNB_19_20_134 (X = Black), White's open exits
`W:W18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,11,12,19` (W18) and
`W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14` (W17).

**Which moves (chosen before the runs).** From the past runs (Astra's `reply-counts*.json`, 37253/37299/37370):
on 178 every verified closure spent most of its samples under **10–14** (58–72 %); the failed runs sank
under **11–14** (74–91 % in two of them), 11–15, 10–13, 16–20 or 4–7. On 134 the only verified run proved
**7–11**; the failed runs spent 65–93 % under **13–18**; 13–17 is the third most visited. So: 178 10–14 ×3,
11–14 ×3, 4–7 ×2; 134 7–11 ×3, 13–18 ×2, 13–17 ×2. For W18 and W17 there are no past traces: a 200 M
probe of the ordinary search ranks the root moves by proof number, then W18 ranks 1, 2 (×3) and 3 (×2), W17
ranks 1 and 2 (×2). Moves not run are listed with their probe numbers in §2.

**Declared before the results.**

- *The root choice explains the tail* if, on both 178 and 134, the move of the verified runs (10–14, 7–11)
  closes forced in at least 2 of 3 runs with median work ≤ 4.5 G, **and** the sink move (11–14, 13–18) closes
  in none of its runs (open at 6 G or refuted). Then the difference between moves is larger than the
  difference of one move between runs, and a split at the root can help.
- *The variability is born lower down* if the move of the verified runs closes forced in at most 1 of 3, or its
  closing costs spread by more than 2× (one run at 2 G, another open at 6 G): the same move varies as much as
  the free search, and racing root moves does not remove the tail.
- Anything between is reported as mixed, with the numbers.
- *Early signal*: with the trace, a quantity (pn of the forced move, its slope over the last 0.5 G, share of
  task expansions ending open) is predictive if at a fixed amount of work (0.5, 1, 2 G) it separates every
  closing run from every run open at 6 G.

## 2. Step 1 results (job 37446, cpu04, 20 Nov)

Two teams of 28 physical cores, one per socket, taking the runs in turn; 8.0–8.7 M expansions/s per team
(one run, 134 13–17 r1, at 2.3 M/s for no visible reason: it stopped at 2 400 s with 5.61 G). Release
fixtures, forced-root fixtures and replay passed, also under ThreadSanitizer; `dama_solver` byte-identical to
main's (`5a7afc48…`). Every closure below is `NON_PERDE` accepted by the unmodified verifier. Results in
`_cluster/gara/37446/` (outside git); `python tools/gara/analisi.py _cluster/gara/37446`.

| exit | forced move | closed | expansions per run (G) | median charged |
|---|---|---|---|---|
| 178 | **10–14** (move of the past closures) | **2/3** | 3.42, 2.68, open 6.0 | 3.42 |
| 178 | 11–14 (sink of past failures) | 0/3 | open 6.0 ×3 | 6.0 |
| 178 | 4–7 | 0/2 | open 6.0 ×2 | 6.0 |
| 134 | **7–11** (move of the past closure) | **3/3** | 1.90, 2.58, 2.69 | 2.58 |
| 134 | 13–18 (sink of past failures) | 0/2 | open 6.0 ×2 | 6.0 |
| 134 | 13–17 | 1/2 | open 5.61 (time cap), 3.87 | 4.74 |
| W18 | **27–23** (probe rank 1) | **3/3** | 2.98, 3.35, 2.95 | 2.98 |
| W18 | 18–14 (rank 2) | 0/3 | open 6.0 ×3 | 6.0 |
| W18 | 24–20 (rank 3) | 0/2 | open 6.0 ×2 | 6.0 |
| W17 | 24–20 (rank 1) | 2/2 | 3.85, 3.65 | 3.75 |
| W17 | 28–23 (rank 2) | 2/2 | 4.50, 5.85 | 5.18 |

Not run (no past evidence for them, and probe numbers within 2× of the best, so none "clearly weak" by numbers):
178 3–7, 5–9, 8–12, 10–13, 11–15, 16–20; 134 1–5, 2–5, 4–8, 6–11, 7–12, 16–20, 23–27, 23–28; W18 27–22,
26–22, 21–17 (pn 2× the best), 18–13, 28–23; W17 the six others. Probe numbers in `probe-<exit>.json`: after
200 M expansions of the ordinary search every root move of these exits is within a factor 1.5–2.7 of the best
in pn. **The initial numbers do not point to the good move**: in the leader's first root frame the sink 13–18
has pn 62 against 710 for 7–11 (134), 18–14 93 against 1 233 for 27–23 (W18), 11–14 822 against 93 for 10–14
(178).

**Reading against the declared criteria.**

- *The root choice explains the tail*: **met on 178 and 134** (10–14 2/3 with median 3.42 G ≤ 4.5; 7–11 3/3 with
  median 2.58; the sinks 11–14 and 13–18 0 of 5). The same holds on W18, open after 30 G in the campaign: its
  move 27–23 closes alone in 2.95–3.35 G (3/3), its next two moves in none of 5.
- Between moves the difference is total (a good move closes in 2–4 G, a bad one is open at 6 G in every run);
  the same good move varies by 1.4× from run to run (1.90–2.69, 2.95–3.35, 3.65–3.85, 2.68–3.42) with one
  exception (178 10–14 r3, open at 6 G). So most of the tail is the root choice; a smaller part is born lower
  down (one run in 11 of a good move).
- W17 is not a root-choice exit: both its leading moves close alone (3.65–5.85 G).
- *Early signal*: **not found in this job.** The share of task expansions ending open (0.53–0.73) or cancelled
  (0.02–0.32) at 1 and 2 G does not separate closing from open runs. The pn of the forced move could not be
  read: with a single move the leader never returns to its root (threshold ∞), so the root frame keeps its
  first numbers, and the move's table entry changes only when the leader's activation returns. The trace now
  also records the live numbers of the move being searched (`lines` rows, from the leader's activation at path
  index 1), measured from step 2 on.

## 3. Step 2: the conditional split (switch `DAMA_GARA_DIVISA=1`, off by default)

**What it does** (`ParallelTeam::split_review`, `serve_seeds`, `task_done`; the leader's root mask in `Session::mid`).

- *Signal*: the team has drawn `DAMA_GARA_SEGNALE` tickets (default 2 G) without a result. Plain work spent, because
  step 1 found no earlier quantity that separates the good move from the bad ones, and in the campaign only
  about 9 % of the hard exits pass 2 G (median 0.42 G), so the split costs nothing on the others.
- *Which moves*: every `DAMA_GARA_RIESAME` tickets (default 64 M) the team reads the fresh numbers of every root
  move (archive, table, and the live numbers of the moves being searched). Up to `DAMA_GARA_LINEE` (default 2)
  open moves other than the leader's current one, with pn within `DAMA_GARA_FATTORE` (default 4) of the best
  open move, strongest first, each get a **line**; a move never gets a second line.
- *How much of the team*: each line has `DAMA_GARA_QUOTA` workers (default a third: 9 of 28, 4 of 14); the leader's
  line keeps the rest (10 of 28). One task searches the line's move to its end (thresholds ∞), its replies are
  donated only within the line, and the scheduler counts the tasks of each line against its share. Same team,
  same table, same archive: whatever a line proves stays for the others.
- *The leader* leaves the moves of the lines out of its root (as in step 1), so no two lines search the same
  move. If a line's move is proved, the leader is sent back to its root (`RootRecheck`, at its next ticket) and the
  root closes on that move: the first move that closes is the one kept, and stopping the team cancels the rest.
- *A bad line* (its pn above `DAMA_GARA_CATTIVA` = 8 times the best move left to the leader) is cancelled through
  its own token (all its tasks stop at their next 64-expansion check), its workers go back to the leader's line,
  and its move goes back to the leader's root; the next candidate may take the free line. A line whose move is
  refuted ends by itself.
- Tests: `tools/gara/test_gara.py` (a root where the leader's preferred move loses after a long line, and the
  split proves the root through a line; verified), the parallel fixtures with the split forced on at 10 tickets,
  release and ThreadSanitizer.

**Lower X nodes.** Step 1 measured the root only. Within a forced good move the same move varies by about 1.4×
between runs, except one run in eleven (178 10–14 r3, open at 6 G), so a decisive choice lower down is possible
but not shown; the rule is not applied below the root.

**Declared before the runs (job of plan `tools/gara/plan2.txt`).** Cap **12 G** for both arms (a line with a third
of the team needs about three times the team's expansions to give its move the 2–3.4 G a good move cost alone in
step 1, so 6 G cannot show it), 5 runs per row, 48 GiB table and archive, 28 cores. On each of 178, 134 and W18 the
split succeeds if it closes **at least 3 of 5 and more than off**, with median charged work (open runs charged
12 G) **at most 10 G**. Checks: SAB_21_22_117 at 14 and 28 cores and L20 (3 runs each, on and off) all close and
verify with the split on, with median expansions within the run-to-run spread of off (the signal does not fire
before 2 G).

## 4. Kingsrow on the root moves (job garakr 37476, cpu02; coordinator's request)

Kingsrow (unmodified engine under Wine, the driver of `tools/ordine_mosse`; `tools/gara/kr_valuta.py` and
`kr_job.sh` copied from `tools/fatti` of `opus/fatti-aperte`) scored every root child of the four exits at 1 s and
10 s. Ranking for X (score from X's side, Kingsrow units, 100 = one man); `*` = the move that closes alone in
step 1, `!` = a move that never closed alone:

| exit | 1 s | 10 s |
|---|---|---|
| 178 | **10–14\*** −16, 4–7! −24, 5–9 −32, 3–7 −36, 11–14! −36, … | **10–14\*** −16, 4–7! −23, 3–7 −34, 11–14! −42, … |
| 134 | **7–11\*** +10, 23–27 −14, 13–18! −42, 23–28 −46, 13–17 −46, … | **7–11\*** +8, 23–27 −14, 13–17 −18, 23–28 −46, 16–20 −51, 13–18! −54, … |
| W18 | **27–23\*** +2, 28–23 −2, 24–20! −4, 21–17 −6, 18–14! −8, … | 24–20! +4, **27–23\*** +1, 28–23 −2, 21–17 −2, 18–14! −8, … |
| W17 | 30–27 −18, **24–20\*** −18, **28–23\*** −20, 31–27 −22, … | **24–20\*** −14, **28–23\*** −18, 30–27 −24, … |

The good move is first or second in every case (first in 6 of 8 lists); on 178 and 134 it leads by 7–24 units,
on W18 the first four moves are within 6–10 units (Kingsrow does not separate 27–23 from the sink 24–20 there).
The sinks of the pn order (13–18 with pn 62 on 134, 18–14 on W18) are 3rd–6th for Kingsrow.

**Option `DAMA_GARA_ELENCO=<file>`** (with the split on): the root moves in an order computed outside, one child
position per line (`tools/gara/kr_ordine_<exit>.txt`: Kingsrow at 10 s, ties by 1 s; `kr_ordine_<exit>_1s.txt`: at 1 s, ties by 10 s). The lines then take the
first listed moves that are open and not the leader's, in list order, without the pn filter. With two lines the
first two Kingsrow moves are always being searched to their end by someone once the signal fires (by the
leader or by a line). Measured as a third arm (plan `tools/gara/plan3.txt`) after the on/off job. Not built: using
the list as the leader's initial root order; it would change every run from the start, not only late ones.

**Decision (user, 20 Nov): Kingsrow is asked at 1 s from now on.** The lines take the first N moves, and both
lists keep the good move among the first two on all four exits. Jobs 37481/37486 and 37502 used the 10 s lists;
every later measurement uses the 1 s lists. This changes W18 (1 s: 27–23, 28–23, then the sink 24–20; at 10 s the
sink was first). On W17 30–27 and 24–20 tie at 1 s (−18); the file breaks ties by the 10 s score, so 24–20 comes first.

## 5. Kingsrow decides from the start (`DAMA_GARA_KR`), and the shares

`DAMA_GARA_KR=N` (with `DAMA_GARA_DIVISA=1` and `DAMA_GARA_ELENCO`): the leader searches only the list's first
move; the next N−1 listed moves get a line each at the first review (no signal), the team shared in N parts.
Defects found and fixed on the way (all in the switch path): a line's search task given to a thread parked on a
claim (it ran as a relief task and yielded at once: `7b8eed0`); a line's proof not bringing back a leader parked
on a claim (`03d5992`); rigid shares counting parked tasks, so a "full" line refused idle helpers (soft shares,
`f6d3044`, default; `DAMA_GARA_MORBIDE=0` restores rigid). Results so far (12 G cap, 48 GiB, 10 s lists): job
37486 (fixes 1 only): 134 K2 4/4 (3.01, 3.50, 5.70, 3.57 G), 178 K2 2/3 (2.56, 4.30; one open), K3 134 2/2;
on W18 the line proved 27–23 at 4.96–7.32 G in every run but the root closed only once (recall defect), counted
as not closed. Job 37502 (all fixes, rigid against soft side by side): W18 6/6 (rigid 5.17, 5.10, 5.32 G at
~4.9 M/s; soft 5.43, 4.51, 7.31 G at ~8.5 M/s), every certificate on the line's 27–23; the rate loss of rigid
shares is all in helpers refused at a full share (trace `shares`: both lines at 14/14 tasks, 9–10 helpers idle).

## 5b. How the campaign calls it (stable interface)

Environment of `dama_solver_par` (all off by default; the ordinary search is unchanged when none is set):

- `DAMA_GARA_DIVISA=1` turns the split on (needs `--threads` ≥ 4).
- `DAMA_GARA_ELENCO=<file>`: the root moves in preference order, one **child position** per line in the solver's
  text form (`W:W..:B..`/`B:W..:B..`, the position after X's move, as `kr_ordine_*.txt`); lines starting with `#`
  and empty lines are ignored; moves not listed get no line. A listed position that is not a root move is an
  error only when it is the first move under `DAMA_GARA_KR` (the run stops with an internal error); other
  unlisted or unmatched entries are skipped.
- `DAMA_GARA_KR=N`: the decision from the list from the start: the leader on the first listed move, one line on
  each of the next N−1, the team in N equal parts (soft shares). Fewer listed moves than N: as many lines as
  moves; a **single** listed move (or a single root move): the leader searches it alone, no lines. If the
  leader's move is **refuted**, its root opens to every move (the lines go on); if a line's move is **proved**,
  the root closes on it at once. The certificate is ordinary (one X choice, verified as usual).
- `DAMA_SATURA_RIMPIAZZO=1`: the table replacement lever of `opus/saturazione` (independent).
- Optional: `DAMA_GARA_RIESAME` (review period in tickets, use 1000000 with `KR`), `DAMA_GARA_QUOTA`,
  `DAMA_GARA_MORBIDE=0`, `DAMA_GARA_TRACCIA=<file>` (root trace, §5c), `DAMA_GARA_RADICE=<child>` (measurement only:
  the root keeps that move alone; a refutation ends the run `IGNOTO mossa_forzata_confutata`).
- The root must have X (the goal side) to move; otherwise the list options stop with an internal error.

**Second level (`DAMA_GARA_LIVELLO2=<file>`, user's default for the Black campaign: Kingsrow at depth 2, two moves
at each, 1 s).** Placement implemented: **one X node per searched root move, the one Kingsrow expects** — from the
root move, forced moves (a side with a single legal move: forced captures) are played out; at the opponent's first
real choice each reply is followed through its forced moves to the next X position with two or more moves; the
opponent's reply is the one whose X position is worst for X by Kingsrow (X's best child there, 1 s). Why this and
not "every depth-2 node" or §6's "where the line's work goes": with K2 the group sizes stay 28 → 14 → 7 (one
sub-line per root line); every depth-2 node would split 14 workers over 5–10 nodes; and where the work goes is
known only during the search, while the lists must be computed ahead without a human. The rest of the root line
keeps the node's first listed move, the second-level line (half of the root line's share) takes the second. If
the second move is proved, every search holding the node goes back to it (and the leader to the root) and the
node closes on it; if it is refuted, the node's mask is lifted; if the first move is refuted for the root line,
the node opens to every move for it. With a single root move (KR alone) the node still gets its line (the leader's
share is halved).

File format: `node <X node> <root move above it>` (both positions in the solver's text form), then the node's moves
(child positions) in Kingsrow's order, one per line, at least two; several `node` blocks allowed; `#` lines
ignored. A listed position that is not a position stops the run; a listed move that is not a move of its node
stops it when the node is first reached.

Computing the lists ahead (no human): `tools/gara/livello2.py posizioni <exits> <out.json> <positions.txt>`
(`<exits>`: lines `<name> <root> <root list file>`; it takes the first two listed root moves) writes the positions
to score; Kingsrow scores them at 1 s (`KR_POSIZIONI=<positions.txt> KR_TEMPI=1 KR_USCITA=<tsv> bash
tools/gara/kr_job.sh`, about 30–70 positions per exit); `tools/gara/livello2.py ordina <tsv> <out.json> <dir>`
writes `<dir>/livello2_<name>.txt`. So an attempt needs two Kingsrow rounds: the root's children (for the root
list), then the depth-2 positions under the first two root moves. Example: `tools/gara/_privati/j12.sh` pattern
(job of plan12).

Lists: `tools/gara/kr_job.sh` (PBS body; `KR_POSIZIONI=<file of positions>`, `KR_TEMPI=1`) runs Kingsrow
(unmodified, under Wine) through `tools/gara/kr_valuta.py` and writes `kr_punteggi.tsv` (fen, seconds, score for
White, relation, engine string); `tools/gara/kr_ordina.py <kr_punteggi.tsv> <exits file> <outdir>` writes
`kr_ordine_<name>_1s.txt` (exits file: `exit <name> <root>` then the root's children, one per line). Kingsrow is
asked at 1 s (decision of 20 Nov).

## 5c. The root trace (`DAMA_GARA_TRACCIA`), column by column

`DAMA_GARA_TRACCIA=<file>` starts a thread of its own that writes one sample every `DAMA_GARA_PASSO` seconds (default
2, at least 0.1) and a last one when the team stops (before the tail). It reads atomics, the leader's root view under
`root_m_`, the scheduler under its mutex (`shares` only) and the watched positions under their shard lock (then the
bucket gate: the order of `split_review`); it never writes anything the search reads. A write error (`fflush`/`ferror`)
or any exception ends the trace (the file stops there); an exception in the watch drops only the `watch` rows. The
campaign sets it per size with `kr_traccia` (docs/CAMPAGNA.md 42). Rows, tab-separated (`t_s`: seconds since the team
started):

- `# …` (first line): a comment.
- `children <c0> <c1> …`: the root's children (text form), index i = column i of `row`; once, at the first sample after
  the leader's first root iteration.
- `row t_s spent archive root_iterations root_switches chosen e0 … e13 <kind/pn/dn per root child>`: `spent` tickets
  drawn by the team (≈ expansions; workers draw blocks of 64); `archive` records reserved in the team archive (NON_PERDE
  and PERDE); `root_iterations` iterations of the leader's root activation; `root_switches` changes of its chosen move;
  `chosen` the index of that move (−1 before the first iteration). `e0…e6`: tasks ended, cumulative, by kind — proved,
  proved conditionally, disproved (certain or hint; also a second-level line refuted), open (threshold exit),
  cancelled (an X choice above changed), yield or stop, other (the per-worker stall guard, or an interrupt that is not
  job-wide); `e7…e13`: the expansions of those tasks, same order. The leader's own root task is not counted. Then each
  root child as the leader's root frame held it at its **last root iteration**: `A` open, `D` proved, `C` refuted
  (certain), `I` refuted by a hint.
- `lines t_s <l/move/pn/dn> …`: live numbers of the moves being searched: `l` 0 = the leader's current root move, as its
  activation at path index 1 computed them at its last iteration; `l` ≥ 1 = a split line's seed at its own root;
  `move` = index among the root's children (−1: not one).
- `shares t_s idle free parked <k/tasks/cap/calls/given/refused/nowork/offered> …` (only with `DAMA_GARA_DIVISA`): idle
  helpers, free ones with an empty inbox, threads parked on a claim; per live line its running tasks, its cap and the
  cumulative donation counters.
- `watch_nodes chosen <move> <n0> X|Y <l1_0> <l1_1> …`: the **watch** of the leader's chosen root move: `n0` is the
  move's position followed through single moves (a side with one legal move, e.g. forced captures) to the first
  position with zero or several moves; `X|Y`: n0 has X (the goal side) or the opponent to move; `l1_i`: n0's children,
  each followed through single moves (level 1, at most 64); level 2 (not listed, at most 4096 in all) = the children of
  each level-1 node, followed the same way. Built by the trace thread from its own instance view when a chosen move is
  first seen, and again (a new `watch_nodes` row) whenever the chosen move changes.
- `watch t_s chosen <n0 kind/pn/dn> <live_pn/live_dn> <L1 n/P/R/I/A/-> <L2 n/P/R/I/A/-> <per level-1 node
  kind/pn/dn/n/P/R/I/A/->`: what the archive and the table hold now. `kind`: `P` proved for X (archive NON_PERDE, or a
  table copy or terminal good for X), `R` refuted for certain (archive PERDE, copy or terminal), `I` hint, `A` open
  (pn/dn of the table entry, i.e. the numbers the last activation at that position stored when it exited), `-` not in
  the table (never generated, or replaced). pn/dn are 0 unless `A`; `inf` = ∞. `live_pn/live_dn`: n0's numbers
  recomputed from its level-1 entries (Y node: pn sum, dn min; X node: pn min, dn sum; `P` = 0/∞, `R`/`I` = ∞/0, `-`
  left out). `L1 …`/`L2 …`: counts over the level (total, then per kind). Each level-1 field ends with the counts of
  its own level-2 children.

**Why the watch.** An entry in the table changes only when an activation at that position exits. With
`DAMA_GARA_KR=1` the leader enters its move once and, when the path from the root to n0 is single moves, holds n0 with
infinite thresholds until n0 is solved: the `row` numbers of the root children, the `lines` row of line 0 and n0's own
entry keep the values of their first computation. The level-1 positions are searched with finite thresholds (by the
leader's path and by the helpers' tasks donated at n0), so their entries move. Progress of the move reads as: level-1
`P` rising (n0 a Y node is proved when all of them are), `R`/`I` at level 1 (one refutes a Y n0), `live_pn` falling,
and per level-1 node the `R`/`I` count of its children rising towards `n` (that node being refuted). Not in the trace:
first against repeated expansions per interval (per-thread counters, read only after the team) and the table's
occupancy.

**Size.** One sample is about 1 KB with 7 root moves and 8 level-1 nodes: about 0.7 MB for two hours at 10 s.

Tests: `tools/gara/test_gara.py` `kr1_watch` (one listed move: no line, the watch rows with n0 proved and its three
replies proved), `kr1_reopens` (the listed move refuted: the root opens to every move, still no line, the watch
rebuilt for the move the root closes on), and a trace to `/dev/full` or a missing folder (the run closes as usual).

## 6. Proposal, not built: the same split one X level lower (Kingsrow phase)

*Idea (the user's):* when a line's group reaches the next X node under its move, Kingsrow proposes two moves
there and the group splits again.

**What is feasible.** Kingsrow (at 1 s, as decided in §4) cannot be asked during the search; it can only score a handful of
positions computed ahead (the campaign, or a short job before the exit: job garakr 37476 scored 40 positions at
1 s and 10 s on 8 cores in about 3 minutes). Under one root move the next X nodes are its Y replies' X positions:
5–10 nodes, each with 5–10 X moves, so 50–100 positions per root move, 100–200 for the first two root moves:
under a minute of an 8-core job at 1 s per position. Groups halve at each level: 28 → 14 per root line → 7 per second-level line; a third
level (3–4 workers) is no longer a team. So one more level at most, and only where it is needed.

**Where to apply it.** Not at every X node of depth 2, but at the one where the line's work goes: the X node of
the reply that holds most of the line's samples (the trace already gives the samples' task choices) once the line
has spent its own share of work without closing (step 1: a good move closes alone in 2–4 G of the whole team).
Forced captures do not count as a level: on 178, 10–14 is answered by the forced 19×10 and the first real X
choice is Black's recapture 5×14 or 6×13 (Astra's 37436: the three closures under 10–14 spent 1.55–2.64 G below
5×14, the five failures 0.60–0.88 G). That node is exactly a second-level decision of this kind.

**Mechanism and cost.** The root lines generalise to lines rooted at a key: the line's own task, at that X node,
keeps one listed move (as the leader does at the root with `DAMA_GARA_KR`), a sub-line takes the second; the
first proof sends the line back to that node (the same recall as `RootRecheck`, scoped to the line's task). The
code needs a per-key list of allowed moves (read only at the X nodes that carry one), lines with a parent line,
shares split inside the parent's share, and graph fixtures with two levels. The scheduler and trace parts exist.

**Test case.** SAB_21_22_178 with 10–14 forced (step 1: 2/3, one run open at 6 G): the second level at the
recapture node (Kingsrow's order at 1 s of 5×14 and 6×13), against 10–14 forced alone, 5 runs each at 6 G; success if
it closes 5/5 with median work no higher than the forced runs' 3.4 G. The same on 134 under 7–11 (replies 15–12
and 21–18 hold the verified run's work) is the second case.

## 7. Measurements on the merged branch `opus/gara-satura` (lever `DAMA_SATURA_RIMPIAZZO=1`, 1 s lists, 48 GiB, 12 G cap, 28 cores)

Job runner `tools/gara/gara.py` (two teams, one per socket), compact summaries `tools/gara/riassunto.py`, shares
`tools/gara/quote.py`. Certificates of every campaign exit kept on the nodes in
`/scratch_local/<user>/gara_certificati/<label>/`. Every closure below verified by the unmodified verifier.
Fresh exits F1–F8 (never used for tuning): see `tools/gara/fuori_figli.txt`.

**K2 against K3 (job 37521, 9234a8a, soft shares before the 'wants' rule; stopped after F6).** Expansions (G) / solver s;
certificate move and its rank in the 1 s list:

| exit | K2 | K3 | move (rank) |
|---|---|---|---|
| 134 | 4.36/528, 4.44/537 | 5.16/654, 6.61/938 | 7–11 (1) |
| 178 | 5.24/614, 3.14/364 | 7.70/1016, open 12 G | 10–14 (1) |
| W18 | 4.71/577, 6.03/777 | 6.00/745, 6.79/846 | 27–23 (1) |
| F1 | 6.14/711, 7.04/813 | 11.01/1365, 10.28/1224 | 22–19 (1) |
| F2 | 1.38/162, 2.09/252 | 2.00/243, 2.16/263 | 31–27 (2, the line) |
| F3 | 1.52/208, 1.59/212 | 2.02/259, 1.96/259 | 28–24 (1) |
| F4 | 1.19/143, 1.09/129 | 1.85/227 (30–26, rank 3), 1.53/191 | 28–24 (2) |
| F5 | 1.52/184, 1.64/200 | 1.74/216, 2.37/311 | 29–26 (2) |
| F6 | open 12 G ×2 | open 12 G | – |

K2 closed 16 of 18 runs (F6 open twice), every closure within 900 s (at most 813 s); K3 closed 15 of 17, 11 within 900 s. On the fresh exits
the certificate move was Kingsrow's first in 3 exits and second in 3 (F2, F4, F5: proved by the line); F4 and F5
had failed their first 15-minute attempt in the White campaign and close here in 130–230 s. **Decision: K2.**

**Shares.** Rigid shares (job 37502) lost ~40 % of the rate (helpers refused at a full share, which counts parked
tasks); soft shares (f6d3044) restored it. With the second level, soft shares as first written let a started line
below its share reserve free helpers even with nothing to give, and every refusal ran the fork scan under the
scheduler mutex (thread audit, job 37565 on 178: rate 7.5 → 3.9 M/s; job 37560 on 134: 6.6–8.2 M/s, 155–188 M
refused calls in a run). Rule since 91a7f98: a started line below its share keeps free helpers only while its last
donation scan found an open reply, and the refusal is decided before the scan (job 37584 on 134: helpers idle
0.2–0.3 on average, 8.2–8.7 M/s, scan work under the mutex down ~100×). Job 37560 (old rule, both arms affected) is
kept as evidence only. Second-level defects fixed on the way: the line's task rooted at the node (claimed by the
parent's reply tasks: never started, c58f37a), the line's quota taken from a cap that excluded pending root lines
(2c56f92).

**Root-only K2 against K2 + second level (job 37584, de45cf5 = 91a7f98 + plan13, cpu05; 3 pairs per exit, 2 on F7/F8;
`tools/gara/tabella_l2.py`).** Closed/runs, closed within 900 s, median solver seconds of the closures, median team
rate (M/s), mean idle helpers, mean refused donation calls per run (millions), certificate root move (rank in the
1 s list), second-level lines that proved their move:

| exit | R closed | R ≤900 s | R median s | L2 closed | L2 ≤900 s | L2 median s | rate R / L2 | idle R / L2 | refused M R / L2 | root move | L2 lines proved |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 134 | 3/3 | 3 | 762 | 2/3 | 1 | 962 | 8.34 / 7.97 | 0.37 / 0.42 | 2.2 / 12.1 | 7–11 (1) | 0 |
| 178 | 3/3 | 3 | 543 | 3/3 | 1 | 942 | 8.67 / 8.00 | 0.28 / 1.16 | 0.0 / 73.4 | 10–14 (1) | 0 |
| W18 | 3/3 | 3 | 658 | 3/3 | 3 | 686 | 8.18 / 8.13 | 0.21 / 0.26 | 0.2 / 4.1 | 27–23 (1) | 4 |
| F1 | 2/3 | 2 | 821 | 2/3 | 0 | 1173 | 8.48 / 8.39 | 0.15 / 0.23 | 1.5 / 3.5 | 22–19 (1) | 0 |
| F2 | 3/3 | 3 | 199 | 3/3 | 3 | 307 | 8.57 / 8.42 | 0.71 / 0.62 | 0.1 / 6.6 | 31–27 (2) | 0 |
| F3 | 3/3 | 3 | 195 | 3/3 | 3 | 171 | 8.37 / 8.08 | 0.84 / 0.87 | 0.0 / 2.6 | 28–24 (1) | 6 |
| F4 | 3/3 | 3 | 129 | 3/3 | 3 | 137 | 8.44 / 8.41 | 1.03 / 1.16 | 0.1 / 1.3 | 28–24 (2) | 3 |
| F6 | 0/3 | 0 | – | 0/3 | 0 | – | 8.00 / 7.96 | 0.10 / 0.33 | 1.0 / 45.6 | – | 0 |
| F7 | 2/2 | 2 | 247 | 2/2 | 2 | 601 | 8.26 / 8.30 | 0.62 / 0.48 | 0.0 / 10.6 | R 25–21 (1); L2 22–19 (2) | 2 |
| F8 | 2/2 | 2 | 252 | 2/2 | 2 | 287 | 8.46 / 8.14 | 0.56 / 0.85 | 0.1 / 19.3 | R 28–23 (1); L2 22–19 (2) ×1, 28–23 ×1 | 4 |

Totals: root-only 24/28 closed, **24/28 within 900 s**; second level 23/28 closed, **18/28 within 900 s**. The second
level closes nothing root-only leaves open (F6 open in both), is slower in median on 7 of the 9 exits that close
(178: 942 s against 543; F7: 601 against 247), and equal or marginally faster on F3 and F4. The shares rule holds the
rate (idle helpers ≤ 1.2 on average in both arms); the second level's cost is in the search, not in idle cores:
halving the root line at a fixed node takes workers from the reply that holds the proof. **Reading: at 28 cores the
second level does not earn its place; K2 at the root only is the configuration to use.** The 2×13 shape is measured
by the thread audit (opus/raggi-lavoratore) on 91a7f98.
