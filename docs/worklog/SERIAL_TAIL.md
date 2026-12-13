# The single-core tail after the parallel team, inside the process

Branch `opus/seriale-interno` (from `4f3aaba`). Scope: what `dama_solver_par` does between the end of the
team (`ParallelTeam::join`) and the last output file of `run_job`: archive merge, extraction, certificate
writing, self-check, final files. Out of scope (other agents): process start and exit, destruction of the
session, the final verification by `dama_verify`, the search itself.

## 1. Where the time went (before)

Every step is now timestamped in `<output folder>/tratto.tsv` (parallel build only; `tratto.hpp`): name, ns since
the end of the team, RSS and peak RSS. Medians of 3 runs, cpu02 (Xeon Gold 6238R, no SHA extensions),
28 cores, binary `4dbe26b` (= `4f3aaba` + the timestamps):

Real runs (job 37175, `pilot.trial`, every certificate accepted by the verifier), seconds from the end of the
team, median of 3:

| step | SAB_21_22_117 | SAB_21_22_061 |
|---|---:|---:|
| archive merge (`finish`) | 8.81 | 19.89 |
| stats fold, `write_samples`, team destruction | 0.28 | 0.44 |
| extraction | 5.24 | 14.53 |
| binary encoding (sort, block hashes, file hash) | 2.71 | 5.96 |
| file write + fsync | 0.14 | 0.28 |
| re-read | 0.36 | 0.77 |
| self-check | 5.27 | 12.27 |
| `mincore` of the table, figli/config/statistics files | 0.05 | 2.08 |
| **tail** | **22.85** | **53.99** |
| certificate records (M) | 5.7 | 12.4 |

(The whole serial frame quoted in the mandate, 44 s and 111 s, also contains process start, session
destruction and the verifier, which are not part of this work.)

Reading: the merge of the sharded archive was single-threaded and bound by cache misses and page faults
in the 17-35 GB merged map; the extraction was a single-threaded breadth-first walk with `unordered_set`s;
the writer sorted the records again and hashed every 64 Ki-record block and then the whole file with one
thread; the self-check re-read the file through a string stream, re-hashed every block and the whole file
with one thread, built a `std::unordered_map` of all record keys with one thread, and only then ran the
local conditions in parallel (correction 5); after it, `memoria_tabella_residente` ran `mincore` over the
whole table (2.1 s on 48 GiB). None of it used more than one core, except the local conditions.

## 2. What changed (one commit each)

