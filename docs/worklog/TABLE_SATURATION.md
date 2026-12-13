# Is the full table a cause of the extra work? (branch `opus/saturazione`, from `main` `9afbe45`)

## 1. The question

In the exits that do not close within the cap, the shared table (48 GiB, 1.29 G entries) is full after about
0.6 G expansions, and 71–78 % of its inserts evict an *open* entry (a position still being worked on). The
hypothesis under test: evicting open entries throws away work that must then be redone, redoing it evicts other
open work, and the runs that close are those that happen to settle. If so, the remedy is to protect valuable open
work, not to give more time.

What was already known (`docs/PORTATA_PER_NODO.md` §6 on `opus/portata`): with 160 GiB the open evictions per
insert fall from 0.71–0.77 to 0.45–0.50 while the table's re-expansion share stays at 0.37–0.38, and closures do
not separate (3 pairs per exit). That re-expansion share cannot see the work in question: an evicted entry takes
its ESPANSO mark with it, so the table counts the redone expansion of that position as a *first* one.

## 2. The instrument (measurement build only, `-DSOLVER_PAR_PROFILE=ON`, switched on by `DAMA_SATURA=1`)

`solver/src/par_saturazione.hpp`: a registry of a sample of whole keys, chosen by a mix of the key's hash
(`DAMA_SATURA_BITS`, default 12: 1 key in 4 096; a key is always or never sampled; independent of the table,
whose bucket is the hash modulo the bucket count). The registry is a separate sharded map that never evicts. For
each sampled key it follows:

- every **expansion**, classified by registry and table together: *first* (never expanded before), *kept*
  (expanded before, the table entry still carries ESPANSO), **redo** (expanded before, and since its last
  expansion its open entry was evicted or the write-back of one of its activations found the slot gone: the
  table has forgotten it), *other* (expanded before, no mark in the table, no eviction recorded: two workers
  expanding a fresh key at once);
- every **eviction of its open entry** (hook in `TT::insert_record`, which now hands back the victim): whether an
  activation of the key was running, whether the entry carried ESPANSO, and the **stored work** lost with it: the
  expansions done by the key's activations (its own worker's, whole subtree) and written back since the entry
  was made;
- every **exit** of one of its activations: written back, slot gone (entry evicted while the activation ran: its
  work is dropped), slot rewritten by another revision, or solved meanwhile;
- **proved / disproved** (publication to the team archive) and **read back** from the archive.

Counts are binned by the team's expansions (`DAMA_SATURA_TRATTO`, default 0.5 G) and written to
`<output folder>/saturazione.tsv` with the table's own totals; `tools/saturazione/riassunto.py` summarises them.
The release worker is unchanged (the hooks compile only into the measurement build; `TT::insert_record` and
`ParallelTeam::update` only gained an ignored return value and an unused argument there), and the legacy
`dama_solver` does not compile any of it.

**Check** (`tools/saturazione/prova_piccola.py`, a 400 000-node lattice game where every key is sampled):
with a table larger than the graph there is no open eviction and the redo count is exactly 0; with a 1 MiB table
the registry accounts for every expansion and eviction the table counts — `exp = espansioni`,
`first + redo + other = prime_espansioni`, `kept = riespansioni`, recorded open evictions =
`tt_sostituzioni_aperte`, no key the table calls expanded that the registry never saw — and redo is positive but
never more than the evictions plus lost write-backs; a third run sampling 1 key in 16 gives the same shares within
0.05. Locally (3 threads): large table redo 0, tiny table redo 2.4 %, sampled 2.3 %; all identities exact.

## 3. Declared before the data (job of §4)

**Measure.** Redo share = redo expansions / sampled expansions, over the whole run (0–6 G), per run.
**Threshold.** If the redo share is **below 15 %** in the 48 GiB runs that do not close, the hypothesis is
rejected as the main cause of the extra work, and the work stops there (no remedy is built). If it is 15 % or
more, a remedy that costs no memory is built and tested (point 3).
**What a cause would look like besides** (descriptive, not a gate): the redo share higher in the runs that do not
close than in those that do, lower with 160 GiB than with 48 GiB, and growing over the run as the table fills.

