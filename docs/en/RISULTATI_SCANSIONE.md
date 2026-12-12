> English translation of docs/RISULTATI_SCANSIONE.md as of commit c3577c1. The Italian original is the authoritative text.

# Results of the coherence scan

Specification: `docs/SCANSIONE.md`. Per-slice reports (outside the repository): `third_party/kingsrow_italian/scansione/fetta_<n>_<wmwkbmbk>.txt`.

Status (updated on 2026-11-13): 2–5 pieces complete; **6 pieces complete** (70 slices: 50 done on the PC, 20 on the cluster); **7 pieces partial** (47 slices out of 76, cluster); 8 pieces: 1 slice out of 73 (cluster). Copies of the cluster reports: `/work/<user>/dama/scan/rapporti/` (2–8 pieces; `third_party/kingsrow_italian/scansione/` holds the 2–5 and the 50 local 6-piece slices). All existing reports are from the **reference engine** (two executables, below); the fast engine (`SCANSIONE_VELOCE.md`) reproduces them field by field: on every 2–6-piece slice and on the 47 7-piece ones, scanning in full and also deriving half of the reports with colour symmetry (SCANSIONE 1.7; job 36495 on the cluster, 0 differing reports).

## Identity

| | |
|---|---|
| database | `kingsrow2 7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d` (2–8-piece files, `third_party/kingsrow_italian/db_2_8/dati/app`; CRC and decoding verified, FORMATO_EGDB 0.1) |
| tool | `dama_verify-scansione 1` |
| rules | `8bfb2ad7…` (digest of `docs/REGOLE.md` embedded in the executable; `regole` field of the reports, the same in all) |

### Two executables, two machines

The reports come from **two executables** compiled from the same sources of `verify/` (the scan did not change between the two compilations; the only later changes to the local copy are a comment in `cert.hpp` and the thread count of a test, which do not enter the executable: the local recompilation gives the same digest again).

| part | executable (SHA-256) | compiler | machine | threads |
|---|---|---|---|---|
| 2–5 pieces (85 slices), 6 pieces (50 slices) | `762df0e0298ad1bd96e6b9ca583e9fef570594d8b2519db7a49fe52320fc33d4` (frozen copy in `~/dama-build/scan-bin/dama_verify`) | g++ 15.2, Release, WSL 2 | development PC: Intel i5-8350U, 4 cores / 8 threads, 7 GB; database on `/mnt/c` | 8 |
| 6 pieces (20 remaining slices), 7 pieces (47 slices), 8 pieces (1 slice) | `df5df2fcb97fc338520455a72e7eb1162e86a20cf865ff8b19eaaad3ad92f937` (full digest: `eseguibile` field of the reports) | g++ 13.3, on the cluster | node of the cluster | 28 |

The summary therefore requires `--accetta-eseguibili-diversi` (SCANSIONE 5.3), which removes a single check: that all reports cite the same executable. All the others remain: same tool, same rules, same database, every slice present, intact, `COMPLETA` ("complete"), correct count, no index error, no violation. The summary lists both executables anyway (one `eseguibile` line each).

What this weakens: the trusted base of the result becomes "the sources of `verify/` compiled by **two** compilers", instead of one. A compilation error (or a compiler-dependent difference of behaviour, for example undefined behaviour) affecting only one of the two would affect only the slices done with that one, and would not show up as an inconsistency between the reports. What it does not weaken: the statement and proof of SCANSIONE 1.5 do not depend on who computed each slice, but only on every slice having been checked with the same generator, the same predicate and the same database; the sources are the same, and the two executables pass the same tests (`ctest` of `verify/`). To reduce the residual risk: repeat on the cluster some slices already done locally and compare the reports (they must coincide in all fields except `eseguibile`, `thread`, `secondi` and `espansioni_*`).

## Outcome by number of pieces

Positions = valid positions enumerated, both sides to move, all slices with 1–5 pieces per colour (non-normalized orientations). Every slice present has `conteggio OK` (positions enumerated = size of the database slice for each side to move) and `errori_indice 0`.

