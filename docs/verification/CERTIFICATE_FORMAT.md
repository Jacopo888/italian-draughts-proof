# Certificate format: a self-contained specification

This document specifies the certificate files of the proof that Italian draughts is a draw, precisely enough to write
a checker for them from scratch. It is derived from the code of the project's checker (`verify/src/cert_*.cpp`,
`verify/src/fen.cpp`, `verify/src/board.cpp`, `verify/include/dama_verify/cert.hpp` in the source snapshot) and
cross-checked with the project's specification `docs/CERTIFICATE_SPEC.md` (a translation; the Italian
`docs/italian/CERTIFICATI.md` is the original) and with the independent second checker `tools/audit/5/sc5.cpp`. Where the
specification and the code differ, this document follows the code and says so (section 10).

Only what the real proof uses is specified in full: certificates of type `NON_PERDE` ("does not lose") for the
Italian draughts instance, in text and binary form, composed by references, with database leaves read from the
Kingsrow database. The other parts of the format (type `PERDE`, abstract graphs, fake tables, references by name)
are summarised in section 9.

Italian words in `code` are part of the format and are not translated; section 11 is a glossary.

Contents: 1 Positions · 2 Successors · 3 Digests · 4 Text certificate · 5 Binary certificate · 6 Closure and
package · 7 Acceptance conditions (the checklist) · 8 The database leaf · 9 Parts not used by the proof ·
10 Differences from `CERTIFICATE_SPEC.md` · 11 Glossary

---

## 1. Positions

### 1.1 Board and squares

The 32 dark squares are numbered 1–32 as in the rules (`docs/REGOLE.md` 2.1–2.3, English reading aid
`docs/RULES.md`): row by row from the top left, Black's back row is 1–4, White's back row is 29–32. White men move
towards lower numbers and promote on 1–4; Black men move towards higher numbers and promote on 29–32. A position is
the placement of the pieces plus the side to move; nothing else (no move counters, no history).

### 1.2 Validity

A position is **valid** if and only if: no square holds two pieces; no white man stands on squares 1–4; no black man
stands on squares 29–32. Nothing else is checked: any number of pieces, including zero for one side or both, is valid.
(`verify/src/board.cpp` `validate`.)

### 1.3 FEN (text form)

```
<side>:W<white list>:B<black list>
```

`<side>` is `W` (White to move) or `B` (Black to move). Each list is empty or a comma-separated list of items
`[K]<square>`, `K` marking a king, `<square>` a decimal number 1–32 without leading zeros. Example: the initial
position is `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`; `B:WK26:BK4` is a white king on
26, a black king on 4, Black to move; `W:WK6:B` has no black pieces.

In a certificate every position must be written in **canonical form**: no spaces, no wrapper, no final dot, items in
increasing square order, `K` directly before the number. A checker must reject any other spelling (the project's
checker parses the text and requires that printing it back gives the identical string, `cert_dama.cpp` `parse_node`).
On the command line, and only there, a tolerant form is accepted (items in any order, a final `.`, the wrapper
`[FEN "..."]`, surrounding white space; `docs/MOVE_GENERATOR_CLI.md` 1).

### 1.4 Key (binary form, 13 bytes)

| byte | content |
|---|---|
| 0 | side to move: 0 = White, 1 = Black |
| 1–4 | mask of all white pieces, unsigned 32-bit big-endian |
| 5–8 | mask of all black pieces, same |
| 9–12 | mask of the kings (of both colours), same |

Square *n* is bit 2^(n−1). A key is valid if: byte 0 ∈ {0, 1}; white ∩ black = ∅; kings ⊆ white ∪ black; the
position it denotes is valid (1.2). Keys are compared as byte strings (`memcmp`); with big-endian fields this is the
numeric order of (side, white, black, kings), so all White-to-move positions sort before all Black-to-move ones.

Worked example: `B:WK26:BK4` → side 1; white = 2^25 = `02000000`; black = 2^3 = `00000008`; kings = 2^25 + 2^3 =
`02000008`; key `01 02000000 00000008 02000008` (hex, spaces added).

