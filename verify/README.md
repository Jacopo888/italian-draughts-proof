# verify/ — independent move generator and certificate checker (trusted base)

Move generator for Italian draughts written only from `docs/REGOLE.md`, with
the command-line interface of `docs/INTERFACCIA_CLI.md`, and the checker of
proof certificates written only from `docs/CERTIFICATI.md` (second part of
this file). Both are part of the trusted base (`docs/DESIGN.md` 2.4): they
favour being obviously correct over being fast. C++20, no dependencies, no
bitboards (except the fast engine of the consistency scan, which works on
three 32-bit masks with the neighbour table and is tested against the
generator: see the last part of this file and `docs/SCANSIONE_VELOCE.md`).

## Files

| File | Content |
|---|---|
| `include/dama_verify/rules.hpp` | The whole public API |
| `src/board.cpp` | Coordinates (2.2), initial position (2.4), validation (the neighbour table of 2.3 is inline in `rules.hpp`) |
| `src/fen.cpp` | FEN parse / canonical print (INTERFACCIA_CLI 1, REGOLE 7.3) |
| `src/movegen.cpp` | Captures, priorities, quiet moves, successors, perft (the piece helpers `is_white` … `opponent` are inline in `rules.hpp`) |
| `src/selftest.cpp` | Test suite (used by `dama_verify selftest` and CTest) |
| `src/main.cpp` | The `dama_verify` executable |
| `tests/perft_check.cpp` | Recomputes the lines of `PERFT.txt` |
| `PERFT.txt` | `<canonical fen> <depth> <count>`: initial position depths 1–10, examples E2–E16 depths 1–6 (E1 is the initial position) |
| `include/dama_verify/sha256.hpp`, `src/sha256.cpp` | SHA-256 (FIPS 180-4), hex, CR LF normalisation |
| `include/dama_verify/cert.hpp` | The whole public API of the certificate checker |
| `src/cert_common.cpp` | Names, `Violation`, text line splitter (CERTIFICATI 5.2), block cache (5.6) |
| `src/cert_graph.cpp` | Abstract instance: graph format 5.2 and its oracle (1.1, 1.2) |
| `src/cert_dama.cpp` | Dama instance (1.3): 13-byte keys (5.5.2), sorted successors, `foglia(q)` (3.3), fake table (3.5, 5.4) |
| `src/cert_text.cpp` | Text certificate reader and writer (5.3) |
| `src/cert_binary.cpp` | Binary certificate reader and writer (5.5, 5.6) |
| `src/cert_check.cpp` | The checker: phases 0–2 of 7.1, local conditions of 2.2/2.3, composition J1–J5 (4) |
| `src/cert_cli.cpp` | Subcommands `cert`, `converti`, `impronta`, `impronta-regole` (7.3) |
| `src/cert_selftest.cpp` | SHA-256 vectors and unit tests (part of `dama_verify selftest`) |
| `tools/rules_hash.cpp` | Build-time tool: rules hash of `docs/REGOLE.md` (5.1) into a generated header |
| `tests/cert_corpus.cpp` | Runner of the certificate corpus, binary round trips and mutations (8) |
| `tests/cert/` | The corpus of CERTIFICATI.md 8.2–8.3 (`CASI.txt`, `grafi/`, `certificati/`, `dama/`, `tabelle/`) and the extra cases (`CASI_EXTRA.txt`, `extra/`) |

## Build and test (WSL)

```
cmake -S "/mnt/c/Users/jacop/risoluzione dama italiana/verify" -B ~/dama-build/verify -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/verify
ctest --test-dir ~/dama-build/verify --output-on-failure
```

CTest runs `dama_verify selftest`, recomputes every `PERFT.txt` entry with count
≤ 4,000,000 (all but initial depth 10, ~9 s; run
`~/dama-build/verify/verify_perft_check verify/PERFT.txt 20000000` for that one),
and checks the CLI (output format, exit code 2 on invalid input, `batch`).
It also runs the certificate corpus (`cert_corpus`) and the `cert` command
line tests (`cli_cert_*`). Build with sanitizers:

```
cmake -S "/mnt/c/Users/jacop/risoluzione dama italiana/verify" -B ~/dama-build/verify/debug-asan -G Ninja -DCMAKE_BUILD_TYPE=Debug   -DCMAKE_CXX_FLAGS="-fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=undefined"   -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined"
cmake --build ~/dama-build/verify/debug-asan && ctest --test-dir ~/dama-build/verify/debug-asan --output-on-failure
```

## Command line