| commit | change |
|---|---|
| `4dbe26b` | measurement only: `tratto.tsv`; in the measurement build (`SOLVER_PAR_PROFILE`) `DAMA_SERA_DUMP` saves the sharded archive at the end of the team and `DAMA_SERA_REPLAY` starts the tail from it without searching (the bench of §3) |
| `8b73868` | **merge with the job's threads**: each thread takes whole shards and inserts their records into the merged map with a compare-and-swap on the slot's control byte (`FlatMap::emplace_absent_concurrent`). Valid because a key lives in one shard only and the merged map is empty, so no key comparison and no erasure is needed; a linear-probing run never gets a hole |
| `899b9a7` | **NON_PERDE extraction with the job's threads**: the breadth-first visit of `extract_np` one level at a time, each node handled by any thread with the same decision as before (classification first, then the archive record), a striped concurrent set of queued keys, a worker view of the instance per thread. Same record set. At the first node that is neither terminal nor a NON_PERDE archive record it falls back to the serial extractor, which decides as before (supplementary search, failure, internal error). Lemmas, naive mode and PERDE stay serial. Records are emitted in key order (parallel merge sort, `par_util.hpp`), so the certificate is a function of the archive only, at any thread count |
| `2a85a60` | **binary writer with the job's threads**: same bytes; records already sorted (checked in parallel), blocks encoded and hashed in parallel, the file hash computed in order by one thread behind them; re-read with one `read` of the file's size instead of a string stream |
| `9d50c16` | **self-check of a binary certificate with the job's threads**: `read_binary` split in its body (all checks but the last, block hashes and decoding in parallel) and the file hash, which runs on its own thread during everything else; a lock-free open-addressing index of the (strictly increasing, hence distinct) record keys built in parallel instead of the serial `unordered_map`; local conditions in chunks taken in order, the failure of the lowest record wins; position text of a message built only for a failure. Same checks, same order, same first message. `tools/sera/prova_certio.cpp` compares the parallel writer and reader with the serial ones on valid and damaged files |
| `2ea1dda` | `memoria_tabella_residente` (`mincore` over the table, statistics only) computed on its own thread during the tail |
| `01dfd30` | **no merge at all when the team ends with a proof**: the shards become `Session::team_archive` and stay where they are; the extraction and `figli.txt` read them through `Session::archived()`. Whatever needs the whole archive in `arch` (serial extractor and supplementary searches, PERDE extraction, children certificates, `--archivio-scrivi`, indizio report, archive-removal test) calls `merge_team_archive()` first, the parallel merge of `8b73868`. Stall, IGNOTO and light reports merge at once as before. Only line touched outside my functions: the call of `finish()` in `ParallelTeam::run` now says whether the team closed with a proof |
| `a5a9ab8` | faster SHA-256 for the parallel writer and self-check (`sha256_veloce.hpp`: same function as `egdb_raw`'s, unrolled, words read in place, BMI2 rotations chosen at run time); checked on all lengths 0-300, random splits and 256 MiB |
| `9e9eeeb` | **the two file-hash passes at the same time**: the binary certificate is written to its `.tmp` file while it is encoded (a writer thread follows the encoder's hash pass) and re-read from the file while it is written (a reader thread follows the writer through a second descriptor of the same inode and hashes what it reads); then `fsync` and rename as `write_file_atomic`; the self-check gets the re-read bytes and the reader's verdict on their file hash and does everything else as before |

Unchanged: `verify/`, `egdb_raw/`, `core/`, `docs/REGOLE.md`, the certificate format (the bytes of a binary
certificate are those of the serial writer), the serial code paths (every change is under
`SOLVER_PARALLEL`; the legacy `dama_solver` is byte-identical: §5).

## 3. Measurements

### 3.1 Bench: one change at a time

The search varies ±20 % and more from run to run, and the tail grows with the certificate, so every
commit was measured on the **same archive**: the shards saved at the end of one real team of each exit
(measurement build, `DAMA_SERA_DUMP`; SAB_21_22_117 7.1 M certificate records, SAB_21_22_061 12.5 M) and
reloaded without a search (`DAMA_SERA_REPLAY`, `tools/sera/job.sh`). The bench reproduces the tail of the run
that produced the archive within 0.1 s, and the 3 runs of each row differ by less than 0.3 s. Tail in
seconds, median of 3 (jobs 37166 and 37170, cpu02, 28 cores; all 48 certificates accepted by the verifier):

| commit | SAB_21_22_117 | SAB_21_22_061 | step that moved (117 / 061) |
|---|---:|---:|---|
| `4dbe26b` before | 31.08 | 72.34 | |
| `8b73868` parallel merge | 23.36 | 46.17 | merge 11.64 → 3.95 / 34.92 → 9.28 |
| `899b9a7` parallel extraction | 15.61 | 31.20 | extraction 8.06 → 0.67 / 15.43 → 1.15 |
| `2a85a60` parallel writer, one-read re-read | 13.74 | 27.84 | encode+write+re-read 3.52 → 1.60 / 6.38 → 2.79 |
| `9d50c16` + `2ea1dda` parallel self-check, `mincore` aside | 7.34 | 15.00 | self-check 6.40 → 1.09 / 12.49 → 1.87; after it 1.04 → 0.02 / 2.09 → 0.04 |
| `01dfd30` no merge | 3.46 | 6.23 | merge 3.94 → 0.10 / 9.14 → 0.40 |
| `a5a9ab8` fast SHA-256 (235 → 335 MB/s on the node) | 2.86 | 5.13 | encode and self-check |
| `9e9eeeb` streamed write and re-read | **2.12** | **3.86** | write+re-read+self-check 2.07 → 1.33 / 3.60 → 2.33 |

### 3.2 Real runs, before and after

Job 37175, cpu02, 28 cores, `4dbe26b` (before) and `9e9eeeb` (after) interleaved, 3 runs each, every
certificate accepted by the unmodified verifier. Seconds, median of 3:

| step | 117 before | 117 after | 061 before | 061 after |
|---|---:|---:|---:|---:|
| archive merge / np-pe count | 8.81 | 0.11 | 19.89 | 0.37 |
| stats fold, `write_samples`, team destruction | 0.28 | 0.13 | 0.44 | 0.60 |
| extraction | 5.24 | 0.58 | 14.53 | 1.17 |
| encoding (with the streamed write and re-read after) | 2.71 | 0.77 | 5.96 | 1.63 |
| file write + fsync, rename | 0.14 | 0.04 | 0.28 | 0.08 |
| re-read (rest of it after the rename) | 0.36 | 0.09 | 0.77 | 0.20 |
| self-check | 5.27 | 0.30 | 12.27 | 0.62 |
| after the self-check, final files | 0.05 | 0.02 | 2.08 | 0.04 |
| **tail** | **22.85** | **2.03** | **53.99** | **4.69** |
| certificate records (M) | 5.7 | 6.4 | 12.4 | 13.6 |
| expansions (M) | 582 | 790 | 1 276 | 1 804 |

The tail went from 22.9 to 2.0 s on SAB_21_22_117 (−91 %) and from 54.0 to 4.7 s on SAB_21_22_061
(−91 %), with larger certificates in the "after" runs (the search varied the other way). Per run:
117 before 20.9-31.6 s, after 1.45-2.97 s; 061 before 50.2-62.7 s, after 4.04-4.93 s.

## 4. Memory

Peak resident memory, `memoria_picco_rss`, and its composition from `tratto.tsv` (job 37175):

| run | expansions | RSS at team end | peak during the tail | peak of the job |
|---|---:|---:|---:|---:|
| 061 before r1 / r2 / r3 | 1 154 / 1 735 / 1 276 M | 80.3 / 81.4 / 79.2 GiB | 95.1 / 96.7 / 94.3 GiB | 102.1 / 103.8 / 101.2 GB |
| 061 after r1 / r2 / r3 | 1 968 / 1 804 / 1 232 M | 98.3 / 97.9 / 80.0 GiB | 98.3 / 97.9 / 81.2 GiB | 105.5 / 105.1 / 87.2 GB |
| 117 before r1 / r2 / r3 | 582 / 487 / 745 M | 48.1 / 46.4 / 51.0 GiB | 56.2 / 54.4 / 59.1 GiB | 60.3 / 58.4 / 63.4 GB |
| 117 after r1 / r2 / r3 | 486 / 1 054 / 790 M | 46.8 / 57.7 / 47.9 GiB | 47.3 / 58.3 / 48.7 GiB | 50.8 / 62.6 / 52.3 GB |

Before, the merged map was built on top of the shards and the tail added 8 GiB (117) and 15 GiB (061) to
the RSS of the team end: the job's peak was in the tail. After, the tail adds at most 1.2 GiB (certificate,
index, re-read copy) and the **peak of the job is the end of the team** (table + archive shards + database
pages). At equal work the peak is lower: SAB_21_22_061 r3 after (1 232 M expansions) 87.2 GB against
101.2 GB for r3 before (1 276 M). The highest "after" peaks (105 GB) come from runs whose search expanded
1.8-2.0 G nodes and filled a larger archive during the team; none exceeds the 111 GB reference of the
mandate.

## 5. Checks

- **Legacy `dama_solver` byte-identical**: built from `4f3aaba` and from the branch in the same path, same
  SHA-256, in jobs 37160 (`4dbe26b`), 37166 (`2ea1dda`) and 37170 (`9e9eeeb`, the final tail code).
- **Parallel fixtures** (`solver/tests/parallel_fixtures.py`) green in release and under ThreadSanitizer,
  `tools/par/test_replay.py` green (37166, 37170). The fixtures are graph instances with text certificates,
  so job 37170 also ran the **L20 job under ThreadSanitizer** at 7 threads with a binary certificate
  (`tools/sera/tsan_l20.py`: every parallel path of the tail, lazy archive, streamed write and re-read):
  NON_PERDE, self-check OK, accepted by the unmodified verifier, no race reported.
- **Writer and reader against the serial ones** (`tools/sera/prova_certio.cpp`, run on the node): same bytes
  for 0 to 300 001 records across block boundaries, sorted and unsorted input, 2-28 threads; the parallel
  reader gives the same answer, the same message and the same decoded certificate as `read_binary` on valid
  files and on files damaged in the version, a header field, the header hash, a record byte, the tail, the
  file hash, truncated, extended, with a duplicate record, a bad genre, a duplicate exit; the fast SHA-256
  equals `egdb_raw`'s on all lengths 0-300, random splits and 256 MiB.
- **Same certificate and same self-check message at 1, 7 and 28 threads** (`tools/sera/negativo.py`, replay
  of the SAB_21_22_117 archive): undamaged, the certificate is byte-identical at every thread count (the
  extraction emits in key order); damaged before writing (`--test-errore-scrittura testimone`,
  `successore`) the self-check rejects it with the same message at 1 thread (serial self-check) and at 7 and
  28 (parallel). (`foglia` is not a damage on a NON_PERDE certificate with the real database: the record it
  relabels is a database leaf anyway, and every thread count accepts it alike.)
- **Every closing run accepted by the unmodified verifier**: all bench replays (30 in 37166, 18 in 37170)
  and all real runs of §3 (`tools/par/pilot.trial`).

## 6. What is left, and why

What remains of the tail (final code, real runs: SAB_21_22_061 4.7 s, SAB_21_22_117 2.0 s):

- **The file hash, one sequential SHA-256 pass over the certificate** (400-460 MB on slow exits): about
  1.2-1.5 s at 335 MB/s, now shared by the writer and the self-check instead of paid twice. It is fixed by
  the format (one hash of the whole file, `docs/CERTIFICATE_SPEC.md` 5.5). The node has no SHA instructions; a
  faster single-stream SHA-256 (hand-scheduled AVX2 message expansion, as in OpenSSL) could give perhaps
  another 1.3-1.5x on this pass. Not done.
- **Extraction, about 1.1-1.2 s**: classification (database reads) and successor generation of 12-14 M
  nodes on 28 threads, plus one barrier per level of the proof. It is work, not waiting.
- **End of team to `run_job` (0.6 s on real SAB_21_22_061 runs, 0 in the bench)**: `write_samples()` and the
  destruction of the 28 worker sessions of the team (`ParallelTeam` destructor) after `finish()`. Not
  measured in detail; it belongs to the team object, not to the tail functions.
- **Counting np/pe records of the shards (0.1-0.4 s)**: one parallel read of the whole archive for two
  statistics (`archivio_np`, `archivio_pe`). Could be counted at publication instead (search path, not mine).
- Outside this scope and still serial: process start, destruction of the session after `run_job` (TT and
  archive freed: 2-6 s on 48 GiB, `fasi.txt` of 37151), and the final verification by `dama_verify`.

**A decision for the user (not taken).** The self-check recomputes the file hash over the bytes it re-read.
After the streamed write the re-read bytes could instead be compared with the writer's buffer (a parallel
`memcmp`, ~0.1 s): if they are equal, the hash of the file is by construction the hash the writer computed and
stored. That would remove the last full SHA pass from the self-check (≈1.2 s on SAB_21_22_061), but the
self-check would no longer recompute the hash independently of the writer (it would only catch a hash fault
of the writer through the final verifier). The mandate forbids weakening the self-check, so this is left
to the user.

