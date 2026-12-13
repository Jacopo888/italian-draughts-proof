# Italian draughts is a draw: a machine-checkable weak solution (technical note)

**Jacopo D'Abundo** · MSc student · jacopodabundo@gmail.com\
23 November 2026, revised 13 December 2026

> **Abstract.** **Version 1.0.0, not yet independently verified by third parties.** We give two certificates, accepted by a small
> checker, showing that from the initial position of Italian draughts White has a strategy that never loses and
> Black has one too; the initial position is therefore a draw (a weak solution). The certificates stop at positions
> with at most 10 pieces, whose values are read from Ed Gilbert's Kingsrow Italian endgame database. The result rests
> on a premise about that database: its "does not lose" labels are coherent. The premise was verified by a complete
> scan for 2 to 8 pieces; it is **assumed, not verified, for 9 and 10 pieces**. The certificates, the checker's
> sources and a verification guide are published so that anyone can repeat the check.

## 1. The claim

**The game.** The rules are transcribed in `docs/REGOLE.md` (in Italian; English translation `docs/RULES.md`) from chapter 1.1 of the Italian draughts federation's
*Regolamento Tecnico 2025*, with article citations and 16 worked examples. The file's SHA-256
(with LF line endings) is `8bfb2ad7…d88d73f` and is written into every certificate. In short: 8×8 board, 32 dark squares,
White moves first; men move and capture forward only and cannot capture a king; kings move one square in any
direction; capture is compulsory and must be completed; a man promoted during a capture stops; among the possible
captures a priority order applies (number of pieces, capturing with a king, number of kings captured, order of the
kings captured). For capture sequences that take two or more kings, `REGOLE.md` compares the kings taken in order:
the position of the first king, then of the second, and so on (`docs/RULES.md` 5.3, 9.1). This is the reading
supported by the plural wording of the federation's 2025 text and by the 1931 *Enciclopedia Italiana* entry, which
treats the two-king case explicitly. On the example that distinguishes it from a "first king only" reading (E8 of
`REGOLE.md`), Ed Gilbert's perft program for Italian draughts gives the single move under this reading
(`docs/COHERENCE_SCAN_RESULTS.md`, 13 November 2026). A position is the placement of the pieces and the side to move: there is no move counter and no
history. The side to move with no legal move loses; **a game that never ends is a draw** (`docs/DESIGN.md` 2.1).

The federation's own draw rules (threefold repetition, the count of 40 king moves each, agreement) are not part of
this model. They can only end a game as a draw, never as a loss, so a strategy that never loses in the model never
loses under the complete federation rules either, and the draw carries over (`docs/DESIGN.md` 1; argued in both
directions in `docs/audit/AUDIT_1_RULES.md` 4). No software checks this argument.

**Weak solution.** A game is weakly solved when the value of its initial position is known and strategies achieving
it are given; nothing is claimed about other positions (that would be a strong solution).

**The two statements.**

| | statement | principal certificate (content digest) |
|---|---|---|
| G_White | from the initial position, White to move, White has a strategy that never loses, whatever Black plays | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139` |
| G_Black | from the same position, Black has a strategy that never loses, whatever White plays | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234` |

Both hold, so neither side can force a win and the initial position is a draw.

**The premise on the database.** Both checks printed one premise line, `PREMESSA COERENZA kingsrow2 98caf23f…
obiettivo W` (and `obiettivo B`). The proofs use the database's label "X does not lose" for the side X whose claim is being proved.
The premise is that these labels are *coherent*: from every position labelled "X does not lose", X can keep the game
among such positions (and the positions with a pending capture expanded on the way to them) forever. It does not
require the labels to be the true values. The premise was **verified for 2 to 8 pieces** by a complete scan of the
database and is **declared, not verified, for 9 and 10 pieces**. The result is therefore: *a draw, with the coherence
of the database verified up to 8 pieces and assumed at 9 and 10 pieces*, provided the trusted base
listed in section 2 is correct (`docs/DESIGN.md` 8 quater; `docs/verification/VERIFICATION_GUIDE.md` 1.4).

## 2. How the proof is built

