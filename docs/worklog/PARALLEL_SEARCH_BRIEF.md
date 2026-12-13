# Brief for intra-job parallel search (shared table)

18 November 2026. Branch `astra/parallela`, based on main `4b6c398`. This is a brief for the engineer who will
design and build **parallel search inside one solver job, with a shared table**. It does not propose a design. It
maps what exists, lists what assumes one thread, states what is fixed and what is negotiable, and provides the
measurement tool and its reference numbers. All `file:line` references are to `4b6c398` unless another worktree is
named. The key Italian terms are glossed where they appear.

## 0. The goal in one paragraph

Today a solver job (*lavoro*) is one process with one thread and a private transposition table (TT). The manager
(*gestore*, `manager/`) can give a free core only to **another** node of its graph, never to a running job. To help a
hard node it either starts a second job with an empty table, or it *splits* the node (*divisione*). A split
abandons the running chain's table, and its run-ahead (*anticipo*) work becomes useless. The user wants cores that become
free to **enter the running job**, read what is already known, and continue from there, without stopping or redoing
anything. The stated aim is 100% useful work from every core. The motivating case is the tail of a batch: every
exit (*uscita*, a book-exit position to be proved) is closed except one hard exit that runs for 200 minutes while N cores
sit idle (user proposal: `…/scratchpad/proposta_ricerca_parallela_coda.md`). That proposal accepts two refinements:

- cores go to moves in proportion to how promising they are (pn/dn, Kingsrow score), and move again when branches close;
- the scope is the tail (wall time of the last hard exits), not the general campaign rule, where total work per
  closed exit counts.

## 1. Solver map