Notes for whoever continues:
- `statistiche.txt`: `memoria_archivio_allocata` is now the allocation of the team archive (the shards)
  when it is not merged; `tempo_fsync` no longer includes the certificate's own fsync (the streamed writer
  calls `fsync` itself); `tempo_scrittura` includes the encoding as before and `tempo_autoverifica` starts
  after the rename (the re-read overlaps the writing).
- A binary certificate is now written in key order by the extraction already; text certificates of the
  parallel binary (small jobs, graph instances) are also in key order, which the format allows (5.3).
- The bench (`DAMA_SERA_DUMP`/`DAMA_SERA_REPLAY`, measurement build only) reproduces the tail of a real run
  to within 0.1 s; the archive files of SAB_21_22_117 (4.6 GB) and SAB_21_22_061 (11.1 GB) are in
  `/scratch_local/<user>/sol/sera/dump/` on cpu02 (node-local disk, not in `/work`, not in git).

## 7. Archive memory

Second mandate (19 Nov): two exits open at 200 minutes with the manager (SAB_21_22_178, GNB_19_20_134) stop
as one job by `archivio_pieno` after about 5 G expansions (537 M records, the 48 GiB budget at 96 B per record;
`PARALLEL_TIME_FLOOR.md` §10.5). Goal: run at least 4 times longer in the memory of a normal job
(200 GB) without losing pace.

