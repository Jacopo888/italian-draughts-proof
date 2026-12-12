> English translation of docs/SCANSIONE_VELOCE.md as of commit c3577c1. The Italian original is the authoritative text.

# Fast coherence scan — design, arguments, measurements

Status: fast engine implemented in `verify/` (`dama_verify scansione esegui --motore veloce`), reference engine kept without changes (`--motore riferimento`). Date: 2026-11-13. The specification of the scan is `docs/SCANSIONE.md` ("the specification"): this document says what changes in the **way of computing it**, why the result is the same, what enters the trusted base, how much memory is needed up to 10 pieces and how much faster it is.

The fast engine is the default only because all the required tests pass (section 7); the coordinator can go back to the reference with `--motore riferimento` until accepting it.

**Revision 2 (2026-11-13), sections 10–13.** Four structural changes, decided by the coordinator: (A) a single source of moves in the trusted path — the functions on masks are in the generator module (`movegen.cpp`), tested against it and compared with `core/` and `ref/` by `scripts/confronta.py`; (B) units smaller than a slice, with resumption and parallelism across processes and a trusted composition that gives the monolithic report; (C) windows (the units themselves) with the tables in memory within a budget, for 9–10 pieces; (D) optional colour symmetry (lemma 3 of the specification). Sections 1–9 describe the first version; where they are superseded a note says so.

## 0. In brief

- **What it proves and reports**: nothing changes. Same theorem (specification 1.5), same functions (the new ones are equal to the old ones by argument and by exhaustive test), same report field by field except the declared statistics (`eseguibile`, `thread`, `secondi`, `espansioni_*`). Verified report by report against the reference and against the 135+ reports already made (section 7).
- **Speed** (laptop, shared: indicative ratios; section 6): slice 1112, one thread, **18,3 µs → 1,55 µs per position**, ×11,9 with respect to the reference as it has run so far (with R4), ×9 with respect to the reference without R4; at three threads ×7,7–13 depending on the slice (slices of kings only gain less). Without tables in memory (the 10-piece model) 1,5–2,8 times slower than with the tables. On the cluster ×8–12 is expected: to be measured with the commands of 6.5.
- **Memory**: no per-placement table. Up to 8 pieces the most used slices are kept in flat tables of 2 bits per position, and for the slice under examination the solved nodes (2 bits) and the classifications (4 bits) per placement and side to move: at most about 56 GB for the most demanding slice, against 159 GB for the reference, and every table is optional (budget `--memoria-piatta`); at 9–10 pieces, if there is no memory, **0 bits per position**: everything is read from the compressed database with the checkpoints (1,7 GB for 2–10 pieces). Section 5.
- **Trusted base**: ≈ 2 060 new lines, comments included (section 4), of which ≈ 390 are `Solver<G>`, a second writing of the code of `scan_core.cpp`, and ≈ 90 a second writing of the simple moves and of the existence of a capture (open decision, 3.3 and 9).
- **R4 diagnostic**: off unless requested (`--r4-alternativa`), in both engines.

---

## 1. Where the 16 µs of the reference go

Measurement with a test program (not in the repository) that redoes the two phases of the reference with its own functions, timing with `steady_clock` the calls through an `Instance` and a `RawReader` acting as wrappers; laptop (i5-8350U), one thread, without the R4 diagnostic, slice 1111 (4 pieces, 1 322 400 positions; 1102 gives the same proportions within 10 %). `perf` is not available in WSL; `gprof` distorts small functions (it doubles the total time) and was used only to count calls. The laptop was shared with other jobs: the absolute numbers fluctuate by ±30 %, the proportions do not.

| item | µs per position | share | calls per position |
|---|---|---|---|
| enumeration and `validate` | 0,17 | 1 % | — |
| own index: `Placement::rank`, `encode_key`, `rank_masks` (phase 1), `rank_masks` in the classifier and in the memory (phase 2) | 1,0 + 1,5 + 0,5 = **2,9** | 15 % | 1 + 3,8 + 1,2 (≈ 390 ns each: the multinomials are computed with divisions) |
| successors: `Generator::successors` + 13 bytes per successor + sorting (phase 1: all positions; phase 2: leaves and expansions) | 3,1 + 4,1 = **7,2** | 37 % | 1 + 1,23 (≈ 3,1 µs each; the generator alone ≈ 2,1 µs) |
| `leaf` without read: two complete `complete_capture_sequences`, material, coverage | 1,6 + 0,4 = **2,0** | 10 % | 1 + 0,22 |
| `egdb_raw::lookup` reads (linear scan of on average ~2000 bytes of the block) | 3,8 + 0,9 = **4,7** | 24 % | 0,72 + 0,19 (≈ 5 µs each) |
| expansion graphs (allocations, `unordered_map` of strings, fixed points), per-thread memory, `check_leaf` | ≈ **2,6** | 13 % | 0,19 graphs, 0,28 nodes |
| **total** | **19,6** | | |

Other items:

- **R4 diagnostic**: in the reference it is active by default and redoes phase 2 with a second generator (alternative successors for every position with a capture) and a second expander: +32 % on the total (slice 1112, one thread: 339 s against 256 s, 6.1);
- **two phases**: phase 2 regenerates the successors of every leaf already generated in phase 1 (3,1 µs × 0,72) and rereads the classifications from the tables going through the own index (1,5 µs);
- **memory stalls**: with slices up to 4 pieces the tables fit in cache; at 6 pieces (1 GB of tables) the read `arr[s][i]` of every successor is a cache miss, but it weighs little compared with the 390 ns of the index computation that precedes it;
- **threads**: no contention (the shared tables are written with relaxed atomic operations, the blocks of combinations are taken with an atomic counter); 8 threads on 4 cores give 3,6–3,8 times one thread (RISULTATI_SCANSIONE: it is hyperthreading, not contention).

In brief: there is no single bottleneck. The cost comes from the representation (32-byte positions, keys in strings, one-line functions in another compilation unit, divisions in the index), from redone work (successors generated twice, captures searched in full three times per position) and from random reads of the database. The fast engine attacks all three.

---

## 2. What changes (summary)

| | reference | fast |
|---|---|---|
| position | `Position` (32 squares) and 13-byte key (`std::string`) | three 32-bit masks + side to move (`fast::Bits`): they are exactly the three integers of the 13-byte key |
| enumeration and own index | colexicographic combination × lexicographic word (specification 4.2) | **the same**, with the same counter; the index from the position is recomputed with the same formulas (`FastRank`) |
| phases | phase 1 (classification of the whole slice in 1-byte tables), phase 2 (check of the leaves) | **one pass**: every position is classified and, if it is a leaf, checked immediately; the per-placement tables are optional (classifications in 4 bits, solved nodes in 2 bits, within the memory budget) and are filled when needed |
| classification κ | `classify` = `DamaInstance::successors` + `DamaInstance::leaf` (full generator, two complete capture searches, read) | `fast::classify`: same steps, in the same order; "has a capture" and "has a move without capture" computed on masks |
| successors | `dv::Generator::successors` for all positions | positions **with** a capture: `dv::Generator::successors` (unchanged); positions **without** a capture: the moves of REGOLE 3 on masks (`quiet_successors`) |
| database values | `egdb_raw::Database::lookup` (binary search of the block + linear scan of on average ~2000 bytes) | `egdb_raw::FastReader::lookup`: same steps, scan from a checkpoint (≤ 256 bytes); for the slice, its promotions and the slices with one piece fewer, flat tables of 2 bits per position decoded sequentially |
| expansion and per-leaf check | `Expander::solve`, `check_leaf` (`scan_core.cpp`) | `Solver<G>::solve`, `Solver<G>::check_leaf` (`scan_solver.hpp`): the same code, line by line, on any node type, with reused buffers |
| memory of solved excluded nodes | table of 1 byte per placement and side to move (slice) + per-thread hash table (rest) | for the slice, if the budget allows, **2 bits** per placement and side to move (the exact value; NL_W and NL_B are derived from it by duality); for the rest a fixed-size table shared by the threads, one 64-bit atomic word per entry with the **exact code** of the position and the result |
| alternative R4 diagnostic | always active (`--senza-r4` to remove it) | **off** unless requested (`--r4-alternativa`); when off it costs neither time nor memory |

The report has the same format and, field by field, the same content, except the fields that the specification (5.1) declares statistics: `eseguibile`, `thread`, `secondi`, `espansioni_*` (and hence `impronta`).

---

## 3. Why the result is the same

The theorem of the specification (1.5) uses four ingredients: the moves `succ(q)` of the trusted generator (H1), the `foglia` (leaf) predicate of the checker on the database reader (H2), the complete enumeration (H3), the check C_X(q) on every leaf (H4). The fast engine changes the way each is computed, never what is computed. For each change: what the reference computes, what the fast engine computes, why they are equal, which test checks it.

### 3.1 Masks instead of `Position` and key

The 13-byte key of CERTIFICATI 5.5.2 is (side to move, white, black, kings) with bit n−1 for square n. `fast::Bits` contains the same three integers and the side to move. The conversions `from_position`, `to_position`, `from_key`, `to_key` are bijections written one square at a time; `valid(p)` is `dv::validate` for positions made of known piece codes (no white man on 1–4, no black man on 29–32). **Test**: on every position of the slices from 2 to 4 pieces (both sides to move, 12 817 672 valid positions and the invalid ones) and on 300 000 random positions from 2 to 12 pieces, `to_position(from_position(p)) == p`, `to_key == cert::encode_key`, `from_key(encode_key(p)) == from_position(p)`, `valid == validate`.

