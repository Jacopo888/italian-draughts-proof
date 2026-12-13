#!/bin/bash
# docs/worklog/MANAGER_STALL.md: the closing ladder and L20_4_B, accounting on.
#   V0  the manager frozen before this pass (gestore6_base.tar), recommended configuration
#   B1  this manager, recommended configuration: must decide the same jobs and give the same
#       root certificate as V0 (the default is unchanged)
#   SL  --consumo stima --linea dividi
# (job 36993 also ran U = --alternative una and SLU = SL + U: negative, code not kept; see
#  docs/worklog/MANAGER_STALL.md section 3)
# GESTORE6_VARIANTI selects the variants (default all), GESTORE6_SCALA the targets.
source manager/bench/cluster/gestore6_comune.sh
export DAMA_GESTORE_CONTABILITA=1
mkdir -p "$SCRATCH/base6"
tar -xf manager/bench/cluster/gestore6_base.tar -C "$SCRATCH/base6"
SCALA=${GESTORE6_SCALA:-"L20_4_B P14_0W P16_0W P16_1B P18_4W P18_0W"}
VARIANTI=${GESTORE6_VARIANTI:-"V0 B1 SL"}
for t in $SCALA; do
    for v in $VARIANTI; do
        case $v in
            V0) GESTORE6_GESTORE="$SCRATCH/base6/manager/dama_gestore.py" corsa "$t" V0 12 ;;
            B1) corsa "$t" B1 12 ;;
            SL) corsa "$t" SL 12 "--consumo stima --linea dividi" ;;
        esac
    done
    [[ " $VARIANTI " == *" V0 "* && " $VARIANTI " == *" B1 "* ]] && confronta "$t" V0 B1
done
python3 -I -B manager/bench/riassunto_spreco.py "$OUT" > "$OUT/riassunto_spreco.txt" 2>&1 || true
echo SCALA_FINITA