### 7.1 What a record holds, and what is needed

| field | bytes in the shard slot (`pair<Key, ArchRec>`, 48 B + 1 control byte) | read by the team | read by the extraction |
|---|---:|---|---|
| key (side + 3 × 32-bit masks) | 16 (13 used) | identity | identity |
| witness (one successor of the key) | 16 | no | yes, `scelta` records |
| rank (PERDE) | 8 | yes (ConfCerto rank) | yes (PERDE certificate) |
| `comp` | 4 | no (always 0 in the team) | no |
| np, scelta | 2 | np | both |
| padding | 2 | | |

The shards were power-of-two maps at 37-75 % load: **93-118 B per record** measured (`memoria_archivio_allocata`
/ records, job 37175), close to the 96 B of the budget.

- Only 6-7 % of the records end in the certificate (SAB_21_22_117: 6.4 M of 90 M; SAB_21_22_061: 13.6 M of
  223 M). The others are proofs of positions that the final strategy does not reach (X lines abandoned,
  transpositions, help that was not used). They cannot be told apart while the team runs: a record that is
  cold now may be the one the final line reaches, and a record dropped would be searched again by the team
  or, at extraction, by the serial supplementary search. Not dropping them.
- The witness need not be stored as a key: it is one successor of the record's key, so a short
  **fingerprint** of its key is enough to find it again among the successors when the extraction needs it.
  (Storing its *position* among the successors was tried first: it needs a successor generation when the
  record is published, and that alone cost the team a third of its rate, §7.3.)
