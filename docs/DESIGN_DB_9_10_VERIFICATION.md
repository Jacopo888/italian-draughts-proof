# Verifying the 9- and 10-piece database: design

Status: design, 2026-11-22. Nothing here is implemented except the probe tool `tools/progetto_db/` (not trusted,
§7). Nothing in `verify/`, `egdb_raw/`, `core/`, `ref/`, `docs/REGOLE.md` was changed. Reference documents:
`docs/COHERENCE_SCAN.md` ("the specification"), `docs/COHERENCE_SCAN_FAST.md`, `docs/COHERENCE_SCAN_RESULTS.md`,
`docs/LEAVES_9_10.md`, `docs/CERTIFICATE_SPEC.md`, `docs/DESIGN.md` 2 and 8 quater.

Conventions: those of the specification. Values V/P/S are for the side to move (V win, P draw, S loss). Slice
names are `wm wk bm bk` digits as in the scan reports (`docs/LEAVES_9_10.md` uses the database's `bm bk wm wk`).
"Position" always means position with its side to move. Each statement is marked **[proved]** (argument in this
document or in the specification), **[measured]** (job id in §7) or **[estimate]**.

---

## 0. The decision, on one page

**Target: (A), all of it.** Complete coherence of every 9- and 10-piece slice of the full database
`kingsrow2 98caf23f…c985`, for both goals at once, ending in the existing summary line
`esito COMPLETA_FINO_A 10`. By the existing rule (specification 5.5) this discharges
`PREMESSA COERENZA kingsrow2 98caf23f… obiettivo W` and `… obiettivo B`, the only premise the two proofs carry. The
proofs, their certificates and the checker are not touched, nothing has to be re-composed or re-verified, the
Black leaf count is not needed, and any later proof on the same database is covered too.

**Method: an extended table, checked locally** (*tabella estesa*).

1. A dense solver (not trusted) writes one value V/P/S for **every** position with 2–10 pieces: S for a position
   without moves, Kingsrow's value for a valid leaf, and for every position the database excludes (capture for the
   side to move, capture for the other side, side to move not stored) its exact value given those leaves. It works
   slice by slice in dependency order and inside a slice by configuration of the men, so that only king moves are
   cyclic; each cyclic part is one in-memory array.
2. A small trusted pass reads the table and checks **one local condition per position** (§1.2): the entry agrees
   with the rule or the database where they speak, and it is closed under the moves of the trusted generator,
   looking only at the entries of the position's successors. No fixed point, no expansion graph, no node limit.
3. The pass emits unit and slice reports in the existing format (a few added lines, §3), composed by the existing
   `compose_units` and `scansione riepilogo`.

**The idea in plain terms.** The scan asks, for each leaf, whether the excluded positions below it are safe, and
answers by building and solving their whole component — again for the next leaf. But "safe for X" is a property of
the position alone (specification, lemma 2). So write the answer for every excluded position once, in a table
indexed by position; then nobody has to *trust* how the table was computed, because *checking* that a set is closed
needs, for each position, only its successors' entries. It is the proofs' own method — a closed set, cycles
allowed, checked locally by regenerating the moves (DESIGN 2.2) — with the set written as a dense table instead of
a list of records.

**Why it is faster.**

- At 9–10 pieces only 12 % / 11 % of the positions are valid leaves; 88 % / 89 % are excluded (54 % / 61 % capture
  to move, 22 % / 22 % capture for the other side, 12 % / 7 % side not stored) **[measured, 37723]**. The fast
  engine solves 20–100 excluded nodes per position scanned, in graphs of up to 10^7 nodes, and does
  ≈ 11,000 positions/s/thread (COHERENCE_SCAN_FAST 11.1): 45 days + 7 months on 4 × 28 threads, with failing units.
- The dense method touches each position a bounded number of times whatever the size of its component: in the
  prototype the solver expands each undecided excluded position 1.02–1.18 times (at most 12 sweeps), then the check
  visits each position once **[measured, 37722, 37723]**.
- Prototype, solve **and** check, per position and thread: 0.83 / 1.04 / 1.37 µs at 6 / 7 / 8 pieces, against
  1.40 / 1.47 µs of the fast engine at 6 / 7 pieces (campaign averages) and 2.07 µs on the same 8-piece slice
  **[measured, 37722]**; at 9 pieces 1.56 µs on the kings-only slice 0405 (7.07·10^9 positions, 12 sweeps, 0
  violations, 0 table inconsistencies) **[measured, 37723]**. 161 slices with 2–8 pieces reproduce the stored scan
  reports line for line, and 247,789 excluded positions have exactly the value of the scan's own solver.
- Work to do: 4.00·10^12 positions at 9 pieces and 1.72·10^13 at 10 (exact counts, §5.1; the 4.8·10^12 and
  2.2·10^13 of COHERENCE_SCAN_FAST 12 were round figures).

**What becomes trusted** (§4): about 900 lines in `verify/` — a table reader with digests, the per-position check, an
enumeration by white men / black men / kings, the added report lines and their composition. The solver, the table
layout and the scheduling are **not** trusted. Validation: the new engine must reproduce all 304 stored reports of
2–8 pieces field by field (the precedent of the fast engine), plus fault injection.

**Expected cluster time, both colours, 4 jobs × 28 threads** **[estimate, basis in §5.2]**: 2–8 pieces again with
the new engine (needed, and it is the validation) ≈ 4 hours; 9 pieces ≈ 1 day; 10 pieces ≈ 4.5 days; in all
**≈ 6 days of wall time** with the trusted pass in the symmetric modes of the specification 1.7, **≈ 9 days**
with every orientation scanned. The 9-piece result (which covers 82.0 M of the 148.2 M 9/10-piece leaves of the White
proof) is complete within the first day or two.

**Main risks.** (1) A violation exists at 9–10 pieces: then the premise is false as stated and the design reports
where (§6.3); nobody has ever checked this database (SOURCE_COMPARISON_GILBERT 7). (2) Out-of-core cost: every
9-piece table fits in memory (at most 62 GB), but the seven largest 10-piece tables (154–411 GB each, 1.67 of the
2.15 TB) do not fit together with what they read; the rates above were measured in memory (§5.3, open question
1). (3) All four jobs on one node share 56 physical cores: two threads on a core give 1.12–1.22 times one
**[measured, 37726]**, so the 112 threads are worth about 65. (4) New trusted code, small but new.

