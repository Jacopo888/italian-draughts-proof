# solver/ — baseline solver (worker) of `docs/SOLVER.md`

Serial, instrumented df-pn solver for the goals G_X of `docs/DESIGN.md` 2.2.
It is **not trusted**: a result counts only through a certificate accepted by
`dama_verify cert` (DESIGN 2.4). C++20, standard library only (plus POSIX
`pthread`, `fsync`), links `core/` (moves), `egdb/` (fast database reader) and
`egdb_raw/` (raw differential twin, format constants and SHA-256),
never `verify/` nor `ref/` (those are used only as external processes / Python
modules by the tests). `-Wall -Wextra` clean.

Sections 1–10 of SOLVER are implemented; the minimal manager (section 11)
is out of scope (the command line below is meant to be driven by it).

## Build, run, test (WSL)

```sh
P="<repo>"
cmake -S "$P/solver" -B ~/dama-build/solver -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/solver -j4
"$P/solver/tests/run_all.sh"            # builds verify/ if needed, then CTest
DAMA_EGDB_DIR="$P/third_party/kingsrow_italian/db_2_8/dati/app" "$P/solver/tests/run_all.sh"
```

```
dama_solver risolvi --obiettivo <W|B> (--fen <FEN> | --grafo <file> --radice <id>)
            [--db kingsrow2 <dir> | --db finta <file>] [--ablazione <k>]
            [--modo indizi|certo] [--certifica-perde] [--lemmi <file> --pacchetto-lemmi <dir>]
            [--max-espansioni N] [--max-secondi S] [--max-secondi-totali S]
            [--max-espansioni-estrazione N] [--max-secondi-estrazione S]
            [--mib-tabella M] [--voci-tabella N] [--mib-archivio M] [--max-pendenti N]
            [--max-nodi-chiusura N] [--memoria-dichiarata M] [--epsilon a/b]
            [--valutazione immediata|differita] [--tca si|no] [--guardia L]
            [--espansioni-forzate Q] [--chiusura-finale si|no] [--certificati-figli]
            [--profondita-dati 1|2] [--formato testo|binario|auto] [--controlli-interni]
            [--max-profondita N] [--max-attivazioni N] [--max-ricerche-supplementari N] --uscita <dir>
dama_solver lotto  (--grafo <file> --tutti [--obiettivi W,B] [--modi indizi,certo] | --lavori <file>) [same options] --uscita <dir>
dama_solver banale (--grafo <file> (--radice <id> | --tutti) | --fen <FEN>... | --fen-file <file>) [--db ...] [--ricorsivo]
dama_solver classifica [--db ...] [--ablazione k] [<fen> ...]       (stdin when no FEN)
dama_solver conta --db kingsrow2 <dir> --pezzi <n>                   (8.5.2 counts)
dama_solver raggiungibili <fen> [--max n]
dama_solver selftest [vectors.tsv]
python3 -I -B solver/tests/benchmark.py --solver <dama_solver> [--tsv out.tsv] [--prefisso "perf record -g --"]
```

- `risolvi` writes in `--uscita`: `esito.txt`, `certificato.txt|.bin` (or
  `certificato.rifiutato.*` when the self-check fails), `figli.txt`,
  `figli/<sha>.txt|.bin` (with `--certificati-figli`), `statistiche.txt`,
  `configurazione.txt`, `indizio.txt` (PERDE_INDIZIO only). Every file is written
  as `<name>.tmp`, fsynced, renamed. Exit codes: 0 NON_PERDE/PERDE, 4
  PERDE_INDIZIO/IGNOTO, 2 usage error, 3 internal error (self-check failure included).
  The first stdout line is `<ESITO> [motivo] [<certificate file> <sha256>]`.
- `lotto` runs many jobs on one opened instance/database, **one fresh session per
  job**, and writes `riepilogo.txt` (one line per job: index, root, goal, mode,
  outcome, reason, certificate file, hash, self-check, then `key value` pairs of
  the main counters) and `j<i>_certificato.*` (full per-job files with
  `--statistiche-lotto`).
- Test-only options (never used by a real job; they are recorded in
  `configurazione.txt`): `--test-iniz-casuale <seed>` (random INIZ in [1,1000],
  10.6), `--test-togli-archivio <percent> --test-seme <s>` (missing pieces, 10.7),
  `--test-errore-scrittura testimone|rango|successore|foglia` (10.7),
  `--test-mutazione conserva|senza-abbassamento` (deliberately wrong solver, 10.4
  C3/C4), `--estrazione-ingenua` (missing pieces are just omitted, to show what the
  checker refuses). `DAMA_SOLVER_TRACE=1` prints every MID entry and exit on stderr.

## Worker per job (docs/worklog/WORKER_PER_JOB_COST.md)

```
dama_solver risolvi ... --mib-tabella-max M ...      table sized from --max-espansioni
dama_solver servizio [--db ...] [--ablazione k] [--grafo f] [--lettore-db r] [--batch-db s]
```

- `--mib-tabella-max M` (excludes `--mib-tabella` and `--voci-tabella`): the table
  gets 24 bytes per expansion of the budget, rounded up to a multiple of 16 MiB,
  at least 16 MiB, at most M (M for a budget in seconds only). `configurazione.txt`
  records the size used (`mib_tabella`) and the rule (`mib_tabella_max M
  byte_per_espansione 24 minimo 16 multiplo 16`). With the recommended options it
  solves the same jobs as 4 GiB at 10^6-10^8 expansions, 1.1-3x faster, and costs
  memory in proportion to the budget (data in the document). Recommended for every
  manager job: `--opzioni-lavoratore "--mib-tabella-max 4096 ..."`.
- `servizio` is the fork server of the manager (`--esecutore servizio`): it opens
  the instance once, then forks one child per request read on stdin (`lavoro`,
  `classifica`); see the comment in `main.cpp` for the protocol. The `fine` line
  now ends with the child's minor and major page faults and the duration of the
  `fork()` (readers use the first seven fields). Before the first fork the server:
  computes the executable's hash once (inherited by every child); moves its large,
  fully resident private anonymous regions (the database index, ~0.75 GB with the
  2-10 database) to transparent huge pages (`MADV_COLLAPSE`), so that fork and exit
  handle one entry per 2 MiB (`DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=0` disables it,
  `=1` reports it on stderr). The server wakes on `SIGCHLD` (self-pipe), so a
  finished job is reported at once instead of at the next 20 ms tick.
