# Audit 3 — the endgame database, its reader, and the coherence argument

Auditor 3 (slug `database`), 2026-11-23. Worktree `<home>\dama-sol-campagna` (branch `sol/campagna`,
HEAD `c3577c1`). Test code and small inputs: `tools/audit/3/`. Cluster jobs: 37770 (cpu03) and 37778 (cpu05), label `sol-audit3`, outputs in `/work/<user>/dama/sol/audit3/out/<job>/`.

## 1. Verdict in five lines

1. **Nothing found that invalidates the claim.** No counterexample to the coherence theorem, no wrong label, no
   difference between the labels the scan read and the labels the checker reads, no corrupted database copy.
2. Most serious finding (B1): the two database copies the proofs actually used (cpu05: the 2–8 scan and the Black
   proof; cpu03: the White proof) had **no recorded integrity check**, and the identity the certificates print
   (`kingsrow2 98caf23f…`) binds only file names and sizes, not contents. I ran the check on both: CRC 192/192 and full decode pass, and the two copies are byte-identical (SHA-256 of all 192 files) — so this is a closed gap, not a defect in the result.
3. Second (B2): the scan did **not** read its labels with the checker's code: it used `FastReader` (flat slices +
   checkpoints, a second decoder) of an **older** `egdb_raw` (commit `0cc0683`); the checker uses `Database::lookup` of
   the current one. Equality is tested, not by construction. My differential runs: 0 differences.
4. The theorem of COHERENCE_SCAN 1.5 is right as stated and as coded; the 304 reports are complete, intact and agree with
   independent counts; my own retrograde solver written from REGOLE.md agrees with the database on **every** position
   of the domain with 2, 3 and 4 pieces (9,690,148 positions, 0 differences, draws included).
5. Not checked: the 9–10-piece labels (by design), an independent build of Gilbert's reader, an exhaustive (not
   sampled) comparison of the two reader paths at 7–8 pieces, reproducibility of the scan executable from its sources.

## 2. Findings (most serious first)

### B1 — The database copies used by the scan and by the two proofs were never integrity-checked (as far as any record shows); the database identity does not bind contents

**Evidence.**

- The identity printed in every certificate, report and premise, `kingsrow2 98caf23f…c985`, is the SHA-256 of the
  manifest text built by `Database::Impl::build_manifest` (`egdb_raw/src/database.cpp` 451–467): file **names**,
  file **sizes**, and the CRC values **expected** by the DLL table (constants). The bytes of the files are not in
  it (the code says so at line 52: "the manifest alone does not hash its bytes"). The checker's `E_DATABASE` test
  (`verify/src/cert_check.cpp` 184–190) therefore only checks that a folder with the same names and sizes is loaded.
- Neither the checker nor the scan computes a CRC while working. `verify_crc` / `verify_decode` run only in
  `egdb_tool verifica`. (The scan's `FastReader` constructor re-checks the decode sums of the ≤ 8-piece streams —
  structural, not the values.)
- COHERENCE_SCAN (H2) and CAMPAIGN 5.3 make `egdb_tool verifica` on **the folder** a hypothesis. The records of it I found:
  `misure/2026-11-13_db_2_10_verifica/verifica.txt` = `/work/<user>/dama/jobs/sf89/verifica.txt` (2026-11-13 21:14,
  the original download on cpu01, a folder that no longer exists), and jobs 36616 / 36632 / 36643 (2026-11-14, all on
  **cpu04**). The copies in use were made later and elsewhere: cpu05 `db_2_10` files dated 2026-11-13 21:44
  (`.completo` 21:50), cpu03 dated 2026-11-16 16:19 (`.completo` 16:35). The 2–8 scan ran on cpu05's copy
  (`/work/<user>/dama/scan/camp28.pbs`: `#PBS … host=cpu05`, `DB=/scratch_local/<user>/dama/db_2_10`; logs
  `scan/log/camp28_3657[89].log`). The White proof was checked on cpu03, the Black proof on cpu05 (rules file).
  No `verifica` output for cpu03 or cpu05 exists under `/work/<user>/dama` (searched for `crc … atteso`).