- The rank of a PERDE record fits in 14 bits in practice (heights of the proof); larger ranks are kept in a
  side map. NON_PERDE records have no rank, so their 14 bits extend the witness fingerprint.

### 7.2 Compact team archive

`team_archive.hpp` (commits `ccbd199`, `365d44a`, `e9bd436`): a 16-byte slot (13-byte key; witness fingerprint,
22 bits for NON_PERDE, 8 for PERDE; np, scelta; 14-bit PERDE rank) plus a 1-byte control array; any capacity,
growth by 1.4x at 85 % load (load 61-85 %); home slot from the top bits of the hash (the low bits choose the
shard). The shard's lock, revision and archive header share one cache line. The team reads presence, np and
rank exactly as before, and publishes without generating anything. The extraction (NON_PERDE in parallel,
PERDE serially) and the merge, when one is needed, find each witness among the successors by its fingerprint;
when two siblings share it (NON_PERDE: ~n/4 M, PERDE: ~n/256 for n successors) they take the first that is
itself a witness of the same kind: archived NON_PERDE or a terminal that does not lose for X; archived PERDE
with a smaller rank or a terminal certainly lost (ranks decrease along the PERDE strategy, so it stays
acyclic). Any such sibling is a valid witness; the certificate is checked by the self-check and by the
unmodified verifier as always. The budget `--mib-archivio` counts 28 B per record in the parallel worker
(`PAR_ARCH_BYTES_PER_RECORD`, instead of 96).

### 7.3 Why the first versions slowed the team (bisection)

SAB_21_22_117 at 28 cores, same node, team rate (M expansions/s):

| variant | job | rate |
|---|---|---:|
| final tail (`FlatMap<ArchRec>` shards) | 37207 | 3.99 |
| final tail + one successor generation per new `scelta` record, under the shard lock | 37207 | 2.71 |
| compact archive interface on top of `FlatMap` (witness positions) | 37207 | 2.55 |
| compact archive (witness positions) | 37207 | 2.65 |
| compact archive with doubling growth and power-of-two capacity | 37206 | 2.60-2.64 |
| compact archive with load 50-75 % | 37203 | 2.49 |

