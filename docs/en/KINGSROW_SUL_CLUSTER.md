> English translation of docs/KINGSROW_SUL_CLUSTER.md as of commit c3577c1. The Italian original is the authoritative text.

# Kingsrow on the cluster, under Wine

**Status: everything prepared, nothing downloaded, nothing launched.** This document describes how to
run Kingsrow Italian on the cluster as an oracle for move ordering
(`docs/ORDINE_DELLE_MOSSE.md`, section 8). The downloads start only after the user's yes
on the list in section 2. The launch is done by the main session, in the order of section 7.

**The engine's answers remain hints.** They order the moves to try; no certificate,
no fact and no verification of the proof chain depends on them.

## 1. In short

- Kingsrow is a Windows DLL (`kr_italian64.dll`). On the cluster it is loaded by **a small
  Windows program of ours**, `tools/ordine_mosse/wine/kr_ospite.c`, which runs under **Wine** inside an
  **Apptainer** container. Only the host and the unmodified DLL run in Wine.
- The host talks with Python over stdin/stdout, **one request per line, one response per line**.
  The same channel will later serve the manager.
- The program that drives the engine is the same as on the PC, `tools/ordine_mosse/kingsrow_guida.py`,
  with a second mode: `--motore ospite --comando "<command that starts the host>"`. Probe,
  validation, batch, resumption, engines in parallel and safeguards remain those of before.
- Two new commands: `confronta` (same positions as the PC, same move? same sign? same
  order?) and `velocita` (thousands of nodes per second with 1, 7, 14, 21, 28 engines together).
- Tests: all green on Windows and on Linux (WSL), with a fake host in Python and with the real C host
  compiled and tested against **fake DLLs**. The real engine has never been run.

## 2. What is downloaded, from where, how much (estimates)

Everything on the cluster's **login node**, the only one known to reach Docker Hub and
archive.ubuntu.com. Nothing is downloaded on the PC.

The sizes are **declared estimates**, not measurements. Step 0 of section 7 measures them
for real before installing any package.

| # | What | From where | Estimate |
|---|---|---|---:|
| 1 | Base image `ubuntu:24.04` (amd64) | Docker Hub (`registry-1.docker.io`) | ~30 MB compressed, ~80 MB extracted |
| 2 | Package indices (`apt-get update`: noble, noble-updates, noble-security, noble-backports) | `archive.ubuntu.com`, `security.ubuntu.com` | 30–50 MB |
| 3 | Ubuntu's Wine 9.0: `wine`, `wine64`, `libwine` | `archive.ubuntu.com` (universe) | 60–95 MB |
| 4 | Mandatory dependencies of `libwine` (X11 libraries, audio, GStreamer, Mesa/OSMesa with LLVM, SANE, gphoto, Vulkan, GnuTLS, Kerberos, ODBC, SDL2…) | `archive.ubuntu.com` | 100–200 MB |
| 5 | `gcc-mingw-w64-x86-64-win32` with `binutils-mingw-w64-x86-64`, `mingw-w64-x86-64-dev`, `mingw-w64-common`, `gcc-mingw-w64-base` and small libraries (mpc, mpfr, isl) | `archive.ubuntu.com` (universe) | 40–60 MB |
| | **Total** | | **~260–440 MB downloaded** |

On the cluster's disk:

- installed in the image: 1,2–2 GB (estimate);
- file `kingsrow_wine.sif` in `/work`: 400–700 MB (estimate). `/work` has 21 GB free out of 50;
- the Apptainer cache is emptied at the end of the build (`apptainer cache clean`).

No other source: no PPA, no WineHQ packages, no Python for Windows, no
Mono or Gecko (Wine would ask for them; they are excluded with `WINEDLLOVERRIDES`).

**A deviation to decide.** Instead of the package `gcc-mingw-w64-x86-64` I install
`gcc-mingw-w64-x86-64-win32`. The former is a metapackage that brings two compilers
(`posix` and `win32` variants); the host needs only one. Estimated saving: about 30 MB.

**How it is really measured (step 0).** `0_misura_download.sh` downloads only items 1 and 2. In a
writable copy of the base image it runs
`apt-get install --no-install-recommends --print-uris wine wine64 gcc-mingw-w64-x86-64-win32`.
The command installs nothing: it lists every `.deb` file with URL and exact bytes, the total to
download and the installed space. The summary goes to `_cluster/wine_misura/riassunto.txt`,
with the list of hosts contacted. It is the precise list on which the user gives the yes to the
build.

