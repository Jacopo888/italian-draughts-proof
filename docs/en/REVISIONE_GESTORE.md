> English translation of docs/REVISIONE_GESTORE.md as of commit c3577c1. The Italian original is the authoritative text.

# Review of the manager

Ledger of 15 November 2026, copy `sol/gestore` (base: commit `6d2003d`). No
commit. Only the files authorized by the mandate are modified.

**Who did what.** The review was begun by a first reviewer (Codex
"Sol"), interrupted by a usage limit in the middle of a cycle of changes and tests, and
completed by a second reviewer (Claude Opus 5.5) who inherited its unrecorded
work. In this document:

- findings 1–14 and the two experiments of Part 2 (`--gestione-sessioni costo`,
  `--anticipa si` with the pn policy) are the first reviewer's; for each one the
  outcome of the second reviewer's check is reported (**Check**), with the corrections where the second
  did not agree;
- findings 15 onwards, the concluded verifications, all the measurements of Part 2 and the
  recommended configuration are the second reviewer's;
- the cluster jobs 36726, 36729 and 36731 (label `gestore3`) are the first
  reviewer's; those with label `gestore4` the second's.

## Part 1 — correctness

Read GESTORE_PER_IL_PILOTA, CONTINUAZIONE_DEI_LAVORI, REVISIONE_LAVORATORE and
PUNTA_MOTORE; consulted DESIGN, CERTIFICATI and manager/README.

**How the inherited work was checked.** The second reviewer reread the whole
diff against `6d2003d` (code and tests), verified that every reproducer
fails on the initial manager *for the stated reason* (assertion messages of
job 36729, then again, one by one, in the final job: see "Reproduction") and passes
on the final code, and that no existing test was weakened. The negative
check of job 36729 was weak: it failed if *at least one* of the reproducers passed
on the initial manager, not if *each* one failed; the messages show that all 14
really failed, but the final check is now per single reproducer.

### Findings of the first reviewer, with the second reviewer's check

1. **High, M1: verdict reused for another request.** The cache indexed
   by the digest alone allowed `FATTO b NON_PERDE <certificato di a>` and
   even the opposite type. Reproducers: five cases of `test_revisione.py`,
   all failed before and passed after; complete injection
   `certificato_riusato` in `test_iniezioni.py` (now passes). Correction:
   check type, goal and root declared by the certificate before
   recording a fact or reusing it after the restart; the rejection of the
   request stays in the ledger and blocks that job. The certificate valid
   for the original request remains usable.
   **Check:** confirmed. The verifier already binds type, goal and root when
   it really checks; the defect was only in the reuse of the cached verdict. The
   correction reads the header of the certificate (text or binary) once per
   digest. Intended side effect: a badly bound fact recorded by a previous
   version does not become usable, but still takes part in the M5 conflict
   check (an old ledger with a false fact and its true opposite stops with an
   alarm, as it must).
2. **High, restart: compaction with an excluded snapshot.** `carica`
   discarded a snapshot of a superseded generation, `compatta` counted it
   among the two safety copies. It could therefore delete the last real
   fallback snapshot. Unit reproducer: snapshots (seq,g) (5,1),
   (20,1), (30,2), with AVVIO of generation 2 at seq 10. Before, (5,1)
   disappeared; after, it remains. The selection in compaction now applies the same
   exclusion as reading. The correspondence between file name
   and header is also checked. **Check:** confirmed.
3. **Medium, M2: alteration with size and mtime preserved.** The check
   skipped the digest. Unit reproducer failed before, passed after.
   The signature now also includes ctime; old two-field signatures cause
   a new check of the digest. This does not detect a physical fault that
   updates no metadata: the complete check remains necessary.
   **Check:** confirmed; the test however was weak (it only verified that two-field
   signatures are no longer valid). The second reviewer completed it: three-field signature
   taken from the real file, intact file accepted without rereading (the shortcut is
   live), then one byte rewritten with mtime restored, and the file is reread and
   rejected because ctime has changed. Cost: after `esporta` (which changes ctime) the first
   restart rereads all the certificates once.
4. **Medium, inheritance: archive different from the recorded content.** `prepara`
   checked only the existence of the file. An archive also alters the
   hints, so it is not true that every error necessarily ends up in front of
   the verifier: it can change a `PERDE_INDIZIO` ("loses, by hint") stop. The test with an
   altered archive failed; now the job is rejected with
   `archivi_mancanti`, like an absent archive. SHA-256 is rechecked.
   **Check:** confirmed. With the digest check a corrupted or replaced inherited
   archive costs a rejected job, not a wrong state; it remains
   true that an archive *written* by a lying worker is an unverified
   claim that can move the hints (as the worker itself can).
   `--eredita` stays off by default; it was not measured in this review.