---

## 2. Successors

`succ(q)` is the set of **positions** reachable from q by one legal move under `docs/REGOLE.md` (capture compulsory;
capture priorities R1–R5 of section 5.2 applied to complete capture sequences; a move is identified by the position it
produces, so two legal sequences with the same result count once). It is a set: no repetitions. The side to move of
every successor is the other side. A position with `succ(q) = ∅` is a loss for the side to move (this includes a side
with no pieces).

The checker never reads a successor from a file: it regenerates `succ(q)` for every record it checks. An independent
checker must therefore contain a move generator; section 3.7 of `VERIFICATION_GUIDE.md` (rung 4) lists the points of
the rules that generators get wrong and the perft numbers to test one against.

For determinism only (which error is reported first), the project's checker examines successors in increasing key
order. Validity does not depend on any order.

---

## 3. Digests

All digests are SHA-256, written as 64 lowercase hexadecimal digits (uppercase is rejected).

- **Rules digest**: SHA-256 of the bytes of `docs/REGOLE.md` after replacing every CR LF pair by LF. For the proof:
  `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f`. The checker embeds it at build time and rejects
  any certificate that declares another (`E_REGOLE`).
- **Content digest of a text certificate**: SHA-256 of the file's bytes after replacing every CR LF pair by LF (a CR
  not followed by LF is kept, and is then a format error, 4.1).
- **Content digest of a binary certificate**: its last 32 bytes. They must equal the SHA-256 of **all** the bytes
  before them, the 8-byte `FINECERT` included (5.6). Consequence: the name `<digest>.bin` of a binary file is not the
  `sha256sum` of the file; it is `head -c -32 file | sha256sum`.
- **Database identity**: `kingsrow2 <manifest digest>`, the SHA-256 of a short manifest text built from the database
  folder (8.4). For the proof: `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`.

A file is **binary** if its first 8 bytes are `DAMACERT`; otherwise it is text.

---

## 4. Text certificate

### 4.1 Lines

The file is split into lines at LF; a CR immediately before the LF is dropped. In each line, everything from the first
`#` to the end is a comment and is ignored. The rest is split into tokens at spaces and tabs. Outside comments only
space, tab and printable ASCII (0x21–0x7E) are allowed; any other byte (including a lone CR) triggers an
`E_FORMATO` error when the line is reached. Lines with no tokens are ignored.

### 4.2 Grammar

```
CERTIFICATO 1
nome <label>                                  optional (labels: 1-32 chars a-z 0-9 _, first a letter)
istanza dama
tipo NON_PERDE
obiettivo <W|B>
radice <FEN>
regole <64 hex>
generatore <64 hex>                           optional, informative only
database <nessuno | kingsrow2 <64 hex>>
rif <i> sha256:<64 hex> NON_PERDE <W|B> <FEN>         zero or more, i = 1, 2, 3, ... in order
uscita <FEN> <i>                              body lines, in any order
scelta <FEN> <FEN>
tutte <FEN>
foglia <FEN>
fine
```

- The header lines appear exactly in this order, one token after the keyword (two for `database kingsrow2`). The
  first line must be exactly `CERTIFICATO 1` (`CERTIFICATO` followed by another number is `E_VERSIONE`).
- All `rif` lines come before the first body line (a `rif` after a body line is `E_FORMATO`). Their indices are
  exactly `1`, `2`, … in order. Two `rif` lines with the same target are `E_DUPLICATO`.
- `uscita <FEN> <i>` ("exit"): the position is covered by the certificate of reference i (1 ≤ i ≤ number of `rif`
  lines; decimal, no leading zeros).
- `scelta <q> <w>` ("choice"): at q, the goal player plays the move that leads to w (the **witness**).
- `tutte <q>` ("all"): at q, every move of the side to move must be covered.
- `foglia <q>` ("leaf"): q is decided by the rule (no moves) or by the database.
- `fine` ("end") must be the last line with tokens; nothing but comments and blank lines may follow.
- Every `<FEN>` must be canonical and valid (1.3). A position may appear at most once as the first argument of a body
  line: two records with the same position, two exits, or a record and an exit, are `E_DUPLICATO`.
