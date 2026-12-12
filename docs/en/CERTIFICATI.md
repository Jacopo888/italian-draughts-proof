> English translation of docs/CERTIFICATI.md as of commit c3577c1. The Italian original is the authoritative text.

# Proof certificates — specification, format version 1

Status: draft 1, phase 2 of `docs/DESIGN.md`. Date: 2026-11-12.

This document is enough on its own to write:

- the certificate **checker** in `verify/` (C++20, trusted base, DESIGN 2.4);
- the fixed-point **reference oracle** in `ref/` (Python 3, standard library only);
- the certificate **producers** (solver, manager, tools), which are not trusted.

Only `docs/DESIGN.md` prevails over this document. Where DESIGN leaves room, the choices made here are listed in section 9 with their reason.

The document contains no code. The forms "must", "must not", "may" are binding.

---

## 0. Conventions

- The two players are called **W** (White) and **B** (Black), as in the FEN of `INTERFACCIA_CLI.md`. Caution: in the FEN and throughout this document `B` is **Black**.
- For a goal G_X (X ∈ {W, B}) one writes **Y** for the opponent of X.
- `succ(q)` is the set of legal successors of q. In draughts it is given by the trusted generator `verify/` (a move is identified by the position it produces, REGOLE 5.5), so it is a set without repetitions.
- "Without moves" means `succ(q) = ∅`. The side to move without moves **loses** (DESIGN 2.1, REGOLE 6.1).
- Values of a position from the point of view of the side to move: **V** (wins), **P** (draw), **S** (loss).
- The states of a claim G_X on a node are those of DESIGN 2.2: **NON_PERDE** ("does not lose"), **PERDE** ("loses"), **IGNOTO** ("unknown"). IGNOTO has no certificate.
- Binary integers: unsigned, **big-endian**. Digests: **SHA-256**.

---

## 1. The abstract model

The core of the checker is written against this model and knows nothing of draughts. This way it is tested on small hand-written graphs (section 8) and then instantiated on the real positions.

### 1.1 Game graph

An **instance** is given by:

1. a set of **nodes**, each with a key that identifies it;
2. a function `tratto(q) ∈ {W, B}` (side to move);
3. a function `succ(q)`: finite set of nodes (possibly empty);
4. a **database oracle** (1.2), possibly absent;
5. a predicate `nodo_valido(chiave)`: true if the key denotes a node of the instance.

The model does **not** require the sides to move to alternate along the edges, nor the graph to be acyclic; self-loops (q ∈ succ(q)) are also allowed. The checker must not assume alternation, acyclicity or reachability.

Every node has exactly one of three types of terminal information:

| Type | When | Meaning |
|---|---|---|
| **without moves** | `succ(q) = ∅` | the side to move loses. It is a rule of the game and **always prevails** over the database |
| **database leaf** | `succ(q) ≠ ∅` and the oracle says that q is a valid leaf, with a value | the value is usable as a terminal, under the premises of 3.4 |
| **none** | in the other cases | the node is expanded with its successors |

The precedence of "without moves" is a choice (9, D3): the checker generates the successors **before** consulting the database and never consults it for a node without moves.

### 1.2 Abstract database oracle

The oracle answers a single question per node:

`foglia(q) → NON_FOGLIA | FOGLIA(v, certificata)` with `v ∈ {V, P, S}` from the point of view of `tratto(q)` and `certificata ∈ {sì, no}`.

- `NON_FOGLIA` ("not a leaf"): q is not a valid leaf (outside the domain, not stored, unknown value). The value that might be decodable is not a result (DESIGN 2.5).
- `certificata = sì` ("certified = yes") means: if `v` says that the side to move wins or loses, that label is covered by a certification with ranks of the database itself (3.4). For Kingsrow W/L/D it is always `no`.
- The oracle has an **identity** (type and digest) that the certificate must declare (5.3, 5.5).

In the abstract instance the oracle is given by the `db` lines of the graph file (5.2). In the draughts instance it is given by 3.2.

### 1.3 Instantiation on draughts

| Abstract element | Draughts instance (`istanza dama`, binary code 1) |
|---|---|
| node | position (masks of all white pieces, of all black pieces, of the kings; side to move), DESIGN 2.1 |
| key | text: canonical FEN of `INTERFACCIA_CLI.md`; binary: 13-byte key (5.5.2) |
| `nodo_valido` | `dv::validate` of `verify/` plus the canonical form (5.3) |
| `tratto` | the side to move of the position |
| `succ` | `dv::Generator::successors` of `verify/`, sorted by increasing binary key (5.5.2) |
| oracle | 3.2: structural predicate computed by the checker with `verify/`, plus raw reader `egdb_raw/` or fake table |

The order of the successors serves only to make the **first** reported error deterministic (7.1). It has no effect on validity.

### 1.4 Labels and goal

For a leaf with value `v` and a goal G_X:

- `non_perde_X(q)` ⇔ (`tratto(q) = X` and `v ∈ {V, P}`) or (`tratto(q) = Y` and `v ∈ {P, S}`);
- `perde_X(q)` ⇔ (`tratto(q) = X` and `v = S`) or (`tratto(q) = Y` and `v = V`).

---

## 2. The two types of certificate

### 2.1 Common elements

A certificate C declares: **type** (NON_PERDE or PERDE), **goal** X, **root** p, identity of rules and database, a list of **references** to other certificates (section 4), a set of **exits** and a set of **node records**.

- `N(C)` = set of the keys of the node records. Every key appears **at most once**.
- `E(C)` = set of the keys of the exits. Every exit indicates a reference. `N(C) ∩ E(C) = ∅`.
- A node s is **covered** in C if `s ∈ N(C)` or `s ∈ E(C)`.

**Choice** node: node in which the player who must exhibit a move is to move.

- in NON_PERDE the choice nodes are those with `tratto = X`;
- in PERDE the choice nodes are those with `tratto = Y` (the winning strategy belongs to the opponent of X).

Every record has one of three **kinds**:

| Kind | Allowed on | Content |
|---|---|---|
| `scelta` | choice nodes only | a **witness** w (the chosen move, as the key of the resulting position) |
| `tutte` | only nodes that are not choice nodes | none: the checker generates **all** the moves by itself |
| `foglia` | any node | none: the checker queries the oracle |

(`scelta` = "choice", `tutte` = "all", `foglia` = "leaf".)

In PERDE every record also has an integer **rank** ≥ 0 (32 bits in binary). In NON_PERDE the rank does not exist (text) or is 0 (binary).

The kind is redundant with respect to the side to move, on purpose: a record written for the wrong colour is recognised immediately (error `E_TIPO_NODO`).

Successor lists supplied by the producer **do not exist** in the format: the checker always regenerates `succ(q)`, also in choice nodes to check that the witness is legal (DESIGN 2.2).

### 2.2 NON_PERDE certificate for G_X

The checker verifies, for **every** record q ∈ N(C):

- **`scelta`** (`tratto(q) = X`): `succ(q) ≠ ∅`; `w ∈ succ(q)`; w covered.
- **`tutte`** (`tratto(q) = Y`): every `s ∈ succ(q)` is covered. If `succ(q) = ∅` the condition holds (Y is to move without moves and loses).
- **`foglia`**:
  1. the certificate declares a database;
  2. if `succ(q) = ∅`: the rule applies, the database is not consulted. If `tratto(q) = X` it is an error (`E_X_SENZA_MOSSE`), if `tratto(q) = Y` the record is accepted;
  3. otherwise the oracle answers `FOGLIA(v, ·)` and `non_perde_X(q)` holds.

Furthermore: the root p ∈ N(C); every exit is covered by the certificate it refers to (4.3).

### 2.3 PERDE certificate for G_X

The checker verifies, for **every** record q ∈ N(C), with `r(q)` the rank:

- **`scelta`** (`tratto(q) = Y`): `succ(q) ≠ ∅`; `w ∈ succ(q)`; w covered; if `w ∈ N(C)` then `r(w) < r(q)`.
- **`tutte`** (`tratto(q) = X`): for every `s ∈ succ(q)`, s is covered and, if `s ∈ N(C)`, `r(s) < r(q)`. If `succ(q) = ∅` the condition holds: X is to move without moves and loses.
- **`foglia`**:
  1. the certificate declares a database;
  2. if `succ(q) = ∅`: the rule applies. If `tratto(q) = X` the record is accepted; if `tratto(q) = Y` it is an error (`E_AVVERSARIO_SENZA_MOSSE`);
  3. otherwise the oracle answers `FOGLIA(v, certificata)`, `perde_X(q)` holds and `certificata = sì`.

The rank of a `foglia` and of a node without moves is free. Exits have no rank: an exit counts as a node already proved lost for X (rank −∞), and this is legitimate only because the references between PERDE certificates are acyclic (4.4).

### 2.4 Why the conditions suffice

**NON_PERDE.** Suppose, for now, that C has no exits. Let S = N(C). Strategy of X: in a `scelta` node it plays the witness; in a `foglia` it follows the non-losing strategy guaranteed by the coherence premise of the database (3.4). As long as the game stays in S:

- if it is X's turn, the record is `scelta` (because `tutte` on a node of X is rejected) or `foglia`; in both cases X has at least one move (`succ ≠ ∅` is checked) and the chosen move stays in S or follows the database strategy;
- if it is Y's turn, each of its moves leads into S; if Y has no moves, Y loses.

Therefore X is never to move without moves. A finished game does not end with the defeat of X; an infinite one is a draw. S may contain cycles. ∎

**PERDE.** By strong induction on the rank one proves: from every q ∈ N(C) the opponent Y forces X to defeat in a finite number of moves. If q is `foglia`, it holds by the premise on the database ranks, or by the rule if X is to move without moves. If q is `scelta`, Y plays w, which has smaller rank (inductive hypothesis) or is an exit already proved. If q is `tutte`, X is without moves and loses, or each of its moves leads to a smaller rank or to an exit. The rank decreases strictly along every game played according to the strategy, so no game remains infinite: the counterexample of the review (two positions that refer to each other) admits no valid ranks. ∎

Both proofs hold for **every** node of N(C), not only for the root. A valid certificate therefore certifies all its nodes, and each one can be cited as a lemma (4.5).

### 2.5 Edge cases

| Case | Rule |
|---|---|
| Y without moves in NON_PERDE | `tutte`: empty condition, accepted. `foglia`: accepted by the rule, database not consulted |
| X without moves in NON_PERDE | always rejected. With kind `scelta` or `foglia` (even with a favourable label) the error is `E_X_SENZA_MOSSE`; with kind `tutte` the check of the kind comes first (7.1) and the error is `E_TIPO_NODO` |
| X without moves in PERDE | `tutte` (or `foglia`) accepted: it is the terminal of the winning strategy. `scelta` is rejected with `E_TIPO_NODO` |
| Y without moves in PERDE | always rejected (`E_AVVERSARIO_SENZA_MOSSE` if the kind is `scelta` or `foglia`; `E_TIPO_NODO` if `tutte`) |
| Node with "the obligations of both" | Impossible by construction: the obligation depends only on side to move, type and goal, never on the record. A record of the wrong kind gives `E_TIPO_NODO`; two records for the same node give `E_DUPLICATO`. The same node in two different certificates (even of different goals) is legitimate: each record is checked in its own certificate |
| Root | must have a record (`E_RADICE_ASSENTE`); cannot be an exit. Must coincide with the requested one (`E_RADICE_ERRATA`). May be a `foglia` |
| Duplicate nodes | `E_DUPLICATO`: two records with the same key, a record and an exit with the same key, two exits with the same key |
| Nodes in the certificate but not reachable from the root | allowed and **checked like the others**: an unreachable but wrong record makes the certificate invalid. The checker does not compute reachability (it is not needed for correctness); a separate tool may count them |
| Witness that is not a legal successor | `E_TESTIMONE_ILLEGALE`, even if the witness is in the certificate |
| Legal but uncovered witness | `E_TESTIMONE_FUORI` |
| Uncovered successor of a `tutte` | `E_RISPOSTA_MANCANTE` (in NON_PERDE it is the "omitted opponent reply"; in PERDE the uncovered move of X) |
| Leaf outside the domain | never accepted as a leaf: `E_FOGLIA_FUORI_DOMINIO`. The node must be expanded with `scelta`/`tutte` like any other (DESIGN 2.5) |
| Positions with more pieces than the database covers | they are ordinary nodes; as `foglia` they give `E_FOGLIA_FUORI_DOMINIO` (material not covered) |
| Valid leaf with a label that does not support the claim | `E_FOGLIA_FALSA` |
| PERDE leaf with uncertified loss | `E_SCONFITTA_NON_CERTIFICATA` |
| `foglia` in a certificate without database | `E_FOGLIA_SENZA_DATABASE` |
| A node that is a valid leaf but is expanded | legitimate: expansion with the rules is always correct |
| Self-loop q ∈ succ(q) (abstract instance only) | legitimate. In NON_PERDE `scelta q q` is valid; in PERDE the rank cannot decrease on itself |
| Empty certificate | `E_RADICE_ASSENTE` |

---

## 3. Database oracle

### 3.1 Division of tasks

DESIGN 2.4 wants a raw reader **without move generation**. The validity domain however requires knowing whether someone has a capture. So the domain predicate is divided into two parts (9, D5):

- the **structural part** (captures, pieces present) is computed by the checker with `verify/`;
- the **storage part** (material covered, stored side to move, known value) is answered by the raw reader, which receives only positions that have already passed the structural part.