**Cheapest experiment that could falsify the design**: run the prototype that already exists, unchanged, on a
9-piece slice with two men and its closure — 0423: 5.3·10^10 positions, 1.3·10^11 with the closure, about 2 hours
of one 28-thread job, under 60 GB — and look at three numbers: table inconsistencies (must be 0), µs per position
(must stay under 3), sweeps (must stay in the tens). If one fails at 9 pieces with men, the 10-piece estimate is
void. The probes did this only for the kings-only slice 0405 (§7.2); a probe of 0414, with one man, was started
(job 37728, §7.3), but its result was not recorded here (a probe job is limited to 60 minutes). The first experiment
that tests risk (2) needs the production store: the largest 9-piece slices read from files (§6.4, 1).

---

## 1. What is established

### 1.1 Objects

- D: the valid positions with at most N = 10 pieces and 1–5 pieces per colour. succ, κ ∈ {`SM`, `F(v)`, `NF`},
  `non_perde_X`, L_X as in the specification 1.1 (same generator, same leaf predicate, same reader).
- **The table.** A function E : D → {V, P, S}. It is *defined* as "what the table reader returns for q" (§2.1):
  whatever the files contain, E is one function of the position; the check below is a statement about that function.
- For q ∈ D: **nl_X(q)** ⇔ (tratto(q) = X and E(q) ≠ S) or (tratto(q) ≠ X and E(q) ≠ V). For a position s in which
  the side to move has no pieces (it arises only as the successor of a capture of the last piece; succ(s) = ∅):
  nl_X(s) ⇔ tratto(s) ≠ X.
- By lemma 1 of the specification a successor of q ∈ D is in D or is such a position.

### 1.2 The check, per position

For every q ∈ D:

- **K0** (the table says what the rule and the database say). κ(q) = `SM` ⇒ E(q) = S. κ(q) = `F(v)` ⇒ E(q) = v.
- **K** (closure). If κ(q) ≠ `SM`, for X = W and X = B with nl_X(q):
  tratto(q) = X ⇒ some s ∈ succ(q) has nl_X(s); tratto(q) ≠ X ⇒ every s ∈ succ(q) has nl_X(s).

A failure of K at a valid leaf is a **violation for X** (the scan's violation, 1.3 below). A failure of K0, or of K at
an excluded position, is a **table inconsistency**: a fault of the solver or of the files, never of the database; the
unit is `FALLITA`.

### 1.3 Theorem

**Hypotheses.** (H1), (H2), (H3) of the specification 1.5, with the enumeration of §2.4 for (H3). (D4) K0 and K hold
for every q ∈ D, for one and the same function E (§3.2: one digest per table over all the reports).

**Statement.** For each X the set S_X = { q ∈ D : nl_X(q) } ∪ { s : the side to move has no pieces and is not X } is
closed in the sense of DESIGN 2.2 **without using the database**, and contains L_X (every valid leaf with at most
10 pieces labelled "X does not lose"). Hence X has a strategy that avoids defeat from every such leaf.

*Proof.* **[proved]** L_X ⊆ S_X: for q ∈ L_X, K0 gives E(q) = v and nl_X(q) is then `non_perde_X(q)` by definition
(CERTIFICATE_SPEC 1.4). Closure: let q ∈ S_X ∩ D. If κ(q) = `SM`, K0 gives E(q) = S, so nl_X(q) means tratto(q) ≠ X: the
opponent is to move without moves, the condition "all moves" is empty. Otherwise K gives the condition of DESIGN
2.2 with successors satisfying nl_X, each of which is in S_X (in D, or the opponent to move without pieces). The
positions of the second kind have the opponent to move and no moves. When X is to move in S_X the condition is an
existence, so X is never to move without moves inside S_X. A finite game from S_X ends with the opponent unable to
move; an infinite one is a draw. ∎

**Corollary 1 (it is hypothesis (H4) of the specification).** Under K0 and K at the excluded positions,
nl_X(u) ⇒ NL_X(u) for every excluded u: { u ∈ U(s) : nl_X(u) } is a post-fixed point of Φ_X on U(s) (its terminals
are judged exactly as in the specification 1.3, by K0), hence contained in the greatest fixed point Z_X(s). So K at a
leaf q implies C_X(q): **zero violations in the dense pass imply zero violations in the sense of the
specification**, for any table that passes; the theorem 1.5 and the discharge rule 5.5 apply as they are. **[proved]**

**Corollary 2 (the reports are the same).** If moreover E is the exact value at the excluded positions (the value of
the specification 3.2), then nl_X(u) ⇔ NL_X(u) by the duality used there, K at a leaf is C_X(q), and the value
recomputed from the successors' entries is the diagnostic of the specification 3.1: the fields `violazioni` and
`discordanze_normativa` are those of the reference engine, also when they are not zero. Exactness is **not** a
hypothesis of the theorem; it is what the validation of §4.2 tests. **[proved; exactness measured on 161 slices]**

### 1.4 Excluded positions, cycles, draws, one colour, symmetry

- **Excluded positions** are ordinary entries of E; nothing is expanded. A position whose side to move has a capture
  has all its successors in slices with fewer pieces. The others (capture for the other side; side not stored;
  unknown value) move quietly: a man move leads to another configuration of the men of the same slice or, by
  promotion, to another slice with the same number of pieces; a king move stays in the same configuration.
- **Cycles and draws.** K is a closure condition, so a cycle of excluded positions from which the opponent cannot
  leave towards a loss of X is accepted, as the greatest fixed point accepts it (specification 1.3). The solver
  produces P exactly there (§2.2). The won/lost pair that is really a draw (specification 2.5) is accepted as before:
  K0 keeps the leaves' labels, and K holds for the player who "does not lose" in both.
- **Slices that store one colour** (29 of the 30 normalised 9-piece slices, 14 of the 21 at 10 pieces;
  SOURCE_COMPARISON_GILBERT 4d): the positions with the other colour to move are `NF non_coperta` for the checker,
  hence excluded positions here, with a table entry computed by the solver and checked by K (12 % of the 9-piece
  positions, 7 % of the 10-piece ones **[measured]**). No value of the database is ever read for them.
- **Symmetry.** The table is stored once per normalised key (§2.1), and the reader applies T (specification 1.7)
  to the other positions. So E ∘ T = E **by construction**, in every mode. The check can run (a) in full mode —
  every orientation and side enumerated and checked, no symmetry lemma used — or (b) in the modes `meta` / `coppia`
  of the specification 1.7, where the report of the mirrored slice is derived: lemma 3 then needs (S1), (S2) as
  today and, in addition, E(T(q)) = E(q), which holds by construction. Choice in §5.4.
- **Positions with a colour without pieces** are never table entries: they occur only as successors with the
  piece-less colour to move, judged by the rule (1.1).

### 1.5 What is not established

As in the specification 1.6: nothing about the truth of V and S labels, nothing about completeness. New: nothing about
the solver. A wrong solver gives table inconsistencies (unit `FALLITA`) or, if it is merely too pessimistic at
excluded positions, false violations — never a false "0 violations" (corollary 1).

---

## 2. The computation

### 2.1 The table store

- **Keys**: exactly the database's keys, including the ones Kingsrow leaves out: (normalised material, colour),
  normalised as in EGDB_FORMAT 3.3 (Black has more pieces, or as many and at least as many kings; a self-mirrored
  material is stored with Black to move only). A position is brought to its key with T when `needs_reversal` says
  so — the decision the reader already takes.
- **Index inside a key** (§2.4): white men (colex rank of their set among squares 5–32), black men (colex rank among
  the squares 1–28 not holding a white man), kings (as `MenKings`: set among the squares free of men, then colours).
  Valid placements only, so the table of a key has exactly `slice_size` entries. **The index is not trusted for
  soundness**: E is by definition what the reader returns, so a wrong index gives another function E, which then
  fails K0/K or passes them honestly. It must only be total (out of range ⇒ `FALLITA`).
- **Entry**: 2 bits, 1 V, 2 P, 3 S; 0 = never written (reading it ⇒ `FALLITA`).
- **Files**, per key, on a node's local disk under `…/dama/tabelle/<n>/<bm><bk><wm><wk>-<b|w>/`: `tabella.e2` (raw,
  mapped read-only), `impronte.bin` (SHA-256 of each 1 MiB of `tabella.e2`), `manifesto.txt`:

  ```
  TABELLA-ESTESA 1
  chiave <bm><bk><wm><wk> <b|w>
  voci <slice_size>
  foglio 1048576
  impronte <SHA-256 of impronte.bin>
  ```

  The **digest of the table** is the SHA-256 of `manifesto.txt`. The reader checks `impronte.bin` against the
  manifest when it opens the table and each 1 MiB against `impronte.bin` the first time the process touches it;
  a mismatch is `FALLITA`. Who wrote the manifest does not matter.
