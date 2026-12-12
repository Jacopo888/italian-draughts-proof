> English translation of docs/CAMPAGNA.md as of commit c3577c1. The Italian original is the authoritative text.

# The campaign: from the book skeleton to a single certificate

Ledger of the «campaign» work (copy `dama-campagna`, branch `campagna/guida`, 16 November 2026).
Follows `docs/SCHELETRI_DEL_LIBRO.md` and `docs/USCITE_DAL_LIBRO.md`. **The campaign has not started**:
here are the tools, the tests on small material and the plan. The book only chooses the moves:
it never enters the proof.

## In short

- **Campaign guide** (`campagna/`, Python, standard library only): takes the skeleton of a
  goal and carries it to the end. Phase 1: one single job per exit. Phase 2: the manager
  on the exits left open, one at a time, with a time per exit. A durable ledger says
  for each exit how far it has got, with which certificate (digest) and where it is. It can be killed and
  restarted at any moment: nothing that has an accepted certificate is redone.
- **A single final certificate.** The skeleton is written in the existing format as a manager
  composition certificate: `scelta` ("choice") at the nodes of X, `tutte` ("all") at the opponent's nodes, `uscita` ("exit")
  towards the certificate of each exit. The **unmodified** checker accepts it from the root in
  a folder that contains only its closure. **The format is enough: no change is needed to
  `verify/`.**
- **Fallback.** If an exit does not close (lost, stalled, open after the time granted), the guide
  marks it forbidden and rebuilds the skeleton with the dynamic programming of the book: forbidden
  exits cost infinity, those already proved cost zero. So the move of X is changed only
  where needed (`--locale`: only the ancestors of the forbidden exits change) and the
  certificates already obtained are kept. One alternative at a time, only after a failure. Tested on the real
  book: two abandoned exits → one move changed, 13 new exits, of which however 11 hard. The
  policy (how many runs to grant, how much to sample the new lines) is a parameter still to be decided.
  Since 18 November there is also the user's **threshold rule** (§16: threshold per exit, other moves
  of the X parent only, doubling with resumption; always terminates). Measurement 37034 had a manager
  configuration defect, now corrected (§15).
- **Tests.** 10 local tests without database (real worker, manager and checker on abstract
  graphs and small positions), all passed. Tests on the cluster: jobs **36964** and **36974** on cpu02
  (§7.2): a single `VALIDO` ("valid") certificate for an internal node of White's skeleton (11 exits,
  closure only, unmodified checker), kill and resumption without redoing anything, the manager
  resumed after a kill, extended and stopped according to the rule, a fallback on the real book with its
  new exits worked. **No exit closed by the manager** on the cluster (the two attempted are
  hard: over 2.7–3.7·10¹⁰ expansions in 40 minutes); the closure of a manager exit inside the
  final certificate is proved only on the laptop.
- **Disk.** The certificates of the hard exits do not fit in `/work`: they live on the nodes' local disk.
  Only the closure of each exit's certificate is kept: 0.03–0.7 GB for a manager exit
  instead of the 7–8 GB of the state. Pool for the proof: White **≈ 130–200 GB** (35–490), Black
  **≈ 330–530 GB** (80–1 150); `/work` contains no certificates (§8).
- **Decisions are needed** on three things the wrappers do not do today: a persistent folder on the
  node's disk, copying certificates from one node to another, the long final check (§9).

## 1. The pieces and how they connect

```
libro (Kingsrow) --scheletri.py--> scheletro_libro.py --> scheletro (file di testo, X sceglie, avversario tutte)
                                                              |
                                  campagna.py crea / esegui --+--> fase 1: dama_solver risolvi (un lavoro per uscita)
                                                              +--> fase 2: dama_gestore (un bersaglio per lavoro da 28 core)
                                                              |        ogni certificato -> dama_verify cert (non modificato)
                                  campagna.py politica / ripiega --> nuovo scheletro (stessa programmazione dinamica)
                                  campagna.py componi ----------> UN certificato di testo + chiusura -> dama_verify cert
```

## 2. The skeleton

**Format** (`campagna/libcampagna/scheletro.py`): a text file.

```
SCHELETRO 1
istanza dama
obiettivo W
radice <FEN>
x <FEN> <FEN dopo la mossa scelta>        nodo di X: UNA mossa
y <FEN> <successore> <successore> ...     nodo dell'avversario: TUTTE le mosse legali
u <FEN> <A|B> <pezzi>                     uscita
fine
```

Nodes and exits are disjoint. Every successor cited is a node or an exit. A position
reached by two roads (transposition) appears only once. If an exit coincides with an internal
node, it is not an exit (the guide removes it). The skeleton is not trusted: the checker regenerates
all moves by itself.

**Where it comes from.** `campagna/scheletro_libro.py` uses `tools/libro/scheletri.py` (numpy, on the
laptop, where the book data are). It redoes the «original» skeleton of SCHELETRI §9: minimum
cost, closed floor −3, H = 10¹¹, base model. The replies outside the book are generated
with `ref/`.

**White, checked:** 540 X nodes, 530 Black nodes, **2 097 exits (1 991 A, 106 B)**,
exactly the 2 097 of `elenco_conferma.tsv` (`conferma_originale`). File digest
`799ed7e3…05a0`. Built in less than a minute. File in `_libro/scheletro_W.txt` (book
data: never in the repository).

## 3. The guide (`campagna/campagna.py`)

### 3.1 State and ledger

One state folder per goal (or per fragment):

| file | what |
|---|---|
| `CONFIG.json` | written once by `crea`: goal, job options, manager configuration, policy |
| `registro.log` | the ledger: one line per event, with CRC-32, fsync at every line |
| `scheletri/<sha>.txt` | every version of the skeleton |
| `certificati/<sha>.txt\|.bin` | the certificate pool, by content (hard links, no copies) |
| `lavori/<id>/` | folders of the single jobs (small: the certificate goes to the pool) |
| `gestori/<id>/` | manager state of a target, trajectory, minutes spent |
| `riassunto.txt`, `lanci.log` | small, rewritten at every event: they are retrieved while the job runs |

Ledger lines: `SCHELETRO`, `VERIFICA` (checker's verdict), `ESITO` (exit, phase,
outcome, digest, expansions, seconds, where), `CERTIFICATO` (digest, bytes, where), `VIETATA`,
`COMPOSIZIONE`. The state of each exit is a function of the ledger:

| state | when |
|---|---|
| `non_provata` | no outcome |
| `risolta_singolo` / `risolta_gestore` | `ESITO … NON_PERDE` with the certificate accepted (`VERIFICA … VALIDO`) |
| `da_gestore` | phase 1 ended on budget (`IGNOTO`) |
| `aperta` | phase 2 ended on time while the manager was moving |
| `ferma` | phase 2 stopped because the manager was not moving, or with nothing left to try |
| `persa` | `PERDE_INDIZIO` (or `PERDE`): X loses there, according to the hints |
| `errore` | two job errors |
| `vietata` | abandoned by the fallback |

A line truncated by a kill is discarded (and cut at the next write); a line
damaged in the middle stops the guide. A single writer per folder (`flock`).

### 3.2 Phase 1

One `dama_solver risolvi` job per exit, like `uscite_01_singoli.sh` and the confirmation sample:
mode `indizi`, 10⁸ expansions, growing table with a cap of 4 096 MiB, recommended options of the
lab, database 2–10, `--max-secondi 1800`. P jobs in parallel (24 on one node). A
`NON_PERDE` ("does not lose") goes at once to the unmodified checker; only if `VALIDO` does the certificate enter the pool
and the exit is solved.

**Resumption.** A job's folder is built in `<id>.tmp` and renamed only when the job has
finished. On restart the `.tmp` folders are deleted (jobs in flight: they are redone); a finished folder without
its `ESITO` in the ledger is taken as it is (not redone). Every child process dies with the guide
(`PR_SET_PDEATHSIG`).

### 3.3 Phase 2

The `da_gestore` exits, one at a time, each with the manager in the recommended configuration
(CATENA_UNICA §5: `pn`, window 168, continuation, chain 0, light report, losses
`indizio`, `dividi utile`, B0 = 10⁶, maximum budget 256 B0, worker with a cap of 4 096 MiB and growing
table; `esegui` with service, 28 processes, 400 sessions, snapshots, `--memoria-gb 160`,
anticipation, management by cost). Only through the command lines `dama_gestore crea / esegui /
stato`.

**Time per exit** (parameter `minuti2`, 100 in the pilot). Every `campiona2` seconds (180) the guide
reads `dama_gestore stato` (facts and decided jobs). At expiry: if in the last third of the run
the facts or the decided jobs have grown, the run is extended by `minuti2` (at most `estensioni2`
times, 1 as in the pilot: 100 → 200 minutes); otherwise `SIGTERM` to the manager and outcome `FERMA`. At the
end of the extensions, if it is still moving: `APERTA`. It is the rule of `pilota_uscite.py sorveglia`,
rewritten here without depending on that file.

**Closure.** If the manager closes: `rapporto.txt` is read, the closure of the root's certificate
is computed, copied (links) into a folder that contains only it, the checker
accepts it, the closure enters the pool, then **the manager's state is deleted** (7–8 GB). If the guide
is killed, the manager's state remains and the run resumes (the manager restarts from its ledger),
with the minutes already spent counted.

### 3.4 Fragments and cluster jobs

`campagna.py frammenta <stato> --frammenti K --fase 1|2` divides the exits to be done into K small state
folders (CONFIG, skeleton, list `bersagli.txt`, and what the main ledger knows about
those exits). Each fragment is a PBS job (`campagna/cluster/campagna_fase.sh`, labels
`campagna-1` … `campagna-4`, one per slot: the wrappers admit one job per label). The job
writes with `--specchio $OUT` the fragment's ledger and summary after every event: they are retrieved
with `sol_ritira.sh` while it runs. On the laptop `campagna.py unisci <principale> <registro>` brings
into the main ledger checks, outcomes and certificates (idempotent: twice = once).

## 4. The fallback (mechanism now, policy later)

1. `campagna.py politica <stato> --applica`: marks `VIETATA` every exit `persa`, `ferma`, in
   `errore`, or `aperta` after `insisti` manager runs. **`insisti` is the parameter of the
   policy** (today 1); the value will come from the pilot. `pulisci` then removes the manager states that
   nobody will resume (1.4–8 GB each).
2. `campagna.py ripiega <stato> --comando "<ricostruttore> --vietate {vietate} --dimostrate
   {dimostrate} --uscita {uscita}"`: the guide writes the list of forbidden exits and of those already
   proved, calls the rebuilder, checks the new skeleton (coherent, no forbidden exit
   inside) and installs it (`SCHELETRO` with generation + 1). It prints: exits kept (with
   certificate), new, removed, certificates that leave the proof, X nodes with the changed move.
3. The real rebuilder is `scheletro_libro.py`: the same dynamic programming as SCHELETRI
   §1.5, with three corrections taken from the ledger: **infinite cost** for the forbidden ones, **zero cost**
   for the proved ones (sunk cost), cost of a hard exit for those whose single job
   failed (`--difficili`). And with `--locale <scheletro attuale>`: **only the X nodes from which,
   inside the skeleton, a forbidden exit is reached change move** (its ancestors); the other X
   nodes keep their move. Command:
   `ripiega --comando "python3 -I -B campagna/scheletro_libro.py … --vietate {vietate} --dimostrate
   {dimostrate} --difficili {difficili} --locale {scheletro} --liberi {liberi} --uscita {uscita}"`
   (`{liberi}`: the X nodes changed by previous fallbacks, taken from the history of the skeletons in the
   ledger).
4. The new exits are `non_provata`: the round resumes from phase 1. The removed exits stay in the
   ledger and in the pool (they may become useful again), but they are not cited by the final certificate.

**Real fallback, on the book, with the results of job 36964** (on the laptop, 47 s; folder
`_libro_carico/campagna/ripiego_W2`). Into White's main state (2 097 exits) the
ledgers of the test are merged; the two B exits left open (one `ferma`, one `aperta` after a run)
become forbidden; then `ripiega`:

| variant | free X nodes | changed moves | exits | kept (with certificate) | new | removed (with certificate) |
|---|---:|---:|---:|---:|---:|---:|
| local, only what the ledger knows | 6 of 540 | 1 (`21-17` → `21-18`, above the root of B) | 2 075 | 2 062 (11) | **13** | 35 (11) |
| without `--locale`, ledger only | all | 1 (the same) | 2 075 | 2 062 (11) | 13 | 35 (11) |
| local, plus the 389 sample exits not solved at 10⁸ as `--difficili` | 6 | 1, higher up (3rd ply) | 2 414 | 1 635 (11) | 779 | 462 (11) |
| without `--locale`, with the sample | all | 15 | 3 138 | 246 (0) | 2 892 | 1 851 (22) |

What they say:

- **The mechanism works on the real book**: one move changed, the certificates of A (11) kept,
  those of B (11) out of the proof because they lie under the changed move. The check of the new
  skeleton passes; no forbidden exit inside.
- **Without `--locale` the flat optimum runs far away** as soon as the model knows a little more: 15 moves
  changed and 2 892 new exits for two failed exits. This is why `--locale` is recommended.
- **Even locally, knowing which exits are hard changes a lot**: the line of the 13 new ones has 10 exits already
  measured as not solved at 10⁸ (the test's ledger did not know it, the sample did); with that datum the
  dynamic programming goes up one move and brings 779 new exits, almost all never measured. It is the
  same extrapolation that SCHELETRI §9 refuted. **Policy decision**: how much to trust the
  model for exits never measured. With the real campaign phase 1 runs over all exits before
  every fallback, so the ledger will always know which ones are hard.

**Second round, after the sampling** (job 36974, §7.2: of the 13 new exits 11 are beyond 10⁸).
With those results merged, `ripiega` again, local, with `--liberi` (the X nodes already changed by a
fallback stay free, with their ancestors: the line taken can be revised): 4 free nodes, the
same move changed a second time (third choice of the book at that node), 36 new exits, 13
removed (2 with certificate). The round «fallback → phase 1 on the new ones → fallback» works on the real book;
I did not work it further (it is not the campaign).

Sequential by construction: no alternative of X is worked in parallel; a change happens only after
a failure. If no skeleton avoids the forbidden ones (the dynamic programming gives infinity at the
root), `ripiega` says so and changes nothing: the goal does not close with the book.

Synthetic test (§7.1): two fallbacks in a row on a hand-made graph. The first changes the move of
X below (b1: c1 → c2) and keeps the two certificates already obtained; the second changes the move at the root
(r: a1 → a2) and leaves two proved certificates out of the proof. No job redone.

## 5. The single certificate

### 5.1 How the skeleton is written in the existing format

`campagna.py componi` (`campagna/libcampagna/componi.py`) writes a text certificate
(CERTIFICATI 5.3):

```
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice <posizione iniziale>
regole <impronta di REGOLE.md, letta dai certificati delle uscite>
database kingsrow2 <impronta del manifesto, letta dai certificati delle uscite>
rif <i> sha256:<certificato dell'uscita> NON_PERDE W <uscita>        una per certificato
uscita <uscita> <i>                                                  una per uscita
scelta <nodo di X> <posizione dopo la mossa dello scheletro>         una per nodo di X
tutte <nodo dell'avversario>                                         una per nodo dell'avversario
fine
```

It is exactly a manager composition certificate (CERTIFICATI 4.7): nothing in the format
distinguishes it. Transpositions are free: one record per position. The certificate of an exit
closed by the manager is the manager's composition, which in turn refers to its certificates: the
closure carries them all. The book is not there: only positions and moves.

**No limit found in the format.** The whole skeleton is expressed with `scelta`, `tutte`, `uscita`
and `rif`. White's certificate will have about 2 100 `rif` lines, 2 097 `uscita` and 1 070 records:
about 0.6 MB of text (a text file is loaded whole: fine at this scale).

### 5.2 What the final check verifies

Command (in the folder that contains **only** the closure of the skeleton's certificate):

```
dama_verify cert --richiesta NON_PERDE W W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12 \
    --db kingsrow2 <db_2_10> --pacchetto <cartella> <cartella>/<sha>.txt
```

With `VALIDO` the checker has verified (CERTIFICATI 4.3, J1–J5), with its own rules and its own
generator:

- every file of the closure is there, is intact (digests of the blocks and of the file) and is well formed;
- compatible types; no cycle among PERDE ("loses") certificates;
- in the skeleton: at every X node the chosen move is legal and leads to a node or an exit; at
  every Black node **all** the legal moves (generated by the checker) lead to a node or to
  an exit; every exit is a record of the certificate it refers to;
- the same, record by record, in every exit certificate, down to the database leaves or
  to the positions without moves;
- the root is the initial position, type `NON_PERDE`, goal White.

Conclusion, by the theorem of CERTIFICATI 4.3: **White does not lose from the initial position**,
under the printed premises.

### 5.3 Premises

- `PREMESSA COERENZA kingsrow2 <impronta> obiettivo W` (printed by the checker): the labels of the
  database used as leaves are coherent. By DESIGN 8 quater it is discharged up to 8 pieces by the
  complete scan and **assumed at 9 and 10 pieces**. It holds only on a database folder where
  `egdb_tool verifica` has passed (same manifest digest).
- The trusted base: `verify/` (the executable, digest in `INFO verificatore`), `egdb_raw/`,
  `docs/REGOLE.md` (digest in the certificate and in the executable). Nothing of the guide, the manager,
  the worker or the book is trusted.
- The draw also requires Black's certificate (same procedure, goal B).

## 6. On the cluster: what White's campaign would look like (not run)

### 6.1 Jobs

- Limits: at most 4 running jobs per user, 28 cores, 48 h. With 190 GB per job **a node
  holds 2** (503 GB): 4 jobs need 2 nodes.
- Phase 1: 2 097 exits in 4 fragments of ~525; 24 single jobs at a time per fragment. From the
  confirmation sample (640 jobs in 64 minutes with 24 in parallel): **≈ 1 h** with 4 jobs.
- Phase 2: one target at a time per 28-core job, 1 800 minutes per job (9–18 targets),
  lists taken with `frammenta --fase 2`.
- Between one round and the next, on the laptop: `unisci`, `politica --applica`, `ripiega`, new fragments.
- At the end: a job on the archive node (`campagna/cluster/campagna_finale.sh`): merges the pools
  of the fragments (hard links), composes, checks.

### 6.2 The sequence of commands that WOULD START the campaign (not run)

On the laptop (WSL), from the root of the copy:

```
C="python3 -I -B campagna/campagna.py"
python3 -I -B campagna/scheletro_libro.py --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
    --risultati _libro/r36863_singoli_a.json _libro/r36874_singoli_b.json --popolazione _libro/uscite.tsv \
    --obiettivo W --uscita _libro/scheletro_W.txt                         # impronta 799ed7e3…05a0
$C crea _libro_carico/campagna/W --scheletro _libro/scheletro_W.txt --insisti 1   # valori raccomandati
$C frammenta _libro_carico/campagna/W --frammenti 4 --fase 1 --dest _libro_carico/campagna/frammenti
mkdir -p _libro_carico/campagna/lavori
for j in 1 2 3 4; do printf 'frammento frammento_%02d\nfase 1\nprocessi 24\n' $((j-1)) \
    > _libro_carico/campagna/lavori/campagna-$j.txt; done
```

From Git Bash, **only after the decision on the persistent folder** (§9, point 1: `campagna_fase.sh`
stops if `CAMPAGNA_DIR` is missing); check first `grep -c $'\r' campagna/cluster/campagna_fase.sh`
= 0; the nodes chosen in pairs (2 jobs per node):

```
for j in 1 2 3 4; do H=$([ $j -le 2 ] && echo cpu03 || echo cpu04)
  SOL_FULLDB=1 SOL_HOST=$H scripts/cluster/sol_lungo.sh campagna-$j 28 1800 190 \
      campagna/cluster/campagna_fase.sh campagna _libro_carico solver manager core egdb egdb_raw verify ref docs
done
scripts/cluster/sol_ritira.sh campagna-<j> <id>                                    # a ogni controllo
$C unisci _libro_carico/campagna/W _cluster/campagna-<j>/<id>/registro.log --dove <nodo>:<cartella del frammento>
```

Then, in rounds: `frammenta --fase 2` (one or more targets per job; `fase 2` in the job file),
same submissions; after each round `politica --applica`, `pulisci` on the fragments, and

```
$C ripiega _libro_carico/campagna/W --comando "python3 -I -B campagna/scheletro_libro.py \
    --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz --risultati _libro/r36863_singoli_a.json \
    _libro/r36874_singoli_b.json --popolazione _libro/uscite.tsv --obiettivo W --vietate {vietate} \
    --dimostrate {dimostrate} --difficili {difficili} --locale {scheletro} --liberi {liberi} --uscita {uscita}"
```

then `frammenta --fase 1` for the new exits (the sampling), and possibly another `ripiega` with
those results before phase 2. At the end `campagna_finale.sh` on the archive node.

### 6.3 How long it would take

Unit: calendar days with 4 jobs of 28 cores always running. Numbers from the pilot: 417
exits beyond 10⁸ expected (338–622, SCHELETRI 9.5); a closed hard exit costs 66–79 minutes
(4–7·10¹⁰ expansions); one in three stops at 100 minutes; among the exits beyond 10⁸ of the current
skeleton 8 out of 11 closed in ~11 minutes (USCITE §5), but those of the new skeleton are
harder (SCHELETRI 9.1).

| case | exits in phase 2 | job-hours per exit | days with 4 jobs |
|---|---:|---:|---:|
| favourable: 73% in 15 min, the rest in 80 min | 338 | 0.54 | **≈ 2** |
| central: on average 1.5 h (mix of closed in 66–79 min and stalled at 100) | 417 | 1.5 | **≈ 6.5** |
| unfavourable: all at the limit of 200 minutes | 622 | 3.3 | **≈ 22** |

Plus phase 1 (≈ 1 h), the final check (§8.3: 5–11 h on one node, up to 40) and the fallback
rounds. **Without fallbacks: 3–25 cluster days for White, central value 7–10.** Fallbacks
are the biggest unknown. The only measurement I have: 2 abandoned exits brought 11 new exits
beyond 10⁸ (§7.2, job 36974); at the second round another 36 new exits, not measured. The two
hard exits of the test did not close in 40 minutes each (2.7–3.7·10¹⁰ expansions), like one
in three in the pilot. If a third of the hard exits must be abandoned and each brings a few other hard ones,
the bill **may double or triple** (up to 50–75 days) before converging; the policy of
§4 (sampling in phase 1, `--difficili`) serves to contain it. Black (≈ 1 173 exits beyond 10⁸) about
2.8 times White.

## 7. Tests

### 7.1 On the laptop, without database

`campagna/tests/esegui_test.sh` (WSL, `nice -n 19`, compiles verifier and worker in
`~/dama-build/campagna-*`). **Real** worker, manager and checker; faked only a manager that
never closes (for the policy), a slow worker (for the kill) and the rebuilder (a
«book» of 6 exits with the same dynamic programming). **10 tests, all passed** (96 s):

| test | what it shows |
|---|---|
| `Unita` (3) | ledger: truncated tail discarded and cut, damaged line in the middle = error; states of the exits; skeleton: sub-skeleton, check, exits that are nodes |
| `test_fasi_ripiego_e_certificato_unico` | phase 1 (solved, lost, on budget), phase 2 with the real manager, two fallbacks (move changed below and at the root), a single certificate `VALIDO` alone with its closure, which contains only the exits of the final skeleton; no job redone |
| `test_certificato_con_gestore` | the closure of a manager exit (with its references) inside the final certificate |
| `test_dama_binario` | real positions without database, **binary** exit certificates (header, root, rules digest read by the composer), composition `VALIDO` |
| `test_uccisione_e_ripresa` | `SIGKILL` of the guide after 5 exits proved out of 12: no orphan worker, no proved exit relaunched, same outcome |
| `test_frammenti_e_unione` | phase 1 in two fragments, merge twice (idempotent) |
| `test_frammento_del_gestore` | phase 2 in a fragment, closure brought back with `unisci --pozzo`, composition `VALIDO` |
| `test_gestore_fermo_e_aperto` | manager stalled → `FERMA` at expiry; manager that moves → extended once, then `APERTA`; `insisti 2` grants a second run on the same manager state, then the exit is abandoned |

### 7.2 On the cluster: jobs 36964 and 36974 (cpu02)

**Choice of material** (`campagna/strumenti/scegli_prova.py`). Of White's 2 097 exits only
400 have an outcome measured by a single job (confirmation sample 36946 and base 36863/36874),
scattered in the skeleton, and **none** closed by the manager (the exits of the pilot belong to the base
skeleton). The largest internal node with all exits solved by a single job has **11**:
«a few dozen» does not exist. I took two sub-skeletons (book data in
`_libro_carico/campagna/`):

- **A** `W:W18,21,22,23,24,25,26,28,29,30,32:B1,2,3,4,8,9,11,12,13,14,15`: 2 White nodes, 2
  Black, 11 exits (19–20 pieces), all solved in the sample;
- **B** `W:W15,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,13,14,16`: 2 + 2 nodes, 13 exits, 11 solved
  in the sample and **2 not solved at 10⁸** (SAW_19_20_083 and _085): they need the manager.

**Job 36964** (`campagna/cluster/campagna_01_prova.sh`, `sol_job.sh campagna 28 120 190`, cpu02
with a 24-core job of another user, load 14–26 at the start; 87 minutes).

- **A, phase 1**: 11 single jobs, 11 `NON_PERDE` all `VALIDO`, 6.5·10⁷ expansions. The same
  expansions as the sample, exit by exit (same deterministic jobs).
- **A, single certificate**: `componi` → text certificate of 3 052 bytes (11 `rif`, 11 `uscita`,
  2 `scelta`, 2 `tutte`); folder with the closure only, **12 files, 61 MB**; the unmodified checker
  says **`VALIDO`** with the premise `COERENZA kingsrow2 98caf23f… obiettivo W`, in 8.6 s and
  1.9 GB. Redone by hand in the script with the checker and the closure only: same verdict.
- **A, kill**: **not achieved** in this job: a script error (`grep -c` printing
  `0` twice) killed the guide before the first launch. Redone in job 36974.
- **B, phase 1**: 11 `NON_PERDE` `VALIDO`, the 2 exits expected at 10⁸ end `IGNOTO` ("unknown") → `da_gestore`.
- **B, phase 2** (recommended configuration, 20 minutes per exit, one extension if it moves):
  guide killed with `SIGKILL` at 8 minutes, no process left; on restart the manager restarts from its
  ledger (the facts continue from 11 to 13, not from zero) and the minutes already spent count. First
  exit: extended to 40 minutes (it was moving), then stalled from the 30th minute (57 facts, 960 decided jobs
  constant) → **`FERMA`**, 2.7·10¹⁰ expansions. Second: still moving at 40 minutes → **`APERTA`**,
  3.7·10¹⁰ expansions. `componi` refuses («2 uscite senza certificato accettato»): correct.
- These two exits are as hard as those of the pilot (beyond 2.7–3.7·10¹⁰ without closing). They
  became the material of the real fallback (§4).

**Job 36974** (`campagna/cluster/campagna_02_ripresa.sh`, same resources, cpu02 almost empty;
5 minutes).

- **A, kill and resumption**: `SIGKILL` of the guide 7 s after start, with 5 exits proved; 0
  processes left (the children die with the guide). On restart: the **5 proved ones are not relaunched**
  (1 start each), **1 exit finished but without outcome in the ledger was taken as it was** («ripreso»,
  1 start), the **5 in flight were redone** (2 starts). Same final certificate as job 36964,
  byte for byte (`1944ef2d…0439`), again `VALIDO` in the folder with the closure only.
- **R, the real fallback worked**: White's main state after the local fallback (§4, 13
  new exits), sent to the node. Phase 1 on the 13 new ones and on the 11 of A: the **11 of A are not
  launched** (the ledger already gives them as proved), the 13 new ones once each. Outcome: **2 solved, 11
  beyond 10⁸**. The fallback removed 2 hard exits and brought 11.

What R says for the policy (§10): the fallback that knows only its own ledger may choose
a line worse than the abandoned one. Phase 1 costs minutes, a hard exit costs hours: before
working the new exits in phase 2, it is worth **sampling them in phase 1** and, if the new line has more
hard exits than the abandoned one, redoing `ripiega` with those results as `--difficili`. The
mechanism is already there (`ripiega` → `esegui --fase 1` → `ripiega` with the updated ledger); how many
times to do it is policy.

## 8. Where every file lives: the disk plan

### 8.1 Measurements

| object | measurement | source |
|---|---|---|
| manager state for a closed hard target | 6.9 and 8.1 GB (certificates 2.9 and 3.0 GB) | pilot, 36912 and 36927 (`disco.txt`) |
| **closure** of the root's certificate, closed hard exits | **0.68 GB (12 files) and 0.46 GB (19 files)** | pilot, `sola chiusura` in the logs |
| closure, exits closed by the manager in ~11 minutes (13 cases, 0.8–30·10⁸ expansions) | 26–180 MB, median ≈ 60 MB | USCITE §5, jobs 36883/36897/36904 |
| state of a target stalled at 100 minutes | 1.4–2.0 GB; `esporta` without packs 0.9–1.05 GB, compressed 155–180 MB | pilot |
| certificate of a single job (phase 1), text format (chosen by `auto`) | **0.2–47 MB**; 22 cases: mean 5.6 MB (A, ≤ 3·10⁷ exp.) and 25 MB (B, ≤ 10⁸ exp.); 0.4–3 bytes per expansion | job 36964 (`CERTIFICATO` lines of the ledger) |
| check of a certificate with the closure only (12 files, 61 MB) | 8.6 s, 1.9 GB of memory | job 36964 |
| speed of the check of a closure | 3–8 MB/s (26 MB in 9 s … 685 MB in 89 s, including opening the database) | pilot |

**Not measured from here:** large files do not come to the laptop; the sizes of the single
manager certificates I have only as sums. The closure of Black's certificate is not measured
(it is scaled from White). The binary format of the single jobs is not measured at 20 pieces: a
`scelta` text line with two 20-piece FENs is about 120 bytes against 32 for the binary record; on a
4-piece position (short FENs) text 2.28 MB against binary 2.08 MB. Estimate for phase 1: the
binary (`--opzioni1 "… --formato binario"`) would reduce by 2.5–3.5 times; to be measured before
choosing it.

**What reduces the manager's certificates.** The closure of the root's certificate is 4–6 times
smaller than `certificati/` and 12–15 times smaller than the state. The guide keeps only that.
`dama_gestore compatta` does the same pruning in place; `esporta` does **not** reduce (it copies all the
certificates and the ledger: it serves to resume, not for the proof). The certificates compress
about 6 times (180 MB against 1.05 GB): useful for a backup copy, not for the check (the
checker reads uncompressed files).

### 8.2 Where each type of file lives

| type | where | keep for the final proof? |
|---|---|---|
| sources, binaries (per label) | `/work/.../sol/campagna-j` (~17 MB per label) | no |
| skeletons, main ledger, CONFIG | laptop (`_libro_carico/campagna/W`, git-ignored) and copy in `$OUT` | yes (small: < 5 MB) |
| mirrors of the ledger and summary of the jobs | `/work/.../out/<id>/` | no (they are merged into the main ledger) |
| certificate pool of a fragment | node disk, `/scratch_local/<user>/dama/campagna/<nodo>/frammento_j/certificati` | **yes** |
| manager state of a target in progress or open | node disk, `…/frammento_j/gestori/<id>/stato` (up to 8 GB) | no: deleted at closure; for an abandoned or stalled exit with `campagna.py pulisci` |
| folders of the single jobs | node disk, `…/lavori/<id>` (a few KB: the certificate goes to the pool) | no |
| certificate of the skeleton and folder of the final check | archive node disk (hard links to the pool: zero space) | yes |
| certificates of exits removed from the skeleton | pool | no (deletable; they cost little to keep) |

`/work` (50 GB for the whole project, 28.9 GB used at the time of submission) **contains no
certificate**.

### 8.3 Balance

What remains in the final proof (pool) and what is needed only while working.

| | White | Black |
|---|---:|---:|
| exits closed by a single job (SCHELETRI 9.5) | ≈ 1 680 (1 475–1 760) | ≈ 2 740 (2 390–2 980) |
| their certificates (mean 2.4·10⁷ exp. of those solved in the sample, 0.8–1 byte per exp., text) | **≈ 35 GB** (15–55) | **≈ 60 GB** (25–90) |
| exits to the manager | ≈ 417 (338–622) | ≈ 1 173 (937–1 520) |
| their closures (0.06–0.7 GB; central 0.23–0.4 GB per exit) | **≈ 95–170 GB** (20–435) | **≈ 270–470 GB** (55–1 060) |
| **pool for the proof** | **≈ 130–200 GB** (35–490) | **≈ 330–530 GB** (80–1 150) |
| work in progress: manager states (8 GB each, 4 at a time) and open exits kept for `insisti` (≤ 2 GB each) | ≈ 32 GB + 2 GB per open exit | same |
| certificates of exits removed by the fallback | +10–30% (deletable) | same |
| `/work` | < 0.1 GB (ledger, skeletons, summaries; no certificate) | same |

A node's local disk has 8.7 TB: even Black's worst case fits. The problem is not
space but **where** the files are (§9) and **the time of the final check**, which reads everything in a single
process. With 3–8 MB/s measured (7 MB/s in the test):

| | White | Black |
|---|---|---|
| final check, central | 5–11 h | 13–29 h |
| final check, worst case | 17–40 h | 40–100 h |

Black's worst case exceeds the cluster's 48 h (and the 1 800 minutes of `sol_lungo.sh`). Possible
remedies without touching `verify/`: the binary format for phase 1, a real measurement of the speed
of the checker on large closures (the measurements are of files of 26–685 MB, with the opening of the database
inside), or, if that really is not enough, stating Black's proof in two levels (the certificate of the
skeleton checked once with the closures of the pieces already checked separately: it would be the
incremental mode, **not implemented** in the checker and in any case not admitted for the final
proof, CERTIFICATI 4.6). To be decided only if Black gets there.

## 9. What is needed and is not there today

**From the wrappers** (I did not change them; the coordinator decides):

1. **A persistent folder on the node's disk**, which the wrapper does not delete at the end of the job (today
   `$SCRATCH` is deleted). Proposal: the job exports `CAMPAGNA_DIR=/scratch_local/<user>/dama/campagna`
   and writes there. Without it the pool is lost at the end of the job, and a manager state left
   `aperta` (to be resumed with `insisti` > 1) does not survive: the next run would restart from
   zero. The state of a fragment stays tied to its node (`SOL_HOST` fixed for that fragment).
2. **Copying certificates from one node to another.** The final check reads everything from a single node.
   The nodes' disks are visible only from the login node (`/scratch_cpuNN`). A copy wrapper is needed,
   read-only on the source, for example `sol_copia.sh <da cpuNN> <a cpuMM>
   <cartella sotto campagna/>` (rsync on the login node). Volume: the balance of §8.3, in pieces
   of 0.03–0.7 GB per exit. Alternatively: the whole of phase 2 on a single node (2 jobs at a time
   instead of 4: about double the duration, no copies).
3. **Several jobs of the same campaign together**: no change is needed, one label per
   slot is enough (`campagna-1` … `campagna-4`). But the 4 slots per user are shared with the other jobs
   of the project (pilot): they must be assigned.
4. Black's final check could exceed the 1 800 minutes of `sol_lungo.sh` (§8.3): a job of up to 48 h
   may be needed.
5. Minor: `sol_job.sh` does not check for CRLF (only `sol_lungo.sh` does); I check by hand.

**From the manager** (no change made):

- A trace line with the proof and disproof numbers of the root (already requested by the pilot):
  the «it moves» rule today looks at facts and decided jobs, which arrive in waves.
- Nothing else is indispensable: the guide uses `crea`, `esegui`, `stato`, `rapporto.txt` and the
  `certificati/` folder as they are.

## 10. Open points and decisions to take

1. The three requests to the wrappers of §9 (persistent folder, copy between nodes, long check).
2. The value of `insisti` (manager runs before abandoning an exit) and of `minuti2` /
   `estensioni2`: they come from the pilot in progress.
3. Which node is the archive, and whether to keep a second copy of the pool on another node (a broken
   disk would cost redoing the hard exits: ~30 core-hours each).
4. Whether Black's campaign waits for the sample §8.2 of USCITE (SCHELETRI 9.4).
5. In the test on the cluster no sub-skeleton had «a few dozen» exits all measured
   (§7.2): the maximum is 11. The minimum-cost skeleton has 400 measured exits out of 2 097, scattered.
6. **Fallback policy** (§4, §7.2): `--locale` yes or no (I recommend yes); how much to trust the
   model for exits never measured (`--difficili` with the sample moves the skeleton a lot);
   the sampling in phase 1 of the new exits before phase 2, and how many alternatives to try this way at
   a node before going up.
7. Whether to start from the «original» skeleton as it is or to redo it first with the 243 exits of the sample
   already known to be hard (`--difficili`): the test says the skeleton would change a lot, towards exits
   never measured.
8. Format of the phase 1 certificates (text, today; binary estimated 2.5–3.5 times smaller):
   a measurement on a real single job before deciding.

## 11. Files

- `campagna/campagna.py` — the guide (command line).
- `campagna/libcampagna/` — `scheletro.py` (format, checks, sub-skeletons), `registro.py`
  (ledger and states), `esegui.py` (phases 1 and 2, resumption), `componi.py` (the single certificate),
  `certificati.py` (text and binary headers, closure, pool), `config.py`, `durevole.py`.
- `campagna/scheletro_libro.py` — the skeleton from the book, with forbidden, proved, difficult,
  local fallback (numpy; on the laptop).
- `campagna/strumenti/scegli_prova.py` — choice of the test's sub-skeleton.
- `campagna/tests/` — `test_campagna.py`, `esegui_test.sh`, `ricostruttore_finto.py`, `gestore_finto.py`.
- `campagna/cluster/` — `campagna_01_prova.sh` and `campagna_02_ripresa.sh` (the tests, run:
  36964, 36974), `campagna_fase.sh` and `campagna_finale.sh` (the campaign, **not run**).
- Book data, never in the repository: `_libro/` (White's skeleton, copies of the inputs,
  `difficili_campione_W.txt`, the global fallback `ripiego_W_con_campione/`), `_libro_carico/campagna/`
  (sub-skeletons of the test, main state after the fallback `ripiego_W2/`). Cluster results
  in `_cluster/campagna/36964` and `36974`.

No change to `verify/`, `egdb_raw/`, `core/`, `solver/src/`, `manager/gestore/`,
`docs/REGOLE.md`, to the wrappers or to `tools/libro/`. No commit.

## 12. Adversarial review of 17 November 2026 (sol/campagna)

This section adds to and, where indicated, corrects the previous text. The campaign remains
**not started**. Ownership of this copy: `campagna/` and this document. No change
to the trusted base, the manager, the worker or the wrappers. Local tests only without database.
Builds in `~/dama-build/sol-campagna-*`, with `nice -n 19`.

### 12.1 Results of the reading; regressions in progress

The checker was read in `cert_check.cpp`, `cert_text.cpp`, `cert_binary.cpp` and
`cert_cli.cpp`. The request of the final command is essential: type, goal and root must
coincide. The file name is not authoritative. In a reference, header,
instance, rules and database are also checked. The exit must be a **record** of the referenced certificate, not one of its exits.
It need not be its root: all records are checked, even the unreachable ones.
The campaign's composer additionally requires that the exit be exactly the root of its certificate.

In `scelta` the checker checks the side to move, generates the moves, looks for the legal witness and
checks its coverage. In `tutte` it generates **all** the replies and checks their coverage.
It does not use the book's list. A transposition is identified by the complete position, side to move
included. Duplicates are rejected. NON_PERDE cycles are allowed: the union of the records of the whole
closure is a region from which X can avoid defeat; an infinite game is a draw.
PERDE cycles are rejected and the ranks must decrease. The database leaves remain subject
to the premises of §5.3. Therefore, under those premises and the identity of the bytes during the check,
a final certificate accepted from the initial request proves non-defeat. A hostile book, ledger or
composer can make the check fail, consume resources or choose another
valid strategy; they cannot remove an obligation and keep `VALIDO`.

Operational problems identified; each name below is a regression in `test_review.py`.
The corrections and the result of the tests will be recorded before submission to the cluster.

| Severity | Problem and minimal reproducer | Correction required |
|---|---|---|
| high | `test_root_cannot_change`: `scheletro --nuovo` accepts another root. The final command also followed the new one, so it could say VALIDO of another claim | fix the root at creation and keep it in every installation and read |
| high | `test_cached_check_cannot_prove_another_exit`: a VERIFICA by digest skips the check for a different exit | check header and request before reuse |
| high | `test_untrusted_import_cannot_mark_proved`: an invented ledger with a correct CRC is enough to import a nonexistent proof | import proofs only with bytes available and local check; remote attestations are not proofs |
| high | `test_lock_before_repair`: the second driver cuts the tail of the first **before** attempting flock | lock before reading and repairing |
| medium | `test_pool_hash_and_existing_bytes`: the pool accepts a supplied digest without comparing it and leaves a corrupted file of the same name | compare content and digest, also on the destination already present |
| medium | `test_missing_proof_stops_without_relaunch`: a lost certificate remains solved and the driver ends well | stop the resumption explicitly and ask for the restoration of the bytes, without relaunching |
| medium | `test_forbidden_direct_install`: the check of the forbidden exits exists only in the ripiega command, bypassable with scheletro | enforce it at the single installation point |
| medium | `test_stale_fallback_output`: a rebuilder that returns 0 without writing reuses an old file of the same generation | remove the previous output before the rebuilder |
| medium | `test_unknown_ledger_event_rejected`: an unknown event with a valid CRC is ignored | validate schema and numbers, read by lines with an explicit limit |

CRCs and digests do not authenticate the ledger. After an intentional modification of the ledger the
check of the certificates is needed. The final check always remains complete and independent.

### 12.2 Cluster measurements to be done together

Before submission read `_cluster/NODO.txt`: at the first reading it says **cpu03**. A single job,
label **campagna2**, through the wrappers of this copy. The queue may wait hours. Do not
resubmit after a wrapper timeout; keep the id. No job submitted yet by this
review. Book data only in ignored folders, no position added to the sources.

### 12.3 State of the corrections and first disk measurement

The nine regressions of 12.1 now pass. In the first run on the previous code:
seven expected failures; two tests with the worker could not be run before the end
of the build. They must be repeated on the previous copy to complete the comparison.
The 10 original tests pass. The new test of the `radice` line also passes: line absent,
threshold of 30 minutes, truncated tail, completion of the tail, new `inizio`, zero threshold.
The hook is `--minuti-fermo2` in `crea`, value 30; zero turns it off. If this version of the
manager does not write `radice`, the hook stays off and the previous rule applies. The trace
is read incrementally; the manager's logic is not reconstructed.

Two other interruption windows corrected: `crea` publishes the whole initial folder with
a single rename, under lock; a `.tmp` job folder with complete `codice` is
recovered before the cleanup. An export cannot delete its own source certificates
or the state. The minutes checkpoint was almost random (it depended on the hundredth
of a second of the wake-up): now it is every 10 seconds; after SIGKILL at most those seconds are lost.

Repeatable measurement, without new search computations and without timings on the laptop:
`campagna/strumenti/rivedi_misure.py <uscite/_cluster/uscite> <campagna/_cluster/campagna>
--uscita _cluster/review/misure.json`. It reads only results already produced. Found **29
VALIDO closures**: minimum 26 320 697 bytes, median 86 827 610, maximum 684 662 230.
Speed of the isolated check (includes opening the DB): **2.32 / 6.52 / 7.97 MB/s**
(minimum / median / maximum). They are runs on different nodes and loads, not a benchmark
of the disk. The 79 lines of the single jobs include resumptions and copies of the same result:
they are not 79 independent observations. Bytes/expansion ratio 0.424–3.019, median 1.599.

Confirmed in the `*.disco.txt` files: 36912, state **6 895 893 076** bytes, certificates
2 889 052 340; 36927, state **8 136 210 233**, certificates 3 009 673 035.
The closures are respectively **684 662 230** and about **460 million** bytes.
The balance of §8 correctly uses the closures, not the sum of the certificates of the state.
Job 36964 confirms **61 154 056** bytes and 12 files in final A.
§8.3 remains an extrapolation: 95–170 GB for White's closures uses 0.23–0.4 GB
per target, more than the observed median; the tail justifies caution, not that mean
as a measurement. No complete pool has been measured. Black at 64 651 exits is not
Black at 3 912 of the old table: that balance cannot be attributed to both.

Correction to §9: `sol_campagna.sh` already provides `$ARCHIVIO` and rejects CRLF.
`sol_lungo.sh` today does not export ARCHIVIO; the scripts of this review define only
the authorized path of the `campagna2` label when it is missing. The comparative test with
the two targets of 66 and 79 minutes requires more than two hours: **a single long job** avoids
two waits in the queue and keeps node and binaries the same. The id will be added after submission.

**Update of the regressions:** the comparison with HEAD completed, extracted with
`git archive --output=_cluster/review/prima.tar HEAD campagna`, without changing checkout.
`confronta_prima.py _cluster/review/prima.tar` uses `~/dama-build/sol-campagna-prima`:
**10 failures out of 10** before, including the two that were waiting for the worker and the recovery
of the folder finished before the rename. The report is `risultati.log` in the same folder.
The comparison of formats uses the same certificate converted by the checker, not two searches.

The final check has a more serious limit than reading time alone: the text reader
keeps the lines, the records and the indices of **all** the opened certificates of the closure
(`TextCertificate`, `Checker::opened_`). It does not free them after each reference. So a
closure of 130 GB of text cannot be sized with the 1.9 GB of the small test A.
The binary reader instead keeps block indices, references and a bounded cache. The new
measurement also records the peak RSS of each command (`*.time`), besides times and load.
This changes the priority: choose the format of the leaves before producing the pool.

Another cost found by counting, without a local timing: `evento()` rebuilt the whole
state at every line. With three lines for 64 651 exits that would be about **18.8 billion**
event applications. Now it applies only the new event; resumption rereads as before.
The semantics remain covered by the resumption and merge tests. The cost of the
full summary and of the fsyncs per exit remains to be measured before a very large campaign.

### 12.4 Closure of the local review

**28 tests passed**: the 10 original and 18 adversarial. The 12 selected regressions
all fail on the HEAD code. They also include atomic creation and precedence
of forbidden over proved: before, a position present in both lists disappeared
from cost A; now it stays forbidden. The final check of the rebuilder rejected it anyway:
it was a false dead end of the choice, not a false proof. No book data is needed
for the tests: that case uses the real input of the rebuilder with the graph replaced.

Other tests check: malformed text and binary, impossible binary count,
trailer digest different from the bytes, CRLF straddling the read block, digests
used as paths, full disk during insertion into the pool, interruption before and
after every event of the collection of the single job. After recovery no worker starts.
A full disk causes an error and keeps the result; no ESITO NON_PERDE is written.
The data and the directory of the pool are synced before the durable ESITO.

The checker test accepts a valid composition with transposition and with a lemma
that is not the root of the referenced certificate. It rejects: missing reply, wrong side to move, wrong goal
and root of the reference, duplicate, other request, truncation and bytes changed
under the same name. I found no flaw in the accepted composition **with explicit
request**, after checking readers, digest resolution and local conditions.
In the binary, the trailer serves initially to find the file, but `read_body` then recomputes
the digest of all the bytes and compares it: that step cannot be skipped.

The fallback keeps in the final certificate exactly the exits of the new skeleton. The old pool
remains a reserve; its unreachable files are not exported. The same forbidden
exit reached from another parent keeps the same key and is rejected at the single
installation point. If that position becomes an internal node, it is no longer an assumed
leaf: each of its obligations must be expanded and checked. A rebuild visits a
finite graph with a stack and a visited set. The command now also has `--secondi` (600).
A timeout or the absence of alternatives keeps the old skeleton and returns an error.
Two synthetic rebuilds give the same bytes; two successive fallbacks and the exclusion
of old certificates were already in the original tests. The complete book was not
recomputed here: determinism on those data remains as documented in §4.

`quick_gestore.py` ran `manager/tests/quick_review.sh`, mode `anticipo`, test
`continuo/fissa`: same jobs and certificate with P=1,2,3. Only the prefix of the test
files changes, from `sol-gestore2-*` to `sol-campagna-*`, to respect folder ownership.
No change to the original wrapper. No complete correctness suite run.

Limit of the resumption claim: a recorded but lost or corrupted certificate makes
the driver **stop**. It must be recovered from a copy; it cannot be recreated from nothing without
redoing work. A hand-written VERIFICA line is not an authentic attestation. Imported
proofs now require `--pozzo --verificatore [--db]`, are checked for the local
request and then imported. Without the bytes only non-demonstrative outcomes are imported. This
replaces the old use of `unisci --dove` as a sufficient attestation.

## 13. Throughput: measurement prepared and conditional recommendations

### 13.1 The packing comparison

Unit here: **hour of a 28-core job** (`h28`). In the previous documents it was called node-hour.
A physical node has 112 cores; h28 does not mean occupying all of it. Four available jobs
provide 96 h28 per day. Queue waits and slots used by others are not included.

List fixed, before the run, from the closures of the pilots: **AW_19_20_26,
AW_21_22_07, AW_21_22_08, AW_21_22_02, AW_21_22_12, AW_21_22_27,
AW_21_22_35, AW_19_20_28**. First six in 36957; last two in 36912 and 36927.
Digest of the private JSON: `822889d5aa54cbc864ec66cd50d7d111532314616d02e0ee47478c0742177379`.
A new list is not chosen on the basis of the packing results.

The six fast ones sum to **857 s** of wall time and **7 105 s of workers' CPU** in 36957:
25.2 closures/h28, CPU utilization of the workers alone 29.6%. The ideal limit given by that
CPU is 254 s on 28 cores, so the maximum gain on that subset is 3.38 times,
before DB opening, checks and serialization. It is a limit, not the result of the scale.
The two long ones sum to **8 666 s**: they are already 91% of the wall time of this list. Therefore
the gain on the fast ones must not be multiplied over the whole campaign.

`campagna/scala.py` runs states with **one target each**. Steps prepared:

| step | managers together | workers each | minutes | memory per manager |
|---|---:|---:|---:|---:|
| sampling | 4 | 7 | 5 | 38 GiB |
| promoted | 2 | 14 | 15 | 78 GiB |
| tail | 1 | 28 | 100 | 160 GiB |

Total admitted memory 152, 156, 160 GiB. The job requests 190 GB. The manager's model
includes the idle sessions; it is not a physical limit. The tables can reach 4 GiB,
plus archive and process. The job samples the PSS of the tree every 15 s; it does not sum the RSS
of the processes as if the 118 GB mapped from the DB were private. The sampled peaks may
miss a short peak; `*.time` also reports the maximum RSS of the single command.

The logical CONFIG remains the recommended one, P=28 and window 168. Only `esegui
--processi` and `--memoria-gb` change. At promotion the manager stops and restarts on the same
ledger. The sessions in RAM are lost: the time redone goes into the cost of the scale. The
comparison does not hide it. The eight root certificates are compared by
digest across the variants. The local test also verifies that an already closed target is not
relaunched. The outcome within a given logical budget does not depend on load; the time and
the physical anticipations do. Do not equate physical expansions with the budget of the jobs consumed.

Script: `campagna2_misure.sh`, **28 cores, 420 minutes, 190 GB**, node indicated by the NODO file
at the time of submission. The single variant alone already required 159 minutes in the pilots.
`sol_lungo.sh` is used to have the two variants in the same job. Small files in OUT;
intermediate states and certificates in SCRATCH, removed at the end of the job. Only the final closure
of the test is kept in ARCHIVIO, with an explicit check of the 50 GB limit.
`misure.jsonl`, `memoria.jsonl`, `formati.json`, `confronto.json` and the JSONs of the steps
allow computing closed/h28 and total h28, even if the job is interrupted.
**No gain of the scale is yet declared measured.**

The composition test uses the real book parent of AW_21_22_02: eight legal replies,
one closed by the scale's manager, the others by the single job or by three-minute runs. The
final certificate is checked by the guide and with a separate command in the closure only.
If a sibling stays open, the test must say incomplete; it is not removed from the skeleton.

### 13.2 Phase 1 and formats

The prepared measurement uses five already closed exits of fragment A of 36964, between 10⁶ and
10⁷ expansions. Private list `singoli.json`, digest
`2e8aa825bca18f7e184bf878878106051b66e09502ae0ce9afbc8565de31d62f`.
For each: start of a tiny job with and without DB; normal search in text;
conversion of the **same** certificate to binary; two checks per format, with order
reversed in the second pair. `*.time` gives the time of the command without the quantization
of the supervisor. There is no throughput measurement on the laptop.

From the reader's code: the `.cpr1` files are mapped with `PROT_READ, MAP_SHARED`. The pages are
shared in the node's cache. The mapping does not cost 118 private GB per worker.
The indices and structures of the reader are instead per process; the worker's server
also shares them by copy-on-write after `fork`. The previous manager measurements give
about 3 s and 0.7 GiB for the complete opening. The new job measures the cost in this copy.

Proposed choice, to be confirmed with the data: **binary leaves from the start**, also in the manager
via `--opzioni-lavoratore "… --formato binario"`; compositions of a few KB in text.
The default `auto` switches to binary only above one million records, so it leaves in text
precisely many medium proofs. Forcing binary does not change the checker. On draughts leaves
a binary record is 32 bytes plus 32/65 536 of checksum; a textual `scelta` at 20 pieces is
about 120 bytes. The real ratio depends on how many leaves and choices there are: 3.75 is not
assumed for the whole pool. For the manager's closures the reduction is not yet measured.

For throughput: prefer one `dama_solver servizio` server per job, `lavoro` requests
for the independent exits, with 24 active jobs. The protocol already exists; there is no need
to modify the worker. An executor must be added to phase 1 of the campaign, which today
launches separate processes. It must preserve ids, temporary folders, exit code and resumption;
a served job must give the same bytes as the single process. `lotto` opens the DB once
but is sequential and uses files with prefixes: it is less suited to per-exit resumption.
The check of a leaf must be done as soon as it is complete, on the node that keeps the bytes,
with the explicit request; a queue of checks must use the same slots as the workers.
Today `raccogli1` checks serially and may leave finished workers waiting. To be
measured in the comparison, then made asynchronous before tens of thousands of exits.

Partition by hash of the position, with many small blocks and assignment to the four
free slots, not with four static blocks only. The budget of the open ones is 10⁸;
the median is 10⁶–10⁷: the tail of a static block may decide the duration. Record per
exit only outcome, counters, small logs and accepted closure; delete search data
and large reports that nobody will resume. Do not compress the only copy required by the checker.

### 13.3 The final check

The `cert` CLI admits a single principal. It has no `--thread`. `--registro`, `--aperti` and
`--fusione` answer «non implementato». `scan --thread` is another operation and does not
parallelize certificates. The independent checks of the exits can be anticipated
in parallel; **they do not exempt the final certificate from rereading the whole closure**. Putting the files
in subfolders or citing intermediate compositions does not shorten that closure. Omitting it
does not produce a complete proof. This is a negative answer, decided by the CLI and the code.

With the bytes of §8, at 3–8 MB/s: White 130–200 GB → **4.5–18.5 h**, not 5–11 as the complete
interval; Black at minimum cost 330–530 GB → **11.5–49.1 h**. The old central intervals
coupled size and speed without making it explicit. In the worst case up to
45 h (490 GB) and 106 h (1 150 GB) are needed. For the current Black, 64 651 exits: with the old phase 1
text factor of about 1 byte/expansion, the solved part measured in SCHELETRI 10.2 alone
is worth about **370 GB** (220–540), before the roughly 2 114 manager closures. At 0.23–0.4 GB
for each of these one reaches **0.86–1.22 TB**, all extrapolated factors. It is not a
measurement of the pool and it is not enough to size the RAM if it stays text.

The final proof must read bytes local to the same node, in binary format for the large
files and with block cache configured via `--memoria`. The compositions stay
small. For the certificates already produced in text, an untrusted bottom-up conversion
can be designed: convert the leaves, rewrite the digests in the parents,
recheck the final certificate. Renaming the files or converting them without updating the references is not enough.
Cycles and references by name require explicit treatment; the converter must
reject them if it does not handle them. It was not implemented in this review.

### 13.4 Duration: what can be estimated today

The new numbers from the person in charge: 32 targets finished, 24 closed, 5 stalled, 3 moving
at 200 minutes. Of the closed ones, 22 in about 1–5 minutes and two in 60–80. This gives, for **a single
pass** with one target per job, **20.7–22.8 h28 for 32 targets**, i.e. 0.65–0.71
h28 per target. The open ones weigh about 18.3 of those hours. Their final cost is
unknown. A total time of the proof cannot be deduced from the closed ones.

| skeleton | targets to the manager, estimate and interval | single pass at 4 jobs, days |
|---|---|---|
| White, 2 097 exits | about 410 (278–643) | **2.8–3.0** at the centre; **1.9–4.8** combining the extremes |
| current Black, 64 651 exits | 2 114 (904–6 703) | **14.3–15.7**; **6.1–49.6** |
| Black minimum cost, 3 912 exits | 1 171 (857–1 603) | **7.9–8.7**; **5.8–11.9** |

These are scenarios tied to the small pilot, not statistical intervals on time. They exclude
PBS queue, phase 1, final verification, new targets of the fallback and the resumptions of the open ones.
The copy of SCHELETRI already has §10 at equal cap and recommends the current Black; here I present
both as requested. The two populations have no robust measurement of their long tail.

**Provisional** recommendation: use the scale if it closes the same list with fewer total h28;
keep the single variant as a control and for the last step. Do not promise the factor 3.38 over
the whole campaign. Even eliminating all the hours of the 22 fast ones would save only
2–8% of this pass of the pilot. Stopping five blocks at minute 80 instead of 100
would save another 1.67 h28 per 32 targets, about 7–8%, **if** `radice` is present and
the last progress is at minute 50. The manager of this copy does not yet have that line.
The repair of the manager can change these eight open cases much more than the packing:
the figures must be redone after the merge, keeping this comparison as a reference.

If the scale and the hook together gave a saving of 0–15%, the central pass
would become **2.4–3.0 days** for White, **12.2–15.7** for the current Black,
**6.7–8.7** for Black at minimum cost. It is a design scenario, **not measured**;
the promotions could also cost more than the single sequence. For the complete proof
there is no upper bound derivable from the data: in the pilot eight exits out of 32 are not
closed and an observed fallback replaced two hard ones with eleven hard ones.

### 13.5 What is needed from the other components

- **Wrapper:** transport between archives of different nodes via login, without passing the certificates
  through `/work`; four campaign slots with separate state and submissions (this review
  uses only `campagna2`, one job at a time); production archive beyond the 50 GB of the
  tests, with inventory and second copy; final job up to 48 h or a decided solution if
  the binary measurement is not enough. None of these functions is simulated with direct ssh.
- **Manager:** the `radice` line in the documented format; to promote without losing the
  sessions it would be necessary to change on the fly the physical limit of processes and memory, without
  changing CONFIG, window or sequence. For example a file read only by the executor with
  `processi P` and `memoria_gb G`, applied to new starts and admissions. It is not needed
  for this measurement: the cost of restarts remains visible. The new logical policies of the
  manager under repair are not used before the merge.
- **Campaign:** `servizio` executor for phase 1, checks with a queue limited to the slots,
  small blocks and dynamic assignment; insertion of the closures on the definitive node.
  The scale between independent states is implemented; the single coordinator of the four slots
  and the safe import without a second check remain to be designed. An unauthenticated remote
  ledger cannot replace that check.

To size phase 1 the failed single jobs must also be counted: each consumes 10⁸.
At the central values of SCHELETRI 10.2, solved part plus failed attempts: White about
6.9·10¹⁰ expansions; current Black 5.81·10¹¹; Black minimum cost 1.66·10¹¹.
Applying 1.5–2.7 µs/expansion from the previous logs, with 4×24 slots actually occupied,
gives **0.3–0.54 h**, **2.5–4.5 h**, **0.72–1.3 h** of search. They are not new measured times;
they exclude DB, writing, checks, final tails and waits. The gain of the server is to be sought
above all on the exits of 10⁶ expansions: about 1.5–2.7 s of search against about 3 s of
DB opening in the previous data. At 10⁷ the fixed cost weighs much less.

## 14. Future commands for White and retrieval of the measurement

**Not run.** This is the concrete sequence to start White's phase 1, with
the book inputs already present in the ignored folders indicated in §6.2. The original
skeleton remains the sampled one; binary is chosen for the new pool only after the
measurement of the formats. The command here forces it. The production archive and the four slots
must be assigned by the person in charge before the complete round; the 50 GB limit of the tests
is not enough for the whole campaign. Do not use the old example with labels campagna-1…4.

In WSL, from the root of this copy, everything at low priority:

```bash
nice -n 19 python3 -I -B campagna/scheletro_libro.py \
  --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
  --risultati _libro/r36863_singoli_a.json _libro/r36874_singoli_b.json \
  --popolazione _libro/uscite.tsv --obiettivo W --uscita _libro/scheletro_W.txt
OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048 --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000 --formato binario"
nice -n 19 python3 -I -B campagna/campagna.py crea _libro_carico/campagna/W \
  --scheletro _libro/scheletro_W.txt --opzioni1 "$OPZ" --minuti-fermo2 30
nice -n 19 python3 -I -B campagna/campagna.py frammenta _libro_carico/campagna/W \
  --frammenti 4 --fase 1 --dest _libro_carico/campagna/frammenti
mkdir -p _libro_carico/campagna/lavori
printf 'frammento frammento_00\nfase 1\nprocessi 24\n' \
  > _libro_carico/campagna/lavori/campagna2.txt
```

From PowerShell, **only for the future authorized start**, first fragment and first job:

```powershell
$env:SOL_FULLDB="1"
$env:SOL_HOST=(Get-Content _cluster/NODO.txt -Raw).Trim()
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_campagna.sh campagna2 28 120 190 campagna/cluster/campagna2_fase.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
```

Repeating on the same state resumes. For the next fragment only the
name in the file `campagna2.txt` changes, after the previous job has finished. This current procedure
is sequential across jobs; it does not claim to provide four concurrent submissions with a label
that the wrapper blocks. Phase 2 requires one-target fragments (`frammenta --fase 2
--frammenti <numero dei bersagli>`) and the scale of §13.1; then merge with bytes and checker.
Do not use `politica --applica` automatically before having decided the treatment of the
open ones with the new manager. The final check remains the explicit command of §5.2 from the
initial position. None of these campaign commands was launched by the review.

For the **measurement only** prepared here: read NODO, use `sol_lungo.sh campagna2 28 420
190 campagna/cluster/campagna2_misure.sh solver manager core egdb egdb_raw verify ref corpus
scripts docs tools campagna`. Once the id is received, do not resubmit because of a long queue.
Retrieval, even partial: `sol_ritira.sh campagna2 <id>`. If retrieval fails, do not switch
to ssh/scp. The record of the submission follows below.

### 14.1 Submission of the measurement only, 17 November 2026

**37034.\<login-node>**, label `campagna2`, **cpu03**, 28 cores, 420 min, 190 GB.
Wrapper: `sol_lungo.sh` of this copy, terminated with code 0. Before submission NODO
said cpu03; the wrapper reported a job already present on the node. `/work`: 29 285 MiB
used out of 51 200 MiB. This is the disk usage, **not the CPU load of the run**.
The real load will be in `job.log`, in the lines of each command and in `memoria.jsonl`.
No other job was submitted. No resubmission. No campaign started.

**Results still to be retrieved and interpreted.** Do not write «manager in the final certificate proved
on the cluster», nor recommend a measured gain of the scale, until there are:

1. `composizione-finale.log` and `composizione-isolata.log` with `VALIDO`, plus the closure
   under the archive indicated in `archivio.txt`;
2. all eight comparisons `identici: true` with both digests present;
3. sums of the times of the steps, CPU, PSS and load lines. For the scale sum
   `scala-prima` and `scala-promosse`, without the time of the interposed composition test;
   for the single variant use `solo`. h28 = seconds/3 600; closed/h28 = closed/h28.
   The start of the targets already closed in the second group is included in the cost of the scale;
4. `formati.json` and the paired checks `check*-text-*`, `check*-binary-*`: same outcomes,
   bytes, command times from `*.time`, memory and order of the repetitions. A busy
   node does not allow attributing a small difference to the packing.

Exact retrieval, from PowerShell:

```powershell
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_ritira.sh campagna2 37034
```

If the PBS time ends before `confronto.json`, the missing results are censored.
The files already written remain useful, but a whole list is not compared with a shorter one.
To complete it will be necessary to resume the states if still present, or a new measurement
design: the intermediates are in SCRATCH and the normal cleanup deletes them. Only the
accepted final closure is kept. The archive of the measurement stays under 50 GB.

**First retrieval attempted:** `sol_ritira.sh campagna2 37034` returned
`ERRORE: cartella dei risultati non raggiungibile (collegamento caduto o id sbagliato)`.
The wrapper terminated with code 1. The previous submission had succeeded and had given the id
37034.\<login-node>. This answer does not distinguish a job still in the queue, without OUT created,
from an access problem. It does not prove a failure of the computation. As requested, **I stop
the use of the cluster here**: no second retrieval, no resubmission, no direct access.
The person in charge can retrieve later with the same command. The new measurements and the composition
test on the cluster remain pending. The local review and the documentation
are complete for continuing without reconstructing the session.

### 14.2 Last local check after submission

Found and corrected another window: the rebuilder's command did not have death
with the parent. A SIGKILL to the driver left the rebuilder active. Now it receives the same
protection as the other children; the expected parent is captured before the fork, so
the race between fork and `prctl` is also closed. `test_killed_fallback_leaves_no_reconstructor`
fails on HEAD and passes after the correction. The test cleans up only its own child.

Explicit limits for untrusted inputs: 65 536 characters per header line,
65 536 bytes per ledger line, 512 MiB and two million events per ledger, one
million references per certificate, two million members per closure. A binary
section must also physically fit in the file. The closure queue removes duplicate requests
before enqueuing them. Exceeding a limit gives an error; it does not discard proof obligations.
The limits regression fails on the previous code.

Final state of the tests: **30 green** (10 original + 20 adversarial); **14 regressions
out of 14 fail on HEAD**. The quick check of the manager reported above remains green.
The last two local corrections are not in the sources already copied for 37034; the local
manifest `_cluster/campagna2/37034/invio-sorgenti.sha256` keeps the digests sent.
That job does not run fallbacks and uses tiny ledgers, so its packing comparison
remains pertinent. I did not update the sources on the cluster nor submit other jobs.

## 15. Measurement 37034 and its completion (18 November 2026)

Work of this section: branch `sol/campagna` after the merge of `main` (`7f97c5a`, manager with the
remedies for the blocking). No campaign started.

### 15.1 What happened in 37034

- **The `scala-prima` step with code 1 is not an error of the step.** `campagna/scala.py` exits with 1
  when, after the requested step, open targets remain: it is the signal «to be promoted to the
  next step». The driver admits it (`allowed=(0, 1)`) and indeed it went on to `scala-promosse`.
- **The serious fact is another one: in 37034 none of the eight targets closed**, not even
  those that in pilot 36957 closed in 1–3 minutes. Example AW_21_22_07: in the pilot 2.0 minutes
  and 1.3·10⁸ expansions; in 37034 5 + 15 minutes in the small steps and then 100 minutes at 28 workers,
  1.8·10¹⁰ expansions, open. The reason is a **defect in the campaign configuration**:
  `LAVORATORE2` in `campagna/libcampagna/config.py` did not contain the lab options
  (`--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4
  --mib-archivio 2048`), which the pilot (`manager/bench/minipilota.py`) always puts in front of the
  worker's options. The defect was already in the first version of the guide (`ba46f33`), it is not
  from Sol's review.
- **Corrected** (`d64a626`): the string is now equal, character by character, to that of the CONFIG
  of the pilots; in addition the manager's CONFIG carries the remedies for the blocking (`--consumo stima --linea
  dividi`), like pilot 37061. Test: `test_opzioni_del_gestore_come_nel_pilota` (compares with
  `minipilota.py` and `uscite_05_pilota_nuovo.sh`; fails on the previous code).
- **Consequences.** The scale numbers of 37034 measure a badly configured manager and are not valid
  for the campaign. The two «hard» exits of test 36964 (sub-skeleton B, phase 2, §7.2) too
  were worked with this configuration: their hardness must be rechecked. Phase 1 (single
  jobs, `FASE1`) had the right options: the phase 1 results and test R of the fallback stand.
- **Confirmation** (job 37070, §15.5): with the corrected configuration 4 of the 8 targets close
  already in the first step, 7 workers for 5 minutes (AW_21_22_07 in 151 s).

### 15.2 Share of idle cores

Definition (requested by the user): unused core-seconds / available core-seconds. Available
= 28 × wall duration; used = CPU of manager, workers and checker of each run. For the
steps the duration is reconstructed by replaying the queue of `scala.py` with the measured times: an empty
slot at the end of a wave counts as idle (it is exactly what a shared reserve would fill).
Tool: `campagna/strumenti/core_fermi.py scala|pilota` (reads only results already produced).

| measurement | configuration | step | idle cores |
|---|---|---|---:|
| 37034 | workers **without** lab options, old manager | 4 × 7, 5 min | 21.4% |
| 37034 | ditto | 2 × 14, 15 min | 24.2% |
| 37034 | ditto | 1 × 28, 100 min (interrupted by the time limit) | 68.5% |
| 37034 | ditto | **total** | **61.0%** |
| 37070 | corrected, repaired manager | 4 × 7, 5 min (4 closed out of 8) | 47.3% |
| 36957 | one target per job, old manager, right options | 1 × 28, 17 targets | 63.3% |
| 36962 | ditto | 1 × 28, 18 targets | 52.3% |
| 37061 | one target per job, **repaired manager** (so far 3 targets) | 1 × 28 | 29.7% |

Where the idle cores come from:

- **inside a target that is working**: even when no target has finished, each uses about
  72–87% of the cores given to it (37034 and 37070, steps of 7 and 14);
- **empty slots at the end of a wave**: in 37070 the 4 fast targets finish in 2–5 minutes and their slot
  stays empty until the end of the wave (it is the big part of the 47.3%);
- **blockings of the old manager**: at 28 workers a stalled target uses 7–13% of the cores
  (AW_21_22_07 and AW_21_22_08 in 37034); the remedy for this is the repaired manager, not the packing.

**What they say and what they do not.** All the measurements give shares of idle cores **above the agreed
threshold of 10–15%**, even the one with the repaired manager (29.7%, but only 3 targets, one closed in
48 seconds). This is **not** yet enough to decide on the single reserve: (1) the steps with the
right configuration are measured for now only in the first step; (2) the comparison «steps against
one target per job» on the same targets, same node and same binaries is in progress (37070);
(3) part of the idle cores lies inside the targets (72–87% usage) and a shared reserve
recovers it only if a target can take and give back cores while it works, which the manager today
does not do (§13.5). When 37070 finishes, `core_fermi.py scala _cluster/campagna2/37070/scala-*
_cluster/campagna2/37070/solo-*` gives the two columns to compare (same budget of core-minutes per
target in the two variants).

### 15.3 Memory

Maximum sampled PSS of the process tree: 37034 4 × 7 **105.5 GiB**, 2 × 14 and 1 × 28
**108.4 GiB**; 37070 4 × 7 **90.1 GiB**. All under the 190 GB requested. PSS counts the pages of the
database proportionally: it is not private memory.

### 15.4 Composition and final check

- 37034: not reached (no target closed).
- 37070: AW_21_22_02 closed by the manager in 285 s and imported with the check; in the real parent from the
  book (8 exits) the single jobs and 3-minute manager runs closed 5 exits out of 8,
  **3 siblings remain open after 3 minutes of manager each**: `componi` refuses, rightly.
  So **the closure of the manager inside the single certificate is not yet proved on the cluster** and the
  time of the final check is not measured.
- Remedy ready: `campagna2_completa.py --solo-composizione --minuti-sorelle 20` (closes the
  target again, siblings up to 20 minutes), placed at the head of the job of the fallback measurement (§16.8).
- On the formats side (37034, complete): on the same 5 certificates binary is 61–62% of the
  text and is checked 13–28% faster (1–1.8 s per file of 1–7 MB, peak 0.3–0.4 GB).

### 15.5 Job 37070

`campagna/cluster/campagna2_completa.sh`, label `campagna2`, **37070.\<login-node>**, cpu03 (no
other job on the node at submission), 28 cores, 360 minutes, 190 GB. Only the missing part: the eight
targets fixed before 37034, **steps** (4 × 7 × 5 min, 2 × 14 × 15 min, then 1 × 28 × 36.25 min)
**against one target per job** (1 × 28 × 45 min), with the **same budget of core-minutes** per
target (28 × 45), so that an open target is censored at the same point in the two variants;
the last step and the single variant alternate target by target, so the time limit
cuts the two variants of the same targets. It does not repeat the formats part. Retrieval:

```
scripts/cluster/sol_ritira.sh campagna2 37070
python3 campagna/strumenti/core_fermi.py scala _cluster/campagna2/37070/scala-* _cluster/campagna2/37070/solo-*
```

## 16. The threshold fallback rule (user's proposal, 17 November 2026)

### 16.1 The rule

1. Every exit worked by the manager has a **time threshold**: `soglia0` minutes at the first round
   (parameter; the user's example is 20).
2. If an exit exceeds the threshold, **the move of X at the node just above is changed** (the X parent
   inside the book: the X node whose move leads to the exit, or to the opponent's node above
   the exit). The moves of the node are in order: first the skeleton's move, then the other moves
   of the book **within the safety floor**, from the best by book score.
3. **A new move is a fan**: all the exits under that move. The fan succeeds only
   if they all close; **it fails as soon as one of its exits exceeds the threshold** (or is lost). The threshold
   applies to each exit of the fan. Then the next move is tried, at the same threshold.
4. **When the moves of the node are exhausted, the threshold doubles** (20 → 40 → 80 → 160) and one retries from the first
   move, **without ever going up** beyond that node. Where there is only one admitted move the rule
   reduces to raising the threshold.
5. **Resume, never restart**: an exit retried with the higher threshold continues from the saved
   state of its manager; the threshold counts the **cumulative minutes** of that state. So the time of
   all the failed rounds of an exit is at most that of the last round.
6. After `giri` rounds (4: 20/40/80/160) the node is **exhausted**: it is reported, nothing else is tried there.
   Closing every exit is not mandatory: the decision on an exhausted node belongs to whoever coordinates.

### 16.2 Why it terminates

- A **node ledger** (round, index of the move under trial, threshold, outcome) is opened only at the X parent
  of an exit that exceeded the threshold **outside every fan already open**. An exit that
  fails inside a fan is attributed to that fan: it does not open a new node, neither below nor
  above.
- Outside the fans the skeleton never changes (the moves outside the nodes with a ledger remain
  the previous ones). So the ledgers are only at X nodes of the **initial skeleton**: a
  finite set (540 for White).
- Each fallback step advances **one** ledger by one step in the order (round, index): next
  move, or round + 1. The ledger of a node with M moves makes at most `giri × M` steps, then it is
  exhausted or succeeded, and is never reopened.
- Each step costs a finite time: at most (exits of the fan) × (threshold of the round), and in practice
  less, because the fan stops at the first exit beyond the threshold.
- So the steps are at most Σ_nodes `giri × M_nodo` (White: 4 × 1 202 admitted moves in all,
  §16.6, i.e. 4 808) and the rule **always terminates**. The unlimited fallback of §4 instead can
  feed itself (test R: 2 exits removed, 11 new hard ones). The test `test_terminazione_conta_i_passi`
  checks the count of the steps of a node (3 moves, 4 rounds: 12 steps).

### 16.3 Comparison with today's fallback (§4)

| | «forbid» fallback (§4, `politica` + `ripiega`) | «threshold» fallback (this section) |
|---|---|---|
| when | after a `FERMA`/`APERTA` run (and `insisti` runs) | as soon as an exit exceeds the threshold |
| what changes | exit forbidden forever, dynamic programming again on the ancestors (even very high up) | only the X parent; the other moves in the order of the book |
| difficult exit | leaves the proof | parked, resumed at the next round with double threshold |
| end | may not converge (test R) | always (§16.2) |
| time per exit | `minuti2` per run, extensions | 20/40/80/160 cumulative |
| choice of the move | cost estimated by the model | book score within the floor |

The two rules coexist: `crea --ripiego vieta` (default: Sol's tests stay the same) or
`crea --ripiego soglia`.

### 16.4 Implementation

- `campagna/libcampagna/soglia.py`: the rule as a **pure function** of skeleton, ledger and CONFIG
  (no clock): X parents, fans, threshold of an exit (the highest of the active fans that
  contain it), outcome of a trial, next step, phase 2 work. Outside the fans the
  exits with the same X parent form a unit: if one exceeds the threshold the others do not start.
- Ledger (§3.1), new events, checked like the others: `MOSSE <nodo> <n> <m1;m2;…>` (the moves
  in order, once), `PROVA <nodo> <giro> <indice> <soglia>`, `FINE_PROVA <nodo> <giro> <indice>
  RIUSCITA|FALLITA|ESAURITO <uscita>`, `CORSA2 <uscita> <soglia> <minuti cumulati> <avanza 0|1>
  APERTA|FERMA` (end of a threshold run), `PARCHEGGIO <uscita> <nodo:cartella>|- <byte>`.
- CONFIG: `ripiego` (`vieta`|`soglia`), `soglia0` (20), `giri` (4), `raddoppio_avanza` (0 = off;
  W > 0 minutes: §16.7), `parcheggio_gb` (0 = no limit).
- `campagna.py esegui --parcheggio DIR`: the manager states live in a node folder that
  survives the job and the fragment (`<DIR>/<id>/stato`, `<id>` depends only on the exit and on the
  CONFIG): an exit retried there **resumes**. Phase 2 works one exit at a time up to its
  cumulative threshold; a fan that has already failed does not start its other exits.
- `campagna.py soglia <stato> --comando-mosse … --comando-forza …`: the planning step
  (on the laptop, where the book is), repeated until nothing changes any more: it closes the trials that succeeded
  or failed, opens the new ledgers, chooses the next move or round, rebuilds the skeleton.
  The rebuild keeps **all the moves already seen** (from all the skeletons in the ledger) and changes
  only the forced ones: when the rule returns to a move at the next round, the fan is the same and its
  parked exits are the same. A move whose fan contains a lost exit
  fails at once, without manager time.
- `scheletro_libro.py --mosse NODO` (admitted moves in order) and `--scelte F --forzate F` (forced
  moves, then those already seen, dynamic programming only at nodes never seen). Tested on the real
  book: 14 s per rebuild, 0.8 GB, **same bytes twice**, forced move respected, all the
  2 087 exits and all the moves outside the node unchanged.
- `stato --soglie`, `pulisci --parcheggio` (removes only the states that will not be resumed),
  `frammenta --fase 2` (carries the thresholds in `soglie.txt`, keeps a fan in a single fragment,
  `--per-nodo` sends a parked exit to the fragment of its node), `unisci` (brings back `CORSA2` and
  `PARCHEGGIO`), `crea --ventaglio` (the whole skeleton is a single fan: for the measurements).
- **The key property remains**: the final certificate is always `componi` of the current skeleton,
  checked by the **unmodified** verifier from the initial position. The fallback only chooses
  which exits are needed. Also tested with an exit closed by the real manager inside a fan
  (`test_gestore_vero_chiude_nel_ventaglio`).

### 16.5 Disk plan for parked states

How much an open state occupies (pilots, `*.disco.txt`): stalled at 100 minutes 0.9–1.2 GB
(SAW_23_24_010, SAW_23_24_017, AW_23_24_35); at 200 minutes, stalled 0.24 GB (SAW_21_22_044),
moving 1.9–10.1 GB (SBW_17_18_031, AB_23_24_07, SAB_21_22_127, SAW_19_20_198); repaired manager,
closed at 115 minutes 14.4 GB (GAB_21_22_10), at 22 minutes 1.4 GB. Growth: typical ≈ 10 MB/min, maximum
≈ 125 MB/min. So a state at threshold T typically occupies 0.01·T GB and at most 0.125·T GB: at 20
minutes 0.2 GB (≤ 2.5), at 40 0.4 (≤ 5), at 80 0.8 (≤ 10), at 160 1.6 GB (≤ 20). (`esporta` without packs
makes about 1 GB of it at 100 minutes, but it serves to move a state, not to resume it in place.)

How many: one per exit beyond the threshold not yet closed, as long as its node has an active ledger.
In the pilots (38 manager targets, 36957 + 36962 + 37061) 16 out of 38 exceed 10–20 minutes (there is a
gap between 8.7 and 21.8 minutes), 14 exceed 40, 10 exceed 80, 9 exceed 160. For White (≈ 417
exits to the manager, §6.3): ≈ 175 parkings at the first round (typical ≈ 35 GB, maximum ≈ 0.45 TB), ≈ 100 at the
fourth round (typical ≈ 0.16 TB, maximum ≈ 2 TB), plus those of the new fans. The local disk of a
node (8.7 TB) holds them; `/work` does not (no state in `/work`). `parcheggio_gb` sets a cap per
node: beyond it, the states cheapest to redo (fewest minutes) are removed first, never the one just
parked; an exit without a state restarts from zero (cost at most its threshold).

If the node changes: the ledger knows where each state is (`PARCHEGGIO nodo:cartella`). The
exit is sent to the fragment of its node (`frammenta --per-nodo`); if that node is not available, either the
state is copied (it needs the transport between nodes requested in §9 and §13.5, which today does not exist) or the exit
restarts from zero on the other node: the logical result is the same (fixed sequence), only the
time already spent is lost (at most half of the total, with doubling).

### 16.6 What the book says (on the laptop, without search computations)

- **Admitted moves** (floor −3) at the 540 X nodes of White's skeleton: 1 move at **303**,
  2 at 70, 3 at 50, 4 at 44, 5 at 31, 6 at 22, 7 at 15, 8 at 4, 9 at 1 (1 202 in all). At more than
  half of the nodes the rule reduces to raising the threshold.
- **Fans** (`campagna/strumenti/ventagli_libro.py`, 24 nodes with at least 2 moves, chosen at a fixed
  step): the second move brings **a median of 35.5 exits** (8–295; only 4 out of 24 have ≤ 10),
  against 11.5 for the skeleton's move. «About six exits per fan» holds only at the low nodes:
  the new move often brings a sub-skeleton with other X nodes chosen by the dynamic
  programming.
- **The known hard exits of the pilots** (10, inside White's skeleton): 3 have a parent with a
  single move; for the other 7 the fan of the second move has 19, 19, 106, 115, 256, 399, 405
  exits. The hard exits leave the book early (up to 23–24 pieces) and their parent is high: there a
  fan is big. The 251 sample exits not solved at 10⁸, plus AW_23_24_35, lie under
  92 X parents.

### 16.7 Parameters left to the data, and which datum of pilot 37061 fixes them

- **`soglia0`.** In the old pilots the closures lie at ≤ 8.7 minutes (21 cases) or at 21.8–117.7
  minutes (8 cases): with the old manager a threshold between 10 and 20 minutes falls in the gap and gives the same
  set (16 out of 38 beyond). It is fixed by the **distribution of the closing minutes of the targets of
  37061** (lines `fine … sorveglianza X min: gestore finito` of `avanzamento.txt`): if the gap remains
  with the remedies for the blocking, `soglia0` = its lower edge rounded up; if it fills, the
  smallest value that leaves above the threshold only the targets that then do not close within 160
  minutes. So far 37061: 0.8, 21.6, 114.9 minutes (3 cases: not enough).
- **`raddoppio_avanza`.** The `radice` line (pn of the root) is needed **along** the runs of 37061: for
  the targets closed late (like GAB_21_22_10 at 115 minutes) was the pn already falling in the last W minutes
  before 20/40/80? And for those stopped or open at 200 not? If the descent separates the two classes,
  W = the window that separates them; if not, the rule stays off (0). **Warning:** 37061 keeps
  `traiettoria.tsv` (facts, decided, CPU) but the trace with the `radice` lines is in SCRATCH and is
  deleted: to fix this parameter the trace (at least the `radice` lines) must be retrieved in the
  next pilot. The «30 minutes without a new radice line» decisions of `sorveglia2` are the only
  signal that remains.

### 16.8 Fallback measurement (ready, not launched)

Purpose: measure directly «new failures per fallback» and the size of the fan, with the
repaired manager and a short threshold (15 minutes).

- Material (on the laptop, `campagna/strumenti/prepara_ripiego.py`, book data, ignored by git
  in `_libro_carico/ripiego_misura/`): known hard exit → X parent → second admitted move →
  sub-skeleton of the fan. From the sample exits not solved at 10⁸ (sorted list), the
  first **10 distinct parents with at least 2 moves and fan ≤ 120**: fans of 19, 19, 23, 25, 26,
  33, 56, 59, 70, 99 exits (429 in all). Excluded for cost AW_23_24_35 (399 exits); the fans
  of the pilots' hard exits are ready in `_libro_carico/ripiego_misura/pilota/`.
- Job (`campagna/cluster/ripiego_misura.sh`): first the composition left incomplete in 37070
  (§15.4, up to 150 minutes), then for each fan `crea --ripiego soglia --soglia0 15 --giri 1
  --ventaglio`, phase 1 on **all** the fans (24 single jobs together: the main number,
  exits beyond 10⁸ per fallback), then phase 2 fan by fan with the repaired manager up to the
  first exit beyond 15 minutes, as long as there is time. Result in `ripiego.json`: exits, closed by the
  single job, beyond 10⁸, lost, manager runs, closed under the threshold, first exit beyond the threshold,
  outcome of the fan (or censored). Tested locally on the path without database.
- Command (from Git Bash, from the root of the copy, **only when `campagna2` is free**, i.e. 37070
  finished; check first that `grep -c` of the carriage returns on `campagna/cluster/ripiego_misura.sh`
  gives 0):

```
SOL_FULLDB=1 scripts/cluster/sol_lungo.sh campagna2 28 720 190 campagna/cluster/ripiego_misura.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
scripts/cluster/sol_ritira.sh campagna2 <id>
```

### 16.9 Tests

`campagna/tests/test_ripiego.py` (in `esegui_test.sh`), real worker and checker, fake manager
that never closes for the thresholds, real manager for a closure: failed fan → next
move → successful fan → **a single `VALIDO` certificate alone with its closure**, only the
exits of the last move, nothing redone, **the same plan event by event in a new state**;
a single move → doubling with **resumption** of the parked state (created once, counter that
grows, cumulative minutes T0 then 2·T0) → exhausted → «senza rimedio», `componi` refuses, `pulisci`
removes the state; a fan stops at the first exit beyond the threshold, a lost exit makes
the fan fail without manager; real manager that closes inside the fan with the single certificate
`VALIDO`; fragments and merging of threshold runs; `crea --ventaglio`; plus four pure tests
(options as in the pilot, order of the steps and doubling if it advances, reading of the `radice` line,
count of the steps). **Quick suite: 40 green** (10 original, 20 of Sol, 10 new).

**Launched** on 18 November at the coordinator's request: **37072.\<login-node>**, label `ripiego` (sources, build, SCRATCH and archive `/scratch_local/<user>/dama/campagna/ripiego` separate from `campagna2`), cpu04 (no other job on the node), 28 cores, 720 minutes, 190 GB. In addition to the above: for each fan `<nome>.radice.tsv` (`inizio` and `radice` lines of each manager run, to calibrate `raddoppio_avanza`) and in `ripiego.json` the core-seconds of phase 1 and of each manager exit (`cpu.tsv` of each run), with the share of idle cores. Retrieval: `scripts/cluster/sol_ritira.sh ripiego 37072`.

## 17. Analysis of 37070 and 37072 (18 November 2026)

### 17.1 Packing: steps against one target per job (37070)

Same 8 targets, same node (cpu03, free), same binaries, corrected configuration, repaired
manager, **same budget of 28 × 45 core-minutes per target** in the two variants. Steps:
4 × 7 × 5 min → 2 × 14 × 15 min → 1 × 28 × 36.25 min. CPU = core-seconds used (manager, workers,
check); «assigned» = workers × wall time (what a fixed slot really costs).

| target | steps: closed at | wall (s) | CPU (s) | assigned (core-s) | single: wall (s) | CPU (s) | assigned (core-s) |
|---|---|---:|---:|---:|---:|---:|---:|
| AW_19_20_26 | 7 cores | 108 | 293 | 756 | 102 | 273 | 2 856 |
| AW_21_22_07 | 7 cores | 151 | 265 | 1 057 | 135 | 246 | 3 780 |
| AW_21_22_08 | 7 cores | 232 | 522 | 1 624 | 210 | 478 | 5 880 |
| AW_21_22_02 | 7 cores | 285 | 1 408 | 1 995 | 88 | 1 167 | 2 464 |
| AW_21_22_12 | 14 cores | 590 | 4 213 | 6 118 | 258 | 3 886 | 7 224 |
| AW_21_22_27 | 14 cores | 552 | 3 293 | 5 586 | 193 | 2 562 | 5 404 |
| AW_21_22_35 | **open** (budget finished) | 3 431 | 55 879 | 76 846 | **closed** 2 666 | 54 961 | 74 648 |
| AW_19_20_28 | open | 3 400 | 56 344 | 76 104 | open 2 720 | 63 775 | 76 160 |

- **Closed:** steps 6, single 7. The same 6 have **the same root certificate, byte for
  byte**, and the same expansions in the two variants (`confronto.json`): the number of cores and the restarts
  change neither verdicts nor certificates.
- **Core-seconds per closed target, on the 6 closed by both:** CPU steps 9 994, single 8 612
  (+16% for the steps: the restarts at promotion lose the sessions); **assigned steps 17 136,
  single 27 608 (−38%)**. On the 4 fast ones, closed at 7 cores: CPU +15%, assigned −64%, wall only
  +45% (776 s against 535 s with a quarter of the cores). **It confirms the sequential limit** reported by the
  work on the manager: with 4 times fewer cores a fast target takes only 1.45 times longer.
- **The cost of the steps lies in the promotions:** AW_21_22_35 in the single variant closes in 44 minutes with
  5.9·10¹⁰ expansions; in the steps, after two restarts, it spent the same CPU (5.6·10⁴ s, 6.1·10¹⁰
  expansions) without closing within the budget.
- **Idle cores:** steps 4 × 7 **47.3%**, 2 × 14 **26.6%**, 1 × 28 **27.2–28.2%**, **total 29.4%**;
  single total **28.6%** (fast 90–94%, medium 46–53%, long 16–26%). The total is dominated by the two
  long targets, which at 28 cores leave about a quarter of the cores idle even while working.
- **Memory** (maximum PSS of the tree): 4 × 7 90.1 GiB, 2 × 14 114.9 GiB, 1 × 28 140.3 GiB,
  single 136.6 GiB. Under the 190 GB.

**Recommendation.** We are at ~29% idle cores in both forms: the agreed threshold
(30–40%: reconsider) is reached. The useful datum is not the total but where the idle cores are: in the
fast targets at 28 cores (90%) and inside the long targets (a quarter), while the steps lose
work at every promotion. Therefore:

1. **At once, without changing the manager: different steps.** A single small and long step, then
   directly 28: `--gradino 7,4,15,38 --gradino 28,1,<resto>,160`. In 37072 all the 30 manager closures
   are within 9.5 minutes at 28 cores; at 7 cores (×1.45) they are within ~14 minutes. A single
   promotion instead of two.
2. **Then, the single shared reserve** (to be implemented later, minimal design):
   - *Who decides:* the campaign driver on the node (one per 28-core job) keeps the list of the
     targets in progress and gives each a cap of workers P_i; simple deterministic rule:
     start at 7, when a target finishes its cores go to the target running for the longest time,
     without ever taking cores from a job already started (the cap goes down only for new starts).
   - *How the manager applies it:* the «physical» cap file already proposed in §13.5 (`processi P`,
     `memoria_gb G`), read only by the executor at every admission. Logical CONFIG unchanged (P = 28,
     window 168, fixed sequence): no restart and no lost sessions.
   - *Repeatability:* the decided jobs, the facts used and the root certificate are a function of the
     CONFIG and of the results, not of the cores: the manager says so (fixed sequence) and
     `confronto.json` confirms it (6 identical certificates across 7, 14 and 28 cores with restarts). Only time changes.
   - *Memory:* G_i proportional to P_i, sum ≤ 160 GiB; the manager's memory model already
     suspends sessions under its limit. Measured: 4 targets at 7 cores 90 GiB, 1 at 28 cores 140 GiB.
   - A change to the manager is needed (hot reading of the cap): outside `campagna/`.

### 17.2 Composition

Not yet proved on the cluster. In 37070 three siblings remained open after 3 minutes. In 37072 the
step was **skipped** («saltato composizione-bersaglio: caso peggiore 150 min»): the target was
closed again in 88 s, then the time guard required 10 + 7 × 20 = 150 minutes (seven siblings to the
manager up to 20 minutes) and the window given to the step was 150 minutes in all, of which
148 remained: my margin error (window equal to the worst case). Launched a single
targeted completion, **37074.\<login-node>** (label `campagna2`, 240 minutes, composition only,
`campagna/cluster/composizione_misura.sh`). **Outcome of 37074** (cpu04, 52 minutes): target
closed again in 88 s and imported with the check; in the real parent (8 exits) 3 closed by the single
jobs, 2 siblings closed by the manager within 20 minutes, **2 siblings still open after 20 minutes
each**: `componi` refuses again, rightly. **The composition with a manager exit
remains proved only locally** (tests `test_certificato_con_gestore`,
`test_gestore_vero_chiude_nel_ventaglio`, unmodified checker); time and memory of the final
check on the cluster are not measured. The parent of AW_21_22_02 is a wrong choice for this
test: two siblings are hard. To close it a sub-skeleton chosen to be closable is needed
(for example a fan of 37072 that already succeeded, C028 or C036: 70 and 99 exits, of which 7 and 5 closed
by the manager within 10 minutes); not launched.

### 17.3 Fallback: the 10 fans (37072, threshold 15 minutes, repaired manager)

| fan | exits | closed by the single job | beyond 10⁸ | closed by the manager ≤ 15 min | beyond 15 min | not tried | outcome | CPU (core-s) |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| C000 | 19 | 19 | 0 | 0 | 0 | 0 | succeeded | 663 |
| C017 | 26 | 26 | 0 | 0 | 0 | 0 | succeeded | 196 |
| C019 | 25 | 25 | 0 | 0 | 0 | 0 | succeeded | 727 |
| C020 | 23 | 23 | 0 | 0 | 0 | 0 | succeeded | 337 |
| C028 | 70 | 63 | 7 | 7 | 0 | 0 | succeeded | 17 356 |
| C036 | 99 | 94 | 5 | 5 | 0 | 0 | succeeded | 17 118 |
| C011 | 33 | 12 | 21 | 2 | 1 | 18 | failed | 32 648 |
| C021 | 19 | 7 | 12 | 2 | 1 | 9 | failed | 22 677 |
| C039 | 59 | 46 | 13 | 12 | 1 | 0 | failed | 34 175 |
| C044 | 56 | 25 | 31 | 2 | 1 | 28 | failed | 22 969 |
| **total** | **429** | **340 (79%)** | **89** | **30** | **4** | **55** | **6 of 10** | **148 866** |

- The 30 manager closures are **all within 9.5 minutes** (median ~3 minutes, median CPU
  2 074 core-s); the 4 exits beyond the threshold were open at 15 minutes. No exit lost.
- **New failures per fallback.** Observed: 4 out of 10 fallbacks (0.4: the fan stops at the first).
  Estimate of the complete count: among the exits given to the manager 4 out of 34 exceed 15 minutes (12%); a
  fan has on average 8.9 exits beyond 10⁸; so **≈ 1.0 exits beyond the threshold per fallback**
  (0.6–1.5 with the uncertainty of 4 cases out of 34), **concentrated**: C044 and C011 have 31 and 21 exits beyond
  10⁸, the 6 successful fans at most 7. The old count (~1.4 at 15 minutes) was made with the
  wrong configuration. For the rule what counts is the probability that a fan succeeds: **0.6**; with
  M independent moves a node finds a good fan after 1.7 attempts on average.
- **Cost:** successful fan 196–17 356 core-s (median ~700: 4 out of 6 closed by the single
  jobs alone); failed 22 677–34 175 core-s, of which ~6 000–20 000 for the exit that reaches 15 minutes.
- **Phase 1:** 62 core-s per exit on average (26 815 core-s for 429 exits, jobs up to 10⁸).
- **Idle cores:** phase 1 of the fans 29–85% (fans of 19–99 exits on 24 slots: the tail of the
  fan waits for the longest job); manager 57% (the closures in 2–4 minutes at 28 cores use
  few cores: same fact as 17.1).
- **Before giving a fan to the manager, look at phase 1:** the 4 failed fans had 12–31
  exits beyond 10⁸, the 6 successful ones 0–7. Ordering the alternative moves by number of exits beyond 10⁸
  after the sampling in phase 1 (instead of only by book score) would avoid almost all the
  failures of this measurement. It is a policy change to be decided (16.1, point 2).

### 17.4 Initial threshold and `raddoppio_avanza`

- **`soglia0` = 30 minutes (proposal).** 37072: no closure between 9.5 and 15 minutes (34 cases). 37061
  (repaired manager, 21 targets finished): 15 closed within 15 minutes, 18 within 30, then **gap between 24 and
  78 minutes** (78, 115, one open at 200). Any threshold between 24 and 78 closes the same set;
  30 is the low edge, hence the smallest cost of an exit that fails. Compared with 15 it closes 3
  more targets out of 21 (14%), i.e. 3 fewer fallbacks every 21 exits to the manager, at the price of 15
  more minutes only for the exits that fail anyway (~13%). With doubling, 30 → 60 does not
  add anything (gap up to 78): `giri 3` (30/60/120) or a second threshold of 120 is equivalent.
  Solidity: medium; the gap comes from 21 + 34 exits, of Black and of White, repaired manager.
- **`raddoppio_avanza` = 0 (off, proposal).** The `radice` lines are there (5 605 lines), but the pn
  of the root does not fall regularly: it jumps up and down when the upper graph splits
  (examples: 9 → 1 943 → 1 943; 93 → 9 → 33 995; 103 872 → 36 → 48 803). Of the 4 exits beyond the threshold
  only one has a falling pn (473 → 315 → 62). Above all **no exit was carried beyond
  15 minutes**, so it is not known which would have closed with doubling: the criterion is not
  verifiable with these data. Solidity: low; to calibrate it one would need to retry the exits beyond the
  threshold at 30 and 60 minutes (the 4 of 37072 are known) and compare with the `radice` lines.

### 17.5 Estimate for White's campaign (2 097 exits, minimum-cost skeleton)

Declared assumptions: repaired manager; 20% of the exits beyond 10⁸ (37072: 20.7%; §6.3: 417) → ≈ 430
to the manager (340–620); `soglia0` 30; share beyond 30 minutes 12–14% (37061, 37072) → ≈ 55 exits
(35–90); for each: the run at 30 minutes, then the fallback (70% of the parents have ≥ 2 moves: on average 1.7
fans of ~25 000 core-s), or the doubling to 60/120 (30% of the parents have a single move: up to
~150 000 core-s); closures within 30 minutes on average 2 000–5 000 core-s; phase 1 62 core-s per exit.

| part | core-hours (CPU) central | range |
|---|---:|---:|
| phase 1 (2 097 exits) | 36 | 30–60 |
| manager, exits closed within the threshold | 400 | 250–700 |
| exits beyond the threshold, fallbacks and doublings | 1 550 | 500–4 000 |
| **total** | **≈ 2 000** | **≈ 800–4 800** |

With the measured core usage (~70%: 29% idle) ≈ 2 900 assigned core-hours are needed (1 100–6 900). With
4 jobs of 28 cores (2 688 core-hours per day): **≈ 1.1 days of computation** (0.4–2.6). In calendar terms
one must add: the doubling chains (an exit 30 → 60 → 120 minutes is sequential), the fallback
steps on the laptop between one round and the next, the PBS queue and the final check on one node (§13.3:
4.5–18.5 hours). **Order of magnitude: 2–4 calendar days for White.** The part beyond the
threshold (13% of the exits to the manager) makes about three quarters of the bill and is the most uncertain (4 cases out of 34
and 3 out of 21).

The three things that reduce it most:

1. **Fallback guided by phase 1**: sample the alternative fans with the single jobs (62
   core-s per exit) and give the manager first the one with the fewest exits beyond 10⁸; in 37072 it would have
   avoided the 4 failed fans (about −30% on the part beyond the threshold).
2. **Few cores for the fast targets**: 87% of the exits to the manager close in a few minutes using
   10–50% of 28 cores; at 7 cores the assigned ones drop by 64% (17.1). Steps 7 → 28 at once, shared
   reserve later.
3. **The threshold in the gap (30 minutes) and doubling only where needed**: fewer fallbacks and fewer parked
   states; the big fans (over ~100 exits) should be avoided or postponed.

## 18. Decisions of 18 November and measurements in progress

### 18.1 Decisions implemented

- **Steps:** `campagna/scala.py` without `--gradino` uses `7,4,15,38` then `28,1,100,160` (a single
  small step of 15 minutes, then 28 cores: a single promotion). It remains parametric.
- **Threshold fallback:** default `soglia0` **30** minutes (rounds 4: 30/60/120/240),
  `raddoppio_avanza` **off** (0).
- **Single shared reserve: only the `campagna/` side** (`campagna/libcampagna/tetto.py`). The file
  `tetto.txt` sits beside the manager's state (never inside), written atomically:
  `TETTO 1` / `processi P` / `memoria_gb G`. The node driver writes it; `ripartisci(attivi)`
  divides the 28 cores of a job in order of start (7 each, the rest to the oldest, memory in
  proportion). With CONFIG `tetto 1` the guide passes `--tetto <file>` to `dama_gestore esegui`
  (an option the manager today does **not** have: off by default). The manager will have to read it at every
  admission. Test with a fake manager that reads it: it sees the initial value and the change halfway
  through the run (`test_tetto_letto_dal_gestore_finto`).
- **Ordering of the moves by sampling** (CONFIG `ordine_mosse assaggio`, **off** by default:
  `libro`, the user's rule). When a fan fails, `soglia` rebuilds the fan
  of each move of the node (cache in `ripiego/ventagli/`), writes the exits not yet tried in
  `assaggio.txt` and waits; `esegui --fase 1` works them with the single jobs; at the next `soglia`
  step the move not yet tried in this round with **the fewest exits beyond the single job**
  goes first (at equal number: book order). Test `test_ordine_per_assaggio`: after a1 failed,
  a3 (0 hard exits) goes ahead of a2 (2), a2 never reaches the manager.
- Local tests: **43 green** (10 original, 20 of Sol, 13 of the fallback).

### 18.2 The two orders on the 10 fans of 37072

| | book order (measured) | order by sampling |
|---|---|---|
| failed fans | 4 of 10 | not measurable from 37072 (see below) |
| exits beyond 10⁸ in the fans | succeeded 0–7, failed 12–31 | the minimum among the node's moves is chosen |
| cost of a failure | 23 000–34 000 core-s | — |
| cost of the sampling | — | ~62 core-s per exit: with 4 moves of ~35 exits ≈ 8 700 core-s per node |

37072 measured only the second move of each node: to say how many failures the sampling
would have avoided one needs the exits beyond 10⁸ of the **other** moves of the 4 failed nodes (5, 3, 5 and 5
admitted moves). What the data say: in the 10 fans the number of exits beyond 10⁸ almost completely separates
succeeded (≤ 7) and failed (≥ 12; C039 had 13 and closed 12 exits before falling).
The sampling of a node costs about a third of a failed fan: it pays off if it avoids a failure
at least every three nodes. Measurement that decides it (not launched): phase 1 on the other moves of the 4
failed nodes, about 500 exits, ~30 000 core-s, some twenty minutes on one node.

### 18.3 Measurements launched

- **A, composition on the cluster** (`campagna/cluster/composizione_ventaglio.sh`): **37075.\<login-node>**,
  label `composizione`, cpu02 (no other job), 240 minutes. Fan **C028** of 37072
  (70 exits: 63 closed by the single job, 7 by the manager within 8 minutes), leaves in **binary**
  (`--formato binario` also for the manager's workers), exits to the manager up to 60 minutes,
  `componi` with check in the folder of the closure only, then the final check redone by hand
  with the explicit request under `/usr/bin/time -v`. Result in `composizione.json` (verdict,
  binary and text files, bytes, time and memory of the check); if `componi` refuses, the reason is in
  `componi.log`. Archive of the closure: `/scratch_local/<user>/dama/campagna/composizione/`.
  Retrieval: `scripts/cluster/sol_ritira.sh composizione 37075`.
- **B, resumption of the exits beyond the threshold** (`campagna/cluster/ritenta_misura.sh`):
  **37076.\<login-node>**, label `ritenta`, cpu03 (a job of another user already present), 420
  minutes. The 4 exits beyond 15 minutes of 37072 and the 2 open siblings of 37074. The states of those
  jobs were in SCRATCH and are gone: the first round rebuilds them up to 15 minutes (deterministic
  manager), then **resumption from the parked state** up to 30 and 60 cumulative minutes, round by
  round. Per exit and round: closed or not, minutes, CPU, parked bytes, `stato_ripreso`, `radice`
  lines (`<nome>.radice.tsv`). Retrieval: `scripts/cluster/sol_ritira.sh ritenta 37076`.

## 19. The user's decisions of 18 November and comparison of the fallback rules

### 19.1 The user's decisions implemented

- **Floor −3 confirmed** (no change).
- **A node at the end of the rounds continues**: default `giri` **0 = no limit**; the threshold keeps
  doubling (30, 60, 120, 240, 480, 960 … cumulative minutes), the node never stops.
  `giri N > 0` remains available. Test `test_decisioni_del_18_novembre` (at the tenth round the rule
  still gives the next step, threshold 30 · 2¹⁰).
  **What changes in termination (§16.2):** with `giri 0` the rule no longer has a limit of steps
  by construction: an exit that never closes makes the threshold of its node double without end. It
  stops by time or by budget, decided by whoever coordinates; the count of steps remains finite for every
  given maximum threshold (rounds × moves).
- **Order of the moves:** the rule to adopt is decided by the measurement of 19.2 (S-libro against
  S-assaggio; order by sampling implemented in §18.1, off by default).
- **Cores taken and given back during the run:** the manager side is entrusted to Sol; `tetto.py` is the starting
  contract, nothing else changed.

**Disk plan at long thresholds.** Measurements of the resumption (37076, repaired manager): states
parked at 15 minutes 0.14–1.20 GB, at 30 minutes 0.66–3.70 GB (R_C021: 3.7 GB, ≈ 120 MB/min, the
maximum seen; the others 22–35 MB/min). With unlimited thresholds an exit open at T minutes typically occupies
0.02–0.035·T GB and at most ~0.125·T GB: at 240 minutes 5–8 GB (≤ 30), at 480 10–17 GB
(≤ 60), at 960 19–34 GB (≤ 120). How many get there: of the repaired manager's targets 1 out of 21 was
open at 200 minutes (37061), 3 out of 21 beyond 30. For White (≈ 430 exits to the manager): ≈ 20 beyond
240 minutes, ≈ 5–10 beyond 480. Parking at steady state: ≈ 0.3–0.5 TB typical, ≈ 1.5–2.5 TB in the worst
case (≤ 8.7 TB of a node's disk). It holds, with two conditions: `parcheggio_gb` below the free disk
of the node (the exits most expensive to redo remain, the others restart from zero) and the exits at
long thresholds always on the same node (`frammenta --per-nodo`), because a transport of 20–100 GB between
nodes does not exist.

### 19.2 Comparison of the three rules (declared before launch)

**Rules.** S-libro (threshold, moves by book score, the user's rule); S-assaggio (threshold,
moves ordered by the exits beyond 10⁸ after the single jobs on the fans); V (the previous rule:
forbid the exit, dynamic programming of the book with `--locale`, only under the node).

**Cases.** White X nodes with at least 3 admitted moves within the floor −3: **167 out of 540
(31%)**. Only there can S-libro and S-assaggio differ (with 2 moves, after the first failure only one
alternative remains); V can differ everywhere. 10 cases taken (`campagna/strumenti/prepara_regole.py`,
book data ignored by git): the 3 nodes of 37072 whose exit remains open even at 30 minutes in
37076 (C011, C021, C044: start = the second move, the failed one), SAW_21_22_044 and
SAW_17_18_032 (hard exits of the pilots), and 5 nodes of the sample (C028, C036, C039, C052, C056: start =
the skeleton's move). Starting fans of 8–108 exits.

**Procedure** (`campagna/cluster/regole_misura.py`). For each case: a **common base**, counted
separately (phase 1 on the sub-skeleton, then the manager one exit at a time up to the first exits beyond
30 minutes, at most 45 minutes); if no exit exceeds the threshold the case is empty (the rules
coincide). Then three identical copies of the base (ledger, pool, parked states) and each rule
works in steps until: **RISOLTO** (all the exits of the current skeleton with an accepted
certificate), **BUDGET** or **BLOCCATO** (no step possible; for V: no skeleton avoids the
forbidden ones). The rebuilder is the same book, on the node (numpy is there: test job 37078).

**Equal budget for the three rules, declared:** threshold 30 minutes; per rule and case **50 000
core-seconds** and **60 minutes of wall time** (checked between one step and the next: a step can exceed it,
the excess is in the results); base up to 45 minutes. The cases go one at a time, the three rules of
a case one after the other: the end of the job cuts whole cases, never a single rule.

**Measurements per rule and case:** solved or not; core-seconds up to resolution (everything: single jobs
including the sampling, discarded jobs, manager, planning and rebuilder); minutes of wall time;
new exits generated; new failures (manager runs ended beyond the threshold or stalled, lost exits);
steps.

**Decision rule (declared before launch).** With 6–10 valid cases:
1. a rule is **better** if it solves, within the budget, at least **2 more cases** than the other;
2. otherwise, on the cases solved by both, if it costs less in core-seconds in at least **5 cases out of 6**
   (or 6 out of 7, 7 out of 8 …: sign test, one-tailed, p ≤ 0.11) **and** the median ratio of core-seconds
   is at least **1.5**;
3. otherwise the two rules are **not distinguishable with these cases** and the user's rule
   (S-libro) is kept, which terminates by construction with a limit of rounds and changes as little as possible.
Differences smaller than a factor 1.5 are not considered real: a single case failed at 30 minutes
is worth ~20 000 core-seconds, as much as half the budget.

**Launched:** **37083.\<login-node>**, label `regole`, cpu04 (empty), 28 cores, 1800 minutes, 190 GB.
Retrieval: `scripts/cluster/sol_ritira.sh regole 37083` (results in `regole.json`, even partial).
Local test of the whole chain (real book, fake manager, thresholds of seconds) passed for the three
rules.

### 19.3 Composition on the cluster (37075)

Fan C028: 70 exits (63 single job, 7 manager), binary leaves; **single certificate
`VALIDO` from the unmodified verifier** in the folder with the closure only: 106 files (98 binary,
8 text), 1.23 GB, final check 137 s, 7.0 GB maximum RSS.

### 19.4 Memory and time of the final check

From the code (`verify/src/cert_check.cpp`, read only): the checker keeps **all** the
certificates of the closure open (`opened_`) until the end; a text certificate sits entirely in memory
(lines, records, indices), a binary one only with the index of the first keys of the blocks and the references,
plus a common block cache (256 MiB, `--memoria`). The database is mapped read-only.

Measurement (small job **37082**, cpu02, on the closure of 37075 kept on the node's disk; peaks
from `smaps_rollup`):

| principal | seconds | RSS (GB) | of which clean file pages (GB) | own memory, anonymous (GB) |
|---|---:|---:|---:|---:|
| composition (70 exits, 106 files, 1.23 GB) | 137 | 6.68 | 6.13 | **0.59** |
| ditto with `--memoria 64` | 137 | 6.52 | 6.13 | **0.44** |
| closure of a manager exit (7 cases) | 1.5–26 | 0.37–3.73 | 0.32–3.45 | 0.06–0.31 |
| binary leaf of 44–72 MB (4 cases) | 5.7–8.7 | 1.08–1.34 | 0.95–1.20 | 0.14–0.15 |

- The 7 GB of RSS are almost all **pages of the database and of the files read and left mapped** (clean,
  reclaimable by the system): they grow with the part of the database touched, they are not memory of the
  checker. The own memory is 0.44–0.59 GB for 70 exits: it grows with the files kept open
  (~0.3 GB per GB of binary package, plus 0.06 GB fixed).
- Time: ~9 MB/s of package (137 s for 1.23 GB), linear in the bytes.
- **White, 2 097 exits:** the estimated binary package is 80–120 GB (§8.3 in text × 0.6 for binary,
  §15.4) → own memory **≈ 25–40 GB**, file pages up to the size of the database touched
  (≤ 118 GB, reclaimable); check **≈ 2.5–4 hours** at 9 MB/s. It fits in a job of 28 cores and 190 GB.
  If the package stayed in text the own memory would be 3–5 times larger (text is kept
  entirely in memory): **binary leaves mandatory** for the campaign's pool.
- **In pieces?** Not needed for memory or time. The final check remains a single one (the CLI accepts
  one principal and rereads the whole closure, §13.3). The exits can be checked in advance and in
  parallel (as the guide already does when one closes) to find a broken certificate early, but they do not
  replace the single final check. No change to the verifier.

## 20. Comparison of the rules interrupted, the user's decisions, second stage with the parallel worker (18 November)

### 20.1 The partial results of 37083 and why it was stopped

The coordinator stopped 37083 after 7 hours, by decision of the user: a **parallel worker**
(more cores inside a single job, shared table; branches `astra/parallela` and `opus/indagine-par`, note
`docs/INDAGINE_PAVIMENTO_PARALLELA.md` of that branch) closes the hard exits as a single job much
sooner than the manager. With it the fallback would trigger more rarely and on different exits: the comparison with
today's manager no longer answers the right question.

2 cases out of 10 done (C011 complete, C021 without V):

| case | common base (core-s / min) | rule | core-s | min | exits solved / of the skeleton | new exits | outcome |
|---|---|---|---:|---:|---|---:|---|
| C011 | 54 183 / 48 | S-libro | 53 656 | 48 | 111 / 126 | 120 | budget |
| | | S-assaggio | 56 869 | 47 | 84 / 104 | 81 | budget |
| | | V | 71 972 | 82 | 27 / 35 | 204 | budget (one long step beyond the cap) |
| C021 | 44 657 / 39 | S-libro | 47 364 | 62 | 70 / 81 | 73 | budget |
| | | S-assaggio | 53 281 | 76 | **139 / 140** | 132 | budget |
| | | V | — | — | 4 / 10 at the stop | — | interrupted |

Honest reading:
- **No case solved by any rule**: by the declared decision rule (19.2) the data
  **do not distinguish** the rules. The budget of 50 000 core-s was too tight: the base alone cost
  45 000–54 000 core-s, i.e. each rule had the price of a base alone to finish.
- In both cases **the exit beyond the threshold had its X parent under the node of the case**, not the node
  itself: the threshold rule changed move there (C011: a node with 2 moves, then a second with 4;
  C021: a node with 3 moves). The criterion «at least 3 moves at the node of the case» was not enough: it must be asked of the
  X parent of the exit that fails.
- Where the order matters (C021, parent with 3 moves) S-assaggio skipped the move with 20 exits beyond
  10⁸ and took the one with 6: its fan succeeded and at the budget **one** exit remained to
  close out of 140; S-libro had taken the move with 20 and 11 out of 81 remained. It is one case, consistent with
  §17.3 (fans with few exits beyond 10⁸ succeed), not a proof.
- V changes more: on C011 7 rebuilds, 204 new exits, final sub-skeleton of 35 exits
  (the dynamic programming changed the node of the case and those below several times).
- The measured cost contains the rebuilder on the node (about 15 s of CPU per rebuild): little
  compared with the 50 000 core-s.

### 20.2 The user's decisions

- **Minimum-cost skeleton for Black too** (≈ 1 171 exits to the manager instead of 2 114 for the
  current skeleton; the user's reason: tighter estimate, and the parallel search tackles precisely the
  difficult positions).
- **Floor −3** (confirmed).
- **Doubling without limit** (`giri 0`, §19.1).
- **Core reserve off** (`tetto 0`; the manager side is Sol's, §19.1).

### 20.3 Alternative second stage: «exit beyond 10⁸ → a single parallel job» (design)

Design and interfaces only: the parallel worker is not yet consolidated (high memory, outcome not
repeatable from run to run, accepted by the user). No code that depends on its details.

**What it is today, from `tools/par/pilot.py` and from the note.** It is the same command as the single jobs,
`dama_solver risolvi --fen … --obiettivo … --modo indizi --db kingsrow2 …`, with in addition `--threads N`,
large fixed table (`--mib-tabella 32768–49152`), archive (`--mib-archivio 40960–49152`),
`--max-secondi`, `--chiusura-finale no`. It writes in the `--uscita` folder the same files as the single
job (`esito.txt` with `certificato <nome> … <impronta>`, `configurazione.txt`, `statistiche.txt`)
and a **binary root certificate, closed in itself** (without lemmas it has no references: the pilot
checks it alone with `dama_verify cert --richiesta …` and an empty folder), 306–719 MB in the three
exits measured. The pilot packs each run in a hash-bound manifest (`COMMIT` →
manifest with inputs, result, files by digest): a run repeated with the same inputs
rereads the same result instead of recomputing it.

**How it enters the campaign.**
- It is a **single job with another command line**: the guide would launch it with the same scheme
  as phase 1 (folder `<id>.tmp` renamed when the job has finished, `codice`, `u/esito.txt`), the same
  `raccogli1` (certificate header, check with the unmodified verifier, then the
  pool) and the same `ESITO` line. Interface proposal (CONFIG, not implemented): `stadio2`
  `gestore|parallelo`; `opzioni2p` (the options of the parallel worker, decided by whoever consolidates it);
  `core2p` (threads per job); `memoria2p_gb` (declared cap of the job); `secondi2p` (the threshold:
  `--max-secondi`). In the ledger: `ESITO <uscita> 2 <esito> …` with a new line
  `PARALLELO <uscita> <core> <secondi> <impronta del manifesto>` (or phase `P`), so it is distinguished
  from the manager and it is known which package contains the result.
- **Resumption.** The parallel worker does not save its state midway through the search: a killed job is redone from
  the beginning; a finished job (folder renamed or manifest with `COMMIT`) is never redone, and the guide
  rereads the result from the package, verifying its digests. The outcome of a new run may
  differ (not repeatable): the ledger keeps **the first** accepted outcome and that is all.
- **Threshold resumption (the user's rule).** Without a saved state doubling does not resume: a
  second run at double threshold starts again. The total cost of an exit rises from T to 2T at most
  (30 + 60 + 120 = 210 instead of 120). It is recovered if the worker will be able to reread its own archive
  (`--archivio-leggi` exists in the worker for the manager): open question.
- **Single certificate.** The root certificate is binary, in the same format as the phase 1
  leaves: the composer cites it with a `rif` like any other exit (already tested with binary leaves:
  `test_dama_binario`, 37075). No change to the composer or to the verifier. If in the future the
  worker emitted child certificates or lemmas, the closure carries them as it does today for the manager.
- **Packing.** Peak memory ≈ table + 2 × archive + 20–25 GB (the archive is held
  twice at the merge): 64–68 GB with 32 GiB of table, 149–158 GB with 48 GiB. Inside a PBS job
  (≤ 28 cores, ≤ 200 GB; a node holds 2 of 190 GB: 56 physical cores, 503 GB):
  - slow exits: **1 × 28 cores, ~160 GB** per PBS job;
  - medium exits: **2 × 14 cores, ≤ 85 GB each** (table 16 GiB, archive ≤ 24 GiB);
  - exits that close in a few minutes: **4 × 7 cores, ≤ 45 GB** (table 8 GiB, archive ≤ 10 GiB).
  Admission rule: Σ (table + 2 × archive + 25 GB) ≤ memory of the job; the threads of a job
  on distinct physical cores (`pilot.measure` already does it). The passage between sizes is the step of
  §18.1 (a small attempt, then a big one), but here without resumption: the small step must be kept short.
  Useful datum: SAB_21_22_117 at 7 cores costs 3 600 core-s against 35 500 for the manager (516 s of wall time).
- **What remains for the manager.** The exits that the parallel job does not close within its threshold or its
  archive (`archivio_pieno`, `IGNOTO`), after the decided doublings; and the exits with outcome
  `PERDE_INDIZIO` ("loses, by hint") of the parallel worker, to be confirmed before forbidding them. The manager remains the third
  stage, with the threshold fallback rule unchanged.
- **Redo the measurement of the rules** with this stage: the same 10 cases (`_libro_carico/regole`),
  but with the case defined by the **X parent of the exit that fails** (20.1); base = phase 1 + parallel
  job at threshold; second stage of all three rules = parallel job; budget in
  **assigned core-seconds** (cores × wall time: a parallel job holds its cores) of at least 3–4 times
  the cost of the case's base (not a fixed value); the same decision rule as 19.2. The
  driver `regole_misura.py` changes only in the command of the second stage.

**Open questions for whoever consolidates the worker.**
1. Repeatability: can one have at least the same **verdict** on two runs with the same inputs (the
   certificate may differ)? If not, what variability of the outcome at fixed threshold (closes/does not close)?
2. Memory: a safe cap declarable in advance for (table, archive, threads)? Can the archive held
   twice at the merge be avoided? What happens at `archivio_pieno` (outcome, partial
   certificate)?
3. Resumption: can it save and reread its own archive at the end of the run, to resume at double threshold
   instead of starting again?
4. Threshold: is `--max-secondi` on the search time or on the total? Is the serial frame (merge,
   extraction, self-verification, 25–36% of the wall time) included?
5. Certificate: always a single binary file closed in itself? With `--certificati-figli` or lemmas, which
   references and in what format?
6. Outcome `PERDE_INDIZIO` and `IGNOTO` of the parallel worker: same semantics as the single job?
7. Several parallel jobs on the same node: does the per-core cap of §3 of the note (false sharing,
   ~2–5 M exp/s per team) apply per team or per node? Do two teams of 14 perform like one of 28?
8. Table: at 98–99.5% full the speed holds (note §5b); for the longest exits is more table or
   more archive needed?

### 20.4 Computation estimate for White and Black (updated)

Common assumptions: §17.5 (phase 1, share beyond 10⁸, share beyond the threshold, fallbacks). «Parallel» column:
**declared assumption** that the second stage costs as much as the manager divided by the ratio measured in
assigned core-seconds on the **3 exits, one run each** (SAB_21_22_117 6.0× at 28 cores and ~10× at
7 cores; SAB_21_22_061 6.2×; AW_23_24_35 9.1×): central **÷ 6**, range **÷ 3 … ÷ 10**. Black is
the minimum-cost skeleton (3 912 exits, ≈ 1 171 to the manager, 857–1 603), with the same cost per
exit to the manager as White (2 000 − 36 core-hours for 430 exits ≈ 4.6 core-hours) and the phase 1 of §13.5
(1.66·10¹¹ expansions ≈ 70–125 core-hours). **Assigned** core-hours (usage ~70%), 4 jobs of 28 cores =
2 688 core-hours per day.

| | White, today's manager | White, parallel job (assumption) | Black minimum cost, manager | Black minimum cost, parallel job (assumption) |
|---|---:|---:|---:|---:|
| phase 1 (core-hours) | 50 (40–85) | 50 (40–85) | 135 (100–180) | 135 (100–180) |
| second stage and fallbacks (core-hours) | 2 850 (1 050–6 800) | 475 (105–2 270) | 7 650 (2 180–25 350) | 1 275 (220–8 450) |
| **total (assigned core-hours)** | **≈ 2 900** (1 100–6 900) | **≈ 525** (150–2 350) | **≈ 7 800** (2 280–25 600) | **≈ 1 400** (300–8 700) |
| **days of computation, 4 × 28 cores** | **≈ 1.1** (0.4–2.6) | **≈ 0.2** (0.06–0.9) | **≈ 2.9** (0.8–9.5) | **≈ 0.5** (0.1–3.2) |
| final check (one node, §19.4) | 2.5–4 h | 2.5–4 h | 4.5–7 h | 4.5–7 h |

What weighs on the «parallel» column: three exits and one run each (variability of 1.6× in the
expansions between runs); memory (the slow exits take a whole PBS job); the lack of
resumption (doubling costs up to 2× more); and the fallback, which should trigger much more rarely
but is not measured with this stage. The calendar remains dominated by queue, fallback rounds and final
check: **1–2 days for White, 2–4 for Black** with the parallel job, against 2–4 and 4–10 with the
manager.

### 20.5 Update of the design (decisions of the user and of the coordinator, 18 November)

This part replaces, where different, 20.3 and 20.4. Design only: no code that depends on the
parallel worker, still being consolidated.

**Decisions recorded.**
1. **Verification per exit, option B** (the user's; `docs/VERIFICA_E_AVVIO.md` §6 and §8 of the branch
   `opus/seriale-verifica`): every exit remains verified **in full** by the unmodified
   verifier, but in the background; the node moves at once to the next exit. Discarded: verification in
   pieces (it leaves the «glue» at the top uncovered until the final check) and the absence of verification per
   exit (an error would be seen only after days, at the final check).
2. **The job is finished when `esito.txt` appears** (written last, synced, renamed;
   complete when its last `impronta` line coincides with the SHA-256 of the previous lines), not
   when the process exits: 4–8 s less per exit.
3. **Verifier unchanged** (no `native` build); in every per-exit verification
   `--memoria 4096` (option of the unmodified verifier).
4. **48 GiB table** for the slow exits; measured peak 102–105 GB per job, of which ~20 GB are
   database pages (shared among the node's processes); a merge transient remains of up to
   ~+29 GB for ~40 s (note `INDAGINE_PAVIMENTO_PARALLELA.md` §10.1).
5. **`--indice-db`** on every parallel job (start from 2.1 to 0.1 s), the coordinator's choice.

**Ledger and resumption with option B (interface for the guide).**
- New state of an exit, **`chiusa_da_verificare`**: there is `ESITO <uscita> … NON_PERDE <impronta> …`
  written as soon as `esito.txt` is complete, but not yet `VERIFICA <impronta> VALIDO`. The
  `risolta_*` exits remain only those with `VALIDO` (today `Stato.prova()` already requires the `VALIDO`: the rule
  does not change, only the order in time changes). The check of the header (type, goal,
  root) is done at once, before writing the `ESITO`.
- A queue of background verifications per node (one process at a time, one core, `--memoria 4096`,
  1.4–4.4 GB): at each `VALIDO` the `VERIFICA` line and the certificate in the pool; at a `NON_VALIDO` the line
  `VERIFICA … NON_VALIDO`, the exit **returns open** (relaunchable), the certificate stays in a
  diagnosis folder, and a line in the summary reports it.
- **Resumption:** every exit with `ESITO NON_PERDE` without `VERIFICA` is re-verified at start (the
  certificate is on the disk, bound by its digest); if the file is missing, the exit returns open.
- **Who waits for the `VALIDO`:** the composition, the fallback decisions (a fan succeeds only with
  all exits `VALIDO`), the export towards the final check. Who does not wait: the launch
  of the next exit on the node.
- The `chiusa_da_verificare` exits are not relaunched (the result is on the disk), except on `NON_VALIDO`.

**Packing (updated).** Today from 14 to 28 cores the gain is small (SAB_21_22_117, medians
of 3 runs: 263 s at 7 cores, 149 s at 14, 163 s at 28; the team's speed grows by 9–16% from 14
to 28) until access to the shared table is redesigned: **14 cores per job** is the efficient
choice; 7 for the exits that close in a few minutes. Memory per job = ~20 GB of database
pages **once per node** + own part (table + archive + merge transient).

| size | cores | table | own peak (without DB) | per whole node (56 physical cores, 503 GB) | per PBS job (28 cores, ≤ 200 GB) |
|---|---:|---:|---:|---|---|
| slow exit | 14 | 48 GiB | 82–85 GB (+29 GB of transient for ~40 s) | **4 jobs** (4 × 14 cores; 20 + 4 × 85 + 29 = 389 GB) | **1 slow + 1 medium**, or 1 slow + single jobs and verifications on the other 14 cores |
| medium exit | 14 | 24 GiB | 56–58 GB (+ transient) | 4 jobs | **2 jobs** (20 + 2 × 58 + 29 = 165 GB) |
| fast exit | 7 | 8–16 GiB | ≲ 30–40 GB | 8 jobs | **4 jobs** (20 + 4 × 35 + 29 = 189 GB) |

Rules: (1) Σ own parts + 20 GB + one merge transient at a time ≤ memory of the job (the
merges of two slow jobs in the same PBS job must be staggered or avoided: 2 slow of 48 GiB in 190
GB do **not** fit with the transient); (2) one core remains for the queue of background verifications
(~1% of the core-seconds of an exit, 1.4–4.4 GB); (3) threads of a job on distinct physical cores
(`pilot.measure` already does it). With the limit of 4 PBS jobs per user and 2 per node, the campaign holds
**2 nodes**: up to 8 slow exits together at 14 cores, or 16 fast at 7.

**Exits referred to the new numbers (note §10–§11; one run where not stated).**

| exit | today's manager (28 cores) | parallel job | ratio (assigned core-s) |
|---|---:|---|---:|
| SAB_21_22_117 | 1 267 s | 149 s at 14 cores / 163 s at 28 (medians of 3) | **17×** at 14 cores, 7.8× at 28 |
| SAB_21_22_061 | 4 686 s | 434–446 s at 28 cores | **10.6×** |
| AW_23_24_35 | 5 715 s | 626 s at 28 cores (one run) | **9.1×** |
| SAB_19_20_105 | **open at 200 min** (≥ 12 000 s) | **closed in 251 s** at 28 cores (one run) | **≥ 48×** |

### 20.6 Updated computation estimate (replaces 20.4)

Assigned core-hours; 4 jobs of 28 cores = 2 688 core-hours per day; phase 1 as in 20.4.

- **White, today's manager:** as 17.5 and 20.4: ≈ 2 900 core-hours (1 100–6 900).
- **Black at minimum cost, today's manager:** from the pilot (`docs/USCITE_DAL_LIBRO.md` §11.3, branch
  `libro/uscite`), **not** from White's cost per exit: **≥ 20 000 core-hours** for the hard exits
  (range 3 600–53 000), a **lower bound**, because the ones open at 200 minutes are counted with the
  CPU already spent; the two most expensive targets weigh 64% (88% in the current skeleton). These are core-hours
  of CPU received (as in the pilot), not assigned: for the long exits the difference is ~15%.
- **With the parallel job (declared assumption):** the second stage costs as much as the manager divided by
  the ratio measured in assigned core-seconds; **4 exits, 1–3 runs each**: central **÷ 10**,
  range **÷ 6 … ÷ 17** (excluding the ≥ 48× of SAB_19_20_105, which is a single run on an exit that the
  manager did not close).

| | White, manager | White, parallel (assumption) | Black minimum cost, manager | Black minimum cost, parallel (assumption) |
|---|---:|---:|---:|---:|
| phase 1 | 50 (40–85) | 50 (40–85) | 135 (100–180) | 135 (100–180) |
| second stage and fallbacks | 2 850 (1 050–6 800) | 285 (60–1 130) | **≥ 20 000** (3 600–53 000) | **≥ 2 000** (210–8 800) |
| **total (core-hours)** | **≈ 2 900** (1 100–6 900) | **≈ 335** (100–1 215) | **≥ 20 100** (3 700–53 200) | **≥ 2 150** (310–9 000) |
| **days of computation, 4 × 28 cores** | **≈ 1.1** (0.4–2.6) | **≈ 0.12** (0.04–0.45) | **≥ 7.5** (1.4–20) | **≥ 0.8** (0.12–3.3) |
| final check (one node) | 2.5–4 h | 2.5–4 h | 4.5–7 h | 4.5–7 h |

- **The tail could disappear.** In Black's pilot the exits open at 200 minutes weighed **64–88%**
  of the total. SAB_19_20_105 was one of these and the parallel job closed it in 251 s. If the
  other two open ones too (SAB_21_22_178, GNB_19_20_134; being measured) close like that, Black's bill falls
  towards the closed part alone divided by the ratio: ≈ 8 400 / 10 ≈ **850 core-hours**, i.e.
  **≈ 0.3 days** of computation; the «≥» of the column would become a value, not a lower bound.
- Low solidity: 4 exits, few runs (the outcome of the parallel worker is not repeatable from run to
  run), no fallback measured with this stage. In calendar terms the PBS queue,
  the verification and the final check (2.5–7 hours on one node) now count more than the computation.

## 21. The second stage with the parallel job, implemented (18 November)

Go-ahead from the coordinator to implement the design of §20 in the tools; the campaign remains **not
authorized**. Branch `opus/indagine-par` (`e8c049d`: Astra's code plus measured corrections) merged without
conflicts: the job on the cluster builds `dama_solver_par` from the same sources.

### 21.1 What the guide does (`campagna/libcampagna/parallelo.py`)

- **CONFIG** (off by default: `stadio2 gestore`): `stadio2 parallelo`; `opzioni2p` (worker options
  like the pilot `tools/par`: lab options, `--mib-archivio 40960`,
  high `--max-espansioni`, `--resoconto leggero`, `--chiusura-finale no`); per attempt, separated by
  commas: `core2p` (14,14), `tabella2p` in MiB (24576,49152), `secondi2p` (1200,2400), declared `picco2p_gb`
  (80,110, database pages included); `memoria2p_gb` of the job (190); `db_pagine_gb` (20);
  `verifica_memoria_mib` (4096). `esegui --risolutore-par`, `--core-totali` (from `NCPUS`), `--indice-db`.
- **An exit beyond the first stage** → `dama_solver_par risolvi --threads N --mib-tabella T
  --max-secondi S --indice-db F …`, folder `parallelo/<impronta>-t<k>`; second attempt with the
  large size if the first does not close.
- **End at `esito.txt`**: the job is finished when `u/esito.txt` is complete (the last `impronta` line is
  the SHA-256 of the lines before); the next job starts at once, the exiting process is collected
  later.
- **Admission:** Σ (peak − database pages) + database pages once ≤ `memoria2p_gb`, and
  Σ cores ≤ cores of the job − 1 (the verification core). A lone job always starts.
- **Background verification (option B):** immediate check of the header (type, goal, root),
  then `ESITO <uscita> P NON_PERDE <impronta>` = state **`da_verificare`**; a queue of verifications, one
  process at a time, unmodified verifier with `--memoria 4096`; `VERIFICA … VALIDO` puts the
  certificate in the pool and makes the exit `risolta_parallelo`; `NON_VALIDO` **reopens** the exit (next
  attempt), moves the folder to `diagnosi/`, writes `rifiutati.txt` and a `RIFIUTATI` line in the
  summary. Composition, fallback and export use only exits with `VALIDO` (as before:
  `Stato.prova` requires it).
- **Ledger:** `PARALLELO <uscita> <tentativo> <core> <secondi> <impronta del pacchetto> <motivo>`; the
  package is the SHA-256 of the list of the folder's files with their digests (`pacchetto.txt`).
  `ESITO` accepts phase `P`.
- **Resumption:** a folder with a complete `esito.txt` and without `ESITO P` is collected (a finished job is never
  redone: the outcome is not repeatable, the ledger keeps the first); a folder without a complete
  `esito.txt` (killed job) is deleted and the job restarts from the beginning; every `ESITO P NON_PERDE` without
  `VERIFICA` is verified again (certificate bound by the digest; if missing: `NON_VALIDO
  certificato_perso`).
- **To the manager:** exits not closed after the last attempt, `archivio_pieno` (after one attempt),
  `PERDE_INDIZIO` of the parallel job (a hint to be confirmed, not a lost exit).
- **Threshold fallback:** the threshold is the time cap of the job (`--max-secondi` = threshold × 60), size
  of attempt k (beyond the last, the last is repeated); an `IGNOTO` writes `CORSA2 … APERTA` (a
  `PERDE_INDIZIO`: `FERMA`) and the planner acts as with the manager. **Without a saved state the
  doubling starts again from the beginning.** Where resumption would be grafted: in `Stadio.argv_par` (an option to
  reread the archive of the previous attempt, if the worker will have it) and in `Stadio.cartella(u, k-1)`,
  which keeps that archive.

### 21.2 Local tests

`campagna/tests/test_parallelo.py` with a **fake** parallel worker (`lavoratore_par_finto.py`:
same command line and same files; to close it uses the real serial worker and writes `esito.txt`
last; it stays alive a few seconds afterwards), real verifier and manager:
- two exits closed by the parallel job, the second job starts **before** the first process exits;
  single certificate `VALIDO` alone with its closure; no job redone on restart;
- broken certificate → `NON_VALIDO` ("not valid"), exit reopened, file in `diagnosi/`, `rifiutati.txt`, the second
  attempt closes;
- two `IGNOTO` attempts → manager; `archivio_pieno` and `PERDE_INDIZIO` → manager after one attempt; the
  real manager closes, composition `VALIDO`;
- guide killed during the background verification → on restart the verification is redone, the worker is not;
- guide killed during a job → folder deleted, job redone from the beginning, a single `ESITO P`;
- admission by memory: two jobs together with 45 GB, one at a time with 35 GB;
- threshold as time cap (`--max-secondi`), `CORSA2 APERTA`.
**Quick suite: 50 green** (10 original, 20 of Sol, 13 of the fallback, 7 of the parallel job).

### 21.3 Test on the cluster (launched)

**37174.\<login-node>**, label `campagna2`, cpu03, 28 cores, 240 minutes, 200 GB
(`campagna/cluster/composizione_parallela.sh`): fan C028 (70 exits; 63 from the single job, 7
beyond 10⁸) with `stadio2 parallelo` and the real parallel worker (size 14 cores / 24 GiB, then 14 / 48
GiB), binary leaves, background verification, then `componi` and the final check redone by hand with
the explicit request. Retrieval: `scripts/cluster/sol_ritira.sh campagna2 37174`; result in
`composizione.json` (verdict, closures of the parallel job, `PARALLELO` lines, rejected).

### 21.4 Launch plan for White (to be presented to the user; **not run**)

**Form.** A single node (with the complete database and free: cpu03 or cpu04), one PBS job at a time of
28 cores and 200 GB, label `campagna2`, with `scripts/cluster/sol_campagna.sh` (persistent folder
`$ARCHIVIO=/scratch_local/<user>/dama/campagna/campagna2`). Everything on the same disk: pool, states,
folders of the parallel jobs, image of the database index, final certificate; no copy between
nodes. Inside the job: phase 1 with 24 single jobs; then the second stage, **one parallel job of
14 cores at a time plus the queue of verifications** (with 28 cores and one core reserved two jobs of 14 do not
fit: to have two together `--core2p 13,13` is used); the manager for what remains; the
planner of the threshold rule with the copy of the book on the node.

**Expected computation** (§20.6): ≈ 335 core-hours (100–1 215): with ~20 cores used on average **≈ 17 hours** (5–60);
more than one 30-hour job only in the worst case: the same command is relaunched and it resumes.

**Disk:** binary pool 80–120 GB (§19.4), folders of the parallel jobs with the certificates (linked
to the pool, no duplicates), parked manager states only for the exits that reach it (§19.1),
index image; the `campagna2` folder today has the test limit of 45 GB in the measurement
drivers: for the campaign permission to exceed it is needed (estimate ≤ 0.3 TB out of 8.7 TB of the node's disk).

**Commands.** On the laptop (WSL, from the root of the copy), once:

```
nice -n 19 python3 -I -B campagna/campagna.py crea _libro_carico/campagna/W --scheletro _libro/scheletro_W.txt \
  --opzioni1 "$(python3 -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.FASE1)') --formato binario" \
  --stadio2 parallelo --core2p 13,13 --tabella2p 24576,49152 --picco2p-gb 80,110 --memoria2p-gb 190 \
  --ripiego soglia --soglia0 30 --giri 0 --minuti-fermo2 30
```

(`_libro/scheletro_W.txt` = the minimum-cost skeleton, digest `799ed7e3…05a0`; `_libro_carico/libro`
= the copy of the book for the planner on the node, already prepared.) Then from Git Bash, having checked
`grep -c $'\r' campagna/cluster/campagna_bianco.sh` = 0:

```
SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_campagna.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
scripts/cluster/sol_ritira.sh campagna2 <id>                        # anche a lavoro in corso
```

`campagna_bianco.sh` runs rounds «esegui --fase 12 → soglia» until the ledger no longer changes, then
`componi` in the folder with the closure only and the explicit final check from the initial position
(`--memoria 4096`, time and memory in `controllo_finale.time`). The state is `$ARCHIVIO/W`; the summary and
the ledger are mirrored in `OUT` at every event.

**Stopping and resuming.** The job can be stopped at any moment (`qdel`, time limit, node
lost): nothing accepted is lost (ledger with `fsync` at every line). It is resumed by relaunching the
**same command on the same node**: the single jobs in flight are redone, the finished parallel jobs are
collected, the killed ones are redone from the beginning, the missing verifications are redone, the parked manager
states resume. If the node is no longer available, the pool and the state are on its disk: the
transport between nodes is needed (§9, it does not exist) or one starts again elsewhere.

**Decisions still up to the user before the start:** the node and the disk permission beyond the 45 GB of the test;
the outcome of test 37174; `core2p` 13 or 14 (one parallel job or two together); the initial threshold
(30 minutes today, measured with the manager: with the parallel job the measured closures are under 13
minutes, a threshold of 15–20 might be enough).

### 21.5 Defect of the launch at `esito.txt`, corrected (hard cap and guard)

**It was there.** In `parallelo.py` a job with a complete `esito.txt` left admission at once, even if
its process was still alive (and with its memory): the next launch could add up. The new
test with **6 exits and 2 lanes** (fake worker that stays alive 2 s after `esito.txt`) on the previous
code finds **6 processes alive together** on 2 lanes; the test with two exits could not see it.

**Corrected** (`campagna/libcampagna/parallelo.py`):
- a process that has written `esito.txt` but has not exited remains **counted** (cores and declared memory)
  until it exits; the next one starts only if there is margin, otherwise it waits for the exit;
- collection at `esito.txt` happens **only for a `NON_PERDE`** (certificate and self-verification are written before
  `esito.txt`, which is the last file, written atomically with a temporary name and `rename`); an `IGNOTO`
  or `PERDE_INDIZIO` is collected only once the process has exited: the worker writes the light report files
  also at the stopping point of a session that can resume (`output.cpp`, `LightFiles`),
  so an `IGNOTO` is not a certain signal of the end while the process lives. The folders are always
  new (deleted before the launch) and the worker refuses a folder already used;
- **guard** at every round: if the live processes exceed the cap of cores or memory, if the guide's children
  running the worker are more than the possible lanes, or if the node's load exceeds
  `carico_massimo` (4) times the job's cores, the guide stops the jobs, writes `GUARDIA: …` in
  `lanci.log` and exits with an error.

**Tests:** `test_tetto_duro_con_piu_uscite_che_corsie` (life intervals taken from the fake worker's
log: never more than 2 alive, and 2 used), `test_guardia_ferma_la_guida`, and the one-lane test
now checks that the second job starts **after** the exit of the first. **Quick suite: 52 green.**

**37174 (before the correction).** 7 exits to the parallel job, one lane (2 × 14 cores > 27): from the samples
of the process tree every 15 s, at most **5 processes** in all (time, guide, one worker, the
verifier, at most one exiting worker) and **maximum load 13.9** on the 28 cores; peak PSS 52.8 GB.
At most two workers alive together for a few seconds, no damage: the jobs were short (41–325 s) and
only one per lane. The result stands: **single certificate `VALIDO`** from the unmodified verifier,
70 exits (63 from the single job, **7 from the parallel job**, none to the manager), 71 files, 1.29 GB,
final check 143 s and 7.8 GB of RSS.

### 21.6 Socket affinity, automatic stop, updated launch plan (replaces 21.4)

**Affinity** (`campagna/libcampagna/affinita.py`; colleague's measurement: a team across two sockets loses
~33%, SAB_21_22_117 222 s on one socket against 277 s at 14+14). The PBS job sees all 112 CPUs of the
node, so the guide keeps itself within its cores:
- `esegui --core-lavoro N` (N = `$NCPUS`, 28): the guide reads the topology
  (`/sys/devices/system/cpu/cpu*/topology`), takes **N physical cores** (the first thread of each core, never
  the twin), **half per socket**, and binds itself to that set with `sched_setaffinity`: all the children
  inherit it (single jobs of the first stage, manager, verifications). `--salta-core K` makes a
  second job on the same node start from the following cores (disjoint sets among the campaign's jobs;
  the jobs of other users are not coordinated: this is why an empty node is chosen).
- **Fixed lanes, one per socket**: with `core2p 13,13` two lanes of 13 cores, one on socket 0 and one
  on socket 1; the 2 remaining cores (one per socket) are the reserve for the background verifications. Each
  parallel job starts with the affinity of its lane (set in the child before `exec`,
  inherited by all threads; memory follows at first touch on the same NUMA node). One job only
  per lane: admission requires a free lane, besides cores and memory.
- The guide rereads `Cpus_allowed_list` of the process just launched and writes it in `affinita.txt` of the
  folder and in the line `parallelo avvio … corsia K cpu … pid P t T` of `lanci.log`; the line
  `parallelo uscito pid P t T` marks the exit of the process. `campagna/strumenti/vivi_insieme.py
  lanci.log` gives, from the start and exit times, the **maximum of parallel jobs alive together**.
- Tests: lanes and sets on a topology of 2 sockets × 28 cores × 2 threads (no twin, 14 + 14,
  lane 0 on socket 0 and lane 1 on socket 1); on the laptop, affinity read from the processes (each
  job on 2 cores of its lane, inside the guide's set).

**Automatic stop** (CONFIG `arresto_automatico 1`, to be used in the campaign; 0 by default
keeps the behaviour of the previous tests). The guide stops by itself, writes `ARRESTO.txt` with the
reason and an `ARRESTO` line in `lanci.log`, leaves state, ledger and folders as they are, and exits with
code **5**; `campagna_bianco.sh` then does nothing else (no planning or composition) and exits.
Conditions:
1. **certificate rejected** by the verifier (`VERIFICA … NON_VALIDO`, of any stage);
2. **PERDE or PERDE_INDIZIO** of any stage (to be looked at by a person before going on);
3. **guard** of the second stage (live processes beyond the cap of cores or memory, worker children
   beyond the lanes, node load beyond `carico_massimo` × the job's cores);
4. **disk out of plan**: certificates and parked states beyond `disco_max_gb`, or free space of the
   state's disk under `disco_libero_min_gb`;
5. **memory out of plan**: a parallel job with measured peak (`memoria_picco_rss`) beyond
   `picco_tolleranza` (1.25) × the declared peak, or available memory of the node under
   `memoria_libera_min_gb`.
The verification already in progress at the moment of the stop completes (its verdict is a fact); those in
the queue are redone on resumption. One resumes, after having looked at the reason, **by deleting `ARRESTO.txt`**
and relaunching the same command. Test `test_arresto_automatico` (broken certificate, PERDE_INDIZIO of the
parallel job, peak beyond the plan: code 5, `ARRESTO.txt`, no job relaunched, state
readable). Quick suite: **55 green**.

**White's launch plan (updated; not run: the launch is the coordinator's).**
- **Node:** one with the complete database and **empty** at the moment of the launch (`pbsnodes -aSj`: jobs
  column at 0); today cpu04 was at 01:10 (then occupied by a job of another agent). A single
  campaign job on the node, label `campagna2`, `sol_campagna.sh` (persistent folder
  `/scratch_local/<user>/dama/campagna/campagna2`).
- **Disk cap:** `--disco-max-gb 400` (binary pool 80–120 GB plus manager states ≤ ~0.3 TB),
  `--disco-libero-min-gb 200`; memory: `--memoria-libera-min-gb 15`, declared peaks 80 GB (24 GiB of
  table) and 110 GB (48 GiB).
- **Initial state** on the laptop (WSL, from the root of the copy):

```
O1="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.FASE1)') --formato binario"
O2="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.OPZIONI2P)') --formato binario"
nice -n 19 python3 -I -B campagna/campagna.py crea _libro_carico/campagna/W --scheletro _libro/scheletro_W.txt \
  --opzioni1 "$O1" --stadio2 parallelo --opzioni2p "$O2" --core2p 13,13 --tabella2p 24576,49152 \
  --secondi2p 1200,2400 --picco2p-gb 80,110 --memoria2p-gb 190 \
  --ripiego soglia --soglia0 30 --giri 0 --minuti-fermo2 30 \
  --arresto-automatico 1 --disco-max-gb 400 --disco-libero-min-gb 200 --memoria-libera-min-gb 15
```

- **Launch** (Git Bash, after `grep -c $'\r' campagna/cluster/campagna_bianco.sh` = 0 and `qstat`):

```
SOL_FULLDB=1 SOL_HOST=<nodo vuoto> scripts/cluster/sol_campagna.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
scripts/cluster/sol_ritira.sh campagna2 <id>        # anche a lavoro in corso: riassunto, registro, lanci.log, ARRESTO.txt
```

- **Inside the job** (`campagna_bianco.sh`): guide bound to the 28 physical cores (14 + 14); phase 1 with 24
  single jobs; second stage with two parallel lanes of 13 cores, one per socket, and the background
  verifications on the 2 reserve cores; manager for what remains; planner of the threshold rule
  on the node; rounds until the ledger does not change; then `componi` and the explicit final check from the
  initial position. An automatic stop closes the job with code 5.
- **Stopping and resuming:** `qdel`, time limit or automatic stop; the same command is relaunched
  on the **same node** (after an automatic stop: first look at the reason and delete
  `$ARCHIVIO/W/ARRESTO.txt`). Nothing accepted is lost; the finished parallel jobs are not redone.

### 21.7 Retest of the path on the cluster after the cap and the lanes (37190)

**37190.\<login-node>**, label `campagna2`, cpu04 (a job of another agent already on the node), 28 cores,
200 GB; reached the end (`FINITO`). Fan C028, `stadio2 parallelo`, `core2p 13,13`, guard and
automatic stop active, guide bound to its own 28 cores.
- **Affinity read from the processes:** guide `0-27` (28 physical cores, 14 per socket: on this node the sockets
  are numbered alternately, even = socket 0, odd = socket 1); lane 0
  `0,2,4,6,8,10,12,16,18,20,22,24,26` (socket 0), lane 1 `1,3,5,…,27` minus 15 (socket 1), reserve for the
  verifications `14,15`. Each parallel job has the `Cpus_allowed_list` of its lane.
- **Parallel jobs alive together, from the start and exit times in `lanci.log`: at most 2** (7 jobs:
  5 on lane 0, 2 on lane 1; lifetimes 46–166 s; all exits recorded). No `GUARDIA`,
  no `ARRESTO`.
- **Maximum load** of the node (samples every 15 s): 22.1 in the first stage, 23.0 in the second; maximum PSS
  87.6 GB (first stage) and 63.1 GB (second).
- **Single certificate `VALIDO`** from the unmodified verifier: 70 exits (63 from the single job, 7 from the
  parallel job, none to the manager), 71 files (70 binary), 1.12 GB; **final check 125.8 s, 5.7 GB
  of RSS**; no certificate rejected.

## 22. Launch of White: checklist (19 November; the launch is done by the coordinator)

Branch `sol/campagna` aligned with `main` (`1c67ebc`, full test suite 37202 green). Correction with respect to
§21.4 and §21.6: `sol_campagna.sh` allows at most 120 minutes and waits for the end of the job, so the
campaign is launched with **`sol_lungo.sh`** (up to 1 800 minutes, does not wait); the persistent folder
`ARCHIVIO=/scratch_local/<user>/dama/campagna/campagna2` is defined by `campagna_bianco.sh` itself
(the only path allowed), the wrapper does not delete it.

### 22.1 Initial state (ready)

`_libro_carico/campagna/W` (ignored by git), created with the command of §21.6 (on a Linux disk and then
copied: on `/mnt/c` the final `rename` of `crea` fails with an open file, on the node it does not):
- minimum-cost skeleton of White `799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0`
  (= digest of the file, §2): **540 nodes of X, 530 of the opponent, 2 097 exits**, structural check
  without problems, root = initial position;
- ledger: one line `SCHELETRO … 1`; state: **2 097 `non_provata`** ("not proved");
- CONFIG (sha256 `7fcb9f3b…56cd`, after the wide sample 37184): `stadio2 parallelo`; attempts
  `core2p 13,13,13`, `tabella2p 24576,49152,49152` (MiB), **`archivio2p 24576,40960,40960`**,
  `secondi2p 900,1800,1800` (used only with `ripiego vieta`), **`picco2p_gb 105,185,185`** (worst
  case, §22.2), `memoria2p_gb 195`; `opzioni1` and `opzioni2p` with `--formato binario` (the archive is no
  longer in `opzioni2p`: it is per attempt); `ripiego soglia`, **`soglia0 15`**, `giri 0`, `soglia_max 0`,
  `minuti_fermo2 30`; `arresto_automatico 1`, `disco_max_gb 400`, `disco_libero_min_gb 200`,
  `memoria_libera_min_gb 15`, `verifica_memoria_mib 4096`;
- inputs (sha256): `scheletro_W.txt 799ed7e3…05a0`, `grafo_compatto.npz eb902ce8…43bc`,
  `fuori.npz 4dbb3968…debb`, `r36863_singoli_a.json e1b9c046…c86a`, `r36874_singoli_b.json
  7866fbdf…f963`, `uscite.tsv 90d9c5bb…8d37` (copy in `_libro_carico/libro`, for the planner on the node).

**Dry run** (`campagna/strumenti/prova_a_secco.py _libro_carico/campagna/W`, on a copy, no
solver): the state loads and the ledger is reread; first stage = 2 097 single jobs (10⁸
expansions, 4 096 MiB, 1 800 s, binary), with the exact command line; second stage, per attempt:
1 = `--threads 13 --mib-tabella 24576 --mib-archivio 24576 --max-secondi 900`, 2 = `49152 / 40960 / 1800`,
3 = `49152 / 40960 / 3600` (with the threshold, the cap doubles at every round); lanes on a 2 × 28 × 2 node with
alternating sockets: guide on 28 physical cores, lane 0 = 13 even cores (socket 0), lane 1 = 13 odd cores
(socket 1), reserve for the verifications 2 cores; admission in the worst case: **two first attempts together
190 GB (≤ 195), everything else one at a time** (270 and 350 GB). The original state was not touched.

### 22.2 Parameters from the wide sample (37184, `CAMPIONE_PARALLELO.md` §5 of branch `opus/campione-par`)

46 hard exits out of 50 closed, all `VALIDO` ("valid"), no PERDE ("loses") nor rejection (6 of White only). Round 1 (14 cores,
table and archive 24 GiB): 41/50, closures up to 685 s (median 90, 90th percentile 427); the 9 not closed
**because of a full archive** at 570–831 s, never because of time. Round 2 (28 cores, 48 + 48 GiB): 5/9 in 339–1 120 s;
4 stopped because of a full archive at 4.8–5.9 G expansions; **peak 206 GB (192 GiB = table + 3 × archive)**
when the archive fills up.

- **Archive per attempt** (`archivio2p`, new) and **declared peak = worst case** ≈ table +
  3 × archive (database pages included): attempt 1 = 24 + 3 × 24 = 96 GiB ≈ **103 → 105 GB**:
  two together = 20 + 2 × 85 = **190 GB** ≤ 195 (200 GB job); attempts 2 and 3 = 48 + 3 × 40 = 168 GiB
  ≈ **180 → 185 GB**: alone (with 48 GiB of archive they would be 206 GB, beyond the job). The archive of the
  second attempt therefore goes down from 48 to 40 GiB: it fills up at ~4 G expansions instead of ~5 G. With the
  peak declared in the worst case, the stop for «memory out of plan» (beyond 1.25 × the declared one)
  fires only for a true anomaly.
- **`archivio_pieno` is not an anomaly:** it is «not closed», next attempt (with `ripiego vieta` also
  after the first attempt; before, it sent straight to the manager: corrected, test `test_al_gestore`), and it
  never fires the automatic stop (which looks only at rejections, PERDE, guard, disk and memory).
- **Thresholds:** `soglia0 15` (all the closures of round 1 within 11.4 minutes); with the doubling the second
  attempt has 30 minutes, the third 60. With the typical failure (archive full at 10–20 minutes) the extra time
  is of no use: what counts is starting again from scratch, and that is what every round does.
- **Third attempt from scratch:** with `ripiego soglia` (White) every round is already a new attempt from scratch
  (size 2 and then the same), with no limit on the number with `giri 0`; the three configured attempts hold
  also with `ripiego vieta` (three, then the manager), with no extra code.
- **With `ripiego soglia` the manager does not come in:** the exits that do not close make the move of the
  X parent change (the other moves at the same threshold) and then double. **What stops an exit that never
  closes with `giri 0`:** only the limit of the PBS job (an attempt with a cap beyond ~29 hours does not fit in
  a 1 800-minute job) and whoever coordinates; `soglia_max` (added, 0 = off as the decision
  «doubling without limit» wants) stops it at a chosen threshold, for example `--soglia-max 240` = 15/30/60/120/240,
  five attempts. To change it, the (empty) state is rebuilt with the same command.

### 22.3 Checks before the launch (executable, from Git Bash in the root of the copy)

```
git log --oneline -1                                                     # il commit da lanciare
grep -c $'\r' campagna/cluster/campagna_bianco.sh scripts/cluster/sol_lungo.sh     # 0 e 0
ls scripts/cluster/sol_lungo.sh scripts/cluster/sol_ritira.sh            # presenti
sha256sum _libro_carico/campagna/W/CONFIG.json _libro_carico/campagna/W/scheletri/*.txt   # come in 22.1
python3 campagna/strumenti/prova_a_secco.py _libro_carico/campagna/W     # (WSL) 2 097 non_provata
N=cpu04                                                                  # il nodo scelto
ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"              # < 4 in esecuzione, nessun sol-campagna2
ssh -o BatchMode=yes <cluster> "bash -lc 'pbsnodes -aSj'" | grep "^$N "      # colonna dei lavori a 0: nodo vuoto
ssh -o BatchMode=yes <cluster> "test -f /scratch_$N/<user>/dama/db_2_10/.completo && echo db-ok"
ssh -o BatchMode=yes <cluster> "df -h /scratch_$N | tail -1"                # almeno 1 TB libero (tetto 400 GB + 200 di margine)
ssh -o BatchMode=yes <cluster> "ls /scratch_$N/<user>/dama/campagna/campagna2/W 2>&1 | head -1"   # «No such file»: stato assente
```

(In the node's `campagna2` folder there may be the closures of the tests, `C028-par-*`, 1–1.3 GB
each: they do no harm; `W` instead must be absent, otherwise the job resumes that state.)

### 22.4 Launch command (node as a parameter)

```
N=cpu04
SOL_FULLDB=1 SOL_HOST=$N scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
```

Note the id. A job lasts at most 30 hours; to continue, **the same command is relaunched on the same
node** (it resumes from `$ARCHIVIO/W`).

### 22.5 How to follow the campaign

```
scripts/cluster/sol_ritira.sh campagna2 <id>          # anche a lavoro in corso
D=_cluster/campagna2/<id>
cat $D/riassunto.txt          # uscite per stato (non_provata, da_gestore, da_verificare, risolta_*), espansioni, pozzo
cat $D/stato.txt              # ogni 5 min: riassunto più i registri dei nodi del ripiego (giro, mossa, soglia)
cat $D/vivi_insieme.txt       # lavori paralleli, corsia e Cpus_allowed_list di ciascuno, massimo vivi insieme (deve essere <= 2)
cat $D/nodo.txt               # carico, spazio del disco, dimensione dello stato
cat $D/ARRESTO.txt            # se c'è: la guida si è fermata da sola, con il motivo
cat $D/rifiutati.txt          # certificati rifiutati (con l'arresto automatico, il primo ferma tutto)
tail -50 $D/job.log           # giri e righe del registro
grep -c "ESITO .* P NON_PERDE" $D/registro.log            # chiusure del lavoro parallelo
```

**When to stop it** (besides the automatic stops of §21.6, which stop it by themselves): `vivi_insieme`
above 2 or load steadily above 28 (the guard should already stop it); the disk space going down
towards 200 GB free; many exits beyond the threshold under the same nodes (fans that fail in
series: look at `stato.txt`); a computation time far beyond the estimate of §20.6 (≈ 17 hours, range
5–60) without the `non_provata` / `da_gestore` exits going down. To stop it: `qdel <id>` (state
intact; it is resumed by relaunching the same command).

## 23. Campaign of White 37211: the second stage used a single lane (corrected)

**Fact.** Job 37211 (cpu03, from commit `0484571`): first stage 1 600 closed out of 2 097; in the second
stage the parallel jobs all started on lane 0, one at a time, each after the exit of the
previous one (`vivi_insieme`: 1; load 11 out of 28). At 07:48: 12 jobs, 11 closed, 486 exits waiting.

**Cause.** With `ripiego soglia` (the configuration of White) the second stage goes through
`Campagna.fase2_soglia`, which called `Stadio.una_soglia` **one exit at a time**: it launches a job and
waits for its outcome and the exit of the process before taking the next exit. The admission
(`ammissibile`, `corsia_libera`, `tetto_core`, `memoria_in_uso`) was right but was never asked for
a second job. The cluster tests with two lanes (37174, 37190) used `ripiego vieta`
(`composizione_ventaglio.py` does not set the threshold), which goes through `Stadio.esegui`, concurrent: that is
why the lanes worked there. `core_totali`, `--core-lavoro`, the third size and the memory have nothing to do with it
(two first attempts: 26 cores out of 27, 190 GB out of 195).

**Correction** (`campagna/libcampagna/parallelo.py` `Stadio.esegui_soglia`, `esegui.py`
`lavoro_soglia`): with the threshold rule the parallel jobs start **together as far as the admission
allows** (free lane, cores, memory in the worst case, live processes counted until their exit), with
a single extra rule: **two exits of the same unit** (the active fan that contains them, otherwise
their X parent) **do not run together**, because the unit stops at the first exit beyond the threshold,
as in the sequential rule. Every outcome writes `CORSA2` as before; after every outcome the list of the
due exits is recomputed from the ledger. Ledger format, CONFIG and rule unchanged.

**Test.** `test_soglia_due_corsie_insieme`: 6 exits under 6 different X parents, threshold rule, 2 lanes,
fake worker that stays alive 2 s after `esito.txt`: from the start and exit times **at most 2 alive
together** (on the code of `0484571` the same test gives 1, like the campaign); the test of the hard
cap with 6 exits and 2 lanes (never more than 2) and all the others stay green: **quick suite 56 green**.

**Resumption of the running campaign** (done by the coordinator):
1. `qdel 37211`. The guide and its children die (the ledger is written with `fsync` line by line).
2. Relaunch **the same command, on the same node cpu03**, from the commit with the correction:
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`.
   `campagna_bianco.sh` finds `$ARCHIVIO/W` and resumes it (it does not copy it again).
3. **CONFIG: stays as it is.** The correction is only in the code of the guide.
4. **What is lost:** the parallel job in flight (at most its threshold: 15 minutes of 13 cores in the
   first round), which restarts from scratch; a job with a complete `esito.txt` but not yet recorded is
   collected, not redone; an exit closed but not yet verified is verified again. In the first stage there is
   nothing in flight any more.
5. **Risk for what is accepted: none.** The 1 600 certificates of the first stage and the closures of the
   parallel stage already verified are in the pool and in the ledger with `VERIFICA VALIDO`: the guide does not relaunch them
   and at start-up it checks that their closures are there (`assicura_prove`; a missing file stops the guide,
   it does not make it restart). The folders of the finished jobs are not touched.
6. After the relaunch: in `vivi_insieme.txt` the maximum must become 2 and the `parallelo avvio` lines
   alternate `corsia 0` and `corsia 1`; load around 26.

## 24. Cluster test of the threshold branch with the real parallel job (37218)

**37218.\<login-node>**, label `provasoglia`, cpu04 (empty), 28 cores, 60 minutes, guide of `1efcda0` (measurement
driver `ff15774`). Fan C028 with the configuration of the campaign: `ripiego soglia`, `stadio2
parallelo`, `core2p 13,13,13`, tables 24/48/48 GiB, archives 24/40/40 GiB, peaks 105/185/185 GB, memory
195 GB, automatic stop, guard, binary leaves; first threshold **2 minutes** to provoke an attempt
beyond the threshold.
- **Alive together at most: 2** (from the start and exit times in `lanci.log`; 7 jobs, lifetimes 41–130 s).
- **Both lanes:** 3 jobs on lane 0 (`0,2,4,6,8,10,12,16,18,20,22,24,26`, socket 0), 4 on
  lane 1 (`1,3,5,7,9,11,13,17,19,21,23,25,27`, socket 1); guide `0-27`, reserve for the verifications `14,15`.
- **No `GUARDIA`, no `ARRESTO`.**
- **All closures `VALIDO`:** 63 from the single job, 7 from the parallel job, no rejection.
- **Single certificate `VALIDO`** from the unmodified verifier: 71 files (70 binary), 1.11 GB; final
  check 122.9 s, 5.8 GB of RSS.
- **Next attempt in the concurrent branch: not tested.** All 7 exits closed at the first
  attempt (38–127 s wall time, under the search threshold of 2 minutes): no `CORSA2`, the
  planner was not needed. The step is covered only by the local tests (`test_soglia_come_tetto_di_tempo`,
  `test_raddoppio_ripresa_ed_esaurimento`).

## 25. A verifier killed by qdel was read as a rejection (corrected)

**Fact.** `qdel 37211` (08:12:5x) killed, together with the guide, the background verification of
certificate `a2fc6ccc…` (exit `W:W14,19,22,23,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,7,8,9,12,13`, 279 MB):
`verifica.log` empty after 9 s. The guide wrote `VERIFICA a2fc6ccc… NON_VALIDO`, reopened the exit,
moved the folder to `diagnosi/` and stopped with `ARRESTO: certificato rifiutato`. The complete
reverification with the unmodified verifier (job 37219, same executable `289fd71a…`) says **VALIDO**
(code 0, 31.2 s, 3.3 GB). It was an interruption, not a rejection.

**Cause.** The code read as `NON_VALIDO` ("not valid") everything that was not «code 0 and first line VALIDO».
Moreover, at the stop, the running verification was collected with the stop indicator switched off for an
instant, so a verifier killed by the same signal was not recognized as expected.

**Correction** (`esegui.verdetto`, used by all the verifications: first stage, closures of the manager, background
verification of the parallel stage, composition, import). `dama_verify cert` exits with 0 and `VALIDO`, with 1 and
`NON_VALIDO <codice> …`, with 2 (usage, unreadable file) or 3 (`E_INTERNO`). **A verdict exists only with
code 0 and first line `VALIDO`, or code 1 and first line `NON_VALIDO` other than `E_INTERNO`.** Everything
else (signal, code 2 or 3, empty or truncated output) is **INTERROTTA** ("interrupted"): no `VERIFICA` line, no
reopening, no stop for rejection; the exit stays «closed, to be verified» and the verification is redone
(at once if the guide is not stopping, otherwise at the resumption). In the same way a **single job**,
a **parallel job** or a **manager killed by a signal** are not an outcome: no `ERRORE` counted in
`max_errori`, no `PERDE_INDIZIO` ("loses, hint"); the folder of the job is deleted and the job is redone. If a process
dies without an outcome while the guide is **not** stopping (for example killed for memory), with
the automatic stop the guide stops with «processo interrotto senza esito» (readable state), without
writing anything false. At the stop the running verification is waited for and, if it was killed, it leaves no
trace.

**Tests** (`campagna/tests/test_parallelo.py`): `test_verdetto_solo_se_il_verificatore_lo_da` (signals, codes
2 and 3, empty output → no verdict); `test_sigterm_al_gruppo_durante_la_verifica` (SIGTERM to the whole
process group, like qdel, while the background verification runs, automatic stop active: no
`NON_VALIDO`, no `ARRESTO`, the exit stays to be verified; at the resumption the verification is redone, the worker
is not, composition `VALIDO`); `test_sigterm_al_gruppo_durante_il_lavoro_parallelo` (no `ESITO P`, no
`ERRORE`, no `ARRESTO`; at the resumption the job is redone from scratch and closes);
`test_riverifica_dopo_un_rifiuto_senza_verdetto` (the state of 37211, below). Before the correction the test
with SIGTERM during the verification gave `ARRESTO`. Quick suite: **60 green**.

**Readmission: command `campagna.py riverifica <stato> --verificatore V --db D`.** For every entry of
`rifiutati.txt` whose `verifica.log` in `diagnosi/` does **not** contain a true rejection (empty, truncated,
internal error), it redoes the **complete verification** of the stored certificate with the unmodified
verifier; if `VALIDO`: it adds a line `VERIFICA <sha> VALIDO …` (the ledger only grows; for every
certificate the last verdict holds), puts the certificate in the pool, the exit becomes proved again (its line
`ESITO … P NON_PERDE <sha>` is already there), annotates `rifiutati.txt` and sets aside `ARRESTO.txt` if it concerned only
readmitted certificates. A true rejection stays as it is. Idempotent. `campagna_bianco.sh` runs it at start-up,
before the rounds.

**Procedure for resuming the campaign of White from the current state** (cpu03, `$ARCHIVIO/W`):
1. No manual change to the state: nothing to delete, nothing to rewrite.
2. Relaunch from the commit with the correction **the same command, on the same node**:
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`
3. At start-up `riverifica` finds the entry of `a2fc6ccc…` (empty log), redoes the complete verification (about 30 s,
   like 37219), writes `VERIFICA a2fc6ccc… VALIDO`, puts the certificate in the pool, sets aside
   `ARRESTO.txt`; the exit is proved again and **is not recomputed**. In the `OUT` of the job: the line
   «riammessi 1, rifiuti veri 0» in `job.log`.
4. `rifiutati.txt` stays (annotated «riammesso»): the guide does not read it to decide whether to start; the leftover
   `LOCK` is a `flock` of the dead process, it does not block. The ARRESTO set aside stays as
   `ARRESTO.txt.risolto.<data>`.
5. CONFIG unchanged. Nothing accepted is lost: the 1 600 certificates of the first stage and the parallel
   closures already `VALIDO` stay; the parallel job that was in flight at the qdel, if there was one, restarts from scratch.
6. To check after the relaunch: `job.log` («riammessi 1»), no new `ARRESTO.txt`, `vivi_insieme.txt`
   at 2 with both lanes.

**Cluster test with a real stop in the middle (37220, `provasoglia`, cpu04, guide of `5a6252e`).** Fan
C028 with the configuration of the campaign (threshold, parallel, 13/13/13, automatic stop, guard),
first threshold 2 minutes; 3 s after the first parallel result the driver sends **SIGTERM to the whole process
group of the guide** (what qdel does), then resumes with the same command:
- at the stop: 1 parallel outcome already recorded (and already `VALIDO`), 2 parallel jobs in flight killed;
  **no `NON_VALIDO`, no `ESITO … ERRORE`, no `ARRESTO`**, nothing left to verify;
- at the resumption the 2 killed jobs are redone from scratch and close; 9 jobs in all, **alive together at
  most 2** (the tool `vivi_insieme.py` was corrected: the jobs without an exit line that died with the previous
  guide are closed at the restart of the next guide; before, it counted them alive forever and gave 4),
  both lanes with the right `Cpus_allowed_list`;
- **all closures `VALIDO`** (63 single, 7 parallel), **single certificate `VALIDO`** from the unmodified
  verifier, final check 130.5 s and 6.0 GB.
- Not hit on the cluster: SIGTERM **during** a background verification (the verification of the first result
  had already finished in 3 s); it is covered by the local test `test_sigterm_al_gruppo_durante_la_verifica`.

## 26. More jobs to empty the queue of the second stage (19 November)

**Minor correction.** In `stato.txt` the line «RIFIUTATI dal verificatore N» also counted the
annotation line written by `riverifica`. Now it counts the certificates of `rifiutati.txt` whose **last** verdict
in the ledger is still `NON_VALIDO` (a readmitted certificate has a `VALIDO` after it; the lines that begin with
`#` are notes). With today's state (one readmitted, no true rejection) the line disappears.

### 26.1 The three ways

Today the campaign (37223, cpu03) uses a 28-core job: two lanes of 13, about 27 closures per hour.
The node has 56 physical cores and 503 GB: the other half is free. Up to 3 jobs can be used for the
campaign (at least one slot stays for the other users).

| | (1) helper on the same node | (2) shards on other nodes | (3) smaller lanes |
|---|---|---|---|
| what | a second PBS job on cpu03, on the other half of the cores (`--salta-core 14`); it takes from the guide the due threshold jobs and runs them in the guide's folders | `frammenta` gives every node a part of the exits; every node has its own ledger; `unisci` brings back lines and certificates | 4 lanes of 6–7 cores instead of 2 of 13 in the same job |
| what to write | protocol of claims and queue (`aiuto.py`), command `aiuta`, collection in the guide, launch script | the transport of certificates between nodes (today it does not exist: the node's disk is not visible from the others; `/work` has 50 GB for everyone) and the threshold planner working on several ledgers | no code; the CONFIG changes |
| who writes the ledger | only the guide (as today); the helper does not touch it | every shard its own; `unisci` verifies again every imported closure (double verification cost) | the guide |
| threshold planner | unchanged: the guide decides, the helper only runs what the guide publishes | split: the rule «one exit per unit» and the change of the move of the X parent must be coordinated between nodes (a fan can lie on two shards) | unchanged |
| without stopping the guide? | no: the guide must be restarted once (the running code does not publish the queue) | no: the same exit would run in two places | no: the CONFIG of a state is not changed halfway |
| expected gain | up to **2×** (4 jobs alive instead of 2), less if the node is limited by memory bandwidth or by the database (not measured) | up to 2–3× but with the cost of transport and of the double verification | little: the long closures stay long, the archive per job is halved (more `archivio_pieno`); estimated **+10–15%** |
| risk for what is accepted | none: the closures all go through the guide and the verifier | new transport and import to be tested | none |

**Choice: (1).** It is the only one that does not touch the planner, does not move files between nodes and leaves the guide the only
writer of the ledger and the only one that verifies.

### 26.2 How the helper works (`campagna/libcampagna/aiuto.py`, `parallelo.py`)

- **Queue.** The guide, started with `esegui --con-aiuto`, writes in `<stato>/aiuto/coda.txt` (atomic
  write) the due threshold jobs that it has not launched: `unità uscita tentativo soglia`.
- **Claims.** Whoever runs a job (guide or helper) first creates `aiuto/unita/<unità>` with `O_EXCL`
  (`chi nodo pid uscita tentativo soglia`). One claim per unit: two exits of the same unit never run
  together, and the same job cannot start twice. The helper, after the claim, checks that the
  entry is still in the queue and that the folder of the job **does not exist**; otherwise it releases and skips (an old
  queue never makes a job be redone).
- **Execution.** The helper launches the parallel worker in the guide's folder
  (`parallelo/<id>-t<k>`, the same name), with its own lanes, its own admission (lane, cores, memory in the
  worst case, alive counted until the exit) and its own launch log `aiuto/lanci-<chi>.log`. When the
  process exits it writes `secondi.txt` and `fine.txt` (exit code). It **never writes** the ledger nor
  `ARRESTO.txt`; with `ARRESTO.txt` present it launches nothing.
- **Collection.** The guide, at every round of its loop, collects the helper's folders with a complete `esito.txt`
  and `fine.txt` (or a `NON_PERDE`, at once): `PARALLELO`, `ESITO P`, `CORSA2` (the threshold is in
  `soglia.txt` of the folder), background verification, as for its own jobs; then it removes the claim.
- **Helper stopped.** SIGTERM (qdel): it terminates its workers, deletes the folders without a result and
  its claims; a `NON_PERDE` already written stays and the guide collects it. SIGKILL: the workers die with
  it (`PR_SET_PDEATHSIG`); the guide sees the claim of a process that no longer exists (`/proc`), deletes the
  folder without a result and removes the claim: the job becomes due again.
- **Guide stopped.** At the stop the guide empties the queue (the helper launches nothing new), terminates its
  own jobs; those of the helper continue and stay in the folders. At the restart the guide does not delete
  the folders with a claim of the helper (`riprendi`) and collects them when they finish. The claims left
  by a previous guide are removed at start-up.
- **End.** At the end of a pass the guide writes `aiuto/fine`; the helper exits if the mark stays for
  `--attesa-fine` seconds (between two passes of the campaign the mark disappears: the next pass removes it).
- Other: a job of the guide killed by a signal now returns to the threshold loop as «interrupted» (the unit
  is freed and the exit is replanned; before, its unit could stay occupied until the end of the
  pass); `soglia.txt` in every folder allows writing the right `CORSA2` also for an outcome
  collected at the resumption.

### 26.3 Tests

`campagna/tests/test_parallelo.py`, fake worker (`lavoratore_par_finto.py`, mode `lento` and parent of the
process in its log), 6 exits under 6 X parents, threshold rule, guide and helper with one
lane each, separate processes:
- `test_aiutante_sullo_stesso_nodo`: all 6 proved by the parallel stage, **one `PARALLELO` per exit, every
  exit started only once**, at most 1 worker alive per job (guide, helper) at every instant,
  the helper ran some of them, all verifications `VALIDO`, single certificate `VALIDO`, no claim
  left, the helper exits by itself at the end mark;
- `test_aiutante_sigterm_e_sigkill`: helper stopped with SIGTERM and then (in a second test) killed with
  SIGKILL in the middle of a job: the guide redoes that exit, nothing lost, same checks; with SIGKILL the
  guide removes the claim of the dead process;
- `test_guida_sigterm_con_aiutante`: SIGTERM to the guide while the helper works: no `ARRESTO`; the job
  of the helper finishes, the restarted guide **collects it without redoing it**, then closes everything.

Quick suite (WSL, `campagna/tests/esegui_test.sh`): **63 green** (10 + 20 + 13 + 20).

### 26.4 Retest on the cluster (`campagna/cluster/prova_aiuto.sh`, label `provaaiuto`)

One job, a node other than cpu03, 28 cores, 60 minutes, 200 GB: fan C028, threshold rule (first
threshold 2 minutes), real parallel worker; guide and helper in the same PBS job, each on 14 disjoint physical
cores (`--salta-core 7`), small sizes (`core2p 6`, table and archive 8 GiB, declared peak
80 GB, `memoria2p_gb 85`: one worker alive per side, memory is the limit); SIGTERM to the helper 60 s
after its first launch and a new helper in its place; then single certificate and final check with the
unmodified verifier. Result in §26.6.

### 26.5 Procedure for adding the helper to the campaign of White (done by the coordinator)

1. Launch the helper **on the same node as the guide**:
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 campagna/cluster/aiutante_bianco.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`
   At start-up it creates `$ARCHIVIO/W/aiuto` (in `job.log`: «cartella dell'aiuto pronta») and waits: the running
   guide publishes nothing, so it launches nothing.
2. Stop the guide and relaunch it from the commit with the helper, **same command, same node**:
   `qdel 37223`, then `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`.
   `campagna_bianco.sh` sees `$S/aiuto` and passes `--con-aiuto` (in `job.log`: «con aiutante»). CONFIG
   unchanged.
3. What is lost: as in §23, the parallel jobs of the guide in flight at the qdel (at most their threshold).
   Nothing accepted.
4. To check: in the guide's `lanci.log` lines «parallelo dell'aiutante raccolto»; in the `OUT`
   of the helper `vivi_insieme.txt` at most 2 and `lanci-aiutante-<id>.log` with lanes on cores 14–27 and
   42–55 (`Cpus_allowed_list` in every `affinita.txt`); in that of the guide at most 2 alive; load of the
   node around 52; free memory of the node above 15 GB (`memoria_libera_min_gb`); closures per hour
   rising compared with today's ~27.
5. Stopping the helper (`qdel`) is always safe, even halfway: its jobs without a result are redone.
   Stopping the guide leaves the helper to finish the running jobs; at the relaunch the guide collects them.
6. Memory: two jobs of 200 GB each on the 503 GB node; the database pages (20 GB) are
   counted in both plans but sit only once in the node's cache.

### 26.6 Result of the retest (37232, cpu04, guide of `25d95d0`)

**37232.\<login-node>**, label `provaaiuto`, cpu04 (empty), 28 cores, 60 minutes (30 used), 200 GB.
Fan C028, threshold rule (first threshold 2 minutes), real parallel worker, guide and helper in the
same PBS job on half of the cores each; SIGTERM to helper «a» 60 s after its first launch, then
helper «b» in its place; 3 rounds of the guide with the planner in the middle.
- **Disjoint cores:** guide on lane `0,4,6,8,10,12`, helpers on lane `16,18,20,22,24,26`
  (from the `Cpus_allowed_list` read from the processes).
- **Alive together at most 1 per job** (guide 6 jobs, helper «a» 1, helper «b» 3; the memory of the
  plan, 85 GB, admits one per side): 2 workers on the node together, as expected.
- **SIGTERM to the helper in the middle of a job:** the job (`6eafd0f9…-t1`) was terminated, the folder and the
  claim removed («lavoro fermato»); helper «b» redid it from scratch. **No folder started twice
  without a recorded interruption**, no claim left, exit codes of the helpers 0.
- **Collection by the guide:** 3 jobs of the helper collected («parallelo dell'aiutante raccolto»); one was an
  `IGNOTO` ("unknown") at the time cap, with its `CORSA2 … 2 APERTA` written by the guide; attempt 2 of the same
  exit then closed it. Another exit beyond the threshold made the planner change the move.
- **No `GUARDIA`, no `ARRESTO`, no `INTERROTTO` in the guide; 144 `VALIDO`, 0 `NON_VALIDO`.**
- **Single certificate `VALIDO`** from the unmodified verifier: 70 exits (63 single, 7 parallel), 71 files,
  1.11 GB; final check 123.2 s, 5.7 GiB of RSS.
- **Defect found and corrected after the test:** the two `NON_PERDE` of the helper collected while the process
  was still alive had `0.0` seconds in the `PARALLELO` line (the time was read only from `secondi.txt`,
  written at the exit). Now the helper writes `inizio.txt` at the launch and the guide uses that; the test
  `test_aiutante_sullo_stesso_nodo` checks that the seconds are positive. Only the measurement datum was
  wrong, no consequence on outcomes and certificates.

## 27. Towards Black

Goal B («Black does not lose»), from the initial position, skeleton **at minimum cost with closed floor
−3** (choice of the user, `docs/SCHELETRI_DEL_LIBRO.md` §1.5 in the copy of `main`). None of
this is launched.

### 27.1 Initial state

| | Black, minimum cost | source |
|---|---|---|
| exits of the skeleton | **3 912** (387 above 20 pieces, 39 «hard» beyond 10¹⁰) | SCHELETRI §1.5 and §5 |
| expected at the second stage (beyond 10⁸) | **≈ 1 171** (857–1 603) | §13.4, SCHELETRI |
| closed by the first stage (expected) | ≈ 2 740 (2 390–2 980) | §8.3 |
| estimate of the second stage with the parallel job, from the sample | **≈ 2 600 core-hours** (590–6 500) | estimate of the coordinator |

Inputs for goal B, checked on the laptop:
- **`scheletro_B.txt`: it is not there.** In `_libro/` and in `_libro_carico/libro/` there is only `scheletro_W.txt`.
  It is built with the same tool as White (`campagna/scheletro_libro.py`, `--obiettivo B`,
  `--pavimento -3`, `--H 1e11`, same `--cache`, `--succ`, `--risultati`, `--popolazione`); then structural
  check, digest, and count (it must give 3 912 exits or explain the difference).
- **Measured results of the single jobs:** they are there, in the same files as White:
  `r36863_singoli_a.json` (172 `NON_PERDE` and 68 `IGNOTO` with goal B) and `r36874_singoli_b.json` (320 and
  76). They serve the builder (exits already known as hard or easy).
- **Population of the exits:** `uscite.tsv` has 76 784 lines with goal B (and 30 136 with W): it is there.
- **Graph of the book** (`grafo_compatto.npz`, `fuori.npz`): it is there, it is the same.
- **Initial state** (`_libro_carico/campagna/B`, as §22.1): to be created with `crea` from skeleton B.
- **Launch script:** `campagna_bianco.sh` is written for W (folder `W`, `--obiettivo W` in the
  rebuilder, final check with `W`). A copy of it is needed for B (folder `B`, goal B, its own label
  and `ARCHIVIO`, for example `campagna3`), same logic.

### 27.2 What changes in the tools

- **Goal and root:** `CONFIG obiettivo B`, root = initial position (White moves: for Black the
  root is a node of the opponent). The skeleton already says so (`obiettivo`, `radice`), the guide checks
  that they coincide. To be seen in the dry run: the local tests all use a root of X; that `crea`,
  `componi` and the planner accept a root of the opponent is not yet tested.
- **Threshold planner (fallback):** it is generic (`soglia.py` works on the X nodes of the skeleton, X =
  Black); the rebuilder must be called with `--obiettivo B`. To be tested once on a fan of Black
  (`ripiego_misura` / `prova_soglia` with a B fan), because so far every measurement of the fallback is of White.
- **Final check:** `dama_verify cert --richiesta NON_PERDE B <posizione iniziale> …`. The verifier
  does not change.
- **No new line in the ledger, no new field in CONFIG.**

### 27.3 Disk and memory

- **Pool:** §8.3 estimated 330–530 GB (80–1 150) with the manager and certificates in text. With the parallel second
  stage and the binary leaves it must be redone on the finished White: size of White's pool
  (`du` of `certificati/`) divided by its hard exits (~500) and by the easy ones, then multiplied by
  1 171 and 2 740. The node's disk (8.7 TB) is enough anyway; `disco_max_gb` (today 400) must be raised if the
  measurement on White asks for it.
- **States:** with the threshold rule and the parallel job there are no manager states to park;
  the folders of the jobs (certificate + archive on the worker's disk) stay until the verification.
- **Final check:** ~9 MB/s and ~0.3 GB of own memory per GB of binary package (§19.4). Package
  of Black ≈ 0.6 × the pool in text ≈ **200–320 GB** → **≈ 6–10 hours** and **≈ 60–95 GB** of own
  memory (plus the database pages, reclaimable). It fits in a 200 GB job and in 1 800 minutes; the worst
  case of §8.3 (1 150 GB in text) does not: in that case it is measured first on White.

### 27.4 Which worker

- **The merged worker of `main`** (`c249567`: lock-free table reads, final stretch with
  all threads) and **the compact archive** (`CompactArchive`, `solver/src/team_archive.hpp`, about 4 times
  less memory per record). The running campaign of White uses the previous worker.
- **What the guide needs in order to change:** nothing in the code, if the command line stays the same
  (`risolvi --modo indizi --threads --mib-tabella --mib-archivio --max-secondi --indice-db --formato binario
  --uscita`, `esito.txt` written last with `impronta`). What changes are the **numbers of the CONFIG**: with
  the compact archive the same `archivio2p` holds ~4 times more records (fewer `archivio_pieno`) or it is
  lowered for the same number of records; the peak formula «table + 3 × archive» (§22.2) no longer holds.
- **Retest needed before Black:**
  1. quick suite and, on the cluster, the path of the campaign with the new worker and the real CONFIG
     (like 37218/37220: fan C028, threshold, two lanes, SIGTERM in the middle, single certificate `VALIDO`);
  2. a small sample of hard exits **of Black** (10–20, like 37184 for White) to fix `soglia0`,
     `archivio2p` and `picco2p_gb` (peak measured in `statistiche.txt`, `memoria_picco_rss`);
  3. with the helper (§26), the same path with guide and helper.

### 27.5 Lessons from White to settle first

- **Path with the same CONFIG tested:** yes for White (37218, 37220); for Black it must be redone with
  the new worker and the CONFIG of Black (27.4).
- **Stop and resumption:** tested (qdel halfway, reverification, §25); still to be seen on the cluster: a SIGTERM
  during a background verification (covered only locally) and the resumption with the helper (§26.4).
- **More jobs:** the helper on the same node (§26) must be used and measured on White (closures per hour with and
  without) before counting on it for Black.
- **Queue beyond the third attempt:** White will tell how many exits need more than 3 rounds and how much they cost
  (from the `CORSA2` and `PARALLELO` lines of the ledger: attempts per exit, seconds, reason). With `giri 0` nothing
  stops them except the limit of the PBS job: for Black decide beforehand whether to set `soglia_max` (§22.2).
- **Estimate:** redo that of Black with the numbers of White (core-hours per hard exit, share of exits
  beyond 3 attempts, size of the pool), not only with the sample.

### 27.6 Conditions for starting (list)

1. Campaign of White finished: single certificate `VALIDO` from the unmodified verifier.
2. Numbers of White collected: core-hours per hard exit, attempts per exit (how many beyond 3), pool and
   final package in GB, time and memory of the final check.
3. `scheletro_B.txt` built (minimum cost, closed floor −3), checked, digest noted, number of
   exits explained (3 912 expected).
4. Initial state `_libro_carico/campagna/B` created and dry-run (`prova_a_secco.py`): 3 912
   `non_provata`, right command lines for goal B.
5. Launch script for Black (copy of `campagna_bianco.sh` for B, its own label and folder), with
   `grep -c $'\r'` at 0.
6. Merged worker with compact archive: quick suite and full suite green; path on the cluster with the
   real CONFIG `VALIDO`; peaks and archive measured again (CONFIG updated).
7. Sample of 10–20 hard exits of Black: all closures `VALIDO`, threshold and peaks fixed.
8. Threshold fallback tested once on a fan of Black (goal B in the rebuilder).
9. Helper tested on the cluster (§26.4) and used at least once on the campaign of White.
10. Decision on `soglia_max` (0 = no limit) for Black.
11. Disk: `disco_max_gb` and free space of the node chosen on the measurement of White's pool; node with the
    complete database (cpu02–cpu05) free.
12. Go-ahead from the user.

## 28. Fallback with increasing thresholds, merged worker, return to gen 1 (19 November)

Decision of the user (19 November, 18:00): changing the move of X is the last resort; first the same exit with
increasing thresholds (15, 30, 60 minutes), then, from the measurements, it will be decided when to change a move. After that will come the study
of why the exits do not close in 15 or 30 minutes. The coordinator stopped guide (37240) and helper
(37238) at 18:01 (gen 3, 4 475 exits, 3 261 certificates in the pool). Branch `sol/campagna`: `main` (`6bf2d9e`)
merged in `6ca6dc7`, code in `1bc1a46`.

### 28.1 What really happened in gen 2 and gen 3 (defect of the old order)

From the ledger of the live state (copy of the small files; lines 7 080–7 135):

- **No exit was tried at 30 minutes.** In the ledger there are 25 `CORSA2` lines, all at 15 minutes
  (13 `archivio_pieno`, 12 at the time cap), and 436 `PARALLELO` lines, all of the first attempt. After
  the installation of gen 2 (line 7 118) the planner immediately wrote other lines and installed gen 3 (line
  7 129) without any job in between; then 1 394 single jobs of the first stage of gen 3 started.
- **Eight «successes» were empty fans** (lines 7 119–7 126): the 5 nodes with a single allowed move (round 1, 30
  minutes) and the 3 nodes «closed with the second move». In gen 2 those nodes were no longer in the skeleton (the move
  of an ancestor had changed): their fan was empty and `esito_prova` gave `RIUSCITA` because «all the
  exits of the fan are proved» is true on an empty set.
- **One «failure» was an exit attributed to another node** (line 7 127): the node
  `W:W19,21,22,24,…:B…,12,13` fell to the second move because of the exit `W:W15,17,22,25,…:B…,10,13,16`, which had
  failed at 15 minutes in gen 1 under another X parent and in gen 2, the skeleton reshuffled, had ended up in its
  fan. `fallita_dopo` counts the most recent `CORSA2` of the exit even if it precedes the opening of the
  record (an intended choice for the manager, which resumes the cumulated minutes); with the parallel worker, which restarts from
  zero, it means giving a node the failure of another.
- **Exits of gen 1:** 2 097, of which 2 011 certified and 86 not: 25 failed at 15 minutes and 61 never started (same
  unit as a failed one). No exit of gen 1 closed during gen 2/3. In the pool there are 1 250 certificates
  of exits outside gen 1 (gen 3, first stage).

**Corrected:** an empty fan is no longer a success (`soglia.esito_prova`; test `test_ventaglio_vuoto_non_riuscito`).
**Not corrected** (stays as it is, documented): the attribution of a previous failure to a new node. The old
order stays selectable (`ordine_ripiego mosse`), not default.

### 28.2 The new rule (`ordine_ripiego soglie`, default)

- CONFIG: `ordine_ripiego soglie` and `soglie 15,30,60` (minutes, configurable list). No fallback record,
  no automatic change of the move of X, **no blocking between sibling exits**: every exit of the current
  skeleton tries the thresholds of the list in order, each attempt **from zero** (the parallel worker does not save the
  state: 15 + 30 + 60 from zero cost 105 team-minutes against 60 resumed; resuming requires touching the
  worker, not done).
- First all the exits due at the first threshold (including the 61 never started), then the failed ones at the second, then
  at the third (`soglia.da_lavorare_soglie`: sorted by threshold, then by exit). In one round of `esegui` an exit
  is tried once; the next round of `campagna_bianco.sh` brings it to the next threshold.
- **Size of the attempt = size of its threshold**: the i-th threshold uses the i-th value of `core2p`,
  `tabella2p`, `archivio2p`, `picco2p_gb` (beyond the last, the last). The value used is in `taglia.txt` of the
  folder and at the end of the line `parallelo avvio … taglia N` of `lanci.log`. The name of the folder of attempt k
  does not change formula.
- After the last threshold the exit stays **«beyond threshold»**: the campaign continues on the others; at the end
  `campagna_bianco.sh` does not compose, writes `aperte.txt` (list with the history) and `aperte.tsv` in the `OUT` and terminates.
  `riassunto.txt` has the line `soglie …; dovute 15:N 30:M …; oltre_soglia K`.
- A `PERDE_INDIZIO` of the parallel worker (`CORSA2 … FERMA`) closes the series of the exit (with the automatic
  stop the guide stops anyway).
- **The change of move** is made only with `campagna.py cambia-mossa <stato> --nodo N [--mossa M] --comando-mosse …
  --comando-forza … [--secco]` (§28.7).
- A state created before this section, without the key, stays in the old order until the CONFIG is
  changed explicitly.

### 28.3 The merged worker for all attempts

`main` merged without conflicts (from the common base `sol/campagna` touched only `campagna/` and `docs/CAMPAGNA.md`,
`main` only `solver/`, `tools/` and other documents). The guide and the helper compile `dama_solver_par` from the same
sources, so every attempt uses the merged worker (compact team archive, open exit without
merge). Checks:
- the command line (`risolvi --obiettivo --fen --db --modo indizi --threads --mib-tabella --max-secondi
  --max-secondi-totali --indice-db`, `opzioni2p`, `--mib-archivio`, `--uscita`) is accepted as it is
  (`solver/src/main.cpp` has not changed);
- `esito.txt` is still the last file, with the `impronta` line; `statistiche.txt` has `espansioni`, `memoria_picco_rss`,
  `archivio_np`, `archivio_pe`, `memoria_archivio_allocata`: the reading by the guide does not change;
- with `--chiusura-finale no` and `--max-espansioni 10¹⁴` an exit that does not close (time or full archive) does **not**
  pour the compact archive into the serial archive (`parallel.cpp`, commit `11c424f`): it was the cause of the
  430 GB peak of 37222. The merge stays only for stall, final closure, light report at an expansion budget,
  child certificates, `--archivio-scrivi` and the `PERDE_INDIZIO` report: none of these in the campaign (the first is
  rare, the last stops the guide anyway);
- `--mib-archivio` now counts 28 B per record (measured 21–26 B): the same number of MiB holds about 3.5 times the
  records of before.

### 28.4 Measurements of the merged worker and proposed CONFIG

**Measurements** (`campagna/cluster/misura_soglie.py`: `dama_solver_par risolvi` with the same command line as the guide,
13 cores on one socket, samples of `smaps_rollup` every 10 s; exits of White **stopped at 15 minutes** with the previous
worker; every closure checked by the unmodified verifier). 37353 (cpu02), 37354 (cpu05), 37355 (cpu02):

| job | exit (before: attempt at 15 min) | table / archive (MiB) | outcome | s | expansions | records | archive allocated | RSS peak | rest |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 37353 | `W:W18,19,22,24,…:B…,13,15` (`archivio_pieno` at 667 s) | 49152 / 57344 | **NON_PERDE, VALIDO** | 574 | 2.71 G | 400 M | 8.4 GB | 88.7 GB | 28.8 |
| 37355 | `W:W15,21,23,25,…:B…,10,16` (time) | 49152 / 57344 | **NON_PERDE, VALIDO** | 502 | 2.48 G | 234 M | 6.0 GB | 92.0 GB | 34.5 |
| 37355 | `W:W18,21,24,…:B…,12,19` (time) | 49152 / 57344 | **NON_PERDE, VALIDO** | 2 281 | 10.93 G | 989 M | 23.2 GB | 111.4 GB | 36.7 |
| 37354 | `W:W11,19,21,23,…:B…,13,16,20` (time) | 24576 / 16384 | **NON_PERDE, VALIDO** | 916 | 1.52 G | 136 M | 3.1 GB | 61.1 GB | 32.2 |
| 37354 | same | 49152 / 28672 | **NON_PERDE, VALIDO** | 916 | 0.97 G | 98 M | 2.2 GB | 74.3 GB | 20.6 |
| 37354 | `W:W17,24,25,28,…:B…,9,14` (`archivio_pieno` at 834 s) | 24576 / 16384 | IGNOTO time | 938 | 4.44 G | 392 M | 8.4 GB | 51.1 GB | 16.9 |
| 37354 | `W:W15,19,23,25,…:B…,13,16` (time) | 24576 / 16384 | IGNOTO time | 933 | 4.36 G | 333 M | 8.4 GB | 72.3 GB | 38.1 |

(rest = peak − table − allocated archive: mapped database pages, team, work queue; GB.)

- **The merged worker closes 4 of the 6 exits tried** that with the previous worker had not closed in 15
  minutes: two with a 48 GiB table in 8–10 minutes, one at 38 minutes (size for 60), a slow one (1–1.7 M expansions/s)
  at 15 minutes with both tables. The two stopped at 15 minutes with the 24 GiB table were not tried with
  the large table. The others run at 4.4–5.1 M expansions/s at 13 cores (before 2.8–3.5).
- **The archive is no longer the limit at 15–30 minutes**: 0.09–0.15 records per expansion, 21–26 B per record allocated;
  at 15 minutes at most 392 M records (8.4 GB). The 13 exits stopped by `archivio_pieno` with the previous worker
  (24 GiB at ~96 B per record = 268 M records) would today have 3.5 times the room.
- **Rest 17–38 GB** at 15 minutes (34.5 at 8 minutes with the large table); two workers together in the same
  PBS job: cgroup 104–125 GB for 103–112 GB of summed RSS.

**Proposed CONFIG** (three sizes, one per threshold; 48 GiB table for all, choice of the user for the slow
exits: all the 86 remaining are slow; archive sized on the measured worst case of 5.1 M expansions/s × 0.15
records/expansion, at 28 B per record of the budget):

| key | value | why |
|---|---|---|
| `ordine_ripiego` / `soglie` | `soglie` / `15,30,60` | decision of the user |
| `core2p` | `13,13,13` | two lanes of 13 per PBS job, one per socket (§21.6) |
| `tabella2p` | `49152,49152,49152` | 48 GiB = 51.5 GB; the first size goes from 24 to 48 GiB (37353, 37355: closures in 8–10 minutes) |
| `archivio2p` | `20480,36864,65536` | 0.77 / 1.38 / 2.45 G records: 15 / 30 / 60 minutes at the maximum measured rate |
| `secondi2p` | `900,1800,3600` | not used with the threshold (the cap is the threshold); set equal for clarity |
| `picco2p_gb` | `105,130,165` | 51.5 + full archive at ~26 B/record (18 / 36 / 64 GB) + rest 35–45 GB (growing with time) |
| `memoria2p_gb` | `195` | unchanged (200 GB PBS job) |

Admission (Σ (peak − 20) + 20 ≤ 195): **two 15-minute attempts together** (190 GB) per job; a 30-
or 60-minute attempt **alone** in its job (15 + 30 = 215, 30 + 30 = 240, beyond). So, with guide and helper
(two 200 GB jobs on cpu03, 503 GB): **4 live searches** as long as there are exits at the first threshold; **2** (one per
job) during the 30- and 60-minute attempts, with the other lane of every job idle. Since the thresholds go in
order (first all at 15), the second case arrives when only the slow exits remain. True memory of the node in the worst
case: 2 × 195 = 390 GB declared (the database pages counted twice), under 503 GB.
The stop for «memory out of plan» fires beyond 1.25 × the declared one (131 / 163 / 206 GB): only for anomalies.

Alternative not proposed (to have 4 lanes also at 30 minutes): 24 GiB table also for the second size
(peak ~100 GB): it contradicts the choice of 48 GiB for the slow exits.

**Sixty minutes.** The only long measurement (37355, second exit) closed at 38 minutes, with the RSS growing
regularly (samples every 10 s) up to the peak of 111.4 GB at the end (archive 23.2 GB for 989 M records, 23.5 B per record; rest 36.7 GB).
At the same pace an attempt that reaches 60 minutes would have ~1.6 G records and a peak of ~130 GB; the declared 165
covers the full archive (2.45 G records). A peak measured at a full 60 minutes does not exist: the campaign will give it
(`memoria_picco_rss` of every attempt is in `aperte.tsv`).

### 28.5 Return to the skeleton of gen 1: command and dry run

Command (on the live state, guide and helper stopped, after the explicit change of the CONFIG):
`campagna.py configura W --imposta ordine_ripiego=soglie --imposta soglie=15,30,60 …` (values of §28.4), then
`campagna.py ritorna W --scheletro 799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0`. On the cluster they are
run, in order, by `campagna/cluster/ritorno_bianco_secco.sh` (copy of the small files in the job's scratch)
and `ritorno_bianco.sh` (live state): §28.9.

What it guarantees: ledger append-only (27 lines: `CONFIG`, 25 `FINE_PROVA … ANNULLATA -`,
`SCHELETRO 799ed7e3… 4`); pool and folders intact; every exit of gen 1 with a `VALIDO` certificate stays
proved (`Stato.prova` does not look at the generation); the certificates of the exits outside gen 1 stay in the pool,
unused; the thresholds already failed count (an exit failed at 15 minutes restarts from 30; a closed one stays closed);
no forced move survives (`forzate` empty). Gen 4 has the skeleton and the digest of gen 1.

**Dry run on the copy of the small files of the real state** (CONFIG `7fcb9f3b…56cd`, ledger `7279af46…e4e5`,
11 024 lines; copied at 18:07 from cpu03 read-only; run with `ritorno_bianco_comune.sh` on a local
copy, then `ritorna` again with `--secco`; the live state was not touched):

```
prima: gen 3, scheletro 74a79edc7d669bcf, uscite 4475, nodi del ripiego 25
dopo: gen 4, scheletro 799ed7e32c0d01d3, nodi del ripiego annullati 25
uscite 2097: certificate 2011 (risolta_parallelo 411, risolta_singolo 1600); da fare 86 (primo stadio 0;
  secondo stadio a 15 min 61, a 30 min 25); oltre l'ultima soglia 0; da verificare 0; perse o in errore 0
riassunto: soglie 15,30,60; dovute 15:61 30:25; oltre_soglia 0
```

- **Total exits 2 097; certified 2 011** (1 600 from the single job, 411 from the parallel job); **to do 86**:
  61 at the first threshold (never started: they were in a failed unit) and 25 at the second.
- **The 25 open ones**, each with **one attempt** (attempt 1, threshold 15 minutes, 13 cores, table 24 GiB, archive 24
  GiB, previous worker), outcome `IGNOTO`; next threshold 30 minutes:

| exit | seconds | reason | expansions (G) |
|---|---:|---|---:|
| `W:W11,19,21,23,25,26,27,29,30,31,32:B1,2,3,4,5,8,9,12,13,16,20` | 954 | `budget_tempo` | 3.37 |
| `W:W15,17,22,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,10,13,16` | 811 | `archivio_pieno` | 2.77 |
| `W:W15,18,21,22,25,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,10,16,17` | 782 | `archivio_pieno` | 2.77 |
| `W:W15,18,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,13,20` | 886 | `archivio_pieno` | 3.12 |
| `W:W15,19,21,23,28,29,30,31,32:B1,2,3,5,6,8,9,12,16` | 949 | `budget_tempo` | 3.25 |
| `W:W15,19,23,25,28,29,30,31,32:B1,2,3,4,5,6,8,13,16` | 954 | `budget_tempo` | 2.86 |
| `W:W15,19,24,25,27,29,30,31,32:B1,2,3,4,5,8,10,12,13` | 951 | `budget_tempo` | 3.03 |
| `W:W15,19,25,27,28,29,30,31,32:B1,2,3,4,5,7,8,10,13` | 927 | `archivio_pieno` | 2.93 |
| `W:W15,21,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,20` | 954 | `budget_tempo` | 2.80 |
| `W:W15,21,23,25,26,28,29,30,31,32:B1,2,4,5,6,7,8,9,10,16` | 954 | `budget_tempo` | 3.04 |
| `W:W17,18,24,25,26,28,29,30,31,32:B1,2,3,4,5,6,9,10,11,16` | 955 | `budget_tempo` | 2.92 |
| `W:W17,19,24,25,28,29,30,31,32:B1,2,3,4,5,6,9,11,12` | 953 | `budget_tempo` | 2.90 |
| `W:W17,20,25,26,27,28,29,30,32:B2,3,4,5,8,9,11,12,14` | 860 | `archivio_pieno` | 2.77 |
| `W:W17,22,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,9,11,12,18` | 952 | `budget_tempo` | 2.75 |
| `W:W17,22,25,26,27,29,30,31,32:B1,2,3,4,5,9,11,12,16,19,24` | 951 | `budget_tempo` | 2.96 |
| `W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14` | 834 | `archivio_pieno` | 2.63 |
| `W:W18,19,20,21,23,25,26,27,29,30,31,32:B1,2,3,4,5,7,9,10,11,12,14,16` | 942 | `archivio_pieno` | 2.84 |
| `W:W18,19,22,23,24,26,27,29,30,31,32:B1,2,3,4,5,6,8,9,11,12,14` | 953 | `budget_tempo` | 2.86 |
| `W:W18,19,22,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,10,11,13,15` | 667 | `archivio_pieno` | 1.94 |
| `W:W18,21,23,24,25,26,28,29,30,31,32:B1,3,4,5,6,7,8,9,11,14,15` | 933 | `archivio_pieno` | 2.97 |
| `W:W18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,11,12,19` | 954 | `budget_tempo` | 2.84 |
| `W:W18,21,24,25,26,28,29,30,31,32:B1,2,3,4,5,6,7,9,10,14` | 915 | `archivio_pieno` | 2.74 |
| `W:W19,20,21,22,23,25,26,27,29,30,31,32:B1,2,3,4,5,6,7,9,10,12,14,16` | 920 | `archivio_pieno` | 2.81 |
| `W:W20,21,22,25,26,28,29,30,31,32:B1,2,3,4,5,6,8,10,11,13` | 952 | `archivio_pieno` | 2.81 |
| `W:W21,22,24,25,28,29,30,31,32:B2,3,4,5,7,8,9,12,15` | 788 | `archivio_pieno` | 2.79 |

### 28.6 Data for the study of the exits that do not close, and disk

- **Nothing is deleted.** Every collected attempt keeps its folder `parallelo/<id>-t<k>`: `u/esito.txt`
  (outcome, reason), `u/statistiche.txt` (expansions, seconds, `memoria_picco_rss`, archive records, times),
  `u/configurazione.txt`, `u/figli.txt`, `stdout`/`stderr`, `soglia.txt`, `taglia.txt`, `affinita.txt`,
  `pacchetto.txt`. Only the folder of a job **killed without an outcome** is deleted, as before (it is redone from scratch).
- **`u/parallel.tsv` compressed** with `zstd -3` (available on the nodes; otherwise `gzip -1`) as soon as the
  worker process has exited, one file at a time, on the cores of the verification reserve; the original file disappears only at
  complete compression. The digest of the package (`pacchetto.txt`, line `PARALLELO`) is taken **before** and holds for the
  uncompressed file (`zstd -d` gives it back). Always for the attempts that do not close; for those that close the decision is
  `comprimi_chiuse` (1, default: compressed too; 0: left as they are). At the resumption the guide compresses the
  leftover `parallel.tsv` of the attempts not closed (the 25 folders of gen 1: about 25 GB → 6 GB).
- **`aperte.tsv`** in the state folder (and in the `OUT`), rewritten by the guide after every outcome of the second
  stage: one line per attempt not closed of every exit that has had one (even if later closed or outside the
  skeleton): `uscita stato_uscita prossima_soglia tentativo soglia_min taglia core tabella_mib archivio_mib secondi
  esito motivo espansioni picco_rss_gb archivio_record cartella`. `campagna.py stato <stato> --aperte` gives the same in
  readable form, with the history of every exit not closed.
- **How much it weighs** (measurements 37353–37355): `parallel.tsv` grows by about 0.08 GB per team-minute at 13 cores
  (765 MB in 9.4 minutes; 1.2 GB in 15); `zstd -3` reduces it 4–5.7 times in 3–7 s per file (765 → 188 MB,
  1 212 → 315 MB, 672 → 118 MB). An exit that fails 15 + 30 + 60 minutes leaves about 8.5 GB raw, **≈ 2 GB
  compressed**; the other folders 1–3 MB plus the certificate when it closes (in the pool with a link, no
  duplicate). Today's 435 folders occupy 94 GB on disk, almost all `parallel.tsv` of closed attempts: with
  `comprimi_chiuse 1` the new folders occupy a quarter of it. `disco_max_gb` counts certificates and manager states
  (today 74 GB of pool out of 400): the `parallel.tsv` files do not enter the count; with at most a few dozen exits beyond
  15 minutes (dozens of GB compressed) the node's disk (8.7 TB, 200 GB minimum free) is not a limit.

### 28.7 New commands

- **`campagna.py configura <stato> --imposta CHIAVE=VALORE … [--secco]`**: the only way of changing the CONFIG once the
  campaign has started. It writes the previous CONFIG in `config_storia/<sha>.json`, the new one in `CONFIG.json` and the line
  `CONFIG <sha nuova> <sha precedente>` in the ledger; it prints the differences. It refuses if another guide holds the state
  (`LOCK`), if a closure is waiting for verification, if the helper has claims. The keys added after the creation of the
  state take the default value (and appear among the differences). The folders of the attempts launched with the
  previous CONFIG are found again by their name (the guide also searches with the CONFIGs of `config_storia/`).
  `esegui` refuses to start if `CONFIG.json` is not that of the last `CONFIG` line (changed by hand). The helper,
  if the CONFIG changes while it runs, launches nothing more and exits: it must be relaunched.
- **`campagna.py ritorna <stato> --scheletro SHA [--secco]`**: only with `ordine_ripiego soglie`. It cancels every
  fallback record (`FINE_PROVA <nodo> <giro> <indice> ANNULLATA -`: its forced move no longer constrains any
  rebuild), then reinstalls the skeleton (`SCHELETRO <sha> <gen+1>`), which must already have been installed in
  this state. The ledger only grows; certificates, pool and folders are not touched. It prints the report
  (exits, certified, to do per threshold, beyond threshold, and for every exit not closed the history of the attempts).
- **`campagna.py cambia-mossa <stato> --nodo N [--mossa M] --comando-mosse … --comando-forza … [--secco]`**: only
  with `ordine_ripiego soglie`. The X node receives a record (`MOSSE` the first time, then `PROVA` with the chosen
  move, or the next one in the order of the book) and the skeleton is rebuilt with all the moves of the records
  forced, as the planner did; the new exits of the fan start from the first threshold. If the
  rebuild fails the record is cancelled and the skeleton stays. The commands of the rebuilder are those of
  `campagna_bianco.sh` (`$R --mosse {nodo} --uscita {uscita}` and `$R --scelte {scelte} --forzate {forzate}
  --vietate {vietate} --dimostrate {dimostrate} --uscita {uscita}`).
- `--secco` (all three): the command really runs, but on a copy of the small files (CONFIG, ledger, skeletons,
  `config_storia/`, `ripiego/`) in a temporary folder; the state is not touched.
- `campagna.py stato <stato> --aperte`: the report of the new rule.

### 28.8 Tests

**Local** (`campagna/tests/test_soglie.py`, fake parallel worker that now also writes `parallel.tsv`, real serial
worker and verifier; thresholds of 1.2 / 2.4 / 3.6 seconds):
- `test_soglie_crescenti_sorelle_non_bloccate`: three sibling exits under the same X parent; one fails at the first
  threshold and closes at the second, one fails at all three and stays «beyond threshold», one closes at once. No record,
  no change of move (gen 1), first all at the first threshold, then the second, then the third; size of every attempt
  = size of its threshold (`taglia.txt`, `lanci.log`); `aperte.tsv` with the 4 attempts not closed; every
  `parallel.tsv` compressed with the digest in the package; `stato --aperte` and `riassunto.txt` give the exit beyond
  threshold; `componi` refuses as long as it stays open.
- `test_ventaglio_vuoto_non_riuscito`: the defect of gen 2 (§28.1).
- `test_ritorno_allo_scheletro_di_gen1`: old order like White (a failed exit, the siblings never started,
  change of move → gen 2 with a new closed exit); `configura` (line `CONFIG`, `config_storia/`, table of the
  second size changed); `ritorna --secco` does not touch the ledger; `ritorna` cancels the record and reinstalls gen 1
  as gen 3; the siblings start from the first threshold, the failed exit from the second with the new size, everything closes;
  the certificate of the gen 2 exit stays in the pool and does not enter the closure; single certificate `VALIDO`; a
  CONFIG changed by hand makes `esegui` refuse.
- `test_cambia_mossa_esplicito`: an exit beyond the last threshold changes nothing; `cambia-mossa --secco` does not touch
  the ledger; `cambia-mossa` brings the node to the other move (gen 2), the new exit starts from the first threshold and closes;
  single certificate `VALIDO`.
- `test_ripresa_dopo_sigterm`: SIGTERM to the process group of the guide (the qdel) during the attempt at the second
  threshold: no outcome, no `ARRESTO`; at the resumption the attempt restarts from zero **at the same threshold** and with the
  same size, then closes; single certificate `VALIDO`.
- The tests of the old order (`test_ripiego.py`) run with `--ordine-ripiego mosse`; three tests of
  `test_parallelo.py` with the threshold specify `--soglie`.

**Quick suite** (WSL, `campagna/tests/esegui_test.sh`): **68 green** (10 + 20 + 13 + 20 + 5), `test_parallelo.py`
included.

**On the cluster: 37356** (`campagna/cluster/prova_soglie.sh`, label `provasoglie`, cpu05 empty, 28 cores, 200 GB,
code of `1bc1a46`, merged worker compiled from the sources: `dama_solver_par 479cdc16…`, unmodified
verifier `289fd71a…`, the same as the campaign). Fan C028 (70 exits), order `soglie` with shortened thresholds
**0.5 / 1.5 minutes**, guide and helper in the same PBS job on half of the cores each (2 lanes of 6 cores per side;
sizes 8/8/16 GiB of table, 4/8/8 GiB of archive), SIGTERM to the first helper 60 s after its first launch and a
new helper in its place:
- first stage 63 closed, 7 to the second stage; **at the first threshold (30 s cap) 1 closed, 6 not**; at the second
  (90 s) **4 of those 6 closed** (50–88 s), **2 beyond the last threshold** (`IGNOTO budget_tempo` at 91 s): the guide
  stopped reporting the two exits (`aperte-prima.log`, `aperte-prima.tsv`), no record, no change of
  move, skeleton still gen 1;
- then the **explicit change of the CONFIG** (`configura --imposta soglie=0.5,1.5,20`: line `CONFIG 1e66ab37… ecf303b0…`
  in the ledger); the running helper saw the changed CONFIG and exited by itself («CONFIG cambiata dall'avvio»);
  a new helper; at the third threshold (1 200 s) the two exits closed in 264 and 132 s;
- sizes per threshold in the `parallelo avvio` lines: cap 30 s → size 1 (7 jobs), 90 s → size 2 (6), 1 200 s →
  size 3 (2); at most **2 workers alive per side** (guide and helpers, from the times in `lanci.log`), lanes on the right
  cores; no folder started twice without an interruption, no claim left, exit codes of the helpers 0;
  no `GUARDIA`, no `ARRESTO`, no `INTERROTTO`;
- final `aperte.tsv`: the 8 lines of the attempts not closed (6 at the first threshold, 2 at the second), all of exits later closed;
- **single certificate `VALIDO`** from the unmodified verifier: 70 exits (63 single job, 7 parallel job),
  71 files (70 binary), 1.17 GB; final check 130.9 s, 7.1 GiB of RSS.
- Not hit here: a SIGTERM to the helper in the middle of a job (the jobs of the first helper lasted 28–34 s, the
  signal arrived between one job and the next); it is covered by 37232 (§26.6) and by the local tests. The resumption after the
  SIGTERM of the guide in the new order is covered by the local test `test_ripresa_dopo_sigterm`.

### 28.9 Procedure for restarting (run by the coordinator)

From Git Bash in the root of the `sol/campagna` copy (commit of this section). Guide and helper stopped since 18:01;
the state is `/scratch_local/<user>/dama/campagna/campagna2/W` on cpu03.

1. **Checks.**
   ```
   git log --oneline -1                                   # il commit di questa sezione
   grep -c $'\r' campagna/cluster/campagna_bianco.sh campagna/cluster/aiutante_bianco.sh campagna/cluster/ritorno_bianco*.sh   # tutti 0
   ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"     # nessun sol-campagna2, sol-aiutante2, sol-ritorno
   ssh -o BatchMode=yes <cluster> "ls /scratch_cpu03/<user>/dama/campagna/campagna2/W/aiuto/unita | wc -l"   # 0
   ```
   If `aiuto/unita` is not empty: a helper is still alive or died with a claim; before going on
   check with `qstat` and, if no job is running, report (do not delete by hand).
2. **Dry run on the node** (copy of the small files in the job's scratch; the live state is only read):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh ritorno 2 15 8 campagna/cluster/ritorno_bianco_secco.sh campagna
   ```
   To check in `_cluster/ritorno/<id>/`: `job.log` ends with «stato vivo non toccato (registro e CONFIG
   identici)»; `configura.txt` has the differences of §28.4 and the line `CONFIG … -> …`; `ritorna.txt` says
   `prima: gen 3 … uscite 4475, nodi del ripiego 25`, `dopo: gen 4, scheletro 799ed7e32c0d01d3, nodi del ripiego
   annullati 25` and `uscite 2097: certificate 2011 … da fare 86 (primo stadio 0; secondo stadio a 15 min 61, a 30 min
   25) …` as in §28.5; `prova_a_secco.txt` shows the command lines of the three sizes with the values of §28.4.
3. **Return on the live state** (only if point 2 is as above):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh ritorno 2 15 8 campagna/cluster/ritorno_bianco.sh campagna
   ```
   To check: `ritorna.txt` equal to that of point 2 (same figures); `dopo.sha256` (new ledger and
   CONFIG); in `registro.log` the last 27 lines are `CONFIG`, 25 `FINE_PROVA … ANNULLATA -` and
   `SCHELETRO 799ed7e3… 4`; `riassunto.txt` with `gen 4`, `uscite 2097`, `soglie 15,30,60; dovute 15:61 30:25;
   oltre_soglia 0`.
4. **Launch** (in order: first the guide, then the helper; both on the same node):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
       solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 campagna/cluster/aiutante_bianco.sh \
       solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
   ```
   (The launch recompiles `dama_solver_par` from the sources of this commit: it is the merged worker.)
5. **After 10–20 minutes** (`scripts/cluster/sol_ritira.sh campagna2 <id>` and `… aiutante2 <id>`):
   - `job.log` of the guide: «con aiutante», «riammessi 0, rifiuti veri 0», no «CONFIG.json diversa»;
   - `lanci.log`: lines `parallelo avvio … tetto 900s … taglia 1` (the 61 never started) and, once those are finished, `tetto 1800s
     … taglia 2`; the lane lines have `--threads 13`;
   - `stato.txt`/`riassunto.txt`: `gen 4`, `dovute` going down, no `ARRESTO`;
   - `vivi_insieme.txt` of guide and helper: at most 2 each; `nodo.txt`: free memory above 15 GB;
   - in the `OUT` of the helper `lanci-aiutante-<id>.log` with started jobs (lanes on the cores of the second half).
6. **During:** `aperte.tsv` in the `OUT` (one line per attempt not closed); an `ARRESTO.txt` must be looked at before
   anything else. A `GUARDIA` line or «memoria fuori piano» stops the guide by itself.
7. **At the end** the guide terminates in one of two ways: all the 2 097 exits certified → `componi` and final
   check (`controllo_finale.log` must say `VALIDO`); or **exits beyond 60 minutes** → `job.log` says «USCITE
   APERTE OLTRE L'ULTIMA SOGLIA: N» with the list, and `aperte.txt`/`aperte.tsv` have the history. From there the user
   decides: another threshold (`configura --imposta soglie=15,30,60,120`, guide and helper stopped, then relaunch as
   at point 4) or the change of move of a node (`cambia-mossa`, on the node and with the rebuilder of
   `campagna_bianco.sh`, first with `--secco`). The helper exits by itself one hour after the end of the guide.
8. **Stopping and resuming** as before (§23, §26.5): `qdel` at any moment, relaunch with the same commands; an
   attempt in flight restarts from zero at the **same** threshold.

### 28.10 Not done, and uncertainties

- **Resumption instead of restart from zero:** not done (it would require touching the worker: saving and rereading
  the compact archive). With 15 + 30 + 60 an exit that gets to the end costs 105 team-minutes instead of 60.
- **Peak at 60 minutes:** measured up to 38 minutes (111 GB); beyond that it is an estimate (≈ 130 GB at the measured pace, 165
  declared for the full archive).
- **«Rest» of the memory** (database pages and team) measured between 17 and 38 GB at 8–15 minutes; at 60 minutes it is
  estimated, not measured on several exits: the declared peaks allow 40–45 GB for it.
- The old order still has the attribution to a node of a previous failure (§28.1): it remains only if
  `ordine_ripiego mosse` is chosen.
- `cambia-mossa` is tested only locally (fake rebuilder); on the node it must be run in a job on the node of the state,
  first with `--secco`, with the rebuilder commands of `campagna_bianco.sh`.
- `parallel.tsv` of the 410 attempts already closed stays uncompressed (~90 GB): the guide compresses only those collected from
  now on and those of the attempts not closed.

## 29. One team per socket: guide and helper on different sockets, long sizes on a whole socket (20 November)

Branch `sol/campagna` from `58efde4` (worker with the pace corrections, `main` `9afbe45`); the campaign has been running since 04:10
(guide 37398, helper 37400, cpu03).

### 29.1 The defect

With the 30- and 60-minute sizes only one search per job is alive (§28.4). Guide and helper each occupied half
of the cores of **both** sockets (`--salta-core 14`), with the lanes numbered in the same way (lane 0 = socket 0):
with a single search both chose lane 0 and ended up on socket 0 (guide cpu 0,2,…,26; helper
28,30,…,52), with socket 1 empty. Two teams on the same socket slow each other down by 11–17 %.

Measurement by the colleague (37372, 37377, 37386, configuration copied per thread): a team of 26–28 cores on a whole
socket does 9.2–9.35 M expansions/s, one of 13 about 6.0; two of 13 on the same socket 9.9 in all. For the long
sizes, which run one per job anyway, the right shape is **one team per socket with the whole socket**: about
1.5 times the work in the same hour.

### 29.2 What changes

- **Every job on one socket** (`esegui --socket 0`, `aiuta --socket 1`; `campagna_bianco.sh` and `aiutante_bianco.sh`
  pass them): 28 physical cores of the same socket, the first thread of every core. Guide and helper never share
  a socket nor a core, whatever the size. The children (single jobs, verifications, compressions) inherit the set.
- **Lanes for every size** (`affinita.corsie_per_taglia`): verification reserve = the last 2 cores of the socket (1
  per socket if the job lies on two sockets, as before); for every number of cores of `core2p` the lanes are consecutive
  pieces of the rest: with `core2p 13,26,26` two lanes of 13 and one of 26 (= the two of 13 together). A team starts
  only on a lane **disjoint from all the live teams** (also those that have already written `esito.txt` and have not
  exited yet): in the mixed phase a team of 26 waits for those of 13 to exit, and no core is given twice.
  A size that does not fit in a socket stops the guide at start-up with a message (a team is not split between sockets).
- **Correction also without `--socket`** (old layout on half of the two sockets): the helper tries the lanes from the
  highest socket, the guide from the lowest; with one search per job they no longer sit on the same socket.
- The line `corsie del secondo stadio` of `lanci.log` gives `core:cpu` of every lane; `affinita.txt` and the line `parallelo
  avvio … cpu …` have the `Cpus_allowed_list` read from `/proc/<pid>/status` right after the launch.
- No change to the ledger, to the threshold rule, to the worker.

### 29.3 Proposed CONFIG for the long sizes

| key | value | why |
|---|---|---|
| `core2p` | `13,26,26` | 15 minutes: two teams of 13 per job (memory: two together admitted, §28.4); 30 and 60: one team of 26 per job |
| `tabella2p` | `49152,49152,49152` | 48 GiB, unchanged |
| `archivio2p` | `20480,77824,77824` | 76 GiB = 2.9 G records at the 28 B budget |
| `picco2p_gb` | `105,190,190` | 51.5 (table) + ~76 (full archive, 26 B allocated per record) + 55–60 (rest of a long team) |
| `memoria2p_gb` | `195` | unchanged |

- **Archive.** A team of 26 does ~9.3 M expansions/s: 16.7 G in 30 minutes, 33.5 G in 60. With 0.06–0.09 records
  per expansion (long teams, §28.4 and note `TRATTO_SERIALE_INTERNO.md` §7.5) that is 1.0–1.5 G records at 30 minutes and
  2.0–3.0 G at 60: the 2.9 G of the cap are enough up to ~60 minutes; an exit with the highest measured ratio (0.15) would
  fill it towards 35 minutes (`archivio_pieno`: an attempt not closed, one goes to the next threshold).
- **Peak.** The rest (database pages, team) reached 50–59 GB in the long runs at 28 cores (37222, 37233);
  note §7.5 indicates `--mib-archivio 81920` as the maximum that keeps a team of 28 under 200 GB with the 48 GiB
  table: 76 GiB leave ~5 GB more. A 200 GB PBS job has one long team at a time: declared 190 ≤
  195. Two jobs (guide, helper) = 2 teams of 26, one per socket, each with its memory on its own NUMA
  node (251 GB per socket).
- **Admission:** 13 + 13 (190 GB, 26 cores) yes; 26 alone (190 GB, 26 cores) yes; 13 + 26 no (cores and memory): in the
  mixed phase the team of 26 waits.
- **Not measured:** the peak of a team of 26 with the worker of `58efde4` at 30–60 minutes. The declared one is an estimate
  from the 28-core runs of the previous worker; `aperte.tsv` (`picco_rss_gb`) will give it from the first attempts. With
  the automatic stop, a peak beyond 1.25 × 190 would not fire before the limit of the job (200 GB): if the first
  attempt of 26 exceeds ~185 GB, `archivio2p` must be lowered (for example 65536).

### 29.4 Tests

**Local** (`campagna/tests/test_soglie.py`, class `Disposizione`):
- `test_guida_e_aiutante_su_socket_diversi`: on a topology like cpu03 (2 sockets × 28 cores × 2 threads, alternating
  sockets), guide `--socket 0` and helper `--socket 1`: every lane of every size (13, 26) inside the socket of its
  job, the lane of 26 = the socket minus the 2 of the reserve, no core in common between guide and helper;
- `test_una_ricerca_per_lavoro_mai_sullo_stesso_socket`: the defect of §29.1 in the old layout (half of the two
  sockets per job): with one search per job the guide goes on socket 0 and the helper on 1 (on the previous code
  both on socket 0);
- `test_fase_mista_mai_due_squadre_sullo_stesso_core`: with sizes 13 and 26, a 26 does not start if a 13 is alive, two 13s
  do not touch; 2 000 random starts and exits never give a core twice nor touch the reserve;
- `test_fase_mista_sui_processi`: on this machine (`--core-lavoro 4 --socket 0`: two lanes of 1 core, one of 2) two
  jobs at the first threshold and the one at the second threshold (2 cores) in the same round: from the `Cpus_allowed_list` read from the
  processes, no pair of jobs alive together on the same cores, the 2-core job has its 2 cores, everything closes,
  single certificate `VALIDO`.

**Quick suite** (WSL): **72 green** (10 + 20 + 13 + 20 + 9).

**On the cluster: 37426** (`campagna/cluster/prova_socket.sh`, label `provasocket`, cpu02 empty, 28 cores, 200 GB, code
of `8f58972` on top of `58efde4`: `dama_solver_par 19896a8d…` compiled from the sources, unmodified verifier
`289fd71a…`). Fan C028, threshold order 0.5 / 1.5 minutes, guide `--core-lavoro 14 --socket 0`, helper
`--core-lavoro 14 --socket 1`, sizes 6 / 12 / 12 cores (the shape of 13 / 26 / 26 on half a node), SIGTERM to the first
helper in the middle of a job and a new helper:
- lanes read by the guide: `6:0,4,8,12,10,6 | 6:2,16,20,24,26,22 | 12:` the two together, reserve `18,14` (all even
  CPUs = socket 0 on cpu02); helper: the same with odd CPUs (socket 1), reserve `19,15`;
- **15 teams** (8 of 6 cores, 7 of 12), from the `Cpus_allowed_list` read from `/proc/<pid>/status` after every launch and
  compared with `affinita.txt` of every folder (`disposizione.json`): **guide only on socket 0, helpers only on
  socket 1, no pair of teams alive together on the same cores, every team with exactly its own cores**;
- all 7 exits of the second stage stopped at the first threshold (6 cores, 30 s) and closed at the second (12 cores, 15–68 s);
- SIGTERM to the helper in the middle of a job: «lavoro fermato …, presa tolta», redone by the new helper; no folder
  started twice without an interruption, no claim left, exit codes of the helpers 0; no `GUARDIA`, no
  `ARRESTO`;
- **single certificate `VALIDO`** from the unmodified verifier: 70 exits (63 single job, 7 parallel), 71 files,
  1.15 GB; final check 127.8 s, 6.3 GiB.
- Not hit on the cluster: the mixed phase inside a job (the teams of 12 started after the exit of those of 6,
  because in a round an exit is tried once): it is covered by the local tests.

### 29.5 Procedure for applying it to the live campaign (run by the coordinator)

From Git Bash in the root of the `sol/campagna` copy (commit of this section).

1. **Checks:** `git log --oneline -1`; `grep -c $'\r' campagna/cluster/*_bianco*.sh` (all 0);
   `ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"`.
2. **Stop guide and helper:** `ssh -o BatchMode=yes <cluster> "bash -lc 'qdel 37400 37398'"`. Then
   `ssh -o BatchMode=yes <cluster> "ls /scratch_cpu03/<user>/dama/campagna/campagna2/W/aiuto/unita | wc -l"` must give 0
   (the helper at SIGTERM removes its claims; if something remains, report, do not delete by hand).
   **What is lost:** the attempts in flight (30 or 60 minutes, 13 cores): they restart from zero, at the **same threshold**,
   with the new size (26 cores); at most 60 minutes of a team of 13 for each (2–4 attempts). Nothing accepted
   is lost: a `NON_PERDE` already written is collected at the resumption, an interrupted verification is redone.
3. **Dry run** (copy of the small files; the live state is only read):
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/socket_bianco_secco.sh campagna`.
   In `_cluster/configura/<id>/`: `job.log` ends with «stato vivo non toccato»; `configura.txt` has `core2p:
   13,13,13 -> 13,26,26`, `archivio2p: … -> 20480,77824,77824`, `picco2p_gb: … -> 105,190,190` (plus any keys
   left different) and the line `CONFIG … -> …`; `prova_a_secco.txt` shows, for guide (socket 0, even CPUs on cpu03) and
   helper (socket 1, odd CPUs), two lanes of 13, one of 26 and 2 reserve cores, and the command lines with
   `--threads 26 --mib-archivio 77824` for attempts 2 and 3.
4. **Apply:** the same with `campagna/cluster/socket_bianco_vero.sh`. To check: `configura.txt` equal to that
   of point 3; in the last line of `registro.log` the `CONFIG` line.
5. **Relaunch** (the launch scripts now pass `--socket 0` to the guide and `--socket 1` to the helper):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
       solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 campagna/cluster/aiutante_bianco.sh \
       solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
   ```
6. **After 10 minutes** (`sol_ritira.sh` of the two jobs): in the guide's `lanci.log` the line `affinita' della guida:` with
   the 28 even CPUs 0–54, the line `corsie del secondo stadio: 13:… | 13:… | 26:…; riserva 52,54`, and lines `parallelo
   avvio … core 26 … cpu <26 CPU pari>`; in `lanci-aiutante-<id>.log` the same with odd CPUs; `vivi_insieme.txt`: at
   most 1 team of 26 per job (or 2 of 13); `nodo.txt`: load around 54, free memory above 15 GB. At the first
   attempt of 26 closed or stopped: `picco_rss_gb` in `aperte.tsv` (or `memoria_picco_rss` of the folder) under 185 GB;
   if higher, stop and lower `archivio2p` with `configura` (§29.3).

### 29.6 Retrying on a whole socket the exits beyond 60 minutes

The user authorized retrying them with the new code; the automatic change of the move of X stays forbidden. When the
guide finishes with «USCITE APERTE OLTRE L'ULTIMA SOGLIA» (`aperte.txt`): guide and helper have already finished or are stopped
as at point 2 of §29.5; then `oltre_bianco_secco.sh` (dry run: `configura.txt` with `soglie: 15,30,60 ->
15,30,60,90`, `aperte.txt` with the exits that have `prossima soglia 90 min`) and `oltre_bianco_vero.sh`, with the same
command `sol_job.sh configura 2 15 8 … campagna` on node cpu03, and the relaunch of point 5. Every exit beyond 60
minutes receives a 90-minute attempt at the 26-core size (the last size holds beyond the list), from zero: about
2.3 times the work of the 60-minute attempt at 13 cores. The exits still due at 30 or 60 minutes follow the same
list (they too will have 90 if they fail at 60). With 76 GiB of archive a 90-minute attempt can stop because of
`archivio_pieno` on the exits with many records per expansion: it shows in `aperte.tsv`.

### 29.7 Not done, and uncertainties

- The peak of a team of 26 at 30–60 minutes with the worker of `58efde4` is not measured (§29.3): the first attempt
  on the campaign gives it.
- The cluster test uses half a node (14 cores per job, sizes 6/12/12): the same shape as 13/26/26 on a whole
  node, not the same scale.
- The teams of 13 of the first threshold now sit two on the same socket (9.9 M/s in all against 2 × 6.0 on different
  sockets, measurement by the colleague): for the exits left at the first threshold (none today) it costs about 18 %.

## 30. Short attempts repeated at the same threshold, expansion cap, large table (20 November)

State at the start: §29 applied by the coordinator (`core2p 13,26,26`, guide 37434, helper 37435); the 60-minute attempts
at 26 cores closed 8 exits out of 10 (peak 140–143 GB); the guide finished at 08:37 with «USCITE APERTE OLTRE
L'ULTIMA SOGLIA: 2», 2 095 certified out of 2 097.

**Why.** The outcome of an attempt depends a lot on the run: the first of the two open ones
(`W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14`, open in the campaign after 27 G expansions in 60 minutes) closed at
4.45 G in an independent measurement run, verified; SAB_21_22_178 closes at 3.2–4.9 G in about one run out of three and
otherwise stays open beyond 16–23 G. With such a tail several short independent attempts beat one long attempt;
a larger table helps the closures within a fixed cap (5 out of 14 with 160 GiB against 1 out of 14 with 48 GiB at 6 G).

### 30.1 What changes

- **`ripetizioni`** (CONFIG, aligned with `soglie`; empty = 1 per threshold): threshold i is tried up to `ripetizioni[i]`
  times, each time from zero, with size i. `soglie` no longer has to grow: `soglie 15,30,60,15` with `ripetizioni
  1,1,1,6` means, after the 60 minutes, up to 6 attempts of 15 minutes with the fourth size.
- **The point of an exit in the plan** (`soglia.passo`) is counted from its `CORSA2` lines (an attempt that reached the
  threshold without closing), in order: a line below the threshold that the plan expects there (old history) does not make it
  advance. An attempt **killed without an outcome** does not write `CORSA2`: **it does not consume a repetition** and is redone the same.
  For a state in which every threshold has been tried once, in order (the campaign), the count coincides with the rule of
  §28. The exit goes **beyond threshold only after the last repetition of the last threshold**.
- **Size by place in the plan, not by minutes** (the same duration can come back with another size): the guide computes it
  from the ledger and writes it in the helper's queue (fifth field of `aiuto/coda.txt`; a four-field queue is still
  read as before). `taglia.txt` and the line `parallelo avvio … taglia N` record it; every attempt has its own folder
  (`-t<k>`), its own `PARALLELO`, `ESITO P`, `CORSA2` line and its own line in `aperte.tsv`.
- **`espansioni2p`** (CONFIG, one value per size, 0 or empty = no cap): expansion cap in addition to the time
  cap. The guide puts `--max-espansioni <tetto>` in place of that of `opzioni2p` and **`--resoconto finale`** in place
  of `leggero`: with `leggero`, an exhausted expansion budget makes the worker write the light report, which
  pours the team's compact archive into the serial archive (`parallel.cpp`: about 149 B per record instead of
  26; at 8 G expansions ~0.8 G records = ~120 GB more). With `finale` the archive stays compact and the attempt ends
  `IGNOTO budget_espansioni` (an attempt not closed like the others). The sizes without a cap do not change.
- `prova_a_secco.py` shows every threshold with size, repetitions, `--max-espansioni` and `--resoconto`.

### 30.2 Size of the retries

Fourth size, for the retries after the 60 minutes: **26 cores on one socket, 15 minutes or 8 G expansions** (at ~9.3 M/s the
two things arrive together), **table 96 GiB** (103 GB), archive 32 GiB (1.23 G records at the 28 B budget; at 8 G
expansions 0.5–1.2 G records), declared peak **175 GB**.

- Estimate: table 103 GB + archive at 8 G expansions 13–31 GB (21–26 B per record allocated) + rest of the process at 26
  cores. The long runs of the campaign (140–143 GB with a 48 GiB table after 27–30 G) give 88–91 GB beyond the table, but
  of these a good part is archive (2.5–3 G records); at 8 G the rest proper (database pages, team) was 29–45
  GB in the measured runs (§28.4). Expected total 150–180 GB.
- 112 GiB of table (120 GB) would bring the worst case to ~195 GB: too close to the 200 GB of the job. 96 GiB leaves
  the margin. One team per job (guide on socket 0, helper on 1): the table sits on the team's socket
  (about 250 GB per socket).
- Measurement (37445, §30.3): the open exit closed in 748 s at 6.29 G with peak 154.6 GB; at 8 G ~161, at full archive ~167.

### 30.3 Tests

**Local** (`campagna/tests/test_soglie.py`, class `Ripetizioni`; quick suite **80 green**: 10 + 20 + 13 + 20 + 17):
- `test_piano_e_passo`: the plan `15,30,60,15` × `1,1,1,6`; the step from the `CORSA2` lines (a second old line at 15 does not
  count; the sixth repetition is still due after five; beyond threshold only after the sixth); without `ripetizioni` one per
  threshold; a list of the wrong length is refused;
- `test_tetto_di_espansioni`: the size with the cap has a single `--max-espansioni 8000000000` and `--resoconto finale`; the one
  without a cap stays as it is;
- `test_ripetizioni_alla_stessa_soglia`: thresholds 1 s and 2 s × 3; one exit fails at the first and at the first two repetitions
  and closes at the third; another fails all 4 attempts and only then is beyond threshold; every attempt with its own
  size, its own folder and its own line in `aperte.tsv`;
- `test_ripetizione_interrotta_non_conta`: SIGTERM to the guide's group during the first repetition: no `CORSA2`,
  no `ARRESTO`; at the resumption the same repetition restarts from zero and closes; single certificate `VALIDO`.

**On the cluster: 37445** (`campagna/cluster/prova_riprove.sh`, label `provariprove`, cpu02 empty, 28 cores, 200 GB,
code `3b43a4e`: `dama_solver_par 2fe82cd6…` compiled from the sources, unmodified verifier `289fd71a…`).
- **Path:** fan C028, guide on socket 0 and helper on 1 (14 cores each, sizes 6 / 12 / 12), thresholds
  `0.5,0.5` with `ripetizioni 1,3` and cap `espansioni2p 0,150000000,0` on the second size; SIGTERM to the first helper
  in the middle of a job («lavoro fermato …, presa tolta», redone). Of the 7 at the second stage none closed at the first
  attempt (6 cores, 30 s); 1 closed at the first attempt of the second size, **3 at the second repetition** (after
  a failure at the same size and the same threshold: short independent attempts that close), **3 went
  beyond threshold only after the fourth attempt** (`aperte-prima.tsv`: 19 lines, reasons
  `budget_tempo` and **`budget_espansioni`**: the expansion cap with the real worker and `--resoconto finale`).
  Then `configura --imposta soglie=0.5,0.5,20 --imposta ripetizioni=1,3,1` (`CONFIG` line; the old helper exited
  by itself): the 3 closed at the fifth attempt (27–83 s). Layout from the processes: 27 teams, guide only on socket
  0, helpers only on 1, no core in common (`disposizione.json` without errors); no folder started twice
  without an interruption, no claim left, exit codes of the helpers 0, no `GUARDIA` nor `ARRESTO`. **Single
  certificate `VALIDO`** from the unmodified verifier: 70 exits, 71 files, 1.18 GB; final check 130.5 s, 6.6 GiB.
- **Measurement of the retry size** (same job, after the path): 26 cores on socket 0, table 96 GiB,
  archive 32 GiB, 900 s or 8 G expansions, `--resoconto finale`, on the open exit
  `W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14`: **NON_PERDE in 748 s at 6.29 G expansions, verified `VALIDO`**
  (unmodified dama_verify, 145 s; certificate 1.38 GB). Rate 8.8 M/s; 764 M records (0.12 per expansion), archive
  allocated 16.5 GB (22 B per record); **RSS peak 154.6 GB** (table 103.1 + archive 16.5 + rest 35.0), cgroup 163 GB.
  At 8 G expansions at the same pace: archive ~21 GB, peak ~161 GB; at full archive (1.23 G records, ~27 GB) ~167 GB.
  Declared peak **175** (the memory stop would fire at 219, beyond the job: only an anomaly). 112 GiB of
  table would bring the worst case to ~184 GB of RSS and ~195 of cgroup: too close to the 200 GB.

### 30.4 Procedure (run by the coordinator, after the user's yes)

Guide and helper have finished (no job of the campaign running). From Git Bash in the root of the copy
`sol/campagna` (commit of this section):

1. `git log --oneline -1`; `grep -c $'\r' campagna/cluster/riprove_bianco_*.sh campagna/cluster/configura_bianco_comune.sh`
   (all 0); `ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"` (no sol-campagna2 / sol-aiutante2);
   `ssh -o BatchMode=yes <cluster> "ls /scratch_cpu03/<user>/dama/campagna/campagna2/W/aiuto/unita | wc -l"` (0).
2. **Dry run:**
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/riprove_bianco_secco.sh campagna`.
   In `_cluster/configura/<id>/`: `job.log` with «stato vivo non toccato»; `configura.txt` with `soglie: 15,30,60 ->
   15,30,60,15`, `ripetizioni: (assente) -> 1,1,1,6` (or empty → 1,1,1,6), `core2p: 13,26,26 -> 13,26,26,26`,
   `tabella2p … -> 49152,49152,49152,98304`, `archivio2p … -> …,32768`, `espansioni2p … -> 0,0,0,8000000000`,
   `picco2p_gb … -> 105,190,190,175` and the `CONFIG` line; `aperte.txt`: `uscite 2097: certificate 2095 … da fare 2
   (… secondo stadio a 15 min 2) …; oltre l'ultima soglia 0` and the 2 exits with `prossima soglia 15 min`;
   `prova_a_secco.txt`: `tentativo 4 (15 min, 6 volte): --threads 26 --mib-tabella 98304 --mib-archivio 32768
   --max-secondi 900 --max-espansioni 8000000000 --resoconto finale`.
3. **Apply:** the same with `riprove_bianco_vero.sh`; `configura.txt` equal to point 2.
4. **Relaunch** (same commands as §29.5 point 5: guide `campagna_bianco.sh`, then helper `aiutante_bianco.sh`, cpu03).
   The 2 exits start together, one per job and per socket; every exit at most 6 attempts; the whole at most ~95 minutes.
5. **To check:** in `lanci.log` (guide) and `lanci-aiutante-<id>.log` the lines `parallelo avvio … core 26 … tetto
   900s … taglia 4`; in the folders `taglia.txt` = `taglia 4 core 26 tabella 98304 archivio 32768 …`; in `aperte.tsv`
   one line per attempt not closed (`motivo` `budget_tempo` or `budget_espansioni`), `picco_rss_gb` under ~180; no
   `ARRESTO`. At the end: all 2097 → `componi` and final check `VALIDO`; otherwise «USCITE APERTE OLTRE L'ULTIMA
   SOGLIA» after the 6 attempts, and one decides again (more repetitions with `configura --imposta ripetizioni=1,1,1,12`,
   which resumes from the seventh; no automatic change of move).
6. Stopping and resuming as always: a killed attempt does not consume a repetition.

### 30.5 Not done, and uncertainties

- The campaign tried the two exits with 13 and 26 cores from zero every time: the retries are independent only in the sense
  of the run (different threads and timings); the same exit with the same command line can repeat the same path. The
  colleague's measurements (one closure out of three) say that it varies enough.
- An attempt with an expansion cap records 15 minutes as its threshold even if it stopped earlier (the `CORSA2` gives
  the threshold, `aperte.tsv` the true seconds and the reason).

## 31. Towards Black: skeleton, Kingsrow attempts, launch scripts (20 November; written in English)

Branch `sol/campagna` from `76c42cb`. Nothing here is launched. The White state (`campagna2/W` on cpu03) and job 37463
are never read or written: the Black state lives in `/scratch_local/<user>/dama/campagna/campagnaB/B`.

### 31.1 The Black skeleton (§27.6 item 3)

Built on the laptop (WSL) with the White method and cost criterion (`scheletro_libro.py`, cost-optimal, closed floor
−3, H = 10¹¹, the same `--cache`, `--succ`, `--risultati`, `--popolazione` as White, only `--obiettivo B`):

```
L=_libro_carico/libro
nice -n 19 python3 -I -B campagna/scheletro_libro.py --cache $L/grafo_compatto.npz --succ $L/fuori.npz \
  --risultati $L/r36863_singoli_a.json $L/r36874_singoli_b.json --popolazione $L/uscite.tsv --obiettivo B \
  --uscita $L/scheletro_B.txt
```

- **3 912 exits** (3 726 A, 186 B), 1 228 X nodes, 1 199 opponent nodes, DP cost 5.401·10¹²: exactly the 3 912 expected
  (§27.1, SCHELETRI §1.5).
- **Hash `b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068`**; two independent builds gave the same
  file; `scheletro.controlla` reports no problem. Inputs as for White (`grafo_compatto.npz eb902ce8…`, `fuori.npz
  4dbb3968…`, `r36863 e1b9c046…`, `r36874 7866fbdf…`, `uscite.tsv 90d9c5bb…`). Built in 1.5 minutes. File in
  `_libro_carico/libro/scheletro_B.txt` (book data: never in git).
- Root = the initial position with **White (the opponent) to move**; **every exit has Black (X) to move**, so every
  exit's root admits the Kingsrow split (the driver still checks the side, §31.3).
- Only 3 of the 3 912 exits have a recorded single-job outcome with goal B in the two result files: hardness is
  unknown until stage 1.

### 31.2 The initial state (§27.6 item 4)

`_libro_carico/campagna/B` (git-ignored), CONFIG sha256 `315444639ceecf134fe3bb3848b43187eb940f7e9f75ee1a8adeda714dacc156`,
ledger = one `SCHELETRO b74dd7e7… 1` line, 3 912 `non_provata`. Created in WSL on a Linux disk and copied (as for White):

```
O1="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.FASE1)') --formato binario"
O2="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.OPZIONI2P)') --formato binario"
python3 -I -B campagna/campagna.py crea /tmp/statoB/B --scheletro _libro_carico/libro/scheletro_B.txt --opzioni1 "$O1" \
  --stadio2 parallelo --opzioni2p "$O2" --core2p 13,26 --tabella2p 49152,49152 --archivio2p 20480,40960 \
  --secondi2p 900,900 --picco2p-gb 105,150 --memoria2p-gb 195 --ripiego soglia --soglia0 15 --giri 0 --minuti-fermo2 30 \
  --ordine-ripiego soglie --soglie 15,15 --ripetizioni 1,6 --arresto-automatico 1 --disco-max-gb 800 \
  --disco-libero-min-gb 200 --memoria-libera-min-gb 15 --rimpiazzo2p 1 --kr-tentativo 2 --kr-livelli 2 --kr-linee 2,2 \
  --kr-secondi 1 --kr-attesa 600
```

Dry run (`prova_a_secco.py _libro_carico/campagna/B`): the state loads, root and goal B, 3 912 stage-1 jobs (10⁸
expansions, 4 GiB, 1 800 s, binary, `--obiettivo B`); attempt 1 = `--threads 13 --mib-tabella 49152 --mib-archivio
20480 --max-secondi 900`; attempts 2–7 = `--threads 26 --mib-tabella 49152 --mib-archivio 40960 --max-secondi 900`;
lever on, Kingsrow from attempt 2, 2 levels × 2 moves, 1 s; lanes as for White (guide socket 0, helper socket 1); two
first attempts together 190 GB ≤ 195, a Kingsrow attempt alone in its job. (Fixed on the way: `prova_a_secco.py`
reused the name `c` for a lane size and failed at its last line.)

### 31.3 The user's algorithm in the driver (`campagna/libcampagna/kingsrow.py`)

**CONFIG fields** (recorded, changeable with `configura`; the defaults are off, so the White state is unchanged):

| key | Black | meaning |
|---|---|---|
| `rimpiazzo2p` | 1 | every parallel attempt gets `DAMA_SATURA_RIMPIAZZO=1` (SATURAZIONE_TABELLA §12) |
| `kr_tentativo` | 2 | first attempt of an exit (PARALLELO lines + 1, as in the ledger) whose X moves Kingsrow chooses; 0 = never. Attempt 1 not closed = "hard"; easy exits never meet Kingsrow |
| `kr_livelli` | 2 | 1 = root only; 2 = also the second level (`DAMA_GARA_LIVELLO2`; user's decision of 20 Nov, 19:00) |
| `kr_linee` | `2,2` | moves per level (`DAMA_GARA_KR=N` at the root; the worker's level 2 takes 2) |
| `kr_secondi` | 1 | Kingsrow's time per position |
| `kr_morbide` | 1 | `DAMA_GARA_MORBIDE` (soft shares) |
| `kr_riesame` | 1000000 | `DAMA_GARA_RIESAME`, as in every measured K2 run |
| `kr_attesa` | 600 | seconds before a Kingsrow round is killed (its whole process group) |

The three caps the audit will fix are the plan of §30, already CONFIG fields: **first plain attempt cap** =
`soglie[0]` (and `espansioni2p[0]`), **Kingsrow attempt cap** = `soglie[1]` (and `espansioni2p[1]`), **number of
Kingsrow attempts** = `ripetizioni[1]`. Example: `configura B --imposta soglie=15,20 --imposta ripetizioni=1,4`.

**Where the lists are computed and kept.** In `Stadio.lancia` (guide and helper alike), after the lane is chosen and
before the team starts, on that lane's cores (one Kingsrow engine per core; the lane is idle until the team starts):

- round 1: the root's children (reference generator `ref/`, canonical text = the solver's) scored at `kr_secondi` →
  `<state>/kingsrow/<sha256(exit)[:24]>.lista`, X's best first, ties in generator order;
- round 2 (`kr_livelli 2`): under each of the first n root moves, the X node Kingsrow expects (forced moves played out;
  each reply of the opponent's first real choice followed through its forced moves to an X position with two or more
  moves; the reply whose X position is worst for X) → `<id>.livello2-n<n>` (`node <X node> <root move>` then its
  moves). This is the placement of `tools/gara/livello2.py` (opus/gara-satura `a6eae39`): checked equal on 6 real Black
  exits (same positions to score, same file; 13–164 positions per exit in round 2);
- both rounds are computed **once per exit** and reused by every later attempt, guide or helper (with 6 Kingsrow
  attempts Kingsrow runs once); a failed round is tried again at the next attempt;
- the time is logged and is **not** taken from the attempt's cap: `--max-secondi` is the worker's own clock, started
  after the lists exist. Estimate from 37476 (80 calls on 8 engines in about 60 s): round 1 a few seconds, round 2 (up
  to ~160 positions on 13–26 engines) 10–20 s, plus the Wine start. **Not measured on the cluster** (§31.6). During the
  rounds the guide's loop waits (running workers and the background check go on); a stop (SIGTERM) kills the Kingsrow
  group at once.

**Worker environment** (only what CONFIG asks; inherited `DAMA_GARA_*` / `DAMA_SATURA_RIMPIAZZO` are removed):
`DAMA_SATURA_RIMPIAZZO=1`; for a Kingsrow attempt also `DAMA_GARA_DIVISA=1 DAMA_GARA_KR=n DAMA_GARA_MORBIDE=1
DAMA_GARA_RIESAME=1000000 DAMA_GARA_ELENCO=<.lista>` and `DAMA_GARA_LIVELLO2=<.livello2-n2>` (GARA_MOSSE_X §5b). Each
attempt folder keeps `ambiente.txt` (the variables it got).

**Logged**: one line `kingsrow <exit> tentativo <k>: …` in `lanci.log` (or the helper's log) before `parallelo avvio`:
rounds computed or reused, positions and seconds, lines used out of the moves, the first n moves, level-2 nodes; or the
reason for the plain worker.

**Cases** (never a stop): single root move → with level 1 the plain worker (no split); with level 2 `KR=1` (the leader
alone at the root) and the level-2 node still gets its line (§5b). Fewer moves than N → `KR` = number of moves, logged.
Opponent to move at the root, team under 4 cores, no Kingsrow command → plain worker, logged. Kingsrow fails, exceeds
`kr_attesa` or leaves a position without a score → plain worker (with the lever), logged `RIPIEGO sul lavoratore
semplice: <reason>`. A failed round 2 alone → root split without level 2, logged.

**Git.** Kingsrow outputs exist only in the state folder (`kingsrow/`), the job's scratch and `OUT` (`_cluster/`,
ignored); the initial and sample states are under `_libro_carico/` (ignored).

### 31.4 Caps of the Kingsrow attempts

Measured (gara-satura, 48 GiB, 28 cores, soft K2, 12 G cap): **15/15 closed in 7.5–18 minutes (2.5–7.3 G)** where the
current code mostly stays open at 12 G; K2 soft closed **6 of 7 within 15 minutes (451–902 s)** on three hard exits.

- **The user's prior** (in the initial state, pending the audit): first plain attempt 15 minutes at 13 cores, then up to
  6 Kingsrow attempts of 15 minutes at 26 cores (`soglie 15,15`, `ripetizioni 1,6`).
- **Proposal: Kingsrow attempts of 20 minutes, up to 4** (`soglie 15,20`, `ripetizioni 1,4`; about the same total per
  exit). Why: the slowest measured close (18 minutes on 28 cores) is about 19.5 minutes on a 26-core team; a 15-minute
  cap cuts the tail measured in those very runs, and a cut attempt restarts from zero. 20 minutes ≈ 11 G at ~9 M exp/s,
  1.5 times the most expensive measured close (7.3 G). Repetition still covers the run-to-run spread (§30).
- **Memory of a Kingsrow attempt**: 48 GiB table (51.5 GB) + archive ≤ 40 GiB (1.5 G records: at 0.12 records per
  expansion ~12 G expansions, beyond 20 minutes) + rest 35–45 GB: declared 150 GB, one per job. For caps of 25 minutes or
  more raise `archivio2p` to 49152 and `picco2p_gb` to 160.

### 31.5 Launch scripts (§27.6 item 5)

- `campagna/cluster/campagna_nero.sh` (guide, socket 0) and `aiutante_nero.sh` (helper, socket 1): the White scripts
  with state `B`, folder `campagnaB`, reconstructor `--obiettivo B`, final check `NON_PERDE B` from the state's own root
  (read from CONFIG), Kingsrow prepared once per job (`kingsrow_nero.sh`) and passed as `--kr-comando`. A job whose CONFIG
  asks for the lever or Kingsrow **refuses to start** if `dama_solver_par` does not contain the variable names (a worker
  without opus/gara-satura would ignore them silently). Path-test knobs (`ARCHIVIO` = the test folder only, `STATO0`,
  `BIN_PRONTI`, `CORE_LAVORO`, `ATTESA_FINE`, `CHI`, `OSSERVA_S`) default to the production values. No CR in any.
- `kingsrow_nero.sh`: engine hashes, host compiled in the image, Wine prefix, `valida`, then a scoring wrapper
  (`campagna/strumenti/kr_punteggi.py`: the steps of `tools/gara/kr_valuta.py` on `tools/ordine_mosse`) tried on one
  position before it is published. Any failure: `KR_COMANDO` empty, reason in `OUT/kingsrow.txt`; the campaign goes on
  with plain workers for the Kingsrow attempts. `KR_SPENTO=1` skips it.

### 31.6 Tests

**Local** (`campagna/tests/test_nero.py`; real draughts positions without database, root `W:W30:B5,6` with White to
move, exits with Black to move; fake parallel worker that records its environment, fake Kingsrow, real serial worker
and real unmodified checker):
- `test_radice_avversaria_leva_e_kingsrow`: one exit closes at attempt 1, one at the first Kingsrow attempt, one at the
  second; the lever on every attempt, Kingsrow only from attempt 2, lists ordered for Black, Kingsrow called once per
  hard exit and never for the easy one, an inherited `DAMA_GARA_KR` does not reach the worker; single certificate
  `VALIDO` from the opponent's root (`tutte <root>`), re-checked by hand with `--richiesta NON_PERDE B`;
- `test_due_livelli`: two rounds with the expected positions, the level-2 file equal to the placement rule, both
  cached (a second Kingsrow attempt does not call Kingsrow);
- `test_kingsrow_che_fallisce_non_ferma`: Kingsrow fails / exceeds `kr_attesa` (killed, nothing left) / misses a score:
  plain worker, logged, no stop, `VALIDO`;
- `test_senza_comando_e_kr_spento`, `Ambiente.test_casi`: no command, opponent root, single move, team of 3, fewer moves
  than lines, everything off.

**Quick net** (WSL): **85 green** (10 + 20 + 13 + 20 + 17 + 5).

**Cluster path test: NOT RUN.** `campagna/cluster/prova_nero.sh` (one bounded job: the real `campagna_nero.sh` and
`aiutante_nero.sh` on a 14-exit Black sample under the opponent node
`W:W17,19,23,24,25,26,27,28,29,31,32:B1,2,3,4,6,7,8,10,11,16,18`, state `_libro_carico/campagna/provanero`, CONFIG
`9c5e6e62…`; stage 1 at 2·10⁷, a 0.5-minute plain attempt with the lever at 6 cores, up to 3 Kingsrow attempts of 5
minutes at 12 cores with both levels, helper, SIGTERM to the guide's group 30 s after the first Kingsrow attempt and
resume with the same command, composition and final check from the opponent's root) was staged with the solver of
opus/gara-satura `a6eae393effba4d0381265a8cb08e70d6415603b`. The upload failed on 20 November around 19:30 (about
2 KB/s, then `Connection timed out`): no job was submitted. Command, from a copy of this branch whose `solver/` is the
one of `a6eae39` (or of `main` after the merge):

```
SOL_FULLDB=1 SOL_HOST=<empty full-database node> scripts/cluster/sol_job.sh provanero 28 120 200 \
    campagna/cluster/prova_nero.sh solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
```

(`_libro_carico` needs only `campagna/provanero` there.) To be read: in `stato/lanci.log` and the helper's log the
`kingsrow … tentativo 2: radice: … secondo livello: …` lines with their seconds (the time of the two rounds); each
attempt's `ambiente.txt`; no internal error in the attempts' `stderr` (child texts matched); `INTERROTTO` and no
`ARRESTO` after the SIGTERM; `guida2/job.log` ending with `VALIDO`.

### 31.7 Node, disk and memory plan

- **Node**: one with the full database and no other job, **not cpu03** (White state, job 37463): cpu04 or cpu05; guide
  (socket 0) and helper (socket 1), two jobs of 28 cores and 200 GB each.
- **Memory**: per job either two first attempts of 13 cores (190 GB declared) or one Kingsrow attempt of 26 cores
  (150 GB); node 2 × 195 = 390 GB of 503.
- **Disk** (state on the node's local disk, 8.7 TB): White's composition was 2 098 certificates, 134.8 GB. Black, scaled
  by exits (× 1.87) up to by hard exits (≈ 1 171 against ≈ 500, × 2.3): **pool 250–320 GB**; attempt folders with
  compressed `parallel.tsv` 100–300 GB; Kingsrow files a few MB. `disco_max_gb 800` (pool and parked states),
  `disco_libero_min_gb 200`.
- **Final check**: White 4 h 27 min and about 145 GB of peak for 134.8 GB. Black, if linear: **9–11 hours** (fits 1 800
  minutes) and **270–345 GB of peak: more than a 200 GB job.** Open: what the 145 GB is (file pages of the binary leaves
  counted in RSS and reclaimable, or the checker's own memory). If it is the checker's own, the single Black certificate
  does not fit a normal job and needs a decision (more memory for that job, or a measurement first).

### 31.8 Launch and resume (after the merge of opus/gara-satura, the audit and the user's go)

From Git Bash at the root of `sol/campagna` with the merged solver:

```
grep -c $'\r' campagna/cluster/campagna_nero.sh campagna/cluster/aiutante_nero.sh campagna/cluster/kingsrow_nero.sh   # all 0
ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -a | grep <user>'"
# only if the audit changes the caps (WSL, on the laptop state, before the first launch):
python3 -I -B campagna/campagna.py configura _libro_carico/campagna/B --imposta soglie=15,20 --imposta ripetizioni=1,4
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh campagnab 28 1800 200 campagna/cluster/campagna_nero.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh aiutanteb 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
scripts/cluster/sol_ritira.sh campagnab <id>; scripts/cluster/sol_ritira.sh aiutanteb <id>
```

After 10 minutes: «Kingsrow pronto» in `kingsrow.txt` of both OUTs; «con aiutante» in the guide's `job.log`; stage-1
lines in `lanci.log`. **Resume**: `qdel` at any time, then the same two commands on the same node (lists already computed
are reused; an attempt killed in flight restarts at the same place without consuming a repetition). After an automatic
stop: read `ARRESTO.txt`, decide, delete `$ARCHIVIO/B/ARRESTO.txt`, relaunch. Exits open after the last attempt are
listed and the coordinator decides (`configura`, or `cambia-mossa` with the reconstructor of `campagna_nero.sh`): no
automatic move change.

### 31.9 The §27.6 list

1. White certified and composed `VALIDO` (coordinator); its independent check 37463 still running. 2. White numbers:
composition size, check time and memory from the coordinator (§31.7); attempts per exit not re-analysed here. 3. Done
(§31.1). 4. Done (§31.2). 5. Done (§31.5). 6. Worker of opus/gara-satura under the coordinator's net and merge; the
cluster path test with the Black CONFIG shape **not run** (§31.6). 7. Black sample prepared, **not run**; the caps come
from the gara-satura measurements and the audit. 8. The order `soglie` makes no move change; the reconstructor with
`--obiettivo B` is called only by an explicit `cambia-mossa` (not exercised for B). 9. Helper used on White (§26, §29).
10. `soglia_max`: superseded by `soglie` / `ripetizioni` (bounded by construction). 11. §31.7, final-check memory open.
12. User's go: pending, after the audit.

### 31.10 Not done, uncertain

- The cluster path test (§31.6), hence: Kingsrow's preparation and rounds timed on a node, the children's text form
  accepted by the real worker on Black exits, the helper running Kingsrow attempts, stop and resume during Kingsrow.
- The final check's memory for a 250–320 GB package (§31.7).
- During a Kingsrow round the guide collects nothing (bounded by `kr_attesa`).
- The level-2 interface is the one of `a6eae39`; a later change of `DAMA_GARA_LIVELLO2` must be mirrored in
  `kingsrow.py` (`candidati_livello2`, `scegli_livello2`).

## 32. Audit changes for Black (20 November, user's approval; written in English)

Source: the campaign audit (`opus/raggi-x` `3efcc64`, `docs/RAGGI_X_CAMPAGNA.md` §4 defects D2, D3, D4, D11, §6). All in
the campaign tools; `verify/` untouched.

### 32.1 Proof pool checked once per PBS job (D3)

`Campagna.assicura_prove` (called at the start of stage 1 and stage 2 of every `esegui`) hashed every file of every
proved closure at every round: on White the guide's start grew from 66 to 578 s with the pool (90 core-h idle). Now the
closures checked by a PBS job are listed in `<state>/prove_controllate.json` with the job's `PBS_JOBID`; a later round
of the same job checks only closures not in the list (proofs added since), a new job checks everything again. A file
entering the pool is hashed when it is added (`Pozzo.aggiungi`, unchanged). Outside PBS (laptop) every call checks
everything, as before. `lanci.log`: `prove: N chiusure controllate ora in S s, M gia' controllate da questo lavoro`.
What is given up: a pool file corrupted on disk between two rounds of the same job is noticed by the next job (or by
the final composition, which hashes the whole closure again), not by the next round.

### 32.2 Helper end wait 300 s (D4)

`aiutante_nero.sh` passes `--attesa-fine 300` (was 3 600): the helper ends 5 minutes after the guide's end mark (White:
86 core-h of helper waiting for an hour). `ATTESA_FINE` overrides.

### 32.3 Composition and ONE final check, in a small job of its own (D2)

White's launch script ran `componi` (which itself runs the unmodified verifier on the exported closure: VALIDO,
16 045 s) and then the identical check again, each on one core of a 28-core job.

**Can the final check be split soundly into parts checked in parallel by the unmodified verifier? No.**
- What would be sound mathematically: for NON_PERDE certificates joint validity is compositional (CERTIFICATI §4.3: the
  union U of the N(C) is closed if every record of every certificate is locally valid with "covered" = in U). If each
  exit's closure K_u is jointly valid on its own and the skeleton certificate's records are locally valid with each exit
  covered by its referenced certificate, the union is closed: the same guarantee as the monolithic check, under the
  same database premise. The campaign already has the first half: every exit closure was checked `VALIDO` once, by the
  unmodified verifier, when collected.
- What the unmodified verifier cannot do: check the skeleton certificate **alone**, taking its references as premises.
  A `cert` check always re-checks the whole closure of its principal (§4.5: "nella verifica completa il certificato del
  lemma si ricontrolla per intero"); the incremental mode `--registro` and the open-obligation mode `--aperti`, which
  would allow it, are not implemented (`verify/README.md`: exit 2, "non implementato") and the incremental mode is, by
  CERTIFICATI §4.6, not accepted for the final proof; `cert` has no internal parallelism (`--thread` belongs to
  `scansione`). Sub-compositions do not help: checking the root re-checks every sub-composition's closure in the same
  process.
- So a parallel split needs either a verifier change or new code that checks the top certificate against the exits'
  headers, i.e. new code in the trust path. Neither is allowed. **The final check stays one process of the unmodified
  verifier, run once.**

**What changes.** `campagna_nero.sh` no longer composes; when every exit is certified it prints «TUTTE LE USCITE
CERTIFICATE: lanciare campagna/cluster/componi_nero.sh». `campagna/cluster/componi_nero.sh` (2 cores, on the node of
the state, guide and helper finished) runs `campagna.py componi` once under `/usr/bin/time -v`: the composition, the
export of its closure (hard links) to `$ARCHIVIO/finale` and the single check `dama_verify cert --richiesta NON_PERDE B
<root> --db kingsrow2 <db> --pacchetto <finale> <principal>`; the verdict goes to the ledger (`COMPOSIZIONE`) and
`verifica_finale.log`; memory is sampled every 30 s (`memoria.tsv`). No second check.

**Cost.** White: 134.8 GB in 16 045 s (8.4 MB/s), peak about 145 GB, one core. Black, scaled (250–320 GB): 8.3–10.6 h
and, if the peak scales with the package, 270–345 GB: above 200 GB, so `scripts/cluster/sol_grande.sh` (up to 440 GB,
arriving with the merge of opus/gara-satura; one such job in the project, on an empty node):

```
SOL_FULLDB=1 SOL_HOST=<node of the Black state> scripts/cluster/sol_grande.sh componib 2 1800 440 \
    campagna/cluster/componi_nero.sh verify egdb_raw core campagna scripts docs
```

Whether the 145 GB is the checker's own memory or file pages of the mapped binary leaves (reclaimable) is not known;
`memoria.tsv` of the first run will say (RSS and cgroup).

### 32.4 Stage 1: process count and limit as CONFIG (D, audit §2.4)

- `processi1` (CONFIG, default 24): stage-1 jobs at once when `esegui` gets no `--processi`; the Black launch script
  gives none. `budget1` (already CONFIG) is the limit. The Black initial state keeps the current defaults
  (`processi1 24`, `budget1 1e8`); the audit proposes 26 and 2·10⁸, to be set with `configura` after the measurement.
- Measurement prepared: `campagna/cluster/misura_fase1_nero.sh` (52 Black exits with 24 pieces, `budget1 2e8`,
  `processi1 26`, the campaign's own stage 1; RSS sum, cgroup and free memory every 5 s; stopped at 190 GB of cgroup).

### 32.5 `riassunto.txt`

The line `espansioni E secondi S` added one-core seconds (stage 1, manager) to team wall seconds (D11). Now `espansioni
E secondi_un_core S1 secondi_squadre S2 core_ore_squadre H` (H = cores × wall seconds of the PARALLELO lines / 3600).

### 32.6 Stop during Kingsrow

A stop request (SIGTERM, as a qdel) arriving while a Kingsrow round runs kills the scorer's process group at once; the
attempt is then **not launched** («fermata prima dell'avvio … nulla lanciato»), its folder removed, the claim released,
and the restart computes the list again. Local test `test_fermata_durante_kingsrow_e_ripresa`.

### 32.7 Tests

Local: `test_nero.py` 7 (new: `test_fermata_durante_kingsrow_e_ripresa`, `test_prove_una_volta_per_lavoro`); quick net in
§32.8. Cluster: §32.8.

## 33. Kingsrow from the first slow attempt: lists prepared in the background (20 November; written in English)

User's decision (20 Nov): Kingsrow enters at the **first** slow attempt (`kr_tentativo 1`; still 13 cores, 15 minutes,
two teams per socket; later attempts 26 cores). Not yet applied to the Black state (`kr_tentativo 2` there): a
measurement of Kingsrow at 13 cores comes first; `kr_tentativo` and the cores per attempt are CONFIG values.

**Problem.** Every exit leaving stage 1 (≈ 1 000 of 3 912) then pays the two Kingsrow rounds, and up to four first
attempts per node start together. With the rounds run inside `lancia` the driver's loop waited for each round (no
results collected, no other launch) — on a node with two drivers and four lanes the rounds would have queued.

**Solution** (`parallelo.Stadio`, `kingsrow.da_preparare` / `prepara`):
- when an attempt needs Kingsrow lists that are not on disk, `lancia` reserves the attempt's lane (it counts for
  admission and lane choice like a live team: same cores, same declared peak), starts a **thread** that runs the two
  rounds on that lane's cores (one engine per core), logs `kingsrow <exit> tentativo <k>: preparazione delle liste
  avviata (corsia N)` and returns at once;
- the driver's loop goes on (results, checks, other launches, other preparations: each on its own lane);
- `avanza_preparazioni` (at every pass of the loop, guide and helper) starts the team of every finished preparation:
  `kingsrow … preparazione riuscita|NON riuscita in S s: <rounds and their seconds>`, then the usual line with the lists
  used, or the plain worker with the reason; Kingsrow is never called again at the start;
- a stop (SIGTERM) kills the scorer's group at once; the stopping driver waits for its preparation threads, removes their
  folders, releases their claims, launches nothing (`fermata durante la preparazione di Kingsrow … nulla lanciato`); the
  restart prepares again;
- lists already on disk (a later attempt of the same exit, or computed by the other driver) are used directly, without a
  thread.

Cost: the lane is idle during the rounds (measured on the node, §34: round 1 4–6 s, round 2 5–12 s, plus Wine start),
about 15–20 s per hard exit, once per exit; nothing else waits. The White-sized node runs four rounds at once on four
lanes.

Tests: `test_preparazioni_insieme` (two preparations overlap, both start before either ends, both exits close, `VALIDO`),
`test_fermata_durante_kingsrow_e_ripresa` (now through the background path), the others of `test_nero.py` unchanged.

## 34. Path tests on the cluster, Black parameters, twins switch, two-node design (20 November; written in English)

### 34.1 Path tests (`campagna/cluster/prova_nero.sh`, 14-exit Black sample under an opponent node)

| job | node | solver | what it showed |
|---|---|---|---|
| 37529, 37530 | cpu05 | a6eae39 | build failures: `docs/` not staged; then `dama_solver` (serial) did not compile at a6eae39 (fixed in beccf12) |
| **37533** | cpu05 | **beccf12** | stage 1 (8 of 14 closed), plain first attempts with the lever (6 cores, 30 s), **3 Kingsrow attempts, all NON_PERDE** (two by the guide, one by the helper; one exit with a single root move: `KR=1` + level 2); **the real worker accepted every Black child text** (no internal error); composition `VALIDO` from the opponent's root (38.9 s, 4.4 GB). The stop was not valid: `timeout` gives the guide's Python its own process group, so a SIGTERM to the script's group missed it (a test-harness defect; a qdel ends every process of the job) |
| 37536 | cpu05 (shared) | beccf12 | the stop hit the Kingsrow **setup** of the launch script (the scorer's trial call), not a round; resume worked; then the guard stopped the guide: node load 57 > 4 × 14 (the test gives each driver 14 cores; the node was shared with another 28-core job) |
| **37549** | cpu02 (shared) | **c58f37a** | the whole path, with the background preparation of §33: stage 1; plain first attempts with the lever; **SIGTERM to the guide's whole session during an exit's Kingsrow round**: the guide ended in 2 s, «fermata durante la preparazione di Kingsrow … nulla lanciato», no Kingsrow process left, no `ARRESTO`; **resume with the same command**: that attempt prepared again and closed; **5 Kingsrow attempts, all NON_PERDE**, guide and helper (helper claims, no folder run twice); pool check once per job (`prove: 0 … 14 gia' controllate`); every closure `VALIDO` in background (14); **`componi_nero.sh` as its own step: `VALIDO` in 82.9 s, peak 4.3 GB**, 15 certificates, 322 MB |

**Kingsrow rounds measured on the node** (12-core lane, one engine per core, 37549; 37533/37536 alike): round 1 (root
children, 1–11 positions) **6–8 s**; round 2 (level-2 candidates, 9–96 positions) **9–13 s**; **16–20 s per exit**, run
in the background (§33). Kingsrow's preparation per PBS job (compile the host, Wine prefix, `valida`, trial):
85–150 s.

The final solver commit will need one confirming run of the same test (same command, §31.6, dirs `solver core egdb
egdb_raw verify ref manager scripts tools docs campagna _libro_carico`).

### 34.2 Black parameters (user's decision of 20 November) in the built state

`_libro_carico/campagna/B`, CONFIG sha256 `8829020a29efb0b7c8038a1db018007ad1ea7335954c9d8e9ecd56cff24a540f`, skeleton
`b74dd7e7…`, 3 912 `non_provata`:

| decision | CONFIG | value |
|---|---|---|
| stage-1 limit 2·10⁸ | `budget1` | 200000000 |
| processes per 28-core job (26 if the memory test passes, else 24) | `processi1` | **24** until the measurement (§34.4) |
| first slow attempt: Kingsrow 1 s, 2 moves, depth 2, 13 cores, 15 min, lever, two teams per socket | `kr_tentativo` 1, `kr_secondi` 1, `kr_linee` 2,2, `kr_livelli` 2, `core2p[0]` 13, `soglie[0]` 15, `rimpiazzo2p` 1, `tabella2p[0]` 49152, `archivio2p[0]` 20480, `picco2p_gb[0]` 105 | |
| then up to 4 Kingsrow attempts of 15 min at 26 cores | `soglie` 15,15, `ripetizioni` 1,4, `core2p[1]` 26, `tabella2p[1]` 49152, `archivio2p[1]` 40960, `picco2p_gb[1]` 160 | |
| no 30/60-minute attempts; open after them = reported, skeleton never edited | `ordine_ripiego` soglie (no automatic move change) | |
| hyperthread twins | `gemelli2p` | 0 (§34.3) |
| automatic stops | `arresto_automatico` 1, `disco_max_gb` 800, `disco_libero_min_gb` 200, `memoria_libera_min_gb` 15, `picco_tolleranza` 1.25, `carico_massimo` 4 | |

### 34.3 Hyperthread twins as a CONFIG choice

`gemelli2p` 0 (default): a team runs on the physical cores of its lane, one thread per core (as White). 1: the team's
CPU list is its lane's cores plus their twin hardware threads (`affinita.gemelli`, from the node's topology) and the
worker gets `--threads` twice the lane's cores; admission still counts cores. Switched with
`configura … --imposta gemelli2p=1`, no code change. Test `Gemelli.test_gemelli`.

### 34.4 Stage-1 memory at 2·10⁸ with 26 processes: measured (37574), does NOT fit

`campagna/cluster/misura_fase1_nero.sh` on cpu05 (shared with one other 28-core job), solver c58f37a (serial
`dama_solver`), state `_libro_carico/campagna/misurafase1` (52 Black exits with 24 pieces, `budget1 2e8`, `processi1 26`),
the campaign's own `esegui --fase 1`. Every 5 s, the sum of the workers' RSS (this job's own memory):

| s | jobs | RSS sum GB | largest job GB |
|---:|---:|---:|---:|
| 6 | 26 | 26.9 | 1.4 |
| 57 | 26 | 97.1 | 7.1 |
| 104 | 26 | 131.2 | 10.0 |
| 155 | 26 | **163.2** | 12.3 |

17 of the 52 closed by 161 s (all `VALIDO`); the jobs still running grow ~0.6–1 GB/s together and reach the limit
(2·10⁸ expansions) at about 380 s: the sum passes 200 GB well before. The run was stopped at 155 s by its guard
(which read the node's anonymous memory: the cgroup path fell back to the root, so it included the other job's ~99 GB;
the RSS sum above is this job's alone). In stage 1 the slots fill up with the hard exits as the easy ones close, so
"all slots on hard exits" is the normal state, not a corner case.

**Answer: 26 processes at 2·10⁸ do not fit a 200 GB job; 24 do not either** (24/26 of the same growth; per-job peaks
9–17 GB at 2·10⁸, audit §2.4). What fits: 2·10⁸ with at most ~11 processes (11 × 17 GB), or 10⁸ with 24 (5–7 GB each,
White). The built state keeps `budget1 2e8`, `processi1 24` as decided, which this measurement says is **not safe**: a
decision is needed before launch.

Also measured: **a compute node does not see the other nodes' disks** (`/scratch_cpu0N` is mounted on the login node
only; 37571 on cpu05).

### 34.5 Two nodes, four jobs: proposed design (not built)

Facts: the state lives on a node's local disk; the login node mounts every node's disk (`/scratch_cpu0N`), compute
nodes do not (measured, §34.4); `/work` is shared by all nodes but only 50 GB for the whole project; `frammenta`
and `unisci` exist (§6): a shard is a full state restricted by `bersagli.txt`, `unisci` imports another ledger's
closures **with a full re-check by the unmodified verifier** before marking them proved.

1. **Split.** Two shard states from `_libro_carico/campagna/B` (same CONFIG, same skeleton), `bersagli.txt` = a disjoint
   half each. Hardness is unknown (3 known results of 3 912), so balance on what is known and randomise the rest: sort
   the exits by piece count (the only cost proxy in the skeleton; more pieces = more of the slow stage in White) and,
   inside a piece count, by SHA-256 of the FEN; deal them alternately to the two shards. Expected imbalance for ≈ 500
   slow exits per node: a binomial spread of ≈ ±22 exits (≈ 4 %) of slow-stage work. Small code change: `frammenta
   --fase 1 --frammenti 2 --mescola` (sorted by pieces, then hash).
2. **Run.** Node A (e.g. cpu03: 7.4 TB free beside the White state; or cpu04/cpu05) and node B: on each a guide
   (socket 0) and a helper (socket 1), as §31.8, with `ARCHIVIO` per node (`…/campagnaB` holding shard A or B). The
   two nodes share nothing while running.
3. **Early finish.** The slow stage is bounded per exit (1 + 4 attempts of 15 min), so the tail is short; work stealing
   between nodes costs a coordinated stop and is worth it only for a large imbalance. Rule: when one node has no due
   exit and the other has more than ~40 exits not yet started, the coordinator stops the busy node (qdel; nothing
   accepted is lost) and runs `frammenta --fase 2` on its state to move the not-yet-started half of its remaining exits
   into a new shard for the free node, then relaunches both. (A finer automatic version needs cross-node claims on
   `/work`: not proposed.)
4. **A node's jobs die.** Same command on the same node, as today (§31.8); the other node is not affected. If the node's
   disk is lost, its shard restarts from its initial shard state on another node; nothing of the other shard is lost.
5. **End.** Composition needs every closure in one pool. B's certificates (≈ half of 250–320 GB) must reach A's disk:
   - compute nodes do not see each other's disks (§34.4), so B's pool and ledger are copied to A's disk through the
     login node's mounts (≈ 150 GB node-to-node, `rsync` run on the login node: to be agreed, it is not a compute job);
   - then a job on A runs `unisci <A> <copy of B's ledger> --pozzo <copy of B's certificati> --verificatore … --db …`
     (each closure re-checked by the unmodified verifier before it counts: ≈ 4–5 h at 8 MB/s, sequential in today's
     `unisci`).
   Then `componi_nero.sh` on A (2 cores, 200 GB: the White check's verifier peaked at 32.2 GB resident, 4 h 04 min).
6. Alternative without import: compose on A reading B's pool over the network mount (`componi` would need a second pool
   directory) — not proposed: the final check would read half its package over NFS.

To decide: the split rule (1), the stealing threshold (3), and the transfer through the login node (5).

## 35. The Black campaign on two nodes (20–21 November; coordinator's decisions; written in English)

Decisions (coordinator, with the user's delegation): stage 1 at **10⁸ with 24 processes** (§34.4: 2·10⁸ does not fit);
**one final check**, in its own job; **two nodes**, each with a guide and a helper, shard states with disjoint halves;
rebalancing by hand; the final copy **scratch to scratch through the login node** (not `/work`); the import re-checks
every closure **in parallel**.

### 35.1 The states

`_libro_carico/campagna/B` (CONFIG `4e010e2b6d96524dac596809e95aa679ed7bb0cb0988cc2ed59ec35d89b23dc2`, all §34.2 values
with `budget1 100000000`, `processi1 24`), divided by `campagna.py dividi _libro_carico/campagna/B --dest <dir>` into
`B_a` and `B_b` (same CONFIG, skeleton, ledger; `bersagli.txt` `e2dbe8ea…` and `fa728107…`; `parte.txt`):

- order: exits sorted by piece count, then by SHA-256 of the FEN; dealt a, b, a, b, … (`nodi.ordine_divisione`);
- result: **1 956 exits each**; per piece count the two halves differ by at most one exit (12–24 pieces); pieces in total
  35 777 and 35 785.
- `dividi` refuses a state that already has outcomes or is itself a shard.

### 35.2 Launch, resume, stop (per node; node A = shard a, node B = shard b)

Nodes: any two with the full database; cpu03 may be one (7.4 TB free; the White state there is never touched: the Black
state lives in `…/campagnaB/B`). From Git Bash at the root of `sol/campagna`:

```
SOL_FULLDB=1 SOL_HOST=<A> scripts/cluster/sol_lungo.sh campagnab-a 28 1800 200 campagna/cluster/campagna_nero_a.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=<A> scripts/cluster/sol_lungo.sh aiutanteb-a 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
SOL_FULLDB=1 SOL_HOST=<B> scripts/cluster/sol_lungo.sh campagnab-b 28 1800 200 campagna/cluster/campagna_nero_b.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=<B> scripts/cluster/sol_lungo.sh aiutanteb-b 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
```

`campagna_nero_a.sh` / `_b.sh` set `PARTE` and source `campagna_nero.sh`: the first job copies `B_<parte>` to the
node's `…/campagnaB/B`; every later job checks `parte.txt` (a guide started on the wrong node refuses). **Resume**: the same
two commands on the same node (after an automatic stop: read `ARRESTO.txt`, decide, delete it). **Stop**: `qdel` any
time. The two nodes share nothing while they run.

**At a glance** (from the login node): `cat /scratch_<A>/<user>/dama/campagna/campagnaB/B/riassunto.txt` (and B):
the line `quadro non_iniziate N in_corso M chiuse C aperte K` (not started = no stage-1 result, or stage 1 done and no
slow attempt; open = beyond the last attempt, or lost/error) and `parte …`.

### 35.3 Rebalancing (manual)

When one node has nothing left (its `quadro` shows `non_iniziate 0 in_corso 0`) and the other shows `non_iniziate` above
about 40: (1) `qdel` guide and helper of BOTH nodes and check `qstat` (no `sol-campagnab-*`, `sol-aiutanteb-*`);
(2) on the login node, which mounts both disks (the commands are tiny: no solver, no checker), with X = the busy node,
Y = the free one, `P=/work/<user>/dama/sol/campagnab-a/src/campagna/campagna.py` and `D=<user>/dama/campagna/campagnaB`:

```
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro                       # N = non_iniziate
python3 -I -B $P cedi  /scratch_<X>/$D/B --quante <N/2> --dest /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P ricevi /scratch_<Y>/$D/B /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro; python3 -I -B $P stato /scratch_<Y>/$D/B | grep quadro
```

`cedi` takes the exits that have not started stage 1 first, then those waiting for their first slow attempt, removes them
from X's `bersagli.txt`, writes their ledger lines and `cedute.txt` into the folder (and keeps `cedute-<time>.txt` in X's
state); `ricevi` adds them to Y's `bersagli.txt` and imports their stage-1 outcomes, refusing exits already Y's or outside
the skeleton. (3) Relaunch the four jobs (§35.2). Nothing proved moves. Tested: `test_due_nodi` (local) and the cluster test (§35.6).

### 35.4 If a node's jobs die

Relaunch the same commands on the same node; the other node goes on. If a node's disk is lost, its shard restarts from
`B_<parte>` on another node (its proofs are lost, nothing of the other shard).

### 35.5 The end: copy, import, one composition

1. Both nodes finished (`quadro … non_iniziate 0 in_corso 0` on both; open exits, if any, are reported and the
   coordinator decides). No job of the source node in `qstat`.
2. **Copy** A's pool and ledger to B's disk, from the login node (nice 19, ionice idle, `rsync --bwlimit`, resumable,
   then a checksum pass with `rsync -c` and the ledger's SHA-256 compared before and after):
   `ssh <cluster> 'bash -s' < campagna/cluster/trasferisci_nero.sh -- <A> <B>` (writes `…/campagnaB/da_<A>/` on B;
   `BWLIMIT` in KiB/s, default 102400 = 100 MiB/s). Time: A's pool ≈ 125–160 GB → **≈ 21–27 min of copy at 100 MiB/s**,
   plus the checksum pass, which reads both copies again (≈ 250–320 GB at the disks' and NFS speed: of the order of
   30–60 min; not measured at that size). If the ledger changes during the copy the script refuses (rerun it).
3. **Import** on B: `SOL_FULLDB=1 SOL_HOST=<B> scripts/cluster/sol_lungo.sh importab 28 600 200
   campagna/cluster/importa_nero.sh verify egdb_raw core campagna scripts docs` → `campagna.py unisci <B> <da_A>/registro.log
   --pozzo <da_A>/certificati --verificatore … --db … --paralleli 26`: every imported closure exported alone and re-checked
   by the unmodified verifier, 26 independent processes at a time; the ledger is written in A's order; a refusal or a
   check without verdict stops the import. Time: White's whole background verification was 6 core-hours, so half of
   Black's (≈ 2 × White's / 2 ≈ 6 core-hours) on 26 processes ≈ **15–30 minutes**.
4. **Composition** on B: `componi_nero.sh` (2 cores, 200 GB; §32.3): one check, `VALIDO` expected.

### 35.6 Tests

Local: `test_due_nodi` (dividi: disjoint, covering, dealt as stated; cedi/ricevi of a not-started exit; both halves
closed by their own guides; the `quadro` line; `unisci --paralleli 4` re-checks every imported closure; composition
`VALIDO`). Cluster: `campagna/cluster/prova_due_nodi.sh` (one job, two folders standing for the nodes: the real
`campagna_nero.sh` with `PARTE a|b`, `trasferisci_nero.sh` with local paths, `importa_nero.sh`, `componi_nero.sh`):
result in §35.7.

### 35.7 Result on the cluster

**37583** (cpu04, empty, solver c58f37a; `campagna/cluster/prova_due_nodi.sh`, one job, two folders standing for the two
nodes): `dividi` 7 + 7 exits; `cedi` 2 not-started exits from A, `ricevi` on B (5 + 9); each half run by the real
`campagna_nero.sh` with `PARTE a|b` (Kingsrow from the first slow attempt): A closed 5 (3 by the parallel stage), B
closed 9 (3), `quadro non_iniziate 0 in_corso 0 chiuse 5|9 aperte 0`; `trasferisci_nero.sh` A → B (161 MB, checksum pass:
no difference, ledger hash equal before and after); `importa_nero.sh` on B: **5 closures re-checked in 11 s, 26 verifiers
at a time**, 12 ledger lines; `componi_nero.sh` on B: **`VALIDO` in 39.8 s**, 15 certificates, 338 MB, 4.4 GB peak.
Also checked from the login node over the NFS mounts (`/scratch_cpu03/…/provalogin`, removed after): `dividi`, `cedi`,
`ricevi`, `stato` (7 + 7 → 5 + 9). `parte.txt` keeps the count of the division; the `quadro` line is the live one.

### 35.8 /work

`/work/<user>/dama/sol/provanero` (37 MB) and `…/misurafase1` (35 MB) are mine; `misurafase1` can be deleted
(results are home); `provanero` is reused by the next path test. Nothing of the campaign goes to `/work`.

## 36. Phase A (stage 1 alone, big-memory job) and phase B (21 November; coordinator's decision; written in English)

The user's proposal, adopted: **stage 1 at 2·10⁸ with 24 processes, in ONE big-memory job per node** (sol_grande.sh, up to
440 GB, nothing else of ours on the node, no helper): 24 × ~17 GB = 408 GB in the worst case, which a 200 GB job does not
hold (§34.4). Then the usual guide and helper (200 GB each) for the slow stage.

**State.** `_libro_carico/campagna/B` rebuilt with `budget1 200000000`, `processi1 24` (everything else as §34.2): CONFIG
sha256 **`8829020a29efb0b7c8038a1db018007ad1ea7335954c9d8e9ecd56cff24a540f`**; shards `B_a`, `B_b` (same CONFIG;
`bersagli.txt` `e2dbe8ea…`, `fa728107…`, 1 956 exits each).

**Phase A on node X (shard p):**
```
SOL_FULLDB=1 SOL_HOST=<X> scripts/cluster/sol_grande.sh fase1b-<p> 28 1800 440 campagna/cluster/fase1_nero_<p>.sh \
    solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
```
`fase1_nero.sh`: copies `B_<p>` to the node's `…/campagnaB/B` the first time (checks `parte.txt` after), writes
`FASE1_IN_CORSO`, builds the serial worker, runs `esegui --fase 1` (24 single jobs at once, each stage-1 certificate checked
by the unmodified verifier as it is collected), samples the workers' RSS sum and the node's free memory every 10 s
(`memoria_fase1.tsv`). It removes `FASE1_IN_CORSO` only when no exit of the shard is left without its stage-1 outcome and no
certificate waits for its verdict. Killed half-way (qdel, walltime): the same command again (finished single jobs are
kept, killed ones rerun). The automatic stops stay on (low node memory `memoria_libera_min_gb 15`, disk); a stage-1 job
has no declared peak.

**Switch to phase B on node X:** one command, from Git Bash at the root of `sol/campagna`:
`campagna/cluster/avvia_fase_b_nero.sh <X> <p>` — checks from the login node that X holds shard p, that phase A is
complete (no `FASE1_IN_CORSO`, no `ARRESTO.txt`), that no job of ours runs on X, then submits the guide
(`campagna_nero_<p>.sh`) and the helper (`aiutante_nero.sh`) with `sol_lungo.sh` (28 cores, 200 GB each). The guide also
refuses to start while `FASE1_IN_CORSO` exists. Nothing is lost in the switch: stage-1 certificates were verified during
phase A, and any closed exit still without a verdict is checked again by the guide at its start.

**Phase B, resume, rebalancing, end:** §35.2–35.5 unchanged.

**Measurement of phase A:** §36.1.

### 36.1 Phase A measured (37586, cpu04 empty, sol_grande 440 GB, solver c58f37a)

`misura_fase1_nero.sh` on the 52 Black exits with 24 pieces, `budget1 2e8`, `processi1 24`, the campaign's own `esegui
--fase 1`, to the end: **529 s of wall time**; 36 closed (`VALIDO`), 16 reached 2·10⁸ (`IGNOTO`, to the slow stage).
**Peak of the workers' RSS sum: 176.3 GB at 283 s, with 21 jobs running; largest single job 13.4 GB; node free memory never
below 376.6 GB** (cgroup anonymous memory at that moment 115.8 GB, total with page cache 181.3 GB).

Reading: the sample has only 52 exits, so the second wave thins out; on a shard of 1 956 exits the 24 slots stay full and
fill with hard exits as the easy ones close. Measured peak 40 % of 440 GB; the bound 24 × 17 GB (the largest per-job peak
at 2·10⁸, audit §2.4) = 408 GB is **within 10 % of 440 GB**; with the largest peak measured here (13.4 GB) 24 × 13.4 = 322
GB (73 %). Proposal if the coordinator wants the bound under 90 %: `processi1 22` (22 × 17 = 374 GB, 85 %). A phase-A job
killed for memory loses only its running single jobs: the same command reruns them.


## 37. Black: checklist after the decisions of 21 November (written in English)

Decisions: the first slow attempt is the **plain** worker (Kingsrow from the second attempt: on the easy fixture L20 with
true 1 s lists Kingsrow cost about 1.4 times the plain worker's expansions root-only and about 2 times with the second
level); phase A with **22 processes** (22 × 17 GB = 374 GB, under 90 % of 440 GB). No code change.

**Built state** `_libro_carico/campagna/B`, CONFIG sha256 **`cf001b7af34d3e78e98e716ad63df50e648305684bb0f030018b7f4b8c8e457f`**,
skeleton `b74dd7e7…`, 3 912 exits; shards `B_a` and `B_b` with the same CONFIG and the same split as before
(`bersagli.txt` `e2dbe8ea…`, `fa728107…`, 1 956 exits each). Dry run: 3 912 stage-1 jobs, 22 at a time, 2·10⁸; attempt 1
`--threads 13 --mib-tabella 49152 --mib-archivio 20480 --max-secondi 900`, plain, lever on; attempts 2–5 `--threads 26
--mib-tabella 49152 --mib-archivio 40960 --max-secondi 900`, Kingsrow from attempt 2, 2 levels × 2 moves, 1 s.

| decision | CONFIG |
|---|---|
| phase A: stage 1 alone, big-memory job per node | `budget1` 200000000, `processi1` 22 |
| first slow attempt: plain, 13 cores, 15 min, lever, two teams per socket | `kr_tentativo` 2, `core2p[0]` 13, `soglie[0]` 15, `rimpiazzo2p` 1, `tabella2p[0]` 49152, `archivio2p[0]` 20480, `picco2p_gb[0]` 105 |
| then up to 4 Kingsrow attempts, 15 min, 26 cores | `soglie` 15,15, `ripetizioni` 1,4, `core2p[1]` 26, `tabella2p[1]` 49152, `archivio2p[1]` 40960, `picco2p_gb[1]` 160, `kr_secondi` 1, `kr_linee` 2,2, `kr_livelli` 2 (1 = root only, CONFIG only), `kr_morbide` 1, `kr_riesame` 1000000, `kr_attesa` 600 |
| open after them: reported, skeleton never edited | `ordine_ripiego` soglie |
| hyperthread twins | `gemelli2p` 0 |
| automatic stops | `arresto_automatico` 1, `disco_max_gb` 800, `disco_libero_min_gb` 200, `memoria_libera_min_gb` 15, `picco_tolleranza` 1.25, `carico_massimo` 4 |

Procedure: §36 (phase A, switch), §35.2–35.5 (phase B, resume, rebalancing, end). Before launch: the confirming path test
on the final solver commit (§34.1).

## 38. Kingsrow's depth per attempt size; Black root-only (21 November; user's decision; written in English)

Decision: the Kingsrow attempts are **root-only** by default; the second level stays available, to be switched on only for
the last attempts of exits that do not close. Measured (job 37584, new share rule, 28 cores): root-only closed 6 of 6 runs
within 15 minutes on 134 and 178, depth 2 only 2 of 6; on the easy fixture depth 2 costs twice the plain worker's
expansions.

**`kr_livelli` is now one value per attempt size**, aligned with `core2p` / `tabella2p` / `soglie` (the i-th threshold uses
the i-th size; the last value holds beyond the list; a single value applies to every size): `-` or `0` = no Kingsrow at
that size (plain worker), `1` = root only, `2` = root and the second level. Kingsrow is used at attempt k of size j when
`k ≥ kr_tentativo` and the depth of size j is at least 1. **With depth 1 the second-level round is never computed** (the
background preparation runs only the rounds of the attempt's depth; a later depth-2 attempt computes only round 2, the
root list is reused). `kr_linee` stays the moves per level (2,2). `configura` checks the list (`-|0|1|2`, one per size or
one for all; depth 2 needs 2 moves at the second level). On the command line a list starting with `-` is written
`--kr-livelli=-,1`; with `configura`, `--imposta kr_livelli=-,1,2`.

**Built state** (`B`, `B_a`, `B_b`; everything else as §37): `kr_tentativo 2`, **`kr_livelli -,1`** (size 1 = the plain
first attempt, size 2 = the four Kingsrow attempts, root only). CONFIG sha256 in §38.1.

**Later, for exits still open after the four root-only attempts** (guides and helpers stopped, on each node's state, then
relaunch with the same commands; no code change):
```
campagna.py configura <state> --imposta soglie=15,15,15 --imposta ripetizioni=1,4,2 --imposta core2p=13,26,26 \
    --imposta tabella2p=49152,49152,49152 --imposta archivio2p=20480,40960,40960 --imposta secondi2p=900,900,900 \
    --imposta picco2p_gb=105,160,160 --imposta kr_livelli=-,1,2
```
(the sizes are aligned lists: a third size needs a third value in each; `espansioni2p` stays empty). The open exits then
get up to 2 more attempts of 15 minutes at 26 cores with Kingsrow at depth 2.

Tests: `test_profondita_per_taglia` (`-,1`: attempt 1 plain, attempt 2 root only, no second-level round at all; `1,2`:
attempt 1 root only for every exit, attempt 2 at depth 2 computes only round 2 and reuses the root list; `configura`
refuses depth 3), the other tests of `test_nero.py` unchanged.

### 38.1 Built state and checks

`_libro_carico/campagna/B`, `B_a`, `B_b`: CONFIG sha256 **`b2d5fc12b5da29e421c55f46eeb4160ea3caaf172dd49cdfe7c9b781f77f56af`**
(as §37 with `kr_livelli -,1`); same split (`bersagli.txt` `e2dbe8ea…`, `fa728107…`). Dry run: 3 912 stage-1 jobs, 22 at a
time, 2·10⁸; attempt 1 plain (13 cores, 48 GiB, 20 GiB, 900 s, lever); attempts 2–5 Kingsrow root-only (26 cores, 48 GiB,
40 GiB, 900 s). The later depth-2 change above was applied with `configura --secco` on a copy: accepted (`kr_livelli -,1 ->
-,1,2` and the aligned lists), the built state untouched. Quick tests: 91 green (the Kingsrow tests' second threshold raised
from 2.4 to 6 s: under load the fake worker's real serial solve could exceed 2.4 s).


## 39. The table's bucket gate as CONFIG; confirming path test on the candidate final solver (21 November; written in English)

**`cancello2p`** (CONFIG, 0|1, default 0): 1 = every parallel attempt (plain and Kingsrow) gets `DAMA_TT_BUCKET_GATE=1`
(bucket-local table writer locks, `opus/blocco-tt-rev`; measured by the coordinator: +16 % team rate, 46 closures
verified, tiny-table stress and ThreadSanitizer green; off = the worker as before). Like `rimpiazzo2p`: an inherited value
never reaches a worker (only what CONFIG asks), it is written in each attempt's `ambiente.txt`, the launch scripts refuse to
start when CONFIG asks for it and `dama_solver_par` does not contain the variable's name, the dry run prints it.

**Built state** (`B`, `B_a`, `B_b`; everything else as §38): `cancello2p 1`; CONFIG sha256
**`8f522e70d5d934a684f4fb13ceb174b63166564f13ee4016b0bafad6ea54bbd6`**; same split (`e2dbe8ea…`, `fa728107…`). Dry run:
stage 1 22 at a time at 2·10⁸; attempt 1 plain, attempts 2–5 Kingsrow root-only; gate and lever on.

### 39.1 Confirming path test on the candidate final solver (37606)

**37606** (cpu03, otherwise empty; the White state on its disk not touched; solver **`opus/blocco-tt-rev` 99b326d**
staged with this branch's tools; `dama_solver_par` `74f7f37f…`, unmodified verifier `289fd71a…`; sample state CONFIG
`772fa63a…`: Black's shape scaled, `cancello2p 1`, `rimpiazzo2p 1`, `kr_tentativo 2`, `kr_livelli -,1`), 620 s:
- stage 1: 8 of 14 closed; plain first attempts (6 cores, 30 s) with **lever and gate on** (`ambiente.txt`:
  `DAMA_SATURA_RIMPIAZZO=1 DAMA_TT_BUCKET_GATE=1`), 3 closed, 3 not;
- **Kingsrow root-only attempts** (12 cores) with lever and gate on, `DAMA_GARA_KR=2`, no `DAMA_GARA_LIVELLO2`, **no
  second-level round computed** (no `livello2` file): 2 closed `NON_PERDE`, one by the guide and one by the **helper**, their
  two preparations running at the same time (round 1: 10–11 positions in 5 s); an exit with a single root move ran the
  plain worker (depth 1: no split; the log says «preparazione NON riuscita … una mossa sola», then «lavoratore semplice»)
  and closed;
- **stop during a Kingsrow round** (SIGTERM to the guide's session): «fermata durante la preparazione di Kingsrow …
  nulla lanciato», no Kingsrow process left, no `ARRESTO`; **resume** with the same command: that attempt prepared again
  and closed;
- background verification: 14 `VALIDO`, `quadro non_iniziate 0 in_corso 0 chiuse 14 aperte 0`; no worker error in any
  `stderr`;
- `componi_nero.sh`: **`VALIDO` in 35.1 s**, 15 certificates, 298 MB, 4.0 GB peak.

## 40. Launch sheet of the Black campaign (21 November; written in English)

`sol/campagna` with `main` 76d4a23 merged: `solver core egdb egdb_raw verify manager` identical to `opus/blocco-tt-rev`
99b326d (the full net 37602 and the path test 37606 ran on exactly these sources); `scripts/cluster/sol_grande.sh` present
(identical to the one of the phase-A measurement 37586). States: `_libro_carico/campagna/B_a`, `B_b`, CONFIG
`8f522e70d5d934a684f4fb13ceb174b63166564f13ee4016b0bafad6ea54bbd6`. Node A = **cpu04** (shard a), node B = **cpu05**
(shard b). Every command below from **Git Bash at the root of `<home>\dama-sol-campagna`** unless it says "login
node" (`ssh -o BatchMode=yes <cluster>`, then the command). `D=<user>/dama/campagna/campagnaB`.

**0. Before.** `git log --oneline -1` (the commit of this section); `grep -c $'\r' campagna/cluster/*nero*.sh` all 0;
login node: `bash -lc 'qstat -a | grep <user>'` (slots), `bash -lc 'pbsnodes -aSj | grep -E "cpu0[45]"'` (both `0` jobs),
`ls /scratch_cpu04/$D /scratch_cpu05/$D` (must not exist: a fresh start).

**(a) Phase A, one job per node** (stage 1 alone, 22 single jobs at 2·10⁸, 440 GB). `sol_grande.sh` says "one such job in the
project at a time": two at once is the coordinator's decision for this campaign (each on its own empty node).
```
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_grande.sh fase1b-a 28 1800 440 campagna/cluster/fase1_nero_a.sh \
    solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_grande.sh fase1b-b 28 1800 440 campagna/cluster/fase1_nero_b.sh \
    solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
```
Each prints `inviato lavoro <id>`. After ~5 minutes, login node: `tail -3 /work/<user>/dama/sol/fase1b-a/out/<id>/job.log`
(build done; no error), `ls /scratch_cpu04/$D/B` (`FASE1_IN_CORSO`, `parte.txt` with `parte a`),
`tail -3 /work/<user>/dama/sol/fase1b-a/out/<id>/memoria_fase1.tsv` (22 jobs; RSS sum in GB; node free memory).
Progress: `grep -E "uscite|quadro" /scratch_cpu04/$D/B/riassunto.txt` (`non_provata` falls). Expected length: about
2–3 hours per node (1 956 exits, 22 at a time; not measured at this size).

**(b) Phase A complete on a node** when ALL of: the job has ended (`qstat` no longer lists `sol-fase1b-a`);
`/work/<user>/dama/sol/fase1b-a/out/<id>/job.log` ends with `FASE A COMPLETA: quadro …` (not «fase A non completa»,
not `ARRESTO`); `ls /scratch_cpu04/$D/B/FASE1_IN_CORSO` → no such file. Results home: `scripts/cluster/sol_ritira.sh fase1b-a <id>`.

**(c) Switch to phase B on that node** (one command; guide and helper, 28 cores and 200 GB each):
```
bash campagna/cluster/avvia_fase_b_nero.sh cpu04 a     # and, when B is ready: bash campagna/cluster/avvia_fase_b_nero.sh cpu05 b
```
It refuses (and says why) if the node holds another shard, phase A is not complete, `ARRESTO.txt` exists, or one of our
jobs still runs there. It prints the `quadro` line and the two `inviato lavoro <id>` lines (`sol-campagnab-a`,
`sol-aiutanteb-a`). **A helper that starts later is fine**: the Black guide always runs in helper mode (it publishes its due
attempts from the start and runs them itself while no helper is there); a helper queued behind the guide (e.g. waiting for
37585's slot) picks up the published attempts as soon as it runs. After ~10 minutes, login node:
`grep -E "con aiutante|Kingsrow pronto|parte a" /work/<user>/dama/sol/campagnab-a/out/<id>/job.log` (all three);
`tail -5 /scratch_cpu04/$D/B/lanci.log` (`parallelo avvio … taglia 1`, `core 13`); once the helper runs:
`ls /scratch_cpu04/$D/B/aiuto/` (`lanci-aiutante-<id>.log`).

**(d) Monitoring (login node), any time:**
- `cat /scratch_cpu04/$D/B/riassunto.txt` (and cpu05): `quadro non_iniziate N in_corso M chiuse C aperte K`, `soglie 15,15;
  dovute 15:…`, `oltre_soglia K`, `secondi_un_core / secondi_squadre / core_ore_squadre`; `RIFIUTATI` appears only on a
  refused certificate;
- **automatic stop**: `ls /scratch_cpu04/$D/B/ARRESTO.txt` (exists only after a stop; its one line says why: refused
  certificate, PERDE / PERDE_INDIZIO, guard, disk, memory out of plan); the guide's `job.log` then says `ARRESTO AUTOMATICO:
  …` and the job ends with code 5; the helper launches nothing while `ARRESTO.txt` exists;
- `grep -c "kingsrow .* preparazione riuscita" /scratch_cpu04/$D/B/lanci.log` (Kingsrow attempts prepared), `grep RIPIEGO`
  (Kingsrow attempts that fell back to the plain worker), `cat /work/<user>/dama/sol/campagnab-a/out/<id>/kingsrow.txt`
  (`Kingsrow pronto`);
- `cat /work/<user>/dama/sol/campagnab-a/out/<id>/nodo.txt` (load, free memory, disk) and `vivi_insieme.txt`;
- `cat /scratch_cpu04/$D/B/aperte.tsv` (every attempt that did not close).
- Fetch everything: `scripts/cluster/sol_ritira.sh campagnab-a <id>` (also while running).

**(e) Relaunch after walltime or death** (nothing accepted is lost; an attempt in flight restarts at the same place):
- phase A: the same `sol_grande.sh fase1b-<p>` command of (a), same node;
- phase B: `bash campagna/cluster/avvia_fase_b_nero.sh <node> <p>` if neither guide nor helper of that node runs; if only one of
  them died, its own command, same node:
  `SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_lungo.sh campagnab-<p> 28 1800 200 campagna/cluster/campagna_nero_<p>.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`
  or `… sol_lungo.sh aiutanteb-<p> 28 1800 200 campagna/cluster/aiutante_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`;
- after an automatic stop: read `ARRESTO.txt`, decide, then on the login node `rm /scratch_<node>/$D/B/ARRESTO.txt`, then
  relaunch as above.

**(f) Rebalancing** (by hand: one node shows `non_iniziate 0 in_corso 0`, the other `non_iniziate` above ~40):
`qdel` the guide and helper of BOTH nodes; check `qstat`; login node, with X the busy node and Y the free one
(`P=/work/<user>/dama/sol/campagnab-a/src/campagna/campagna.py`):
```
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro                  # N = non_iniziate
python3 -I -B $P cedi /scratch_<X>/$D/B --quante <N/2> --dest /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P ricevi /scratch_<Y>/$D/B /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro; python3 -I -B $P stato /scratch_<Y>/$D/B | grep quadro
```
then (c) on both nodes.

**(g) End.** Both nodes: `quadro … non_iniziate 0 in_corso 0` and no `sol-campagnab-*` / `sol-aiutanteb-*` job (the helper
ends 5 minutes after its guide). Exits `aperte` (beyond the last attempt) are listed in `aperte.txt` of the guide's OUT:
the coordinator decides (e.g. depth 2 for them, §38) before composing.
1. **Copy** A → B (the receiving node is cpu05), from Git Bash:
   `ssh -o BatchMode=yes <cluster> 'bash -s' < campagna/cluster/trasferisci_nero.sh -- cpu04 cpu05`
   (nice 19, ionice idle, 100 MiB/s; prints the size, «copia finita», «controllo finito … nessuna differenza; registro
   <sha>»; rerun the same command if the connection drops: it resumes). Writes `/scratch_cpu05/$D/da_cpu04/` with `TRASFERITO`.
2. **Import** on cpu05 (every closure of A re-checked, 26 at a time):
   `SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh importab 28 600 200 campagna/cluster/importa_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`
   Done when its `job.log` says `unisci codice 0` and `controlli dell'importazione: N chiusure …`; then
   `grep quadro /scratch_cpu05/$D/B/riassunto.txt` (its own half) and every exit proved (next step checks it).
3. **Composition and the single check** on cpu05:
   `SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh componib 2 1800 200 campagna/cluster/componi_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`
   Its `job.log` ends with `composizione <sha> radice W:W21,…:B1,…,12: … verifica VALIDO in … s`, then `VALIDO` and the
   `PREMESSA COERENZA kingsrow2 … obiettivo B` line; the package is `/scratch_cpu05/$D/finale/`.

**cpu03 instead of cpu04 or cpu05?** No reason to prefer it: cpu04 and cpu05 are empty, have the full database, and keep
the White state's disk (cpu03, 7.4 TB free) out of the campaign's way. cpu03 remains the spare if one of them fails.

## 41. Skipping Kingsrow's first root moves per attempt size (`kr_salta`; written in English)

**`kr_salta`** (CONFIG, default `0`): per attempt size exactly like `kr_livelli` (one value per size of `core2p`, or one
value for every size): how many of Kingsrow's first root moves a Kingsrow attempt of that size leaves aside. With `0` (or
the key absent, as in a CONFIG written before it) nothing changes: same files, environment and log lines.

With skip s > 0 the worker gets a derived list **`kingsrow/<id>.lista-s<s>`**: Kingsrow's order from its move s+1, the
first s moves **appended at the end** (not dropped). The leader takes the list's first entry, the next n−1 entries get a
line each; the worker gives a later line (after a line ends) only to a listed move, so a skipped move stays eligible for a
line, and once the leader's move is refuted its root opens to every move anyway. The derived list is written from
`<id>.lista` (no new Kingsrow round at the root); `<id>.lista` and `<id>.livello2-n<n>` are never rewritten. At depth 2
the second level is computed under the root moves actually searched (at each node Kingsrow's first two moves, as before)
into **`kingsrow/<id>.livello2-n<n>-s<s>`** (its Kingsrow batch files: `<id>.livello2-s<s>.posizioni|.tsv|.log`); the
background preparation (§33) looks for and builds that file. **Few root moves:** the effective skip is
`min(kr_salta, max(0, moves − lines))`, so the attempt keeps the lines it would have without the skip (3 moves and 2
lines: at most 1; 2 moves: none).

`lanci.log` note of such an attempt: `…; 2 linee su 3 mosse; salto 1 (chiesto 1); prime <2nd> <3rd>; profondita' 2; …`,
and with a reduced skip `salto 1 (chiesto 2, ridotto: 3 mosse per 2 linee)`. `configura` checks the list (integers ≥ 0,
one per size or one for all) and adds the key to an old CONFIG. Example, four sizes, only size 4 skips one move (Kingsrow's
2nd and 3rd moves, with the second level if size 4 has depth 2 in `kr_livelli`):
```
campagna.py configura <state> --imposta kr_salta=0,0,0,1
```
Tests: `test_nero.py` `Nero.test_salta` (sizes 0,0,1 at depth 2: the third attempt's list and level-2 file, one root
round, the earlier files intact, `configura` refusals), `Nero.test_salta_config_vecchia` (CONFIG without the key, then
`configura` adds it), `Ambiente.test_salto` (reduced skip, background preparation of the skip's files, validation).

## 42. The worker's root trace for Kingsrow attempts (`kr_traccia`, `kr_traccia_passo`; written in English)

**`kr_traccia`** (CONFIG, default `0`): per attempt size exactly like `kr_livelli` (one value per size of `core2p`, or
one value for every size), `0` or `1`. With `1`, an attempt of that size **that runs with Kingsrow** (its environment
has `DAMA_GARA_KR`) also gets `DAMA_GARA_TRACCIA=<state>/parallelo/<id>-t<k>/u/traccia_gara.tsv` and
`DAMA_GARA_PASSO=<kr_traccia_passo>`: the worker's root trace (docs/GARA_MOSSE_X.md §5c), one sample every step,
inside the attempt's own output folder (hashed into `pacchetto.txt` like every file there, not compressed).
**`kr_traccia_passo`** (CONFIG, default `10`): the step in seconds, ≥ 0.1. A plain attempt (the first one, a size with
no Kingsrow, any fallback to the plain worker) never gets the trace. With `0` at every size (or the keys absent, as in a
CONFIG written before them) nothing changes: same environment, files and log lines. `lanci.log` of a traced attempt
ends its Kingsrow note with `; traccia ogni <step> s`. `configura` checks both keys and adds them to an old CONFIG.

The trace is diagnostic only: it never changes the search, takes the shard lock of about a hundred watched positions
once per step from its own thread, and a write error ends the trace, not the attempt. With `DAMA_GARA_KR` the leader's
root watch is on anyway, so the search runs exactly as without the trace. The guide's watcher
(`campagna/cluster/campagna_nero.sh`) copies every `parallelo/*/u/traccia_gara.tsv` to `$OUT/traccia_gara-<id>-t<k>.tsv`
every `OSSERVA_S` seconds: a copy survives the deletion of the folder of an attempt killed by a signal (§21).

Example, five sizes, only the fifth traced, one line every 10 s:
```
campagna.py configura <state> --imposta kr_traccia=0,0,0,0,1 --imposta kr_traccia_passo=10
```
**No closure switch.** The parallel worker has no team-wide explicit closure (docs/RISOLUTORE.md 4.3): its stall guard
and `--chiusura-periodica` act per worker session and end in a serial closure after the team stops, and
`--chiusura-finale si` merges the whole team archive into the serial archive before a single-threaded closure. Neither
is usable on the campaign's attempts (`opzioni2p` keeps `--chiusura-finale no`); see the closure note in
docs/GARA_MOSSE_X.md §5c.

Tests: `test_nero.py` `Nero.test_traccia` (sizes 0,1: the plain first attempt without a trace even with an inherited
`DAMA_GARA_TRACCIA`; the Kingsrow attempt with the trace in its own `u/`, the step, the log note; `configura`
refusals), `Nero.test_traccia_config_vecchia` (CONFIG without the keys, then `configura` adds them),
`Ambiente.test_traccia` (size, fallback and default cases, validation). The worker's side: `tools/gara/test_gara.py`
`kr1_watch`, `kr1_reopens` and the unwritable trace cases.

## 43. The Black campaign: how it ended (21–22 November 2026)

Read on 23 November, read-only, from both states (`/scratch_cpu04/$D/B/`, `/scratch_cpu05/$D/B/`: `registro.log`,
`config_storia/`, `CONFIG.json`, `lanci.log`, `aiuto/lanci-aiutante-*.log`, `aperte.tsv`, `riassunto.txt`,
`verifica_finale.log`, `parallelo/<id>/u/statistiche.txt`), the jobs' OUT folders under `/work/<user>/dama/sol/` and
`_finale/trasferisci.log`. Times CET, from the logs. Everything below is measured in those files unless it says
"coordinator's reading" or "coordinator's log".

**Course.** Skeleton `b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068`, 3,912 exits, 1,956 per shard.

| step | cpu04 (shard a) | cpu05 (shard b) |
|---|---|---|
| phase A (stage 1 alone) | 37609, 21 Nov 05:31:43–08:33:16: `FASE A COMPLETA`, 1,475 closed, 481 to stage 2 | 37610, 05:34:25–08:34:36: 1,480 closed, 476 to stage 2 |
| phase B, CONFIG `8f522e70…` (§39) | guide 37612 08:41:32, helper 37613 08:41:44 | guide 37614 08:44:47, helper 37615 09:41:39 |
| open after the third attempt | 6 exits | 3 exits (all three also failed a fourth 15-minute attempt before the change) |
| third size, CONFIG `3b36eda4…` (17:13, both nodes) | guide 37672, helper 37673, 17:40:43; the 6 closed; **shard complete 19:29:05** | guide 37674, helper 37675, 17:40:43; 2 closed, 1 left |
| fourth size, CONFIG `7e382a5f…` (19:42, cpu05 only) | – | guide 37692 alone, 19:42:32; attempts 7 and 8 failed; the job ended with `USCITE APERTE OLTRE L'ULTIMA SOGLIA: 1 … nessuna composizione` |
| fifth size, CONFIG `31d24ba6…` (23:33, cpu05 only) | – | guide 37696 alone (`job.pbs`: `select=1:ncpus=28:mem=400gb:host=cpu05`), 23:33:47; attempt 9 closed; **shard complete 22 Nov 00:20:03** |

The coordinator's log has 3,903 exits closed by 17:00; the ledgers show the 9 exits that reached a fourth attempt (6 a, 3 b).
One attempt in flight at the 17:13 stop (cpu05, attempt 5 of `B:W16,21,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,8,9,11,13`,
started 17:05:59 at the old 15-minute size) left no ledger line and was rerun at the new size at 17:47:38 (§40 e).

**Configurations** (`config_storia/` keeps each replaced CONFIG under its sha256; ledger lines `CONFIG <new> <old>`: cpu05
6878, 6893, 6900; cpu04 6894). Only the keys that changed; everything else as §39 (`cancello2p 1`, `rimpiazzo2p 1`,
`kr_tentativo 2`, `kr_morbide 1`, `opzioni2p` with `--chiusura-finale no`):

| CONFIG sha256 | written | `soglie` | `ripetizioni` | `core2p` | `tabella2p` | `archivio2p` | `secondi2p` | `picco2p_gb` | `memoria2p_gb` | `kr_linee` | `kr_livelli` | `kr_salta` | `kr_traccia` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `8f522e70d5d934a684f4fb13ceb174b63166564f13ee4016b0bafad6ea54bbd6` | launch (§39) | 15,15 | 1,4 | 13,26 | 49152,49152 | 20480,40960 | 900,900 | 105,160 | 195 | 2,2 | -,1 | – | – |
| `3b36eda43e0eee18a0b94d6c4c6bb08f4ffad923711587cfc267ae06830fdbde` | 17:13, both | 15,15,30 | 1,2,2 | 13,26,26 | …,49152 | …,77824 | …,1800 | …,190 | 195 | 2,2 | -,1,2 | – | – |
| `7e382a5f0968db6d512e3c30521e9326199313e66641edb15f064c0bfee5bf2a` | 19:42, cpu05 | 15,15,30,60 | 1,2,2,2 | …,26 | …,49152 | …,98304 | …,3600 | …,190 | 195 | 2,2 | -,1,2,2 | 0,0,0,1 | – |
| `31d24ba6330fddbf61544b7c1f86f4d3b122f8f0f22cfeccdc630b082eca7f7f` | 23:33, cpu05 | 15,15,30,60,120 | 1,2,2,2,1 | …,26 | …,98304 | …,131072 | …,7200 | …,310 | 380 | 1,2 | -,1,2,2,1 | 0,0,0,1,0 | 0,0,0,0,1 (`kr_traccia_passo 10`) |

`kr_linee` is per level, not per size: `1,2` gives every Kingsrow size a single root line (the leader alone on Kingsrow's
first move); one exit was left when it was set. cpu04 stayed at `3b36eda4…` to the end.

**The third size (30 minutes, Kingsrow depth 2) closed 8 of the 9** (`PARALLELO … -` lines; 926–1,642 s):

| node | exit | attempt | s |
|---|---|---|---|
| cpu04 | `B:W16,17,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,9,15,19` | 4 | 1,010.7 |
| cpu04 | `B:W16,18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,12,19` | 4 | 1,144.1 |
| cpu04 | `B:W16,18,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,9,15,19` | 4 | 1,089.9 |
| cpu04 | `B:W16,21,24,25,26,27,29,30,31,32:B1,2,3,4,5,7,8,9,15,19` | 4 | 1,055.8 |
| cpu04 | `B:W18,20,22,23,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,12,13` | 4 | 926.1 |
| cpu04 | `B:W17,18,20,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,12,19` | 5 (4 failed, 1,833.7 s) | 1,641.7 |
| cpu05 | `B:W16,21,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,8,9,11,13` | 5 | 1,467.0 |
| cpu05 | `B:W18,20,22,23,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,16` | 5 | 1,349.7 |

**The last exit** `B:W17,19,22,24,25,26,27,28,30,31:B1,3,4,5,7,8,10,12,13,15` (shard b). Root moves by Kingsrow's 1 s rank
as in docs/DIAGNOSI_ULTIMA_USCITA.md: KR1 13–18, KR2 12–16, KR3 7–11, KR4 15–20, KR5 5–9, KR6 10–14, KR7 3–6.

| att | start (21 Nov) | size | cores | cap s | Kingsrow (`lanci.log`) | table / archive MiB | s | result | expansions | peak RSS GB |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 10:48:11 (helper) | 1 | 13 | 900 | none (plain) | 49152 / 20480 | 910.7 | `IGNOTO budget_tempo` | 4,060,083,169 | 88.1 |
| 2 | 15:13:28 | 2 | 26 | 900 | root only, 2 lines | 49152 / 40960 | 918.1 | `IGNOTO budget_tempo` | 7,764,695,976 | 104.0 |
| 3 | 16:18:41 | 2 | 26 | 900 | root only, 2 lines | 49152 / 40960 | 918.3 | `IGNOTO budget_tempo` | 7,734,670,805 | 103.4 |
| 4 | 16:35:06 (helper) | 2 | 26 | 900 | root only, 2 lines | 49152 / 40960 | 917.2 | `IGNOTO budget_tempo` | 7,612,104,766 | 104.7 |
| 5 | 17:47:36 (helper) | 3 | 26 | 1800 | depth 2, 2 lines | 49152 / 77824 | 1,832.5 | `IGNOTO budget_tempo` | 15,173,935,346 | 118.1 |
| 6 | 18:41:43 | 3 | 26 | 1800 | depth 2, 2 lines | 49152 / 77824 | 1,833.1 | `IGNOTO budget_tempo` | 15,137,287,912 | 125.4 |
| 7 | 19:49:16 | 4 | 26 | 3600 | depth 2, `salto 1 (chiesto 1)`: lines on KR2 12–16 and KR3 7–11 | 49152 / 98304 | 3,664.2 | `IGNOTO budget_tempo` | 29,309,795,446 | 146.9 |
| 8 | 20:51:22 | 4 | 26 | 3600 | as 7 | 49152 / 98304 | 3,662.2 | `IGNOTO budget_tempo` | 29,434,324,390 | 148.0 |
| 9 | 23:40:24 | 5 | 26 | 7200 | `1 linee su 7 mosse`, KR1 13–18 only, depth 1, `traccia ogni 10 s` | 98304 / 131072 | 1,788.2 | **`NON_PERDE`** | 14,058,930,987 | 191.7 |

(Attempts 1–8: `aperte.tsv`; attempt 9: ledger lines 6901–6904, `parallelo/f5f5b2b30b5213949c7a0901-t9/u/statistiche.txt`
`memoria_picco_rss 191740653568`, `taglia.txt` `taglia 5 core 26 tabella 98304 archivio 131072 picco 310`.)

Between attempts 8 and 9, the diagnosis of the traces of attempts 1–8 (docs/DIAGNOSI_ULTIMA_USCITA.md, measured, nothing
re-run): in every attempt KR2–KR7 are refuted within ≤ 2.3 G tickets (minutes) and only KR1 13–18 stays open; 3–38 % of
the expansions (median 24 %) go to tasks of root lines already refuted; KR1's subtree is a level king endgame whose
re-expansion share grows with the attempt's length. The fifth size takes that document's options 2 (the whole team on KR1),
3 (twice the table) and 5 (the root trace) by CONFIG alone; no code changed. Which of the three made attempt 9 close is not
separable from one run (coordinator's reading: the table and the single line together; not measured).

Attempt 9: certificate `22a4c07df30913323cc241b55c807804fe1627469766eafde0595c7b0d851baf`, 4,736,540,168 bytes; ledger
`VERIFICA 22a4c07d… VALIDO PREMESSA_COERENZA_kingsrow2_98caf23f…_obiettivo_B 289fd71aeacfee28`; `lanci.log` 22 Nov
00:10:42 `parallelo fine … NON_PERDE 1788.2s`, 00:19:51 `parallelo VALIDO`. Trace
`campagnab-b/out/37696/traccia_gara-f5f5b2b30b5213949c7a0901-t9.tsv` (171 samples, 10 s apart): the root row shows the
other six root moves at their first numbers all along and 13–18 going from `A/18/383` to `D/1/1` in the last sample
(1,706.8 s). The watched White-to-move node under 13–18, `W:W6,17,24,25,27,28,30,31:B1,3,4,5,7,8,12,K29`, has 8 replies:
7 already proved at the first sample (10 s), the eighth, `B:WK2,17,24,25,27,28,30,31:B1,3,4,5,7,8,12,K29` (Kingsrow's
level-2 node, DIAGNOSI §5), open until the end and proved in the last sample. At 1,700.1 s the trace finds no table entry
for 13–18 (`-/0/0`) or for that reply.

**Shards complete.** cpu04: 37672 `quadro non_iniziate 0 in_corso 0 chiuse 1956 aperte 0`, 1,956 certified (481 parallel,
1,475 single), `fine` 21 Nov 19:29:05. cpu05: 37696 the same quadro, 1,956 certified (476 parallel, 1,480 single), `fine`
22 Nov 00:20:03. No `ARRESTO.txt` on either node, no `RIFIUTATI` in either `riassunto.txt`.

**Final procedure (§40 g)**, all on 22 November:

| step | job | measured |
|---|---|---|
| transfer cpu04 → cpu05 | `trasferisci_nero.sh`, from 00:21:57 | 125 G of certificates, limit 102400 KiB/s; copy 2,631 s; checksum pass 2,453 s, `nessuna differenza`; ledger `411008d701f686adb80255584cd6960ae2115c6a48159edbf50304d62e5943ad` |
| import | **37714** (`importab`, cpu05, 01:49:05) | `unisci codice 0 in 1551 s` (25 min 51 s wall, 11,988,440 kB peak); `controlli dell'importazione: 1956 chiusure in 973 s, 26 processi alla volta`; no refusal in `unisci.log` or `job.log`; 2,485 new ledger lines |
| composition and the single check | **37715** (`componib`, cpu05, 02:18:22) | `composizione b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 radice W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12: 3913 certificati, 269136660700 byte nella chiusura, verifica VALIDO in 31740.7 s`; `PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B`; `componi: codice 0 in 32314 s`; job wall 8 h 58 min 33 s, peak 37,359,624 kB; `finale/` 251 G on disk |

cpu05 ledger after the import: line 13302 `COMPOSIZIONE b5f14a94…0234 W:W21,…:B1,…,12 b74dd7e7…f068 VALIDO 269136660700`;
3,912 `CERTIFICATO`, 3,912 `VERIFICA` all `VALIDO` with verifier `289fd71aeacfee28`, 3,912 `ESITO … NON_PERDE`, 1,014
`ESITO … IGNOTO`, no other outcome. `verifica_finale.log`: `dama_verify cert --richiesta NON_PERDE B W:W21,…:B1,…,12 --db
kingsrow2 …/db_2_10 --pacchetto …/campagnaB/finale …`, `VALIDO`, the premise line, `INFO verificatore
289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326`, seven `INFO generatore-produttore` digests, `codice 0`.

**Database leaves of the Black closure**: job 37730, docs/FOGLIE_9_10.md §7.1 (8,410,324,036 records, 1,443,047,829
database-leaf records, 262,176,358 distinct 9/10-piece leaves, no anomaly). The support walks and the solver test were not
run for Black. Owner's decision of 22 November (coordinator's log): the 9–10-piece database is not verified; the premise
`PREMESSA COERENZA kingsrow2 98caf23f… obiettivo B` stays declared; docs/PROGETTO_VERIFICA_DB_9_10.md is a design, not
implemented and not reviewed.

**Open defects found on the way (not fixed):**
- **Tasks of refuted root lines keep running and keep their share**: `task_done` returns a refuted line's move to the
  leader but does not cancel the line's other tasks, and `donate()` still counts them against the dead line's quota
  (DIAGNOSI §4, 3–38 % of the expansions). Attempt 9 avoided it only by having no line.
- **No explicit closure of cycles while a team runs**: `--chiusura-periodica` acts per worker session and ends in a serial
  closure after the team stops (it breaks the team); `--chiusura-finale si` merges the whole team archive into one
  single-threaded closure, impractical at this size (§42; docs/RISOLUTORE.md 4.3).
- **Hint results and open entries high in the tree are evicted from the table**: no entry is pinned in the parallel table
  (docs/INDAGINE_PAVIMENTO_PARALLELA.md: the root's entry evicted after ~100 s); attempt 9's trace finds no entry for
  13–18 at 1,700.1 s. That hint results are among the evicted entries is the coordinator's reading.
