# Database leaves at 9 and 10 pieces used by the proofs: definition, count, support study, solver on the sample

DESIGN.md 8 quater, point 2: verify at 9–10 pieces only what the proofs use, by supporting every used 9/10-piece
database leaf with a certificate that continues inside the 9–10-piece zone, guided by the labels, down to positions
with at most 8 pieces (where coherence is discharged: COHERENCE_SCAN_RESULTS.md, 304 slices, 0 violations). This note
measures that set for White. Black: same command once `campagnaB/finale` exists (§7). §5 proves the sampled leaves with the solver and the 2–8 database only. Nothing here is part of the
trusted base and nothing in `verify/`, `egdb_raw/`, `core/`, `ref/`, `docs/REGOLE.md` was changed.

## 1. Definition: which positions the proof reads from the database

From the checker (`verify/src/cert_check.cpp`, `Checker::check_record`, case `Genre::Foglia`, lines 343–362; oracle
`DamaInstance::leaf`, `verify/src/cert_dama.cpp` lines 129–171; CERTIFICATE_SPEC 2.2, 3.3, 3.4):

- The database is read **only** for a record of genre `foglia` whose node has moves: `succ(q)` is generated first
  (line 345); if empty, the rule decides and the database is not consulted (lines 346–350: accepted for Y to move in
  NON_PERDE, `E_X_SENZA_MOSSE` for X). Records `scelta` and `tutte` never read the database; exits read nothing (they
  point to a record of another certificate, which is checked there).
- For a `foglia` with moves, `leaf(q)` (line 352) answers FOGLIA only if: the side to move has no capture, the other
  side would have no capture with the move flipped, both sides have pieces, the material and side to move are stored
  (each side 1–5 pieces), the stored value is known (steps 2–6 of CERTIFICATE_SPEC 3.3). Anything else is
  `E_FOGLIA_FUORI_DOMINIO`: such positions (**excluded**: capture pending for either side, a side without pieces, not
  stored) can never be leaves and are expanded in the certificate with `scelta`/`tutte`.
- Label requirement, NON_PERDE for G_X (line 355, CERTIFICATE_SPEC 1.4): `non_perde_X(q)` — X to move: V or P; Y to move:
  P or S. Each such record adds `PREMESSA COERENZA kingsrow2 <h> obiettivo X` (line 356).
- PERDE certificates (allowed in a NON_PERDE closure only as PERDE for G_Y, lines 226–234) would need `perde_X` and a
  certified loss (lines 358–360); Kingsrow never certifies (`cert_kingsrow2.cpp` line 46, CERTIFICATE_SPEC D6), so a VALIDO
  closure has no database leaf in a PERDE certificate.
- Every record of every certificate of the closure is checked, reachable from the root or not (CERTIFICATE_SPEC 2.5): a
  database leaf in an unreachable record is still relied on by the verdict.

So "a 9/10-piece database leaf used by the proof" = a position q with 9 or 10 pieces such that some certificate of the
closure of the principal has the record `foglia q` and `succ(q) ≠ ∅`; the label relied on is `non_perde_X(q)`, X the
goal (W for the White proof). The same reliance arises in these ways, all counted by the tool:

| way | counted as |
|---|---|
| `foglia q` with moves, in the certificate where the position is first met | a database-leaf record |
| the same `foglia q` in several certificates (jobs that met the same position) | several records, **one** distinct position |
| `foglia q` in one certificate and `scelta`/`tutte` q in another | still a used leaf (the `foglia` record is checked) — reported as "also expanded elsewhere" |
| excluded positions (capture pending etc.) expanded with `scelta`/`tutte` until leaves | the leaves below are ordinary database-leaf records; the excluded positions themselves read nothing |
| `foglia q` without moves (Y to move) | no database read (the rule); counted apart |
| unreachable records | counted like the others (the checker checks them) |

## 2. The tool: `tools/foglie_db/`