- In a `NON_PERDE` certificate a record has no rank; `scelta q w rango k` or similar is `E_RECORD_MALFORMATO`.

The real principals (`ae19e320….txt`, `b5f14a94….txt`) have the header shown in `docs/GUIDE.md` 4.3, then
2,097 (White) / 3,912 (Black) `rif` lines, as many `uscita` lines, and the `scelta`/`tutte` records of the upper part
of the proof.

---

## 5. Binary certificate (format version 1)

All integers are unsigned big-endian. The file is:

```
header 256 bytes | references R x 64 bytes | exits U x 20 bytes | nodes M x 32 bytes | trailer 40 bytes
```

### 5.1 Blocked sections

Each of the three sections is cut into blocks of Bk = 65,536 records (the last block may be shorter); every block is
followed by the 32-byte SHA-256 of the block's record bytes. A section of n records of length L takes
`n·L + ceil(n / 65536)·32` bytes (0 bytes if n = 0). Block b of a section starts at
`section offset + b·(65536·L + 32)`. A checker must verify a block's hash before interpreting its records, so that a
damaged byte is reported as `E_CHECKSUM`, never as a field error.

### 5.2 Header (256 bytes)

| offset | bytes | field | required value |
|---|---|---|---|
| 0 | 8 | magic | ASCII `DAMACERT` |
| 8 | 2 | format version | 1 |
| 10 | 1 | instance | 1 (Italian draughts) |
| 11 | 1 | type | 1 = `NON_PERDE` (2 = `PERDE`, section 9) |
| 12 | 1 | goal | 0 = White, 1 = Black |
| 13 | 1 | colour canonicalisation | 0 |
| 14 | 1 | database type | 0 = none, 1 = kingsrow2 (2 = fake table, section 9) |
| 15 | 1 | reserved | 0 |
| 16 | 13 | root | a valid key (1.4) |
| 29 | 3 | reserved | 0 |
| 32 | 32 | rules digest | (3) |
| 64 | 32 | producer's generator identifier | anything; informative only |
| 96 | 32 | database digest | all zero if the database type is 0 |
| 128 | 8 | R = number of references | |
| 136 | 8 | U = number of exits | |
| 144 | 8 | M = number of node records | |
| 152 | 4 | Bk | 65,536 |
| 156 | 4 | reserved | 0 |
| 160 | 8 | offset of the references section | 256 |
| 168 | 8 | offset of the exits section | 256 + size of the references section |
| 176 | 8 | offset of the nodes section | exits offset + size of the exits section |
| 184 | 8 | total file length | nodes offset + size of the nodes section + 40, and equal to the actual file size |
| 192 | 32 | reserved | 0 |
| 224 | 32 | SHA-256 of bytes 0–223 | |

The project's checker reads in this order and stops at the first failure: magic (`E_FORMATO`; also for a file of
fewer than 10 bytes), version (`E_VERSIONE`), every other field and every offset and length (`E_FORMATO`; R, U and M
larger than the file size are rejected before any arithmetic, which excludes overflow), the header hash
(`E_CHECKSUM`). The validity of the root key is checked when the body is read (`E_NODO_NON_VALIDO`).

### 5.3 Reference record (64 bytes)

| offset | bytes | field |
|---|---|---|
| 0 | 32 | content digest of the referenced certificate |
| 32 | 1 | declared type (1 or 2) |
| 33 | 1 | declared goal (0 or 1) |
| 34 | 2 | reserved, 0 |
| 36 | 13 | declared root (valid key) |
| 49 | 15 | reserved, 0 |

References are sorted by strictly increasing digest (equal: `E_DUPLICATO`; decreasing: `E_ORDINE`). The index of a
reference is its position, from 0. (All the binary certificates of the real proof have R = 0.)