| pieces | slices | positions | valid leaves | labels "W does not lose" | labels "B does not lose" | violations W / B | discrepancies (normative R4) | discrepancies (alternative R4) | positions with different moves in the two readings of R4 | outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 4 | 6 976 | 6 390 | 5 219 | 5 219 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 2` |
| 3 | 12 | 392 064 | 330 666 | 175 835 | 175 835 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 3` |
| 4 | 25 | 12 418 632 | 9 353 092 | 6 021 699 | 6 021 699 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 4` |
| 5 | 44 | 278 901 616 | 181 780 170 | 100 379 844 | 100 379 844 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 5` |
| 6, local (50 slices) | 50 | 3 612 161 684 | 1 941 875 994 | 869 974 109 | 1 583 104 565 | 0 / 0 | 0 | 0 | 544 | — |
| 6, cluster (20 slices) | 20 | 1 240 009 668 | 713 579 204 | 713 558 626 | 428 170 | 0 / 0 | 0 | 0 | 544 | — |
| 6, total | 70 | 4 852 171 352 | 2 655 455 198 | 1 583 532 735 | 1 583 532 735 | 0 / 0 | 0 | 0 | 1 088 | complete (summary to be done with `--pezzi 6`) |
| 7 (47 slices out of 76) | 47 | 36 163 363 896 | 15 410 529 241 | 4 192 522 148 | 13 911 434 312 | 0 / 0 | 0 | 5 | 33 276 | in progress |
| 8 (1 slice out of 73) | 1 | 384 348 960 | 156 814 718 | 894 950 | 156 811 792 | 0 / 0 | 0 | 0 | 0 | in progress |

Number of slices: 7 pieces (1–5 per colour): (2,5), (3,4), (4,3), (5,2) → 3·6 + 4·5 + 5·4 + 6·3 = 76; 8 pieces: (3,5), (4,4), (5,3) → 4·6 + 5·5 + 6·4 = 73.

`dama_verify scansione riepilogo --pezzi 5` prints `esito COMPLETA_FINO_A 5` ("outcome complete up to 5") and the lines `SCARICATA COERENZA kingsrow2 7a46c08f… obiettivo W pezzi_max 5` and `… obiettivo B pezzi_max 5`. By the rule of SCANSIONE 5.5 this is progress: the premise for this database will be discharged with `COMPLETA_FINO_A 8`.

The labels "W does not lose" and "B does not lose" of the 50 local 6-piece slices are not symmetric (869 974 109 against 1 583 104 565) because precisely the mirror slices with more white pieces are missing. Up to 5 pieces the two numbers coincide, as they must by colour symmetry (which the scan does not use: it is an a posteriori check).

## Details (sums over the slices)

| pieces | placements per side to move | of which invalid | no moves | excluded: capture by side to move | excluded: capture by opponent | without pieces / not covered / unknown / other | leaves V / P / S | expansion graphs | excluded nodes solved | max nodes per graph | excluded nodes drawn |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 3 968 | 480 | 16 | 360 | 210 | 0 / 0 / 0 / 0 | 1 318 / 4 048 / 1 024 | 648 | 648 | 1 | 158 |
| 3 | 238 080 | 42 048 | 1 014 | 37 996 | 22 388 | 0 / 0 / 0 / 0 | 157 916 / 21 004 / 151 746 | 52 199 | 63 053 | 12 | 15 125 |
| 4 | 8 055 040 | 1 845 724 | 30 974 | 1 916 258 | 1 118 308 | 0 / 0 / 0 / 0 | 3 464 698 / 2 690 306 / 3 198 088 | 2 275 302 | 3 250 135 | 34 | 489 449 |
| 5 | 193 320 960 | 53 870 152 | 608 574 | 61 605 158 | 34 907 714 | 0 / 0 / 0 / 0 | 83 875 886 / 18 979 518 / 78 924 766 | 63 570 373 | 107 074 215 | 116 | 22 016 332 |
| 6, local (50 slices) | — | — | 4 399 133 | 1 081 914 752 | 583 971 805 | 0 / 0 / 0 / 0 | 751 339 414 / 511 202 680 / 679 333 900 | 951 416 600 | 2 000 279 055 | 307 | 379 290 993 |
| 6, total (70) | 3 595 769 856 | 1 169 684 180 | 8 658 180 | 1 420 843 490 | 767 214 484 | 0 / 0 / 0 / 0 | 1 109 782 936 / 511 610 272 / 1 034 061 990 | 1 263 242 627 | 2 587 014 482 | 307 | 420 994 362 |
| 7 (47 slices) | 29 545 483 968 | 11 463 802 020 | 3 402 231 | 13 788 584 700 | 6 960 847 724 | 0 / 0 / 0 / 0 | 6 679 404 691 / 2 693 427 219 / 6 037 697 331 | 10 236 149 202 | 28 619 618 543 | 1 069 | 5 749 263 512 |
| 8 (1 slice) | 589 024 800 | 396 850 320 | 4 524 | 169 453 505 | 58 076 213 | 0 / 0 / 0 / 0 | 78 308 840 / 892 024 / 77 613 854 | 134 018 782 | 345 502 221 | 438 | 59 844 171 |