## 4. Measurement (job 37437, cpu05, 440 GB job, `tools/saturazione/job.sh` + `_privati/plan1.txt`)

Checks on the node, before the plan: legacy `dama_solver` byte-identical to `main`'s (`dbd2b71b57e013b8`);
`prova_piccola.py` OK in release (8 threads) and under ThreadSanitizer; parallel fixtures OK in release, in the
measurement build with every key sampled, and under TSan in both; `test_replay.py` OK.

Plan: measurement build of this tree (registry on, 1 key in 4 096), SAB_21_22_178 and GNB_19_20_134
(`whole_*_tt48.json`), 6 G cap, one team of 28 cores per socket, the two teams of a row together on the same exit,
48 GiB on one socket and 160 GiB on the other (sides alternate); 4 rows per exit, so 8 runs per table size.
Rate 7.5–8.2 M exp/s per team (measurement build); peak RSS 150–166 GB (48 GiB), 217–289 GB (160 GiB).
Every closure accepted by the unmodified verifier. Each run's registry saw 1.1–1.5 M sampled expansions.

| run | exit | TT | outcome | first | kept | **redo** | other | open evictions of expanded keys / exp |
|---|---|---|---|---|---|---|---|---|
| S178_1 | 178 | 48 | open 6.00 G | 0.456 | 0.370 | **0.114** | 0.060 | 0.41 |
| S178_2 | 178 | 48 | open 6.00 G | 0.464 | 0.373 | **0.112** | 0.051 | 0.43 |
| S178_3 | 178 | 48 | open 6.00 G | 0.461 | 0.373 | **0.114** | 0.053 | 0.43 |
| S178_4 | 178 | 48 | open 6.00 G | 0.450 | 0.373 | **0.124** | 0.052 | 0.44 |
| S134_1 | 134 | 48 | open 6.00 G | 0.450 | 0.368 | **0.126** | 0.056 | 0.44 |
| S134_2 | 134 | 48 | open 6.00 G | 0.457 | 0.368 | **0.121** | 0.054 | 0.45 |
| S134_3 | 134 | 48 | open 6.00 G | 0.462 | 0.369 | **0.115** | 0.054 | 0.44 |
| S134_4 | 134 | 48 | open 6.00 G | 0.451 | 0.370 | **0.125** | 0.055 | 0.44 |
| S178_1 | 178 | 160 | open 6.00 G | 0.554 | 0.378 | 0.037 | 0.032 | 0.22 |
| S178_2 | 178 | 160 | **closed 5.72 G** | 0.565 | 0.386 | 0.024 | 0.025 | 0.20 |
| S178_3 | 178 | 160 | open 6.00 G | 0.551 | 0.377 | 0.040 | 0.033 | 0.22 |
| S178_4 | 178 | 160 | open 6.00 G | 0.560 | 0.377 | 0.032 | 0.030 | 0.22 |
| S134_1 | 134 | 160 | **closed 4.49 G** | 0.584 | 0.379 | 0.018 | 0.019 | 0.19 |
| S134_2 | 134 | 160 | **closed 5.57 G** | 0.570 | 0.378 | 0.028 | 0.025 | 0.24 |
| S134_3 | 134 | 160 | open 6.00 G | 0.558 | 0.371 | 0.040 | 0.031 | 0.25 |
| S134_4 | 134 | 160 | open 6.00 G | 0.556 | 0.373 | 0.039 | 0.032 | 0.25 |

**Over time** (redo share per 0.5 G stretch, 48 GiB): about 0 until 0.5 G, 2–4 % at 0.5–1 G, 6–8 % at 1–1.5 G,
10–15 % at 2–4 G, 15–25 % in the last 2 G. With 160 GiB: under 1 % until 1.5 G, 3–6 % in the middle, 7–12 % in
the last 1.5 G of the runs that do not close.

