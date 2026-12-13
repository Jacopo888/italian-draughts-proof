# Italian draughts is a draw: guide to the final certificates

> **Verifying independently from scratch?** Read `docs/verification/VERIFICATION_GUIDE.md` (in the data folder:
> `verification/VERIFICATION_GUIDE.md`) first: it is written for an outside verifier and comes with the kit described in
> section 2. This guide remains the operational record of how the final checks were run.

This guide is for a reader who has received the data folder and the repository of the project and wants to know
exactly what is claimed, under which premises, and how to re-run the verification on their own machine.

Throughout, `<data>` is the root of the data folder (the folder that contains `verification/`, `bianco/`, `nero/`,
`database/`), `<db>` is a folder holding the 192 files of the endgame database (the owner's copy is
`<data>/database/db_2_10/`; anyone else downloads the files from their author, `VERIFICATION_GUIDE.md` 3.3) and
`<repo>` is the clone of the repository (or the unpacked source snapshot `verification/source/dama-italiana-src.tar.gz`,
section 4.1). Keywords in `code` (`VALIDO`, `NON_PERDE`, `--richiesta`, …) are part of
the file formats and of the program output: they are Italian and are not translated. Section 8 is a glossary.

---

## 1. What this is

**The claim.** In Italian draughts, as defined below, the initial position is a **draw**: White has a strategy
that never loses, and Black has a strategy that never loses.

**The game.** The rules are those in `docs/REGOLE.md` (the project's transcription of the
FID Technical Regulations 2025, chapter 1.1; SHA-256 `8bfb2ad7…d88d73f` after replacing CR LF with LF). A position is
the placement of the pieces and the side to move, with no history and no counters. The side to move with no legal move
loses. There is no move limit; an infinite game is a draw (`docs/DESIGN.md` 2.1).

**The two theorems**, each established by one certificate checked by the project's independent verifier:

| | statement | principal certificate |
|---|---|---|
| G_White | from the initial position, White to move, White has a strategy that avoids defeat against every reply | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt` |
| G_Black | from the same position, Black has a strategy that avoids defeat against every reply | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt` |

Both hold, so the value of the initial position is a draw (`docs/DESIGN.md` 2.2).

**The premises.** The verifier accepted both certificates (`VALIDO`) and printed one premise for each:

```
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B
```

The certificates stop at positions in Ed Gilbert's Kingsrow Italian endgame database (2–10 pieces), using its label
"X does not lose" (X = the side whose theorem is being proved). The premise says that these labels are **coherent**:
the positions labelled "X does not lose" form a set that X can stay in forever (section 6 gives the exact meaning).
The premise was **verified** for every position with at most 8 pieces by a complete scan of the database (304 slices,
0 violations). For 9 and 10 pieces it is **declared, not verified**. Besides this premise, the result rests on the
correctness of the trusted base (section 7.2): the rules file, the move generator and certificate checker in
`verify/`, the database reader in `egdb_raw/`, and the compiler and machine that ran them.

**What is in the data folder.** The folder holds the verification kit `verification/`, the only part meant for outside
verifiers. It contains the two certificate closures (the principal certificate of each theorem and every certificate it
references, directly or indirectly), a clean snapshot of the sources, the SHA-256 list of the database files, and the
kit's documents and scripts. Alongside it are the owner's private backup and provenance files: a copy of the database,
the repository with its history as a git bundle, and the campaign states and logs. Section 2 lists them.

---

## 2. Folder layout

```
<data>/
  verification/                    the verification kit: the only part to hand to outside verifiers
    README.md, VERIFICATION_GUIDE.md, CERTIFICATE_FORMAT.md
                                   the kit's documents (docs/verification/ in the repository)
    source/dama-italiana-src.tar.gz
                                   clean snapshot of the sources (verifier, database reader,
                                   documents, audits), without the git history
    white/                         closure of G_White: 2 098 files, 134 805 448 012 bytes
                                   (was bianco/finale/)
    black/                         closure of G_Black: 3 913 files, 269 136 660 700 bytes
                                   (was nero/finale/)
    SHA256SUMS.database            SHA-256 of each of the 192 database files (section 4.3)
    example/                       small real closures and broken variants (no database files)
    tools/                         check_integrity.sh, build.sh, run_verifier.sh,
                                   run_second_checker.sh, database.manifest
                                   (tools/verification/ in the repository)
  database/db_2_10/                the owner's private copy of the Kingsrow Italian WLD database,
                                   2-10 pieces, 192 files, about 127 GB; not redistributed  [private]
  dama-italiana.bundle             the repository with its history, as one git bundle       [private]
  bianco/W/                        state of the White campaign: ledger, configuration, skeletons,
                                   proof pool, parallel job folders, final check log         [provenance]
  bianco/stato/                    campaign provenance                                      [provenance]
  bianco/indice-db/                image of the database index (indice.img) read by the solver
                                   (--indice-db), not by the verifier                       [provenance]
  bianco/C028-par-37174/           archive of the cluster trial 37174: composition of the fan
                                   C028 with the parallel second stage (docs/CAMPAIGN.md 21.3)  [provenance]
  nero/B_cpu05/, nero/B_cpu04/, nero/indice-db/
                                   states of the Black campaign on its two nodes (same kind as
                                   bianco/W/), and the solver's database index image        [provenance]
  cluster_work_2026-11-23.tar      the cluster work folder: sources as deployed, job logs,
                                   the 304 reports of the 2-8 coherence scan                [provenance]
  GUIDE.md, GUIDA.md               this guide (English; the Italian version is only in that folder)
  README.md, LEGGIMI.md            short description of the folder (English, Italian)
```

**Needed to verify:** `verification/` (the closures `white/` and `black/`, the source snapshot to build the verifier,
the database list and the scripts) and the 192 database files in a folder `<db>`. The endgame database is **not** part
of `verification/`: verifiers download it from its author (`VERIFICATION_GUIDE.md` 3.3) and check it against
`SHA256SUMS.database`. Everything outside `verification/` is the owner's private backup and provenance; the copy of the
database and the bundle with the history are not to be shared.

Each of `verification/white/` and `verification/black/` contains exactly the closure of one principal certificate and
nothing else:

- one **text** certificate, the principal, named `<content digest>.txt`;
- the referenced **binary** certificates, each named `<content digest>.bin` (White 2 097, Black 3 912).