The coherence scan of phase 3 must use **exactly** this predicate. A different predicate between checker and scan would break the argument of DESIGN 2.5.

### 3.2 Interface of the raw reader

The reader (`egdb_raw/`, or the fake table in phase 2) provides:

| Function | Answer |
|---|---|
| `identita()` | (type, digest of the manifest). Types: `kingsrow2` (Kingsrow W/L/D, version 2), `finta` (fake) |
| `copre(pW, dW, pB, dB, tratto)` | true if data exist for that material (white men and kings, black men and kings) **and** for that side to move. For Kingsrow: at most 5 pieces per side and stored side to move (DESIGN 4.4) |
| `valore(posizione)` | `V`, `P`, `S` (for the side to move) or `SCONOSCIUTO` ("unknown"). Precondition: `copre(...)` true and position structurally in the domain |
| `sconfitta_certificata(posizione)` | true only if the database has a certification with ranks of its V/S labels (3.4). Kingsrow: always false |

The reader contains no move generation, does not know the goals and does not interpret the values.

### 3.3 Predicate `foglia(q)` in the draughts instance

The checker computes, in order, stopping at the first step that fails (the reason serves the message of `E_FOGLIA_FUORI_DOMINIO`):

1. `succ(q) ≠ ∅` (otherwise the rule of 1.1 applies and the oracle is not consulted);
2. the side to move has no captures: `dv::complete_capture_sequences(q)` is empty;
3. the other player would have no captures if it were its turn: `dv::complete_capture_sequences(q')` is empty, where q' is q with the side to move inverted (q' is a valid position: validity does not depend on the side to move);
4. each player has at least one piece;
5. `copre(materiale di q, tratto(q))`;
6. `v = valore(q)` is not `SCONOSCIUTO`.

If all the steps succeed: `FOGLIA(v, sconfitta_certificata(q))`. Otherwise `NON_FOGLIA`.

Step 3 is the one that a "capture-only search" would forget (DESIGN 2.5, review point 2): in the position `B:WK14:B10` Black has no captures, but White would have one. Test R4-2 checks it.

The checker **never calls** `valore` on a position that has not passed steps 1–5. A value outside the domain is not read, so it cannot be used by mistake.

### 3.4 Premises

The checker cannot verify the labels of the database. Every result that uses at least one leaf consulted in the database is valid **under explicit premises**, printed in the output (7.3):

- `PREMESSA COERENZA <tipo> <impronta> obiettivo <X>` ("coherence premise"): for every NON_PERDE leaf. It is discharged with the coherence scan of DESIGN 2.5 completed with a positive outcome on that database and for that goal.
- `PREMESSA RANGHI <tipo> <impronta>` ("ranks premise"): for every PERDE leaf. It is discharged with a certification with ranks of the loss labels of that database. For Kingsrow W/L/D it does not exist: in practice no PERDE certificate can use Kingsrow leaves (9, D6).

A leaf accepted by the "without moves" rule generates no premises.

The format of the scan report that discharges the premises is defined in phase 3 (open question 9, Q2). No final result is accepted with undischarged premises.

### 3.5 Fake table (phase 2)

For phase 2 the reader is a text table (format in 5.4). It must provide:

- the same four functions of 3.2, with the same semantics;
- the identity `finta` with digest = SHA-256 of the normalised file (5.1);
- coverage by maximum number of pieces per side (line `copertura n`): `copre` is true if both sides have at most n pieces, for both sides to move;
- for every listed position a value `V`/`P`/`S`/`?` (`?` = `SCONOSCIUTO`) and a `cert` indicator; positions covered but not listed count as `SCONOSCIUTO`;
- the possibility of containing **on purpose** entries for positions outside the domain or with false values: they serve to prove that the checker does not accept them (outside the domain) and that the result remains subordinate to the premise (false values);
- no move generation.

---

## 4. Composition

### 4.1 References and exits

A certificate C may refer to other certificates, produced by separate jobs. Every **reference** contains:

- the content digest of the referenced certificate (5.1);
- type, goal and root that the referenced certificate declares (they must coincide with its header: otherwise `E_RIF_INCOMPATIBILE`).

An **exit** is a pair (node s, reference R): it asserts that `s ∈ N(R)`. The checker verifies it by looking for s in the records of the referenced certificate (`E_USCITA_NON_COPERTA` if it is missing). s may be **any** node of the referenced certificate, not only its root.

A reference used by no exit is allowed (warning). An exit used by no record is allowed (warning), but it is checked anyway.

### 4.2 Compatibility between types

| C (referring) | Allowed referenced certificate |
|---|---|
| NON_PERDE for G_X | NON_PERDE for G_X; PERDE for G_Y (if Y loses, X wins, so X does not lose) |
| PERDE for G_X | only PERDE for G_X |

All the certificates of the closure of the main one (4.3) must have the same instance and the same rules digest; those that declare a database must declare the same one, that is the one loaded by the checker. Every other combination is `E_RIF_INCOMPATIBILE` (or `E_REGOLE` / `E_DATABASE`). The other files of the package folder, not reachable from the main one, are not checked: they serve only to resolve the references (9.4 N10).

### 4.3 Joint validity

Let **K** be the **closure** of the main certificate: the set of certificates reachable by following the references. K is **jointly valid** if and only if:

- **(J1)** every reference of every certificate of K resolves to a file that is present, intact and well formed (`E_RIF_MANCANTE`, `E_CHECKSUM`, `E_FORMATO`);
- **(J2)** every pair (C, referenced) respects 4.2;
- **(J3)** the graph of references **restricted to the PERDE certificates** is acyclic (`E_CICLO_PERDE`);
- **(J4)** for every C ∈ K: every exit is covered by the referenced certificate (4.1), the root has a record, and every record satisfies the local conditions of 2.2 or 2.3, where "covered" means in N(C) or in E(C);
- **(J5)** the header of the main certificate corresponds to the request (type, goal, root).

**Theorem.** If K is jointly valid, every node of every PERDE certificate for G_X in K is lost for X, and every node of every NON_PERDE certificate for G_X in K satisfies G_X (under the premises of 3.4).

*Proof.* PERDE: by (J3) the PERDE certificates can be ordered so that each refers only to earlier ones. By induction on this order, when one reaches C the nodes of its exits are already proved lost, and the argument of 2.4 holds with the exits as terminals. NON_PERDE: let U be the union of the N(C) of all the NON_PERDE certificates for G_X in K, plus the nodes of the PERDE certificates for G_Y in K (already proved won by X). By (J4) every NON_PERDE record satisfies the local conditions of 2.2 with "covered" = "in U". U is therefore a closed set in the sense of DESIGN 2.2: X chooses the witnesses inside U and, on entering a PERDE node for G_Y, switches to the winning strategy of that certificate. The argument of 2.4 applies to U. ∎

### 4.4 Cycles between certificates

- **NON_PERDE.** References may form cycles (A refers to B and B to A). It is not a mutual attestation: the checker never accepts an exit because the referenced certificate "says" that the node is NON_PERDE, but only after having checked **all** the records of **all** the certificates of the closure, each one with all its exits. What is verified is the closure of the union (review point 10, DESIGN 4.6). A cycle between certificates that leaves a losing exit uncovered fails with a local error (`E_RISPOSTA_MANCANTE`, `E_TESTIMONE_FUORI` or `E_USCITA_NON_COPERTA`) in the certificate in which the coverage is missing: that is why no separate code is needed. Tests G03-7 and G07.
- **PERDE.** A cycle of references between PERDE certificates is always rejected (`E_CICLO_PERDE`), even if every certificate passes its own local checks: ranks of different certificates are not comparable, and a cycle may hide an infinite game, that is a draw (test G04-6). A PERDE certificate that refers to itself is also a cycle.
- A reference from NON_PERDE to PERDE creates no relevant cycles, because a PERDE cannot refer to a NON_PERDE.

### 4.5 Lemmas

A **lemma** is an **unconditional and already verified** result: a triple (type, goal, node) together with the digest of a certificate C such that the node is in N(C) and the closure of C has been verified jointly valid. Unconditional means: no dependence on a worker's stack nor on external assumptions (DESIGN 2.3); the only dependencies allowed are the declared premises of 3.4, which the lemma inherits and which appear in the output of whoever cites it.

- A lemma is cited **only** with an exit towards its certificate. There is no syntax for citing a result without the certificate.
- In the complete verification (4.6) the certificate of the lemma is rechecked in full: a digest does not replace a certificate (DESIGN 4.7).
- Conditional results (DESIGN 2.3) have no representation in format version 1: either they become unconditional, and then they have a certificate, or they do not leave the worker.

### 4.6 Verification modes

| Mode | Behaviour | First output line |
|---|---|---|
| **complete** (default) | checks every certificate of the closure from scratch. It is the only one accepted for the final proof (phase 9) | `VALIDO` |
| **incremental** (`--registro`) | the certificates listed in a ledger written by a previous complete verification with the same executable are considered verified without rechecking them; if a reference is in the ledger as failed or with a different executable: `E_RIF_NON_VERIFICATO` | `VALIDO_INCREMENTALE` |
| **with open obligations** (`--aperti`) | references to missing files are not an error but open obligations; every other error remains such | `NON_CONCLUSO` (never `VALIDO`), followed by lines `APERTO <riferimento>` |

(`VALIDO` = "valid", `VALIDO_INCREMENTALE` = "valid, incremental", `NON_CONCLUSO` = "not concluded", `APERTO` = "open".)

The mode with open obligations serves the manager to check a closed candidate set in the upper part of the graph while some jobs are still running.

### 4.7 Use by the manager

The manager closes a piece of its graph (even cyclic, DESIGN 4.6) by writing a **composition certificate**: the nodes of the upper part are records (`scelta`/`tutte`), the positions assigned to the jobs are exits towards the certificates of the jobs. The joint verification checks the union and all the exits. Nothing in the format distinguishes a composition certificate from another one.

---

## 5. Formats

### 5.1 Common rules

- **Rules digest**: SHA-256 of the bytes of `docs/REGOLE.md` after replacing every CR LF pair with LF. The digest is computed when the checker is compiled and embedded in the executable; the checker rejects a certificate with a different digest (`E_REGOLE`).
- **Content digest** of a certificate:
  - binary: the final field of the file (5.5.6), that is SHA-256 of all the bytes that precede it;
  - text: SHA-256 of the bytes of the file after replacing CR LF with LF.
- **Digest of a fake table**: as for text.
- **Digest of the real database**: SHA-256 of the manifest, that is of the text formed by one line `<nome file> <sha256 del file in esadecimale minuscolo>` for each file, in byte order of name, terminated by LF. The reader computes it at opening by reading all the files.
- Hexadecimal: always 64 lowercase digits.

### 5.2 Text: abstract graph

```
GRAFO 1
nodo <id> <W|B> -> <id> <id> ...
db <id> <V|P|S> [cert]
db <id> fuori
fine
```

- `<id>`: from 1 to 32 characters among `a`–`z`, `0`–`9`, `_`, the first a letter.
- Every node is declared by a single `nodo` line. After `->` comes the list of successors, possibly empty (node without moves). A successor must be declared somewhere in the file; a list cannot repeat an id.
- `db <id> <v> [cert]`: the oracle answers `FOGLIA(v, cert)`. `db <id> fuori`: the oracle answers `NON_FOGLIA` (it simulates a value decodable outside the domain). Nodes without a `db` line answer `NON_FOGLIA`. At most one `db` line per node.
- The order of the successors in the `nodo` line is the order used to determine the first error (7.1).
- The identity of the abstract database is `grafo` (no digest). In the abstract instance the `grafo` database is always loaded, even if the file has no `db` lines: a certificate that declares `database grafo` never gives `E_DATABASE` (9.4 N20).
- Spaces: one or more spaces or tabs between the symbols; empty lines and text from `#` to end of line ignored; end of line LF or CR LF. Nothing else after `fine`.
- A graph that violates these rules gives `E_GRAFO_MALFORMATO` (error of the test input, not of the certificate).

### 5.3 Text: certificate

```
CERTIFICATO 1
nome <etichetta>                                  (facoltativa)
istanza <astratta|dama>
tipo <NON_PERDE|PERDE>
obiettivo <W|B>
radice <nodo>
regole <esadecimale>                              (solo istanza dama, obbligatoria)
generatore <esadecimale>                          (solo istanza dama, facoltativa, informativa)
database <nessuno | grafo | kingsrow2 <esadecimale> | finta <esadecimale>>
rif <i> <sha256:<esadecimale> | nome:<etichetta>> <tipo> <obiettivo> <radice>
uscita <nodo> <i>
scelta <nodo> <testimone> [rango <k>]
tutte <nodo> [rango <k>]
foglia <nodo> [rango <k>]
fine
```

