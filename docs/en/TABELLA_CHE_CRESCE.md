> English translation of docs/TABELLA_CHE_CRESCE.md as of commit c3577c1. The Italian original is the authoritative text.

# Review and the table that grows

Ledger of 15 November 2026, copy `sol/tabella`. Uncommitted changes;
no writes in the other copies, in the manager or in the trusted base.
Tests other than the build and the quick selftest go to the cluster,
only through the wrapper with label `tabella`, one job at a time.

Result: eight findings, seven direct fixes and one lab2 proposal to
integrate in the other copy. `--tabella-crescente 500000` is implemented and
off by default. Net **36762 green**, including counters, references,
continuations and sanitizers. On the three closed targets P16_0W, P16_1B, P18_4W
the redone work goes from 30–32% to zero, the indicative wall gain is
**1.43–1.65 times**, with 9–14 GiB maximum of suspended sessions and total peak
27–36 GiB. At 20 and 22 pieces the redone work stays at 47–48% and follows the abandonments
for memory: the growth of the worker alone does not solve the full front.
The manager remains usable with options alone; to really keep a
single chain even beyond the maximum budget the intervention described below is needed.

## Part 1: ledger of the review

Reference of the comparison: `984fc63..HEAD`, initial HEAD
`da56c2d5e9ded5235b18e3023d5da5cb373e1dc7`, after the review of the worker.
Starting documents: PUNTA_MOTORE, LABORATORIO_2_STIME_IMPARATE,
RISOLUTORE, LAVORATORE_PER_LAVORO and CONTINUAZIONE_DEI_LAVORI.
The checks reported as still to be run are not acquired results.

1. **High, identity of inherited archives.** `config_text` records only
   `filename()`: two different files called `a.bin`, or the same file
   replaced between two requests, have the same continuation signature.
   The parent keeps the old archive and accepts options that from scratch would
   load a different one. Job **36749**, `test_tabella_review.py`: two
   continuations wrongly accepted (different path with the same name;
   content replaced at the same path). Fixed: content digests
   frozen when the options are read, recorded in the configuration and
   rechecked at loading, before exposing the records to the search.
2. **High with hostile options, lab2 temperature.** `--lab2-tau` converts
   `uint64_t` to `int64_t` before checking `a <= 1000`: values above
   INT64_MAX become negative and pass the check. The product `s*a`
   can therefore have undefined behaviour. Minimal fix:
   validate both unsigned values before the conversion. **36749**:
   `9223372036854775808/1` and `18446744073709551615/1` accepted; now rejected.
3. **High with hostile models, lab2 fusion (outside my remit).** `fuse()` sums
   weights of duplicate terms in `int32_t`, while every weight accepts ±2^24.
   128 lines `lineare 1 p 1 16777216` exceed INT32_MAX. It is necessary to accumulate
   in at least 64 bits and impose limits on the size of the model. Reproducer
   and proposal are in `solver/lab2_proposta.patch`, without modifying the
   files of the other engineer.
4. **High, memory of the external archive not bounded.** `read_file` read
   everything before checking even the header; moreover the records and
   hints loaded ignored `--mib-archivio`. **36749**: a single record with
   limit zero is loaded. Fixed by reading only regular files,
   checking the size on the descriptor before allocation and a
   cumulative limit on records and hints. Hints are counted also when
   the search adds records. Admission is conservative: it also counts
   duplicates in input before reserving the map.
5. **Medium, external keys not validated.** An out-of-range graph index
   could reach `side`/`classify`/extraction; for draughts an arbitrary side,
   overlapping colours and kings outside the pieces were accepted. Reading now
   validates the keys and the chosen witnesses before loading and accepts the choice
   byte only as 0/1. The witness field of a `tutte` ("all") record is not used.
6. **Low, dump destination at continuation.** The dump is an output,
   excluded from the signature, but the session did not update destination and number
   of groups when it accepted the continuation. Reproducer added to the test:
   light pause with dump A, `finale` continuation with dump B and seven groups;
   B must coincide byte for byte with the dump of the job from scratch. Fixed in the
   continuation parser, without modifying the lab2 search hooks.
