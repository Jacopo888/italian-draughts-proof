> English translation of docs/LAVORO_SPRECATO.md as of commit c3577c1. The Italian original is the authoritative text.

# Wasted work: second pass on the manager

16–17 November 2026. Worktree `dama-sol-gestore2`, branch `sol/gestore2`.
Revision: `964ac70..513ffa1c889d75276b104cefc30bc4d79c4bda47`.
Uncommitted changes. Wrapper unchanged, label `gestore5`.
Submissions always on the node of `_cluster/NODO.txt`. Last acquired: 36965 on cpu04.
**36966 acquired**: cpu04, load 0.88, main net, review, book,
22 units, accounting, mode 11 F and two worker ASan reproducers green.
PBS ends the job at 120 minutes during the additional ASan book: SIGTERM,
no sanitizer error observed, incomplete coverage. It is not an
overall green. Results and wrapper output acquired; no active job.
Only the bench was reordered: additional checks in parallel with each other
before the original net, without removing cases. No operational code changes.
**36979 acquired**, cpu04 from NODO.txt, 28/120/190. Initial load **758.25**.
All **216 ASan book jobs green**, mode F green, 22 units and accounting
green. The following original net is interrupted by PBS at 120 minutes under
that load. No overall green attested. No gestore5 job active.
The file NODO.txt is still cpu04 (written on the 16th at 19:41). Asked the
coordinator to update it when a node with the complete DB is free. **Do not
submit another job on cpu04 with that known load.** The next job is
the same net 04, 28/120/190, on the updated node, not a new benchmark.
Wrapper output in `_cluster/gestore5_final2_wrapper.log`.
Delivery status: **waiting for the node from the coordinator, activity not concluded**.
No local test process or wrapper left running. The diff is clean
of whitespace errors; no file of the forbidden areas modified.

## Acquired status

Fixed the reproduced flaws in memory, book and configuration. No
erroneous loss of the session found in the two reported single-chain cases.
Removed the general filter that hid the test's coverage errors.

Reference 36896 closes the five targets. All certificates are
VALIDO ("valid") in the closure alone. The physical accounting is complete: no remainder.
The work on run-aheads and on the alternatives of X dominates. The prefixes on the
proof are all reused. Only P14 divides an already-worked node.

First F, 36903: fewer expansions on P18_4W, but two missed closures on P14.
Found and fixed an error in the experiment. **36908 acquired**: P14 closes
in all four runs, with the same jobs and certificate. The load stops
the job before the other targets. F stays off and not yet recommended.
**36928 on cpu02: RETE VERDE ("net green"), REVISIONE VERDE ("review green"), book green**, thresholds unchanged,
21 units and mode 11 F green. SPRECO ROSSO ("waste red") only because of the timeout of the further
book suite under ASan (one hour). L20 did not start: the initial check prevents it.
**36952 complete**, six closures for each variant, complete accounting.
**36955 complete**, P20/P22 meter green, no new closure and no
gain distinct from the dispersion. **36965 complete**, window 28 negative
on L20: it moves work between categories without reducing it. No operational code
added for this test. What remains is the final net 04, 28/120/190, on the
kept code, with a complete and partitioned additional ASan check.

**FEN of L20_4_B received at resumption.** List in
`manager/bench/_privati/l20.txt`, excluded from git and copied by the wrapper with
`manager`. No copy of the book. Accounting acquired in 36952.

## Part 1: findings and minimal fixes

The following names are methods of `manager/tests/test_spreco_review.py`.
The negative archives keep the initial code of the pass: manager only
in `gestore5_base.tar`, solver only in `gestore5_worker_base.tar`.
The final net compares each reproducer with its initial code.