- The header lines appear **in this order**; then zero or more `rif` lines, with consecutive indices 1, 2, 3, …; then the body lines (`uscita`, `scelta`, `tutte`, `foglia`) in any order; then `fine`.
- `<nodo>`: in the abstract instance an id of 5.2; in the draughts instance a FEN in **canonical form** (INTERFACCIA_CLI 1). A non-canonical or invalid FEN, or an id not declared in the graph, gives `E_NODO_NON_VALIDO`.
- `database grafo` only for the abstract instance; `kingsrow2` and `finta` only for the draughts instance.
- `rango <k>`: k in unsigned decimal digits without leading zeros (except `0`), at most 4294967295. Mandatory in PERDE, forbidden in NON_PERDE (`E_RECORD_MALFORMATO`).
- `nome:<etichetta>` resolves the reference with the certificate of the package that has that `nome`. It is allowed only between text files, for hand-written tests. `sha256:` is always allowed, also towards binary files.
- Spaces, comments and end of line as in 5.2. In a comment any byte is allowed; outside comments only spaces, tabs and printable ASCII characters (a CR not followed by LF is not an end of line). A line with a disallowed byte gives `E_FORMATO` when it is reached in the order of the file (9.4 N18).
- First line: `CERTIFICATO <v>`. If `<v>` is made of decimal digits only and is different from `1` (also `01`) the file is of an unknown version: `E_VERSIONE`, whatever follows. Every other first line different from `CERTIFICATO 1` is `E_FORMATO` (9.4 N2).
- `<etichetta>` (line `nome`, references `nome:`) follows the grammar of `<id>` of 5.2 (9.4 N13).
- An unknown keyword, or a wrong header or `rif` line, is `E_FORMATO`. A body line (`uscita`, `scelta`, `tutte`, `foglia`) with fields wrong in number or form (missing witness, extra field, invalid rank, rank missing in PERDE or present in NON_PERDE, `uscita` index that does not correspond to a `rif` line) is `E_RECORD_MALFORMATO`, reported on the node as written, or `-` if the node is missing (9.4 N4).
- Two `rif` lines with the same written target (`nome:x` twice, or the same digest) give `E_DUPLICATO` (referring certificate, node `-`). The same certificate cited once by name and once by digest gives two distinct references, allowed (9.4 N15).
- A file of the package is found by name if its first line begins with `CERTIFICATO` and the second is exactly `nome <etichetta>`; the rest of the header is read when the reference is resolved (9.4 N8, N14).
- The text has no checksums and no order of records: the order of the file is the order of the checks.
- The text serves for tests, hand-written graphs and diagnosis. The text ↔ binary conversion is an untrusted tool: the checker accepts both formats and checks what it reads.

### 5.4 Text: fake table

```
TABELLA-FINTA 1
copertura <n>
<fen canonico> <V|P|S|?> [cert]
fine
```

A position at most once. Spaces, comments and end of line as in 5.2. `<n>` in decimal digits without leading zeros, at most 9 digits. A table that violates these rules is a usage error, exit code 2 (9.4 N7, N19).

### 5.5 Binary, version 1

Draughts instance only in version 1 (the value 0 of the instance field is reserved for a possible binary abstract instance).

#### 5.5.1 File structure

```
intestazione (256 byte)
sezione riferimenti   (R record da 64 byte, a blocchi)
sezione uscite        (U record da 20 byte, a blocchi)
sezione nodi          (M record da 32 byte, a blocchi)
coda (40 byte)
```

**Blocked section.** The records of a section are grouped in blocks of `Bk` consecutive records (the last one may be shorter). Every block is followed by the 32 bytes of the SHA-256 of its bytes. A section with n records occupies `n·L + ⌈n/Bk⌉·32` bytes; with n = 0 it occupies 0 bytes. In version 1 `Bk = 65536`. The start of block i is `offset_sezione + i·(Bk·L + 32)`. The digest of a block is checked **before** interpreting its records, even though in the file it follows them: an altered byte in a block always gives `E_CHECKSUM`, never a field error (9.4 N3).

#### 5.5.2 Position key (13 bytes)

| Byte | Content |
|---|---|
| 0 | side to move: 0 = W, 1 = B |
| 1–4 | mask of all white pieces (u32) |
| 5–8 | mask of all black pieces (u32) |
| 9–12 | mask of the kings (u32) |

The bit of value 2^(n−1) represents square n (1–32). Key valid if: side to move ∈ {0, 1}; white ∩ black = ∅; kings ⊆ white ∪ black; no white man on 1–4; no black man on 29–32 (same validity as `INTERFACCIA_CLI.md`, no check on the number of pieces). Otherwise `E_NODO_NON_VALIDO`.

**Canonical order**: byte-by-byte comparison of the 13-byte keys (memcmp). With big-endian it coincides with the numeric order of (side to move, white, black, kings). The same order defines the order of the successors (1.3).

#### 5.5.3 Header (256 bytes)

| Offset | Bytes | Field |
|---|---|---|
| 0 | 8 | magic, ASCII `DAMACERT` |
| 8 | 2 | format version = 1 |
| 10 | 1 | instance: 1 = Italian draughts (REGOLE.md) |
| 11 | 1 | type: 1 = NON_PERDE, 2 = PERDE |
| 12 | 1 | goal: 0 = W, 1 = B |
| 13 | 1 | colour canonicalisation: 0 = none (only value allowed in version 1) |
| 14 | 1 | database type: 0 = none, 1 = kingsrow2, 2 = finta |
| 15 | 1 | reserved, 0 |
| 16 | 16 | root: key (13) + 3 bytes at 0 |
| 32 | 32 | rules digest |
| 64 | 32 | identifier of the producer's generator (informative, 9 D9) |
| 96 | 32 | database digest (all 0 if type 0) |
| 128 | 8 | R, number of references |
| 136 | 8 | U, number of exits |
| 144 | 8 | M, number of nodes |
| 152 | 4 | Bk = 65536 |
| 156 | 4 | reserved, 0 |
| 160 | 8 | offset of the references section (= 256) |
| 168 | 8 | offset of the exits section |
| 176 | 8 | offset of the nodes section |
| 184 | 8 | total length of the file |
| 192 | 32 | reserved, 0 |
| 224 | 32 | SHA-256 of bytes 0–223 |

The offsets and the length must be exactly those computed from R, U, M and Bk; otherwise `E_FORMATO`.

Order of the header checks (9.4 N2): magic (`E_FORMATO`, also for a file of fewer than 10 bytes); version (`E_VERSIONE`, whatever the rest of the file); all the other fields, offsets and length (`E_FORMATO`); digest of bytes 0–223 (`E_CHECKSUM`).

#### 5.5.4 Records

**Reference (64 bytes)**, sorted by increasing digest, without repetitions; the index of a reference is its position (from 0):

| Offset | Bytes | Field |
|---|---|---|
| 0 | 32 | content digest of the referenced certificate |
| 32 | 1 | declared type |
| 33 | 1 | declared goal |
| 34 | 2 | reserved, 0 |
| 36 | 13 | declared root |
| 49 | 15 | reserved, 0 |

**Exit (20 bytes)**, sorted by strictly increasing key:

| Offset | Bytes | Field |
|---|---|---|
| 0 | 13 | node key |
| 13 | 3 | reserved, 0 |
| 16 | 4 | index of the reference (< R) |

**Node (32 bytes)**, sorted by strictly increasing key:

| Offset | Bytes | Field |
|---|---|---|
| 0 | 13 | node key |
| 13 | 1 | kind: 1 = scelta, 2 = tutte, 3 = foglia |
| 14 | 13 | witness (only `scelta`; otherwise all 0) |
| 27 | 1 | reserved, 0 |
| 28 | 4 | rank (PERDE); 0 in NON_PERDE |

A non-zero reserved field, an unknown kind, a non-zero witness outside `scelta` or a non-zero rank in NON_PERDE give `E_RECORD_MALFORMATO`. Two equal keys (or two equal reference digests) give `E_DUPLICATO`; a key (or a reference digest) smaller than the previous one gives `E_ORDINE` (9.4 N9). An invalid key (5.5.2) gives `E_NODO_NON_VALIDO` with node `-` and the key in hexadecimal in the detail (9.4 N5). Inside a record the order is: `E_ORDINE`/`E_DUPLICATO` on the key, record with the key of an exit (`E_DUPLICATO`), fields (`E_RECORD_MALFORMATO`), validity of the key, then of the witness (`E_NODO_NON_VALIDO`) (9.4 N11).

#### 5.5.5 Canonical form

Given the content (type, goal, root, identity, set of references, of exits and of records), the file is unique: fixed orderings, reserved fields at 0, fixed Bk. Two correct producers that certify the same set of nodes produce files that differ only in the witnesses and in the ranks; they are compared record by record with a merge of the two sorted files.

#### 5.5.6 Trailer (40 bytes)

| Offset | Bytes | Field |
|---|---|---|
| 0 | 8 | ASCII `FINECERT` |
| 8 | 32 | SHA-256 of all the bytes of the file that precede this field: it is the **content digest** |

### 5.6 Verification with limited memory

The checker must not load a binary certificate into memory. Procedure:

1. **Integrity pass**, sequential, for every file of the closure: checks header, digest of every block, strict order of the records across the blocks, trailer. Meanwhile it builds, for the exits and nodes sections, the **block index**: the first key of every block (13 bytes per 65536 records). For 10^10 nodes the index occupies about 2 MB.
2. **Checking pass**, sequential over the records. Every membership query ("s ∈ N(C)?", "rank of s?", "s ∈ E(C)?", also in another file) is a binary search in the block index followed by a binary search inside a block. The blocks read go through a cache of fixed capacity (option `--memoria`); every block, when it enters the cache, is rechecked against its digest. The searches are close to each other because the successors of positions close in the order tend to be close too, but correctness does not require it.
3. **External-merge alternative** (option `--fusione`), when random accesses are too slow: the checking pass writes every membership query as a tuple (searched key, index of the record that poses it, subindex of the check, maximum rank allowed) to temporary files; sorts them by key with an external sort in limited memory; merges them with the sorted sections of the files concerned; collects the violations and reports the one with minimal (record index, subindex). The result, including the first error, must be identical to that of mode 2.

If a certificate does not fit in memory the checker uses one of these two modes; it must never fail for lack of memory without saying so (`E_INTERNO`, never `VALIDO`). Text files are loaded whole: they are small by definition.

### 5.7 Colour swap: not used in version 1

The position–goal canonicalisation of DESIGN 4.3 (G_X(p) = G_Y(T(p))) is **not** used in version 1: positions are stored as they are, the `canonizzazione` field is 0 and the checker rejects any other value (`E_FORMATO`). The transformation T therefore does not enter the trusted base in version 1. A future version may define `canonizzazione = 1` (every position–goal pair stored in canonical form, with the comparison rules for exits and witnesses), without changing the structure of the file.

### 5.8 Versions

The checker rejects a version it does not know (`E_VERSIONE`). The version is read right after the magic, before any other field, so a future version with a different header gives `E_VERSIONE` and not `E_FORMATO` (9.4 N2). Every change of meaning of an existing field requires a new version; the reserved fields allow additions. A checker of version n must continue to accept version 1 files.

---

## 6. Reference oracle (`ref/`)

The oracle works on a finite explicit graph (format 5.2) and computes the sets with fixed-point definitions. It is deliberately obvious: a few dozen lines.

### 6.1 Operators

For a goal G_X and a set Z of nodes:

- F(Z) = { q : `tratto(q) = X` and `succ(q) ∩ Z ≠ ∅` } ∪ { q : `tratto(q) = Y` and `succ(q) ⊆ Z` }
- H(Z) = { q : `tratto(q) = X` and `succ(q) ⊆ Z` } ∪ { q : `tratto(q) = Y` and `succ(q) ∩ Z ≠ ∅` }

Both are monotone. Note that a node of X without moves is never in F(Z) and is always in H(Z); a node of Y without moves is always in F(Z) and never in H(Z).

### 6.2 NON_PERDE: greatest fixed point (safety)

**NP_X = νF**, the largest Z with Z = F(Z). It is a safety property: "X can stay in Z forever". Algorithm:

1. Z := all nodes;
2. repeat: remove from Z every q with q ∉ F(Z); until Z does not change;
3. return Z.

A certificate for q ∈ NP_X: one record for every node of NP_X (or for those reachable from q by following the witnesses), with `scelta` and as witness the first successor in NP_X in the order of the `nodo` line, or `tutte`.

### 6.3 PERDE: least fixed point (reachability) with ranks

**PE_X = μH**, the smallest Z with Z = H(Z). Algorithm with ranks:

1. Z := ∅; k := 0;
2. repeat: N := H(Z) \ Z; for every q ∈ N set `rango(q) := k`; Z := Z ∪ N; k := k + 1; until N ≠ ∅;
3. return Z and the ranks.

The ranks so obtained satisfy 2.3: a node of X that entered at stage k has all its successors in stages < k; a node of Y that entered at stage k has at least one successor in a stage < k (the first in the order of the `nodo` line is taken as witness).

### 6.4 Duality

