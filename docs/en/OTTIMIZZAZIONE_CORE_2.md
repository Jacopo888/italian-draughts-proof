> English translation of docs/OTTIMIZZAZIONE_CORE_2.md as of commit c3577c1. The Italian original is the authoritative text.

# Second optimisation of core

Measurements of 13 November 2026, Xeon Gold 6238R, g++ 13.3.0 on the cluster, one thread with fixed
affinity. Baseline: `core/` of commit
`0e98985287b30a11499740cb3fc24fb56a730105`, frozen in the first job,
**36509**, under `$BUILD/baseline-src/core`. SHA-256 of the original `movegen.cpp`:
`5950ba8b314a1fc58644badef6cf97e9d8802a7c1e1ada3eec3e23ab3d764b25`.
The frozen source was not overwritten in the subsequent jobs.

## Measured result

The largest gain concerns the path required by the solver: generation,
sorted keys and hash. Historical generation and perft remain on a par.
No modification in `solver/`, no change of rules and no test weakened.

Final measurements of job **36519**, alternating pairs on the same CPU.
The consumer benchmark calls the frozen library directly,
reuses an already reserved `vector<Key>`, applies the actual comparator and hash
of `solver/src/common.hpp`. The new buffer also produces the material.
The parent's context is already available, as expected for a node in the search.
Seven pairs, 2048 passes over 2048 positions per corpus, that is 4.194.304
expansions per sample. Medians of CPU time, nanoseconds per expansion:

| Native corpus | Old: list + keys + sort + hash | New incremental | Factor | New with historical hash |
|---|---:|---:|---:|---:|
| Quiet opening | 125,66 | 54,10 | 2,32× | 56,36 |
| Mixed middlegame | 116,33 | 57,14 | 2,04× | 58,98 |
| Endgames with captures | 57,75 | 59,31 | 0,97× | 58,12 |

With material and immediate classification of the children, the native comparison
becomes **218,98 → 129,85**, **192,22 → 124,02**, **83,22 → 81,47 ns**.
The portable mode measures respectively **131,33 → 75,26**,
**120,02 → 81,51**, **78,16 → 79,67 ns** without classification and
**294,69 → 150,25**, **244,79 → 150,72**, **113,06 → 101,62 ns** with it.
The measurements include the consumption of all results and an order-sensitive
checksum. The checksums of the legacy hashes are compared exactly.

The demonstrated saving per native expansion is about **0,072 µs** in the opening
and **0,059 µs** in the middlegame, including the hash. With immediate classification
it rises to about **0,089** and **0,068 µs**. The endgames of the sample have on average
only 1,26 children: there the sort costs little and the Zobrist update of captures
can cost more than the old hash. There is no general gain on captures.
The legacy path also remains useful for this case.

The solver profile indicated by the client, 0,36 µs for generation,
conversion and sort and about 0,5 µs for hash and prefetch, includes other work
compared with this microbenchmark. The saving in the whole solver must be measured
after integration: table accesses, cache misses, prefetch and database
classification are not performed by this API. Avoiding a second container,
allocations and hash recomputations is a necessary part of the integration.

Seven pairs of 4096 passes measure the native historical path:

| Operation | Baseline | Final |
|---|---:|---:|
| Initial perft 11, million leaves/s | 143,33 | 143,67 |
| List opening, ns | 26,16 | 26,13 |
| List middlegame, ns | 35,21 | 35,19 |
| List endgames with captures, ns | 44,47 | 44,48 |
| Count opening / middlegame / endgames, ns | 7,50 / 14,19 / 42,19 | 7,51 / 14,19 / 42,20 |
| Move existence, ns | 3,35 / 2,96 / 4,05 | 3,34 / 2,96 / 4,05 |
| Capture for at least one colour, ns | 5,41 / 6,72 / 7,39 | 5,44 / 6,73 / 7,39 |

The portable build goes from 124,14 to 124,17 million leaves/s. These
small differences do not demonstrate a speed-up. The quiet count
continues to use the popcounts of the destinations; captures still require
exact deduplication. The two boolean queries continue to avoid
DFS and lists.

The raw data, medians, logs and verification reports are kept in
[`core/measurements/core2/`](../../core/measurements/core2/), separated by job.
The complete disassemblies remain in the `_cluster/core2/` outputs;
the commands at the end allow them to be regenerated.