- **Size** (2 bits per entry, normalised half): 2–8 pieces 0.08 TB, 9 pieces 0.50 TB, 10 pieces 2.15 TB
  **[computed]**. All-kings tables compress 3× with `zstd -1`, tables with men 5–18× **[measured, 37722]**; compression
  is used only for archiving, outside the trusted code.

### 2.2 The solver (not trusted)

Order of the slices: by number of pieces; with the same pieces by number of men (a promotion leads to a slice with
one man less). Inside a slice, a **task** is a tile of men configurations: a range of white-men sets times a range
of black-men sets, each range being the sets that share their highest squares. A white man's move lowers the colex
rank of its set and a black man's move raises the rank of the black set, so the tiles form a DAG; a task is ready when
the tiles it reaches by one man move are done. Slices that fit in memory (every slice up to 9 pieces, 14 of the 21
tables at 10) are a single task, as in the prototype.

Why tiles and not single slabs: a lookup that crosses the normalisation (after a capture or a promotion the other
side may become the one with more pieces or more kings) lands in a table whose *white* men are the image of our
black men, so a white slab of ours is spread over all the slabs of that table. With a tile, such a read is one
contiguous piece per white-men set of the target, of the size of the tile's other range; the ranges are chosen so
that these pieces are at least about 1 MiB.

For a task, in memory (both colours):

1. classify every position (the scan's `classify`, or any faster equivalent); S for `SM`; the database value for a
   leaf (sequential decoding: the database index is also "men first", EGDB_FORMAT 4.3);
2. side to move has a capture: minimax of the successors' entries, all in tables already sealed;
3. the other excluded positions: sweeps "V if a successor is S for the opponent; the minimax of the successors when
   all are known", until a sweep changes nothing; the remaining ones are P.

Step 3 is the least fixed point of the two attractors of the specification 3.2 with the rest drawn, i.e. the exact
value **[proved there]**. In the prototype (whole slices as one task, in index order): at most 12 sweeps, 1.02–1.18
expansions per undecided position **[measured]**; in tile order a man move always leads to a tile already done, so
the sweeps are left with the king moves alone. The exact value is unique, so **the table, hence its digest, is a function of the
rules and of the database only**: two solvers, two runs or two machines must produce the same digests.

Freedom the solver has, because it is checked: a faster generator (`core/`), the fast reader (`egdb/`), any order,
any parallelism. Its only obligations are exactness (tested, §4.2) and resumability (a journal of finished tasks;
a task rewrites its own index range).

### 2.3 The checker (trusted): one unit

A unit is an index range of one slice (§2.4), as now. For each position q of the unit, each side:

1. `classify(q)` — the fast engine's function, unchanged (`has_capture`, `has_quiet_move`, steps 2–6 of
   CERTIFICATE_SPEC 3.3 over `FastReader`): counters `posizioni`, `senza_mosse`, `foglie`, `escluse_*`, `valori_*`;
2. e = E(q) from the store; K0;
3. unless `SM`: successors as the fast engine takes them (`quiet_moves` without a capture, `Generator::successors`
   with one); their entries from the store (or the rule, 1.1); K for X = W, B; the minimax of the entries;
4. leaf: `etichette_non_perde`, `violazioni` (K failed), `discordanze_normativa` (minimax ≠ v), example lines as now;
   excluded: K failed or minimax ≠ e ⇒ table inconsistency.