Up to 6 pieces the labels "W does not lose" and "B does not lose" coincide again (1 583 532 735 each), as colour symmetry requires now that all mirror slices are there. At 7 pieces they do not, because 29 slices are missing (largely the mirrors of those done).

The 5 discrepancies of the **alternative** reading of R4 at 7 pieces (zero with the normative one) are consistent with the closure of R4 (below): the database follows the normative reading, and the alternative reading sometimes contradicts it.

Observations:

- No position of these slices is "not covered" or "unknown", either as a candidate leaf or inside the expansions (`non_coperti 0`): consistent with FORMATO_EGDB 0.1 (up to 8 pieces both colours stored, no unknown value).
- The expansion graphs are small (at most 116 excluded nodes at 5 pieces, 307 at 6); the limit of 2 000 000 was never close.
- There are excluded nodes whose exact value is a draw (cycles of quiet moves between positions with a threatened capture, or draws reached through the excluded ones): the greatest fixed point is really needed.
- The expansion counters (graphs, nodes) depend on the shared memory and on the number of threads; all other numbers do not.

## Speed

Development PC, 8 threads (4 physical cores with hyperthreading), alternative R4 diagnostic included (about a third of the work of phase 2).

| pieces | machine | seconds (sum over slices) | positions / s / thread |
|---|---|---|---|
| 4 | PC, 8 threads | 63 | 24 640 |
| 5 | PC, 8 threads | 1 578 | 22 092 |
| 6 (50 slices) | PC, 8 threads | 36 088 | 12 511 |
| 6 (20 slices) | cluster, 28 threads, reference | 824 | ≈ 54 000 |
| 7 (47 slices) | cluster, 28 threads, reference | 31 426 | ≈ 41 000 |
| 8 (1 slice) | cluster, 28 threads, reference | 227 | ≈ 60 000 |

Fast engine on the cluster (28 threads): `SCANSIONE_VELOCE.md` 11.

With a single thread slice 1111 (4 pieces) runs at 49 000 positions/s: with 8 threads about 23 000 per thread, that is 3,6–3,8 times a single thread on 4 physical cores. The cost per position is dominated by the classification (move generation, two capture searches, one database read: about 3 µs for the read alone, FORMATO 5.3, linear scan of the block) and by the generation of the successors of the leaves in the two readings of R4. At 6 pieces the speed per thread drops (larger expansion graphs, per-thread memories under more pressure, slice tables of about 1 GB out of cache).

## Memory required at 7 and 8 pieces (SCANSIONE 4.4)

Each slice holds 6 tables of one byte per placement (2 for classification, 2 for solved nodes, 2 for solved nodes for the alternative R4; 4 with `--senza-r4`), with placements = C(32, n) · n!/(wm! wk! bm! bk!):