| Severity | Reproduced defect | Test | Fix |
|---|---|---|---|
| Medium | Growing table with implicit cap: the 1 GiB copy of the reporter omitted | `test_growing_default_cap_counts_reporter_copy` | Apply the growing branch also with the default cap of 1024 MiB |
| Medium | Future reservation of 6.2 GiB hides current attempt of 10.2 GiB | `test_reservation_cannot_hide_current_reporter` | Maximum of reservation and current cost |
| Medium | Book read without limit; FEN and digits rejected by the worker accepted | `test_manager_bounds_hint_file_before_read`, `test_manager_rejects_worker_invalid_hints` | Regular file, limit 256 MiB before allocating, canonical FEN, score ±100000, pieces 0–32 |
| Medium | CONFIG accepts zero step and parameters outside the limits of `crea` | `test_config_rejects_invalid_book_parameters` | Same ranges as `crea`, hexadecimal SHA |
| Medium | Manager cache ignores the book changed after the first read | `test_book_change_after_cached_guide_is_rejected` | Signature with device, inode and ctime; recheck before launch |
| Medium | `crea` can copy content different from the validated one; concurrent read can memorize a later signature | `test_create_checks_the_copied_book_content`, `test_book_change_during_read_is_rejected` | Recheck of the copy's digest; signature before and after the read |
| Low | The new recheck of the copy lets `ErroreLibro` or `UnicodeDecodeError` escape if the copy becomes malformed | `test_create_rejects_malformed_copied_book` | Same usage error as the initial read, before writing CONFIG |
| Medium | `esporta` omits `libro.txt`, needed for resumption | `test_export_preserves_the_book_needed_to_resume` | Added to the static files copied; also tests bytes and SHA |
| Low | Single chain accepts growth threshold −1 or 2^64 | `test_single_chain_requires_a_valid_growth_threshold` | Range [1, UINT64_MAX] |
| Medium | Continued worker uses cached book changed while keeping size and mtime | `test_server_book_cache_checks_ctime` | Signature with ctime, device and inode |
| Low | Worker accepts `fine junk` and illegal piece metadata | `test_worker_rejects_malformed_metadata` | Rejection in the parser |
| Low, measurement | The new F cancels run-aheads without `fine`; the analysis lets them occupy ghost slots | `test_benchmark_releases_slots_of_cancelled_run_ahead` | Remove them on physical stop, cancellation or incompleteness; cancellations counted once |

These two changes to the solver's parser/cache serve the manager's book
function. The other two changes to the solver publish the counter to
measure stopped jobs. No change to the per-expansion path.

Negatives acquired: 36896, six manager cases and two worker cases, failure
by assertion on the initial code and success after the fix. The four
new manager cases (copy, concurrent read, export, threshold)
are added to the final net. At the first pass there were 19 green units;
the two accounting tests are green. The local build is green.

### Single chain: cause of the documented cases

36893, diagnosis without times: seeds 7/cap 1 and 31/cap 2, one and three processes.
Same jobs and certificate. With three processes the continuations start live.
With one the root closes before they are launched.

Seed 7: `144f3243a8752c92` on n12 is discarded for `prossimo_oltre` because
n12 is divided. The planned continuation `00c8f20d1878d87a` concerns
instead n33, predecessor `79f877de8c8adeea`, kept until `fine`. In
seed 31 too the predecessors remain until the closure. The explanation in
CATENA_UNICA §2.7 confuses continuations decided and actually launched.
It does not justify a fix of the base policy.

The test previously suppressed every «no continued session» error. Now every
scenario without live continuations must prove that all the planned ones
were never launched, have no ESITO ("outcome") and have the suspended predecessor
kept until `fine`. The live coverage per configuration remains.
The original per-scenario requirement of `test_continuazione` is unchanged.
The manager is not forced to launch jobs after the root is closed.
Full scale green in 36915 in modes ten and eleven. The overall net must be
repeated after the latest fixes of the tests and of the book copy.

### Checked without finding other flaws

- Chain: compared `argv_lavoro`, `resoconto_pieno`, `continua_nella_catena`,
  `modo_avvio`, `prossimo_oltre`, `decidi_foglia`, `inutile` and run-ahead. Light
  below the cap, full and suspendable from the cap. Division on the full report.
  The run-ahead does not go beyond the decision at the cap. UINT64_MAX identity consistent.
- Memory: doublings strictly before the next expansion, extraction,
  cap and reporter copy compared with `Session` and `TT::grow`. The table
  reserves addresses and grows in place: it does not hold two complete tables.
  The rest of the process is not an upper bound: archive, stack, book
  parser and copies can exceed the estimate. The 256 MiB limit concerns
  the input, not all of the parser's memory. The anonymous measurement has a delay of up
  to 5 s; a margin between the manager's 160 GiB and the PBS 190 GB is still needed.
- Outside the model: every reporter is brought back to the first ancestor already modelled.
  Sessions being released counted until death. The measurements decide admission
  and physical eviction, not nodes, budgets, facts or consumption order. The rule
  that lets an oversized job start when everything is stopped avoids
  deadlock. The earlier tests of small memory and restart remain.
- Book: ordering and seeding keep all arcs. The estimate keeps
  INF and closed states. In the worker FENs validated, duplicates rejected, occupancy
  at most half the table, 128-bit products saturated at MAXF; the caller bounds
  the numbers to [1, MAXF]. Hints do not write results or certificates. With
  the option off the file is not read. No proof or removal
  of a node due to the book emerged.
- Identity: `configurazione.txt` and continuation compare the digest of the
  book and parameters, growth threshold and table. The budget and
  report exceptions are those already foreseen. CONFIG round trip 1–6 and
  book/single-chain combination green. The new F uses CONFIG 7; also tested
  book/chain/F together and the placeholders with the first two functions off.

The cache assumes consistent filesystem metadata. A change that also keeps
inode and ctime is not detected by the shortcut. It is not a check
against someone who can arbitrarily alter the filesystem during execution.

## Part 2: accounting before the changes

