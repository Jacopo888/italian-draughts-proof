# Opening the database, job 1 (label apri): where the time and the memory of
# an open go, on the code BEFORE docs/worklog/DATABASE_OPENING.md (HEAD c2236c1,
# archive egdb/cluster_jobs/apri_base.tar.gz). Run with SOL_FULLDB=1.
# Builds in $SCRATCH; binaries in $BUILD/bin (base-*), reused by later jobs.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
echo "FULL=$FULL DB28=$DAMA_EGDB_DIR"
lscpu | grep -E "Model name|Socket|NUMA node\(s\)" || true
free -g | head -2
du -sh "$FULL" "$DAMA_EGDB_DIR" 2>/dev/null || true
X="$BUILD/bin"; T=/usr/bin/time
B="$SCRATCH/base"; mkdir -p "$B"; tar -xzf egdb/cluster_jobs/apri_base.tar.gz -C "$B"

# ---- builds of the baseline (portable Release, as the libraries' defaults)
{
cmake -S "$B/egdb" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/b-egdb" -j "$NCPUS" --target egdb egdb_native egdb_bench_native
cmake -S "$B/egdb_raw" -B "$SCRATCH/b-raw" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/b-raw" -j "$NCPUS" --target egdb_tool
cmake -S "$B/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/b-verify" -j "$NCPUS" --target dama_verify
cmake -S "$B/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/b-solver" -j "$NCPUS" --target dama_solver
} > "$OUT/build_base.log" 2>&1 || { tail -40 "$OUT/build_base.log"; exit 1; }
g++ -O2 -std=c++20 -DAPRI_BASE -I "$B/egdb/include" -I "$B/egdb_raw/include" -I "$B/core/include" \
  egdb/tool/egdb_apertura.cpp "$SCRATCH/b-egdb/libegdb.a" "$SCRATCH/b-egdb/egdb_raw/libegdb_raw.a" \
  "$SCRATCH/b-egdb/libegdb_core_lib.a" -pthread -o "$X/base-apertura"
cp "$SCRATCH/b-egdb/egdb_bench_native" "$X/base-egdb_bench_native"
cp "$SCRATCH/b-raw/egdb_tool" "$X/base-egdb_tool"
cp "$SCRATCH/b-verify/dama_verify" "$X/base-dama_verify"
cp "$SCRATCH/b-solver/dama_solver" "$X/base-dama_solver"
A="$X/base-apertura"; V="$X/base-dama_verify"; S="$X/base-dama_solver"; E="$X/base-egdb_tool"
sha256sum "$A" "$V" "$S" "$E" | tee "$OUT/binari_base.sha256"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"

# ---- 1. the steps of an eager open, cold (.idx1 dropped from the page cache) then warm
echo "== passi (freddo: .idx1 tolti dalla cache con posix_fadvise)"
python3 - "$FULL" <<'EOF'
import os, sys
d = sys.argv[1]
for f in os.listdir(d):
    if f.endswith(".idx1"):
        fd = os.open(os.path.join(d, f), os.O_RDONLY)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(fd)