## 3. What runs

```
kingsrow_guida.py  (Python del nodo, fuori dal contenitore)
  └─ figlio Python, uno per motore: gruppo di processi suo, legato alla sua CPU
       └─ apptainer exec --contain --no-home --cleanenv --pid --net --network none ... kingsrow_wine.sif
            └─ kr_avvia.sh: copia il prefisso Wine modello, poi
                 └─ wine64 kr_ospite.exe Z:\kr\app
                      └─ kr_italian64.dll (+ egdb64.dll), non modificate
```

**The host (`kr_ospite.c`).** A C console program, compiled in the container with
`x86_64-w64-mingw32-gcc`. At start-up:

1. it checks the SHA-256 digests of `egdb64.dll` and `engines\kr_italian64.dll`. They are compiled
   into the executable; if they do not match it refuses and loads nothing;
2. it enters the `engines` folder (the engine finds its weights only from there);
3. it does `SetDllDirectory(<app>)`, because `kr_italian64.dll` imports `egdb64.dll` from the parent
   folder, then `LoadLibraryEx`;
4. it looks up `getmove` and `enginecommand`, with the same signatures as the guide on ctypes:
   - `int getmove(int board[8][8], int color, double maxtime, char str[1024], int *playnow, int info, int moreinfo, CBmove *move)`
   - `int enginecommand(char str[256], char reply[1024])`

   In x64 there is a single calling convention.

**The protocol.** Every response begins with `@kr ` and is a JSON object on one line. Lines
without the prefix, for example Wine messages, are ignored.

| Request | Response |
|---|---|
| (start-up) | `{"stato":"pronto","versione":1,"pid":…,"cwd":"…"}`, or `{"stato":"errore","motivo":"…"}` and exit code 2 |
| `PING` | `{"ok":true,"pong":true,"versione":1}` |
| `ENGINECOMMAND <testo>` | `{"ok":true,"ritorno":R,"risposta":"…"}` (text truncated to 255 bytes, as before) |
| `GETMOVE <colore> <maxtime> <info> <moreinfo> <64 interi>` | `{"ok":true,"ritorno":R,"str":"…","board":[[…]…],"mossa":{jumps,newpiece,oldpiece,from,to,path,del,delpiece},"secondi_ospite":S}` |
| `ESCI` | `{"ok":true,"addio":true}` and exit code 0 |
| invalid request | `{"ok":false,"errore":"…"}`; the host keeps listening |
| exception (also inside the DLL) | `{"ok":false,"fatale":true,"errore":"eccezione","codice":"0xc0000005",…}` and exit code 3 |
| end of input | exit code 0 |

- The engine's strings are written as latin-1, with `\u00XX` for high bytes and control
  characters. Python reads them identically to ctypes.
- Every line is written immediately (flush). A crash of the DLL is never silent.

**The Linux side.** `tools/ordine_mosse/kingsrow_ospite.py` contains:

- `MotoreOspite`, the protocol client, with the same methods as the ctypes engine;
- the fake host for the tests.

Every failure of the host (exit, closed channel, fatal line, unreadable response) becomes
`OspiteMorto`. The child records it and the guide marks the call as `crash`, with the detail.

**Why not Python for Windows inside Wine.** Reading the code I found no serious reasons to
prefer it:

- it would need one more download from python.org (outside the Ubuntu archive);
- inside Wine a whole interpreter would run instead of a few hundred lines;
- ctypes under Wine gives nothing that the C host does not already give.

## 4. Safeguards

- **Refusal without `--eseguo-kingsrow`**, as before.
- **Digests checked three times:**
  - in the guide, before anything;
  - in the child, before starting the host;
  - in the host, before loading. They are compiled into the executable: a real executable does not
    accept other DLLs.

  Expected digests:
  - `kr_italian64.dll` `91fbbd16…05de3`;
  - `egdb64.dll` `eb3dadda…7d772f3`.

  `copia_sul_cluster.sh` also rechecks them on the cluster, after the copy.
- **Only `getmove` and `enginecommand`.** No disassembly, no modifications to the DLL.
- **Containment.** Each engine is a child with a time limit per call. On Linux the
  child is the leader of its own process group:
  - if a call exceeds the limit, the guide kills the whole group (child, container,
    Wine, host);
  - if the guide dies, the child receives SIGTERM (`PR_SET_PDEATHSIG`) and kills its group;
  - with `--pid`, the death of the container kills everything inside it, `wineserver`
    included.

  On Windows there is now one job object per child, no longer a single one for the guide, so killing
  a child also takes the host. The tests kill the guide halfway through the work and check that
  no child and no host survives, on Windows and on Linux.
