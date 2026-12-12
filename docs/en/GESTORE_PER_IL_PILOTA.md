> English translation of docs/GESTORE_PER_IL_PILOTA.md as of commit c3577c1. The Italian original is the authoritative text.

# The manager for the pilot

Ledger of 14 November 2026. Code changed: only `manager/` (manager, tests,
measurement tools). No changes to `solver/`, `verify/`, `core/`, `egdb/`,
`egdb_raw/`. Measurements on the cluster with `scripts/cluster/sol_job.sh`,
label `gestore2`, one job at a time, complete 2–10 piece database.

The starting point is the minimal manager of RISOLUTORE §11, with the
corrections of `docs/PROFILO_CATENA.md`. The profile left four items on the
manager's side: (3) attempts restart from zero and the split is by depth, (4)
the barrier between waves leaves slots free, (5) the disk, (8) the cost of a
restart at campaign scale. Here there is a new manager that tackles all four,
and in addition counts the 9- and 10-piece leaves of the proof. The minimal
manager remains selectable (`crea --politica onde`, the default value) and is
the one it is measured against.

## In brief

- **New policy** (`crea --politica pn`): the node to work on is chosen with the
  proof and disproof numbers of the manager's graph, estimated from the
  numbers that the jobs themselves return (`figli.txt`); nodes with a job in
  flight are excluded from the descent, so jobs spread over the best lines
  instead of piling up. A node receives longer and longer attempts until it
  reaches `budget_max` and only then is it split (beyond that, only if it
  converges); the children start with budgets proportional to the work the
  parent has already spent under them, and subsequent attempts receive as
  lemmas the certificates of the children already extracted. Nothing kept from
  an unsolved job enters a certificate without the verifier (§3).
- **No waves**: results consumed and jobs launched as they go; determinism
  remains (same jobs and same root certificate with P = 1, 2, 3 and after
  random kills) thanks to a window of L jobs decided in a fixed order (§4).
  With long jobs the window must be wide: with L = 6P free slots are 8% (34%
  with 2P; 1% with the free sequence, which however gives up the reproducible
  certificate).
- **Measurements** (§9, recommended search options, database 2–10, 28 slots):
  on the easy goals the two managers do the same; on the large ones pn closes
  l3 in 18 s instead of 28 (half the expansions, share in `IGNOTO` ("unknown")
  jobs from 45% to 18%) and x1 in 39 s instead of 54–57, even on x2, a bit
  worse on l1; on the hard goal l2 (closed by neither in 15 minutes) it does
  2.15 times the expansions of the minimal manager in the same time. Every
  root certificate is `VALIDO` ("valid") in a folder that contains only what
  it cites.
- **Disk**: job folders packed (one compressed record per job), final pruning
  at root closure, copy of the durable part: **÷10 the bytes per expansion and
  ÷100 the files** (§5, §9).
- **Restart**: snapshots of the state and compaction of the ledger, with
  digests and fallback to the previous snapshot (§6): with 200 000 jobs and
  100 000 certificates the restart goes from 14.4 to 7.2 s (onde) and from
  26.8 to 11.2 s (pn); it remains linear in the size of the state.
- **9- and 10-piece leaves** of the proof counted in `rapporto.txt` and `stato`
  (§8): on the 12–13 piece goals of the mini-pilot they range from hundreds to
  ~15 000.
- **Tests**: the whole suite passes on the cluster in six modes (minimal and
  new manager, with and without service, free sequence, snapshots and
  pruning), plus the new suite `test_continuo.py` (§11). Jobs: **36617**
  (build, base set), **36619** (large goals), **36621** (window and order),
  **36629** (tests, restart).
- **Settings for the pilot** in §10; **requests to the worker** in §12.

## 1. What is new, on one page

| What | Where | Option |
|---|---|---|
| Choice of node and budget guided by proof numbers on the manager's graph, with the numbers that the jobs themselves return | `gestore/politica.py`, `gestore/continuo.py` | `crea --politica pn` |
| No waves: results are consumed and new jobs start as slots free up; determinism guaranteed by a fixed window in place of the barrier | `gestore/continuo.py` | `crea --sequenza fissa` (default) or `libera`, `--finestra L` |
| The next attempt on a node receives as lemmas the certificates of the children that the previous attempts have already extracted | `continuo.py`, `principale.py` | `crea --lemmi si` (default with `pn`) |
| Folders of finished jobs packed (one compressed record per job, one file every 64 MB) and removed | `gestore/pacchi.py` | `esegui --pacchi si` (default with `pn`) |
| Final pruning: only the closure of the root certificate remains | `principale.py` (`compatta`) | `esegui --compatta si`, `dama_gestore compatta` |
| Snapshots of the state and compaction of the ledger: the restart does not reread everything | `gestore/istantanea.py`, `registro.py` | `esegui --istantanea N` |
| Copy of the durable part to another disk, even with the manager running | `principale.py` (`esporta`) | `dama_gestore esporta` |
| 9- and 10-piece leaves of the proof (DESIGN 8 quater) in `rapporto.txt` and in `stato` | `gestore/foglie.py` | always |
| Admission of jobs by estimated memory (proposal of `docs/LAVORATORE_PER_LAVORO.md` §6) | `principale.py` | `esegui --memoria-gb G` |

Everything remains untrusted (DESIGN 2.4): the only product that counts is a
certificate that `dama_verify cert` accepts. Invariants M1–M7 hold as before;
where a sentence of RISOLUTORE §11 no longer holds for the new policy, the
table of clarifications C16–C23 at the end of §11 says so.

## 2. The policy: job and budget chosen by proof numbers

### 2.1 The numbers of the manager's graph

The manager keeps its upper graph G (expanded nodes, open nodes, terminals,
facts), as before. For goal G_X a node where X moves is an OR node (one good
successor suffices), the others are AND nodes. On the part of G not yet
decided the manager computes proof and disproof numbers in the classical way:

