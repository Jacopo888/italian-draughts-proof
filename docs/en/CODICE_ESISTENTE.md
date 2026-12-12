> English translation of docs/CODICE_ESISTENTE.md as of commit c3577c1. The Italian original is the authoritative text.

# Existing code: what we can reuse and whom to learn from

Date: 2026-11-13. A survey document, not a design document: it does not change `DESIGN.md`.

The client's question: *"do we have to write the solver from scratch, or is there an existing one to adapt? What are our references?"*. In addition: which low-level techniques of the strong programs are worth bringing into the laboratory (phase 5).

## How it was done and how far to trust it

I searched the web for the repositories and read their READMEs, licences and source files, without cloning anything and without downloading archives or executables. Each statement carries one of these marks:

| Mark | Meaning |
|---|---|
| **[L]** | Read by me line by line, in a file present in the project (`third_party/`, `core/`, `egdb_raw/`) or quoted verbatim from a web page. |
| **[W]** | File or page opened on the web. The reading tool returns a summary of the file made by a small model, not the raw text: names of functions and structures are reliable, fine details (constants, exact conditions) must be rechecked before basing code on them. |
| **[D]** | Deduced from file names, comments or general knowledge. Not verified in this survey. |
| **[X]** | Not reached (page does not exist, 404, source not published). |

Most of the web reading was done by four sub-agents in parallel; I personally rechecked the points on which the conclusions rest (dctl, `Perft-Italian`, regular_table of KomoringHeights, Gigantua's licence, AndreaAcanfora's perft table, the local `egdb_intl` driver). The dates of the last commit on GitHub almost never appeared in the pages read: where missing, activity is indicated by the number of commits.

---

## Short answer

1. **There is no public solver to adapt.** No code read handles together the three requirements that distinguish ours (DESIGN 2.3, 4.5): *conditional* NON_PERDE ("does not lose") results with dependencies propagated through cycles, an archive of witnesses separate from the table, emission of certificates for an independent verifier. The closest on cycles is KomoringHeights (tsume-shogi), which however is GPL-3, tied to shogi (pieces in hand, mate length) and reconstructs the proof from the table at the end of the search, that is, exactly the mechanism that DESIGN 4.5 excludes as a basis.
2. **The df-pn core is small; the value lies elsewhere.** The MID loop of df-pn is a few hundred lines: adopting a foreign solver would make us inherit its table, its cycle handling and its way of extracting the proof, that is, the three parts we have to rewrite anyway. What is worth taking are **proven patterns**: table layout, replacement and garbage collection, separation of path-dependent results, virtual proof numbers for parallelism, lock-free database access.
3. **Recommendation: a hybrid, "written by us, copying named ideas".** Solver, manager and certificates from scratch; other people's code only where the licence allows it and where the piece is isolated (the `egdb_intl` driver already in `third_party/` as a reference for the format; Cake's database builder, in the public domain, as a basis for `retro/`; dctl's rules and perft vectors as test oracles outside the trusted base).
4. **A free check already done:** the perft table from the initial position published by the MIT project `AndreaAcanfora/dama` (depths 1–8) matches `core/PERFT.txt` number for number **[L, comparison done by me]**.

---

## Summary table

