# Results of the comparison of the certificate checkers (2026-11-12)

Tool: `scripts/confronta_cert.py`. Every case goes through the two checkers written independently from `docs/CERTIFICATE_SPEC.md`: `verify/` (`dama_verify cert`, C++, trusted base) and `ref/` (`dama_ref.py cert`, Python). Compared: exit code, first line (verdict; for `NON_VALIDO` the code, certificate and node), `PREMESSA` lines and `AVVISO` lines. In addition: the expected result where the case has one; a fixed-point oracle (6.5) on every accepted case; conversion to binary of the draughts cases. Machine: i5-8350U laptop, WSL2, 8 workers, `verify` built in Release.

**Outcome: no semantic disagreement and no presentation disagreement** after the decisions of CERTIFICATE_SPEC.md 9.4 were applied to the two checkers. No certificate accepted for a node that the oracle says cannot be certified; no certificate correct by construction rejected; no disagreement with the local conditions computed independently (8.4 point 2); no difference between text and binary.

## Campaigns

| Campaign | Command | Cases | Of which draughts | Time |
|---|---|---:|---:|---:|
| 1 | `confronta_cert.py --seme campagna-1 --grafi 600 --dama 80 --jobs 8` | 162,288 | 77,400 | 1,010 s |
| 2 | `confronta_cert.py --seme campagna-2 --grafi 300 --dama 30 --jobs 8` | 73,420 (631 certificates of 6.6) | 30,468 | 426 s |
| test_all | `confronta_cert.py --seme 1 --grafi 40 --dama 4` (default of `test_all.sh`) | 9,209 |  | 68 s |

Campaign 1 was run before the `oracolo-6.6` cases (certificate of 6.6 built by `oracolo.certificato`) were added; campaign 2 contains them. The campaigns are reproduced with the same seed (every work unit has a generator derived from seed, source and index, so the result does not depend on `--jobs`).

Sources of campaign 1: corpus of 8.2–8.3 (123 cases, `corpus/certificati/MANIFEST.tsv`), extra cases of `verify/tests/cert/CASI_EXTRA.txt` (38), 600 random abstract graphs (84,757 cases), 80 units of real positions (77,370 cases: the closed universe of the positions with at most one piece per side, about 7,400 positions, or the complete graph reachable from a small random position, with a random fake table).

## Coverage of campaign 1 (counted on the agreeing outputs)

Outcomes of the first line (text, the two checkers):

| outcome | cases | outcome | cases |
|---|---:|---|---:|
| `VALIDO` | 23,323 | `E_RIF_MANCANTE` | 4,069 |
| `E_TIPO_NODO` | 20,774 | `E_RADICE_ASSENTE` | 4,873 |
| `E_FOGLIA_SENZA_DATABASE` | 34,486 | `E_RANGO_NON_DECRESCENTE` | 3,577 |
| `E_TESTIMONE_ILLEGALE` | 10,719 | `E_FOGLIA_FUORI_DOMINIO` | 3,367 |
| `E_FORMATO` | 8,305 | `E_OBIETTIVO_ERRATO` | 3,089 |
| `E_RISPOSTA_MANCANTE` | 7,577 | `E_RECORD_MALFORMATO` | 2,679 |
| `E_TESTIMONE_FUORI` | 7,323 | `E_RIF_INCOMPATIBILE` | 2,650 |
| `E_DUPLICATO` | 6,113 | `E_RADICE_ERRATA` | 2,625 |
| `E_NODO_NON_VALIDO` | 2,334 | `E_TIPO_ERRATO` | 2,207 |
| `E_VERSIONE` | 2,029 | usage error (code 2) | 2,035 |
| `E_USCITA_NON_COPERTA` | 1,673 | `E_CICLO_PERDE` | 1,233 |
| `E_X_SENZA_MOSSE` | 1,212 | `E_AVVERSARIO_SENZA_MOSSE` | 967 |
| `E_FOGLIA_FALSA` | 907 | `E_DATABASE` | 840 |
| `E_REGOLE` | 609 | `E_GRAFO_MALFORMATO` | 369 |
| `E_SCONFITTA_NON_CERTIFICATA` | 324 |  |  |