- So, before this audit, nothing excluded that the scan certified the labels of one byte content and the White
  checker read another with the same names and sizes (a silent copy error on either node).

**What I did.** Job 37770 on cpu03 and job 37778 on cpu05 (`tools/audit/3/job_db.sh`) ran
`egdb_tool verifica` on each node's own `db_2_10` and the SHA-256 of all 192 files.
**Result:** on both nodes `VERIFICA OK`: `CRC: 192/192 uguali`, decode of 3,346 compressed subslices (+56
single-valued), 6,701,431,043,441 positions, 126,138,249,158 code bytes; the `verifica` text (minus the first line)
is identical to the cpu01 original (`jobs/sf89/verifica.txt`); the SHA-256 lists of the 192 files are identical on
cpu03 and cpu05 (list digest `66b4d75e…2196`, files `out/37770/sha256_cpu03.txt`, `out/37778/sha256_cpu05.txt`). So
the scan's copy and the two checkers' copies hold the same bytes, and those bytes have the CRCs the DLL expects.
**Remaining class B only as a process defect**: H2 had not been discharged for the folders actually used until this
audit, and nothing in the tool chain would have detected a same-size difference.

**Affects.** Every database leaf of both proofs (H2 of the coherence theorem). **Settles it:** the two `verifica`
runs above (done), plus recording them; for the future, an identity that hashes content (or a CRC pass at the start
of every checker run).

### B2 — The scan's labels and the checker's labels come from different code (and different versions of the trusted reader); equality is tested, not by construction

**Evidence (code, not documents).**

- Checker: `DamaInstance::leaf` (`verify/src/cert_dama.cpp` 129–171) → `Kingsrow2Reader::value` →
  `egdb_raw::Database::lookup` (`database.cpp` 485–533: `normalize`, `slice_index`, `decode_in_block` from the block
  start), captures by `complete_capture_sequences`.
- Scan as executed (fast engine, the default, `scan_cli.cpp` 556–566): `fast::classify` (`scan_fast.cpp` 150–179) →
  `EgdbValues::value` → `FastReader::lookup` (`database.cpp` 858–896): `rev32_fast`, `slice_index_fast`, the
  **flat-slice decoder** `keep_flat` (its own run-list decoding over `kValueRuns`, 900–984) for the slice and its
  neighbours, `decode_in_block` from a checkpoint otherwise; captures by the mask functions `has_capture` /
  `has_quiet_move`; coverage through a cached `CoverTable`.
- COHERENCE_SCAN 1.1 still says "`foglia(q)` is the same function as the checker's"; it is not, for the executed scan.
- Version skew: the scan executable `a59287d4…` was built from commit `0cc0683` (COHERENCE_SCAN_RESULTS, last section).
  Between `0cc0683` and HEAD, `egdb_raw` changed in `database.cpp` (+504/−… lines: per-file lazy index),
  `decode.cpp` (CRC), `idx1.cpp` (parser), and `cert_kingsrow2.cpp` (OnFirstUse). The checker (`289fd71a…`) is built
  from the later sources. I diffed `lookup`, `coverage` and `FastReader::lookup` between the two versions: the
  changes are only the move from global to per-file index arrays (read; looks right).
- Prior evidence of equality: `egdb_fast_paths_database` (exhaustive ≤ 4 pieces, flat slices index by index ≤ 4,
  5 M random positions), and the reference engine (which uses `Database::lookup`) reproduced by the fast engine on
  all 2–6 slices and 47 of the 76 7-piece slices. For the other 29 seven-piece slices and all 73 eight-piece slices
  the checker's read path was never itself scanned.