### 5.4 Exit record (20 bytes)

| offset | bytes | field |
|---|---|---|
| 0 | 13 | key of the exit position (valid) |
| 13 | 3 | reserved, 0 |
| 16 | 4 | index of the reference, < R |

Sorted by strictly increasing key.

### 5.5 Node record (32 bytes)

| offset | bytes | field |
|---|---|---|
| 0 | 13 | key of the position (valid) |
| 13 | 1 | kind: 1 = `scelta`, 2 = `tutte`, 3 = `foglia` |
| 14 | 13 | witness key: valid key if kind = 1; all zero otherwise |
| 27 | 1 | reserved, 0 |
| 28 | 4 | rank: 0 in `NON_PERDE` |

Sorted by strictly increasing key. A node key equal to an exit key of the same file is `E_DUPLICATO`. Inside one
record the project's checker tests, in order: order/duplicate of the key, equality with an exit, kind in 1–3, reserved
byte, witness zero outside `scelta`, rank zero in `NON_PERDE` (all `E_RECORD_MALFORMATO`), then validity of the key
and of the witness (`E_NODO_NON_VALIDO`).

### 5.6 Trailer (40 bytes)

| offset | bytes | field |
|---|---|---|
| 0 | 8 | ASCII `FINECERT` |
| 8 | 32 | SHA-256 of every byte of the file before this field (header, all sections with their block hashes, `FINECERT`) = the content digest |

### 5.7 Canonical form and conversion

Given its content, a binary certificate is unique (fixed orders, zero reserved fields, fixed Bk). `dama_verify
converti <in> <out>` converts text to binary and binary to text and prints the content digest of the output; it reads
with the same strict readers as the checker. The text form of a binary file lists records in key order, so all
White-to-move records come first.

---

## 6. Closure and package

- The checker is given a **request** (type `NON_PERDE`, goal X ∈ {W, B}, root position), a **principal** certificate,
  and a **package**: a folder whose regular files (not subfolders) can be referenced. Only the principal and the files
  it reaches are checked; other files in the folder are ignored.
- A reference `sha256:<d>` is resolved to a file of the package (or the principal) whose **content digest** is d. File
  names are never used. (The project's checker takes the first matching file in sorted path order, principal first;
  for a binary file it uses the claimed digest in the last 32 bytes and verifies it when the file is read, so a
  forged duplicate fails with `E_CHECKSUM` rather than being accepted.)
- The **closure** is the principal plus every certificate reachable by following references. The proof's closures are
  a star: the principal references 2,097 (White) / 3,912 (Black) binary files, which reference nothing.
- A reference is compatible only if the referenced file's header declares exactly the type, goal and root written in
  the reference, and the pair of types is allowed: a `NON_PERDE` certificate for X may reference `NON_PERDE` for X
  (and `PERDE` for the opponent, section 9).
- Every certificate of the closure must declare the same rules digest as the checker and either no database or the
  loaded one.