- Request tags must be nonempty, contain no whitespace, and be unique among
  active/paused jobs (a duplicate gets `rifiutato <tag> tag_in_uso`). Request
  lines are limited to 1 MiB; an oversized line gets `fine - 2 ...` and is
  discarded through its newline. Continuations are sent through a nonblocking
  queue, so one session that stops reading cannot stall the server.
- **Pool of tables** in `servizio`: one shared mapping of 64 MiB (+4 KiB) per job
  running at the same time; a job whose table fits uses a free one instead of
  fresh memory, and the table starts a new *generation* instead of being zeroed
  (bits 3-7 of each entry's state byte; an entry of another generation is Empty
  for every reader; the memory is zeroed once every 31 jobs). The files of a job
  are byte for byte those of a fresh table (CTest `lavoratore`; 
  `banco_lavoratore.py --uguali` on hundreds of real jobs).
  `DAMA_SOLVER_SERVIZIO_TABELLE_MIB` sets the size (0: no pool).
- New counters in `statistiche.txt` (volatile, ignored by the reference
  comparisons): `tempo_figli` (children certificates, 6.9), `tempo_fsync`,
  `tempo_cpu_utente`, `tempo_cpu_sistema` (getrusage of the job),
  `memoria_tabella_residente` (mincore), `memoria_archivio_allocata` (the archive's
  map), `memoria_tabella_condivisa` (bytes of the pool's table used, 0 for a fresh one).
- Measurement tools: `tests/banco_lavoratore.py` (many jobs through `servizio`,
  shuffled trials under the same load, rusage and sampled anonymous/file memory per
  job, `dama_verify` of the certificates, `--uguali A=B` file-by-file equality of two
  trials), `tools/misura_pagine.cpp` (first-touch and teardown cost of 4 KiB and
  2 MiB pages, private or shared). Cluster jobs `cluster_jobs/lav_0*.sh`.

## Continuation of a job (docs/worklog/JOB_CONTINUATION.md)

```
dama_solver risolvi ... --espansioni-tabella N ...   table (with --mib-tabella-max) and huge pages sized for N
servizio requests: sessione <tag> <out> <err> <options>        a job that pauses at the end of its budget
                   continua <tag> <session tag> <out> <err> <options>   the paused job goes on to a larger budget
                   abbandona <session tag>
```

- `--espansioni-tabella N`: the budget the table is sized for (rule of
  `--mib-tabella-max`) and that decides huge pages, instead of `--max-espansioni`.
  Nothing else in the search reads the budget except when to stop and the
  extraction budget (10% of it), which is read again when a job continues.
  Written in `configurazione.txt` (`espansioni_tabella N`) only when given.
- `sessione`: as `lavoro`; when `--max-espansioni` is reached the child forks a
  *reporter* at the exact point of the budget check (`Session::budget_expansion`,
  hook `Suspender`): the reporter raises INTERRUZIONE and writes the files of the
  attempt, i.e. those of the job run with that budget; the child waits for it and
  stays paused, with its whole state (table, archive, PEND, path, recursion) as it
  was. The server prints `sospeso <tag> <code> <user> <sys> <maxrss> <wall> <minflt>
  <majflt> <fork s> <memory KiB (Pss_Anon)> <expansions> <path length> <in closure>
  <pending>`. A session never uses the table pool (shared memory).
- `continua`: the options must be those of the session but for a larger
  `--max-espansioni` and another `--uscita` (checked on every line of
  `configurazione.txt` but date, command line and budget lines); the session
  redirects stdout/stderr, raises the budget and returns from the budget check:
  the job then gives **the files of the job run from the start with the larger
  budget** (`fine`, or `sospeso` again). A refusal or a missing session gives
  `rifiutato <tag> <reason>` (the caller runs the job from the start); a paused
  session that ends gives `chiusa <tag> <code>`; EOF on stdin kills the paused ones.
- The next output folder must have no result files from an earlier attempt;
  aliases of the current folder are refused too (`uscita_gia_usata`). The
  folder's canonical identity is saved when created; a continuation does not
  need to access the previous attempt's folder after the client retires it.
  The worker refuses instead of deleting durable results. At a pause, the unused
  component-building buffer is freed if its capacity is at least 1 MiB;
  no archive record, pending result, frame or table entry is discarded.
  On Linux, whole pages contained in that unused buffer are discarded before
  freeing it, so the allocator cannot keep their resident contents. The first
  and last partial pages, allocator headers and neighbouring objects are kept.
  On GNU/Linux x86-64, the dedicated worker stack also releases inactive pages
  after returning from a search at least 512 levels deeper. Its mapped bounds
  are captured before fork; the exact stack pointer and a 64 KiB margin keep
  all active frames. `DAMA_SOLVER_LIBERA_STACK=0` disables this physical-memory
  optimization for comparisons; the fallback main-thread stack is never used.
- Test hook: `DAMA_SOLVER_GUASTO_SESSIONE=muori|spazzatura[:percent]` (a paused
  session dies, or answers a continuation out of protocol).
- Additional deterministic fault tests: `fork_fallisce` ends an attempt as a
  plain job when its reporter cannot fork; `orfano_relatore` kills the session
  before the reporter arms its parent-death signal and checks the race guard.
- Measurement only: `DAMA_SOLVER_DIAGNOSI_SESSIONE=1` appends to `sospeso`
  the reporter fork duration (microseconds), reporter CPU (microseconds), its
  minor faults, the parent's table bytes and allocated archive/index bytes.
  Three further optional fields are component scratch capacity, bytes freed
  at this pause, and the parent's `Private_Dirty` in KiB. The latter excludes
  clean anonymous pages shared with the service (notably the database index).
  A last optional field is the virtual inactive-stack range advised in bytes;
  it is not a count of resident bytes saved.
  Existing fields and result files are unchanged. `banco_sessioni.py` also
  samples parent CPU/faults from `/proc` and checks each attempt against a fresh
  twin. `test_raccomandate.py` checks frozen outputs with the pilot options.
- CTest `continuazione` (`tests/test_continuazione.py`): chains B1 < ... < Bk on
  abstract graphs, positions without database, the 2-8 database under ablation and
  (`DAMA_CONTINUA_ELENCO`, `DAMA_CONTINUA_DB`) a list of real jobs: every attempt and
  every continuation file-by-file equal to the job run from the start; protocol
  refusals and faults.

## Light reports and search guidance by pieces (docs/worklog/ENGINE_DIAGNOSIS.md)

```
dama_solver risolvi ... --resoconto completo|leggero|finale   what a job writes when its search budget ends
dama_solver risolvi ... --lab-pezzi a/b [--lab-pezzi-soglia P]  pn of a new node times (a/b)^(pieces above P)
```

- `--resoconto` never changes the search, only the report at the end of the budget.
  `completo` (default): final closure, children certificates, every file (a `sessione`
  forks a process that does it and stays paused). `leggero`: at the stop point the job
  writes `esito.txt` (IGNOTO budget_espansioni), `figli.txt` (the numbers of the root and
  of its children as they are, no certificate), `statistiche.txt`, `configurazione.txt`
  without touching the search state (no final closure, no extraction, no fork), then a
  `sessione` pauses and any other job ends with code 4. `finale`: as `completo`, and a
  `sessione` ends there instead of pausing. A session paused with `leggero` at B has the
  files of the job run from the start with B and `--resoconto leggero`; continued to B'
  with `finale` it has the files of the job run from the start with B' and `finale`,
  which are those of the plain job but for the line `resoconto` of configurazione.txt.
  The option is not part of what two jobs must share for one to continue the other.
- `--lab-pezzi a/b`: laboratory option (off by default). The proof number of a new node
  is multiplied by a/b for every piece above `--lab-pezzi-soglia` (default 10, the
  database) that is on the board once the forced captures are resolved (the capture
  quiescence of `--lab-valutazione quiete` reports it; the position's own pieces
  otherwise). Like every INIZ device it only orders the search.
- `--archivio-scrivi <file>`: at the end of a job that reports in full, the NON_PERDE
  records of its witness archive (key, kind, witness: 27 bytes each) and the positions it
  found INDIZIO (13 bytes each), for the same goal and database. `--archivio-leggi
  <file>[,<file>...]`: loaded before the search; the records become archive records (the
  certificate of the job contains those it uses, and is checked as always), the hints are
  read when a position is met for the first time and guide as INDIZIO leaves do. A file of
  another goal, truncated or foreign is a usage error. configurazione.txt names the loaded
  files (by file name) and two jobs must load the same files for one to continue the other.
- CTest `resoconto_leggero` (`tests/test_resoconto_leggero.py`): chains with light pauses
  on abstract graphs, positions without database, the 2-8 database under ablation and
  (`DAMA_CONTINUA_ELENCO`, `DAMA_CONTINUA_DB`) real jobs: every attempt file-by-file equal
  to the job run from the start with the same options, the last one also to the plain
  job; protocol and faults.

## Structure

Round 2 experiments and measurements: [SOLVER_OPTIMISATION_2](../docs/worklog/SOLVER_OPTIMISATION_2.md);
round 3 (core's solver-facing generator in the search, realistic benchmark):
[SOLVER_OPTIMISATION_3](../docs/worklog/SOLVER_OPTIMISATION_3.md).

The search expands nodes through `Instance::ordered_children(k, key_hash(k), keys, hashes)`;
the dama instance implements it with core's `generate_solver_successors`
(`core/include/dama/solver.hpp`, compiled from `core/src/solver.cpp`): children
already unique and in the order of 3.11, with their hashes, no sort and no
allocation. The default build asks for the baseline hash (`SolverHash::Legacy`),
so tables, counters and certificates are those of the baseline. The node's hash
is passed down from the parent's list into `mid` (checked against `key_hash`
with `--controlli-interni`). `successors` keeps the old path (generate, convert,
sort): extraction, self-check, internal checks and the trivial solver use it,
and `dama_solver confronta-figli <n> [seed]` (CTest `figli_generatore`, 10^7
positions; 20 000 inside `selftest`) compares the two paths and the hashes.
`SOLVER_HASH_INCREMENTALE=ON` (CMake, off) is an algorithmic option: every table
uses core's incremental Zobrist hash, updated per move from the parent's hash.
`DAMA_SOLVER_PAGINE_GRANDI=0` now also advises `MADV_NOHUGEPAGE`.
`dama_solver campiona <n> <min plies> <max plies> <seed> [<min pieces> <max pieces>]`
prints quiet positions from seeded random games (realistic benchmark set);
`tests/benchmark_realistico_3.py` runs a list with pinned simultaneous processes,
variants, verified certificates and a load test (`--carico 1,7,14,28`).

Additional options (all algorithmic options are off by default):

| Option | Purpose |
|---|---|
| `--cache-profondita 0|1|2` | retain exact ordered successor lists/hashes in each depth frame |
| `--mib-successori N` | bounded global successor cache; default 0 after a measured regression |
| `--lettore-db egdb|raw`, `--batch-db si|no` | fast reader versus independent raw twin; defaults `egdb` and `no` |
| `--stati-incrementali si|no` | algorithmic reuse of open estimates; literal refresh after cyclic activity |
| `--iniz costante|mobilita` | algorithmic initialization `(1,bf)` at OR, `(bf,1)` at AND |
| `--invecchiamento-tt si|no` | algorithmic age decay of replacement work; four extra bytes per entry |
| `--chiusura-periodica N` | algorithmic closure after N expansions, then doubling intervals; 0 disables |

Laboratory 1 (`docs/worklog/LAB_1_INITIAL_ESTIMATES.md`): every option is off by
default and changes only the numbers that guide the search (never a terminal,
a result or a certificate).

| Option | Purpose |
|---|---|
| `--lab-mobilita no|entrambi|or|and`, `--lab-mob-tetto K`, `--lab-mob-scala P` | mobility INIZ on both node kinds or one, capped at K, scaled to P % |
| `--lab-valutazione no|materiale|quiete`, `--lab-val-a A`, `--lab-val-b B` | evaluation class -2..+2 for X (material; or forced captures resolved and database values where covered): additive weight A on the cheap side, multiplicative weight B on the mobility side |
| `--lab-profondita D` | `(p, q) * (1 + depth / D)` |
| `--lab-rimescolo R`, `--lab-rimescolo-fattore F` | after R reversible plies on the path, `dn *= F` |
| `--lab-tca-limite K` | at most K consecutive TCA threshold raises on the path |
| `--lab-tca-stretto si|no` | old child iff `md(c) < md(n)` |
| `--lab-parita ordine|progresso` | on ties, an irreversible child (capture, man move) first |
| `--diagnosi si|no` | writes `diagnosi.txt`: expansions by depth, TCA counts, the deepest path |

`dama_solver campiona-gioco <n> <min plies> <max plies> <seed> <min pieces> <max pieces> [<depth> <imbalance>]`
prints quiet positions from seeded "plausible" games (short alpha-beta on
material); `tests/lab1_banco.py` runs `tests/lab1_insieme.txt` (both goals,
tuning half T and held-out half V, databases 2-8 or 2-10), `tests/lab1_diagnosi.py`
tabulates the diagnostics. `-DSOLVER_TEST_LAB1_OPZIONI="..."` reruns the
behavioural suite with those options (tests `lab1_*`).

With mobility and quiescence both enabled, `Instance::iniz_mobilita_valore`
shares the root capture list between counting and evaluation. Each complete
evaluation still has its own 256-node allowance, visits the same children in
the same order, and returns the same value. There is no evaluation cache.
The section timers `iniz`, `quiete` and `database_iniz` together measure the
cost of initial numbers. `solver_tt_replay` is a cluster measurement tool:
full buckets and a fixed stream of misses/replacements at all sizes, optional
private reporter fork, CPU and page faults reported as CSV.

`SOLVER_TT_COMPATTA` selects two hot cache lines per bucket plus an exact work
side array. Logical capacity, full keys, locking, replacement and total nominal
allocation remain unchanged. `SOLVER_TT_SIMD` selects the separately tested SSE2
key-comparison experiment with a portable C++ twin. They are off by default and
mutually exclusive with the earlier split-line layout.

`SOLVER_TT_CONTROL` (off by default) adds one conservative occupancy byte per bucket. A clear
bit implies an Empty slot; a set bit still requires checking state and full key.
The replacement scan is unchanged (a completely empty bucket directly chooses
slot zero). `selftest` compares lookups with a separate four-entry C++ scan.
The extra summary bytes are included in `tt_byte`.

`SOLVER_TEST_INCREMENTAL`, `SOLVER_TEST_MOBILITY`, `SOLVER_TEST_AGING` and
`SOLVER_TEST_PERIODIC` add executions of the behavioral suite through wrappers
that enable the respective option. The original suite, frozen reference counters,
mutation tests and certificate checkers remain unchanged. `lettori_database`
compares raw, fast scalar and fast batch through the actual solver Instance.

| File | Content |
|---|---|
| `src/common.hpp/.cpp` | `Key` (13-byte key of CERTIFICATE_SPEC 5.5.2 as integers), INF/MAXF and saturated sum (3.3), values, `non_perde`/`perde`, classification type, SHA-256 (egdb_raw's), atomic writes, text tokenizer |
| `src/instance.hpp` | abstract instance interface (8.1, S16) |
| `src/instance_graph.cpp` | abstract graph of CERTIFICATE_SPEC 5.2 |
| `src/instance_dama.cpp`, `src/dama_keys.hpp` | dama instance: `ordered_children` from core's `generate_solver_successors` (3.11 order, hashes), `successors` = old path sorted by key, `classifica` (8.2) with kingsrow2 / finta / nessuno and ablation (8.4), core→egdb_raw conversion |
| `src/lemmas.*` | lemma file (2.5) |
| `src/tt.*` | transposition table (5): 40-byte entries, buckets of 4, replacement order of 5.3, locks; entries reached through a handle (`TTEntry`) so that the split-line layout can be compared (`-DSOLVER_TT_RIGHE=ON`, experiment); bucket index without division (`FastMod`), prefetch, transparent huge pages chosen by budget |
| `src/flatmap.hpp` | open-addressing hash map keyed by `Key` (archive, path, PEND index, closure graph): one control byte per slot, full key compared |
| `src/prof.*` | optional rdtsc section timers (`-DSOLVER_PROFILE=ON`; zero cost when off) |
| `src/search.hpp/.cpp` | session, `stato` (3.5), numbers/outcome/choice/thresholds (3.6), `MID` (3.7), `USCITA` (3.8), `RICERCA` (3.9), TCA (4.2), guard (4.3.1), PEND (4.4), archive writes (6.2), budgets (2.4), internal checks (10.6) |
| `src/closure.cpp` | `CHIUSURA` (4.3.2): explicit graph, greatest fixed point, least fixed points with ranks and with hints, forced expansions |
| `src/extract.cpp` | `ESTRAI_NP`/`ESTRAI_PE` (6.4, 6.5), `MANCANTE` + supplementary searches + `RICOSTRUZIONE_PE` (6.6), per-child data (2.6), `indizio.txt` |
| `src/certio.*` | certificate text writer/reader (CERTIFICATE_SPEC 5.3), binary writer/reader (5.5, canonical form) |
| `src/selfcheck.*` | self-check (6.8) from the written file, with `core` and `classifica` |
| `src/output.cpp`, `src/job.hpp` | a whole job: search, extraction, writing, self-check, children certificates (6.9), `esito.txt`, `statistiche.txt` (9), `configurazione.txt` (9.5) |
| `src/stats.*` | all counters of 9.1–9.4, in a fixed order |
| `src/simple_solver.*` | the trivial solver of 10.5 (separate library, no shared code with MID/table/archive/PEND) |
| `src/main.cpp` | command line; runs on a thread with a 1 GiB stack (3.7) |
| `src/selftest.cpp` | unit tests (`dama_solver selftest`) |
| `tools/rules_hash.cpp` | build-time rules hash (CERTIFICATE_SPEC 5.1) |
| `tests/*.py`, `tests/run_all.sh` | test sets of section 10 (below) |

## SOLVER.md → code

| Section | Where |
|---|---|
| 2.1 session, call | `Session` (search.hpp); `run_job` (output.cpp) |
| 2.2 outcomes | `Esito`, `RootResult`; `run_job` turns failed extraction/self-check into IGNOTO |
| 2.3 modes, `certifica_perde` | `Session::term_of`, `mode_certo`; `Session::solve` |
| 2.4 budgets | `Session::budget_expansion`, `check_time`, `begin_extraction_budget`; memory check in `run_job` |
| 2.5 lemmas | `Lemmas` (lemmas.cpp); `child_state`, `closure`, `extract_np/pe` (exits), self-check point 4 |
| 2.6 per-child data | `Session::child_data`, `track_` updated in `mid`; `indizio_report` |
| 2.7, 9 statistics | `Stats` (stats.hpp), counters incremented where the event happens |
| 2.8 executable, files, exit codes | main.cpp, output.cpp |
| 3.1 terminals | `Session::term_of`, `classify_counted` |
| 3.2 states | `Kind`, `ChildState`, `Outcome` |
| 3.3 arithmetic | `sat_add` (common.hpp), `Session::threshold_g` (128-bit 1+ε) |
| 3.4 INIZ | `Session::iniz` (base (1,1); test hook random) |
| 3.5 `stato` | `Session::child_state` |
| 3.6 numbers, outcome, choice, thresholds | loop of `Session::mid`, `Session::compute_outcome` |
| 3.7 MID | `Session::mid` |
| 3.8 USCITA | `Session::exit_activation` |
| 3.9 outer loop | `Session::search_root` |
| 3.11 order | `DamaInstance::ordered_children` (core's ordered generator), `DamaInstance::successors` (sort by key), graph order |
| 4.1 repetition | `child_state` (path check first) |
| 4.2 TCA | `mid` (old children, `inc`, md update, threshold increase) |
| 4.3 guard, closure, final closure | `guard_iteration`, `progress` (E1 in `mid`/forced expansions, E2 in archive writes, E3 on INDIZIO), `Session::closure`, `search_root` |
| 4.4 PEND rules | `Pend`, `exit_activation` (discharge / lowering / truncation) |
| 4.4.3 invariants (checked) | `Session::check_invariants` (with `--controlli-interni`) |
| 4.5, 4.7 what enters table/archive | `arch_add_component`, `arch_add_pe` (refuses non-certain children), `tt_copy` |
| 5 table | `TT` (tt.cpp) |
| 6.1–6.3 archive | `Session::arch` (append-only), `archivio_pieno` in `budget_expansion` |
| 6.4–6.6 extraction | extract.cpp |
| 6.7 writing | certio.cpp (`write_text`, `write_binary`), `Session::extract` (database line S13, refs) |
| 6.8 self-check | selfcheck.cpp, `write_and_check` (output.cpp) |
| 6.9 children certificates | `run_job` |
| 7 colours | none (S15): keys are not canonised, goal bit unused |
| 8.1 instance | instance.hpp, instance_graph.cpp, instance_dama.cpp |
| 8.2 valid leaf | `DamaInstance::classify` (steps 1–8 in order) |
| 8.4 ablation | step 5 of `DamaInstance::classify`; the full database identity is declared |
| 8.5 equivalence tests | tests/test_classifica_db.py |
| 10 test plan | tests/ (table below) |

## Tests

| CTest name | Script | SOLVER |
|---|---|---|
| `selftest` | `dama_solver selftest vectors.tsv` | units: `FastMod` against `%` (edge and random cases), `FlatMap` against `std::map` (200 000 random operations, erase while iterating), table handle (side bit, flags, fresh entry = baseline default), keys, saturation, core→egdb_raw conversion (bijection + the 377 vectors of `egdb_raw/tests/data/vectors.tsv`: Gilbert's bitboards and side to move), PEND, table replacement/locks, certificate I/O, 4.6 case 1 step by step (incl. step 6 in the same session) and case 2, trivial solver on case 5 |
| `figli_generatore` | `dama_solver confronta-figli 10000000 20261113` | the search generator (core's `generate_solver_successors` through the dama Instance) against the old conversion path (same keys, same order) and `key_hash` of every child, on 10^7 positions from random games and thinned-out variants |
| `grafi_obbligatori` | test_grafi.py | 10.4 C1 (both successor orders × immediate/deferred × TCA × ε ∈ {0, 1/4} × table 4 / 2^16, both roots and goals, `condizionali_scartati ≥ 1`, no NON_PERDE record for G_W), C2, C3 (+150 generated chain variants), C3 mutation (`conserva`) refused, C4 mutation (`senza-abbassamento`) refused, C4 family with the correct solver |
| `grafi_corpus` | test_grafi.py | 10.1 on the 15 graphs of `corpus/certificati/grafi`, every node, both goals and modes; C7 with L ∈ {1, 10, 10^6}, Q ∈ {1, 64}, immediate and deferred |
| `grafi_casuali` | test_grafi.py | 10.1 on 3000 random graphs (1–12 nodes) and 500 (13–200 nodes) of `ref/generatore.py`, rotating 9 configurations (deferred, TCA off, ε, random INIZ, L = 1 / 10, internal checks) |
| `differenziale` | test_differenziale.py | 10.5 on 600 random graphs (1–30 nodes) and 150 real positions (2–4 pieces, no database and a 2-piece fake table); trivial fixed point vs the literal recursion vs the oracle |
| `robustezza` | test_robustezza.py | 10.6 (tiny tables, ε, deferred, TCA, random INIZ, internal checks, determinism, budgets 1–200), 10.7 (missing pieces 1/10/50 %, writing errors, binary == `dama_verify converti`), lemmas (2.5) with `--pacchetto` |
| `reali_V` | test_reali.py | 10.2: every 2-piece position (truth: oracle on the closed set of positions with ≤ 1 piece per side) + 3/4-piece sample + R1–R5; no database and a certified 2-piece fake table |
| `classifica_database` | test_classifica_db.py | 8.5.1–8.5.4 (needs `DAMA_EGDB_DIR`, else SKIPPED; 8.5.3 always) |
| `ablazione_A` | test_ablazione.py | 10.3 / 10.8 with the quotas of DESIGN 8 ter 3 (needs `DAMA_EGDB_DIR`, else SKIPPED) |
| `contatori_benchmark` | test_contatori_benchmark.py | optimisation: the 14 benchmark jobs give the baseline's counters, certificate (without the `generatore` line) and `figli.txt`; certificates checked by `dama_verify` (the 6 database jobs need `DAMA_EGDB_DIR`) |

Every certificate produced by a test goes through `dama_verify cert` (`--grafo`,
`--db finta` or `--db kingsrow2`, `--pacchetto` for lemmas) and the test fails
unless the first line is `VALIDO`; certificates of the abstract instance and of
the fake tables also go through the Python checker of `ref/` (in process), which
must give the same verdict. Temporary files live in `~/dama-build/solver/test_tmp`
and are removed (`DAMA_SOLVER_TIENI=1` keeps them). `DAMA_SOLVER_SCALA` scales the
generated sets.

## Results (2026-11-13, logs in `~/dama-build/solver/*.log`)

All on the development PC (Intel i5-8350U, 4 cores / 8 threads, WSL 2, 7 GB, g++ 15.2
Release `-O3`; g++ 13.3 is not installed in this WSL, the code uses only C++20 that
g++ 13 supports), **while another job used all 8 hardware threads** (load 9–12):
absolute times are pessimistic.

| Set | Jobs | Certificates checked | Result |
|---|---|---|---|
| selftest | — | — | 2004 checks, 0 failed (377/377 egdb vectors) |
| obbligatori (C1–C5, mutations) | 7 928 | 2 982 distinct, dama_verify + ref | all as expected; both mutations refused (`E_RISPOSTA_MANCANTE`) |
| corpus (15 graphs × 6 guard settings × 2 evaluations) | 3 408 | 146 distinct, both checkers | all agree with the oracle |
| casuali (3000 graphs 1–12 nodes, 500 graphs 13–200 nodes) | 281 656 | 141 305 distinct, both checkers | all agree with the oracle (10.1 rules), never IGNOTO |
| differenziale | 38 212 comparisons | 36 579 (dama_verify) | df-pn = trivial solver everywhere; 64 real cases skipped (explicit graph > 5·10^4); fixed point = recursion on 6 312 checks; = oracle on 310 |
| reali_V (all 6 976 2-piece positions + 155 sample 3/4-piece + R1–R5, both goals and modes, no database and certified 2-piece table) | 57 024 | 57 024 (dama_verify), 29 938 (ref) | all equal to the oracle |
| robustezza | ~47 000 | 38 942 + 24 binary + 130 with lemmas | all valid; determinism 1 497 files identical; budgets 1–200 clean; 906 recoveries by supplementary search, 1 RICOSTRUZIONE_PE, no invalid certificate; injected errors found by the self-check and refused by dama_verify with the expected codes; binary writer = `dama_verify converti` (12/12) |
| classifica_database | — | — | 8.5.2 counts equal to COHERENCE_SCAN_RESULTS for 2, 3, 4 pieces (e.g. 4 pieces: 12 418 632 positions, 30 974 / 1 916 258 / 1 118 308 / 3 464 698 / 2 690 306 / 3 198 088); 8.5.1 21 positions (3 per piece count 2–8) equal to `dama_verify scansione dettaglio`; 8.5.3, 8.5.4 OK |
| ablazione_A (k = 3–5, 20 cases per stratum, m = 1, 2, cap 60 s per job, guard 10^4) | 720 | 681, all `VALIDO` with `--db kingsrow2` | quotas met everywhere except 3 strata at k = 5 (below) |

**Rerun after the errata of SOLVER 13** (default guard 10^4, `--max-attivazioni`,
zero-cost terminals; at most 2 processes): selftest 2004/0; obbligatori OK (2 982
certificates, both mutations refused, C5 with TCA off solved through 2 stalls);
corpus OK (146); casuali at `DAMA_SOLVER_SCALA=0.2` (600 + 100 graphs, 58 960 jobs,
29 566 certificates, both checkers) OK; differenziale OK (38 212 comparisons,
36 579 certificates); robustezza OK (same counts as above); ablazione_A with the
new script at k = 3–4, 5 cases per stratum, 2 processes: 80/80 solved, 120
certificates valid. V2 was not rerun: it already used L = 10^4.

Set A solved fractions (solved / cases; "perde" = PERDE certified in mode `certo`):

| m | goal | label | k = 3 | k = 4 | k = 5 |
|---|---|---|---|---|---|
| 1 | B | non_perde | 20/20 | 20/20 | 20/20 |
| 1 | B | perde | 20/20 | 20/20 | 16/20 (quota 95 %: **fails**) |
| 1 | W | non_perde | 20/20 | 20/20 | 20/20 |
| 1 | W | perde | 20/20 | 20/20 | 11/20 (**fails**) |
| 2 | B | non_perde | 20/20 | 20/20 | 16/20 |
| 2 | B | perde | 20/20 | 20/20 | 16/20 |
| 2 | W | non_perde | 20/20 | 20/20 | 18/20 |
| 2 | W | perde | 20/20 | 20/20 | 13/20 (quota 80 %: **fails**) |

465 NON_PERDE and 216 PERDE certificates, all valid; no alarm (no PERDE against a
`non_perde` label, no NON_PERDE against a `perde` label). The unsolved cases are
IGNOTO by the 60 s cap (`budget_tempo`) or by `max_profondita` (100 000: paths of
more than 10^5 plies in 5-piece king endgames; one case retried with no depth
limit reached depth 174 137 and exhausted 10^7 expansions). 6–8 pieces were not
run locally.

**Plainly: the k = 5 PERDE strata miss the quota (m = 1: 16/20 and 11/20 against
95 %; m = 2: 13/20 against 80 %) under the 60 s cap per job used here. The spec
budgets alone (10^7 expansions for m = 1, 10^8 for m = 2, about 3 and 30 minutes
per job at the measured speed) were NOT run locally, nor were k = 6–8.** The
thresholds are not weakened: the test fails on these strata.

### Set A on the cluster (spec budgets, k up to 8)

```sh
P=<checkout of the project>
cmake -S "$P/solver" -B ~/dama-build/solver -DCMAKE_BUILD_TYPE=Release && cmake --build ~/dama-build/solver -j
DAMA_EGDB_DIR="$P/third_party/kingsrow_italian/db_2_8/dati/app" \
DAMA_SOLVER_A_PEZZI=3-8 DAMA_SOLVER_A_CASI=20 DAMA_SOLVER_A_M=1,2,3 \
DAMA_SOLVER_A_MAX_ESPANSIONI=spec DAMA_SOLVER_A_MAX_SECONDI=0 \
DAMA_SOLVER_A_PROCESSI=32 DAMA_SOLVER_A_MIB_TABELLA=1024 \
DAMA_SOLVER_A_USCITA=$HOME/ablazione_report \
python3 -I -B "$P/solver/tests/test_ablazione.py" --solver ~/dama-build/solver/dama_solver \
        --verify ~/dama-build/verify/dama_verify --root "$P"
```

`DAMA_SOLVER_A_MAX_SECONDI=0` removes the time cap (only the spec budgets in
expansions remain; deterministic); `DAMA_SOLVER_A_PROCESSI` is the number of
`dama_solver lotto` processes (and of parallel `dama_verify` checks); each process
holds a table of `DAMA_SOLVER_A_MIB_TABELLA` MiB plus up to 1 GiB of archive, so
size it on the memory of the node. `DAMA_SOLVER_A_QUOTE_GLOBALI=1` also enforces
>= 1000 NON_PERDE and >= 300 PERDE certificates. Reports: `strati.tsv` (per
m × goal × label × k: solved, total, fraction, quota, median and max expansions,
expansions per second, outcome reasons) and `lavori.tsv` (one line per job).

## Benchmark (baseline for the optimisation work)

`tests/benchmark_posizioni.txt` is a frozen list of 14 jobs (8 without database, 6
with the real database under ablation), each with a fixed expansion budget;
`tests/benchmark.py` runs them serially, one fresh process each, in the reference
configuration, and prints per job: outcome, expansions, search seconds,
expansions/s and the main counters (re-expansions, activations, MID iterations,
classifications, database reads, discarded conditionals, stalls, closures,
maximum depth, replacements, archive records, times, peak RSS). With an expansion
budget the counters are deterministic; only times vary.

```sh
DAMA_EGDB_DIR=<db folder> python3 -I -B solver/tests/benchmark.py \
    --solver ~/dama-build/solver/dama_solver --tsv bench.tsv
# under a profiler, e.g.:  --prefisso "perf record -g -o perf.data --"
```

Reference run (2026-11-13, i5-8350U under load 9–12, one process; counters are
deterministic, times are not; b12–b14 end IGNOTO: budget, budget, `profondita`):

| id | esito | espansioni | secondi_ricerca | espansioni_al_s | riespansioni | letture_database | condizionali_scartati | stalli | profondita_max |
|---|---|---|---|---|---|---|---|---|---|
| b01 | NON_PERDE | 32955 | 0.165 | 199941 | 32008 | 0 | 8609 | 1 | 98 |
| b02 | NON_PERDE | 456 | 0.011 | 42423 | 257 | 0 | 81 | 0 | 26 |
| b03 | PERDE | 35549 | 1.115 | 31880 | 20040 | 0 | 2984 | 0 | 762 |
| b04 | NON_PERDE | 333732 | 2.180 | 153060 | 302233 | 0 | 11471 | 1 | 288 |
| b05 | NON_PERDE | 61486 | 0.671 | 91649 | 47228 | 0 | 3175 | 0 | 103 |
| b06 | NON_PERDE | 3178 | 0.048 | 66221 | 1734 | 0 | 15 | 0 | 23 |
| b07 | NON_PERDE | 22130 | 0.334 | 66315 | 13728 | 0 | 2147 | 0 | 101 |
| b08 | NON_PERDE | 1000000 | 13.707 | 72953 | 522568 | 0 | 128906 | 1 | 13494 |
| b09 | PERDE | 712201 | 15.029 | 47390 | 349779 | 67326 | 132414 | 0 | 13380 |
| b10 | NON_PERDE | 256112 | 2.373 | 107949 | 227116 | 1055 | 3339 | 0 | 464 |
| b11 | PERDE | 24914 | 0.416 | 59921 | 11804 | 692 | 2078 | 0 | 825 |
| b12 | IGNOTO | 1000000 | 17.078 | 58555 | 295863 | 332149 | 110502 | 0 | 72467 |
| b13 | IGNOTO | 1000000 | 23.193 | 43116 | 243681 | 303084 | 147138 | 0 | 91548 |
| b14 | IGNOTO | 599360 | 15.415 | 38881 | 91766 | 88889 | 138267 | 0 | 100000 |
| **totale** | | 5082073 | 91.735 | 55399 | | | | | |

### Optimisation work (docs/worklog/SOLVER_OPTIMISATION.md)

Pure-speed changes only (same expansions in the same order, same certificates);
the record of every experiment, the profile and the cluster commands are in the
document. Tools:

```sh
# equivalence with the baseline counters (also CTest `contatori_benchmark`)
python3 -I -B solver/tests/test_contatori_benchmark.py --solver <dama_solver> --verify <dama_verify> --root .
# A/B of two builds (CPU time per process, medians or minima, counters compared)
python3 -I -B solver/tests/benchmark_ab.py --base <old dama_solver> --nuovo <new dama_solver> [--ripetizioni 5] [--statistica minimo] [--lista F] [--solo b08,b12]
# per-section profile: build with -DSOLVER_PROFILE=ON, then
python3 -I -B solver/tests/benchmark_profilo.py --solver <profiled dama_solver> [--per-lavoro]
# optimised builds: portabile | nativo | cascadelake, optional lto, pgo
sh solver/tools/build_ottimizzato.sh <build dir> cascadelake lto pgo
```

`tests/benchmark_campagna.txt` is a second, longer benchmark (10–14 pieces, full
2–8 database without ablation, modes `certo` and `indizi`, 1 GiB table); `tests/benchmark_addestramento.txt`
is the PGO training set (positions different from the benchmark).

### Baseline speed (single thread, loaded machine)

- Search with immediate evaluation and the real database (5 pieces, ablation 3,
  mode `certo`, one job): **≈ 52 000 expansions/s**, 67 326 database reads in
  13.8 s; the sampled read time is ≈ 1.9 µs per read (0.9 % of the search time).
- Whole set A groups: 38 600 expansions/s and 8 500 database reads/s (k = 5, m = 1),
  65 000 expansions/s (k = 4, m = 1; fewer leaves).
- Database open (index parse of the 2–8 piece files on `/mnt/c`): ≈ 4–5 s per process.

### Measured behaviour worth knowing for the laboratory

- On real endgames df-pn + TCA thrashes through the conditional results: e.g.
  `B:WK1:B17`, goal B, mode `certo`, no database: 947 positions expanded for the
  first time, then 1 038 058 re-expansions and 607 169 discarded conditional
  results until the guard (L = 10^6) fired; the closure then solved it. With
  L = 10^3 / 10^4 / 10^5 the same job takes 12 604 / 32 955 / 139 005 expansions.
  The former reference L = 10^6 was far too large for these positions; the default
  is now 10^4 (SOLVER 13, decision 5).
- `tests/grafi/c5_ciclo_senza_tca.txt` (8 nodes, a random graph): with TCA off df-pn
  cycles forever (n0, goal W, mode `certo`) and is solved only through STALLO +
  CHIUSURA; with TCA on it takes 7 expansions.

## Choices where the specification was silent (or that deviate from it)

1. **Executable name** `dama_solver` (now also in SOLVER 1.4/2.8). Options and files are those of 2.8.
2. **Lemma at the root** is not used; the root is searched normally (now SOLVER 2.5/3.9, section 13 decision 2).
3. **Lemma usage** follows the type/goal of the cited certificate C (it is C that the exit must be compatible with, CERTIFICATE_SPEC 4.2); a lemma line whose type/goal is not implied by C's is refused as a usage error.
4. **`certifica_perde`**: before relaunching in mode `certo` the INDIZIO entries of the table are dropped (they mean "refuted by a hint", which mode `certo` must never return, 3.10); NON_PERDE / PERDE archive records stay (valid in both modes).
5. **Budget check before the expansion**: `BUDGET.espansione()` is called after the path push and lock (as in 3.7) but *before* generating the successors, so `max_espansioni` is never exceeded. Forced expansions of the final closure and supplementary searches use the extraction budget (counted in `espansioni` and `espansioni_supplementari`).
6. **Archive full / PEND full** are checked at every expansion and before additions. MID checks before leaving its protected activation, so an interruption still truncates PEND and unlocks the path. An NP component enters the archive whole or not at all; closure checks before inserting it.
7. **MID on an entry not classified** (deferred mode, or an immediate-mode entry replaced between `stato` and `MID`) classifies it first and returns the terminal outcome if it is one; the precondition of 3.7 is thus enforced, not assumed.
8. **Stale archive copies** (TT state `DIM`/`CONF` without the archive record — possible only with injected missing records, 10.7) are reset to `APERTO` with INIZ: only the archive is trusted.
9. **Table full**: when a bucket is all locked, `MID` works on a local entry for that activation (`inserimenti_falliti`).
10. **Table entries**: 40 bytes as in 5.2 (16-byte key field with padding, state, flags, md, lavoro, pn, dn); zero-filled anonymous mappings aligned to 2 MiB for large tables, aligned heap memory for small ones; occupancy counted incrementally. Transparent huge pages (`MADV_HUGEPAGE`) from the start when the job has a long budget (`max_espansioni` 0 or >= 4*10^6, and `max_secondi` unset or >= 30), never otherwise, so that a short job never pays the zeroing of 2 MiB pages (a later in-place promotion with `MADV_COLLAPSE` exists but did not pay on the cluster); `DAMA_SOLVER_PAGINE_GRANDI` overrides (0 never, 1 at once, N after N expansions). `--voci-tabella N` (test only) overrides `--mib-tabella` to get 4, 16, 256 entries (10.6). The state byte of the default layout also holds a 5-bit generation (0 in a fresh table, where nothing changes); it lets the fork server reuse a table's memory for the next job without zeroing it (docs/worklog/WORKER_PER_JOB_COST.md).
11. **Closure**: `md` of entries created by the closure = BFS depth; `max_nodi_chiusura` default = `mib_archivio`·2^20/256; the ranks of A are computed by stages (each node enters after all the successors it needs), witness of a Y node = successor of minimal rank. E3 also counts a terminal-hint leaf the first time it enters the table.
12. **Supplementary searches (6.6)**: each gets the whole residual extraction budget (the "equal parts" of 6.6 are not defined when the number of missing pieces is unknown in advance), at most `max_ricerche_supplementari`.
13. **Database line**: `nessuno` when no `foglia` record (S13); in ablation the identity of the full database opened (8.4, DESIGN 8 ter 4). The self-check refuses a declared database without `foglia` records.
14. **Records order**: text = emission order (root first); refs sorted by hash in both formats; binary canonical (5.5.5), checked equal to `dama_verify converti`.
15. **`figli.txt`**: one line per child (and grandchild with `--profondita-dati 2`), `chiave valore` pairs; `classe` with `_` instead of spaces; a child is `APERTO` if it has a table entry or was activated, `NON_VISITATO` otherwise. Children certificates go to `figli/<sha>.txt|.bin`.
16. **`indizio.txt`**: hint leaves reached from the root by following refuted children (no witnesses are stored in the table), plus a principal variation.
17. **`database_indice_byte`**: RSS growth while opening the selected database reader; this includes resident mappings and is not an exact allocation count.
18. **Deep recursion**: the whole program runs on a thread with a 1 GiB stack (address space; pages touched as needed) and `max_profondita` (100 000) is an `INTERRUZIONE(profondita)`, i.e. IGNOTO with reason `profondita` unless the final closure solves the root.
19. **Guard**: the default is now L = 10^4 (SOLVER 13 decision 5; it was 10^6). `DAMA_SOLVER_GUARDIA` overrides it in the real-position tests.
20. **Terminal children that cannot be stored**: when `MID(c)` returns a terminal found by classification and the table could not keep it (bucket full), the parent remembers it for the rest of its activation (terminals are path-independent, 3.1). Without this, deferred evaluation with a 4-entry table looped: 1 114 780 activations for 5 004 expansions in one job. The clock is also checked every 1024 MID iterations and every 1024 closure nodes; `--max-attivazioni N` (default off) is a hard cap on MID activations (`IGNOTO budget_attivazioni`). All now in SOLVER 2.4/3.7 (section 13 decision 3).

## Problems found in the specification (resolved)

The findings of the first implementation were decided by the coordinator and are
now in `docs/SOLVER.md`, section 13 ("Errata e decisioni dopo l'implementazione
di base"), with the body text corrected: (1) walk-through of 4.6 case 5 vs the
thresholds of 3.6 (corrected; new case 6 = the C4 graph); (2) lemma at the root
ignored; (3) zero-cost terminal activations, clock on iterations, `max_attivazioni`;
(4) the false C7 claim removed; (5) default guard 10^4, L and Q laboratory
parameters; (6) INDIZIO entries dropped by `certifica_perde`; (7) `max_profondita`
outcome explicit, open question D10. The proofs of 4.4.3 and 4.3.4 were re-read
without finding a counter-example; the invariants (a)–(c) are checked by brute
force after every exit with `--controlli-interni`, with no violation.
