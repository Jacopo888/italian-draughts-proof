# Where the certificates are hosted

The certificates are on the Internet Archive, in one item:
<https://archive.org/details/italian-draughts-proof-certificates>

The upload was completed on 14 December 2026. If you are reading an archived copy of this repository, the current address
is in the [live README](https://github.com/Jacopo888/italian-draughts-proof#where-the-data-is).

| part | archives | certificates inside | bytes of the archives |
|---|---|---|---|
| `tar/white-001-of-035.tar` ... (closure "White does not lose") | 35 | 2,098 (1 text + 2,097 binary) | 134,807,326,720 |
| `tar/black-001-of-069.tar` ... (closure "Black does not lose") | 69 | 3,913 (1 text + 3,912 binary) | 269,140,111,360 |
| `README.md`, `LICENSE-DATA.md`, `MANIFEST.tsv` | | | under 1 MB |

The archives are plain, uncompressed tar files of at most 4.74 GB. They extract into the folders `white/` and `black/`.
[`certificates/ARCHIVES.tsv`](../certificates/ARCHIVES.tsv) lists them with their sizes and checksums.

**For a whole closure, use `tar/`.** The item also has folders `white/` and `black/` with single files, but they hold only
1,447 of the 6,011 certificates, including those needed for the quick check.

The hosted `MANIFEST.tsv` is identical to [`certificates/MANIFEST.tsv`](../certificates/MANIFEST.tsv) in this repository. The Internet
Archive also adds a few files of its own (names starting with `italian-draughts-proof-certificates`). The endgame
database is **not** hosted by this project: download it from its author, Ed Gilbert.

## Download

### A few small files, for the quick check

From the top folder of a clone ([`QUICK_VERIFICATION.md`](QUICK_VERIFICATION.md), step 2):

```sh
mkdir quick
python3 tools/verification/quick_check.py --suggest | grep -v '^#' | cut -f1 | while read -r f; do
  (cd quick && curl -fLO "https://archive.org/download/italian-draughts-proof-certificates/$f")
done
python3 tools/verification/quick_check.py quick          # QUICK CHECK: PASS
```

### One archive

For example the smallest one (743 MB, 7 certificates), from the top folder of a clone:

```sh
a=black-012-of-069.tar
curl -fL -C - -o $a "https://archive.org/download/italian-draughts-proof-certificates/tar/$a"     # run again to resume
awk -v a=$a '$1 == a { print $5 "  " a }' certificates/ARCHIVES.tsv | sha256sum -c -              # black-012-of-069.tar: OK
mkdir part && tar -xf $a -C part
python3 tools/verification/quick_check.py part/black     # QUICK CHECK: PASS
```

### A whole closure

Use the Internet Archive's command-line tool (`pip install internetarchive`). If the download is
interrupted, run the same command again: it skips the complete archives and resumes a partial one.

```sh
ia download italian-draughts-proof-certificates --glob='tar/white-*'     # 135 GB
ia download italian-draughts-proof-certificates --glob='tar/black-*'     # 269 GB
```

Then extract, deleting each archive once it is extracted, so that the disk never holds two copies of everything:

```sh
mkdir certs
for t in italian-draughts-proof-certificates/tar/*.tar; do tar -xf "$t" -C certs && rm "$t" || break; done
```

`certs/white` and `certs/black` are the folders that the verification scripts expect. Check them with
`tools/verification/check_integrity.sh white black` ([`docs/verification/README.md`](verification/README.md)).

### One given certificate

Within each closure the binary files are packed in order of name. `ARCHIVES.tsv` gives the first and the last name in each
archive; the principal is in archive `001` of its side.

## Integrity does not depend on the host

Every file is named by its own content digest and the two principals fix the file lists
([`certificates/README.md`](../certificates/README.md)), so a copy from any host can be checked with
`tools/verification/quick_check.py` (any subset) or `tools/verification/check_integrity.sh` (the whole closures).
Mirrors are welcome: the certificates are licensed under CC BY 4.0 ([`LICENSE-DATA.md`](../LICENSE-DATA.md)).

## Why the Internet Archive

It accepts 404 GB in one place, serves each file by a direct link, and is run by a non-profit. Zenodo, which issues DOIs,
limits a record to 50 GB by default (checked in December 2026). The certificates are packed into archives because the
Internet Archive processes the uploads to an item one at a time, which is slow for thousands of files.
