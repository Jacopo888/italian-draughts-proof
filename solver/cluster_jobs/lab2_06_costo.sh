# docs/worklog/LAB_2_LEARNED_ESTIMATES.md, second iteration: the cost per expansion of the model
# (label lab2, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores, idle node).
#   - Release binary: 24 validation jobs at 18-22 pieces (solver/lab2/validazione.txt), 2*10^7
#     expansions, p32 (piece rule) and modello (laboratory 1 + model), twice (A B then B A order
#     of the two runs), 24 processes, one per physical core: CPU microseconds per expansion,
#     ratio modello / p32 per job (same position, same budget);
#   - SOLVER_PROFILE binary: the same jobs once, section timers (ns per expansion per section).
# MODELLO / TAU: the model under test (the value left is the last launch).
set -uo pipefail
MODELLO=solver/lab2/modello.txt
TAU=3/8
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; V="$X/lab2-verify"
[ -x "$V" ] || { echo "manca $V"; exit 1; }
for kind in rel prof; do
  extra=""; [ $kind = prof ] && extra="-DSOLVER_PROFILE=ON"
  cmake -S solver -B "$SCRATCH/b-$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" $extra > "$OUT/b_$kind.log" 2>&1 &&
  cmake --build "$SCRATCH/b-$kind" --target dama_solver >> "$OUT/b_$kind.log" 2>&1 || { echo "build $kind fallita"; tail -30 "$OUT/b_$kind.log"; exit 1; }
done
S="$SCRATCH/b-rel/dama_solver"; SP="$SCRATCH/b-prof/dama_solver"
cp "$S" "$X/lab2-solver"
sha256sum "$S" "$SP" "$MODELLO" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
grep -E '^V(18|20|22)_[0-3][WB] ' solver/lab2/validazione.txt | sed 's/ 30000000 / 20000000 /' > "$SCRATCH/costo.txt"
wc -l "$SCRATCH/costo.txt"
for rep in 1 2; do
  echo "== rilascio $rep $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  python3 -I -B solver/lab2/banco.py --lista "$SCRATCH/costo.txt" --verify "$V" \
    --variante "p32=$S;$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2" --variante "modello=$S;$RACC --lab2-modello $SRC/$MODELLO --lab2-tau $TAU" \
    --paralleli 24 --json "$OUT/costo_$rep.json" --tmp "$SCRATCH" > "$OUT/costo_$rep.log" 2>&1
done
echo "== profilo $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/lab2/banco.py --lista "$SCRATCH/costo.txt" --verify "$V" \
  --variante "p32=$SP;$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2" --variante "modello=$SP;$RACC --lab2-modello $SRC/$MODELLO --lab2-tau $TAU" \
  --paralleli 24 --json "$OUT/profilo.json" --tmp "$SCRATCH" > "$OUT/profilo.log" 2>&1
python3 - "$OUT" <<'PY'
import json, math, sys, collections
o = sys.argv[1]
def load(p):
    by = collections.defaultdict(dict)
    for r in json.load(open(p))["rows"]:
        by[r["job"]][r["variant"]] = r
    return by
esp = lambda r: int((r["stats"] or {}).get("espansioni", 0))
for rep in (1, 2):
    by = load("%s/costo_%d.json" % (o, rep))
    rat, same = [], 0
    for j, d in by.items():
        a, b = d["p32"], d["modello"]
        if esp(a) >= 10**6 and esp(b) >= 10**6:
            rat.append((b["cpu"] / esp(b)) / (a["cpu"] / esp(a)))
    us = lambda v: sorted(1e6 * d[v]["cpu"] / esp(d[v]) for d in by.values() if esp(d[v]) >= 10**6)
    print("ripetizione %d: lavori %d, us/esp mediana p32 %.3f modello %.3f, media geom. rapporto modello/p32 %.3f (min %.3f max %.3f)" % (
        rep, len(rat), us("p32")[len(rat) // 2], us("modello")[len(rat) // 2], math.exp(sum(map(math.log, rat)) / len(rat)), min(rat), max(rat)))
by = load(o + "/profilo.json")
for v in ("p32", "modello"):
    tot = collections.Counter(); e = 0; hz = 0
    for d in by.values():
        r = d[v]
        if "profilo" not in r: continue
        hz = r["profilo"].get("hz", hz)
        e += esp(r)
        for k, c in r["profilo"].items():
            if k != "hz": tot[k] += c
    print(v, "ns per espansione per sezione:", " ".join("%s %.0f" % (k, 1e9 * c / hz / e) for k, c in tot.most_common() if 1e9 * c / hz / e >= 5),
          "totale %.0f" % (1e9 * sum(tot.values()) / hz / e))
PY
pgrep -fa "dama_solver" | head -3 || echo "nessun processo rimasto"
echo FINITO