| Area | Where | Notes |
|---|---|---|
| Search config, budgets | `solver/src/search.hpp:69-173` | `max_espansioni`, `max_secondi`, table sizes, `tabella_crescente` (84), `resoconto` (150: 0 complete, 1 light, 2 final). Table sized at 24 B per budgeted expansion (`table_mib_for_budget`, `search.hpp:183-195`). |
| Session (one job's search) | `search.hpp:446-653`, ctor `search.cpp:42-89` | Owns the TT, `Archive`, `Pend`, path, frames, stats. |
| df-pn entry | `solve` `search.cpp:1510-1525` → `search_root` `:1441-1508` → `mid(r,h,0,INF,INF)` (`:1460`) | `Stall` → closure + retry (`:1473-1489`); `Interrupt` → final closure + extraction, verdict `Ignoto` (`:1490-1506`); losses re-proved in mode `certo` after `tt.drop_indizi()` (`:1514-1522`). |
| MID (the recursive iteration) | `search.cpp:997-1349` | TT lookup or insert (`:1011-1034`); push the path and set `NodeRecord::path` (`:1065,1085`); `pend.next_mark()` (`:1086`); lock the entry BLOCCATA and pin it (`:1087-1088`); count the expansion (`budget_expansion` + `++st.espansioni`, `:1112-1119`); successors into the per-depth `Frame` (`:1128-1136`); child loop with prefetch, `child_state` (`:769-927`), best child with first-index tie-break (`:1206-1269`), threshold (`threshold_g` `:431-441`), recursion (`:1290`); `compute_outcome` (`:930-994`); exit `exit_activation` (`:1352-1425`: discharge a closed PEND component to the archive, push onto PEND, or truncate; then `lavoro += st.espansioni - exp_before`). |
| pn/dn storage | per child in `ChildState` (`search.hpp:200-207`); persistent in TT records | Cycles and GHI are handled by `Archive` (`search.hpp:243-329`, a `FlatMap<NodeRecord>` that holds archive records, the current-path depth and the PEND index) plus `Pend` (`search.hpp:341-406`, a stack with marks and `take_tail`). |
| Budget exhaustion | `Session::budget_expansion` `search.cpp:500-554` | The check is exact and comes before the expansion. `resoconto` light: `LightReport::write` (`output.cpp:334-361`) from the live state, then pause or `LightStop`. Otherwise, if a suspender is attached and `pause()` returns true, the search **continues in place** with a raised limit (`continue_budget`/`set_limits`, `search.cpp:91-110`). Otherwise `Interrupt`. The saved state is the live process: memory, TT and C++ stack. Nothing is written to disk to resume. Table growth happens after the pause decision (`:524-548`). |
| TT | `solver/src/tt.hpp`, `tt.cpp` | `TTRecord` is 40 B (key, state+generation, flags, md, `lavoro`, pn, dn; `tt.hpp:119-126`), 4 entries per bucket (`:255`), bucket = `hash mod B` (`FastMod`, `:547-552`). `find` `tt.hpp:356-374`. Replacement `tt.cpp:370-417`: the first dead slot, otherwise by class with the smallest `lavoro`, skipping BLOCCATA; if the bucket is full of locked entries the insert fails. Layout variants: COMPATTA and RIGHE (compile options). |
| Growing table | `docs/worklog/GROWING_TABLE.md`; `tt.cpp:23-54,138-224` | Reserves `PROT_NONE` and enables the prefix with `mprotect`. `grow()` splits bucket b into b and b+B and re-points every pinned handle (`pins_`, `tt.hpp:281-292,590`). Proof that runs are unchanged: `GROWING_TABLE.md:150-212`. Triggered by `--tabella-crescente N` at N, 2N, 4N… expansions. |
| Table reuse across jobs | `g_storage` `tt.cpp:13-15`; generation bump `tt.cpp:87-102` | The service server lends one table to successive jobs. |
| Keys, hashes | `common.hpp:21-62`, `common.cpp:17-25` (optional Zobrist), `dama_keys.hpp`, `key_kernel.hpp` (SSE2 compare) | No seeds. |
| `FlatMap` | `solver/src/flatmap.hpp` (emplace 127, grow 203) | Open addressing, grows at 3/4 and **invalidates pointers**. Iteration is in slot order. |
| Successors | `DamaInstance::ordered_children` `instance_dama.cpp:257-278` (writes into member scratch `gen_`); legacy `successors()` `:243-249` | Sorted by 13-byte key: the determinism contract. Optional `SuccessorCache` `successors.hpp:12-51`. |
| Endgame DB | `Session::classify_counted` `search.cpp:444-473` → `classify_prepared` `instance_dama.cpp:306-430`; batch preparation `:280-303` (off) | The DB is opened once by the service server and inherited copy-on-write by forked jobs (`instance_dama.cpp:205-221`, `main.cpp:1337`). The `egdb` reader is **already thread-safe**: lazily built checkpoint lines published with release/acquire (`egdb/src/lookup.cpp:511-514`), `thread_local` stats (`lookup.cpp:17`), `egdb/include/egdb/egdb.hpp:16-20`. `egdb_raw` serialises lazy index loads (`egdb_raw/src/database.cpp:136,148,427,438`). Cost per expansion and DB share: `docs/worklog/COST_PER_EXPANSION.md`. Multi-thread scaling of the reader: `docs/worklog/FAST_EGDB_READER.md` §2, §6. |
| Lemmas, book hints | `lemmas.cpp` (const after `load`), `libro_guida.*` (`shared_ptr<const>`) | Read-only during search. |
| Closure (fixed points on the explored graph) | `closure.cpp:28-388` | Precondition: path and PEND empty (`search.cpp:1475`), so it is a natural stop-the-world point. Forced expansions call `budget_expansion` (`closure.cpp:347`). |
| Extraction, certificates | `extract.cpp` (`extract` 248, `extract_np` 51, `extract_pe` 118, `supplementary` 34-49 runs a fresh `search_root`); `certio.cpp` (text 66, binary 96-107 with canonical sorts, content hash 160) | Format: `docs/CERTIFICATE_SPEC.md`. Certificate bytes are canonical (sorted), so they are independent of the visit order *given the same explored set*. |
| Job driver | `run_job` `output.cpp:377-544` | session → `load_external` → suspender + light files → `solve` → extract + self-check → child certificates (474-513) → atomic writes (`common.cpp:135`). |
| Job/session protocol | `job.hpp:10-30`; `servizio` `main.cpp:807-844` (protocol comment), `cmd_servizio` `:1333-1674` | The server reads TAB lines `lavoro`/`sessione`/`continua`/`abbandona`/`classifica` and **forks one child per job** (`:1611-1652`). A session pauses at the budget: `SessionSuspender::pause` (`main.cpp:1037-1121`) **forks a reporter from inside the search**; the reporter writes the files while the parent waits for `continua` (`accept` `:1133-1196`, signature `:894-905`). Docs: `docs/worklog/WORKER_PER_JOB_COST.md` (§3.4-3.5 table sizing and reuse, §6 memory), `docs/worklog/JOB_CONTINUATION.md` (§2.1-2.2, §5.1, and §5.3 "continuation = fresh run", lines 273-292). |
| Stats | `stats.hpp:11-68` (X-macro of plain `u64`) | One `Stats` per job, shared by reference with the TT (`tt.cpp:406-410`) and the instance (`instance.hpp:138-143`, set at `output.cpp:380`). |

## 2. What assumes one thread per process (exhaustive as far as found)

**A. Algorithmic: the single path. This is the hard part.**

1. `NodeRecord::path` stores one path depth per node in a shared map (`search.hpp:243-248,309-316`). `child_state`
   reads `path >= 0` as a repetition, `DIM(depth)` (`search.cpp:774-779`). That is a per-thread fact stored in shared state.
2. `Pend` is one stack whose marks and `take_tail` follow the recursion nesting exactly (`search.hpp:341-406`;
   `search.cpp:1086,1362,1384-1401`). Conditional results (`cond` = ancestor depth) only mean something relative to the
   one path. Every thread needs its own path, PEND and conditional bookkeeping, plus a rule for sharing `DIM(j)` results.
3. BLOCCATA is **one bit** meaning "on the path" (`tt.hpp:130`; set `search.cpp:1087`, cleared `:1357`), not a count.
   Replacement skips it (`tt.cpp:386`). With two threads on the same node, the first exit unlocks it under the other.
4. `TTEntry` is a raw pointer that MID keeps across its whole recursion (`search.cpp:1011-1034` onwards). Another
   thread's insert can recycle the slot unless it is locked, and `grow()` moves it (re-pointing only the handles in `pins_`).
5. Exceptions are control flow: `Interrupt`, `Stall`, `LightStop` (`search.hpp:219-225`) unwind the one recursion.
   `search_root` then asserts path and PEND are empty and runs `closure` (`search.cpp:1473-1506`). Threads need
   cooperative cancellation and a join before closure, extraction, `resolved`, `check_invariants` and `drop_indizi`, which all
   assume exclusive access to the TT and the archive.

**B. Shared data without synchronisation**

6. TT fields are plain stores: `set_pn_dn` writes two `u64` (`tt.hpp:152-155`), state, flags and `md` are byte writes,
   and `reset` rewrites the key (`:162-167`). Torn reads are possible. Other plain members: `occupied_`, `age_clock_`,
   `ages_` (`tt.hpp:517-521,587`), `promoted_`/`huge_` (`tt.cpp:230-247`).
7. `TT::Pin`/`pins_` is a shared LIFO vector of stack addresses (`tt.hpp:281-292,590`). `grow()` (`tt.cpp:178-224`) rehashes
   and re-points across the whole table, so it needs a global barrier.
8. `FlatMap` growth invalidates every `NodeRecord*`/`PendElem*` (`flatmap.hpp:127,203`). `child_state` holds such a pointer
   (`search.cpp:771-814`), and `Pend::find` returns `&v_[i]`. `comp_id_`, `arch.size_` and `ext_hints_` are plain.
9. `SuccessorCache` slots are non-atomic multi-field writes (`successors.hpp:36-50`, when enabled).

**C. Global counters that are algorithmic signals, not just statistics.** Other threads would pollute every one.

10. `st.espansioni` drives table growth (`search.cpp:527`), periodic closure (`:570,1480`), the node's `lavoro` (`exp_before`
    `:1089`, `:1423`), which in turn drives TT replacement, and per-child tracking (`:1094,1340-1345`).
