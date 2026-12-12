> English translation of docs/REVISIONE_LAVORATORE.md as of commit c3577c1. The Italian original is the authoritative text.

# Review of the worker

Ledger of 14 November 2026, copy `sol/lavoratore`. Changes limited to
`solver/` and to this document. Heavy tests and measurements only on the cluster,
through `scripts/cluster/sol_job.sh`, label `lavoratore2`, one job at a time.

The comparison of results follows specification 3.11: certificates and result
files identical; statistics without times and memory; configuration without
date, command line and its digest. Literal identity of **all**
files is not a property of the current format, not even between two new jobs:
times, RSS, date, output path and executable digest are variable.
The tests must not exclude other fields to hide differences.

## Part 1: correctness

Read in full LAVORATORE_PER_LAVORO,
CONTINUAZIONE_DEI_LAVORI and LABORATORIO_1_STIME_INIZIALI; consulted the specification,
the history of the core and the wrapper protocol.

### Reused table

Checked `find`, the reference twin, `insert`, occupancy scan,
lock count and hint removal. In the default format they check the
generation before using key, lock, numbers or work. `reset` rewrites
all logical fields and `stamp` assigns the current generation. The optional
auxiliary structures (age and check bytes) are new for every job.
The pool frees a loan only after `wait4`, not on receipt of the
result. Sessions do not receive shared memory from the pool.

The 31→1 wrap-around zeroes **the whole loan**, even if the job's table is
smaller. The generation update comes after the zeroing:
a child killed during the zeroing makes the next one repeat it, while
a child killed afterwards leaves a generation that the next one does not see.
No error found on this topic. The selftest uses a real
shared mapping and 96 children, tables of four and eight entries, generations
that wrap around several times, poisoned states and maximum work. It also kills a child
after partial writes: no previous entry is found or protects a
bucket from replacement. The `lavoratore` suite also exercises the real pool
of the service, with simultaneous loans, interrupted jobs and new tags.

### Continuation and protocol

1. **Medium, tag ambiguity.** A suspended session and a new job
   could have the same tag: the answers no longer identified a single
   attempt. Reproducer: suspend `sessione held`, then send
   `lavoro held`. Job **36657**, old executable: it answers `avviato held`.
   Fix: reject a tag already in use before starting or continuing.
   Test: `adversarial_protocol` in `test_continuazione.py`.
2. **High for availability, blocking send in the service.** Suspend a
   session, stop it with SIGSTOP, send it a continuation of 300,000 bytes
   and then a malformed control request. The service stayed in the
   `send/EAGAIN/poll` loop, without reading requests or reaping other children.
   Reproduced in job **36657** (no answer within the limit).
   Fix: queue the message and send it when the main loop
   receives POLLOUT, with no internal waits. Same test, with guaranteed resumption and killing
   of the stopped session in the `finally`.
3. **Medium, reporter death race.** Between `fork` and `prctl(PDEATHSIG)` the
   session could die: the reporter armed the signal after the death of the
   parent and stayed alive. Minimal fix: save the session's PID
   before the fork and check `getppid()` after `prctl`, as the
   service's child already does. Deterministic fault `orfano_relatore`: the reporter
   kills the session before arming the signal; it must not write the outcome.
4. **High outside the manager's regime, non-finite time limits.**
   `--max-secondi nan` and `inf` were accepted by `stod`: the first made
   that time comparison ineffective, the second could count as the only
   budget without imposing a time stop. Fix:
   `isfinite` in the parser; an out-of-range integer now also gives a usage
   error. Test: nan, inf, -inf and 1e999 rejected with code 2.
5. **Medium, unbounded consumption on incomplete input.** A line without LF
   could make the service's buffer grow until memory was exhausted.
   New limit: 1 MiB per line, discard up to the LF and error answer
   `fine - 2 ...`. Empty tags or tags containing spaces are also rejected.
6. **Medium, test coverage.** `run_chains` drained without comparing them the
   reference jobs still running when the last chain finished.
   The loop now stays active until all references return and
   compares every attempt actually run. No field exclusion
   added. Waits now have a limit inside `readline` too.
7. **Medium, arithmetic of extreme parameters.** The sum `a+b` of ε was
   computed in 64 bits before the 128-bit product: with a=2^64−1 and b=1,
   `g(1)` was 2 instead of MAXF+1. Depth and shuffling
   of the evaluation could also multiply before the limit at MAXF and
   overflow. 128-bit intermediates and saturation before conversion;
   selftest with extreme values and over a hundred depths. The recommended
   parameters do not reach these cases.
8. **High with hostile requests, table sizing.**
   `TT::init(UINT64_MAX)` rounded to zero and created a table of four
   entries; other sizes could overflow in the array lengths.
   Check before rounding and product, with a margin for alignment.
   The selftest requires a usage error instead of a normal return.
9. **Low, section times skewed by waiting.** `t_start` was shifted
   on continuation, but the starts of the MID and closure timers already on the stack
   stayed unchanged: `tempo_ricerca` could exceed `tempo_totale` after
   a long wait. Added an active clock with the same shift.
   Test: intentional wait of 200 ms between two steps; the sum of the
   search/closure times must not exceed the total time. No search
   counter or stopping point changes.