- OR: pn = minimum of the children's pn, dn = sum of the dn;
- AND: pn = sum of the pn, dn = minimum of the dn;
- a decided node (in the NON_PERDE ("does not lose") or PERDE ("loses") fixed
  points, computed as before) is worth (0, ∞) or (∞, 0);
- an open node (leaf of G) receives an **estimate from the evidence**:
  - if it has already had unsolved attempts: the root numbers of its last
    job, as the job writes them in `figli.txt` (line `radice ... pn
    ... dn ...`, RISOLUTORE 2.6): they are in the units of the worker's search,
    that is of its initialization;
  - if it has had none but one of its parents has: the numbers that the
    parent's last job had for it (lines `nodo ... pn ... dn ...` of
    `figli.txt`), in the same units;
  - otherwise (1, 1);
  - a hint node (database leaf "probably lost for X", or a job finished
    `PERDE_INDIZIO` ("loses, by hint")): (∞, d), with d the dn of the last
    attempt in `certo` mode or 1: one never tries to prove it NON_PERDE, one
    works to certify it PERDE only when needed (below);
  - a blocked node (failed job, rejected certificate) or exhausted node (split
    beyond `max_nodi`): (∞, ∞).

Cycles of the manager's graph: a depth-first visit from the root, in the order
of the successors; an arc that returns to a node on the current path is a
repetition, that is a draw, which for G_X is good: it is worth (1, ∞), easy to
prove (the rest of the cycle must hold anyway, and the fixed points decide
that) and impossible to refute by passing there. A first version ignored these
arcs: a node that had only the repeating move came out (∞, ∞) and made its AND
parent unprovable; the policy test on a hand-made graph found it.
Transpositions are counted once per parent (the sums can overestimate, as
always on DAGs).

These numbers **only order the work**: they enter no certificate, and the
closure of the root remains that of the fixed points (11.3, steps 4–5).

### 2.2 Which node: the most-proving node, with flags

From the root one descends choosing, at an OR node that can still be proved
(pn < ∞), the child with minimum pn (on ties, minimum dn, then the order of G);
elsewhere the child with minimum dn. Children that cannot help are skipped:
decided ones, (∞, ∞), with pn = ∞ under a still provable OR, with dn = ∞ under
a node no longer provable. So a hint node is never chosen as long as the root
can still be closed NON_PERDE considering the other open nodes good: this is
rule C9 of the minimal manager, obtained from the numbers instead of from an
optimistic fixed point.

**Flags** (the "virtual equivalence with flag" of proof-number search at the
level of jobs, `research_notes/.../parallel_proof_search.md`): an open node
that has a job decided and not yet consumed is marked; its numbers do not
change, but the descent does not choose it and backs up to the next best
candidate. With L jobs in flight these occupy the L best open nodes, instead of
piling up on the same line; a node never has two jobs in flight, because the
next attempt depends on the result of the previous one. If the descent finds
nothing free and no job is in flight, the first relevant open node with a
finite number is taken (never stop when there is still possible work); if
there is none, the run ends `IGNOTO` as before.

### 2.3 With which budget, and when to split

For the chosen node n:

- **first attempt**: if the last job of a parent of n spent E expansions under
  n without deciding it (column `espansioni` of `figli.txt`), the budget is the
  smallest B0·g^k ≥ 2E (at most `budget_max`); otherwise B0. A job that
  restarted from n with fewer than E expansions would redo the same work as the
  parent and would fail;
- **next attempt** after an `IGNOTO`: budget × g (`--crescita`, 2 normally), up
  to `budget_max`;
- **split** when the last attempt was already at `budget_max` and did not
  decide: n enters G as an internal node, its children become leaves with the
  numbers and expansions that that attempt had for them (2.1), and hence with
  the first budget given by the rule above. A node that has absorbed large
  budgets without converging is split; small ones are never split before
  having tried the long budgets;
- **hints**: a chosen hint node (2.2) receives jobs in `certo` mode, starting
  from the budget of the attempt that found the hint, then as above;
- a `NON_PERDE`/`PERDE` job whose certificate has been lost (M2) is repeated
  with the same budget, as before;
- **beyond `budget_max`**, at most two more attempts (up to `budget_max`·g²),
  only if the node **converges**: the last two attempts ended `IGNOTO` and the
  smaller of the job root's pn and dn went down from the second-to-last to the
  last, that is with more work the worker's proof (or disproof) tree is closing
  instead of widening. Otherwise it is split.

Without `--budget-max` the value is B0·2^(R−1): the same last attempt as the
minimal manager, so that with the usual options the two policies are
comparable. "Budgets that grow where the evidence says the node is close": a
node receives the next, longer attempt only when the descent chooses it, that
is when its numbers are the best for deciding the root; distant nodes stay at
the small budget or are not touched. "Speculation" (`crea
--speculazione si`, off): if no node is free and there is room in the window,
the best node that has a job in flight is split, to give work to the empty
slots; it costs expansions (the job in flight and those of the children
overlap); it is tested (`test_continuo.py`: outcome of the oracle, same jobs
with P = 1 and 3) but not measured on the cluster, and remains off.

### 2.4 Why this way

- The profile (§8) measured that **splitting early costs much more than a long
  attempt that fails**: a goal that one job solves in 12 s required 135 with
  B0 = 10^5. Here the split happens only at `budget_max`, and the children
  already start with budgets proportional to the work the parent spent under
  them.
- Choosing by proof numbers puts the work where it is needed to decide the
  root: an OR node already close to proof does not receive work on its
  siblings; an AND node first receives the child most likely to refute it.
- The numbers come from the worker's own search, which explored that subtree;
  no new heuristic in the manager.

## 3. What is kept from unsolved attempts, and why it is correct

