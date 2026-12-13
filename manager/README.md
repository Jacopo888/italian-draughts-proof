# manager/ — proof manager (`docs/SOLVER.md` section 11; `docs/worklog/MANAGER_FOR_THE_PILOT.md`)

Splits a goal "X does not lose from position p" (G_X, `docs/DESIGN.md` 2.2) into
jobs for the worker `dama_solver risolvi`, collects and checks their
certificates, and composes a certificate of the root that `dama_verify cert`
accepts. It survives being killed at any moment and restarted. It is **not
trusted** (DESIGN 2.4): its only product that counts is a certificate accepted by
the checker; every certificate it relies on has been accepted by
`dama_verify cert` first (M1).

Python 3, standard library only (DESIGN 4.1: Python for tools), Linux (WSL /
cluster): `fcntl.flock`, `fsync`, `prctl(PR_SET_PDEATHSIG)`.

Two policies share the state folder, the invariants, the workers, the checker
and the composition (`crea --politica`):

- `onde` (default): the minimal manager of SOLVER 11.3 — waves, attempts
  B0·2^(t−1), split by depth after R attempts.
- `pn`: the manager for the pilot (`docs/worklog/MANAGER_FOR_THE_PILOT.md`,
  `gestore/continuo.py`, `gestore/politica.py`) — proof/disproof numbers over
  the upper graph from the workers' own numbers (`figli.txt`), most-proving
  node with flags for the jobs in flight, budgets grown on the chosen node up to
  `--budget-max` then a split whose children start from the parent's per-child
  work, children certificates of earlier attempts passed as lemmas; no waves
  (a window of L decided-but-unconsumed jobs; `sequenza fissa`: the same jobs
  and root certificate whatever P, timing and interruptions).

Both can use packs of finished job folders, final pruning, snapshots with log
compaction and the export of the durable part. A PBS executor is not here (the
pilot runs the manager and its workers inside one cluster job per node).

## Usage

```sh
P="<repo>"
G="python3 -I -B $P/manager/dama_gestore.py"
$G crea   <state> --obiettivo W|B (--fen <FEN> | --grafo <file> --radice <id>)
                  [--db kingsrow2 <dir> --egdb-tool <egdb_tool> | --db finta <file>] [--ablazione k]
                  [--modo indizi|certo] [--profondita D] [--budget B0] [--tentativi R]
                  [--processi P] [--max-nodi N] [--max-interruzioni K] [--secondi-lavoro S]
                  [--opzioni-lavoratore "<extra dama_solver options>"]
                  --verificatore <dama_verify> --risolutore <dama_solver>
                  [--politica onde|pn] [--sequenza fissa|libera] [--finestra L] [--crescita g]
                  [--budget-max Bmax] [--lemmi si|no] [--speculazione si|no]          # pn only
                  [--continuazione si|no] [--catena H]                                 # pn only
$G esegui <state> [--processi P]    # run or resume; exit 0 root solved, 4 IGNOTO,
                                    # 5 another manager / newer generation, 6 alarm, 2 usage, 3 internal
       [--esecutore processo|servizio] [--verifica parallela|seriale] [--figli grafo|tutti] [--traccia FILE]
       [--pacchi si|no] [--istantanea N] [--controllo-completo] [--compatta si|no] [--memoria-gb G]
       [--sessioni N] [--tetto FILE]  # pn, sequenza fissa: workers and memory read from FILE while
                                    # running (docs/worklog/CORE_RESERVE.md); FILE.domanda is the reply
$G stato  <state> [--foglie]        # progress, read-only, also while a manager runs
$G compatta <state>                 # solved folder pruned to the closure of the root certificate
$G esporta <state> <dest> [--pacchi]  # copy of the durable part (log, snapshots, certificates)
```

