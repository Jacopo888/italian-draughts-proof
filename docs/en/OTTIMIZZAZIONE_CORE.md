> English translation of docs/OTTIMIZZAZIONE_CORE.md as of commit c3577c1. The Italian original is the authoritative text.

# Optimisation of core

Review of 13 November 2026. Baseline: commit
`b9b90db28f3a6a382ff7535228edacd13d1259fe`, archived before the changes.
The local measurements are on an i5-8350U, WSL2, g++ 15.2.0, a single thread per
benchmark. g++ 13.3 and Xeon 6238R are not available here: the commands below
allow the verification to be repeated on the cluster. No dependency added.

## Result and limits of the measurements

The existing public functions, the format of `Position` and `SuccessorList`, the
CLI and the sets of successors are unchanged. Two boolean queries are added
to spare the solver useless work. The default build remains
portable; BMI2 is used only when enabled by the compiler's target.

The final results are reported in the TSVs in `core/measurements/`. Each pair
runs first old/new, then new/old in the following pair. The tables
use medians of the process CPU time; the raw data also keep the real
time, the number of calls and a checksum of the results. The checksum
check serves to verify the benchmark's work; it does not replace the exact
comparisons of the sets.

The laptop is shared: even CPU time is affected by frequency and
temperature. Small differences and variations on unmodified functions are not
proof of a gain. `perf stat` could not be run because `perf` is not
installed; instruction or branch-miss counts are not available.

### Final measurements: same ISA, old against new

Five alternating pairs, affinity on logical CPU 2, 2048 passes per corpus.
Each row other than perft comprises **4.194.304 calls**. Times are CPU
seconds; the factor is the ratio between the old and new medians. Corpus creation
times are excluded. For the solver the relevant measurement is `list`.

Native build, without LTO/PGO ([medians](../../core/measurements/native.tsv),
[samples](../../core/measurements/native.raw.tsv)):

| Workload | Old, CPU s | New, CPU s | Factor |
|---|---:|---:|---:|
| Initial perft 11, 81.647.058 leaves | 2,640 | 2,209 | 1,20× |
| List opening | 0,642 | 0,451 | 1,42× |
| List middlegame | 0,974 | 0,552 | 1,76× |
| List endgames with captures | 1,674 | 0,784 | 2,14× |
| Detect capture, opening | 0,082 | 0,066 | 1,24× |
| Detect capture, middlegame | 0,106 | 0,063 | 1,70× |
| Detect capture, endgames | 0,210 | 0,112 | 1,87× |
| Count successors, opening | 0,104 | 0,095 | 1,09× |
| Count successors, middlegame | 0,323 | 0,223 | 1,45× |
| Count successors, endgames | 2,034 | 0,639 | 3,18× |

The perft corresponds to **30,93 → 36,96 million leaves/s CPU**. The lists
correspond respectively to about 6,53 → 9,31, 4,31 → 7,59 and 2,51 → 5,35
million generations/s CPU. The new `has_legal_move` is 2,19×, 8,57× and 33,02×
faster than the old test by counting, in the three corpora. The new
`has_capture_either_side` is about 1,90–2,04× faster than the two old calls.

Portable build, without BMI2 or popcount imposed by the target
([medians](../../core/measurements/portable.tsv),
[samples](../../core/measurements/portable.raw.tsv)):

| Workload | Old, CPU s | New, CPU s | Factor |
|---|---:|---:|---:|
| Initial perft 11 | 3,140 | 2,529 | 1,24× |
| List opening | 0,807 | 0,527 | 1,53× |
| List middlegame | 1,022 | 0,707 | 1,45× |
| List endgames with captures | 1,607 | 1,172 | 1,37× |

The variability is substantial: in the five native pairs the ratio of perft
times varies between 0,98× and 1,55×; the median of the per-pair ratios is 1,27×. For the
lists the new one is faster in all five pairs: the minimum ratio is
1,16× in the opening, 1,33× in the middlegame and 1,46× in the endgames. Do not read 1,20×
as a precise percentage of the machine. The cluster must confirm the values.

### LTO and PGO: mixed effects

These comparisons also use five pairs and the benchmark with a compiler
barrier. The table shows the ratio of the medians; values below 1
indicate a worsening.

| Workload | LTO relative to native | PGO relative to LTO |
|---|---:|---:|
| Perft 11 | 0,90× | 1,05× |
| List opening | 0,81× | 0,87× |
| List middlegame | 0,90× | 0,96× |
| List endgames with captures | 1,08× | 1,25× |