- **Resumption.** The key is the same as before (position, time, mapping, purpose): an interrupted
  batch restarts from what is missing, even with a different number of engines.
- **CPU.** On Linux each engine is pinned to a logical CPU (`os.sched_setaffinity`, inherited
  by the host). The order is first one thread per physical core, read from `/sys`, then the siblings.
  Only the CPUs granted to the PBS job are used. The cap of `--paralleli` is the number of these
  CPUs; on Windows it remains "one per physical core".
- **No engine, book or derived file in git.** `.gitignore` now also covers `*.dll`
  and `*.sif`.

## 5. Isolation

| Measure | How | Status |
|---|---|---|
| No network | `--net --network none`; fallback `KR_RETE=host` | **to be tested at the first launch.** In addition, the DLL does not import network libraries: its import table lists only `egdb64.dll`, `SHLWAPI`, `KERNEL32`, `USER32`, `ADVAPI32`, `SHELL32` (read from the PE header, without disassembling) |
| Home not mounted | `--contain --no-home`; private `/tmp` per container | to be tested (documented behaviour) |
| Clean environment | `--cleanenv`; the Wine variables come from `%environment` | to be tested |
| Processes | `--pid` (own process namespace) | to be tested; fallback `KR_PID=0` (the killing of the group remains) |
| Engine read-only | folder `kr/app` mounted `:ro` and without write permissions | **to be tested.** On the PC the engine did not create files in its folders. The book `kr_italian.odb` is switched off but perhaps the engine opens it anyway: the probe (step 4) lists the files before and after; if the engine complained, fallback with a writable copy on the local disk |
| Database read-only | `db_2_10` mounted `:ro` | to be tested (the engine only reads it) |
| Writes | only the engine's Wine prefix (node's local disk, deleted at the end of the job). The log `Documenti\Ed Gilbert\kr_italian.log` also ends up there, if the engine writes it | — |
| Mounts | only `/kr/app` (ro), `/kr/db` (ro), `/kr/bin` (ro), `/kr/script` (ro), `/kr/lavoro` (rw) | — |

## 6. Wine: prefix and display

**One prefix per engine, copied from a template.**

- The template is created once per job on the node's local disk (`kr_prefisso.sh`:
  `wineboot --init`).
- `kr_avvia.sh` makes a copy of it for each engine and deletes it on exit.

Why:

- **containment.** With `--contain` each container has its own `/tmp`, hence its own
  `wineserver`. Two `wineserver`s on the same prefix would risk corrupting the registries;
  a shared `wineserver` (with `/tmp` shared between the containers) would make a single process
  the breaking point of all engines;
- **cost.** An engine stays alive for many calls, so the copy matters little.

The measurements of the first launch (size of the template, start-up time of a host) decide whether
the copy is enough. The fallback is `KR_PREFISSO=collegamenti` (`cp -al`): no space and no
time. It works because Wine rewrites the registries with a new file followed by a rename, so the
template does not change. It is to be tested.

**Without a display.**

- `DISPLAY` is empty: Wine does not load the X11 driver. Mono and Gecko are excluded, so
  `wineboot --init` opens no windows.