(The equality "minimax = e" at excluded positions is stronger than K and is not needed by the theorem. It is
required because an exact table satisfies it, it makes the diagnostic at the leaves meaningful, and with it any
change of a single entry is detected at that entry.) The unit records the digest of every
table it opened. Memory: the mapped tables (page cache) and a few MB per thread; no structure grows with the slice
or with any component.

### 2.4 Enumeration (hypothesis H3)

New class next to `MenKings` (specification 4.2): placements ordered by white men, black men, kings, **valid
placements only**. Index = offset(A) + rank(B | A) · K + rank(kings), where offset(A) is the sum over the preceding A
of C(28 − a, bm) · K, a = white men of A on squares 5–28, K = C(32 − m, k) · C(k, wk). The argument for completeness
is the one of the specification 4.2: the unit visits every counter of its range once, builds a position by "next set
/ next word", recomputes the index from the masks and compares it with the counter (`errori_indice`), and
`compose_units` requires the units to tile [0, size) and the valid positions per side to equal `slice_size` of
`egdb_raw` — two independent counts. The report fields `collocazioni` and `collocazioni_non_valide` are computed from
the formulas (C(32, n) · n!/(…) and its difference from the enumerated positions).

Why not keep `MenKings`: its order mixes the colours of the men, so two ranges of it can depend on each other under
man moves (no DAG of ranges), and at 9–10 pieces 48 % of its indices are invalid placements (men on the promotion
row; 76 % for 5050) **[computed]**. With white men first the same file order serves the solver's DAG and the
checker's units, and reads are by contiguous pieces (§5.3). For the slices that fit in memory `MenKings` would do,
as in the prototype; one enumeration for all slices keeps the trusted code single.

---

## 3. Formats and the chain to the final statement

### 3.1 Reports

Unit and slice reports keep every line of the specification 5.1–5.2 with the same meaning; the version becomes 2
(`SCANSIONE-FETTA 2`, `SCANSIONE-UNITA 2`) and these lines are added:

```
motore denso 1                         after `database_ridotto`
enumerazione bianche_nere_dame 1
tabelle <k>                            before `impronta`: the tables opened, sorted by key
tabella <bm><bk><wm><wk> <b|w> <digest>      (k lines)
incoerenze_tabella <j>                 K0 failures, K or minimax failures at excluded positions; j > 0 ⇒ FALLITA
```

`espansioni_normativa` (declared statistics) becomes `grafi 0 nodi <excluded positions> max 0 patte <excluded with
entry P> non_coperti <non_coperta + sconosciuto>`. `compose_units` additionally requires all units of a slice to
give the same digest for the same key, and copies the union of the `tabella` lines.

### 3.2 Summary and discharge

`scansione riepilogo --pezzi 10` on a folder with the 400 version-2 slice reports of 2–10 pieces (304 + 60 + 36):
the existing conditions (every slice present, intact, `COMPLETA`, `conteggio OK`, `errori_indice 0`, one database,
one rules digest, one tool, `violazioni W 0 B 0`), and in addition **one digest per table key over all the
reports**; it prints `tabelle <count> <SHA-256 of the sorted list of keys and digests>`, then, as today,

```
esito COMPLETA_FINO_A 10
SCARICATA COERENZA kingsrow2 98caf23f… obiettivo W pezzi_max 10
SCARICATA COERENZA kingsrow2 98caf23f… obiettivo B pezzi_max 10
```

The 304 slices of 2–8 pieces are scanned again by the new engine: the 9-piece check reads table entries of
positions with fewer pieces (captures), and those entries must themselves have been checked. The stored 304 reports
(`/work/<user>/dama/scan/campagna/db10`, COHERENCE_SCAN_RESULTS) are the oracle of §4.2, not part of the chain.

### 3.3 From the artefacts to the statement about the two proofs

1. `dama_verify cert` on each principal with `--db kingsrow2 db_2_10`: `VALIDO` and
   `PREMESSA COERENZA kingsrow2 98caf23f… obiettivo W` (resp. B) — already obtained, not repeated.
2. `egdb_tool verifica` passed on the folder with manifest `98caf23f…` (H2; `misure/2026-11-13_db_2_10_verifica`,
   on cpu01's copy: 192 CRCs, complete decoding, 19 minutes). The manifest is built from names, sizes and the expected
   CRCs, not from the bytes read (`egdb_raw/README.md`), so the verification is repeated on the home node's copy
   before the campaign.
3. The summary of 3.2 with `COMPLETA_FINO_A 10` and the same `98caf23f…`: 10 is the largest number of pieces of that
   database, so by the specification 5.5 both premises are discharged. Behind the summary: (H1) the generator,
   (H3) by the reports' counts, (H4) by corollary 1 from (D4); (D4) is "every unit `COMPLETA` with
   `incoerenze_tabella 0`" plus "one digest per key".

A third party re-checks with: the sources of `verify/`, `egdb_raw/` (to rebuild `dama_verify`, whose SHA-256 the
reports name), the database (117 GB), and either the sealed tables (2.7 TB raw; 0.5–0.9 TB compressed) or nothing
else — the tables can be recomputed with any solver, and must come out with the digests printed in the summary
(§2.2). Then: `scansione esegui --motore denso` on the 400 slices, `riepilogo --pezzi 10`, compare the three final
lines and the `tabelle` line. The digests recorded along the chain: executable, rules, database manifest and
restricted manifest (existing lines), plan and unit digests (existing), table digests (new).

### 3.4 The manifests `7a46c08f…` and `98caf23f…`

Settled as follows.

- For the two proofs the question does not arise: their premise names `98caf23f…`, and the summary of 3.2 is on
  `98caf23f…` from 2 to 10 pieces.
- For certificates written with the 2–8 folder (LEAVES_9_10 §5; not used by this design, kept as the reserve of
  §6.3): adopt the rule proposed in the specification 5.5, as a rule on paper, no code needed. *A summary
  `COMPLETA_FINO_A n` that prints `database_ridotto n <h_n>` discharges `PREMESSA COERENZA kingsrow2 <h'> obiettivo X`
  for every database h' whose largest number of pieces is n and whose manifest is h_n.* Reason **[proved, given the property of
  `egdb_raw` stated in the specification 5.5]**: by lemma 1 a scan up to n pieces reads only positions with at most n pieces, and `egdb_raw`
  answers for them from the files with at most n pieces alone, so every report is the same on both folders.