Nothing the manager keeps from an unsolved job enters a certificate without
passing through the verifier. For each thing:

| What | What it is for | Why it cannot make a proof false |
|---|---|---|
| numbers of the root and of the children, expansions per child (`figli.txt`) | ordering the work (2.2), sizing the budgets (2.3) | they are estimates (M1): they only decide which job starts and with which budget; the result of the job is a certificate that the verifier checks in full, whatever the choice that produced it |
| certificates of solved children (6.9) | (a) facts, if the child is or enters G, as before; (b) **lemmas** for subsequent attempts on the same node | (a) they become facts only after `VERIFICA VALIDO` (M1). (b) a lemma is not a fact: it is an input to the worker, which cites it with a `rif` line and an exit; the certificate of the new job is checked with its package, and the verifier rechecks in full every certificate of the closure (CERTIFICATI 4.3, 4.5: "a digest does not replace a certificate"). A wrong lemma produces a rejected certificate, never a false fact |
| expansions spent on a node | when to split | only a threshold |

The lemmas passed to an attempt are exactly the certificates of the children of
the previous attempts on the same node, one per (child, type), the one with the
smallest digest: a set that depends only on the ledger. The lemma file is
content-addressed (`lemmi/<sha>.txt`) and its digest enters the job's `id`:
this is the condition that C6 set for using lemmas without losing determinism.
Files and cited certificates become durable before the `LAVORO` line that names
them; on resumption M2 checks them like any other certificate cited by the
ledger. A job whose lemma file is missing or altered ends with
`ALLARME lemmi_mancanti` and `ESITO ERRORE`.

What is **not** kept: the worker's transposition table and archive. A longer
attempt restarts from zero inside its search anyway, except for the lemmas;
continuing the session of the previous attempt would require a change to the
worker (request in §12).

## 4. No waves: what the continuous manager guarantees

### 4.1 Two loops

- **The physical loop** launches the jobs already decided (`LAVORO` lines) and
  the queued verifications as soon as a slot frees up, collects finished jobs
  (`ESITO`, copy of the certificate, early verifications of the main
  certificate and of the certificates of the children that are in G), packs
  the folders.
- **The logical machine** consumes the results, evaluates G, closes the root and
  decides the next step, which it writes as an all-or-nothing group
  `PASSO <k> <c> <n>` (n lines: one `LAVORO`, or the `NODO` lines of a split).

```
c = 0 (risultati consumati), n = 0 (lavori decisi)
ripeti:
    aspetta che ogni certificato di cui lo stato logico ha bisogno abbia il suo verdetto
    se la radice è decisa in S_c: componi, verifica, fine
    se n − c < L e la politica trova un passo: scrivilo (PASSO k c ...)
    altrimenti se il lavoro numero c+1 (nell'ordine delle righe LAVORO) ha il suo ESITO: consumalo, c += 1
    altrimenti se c = n: fine IGNOTO
    altrimenti: aspetta
```

S_c, the logical state, is built **only from the first c jobs in the order in
which they were decided**: the facts are the verified certificates that are the
main certificate of one of those jobs, or the certificate of a child for a node
of G, or the composition of the root; the history of each node is its attempts
among those c; in flight are the jobs decided and not consumed. A job that
finishes early waits its turn to enter S_c; meanwhile its slot has already
passed to the next job, because decisions are up to L jobs ahead.

### 4.2 The guarantee (fixed sequence)

**The jobs decided, the facts used and the root certificate are a function
only of CONFIG and of the workers' results** (deterministic with budgets in
expansions): they do not depend on P, on timing, on the order in which jobs
finish, nor on interruptions. It is the same guarantee as the waves, with a
window of L jobs in place of the barrier. L is in CONFIG; P is an option of
`esegui` and can be changed from one resumption to the next without changing
anything. Resumption: c restarts from the `c` of the last `PASSO` line, the
first c jobs are consumed again from the ledger and from the packs, and the
machine redoes exactly the steps it would have done without the interruption
(the steps already written are in the ledger, those not written are redone
identically). The state reached from a ledger is valid even if the ledger has
been truncated at any point: it is the state of a machine that stopped there.

The price is "head-of-line blocking": if job c+1 is long, the others finished
after it wait, and with the window full slots can stay free. With L = 2P a
slot stays free only if P jobs decided after job c+1 have all already finished
while it is still running. Measurement (§9.2, §9.3): with jobs up to 3.2·10^7
expansions and L = 2P = 56 free slots were 34%, almost all with the window
full; with L = 6P = 168, 8% (the free sequence 1%). The default value of
`crea` remains 2P; for the pilot 6P is recommended (§10). A wider window means
decisions taken on slightly older information: on x1 L = 56 and L = 168
decided the same jobs.

### 4.3 Free sequence

With `--sequenza libera` results are consumed as soon as they arrive (and jobs
in flight on nodes that have become useless are cancelled:
`ESITO <id> ANNULLATO`). No head-of-line blocking, fresher information.
Guarantee: **the same outcome** of the root (NON_PERDE, PERDE; IGNOTO within
the budget depends on the path), a root certificate always checked in full,
and a resumption that reaches a valid state from the ledger alone (the logical
state after the resumption is that of all recorded results); the certificate
and the jobs can change from one execution to another. The interruption tests
that compare the certificate byte for byte hold for the fixed sequence; for the
free one a dedicated test compares the outcome with the oracle on the graphs
and with the reference under random kills of the manager, and checks every
final certificate elsewhere.

### 4.4 Verifications

Verifications run in the same group of P slots (precedence over new jobs) and
start as soon as a job finishes (early verification of the main certificate
and of the children already in G). The logical machine waits only for the
verdicts of the certificates that the logical state uses: with the window, the
4 s latency of a verification (opening of the verifier's database,
PROFILO_CATENA 9.1) has almost always already passed when the job reaches its
turn.

## 5. Disk

### 5.1 Layout

