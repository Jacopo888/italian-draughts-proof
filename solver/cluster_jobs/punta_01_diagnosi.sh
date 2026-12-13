# docs/worklog/ENGINE_DIAGNOSIS.md, job 1 (label punta, SOL_FULLDB=1, 28 cores): the starting point.
#  1. builds the checker, egdb_tool and the solver of the working copy as it was before this
#     pass (Release, like the comparisons of docs/worklog/WORKER_REVIEW.md) -> $BUILD/bin/punta-base;
#  2. the mini-pilot target l2 as ONE job from its root, mode indizi, both goals: what does the
#     worker itself say about the root?
#  3. a ladder of balanced positions from 12 to 24 pieces (campiona-gioco, 6 per rung, both
#     goals), one job each with the recommended options, 10^8 expansions, database 2-10,
#     --diagnosi si: how far does a single worker reach, and where do its expansions go?
#  4. the large mini-pilot targets that close (l1, l3, x1, x2) with the configuration
#     recommended before this pass, on the same binary: the "before" of the manager runs.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
cp "$SCRATCH/b-verify/dama_verify" "$X/punta-verify"
cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_egdb.log" 2>&1 &&
cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/b_egdb.log" 2>&1 || { echo "build egdb_tool fallita"; exit 1; }
cp "$SCRATCH/b-egdb/egdb_tool" "$X/punta-egdb_tool"
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/punta-verify" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-base"
S="$X/punta-base"; V="$X/punta-verify"; E="$X/punta-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
"$S" selftest egdb_raw/tests/data/vectors.tsv | tail -1
echo "carico dopo la compilazione: $(cut -d' ' -f1-3 /proc/loadavg)"
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"

# ---- 2. l2 from its root, one job per goal (background, one core each)
L2="W:W19,25,26,30,31,32:B3,4,7,8,9,10,24"
for g in W B; do
  ( /usr/bin/time -v "$S" risolvi --fen "$L2" --obiettivo $g --modo indizi --db kingsrow2 "$FULL" $RACC \
      --max-espansioni 200000000 --mib-tabella 4096 --diagnosi si --uscita "$SCRATCH/l2_$g" > "$OUT/l2_radice_$g.log" 2>&1
    cp "$SCRATCH/l2_$g/statistiche.txt" "$OUT/l2_radice_$g.statistiche.txt" 2>/dev/null
    cp "$SCRATCH/l2_$g/figli.txt" "$OUT/l2_radice_$g.figli.txt" 2>/dev/null
    cp "$SCRATCH/l2_$g/indizio.txt" "$OUT/l2_radice_$g.indizio.txt" 2>/dev/null
    cp "$SCRATCH/l2_$g/diagnosi.txt" "$OUT/l2_radice_$g.diagnosi.txt" 2>/dev/null ) &
done

# ---- 3. the ladder: one job per (position, goal)
: > "$OUT/scala_candidati.txt"
r=0
for spec in "12 30 120" "14 30 100" "16 20 80" "18 16 60" "20 12 40" "22 8 30" "24 4 10"; do
  set -- $spec
  "$S" campiona-gioco 6 $2 $3 $((111400 + $1)) $1 $1 4 0 > "$SCRATCH/cand_$1.txt" || echo "campiona-gioco $1: meno di 6 posizioni"
  i=0
  while read -r fen plies pieces dw dk; do
    for g in W B; do
      echo "P$1_$i$g $fen $g indizi completo - 100000000 tabella=4096 secondi=600 gruppo=p$1" >> "$OUT/scala_candidati.txt"
    done
    i=$((i + 1))
  done < "$SCRATCH/cand_$1.txt"
done
wc -l "$OUT/scala_candidati.txt"
python3 -I -B solver/tests/lab1_banco.py --lista "$OUT/scala_candidati.txt" --verify "$V" --diagnosi \
  --variante "racc=$S;$RACC --diagnosi si" --paralleli 26 --json "$OUT/scala.json" --tmp "$SCRATCH" > "$OUT/scala.log" 2>&1
echo "scala rc=$? $(date)"
wait
for g in W B; do head -3 "$OUT/l2_radice_$g.log"; grep -E "Elapsed|Maximum resident" "$OUT/l2_radice_$g.log"; done
python3 - "$OUT/scala.json" <<'PY'
import json, sys, collections
rows = json.load(open(sys.argv[1]))["rows"]
by = collections.defaultdict(list)
for r in rows:
    by[r["group"]].append(r)
print("gruppo lavori NON_PERDE PERDE_INDIZIO IGNOTO  mediana_espansioni_risolti  motivi_ignoto")
for g in sorted(by, key=lambda s: int(s[1:])):
    rs = by[g]
    es = collections.Counter(r["esito"] for r in rs)
    sol = sorted(int((r["stats"] or {}).get("espansioni", 0)) for r in rs if r["esito"] in ("NON_PERDE", "PERDE", "PERDE_INDIZIO"))
    mot = collections.Counter(r["result"].split()[1] if len(r["result"].split()) > 1 else "?" for r in rs if r["esito"] == "IGNOTO")
    print(g, len(rs), es.get("NON_PERDE", 0), es.get("PERDE_INDIZIO", 0), es.get("IGNOTO", 0),
          sol[len(sol) // 2] if sol else "-", dict(mot))
for r in sorted(rows, key=lambda r: r["job"]):
    st = r["stats"] or {}
    print(r["job"], r["esito"], r["result"][:30], "esp", st.get("espansioni"), "prime", st.get("prime_espansioni"),
          "prof", st.get("profondita_max"), "wall %.1f" % r["wall"], "ver", (r["verify"] or {}).get("line", "-")[:12],
          "ERR" if "error" in r else "")
PY

# ---- 4. the large targets that close, configuration recommended before this pass
echo "== minipilota base $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096" --tmp "$SCRATCH/mp"
    --compatta --budget-max-fattore 32)
C="--politica pn --finestra 168 --continuazione si --catena 4"
G="--esecutore servizio --istantanea 20000 --memoria-gb 180 --sessioni 400"
for rep in 1 2; do
  "${MP[@]}" --solver "$S" --lista manager/bench/minipilota_pilota_grandi.txt --solo l1,l3,x1,x2 \
    --crea-opzioni "$C" --esegui-opzioni "$G" --etichetta "base$rep" --uscita "$OUT/grandi_base$rep" > "$OUT/grandi_base$rep.log" 2>&1
  grep -E "codice|isolata" "$OUT/grandi_base$rep.log" | cut -c1-200
done
CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py "$OUT"/grandi_base1 "$OUT"/grandi_base2 > "$OUT/confronto.md" 2>&1
cat "$OUT/confronto.md"
pgrep -fa "punta-base|punta-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