The table layout, load factor and growth were not the cause; the successor generation at publication was
(~0.3 µs measured on one thread, but under the shard lock it lengthens the critical sections that already take
most of a team thread's time). Profile build (37204): the time in archive lookups was 2-3 % of thread time in
both versions. Hence the fingerprint.

### 7.4 Measurements

Job 37217 (cpu02, 28 cores, interleaved, every certificate accepted by the unmodified verifier; legacy
`dama_solver` identical to the reference, fixtures release and TSan, `test_replay`, `prova_certio` green). OLD is
the final tail of §1-6 (`FlatMap<ArchRec>` shards), NEW the compact archive (`e9bd436`; `180ea2a` then
removed the lookup counters, which TSan reported as a race with the lock-free parallel extraction in the L20
run of the same job: measurement only, the archive itself was not involved; job 37231 on `180ea2a`: TSan
fixtures, release fixtures, `test_replay` and TSan L20 green, no report).

| target | version | runs | team rate (M/s), median | archive B/record | archive allocated | peak RSS, median |
|---|---|---:|---:|---:|---:|---:|
| SAB_21_22_117 | OLD | 3 | 3.81 (3.75-3.99) | 70 | 3.3-6.6 GB | 50.5 GB |
| SAB_21_22_117 | NEW | 3 | 3.76 (3.73-3.82) | 21-27 | 1.1-1.6 GB | 44.8 GB |
| SAB_21_22_061 | OLD | 1 | 4.20 | 103.5 | 26.3 GB | 104.2 GB |
| SAB_21_22_061 | NEW | 1 | 4.05 | 26.3 | 4.3 GB | 78.2 GB |

(One run of each on SAB_21_22_061, as planned.) The difference in rate is within the
spread of the runs on SAB_21_22_117; the expansions of a run vary by a factor 2 between runs of the same
binary, so the archive sizes are compared per record.

Peak composition, SAB_21_22_061 (48 GiB table): table 51.5 GB, archive 26.3 GB (OLD) or 4.3 GB (NEW), the
rest (database pages, workers, tail buffers) 22-26 GB. In a 200 GB job with the same table, about 120 GB
remain for the archive: 4.2 G records at 28 B (the budget's figure; 26 B measured), against 537 M records at
96 B before, a factor 7.8.

### 7.5 The stuck exits

Same manifests as the 48 GiB runs that stopped by `archivio_pieno`, with `--mib-archivio 112640` (110 GiB) and a
search limit of 5100 s (`tools/par/_privati/whole_*_mem.json`), 28 cores, cpu02.

| exit | job | before: stop | now: end | expansions | rate | archive records | memory at the end of the team |
|---|---|---|---|---:|---:|---:|---:|
| SAB_21_22_178 | 37222 | `archivio_pieno` at 4.77 G | IGNOTO `budget_tempo` | 23.24 G (4.9x) | 4.45 M/s | 1.88 G | 151 GB |
| GNB_19_20_134 | 37233 | `archivio_pieno` at 5.91 G | IGNOTO `budget_tempo` | 22.61 G (3.8x) | 4.43 M/s | 1.27 G | 136 GB (peak 143 GB) |

Both stopped at the time limit of the test, not at the archive: the archive is no longer the limit within
5100 s. GNB_19_20_134 (with `7482ee2`): compact archive 32.4 GB, 25.6 B per record; the tail of the open exit
13.9 s instead of 118.5 s, peak 143 GB.

How far the same 200 GB go: the table takes 51.5 GB and the rest of the process (database pages, workers)
50-59 GB at the end of these runs, so about 80 GB remain for the archive. `--mib-archivio 81920` (3.07 G
records at the budget's 28 B) keeps the job under 200 GB and lets SAB_21_22_178 reach about 38 G expansions
and GNB_19_20_134 about 55 G at the same records per expansion: 8x and 9x their old stop. The 110 GiB of
these tests (4.2 G records) would pass 200 GB before filling.

37222 also showed a tail that the proof runs did not have: at an open exit the team archive was merged into
the serial `arch` (about 149 B per record there), although without the final closure nothing reads it. 113 s,
and a peak of 430 GB, more than twice the job's 200 GB. Since `7482ee2` the shards stay compact unless the
team's own tail reads `arch` (stall, final closure, light report); other consumers (children certificates,
archive file, hint report) merge when they run.

### 7.6 Not done, and what remains

- Partial spill to disk: not needed for the factor asked (4x), so not built. The natural cut would be per
  shard: the team reads only np and rank, the witness fingerprints are read only by the extraction, so a
  cold shard could keep a 1-bit np/PERDE set in memory and its slots on node-local disk; the extraction reads
  shard by shard already.
- A run that opens with the final closure, the children certificates or the archive file still merges into
  `arch` at about 149 B per record: with billions of records that consumer, not the team, is the memory limit.
  Reading the compact shards directly there (as the NON_PERDE extraction does) would remove it.
- Records that do not reach the certificate (93-94 %) are still all kept (§7.1).
