# Verification and process start/end of the parallel worker

18 November 2026, branch `opus/seriale-verifica` (from `4f3aaba`). Scope: the single-core time outside the
search and outside extraction: the check by the **unmodified** verifier after each job, and the start and end
of the worker process. Fixed: `verify/`, `egdb_raw/`, `core/`, `docs/REGOLE.md`, the certificate format,
the legacy `dama_solver` (byte-identical). All numbers: cpu03, empty node, full 2–10 DB on local disk.
Jobs **37159** (certificates, verifier, pieces, start/end) and **37167** (table pages, deeper glue).

## 0. In short

| per exit, critical path today | SAB_21_22_117 (121 MB) | SAB_21_22_061 (326 MB) | AW_23_24_35 (744 MB) |
|---|---:|---:|---:|
| verification, 1 process, as today | 13.8 s | 39.1 s | 84.8 s |
| … with `--memoria 4096` (same binary) | 13.8 | 38.0 | 79.9 |
| … 28 pieces in parallel (pieces only, glue not included, §3) | 1.6 | 3.6 | 6.8 |
| process end (esito.txt written → process gone) | 4.2 | 6.6 | 8.3 |
| process start before the search (exec, DB open) | 2.1 | 2.1 | 2.1 |
| … with `--indice-db` (existing option) | 0.1 | 0.1 | 0.1 |

- **Process end leaves the critical path** with no solver change: `esito.txt` is written last (fsynced, renamed),
  so the job is done when it appears; verification (and the next job) can start while the kernel frees
  35–85 GiB (§4). Measured: the verifier started at `esito.txt` finishes 3.7 / 6.2 / 7.3 s earlier.
- **Start**: `--indice-db` takes the DB open from 2.1 to 0.1 s (§4).
- **The table has no huge pages** (< 1 % of 2 MiB pages at the end, 37159), although the code asks for them:
  the search reads a slot before writing it, the read maps the huge zero page, and the first write splits it into
  4 KiB pages (Linux 6.8). Writing the table in at the start as 2 MiB pages was tried and **reverted** (§5): the
  team ran 5–7 % slower per expansion, the start grew by ~8.5 s; only the end got faster (−4 to −6 s), and the
  end is already off the critical path. No solver code is changed by this branch.
- **The verifier cannot be cut below one full single-core pass per verdict on the root** (§2–3): it accepts one
  principal and re-checks its whole closure. Pieces give the same checks for every record *except the top
  glue*, 5–12× faster; the glue is only checked in a run that re-checks all pieces. So the real lever is to
  take verification **off the critical path** (§6): a decision for the user.

## 1. Where the verifier's time goes

Code (`verify/src/cert_check.cpp`, `cert_binary.cpp`, read only): one thread; phase 1 reads every file of the
closure once (SHA-256 of every block **and** of the whole file, order of keys, index of first keys); phase 2
walks every record: successors with the verifier's own generator, a binary search per witness/successor
(block cache, `--memoria`, default 256 MiB, LRU, every block re-hashed when loaded), the DB oracle for `foglia`
(captures of both sides, coverage, value via `egdb_raw`, index files loaded on first use). No threads, no
option besides `--memoria` (`--registro`, `--aperti`, `--fusione` answer "non implementato").

Breakdown with the verifier's own library and its order of operations (`tools/serb/profilo.cpp`, cache 4096 MiB):

| certificate | records (scelta/tutte/foglia) | phase 1 read+hash | records | successors | lookups | DB leaves | sum | verifier |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| SAB_21_22_117 | 3.77 M (1.72/1.38/0.67) | 3.8 | 0.4 | 4.3 | 1.1 | 2.0 | 11.7 | 13.8 |
| SAB_21_22_061 | 10.18 M (4.67/3.74/1.76) | 10.4 | 1.2 | 11.4 | 3.2 | 5.2 | 31.6 | 38.0 |
| AW_23_24_35 | 23.23 M (10.81/8.69/3.74) | 22.3 | 3.6 | 25.6 | 6.9 | 9.0 | 67.9 | 79.9 |

