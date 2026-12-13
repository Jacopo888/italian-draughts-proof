# docs/worklog/PARALLEL_SAMPLE.md: the pilot's hard exits as single parallel jobs (label camp, SOL_FULLDB=1,
# 28 cores, 200 GB, sent with scripts/cluster/sol_lungo.sh). Parameters in tools/camp/_carico/parametri.json
# and queue in tools/camp/_carico/coda.txt (book-derived, git-ignored). Builds dama_solver_par and
# dama_verify of this tree into $BUILD/camp (reused while the sources do not change), then runs
# tools/camp/campione.py: round 1 two lanes of 14 cores, round 2 one lane of 28. The registry of finished
# exits is persistent ($BUILD/camp/registro_<tag>.jsonl): a resumed job does not redo an exit.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 ]]
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
C=$BUILD/camp; mkdir -p "$C"
HS=$(find solver verify core egdb egdb_raw -type f \( -name '*.cpp' -o -name '*.hpp' -o -name '*.h' -o -name '*.c' \
     -o -name 'CMakeLists.txt' -o -name '*.cmake' \) | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-64)
if [[ -x $C/dama_solver_par && -x $C/dama_verify && "$(cat "$C/sorgenti" 2>/dev/null)" == "$HS" ]]; then
    echo "binari riusati: sorgenti $HS"
else
    echo "compilazione: sorgenti $HS"
    cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-solver" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
    cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
    cp "$SCRATCH/b-solver/dama_solver_par" "$SCRATCH/b-verify/dama_verify" "$C/"
    echo "$HS" > "$C/sorgenti"
    grep -c 'warning:' "$OUT/build.log" || true
fi
sha256sum "$C/dama_solver_par" "$C/dama_verify" tools/camp/_carico/coda.txt tools/camp/_carico/parametri.json | tee "$OUT/binari.sha256"
free -g | head -2; df -h "$SCRATCH" | tail -1
python3 -IB - "$C" "$OUT" "$SCRATCH" "$DAMA_EGDB_FULL" > "$OUT/piano.json" <<'FINE'
import json, sys
c, out, scratch, db = sys.argv[1:5]
p = json.load(open("tools/camp/_carico/parametri.json"))
p.update(solver=c + "/dama_solver_par", verify=c + "/dama_verify", db=db, indice=scratch + "/egdb_indice.img",
         scratch=scratch + "/uscite", tieni=c + "/rifiutati", coda="tools/camp/_carico/coda.txt",
         registro=c + "/registro_%s.jsonl" % p["nome"], registro_copia=out + "/registro.jsonl",
         avanzamento=out + "/avanzamento.txt")
print(json.dumps(p, indent=1))
FINE
cat "$OUT/piano.json"
python3 -IB tools/camp/campione.py "$OUT/piano.json" > "$OUT/campione.log" 2>&1 || echo "campione.py rc=$?"
tail -5 "$OUT/campione.log"
cp "$C/registro_$(python3 -c 'import json;print(json.load(open("tools/camp/_carico/parametri.json"))["nome"])').jsonl" "$OUT/registro_completo.jsonl" || true
ls "$C/rifiutati" 2>/dev/null && echo "ATTENZIONE: certificati rifiutati conservati in $C/rifiutati"
pgrep -fa "$C/dama_solver_par|$C/dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
