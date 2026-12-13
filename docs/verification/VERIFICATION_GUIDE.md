# Verifying the claim that Italian draughts is a draw

This guide is for someone who has received this kit and wants to check, independently and as far as they choose to
go, the claim that the initial position of Italian draughts is a draw. It assumes you can build C++ with CMake on
Linux and know what a game tree is. It assumes nothing about this project.

It is organised as a ladder. Section 1 states exactly what is claimed. Section 2 explains how the proof is built,
from zero, with small examples you can run in seconds. Section 3 lists what you must trust and then gives six rungs,
each of which lets you trust less: from checking that you have the right files (rung 0) to writing your own checker
(rung 3) and examining the rules and the endgame database (rungs 4 and 5). Section 4 lists the known limits and the
findings of five adversarial audits. Section 5 answers common questions; section 6 is a glossary of the Italian words
that appear in files and program output.

**Provenance of numbers.** Every number in this guide cites its source: a project log (quoted from the project's
documents in the source snapshot), a document section, or a run made while writing this guide ("this guide's runs",
listed in 3.9). Commands marked **not re-run here** are given as the project documents
them but were not executed for this guide.

**The endgame database is not part of this kit.** The proofs stop at positions with at most 10 pieces, whose values are
read from Ed Gilbert's Kingsrow Italian endgame database (win/loss/draw, 2 to 10 pieces). The database and the
Kingsrow engine are the work of Ed Gilbert; this kit redistributes neither. You download the database from its author
(3.3, rung 0); the kit provides a list of the exact files the proofs used and a script to check your copy against it.

---

## 0. Conventions

| name | meaning |
|---|---|
| `$KIT` | the folder of the kit. From a clone of the repository, make it with `sh tools/verification/make_kit.sh <kit folder> <white folder> <black folder>`: it only creates links |
| `$SRC` | the unpacked source snapshot: `tar -xzf $KIT/source/dama-italiana-src.tar.gz` gives a folder with `verify/`, `egdb_raw/`, `docs/`, `tools/`, …; or a clone of the repository |
| `$BUILD` | an empty build folder of your choice |
| `$DB` | the folder where you put the 192 database files (rung 0) |
| `$DB28` | a folder with only the 90 database files of 2 to 8 pieces (used by the small example; 2.10) |

The scripts in `$KIT/tools/` read these as environment variables, print every command they run, and end with a line
`... PASS` or `... FAIL`. They need a Linux machine with POSIX `sh` and GNU coreutils; no cluster scheduler. File and
document paths without `$KIT` or `$SRC` refer to the source snapshot (`docs/…`, `verify/…`). All documents are in
English except `docs/REGOLE.md` and the folder `docs/italian/`, whose exact bytes matter (English: `docs/RULES.md`,
`docs/CERTIFICATE_SPEC.md`); `docs/README.md` is the index, with the earlier Italian names of the documents.

---

## 1. The claim, exactly

### 1.1 The game

- **Rules**: those written in `docs/REGOLE.md` (Italian; reading aid `docs/RULES.md`), a transcription of the
  Italian draughts federation's *Regolamento Tecnico 2025*, chapter 1.1, with citation of the articles and 16 worked
  examples. Its SHA-256 (after replacing CR LF by LF) is
  `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f`; this digest is written into every certificate and
  compiled into the checker (2.8, rung 4).
- In short (rung 4 has the details): 8×8 board, play on the 32 dark squares, numbered 1–32 from Black's side; White has
  men on 21–32, Black on 1–12, **White moves first**. Men move one step diagonally forward; a man reaching the last row
  becomes a king and the move ends; kings move one step in any diagonal direction (no long moves). Capture is
  compulsory and multi-jump captures must be completed; a man cannot capture a king; among the possible captures a
  strict priority order decides which are legal (number of pieces, capturing with a king, number of kings captured,
  order of the kings captured).
- **Position** = placement of the pieces + side to move. No move counter, no history.
- **End**: the side to move with no legal move **loses** (having no pieces is a special case).
- **No move limit; an infinite game is a draw.** (`docs/DESIGN.md` 2.1.) This is a definition. The federation's
  extra draw rules (threefold repetition, the count of 40 king moves each, agreement) are not part of the model; 1.4
  explains why the result still holds under them.

### 1.2 Weak solution

A game is **weakly solved** when its value from the initial position is known and a strategy achieving it is given
(here: certified), without claiming the value of every position (that would be a *strong* solution).

### 1.3 The two statements

| | statement | certificate (the "principal", 2.7) |
|---|---|---|
| G_White | from the initial position, White to move, White has a strategy that never loses, whatever Black plays | `white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt` and the 2,097 files it references |
| G_Black | from the same position, Black has a strategy that never loses, whatever White plays | `black/b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt` and the 3,912 files it references |

If both hold, neither side can force a win, so the value is a **draw**. Each statement is established by one run of
the project's checker over one certificate closure, which answered `VALIDO` ("valid") with exit code 0 (logs quoted in
rung 1).

### 1.4 The premise on the database, and what is and is not claimed

Both checks printed one premise line (`PREMESSA COERENZA`, "coherence premise"):

```
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B
```

`obiettivo` means goal: the side whose non-loss is proved. The proofs stop at positions in the Kingsrow database
(identity `98caf23f…`, 2.5 and rung 0) and use its label "X does not lose". The premise says these labels are
**coherent**: from every position labelled "X does not lose", X can keep the game among such positions (or positions
expanded on the way to them) forever. It does not require the labels to be the true values.

- **Verified for 2 to 8 pieces** by a complete scan of the database: 304 material slices, 644,786,292,322 positions,
  0 violations for either goal (`docs/COHERENCE_SCAN_RESULTS.md`, last section; summary
  `misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`).
- **Declared, not verified, for 9 and 10 pieces.** The owner of the project decided not to verify it there: the scan
  method that worked up to 8 pieces would take months of cluster time at 9–10 pieces (`docs/DESIGN.md` 8 quater,
  `docs/COHERENCE_SCAN_FAST.md` 11.1). The proofs use 148,173,700 (White) and 262,176,358 (Black) distinct database
  positions with 9 or 10 pieces (`docs/LEAVES_9_10.md` 3 and 7.1).

So the result is stated as: **draw, with the coherence of the database verified up to 8 pieces and assumed at 9 and
10**, and under the correctness of the trusted base (3.1).

What is **not** claimed:

- not a strong solution: nothing about positions that are not in the certificates;
- not that the Kingsrow database is correct: only coherence of its "does not lose" labels is used, and at 9–10 pieces
  even that is assumed;