| pieces | largest slice | placements | table memory (6 / 4 tables) |
|---|---|---|---|
| 6 | e.g. 1122 | 906 192 · 180 = 163 117 440 | 1,0 / 0,65 GB |
| 7 | e.g. 2221 | 3 365 856 · 630 = 2 120 489 280 | 12,7 / 8,5 GB |
| 8 | e.g. 2222 | 10 518 300 · 2 520 = 26 506 116 000 | 159 / 106 GB |

Slices with fewer piece types are much smaller (for example 8 pieces 4040: 10 518 300 · 70). If allocation fails the slice is `FALLITA` ("failed") with "memoria insufficiente" (insufficient memory), without partial results. The largest 8-piece slices therefore require a node with a lot of memory, or the division of the slice foreseen in SCANSIONE 4.4 (change not made: it would change the executable).

## R4: which reading Kingsrow uses

Untrusted diagnostic of SCANSIONE 6.

| pieces | positions with different moves in the two readings | discrepancies, normative R4 | discrepancies, alternative R4 |
|---|---|---|---|
| 2 | 0 | 0 | 0 |
| 3 | 0 | 0 | 0 |
| 4 | 0 | 0 | 0 |
| 5 | 0 | 0 | 0 |
| 6, local (50 slices) | 544 (slices 0114: 64, 0123: 160, 0213: 192, 0222: 128) | 0 | 0 |
| 6, total | 1 088 | 0 | 0 |
| 7 (47 slices) | 33 276 | 0 | 5 |
| 8 (1 slice) | 0 | 0 | 0 |

Up to 5 pieces no position has different sets of moves in the two readings: the data cannot distinguish them. At 6 pieces differences appear (first positions: `W:WK2:BK5,K6,K7,13,K14`, `W:WK3:BK5,K6,K7,K14,15`; list in the reports, `r4_diversa` lines), always with the white king capturing three black pieces of which two are kings; but in the 50 scanned slices **both** readings give zero discrepancies: the extra moves of the alternative reading lead to positions of the same value, or the positions in which the readings differ are not met starting from a valid leaf.

~~Provisional conclusion: with the data up to 5 pieces, and with 50 of the 70 6-piece slices, it cannot be said which reading of R4 Kingsrow uses.~~ (superseded, below)

**R4 is closed (2026-11-13).** The perft program of Ed Gilbert (the author of Kingsrow) gives **1 move** in the position `W:WK30:B10,K12,K18,20,K26,K27` (REGOLE E8), that is the move of the normative reading (the alternative reading would admit 2): Kingsrow uses the normative reading, the same as `verify/`. This is consistent with the scan data: zero discrepancies with the normative reading in all scanned slices. The `--r4-alternativa` diagnostic remains available but is off unless requested (SCANSIONE 6); with the diagnostic off the fields `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4` of the reports are 0 and say nothing about the alternative reading. The R4 columns of the tables in this document report the reports made with the diagnostic on (the reference as it ran until 2026-11-13).

Verification of the alternative implementation: on the real database `scansione dettaglio W:WK30:B10,K12,K18,20,K26,K27` (E8) prints `mosse_normativa 1` (`B:WK5:BK12,20,K27`, leaf V) and `mosse_alternativa 2` (additionally `B:WK7:B10,K18,K26`, leaf V).

## Errors found during the work

- **Race on the shared memory** (fixed before all the runs reported here): with 8 threads, a 4-piece slice gave 3 W violations, 2 B and 3 discrepancies, with 1 thread none. Cause: an excluded node recorded by another thread between the first lookup of the memory and the construction of the graph became terminal and was returned as "lost for both". Fixed (SCANSIONE 2.4), covered by a test that fails without the fix. It shows why a violation must always be rechecked (`scansione dettaglio`, one thread) before attributing it to the database.
- The preliminary runs of 2–4 pieces with an earlier executable (per-thread memory, without the race) had given the same counts; their reports were replaced by those of the frozen executable.

## Status of the 6-piece scan