```
dama_verify succ <fen>              # distinct successors, canonical, byte-sorted
dama_verify perft <fen> <depth>     # number of paths of length depth
dama_verify batch                   # stdin lines "succ <fen>" / "perft <fen> <depth>" / "maschere <fen>"
dama_verify maschere <fen>          # mask functions of movegen.cpp: capture (side to move, other side),
                                    # moves without capture (scan, SCANSIONE.md 1.1; for confronta.py)
dama_verify selftest                # exit 0 if all tests pass, 1 otherwise
```

Exit code 2 on invalid input or usage, message on stderr. In `batch`, each
answer is followed by a line `.`, errors are `ERRORE <reason>`, output is
flushed after every answer. Implementation choices where INTERFACCIA_CLI.md is
silent: in `batch` the FEN is the rest of the line (for `perft`, everything
before the last token), so the `[FEN "..."]` wrapper works; an empty line gives
`ERRORE riga vuota`; depth must be a decimal integer 0..1000; a perft count
that would overflow 64 bits is reported as an error.

FEN reader: accepts surrounding whitespace, one final `.`, the `[FEN "..."]`
wrapper, pieces in any order, empty lists. Rejects everything else, including
lowercase letters, spaces inside the FEN, leading zeros (`05`), empty items,
the black list before the white list. The wrapper must be written exactly as
`[FEN "..."]` (one space after `FEN`, nothing between the quotes and the FEN),
and the final dot goes inside it (`[FEN "B:WK32:BK1."]`); this is the grammar
shared with `core` and `ref`, checked by `scripts/confronta.py`.

## API (`dv` namespace, `rules.hpp`)

```cpp
struct Position { std::array<Piece, 32> board; Side to_move; };  // board[n-1] = square n
bool validate(const Position&, std::string* error = nullptr);
bool parse_fen(std::string_view, Position&, std::string* error = nullptr);
std::string to_fen(const Position&);                 // canonical
Position initial_position();

class Generator {                                    // reuses its buffers
  bool successors(const Position&, std::vector<Position>& out, std::string* error = nullptr);
};
std::vector<Position> successors(const Position&);   // convenience
bool perft(const Position&, int depth, std::uint64_t& count, std::string* error = nullptr);

// Lower level, for review and for the certificate checker:
void complete_capture_sequences(const Position&, std::vector<CaptureSequence>&);  // the set C
bool beats(const CaptureSequence& s, const CaptureSequence& t);                    // R1..R5
void keep_legal(std::vector<CaptureSequence>&);                                    // 5.2 point 3
Position apply_capture(const Position&, const CaptureSequence&);                   // 5.5
int neighbour(int n, Dir d); int square_row(int n); int square_col(int n); int square_at(int r, int c);
```

Every entry point validates its input; an invalid `Position` (unknown piece
code, man on its own promotion row, bad side) is refused, never used. Pass a
`Generator` and an output vector that live across calls: after warm-up there
is no heap allocation per position.

## Review guide: rule → code

| REGOLE.md | FID | Where |
|---|---|---|
| 2.1–2.2 numbering, coordinates | 1.1.2.2–1.1.2.4 | `square_row`, `square_col`, `square_at` (board.cpp) |
| 2.3 neighbour table | — | `detail::kNeighbourTable`, `neighbour` (rules.hpp, inline; formerly board.cpp, unchanged); checked against 2.2 in `test_neighbour_table` |
| 2.4 initial position, White first, promotion rows | 1.1.2.6, 1.1.3.4, 1.1.4.2 | `initial_position` (board.cpp), `is_promotion_square` (movegen.cpp) |
| INTERFACCIA 1 validity (man on own last row etc.) | 1.1.4.2 | `validate` (board.cpp), `parse_fen` (fen.cpp) |
| 3 man one step forward, king one step any way | 1.1.4.1, 1.1.4.8 | `may_go`, `append_quiet_moves` (movegen.cpp) |
| 3 promotion on a quiet move | 1.1.4.2, 1.1.4.5 | `append_quiet_moves` |
| 4.1 man captures only forwards and only men; king all ways, all pieces; never own pieces; short jumps | 1.1.5.3, 1.1.6.2–3 | `PieceCaptureSearch::can_jump` |
| 4.2 must continue; no piece jumped twice; empty squares re-crossed; origin square free | 1.1.5.7, 1.1.5.9, 1.1.6.4 | `PieceCaptureSearch::extend` (records only leaves), `taken_`, `is_free` |
| 4.3 pieces removed at the end | 1.1.5.12 | captured pieces stay on board (`taken_`), removed in `apply_capture` |
| 4.4 man reaching last row during a capture stops; still a man for priorities | 1.1.6.5 | `man_promoted` in `extend`; `Q()` uses the piece on the origin |
| 5.1 sequence, N, Q, D, V | — | `CaptureSequence` (rules.hpp) |
| 5.2.1 capture is compulsory | 1.1.6.1 | `Generator::successors` (quiet moves only if C is empty) |
| 5.2.2 C = sequences of all pieces | 1.1.6.6, 1.1.8.1 p.9 | `complete_capture_sequences` |
| 5.2 R1–R5 comparator | 1.1.6.6–1.1.6.10 | `beats` (one block per rule) |
| 5.2.3 legal = beaten by none | — | `keep_legal` (argument in the comment; cross-checked against the literal quadratic definition on 20,000 random positions in the selftest) |
| 5.5 move = resulting position; priorities before grouping | 1.1.6.9 | `apply_capture`, dedup loop in `Generator::successors` |
| 6.1 no moves = loss | 1.1.9.2 | not a generator rule: empty successor list |
| 8 examples E1–E16 | — | `examples()`, `test_examples`, `test_sequences` (selftest.cpp) |