- The engine imports `USER32` but should not create windows.
- If Wine looked for a display anyway, the fallback is `KR_GRAFICA_NULLA=1` ("null" graphics
  driver in the prefix's registry). It is to be tested.
- A `MessageBox` from the engine without a display (for example an error on the database) could
  block the call: it is stopped by the time limit per call and the log records it as a
  timeout.

## 7. Launch steps, in order

From the PC, Git Bash, root of the working copy. Each step has an exit criterion. At the first
step that does not pass, stop.

| Step | Command | Where it runs | Downloads | Exit criterion |
|---|---|---|---|---|
| A. copy | `tools/ordine_mosse/wine/cluster/copia_sul_cluster.sh` | PC → `/work` | no | the two digests read **on the cluster** are the expected ones; `ingressi/` contains `lotto_pc.jsonl`, `convenzioni_pc.json` and, if the decoded book is there, `libro_campione.tsv` (only the roughly 100 rows of check 4, not the 155 MB file) |
| 0. measure | `tools/ordine_mosse/wine/cluster/0_misura_download.sh` | login | **yes, after the user's yes**: items 1 and 2 | `_cluster/wine_misura/riassunto.txt` with number of packages, exact bytes, installed space, hosts contacted (only `*.ubuntu.com`) |
| — | **the user's yes on the measured list** | | | |
| 1. image | `tools/ordine_mosse/wine/cluster/1_costruisci_immagine.sh` | login, `nice 19`, `ionice` idle, mksquashfs on 2 processors if possible | **yes**: items 1–5 (the base from the cache) | `kingsrow_wine.sif` present; `%test` passed (Wine and compiler version); `pacchetti.tsv` recorded |
| 2. compile (optional) | `tools/ordine_mosse/wine/cluster/2_compila_ospite.sh` | login, a few seconds | no | `/work/<user>/dama/wine/bin/impronte.txt` with four lines |
| 3. validation | `SOL_FULLDB=1 scripts/cluster/sol_job.sh krwine 28 120 96 tools/ordine_mosse/wine/cluster/lavoro_valida.sh tools ref` | node with the 2–10 DB (cpu02–cpu05), PBS job | no | steps 0–9 of `lavoro_valida.sh` (table below) |

Why the build is done on the login node and not in a job:

- it is not known whether the compute nodes reach the network;
- the build is short and is kept light.

If the nodes had the network, the same command can run in a job.

The steps of the validation job (`lavoro_valida.sh`). With `KR_PASSI="0 1 2 3"` only the
first ones are done, without the real engine:

| Step | What | Exit criterion |
|---|---|---|
| 0 environment | CPU, instructions (`avx2`, `bmi2`, `popcnt`…), memory, versions, DB, digests | node with the 2–10 DB, correct digests |
| 1 compile | real host and test variant, compiled from the job's sources | code 0, digests recorded |
| 2 prefix | `wineboot --init` without display | code 0, `z: -> /` |
| 3 host | `verifica_ospite.py` with the **fake DLLs** under Wine: channel, strings, getmove, exception, digests, clean exit; then start-up time of a host | `VERIFICA OSPITE: PASSA` |
| 4 probe | real engine, `max_dbpieces 8` | `get gametype` = 22, `set dbpath` accepted, no crash, new files listed |
| 5 validate | the four checks of the conventions (game type, board, sign, book if the sample is there) | VERDETTO 0, 1-2, 3 PASSA; mapping and sign equal to the PC (`t4n`, `nero`) |
| 6 compare db8 | 100 positions from the PC batch at 1 s plus the 10 allscores nodes, `max_dbpieces 8` | proposed thresholds: concordant sign ≥ 90% where \|PC\| ≥ 30, Spearman ≥ 0,8, same move ≥ 60% |
| 7 compare db10 | the same positions, `max_dbpieces 10` | no threshold: one looks at where the answers change (band ≤ 10 pieces) |
| 8 speed | kN/s with 1, 7, 14, 21, 28 engines (`max_dbpieces 8`), then 1 and 14 with 10; memory sampled every 15 s | table produced; comparison with the PC's 2108 kN/s with one engine |
| 9 cleanup | leftover processes | no `kr_ospite`, `wineserver`, `kr_avvia` alive |

The thresholds of step 6 are my proposal. The command prints them with the numbers; the user decides.

## 8. What to expect from the comparison with the PC

- **Different database.** On the PC the engine had the 2–8 DB with `max_dbpieces 8`; on the cluster it reads
  the 2–10 folder. With `--max-pezzi 8` (`set max_dbpieces 8`, the command the guide already
  sent) the comparison is clean: same database used, same settings. With
  `--max-pezzi 10` the answers can change where the search reaches 9–10 pieces:
  - exact database values instead of estimates;
  - draws (`value=0` or "database draw") where the PC gave a small advantage.

  `confronta` reports everything by piece band (≤ 10, 11–14, ≥ 15) and counts separately the
  "new = 0" cases.
- **Time, not depth.** At 1 s the depth depends on the node's speed and the search is not
  deterministic. So the chosen move, the sign and the order (Spearman) are compared, not the
  exact value. Even on the PC 1 s and 10 s gave the same first move in 61 nodes out of 74.
- **Speed.** Wine executes the DLL's x86-64 code directly, without emulation: the cost
  lies only in the system calls, few during a search. The node's CPU matters more.
  The reference is 2108 thousand nodes per second with one engine on the PC; with four engines the PC
  dropped to about half. `velocita` gives for each level:
  - the median kN/s per engine and the total kN/s;
  - the ratio with the PC on the same positions.

  The level beyond which the total kN/s stop growing tells how many engines the 28
  cores can sustain.

## 9. Paths

| What | On the node (Linux) | In the container | For the engine (Windows) |
|---|---|---|---|
| engine | `/work/<user>/dama/wine/kr/app` | `/kr/app` | `Z:\kr\app` (working folder `Z:\kr\app\engines`) |
| 2–10 database | `/scratch_local/<user>/dama/db_2_10` | `/kr/db` | `Z:\kr\db` (`set dbpath Z:\kr\db`) |
| host | `$SCRATCH/wine/bin` (job) or `/work/…/wine/bin` | `/kr/bin` | `/kr/bin/kr_ospite.exe` (Wine accepts the Linux path of the executable) |
| Wine prefixes | `$SCRATCH/wine/lavoro` | `/kr/lavoro` | the prefix's `C:` |
| guide logs | `$OUT/kingsrow` → `_cluster/krwine/<id>/kingsrow` | — | — |

`Z:` is the letter that every new Wine prefix gives to the root `/`, here the root of the
container. On the PC the guide sent `set dbpath <Windows path of the 2–8 folder>`; on the
cluster `--db 'Z:\kr\db'`. On the node two database paths are defined:

- `DAMA_EGDB_FULL` = `/scratch_local/<user>/dama/db_2_10`, mounted by this job;
- `DAMA_EGDB_DIR`, the 2–8 in `/work`, which is not needed here.

## 10. Known risks

- **Wine without a display.** `wineboot` and loading the DLL should work without X; a
  possible `MessageBox` from the engine would not. Steps 2–4.
- **Prefix in parallel.** One prefix per engine was chosen (section 6). Size and time of the copy
  remain to be measured.
- **CPU instructions.** I do not know which instructions the DLL uses: to find out one would have to
  disassemble it, and that is excluded. It runs on the PC. If a node lacked an instruction used (for
  example AVX2 or BMI2), the first search would give an exception `0xc000001d`. The host reports it
  as a fatal line and the guide records it as a crash with the code. Step 0 records the
  node's instructions; steps 4–5 show the problem immediately.
- **Memory.** Each engine has the hash (256 MB), the database cache (`--dbmb`, 256 MB), the weights
  (22 MB) and Wine (estimate ~150 MB). With `max_dbpieces 10` the engine also loads the indices of the
  9–10 piece database. For the 2–8 they are 20 MB out of 4,7 GB; proportionally, for the 2–10 (118 GB)
  they could be about 0,5 GB **per engine**. At 28 engines 15–35 GB would be needed; the job
  requests 96 GB and samples memory.
- **Start-up.** Container, copy of the prefix, Wine and loading of the database at every new
  child. Step 3 measures the start-up of a host. The guide's loading limit remains
  240 s.
- **`PR_SET_PDEATHSIG` and setuid binaries.** The parent-death signal does not pass to a
  setuid program, such as Apptainer's starter. This is why shutdown relies on killing
  the process group (the Python child receives the signal and kills the group) and on `--pid`. Step
  9 checks that nothing remains.
- **Build.** `--fakeroot` on a network file system can fail: temporaries go to
  the login's `/tmp` if there are 6 GB free, otherwise to `/work`. The `--mksquashfs-args` option
  is used only if Apptainer offers it.
- **Ubuntu 24.04's Wine (9.0).** It is not the latest version, but it is from the official archive.
  Old CheckerBoard DLLs have run under Wine for years. The first launch confirms or refutes it.
- **Licence.** The engine's files are in `/work/<user>/dama/wine/kr` with permissions 700 (user
  only) and never in git.

