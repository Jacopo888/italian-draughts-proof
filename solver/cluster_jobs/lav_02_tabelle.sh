# Worker per job (docs/worklog/WORKER_PER_JOB_COST.md), job 2, label lavoratore, SOL_FULLDB=1:
# quick tests of the new code; fixed cost per job (huge pages for the server's
# index, huge pages for small tables); table size against solved fraction and
# time on hard roots (laboratory 1 set: openings, middle game, near the
# database; both goals as listed) at 10^6, 10^7, 10^8 expansions with the
# recommended options and the 2-10 database.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"

echo "== compilazione $(date)"
T="$SCRATCH/tree"; mkdir -p "$T"; tar -xf solver/cluster_jobs/lavoratore_base.tar -C "$T"
N="$SCRATCH/treenew"; cp -r "$T" "$N"; rm -rf "$N/solver"; cp -r "$SRC/solver" "$N/solver"
rm -f "$N/solver/cluster_jobs/lavoratore_base.tar"
V="$X/lav-verify"; B0="$X/lav-solver-base"
[ -x "$V" ] && [ -x "$B0" ] || { echo "mancano i binari del job 1"; exit 1; }
VERIFY_EXE="$V" sh "$N/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-new" cascadelake lto pgo > "$OUT/b_new.log" 2>&1
cp "$SCRATCH/b-new/dama_solver" "$X/lav-solver-2"
S2="$X/lav-solver-2"
sha256sum "$B0" "$S2" "$V" | tee "$OUT/binari.sha256"
"$S2" selftest "$T/egdb_raw/tests/data/vectors.tsv" | tail -1

echo "== test contatori_benchmark e lavoratore $(date)"
(cd "$SCRATCH/b-new" && DAMA_SOLVER_PROCESSI=8 ctest -R "^(contatori_benchmark|lavoratore)$" --output-on-failure) > "$OUT/test_rapidi.log" 2>&1 || echo "test rc=$?"
grep -E "tests passed|Passed|Failed|lavori|ERRORE|  [a-z].*: [0-9]" "$OUT/test_rapidi.log" | tail -14

echo "== servizio: pagine grandi dell'indice $(date)"
echo "" | DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=1 "$S2" servizio --db kingsrow2 "$FULL" 2>&1 | tail -2

OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
BANCO=(python3 -I -B solver/tests/banco_lavoratore.py --solver "$S2" --db "$FULL" --opzioni "$OPZ" --verify "$V" --memoria)

echo "== E. costo fisso per lavoro (candidati, 10^4 e 10^5) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
PR=()
for e in 4 5; do
  PR+=(--prova "e${e}_prima|1e$e|--mib-tabella 4096|SOLVER=$B0")
  PR+=(--prova "e${e}_t16|1e$e|--mib-tabella 16|")
  PR+=(--prova "e${e}_t16_noidx|1e$e|--mib-tabella 16|DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=0")
  PR+=(--prova "e${e}_t16_hp|1e$e|--mib-tabella 16|DAMA_SOLVER_PAGINE_GRANDI=1")
  PR+=(--prova "e${e}_t64|1e$e|--mib-tabella 64|")
  PR+=(--prova "e${e}_t64_hp|1e$e|--mib-tabella 64|DAMA_SOLVER_PAGINE_GRANDI=1")
done
"${BANCO[@]}" --lista manager/bench/candidati.txt --obiettivi W,B --paralleli "$NCPUS" --tmp "$SCRATCH/e" \
  --tsv "$OUT/e_fisso.tsv" "${PR[@]}" > "$OUT/e_fisso.log" 2>&1 || echo "E rc=$?"
tail -14 "$OUT/e_fisso.log"
rm -rf "$SCRATCH/e"

L=solver/tests/lab1_insieme.txt
CP=$(grep -E "gruppo=(apertura|medio|vicino)( |$)" "$L" | awk '{printf "%s%s:%s", (n++ ? "," : ""), $1, $3}')
echo "radici difficili: $(echo "$CP" | tr ',' '\n' | wc -l)"

echo "== F. tabella e budget, radici difficili, 10^6 e 10^7 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
PR=()
for t in 16 32 64 128 256 1024 4096; do PR+=(--prova "e6_t$t|1e6|--mib-tabella $t|"); done
for t in 64 128 256 512 1024 2048 4096; do PR+=(--prova "e7_t$t|1e7|--mib-tabella $t|"); done
PR+=(--prova "e7_t512np|1e7|--mib-tabella 512|DAMA_SOLVER_PAGINE_GRANDI=0")
PR+=(--prova "e6_t128hp|1e6|--mib-tabella 128|DAMA_SOLVER_PAGINE_GRANDI=1")
"${BANCO[@]}" --lista "$L" --coppie "$CP" --paralleli "$NCPUS" --tmp "$SCRATCH/f" --tsv "$OUT/f_e6e7.tsv" \
  --verifica --riferimento t4096 "${PR[@]}" > "$OUT/f_e6e7.log" 2>&1 || echo "F rc=$?"
tail -20 "$OUT/f_e6e7.log"
rm -rf "$SCRATCH/f"

echo "== G. tabella, radici difficili, 10^8 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
"${BANCO[@]}" --lista "$L" --coppie "$CP" --paralleli 24 --tmp "$SCRATCH/g" --tsv "$OUT/g_e8.tsv" \
  --verifica --riferimento t4096 \
  --prova "e8_t512|1e8|--mib-tabella 512|" --prova "e8_t1024|1e8|--mib-tabella 1024|" \
  --prova "e8_t2048|1e8|--mib-tabella 2048|" --prova "e8_t4096|1e8|--mib-tabella 4096|" > "$OUT/g_e8.log" 2>&1 || echo "G rc=$?"
tail -8 "$OUT/g_e8.log"
rm -rf "$SCRATCH/g"
echo "== fine $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