```
<stato>/                               disco locale del nodo (/scratch_local, fuori da $SCRATCH)
  CONFIG GENERAZIONE LOCK rapporto.txt              ┐
  registro/registro.<g>[.<k>].log                   │ parte durevole: si copia altrove
  registro/istantanea.<seq>.<g>.txt                 │ (dama_gestore esporta)
  certificati/<sha>.txt|.bin   composizione/        │
  lemmi/<sha>.txt                                   ┘
  pacchi/pacco.<g>.<k>.dat     cartelle dei lavori finiti, un record compresso per lavoro
  lavori/<id>.g<g>.tmp/        lavori in corso
```

- **Packs.** After `ESITO`, the copy of the main certificate and the early
  verifications, the job folder (≈10 files: `esito.txt`, `figli.txt`,
  `statistiche.txt`, `configurazione.txt`, certificate, `figli/`, …) becomes a
  zlib record appended to a pack file (64 MB at most), with header
  `PACCO 1 <id> <lunghezza> <sha256>`; the record is synced, then the folder is
  removed. Packs serve for planning (`figli.txt`), for finding the
  certificates of the children when a node enters G or becomes a lemma, and as
  a backup copy for M2 (the main certificate is in the pack too).
- **Final pruning.** Once the root is solved, `esegui --compatta si` or
  `dama_gestore compatta` keep only the closure of the root certificate
  (DESIGN 4.7: all the certificates the proof depends on are kept, exploratory
  ones no longer cited can be removed): every other certificate cited by the
  ledger receives a `POTATURA <sha>` line, then the files, the packs and the
  lemmas are removed.

### 5.2 Why it is safe

- **M2/M4.** A folder is removed only after its record is durable and after
  everything the ledger cites of the job (the main certificate) is in
  `certificati/`. No ledger line cites a pack: losing one can change subsequent
  planning, never the validity of a fact. A result from a previous generation
  (folder in place without `ESITO`, M4) is not packed before its `ESITO`.
- **Interruptions.** Kill in the middle of a record: the truncated record does
  not pass the length or digest check and is ignored; the folder is still
  there and on resumption is packed again (never two valid records for the same
  job). Kill between the record and the removal: the resumption finds the
  folder and the record, and removes the folder. Pruning: the `POTATURA` lines
  are written and synced **before** removing a file; an interruption in the
  middle leaves only extra files, and M2 ignores pruned certificates; pruning
  can be repeated.
- **Nothing cited is ever missing.** The closure of the root certificate is
  not touched; the tests (§11) check that after pruning a resumption proves the
  same root without alarms and that the root certificate is `VALIDO` in a
  folder that contains only what it cites.
- **Two managers (M6).** Pack names contain the generation; an excluded
  manager checks ownership before appending a record.

### 5.3 How much, where, when

Measurements (§9.2, job 36619; l2 is the only long run, 10 minutes at full
load):

| | minimal manager | new manager (packs) |
|---|---:|---:|
| bytes written per 1 000 expansions | 143 | **14.5** |
| bytes per hour, one 28-slot job | ~2.0 GB | **~350 MB** |
| files per hour, one 28-slot job | ~137 000 | **~700–1 300** (certificates of facts and lemmas, lemma files; one pack file every 64 MB) |
| per job in the pack (compressed, children included) | — | ~20 KB |
| `certificati/` (durable part) per hour | ~580 MB | ~260 MB |
| after final pruning (solved goals, §9.2) | 1.7–8 MB, 16–22 files | same |

A month of four 28-slot jobs (the capacity of one node) at the rate of l2:
with the new manager **~1 TB and 2–4 million files** in all (of which ~0.75 TB
of `certificati/`), with the minimal manager ~6 TB and ~400 million files. The
true rate of the campaign depends on how many jobs are solved and on how large
their certificates are: on the openings, with longer jobs and fewer solved,
certificates per hour will be fewer; the estimate must be redone in the pilot
with `stato` and `du` every hour.

Where:

- **State folder on the node's local disk**, outside the job's `$SCRATCH`
  (which the wrapper deletes at the end): for example
  `/scratch_local/<user>/dama/stato/<obiettivo>/`. The manager must run on
  the node that hosts it (the whole manager is local: `fsync` and `flock` on a
  network file system have not been tested).
- **Copy of the durable part every hour** to `/beegfs` (14 TB, shared; the
  retention policy is to be ascertained, DESIGN 3.1): `dama_gestore esporta
  <stato> <dest>` is safe with the manager running (it copies ledger and
  snapshots before the certificates, and every certificate becomes durable
  before a line cites it). With `--pacchi`, with the manager stopped, the copy
  restarts exactly where it was. The node's scratch has no copies: it is the
  operational copy (DESIGN 4.7).
- **`/work` (50 GB for the whole project)**: only binaries and, at the closure
  of each goal, the compressed closure of the root certificate (a few MB per
  12–13 piece goal; much more for the opening) and the ledger. Neither the
  state nor its hourly copy fits there.
- **When**: `esporta` every hour (or at every snapshot) and at the end of every
  PBS job (before the 48-hour limit); `compatta` + copy to `/work` at the
  closure of a goal.

## 6. Restart: snapshots and ledger compaction

`esegui --istantanea N` writes every N ledger lines (and at the end of the
run) a snapshot `registro/istantanea.<seq>.<g>.txt`: the reread state (all
lines up to `seq`) in one JSON line, plus two caches (the class of each node
of G, which depends only on CONFIG; the signature — size and date — of each
certificate whose digest the manager has checked or written), plus the SHA-256
digest of everything. After the snapshot the ledger continues in a new segment
(`registro.<g>.<k>.log`) and the ledger files and snapshots covered by the
**second-to-last** valid snapshot are removed.