7. **Low, arithmetic limit of FlatMap::reserve.** The new reservation of the
   archives used `n*4 > cap*3`: with n=2^62 on a 64-bit machine,
   the product becomes zero and an empty map declares the space reserved
   without allocating anything. Fixed with a limit before the products and with
   the equivalent comparison `n > cap-cap/4`. `tab_flatmap.cpp` requires the
   immediate rejection; `tab_15_flatmap.sh` rebuilds in the scratch only the
   previous body for the negative check. Job **36791**: before
   it fails, after it passes, without build warnings.
8. **Low, portability of the sizing.** The 24-byte rule used
   `long double`, which does not have the same precision on all machines.
   With N=2^53+1 and cap 2^40 MiB, the 53-bit version loses a step of
   16 MiB. Only the arithmetic was replaced, with 128-bit integers. Job
   **36757**, `tab_dimensione.cpp` with `-mlong-double-64`, fails before
   and passes after. No size for the practical budgets of the measurements changes.

The review test also includes an archive with a false choice but
well-formed keys: it must end with `autoverifica_fallita`, without an accepted
fact. It checks sparse files that are too large, FIFOs, truncations, maximum
counts, malformed draughts keys, arbitrary choice byte and a flush of two
nodes with space left for only one record after the imported hints.

### Checks without defects found

- Light report: `light_child_data` uses only reads of TT, archive,
  lemmas, frames and successors without counters. The numbers are computed on
  local variables; statistics are written from a copy. The temporary
  freed by the pause is zeroed before each use. The closure and
  the extraction of the reporter were never part of the parent's state:
  omitting them does not remove state from the continuation. `finale` goes back to the same
  interruption path as the normal job. Net 36762 confirms the files,
  with light pauses, complete reporters and final report.
- Archives: the declared size of the body cannot overflow (divisions
  before the products); extraction marks the keys already emitted, so a
  loaded cycle does not make an infinite loop. The records used enter in full
  in the certificate and go through `write_and_check`; hints do not enter
  certificates. Jobs of other roots are admitted intentionally. A false
  hint can give `PERDE_INDIZIO` ("loses, hint"): this outcome is not a certified fact.
- Per-piece guide: ratios bounded to 10^6, threshold 0..24; 128-bit products,
  rounding up and saturation at MAXF. Quiescence reduces the pieces
  at every capture and has depth/node limits. It does not determine terminals,
  PEND or closure: it modifies only finite estimates and order/thresholds (also with ε and
  TCA). At 24 pieces the rule is defined, the model extrapolates from the data:
  finiteness and determinism are not a guarantee of out-of-sample quality.
- Model: no float in the parser or in the evaluation; no change of the
  initial C locale in the worker or in the linked libraries. Indices of the
  features checked, ranges of the tabulated terms at most
  256 per axis, number of weights exact before accessing them. The sigmoid has a
  distinct range: extremes within ±2^24, exact cardinality and accesses
  bounded to the extremes; the proposal also limits its input bytes.
  Scores bounded, constant mantissa
  table, final scale in [1, MAXF]. The duplicate sums and the
  size/complexity of reading are the exceptions reported above.
- Dump: called after the search, it detaches the instance's counters and
  restores them with RAII. It does not write TT/ARCH/PEND, it uses the twin `find_reference`
  and sorts the samples by key. The DB reads can warm caches,
  but the number of classifications of the following extraction does not depend
  on the caches, nor do the returned values. The destination and the sampling
  are output options: now updated at continuation as well.
- Identity: `lab-pezzi`, `lab-pezzi-dn` and threshold are recorded when active;
  unit ratios are normalized to off. `resoconto` is intentionally
  excluded from the signature because it changes only the materialization. Also
  `archivio-scrivi` is a destination updated at resumption. Sizes,
  table budget, age, cache and all the search's shape options are
  in the configuration. Added here model digest and temperature, to be
  reconciled with the parallel change of the lab2 engineer.

## Part 2: the table that grows

