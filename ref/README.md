# ref/ - reference move generator (Python)

Slow, deliberately obvious implementation of the rules of Italian draughts,
written only from `docs/REGOLE.md`. It is the third independent opinion next to
the C++ generators in `core/` and `verify/` (DESIGN.md 2.1). Python 3, standard
library only; tested with Python 3.11 and 3.14 (3.12 was not available on the
machine). No code was taken from `core/`, `verify/` or any other draughts program.

## How to run

From the project root (in WSL the path has spaces, so quote it):

```
python3 ref/dama_ref.py succ "W:W7,K14,28:B1"
python3 ref/dama_ref.py perft "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12" 6
printf 'succ W:W10:B6,7\nperft W:W10:B6,7 2\n' | python3 ref/dama_ref.py batch
python3 ref/dama_ref.py selftest          # exit code 0 = all tests pass
python3 ref/gen_perft.py 9                # rewrite ref/PERFT.txt (initial position to depth 9)
```

The interface is exactly the one of `docs/INTERFACCIA_CLI.md`:
`succ` prints the distinct successor positions, canonical FEN, sorted; `perft`
counts paths in the graph of distinct successors; `batch` reads `succ ...` /
`perft ...` lines from standard input and ends each answer with a line `.`;
invalid input gives exit code 2 (`succ`, `perft`) or `ERRORE <reason>` (`batch`).

Speed: about 2 s for perft 6 of the initial position, 1 minute for depth 8,
5 minutes for depth 9 (it grows about 5x per ply).

## Certificates: reference oracle and checker (docs/CERTIFICATI.md)

Written only from `docs/CERTIFICATI.md` (nothing read from `verify/` or `core/`);
an independent opinion against the C++ checker. Text format only (no binary).

```
python3 ref/oracolo.py <grafo>                                  # 6.6 output
python3 ref/oracolo.py <grafo> --certificato PERDE B r          # certificate or NESSUNO
python3 ref/dama_ref.py oracolo <grafo> [--certificato <tipo> <X> <radice>]
python3 ref/dama_ref.py cert --richiesta NON_PERDE W a --grafo corpus/certificati/grafi/g03.txt \
        --pacchetto corpus/certificati/cert/g03y.txt corpus/certificati/cert/g03x.txt
python3 ref/dama_ref.py cert --richiesta PERDE B B:WK14:B10 --db finta t1.txt r4c3.txt
python3 ref/dama_ref.py corpus [<folder>]     # run a MANIFEST.tsv, exit 1 on any difference
python3 ref/dama_ref.py genera <folder> --seme 1 --grafi 20   # random graphs, certificates, mutations
python3 ref/estrai_corpus.py [--controlla]    # (re)extract corpus/certificati from section 8
```

`cert` prints the output of 7.3: `VALIDO` then the sorted `PREMESSA` lines (then
`AVVISO` lines for unused references and exits), or `NON_VALIDO <codice> <certificato> <nodo>
[dettaglio]`; exit 0 valid, 1 not valid, 2 usage (including a main certificate of
the other instance), unreadable file or
`E_GRAFO_MALFORMATO` (printed as `NON_VALIDO E_GRAFO_MALFORMATO - - ...`).
`--pacchetto` may be repeated and takes a folder or a single file. Placeholders
(`@REGOLE@`, `@T1@`, `@T2@`) are rejected by `cert`; `corpus` replaces them in memory.
`--memoria`/`--fusione` are accepted and ignored; `--registro`/`--aperti` are not
implemented. `genera` writes a folder in the same layout as `corpus/certificati`
(MANIFEST.tsv with expected code; premises predicted independently of the checker).