10. **Medium, reused attempt folder.** `continua` accepted the
    folder of the previous attempt (or one with files of another attempt).
    An old certificate could remain beside a new `IGNOTO` ("unknown").
    Reproducer: suspend a job, continue it giving the same
    `--uscita`; the protocol instead promises a new folder. Fix:
    `rifiutato ... uscita_gia_usata`, before opening the new logs. Results
    already durable are not deleted. Test: two reused folders and comparison
    of their bytes before/after the rejection.
11. **High for memory, archive limit checked too late.**
    The check happened only at the next expansion. A flush
    could insert a whole component beyond the limit and finish already
    solved, without meeting any further check. Minimal reproducer:
    cycle `r W -> a; a B -> r`, `--mib-archivio 0`: before it returned
    `NON_PERDE` ("does not lose") and archived two records. Fix: check the space
    before every PE record and before every NP component, inserted whole
    or not at all. In MID the check precedes the exit from the activation, so
    the normal interruption path truncates PEND and unlocks the table.
    The numbers of a result that cannot be archived go back to INIZ,
    instead of leaving zero or INF in an open entry. Test: NP and PE with
    null archive, empty archive and no lock/pending after the stop.
12. **Medium, other sizes that overflowed.** `--mib-tabella 2^44`
    became zero bytes in the shift; the computation of the declared memory
    could also wrap around. With `max_pendenti=2^63`, table 16 MiB,
    archive zero and declared memory 128 MiB, the preflight counted zero
    bytes for PEND and accepted. Sizes in MiB are now validated before the
    shifts, sum and products of the preflight in 128 bits. CLI tests for four
    sizes and for the product of the pending ones.
13. **Medium, PEND limit exceeded on the last conditional result.**
    As for the archive, the check only at the next expansion did not
    prevent the last return from adding a pending entry beyond the limit.
    Reproducer: the two-node cycle of item 11, `max_pendenti=0` and
    final closure disabled. Check before the conditional return,
    inside the protected path of MID: the interruption truncates the queue and
    releases the locks. Selftest and chain with comparison from scratch.
14. **Medium, the rejection of used folders still depended on the old
    path.** ASan in job 36674 observed a rejection
    `uscita_non_creabile` during a valid continuation, while the test
    deleted the folders already compared. The guard introduced in item
    10 also recomputed the canonical path of the previous folder:
    a concurrent deletion or an archiving with different permissions
    could make it fail, even though the new output was creatable. Deterministic
    reproducer: suspend, remove traversal permissions from the
    parent of the old folder, continue in an independent folder.
    Fix: keep the path resolved when the attempt is created;
    on continuation only the new folder is checked. The rejection of
    reuses and of already durable files stays active. Test in the protocol, with
    guaranteed restoration of permissions and comparison of the files with the job from scratch.

### Initial evaluation

In the recommended path material is bounded to ±160 half-men,
the class to −2..2, mobility to 256 successors, the weights to 10^6. The quiescence
does only captures: every arc removes at least one piece; in addition it has maximum
depth 16 and a cap of 256 internal capture nodes (the leaves visited can
be more than 256). It cannot cycle. The local counter is reset at every
evaluation; the order is the deterministic one of `core::generate_successors`.
The fast database is read only on positions quiet for both sides,
with pieces of both colours and respecting coverage and ablation. Unknown
values fall back on material. The raw reader and the fake table are not
used by this heuristic: it is an existing limitation, recorded here;
the classification of terminals instead keeps using the chosen reader.
No cycle error, uninitialized access or dependence on
addresses found. The possible overflows with extreme options
are those of item 7, fixed without changing the recommended parameters.

Checked the search counters, the two expansion budgets, the archive
limit, the `certifica_perde` switch, the successor and
database caches, the order of the maps and the comparison of the key fields (the
padding is not read). No random number or address decides the search;
the only generator depending on PID and clock is the explicit fault of the
tests. The closures and the PENDs stay on the parent's stack at the pause point;
the reporter uses private pages. Extraction **is not read-only**: it can
do supplementary searches, write archive and table and consume budget.
The exit from activations and the final closure also modify them: removing
the fork would require a different isolation mechanism, it is not enough to call
the writer on the parent.

Pauses happen only at the search budget checks, inside MID or
in the construction of the closure graph. Extraction does not suspend:
it consumes its budget in the reporter. The tests cross the change
of the derived budget at 100,000 expansions and also force an extraction
budget of one. Other chains cross the second search in `certo`
mode, after an uncertified hint. Real time limits remain
intrinsically machine-dependent; the deterministic regime of the
manager uses expansion budgets. The profiler's cycle-based section
stopwatches are used here only on jobs from scratch: they are not a correct
active clock for arbitrary suspensions.

The service's fork happens in the thread that runs the program; the other
thread is stopped in `pthread_join`. There are no database reading threads
active at that point. The raw reader's mutexes are released before returning
to the search; the pause point is not inside a read. This check
holds for the current Linux/glibc program; it does not authorize adding work
threads to the service without re-examining the fork.