5. **Medium, determinism promised for `--perdite`.** A correct hint
   propagated from a parent's attempt was recognized only with
   `perdite indizio`. Reproducer without database, added to `test_punta`:
   OR root with a lost branch and a good branch; after the split,
   `certifica` decided five jobs and `indizio` four. The final
   certificate was the same. Correction: recognize the hint in both
   modes; the switch to `certo` remains a choice of `certifica` when
   the root no longer has a provable path.
   **Check:** confirmed, with a clarification that the first reviewer had not
   written: the correction changes the decisions of the `certifica` mode (the
   default one), not of `indizio` (the recommended one, unchanged). It is the
   consistent choice: in `certifica` a node whose *own* job ended `PERDE_INDIZIO` was
   already a hint; now it is one also with the same evidence from the job of a split
   parent. PUNTA_MOTORE 2.1 said "with `--perdite certifica` nothing changes": with this
   correction it is no longer true, and that is what is needed for the promised identity to hold.
6. **High for availability, protocol.** The cases of the injected
   service failed: peer that does not read (blocking send), malformed
   number, lost final reply, endless line too large,
   missing start-up confirmation. Sending is now queued on a non-blocking pipe;
   bounded buffer; protocol error treated as an interruption.
   After a failed start-up or the observed death of a child without a reply,
   the service is terminated and the pending jobs can be relaunched.
   The default operational timeout is 30 s; it is not a limit on the search
   of a child still alive. The five cases now pass. A sixth case
   checks EOF on the channel while the service is still alive: the service
   is terminated, otherwise subsequent requests would still go
   to a process that can no longer reply.
   **Check:** confirmed for these six cases, but a rule added together with them was
   wrong: see finding 15.
7. **Medium, memory released too early in the accounting.** After `abbandona`
   the session disappeared from the total at once, before the death of the process.
   Now it stays in the accounting until `chiusa` or the observed death; it also waits
   when there are no other active workers. Unit reproducer.
   **Check:** confirmed (see also 15 and 17).
8. **Medium, CONFIG replaced with an old valid copy.** There was no
   link between the ledger and CONFIG. `AVVIO` now adds the digest of
   CONFIG; the state and the snapshots keep it. A different CONFIG,
   even with a valid checksum and the previous format, stops the resumption with 6.
   Folders predating the review acquire the link at the first
   start-up: an identity that had not been recorded cannot be reconstructed.
   **Check:** confirmed. Only `crea` writes CONFIG and `esporta` copies it
   byte for byte; GESTORE_PER_IL_PILOTA 7 already requires the same paths after a
   move, so the link removes no intended use.
9. **Low, robustness of the formats.** Negative lengths in groups and packs
   could block the readers; a child digest was accepted on its
   length alone, even if it contained path segments. Non-negative lengths
   and hexadecimal digests are now required. A write that does not
   advance now fails instead of looping. The ledger test truncates a
   PASSO at every byte boundary: either the whole step appears or nothing.
   **Check:** confirmed.
10. **Low, `stato` command.** It showed the root as solved from a FATTO line
    even without VERIFICA. Now it requires the verdict and the match of the
    request; the reproducer failed before and passes after. **Check:** confirmed.
11. **Medium, export during compaction.** The list of files was
    taken before the copy, but ledger, snapshots and certificates could
    be deleted in the meantime. Export now holds a shared
    `CONSERVA` lock; compaction, pruning and removal of folders
    already packed skip the deletions while the copy is open.
    The manager's writing continues. The test invokes compaction from
    inside a copy and checks that the source files remain present;
    after the copy compaction goes back to deleting them.
    **Check:** confirmed, with a residual cost: a job folder
    packed while a copy is open is removed neither then nor later
    (a duplicate remains on disk, harmless; the next compaction of ledgers and
    snapshots does resume instead). `esporta` now creates the `CONSERVA` file in the
    source folder: it requires being able to write there.
12. **Medium, check of the kills still timing-dependent.** The
    SIGSTOP was awaited correctly, but the kill was attributed to the job
    read before the stop: in the meantime a session could continue
    another attempt. Moreover a folder already packed no longer contains
    esito.txt and does not prove that the job is incomplete. Now the
    identity is read after the stop and only a temporary folder still existing
    without a result is considered certain. A unit test checks identity,
    repetition and deleted folder. The continuation test could
    kill the same attempt without limit, legitimately exhausting
    `max_interruzioni`: it now uses the same mechanism, a single kill
    per job and no kill of the classifier. All the exact
    comparisons of jobs, certificate and alarms remain; no numerical
    tolerance has been added.
    **Check:** compared line by line with `6d2003d`: in `test_interruzioni`
    the exit code, `n_al <= uccisi`, every certain kill recorded or
    never collected, and `controlla_finale` (outcome and certificate identical to the reference,
    certificate `VALIDO` ("valid") elsewhere, idempotent restart) remain; the check that no job
    turns out interrupted without having been killed was *added* (which however
    still had a race: finding 21). In
    `test_continuazione` `uguale` remains (same jobs decided, same certificate,
    no process left). The "certain" classification coincides with the previous one
    for every process working in a `.tmp` folder; it becomes "uncertain" only for
    folders already completed (renamed or packed), where before it was a false
    "certain". There was a weakening, but elsewhere: the kills of the manager and of the
    workers in `test_continuazione` by then ran *only* with
    `--anticipa si --gestione-sessioni costo`, and the default configuration was
    no longer covered. The second reviewer runs them with both (finding 18).