`manager/bench/lavoro_sprecato.py STATE TRACE`, before compaction.
`DAMA_GESTORE_CONTABILITA=1` enables only the measurement. The worker publishes
address and base of the existing counter at startup and at continuation.
The manager measures the deltas of finished jobs; before the stop it freezes the
process and the reporters, reads `/proc/pid/mem`, then terminates and reaps the children.
It checks descent and identity of the process; it uses pidfd when available.
The complete atomic report prevails over an already dead reporter.

Continued prefixes are not summed again. The reporter's expansions
on the copy are counted separately and not attributed to the suspended state.
A missing counter invalidates completeness: it does not become zero. The integrated
test compares hook off/on and F, same jobs and certificate;
it removes one measurement and must obtain incompleteness. A valid certificate
attributed to the wrong node gets no credit in the test. The stop test
counts 6 expansions of the parent plus 8 of the reporter: total 14.

The unit of attribution is the execution segment, not every position
visited. «Final producer» is the delta of the job that provides a certificate
used by the closure; it does not mean that every node of its search appears
in the certificate. The IGNOTO ("unknown") prefixes are shown separately with reuse and loss.
Every physical expansion goes into exactly one category. Explicit precedence:
discarded run-ahead, producer, IGNOTO superseded on the proof, before division,
other job covering the node, alternatives of X, other. A killed speculative
run stays discarded even if the same id is later relaunched.

The JSON keeps segments, provenance of certificates, nodes of the proof,
arcs, effective inheritance and delays. The latter use the current interval
of irrelevance: a transposition can reconnect a node. The test checks
re-entries and transitions with the same timestamp. After SIGKILL without
physical observation the report declares incompleteness.
It also checks the presence of the history of the ESITO and of the start/closure
markers. An empty trace was declared complete: new assertion
failed before, green after the fix. For now only one complete
`esegui` is supported: several runs in the same trace, or a state
with results earlier than the trace, are declared incomplete.

### Reference 36896

28 cores, 190 GB, cpu05, initial load 12.45. Configuration CATENA_UNICA §5.
Five NON_PERDE ("does not lose") closures, certificates VALIDO elsewhere. No remainder or missing
measurement. Millions of physical expansions; disjoint columns. «Other» is zero.

| Target | Load at start | s | Total M | Final producer M | IGNOTO superseded M | Before division M | Closed by another job M | Alternatives X M | Discarded run-aheads M |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | 17.82 | 542.7 | 4388.3 | 9.2 | 151.0 | 256.0 | 0 | 967.8 | 3004.3 |
| P16_0W | 27.13 | 220.1 | 992.6 | 28.4 | 92.0 | 0 | 0 | 329.7 | 542.4 |
| P16_1B | 24.73 | 152.9 | 623.3 | 18.5 | 60.0 | 0 | 0 | 347.8 | 196.9 |
| P18_4W | 29.33 | 196.3* | 1118.1 | 30.8 | 75.0 | 0 | 0 | 402.3 | 610.0 |
| P18_0W | 22.76 | 99.8 | 869.5 | 8.2 | 30.0 | 0 | 0 | 416.6 | 414.7 |

*Time excluded from the comparison: load >28; repeated validly in 36952.
The count stays valid. The loads are the first samples, at the real start of the manager.

All IGNOTO prefixes on the proof are reused: 151/92/60/75/30 M, zero
thrown away, zero reporter expansions in the recommended configuration.
Summing prefixes and producers, the proof chains cost respectively
160.208/120.450/78.544/105.762/38.208 M. Outside the proof chains:
96.35/87.87/87.40/90.54/95.61% of the physical work.

The old total excluded the processes still active at the stop. P14:
3.410 G completed against **4.388 G physical**; P16_0: 0.679 against 0.993 G.
The completed counters of P16_1B and P18_4W coincide with the historical ones
(559040067 and 1005740219). Counting the logical jobs is not enough.

Only P14 divides an already-worked node, after 256 M. The children receive estimate and
budget in the manager, no open table or archive of the parent. The chain's prefix
of 128 M was kept up to that point. The other four
targets measure no opportunity for inheritance after a division.
On P14 the last producer used ends at 364.8 s, the attempt later divided
at 516.2 s, the root at 542.7 s. The 6% of the expansions can therefore weigh
a lot on wall time because of the fixed consumption order.

The hypothesis of LIBRO_COME_GUIDA §5 is not confirmed at this scale:
run-aheads and alternatives dominate, not attempts lost before divisions. The
subsequent measurement on L20 is reported below. Some run-aheads continue for hundreds of seconds after the
loss of relevance; decided jobs still active stop only at the end.

### Experiment F: stopping useless run-aheads not yet decided

