# docs/CAMPAGNA.md 7.2, second job (label campagna, SOL_FULLDB=1 SOL_HOST=cpu02, 28 cores, 120 min,
# 190 GB, sol_job.sh).  Two things the first job (36964) did not show:
#   A: the SIGKILL of the driver in the middle of stage 1 (in 36964 a shell bug killed it before
#      the first launch): 11 exits, kill after 5 proved, restart, ONE certificate checked alone;
#   R: the fallback on real data.  _libro_carico/campagna/ripiego_W2 is the main state of White's
#      skeleton after the results of 36964 were merged, its two failed exits forbidden
#      (`politica --applica`) and the skeleton rebuilt from the book on the laptop (`ripiega`, local
#      mode: generation 2, one X move changed, 13 new exits).  Here stage 1 runs on the 13 new exits
#      and on the 11 exits of A, which the ledger already gives as proved: they must not be run.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
T0=$(date +%s)
{
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-verify" --target dama_verify &&
cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-egdb" --target egdb_tool &&
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify" &&
cmake --build "$SCRATCH/b-solver" --target dama_solver
} > "$OUT/build.log" 2>&1 || { echo "build fallita"; tail -30 "$OUT/build.log"; exit 1; }
V="$SCRATCH/b-verify/dama_verify"; S="$SCRATCH/b-solver/dama_solver"; E="$SCRATCH/b-egdb/egdb_tool"
echo "compilato in $(( $(date +%s) - T0 )) s"
sha256sum "$S" "$V" "$E" _libro_carico/campagna/prova_A.txt _libro_carico/campagna/ripiego_W2/registro.log | tee "$OUT/binari.sha256"
C=(python3 -I -B campagna/campagna.py)
EX=(--risolutore "$S" --verificatore "$V" --egdb-tool "$E" --db "$FULL")
K="$SCRATCH/campagna"
mkdir -p "$K"
non_perde() { local n; n=$(grep -c ' ESITO .* NON_PERDE ' "$1/registro.log" 2>/dev/null); echo "${n:-0}"; }
orfani() { pgrep -f "$S|$V" | wc -l; }
avvii() { awk '$3 == "avvio" {n[$5]++} END {for (u in n) print n[u], u}' "$1/lanci.log" | sort -k2; }

# ------------------------------------------------------------------ A
echo "== A $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
"${C[@]}" crea "$K/A" --scheletro _libro_carico/campagna/prova_A.txt
"${C[@]}" esegui "$K/A" --fase 1 --processi 24 "${EX[@]}" > "$OUT/A_esegui1.log" 2>&1 &
P=$!
while kill -0 $P 2>/dev/null && [ "$(non_perde "$K/A")" -lt 5 ]; do sleep 1; done
kill -9 $P 2>/dev/null; wait $P 2>/dev/null
echo "A: driver ucciso alle $(date +%T) con $(non_perde "$K/A") uscite dimostrate; in volo: $(orfani) processi"
sleep 3
echo "A: processi rimasti 3 s dopo: $(orfani)"
mkdir -p "$OUT/A"
cp "$K/A/registro.log" "$OUT/A/registro_alla_uccisione.log"; cp "$K/A/lanci.log" "$OUT/A/lanci_alla_uccisione.log"
ls "$K/A/lavori" > "$OUT/A/lavori_alla_uccisione.txt"
"${C[@]}" esegui "$K/A" --fase 1 --processi 24 "${EX[@]}" > "$OUT/A_esegui2.log" 2>&1
echo "A: ripresa codice $?"; cat "$K/A/riassunto.txt"
echo "A: avvii per uscita (dimostrate prima dell'uccisione: devono essere 1)"
avvii "$K/A" | tee "$OUT/A/avvii.txt"
grep ripreso "$K/A/lanci.log" || echo "A: nessuna cartella finita senza esito da riprendere"
"${C[@]}" componi "$K/A" --verificatore "$V" --db "$FULL" --esporta "$K/A.finale" | tee "$OUT/A_componi.txt"
SHA=$(awk '{ if ($2 == "COMPOSIZIONE") s = $3 } END { print s }' "$K/A/registro.log")
ls "$K/A.finale" | wc -l
"$V" cert --richiesta NON_PERDE W "$(awk '$1 == "radice" {print $2}' _libro_carico/campagna/prova_A.txt)" --db kingsrow2 "$FULL" \
    --pacchetto "$K/A.finale" "$K/A.finale/$SHA.txt" | tee "$OUT/A/verifica_a_mano.txt"
cp "$K/A/registro.log" "$K/A/lanci.log" "$K/A/riassunto.txt" "$OUT/A/"

# ------------------------------------------------------------------ R
echo "== R $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
cp -r _libro_carico/campagna/ripiego_W2 "$K/R" && rm -f "$K/R/LOCK"
"${C[@]}" stato "$K/R"
"${C[@]}" esegui "$K/R" --fase 1 --processi 24 "${EX[@]}" --specchio "$OUT/R" > "$OUT/R_esegui.log" 2>&1
echo "R: codice $?"; cat "$K/R/riassunto.txt"
echo "R: avvii (solo le 13 uscite nuove; le 11 di A gia' dimostrate nel registro, non lanciate)"
avvii "$K/R" | tee "$OUT/R/avvii.txt"
"${C[@]}" stato "$K/R" --uscite | cut -c1-220 | tee "$OUT/R/uscite.txt"
cp "$K/R/lanci.log" "$OUT/R/"
echo "processi rimasti: $(orfani)"
du -sh "$K"/*
echo FINITO
