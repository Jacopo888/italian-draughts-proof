# About this public snapshot

This repository is a snapshot of a private development repository, taken at commit
`769e98efcfbe948eed89164f1e7777246040b8a7` (2026-12-11T13:42:10+01:00). It is published without the development history. The snapshot was produced mechanically by a script from the files tracked in that
commit: untracked and ignored files were never part of it.

The private repository is mostly in Italian. This snapshot originally included the Italian documents alongside English translations;
on 13 December 2026 it switched to the English texts only (see the last section of this file).
Start from `README.md`, the index `docs/README.md`, the technical note
`docs/note/italian-draughts-is-a-draw.pdf` and the verification kit `docs/verification/README.md`.

## What was changed

Only these substitutions were made; apart from the few lines that make scripts read these values
from the environment, no other text was edited. Commit ids, job ids, dates, digests and measured
numbers are unchanged. In Markdown text outside code, a placeholder is written `\<user>` (the
backslash keeps it visible when the page is rendered).

| Placeholder | Meaning | Environment variable in scripts |
|---|---|---|
| `<session>` | a scratch folder of an AI-assistant session on the developer's PC | – |
| `<repo>` | the root of this repository on the developer's PC (Windows or WSL path); scripts read it from DAMA_REPO | `DAMA_REPO` |
| `<home>` | the developer's home folder (Windows, WSL); scripts read it from DAMA_LOCAL_HOME | `DAMA_LOCAL_HOME` |
| `<login-node>` | the login node of the cluster (PBS job ids read `<id>.<login-node>`) | – |
| `<cluster>` | the ssh host alias of the cluster; scripts read it from DAMA_CLUSTER_HOST | `DAMA_CLUSTER_HOST` |
| `<user>` | the cluster account of the developer; scripts read it from DAMA_CLUSTER_USER | `DAMA_CLUSTER_USER` |

- Shell scripts that need the cluster account, the cluster host or a local path read it from the
  environment variables named above and stop with a message if the variable is not set
  (for example `${DAMA_CLUSTER_USER:?…}`). `tools/gara/gara.py` reads `DAMA_CLUSTER_USER` for the
  default of `--keep-certs`.
- The computations ran on a shared cluster (PBS scheduler). Its nodes keep their
  short names (`cpu01` … `cpu05`, as in the data folder names `nero/B_cpu04/` and `nero/B_cpu05/`);
  full host names lose the institution's internal domain (`cpu03.<domain>` is written `cpu03`).
  The institution that runs the cluster is not named in this snapshot.
- Files whose name contained one of the strings above were renamed the same way:
  none
