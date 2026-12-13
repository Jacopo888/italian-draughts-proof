# Audit 2 — the certificate checker (`verify/`, `dama_verify cert`)

Auditor 2 of 5, scope: the certificate checker, the certificate formats (text and binary), the theory of
`docs/CERTIFICATE_SPEC.md`, and the two final invocations. Worktree `<home>\dama-sol-campagna`, branch
`sol/campagna`, head `c3577c1`.

## 1. Verdict in five lines

1. **Nothing found that invalidates the claim.** No wrong certificate was accepted: about 35 000 random abstract
   packages (2 800 `VALIDO`), 3 200 real-position certificates (820 `VALIDO`), 24 hand-made attacks; every `VALIDO` was
   true or, with a lying database, followed from the labels and printed the premise.
2. The theory (CERTIFICATE_SPEC 2, 4.3, 4.4) is sound for "infinite play = draw", and the code enforces it. Opponent moves
   are always regenerated, never read from the file. Every file in the closure is hashed and read in full. A PERDE
   cycle is rejected. A database leaf always prints its premise.
3. Both final runs checked the right request, root, goal, database and package. The binary that ran them
   (`289fd71a…`) is rebuilt **bit for bit** from the audited sources. Both principals hash to the names they carry.
4. Most serious finding (B, now closed for cpu03 and cpu05): the database identity `98caf23f…` in the premise is a
   digest of file **names, sizes and expected CRCs, not of the bytes read**. The project records `egdb_tool verifica`
   only for the cpu01 copy. I ran it on the copies on cpu03 and cpu05, which the final checks read: both pass.
