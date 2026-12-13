# Italian draughts is a draw: a machine-checkable weak solution

**Italian draughts is a draw under perfect play.** From the initial position, White has a strategy that never loses
and so does Black: the game is **weakly solved**. Each half of the claim is a machine-checkable certificate, and both
are accepted by an independent checker, with one stated premise on Ed Gilbert's endgame database (below).

Status: **v1 (23 November 2026), not yet independently verified by third parties.** Nobody outside the project has
repeated the checks so far: this repository exists so that you can.

## In plain words

Italian draughts is the national version of checkers played in Italy: 8×8 board, 12 men each, kings that move one
square at a time, and strict rules on which capture is compulsory. The question is: if both players never make a
mistake, who wins? The answer is **nobody**: each side can always avoid losing.

This is not a statistic from many games. For each colour a computer built a complete plan: "in this position play this
move", for every position that the opponent can force. Following the plan, that player never loses. The two plans are
very large (6,011 files, 404 GB), and a separate small program reads them record by record and checks that no reply of
the opponent was forgotten and no move is illegal. Where 10 pieces or fewer are left, the plans stop and rely on the endgame tables
computed by Ed Gilbert. We checked the needed property of those tables up to 8 pieces; for 9 and 10 pieces we assume it.

## Start here

| you want to | time | go to |
|---|---|---|
| **understand** the result and its limits | 20 minutes | the technical note: [PDF](docs/note/italian-draughts-is-a-draw.pdf), [Markdown](docs/note/italian-draughts-is-a-draw.md) |
| **try** the checker on small real proofs, and on broken ones it must reject | minutes, no large download | [Quick path](#quick-path-minutes-no-certificates-no-database) |
| **verify everything** yourself | hours, about 530 GB of disk, a machine with 40 GB of memory | [Full path](#full-path-hours-about-404-gb-of-certificates-and-127-gb-of-database) |
| **look for errors** | as long as you like | [what is assumed](#what-is-assumed), the [audits](docs/audit/), the [certificate format](docs/verification/CERTIFICATE_FORMAT.md) to write your own checker |
| find any other document | | [documentation index](docs/README.md) |

## The claim, exactly

Rules: those of the Federazione Italiana Dama for movement and capture, as transcribed in
[`docs/RULES.md`](docs/RULES.md) (the normative text is the Italian original, [`docs/REGOLE.md`](docs/REGOLE.md)); no move limit;
a game that never ends counts as a draw. Each proof is a *closure*: a set of certificate files, one of which, the
*principal*, contains the initial position and refers to all the others. From the initial position with White to move:

- **"White does not lose"** is proved by a closure of 2,098 certificate files (134,805,448,012 bytes,
  4,212,569,887 records), principal `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt`;
- **"Black does not lose"** is proved by a closure of 3,913 files (269,136,660,700 bytes, 8,410,324,036 records),
  principal `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt`.

Together they say the initial position is a draw. It is not a strong solution: nothing is claimed about positions
outside the certificates. Since the federation's extra draw rules can only end a game as a draw, the result also holds
under the complete federation rules (argued in [`docs/DESIGN.md`](docs/DESIGN.md) 1, not machine-checked).

## What the proof is

A certificate is a strategy for one side written out position by position: at each position where that side moves it
names one move (`scelta`), at each position where the opponent moves it covers every reply (`tutte`), and it stops at
leaves (`foglia`) whose value is read from the endgame database, or at exits that point, by SHA-256 digest, to other
certificate files. The thousands of files of a closure compose into one proof whose fingerprint is the digest of its
principal file. Cycles are allowed (a game that never ends is a draw, which is enough for "does not lose").

The checker that accepts it is small and separate from the code that searched for it:

- **`dama_verify`** ([`verify/`](verify/)): the project's checker, single-threaded, with its **own move generator**
  written from `docs/REGOLE.md` alone, and its own reader of the database ([`egdb_raw/`](egdb_raw/), no move
  generation). It accepted both closures record by record (about 4 h for White and 9 h for Black, up to about 36 GiB
  of memory).
- **`sc5`** ([`tools/audit/5/sc5.cpp`](tools/audit/5/sc5.cpp)): a **second checker written independently** during an
  adversarial audit, sharing only the database reader with `dama_verify`. It accepted both closures too, with no
  disagreement (minutes on 28 cores).

The trusted base is `verify/`, `egdb_raw/` and `docs/REGOLE.md`; their git object ids are recorded in the guides
(`b48d83d2…`, `def6d7e2…`, `ba06e20c…`) and can be checked in this repository with
`git rev-parse HEAD:verify HEAD:egdb_raw HEAD:docs/REGOLE.md`. The solver, the proof manager and the campaign driver
(`solver/`, `manager/`, `campagna/`, `core/`, `egdb/`) are untrusted: they only propose certificates. Five internal
adversarial audits (rules, checker, database, chain, second checker) are in [`docs/audit/`](docs/audit/).

## What is assumed

- **Ed Gilbert's Kingsrow Italian endgame database (2 to 10 pieces) as a premise.** The proofs stop at positions with
  at most 10 pieces and use the database's "does not lose" labels. The result assumes these labels are *coherent*
  (from every position labelled "X does not lose", X can stay among such positions forever). This was **verified by a
  complete scan for 2 to 8 pieces** (304 material slices, 644,786,292,322 positions, 0 violations) and is **assumed,
  not verified, for 9 and 10 pieces**. The checker prints the premise it relied on:
  `PREMESSA COERENZA kingsrow2 98caf23f… obiettivo W|B`.
- The correctness of the trusted base (the rules transcription, the checker, the database reader) and of the
  compiler and machine that run it. The second checker and the audits reduce, but do not remove, this trust.

The full list, with the audit findings, is in [`VERIFICATION_GUIDE.md`](docs/verification/VERIFICATION_GUIDE.md)
sections 1.4, 3.1 and 4.

## Verify it

### Quick path: minutes, no certificates, no database

With Docker (Linux, macOS or Windows; nothing else to install), from a clone of this repository:

```sh
docker build -t italian-draughts-proof -f docker/Dockerfile .   # builds dama_verify, egdb_tool and sc5 from source
docker run --rm italian-draughts-proof selftest                  # rules digest, self-test, perft 6 = 36473
docker run --rm italian-draughts-proof example                   # small real proofs and 8 broken ones, both checkers
```

Or natively on Linux (CMake >= 3.21, g++ 13 or later):

```sh
SRC=. BUILD=../build sh tools/verification/build.sh
KIT=tools/verification BUILD=../build sh tools/verification/run_verifier.sh example
KIT=tools/verification SRC=. BUILD=../build sh tools/verification/run_second_checker.sh example
```

The example ([`tools/verification/example/`](tools/verification/example/)) holds tiny real closures that the checkers
must accept and broken variants (a missing reply, an illegal move, a corrupted byte, a false leaf, ...) that they must
reject, each for a stated reason ([`EXPECTED.txt`](tools/verification/example/EXPECTED.txt)). Four cases need the
2–8 piece part of the database and are skipped without it.

Then, optionally, download only the two principals and a few small certificate files (about 1.6 MB; the list is
printed by `python3 tools/verification/quick_check.py --suggest`) and check them against the manifest:

```sh
python3 tools/verification/quick_check.py <folder with the downloaded files>    # any OS, Python 3 only
```

What this quick path proves: the checkers build from source and behave as documented on known valid and invalid
proofs, and the files you downloaded are byte for byte the published ones and state exactly the claim (rules digest,
database identity, goal, initial position); a principal also fixes the complete list of the closure's files. What it
does **not** prove: that the closures are valid. That needs the full path. Details:
[`docs/QUICK_VERIFICATION.md`](docs/QUICK_VERIFICATION.md).

### Full path: hours, about 404 GB of certificates and 127 GB of database

1. Download the certificates (`white/`, `black/`) from the data location below, and the **WLD** database from Ed
   Gilbert's page (<http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm>), extracted into one folder of 192
   files ([`VERIFICATION_GUIDE.md`](docs/verification/VERIFICATION_GUIDE.md) 3.3).
2. Run, with the folders mounted read-only:

```sh
V="-v /path/white:/data/white:ro -v /path/black:/data/black:ro -v /path/db_2_10:/data/db:ro -v $PWD/logs:/work"
docker run --rm $V italian-draughts-proof integrity all     # rung 0: every byte against the manifests (sha256sum only)
docker run --rm $V italian-draughts-proof verify white      # rung 1: dama_verify, ~4 h, ~36 GiB of memory
docker run --rm $V italian-draughts-proof verify black      #         ~9 h
docker run --rm $V italian-draughts-proof second white      # rung 2: the independent second checker sc5
docker run --rm $V italian-draughts-proof second black
```

Each command ends with `INTEGRITY: PASS` or `RUN: PASS`; the expected output is in the guide. Without Docker, the
same scripts run natively on Linux: the commands are in [`docs/verification/README.md`](docs/verification/README.md). The guide goes further: writing your own checker from
[`CERTIFICATE_FORMAT.md`](docs/verification/CERTIFICATE_FORMAT.md) (rung 3), checking the rules (rung 4) and the
database premise (rung 5).

## Where the data is

- **Certificates:** Internet Archive, <https://archive.org/details/italian-draughts-proof-certificates>.
  **The upload started on 13 December 2026 and is in progress: until it ends, some files are not there yet.**
  The list of all 6,011 files with their sizes and record counts is in this repository: [`certificates/MANIFEST.tsv`](certificates/MANIFEST.tsv) (see
  [`certificates/README.md`](certificates/README.md)). Every file name is the file's own content digest, so each
  downloaded file can be checked on its own.
- **Endgame database:** not redistributed, here or anywhere by this project. Download it from its author, Ed Gilbert,
  and check it against [`SHA256SUMS.database`](tools/audit/3/results/db_2_10.SHA256SUMS) (192 files).
- How to download the certificates, whole or in part: [`docs/DATA_HOSTING.md`](docs/DATA_HOSTING.md).

## Credits

The endgame database, the Kingsrow engine and its opening book are the work of **Ed Gilbert**
(<http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm>); none of their files is in this repository, and
Kingsrow is neither modified nor redistributed. The positions of that database are the leaves of the proofs. The decompression and CRC tables of
the database format in the reader, and its test vectors, come from Gilbert's work, published in the `egdb_8x8` library
under the Boost Software License 1.0: see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). The capture rules are those of the Federazione Italiana Dama,
whose rulebook `docs/REGOLE.md` transcribes.

The proof searches, the certificate checks and the 2–8 piece scan were run on a shared computing cluster.

## Repository map

| Path | Content |
|---|---|
| `verify/`, `egdb_raw/`, `docs/REGOLE.md` | **trusted base**: the checker `dama_verify`, the raw database reader, the rules |
| `tools/audit/` | the five audits' programs and results, including the second checker `tools/audit/5/sc5.cpp` |
| `tools/verification/` | kit scripts (`build.sh`, `check_integrity.sh`, `run_verifier.sh`, `run_second_checker.sh`, `quick_check.py`), database manifest, example |
| `certificates/` | manifest of the 6,011 certificate files (the files themselves are hosted separately) |
| `docker/` | the verifier image |
| `core/`, `ref/` | a fast bitboard move generator (C++) and a slow reference one (Python), written independently of `verify/` |
| `egdb/`, `solver/`, `manager/`, `campagna/` | untrusted search side: fast database reader, df-pn solver, proof manager, campaign driver (with its cluster scripts) |
| `corpus/`, `scripts/`, `misure/`, `tools/` | certificate test corpus, differential tests, recorded measurements (including the 2–8 scan), development tools |
| `docs/` | all documents, with an [index](docs/README.md): the note, the verification guide, the design, the audits; `docs/worklog/` holds working notes that are not needed to verify the proof |

This repository is in English. The project was developed in Italian, and the two original texts whose exact bytes matter
are in [`docs/italian/`](docs/italian/README.md), with the command to check the rules digest recorded in the
certificates. Some Italian words also remain in names, in the file format and in the program output (`VALIDO` = valid,
`NON_PERDE` = does not lose, `scelta` = choice, ...): there is a
[glossary](docs/verification/VERIFICATION_GUIDE.md#6-glossary-italian--english), and
[the index](docs/README.md#italian-that-remains-and-why) says what remains and why.
The whole test suite (Linux or WSL, with CMake, Ninja, g++ and Python 3): `bash scripts/test_all.sh`.

This repository is a cleaned snapshot of a private development repository, without its history:
[`PUBLIC_SNAPSHOT.md`](PUBLIC_SNAPSHOT.md) says what was changed and how to check that the trusted base is
byte-identical.

## Use of AI coding assistants

The project was carried out with AI coding assistants under the author's direction: the code was written by AI agents,
with independent implementations written by agents that did not see each other's code
([`docs/DESIGN.md`](docs/DESIGN.md) 3.3, 4.2, 6). The result is therefore packaged so that it can be checked
without trusting how the code was written.

## License and citation

The project's own code and documents: MIT, see [`LICENSE`](LICENSE). The proof certificates (the data hosted outside
this repository and listed in [`certificates/`](certificates/)): Creative Commons Attribution 4.0 International
(CC BY 4.0), see [`LICENSE-DATA.md`](LICENSE-DATA.md). Third-party material:
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). To cite this work, use [`CITATION.cff`](CITATION.cff)
(GitHub's "Cite this repository" button). Author: Jacopo D'Abundo.
