# Audit 5 — independent second check of the real certificates (`secondo_controllo`)

Auditor 5 of 5. Scope: write a second checker of the certificate format that shares as little as possible with
`verify/`, run it on the real White and Black closures, compare, and check the global properties of the closures.

## 1. Verdict in five lines

1. **Nothing found that invalidates the claim.** My own checker accepts **both closures in full**: every file, every record.
   White: 2,098 files, 134,805,448,012 bytes, 4,212,569,887 records. Black: 3,913 files, 269,136,660,700 bytes,
   8,410,324,036 records. It finds 0 errors and 0 undecidable records, so it agrees with `dama_verify` on every record.
2. The most serious findings are documentation findings (class C). `CERTIFICATE_SPEC.md` 5.1 defines the database identity
   differently from what `egdb_raw/` computes, and 3.2 does not say who enforces the "at most 5 pieces per side" coverage rule.
3. Global properties hold on the real data. Each closure is closed (every reference resolves by content digest, and the
   package holds no file outside the closure). The principal's root is the initial position with White to move, with
   request `NON_PERDE W` and `NON_PERDE B`. There are no PERDE certificates and the reference graph has no cycles. Digest
   references make cycles between binary files infeasible by construction.
4. The independence has limits. I share the database reader `egdb_raw/` (the same three calls as the checker), the
   database files, `REGOLE.md` and the leaf predicate as specified in `CERTIFICATE_SPEC.md` 3.3. A fault common to these
   would not be caught. The 9–10 piece labels remain an undischarged premise (known). This run measures how much rests on
   it: about 38 % of all database leaves.
5. I could not check whether `egdb_tool verifica` passed on the node copies of the database, which is what makes the
   declared manifest bind the file contents (finding C1). That is outside this scope.

## 2. Findings

### C1 — The database identity in `CERTIFICATE_SPEC.md` 5.1 is not the one the reader computes (class C, documentation; consequence B-like)

- **Evidence.** `CERTIFICATE_SPEC.md` 5.1 says the identity of the real database is the "SHA-256 of the manifest, i.e. of the
  text formed by one line `<file name> <sha256 of the file>` per file … The reader computes it at opening by reading
  all files". `egdb_raw/README.md`, section "Manifest (identity)", and `egdb_raw.hpp` say something different. The
  manifest text is `egdb_raw-manifest 1 / kind kingsrow2 / files n / <name> <size> <expected CRC-32>`, built from names,
  sizes and the CRCs *expected* by the DLL table. No byte of the data is hashed. In `OnFirstUse` mode (the mode
  `verify/src/cert_kingsrow2.cpp` uses) `open()` reads no `.idx1` at all.
- **Consequence.** The line `database kingsrow2 98caf23f…` in each certificate, and the `PREMESSA COERENZA … 98caf23f…`
  that `dama_verify` prints, do not identify the *contents* of the database used. Any directory with the same file names
  and sizes has the same identity. The contents are bound only if `egdb_tool verifica` (CRC and full decode) passed on
  that same directory, as the README says.
- **What it affects.** Certificate validity does not depend on it, because the checker reads whatever is on the node. The
  premise does. A reader of `CERTIFICATE_SPEC.md` alone would believe the identity is a content hash.
- **To settle.** Align 5.1 with the README. Record, for both copies `/scratch_local/<user>/dama/db_2_10` on cpu03 and
  cpu05, that `egdb_tool verifica` passed (with its date and the build used), or run it.
- My checker reproduced only what the reader reports. On both nodes the manifest is
  `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985` (job logs, line `DB …`).

### C2 — Who enforces "at most 5 pieces per side" in the coverage of `kingsrow2` is not specified (class C)

- `CERTIFICATE_SPEC.md` 3.2 says that for Kingsrow `copre(...)` means "at most 5 pieces per side and side to move stored".
  It does not say whether the checker tests this or the reader's `coverage()` returns `NotCovered`. The reader's
  interface (`egdb_raw.hpp`) mentions no such limit.
- I implemented `copre` as `coverage(material, side) == Stored` plus the total-pieces limit, the same call the checker
  uses (I looked this up in `verify/src/cert_kingsrow2.cpp`; see section 3.6). I also counted database leaves with more
  than 5 pieces on one side: **0 in both closures**. So the point has no effect on these certificates.
- To settle: one sentence in 3.2.

### Information, not a finding: weight of the 9–10 piece premise in the real certificates

Counts from my full runs, by number of pieces on the board. Every database leaf was looked up through `Database::lookup`.

| | all database leaves | 9 pieces | 10 pieces | share 9–10 |
|---|---|---|---|---|
| White | 715,051,569 | 165,399,542 | 110,023,221 | 38.5 % |
| Black | 1,443,047,829 | 332,149,400 | 218,825,153 | 38.2 % |

No leaf was accepted by the "no moves" rule (`leaf_rule 0`). All `foglia` records are database leaves. This only
quantifies the known, declared limit. Detail by value (V/P/S) is in the `LEAVES` lines of
`tools/audit/5/results/*/full_check_*.txt`.