## Interface for the solver

The additional API is in `core/include/dama/solver.hpp`. `Position`, the old
public signatures and the CLI keep their meaning. No file of the
solver is modified.

`SolverSuccessorList` contains up to 256 `SolverSuccessor` in a fixed array.
Each element takes 32 bytes: `Position key` (16), `uint64_t hash` (8),
`uint32_t material` (4), `uint32_t flags` (4). The list requires about 8 KiB:
it must be reused per activation, taking into account the depth of the search.
There is no dynamic allocation inside the generator.

The logical key is exactly the solver's: 13 bytes, in the order
`side`, `white` big endian, `black` big endian, `kings` big endian. In the buffer
it remains expressed as integers: do not serialise the 16 raw bytes of `Position`.
The side to move takes 32 bits in memory and is 0 or 1; it is not a goal bit.
The reserved goal of the specification introduces no canonicalisation here.
`solver_key_less` compares `(side, white, black, kings)`. The order of the
old API remains unspecified; that of the new one is guaranteed.

The material is split into four independent bytes, from the least to the most
significant: white men, white kings, black men, black kings. Each
counter admits 0–32, also for structurally valid positions with more
than twelve pieces per colour. Example: `wm = material & 255`,
`wk = (material >> 8) & 255`, `bm = (material >> 16) & 255`, `bk = material >> 24`.
The totals are `nw=wm+wk`, `nb=bm+bk`.

With `SolverFacts::None`, the default, `flags` is zero. With `Classify`,
`FactsValid` is set and `NoLegalMove`, `CaptureToMove`,
`CaptureOther` are available. The disjunction of the last two answers the question on
captures for both colours. The two pieces of information are separate because
RISOLUTORE 8.2 distinguishes a capture for the side to move from an opponent's capture.
To classify, the original order must be respected: no moves, capture
for the side to move, opponent's capture, colour without pieces, database coverage.
Do not confuse the absence of quiet moves with the absence of legal moves.

### Hash and context

`solver_context(p)` produces `{hash, material}`. In the default mode
`SolverHash::Incremental`, `{child.hash, child.material}` is the context
of the child: store it together with the node and pass it to the overload that accepts
`const SolverContext&`. The context must correspond exactly to `p`.
The overload without context rebuilds it: useful for roots, more expensive
when used systematically in the search.

Version 1 of the hash is a deterministic Zobrist over three independent
32-bit planes (`white`, `black`, `kings`) and a value for Black to move. The 97
constants are generated at compile time: initial state
`0x243f6a8885a308d3`, increment `0x9e3779b97f4a7c15` before each extraction,
the solver's `mix64` finaliser, order white 0–31, black 0–31,
kings 0–31, side to move. The quiet move uses a single precomputed difference
constant, including change of side to move, movement of the king and promotion.
Captures apply XOR only to the changed bits. It is not a cryptographic hash;
as the specification requires, the tables must in any case compare the whole
key. No position identity is decided through the hash.

`SolverHash::Legacy` and `solver_legacy_hash(p)` reproduce exactly
`solver::key_hash`: `mix64((white | (uint64_t(black)<<32)) ^
mix64(uint64_t(kings)*2 + side + 0x9e3779b97f4a7c15))`.
The two non-linear mixes do not allow a local XOR update. In the
quiet path the inner mix is reused when the kings do not change.
In legacy mode `child.hash` is not an incremental context: build the
context with `solver_context(child.key)` if one then switches to the new mode.

### Change required in the consumer

1. Include `dama/solver.hpp` and keep the incremental context in the node.
   Whoever compiles the sources directly must add `core/src/solver.cpp`
   to `movegen.cpp` and `fen.cpp`; the CMake target `damacore` already includes it.
2. Replace generation, conversion to `vector<Key>`, `sort` and the hashing
   loop with `generate_solver_successors(p, context, buffer, hash, facts)`.
   Iterate `buffer.child[0..buffer.size)`, already unique and sorted.
3. Pass `child.hash` to all tables and to the prefetch routines. If a
   table internally calls `key_hash`, add an overload that accepts
   the hash: recomputing it would nullify part of the saving. With the new hash,
   update consistently TT, archive, PEND, path and auxiliary maps.
   Empty the previous tables when changing algorithm; the certificates
   continue to serialise the same complete key.