## 11. How the oracle would connect to the manager (description only)

- **The point.** `manager/gestore/continuo.py`, method `dividi(n)`: when the manager splits a
  node it lists its children, and today it orders them with `libro_guida.Guida.ordina`, the book's
  suggestions (`docs/LIBRO_COME_GUIDA.md`). The oracle would give the same kind of data: for each child
  of an X node, Kingsrow's score of the position after the move (opponent to move,
  positive = good for Black, the same convention as the book). The best move for X goes
  first. For the positions known in advance, that is the skeleton and the exits, a file of
  suggestions in the same format, computed beforehand on the cluster, is enough: no change to the
  manager's code.
- **The cost.** About 1 s of one core per move, that is 7–8 s per split node. 8.4 says so: more
  time does not improve the order.
- **The cache.** The manager is deterministic and must remain so even if it restarts. Kingsrow's
  timed search is not: the same position can have slightly different scores in two
  calls. Every answer must therefore be written only once in an on-disk cache, keyed by the
  position (canonical FEN) plus budget, settings (`imposta`) and engine digests, and always
  reread from there. The order of a node thus depends only on the cache, and a restart makes the
  same choices. The cache is written like the guide's logs: whole JSON lines, appended at the
  end; a line truncated after a kill is discarded.
- **The channel.** For the new positions created during the run, a server process keeps
  some hosts (`MotoreOspite`) alive and answers the manager's requests. It uses the same
  safeguards and the same protocol, and before asking the engine it looks in the cache.