- nothing about other rule sets (Kingsrow's own engine, older federation rules, other draughts variants); a checker
  built from a different rules file rejects the certificates;
- nothing about the opening positions that federation tournaments assign by lot; the claim is about the initial
  position with White to move.

**The federation's draw rules.** They can only end a game as a draw, never as a loss. A strategy that never reaches
"to move with no legal move" therefore still never loses when they are added. So the two statements imply that the
initial position is a draw under the complete federation rules as well (argued in `docs/DESIGN.md` 1 and, in both
directions, in `docs/audit/AUDIT_1_RULES.md` 4; no software checks this argument).

---

## 2. How the proof is built, from zero

### 2.1 Positions and moves in the files

A position is written as a FEN: `W:W21,22,…:B1,2,…` — the first letter is the side to move (`W` White, `B` **Black**,
not "Bianco"), then the white pieces and the black pieces, a `K` before a square for a king. `W:WK29:BK4` is a white
king on 29, a black king on 4, White to move. In binary files a position is a 13-byte key
(`CERTIFICATE_FORMAT.md` 1.4).

A **move is identified by the position it produces.** The files never contain move lists: the checker regenerates
the legal successors of every position itself, with its own move generator.

### 2.2 What a "does not lose" certificate is

Fix a player X (the goal) and call Y the opponent. A certificate of type `NON_PERDE` ("does not lose") for X is a set
S of positions, each with a **record** of one of three kinds:

| kind | Italian | allowed when | condition checked |
|---|---|---|---|
| choice | `scelta q w` | X is to move at q | w is a legal move from q, and w is in S |
| all | `tutte q` | Y is to move at q | **every** legal move of Y from q leads into S (if Y has no move, Y has lost: condition true) |
| leaf | `foglia q` | anyone to move | either the side to move has no move and it is Y (Y lost), or q is a database position whose label says "X does not lose" |

If every record of S satisfies its condition and the starting position is in S, then by always playing the recorded
choice, X is never to move without a legal move: whenever X is to move inside S, X has a move that stays in S; whenever
Y is to move, every reply stays in S. X therefore never loses a game that ends. A game that never ends is
a draw by the definition of the game. That is all "X does not lose" means, and it is exactly what the checker
verifies, record by record, with no search.

### 2.3 A miniature with a cycle (abstract graph)

The checker can also run on small hand-written graphs, which makes the logic visible without draughts. File
`$KIT/example/miniature/graph.txt`:

```
GRAFO 1
nodo a W -> b          # at a, White is to move and has one move, to b
nodo b B -> a c        # at b, Black can go back to a or go to c
nodo c W -> b d
nodo d B ->            # at d, Black has no move: Black loses
fine
```

White does not lose from a (`miniature/white.txt`):

```
scelta a b             # White plays a -> b
tutte b                # both Black replies (a, c) are in the set
scelta c d             # at c White plays to d
tutte d                # Black has no move: the condition holds (Black has lost)
```

Black does not lose from a (`miniature/black.txt`):

```
tutte a                # White's only move, to b, is in the set
scelta b a             # Black goes back to a
```

The second certificate is a **cycle**: a → b → a → … forever. It is valid, because Black is never to move without a
move, and an endless game is a draw. Both certificates hold, so a is a draw (Black must avoid c). The broken variant
`miniature/black_wrong.txt` sends Black to c instead and records `tutte c`: White's reply d is not in the set, so the
checker answers `NON_VALIDO E_RISPOSTA_MANCANTE black_wrong c successore d` ("missing reply: successor d of c").

Why cycles are sound: the argument in 2.2 never assumes that the game ends. Non-loss is a safety property ("X can stay
in S forever"), captured by the largest set closed under the conditions, rather than a reachability property. In a game
where infinite play is a draw, safety is exactly non-loss. (A proof that X *loses* requires the opposite: a well-founded
rank that decreases along every line. The format supports this too, as type `PERDE`, though the draw proof does not use
it; see `CERTIFICATE_FORMAT.md` section 9.) The real certificates contain cycles: positions repeat freely in endgames with kings.

### 2.4 A real miniature with the database

Position `W:W7,9,10,28:B5,12,20,24` (White men 7, 9, 10, 28; Black men 5, 12, 20, 24; White to move). White must
capture the man on 5, either 10x1 or 9x2; in both cases the capturing man reaches the last row, becomes a king and the
move ends. Black must then capture 28 with 24x31 and promotes on 31. The two certificates of
`$KIT/example/db28/` (converted to text and merged into one file per side for reading):

White does not lose (3 records in all):

```
scelta W:W7,9,10,28:B5,12,20,24 B:WK1,7,9,28:B12,20,24    # White captures to 1 and promotes
tutte  B:WK1,7,9,28:B12,20,24                              # Black's only legal move: 24x31, promoting
foglia W:WK1,7,9:B12,20,K31                                # 6 pieces, no capture pending: database says draw
```

Black does not lose (5 records):

```
tutte  W:W7,9,10,28:B5,12,20,24                            # both White captures
scelta B:WK1,7,9,28:B12,20,24 W:WK1,7,9:B12,20,K31
scelta B:WK2,7,10,28:B12,20,24 W:WK2,7,10:B12,20,K31
foglia W:WK1,7,9:B12,20,K31                                # draw for White to move: supports Black
foglia W:WK2,7,10:B12,20,K31
```

The leaf `W:WK1,7,9:B12,20,K31` is accepted for White because, with White to move, the stored value is a draw ("win
or draw" supports White); for Black because, with White (Black's opponent) to move, it is a draw ("draw or loss"
supports Black). A leaf is accepted only if neither side has a capture pending and both sides have pieces: the
database stores meaningless values elsewhere (2.5). Both checks print the premise line, here for the 2–8 piece
database (`7a46c08f…`, see 2.10).

### 2.5 Database leaves

Expanding every line to the end of the game is impossible; the proofs stop at positions with at most 10 pieces and
read their value from the Kingsrow database. A `foglia` record with moves is accepted only if (in this order): the side
to move has no capture; the other side would have no capture if it were to move; both sides have pieces; the database
covers that material and side to move (at most 5 pieces per side); the stored value is known; and the value supports
X. The first two conditions are computed by the checker with its own move generator, because the database stores
arbitrary values for positions with a pending capture for either side (`egdb_raw/README.md`, "Trust boundary"). The
database reader `egdb_raw/` contains no move generation; it answers only "is this material and side stored" and
"what is the stored value".

Each accepted leaf adds the coherence premise of 1.4. Why coherence is enough: if the set of positions labelled "X
does not lose" is itself closed in the sense of 2.2 (through the positions with pending captures, which are expanded),
then X can continue forever from any leaf, and the union of the certificate and that set is a closed set. Whether the
labels are the true values does not matter.

### 2.6 Composition: how thousands of files make one proof

The real proofs were computed by thousands of separate solver jobs. They are glued together as follows.

- A certificate may contain **references** (`rif i sha256:<digest> NON_PERDE X <root>`) to other certificates, and
  **exits** (`uscita <position> i`): the position is covered by referenced certificate i. An exit counts as "in the
  set" for the choice and all conditions of 2.2.
- The checker accepts an exit only if the position is a **record** (not an exit) of the referenced certificate, and
  only after checking every record of every certificate reached. So the union U of all records of the closure is a
  closed set, and the argument of 2.2 applies to U as a whole (`CERTIFICATE_FORMAT.md` 7.1). References between
  "does not lose" certificates could even form cycles without harm: no certificate vouches for another; the union is
  checked.
- References are by **content digest**: SHA-256 of the text (after CR LF → LF), or for a binary file the SHA-256 of
  all its bytes but the last 32, which is stored in those last 32 bytes. The checker finds a referenced file by
  computing the digests of the files in the package folder and verifies every byte of it; file names play no role.
  For convenience every file of the kit is named `<content digest>.txt` or `.bin`, which rung 0 checks without any
  build.
- Consequence: the digest of the principal fixes the whole closure, byte for byte. If the principal has the published
  digest and the checker says `VALIDO`, the closure checked is the published one.

The real closures are a star: a text principal (the upper part of the proof, the "skeleton", 540 choice and 530 all
records for White, 1,228 and 1,199 for Black; audit 4, section 3) with one exit per job, and 2,097 / 3,912 binary job
certificates, each rooted at one of those exits and making no further references (audit 5, 3.4 and 3.5).

### 2.7 What the checker checks, record by record

For the request "type `NON_PERDE`, goal X, root r" with a principal and a package folder, the checker:

1. reads the principal's header and compares type, goal and root with the request (`E_TIPO_ERRATO`,
   `E_OBIETTIVO_ERRATO`, `E_RADICE_ERRATA`), and the rules digest and database identity with its own
   (`E_REGOLE`, `E_DATABASE`);
2. visits the closure breadth-first: for each certificate, reads it completely (every hash, every field, every
   position canonical and valid, record order in binary files, no duplicates), checks rules and database again, and
   resolves each reference by content digest (`E_RIF_MANCANTE`), checking that the referenced header declares the
   type, goal and root written in the reference (`E_RIF_INCOMPATIBILE`);
3. for each certificate: every exit is a record of its target (`E_USCITA_NON_COPERTA`); the root has a record
   (`E_RADICE_ASSENTE`); every record satisfies its condition from 2.2, with successors regenerated by the checker's own generator
   (`E_TIPO_NODO`, `E_X_SENZA_MOSSE`, `E_TESTIMONE_ILLEGALE`, `E_TESTIMONE_FUORI`, `E_RISPOSTA_MANCANTE`,
   `E_FOGLIA_SENZA_DATABASE`, `E_FOGLIA_FUORI_DOMINIO`, `E_FOGLIA_FALSA`).

Records are checked whether or not they are reachable from the root. The first violation stops the run with one
line `NON_VALIDO <code> <certificate> <position> [<detail>]`. The complete list of conditions, which is what an
independent checker must implement, is `CERTIFICATE_FORMAT.md` section 7.

### 2.8 How the rules are bound to the certificates

Every certificate declares the rules digest `8bfb2ad7…`. The checker's build computes the digest of
`docs/REGOLE.md` and compiles it in; a certificate with another digest is rejected (`E_REGOLE`). This binds the
certificates to the *text* of the rules; what the text means in moves is fixed by the checker's move generator
(`verify/src/movegen.cpp`), which is why rung 4 asks you to test move generators against the text.

### 2.9 The real closures in numbers

| | White | Black | source |
|---|---|---|---|
| files | 2,098 (1 text + 2,097 binary) | 3,913 (1 + 3,912) | ledger lines `COMPOSIZIONE` (`docs/GUIDE.md` 2), audit 5, this guide's rung 0 runs |
| bytes | 134,805,448,012 | 269,136,660,700 | same |
| records | 4,212,569,887 | 8,410,324,036 | audit 5 (sc5), `docs/LEAVES_9_10.md` |
| `scelta` / `tutte` / `foglia` | 1,959,495,172 / 1,538,023,146 / 715,051,569 | 3,883,194,746 / 3,084,081,461 / 1,443,047,829 | same |
| database leaves with 9–10 pieces: records / distinct positions | 275,422,763 / 148,173,700 | 550,974,553 / 262,176,358 | `docs/LEAVES_9_10.md` 3 and 7.1 |
| leaves accepted by the "no move" rule | 0 | 0 | same |

### 2.10 The example folder

`$KIT/example/` holds small real closures made with the project's own tools (the solver proposed the certificates,
`dama_verify` converted and named them; `make_example.sh` shows exactly how). It contains no database file.