Codes never produced in text: `E_CHECKSUM` and `E_ORDINE` (they exist only in binary, tested below), `E_RIF_NON_VERIFICATO` (incremental mode not implemented in either checker), `E_INTERNO` (never, as it must be).

|  | cases |
|---|---:|
| request NON_PERDE / PERDE | 120,144 / 42,144 |
| valid NON_PERDE / PERDE | 15,852 / 7,471 |
| packages with a closure of 2 or more certificates | 25,031 (valid 12,456) |
| closures with a reference cycle | 13,602 |
| of which PERDE cycles (`E_CICLO_PERDE`) | 1,295 |
| NON_PERDE cycles accepted | 6,315 |
| draughts cases (real instance) | 77,400 |
| `PREMESSA COERENZA` / `PREMESSA RANGHI` lines compared | 4,257 / 2,550 |
| `AVVISO riferimento-non-usato` / `uscita-non-usata` lines | 2,346 / 1,752 |
| draughts cases converted to binary and checked again (same validity, same premises) | 66,913 (10,242 not convertible: malformed files or cyclic references by name) |
| binary mutations (`verify` only): changed byte, records swapped / repeated with digests recomputed, version 2 | 78,338: `E_VERSIONE` 20,138, `E_DUPLICATO` 18,583, `E_ORDINE` 18,583, `E_CHECKSUM` 18,023, other codes 3,011 (`E_FORMATO` for bytes of the magic or of the fields, phase 0 codes when the principal already had a phase 0 error); never `VALIDO` |
| a quarter of the binaries checked again with `--memoria 1` | identical |

Kinds of case (abstract / draughts): correct certificates of all the modes of the generator (1,741 / 465), every mutation of `generatore.mutazioni` with the expected code (about 25 types), random mutations judged by the local conditions (5,223 / 1,395), natural candidates for roots that cannot be certified (2,636 / 34), exhaustive enumeration on graphs of 1–2 nodes (139), splits into 2–4 certificates by name (1,970 / 608) and by digest (558 / 160), backward references (NON_PERDE cycles allowed, PERDE cycles rejected), one record removed behind an exit, lemmas between goals (848 / 167), repeated names, missing files, same content twice, same certificate referred to by name and by digest, unrelated files with another database or broken in the folder, a referred certificate with other rules, certificates without `nome`, altered versions and first lines, random alterations of the text of the principal (5,223 / 1,395) and of a referred certificate (1,736 / 608), of the graph (600) and of the table (80), usage errors (root missing or invalid, principal of the other instance, `--db` with `--grafo`), requested or declared root not canonical, table not passed, database `kingsrow2` or of another digest or `grafo` in a draughts certificate.

## Check of the tool

With a fake `dama_verify` that replaces one code with another, every case concerned is reported as a divergence and minimised (deletion of lines); with one that accepts the certificates rejected for `E_TESTIMONE_FUORI`, `E_TIPO_NODO`, `E_RISPOSTA_MANCANTE` or `E_FOGLIA_FALSA`, the oracle check reports the records accepted outside NPc/PEc.

## Disagreements found and resolved before the campaigns

All of presentation, none semantic; resolved with decisions N1–N23 of CERTIFICATE_SPEC.md 9.4, applied to both checkers: order of the header checks (version before the other fields), code for malformed record lines (`E_RECORD_MALFORMATO` instead of `E_FORMATO` in `verify`), usage error for a principal of the other instance (previously `E_RIF_INCOMPATIBILE` in `verify`, `E_FORMATO` in `ref`), certificate reported for a repeated `nome` (the `nome`, not the one citing it, in `ref`), grammar of `<label>` (`ref` accepted any symbol), lookup by name of a file with a broken header (`ref` gave `E_RIF_MANCANTE`), non-ASCII bytes in comments (`ref` rejected them) and the moment at which a disallowed byte is reported (`ref` reported it in phase 0 for the whole file), form and completeness of the `AVVISO` lines (`ref` did not give `uscita-non-usata` and cited the index of the reference), requested root in non-canonical form (`verify` rejected it), `copertura` of the fake table above 99 (`verify` rejected it).

Known limit, not compared: `ref` does not read the binary format; a text file starting with `DAMACERT` is treated as binary by `verify` and as text by `ref`.