Policy pn (CONFIG version 2): `--finestra` L (default 2·P of `crea`) jobs may be
decided and not yet consumed; `--crescita` g (2) is the budget factor between
attempts of a node; `--budget-max` (default B0·2^(R−1), the minimal manager's
last attempt) is the largest job, beyond which the node is split; `--lemmi si`
(default) passes the children certificates of a node's earlier attempts to its
next one as lemmas (the lemma file's hash is part of the job id, C6);
`--sequenza libera` consumes results on arrival (same outcome, the certificate
may differ) and cancels jobs whose node became useless; `--speculazione si`
splits a node whose job is in flight when nothing else is free (off).

Continuation (`docs/worklog/JOB_CONTINUATION.md`, CONFIG version 3, pn only):
`crea --continuazione si [--catena H]` makes the attempts of a node *chains*: the
first job of a chain gets a table budget Bt = H·b (b its budget; H = 0, the
default, means Bt = `budget-max`; at most `budget-max`), passed to the worker as
`--espansioni-tabella Bt`; the next attempt, while its budget fits in Bt, is the
same job with a larger budget (same lemmas, same Bt) and its LAVORO line names
the job it continues (fields 7 and 8: `<Bt> <previous|->`; Bt is part of the id).
`esegui --esecutore servizio --sessioni N` then runs such jobs as `sessione`
requests: a job that ends at its budget stays paused, and the next job of its
chain continues it instead of starting again. A continued job gives the files of
the job run from the start, so `--sessioni` (like `--processi`) never changes the
jobs, the facts or the root certificate; a lost session (crash, abandon, server
restart) only means running the job from the start. At most N sessions are kept;
those no job will continue are abandoned at once, and with `--memoria-gb` the
paused sessions count with their measured memory and the least promising (rank
of their node in the selection order) are abandoned to make room.
Physical execution only (docs/worklog/MANAGER_REVIEW.md, same decided jobs, measured):
`--gestione-sessioni costo` starts decided continuations of live sessions first and
abandons first the sessions with the least work to redo per resident byte;
`--anticipa si` with policy pn, sequenza fissa and sessions runs a paused attempt on
to the next budget of its chain before that LAVORO is decided (no log line, no fact;
adopted only by an identical LAVORO, discarded otherwise) and opens a new chain only
if the memory of its final budget is free.  Recommended together.
With the worker's growing table (`--tabella-crescente N` in `--opzioni-lavoratore`) the
admission model follows the table's doubling instead of the chain's table budget, and what
the model does not count (manager, fork server, checks) is measured on the manager's
process tree and added (docs/worklog/SINGLE_CHAIN.md).  `crea --catena-unica si` (CONFIG version 6)
keeps one chain per node beyond `--budget-max`: provided and tested, measured worse at full
frontier, not recommended (docs/worklog/SINGLE_CHAIN.md 2.7).

Experimental, off by default (`docs/worklog/WASTED_WORK.md`): `crea --ferma-anticipi si`
(CONFIG 7, pn with continuation) stops a run-ahead job not yet decided when its node
is no longer reachable through the undecided proof graph. It also drops an unreachable
paused session unless a decided continuation needs it. A decided job keeps running:
its result remains part of the fixed logical sequence. This changes only physical work.

CONFIG version 8 (`docs/worklog/MANAGER_STALL.md`), each off by default, written only when on:
`crea --consumo stima` (pn, sequenza fissa) consumes results in the order of an estimated
finishing time fixed at decision (finish of the job consumed last + the expansions the job
adds), still a function of the log: same jobs and root certificate whatever P, timing and
interruptions; a long job no longer holds back the shorter jobs decided after it.
`crea --linea dividi` (pn, dividi utile) splits a node at budget_max whose last report left
exactly one open child together with that child, instead of extending it without limit.
Trace lines (measurement only, never read back): `radice` (the root's pn and dn and the
counts of G on every new logical state), `nessun_passo` (the policy has no step and waits:
head of the sequence, why each relevant leaf gets no job), `motivo_oltre` (why a node at the
cap is extended); `diag_foglia` per leaf with `DAMA_GESTORE_DIAGNOSI=1`.
`bench/blocco_diagnosi.py DIR` reads a minipilota folder and prints the head of the sequence,
its node's history and the slots in use.

CONFIG version 9 (`docs/worklog/ALTERNATIVES_OF_X.md`), off by default and not recommended (measured
without effect, job 37073): `crea --alternative-x priorita|fronte` (pn, sequenza fissa) orders
X's moves by pn·sqrt(pn/dn) and, with `fronte`, splits a promising cold move early;
`--oracolo-x FILE` adds a frozen score file (copied into the state, its hash in CONFIG);
`--alternative-x kingsrow` (needs `--oracolo-x`) puts the scores first, in bands of half a man.

`esegui --tetto FILE` (pn, sequenza fissa; `docs/worklog/CORE_RESERVE.md`): the number of workers
and the memory limit are read from FILE (`TETTO 1` / `processi P` / `memoria_gb G`) while the
manager runs and apply to new admissions only; `FILE.domanda` (`DOMANDA 1`) is the manager's
acknowledgement and its demand. Physical only: same jobs and root certificate as without it.

Physical accounting (`bench/lavoro_sprecato.py STATE TRACE`, before compaction): set
`DAMA_GESTORE_CONTABILITA=1` and pass `esegui --traccia TRACE` for one complete run.
The hook records completed deltas and reads counters from stopped workers before killing
them. It only writes diagnostics; missing observations make the accounting incomplete.
The report attributes execution segments to the final proof, superseded attempts,
splits, covered nodes, alternatives and discarded run-ahead (docs/worklog/WASTED_WORK.md).

Disk and restart (`esegui` options, none changes jobs, facts or the root
certificate): `--pacchi si` (default with pn) packs a collected job folder into
`pacchi/pacco.<g>.<k>.dat` (one zlib record, `gestore/pacchi.py`) and removes
it; `--compatta si` prunes, once the root is solved, every certificate outside
its closure (POTATURA lines first, then the files), the packs and the lemma
files; `--istantanea N` writes a snapshot of the replayed state every N log
lines and at the end (`gestore/istantanea.py`), continues the log in a new
segment and removes what the second newest snapshot covers; at start M2
re-hashes only certificates whose size or mtime differ from the snapshot's
signature, size, mtime and ctime (`--controllo-completo`: all). `--memoria-gb G` starts a job only if
the estimated memory of the jobs and checks in flight stays under G (the model
M(B) of docs/worklog/WORKER_PER_JOB_COST.md section 6, from the worker options
`--mib-tabella[-max]`, `--mib-archivio`; with a per-job memory cgroup, the larger
of the model and the measured non-reclaimable memory, `gestore/memoria.py`): it
changes when jobs start, never which ones.  The model is an estimate, not a bound
(docs/worklog/MANAGER_REVIEW.md lists what it does not count).
`rapporto.txt` and `stato` give `foglie_9_10 <n9> <n10> totale <n> per_pezzi
...`: the `foglia` records of the closure of the root certificate by number of
pieces (DESIGN 8 quater, `gestore/foglie.py`).

Defaults: D = 2, B0 = 10^5 expansions, R = 2, P = 2, N = 10 000 nodes of the
upper graph, K = 3 interruptions per job, no time limit per job. One state folder
per goal (DESIGN 8 ter, 8). Changing any CONFIG value needs a new folder; only
the options of `esegui` can change from one run to the next (none of them
changes the jobs, the facts or the root certificate):

- `--processi P`: slots shared by workers and checks.
- `--esecutore processo` (default): one `dama_solver risolvi` process per job.
  `servizio`: jobs are children of one `dama_solver servizio` (fork server,
  `solver/src/main.cpp`): the database is opened once (about 3 s and 0.7 GiB of
  private index per process with the 2-10 piece database) and its pages are
  shared; each child starts from the state of a fresh process, so the job's
  files are the same (`bench/confronta_servizio.py`). Classification (`classifica`)
  goes through the same server. Recommended with the real database.
- `--verifica parallela` (default): `dama_verify` runs in the pool of P slots,
  checks before new jobs, while the main loop goes on; `seriale`: one check at a
  time inside the loop, as before (and always with `--db`).
- `--figli grafo` (default): a child certificate (6.9) is copied to
  `certificati/` and checked only when its node is in G (at collection, or when
  a split brings the node into G); `tutti`: all of them at collection, as before.
  Facts of nodes outside G are never used, so the evaluations do not change.
- A text certificate that declares `database nessuno` and cites no other
  certificate is checked without `--db` (the checker does not open the
  database; such a certificate cannot contain `foglia` records), except with
  `--verifica seriale`.
- `--traccia FILE`: timing events (launches, ends with CPU and peak RSS,
  checks, log groups, durable writes, phases), never fsynced and never read
  back (`gestore/traccia.py`, `bench/analizza.py`).
`--opzioni-lavoratore` passes extra options (e.g. `--mib-tabella 64`) to every
job; the options the manager sets itself are refused. A time budget there
(`--max-secondi`) makes results depend on the machine: do not use it when
reproducibility matters. `--egdb-tool` (`egdb_raw/tool`) is needed only by
`crea`, to record the identity of the Kingsrow database (manifest hash,
CERTIFICATE_SPEC 5.1) in CONFIG.

At the end `rapporto.txt` says `esito NON_PERDE|PERDE|IGNOTO`, the final
certificate (`certificati/<sha>.txt|.bin`), counters, and for IGNOTO one line per
open node: `aperto <node> situazione <lavoro|dividi|indizio|bloccato|esaurito>
ultimo <mode>/<attempt>/<outcome>` (the frontier of unsolved jobs with their
estimates). To check the result without the search state, copy `certificati/`
anywhere and run

```sh
dama_verify cert --richiesta <type> <X> <root> [--grafo g | --db ...] --pacchetto certificati/ certificati/<sha>.txt
```

### Options of docs/worklog/ENGINE_DIAGNOSIS.md (CONFIG version 4)

```
dama_gestore crea ... --perdite certifica|indizio      (default certifica)
dama_gestore crea ... --resoconto completo|leggero     (default completo; leggero needs --continuazione si)
```

- `--perdite indizio`: when the hints (database labels of loss, jobs ended
  `PERDE_INDIZIO`) and the certified losses say that the root can no longer be proved
  NON_PERDE, the run ends with `esito PERDE_INDIZIO` in `rapporto.txt` (exit code 4, no
  certificate, no job in mode `certo`), or `esito IGNOTO` when only blocked or exhausted
  nodes stand in the way. While the root can be proved the run is the one of
  `--perdite certifica` (same jobs, same root certificate). With `certifica` such a root
  is worked on in mode `certo` until a PERDE certificate closes it, which no database
  leaf can shorten: a different, much larger problem, to be started on purpose.
- `--resoconto leggero`: the jobs of a chain that a later job can continue (budget below
  the chain's table budget) get `--resoconto leggero` (they report only their numbers,
  with no fork, no final closure, no children certificates), the last job of the chain
  gets `--resoconto finale` (full report). A function of the LAVORO line and of CONFIG:
  the log, the ids and the guarantees of docs/worklog/JOB_CONTINUATION.md do not change.
  Compared with CONFIG `--resoconto completo`, decisions can differ: final closure and
  intermediate children certificates are omitted. The identity guarantee is between
  continuation and a fresh job with the same reporting options, including after eviction.
- `--eredita si` (policy pn): every job that reports in full gets `--archivio-scrivi
  <folder>/archivio.bin`; of an unsolved job the file becomes `archivi/<sha256>.bin` and a
  log line `ARCHIVIO <job id> <sha>` names it, before the job's `ESITO`. A new chain of a
  node loads (`--archivio-leggi`) the archive of the node's latest attempt that wrote one
  and those of the latest attempt of each of its parents in G (the split node); the list
  is the content-addressed file `eredita/<sha>.txt`, whose hash is field 9 of the `LAVORO`
  line and part of the job id (as for the lemmas). A missing archive at launch: `ALLARME
  archivi_mancanti`, `ESITO ERRORE`. `esporta` copies `archivi/` and `eredita/`; the final
  pruning removes them.
- `--dividi utile` (policy pn): a node unsolved at budget-max is split only if its last
  attempt left at least two open children; otherwise it gets longer attempts, in chains of
  the same factor that continue one another; an attempt that stopped before its budget is
  not made longer (the node is split).
- CONFIG version 4 is written only when one of these options is not at its default,
  and then carries every field of the earlier versions.
- Recommended after that pass (docs/worklog/ENGINE_DIAGNOSIS.md, section 7): `crea --politica pn
  --finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio
  --dividi utile --budget-max <256 B0>`, worker options `--mib-tabella-max 4096
  --lab-pezzi 3/2 --lab-pezzi-dn 3/2`; `--eredita` and `--speculazione` off.
- Test `tests/test_punta.py` (in the default list of `run_all.sh`).

## State folder (SOLVER 11.1)

```
<state>/
  CONFIG          immutable: format version, instance, root (canonical), goal, mode, rules hash,
                  graph / database identity and place, SHA-256 and path of dama_verify and
                  dama_solver, D, B0, R, P, limits, extra worker options; last line its hash
  GENERAZIONE     generation g of the manager that owns the folder
  LOCK            flock target
  grafo.txt       abstract instance only (copy); tabella.txt: fake table only (copy)
  registro/registro.<g>.log   the log of generation g
  certificati/<sha>.txt|.bin  every certificate the log cites, content addressed
  composizione/<sha>.txt      composition certificates (also in certificati/)
  lavori/<id>/    richiesta.txt, codice (worker exit code), the worker's files (esito.txt,
                  certificato.*, statistiche.txt, figli.txt, figli/, configurazione.txt), stdout, stderr
  lavori/<id>.g<g>.tmp/       a job being run by generation g (removed at restart)
  rapporto.txt    final report
  pacchi/pacco.<g>.<k>.dat    packed job folders (--pacchi si)
  lemmi/<sha>.txt             lemma files of the pn policy, content addressed
  registro/registro.<g>.<k>.log, registro/istantanea.<seq>.<g>.txt   log segments, snapshots
```

New log lines: `PASSO <k> <c> <n>` (pn: one all-or-nothing step of n NODO/LAVORO
lines, decided after c consumed jobs), `LAVORO <id> <node> <mode> <budget>
<attempt> <lemma file sha|->` (pn), `ESITO <id> ANNULLATO - -` (pn, sequenza
libera: a job cancelled because its node became useless), `POTATURA <sha>` (a
certificate removed on purpose: no longer cited for M2, no longer a fact),
`ALLARME lemmi_mancanti <id> <sha>`.

Log lines: `<seq> <g> <type> <fields> <crc32>`, fsync after each group:

| Type | Fields |
|---|---|
| `ONDA` | `<k> <n>`: the next n lines (NODO, LAVORO) are one all-or-nothing group, wave k |
| `NODO` | `<node> <parent or ->`: one line per edge of each expanded node; a node is expanded iff it is a parent |
| `LAVORO` | `<id> <node> <mode> <budget> <attempt>`, id = SHA-256 of `node\nX\nmode\nbudget\nattempt\n` |
| `ESITO` | `<id> <NON_PERDE/PERDE/PERDE_INDIZIO/IGNOTO/ERRORE> <cert sha or -> <sha of esito.txt or ->` |
| `VERIFICA` | `<sha> <VALIDO/NON_VALIDO> <sha of dama_verify> <premises joined by ; (spaces as _), or -, or the error code>` |
| `FATTO` | `<node> <NON_PERDE/PERDE> <sha>` |
| `COMPOSIZIONE` | `<sha> <root>` |
| `AVVIO` | `<g> <pid>`: first line of every generation (C15) |
| `ALLARME` | `<code> <fields>`: `lavoro_interrotto <id> <signal> <n>`, `esito_non_valido <id> <why>`, `certificato_non_valido <sha> <code> <node>`, `certificato_alterato <sha> ...`, `certificato_ripristinato <sha>`, `certificato_con_riferimento_escluso <sha> ...`, `certificato_figlio_mancante_o_alterato <id> <sha>`, `conflitto <node> ...` |

## Algorithm (SOLVER 11.3) in short

1. Start (11.4): lock, generation, CONFIG (executables re-hashed), replay, `.tmp`
   removed, certificate hashes checked (M2), collection of jobs with ESITO
   redone (idempotent: verifications without VERIFICA, facts without FATTO,
   children certificates), job folders already in place without ESITO taken as
   earlier results (M4).
2. If the log has no wave yet: breadth-first upper graph G to depth D (wave 0).
3. Loop: run the jobs of the current wave (LAVORO without ESITO), at most P at a
   time; when one ends, its folder is moved in place, its certificate copied to
   `certificati/`, ESITO written, then its certificate and its children
   certificates (6.9) checked and turned into facts. Then evaluate G with the
   facts as terminals: greatest fixed point NON_PERDE, least fixed point PERDE
   with height ranks. Root in one of them: composition certificate (text,
   records `scelta`/`tutte`/`foglia` for the upper nodes reached by the
   strategy, one exit per node closed by a fact, towards the fact's certificate
   with the smallest hash), full check with `--pacchetto certificati/`,
   COMPOSIZIONE, FATTO of the root, end. Otherwise plan the next wave for the
   open nodes reachable from the root through undecided nodes: attempt t+1 with
   budget B0·2^t after an IGNOTO, split after R attempts, hints escalated to
   mode `certo` only when needed; written as one ONDA group. No plan possible:
   end IGNOTO with the open frontier in `rapporto.txt`.

Evaluation, composition and planning happen only between waves, from the log
alone: given the same CONFIG and the same worker results (expansion budgets
only), the same jobs are run and the same root certificate is produced,
whatever the parallelism, the order in which jobs end, and the interruptions.

## Invariants → code (`gestore/`)

| Invariant | Where |
|---|---|
| Durable writes (tmp, fsync, rename, fsync dir) | `durevole.scrivi_durevole`; log groups `registro.Registro.scrivi` |
| Log replay, torn tail, torn ONDA group, error in the middle | `registro.rileggi` |
| M1 fact only after VERIFICA VALIDO of a certificate with that root, type, goal, full mode, CONFIG's database | `Gestore.verifica`, `Gestore.verifica_e_fatto`, the pool (`lancia_verifica`, `controlla_verifica`, `esito_verifica`, `fatto`), `Gestore.fatti_validi`; estimates never become facts (`Stato.esiti` vs `Stato.fatti`); every queued check ends before an evaluation (`esegui_onda` drains the queue) |
| M2 hashes checked at start, missing/altered → not solved + ALLARME; restored from job folders; certificates citing an excluded one excluded too | `Gestore.controlla_certificati`, `durevole.impronta_certificato` |
| M3 idempotent replay, duplicated ESITO/LAVORO/VERIFICA/FATTO ignored | `Stato.applica`; collection `Gestore.raccogli` checks the log before writing |
| M4 earlier results accepted if valid; facts never overwritten (several certificates per node kept, the smallest hash used) | `Gestore.esegui` (folders without ESITO), `Gestore.fatti_validi` |
| M5 opposite facts (or a fact opposite to a terminal of G) stop the manager | `Gestore.controlla_conflitti` |
| M6 flock on LOCK, GENERAZIONE incremented durably, re-read before every write | `Gestore.avvia`, `Registro.controlla_generazione` (log groups, composition, report) |
| M7 root certificate only from facts, full check with `--pacchetto certificati/` before FATTO of the root | `Gestore.chiudi_radice`, `superiore.Superiore.componi` |
| 11.3 step 1 upper graph | `Gestore.onda_iniziale`, `Gestore.costruisci_superiore` |
| step 2 jobs | `Gestore.argv_lavoro`, `Gestore.lancia`, `esecutore.EsecutoreLocale` |
| step 3 collection | `Gestore.registra`, `Gestore.leggi_esito`, `Gestore.raccogli` |
| step 4 evaluation | `Superiore.stati`, `punto_fisso_np`, `punto_fisso_pe` |
| step 5 composition | `Superiore.componi`, `Gestore.chiudi_radice` |
| step 6 retry, split, hints | `Gestore.situazione`, `Gestore.pianifica`, `Superiore.rilevanti` |
| 11.4 restart | `Gestore.avvia`, beginning of `Gestore.esegui` |

Other modules: `istanza.py` (abstract graph parser; draughts successors from
`dama_verify batch` sorted by 13-byte key, SOLVER 3.11; classification from
`dama_solver classifica`, terminals of 3.1), `config.py`, `prove.py` (crash
points for the tests, inactive unless `DAMA_GESTORE_UCCIDI` is set).

### Two managers alive at once (M6 window, clarification C15)

With LOCK removed by hand, an old manager A and a new manager B can both be
alive until A's next possession check. Possession (`Gestore.posseduto`) means:
GENERAZIONE holds A's generation, LOCK is still the inode A locked, and no
log file of a higher generation exists. It is checked before every log group,
before every rename of a durable write, and after any OS error on those paths
(`durevole.controlla`, the `OSError` handler in `main`). A then stops with
code 5 whatever the first symptom was. Shared places, and why they are safe:

| Place | Why two managers cannot damage it |
|---|---|
| temporary files (`durevole.nome_temporaneo`) | named `<name>.<pid>.<g>.<n>.tmp`: never shared, so neither renames the other's half-written file; B deletes A's leftovers at start, and A's rename then fails or A's check fails first: code 5 |
| `certificati/`, `composizione/` | content addressed: both write identical bytes under the same name, each rename is atomic |
| `GENERAZIONE` | written only after the generation was taken by creating `registro.<g>.log` with `O_EXCL`; two managers starting together get different g, and the lower one sees the higher log file and stops |
| `registro/registro.<g>.log` | one file per generation, created exclusively; lines that A appends after B's `AVVIO` (between A's check and its write) have sequence numbers ≥ B's first one and are dropped at replay (`registro.rileggi`) |
| `lavori/<id>.g<g>.tmp` and its `codice` | the generation is in the name, so A and B never share a job folder; B removes A's folders at start, A's next write into it fails, then code 5 |
| `lavori/<id>` | filled only by renaming a complete folder; an existing one is first moved aside under a name of this process, never deleted in place; a folder renamed in by A is a complete result of the same deterministic job, accepted as an earlier result (M4) |
| `rapporto.txt`, `LOCK` | temporary file of its own plus a check before the rename; LOCK is only opened, never written |