The manager installs the service's death signal; the children close the
SIGCHLD pipe and the sockets of the other sessions. The reporter closes the control
socket. `wait4` reaps reporters and jobs; EOF removes the suspended
sessions and waits for the active jobs, according to the protocol. If the fork of the
reporter fails, the session ends like a normal job and writes the
same results: tested with the fault `fork_fallisce`. An OOM that kills
the process remains a lost job to be relaunched; there is no guarantee of
file writing after a SIGKILL.

## Part 2: speed and memory

Job **36659** (cpu05, initial load 0.38 on 8 requested CPUs)
measured the correct reference before the speed changes, with
`SOLVER_PROFILE=ON`, one million expansions and a table for four million,
complete 2–10 database. Exclusive stopwatch times, ns/expansion:

| Root | Numbers and mobility | Quiescence without DB | Quiescence DB | INIZ total |
|---|---:|---:|---:|---:|
| A00W | 120.3 | 152.3 | 15.7 | 288.3 |
| A02B | 107.9 | 144.8 | 5.8 | 258.5 |
| M00W | 127.6 | 153.1 | 222.1 | 502.8 |
| M02B | 115.6 | 138.0 | 280.8 | 534.4 |

These are measurements with invasive stopwatches, to be used for attributing cost; the
speed ratios reported below use the binaries without stopwatches. The DB accesses
of the classification alone cost respectively 34.6 / 30.2 / 47.7 / 42.9
ns/expansion: the normal read counters did not describe the part
of the heuristic, which reads without counting them.

**Discarded experiment, job 36660:** private cache with 8192 slots of the complete
result per (full position, goal). The transposition table
already keeps almost all numbers: the cache reuses only 71 / 94 / 82 /
806 values out of about two million evaluations per root (0.003–0.040%).
It does not speed up the bench, it actually adds about 1%; removed. Quiescence
subtrees were never memorized: the 256-node cap is shared by a
complete evaluation and would prevent independent reuse of subtrees.

**Change kept, job 36661:** mobility with captures built the list of
successors only to count them, then quiescence rebuilt it immediately. Now an
entry point of the instance returns mobility and value together and shares
that list. No persistent cache, no extra memory at the pause.
Quiet positions go to the database read only after
checking coverage and ablation; the captures of the side
already known to have no captures are not rechecked. Same order of children, same cap and same
quiescence counter. The selftest compares the single path and the
shared one with the old quiescence on 2000 positions and the two goals.

**Releasable temporary memory:** `comp_scratch_` keeps the capacity
of the last flushed component, but is emptied before every use and has
no active references at the two budget check points. Before the fork
of the reporter this capacity is freed if it is at least 1 MiB. Archive, PEND,
locked entries and active frames stay intact. The test builds a
component of 32,768 nodes, stops before exploring the other child and
requires that the temporary be freed; every attempt keeps
coinciding with the one from scratch, including the children's certificates. No
removal of TT entries.

Job **36672** measures the limit of `free` alone: capacity drops by
1,179,648 bytes, but `Private_Dirty` only goes from 55,860 to 55,812 KiB and the
maximum PSS stays 57,684 KiB. The allocator retains almost all pages.
The final version on Linux empties the vector, then uses `MADV_DONTNEED`
exclusively on the pages **entirely contained** in its capacity,
before returning the memory to the allocator. The bytes no longer contain
live objects; the type is checked to be trivially destructible. The first
and last partial pages are excluded: no allocator header or
neighbouring object is touched. The capacity and its contents have no
readers at the pause point and every later use rebuilds them from zero.
No discard advice on ARCH, PEND, TT, graph or active frames.

**Measurement of the physical release, job 36674:** on the same component and with
the same three attempts/five valid certificates, maximum anonymous PSS
**57,690 → 56,542 KiB (−1,148 KiB)**, private dirty
**55,852 → 54,672 KiB (−1,180 KiB)**. The capacity removed is still
1,179,648 bytes; the 287 whole pages recovered explain the PSS drop.
This is a saving measured on the constructed case, not on the total of the
l2 mini-pilot, measured before this change.

**Inactive stack:** the 1 GiB thread also keeps the pages touched by
MID calls that have already returned. They are not all live frames. The candidate of
job 36681 records the real limits of the pthread stack in the service, before
the fork; it does not use an estimate from RLIMIT_STACK and skips the main thread
used as fallback. On GNU/Linux x86-64 it reads RSP, keeps another 64 KiB below it
and advises discarding only the lower pages, when the previous maximum
depth exceeds the current path by more than 512 levels. By ABI
the frames and saved registers still live are above RSP; the red zone
is included in the margin. The direct syscall does not introduce a library
call below the sampled point. Neither the stack pointer nor any
protection is changed; future calls build new frames in the same space.
Other architectures skip the optimization. The comparison can be made
with `DAMA_SOLVER_LIBERA_STACK=0`, without changing binary.