**Certificates as closed sets.** A "does not lose" certificate for player X (opponent Y) is a set S of positions,
each with a record of one of three kinds: *choice* (`scelta q w`: X is to move at q and w is a legal move from q
leading into S); *all* (`tutte q`: Y is to move and every legal move of Y from q leads into S, or Y has no move and
has lost); *leaf* (`foglia q`: either Y is to move with no move, or q is a database position labelled "X does not
lose"). A database leaf is accepted only if neither side has a capture pending and both sides have pieces, since
the database stores meaningless values elsewhere. If every record holds and the initial position is in S, then by playing
the recorded choices X never faces a turn without a legal move and therefore never loses. The checker regenerates every successor with
its own move generator; the files contain no move lists (`docs/verification/CERTIFICATE_FORMAT.md` 7).

**Why cycles are admissible.** The argument never relies on the game ending: it is a safety property ("X can stay in S
forever"), not a reachability property. Because an endless game is a draw, safety is exactly non-loss, so a
certificate may contain cycles, and the real ones do (positions repeat in endgames with kings). Coherence of the
database labels is what lets a leaf stand for "X can go on forever from here": if the labelled set is itself closed,
its union with S is closed (`VERIFICATION_GUIDE.md` 2.3, 2.5).

**Composition by digest.** Each proof was computed by thousands of separate jobs. A certificate may reference another
by the SHA-256 of its content and declare *exits*, positions covered by a referenced certificate; an exit is accepted
only if it is a record of the referenced file, and every record of every file reached is checked, so the union of
all records is one closed set. Since references are by content digest, the digest of the principal fixes the whole
closure byte for byte. Each closure consists of a text principal (the upper part of the proof: 540 choice and 530 all records
for White, 1,228 and 1,199 for Black) with one exit per job, plus 2,097 (White) or 3,912 (Black) binary job
certificates with no further references (`VERIFICATION_GUIDE.md` 2.6; `docs/audit/AUDIT_5_SECOND_CHECKER.md`).

**The checker and the trusted base.** The checker `dama_verify cert` is single-threaded C++ in `verify/`; the database
reader is `egdb_raw/`, which contains no move generation. The result rests on: `docs/REGOLE.md`; the checker's move
generator and certificate checker (`verify/`); the database reader (`egdb_raw/`); the scan code in `verify/` for the
2–8 piece premise; the 9–10 piece premise; and the compilers, operating system and hardware that ran them. The solver,
the campaign tools and every producer of certificates lie outside the trusted base: an error there can make the search
fail, but cannot make a certificate pass. The code executed for the two verdicts is about 3,700 lines of `verify/` and 2,200 lines of
`egdb_raw/` plus 1,550 lines of generated tables (`VERIFICATION_GUIDE.md` 3.1; `docs/audit/AUDIT_4_CHAIN.md`).

## 3. The numbers

| | White | Black |
|---|---|---|
| files in the closure | 2,098 (1 text + 2,097 binary) | 3,913 (1 + 3,912) |
| bytes | 134,805,448,012 | 269,136,660,700 |
| records | 4,212,569,887 | 8,410,324,036 |
| `scelta` / `tutte` / `foglia` | 1,959,495,172 / 1,538,023,146 / 715,051,569 | 3,883,194,746 / 3,084,081,461 / 1,443,047,829 |
| database leaves with 9–10 pieces: records | 275,422,763 | 550,974,553 |
| distinct 9- / 10-piece database positions relied on | 81,967,905 / 66,205,795 | 144,492,456 / 117,683,902 |
| distinct 9–10-piece positions, total | 148,173,700 | 262,176,358 |
| final check, wall time | 16,045 s in the composition job; a repeat of the check alone: 4 h 04 min | 31,740.7 s for the check; 8 h 58 min 33 s for the whole job |
| final check, peak resident memory | 32.2 GB | 37,359,624 kB (`/usr/bin/time -v`, whole job) |

| identifier | SHA-256 |
|---|---|
| principal, G_White | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139` |
| principal, G_Black | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234` |
| rules file `docs/REGOLE.md` | `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f` |
| database identity (manifest) | `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985` |
| list of per-file database digests `SHA256SUMS.database` | `66b4d75eac2d5e19deedcf4abf5c4dbcc68db8a25e7ee4e86623357354ac2196` |
| checker executable that ran both checks | `289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326` |

The database identity is the digest of a manifest of the 192 file names, sizes and expected CRC-32 values, not of
their bytes; the bytes are fixed by `SHA256SUMS.database`, against which a verifier checks their copy
(`docs/GUIDE.md` 4.3). Sources: `VERIFICATION_GUIDE.md` 2.9 and 3.4, `docs/LEAVES_9_10.md` 3 and 7.1,
`docs/GUIDE.md` 3, `docs/CAMPAIGN.md` 43. The 9–10 piece leaves are about 38 % of all database leaf records
(audit 5).

## 4. How it was computed

The upper part of each proof (the *skeleton*) was chosen with the help of the Kingsrow opening book, which only
selects moves and never enters the proof. Its open ends, the *exits* (2,097 for White, 3,912 for Black), were solved
by separate jobs of the project's solver (a depth-first proof-number (df-pn) search with a transposition table and a
progress guarantee on cycles), run single-threaded or, for hard exits, as one parallel job per exit
(`docs/SOLVER.md` 1, 4.3; `docs/CAMPAIGN.md` 2, 20.3, 43). Each job's certificate was checked on
collection, and at the end the skeleton and the job certificates were composed into one principal and checked once
more as a whole. The computation ran on nodes of a shared cluster with 503 GiB of memory per node, using
at most 28 threads per job (`docs/DESIGN.md` 3.1). The documents do not give a total CPU time.

## 5. What has been checked, and by whom

- **The project's checker** returned `VALIDO` (exit code 0) on each closure: once for Black, twice for White on the
  same machine and binary (`docs/GUIDE.md` 4.6; audit 4, B1).
- **An independent second checker**, `tools/audit/5/sc5.cpp`, was written for audit 5 from the format and rules
  documents without reading the project's checker or move generators. It has its own SHA-256, move generator, FEN
  and file parsers, record conditions and closure traversal; it shares the database reader `egdb_raw/`, the rules
  file, the database files and the specification documents. It accepted every record of both closures, with the
  counts of section 3 (`VERDICT NO_DISAGREEMENT`; White 186.1 s, Black 406.1 s on 28 threads).
- **The 2–8 piece coherence scan** (`dama_verify scansione`) covered 304 material slices, 644,786,292,322 positions,
  for both goals: 0 violations, 0 discrepancies (`misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`;
  `docs/COHERENCE_SCAN_RESULTS.md`); 41,704 s of per-slice wall time on 28 threads. Its fast engine has its own
  database read path, matching the checker's on all 322,393,146,161 stored positions (audit 3 follow-up), and its own
  bit-mask capture and simple-move tests, matching the checker's generator on every position up to 5 pieces and 50
  million random ones (`docs/COHERENCE_SCAN_FAST.md` 11; audit 3, B2).
- **Five internal adversarial audits** (`docs/audit/`, 23 November 2026) covered the rules and move generators, the
  checker, the database and its reader, the chain from artefacts to the claim, and a second check. None found
  anything that invalidates a certificate or the claim. Audit 1 compared `REGOLE.md` with the federation text article
  by article and cross-checked three move generators on about 1.88 billion positions (0 disagreements); audit 2 made about 38,000
  attacks on the checker (0 wrong acceptances) and rebuilt the checker binary bit for bit; audit 3 found that the database
  copies used were byte-identical and agreed, up to 4 pieces, with its own retrograde solution (9,690,148 positions). The audits were carried out within the project; they are not external
  review.

Points that remain open:

- **The 9–10 piece premise**: not verified. A uniform sample of 400 White 9–10 piece leaves was re-proved by the
  project's solver with the 2–8 database only: 396 certificates `VALIDO`, 4 not closed within 600 s, no result
  contrary to a label (`docs/LEAVES_9_10.md` 5). This is evidence, not a proof.
- **Database identity and reader**: the certificates record the names and sizes of the database files, not their contents; for the
  copies used, CRC checks, full decoding and identical per-file SHA-256 lists close that gap (audits 2 and 3). At 9–10 pieces
  the reader is checked only by CRC, full decoding and the author's 377 published test positions (59 with 9 or 10
  pieces).