LTO speeds up above all the boolean queries: `has_capture` improves
by 1,75–5,52× relative to the native build. PGO improves the counts by
1,21–1,76× relative to LTO, but not all the paths of the list or of the new
mobility query. The data are in
[`lto.tsv`](../../core/measurements/lto.tsv), [`pgo.tsv`](../../core/measurements/pgo.tsv)
and in the respective `.raw.tsv` files. The two options remain **disabled by
default**: for the solver's node expansion I would start from the plain native
build and then measure the whole consumer on the cluster.

An additional direct comparison, native baseline against new with LTO+PGO,
measures perft **3,286 → 1,663 CPU s**, about 24,85 → 49,09 million leaves/s,
and lists 2,03×, 2,07× and 2,68× faster
([medians](../../core/measurements/pgo-vs-base.tsv),
[samples](../../core/measurements/pgo-vs-base.raw.tsv)). It is a separate comparison:
do not multiply ratios from different tests and do not compare absolute times
across tables. Even the same baseline executable changes speed noticeably
during the session. The sign of the overall advantage is much more reliable
than its percentage value.

## What cost time in the previous version

The list was already fixed and without heap: introducing another buffer would not have
eliminated allocations. Copies of positions are 16 bytes. The main
work was instead in these points:

* Capture detection moved the pieces up to the landing square and then brought them
  back to the origin: four geometric shifts per direction.
* Simple moves used variable directions, consulted the inverse neighbour
  and rebuilt two bits every time. They also repeated a capacity check
  that cannot fail here.
* The capture DFS had variable directions, piece type and king
  handling. g++ duplicated large parts of the recursion and of the completion.
  In the measured build, DFS and capture generation took about
  16 KiB of hot code; specialisation with non-unrolled recursion
  reduces them to about 2 KiB before the PEXT path. It is a static figure from the disassembly,
  not a sampling of cycles.
* The priority key was rebuilt from the four fields at every leaf.
* `count_successors` counted separately the two directions of men and the
  four of kings. In the presence of captures it builds the list anyway, because
  it must respect priority and identity by position.

In the first samples, one million quiet lists required about 0,11 CPU s,
one million endgame lists with captures about 0,31 s, and detection alone about
0,01–0,04 s. These are measurements of overall cost, with consumption of the results in the case
of the list; not an additive breakdown of a hardware profile.

## Measured interventions

The stages are cumulative experiments; acceptance concerns the final
result verified against the baseline. The TSVs keep the effects of each test.
The first tests use three pairs and 512 passes over the corpus, the confirmation
of the count seven pairs and 4096 passes.

In the first stages the endgame sample used the order of evaluation of the
arguments chosen by GCC. The delivered version makes that order explicit:
the hash of the sample may therefore differ in the final TSVs. In every old/new
comparison the corpora coincide, as checked by the measurement program.

| Test | Local effect relative to the previous stage | Decision |
|---|---|---|
| Backward detection with two shifts | Improves some cases of `has_capture`, but no stable gain on the list | Replaced by the direct masks |
| Jump shifts ±7/±9 with masks against the edge; specialised simple moves; counting of the common directions | Lists opening 1,59×, middlegame 1,48×; perft 1,10× | Kept |
| Separate DFS for white men, black men and kings; shared completion; non-unrolled recursion; incremental key | Lists endgames 1,79×, middlegame 1,28×; perft 1,24× | Kept |
| Two PEXTs to obtain the jump choices of a king | Lists endgames 1,29×, count endgames 1,33×; perft about unchanged | Kept for BMI2 targets, can be disabled |
| Two 32-bit masks merged for a single 64-bit popcount | The confirmation shows count opening 0,90× and middlegame 0,89× | Discarded |

The variations on the other functions in these experiments include noise and
different code layouts: I do not attribute those changes to the popcount alone.
LTO and PGO are explicit options; their results are in the final comparisons.

Deduplication remains an exact comparison with the list already emitted. I did not
introduce hashes, large tables or new pruning rules. I did not modify
FEN, normative geometry, or rules R1–R5.

### Why the incremental key preserves the priorities

The encoding `N<<45 | Q<<44 | D<<38 | V` remains. Each jump adds `1<<45`.
For a king that captures a king, `1<<38` and the current bit
of V are also added; V starts from `1<<31` and goes down one position at each jump. Each bit
of V is added at most once; the fields do not overlap. For a
man Q, D and V remain zero. Promotion still stops the sequence.
The priorities are applied to the sequences before eliminating duplicate positions.

### Tables and portability