## 3. What I checked and found sound

### 3.1 The independent checker `sc5`

`tools/audit/5/sc5.cpp` is one C++ file. I wrote it from `docs/CERTIFICATE_SPEC.md`, `docs/REGOLE.md` and
`docs/MOVE_GENERATOR_CLI.md` and read no code of `verify/`, `core/` or `ref/` for it. It contains its own:

- SHA-256 (FIPS 180-4), tested against `sha256sum` on text and binary files, including the real principal and a real binary.
- Move generator (REGOLE 3–5). It uses a neighbour table computed from the coordinates of 2.2 and a DFS over capture
  sequences. Pieces stay on the board until the end of the capture, and the origin square is freed. It applies the
  lexicographic priority key (N, Q, D, V), stops a man on the promotion row, and deduplicates positions.
- Strict canonical FEN parser and writer.
- Text and binary certificate readers. They check the header fields and offsets, the header hash, every block hash, the
  whole-file digest (trailer), strict order of references, exits and nodes, node/exit disjointness, reserved fields,
  `genere`, witness-zero and rank-zero rules, and key validity.
- Local conditions of 2.2 and 2.3 (PERDE ranks included, although unused on the real data).
- Leaf predicate of 3.3: steps 2–4 with its own generator, steps 5–6 through the reader.
- Closure traversal: resolution by content digest, the 4.2 compatibility rules, comparison of the declared root, type
  and goal with the referred header, and Tarjan SCCs over the reference graph for cycles.

It reports every error, not only the first. A record it cannot decide (a reader exception) is counted as `U_UNDECIDED`.
There were none.

### 3.2 The generator cross-check against `ref/`

The full output of `succ` (sorted canonical successor lists) is byte-identical to `python3 ref/dama_ref.py batch` on:

- 200,000 + 20,000 random positions (`tools/audit/5/randpos.py`, seeds 55 and 5). They mix king-heavy sparse,
  dense-men and mixed positions; 106,777 of them have captures and 4,189 have captures of three or more pieces. Run in WSL.
- 400,000 positions taken from the real White certificates and 296,717 from the real Black ones. These are the
  records' own positions, sampled by a hash of the key in 60 sampled files per side. 172,116 and 120,540 of them are
  capture positions, with 2–23 pieces. Run on the cluster (jobs 37775 and 37777, files `gencheck_*.txt`): **0 differences**.
- `perft` of every line of `ref/PERFT.txt` up to depth 9 (initial position 7, 49, …, 3,860,875, and the other listed
  positions): identical.

So the generator that checks the real records agrees with the reference implementation on positions that matter.

### 3.3 Sensitivity of `sc5` (that it can reject)

- **Local hand-made certificates** (`tools/audit/5/local_tests.py`, WSL, local 2–8 database). All 17 cases give the
  expected verdict: valid text, leaf where the other side could capture, illegal witness, uncovered witness, `tutte` on
  a choice node, missing root, missing reply, false leaf label, X without moves on a leaf, Y without moves accepted, leaf
  without a database, wrong goal in the request, a valid text→binary composition, an exit not covered, a wrong declared
  root (`E_RIF_INCOMPATIBILE`), a missing reference and a corrupted block (`E_CHECKSUM`).
- **Mutants of real files.** `tools/audit/5/binedit.py` (my own binary writer) rewrites a real job certificate with all
  hashes recomputed, so a checksum cannot hide the defect. I did this for the smallest and the median file of each
  sample (the smallest White file has 14 records). The unchanged rewrite is accepted, which also checks my writer. Each
  mutation is rejected with the expected code: witness made illegal, `scelta`→`tutte`, `tutte`→`foglia`, the target of
  a witness deleted, the side of a leaf flipped, the root deleted, the goal swapped. Results are in
  `results/*/mut_*` and the `MUTANT` lines of `results/*/job.log`.

### 3.4 Full runs on the real closures (read-only, cluster)

| | White (cpu03, job 37775) | Black (cpu05, job 37777) |
|---|---|---|
| principal | `ae19e320….txt`, NON_PERDE W, initial position | `b5f14a94….txt`, NON_PERDE B, initial position |
| files checked / in the package | 2,098 / 2,098 (2,097 binary + 1 text) | 3,913 / 3,913 (3,912 binary + 1 text) |
| bytes | 134,805,448,012 (all) | 269,136,660,700 (all) |
| records | 4,212,569,887 (all) | 8,410,324,036 (all) |
| `scelta` / `tutte` / `foglia` | 1,959,495,172 / 1,538,023,146 / 715,051,569 | 3,883,194,746 / 3,084,081,461 / 1,443,047,829 |
| successors regenerated and looked up | 4,610,293,377 | 9,120,095,270 |
| exits (all in the principal) | 2,097, all present in the target, all at the target's root | 3,912, the same |
| errors / undecided | 0 / 0 | 0 / 0 |
| wall time on 28 cores | 3 min 11 s | 6 min 53 s |