**Result 36681:** on the original deep case, maximum anonymous PSS
**56,542 → 28,956 KiB (−48.8%)**, private dirty
**54,744 → 27,092 KiB (−50.5%)**, same binary and same files; five
valid certificates per side. The case with 4,096 live frames also passes
ASan+UBSan and resumes until the solution. The frames already returned were
therefore an important part of the retained memory, without it having been
necessary to touch a frame still active.

The additional test first explores a cycle of 32,768 nodes, then another of
8,192: pause at 16,384 levels, new pause after the return from the first cycle
with more than 4,096 frames still active in the second, finally continuation
until the solution. It compares all files with the jobs from scratch and also checks
the children's certificates. The optional diagnostic field 23 indicates
the advised virtual range, not the amount of RAM recovered.

A second case forces the stall at 32,768 expansions, then suspends inside
the closure with its partial graph still live. The continuation must
keep it while the old pages of the MID stack, already
returned, are freed. In job 36686 the two cases give seven attempts equal to those from scratch,
five continuations and seven valid certificates.

**Discarded experiment 36686:** after the deep return, also calling
`malloc_trim(0)` recovers another 488 KiB PSS (28,958 → 28,470) and 436 KiB
private. Small gain compared to the stack, with a global scan
of the allocator's areas: call removed from the worker. The tests
do not authorize regarding all residual memory as free heap.

First A/B, job **36661**, 60 interleaved jobs, 8 CPUs, 5 repetitions:
median of the sums over six roots, about five million expansions,
CPU **11.7 → 11.6 s**, search **7.3 → 7.1 s**. Small gain (about
2%, confirmed by the following bench), not a cure
for the cost of large tables.

Confirmation on the merge with the new limit guards, job **36671**,
node cpu05 initially at
load 0.02, 16 CPUs, another 60 interleaved runs: median CPU of the sums
over six roots **12.020 → 11.824 s (−1.6%)**, search time
**7.380 → 7.198 s (−2.5%)**. The reference is the one before the
merge; the candidate also includes the latest limit guards. No
`-Wall -Wextra` warning. These are confirmations of the small gain, not of the 5–20%
on the complete job that is seen only in its INIZ subsection.

Repetition of the profile in job 36663, sum of the three sections INIZ,
quiescence and quiescence database, ns/expansion:

| Root | Before | After | Reduction of the cost of the initial numbers |
|---|---:|---:|---:|
| A00W | 294.1 | 236.7 | 19.5% |
| A02B | 265.0 | 212.7 | 19.7% |
| M00W | 501.8 | 450.5 | 10.2% |
| M02B | 533.4 | 491.0 | 7.9% |
| V04W | 752.9 | 713.7 | 5.2% |
| V16B | 532.8 | 492.3 | 7.6% |

The DB part stays practically the same (from about 6 to 510 ns/expansion
depending on the root). The merge moves part of mobility from the
INIZ section to quiescence: comparing only INIZ would exaggerate the gain. The overall
share is about 0.21–0.71 µs/expansion after the change, on a job
of about 2 µs/expansion; the largest distinct cost is often still the final
closure. The quiescence DB accesses stay without additional cache.

The expected results of the 14 positions are frozen by the old executable
in `solver/tests/raccomandate_attese.json` (job 36659); they include 39
certificates of roots and children checked by the verifier.

### Separation of costs, job 36663

Node cpu05, initial load 0.07 on 16 CPUs. Six roots, three repetitions,
order interleaved with a fixed seed, 2–10 database, service opened once
per binary and configuration, pool excluded to isolate the comparisons. There are
**948 attempts**; every continued attempt coincides with its twin from scratch.
The measurements precede the freeing of the components' temporary.

Total CPU of the jobs that consume the budget, median in µs/expansion
(15 samples at one million, 12 at four million; cases solved earlier
are excluded from this division):

| Job | TT approx. | Before | After |
|---|---:|---:|---:|
| one million, N=one million, automatic pages | 24 MiB | 2.269 | 2.175 |
| one million, N=four million, automatic pages | 96 MiB | 2.241 | 2.262 |
| one million, N=sixteen million, automatic pages | 368 MiB | 2.354 | 2.372 |
| four million from scratch, N=four million | 96 MiB | 2.270 | 2.199 |
| one million, N=one million, 4 KiB pages | 24 MiB | 2.266 | 2.228 |
| one million, N=sixteen million, 4 KiB pages | 368 MiB | 2.344 | 2.361 |

The aggregate medians are not perfect pairs: the advantage of the shared
list is small compared to the dispersion. The cost of the oversized
table is visible: after, **+9.1%** between 24 and 368 MiB with automatic
pages, **+6.0%** with 4 KiB pages. I do not attribute every difference
to the TLB: changing capacity also changes the explored graph.

The TT replay removes this last ambiguity: two million new keys,
buckets already full and the same trace, three repetitions. Medians:

| TT | Pages | Without fork, ns/operation | Fork without writes, ns/operation | Parent faults after fork | Fork, ms |
|---|---|---:|---:|---:|---:|
| 32 MiB | 4 KiB | 55.5 | 58.7 | 8,192 | 1.69 |
| 96 MiB | 4 KiB | 106.1 | 113.0 | 24,577 | 2.44 |
| 368 MiB | 4 KiB | 128.7 | 158.4 | 94,209 | 7.95 |
| 32 MiB | huge | 42.2 | 44.0 | 17 | 0.81 |
| 96 MiB | huge | 79.9 | 80.1 | 48 | 0.88 |
| 368 MiB | huge | 95.7 | 94.6 | 184 | 1.02 |

