# Documentation index

Everything here is in English. The two original Italian texts whose exact bytes matter are in
[`italian/`](italian/README.md), for anyone who wants to check their digests; an identical copy of each also has to stay in this
folder, because the frozen programs read them from here.

## Read these first

| document | what it tells you |
|---|---|
| [The technical note](note/italian-draughts-is-a-draw.pdf) ([source](note/italian-draughts-is-a-draw.md)) | the claim, how the proof works, what is assumed, how it was found |
| [Quick verification](QUICK_VERIFICATION.md) | what you can check in minutes, without the 404 GB of certificates |
| [Verification guide](verification/VERIFICATION_GUIDE.md) | the full check, from a small example to writing your own checker |
| [Where the data is](DATA_HOSTING.md) | how to download the certificates |

## Reference documents

| document | content |
|---|---|
| [RULES.md](RULES.md) | the rules of the game (English translation of the normative file [italian/REGOLE.md](italian/REGOLE.md)) |
| [DESIGN.md](DESIGN.md) | what is proved, what is trusted, the decisions taken and why |
| [CERTIFICATE_FORMAT.md](verification/CERTIFICATE_FORMAT.md) | the certificate format, precise enough to write a checker from scratch |
| [CERTIFICATE_SPEC.md](CERTIFICATE_SPEC.md) | the project's own specification of the certificates (English translation of [italian/CERTIFICATI.md](italian/CERTIFICATI.md)) |
| [MOVE_GENERATOR_CLI.md](MOVE_GENERATOR_CLI.md) | position notation and command line shared by the three move generators |
| [GUIDE.md](GUIDE.md) | the final certificates: where they are, what was run, the exact outputs |
| [EGDB_FORMAT.md](EGDB_FORMAT.md) | the file format of the Kingsrow endgame database |
| [COHERENCE_SCAN.md](COHERENCE_SCAN.md), [COHERENCE_SCAN_FAST.md](COHERENCE_SCAN_FAST.md), [COHERENCE_SCAN_RESULTS.md](COHERENCE_SCAN_RESULTS.md) | the scan that verified the database premise for 2 to 8 pieces: specification, fast engine, results |
| [LEAVES_9_10.md](LEAVES_9_10.md), [DESIGN_DB_9_10_VERIFICATION.md](DESIGN_DB_9_10_VERIFICATION.md) | the 9- and 10-piece positions the proofs rely on, and a design (not carried out) to verify them |
| [PERFT_COMPARISON_GILBERT.md](PERFT_COMPARISON_GILBERT.md), [SOURCE_COMPARISON_GILBERT.md](SOURCE_COMPARISON_GILBERT.md) | comparisons with Ed Gilbert's move counts and with his database reader |
| [SOLVER.md](SOLVER.md) | the program that searches for proofs (not trusted) |
| [CAMPAIGN.md](CAMPAIGN.md) | the computation that produced the two certificates, with its history (long) |

## Audits

Internal adversarial reviews, each with its findings and what was done about them.

| document | subject |
|---|---|
| [AUDIT_1_RULES.md](audit/AUDIT_1_RULES.md) | the rules of the game and their implementation |
| [AUDIT_2_CHECKER.md](audit/AUDIT_2_CHECKER.md) | the certificate checker (`verify/`, `dama_verify cert`) |
| [AUDIT_3_DATABASE.md](audit/AUDIT_3_DATABASE.md) | the endgame database, its reader, and the coherence argument |
| [AUDIT_4_CHAIN.md](audit/AUDIT_4_CHAIN.md) | from the artefacts to the statement "Italian draughts is a draw" |
| [AUDIT_5_SECOND_CHECKER.md](audit/AUDIT_5_SECOND_CHECKER.md) | independent second check of the real certificates (`secondo_controllo`) |

## Working logs

The folder [`worklog/`](worklog/) holds the notes written while the search programs were built and tuned. They are kept as a
record of what was tried and measured. **They are not needed to understand or to verify the proof.**