`crea --ferma-anticipi si`, **CONFIG 7, off by default**. Requires PN and
continuation. No new option for the worker. It does not change the cap, the
reservation or the depth of the run-ahead. It does not repeat the three rules discarded in
CATENA_UNICA 2.3–2.6. It never cancels a job already decided in the fixed
sequence. It keeps a session with an already decided successor. The current
irrelevance serves only to stop physical work: a future re-entry can cost a
relaunch, never remove a fact or change the job's result.

**36903**, initial load 18.27, B–F–F–B. P14: B closes at 555.8/618.7 s;
F stays open at 722.3 s both times. It is not a gain. P18_4W:
B 1133.1/1141.9 M; F 621.6/609.2 M; same list and certificate VALIDO.
For time only F2 (load 27.21, 213.5 s) and B2 (26.72,
228.8 s) are valid; the other two start above 28. One valid pair does not measure
the dispersion. All partitions complete; P14 has the same decided prefix.

The first F confused a non-continuable session with a useless job.
On P14 it cancelled two run-aheads that had just reached the cap (`fine_catena`),
`c0fbeb2609d1409e` and `1bc8bfe6188a7526`. The complete result was still
needed; when they became decided, they restarted cold. No
re-entries by transposition observed in the cancelled nodes of this experiment.

`test_run_ahead_at_chain_end_is_still_a_useful_job` fails on the first F
and passes with `motivo_inutile(..., sessione=False)`: it excludes only the
session continuability criteria. Ordinary session management does not
change. It is an error of the experiment, not of the base code. 19 units and
integration green. **36908** repeats the five targets, P14 first;
stop on missing closure, different sequence or incomplete accounting.
Before every start the script waits for load ≤28, otherwise it aborts.

### Resumption: 36908 and check of the counter

cpu05, initial load 24.15. Only P14 completed, B–F–F–B. The four
lists of 153 decided jobs are equal (144 completed); same certificate, VALIDO in the closure
alone. The four partitions are complete. Load at the real start ≤28.

| P14 | s, range of two runs | Physical expansions M | Discarded run-aheads M |
|---|---:|---:|---:|
| B | 616.63–699.14 | 4354.11–4367.67 | 3037.39–3038.55 |
| F corrected | 534.37–561.34 | 1347.24–1362.62 | 42.75–43.31 |

Medians: −68.9% expansions, −16.7% wall. It is a result on two samples
of a shared node; it is not enough to recommend F at full scale.
The proof chains stay at 160.208 M in all four runs, with
151 M of reused prefixes. The alternatives stay at 888–914 M. The saving
comes from the discarded run-aheads, not from a different attribution of the proof.
P18_4W does not start: persistent load 51→37. None of its times acquired.
Table and delays in `manager/bench/gestore5_36908.md`.

Rechecked the message «changed fixed sequence or certificate» of 36903:
F1 and F2 have 152 decisions against 153 of the reference, no divergence
in the common prefix and no closure. The cumulative check failed because of
the incomplete run, not because of a different certificate produced by the search.
The CONFIGs of B in 36903 and 36908 are identical; their 153 decisions and the
certificate also coincide with reference 36896. The fix of F did not
change the sequence with F off. The «lav 144» of the mini-pilot counts the
completed jobs, not all the decisions.

Adversarial review at resumption: the counter is the same `Stats`, published
outside the search. No read or signal of the hook with the option off;
added an explicit check of this property. The only outputs are trace
events, never estimates, budgets, facts or choices of the manager. The stopped process
must be a child of the manager or of its server; start cookie and pidfd
protect against PID reuse. The reporters are descendants and copies of the same
address. Complete atomic statistics prevail if the reporter is dead.
The integrated on/off comparison checks the list of jobs and the certificate.
No loss of measurements emerged in the acquired runs. Incompleteness
remains explicit if a process dies before the read.

Also rechecked packs and ESITO: the descriptor can end up among the diagnostic
files of a pack, but the manager does not read it to plan or validate.
It does not enter CONFIG or `configurazione.txt`. Only the binary's identity
changes, as for every recompilation. The growing table and the continuation
do not read the published counter. The added local tests give 20 green
units and two green integrated tests; single chain with F green.

### Inheritance: why not start from there

PUNTA_MOTORE 4.3/4.5: it passes closed NON_PERDE records and hints, not table,
activations or open positions. Small historical benefit (wall from −13%
to +2%) with a cost in disk and ledger. The growing table better preserves
the chains on the same node: it removes opportunities for inheritance, it does not turn
the archive into open state reusable by the children. Four targets do not have
even one division after work; on P14 inheritance can help the children,
but does not recover the time already spent in the parent. There is no measurement that
supports a new transfer of state in the worker. First one measures
the 197–3004 M category of the discarded run-aheads.

PUNTA_MOTORE 4.6 has already measured and removed the limitation to the K alternatives of
X: lower CPU, worse wall on three targets out of four and one closure lost.
The large category of alternatives, by itself, does not justify repeating that
rule. F instead reduces the currently useless run-aheads without limiting the
useful front or changing the decided alternatives.