**What an eviction costs.** Of 7.6 M evictions of open entries of expanded sampled keys (16 runs), the work the
key's activations had stored since the entry was made was 0–1 expansion in 47 %, at most 15 in 86 %, over 1 000 in
0.15 %; mean 29–47 per run. No sampled entry was evicted while one of its activations was running (`evict_active`
0), and no write-back found its slot gone (`exit_lost` 0): the replacement by oldest revision only takes cold
entries. A redone key is mostly redone once: of 11.6 M sampled keys (all runs), 1.09 M were redone once, 0.29 M
twice or more, 0.022 M four times or more, the most 11.

**Against the declared threshold.** Redo share in the 48 GiB runs that do not close: **0.112–0.126** over the
whole run (8 of 8 runs), below 15 %. **The hypothesis is rejected as the main cause** of the extra work, and no
remedy was built. Even the upper bound that counts all of "other" as eviction-caused (two workers on one fresh
key, and write-backs refused as stale, which the registry cannot tie to an eviction) is 0.16–0.18.

**Reading.** The full table does cost work: about one expansion in eight over a 6 G run at 48 GiB, one in five
in its last third, and 160 GiB cuts it to one in thirty. But the gap between closing and non-closing runs of these
exits is a factor of 3–5 in work (SAB_21_22_178 closes at 3.2–4.9 G and stays open at 16–23 G), and removing all
the redone work would shorten a run by an eighth to a fifth. Most evicted entries are cheap (median ≤ 2
expansions stored): the table loses many small open entries, not large subtrees. Closures: 160 GiB 3 of 8, 48 GiB
0 of 8 (with job 37382 of `PORTATA_PER_NODO.md` §6: 5 of 14 against 1 of 14); the 160 GiB closures came at
4.5–5.7 G, near the cap. This is consistent with the redone work being a real cost (a fifth of the late work)
that sometimes decides whether a run lands under a 6 G cap, not with a self-sustaining loop of redone work that
explains the long tail; that tail lies elsewhere (proof size, `DIAGNOSI_CODA_BIANCO.md`).

## 5. Left open

- "Other" (5–6 % at 48 GiB, 2–3 % at 160) is not attributed. The registry now also splits it (built and checked
  locally, not yet run on the cluster): `other_active` (another activation of the key was running) and
  `other_stale` (a write-back of the key was refused as stale since its last expansion: its ESPANSO mark lost
  without an eviction).
- Whether a cheap replacement that keeps expanded open entries (about 12 % of the work at 48 GiB) changes the
  closure rate under a fixed cap: not built, by the declared rule.

## 6. Long runs: does the redone work keep growing past 6 G? (declared before job of §7)

The 6 G runs stop where the long tail starts (16–30 G), and at 48 GiB their redo share was still rising
(15–25 % in the last 2 G). One run per exit, measurement build with the registry (now also splitting "other" into
`other_active` and `other_stale`), 48 GiB table, 77 GiB archive budget, one team of 28 cores per socket, cap
24 G expansions or 45 minutes, whichever first: the two White campaign exits left open after 60 minutes with 26
cores at 27.0 and 30.0 G (`W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14` and
`W:W18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,11,12,19`, campaign2 `aperte.tsv`), SAB_21_22_178 and
GNB_19_20_134; then SAB_21_22_178 with 160 GiB alone, for comparison (`tools/saturazione/_privati/plan2.txt`).

**Declared now.** Let R5 be the redo share over the last 5 G of a run's expansions, and the slope the share over
its last 2.5 G minus the share over the 2.5 G before.
- **Feeds itself**: R5 above 35 % and slope above +2 points, in at least one of the two White exits.
- **Levels off**: R5 at most 25 % and slope at most +2 points, in both White exits.
- Anything else (R5 between 25 and 35 %, or above 35 % but flat): a large but stable cost, reported as such.
SAB_21_22_178 and GNB_19_20_134 are read the same way, as support. Upper bound reported alongside: redo plus
`other_stale` (marks lost without an eviction).

