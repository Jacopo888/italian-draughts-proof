# Hosting the certificates (plan)

Status: **plan only; nothing has been uploaded anywhere.** The data location in the README and the documents is the
placeholder `@@DATA_URL@@` until this is done.

## What has to be hosted

| part | files | bytes |
|---|---|---|
| `white/` (closure "White does not lose") | 2,098 (1 text + 2,097 binary) | 134,805,448,012 |
| `black/` (closure "Black does not lose") | 3,913 (1 text + 3,912 binary) | 269,136,660,700 |
| light kit files (README, `VERIFICATION_GUIDE.md`, `CERTIFICATE_FORMAT.md`, `SHA256SUMS.database`, `tools/`, `example/`, `certificates/MANIFEST.tsv`) | ~40 | a few MB |

About **404 GB in 6,011 files**; the largest file is 4.7 GB. The endgame database is **not** hosted by this project:
readers download it from its author, Ed Gilbert.

What readers need from the host:

1. **per-file download**, so that the quick check (`docs/QUICK_VERIFICATION.md`) can fetch the two principals and a
   few files without the rest, and an interrupted full download can resume file by file;
2. the original file names (they are the content digests) and the two folders kept as they are;
3. permanence and a stable, citable address (ideally a DOI);
4. no cost or a small one, and an upload that does not need 404 GB of free local disk (the owner's PC does not have
   it; the files are currently in a private cloud folder reachable with rclone).

## Options compared (limits as documented by each service in December 2026)

| | Zenodo | Hugging Face Datasets | Internet Archive | Academic Torrents |
|---|---|---|---|---|
| size limit | 50 GB per record by default; one-time increase to at most 200 GB per record on request | no per-repository limit; free accounts get "best-effort" public storage, PRO up to 10 TB included; 500 GB hard limit per file | none stated per account; items recommended under 1 TB and 10,000 files; files under ~500 GB | none (peer-to-peer) |
| file count | at most **100 files per record** | < 10,000 entries per folder, < 100,000 per repository | recommended < 10,000 per item | any |
| fits 404 GB / 6,011 files? | **no**, not as is: at least 3 records even with the 200 GB increase, and the files would have to be packed into archives (100-file limit), losing per-file download | yes (3,913 files in the largest folder) | **yes, in one item** | yes |
| per-file download | only of whole archives | yes (`hf download --include`) | yes (HTTP, `ia download --glob`), plus an automatically generated torrent for most items | only with a torrent client that selects files |
| DOI | yes (DataCite) | yes, on request for a dataset | no (stable `archive.org/details/<id>` URL) | no |
| permanence | strong (CERN, long-term commitment) | a company service; large free datasets must be "useful to the community"; datasets with custom formats and no ML reuse are not what the service is for | strong (non-profit archive; content kept indefinitely) | only as long as someone seeds |
| cost | free | free (best effort) or PRO subscription | free | free, but someone must seed 404 GB |
| upload without local disk | no (files must be uploaded from disk) | no (`hf upload-large-folder` reads a local folder) | **yes**: rclone has an Internet Archive backend, so files can be copied from the current cloud folder to the item directly, streaming through the PC | no (the torrent is computed from local files) |

Sources: Zenodo help ("Quota increase", "What are the size limitations of Zenodo?"); Hugging Face Hub documentation
("Storage limits"); Internet Archive help ("Uploading – Troubleshooting", "Archive BitTorrents"). Check them again
before uploading: limits change.

## Recommendation

**Internet Archive for the certificates, Zenodo for the DOI.**

1. **Internet Archive**, one item (for example `italian-draughts-proof-certificates`) holding `white/`, `black/` and
   the light kit files, with their original names. It is the only option that takes 404 GB and 6,011 files in one
   place, for free, keeps per-file downloads (so the quick check works), and can be filled directly from the current
   cloud folder with rclone, without local disk.
2. **Zenodo**, through its GitHub integration: archive a release of this repository (code, documents,
   `certificates/MANIFEST.tsv`; a few MB, far within limits) to get a DOI, and write the Internet Archive URL and the
   principal digests in the Zenodo record's description. Citations then point to the DOI; the DOI record points to
   the data. The digests make the data verifiable wherever it is.