- **One machine**: the Black closure was checked once by the project's checker, on one machine with one compiler;
  audit 5's second checker is the only other check of every record (audit 4, B1).

## 6. Limits and non-claims

This is not a strong solution: nothing is claimed about positions outside the certificates. Nor is it a claim that the
Kingsrow database is correct: only the coherence of its "does not lose" labels is used, verified at 2–8 pieces and
assumed at 9–10. Nothing is claimed about other rule sets, other draughts variants or Kingsrow's own engine (a checker
built from a different rules file rejects the certificates), or about the opening positions assigned by lot in
federation tournaments: the claim concerns the initial position with White to move. The result also depends on the trusted base
of section 2, including the reading of the capture-priority rule.

## 7. How to verify independently

The certificates and their manifest are at https://archive.org/details/italian-draughts-proof-certificates; the
source code, the database digest list, the example and the scripts are at
https://github.com/Jacopo888/italian-draughts-proof. The endgame database is downloaded from its author. The verification guide
(`docs/verification/VERIFICATION_GUIDE.md`) is a ladder:

- **Rungs 0–1**: check the number, sizes and names of the files, and the database files against their SHA-256 list
  with standard tools; build the checker from source and run it on a small example (seconds) and on both closures
  (about 4 and 9 hours, one core, about 40 GB of memory).
