# docs/worklog/ENGINE_DIAGNOSIS.md, job 7 (label punta, SOL_FULLDB=1, 28 cores, idle node): the manager's
# options one on top of the other, on targets that close within minutes.
#   base    solver before this pass, configuration recommended before it;
#   nuovo   solver of the working copy: --resoconto leggero --perdite indizio;
#   ered    nuovo + --eredita si (what an unsolved job proved goes to the next chain / the children);
#   utile   ered + --dividi utile (split only when at least two children are open);
#   spec    utile + --speculazione si (idle slots split the best node that has a job in flight);
#   utile8, spec8   as utile and spec with the largest budget of a job at 8 B0 instead of 32 B0;
#   alt1, alt2, alt3  nuovo + --alternative K (where X moves only the K best moves receive work):
#           a NEGATIVE result (jobs 36710, 36712); the option has been REMOVED from the manager, these
#           configurations are kept as the record of what was run and no longer start;
#   radice  one job from the root first (depth 0, one chain up to 256 B0), split only when useful.
# GIRO=1: job 36705 (base nuovo ered utile spec).  Jobs 36710 and 36712 ran "alt1 alt2 alt3 radice" and
# "nuovo alt1 alt2 alt3"; today GIRO=2 runs radice, GIRO=3 nuovo and radice.
# PUNTA_BERSAGLI / PUNTA_CONF choose targets and configurations (defaults below).
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
# checker and egdb_tool: those of punta_01_diagnosi.sh (label punta) or of punta_03_rete.sh (any label)
V="$X/punta-verify"; E="$X/punta-egdb_tool"; S0="$X/punta-base"
[ -x "$V" ] || V="$X/rete-verify"
[ -x "$E" ] || E="$X/rete-egdb_tool"
[ -x "$V" ] && [ -x "$E" ] || { echo "mancano i binari di punta_01_diagnosi.sh o di punta_03_rete.sh"; exit 1; }
[ -x "$S0" ] || echo "manca punta-base: la configurazione base non si puo' eseguire su questa etichetta"
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-politiche"
S1="$X/punta-politiche"
sha256sum "$S0" "$S1" "$V" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096" --tmp "$SCRATCH/mp"
    --compatta)
CB="--politica pn --finestra 168 --continuazione si --catena 4"
G="--esecutore servizio --istantanea 20000 --memoria-gb 180 --sessioni 400"
corsa() {  # <conf> <bersaglio>
  local conf=$1 t=$2 s=$S1 c f=32
  case $conf in
    base) s=$S0; c="$CB";;
    nuovo) c="$CB --resoconto leggero --perdite indizio";;
    ered) c="$CB --resoconto leggero --perdite indizio --eredita si";;
    utile) c="$CB --resoconto leggero --perdite indizio --eredita si --dividi utile";;
    spec) c="$CB --resoconto leggero --perdite indizio --eredita si --dividi utile --speculazione si";;
    alt1) c="$CB --resoconto leggero --perdite indizio --alternative 1";;
    alt2) c="$CB --resoconto leggero --perdite indizio --alternative 2";;
    alt3) c="$CB --resoconto leggero --perdite indizio --alternative 3";;
    radice) f=256; c="--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile --profondita 0";;
    utile8) f=8; c="$CB --resoconto leggero --perdite indizio --eredita si --dividi utile";;
    spec8) f=8; c="$CB --resoconto leggero --perdite indizio --eredita si --dividi utile --speculazione si";;
    *) echo "configurazione sconosciuta $conf"; return;;
  esac
  echo "== $conf $t $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --budget-max-fattore $f --solver "$s" --lista manager/bench/minipilota_scala.txt --solo "$t" --crea-opzioni "$c" --esegui-opzioni "$G" \
    --etichetta "$conf" --uscita "$OUT/${t}_$conf" > "$OUT/${t}_$conf.log" 2>&1
  grep -E "codice|isolata" "$OUT/${t}_$conf.log" | cut -c1-170
}
GIRO=1
if [ "$GIRO" = 1 ]; then CONFS="base nuovo ered utile spec"; elif [ "$GIRO" = 2 ]; then CONFS="radice"; else CONFS="nuovo radice"; fi
for t in ${PUNTA_BERSAGLI:-P18_0W P18_5W P22_0B P22_2W}; do
  for conf in $CONFS; do
    corsa $conf $t
  done
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md" 2>&1
cat "$OUT/riassunto.md"
pgrep -fa "punta-base|punta-politiche|punta-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