## 7. Long runs: measured (job 37438, cpu05; measurement build, 48 GiB unless noted, 45 min or 24 G)

Checks on the node: legacy `dama_solver` byte-identical to `main`'s; `prova_piccola.py`, parallel fixtures
(release; measurement build with every key sampled) and `test_replay.py` OK. Every closure accepted by the
unmodified verifier. Rate 7.3–8.4 M exp/s per team, so 45 minutes gave 21 G, not 24.

| run | outcome | open evictions / insert | redo share per 2.5 G stretch | "other" per 2.5 G |
|---|---|---|---|---|
| White W17 (open in the campaign after 27.0 G) | **closed at 4.45 G** | 0.69 | 0.06 0.12 | 0.04 0.06 |
| White W18 (open after 30.0 G) | open at 21.1 G | 0.82 | 0.10 0.16 0.15 0.18 0.23 0.28 0.28 0.30 0.29 | 0.04 0.09 0.09 0.10 0.10 0.12 0.12 0.13 0.14 |
| SAB_21_22_178 | open at 21.3 G | 0.85 | 0.06 0.13 0.21 0.20 0.21 0.28 0.24 0.22 0.21 | 0.03 0.06 0.08 0.08 0.07 0.09 0.08 0.08 0.07 |
| GNB_19_20_134 | **closed at 11.6 G** | 0.82 | 0.05 0.16 0.25 0.26 0.14 | 0.03 0.07 0.09 0.10 0.06 |
| SAB_21_22_178, 160 GiB | **closed at 4.21 G** | 0.33 | 0.01 0.02 | 0.01 0.03 |

**Against §6.** W17 closed, so only W18 runs long. W18: R5 = 0.292, slope +0.037: neither "feeds itself"
(R5 > 35 %) nor "levels off" (≤ 25 %): a large cost, still rising slowly (0.23 at 10 G, 0.28–0.30 from 12 G on).
SAB_21_22_178: R5 = 0.222, slope −0.005: it levels off at 0.20–0.28 after 5 G. With "other" counted as well (upper
bound): W18 0.42 over its last 5 G, rising by 0.06; 178 0.30, flat.
**"Other" is not two workers on one key nor stale write-backs**: `other_active` 0.3–1.2 %, `other_stale` 0. The
remaining candidate is the eviction of INDIZIO entries (heuristic losses, which the replacement takes before
open entries) of keys expanded before: the registry now records those too (`evict_indizio`, `redo_indizio`),
from job 37442 on. If confirmed, "other" is also redone work caused by the full table, and the upper bound is the
measure.

## 8. Dose-response on closures (declared before its job)

The user's refinement: on hard exits what matters is not the share of redone work but the loss of entries that
were needed to close (pn/dn estimates lost, the search restarting or turning elsewhere), an indirect damage the
redo share does not measure. Test: the same code, team (28 cores, one socket) and cap (6 G), changing only the
table's capacity, 4 runs per exit on SAB_21_22_178 and GNB_19_20_134, registry on (`_privati/plan3.txt`).
**Size**: 320 GiB does not fit a 440 GB job (table 344 GB + the team archive's 70 GB allocation at 6 G + other
anonymous memory + DB pages ≈ 450 GB, from the peaks of job 37437); the largest that fits with margin is
**256 GiB** (6.9 G entries, ≈ 380–400 GB). At 2 fresh inserts per expansion it is nominally full at ≈ 3.4 G, so
these runs still evict in their second half, less than with 160 GiB.
**Declared now.** Reference: 48 GiB 1/14 closures, 160 GiB 5/14 (jobs 37382 and 37437).
- **Confirmation**: at least 6 of 8 closures at 256 GiB.
- **Refutation**: at most 3 of 8 closures at 256 GiB (no better than 160 GiB) while the open evictions per insert
  are clearly below 160 GiB's (≤ 0.35 against 0.45–0.50 over the run).
