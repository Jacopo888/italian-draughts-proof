#!/usr/bin/env bash
# docs/CAMPAIGN.md 19.4: memory and time of the final check by principal size, on the closure of 37075
# kept on cpu02 (/scratch_local/<user>/dama/campagna/composizione/C028-37075/finale). Read only.
# SOL_FULLDB=1 SOL_HOST=cpu02 scripts/cluster/sol_job.sh memoria 4 60 60 campagna/cluster/memoria_controllo.sh verify egdb_raw core docs campagna
set -euo pipefail
: "${DAMA_EGDB_FULL:?serve il database completo}"
P=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/composizione/C028-37075/finale
[ -d "$P" ] || { echo "manca $P (nodo sbagliato?)"; exit 2; }
cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/build.log" 2>&1
V="$SCRATCH/b-verify/dama_verify"
du -sb "$P" > "$OUT/pacchetto.txt"; ls "$P" | wc -l >> "$OUT/pacchetto.txt"
python3 -I -B "$SRC/campagna/strumenti/memoria_controllo.py" --verify "$V" --db "$DAMA_EGDB_FULL" --pacchetto "$P" \
  --principali "$SRC/campagna/_privati/principali.txt" --uscita "$OUT/memoria.json"
python3 -I -B "$SRC/campagna/strumenti/memoria_controllo.py" --verify "$V" --db "$DAMA_EGDB_FULL" --pacchetto "$P" \
  --principali "$SRC/campagna/_privati/principali_cache.txt" --uscita "$OUT/memoria_cache64.json" --memoria 64