11. `st.ripetizioni` and `st.condizionali_created` deltas decide "this activation saw cyclic work" (`search.cpp:1160-1167`).
    `st.attivazioni` is the `max_attivazioni` cap (`:1007`). `st.profondita_max` is read by `release_retired_stack`.
12. `exp_used_`, `ex_used_`, `iter_total_` and `guard_count_` are plain and exact (`search.cpp:502-516,564-571`). The stall guard
    is reset by `progress()` (`search.hpp:543`).
13. The `Stats` counters incremented by the instance (`classificazioni`, `letture_database`, `instance_dama.cpp:307-388`).
    The DB timing sample is picked by `letture_database & 63` (`:366,408`).

**D. Per-session scratch that each thread must own**

14. `frames_` is a deque indexed by path length. MID keeps `Frame& fr` and the child arrays live across the recursive call
    (`search.hpp:560-587`; `search.cpp:1064,1106-1109`). Also `TTLocal` (`:1027`), `comp_scratch_` (`:1363`), `scratch_`,
    and the lab-option state (`rev_run_`, `tca_run_`, `diag_`, `track_`, `lemmas_seen_`, `ext_hint_hits_`, `live_child_before_`;
    `search.hpp:588-651`).
15. One `DamaInstance` per job, with member scratch written on every expansion: `gen_` (`instance_dama.cpp:677`), `batch_*`
    (`:680-682`), and the diagnostic leaf caches enabled by `DAMA_SOLVER_PROFILO_FOGLIE` (`:644-650`).

**E. Process-level**

16. Pause and continuation **fork from inside the search** (`SessionSuspender::pause`, `main.cpp:1037-1121`). Only the
    calling thread survives in the reporter, and a lock held by another thread (malloc) can deadlock the child.
    `PR_SET_PDEATHSIG` (`:1068`) is tied to the forking *thread*. The parent blocks in `read_line_fd`. All search
    threads must be quiesced at a deterministic point before the fork.
17. The service server forks one child per job (`main.cpp:1611-1652`). It must stay single-threaded at fork time.
18. Stack: everything runs on one pthread with a 1 GiB stack, because MID recursion goes to depth `max_profondita` 100000
    (`main.cpp:1725-1735`; `search.hpp:161`). `worker_stack`/`release_retired_stack` (`main.cpp:972,991-1014`) read the
    *calling* thread's RSP and `madvise` the pages below it. New search threads need large stacks as well.
19. Globals: `prof::g` (`prof.cpp:14`; `prof.hpp:58-81`; `PROF_SCOPE` sits in the hot path, active with `SOLVER_PROFILE`),
    `g_storage` (`tt.cpp:13-15`), `g_fsync_micros` (`common.cpp:131,150`), the static cache in `attach_libro`
    (`main.cpp:350`), the test hook state in `SessionSuspender::fault` (`main.cpp:1126`), and SIGCHLD self-pipe
    `g_chld_pipe` (`main.cpp:1267-1274`, server only). `getenv` is cached per session (`search.cpp:46,61`) but read on
    each growth (`:529`). Already safe: `executable_hash` (magic static, `output.cpp:32`), and `cpu_times()` uses
    `RUSAGE_SELF`, which sums all threads.
20. **Accounting hook**: `locate_expansion_counter` publishes **one** counter address (`output.cpp:24-29`). The manager reads
    that single `u64` through `/proc/pid/mem` before any kill (`manager/gestore/contabilita.py:141-158`). It finds
    reporters through `/proc/p/task/p/children` (`:55-60`), which lists only the children of the main thread, so a
    reporter forked from another thread would be missed.
21. Output: `DAMA_SOLVER_TRACE` lines per MID entry and exit (`search.cpp:1000-1002,1420-1422`), growth diagnostics
    (`:540`), `run_job` (`output.cpp:406,518`), protocol lines (`main.cpp:1042-1045,1221-1224,1348-1666`). The file
    descriptors are swapped with `dup2` on continuation (`:1178-1179`).

**F. Manager side: one job = one core**

22. Slots: `occupati()` = active + checks + run-ahead jobs (`principale.py:1251-1252`), compared with `processi`
    (`continuo.py:1281-1283`, `anticipo_catene.py:65`, `principale.py:1346-1351`). The job line (`argv_lavoro`,
    `principale.py:924-957`) has no thread option.
23. `consumo stima` clock: V = expansions added, "a computer with one core per job" (`continuo.py:297-304`;
    `docs/worklog/MANAGER_STALL.md` §2.1). Any core-aware clock must remain a function of the log.
24. `libero` forbids a second job on a node with a job in flight (`continuo.py:709-712`). The only exception is
    `--speculazione si`, which is off.
25. Memory model: one table T(B)+R(B) per job (`principale.py:1259-1314`), the reporter's copy-on-write charged as ×2
    table (`COPIA_RELATORE`, `continuo.py:1108-1143`), and PSS per modelled pid (`memoria.py:154-192`). Threads share a pid,
    which is fine.
26. Measurement: idle slots = P − (jobs + checks) (`manager/bench/analizza.py:340`). Per-job wall/user/sys assumes CPU ≈ wall.
    With threads, user time is summed across threads (rusage), so CPU-based idle (§7) stays correct and slot-based idle
    does not.

## 3. How the manager uses jobs today, and where work is lost

- **Two loops** (`continuo.py:8-33`; `docs/worklog/MANAGER_FOR_THE_PILOT.md` §4.1):
  - the logical machine `avanza` (`continuo.py:873-918`) consumes results in a fixed sequence and decides one step at a
    time (`decidi` `:815-838`, `applica_passo` `:840-871`) while the window (`finestra`) has room;
  - the physical loop `passo_fisico` (`:1272-1296`) adopts run-ahead jobs, launches checks, starts run-ahead chains
    and launches decided jobs, gated only by free slots and memory admission.
- **Frontier**: `politica.seleziona` takes the most-proving open leaf that is `libero` (`continuo.py:709-712`). Each `LAVORO`
  is one process in one slot (`principale.py:1022-1046`).
