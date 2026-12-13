# docs/worklog/SINGLE_CHAIN.md: the recommended configuration of docs/worklog/MANAGER_REVIEW.md (B: catena 4,
# --anticipa si --gestione-sessioni costo, --memoria-gb 160) against the same with the worker's
# growing table and a single chain (C: --catena 0, --tabella-crescente 500000), label gestore4,
# cpu05, 28 CPU, 190 GB.  INSIEME_GRUPPO selects the targets:
#   bassi  P16_0W P16_1B P18_4W in ABBA order, P18_0W ABBA, P14_0W one pair (8 minutes)
#   alti   P20_0W ABBA and P22_3B one pair, 13 minutes per run
#   bassi_dopo, alti_dopo: the same targets, C (frozen manager, options only) against
#          D (the manager of the copied sources with --catena-unica si and its memory model)
# INSIEME_GESTORE=<tar> runs a frozen manager for B and C; D always runs the copied sources.
# Binaries are built here from the copied sources (the solver changed since earlier jobs).
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
for p in verify:dama_verify egdb_raw:egdb_tool solver:dama_solver; do
    d=${p%%:*}; t=${p##*:}
    cmake -S "$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1
done
S="$SCRATCH/b-solver/dama_solver"; V="$SCRATCH/b-verify/dama_verify"; E="$SCRATCH/b-egdb_raw/egdb_tool"
sha256sum "$S" "$V" > "$OUT/binari.sha256"
echo "avvisi: $(grep -c 'warning:' "$OUT/build.log")"
FULL=${DAMA_EGDB_FULL:?manca il database completo}
GEST=()
if [ -n "${INSIEME_GESTORE:-}" ]; then
    mkdir -p "$SCRATCH/gestore"; tar -xf "$INSIEME_GESTORE" -C "$SCRATCH/gestore"
    GEST=(--gestore "$SCRATCH/gestore/manager/dama_gestore.py")
fi
W="--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta --budget-max-fattore 256)
CREA="--politica pn --finestra 168 --continuazione si --resoconto leggero --perdite indizio --dividi utile"
ESEGUI="--esecutore servizio --istantanea 20000 --memoria-gb ${INSIEME_MEMORIA:-160} --sessioni 400 --anticipa si --gestione-sessioni costo"
corsa() {   # corsa <B|C> <rep> <target> <list>
    local tag=$1 rip=$2 target=$3 list=$4 cat=4 w="$W" g=("${GEST[@]}")
    [ "$tag" = C ] && { cat=0; w="$W --tabella-crescente 500000"; }
    [ "$tag" = D ] && { cat="0 --catena-unica si"; w="$W --tabella-crescente 500000"; g=(); }
    [ "$tag" = E ] && { cat=0; w="$W --tabella-crescente 500000"; g=(); }
    echo "== $tag$rip $target $(date -Is) carico $(cut -d' ' -f1-3 /proc/loadavg)" | tee -a "$OUT/carichi.log"
    "${MP[@]}" --lista "$list" --solo "$target" --etichetta "$tag$rip" --opzioni-lavoratore "$w" \
        --crea-opzioni "$CREA --catena $cat" --esegui-opzioni "$ESEGUI" \
        "${g[@]}" --uscita "$OUT/${target}_${tag}${rip}" > "$OUT/${target}_${tag}${rip}.log" 2>&1 || true
    tail -n 2 "$OUT/${target}_${tag}${rip}.log"
}
abba() { corsa B 1 "$1" "$2"; corsa C 1 "$1" "$2"; corsa C 2 "$1" "$2"; corsa B 2 "$1" "$2"; }
ceec() { corsa C 1 "$1" "$2"; corsa E 1 "$1" "$2"; corsa E 2 "$1" "$2"; corsa C 2 "$1" "$2"; }
cddc() { corsa C 1 "$1" "$2"; corsa D 1 "$1" "$2"; corsa D 2 "$1" "$2"; corsa C 2 "$1" "$2"; }
case ${INSIEME_GRUPPO:?} in
  bassi)
    D=manager/bench/minipilota_scala_dure.txt
    awk 'NF && $1=="P18_0W" {$8=8; print}' manager/bench/minipilota_scala.txt > "$SCRATCH/p18_0w.txt"
    for t in P16_0W P16_1B P18_4W; do abba "$t" "$D"; done
    abba P18_0W "$SCRATCH/p18_0w.txt"
    corsa C 1 P14_0W "$D"; corsa B 1 P14_0W "$D";;
  alti)
    awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
    abba P20_0W "$SCRATCH/lunga13.txt"
    corsa B 1 P22_3B "$SCRATCH/lunga13.txt"; corsa C 1 P22_3B "$SCRATCH/lunga13.txt";;
  bassi_dopo)
    D=manager/bench/minipilota_scala_dure.txt
    awk 'NF && $1=="P18_0W" {$8=8; print}' manager/bench/minipilota_scala.txt > "$SCRATCH/p18_0w.txt"
    for t in P16_0W P16_1B P18_4W; do cddc "$t" "$D"; done
    cddc P18_0W "$SCRATCH/p18_0w.txt"
    corsa D 1 P14_0W "$D"; corsa C 1 P14_0W "$D";;
  alti_e)   # C on the final manager (E): the memory model and the measurement outside it
    awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
    ceec P20_0W "$SCRATCH/lunga13.txt"
    corsa C 1 P22_3B "$SCRATCH/lunga13.txt"; corsa E 1 P22_3B "$SCRATCH/lunga13.txt";;
  bassi_e)
    D=manager/bench/minipilota_scala_dure.txt
    for t in P16_0W P18_4W; do ceec "$t" "$D"; done
    corsa E 1 P14_0W "$D";;
  alti_ed)  # E (final manager, catena 4 -> 0 + growing table) and D (E + catena unica)
    awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
    corsa E 1 P20_0W "$SCRATCH/lunga13.txt"; corsa D 1 P20_0W "$SCRATCH/lunga13.txt"
    corsa D 2 P20_0W "$SCRATCH/lunga13.txt"; corsa E 2 P20_0W "$SCRATCH/lunga13.txt"
    corsa E 1 P22_3B "$SCRATCH/lunga13.txt"; corsa D 1 P22_3B "$SCRATCH/lunga13.txt";;
  finale_e)  # the recommended configuration on the final manager, every target
    awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
    awk 'NF && $1=="P18_0W" {$8=8; print}' manager/bench/minipilota_scala.txt > "$SCRATCH/p18_0w.txt"
    D=manager/bench/minipilota_scala_dure.txt
    corsa E 1 P20_0W "$SCRATCH/lunga13.txt"
    for t in P16_0W P16_1B P18_4W; do corsa E 1 "$t" "$D"; done
    corsa E 1 P18_0W "$SCRATCH/p18_0w.txt"; corsa E 1 P14_0W "$D"
    corsa E 1 P22_3B "$SCRATCH/lunga13.txt"
    for t in P16_0W P16_1B P18_4W; do corsa E 2 "$t" "$D"; done
    corsa E 2 P18_0W "$SCRATCH/p18_0w.txt"
    corsa E 2 P20_0W "$SCRATCH/lunga13.txt";;
  verifica_unione)  # after merging main: the same counters as job 36855 with the book off
    D=manager/bench/minipilota_scala_dure.txt
    corsa E 1 P16_1B "$D"; corsa E 1 P18_4W "$D";;
  alti_dopo)
    awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
    cddc P20_0W "$SCRATCH/lunga13.txt"
    corsa C 1 P22_3B "$SCRATCH/lunga13.txt"; corsa D 1 P22_3B "$SCRATCH/lunga13.txt";;
esac
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md"
cat "$OUT/riassunto.md"
python3 -I -B manager/bench/gestore3_analizza.py "$OUT"/P*_* > "$OUT/diagnosi.json" || true
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