- **Linear in records, ~3.4 µs per record** (≈ 9 MB/s, as CAMPAGNA §19.4). A third is phase 1 (SHA-256 twice over
  every byte), ~38 % successor generation, 10–13 % DB leaves, 9 % lookups. The remaining ~15 % (verifier minus sum)
  is mostly `inst_.show(q.node)`: a FEN string is built for **every** record (`cert_check.cpp:309`) only to
  name it in an eventual error. For a future revision of the verifier, not changed.
- **`--memoria`** (an option of the unmodified verifier): 4096 MiB saves 0 / 3 / 6 % (LRU misses re-read and
  re-hash 2 MB blocks on the large certificates); +0.4 GB RSS. Recommended for every exit-level check.
- **`-DDAMA_ARCH=native`** (an existing build option of `verify/`, same source): −14 / −15 / −15 % on top
  (11.9 / 32.4 / 68.3 s). It changes the verifier's binary identity (`INFO verificatore`): user decision (§7).
- Memory of one verifier: 1.4–4.4 GB RSS, mostly clean file pages (certificate, DB).

## 2. What the unmodified verifier can and cannot split

Rules (docs/CERTIFICATI.md): a run checks the **closure** K of its principal (4.3), every certificate of K in
full (phase 1 and phase 2 of 7.1, "for every certificate in visit order"); there is no mode that trusts an
already checked file (4.6: `--registro` is specified but not implemented). Validity of K is J1–J5 (4.3).

Split an exit's certificate C (closed, no references) into a glue G and pieces P₁…Pₙ (`tools/serb/spezza.cpp`):
G has C's type, goal and root; its records are a breadth-first prefix of the proof from the root; every node on
the prefix's boundary is an **exit** of G to the piece that holds it (4.1: an exit may name any node of the
referred certificate). Pᵢ has no references: it is the set of C's records reachable from its seeds along the
proof edges (`scelta` → witness, `tutte` → all successors, `foglia` → none), so it is closed; a record reachable
from two pieces is written in both (2.5: the same node in two certificates is allowed, each checked in its own).

What each run establishes:
- `dama_verify cert --richiesta T X rᵢ Pᵢ` → `VALIDO`: K = {Pᵢ}; J1 (file present, every block hash, file hash,
  order, well-formed), J4 for Pᵢ (root record, every record's local conditions 2.2/2.3 with "covered" = N(Pᵢ)),
  J5 for rᵢ. By 2.4 and D1 every node of Pᵢ is certified, under the same premises (3.4).
- The full check of K(G) = {G, P₁…Pₙ} needs, in addition: J1/J2 for G's references (each resolves by content
  hash to a present file — the same bytes the piece run checked — with declared type, goal, root equal to its
  header and allowed by 4.2: NON_PERDE X → NON_PERDE X, PERDE X → PERDE X), J3 (G → Pᵢ, the Pᵢ cite nothing:
  acyclic), J4 for G (every exit's node is a record of its piece, `E_USCITA_NON_COPERTA`; root record; every
  record of G with "covered" = N(G) ∪ E(G)) and J5 for G.
- Phase 2 of 7.1 checks certificates one at a time and a certificate's checks read only its own records, plus,
  for G's exits, a lookup in the piece (`check_semantics`, `cert_check.cpp:276-301`). So {all piece runs} ∧
  {the G-only checks} is exactly J1–J5 of K(G), i.e. the same verdict as the full check (only the *first* error
  reported can differ, by the order of 7.1). By the theorem of 4.3, the root of C is then proved.