### Launching jobs (for PBS later)

`esecutore.py` is the only code that knows where a job runs: `avvia(argv,
folder, cwd) → handle`, `controlla(handle) → None | Fine(code, signal)`,
`annulla(handle)`. A job is self-contained (absolute executables, inputs under
the state folder, all output in its own folder) and the manager validates the
folder after the end, so a PBS executor needs only a shared filesystem: the job
script runs argv and writes its exit code atomically; `controlla` reads it (or
asks qstat), `annulla` calls qdel. Local workers get `PR_SET_PDEATHSIG`, so none
survives a killed manager; an orphan could only write into its own
`lavori/<id>.g<g>.tmp`, which the next generation deletes.

## Choices where section 11 was silent

They are written, in Italian, in SOLVER 11, "Chiarimenti dopo
l'implementazione del gestore minimo" (C1–C15). In short: Python; facts only for
certificate roots (job and children certificates); several facts per node kept,
the smallest hash used; the `ONDA` group; job folders built in `.tmp` and moved
in place after the worker's end; no lemmas (they would break determinism with
the job id of 11.1); hints escalated only when the root needs them; jobs only
for relevant open nodes; budgets in expansions only; crashed workers rerun up to
K times, malformed outputs and refused certificates block the node; root solved
by a fact needs no composition; G rebuilt from NODO lines.