The content digest is defined in `docs/CERTIFICATE_SPEC.md` 5.1: for a text file, the SHA-256 of its bytes after replacing
CR LF with LF; for a binary file, the last 32 bytes of the file, which are the SHA-256 of all the bytes before them.
So the name of a `.txt` file equals its `sha256sum`; the name of a `.bin` file does **not** equal its `sha256sum` (it
equals the hash of the file without its last 32 bytes). Section 4.3 shows how to check both.

**Provenance, not needed to verify.** The campaign states hold the ledger of each campaign (`registro.log`, one line
per event), its configuration, the skeleton files (`scheletri/<SHA-256>.txt`, the upper part of the proof from which
the principal was composed), `verifica_finale.log` (the log of the final check, quoted in 4.6) and per-attempt traces.
The ledger line that records each final check is:

```
11484 COMPOSIZIONE ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139 W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12 799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0 VALIDO 134805448012 b561e031
13302 COMPOSIZIONE b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12 b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068 VALIDO 269136660700 3a6cc72c
```

Fields: sequence number, `COMPOSIZIONE`, content digest of the principal, root, SHA-256 of the skeleton file,
verdict, bytes of the closure, CRC-32 of the line (`campagna/libcampagna/registro.py`). Nothing in the verification
depends on these files: they record how the certificates were produced.

---

## 3. Requirements

- **Operating system:** Linux on x86-64. The verifier reads its own executable through `/proc/self/exe` and the
  database reader uses POSIX `mmap`/`openat`. Used: Ubuntu 24.04 on the project's cluster nodes; for this guide the
  build and the small tests were also run under Ubuntu 26.04 in WSL 2. Other systems were not tried.
- **Tools:** `git`; CMake 3.21 or later (`egdb_raw/` requires 3.21); a C++20 compiler; Ninja; `sh`, `sed`,
  `sha256sum`, `find`, `awk`. Versions used: on the cluster g++ 13.3.0 (Ubuntu 13.3.0-6ubuntu2~24.04.1) and CMake
  3.28.3; for this guide g++ 15.2.0, CMake 4.2.3, Ninja 1.13.2. No external libraries.
- **Disk:** the data needed for verification is about 531 GB (database about 127 GB, that is 118 GiB; White closure 134.8 GB, Black
  closure 269.1 GB). The two checks can be run one at a time, each with the database and its own closure. The build
  needs well under 100 MB.