EOF
"$A" passi "$FULL"
echo "== passi (caldo)"
"$A" passi "$FULL"
"$A" passi "$DAMA_EGDB_DIR" 8
du -cb "$FULL"/*.idx1 | tail -1; ls "$FULL"/*.idx1 | wc -l

# ---- 2. whole opens, one process
for reader in raw egdb; do
  echo "== apertura $reader, freddo"
  "$A" $reader "$FULL" --scarta-cache --posizioni 1000 --fette 3
  for rep in 1 2 3; do
    echo "== apertura $reader, caldo $rep"
    "$A" $reader "$FULL" --posizioni 1000 --fette 3 --seme $rep
  done
  echo "== apertura $reader, 2-8"
  "$A" $reader "$DAMA_EGDB_DIR" --posizioni 1000 --fette 3 --pezzi 7-8
done

# ---- 3. a long worker: every slice of 2..10 pieces, 2 000 000 lookups
for reader in raw egdb; do
  echo "== lavoratore lungo $reader"
  $T -f "tempo wall %e user %U sys %S maxrss_kib %M" "$A" $reader "$FULL" --posizioni 2000000 --fette 0 --pezzi 2-10
done

# ---- 4. 28 processes starting together (warm)
for reader in raw egdb; do
  echo "== 28 aperture simultanee $reader"
  t0=$(date +%s.%N)
  for i in $(seq 1 28); do ( "$A" $reader "$FULL" --posizioni 1000 --fette 3 --seme $i > "$SCRATCH/p28_${reader}_${i}.txt" ) & done
  wait
  t1=$(date +%s.%N)
  echo "gruppo di 28: $(python3 -c "print(round($t1 - $t0, 2))") s"
  cat "$SCRATCH"/p28_"$reader"_*.txt 2>/dev/null | grep "fase apertura" | awk '{w+=$4;u+=$6;s+=$8;r+=$14;p+=$18;n++} END {printf "media su %d: wall %.2f user %.2f sys %.2f rss_mib %.0f privata_mib %.0f\n", n, w/n,u/n,s/n,r/n,p/n}'
  rm -f "$SCRATCH"/p28_"$reader"_*.txt
done

# ---- 5. certificates for the checker: a small and a large one (CERTIFICATE_SPEC, CHAIN_PROFILE 2)
echo "== certificati"
C="$SCRATCH/cert"; mkdir -p "$C"
$T -f "risolvi p076 wall %e user %U sys %S maxrss_kib %M" "$S" risolvi --obiettivo B --fen "B:W19,22,25,29,32:B1,2,3,4,6,12" \
  --db kingsrow2 "$FULL" --max-espansioni 10000000 --mib-tabella 4096 --uscita "$C/piccolo" > /dev/null || true
$T -f "risolvi p026 wall %e user %U sys %S maxrss_kib %M" "$S" risolvi --obiettivo B --fen "W:W22,24,25,28,30,31:B1,2,3,4,8,14" \
  --db kingsrow2 "$FULL" --max-espansioni 10000000 --mib-tabella 4096 --iniz mobilita --uscita "$C/grande" > /dev/null || true
for g in piccolo grande; do
  ls -la "$C/$g" | head -20
  cat "$C/$g/esito.txt" 2>/dev/null | head -5 || true
done
mkdir -p "$BUILD/cert"; cp "$C/piccolo/certificato.txt" "$BUILD/cert/piccolo.txt" 2>/dev/null || true
cp "$C/grande/certificato.txt" "$BUILD/cert/grande.txt" 2>/dev/null || true
ls -la "$BUILD/cert"
for rep in 1 2 3; do
  $T -f "cert piccolo wall %e user %U sys %S maxrss_kib %M" "$V" cert --richiesta NON_PERDE B "B:W19,22,25,29,32:B1,2,3,4,6,12" --db kingsrow2 "$FULL" "$BUILD/cert/piccolo.txt" | head -1 || true
  $T -f "cert grande wall %e user %U sys %S maxrss_kib %M" "$V" cert --richiesta NON_PERDE B "W:W22,24,25,28,30,31:B1,2,3,4,8,14" --db kingsrow2 "$FULL" "$BUILD/cert/grande.txt" | head -1 || true
done
echo "== 28 verifiche simultanee (piccolo)"
t0=$(date +%s.%N)
for i in $(seq 1 28); do ( $T -f "%e %U %S %M" -o "$SCRATCH/tv$i" "$V" cert --richiesta NON_PERDE B "B:W19,22,25,29,32:B1,2,3,4,6,12" --db kingsrow2 "$FULL" "$BUILD/cert/piccolo.txt" > /dev/null ) & done
wait
t1=$(date +%s.%N)
echo "gruppo di 28: $(python3 -c "print(round($t1 - $t0, 2))") s"; cat "$SCRATCH"/tv* | awk '{w+=$1;u+=$2;s+=$3;r+=$4} END {printf "media wall %.2f user %.2f sys %.2f rss_kib %.0f\n", w/NR,u/NR,s/NR,r/NR}'

# ---- 6. solver: job start (1 expansion) and classification
echo "== avvio del risolutore"
FEN="B:W9,17,23,24,26,31:B1,6,7,8,11"
for rep in 1 2 3; do
  rm -rf "$SCRATCH/s"
  $T -f "risolvi_1 wall %e user %U sys %S maxrss_kib %M" "$S" risolvi --obiettivo W --fen "$FEN" --db kingsrow2 "$FULL" --max-espansioni 1 --mib-tabella 64 --uscita "$SCRATCH/s" > /dev/null || true
  grep -E "^database_indice_byte|^tempo_totale" "$SCRATCH/s/statistiche.txt" | tr '\n' ' '; echo
  echo "$FEN" | $T -f "classifica wall %e user %U sys %S maxrss_kib %M" "$S" classifica --db kingsrow2 "$FULL" > /dev/null
done
echo "== 28 avvii simultanei del risolutore"
t0=$(date +%s.%N)
for i in $(seq 1 28); do ( rm -rf "$SCRATCH/p$i"; $T -f "%e %U %S %M" -o "$SCRATCH/tp$i" "$S" risolvi --obiettivo W --fen "$FEN" --db kingsrow2 "$FULL" --max-espansioni 1 --mib-tabella 64 --uscita "$SCRATCH/p$i" > /dev/null || true ) & done
wait
t1=$(date +%s.%N)
echo "gruppo di 28: $(python3 -c "print(round($t1 - $t0, 2))") s"; cat "$SCRATCH"/tp* | awk '{w+=$1;u+=$2;s+=$3;r+=$4} END {printf "media wall %.2f user %.2f sys %.2f rss_kib %.0f\n", w/NR,u/NR,s/NR,r/NR}'
echo "== manifesto"
$T -f "manifesto wall %e user %U sys %S maxrss_kib %M" "$E" manifesto "$FULL" | tail -1
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
ls -la "$X"; du -sh "$BUILD"