## Results of the pn policy (2026-11-14, cluster)

docs/worklog/MANAGER_FOR_THE_PILOT.md §9 and §11: jobs 36617 (build, base set), 36619
(large targets), 36621 (window and order), 36629 (the whole suite in six modes,
all OK; restart benchmark). Every root certificate VALID in a folder holding
only its closure.

## Results of the minimal manager (2026-11-13, WSL, at most 2 workers, solver/verify from snapshot b9b90db / HEAD)

All five scripts pass (`~/dama-build/manager-logs/*.log`):
grafi 224 runs (146 NON_PERDE, 78 PERDE, 191 closed by a composition), all equal
to the oracle and re-checked elsewhere; reali 42 runs (24 two-piece, 12 three/four-piece,
6 with the Kingsrow database under ablation 2), all equal to `dama_solver banale`,
35 closed by a composition; iniezioni 7 kinds of damage, all detected, no fact from
them; invarianti M2–M6 as listed below; interruzioni: graph scenario 69–100 random
manager kills and 26 crash-point kills, real scenario (287 jobs, 24 waves) 28–56
random kills (the run ends first), 70 crash-point kills over all six points and
about 180 killed workers, always the reference outcome and root certificate.

## Policy pn: modules

| Module | What |
|---|---|
| `gestore/politica.py` | proof/disproof numbers over the undecided part of G (cycles: back edges ignored), most-proving node with flags (backtracking past leaves with a job in flight) |
| `gestore/continuo.py` | `GestoreContinuo`: the physical loop (launch, collect, pack) and the logical machine (consume in launch order or on arrival, wait only for the verdicts the logical state uses, evaluate, close, decide one PASSO), evidence-based estimates and budgets, lemma files, restart from the last PASSO |
| `gestore/pacchi.py` | packs of job folders: append-only, torn/damaged records skipped, idempotent |
| `gestore/istantanea.py` | snapshots (hash, excluded-generation check), compaction keeping two snapshots |
| `gestore/foglie.py` | references of text and binary certificates, closure, `foglia` records by pieces |

