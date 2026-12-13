# Part 2 measurements of docs/worklog/MANAGER_REVIEW.md, hard rungs (label gestore4, cpu05, 28 CPU,
# 190 GB): the recommended configuration (O: catena 4, sessions in decided order) against the
# candidate Z (--anticipa si --gestione-sessioni costo, chosen from job 36736), in ABBA order, on the targets of
# ENGINE_DIAGNOSIS 6.1/6.3 that close in a few minutes (P16_0W, P16_1B, P18_4W; 8 minutes at most),
# --memoria-gb 160.  Idle slots are split by cause (gestore3_analizza.py).
set -euo pipefail
export HOME="$SCRATCH/home"
mkdir -p "$HOME"
S="$BUILD/bin/rete-solver"; V="$BUILD/bin/rete-verify"; E="$BUILD/bin/rete-egdb_tool"
if [ ! -x "$S" ] || [ ! -x "$V" ] || [ ! -x "$E" ]; then
    cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-verify" --target dama_verify -j "$NCPUS" >> "$OUT/build.log" 2>&1
    cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-egdb" --target egdb_tool -j "$NCPUS" >> "$OUT/build.log" 2>&1
    cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-solver" --target dama_solver -j "$NCPUS" >> "$OUT/build.log" 2>&1
    S="$SCRATCH/b-solver/dama_solver"; V="$SCRATCH/b-verify/dama_verify"; E="$SCRATCH/b-egdb/egdb_tool"
fi
sha256sum "$S" "$V" > "$OUT/binari.sha256"
FULL=${DAMA_EGDB_FULL:?manca il database completo}
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta --budget-max-fattore 256
    --opzioni-lavoratore "--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
CREA_Z="--catena 4"
ESEGUI_Z="--anticipa si --gestione-sessioni costo"
corsa() {
    local tag=$1 rip=$2 target=$3 list=$4 catena="--catena 4" extra= mem=160
    case $tag in
        O) ;;
        Z) catena="$CREA_Z"; extra="$ESEGUI_Z";;
        M) catena="$CREA_Z"; extra="$ESEGUI_Z"; mem=170;;
        *) exit 2;;
    esac
    echo "== $tag$rip $target $(date -Is) carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "${MP[@]}" --lista "$list" --solo "$target" --etichetta "$tag$rip" \
        --crea-opzioni "--politica pn --finestra 168 --continuazione si $catena --resoconto leggero --perdite indizio --dividi utile" \
        --esegui-opzioni "--esecutore servizio --istantanea 20000 --memoria-gb $mem --sessioni 400 $extra" \
        --uscita "$OUT/${target}_${tag}${rip}" > "$OUT/${target}_${tag}${rip}.log" 2>&1
    tail -n 3 "$OUT/${target}_${tag}${rip}.log"
}
L=manager/bench/minipilota_scala_dure.txt
for target in P16_0W P16_1B P18_4W; do
    corsa O 1 "$target" "$L"; corsa Z 1 "$target" "$L"; corsa Z 2 "$target" "$L"; corsa O 2 "$target" "$L"
done
# the candidate at full frontier with a higher memory setting (for the measured safe value)
awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
corsa M 1 P20_0W "$SCRATCH/lunga13.txt"
corsa M 2 P20_0W "$SCRATCH/lunga13.txt"
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md"
cat "$OUT/riassunto.md"
python3 -I -B manager/bench/gestore3_analizza.py "$OUT"/P*_* > "$OUT/diagnosi.json" || true
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
