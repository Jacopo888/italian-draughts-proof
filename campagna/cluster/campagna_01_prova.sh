# docs/CAMPAIGN.md 7.2: end-to-end test of the campaign driver on two small REAL sub-skeletons of
# White's cost-optimal skeleton (book-derived, git-ignored: _libro_carico/campagna/prova_{A,B}.txt).
# Label campagna, SOL_FULLDB=1 SOL_HOST=cpu02, 28 cores, 120 minutes, 190 GB, through sol_job.sh:
#   A: 11 exits, all closed by a single job in the confirming sample (job 36946): stage 1 with a
#      SIGKILL of the driver after 5 proved exits and a restart, then ONE certificate for the internal
#      node, checked by the unmodified checker in a folder holding only its closure (twice: by the
#      driver and by hand here);
#   B: 13 exits, 11 closed by a single job and 2 NOT closed at 10^8 in the sample: stage 1, then
#      stage 2 (the manager, recommended configuration, 20 minutes per exit, extended once if it
#      moves) with a SIGKILL of the driver during the first manager run and a restart; if both close,
#      ONE certificate as for A.
# Everything stays in $SCRATCH (deleted at the end): only small files go to $OUT.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
T0=$(date +%s)
resto() { echo $(( 115 * 60 - ($(date +%s) - T0) )); }
{
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-verify" --target dama_verify &&
cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-egdb" --target egdb_tool &&
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify" &&
cmake --build "$SCRATCH/b-solver" --target dama_solver
} > "$OUT/build.log" 2>&1 || { echo "build fallita"; tail -30 "$OUT/build.log"; exit 1; }
V="$SCRATCH/b-verify/dama_verify"; S="$SCRATCH/b-solver/dama_solver"; E="$SCRATCH/b-egdb/egdb_tool"
echo "compilato in $(( $(date +%s) - T0 )) s"
sha256sum "$S" "$V" "$E" _libro_carico/campagna/prova_A.txt _libro_carico/campagna/prova_B.txt | tee "$OUT/binari.sha256"
C=(python3 -I -B campagna/campagna.py)
G="python3 -I -B $SRC/manager/dama_gestore.py"
EX=(--risolutore "$S" --verificatore "$V" --gestore "$G" --egdb-tool "$E" --db "$FULL")
K="$SCRATCH/campagna"
mkdir -p "$K"
non_perde() { local n; n=$(grep -c ' ESITO .* NON_PERDE ' "$1/registro.log" 2>/dev/null); echo "${n:-0}"; }
orfani() { pgrep -f "$S|$V" | wc -l; }
radice() { awk '$1 == "radice" {print $2}' "$1"; }

verifica_a_mano() {   # $1 state: closure of the last composition, alone, unmodified checker
  local st=$1 d=$1.a_mano sha
  sha=$(awk '{ if ($2 == "COMPOSIZIONE") s = $3 } END { print s }' "$st/registro.log")
  [ -n "$sha" ] || { echo "nessuna composizione in $st"; return 1; }
  rm -rf "$d"; mkdir -p "$d"
  python3 -I -B - "$st" "$sha" "$d" <<'EOF'
import sys, os
sys.path.insert(0, "campagna")
from libcampagna import certificati
st, sha, d = sys.argv[1:]
ch = certificati.Pozzo(os.path.join(st, "certificati")).chiusura(sha)
n = certificati.esporta_chiusura(ch, d)
print("chiusura: %d file, %d byte" % (len(ch), n))
EOF
  ls -la "$d" | tee "$st.chiusura.txt"
  TV=(); [ -x /usr/bin/time ] && TV=(/usr/bin/time -v)
  "${TV[@]}" "$V" cert --richiesta NON_PERDE W "$(radice "$st/scheletri/"*.txt)" --db kingsrow2 "$FULL" \
      --pacchetto "$d" "$d/$sha.txt" > "$st.verifica_a_mano.txt" 2> "$st.verifica_a_mano.tempo"
  echo "verifica a mano codice $?: $(head -3 "$st.verifica_a_mano.txt" | tr '\n' ' ')"
  grep -E "Maximum resident|Elapsed" "$st.verifica_a_mano.tempo"
}