- **Integrity.** A snapshot with a wrong digest is discarded (and this is said
  on stderr); the previous one is used, and the lines after it are still
  there. A snapshot that contains lines of an excluded generation (C15) is also
  discarded: there exists a ledger of a higher generation that starts at a
  sequence ≤ `seq`. If no snapshot is valid and the ledger no longer starts
  from 1, the manager stops (code 6): corruption is always detected, like a
  wrong line in the middle of the ledger.
- **Interruptions.** The snapshot is a durable write (tmp, fsync, rename,
  fsync of the folder); compaction removes only files covered by two durable
  snapshots; an interruption leaves extra files, never missing ones.
- **M2 on resumption.** A certificate whose signature coincides with that of
  the snapshot is not reread; `--controllo-completo` rereads them all. This is
  the only guarantee that is loosened, and only slightly: an alteration that
  preserves size and date of the file escapes the check on resumption, but not
  the complete verification of the composition (M7), which rereads every
  certificate of the closure.

Two other caches, which depend only on content and therefore cannot go stale:
the references of each certificate (they are in the content, which the digest
names) and, for the `pn` policy, the already-read `figli.txt` of each finished
job (the packs are not decompressed again). On resumption the ledger files
entirely covered by the snapshot are not read (the last line suffices), and
`certificati/` is scanned only once.

Measurement (`bench/riavvio.py`, job 36629, cpu05 almost idle: synthetic state
with 200 000 jobs, 100 000 upper nodes, one 5 KB certificate every two jobs —
100 000 files, 494 MB —, ledger of 700 000 lines (92 MB) for onde and 900 000
(100 MB) for pn, root already solved, so `esegui` restarts and closes
immediately; seconds for the whole restart, in parentheses the `avvio` phase:
rereading, M2, service):

| | onde | pn |
|---|---:|---:|
| whole ledger, every certificate rehashed (the minimal manager) | 14.4 (10.6) | 26.8 (12.2, plus 11.6 of rereading the packs) |
| from the snapshot, M2 by signatures | **7.2** (3.3) | **11.2** (4.5, plus 3.0) |
| from the snapshot, `--controllo-completo` | 9.0 (5.1) | 12.9 (6.3, plus 3.0) |
| writing a snapshot | 4.2 | 6.7 |

The restart costs half or less, but remains linear in the size of the state
(loading the JSON, one `stat` per certificate, for pn reconsuming the first c
jobs): at 10^7 jobs it would be minutes, not hours. To go further one would
need an on-disk state consulted without loading it all (§14).

## 7. Several managers on different nodes

Each goal or sub-goal has its own state folder (DESIGN 8 ter), on the local
disk of the node working on it; no file is shared for writing between two
folders. A manager uses only: its own files, the executables and the database
read-only (`/work`, `/scratch_local`). To move a goal to another node:
`dama_gestore esporta <stato> <dest> --pacchi` with the manager stopped, then
`esegui` on the new node (the executables and the database must be at the same
paths, which CONFIG records with their digests). To use the results of another
goal (for example a PERDE for G_Y as an exit of a NON_PERDE for G_X,
CERTIFICATI 4.2) it would be enough to copy its certificates and pass them as
lemmas: this is not implemented.

## 8. The 9- and 10-piece leaves

DESIGN 8 quater: the 9- and 10-piece database is trusted and the leaves of the
proof that rest on it are counted. The manager counts the distinct positions
of the `foglia` ("leaf") records in the closure of the root certificate (text
and binary), by number of pieces, and writes it in `rapporto.txt` and in
`stato`:

```
foglie_9_10 <n9> <n10> totale <n> per_pezzi <pezzi:n,...>
```

`stato --foglie` gives the same count on the union of the certificates of all
current facts (an upper bound before the root is solved).

## 9. Measurements against the minimal manager

All with the binaries of commit d979b8d in the production build (job 36617:
`g2-solver` cascadelake+lto+pgo, `g2-verify`, `g2-egdb_tool`), database 2–10,
28 slots, `--esecutore servizio`, 4 GiB table, **recommended search options**
(LABORATORIO_1 §4: mobility + evaluation, ε = 1/4, 2 GiB archive). "onde"
(waves) is the minimal manager with the profile's corrections; "pn" the new
manager with `--sequenza fissa`, window 2P = 56, lemmas; "pn lungo" (long)
adds `--budget-max` = 32·B0 (the minimal manager reaches 2·B0). Every root
certificate was checked by `dama_verify cert` in an empty folder with only the
closure (column "isolated verification"), then the folder was pruned
(`dama_gestore compatta`) and restarted: always the same certificate, no
alarm.

### 9.1 Base set (job 36617, cpu05 free)

With the recommended options the goals of the profile's mini-pilot have become
easy: 7–32 jobs, 12–22 s, almost all start-up (service, first classification)
and tail; the two managers run the same jobs or almost.

| Goal | onde: s, jobs, expansions | pn: s, jobs, expansions | Root certificate (onde / pn) |
|---|---|---|---|
| s1 | 12, 9, 0.21 M | 12, 9, 0.21 M | same |
| s2 | 12, 9, 0.08 M | 12, 9, 0.08 M | same |
| m1 | 18, 30, 2.45 M | 22, 32, 2.82 M | 7 files 706 KB / 16 files 943 KB |
| m2 | 13, 26, 0.94 M | 13, 26, 0.94 M | same |
| m3 | 12, 8, 0.16 M | 12, 8, 0.16 M | same |
| m4 | 12, 7, 0.05 M | 13, 7, 0.05 M | same |

`pn lungo` and `pn libera` give the same numbers within ±2 s. Reading: on
goals that close in a few tens of jobs the policy does not matter; what matters
is the fixed cost (service start-up 3–4 s, verifications of 4 s). The real
comparison is in the large goals.

### 9.2 Large goals (job 36619, cpu05 shared: load 16–27 out of 112)