- **Budgets and cap**: `decidi_foglia` (`continuo.py:582-639`). The first budget is B0, or ≥ 2× what the parent spent below the
  node (`:453`). After an IGNOTO (unknown) result the budget is multiplied by `crescita`, up to `budget_max` (`:611`).
  At the cap the node is split (`:603-606`), unless `oltre_il_tetto` (`:662-681`) applies: the node is converging, or with
  `--dividi utile` fewer than 2 children are open. With `--dividi utile` a single-move node can then grow without bound
  (`:607-609`).
- **Split** (`dividi`, `continuo.py:535-557`; `--linea dividi` `:559-580`) adds every successor as a NODO. In fixed sequence
  the split comes only after the node's last attempt is consumed, so **it never kills a decided job**. What it throws
  away:
  1. the node's search state: the at-cap job is the chain's last (`--resoconto finale`, `principale.py:936-943`). It
     reports and exits, and its table dies with it. Any paused session of the node becomes useless (`motivo_inutile`
     `:1022-1045`) and is abandoned (`gestisci_sessioni` `:1085-1086`, `esecutore.py:468-476`). Children start with
     **empty tables** and inherit only estimates and budgets (`--eredita si`, off, would pass a closed archive).
  2. run-ahead chains of nodes that became useless: they run to their chain end and are discarded at adoption
     (`anticipo_catene.py:75-83`). They are killed only with `--ferma-anticipi si`.
  3. in `sequenza libera` only: `annulla_inutili` SIGKILLs decided jobs on unreachable nodes (`continuo.py:920-951`).
- **Run-ahead** (`anticipo_catene.py`): `successivo` (`:24-57`) builds the next job of a paused IGNOTO session's chain (same
  node, budget ×g) and launches it before it is decided. It is **adopted only if its id equals a decided job's id**
  (`adotta` `:75-83`; ids are SHA-256 of node, goal, mode, budget, attempt, lemmas, table, inheritance:
  `principale.py:83-95`).
- **Moving cores between targets** (not in main): `esegui --tetto FILE` moves worker slots between concurrent targets at
  run time. Branch `sol/alternative`, `docs/worklog/CORE_RESERVE.md`. It is a physical choice: jobs and certificates are unchanged.
  Measured on 37081/37084/37092, it is still +11–14% assigned core-seconds per close against the serial run, so it is
  recommended off. It moves whole jobs, never cores *into* a job.
- **Waste measured**:
  - **Splitting nodes with jobs in flight** (`--alternative riserva`, job 37014, code not in tree): on L20_4_B,
    **8.53·10⁹ expansions, of which 7.94·10⁹ were discarded run-ahead**, and no close in 12 minutes. The reference closes in about
    130 s (`docs/worklog/MANAGER_STALL.md:314-331`). Reason: dividing a node makes its running chain useless.
  - **Sequential chain**: on L20_4_B (36983, cpu02) the longest chain in the proof alone is **68.5 s CPU for 35.3 M
    expansions, out of 130.7 s wall**; 1.311 of 1.435 G expansions are alternatives of X. On AW_23_24_35 the same
    estimate is 328 s out of 5149 s, and 15.3 G expansions come before splits. Source: worktree
    `<home>\dama-sol-alternative`, `docs/worklog/ALTERNATIVES_OF_X.md:77-104` (read-only, branch `sol/alternative`).
  - **Idle cores inside a target**: 25–71% of slots are idle on the ladder and pilots at 28 workers. Examples:
    - 37073: L20 26–32%, SAB_21_22_117 57%, P16_1B 71%, AW 26%.
    - 37061 pilot: 12–22% on long runs, 80–96% on small ones.
    - 37070: 72–87% of cores used even when no target has finished (`dama-sol-campagna` `docs/CAMPAIGN.md` §15.2).
  - **Splitting can also lose a close**: the 37070 "gradini" (step-up) variant spent 6.1·10¹⁰ expansions on AW_21_22_35
    without closing, against 5.9·10¹⁰ to close in the single variant (CAMPAIGN §17.1).

## 4. What stays fixed

1. **Trusted base untouched**: `verify/`, `egdb_raw/`, `core/`, `docs/REGOLE.md`.
2. **Every result is checked by a certificate accepted by the unmodified verifier** (`dama_verify cert`, format
   `docs/CERTIFICATE_SPEC.md`). Correctness never depends on order or timing. The manager runs the check (`minipilota.py:53-80`
   checks the root in a folder holding only its closure).
3. **New behaviour off by default.** When off, it must be **byte-for-byte identical to today**: job lists
   (`decisioni.txt.gz`), CONFIG, and certificates. Precedent: every manager option is a CONFIG field that is off by default, and
   CONFIG v1–v8 files are written byte for byte as before (`docs/worklog/MANAGER_STALL.md` §2).
4. **Certificate formats** (`docs/CERTIFICATE_SPEC.md`) do not change.

## 5. The one negotiable constraint: repeatability

Today, verdicts, decided jobs and certificates do not depend on load. The worker is a deterministic function of its
`LAVORO` line, because budgets count expansions: `docs/SOLVER.md:422-427` (§3.11), and the CTest `robustezza`
(`solver/tests/test_robustezza.py:102-118`) and `contatori_benchmark` enforce it. The manager's sequence is a function of
CONFIG and worker results (`docs/worklog/MANAGER_FOR_THE_PILOT.md` §4.2; `docs/worklog/MANAGER_STALL.md` §5). With several threads
in one job, a budget-limited job can end differently from run to run. These places rely on repeatability:

| Where | file:line | What breaks |
|---|---|---|
| Restart after SIGKILL | `continuo.py:157-191` (jobs without ESITO re-run, c restored from the last `PASSO`, `consumo stima` heap rebuilt); `principale.py:1237-1249` | A re-run job may give another ESITO or `figli.txt`, so later decisions diverge. The result stays sound (certificates are checked), but "resumed run = run from scratch" is lost. Note: `figli.txt`, which drives decisions, is not hash-bound in the log; ESITO binds only `esito.txt` (`principale.py:1154`; `continuo.py:211-230`). |
| Snapshots | `istantanea.py:1-30`; `continuo.py:193-200` ("a finished job's data never changes") | Holds per job. It must stay true once a result is consumed. |
| Run-ahead adoption | `anticipo_catene.py:75-83`; `continuo.py:1291` (a `lavori/<id>` folder already in place is taken as the result, M4) | A result computed ahead stands in for the decided job's result. That is legitimate only if they are identical, or if the protocol is redefined as "any valid result of this id". |
| Session continuation | `docs/worklog/JOB_CONTINUATION.md:273-292`; `esecutore.py:285-296,448-466` (a refused or lost session silently re-runs from scratch); CTest `continuazione` (645 attempts identical file by file, job 36652) | Abandoning a session for memory, count or randomness would change results. |
| Two managers (M6) | `principale.py:1052-1058`; `manager/README.md:347` | An excluded manager's `lavori/<id>` may differ from the one logged. |
| Re-run of a lost certificate | `continuo.py:613` | The re-run may fail to re-prove. |
| Pilot reproduction and merge validation | `docs/worklog/MANAGER_STALL.md:107-114` (36982 reproduces 217 decisions of 36947), `:186-188` (1720 decisions of 36983 = first 1720 of 37016); `docs/worklog/SINGLE_CHAIN.md:403-408` (identical counters validate a merge); `docs/worklog/ALTERNATIVES_OF_X.md` (variants with options off compared by identical lists) | Diagnosis by replay and code-merge validation stop working for jobs with threads on. |
| Byte-for-byte tests | manager: `test_interruzioni.py:353` (P=2 vs P=1, random SIGKILLs), `test_continuo.py:150-177`, `test_continuazione.py:166-253`, `test_blocco.py:270-283`, `test_spreco_contabilita.py:22`, `test_invarianti.py` M4/M6 (helper `comune.py:260-266`); solver: `test_robustezza`, `test_contatori_benchmark` (frozen SHA of certificates), `test_raccomandate`, `test_continuazione`, `test_resoconto_leggero`, `test_libro`, `test_lab2` | These must keep passing with threads off. With threads on they need an outcome-only mode. |
| Metrics | `bench/analizza.py:197-210` (`rifatte += min(e_prev, esp)` assumes a bigger fresh attempt replays the prefix) | "Redone" becomes an approximation. |

Precedents for giving up repeatability:

- `--sequenza libera` (`docs/worklog/MANAGER_STALL.md` §5): same outcome, possibly another certificate; only outcome tests apply
  (`manager/README.md:441-443`).
- `--max-secondi` / `--secondi-lavoro`: already flagged as machine-dependent (`manager/README.md:172-174`).

The 37070 cross-check is what repeatability buys today: 6 targets with identical root certificates and expansions at
7, 14 and 28 workers (CAMPAIGN §17.1, `confronto.json`).

## 6. Our choices, not constraints

All of these were chosen for simplicity and repeatability. None is a requirement, and all can be changed:

- the worker has one thread;
- each job has a private table (the service server already *lends* one table to successive jobs, `tt.cpp:87-102`);
- parallelism exists only between jobs (one job = one slot = one core);
- the split-and-restart mechanism (`dividi`) and the empty tables of the children;
- one core per job in the manager's clock (`consumo stima`), memory model and slot accounting;
- the paused-process sessions (fork-based reporter).

## 7. The measurement

For each run, as shares of the allocated core-time C = P × wall, adding up to 1:

| Quota | How it is obtained today | Status |
|---|---|---|
| (1) **idle** (*ferma*) | 1 − (worker user+sys + checker user+sys) / C. Worker CPU = user+sys of every trace `fine` event (rusage, which sums threads), plus an estimate for jobs killed without `fine`. Checker CPU comes from `verifiche` in `riassunto.json`. The slot-based `programmazione.frazione_libera` (`analizza.py:312-394`) is reported alongside. | **Measurable**. Manager CPU is not traced and counts as idle. Killed jobs have no rusage, so their CPU is estimated from their expansions. |
| (2) **duplicated** (*duplicata*, positions searched more than once) | Nothing records positions across jobs. Proxies: `continuazione.espansioni_rifatte` (replayed prefix of restarted chains, valid only under determinism); `prima_divisione` (work on nodes later split, implicitly redone by children); `bench/condivisione.py` (offline estimate of what sharing would save). | **Not measurable today.** Needed: each worker exports the set of expanded keys (or a sketch: HyperLogLog, or a sample by key hash mod M), plus a merge over the jobs of a run. With threads, the same sketch per thread. |
| (3) **discarded** (*scartata*) | `DAMA_GESTORE_CONTABILITA=1` + `manager/bench/lavoro_sprecato.py` (`docs/worklog/WASTED_WORK.md`): categories `anticipo_scartato` + `prima_divisione`. Every physical expansion falls in exactly one category; killed jobs are read through `/proc/pid/mem`. | **Measurable** when `contabilita_completa` is true. Not for `sequenza libera` kills (`continuo.py:945`). |
| (4) **final proof** (*prova finale*) | Categories `prova_finale` + `ignoto_prova_superato`, by **execution segment**: jobs whose certificate is in the root closure (`lavoro_sprecato.py:99-126`). | **Measurable as attribution.** It does not count positions actually in the certificate (`WASTED_WORK.md:166-170`). |
| rest | `alternative_x` + `chiuso_da_altro_lavoro` + `altro` | Measurable. |
| wall, core-seconds | `meta.wall`, P × wall, CPU sum | Measurable. Wall time is valid only on an empty node. |

The worker CPU is split among (3), (4) and the rest in proportion to expansions. This assumes the same CPU per expansion
in every category (stated in `riassumi.py`).

**Not measurable today**, besides (2):

- per-thread CPU and idle time inside a job (needed once a job has threads: a thread waiting on a lock is CPU-idle but
  inside rusage only if spinning);
- manager CPU;
- more than one `esegui` per trace (`lavoro_sprecato.py:205-206`).