### 3.2 "Has a capture" on masks

The reference asks for `complete_capture_sequences(q)` (all complete capture sequences of all pieces of the side to move, REGOLE 5.2 point 2) and looks whether the set is empty: step 2 of `DamaInstance::leaf` for the side to move, step 3 for the other player; `Generator::successors` uses it to decide between captures and simple moves.

`fast::has_capture(p, lato)` answers whether there exists a **first jump**: a piece of the side, an allowed direction (man: forwards only; king: all, FID 1.1.5.3 a, c), the neighbouring square with an opposing piece (for a man: not a king, 1.1.5.3 b), the square after it free, both on the board. The neighbouring squares come from the literal table of REGOLE 2.3 (`dv::neighbour`, the same as the generator's), transcribed at start-up into three masks per square and direction (`Geometry`: neighbouring square; jumped square and landing square, 0 if either is off the board).

Why it is the same thing: in `PieceCaptureSearch::extend` the first call (length 0) tries the four directions with `can_jump`; if one succeeds, the recursion proceeds and every branch ends in a leaf with length ≥ 1, which is recorded: the set is not empty. If none succeeds, nothing starts from the root and nothing is recorded (the empty sequence is not recorded). For the first jump `can_jump` checks exactly the conditions listed above: `taken_` is still empty, the landing square is free (it cannot be the origin, which lies two squares back on the same diagonal), and the constraint of promotion during capture (REGOLE 4.4) concerns only the jumps after the first. Hence `has_capture(p, lato) ⇔ complete_capture_sequences(p con lato al tratto) ≠ ∅`. **Test**: the two answers for both sides, on all the positions of test 3.1.

### 3.3 Moves without capture on masks

When the side to move has no captures, `Generator::successors` returns `append_quiet_moves`: for every piece and every allowed direction, a step onto a free square, the promotion of the man that reaches the last row, the turn passing (REGOLE 3, 5.2 point 1); positions all distinct. `fast::quiet_successors` does the same thing on masks, with the same neighbour table and the same promotion rule (White on 1–4, Black on 29–32). `has_quiet(p)` says whether there is at least one.

Positions with a capture keep getting their successors from the trusted generator (`DamaGraph::successors` calls `dv::Generator::successors` and converts): REGOLE 4–5 (sequences, priorities R1–R5, grouping 5.5) remain written in one place only.

**Test**: on all the positions of test 3.1, the set of successors computed by the fast engine (moves on masks if there is no capture, generator otherwise) is equal, as a set of exact codes, to `Generator::successors`, without repetitions; and, if there is no capture, `has_quiet ⇔ Generator::successors ≠ ∅`.

*Revision 2: these functions are now in `movegen.cpp` (`dv::has_capture`, `dv::quiet_moves`, `dv::has_quiet_move` on `dv::Masks`), the following note is resolved (section 10.1).*

**Note for the coordinator.** Specification 1.1 says "No other source of moves enters the trusted path". With the fast engine the moves **without capture** and the mere **existence** of a capture come from `scan_fast.cpp` (about 90 lines with comments), not from `movegen.cpp`; they are equal by the argument above and by the exhaustive test, but they are a second writing of REGOLE 3 and of the first step of REGOLE 4.1 inside the trusted base. Complete captures remain only in `movegen.cpp`. The alternative "only `movegen.cpp`" (simple moves and "no moves" from the generator on `Position`) is measured in 6.2: **3,1 times slower**. The sentence of the specification was left as it is (it is not a clarification: it is a choice); section 9 lists it among the open questions.

### 3.4 The classification κ

`scan::classify` of the reference: `succ(q)` empty → `SM`; otherwise `DamaInstance::leaf(q)`: step 2 (the side to move has a capture) → `NF presa_al_tratto`; step 3 (the other side would have a capture) → `NF presa_avversaria`; step 4 (a player without pieces) → `NF senza_pezzi`; step 5 (`copre(materiale, tratto)` false) → `NF non_coperta`; step 6 (unknown value) → `NF sconosciuto`; otherwise `F(v)`.

`fast::classify` does the same steps in the same order. The first becomes "no capture and no simple move" (by 3.2 and 3.3 this is exactly `succ(q) = ∅`: if there is a capture there is at least one successor). If there is a capture step 2 answers immediately, and a successor exists, so there is no need to look at simple moves. `copre` is the same function of the reader (`RawReader::covers` of the `kingsrow2` adapter, or of the fake table), tabulated once for the materials with at most 5 pieces per type (the others ask the reader directly). `valore`: see 3.5. **Test**: `fast::classify(p) == scan::classify(DamaInstance, p)` (type, value, reason, as bytes of `encode`) on all the positions of test 3.1, with a fake table that produces all cases (no moves, captures, not covered, unknown, leaves); with the real database the equality follows from the tests of the reports (7).

### 3.5 The database values: `egdb_raw::FastReader`

The reference calls `RawReader::value(q)` of the adapter, that is `Database::lookup` and the V/P/S table. The fast engine converts the masks into the format of `egdb_raw` (within each group of four bits the order is reversed: the same formula `4r + (3 − c)` as the adapter) and calls `FastReader::lookup`, then the same table (Win→V, Draw→P, Loss→S, Unknown→unknown; NotCovered/NotStored → the same exception).

`FastReader::lookup` follows `Database::lookup` step by step (FORMATO 8) and changes three things:

1. **Normalization and index**: the same decisions as `Impl::coverage` and `normalize` (no pieces → V/S without reading; more than 5 per side or more pieces than those loaded → not covered; same flipping rule; colour not stored → NotStored), with `rev32_fast` and `slice_index_fast`. `rev32_fast` is the classic swap network (adjacent bits, pairs, nibbles, bytes, half-words): every step moves disjoint groups of bits, so the function is linear over GF(2) like `rev32`; two linear functions equal on the 32 one-bit vectors are equal everywhere (the test checks the 32 vectors and a million random values). `slice_index_fast` is the same formulas as `rank_off`, `rank_rev`, `rank_fwd` and `slice_index` (FORMATO 4.2–4.3) without the argument checks (the arguments come from valid, normalized positions) and with direct access to the tables. Test: equal to `slice_index` on every position of five slices and on a million random positions from 2 to 10 pieces.
2. **Checkpoints**: `lookup` scans the block from the start adding up the lengths of the codes until it exceeds the index sought (FORMATO 5.3, `decode_in_block`). The fast reader keeps, for every 4096-byte block, 15 numbers: how many positions the codes before bytes 256, 512, …, 3840 of the block cover. For index i it chooses the last point with number ≤ i − (first index of the block) and calls **the same** `decode_in_block` from that byte, with that first index. The sum of the lengths of the codes before the point is exactly the quantity that `decode_in_block` would have accumulated on arriving there, and the chosen point is before the code that contains i (the number does not exceed i); hence the loop reaches the same code with the same offset. The numbers are computed once with a full pass over the streams (the same as `verify_decode`, which also redoes its checks: the codes of an intermediate block add up exactly to the span declared by the `.idx1`, the last block ends where the stream ends). Memory: 60 bytes per block (1,5 % of the compressed data).
3. **Flat tables**: for some slices, all the values of (normalized slice, colour) decoded sequentially into 2 bits per position (the real value 0..3 of FORMATO 5.5). Decoding walks every block from the first code, for every code its list of runs (FORMATO 5.3: triples virtual value, length) and writes the positions from `primo indice + somma precedente` for the length of the run, cutting the excess of the last code of the subslice (FORMATO 0.1, 5.2); then `vmap` (5.5). It is the same read as `virtual_value_in_code` done for all positions in order instead of for one. Decoding checks that every intermediate block ends exactly on the first index of the next one.

The fast engine keeps flat, as long as they fit in the memory budget (`--memoria-piatta`, default a quarter of physical memory), in order: the slice under examination (both sides to move), the two promotion slices, the four slices with one piece fewer (between the first and the others the budget also serves the memory of solved nodes, 3.7). The tables are built before the threads and freed at the end of the slice.

**Tests** (`egdb_raw/tests/fast_tests.cpp`, ctest `egdb_fast_paths_database`; `unit_tests.cpp` for the functions without database): (a) exhaustive: every valid position of every material with 2–4 pieces, both sides to move (12 817 672 positions): `Database::lookup == FastReader::lookup` with checkpoints only `==` with flat tables, and every index of every flat (slice, colour) of ≤ 4 pieces reached (hence the flat table is compared index by index); (b) 5 000 000 random positions on all slices up to the maximum loaded (8 on the real database), the three answers equal, and the invalid positions rejected by all; (c) 8 threads repeating the reads; (d) on the synthetic database of `unit_tests.cpp`, which contains unknown values, `.` lines and a colour not stored (cases that the real 2–8 files do not have), the three answers equal; a corrupted byte makes the construction of the checkpoints fail.

### 3.6 `Solver<G>`: the same code as `Expander` and `check_leaf`

`scan_solver.hpp` is `Expander::solve` and `check_leaf` of `scan_core.cpp` rewritten as a C++ template on any node type. The differences, all outside what is computed:

- the node has a 64-bit **exact code** (equal codes ⇔ equal nodes); the index of the nodes of the graph is an open-addressing table on the code instead of `std::unordered_map` on the key. The code of positions (`code57`) is: occupied squares (32 bits), the type of every occupied square in increasing order (2 bits each, at most 12 pieces), the side to move; it is injective because the position can be reconstructed from it (the test reconstructs it);
- the work vectors live in the object and are reused from one graph to the next (the reference allocates them for every graph);
- the successors can arrive in any order. The reference sorted them by key. The greatest fixed point and the attractors are defined on sets (specification 1.3, 3.2); the algorithm with counters depends on the order only in the order in which it removes nodes, not in the final set (argument (a)–(b) of specification 2.3, which does not use the order). `check_leaf` computes "there exists", "for every" and a maximum: they do not depend on the order.

The visiting order (first in, first out), the expansion limit and the error messages (same texts, same FEN) are those of the reference; the race case of specification 2.4 (the root arrives in memory from another thread between the first lookup and the construction) is also handled with the same code. **Tests**: all the abstract examples of specification 7 (G10, G04, cycles with and without exit, self-loop, limit) pass on **both** versions, through `InstanceGraph`, with equal answers for every leaf; the same for the race test (memory that misses the first lookup).

### 3.7 The memory of solved nodes

Specification 2.4: a memory can forget, never be wrong, because the result of an excluded node is the same in every graph that contains it (lemma 2). The shared table `SharedSolved` has 2^k 64-bit entries: bit 63 "used", bits 57–60 the four bits of `encode_solved` (NL_W, NL_B, value), bits 0–56 the exact code `code57`. Every read and write is an atomic operation on a whole word: a read sees a word written in full by some `put`, that is a correct (code, result) pair; it returns the result only if the code is the one sought. A write can replace another entry (forget). Hence the table answers only exact results, whatever the order of the threads.

For the nodes of the slice under examination there is in addition, if it fits in the memory budget, `SliceSolved`: 2 bits per placement and side to move (own index, `FastRank`), 0 = not yet solved, 1 + exact value for the side to move. NL_W and NL_B are not kept because they are a function of it: `Solver::solve` checks for **every** solved node the duality NL_X = complement of the opponent's attractor (specification 3.2; if not, `FALLITA`), and the value for the side to move is V if the node is in the attractor of the side to move, S if it is in that of the other, P otherwise; hence NL of the side to move = (value ≠ S), NL of the other = (value ≠ V). `put` recomputes NL from the value and rejects (internal error) a result that does not match. The write is an atomic OR of two bits on a word that starts at 0: two threads that solve the same node write the same value (lemma 2), different nodes write different bits. A node of the slice is looked up and written only there, the others only in the shared table. It is the 1-byte table of the reference in a quarter of the space (and without the redundant NL bit).

Difference with the reference: without a memory budget (for example at 10 pieces) the positions of the slice use the shared table, which forgets: more graphs are recomputed (6.2), the `espansioni_*` counters change (statistics), not the answers.

### 3.8 One pass instead of two

The reference classifies the whole slice (phase 1) and then checks the leaves (phase 2), reading the classifications of the successors in the same slice from the tables of phase 1. The fast engine, for every position in the order of enumeration, classifies it and, if it is a leaf, checks it immediately, classifying the successors when needed. It is the same function: specification 2.2 already says that the table is "`classify`, only memoized", and a pure function memoized or recomputed gives the same values.

If the memory budget allows, the fast engine also memoizes the classifications of the positions of the slice (`SliceClassified`, 4 bits per placement and side to move: 0 = not yet computed, otherwise type, value and reason): the first time a position of the slice is needed (as an enumerated position or as a successor) it is computed with `classify` and written with an atomic OR on a nibble that starts at 0; two threads that compute it write the same nibble. It is the phase 1 table of the reference, filled when needed instead of beforehand, in half the space. Positions of other materials (promotions, captures) are classified each time.

All the counters of the report are sums over positions (or leaves) of quantities that depend only on the position: they depend neither on the order nor on the division among threads. The example lines are the first `--esempi` in the order (own index, side to move), as in the reference: every thread visits its blocks of combinations in increasing order, so its first examples are its smallest, and the merge sorts and keeps the first ones.

The reference, if at the end of phase 1 it finds index errors or a count different from the size of the database slice, stops without doing phase 2: the `FALLITA` ("failed") report has the fields of the per-leaf check at zero. The fast engine does the same checks at the end of the pass and, in that case, zeroes the same fields: the `FALLITA` report is the same. (For the other failures — expansion limit, exception — the counters of a `FALLITA` report are partial and depend on the threads already in the reference: there only the `stato` line counts.)

### 3.9 Enumeration and own index (H3)

*Revision 2: superseded.* `FastRank` no longer exists; the fast engine enumerates by configuration of the men (`MenKings`, specification 4.2 as changed) and checks the index by men computed from the position against the counter; the own index serves only for the order of the example lines (section 10.3). `SliceSolved` and `SliceClassified` (3.7, 3.8) have become `WindowSolved` and `WindowClassified`, the same tables restricted to a window.

The enumeration is that of specification 4.2: same combinations (`Placement::unrank_combo`, `next_combo`), same words (`std::next_permutation` from the sorted word), same counter, same invalid placements. The index check: the reference computes for every position `Placement::rank` (from the position) and `Placement::rank_masks` (from the key) and counts in `errori_indice` every difference from the counter. The fast engine computes for every placement `FastRank::rank`, the formula of `rank_masks` with the multinomials in a table built by sums (M(c) = Σ M(c − e_i)) instead of with divisions, and in addition asks `Placement::rank_masks` itself for one placement every 64; every difference counts as in the reference (two per position for `FastRank`, one for `rank_masks`). With the counter running over 0..placements−1 and the computed index equal to the counter, the enumerated placements are all distinct, hence they are all of them (specification 4.2). **Test**: `FastRank == Placement::rank_masks ==` counter on all placements of the 2–4-piece slices, and `FastRank == rank_masks` on 300 000 random positions of any material up to 12 pieces.

The count of valid positions is compared with `slice_size` as in the reference (specification 4.3).

### 3.10 Alternative R4 diagnostic

R4 is closed (Gilbert's perft: Kingsrow uses the normative reading). The diagnostic remains available with `--r4-alternativa` for both engines and is **off** unless requested; `--senza-r4` remains accepted (it no longer does anything). When it is off the fields `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4`, `espansioni_alternativa` are 0, as already happened with `--senza-r4` (clarification added to specification 5.1, section 9). When it is on, the fast engine uses for positions with a capture `successors_alt_r4` of `scan_r4alt.cpp` (not trusted, unchanged) with a second `Solver` and a second table; `mosse_diverse_r4` compares the two sets of successors as sets of exact codes (the reference compares the sorted lists of keys: it is the same).

---

## 4. What enters the trusted base

Lines counted with `wc -l`, comments included (about a third).

| file | lines | what |
|---|---|---|
| `verify/src/scan_fast.cpp` | 908 | masks and conversions (~80), capture and simple moves (~100), copre/valore (~100), `classify` (~30), graph for `Solver` (~30), memories of solved nodes and of classifications (~150), `FastRank` (~100), pass over the slice and report (~290) |
| `verify/include/dama_verify/scan_fast.hpp` | 210 | interface of the fast engine |
| `verify/include/dama_verify/scan_solver.hpp` | 388 | `Solver<G>` = `Expander::solve` + `check_leaf` (≈ 280 lines of `scan_core.cpp`, rewritten), `CodeIndex` table |
| `egdb_raw/src/database.cpp` (at the end) | +329 | `FastReader`: checkpoints, `locate`, `lookup`, flat tables |
| `egdb_raw/src/index.cpp` (at the end) | +60 | `rev32_fast`, `slice_index_fast` |
| `egdb_raw/include/egdb_raw/fast.hpp`, `format.hpp`, `egdb_raw.hpp` | 86 + 6 + 3 | interface of `FastReader`; declarations |
| `verify/src/scan_cli.cpp`, `scan.hpp`, `scan_dama.cpp` | +72 | options `--motore`, `--memoria-piatta`, `--r4-alternativa`; construction of the fast reader; choice of engine |
| `verify/include/dama_verify/rules.hpp`, `src/board.cpp` | ≈ 50 moved | six one-line functions, the neighbour table and `neighbour()` moved from `board.cpp` to `rules.hpp` (inline), identical |

Total ≈ 2 060 new lines, of which ≈ 390 are a second writing of already trusted code (`Solver<G>`). If the coordinator accepts the fast engine, the reference could use `Solver<InstanceGraph>` instead of `Expander`/`check_leaf` (the abstract tests already run on both) and the trusted base would go back to having a single copy of the algorithm; this was not done because the reference must remain the one that produced the reports.

Outside the trusted base: `verify/tests/scan_bench.cpp` (measurements), the tests.

---

## 5. Memory: 8, 9 and 10 pieces

### 5.1 What is in memory

| | reference | fast |
|---|---|---|
| per placement of the slice | 6 bytes (4 with `--senza-r4`): classification and solved nodes, per side to move | within the budget, 2 bits per side to move of solved nodes (`SliceSolved`, 0,5 bytes) and 4 bits per side to move of classifications (`SliceClassified`, 1 byte): 1,5 bytes; otherwise **nothing** |
| flat tables | — | 2 bits per position of the chosen normalized slices (3.5), within the budget |
| checkpoints | — | 60 bytes per 4096-byte block of the files up to N pieces (1,5 % of the compressed data) |
| solved excluded nodes | per-thread hash table (500 000 entries) | one shared table of `--memo` × threads entries of 8 bytes (default 500 000 × T: 112 MB with 28 threads) |
| database index | ~6 bytes per block (`egdb_raw`) | the same |
| per thread | graph buffers | graph buffers (reused) |

The `.cpr1` files are mapped read-only and shared by all processes (page cache), as before.

### 5.2 The largest slices

Placements per side to move C(32, n) · n!/(wm! wk! bm! bk!); "flat tables" = bytes of the normalized slices that the fast engine would like to keep flat for the most demanding slice (the slice itself, then promotions and slices with one piece fewer). Computed with `slice_size` of `egdb_raw`.

| pieces | slices | placements per side to move (total) | largest slice | reference: 6 bytes per placement | fast: slice itself flat | fast: solved nodes of the slice (0,5 bytes per placement) | fast: classifications of the slice (1 byte per placement) | fast: all desired flat tables |
|---|---|---|---|---|---|---|---|---|
| 6 | 70 | 3,6·10^9 | 1122: 1,6·10^8 | 1,0 GB | 0,05 GB | 0,08 GB | 0,16 GB | 0,14 GB |
| 7 | 76 | 4,8·10^10 | 2122: 2,1·10^9 | 12,7 GB | 0,71 GB | 1,06 GB | 2,1 GB | 1,95 GB |
| 8 | 73 | 4,9·10^11 | 2222: 2,7·10^10 | 159 GB | 5,9 GB | 13,3 GB | 26,5 GB | 16,3 GB |
| 9 | 60 | 3,6·10^12 | 2232: 2,1·10^11 | 1 272 GB | 62 GB | 106 GB | 212 GB | 174 GB |
| 10 | 36 | 1,7·10^13 | 3232: 1,6·10^12 | 9 754 GB | 411 GB | 813 GB | 1 626 GB | 1 075 GB |

(The columns "slice itself" and "all flat tables" are the maximum over the slices of that number of pieces, not necessarily of the same slice.) The flat tables are smaller than the tables of the reference for three reasons: 2 bits instead of 8 per byte, a single table per (normalized slice, colour) instead of six per placement, and symmetric slices (for example 2222) have both sides to move in the same normalized slice.

Order in which the budget (`--memoria-piatta`, default a quarter of physical memory) is filled: values of the slice itself, solved nodes of the slice, classifications of the slice, promotion slices, slices with one piece fewer; whatever does not fit is skipped (it is not an error: the slice is read with the checkpoints, the nodes go into the shared table, the classifications are recomputed).

### 5.3 The model for 8, 9, 10 pieces

- **8 pieces**: the most demanding slice wants at most 5,9 GB (values of the slice) + 13,3 GB (solved nodes) + 26,5 GB (classifications) + 10 GB (promotions, one piece fewer): about 56 GB, that is `--memoria-piatta 57344`; with the default budget a 256 GB node holds them all, a 128 GB one all except the classifications of the largest slices. With less memory what does not fit is read with the checkpoints or goes into the shared table: the result does not change, the speed changes (6.1). Checkpoints of the 2–8 files: 4,96 GB of data → about 73 MB. No division of the slice.
- **9 pieces**: values of the slice up to 62 GB, solved nodes up to 106 GB: on a large node (≥ 256 GB, adequate `--memoria-piatta`) at least the values of the slice are kept flat; otherwise everything with the checkpoints and the shared table. Checkpoints: about 28,7 million blocks for 2–10 pieces, hence at most 1,7 GB.
- **10 pieces**: no per-placement tables (411 GB of values, 813 GB of solved nodes for the largest slice); **0 bits per position**: every value is read with the checkpoints, the solved nodes go into the shared table; process memory = checkpoints (≤ 1,7 GB) + database index (~170 MB) + shared table (`--memo` × threads × 8 bytes; for example `--memo 20000000` with 28 threads = 4,5 GB) + per-thread buffers. There is no need to divide the slice: no structure grows with the slice. It is best for the `.cpr1` files (≈ 117 GB) to stay in the page cache.

How the successors that fall into other slices are read: always with `FastReader::lookup`, which uses the flat table if the (slice, colour) has been kept flat, otherwise the checkpoints. The slices that a leaf of M can reach with one move are M itself (other side to move) and the two promotion slices; in the expansion graphs one also reaches slices with fewer pieces (captures). Lemma 1 of the specification guarantees that a slice with more pieces is never read: this is why the checkpoints are built only for the files up to the number of pieces of the largest slice requested.

### 5.4 What would be needed to have the speed of flat tables at 10 pieces too

A division into **windows by configuration of the men** (section 8): the database index is "men first, kings after" (FORMATO 4.3), so all positions with the same men are contiguous in the database; king moves do not change the men, a man move changes them by one step. Processing the slice by configuration of the men, the values needed are a few contiguous pieces of the database, decodable sequentially in small memory. It is not implemented: it requires an enumeration different from that of specification 4.2 (see 8).

---

## 6. Speed

**Caveat.** The laptop (i5-8350U, 4 cores / 8 threads, 7 GB for WSL) was shared for the whole day with other work sessions (compilations, solver): average load 4–7 on 8 logical CPUs. Absolute times fluctuate by ±30 % between two repetitions; what counts are the medians and the ratios between measurements taken in alternating turns. `verify_scan_bench` also reports the CPU time of the process (`cpu_s`), which excludes waiting for a free CPU. The real measurements are those of the cluster (6.5).

### 6.1 Result

**One thread, same turn, low load** (`verify_scan_bench`, build `x86-64-v2`, slice 1112, 5 pieces, 18 513 600 positions):

| engine | seconds | pos/s/thread | µs per position | CPU time | ratio |
|---|---|---|---|---|---|
| reference **as it has run so far** (R4 diagnostic on) | 339,2 | 54 574 | 18,3 | 339,9 s | 1 |
| reference without R4 (measurement from an hour earlier, similar load) | 256,3 | 72 234 | 13,8 | 257,2 s | 1,3 |
| **fast** (default: R4 off, budget 1 GiB) | **28,6** | **646 826** | **1,55** | 29,6 s | **×11,9** (×9,0 with respect to the reference without R4) |
| fast, build `x86-64` (without POPCNT) | 34,6 | 534 327 | 1,87 | 35,6 s | ×9,8 |
| fast, build `native` | 30,4 | 608 825 | 1,64 | 31,3 s | ×11,2 |

The reference on the laptop, with R4, takes 18,3 µs per position: the same order as the 16 µs measured on the cluster.

**Three threads** (build `x86-64-v2`):

| slice | pieces | positions | fast, pos/s/thread | fast without tables (`--memoria-piatta 0`) | memory (process peak) |
|---|---|---|---|---|---|
| 1112 | 5 | 18,5 M | 477 384 | 172 546 (×2,8 slower) | 66 MB |
| 0105 | 6 | 10,9 M | 512 631 | 334 221 (×1,5) | 89 MB |
| 1113 | 6 | 166,6 M | 386 464 | — | 316 MB |
| 0205 | 7 | 141,4 M | 360 933 | 161 452 (×2,2) | 683 MB (542 MB without tables) |

(The memory peak includes the pages of the database files read through the mapping: for 0205 the 475 MB of `db7.cpr1`.)

Reference at three threads, in the same afternoon but in an earlier turn (with higher load): 1112 41 947 pos/s/thread without R4 and 36 552 with R4; 0105 66 725 without R4. Indicative ratios at three threads: 1112 ×13 against the reference with R4, ×11 without; 0105 ×7,7 without R4 (slice of kings only: many successors per leaf, each to be classified). The CPU time of the fast engine rises by 34 % from 1 to 3 threads on 1112 (29,6 → 39,6 s): the threads share 6 MB of cache and, with the laptop's other jobs, the cores. True scalability is measured on the cluster (`b_thread.tsv` in 6.5).

Without tables (the 10-piece memory model, 5.3) the fast engine is 1,5–2,8 times slower than with the tables (2,2 on the 7-piece slice): it reads every value with the checkpoints, recomputes the classifications, and the shared table forgets solved nodes that the slice memory would keep. It remains 3–5 times faster than the reference (which cannot run at 10 pieces: 9,8 TB of tables for the largest slice).

**Reading for the cluster.** The cost of the fast engine is almost all computation and accesses to the slice tables; that of the reference largely database reads (≈ 5 µs each on the laptop, 1,2 µs on the cluster) and computation. On the cluster one therefore expects a ratio somewhat lower than the laptop's for the 5–6-piece slices (the reference gains more from fast reads), and uncertain for the 7–8-piece slices, where the slice tables (GB) do not fit in cache for either of the two: the reasonable estimate is ×8–12 with respect to the reference as it ran (with R4), to be verified with the commands of 6.5.

### 6.2 How we got there (slice 1112, 5 pieces, 1 thread, positions/s)

Rows measured at different moments of the day, with different loads: each row should be compared with the previous one (measured in alternating turns), not with the reference at the top. The like-for-like comparison is in 6.1.

| step | pos/s/thread | expansion graphs | note |
|---|---|---|---|
| reference without R4 | 34 000 (high load) – 72 000 (low load) | 4 374 220 (8 threads) | |
| first fast engine: `scan_core` reused as is, with an `Instance` and a `Classifier` on masks (keys still strings, `Expander` allocating for every graph) | ≈ 120 000 (slice 1111) | | discarded: ×2,6 slower than the next step |
| `Solver<G>` on masks, shared table of 512 K entries, build `x86-64` | 168 000–200 000 | 6 700 480 | |
| same, build `x86-64-v2` (POPCNT) | 197 000–268 000 | | `std::popcount` without POPCNT is a library call (14 % of the samples) |
| shared table of 4 M entries | 207 000 | 5 070 309 | the memory forgets: more graphs recomputed |
| + slice memory (2 bits per placement and side to move, 3.7) | 272 000 | 4 356 634 | as the reference (memory that does not forget) |
| + `has_capture` and simple moves with masks precomputed per square and direction (instead of indices and jumps) | 384 000–409 000 | | |
| + `neighbour()` inline in the generator; LTO tried and discarded (408 000 against 400 000–451 000: in the noise) | 408 000 | | |
| + memory of the classifications of the slice (3.8) | 460 000–470 000 (0105: 450 000–460 000 → 550 000, +20 %) | | |
| + `FastRank` with the inner sums in a table (one read per piece instead of up to three multinomials) | **615 000** (0105: **680 000**) | | +26 %: after the classification memory the own index was the top item of the profile (38 %) |
| *alternative "only `movegen.cpp`"*: simple moves and "no moves" from the generator on `Position` | 88 000 (against 272 000 in the same turn) | | ×3,1 slower: see 3.3 and 9 |

### 6.3 Compilation

`x86-64` (compiler default, like the executables that made the reports so far), `x86-64-v2` (+ POPCNT, SSE4.2: every x86 CPU since 2009) and `native` (AVX2 on the laptop, AVX-512 on the cluster), same source, slice 1112, 1 thread. Final version, same turn: `x86-64` 534 000, `x86-64-v2` 647 000, `native` 609 000 pos/s (intermediate version, two turns: 168 000 / 200 000, 268 000 / 197 000, 237 000 / 158 000). `native` gains nothing with respect to `v2` (there is no vector code) and ties the executable to the machine; LTO (`-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON`) is in the noise. **Recommendation for the trusted result: `-DDAMA_ARCH=x86-64-v2`**: the C++ code is the same, the compiler uses a `popcnt` instruction instead of a library function; the executable runs on every node of the cluster. The reference was compiled without `-march`: it too can be recompiled with `v2` (the reports must remain equal: the tests verify it).

### 6.4 Where the time goes now

Sampling profile (`perf` is not available in WSL: gdb attaching to the process and reading the stacks, `-O3 -g`), slice 1113 of 6 pieces, 1 thread. First profile (85 samples, before the slice memory): `check_leaf` 88 %, of which expansions (`solve`) 69 %; classification 39 % (database reads 19 %, `has_capture` 16 %); successors 28 % (trusted generator on positions with a capture 12 %); shared table 11 %. Second profile (43 samples, with the slice memory): expansions 58 %, `has_capture` 21 %, generator 16 %, `FastRank` 12 % (index of the slice memory), reads 12 %; hence the rewriting of `has_capture` with precomputed masks (+40 %) and the moving inline of `neighbour()` in the generator. Third profile (slice 0105, 55 samples, with the classification memory): `FastRank` 38 % → inner sums in a table (+26 %). Last profile (slice 1113, 70 samples, final version): expansion graphs (`solve`) 67 %, of which fixed points and work vectors ≈ 17 %, trusted generator on captures 13 %; classification 43 %, of which the classification memory 27 % (mostly cache misses: the table of 1113 is 108 MB), `has_capture` 11 %, database reads 9 %. What remains is the number of expansion graphs (≈ 0,25 per position, as in the reference, almost all small: 1,7 excluded nodes on average) for their fixed cost, and the random accesses to the slice tables.

Without flat tables or slice memory (`--memoria-piatta 0`, the 10-piece memory model): see 6.1.

### 6.5 Commands for the cluster

Compilation (C++20, no external dependencies). On the laptop: g++ 15.2 without warnings with `-Wall -Wextra -Wpedantic`; clang 21 as an extra check (one warning, unused field in `FastReader`, fixed). g++ 13.3 is not on the laptop: the first compilation on the cluster will say whether there are warnings. Three variants: the one recommended for the trusted result is **`x86-64-v2`** (see 6.3):

```sh
SRC=<cartella del repository>          # contiene verify/, egdb_raw/, docs/
DB=<...>/kingsrow_italian/db_2_8/dati/app
REP=<...>/kingsrow_italian/scansione
for v in v2:x86-64-v2 native:native plain:; do
  name=${v%%:*}; arch=${v#*:}
  cmake -S "$SRC/verify" -B ~/dama-build/verify-fast-$name -G Ninja -DCMAKE_BUILD_TYPE=Release ${arch:+-DDAMA_ARCH=$arch}
  cmake --build ~/dama-build/verify-fast-$name -j 28
done
```

Tests (all; those with the database require the variables, otherwise they are reported as *Skipped*):

```sh
cd ~/dama-build/verify-fast-v2
DAMA_EGDB_DIR=$DB DAMA_SCAN_REPORTS=$REP DAMA_SCAN_TEST_THREADS=28 ctest --output-on-failure
# rapporti del cluster da 6, 7, 8 pezzi appena arrivati (stesso database), solo quelli elencati:
DAMA_EGDB_DIR=$DB DAMA_SCAN_REPORTS=$REP DAMA_SCAN_TEST_THREADS=28 DAMA_SCAN_REPORTS_ONLY=1 \
  DAMA_SCAN_REPORTS_EXTRA="2211 1320 0420 4110 2122 1222" DAMA_SCAN_FLAT_MIB=65536 \
  ./verify_scan_tests rapporti
```

Measurements (TSV on stdout: `motore fetta pezzi thread rip posizioni prep_s scan_s pos_s_thread cpu_s rss_max_mib esito`; every run in a child process, `rss_max_mib` is its memory peak). First, the files in the page cache: `cat $DB/*.cpr1 > /dev/null`.

```sh
B=~/dama-build/verify-fast-v2/verify_scan_bench
# 6 pezzi: i due motori (il riferimento come ha girato finora, con R4, e senza)
$B --db $DB --fette 1122,2211,0330 --motori veloce,riferimento --thread 28 --memoria-piatta 65536 --ripetizioni 2 > b6.tsv
$B --db $DB --fette 1122 --motori riferimento --thread 28 --r4-alternativa > b6_r4.tsv
# 7 pezzi: veloce sulle più grandi, riferimento su una (≈ 12,7 GB di tabelle)
$B --db $DB --fette 2122,1222,0205 --motori veloce --thread 28 --memoria-piatta 65536 > b7.tsv
$B --db $DB --fette 0205 --motori riferimento --thread 28 > b7_ref.tsv
# 8 pezzi: veloce (2222: 16 GB di tabelle piatte), e senza tabelle (modello dei 10 pezzi)
$B --db $DB --fette 2222,1313,0404 --motori veloce --thread 28 --memoria-piatta 65536 > b8.tsv
$B --db $DB --fette 2222,0404 --motori veloce --thread 28 --memoria-piatta 0 > b8_senza_piatte.tsv
$B --db $DB --fette 0404 --motori riferimento --thread 28 > b8_ref.tsv          # 0404: 4,4 GB di tabelle
# variante di compilazione e scalabilità
for b in v2 native plain; do ~/dama-build/verify-fast-$b/verify_scan_bench --db $DB --fette 1122 --motori veloce --thread 28 --memoria-piatta 65536; done > b_build.tsv
for t in 1 4 14 28; do $B --db $DB --fette 1122 --motori veloce --thread $t --memoria-piatta 65536; done > b_thread.tsv
# NUMA
numactl --interleave=all $B --db $DB --fette 2222 --motori veloce --thread 28 --memoria-piatta 65536 > b8_numa.tsv
```

`prep_s` is the construction of the checkpoints (once per process; for the files up to 8 pieces one pass over 4,96 GB). In a real scan (`dama_verify scansione esegui --pezzi 6-8 ...`) it is done only once.

---

## 7. Tests

All in `ctest` (build folder of `verify/`; those of `egdb_raw` also in its standalone build). Those that require the database or the reports exit with 77 and CTest reports them as *Skipped*, never as passed.

| requirement | test | where |
|---|---|---|
| (a) fast engine = reference, report by report, all slices of 2–4 pieces and some of 5, with 1 and more threads | `scan_engines_database`: the 41 slices of 2–4 pieces and 5 of 5 pieces (0104, 4001, 1013, 0113, 2102); the reference with 1 thread (2–3 pieces) or T; the fast engine with 1, 2, T threads, with and without flat tables and slice memory: 6 reports per slice, all equal to the reference except the statistical fields | `verify_scan_tests motori` |
| (b) equality with the stored reports | `scan_stored_reports`: all 85 slices of 2–5 pieces and 0105, 1005, 0150, 0114 (the last with the R4 diagnostic on, because the stored report has `mosse_diverse_r4 64`); variables to add the slices that arrive from the cluster | `verify_scan_tests rapporti` |
| (c) fault injection | `scan_tests`: the fake table with a loss labelled as a draw → violation found, **same example lines** in the two engines (and in the fast one with and without slice memory); the abstract graphs G10, cycles with a losing exit, lie at the frontier → violations, on `scan_core` and on `Solver<G>` | `verify_scan_tests` |
| (d) every new function of `egdb_raw` against `lookup` | `egdb_fast_paths_database`: exhaustive up to 4 pieces (12 817 672 positions; every index of every flat slice reached), 5 000 000 random positions up to the maximum level loaded, invalid positions, 8 threads; `unit` (build of `egdb_raw`): `rev32_fast`, `slice_index_fast`, `FastReader` on the synthetic database (unknowns, `.` lines, colour not stored), corrupted byte rejected | `egdb_raw/tests/fast_tests.cpp`, `unit_tests.cpp` |
| (e) determinism with respect to threads | in (a): 1, 2, T threads, identical reports; and in the fake tables with 1 and 2 threads | |
| functions on masks | `scan_tests`: `has_capture` (both sides), successors, `has_quiet`, `classify`, conversions, `code57` injective, `FastRank` = `rank_masks` = counter, on every position of 2–4 pieces and 300 000 random ones of 2 to 12 pieces; the two memories of solved nodes (`SharedSolved`, `SliceSolved`, which rejects a result against duality) and the classification memory (`SliceClassified`) | `verify_scan_tests` |
| generator (auxiliary functions moved inline) | `selftest`, `perft_table` (CTest), `scripts/confronta.py` (three generators) | |

No existing test has been weakened: those that previously ran with the R4 diagnostic on by default now turn it on explicitly (`opt.alt_r4 = true`), and additionally check the equality of the reports between the engines.

### Results on the laptop (2026-11-13)

Build `~/dama-build/verify-fast` (g++ 15.2, Release, without `-march`), `DAMA_EGDB_DIR` = the 2–8 files on `/mnt/c`, `DAMA_SCAN_REPORTS` = `third_party/kingsrow_italian/scansione`, `DAMA_SCAN_TEST_THREADS=3`, `DAMA_EGDB_FAST_MAXP=7`:

- `ctest`: **24 out of 24 passed**, none skipped (two complete runs: after the changes to the generator and after the last changes to the fast engine). Among these: `selftest`; `perft_table` (same counts; `verify_perft_check` 3,5 s with the previous generator, 2,4 s with the inline functions); `cert_corpus`; `scan_tests` (functions on masks: 13 117 672 positions, 0 differences; own index: 8 597 088 placements, 0 differences; abstract graphs: 0 disagreements between `scan_core` and `Solver<G>`; memories of solved nodes: 45 600 nodes, 0 errors; classification memory: every position of 2–3 pieces read three times, 0 differences); `scan_engines_database` (541 s: 46 slices, 6 fast runs per slice, **0 reports different** from that of the reference); `scan_stored_reports` (328 s: **89 stored reports compared, 0 different, 0 missing**, including 0114 with the R4 diagnostic and `mosse_diverse_r4 64`); `egdb_fast_paths_database` (up to 7 pieces: 12 817 672 exhaustive positions, 5 000 000 random over 120 slices, 5 000 invalid rejected, 8 threads: 0 differences).
- `egdb_raw` alone: `unit` passed (`rev32_fast`, `slice_index_fast`, `FastReader` on the synthetic database).
- `scripts/confronta.py` with the new `dama_verify`: three generators (core, verify, ref) on 8 000 positions and input conformance table, **no disagreement**; core against verify on 80 000 positions, **no disagreement**. `scripts/confronta_cert.py` (certificate checkers verify against ref): **no problem**.

To do on the cluster (commands in 6.5): `egdb_fast_paths_database` up to 8 pieces (the random 8-piece positions on `/mnt/c` would require bringing 4,2 GB into the laptop's page cache), and the comparison with the 6–8-piece reports as soon as they arrive.

---

## 8. Possible next steps (not implemented)

*Revision 2:* point 1 is partly done (section 10: enumeration by configuration of the men and windows with the tables of solved nodes and of classifications); what remains is the part "values decoded sequentially for the window" (10.6).

1. **Windows by configuration of the men** (for 9–10 pieces at the speed of flat tables). The database index puts the men before the kings (FORMATO 4.3): all positions with the same men (in a normalized slice, for one colour) are a contiguous interval, of length C(32 − men, black kings) · C(32 − men − black kings, white kings) (usually 10^4–10^6 positions; at most 1,6·10^10 for 0505). A king move stays in the same configuration; a man move goes to a configuration with one man advanced by one step; a promotion goes to another slice. Processing the slice by configuration of the men, the values that a configuration needs (its own, those with one man advanced, those of promotion, for both sides to move) are a few contiguous intervals, to be decoded sequentially (a few ns per position) in a few MB per thread. Cost for the semantics: the enumeration would no longer be that of specification 4.2 (first the men, then the kings). (H3) can be preserved with a counting pass in the order of the specification (counter = own index, valid positions = `slice_size`) and, in the pass by configurations, an index recomputed for every position and checked against a second counter (injectivity); the example lines are chosen by own index. It is a change to 4.2 to be decided.
2. **Prefetch of successors**: compute the indices of all the successors of a leaf, request the cache lines, then classify. On the laptop the tables of the slices up to 6 pieces almost fit in cache and the gain cannot be measured; at 8 pieces (6 GB tables) every read is a cache miss: to be measured on the cluster before adding it.
3. **NUMA**: the flat tables and the solved-node table are written by several threads (parallel decoding) and hence distributed across the nodes; `numactl --interleave=all` to be tried (commands in 6.5).
4. **Generator**: in the expansion graphs the positions with a capture go through the trusted generator on `Position`, and it is now the largest item. With the auxiliary functions and `neighbour()` inline its cost has dropped by about a third (`verify_perft_check PERFT.txt 4000000`: 3,5 s → 2,4 s, same counts); what remains are the mask ↔ `Position` conversions, the double `validate` and the copying of sequences. Any further speed-up must be done inside `movegen.cpp` and rechecked with `scripts/confronta.py` and the perfts.

---

## 9. Remarks on the specification

Changes made to `docs/SCANSIONE.md` (clarifications only, marked "Chiarimento (2026-11-13)"):

1. 4.4: the paragraph on memory describes the reference engine; reference to this document for the fast one.
2. 5.1: (a) the `espansioni_*` counters also depend on the engine; (b) with the R4 diagnostic off its fields are 0 and say nothing (it was already so with `--senza-r4`); (c) in a `FALLITA` report only `stato` is meaningful, and with index errors or a different count the fields of the per-leaf check are 0 in both engines.
3. 6: R4 closed by the coordinator (Gilbert's perft); the diagnostic is off unless requested (`--r4-alternativa`).
4. 7: the new files and tests; the auxiliary piece functions, the neighbour table and `neighbour()` moved into `rules.hpp`.

*Revision 2:* points 1.1 and 4.2 below have been decided and the specification has been changed accordingly (SCANSIONE.md 1.1, 4.2, changes of 2026-11-13); RISULTATI_SCANSIONE.md is updated (R4 closed).

Points flagged and **not** changed (they require a decision):

- **1.1 "No other source of moves enters the trusted path".** The fast engine computes on masks the moves without capture and the existence of a capture (3.2, 3.3). They are equal to those of the generator (argument and exhaustive test up to 4 pieces, 300 000 random positions up to 12 pieces), but they are a second writing in the trusted base. Alternatives: (a) accept it and update the sentence (and hypothesis H1: "the generator of `verify/` and the functions on masks of `scan_fast.cpp`"); (b) move these functions into `movegen.cpp` and include them in `scripts/confronta.py` through a CLI command; (c) use the generator also for simple moves and for "no moves", at the cost measured in 6.2 (×3,1 slower).
- **4.2 "For every enumerated position it is checked that … `Placement::rank` and `rank_masks` coincide with the counter".** The fast engine checks `FastRank` (the same formulas as `rank_masks`) at every placement and `rank_masks` itself every 64 placements; `Placement::rank` (from the `Position`) is not called. The guarantee (bijection between counter and placements) is the same; the sentence describes the reference.
- **5.2 resumption.** A report made with the old executable is not skipped by the new one without `--accetta-eseguibili-diversi` (the digest of the executable changes). The reports of the two engines of the same executable are interchangeable: the engine is not written in the report (the format does not provide for it). If the coordinator wants to know it from the report, a new line is needed (format change).
- **2.2, 2.4** describe the tables of the reference as part of the explanation ("they are kept in a table"); they are true for the reference and do not affect the theorem.
- **RISULTATI_SCANSIONE.md** still reports the provisional conclusion on R4 ("it cannot be said which reading"): to be updated with Gilbert's perft (not touched: outside the permitted files).

---

## 10. Revision 2 (2026-11-13): structure

### 10.1 A single source of moves (A)

`has_capture`, the moves without capture (`quiet_moves`, `has_quiet_move`), the conversions `Position` ↔ masks and T (`mirror`) are now in the generator module, `verify/src/movegen.cpp` (section "positions as masks", interface in `rules.hpp`, type `dv::Masks`), next to `Generator`, with at the head the argument for which each answers like the literal code (the same conditions as `can_jump` and `append_quiet_moves`, the same neighbour table). The fast engine no longer has its own writing of the rules: `scan_fast.cpp` calls them. Checks:

- `verify_movegen_tests` (CTest `movegen_masks_symmetry`): every position with 1–4 pieces of every material (also with a single colour), both sides to move (14 722 180 valid positions), and 2 000 000 random positions from 2 to 24 pieces with various proportions of kings: `has_capture` for both sides against `complete_capture_sequences`; without a capture, `quiet_moves` = `Generator::successors` as sets and without repetitions, `has_quiet_move` ⇔ non-empty successors; conversions. With the argument `cinque` also every position with 5 pieces (cluster, 11).
- `dama_verify maschere <fen>` (command line and `batch`) prints `presa_al_tratto`, `presa_avversaria`, `mosse_semplici <k>` and the k positions; `scripts/confronta.py` (default when `verify` is among the implementations; `--no-masks` to remove it) compares it with the sets of successors on which `core`, `verify` and `ref` agree: a capture is a successor with fewer pieces (the script reads it from the output, without knowing the rules), the other side's capture is read from the successors of the position with the other side to move (these too compared across the implementations), and without a capture the simple moves must be exactly the successors.
- `dama_verify succ` does not change: it prints `Generator::successors` as before (`cli_succ_*`, `perft_table`, `selftest` pass unchanged).

### 10.2 Units and composition (B)

A **unit** is an interval [lo, hi) of the index by men of a slice (10.3). `scan_unit` scans it on its own (all the threads of the process on its placements) and returns a `UnitResult`: the counters of the slice report on its indices and, for every type of example line, the first `--esempi` with their key (own index · 2 + side to move). `compose_units` (`scan_units.cpp`) accepts a set of units only if they cover exactly [0, S) (no gap, no overlap) with the same slice, the same mode and the same number of examples; it sums the counters, keeps the first example lines of all, then does the end-of-slice checks (index errors, counts) like a monolithic scan. A scan without `--unita` is exactly this, in memory (the windows of the budget one after another): the composition runs in every scan and in every test.

With `--unita` the units become files shared among processes (specification 5.2): one plan per slice created once with `link` (the first wins), one unit report per unit (temporary file renamed), one reservation per unit in progress (`O_CREAT|O_EXCL`, modification date updated every minute by a thread; expired after `--scadenza-unita` minutes, taken by whoever renames it first). The reservations do not enter correctness: two processes that do the same unit write the same report (except the statistics). The format of the unit report (`SCANSIONE-UNITA 1`) is rigid: every field once, in order, numbers without leading zeros, example lines in order and at most `--esempi` per type, final digest; `parse_unit` rejects anything else.

Rejected (tests in `scan_tests`, `scan_cli_units`): a unit missing, repeated, overlapping, a gap, another number of examples, another slice, another mode, no units; a unit report with a byte changed or truncated; a unit report with a number outside the plan, of another plan or of another identity (executable included). Must give: the monolithic report, field by field — tested with random boundaries, random orders of execution and of composition, random threads and budgets per unit, passing through the text of the unit reports, on fake tables with many violations (example lines cut by the limit) and on the real database (all slices up to 4 pieces and five of 5, against the reference engine), and from the command line with two processes together, an expired reservation and a live one.

Example lines: the exact rule is in specification 5.1 (e). The first version of the fast engine (and the reference with more threads) could, in a limit case (more violations than `--esempi` and a position with violations for both players exactly on the limit), keep the line of B instead of that of W; the new rule is that of the reference with one thread and is independent of threads, units and order.

### 10.3 Enumeration by men and windows (C)

`MenKings` (specification 4.2 as changed) orders the placements by configuration of the men (set of the squares of the men, then their colours) and, inside a configuration, by arrangement of the kings among the free squares. An interval of this index is a set of whole configurations (except at the edges): the window of section 8. The windows are the units of 10.2.

For every window the engine keeps, if they fit in the budget `--memoria-tabelle` (synonym of the old `--memoria-piatta`):

1. `WindowSolved`: the solved excluded nodes of the positions of the window, 2 bits per placement and side to move;
2. `WindowClassified`: the classifications of the positions of the window, 4 bits per placement and side to move;
3. with what remains, the flat tables of the database as before (the slice itself, the promotions, the slices with one piece fewer), which a process keeps from one unit to the next of the same slice.

The number of windows (`units_for`) is the smallest for which 1 + 2 (1,5 bytes per placement) fit in three quarters of the budget and, with `--unita`, every unit has at most `--collocazioni-per-unita` placements (default 2·10^10). Positions outside the window (successors that change the configuration of the men, promotions, captures) are classified each time and their solved nodes go into the shared table: the speed and the statistics change, not the answers.

Inside a unit the threads take blocks of the index; for every block the configuration of the men is derived once (`MenKings::men`), then one advances with "next word" / "next combination", and likewise for the kings; a configuration with a man on the promotion row is counted entirely as invalid without building its positions. For every valid placement `MenKings::index(p)` (from the masks) is compared with the counter (`errori_indice`): it is the completeness check (specification 4.2) and during development it stopped a version with an error in the inverse function (slice `FALLITA` with `errori_indice` > 0; the error was also found by the test of the inverse functions on random positions).

### 10.4 Colour symmetry (D)

The lemma, the hypotheses, the argument from the code and what is only tested are in specification 1.7. In the code:

- mode `meta` (self-mirror slice): `scan_unit` scans only White to move; for every violation or discrepancy it keeps the line and that of T(q) (Black to move, key in the order of the slice); `compose_units` copies the counters of White's half onto Black's, sums labels and violations of the two players (lemma 3 (c)), doubles discrepancies and index errors and writes `origine derivata_meta B`;
- mode `coppia` (M ≠ M'): `scan_unit` scans M in full and also keeps the example lines of M' (T(q), key in the order of M'); `compose_units` gives the report of M and, with `mirror_result`, that of M' (swaps of the table of 1.7, `attese` recomputed and count rechecked), which the caller marks `origine derivata <M> <impronta del rapporto di M>`;
- `esegui --simmetria` chooses the mode per slice (pair on the member with the smaller name); the alternative R4 diagnostic is rejected in these modes;
- `riepilogo` accepts derived reports only with `--accetta-derivate` and rechecks them against the source field by field (`check_derived`).

Work saved: at 10 pieces 3232 and 2323 (the largest) are self-mirror and are done by half; the other slices are in pairs and one per pair is done: in all about half of the positions.

### 10.5 What enters the trusted base

`git diff --numstat` with respect to `b43d2f9` (lines with comments): `movegen.cpp` +175 (of which ≈ 100 moved from `scan_fast.cpp`, plus the argument), `rules.hpp` +33, `scan_units.cpp` +494 (new: composition ≈ 190, mirror report ≈ 40, text and rigid parsing of the unit report ≈ 260), `scan_fast.cpp` +457 / −460 (out `FastRank` and the functions on masks; in `MenKings`, window tables, `scan_unit`), `scan_fast.hpp` +207 / −81, `scan_cli.cpp` +573 / −55 (plans, reservations, `componi`, `--simmetria`, `check_derived`: the reservations do not enter correctness, the composition does), `main.cpp` +32 (`maschere`), `scan.hpp` +4, `scan_dama.cpp` +1. Total ≈ 1 980 lines added and ≈ 600 removed in the trusted base; none in `egdb_raw/` (only a test). The second writing of the rules is now a single one, in the generator module.

### 10.6 What remains for speed (for the optimization review)

- **Values of the window**: the windows hold solved nodes and classifications, not yet the database values of their own configurations (nor those of the neighbouring configurations, one man advanced, and of the promotions): at 9–10 pieces every value is read with the checkpoints. The database index is "men first" (FORMATO 4.3): the values of a configuration are a contiguous block per (normalized slice, colour), decodable sequentially. A small per-thread cache of decoded blocks (with an additive function of `egdb_raw` to decode an interval, tested against `lookup`) is the natural step.
- **`MenKings::index`** is computed at every lookup of the window tables; on the slices of kings only or men only (0205, 0404, 4040) the engine is 8–12 % slower than the first version (11): a table for the inner sums, as `FastRank` did, or passing the already known index to the successor of a king move, would recover it.
- `DamaGraph::successors` recomputes `has_capture` already known from `classify`; the successors of the leaves are classified twice (in `check_leaf` and in `solve`).

## 11. Measurements (cluster, Xeon Gold 6238R, 28 threads, g++ 13.3, `-DDAMA_ARCH=x86-64-v2`)

Same node (cpu02, free), compiler, options and slices; "before" = `b43d2f9` (job 36483), "after" = this revision (job 36506). `verify_scan_bench`, one run per process; positions/s per thread; memory peak of the process (including the database pages read). Budget 64 GiB except where indicated.

| slice | pieces | before | after | | without tables before | without tables after | memory after |
|---|---|---|---|---|---|---|---|
| 1122 | 6 | 992 921 | **1 061 828** | +7 % | 504 866 | **626 697** (+24 %) | 544 MiB |
| 0330 | 6 | 852 470 | **1 013 410** | +19 % | | | 232 MiB |
| 2211 | 6 | 968 424 | **1 055 946** | +9 % | | | 543 MiB |
| 2122 | 7 | 732 527 | **826 357** | +13 % | 315 142 | **490 656** (+56 %) | 5,4 GiB |
| 0205 | 7 | 956 205 | 842 747 | −12 % | 528 488 | 528 232 | 779 MiB |
| 3013 | 7 | 766 498 | **912 869** | +19 % | | | 1,9 GiB |
| 0404 | 8 | 649 712 | 599 513 | −8 % | 254 367 | **287 305** (+13 %) | 6,1 GiB |
| 4040 | 8 | 644 674 | 591 399 | −8 % | | | 6,4 GiB |
| 2222 | 8 | 540 219 (2 041 s) | **648 594** (1 700 s) | +20 % | | | 52 GiB (before 52 GiB) |

Windows (the same slice divided because the tables do not fit in the budget): 2122 with 1 GiB (4 windows) 668 891, with 256 MiB (16 windows) 562 079 pos/s/thread (one window: 826 357; no table: 490 656). 2222, unit 3 of 8 with 16 GiB (window of 3,3·10^9 placements, 7 flat tables, 15,3 GiB, 20 GiB peak): 516 875; the same unit in mode `meta` (only White to move): 464 713 pos/s/thread **on the scanned positions**, that is 198 s instead of 356 s for the same unit (−44 %: the derived half costs nothing, the scanned half finds fewer classifications already done in the window table). Pair (1122 scanned, 2211 derived): 1 057 919 pos/s/thread on 1122 alone, that is the two slices in the time of one.

Checks (jobs 36493, 36495): 26 `ctest` tests out of 26 on the cluster and locally; masks and symmetry on every position with 1–5 pieces (312 098 644 valid positions) and 50 million random ones, 0 differences; `confronta.py` core+verify on 2 000 000 positions and core+verify+ref on 80 000, with `maschere` checked on all, no disagreement; stored reports: 2–5 pieces (89, 46 derived by symmetry), 6 pieces (70 full; 70 with 33 derived), 7 pieces (47, 16 derived), **0 different**.

Measurements at 9–10 pieces: 11.1.

### 11.1 Nine and ten pieces (complete database, cpu05)

The measurements of cpu01 (job 36517, node load ≈ 480 on 112 threads) are **discarded**; of that job only the correctness test counts, repeated anyway on cpu05 (job 36557, initial load 0,8): `egdb_fast_paths_database` with `DAMA_EGDB_FAST_MAXP=10` on the complete database (manifest `98caf23f…c985`): checkpoints up to 10 pieces (1,85 GB, built in 181 s), every position of 2–4 pieces and 5 000 000 random ones over 210 slices up to 10 pieces: 0 differences between `Database::lookup`, checkpoints and flat tables, **0 symmetry differences** (`lookup(T p) = lookup(p)`), invalid positions rejected, 8 threads in agreement.

Speed (jobs 36557 and 36571 on cpu05, 28 threads; node load at the start of each measurement between 0,3 and 20, below the 28 threads used):

| slice | unit | placements | mode | outcome | pos/s/thread | expansion graphs | excluded nodes solved | max nodes in a graph |
|---|---|---|---|---|---|---|---|---|
| 3222 (9) | 10000 of 20000 | 1,06·10^7 | full | COMPLETA | 11 217 | 3,2·10^6 | 1,28·10^8 | 48 201 |
| 3232 (10) | 3000 of 16000 | 1,02·10^8 | meta | COMPLETA | 10 794 | 4,9·10^7 | 3,35·10^9 | 2 772 660 |
| 3232 (10) | 8000 of 16000 | 1,02·10^8 | meta | COMPLETA (983 s) | — | 2,0·10^7 | 7,76·10^9 | 9 910 861 |
| 3232 (10) | 8001 of 16000 | 1,02·10^8 | meta | **FALLITA**: graph over 20 000 000 nodes | — | | | |
| 3232 (10) | 800 of 1600 (job 36557) | 1,02·10^9 | meta | **FALLITA**: graph over the default limit of 2 000 000 nodes, from `B:W20,K21,K22,23,29:B13,K14,24,27,K30` | | | | |

(Budget 8 GiB, `--limite-espansione 20000000`, `--memo 20000000`; the window tables all fit in the budget.)

**What it means.** At 9–10 pieces the cost is no longer classification or database reads but the **expansion graphs**: at 7 pieces the largest graph had 1 069 excluded nodes and ≈ 0,8 were solved per position; at 10 pieces there are components of excluded positions (threatened captures among many kings, quiet moves that preserve them) of millions of nodes, and 20–100 are solved per position because the memory of solved nodes (window + shared table of 5,6·10^8 entries) cannot hold them: the same component is solved again from different leaves. At 11 000 positions/s/thread the campaign at 9–10 pieces with 4 jobs of 28 threads would take months (12), and some graphs exceed even 20 million nodes (per-thread memory of a few GB). It does not depend on the new structure (the reference uses the same expansion algorithm, with the same definition of U(s)), nor is it a violation: the complete units have neither violations nor discrepancies. It is the first open question (13).

## 12. Campaign: commands

Every job (up to 4 together, also on different nodes) runs **the same command** on the same output folder in `/work` (shared): the jobs divide the units among themselves; an interrupted job (48 hours) leaves at most the unit in progress, which another will take up after `--scadenza-unita` minutes. Executable: `verify/` compiled with `-DDAMA_ARCH=x86-64-v2` (a single executable for the whole campaign: the units of a slice must have it equal). Memory per job: table budget + ≈ 2 GB (checkpoints) + shared table (`--memo` × 28 × 8 bytes) + the expansion graphs (at 10 pieces a few GB per thread in the worst cases); with 4 jobs per 503 GiB node, `--memoria-tabelle 81920` (80 GiB) and `mem=110gb` in the PBS request.

```sh
V=<build>/dama_verify
DB8=/work/<user>/dama/db_2_8/app                 # 7-8 pezzi (manifesto 7a46c08f...)
DB10=$DAMA_EGDB_FULL                                # 9-10 pezzi: solo sui nodi con la copia completa (cpu04, cpu05)
U=/work/<user>/dama/scan/campagna                # cartella condivisa
# 7 e 8 pezzi (le 29 fette da 7 mancanti, le 72 da 8): 4 lavori, ognuno
$V scansione esegui --db kingsrow2 $DB8 --uscita $U/db8 --pezzi 7-8 --thread 28 --unita \
   --memoria-tabelle 81920 --collocazioni-per-unita 20000000000 --scadenza-unita 30 --accetta-eseguibili-diversi
# 9 e 10 pezzi: 4 lavori sui nodi con il database completo, ognuno
$V scansione esegui --db kingsrow2 $DB10 --uscita $U/db10 --pezzi 9-10 --thread 28 --unita \
   --memoria-tabelle 81920 --collocazioni-per-unita 2000000000 --scadenza-unita 30 \
   --limite-espansione 20000000 --memo 20000000 --accetta-eseguibili-diversi
# alla fine (o in qualsiasi momento): composizione e riepilogo
$V scansione componi --uscita $U/db10 --pezzi 9-10
$V scansione riepilogo --uscita <cartella con tutte le fette 2..N dello stesso database> --pezzi N --accetta-eseguibili-diversi
```

With `--simmetria` (when the coordinator accepts it) the option is added to `esegui` and `--accetta-derivate` to `riepilogo`; the work is roughly halved.

Number of units (from `scansione elenco` and `units_for`; the 80 GiB budget is never the constraint, `--collocazioni-per-unita` is): 7 pieces 76 units (one per slice; 38 with symmetry), 8 pieces 74 (40), 9 pieces with 2·10^9 placements per unit ≈ 1 840, 10 pieces ≈ 8 340.

Estimated duration with the measured speeds (4 jobs × 28 threads): 8 pieces ≈ 6,5·10^11 valid positions at ≈ 600 000 pos/s/thread: ≈ 3 hours of wall time (half with symmetry). 9 pieces ≈ 4,8·10^12 positions at ≈ 11 000: **≈ 45 days** (≈ 22 with symmetry). 10 pieces ≈ 2,2·10^13 at ≈ 11 000 or less: **≈ 7 months** (≈ 3,5 with symmetry), and with graphs over 20 million nodes that make the units that meet them fail. Hence the commands for 9–10 pieces are ready but **the campaign at 9–10 pieces is not feasible this way**: question 13.1 must be resolved first.

## 13. Open questions

1. **Expansion graphs at 9–10 pieces** (11.1). The components of excluded positions reach 10–20 million nodes and are solved several times. Possible routes, none implemented (they are changes of computation, not of semantics, but they must be decided): (a) a much larger memory of solved excluded nodes, persistent across units (for example on disk per slice, or window tables also for the neighbouring slices), so that every component is solved once; (b) a computation by components: find the components of excluded nodes of a window and solve them with a local retrograde analysis before checking the leaves; (c) a higher expansion limit, with the per-thread memory that follows. The limit to use must also be decided (today 2 000 000 by default: at 10 pieces it makes units fail).
2. **Different databases for 2–8 and 9–10 pieces.** The reports up to 8 pieces are made with the 2–8 manifest (`7a46c08f…`); those at 9–10 pieces require the complete database (`98caf23f…`). The summary requires a single database: to discharge the premise with N = 10 the 2–8 slices must also be redone with the complete database (a few hours with the fast engine), or the proposal of SCANSIONE 5.5 (`database_ridotto`) must be adopted.
3. **Symmetry**: switching to `--simmetria` as the default for the campaign (it halves the work) is a decision of the coordinator (SCANSIONE 1.7).
4. The two measured slices of kings only or men only (0205, 0404, 4040) are 8–12 % slower than the first version (10.6).
5. The example line in the limit case of SCANSIONE 5.1 (e): the rule chosen is that of the reference with one thread.