salva() {   # small files of a state to $OUT
  local st=$1 o=$OUT/$(basename "$1")
  mkdir -p "$o"
  cp "$st"/registro.log "$st"/riassunto.txt "$st"/lanci.log "$st"/CONFIG.json "$o"/ 2>/dev/null
  cp "$st"/verifica_finale.log "$o"/ 2>/dev/null
  cp "$st".chiusura.txt "$st".verifica_a_mano.* "$o"/ 2>/dev/null
  for g in "$st"/gestori/*; do
    [ -d "$g" ] || continue
    mkdir -p "$o/gestori/$(basename "$g")"
    cp "$g"/traiettoria.tsv "$g"/disco.txt "$g"/minuti "$g"/crea.log "$g"/verifica.log "$o/gestori/$(basename "$g")/" 2>/dev/null
    [ -f "$g/stato/rapporto.txt" ] && cp "$g/stato/rapporto.txt" "$o/gestori/$(basename "$g")/"
  done
  ls -la "$st/certificati" > "$o/pozzo.txt" 2>/dev/null
}

# ------------------------------------------------------------------ A
echo "== A $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
"${C[@]}" crea "$K/A" --scheletro _libro_carico/campagna/prova_A.txt
"${C[@]}" esegui "$K/A" --fase 1 --processi 24 "${EX[@]}" --specchio "$OUT/A_vivo" > "$OUT/A_esegui1.log" 2>&1 &
P=$!
while kill -0 $P 2>/dev/null && [ "$(non_perde "$K/A")" -lt 5 ]; do sleep 2; done
kill -9 $P 2>/dev/null; wait $P 2>/dev/null
sleep 3
echo "A: driver ucciso con $(non_perde "$K/A") uscite dimostrate; processi rimasti: $(orfani)"
cp "$K/A/registro.log" "$OUT/A_registro_alla_uccisione.log"
"${C[@]}" esegui "$K/A" --fase 1 --processi 24 "${EX[@]}" --specchio "$OUT/A_vivo" > "$OUT/A_esegui2.log" 2>&1
echo "A: ripresa codice $?"; cat "$K/A/riassunto.txt"
echo "A: avvii per uscita (1 = mai rifatto):"; awk '$3 == "avvio" {n[$5]++} END {for (u in n) print n[u], u}' "$K/A/lanci.log" | sort | uniq -c -w2
"${C[@]}" componi "$K/A" --verificatore "$V" --db "$FULL" --esporta "$K/A.finale" | tee "$OUT/A_componi.txt"
verifica_a_mano "$K/A"
salva "$K/A"

# ------------------------------------------------------------------ B
echo "== B $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg) resto $(( $(resto) / 60 )) min"
"${C[@]}" crea "$K/B" --scheletro _libro_carico/campagna/prova_B.txt --minuti2 20 --estensioni2 1 --campiona2 120
"${C[@]}" esegui "$K/B" --fase 1 --processi 24 "${EX[@]}" --specchio "$OUT/B_vivo" > "$OUT/B_esegui1.log" 2>&1
echo "B fase 1 codice $?"; cat "$K/B/riassunto.txt"
"${C[@]}" esegui "$K/B" --fase 2 "${EX[@]}" --specchio "$OUT/B_vivo" > "$OUT/B_esegui2.log" 2>&1 &
P=$!
sleep 480
kill -9 $P 2>/dev/null; wait $P 2>/dev/null
sleep 5
echo "B: driver ucciso durante il gestore ($(date +%T)); processi rimasti: $(orfani)"
cp "$K/B/registro.log" "$OUT/B_registro_alla_uccisione.log"
for g in "$K/B"/gestori/*; do cat "$g/minuti" 2>/dev/null; tail -2 "$g/traiettoria.tsv" 2>/dev/null; done
# the restart may not run past the job's end (SIGTERM: the driver stops the manager cleanly)
echo "B: ripresa, al piu' $(( ($(resto) - 240) / 60 )) minuti"
timeout -s TERM $(( $(resto) - 240 )) "${C[@]}" esegui "$K/B" --fase 2 "${EX[@]}" --specchio "$OUT/B_vivo" > "$OUT/B_esegui3.log" 2>&1
echo "B: ripresa codice $?"; cat "$K/B/riassunto.txt"
"${C[@]}" stato "$K/B" --uscite | cut -c1-200
if "${C[@]}" componi "$K/B" --verificatore "$V" --db "$FULL" --esporta "$K/B.finale" | tee "$OUT/B_componi.txt"; then
  verifica_a_mano "$K/B"
fi
salva "$K/B"
echo "processi rimasti: $(orfani)"
du -sh "$K"/* 2>/dev/null
echo FINITO
