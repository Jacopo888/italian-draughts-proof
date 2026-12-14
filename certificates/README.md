# Certificate manifest

The certificates themselves (about 404 GB) are hosted outside this repository, on the Internet Archive:
<https://archive.org/details/italian-draughts-proof-certificates>.
This folder lists them; [`docs/DATA_HOSTING.md`](../docs/DATA_HOSTING.md) explains how to download them. The certificates are licensed under CC BY 4.0: see [`../LICENSE-DATA.md`](../LICENSE-DATA.md).

[`MANIFEST.tsv`](MANIFEST.tsv) is a tab-separated file with one line per certificate (6,011 lines after the header):

| column | meaning |
|---|---|
| `side` | `white` (closure "White does not lose") or `black` (closure "Black does not lose"): the folder of the file |
| `file` | the file name, `<64 hex digits>.txt` or `.bin` |
| `bytes` | the file size |
| `records` | the number of node records (`scelta` + `tutte` + `foglia`) in the file |

| side | files | bytes | records | principal |
|---|---|---|---|---|
| white | 2,098 (1 text + 2,097 binary) | 134,805,448,012 | 4,212,569,887 | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt` |
| black | 3,913 (1 text + 3,912 binary) | 269,136,660,700 | 8,410,324,036 | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt` |

To get the SHA-256 of `MANIFEST.tsv` itself, run `sha256sum certificates/MANIFEST.tsv` on a clone (git also fixes it
through the commit id).

## The archives

On the Internet Archive the certificates are packed in 104 uncompressed tar archives. [`ARCHIVES.tsv`](ARCHIVES.tsv) has one
line per archive: `archive` (name, in the folder `tar/` of the item), `files` (certificates inside), `bytes`, `md5`,
`sha256`, and `first` and `last`, the digests that name the first and the last binary file in the archive (the files of
a closure are packed in order of name). On 14 December 2026 the sizes and MD5 values computed by the Internet Archive
were equal to these for all 104. The archives are only packaging: what counts for the proof are the certificates inside,
which are checked by their own names.

## Where the list comes from

The manifest reproduces the file lists written by the independent second checker `sc5` when it checked the two full closures
during audit 5 (`tools/audit/5/results/37775/full_files_W.tsv` and `37777/full_files_B.tsv`: columns `file`, `bytes`,
`records`; every row with `errors` 0), sorted by name. The totals equal the closure sizes printed by `sc5`
(`CLOSURE_SIZE` lines in `full_check_W.txt` / `full_check_B.txt` in the same folders) and the counts that
`tools/verification/check_integrity.sh` expects.

## Why there is no plain `sha256sum` list

No whole-file `sha256sum` list was ever produced, and none is added here. It is not needed: every
certificate is **named by its own content digest**, so the name is the checksum
([`CERTIFICATE_FORMAT.md`](../docs/verification/CERTIFICATE_FORMAT.md) section 3):

- a **text** file (the two principals): its name is the SHA-256 of its bytes after replacing CR LF by LF, so
  `sed 's/\r$//' <file> | sha256sum` prints the name;
- a **binary** file: its last 32 bytes are the SHA-256 of all the bytes before them, and equal its name, so
  `head -c -32 <file> | sha256sum` prints the name (plain `sha256sum <file>` does **not**).

The list of files is fixed by the principal: its `rif` lines name, by digest, exactly the binary files of its closure,
and the principal's own digest is written in the documents and scripts. So, given the principal, `MANIFEST.tsv` adds
only the sizes and record counts, which each file confirms itself.

To check downloaded files against this manifest, run `python3 tools/verification/quick_check.py <folder>` (works on any
subset and takes minutes). For the whole closures, `check_integrity.sh white black` (`docs/verification/README.md`) does not need the manifest: it
checks every file against its own name and the list of files against the principal.
