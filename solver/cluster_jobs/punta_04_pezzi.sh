# docs/worklog/ENGINE_DIAGNOSIS.md, job 4 (label punta or puntab, SOL_FULLDB=1, 28 cores): search guidance.
#     The ladder from 14 to 24 pieces (solver/tests/scala_posizioni.txt), one job each of 10^8
#     expansions, with the recommended options (`racc`, as job punta_01 but with the solver of
#     the working copy) and with the proof number scaled by the pieces above the database
#     (--lab-pezzi a/b: 3/2, 2/1, 3/1), and with epsilon 1/2 instead of 1/4 (`e12`);
# Counters are deterministic (the node may be shared); the times are of 26 processes on one node.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
V="$X/pezzi-verify"
if [ ! -x "$V" ]; then
  cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
  cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
  cp "$SCRATCH/b-verify/dama_verify" "$V"
fi
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-pezzi"
S="$X/punta-pezzi"
sha256sum "$S" | tee "$OUT/binari.sha256"
"$S" selftest egdb_raw/tests/data/vectors.tsv | tail -1
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
# the jobs of the ladder that are not easy: 14-24 pieces, not solved by one job within 5 10^6 expansions
python3 - solver/tests/scala_posizioni.txt > "$SCRATCH/scala.txt" <<'PY'
import sys
for l in open(sys.argv[1]):
    if l.startswith("#") or not l.strip():
        continue
    riga, _, nota = l.partition("  #")
    esito, esp = nota.split()
    if riga.startswith("P12_") or (esito != "IGNOTO" and int(esp) <= 5000000):
        continue
    print(riga.rstrip())
PY
wc -l "$SCRATCH/scala.txt"
# GIRO=1: the first screening (job 36698): pn scaled by pieces, epsilon 1/2.
# GIRO=2: the second one: dn scaled as well (--lab-pezzi-dn), on top of the two best of the first.
# GIRO=3: held-out check: a NEW ladder (other seeds, never used to choose anything), 14-24 pieces,
#         every job, recommended options against the two symmetric variants.
GIRO=3
if [ "$GIRO" = 3 ]; then
  : > "$SCRATCH/scala.txt"
  for spec in "14 30 100" "16 20 80" "18 16 60" "20 12 40" "22 8 30" "24 4 10"; do
    set -- $spec
    "$S" campiona-gioco 6 $2 $3 $((222400 + $1)) $1 $1 4 0 > "$SCRATCH/cand_$1.txt" || echo "campiona-gioco $1: meno di 6 posizioni"
    i=0
    while read -r fen plies pieces dw dk; do
      for g in W B; do
        echo "Q$1_$i$g $fen $g indizi completo - 100000000 tabella=4096 secondi=600 gruppo=p$1" >> "$SCRATCH/scala.txt"
      done
      i=$((i + 1))
    done < "$SCRATCH/cand_$1.txt"
  done
  cp "$SCRATCH/scala.txt" "$OUT/scala_tenuta_da_parte.txt"
  wc -l "$SCRATCH/scala.txt"
  NOMI="racc p32d32 p21d21"
  VARIANTI=(--variante "racc=$S;$RACC" --variante "p32d32=$S;$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
            --variante "p21d21=$S;$RACC --lab-pezzi 2/1 --lab-pezzi-dn 2/1")
elif [ "$GIRO" = 1 ]; then
  NOMI="racc p32 p21 p31 e12"
  VARIANTI=(--variante "racc=$S;$RACC" --variante "p32=$S;$RACC --lab-pezzi 3/2" --variante "p21=$S;$RACC --lab-pezzi 2/1"
            --variante "p31=$S;$RACC --lab-pezzi 3/1" --variante "e12=$S;${RACC/1\/4/1\/2}")
else
  NOMI="p32 p32d32 p32d21 p21d32 p21d21"
  VARIANTI=(--variante "p32=$S;$RACC --lab-pezzi 3/2" --variante "p32d32=$S;$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
            --variante "p32d21=$S;$RACC --lab-pezzi 3/2 --lab-pezzi-dn 2/1" --variante "p21d32=$S;$RACC --lab-pezzi 2/1 --lab-pezzi-dn 3/2"
            --variante "p21d21=$S;$RACC --lab-pezzi 2/1 --lab-pezzi-dn 2/1")
fi
echo "== scala $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/tests/lab1_banco.py --lista "$SCRATCH/scala.txt" --verify "$V" \
  "${VARIANTI[@]}" \
  --paralleli 26 --json "$OUT/pezzi.json" --tmp "$SCRATCH" > "$OUT/pezzi.log" 2>&1
echo "scala rc=$? $(date +%T)"
python3 - "$OUT/pezzi.json" $NOMI <<'PY'
import json, sys, collections
rows = json.load(open(sys.argv[1]))["rows"]
bad = [r for r in rows if "error" in r or (r["verify"] and not r["verify"]["ok"])]
print("errori o certificati rifiutati:", len(bad))
by = collections.defaultdict(dict)
for r in rows:
    by[r["job"]][r["variant"]] = r
vs = sys.argv[2:]
def sol(r): return r["esito"] in ("NON_PERDE", "PERDE", "PERDE_INDIZIO")
def esp(r): return int((r["stats"] or {}).get("espansioni", 0))
print("gruppo variante lavori risolti NON_PERDE PERDE_INDIZIO  somma_esp_sui_comuni_a_tutte(M)  mediana_esp_risolti(M)")
groups = sorted({r["group"] for r in rows}, key=lambda s: int(s[1:])) + ["tutti"]
for g in groups:
    jobs = [j for j in by if g == "tutti" or by[j][vs[0]]["group"] == g]
    comuni = [j for j in jobs if all(v in by[j] and sol(by[j][v]) for v in vs)]
    for v in vs:
        rs = [by[j][v] for j in jobs if v in by[j]]
        s = sorted(esp(r) for r in rs if sol(r))
        print(g, v, len(rs), len(s), sum(r["esito"] == "NON_PERDE" for r in rs), sum(r["esito"] == "PERDE_INDIZIO" for r in rs),
              "%.1f" % (sum(esp(by[j][v]) for j in comuni) / 1e6), "%.2f" % (s[len(s) // 2] / 1e6) if s else "-")
print("lavoro " + " ".join(vs))
for j in sorted(by):
    print(j, " ".join("%s:%.1fM" % (by[j][v]["esito"][:2], esp(by[j][v]) / 1e6) if v in by[j] else "-" for v in vs))
PY
pgrep -fa "punta-pezzi|pezzi-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
