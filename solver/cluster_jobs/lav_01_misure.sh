# Worker per job (docs/worklog/WORKER_PER_JOB_COST.md), job 1, label lavoratore, SOL_FULLDB=1:
# environment (THP), page-fault costs, the worker before (HEAD c2236c1, table
# 4096 MiB) and the table sweep (budget classes 10^4..10^8) with the
# recommended search options, through `dama_solver servizio` as the manager runs it.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"

echo "== ambiente"
uname -r; nproc; free -g | head -2
lscpu | grep -E "Model name|^Socket|Thread\(s\)|NUMA node\(s\)" || true
for f in enabled defrag shmem_enabled khugepaged/defrag khugepaged/max_ptes_none use_zero_page; do
  echo "thp $f: $(cat /sys/kernel/mm/transparent_hugepage/$f 2>/dev/null || echo -)"
done
grep -E "MemTotal|MemAvailable|AnonHugePages|ShmemHugePages|HugePages_Total|Hugepagesize" /proc/meminfo
echo "overcommit $(cat /proc/sys/vm/overcommit_memory) zone_reclaim $(cat /proc/sys/vm/zone_reclaim_mode 2>/dev/null)"
df -h "$SCRATCH" | tail -1

echo "== compilazione $(date)"
# Everything is built against the committed core/ egdb/ egdb_raw/ verify/ (HEAD
# c2236c1, lavoratore_base.tar): other agents change those folders in the working
# copy. The new solver is the working copy's solver/ over the same tree.
T="$SCRATCH/tree"; mkdir -p "$T"; tar -xf solver/cluster_jobs/lavoratore_base.tar -C "$T"
N="$SCRATCH/treenew"; cp -r "$T" "$N"; rm -rf "$N/solver"; cp -r "$SRC/solver" "$N/solver"
rm -f "$N/solver/cluster_jobs/lavoratore_base.tar"
if [ ! -x "$X/lav-verify" ]; then
  cmake -S "$T/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > /dev/null
  cmake --build "$SCRATCH/b-verify" > "$OUT/b_verify.log" 2>&1
  cp "$SCRATCH/b-verify/dama_verify" "$X/lav-verify"
fi
V="$X/lav-verify"
if [ ! -x "$X/lav-solver-base" ]; then
  VERIFY_EXE="$V" sh "$T/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-base" cascadelake lto pgo > "$OUT/b_base.log" 2>&1
  cp "$SCRATCH/b-base/dama_solver" "$X/lav-solver-base"
fi
VERIFY_EXE="$V" sh "$N/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-new" cascadelake lto pgo > "$OUT/b_new.log" 2>&1
cp "$SCRATCH/b-new/dama_solver" "$X/lav-solver-1"
B0="$X/lav-solver-base"; S1="$X/lav-solver-1"
sha256sum "$B0" "$S1" "$V" | tee "$OUT/binari.sha256"
ls -l "$B0" "$S1"
"$B0" selftest "$T/egdb_raw/tests/data/vectors.tsv" | tail -1
"$S1" selftest "$T/egdb_raw/tests/data/vectors.tsv" | tail -1

echo "== pagine $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
g++ -O2 -std=c++20 -o "$SCRATCH/misura_pagine" solver/tools/misura_pagine.cpp
P="$SCRATCH/misura_pagine"
for hp in 0 1; do
  for t in 16 64 256 1024 4096; do "$P" 4096 $t $hp; done
  "$P" 256 256 $hp
  "$P" 1024 1024 $hp 1
done
for hp in 0 1; do
  echo "-- 28 processi insieme, mappa 1024 MiB toccata per intero, huge $hp"
  for i in $(seq 1 28); do "$P" 1024 1024 $hp > "$SCRATCH/pp.$i" & done; wait
  cat "$SCRATCH"/pp.* | awk '{for(i=1;i<=NF;i++){if($i=="tocco"){w+=$(i+2);s+=$(i+6)} if($i=="smontaggio"){m+=$(i+2)}}} END {printf "media: tocco parete %.3f s sistema %.3f s smontaggio %.3f s\n", w/NR, s/NR, m/NR}'
  rm -f "$SCRATCH"/pp.*
done

OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
L=manager/bench/candidati.txt
BANCO=(python3 -I -B solver/tests/banco_lavoratore.py --db "$FULL" --lista "$L" --obiettivi W,B --opzioni "$OPZ"
       --verify "$V" --memoria --riferimento t4096)

echo "== A. prima (HEAD, tabella 4096 MiB) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
"${BANCO[@]}" --solver "$B0" --paralleli "$NCPUS" --tmp "$SCRATCH/a" --tsv "$OUT/a_prima.tsv" \
  --prova "e4_t4096|1e4|--mib-tabella 4096|" --prova "e5_t4096|1e5|--mib-tabella 4096|" \
  --prova "e6_t4096|1e6|--mib-tabella 4096|" --prova "e7_t4096|1e7|--mib-tabella 4096|" > "$OUT/a_prima.log" 2>&1 || echo "A rc=$?"
tail -8 "$OUT/a_prima.log"
rm -rf "$SCRATCH/a"

echo "== B. tabelle per classe di budget $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
PR=()
for t in 16 64 256 4096; do PR+=(--prova "e4_t$t|1e4|--mib-tabella $t|" --prova "e5_t$t|1e5|--mib-tabella $t|"); done
for t in 64 256 1024 4096; do PR+=(--prova "e6_t$t|1e6|--mib-tabella $t|"); done
for t in 256 1024 2048 4096; do PR+=(--prova "e7_t$t|1e7|--mib-tabella $t|"); done
PR+=(--prova "e6_t256hp|1e6|--mib-tabella 256|DAMA_SOLVER_PAGINE_GRANDI=1")
PR+=(--prova "e7_t1024np|1e7|--mib-tabella 1024|DAMA_SOLVER_PAGINE_GRANDI=0")
"${BANCO[@]}" --solver "$S1" --paralleli "$NCPUS" --tmp "$SCRATCH/b" --tsv "$OUT/b_tabelle.tsv" --verifica "${PR[@]}" \
  > "$OUT/b_tabelle.log" 2>&1 || echo "B rc=$?"
tail -22 "$OUT/b_tabelle.log"
rm -rf "$SCRATCH/b"

echo "== C. classe 10^8 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
CP=$(python3 -I -B -c '
import sys
r=[l.rstrip("\n").split("\t") for l in open(sys.argv[1])]; c=r[0]
x=[dict(zip(c,v)) for v in r[1:]]
ig=sorted((d["id"],d["obiettivo"]) for d in x if d["prova"]=="e7_t4096" and d["esito"] not in ("NON_PERDE","PERDE"))
print(",".join("%s:%s"%p for p in ig[:20]))' "$OUT/b_tabelle.tsv")
echo "coppie: $CP"
[ -n "$CP" ] && "${BANCO[@]}" --solver "$S1" --coppie "$CP" --paralleli 20 --tmp "$SCRATCH/c" --tsv "$OUT/c_e8.tsv" --verifica \
  --prova "e8_t1024|1e8|--mib-tabella 1024|" --prova "e8_t2048|1e8|--mib-tabella 2048|" \
  --prova "e8_t4096|1e8|--mib-tabella 4096|" > "$OUT/c_e8.log" 2>&1 || echo "C rc=$?"
tail -6 "$OUT/c_e8.log"
rm -rf "$SCRATCH/c"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