*Update (2026-11-13): the 20 cluster slices are complete; the 6 pieces are complete (70 slices, no violation, no normative discrepancy). What follows is the history.*

The local run (8 threads) was stopped on purpose by the coordinator during slice 2211, after 50 complete slices, to move the rest to the cluster. The slice in progress left no report (no `.tmp` file); the others are intact.

- **Complete locally (50, `wmwkbmbk`):** 0105 0114 0123 0132 0141 0150 0204 0213 0222 0231 0240 0303 0312 0321 0330 1005 1014 1023 1032 1041 1050 1104 1113 1122 1131 1140 1203 1212 1221 1230 2004 2013 2022 2031 2040 2103 2112 2121 2130 2220 3003 3012 3021 3030 3102 3111 3120 4002 4011 4020.
- **On the cluster (20):** 2211 2202 1320 1311 1302 0420 0411 0402 5010 5001 4110 4101 3210 3201 2310 2301 1410 1401 0510 0501.

## How to resume and compose

A slice is the unit of resumption: relaunching the same command skips the slices already complete with the same tool, rules, database and executable (with `--accetta-eseguibili-diversi` also with a different executable).

```sh
D=<cartella di kingsrow_italian>
dama_verify scansione esegui --db kingsrow2 "$D/db_2_8/dati/app" --uscita "$D/scansione" \
    --pezzi 6-8 --thread <t> --accetta-eseguibili-diversi
dama_verify scansione riepilogo --uscita "$D/scansione" --pezzi 8 --accetta-eseguibili-diversi
```

Discharge of the premise for database `7a46c08f…`: summary `--pezzi 8` with `esito COMPLETA_FINO_A 8` (SCANSIONE 5.5).

*Update (2026-11-13).* For 7–10 pieces resumption is by **unit** (`esegui --unita`, SCANSIONE 5.2) and several processes can work on the same folder; the campaign commands are in `SCANSIONE_VELOCE.md` 12. The new reports will come from a third executable (fast engine): the summary will still require `--accetta-eseguibili-diversi`, and with `--simmetria` also `--accetta-derivate`.

## Complete scan from 2 to 8 pieces on the complete database (14 November 2026)

Run on the cluster (node cpu05, two 28-thread jobs) with the fast engine in complete mode, without symmetry and without the R4 diagnostic, on the complete database (manifest `98caf23f…c985`), starting again from 2 pieces. Single executable: `a59287d470ce85ab95dbfa1b2f55d457eb8faafda7a3e6e479662861c69d06ec` (sources of commit `0cc0683`, g++ 13.3, `DAMA_ARCH=x86-64-v2`).

Outcome of `scansione riepilogo --pezzi 8` (full output in `misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`): **304 slices out of 304 complete, 0 violations, 0 discrepancies, `esito COMPLETA_FINO_A 8`**; coherence premise discharged for both goals up to 8 pieces.

| Pieces | Slices | Positions | Leaves | Labels «does not lose» (W = B) | Violations |
|---|---|---|---|---|---|
| 2 | 4 | 6.976 | 6.390 | 5.219 | 0 |
| 3 | 12 | 392.064 | 330.666 | 175.835 | 0 |
| 4 | 25 | 12.418.632 | 9.353.092 | 6.021.699 | 0 |
| 5 | 44 | 278.901.616 | 181.780.170 | 100.379.844 | 0 |
| 6 | 70 | 4.852.171.352 | 2.655.455.198 | 1.583.532.735 | 0 |
| 7 | 76 | 60.920.419.440 | 25.895.514.800 | 14.667.932.547 | 0 |
| 8 | 73 | 578.721.982.242 | 185.239.685.168 | 113.100.097.745 | 0 |

The 304 reports are kept in `third_party/kingsrow_italian/scansione_db10/` (outside the repository) and on the cluster in `/work/<user>/dama/scan/campagna/db10`; the SHA-256 digest of their concatenation in name order is in `misure/2026-11-14_scansione_2_8_completa/`. At 9 and 10 pieces coherence is not verified (DESIGN.md, 8 quater).