Facts of the logical state (pn): verified certificates that are the main
certificate of a consumed job, a child certificate of a consumed job for a node
of G, or the root's composition. M5 looks at every verified fact of the log.

## Known limits of the minimal manager (inputs for phase 6; see docs/worklog/MANAGER_FOR_THE_PILOT.md for the pn policy)

- **Splitting by depth is a poor substitute for budget.** When B0·2^(R−1) is far
  below what one job needs, the upper graph grows instead: on `B:W19:BK17`
  (goal B, a cyclic NON_PERDE strategy of a lone king) B0 = 128, R = 2 reached
  738 upper nodes and 1 273 jobs without closing; on `B:W24:BK25,K30` (goal W,
  a deep PERDE) B0 = 512, R = 2 reached 777 nodes and 1 295 jobs. With R = 3–6
  both close in a few waves. A cyclic NON_PERDE closes in G only when the whole
  cycle is in G; a deep PERDE gets shallower by one ply per split. Proof-number
  selection (MF-VE) and budgets driven by the jobs' own estimates are needed.
- Waves are complete before the root is evaluated: jobs still running when the
  root could already be closed are waited for (the price of determinism).
- Every `dama_verify` call opens the Kingsrow database: about 4 s of CPU and
  0.4 GiB with the 2-10 piece database, almost all the cost of a check
  (docs/worklog/CHAIN_PROFILE.md). The checker has no batch mode; the checks now run in
  the pool and only for certificates whose node is in G.