4. The fields of `child.key` are already the integers of `Key`. A conversion to the
   historical type can remain only at the boundary with the archives that require it;
   avoid a second vector of keys during expansion.
5. If immediate classification is requested, reuse flags and material.
   For deferred evaluation choose `None` and classify only the children
   actually visited. The generator does not access the database.

The buffer must not be overwritten while the parent still uses its children.
The context does not change key, priority rules, witnesses or the order of
ties. The conversion of the masks into the `egdb_raw` format remains the task
of the consumer and is not included in the generator.

## Why quiet moves need not be sorted

All children have the same side to move and only the mask of the colour
that moves changes. If the destination has an index lower than the origin, the new
mask is lower than the parent's: sorting it means visiting the origins
in decreasing order and the two destinations in increasing order. If the
destination has a higher index, the mask is higher: first destination
increasing and, on a tie, origin decreasing. An empty destination cannot
coincide with the occupied origin of another move. The moves of the first
group precede all those of the second. The reasoning also holds for
kings moving backwards and for promotions; the keys already differ in the
mask of the pieces, before comparing the kings.

For captures the priorities can cancel what was found earlier.
Sorted insertion replaces the deduplication scan, using
the final buffer directly. The material is updated at insertion
from the N and D fields of the priority and from any promotion. Hash and flags are
completed after the DFS has determined the best priority, avoiding
this work on discarded results. There is no intermediate list to
convert nor a final sort.

## Experiments and decisions

The corpora are those of the first pass: quiet opening, mixed
middlegame and endgames with captures, 2048 positions each, with the same normative
positions of chains and rings. The baseline alternates with the candidate, also
inverting the order in the following pair. All performance decisions
use the cluster; on the laptop only compilations and smoke
tests at low priority and with one thread were run.

| Test | Effect measured on the cluster | Decision |
|---|---|---|
| Emission of quiet moves already sorted, C++ | Job 36515: 127,37 → 70,75 ns in the opening, 118,36 → 78,25 in the middlegame, with incremental hash | Kept as the portable algorithm |
| Interleaving of the two directional masks with PDEP | In the same job: 70,75 → 52,84 ns and 78,25 → 56,80; about 1,34× and 1,38× over the sorted C++ | Kept for BMI2 |
| Incremental Zobrist hash with precomputed differences of quiet moves | Job 36519: relative to the fused legacy 56,36 → 54,10 ns and 58,98 → 57,14; captures 58,12 → 59,31 | Kept, selectable together with the legacy one |
| Context kept in the node | Job 36519: rebuilding it every time costs 71,49 / 80,55 / 85,39 ns, against 54,10 / 57,14 / 59,31 with context available | Dedicated overload; rebuilding reserved for roots or occasional consumers |
| Material updated from N, D and promotion; optional facts sharing the masks | Final overall comparison with classification: 218,98 → 129,85 ns and 192,22 → 124,02 | Kept; no attribution of the gain to a single popcount |
| Solver code in the same unit as the historical generator | Jobs 36513 and 36515: some capture queries slow down by about 10–13%, even without changing their algorithm | Separated into `solver.cpp`; the final comparison of the old APIs returns to parity |
| Local counter during emission, direct writing of the key and context read only once | Included in the final version of job 36519, 54,10 / 57,14 ns; no isolated advantage quantified relative to the previous job | Kept with the complete comparison and the final verification |
| Deduplication through two 64-bit C++ comparisons | Job 36513: endgame list 0,374219 → 0,389195 s, about 4% slower | Discarded |
| Deduplication with 128-bit SIMD comparison through intrinsics | Job 36513: 0,375000 → 0,375145 s, substantially equal | Discarded |
| Deduplication with GNU assembly, first version with temporary operand in memory | Job 36513: 0,373907 → 0,403936 s, about 8% slower | Discarded; the memory constraint was also corrected in the following version |
| Preventing GCC clones of the DFS with `noclone` | Job 36513: 0,374420 → 0,387392 s in the endgames, about 3,5% slower | Discarded |
| Corrected assembly with temporary in a register | Job 36522: endgames 0,373222 → 0,382375 s against the scalar; 0,370459 → 0,381520 against the intrinsics, about 3% worse | Discarded |