Expected results in the tests are written as in REGOLE.md 8 (`29x22x13x6`) and
applied by `apply_notation`, which uses the coordinate formulas (captured piece
= midpoint between two landings), not the neighbour table and not the generator.

---

# Certificate checker (`docs/CERTIFICATI.md`, format version 1)

## Command line (CERTIFICATI.md 7.3)

```
dama_verify cert --richiesta <NON_PERDE|PERDE> <W|B> <radice>
                 [--grafo <file>] [--db finta <file>] [--pacchetto <cartella>]
                 [--memoria <MiB>] <certificato>
dama_verify converti <ingresso> <uscita>   # text -> binary or binary -> text (direction from the input)
dama_verify impronta <file>                # content hash (5.1) of a certificate or fake table
dama_verify impronta-regole                # rules hash embedded at build time
```

`cert` prints `VALIDO`, then the `PREMESSA` lines (sorted, unique), `AVVISO`
lines (unused references and exits, 4.1) and `INFO` lines (`INFO verificatore
<SHA-256 of the executable>`, `INFO generatore-produttore <hex>`); or exactly
one line `NON_VALIDO <codice> <certificato> <nodo> [<dettaglio>]`. Exit codes:
0 valid, 1 not valid, 2 usage error / unreadable file / malformed fake table /
principal of the other instance / `E_GRAFO_MALFORMATO`, 3 `E_INTERNO`. `--grafo`
selects the abstract instance; without it the instance is dama (with `--db
finta`, the fake table). The request root must denote a node (declared id, or
any FEN accepted by INTERFACCIA_CLI.md, made canonical), otherwise exit 2. `--pacchetto` adds every regular file of the folder (not recursive)
to the package; the principal is always part of it.

`converti` and the binary writer are untrusted tools (5.3): they read their
input with the same strict readers as the checker, so only well-formed files
are converted; `nome:` references cannot be converted to binary.

Not implemented (they fail with `non implementato`, exit code 2):
`--registro` (incremental mode, 4.6), `--aperti` (open obligations, 4.6),
`--fusione` (external sort-and-merge, 5.6 point 3). The code
`E_RIF_NON_VERIFICATO` therefore never occurs.

### `--db kingsrow2 <dir>`

Opens the Kingsrow Italian WLD database (version 2, `.cpr1`/`.idx1`) with
the trusted raw reader `egdb_raw/` (see `egdb_raw/README.md`), through the
adapter `src/cert_kingsrow2.cpp` / `include/dama_verify/kingsrow2.hpp`. The
adapter only converts conventions and maps answers; it does not touch the
per-node logic of the checker:

| 3.2 | adapter |
|---|---|
| `identita()` | `kingsrow2` + SHA-256 of the egdb_raw manifest (`egdb_tool manifesto <dir>`) |
| `copre(m, tratto)` | egdb_raw `coverage(...) == Stored`: 1..5 pieces per side, material loaded, side to move stored |
| `valore(q)` | `WIN → V`, `DRAW → P`, `LOSS → S` (CERTIFICATI.md 0: vince / patta / sconfitta for the side to move), `UNKNOWN → SCONOSCIUTO`; `NOT_COVERED`/`NOT_STORED` violate the precondition and throw (→ `E_INTERNO`) |
| `sconfitta_certificata` | always false |

