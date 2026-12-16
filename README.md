# Italian draughts is a draw: a machine-checkable weak solution

[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25159885-blue)](https://doi.org/10.5281/zenodo.25159885)

<p align="center">
  <img src="docs/images/white-strategy.gif" width="660" alt="White opens with 23–19. The tree branches into all seven legal replies for Black, then White chooses one move on each branch.">
  <br>
  <em>One move for White (gold), every legal reply for Black (blue).</em><br>
  <small>The moves illustrate the <a href="#what-the-proof-is">proof structure</a> and were chosen independently of the certificate.</small>
</p>

Italian draughts is a draw under perfect play. From the initial position, both White and Black have a strategy that
never loses, so the game is weakly solved. Each half of this claim is proved by a machine-checkable certificate, and
both certificates are accepted by a checker separate from the solver, subject to one stated premise about Ed Gilbert's
endgame database (below).

Status: version 1.0.0 (13 December 2026). **Nobody outside the project has independently verified the result yet**; this repository
exists so that you can repeat the checks.

## In plain words

Italian draughts is the version of checkers played in Italy: an 8×8 board, 12 men each, kings that move one square at a
time, and strict rules on which capture is compulsory. If neither player makes a mistake, nobody wins; each side can
always avoid losing.

This is not an estimate from playing many games. For each colour, a computer built a complete plan ("in this position,
play this move") covering every position the opponent can force. A player who follows the plan never loses. The two
plans are very large (6,011 files, 404 GB), so a separate small program reads them record by record and checks that
every move is legal and no reply of the opponent is missing. When 10 pieces or fewer remain, the plans stop and rely on
the endgame tables computed by Ed Gilbert. We verified the required property of those tables up to 8 pieces, and assume
it for 9 and 10 pieces.

## Start here

| you want to | time | go to |
|---|---|---|
| **understand** the result and its limits | 20 minutes | the technical note: [PDF](docs/note/italian-draughts-is-a-draw.pdf), [Markdown](docs/note/italian-draughts-is-a-draw.md) |
| **try** the checker on small real proofs, and on broken ones it must reject | minutes, no large download | [Quick path](#quick-path-minutes-no-certificates-no-database) |
| **verify everything** yourself | hours, about 530 GB of disk, a machine with 40 GB of memory | [Full path](#full-path-hours-about-404-gb-of-certificates-and-127-gb-of-database) |
| **look for errors** | as long as you like | [what is assumed](#what-is-assumed), the [audits](docs/audit/), the [certificate format](docs/verification/CERTIFICATE_FORMAT.md) to write your own checker |
| find any other document | | [documentation index](docs/README.md) |

## The claim, exactly

The movement and capture rules are those of the Federazione Italiana Dama, as transcribed in
[`docs/RULES.md`](docs/RULES.md) (the normative text is the Italian original, [`docs/REGOLE.md`](docs/REGOLE.md)).
There is no move limit, and a game that never ends counts as a draw. Each proof is a *closure*: a set of certificate files, one of which, the
*principal*, contains the initial position and refers to all the others. From the initial position with White to move:

- **"White does not lose"** is proved by a closure of 2,098 certificate files (134,805,448,012 bytes,
  4,212,569,887 records), principal `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt`;
- **"Black does not lose"** is proved by a closure of 3,913 files (269,136,660,700 bytes, 8,410,324,036 records),
  principal `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt`.

Together they show that the initial position is a draw. This is not a strong solution: nothing is claimed about
positions outside the certificates. Since the federation's extra draw rules can only end a game as a draw, the result also holds
under the complete federation rules (argued in [`docs/DESIGN.md`](docs/DESIGN.md) 1, not machine-checked).

## What the proof is

A certificate writes out a strategy for one side position by position. Where that side moves, it names one move
(`scelta`); where the opponent moves, it covers every reply (`tutte`). It stops at leaves (`foglia`), whose value is
read from the endgame database, or at exits that point by SHA-256 digest to other certificate files. The thousands of
files in a closure combine into one proof whose fingerprint is the digest of its principal file. Cycles are allowed (a
game that never ends is a draw, which is enough for "does not lose").

The checkers are small and separate from the code that searched for the proofs:

- **`dama_verify`** ([`verify/`](verify/)): the project's checker, single-threaded, with its own move generator
  written from `docs/REGOLE.md` alone and its own database reader ([`egdb_raw/`](egdb_raw/), no move generation). It
  accepted both closures record by record (about 4 h for White and 9 h for Black, up to about 36 GiB of memory).
- **`sc5`** ([`tools/audit/5/sc5.cpp`](tools/audit/5/sc5.cpp)): a second checker written independently during an
  adversarial audit, sharing only the database reader with `dama_verify`. It also accepted both closures, with no
  disagreement (minutes on 28 cores). Section 9 of the
  [technical note](docs/note/italian-draughts-is-a-draw.md#9-how-the-code-was-written) says how the code was written and
  how the two checkers were kept independent.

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

This quick path proves that the checkers build from source and behave as documented on known valid and invalid proofs,
and that the downloaded files match the published ones byte for byte and state the exact claim (rules digest, database
identity, goal, initial position); a principal also fixes the complete list of files in its closure. It does **not**
prove that the closures are valid; that requires the full path (see
[`docs/QUICK_VERIFICATION.md`](docs/QUICK_VERIFICATION.md)).

### Full path: hours, about 404 GB of certificates and 127 GB of database

1. Download the certificates and extract them into `white/` and `black/` ([`docs/DATA_HOSTING.md`](docs/DATA_HOSTING.md)), and the **WLD** database from Ed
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

Each command ends with `INTEGRITY: PASS` or `RUN: PASS`; the expected output is in the guide. Without Docker, the same scripts run natively on Linux (commands are in
[`docs/verification/README.md`](docs/verification/README.md)). The guide also covers writing your own checker from
[`CERTIFICATE_FORMAT.md`](docs/verification/CERTIFICATE_FORMAT.md) (rung 3), checking the rules (rung 4), and checking
the database premise (rung 5).

## Where the data is

- **Certificates:** Internet Archive, <https://archive.org/details/italian-draughts-proof-certificates>.
  All 6,011 files are there, packed in 104 tar archives (folder `tar/`).
  The list of all 6,011 files with their sizes and record counts is in this repository: [`certificates/MANIFEST.tsv`](certificates/MANIFEST.tsv) (see
  [`certificates/README.md`](certificates/README.md)). Every file name is the file's own content digest, so each
  downloaded file can be checked on its own.
- **Endgame database:** not redistributed by this project, here or elsewhere. Download it from its author, Ed Gilbert,
  and check it against [`SHA256SUMS.database`](tools/audit/3/results/db_2_10.SHA256SUMS) (192 files).
- How to download the certificates, whole or in part: [`docs/DATA_HOSTING.md`](docs/DATA_HOSTING.md).

## Credits

The endgame database, the Kingsrow engine and its opening book are the work of **Ed Gilbert**
(<http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm>); none of their files is in this repository, and
Kingsrow is neither modified nor redistributed. Positions from that database form the leaves of the proofs. The database reader's decompression and CRC tables, along
with its test vectors, come from Gilbert's work, published in the `egdb_8x8` library under the Boost Software License
1.0 (see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)). The capture rules are those of the Federazione Italiana Dama,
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
The full test suite (Linux or WSL, with CMake, Ninja, g++ and Python 3) can be run with `bash scripts/test_all.sh`.

This repository is a cleaned snapshot of a private development repository, without its history:
[`PUBLIC_SNAPSHOT.md`](PUBLIC_SNAPSHOT.md) says what was changed and how to check that the trusted base is
byte-identical.

## License and citation

The project's own code and documents are licensed under MIT (see [`LICENSE`](LICENSE)). The proof certificates
hosted outside this repository and listed in [`certificates/`](certificates/) are under Creative Commons Attribution
4.0 International (CC BY 4.0; see [`LICENSE-DATA.md`](LICENSE-DATA.md)). For third-party material, see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). To cite this work, use [`CITATION.cff`](CITATION.cff) (or
GitHub's "Cite this repository" button) and the DOI [10.5281/zenodo.25159885](https://doi.org/10.5281/zenodo.25159885),
which always leads to the latest archived version; version 1.0.0 is [10.5281/zenodo.25159886](https://doi.org/10.5281/zenodo.25159886). Author: Jacopo D'Abundo.