| folder | what | needs |
|---|---|---|
| `miniature/` | the abstract graph of 2.3, two valid certificates, one wrong | nothing |
| `nodb/white/`, `nodb/black/` | king against king from `W:WK29:BK4`, both sides do not lose (a draw), each a text principal with 2 exits to 2 binary certificates; 74 and 169 records; cycles; no database | nothing |
| `db28/white/`, `db28/black/` | the position of 2.4, a draw, principal + 1 or 2 binary certificates, leaves in the database | `$DB28` |
| `broken/` | 8 deliberately wrong variants (rung 3) | `$DB28` for variants 7 and 8 |
| `EXPECTED.txt` | for every case: the request and the expected first output line | |

`$DB28` is a folder containing exactly the 90 files of 2 to 8 pieces: `db2` … `db7` and the 39 `db8-*` slices, each
as `.cpr1` and `.idx1` (the first 90 entries of `$KIT/tools/database.manifest`). They are exactly the files of the
author's "2 through 8 pieces" package (rung 0), so you can either extract that package alone, or make the folder from
your full download with links: `mkdir $DB28 && ln -s $DB/db[2-8]* $DB28/` (the pattern matches `db2.*` … `db8-*` and
not `db9-*`, `db10-*`). Its identity is `7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d` (the
manifest of those 90 files, `egdb_raw/README.md`), which is what the `db28` certificates declare. The example's
leaves read only `db6.cpr1`/`db6.idx1` (6-piece positions), but the reader requires the complete levels 2–7 to be
present and refuses partial levels, so the folder must be complete.

---

## 3. What you must trust, and how to trust less

### 3.1 The trusted base

The result rests on (from `docs/DESIGN.md` 2.4, as it applies to this result):

1. `docs/REGOLE.md`: the definition of the game and its fidelity to the federation's rules (rung 4);
2. the checker's move generator in `verify/` (`board.cpp`, `fen.cpp`, `movegen.cpp`): every successor of every record,
   and the capture tests of the leaf predicate;
3. the database reader `egdb_raw/`: from position to stored value, material and side-to-move coverage, its reading of
   Kingsrow's file format;
4. the certificate checker in `verify/` (`cert_*.cpp`, `sha256.cpp`, `main.cpp`): formats, closure, conditions,
   digests;
5. the coherence scan code in `verify/` (`scan_*.cpp`) and the executable that ran it, for the 2–8 piece premise;
6. the coherence of the database labels at 9 and 10 pieces (the declared premise);
7. compilers, libraries, operating system and hardware that built and ran these programs.

**Not** trusted: the solver, the campaign manager, the opening book, the skeleton construction, `core/` (the solver's
move generator) and every producer of certificates. An error there can make the search fail; it cannot make a
certificate pass, because the checker regenerates every move and checks every record.

The code on the path of the two `VALIDO` verdicts is about 3,700 lines of `verify/` and 2,200 lines of `egdb_raw/`
plus 1,550 lines of generated tables (audit 4, C3).

### 3.2 The ladder

| rung | what you do | removes trust in | needs | run time (measured) |
|---|---|---|---|---|
| 0 | check file counts, sizes, names = digests, database SHA-256 | the transfer and storage of 520 GB | no build; disk | minutes with fast local disks (3.3) |
| 1 | build the project's checker, run it on the example, then on both closures | the project's logs | 1 core, ≈ 40 GB RAM | seconds; White ≈ 4 h, Black ≈ 9 h (logs) |
| 2 | run the second checker of audit 5 | the project's checker code (except the database reader) | many cores, RAM | White ≈ 3 min, Black ≈ 7 min on 28 cores |
| 3 | write your own checker | both checkers | your time | depends on you |
| 4 | check the rules and move generators | the rules transcription and the generators | small | minutes |
| 5 | examine the database premise | the database labels at 2–8 pieces; and what it would take at 9–10 | large | 2–8 scan: about 11.6 hours on 28 threads (summary) |

You can stop at any rung; each says what it proves and what it leaves.

### 3.3 Rung 0: download and integrity

**Purpose.** Make sure the files you are about to check are the published ones. Nothing in this rung needs a build.

**What to download.**

1. This kit, with `white/` (2,098 files, 134,805,448,012 bytes) and `black/` (3,913 files, 269,136,660,700 bytes),
   `source/dama-italiana-src.tar.gz`, `SHA256SUMS.database` and `tools/`. If you work from a clone of the repository instead, the
   clone takes the place of the source archive, and `tools/verification/make_kit.sh` builds the kit folder (section 0).
2. The **endgame database from its author**, Ed Gilbert. What the repository records about its origin:
   - The author's Kingsrow Italian page, `http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm` (cited as
     source F7 in `docs/REGOLE.md` 1), links the downloads.
   - The 2–8 piece part was downloaded from the public Mega folder "Kingsrow Italian 2 through 8 pieces WLD db v2",
     `https://mega.nz/#F!XVAm0IbL!MShp2awKhs4bcjtfhw0hzw`, which contained `Kingsrow_Ital_8pc_WLD_Setup.exe` (308,631
     bytes), `Kingsrow_Ital_8pc_WLD_Setup-1.bin` (2,099,691,264 bytes) and `Kingsrow_Ital_8pc_WLD_Setup-2.bin`
     (1,734,008,670 bytes) (`docs/EGDB_FORMAT.md` 0.1). File dates of the extracted files: 26–30 March 2016
     (same document, 0.2).
   - The 9 and 10 piece parts came from the author's public Mega folders "Kingsrow Italian 9 pieces WLD db v2" (7 files,
     10.08 GiB) and "Kingsrow Italian 10 pieces WLD db part1/part2 v2" (25 + 19 files, 45.50 + 33.72 GiB)
     (`misure/2026-11-13_db_2_10_verifica/README.md`). **Their URLs are not recorded in the repository.**
     When this guide was written (23 November 2026) the author's page, revised 19 November 2026, linked "Kingsrow
     Italian 2 through 8 pieces wld db", "Kingsrow Italian 9-piece wld db" and "Kingsrow Italian 10-piece wld db part
     1 of 2" and "part 2 of 2"; the 2–8 link was the Mega folder above. Use the author's page as the entry point.
   - You need the **WLD** (win/loss/draw) databases only, not the DTW or MTC ones on the same page.

**From the download to `$DB`.** Each part is a Windows installer (Inno Setup: an `.exe` plus `.bin` parts). The
project never ran the installers: it extracted them with `innoextract` 1.9, which wrote the database files into a
subfolder `app/` (`docs/EGDB_FORMAT.md` 0.1; `third_party/kingsrow_italian/db_2_8/innoextract.log` lists
`app/db2.cpr1`, …), and put the files of all parts together in one flat folder, `db_2_10`, of 192 files
(`misure/2026-11-13_db_2_10_verifica/README.md`). No file was renamed or modified. As commands (innoextract finds the
`.bin` parts next to the `.exe`):

```sh
mkdir -p "$DB"
for exe in <download folder>/*.exe; do            # the setup .exe of each WLD part
  innoextract -d x "$exe" && mv x/app/* "$DB"/ && rm -rf x
done
ls "$DB" | wc -l                                  # 192
```

What this guide's runs established: the 90 files of 2–8 pieces extracted this way from the 2–8 package (the project's
copy on its development PC) have exactly the SHA-256 digests listed for them in `SHA256SUMS.database`. For the 9–10
piece packages the repository does not record the list of extracted paths; if `app/` is not where the files land,
look for the `db9-*` and `db10-*` files in the extracted tree. Running the Windows installers instead was not
tried; the files they install should be the same, and the check below will tell.

**Run the check.**

```sh
KIT=$KIT DB=$DB sh $KIT/tools/check_integrity.sh -j 8 all
```

It checks, with `sha256sum` and friends only:

- for each closure: the file count and total bytes; every name is `<64 hex digits>.txt|.bin`; the only text file is
  the published principal and its SHA-256 (after CR LF → LF) is its name; the principal's `rif` lines name exactly the
  `.bin` files; for every `.bin` file the last 32 bytes equal its name and equal the SHA-256 of all bytes before them;
- for the database: every file of `SHA256SUMS.database` is present, has the size in `tools/database.manifest` and the
  listed SHA-256; no other `db*.cpr1`/`db*.idx1` file is in the folder (other files, such as a readme, are only
  reported with a `NOTE` line: the reader ignores them); the manifest text hashes to `98caf23f…`, the identity that the
  certificates declare and the checker prints (how the identity is built: `CERTIFICATE_FORMAT.md` 8.4);
- for the example: names = digests.