- The fact that was missing **[measured, on the cluster]**: the summary of the 304 slices
  (`misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`) prints
  `database_ridotto 8 7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d`, and so do all 73
  8-piece reports in `/work/<user>/dama/scan/campagna/db10`. So the premise of the 2–8-database certificates of
  LEAVES_9_10 §5 **is** discharged by the existing 2–8 scan under this rule; no re-scan on the 2–8 folder is needed.

---

## 4. Trusted-base delta and validation

### 4.1 What becomes trusted

| new or changed, in `verify/` | lines (estimate) | why it must be trusted |
|---|---|---|
| table reader: manifest, digests per MiB, mapping, key (normalisation as `egdb_raw`), lookup | ≈ 220 | every unit must read the same function E; a silent read error would be a silent wrong entry |
| enumeration white men / black men / kings, with index (§2.4) | ≈ 200 | (H3); the index only as part of the bijection check |
| dense unit: the loop of `scan_unit` with K0, K, minimax instead of `Solver<G>::check_leaf` | ≈ 250 | (D4) |
| report lines, `compose_units`, `riepilogo`: digests per key (§3) | ≈ 200 | "one function E" |

Reused unchanged: `movegen.cpp` (generator and mask functions), `fast::classify`, `FastReader`, the kingsrow2 adapter,
`scan_units.cpp` composition, plans, locks, the summary's existing checks. **Not** trusted: the solver, sealing
(writing manifests), compression, staging, scheduling. Not needed any more for 9–10 pieces: `Solver<G>`, the shared
memo, the expansion limit. For comparison the fast engine added ≈ 2,060 + 1,980 trusted lines.

What a reviewer of the new code has to believe is short: the reader returns the bytes the digest covers; the
enumeration is a bijection (checked at run time against its own counter and against `slice_size`); the loop evaluates
K0 and K as written in §1.2. The theorem then needs no property of the table.

### 4.2 Validation

1. **The 304 slices of 2–8 pieces, full database** (the precedent of the fast engine): each dense slice report must
   equal the stored one in every field except the declared statistics (`eseguibile`, `thread`, `secondi`,
   `espansioni_*`) and the added lines. Mechanical, in `ctest` for 2–5 pieces and as the first stage of the campaign for
   6–8. Prototype: 161 slices equal on the 14 engine-independent lines **[measured]**.
2. **Table against the scan's solver**: every excluded position of every slice with 2–6 pieces, and random ones at
   7–9, must have the exact value of `Solver<DamaGraph>::solve`. Prototype: 247,789 positions, 0 different **[measured]**.
3. **Fault injection, database side**: the fake tables of the specification 7 and a real 2–5 database with one lie:
   the same violations, the same example lines as the reference engine, in units with random boundaries.
4. **Fault injection, table side**: on every slice with 2–4 pieces, every single-entry change of the table (each
   position, each other value): the unit that holds the position must fail (K0 at a leaf or a position without
   moves, the minimax equality at an excluded one). A truncated table, a changed byte in `tabella.e2`, `impronte.bin`
   or the manifest, a table of another database, two units with different digests for one key, an entry 0: all
   refused. A table that is closed but not exact (a drawn cycle written as won/lost): accepted by the unit, and the
   false violations it causes at the leaves are reported as violations (never the converse, corollary 1).
5. **Enumeration**: bijection between counter and index on every slice with 2–5 pieces and on 10^6 random positions
   per slice up to 10 pieces; size equal to `slice_size` for all 210 normalised slices; the mirrored orientation.
6. **Two solvers**: the tables of 2–7 pieces computed by the production solver and by the plain prototype of
   `tools/progetto_db` must have the same digests.
7. **9–10 pieces, where nothing is known**: the 48.7 M leaf checks of LEAVES_9_10 §4.2 (0 violations) are consistent;
   random excluded positions whose component the scan's solver can still solve are compared with the table; the
   first finished 9-piece slices are also run with the fast engine on single units for comparison of the unit reports.

---

## 5. Cluster plan

### 5.1 Sizes **[computed, exact; checked against the 8-piece total of the campaign]**

| pieces | slices (normalised) | positions, both sides | table, normalised half | largest slice, positions per side |
|---|---|---|---|---|
| 2–8 | 304 (159) | 6.45·10^11 | 0.08 TB | 2222: 1.54·10^10 |
| 9 | 60 (30) | 4.00·10^12 | 0.50 TB | 2322, 2223: 1.24·10^11 |
| 10 | 36 (21) | 1.72·10^13 | 2.15 TB | 2323: 9.47·10^11; 3223, 2332: 8.2·10^11; 3232: 7.1·10^11 |

76 % of the 10-piece positions are in slices with 4 or more men, where a men configuration holds at most 7.5·10^6
king placements; the largest cyclic array is the kings-only slice 0505 (1.6·10^10 entries per side, 8 GB).

### 5.2 Time **[estimate]**

Basis: (a) prototype, 28 threads on a free node, per position and thread **[measured]**: check 0.48 / 0.57 / 0.71 µs
and solve 0.34 / 0.47 / 0.66 µs at 6 / 7 / 8 pieces; at 9 pieces, on 0405, check 0.75 µs and solve 0.81 µs; (b)
composition and single-operation times of all 96 slices on random positions **[measured]**: 4.4 / 4.2 successors
per position at 9 / 10 pieces, a trusted capture generation ≤ 1.0 µs for the 54 % / 61 % of positions that have
one, index 50 ns per successor; (c) two threads on one core **[measured, 37726]**: 28 threads on 14 cores take 244 s
for what 28 threads on 28 cores do in 137–149 s, so a thread that shares its core runs at 0.56–0.61 of the rates
above.

Planning figures: check **1.0 µs**, solve **1.0 µs** per position and thread at 9–10 pieces (the solver with the
trusted generator, as in the prototype; a faster generator would lower it), and **65 effective threads** for the
four jobs on one node (112 × 0.58). The 1.0 µs is above what was measured at 8–9 pieces (0.64–0.75 check, 0.53–0.81
solve) because the slices with many men spend more in the trusted capture generation.

