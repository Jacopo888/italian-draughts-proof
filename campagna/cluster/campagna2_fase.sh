# FUTURE COMMAND ONLY, NOT RUN (when written). docs/CAMPAIGN.md 12: ONE job of the campaign (NOT RUN: the owner has not given the go-ahead).
# Sent with scripts/cluster/sol_lungo.sh under the labels campagna-1 .. campagna-4 (one label per
# job slot: the wrappers allow one job per label), SOL_FULLDB=1 SOL_HOST=<the node of the shard>,
# 28 cores, up to 1800 minutes, 190 GB.  Restartable: sending the same job again resumes it.
#
# What the job does is in _libro_carico/campagna/lavori/<label>.txt (book-derived, git-ignored):
#     frammento <name of a shard folder under _libro_carico/campagna/frammenti/>
#     fase 1|2
#     processi <n>                      (stage 1: parallel single jobs; stage 2: ignored, 28)
#
# NEEDS (docs/CAMPAIGN.md 8, not in the wrappers today): a folder on the node's scratch that the
# wrapper does not delete at the end of the job, here $CAMPAGNA_DIR
# (proposed: /scratch_local/<user>/dama/campagna).  Without it the pool of certificates would be
# deleted with $SCRATCH at the end of every job.
set -uo pipefail
export ARCHIVIO=${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2}
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
KD=${ARCHIVIO:?manca ARCHIVIO: usare sol_campagna o definirlo come in docs/CAMPAIGN.md 12}
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-120}
TAG=campagna2
L=_libro_carico/campagna/lavori/$TAG.txt
[ -f "$L" ] || { echo "manca $L"; exit 2; }
FR=$(awk '$1 == "frammento" {print $2}' "$L"); FASE=$(awk '$1 == "fase" {print $2}' "$L")
PR=$(awk '$1 == "processi" {print $2}' "$L"); PR=${PR:-24}
# binaries kept in $BUILD/bin with the hash of their sources (rebuilt only when they change)
X="$BUILD/bin"
HS=$(find solver verify egdb_raw core egdb docs/REGOLE.md -type f \( -name '*.cpp' -o -name '*.cc' -o -name '*.h' \
     -o -name '*.hpp' -o -name 'CMakeLists.txt' -o -name '*.cmake' -o -name 'REGOLE.md' \) | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-64)
if [ "$(cat "$X/campagna.sorgenti" 2>/dev/null)" != "$HS" ]; then
  {
  cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-verify" --target dama_verify &&
  cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-egdb" --target egdb_tool &&
  cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/campagna-verify" &&
  cmake --build "$SCRATCH/b-solver" --target dama_solver
  } > "$OUT/build.log" 2>&1 || { echo "build fallita"; tail -30 "$OUT/build.log"; exit 1; }
  cp "$SCRATCH/b-verify/dama_verify" "$X/campagna-verify"; cp "$SCRATCH/b-egdb/egdb_tool" "$X/campagna-egdb_tool"
  cp "$SCRATCH/b-solver/dama_solver" "$X/campagna-solver"; echo "$HS" > "$X/campagna.sorgenti"
fi
S="$X/campagna-solver"; V="$X/campagna-verify"; E="$X/campagna-egdb_tool"
sha256sum "$S" "$V" "$E" "$L" | tee "$OUT/binari.sha256"
# the shard's state lives on the node's persistent scratch: copied there the first time only
ST="$KD/$(hostname -s)/$FR"
if [ ! -f "$ST/CONFIG.json" ]; then
  mkdir -p "$(dirname "$ST")" && cp -r "_libro_carico/campagna/frammenti/$FR" "$ST.tmp" && mv "$ST.tmp" "$ST"
fi
echo "stato $ST fase $FASE processi $PR resto $(( MINUTI_LAVORO - ($(date +%s) - T0) / 60 )) min"
# the driver stops cleanly (SIGTERM) 10 minutes before the job's end: whatever it leaves is resumed
timeout -s TERM $(( MINUTI_LAVORO * 60 - ($(date +%s) - T0) - 600 )) \
  python3 -I -B campagna/campagna.py esegui "$ST" --fase "$FASE" --processi "$PR" --specchio "$OUT" \
    --risolutore "$S" --verificatore "$V" --gestore "python3 -I -B $SRC/manager/dama_gestore.py" \
    --egdb-tool "$E" --db "$FULL" > "$OUT/esegui.log" 2>&1
echo "esegui codice $?"
cat "$OUT/riassunto.txt"
du -sh "$ST" "$ST/certificati" 2>/dev/null
echo FINITO