- 4 or 5 of 8: not decided by this size.

## 9. Dose-response: measured (job 37442, cpu05, 256 GiB, 6 G cap, one team of 28 cores)

Checks on the node: legacy `dama_solver` byte-identical to `main`'s; `prova_piccola.py` OK in release and under
ThreadSanitizer; parallel fixtures OK in release, in the measurement build with every key sampled, and under TSan
in both; `test_replay.py` OK. Every closure accepted by the unmodified verifier. Peak RSS 311–445 GB: at the
job's 440 GB request, so 256 GiB is indeed the limit on these nodes. Run D134 r2 ran at 1.9 M exp/s (node
clock 1.8 GHz for that run; cause not found); outcomes are compared at equal expansions, so it is kept.

| run | outcome | open evictions / insert | redo | other | of which after an INDIZIO eviction |
|---|---|---|---|---|---|
| D178 r1 | open 6.00 G | 0.28 | 0.017 | 0.018 | 0.015 |
| D178 r2 | open 6.00 G | 0.28 | 0.017 | 0.016 | 0.014 |
| D178 r3 | open 6.00 G | 0.27 | 0.015 | 0.017 | 0.014 |
| D178 r4 | **closed 3.92 G** | 0.13 | 0.004 | 0.007 | 0.003 |
| D134 r1 | open 6.00 G | 0.32 | 0.018 | 0.018 | 0.012 |
| D134 r2 | **closed 5.69 G** | 0.29 | 0.014 | 0.016 | 0.010 |
| D134 r3 | **closed 5.57 G** | 0.29 | 0.012 | 0.015 | 0.009 |
| D134 r4 | **closed 5.42 G** | 0.28 | 0.010 | 0.013 | 0.007 |

("other" here includes the new `redo_indizio` column; `other_active` 0.2–0.5 %, `other_stale` 0.)

**Closures within 6 G by table size** (jobs 37382, 37437, 37442; 28 cores, same code):

| exit | 48 GiB | 160 GiB | 256 GiB |
|---|---|---|---|
| SAB_21_22_178 | 1/7 | 1/7 | 1/4 |
| GNB_19_20_134 | 0/7 | 4/7 | 3/4 |
| together | 1/14 | 5/14 | 4/8 |

Open evictions per insert, over the run: 0.71–0.77 (48), 0.45–0.50 (160), 0.27–0.32 (256).

**Against §8.** 4 of 8: **not decided** by the declared rule. Read per exit (not declared, so only a lead): on
GNB_19_20_134 closures go 0/7 → 4/7 → 3/4 as the table grows (all 7 closures in the 11 big-table runs:
probability 0.010 if size did not matter); on SAB_21_22_178 they stay at one in four to seven at every size.
The direct redo share at 256 GiB is 1–2 %, so on GNB_19_20_134 the table size matters through something the redo
share does not measure — consistent with the user's refinement (lost entries that were needed to close) — while
on SAB_21_22_178 capacity is not what is missing.

**INDIZIO evictions.** Most of the "other" class is redo after the eviction of an INDIZIO entry of a key
expanded before (here 0.3–1.5 % of the expansions out of 0.7–1.8 %): heuristic losses are replaced before any open
entry, and when one goes the position is searched again. So "other" is redone work of the full table too, and the
measure at 48 GiB is redo + other: 16–18 % over a 6 G run, about 30 % (178) and 42 % (W18) over the last 5 G of a
21 G run.

## 10. Left open

- Whether the GNB_19_20_134 effect holds with more runs, and what is lost there (which entries, how far up the
  tree): a per-key comparison of the closing and non-closing runs at the same expansions.
- Replacement order: INDIZIO entries go before open ones; whether keeping expanded INDIZIO entries (or the
  expanded open ones) at 48 GiB brings GNB_19_20_134's closures near the big table's. Not built here.

## 11. The 96 GiB row (declared before its job)