| Code | Licence | Language | Why it is of interest | Verdict | Verification |
|---|---|---|---|---|---|
| KomoringHeights (tsume-shogi) | GPL-3.0 | C++17 | df-pn with GHI, separate table for path-dependent results, GC by amount of work | adopt the ideas | W, partly L |
| YaneuraOu `mate_dfpn.hpp` | GPL-3 (D) | C++ | "repeated" marking of results that depend on a repetition | adopt the ideas | W |
| DeepLearningShogi `dfpn.cpp` | not seen (D: MIT) | C++ | compact df-pn (~1000 lines), clustered table | adopt the ideas | W |
| Benzene (Hex) DFPN / SPDFPN | LGPL-3.0 | C++ (Boost, Berkeley DB) | 1+ε thresholds, virtual bounds per thread, persistent DB of solved positions | adopt the ideas | W |
| SPOTS (Čížek, Sprouts) | MIT | C++ + Python/Ray | two-level parallel df-pn, virtual proof numbers, notifications between threads | adopt the ideas (readable and copyable code, but without cycles) | W |
| Morat (Ewalds) | MIT | C++ | tree PNS, adaptive garbage collection, refcount as virtual loss | adopt the ideas (secondary) | W |
| rlglab online-fine-tuning-solver | no visible licence | C++ | manager/workers architecture at job level | adopt the ideas (from the documentation only) | W, source X |
| Fuego df-pn | — | — | — | not useful (not found) | X |
| Takizawa, Othello solved (`reversi-scripts`) | GPL-3.0 | C++, Python | minimal proof tree, sorted and deduplicated file of bounds | adopt the ideas | W |
| Edax | GPL-3.0 | C | way-associative table with replacement by cost, striped locks, prefetch | adopt the ideas | W |
| Chinook | — | — | no code or proof data reachable | not useful as code | X |
| Pentago (Irving) | BSD | C++ | large verified computation: counter-based dependencies, block compression, sample verification | adopt the ideas | W |
| Malom (Nine Men's Morris, Gévay) | GPL-3.0 | C++/C# | counter-based retrograde analysis, sectors in a DAG, verification pass | adopt the ideas | W |
| Connect 4 (Pons) | AGPL-3.0 | C++ | minimal table | not useful | W |
| Scan 3.1 (Letouzey) | GPL-3 (from the README) | C++ | bitboard captures, TT in clusters of 4, RLE bitbase storing only quiet positions | adopt the ideas | W |
| GuiNN Checkers (Kreuzer) | CC BY-NC-SA 3.0 | C++ | 32-bit generator with 3/4/5 shifts (like ours) | not useful beyond confirmation | W |
| `egdb_intl` (Gilbert, 10×10) | Boost 1.0 | C++ | same author and format family as our database; LRU cache, conditional lookup | adopt the code as a reference for the format; adopt the ideas (conditional lookup); do not copy its global lock | **L** |
| CheckerBoard (Gilbert fork) + Fierz's `dama.c` | no visible licence | C | Fierz's Italian engine with priority filter; `Perft-Italian` folder | adopt the ideas (rules oracle) | W |
| Cake, `builddb4` builder (Halbersma copy) | Unlicense (public domain) | C | the only public 8×8 retrograde builder read | adopt the code or the ideas for `retro/` | W |
| dctl (Halbersma) | Boost 1.0 | C++23 | FID rules as constants, priority order as a tuple | adopt the ideas (rules oracle); `egdb/` to be read | **L** (rules), D (rest) |
| AndreaAcanfora/dama | MIT | TypeScript | published Italian perft | adopt the numbers as tests | **L** (table) |
| Stockfish | GPL-3.0 | C++ | clustered TT, mul_hi64 index, large pages, NUMA, PGO | adopt the ideas | W |
| Syzygy (`tbprobe.cpp`) | GPL-3 (in Stockfish) | C++ | lock-free mmap, sparse index, Re-Pair + Huffman | adopt the ideas | W |
| Gigantua (chess perft) | none | C++ | claims ~1,5–2 billion nodes/s | not useful (source not published) | X |

---

## 1. Proof-number solvers

### 1.1 KomoringHeights

- URL: https://github.com/komori-n/KomoringHeights — Doxygen documentation: https://komori-n.github.io/komoring-heights-docs/
- Licence: GPL-3.0 for `source/engine/user-engine` (the rest follows YaneuraOu) **[W]**. C++17, about 2 500 commits, 40 stars **[W]**.
- Files read and what they contain:
  - `ttentry.hpp`, class `Entry` **[W]**: one entry per cache line (`alignas(64)`, `static_assert` ≤ 64 bytes) with an 8-bit shared/exclusive lock, pn/dn, "amount" (estimate of the work spent), range of mate lengths proved/disproved, possible-repetition state, minimum visit depth (`min_depth_`), pointer to the parent, 64-bit mask for the elimination of double counting (`EliminateDoubleCount`). Exact, superiority and inferiority lookups (`LookUpExact`, `LookUpSuperior`, `LookUpInferior`) based on the dominance of pieces in hand: specific to shogi.
  - `transposition_table.hpp` **[W]**: memory split 75% "regular" table (path-independent results) and 25% repetition table (path-dependent results, key = hash of the path), the latter emptied at every new search. Only the regular one is saved to disk.
  - `regular_table.hpp` **[W, read by me]**: flat vector of entries, index `(hash_low32 * size) >> 32` (admittedly taken from Stockfish), collisions by circular linear probing. `CollectGarbage(ratio)`: samples 20 000 entries with stride 334, finds the "amount" threshold with `std::nth_element`, clears all entries below the threshold, halves the remaining amounts if too large (`CutAmount`), then compacts (`CompactEntries`) so as not to break the probing chains. Fill estimated by sampling (`CalculateHashRate`). Saving only of entries with amount > 10.
  - `komoring_heights.cpp` **[W]**: `SearchImpl` with a mechanism similar to TCA: if a child has a result taken from a smaller depth (`DoesHaveOldChild`), the thresholds are extended (`ExtendSearchThreshold`). Multiple threads with thresholds multiplied by `1,7 + 0,3·id` and a shared table (Lazy SMP style, **[D]**). The proof is **reconstructed from the table** at the end of the search (`GetMatePath`, `UpdateFinalPv`); no certificate, no verifier.
- Verdict: **adopt the ideas.** It is the best public reference for three things we need: (a) physical separation between unconditional results and path-dependent results, which corresponds to our distinction between the shared table and hypotheses local to the worker (DESIGN 2.3); (b) replacement and GC based on work spent, with a bonus for final results; (c) TCA-style threshold extension. Not the code: GPL-3, shogi domain, proof extracted from the table instead of from an archive of witnesses, no explicit propagation of hypotheses (path-dependent results are marked, not linked to the ancestors they depend on).

### 1.2 Other tsume-shogi solvers

- **YaneuraOu, `source/mate/mate_dfpn.hpp`** (https://github.com/yaneurao/YaneuraOu) **[W]**. Licence not seen in the pages read (**[D]** GPL-3). Despite the name it is a proof-number search on a tree without merging of transpositions, with a stack allocator without GC, designed (says the comment) for machines with about 1 TB. Two node variants, 32 and 16 bytes (children as 32-bit indices). Useful idea: a `repeated` flag propagated upwards; proofs that depend on a repetition **never enter the table**. It is the poor version of our propagation of hypotheses: useful as a first step and as a comparison in the laboratory. Note from the comment: a mutex per node costs too much (~80 bytes), better a set of mutexes indexed by bits of the hash. Verdict: **adopt the ideas**.
- **DeepLearningShogi, `usi/dfpn.cpp`** (https://github.com/TadaoYamaoka/DeepLearningShogi) **[W]**. About 1 000 lines, class `DfPn` with `dfpn_inner<or_node>`, table clustered per cache line with the high 32 bits of the key in the entry, replacement of the unsolved entry with fewer nodes searched; results that depend on the draw limit are marked `REPEAT`. Licence not seen in the file (**[D]** MIT). Verdict: **adopt the ideas** — the shortest and most readable complete df-pn found, good to read before writing ours.
- **libosl `osl::checkmate::Dfpn`**: only documentation found (path encoding, `DfpnPathRecord`, cycle detection) **[D]**; source and licence not read.

### 1.3 Benzene (Hex): DFPN and SPDFPN

- URL: https://github.com/cgao3/benzene-vanilla-cmake (CMake port of Benzene from SourceForge). LGPL-3.0, C++, ~1 300 commits **[W]**. Depends on Boost, Berkeley DB and the SmartGame library.
- `src/solver/DfpnSolver.cpp` **[W]**:
  - `DfpnBounds` (phi, delta) with a consistency check.
  - Child threshold: `GetDeltaBound(d) = max(d+1, d·(1+ε))`, ε defaulting to 0 — the 1+ε formula of Pawlewicz–Lew, already among the laboratory's candidates.
  - Progressive widening of children (`ComputeMaxChildIndex`).
  - Table with a shared lock for reading and an "upgrade" lock for writing; solved entries are not overwritten.
  - **Persistent DB** of solved positions (`DBRead`/`DBWrite`, consulted before the table, with `DB_VERSION` against old files, periodic saves).
  - **Parallel (SPDFPN)**: `TopMid` protected by a mutex released while the thread runs `MID` on a subproblem below a work threshold (`m_threadWork`, default 1000); the per-thread **virtual** bounds live in a separate table (`VirtualBoundsTT`, `m_vtt`).
  - No cycle handling: Hex has none.
- Not read: `DfpnHashTable`, `DfpnDB` (**[X]** for this survey).
- Verdict: **adopt the ideas** — TopMid/MID scheme, virtual bounds in a separate table, versioned DB of solved positions. Not the code: LGPL with Boost and Berkeley DB, against the "no external dependencies" rule (DESIGN 4.1), and without cycles.

### 1.4 Fuego

I did not find a df-pn source for Fuego; the GitHub URL tried returned 404 **[X]**. I recall a generic proof-number search in the SmartGame library, but it is not verified. Verdict: **not useful** (nothing confirmed).

### 1.5 Morat (Timo Ewalds)

- URL: https://github.com/tewalds/morat. MIT, C++, 137 commits **[W]**.
- `hex/agentpns.h` **[W]**: multi-threaded PNS **on a tree, without a transposition table**; node with 32-bit phi/delta, `work`, `refcount`; `refdelta() = delta + refcount` (virtual loss for the threads); `CompactTree` with garbage collection and compaction, adaptive threshold (×1,3 / ×0,9); epsilon 0,25; short alpha-beta search at the leaves. The `.cpp` files were not read.
- Verdict: **adopt the ideas**, of secondary importance: refcount as virtual loss, adaptive GC. No cycles, no transpositions.

### 1.6 rlglab (Wu et al.): Killall-Go

- URL: https://github.com/rlglab/online-fine-tuning-solver **[W]**. No visible licence (LICENSE: 404) ⇒ all rights reserved until clarified. Requires an NVIDIA GPU. Manager and workers communicate through a message service; the jobs generated by the manager are in a `.jobs` file; the solution trees are published in SGF.
- The `game_solver/` folder was not readable (404) **[X]**: I did not see the solver code nor the word df-pn/PNS in the README.
- Public job-level PNS code (Connect6/NCTU6): not found **[X]**.
- Verdict: **adopt the ideas** from the documentation (`docs/` on the distributed solver) for the manager (DESIGN 4.6). No code: no licence, GPU, Go domain.

### 1.7 Čížek: parallel Sprouts (SPOTS)

- URL: https://github.com/cizektom/spots. MIT, Copyright 2025 Tomáš Čížek **[W]**. C++ extension (`modules/spots_cpp`) plus a Python/Ray layer, 2 commits.
- Paper: Čížek, Balko, Schmid, "Massively Parallel Proof-Number Search for Impartial Games and Beyond", AAAI 2026, arXiv 2511.10339; claims a speed-up of 332,9× on 1 024 cores (figure from the paper, reported and not read by me).
- Files in `include/spots/solver/`: `basic_pns.hpp`, `dfpn.hpp`, `dfs.hpp`, `parallel_dfpn.hpp`, `parallel_group.hpp`, `pn2s.hpp`, `pns_tree_manager.hpp`, `heuristics.hpp`, `solver.hpp` **[W, list checked by me]**.
- `parallel_dfpn.hpp` **[W]**: two levels — a master assigns jobs to Ray workers on several nodes; inside the worker, shared-memory threads. With `branchingDepth > 0` the threads share an upper tree under a mutex: each takes the most promising node, marks it, releases the mutex, runs df-pn on a private copy, comes back to update. With `branchingDepth == 0` it is Kaneko's PDFPN. Virtual proof numbers: the number of threads working on a child is added to its complexity. A "mailbox" per thread notifies the others when a node is proved, so that they back off. Fixed-capacity table, without GC.
- Verdict: **adopt the ideas** (with the legal possibility of copying fragments, being MIT). It is the most modern public reference for distributing work, already among the candidates of DESIGN phase 5 ("Čížek 2025 scheme"). Not the system: impartial games without cycles, no certificates, Ray/Python excluded from our dependencies.

### 1.8 Other PNS code linked to solved games

- `davda54/pn-search` (Gomoku, GPL-3.0, C++) **[W, README only]**: PNS with Allis's dependency-based search (threats), not cycles. Not useful.
- Fanorona, Awari, Connect6, Lines of Action, Breakthrough: no public PNS source found **[X]**. Awari was solved by retrograde analysis; there is a VU dataset (DOI 10.48338/vu01-11wjke), not code.
- No general df-pn + GHI library found. The real "source" for GHI remains the papers of Kishimoto–Müller (AAAI 2004; Information Sciences 2005) and Kishimoto 2010 (TCA), also cited by KomoringHeights in its `docs/refs.md` **[W]**.
- OpenSpiel: not checked.

---

## 2. "Solved game" projects

### 2.1 Othello (Takizawa 2023)

- `eukaryo/reversi-scripts` (https://github.com/eukaryo/reversi-scripts): GPL-3.0, C++ and Python, 19 commits **[W]**. Pipeline from the README: solvability check at 50 empty squares from accumulated knowledge; "ideal" alpha-beta search that records the number of nodes and the minimal leaves needed for the proof; construction of bounds from the root down to 50 empties; **compression of everything into a single large sorted and deduplicated file**; a never-losing player built from that file plus Edax. I did not see the modifications to Edax (`edax-reversi-AVX-v446mod2`) **[X]**. The "verification" is a consistency check between predicted and proved bounds, not an independent verifier.
- Verdict: **adopt the ideas** — the minimal proof tree as an object to keep, and the sorted/deduplicated file of results as an archive format (akin to our deduplicated certificates, DESIGN 4.7).

### 2.2 Edax

- https://github.com/abulmo/edax-reversi, GPL-3.0, C **[W]**.
- `hash.c` **[W]**: entries with the whole position, lower/upper bounds, two moves and a `draft` field that packs date, cost (nodes spent), depth and selectivity; buckets of `HASH_N_WAY` consecutive entries aligned to 32 bytes; **striped locks** chosen with `hash_code & spin_mask` and a double check; replacement of the entry with minimal `draft`; `hash_prefetch`.
- `endgame.c` **[W]**: specialised solvers for the last moves (`solve_1`…`search_solve_4`), parity ordering, variants of `count_last_flip` chosen at compile time (scalar, BMI2, AVX-512).
- Not read: `ybwc.c` (parallel), `flip_avx_ppfill` **[X]**.
- Verdict: **adopt the ideas** — replacement by cost, striped locks instead of one lock per entry, whole position in the entry (as DESIGN 4.3 wants), specialised solvers near the leaves (for us: near 10 pieces, where the cost is dominated by database reads).

### 2.3 Chinook (Schaeffer)

- No proof code, construction code or proof-tree data found. `webdocs.cs.ualberta.ca/~chinook` redirects to a staff listing page **[X]**.
- There is a copy of `code.c` (database access only) at https://github.com/rhalbersma/chinook, without a visible licence **[W, listing only]**.
- Verdict: **not useful as code**. The papers remain the reference (already in the notes `checkers_proof_lineage.md`).

### 2.4 Pentago (Geoffrey Irving)

- https://github.com/girving/pentago, BSD licence, data (3,7 TB) in the public domain, C++ with Bazel, ~850 commits **[W]**. The README cites about 4 hours on 98 304 threads of a Cray.
- `end/compute.cc` **[W]**: the space is divided into sections by number of stones; each line of a section is a job (`schedule_compute_line`, `compute_microline`); **dependency counters** (`missing_input_blocks`, `missing_microlines`, `unsent_output_blocks`) start the jobs when the inputs are ready; values packed in pairs of bitboards (wins / does not lose); canonicalisation by symmetry; blocks compressed before sending.
- `data/filter.cc`, `compress.cc` **[W]**: prefilter (context permutation, wavelet, ternary packing of 5 values per byte) followed by zlib or lzma.
- `end/verify.cc` **[W]**: **sample** verification — random positions recomputed from scratch under all rotations. It is not a certificate.
- Verdict: **adopt the ideas** — the best public example of a large, well-engineered distributed computation: dependency-counter scheduling (useful for the manager and for `retro/`), "compress then send", independent sample verification as a sanity check in addition to our certificates. Not the MPI layer and the specific structures.

### 2.5 Malom (Nine Men's Morris, Gévay–Danner)

- https://github.com/ggevay/malom, GPL-3.0, C++ (solver) and C# (controller), Windows only **[W]**.
- `Malom_megoldas/retrograde.cpp` **[W]**: `solve(id)` in three phases; each cell holds either a **counter of unsolved children** or a value; the counter goes down when a child is solved and at zero the position is lost; on-disk bucketed queue. No threads in the file: the parallelism is among processes launched by the C# controller according to the DAG of sectors, limited by free RAM. Separate verification pass (`verify.cpp`).
- Verdict: **adopt the ideas** for `retro/`: child counters, sectors ordered by dependencies, a posteriori verification. Not the code (GPL-3, Windows).

### 2.6 Connect 4 (Pascal Pons)

- https://github.com/PascalPons/connect4, AGPL-3.0, C++ **[W]**. `TranspositionTable.hpp`: two parallel arrays of truncated keys and values, prime size, always overwrite. `MoveSorter.hpp`: insertion sort on a small array.
- Verdict: **not useful** — didactic, and the AGPL licence discourages any copying.

---

## 3. Draughts engines

### 3.1 `egdb_intl` (Ed Gilbert) — already in the project

- URL: https://github.com/eygilbert/egdb_intl; copy in `third_party/egdb_intl/`. **Boost Software License 1.0** **[L, `LICENSE_1_0.txt`]**: permissive, it can be copied and modified keeping the notice.
- What I read **[L]**, `egdb/egdb_wld_tunstall_v2.cpp`, function `dblookup` (lines 530–740):
  - counts pieces and kings, rejects material beyond `MAXPIECES`/`MAXPIECE` with `EGDB_SUBDB_UNAVAILABLE`, swaps the colours if white material dominates (`needs_reversal`, `reverse`);
  - computes the index within the slice (`position_to_index_slice`, in `builddb/indexing.cpp`, with binomial coefficients);
  - if the side to move is not stored but the other one is, returns `EGDB_UNKNOWN` (the same phenomenon that DESIGN 4.4 observed in the Italian one);
  - for files loaded entirely into memory ("autoload") no lock: binary search on the sub-indices and direct read;
  - for the others, **a single global mutex** (`egdb_lock`) protects the LRU cache of 4 KB blocks (`update_lru`, `load_blocknum`) and the sub-index search; run-length decoding (tables `runlength_table`, `value_runs_v2`) happens outside the lock;
  - **conditional lookup** (`cl`): if the block is not in the cache it returns `EGDB_NOT_IN_CACHE` instead of reading the disk.
- Verdict: **adopt the code** as a reference for the format (it already is, for `egdb_raw/`); **adopt the idea** of the conditional lookup for `egdb/` (not trusted): in df-pn an expensive read can be postponed by initialising the node with a heuristic and asking for the true value only when the node becomes critical. **Do not** copy the global lock: with 28–112 threads it becomes a bottleneck (**[D]**, to be measured). `egdb_raw/` already uses `mmap` **[L, README]**, so block caching is delegated to the kernel's pages.

### 3.2 Scan 3.1 (Fabien Letouzey, 10×10)

- Copy: https://github.com/rhalbersma/scan (2019 version). GPL-3 according to the README; the LICENSE file gave 404 **[W]**.
- `gen.cpp` **[W]**: captures first, quiet moves only if there are none; first jumps for all men together with bitboard shifts; recursion per piece that removes the captured piece from the defenders' mask (so it is not jumped twice); for kings, precomputed ray tables. Elimination of duplicates with a test on the direction.
- `tt.cpp` **[W]**: 16-byte entries (`static_assert`), 32-bit lock, date, move, score, depth; clusters of 4; replacement by age/depth; races between threads tolerated.
- `bb_base.cpp`, `bb_comp.cpp` **[W]**: 2-bit W/L/D bitbase, byte RLE compression, 256-byte blocks with an index of the start of each block, binary search on the block and linear scan of the runs. **`probe` resolves positions with a capture by recursing on the successors: only quiet positions are stored.** It is exactly the problem of our domain (DESIGN 2.5), solved in the same way.
- `thread.cpp` **[W]**: input/output only; in the file read Scan appears to have a single search thread.
- Verdict: **adopt the ideas** (clusters of 4 with a short lock, quiet-only bitbase with resolution through successors, small blocks with an index). Not the code: GPL-3 and 10×10 geometry with flying kings.

### 3.3 GuiNN Checkers (Jonathan Kreuzer)

- https://github.com/jonkr2/GuiNN_Checkers, licence **CC BY-NC-SA 3.0** **[W]**.
- `movegen.cpp` **[W]**: `uint32_t P[2]`, `K`, shifts of 3, 4, 5 with masks, `GetMovers`/`GetJumpers`, recursive captures with XOR of the captured piece. It is the same family as our `core/`.
- Verdict: **not useful** beyond confirming that our scheme is the standard one. Non-commercial and share-alike licence: not to be copied.

### 3.4 Repositories of Ed Gilbert and Martin Fierz

- Gilbert's public repositories **[W]**: `CheckerBoard` (C, very active: updated on 12-11-2026), `egdb_intl`, `GuiNN_Checkers` (fork with an interface to the Kingsrow databases: `egdb.h`, `kr_db.cpp`), `GuiCheckers`. **Neither Kingsrow nor the database builder is public.**
- `CheckerBoard` (https://github.com/eygilbert/CheckerBoard) **[W]**: no visible licence ⇒ all rights reserved. It contains Fierz's `source/dama.c` (Italian draughts engine, 2002), `simplech.c`, `CB_movegen.c` (square-based generator for the GUI, English rules), the file `11_man_italian.pdn` and a `Perft-Italian` folder which, in the view I checked, contains only `Perft-Italian.vcxproj` and `.filters` **[W, checked by me]**: the source of Gilbert's Italian perft is not there (perhaps elsewhere in the repository, not found).
- `dama.c` **[W]**: a "dama italiana: clean up capture list" filter that applies most pieces, preference for capturing with a king, most kings, first king. I did not verify whether it blocks the capture of kings by men, nor whether the fourth rule looks at the first king only or at the whole sequence (the open point of DESIGN 8.1).
- Cake (Fierz's English engine): copy at https://github.com/rhalbersma/cake, **Unlicense** (public domain) **[W]**; Fierz's page also announces https://github.com/martinfierz/cake (not opened). `builddb4/dbmain.c` **[W]**: retrograde builder for English checkers — slices indexed by (men and kings per colour, rank of the most advanced man of each colour, side to move); passes: initialisation, `resolvecaptures`, passes that descend into slices already built (promotions and advances of the leading man), fixed-point propagation, residue = draw. 2 bits per position, one thread, `VirtualAlloc` (Windows only). `index.c`, `lookup.c`, `compressdb3/` not read.
- Verdicts: CheckerBoard and `dama.c` — **adopt the ideas** as a rules oracle and a source of test games; no code (no licence). Cake `builddb4` — **adopt the code or the ideas** for `retro/`: it is in the public domain and the only public 8×8 builder read; the indexing by rank of the leading man is exactly what is needed to bound the slices. The rules part must be rewritten (Italian captures, a man that does not capture a king) and made portable and parallel. Caution: `retro/` must be an oracle independent of `core/`; adapting it from Cake is compatible with this, as long as the rules come from `REGOLE.md`.

### 3.5 Open-source ITALIAN draughts engines or generators

- **AndreaAcanfora/dama** (https://github.com/AndreaAcanfora/dama): MIT, TypeScript plus Python for training, 13 commits **[L, page]**. 32-bit masks, FID priority in four points (the fourth phrased as "the king that comes first in the sequence": whether it means the first king only or the lexicographic comparison is unclear). Perft from the initial position: 7, 49, 302, 1 469, 7 361, 36 473, 177 532, 828 783 (depths 1–8). **Matches `core/PERFT.txt`** **[L, my comparison]**. Caveat: from the initial position up to depth 8 the priorities involving more kings never come into play, so the agreement says nothing about point (4) of the priorities.
- **dctl** (Rein Halbersma, https://github.com/rhalbersma/dctl): Boost 1.0, C++23, header-only, ~1 970 commits, pre-alpha **[W]**. `core/rules/italian.hpp` **[L, text quoted in full]**: FID 2008 rules as constants with article number; precedence as a tuple `(num_captured_pieces, is_with_king, num_captured_kings, piece_order)`; `is_long_ranged_king = false`, `is_backward_pawn_jump = false`, `is_superior_rank_jump = true` (art. 5.3b — the name is ambiguous: it probably signals that there is a rank restriction on captures, that is, a man does not capture a king, but it must be checked in the code of the actions), `max_repetitions = 4`, `max_reversible_moves = 80`. The `egdb/` folder (`binomial`, `build`, `database`, `index`) suggests a generic retrograde builder **[D, names only]**.
- Other search results (nada-attia/dama, bocaletto-luca/dama, JohnDev19/Dama-with-AI, py-draughts, rapid-draughts, kish): not opened; from the snippets they look like interfaces or other variants **[D]**.
- No strong public Italian engine in C/C++; Kingsrow Italian is closed.
- Verdict: **adopt the ideas** — dctl and `dama.c` as third and fourth opinions on the rules for the tests (outside the trusted base: the generators of the base remain written from `REGOLE.md` alone, DESIGN 4.2); the perft table as an external test already passed.

### 3.6 Open retrograde builders for 8×8

Besides Cake `builddb4` (above) I found no readable ones: `EndlessLethe/DeepDraughts` (Russian/Brazilian) gave 404 **[X]**; `ceebo/fairygen` exists but game and content not verified; Fierz's 8-piece builder, reported on damforum as downloadable from fierz.ch, I did not find on the page **[X]**.

---

## 4. Low-level techniques

Stockfish is GPL-3.0 **[W, header of `bitboard.cpp`]**: copying its code makes the whole binary that contains it GPL-3. The techniques below are short patterns, easy to rewrite: we take the ideas.

### 4.1 Transposition table

- **Stockfish `tt.h`/`tt.cpp`** **[W]**: 8-byte entry, 32-byte cluster (`static_assert`) with 3 entries and a 64-bit word containing three 21-bit key fragments; index `mul_hi64(key, clusterCount)` (no modulo, any size); 5-bit age; replacement of the minimum of `depth − 8·age`. "Relaxed" atomic fields, races **tolerated** (no XOR trick): a wrong move is rechecked before use. `clear()` has each thread zero its own slice, so pages are born on the right NUMA node.
- **For us** tolerance of races must be weighed differently. A torn entry cannot falsify the proof — the verifier would reject it — but it can waste a lot of work or make it impossible to extract the certificate. DESIGN 4.3 already wants the whole position (96 bits + side to move) in the entry: with 12–13 bytes of key plus pn, dn, work and state, the natural entry is 24–32 bytes, 2–4 per half cache line. For consistency: striped locks (Edax), a per-entry lock in one byte (KomoringHeights), or seqlock / XOR check (**[D]**, no code read uses it). The choice is a laboratory experiment.
- **Prefetch**: in df-pn the children are known as soon as the moves are generated; requesting their cache lines before reading them is the most obvious gain (Stockfish uses it through `get_cluster`, Edax has `hash_prefetch`) **[W]**. No source read measures the gain.

### 4.2 Large pages and NUMA

- **Stockfish `memory.cpp`** **[W]**: on Linux rounds up to 2 MB, aligned `mmap` and `madvise(MADV_HUGEPAGE)`; explicit `MAP_HUGETLB` path with 1 GB pages only if requested; on Windows `VirtualAlloc(MEM_LARGE_PAGES)`.
- **Stockfish `numa.h`** **[W]**: topology read from `/sys/devices/system/node/`, threads pinned with `sched_setaffinity`, `NumaReplicated<T>` = one copy per node of read-only data, built by a thread already pinned to that node (first touch). No libnuma.
- **For us**: table in large pages; a copy per NUMA node of the hot parts of the database and of the indices (already in DESIGN phase 5); pinned threads. It is all within the perimeter of DESIGN 4.6 ("explicit affinity") and it is code of a few dozen lines. The cluster does not confine jobs (DESIGN 3.1), so affinity must be set by us.

### 4.3 Access to the endgame database

- **Syzygy, `src/syzygy/tbprobe.cpp` in Stockfish** **[W]**: read-only `mmap(MAP_SHARED)` with `madvise(MADV_RANDOM)`; lazy mapping with an atomic flag and a mutex only for the first opening, then **no lock**; data aligned to 64 bytes; **sparse index** (`sparseIndex[]` every `span` values gives block and offset, without binary search); inside the block canonical Huffman on Re-Pair symbols with a shortcut on symbol length (`decompress_pairs`); binomial indexing with symmetries.
- **Comparison** with the Kingsrow v2 format (**[L]**, `egdb_intl`): binary search on the block and sub-block indices, then a linear scan of run bytes through catalogue tables. Scan does the same on a small scale.
- **For us**: `egdb_raw/` (trusted) stays simple and as it is. The ideas serve `egdb/` (not trusted): no lock in the hot path; a denser index built in memory at opening instead of binary search; recoding of the most used slices into a direct-access format (2 bits per position where memory allows — with 503 GiB, the hot slices can be held uncompressed) — an idea already present in DESIGN phase 5 ("in-memory recoding"). The 320 000 random reads per second measured must first be broken down (index, page faults, decoding) with `perf`: no source read gives a comparison figure.
- **PEXT/PDEP** (BMI2, fast on Cascade Lake **[D]**): in draughts there are no long-range pieces, so no "magic bitboards"; useful instead for the combinatorial indices of the database (compressing the free squares after removing the pieces of the other colour). Expected gain: small and constant on the index computation.

### 4.4 Parallelism

- Stockfish's Lazy SMP: shared table with tolerated races, threads searching the same tree **[W]**. KomoringHeights does something analogous by varying the thresholds per thread **[W]**.
- Benzene SPDFPN and SPOTS: **virtual** bounds/proof numbers to steer threads away from the same subtree; jobs below a work threshold; notification of threads when a node is proved **[W]**.
- Pentago: dependency counters that start jobs; Malom: separate processes according to a DAG, limited by RAM **[W]**.
- Work-stealing queues (Chase–Lev), shared memory between processes with `shm_open`/`MAP_SHARED`, `mbind`/`set_mempolicy` as direct system calls: not read in code in this survey **[D]**.

### 4.5 Compilation, benchmark and profiling

- **Stockfish `Makefile`** **[W]**: `profile-build` = build instrumented, run `bench`, rebuild with the profile (`-fprofile-use -fno-peel-loops -fno-tracer` with gcc; `llvm-profdata merge` with clang); LTO (`-flto=full` with clang; with gcc ≤ 13 `-flto-partition=one`); `pext=yes` adds `-DUSE_PEXT -mbmi2`.
- **`benchmark.cpp`** **[W]**: `bench` with fixed positions, fixed table and threads, fixed depth; the node total acts as a signature that must not change after a speed-only change **[D for the signature]**.
- **For us**: a fixed single-threaded `bench` for `core/`, `egdb/` and `solver/`, with a signature (nodes, certificates produced); also used as the workload for PGO; a fixed `-march=cascadelake` instead of `native` for a reproducible binary.

### 4.6 Perft

- The gap of 35 against 140 million leaves per second cannot be interpreted until Gilbert's machine and conventions are known (bulk counting at the last level? hash table in the perft?). His `Perft-Italian` source turned out not to be readable **[X]**.
- Known techniques: bulk counting at the last level (`core/` already has `count_successors`), hash table in the perft, specialisation by side to move with templates. **Gigantua** (chess) claims 1,47–2,05 billion nodes per second with cores fixed at 4,5 GHz, but the source is not published ("SOURCECODE WILL BE OUT SOON!") and there is no licence **[W]**: not useful.
- For the solver perft matters little: in df-pn the cost per node is dominated by the table, the database and the handling of children. The generator must be measured *inside* the solver before optimising it.

---

## 5. Licences: what they mean for us

| Licence | Code | Consequence if we copy code |
|---|---|---|
| Boost 1.0 | `egdb_intl`, dctl | Free, it is enough to keep the notice. |
| MIT, BSD | SPOTS, Morat, Pentago, AndreaAcanfora/dama | Free, keep the notice. |
| Unlicense | Cake (Halbersma copy) | Public domain. |
| LGPL-3 | Benzene | Possible as a separate library; with its dependencies (Boost, Berkeley DB) it violates DESIGN 4.1 anyway. |
| GPL-3 | Stockfish, Syzygy in Stockfish, KomoringHeights, Edax, Scan, Malom, reversi-scripts | The whole program that incorporates it becomes GPL-3. |
| AGPL-3 | Connect 4 (Pons) | Like GPL, plus the obligation towards those who use the program over a network. |
| CC BY-NC-SA | GuiNN Checkers | Non-commercial: to be avoided. |
| none declared | CheckerBoard / `dama.c`, rlglab, Gigantua, Chinook `code.c` | All rights reserved: reading only. |

The project has not yet chosen a licence (I did not find one declared in the documents read). If one day the software is published (DESIGN 1, point 2), it is simpler not to have to inherit the GPL: this is why the recommendations below take **ideas** from GPL code and **code** only from permissive code.

---

## 6. Recommendation

**Hybrid: solver, manager and certificates written by us; ideas taken with name and address; other people's code only in isolated pieces and with a permissive licence.**

Why not adopt a whole solver, argued from what was read:

- **KomoringHeights** is the only one with serious cycle handling, but it entrusts it to a repetition table emptied at every search and to a possible-repetition flag; it does not keep the set of hypotheses that a result needs, which for us is the heart of correctness (DESIGN 2.3). Its table is built around shogi's dominance of pieces in hand; the proof is reconstructed at the end of the search. We would be left to remove half the program and rewrite the other half, under GPL-3.
- **Benzene** has the right parts for parallelism and a DB of solved positions, but no cycles, and it brings Boost and Berkeley DB.
- **SPOTS** is MIT and modern, but has fixed capacity without GC, no cycles, and the distributed part depends on Ray.
- The df-pn MID core that we would save is worth a few hundred lines; what is costly — conditional dependencies, archive of witnesses, certificates — nobody provides.

Concrete pieces to take:

1. **Code**: no solver. `egdb_intl` remains the reference for the format (already used). Cake `builddb4` (public domain) as a starting point for `retro/`, with the rules rewritten from `REGOLE.md`.
2. **Test oracles** (outside the trusted base): AndreaAcanfora's perft (already in agreement), Fierz's `dama.c` and dctl's `italian.hpp` for the capture priorities, `11_man_italian.pdn` as test games. Useful above all for the fourth priority (DESIGN 8.1), where purpose-built positions are needed.
3. **Reading to do before writing `solver/`**: DeepLearningShogi's `dfpn.cpp` (short and complete df-pn); KomoringHeights' `ttentry.hpp`, `transposition_table.hpp`, `regular_table.hpp`, `repetition_table.hpp`; Benzene's `DfpnSolver.cpp`; SPOTS' `parallel_dfpn.hpp` and `pns_tree_manager.hpp`; the papers of Kishimoto–Müller and Kishimoto 2010.

---

## 7. The ten most useful things for the laboratory (in order)

Where a source measured a gain I cite it; otherwise I indicate only the type of gain expected.

| # | Technique | Where it can be seen | Type of gain expected |
|---|---|---|---|
| 1 | **Table with entries clustered in the cache line, `mul_hi64` index, prefetch of the children as soon as generated**; whole position in the entry as DESIGN 4.3 wants | Stockfish `tt.cpp`; Scan `tt.cpp` (clusters of 4 × 16 bytes); Edax `hash.c` (`hash_prefetch`); KomoringHeights `regular_table.hpp` (index) | fewer memory waits per node: it is the dominant latency in a table of hundreds of GiB |
| 2 | **Replacement and GC by work spent**, with a bonus for final results, threshold chosen by sampling with `nth_element`, compaction | KomoringHeights `ttentry.hpp`, `regular_table.hpp::CollectGarbage`; Edax `hash.c` (`draft` with cost) | less re-exploration with limited memory ("table policy" candidate of DESIGN phase 5) |
| 3 | **Physical separation of path-dependent results** from unconditional ones; as a baseline, the `repeated` flag that prevents storing in the table proofs dependent on a repetition | KomoringHeights `repetition_table.hpp`; YaneuraOu `mate_dfpn.hpp` | correctness at low cost; measurable comparison with full propagation of hypotheses |
| 4 | **1+ε thresholds and TCA-style extension** when a child has a result taken from a smaller depth | Benzene `GetDeltaBound`; KomoringHeights `ExtendSearchThreshold`, `DoesHaveOldChild` | fewer branch switches and less re-exploration; guaranteed progress on cycles |
| 5 | **Database without locks in the hot path**: `mmap` with `MADV_RANDOM`, dense index built at opening, hot slices recoded uncompressed in memory, one copy per NUMA node | Syzygy `tbprobe.cpp`; Stockfish `NumaReplicated`; counter-example: the global mutex of `egdb_intl::dblookup` | more reads per second per thread and linear growth with the threads |
| 6 | **Conditional lookup**: if the data is not already in memory, return "not in cache" and initialise the node with a heuristic; the real read only on critical nodes | `egdb_intl` `dblookup(..., cl)` → `EGDB_NOT_IN_CACHE` | fewer expensive reads on branches that df-pn abandons |
| 7 | **Virtual proof numbers and jobs below a work threshold** for parallelism within a node; notification of threads when a node is proved | Benzene `VirtualBoundsTT`, `TopMid`/`MID`; SPOTS `parallel_dfpn.hpp` (mailbox); Morat `refdelta` | parallel efficiency; SPOTS claims 332,9× on 1 024 cores on Sprouts (figure from the paper, game without cycles) |
| 8 | **Versioned persistent archive of solved positions** and a final sorted and deduplicated file | Benzene `DBRead`/`DBWrite` with `DB_VERSION`; reversi-scripts (`convert-abtree-all.py`) | reuse of lemmas across jobs and restarts; smaller certificates |
| 9 | **Large pages, threads pinned per NUMA node, parallel first-touch zeroing; PGO + LTO with a fixed `bench` with signature** | Stockfish `memory.cpp`, `numa.h`, `tt.cpp::clear`, `Makefile` (`profile-build`), `benchmark.cpp` | fewer TLB misses; faster code from the same source; speed regressions visible immediately |
| 10 | **Sliced retrograde builder** (rank of the leading man), child counters, dependency-counter scheduling, independent sample verification | Cake `builddb4/dbmain.c`; Malom `retrograde.cpp`; Pentago `end/compute.cc`, `end/verify.cc` | a correct and parallel `retro/`; a basis for our own database in the fallback case (DESIGN 4.4) |

Outside the ranking, at zero cost: the public perft table agreeing with ours up to depth 8 (already done), and the positions built from `dama.c` and dctl for the fourth capture priority.

---

## 8. What I could not verify

- **Gilbert's Italian perft**: CheckerBoard's `Perft-Italian` folder shows only Visual Studio project files; I did not find the source. The comparison of 35 against 140 million leaves per second remains without conventions.
- **Benzene** `DfpnHashTable` and `DfpnDB`; **Morat** `.cpp` files; **KomoringHeights** the `CutAmount` algorithm and the computation of the path keys (`path_keys.hpp`).
- **rlglab**: source of the solver (`game_solver/`, 404) and licence.
- **Fuego** df-pn, **Chinook** (site no longer reachable, no proof data found), **Gigantua** sources, **Edax**'s `ybwc.c`, **Takizawa**'s modifications to Edax.
- **dctl**: the exact meaning of `is_superior_rank_jump` and the contents of `egdb/`.
- **Fierz's `dama.c`**: whether the fourth priority compares only the first king or the whole sequence, and whether it forbids a man from capturing a king.
- Fierz's 8-piece builder and any retrograde builder for Italian draughts: not found.
- All readings marked **[W]** went through an automatic summary of the file: before rewriting a technique in our code, the original file must be reread in full.