### Complete meter of the closures: 36952

cpu04 from NODO.txt, zero other jobs, initial load 0.15. First sample of each
run between 2.78 and 12.34: all times usable. B–F–F–B, 28 workers.
All 24 outcomes NON_PERDE, certificates VALIDO in the closure alone. Same
complete lists and same certificate for every target. No missing measurement.
Summary, categories and dispersion in `manager/bench/gestore5_36952.md`.

| Target | B seconds, two runs | F seconds, two runs | B physical expansions M | F physical expansions M | Median change exp. | Median change s |
|---|---:|---:|---:|---:|---:|---:|
| L20_4_B | 130.67–131.48 | 130.66–132.04 | 1424.89–1425.47 | 1416.47–1430.29 | −0.13% | +0.21% |
| P14_0W | 444.40–448.09 | 440.90–449.51 | 4376.22–4384.28 | 1407.94–1411.46 | −67.82% | −0.23% |
| P16_0W | 175.00–176.05 | 163.78–165.70 | 973.63–974.59 | 452.82–454.85 | −53.41% | −6.15% |
| P16_1B | 128.81–132.95 | 122.88–125.30 | 622.18–632.43 | 433.05–435.69 | −30.76% | −5.19% |
| P18_4W | 159.84–162.85 | 149.08–149.55 | 1120.53–1133.75 | 610.26–622.56 | −45.31% | −7.45% |
| P18_0W | 84.22–88.40 | 86.93–86.94 | 933.93–954.43 | 869.43–874.35 | −7.66% | +0.72% |

The −16.7% of wall on P14 on the shared node is not repeated on the free node.
The saving of expansions is real, but the critical path stays the same.
On P16_0/P16_1/P18_4 wall also improves by 5–7%. On L20 and P18_0 no
improvement in time is measured. Two samples do not give a confidence
interval. In the high meter 36955 the useful gain stays within the dispersion.

P14: the discarded run-aheads go from 3033–3040 M to 38.5–40.4 M. The median
stop delay goes from 96–104 s to 0.076–0.138 s; maximum from 427–431 s to
0.918–1.033 s. On P16_0 the median goes from 79 s to 0.13–0.16 s. The proof
chains keep exactly the same counters; the saving is not
a shift between categories. The already decided jobs that
the fixed order must consume remain active. The delays for each category are in the summary.

L20 B1, millions of disjoint expansions: producers 12.958; IGNOTO prefixes
on the proof 56.000, all reused; before division 0; closed by another job 0;
alternatives X **1320.262**; discarded run-aheads 35.670; other 0. Total 1424.890.
Seven physical chains out of 51 provide the proof, 68.958 M: **95.16% outside
the proof chains**. There are 240 decided jobs. Zero reporters not reused,
zero proof prefixes thrown away. The comparison with the 106 historical chains
must be read with the new configuration (chain 0 and growing table).

The hypothesis of attempts lost before division does not explain this L20:
there are none here. Nor do nodes covered by an ancestor job dominate.
Alternatives of X still relevant at the moment of consumption dominate. No
consumption of an alternative happens after its irrelevance. Seven alternatives
are still active at the stop: delay 11.78–12.02 s from the logical closure
of the root, during the final composition/verification. It is not measured how many
of their expansions fall in that interval alone: do not attribute them all
to the delay. Stopping them would not recover the work already done before.

The last producer of the proof ends at 76.670 s; its consumption at 118.654 s
makes the root logically closed immediately (118.655 s). Another producer
ends at 18.175 s and is consumed at 80.598 s. The constraint of the fixed
sequence weighs on wall time. Results cannot be adopted in order of arrival
without losing the required property.

A single configuration test was run on L20: window 28 against 168,
with F, run-aheads, reservation, cap and table unchanged. No new option.
Window 56 was negative on the full front in GESTORE_PER_IL_PILOTA 9.3;
here the test concerns only the closed target and the delay just observed.
It does not repeat K alternatives, single root or the three discarded run-ahead rules.
Limit of four minutes; if S1 does not close S2 is not repeated. A–S–S–A; A is
window 168 with F, S is window 28 with F. If
the samples save in median at least 5% of time and 10% of expansions,
additional check from scratch without sessions, same list and certificate.
No promotion of the short window on the full front. Result in 36965.
Script `gestore5_11_finestra_l20.sh`, 28/30/190; positive validation
without sessions labelled Z0, separate from the dispersion of the fast runs.
The final net stays after all the measurements. No new product to keep
if this single configuration does not improve the target.

### Check of the metric and fix of the slots only

The high meter uses the previous metric: completed expansions minus redone ones
and completed discarded run-aheads. The limit of incomplete attempts is a separate
field: it is neither added nor subtracted in the useful G/h. F does not get a
fictitious gain by removing those limits. The physical expansions remain the
complete total, including the stopped segments, in the new accounting.