The child has already ended when the parent's trace restarts: even without
copies of the data the write faults remain to remove the protection
installed by the fork. On 368 MiB of small pages they cost about 23%; with huge
pages the additional cost does not emerge from the noise. If the child writes one
thousandth of the scattered entries, its CPU cost grows from 13.0 to 40.5 ms
with small pages and from 2.0 to 40.8 ms with huge pages: the copy-on-write
of the reporter remains a distinct cost. The `MADV_HUGEPAGE` advice alone
does not guarantee that every real mapping is already promoted; the equivalence
tests cross the promotion threshold at 65,536 expansions.

For the real sessions, sum of the parent's CPU read from `/proc` and of the
CPU of each reporter measured with `wait4` (12 chains per row):

| Steps up to four million, automatic pages | Before µs/exp | After µs/exp | After / from scratch | Reporters' CPU share |
|---|---:|---:|---:|---:|
| one, two, four million | 3.147 | 3.067 | 1.419 | 52.6% |
| 0.1; 0.2; 0.4; 0.6; 0.8; one; two; four million | 3.784 | 3.675 | 1.704 | 57.9% |

These are costs **including all intermediate reports**, not just the
speed of the core: in the job from scratch one pays a single exit from the
search, final closure and extraction. The dense chains bring the total
overhead well beyond the initial 15–30%. Median faults summed parent/reporters,
after: 138,839/629,419 for three steps, 284,656/878,001 for eight. Disabling
huge pages the costs become 3.099 and 3.688 µs/exp: the complete bench
is also dominated by extraction, closure and other memories. I do not extrapolate
the strong advantage of the replay to the whole search.

Fork only on request for the files would be a new protocol
operation and would require the manager to distinguish suspension from
materialization of the attempt. No path was added that
returns `sospeso` without the files that the manager checks today. A TT
that doubles at fixed expansions requires deterministic migration of
buckets, locks and live references: `resize` alone would change the search.
This review keeps N fixed per chain. With the options that already exist,
choosing N close to the maximum of the short stretch requested avoids paying
a huge final table on the first steps; new chains however lose the
previous work and must be chosen according to the cost of relaunches.

### Memory and mini-pilot

In the 153 pauses per version at N=four million and automatic pages,
logical TT 96 MiB, archive plus index median 2.0 MiB and maximum 16.2 MiB.
Anonymous PSS median/maximum: before 299.8/557.1 MiB, after 288.7/556.0 MiB;
median fork of the reporter 8.09/9.02 ms. The PSS difference does not prove
a saving in the evaluation: the value includes a share of the shared DB
index, which changes with the number of processes alive at sampling.
The optional diagnostic now also reports `Private_Dirty` to separate it
from shared anonymous pages. The standard fields stay identical.

The two chains at N=one hundred million of job 36672 reach a maximum of
2.72 GiB anonymous PSS and 2.46 GiB private dirty per parent. The logical TT
alone is 2.25 GiB: in these cases it is the table that dictates the order of
magnitude of memory, not the components' temporary.

Suspended memory keeps touched TT pages, archive and its index,
PEND and related indices, MID frames with children and states, path maps,
closure graph if the pause happens there, private caches of the DB reader,
besides the shared DB index. The virtual size of the TT is not enough
to predict it. TT, PEND, ARCH or frames cannot be discarded without
rebuilding the same search sequence; a `madvise(DONTNEED)` on their
data would break the continuation. Among the containers' capacities, the
components' temporary is freed; the pages of the
MID calls already finished are also recovered. The live frames and their data stay intact.
It is not a general solution to the 133 GiB observed on the hard target.

Mini-pilot with H=4, 16 workers, manager memory limit 80 GiB;
before/after with the same manager binary:

| Target | Wall before/after s | Workers' CPU before/after s | Expansions done before/after | Max sessions before/after GiB | Max PSS before/after GiB |
|---|---:|---:|---:|---:|---:|
| l1 | 12.9 / 12.8 | 55.1 / 53.6 | 19,308,724 / 19,308,724 | 0.7 / 0.7 | 6.2 / 6.1 |
| l3 | 5.3 / 5.5 | 13.7 / 14.3 | 7,390,379 / 7,857,957 | 0 / 0 | 2.8 / 2.8 |
| x1 | 14.2 / 14.3 | 86.7 / 86.2 | 31,863,290 / 31,863,290 | 1.4 / 1.4 | 7.3 / 6.3 |
| x2 | 8.2 / 8.4 | 58.4 / 57.8 | 25,772,748 / 25,772,748 | 1.4 / 1.4 | 5.1 / 4.6 |
| l2, stop at 900 s | 903.1 / 903.0 | 13,329.1 / 13,392.4 | 5,190,813,679 / 5,251,109,824 | 54.4 / 54.3 | 78.5 / 75.9 |