- References between `NON_PERDE` certificates may form cycles; this is sound because every record of every certificate
  of the closure is checked against the union (7.3). (With digest references a cycle cannot be built in practice: a
  file's digest covers its own references.)

---

## 7. Acceptance conditions (the checklist)

A checker accepts the request (type `NON_PERDE`, goal X, root r) with principal P and package K if and only if all
of the following hold. Y denotes the opponent of X. Error codes are those of the project's checker.

**Request and principal**

- C1. P is well formed (section 4 or 5) and declares type `NON_PERDE` (`E_TIPO_ERRATO`), goal X
  (`E_OBIETTIVO_ERRATO`) and root r (`E_RADICE_ERRATA`; for a text principal the root as written must equal the
  canonical form of r).

**Every certificate C of the closure**

- C2. C is well formed, completely: every line (text) or every header field, block hash, record, order rule and the
  trailer digest (binary); every key and FEN valid and canonical; no duplicate positions among records and exits.
- C3. C's rules digest equals the checker's (`E_REGOLE`); if C declares a database, it equals the loaded one
  (`E_DATABASE`, also when no database is loaded).
- C4. Every reference of C resolves to a file of the package by content digest (`E_RIF_MANCANTE`), that file is
  well formed, and its header declares the type, goal and root written in the reference and an allowed type
  (`E_RIF_INCOMPATIBILE`).
- C5. Every exit (s, i) of C: s is a **record** (not an exit) of the certificate of reference i
  (`E_USCITA_NON_COPERTA`).
- C6. The root declared by C has a record in C (`E_RADICE_ASSENTE`).

**Every record q of every certificate C** ("covered" = q' is a record or an exit of the same C)

- C7. `scelta q w`: the side to move at q is X (else `E_TIPO_NODO`); succ(q) is not empty (else `E_X_SENZA_MOSSE`);
  w ∈ succ(q) (else `E_TESTIMONE_ILLEGALE`); w is covered (else `E_TESTIMONE_FUORI`).
- C8. `tutte q`: the side to move at q is Y (else `E_TIPO_NODO`); every s ∈ succ(q) is covered (else
  `E_RISPOSTA_MANCANTE`). If succ(q) is empty the condition holds: Y is to move with no move and loses.
- C9. `foglia q`: C declares a database (else `E_FOGLIA_SENZA_DATABASE`). If succ(q) is empty: accepted if Y is to
  move, rejected (`E_X_SENZA_MOSSE`) if X is to move; the database is not consulted. Otherwise q must be a valid leaf
  (section 8; else `E_FOGLIA_FUORI_DOMINIO`) and its stored value v, from the point of view of the side to move, must
  support X: if X is to move, v ∈ {win, draw}; if Y is to move, v ∈ {draw, loss} (else `E_FOGLIA_FALSA`). Each such
  leaf makes the result depend on the premise `PREMESSA COERENZA kingsrow2 <manifest> obiettivo X` (8.3).

Records are checked whether or not they are reachable from the root: an unreachable wrong record makes the closure
invalid (the example's variant 8 tests this).

**Output.** If all conditions hold the project's checker prints `VALIDO`, then each premise once (sorted), then
`AVVISO` warnings (an unused reference or exit; none in the real runs), then `INFO` lines, and exits with 0. Otherwise
it prints one line `NON_VALIDO <code> <certificate> <node> [<detail>]` for the first violation in its fixed order and
exits with 1. Exit 2 is a usage error (message on standard error), exit 3 an internal error (`E_INTERNO`); neither is
a verdict.

### 7.1 Why these conditions prove "X does not lose"

Let U be the set of all records of all certificates of the closure. By C5 every exit is itself a record somewhere in
U, so "covered" in C7–C8 implies "in U". Define X's strategy as follows: at a `scelta` record, play the witness; at a database leaf, follow the strategy provided
by the coherence premise (8.3). As long as play stays in U, whenever X is to move the record is `scelta` (C8 forbids
`tutte` on X's positions) or a leaf, and X has a move (C7, C9) that stays in U or in the database's coherent set.
Whenever Y is to move, the record is `tutte` (C7 forbids `scelta` on Y's positions) or a leaf, and either every move of
Y stays in U (C8) or Y has no move and loses. Thus X is never to move without a legal move: X never loses a game that
ends, and an infinite game is a draw by the definition of the game. U may contain cycles; nothing in the argument
requires the game to end. This is the greatest-fixed-point (safety) reading of "does not lose", which is exactly
right for a game in which infinite play is a draw (`docs/CERTIFICATE_SPEC.md` 2.4 and 4.3).

---

## 8. The database leaf

### 8.1 Predicate (order matters only for the error detail)

For a record `foglia q` with succ(q) ≠ ∅, q is a **valid leaf** if and only if, in this order:

1. the side to move has no capture;
2. the other side would have no capture if it were to move (q with the side to move flipped);
3. both sides have at least one piece;
4. the database covers q's material with q's side to move (`coverage(material, side) == Stored` in `egdb_raw`: each
   side has at most 5 pieces, the level of q's piece count is loaded, and that side to move is stored);
5. the stored value is known (win, draw or loss, not unknown).

Steps 1–3 are computed by the checker with its own move generator, because the database stores meaningless values
for positions with a pending capture for either side (`egdb_raw/README.md`, "Trust boundary"). Only after steps 1–4
does the checker read the value (`verify/src/cert_dama.cpp` `leaf`).

### 8.2 Values

The database (Ed Gilbert's Kingsrow Italian WLD database, version 2, files `.cpr1`/`.idx1`, read by `egdb_raw/`)
stores, for each covered position, win, loss or draw **for the side to move**. In the project's code these are V
(vittoria, win), P (patta, draw; not "perde") and S (sconfitta, loss).

### 8.3 The premise

The checker cannot check a stored value. A leaf accepted by C9 makes the verdict conditional on
`PREMESSA COERENZA kingsrow2 <manifest> obiettivo X`: the positions that this database labels "X does not lose" (X to
move: win or draw; Y to move: draw or loss) form, together with the positions excluded by steps 1–3 that must be
expanded, a set in which X can stay forever (`docs/DESIGN.md` 2.5, `docs/COHERENCE_SCAN.md`). It does not require the
labels to be the true values. `VERIFICATION_GUIDE.md`, rung 5, says how far it has been verified.

### 8.4 Identity (manifest)

The identity printed in the premise and declared by every certificate is the SHA-256 of this text, built when the
folder is opened (`egdb_raw/src/database.cpp` `build_manifest`):

```
egdb_raw-manifest 1
kind kingsrow2
files <count>
<file name> <size in bytes> <expected CRC-32 as 8 lowercase hex digits>      one line per file present, in the order of the CRC table compiled into egdb_raw
```

every line ending with LF. The sizes are those of the files on disk; the CRC-32 values are the **expected** ones,
copied from the table of Gilbert's library, not computed from the files. So the identity binds the set of file names
and their sizes, not their contents. The contents are bound by the per-file SHA-256 list `SHA256SUMS.database` of the
kit (rung 0) or, more weakly, by `egdb_tool verifica` (CRC-32 of every file and a full decode). The kit contains the
manifest text of the proof's database as `tools/database.manifest`.

---

## 9. Parts of the format not used by the proof

A full checker for the format, such as the project's, also handles the following features. The real certificates use
none of them, so a checker written only to verify the proof may reject them.

- **`PERDE` certificates** ("loses": a proof that X loses). Every record carries a 32-bit rank (`rango <k>` in text,
  bytes 28–31 in binary); `scelta` nodes are Y's positions, `tutte` nodes X's; the witness of a `scelta` and every
  successor of a `tutte` that are records must have a strictly smaller rank (`E_RANGO_NON_DECRESCENTE`); a `foglia`
  needs a certified loss label, which the Kingsrow database never provides (`E_SCONFITTA_NON_CERTIFICATA`); the
  reference graph restricted to `PERDE` certificates must be acyclic (`E_CICLO_PERDE`). A `PERDE` certificate may
  reference only `PERDE` certificates of the same goal; a `NON_PERDE` for X may reference a `PERDE` for Y.
- **Abstract graphs** (`istanza astratta`, `--grafo <file>`): nodes are identifiers declared in a `GRAFO 1` file
  (`nodo <id> <W|B> -> <successors>`, `db <id> <V|P|S> [cert]`), used for tests and in the guide's miniature.
- **Fake database** (`database finta <digest>`, `--db finta <file>`), a text table for tests.
- **References by name** (`rif <i> nome:<label> …`, resolved by the `nome` line of text files; text only).
- **Modes** `--registro`, `--aperti`, `--fusione` exist in the specification but are not implemented: the checker
  exits with code 2 ("non implementato").

---

## 10. Differences between this document (the code) and `docs/CERTIFICATE_SPEC.md`

| # | `CERTIFICATE_SPEC.md` | code (and this document) |
|---|---|---|
| D1 | 5.1: the database digest is the SHA-256 of a manifest of one line `<file name> <sha256 of the file>` per file, computed by reading all files | the manifest is `<name> <size> <expected CRC-32>` (8.4) and reads no file content (`build_manifest`; also noted in `docs/GUIDE.md` 4.3, audits 2 C1, 3 B1, 4 B2, 5 C1) |
| D2 | 3.2: Kingsrow `copre` means at most 5 pieces per side and stored side to move, without saying who enforces it | the reader's `coverage()` enforces it (`egdb_raw/README.md`, "Trust boundary"; audit 5 C2 found no leaf with more than 5 pieces on a side in either closure) |
| D3 | 5.6: membership queries go through a cache whose blocks are re-verified when loaded | they are re-verified against the hash stored next to them on disk at that moment, not against the hash seen in the integrity pass (audits 2 C2, 4 C2); it matters only if a file is rewritten during a run |
| D4 | 4.6 / 7.3: modes `--registro`, `--aperti`, `--fusione`, exit code 4 | not implemented; the options exit with code 2 |
| D5 | 3.4: "no final result is accepted with undischarged premises" | the published result is stated with the premise discharged only up to 8 pieces (audit 3 C1); the checker prints the premise without a piece count |

No difference was found in the byte layout, the order rules, the record semantics or the error codes used here; the
second checker `sc5`, written from `CERTIFICATE_SPEC.md` without reading `verify/`, read the same files and reached the
same verdict on every record of both closures (audit 5).

---

## 11. Glossary

| Italian | English |
|---|---|
| `CERTIFICATO 1` … `fine` | certificate, format version 1 … end |
| `nome`, `istanza dama`, `istanza astratta` | name; instance: draughts; instance: abstract graph |
| `tipo`, `NON_PERDE`, `PERDE` | type; does not lose; loses |
| `obiettivo` | goal: the player X whose non-loss is proved |
| `radice` | root position |
| `regole` | rules (digest of `docs/REGOLE.md`) |
| `generatore` | the producer's move generator identifier (informative) |
| `database nessuno`, `kingsrow2`, `finta` | no database; Kingsrow WLD v2; fake table |
| `rif` | reference |
| `uscita` | exit: a position covered by a referenced certificate |
| `scelta` | choice: the goal player's move (witness) |
| `tutte` | all: every move of the opponent |
| `foglia` | leaf |
| `rango` | rank (`PERDE` only) |
| `DAMACERT`, `FINECERT` | binary magic (header), binary trailer magic |
| `PREMESSA COERENZA … obiettivo X` | coherence premise of the database for goal X |
| `VALIDO`, `NON_VALIDO`, `AVVISO`, `INFO` | valid, not valid, warning, information |
| `E_…` codes | `E_FORMATO` format, `E_VERSIONE` version, `E_CHECKSUM` hash mismatch, `E_ORDINE` order, `E_DUPLICATO` duplicate, `E_RECORD_MALFORMATO` malformed record, `E_NODO_NON_VALIDO` invalid position, `E_TIPO_ERRATO` wrong type, `E_OBIETTIVO_ERRATO` wrong goal, `E_RADICE_ERRATA` wrong root, `E_RADICE_ASSENTE` root has no record, `E_REGOLE` rules digest, `E_DATABASE` database identity, `E_RIF_MANCANTE` missing reference, `E_RIF_INCOMPATIBILE` incompatible reference, `E_USCITA_NON_COPERTA` exit not covered, `E_TIPO_NODO` wrong record kind for the side to move, `E_X_SENZA_MOSSE` X to move without moves, `E_TESTIMONE_ILLEGALE` illegal witness, `E_TESTIMONE_FUORI` witness not covered, `E_RISPOSTA_MANCANTE` missing reply, `E_FOGLIA_SENZA_DATABASE` leaf without database, `E_FOGLIA_FUORI_DOMINIO` leaf outside the database domain, `E_FOGLIA_FALSA` leaf whose label does not support X, `E_INTERNO` internal error |