| File | Content |
|---|---|
| `grafo.py` | Tokenizer shared by the text formats (5.2) and the abstract graph reader (`E_GRAFO_MALFORMATO`). |
| `oracolo.py` | Section 6: operators F, H; greatest fixed point (NON_PERDE), least fixed point with stage ranks (PERDE); the certifiable sets with database leaves (6.5); duality check; true values; certificates built as in 6.2/6.3. |
| `certificati.py` | Reference checker: abstract instance, draughts instance on `rules.py` with the domain predicate of 3.3 and the fake table of 5.4, text reader (5.3), phases 0-2 of 7.1. |
| `generatore.py` | Random graphs, correct certificates from the fixed points (several variants), local conditions as set predicates, mutations with expected code, splits into several certificates, lemma composition, natural candidates and exhaustive enumeration for nodes outside the sets, explicit reachable graph of a real position. |
| `corpus.py` | Runs `corpus/certificati/MANIFEST.tsv` through the checker. |
| `estrai_corpus.py` | Extracts the corpus from section 8 mechanically (code blocks, value tables, `atteso` lines); only packages, requests given in prose, fake tables and the derived files of R4-4 and R5-6 are listed by hand, each with the sentence they come from. |
| `cli_certificati.py` | Subcommands `oracolo`, `cert`, `corpus`, `genera`. |
| `test_certificati.py` | Tests (run by `selftest`). |

Tests of `test_certificati.py` (sizes scale with `REF_CERT_SCALA`, default 1):

- the corpus files on disk are exactly what section 8 contains;
- the oracle reproduces every true value of 8.2 (15 graphs, 71 nodes), the
  certifiable sets stated for G04 and G10, the ranks stated for G08; duality on
  every graph; the certificate of 6.6 passes for every certifiable node;
- all 123 corpus cases give the expected first line and premises;
- real positions: the successor lists of 8.3, the domain statements about T1,
  and the true values of R1-R5 computed by the oracle on the full reachable
  graph (up to 20146 positions for R5);
- format details (version, line order, ranks, CR LF, references by `nome:` and `sha256:`,
  self-references, database identity, malformed graphs);
- random graphs (1-12 nodes, self-loops, nodes without moves for both sides,
  `db` lines true, false or `fuori`, certified or not): 3000 graphs where every
  node of NPc/PEc gets six accepted certificates and every other node has four
  natural candidates, all rejected; 800 graphs of mutations with the expected
  code (about 25 kinds, including splits, PERDE cycles, NON_PERDE cycles without
  closure, missing/incompatible references); 1500 graphs of random mutations
  checked against the local conditions; 1500 graphs of lemma composition (D8)
  and forbidden 4.2 combinations; 60 graphs of 1-3 nodes with exhaustive
  enumeration of certificates.

The points where CERTIFICATI.md was silent are now decided in its section 9.4
(N1–N23), the same for this checker and for `verify/`; the places in
`certificati.py` are marked `SCELTA`. In short: header order magic, version,
other fields (N2); unknown keyword `E_FORMATO`, record line with wrong fields
`E_RECORD_MALFORMATO` on the node as written (N4, N12); order inside a line as
in the list of 7.1 (N11); a forbidden byte is `E_FORMATO` when its line is
reached, any byte allowed in comments (N18, `grafo.righe_con_errori`);
`<etichetta>` has the `<id>` grammar (N13); a package file is found by its
second line `nome <etichetta>` (N14) and its header errors are reported on it
when the reference is resolved (N8); two package files with the same `nome` give
`E_DUPLICATO <nome> -` (N6); a main certificate of the other instance is a usage
error, exit 2 (N7, `UsoErrato`); `AVVISO riferimento-non-usato <cert> <target>`
and `AVVISO uscita-non-usata <cert> <node>` (N17); `E_RADICE_ERRATA` compares the
declared root text with the canonical requested root (N16); the `grafo` database
is always loaded in the abstract instance (N20). `scripts/confronta_cert.py`
compares this checker with `verify/` case by case.

Corpus status: every true value, certifiable set, rank and expected result of
section 8 agrees with the normative definitions; `MANIFEST.tsv` has no entry in the
column `discrepanza`. The table of 2.5 once disagreed with the order of 7.1 on a
`tutte` record for X without moves in NON_PERDE; the specification now says
`E_TIPO_NODO` (7.1 wins, 9.4 N1), as case G01-3 expects.

## Files