l1/l3/x1/x2 are solved NON_PERDE; l2 stays IGNOTO in both trials.
On l2, +1.16% expansions done and +0.47% CPU: the gain is modest and a
single pair does not allow a promise of speed. The manager still redoes
1.178/1.198 billion expansions: the removal of sessions for the memory
limit remains relevant. Up to 184/186 sessions are retained.
The six small targets, in ABBA order, give the same jobs and the same
expansions in the four trials, but about 2.5–3.5 s of wall are dominated
by startup and protocol: they do not demonstrate a speed-up. l3 changes the number
of jobs because of the different completion order; it is not a comparison of
identical traces of the parallel manager.

In the same l2 the overall private peak is 72.2/69.8 GiB; summing
the RSS would give 289.0/290.9 GiB, counting shared pages several times.
Maximum load of the node 16.96/17.11, close to the 16 workers. The measurement
with the manager limit at 80 GiB does not reproduce the sessions up to 133 GiB:
it documents the behaviour before that pressure, including
abandonments for memory. I do not deduce an upper bound from these samples.

No manager change is needed to use the fixes or the freeing
of the temporary. For a future separate accounting of private memory,
the manager should enable `DAMA_SOLVER_DIAGNOSI_SESSIONE=1` and read
the optional field at index 22 (KiB), when present, counting
the shared index once; not simply replace PSS with
`Private_Dirty`, which alone does not represent all the memory needed.

### Verification and measurements on the final candidate, job 36687

cpu05, initial load 0.08 on 16 CPUs, 2–10 database. The whole script
ends normally. Solver **15/16**: the only exception is `ablazione_A`,
with 16/20, 13/20, 13/20 and 229/229, as admitted. Passing:
`contatori_benchmark`, `lavoratore`, `continuazione` and the 14 recommended
references. Manager **7/7 modes**, without the killing flake.
ASan+UBSan **4/4**, no reports and builds without warnings.
The extended continuation compares **898 attempts, 398 continuations and
341 valid certificates**: 39 pauses in closure, 43 with PEND, 16 in the
second search certo; it keeps both 4,096 live frames and the
closure graph. The separate test at one hundred million compares another **16 attempts
and 14 continuations**; maximum anonymous PSS 2,850,118 KiB and private dirty
2,580,524 KiB. Both chains remain open at the limit.

The bench uses **the same executable** with `DAMA_SOLVER_LIBERA_STACK=0/1`;
SHA-256 `fd359719a66fff8710ff5b6e09205216d734c0dd186c69ac53f29854389b6988`.
948 attempts, all compared with the twin from scratch and also through the
digest of the set of files between the two environments, with only the
normalizations declared at the beginning. No difference found.
Median CPU in µs/expansion:

| Case | Stack excluded | Stack included |
|---|---:|---:|
| four million from scratch, automatic pages | 2.197 | 2.181 |
| three steps up to four million, automatic pages | 3.063 | 3.072 |
| eight steps up to four million, automatic pages | 3.590 | 3.612 |
| four million from scratch, 4 KiB pages | 2.130 | 2.175 |
| three steps, 4 KiB pages | 3.071 | 3.100 |
| eight steps, 4 KiB pages | 3.615 | 3.646 |

With stack included the cost ratios of the chains with respect to the single
job are 1.411 and 1.677 with automatic pages; the reporters consume
52.8% and 58.0% of the CPU. The freeing therefore does not remove the cost
of the reports. Between TT for one and sixteen million, at a budget of one million,
it goes from 2.188 to 2.309 µs/expansion (+5.5%). The reason remains for
not choosing N much larger than the stretch actually requested.

**Limit of the bench:** in the 306 suspended stops per environment the counter
of advised stack ranges is zero. These cases do not have the
returned depth needed to trigger the release. The CPU differences
between environments, of the order of 1–2%, are therefore dispersion, not a gain
or a demonstrated cost of the stack. Private memory at the pauses with
automatic pages is 114.3 MiB median in both and 202.3/202.1 MiB at
the maximum. The median PSS 299.6/288.4 MiB does not demonstrate recovered memory:
it contains different shares of the shared index. The median fork is 9.10/9.18 ms.
The physical benefit remains demonstrated by the deep case of job 36681.

Final l2 mini-pilot, H=4, 16 workers and limit 80 GiB:

| Measurement | Stack excluded | Stack included |
|---|---:|---:|
| Wall, s | 903.075 | 903.177 |
| Workers' CPU, s | 13,329.694 | 13,333.703 |
| Expansions done | 5,233,233,833 | 5,261,666,522 |
| Expansions redone | 1,197,966,742 | 1,203,966,742 |
| Suspended sessions, maximum n / GiB | 185 / 54.37 | 185 / 54.44 |
| Abandonments for memory | 130 | 130 |
| Overall PSS peak, GiB | 79.06 | 76.42 |
| Overall private peak, GiB | 72.29 | 70.89 |

