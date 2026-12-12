# docs/SCHELETRI_DEL_LIBRO.md 7.1, confirming sample (label scheletri, SOL_FULLDB=1, SOL_HOST=cpu02):
# single jobs on the exits of the cost-optimal skeleton (closed floor -3) that are not exits of the
# current skeleton. Same as tools/libro/cluster/uscite_01_singoli.sh (mode indizi, recommended worker
# options + growing table, budget and table cap from the list: 10^8 and 4096 MiB as in
# USCITE_DAL_LIBRO 8.2, database 2-10, NON_PERDE certificates to the unmodified checker), with its
# own binary names and 24 parallel jobs by default (about 4 GiB of table + 2 GiB of archive each).
# Lists: tools/libro/_carico_uscite/liste_singoli (names, one per line; book-derived, git-ignored).
# A guard stops the bench USCITE_GUARDIA seconds after the start (the json is rewritten after
# every job). Only counters and outcomes matter (load independent).
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
GUARDIA=${USCITE_GUARDIA:-6300}
T0=$(date +%s)
X="$BUILD/bin"
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
cp "$SCRATCH/b-verify/dama_verify" "$X/scheletri-verify"
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/scheletri-verify" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/scheletri-solver"
S="$X/scheletri-solver"; V="$X/scheletri-verify"
# lists to run: those named in tools/libro/_carico_uscite/liste_singoli (one per line) if present,
# else every singoli*.txt; parallel jobs: tools/libro/_carico_uscite/paralleli if present, else NCPUS
if [ -f tools/libro/_carico_uscite/liste_singoli ]; then
  LISTE=$(sed 's|^|tools/libro/_carico_uscite/|' tools/libro/_carico_uscite/liste_singoli)
else LISTE=$(ls tools/libro/_carico_uscite/singoli*.txt); fi
PAR=$(cat tools/libro/_carico_uscite/paralleli 2>/dev/null || echo 24)
echo "liste: $LISTE; paralleli $PAR"
sha256sum "$S" "$V" $LISTE | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
OPZ="$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000"
for L in $LISTE; do
  n=$(basename "$L" .txt)
  RESTO=$(( GUARDIA - ($(date +%s) - T0) ))
  [ "$RESTO" -gt 300 ] || { echo "guardia: $n non lanciata"; continue; }
  wc -l "$L"
  echo "== $n $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg) resto ${RESTO}s"
  timeout -s TERM "$RESTO" python3 -I -B solver/lab2/banco.py --lista "$L" --verify "$V" --variante "p32c=$S;$OPZ" \
    --paralleli "$PAR" --json "$OUT/$n.json" --tmp "$SCRATCH" > "$OUT/$n.log" 2>&1
  echo "$n rc=$? $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  pkill -f scheletri-solver; pkill -f scheletri-verify
  grep -c . "$OUT/$n.log"
  tail -2 "$OUT/$n.log"
done
pgrep -fa "scheletri-solver|scheletri-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
