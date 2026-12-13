#!/bin/bash
# B-F-V-V-F-B on a dedicated node (docs/worklog/CORE_RESERVE.md 3.3). B serial with 28 workers;
# F shared, cores beyond the decided demand idle (as 37084, with the head's memory fix);
# V shared, those cores to the oldest target still running.
source manager/bench/cluster/gestore7_comune.sh
attendi_carico
python3 -I -B manager/bench/gestore7_elastico.py --fasi B1,F1,V1,V2,F2,B2 \
    --lista manager/bench/_privati/gestore7_elastico.txt --tmp "$SCRATCH/elastic" --out "$OUT" \
    --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
    --lavoratore "$LAVORATORE_RACC" --crea "$CREA_RACC $SL" --esegui "$ESEGUI_RACC"