Found instead an integration error of F in the analysis of the slots.
`anticipo_annullato` did not remove the job from the set of active ones.
Reproducer: two slots from 0 to 4 s, A cancelled at 1, B finished at 3. Before,
7 occupied slot-seconds resulted instead of 4. Assertion failed on the
unreviewed code and on the initial archive; it passes after the fix. The three
stop events of the same segment do not double the count.
Now 22 units and the two accounting tests green. Before/after logs in the
build path, `spreco_slots_before.log` and `spreco_slots_initial.log`.

The percentages of free slots in `riassunto.json/programmazione` of the
F runs before the fix are wrong. They are not used in the comparison.
Expansions, time, useful G/h and the physical partition are unchanged. The primary
data in the traces remain available. No change to the manager or
to the worker; 36955, already running with the previous analysis, remains usable
for the requested meter. The new test is added to the final negatives/positives.

### Meter on the full front: 36955

cpu04, zero other jobs at submission, initial load 0.18. First samples from
2.99 to 22.76, all below 28. P20_0W and P22_3B, 13 minutes, B–F–F–B.
CONFRONTO VERDE ("comparison green"): common prefixes equal, eight complete accountings.
All runs remain open; no new closure certificate.

| Target | B: physical G, range | F: physical G, range | B: useful G/h, range | F: useful G/h, range |
|---|---:|---:|---:|---:|
| P20_0W | 9.671–9.688 | 9.641–9.652 | 35.675–35.713 | 35.638–36.298 |
| P22_3B | 11.325–11.332 | 11.348–11.375 | 45.113–46.307 | 45.095–45.707 |

Medians of the useful: P20 +0.77%, P22 −0.68%. The bands overlap.
No gain on the full front is measured. F does not stop decided work
and does not introduce an observable stall in these windows. They do not demonstrate
the absence of regressions on longer runs. Times observed 783–787 s:
780 s of limit plus stop and reaping. Data in `gestore5_36955.md`.

Here 6.108 G on P20 and 6.283–6.539 G on P22 precede divisions. They are segments
attributed exactly once, but without closure we do not know which nodes
will enter the final proof. Do not call all this work lost to the
proof. No fictitious attribution to a proof still absent.

### Short window on L20: negative result, 36965

cpu04, initial load 1.71; loads of the runs 2.72–12.92. A–S–S–A,
always with F on: A window 168, S window 28. Four NON_PERDE and certificates
VALIDO in the closure alone, complete accounting, same sequences within each
CONFIG. S does not exceed the preset thresholds, so Z0 is not run.
It is not a configuration to recommend and there is no new operational code.

| L20 | s, two runs | Physical M, two runs | Alternatives X M | Discarded run-aheads M |
|---|---:|---:|---:|---:|
| A, window 168 | 129.75–133.34 | 1415.23–1426.96 | 1317.50–1319.54 | 26.73–40.49 |
| S, window 28 | 129.52–131.42 | 1420.13–1432.94 | 995.61–997.31 | 355.56–366.67 |

Medians: −0.82% time, +0.38% expansions. The bands overlap. The 69 M
of the proof chains do not change. Almost all of the 322 M drop of the
alternatives reappears in the discarded run-aheads. It is exactly the shift between
categories that the meter must reject. No Z0 check from scratch attested:
it was conditional on a gain of at least 5% time and 10% expansions, absent.
Data and delays in `manager/bench/gestore5_36965.md`.

## Ledger of jobs and tests

| Job | Outcome acquired |
|---|---|
| 36893 | Chain diagnosis, two seeds, 1/3 processes; load 12.02 on 4 cores: no time used |
| 36894 | Stop before the measurements: memory negative too weak; corrected to check the cost of the copy |
| 36895 | Six manager negatives corrected; worker cache negative had a wrong preparation, using two new children; now it continues the same session |
| 36896 | Eight negatives at the expected place, positives green, five closures and complete partitions |
| 36902 | Stop before the benchmarks: cancellation before the publication of the counter; hook now waits, does not count zero |
| 36903 | First F: P14 regression, P18 saving; found session/job confusion at the cap |
| 36907 | No benchmark: `load` reserved in the node's awk; corrected to `task_load`; positives green |
| 36908 | P14 B–F–F–B green; stop before P18_4W for persistent load >28 |
| 36915 | Completed, net red because of timed `due` in pn_eredita and ASan start of the book without setarch. Mode 11 F, reproducers and accounting green. Precedes the latest error handling of the copy |
| 36928 | Main net and review green, 21 units and mode F green. Only the additional ASan book expires at 3600 s. L20 does not start |
| 36952 | cpu04, load 0.15: six targets B–F–F–B, 24 valid closures, equal sequences/certificates, complete partitions |
| 36955 | cpu04, high meter green: P20/P22 open after 13 minutes B–F–F–B, complete partitions, common prefixes equal |
| 36965 | cpu04: window 28 on L20 negative, four valid closures; −0.82% time and +0.38% expansions, no gain |
| 36966 | Net/review/book, 22 units, accounting, mode F and two worker ASan green. PBS stops the ASan book suite at 120 minutes: incomplete |
| 36979 | cpu04, load 758.25: all 216 ASan book jobs, mode F, units and accounting green; PBS interrupts the following original net |