B0 = 10^6, D = 2, limit 10 minutes. "IGNOTO" is the share of expansions spent
in jobs finished without a result (the 89–96% figure of the profile).

| Goal | Manager | Outcome | Time (s) | Jobs | Expansions | in IGNOTO jobs | Free slots | Disk, peak | Disk after pruning | Root closure | Leaves 9 / 10 pieces |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| l1 | onde | NON_PERDE | 38 | 49 | 25.1 M | 84% | 68% | 15.9 MB / 466 files | 1.7 MB / 16 | 7 files, 1.65 MB | 1 084 / 580 |
| l1 | pn lungo | NON_PERDE | 41 | 55 | 46.8 M | 79% | 65% | 6.8 MB / 61 | 3.1 MB / 16 | 7 files, 3.00 MB | 2 633 / 1 807 |
| l3 | onde | NON_PERDE | 28 | 64 | 22.3 M | 45% | 48% | 48.1 MB / 688 | 3.3 MB / 19 | 10 files, 3.15 MB | 2 777 / 1 885 |
| l3 | pn lungo | NON_PERDE | **18** | 45 | **11.4 M** | **18%** | 46% | (below the 20 s of sampling) | 3.3 MB / 19 | 10 files, 3.15 MB | 2 777 / 1 885 |
| x1 | onde | NON_PERDE | 57 | 74 | 60.5 M | 72% | 69% | 57.1 MB / 853 | 8.1 MB / 22 | 13 files, 8.0 MB | 8 489 / 6 640 |
| x1 | pn lungo | NON_PERDE | **40** | 63 | 53.7 M | 76% | 69% | 11.6 MB / 80 | 7.9 MB / 26 | 17 files, 7.8 MB | 8 295 / 6 988 |
| x2 | onde | NON_PERDE | 24 | 49 | 27.8 M | 63% | 57% | 54.8 MB / 662 | 4.5 MB / 17 | 8 files, 4.4 MB | 4 041 / 3 216 |
| x2 | pn lungo | NON_PERDE | 23 | 50 | 28.4 M | 61% | 47% | (below the 20 s) | 4.6 MB / 17 | 8 files, 4.4 MB | 4 041 / 3 216 |
| l2 | onde | not closed in 10 min | 609 | 3 053 decided, 2 622 finished | 2.30 G | 97% | 8% | 329 MB / 22 859 | — | — | — |
| l2 | pn lungo | not closed in 10 min | 609 | 727 decided, 708 finished | 3.99 G | 98% | 29% | **58 MB / 211** | — | — | — |

What one sees:

- **Time**: pn lungo closes l3 in 18 s instead of 28 with half the expansions
  and an `IGNOTO` share of 18% instead of 45%; x1 in 40 s instead of 57; x2
  even; l1 a bit worse (one long attempt too many: 46.8 M expansions against
  25.1 M). On goals that a long job solves, "longer attempt instead of
  splitting" pays.
- **Wasted work**: the `IGNOTO` share does not go below 60–80% when several
  attempts are needed: with doubling, the failed attempts cost as much as the
  last one, and the worker starts again from zero (§12, request 1).
- **l2** (the only truly hard goal): the minimal manager split it wide (1 962
  nodes of the upper graph, 318 facts, 3 053 jobs of 1–2 M), pn kept it narrow
  (231 nodes, 41 facts, jobs up to 32 M: 87 of 8 M, 55 of 16 M, 57 of 32 M);
  neither decided a child of the root in 10 minutes. With pn the node did 74%
  more expansions in the same time (long jobs: fewer start-ups, fewer
  verifications) but left 29% of the slots free: for 4 395 slot-seconds out of
  5 100 the window was full and the oldest job not yet consumed was still
  running (head-of-line blocking, 4.2). Hence the measurement of §9.3.
- **Disk**: for the same time pn writes 5.7 times fewer bytes and 100 times
  fewer files (l2: 58 MB in 211 files against 329 MB in 22 859), despite having
  done more work: per expansion, **14.5 bytes per 1 000 expansions against
  143**.