For every Z: V \ F(V \ Z) = H(Z) (De Morgan's laws on the two lines of F). By the Knaster–Tarski theorem, νF is the union of the Z with Z ⊆ F(Z) and μH the intersection of the Z with H(Z) ⊆ Z; and Z ⊆ F(Z) if and only if H(V \ Z) ⊆ V \ Z. Therefore **νF = V \ μH**: every node of a finite graph, in which the only terminals are the nodes without moves, is **exactly one** of NON_PERDE and PERDE for G_X.

Game meaning: in NP_X X always has a move that stays in NP_X and Y cannot leave it, so X is never to move without moves (2.4); from a node of PE_X with rank k, Y forces X to be to move without moves in at most k moves. The two things together are impossible, as the partition confirms. The value of the game: W wins if q ∈ PE_B; B wins if q ∈ PE_W; draw if q ∈ NP_W ∩ NP_B.

### 6.5 With the database: certifiable sets

To compare the oracle with the checker when the graph has `db` lines, the oracle also computes the sets of nodes that **admit a certificate** (leaves are optional, as in the checker):

- foglia_NP(q) ⇔ `succ(q) ≠ ∅`, `foglia(q) = FOGLIA(v, ·)` and `non_perde_X(q)`;
- foglia_PE(q) ⇔ `succ(q) ≠ ∅`, `foglia(q) = FOGLIA(v, sì)` and `perde_X(q)`;
- F_c(Z) = F(Z) ∪ { q : foglia_NP(q) }, H_c(Z) = H(Z) ∪ { q : foglia_PE(q) };
- **NPc_X = νF_c**, **PEc_X = μH_c**, with the same algorithms.

Properties, which the differential tests use:

- if a single certificate without exits passes the checker, all its nodes are in NPc_X (resp. PEc_X): the set of its nodes is a post-fixed point of F_c (resp. is contained in μH_c by induction on the rank). Conversely, for every node of NPc_X (resp. PEc_X) the certificate built as in 6.2 (6.3, with the leaves at stage 0) passes. Therefore a certificate exists for q if and only if q ∈ NPc_X (resp. PEc_X);
- if the labels are true, NPc_X = NP_X and PEc_X = PE_X: in a fully expanded graph the database adds nothing, it serves only to avoid expanding;
- duality does **not** hold in general for the certifiable sets. A node in NPc_X ∩ PEc_X proves that the database is **incoherent** (test G10): the oracle reports it.

### 6.6 Output of the oracle

`python3 ref/oracolo.py <grafo>` prints, for every node in the order of the file: `<id> <G_W> <G_B>` with values `NP` or `PE` (true sets, 6.2–6.3), then a line `.`, then `<id> <G_W> <G_B>` for the certifiable sets with values `NP`, `PE`, `IG` (neither of the two) or `NP+PE` (incoherence), then `.`. With `--certificato <tipo> <X> <radice>` it instead writes the text certificate built as in 6.2/6.3, or `NESSUNO` ("none").

---

## 7. Errors

### 7.1 Order of the checks

The checker reports the **first** violation in the following order. The order is part of the specification: the tests compare code, certificate and node.

First of all, in the abstract instance, the graph is read (`E_GRAFO_MALFORMATO`, exit 2).

Usage errors (9.4 N7) do not give a verdict line: message on standard error, exit code 2. They are: wrong options, unreadable files, malformed fake table, requested root that is not a node (undeclared id; invalid FEN, 9.4 N16), `--db` together with `--grafo`, main certificate of an instance different from that of the verification.

**Phase 0 — request and main certificate.** Reading of the header of the main certificate, in order (9.4 N2): magic or first line (`E_FORMATO`), version (`E_VERSIONE`), other header fields (`E_FORMATO`), header digest (`E_CHECKSUM`, binary only); instance different from that of the verification: usage error (9.4 N7); comparison with the request: `E_TIPO_ERRATO`, `E_OBIETTIVO_ERRATO`, `E_RADICE_ERRATA` (declared root as written against the canonical form of the request, 9.4 N16); then `E_REGOLE`, `E_DATABASE`.

**Phase 1 — closure.** Breadth-first visit of the references starting from the main certificate (references of each certificate in index order; a certificate already visited is not revisited). For every certificate, in visit order: complete reading and integrity (`E_FORMATO`, `E_VERSIONE`, `E_CHECKSUM`, `E_ORDINE`, `E_DUPLICATO`, `E_RECORD_MALFORMATO`, `E_NODO_NON_VALIDO`, in the order of the file; the root first; inside a line or a record in the order of this list, 9.4 N11); `E_REGOLE`, `E_DATABASE`; then, for each of its references in order: resolution (`E_RIF_MANCANTE`; `E_DUPLICATO <nome> -` if the name belongs to two files of different content, 9.4 N6); reading of the header of the referenced certificate, if it has not already been read, with its errors attributed to the referenced certificate (9.4 N8); `E_RIF_NON_VERIFICATO`; `E_RIF_INCOMPATIBILE`. When the closure is complete: `E_CICLO_PERDE`, reported on the first certificate, in visit order, that lies on a cycle.

**Phase 2 — semantics**, for every certificate in visit order:

1. exits, in order (of the file for text, of the keys for binary): `E_USCITA_NON_COPERTA`;
2. root: `E_RADICE_ASSENTE`;
3. records, in order; for each record the sub-checks in order:
   - `scelta`: kind (`E_TIPO_NODO`); empty successors (`E_X_SENZA_MOSSE` in NON_PERDE, `E_AVVERSARIO_SENZA_MOSSE` in PERDE); legality (`E_TESTIMONE_ILLEGALE`); coverage (`E_TESTIMONE_FUORI`); rank (`E_RANGO_NON_DECRESCENTE`);
   - `tutte`: kind (`E_TIPO_NODO`); then for every successor in order (1.3, 5.2): coverage (`E_RISPOSTA_MANCANTE`), rank (`E_RANGO_NON_DECRESCENTE`);
   - `foglia`: database declared (`E_FOGLIA_SENZA_DATABASE`); empty successors (rule of 2.2/2.3: `E_X_SENZA_MOSSE` or `E_AVVERSARIO_SENZA_MOSSE`, or accepted); domain (`E_FOGLIA_FUORI_DOMINIO`); label (`E_FOGLIA_FALSA`); certification, PERDE only (`E_SCONFITTA_NON_CERTIFICATA`).

### 7.2 Codes

| Code | Meaning | Node reported |
|---|---|---|
| `E_FORMATO` | wrong file structure: magic, text syntax, unknown keyword, lines out of order, inconsistent offsets or lengths, truncated file, `canonizzazione` field ≠ 0, `Bk` ≠ 65536, database not allowed for the instance of the certificate | always `-` (the line in the detail, 9.4 N5) |
| `E_VERSIONE` | unsupported format version | `-` |
| `E_CHECKSUM` | digest of the header, of a block or of the file not matching | `-` |
| `E_ORDINE` | records, exits or references not in increasing order (binary) | the out-of-order record |
| `E_DUPLICATO` | same key twice (records, record and exit, exits, references); two certificates of the package with the same `nome` and different content (the same content under two paths is a single file) | the second; for the repeated `nome`: certificate = the `nome`, node `-` (9.4 N6) |
| `E_RECORD_MALFORMATO` | record with disallowed fields: unknown kind, non-zero reserved fields, witness outside `scelta`, rank missing in PERDE or present in NON_PERDE, non-numeric rank; in text also fields wrong in number or form and `uscita` index without a `rif` line (9.4 N4) | the record (text: the node as written, `-` if missing) |
| `E_NODO_NON_VALIDO` | invalid key (5.5.2), invalid or non-canonical FEN, id not declared in the graph; applies to nodes, witnesses, exits, root | text: the key as written; binary: `-`, with the key in hexadecimal in the detail (9.4 N5) |
| `E_TIPO_ERRATO` | the type of the main certificate is not the requested one | `-` |
| `E_OBIETTIVO_ERRATO` | the goal of the main certificate is not the requested one (wrong colour) | `-` |
| `E_RADICE_ERRATA` | the declared root is not the requested one | the declared root |
| `E_RADICE_ASSENTE` | the root has no record | the root |
| `E_REGOLE` | rules digest different from that of the checker | `-` |
| `E_DATABASE` | declared database different from the loaded one, or declared without one being loaded | `-` |
| `E_FOGLIA_SENZA_DATABASE` | `foglia` record in a certificate with `database nessuno` | the record |
| `E_TIPO_NODO` | kind incompatible with side to move, type and goal (obligation of the wrong player, swapped colour) | the record |
| `E_X_SENZA_MOSSE` | NON_PERDE: X to move without moves | the record |
| `E_AVVERSARIO_SENZA_MOSSE` | PERDE: Y to move without moves (there Y loses, it does not win) | the record |
| `E_TESTIMONE_ILLEGALE` | witness not a legal successor according to the trusted generator | the record |
| `E_TESTIMONE_FUORI` | legal but uncovered witness | the record |
| `E_RISPOSTA_MANCANTE` | a successor of a `tutte` is not covered | the record (the successor in the detail) |
| `E_RANGO_NON_DECRESCENTE` | PERDE: witness or successor in the certificate with rank not smaller | the record |
| `E_FOGLIA_FUORI_DOMINIO` | `foglia` on a node for which the oracle answers `NON_FOGLIA` (reason of 3.3 in the detail) | the record |
| `E_FOGLIA_FALSA` | valid leaf with a label that does not support the claim (`non_perde_X` or `perde_X` false) | the record |
| `E_SCONFITTA_NON_CERTIFICATA` | PERDE: loss label without certification | the record |
| `E_RIF_MANCANTE` | reference to a certificate absent from the package | `-` (reference in the detail) |
| `E_RIF_NON_VERIFICATO` | incremental mode: referenced certificate recorded as failed or verified by another executable | `-` |
| `E_RIF_INCOMPATIBILE` | combination forbidden by 4.2, referenced certificate of an instance different from the citing one, or type/goal/root declared in the reference different from the header of the referenced certificate | `-` |
| `E_USCITA_NON_COPERTA` | the node of an exit is not a record of the referenced certificate | the exit |
| `E_CICLO_PERDE` | cycle of references between PERDE certificates (circular attestation) | `-` |
| `E_GRAFO_MALFORMATO` | abstract graph file not conforming to 5.2 | `-` |
| `E_INTERNO` | error of the checker (memory, reading, limit exceeded). Never accompanied by `VALIDO` | `-` |

### 7.3 Invocation and output

Minimal contract, binding for the test suite (option names included):

```
dama_verify cert --richiesta <NON_PERDE|PERDE> <W|B> <radice>
                 [--grafo <file>] [--db <kingsrow2|finta> <percorso>]
                 [--pacchetto <cartella>] [--registro <file>] [--aperti]
                 [--memoria <MiB>] [--fusione] <certificato>
```

- `--grafo` selects the abstract instance; without it, the instance is draughts.
- The requested root is an id declared in the graph (abstract instance) or a FEN accepted by `INTERFACCIA_CLI.md`, which the checker brings into canonical form (draughts instance); otherwise usage error (9.4 N16).
- The package is the set of files of the folder (plus the main certificate); `sha256:` references are resolved by computing the digest of each file, `nome:` ones with the `nome` line (9.4 N14). The identity of a binary file of fewer than 40 bytes (without trailer) is the SHA-256 of its bytes (9.4 N21).

Output on standard output:

- validity: `VALIDO` (or `VALIDO_INCREMENTALE`), then zero or more `PREMESSA ...` lines (3.4) in lexicographic order and without repetitions, then any `AVVISO ...` ("warning") and `INFO ...` lines (for example `INFO verificatore <impronta della build>`, `INFO generatore-produttore <esadecimale>`). The `AVVISO` lines (4.1) are `AVVISO riferimento-non-usato <certificato> <bersaglio come scritto: nome:x | sha256:esadecimale>` and `AVVISO uscita-non-usata <certificato> <nodo>`, per certificate in visit order: first the references in index order, then the exits in their order; an exit is used if it is the witness of a `scelta` or a successor of a `tutte` of the same certificate (9.4 N17);
- invalidity: one line `NON_VALIDO <codice> <certificato> <nodo> [<dettaglio libero>]` (`NON_VALIDO` = "not valid"), where `<certificato>` is the `nome` (text) if it has already been read, otherwise the content digest in hexadecimal (9.4 N22), and `<nodo>` is an id, a canonical FEN, `-`, or, for text reading errors, the node as written (9.4 N12); `E_GRAFO_MALFORMATO` is printed `NON_VALIDO E_GRAFO_MALFORMATO - - <dettaglio>`;
- open obligations: `NON_CONCLUSO`, then lines `APERTO <riferimento>`.

Exit codes: 0 valid; 1 not valid; 2 wrong usage or unreadable file (as `INTERFACCIA_CLI.md`); 3 `E_INTERNO`; 4 not concluded. `E_GRAFO_MALFORMATO` exits with 2.

---

## 8. Test corpus

### 8.1 Conventions

- Every graph is written in format 5.2, every certificate in format 5.3, in full.
- Table of true values: `valore` from the point of view of the winner (`VW` = White wins, `VB` = Black wins, `P` = draw), then the true state of G_W and G_B (`NP` = NON_PERDE, `PE` = PERDE). The oracle of 6.6 must reproduce these tables.
- Unless stated otherwise, the request is (type, goal, root) of the certificate header and the package contains only the certificate.
- "Expected" is the first output line of the checker; for `NON_VALIDO` code, certificate and node count, the detail is indicative. The expected premises are indicated when there are any.
- In the draughts instance `@REGOLE@` stands for the rules digest of the checker and `@T1@`, `@T2@` for the digests of the fake tables T1, T2 (8.3). The test generator substitutes them; the checker does not accept placeholders.

### 8.2 Abstract graphs

#### G01 — a single node, White without moves

```
GRAFO 1
nodo a W ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| a | W | VB | PE | NP |

**G01-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g01c1
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
fine
```

**G01-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g01c2
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a rango 0
fine
```

**G01-3** — expected `NON_VALIDO E_TIPO_NODO g01c3 a` (in NON_PERDE for G_W, a is a choice node).
```
CERTIFICATO 1
nome g01c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
tutte a
fine
```

**G01-4** — expected `NON_VALIDO E_X_SENZA_MOSSE g01c4 a`.
```
CERTIFICATO 1
nome g01c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a a
fine
```

**G01-5** — expected `NON_VALIDO E_AVVERSARIO_SENZA_MOSSE g01c5 a` (for G_B the opponent is W, which here has no moves: W loses, it does not win).
```
CERTIFICATO 1
nome g01c5
istanza astratta
tipo PERDE
obiettivo B
radice a
database nessuno
scelta a a rango 1
fine
```

**G01-6** — expected `NON_VALIDO E_RECORD_MALFORMATO g01c6 a` (rank missing in PERDE).
```
CERTIFICATO 1
nome g01c6
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a
fine
```

#### G02 — nodes without moves for each player

```
GRAFO 1
nodo r W -> s t
nodo s B ->
nodo t B -> u
nodo u W ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | W | VW | NP | PE |
| s | B | VW | NP | PE |
| t | B | VB | PE | NP |
| u | W | VB | PE | NP |

**G02-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g02c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
fine
```

**G02-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g02c2
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r s rango 1
tutte s rango 0
fine
```

**G02-3** — expected `VALIDO`.
```
CERTIFICATO 1
nome g02c3
istanza astratta
tipo PERDE
obiettivo W
radice t
database nessuno
scelta t u rango 1
tutte u rango 0
fine
```

**G02-4** — expected `VALIDO`.
```
CERTIFICATO 1
nome g02c4
istanza astratta
tipo NON_PERDE
obiettivo B
radice t
database nessuno
scelta t u
tutte u
fine
```

**G02-5** — expected `NON_VALIDO E_RISPOSTA_MANCANTE g02c5 t` (successor u).
```
CERTIFICATO 1
nome g02c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r t
tutte t
fine
```

**G02-6** — expected `NON_VALIDO E_X_SENZA_MOSSE g02c6 u`.
```
CERTIFICATO 1
nome g02c6
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r t
tutte t
scelta u r
fine
```

**G02-7** — expected `NON_VALIDO E_TIPO_NODO g02c7 r`.
```
CERTIFICATO 1
nome g02c7
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
tutte r
tutte s
fine
```

**G02-8** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g02c8 r`.
```
CERTIFICATO 1
nome g02c8
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r s rango 0
tutte s rango 0
fine
```

**G02-9** — expected `NON_VALIDO E_AVVERSARIO_SENZA_MOSSE g02c9 u` (for G_B, u is a node of the opponent W without moves).
```
CERTIFICATO 1
nome g02c9
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r t rango 2
tutte t rango 1
scelta u u rango 0
fine
```

**G02-10** (swapped colour: the records of G02-1 with goal B) — expected `NON_VALIDO E_TIPO_NODO g02c10 r`.
```
CERTIFICATO 1
nome g02c10
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database nessuno
scelta r s
tutte s
fine
```

#### G03 — cycle with a losing exit (review, point 3)

A belongs to the opponent and can go to B or to a terminal defeat of X = W; B belongs to X and can only go back to A.

```
GRAFO 1
nodo a B -> b l
nodo b W -> a
nodo l W ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| a | B | VB | PE | NP |
| b | W | VB | PE | NP |
| l | W | VB | PE | NP |

**G03-1** (the cycle a–b looks closed but the exit l is omitted) — expected `NON_VALIDO E_RISPOSTA_MANCANTE g03c1 a` (successor l).
```
CERTIFICATO 1
nome g03c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
tutte a
scelta b a
fine
```

**G03-2** — expected `NON_VALIDO E_X_SENZA_MOSSE g03c2 l`.
```
CERTIFICATO 1
nome g03c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice b
database nessuno
scelta b a
tutte a
scelta l a
fine
```

**G03-3** — expected `VALIDO`.
```
CERTIFICATO 1
nome g03c3
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
scelta a l rango 1
tutte l rango 0
fine
```

**G03-4** — expected `VALIDO`.
```
CERTIFICATO 1
nome g03c4
istanza astratta
tipo PERDE
obiettivo W
radice b
database nessuno
tutte b rango 2
scelta a l rango 1
tutte l rango 0
fine
```

**G03-5** ("winning" strategy that goes round the cycle) — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g03c5 a`.
```
CERTIFICATO 1
nome g03c5
istanza astratta
tipo PERDE
obiettivo W
radice b
database nessuno
tutte b rango 2
scelta a b rango 1
fine
```

**G03-6** — expected `VALIDO`.
```
CERTIFICATO 1
nome g03c6
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
scelta a l
tutte l
fine
```

**G03-7** (mutual attestation between two certificates: each counts on the other for the losing exit). Package {g03x, g03y}, request `NON_PERDE W a`, main g03x — expected `NON_VALIDO E_USCITA_NON_COPERTA g03x l`.
```
CERTIFICATO 1
nome g03x
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g03y NON_PERDE W b
tutte a
uscita b 1
uscita l 1
fine
```
```
CERTIFICATO 1
nome g03y
istanza astratta
tipo NON_PERDE
obiettivo W
radice b
database nessuno
rif 1 nome:g03x NON_PERDE W a
scelta b a
uscita a 1
fine
```

#### G04 — pair labelled won/lost coherently but drawn (review, point 1)

Two positions with a single move each, which leads to the other. The (lying) database says: p lost for the side to move, q won for the side to move. The local W/L equations are satisfied, the true value is a draw.

```
GRAFO 1
nodo p W -> q
nodo q B -> p
db p S
db q V
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| p | W | P | NP | NP |
| q | B | P | NP | NP |

Certifiable sets (6.5): G_W: p, q `NP` (by expansion); G_B: p, q `NP`. No `PE` node, because the loss labels are not certified.

**G04-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g04c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
tutte q
fine
```

**G04-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g04c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice p
database nessuno
tutte p
scelta q p
fine
```

**G04-3** — expected `NON_VALIDO E_SCONFITTA_NON_CERTIFICATA g04c3 p`.
```
CERTIFICATO 1
nome g04c3
istanza astratta
tipo PERDE
obiettivo W
radice p
database grafo
foglia p rango 0
fine
```

**G04-4** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g04c4 q` (any assignment of ranks fails on the cycle).
```
CERTIFICATO 1
nome g04c4
istanza astratta
tipo PERDE
obiettivo W
radice p
database nessuno
tutte p rango 2
scelta q p rango 1
fine
```

**G04-5** — expected `NON_VALIDO E_FOGLIA_FALSA g04c5 p`.
```
CERTIFICATO 1
nome g04c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database grafo
foglia p
fine
```

**G04-6** (two PERDE certificates that attest each other; each passes its own local checks). Package {g04x, g04y}, request `PERDE W p`, main g04x — expected `NON_VALIDO E_CICLO_PERDE g04x -`.
```
CERTIFICATO 1
nome g04x
istanza astratta
tipo PERDE
obiettivo W
radice p
database nessuno
rif 1 nome:g04y PERDE W q
tutte p rango 0
uscita q 1
fine
```
```
CERTIFICATO 1
nome g04y
istanza astratta
tipo PERDE
obiettivo W
radice q
database nessuno
rif 1 nome:g04x PERDE W p
scelta q p rango 0
uscita p 1
fine
```

#### G05 — transposition

c is reached from a and from b.

```
GRAFO 1
nodo r W -> a b
nodo a B -> c
nodo b B -> c d
nodo c W -> e
nodo d W ->
nodo e B ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | W | VW | NP | PE |
| a | B | VW | NP | PE |
| b | B | VB | PE | NP |
| c | W | VW | NP | PE |
| d | W | VB | PE | NP |
| e | B | VW | NP | PE |

**G05-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g05c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c e
tutte e
fine
```

**G05-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g05c2
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 3
tutte a rango 2
scelta c e rango 1
tutte e rango 0
fine
```

**G05-3** — expected `VALIDO`.
```
CERTIFICATO 1
nome g05c3
istanza astratta
tipo PERDE
obiettivo W
radice b
database nessuno
scelta b d rango 1
tutte d rango 0
fine
```

**G05-4** — expected `NON_VALIDO E_RISPOSTA_MANCANTE g05c4 b` (successor d).
```
CERTIFICATO 1
nome g05c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r b
tutte b
scelta c e
tutte e
fine
```

**G05-5** — expected `NON_VALIDO E_DUPLICATO g05c5 c`.
```
CERTIFICATO 1
nome g05c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c e
tutte e
scelta c e
fine
```

**G05-6** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g05c6 a`.
```
CERTIFICATO 1
nome g05c6
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 3
tutte a rango 1
scelta c e rango 1
tutte e rango 0
fine
```

**G05-7** — expected `VALIDO`.
```
CERTIFICATO 1
nome g05c7
istanza astratta
tipo NON_PERDE
obiettivo B
radice b
database nessuno
scelta b d
tutte d
fine
```

#### G06 — nested cycles

Inner cycle c–d, outer cycles a–b and a–b–c–d. l is a losing exit for W, w for B.

```
GRAFO 1
nodo a W -> b l
nodo b B -> c a
nodo c W -> d
nodo d B -> c a w
nodo l W ->
nodo w B ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| a | W | P | NP | NP |
| b | B | P | NP | NP |
| c | W | P | NP | NP |
| d | B | P | NP | NP |
| l | W | VB | PE | NP |
| w | B | VW | NP | PE |

**G06-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g06c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
tutte b
scelta c d
tutte d
tutte w
fine
```

**G06-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g06c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte l
scelta b c
tutte c
scelta d c
fine
```

**G06-3** — expected `NON_VALIDO E_RISPOSTA_MANCANTE g06c3 d` (successor w).
```
CERTIFICATO 1
nome g06c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
tutte b
scelta c d
tutte d
fine
```

**G06-4** — expected `NON_VALIDO E_TESTIMONE_FUORI g06c4 d`.
```
CERTIFICATO 1
nome g06c4
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte l
scelta b c
tutte c
scelta d w
fine
```

**G06-5** — expected `NON_VALIDO E_X_SENZA_MOSSE g06c5 w`.
```
CERTIFICATO 1
nome g06c5
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte l
scelta b c
tutte c
scelta d w
scelta w c
fine
```

**G06-6** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g06c6 d`.
```
CERTIFICATO 1
nome g06c6
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a rango 3
tutte l rango 0
scelta b c rango 2
tutte c rango 1
scelta d c rango 0
fine
```

#### G07 — cycle that crosses two certificates

```
GRAFO 1
nodo a W -> b z
nodo b B -> c
nodo c W -> d
nodo d B -> a
nodo z W ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| a | W | P | NP | NP |
| b | B | P | NP | NP |
| c | W | P | NP | NP |
| d | B | P | NP | NP |
| z | W | VB | PE | NP |

Certificates used by several tests:
```
CERTIFICATO 1
nome g07x
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g07y NON_PERDE W c
scelta a b
tutte b
uscita c 1
fine
```
```
CERTIFICATO 1
nome g07y
istanza astratta
tipo NON_PERDE
obiettivo W
radice c
database nessuno
rif 1 nome:g07x NON_PERDE W a
scelta c d
tutte d
uscita a 1
fine
```
```
CERTIFICATO 1
nome g07z
istanza astratta
tipo NON_PERDE
obiettivo W
radice c
database nessuno
rif 1 nome:g07w NON_PERDE W a
scelta c d
tutte d
uscita a 1
fine
```
```
CERTIFICATO 1
nome g07w
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g07z NON_PERDE W c
scelta a z
fine
```

**G07-1** — package {g07x, g07y}, request `NON_PERDE W a`, main g07x — expected `VALIDO` (the union {a, b, c, d} is closed).

**G07-2** — package {g07x, g07y}, request `NON_PERDE W c`, main g07y — expected `VALIDO`.

**G07-3** — package {g07x}, request `NON_PERDE W a`, main g07x — expected `NON_VALIDO E_RIF_MANCANTE g07x -`.

**G07-4** — package {g07z, g07w}, request `NON_PERDE W c`, main g07z — expected `NON_VALIDO E_TESTIMONE_FUORI g07w a` (the exit a of g07z is covered, but the partner of the cycle chooses the losing exit z, which it does not cover).

**G07-5** — expected `VALIDO`.
```
CERTIFICATO 1
nome g07c5
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte z
scelta b c
tutte c
scelta d a
fine
```

#### G08 — win that requires ranks

White wins everywhere; Black can go back (cycle r–a) but cannot save itself.

```
GRAFO 1
nodo r W -> a b
nodo a B -> r c
nodo b B -> d e
nodo c W -> t
nodo d W -> t
nodo e W -> d a
nodo t B ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | W | VW | NP | PE |
| a | B | VW | NP | PE |
| b | B | VW | NP | PE |
| c | W | VW | NP | PE |
| d | W | VW | NP | PE |
| e | W | VW | NP | PE |
| t | B | VW | NP | PE |

Ranks of the oracle (6.3) for PERDE G_B: t 0; c 1; d 1; e 2; b 3; r 4; a 5.

**G08-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g08c1
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
scelta e d rango 2
tutte t rango 0
fine
```

**G08-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g08c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r b
tutte b
scelta d t
scelta e d
tutte t
fine
```

**G08-3** (the cycle r–a is enough not to lose, not to win) — expected `VALIDO`.
```
CERTIFICATO 1
nome g08c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c t
tutte t
fine
```

**G08-4** (the same strategy as PERDE) — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g08c4 a`.
```
CERTIFICATO 1
nome g08c4
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 2
tutte a rango 1
scelta c t rango 1
tutte t rango 0
fine
```

**G08-5** — expected `NON_VALIDO E_RISPOSTA_MANCANTE g08c5 b` (successor e).
```
CERTIFICATO 1
nome g08c5
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
tutte t rango 0
fine
```

**G08-6** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g08c6 e`.
```
CERTIFICATO 1
nome g08c6
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
scelta e d rango 1
tutte t rango 0
fine
```

**G08-7** — expected `NON_VALIDO E_RECORD_MALFORMATO g08c7 e`.
```
CERTIFICATO 1
nome g08c7
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
scelta e d rango -1
tutte t rango 0
fine
```

#### G09 — database leaves

True labels except b2 (which has no moves and therefore does not count) and b (outside the domain).

```
GRAFO 1
nodo r W -> a b c d
nodo a B -> a2
nodo a2 W -> a
nodo b B -> b2
nodo b2 W ->
nodo c B -> c2
nodo c2 W ->
nodo d B -> d2
nodo d2 W ->
db a P
db b fuori
db b2 V
db c V cert
db d V
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | W | P | NP | NP |
| a | B | P | NP | NP |
| a2 | W | P | NP | NP |
| b | B | VB | PE | NP |
| b2 | W | VB | PE | NP |
| c | B | VB | PE | NP |
| c2 | W | VB | PE | NP |
| d | B | VB | PE | NP |
| d2 | W | VB | PE | NP |

**G09-1** — expected `VALIDO`, `PREMESSA COERENZA grafo obiettivo W`.
```
CERTIFICATO 1
nome g09c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database grafo
scelta r a
foglia a
fine
```

**G09-2** (the same node expanded instead of used as a leaf) — expected `VALIDO`, no premise.
```
CERTIFICATO 1
nome g09c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta a2 a
fine
```

**G09-3** — expected `NON_VALIDO E_FOGLIA_FUORI_DOMINIO g09c3 b`.
```
CERTIFICATO 1
nome g09c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database grafo
scelta r b
foglia b
fine
```

**G09-4** — expected `NON_VALIDO E_FOGLIA_FALSA g09c4 c`.
```
CERTIFICATO 1
nome g09c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database grafo
scelta r c
foglia c
fine
```

**G09-5** (favourable label on a node without moves: the rule prevails) — expected `NON_VALIDO E_X_SENZA_MOSSE g09c5 b2`.
```
CERTIFICATO 1
nome g09c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice b2
database grafo
foglia b2
fine
```

**G09-6** — expected `VALIDO`, `PREMESSA RANGHI grafo`.
```
CERTIFICATO 1
nome g09c6
istanza astratta
tipo PERDE
obiettivo W
radice c
database grafo
foglia c rango 0
fine
```

**G09-7** — expected `NON_VALIDO E_SCONFITTA_NON_CERTIFICATA g09c7 d`.
```
CERTIFICATO 1
nome g09c7
istanza astratta
tipo PERDE
obiettivo W
radice d
database grafo
foglia d rango 0
fine
```

**G09-8** — expected `VALIDO`.
```
CERTIFICATO 1
nome g09c8
istanza astratta
tipo PERDE
obiettivo W
radice d
database nessuno
scelta d d2 rango 1
tutte d2 rango 0
fine
```

**G09-9** — expected `NON_VALIDO E_FOGLIA_FALSA g09c9 a`.
```
CERTIFICATO 1
nome g09c9
istanza astratta
tipo PERDE
obiettivo W
radice a
database grafo
foglia a rango 0
fine
```

**G09-10** (for NON_PERDE an uncertified win is enough) — expected `VALIDO`, `PREMESSA COERENZA grafo obiettivo B`.
```
CERTIFICATO 1
nome g09c10
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database grafo
tutte r
foglia a
scelta b b2
tutte b2
foglia c
foglia d
fine
```

**G09-11** — expected `NON_VALIDO E_FOGLIA_SENZA_DATABASE g09c11 a`.
```
CERTIFICATO 1
nome g09c11
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
foglia a
fine
```

**G09-12** (`foglia` on a node of X without moves in PERDE: accepted by the rule) — expected `VALIDO`, no premise.
```
CERTIFICATO 1
nome g09c12
istanza astratta
tipo PERDE
obiettivo W
radice b2
database grafo
foglia b2 rango 0
fine
```

#### G10 — lying database: the premise is necessary

v is labelled a draw, but Black wins.

```
GRAFO 1
nodo u W -> v
nodo v B -> w
nodo w W ->
db v P
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| u | W | VB | PE | NP |
| v | B | VB | PE | NP |
| w | W | VB | PE | NP |

Certifiable sets for G_W: u, v `NP+PE` (incoherence reported by the oracle); w `PE`.

**G10-1** — expected `VALIDO`, `PREMESSA COERENZA grafo obiettivo W`. The result is false in the graph: the premise cannot be discharged, because the coherence scan on this database would fail (v labelled "W does not lose", it is Black's turn, and its only move leads to w, where White has no moves).
```
CERTIFICATO 1
nome g10c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice u
database grafo
scelta u v
foglia v
fine
```

**G10-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g10c2
istanza astratta
tipo PERDE
obiettivo W
radice u
database nessuno
tutte u rango 2
scelta v w rango 1
tutte w rango 0
fine
```

#### G11 — self-loop, non-alternating sides to move

```
GRAFO 1
nodo a W -> a b
nodo b W ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| a | W | P | NP | NP |
| b | W | VB | PE | NP |

**G11-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g11c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a a
fine
```

**G11-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome g11c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte b
fine
```

**G11-3** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g11c3 a`.
```
CERTIFICATO 1
nome g11c3
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a rango 1
tutte b rango 0
fine
```

**G11-4** — expected `NON_VALIDO E_TESTIMONE_FUORI g11c4 a`.
```
CERTIFICATO 1
nome g11c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
fine
```

#### G12 — strategy that requires the right choice at several levels

```
GRAFO 1
nodo r W -> a b
nodo a B -> c d
nodo b B -> e
nodo c W -> r
nodo d W -> f g
nodo e W ->
nodo f B ->
nodo g B -> r
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | W | P | NP | NP |
| a | B | P | NP | NP |
| b | B | VB | PE | NP |
| c | W | P | NP | NP |
| d | W | VW | NP | PE |
| e | W | VB | PE | NP |
| f | B | VW | NP | PE |
| g | B | P | NP | NP |

**G12-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g12c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c r
scelta d f
tutte f
fine
```

**G12-2** (different witness, still correct) — expected `VALIDO`.
```
CERTIFICATO 1
nome g12c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c r
scelta d g
tutte g
fine
```

**G12-3** — expected `VALIDO`.
```
CERTIFICATO 1
nome g12c3
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database nessuno
tutte r
scelta a c
tutte c
scelta b e
tutte e
fine
```

**G12-4** — expected `NON_VALIDO E_TESTIMONE_ILLEGALE g12c4 d` (e is in the graph but is not a successor of d).
```
CERTIFICATO 1
nome g12c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c r
scelta d e
fine
```

**G12-5** — expected `VALIDO`.
```
CERTIFICATO 1
nome g12c5
istanza astratta
tipo PERDE
obiettivo B
radice d
database nessuno
scelta d f rango 1
tutte f rango 0
fine
```

**G12-6** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g12c6 c`.
```
CERTIFICATO 1
nome g12c6
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 3
tutte a rango 2
scelta c r rango 1
scelta d f rango 1
tutte f rango 0
fine
```

**G12-7** — certificate g12c3, request `NON_PERDE W r` — expected `NON_VALIDO E_OBIETTIVO_ERRATO g12c3 -`.

**G12-8** — certificate g12c1, request `PERDE B r` — expected `NON_VALIDO E_TIPO_ERRATO g12c1 -`.

**G12-9** — request `NON_PERDE W r` — expected `NON_VALIDO E_RADICE_ERRATA g12c9 a`.
```
CERTIFICATO 1
nome g12c9
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta r a
tutte a
scelta c r
scelta d f
tutte f
fine
```

**G12-10** — expected `NON_VALIDO E_RADICE_ASSENTE g12c10 g`.
```
CERTIFICATO 1
nome g12c10
istanza astratta
tipo NON_PERDE
obiettivo W
radice g
database nessuno
scelta r a
tutte a
scelta c r
scelta d f
tutte f
fine
```

#### G13 — unreachable records

```
GRAFO 1
nodo r W -> s
nodo s B -> r
nodo u W -> v
nodo v B ->
nodo w B -> x
nodo x W ->
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | W | P | NP | NP |
| s | B | P | NP | NP |
| u | W | VW | NP | PE |
| v | B | VW | NP | PE |
| w | B | VB | PE | NP |
| x | W | VB | PE | NP |

**G13-1** (unreachable but correct records) — expected `VALIDO`.
```
CERTIFICATO 1
nome g13c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
scelta u v
tutte v
fine
```

**G13-2** (unreachable and wrong record) — expected `NON_VALIDO E_RISPOSTA_MANCANTE g13c2 w` (successor x).
```
CERTIFICATO 1
nome g13c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
tutte w
fine
```

**G13-3** — expected `NON_VALIDO E_X_SENZA_MOSSE g13c3 x`.
```
CERTIFICATO 1
nome g13c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
tutte w
scelta x r
fine
```

**G13-4** — expected `NON_VALIDO E_NODO_NON_VALIDO g13c4 zz`.
```
CERTIFICATO 1
nome g13c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
scelta zz s
fine
```

#### G14 — lemmas and composition between goals

```
GRAFO 1
nodo r B -> a b
nodo a W -> c
nodo b W -> c
nodo c B -> d e
nodo d W ->
nodo e W -> c
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| r | B | VB | PE | NP |
| a | W | VB | PE | NP |
| b | W | VB | PE | NP |
| c | B | VB | PE | NP |
| d | W | VB | PE | NP |
| e | W | VB | PE | NP |

Correct lemma g14c and wrong lemma g14k:
```
CERTIFICATO 1
nome g14c
istanza astratta
tipo PERDE
obiettivo W
radice c
database nessuno
scelta c d rango 1
tutte d rango 0
fine
```
```
CERTIFICATO 1
nome g14k
istanza astratta
tipo PERDE
obiettivo W
radice c
database nessuno
scelta c d rango 0
tutte d rango 0
fine
```

**G14-1** — package {g14t, g14c} — expected `VALIDO`.
```
CERTIFICATO 1
nome g14t
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14c PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

**G14-2** (a PERDE for G_W used as a lemma in a NON_PERDE for G_B) — package {g14n, g14c} — expected `VALIDO`.
```
CERTIFICATO 1
nome g14n
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database nessuno
rif 1 nome:g14c PERDE W c
scelta r a
tutte a
uscita c 1
fine
```

**G14-3** — package {g14m, g14c} — expected `NON_VALIDO E_RIF_INCOMPATIBILE g14m -` (a NON_PERDE for G_W cannot cite a PERDE for G_W).
```
CERTIFICATO 1
nome g14m
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g14c PERDE W c
scelta a c
uscita c 1
fine
```

**G14-4** — package {g14u, g14c} — expected `NON_VALIDO E_USCITA_NON_COPERTA g14u e`.
```
CERTIFICATO 1
nome g14u
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14c PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
uscita e 1
fine
```

**G14-5** — package {g14v, g14c} — expected `NON_VALIDO E_RIF_MANCANTE g14v -`.
```
CERTIFICATO 1
nome g14v
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:assente PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

**G14-6** (wrong lemma: the error is reported in the lemma) — package {g14w, g14k} — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE g14k c`.
```
CERTIFICATO 1
nome g14w
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14k PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

**G14-7** — package {g14z, g14c} — expected `NON_VALIDO E_RIF_INCOMPATIBILE g14z -` (declared root d, but the root of g14c is c).
```
CERTIFICATO 1
nome g14z
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14c PERDE W d
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

#### G15 — obligations of the wrong player and duplicates

```
GRAFO 1
nodo p W -> q r
nodo q B -> p
nodo r B -> p
fine
```

| node | side to move | value | G_W | G_B |
|---|---|---|---|---|
| p | W | P | NP | NP |
| q | B | P | NP | NP |
| r | B | P | NP | NP |

**G15-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome g15c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
tutte q
fine
```

**G15-2** (the same p, with the obligation of the other colour, in another certificate) — expected `VALIDO`.
```
CERTIFICATO 1
nome g15c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice p
database nessuno
tutte p
scelta q p
scelta r p
fine
```

**G15-3** (p with both obligations in the same certificate) — expected `NON_VALIDO E_DUPLICATO g15c3 p`.
```
CERTIFICATO 1
nome g15c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
tutte q
tutte p
fine
```

**G15-4** — expected `NON_VALIDO E_TIPO_NODO g15c4 q`.
```
CERTIFICATO 1
nome g15c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
scelta q p
fine
```

**G15-5** (the same node as record and as exit) — package {g15x, g15c1} — expected `NON_VALIDO E_DUPLICATO g15x q`.
```
CERTIFICATO 1
nome g15x
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
rif 1 nome:g15c1 NON_PERDE W p
scelta p q
tutte q
uscita q 1
fine
```

### 8.3 Real positions

Successors verified with `dama_verify succ` on 2026-11-12. The fake tables:

T1:
```
TABELLA-FINTA 1
copertura 1
W:WK14:B13 V cert
B:WK14:B10 P
B:W30:BK22,K27 V
fine
```

T2 (like T1, but the win is not certified):
```
TABELLA-FINTA 1
copertura 1
W:WK14:B13 V
B:WK14:B10 P
B:W30:BK22,K27 V
fine
```

In T1 `B:WK14:B10` is outside the domain (White would have the capture 14x5) and `B:W30:BK22,K27` is not covered (two black pieces): they are there on purpose. The label of `W:WK14:B13` is true (R3).

#### R1 — `W:W30:BK26,K27` (example E15a): White has no moves

Value: Black wins. G_W `PE`, G_B `NP`.

**R1-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome r1c1
istanza dama
tipo PERDE
obiettivo W
radice W:W30:BK26,K27
regole @REGOLE@
database nessuno
tutte W:W30:BK26,K27 rango 0
fine
```

**R1-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome r1c2
istanza dama
tipo NON_PERDE
obiettivo B
radice W:W30:BK26,K27
regole @REGOLE@
database nessuno
tutte W:W30:BK26,K27
fine
```

**R1-3** — expected `NON_VALIDO E_X_SENZA_MOSSE r1c3 W:W30:BK26,K27`.
```
CERTIFICATO 1
nome r1c3
istanza dama
tipo NON_PERDE
obiettivo W
radice W:W30:BK26,K27
regole @REGOLE@
database nessuno
scelta W:W30:BK26,K27 B:W26:BK27
fine
```

**R1-4** (with `--db finta T1`; label absent and material not covered, but the rule prevails) — expected `NON_VALIDO E_X_SENZA_MOSSE r1c4 W:W30:BK26,K27`.
```
CERTIFICATO 1
nome r1c4
istanza dama
tipo NON_PERDE
obiettivo W
radice W:W30:BK26,K27
regole @REGOLE@
database finta @T1@
foglia W:W30:BK26,K27
fine
```

#### R2 — `W:W30:BK22`: two White moves, both losing

Successors: `W:W30:BK22` → `B:W26:BK22`, `B:W27:BK22` (in this key order). `B:W26:BK22` → `W:W:BK29` (capture 22x29, compulsory). `B:W27:BK22` → `W:W:BK31` (capture 22x31). `W:W:BK29` and `W:W:BK31`: White has no pieces, so it has no moves. Value: Black wins in 2 Black moves. G_W `PE`, G_B `NP`.

**R2-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome r2c1
istanza dama
tipo PERDE
obiettivo W
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22 rango 2
scelta B:W26:BK22 W:W:BK29 rango 1
scelta B:W27:BK22 W:W:BK31 rango 1
tutte W:W:BK29 rango 0
tutte W:W:BK31 rango 0
fine
```

**R2-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome r2c2
istanza dama
tipo NON_PERDE
obiettivo B
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22
scelta B:W26:BK22 W:W:BK29
scelta B:W27:BK22 W:W:BK31
tutte W:W:BK29
tutte W:W:BK31
fine
```

**R2-3** — expected `NON_VALIDO E_RISPOSTA_MANCANTE r2c3 W:W30:BK22` (successor `B:W27:BK22`).
```
CERTIFICATO 1
nome r2c3
istanza dama
tipo PERDE
obiettivo W
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22 rango 2
scelta B:W26:BK22 W:W:BK29 rango 1
tutte W:W:BK29 rango 0
fine
```

**R2-4** (witness that ignores the compulsory capture) — expected `NON_VALIDO E_TESTIMONE_ILLEGALE r2c4 B:W26:BK22`.
```
CERTIFICATO 1
nome r2c4
istanza dama
tipo NON_PERDE
obiettivo B
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22
scelta B:W26:BK22 W:W26:BK18
scelta B:W27:BK22 W:W:BK31
tutte W:W:BK31
fine
```

#### R3 — `W:WK14:B13`: White win with quiet moves

Line: 14-18 (the king places itself in front of the man); Black has only 13-17; 18-21 blocks the man on 17, which cannot capture the king and has no empty squares: Black has no moves.

Successors: `W:WK14:B13` → `B:WK10:B13`, `B:WK11:B13`, `B:WK18:B13`, `B:WK19:B13`. `B:WK18:B13` → `W:WK18:B17` (only one). `W:WK18:B17` → `B:WK13:B17`, `B:WK14:B17`, `B:WK21:B17`, `B:WK22:B17`. `B:WK21:B17` → none. Value: White wins. G_W `NP`, G_B `PE`.

**R3-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome r3p
istanza dama
tipo PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK18:B13 rango 3
tutte B:WK18:B13 rango 2
scelta W:WK18:B17 B:WK21:B17 rango 1
tutte B:WK21:B17 rango 0
fine
```

**R3-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome r3c2
istanza dama
tipo NON_PERDE
obiettivo W
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK18:B13
tutte B:WK18:B13
scelta W:WK18:B17 B:WK21:B17
tutte B:WK21:B17
fine
```

**R3-3** — expected `NON_VALIDO E_TESTIMONE_FUORI r3c3 W:WK14:B13`.
```
CERTIFICATO 1
nome r3c3
istanza dama
tipo PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK10:B13 rango 3
tutte B:WK18:B13 rango 2
scelta W:WK18:B17 B:WK21:B17 rango 1
tutte B:WK21:B17 rango 0
fine
```

**R3-4** — expected `NON_VALIDO E_RISPOSTA_MANCANTE r3c4 W:WK14:B13` (first uncovered successor in key order: `B:WK10:B13`).
```
CERTIFICATO 1
nome r3c4
istanza dama
tipo NON_PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
tutte W:WK14:B13
fine
```

**R3-5** — expected `NON_VALIDO E_RANGO_NON_DECRESCENTE r3c5 B:WK18:B13`.
```
CERTIFICATO 1
nome r3c5
istanza dama
tipo PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK18:B13 rango 3
tutte B:WK18:B13 rango 2
scelta W:WK18:B17 B:WK21:B17 rango 2
tutte B:WK21:B17 rango 0
fine
```

#### R4 — `B:WK14:B10`: position outside the domain, then leaf

Black has no captures (the man does not capture the king), but White, if it were its turn, would capture with 14x5: the position is outside the domain even though T1 contains a value. Only successor: 10-13 → `W:WK14:B13`, which is in the domain (no capture for anyone, one piece per side) and is position R3. Value: White wins. G_W `NP`, G_B `PE`.

**R4-1** (with `--db finta T1`) — expected `VALIDO`, `PREMESSA COERENZA finta @T1@ obiettivo W`.
```
CERTIFICATO 1
nome r4c1
istanza dama
tipo NON_PERDE
obiettivo W
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
tutte B:WK14:B10
foglia W:WK14:B13
fine
```

**R4-2** (with `--db finta T1`) — expected `NON_VALIDO E_FOGLIA_FUORI_DOMINIO r4c2 B:WK14:B10` (detail: the other player would have a capture).
```
CERTIFICATO 1
nome r4c2
istanza dama
tipo NON_PERDE
obiettivo W
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
foglia B:WK14:B10
fine
```

**R4-3** (with `--db finta T1`) — expected `VALIDO`, `PREMESSA RANGHI finta @T1@`.
```
CERTIFICATO 1
nome r4c3
istanza dama
tipo PERDE
obiettivo B
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
tutte B:WK14:B10 rango 1
foglia W:WK14:B13 rango 0
fine
```

**R4-4** — the file of R4-3 with `database finta @T2@`, run with `--db finta T2` — expected `NON_VALIDO E_SCONFITTA_NON_CERTIFICATA r4c3 W:WK14:B13`.

**R4-5** (composition without database) — package {r4c5, r3p} — expected `VALIDO`, no premise.
```
CERTIFICATO 1
nome r4c5
istanza dama
tipo PERDE
obiettivo B
radice B:WK14:B10
regole @REGOLE@
database nessuno
rif 1 nome:r3p PERDE B W:WK14:B13
tutte B:WK14:B10 rango 0
uscita W:WK14:B13 1
fine
```

**R4-6** (with `--db finta T1`) — expected `NON_VALIDO E_FOGLIA_FALSA r4c6 W:WK14:B13`.
```
CERTIFICATO 1
nome r4c6
istanza dama
tipo NON_PERDE
obiettivo B
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
scelta B:WK14:B10 W:WK14:B13
foglia W:WK14:B13
fine
```

#### R5 — `B:W30:BK22,K27`: material not covered

Black has five moves: `W:W30:BK18,K27`, `W:W30:BK19,K27`, `W:W30:BK22,K23`, `W:W30:BK22,K31`, `W:W30:BK26,K27`. No capture for anyone. 22-26 leads to R1, where White has no moves. Value: Black wins. G_W `PE`, G_B `NP`.

**R5-1** — expected `VALIDO`.
```
CERTIFICATO 1
nome r5c1
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK26,K27
tutte W:W30:BK26,K27
fine
```

**R5-2** — expected `VALIDO`.
```
CERTIFICATO 1
nome r5c2
istanza dama
tipo PERDE
obiettivo W
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK26,K27 rango 1
tutte W:W30:BK26,K27 rango 0
fine
```

**R5-3** (with `--db finta T1`) — expected `NON_VALIDO E_FOGLIA_FUORI_DOMINIO r5c3 B:W30:BK22,K27` (detail: material not covered).
```
CERTIFICATO 1
nome r5c3
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database finta @T1@
foglia B:W30:BK22,K27
fine
```

**R5-4** — expected `NON_VALIDO E_TESTIMONE_ILLEGALE r5c4 B:W30:BK22,K27` (21 is not a neighbour of 22).
```
CERTIFICATO 1
nome r5c4
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK21,K27
fine
```

**R5-5** (non-canonical FEN) — expected `NON_VALIDO E_NODO_NON_VALIDO r5c5 W:W30:BK27,K26`.
```
CERTIFICATO 1
nome r5c5
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK27,K26
tutte W:W30:BK27,K26
fine
```

**R5-6** — the file of R5-1 with `regole` followed by 64 zeros — expected `NON_VALIDO E_REGOLE r5c1 -`.

### 8.4 Generated tests

Besides the written corpus, the suite must generate:

1. **Binary.** Every valid certificate of the draughts instance in 8.3 converted to binary passes with the same result. Mutations of the binary file, each with the expected code: a byte changed in a nodes block (`E_CHECKSUM`); two records swapped with the digests recomputed (`E_ORDINE`); a duplicated record with recomputed digests (`E_DUPLICATO`); a non-zero reserved byte with recomputed digests (`E_RECORD_MALFORMATO`); truncated file (`E_FORMATO`); version 2 (`E_VERSIONE`); `canonizzazione = 1` (`E_FORMATO`). A certificate with more than 65536 records (for example a chain generated in the draughts instance or a PERDE graph built with the oracle) tests the boundaries between blocks; the same file verified with minimal `--memoria` and with `--fusione` gives the same result.
2. **Random graphs.** Graphs from 1 to 12 nodes, with and without self-loops and `db` lines (true or false labels). For every node and goal: the oracle (6.5) says whether a certificate exists; if it exists, the one built by the oracle passes; if it does not exist, every proposed certificate must fail. Mutations of the valid certificates (removing a record, changing a witness, changing a kind, lowering a rank, inverting the goal): the checker accepts the mutated certificate if and only if all its records satisfy the local conditions, computed independently by the oracle.
3. **Random composition.** A valid certificate split at random into several certificates with exits (even cyclic, for NON_PERDE) remains valid; a PERDE certificate split so as to create a cycle of references gives `E_CICLO_PERDE`.

Points 2 and 3, and the comparison between the two independent checkers (`verify/` and `ref/`) on every case, are implemented by `scripts/confronta_cert.py` (launched by `scripts/test_all.sh`; results of the large campaign in `scripts/RISULTATI_CONFRONTO_CERT.md`). Point 1 is in `verify/tests/cert_corpus.cpp`; `confronta_cert.py` adds to it the conversion to binary of every generated draughts case and binary mutations on generated files.

### 8.5 Coverage of the exit criteria of phase 2

| Semantic error (DESIGN, phase 2) | Codes | Tests |
|---|---|---|
| omitted opponent reply | `E_RISPOSTA_MANCANTE` | G02-5, G03-1, G05-4, G06-3, R2-3, R3-4 |
| swapped colour | `E_TIPO_NODO`, `E_OBIETTIVO_ERRATO` | G02-10, G15-4, G12-7 |
| non-existent reference | `E_RIF_MANCANTE` | G07-3, G14-5 |
| false database leaf | `E_FOGLIA_FALSA`, `E_FOGLIA_FUORI_DOMINIO`, `E_SCONFITTA_NON_CERTIFICATA` | G04-3, G04-5, G09-3, G09-4, G09-7, R4-2, R4-4, R4-6, R5-3 |
| cycle with a losing exit | `E_RISPOSTA_MANCANTE`, `E_USCITA_NON_COPERTA`, `E_TESTIMONE_FUORI` | G03-1, G03-7, G07-4 |
| non-decreasing rank | `E_RANGO_NON_DECRESCENTE` | G02-8, G03-5, G04-4, G08-4, G08-6, R3-5 |
| circular attestation | `E_CICLO_PERDE` | G04-6 |

---

## 9. Decisions and open questions

### 9.1 Decisions taken where DESIGN left room

| # | Decision | Reason |
|---|---|---|
| D1 | A valid certificate certifies **all** its nodes, not only the root; unreachable records are checked too | It allows any node to be cited as a lemma and makes the check independent of reachability |
| D2 | Explicit kind in the record (`scelta`/`tutte`/`foglia`), redundant with respect to the side to move | A swapped colour is detected on the first record instead of as an indirect error |
| D3 | "Without moves" always prevails over the database; the database is not consulted for a node without moves | A wrong label on a terminal can never save X nor condemn it |
| D4 | The witness is the complete key of the resulting position (13 bytes), not an index into the list of moves | A disagreement between generators becomes an explicit error (`E_TESTIMONE_ILLEGALE`) instead of a different move chosen silently |
| D5 | Divided domain predicate: captures and pieces present computed by the checker with `verify/`; material, stored side to move and value from the raw reader | DESIGN 2.4 forbids move generation in `egdb_raw/`, but the domain requires the captures |
| D6 | PERDE leaves require `certificata = sì`; Kingsrow always answers `no` | DESIGN 2.2 and review point 1: an uncertified loss label is only a hint |
| D7 | Cyclic NON_PERDE references allowed (the union is verified); cyclic PERDE references forbidden | The closure of the union is a greatest fixed point and tolerates cycles; ranks of different certificates are not compared |
| D8 | A NON_PERDE for G_X may cite a PERDE for G_Y | A proved win of X is also a non-loss, and won results are reused without rewriting them |
| D9 | The producer's generator field is informative; the checker always uses its own generator and prints its own build digest | The producer uses `core/`, which is not trusted: its identity serves diagnosis, not validity |
| D10 | The rules digest is on `REGOLE.md` with CR LF → LF and is embedded in the checker | Same digest on Windows and WSL; a change of the rules invalidates the old certificates, as it must |
| D11 | SHA-256 for all digests (blocks, files, content, rules, database) | A single algorithm in the trusted base, with public test vectors |
| D12 | Big-endian integers; fixed-length records; blocks of 65536 records with digest | Byte order coincides with numeric order; direct access to the blocks; limited memory |
| D13 | 32-bit rank | Stage ranks are at most the number of nodes; larger certificates are split by composition |
| D14 | The first error is defined by a fixed order of the checks, identical in the two limited-memory modes | Reproducible tests, comparable between implementations |
| D15 | No colour canonicalisation in version 1; field reserved for the future version | DESIGN 4.3: the first verifier works on non-canonical positions; T stays outside the trusted base |
| D16 | Binary format only for the draughts instance | Abstract graphs are small; the core code is the same anyway |
| D17 | Text with `nome:` references only between text files | Hand-written tests cannot contain hand-computed digests |
| D18 | Three modes (complete, incremental, with open obligations), with different first output lines | The manager needs partial verifications, but only the complete one can produce `VALIDO` |

### 9.2 Inconsistencies or points of DESIGN.md to be corrected

1. **DESIGN 2.4 point 3 and table 4.2** attribute to `egdb_raw/` "the definition of the domain" and at the same time forbid move generation. The domain of 2.5 requires knowing whether someone has a capture, that is move generation. This specification moves the structural part of the predicate into the checker (D5); DESIGN must be aligned.
2. **DESIGN 2.2, PERDE certificate**: "database leaves whose loss label has been certified with ranks". With only the Kingsrow W/L/D database this certification does not exist, so PERDE certificates cannot stop at the database: they must expand down to positions without moves, or cite other PERDE certificates. In the draw scenario it is not needed; if the value were a win the cost of PERDE certificates near the endgames would be much higher than that of NON_PERDE ones.
3. **DESIGN phase 4**: "both outcomes (NON_PERDE and PERDE) certified" on sets V and A. For the same reason, on set A (database limited to k−m pieces) the PERDE certificates will not use leaves: this must be kept in mind in the quotas of solved cases.
4. **DESIGN 4.7**, "complete nodes": interpreted here as "all the nodes of the set, each with its record", without the successor lists, which the checker regenerates (DESIGN 2.2 requires it). Successor lists in the file would be useless and dangerous.
5. **DESIGN 2.2, NON_PERDE**, first case: a valid leaf with X to move without moves would be accepted literally. The precedence of the rule (D3) closes the case; DESIGN can cite it.
6. **DESIGN 2.5** does not say that the coherence scan and the checker must use the same valid-leaf predicate. It is necessary: otherwise the closure proved by the scan is not the one used by the certificates (3.1).

### 9.3 Open questions for the coordinator

| # | Question | Proposal |
|---|---|---|
| Q1 | Freeze `REGOLE.md` before phase 4? Every change, even editorial, changes the digest and invalidates all the certificates produced | Freeze; editorial corrections go in a separate file |
| Q2 | Format of the coherence scan report that discharges `PREMESSA COERENZA`, and whether the checker should read it directly | Define it in phase 3; the checker reads it with `--premesse` and turns the discharged premises into `SCARICATA` ("discharged") lines |
| Q3 | How to certify the loss labels of a database (`PREMESSA RANGHI`) if the value turned out to be a win: Kingsrow MTC with a scan of the ranks, or own `retro/` database with ranks | Decide only if needed; until then `sconfitta_certificata` is always false for the real databases |
| Q4 | Computing the digest of all the database files (over 100 GB) at every run of the checker is costly | Mandatory in the complete verification; in the incremental one a manifest already verified by the same build is allowed |
| Q5 | Must the checker reject certificates produced with a generator whose identity differs from an expected list? | No (D9); at most a warning |
| Q6 | Is a binary format also needed for the abstract instance (large synthetic graphs to measure the checker)? | Not in version 1 |
| Q7 | Compact the witness into a 1-byte index in version 2, after the measurements of certificate size (DESIGN 8, point 3) | Decide after the measurements of phase 5 |
| Q8 | Where the ledger of the incremental mode resides and who may write it | Only the checker, in a folder of the manager, with the build digest in every line |
| Q9 | Can a reference point to a certificate with a different database (for example a lemma proved without database or with the fake table)? | Version 1: no, a single database per run; certificates without database are always compatible |

### 9.4 Points left open by the text, decided after the comparison of the two checkers

The two checkers (`verify/`, `ref/`) were written independently from this document and compared case by case (`scripts/confronta_cert.py`). Where the text was silent or could be read in two ways, the reading chosen is the one that follows; both checkers apply it and the comparison checks it. Decisions N1–N10 are the coordinator's; N11–N23 were taken during the comparison and the coordinator may revise them.

| # | Decision | Reason |
|---|---|---|
| N1 | Table of 2.5 and order of 7.1: 7.1 prevails. `tutte` on a node of X without moves in NON_PERDE gives `E_TIPO_NODO` (the kind is checked before the successors) | The order of the checks is normative (D14); case G01-3 |
| N2 | Header, text and binary: magic or first line → version (`E_VERSIONE`) → other fields (`E_FORMATO`) → header digest (`E_CHECKSUM`). A file of unknown version gives `E_VERSIONE` even if the rest has another form. Text: `CERTIFICATO <v>` with `<v>` of digits only and different from `1` (also `01`, also if followed by other symbols) is `E_VERSIONE`; the certificate is reported with the digest, because the `nome` has not yet been read | 5.8: a future version may change all the rest, and the checker must say "version" and not "format" |
| N3 | Binary: the digest of a block is checked before interpreting its records | 8.4 point 1: an altered byte in a block must give `E_CHECKSUM`, never a field error |
| N4 | Text: unknown keyword → `E_FORMATO`; body keyword (`uscita`, `scelta`, `tutte`, `foglia`) with fields wrong in number or form (missing witness, extra field, invalid rank, `uscita` index without a `rif` line) → `E_RECORD_MALFORMATO`. Wrong header lines and wrong `rif` lines remain `E_FORMATO` | `E_RECORD_MALFORMATO` is "record with disallowed fields" (7.2). For the `rif` lines the choice is ours: their indices (1, 2, 3, …) are structure of the file like the header, and both authors treated them this way |
| N5 | The node of an `E_FORMATO` line is always `-` (the line number goes in the detail). An invalid binary key is reported as `-` with the key in hexadecimal in the detail | 7.3 allows as node only an id, a canonical FEN or `-` |
| N6 | Two files of the package with the same `nome` and different content: `E_DUPLICATO <nome> -`, detected when a `nome:` reference to that name is resolved. The same content under two paths is a single file | 7.1 gave no place to this check; an ambiguous name does no harm as long as nobody uses it |
| N7 | Usage errors (code 2, message on standard error, no verdict line): main certificate of an instance different from that of the verification, malformed fake table, invalid requested root, `--db` with `--grafo`, wrong options or files. A malformed graph remains `NON_VALIDO E_GRAFO_MALFORMATO - -` with code 2. A certificate that declares a database impossible for its instance (`database grafo` in draughts, `finta` or `kingsrow2` in the abstract one) is `E_FORMATO` | They are errors of the invocation or of the test input, not of the certificate |
| N8 | The header of a referenced certificate is read when the reference is resolved (it is needed for `E_RIF_INCOMPATIBILE`); an error in it is attributed to the referenced certificate. The complete reading happens when the referenced certificate is visited | It is the first moment the header is needed; attributing the error to the citing certificate would be misleading |
| N9 | Binary: references not sorted by digest → `E_ORDINE`; repeated → `E_DUPLICATO` | As for exits and nodes (5.5.4) |
| N10 | The requirement of 4.2 (same instance, rules, database) applies to the closure of the main certificate, not to the unrelated files of the folder | 4.3 defines validity on the closure; a package may contain jobs of other requests |
| N11 | Inside a text line or a binary record the checks follow the list of phase 1 of 7.1: `E_FORMATO`, `E_ORDINE`, `E_DUPLICATO`, `E_RECORD_MALFORMATO`, `E_NODO_NON_VALIDO` (node, then witness). In the complete reading the validity of the root is checked first. Body line without node: `E_RECORD_MALFORMATO` with node `-` | Applying to the line the same order given for the file is the most direct reading of 7.1 |
| N12 | For text reading errors (`E_DUPLICATO`, `E_RECORD_MALFORMATO`, `E_NODO_NON_VALIDO`) and for `E_RADICE_ERRATA` the node is printed as written in the file, even if it is not a valid node | The corpus requires it (R5-5 prints `W:W30:BK27,K26`, not canonical); the symbols of the text are printable ASCII without spaces, so the line stays readable |
| N13 | `<etichetta>` (line `nome`, target `nome:`) has the grammar of `<id>` of 5.2 | 5.3 did not give it; the `nome` appears in the output in place of the certificate and must be a simple symbol |
| N14 | The `nome` of a file of the package is its second line, if it is exactly `nome <etichetta>` and the first begins with `CERTIFICATO`; the rest of the header is not needed to find it | This way a referenced certificate with a broken header is found and its error is reported on it (N8), instead of a misleading `E_RIF_MANCANTE` |
| N15 | Two `rif` lines with the same written target: `E_DUPLICATO` (citing certificate, node `-`). The same certificate cited once by name and once by digest: two distinct references, allowed | The key of a reference is its target (7.2); recognising that two different targets indicate the same file would require resolving them during reading, and the case has nothing incorrect |
| N16 | Requested root: in the draughts instance any FEN accepted by `INTERFACCIA_CLI.md`, brought into canonical form; in the abstract instance a declared id; otherwise usage error. `E_RADICE_ERRATA` compares the declared root as written (text) or its key (binary) with the canonical request: a non-canonical declared root gives `E_RADICE_ERRATA` in phase 0, not `E_NODO_NON_VALIDO` | The command line follows the common interface (tolerant FEN); the certificate instead must be canonical (5.3), and phase 0 comes before the complete reading |
| N17 | Warning lines: `AVVISO riferimento-non-usato <certificato> <bersaglio come scritto>` and `AVVISO uscita-non-usata <certificato> <nodo>`, per certificate in visit order, first the references (by index) then the exits (in the order of the file or of the keys). An exit is used if it is the witness of a `scelta` or a successor of a `tutte` of the same certificate | 4.1 asks for the two warnings without giving their form; the target as written identifies the reference even when the indices change (the binary reorders them) |
| N18 | Text: in a comment any byte is allowed; outside comments only space, tab and printable ASCII; a CR not followed by LF is not an end of line and is a disallowed byte. The error (`E_FORMATO`) is reported when the line is reached in the order of the file | 5.2 ignores "the text from `#` to end of line"; reporting the error in the order of the file preserves D14 |
| N19 | Fake table: `copertura <n>` with at most 9 digits, without leading zeros | Common practical limit; the table is a test input |
| N20 | Abstract instance: the `grafo` database is always loaded, even without `db` lines | The graph is the database (5.2); without `db` lines every node answers `NON_FOGLIA`, which already gives the rejection with the right code |
| N21 | The identity of a binary file too short to have the trailer (fewer than 40 bytes) is the SHA-256 of its bytes | It serves only to resolve `sha256:` references; such a file is never valid |
| N22 | The `<certificato>` of a `NON_VALIDO` line is the `nome` if it has already been read, otherwise the content digest (for example with `E_VERSIONE`, N2) | 7.3 says "the `nome` (text)"; before having read it the checker does not know it |
| N23 | `rif` line: the index is written exactly `1`, `2`, … (without leading zeros); the `uscita` index is a decimal integer without leading zeros between 1 and the number of references; the rank is at most 4294967295 (5.3). The text has no other limits of depth or size | The text serves for tests and hand-written graphs (5.3) |
