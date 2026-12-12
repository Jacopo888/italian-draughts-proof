# Chain profile, job 2 (label catena): solver of commit 512337a plus the
# `servizio` subcommand (servizio.patch), production build; equivalence of
# servizio and risolvi on 80 jobs; mini-pilot base set (minipilota.txt) in three
# configurations: prima (the manager before this work: one process per job,
# serial checks, every child certificate), gestore (manager-only fixes: checks
# in the pool, children only for nodes of G), dopo (plus the fork server).
# Run with SOL_FULLDB=1.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
command -v patch > /dev/null || { echo "manca patch"; exit 1; }
if [ ! -x "$X/catena-solver-sv" ]; then
  H="$SCRATCH/head"; mkdir -p "$H"; tar -xf manager/bench/cluster/head.tar -C "$H"
  (cd "$H" && patch -p1 < "$SRC/manager/bench/cluster/servizio.patch")
  VERIFY_EXE="$X/catena-verify" sh "$H/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-sv" cascadelake lto pgo > "$OUT/b_solver_sv.log" 2>&1
  cp "$SCRATCH/b-sv/dama_solver" "$X/catena-solver-sv"
fi
S="$X/catena-solver-sv"; V="$X/catena-verify"; E="$X/catena-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
"$S" selftest egdb_raw/tests/data/vectors.tsv | tail -1
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"

echo "== servizio contro risolvi $(date)"
python3 -I -B manager/bench/confronta_servizio.py --solver "$S" --db "$FULL" --lista manager/bench/candidati.txt \
  --solo p001,p005,p009,p012,p015,p016,p020,p026,p030,p037,p041,p048,p052,p054,p056,p061,p064,p068,p072,p083 \
  --variante costante= --variante "mobilita=--iniz mobilita" --budget 1000000 --mib-tabella 4096 \
  --paralleli "$NCPUS" --tmp "$SCRATCH/cs" > "$OUT/confronta_servizio.txt" 2>&1 || echo "confronta_servizio rc=$?"
tail -4 "$OUT/confronta_servizio.txt"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"

MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 4096 --tmp "$SCRATCH/mp")
for conf in prima gestore dopo; do
  case $conf in
    prima) O="--esecutore processo --verifica seriale --figli tutti";;
    gestore) O="--esecutore processo";;
    dopo) O="--esecutore servizio";;
  esac
  echo "== minipilota $conf ($O) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --lista manager/bench/minipilota.txt --esegui-opzioni "$O" --etichetta $conf --uscita "$OUT/mp_$conf" \
    > "$OUT/mp_$conf.log" 2>&1 || echo "minipilota $conf rc=$?"
  tail -8 "$OUT/mp_$conf.log"
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
