#!/bin/bash
# B-E-E-B on a dedicated node. B is serial with 28 workers, E shares 28 workers.
source manager/bench/cluster/gestore7_comune.sh
attendi_carico
python3 -I -B manager/bench/gestore7_elastico.py \
    --lista manager/bench/_privati/gestore7_elastico.txt --tmp "$SCRATCH/elastic" --out "$OUT" \
    --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
    --lavoratore "$LAVORATORE_RACC" --crea "$CREA_RACC $SL" --esegui "$ESEGUI_RACC"