### Checks and fixes of the tests

Local: build and quick tests without database green. After the adversarial
check of the resumption: 22 units and two accounting tests green. Single
chain, continuation, graphs, invariants and interruptions with F green. Logs in
`~/dama-build/sol-gestore2-tests/*_spreco.log`. New negatives of the malformed
copy and of the slots also against the initial archive: `AssertionError`,
not a preparation error (`spreco_copy_initial.log`, `spreco_slots_initial.log`).

36915 was not green. Only `ablazione_A` at the admitted counts 16/13/13 and 229/229;
mandatory ASan+UBSan five out of five green. Tenth and eleventh mode,
reproducers and accounting green. Two problems in the tests:

1. `test_due` in pn_eredita left A free between `stato` and the start of B: A
   could close with 0 before the acquisition of the new generation.
   Now A stays at the already existing pause `lavoro:1` until the new generation
   of B. All assertions remain: second rejected with 5, active state,
   first excluded with 5, B equal to the reference. No 0 accepted. The
   30 random runs and the other five pause points remain. Cleanup of processes
   also on error. Three local repetitions with inheritance and F invariants green.
2. The further ASan book did not use `setarch -R`, unlike the net.
   Nine starts failed because of overlap of the shadow memory. Added the
   same start as the net; no test or sanitizer removed.

36928, cpu02, load 0.03, start 17:03:46: **RETE VERDE, REVISIONE VERDE,
`test_libro rc=0`**, nine modes plus tenth and eleventh green. Five mandatory ASan+UBSan
green. Negatives at the expected place, 21 units and accounting green.
SPRECO ROSSO only for the timeout at 3600 s of the further book CTest under ASan.
No sanitizer error report. Release of the same suite green
in 725.73 s. L20 does not start: the initial check prevents it. The retrieval
happens at 19:40; the delay does not demonstrate a stay in the queue.

### Final net on the kept code

**36966 acquired**: `gestore5_04_rete.sh`, 28/120/190, cpu04, load 0.88,
no other job at submission. RETE VERDE, REVISIONE VERDE, book green. Ablation
thresholds 16/20, 13/20, 13/20, 229/229; five ASan+UBSan green. All
negatives at the expected place, 22 units and two accounting tests green, mode
11 F green, two new worker ASan reproducers green. Build without warnings.

The additional phase starts only at 00:59:13, after 99 minutes. PBS stops the
job at 01:20:26 with SIGTERM: almost two thirds of the ASan book jobs were missing.
The four parts are at about 18 completed jobs out of 54, no complete
manifest. No ASan error observed; not enough for a green of the suite.
The internal timeout of 2400 s has not yet expired: it is the overall PBS limit.
It is not a wrapper failure: the results came back regularly.
No final overall net attested yet. The bench is reordered without
touching the product: ASan book and mode F before the original net, in
parallel with each other, with more disjoint parts with identical coverage.

**36979 acquired**, start 01:30:29 on cpu04, load **758.25**. NODO.txt
still indicated this node: the wrapper showed another job, but that number
did not describe the load. No benchmark time used. The additional phase
starts at 01:33:33, ends at 02:09:50. Twelve parts green: 216 original
jobs at budget 2 M, B1 in every part, all the certificate checks.
The JSONs were also checked: 18 exact names per part, no overlap,
SHA of the original test, original and aggregate rc zero, no errors, 72
changed searches. No deferred global assertion is needed in this run.
Mode F green; 22 units, two accountings, two worker ASan reproducers green;
two worker negatives fail by assertion as expected.

The following original net does not finish before the PBS limit. Complete Release CTest
with only the admitted ablation (229 solved per mode); the manager's
queue and the original sanitizers remain incomplete. Do not combine them into a
false SPRECO VERDE. The digests attest that all sources of 36979 are
the local ones and that the operational code is identical to 36966, where the original
net was green. The two results remain distinct.

The residual bottleneck of the verification is now the loaded node, not the
ASan coverage. Asked the coordinator for an update of NODO.txt with a
free node and complete DB. No further submission on cpu04, known to be at load 758.
As soon as the file is updated, run **the same net 04**, 28/120/190;
do not modify the product or repeat the acquired benchmarks for this.