- **Rungs 2–3**: run the independent second checker (minutes on 28 cores), or write your own from
  `CERTIFICATE_FORMAT.md`, with 17 test cases.
- **Rungs 4–5**: check the rules transcription and the move generators (perft tables, worked examples), and examine
  the database premise: re-run the 2–8 scan, or check the 9–10 piece leaves the proofs use.

## 8. Related work

Schaeffer et al. weakly solved English checkers (a draw) with a proof-tree manager, df-pn provers and endgame
databases of up to 10 pieces [1]. Takizawa weakly solved Othello (a draw) by alpha-beta search, without endgame
databases [2]. Proof-number search is due to Allis [3]; its depth-first variants, df-pn among them, are surveyed in
[4], and the TCA treatment of cycles used by the project's solver is from [5]. The endgame database is the work of
Ed Gilbert, author of the Kingsrow engine for Italian draughts [6]; it is not redistributed. ProofDama (Francesco
Marinuzzi, <https://www.damaitaliana.it/en/proof-lab>) is a public project on proving Italian draughts results that,
as accessed on 23 November 2026, reports certified results on reduced boards and states that the standard initial
position is not yet solved.

## 9. How the code was written

The author directed the project and took the decisions that the design document records as the owner's or the user's. The
code was written by AI coding assistants (Opus 5.5) under that direction, and this note was drafted with their help. The
independent implementations were assigned to separate agents that did not see one another's code, and the trusted code
was to be reviewed by a second agent (`docs/DESIGN.md` 3.3, 4.2, 6). The second checker was written from the
specification; its author looked at one file of the first, to see how it calls the database reader
(`docs/audit/AUDIT_5_SECOND_CHECKER.md` 3.1). The claim does not ask
for trust in any of this: the certificates can be checked with the published checkers, or with a new one written from
the format specification.

## 10. Acknowledgements

Ed Gilbert, for Kingsrow and its Italian endgame database, whose positions are the leaves of the proofs.
The proof searches, the certificate checks and the 2–8 piece scan were run on a shared computing cluster
(section 4).

## References

1. J. Schaeffer, N. Burch, Y. Björnsson, A. Kishimoto, M. Müller, R. Lake, P. Lu, S. Sutphen. Checkers is solved.
   *Science* 317, 1518 (2007). doi:10.1126/science.1144079.
2. H. Takizawa. Othello is solved. arXiv:2310.19387 (2023).
3. L. V. Allis. *Searching for Solutions in Games and Artificial Intelligence*. PhD thesis, Maastricht, 1994.
4. A. Kishimoto, M. H. M. Winands, M. Müller, J.-T. Saito. Game-tree search using proof numbers: the first twenty
   years. *ICGA Journal* 35(3), 2012.
5. A. Kishimoto. Dealing with infinite loops, underestimation, and overestimation of depth-first proof-number search.
   *AAAI-10*, pp. 108–113, 2010.
6. E. Gilbert. Kingsrow Italian. <http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm>.