96 GiB is the size that fits a normal 200 GB job with a 26-core team, and the size with which the two open White
exits closed this morning in 15-minute attempts. Same exits, 6 G cap, one team of 28 cores per socket, the two
exits side by side, 4 runs each (`_privati/plan4.txt`), registry on. Reported: closures, expansions at the close,
open and INDIZIO evictions per insert, redo + other.
**Declared now** (8 runs; references 48 GiB 1/14, 160 GiB 5/14, 256 GiB 4/8):
- **like the big tables**: 3 or more closures of 8;
- **like 48 GiB**: at most 1 of 8;
- 2 of 8: in between, not placed.
Per exit, as a lead only: GNB_19_20_134 (48: 0/7, 160: 4/7, 256: 3/4) — 2 or more of 4 counts as "big-table like".

**Measured (job 37473, cpu05).** Checks: legacy `dama_solver` byte-identical; `prova_piccola.py`, fixtures
(release; measurement build with every key sampled), `test_replay.py` OK. The one closure accepted by the
unmodified verifier.

| run | exit | outcome | open ev. / insert | terminal ev. / insert | redo + other (of which after INDIZIO) | peak RSS |
|---|---|---|---|---|---|---|
| T96_1 L0 | 178 | **closed 4.35 G** | 0.54 | 0.07 | 0.044 + 0.032 = 0.076 (0.029) | 139 GB |
| T96_2 L1 | 178 | open 6.00 G | 0.63 | 0.08 | 0.065 + 0.043 = 0.108 (0.040) | 204 GB |
| T96_3 L0 | 178 | open 6.00 G | 0.62 | 0.08 | 0.072 + 0.048 = 0.120 (0.046) | 202 GB |
| T96_4 L1 | 178 | open 6.00 G | 0.63 | 0.08 | 0.060 + 0.042 = 0.103 (0.039) | 207 GB |
| T96_1 L1 | 134 | open 6.00 G | 0.65 | 0.08 | 0.064 + 0.040 = 0.104 (0.033) | 212 GB |
| T96_2 L0 | 134 | open 6.00 G | 0.65 | 0.08 | 0.064 + 0.041 = 0.106 (0.034) | 212 GB |
| T96_3 L1 | 134 | open 6.00 G | 0.65 | 0.08 | 0.069 + 0.042 = 0.111 (0.035) | 214 GB |
| T96_4 L0 | 134 | open 6.00 G | 0.65 | 0.08 | 0.073 + 0.044 = 0.117 (0.038) | 212 GB |