The tables are `constexpr`, small and without run-time initialisation. The
landings of a jump always have offset ±7 or ±9: a mask excludes the cases
that would cross the edge. The portable version of the DFS directly checks
the masks of jumped piece and landing in two or four
directions known at compile time.

In the BMI2 path, the increasing order of the bits of neighbours and landings is the same:
SS, SD, GS, GD, excluding jumps off the board. Two PEXT extractions therefore give
compatible masks; their AND contains only the possible jumps. Only these
are enumerated. There is no dynamic dispatch per node. `DAMA_PEXT=OFF`, or
`-DDAMA_NO_PEXT=1` in direct compilations, allows the path to be compared or excluded.
On CPUs with slow PEXT this alternative must also be measured.

## API and indications for solver and egdb

The existing signatures remain usable without changes. To produce the complete
list, keep using `generate_successors(p, list)`: it writes directly
into the caller's fixed buffer. A new container is not needed.

`bool has_legal_move(const Position&)` answers only whether a legal move
exists, without DFS, count or list. First it looks for a step towards a free
square. If it finds one, either that step is legal or it is replaced by a mandatory
capture: in both cases a move exists. If it finds no steps, it checks
for the presence of a first capture, without enumerating the sequences.

In `solver/src/instance_dama.cpp`, the initial test
`count_successors(p) == 0` can become `!has_legal_move(p)`. This avoids
especially the complete generation of captures in nodes that only require
a terminality check. When the solver must expand the node anyway,
it is better to generate a single list and reuse it.

`bool has_capture_either_side(const Position&)` ignores the side to move and reuses
occupancy and masks for the two colours. In `egdb/src/lookup.cpp` it can replace
`has_capture(p) || has_capture(q)`, where q differs only in the side to move. In the solver
the order of the checks must be kept when it distinguishes one's own capture from an
opponent's: the new function provides only the disjunction.

I did not change the consumers outside `core/`. The new functions are declared
only in the public header; `solver/` and `egdb/` can still compile
`movegen.cpp` and `fen.cpp` directly. With `-march=native` the BMI2 path is
selected in those compilations too. LTO/PGO must be enabled in the
build of the whole consumer executable to optimise across its boundaries.

## Corpus and exact comparison

`core_bench` builds outside the measurement three corpora of 2048 positions:

* opening: first 16 plies of random games, without a capture for the side to move;
* middlegame: from 16 plies onwards, at least 10 pieces, with and without captures;
* endgames: few pieces, high proportion of kings, all with a capture; one eighth of the
  sample contains the normative examples with chains, rings and ties between paths.

The seed is `7640891576956012809`; the successors are sorted before choosing
the one for the playout. The calls to the random generator have an explicit order.
The TSV header contains the corpus hash, number of positions with a capture and sum
of degrees. The comparison stops the measurements if the corpora or results differ.
The `list` measurement reads all the positions produced, including the three masks and
the side to move. `capture` measures only `has_capture`; `count` the exact count;
`mobility` compares the new query with `count_successors != 0`;
`either` compares it with two calls to the old detection. The initial perft
at depth 11 uses the convention of distinct successors and counts the last
level in bulk, as before.

`core_diff` compiles the frozen sources with the namespace renamed and a small
C bridge. It shares no part of the new implementation with them. For each position
it compares the sorted arrays of positions, checks the absence of duplicates,
count and boolean queries. In case of error it prints seed, index, FEN
and the two complete lists. It does not use checksums to decide equality.

Ten million positions cover cyclically every split of 2–24 pieces
between the colours, including empty sides and material beyond 12 per side, with percentages
of kings 0, 33, 66 and 99 and structurally valid promotions. In the sample there are
5.455.994 positions with captures and 5.626.405 with at least half of the pieces promoted;
the maximum observed is 42 successors. The whole test is reproducible and stays in the
repository; it does not replace the independent generator of `verify/`.

## Reproduction

All the following Linux commands are run from WSL in the root of this
worktree. From PowerShell: `wsl -e bash`, then `cd <home>/dama-sol-core`.
Use at most two jobs and wait for the tests to finish before measuring.
The build folders use exclusively the prefix `sol-core`.

### Freezing and compiling the baseline

In this worktree the `.git` file contains a Windows path. The archive was
therefore created with git from PowerShell:

```powershell
git archive --format=tar --output=core/sol-core-baseline.tar b9b90db28f3a6a382ff7535228edacd13d1259fe core
wsl -e bash -lc 'mkdir -p ~/dama-build/sol-core-base-src; tar -xf core/sol-core-baseline.tar -C ~/dama-build/sol-core-base-src'
Remove-Item -LiteralPath core/sol-core-baseline.tar
```

