# Complete Italian Kingsrow database (2–10 pieces) on the cluster — integrity check (13 November 2026)

- Origin: Ed Gilbert's public Mega folders "Kingsrow Italian 9 pieces WLD db v2" (7 files, 10.08 GiB) and "Kingsrow Italian 10 pieces WLD db part1/part2 v2" (25 + 19 files, 45.50 + 33.72 GiB), downloaded on node cpu01 with `mega_dl.py` in 33 minutes, with no quota limits.
- Extraction: `innoextract 1.9` built from the official source (SHA-256 of the archive `6344a69f…f88126`, identical from the project's site and from GitHub); exit code 0 for the three parts. The installers were never run; the archives were deleted after the check.
- Location: `/scratch_local/<user>/dama/db_2_10` on node cpu01 (`/scratch_cpu01/<user>/dama/db_2_10` from the other nodes), together with a copy of the already checked 2–8 piece files. 192 files, 118 GB.
- Check (`egdb_tool verifica`, PBS job 36468, full output in `verifica.txt`): **CRC 192/192 equal** to the table compiled in the DLL; complete decoding of 3,346 compressed sub-databases (plus 56 with a single value); **6,701,431,043,441 positions**, 126,138,249,158 bytes of code. Duration 18 min 44 s, maximum resident memory 123 GB (mapped files).
- `egdb_raw` manifest of the complete database: `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985` (that of the 2–8 piece files alone is `7a46c08f…d946d`).
- Trusted reader on this database, one thread, node shared with two scans: 328,000 random reads per second when warm (970,000 on the 2–8 piece files alone on a free node). The fast reader has to be measured again at this scale.