Closures within 6 G by size, both exits: **48 GiB 1/14, 96 GiB 1/8, 160 GiB 5/14, 256 GiB 4/8**; GNB_19_20_134
alone 0/7, **0/4**, 4/7, 3/4. Open evictions per insert 0.75–0.77, 0.62–0.65, 0.40–0.50, 0.13–0.32; redo + other
0.16–0.18, 0.08–0.12, 0.04–0.07, 0.01–0.04.
**Against the declared reading: 1 of 8, "like 48 GiB"**; GNB_19_20_134 0 of 4, also like 48. The step is between
96 and 160 GiB. Peak RSS at 6 G was 202–214 GB in a 28-core team with the 48 GiB archive budget, above a normal
200 GB job (the campaign's 155 GB at 6.3 G had a smaller archive).

## 12. A replacement that keeps expanded entries (lever `DAMA_SATURA_RIMPIAZZO=1`, off by default)

**Rule.** In `TT::insert_record` (parallel table only), the open and INDIZIO entries of positions already expanded
(ESPANSO) become a last class, evicted only when the bucket holds nothing else (oldest revision first) — as long as
they fill at most half the bucket (2 of 4 slots). With 3 or 4 of them they compete as today. Without that cap a
tiny table filled with expanded entries and every new child was evicted at once (lattice check: redo 65 %); with it
the lattice check matches the lever off. The parallel table holds no work count (its `lavoro` field is a
revision), so the ESPANSO mark stands for "work under it": the registry puts nearly all the lost work on evictions
of expanded keys (open, and INDIZIO since §9). Off, the order and every counter are as before.

**Design** (`_privati/plan5.txt`): SAB_21_22_178 and GNB_19_20_134 at 48 and 96 GiB, 6 G cap, the same exit on both
sockets, lever on in one team and off in the other (sides alternate), 4 pairs per exit and size: 16 pairs.
Then SAB_21_22_117 (48 GiB, to its close, on against off) and L20 under ThreadSanitizer with the lever on.

**Declared now.** Expected if the lost expanded entries are what blocks the close: with the lever on, redo + other
falls by at least a third at 48 GiB (from 0.16–0.18), open evictions of expanded keys fall, and closures rise
toward the big tables', mainly on GNB_19_20_134.
- **Helps**: lever-on runs close at least 3 more of the 16 than lever-off runs, and redo + other falls by a third.
- **Does not help**: lever-on closures at most 1 more than lever-off.
- 2 more: not decided.
- **Harm check**: SAB_21_22_117 lever-on closes as often as off (3 runs each) and its median expansions to close
  are not more than 20 % higher; L20 closes under TSan with a valid certificate; fixtures and `test_replay.py`
  green under TSan with the lever on; legacy `dama_solver` identical.

**Measured (job 37477, cpu05; measurement build, registry on).** Checks: legacy `dama_solver` byte-identical;
`prova_piccola.py` OK with the lever off and on (release) and off under TSan; parallel fixtures OK in release with
the lever off and on, and under TSan with the lever off (the TSan pass with the lever on was missing from the
script: it runs in the next job); `test_replay.py` OK. Every closure accepted by the unmodified verifier (root
certificates of these runs were not kept: the driver keeps them from the next job on).

| exit, table | lever off: closures (expansions) | lever on: closures (expansions) | redo + other, off → on (runs that did not close) |
|---|---|---|---|
| 178, 48 GiB | 1/4 (3.82 G) | 1/4 (3.85 G) | 0.16–0.21 → 0.10–0.11 |
| 134, 48 GiB | 0/4 | **2/4** (3.81, 4.87 G) | 0.17–0.19 → 0.09–0.10 |
| 178, 96 GiB | 1/4 (2.88 G) | **2/4** (4.20, 5.41 G) | 0.07–0.13 → 0.05 |
| 134, 96 GiB | 0/4 | **4/4** (3.07, 4.60, 4.66, 5.44 G) | 0.12 → (all closed: 0.01–0.04) |
| all | **2/16** | **9/16** | |

Open evictions per insert hardly change (the lever chooses *which* open entry goes, not how many); the
evictions of expanded keys and the redo fall: redo + other at 48 GiB about halves. Rate with the lever on 2–3 %
lower (7.2–7.8 against 7.5–8.2 M exp/s).
**Against the declaration: helps** (9 against 2 of 16, 7 more; redo + other down by about 45 % at 48 GiB).
GNB_19_20_134 goes from 0/8 to 6/8; with the lever 96 GiB closes it 4 of 4, like 160 and 256 GiB without it
(4/7, 3/4). SAB_21_22_178 moves little (2/8 → 3/8). Pending: the harm check (§12) and a fifth pair at 48 GiB.

**Counters per cell** (medians of 4 runs; "expanded-open ev./exp" = evictions of open entries of expanded sampled
keys per sampled expansion; every table was full by the end, 98–100 % from the trace):

| exit, table, lever | closed | open ev. / insert | expanded-open ev. / exp | INDIZIO ev. / exp | redo + other | first |
|---|---|---|---|---|---|---|
| 134, 48, off | 0/4 | 0.77 | 0.444 | 0.101 | 0.181 | 0.451 |
| 134, 48, on | 2/4 | 0.77 | 0.328 | 0.080 | 0.078 | 0.533 |
| 134, 96, off | 0/4 | 0.65 | 0.339 | 0.098 | 0.119 | 0.512 |
| 134, 96, on | 4/4 | 0.61 | 0.157 | 0.061 | 0.030 | 0.579 |
| 178, 48, off | 1/4 | 0.76 | 0.430 | 0.095 | 0.164 | 0.463 |
| 178, 48, on | 1/4 | 0.77 | 0.332 | 0.088 | 0.101 | 0.510 |
| 178, 96, off | 1/4 | 0.62 | 0.312 | 0.091 | 0.086 | 0.536 |
| 178, 96, on | 2/4 | 0.63 | 0.179 | 0.074 | 0.047 | 0.560 |

**Reading.** The lever does not change how many open entries go (0.61–0.77 per insert either way, the table is
full either way); it changes which: evictions of expanded keys fall by a quarter at 48 GiB and by half at 96, and
redo + other falls by 40–75 %. On GNB_19_20_134 that is enough to close (0/8 → 6/8): the lost expanded entries are
what kept it open, in line with the user's refinement. SAB_21_22_178 has less to recover (lower redo with the
lever off, 0.09 at 96 GiB) and closes rarely at every table size without the lever (1/7, 1/8, 1/7, 1/4): what is
missing there is not table but, as the Kingsrow-line runs suggest (closed at 2.6 G with a Kingsrow root line at
48 GiB, branch `opus/gara-mosse`), the choice of the root line.