3. Optional, later: a **Hugging Face** dataset or an **Academic Torrents** entry as a mirror if downloads from the
   Internet Archive prove slow. Neither is needed at the start.

Integrity does not depend on the host: every file is named by its own digest and the principals fix the file lists
(`certificates/README.md`), so a reader can check any copy, from any host, with `tools/verification/quick_check.py`
or `tools/verification/check_integrity.sh`.

## Commands for later (not run)

These need an archive.org account and its S3-style keys (<https://archive.org/account/s3.php>), created and entered
by the owner. Check each tool's `--help` first: options change between versions.

### 1. Tools and credentials

```sh
pip install internetarchive          # the `ia` command
ia configure                          # asks for your archive.org e-mail and password; stores the keys locally
rclone config                         # new remote "ia", type "internetarchive", with the same S3-style keys
```

### 2. Create the item with the light files and the metadata

From a folder holding the light kit files (the repository's `README.md` of the data, `VERIFICATION_GUIDE.md`,
`CERTIFICATE_FORMAT.md`, `SHA256SUMS.database`, `MANIFEST.tsv`, `tools/`, `example/`):

```sh
ID=italian-draughts-proof-certificates
ia upload $ID README.md VERIFICATION_GUIDE.md CERTIFICATE_FORMAT.md SHA256SUMS.database MANIFEST.tsv tools example \
  --metadata="mediatype:data" \
  --metadata="title:Italian draughts is a draw: proof certificates (v1)" \
  --metadata="creator:<author, as in CITATION.cff>" \
  --metadata="date:2026-11-23" \
  --metadata="subject:Italian draughts;weak solution;proof certificates;endgame databases" \
  --metadata="licenseurl:https://creativecommons.org/licenses/by/4.0/" \
  --metadata="description:Two certificate closures (White does not lose: principal ae19e320...; Black does not lose: principal b5f14a94...). Code and verification guide: <GitHub URL>. The endgame database is not included: download it from its author, Ed Gilbert." \
  --retries 10
```

`mediatype` cannot be changed after the item is created. The identifier must be free; `ia metadata $ID` on an
unused identifier returns an empty result.

### 3. Copy the certificates straight from the current cloud folder (no local disk)

```sh
# <src> = the rclone remote and folder that hold white/ and black/ now
rclone size <src>/white                                   # expect 2098 files, 134805448012 bytes
rclone size <src>/black                                   # expect 3913 files, 269136660700 bytes
rclone copy <src>/white ia:$ID/white --transfers 4 --retries 10 --low-level-retries 20 -P
rclone copy <src>/black ia:$ID/black --transfers 4 --retries 10 --low-level-retries 20 -P
rclone check <src>/white ia:$ID/white --one-way           # compares sizes and the hashes both sides support
rclone check <src>/black ia:$ID/black --one-way
```

The traffic goes through the machine that runs rclone (404 GB down and up): run it where the connection is fast
and the machine can stay on for a day or more; `rclone copy` can be stopped and restarted, and skips files already
there. The Internet Archive processes large items slowly: files can take hours to appear in the item's listing.

### 4. Check the hosted copy as a reader would

```sh
ia list $ID | grep -c '^white/'                           # 2098
ia list $ID | grep -c '^black/'                           # 3913
mkdir quick && cd quick
python3 ../tools/verification/quick_check.py --suggest | grep -v '^#' | cut -f1 | while read -r f; do
  curl -fLO "https://archive.org/download/$ID/$f"
done
cd .. && python3 tools/verification/quick_check.py quick   # QUICK CHECK: PASS
```

### 5. Fill in the placeholder and get the DOI

1. Replace `@@DATA_URL@@` with `https://archive.org/details/italian-draughts-proof-certificates` in `README.md`,
   `LEGGIMI.md`, `certificates/README.md`, `docs/QUICK_VERIFICATION.md` and `docs/note/italian-draughts-is-a-draw.md`
   (section 7), then rebuild the note's PDF with `python docs/note/render.py`.
2. When the repository is public: enable the repository in Zenodo's GitHub settings, publish a GitHub release, and
   add the DOI to `CITATION.cff` and the README.

Readers then download with, for example, `ia download italian-draughts-proof-certificates --glob='white/*'`, or file
by file over HTTP from `https://archive.org/download/italian-draughts-proof-certificates/<side>/<file>`.