5. Not checked: the move generator itself (another auditor's scope; used here only against `ref/`), the
   coherence premise at 9–10 pieces (accepted limit), and a re-run of the two final checks themselves (4 h and 9 h).

## 2. Findings

### B1 — The database premise names a manifest that does not bind the data; discharge depends on an unrecorded per-copy verification

- **Evidence.** `egdb_raw/src/database.cpp` `build_manifest()` builds the identity from the names and sizes of the
  files present and the CRCs **expected** by the built-in DLL table. The identity does not depend on the bytes. Two
  folders with the same file names and sizes but different contents give the same `kingsrow2 98caf23f…`. The
  checker opens the database `OnFirstUse` and computes no CRC (`verify/include/dama_verify/kingsrow2.hpp`).
  `egdb_raw/README.md` says this openly ("a premise citing it is dischargeable only on a directory where `verifica`
  passed"). But:
  - `docs/CERTIFICATE_SPEC.md` 5.1 still says the manifest consists of one SHA-256 line per file, computed at opening by
    reading every file. That is not what the code does (see C1).
  - `docs/CAMPAIGN.md` 5.3 gives the discharge condition as "where `egdb_tool verifica` passed (*same manifest
    digest*)". An equal manifest is no evidence that `verifica` passed on that copy.
  - The only recorded `verifica` of the 2–10 folder is on **cpu01's** copy (`misure/2026-11-13_db_2_10_verifica`).
    `docs/DESIGN_DB_9_10_VERIFICATION.md` 3.3 (2) says it "is repeated on the home node's copy before the campaign".
    I found no record of that for cpu03 (White) or cpu05 (Black). The campaign code (`campagna/`) never calls
    `egdb_tool verifica`.
- **What it affects.** The premise `PREMESSA COERENZA kingsrow2 98caf23f…` of both final results. A corrupted or
  different copy on the node of a final run would give the same printed premise. The values actually read as leaves
  would then not be those of the scanned/verified database.
- **What I did (settles it for the two runs).** Cluster jobs 37773 (cpu03) and 37776 (cpu05), script
  `tools/audit/2/job_finale.sh`, ran `egdb_tool verifica` (built from the audited `egdb_raw/`) on
  `/scratch_local/<user>/dama/db_2_10` of each node:
  - **cpu03: `VERIFICA OK`.** CRC 192/192, full decode of 3 346 compressed subdatabases plus 56 single-value ones,
    6 701 431 043 441 positions, manifest `98caf23f…`.
  - **cpu05: `VERIFICA OK`**, same figures, in 11 min 04 s.

  This does not prove the bytes were the same at the time of the final runs (20 and 22 November). The folders are
  dated 16 November (cpu03) and 13 November (cpu05), and nothing indicates they were rewritten.
- **Check that would settle it in general.** Make a passing `egdb_tool verifica` on the exact folder a precondition
  of every final run, and record it next to `verifica_finale.log`. Alternatively, make the identity a hash of the
  bytes, as CERTIFICATE_SPEC 5.1 says it is.

### C1 — CERTIFICATE_SPEC 5.1 describes a different database identity from the one implemented

`docs/CERTIFICATE_SPEC.md` 5.1 says the manifest is "one line `<file name> <sha256 of the file>` … The reader computes it
at opening time by reading all the files". The implementation is `<name> <size> <expected CRC-32>` and reads no file
(`egdb_raw/README.md` "Manifest (identity)"). This is a documentation inconsistency inside the trusted base's
specification. It is the root of B1.

### C2 — Binary blocks re-read in phase 2 are checked only against the block hash currently on disk

`verify/src/cert_binary.cpp`: phase 1 (`read_body`) checks every block hash and the whole-file hash. Phase 2
(`block()` → `read_block_checked(s, b, nullptr)`) re-reads blocks from disk through the cache. It compares each
block with the 32-byte hash that follows it **on disk now**, not with the hash seen and covered by the file hash in
phase 1. A file rewritten consistently (block plus its hash) while a check is running would be checked partly in its
new content, with no error.

- Needs a concurrent writer. In the final runs the package was a folder of hard links, and the campaigns had
  finished, so I see no practical path.
- Remembering the per-block hashes from phase 1 would close it.
- No counterexample.

### C3 — The verdict does not state what was checked

The output is `VALIDO`, the premises and `INFO` lines. It contains neither the request (type, goal, root), nor the
principal's content hash, nor the package. The statement "composition `ae19e320…` is VALIDO" therefore rests on:

- the command line written into `verifica_finale.log` and the `/usr/bin/time` record;
- the principal's **file name**, which the checker never compares with its content.

I checked that both principals' contents hash to their names: `ae19e3200c2d…` and `b5f14a941acc…`, via
`sed 's/\r$//' | sha256sum` on the login node and `dama_verify impronta` in jobs 37773/37776. Soundness does not
depend on this, because a `VALIDO` for the request is what matters, whatever file produced it. Printing the request
and the principal digest after `VALIDO` would make the log self-contained.

### C4 — Two package files claiming one digest: the first in path order wins, even if forged (fail-closed)

`resolve()` returns the first file whose (claimed) digest matches. For a binary file the claimed digest is its final
field, read without hashing at that point. A forged file that sorts before the genuine one is chosen, and then fails
`E_CHECKSUM` in phase 1. The check is refused although a good copy exists (`tools/audit/2/attacchi.sh`, case
`forged_file_in_package`). This is denial only, never acceptance.

## 3. What I checked and found sound

**Theory (CERTIFICATE_SPEC 1–4, 6).**

- *NON_PERDE.* The argument is coinductive: the union U of the NON_PERDE-X records plus the PERDE-Y records is a
  post-fixed point of F, so X never stands to move without moves, and an infinite game is a draw. This is correct
  for the game of DESIGN 2.1.
- *PERDE.* Induction on rank, with exits allowed only to PERDE certificates of the same goal, and the PERDE reference
  graph acyclic (a self-reference by `nome:` counts as a cycle and is caught).
- *Mixing.* NON_PERDE-X may cite only NON_PERDE-X or PERDE-Y. PERDE-X may cite only PERDE-X.
- *Mutual NON_PERDE references.* They do not justify each other, because every record of every certificate in the
  closure is checked, and an exit must hit a **record** (not an exit) of the target.
- *Side to move and goal.* The side to move is part of the key (byte 0). The request's type, goal and root are
  compared with the principal's header (phase 0), and the root must have a record.
- *Duplicates.* Duplicate keys give `E_DUPLICATO`: text through the canonical FEN text, which is one-to-one with the
  key; binary through strict order plus the record/exit disjointness check.
- *Leaves.* Only after `succ ≠ ∅`, no capture for either side, both sides with pieces, material and side stored,
  value known. A NON_PERDE leaf adds `PREMESSA COERENZA … obiettivo X`; a PERDE leaf needs `certificata` (always
  false for Kingsrow) and adds `PREMESSA RANGHI`. A leaf without a declared database, or with a declared database
  other than the loaded one, is refused. "No moves" leaves add no premise, which is correct.

**Code read line by line.** `cert_check.cpp`, `cert_text.cpp`, `cert_binary.cpp`, `cert_dama.cpp`, `cert_cli.cpp`,
`cert_common.cpp`, `cert_graph.cpp`, `cert_kingsrow2.cpp`, `cert.hpp`.

- *Binary parser.* Counts are bounded by the file size before any arithmetic, so there is no overflow. Offsets and
  the total length must equal the values computed from R, U, M; the file must have exactly that length, so trailing
  garbage is `E_FORMATO`. Every byte is covered by the header hash, the block hashes and the file hash. Reserved
  fields must be zero. The exit index must be below R. Keys are validated.
- *Hashes of the files read.* A binary's claimed digest (final field) is recomputed in `read_body` for every file in
  the closure. Text is hashed from its bytes.
- *Closure.* Every certificate reached goes through `read_body` and `check_semantics`. No early success path. All
  exceptions end in `NON_VALIDO` (`E_INTERNO`, exit 3) or in a usage error (exit 2). The exit code matches the
  printed verdict; I checked this in every fuzz run.
- *Options.* `--memoria` only sizes the block cache (tested at 1 MiB: same verdict). `--registro`, `--aperti` and
  `--fusione` are refused with exit 2. `--pacchetto` only adds files to resolve against. `--db`/`--grafo` select the
  instance, and a principal of the other instance is a usage error.
- *Request root.* The request root is canonicalised before comparison. Lazy database loading errors give
  `E_INTERNO`, never `VALIDO`.

**Attacks (all under `tools/audit/2/`, built in WSL `~/dama-build/audit2`, since removed).**

- `fuzz_abstract.py`: random graphs with cycles, self-loops and dead ends; truthful or lying `db` lines; packages of
  1–4 text certificates of both types and goals, references by name and by hash, mutual references, exits, ranks.
  Ground truth is computed independently (greatest / least fixed points). Result: 35 000 iterations (seeds 1–5),
  ≈ 2 800 `VALIDO`, **0 unsound**. That is, every accepted claim was true, or (lying `db` with premise printed)
  implied by the labels; none was false without a premise.
- `fuzz_dama.py`: the full reachable graph of real positions built with `ref/` (`W:WK14:B13`, `B:W30:BK22`,
  `W:W22:B9`, `W:WK1,K5:BK32`, `B:W27,28:B6`), with true values computed. It runs correct certificates, mutations
  (dropped record, changed witness, lowered rank, flipped genre, flipped side to move of a record, added unreachable
  record) and greedy certificates for false claims. About 30 % of them also go through `converti` to binary.
  Result: 3 210 checks, 823 `VALIDO`, **0 unsound**, text/binary verdicts identical.
- `dbtruth.py`: Kingsrow 2–8 values (local copy, read in place) against the true values on 4 reachable graphs of 2–3
  pieces: 49 000+ leaves, **0 mismatches**. Through the checker's own adapter (`foglia` certificates on
  `B:W27,28:B6`), 25/25 agree.