## 12. Files

| File | What |
|---|---|
| `tools/ordine_mosse/wine/kr_ospite.c` | the Windows host (protocol in the header) |
| `tools/ordine_mosse/wine/kingsrow_wine.def` | Apptainer definition |
| `tools/ordine_mosse/wine/kr_prefisso.sh`, `kr_avvia.sh`, `compila.sh` | in the container: template prefix, start-up of a host, compilation |
| `tools/ordine_mosse/wine/prova/` | fake DLLs (`kr_finto.c`, `egdb_finto.c`) and `verifica_ospite.py` |
| `tools/ordine_mosse/wine/cluster/` | `comune.sh`, `copia_sul_cluster.sh`, `0_misura_download.sh`, `1_costruisci_immagine.sh`, `2_compila_ospite.sh`, `lavoro_valida.sh` (all LF) |
| `tools/ordine_mosse/kingsrow_ospite.py` | protocol client and fake host |
| `tools/ordine_mosse/kingsrow_guida.py` | `--motore ospite`, `--comando`, `--max-pezzi`, `confronta`, `velocita`; containment by process group on Linux, job object per child on Windows |
| `tools/ordine_mosse/kingsrow_lettura.py` | `velocita_kns`, `posizioni_di_meta`, `campione_riferimento`, `confronto` |
| `tools/ordine_mosse/test_kingsrow.py` | tests (below) |

## 13. Tests

```sh
python -I -B tools/ordine_mosse/test_kingsrow.py
```

| Class | What | Where it runs |
|---|---|---|
| `Lettura` | reading of the answers, samples, comparison, kN/s | anywhere |
| `Guida`, `Paralleli` | ctypes backend with the fake engine (as before) | anywhere, the kill requires the extras |
| `Protocollo` | client against the fake host: dialogue, Wine noise, refusals, death at start-up, death in a call, fatal line | anywhere |
| `GuidaOspite` | host backend in full: containment (hang, crash, fatal line, restarts, no surviving host), refusal of the host, parallel = one engine, command-line refusals, digests before the host, `sonda` and `valida`, `confronta` killed halfway and resumed with three engines (nothing done twice, no child or host alive), `velocita` | anywhere |
| `OspiteC` | `kr_ospite.c` compiled with mingw against the fake DLLs: dialogue, strings, truncation, getmove, malformed requests, exception, end of input, digests, `verifica_ospite.py`, `sonda` with the guide | native Windows (WSL's mingw); on Linux only with Wine; otherwise skipped |

The tests never run the real engine.

## 14. To be tested at the first launch

1. `--net --network none` as an unprivileged user (fallback `KR_RETE=host`).
2. `--pid` and `--cleanenv` with the setuid starter; that after a kill nothing remains (step 9).
3. `wineboot --init` without display (step 2); the fallback `KR_GRAFICA_NULLA=1`.
4. Size of the template prefix and start-up time of a host; if needed, hard
   links (`KR_PREFISSO=collegamenti`).
5. Engine with the read-only folder: no error at start-up, no write attempted
   (step 4).
6. Reading of the database through `Z:\kr\db`; that the 2–10 folder on the node also contains the
   2–8 files (the verification note says yes, 192 files).
7. Instructions of the node's CPU against those the DLL uses (exception `0xc000001d` if one is
   missing).
8. Memory per engine with `max_dbpieces 10`.
9. `apptainer build --fakeroot` on the login node: temporaries in `/tmp`, option `--mksquashfs-args`.
10. Names of the Wine packages and executables in Ubuntu 24.04 (`wine64` against `wine`, and
    `wineserver`): the scripts try all variants; `%test` confirms it at build time.
11. `x86_64-w64-mingw32-gcc` installed with the `win32` variant only (the scripts fall back to
    `x86_64-w64-mingw32-gcc-win32`).