With threads, the slot model of `analizza.py:340` stops meaning "cores": use the CPU-based idle quota.

**Tool** (`tools/parallela/`):

- `misura_lente.sh` runs today's manager in the recommended configuration on a plan of (target × cores × cap). That is
  `docs/worklog/SINGLE_CHAIN.md` §5 + `--consumo stima --linea dividi`, i.e. `docs/worklog/MANAGER_STALL.md` §6, with accounting on,
  `--memoria-gb` ≈ 5.7 GB per slot (minimum 12), and logical width by default (`crea --processi N --finestra 6N`, as the
  "7 logici" runs of `ALTERNATIVES_OF_X.md`).
- `riassumi.py` turns any set of minipilota outputs into the table:
  `corsa, bersaglio, P, larghezza, soli, esito, certificato, parete_s, core_s, cpu_s, espansioni_M, ferma, verifica, prova, scartata, resto, duplicata (n.m.), rifatte, slot_liberi, carico0, opzioni_extra`.
- To rerun on the new code, use the same plan and the same list, and pass the new options in `PARALLELA_LAVORATORE_EXTRA`,
  `PARALLELA_ESEGUI_EXTRA` and `PARALLELA_CREA_EXTRA` (empty means today). The header of `misura_lente.sh` has the
  usage. For a run with threads inside a job, P stays the cores given to the run, and the manager option that sets
  threads per job goes in the extra variables.

Applied to existing runs (`riassumi.py` on 37073 and 37061):

| target | P | wall s | CPU core-s (of which estimated) | idle | proof | discarded | rest | slot idle |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_4_B (37073 B) | 28 | 129 | 2 503 (301) | 30.7% | 3.3% | 0.1% | 63.7% | 25.8% |
| SAB_21_22_117 (37073 B) | 28 | 1 267 | 15 085 (1 477) | 57.5% | 1.2% | 16.3% | 24.7% | 57.6% |
| AW_23_24_35 (37073 B, shared node) | 28 | 5 715 | 117 807 (2 900) | 26.4% | 2.0% | 34.7% | 36.5% | 25.6% |
| SAB_21_22_061 (37061, accounting off) | 28 | 4 683 | 102 670 (–) | 21.7% | – | – | – | 19.5% |

Reading: with today's manager only 1–3% of the core-time is spent in the jobs that produce the proof; the rest is idle
cores, discarded run-ahead or pre-split work, and alternatives of X (which the user accepts as contributing to finding the
closing move). The "100% useful" target has to say which of these it counts as useful.

**Worker CPU, how it is counted.** `riassumi.py` sums user+sys of *every* trace `fine` event. The `lavori` block of
`riassunto.json` (`analizza.py`) leaves run-ahead jobs out, so it undercounts: 2 202 instead of 2 503 core-s on L20.
For jobs killed without a `fine` (run end, stopped run-ahead), it adds their physical expansions times the CPU per
expansion of the finished jobs. This is the `cpu_stimata_s` column, available only with accounting on. The table written inside the reference job already uses this version.

**Local check of the tool** (laptop, WSL, 2–8 DB, `piano_locale.txt` on `manager/bench/minipilota.txt` targets m1 at 2
and 1 cores and s1 at 1 core, caps 3–4 min). All three runs went through crea → esegui → cap → check → accounting →
table. None closed within its cap. Idle came out at 67–83%: on WSL the jobs wait on the database under `/mnt/c`
(wall 17.8 s for 3.5 s of CPU in one job), so that is real I/O wait and not an artefact of the tool.

## 8. Reference measurements

| Target | Cores | Result | Where |
|---|---|---|---|
| L20_4_B | 28 | 129–132 s, 1.42 G expansions, VALIDO; longest chain 68.5 s CPU | 37073 `dama-sol-alternative/_cluster/gestore7b/37073/L20_4_B-{A,B,O,X}`; 36983 / 36993 (cpu02, `ALTERNATIVES_OF_X.md`) |
| SAB_21_22_117 | 28 | 21.3 min, 8.9·10⁹ (37061, cpu05 empty); 1 267 s, 9.86·10⁹ (37073 B) | `dama-uscite/_cluster/uscite/37061/SAB_21_22_117`; 37073 as above |
| SAB_21_22_061 | 28 | 78.1 min, 6.7·10¹⁰, VALIDO | 37061 (`BOOK_EXITS.md` §11.2 on branch `libro/uscite`, worktree `<home>\dama-uscite`) |
| AW_23_24_35 | 28 | 85.8 min (36983, cpu02, load 0.7: 5 149 s); 5 715 s B / 5 833 s A in 37073 (shared node, counts only: 69.9 G) | `docs/worklog/MANAGER_STALL.md` §2.3; 37073 |
| GAB_21_22_10 = AB_21_22_10 | 28 | 114.7 min, 8.9·10¹⁰ (37061); 6 878 s B (37073) | 37061, 37073 |
| SAB_19_20_105, SAB_21_22_178, SAW_23_24_017 | 28 | **open at 200 min** (> 1.8·10¹¹ each; SAW_23_24_017 open at 12 003 s in 37016) | 37061 §11.1, §11.3; `ALTERNATIVES_OF_X.md` |
| 8 campaign targets (AW_19_20_26 … AW_19_20_28) | 7 / 14 / 28 | "gradini" (steps) vs one target per job; same certificates at 7/14/28; idle 47% / 27% / 28% | `<home>\dama-sol-campagna\_cluster\campagna2\37070`, `docs/CAMPAIGN.md` §15.2, §17.1 (branch `sol/campagna`) |
| SAB_21_22_117, SAB_21_22_061 | 7 logical (4 runs share 28 cores) | **running** (37096, `gestore7`, variants B and A) | `dama-sol-alternative/_cluster/gestore7/37096` (retrieve with `sol_ritira.sh gestore7 37096` from that worktree) |
| SAB_21_22_117, SAB_21_22_061, AW, AB | 28, Kingsrow variants | **running** (37099, `gestore7b`) | `dama-sol-alternative/_cluster/gestore7b/37099` |

**Positions and target lists** are outside git and read-only:

- `<home>\dama-sol-alternative\manager\bench\_privati\` (`l20.txt`, `gestore7_duri.txt`, `blocco.txt`);
- `<home>\dama-uscite\tools\libro\_carico_uscite\pilota_nuovo.txt` (pilot queue of 37061, 50 targets);
- the union used here: `tools/parallela/_privati/bersagli.txt`, ignored by `tools/parallela/.gitignore` and copied to the cluster with `tools`.

### 8.1 Missing references and the job launched for them

Combinations of target × cores still missing at 4b6c398's manager configuration:

- **1 core**: all. Only L20_4_B and SAB_21_22_117 are feasible: SAB_21_22_061 and AW need about 30 h of CPU each, and
  AB about 40 h.
- **7**: L20_4_B and AW (SAB_21_22_117 and SAB_21_22_061 are covered by 37096, packed).
- **14**: all.
- **28**: covered.

Job `parallela` (one job, 28 cores, plan `tools/parallela/piano_riferimenti.txt`):

| Phase | Lanes | Runs (cap) | Wall time |
|---|---|---|---|
| 1 | 1 | L20_4_B at 28 (30 min), 14 (40), 7 (60) | valid (alone) |
| 2 | 1 | SAB_21_22_117 at 14 (120) | valid |
| 3 | 4 (14 + 7 + 1 + 1 = 23 cores) | AW_23_24_35 at 14 (420) then SAB_21_22_061 at 14 (360); AW_23_24_35 at 7 (720); L20_4_B at 1 (240); SAB_21_22_117 at 1 (720) | **indicative only**; CPU and expansions valid |
| 4 | 1 | SAB_21_22_117 at 7 (180) | valid, if time remains |

Each run is cut so that the job ends `PARALLELA_MARGINE_MIN` (15) minutes before its walltime.

**Launched**: job 37101 (commit `0e27833`) stopped after one minute. Its build needs `docs/REGOLE.md`, and `docs`
had not been copied. The script now exits with an explicit message when that happens.
Relaunched as job **37102.\<login-node>** (`sol-parallela`, 28 cores, 1 200 min, 190 GB), from commit **`b4397bf`** on
`astra/parallela`. `solver manager core egdb egdb_raw verify` were clean, identical to main `4b6c398`, so the references
measure today's code. Commands:

```sh
SOL_FULLDB=1 scripts/cluster/sol_lungo.sh parallela 28 1200 190 tools/parallela/lavoro_riferimenti.sh     solver manager core egdb egdb_raw verify docs tools
scripts/cluster/sol_ritira.sh parallela 37102        # retrieve, also partial
python3 -I -B tools/parallela/riassumi.py _cluster/parallela/37102/corse --md _cluster/parallela/37102/tabella2.md
```

Expected duration: phases 1–2 under an hour. Phase 3 is set by AW at 7 cores and by the 14-core lane (AW, then
SAB_21_22_061), several hours. Phase 4 only if time remains. Hard limit 20 h.

## 9. Build and test

**WSL** (path `<home>/dama-astra`; build folders `~/dama-build/astra-*`; always `nice -n 19`):

```sh
S=<home>/dama-astra; B=~/dama-build
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do d=${p%%:*}; t=${p##*:}
  nice -n 19 cmake -S $S/$d -B $B/astra-$d -G Ninja -DCMAKE_BUILD_TYPE=Release
  nice -n 19 cmake --build $B/astra-$d -j2 --target $t; done
# solver suite (CTest; DB tests skip with exit 77 without DAMA_EGDB_DIR)
DAMA_SOLVER_BUILD=$B/astra-solver DAMA_VERIFY_BUILD=$B/astra-verify \
DAMA_EGDB_DIR="<repo>/third_party/kingsrow_italian/db_2_8/dati/app" \
  nice -n 19 $S/solver/tests/run_all.sh            # or: -R 'selftest|continuazione'
# manager suite (builds its own snapshot binaries from HEAD into ~/dama-build/manager-*)
nice -n 19 $S/manager/tests/run_all.sh [grafi reali ... blocco]
```

- **Quick net**: `manager/tests/quick_review.sh`; `manager/tests/blocco_locale.sh <mode> <tests…>`.
- **Full net on the cluster**: `manager/bench/cluster/gestore6_04_rete.sh` (`docs/worklog/MANAGER_STALL.md:477-486`).
- **Solver CTest suites** (`solver/CMakeLists.txt`): `selftest`, `figli_generatore`, `grafi_*`, `differenziale`,
  `robustezza`, `reali_V`, `classifica_database`, `lettori_*`, `ablazione_A`, `contatori_benchmark`, `raccomandate`,
  `lavoratore`, `continuazione`, `resoconto_leggero`, `lab2`, `tabella_review`, `libro`.

**Sanitizers.** The CMake files have no sanitizer option. They are passed as flags:

- **ASan+UBSan**: `-DCMAKE_CXX_FLAGS_RELEASE='-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer'`. Used in
  `solver/cluster_jobs/lav2_02_correttezza.sh:39-42` (`ASAN_OPTIONS=detect_leaks=0`, `ctest -R '^(selftest|continuazione)$'`),
  `manager/bench/cluster/gestore5_04_rete.sh:23` (needs `-fno-pie`, see `docs/worklog/WORKER_REVIEW.md:566-580`) and
  `manager/bench/asan_libro.py`.
- **TSan**: result in §9.1. `-pthread` is already linked (`find_package(Threads)`). The solver already runs on a second
  pthread with a 1 GiB stack.

### 9.1 TSan on today's suite

- **Build**: works. `-O1 -g -fsanitize=thread -fno-omit-frame-pointer` goes into `CMAKE_C_FLAGS_RELEASE` and
  `CMAKE_CXX_FLAGS_RELEASE`, with `-fsanitize=thread` in `CMAKE_EXE_LINKER_FLAGS`, over the whole solver tree
  (`core`, `egdb`, `egdb_raw` included). GCC 15.2 under WSL builds all 47 targets with no change to the sources.
  Script: build folder `~/dama-build/astra-tsan`, verifier `~/dama-build/astra-verify`.
- **Run** (laptop, WSL, 2–8 DB, `TSAN_OPTIONS="halt_on_error=0 exitcode=66 log_path=…"`,
  `ctest -j2 --timeout 3600 -R '^(selftest|continuazione|lavoratore|robustezza)$'`):
  - `selftest` **passes** in 4.3 s with no report;
  - final result: `selftest` **passed** (4.3 s), `continuazione` **passed** (3 077 s), `robustezza` **passed** (7 059 s);
    `lavoratore` **timed out** at the 3 600 s limit (slowness, not a failure: no report);
  - **zero TSan reports** in the whole run.
  - Under TSan these suites are slow: the 1 GiB stack, fork, and the large `PROT_NONE` reservations of the table all
    work, but each job is several times slower.
- **Advice**:
  - run TSan on the cluster, not the laptop: a 28-core job with `ctest -j8` and the same flags;
  - for a threaded solver, add a dedicated stress test (many threads, small table, forced growth and pauses) instead of
    relying on the existing single-threaded suites, which can only show that the instrumentation itself does not break
    them.
  - TSan does not understand `fork()` from a multithreaded process. Pauses (§2 E.16) must quiesce the threads first,
    otherwise TSan reports will be noise as well as real deadlock risks.

**Cluster.** Scripts in `scripts/cluster/` (run from Git Bash at the worktree root; job scripts must be **LF**):

- `sol_job.sh <tag> <ncpus ≤28> <min ≤120> <mem_gb ≤200> <script> <folders…>` submits and waits;
- `sol_lungo.sh` takes the same arguments with up to 1800 min and does not wait;
- `sol_ritira.sh <tag> <id>` retrieves results (also partial ones) into `_cluster/<tag>/<id>/`.

Rules and environment:

- queue `cpu` only; one job per tag; results under `/work/<user>/dama/sol/<tag>`; `/work` has a 50 GB quota
  shared by the project;
- put big files in `$SCRATCH`, the node-local disk that is wiped at job end;
- `SOL_FULLDB=1` picks the freest node with the full 2–10 DB (cpu02–cpu05; `DAMA_EGDB_FULL`); `SOL_HOST=cpuNN` forces a node;
- nodes have 112 hardware threads, i.e. 56 physical cores on 2 sockets, and 503 GB;
- at most 4 running jobs per user; do not touch the same user's unrelated jobs or the `gpu` queue; nothing in `/home`;
- wall times are only meaningful on a node with no other job: the load is written in `job.log`.

## 10. Status of this branch

- `docs/worklog/PARALLEL_SEARCH_BRIEF.md` (this file) and `tools/parallela/`. Nothing outside these paths was changed.
- `tools/parallela/_privati/bersagli.txt` is not in git. It is copied to the cluster with `tools`.
- Reference job **37102 finished** (cpu03, 18 November 13:03 to 19:03). **All 10 runs: NON_PERDE, certificate VALIDO.**
  Every run used logical width, i.e. `crea --processi N --finestra 6N`. Wall times are valid only where `soli` = 1;
  in phase 3, 23 cores were shared. Table from `riassumi.py _cluster/parallela/37102/corse`. The files are in
  `_cluster/parallela/37102/`, which is outside git.

| target | cores | alone | wall s | CPU core-s | expansions M | idle | proof | discarded | rest |
|---|---:|:-:|---:|---:|---:|---:|---:|---:|---:|
| L20_4_B | 28 | yes | 129.7 | 2 526 | 1 423 | 30.5% | 3.3% | 1.6% | 62.4% |
| L20_4_B | 14 | yes | 292.6 | 3 403 | 1 987 | 16.9% | 2.8% | 12.9% | 65.4% |
| L20_4_B | 7 | yes | 594.8 | 3 451 | 2 244 | 17.1% | 2.5% | 24.5% | 54.3% |
| L20_4_B | 1 | no | 3 983 | 3 948 | 2 564 | 0.9% | 2.6% | 74.0% | 21.5% |
| SAB_21_22_117 | 14 | yes | 1 722 | 14 894 | 10 065 | 38.2% | 1.6% | 23.5% | 36.0% |
| SAB_21_22_117 | 7 | yes | 2 902 | 15 226 | 10 987 | 25.0% | 1.8% | 29.5% | 42.9% |
| SAB_21_22_117 | 1 | no | 12 338 | 12 301 | 9 375 | 0.3% | 2.9% | 65.3% | 31.2% |
| SAB_21_22_061 | 14 | no | 6 980 | 81 631 | 55 952 | 16.5% | 0.9% | 30.8% | 51.3% |
| AW_23_24_35 | 14 | no | 7 272 | 80 427 | 53 649 | 21.0% | 2.9% | 43.6% | 32.1% |
| AW_23_24_35 | 7 | no | 8 895 | 50 912 | 34 029 | 18.2% | 4.8% | 41.2% | 35.2% |

  How to read it. Wall times at 28 cores come from earlier runs:
  - SAB_21_22_117 1 267–1 280 s (37061, 37073);
  - SAB_21_22_061 4 686 s (37061);
  - AW_23_24_35 5 149 s (36983).
  1. **Speedup is far from linear.** Going 7 → 28 cores (4×) cuts the wall time of L20_4_B by 4.6× but of
     SAB_21_22_117 by only 2.3×. On SAB_21_22_117, 1 → 28 cores gives 9.7×.
  2. **Total work barely changes with the number of cores**, but it moves between categories:
     - L20_4_B: 2 526–3 948 core-s;
     - SAB_21_22_117: 12 300–15 200 core-s.
     With fewer cores, idle time falls and "discarded" grows.
  3. **At 1 core, "discarded" is 65–74%.** With a single slot, run-ahead jobs take the core and are then thrown away.
     A threaded design that gives one job several cores should be compared with these rows, not only with the
     28-core rows.
  4. The **proof** share stays at 1–5% at every core count.
  5. AW at 7 cores used **37% fewer core-seconds** than at 14 (50 912 against 80 427). Both were packed, so this is
     a count, not a time.