Both stay IGNOTO. Expansions +0.54%, CPU +0.03%; the maximum memory
of the sessions does not drop. The different completion order and a single
pair do not allow attributing the lower overall peaks to the
release. Maximum loads 17.14/17.51, close to the 16 workers; loads
at the start of the two measurements 6.68/15.19. No measurement comes from a node
with initial load much higher than the requested CPUs. Neither a relevant
benefit on the real target nor a solution to the 133 GiB is demonstrated.

## Reproduction and checks

The scripts of this review have prefix `solver/cluster_jobs/lav2_`.
No change to the wrapper, the manager or the libraries outside the solver.

| Job | What | Outcome |
|---|---|---|
| 36657 | original reference, protocol reproducers | duplicate tag and blocked service reproduced |
| 36658 | first protocol fixes, full suites | 14/15 solver; only the admitted ablation (16/13/13 and 229/229); manager 7/7 modes OK |
| 36658 | ASan+UBSan attempt | the generator `solver_rules_hash` does not start: ASan shadow overlapping a system map; no sanitizer test run in this job |
| 36659 | old arithmetic with new tests | 33 failed checks, including TT, ε and evaluation |
| 36659 | old timers with steps and intentional wait | the limits on active times fail |
| 36659 | corrected code, selftest | 17,363 checks, zero failures |
| 36659 | extended continuation, 2–10 candidates included | 867 attempts and 373 continuations equal; 329 valid certificates; 34 pauses in closure, 43 with PEND; 6 continuations after a solution by the reporter |
| 36659 | reference with recommended options | 14/14 jobs equal, 39 valid certificates |
| 36660 | value cache, then discarded | references and continuation OK; no gain, hits almost zero |
| 36661 | mobility and quiescence with shared list | selftest 33,363/33,363; 14 references and continuation OK; A/B of five repetitions |
| 36663 | session bench, replay, mini-pilot, net | 948 equal attempts; solver 15/16 with only the admitted ablation; manager 7/7 modes OK |
| 36663 | ASan+UBSan non-PIE | selftest, references and lavoratore passed; job limit reached during continuation, completed in 36671 |
| 36671 | limits and folders against the old code | two folder reuses accepted; 41 checks of the old selftest fail, including archive and PEND |
| 36671 | final code, solver suite | 15/16; only exception `ablazione_A`, same 16/20, 13/20, 13/20 and 229/229; counters, lavoratore, continuation and 14 references OK |
| 36671 | manager, seven modes | 7/7 OK, no repetition for the killing flake |
| 36671 | ASan+UBSan non-PIE | selftest, recommended, lavoratore and continuation 4/4 OK; no sanitizer report |
| 36671 | normal and sanitizer continuation | 891 attempts compared, 393 continuations, 334 valid certificates; 38 pauses in closure, 43 with PEND, 16 in the second search certo; 6 continuations after a solution by the reporter |
| 36671 | chains at one hundred million | started after all the previous checks; allocation expired during this extension, repeated separately |
| 36672 | reporter guard isolated | removing only the guard, with the injector present, the reporter survives and writes the outcome; with the guard the test passes |
| 36672 | component memory, only freeing of the capacity | same three attempts and five valid certificates; 1,179,648 bytes returned to the allocator but only 48 KiB private less |
| 36672 | two chains N=100 million, 2–10 database | 16 attempts and 14 continuations identical; both stay open and are abandoned; maximum anonymous PSS 2,850,302 KiB, private dirty 2,580,520 KiB |
| 36674 | release of the temporary's pages | PSS −1,148 KiB on the isolated case, five valid certificates; solver 15/16 with only the admitted ablation; manager 7/7 |
| 36674 | ASan+UBSan and separate UBSan | ASan: selftest, references and lavoratore OK, continuation with a wrong rejection (item 14); no memory report. UBSan: 4/4 OK. One-hundred-million extension interrupted by the job limit |
| 36676 | folder path kept | before: deterministic rejection; after: solver 15/16 with only the admitted ablation, manager 7/7, ASan+UBSan 4/4, large chains 16/16 and 14 equal continuations |
| 36681 | inactive stack, comparison and net | PSS of the deep case −48.8%; solver 15/16 with only the admitted ablation, manager 7/7, ASan+UBSan 4/4; 894 attempts, 395 continuations and 338 certificates; large chains 16/16 |
| 36686 | free arenas and deep closure | heap trim discarded; bytes and seven certificates OK in the cases with frames/closure still live |
| 36687 | net and measurements on the final candidate | completed: solver 15/16 with only the admitted ablation; manager 7/7; ASan+UBSan 4/4; 898 attempts/398 continuations/341 certificates; large chains 16/16; bench 948 attempts and equal digests between environments; two l2 completed |

Final local check allowed: build `nice -n 19`, `-j1`,
`~/dama-build/sol-lavoratore-review`, selftest with raw vectors:
**33,376 checks, zero failures**, no compiler warnings.

The initial reference is `f42ba507a4f7ad1be29f765a929351ff7a930d17`,
with Release build g++ 13.3 without PGO, same version of `core`,
`egdb`, `egdb_raw` and `verify` for all the comparisons of this review.
The small binaries stay only in `$BUILD/bin` of the label `lavoratore2`;
builds and temporaries are in `$SCRATCH` and are deleted by the wrapper.