Growth is a function of the expansions, independent of the attempt's
budget. A virtual reservation keeps the memory addresses fixed;
doubling splits each bucket between itself and its twin, keeping the
number of slots. The few handles of the live activations must be reassociated with the
same key after the move. PEND and the closure graph contain
keys, not table addresses. The new option stays off by
default, preserving the references of the existing search.

Sizing now uses 128-bit integers, also for the existing rule:
it does not depend on the precision of `long double`. Edge case of the check:
N=2^53+1, cap 2^40 MiB; a machine with 53-bit `long double` loses one
16 MiB rounding. No size for the measurable budgets
of these tests changes. `tab_dimensione.cpp` allows the negative check with
`g++ -mlong-double-64`, without allocating a huge table.

### Implemented design

`--tabella-crescente N` enables doubling after N, 2N, 4N… expansions,
before the following expansion. Initial size: the 24-byte rule
on N, rounded to 16 MiB; cap from `--mib-tabella-max` (or
`--mib-tabella`). Measured configuration: N=500000, minimum about 16 MiB,
then 32, 64, 128 MiB at 500000, 1000000, 2000000 expansions. Every size
is an exact multiple of the initial buckets: the effective cap is the largest
size of the sequence that fits in the requested cap. `--voci-tabella` sets
the initial size for tiny tests. The attempt's budget does not
enter these calculations. The preflight of the declared memory considers
the maximum reachable, not only the initial size.

The memory is a private anonymous `PROT_NONE` reservation; `mprotect` enables
only the active prefix, paged on demand: the block is not
reallocated and the half that stays in place is not copied. Unused
pages are not touched by the occupancy or residency scans,
nor by promotion to huge pages. The shared pool with generations
remains for fixed tables; a growing table has new private memory
and generation zero, even if the service has a loan available.
The final size of the entry blocks is therefore not charged to the
kernel's commit limit from startup. The optional vectors of age and check
bytes instead reserve the maximum capacity through the allocator;
their pages are touched as growth proceeds, but they do not have the same
guarantee on commit. They are not active in the manager's measurements. The
advice for huge pages also stays within the
enabled prefix; disabling huge pages can advise the whole
reservation without accessing it.

For B buckets, h modulo 2B is h modulo B or that value plus B.
Every entry keeps its slot 0..3. Holes remain holes: the first empty
slot continues to determine replacement, with no reorderings based on
addresses. State, numbers, minimum depth, work and flags are copied
in full. The check bytes are updated only for the moved slots;
the number of occupied entries and the search counters do not change. Age follows
the entry and, when the time unit changes with the capacity, the elapsed
age is translated with unsigned arithmetic that is defined also at the 32-bit wrap-around.
The experimental compact and row layouts also use the same
logical division of the buckets.

MID activations register the address of their own handle variable
only when it is in the table and further doublings are possible. On doubling
the keys are kept, the entries are moved and the handles updated:
no later access uses the old slot. Local entries created with an
all-locked bucket stay local until the exit from the activation.
PEND and the closure graph use their own keys/indices and do not need migrating.
In the forced expansion of the closure, in the new mode, the temporary handle
is acquired after the check that can double. The disabled path
keeps the previous order.

Huge pages are promoted after four million expansions even
if the attempt's budget changes. The diagnostic override remains; the
promotion changes only physical memory, never the logical fields of the table.

**Equivalence.** Induction on the expansions: same initial state and same
size; at each check, an equal number of expansions implies the same
growth decision. The split keeps the entries and determines the
same slots for each key; the live handles are reassociated.
Then search, thresholds, PEND and closure execute the same instructions.
The pause reads the state and only increases the budget when it resumes.
The reporter modifies a private copy. At the exact check N the pause
precedes the doubling: both runs will do it before N+1.
The property compares outcomes, counters and certificate bytes; times,
memory, date and command line remain the only exclusions already specified
in the previous tests, with no new normalizations.

Local selftest (WSL build, priority 19, two threads): **41834
checks, zero failures**. The first command had given a nonexistent vectors
path and failed the two checks related to the file;
rerun with the correct path `egdb_raw/tests/data/vectors.tsv`.
Build without warnings. Continuation and sanitizers then passed in job 36762.
The selftest with `SOLVER_TT_CONTROL=ON` also passes locally: 41836
checks, including the two edge cases of integer sizing.