**What I did.** `tools/audit/3/diff_fast.cpp`: for each of the 304 slices and both sides to move, N random valid
positions read by `Database::lookup` and by `FastReader::lookup`, first with the slice's normalised (slice, colour)
**kept flat** (the scan's path for the slice itself), then with it dropped (checkpoint path); built twice, on the
current `egdb_raw` and on `egdb_raw` of `0cc0683` (`tools/audit/3/egdb_raw_0cc0683.tar.gz`, `git archive`), with
order-independent digests per (slice, side, path) so that the **old FastReader** (= the scan's) can be compared with
the **current lookup** (= the checker's) on identical samples.
**Result** (jobs 37770 on cpu03's copy and 37778 on cpu05's copy, 3,000,000 samples per (slice, side, path)):
`diff_fast` (current) `TOTAL slices 304 comparisons 3648000000 mismatches 0` on both nodes; `diff_fast_old` (the
scan's reader) the same; and on cpu05 the per-(slice, side, path) digests of the **old FastReader** equal those of the
**current `Database::lookup`** on all 1,216 lines (`old fast vs current lookup: lines 1216, digest differences 0`;
the cpu03 run predates the digest fix and its cross-build line is void).
Per piece count: 48 M, 144 M, 300 M, 528 M, 840 M, 912 M (7 pieces), 876 M (8 pieces) comparisons per build, no
`Unknown`, `NotCovered` or `NotStored`. The checker's capture test (`complete_capture_sequences`) versus the scan's
(`has_capture`) was not re-tested here (H1; project tests: exhaustive ≤ 4 pieces, 5 pieces and 50 M random on the
cluster). The finding stays B because 3.6·10^9 samples are not all 3.2·10^11 stored values; no counterexample.

**Affects.** The link "the labels the scan certified are the labels the checker accepts", for every ≤ 8-piece leaf.
**Settles it fully:** an index-by-index comparison of the flat decoding with `Database::lookup` for every stored
(slice, colour) of 2–8 pieces (3.2·10^11 values; needs an unranking function or a sequential re-decoder), or
re-running the 2–8 scan with the checker's executable and the reference reader path.

### C1 — "SCARICATA … pezzi_max 8" is printed for a 10-piece database, and the premise line carries no piece count

`dama_verify scansione riepilogo --pezzi 8` printed `SCARICATA COERENZA kingsrow2 98caf23f… obiettivo W pezzi_max 8`
(`misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`), while COHERENCE_SCAN 5.5 says a premise on `98caf23f…` is
discharged only with N = 10. The certificates' `PREMESSA COERENZA kingsrow2 98caf23f… obiettivo W` has no piece count,
so no mechanical matching of the two lines can tell that 9–10-piece leaves are still under an undischarged premise; the
proposal at the end of COHERENCE_SCAN 5.5 / CERTIFICATE_SPEC Q2 (`--premesse`) would, if implemented on the printed lines,
discharge too much. The project knows the limit (DESIGN 8 quater); the tool output overstates it. Also CERTIFICATE_SPEC 3.4
ends with "No final result is accepted with undischarged premises", which the final result contradicts (the
accepted 9–10 limit). Documentation/robustness only.

### C2 — What "9–10 not verified" precisely covers, and that nothing at ≤ 8 depends on it

- Leaves relying on unverified labels: every `foglia` record with moves and 9 or 10 pieces. For White the project's
  own count (LEAVES_9_10 §3, job 37713) is 148,173,700 distinct positions (275,422,763 records) against 146,234,792
  distinct ≤ 8-piece leaves: about half of the distinct database leaves of the White proof. For Black no count exists
  (LEAVES_9_10 §7: not run). I did not recount. *(Added later: the count was then run, LEAVES_9_10
  §7.1, job 37730: 262,176,358 distinct 9–10-piece positions, 550,974,553 records.)*
- The 2–8 verification does not depend on any 9–10 label: by Lemma 1 (no move adds pieces) and by the code — the scan
  enumerates only slices with ≤ 8 pieces (`slices_with`, `scan_dama.cpp` 35), expansions only meet successors with at
  most as many pieces per colour, `coverage`/`lookup` of a ≤ 8-piece position read only the file of its own slice
  (`database.cpp` 470–482), `FastReader` builds checkpoints only for files with ≤ 8 pieces, and every report has
  `non_coperti 0`. Conversely, the soundness of a 9–10-piece leaf depends on the 9–10 labels **and** on the ≤ 8 labels
  below it (captures go down); the latter part is discharged.
- What makes the 9–10 premise slightly stronger than "Kingsrow's 9–10 database is right": it is "the labels **as read
  by `egdb_raw`** are coherent with REGOLE.md". The 9–10 read path (subslices beyond 2^31, slices storing one colour)
  has never been exercised by any consistency check; its only evidence is CRC + full decode (cpu01, cpu04, and now
  cpu03 and cpu05, this audit) and Gilbert's 377 vectors (SOURCE_COMPARISON_GILBERT §6). A reader defect confined to 9–10
  slices would fall under the accepted premise without being a Kingsrow error.

### C3 — The scan executable's provenance is asserted, not checked here

The reports cite `eseguibile a59287d4…` "from the sources of commit `0cc0683`, g++ 13.3" (COHERENCE_SCAN_RESULTS). The
binary is `/work/<user>/dama/scan/bin/dama_verify_finale`. I did not rebuild it to compare hashes (a rebuild need
not be bit-identical anyway). Between `0cc0683` and HEAD `verify/` changed only in `cert_kingsrow2.cpp` (the open
mode), so the scan code reviewed here is the code of that commit.

## 3. What I checked and found sound

**The theorem (COHERENCE_SCAN 1.3–1.5, DESIGN 2.2–2.3, CERTIFICATE_SPEC 3.3–3.4).** Read the definitions and the proof. κ
(SM / F(v) / NF), U(s), Φ_X and its greatest fixed point, Lemma 2 (locality: both inclusions are right), and the
closure argument for S_X = L_X^{≤N} ∪ W_X ∪ E_X are correct. The greatest fixed point is the right one given DESIGN 2.1
(an infinite game is a draw): a cycle among excluded positions is accepted only if X can keep the game in it, which
the real game allows (it is made of real moves of the trusted generator). Positions with no moves are decided by the
rule before the database is consulted, in the checker (`cert_check.cpp` 345–351) and in the scan (`classify`). A side
with no pieces: the position is NF or SM, never a leaf, and expanding it is correct. Promotions and captures that
leave the slice are classified on the fly with the same functions. The G04-type pair (win/loss labels on a real draw)
can only remove "non-loss" labels from one side, never add a false one: right, and my retrograde shows there are no
such pairs at ≤ 4 pieces anyway. I looked for a labelling that passes C_X everywhere and is wrong about "X does not
lose": none exists, because S_X is closed under the real move relation and X never has to move from an SM position;
the only ways out are the hypotheses (generator ≠ rules, labels read by the scan ≠ labels read by the checker,
incomplete enumeration).

**The code of the check.** `Solver<G>` (`scan_solver.hpp`): `gfp` (counters; X nodes leave at 0 good successors, Y
nodes leave at the first bad one; duplicates impossible and consistent anyway), the attractors, the duality check
(an internal error stops the slice), the root-already-memoised race, the node limit (throws → `FALLITA`, never a
pass), `check_leaf` (X to move: some successor NL_X; Y to move: all). `non_perde` is the same formula in
`cert_check.cpp` 63 and `scan_core.cpp` 17. The memories (`SharedSolved`: exact 57-bit codes, no false hits;
`WindowSolved`: value only, NL rebuilt by duality, checked on write; `WindowClassified`) can only forget. Leaf
predicate of the fast engine (`fast::classify`) vs `DamaInstance::leaf`: same steps in the same order (no moves →
capture for the mover → capture for the other → a side without pieces → `covers` → value known); `CoverTable` is
indexed consistently (constructor and lookup), filled from the same `Kingsrow2Reader::covers`.

**The 304 slices and their reports** (`tools/audit/3/conteggi.py`, `controlla_rapporti.py`, `controlla_unita.py`,
reading `/work/<user>/dama/scan/campagna/db10` through `ssh … tar`).
- 304 = all materials with 1–5 pieces per colour and 2–8 pieces (4, 12, 25, 44, 70, 76, 73), enumerated independently;
  this is exactly the set the database stores at ≤ 8 pieces (159 normalised slices, as EGDB_FORMAT 0.1 found); a valid leaf
  can only lie in it (`covers` needs ≤ 5 per side, ≤ 8 loaded… and ≥ 1 per side).
- Every report present, parsed, `impronta` recomputed (SHA-256 of the preceding bytes): all 304 intact; one tool
  version, one executable `a59287d4…`, one rules hash `8bfb2ad7…`, one database `kingsrow2 98caf23f…` (= the
  certificates'), `database_ridotto 8 7a46c08f…` (= the 2–8 folder's manifest); no derived report (`origine`
  absent: no symmetry), all `COMPLETA`, `conteggio OK`, `errori_indice 0`.
- For every slice: `posizioni W` and `B` = my combinatorial count of valid positions (white men not on 1–4, black
  men not on 29–32) — totals 6,976 / 392,064 / 12,418,632 / 278,901,616 / 4,852,171,352 / 60,920,419,440 /
  578,721,982,242; `collocazioni` = C(32,n)·n!/(wm!wk!bm!bk!); `collocazioni − non_valide` = valid count; for each side
  `senza_mosse + foglie + Σ escluse` = positions (every position classified once); `valori` sum to `foglie`;
  `etichette_non_perde` = the label arithmetic of CERTIFICATE_SPEC 1.4 applied to `valori`; `violazioni 0 0`,
  `discordanze_normativa 0`; `escluse_non_coperta/sconosciuto/altro/senza_pezzi 0`, `non_coperti 0`; no example lines.
  0 problems.
- Units (`unita/`): 304 plans, 305 unit reports, all with their own hash intact, mode `piena`, the plan's hash, the
  same executable and database; intervals contiguous from 0 to the slice size with the plan's boundaries; the slice
  counters equal the sums of the unit counters (positions, leaves, no-moves, labels, violations, values, exclusions,
  invalid placements). No extra unit files, no locks left. 0 problems.
- Options (`camp28.pbs`): `--unita --memoria-tabelle 81920 --collocazioni-per-unita 2e10`, default expansion limit
  (2,000,000 → `FALLITA` if exceeded; observed maximum 1,146 nodes), no `--simmetria`, R4 diagnostic off (its fields
  are 0 and mean nothing — irrelevant to the theorem). Memory budgets only decide what is cached; no option turns an
  unknown into a pass. "discordanze" = leaves whose stored value differs from the minimax of their successors' values
  (3.1); 0 everywhere means every 2–8 label is a local fixed point of the game with our rules — strong evidence that
  reader, colour/orientation conventions and rules agree with the database (a colour swap, mirror or W/L inversion
  would show up massively).

**The reader against an independent solution** (`tools/audit/3/retro.cpp`). My own board, neighbour table, capture
generator (N, Q, D, V priority, men do not take kings, promotion ends a capture, start square free) and retrograde
fixed point, written from REGOLE.md only, solved every position with ≤ 4 pieces (14,722,180 positions, both sides to
move; draws = never-decided); for every position of the database domain (both sides have pieces, neither side has a
capture, mover has a move) I compared with `Database::lookup` (the checker's reader, through my own square→bit map
from EGDB_FORMAT 3.1): **9,690,148 compared, 9,690,148 equal** (2 pieces 6,390, 3 pieces 330,666, 4 pieces 9,353,092 — the
same leaf counts as the scan reports). This is a global check (it also catches wins that are really draws, which the
local scan cannot) and it checks the colour/orientation convention, the index function, the normalisation (both
orientations of each material), single-colour storage, and value semantics (for the side to move) on those slices.
Run in WSL on the local 2–8 folder in 3 min 44 s, and again in jobs 37770 and 37778 on the full folders of cpu03 and
cpu05 (the copies the proofs use): the same 9,690,148 / 9,690,148 on both.

**Reader structure** (read): `open` refuses partial levels and stray higher-level files; `.idx1` parsing and
`check_slice` refuse missing subslices; `lookup` refuses invalid positions and out-of-range indices; `Unknown`,
`NotCovered`, `NotStored` never become values (the adapter throws, the leaf predicate refuses). 2–8 vs full folder: the
values of a ≤ 8-piece position do not depend on whether 9–10 files are loaded (only on its own slice's file); the
2–8 folder's manifest is the scan's `database_ridotto 8`.

## 4. What I did not or could not check

- The 9–10-piece labels and read path beyond C2 (out of scope by the rules).
- An independent build of Gilbert's reader (`egdb_8x8` is Windows-bound; porting it was not attempted).
- An exhaustive comparison of the scan's flat/checkpoint read paths with `Database::lookup` at 5–8 pieces (only
  sampled, B2).
- My retrograde stops at 4 pieces (5 pieces would need ~4·10^8 positions: a longer cluster job than allowed).
- That the executable `a59287d4…` was built from `0cc0683`; that the certificates were checked with the folder named
  in the rules (I read the scan's job file, not the checkers').
- The equality of the mask move functions with `Generator::successors` beyond reading `movegen.cpp`'s argument and the
  project's tests (it is the rules auditors' ground; it enters here through H1).

## 5. Files and how to reproduce

- `tools/audit/3/conteggi.py` — independent slice list and position counts (`python conteggi.py`).
- `tools/audit/3/controlla_rapporti.py`, `controlla_unita.py` —
  `ssh <cluster> 'cd /work/<user>/dama/scan/campagna/db10 && tar cf - fetta_*.txt unita' | python controlla_unita.py`
  (the first takes `tar cf - fetta_*.txt`).
- `tools/audit/3/retro.cpp`, `diff_fast.cpp`, `CMakeLists.txt` (builds against the unmodified `egdb_raw/`; with
  `-DA3_OLD_EGDB=<dir>` also `diff_fast_old` on the old reader from `egdb_raw_0cc0683.tar.gz`):
  `retro <db dir> 4`; `diff_fast <db dir> <samples> <threads> [max pieces]`.
- `tools/audit/3/job_db.sh` — the cluster job: `SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_lungo.sh audit3 28 120
  150 tools/audit/3/job_db.sh egdb_raw tools`. Outputs: `/work/<user>/dama/sol/audit3/out/<job>/`.

## Follow-up (2026-11-23): exhaustive reader comparison at 2–8 pieces, per-file SHA-256

Per-file SHA-256 of the database: computed on cpu03 (job 37770) and on cpu05 (job 37778), 2026-11-23 04:29 and 04:54
CET, identical on both nodes; list in `tools/audit/3/results/db_2_10.SHA256SUMS` (192 lines, `<sha256>  <file>`,
sorted by name; names and digests only).

**What was run.** `tools/audit/3/exh.cpp` (with `old_wrap.cpp`/`.hpp`; build in `CMakeLists.txt`), as consecutive
cluster jobs on cpu05 (local `db_2_10`, manifest `98caf23f…`, checked by both readers at start): **37780, 37782,
37787, 37789, 37808, 37814, 37824, 37833** (one at a time, driven by `tools/audit/3/driver_exh.sh`; job script
`job_exh.sh`; the same executable `d226f9fb…` in all eight; an earlier attempt, 37779, crashed on its second item —
see below — and its partial result was discarded). The program links **both readers in one process**: the current
`egdb_raw` (the checker's, opened exactly as `cert::open_kingsrow2` does) and `egdb_raw` of commit `0cc0683` (the scan
executable's), the latter compiled with its namespace renamed by the preprocessor (`-Degdb_raw=egdb_raw_old`).

**What it covers.** One work item per normalised slice with 2–8 pieces and per colour for which data are stored
(304 items: 145 non-self-mirrored slices × 2 colours + 14 self-mirrored slices × Black). For every valid position p of
that slice with that side to move — enumerated by my own code (men subsets in colex order, colour words, then kings
on the free squares; independent of the database's index function), and counted against `format::slice_size` —:

- **A (value, stored orientation).** `Database::lookup(p)` (checker) = old `FastReader::lookup(p)` with the slice kept
  flat (the scan's path for the slice in hand) = old `FastReader::lookup(p)` with checkpoints only (the scan's path for
  every other slice); and the value is Win/Loss/Draw (never Unknown/NotCovered/NotStored).
- **B (the other orientation).** q = T(p) (rotation by 180°, colour exchange, other side to move — the position of
  the mirror material, or of the same material with White to move for self-mirrored slices): both old paths on q
  give the value of A; the old reader's `locate` of p and of q give the same (material, colour, index), equal to
  (this slice, this colour, the **current** `format::slice_index(p)`); and in the current reader
  `format::normalize(q)` returns exactly (this material, this colour, the pieces of p) and `coverage(q)` is Stored.
- **C.** positions per item = `slice_size`.

Every valid position with 2–8 pieces and 1–5 per colour, both sides to move, is p or T(p) for exactly one enumerated
p, so A+B together cover both orientations of every position the scan enumerated (2 × 322,393,146,161 =
644,786,292,322, the scan's total). Negative control: with `A3_INJECT` set, one altered value in the first item is
reported as two `MISMATCH` lines (value and mirror), with the exact position (run locally on the 2–8 folder).

**Totals** (`tools/audit/3/results/exh_per_fetta.tsv`, one line per item with positions, mismatches, W/L/D counts
and an order-independent digest of (index, value); made by `riassumi_exh.py` from the cluster file
`/work/<user>/dama/sol/audit3/results/exh_items.txt`):

| pieces | items | positions (stored orientation) | value mismatches | mapping mismatches |
|---|---|---|---|---|
| 2 | 4 | 3,488 | 0 | 0 |
| 3 | 12 | 196,032 | 0 | 0 |
| 4 | 25 | 6,209,316 | 0 | 0 |
| 5 | 44 | 139,450,808 | 0 | 0 |
| 6 | 70 | 2,426,085,676 | 0 | 0 |
| 7 | 76 | 30,460,209,720 | 0 | 0 |
| 8 | 73 | 289,360,991,121 | 0 | 0 |
| **total** | **304** | **322,393,146,161** | **0** | **0** |

Every item `count OK`; the total equals the 322,393,146,161 positions covered by the 2–8 files found by the full decode
(EGDB_FORMAT 0.1), and each item's count equals my independent combinatorial count (`conteggi.py`). Values: W
132,314,313,637, L 116,153,330,854, D 73,925,501,670, other 0. No `MISMATCH` line. About 36,500 s of 28-thread time.

37779's crash, for the record: the first version also made an item of (self-mirrored slice, White); the current
reader maps it to (slice, Black) as Stored, the old reader refused `keep_flat` on it, the program aborted. Fixed by
skipping colours that normalise to the other one (they are the Black item's T-images, covered by B); not a reader
difference.

**Is B2 closed?** For the database read path, yes: the labels the scan read (old `FastReader`, flat and checkpoint
paths) and the labels the checker reads (current `Database::lookup`) are equal on every stored value at 2–8 pieces,
and both readers send both orientations of every position to the same stored value. What is **not** executed
exhaustively here:

- the current `Database::lookup` on the T-orientation q itself: it is reduced to the stored orientation by the
  checked identity `normalize(q) = (m, c, pieces of p)`, `coverage(q) = Stored`, and the reading of `lookup`
  (`database.cpp` 485–533), which after `normalize` uses nothing but that triple (a step of reasoning, ten lines);
- the rest of the leaf predicate: the scan's capture tests (`has_capture` / `has_quiet_move` on masks) against the
  checker's (`complete_capture_sequences`, `Generator::successors`), and the scan's `CoverTable` against the
  checker's `covers` (the latter is filled from the same function; read). These are outside the readers and remain
  as in the main report (project tests: exhaustive ≤ 4 pieces, 5 pieces and random positions);
- 9–10-piece slices (out of scope).

So B2 is reduced to the move-generation part of the leaf predicate (H1), which the readers' comparison does not touch.