| File | Content |
|---|---|
| `coords.py` | Square numbers <-> (row, column) with the formulas of REGOLE 2.2; `step()` computes a diagonal neighbour by arithmetic. The neighbour table of REGOLE 2.3 is not written in the code. |
| `position.py` | `Position` = side to move + dict `(row, col) -> (colour, is_king)`. Immutable, hashable by content. |
| `fen.py` | FEN parser (lenient as the CLI spec allows) and canonical writer. |
| `rules.py` | The rules. `complete_capture_sequences` enumerates recursively all complete capture sequences of one piece; `Move.key()` is K(S) = (N, Q, D, V) of REGOLE 5.1 as a Python tuple; `legal_moves` keeps the sequences with the maximal key (or the simple moves if there is no capture); `successors` turns them into the set of distinct positions (REGOLE 5.5); `perft`. |
| `dama_ref.py` | Command-line interface. |
| `test_dama_ref.py` | `unittest` suite, also run by `selftest`. |
| certificate files | see the section "Certificates" above. |
| `gen_perft.py` | Writes `PERFT.txt`. |
| `PERFT.txt` | `<canonical fen> <depth> <count>`: initial position at depths 1..9, each example position of REGOLE 8 (E2..E16, E11 and E15 split in a/b) at depths 1..5. |

How the rules are implemented (all in `rules.py`):

- captured pieces stay on the board until the sequence ends and cannot be jumped
  twice (REGOLE 4.2, 4.3); the starting square counts as empty as soon as the
  piece leaves it (4.2, 9.2);
- a man jumps only forward and never over a king; a man that reaches the
  opponent's base during a capture stops there and is promoted (4.4);
- a sequence is complete when no further jump is allowed; R1-R5 are applied
  by comparing the tuple keys of **sequences**, before grouping by position
  (5.2, 5.5, 9.3).

## Tests (`test_dama_ref.py`)

- the arithmetic neighbours reproduce the table of REGOLE 2.3 exactly (table
  copied by hand into the test), plus the landmark squares of 2.2;
- every example E1-E16 (E11a/b, E15a/b): the complete set of legal moves in
  extended notation and, where REGOLE gives it, the successor positions; the
  complete sequences and keys of E3, E5, E7-E10, E13, E14, E16;
- FEN: valid inputs (unordered lists, final dot, `[FEN "..."]` wrapper, spaces
  around, empty lists) with their canonical forms, about 40 invalid inputs, and
  round trips on 500 pseudo-random positions;
- colour-swap symmetry (swap colours, rotate 180 degrees, swap side to move:
  successors of the transformed position = transformed successors) on 400
  pseudo-random positions with fixed seed, and on every position of 20 random
  games from the initial position;
- other properties (a man never takes more than 3 pieces nor a king, piece
  counts after a move, perft of positions without moves), the CLI including
  `batch` and the exit codes, and a regression check of the small entries of
  `PERFT.txt` (this last one is not independent: the numbers come from this
  program).

## Choices where INTERFACCIA_CLI.md is silent

- FEN: spaces are accepted only around the whole string, never inside the FEN;
  the wrapper must be written exactly as `[FEN "..."]` and the final dot goes
  inside it (`[FEN "B:WK32:BK1."]`); the white list must come first; `W`, `B`, `K`
  must be upper case; square numbers with leading zeros (`05`) are rejected;
  `W:W:B` (no pieces at all) is valid. Same grammar as `core` and `verify`
  (checked by `scripts/confronta.py`).
- `perft` depth: decimal digits only, value 0..1000 (`+3`, `-1`, `1001` are invalid).
- `batch`: an empty line is an invalid command (`ERRORE ...` then `.`); exit code 0.
  The line is split only at the first and (for `perft`) the last space or tab:
  the FEN is passed on as written, so spaces inside it are rejected. The FEN may
  contain the space of the `[FEN "..."]` wrapper: for `perft` the depth is the
  last word on the line.
- `succ` / `perft` on the command line: extra arguments are joined with one space
  before parsing, so an unquoted `[FEN "..."]` also works.