The reordered bench prepares the private binaries, then runs the ASan book in
**twelve parts of 18 jobs**, together with mode 11 F. After reaping all
those processes it calls the unchanged original net. No job, budget or
per-case assertion is removed. The file `solver/tests/test_libro.py` is unchanged.
Every part enumerates the same 12 positions, keeping indices and seeds; it runs
all nine jobs of the two assigned goals, budget 2 M and certificate
checks. B1 is repeated in every part. The manifest checks the test's SHA,
budget and exact union of 216 distinct names without overlaps.

The single global assertion B4 «at least one changed search» is evaluated
on the union, as in the original suite. A part without changes keeps
in the manifest the original failure and the zero counter. Only that
precise error is deferred, if it is the only one; any per-case error stays
fatal. The supervisor requires at least one change in the whole suite.
No single position is asked to satisfy a global property.
The sanitizer thresholds and the other assertions are unchanged.

The parts and mode F have their own groups. The finished leaders are observed
with WNOWAIT, without reaping them until cleanup: PID and group cannot
be recycled. The supervisor terminates the groups and reaps the leaders also
on timeout or SIGTERM. The limit stays 2400 s for the whole additional phase.
The original net starts only after its success. The two worker
reproducers remain tested both against the initial binary and under ASan+UBSan.
No change to the operational code after 36966; no new meter needed.

Local: shell/Python syntax green. Synthetic smoke in
`~/dama-build/sol-gestore2-asan-smoke2`: plan 12×18=216; exact coverage with
a single global change accepted; omitted job, zero global changes,
per-case error, error of the independent mode and timeout rejected. Process
of the independent mode reaped also at timeout. This is not a real ASan
green: it remains to be acquired in the next complete job.

## Reproduction and recommended configuration

Summaries with real load, categories, reuse, delays and observed ranges:

```sh
python3 -I -B manager/bench/riassunto_spreco.py _cluster/gestore5/36952
python3 -I -B manager/bench/riassunto_spreco.py _cluster/gestore5/36955
python3 -I -B manager/bench/riassunto_spreco.py _cluster/gestore5/36965
```

The same results are in `manager/bench/gestore5_<id>.md`, also for
36896, 36903 and 36908. The «useful G/h» metric is the previous one: completed
expansions minus redone ones and discarded run-aheads. It does not mean work of the future
final proof. The summaries separate the nodes; effective load >28 excludes the times.
On a free node the scripts wait for load ≤27, leaving a margin for the first
effective sample. A single sample does not measure the dispersion.

Reference configuration for the large pilot: CATENA_UNICA §5,
`--catena 0`, growing table 500000, cap 4096 MiB, 28 workers,
`--memoria-gb 160`, sessions 400, run-ahead yes, cost management, window 168,
light report, useful division; book, inheritance and single chain off.
The complete options are in `gestore5_03_scarti.sh`.

F is kept as a measured option, off by default. To reduce physical
work at the 14–18 scale one can add `crea --ferma-anticipi si`: −8–68%
expansions, −5–7% time on three targets, no time gain measured
on the other two. The large pilot keeps F off: on L20 and on the full front
no gain is measured. Window 28 not recommended. No new
archive transfer, alternatives limiter or run-ahead rule
kept without favourable measurements.

Submission of the net; read NODO.txt every time. Only one job at a time:

```powershell
$env:SOL_FULLDB="1"
$env:SOL_HOST=if (Test-Path _cluster/NODO.txt) { (Get-Content -Raw _cluster/NODO.txt).Trim() } else { "cpu05" }
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh gestore5 28 120 190 manager/bench/cluster/gestore5_04_rete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

To reproduce the meter: same invocation with `gestore5_08_metro_completa.sh`
(28/120/190, six closures), then `gestore5_06_metro_alti.sh` (28/115/190,
P20/P22, 13 minutes per run). The L20 list is under `_privati`, excluded from git,
and must exist before 08. The negative test 11 requires 28/30/190. No
other submission until the previous job has brought back its own `job.log`.
`GESTORE5_CONDIVISO=1` allows only the counters on shared cpu05: times
with load >28 are excluded. The times recommended here come from free cpu04.

Local, only build and tests without database:

```sh
wsl -e bash -lc "nice -n 19 bash manager/bench/cluster/gestore5_local_build.sh"
wsl -e bash -lc "nice -n 19 bash manager/tests/quick_review.sh onde spreco_review spreco_contabilita"
wsl -e bash -lc "nice -n 19 bash manager/tests/quick_review.sh spreco grafi invarianti interruzioni continuazione catena_unica"
```

Concrete limits remain. Memory outside the model is sampled and requires
a margin; 160 GiB is not an upper bound of the process. The accounting
requires a complete history before compaction; a missing measurement
invalidates it. The counters measure segments, not the minimum cost of the certificate.
Two repetitions and thirteen minutes on the full front do not cover every possible
regression of F or every future re-entry by transposition. The 95% outside the
proof of L20 remains mainly on the decided alternatives, bound
to the fixed order. No new closure of P20/P22 attested.