**But the G-only checks can only be run by the unmodified verifier in a run whose principal is G, and that run
re-reads and re-checks every piece** (they are in G's closure; nothing skips them). Measured: 19.3 / 45.7 /
124.5 s for the glue run, more than the original (pieces duplicate 20–56 % of the records). There is no stand-in:
any certificate that G's exits could point to must itself cover its nodes' successors, which leads back to the
pieces. Hence: **the pieces are equivalent to the full verification of every record except the glue** (a few
hundred to a few thousand top records); the glue is verified only by a full sequential run — today's cost — or by
the campaign's final check, which re-reads everything anyway (CAMPAGNA §13.3, §19.4).

## 3. Pieces in parallel: measurements (37159, 37167)

N verifiers at once, one per physical core of socket 0, each on one piece, each `VALIDO`. Wall = until the last.

| certificate | 1 process | 7 pieces | 14 | 28 | duplicated records | glue (records / exits) at 28 |
|---|---:|---:|---:|---:|---:|---|
| SAB_21_22_117 | 13.8 | 3.4 | 2.2 | 1.6 | 29–39 % | 3 323 / 1 796 |
| SAB_21_22_061 | 39.1 | 8.9 | 5.8 | 5.5 (23 pieces) | 20–29 % | 2 491 / 1 793 |
| AW_23_24_35 | 84.8 | 18.0 | 10.2 | 7.2 | 35–56 % | (64 seeds per piece) |
| SAB_21_22_061, 1 024 seeds per piece (37167) | 39.1 | | 4.7 | 3.6 | 16–17 % | 43 483 / 28 673 |
| AW_23_24_35, 1 024 seeds per piece (37167) | 84.8 | | 9.5 | 6.8 | 39–50 % | 36 318 / 28 672 |

Every piece run of every split was accepted (`VALIDO`). The largest piece sets the wall: with 64 seeds per piece
one seed's closure was up to 2× the mean on SAB_21_22_061; 1 024 seeds per piece evens it (5.5 → 3.6 s at 28)
at the price of a larger glue (tens of thousands of records, still < 0.5 % of the certificate). On AW_23_24_35 the
largest piece stays 1.3 M records (pieces share 50 %): 6.8 s at 28, against 3.0 s for a perfect 28-way split. Each verifier pays
a fixed ~0.3 s (DB index files on first use). The split itself is an untrusted post-processing step: done after
the fact by `serb_spezza` it costs 18–65 s single-threaded (read, partition by bisection, write), more than it
saves; inside the worker, which has the proof graph in memory at extraction, it would be a write of N files
instead of one (interface in §8).

## 4. Process start and end

`tools/serb/misura.py` times the worker from spawn to the appearance of `esito.txt` and to process exit, and
reads `/proc/<pid>/smaps_rollup` at `esito.txt`.

| | SAB_21_22_117 | SAB_21_22_061 | AW_23_24_35 | 2 M expansions (start/end only) |
|---|---:|---:|---:|---:|
| before the session (exec, arguments, DB open) | 2.07 | 2.09 | 2.09 | 2.09 |
| … with `--indice-db <image>` | | | | 0.10 (image built once: 2.5) |
| `esito.txt` → exit (destruction of session, table, archive; kernel frees pages) | 4.2 | 6.6 | 8.3 | 2.2 |
| anonymous memory at `esito.txt` | 35 GiB | 67 GiB | 84 GiB | 16 GiB |

- **End.** `run_job` writes `esito.txt` last, after the certificate and every other file (each atomically:
  write, fsync, rename), then destroys the session (`output.cpp:558-566`, not mine). The time after it is page
  freeing (4 KiB pages: 48 GiB munmap 2.6 s; the same with 2 MiB pages 0.13 s, `serb_tocco`) plus destructors.
  Ending the process faster from `main.cpp` does not help: the session is destroyed inside `run_job`, and an
  `_exit` still frees every page before the parent sees the exit. Instead, **the orchestrator treats
  `esito.txt` as the end of the job** (`misura.py run_worker`): with the verifier started there,
  spawn → verified fell from 161.2 / 351.4 / 581.3 s (sequential) to 157.5 / 345.2 / 574.0 s.
- **Start.** 2.1 s of the start is the DB index (`egdb`, without image). `--indice-db FILE` (docs/APERTURA_DATABASE.md,
  existing option, image shared per node under `flock`, never in the DB folder) makes it 0.1 s.
- **First touch of the table** happens inside the team (4 KiB pages, by the team's threads on the team's socket):
  48 GiB cost 2.4 s of wall time over 28 threads in `serb_tocco` (66 s of system CPU); in the worker it shows as
  106–196 s of system CPU per job, spread over the search.
- **A server process** that keeps DB and table between exits (like the old `servizio`) would save at most the
  0.1 s start (with `--indice-db`) and the table's first touch, while the end is already off the critical path;
  it would need a reset of a 48 GiB shared table between jobs and a second process model for the parallel
  worker. Not done: not worth its risk at these numbers.

## 5. Table pages (tried and reverted)

The session asks for huge pages for long jobs (`search.cpp:51-87`, `TT::promote_huge`: `MADV_HUGEPAGE` +
`MADV_COLLAPSE` before any touch). At `esito.txt` the table had 0.7–0.9 GiB of 2 MiB pages out of 32–48 GiB
(37159). Reproduced in WSL (6.6) and explained: the search probes a slot (read) before inserting (write); the
read fault maps the shared **huge zero page**, and on these kernels the first write to it splits the PMD and
falls back to 4 KiB pages.

Tried (commit `7f8f22c`, parallel build only): fault the fixed table in for writing right after `MADV_HUGEPAGE`
(`MADV_POPULATE_WRITE`, one thread per core of the affinity). It worked (32/48 GiB of 2 MiB pages), the legacy
binary stayed byte-identical, fixtures passed in release and under ThreadSanitizer. Measured in 37167
(interleaved, same binary, `DAMA_SOLVER_TT_POPOLA=0` as control, `--indice-db` in both):

| | written in (2 MiB pages) | control (4 KiB pages) |
|---|---:|---:|
| SAB_21_22_117, 3 + 3 runs: team rate | 3.91 / 3.96 / 3.99 M exp/s | 4.12 / 4.20 / 4.22 M exp/s |
| … user CPU per expansion | 6.1–6.2 µs | 5.6–5.8 µs |
| … system CPU of the job | 25–28 s | 106–127 s |
| … `esito.txt` → exit | 0.89–0.98 s | 4.15–5.12 s |
| SAB_21_22_061, 2 + 2 runs: team rate | 3.92 / 4.07 M exp/s | 4.21 / 4.30 M exp/s |
| … user CPU per expansion | 6.0–6.1 µs | 5.6 µs |
| … `esito.txt` → exit | 2.2 / 3.0 s | 6.6 / 7.8 s |
| start with a 48 GiB table, 2 M expansions (×2) | 9.0 s in the session constructor | 0.04 s |

Huge pages cut system time and the end, but the team is 5–7 % slower per expansion (the table is lock-bound,
§9 of INDAGINE_PAVIMENTO_PARALLELA; why huge pages cost user time here is not resolved), and the write-in costs
~8.5 s at the start (`MADV_POPULATE_WRITE`; plain stores by 28 threads take 1.8 s in `serb_tocco`, not tried in
the worker). With the end off the critical path (§4) nothing is left to gain: **reverted**; `solver/` is identical
to `4f3aaba`. The serial solver has the same probe-before-insert pattern, so its "huge pages for long jobs"
(OTTIMIZZAZIONE_RISOLUTORE E2) are probably not in effect on these kernels either: for its owner to check.

## 6. Verification off the critical path: the decision (for the user)

Today (pilot, campaign `raccogli1`): an exit is closed when the unmodified verifier has said `VALIDO` on its
certificate, and that check runs on the node's critical path after the worker exits. The final check of the single
certificate re-reads the whole closure anyway (CAMPAGNA §5.2, §19.4: 2.5–4 h White, 4.5–7 h Black).

Options:

| | what "closed" means for the guide | cost on the critical path per exit | broken certificate found | changes |
|---|---|---|---|---|
| **A** today | `VALIDO` on the exit's certificate | verify 14–85 s + end 4–8 s | at once | none |
| **B** verify in background | `ESITO` written at `esito.txt` with state *to verify*; *closed* only at `VALIDO` | ~0 (one core of the node for 14–85 s while the next exit runs) | 14–85 s later | guide: start the next job at `esito.txt`, run the verifier in background, a new registry state |
| **C** pieces | pieces `VALIDO` in parallel; glue only at the final check (or in background) | 2–7 s with 28 spare cores (≈ 0 if in background) | pieces at once; glue at the final check | worker writes pieces (§8); guide runs N verifiers |
| **D** no per-exit check | self-check of the worker + final check | 0 | at the final check (days later) | guide |

- **B** keeps today's guarantee (every exit accepted in full by the unmodified verifier before anything depends
  on it), and removes verification and process end from the node's critical path. What depends on "closed"
  (composition, fallback decisions, the final check) must wait for `VALIDO`; what does not (starting the next exit
  on the node) need not. Registry: `ESITO <exit> … ` as today plus `VERIFICA <exit> <sha> VALIDO|NON_VALIDO`
  (or a state column). Resume: an exit with `ESITO` closed and no `VERIFICA` line is verified again at restart
  (deterministic: the certificate is on disk, bound by its content hash); `NON_VALIDO` → the exit returns to the
  queue and the certificate is kept for diagnosis. Memory: 1.4–4.4 GB (mostly clean file pages) next to a job of
  ≤ 190 GB; one core taken for ~1 % of an exit's core-seconds. Risk: an exit can be *believed* closed for one or
  two minutes; nothing irreversible is built on it if the guide only composes on `VALIDO`.