### Use with the existing manager

Change only the options of the configuration of PUNTA_MOTORE §7.3:
`--catena 0`, adding `--tabella-crescente 500000` inside
`--opzioni-lavoratore`. `--mib-tabella-max 4096`, light report,
hint losses, useful division and per-piece guide 3/2 on the two numbers remain.
No protocol change; `--espansioni-tabella` remains recorded.
The real size of the suspended session is already measured by the worker and
used by the manager. The admission estimate of the active jobs instead remains
conservative: it uses the table of the budget of the whole chain, so up to
4 GiB even for a small initial attempt.

For the manager's engineer: any refinement goes into
`Gestore.memoria_lavoro` (`manager/gestore/principale.py`). If it finds
`--tabella-crescente N`, compute the initial size with the rule on N,
round down to whole buckets, then multiply by two at the counts
N, 2N… strictly less than the attempt's budget, stopping before
exceeding the cap. For the peak of a complete report also consider
B+E: E is `--max-espansioni-estrazione`, or max(10000, B/10) by default;
growth also applies during closure/extraction. The reporter can moreover
dirty pages shared with the parent: validate the copy-on-write margin
with measurements before reducing admission. Do not replace the
actual measurement of the sessions with this estimate.

The same function feeds `GestoreContinuo.uso_memoria` and
`memoria_libera_per` (`manager/gestore/continuo.py`): the latter removes
sessions until the estimated sum of active jobs, verifications and sessions
leaves room for the new job. It is therefore not enough to look at the real PSS
or reduce only the size of a session: the reservation for the active
jobs keeps counting the cap. This refinement is not needed
to use the option and is not included in the measurements of this copy.

**Limit of the current manager beyond the maximum budget.** `--catena 0` keeps
a chain up to `budget_max`, not forever: `tabella_catena` in
`manager/gestore/continuo.py` creates chains of factor four again when
`--dividi utile` lengthens a node beyond the cap. At the attempt exactly
at the cap the manager asks for `finale` and runs a non-suspendable job.
The worker's table can grow and continue even beyond, but that parent
no longer exists. Simply increasing `budget_max` would also change
when to divide nodes: I did not do it in the measurements of the base configuration.

For a truly single chain until division this intervention
by the manager's owner is needed, distinct from the memory estimate:

- With chain zero and growing worker, keep a constant table
  identifier for the whole life of the node (for example UINT64_MAX,
  accepted by the worker and irrelevant to its growing sizing).
  Freeze the initial lemmas and archives as in the current chains.
- In `decidi_foglia`, at the cap and beyond, decide the useful division anyway
  from the complete report; do not use the branch «budget < table: go to the
  end of the chain», which with the constant value would prevent any division.
- At the cap and at every attempt beyond the cap ask for `completo`, with a
  suspendable session, so that the reporter materializes the report but the
  parent stays continuable. The intermediate steps remain light; `finale`
  closes the parent and must not be used when it can still be lengthened.
- Use the same decision in `argv_lavoro`/`resoconto_pieno`,
  `opzioni_sessione`, `prossimo_oltre` and `inutile`, so that archives, certificates
  and preservation of sessions stay consistent. Add the test
  cap→double cap with comparison from scratch and with useful division true/false.

No manager file was changed. The following measurements use the
manager as it is; any restarts beyond the cap must be distinguished from
abandonments for memory.

## Tests and measurements