| stage | thread-seconds | wall time |
|---|---|---|
| 2–8 pieces, solve (half) + check of every orientation | 6.45·10^11 × ≈ 0.95 µs ≈ 6·10^5 | 2.6 h |
| 9 pieces, solve (half) + symmetric check | 2.00·10^12 × (1.0 + 1.0) µs = 4.0·10^6 | 17 h |
| 10 pieces, solve (half) + symmetric check | 8.59·10^12 × (1.0 + 1.0) µs = 1.7·10^7 | 3.1 days |
| every orientation checked instead (9 and 10) | + 1.06·10^13 × 1.0 µs = 1.1·10^7 | + 1.9 days |

With a margin of 1.5 for input/output, sealing, restarts and a node that is not free: **≈ 6 days** (symmetric),
**≈ 9 days** (every orientation); 9 pieces complete after about 1.2 days. The same computation with the fast
engine was estimated at 45 days + 7 months (half with symmetry) and was not feasible (units failing above 2·10^7
nodes).

### 5.3 Placement, memory, disk, units

- **One home node** (cpu03 or cpu05: 7.4 TB free on the local disk each **[measured]**), all four jobs on it. Reasons:
  the store (2.7 TB) is on a local disk; a compute node does not see the other nodes' disks **[measured, 37723:
  `/scratch_cpuNN` exists only on the login node]** and `/work` has 12 GB; the four jobs share the page cache; PBS
  neither pins nor confines **[measured: `Cpus_allowed_list 0-111`]**, so 4 × 28 threads are exactly the node's 112
  logical CPUs. `/beegfs` is not mounted on the compute nodes and `ssh` between them is refused **[measured, 37726]**.
- **Store**: `/scratch_local/<user>/dama/tabelle/` (persistent, like the campaign states; not the job's
  `$SCRATCH`, which the wrapper deletes). Reports, plans, locks, manifests, journals: `/work/…/scan/denso/` (text,
  < 1 GB).
- **Jobs**: each of the four runs the same worker, 28 threads, `mem` 110 GB, 48 h, re-submitted until nothing is
  left. The worker takes, in this order: a ready solver task; a check unit of a sealed slice. Locks with a
  heartbeat as in the specification 5.2. Check units exist as soon as the first slice is sealed and are
  independent of each other, so the 112 threads never wait: the solver's DAG limits only the solver.
- **Units**: check units of at most 2·10^9 positions per side (≈ 500 at 9 pieces, ≈ 2,200 at 10 in the symmetric
  modes; a few minutes each on 28 threads); solver tasks of at most 4 GB of table. A killed job loses at most its
  unit or task; a unit or task done twice gives the same bytes.
- **Memory**: up to 9 pieces a slice, the tables it reads and the database files it needs are all in the page cache
  (largest 9-piece table 62 GB). At 10 pieces the 9-piece tables a slice reaches by captures (4–8 tables, at most
  ≈ 300 GB) stay in the page cache as far as they fit and are otherwise read by pieces like the rest; the 10-piece
  tables (its own, and the ones one promotion away) are read by tiles. Private memory: solver ≤ 3 GB per thread (its tile and the pieces it reads),
  ≤ 90 GB per job; checker a few MB per thread. The kings-only slices are single arrays (0505: 8 GB). This is why the
  four jobs want the same node: they share one page cache.
- **Disk and reads**: all tables stay on disk until the end (2.7 TB). A task or unit reads its own index range and
  ≈ 10–15 dependency pieces of similar size: about 10–15 times its own size, 2.1 TB × 15 ≈ 30 TB over the 10-piece
  stage, i.e. about 100 MB/s on average against 0.9 GB/s of the disk **[measured]**; most of it is served by the page
  cache (300 GB were cached on the node during the probe). A random read costs 3.3 ms **[measured]**: the plan must
  not depend on small random reads from tables that are not in memory, hence the tiles of §2.2.