- **Memory** (PSS of the manager's tree, peak): l2 pn 131 GiB, onde 110 GiB;
  maximum RSS of a worker 14.3 GB with the 32 M jobs (7.2 GB with the 2 M
  ones). With long jobs and a 4 GiB table, 28 workers fit in the job's 190 GB
  only because they do not all reach the maximum at the same time (§10).
- **Root certificate**: of similar size (same closure in l3 and x2); the count
  of the 9–10 piece leaves is in the report: from a few hundred to ~15 000
  positions per goal, that is the proof of a 12–13 piece goal rests largely on
  the unverified 9–10 piece database.

### 9.3 Window and order (job 36621, cpu05 shared: load 11–25)

Final code except for the back-arc rule of 2.1 (found afterwards: it changes
the estimates only on upper graphs with repetitions). l2 with 15 minutes, x1;
pn with `--budget-max` 32·B0 and window 2P = 56, 6P = 168, or free sequence.

| Goal | Manager | Outcome | Time (s) | Jobs | Expansions | in IGNOTO jobs | Free slots | Disk, peak | Root closure |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| x1 | onde | NON_PERDE | 54 | 74 | 60.5 M | 72% | 70% | 57.1 MB / 853 files | 13 files, 8.0 MB |
| x1 | pn, L = 56 | NON_PERDE | **39** | 63 | 53.7 M | 76% | 69% | 20.4 MB / 86 | 17 files, 7.8 MB |
| x1 | pn, L = 168 | NON_PERDE | **39** | 63 | 53.7 M | 76% | 69% | 11.6 MB / 80 | 17 files, 7.8 MB (the same as L = 56) |
| x1 | pn, libera | NON_PERDE | 44 | 60 | 49.0 M | 75% | 75% | 13.5 MB / 67 | 14 files, 7.0 MB (a different one, `VALIDO`) |
| l2 | onde | not closed in 15 min | 906 | 9 185 decided | 3.87 G | 98% | 7% | 552 MB / 56 699 | — |
| l2 | pn, L = 56 | not closed | 908 | 1 097 decided | 5.90 G | 97% | **34%** | 116 MB / 237 | — |
| l2 | pn, L = 168 | not closed | 912 | 1 599 decided | **8.34 G** | 97% | 8% | 136 MB / 400 | — |
| l2 | pn, libera | not closed | 910 | 1 680 decided | **8.75 G** | 97% | **1%** | 133 MB / 324 | — |

- **The 6P window removes almost all of the head-of-line blocking** (34% → 8%
  free slots on l2) without losing the guarantee of the fixed sequence; the
  free sequence gets to 1%. In the same time pn with L = 168 does **2.15 times
  the expansions** of the minimal manager, with a quarter of the bytes and a
  hundredth of the files.
- On l2 no configuration decides a child of the root in 15 minutes. The
  minimal manager has 5 174 upper nodes, 763 facts and 9 185 jobs of 1–2 M; pn
  300–400 nodes, 52–63 facts, jobs up to 32 M (106 of 32 M with L = 168). The
  rule "beyond `budget_max` if it converges" never triggered.
- The share of expansions in `IGNOTO` jobs stays at 97–98% on a goal not
  closed, as is obvious: until the root is decided, almost all the work is in
  jobs that have not closed their own node (the same in the minimal manager).

## 10. Recommended settings for the pilot

| What | Value | Why |
|---|---|---|
| policy | `crea --politica pn` | §9: less time and fewer expansions where a long attempt suffices, 2× the work in the same time on the hard goal, disk ÷4–10 |
| sequence and window | `--sequenza fissa --finestra 168` (6P with P = 28) | §9.3: free slots from 34% to 8% while keeping jobs and certificate reproducible; the free one (1%) only if the reproducible certificate is not needed |
| initial budget B0 | 10^6 expansions | the fixed cost per job (start-up from the service ~0.2 s, one 4 s verification, ~20 KB) must be spread over a few seconds of search (PROFILO_CATENA §8) |
| `--budget-max` | 32·B0 = 3.2·10^7 | jobs up to ~1 minute; beyond, two more attempts only if the node converges (2.3) |
| `--crescita` | 2 | doubling is the classical compromise between lost attempts and overshoot |
| initial depth D | 1 or 2 | gives work to all slots immediately; the policy then splits only at `budget_max` |
| `--lemmi` | `si` | §3; zero cost when there are no solved children |
| `--speculazione` | `no` | not measured useful |
| workers per job | 28, one per core of the job | memory: with jobs of 3.2·10^7 and a fixed 4 GiB table the PSS peak measured with 28 is 131 GiB (§9.2): it fits in the 190 GB with little margin. With the new worker of `docs/LAVORATORE_PER_LAVORO.md` (`--opzioni-lavoratore "--mib-tabella-max 4096 ..."`, table proportional to the budget) a 10^7 worker fits in ~1.7 GB |
| admission by memory | `esegui --memoria-gb 180` (190 GB job) | a job starts only if the estimated memory of the jobs and verifications in progress stays below the limit (model M(B) of LAVORATORE_PER_LAVORO §6); it changes only when jobs start, not which ones |
| execution | `esegui --esecutore servizio --pacchi si --istantanea 20000` | |
| at closure | `--compatta si` (or `dama_gestore compatta` after copying what is needed) | |
| copy | `dama_gestore esporta` every hour to `/beegfs`; compressed closures to `/work` | §5.3 |

## 11. Tests

`manager/tests/run_all.sh` now includes `test_continuo.py`, and all suites also
run with the new policy (`DAMA_GESTORE_CREA="--politica pn
--finestra 4"`). No existing test has been weakened; three have been adapted to
what changes place with the packs, without removing checks:

- `test_invarianti.py`, `precedente`: the `richiesta.txt` of a job is read from
  its folder **or from its pack** (`comune.leggi_file_lavoro`);
- `test_invarianti.py`, `alterato`: "remove every copy" of a certificate now
  also removes the copies in the packs (`comune.rimuovi_copie_nei_pacchi`), so
  the test still checks the exclusion and the re-execution;
- `test_interruzioni.py`: the counts of events and alarms come from the reread
  state (snapshot plus ledger) instead of from the text of the ledger, which
  with compaction no longer starts from 1; without snapshots the numbers are
  the same as before, and hence so are the random sequences of armed points.
  With the `pn` policy the crash points `pacco` and, if active, `istantanea`,
  `compatta`, `potatura` are added.

Corrections found by the tests during development: M5 (opposite facts) looks at
every verified fact of the ledger, not only those the logical state uses
(`test_invarianti.py`, `conflitto`); the temporary folders of jobs still in
progress when the root closes are removed immediately (`test_continuo.py`,
`pacchi`); the leaf count uses the same key for text and binary; back arcs are
worth (1, ∞) (2.1).

**Results on the cluster** (job 36629, cpu05, 16 cores; the six modes in
parallel, each with at most 2 workers; database 2–8 for `reali`):

| Mode (`DAMA_GESTORE_CREA` / `DAMA_GESTORE_ESEGUI`) | Suite | Outcome |
|---|---|---|
| — / — (minimal manager) | grafi, reali, iniezioni, invarianti, interruzioni, continuo | 6/6 OK |
| — / `--esecutore servizio` | grafi, reali, invarianti, interruzioni | 4/4 OK |
| `--politica pn --finestra 4` / — | grafi, reali, iniezioni, invarianti, interruzioni | 5/5 OK |
| `--politica pn --finestra 4` / `--esecutore servizio` | grafi, reali, invarianti, interruzioni | 4/4 OK |
| `--politica pn --sequenza libera --finestra 3` / — | grafi, reali, iniezioni (the others compare certificates byte for byte) | 3/3 OK |
| `--politica pn --finestra 4` / `--istantanea 25 --compatta si` | grafi, reali, iniezioni, interruzioni | 4/4 OK |

In the interruptions with pn: 90–100 executions with armed crash points per
scenario, among them 4–16 kills in the middle of a pack record, always the
same outcome and the same root certificate as the reference, `VALIDO`
elsewhere, no orphan worker. `test_continuo.py` on the cluster: all parts OK
(the `speculazione` part was added after the job and passed locally). Locally
(WSL, scale 0.25, 15 kills) the same suites passed after every change.

## 12. Requests to the worker (`solver/`)

The manager works with today's worker (commit d979b8d: `risolvi`, `servizio`,
`--lemmi`, `figli.txt`). Two small requests, in order:

1. **Resume an attempt instead of restarting it.** Options
   `--salva-sessione <file>` (at the end of the job, `IGNOTO` too: the archive
   of witnesses and, optionally, the table entries) and `--riprendi-sessione
   <file>` (a job on the same node, goal and mode starts from there). Why: with
   doubled budgets the sum of the failed attempts is about as much as the last
   attempt, and today it is all repeated work (§9); the lemmas recover only the
   children already certified. Correctness: the archive contains only
   unconditional results from which the worker extracts certificates that the
   verifier checks in full; the table entries are estimates. Determinism: the
   file is a deterministic function of the previous job; the manager would put
   its digest in the `id` (as for lemmas, C18).
2. **Grandchildren's numbers for the split**: the manager can already ask for
   `--profondita-dati 2`, but the cost per job is not measured; if it is small,
   a split could give numbers and initial budgets to the next level too.
   Request: measure it (it is worker code).

On the trusted-code side the proposal of PROFILO_CATENA 9.1 remains
(`dama_verify` in service mode): with the window the 4 s latency per
verification is no longer on the critical path, but the CPU is.

## 13. How to reproduce

From the root of the working copy, with Git Bash, one job at a time, label
`gestore2`. The binaries are built from commit d979b8d (the other agents modify
`solver/`, `egdb*/` and `verify/` in the working copy):

```sh
git archive --format=tar -o manager/bench/cluster/head_gestore2.tar d979b8d solver core egdb egdb_raw verify docs/REGOLE.md
W="/c/Program Files/Git/usr/bin/bash.exe"
D="manager solver core egdb egdb_raw verify ref corpus scripts docs"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 28 110 190 manager/bench/cluster/gestore2_01_pilota.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 28 115 190 manager/bench/cluster/gestore2_02_grandi.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 16 110 64 manager/bench/cluster/gestore2_03_test.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 28 85 190 manager/bench/cluster/gestore2_04_pn.sh $D
```

- `gestore2_04_pn.sh`: l2 and x1 (`bench/minipilota_pilota_l2.txt`) with window
  2P, 6P, free sequence and minimal manager.

- `gestore2_01_pilota.sh`: builds `g2-solver` (cascadelake, lto, pgo),
  `g2-verify`, `g2-egdb_tool` in `$BUILD/bin`; base set with the recommended
  options (`bench/minipilota_pilota.txt`) in four configurations.
- `gestore2_02_grandi.sh`: large goals (`bench/minipilota_pilota_grandi.txt`).
- `gestore2_03_test.sh`: `manager/tests/run_all.sh` in six modes in parallel
  (each at most 2 workers) and `bench/riavvio.py`.

The tables of §9 are regenerated with
`python3 -I -B manager/bench/confronto.py _cluster/gestore2/<job>/mp_*` (and `mpg_*`).
Locally (WSL, at most 2 workers): `manager/tests/run_all.sh`, with
`DAMA_GESTORE_CREA="--politica pn --finestra 4"` for the new policy.

## 14. Limits and open problems

- **Attempts still restart from zero** inside the worker: the lemmas keep only
  the children already certified. This is request 1 of §12. With budgets that
  double, the share of expansions in `IGNOTO` jobs cannot go much below half on
  the nodes that require several attempts.
- **Numbers in worker units.** The estimates come from the jobs' `pn`/`dn`,
  which depend on the initialization (with the recommended options, mobility
  and evaluation): they are not expansions. Nodes never worked and without
  parent data are worth (1, 1) and are therefore chosen early (breadth-first
  exploration of the initial frontier). It works, but it is not calibrated.
- **Head-of-line blocking** of the fixed sequence (4.2): with jobs of very
  different duration slots can stay free; the free sequence removes it at the
  price of the non-reproducible certificate.
- **Manager memory**: the logical state keeps in memory the `figli.txt` of
  every consumed job (a few hundred bytes per job); at 10^7 jobs that is GB.
  For the campaign only the last attempt per node needs to be kept.
- **Cost per decision**: numbers and selection are recomputed over all of G at
  every step (O(|G|)); with G of 10^5 nodes and 10^6 steps an incremental
  update along the chosen path will be needed.
- **File signature in M2** (6): an alteration that preserves size and date
  escapes the check on resumption (not the final verification).
- **Linear restart** (6): the snapshot halves the time but must be loaded in
  full; at 10^7 jobs one would need an on-disk state consulted in pieces (for
  example an index per node), and one `stat` per certificate would need to be
  replaced by a sampled check with periodic complete checking.
- **Hard goal not closed**: on l2 no configuration decided a child of the root
  in 15 minutes; pn's advantage there is measured as work done and disk, not as
  closing time.
- **Shared node** in jobs 36619 and 36621 (load 11–27 from another user):
  pessimistic absolute times; the comparisons were made in the same job, one
  after the other.
- **`esporta --pacchi` with the manager running** can copy a job folder in the
  middle of packing: do it with the manager stopped.
- **Reuse across goals** (a PERDE for G_Y as an exit of a NON_PERDE for G_X)
  not implemented (§7).