- **C** adds, on top of B, early detection in seconds for > 99.9 % of the records; the glue is checked only by a
  full pass. It needs the worker to write N+1 files and the guide to handle them; worth it only if the verdict
  must be on the critical path (for example the very last exit of a campaign, where no next exit hides it).
- **D** saves 1 core-minute per exit but defers every error to the final check, after days. The worker's
  self-check uses the solver's own generator (`core/`, untrusted, not independent of the producer): a generator
  error would pass it and be found only at the end, then the guilty exit must be redone and the multi-hour final
  check repeated. Not recommended.

Recommendation: **B**, with `--memoria 4096`; C only for the tail. The choice of the verifier build (§1,
`DAMA_ARCH=native`, −15 %) is separate and also the user's: the source is unchanged, the binary identity printed
in `INFO verificatore` changes.

## 7. Decisions for the user

1. Per-exit verification: A, B (recommended), C or D (§6).
2. Verifier build: default flags, or `-DDAMA_ARCH=native` (−15 %; same source, different binary identity).
3. Worker start: `--indice-db` on every parallel job (0.1 s instead of 2.1 s; untrusted reader, answers unchanged
   per APERTURA_DATABASE.md) — for whoever fixes `opzioni2p` (CAMPAGNA §20.3).

## 8. Interfaces asked of others (not done here)