- **Memory and time** (measured on the project's cluster nodes, one core, data on the node's local disk):

  | final check | wall time | peak resident memory |
  |---|---|---|
  | G_White | 4 h 04 min (a repeat of the check); 16 045 s for the check inside the composition job | 32.2 GB |
  | G_Black | 31 740.7 s (8 h 49 min) for the check; 8 h 58 min 33 s for the whole composition job | 37 359 624 KiB as logged ≈ 35.6 GiB (38.3 GB) (`/usr/bin/time -v`, whole composition job) |

  Sources: `docs/CAMPAIGN.md` 32.3 and 34.5 for White (the same document, 31.7 and 32.3, also reports "about 145 GB
  of peak" for the composition job and leaves open what that figure measured); the job log of the Black check for
  Black (line `Maximum resident set size (kbytes): 37359624` of `/usr/bin/time -v`, reported as "37,359,624 kB" in
  `docs/CAMPAIGN.md` 43; the "kbytes" of `time` are KiB, so 37 359 624 KiB = 38 256 254 976 bytes). The verifier is single-threaded. Its block cache is 256 MiB by default (`--memoria`); the resident memory
  also includes the index of every certificate and the pages of the memory-mapped database files. The jobs had up to
  200 GB available; the minimum memory required was not measured.

---

## 4. Step by step

### 4.1 Integrity checks that need no build

Repository. The bundle is the owner's private copy of the repository with its history; an outside verifier instead uses
the source snapshot `verification/source/dama-italiana-src.tar.gz`, unpacked as `<repo>` and checked as in
`VERIFICATION_GUIDE.md` 3.3 ("Source"), and skips the git commands below. If you have the bundle, check and clone it:

```sh
sha256sum <data>/dama-italiana.bundle
git bundle list-heads <data>/dama-italiana.bundle
git clone <data>/dama-italiana.bundle <repo>        # add -b <branch> if the bundle has no HEAD
git -C <repo> fsck
git -C <repo> rev-parse HEAD:verify HEAD:egdb_raw HEAD:docs/REGOLE.md
```

The SHA-256 of the bundle file is written in `README.md` at the root of the data folder (the bundle contains this
guide, so its digest cannot be written here). The last command prints the git object ids of the
three source parts that make up the verifier; they must be

```
b48d83d2797493b4bff50c01999884dfb4ee4084     verify/
def6d7e25fb252b0ce84cc90558f6f395c9da9a1     egdb_raw/
ba06e20c200eb13dcd54722623e57485e879c6c6     docs/REGOLE.md
```

These ids are the same at every commit from `0d8bb7b` (14 November 2026, the last change to these paths) to the end of
the campaign, so any commit in that range gives the verifier sources that were used (section 5.2).

Closures. The principal certificates are text files without CR, so their name is their `sha256sum`:

```sh
sha256sum <data>/verification/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
sha256sum <data>/verification/black/b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt
for d in white black; do
  find <data>/verification/$d -maxdepth 1 -type f -printf '%s\n' | awk '{n++; s+=$1} END {print n, s}'
done
```

Expected: the two digests equal to the file names, then `2098 134805448012` and `3913 269136660700`. The kit's
`tools/verification/check_integrity.sh` (in the data folder `verification/tools/`) runs these checks and the file-name checks of section 4.3,
using `sha256sum` only (`VERIFICATION_GUIDE.md` 3.3).

**Why the principal digest is enough.** The principal lists every certificate it relies on as `rif <i>
sha256:<content digest> …`, and each binary certificate does the same for its own references. The verifier resolves a
reference by computing the content digest of each file in the package folder, not from its name; it then re-reads
every certificate of the closure in full and checks the SHA-256 of the header, of every 65 536-record block and of the
whole file (`E_CHECKSUM` on any difference). A missing file gives `E_RIF_MANCANTE`, an altered one `E_CHECKSUM`; both
are shown on a small example in 4.4. So if the principal has the published digest and the verifier says `VALIDO`, the
closure that was checked is the published one, byte for byte.

### 4.2 Build the verifier and the database tool

The cluster jobs built the verifier with exactly these commands (`campagna/cluster/componi_nero.sh`):

```sh
cmake -S <repo>/verify -B <build> -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build <build> --target dama_verify
```

The executable is `<build>/dama_verify`. The build embeds the SHA-256 of `<repo>/docs/REGOLE.md` (computed by a tool
built in the same step; `verify/CMakeLists.txt`). Leave `DAMA_ARCH` unset: the final checks used the compiler's
default target. The database tool is built the same way:

```sh
cmake -S <repo>/egdb_raw -B <build-egdb> -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build <build-egdb> --target egdb_tool
```

Optional tests of the verifier (without the database):

```sh
<build>/dama_verify selftest                     # prints "cert selftest: OK" and "selftest: OK", exit code 0
cmake --build <build> --target verify_cert_corpus verify_perft_check verify_kingsrow2_adapter
ctest --test-dir <build> -R "selftest|cert|perft_table|impronta|kingsrow2"
```

For this guide these commands were run on a clone of the repository taken from a git bundle (WSL 2, g++ 15.2):
`selftest` passed; of the 12 selected tests 11 passed and `kingsrow2_database` was reported as skipped, because it
needs the database (`DAMA_EGDB_DIR`). `cmake --build <build>` without `--target` builds all the test programs; `ctest`
without `-R` then runs the whole suite, including long tests that were not run for this guide.

### 4.3 Integrity checks with the built tools

Rules file. Both the digest embedded in your build and the digest of the file must match the one in the certificates:

```sh
<build>/dama_verify impronta-regole
sed 's/\r$//' <repo>/docs/REGOLE.md | sha256sum
head -7 <data>/verification/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
```

Expected: `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f` twice, then the header of the principal:

```
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12
regole 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f
database kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985
```

(the Black principal is the same with `obiettivo B`). Every binary certificate carries a rules digest and a database
identity in its header (offsets 32 and 96, `docs/CERTIFICATE_SPEC.md` 5.5.3). For every certificate of the closure the
verifier compares the rules digest with its own embedded digest (`E_REGOLE`) and, if a database is declared, the
declared database with the one it loaded (`E_DATABASE`). This is how the rules file is bound to the certificates: a verifier built from a different
`docs/REGOLE.md` rejects them.

Every file name of a closure (optional; it reads every byte, and the verifier does the same checks anyway):

```sh
cd <data>/verification/white       # then the same in <data>/verification/black
for f in *; do [ "$(<build>/dama_verify impronta "$f")" = "${f%.*}" ] || echo "DIFFERENT $f"; done
```

`dama_verify impronta` prints the content digest; for a binary file it first re-hashes the whole file and fails if the
last 32 bytes do not match. No output means every name is the content digest of its file. (For this guide, name
against digest was checked on the cluster copies for both principals and for one binary file of each closure; the loop
itself was run only on the example of 4.4, not on the 400 GB of closures.)

Database. Check the files against the CRC-32 table of the Kingsrow library compiled into `egdb_raw/`, decode every
compressed block, and print the identity:

```sh
<build-egdb>/egdb_tool verifica <db>
```

Expected (`misure/2026-11-13_db_2_10_verifica/verifica.txt` in the repository holds the full output of the project's
run): `pezzi caricati fino a 10, file 192`, `manifesto sha256 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`,
one `OK` line per file, `CRC: 192/192 uguali`, `decodifica: sotto-database compressi 3346, a valore unico 56,
posizioni 6701431043441, byte di codice 126138249158`, `VERIFICA OK`, exit code 0. On the cluster this took 18 min 44 s
with 123 GB of peak resident memory, mostly mapped file pages.

The database identity `98caf23f…` is the SHA-256 of a short text, the **manifest**, that `egdb_raw`
builds when it opens the folder (`egdb_raw/README.md`, "Manifest"; `egdb_raw/src/database.cpp`, `build_manifest`):

```
egdb_raw-manifest 1
kind kingsrow2
files 192
<file name> <size in bytes> <expected CRC-32, 8 hex digits>      one line per file, in the order of the DLL table
```

It covers the names, the sizes and the **expected** CRC-32 values (those of Kingsrow's library), not the bytes of the
files. To print it: `<build-egdb>/egdb_tool --pigra manifesto <db>` (the last line is `sha256 <identity>`).
What this means in practice: the verifier, which opens the database the same way, checks only that the folder has the
expected file set and sizes; `egdb_tool verifica` above checks the contents against CRC-32 values, which detect
corruption but are not a cryptographic digest.

The contents are fixed by a list of per-file SHA-256 digests: `SHA256SUMS.database` in the kit (data folder:
`verification/SHA256SUMS.database`), 192 lines in `sha256sum` format, one per database file. It is the list that audit
3 computed on the copies used by the scan and by the checkers (`docs/audit/AUDIT_3_DATABASE.md`, H2: identical on
both nodes); the SHA-256 of the list file itself is
`66b4d75eac2d5e19deedcf4abf5c4dbcc68db8a25e7ee4e86623357354ac2196`. To check a copy of the database against it, and the
manifest text against the identity `98caf23f…`, use the kit's `tools/verification/check_integrity.sh`:

```sh
KIT=<data>/verification DB=<db> sh <data>/verification/tools/check_integrity.sh database
```

which must end with `INTEGRITY: PASS` (`VERIFICATION_GUIDE.md` 3.3). (Note: `docs/CERTIFICATE_SPEC.md` 5.1 describes a manifest made of per-file SHA-256 values; the
implementation, which produced `98caf23f…`, is the one described here.)

### 4.4 A small example first

Before the long runs it is useful to see the verifier accept and reject something. The repository's test corpus has
certificates with a placeholder for the rules digest; run from the folder that contains `<repo>` (here called
`dama-italiana`) and `build`:

```sh
V=$PWD/build/dama_verify
mkdir -p esempio/pacchetto && cd esempio
R=$("$V" impronta-regole)
sed "s/@REGOLE@/$R/" ../dama-italiana/verify/tests/cert/dama/r3c2.txt > r3c2.txt
"$V" cert --richiesta NON_PERDE W W:WK14:B13 r3c2.txt; echo "exit code $?"
"$V" cert --richiesta NON_PERDE B W:WK14:B13 r3c2.txt; echo "exit code $?"
```

Real output (the `INFO verificatore` line is the SHA-256 of your executable and will differ):

```
VALIDO
INFO verificatore 47ac2442c27d977768ce569e8d3dc948c7f4c06b7810804c448e46dbfa82f26b
exit code 0
NON_VALIDO E_OBIETTIVO_ERRATO r3c2 - dichiarato W
exit code 1
```

The same proof split into a principal text certificate and one binary certificate in a package folder, like the real
closures:

```sh
cat > sotto.txt <<EOF
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice B:WK18:B13
regole $R
database nessuno
tutte B:WK18:B13
scelta W:WK18:B17 B:WK21:B17
tutte B:WK21:B17
fine
EOF
H=$("$V" converti sotto.txt sotto.bin); mv sotto.bin "pacchetto/$H.bin"
cat > principale.txt <<EOF
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice W:WK14:B13
regole $R
database nessuno
rif 1 sha256:$H NON_PERDE W B:WK18:B13
uscita B:WK18:B13 1
scelta W:WK14:B13 B:WK18:B13
fine
EOF
P=$("$V" impronta principale.txt); mv principale.txt "pacchetto/$P.txt"
"$V" cert --richiesta NON_PERDE W W:WK14:B13 --pacchetto pacchetto "pacchetto/$P.txt"; echo "exit code $?"
cp "pacchetto/$H.bin" copia.bin
printf '\001' | dd of="pacchetto/$H.bin" bs=1 seek=300 conv=notrunc status=none     # alter one byte
"$V" cert --richiesta NON_PERDE W W:WK14:B13 --pacchetto pacchetto "pacchetto/$P.txt"; echo "exit code $?"
mv copia.bin "pacchetto/$H.bin"; mv "pacchetto/$H.bin" .                            # restore, then remove
"$V" cert --richiesta NON_PERDE W W:WK14:B13 --pacchetto pacchetto "pacchetto/$P.txt"; echo "exit code $?"
mv "$H.bin" pacchetto/
```

Real output (`$H` = `cca9db83d479a6d3d48dd06fcca661ccafbb15e1cb3b906d3ba6733ddbe7b799`, `$P` =
`f2ff68a07d3a8ef8e9d28702710695c5bf5349c8ed4e2ab95fe11428deee46af`; both depend only on the text above and the rules
digest):

```
VALIDO
INFO verificatore 47ac2442c27d977768ce569e8d3dc948c7f4c06b7810804c448e46dbfa82f26b
exit code 0
NON_VALIDO E_CHECKSUM cca9db83d479a6d3d48dd06fcca661ccafbb15e1cb3b906d3ba6733ddbe7b799 - blocco 0 della sezione nodi
exit code 1
NON_VALIDO E_RIF_MANCANTE f2ff68a07d3a8ef8e9d28702710695c5bf5349c8ed4e2ab95fe11428deee46af - sha256:cca9db83d479a6d3d48dd06fcca661ccafbb15e1cb3b906d3ba6733ddbe7b799
exit code 1
```

Renaming `pacchetto/$H.bin` to any other name still gives `VALIDO`: names are not used.

### 4.5 Verify G_White and G_Black

These are the command lines of the two final checks (from `verifica_finale.log`) with the cluster paths replaced by
`<build>`, `<db>` and `<data>/verification/…`:

```sh
ROOT='W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'

<build>/dama_verify cert --richiesta NON_PERDE W "$ROOT" \
    --db kingsrow2 <db> \
    --pacchetto <data>/verification/white \
    <data>/verification/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
echo "exit code $?"

<build>/dama_verify cert --richiesta NON_PERDE B "$ROOT" \
    --db kingsrow2 <db> \
    --pacchetto <data>/verification/black \
    <data>/verification/black/b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt
echo "exit code $?"
```

The two are independent and can run one after the other or on two machines.

What each part means (`verify/src/cert_cli.cpp`, `docs/CERTIFICATE_SPEC.md` 7.3):

| part | meaning |
|---|---|
| `cert` | the certificate-checking subcommand of `dama_verify` |
| `--richiesta NON_PERDE W <root>` | the request: what must be proved. `NON_PERDE` = "does not lose" (the other type, `PERDE`, is not used here); `W` or `B` = the goal X, the player that does not lose; `<root>` = the position. The verifier checks that the principal declares exactly this type, goal and root (`E_TIPO_ERRATO`, `E_OBIETTIVO_ERRATO`, `E_RADICE_ERRATA`), so `VALIDO` is a statement about this request and nothing else |
| `W:W21,…,32:B1,…,12` | the initial position in the FEN of `docs/MOVE_GENERATOR_CLI.md` 1: side to move `W` (White), white pieces on squares 21–32, black pieces on 1–12, all men (a king would have a `K` before its square). `B` in a FEN is Black. It is quoted only for safety: it contains no shell-special character |
| `--db kingsrow2 <dir>` | open the folder as a Kingsrow WLD database (type `kingsrow2`) with the trusted reader `egdb_raw/`, levels up to 10 pieces, index files read on first use. Its identity (the manifest digest of 4.3) must equal the `database` line of every certificate |
| `--pacchetto <dir>` | the package: the folder whose regular files are used to resolve the `sha256:` references. Files of the folder that the principal does not reach are not checked |
| last argument | the principal certificate |
| `--memoria <MiB>` (not used) | size of the cache of certificate blocks; default 256 MiB. The final checks ran with the default. It changes memory use, not the result |

`--registro`, `--aperti` and `--fusione` exist in the specification but are not implemented in this verifier (they
exit with code 2, "non implementato"). The only mode is the complete check: every record in every certificate of the
closure is checked from scratch, and every successor is regenerated by the move generator of `verify/`.

### 4.6 Expected output

The logged output of the two final checks (`verifica_finale.log` in the campaign states; the `codice` line is the exit
code, appended by the campaign driver; the first line of the log, the command line, is omitted):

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
codice 0
```

```
VALIDO
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B
INFO verificatore 289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326
INFO generatore-produttore 27c698bc6faa05e19935e3acda2ec1b269e758d04cce15d804f65ee5e1c0e8f4
INFO generatore-produttore 2a40874bef9764e68e96a9c80015f52c809f1f1d0a92c892d02cd764861788d3
INFO generatore-produttore 40584232ae5272dfc751b051c2d2eeb0aa42f28bf493cae07d513029080f01cf
INFO generatore-produttore 8dd13d3c43eec9dee3f79a9751b415f75efcb66102c76508c3a504dce8e7f1f3
INFO generatore-produttore 91dba20bcda4c1966c306257b45aaf11157eebdcbb43d6113255506c48e81705
INFO generatore-produttore cc65f86ab0804c7325c08257dc4e30d11a0134c5d1da850a55c87a14a1231259
INFO generatore-produttore d51f39cef86e5db74cd0de1c318898a3bb10dfb8f6f41ee51ad0744207d0aeb6
codice 0
```

Your run should print the same lines, except `INFO verificatore`, which is the SHA-256 of your own executable.

| output | meaning |
|---|---|
| `VALIDO` (first line) and exit code 0 | success: the closure is jointly valid for the request (`docs/CERTIFICATE_SPEC.md` 4.3, J1–J5) |
| `PREMESSA COERENZA kingsrow2 <manifest> obiettivo <X>` | the result rests on the coherence of the database with this identity for goal X, because at least one record of the closure is a database leaf (`foglia`). One line, without repetitions, however many leaves there are (section 6) |
| `INFO verificatore <hex>` | SHA-256 of the running executable (read from `/proc/self/exe`). It identifies the binary; it is not checked against anything |
| `INFO generatore-produttore <hex>` | the producer identifiers found in the headers of the certificates (one line per distinct value). Informative only: the verifier uses its own move generator and does not trust the producer |
| `AVVISO …` | a warning (unused reference or exit). None was printed in the final checks |
| `NON_VALIDO <code> <certificate> <node> [<detail>]`, exit code 1 | the closure is not valid; the first violation in the order of `docs/CERTIFICATE_SPEC.md` 7.1. Codes in 7.2 |
| message `errore: …` on standard error, exit code 2 | wrong usage or unreadable file or database (for example a wrong `--db` folder) |
| `NON_VALIDO E_INTERNO …`, exit code 3 | internal error (memory, read error); never accompanied by `VALIDO` |

A run produces a verdict only when it ends with exit code 0 and first line `VALIDO`, or with exit code 1 and first line `NON_VALIDO` (other than
`E_INTERNO`). Anything else (killed process, exit code 2 or 3, empty output) is an interrupted run, not a verdict.

---

## 5. Digests to compare

### 5.1 Table

| item | value | where it comes from |
|---|---|---|
| G_White: content digest of the principal | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139` | ledger line `COMPOSIZIONE … VALIDO` and command line in `verifica_finale.log` (White state); equal to `sha256sum` of the file (checked on the cluster copy) |
| G_Black: content digest of the principal | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234` | same, Black state |
| G_White closure | 2 098 files (1 `.txt`, 2 097 `.bin`), 134 805 448 012 bytes | ledger line; file count and byte sum checked on the cluster copy |
| G_Black closure | 3 913 files (1 `.txt`, 3 912 `.bin`), 269 136 660 700 bytes | same |
| G_White skeleton (provenance) | `799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0` | ledger line; `sha256sum` of `scheletri/<same>.txt` in the White state |
| G_Black skeleton (provenance) | `b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068` | ledger line; `sha256sum` of `scheletri/<same>.txt` in the Black state |
| database identity (manifest) | `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985` | `database` line of the certificates; `PREMESSA` lines; `egdb_tool verifica` on the cluster copy (`misure/2026-11-13_db_2_10_verifica/`) |
| rules digest (`docs/REGOLE.md`, CR LF → LF) | `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f` | `regole` line of the certificates; recomputed from the repository for this guide |
| verifier build used for both checks | `289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326` | `INFO verificatore` in both logs; `sha256sum` of the executable in the Black check job |
| repository bundle | see `README.md` at the root of the data folder | `sha256sum` of the bundle before the upload |
| verifier sources (git object ids) | `verify/` `b48d83d2…`, `egdb_raw/` `def6d7e2…`, `docs/REGOLE.md` `ba06e20c…` (full values in 4.1) | `git rev-parse`; identical at every commit from `0d8bb7b` on |
| 2–8 scan: executable | `a59287d470ce85ab95dbfa1b2f55d457eb8faafda7a3e6e479662861c69d06ec` | `eseguibile` line of the 304 reports and of the summary |
| 2–8 scan: the 304 reports | `4b4e2e44fd17cd9ad3651f2cfc0c2490be61e113e221b43fc3fbdd64d3f80627` (SHA-256 of their concatenation in name order) | `misure/2026-11-14_scansione_2_8_completa/impronta_dei_304_rapporti.txt`; recomputed for this guide on the project's local copy |

The producer identifiers (`INFO generatore-produttore`) are listed in 4.6.

### 5.2 Which sources, and whether the verifier digest can be reproduced

The verifier is built from `verify/`, `egdb_raw/` and `docs/REGOLE.md` only (`verify/CMakeLists.txt`). The last
commit that changed any of them is `0d8bb7b` (14 November 2026); the git ids in 4.1 identify those sources at any
later commit, including the one in the bundle (if your clone prints them, you have the sources that were used). The
White executable was built in the campaign's build folder and the Black one from scratch in the job that ran the Black
check (`componi_nero.sh`, commands in 4.2), both with g++ 13.3.0 (Ubuntu 13.3.0-6ubuntu2~24.04.1), CMake 3.28.3,
Ninja, Release, no `DAMA_ARCH`; the two builds have the same SHA-256, `289fd71a…`.

The digest has been reproduced bit for bit from these sources, on the project's cluster nodes (Ubuntu 24.04), with
the commands of 4.2 (CMake, `-DCMAKE_BUILD_TYPE=Release`, no `DAMA_ARCH`, so the compiler's default target; the only
flags added by `verify/CMakeLists.txt` are C++20 and warnings) and g++ 13.3.0:

- by audit 2, which rebuilt the executable from `verify/`, `egdb_raw/` and `docs/` "with the same commands as
  `componi_nero.sh` (g++ 13.3.0, Ninja, Release)" and obtained `289fd71aeacfee28…`, identical
  (`docs/audit/AUDIT_2_CHECKER.md` 3);
- by the kit's `tools/verification/build.sh`, which runs the same two CMake commands (with Ninja when it is
  installed), in the cluster jobs 37795 and 37801 (g++ 13.3.0-6ubuntu2~24.04.1, CMake 3.28.3, Ninja;
  `VERIFICATION_GUIDE.md` 3.4 and 3.9).

The same digest can be expected only with the same compiler, standard library, linker and options; other toolchains
were not tried for it. A different compiler gives a different executable: the build made for this guide with g++
15.2 has SHA-256 `47ac2442…`. What the reader can reproduce with any toolchain is the **behaviour**: the same verdict and the same `PREMESSA` and `INFO generatore-produttore`
lines. As a check of that behaviour on real data, the g++ 15.2 build reproduced the summary of the 2–8 scan exactly
(section 6.2).

---

## 6. The database premise and the 2–8 scan

### 6.1 What the premise says

A certificate for goal X (`NON_PERDE`) may end a line of play at a **database leaf**: a record `foglia q` where the
side to move has moves, neither side has a capture (also with the turn passed to the other side), both sides have
pieces, the material is stored (at most 5 pieces per side) and the stored value is known (`docs/CERTIFICATE_SPEC.md` 3.3).
At such a leaf the verifier accepts the label "X does not lose" (X to move: win or draw; the other side to move: draw
or loss) and records the premise.

`PREMESSA COERENZA kingsrow2 98caf23f… obiettivo X` means: the set of database leaves labelled "X does not lose" is
closed in the sense of `docs/DESIGN.md` 2.2 and 2.5 — from each of them, if X is to move, X has a move to another such
leaf or to an excluded position from which X can reach such leaves; if the other side is to move, every move leads to
such leaves or to excluded positions handled in the same way. If this holds, X can stay in the union of the certificate
and these leaves forever, so X never loses. It does **not** require Kingsrow's labels to be true values, only coherent
(DESIGN 2.5).

### 6.2 What was verified: 2 to 8 pieces

The coherence scan (`dama_verify scansione`, specification `docs/COHERENCE_SCAN.md`, fast engine `docs/COHERENCE_SCAN_FAST.md`)
checks every valid leaf of a set of slices. Its reference engine uses the certificate checker's leaf predicate; the
run below used the fast engine, which reads the database through its own path (`FastReader`, from an older version of
`egdb_raw`) and tests captures and simple moves on bit masks. Its reads were compared exhaustively against the checker's
(yielding the same value on all 322 393 146 161 stored positions of 2 to 8 pieces), whereas its capture and move checks
were verified only by the project's test suite (every position with 1–5 pieces and 50 million random ones); see
`docs/verification/VERIFICATION_GUIDE.md` 3.8 and audit 3, B2. The scan was run on the full database (identity `98caf23f…`) for every slice from 2 to 8 pieces: 304
slices, 644 786 292 322 positions, 0 violations, 0 discrepancies, for both goals (`docs/COHERENCE_SCAN_RESULTS.md`, last
section). Because captures only remove pieces, the successors of a position with at most 8 pieces have at most 8
pieces, so this part is closed on its own.

The summary that discharges the premise up to 8 pieces is `misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`;
its last lines are

```
esito COMPLETA_FINO_A 8
SCARICATA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W pezzi_max 8
SCARICATA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B pezzi_max 8
```

**Recompute the summary from the 304 stored reports.** The reports (`fetta_<pieces>_<wm wk bm bk>.txt`, 1.4 MB in
all) are in `cluster_work_2026-11-23.tar`, part of the owner's provenance at the root of the data folder (outside
`verification/`), inside the scan folder of the complete database. On the cluster that folder was
`scan/campagna/db10`; the internal path in the archive was not inspected for this guide, but `tar -tf
cluster_work_2026-11-23.tar | grep 'fetta_2_0101'` finds it. Extract them into a folder `<reports>` that contains
only these 304 files, then:

```sh
(cd <reports> && LC_ALL=C ls | LC_ALL=C sort | xargs cat | sha256sum)       # 4b4e2e44…0627
<build>/dama_verify scansione riepilogo --uscita <reports> --pezzi 8 > riepilogo.txt; echo "exit code $?"
diff riepilogo.txt <repo>/misure/2026-11-14_scansione_2_8_completa/riepilogo.txt
```

Done for this guide on the project's local copy of the 304 reports with the g++ 15.2 build: digest `4b4e2e44…0627`,
exit code 0, output identical to the stored summary. The summary checks that every slice 2–8 is present, complete,
intact and made with the same tool, rules, database and executable, and adds up the counts; it does **not** recompute
the reports.

**Re-run the scan.** This recomputes the reports from the database. The project's run used the fast engine (the
default), full mode (no `--simmetria`), no R4 diagnostic (the default), 28 threads, on the cluster; the exact command
line is not in the repository. A command of the same kind (`docs/COHERENCE_SCAN_FAST.md` 12):

```sh
<build>/dama_verify scansione esegui --db kingsrow2 <db> --uscita <new> \
    --pezzi 2-8 --thread <t> --unita --memoria-tabelle <MiB>
<build>/dama_verify scansione riepilogo --uscita <new> --pezzi 8
```

Memory grows with the slice: the largest 8-piece slice (`2222`) peaked at 52 GiB with the fast engine on the cluster
(`docs/COHERENCE_SCAN_FAST.md` 11); `--unita` with `--memoria-tabelle` splits a slice into windows that fit a given
table budget (`docs/COHERENCE_SCAN_FAST.md` 5 and 12). The stored reports came from executable `a59287d4…` (sources of commit `0cc0683`, g++ 13.3,
`-DDAMA_ARCH=x86-64-v2`); new reports will carry your executable in the `eseguibile` line, so compare them with the
stored ones on every line except `eseguibile`, `database_ridotto`, `thread`, `secondi`, `espansioni_*` and `impronta`.
For this guide only the 2–4 piece slices were re-run (on the project's local copy of the 2–8 files, 4 threads): 41
reports, identical to the stored ones on all those lines, `esito COMPLETA_FINO_A 4`.

### 6.3 What remains declared: 9 and 10 pieces

The scan was not run at 9 and 10 pieces: there, zones of positions with pending captures form expansion graphs of
millions of nodes and the measured speed (about 11 000 positions per second per thread) makes a complete scan a
matter of months of cluster time (`docs/COHERENCE_SCAN_FAST.md` 11.1, 12; `docs/DESIGN.md` 8 quater). The owner of the
project decided not to verify the 9–10 piece labels; the premise stays declared, and the result is stated as "draw,
with the coherence of the database verified up to 8 pieces and assumed at 9 and 10".

How much the proofs rely on this premise, and the evidence gathered (`docs/LEAVES_9_10.md`; none of this is a proof):

- The White closure uses 148 173 700 distinct database leaves with 9 or 10 pieces (81 967 905 with 9, 66 205 795 with
  10; 275 422 763 records). The Black closure uses 262 176 358 distinct 9/10-piece leaves (figure from the project's
  count on the Black closure; `docs/LEAVES_9_10.md` documents the White count in detail).
- On a uniform sample of 400 White leaves (200 with 9 pieces, 200 with 10), the project's solver with **only the 2–8
  piece database** re-proved 396 ("White does not lose"), and every one of the 396 certificates is `VALIDO` with the
  2–8 database and contains no database leaf above 8 pieces. The other 4 (10-piece positions with kings on both sides,
  labelled draw) were not closed within 600 s. No result contradicted a label (0 `PERDE`).
- A design for verifying exactly the 9/10-piece leaves used is in `docs/DESIGN_DB_9_10_VERIFICATION.md`: not
  implemented, not reviewed, set aside.

---

## 7. What the result means and does not mean

### 7.1 Statement

Let the game be Italian draughts with the rules of `docs/REGOLE.md` (SHA-256 `8bfb2ad7…`), no move limit, infinite
games drawn. Assume:

- (P1) the labels "White does not lose" and "Black does not lose" of the Kingsrow database with identity `98caf23f…`
  are coherent at 9 and 10 pieces (at 2–8 pieces this is verified, section 6.2);
- (P2) the trusted base listed in 7.2 is correct.

Then from the initial position White (to move) has a strategy that never loses, and Black has a strategy that never
loses; the initial position is a draw.

Every position that appears as a record in a `NON_PERDE` certificate for goal X is, under the same premises, one from
which X does not lose (`docs/CERTIFICATE_SPEC.md` 2.4): the certificates prove more than the root, but they are not a table
of values.

### 7.2 Trusted base

From `docs/DESIGN.md` 2.4, as it applies to this result:

1. `docs/REGOLE.md` — the definition of the game, and its fidelity to the FID regulations;
2. the move generator of `verify/`, used for every semantic check (the successors of every record, the leaf
   predicate, the coherence scan);
3. the raw database reader `egdb_raw/`: from position to stored value, material coverage, stored side to move; it
   contains no move generation; its CRC-32 table and its reading of Kingsrow's file format;
4. the certificate checker in `verify/` (formats, closure, local conditions, SHA-256);
5. the coherence scan code in `verify/` and its executable `a59287d4…` (built from commit `0cc0683`, a different
   commit from the verifier: `egdb_raw/` changed in between, `docs/worklog/DATABASE_OPENING_REVIEW.md` reviews the change);
6. the compilers, standard libraries, operating systems and hardware that built and ran these programs. The Black
   final check ran once; the White one ran twice (`docs/CAMPAIGN.md` 32.3), both times with the same executable.

Outside the trusted base: the search programs, the campaign driver, the opening book, the skeletons, `core/`, and the
producers of the certificates. An error there can make the search fail; it cannot make a certificate pass.

What supports the trusted base (`README.md`, `docs/PERFT_COMPARISON_GILBERT.md`, `docs/SOURCE_COMPARISON_GILBERT.md`):
three move generators written independently from `docs/REGOLE.md` (`core/`, `verify/`, `ref/`) and compared on
random positions; perft counts compared with Ed Gilbert's program, whose output also agrees with the project's interpretation on
the one capture-priority point where readings differ (`docs/COHERENCE_SCAN_RESULTS.md`, "R4"; how that output
was obtained is not recorded: audit 1, B1, and `VERIFICATION_GUIDE.md` 3.7); a second certificate checker written
independently in Python (`ref/certificati.py`), compared with `verify/` by `scripts/confronta_cert.py` on the test
corpus, random graphs and real positions (`docs/CERTIFICATE_SPEC.md` 8 and 9.4). The Python checker was not run on the final
closures.

### 7.3 What is not claimed

- **Not a strong solution.** Nothing is claimed about positions that do not appear in the certificates.
- **Not a claim that Kingsrow's database is correct.** Only coherence of the "does not lose" labels is used; at 9 and 10
  pieces even that is assumed, not verified.
- **Not a statement under premises other than those printed.** If P1 failed for some 9/10-piece leaf used by a
  certificate, that certificate would prove nothing until that leaf is otherwise supported.
- **The federation draw rules are not part of the model.** `docs/DESIGN.md` 1 defines the game "with no move limits,
  with infinite games considered draws" and says: "This is a definition, not a claim that the federation rules on
  repetition and move counting are irrelevant." It then argues that a draw proved in this model also holds under the
  complete federation rules, because two non-losing strategies remain non-losing if one only adds conditions that end the
  game as a draw. `docs/REGOLE.md` 6.2 lists those conditions (agreement, third repetition of a position, the count of
  40 king moves per player); each of them ends the game as a draw. This argument is in the design document; no
  software checks it.
- **Not a statement about other rule sets** (Kingsrow's own, older FID versions, other draughts variants). A
  verifier built from a different rules file rejects the certificates (`E_REGOLE`).

---

## 8. Glossary (Italian → English)

These words appear in file names, file formats, commands and output. They are part of the formats and are not
translated in the files.

| Italian | English | where |
|---|---|---|
| `bianco`, `nero` | White, Black | folder names |
| `W`, `B` | White, Black | FEN side to move and piece lists, goal letter (`B` is Black) |
| `pedina`, `dama` | man, king (`dama` is also the game) | rules |
| `finale` | final (`verifica_finale.log`; in the campaign states, the folder with the closure, now `verification/white/` and `verification/black/`) | folders, logs |
| `cert` | check a certificate | `dama_verify` subcommand |
| `--richiesta <type> <goal> <root>` | request: type, goal, root | `cert` option |
| `--pacchetto <folder>` | package (folder) | `cert` option |
| `--db kingsrow2 <folder>` | database of type Kingsrow WLD v2 | `cert`, `scansione` option |
| `--memoria <MiB>` | memory (block cache) | `cert` option |
| `impronta`, `impronta-regole` | digest (content digest of a file), rules digest | `dama_verify` subcommands |
| `converti` | convert (text ↔ binary) | `dama_verify` subcommand |
| `NON_PERDE`, `PERDE`, `IGNOTO` | does not lose, loses, unknown | certificate type, output |
| `obiettivo` | goal (the player X whose claim is proved) | certificate header, `PREMESSA` |
| `VALIDO`, `NON_VALIDO` | valid, not valid | output |
| `PREMESSA COERENZA` | coherence premise | output |
| `SCARICATA COERENZA … pezzi_max N` | coherence (premise) discharged up to N pieces | scan summary |
| `INFO verificatore` | information: checker (its build) | output |
| `INFO generatore-produttore` | information: producer's generator | output |
| `AVVISO` | warning | output |
| `errore` | error (usage error, on standard error) | output |
| `codice` | (exit) code | `verifica_finale.log` |
| `E_CHECKSUM`, `E_RIF_MANCANTE`, `E_REGOLE`, `E_DATABASE`, `E_OBIETTIVO_ERRATO`, `E_FOGLIA_FALSA`, `E_RISPOSTA_MANCANTE`, `E_INTERNO`, … | checksum, missing reference, rules, database, wrong goal, false leaf, missing reply, internal, … | error codes, `docs/CERTIFICATE_SPEC.md` 7.2 |
| `CERTIFICATO 1` … `fine` | certificate (format version 1) … end | text certificate |
| `istanza dama` | instance: draughts | text certificate |
| `tipo`, `radice`, `regole`, `database nessuno`, `nome` | type, root, rules, database none, name | certificate header |
| `rif` | reference (to another certificate, by `sha256:` digest) | certificate |
| `uscita` | exit: a node covered by a referenced certificate | certificate |
| `scelta` | choice: X to move, the record names the move (witness) | certificate record |
| `tutte` | all: the other side to move, every move must be covered | certificate record |
| `foglia` | leaf: the database (or "no moves") decides | certificate record |
| `rango` | rank (only in `PERDE` certificates) | certificate record |
| `DAMACERT`, `FINECERT` | magic at the start and in the trailer of a binary certificate | binary format |
| `chiusura` | closure: the principal and everything it references | docs, output |
| `COMPOSIZIONE` | composition: the ledger line of the final check | `registro.log` |
| `scheletro`, `scheletri/` | skeleton(s): the upper part of the proof | campaign state |
| `registro.log`, `verifica_finale.log` | ledger, final check log | campaign state |
| `stato` | state (of a campaign) | folders |
| `scansione esegui`, `scansione riepilogo` | scan: run, summary | `dama_verify` subcommands |
| `--uscita <folder>` | output folder (of the scan; unrelated to `uscita` in certificates) | `scansione` option |
| `--pezzi`, `--thread`, `--unita`, `--memoria-tabelle` | pieces, threads, units, table memory | `scansione` options |
| `fetta` | slice (one material: white men, white kings, black men, black kings) | scan reports |
| `esito COMPLETA_FINO_A N` | outcome: complete up to N pieces | scan summary |
| `violazioni`, `discordanze`, `foglie`, `posizioni`, `etichette_non_perde` | violations, discrepancies, leaves, positions, "does not lose" labels | scan reports |
| `eseguibile`, `database_ridotto` | executable, restricted database | scan reports |
| `verifica`, `manifesto`, `--pigra` | check, manifest, lazy (open on first use) | `egdb_tool` |
| `CRC: 192/192 uguali`, `atteso`, `VERIFICA OK` / `VERIFICA FALLITA` | CRC equal, expected, check passed / failed | `egdb_tool verifica` |

---

## 9. Where to read more

All paths are in the repository; [`docs/README.md`](README.md) is the complete index. In the source snapshot and the
history bundle of 23 November 2026 the same documents have Italian names (the index has the list of old and new names).

| document | content |
|---|---|
| `docs/DESIGN.md` | goal, definition of the game (2.1), what is proved (2.2), trusted base (2.4), database requirements (2.5), decisions on 9–10 pieces (8 quater) |
| `docs/REGOLE.md` | the rules (normative, in Italian; the digest in the certificates is of this file); English translation in `docs/RULES.md` |
| `docs/CERTIFICATE_SPEC.md` | certificate semantics, composition, formats, error codes, command line (7.3), test corpus |
| `docs/MOVE_GENERATOR_CLI.md` | FEN and command line of the move generators |
| `verify/README.md`, `egdb_raw/README.md` | the verifier and the database reader: files, build, tests, manifest |
| `docs/COHERENCE_SCAN.md`, `docs/COHERENCE_SCAN_FAST.md`, `docs/COHERENCE_SCAN_RESULTS.md` | the coherence scan, its fast engine, its results |
| `docs/EGDB_FORMAT.md`, `docs/worklog/DATABASE_OPENING.md`, `docs/worklog/DATABASE_OPENING_REVIEW.md`, `docs/worklog/FAST_EGDB_READER.md` | Kingsrow's file format, opening the database on first use and its review, the fast reader |
| `docs/PERFT_COMPARISON_GILBERT.md`, `docs/SOURCE_COMPARISON_GILBERT.md` | comparisons with Ed Gilbert's perft and sources |
| `docs/LEAVES_9_10.md` | the 9/10-piece leaves used by the proofs, the sample, the solver on the sample |
| `docs/DESIGN_DB_9_10_VERIFICATION.md` | a design (not implemented) for verifying the 9/10-piece leaves |
| `docs/CAMPAIGN.md` | the campaign that produced the certificates |
| `misure/2026-11-13_db_2_10_verifica/`, `misure/2026-11-14_scansione_2_8_completa/` | database check output; scan summary and report digest |
| `README.md`, `scripts/test_all.sh`, `scripts/confronta.py` | repository overview; all tests; comparison of the three move generators |