- The whole `certificati/` folder is the package of the final check (the
  checker hashes every file in it).
- No lemmas (clarification C6), no binary composition (text only, fine below
  10^6 records), no incremental or open-obligation checks (not in `verify/`).

## Tests

```sh
P="<repo>"
"$P/manager/tests/run_all.sh"                 # builds solver/verify/egdb_tool from a snapshot if missing
DAMA_EGDB_DIR="$P/third_party/kingsrow_italian/db_2_8/dati/app" "$P/manager/tests/run_all.sh"
```

`run_all.sh` uses `DAMA_SOLVER`, `DAMA_VERIFY`, `DAMA_EGDB_TOOL` (defaults under
`~/dama-build/manager-*`), scratch in `~/dama-build/manager-test`, at most 2
worker processes at a time, everything under `nice -n 19`. `DAMA_GESTORE_ESEGUI`
adds options to every `esegui` of the tests (e.g. `--esecutore servizio`, which
needs a `dama_solver` with the `servizio` subcommand and excludes
`test_iniezioni`, whose fake worker has none; or `--verifica seriale --figli tutti`,
the behaviour before the chain profile; or `--istantanea 25 --compatta si`).
`DAMA_GESTORE_CREA` adds options to every `crea` (e.g. `--politica pn --finestra 4`:
the whole suite with the new policy; with `--sequenza libera` only the tests that
compare outcomes, not certificates: grafi, reali, iniezioni). `DAMA_GESTORE_SCALA` scales the generated sets,
`DAMA_GESTORE_UCCIDI_N` the number of kills (default 100), `DAMA_GESTORE_TIENI=1`
keeps the scratch folders.