Both runs check every file completely, so no sampling was needed. A 60-file sample per side (seed 20261123,
`sample_*.txt`) was also run first; it gave the same result.

For every binary file, `sc5` verified:

- the whole-file SHA-256;
- that the file name equals its digest;
- that the trailer digest is SHA-256 of all bytes before the 32-byte field, `FINECERT` included. I found this from the
  text of 5.1/5.5.6 and confirmed it on the data: `head -c -32 | sha256sum` equals the name, `head -c -40` does not.

For the principals, it verified the digest of the CR LF-normalised text, equal to the name. The rules digest in every
file equals `SHA-256(REGOLE.md, CR LF → LF) = 8bfb2ad7…d88d73f`, which I computed myself.

### 3.5 Global properties

- **Closure is closed.** Every `rif` of the two principals resolves to a file whose content digest equals the
  reference. The referred file's type, goal and root equal the declared ones. All job certificates have `R = 0`, so no
  further references exist. The package contains no file outside the closure.
- **The principal's root** is `W:W21,…,32:B1,…,12`, White to move, type NON_PERDE, goal W (respectively B), equal to
  the request. Each principal's own records (1,070 for White) pass the same local conditions. Its exits are the 2,097
  (3,912) job roots, each present as a record of its job file.
- **No mutual justification.** The reference graph of each closure is a star: principal → job files. Tarjan finds no
  non-trivial strongly connected component and no PERDE certificate. The format also excludes cycles between binary
  files structurally:
  - a reference is the SHA-256 of the referred file's whole content;
  - that content includes the referred file's own reference section;
  - so a cycle A→B→A would need a SHA-256 fixed point.
  
  Only `nome:` references (text only, for hand-written tests) could form a cycle, and none is used. For NON_PERDE a
  cycle would be harmless anyway (4.4, union closure), and the union of all records here is what I checked.

### 3.6 What `sc5` shares with the project's checker

- **Shared:** `egdb_raw/`, compiled from the same sources. I call `Database::open(dir, 10, OnFirstUse)`,
  `coverage(material, side) == Stored` and `lookup()`, and map Win/Draw/Loss to V/P/S. Also shared: the database files,
  `docs/REGOLE.md` and `docs/CERTIFICATE_SPEC.md`. The leaf predicate is the same *specification* (3.3) with my own
  implementation of steps 2–4.
- **What I read in `verify/`:** only `verify/src/cert_kingsrow2.cpp`, by grep, to learn which reader calls the checker
  makes (so as to state what is shared). The format documentation was otherwise enough to implement both formats; I
  did not have to read `verify/` for any format detail. The two gaps I met are C1 and C2.

## 4. What I did not or could not check

- The database: whether `egdb_tool verifica` passed on the cpu03 and cpu05 copies (C1), and whether the Kingsrow labels
  are right. Labels at 2–8 pieces are covered by the project's coherence scan; at 9–10 pieces they are a declared
  premise. Both are outside this scope.
- A fault shared by `sc5` and `dama_verify` through `egdb_raw/`, for example in decoding. My leaf values come from the
  same reader.
- PERDE checking on real data: there is none. The PERDE paths of `sc5` were exercised only by code review, not by tests.
- The `--registro`, `--aperti` and `--fusione` modes, `nome:` references and the fake table: not implemented, since the
  real certificates do not use them.
- The first-error ordering of 7.1 and the exact error codes for malformed files: `sc5` reports all errors, not the
  normative first one.

## 5. Reproduction and files

- `tools/audit/5/sc5.cpp` is the checker. Build:
  `g++ -O3 -std=c++20 -Iegdb_raw/include -Iegdb_raw/src sc5.cpp egdb_raw/src/{index,idx1,decode,sha256,database}.cpp egdb_raw/src/generated/*.cpp -pthread`.
  Add `-DSC5_NO_EGDB` for a build without the reader (generator and SHA only).
- `tools/audit/5/randpos.py` generates the random positions; `tools/audit/5/local_tests.py` runs the hand-made cases;
  `tools/audit/5/binedit.py` is the binary reader/writer and mutator.
- `tools/audit/5/job_check.sh`, `job_W.sh` and `job_B.sh` are the cluster job: build, sample run, generator cross-check
  with `ref/`, mutants, full closure. Submitted with
  `SOL_FULLDB=1 SOL_HOST=cpu03|cpu05 scripts/cluster/sol_lungo.sh audit5 28 120 120 tools/audit/5/job_<W|B>.sh egdb_raw ref docs tools`.
- `tools/audit/5/results/37775/` (White) and `results/37777/` (Black) hold the job log, the sample and full outputs,
  per-file TSVs (one line per file: records, record kinds, leaves, errors) and the mutant outputs.
- Jobs: 37774 (White, stopped by a bug in my mutation loop before the full run; its scratch was removed by hand),
  37775 (White, complete) and 37777 (Black, complete).
