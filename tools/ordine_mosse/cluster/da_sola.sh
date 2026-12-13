# docs/worklog/MOVE_ORDERING.md 8.8, the "cost alone" of every move of X at the 74 nodes (label ordine,
# SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores, sol_lungo.sh).  One solver job per target (mode indizi,
# recommended worker options, database 2-10); only expansion counts are measured (no repetition,
# no empty node needed; certificates are not checked).
#   stage A: every target, budget 10^8, 28 jobs at once;
#   check:   4 targets closed in A run again at 10^9 (the search must not depend on the budget);
#   stage B: the targets still open after A, budget 10^9, 24 jobs at once (memory: growing table up
#            to 4 GiB each); a target that closes in A closes the same at 10^9, so A + B is one cap of
#            10^9 for every target.
# Resume: every target is appended to $OUT/registro.jsonl when it ends; a later job of the same label
# skips what the registries of the earlier jobs ($R/out/*/registro.jsonl) already hold.
# The list tools/ordine_mosse/_carico_da_sola/bersagli.txt is book-derived and git-ignored.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
FINE=$(( $(date +%s) + ${DA_SOLA_MINUTI:-1440} * 60 ))   # no target starts after this (walltime guard)
X="$BUILD/bin"
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
cp "$SCRATCH/b-verify/dama_verify" "$X/ordine-verify"
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/ordine-verify" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/ordine-solver"
S="$X/ordine-solver"
L=tools/ordine_mosse/_carico_da_sola/bersagli.txt
REG="$OUT/registro.jsonl"
PREC="$(dirname "$OUT")/*/registro.jsonl"
touch "$REG"
sha256sum "$S" "$L" | tee "$OUT/binari.sha256"
wc -l "$L"
misura() {   # $PREC is a glob: passed quoted, expanded by the Python script
  python3 -I -B tools/ordine_mosse/da_sola.py --lista "$L" --solver "$S" --db "$FULL" --registro "$REG" \
    --precedenti "$PREC" --tmp "$SCRATCH" --fine "$FINE" "$@"
}
echo "== stadio A $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
misura --stadio A --budget 100000000 --paralleli "$NCPUS" > "$OUT/stadio_A.log" 2>&1
echo "stadio A rc=$? $(date +%T)"; pkill -f ordine-solver
echo "== controllo $(date +%T)"
misura --stadio C --budget 1000000000 --controllo 4 --budget-controllo 1000000000 --paralleli 4 > "$OUT/controllo.log" 2>&1
echo "controllo rc=$? $(date +%T)"; pkill -f ordine-solver
echo "== stadio B $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
misura --stadio B --budget 1000000000 --solo-aperti --paralleli 24 > "$OUT/stadio_B.log" 2>&1
echo "stadio B rc=$? $(date +%T)"; pkill -f ordine-solver
python3 -I -B - "$PREC" <<'PY'
import collections, glob, json, sys
rs = [json.loads(l) for p in glob.glob(sys.argv[1]) for l in open(p) if l.strip()]
c = collections.Counter((r["stadio"], r["esito"], "errore" in r) for r in rs)
for k, v in sorted(c.items()):
    print("riepilogo", k, v)
PY
pgrep -fa "ordine-solver" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