- Links of the form `<C:/…/docs/DESIGN.md:66>` (absolute paths on the developer's PC) were turned
  into relative links (`DESIGN.md#L66`). Links into `papers/` point to private copies of papers
  that are not part of this repository.
- A sentence that named an unrelated job of the same cluster user, and a third party's e-mail
  address in a research note, were reworded or dropped.
- Tar archives that contained any of the strings above were rewritten member by member with the
  same rules and repacked deterministically; the others are byte-identical. The list is below.

## Commit ids

Commit ids quoted in the documents (for example "identical in every commit from `0d8bb7b`")
refer to the private history and **do not resolve in this repository**. Git object ids of
files and folders (tree and blob ids) do not depend on the history, so they can be checked here.

## The trusted base is byte-identical

The folders and files that form the trusted base were copied byte for byte, with no substitution,
except for the few files listed below: raw build logs and a README under `core/` that held the
institution's host names, the cluster account or a path on the developer's PC were rewritten with
the same rules as the rest of the snapshot. `verify/`, `egdb_raw/` and `docs/REGOLE.md`, whose ids
are recorded in the guides, were never rewritten (`verify/README.md` keeps two build commands with a
path on the developer's PC for that reason). Git object ids:

| Path | Git object id in the private commit | Git object id in this snapshot |
|---|---|---|
| `docs/REGOLE.md` | `ba06e20c200eb13dcd54722623e57485e879c6c6` | same |
| `verify/` | `b48d83d2797493b4bff50c01999884dfb4ee4084` | same |
| `egdb_raw/` | `def6d7e25fb252b0ce84cc90558f6f395c9da9a1` | same |
| `core/` | `8b652679e169eb0966d42c93df0273dcc8220642` | `76968054067c9527788e31d4b7f42c1e8c6230eb` (files rewritten, listed below) |
| `ref/` | `c3dcf6864810c6cf25cf35b8d74938858db7a8c9` | same |

Trusted files rewritten in this snapshot (blob id in the private commit -> blob id here). The
generator checks that each matches the original after applying the substitution rules and that, if the originals are
restored, every trusted path has the same id as in the private commit:

- `core/README.md`: `45f94c91ed1b003aec06be2d9605c8569c99c4e9` -> `10afd96f9c32efbbe97b37c3815597c49d03e0a2` (a build example with a path on the developer's PC)
- `core/measurements/core2/36509/job.log`: `22b63419f78040afadbf370c91519c19b6390ee0` -> `7ea4d9597262f7c8a39ca073bc095b0592a1a437` (raw build/run logs of the core2 measurement jobs: first line names the node by its institutional host name, build lines hold the cluster account's work path)
- `core/measurements/core2/36513/job.log`: `055c43d239f701d10e4576536039c2cb08e2e2f5` -> `54a9fd52405a622d0b5a8dee9d9f594ed1a2b44e` (raw build/run logs of the core2 measurement jobs: first line names the node by its institutional host name, build lines hold the cluster account's work path)
- `core/measurements/core2/36515/job.log`: `98d4556a48ed90f1edf4258719d8eea98a422ccb` -> `539339bb3081dd80023293e184bdb06c2e89ac0c` (raw build/run logs of the core2 measurement jobs: first line names the node by its institutional host name, build lines hold the cluster account's work path)
- `core/measurements/core2/36519/job.log`: `f011eb8fdf17dbfd4a72a9c7d593bd28b547476d` -> `79c5751b8e7ba9411509b75712cc8c34d44842ae` (raw build/run logs of the core2 measurement jobs: first line names the node by its institutional host name, build lines hold the cluster account's work path)
- `core/measurements/core2/36520/job.log`: `b51d1f3171359f82ffaa2947f99f21deed59a969` -> `bcfe6e05adcf18dc68e4d7ed57ef986af25fdc1f` (raw build/run logs of the core2 measurement jobs: first line names the node by its institutional host name, build lines hold the cluster account's work path)
- `core/measurements/core2/36522/job.log`: `2da671c1ad53468590e1e64fdcec3d1e67d09b66` -> `f1510744fcdc3af56e80ab1d1dde56b6d7674ded` (raw build/run logs of the core2 measurement jobs: first line names the node by its institutional host name, build lines hold the cluster account's work path)

To check, in a clone of this repository:

```
git rev-parse HEAD:docs/REGOLE.md HEAD:verify HEAD:egdb_raw HEAD:core HEAD:ref
```

(`docs/GUIDE.md` 4.1 and `docs/verification/VERIFICATION_GUIDE.md` record the ids of `verify/`, `egdb_raw/` and
`docs/REGOLE.md`.) All files are committed with mode 100644 and LF line endings
(`.gitattributes`: `* text=auto eol=lf`).

## What is not here

- Kingsrow (engine, endgame database, opening book) by Ed Gilbert: never included; see
  `THIRD_PARTY_NOTICES.md`. The database is downloaded from its author.
- Folders that were never tracked in the private repository: `third_party/` (external code and
  data), `papers/` (copies of papers), the data folder of the campaign (certificates, states,
  logs: distributed separately to verifiers), private lists derived from the opening book
  (`_libro/`, `_privati/`, `_carico*/`).
- Twelve frozen source archives (`.tar`, `.tar.gz` under `egdb/cluster_jobs/`, `manager/bench/cluster/` and
  `solver/cluster_jobs/`): the "before" source baselines of benchmark runs, against which a later version was compared.
  Nine were made with `git archive` from commits in the private history (the commit id is in their tar header), three
  are tar snapshots of intermediate working states. They are listed below. The documents and benchmark scripts that
  mention them (for example `docs/worklog/DATABASE_OPENING.md`, `docs/worklog/MANAGER_REVIEW.md`, the job scripts that unpack
  them) refer to files that are not in this snapshot, so those benchmark runs cannot be repeated from it as written.
  The one tracked archive that is kept is `tools/audit/3/egdb_raw_0cc0683.tar.gz`, the old database reader that
  audit 3 compares with the current one.
- Files of the private commit left out of this snapshot:

- `egdb/cluster_jobs/apri2_correzioni.tar.gz`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen state "corrected, before the optimisations" read by egdb/cluster_jobs/apri2_02/03; docs/worklog/DATABASE_OPENING_REVIEW.md
- `egdb/cluster_jobs/apri2_prima_shmem.tar.gz`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen state before the shared-memory change, read by egdb/cluster_jobs/apri2_05_condivisa.sh; docs/worklog/DATABASE_OPENING_REVIEW.md
- `egdb/cluster_jobs/apri_base.tar.gz`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen "before" sources (git archive of c2236c1) read by egdb/cluster_jobs/apri_01_base.sh and apri_03_misure.sh; docs/worklog/DATABASE_OPENING.md
- `egdb/cluster_jobs/baseline.tar.gz`: frozen "before" source baseline of a benchmark run, not published (owner's decision): original egdb/ sources, baseline of egdb/cluster_jobs/01_baseline.sh; docs/worklog/EGDB_OPTIMISATION.md
- `egdb/cluster_jobs/baseline2.tar.gz`: frozen "before" source baseline of a benchmark run, not published (owner's decision): egdb/ baseline of the second optimisation round (23_resume.sh, 25_final.sh); docs/worklog/EGDB_OPTIMISATION_2.md
- `manager/bench/cluster/gestore3_base.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): git archive 6d2003d manager: manager before the review (gestore3_02/04); docs/worklog/MANAGER_REVIEW.md
- `manager/bench/cluster/gestore3_corretto.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): intermediate manager used by job 36731 (gestore3_03_sessioni.sh); docs/worklog/MANAGER_REVIEW.md
- `manager/bench/cluster/gestore3_insieme_base.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen manager of the "insieme" measurements (gestore3_04, 09-12); docs/worklog/SINGLE_CHAIN.md
- `manager/bench/cluster/gestore5_base.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen manager baseline of gestore5_02_contabilita.sh; docs/worklog/WASTED_WORK.md
- `manager/bench/cluster/gestore5_worker_base.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen solver baseline of gestore5_02/04; docs/worklog/WASTED_WORK.md
- `manager/bench/cluster/gestore6_base.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen manager V0 of gestore6_03_scala.sh / gestore6_comune.sh; docs/worklog/MANAGER_STALL.md
- `solver/cluster_jobs/costo_base.tar`: frozen "before" source baseline of a benchmark run, not published (owner's decision): frozen sources at the start of the cost study (costo_00/01/02/07); docs/worklog/COST_PER_EXPANSION.md
- `tools/pubblica/fai_pubblico.py`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/modelli/LICENSE`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/modelli/PUBLIC_SNAPSHOT.md`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/modelli/README_appendice.md`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/modelli/THIRD_PARTY_NOTICES.md`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/ammessi.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/archivi.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/da_compilare.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/esclusioni.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/fidati.txt`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/fidati_riscritti.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/fughe.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/ritocchi.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes
- `tools/pubblica/regole/segnaposto.tsv`: the tool that makes this snapshot: its rule files list the private strings it removes

Repacked archives:

- none

## Changes made after the snapshot was generated

The repository's first commit is the generator's output with these changes, made by hand and listed here in full:

- **Left out** (folders in the private commit judged too internal for a public repository): `reports/` (three internal
  reports, in Italian), `research_notes/` (literature notes, in Italian) and `docs/drive/` (the description of the
  owner's private data folder). Two documents still mention a path under `research_notes/`
  (one is `docs/worklog/MANAGER_FOR_THE_PILOT.md`); that file is not in this repository.
- **Rewritten:** `README.md` (new landing page), `LEGGIMI.md` (the rows of the removed folders and the data location),
  `THIRD_PARTY_NOTICES.md` (one sentence that named the removed folders), `docs/verification/README.md` (the
  placeholder for the digest of the source archive), this file (this section). The previous
  README's table of placeholders is the table above.
- **Added:** `certificates/` (the manifest of the 6,011 certificate files, from the file lists of audit 5),
  `tools/verification/quick_check.py` and `tools/verification/make_kit.sh`, `tests/quick_check/` (test manifest of
  the kit example), `docker/` and `.dockerignore` (the verifier image), `.github/workflows/` (CI),
  `docs/QUICK_VERIFICATION.md`, `docs/DATA_HOSTING.md`.
- **Changed on 13 December 2026:** the URL of the certificates filled in (README, `LEGGIMI.md`, `certificates/README.md`,
  `docs/QUICK_VERIFICATION.md`, `docs/DATA_HOSTING.md`, `docs/verification/README.md`, the note and its PDF); two unfilled
  placeholders in `docs/DESIGN_DB_9_10_VERIFICATION.md` replaced by a statement of what was not recorded; relative links in
  the translations of `OTTIMIZZAZIONE_CORE*.md` and the text encoding of `docs/worklog/PARALLEL_SAMPLE.md` fixed.
- **English only, 13 December 2026 (second change of that day):** the Italian documents and `LEGGIMI.md` were removed and replaced
  by their English translations under English file names (`docs/README.md` lists old and new names), with the
  working notes in `docs/worklog/`. Remaining Italian text was translated in documentation code blocks, in comments of the
  untrusted programs and scripts, and in messages of the wrappers in `scripts/cluster/` and `tools/ordine_mosse/wine/cluster/`
  (messages printed by the other untrusted programs and job scripts remain in Italian). `docs/REGOLE.md` and
  `docs/CERTIFICATI.md` stay in Italian because programs depend on their text; both are in `docs/italian/`,
  unchanged, and an identical copy of each stays in `docs/`, where the frozen folders `verify/` and `ref/` read it. The README has a plain-language
  introduction. The folders `verify/`,
  `egdb_raw/`, `core/` and `ref/` were not touched; they still cite documents by their earlier names. The comment edits
  were checked by the test suite, but the search programs here are no longer byte-identical to those that ran.
- **Version 1.0.0, 13 December 2026:** `.zenodo.json` added, `CITATION.cff` updated, and the wording of the documents revised.
- **14 December 2026:** `certificates/ARCHIVES.tsv` added (the tar archives on the Internet Archive) and the download
  instructions updated (README, `certificates/README.md`, `docs/DATA_HOSTING.md`, `docs/QUICK_VERIFICATION.md`,
  `docs/verification/README.md`).
  Claims, figures and commands are the same.

Nothing in `verify/`, `egdb_raw/`, `docs/REGOLE.md`, `core/` or `ref/` was changed: their ids are those in the table
above, and the CI checks the ids of `verify/`, `egdb_raw/`, `docs/REGOLE.md` and `ref/` on every run.

## Licence

The project's own code and documents: MIT, see `LICENSE` (Copyright (c) 2026 Jacopo D'Abundo).
Third-party material: `THIRD_PARTY_NOTICES.md`.