`foglie_db` (C++, `CMakeLists.txt` links `verify/` and `egdb_raw/` as libraries, unmodified, like
`tools/confronto_gilbert/`). Nothing is re-implemented: certificate parsing is `cert::open_binary_certificate` /
`make_text_certificate` with `read_header` + `read_body` (the checker's complete read with every block hash), records
come from `record_at`, `succ(q)` and `foglia(q)` from `cert::make_dama_instance` over `cert::open_kingsrow2` (the
checker's instance and adapter). Since the parsing is the checker's own, the cross-check of record counts against a
re-implementation was not needed; the record counts of every file are in `per_certificato.tsv`.

### 2.1 `foglie_db conta`

1. Package = the files of `--pacchetto` plus the principal; content hashes as the checker (`file_content_hash`).
2. Closure as phase 1 of CERTIFICATE_SPEC 7.1: breadth-first from the principal, references resolved by hash (or `nome`),
   each certificate read once; files of the package outside the closure are reported, not counted.
3. Each certificate of the closure (in parallel, one dama instance per thread over a shared database reader): for every
   record by genre and piece count; for a `foglia` record: successors; if none, a rule leaf; otherwise `leaf(q)`:
   counted by (pieces, material bm bk wm wk, side to move, value). Would-be checker rejections (out of domain, label
   not supporting, header database or rules different from the loaded ones) are counted (they must be 0).
4. Distinct positions: each certificate writes its database leaves (all piece counts) and its 9/10-piece `scelta`/
   `tutte`/rule-leaf records to a run file in the job's scratch; records of a binary certificate are in strictly
   increasing key order, so every run is sorted (text runs are sorted in memory). A k-way merge (fan-in 400, with
   intermediate merges above that) gives each distinct key once with the OR of its tags and the number of leaf records
   (multiplicity). **Duplicates across the 2,098 files are removed exactly by this merge**; two different values for
   one position would be flagged (`distinte_conflitti_di_valore`).
5. Outputs: `conta.txt` (totals by type/goal and piece count, records and distinct leaves per piece count, multiplicity
   of the 9/10-piece leaves, leaves also expanded elsewhere), `fette.tsv` (per slice, side, value: records, distinct),
   `per_certificato.tsv`, the sorted file of distinct 9/10-piece leaves (scratch only), and a uniform sample without
   replacement of the distinct 9- and 10-piece leaves (bottom-k of a fixed 64-bit hash of the key, seed 20261122).

### 2.2 `foglie_db sostegno`

For each sampled leaf q (goal X, threshold N = 8), the closure that a supporting NON_PERDE certificate rooted at q
needs:

- a node with more than N pieces, or an excluded node with at most N pieces, is expanded: X to move keeps **one**
  successor s with `ok_X(s)`, Y to move needs `ok_X(s)` for **every** s. `ok_X` is that of COHERENCE_SCAN 1.4: Y without
  moves; a valid leaf labelled `non_perde_X`; an excluded position with NL_X, computed by `scan::Expander` (greatest
  fixed point over the excluded component, COHERENCE_SCAN 2.3);
- a valid leaf with at most N pieces, or Y to move without moves, is terminal (discharged by the 2–8 scan, or the rule);
- X's choice (no search): a terminal first (Y without moves, then a leaf ≤ N), then a node already in the closure, then
  fewer pieces, valid leaves before excluded positions, then key order;
- every valid leaf above N in the closure is also checked with `scan::check_leaf` (the scan's per-leaf check): a
  violation for X is a label not preserved (an incoherence) and stops the walk with the position; the scan's
  diagnostic (stored value ≠ value recomputed from the successors) is counted;
- caps per walk: positions above N (`--max-nodi`), seconds (`--secondi`), nodes of one excluded component
  (`--max-espansione`, 2·10^7); a capped walk is reported as censored with what it reached.

Outputs per walk: positions above N (valid leaves / excluded), excluded positions ≤ N expanded, terminals, how many of
its valid leaves above N are themselves used leaves, depth, seconds. The union of the closures is a merge of their
sorted node lists (distinct vs sum). With `--certificati` each complete walk is also written as a text certificate
(`scelta`/`tutte` above N and on excluded nodes, `foglia` at the terminal leaves); the job checks some of them with the
unmodified `dama_verify cert` and counts their database leaves with `conta` (none may have 9–10 pieces).

### 2.3 Tests (`tools/foglie_db/prove/prove.sh`, run inside the cluster jobs)

- `genera.py`: a package built from positions found with the trusted generator (seeded): principal in text (root 10
  pieces, a 9-piece position that is a leaf in one certificate and `scelta` in the other, an unreachable 10-piece leaf
  repeated in a second certificate, a 6-piece leaf, a rule leaf, an exit), one binary certificate cited, one binary
  certificate in the folder **not** cited. The checker says VALIDO on it; `conta` must print exactly the expected
  totals, records/distinct per piece count, multiplicities, "also expanded" and "expanded only" counts (16 lines), the
  same with one thread and fan-in 2.
- Fake tables (R2 of CERTIFICATE_SPEC 8.3, `W:W30:BK22`): the lie "V" is reported as a violation at that position; the
  true "S" for X = B closes, and the written supporting certificate is VALIDO for the checker; a root without a
  `non_perde` label is refused.
- Real 2–8 database: 16 random men-only 6-piece positions without captures, supported down to ≤ 5 pieces for X = W
  and X = B (node cap 300,000): no violation, no error; the union with intermediate merges and 3 threads is the same;
  every complete walk written as a certificate is VALIDO for the checker and reads the database only at ≤ 5 pieces.

State of the tests (all runs on cpu03; nothing of this work runs on the PC):

- Fake-table package and fake-table support tests: **passed** in job 37713 (24 checks, `out/37713/prove.txt`). The
  same tests had passed in a local build before the rule "cluster only".
- Real 2–8 database (from `/work`), job **37716** (`job_censurate.sh`, which runs `prove.sh` first): **all 34 checks
  passed** (`out/37716/prove.txt`). (a) 3-piece leaves down to ≤ 2 pieces: every walk ended (X = W: 10 leaves,
  8–675 positions above 2 pieces; X = B: 9 leaves, 171–2,724; the other positions were not labelled "X does not
  lose"), 0 violations, and all 19 supporting certificates VALIDO for the checker with no database leaf above 2
  pieces. (b) 6-piece men-only leaves down to ≤ 5, cap 300,000: 14 of 16 walks per side reached the cap, 1 ended
  (VALIDO, no leaf above 5), 0 violations — already at 6 pieces most supports do not close quickly.
  (An earlier version of (b) as a pass/fail test, in job 37713, "failed" only because no X = B walk ended — a fault of
  the test, since rewritten.)

## 3. White: the numbers

Job **37713** on cpu03 (label `foglie-w`, 28 threads; `tools/foglie_db/job_bianco.sh`), principal
`ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt` (the `COMPOSIZIONE … VALIDO` line of
`campagna2/W/registro.log`), package `campagna2/finale` (2,098 files, 134,805,448,012 bytes), database `kingsrow2
98caf23f…c985`. `conta`: 734.8 s (read 301.7 s, merge 433.1 s; 12 min 16 s wall with start-up), 26.7 GB resident, 61 GB of
runs in the job's scratch. Executable `578c1847…641e`. Results in `/work/<user>/dama/sol/foglie-w/out/37713/conta/`;
digest of all result files in `…/37713/digest.txt`, written at the end of the job (not read yet: §4.2).

Closure: 2,098 certificates out of 2,098 files, all NON_PERDE W (no PERDE certificate), 0 unresolved references, 0
read errors. Would-be checker rejections: 0 out of domain, 0 labels not supporting, 0 different database or rules
headers; 0 value conflicts between copies of a position.

| | records |
|---|---|
| all records | 4,212,569,887 |
| `scelta` / `tutte` / `foglia` | 1,959,495,172 / 1,538,023,146 / 715,051,569 |
| `foglia` without moves (rule) | 0 |
| `foglia` = database leaf | 715,051,569 |
| exits / references | 2,097 / 2,097 (all in the principal) |

**Database leaves by piece count** (records; distinct positions over the whole closure):

| pieces | records | distinct | records per distinct |
|---|---|---|---|
| 2 | 7,051 | 640 | |
| 3 | 102,354 | 14,712 | |
| 4 | 1,194,249 | 243,688 | |
| 5 | 9,939,890 | 2,298,379 | |
| 6 | 70,516,689 | 15,810,150 | |
| 7 | 155,731,909 | 46,381,440 | |
| 8 | 202,136,664 | 81,485,783 | |
| **2–8** | 439,628,806 | 146,234,792 | 3.01 |
| **9** | **165,399,542** | **81,967,905** | 2.02 |
| **10** | **110,023,221** | **66,205,795** | 1.66 |
| **9–10** | 275,422,763 | **148,173,700** | 1.86 |

Multiplicity of the distinct 9/10-piece leaves: 9 pieces, 54,240,486 (66.2 %) in exactly one record, maximum 169
records; 10 pieces, 47,554,190 (71.8 %) in one record, maximum 167 (`conta.txt`, lines `molteplicita`).

No distinct 9/10-piece leaf is also a `scelta`/`tutte` record anywhere in the closure (0 and 0); the 9/10-piece
`scelta`/`tutte` records are 391,441,471 (9) and 411,468,608 (10) distinct positions that are never leaves — the
excluded positions (captures pending) the jobs expanded, as expected from a solver that stops at every valid leaf
(inference: their exclusion reason was not recorded).

By side to move and label (distinct; `non_perde_W`: White to move V or P, Black to move P or S):

| pieces | W to move V | W to move P | B to move P | B to move S |
|---|---|---|---|---|
| 2–8 | 85,010,439 | 12,297,649 | 4,494,634 | 44,432,070 |
| 9 | 66,496,762 | 4,013,859 | 5,737,316 | 5,719,968 |
| 10 | 16,990,314 | 25,934,504 | 13,810,952 | 9,470,025 |

Draw labels (P) are 11.9 % of the distinct 9-piece leaves and 60.0 % of the 10-piece ones.

By database slice (material `bm bk wm wk`, both sides to move; full table with side and label in `fette.tsv`, 127
rows at 9–10 pieces). The largest, distinct positions:

| 9 pieces | records | distinct | | 10 pieces | records | distinct |
|---|---|---|---|---|---|---|
| 4041 | 56,814,276 | 26,865,224 | | 5050 | 48,414,672 | 24,142,010 |
| 4050 | 51,583,869 | 19,454,420 | | 5041 | 30,892,620 | 19,891,226 |
| 3141 | 28,730,568 | 17,311,463 | | 4141 | 19,126,636 | 13,865,674 |
| 3132 | 6,173,990 | 4,681,186 | | 4150 | 7,449,254 | 4,626,798 |
| 5031 | 6,581,639 | 3,679,329 | | 4132 | 2,763,017 | 2,463,199 |
| 3150 | 6,309,621 | 3,411,402 | | 5032 | 899,919 | 762,392 |
| 4032 | 4,019,118 | 2,606,247 | | 3232 | 354,441 | 335,834 |
| 4122 | 1,215,211 | 1,059,094 | | 3241 | 48,137 | 45,424 |
| 5040 | 1,650,066 | 889,459 | | 4123 | 45,336 | 44,268 |
| 34 more slices | 2,321,184 | 2,010,081 | | 12 more slices | 29,189 | 28,970 |

43 slices occur at 9 pieces, 21 at 10.

## 4. Support study (sample)

### 4.1 Probe (job 37697, cpu03): 20 + 20 leaves, caps 2,000,000 positions / 600 s

Sample drawn from the leaves of the first 30 certificates of the closure (not the full set: a probe), uniform among
their distinct 9/10-piece leaves, X = W, threshold 8, 28 threads, 12 min 38 s, 56 GB resident.
Digest `4cf64512…426b` (`out/37697/digest.txt`).

| | 9 pieces (20) | 10 pieces (20) |
|---|---|---|
| walk ended | 11 | 1 |
| capped at 2,000,000 positions | 3 | 0 |
| capped at 600 s | 6 | 19 |
| violations (label not preserved) | **0** | **0** |
| diagnostic mismatches (stored ≠ recomputed) at the leaves met | 0 | 0 |

- Ended walks: positions above 8 pieces 2–562 (median 2: the leaf and one reply), 1–354 valid leaves above 8,
  0.2–0.4 s each. The 10-piece one: 3 positions.
- Capped walks: when stopped they had 15,290–1,970,437 positions above 8 pieces (10 pieces: 15,290–359,165 in
  600 s) and were still growing (BFS depth 15–100). They are not only draws: 6 of the 9 capped 9-piece walks start
  from a label that says White wins (V with White to move, S with Black to move); men-only roots (e.g. `W:W8,21,24,29,30:B4,9,10,15,22`) are capped too. Rates:
  10 pieces ≈ 25–600 positions per second per thread, 9 pieces up to ≈ 3,800; most of the time goes into solving
  excluded components again (`nodi_risolti` 19–56 million per walk).
- Union of the 40 walks (capped ones as far as they got): 13,855,103 distinct positions above 8 pieces against a sum
  of 15,371,508 (1,360,236 shared by ≥ 2 walks); of the 655 valid leaves above 8 in the ended walks, 14 are
  themselves used leaves.
- The 12 ended walks written as certificates (3–754 records) are all **VALIDO** for the unmodified checker with the
  full database, and `conta` finds **no** database leaf with 9–10 pieces in them.

### 4.2 Full sample (job 37713): 200 + 200 leaves, caps 1,000,000 positions / 900 s

Drawn uniformly (bottom-k of a fixed hash) from all 148,173,700 distinct 9/10-piece leaves of the closure. Sample size:
200 per stratum gives the share of walks that end (or of any yes/no property) within ±7 points (95 %), and, with 0
violations, a 95 % upper bound of 1.5 % on the share of leaves whose walk meets a violation (rule of three); it says
nothing about rarer incoherences.

Job 37713, X = W, threshold 8, 28 threads, 2 h 19 min, 83.6 GB resident. Results in `out/37713/sostegno/`
(`sostegno.txt` `ea890e28…3ad6`, `sostegno.tsv` `11753062…9088`); digest of all result files of the job
(`out/37713/digest.txt`) `b90069b8f99b8bdd8a76a32acbf7f4f1c48961c994d5957206387920bcd8a180`. ("Win" below = the label says
White wins: V with White to move or S with Black to move; "draw" = P.)

| | 9 pieces | | 10 pieces | |
|---|---|---|---|---|
| | win | draw | win | draw |
| sampled | 183 | 17 | 78 | 122 |
| walk ended | 104 | 1 | 2 | 3 |
| capped at 1,000,000 positions | 63 | 1 | 0 | 2 |
| capped at 900 s | 16 | 15 | 76 | 117 |
| violations | 0 | 0 | 0 | 0 |

- **Ended** (110): positions above 8 pieces min 2, median 38, p90 1,296, max 374,655 (mean 9,038; 6 walks above
  10^4); 9 pieces alone median 38, p90 1,555; the 5 ended 10-piece walks have 3–120. Median 54 ms per walk.
  Union of the 110 closures: 761,250 distinct positions against a sum of 994,197 (144,779 in ≥ 2 closures).
- **Capped** (290): what they had reached — 9 pieces (95): min 67,774, median 976,872, mean 798,118 positions above 8
  (most stopped by the node cap), BFS depth median 51, max 161; 10 pieces (195): min 2,047, median 145,224, mean
  201,121, max 970,981 (almost all stopped by the 900 s cap at 25–1,000 positions per second), depth median 21, max 40.
- **Union of all 400 walks** (capped ones as far as they got): 98,156,005 distinct positions above 8 pieces against a
  sum of 142,311,297; 15,401,658 positions are in ≥ 2 walks.
- **Labels checked**: every valid leaf above 8 pieces met by any walk was checked with `scan::check_leaf` —
  48,748,635 checks (not distinct across walks) — **0 violations and 0 diagnostic mismatches**; 115,930 of them are
  themselves used leaves. Excluded positions above 8 expanded: 67,285,361.
- **Checker**: 20 of the ended walks written as certificates (3–58,101 records) are all **VALIDO** for the unmodified
  `dama_verify cert` with the full database, and `conta` finds no 9/10-piece database leaf in any of them.

Estimated shares over all used leaves (95 % intervals, normal approximation): the support ends within these caps for
52 % ± 7 of the 9-piece leaves and 2.5 % (0.8–5.7 %, exact) of the 10-piece leaves; weighted by the stratum sizes
(82.0 M and 66.2 M), about 30 % of the used 9/10-piece leaves. Among 9-piece leaves the wins end in 57 % of cases,
the draws in 1 of 17.

### 4.3 What the capped walks are made of (job 37716)

The first 56 capped walks of each stratum of §4.2, run again with the same caps and with counts of the positions in
the set above 8 pieces (expanded or still in the frontier) by piece count, with a king, by BFS depth, and the
frontier left at the stop (columns `insieme_9 … profilo` of `out/37716/censurate/sostegno.tsv`). 52 min 43 s, 67.5 GB.
All 112 were capped again (35 by positions, 77 by time). Digest `bbee666b…5d2c` (`out/37716/digest.txt`).

| leaves of | positions in the sets | of which 9 pieces | 10 pieces | with ≥ 1 king | frontier at stop (mean share) |
|---|---|---|---|---|---|
| 9 pieces (56) | 48,779,029 | 48,779,029 | — | 48,635,489 (99.7 %) | 16 % |
| 10 pieces (56) | 18,719,823 | 11,835,074 (63 %) | 6,884,749 | 17,361,039 (92.7 %) | 33 % |

Growth: positions found at the last two BFS depths against the two before (two depths = one move of each side; the
depth counts alternate between X and Y nodes, so single depths are not compared):

| leaves of | still growing (ratio > 1.1) | flat (0.9–1.1) | shrinking (< 0.9) | ratios |
|---|---|---|---|---|
| 9 pieces | 46 | 8 | 2 | 0.84–2.42 |
| 10 pieces | 56 | 0 | 0 | 1.74–2.79 |

So the capped sets are king positions almost entirely; from a 10-piece leaf most of the set is already at 9 pieces
(one capture made, the second not reached); and at the stop the sets were still growing — geometrically, about ×2
per move pair, for every 10-piece walk, and for 46 of the 56 9-piece walks. Union of the 112: 49,275,295 distinct
positions above 8 against a sum of 67,498,852 (8,220,988 in ≥ 2 sets).

### 4.4 What the sample can and cannot say

- Can: the share of used leaves whose support ends quickly; the distribution of the closures that end; lower bounds
  for the others (what they had reached at the cap); the absence of violations within the sampled walks, with the
  bound above; that supporting certificates built this way are accepted by the checker and contain no 9/10-piece
  database leaf.
- Cannot: the size of the **union** over all 148 million leaves. Closures overlap (already among 40 random walks
  9 % of the nodes were shared), and the union is bounded only by the 9/10-piece positions reachable from the used
  leaves; a sample of a few hundred out of 1.5·10^8 cannot estimate the overlap. Nor can it rule out an incoherence
  outside the sampled walks.

## 5. The project's solver on the same leaves, 2–8 database only (job 37721)

The owner's idea: instead of following the 9/10-piece labels, prove each used leaf with the existing df-pn solver
whose only database is the 2–8 piece one; its certificate then reads no 9/10-piece label, is checked by the unmodified
verifier with the same 2–8 database, and nothing new is trusted. Script `tools/foglie_db/job_risolutore.sh`.

**Set-up.**

- Leaves: exactly the 400 of §4.2, in the same order (index = row of `out/37713/sostegno/sostegno.tsv`).
- Objective: **W** for every leaf. Each leaf comes from a `foglia` record of a certificate of the White closure, all of
  which are `NON_PERDE` with goal W (§3), so the label relied on is `non_perde_W` (W to move V/P, B to move P/S) and
  the claim to prove from the leaf is G_W (White does not lose).
- Solver: `dama_solver risolvi` (serial; `solver/` built in the job, `27fd13d9…`), the campaign's stage-1 mode and
  options (`--modo indizi` and the `opzioni1` of `campagna2/W/CONFIG.json`: `--lab-mobilita entrambi
  --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --lab-pezzi 3/2 --lab-pezzi-dn 3/2
  --tabella-crescente 500000 --formato binario`), one process = one thread per leaf, 26 at a time.
- Database: `--db kingsrow2 <copy of /work/<user>/dama/db_2_8/app in the job's scratch>` (cpu03 has only the
  2–10 copy on its local disk; the campaign jobs export the 2–8 folder on /work as `DAMA_EGDB_DIR` and the full one as
  `DAMA_EGDB_FULL`). The folder has the 90 files of 2–8 pieces and no `db9`/`db10` file; `egdb_raw` opens only the
  piece counts present, so a 9/10-piece position is `NON_FOGLIA(non_coperta)` (SOLVER 8.2 step 6) and no 9/10
  value can be read. Each run's `configurazione.txt` says `database kingsrow2 7a46c08f…946d` (the 2–8 manifest,
  COHERENCE_SCAN_RESULTS) with that folder (`out/37721/risolutore/configurazione_passo*.txt`); the statistics count the
  9/10-piece positions met as `non_foglia_non_coperta`.
- Budget: pass 1, `--max-secondi 60` (search) and `--max-secondi-totali 180`, `--max-espansioni 10^9` (never
  reached), table 2,048 MiB and archive 1,024 MiB: at the ≈ 500,000 expansions per second seen in the open runs,
  60 s are ≈ 3·10^7 expansions, ≈ 1.2 GB of 40-byte entries, and 26 × 3 GiB stays far below the 190 GB of the job.
  Pass 2 (the leaves not closed in pass 1): 600 s, table 2,048 MiB, archive 2,048 MiB.
- Every certificate: `dama_verify cert --richiesta <outcome> W <leaf> --db kingsrow2 <same 2–8 folder>` (the
  verifier build is `289fd71a…`, the same that checked the White closure), and `foglie_db conta` on it.

**Results** (pass 1 search wall 69 s, pass 2 611 s; digest `b7e1e55c…6bc6`, `out/37721/digest.txt`):

| | 9 pieces | | 10 pieces | |
|---|---|---|---|---|
| | win | draw | win | draw |
| leaves | 183 | 17 | 78 | 122 |
| NON_PERDE within 60 s | 183 | 17 | 78 | 117 |
| NON_PERDE within 600 s (pass 2) | — | — | — | +1 |
| not closed (budget) after 600 s | 0 | 0 | 0 | **4** |
| PERDE / PERDE_INDIZIO | 0 | 0 | 0 | 0 |
| errors | 0 | 0 | 0 | 0 |

- All 396 certificates are **VALIDO** for the unmodified verifier with the 2–8 database (395 + 1; no other verdict).
  Their database leaves (`conta`): pass 1 2:2, 3:52, 4:1,062, 5:7,772, 6:31,909, 7:99,904, 8:284,637 records; pass 2
  3:5, 4:139, 5:1,141, 6:6,113, 7:22,552, 8:72,650; **0 at 9 and 10 pieces**.
- Closed in pass 1 (395), median / p90 / max:

  | | wall s | expansions | certificate records |
  |---|---|---|---|
  | 9 pieces (200) | 0.12 / 0.13 / 10.1 | 3 / 74 / 4,436,718 | 4 / 38 / 89,057 |
  | 10 pieces (195) | 0.14 / 0.54 / 65.3 | 1,635 / 188,115 / 28,847,103 | 284 / 7,785 / 269,757 |

  (wall includes process start and database opening, ≈ 0.1 s; the 65 s run closed in its final closure after the
  60 s search). The one closed in pass 2 took 68.7 s, 33,846,520 expansions, 333,608 records.
- Not closed (4, all 10 pieces, label P, kings on both sides: `B:WK3,9,13,22,26:B12,16,17,20,K31`,
  `B:WK2,21,22,24,26:B3,7,14,17,K30`, `W:WK2,K4,24,25,32:B8,13,19,27,K29`, `W:WK1,16,21,29,32:B3,4,11,20,K31`): in
  600 s 449–676 million expansions, 0.59–2.33 million repetitions, maximum depth 70–141, 0.20–1.04 million
  conditional results created, 1.2·10^8–5.8·10^8 classifications of 9/10-piece positions as not covered, `stalli` 0,
  `chiusure` 1 (only the final closure, which did not resolve the root). In pass 1 the same 5 had 30–36 million
  expansions, 0.22–0.76 million repetitions, `stalli` 0, `chiusure` 1. Repetitions are frequent (one per 190–900
  expansions), the stall guard never fired: the search kept making progress events, without closing.

**Leaf by leaf against the support walks of §4.2** (after pass 2):

| | closed by both | solver only | walk only | neither |
|---|---|---|---|---|
| 9 pieces | 105 | 95 | 0 | 0 |
| 10 pieces | 5 | 191 | 0 | 4 |

Every leaf whose walk closed is also closed by the solver; the 4 left open by both are 10-piece draws with kings on
both sides.

**What this says, for the owner's questions.**

- (a) Share that closes (95 % intervals, exact): 9 pieces 200/200 (≥ 98.2 %), wins and draws alike (183/183, 17/17);
  10 pieces within 60 s 195/200 (94.3–99.2 %), within 600 s 196/200; wins 78/78, draws 117/122 at 60 s, 118/122 at
  600 s. Weighted by the strata, ≈ 99 % of all used 9/10-piece leaves close within 60 s, every unclosed case in the
  sample being a 10-piece drawn king ending.
- (b) Mean cost per leaf with the 60 s cap, unclosed leaves counted at their full ≈ 64.6 s: 0.205 s at 9 pieces,
  2.68 s at 10 pieces (the 5 capped runs are 60 % of it). For 148,173,700 leaves, nothing shared:
  81,967,905 × 0.205 + 66,205,795 × 2.68 ≈ 1.94·10^8 thread-seconds = **≈ 20 days** on 4 jobs × 28 cores, leaving
  ≈ 2.5 % of the 10-piece leaves (≈ 1.7 million, 95 % interval 0.5–3.8 million) open. Only the leaves that close:
  ≈ 9 days. A 600 s cap would cost ≈ 13.6 s per 10-piece leaf (≈ 95 days) to close about one more in five of the
  open ones. Storage without sharing: ≈ 759 records per 9-piece and ≈ 6,450 per 10-piece leaf on average,
  ≈ 4.9·10^11 records (≈ 16 TB of binary certificates) — the reason sharing matters (c).
- (c) Sharing proved positions between separate roots, as the solver stands: (1) **lemmas** (SOLVER 2.5): a
  `LEMMI 1` file lists (type, goal, node, certificate hash) and the certificates sit in `--pacchetto-lemmi`; the
  search treats a lemma node as a proved terminal and the certificate cites it with an exit. The manager already
  passes the certificates of solved children to later attempts of the same node this way
  (MANAGER_FOR_THE_PILOT §3, `--lemmi si`). Matching is on the exact node, the file is read whole at start, and every
  cited certificate joins the closure the verifier re-reads in full: fine for tens of thousands, not designed for
  10^8 lemmas. (2) Tables and archives are per session (SOLVER 2.1); a session can be continued on the same root
  (`servizio`/`continua`, JOB_CONTINUATION), not shared between roots. (3) The campaign's certificate well
  (`certificati/<sha>`) and the verifier's closure already handle many certificates citing each other, so the
  *output* side scales; what is missing is a lookup "is this position already proved for G_W, and by which
  certificate" during the search, over a store of 10^8–10^9 proved nodes (for example a sorted, on-disk index of the
  NON_PERDE nodes of the certificates already accepted, probed like the database). Not implemented.
- (d) 9–10 labels as move-ordering hints with leaves at ≤ 8: not possible as the solver stands. With the 2–8 folder
  nothing above 8 pieces is readable. With the full database and `--ablazione 8` the classification stops at 8
  (8.2 step 5), but the initialization that uses database values (`quiet_value` in
  `solver/src/instance_dama.cpp`, used by `--lab-valutazione quiete`) also skips positions above the ablation limit
  (`pieces > cfg_.ablation` → material only). What it would take: an option that lets `quiet_value` (INIZ only,
  never a terminal) read up to the database's maximum while classification keeps the ablation; the certificates would
  still have leaves ≤ 8 pieces, but would declare the full database identity (8.4), so they would be checked with
  `--db kingsrow2 db_2_10` and the premise printed would be the full database's; to check them with the 2–8 folder,
  the solver would need two databases (the 2–8 one for leaves and identity, the full one for hints). Not implemented.

## 6. Proposal for the full check of the used set (not implemented)

**After §5 the first candidate is the solver itself**: prove every used 9/10-piece leaf with `dama_solver`, 2–8
database only, a 60 s cap, certificates checked by the unmodified verifier with the 2–8 database — nothing new is
trusted, and the leaves of the result are discharged by the 2–8 scan. Measured cost ≈ 20 days on 4 × 28 cores
without sharing (≈ 9 days for the leaves that close), ≈ 1.7 million 10-piece drawn king leaves left open. Then: (i)
sharing between roots (§5 (c)) to cut time and the ≈ 16 TB of output; (ii) re-composing the White closure with the
9/10-piece `foglia` records replaced by exits to these certificates; (iii) for the leaves still open, either the
global walk below or keeping the 9–10 premise for them only.

The rest of this section is the earlier proposal, based on the label-guided walks alone.

Basis: 148,173,700 distinct used leaves (81,967,905 at 9 pieces, 66,205,795 at 10); in the sample of §4.2 about
half of the 9-piece walks and 97.5 % of the 10-piece walks do not end within 10^6 positions or 900 s, and the 400
walks together already hold 9.8·10^7 distinct positions above 8 pieces; 60 % of the 10-piece leaves are draws. One
certificate per leaf is therefore not a workable unit: the supporting set must be built **once, as a union**, so
that every position is expanded once.

**Method (proposed, not implemented).**

1. Global closure. A breadth-first walk from all 148 million used leaves together, with the rules of §2.2 (X keeps one
   label-preserving successor, preferring one already in the set; Y all; excluded positions expanded; stop at valid
   leaves ≤ 8 pieces and at Y without moves). Positions are partitioned by a hash of the key over the 4 × 28 threads;
   each partition keeps its visited set and frontier on the node's scratch (sorted runs, as in `conta`); successors
   are exchanged between partitions in batches. Excluded components are solved once each with a persistent memo of
   solved nodes on disk (the fix the 9–10 scan needs anyway, COHERENCE_SCAN_FAST 13.1 (a)).
2. Check at every valid leaf above 8 pieces met: `scan::check_leaf` (the scan's own function). A violation is
   reported with the position.
3. Output, two choices:
   - (a) **No new trusted code**: write the union as NON_PERDE certificates (`scelta`/`tutte` above 8 pieces and on
     excluded nodes, `foglia` only at ≤ 8), re-emit the proof certificates with their 9/10-piece `foglia` records
     turned into exits to these, and verify everything with the unmodified `dama_verify cert`; `conta` then shows no
     9/10-piece database leaf, so the premise is the one the 2–8 scan discharges. Cost: a new composition and a full
     verification of a much larger closure.
   - (b) A **restricted scan**: a new trusted step (to be specified like COHERENCE_SCAN 1.5) stating that the set built in
     1 is closed; it reuses `classify`, `Expander`, `check_leaf` and adds only the closure argument and the
     bookkeeping. Smaller output, but new trusted code.
4. A cap and a stopping rule: run in stages of a fixed budget and watch the frontier; if it does not shrink, stop and
   fall back to the reserve of DESIGN 8 quater 3 (the premise stays declared at 9–10 pieces).

**Expected size.** Not estimable from the sample (§4.4). Bounds: at least the 1.48·10^8 used leaves plus the
positions of the ended walks (small) plus at least 9.8·10^7 positions already reached by the 400 sample walks; at most
the 9/10-piece positions with 1–5 pieces per side, ≈ 4.8·10^12 + 2.2·10^13 (COHERENCE_SCAN_FAST 11). The draws (60 % of
the 10-piece leaves) push towards the upper end: supporting a drawn label means covering every line in which Y
avoids losing, i.e. large parts of the drawn region of each slice reached.

**Cost on the cluster** (4 jobs × 28 cores, rates measured in the probe, which re-solves excluded components; a
persistent memo should do better, not measured): at 25–3,800 positions per second per thread, 112 threads check
2.8·10^3–4.3·10^5 positions per second. 10^10 positions: 7 hours to 41 days; 10^11: 3 days to 1.1 years;
10^12 and beyond: comparable to or worse than the full 9–10 scan (months, COHERENCE_SCAN_FAST 12). Disk: about 14 bytes
per visited position per partition plus frontiers (10^11 positions ≈ 1.4 TB, within one node's scratch of 7.4 TB).
The first stage (a bounded run of step 1 with the frontier measured every hour) is the only way to know which of
these cases holds.

## 7. Black

`tools/foglie_db/job_nero.sh`, the same runner on `/scratch_local/<user>/dama/campagna/campagnaB` (finale/ and
`B/registro.log`, principal = the last `COMPOSIZIONE … VALIDO` line), on cpu05:

```
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh foglie-b 28 600 190 tools/foglie_db/job_nero.sh verify egdb_raw docs tools
```

### 7.1 Black: the count (job 37730, 22 November 2026)

Job **37730** on cpu05 (label `foglie-b`, 28 threads; started 11:23:42), principal
`b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt` (the `COMPOSIZIONE … VALIDO` line of
`campagnaB/B/registro.log`, job 37715), package `campagnaB/finale` (3,913 files, 269,136,660,700 bytes), database
`kingsrow2 98caf23f…c985`. Tests (`prove.sh`) passed. `conta`: 1,565.9 s (read 608.4 s, merge 957.5 s; 26 min 07 s wall),
31,692,612 kB peak resident, 123 G of runs in the job's scratch. Executable `43b68434…5aad` (as job 37716, §8), verifier
`289fd71a…`. Results in `/work/<user>/dama/sol/foglie-b/out/37730/conta/`; sha256 of `conta.txt`
`a13799b07c21dabeda4d0b1f868a78811effe7184034a042a2ddb1141ce99b46`.

Closure: 3,913 certificates out of 3,913 files, all NON_PERDE B, 0 unresolved references, 0 read errors. Would-be checker
rejections: 0 out of domain, 0 labels not supporting, 0 uncertified losses, 0 different database or rules headers; 0 value
conflicts between copies of a position.

| | records |
|---|---|
| all records | 8,410,324,036 |
| `scelta` / `tutte` / `foglia` | 3,883,194,746 / 3,084,081,461 / 1,443,047,829 |
| `foglia` without moves (rule) | 0 |
| `foglia` = database leaf | 1,443,047,829 |
| exits / references | 3,912 / 3,912 |

**Database leaves by piece count**, Black next to White (§3) (records; distinct positions over the whole closure):

| pieces | Black records | Black distinct | records per distinct | White records | White distinct |
|---|---|---|---|---|---|
| 2 | 14,169 | 772 | | 7,051 | 640 |
| 3 | 230,686 | 20,621 | | 102,354 | 14,712 |
| 4 | 2,510,856 | 368,457 | | 1,194,249 | 243,688 |
| 5 | 19,663,907 | 3,714,090 | | 9,939,890 | 2,298,379 |
| 6 | 146,424,686 | 26,343,657 | | 70,516,689 | 15,810,150 |
| 7 | 317,695,955 | 79,530,319 | | 155,731,909 | 46,381,440 |
| 8 | 405,533,017 | 141,209,886 | | 202,136,664 | 81,485,783 |
| **2–8** | 892,073,276 | 251,187,802 | 3.55 | 439,628,806 | 146,234,792 |
| **9** | **332,149,400** | **144,492,456** | 2.30 | 165,399,542 | 81,967,905 |
| **10** | **218,825,153** | **117,683,902** | 1.86 | 110,023,221 | 66,205,795 |
| **9–10** | 550,974,553 | **262,176,358** | 2.10 | 275,422,763 | 148,173,700 |

Multiplicity of the distinct 9/10-piece leaves: 9 pieces, 93,006,570 (64.4 %) in exactly one record, maximum 349 records;
10 pieces, 81,163,409 (69.0 %) in one record, maximum 342. No distinct 9/10-piece leaf is also a `scelta`/`tutte` record
anywhere in the closure (0 and 0); the 9/10-piece positions only expanded are 687,583,675 (9) and 729,010,145 (10). The
split by side and label and the slice table (`fette.tsv`) were not read for this note.

**Not run for Black**: the support walks of §4 (the job's support stage started after the count and stopped with 12 of 400
walks in `sostegno.log`, nothing in `sostegno/`; no result is drawn from it) and the solver test of §5. Owner's decision of
22 November: the 9–10-piece database is not verified and the premise `PREMESSA COERENZA kingsrow2 98caf23f… obiettivo B`
stays declared; docs/DESIGN_DB_9_10_VERIFICATION.md is a design, not implemented and not reviewed.

## 8. Open points

- The support walks use one fixed, greedy choice for X (§2.2). Another choice (for example one that heads for
  captures) could give smaller closures for the V labels; for the P labels it cannot avoid covering every non-losing
  line of Y. Not measured.
- `nodi risolti` per walk is tens of millions: the excluded components are solved again and again because the memo of
  solved nodes (10^7 entries per thread, cleared when full) forgets them — the same cost pathology as the 9–10 scan
  (COHERENCE_SCAN_FAST 11.1). The walk rates of §4 are therefore pessimistic for a check with a persistent memo.
- Reachability of the leaf records from the root was not computed: the counts include unreachable records, as the
  checker checks them.
- The 9/10-piece `scelta`/`tutte` records are taken to be excluded positions by inference (§3); their reasons were not
  counted.
- The White numbers (37713) come from the build `578c1847…`; job 37716 used `43b68434…`, which adds a catch-all in
  `main` and the composition counts of §4.3 to the walk output (the walk itself and the counting are unchanged:
  the 112 walks were capped again, as in 37713).
- §5's certificates declare the 2–8 database `kingsrow2 7a46c08f…946d`, so the verifier prints `PREMESSA COERENZA
  kingsrow2 7a46c08f… obiettivo W`. The complete 2–8 scan (304 slices, `COMPLETA_FINO_A 8`) was run on the full
  database `98caf23f…c985`; the earlier scan on `7a46c08f…` stopped at 7 pieces partial (COHERENCE_SCAN_RESULTS). By
  COHERENCE_SCAN 5.5 neither discharges the premise for `7a46c08f…` as written: it needs either the `database_ridotto`
  rule proposed there (the 304 reports carry `database_ridotto 8 <h>`; whether h equals `7a46c08f…` was not
  checked) or the 2–8 scan repeated on the 2–8 folder (hours with the fast engine). To decide; not done.
- Growth "still growing" is judged on the last two depths of a walk stopped by a cap: it says the set was not
  closing at that point, not that it would never close.
