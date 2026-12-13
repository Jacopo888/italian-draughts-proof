# Part 2 measurements of docs/worklog/MANAGER_REVIEW.md (label gestore4, cpu05, 28 CPU, 190 GB):
# the recommended configuration (O: sessions in decided order) against the two candidates of
# the first reviewer (B: --gestione-sessioni costo; X: B plus --anticipa si), all on the final
# code, in the order O B X X B O on the full-frontier target of ENGINE_DIAGNOSIS 6.2-6.3 (P20_0W,
# 13 minutes each instead of 20 to fit two repeats of three configurations), --memoria-gb 160.
# Then the manager's own cost on synthetic graphs (gestore3_profilo.py), one core, after the
# runs (never during them).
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
cat /proc/self/cgroup > "$OUT/cgroup.txt"
python3 -I -B -c "import sys; sys.path.insert(0, 'manager'); from gestore import memoria; print('cgroup', memoria.trova())" >> "$OUT/cgroup.txt"
FULL=${DAMA_EGDB_FULL:?manca il database completo}
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta --budget-max-fattore 256
    --opzioni-lavoratore "--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
corsa() {
    local tag=$1 rip=$2 target=$3 list=$4 extra=
    case $tag in
        O) ;;
        B) extra="--gestione-sessioni costo";;
        X) extra="--anticipa si --gestione-sessioni costo";;
        *) exit 2;;
    esac
    echo "== $tag$rip $target $(date -Is) carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "${MP[@]}" --lista "$list" --solo "$target" --etichetta "$tag$rip" \
        --crea-opzioni "--politica pn --finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio --dividi utile" \
        --esegui-opzioni "--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400 $extra" \
        --uscita "$OUT/${target}_${tag}${rip}" > "$OUT/${target}_${tag}${rip}.log" 2>&1
    tail -n 3 "$OUT/${target}_${tag}${rip}.log"
}
awk 'NF && $1 !~ /^#/ {$8=13; print}' manager/bench/minipilota_scala_lunga.txt > "$SCRATCH/lunga13.txt"
L="$SCRATCH/lunga13.txt"
corsa O 1 P20_0W "$L"
corsa B 1 P20_0W "$L"
corsa X 1 P20_0W "$L"
corsa X 2 P20_0W "$L"
corsa B 2 P20_0W "$L"
corsa O 2 P20_0W "$L"
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md"
cat "$OUT/riassunto.md"
python3 -I -B manager/bench/gestore3_analizza.py "$OUT"/P*_* > "$OUT/diagnosi.json" || true
# ---- the manager's own cost (one core, after the runs): fixed points before/after, selection, state
prof() {   # prof <name> <timeout s> <args...>
    local nome=$1 t=$2; shift 2
    timeout "$t" python3 -I -B manager/bench/gestore3_profilo.py --manager manager "$@" \
        > "$OUT/profilo_$nome.json" 2> "$OUT/profilo_$nome.err" || echo "$nome: oltre ${t} s o errore" >> "$OUT/profilo_limiti.txt"
    echo "$nome: $(tail -n 1 "$OUT/profilo_$nome.json")"
}
prof chain_1e4_scansioni 120 --shape chain --nodes 10000 --scansioni
prof chain_1e5_scansioni 120 --shape chain --nodes 100000 --scansioni
prof chain_1e5 120 --shape chain --nodes 100000
prof chain_1e6 300 --shape chain --nodes 1000000 --profile "$OUT/profilo_chain_1e6.txt"
prof frontiera_1e6 300 --shape frontier --nodes 1000000 --decisions 4 --flag-only --profile "$OUT/profilo_frontiera_1e6.txt"
prof stato_1e6 600 --shape state --nodes 1000000
cat "$OUT"/profilo_*.json 2>/dev/null | grep -v '"stage"' || true
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