The times of the last four rows are over 8.388.608 generations, seven
alternating pairs. They are not comparisons between different ISAs. A smaller static number
of instructions does not imply fewer cycles: the scalar comparison can exit early
when the white mask differs, whereas SIMD always reads the whole key.
The first assembly version also forced the compiler to materialise
a temporary on the stack and introduced the stack protector check.

The assembly test is contained in `core/experiments/`, with the C++ twin and
the intrinsics version. It is not included in the production library.
The test compares the three kernels on ten million random pairs, half equal
and half with one bit different in one of the 128 positions.

Job **36522** repeats the tests on the final code: two 64-bit C++
comparisons slow down the endgames by about 2,8%; the intrinsics improve only by
0,3%, within the variability; the corrected assembly slows down by about 2,5% over the
scalar. There is no assembly kernel that beats the best C++ on this workload.

Static counts from `objdump`, without padding instructions:

| Deduplicator | Instructions in the longest branch of the loop | Exit at the first differing mask | Instructions in the whole `complete` |
|---|---:|---:|---:|
| Original and final scalar | 11 | 5 | 75 |
| Two 64-bit C++ comparisons, final | 8 | 6 | 75 |
| SIMD intrinsics, final | 7 | 7 | 73 |
| Initial assembly with temporary in memory | 8 | 8 | 84 |
| Corrected assembly with temporary in a register | 8 | 8 | 74 |

The loop count includes advancing, end check and comparison;
it excludes prologue and construction of the position. The SIMD versions do not have
the early exit after the first mask. The corrected assembly removes ten
static instructions from the initial function and the temporary on the stack,
but keeps one instruction more than the intrinsics in the loop. These are
static instruction counts, not micro-operations or dynamic counters:
the cluster does not provide `perf`. The details with the address ranges
are in `36522/instructions.txt` and the disassemblies in `_cluster/core2/36522/`.

### Hash: cost and distribution

The historical hash shows no distribution problem in the sample tested.
Over one million random positions with 12 pieces per colour and 65.536 buckets,
the chi-square/degrees-of-freedom ratio is **0,997662** for the legacy one and
**0,998908** for Zobrist; the maxima are 34 and 35 elements per bucket.
The Zobrist sample leaves one bucket empty, the legacy one none. This is a
diagnostic check on the low bits, not a proof of absence of
collisions nor a reason to eliminate the comparison of the complete key.

The reason for the proposed change is the cost of updating: for a quiet
move the new hash requires a read of the precomputed difference
and an XOR with the parent. The old hash recomputes the outer mix for every child
and the inner one when the kings mask changes. Captures with many
modified bits can reverse the advantage, as the sample shows.

### Alternatives considered without implementation

No tests of magics for long rays were run: in Italian draughts
as implemented here the king too jumps and moves over short distances. The existing
kernel already extracts the four choices through two PEXTs. Large ray
tables do not solve the cost of the priorities and of the already captured pieces that
remain blocking during the sequence. I did not implement another mapping
of the board: the public key would require the conversion
back anyway. I do not attribute times or gains to these hypotheses. A batch
classification of several children remains a possible later test, above all
for those who use immediate evaluation.

## Verification of the result

The production sources of job 36519 and of job **36520** have the same
SHA-256, reported in the respective `sources.sha256`. After the measurements only
the test bridge of the C++ twin and the scripts/reports were added;
no change to the measured library.

For **both** builds, portable and native:

* `ctest`: five tests passed, including the selftest with E1–E16 and the regression
  perft table. No test removed or lightened.
* `perft_check core/PERFT.txt 18446744073709551615`: **114 rows checked,
  zero skipped, zero errors**; it includes the initial position at depth 12,
  **367.911.475**.
* `core_diff 10000000`: exact sets, count, captures, mobility and absence
  of duplicates equal to the frozen baseline; 5.455.994 positions with captures,
  maximum observed 42 successors. Job 36519.
* `solver_diff 10000000`: integer keys, order of the solver's real
  comparator, both hashes, material and flags. Ten million random
  positions up to **32 pieces**, plus 80 normative/terminal cases that cover
  both overloads and the options; **35.349.131 children**. Job 36519.