**36748**: first build; the reproducer does not start because of a Python import
with `-I` (the test's path corrected). **36749**, cpu05, initial load
4.18 / 2.99 / 4.06, one core: five defects reproduced, no time used.
**36751**, cpu04, initial load 10.00 / 21.19 / 21.20, 16 cores: lab2
proposal in the scratch **passed**; before, the duplicate sum fails
(−32768 instead of +32767 in the dump) and the FIFO blocks, after both pass.
Net **red** because of a format regression of my first fix:
the manager's `punta` test in waves mode requires the `.bin` names in the
`archivio_leggi` line. Fixed by keeping the line and adding the
`archivio_impronte` line to the signature. No test modified in the manager.
Solver: 18/19, only the admitted ablation, 16/13/13 and 229/229; counters,
recommended, continuation, light report and adversarial review passed.
Manager: the other eight modes passed. ASan+UBSan: five tests out of five;
the adversarial test added outside the list did not start correctly
because of ASan shadow overlap (missing the `setarch -R` that the net
applies to the five tests); script corrected, to be repeated.
**36757**, cpu05, load 4.38 / 2.99 / 3.97, eight cores: extended
reproducers **passed after**, 13 failures before; false archive rejected
by self-verification in both versions. The sizing check
compiled with `-mlong-double-64` also passes (before it loses 16 MiB).
The job's limit was reached during the continuation: no result
attributed to that test or to the following layouts. The new real case
kept the complete check of ARCH/PEND at every exit over millions of
expansions: a potentially quadratic cost. The same matrix of maps
16..256 MiB and of pauses before/on/after the point stays with the checks active,
using short periods; the long case remains selectable with
`DAMA_CONTINUA_CRESCITA_LUNGA=1`. No normalization or assertion removed.
**36760**, cpu05, load 17.87 / 12.95 / 8.16, eight cores: 204 attempts,
130 continuations and 68 certificates compared without differences; capacity
always at the expected count, also comparing huge and small pages.
The test correctly fails two coverage assertions: the sampled
graphs have no pauses with PEND or inside the closure. Added two
targeted graphs: an AND with a conditional proof already pending while it visits
the other alternative; the same with periodic closure at every expansion.
The assertions remain mandatory. No time used from this job.
**36761**, cpu05, load 12.90 / 13.29 / 9.51, eight cores: targeted growth
**passed**: 242 attempts, 166 continuations,
69 certificates `VALIDO` ("valid"), 29 pauses with PEND, three inside the closure, 75 with
at least ten live frames. Capacity always the expected one; same files
also with different huge-page settings between session and twin.
The selftests of the compact, row and check-byte layouts also pass;
no build warnings. The reservation is already `PROT_NONE` with activation
of the prefix through `mprotect` in this job.
**36762**, cpu05, initial load 6.99 / 10.99 / 9.46, sixteen cores:
**RETE VERDE** ("net green"). Solver 18/19, only the admitted ablation (16/13/13, 229/229);
`contatori_benchmark` and `raccomandate` passed. Manager nine modes out of nine.
ASan+UBSan five tests out of five, growth included; additional adversarial
test passed under sanitizers, including the updated dump. No
build warnings, no process left. The sanitizer continuation
compares 637 attempts, 373 continuations; in the growing subset,
again 242 attempts, 29 pauses with PEND and three in closure.

### Cost of the table, job 36762

Three roots, 4,000,001 expansions each, three interleaved repetitions,
three bench processes, complete database. CPU only: no speed
conclusion from wall time. Load at the start of the individual runs
1.48–2.62; differences between repetitions reported below. It includes construction
of the table and light report; the algorithms with different capacities
can visit different positions.

Median µs CPU/expansion (range between repetitions):

| Root | Fixed 96 MiB | Fixed 4096 MiB | Growing |
|---|---:|---:|---:|
| P16_0W | 1.487 (1.484–1.492) | 1.966 (1.845–1.995) | 1.514 (1.508–1.587) |
| P16_1B | 1.440 (1.370–1.449) | 1.937 (1.834–1.943) | 1.464 (1.459–1.533) |
| P18_4W | 1.192 (1.185–1.240) | 1.959 (1.944–1.962) | 1.479 (1.479–1.546) |

Against the huge fixed table, the growing one costs 23–25% less CPU and
reaches 256 MiB resident instead of 4096. The comparison includes the startup cost
of the huge table: it does **not** measure only the 5–9% of the steady-state cost
cited in the mandate. Against the fixed 96 MiB table, it costs 2%, 2%, **24% more**:
it is not a general win on the cost per expansion. The comparison that matters
therefore remains that of the chains in the manager, reported below.

Four doublings cost in total 0.248–0.250 s CPU (medians per root),
about 4% of the job's CPU. Maximum doubling 0.163 s CPU; the one at
four million goes 128→256 MiB, but in the bench the new size serves a
single expansion: it is an unfavourable case for amortizing the doubling.
Between events, subtracting the cost of the final doubling of the interval,
the medians µs/expansion are:

| Root | 0.5–1 M (32 MiB) | 1–2 M (64 MiB) | 2–4 M (128 MiB) |
|---|---:|---:|---:|
| P16_0W | 1.382 | 1.438 | 1.488 |
| P16_1B | 1.350 | 1.385 | 1.435 |
| P18_4W | 1.345 | 1.399 | 1.462 |

These are different stretches of the search, not a replay of the same sequence;
the last one also includes the promotion to huge pages. The bench is
`tab_banco.py`, data in `banco.json`, details of the doublings in the stderr files.

### Manager: P16_0W, job 36768

cpu05, initial load of the job 0.02 / 0.91 / 3.33. One-minute loads
before the four ABBA runs: 2.74; 3.12; 3.46; 3.28, all below 28.
Same executable as the net (SHA-256 `9f2315914c4b9937452f019e3f2e2bc91126bc309b71fb8a116b77fe446b7aa1`).
No build warnings. All root certificates `VALIDO`
in a folder with the closure alone.

| Configuration | Wall s (two runs) | Jobs | Expansions done | Redone | CPU s | µs CPU/exp. | Suspended sessions max n / GiB | PSS peak GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Chain 4, fixed | 241.3 / 243.8 | 90 / 90 | 480,819,342 / same | 156 M / 32.4% | 859.3 / 862.8 | 1.787 / 1.794 | 13–18 / 11.9–16.7 | 38.5–38.7 |
| Chain 0, growing | 163.9 / 165.8 | 97 / 97 | 361,236,446 / same | 0 | 571.6 / 571.4 | 1.582 / 1.582 | 15–18 / 13.44 | 36.0–36.1 |

**1.47 times in time**, about 25% fewer expansions and 34% less
CPU. No abandonment for memory in either configuration.
The logical work and the expansions are identical in the two repetitions per
configuration; dispersion of wall about 1%, of CPU under 0.5%.
The sessions do not cost the 55.9 GiB of the single chain with the huge fixed
table of PUNTA §6.3: here 13.44 GiB, while the overall peak is even
lower than chain four. The historical comparison of memory is
indicative; the ABBA comparison in the table is on the same node and binary.

Before the measurements, the same job repeats the final reproducers: **14
failures before, zero after**, including the change of destination/sample
of the dump. The extended lab2 proposal passes four checks: duplicate sum,
FIFO, file over 4 MiB, over 4096 terms; before, all four fail.
The patch is applied only to the copy in the scratch.

### Manager: P16_1B, job 36770

cpu05, initial load 0.23 / 1.80 / 3.05; before the four ABBA
runs: 1.46; 2.66; 3.78; 4.48, all below 28. Same hashes as the net,
no build warnings, four root certificates `VALIDO`.

| Configuration | Wall s (two runs) | Jobs | Expansions done | Redone | CPU s | µs CPU/exp. | Suspended sessions max n / GiB | PSS peak GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Chain 4, fixed | 204.0 / 214.5 | 109 / 109 | 508,153,487 / same | 154.88 M / 30.5% | 894.4 / 933.3 | 1.760 / 1.837 | 13–18 / 9.48–10.95 | 31.2–31.8 |
| Chain 0, growing | 126.73 / 126.68 | 117 / 117 | 409,058,464 / same | 0 | 690.4 / 694.4 | 1.688 / 1.698 | 17–20 / 8.65–11.46 | 27.2–27.3 |

Indicative wall gain **1.65 times** on the means; expansions
reduced by 19.5%, CPU by 24.2%. Dispersion between the two runs: wall
fixed 5.0%, growing 0.04%; CPU fixed 4.3%, growing 0.6%. The expansions
and the jobs are identical in the repetitions of the same configuration.
No abandonment for memory. Suspended memory of the same order as
chain four, overall PSS peak lower by about 4 GiB.

### Manager: P18_4W, job 36771

cpu05, initial load 0.14 / 1.08 / 2.59; before the four ABBA
runs: 0.74; 4.16; 3.45; 3.57, all below 28. Hashes identical to the net,
no build warnings, four root certificates `VALIDO`.

| Configuration | Wall s (two runs) | Jobs | Expansions done | Redone | CPU s | µs CPU/exp. | Suspended sessions max n / GiB | PSS peak GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chain 4, fixed | 206.3 / 207.1 | 174 / 174 | 664,224,301 / same | 209.05 M / 31.5% | 1223.9 / 1247.3 | 1.843 / 1.878 | 26 / 12.19–12.20 | 46.9–48.0 |
| Chain 0, growing | 146.1 / 143.8 | 175 / 175 | 508,080,586 / same | 0 | 878.5 / 882.3 | 1.729 / 1.737 | 30–33 / 14.08–14.13 | 35.0 |

Indicative wall gain **1.43 times**; expansions reduced by 23.5%,
CPU by 28.7%. Dispersion of wall 0.4% fixed / 1.6% growing;
CPU 1.9% / 0.4%. Jobs and expansions again identical between repetitions.
No abandonment for memory. The growing suspended sessions cost about
2 GiB more than chain four, but the overall peak drops by
12–13 GiB. The historical comparison with the single chain with 4 GiB initial
(about 116 GiB of sessions in PUNTA §6.3) shows the difference sought;
it is not a new paired measurement of that huge configuration.

### Manager: P20_0W, job 36774 — negative result

cpu05, initial load 1.06 / 4.41 / 4.50. Load before the fixed
and growing runs: 1.37 / 4.36 / 4.49 and 21.33 / 24.09 / 19.45, both below
28; maximum sampled during the runs 25.99 and 25.86. Hashes of the net,
no warnings. A single pair, therefore **no estimate of the dispersion**.
Limit twenty minutes per run: both open, no root certificate.

| Configuration | Wall s | Jobs concluded | Expansions done | Redone | CPU s | µs CPU/exp. | Suspended sessions max n / GiB | Memory abandonments | PSS peak GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chain 4, fixed | 1217.6 | 327 | 14.523 billion | 6.644 bn / 45.8% | 25320.9 | 1.744 | 17 / 16.81 | 76 | 159.23 |
| Chain 0, growing | 1204.8 | 324 | 14.979 billion | 7.152 bn / 47.7% | 24681.4 | 1.648 | 18 / 6.36 | 145 | 154.67 |

CPU per expansion improves by 5.5%, but the redone work gets worse.
The expansions not classified as redone are 7.879 against 7.827
billion: practically the same progress according to this metric,
not a gain in solution time. The mean suspended memory is only
0.31 / 0.06 GiB: sessions are removed almost immediately, not kept
in a large reserve as in the old experiments with 22–115 GiB.

Check of the TSVs, associating each restart with the abandonment of the previous
attempt: in the growing one **all 7.152 billion redone** of the concluded
jobs follow an abandonment for memory (130 restarts). In the fixed one,
5.376 billion follow memory (59 restarts) and 1.268 billion the end
of a chain (72). Growth therefore removes its own cause, but not
the overall pressure. There is already a lengthening beyond the maximum at
512 million, still not concluded at the cut: the manager limit described
above remains real, but **does not explain the redone work observed here in the growing one**.
The conservative admission estimate and the manager's abandonment policy
remain to be addressed by its owner; I do not attribute to a change in them
a benefit that this measurement does not demonstrate.

Do not recommend this combination as a remedy for the full front at
20 pieces. The times are an imposed cut, not solution times. As
in `analizza.py`, the expansions and the CPU of the table concern the concluded
jobs: the processes still active at the cut are not invented in the total.

### Manager: P22_3B, job 36791 — the redone work remains

cpu05, initial load 2.83 / 16.06 / 20.38. Before the fixed and
growing runs: 2.57 / 15.35 / 20.08 and 22.10 / 24.56 / 24.07; sampled maxima
26.26 and 26.48. All below 28; same pair of hashes as the net, zero
warnings. A single pair, no estimate of the dispersion. Both open
at the limit of twenty-five minutes, no root certificate.

| Configuration | Wall s | Jobs concluded | Expansions done | Redone | CPU s | µs CPU/exp. | Suspended sessions max n / GiB | Memory abandonments | PSS peak GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chain 4, fixed | 1516.2 | 387 | 18.951 billion | 8.684 bn / 45.8% | 31697.4 | 1.673 | 20 / 14.88 | 95 | 143.61 |
| Chain 0, growing | 1503.4 | 391 | 20.739 billion | 9.656 bn / 46.6% | 32900.5 | 1.586 | 19 / 6.47 | 193 | 140.13 |

CPU per expansion lower by 5.1%; expansions not classified as
redone 10.267 / 11.083 billion, about 8% more with 3.8% more CPU
(about 4% per CPU unit). This small signal of progress
is not a closure, nor a reduction of the redone work: it fails the goal of
bringing it below 10%. The two runs conclude a single `PERDE_INDIZIO`
each and no new `NON_PERDE` ("does not lose") fact.

In the growing one all 9.656 billion redone follow memory (177
restarts); in the fixed one 7.168 billion follow memory (77) and 1.516
billion the end of a chain (85). Mean suspended memory 0.50 / 0.08
GiB: here too the sessions are sacrificed almost immediately. Six / seven
lengthenings beyond the maximum are already recorded, but none of the
concluded restarts of the growing one is attributable to that cap.
The worker-only remedy is not enough on the full front. The job also includes
the FlatMap arithmetic reproducer, negative before and positive after.

## Reproduction

### Discarded choices and limits

- Reservation all readable/writable from startup: the selftest passed,
  but it would have charged the whole final size to the kernel's commit.
  Replaced before the measurements by `PROT_NONE` and activation of the prefix.
- No rebuilding from an empty table and no reordering of the slots:
  they would have lost work or added a new replacement policy.
- No optional optimization of the initial database reads or
  of the closure has so far been added to the maintained code. The bench
  collected measures the table; it does not demonstrate a new benefit of a cache
  of the evaluation, already negative in the previous review.
- The lab2 proposal remains to be integrated: in the maintained worker the recommended
  model passes the tests, but a hostile model can still cause the
  overflow of the fusion or an unbounded read. Do not declare
  that risk solved before also bringing the patch to the lab2 code.

### Commands

From the root, PowerShell, always one job at a time, `SOL_FULLDB=1` and only
the label `tabella`. Do not set `SOL_HOST`: the wrapper chooses the node.

```powershell
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh tabella 8 15 24 solver/cluster_jobs/tab_03_crescita.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh tabella 16 85 64 solver/cluster_jobs/tab_04_rete_finale.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

The first includes the alternative layouts and the negative check of the
sizing; the second the original net `punta_03_rete.sh`, with the
growth tests inside `continuazione` also under ASan+UBSan, and the additional
adversarial test. No extra field is excluded from the comparisons.
`tab_02_rete.sh` checks the lab2 proposal only in a copy in the
scratch; `tab_lab2_repro.py` is the independent reproducer. The proposal
is not applied to the sources owned by the lab2 engineer.
The patch reuses `read_bounded_regular_file`, introduced by this review:
if it is ported in isolation, that bounded reader must be ported as well.

The manager measurements are in `tab_05_gestore.sh` (two pairs in ABBA
order), with `tab_12_gestore_16a.sh`, `tab_13_gestore_16b.sh` and
`tab_14_gestore_18.sh` to keep the three closed targets separate;
`tab_06_gestore_20.sh`,
`tab_07_gestore_22.sh` and `tab_08_gestore_14.sh`. They use 28 processes, manager
limit 160 GiB, maximum budget 256 B0, configuration of §7.3 and the
existing manager tools. Every run records the initial load; if it exceeds 28 it is repeated
once, keeping both folders. Wall times will remain
indicative: conclusions based on expansions, redone work, CPU per
expansion, memory and sessions, with the dispersion between repetitions.
The historical measurements are not measurements
of this review: up to 18 pieces the single chain was worth 1.3–1.46 times,
but retained 56–116 GiB in the sessions; at 20 pieces the redone work stayed at 44%.