| document | subject |
|---|---|
| [ALTERNATIVES_OF_X.md](worklog/ALTERNATIVES_OF_X.md) | The alternatives of X |
| [BOOK_AS_GUIDE.md](worklog/BOOK_AS_GUIDE.md) | Kingsrow's opening book as an untrusted guide for the proof |
| [BOOK_EXITS.md](worklog/BOOK_EXITS.md) | The book exits: how much it costs to prove where the book ends |
| [BOOK_FORMAT.md](worklog/BOOK_FORMAT.md) | Format of the Kingsrow Italian opening book (`kr_italian.odb`) |
| [BOOK_SKELETONS.md](worklog/BOOK_SKELETONS.md) | Which book skeleton leaves the least work |
| [CHAIN_PROFILE.md](worklog/CHAIN_PROFILE.md) | Profile of the whole chain: manager, workers, certificates, verifier |
| [CORE_OPTIMISATION.md](worklog/CORE_OPTIMISATION.md) | Optimisation of core |
| [CORE_OPTIMISATION_2.md](worklog/CORE_OPTIMISATION_2.md) | Second optimisation of core |
| [CORE_RESERVE.md](worklog/CORE_RESERVE.md) | The shared core reserve |
| [COST_PER_EXPANSION.md](worklog/COST_PER_EXPANSION.md) | Cost per expansion: fourth revision of the worker |
| [DATABASE_OPENING.md](worklog/DATABASE_OPENING.md) | Opening the database without paying for it: reading on first use and shared index |
| [DATABASE_OPENING_REVIEW.md](worklog/DATABASE_OPENING_REVIEW.md) | Review of the database opening |
| [EGDB_OPTIMISATION.md](worklog/EGDB_OPTIMISATION.md) | Optimisation of the EGDB reader |
| [EGDB_OPTIMISATION_2.md](worklog/EGDB_OPTIMISATION_2.md) | Second optimisation: complete database, 2–10 pieces |
| [ENGINE_DIAGNOSIS.md](worklog/ENGINE_DIAGNOSIS.md) | The engine of the solution: diagnosis and interventions (the «punta» pass) |
| [EXISTING_CODE.md](worklog/EXISTING_CODE.md) | Existing code: what we can reuse and whom to learn from |
| [EXTERNAL_REVIEW_1.md](worklog/EXTERNAL_REVIEW_1.md) | First external review of the design document (by Astra), 16 points |
| [FAST_EGDB_READER.md](worklog/FAST_EGDB_READER.md) | Fast database reader (`egdb/`) |
| [GROWING_TABLE.md](worklog/GROWING_TABLE.md) | Review and the table that grows |
| [JOB_CONTINUATION.md](worklog/JOB_CONTINUATION.md) | Continuing jobs instead of restarting them |
| [KINGSROW_ON_THE_CLUSTER.md](worklog/KINGSROW_ON_THE_CLUSTER.md) | Kingsrow on the cluster, under Wine |
| [LAB_1_INITIAL_ESTIMATES.md](worklog/LAB_1_INITIAL_ESTIMATES.md) | Laboratory 1: initial estimates and the shape of the search |
| [LAB_2_LEARNED_ESTIMATES.md](worklog/LAB_2_LEARNED_ESTIMATES.md) | Laboratory 2: initial estimates learned from solved jobs |
| [LAST_EXIT_DIAGNOSIS.md](worklog/LAST_EXIT_DIAGNOSIS.md) | The last open Black exit: where the cores go (read-only diagnosis of the attempts' traces, 21 November) |
| [MANAGER_FOR_THE_PILOT.md](worklog/MANAGER_FOR_THE_PILOT.md) | The manager for the pilot |
| [MANAGER_REVIEW.md](worklog/MANAGER_REVIEW.md) | Review of the manager |
| [MANAGER_STALL.md](worklog/MANAGER_STALL.md) | The manager's stall |
| [MOVE_ORDERING.md](worklog/MOVE_ORDERING.md) | The order of X's moves |
| [PARALLEL_SAMPLE.md](worklog/PARALLEL_SAMPLE.md) | Wide sample: the hard exits as single parallel jobs |
| [PARALLEL_SEARCH_BRIEF.md](worklog/PARALLEL_SEARCH_BRIEF.md) | Brief for intra-job parallel search (shared table) |
| [PARALLEL_SEARCH_DESIGN.md](worklog/PARALLEL_SEARCH_DESIGN.md) | Shared df-pn search for hard exits |
| [PARALLEL_TIME_FLOOR.md](worklog/PARALLEL_TIME_FLOOR.md) | Parallel worker: time floor, contention and memory (investigation and corrections) |
| [SERIAL_TAIL.md](worklog/SERIAL_TAIL.md) | The single-core tail after the parallel team, inside the process |
| [SINGLE_CHAIN.md](worklog/SINGLE_CHAIN.md) | Single chain: the manager with the growing table |
| [SOLVER_OPTIMISATION.md](worklog/SOLVER_OPTIMISATION.md) | Optimization of the solver (`solver/`) |
| [SOLVER_OPTIMISATION_2.md](worklog/SOLVER_OPTIMISATION_2.md) | Second round of optimization of the solver |
| [SOLVER_OPTIMISATION_3.md](worklog/SOLVER_OPTIMISATION_3.md) | Third round of solver optimisation |
| [TABLE_LOCK.md](worklog/TABLE_LOCK.md) | Reducing transposition-table lock cost |
| [TABLE_SATURATION.md](worklog/TABLE_SATURATION.md) | Is the full table a cause of the extra work? (branch `opus/saturazione`, from `main` `9afbe45`) |
| [VERIFICATION_AND_STARTUP.md](worklog/VERIFICATION_AND_STARTUP.md) | Verification and process start/end of the parallel worker |
| [WASTED_WORK.md](worklog/WASTED_WORK.md) | Wasted work: second pass on the manager |
| [WORKER_PER_JOB_COST.md](worklog/WORKER_PER_JOB_COST.md) | The worker at per-job cost: table, memory, fixed costs |
| [WORKER_REVIEW.md](worklog/WORKER_REVIEW.md) | Review of the worker |
| [X_MOVE_RACE.md](worklog/X_MOVE_RACE.md) | Racing X's root moves only when the exit is late |

## Italian that remains, and why

The project was developed in Italian. The documents, the cluster scripts, and the comments in programs outside the trusted folders were translated; the
following remain in Italian.

| where | why |
|---|---|
| [`docs/italian/REGOLE.md`](italian/REGOLE.md) and its identical copy [`docs/REGOLE.md`](REGOLE.md) (the rules) | the SHA-256 digest of this file is written inside every certificate: changing one letter would make all 6,011 files refer to a different text. The copy in `docs/` is the one the frozen checker reads when it is compiled. Read [RULES.md](RULES.md) |
| [`docs/italian/CERTIFICATI.md`](italian/CERTIFICATI.md) and its identical copy [`docs/CERTIFICATI.md`](CERTIFICATI.md) (certificate specification) | the test corpus was extracted from its text, and the self-test in the frozen folder `ref/` repeats the comparison, reading the copy in `docs/`. Read [CERTIFICATE_SPEC.md](CERTIFICATE_SPEC.md) |
| `verify/`, `egdb_raw/` | frozen: they are byte for byte the checker and the database reader that were audited and that accepted the certificates; their git ids are recorded and checked |
| `core/`, `ref/` | frozen: the two other move generators, against which the checker's move generator was compared; their git ids are recorded too |
| terms in the certificate format, command-line options and program output (`scelta`, `NON_PERDE`, `VALIDO`, …) | they are part of the file format and of the recorded results; all explained in the [glossary](verification/VERIFICATION_GUIDE.md#6-glossary-italian--english) |
| names of files, folders, functions and variables, and messages printed by the (untrusted) search and test programs | programs, tests and recorded logs refer to them |
| `corpus/`, logs and raw results of past runs | they are data |

### Folder and program names

| name | meaning |
|---|---|
| `campagna` | campaign: the driver of the whole computation |
| `gestore` | manager: splits one hard position into many solver jobs |
| `lavoratore`, `lavoro` | worker, job |
| `risolutore`, `risolvi` | solver, solve |
| `verifica`, `verificatore` | check, checker |
| `misure`, `prove`, `strumenti` | measurements, tests, tools |
| `bianco`, `nero` | White, Black |
| `scheletro`, `uscita`, `ripiego` | skeleton (upper part of the proof), exit (a position where it stops and another certificate takes over), fallback |
| `libro`, `foglie`, `fette` | (opening) book, leaves, slices (positions with the same material) |
| `foglie_db`, `ordine_mosse`, `confronto_gilbert`, `gara` | database leaves, move ordering, comparison with Gilbert's source, race |
| `stato`, `registro`, `pronto`, `esito` | state, ledger, ready, outcome |

### Old document names

The frozen folders and the recorded logs refer to the documents by their earlier Italian names:

| earlier name | now |
|---|---|
| `docs/CERTIFICATI.md` | [italian/CERTIFICATI.md](italian/CERTIFICATI.md); English: [CERTIFICATE_SPEC.md](CERTIFICATE_SPEC.md) |
| `docs/ALTERNATIVE_DI_X.md` | [worklog/ALTERNATIVES_OF_X.md](worklog/ALTERNATIVES_OF_X.md) |
| `docs/APERTURA_DATABASE.md` | [worklog/DATABASE_OPENING.md](worklog/DATABASE_OPENING.md) |
| `docs/BLOCCO_DEL_GESTORE.md` | [worklog/MANAGER_STALL.md](worklog/MANAGER_STALL.md) |
| `docs/BLOCCO_TABELLA.md` | [worklog/TABLE_LOCK.md](worklog/TABLE_LOCK.md) |
| `docs/CAMPAGNA.md` | [CAMPAIGN.md](CAMPAIGN.md) |
| `docs/CAMPIONE_PARALLELO.md` | [worklog/PARALLEL_SAMPLE.md](worklog/PARALLEL_SAMPLE.md) |
| `docs/CATENA_UNICA.md` | [worklog/SINGLE_CHAIN.md](worklog/SINGLE_CHAIN.md) |
| `docs/CODICE_ESISTENTE.md` | [worklog/EXISTING_CODE.md](worklog/EXISTING_CODE.md) |
| `docs/CONFRONTO_PERFT_GILBERT.md` | [PERFT_COMPARISON_GILBERT.md](PERFT_COMPARISON_GILBERT.md) |
| `docs/CONFRONTO_SORGENTI_GILBERT.md` | [SOURCE_COMPARISON_GILBERT.md](SOURCE_COMPARISON_GILBERT.md) |
| `docs/CONTINUAZIONE_DEI_LAVORI.md` | [worklog/JOB_CONTINUATION.md](worklog/JOB_CONTINUATION.md) |
| `docs/COSTO_PER_ESPANSIONE.md` | [worklog/COST_PER_EXPANSION.md](worklog/COST_PER_EXPANSION.md) |
| `docs/DIAGNOSI_ULTIMA_USCITA.md` | [worklog/LAST_EXIT_DIAGNOSIS.md](worklog/LAST_EXIT_DIAGNOSIS.md) |
| `docs/EGDB_VELOCE.md` | [worklog/FAST_EGDB_READER.md](worklog/FAST_EGDB_READER.md) |
| `docs/FASCICOLO_RICERCA_PARALLELA.md` | [worklog/PARALLEL_SEARCH_BRIEF.md](worklog/PARALLEL_SEARCH_BRIEF.md) |
| `docs/FOGLIE_9_10.md` | [LEAVES_9_10.md](LEAVES_9_10.md) |
| `docs/FORMATO_EGDB.md` | [EGDB_FORMAT.md](EGDB_FORMAT.md) |
| `docs/FORMATO_LIBRO.md` | [worklog/BOOK_FORMAT.md](worklog/BOOK_FORMAT.md) |
| `docs/GARA_MOSSE_X.md` | [worklog/X_MOVE_RACE.md](worklog/X_MOVE_RACE.md) |
| `docs/GESTORE_PER_IL_PILOTA.md` | [worklog/MANAGER_FOR_THE_PILOT.md](worklog/MANAGER_FOR_THE_PILOT.md) |
| `docs/GUIDA.md` | [GUIDE.md](GUIDE.md) |
| `docs/INDAGINE_PAVIMENTO_PARALLELA.md` | [worklog/PARALLEL_TIME_FLOOR.md](worklog/PARALLEL_TIME_FLOOR.md) |
| `docs/INTERFACCIA_CLI.md` | [MOVE_GENERATOR_CLI.md](MOVE_GENERATOR_CLI.md) |
| `docs/KINGSROW_SUL_CLUSTER.md` | [worklog/KINGSROW_ON_THE_CLUSTER.md](worklog/KINGSROW_ON_THE_CLUSTER.md) |
| `docs/LABORATORIO_1_STIME_INIZIALI.md` | [worklog/LAB_1_INITIAL_ESTIMATES.md](worklog/LAB_1_INITIAL_ESTIMATES.md) |
| `docs/LABORATORIO_2_STIME_IMPARATE.md` | [worklog/LAB_2_LEARNED_ESTIMATES.md](worklog/LAB_2_LEARNED_ESTIMATES.md) |
| `docs/LAVORATORE_PER_LAVORO.md` | [worklog/WORKER_PER_JOB_COST.md](worklog/WORKER_PER_JOB_COST.md) |
| `docs/LAVORO_SPRECATO.md` | [worklog/WASTED_WORK.md](worklog/WASTED_WORK.md) |
| `docs/LIBRO_COME_GUIDA.md` | [worklog/BOOK_AS_GUIDE.md](worklog/BOOK_AS_GUIDE.md) |
| `docs/ORDINE_DELLE_MOSSE.md` | [worklog/MOVE_ORDERING.md](worklog/MOVE_ORDERING.md) |
| `docs/OTTIMIZZAZIONE_CORE.md` | [worklog/CORE_OPTIMISATION.md](worklog/CORE_OPTIMISATION.md) |
| `docs/OTTIMIZZAZIONE_CORE_2.md` | [worklog/CORE_OPTIMISATION_2.md](worklog/CORE_OPTIMISATION_2.md) |
| `docs/OTTIMIZZAZIONE_EGDB.md` | [worklog/EGDB_OPTIMISATION.md](worklog/EGDB_OPTIMISATION.md) |
| `docs/OTTIMIZZAZIONE_EGDB_2.md` | [worklog/EGDB_OPTIMISATION_2.md](worklog/EGDB_OPTIMISATION_2.md) |
| `docs/OTTIMIZZAZIONE_RISOLUTORE.md` | [worklog/SOLVER_OPTIMISATION.md](worklog/SOLVER_OPTIMISATION.md) |
| `docs/OTTIMIZZAZIONE_RISOLUTORE_2.md` | [worklog/SOLVER_OPTIMISATION_2.md](worklog/SOLVER_OPTIMISATION_2.md) |
| `docs/OTTIMIZZAZIONE_RISOLUTORE_3.md` | [worklog/SOLVER_OPTIMISATION_3.md](worklog/SOLVER_OPTIMISATION_3.md) |
| `docs/PROFILO_CATENA.md` | [worklog/CHAIN_PROFILE.md](worklog/CHAIN_PROFILE.md) |
| `docs/PROGETTO_RICERCA_PARALLELA.md` | [worklog/PARALLEL_SEARCH_DESIGN.md](worklog/PARALLEL_SEARCH_DESIGN.md) |
| `docs/PROGETTO_VERIFICA_DB_9_10.md` | [DESIGN_DB_9_10_VERIFICATION.md](DESIGN_DB_9_10_VERIFICATION.md) |
| `docs/PUNTA_MOTORE.md` | [worklog/ENGINE_DIAGNOSIS.md](worklog/ENGINE_DIAGNOSIS.md) |
| `docs/REVISIONE_APERTURA_DATABASE.md` | [worklog/DATABASE_OPENING_REVIEW.md](worklog/DATABASE_OPENING_REVIEW.md) |
| `docs/REVISIONE_GESTORE.md` | [worklog/MANAGER_REVIEW.md](worklog/MANAGER_REVIEW.md) |
| `docs/REVISIONE_LAVORATORE.md` | [worklog/WORKER_REVIEW.md](worklog/WORKER_REVIEW.md) |
| `docs/RISERVA_DI_CORE.md` | [worklog/CORE_RESERVE.md](worklog/CORE_RESERVE.md) |
| `docs/RISOLUTORE.md` | [SOLVER.md](SOLVER.md) |
| `docs/RISULTATI_SCANSIONE.md` | [COHERENCE_SCAN_RESULTS.md](COHERENCE_SCAN_RESULTS.md) |
| `docs/SATURAZIONE_TABELLA.md` | [worklog/TABLE_SATURATION.md](worklog/TABLE_SATURATION.md) |
| `docs/SCANSIONE.md` | [COHERENCE_SCAN.md](COHERENCE_SCAN.md) |
| `docs/SCANSIONE_VELOCE.md` | [COHERENCE_SCAN_FAST.md](COHERENCE_SCAN_FAST.md) |
| `docs/SCHELETRI_DEL_LIBRO.md` | [worklog/BOOK_SKELETONS.md](worklog/BOOK_SKELETONS.md) |
| `docs/TABELLA_CHE_CRESCE.md` | [worklog/GROWING_TABLE.md](worklog/GROWING_TABLE.md) |
| `docs/TRATTO_SERIALE_INTERNO.md` | [worklog/SERIAL_TAIL.md](worklog/SERIAL_TAIL.md) |
| `docs/USCITE_DAL_LIBRO.md` | [worklog/BOOK_EXITS.md](worklog/BOOK_EXITS.md) |
| `docs/VERIFICA_E_AVVIO.md` | [worklog/VERIFICATION_AND_STARTUP.md](worklog/VERIFICATION_AND_STARTUP.md) |
| `docs/audit/AUDIT_1_regole.md` | [audit/AUDIT_1_RULES.md](audit/AUDIT_1_RULES.md) |
| `docs/audit/AUDIT_2_verificatore.md` | [audit/AUDIT_2_CHECKER.md](audit/AUDIT_2_CHECKER.md) |
| `docs/audit/AUDIT_3_database.md` | [audit/AUDIT_3_DATABASE.md](audit/AUDIT_3_DATABASE.md) |
| `docs/audit/AUDIT_4_catena.md` | [audit/AUDIT_4_CHAIN.md](audit/AUDIT_4_CHAIN.md) |
| `docs/audit/AUDIT_5_secondo_controllo.md` | [audit/AUDIT_5_SECOND_CHECKER.md](audit/AUDIT_5_SECOND_CHECKER.md) |
| `docs/revisione_astra_1.md` | [worklog/EXTERNAL_REVIEW_1.md](worklog/EXTERNAL_REVIEW_1.md) |
| `docs/en/<name>.md` | the same document, in the column above |
| `scripts/RISULTATI_CONFRONTO_CERT.md` | [scripts/COMPARISON_RESULTS_CERT.md](../scripts/COMPARISON_RESULTS_CERT.md) |