On a Linux checkout, the equivalent is:

```bash
mkdir -p ~/dama-build/sol-core-base-src
git archive b9b90db28f3a6a382ff7535228edacd13d1259fe core | tar -x -C ~/dama-build/sol-core-base-src
```

Then, in WSL or on the cluster:

```bash
cmake -S ~/dama-build/sol-core-base-src/core -B ~/dama-build/sol-core-base -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON
cmake --build ~/dama-build/sol-core-base -j2
ctest --test-dir ~/dama-build/sol-core-base --output-on-failure
~/dama-build/sol-core-base/perft_check ~/dama-build/sol-core-base-src/core/PERFT.txt 18446744073709551615
g++ -O3 -DNDEBUG -march=native -std=c++20 -Wall -Wextra -I$HOME/dama-build/sol-core-base-src/core/include core/tests/benchmark.cpp $HOME/dama-build/sol-core-base/libdamacore.a -o $HOME/dama-build/sol-core-base/core_bench
```

### Compiling and verifying the result

```bash
cmake -S core -B ~/dama-build/sol-core-native -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core
cmake --build ~/dama-build/sol-core-native -j2
ctest --test-dir ~/dama-build/sol-core-native --output-on-failure
~/dama-build/sol-core-native/perft_check core/PERFT.txt 18446744073709551615
~/dama-build/sol-core-native/core_diff 10000000
cmake -S verify -B ~/dama-build/sol-core-verify -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/sol-core-verify --target dama_verify -j2
PYTHONDONTWRITEBYTECODE=1 python3 scripts/confronta.py --impls core,verify --core-exe $HOME/dama-build/sol-core-native/dama_core --verify-exe $HOME/dama-build/sol-core-verify/dama_verify --gens uniform:250000,playout:250000,capture:250000,stress:250000 --jobs 1 --seed sol-core-2026 --perft-frac 0.001 --deep-frac 0.01 --json $HOME/dama-build/sol-core-native/confronta-after.json
PYTHONDONTWRITEBYTECODE=1 python3 scripts/confronta.py --impls core,verify,ref --core-exe $HOME/dama-build/sol-core-native/dama_core --verify-exe $HOME/dama-build/sol-core-verify/dama_verify --n 2500 --jobs 1 --seed sol-core-ref --perft-frac 0.01 --deep-frac 0.05 --json $HOME/dama-build/sol-core-native/confronta-ref.json
```

The `perft_check` command runs all 114 rows without skipping any,
including the initial depth 12: **367.911.475**. The million-position comparison was
also run before the changes, using `sol-core-base/dama_core`.
The fractions limit only the additional perft tests of the random comparison;
the sets of successors are always compared for every position.

The final selftest runs **127.110 checks**, all passed. The final native build
passes the million positions against `verify`; the three-generator comparison
covers another 10.000 positions. The portable, native, LTO and PGO builds
each pass the ten million exact comparisons with the frozen sources
and the whole perft table. The coverage JSONs and the TSVs are kept next to the
measurements. The main experimental stages also passed `ctest` and ten
million exact comparisons before the performance comparison.

In the million against `verify` there are 103.109 positions with only kings, 54.253
rings, 190.832 cases that capture at least two kings and captures of up to nine pieces.
1003 shallow perfts and 11 deeper ones are also checked. The conformance tests
have no errors. In addition `ctest` and one million comparisons pass
with AddressSanitizer+UndefinedBehaviorSanitizer, and with clang 21.1.8; for clang
the whole perft table also passes. Final builds without `-Wall -Wextra` warnings.

The commands of the two additional verifications are:

```bash
cmake -S core -B ~/dama-build/sol-core-asan -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core -DCMAKE_CXX_FLAGS=-fsanitize=address,undefined -DCMAKE_CXX_FLAGS_RELEASE=-O1
cmake --build ~/dama-build/sol-core-asan -j2
ctest --test-dir ~/dama-build/sol-core-asan --output-on-failure
~/dama-build/sol-core-asan/core_diff 1000000
cmake -S core -B ~/dama-build/sol-core-clang -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=clang++ -DDAMA_NATIVE=ON -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core
cmake --build ~/dama-build/sol-core-clang -j2
ctest --test-dir ~/dama-build/sol-core-clang --output-on-failure
~/dama-build/sol-core-clang/core_diff 1000000
~/dama-build/sol-core-clang/perft_check core/PERFT.txt 18446744073709551615
```