| Script | What |
|---|---|
| `test_grafi.py` | every node of the 15 corpus graphs and of `solver/tests/grafi`, both goals, plus random graphs; D ∈ {0..3}, B0 ∈ {1, 2, 5, 1000}, R ∈ {1, 2}, both modes; outcome vs the `ref/` oracle (NP/PE, or NPc/PEc with database lines), final certificate re-checked with only `certificati/` |
| `test_reali.py` | real positions: a sample of the 2-piece positions, 3–4-piece positions without database, 3-piece positions with the Kingsrow database under ablation 2 (with `DAMA_EGDB_DIR`); truth `dama_solver banale`; tiny budgets force splitting and composition |
| `test_interruzioni.py` | 11.5 first point: reference run, determinism (P = 2 vs P = 1), up to 100 random SIGKILLs of the manager (fewer if the run ends first), up to 100 runs with armed crash points (torn log line, certificate `.tmp`, folder without ESITO, between VERIFICA and FATTO, after a launch, composition before its check), random SIGKILL of workers; same outcome and same root certificate as the reference, valid elsewhere, no orphan worker |
| `test_iniezioni.py` | corrupted certificate, flipped outcome, truncated certificate, truncated `esito.txt`, partial files, exit code 3, worker always killed: alarms, node blocked, no fact, no automatic retry |
| `test_continuo.py` | policy pn only: numbers, flags and hints on a hand-made upper graph (back edges count as (1, INF)); sequenza fissa gives the same jobs and root certificate with P = 1, 2, 3 (two windows) and with `--memoria-gb`; `--speculazione si` ends as the oracle with the same jobs for P = 1 and 3; sequenza libera ends as the oracle, also under random manager kills; packs (kill half-way through a record, no folder left, M2 restore from a pack); snapshots and compaction (same result, older snapshot + log = newer snapshot, damaged snapshot skipped, all damaged with a compacted log: exit 6, kills at the snapshot/compaction points); final pruning (`--compatta si`, `dama_gestore compatta`, kill between POTATURA and the removals: certificati/ = closure of the root, restart without alarms, root certificate VALID with only what it cites); lemmas (lemma files written, certificates citing them VALID, same outcome without lemmas); leaves by pieces (text = binary); export (live without packs: same outcome; killed manager, with packs: same root certificate) |
| `test_continuazione.py` | continuation (docs/worklog/JOB_CONTINUATION.md; sets policy and executor itself): abstract graphs and a real position whose nodes need several attempts, `--continuazione si`; against the run with one process per job (no session): the same decided jobs and root certificate with sessions on (and really continued), `--sessioni 0`, `--sessioni 1`, `--memoria-gb` tiny, random abandons, sessions dying while paused or answering out of protocol, one worker; random SIGKILLs of the manager and of the server's children (jobs and paused sessions), no process left; every LAVORO with a predecessor is its predecessor with a larger budget; `--continuazione no` and `--catena 2` give the oracle's outcome. The suites also run with `DAMA_GESTORE_CREA="--politica pn --finestra 4 --continuazione si" DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20"` |
| `test_invarianti.py` | duplicated lines (M3), earlier-generation result (M4), altered certificates with and without a copy (M2), corrupted log (exit 6), opposite facts (M5, exit 6), second manager and LOCK removed by hand (M6): a real-position variant paused after launch until the replacement acquires a new generation; five further deterministic variants where the first manager is paused (`DAMA_GESTORE_PAUSA`) at a chosen point — certificate `.tmp` written but not renamed, between VERIFICA and FATTO, after the generation check of a log group and before its write, after a worker launch, job folder in place before ESITO — while the second runs to the end, then released: it must stop with code 5, and a third run replays the log (dropping the excluded lines) to the same result with no temporary file left; a stress variant repeating the timing-based scenario `DAMA_GESTORE_M6_N` times (default 30) |

