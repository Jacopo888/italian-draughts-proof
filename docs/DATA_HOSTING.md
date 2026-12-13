# Where the certificates are hosted

The certificates are on the Internet Archive, in one item:
<https://archive.org/details/italian-draughts-proof-certificates>

**The upload started on 13 December 2026 and is in progress; until it finishes, some files are not yet available.** If you are reading an archived copy of this repository, the current
status and address are in the [live README](https://github.com/Jacopo888/italian-draughts-proof#where-the-data-is).

| part | files | bytes |
|---|---|---|
| `white/` (closure "White does not lose") | 2,098 (1 text + 2,097 binary) | 134,805,448,012 |
| `black/` (closure "Black does not lose") | 3,913 (1 text + 3,912 binary) | 269,136,660,700 |
| `README.md`, `LICENSE-DATA.md`, `MANIFEST.tsv` | 3 | under 1 MB |

The hosted `MANIFEST.tsv` is identical to [`certificates/MANIFEST.tsv`](../certificates/MANIFEST.tsv) in this repository. The Internet
Archive also adds a few files of its own (names starting with `italian-draughts-proof-certificates`). The endgame
database is **not** hosted by this project: download it from its author, Ed Gilbert.

## Download

One file:

```sh
curl -fLO "https://archive.org/download/italian-draughts-proof-certificates/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt"
```

The few small files needed for the quick check ([`QUICK_VERIFICATION.md`](QUICK_VERIFICATION.md), step 2), from the top folder
of a clone:

```sh
mkdir quick
python3 tools/verification/quick_check.py --suggest | grep -v '^#' | cut -f1 | while read -r f; do
  (cd quick && curl -fLO "https://archive.org/download/italian-draughts-proof-certificates/$f")
done
python3 tools/verification/quick_check.py quick          # QUICK CHECK: PASS
```

A whole closure, with the Internet Archive's command-line tool (`pip install internetarchive`):

```sh
ia download italian-draughts-proof-certificates --glob='white/*'       # 135 GB
ia download italian-draughts-proof-certificates --glob='black/*'       # 269 GB
```

## Integrity does not depend on the host

Every file is named by its own content digest and the two principals fix the file lists
([`certificates/README.md`](../certificates/README.md)), so a copy from any host can be checked with
`tools/verification/quick_check.py` (any subset) or `tools/verification/check_integrity.sh` (the whole closures).
Mirrors are welcome: the certificates are licensed under CC BY 4.0 ([`LICENSE-DATA.md`](../LICENSE-DATA.md)).

## Why the Internet Archive

It accepts 404 GB and 6,011 files in one place, lets each file be downloaded individually, and is run by a non-profit.
Zenodo, which issues DOIs, limits a record to 100 files and 50 GB by default (checked in December 2026), so it would
have required packing the files into archives.