Conversion: square n of `verify/` (`board[n-1]`) ↔ egdb_raw bit
`4 r + (3 − c)`, `r = (n−1) div 4`, `c = (n−1) mod 4`; `Side::White` ↔
`Color::White`. Tested (`verify_kingsrow2_adapter`) as a bijection on the 32
squares, by random round trips, and on the 377 vectors of `egdb_example.cpp`
(FEN read by `verify/` → exactly Gilbert's bitboards).

A directory that cannot be opened, or that fails egdb_raw's structural checks,
is a usage error (exit 2). Opening does **not** compute the CRCs of the files
(4.6 GiB at 8 pieces, about 60 GiB at 10): a `PREMESSA … kingsrow2 <hex>` is
dischargeable only on a directory where `egdb_tool verifica <dir>` passed
(CRC-32 of every file against the table of the DLL and full decode).

Tests: `kingsrow2_conversions` (always), `kingsrow2_database` (needs
`DAMA_EGDB_DIR=<dir>`, otherwise reported as skipped: the 318 vectors up to
8 pieces through the adapter, the precondition check, and two end-to-end
`dama_verify cert --db kingsrow2` runs, a draw leaf accepted with its
`PREMESSA COERENZA` and a loss leaf rejected with `E_FOGLIA_FALSA`),
`cli_cert_kingsrow2_missing_dir_exit2`.

## Structure

The checker core (`cert_check.cpp`) sees only two interfaces of `cert.hpp`:

- `Instance` = the abstract model of 1.1: `side`, `successors` (ordered as in
  1.3 / 5.2), `leaf` (the oracle `foglia(q)` of 1.2), `parse_node` /
  `valid_key` (`nodo_valido`), `loaded_db`. Implemented by the graph of 5.2
  (`cert_graph.cpp`) and by real positions (`cert_dama.cpp`, which uses only
  `Generator::successors`, `complete_capture_sequences`, `parse_fen`,
  `to_fen` and `validate` of the move generator).
- `Certificate` = one certificate, text (`cert_text.cpp`) or binary
  (`cert_binary.cpp`): header, references, exits and records in check order,
  and the membership queries `find_record` (s ∈ N(C), with its rank) and
  `find_exit` (s ∈ E(C)).

Every violation is a thrown `Violation`; the first one thrown is reported, so
the order of the statements is the order of 7.1. Binary certificates are
never loaded in memory (5.6): one sequential integrity pass builds the index of
the first key of every block; queries do a binary search in the index and in
one block, read through a fixed-size LRU cache (`--memoria`, default 256 MiB,
at least one block) that re-verifies each block hash when it loads it. Only
the reference records (64 bytes each) are kept in memory.

## Review guide: specification → code

| CERTIFICATI.md | Where |
|---|---|
| 1.1 model; "senza mosse" prevails, the database is never consulted for a node without moves | `Instance` (cert.hpp); `Checker::check_record`, branch `Foglia`, test `succ_.empty()` before `inst_.leaf` |
| 1.2 oracle `foglia(q)` | `Instance::leaf`; `GraphInstance::leaf` (lines `db`, `db … fuori`); `DamaInstance::leaf` |
| 1.3 dama: key, `nodo_valido`, successors in key order | `encode_key`, `decode_key`, `DamaInstance::parse_node` (parse + canonical print must give back the text), `DamaInstance::successors` (sorted with `key_less`) |
| 1.4 `non_perde_X`, `perde_X` | `non_perde`, `perde` (cert_check.cpp) |
| 2.1 coverage N(C) ∪ E(C); choice nodes (X in NON_PERDE, Y in PERDE); genres | `Checker::cover`; `choice_side` in `Checker::check_record` |
| 2.2 NON_PERDE: `scelta`, `tutte`, `foglia` (steps 1–3) | `Checker::check_record` |
| 2.3 PERDE: the same, ranks strictly decreasing towards records, exits have no rank, `certificata = sì` | `Checker::check_record` (`w.in_records`, `k.in_records`) |
| 2.2/2.3 "la radice p ∈ N(C)" | `Checker::check_semantics` |
| 2.5 edge cases | follow from the rows above; duplicates in the readers |
| 3.2 raw reader interface | `RawReader` (cert.hpp); Kingsrow: `Kingsrow2Reader` (cert_kingsrow2.cpp) over `egdb_raw/` |
| 3.3 predicate `foglia(q)`, steps 1–6 in order; `valore` called only after steps 1–5 | step 1 in `Checker::check_record`; steps 2–6 in `DamaInstance::leaf` |
| 3.4 premises | `Checker::check_record` (`premises_`); printed by `run_cert` |
| 3.5 / 5.4 fake table (`copertura n`, `?`, `cert`, identity `finta` + hash) | `FakeTable` (cert_dama.cpp) |
| 4.1 references and exits; exit s ∈ N(R) | readers (`read_ref`, `read_exit`, binary `read_body`); `Checker::resolve`; `Checker::check_semantics` |
| 4.2 compatibility table; same instance, rules, database | `Checker::check_compatible`; `Checker::check_rules_and_database` |
| 4.3 J1 (present, intact, well-formed) | `Checker::resolve`, `Certificate::read_header`, `Certificate::read_body` |
| 4.3 J2 | `Checker::check_compatible` |
| 4.3 J3; 4.4 PERDE cycles (self-reference included) | `Checker::on_perde_cycle`, loop after phase 1 in `Checker::run` |
| 4.3 J4; 4.4 NON_PERDE cycles (union closure: an exit counts only through the local checks of every record of every certificate) | `Checker::check_semantics` on every certificate of the closure; no special case for NON_PERDE cycles |
| 4.3 J5 | phase 0 in `Checker::run` |
| 4.5 lemmas: cited only by exits, rechecked in full | same code as exits; every certificate of the closure goes through phases 1 and 2 |
| 5.1 hashes: rules (CR LF → LF, built in), text, table, binary final field | `normalize_crlf`, `sha256`; `tools/rules_hash.cpp` + `add_custom_command` in CMakeLists.txt; `file_content_hash` |
| 5.2 graph format | `GraphInstance::parse`, `split_text_lines`, `is_id` |
| 5.3 text certificate | `TextCertificate` (cert_text.cpp) |
| 5.5.1 sections, blocks of 65536 records, block hash | `Section`, `read_block_checked` |
| 5.5.2 13-byte key and its validity | `encode_key`, `decode_key` |
| 5.5.3 header, offsets, length | `BinaryCertificate::read_header` |
| 5.5.4 records, order, reserved fields | `BinaryCertificate::read_body`, `check_order` |
| 5.5.5 canonical form | `write_binary` |
| 5.5.6 trailer | end of `BinaryCertificate::read_body`; `write_binary` |
| 5.6 points 1–2: index of first keys, block cache re-verified on load | `BinaryCertificate::lookup`, `BinaryCertificate::block`, `BlockCache` |
| 5.7 `canonizzazione` ≠ 0 refused | `BinaryCertificate::read_header` |
| 5.8 unknown version refused | `TextCertificate::read_header`, `BinaryCertificate::read_header` |
| 7.1 order of the checks | `Checker::run` (phases), then the order of the statements inside the readers and `check_record` |
| 7.3 command line and output | `run_cert`, `print_violation` (cert_cli.cpp) |

### Error codes → code

| Code | Thrown in |
|---|---|
| `E_FORMATO` | `TextCertificate::read_header` / `read_body` (`bad_format`); `BinaryCertificate::read_header`, `read_body`, `read_at` |
| `E_VERSIONE` | `TextCertificate::read_header`, `BinaryCertificate::read_header` |
| `E_CHECKSUM` | `BinaryCertificate::read_header` (header), `read_block_checked` (each block, also when the cache loads it), `read_body` (file hash) |
| `E_ORDINE` | `BinaryCertificate::check_order` (references, exits, records) |
| `E_DUPLICATO` | `TextCertificate::read_ref`, `read_exit`, `read_record`; `BinaryCertificate::check_order` and record equal to an exit in `read_body`; `Checker::resolve` (two package files with the same `nome`) |
| `E_RECORD_MALFORMATO` | `TextCertificate::read_exit`, `read_record`; `BinaryCertificate::read_body` |
| `E_NODO_NON_VALIDO` | `TextCertificate::read_body` (root), `read_ref`, `read_exit`, `read_record`; `BinaryCertificate::read_body` |
| `E_TIPO_ERRATO`, `E_OBIETTIVO_ERRATO`, `E_RADICE_ERRATA` | phase 0 in `Checker::run` |
| `E_RADICE_ASSENTE`, `E_USCITA_NON_COPERTA` | `Checker::check_semantics` |
| `E_REGOLE`, `E_DATABASE` | `Checker::check_rules_and_database` |
| `E_FOGLIA_SENZA_DATABASE`, `E_TIPO_NODO`, `E_X_SENZA_MOSSE`, `E_AVVERSARIO_SENZA_MOSSE`, `E_TESTIMONE_ILLEGALE`, `E_TESTIMONE_FUORI`, `E_RISPOSTA_MANCANTE`, `E_RANGO_NON_DECRESCENTE`, `E_FOGLIA_FUORI_DOMINIO`, `E_FOGLIA_FALSA`, `E_SCONFITTA_NON_CERTIFICATA` | `Checker::check_record` |
| `E_RIF_MANCANTE` | `Checker::resolve` |
| `E_RIF_NON_VERIFICATO` | never (incremental mode not implemented) |
| `E_RIF_INCOMPATIBILE` | `Checker::check_compatible` (a principal of another instance is a usage error, CERTIFICATI 9.4 N7) |
| `E_CICLO_PERDE` | `Checker::run` with `Checker::on_perde_cycle` |
| `E_GRAFO_MALFORMATO` | `GraphInstance::parse`; printed by `run_cert`, exit 2 |
| `E_INTERNO` | `check` (any exception), `DamaInstance` (generator failure), `BinaryCertificate::read_body` (file changed while read) |

## Tests

- `dama_verify selftest` also runs `run_cert_selftest`: SHA-256 against the
  FIPS 180-2 vectors (empty, `abc`, 448 and 896 bits, one million `a`) and
  incremental updates around the padding boundary; keys of 5.5.2; the text
  splitter; graph and fake-table readers; `foglia(q)` on the positions of R3,
  R4, R5.
- `cert_corpus` (`tests/cert_corpus.cpp`):
  - all 123 cases of CERTIFICATI.md 8.2–8.3 (`tests/cert/CASI.txt`; the graph
    and certificate files are the code blocks of the specification, copied
    mechanically; `@REGOLE@`, `@T1@`, `@T2@` are substituted at run time),
    through the real argument parsing of `cert` and a `--pacchetto` folder;
    first line (code, certificate, node) and the exact set of premises. A case
    may be marked `discrepanza` (known disagreement with the normative
    sections, reported but not failed); none is marked at present;
  - 38 extra cases (`tests/cert/CASI_EXTRA.txt`) for the decisions of
    CERTIFICATI 9.4 and for rules of 2.5/4.2 not covered by the corpus
    (`atteso USO` = usage error, exit 2); CR LF input;
  - 8.4 point 1: every valid dama case converted to binary (with `nome:`
    rewritten as `sha256:`) gives the same result; binary → text → binary is
    byte-identical; `impronta`; a text certificate citing a binary one;
    mutations (byte changed in a node block → `E_CHECKSUM`; records swapped,
    record duplicated, reserved byte, unknown genre with recomputed hashes →
    `E_ORDINE`, `E_DUPLICATO`, `E_RECORD_MALFORMATO`; truncation →
    `E_FORMATO`; version 2 → `E_VERSIONE`; `canonizzazione = 1` and `Bk` ≠
    65536 → `E_FORMATO`; header, trailer, magic, rules hash, invalid key);
    every single-bit flip of two binary files (one with a reference and an
    exit) is detected; a certificate of more than 131,072 records (three node blocks)
    passes with the default cache and with `--memoria 1`, and fails as
    expected when a witness is removed, when two records are swapped across a
    block boundary and when a byte of the third block changes.
- `cli_cert_*`: exit codes and output of the real executable.
- `scripts/confronta_cert.py` (not part of CTest, run by `scripts/test_all.sh`):
  the tests of CERTIFICATI 8.4 points 2–3 that need the reference oracle
  (random graphs, random composition, real positions) and a case-by-case
  comparison with the Python checker of `ref/`; see
  `scripts/RISULTATI_CONFRONTO_CERT.md`.

## Points where CERTIFICATI.md was silent

They are now decided in CERTIFICATI.md 9.4 (N1–N23), the same for this
checker and for `ref/`, and pinned by tests in `tests/cert/CASI_EXTRA.txt`,
in the binary tests of `tests/cert_corpus.cpp` and by
`scripts/confronta_cert.py`, which runs every case through both checkers.
Where they live in the code:

- N2 header order (magic, version, other fields, header hash):
  `TextCertificate::read_header`, `BinaryCertificate::read_header`;
- N3 block hash before the records: `read_block_checked`;
- N4, N11, N12 order and codes inside one line or record:
  `TextCertificate::read_ref`, `read_exit`, `read_record`,
  `BinaryCertificate::read_body`;
- N5 invalid binary keys printed as `-` with the key in hex;
- N6 duplicated `nome`, N14 how a package file is found by name:
  `Checker::resolve`, `text_name`;
- N7 usage errors (principal of the other instance: phase 0 of
  `Checker::run`; fake table, request root, options: `run_cert`);
- N8 header of a referred certificate read when the reference is resolved:
  phase 1 of `Checker::run`;
- N10 closure, not package: `check_rules_and_database` only on visited certificates;
- N16 request root read as any FEN and made canonical: `run_cert`;
- N17 `AVVISO` lines: `Checker::check_semantics`;
- N21 identity of a binary file shorter than 40 bytes: `file_content_hash`.

---

# Database consistency scan (`docs/SCANSIONE.md`)

Discharges `PREMESSA COERENZA` (CERTIFICATI.md 3.4): for each player X, the
valid leaves labelled "X does not lose" lie in a set that is closed by the
rules alone, also through the positions the database excludes. Trusted path:
`src/scan_core.cpp`, `src/scan_dama.cpp`, `src/scan_cli.cpp`; it calls only
`Instance::successors` / `Instance::leaf` of `make_dama_instance` (the
checker's own generator use and valid-leaf predicate, `DamaInstance::leaf`)
over `open_kingsrow2` (the egdb_raw adapter); the fast engine
(`src/scan_fast.cpp`, `src/scan_units.cpp`, below) computes the same
functions on masks, with the moves of the generator module (`movegen.cpp`:
`Generator::successors` for positions with a capture, the mask functions
`has_capture` / `quiet_moves` otherwise; SCANSIONE.md 1.1).
`src/scan_r4alt.cpp` is a **non-trusted** diagnostic (alternative reading of
R4, REGOLE 5.3).

```
dama_verify scansione esegui --db kingsrow2 <dir> --uscita <dir> --pezzi <n>[-<m>]
                             [--fetta <wmwkbmbk>] [--thread <t>] [--esempi <k>]
                             [--limite-espansione <k>] [--memo <k>]
                             [--motore veloce|riferimento] [--memoria-tabelle <MiB>]
                             [--unita [--collocazioni-per-unita <k>] [--scadenza-unita <min>]]
                             [--simmetria] [--r4-alternativa] [--accetta-eseguibili-diversi]
dama_verify scansione componi --uscita <dir> --pezzi <n>[-<m>] [--fetta <wmwkbmbk>]
dama_verify scansione riepilogo --uscita <dir> --pezzi <N> [--accetta-eseguibili-diversi]
                                [--accetta-derivate]
dama_verify scansione dettaglio --db kingsrow2 <dir> <fen>
dama_verify scansione elenco --pezzi <n>[-<m>]
dama_verify maschere <fen>      (the mask functions of movegen.cpp, for scripts/confronta.py)
```

Two engines compute the same reports (`docs/SCANSIONE_VELOCE.md`):

- `--motore veloce` (default): positions as masks (`dv::Masks`), enumerated
  by configuration of the men (`MenKings`, SCANSIONE.md 4.2) in **windows** =
  **units** (ranges of that index); per window, within `--memoria-tabelle`
  MiB (alias `--memoria-piatta`; default a quarter of the physical memory),
  the solved nodes (2 bits) and classifications (4 bits) of the window's
  placements, then flat 2-bit slices of the database; values through
  `egdb_raw::FastReader` (checkpoints); the per-position computations of
  `scan_solver.hpp`; a shared bounded table for the other solved nodes
  (`--memo` entries per thread). Units are composed by `compose_units`
  (`scan_units.cpp`, trusted, SCANSIONE.md 5.2) into the report a monolithic
  run gives. Files: `src/scan_fast.cpp`, `src/scan_units.cpp`,
  `include/dama_verify/scan_fast.hpp`, `include/dama_verify/scan_solver.hpp`.
- `--motore riferimento`: the original engine (phase 1 tables of 1 byte per
  placement, `scan_core.cpp`), unchanged.

`--unita`: units in files under `<uscita>/unita/` (plan, one report per unit,
a lock file per running unit with a heartbeat); several processes, also on
several nodes sharing the directory, may run the same command; an interrupted
unit is redone from its start; a slice report is composed when all its units
are there (`componi` does only that). `--simmetria` (off by default): colour
symmetry, SCANSIONE.md 1.7 — self-mirrored slices with White to move only,
mirrored pairs by scanning one member and deriving the other (line
`origine` in the derived reports; `riepilogo` accepts them only with
`--accetta-derivate`, after re-checking them against their source).

The non-trusted R4 diagnostic (`--r4-alternativa`) is off by default for both;
`--senza-r4` is still accepted and does nothing.

Build for the cluster: `-DDAMA_ARCH=x86-64-v2` (POPCNT; see SCANSIONE_VELOCE.md 6).
Benchmark: `verify_scan_bench --db <dir> --fette 2222,1113 --thread 28` (TSV,
one child process per run, peak memory per run).

One report per slice (`fetta_<n>_<wmwkbmbk>.txt`, format in SCANSIONE.md 5.1),
written atomically; `esegui` skips slices whose report is complete with the
same tool, rules, database and executable, so an interrupted scan resumes by
running the same command again. `riepilogo` combines the reports into
`esito COMPLETA_FINO_A N` and the `SCARICATA COERENZA ...` lines (exit 0) or
lists what is missing (exit 1). `--db finta <file>` (fake table) is accepted
for tests.

| SCANSIONE.md | Where |
|---|---|
| 1.1 classification (successors first, then `foglia`) | `classify` (scan_core.cpp) |
| 1.3, 2.3 expansion graph, greatest fixed point, bound | `Expander::solve` (`gfp`) |
| 2.4 memo of solved nodes, shared slice tables, race | `SolvedMemo`, `HashMemo`, `SliceMemo`; `if (g[0].terminal)` in `solve` |
| 1.4, 2.1 per-position check | `check_leaf` |
| 3 diagnostic exact value, duality check | `Expander::solve` (`attractor`), `check_leaf` (`recomputed`) |
| 4 enumeration, own index, count check | `Placement`, `scan_slice` (phases 1 and 2) |
| 5 reports, resume, summary | `format_report`, `parse_report`, `run_esegui`, `run_riepilogo` |
| 6 R4 diagnostic | `scan_r4alt.cpp` |
| 1.1 moves of the fast engine | `movegen.cpp` (`has_capture`, `quiet_moves`, `has_quiet_move`; `Generator::successors` with a capture) |
| 1.7 colour symmetry | `mirror` (movegen.cpp), `Mode::Meta` / `Mode::Coppia` (`scan_unit`), `compose_units`, `mirror_result` (scan_units.cpp), `check_derived` (scan_cli.cpp) |
| 4.2 enumeration by men, 4.4 windows | `MenKings`, `WindowSolved`, `WindowClassified`, `units_for` (scan_fast.cpp) |
| 5.2 units, composition | `scan_unit`, `compose_units`, `format_unit` / `parse_unit`, plans and locks in `scan_cli.cpp` |
| fast engine (SCANSIONE_VELOCE.md 3) | `scan_fast.cpp` (`classify`, `SharedSolved`, `scan_unit`, `scan_slice_units`), `scan_solver.hpp` (`Solver<G>` = `Expander::solve` + `check_leaf`) |

Tests: `movegen_masks_symmetry` (`verify_movegen_tests`: the mask functions
against `Generator` / `complete_capture_sequences` and the T-symmetry of both
on every position with 1–4 pieces and 2 000 000 random ones; `cinque`: every
5-piece position too; the neighbour table symmetric under the rotation),
`cli_maschere`, `scan_tests` (abstract graphs incl. G04 and G10, cycles,
bound, memo race — each on `scan_core` and on `Solver<G>` —, enumeration
bijections and counts, R4 on E7–E9, 2-piece fake tables with exact values from
the rules alone and lies, both engines report for report, the functions on
masks against the generator on every position up to 4 pieces and 300 000
random ones, units with random boundaries and orders composed == monolithic,
malformed unit sets and altered unit reports refused, symmetric modes ==
full scans with symmetric lies and != with an asymmetric one),
`scan_cli_units` (the command line: two processes on the same units, stale
and live locks, `--simmetria`, `componi`, `riepilogo --accetta-derivate`),
`scan_tests_database` (needs `DAMA_EGDB_DIR`), `scan_engines_database` (fast
== reference, report for report, every slice of 2–4 pieces and five of 5,
1/2/3 threads, with and without tables, in units with random boundaries;
derived reports == reference on every self-mirrored slice and mirrored pair;
`DAMA_EGDB_DIR`), `scan_stored_reports` (fast engine == the stored reports of
every slice of 2–5 pieces and some of 6, `DAMA_SCAN_SYMMETRY=1` with derived
reports; `DAMA_EGDB_DIR` and `DAMA_SCAN_REPORTS`), `egdb_fast_paths_database`
(`egdb_raw::FastReader` == `Database::lookup`, and the T-symmetry of
`lookup`), `cli_scansione_usage_exit2`.