## Measurements of the whole chain (`bench/`, docs/worklog/CHAIN_PROFILE.md)

| File | What |
|---|---|
| `bench/genera_posizioni.py` | candidate roots: seeded games with a 3-ply material policy, quiet balanced positions with 11-13 pieces (`bench/candidati.txt`) |
| `bench/esplora.py` | every candidate as a single job (both goals, variants), per-process wall/CPU/RSS, every certificate checked with its own cost |
| `bench/minipilota.py` | the mini-pilot: `crea` + `esegui --traccia` per target of a list (`bench/minipilota*.txt`), memory and disk sampled, time limit, then `bench/analizza.py` |
| `bench/analizza.py` | breakdown of one run: job phases, start-up outside the job, checks, manager phases, idle slots, unused and repeated work, disk, memory |
| `bench/confronta_servizio.py` | `dama_solver servizio` against `risolvi`: same files on a list of jobs, and the cost of each |
| `bench/cluster/catena_0*.sh` | the cluster jobs of the profile (`scripts/cluster/sol_job.sh catena ...`, with `SOL_FULLDB=1`) |
| `bench/minipilota_pilota*.txt` | the targets of docs/worklog/MANAGER_FOR_THE_PILOT.md with the recommended search options (`raccomandata`) |
| `bench/confronto.py` | onde against pn: time, expansions and the share in unsolved jobs, idle slots, disk (peak and after pruning), root certificate, isolated check, 9/10-piece leaves |
| `bench/riavvio.py` | restart time on a large synthetic log: full replay vs snapshot |
| `bench/cluster/gestore2_0*.sh` | the cluster jobs of docs/worklog/MANAGER_FOR_THE_PILOT.md (`sol_job.sh gestore2 ...`) |