- `attacchi.sh`: 24 hand-made cases. Dropped reply; flipped side and goal; forged binary trailer (principal and in a
  package); trailing garbage; truncated text and binary; empty file; reference of the wrong type or root; exit to an
  exit; mutual exits without ground; a false claim through a two-certificate cycle; leaf with a pending capture for
  the other side; leaf without database; record and exit on the same node. Every one gets the expected verdict.
- The repository corpus `verify_cert_corpus`: 278 checks plus 7 968 bit flips, all detected.

**Final runs.**

| | White | Black |
|---|---|---|
| Log | `/scratch_cpu03/…/campagna2/W/verifica_finale.log` and `/work/…/campagna2/out/37463/controllo_finale.{log,time}` | `/work/…/componib/out/37715/verifica_finale.log` |
| Request | `NON_PERDE W` | `NON_PERDE B` |
| Root | `W:W21,…,32:B1,…,12` (initial position, White to move, REGOLE 2.4) | same |
| Database | `--db kingsrow2 /scratch_local/<user>/dama/db_2_10` | same |
| Package | `…/campagna2/finale` (2 098 files) | `…/campagnaB/finale` (3 913 files) |
| Principal | `ae19e320….txt` (531 KB): header `NON_PERDE`, goal W, rules `8bfb2ad7…`, 2 097 `rif`, 2 097 exits | `b5f14a94….txt` (1 MB): goal B, 3 912 `rif`, 3 912 exits |
| Result | `VALIDO`, exit 0, one premise (goal W) | `VALIDO`, exit 0, one premise (goal B) |

- The closure is the whole package (1 + number of references), and every file was hashed and read by the checker.
- Ledger lines `COMPOSIZIONE … VALIDO` match.
- Executable: the jobs record `289fd71aeacfee28…` for both runs. My rebuild from the worktree's `verify/`,
  `egdb_raw/` and `docs/` with the same commands as `componi_nero.sh` (g++ 13.3.0, Ninja, Release) gives
  **`289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326`**, identical. Its rules hash is `8bfb2ad7…`,
  equal to the principals' `regole`.

## 4. What I did not or could not check

- I did not re-run the two final checks (4 h and 9 h, 135 and 269 GB of certificates). I did not inspect the 6 000
  exit certificates individually: the checker's `VALIDO` is the argument.
- I did not review the move generator `verify/src/movegen.cpp` against REGOLE; it is the rules auditor's scope. I
  only compared it indirectly with `ref/` on the reachable graphs above. Every certificate in my real-position tests
  was built on `ref/` successors and checked with `verify/` successors.
- I did not check the coherence premise (scan) beyond the small-material truth test above, and not at 9–10 pieces
  (accepted limit).
- Whether the database folders on cpu03 and cpu05 were byte-identical **at the time** of the final runs: verified
  only now (B1).

## Files

- `tools/audit/2/fuzz_abstract.py`, `tools/audit/2/fuzz_dama.py`, `tools/audit/2/dbtruth.py`,
  `tools/audit/2/attacchi.sh`, `tools/audit/2/job_finale.sh`.
- Cluster jobs 37773 (cpu03) and 37776 (cpu05), outputs in `/work/<user>/dama/sol/audit2/out/`.