- **Order, most valuable first.** 2–8 pieces (validation; hours). 9 pieces: solver by number of men, check units
  behind it; `riepilogo --pezzi 9` ⇒ `COMPLETA_FINO_A 9`, which by the theorem with N = 9 already covers every
  9-piece leaf (82.0 M of the White proof's 148.2 M; 12 % of them draws). 10 pieces: by number of men; the slices
  the proofs use most (5050, 4150/5041, 4141: men-heavy) come **last** in the dependency order, and their closure
  under promotion is all 36 slices, so no subset of the 10-piece stage gives an earlier statement about them.
- **Failures.** Unit `FALLITA` for a read or digest error: re-stage, redo. `incoerenze_tabella > 0`: a solver fault:
  stop that slice, fix, recompute the slice and every table that read it (the journal knows), redo their units; no
  report of a `FALLITA` unit enters a composition. A violation: §6.3. The node is lost: the store is lost with it —
  the 9-piece tables (0.5 TB) are copied once to a second node through the login node's mounts when 9 pieces are
  complete; the rest is recomputed (solver time only).

### 5.4 Symmetric or full check

The solver always works on the normalised half. For the trusted pass: the modes `meta` / `coppia` (specification
1.7, already implemented and tested, `riepilogo --accetta-derivate`) halve it; the owner's standing decision for
2–8 pieces was the full mode. Proposal: 2–8 in full mode (it must reproduce reports made that way); 9–10 first in
the symmetric modes, which gives the earliest `COMPLETA_FINO_A 10`; then, on the same sealed tables and while
nothing else waits, the full mode as a second pass, after which the summary needs no `--accetta-derivate`. The
full pass of a mirrored slice reads the table through T, against the file order: for the slices larger than memory
it needs a unit that enumerates the stored orientation and checks q and T(q) together (≈ 50 more trusted lines);
open decision 5.

---

## 6. Alternatives, risks, open questions

### 6.1 Alternatives rejected

- **The fast engine with a larger or persistent memo** (COHERENCE_SCAN_FAST 13.1 a, c). Still one graph per leaf; the
  memo that never forgets *is* a table indexed by position, and once it exists the graphs are not needed. As it
  stands: months, failing units.
- **Local retrograde per component inside the existing engine** (13.1 b). Same computation as §2.2 step 3, but its
  result would be trusted as computed. Here it is checked.
- **(B) one solver run per used leaf, 2–8 database only** (LEAVES_9_10 §5–6). Measured: ≈ 20 days per colour without
  sharing, ≈ 16 TB of certificates, ≈ 2.5 % of the 10-piece leaves (drawn king endings) not closed in 60 s and 4 of 5
  of those not in 600 s; then both proofs must be re-composed with 1.5·10^8 exits and verified again, and the Black
  set is not even counted yet. Sharing would help the easy part; the hard part is exactly what a dense computation
  does well and a proof search badly. It never yields the premise, only these two proofs.
- **(B) label-guided closure of the used leaves** (LEAVES_9_10 §6). The union is not bounded below the full space
  (60 % of the 10-piece leaves are draws; sets still doubling per move pair at the caps); it needs the same table to
  be efficient, and then the full table is cheaper to argue about than a subset.
- **Independent retrograde of all values from the rules alone**, compared with Kingsrow. Stronger (truth of every
  label, not only coherence), but the fixed point then runs over all positions with deep win/loss propagation and
  needs un-move generation; several times the work, for a statement the proofs do not need. The checker of §2.3 would
  verify such a table too, with K0 weakened to "`non_perde_X` of the label ⇒ nl_X": kept as the tool for §6.3.
- **Certificates in the format of CERTIFICATE_SPEC for the closed set.** 2·10^13 records.

### 6.2 Risks

See §0. In addition: the scratch disk's deletion policy is not known (DESIGN 3.1) and the store must live there for
one to two weeks; a second user filling the home node slows everything (a free node was assumed).

### 6.3 If a violation is found

Confirm it with the reference engine on that position (`scansione dettaglio`, one thread; COHERENCE_SCAN_RESULTS,
"errori trovati"). A confirmed violation means the premise is false for this database: the summary says
`VIOLAZIONI`, and the result about the two proofs stays "coherence assumed at the affected pieces". Then, in order:
list every violating leaf (the dense unit can write all of them, not only 20 examples); intersect with the used
leaves (`foglie_db`); if the proofs do not rest on them, the remaining gap is exactly "the proofs' used leaves are
in a closed set", which the same checker establishes on a table recomputed with the offending labels replaced
(K0 weakened as in 6.1) — to be specified only if needed.

### 6.4 Open questions, by how much they could change the plan

1. **Out-of-core behaviour at 10 pieces.** The tiles of §2.2 and the reads of §5.3 are designed, not measured. If
   the reads turn out small and random (3.3 ms each), the 10-piece stage slows by an unknown factor. First real
   measurement: the largest 9-piece slices, run from files with the page cache limited. It decides whether the
   tiling needs refinement before 10 pieces.
2. **Is the database coherent at 9–10 pieces?** Unknown by construction. Changes the outcome, not the method (§6.3).
3. **One node or several.** Measured: no shared disk of the needed size is writable from the compute nodes (the
   `/work` file system has 13 TB free, the project's quota on it is 50 GB), and no node reaches another. With the
   store on a shared disk — a temporary quota of about 3 TB on `/work`, to be asked of the administrators — the four
   jobs could run on four nodes with one thread per core: 112 effective threads instead of about 65, the times of
   §5.2 divided by 1.7, if NFS sustains the reads (not measured).
4. **Solver with men, at scale.** Sweeps were measured up to 7 pieces with men and to 9 pieces with one man; the
   task DAG keeps man moves out of the sweeps, but the count inside the largest king arrays (0505, 1.6·10^10 entries)
   is extrapolated from 0405.
5. **Symmetric or full trusted pass** (§5.4): owner's decision; costs about 3 more days.
6. **Where the format lives**: version 2 of the reports as proposed, or a separate report kind next to version 1.
   Affects `riepilogo` only.
7. **Keeping the tables** after the campaign (0.5 TB compressed, on the Drive with the proofs) or only their digests.
8. The Black proof's leaf count: irrelevant for this design; still worth running `job_nero.sh` for the record.

---

## 7. Measured and assumed

Probe tool: `tools/progetto_db/denso.cpp` (links `verify/` and `egdb_raw/` unmodified; whole slices in memory, table
indexed with `MenKings`, both orientations solved, no symmetry). Label `progetto-db`, nodes cpu03 and cpu04 with no
other job, 28 threads, full database `98caf23f…`. Results under `/work/<user>/dama/sol/progetto-db/out/<job>/`.

### 7.1 Job 37722 (`job_denso.sh`, 7 min 26 s)

Every slice with 2–6 pieces, the closure of 1312 (7 pieces), the kings-only slices up to 0404 (8): 161 slices,
1.07·10^10 positions. Digest of the results `016f89a0…fff9` (`digest.txt`).

- 161 of 161 slices: the 14 engine-independent lines (`posizioni` … `discordanze_normativa`) equal to the stored
  reports of the 2–8 campaign. Violations 0, diagnostic mismatches 0.
- Table: K0 failures 0, K failures 0, "minimax ≠ entry" 0, undefined entries 0.
- 247,789 random excluded positions solved with `Solver<DamaGraph>`: 0 values different from the table.
- Per position and thread, by pieces (sums over the slices):

  | pieces | slices | positions | leaves | capture to move | capture for the other | sweeps (max) | expansions per undecided | solve µs | check µs | fast engine µs |
  |---|---|---|---|---|---|---|---|---|---|---|
  | 5 | 44 | 2.79·10^8 | 65 % | 22 % | 13 % | 6 | 1.019 | 0.34 | 0.41 | 0.40 |
  | 6 | 70 | 4.85·10^9 | 55 % | 29 % | 16 % | 7 | 1.025 | 0.34 | 0.48 | 1.40 |
  | 7 | 5 | 4.08·10^9 | 35 % | 47 % | 18 % | 7 | 1.043 | 0.47 | 0.57 | 1.47 |
  | 8 | 1 (0404) | 1.47·10^9 | 22 % | 62 % | 16 % | 10 | 1.115 | 0.66 | 0.71 | 2.07 (0404) |

  (fast engine: `riepilogo` of the 2–8 campaign, 713,135 / 678,642 positions/s/thread at 6 / 7 pieces; 0404 in 109 s.)
- 0404 whole: 71.6 s (solve 34.5, check 37.1) against 109 s of the fast engine.
- Compression of the tables (2 bits per placement and side, `zstd -1`): 0404 3.0×, 0303 4.6×, 1312 5.0×, 0412 5.6×,
  1122 17.8×.

### 7.2 Job 37723 (`job_nove.sh`)

47 min. Digest of the results `347d59b2…9a91`.

- **Composition of the 9- and 10-piece slices**: 100,000 random valid placements per slice, both sides, all 60 + 36
  slices (`stima.tsv`), weighted by the exact number of positions of each slice:

  | | 9 pieces | 10 pieces |
  |---|---|---|
  | valid leaves (V / P / S) | 11.9 % (9.2 / 2.5 / 0.3) | 11.1 % (5.3 / 5.3 / 0.5) |
  | excluded: capture for the side to move | 54.4 % | 60.7 % |
  | excluded: capture for the other side | 21.8 % | 21.6 % |
  | excluded: side to move not stored | 11.9 % (in 58 of the 60 slices) | 6.6 % (in 28 of the 36 slices) |
  | without moves | 51 of the 1.92·10^7 sampled positions (both counts) | |
  | unknown value | 0 in the sample | 0 in the sample |
  | successors per position (after a capture / quiet) | 4.39 (0.62 / 3.77) | 4.16 (0.71 / 3.45) |
  | captures by pieces taken: 1 / 2 / 3 / 4 | 82 / 16 / 1.9 / 0.1 % | 80 / 17 / 2.3 / 0.2 % |
  | quiet successors: king move / man move / promotion | 63 / 32 / 6 % | 62 / 32 / 6 % |

  Single-thread times on these random positions (cold caches; an upper bound for a sequential pass): trusted capture
  generation 0.82–1.16 µs per position that has a capture (median of the slices 1.00), quiet moves 0.15–0.39 µs per
  position that has none (median 0.24), index 30–72 ns per successor (median 49). Their sum for 0405 is 1.06 µs per
  position; the prototype's sequential check of the same slice, table reads included, took 0.75 µs.
- **The prototype on 0405 (9 pieces, 4 white kings against 5 black kings, one colour stored) and its closure**:
  39 slices, 2.31·10^10 positions; violations 0, mismatches 0, K0 / K / minimax failures 0; the 38 slices with at
  most 8 pieces equal to the stored reports; 61,302 excluded positions equal to the scan's solver (37 of them at 9
  pieces, none skipped).

  | slice | positions | leaves | capture to move | other side | not stored | sweeps | expansions per undecided | excluded with value P (of all positions) | solve s | check s | µs per position, solve + check |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | 0305 (8) | 1.18·10^9 | 24 % | 60 % | 16 % | — | 5 | 1.04 | 5.0 % | 24.7 | 29.0 | 1.28 |
  | 0314 (8) | 5.15·10^9 | 26 % | 56 % | 18 % | — | 7 | 1.05 | 8.9 % | 96.9 | 118.4 | 1.17 |
  | 0413 (8) | 5.15·10^9 | 24 % | 57 % | 18 % | — | 9 | 1.08 | 26 % | 105.1 | 118.0 | 1.21 |
  | **0405 (9)** | **7.07·10^9** | 7.7 % | 69 % | 16 % | 7.7 % | **12** | **1.18** | 22 % | 205.7 | 188.9 | **1.56** (0.81 + 0.75) |

  0405 is the first 9-piece slice found coherent with the rules: every one of its 545,177,068 leaves keeps its
  label, both goals (by a tool that is not trusted). Its 1.65·10^9 undecided positions were settled in 12 sweeps.
- 0414 (one black man, 3.1·10^10 positions) was started in the same run and cut by the time limit: job 37728, §7.3.
- Table of 0405 (2 bits per placement and side): 1.77 GB, `zstd -1` 0.49 GB (3.6×).
- **The node**: `Cpus_allowed_list 0-111` inside a 28-core job (PBS does not pin); 2 sockets × 28 cores × 2 threads,
  CPUs i and i + 56 on the same core; 503 GB, 300 GB of it page cache at the time; no `/scratch_cpuNN` on the
  compute node (those mounts exist on the login node only).
- **Local disk** (`/scratch_local`, 20 GB, direct I/O): write 1.3 GB/s, read 0.94 GB/s; 2,000 random 64 KiB reads:
  3.3 ms each.

### 7.3 Jobs 37726 (`job_nodo.sh`, cpu04, 9 min) and 37728 (`job_0414.sh`, cpu03)

- **What a compute node reaches** (37726): its own `/scratch_local` and `/work` (NFS from the login node; the file
  system has 13 TB free, the project's quota is 50 GB). No `/beegfs`, no `/scratch_cpuNN`, no `/net`;
  `ssh` to cpu03 and cpu05: `Permission denied (publickey)`.
- **Two threads on one core** (37726): the prototype on every slice with 2–6 pieces (5.14·10^9 positions), 28
  threads. On CPUs 0–27 (28 cores): 152 s, repeated 139 s (the three passes 149 s and 137 s). On CPUs 0–13 and
  56–69 (14 cores, both threads of each): 248 s (passes 244 s). So 28 threads on 14 cores do 0.56–0.61 of the work
  of 28 threads on 28 cores: a second thread adds 12–22 % to a core.
- **The prototype on 0414** (37728): the job was started; its result was not read before this design was set aside and
  is not recorded here.

### 7.4 Read on the cluster, no job

- `database_ridotto 8 7a46c08f…946d` in all 73 8-piece reports of `/work/<user>/dama/scan/campagna/db10` (§3.4).
- Free space on the local disks (login node's mounts): cpu02 6.3 TB, cpu03 7.4 TB, cpu04 4.1 TB, cpu05 7.4 TB.
- `/beegfs` (14 TB, 275 GB used) is mounted read-only on the login node and absent on the compute nodes (37726).

### 7.5 Assumed, not measured

- That the per-position costs measured in memory up to 9 pieces hold at 10 pieces from files (open question 1).
- That the rates measured with 28 threads on 28 cores scale to 56 cores of the same node (memory bandwidth and the
  shared caches were not loaded beyond 28 threads); only the second thread per core was measured.
- That the home node is otherwise free and its local disk is not purged for two weeks.
- The line counts of §4.1.
- That no violation exists (the plan's time; not its correctness).
