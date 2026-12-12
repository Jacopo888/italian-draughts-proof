# Exploratory screen: identical logical policy for ordine/costo, then one chain per node.
# cpu05 only; 28 CPU, 190 GiB; all state and temporaries in scratch. No performance claims
# from a single sample: repeat the promising pair in ABBA order in a subsequent job.
set -euo pipefail
export HOME="$SCRATCH/home"
mkdir -p "$HOME" "$SCRATCH/corretto"
tar -xf "$SRC/manager/bench/cluster/gestore3_corretto.tar" -C "$SCRATCH/corretto"
S="$BUILD/bin/rete-solver"; V="$BUILD/bin/rete-verify"; E="$BUILD/bin/rete-egdb_tool"
for b in "$S" "$V" "$E"; do [ -x "$b" ] || { echo "manca $b"; exit 1; }; done
sha256sum "$S" "$V" > "$OUT/binari.sha256"
FULL=${DAMA_EGDB_FULL:?manca il database completo}
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta --budget-max-fattore 256
    --opzioni-lavoratore "--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
awk 'NF && $1 !~ /^#/ {$8=5; print}' manager/bench/minipilota_scala_dure.txt > "$SCRATCH/chiusi.txt"
corsa() {
    local tag=$1 target=$2 list=$3 coda=ordine catena=4 gestore="$SCRATCH/corretto/manager/dama_gestore.py" extra=
    case $tag in
        A) ;;
        B) coda=costo; gestore="$SRC/manager/dama_gestore.py"; extra="--gestione-sessioni costo";;
        C) catena=0; coda=costo; gestore="$SRC/manager/dama_gestore.py"; extra="--gestione-sessioni costo";;
        D) catena=0;;
        *) exit 2;;
    esac
    echo "== $tag $target catena=$catena coda=$coda $(date -Is) carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "${MP[@]}" --gestore "$gestore" --lista "$list" --solo "$target" --etichetta "$tag" \
        --crea-opzioni "--politica pn --finestra 168 --continuazione si --catena $catena --resoconto leggero --perdite indizio --dividi utile" \
        --esegui-opzioni "--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400 $extra" \
        --uscita "$OUT/${target}_${tag}" > "$OUT/${target}_${tag}.log" 2>&1
    tail -n 3 "$OUT/${target}_${tag}.log"
}
for tag in A B D C; do corsa "$tag" P20_0W manager/bench/minipilota_scala_lunga.txt; done
for target in P16_0W P16_1B P18_4W; do
    corsa A "$target" "$SCRATCH/chiusi.txt"
    corsa C "$target" "$SCRATCH/chiusi.txt"
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md"
cat "$OUT/riassunto.md"
python3 -I -B manager/bench/gestore3_analizza.py "$OUT"/P*_* > "$OUT/diagnosi.json"
# Bound each synthetic probe; a timeout is a measured limit, not a missing result.
for n in 1000 10000 100000; do
    timeout 20 python3 -I -B manager/bench/gestore3_profilo.py --manager "$SCRATCH/corretto/manager" \
        --shape chain --nodes "$n" --profile "$OUT/profilo_chain_$n.txt" > "$OUT/profilo_chain_$n.json" 2>&1 || \
        echo "chain $n: oltre il limite o errore ($?)" >> "$OUT/profilo_limiti.txt"
done
timeout 60 python3 -I -B manager/bench/gestore3_profilo.py --manager "$SCRATCH/corretto/manager" \
    --shape frontier --nodes 1000000 --decisions 4 --flag-only --profile "$OUT/profilo_frontiera.txt" \
    > "$OUT/profilo_frontiera.json" 2>&1 || echo "frontiera: oltre il limite o errore ($?)" >> "$OUT/profilo_limiti.txt"
timeout 60 python3 -I -B manager/bench/gestore3_profilo.py --manager "$SCRATCH/corretto/manager" \
    --shape state --nodes 1000000 > "$OUT/profilo_stato.json" 2>&1 || \
    echo "stato: oltre il limite o errore ($?)" >> "$OUT/profilo_limiti.txt"
timeout 60 python3 -I -B manager/bench/gestore3_profilo.py --manager "$SCRATCH/corretto/manager" \
    --shape chain --nodes 1000000 --worklist --profile "$OUT/profilo_chain_worklist.txt" \
    > "$OUT/profilo_chain_worklist.json" 2>&1 || \
    echo "chain worklist: oltre il limite o errore ($?)" >> "$OUT/profilo_limiti.txt"
