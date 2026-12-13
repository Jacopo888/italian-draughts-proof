# Italian draughts is a draw: independent verification kit

**Claim.** In Italian draughts, played by the rules of the Italian draughts federation (transcribed in
`docs/REGOLE.md` of the source), with no move limit and infinite games counted as draws, the initial position is a
**draw**: White has a strategy that never loses, and Black has a strategy that never loses. Each of the two statements
is a machine-checkable certificate. The proofs end at positions with at most 10 pieces whose values are read from
**Ed Gilbert's Kingsrow Italian endgame database**; the result assumes that the database's "does not lose" labels are
coherent. This was verified by a complete scan for 2 to 8 pieces and is assumed, not verified, for 9 and 10 pieces.

**Credit.** The endgame database and the Kingsrow engine are the work of Ed Gilbert
(`http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm`). This kit redistributes neither: you download the
database from its author and the kit tells you how to check that your copy is the one the proofs used.

## What is in this folder

```
README.md                  this page
VERIFICATION_GUIDE.md      the complete guide: the claim, how the proof works, six rungs of verification
CERTIFICATE_FORMAT.md      the certificate files, specified precisely enough to write a checker from scratch
source/                    dama-italiana-src.tar.gz: the project's sources (checker, database reader, documents, audits)
white/                     "White does not lose": 2,098 files, 134,805,448,012 bytes (principal ae19e320….txt)
black/                     "Black does not lose": 3,913 files, 269,136,660,700 bytes (principal b5f14a94….txt)
SHA256SUMS.database        SHA-256 of each of the 192 database files the proofs used
example/                   tiny real closures and broken variants that check in seconds (140 KB, no database files)
tools/                     check_integrity.sh, build.sh, run_verifier.sh, run_second_checker.sh, database.manifest
```

Where these parts are: `white/` and `black/` are on the Internet Archive
(<https://archive.org/details/italian-draughts-proof-certificates>, see [`docs/DATA_HOSTING.md`](../DATA_HOSTING.md));
everything else is in this repository, and a clone of it takes the place of `source/`. From a clone, this command puts
the folder together with links, copying nothing:

```sh
sh tools/verification/make_kit.sh <kit folder> <white folder> <black folder>
```

## What you need

- From this kit: everything above (about 404 GB, almost all in `white/` and `black/`). For the first steps only the
  documents, `source/`, `example/` and `tools/` are needed (a few MB).
- From the author's page: the Kingsrow Italian **WLD** database, parts "2 through 8 pieces", "9-piece", "10-piece part
  1 of 2" and "part 2 of 2" (about 127 GB once extracted, 192 files). `VERIFICATION_GUIDE.md` 3.3 says how to extract
  them into one folder and check them against `SHA256SUMS.database`. The small example needs only the 2–8 part.
- A Linux machine with CMake, a C++20 compiler and POSIX tools. The project's checker is single-threaded and needed
  about 4 hours (White) and 9 hours (Black), with up to about 36 GiB of memory; the second checker needs minutes on
  28 cores.

## Where to go next

1. Read `VERIFICATION_GUIDE.md` sections 1 and 2 (the claim and how the proof is built).
2. Set the paths, then run rungs 0, 1 and 2:

   ```sh
   export KIT=<kit folder> DB=<database folder> SRC=<sources: the clone> BUILD=<empty build folder>
   sh $KIT/tools/check_integrity.sh all             # rung 0: no build needed
   sh $KIT/tools/build.sh                           # builds both checkers
   sh $KIT/tools/run_verifier.sh example            # rung 1: seconds, then the real closures
   sh $KIT/tools/run_verifier.sh white
   sh $KIT/tools/run_verifier.sh black
   sh $KIT/tools/run_second_checker.sh white        # rung 2
   sh $KIT/tools/run_second_checker.sh black
   ```

3. The details of these runs and rungs 3–5: the second checker, your own checker, the rules, the database: `VERIFICATION_GUIDE.md` section 3.

Known limits and the findings of five adversarial audits are in `VERIFICATION_GUIDE.md` section 4.