Expected output ends with `INTEGRITY: PASS` and exit code 0; every check prints `PASS` or `FAIL` with a reason. For
example (this guide's run on the White closure):

```
== white: …/white
PASS  white: only regular files
PASS  white: 2098 files
PASS  white: 134805448012 bytes
PASS  white: every name is <64 hex digits>.txt or .bin
PASS  white: the only text file is the principal ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
PASS  white: SHA-256 of the principal (CR LF -> LF) equals its name
PASS  white: the principal's 2097 references name exactly the .bin files
PASS  white: 2097 binary certificates, each named by its content digest (final field = SHA-256 of the bytes before it)
== database: …
PASS  database: SHA256SUMS.database lists 192 files
PASS  database: the manifest text hashes to the declared identity 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985
PASS  database: all 192 files present
PASS  database: every size equals the manifest
PASS  database: SHA256SUMS.database and the manifest name the same files
PASS  database: no database file outside the list
PASS  database: all 192 SHA-256 digests equal SHA256SUMS.database
```

Resources: a few MB of memory; it reads every byte once (about 531 GB for `all`), so runtime depends on disk speed.
Measured in this guide's runs (3.9) in jobs of 28 threads on cluster nodes with 56 cores and local disks, `-j 28`: White closure, database
and example together in 1 min 12 s; Black closure, database and example in 2 min 3 s. (The project's own database folder contains a marker file `.completo`; the script reports it with a `NOTE`.)

**Why this is enough to identify the files.** The checker itself resolves references by content and re-hashes every
byte it reads, so rung 0 is not needed for the soundness of rung 1; it tells you early, and without trusting any
program of the project, that you have the right bytes. The principal's digest is the whole closure's fingerprint
(2.6).

**If the database check fails.** The proofs are tied to the exact 192 files of `SHA256SUMS.database` (their
manifest is the identity in every certificate). If a file is missing, download that part again. If a file has a
different size or digest, the author may have updated his files since 2016. Do not proceed with different files: the
checker would still run if names and sizes matched (the identity covers only names and sizes), but its answer would
apply to other labels. Set the mismatching files aside and ask the author or the owner of this kit for the files with
the listed digests. If `$DB` contains an unlisted file (for example, an installer's readme), move it out.

**Source.** Unpack the snapshot and check that the verifier's sources are the ones used:

```sh
mkdir -p "$SRC" && tar -xzf $KIT/source/dama-italiana-src.tar.gz -C "$SRC" [--strip-components=1]
sed 's/\r$//' "$SRC/docs/REGOLE.md" | sha256sum      # 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f
```

The verifier is built only from `verify/`, `egdb_raw/` and `docs/REGOLE.md`. In the repository their git object ids
are `b48d83d2797493b4bff50c01999884dfb4ee4084`, `def6d7e25fb252b0ce84cc90558f6f395c9da9a1` and
`ba06e20c200eb13dcd54722623e57485e879c6c6`, identical at every commit from `0d8bb7b` (14 November 2026) to the end of
the campaign (`docs/GUIDE.md` 4.1 and 5.2); if your snapshot comes with git history, `git rev-parse
HEAD:verify HEAD:egdb_raw HEAD:docs/REGOLE.md` prints them. (For the archive without history this guide gives no
recipe: it did not exist yet when the guide was written.)

### 3.4 Rung 1: the project's checker

**Purpose.** Re-run the very checks that produced the two `VALIDO` lines, on your machine, from source. This removes
trust in the project's logs, not in the project's code.

**Build** (CMake ≥ 3.21, a C++20 compiler such as g++ 13 or later, Ninja or make; no external libraries):

```sh
SRC=$SRC BUILD=$BUILD sh $KIT/tools/build.sh
```

It runs exactly the commands of the project's final checks for the checker (`cmake -S $SRC/verify -B
$BUILD/verify -G Ninja -DCMAKE_BUILD_TYPE=Release; cmake --build $BUILD/verify --target dama_verify`), the same for
the database tool (`egdb_raw`, target `egdb_tool`) and the g++ line for the second checker of rung 2, then prints the
rules digest compiled in (must be `8bfb2ad7…`), runs the internal tests (`selftest`: `cert selftest: OK`,
`selftest: OK`), and a perft (36473 at depth 6). Measured in this guide's runs: 2 min 1 s with 4 threads in WSL 2
(Ubuntu, g++ 15.2, CMake 4.2.3, Ninja 1.13.2), a 9 MB build folder (also run on the cluster with g++ 13.3.0, Ubuntu 24.04).

Your executable's SHA-256 will differ from the project's (`289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326`)
unless compiler, libraries and options are identical. On the project's cluster toolchain (g++ 13.3.0-6ubuntu2~24.04.1,
CMake 3.28.3, Ninja) `build.sh` reproduced `289fd71a…` bit for bit in this guide's runs (as audit 2 had done by
hand); with g++ 15.2 the same sources give `47ac2442c27d977768ce569e8d3dc948c7f4c06b7810804c448e46dbfa82f26b`. With
another toolchain what you reproduce is the behaviour: the verdict and the `PREMESSA` and `INFO generatore-produttore`
lines.

**Example first (seconds):**

```sh
KIT=$KIT BUILD=$BUILD DB28=$DB28 sh $KIT/tools/run_verifier.sh example
```

It runs the 17 cases of `$KIT/example/EXPECTED.txt` (the 4 that need `$DB28` are skipped if it is not set) and
compares the first output line with the expected one. Measured in this guide's runs: 17 as expected, `RUN: PASS`, in
WSL and on the cluster. Typical lines:

```
PASS  nodb_white: VALIDO (exit 0)
PASS  db28_white: VALIDO (exit 0)
PASS  broken_1_missing_reply: NON_VALIDO E_RISPOSTA_MANCANTE 5a177684…d77a B:WK26:BK4 successore W:WK26:BK8 (exit 1)
```

A single case by hand, to see the full output:

```sh
V=$BUILD/verify/dama_verify; E=$KIT/example
$V cert --richiesta NON_PERDE W W:W7,9,10,28:B5,12,20,24 --db kingsrow2 $DB28 \
   --pacchetto $E/db28/white $E/db28/white/a78b553d21949e0ae59c13983df3f795ed5793f1bbdd4e3a77cfd3439f9f6678.txt
```
```
VALIDO
PREMESSA COERENZA kingsrow2 7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d obiettivo W
INFO verificatore 47ac2442c27d977768ce569e8d3dc948c7f4c06b7810804c448e46dbfa82f26b
INFO generatore-produttore 5cfb6821f221416b6386593659a177a2b68a7f3926b4a7b34c837433d955248b
```

`$V converti <file.bin> <file.txt>` turns any binary certificate into its text form if you want to read it.

**The two final checks:**

```sh
KIT=$KIT BUILD=$BUILD DB=$DB sh $KIT/tools/run_verifier.sh white
KIT=$KIT BUILD=$BUILD DB=$DB sh $KIT/tools/run_verifier.sh black
```

Each runs, and prints, exactly the project's command line with its paths replaced:

```sh
ROOT='W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'
$BUILD/verify/dama_verify cert --richiesta NON_PERDE W "$ROOT" --db kingsrow2 $DB \
    --pacchetto $KIT/white $KIT/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
```

(and `NON_PERDE B`, `$KIT/black`, `b5f14a94….txt` for Black). The two are independent and can run on two machines.

| part | meaning |
|---|---|
| `cert` | check a certificate |
| `--richiesta NON_PERDE W <root>` | the request ("richiesta"): type does-not-lose, goal White, from this position. The checker compares it with the principal's header, so `VALIDO` is a statement about this request only |
| `--db kingsrow2 $DB` | open the database folder with the trusted reader (levels up to 10, index files read on first use); its identity must equal every certificate's `database` line |
| `--pacchetto $KIT/white` | the package ("pacchetto"): the folder whose files may be referenced |
| last argument | the principal |
| `--memoria <MiB>` (not used) | size of the cache of certificate blocks, default 256 MiB; changes memory, not the result |

**Resources (logs; single-threaded checker; the project's runs used cluster nodes with 56 cores and 503 GiB of RAM, data on
the node's local disk):**

| check | wall time | peak resident memory |
|---|---|---|
| White | 16,045 s inside the composition job; a repeat of the check alone took 4 h 04 min (`docs/CAMPAIGN.md` 32.3 and 34.5, as summarised in `docs/GUIDE.md` 3) | 32.2 GB (same) |
| Black | 31,740.7 s (8 h 49 min) for the check; 8 h 58 min 33 s for the whole composition job (`docs/CAMPAIGN.md` 43) | 37,359,624 kB for the whole job (`/usr/bin/time -v`, i.e. KiB: about 35.6 GiB) |

The minimum memory required was not measured; the jobs had up to 200 GB available. Disk: the closure plus the
database (253 GB for White, 387 GB for Black); the checks can run one at a time. **Not re-run here:** these two full
runs were not repeated for this guide (they were run once for Black and twice for White by the project, and audit 5
re-checked every record of both with another program, rung 2).

**Expected output** (the project's logs, `verifica_finale.log`, quoted in `docs/GUIDE.md` 4.6; the `codice` line
there is the exit code added by the project's driver):

```
VALIDO
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W
INFO verificatore 289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326
INFO generatore-produttore 119a72b0e579d8ae93ebce040879e5e946dff85ff3ee7f0b92f14c945f55232a
INFO generatore-produttore 1fe58014c3a000232a8d36b4139da66900af177828ccb7f8994c0aa1a31f0cce
INFO generatore-produttore 66a69172a7922f2dcac5d5f549e754945784a46ca5028c47f0bda2844c24cefa
INFO generatore-produttore 83aa763bbf7e80036f839816518e7299dc9a01e190b3e7579f1c985160cecdb5
INFO generatore-produttore 90c450712fc751b70e28ca4414d3e97b3ff416a1b6a19950f9ad46625acad944
INFO generatore-produttore b3d33459fade1297b5b60ddb0d59bcfb33c5be8b1e3d5ae6df547339c0466f04
INFO generatore-produttore bbe861fb5240e683f719b57aa104e22d8797a00cc1e8c810f356fd6758b6eb5b
```

and for Black the same with `obiettivo B` and the producer lines `27c698bc…`, `2a40874b…`, `40584232…`, `8dd13d3c…`,
`91dba20b…`, `cc65f86a…`, `d51f39ce…` (full values in `docs/GUIDE.md` 4.6). Your `INFO verificatore` line is the
SHA-256 of your executable.

**Reading the output.**

| output | meaning |
|---|---|
| first line `VALIDO`, exit code 0 | the closure is valid for the request, under the printed premises |
| `PREMESSA COERENZA kingsrow2 <id> obiettivo X` | at least one database leaf was used; the result is conditional on the coherence of that database for goal X (1.4). Printed once however many leaves |
| `INFO verificatore <hex>` | SHA-256 of the running executable; identifies the build, checked against nothing |
| `INFO generatore-produttore <hex>` | identifiers of the programs that produced the certificates, copied from their headers; informative, the checker never uses the producer's moves |
| `AVVISO …` | warning (an unused reference or exit); none in the final checks |
| `NON_VALIDO <code> <certificate> <position> [<detail>]`, exit 1 | not valid; the first violation; codes in section 6 and `CERTIFICATE_FORMAT.md` 7 |
| `errore: …` on standard error, exit 2 | usage error or unreadable file or database (for example a wrong `$DB`) |
| `NON_VALIDO E_INTERNO …`, exit 3 | internal error (memory, read error) |

A verdict exists only with exit 0 and `VALIDO`, or exit 1 and `NON_VALIDO` (other than `E_INTERNO`). A killed process,
exit 2 or 3, or empty output is an interrupted run, not a verdict.

**What rung 1 proves, and what it leaves.** If you get `VALIDO` with the two premise lines, the published closures
satisfy every condition of `CERTIFICATE_FORMAT.md` 7 according to *this* code, compiled by *your* compiler, on *your*
hardware. You still trust the code of `verify/` and `egdb_raw/` (rungs 2–4) and the database premise (rung 5).

### 3.5 Rung 2: the independent second checker (audit 5)

**Purpose.** Check the same closures with a program written by someone else from the documents only. Audit 5 wrote
`tools/audit/5/sc5.cpp`, one C++ file, from `docs/CERTIFICATE_SPEC.md`, `docs/REGOLE.md` and `docs/MOVE_GENERATOR_CLI.md`,
without reading `verify/`, `core/` or `ref/` (except one file, `verify/src/cert_kingsrow2.cpp`, to learn which reader
calls the checker makes). It has its own SHA-256, move generator (neighbour table from coordinates, depth-first
capture search, priority key compared lexicographically), canonical FEN reader and writer, text and binary readers,
local conditions, leaf predicate (steps 1–3 of `CERTIFICATE_FORMAT.md` 8.1), and closure traversal with cycle detection.

| | shared with `dama_verify` | not shared |
|---|---|---|
| code | the database reader `egdb_raw/` (the same three calls: `Database::open(dir, 10, OnFirstUse)`, `coverage(...) == Stored`, `lookup`) | SHA-256, move generator, FEN, file parsers, conditions, closure, leaf capture tests |
| inputs | the rules file, the database files, the certificate files | — |
| specification | `docs/CERTIFICATE_SPEC.md`, `docs/REGOLE.md` | — |

So a fault in `verify/` would have to be repeated by an independent implementation to go unnoticed; a fault in
`egdb_raw/` or in the documents would not be caught (audit 5, 1 and 4). It also differs in behaviour: it is
multi-threaded, reports every error rather than the first, and computes the rules digest from the file you give it.

**Commands** (`build.sh` of rung 1 has already built `$BUILD/sc5/sc5`):

```sh
KIT=$KIT SRC=$SRC BUILD=$BUILD DB=$DB THREADS=28 sh $KIT/tools/run_second_checker.sh white
KIT=$KIT SRC=$SRC BUILD=$BUILD DB=$DB THREADS=28 sh $KIT/tools/run_second_checker.sh black
KIT=$KIT SRC=$SRC BUILD=$BUILD DB28=$DB28 sh $KIT/tools/run_second_checker.sh example
```

which run, for White,

```sh
$BUILD/sc5/sc5 check --rules $SRC/docs/REGOLE.md --pkg $KIT/white \
   --principal $KIT/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt \
   --request NON_PERDE W 'W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12' \
   --db $DB --maxp 10 --dbhash 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 --threads 28
```

(The build line differs from audit 5's only by the absence of `-march=native`.) The principal must be inside the
package folder, as it is in the kit.

**Expected output** (audit 5's run, job log `tools/audit/5/results/37775/full_check_W.txt`; lines `LEAVES` and
`PROGRESS` omitted here):

```
RULES 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f
DB <your $DB> manifest 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 max_pieces 10
PACKAGE files 2098  headers read in 0.1 s
PRINCIPAL ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt type 1 goal 0 root W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12
CLOSURE 2098 certificates (package 2098); not in closure: 0
CYCLES nontrivial strongly connected components 0, with PERDE 0
CLOSURE_SIZE files 2098 bytes 134805448012 records 4212569887 (binary 2097, text 1; NON_PERDE 2098, PERDE 0)
TOTAL records 4212569887 scelta 1959495172 tutte 1538023146 foglia 715051569 successors_checked 4610293377 exits 2097 exits_at_target_root 2097 leaf_rule 0 leaf_over5 0
VERDICT NO_DISAGREEMENT  (186.1 s)
```

For Black: `PACKAGE files 3913`, `goal 1`, `CLOSURE_SIZE files 3913 bytes 269136660700 records 8410324036`,
`TOTAL records 8410324036 scelta 3883194746 tutte 3084081461 foglia 1443047829 successors_checked 9120095270 exits 3912
…`, `VERDICT NO_DISAGREEMENT (406.1 s)` (`results/37777/full_check_B.txt`). `NO_DISAGREEMENT` means zero errors and
zero undecided records; any error is printed as an `ERR` line and the verdict is `DISAGREEMENT`. The script also
requires the `CLOSURE_SIZE` line above and no `WARNING` line (printed if the database identity differs from
`--dbhash`).

**Resources.** Audit 5 on 28 cores of the cluster: White 3 min 11 s, Black 6 min 53 s wall time. This guide's runs
(3.9) repeated both with the script above, on 28 cores: White 2 min 49 s, peak resident memory 159,154,088 kB
(`/usr/bin/time -v`; most of it is pages of the memory-mapped certificate and database files, which the kernel can
reclaim); Black 25 min 21 s (`VERDICT NO_DISAGREEMENT`, 1,514.1 s inside sc5) on a node shared with another 28-core job, peak resident memory 289,920,836 kB, also mostly mapped file pages. Plan for a machine with plenty of RAM, or fewer threads.

**What rung 2 proves, and what it leaves.** When two independently written checkers accept every record of both
closures, a logic error in either one is very unlikely to affect the result. They share the database reader and the
documents (and, in this kit, your machine and compiler).

### 3.6 Rung 3: write your own checker

**Purpose.** Trust neither program. `CERTIFICATE_FORMAT.md` is written for this: byte layouts, encodings, digest
rules, and in section 7 the complete list of conditions C1–C9 a checker must enforce, with the argument of why they
prove non-loss. You need: SHA-256, a move generator for the rules of `docs/REGOLE.md` (rung 4), readers for the text
and binary forms, the closure traversal, and the database leaf predicate. For the database values you can link
`egdb_raw/` (as audit 5 did) or write a reader from `docs/EGDB_FORMAT.md`, which was written to let another person
do exactly that.

**Test vectors.** `$KIT/example/EXPECTED.txt` lists 17 cases. A correct checker accepts exactly the 6 `VALIDO` cases
and rejects the others. It need not use the same error codes or report the same first error, but each rejected case
violates one specific condition:

| case | what was changed | condition violated (`CERTIFICATE_FORMAT.md` 7) |
|---|---|---|
| `mini_black_wrong` | Black chooses c, where White can reach d | C8: a reply not covered |
| `req_wrong_goal` | White's valid file presented as a proof for Black | C1: goal |
| `req_no_database` | a file with database leaves checked without loading the database | C3: declared database not loaded |
| `broken/1_missing_reply.txt` | one exit of the White principal removed | C8: Black's reply `W:WK26:BK8` from `B:WK26:BK4` not covered |
| `broken/2_illegal_witness.txt` | White's root move replaced by a king move of two squares (`B:WK22:BK4`) | C7: witness not a legal move |
| `broken/3_wrong_kind.txt` | in Black's proof, White's root move written as a `scelta` | C7: a choice record on a position where the goal player is not to move |
| `broken/4_exit_wrong_reference.txt` | the reference indices of the two exits swapped | C5: the exit position is not a record of the referenced certificate |
| `broken/5_corrupted_byte/` | one byte at offset 300 of one binary file changed, nothing else | C2: block hash (and file hash) mismatch |
| `broken/6_records_out_of_order_*.bin` | in a binary file, node records 0 and 1 swapped and every hash recomputed (checked as principal with root `W:WK26:BK8`) | C2: node records must be in strictly increasing key order |
| `broken/7_leaf_with_capture.txt` | the root of the `db28` White proof written as a database leaf, but White has a capture there | C9: not a valid leaf (step 1) |
| `broken/8_false_leaf.txt` | an extra record, unreachable from the root, `foglia W:W30:BK4`: the database says White to move loses | C9: label does not support X (and: unreachable records are checked) |

The valid cases test a cyclic closure without a database (`nodb`), the same database leaf accepted for both goals
(`db28`), an abstract graph with a cycle (`miniature`), binary-file records in key order (all White-to-move records
first), and exits at the roots of referenced files.

Beyond the example, two stronger tests: run your checker on the real closures (it should accept every record and
report the counts of 2.9 if you count them); and mutate real files as audit 5 did (`tools/audit/5/binedit.py` rewrites
a binary certificate with all hashes recomputed: witness made illegal, `scelta`→`tutte`, `tutte`→`foglia`, a witness's
target deleted, a leaf's side flipped, the root deleted, the goal swapped; each must be rejected). The project's test
corpus (`verify/tests/cert/`, cases in `docs/CERTIFICATE_SPEC.md` 8) has about 280 more cases, including `PERDE`.

**Pitfalls.**

- *Captures* (rung 4 lists them with examples): a man cannot capture a king; capture is compulsory and must be
  completed; a man that reaches the last row during a capture stops and is promoted; the starting square is empty
  during the capture, so a king's capture may pass through or end on it (`docs/REGOLE.md` E13, E14); a piece cannot be
  jumped twice; priorities apply to complete sequences, then sequences giving the same position are one move; the
  priority key compares the positions of all kings captured, not only the first (E8).
- *The leaf predicate*: also test that the **other** side has no capture (position `B:WK14:B10`: Black to move has no
  capture, White would have one; not a leaf). Never consult the database for a position without moves.
- *Duplicates and coverage*: an exit must hit a record, not another exit, of its target; a position may not be both a
  record and an exit of the same file.
- *Text canonical form*: `W:W7,K14,28:B1` is canonical; `W:WK14,7,28:B1` is the same position but must be rejected
  inside a certificate.
- *Binary content digest*: SHA-256 of everything before the last 32 bytes, `FINECERT` included; it is not the
  `sha256sum` of the file.
- *Counts*: record counts exceed 2^32 in total (8.4 billion for Black), section counts are 64-bit fields, and the byte
  size of the Black closure exceeds 2^38: use 64-bit integers throughout.
- *Memory*: the largest binary file is several GB (4.7 GB for one Black job certificate, `docs/CAMPAIGN.md` 43);
  do not load files whole. The format allows binary search in sorted 65,536-record blocks with a small index of first
  keys (`CERTIFICATE_FORMAT.md` 5.1); `sc5` maps the files with `mmap`.
- *Cycles*: do not try to compute reachability or to find a terminating order; the conditions are local.

### 3.7 Rung 4: the rules

**Purpose.** Check that the game whose value is proved is Italian draughts, and that a move generator plays it.

**The rules document.** `docs/REGOLE.md` (Italian, normative; `docs/RULES.md` is a reading aid) transcribes the
federation's *Regolamento Tecnico 2025*, chapter 1.1, quoting the capture articles verbatim, and gives 16 solved
examples E1–E16. Audit 1 compared it article by article with the official text and found it identical, except the
interpretation point below (audit 1, 3.1). The PDF at the URL cited by `REGOLE.md` has since been replaced by a
268-page version whose chapter 1.1 is word for word the same (audit 1, C2).

**Capture rules, with the examples of `docs/REGOLE.md` 8** (squares as in 1.1; "x" = captures; diagrams in the
document):

| rule | example | legal moves |
|---|---|---|
| capture is compulsory; must continue; a man captures forward only | E3 `W:W29:B10,18,19,26` | only `29x22x13x6` (3 pieces) |
| R1: more pieces first, even over capturing with a king | E4 `W:WK21,31:B10,18,27` | only the man's `31x22x13x6` |
| R2: equal number: capture with the king | E5 `W:WK23,31:B19,26,27` | only `23x30x21` |
| R3: equal number and capturing piece: capture more kings | E6 `W:WK23:B19,K28` | only `23x32` |
| R4: then the kings must come first in the order of capture | E7 `W:WK30:B10,12,18,K20,K26,27` | only `30x21x14x5` |
| R4 with two kings: compare the second king too | E8 `W:WK30:B10,K12,K18,20,K26,K27` | only `30x21x14x5` (see below) |
| R3 before R4 | E9 `W:WK30:BK10,12,K18,20,26,K27` | only `30x21x14x5` |
| R5: what remains is free | E10 `W:WK31:B18,20,K27,K28` | `31x22x13` and `31x24x15` |
| a man cannot capture a king | E11 `W:W22:BK18` | only `22-19` |
| promotion ends the capture | E12 `W:W10:B6,7` | only `10x3` |
| the starting square is free during the capture | E13 `W:WK27:B1,14,15,22,K23`, E14 | one position each |
| no move: the side to move loses | E15 `W:W30:BK26,K27` | none |

**Perft numbers.** Perft(p, d) counts the paths of exactly d moves from p in the graph whose edges are the distinct
successor positions. The tables `verify/PERFT.txt`, `ref/PERFT.txt` and `core/PERFT.txt` (identical where they
overlap) give, for the initial position: 7, 49, 302, 1,469, 7,361, 36,473, 177,532, 828,783, 3,860,875, 17,761,384
(depths 1–10), and `ref/PERFT.txt` also 81,647,058 (11) and 367,911,475 (12); and depths 1–6 for each of the 18
positions of E1–E16. They were produced by the project's three generators, written separately from `REGOLE.md`
(`core/`, `verify/`, `ref/`), which agree. Audit 1 wrote a fourth generator from `REGOLE.md` alone and reproduced them
to depth 13 (1,655,211,086), and compared all generators on about 1.88 billion positions with 0 disagreements (audit
1, 3.3–3.4). Commands: `$BUILD/verify/dama_verify perft <fen> <depth>`, `$BUILD/sc5/sc5 perft <fen> <depth>`,
`python3 $SRC/ref/dama_ref.py perft <fen> <depth>` (`docs/MOVE_GENERATOR_CLI.md` 2). Counted by capture *sequences*
instead of positions, depths 12 and 13 give 367,917,147 and 1,655,269,811, the numbers attributed in the repository
to Ed Gilbert's perft program; the difference is king loops travelled in two directions (E13) (`docs/PERFT_COMPARISON_GILBERT.md`).
Audit 1 notes that the source of those "Gilbert" numbers is not recorded (C1).

**The one interpretation point: R4 with several kings (audit 1, finding B1).** Article 1.1.6.9 says that, with equal
number and value of pieces captured, "one must capture on the side where, comparing the capture sequences, the pieces
of greater value appear first". With one king per sequence this is unambiguous. With two or more it can be read in two
ways: compare the positions of *all* kings in order (lexicographic comparison; `REGOLE.md` 5.3 and 9.1 choose this),
or only the position of the *first* king. In example E8, sequence A captures king, king, man, while B captures king, man, king; the first reading allows only A
and the second allows both. The project bases its reading on the plural wording in the 2025 text and on the 1931
*Enciclopedia Italiana* entry, which treats this exact case ("on the side where the 2 kings are ahead"). Some
implementations and English-language sources use the other reading. The project also states that Ed Gilbert's perft
program gives 1 move in E8 (`docs/COHERENCE_SCAN_RESULTS.md`, "R4"), meaning Kingsrow uses the same reading, but audit
1 found no record of how that answer was obtained. On king-rich random positions, about 2 in 10,000 capture positions
have different moves under the two readings; in random games from the start, none appeared in 1.6 million (audit 1,
B1). Under the other reading a certificate need not remain valid, because the extra capture helps one side and hurts
the other. Settling the question would require a written ruling from the federation and a reproducible record of
Kingsrow's answer on E8. Testing the other reading yourself would mean changing the comparator in your own generator
and re-running rungs 2–3; this was **not done** by the project or here.

### 3.8 Rung 5: the database premise

**What the premise says.** For goal X, the set of database positions labelled "X does not lose" is closed under the
game (2.5). Formally (`docs/COHERENCE_SCAN.md` 1), for every valid leaf with that label: if X is to move, some
successor is either another such leaf or an excluded position (one with a pending capture) from which X can reach such
leaves; if Y is to move, every successor has that property. Excluded positions are expanded with a small fixed-point
computation that handles cycles.

**What was verified: 2 to 8 pieces.** The coherence scan (`dama_verify scansione`) checked every valid leaf of every
slice from 2 to 8 pieces, for both goals: 304 slices, 644,786,292,322 positions, 0 violations and 0 "discrepancies"
(leaves whose value differs from the minimax of their successors' values) (`misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`, in the source). Because captures only
remove pieces, positions with at most 8 pieces never lead to more, so this part is closed on its own. The sum of the
per-slice wall times in that summary is 41,704 s (about 11.6 h) with 28 threads on the cluster; the largest slice
(`2222`, 8 pieces) needed 52 GiB of memory without splitting (`docs/COHERENCE_SCAN_FAST.md` 11).

The scan that produced these reports ran the fast engine (`fast::classify`, `verify/src/scan_fast.cpp`), not the
checker's leaf predicate (`DamaInstance::leaf`). It reads the same database files, but two parts of its leaf test are
different code (audit 3, B2; a third, the scan's cached coverage table, is filled from the checker's own coverage
function, which the audit checked by reading the code):

- **Reading the database.** The scan read the labels with `FastReader::lookup` (flat-slice decoder and checkpoints)
  of an older version of `egdb_raw` (commit `0cc0683`); the checker uses `Database::lookup` of the current one. The
  two were compared exhaustively: the same value on all 322,393,146,161 stored positions of 2 to 8 pieces, each also
  in its mirrored orientation, 0 differences (audit 3, Follow-up).
- **Captures and simple moves.** The scan tests "the side to move has a capture" and "the other side would have a
  capture" with `has_capture` on bit masks, and takes the moves of a position without capture from `quiet_moves` /
  `has_quiet_move`; it uses `Generator::successors` only when there is a capture. The checker uses
  `complete_capture_sequences` and `Generator::successors`. These were not compared exhaustively at 2–8 pieces, only
  by the project's tests: every position with 1–5 pieces (312,098,644 valid positions) and 50 million random
  positions, 0 differences (`verify_movegen_tests`, CTest `movegen_masks_symmetry`; cluster jobs 36493 and 36495,
  `docs/COHERENCE_SCAN_FAST.md` 10.1 and 11; `docs/COHERENCE_SCAN.md` 1.1). This is audit 3's H1 and the remaining part
  of finding B2 (section 4).

This concerns the 2–8 piece part of the premise, which rests on the scan; the certificates themselves are checked by
the checker, which reads the database with `Database::lookup` and generates moves with `Generator::successors`.
Audit 3 also re-checked the 304 reports (counts, hashes, completeness), compared the two reader paths first on 3.6
billion samples (before the exhaustive comparison above), and solved every position with at most 4 pieces by its own
retrograde analysis written from `REGOLE.md`: 9,690,148 database positions compared, all equal (audit 3, 3).

**Re-run the 2–8 scan** (not re-run here at this size; the project ran 2–4 pieces again for `docs/GUIDE.md` 6.2,
identical reports). A command of the kind the project used (fast engine, full mode, no symmetry; options from
`docs/COHERENCE_SCAN_FAST.md` 12 and the job file quoted in audit 3, 3):

```sh
V=$BUILD/verify/dama_verify
$V scansione esegui --db kingsrow2 $DB --uscita <reports> --pezzi 2-8 --thread 28 --unita \
   --memoria-tabelle 81920 --collocazioni-per-unita 20000000000
$V scansione riepilogo --uscita <reports> --pezzi 8
```

Expect hours on a 28-thread machine with about 100 GB of memory (the budget above is 80 GiB of tables plus the
database pages). The summary must end with `esito COMPLETA_FINO_A 8` and two lines `SCARICATA COERENZA kingsrow2
98caf23f… obiettivo W|B pezzi_max 8` ("discharged up to 8 pieces"). Compare your reports with the project's summary on
every line except the executable digest, timings, thread counts and digests (`docs/GUIDE.md` 6.2 lists the fields).
The project's 304 reports themselves are not part of this kit.

**What is not verified: 9 and 10 pieces.** The scan was not run there. In the 9–10 piece slices, positions with pending
captures form connected zones of millions of positions that must be expanded, and the measured speed drops to about
11,000 positions per second per thread, i.e. about 45 days for 9 pieces and 7 months for 10 pieces on 4 nodes of 28
threads (`docs/COHERENCE_SCAN_FAST.md` 11.1 and 12). The proofs rely on 148,173,700 (White) and 262,176,358 (Black)
distinct 9/10-piece leaves, about 38 % of all database leaf records (audit 5). The project gathered partial evidence, none of
it a proof (`docs/LEAVES_9_10.md` 4–5): on a uniform sample of 400 White 9/10-piece leaves, the project's solver (using
**only the 2–8 database**) re-proved 396 as "White does not lose", each with a `VALIDO` certificate containing no leaves
above 8 pieces. The other 4 were not closed within 600 s, and no result contradicted a label. A design for verifying exactly the
leaves used is in `docs/DESIGN_DB_9_10_VERIFICATION.md` (not implemented, not reviewed). Note also that at 9–10 pieces the
premise covers the labels *as read by `egdb_raw`*; that read path has been checked only by CRC and full decoding of
the files and by the author's published test positions with known values (377, of which 59 have 9 or 10 pieces;
`docs/EGDB_FORMAT.md` and audit 3, C2).

**What an independent party could do:**

1. Re-run the 2–8 scan (above), or check the 2–8 labels by an independent retrograde solution (audit 3's
   `tools/audit/3/retro.cpp` does up to 4 pieces in minutes; more pieces need a real endgame builder).
2. At 9–10 pieces, verify only the leaves the proofs use: for each, a certificate that continues inside the 9–10 piece
   zone down to 8 pieces (the project's solver did this for 396 of 400 sampled leaves; doing it for all 410 million
   leaves is the open work). `foglie_db` (`tools/foglie_db/`) extracts the leaf lists.
3. Rebuild the 9–10 piece database independently and compare labels (a large computation), or compare with another Italian draughts database if one
   exists (no independent one is known to the project, `docs/DESIGN.md` 8 quater).
4. Sample: pick random 9/10-piece leaves of the proofs and solve them with the 2–8 database only, as in
   `docs/LEAVES_9_10.md` 5.

### 3.9 This guide's runs

| where | what | result |
|---|---|---|
| WSL 2 (Ubuntu, g++ 15.2), 4 threads | `build.sh` | build in 2 min 1 s; `selftest` OK; rules digest `8bfb2ad7…`; perft depth 6 = 36473 with both checkers; `dama_verify` digest `47ac2442…` |
| same | `run_verifier.sh example` with `$DB28` = the project's 2–8 folder (the files extracted from the author's 2–8 package) | 17 cases as expected; without `$DB28`: 13 as expected, 4 skipped |
| same | `run_second_checker.sh example` | `VERDICT NO_DISAGREEMENT` on the four closures |
| same | `check_integrity.sh example` | `INTEGRITY: PASS` |
| same | the database part of `check_integrity.sh` on the 2–8 files, against the 90 matching lines of `SHA256SUMS.database` and their manifest (`7a46c08f…`) | all 90 digests equal, 1 min 0 s; with a file missing, a file of another size, a file of the same size and other content, and an extra `db8-9999.cpr1`: one `FAIL` line each; non-database files only give a `NOTE` |
| cluster job 37795, 28 threads on a node with 56 cores and 503 GiB of RAM, g++ 13.3.0 | `build.sh`; `check_integrity.sh white database example`; `run_second_checker.sh white`; `run_verifier.sh example` | `dama_verify` built with SHA-256 `289fd71a…` (identical to the project's); manifest text of the database hashes to `98caf23f…` (it is `tools/database.manifest`); rung 0 `INTEGRITY: PASS` except a `FAIL` for the project's marker file `.completo`, after which the script was changed to report such files as `NOTE` (Black run below); all 192 database SHA-256 equal; `sc5` `VERDICT NO_DISAGREEMENT`, counts as in 2.9; example 17 as expected, `sc5` on the example `NO_DISAGREEMENT`; on a copy of 3 files with one byte changed, rung 0 reports the changed file |
| cluster job 37801, same kind of node (shared with another job) | the same for `black` | the same build digest; rung 0 `INTEGRITY: PASS` (Black closure, database, example) in 2 min 3 s; `sc5` `VERDICT NO_DISAGREEMENT`, counts as in 2.9, 25 min 21 s; example 17 as expected; the negative test as for White |

---

## 4. Known limits and audit findings

Five auditors, each with a separate scope, tried to break the claim in November 2026; their reports are in
`docs/audit/` (in English). None found anything that invalidates a certificate or the claim (class A). Classes:
**B** = a gap in the argument or a defect that could hide an error, no counterexample; **C** = documentation,
robustness or clarity.

| report | scope | main result |
|---|---|---|
| `AUDIT_1_RULES.md` | rules and move generators | `REGOLE.md` matches the federation text; three generators (the auditor's, `verify`, `core`) agree on 1.88 billion positions, the solver's on more than 4 million, the Python one on 77,095; perft to depth 13 |
| `AUDIT_2_CHECKER.md` | the checker | about 38,000 random and hand-made attacks, 0 wrong acceptances; the checker binary `289fd71a…` rebuilt bit for bit |
| `AUDIT_3_DATABASE.md` | database, reader, coherence argument | the copies used are byte-identical and pass CRC and full decode; retrograde check to 4 pieces; scan reports sound; the scan's and the checker's readers agree on every stored 2–8 piece position (Follow-up) |
| `AUDIT_4_CHAIN.md` | from artefacts to the sentence "draw" | the chain is sound; skeletons re-checked with the Python generator |
| `AUDIT_5_SECOND_CHECKER.md` | second checker | `sc5` accepts every record of both closures |

Points still open (status as of the reports and this guide):

| finding | class | what | status |
|---|---|---|---|
| audit 1 B1 | B | R4 with several kings is an interpretation; the evidence that Kingsrow uses it is unrecorded | open (3.7) |
| audit 1 C1 | C | provenance of the "Gilbert" perft numbers not recorded | open |
| audit 1 C2 | C | the cited federation PDF was replaced at its URL (same chapter text) | open |
| audit 1 C3 | C | "starting square free during a capture" is an interpretation (the only physical one) | open, minor |
| audit 2 B1, audit 3 B1, audit 4 B2 | B | the database identity binds file names and sizes, not contents | closed for the copies used by the final checks: CRC and full decode passed on both, and their per-file SHA-256 lists are identical (audits 2 and 3); for your copy, rung 0 compares SHA-256 digests |
| audit 2 C1, audit 5 C1 | C | `CERTIFICATE_SPEC.md` 5.1 describes a different database identity | open in that document; `CERTIFICATE_FORMAT.md` 8.4 follows the code |
| audit 2 C2, audit 4 C2 | C | a block re-read later in a run is checked against the hash on disk at that moment | open; matters only with concurrent writes |
| audit 2 C3 | C | the verdict line does not repeat the request or the principal's digest | open; the command line is in the log |
| audit 2 C4 | C | a forged duplicate file can make the check fail (never pass) | open, fail-closed |
| audit 3 B2 | B | the scan read the labels with a different code path (and an older version) of the reader than the checker | closed for the reader at 2–8 pieces: an exhaustive comparison of the two readers on all 322,393,146,161 stored positions, each also in its mirrored orientation, found 0 differences (audit 3, Follow-up; eight cluster jobs, 37780 to 37833). It does not touch the scan's capture tests, which are separate code from the checker's and are covered by the project's tests (3.8; audit 3, H1), nor 9–10 pieces |
| audit 3 C1 | C | the scan summary says "pezzi_max 8" while the premise line has no piece count; `CERTIFICATE_SPEC.md` 3.4 says no result is accepted with undischarged premises | open |
| audit 3 C2 | C | the 9–10 piece premise is about the labels as read by `egdb_raw`, whose 9–10 read path is covered only by CRC, full decoding and the author's 377 test vectors | open, part of the premise (3.8) |
| audit 3 C3 | C | the scan executable was not rebuilt from its sources | open |
| audit 4 B1 | B | the Black closure was checked once by the project's checker, on one machine and one compiler | partly addressed: audit 5 re-checked every record of both closures with an independent program (rung 2) |
| audit 4 C1 | C | the commit of the checker's build is not recorded by the campaign; sources matched by blob hashes | open, documented |
| audit 4 C3 | C | `VALIDO` lines live in logs written by untrusted code; trusted-base lists differ between documents | open; rung 1 removes the first point |
| audit 5 C2 | C | who enforces "at most 5 pieces per side" was not specified | answered: the reader (`CERTIFICATE_FORMAT.md` 10, D2); no such leaf exists |

The declared limit of 1.4 (9–10 piece coherence) is not a finding: it is the stated premise.

---

## 5. FAQ and troubleshooting

**The checker says `errore: --db kingsrow2: database non apribile: …`** ("database cannot be opened"). The folder is
missing files of a level, has a stray higher-level file, or is the wrong folder. Run rung 0's database check.

**`NON_VALIDO E_DATABASE … dichiarato kingsrow2 98caf23f…, caricato kingsrow2 <other>`.** The folder you passed is
not the full 192-file database (for example the 2–8 folder, identity `7a46c08f…`), or the file sizes differ. With
`caricato nessuno` ("loaded: none") you forgot `--db`.

**`NON_VALIDO E_REGOLE`.** Your build embeds another rules digest: `docs/REGOLE.md` in your source differs (check its
SHA-256 after CR LF → LF; a checkout that changed line endings is fine, an edited file is not).

**`NON_VALIDO E_RIF_MANCANTE … sha256:<d>`.** A referenced file is missing from the package folder or damaged so that
its last 32 bytes changed. Rung 0 names it.

**`NON_VALIDO E_CHECKSUM`.** A byte of a certificate differs from what was published. Re-download that file.

**The run was killed / exit code 3 / no output.** Not a verdict. Usually memory: give the process more (Black's job
peaked at about 36 GiB); `--memoria` lowers only the block cache.

**Does the checker use the file names?** No. Names are a convenience for rung 0.

**Why is the principal a text file and the rest binary?** The principal is the small upper part of the proof, written
by the composition step; job certificates are large and binary. The checker accepts both forms for every file.

**Why should I believe the solver?** You need not: it is outside the trusted base. The checker regenerates every move
and checks every record; the solver only proposed the sets.

**Can the 2–8 example run without downloading the whole database?** Yes: download only the 2–8 package (3.6 GiB) and extract it
(3.3); its 90 files are `$DB28`. `nodb` and `miniature` need no database at all.

**Why are the example's premise lines about `7a46c08f…` and not `98caf23f…`?** The `db28` certificates declare the 2–8
folder, so that they can be checked with the small download. The identity is that of the folder loaded; the 90 files
are the same in both folders.

**The author has updated the database.** See "If the database check fails" in 3.3.

**Where are the opening book, the campaign, and the logs?** They are provenance records, not needed for verification;
they are described in `docs/CAMPAIGN.md` and `docs/GUIDE.md` 2 and are not part of this kit.

---

## 6. Glossary (Italian → English)

These words appear in file formats, program output and file names; they are part of the formats and are not
translated in the files.

| Italian | English | where |
|---|---|---|
| `W`, `B` | White, **Black** | FEN, goal |
| `bianco`, `nero` | White, Black | names |
| `pedina`, `dama` | man, king (`dama` is also the game) | rules |
| `cert` | check a certificate | `dama_verify` subcommand |
| `--richiesta <type> <goal> <root>` | request: type, goal, root | option |
| `--pacchetto` | package (folder of referable files) | option |
| `--db kingsrow2 <folder>` | database of type Kingsrow WLD version 2 | option |
| `--memoria` | memory (block cache, MiB) | option |
| `impronta`, `impronta-regole` | digest (content digest of a file); rules digest | subcommands |
| `converti` | convert text ↔ binary | subcommand |
| `NON_PERDE`, `PERDE`, `IGNOTO` | does not lose, loses, unknown | type |
| `obiettivo` | goal: the player whose claim is proved | header, premise |
| `radice` | root | header |
| `regole` | rules | header |
| `generatore` | (producer's) generator | header |
| `database nessuno` | no database | header |
| `rif` | reference | certificate |
| `uscita` | exit: position covered by a referenced certificate | certificate |
| `scelta` | choice (of the goal player) | record |
| `tutte` | all (replies of the opponent) | record |
| `foglia` | leaf | record |
| `rango` | rank (`PERDE` only) | record |
| `fine` | end | certificate |
| `CERTIFICATO`, `istanza dama` | certificate; instance: draughts | header |
| `DAMACERT`, `FINECERT` | binary header magic; binary trailer magic | binary format |
| `VALIDO`, `NON_VALIDO` | valid, not valid | output |
| `PREMESSA COERENZA` | coherence premise | output |
| `INFO verificatore` | information: checker build | output |
| `INFO generatore-produttore` | information: producer's generator | output |
| `AVVISO` | warning | output |
| `errore` | error (usage) | standard error |
| `successore`, `testimone`, `chiave` | successor, witness, key | error details |
| `chi muove ha una presa` | the side to move has a capture | error detail |
| `l'altro giocatore avrebbe una presa` | the other player would have a capture | error detail |
| `etichetta che non sostiene non_perde` | label that does not support "does not lose" | error detail |
| `blocco … della sezione nodi` | block … of the nodes section | error detail |
| `E_…` | error codes; list in `CERTIFICATE_FORMAT.md` 11 | output |
| `COMPOSIZIONE` | composition: the ledger line of the final check | project ledger |
| `scheletro` | skeleton: the upper part of the proof | project |
| `chiusura` | closure | documents |
| `codice` | (exit) code | project logs |
| `scansione esegui`, `scansione riepilogo` | scan: run, summary | subcommands |
| `--pezzi`, `--thread`, `--uscita` (scan) | pieces, threads, output folder | scan options |
| `fetta` | slice (one material) | scan reports |
| `esito COMPLETA_FINO_A N` | outcome: complete up to N pieces | scan summary |
| `SCARICATA COERENZA … pezzi_max N` | coherence discharged up to N pieces | scan summary |
| `violazioni`, `discordanze` | violations, discrepancies | scan reports |
| `verifica`, `manifesto`, `--pigra` | check, manifest, lazy opening | `egdb_tool` |
| `CRC: 192/192 uguali`, `atteso`, `VERIFICA OK` | CRC equal, expected, check passed | `egdb_tool verifica` |
| V, P, S | win (vittoria), draw (patta), loss (sconfitta), for the side to move | database values |
