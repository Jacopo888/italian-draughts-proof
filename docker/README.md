# Verifier image

`docker/Dockerfile` builds the three programs of the verification kit from the sources of this repository, on a
pinned Ubuntu 24.04 base image (dated tag and digest in the Dockerfile), with `tools/verification/build.sh`:

| program | what | built from |
|---|---|---|
| `dama_verify` | the project's checker (rungs 1, 4, 5 of the guide) | `verify/`, `egdb_raw/`, `docs/REGOLE.md` |
| `egdb_tool` | the database tool (rungs 0, 5) | `egdb_raw/` |
| `sc5` | the independent second checker of audit 5 (rung 2) | `tools/audit/5/sc5.cpp`, `egdb_raw/` |

**The image contains neither the endgame database nor any certificates.** You download them yourself (the database only
from its author, Ed Gilbert: `docs/verification/VERIFICATION_GUIDE.md` 3.3) and mount them as volumes. `.dockerignore`
excludes everything from the build context except the sources above and the kit's scripts and lists, so a database or
certificate folder placed inside the clone can never end up in the image.

## Build

From the root of a clone:

```sh
docker build -t italian-draughts-proof -f docker/Dockerfile .
```

The build takes a few minutes. To print the SHA-256 digests of the executables, run
`docker run --rm italian-draughts-proof sums`. They differ from the project's (`docs/GUIDE.md`) because the compiler
and libraries differ; this does not matter, because what is checked is the source
(`git rev-parse HEAD:verify HEAD:egdb_raw HEAD:docs/REGOLE.md`) and the program's behaviour.

## Volumes

| path in the container | what to mount (read-only, `:ro`) |
|---|---|
| `/data/white` | the folder `white/` of the certificates (2,098 files, 134.8 GB) |
| `/data/black` | the folder `black/` (3,913 files, 269.1 GB) |
| `/data/db` | the database folder: the 192 files of the Kingsrow Italian WLD database, 2–10 pieces (about 127 GB) |
| `/data/db28` | optional: a folder with only the 90 files of 2–8 pieces, for the 4 example cases that need them |
| `/data/quick` | a folder of downloaded certificate files, for `quick` |
| `/work` | the working directory for the commands: `run_verifier.sh` and `run_second_checker.sh` write their logs here; mount a folder (read-write) to keep them |

## Commands

```sh
docker run --rm italian-draughts-proof help
docker run --rm italian-draughts-proof selftest                    # seconds
docker run --rm italian-draughts-proof example                     # seconds
docker run --rm -v /path/db_2_8:/data/db28:ro italian-draughts-proof example     # + the 4 cases with the 2-8 database
docker run --rm -v /path/few_files:/data/quick:ro italian-draughts-proof quick   # docs/QUICK_VERIFICATION.md

V="-v /path/white:/data/white:ro -v /path/black:/data/black:ro -v /path/db_2_10:/data/db:ro -v $PWD/logs:/work"
docker run --rm $V italian-draughts-proof integrity all            # rung 0 (JOBS=<n> with -e to set parallel hashing)
docker run --rm $V italian-draughts-proof verify white             # rung 1, single-threaded, ~4 h
docker run --rm $V italian-draughts-proof verify black             # ~9 h
docker run --rm $V italian-draughts-proof second white             # rung 2, all cores
docker run --rm $V italian-draughts-proof second black
docker run --rm -it $V italian-draughts-proof shell                # the kit is in /opt/dama/kit, the sources in /opt/dama/src
```

The commands call the kit's scripts unchanged (`tools/verification/check_integrity.sh`, `run_verifier.sh`,
`run_second_checker.sh`, `quick_check.py`); their output and the meaning of each line are explained in
`VERIFICATION_GUIDE.md` 3.3–3.5. Each ends with `INTEGRITY: PASS` or `RUN: PASS` (exit code 0) on success.

## Resources and platforms

- **Memory.** `verify` needs up to about 36 GiB (peaks in the project's runs: White 32.2 GB, Black 35.6 GiB = 38.3 GB). On Docker
  Desktop (Windows, macOS) the containers run in a virtual machine whose memory is capped (Settings, Resources; on
  Windows with the WSL 2 backend, `memory=` in `%UserProfile%\.wslconfig`); raise the limit before running `verify`.
  `sc5` uses all cores and maps the certificate and database files into memory: on cluster nodes with plenty of RAM its peak was
  about 152 GiB (White) and 279 GiB (Black), mostly file pages that the system can reclaim. It was not tested on a
  machine with little memory; with less RAM expect it to be slower, or lower `THREADS`.
- **Disk.** Nothing is copied: the certificates and the database are read in place through the volumes. On Windows,
  a folder on a Windows drive (`-v D:\proof\white:/data/white:ro`) is read through a file-sharing layer that is slower
  than a Linux disk; for the full checks, a folder inside the WSL 2 file system is faster.
- **CPU.** The image is built for the architecture of the machine that builds it. The project ran on x86-64; on
  Apple silicon or other ARM machines the build is native ARM, which has not been tested by the project (the CI builds
  and runs the image on x86-64 only).

## Status

The image is built and its `selftest` and `example` commands are run by GitHub Actions
(`.github/workflows/docker.yml`) whenever any file the image depends on changes on `main` or in a pull request. The full-closure commands (`integrity all`, `verify`, `second`) run the same scripts as
the native kit, but have not been run inside the container on the real data: they need the 404 GB of certificates
and the database.
