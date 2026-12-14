# Quick verification (minutes, no 400 GB)

The full verification of the claim needs the two certificate closures (about 404 GB), the endgame database (about
127 GB) and hours of computing (`docs/verification/VERIFICATION_GUIDE.md` 3.3–3.5). This page describes what you can
check in minutes without them, and states exactly what each step proves and what it does not.

## Step 1: build the checkers and run the example (no download)

With Docker:

```sh
docker build -t italian-draughts-proof -f docker/Dockerfile .
docker run --rm italian-draughts-proof selftest
docker run --rm italian-draughts-proof example
```

or natively on Linux:

```sh
SRC=. BUILD=../build sh tools/verification/build.sh
KIT=tools/verification BUILD=../build sh tools/verification/run_verifier.sh example
KIT=tools/verification SRC=. BUILD=../build sh tools/verification/run_second_checker.sh example
```

`selftest` (also run by `build.sh`) checks that the rules digest compiled into `dama_verify` matches `docs/REGOLE.md`
(`8bfb2ad7…`, the digest every certificate declares) and runs the checker's self-test on its move generator and
certificate logic. It also computes perft 6 of the initial position with both checkers' move generators, obtaining
36,473, the value recorded in the guides (see `docs/PERFT_COMPARISON_GILBERT.md` for comparisons with other programs).

`example` runs `tools/verification/example/` (described in [`VERIFICATION_GUIDE.md`](verification/VERIFICATION_GUIDE.md) 2.10):

| case | expected answer |
|---|---|
| a miniature proof on an abstract graph, with a cycle (both sides) | `VALIDO` |
| a Black variant with one White reply left uncovered | `NON_VALIDO E_RISPOSTA_MANCANTE` |
| king against king, both sides, three files each | `VALIDO` |
| an eight-piece position whose leaves are in the 2–8 database (needs the 2–8 part; skipped without it) | `VALIDO` |
| asking for the wrong goal, or without the database | `NON_VALIDO` |
| eight broken variants: missing reply, illegal witness, wrong node kind, exit to the wrong file, one corrupted byte, records out of order, a leaf where a capture is compulsory, a false leaf (the last two need the 2–8 part) | `NON_VALIDO` with the stated error |

The second checker `sc5` is run on the valid king-against-king cases (and on the eight-piece ones with the 2–8
part).

**Proves:** the checkers build from these sources and behave as documented on small known-valid and known-invalid
proofs written in the same file formats as the real ones. **Does not prove** anything about the real closures.

To run the four skipped cases, download only the 2–8 piece part of the database (3.6 GiB of installer parts, 90 files and 4.6 GiB extracted) and
mount it: `docker run --rm -v /path/db_2_8:/data/db28:ro italian-draughts-proof example`, or set `DB28=` natively.

## Step 2: check a few real certificate files (about 1.6 MB of download)

Print a small download list (the two principals and the three smallest binary files of each side):

```sh
python3 tools/verification/quick_check.py --suggest
```

Download those files from the Internet Archive into one folder, keeping their names. The address of a file is
`https://archive.org/download/italian-draughts-proof-certificates/<white or black>/<file>` (item page:
<https://archive.org/details/italian-draughts-proof-certificates>). Then:

```sh
python3 tools/verification/quick_check.py <folder>
# or: docker run --rm -v <folder>:/data/quick:ro italian-draughts-proof quick
```

It needs only Python 3 (any OS). You can include any other files from the closures ([`DATA_HOSTING.md`](DATA_HOSTING.md) says how to get them); the run time grows with their size (every byte is hashed once).

For every file it checks the name, the size against [`certificates/MANIFEST.tsv`](../certificates/MANIFEST.tsv), and
the content digest (the name is the file's own SHA-256 digest, `certificates/README.md`). For a **principal**, the script also
checks that the file is one of the two published principals, that its header states the exact claim (`tipo NON_PERDE`,
`obiettivo W` or `B`, `radice` = the initial position, `regole` = the rules digest, `database kingsrow2 98caf23f…`),
that it has no comments, and that its `rif` lines name exactly the binary files listed for that side, one exit each.
For a **binary** file, it checks every header field that can be checked without the database (format, type, goal, rules
digest, database identity, offsets, length, no references), the header hash, the SHA-256 of every block of records,
the trailer, and the number of records.

**Proves:**

- the files you downloaded are byte for byte the published ones;
- each declares the claim (goal, rules, database identity, and, for the principals, the initial position);
- a principal fixes the complete list of its closure's files: if you trust the principal's digest (recorded in this
  repository, the note, and the scripts), you know exactly which 2,097 or 3,912 files the closure must contain.

**Does not prove** that the closures are valid proofs. Validity means that every move named is legal, every reply of the opponent is covered, every exit is covered by the
file it names, and every leaf agrees with the database, so that the goal player can stay inside the plan forever. Only a checker run on the whole closure with the database establishes that:
[`VERIFICATION_GUIDE.md`](verification/VERIFICATION_GUIDE.md) 3.4 (`dama_verify`) and 3.5 (`sc5`). No smaller part of the proof is published as a
self-contained sub-proof: the leaves of the files are database positions of up to 10 pieces, and the project has not
identified which files, if any, can be checked with the 2–8 piece part alone.

## Optional: decode one binary file strictly

With the build of step 1, `dama_verify converti <file.bin> <out.txt>` converts a binary certificate to the text form
with the same strict readers as the checker ([`CERTIFICATE_FORMAT.md`](verification/CERTIFICATE_FORMAT.md) 5.7): it rejects any malformed field, any record
out of order and any invalid position key, and prints the content digest. On the smallest files the output is a few
lines you can read. This checks the format of that file, but still not the proof.

## Then

The full path (rungs 0–2 of the guide) is in the top-level [`README.md`](../README.md) and in
[`VERIFICATION_GUIDE.md`](verification/VERIFICATION_GUIDE.md).