13. **Medium, measurements after compaction.** `bench/analizza.py` counted only
    the lines left in the ledger segments, ignoring the snapshot:
    jobs, expansions and facts already compacted disappeared. The bench now uses
    the same reconstruction of the state as the manager; it also exports the complete
    list of identifiers to compare the decisions. The new
    test keeps a job only in the snapshot. Run-aheads not
    adopted are counted as cost, they do not vanish from the measurement; for
    those still running at the stop a conservative bound on the
    expansions is reported instead of inventing an exact measurement.
    **Check:** confirmed. Consequence for comparisons: the measurements of PUNTA_MOTORE
    taken with `--istantanea 20000 --compatta` could underestimate the jobs; the
    measurements of this review use the corrected bench.
14. **Medium, last report of a chain not aligned with the growth.**
    With growth 2 and chain factor 3 the attempt at budget 2 still made
    a light report (2 < table 3), but the next budget 4
    opened another chain. The supposed last complete report did not
    exist. Unit test failed on the reference and passed after: the
    next effective budget is checked, not only the comparison between current budget
    and table; the case beyond budget_max remains covered. A session already
    known to be impossible to continue is no longer suspended.
    **Check:** confirmed (the rule is the same as `prossimo_oltre`).

### Findings of the second reviewer

15. **Medium, whole service brought down for a session slow to die** (code of the
    first reviewer, findings 6–7). If an abandoned session was still alive 30 s after
    `abbandona`, the manager killed *the whole service*: all running jobs and all
    sessions were lost, and the slow session left the memory accounting while
    possibly still being resident (the opposite of an upper bound). The service has
    already sent SIGKILL; a process that does not die in 30 s is freeing a lot of memory
    or is blocked in the kernel, and bringing the service down does not speed it up. Correction: the
    manager itself sends SIGKILL to that process (after checking that it is still a
    child of the service) and keeps it in the accounting until it sees it dead. Unit
    reproducer `test_slow_release_is_killed_directly_and_still_counted`: on the inherited
    code it calls the service's `p.kill()` and removes the session from the accounting.
16. **High for availability, `--anticipa si` could stop forever** (code of the
    first reviewer). With run-ahead chains the manager reserves for every open chain
    the memory of its final budget and, as long as the reserve is not there, does not open new
    chains "until a chain finishes". But if nothing was running (no job, run-ahead,
    verification or closure) and a held session was neither continued nor run ahead,
    admission stayed false forever; with `--gestione-sessioni ordine` a
    continuation already decided stuck behind a new chain at the head of the queue was enough.
    Unit reproducer `test_run_ahead_admission_cannot_stall_with_nothing_running`
    (on the inherited code admission answers `False` with nothing running).
    Correction: with nothing running sessions are abandoned in the usual order until
    the job fits (cost, not blocking); with run-ahead chains the continuations already
    decided go ahead of new chains anyway.
17. **Medium, `--memoria-gb` was not a limit** (verification of the mandate, already noted
    as open by the first reviewer). See "Memory" below: the accounting now also uses the
    measured memory of the job's cgroup.
18. **Low, coverage lost in the continuation tests** (finding 12): restored
    the default configuration beside the experimental one.
19. **Low, the net did not run the new tests.** `run_all.sh` had them in the default
    list, but `solver/cluster_jobs/punta_03_rete.sh` passes an explicit list to each mode;
    the first reviewer ran them separately in its own job. Now `revisione`
    and `protocollo_gestore` are in the list of the net's `onde` mode, so whoever relaunches
    the net runs them.