- **Campaign guide** (`campagna/`, Sol): the job ends at `u/esito.txt` (complete when its last line `impronta`
  matches the SHA-256 of the lines before it), not at process exit; start the next job then. Option B: a state
  *to verify* between `ESITO` and closed, the resume rule above, `--memoria 4096` in `raccogli1`.
- **Worker output** (`dama-seriale-a`, only if the user picks C): `--pezzi N` writes the certificate named in
  `esito.txt` as the glue G (root = exit, records = top of the proof, exits into the pieces, references by content
  hash) and `pezzi/<sha>.bin`, each closed in itself; one line per piece in `esito.txt`:
  `pezzo <file> sha256 <h> radice <FEN> record <n>`. Split rule as `tools/serb/spezza.cpp` (breadth-first glue until
  ≥ 64–1 024 boundary nodes per piece, greedy closure per piece, shared records duplicated). Format unchanged: the
  composer cites G as today and the final check reads G and the pieces as G's closure.
- **Search owner**: §5 (huge pages are requested but not obtained; writing them in made the parallel team slower).

## 9. Files and reproduction

`tools/serb/`: `misura.py` (worker runs with the `esito.txt` end, verifier runs, pieces in parallel, profile,
start/end, page micro-benchmark), `misura.sh` (37159), `misura2.sh` (37167), `spezza.cpp`, `profilo.cpp`,
`tocco.cpp`, `CMakeLists.txt` (links the verifier's library, unmodified; `dama_verify` built there is byte-identical to
`verify/`'s, checked in 37159). Run: `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh serb 28 120 200
tools/serb/misura.sh solver manager core egdb egdb_raw verify docs tools ref corpus scripts`. The certificates of
the three targets stay on cpu03 in `/scratch_local/<user>/sol/serb_dati/` (not in git).