**With the Kingsrow lines** (`opus/gara-mosse`, `DAMA_GARA_KR`): the two branches touch three common files
(`parallel.cpp`, `parallel.hpp`, `search.cpp`); a trial merge (`git merge-tree`, nothing written to either
branch) applies automatically except one hunk of `parallel.hpp`, where both add declarations at the same place
(`sat_expand` here, `root_numbers` / `line_numbers` there): keep both. The lever acts only in `TT::insert_record`
and is read from the environment, the root lines only in the root scheduling: they can be switched on together.

**Harm check and fifth pairs (job 37508, cpu05).** Checks: legacy `dama_solver` identical; fixtures in release
with the lever off and on, under TSan with the lever off and **on**, with the registry on (every key);
`prova_piccola.py` in release and TSan, lever off and on; `test_replay.py`; **L20 under TSan with the lever on:
NON_PERDE, self-check OK, `VALIDO`, no TSan report**. All OK.

| run | lever off | lever on |
|---|---|---|
| SAB_21_22_117, 48 GiB (to the close) | 3/3: 0.42, 0.46, 0.57 G | 3/3: 0.37, 0.57, 0.74 G |
| SAB_21_22_178, 48 GiB, fifth pair | open 6.00 G | **closed 5.28 G** (certificate kept) |
| GNB_19_20_134, 48 GiB, fifth pair | open 6.00 G | open 6.00 G |

SAB_21_22_117 closes in under 0.8 G with the table barely full (open evictions per insert 0.04–0.20), where the
lever hardly acts. Median expansions to close: 0.46 G off, 0.57 G on (+24 %): **above the declared 20 %**, with
three runs each and overlapping ranges (0.42–0.57 against 0.37–0.74). Not passed as declared; not decided either.
**Declared before more runs** (never run): ten more pairs (`_privati/plan7.txt`); with all 13 pairs pooled, the check passes
if every run closes and the lever-on median of expansions to close is at most 1.2 times the lever-off median.
Tally of the lever at 48 and 96 GiB with the fifth pairs: **on 10/18, off 2/18**.

**Outcome of the harm check on SAB_21_22_117:** the declared criterion (lever-on median at most 1.2 times the
lever-off median) was **not met**: ratio 1.24 (0.57 against 0.46 G), 3 runs per side, overlapping ranges. The user
accepted this result on 2026-11-20 without further runs; the ten extra pairs were not launched. The root
certificates of these 117 runs were deleted from `/work` (0.95 GB); the one of the SAB_21_22_178 closure with the
lever (R48_178_5, 5.28 G) is kept in `/work/<user>/dama/sol/satura/out/37508/certificati/`.