To restart from the original reference, prepare in the authorized copy:

```powershell
git archive --format=tar -o solver/cluster_jobs/lav2_base.tar f42ba507a4f7ad1be29f765a929351ff7a930d17 solver core egdb egdb_raw verify docs/REGOLE.md
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh lavoratore2 8 10 16 solver/cluster_jobs/lav2_01_base.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

The jobs `lav2_02_correttezza.sh` and `lav2_03_profilo.sh` record the intermediate
stages of the review. On an empty BUILD space they must be run after
01, with `SOL_FULLDB=1`: 02 also produces `lav2-egdb_tool`, 03 rebuilds
`lav2-pre-speed` and `lav2-profile-prima`. The frozen JSON reference must
always be generated from the original binary, as 03 does. `lav2_04_vaglio.sh`
records the experiment of the
cache, whose code is not kept; `lav2_04_fusione.sh` compares the shared
list. To repeat the final measurements and the verification net:

```powershell
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh lavoratore2 16 110 96 solver/cluster_jobs/lav2_06_finale.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

The final job uses the reference preceding the speed work
`$BUILD/bin/lav2-pre-speed` and the verifier/tool produced by the first jobs.
`banco_sessioni.py` interleaves the cases (fixed seed), reads CPU and faults of the parent
from `/proc` and compares every continued attempt with a twin from scratch.
`solver_tt_replay MiB operazioni pagine_grandi relatore` instead uses buckets
always full, keys always new and the same sequence of failed lookups and
replacements at every size: it isolates the memory effects from the different
graph that two tables of different capacity can explore. `relatore=-1`
avoids the fork, 0 forks without writing the table, 1 writes one thousandth
of the entries at scattered points. No `perf`.

`lav2_07_ultimi_casi.sh` repeats the net on the latest fixes and adds
the reproducers against the old binaries and the chains at one hundred million.
`solver/tests/riassunto_lav2.py <cartella/misure>` reads only JSON, CSV and
logs already collected: it generates the tables of this document without rerunning
searches. The ASan build uses `-fno-pie -no-pie` to avoid the
initial shadow overlap observed in job 36658; no
check of the solver is disabled. The sanitizer times are not speed
measurements. `ASAN_OPTIONS=detect_leaks=0`: these tests check memory
accesses and undefined behaviour, they are not a LeakSanitizer check.

`lav2_08_completamento.sh` also isolates the reporter race by compiling
the current code without only the `getppid` guard, compares the large
component with/without freeing of the temporary and completes the two chains with
N=100,000,000 (table about 2.3 GiB). Skipping the sanitizers in job 36672
was explicit and valid because 36671 had completed them on the same C++
code. The current script goes back to `LAV2_SAN_COMPLETATO=0` to also include
the later change on cold pages. Job 36672 used the wrapper,
4 CPUs, 25 minutes, 32 GiB, complete database,
same folders as the previous call. The sources of the negative checks
and all their binaries stay in the scratch and are deleted.

`lav2_09_pagine_fredde.sh`, 16 CPUs, 45 minutes, 64 GiB and `SOL_FULLDB=1`,
repeats the whole net and the chains at one hundred million after the release of the
pages. It also measures the same component with only the freeing of the
capacity and with the physical release of the pages. In job 36674 the reference
was the binary of 36671; to repeat in the future the script rebuilds it
from the current sources removing only the `madvise` call, in the scratch.

`lav2_10_cartella_ritirata.sh`, same wrapper with 16 CPUs, 45 minutes and
64 GiB, in job 36676 reproduces item 14 against the previous binary,
then runs the complete net, the temporary case and the large chains on the
candidate. For future repetitions it rebuilds in the scratch the negative
check, changing only the comparison that rereads the old path.

`lav2_11_stack_inattivo.sh`, 16 CPUs, 50 minutes, 64 GiB and complete database,
immediately tests the resumption with live frames, compares the memory case with
the same binary and stack release excluded/included, then runs the complete
net and large chains. All scripts use only the authorized wrapper.

`lav2_13_heap_libero.sh`, 4 CPUs, 8 minutes, 8 GiB, rebuilds only in the
scratch the discarded experiment with `malloc_trim`. The worker's code
does not contain that call. `lav2_14_verifica_e_misure_finali.sh` runs
the complete net, the large chains and the final bench
`lav2_12_misure_stack.sh` (16 CPUs, 85 minutes, 96 GiB, complete database).
The bench compares the same binary with stack excluded/included, also checks
the digest of all the results between the two environments, then repeats l2
with H=4 and limit 80 GiB. It does not run measurements if the net has unexpected errors.

Operational note on launch 36687: the first script redirected HOME only
in the sub-scripts of the net and of the measurements. The one-hundred-million
extension alone, run between the two, therefore uses the node's original HOME, under
`~/dama-build/solver/test_tmp`, with unique `Workdir` names and deletion
at the end of the test. It does not copy databases. The saved script corrects
the omission by setting HOME in the scratch at the outer level too.
The test ended normally in job 36687, so its `Workdir`
removed the unique temporary folders.