* The same ten-million comparison also directly checks
  the C++ implementation compiled in a separate namespace without PDEP, with
  the same ISA as the candidate. It therefore includes the equivalence of the BMI2 kernel
  and of the C++ twin in the native build. Job 36520.
* `confronta.py`, core/verify: **1.000.000** positions, 250.000 per generator
  uniform, playout, capture, stress, seed `sol-core2-final`. Job 36520.
* `confronta.py`, core/verify/ref: **20.000** positions, 5000 per generator,
  seed `sol-core2-ref-final`. Job 36520.

The independent comparisons include the conformance table of the inputs and
additional perfts with the fractions of the first pass. The comparisons decide
equality through complete keys; checksums serve only the benchmarks.
The reference Zobrist hash in the test regenerates all the constants and walks
the 96 bits of the three planes, independently of the difference tables used
in production. No discrepancies in the rules emerged.

## Reproduction

All jobs use only `scripts/cluster/sol_job.sh`, label `core2`, one job
at a time. The benchmarks request two cores but are pinned to a single core
among those granted to the process, chosen with `os.sched_getaffinity(0)`.
`perf`, LTO and PGO are not used. The pairs alternate baseline/candidate
and candidate/baseline; raw TSVs and medians are both kept.

On a new cluster area, prepare the baseline archive from PowerShell
before running the first job. If the area already contains the frozen baseline,
the script reuses it without overwriting it:

```powershell
git archive --format=tar --output=core/baseline-core2.tar 0e98985287b30a11499740cb3fc24fb56a730105 core
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 2 15 4 core/cluster_jobs/01_baseline.sh core verify egdb_raw scripts ref docs solver
Remove-Item -LiteralPath core/baseline-core2.tar
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 2 20 4 core/cluster_jobs/04_final_measure.sh core verify egdb_raw scripts ref docs solver
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 8 45 8 core/cluster_jobs/05_independent.sh core verify egdb_raw scripts ref docs solver
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 2 10 4 core/cluster_jobs/06_assembly.sh core verify egdb_raw scripts ref docs solver
```

Job 36519 had completed all the production verifications and measurements before
stopping in the compilation of the supplementary assembly comparison:
an include was missing in the shared experimental source after the separation
of the units. The harness-only problem is corrected in the delivered scripts;
the supplementary comparison was repeated successfully in job 36522.

`02_experiments.sh` and `03_order.sh` keep the procedure of the intermediate
tests, reapplied to the current sources. The historical times correspond to the
sources of that stage, not to a promise to reproduce bit for bit an
intermediate binary from the final sources. The first benchmark of job 36513
used the differential bridge with a copy and an additional capture check:
its consumer measurements are not used for the final result.
Jobs 36515 and 36519 call the baseline directly.

To compile and do only quick checks on the laptop:

```powershell
wsl -e bash -lc 'cd <home>/dama-sol-core2 && nice -n 19 cmake -S core -B ~/dama-build/sol-core2-native -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON && nice -n 19 cmake --build ~/dama-build/sol-core2-native -j1 && nice -n 19 ctest --test-dir ~/dama-build/sol-core2-native --output-on-failure'
```

`DAMA_ORDER_PDEP=OFF` selects the C++ twin even on BMI2 CPUs;
`DAMA_NATIVE=OFF` uses the portable target. PDEP remains automatically excluded
when `__BMI2__` is not defined. The pre-existing PEXT options remain valid.
To regenerate the static instruction count, use `objdump -d -C
-Mintel` on the object and `core/tests/instruction_counts.py` on the outputs:
scripts 04 and 06 include these commands.

## Limits and integration

The fixed buffer is larger than `SuccessorList`: consider the 8 KiB per
level before placing it in every recursive frame. The context must remain
consistent with the key, and a legacy hash cannot be reused as a
Zobrist context. The serialised keys and the certificates remain unchanged;
tables that change hash must be rebuilt.

The native build requires the compatible CPU on which it is compiled. The selection
happens at build time, without dynamic dispatch per node. No normative
interpretation was modified, including priorities, rings and passing
over the origin. No rule branch was corrected on the sole basis of the
optimisations.