For the portable build repeat configuration, build, ctest, `core_diff` and
`perft_check` with `-B ~/dama-build/sol-core-portable -DDAMA_NATIVE=OFF`.
To check explicitly the path without PEXT on a BMI2 CPU, use
`-B ~/dama-build/sol-core-nopext -DDAMA_NATIVE=ON -DDAMA_PEXT=OFF`.

### Measuring

```bash
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base/core_bench --new $HOME/dama-build/sol-core-native/core_bench --pairs 5 --rounds 2048 --out $HOME/dama-build/sol-core-native/native
```

`native.tsv` contains the medians and the ratios; `native.raw.tsv` all the samples.
The final measurements are pinned to logical CPU 2 with `taskset`; choose an
available number if the process affinity on the cluster is restricted. A
compiler-only barrier at each pass over the corpus prevents LTO from
moving the boolean queries out of the repetitions.
To narrow a test one can add `--only list`, `capture`, `count`,
`perft`, `mobility` or `either`. The standalone benchmark accepts `--depth 12`.
For the portable comparison also compile the baseline without `DAMA_NATIVE` and
its `core_bench` without `-march=native`; do not mix ISAs in the ratio.

### LTO and PGO

```bash
cmake -S core -B ~/dama-build/sol-core-pgo -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DDAMA_LTO=ON -DDAMA_PGO=GENERATE -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core
cmake --build ~/dama-build/sol-core-pgo -j2
ctest --test-dir ~/dama-build/sol-core-pgo --output-on-failure
~/dama-build/sol-core-pgo/core_bench --repeats 1 --rounds 256 > ~/dama-build/sol-core-pgo/training.tsv
~/dama-build/sol-core-pgo/core_bench --only list --repeats 1 --rounds 4096 > ~/dama-build/sol-core-pgo/training-list.tsv
cmake -S core -B ~/dama-build/sol-core-pgo -DDAMA_PGO=USE
cmake --build ~/dama-build/sol-core-pgo -j2
ctest --test-dir ~/dama-build/sol-core-pgo --output-on-failure
~/dama-build/sol-core-pgo/core_diff 10000000
~/dama-build/sol-core-pgo/perft_check core/PERFT.txt 18446744073709551615
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-native/core_bench --new $HOME/dama-build/sol-core-pgo/core_bench --pairs 5 --rounds 2048 --out $HOME/dama-build/sol-core-native/pgo-vs-native
```

Generation and use of the profiles must happen in the same build folder,
with the same sources and the same GCC version. `DAMA_PROFILE_DIR` allows
choosing the data folder. LTO limits the GCC linker jobs to two.
To measure LTO alone set `DAMA_LTO=ON` and `DAMA_PGO=OFF` in a separate
build. PGO is not enabled automatically: for the real solver the profile must be
collected on instances representative of its work. The local one comprises
perft, three corpora and tests; it does not prove a universal gain on every position.

The five final series were collected in sequence, without other tests or
compilations started by me during the measurements. These are the actual commands
of the delivered TSVs (in the PGO build `lto-bench` is the copy of the benchmark with
`DAMA_PGO=OFF`, before training; `core_bench` is the build with `USE`):

```bash
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base/core_bench --new $HOME/dama-build/sol-core-native/core_bench --pairs 5 --rounds 2048 --out core/measurements/native
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base-portable/core_bench --new $HOME/dama-build/sol-core-portable/core_bench --pairs 5 --rounds 2048 --out core/measurements/portable
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-native/core_bench --new $HOME/dama-build/sol-core-pgo/lto-bench --pairs 5 --rounds 2048 --out core/measurements/lto
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-pgo/lto-bench --new $HOME/dama-build/sol-core-pgo/core_bench --pairs 5 --rounds 2048 --out core/measurements/pgo
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base/core_bench --new $HOME/dama-build/sol-core-pgo/core_bench --pairs 5 --rounds 2048 --out core/measurements/pgo-vs-base
```

## Correctness and residual risks

No discrepancy in the rules emerged in the comparisons. No test was
removed or weakened. The tests of the new APIs are added to the comparison with the
independent slow generator of the selftest.

The interpretations already declared in `REGOLE.md` remain, in particular R4
with more kings and passing over the origin. This optimisation preserves that
norm and the results of the other generators; it does not settle the external comparison with
Kingsrow. The perft nodes are distinct successors and the last level is counted
in bulk: a direct comparison with capture-path counts of other
engines does not measure the same thing.

PEXT requires BMI2 in the selected binary. A `-march=native` build must be run
on compatible hardware or recompiled; the default build has no such constraint.
The capacity and the exception for too many successors remain the original ones for
captures; simple moves have the provable limit of 128, lower than 256.