20. **Low, test of worker kills with `--anticipa si`** (found
    by running `test_interruzioni` in a mode with the experimental options, which nobody
    had run). Ten errors "ucciso da fermo senza esito.txt, ESITO senza ALLARME":
    not a defect of the manager. A run-ahead execution killed before a `LAVORO`
    adopts it is not the logical job: the manager discards it, and when the job is decided
    runs it from scratch (not killed: every job is killed at most once), so there is no
    interruption to record. The test now reads from the trace the run-ahead executions
    ended by signal and does not demand them interrupted; every other check remains, including
    the identical final result. It counts them separately ("kills of run-ahead executions
    not adopted": 10 in the real scenario locally).

21. **Low, the identity check added by the first reviewer was still timing-
    dependent** (finding 12). In the first execution of the final net (job 36741, mode
    `pn_eredita`) "interruption without kill" on a job of the real scenario, with
    two kills of which one "uncertain". Cause: a suspended session that the manager has
    just asked to continue as a new job still writes in the folder of the
    previous attempt (already completed) until it redirects its output; the test, which
    reads the identity from the folder after the stop, attributes the kill to the old
    attempt, and the manager (rightly) records the interruption of the new one. It is not a
    defect of the manager. The check is now exact for "certain" kills (`.tmp`
    folder in progress: the identity cannot be old) and admits at most one unattributed
    interruption for every "uncertain" kill; the total count
    (interruptions ≤ kills) and all the other checks remain.

### Concluded verifications

- **Light report.** The claim "identical decisions" with respect to the complete
  report is false and must not be made true: they are two different CONFIGs. The light report
  does not carry the certificates of the children found by the intermediate attempts nor the solution
  of the final closure at that budget, so the policy can take another path.
  Counterexample without database in `test_punta` (`resoconti_diversi`, graph
  `manager/tests/fixtures/gestore3_resoconto.grafo`, budget 8, table of 64 entries,
  guard 1): with the complete report one job closes the root, with the light one
  more are needed; both certificates `VALIDO`. The property that holds, and is tested,
  is another: **a continued session is equivalent to the job from scratch with the same
  options**, even after an eviction for memory, a random abandonment, a dead
  session, a kill of the manager or of the workers (`test_continuazione` in the net's
  `pn_leggero` mode: same jobs decided and same certificate as the reference
  without sessions). Erratum added at the top of PUNTA_MOTORE 2.2. If a light
  attempt is never continued (eviction, kill, end of chain) the omitted intermediate
  certificates are not facts lost from the ledger: they had never been produced; useful
  work is lost, not correctness. The foreseeable case of a non-aligned end of chain
  is finding 14.
- **Memory (`--memoria-gb`).** The manager's model is *not* an upper bound.
  It counts: for every running job the model M(B) = table + rest (LAVORATORE_PER_LAVORO
  6), or the already measured memory of the continuing session if larger; suspended
  sessions with their Pss_Anon measured at the pause; abandoned sessions until the
  death of the process; 0.4 GB per running verification; with `--anticipa si`, the reserve up
  to the final budget of the chain. It does not count: the manager itself (Python, grows with the
  graph), the `servizio` process, a verification that uses more than 0.4 GB, the classifier,
  a worker beyond its model (the "rest" is a log-linear estimate, not a ceiling),
  the growth of a session after the pause, the page cache (reclaimable, and for
  this reason rightly left out). Correction (finding 17): `gestore/memoria.py` reads the
  non-reclaimable memory (anonymous plus shmem) of the job's cgroup, the nearest
  ancestor with a limit, at most once per second; the manager uses
  max(model, measurement), removing from the measurement what the model deliberately removes (the
  session that the job continues; for the forecast, the sessions already abandoned and being
  released). It is a physical decision (when to launch, which sessions to drop), never
  a logical one. Without a cgroup with a limit (portable) the model remains. The measured
  safe threshold is in Part 2.
- **Disk full.** New test point `disco_pieno` (prove.py): the n-th durable
  write (ledger group, pack record, atomic file) writes half the bytes
  and fails with ENOSPC. New test in `test_interruzioni` (all the modes it runs in):
  the manager stops with an error (it does not continue with a truncated record in the middle of a
  file), leaves no workers, and the next run reaches the same outcome and the
  same certificate as the reference. Succeeded locally in three modes (5 stops per
  scenario) and in the final net. The ledger and packs of a new generation go into
  new files, so a truncated record always stays at the end of its file. No defect
  found.
- **Interruptions with the new paths.** `anticipa` does not write in the ledger: it creates complete,
  content-addressed job folders, adopted only by an identical `LAVORO`
  (like the run-aheads of the onde policy); `conservazione` writes only the
  `CONSERVA` lock. Tests: random kills of the manager and of the workers with
  `--anticipa si --gestione-sessioni costo` in `test_continuazione`; the whole
  `test_interruzioni` (random kills, every crash point, disk full, kills of the
  workers) and `invarianti` (two managers, corrupted ledgers, previous CONFIG) in a
  mode with both options active, locally and in the final job. No defect found
  beyond 16.
- **Two managers.** The checks on LOCK inode, generation and subsequent segments
  remain; the tests with forced interleavings and removal of LOCK pass also with
  the new options. The `CONSERVA` lock is shared only between copying and deletions and does not
  replace LOCK.
- **Determinism 1 against N processes, with every new option.** `test_continuazione`
  compares with the reference without sessions (2 processes, one process per job):
  sessions, `costo`, `anticipo`, `anticipo` with minimum memory, 0 and 1 sessions, minimum
  memory, random abandonments, sessions that die or reply badly, a single process:
  same jobs decided, same certificate. Evictions (for memory, now also for the
  cgroup measurement) change only the cost, because a continued job has the same
  files as its twin from scratch with the same options.

### Paths examined without other defects identified

- **Composition and cycles:** the greatest NON_PERDE ("does not lose") fixed point accepts closed sets,
  cyclic ones too; PERDE ("loses") uses the least fixed point with ranks. The estimates
  and the optimistic fixed points of planning do not write facts.
  The composition goes through the complete verifier, exits included.
  Conditional answers have no special path to FATTO.
- **Hints:** the least fixed point of losses by hint does not presume
  a cycle lost just because it does not find a proof; it starts from losses
  and explicit hints. A budget limit produces IGNOTO ("unknown") in the worker,
  not a new loss hint. INDIZIO in figli.txt comes from a
  terminal or from the propagation of losses by hint, not from a saturated
  pn number. This argument presupposes a correct worker: a
  lying worker can of course invent PERDE_INDIZIO even with
  a correct database. It is not a certified loss.
- **Fixed order:** facts and data used by the policy come from the jobs
  consumed in their logical order. An early verification does not make
  the late job usable. Sessions, abandonments and run-aheads are only
  physical state.
- **Ledger and packs under interruption:** an incomplete PASSO/ONDA group
  is discarded whole; a corrupted line in the middle stops the resumption. Duplicate ESITO and
  FATTO are applied once. The pack is synced
  before removing the job folder; a failed write leaves it
  recoverable. The copies of the certificates become durable before ESITO.

## Part 2 — speed

### 2.0 The first reviewer's exploratory round (job 36731)

Launched by the first reviewer before the interruption, from an intermediate state of the code
(before `--anticipa` and findings 13–20): four configurations on P20_0W (20 minutes,
full front), one sample each, then the 16–18 piece steps; the job exhausted
the 120 minutes during the sixth target, so the steps P16_1B and P18_4W and the manager
profiles are not there. Node cpu05, load at the start 0.58; during the runs 22–25 (the 28
workers). Options of PUNTA_MOTORE 7.3, `--memoria-gb 160`.

| Target | Run | Outcome | Jobs | Expansions | of which redone | Free slots | Max sessions (n / GiB) | Abandonments for memory | PSS peak (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | A: chain 4, ordine | not closed | 328 | 14.4 G | 45% | 13% | 17 / 19.4 | 76 | 158 |
| | B: chain 4, costo | not closed | 360 | 14.7 G | 34% | 13% | 18 / 34.6 | 68 | 153 |
| | D: chain 0, ordine | not closed | 315 | 14.4 G | 50% | 14% | 23 / 90.5 | 197 | 158 |
| | C: chain 0, costo | not closed | 359 | 14.9 G | 33% | 15% | 28 / 110.5 | 138 | 154 |
| P16_0W | A: chain 4, ordine | NON_PERDE, 251 s | 90 | | | 86% | | | |
| | C: chain 0, costo | NON_PERDE, 183 s | 96 | | | 84% | | | |

Reading. `costo` does not change the decisions (the first 441 jobs decided are identical between A and
B and between D and C: it is only physical execution) and lowers the redone share at full front by 11–17
points, while still remaining far from 10%. On the steps, single chain with `costo` confirms
PUNTA_MOTORE 6.3 (251 → 183 s on P16_0W). The free slots at 20 pieces (13–15%) are almost
all "decided but not launched" (9–12% of the slot-seconds): admission by memory with
`--memoria-gb 160`, not the shape of the front (0.1–3%) nor the manager (1%). One sample per
configuration: indications, not measurements; the repeated measurements are in 2.1.

### 2.1 Redone work at full front: repeated measurement (job 36736)

Final code (except for the later changes listed in "Reproduction", none of
which touches the execution measured here), node cpu05, load at the start 0.28; during the
runs 17–24. P20_0W, 13 minutes per run (instead of 20, to have two repetitions of three
configurations in one job), order O B X X B O. Options of PUNTA_MOTORE 7.3 (chain 4,
window 168, light report, `--perdite indizio`, `--dividi utile`, maximum budget
256 B0, `--sessioni 400`, `--memoria-gb 160`); O = execution in the decided order (the
earlier recommendation), B = `--gestione-sessioni costo`, X = B plus `--anticipa si`.

| Run | Jobs decided / consumed | Expansions | of which redone | New work (done − redone) | Free slots | of which "decided, not launched" | Abandonments for memory | Max sessions (n / GiB) | PSS peak (GiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| O1 | 324 / 290 | 7.97 G | 43% | 4.53 G | 13% | 11% | 66 | 17 / 23.1 | 142 |
| O2 | 322 / 289 | 7.71 G | 43% | 4.39 G | 13% | 11% | 65 | 18 / 16.8 | 144 |
| B1 | 322 / 289 | 8.65 G | 30% | 6.04 G | 14% | 10% | 39 | 17 / 38.9 | 155 |
| B2 | 325 / 291 | 8.53 G | 33% | 5.73 G | 13% | 11% | 42 | 18 / 16.8 | 151 |
| X1 | 441 / 313 | 8.56 G | **15%** | **7.29 G** | 27% | 7% | **0** | 7 / 34.7 | 162 |
| X2 | 441 / 313 | 8.62 G | **15%** | **7.35 G** | 26% | 7% | **0** | 8 / 26.4 | 163 |

- **Same decisions.** The sequences of decided jobs coincide in all six runs
  on the common prefix (322–324 jobs): the three configurations change only the physical
  execution, as promised. X runs through the same sequence faster: 441 jobs decided
  in 13 minutes against 322–325.
- **Redone work: from 43% to 15%** with X (30–33% with B), no session abandoned
  for memory (65–66 with O). No run-ahead discarded: every run-ahead execution was
  then decided identical and adopted (`anticipo_scartate` 0; in X2 a bound of 1.3·10^8
  expansions for the run-aheads still running at the end of the run).
- **New work per unit of time: +64%** with X (7.3 G against 4.5 G in 13 minutes;
  +32% with B). The repetitions differ by less than 3% (O 3%, B 5%, X 1%).
- **Price:** free slots 26–27% instead of 13% (7% for admission, the rest with no
  decided job to launch, 2.2): X reserves for every open chain the memory of its
  final budget and does not open new chains that it could not finish; better an idle core
  than a redone job. And the PSS peak exceeds the threshold by 2–3 GiB (162–163
  with `--memoria-gb 160`): the model does not count manager, service and verifications, and X
  takes it to saturation. On the cluster there is no memory cgroup per job (the job
  sits in `/system.slice/pbs.service`, without a limit), so the measurement of finding 17 here
  is not activated: see 2.4.
- **Exit criterion of the mandate (redone below 10%) not reached** at full front:
  15%. The rest comes from chains that restart from scratch at every factor 4 (the table of the
  next chain is larger); `--catena 0` would remove it, but at full front it costs
  memory (PUNTA_MOTORE 6.3) and with X single chains would reserve 4 GiB each from
  the first job: not measured.

### 2.2 16–18 piece steps and idle slots (job 36738)

Node cpu05, load at the start 0.20 (tail of 36736 in the long averages); between one run and
the next 2–4. Order O Z Z O per target, `--memoria-gb 160`; Z = X of 2.1.

| Target | Run | Time (s) | Jobs | Expansions | of which redone | Worker CPU (s) | Discarded run-aheads (expansions / CPU s) | Free slots | of which "front" / manager | PSS peak (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P16_0W | O | 244, 242 | 90 | 481 M | 156 M (32%) | 850, 844 | — | 85% | 80% / 4.5% | 39 |
| | Z | 238, 246 | 90 | 641 M | 156 M (24%) | 1 138, 1 151 | 160 M / 290 | 81% | 75% / 4.5% | 32–33 |
| P16_1B | O | 203, 207 | 109 | 508 M | 155 M (30%) | 918, 914 | — | 83% | 75% / 5.7% | 32 |
| | Z | 212, 199 | 109 | 540 M | 155 M (29%) | 994, 979 | 32 M / 71 | 81% | 73–74% / 5.5–6% | 26–27 |
| P18_4W | O | 208, 212 | 175 | 728 M | 241 M (33%) | 1 358, 1 350 | — | 74% | 64% / 8.8% | 48–49 |
| | Z | 208, 213 | 175, 174 | 752 M, 688 M | 241 M, 209 M | 1 391, 1 297 | 24 M / 60 | 72% | 62–63% / 8% | 46 |

All certificates `VALIDO` in a folder with only the closure; same jobs decided.

- **On the steps X does not change the time** (differences within ±3%, inside the dispersion
  of the repetitions) and spends up to 34% more CPU (P16_0W) on run-aheads then not
  adopted, on cores that would otherwise be idle. The redone share (24–33%) here does not come from
  abandoned sessions (zero abandonments in all runs) but from chains that restart
  from scratch at every factor 4: X does not touch it. `--catena 0` does (PUNTA_MOTORE 6.3; 36731:
  P16_0W 251 → 183 s with `costo`), but with X it has not been measured.
- **Idle slots (point 2 of the mandate): on the steps they are the policy's front**, not
  the window (0%) nor admission by memory (≤ 1.5%): 64–80% of the slot-seconds
  pass without any decided job to launch, because the policy gives only one job per
  relevant open node and at the top of these positions the relevant nodes are few
  (PUNTA_MOTORE 4.1, 4.6). It is a choice of the policy (one job per node, no
  job on nodes that do not count now), but changing it means speculative work on
  other nodes, that is exactly what X does within the chains: on the steps it has not
  shortened the critical path. The manager itself keeps 4.5–9% of the
  slot-seconds idle (planning and evaluation phases while the slots wait): it is the
  part of "policy" that could still be removed (incremental evaluation, 2.3).
  At full front (20 pieces) the idle slots are admission by memory (11%, O); with X
  17–20% "front" and 7% admission: I did not break down X's "front" further (residual).
- The breakdown of idle slots in `gestore3_analizza.py` counted as "decided, not
  launched" the jobs already running as run-aheads before their decision; corrected
  (all the figures here are recomputed with the corrected tool).

### 2.3 The cost of the manager at campaign scale (job 36736, after the runs, one core)

Synthetic graphs (`manager/bench/gestore3_profilo.py`): a long chain of expanded nodes
(the worst case for the fixed points), a wide front (selection), a state with ten
jobs per node (reconstruction from the ledger). Time of one evaluation plus one
decision.

| Shape | Nodes | Before (scans) | After (worklists) |
|---|---:|---:|---:|
| chain | 10^4 | 16.8 s | — |
| chain | 10^5 | over 120 s (interrupted) | 0.76 s |
| chain | 10^6 | (quadratic estimate: tens of minutes) | 18.1 s, 0.7 GiB |
| front, 4 decisions | 10^6 | — | 11.1 s in all, 0.5 GiB |
| state, 10^7 jobs | 10^6 | — | reconstruction 52 s, 8.9 GiB |

**The first thing that breaks** is the three fixed points of `superiore.py` (NON_PERDE,
PERDE with ranks, hints): repeated scans of all nodes until something changes,
hence time proportional to nodes × depth; on a chain of 10^5 nodes a single
evaluation does not finish in two minutes. Replaced by worklists (counters of the
good or not yet decided successors, queue for the ranks in increasing order): linear.
Same sets and **same ranks** (the rank of an opponent's node is 1 + the minimum
of the ranks of the successors, and the queue extracts them in increasing order; for X 1 + the
maximum): the test `test_worklist_fixed_points_match_scans` compares them with the old
scans (kept in `manager/bench/gestore3_punti.py` only as a reference) on 1000
random graphs with transpositions, duplicates, self-loops and cycles; the whole net passes with the
same decisions; the profile on a chain of 2000 nodes gives the same choice with and without
(local test, without timings).
**The next limit** is the linear cost of every evaluation: at 10^6 nodes 11–18 s
(policy numbers, fixed points, selection descent, in similar parts), at 10^7
in the order of minutes for every version of the logical state; memory (about 0.7 GiB
per 10^6 nodes, 9 GiB per 10^7 jobs in the state) is not yet the limit. The remedy is
an incremental evaluation (updating numbers and fixed points along the ancestors of the
changed node): not done.

Discarded: a selection cursor reused across decisions (`politica.Selettore`,
left off by the first reviewer and never measured). Its correctness depended on
an unproven hypothesis (that a node marked in flight becomes free again only after a change
of version); removed together with its test.

### 2.4 Memory for 28 workers in a 190 GB job, measured

PSS peak of the manager's process tree (samples of `minipilota.py`), P20_0W at
full front, cpu05:

| Configuration | `--memoria-gb` | PSS peak (GiB), per run | Jobs |
|---|---:|---|---|
| O (ordine) | 160 | 158 (36731), 142, 144 | 36731, 36736 |
| B (costo) | 160 | 153 (36731), 155, 151 | 36731, 36736 |
| X (anticipa + costo) | 160 | **162, 163** | 36736 |
| X (anticipa + costo) | 170 | 177, 175 | 36738 |
| O, chain 4 and 16 (PUNTA_MOTORE 6.2–6.3) | 180 | 176 (chain 4), 178 (chain 16) | 36716, 36724 (cpu04) |

With X the manager takes memory up to the threshold and exceeds it by 2–7 GiB (what the
model does not count, 2.1). **Recommended value: `--memoria-gb 160`**, measured: peak
163 GiB, 27 GiB below the job's limit. With 170 the peak reaches 177 (13 GiB of
margin) and new work grows by only 3–4% (7.5–7.6 G against 7.3 G in 13 minutes):
not worth the margin. The 190 GB limit on this cluster is not a per-job cgroup
(the processes sit in `/system.slice/pbs.service`): the cgroup measurement (finding 17)
is not activated here, and safety comes from the measured margin, not from a guaranteed limit.

## Recommended configuration

```
dama_gestore crea ... --politica pn --finestra 168 --continuazione si --catena 4 \
    --resoconto leggero --perdite indizio --dividi utile   (come PUNTA_MOTORE 7.3)
dama_gestore esegui ... --esecutore servizio --processi 28 --sessioni 400 \
    --memoria-gb 160 --anticipa si --gestione-sessioni costo
```

With respect to PUNTA_MOTORE 7.3 only two options of `esegui` change (physical execution,
same decisions) and the memory threshold, now measured. Measured gain: at full front
+64% of new work in the same time and redone share from 43% to 15%; on the steps up to 18
pieces no difference in time (±3%) and up to 34% more CPU on cores otherwise
idle.

## Tried and discarded, or left open

- `politica.Selettore` (selection cursor): removed, never measured and correct only under
  an unproven hypothesis (2.3).
- `--gestione-sessioni costo` alone: measured (+32% of new work, redone 31%),
  kept as part of X; alone it is dominated by X.
- Exit criterion "redone below 10%" of the mandate: **not reached** (15% at full
  front, 24–33% on the steps, where it comes from the chains and not from the sessions). Next
  step: X with `--catena 0` or 16 on the steps (memory free) and a table that grows
  instead of restarting from scratch (worker side, outside this mandate).
- Idle slots on the steps: they are the policy's front; no policy change has
  been measured better (X does not shorten the critical path).
- Cost of the manager beyond 10^6 nodes: incremental evaluation not done (2.3).

## Reproduction and cluster jobs

Only `scripts/cluster/sol_job.sh`, node `cpu05`, one job at a time. Scripts in
`manager/bench/cluster/gestore3_*`.

| Job | Label | Node, initial load | Content | Outcome |
|---|---|---|---|---|
| 36726 | gestore3 | cpu05, 0.07 | complete net on the initial reference, 28 CPUs | RETE VERDE: manager 9/9, ASan+UBSan 5/5; only admitted ablation 16/20, 13/20, 13/20 and 229/229 for m=1 and m=2 |
| 36729 | gestore3 | cpu05, 0.29 | reproducers against the initial manager and net of the first corrections, 28 CPUs, 128 GiB | RETE VERDE and REVISIONE VERDE (not on the final code) |
| 36731 | gestore3 | cpu05, 0.58 | `gestore3_03_sessioni.sh`: exploration of sessions (2.0), from an intermediate state of the code | ran out of time at the sixth target; profiles not run |
| 36736 | gestore4 | cpu05, 0.28 | `gestore3_05_abba.sh`: P20_0W O B X X B O, 13 minutes; manager profiles (2.1, 2.3, 2.4) | complete |
| 36738 | gestore4 | cpu05, 0.20 | `gestore3_06_gradini.sh`: P16_0W, P16_1B, P18_4W O Z Z O; P20_0W X with 170 GiB (2.2, 2.4) | complete, every certificate `VALIDO` |
| 36741 | gestore4 | cpu05, 1.33 | `gestore3_04_finale.sh`, first version | RETE ROSSA because of finding 21 (test); two script errors (tenth mode with `--perdite indizio` on scenarios in certain mode; two reproducers of `test_punta` looked for in the initial file): corrected |
| **36743** | gestore4 | cpu05, 0.43 | `gestore3_04_finale.sh` on the **final code**: complete net, reproducers one by one against `6d2003d`, tenth mode with `--anticipa si --gestione-sessioni costo` | **RETE VERDE** (manager 9/9 including `revisione` and `protocollo_gestore`, ASan+UBSan 5/5, only admitted ablation 16/20, 13/20, 13/20, 229/229 for m=1 and m=2); 20 reproducers out of 20 fail on the initial manager for the stated reason and pass; 3 properties pass on both; 9 tests of the new code pass; tenth mode green: **REVISIONE VERDE** |

Load: the measurement runs (36736, 36738) started with the node idle (0.28 and 0.20) and
during the runs the load is that of our 28 workers (17–24 at full front, 2–6
on the steps); no other job on the node appears in the load lines. The conclusions
rest in any case on quantities independent of load (jobs decided, expansions,
redone, abandonments, memory peak, CPU); the step timings serve only to say "no
difference". Job 36743 (tests only) partly overlapped a job of another
engineer on the same node: it contains no timings.

To redo everything, from the root of the working copy (Git Bash), one job at a time:

```
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gestore4 28 120 128 manager/bench/cluster/gestore3_04_finale.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gestore4 28 120 190 manager/bench/cluster/gestore3_05_abba.sh   (stesse cartelle)
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gestore4 28 120 190 manager/bench/cluster/gestore3_06_gradini.sh (stesse cartelle)
```

The tables: `python3 -I -B manager/bench/riassunto_punta.py _cluster/gestore4/<id>/P*_*` and
`python3 -I -B manager/bench/gestore3_analizza.py _cluster/gestore4/<id>/P*_*` (idle slots
by cause, sequences of decisions). Local tests without database:
`manager/tests/quick_review.sh <onde|leggero|anticipo> <test> ...` (in WSL, `nice -n 19`).
`gestore3_base.tar` is `git archive 6d2003d manager` (checked byte for byte);
`gestore3_corretto.tar` is the intermediate state used by 36731. The two
`gestore3_0*_wrapper.log` are launcher logs of the first reviewer, not results.

## Files changed

`manager/gestore/`: `principale.py`, `continuo.py`, `esecutore.py`, `superiore.py`
(fixed points), `registro.py`, `istantanea.py`, `pacchi.py`, `durevole.py`, `foglie.py`,
`prove.py` (point `disco_pieno`); new `anticipo_catene.py`, `conservazione.py`,
`memoria.py`. `politica.py` is back to identical to `6d2003d`. Tests: `test_revisione.py`,
`test_protocollo_gestore.py`, `gestore3_riproduttore.py`, `fixtures/`, `cerca_resoconto.py`,
`quick_review.sh` (new); `test_interruzioni.py`, `test_continuazione.py`,
`test_iniezioni.py`, `test_invarianti.py`, `test_punta.py`, `lavoratore_iniettato.py`,
`run_all.sh`. Bench: `analizza.py`, `minipilota.py`, `gestore3_analizza.py`,
`gestore3_profilo.py`, `gestore3_punti.py`, `cluster/gestore3_0[1-6]_*.sh`. Net:
`solver/cluster_jobs/punta_03_rete.sh` (only the list of the `onde` mode). Documents:
this one, `manager/README.md`, one erratum line in PUNTA_MOTORE 2.2. No source of the
solver (`solver/src/`) was touched by either reviewer, and no change
to the worker protocol is necessary: `--anticipa` too uses the existing
`sessione` and `continua` requests.
