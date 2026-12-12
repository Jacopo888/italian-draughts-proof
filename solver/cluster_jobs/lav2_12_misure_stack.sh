#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home_measures" DAMA_SOLVER_STACK_EXE="$BUILD/bin/lav2-final"
mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?}
V="$BUILD/bin/lav2-verify"
cat > "$SCRATCH/stack0" <<'SH'
#!/bin/bash
export DAMA_SOLVER_LIBERA_STACK=0
exec "$DAMA_SOLVER_STACK_EXE" "$@"
SH
cat > "$SCRATCH/stack1" <<'SH'
#!/bin/bash
export DAMA_SOLVER_LIBERA_STACK=1
exec "$DAMA_SOLVER_STACK_EXE" "$@"
SH
chmod +x "$SCRATCH/stack0" "$SCRATCH/stack1"
sha256sum "$DAMA_SOLVER_STACK_EXE" > "$OUT/binario.sha256"
python3 -I -B solver/tests/banco_sessioni.py --solver "stack0=$SCRATCH/stack0" --solver "stack1=$SCRATCH/stack1" \
  --db "$FULL" --root "$SRC" --tmp "$SCRATCH/banco" --out "$OUT/sessioni.json" --processi "$NCPUS" --ripetizioni 3 \
  > "$OUT/banco.log" 2>&1
cat "$OUT/banco.log"
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$BUILD/bin/lav2-egdb_tool" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096" --tmp "$SCRATCH/mp"
    --compatta --budget-max-fattore 32)
C="--politica pn --finestra 168 --continuazione si --catena 4"
G="--esecutore servizio --istantanea 20000 --memoria-gb 80 --sessioni 400"
for state in stack0 stack1; do
  echo "mini $state carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --solver "$SCRATCH/$state" --lista manager/bench/minipilota_pilota_l2.txt --solo l2 \
    --crea-opzioni "$C" --esegui-opzioni "$G" --etichetta "$state" --uscita "$OUT/l2_$state" > "$OUT/l2_$state.log" 2>&1
done
CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py "$OUT"/l2_stack* > "$OUT/confronto.md"
cat "$OUT/confronto.md"
echo FINITO
