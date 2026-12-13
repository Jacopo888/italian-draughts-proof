# Opening the database, job 3 (label apri): numbers before/after on one node
# (docs/worklog/DATABASE_OPENING.md). Run with SOL_FULLDB=1. Baseline binaries
# (base-*) from job 1 in $BUILD/bin; the new code is built here.
# "freddo" = the .idx1 files (and the index image) dropped from the page cache
# with posix_fadvise(DONTNEED) just before; "caldo" = right after another open.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME" "$BUILD/bin"
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
DB28=$DAMA_EGDB_DIR
X="$BUILD/bin"; T=/usr/bin/time
echo "FULL=$FULL DB28=$DB28"; lscpu | grep -E "Model name" || true

{
cmake -S egdb_raw -B "$SCRATCH/n-raw" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-raw" --target egdb_tool
cmake -S egdb -B "$SCRATCH/n-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-egdb" --target egdb_apertura egdb_bench_native
cmake -S verify -B "$SCRATCH/n-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-verify" --target dama_verify
cmake -S solver -B "$SCRATCH/n-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-solver" --target dama_solver
} > "$OUT/build_new.log" 2>&1 || { tail -60 "$OUT/build_new.log"; exit 1; }
# The measurement tool of this tree, linked against the libraries before the change.
BASE="$SCRATCH/base"; mkdir -p "$BASE"; tar -xzf egdb/cluster_jobs/apri_base.tar.gz -C "$BASE"
{ cmake -S "$BASE/egdb" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-egdb" --target egdb; } > "$OUT/build_base.log" 2>&1 || { tail -40 "$OUT/build_base.log"; exit 1; }
g++ -O2 -std=c++20 -DAPRI_BASE -I "$BASE/egdb/include" -I "$BASE/egdb_raw/include" -I "$BASE/core/include" egdb/tool/egdb_apertura.cpp \
  "$SCRATCH/b-egdb/libegdb.a" "$SCRATCH/b-egdb/egdb_raw/libegdb_raw.a" "$SCRATCH/b-egdb/libegdb_core_lib.a" -pthread -o "$SCRATCH/base-apertura"
NA="$SCRATCH/n-egdb/egdb_apertura"; NB="$SCRATCH/n-egdb/egdb_bench_native"; NE="$SCRATCH/n-raw/egdb_tool"
NV="$SCRATCH/n-verify/dama_verify"; NS="$SCRATCH/n-solver/dama_solver"
BA="$SCRATCH/base-apertura"; BB="$X/base-egdb_bench_native"; BE="$X/base-egdb_tool"; BV="$X/base-dama_verify"; BS="$X/base-dama_solver"
sha256sum "$NA" "$NB" "$NE" "$NV" "$NS" | tee "$OUT/binari_misure.sha256"
IMG="$SCRATCH/indice-2-10"
cat > "$SCRATCH/drop.py" <<'EOF'
import os, sys
for a in sys.argv[1:]:
    files = [os.path.join(a, f) for f in os.listdir(a) if f.endswith(".idx1")] if os.path.isdir(a) else [a]
    for p in files:
        if os.path.exists(p):
            fd = os.open(p, os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
EOF
drop() { python3 "$SCRATCH/drop.py" "$@"; }
load() { echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date +%T)"; }
load

# ---- 1. the steps of an eager open, before and after (warm)
echo "== passi, prima"; "$BA" passi "$FULL" | grep -v "^fase \(mmap\|sha256\|elenco\)"
echo "== passi, dopo"; "$NA" passi "$FULL" | grep -v "^fase \(mmap\|sha256\|elenco\)"

# ---- 2. egdb_raw: open + 1000 lookups on 3 slices of 9-10 pieces
for rep in 1 2 3; do
  for v in prima dopo dopo_pigra; do
    case $v in prima) C=("$BA" raw);; dopo) C=("$NA" raw);; dopo_pigra) C=("$NA" raw --pigra);; esac
    [ $rep = 1 ] && drop "$FULL" && echo "== raw $v freddo" || echo "== raw $v caldo $rep"
    "${C[0]}" "${C[1]}" "$FULL" "${C[@]:2}" --posizioni 1000 --fette 3 --seme $rep | grep -v letture_2
  done
done
echo "== raw pigra: costo per fetta (1000 letture su k fette di 9-10 pezzi, caldo)"
for k in 1 3 10 30 51; do echo "-- fette $k"; "$NA" raw "$FULL" --pigra --posizioni 1000 --fette $k --seme 7 | grep -v letture_2; done
echo "-- fette 8 di 2-8 pezzi"; "$NA" raw "$FULL" --pigra --posizioni 1000 --fette 8 --pezzi 2-8 --seme 7 | grep -v letture_2
echo "-- database 2-8, pigra, 3 fette di 7-8 pezzi"; "$NA" raw "$DB28" --pigra --posizioni 1000 --fette 3 --pezzi 7-8 | grep -v letture_2
load

# ---- 3. egdb: plain open, image built, image mapped (flat 0, as the solver)
rm -f "$IMG" "$IMG.lock"
drop "$FULL"; echo "== egdb prima freddo"; "$BA" egdb "$FULL" --posizioni 1000 --fette 3 | grep -v letture_2
drop "$FULL"; echo "== egdb dopo freddo, senza immagine"; "$NA" egdb "$FULL" --posizioni 1000 --fette 3 | grep -v letture_2
drop "$FULL"; echo "== egdb dopo freddo, costruisce l'immagine"; "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3 | grep -v letture_2
ls -la "$IMG"
drop "$FULL" "$IMG"; echo "== egdb dopo freddo, immagine mappata"; "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3 | grep -v letture_2
for rep in 1 2 3; do
  echo "== egdb caldo $rep: prima / dopo senza immagine / dopo con immagine"
  "$BA" egdb "$FULL" --posizioni 1000 --fette 3 --seme $rep | grep apertura
  "$NA" egdb "$FULL" --posizioni 1000 --fette 3 --seme $rep | grep apertura
  "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3 --seme $rep | grep -v letture_2
done
load

# ---- 4. a long worker: every slice of 2..10 pieces, 2 000 000 lookups
echo "== lavoratore lungo"
"$BA" raw "$FULL" --posizioni 2000000 --fette 0 --pezzi 2-10 | sed 's/^/raw prima: /'
"$NA" raw "$FULL" --pigra --posizioni 2000000 --fette 0 --pezzi 2-10 | sed 's/^/raw dopo pigra: /'
"$BA" egdb "$FULL" --posizioni 2000000 --fette 0 --pezzi 2-10 | sed 's/^/egdb prima: /'
"$NA" egdb "$FULL" --indice "$IMG" --posizioni 2000000 --fette 0 --pezzi 2-10 | sed 's/^/egdb dopo immagine: /'
load

# ---- 5. 28 processes starting together (warm)
group() {  # $1 label, then the command
  local label=$1; shift
  rm -f "$SCRATCH"/g_*.txt
  local t0 t1; t0=$(date +%s.%N)
  for i in $(seq 1 28); do ( "$@" --seme $i > "$SCRATCH/g_$i.txt" 2>&1 ) & done
  wait
  t1=$(date +%s.%N)
  echo "$label: gruppo di 28 $(python3 -c "print(round($t1 - $t0, 3))") s; $(cat "$SCRATCH"/g_*.txt | grep "fase apertura" | awk '{w+=$4;u+=$6;s+=$8;r+=$14;a+=$20;n++} END {printf "media su %d aperture: wall %.3f user %.3f sys %.3f rss_mib %.0f anonima_mib %.1f", n, w/n,u/n,s/n,r/n,a/n}')"
  { grep -h "immagine" "$SCRATCH"/g_*.txt || true; } | awk '{print "stato_immagine", $24}' | sort | uniq -c | tr '\n' ' '; echo
}
group "raw prima" "$BA" raw "$FULL" --posizioni 1000 --fette 3
group "raw dopo pigra" "$NA" raw "$FULL" --pigra --posizioni 1000 --fette 3
group "egdb prima" "$BA" egdb "$FULL" --posizioni 1000 --fette 3
group "egdb dopo, immagine esistente" "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3
rm -f "$IMG" "$IMG.lock"
group "egdb dopo, immagine da costruire (uno la costruisce)" "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3
load

# ---- 6. the checker: small and large certificate, before and after, alternating
echo "== dama_verify cert"
PR="B:W19,22,25,29,32:B1,2,3,4,6,12"; GR="W:W22,24,25,28,30,31:B1,2,3,4,8,14"
drop "$FULL"; $T -f "cert piccolo dopo freddo wall %e user %U sys %S maxrss_kib %M" "$NV" cert --richiesta NON_PERDE B "$PR" --db kingsrow2 "$FULL" "$BUILD/cert/piccolo.txt" | head -1
drop "$FULL"; $T -f "cert grande dopo freddo wall %e user %U sys %S maxrss_kib %M" "$NV" cert --richiesta NON_PERDE B "$GR" --db kingsrow2 "$FULL" "$BUILD/cert/grande.txt" | head -1
for rep in 1 2 3; do
  for v in prima dopo; do
    V="$BV"; [ $v = dopo ] && V="$NV"
    $T -f "cert piccolo $v wall %e user %U sys %S maxrss_kib %M" "$V" cert --richiesta NON_PERDE B "$PR" --db kingsrow2 "$FULL" "$BUILD/cert/piccolo.txt" | head -1
    $T -f "cert grande $v wall %e user %U sys %S maxrss_kib %M" "$V" cert --richiesta NON_PERDE B "$GR" --db kingsrow2 "$FULL" "$BUILD/cert/grande.txt" | head -1
  done
done
for g in piccolo grande; do
  R="$PR"; [ $g = grande ] && R="$GR"
  rm -f "$SCRATCH"/tv*
  t0=$(date +%s.%N)
  for i in $(seq 1 28); do ( $T -f "%e %U %S %M" -o "$SCRATCH/tv$i" "$NV" cert --richiesta NON_PERDE B "$R" --db kingsrow2 "$FULL" "$BUILD/cert/$g.txt" > /dev/null ) & done
  wait
  t1=$(date +%s.%N)
  echo "28 verifiche simultanee ($g, dopo): gruppo $(python3 -c "print(round($t1 - $t0, 3))") s; $(cat "$SCRATCH"/tv* | awk '{w+=$1;u+=$2;s+=$3;r+=$4} END {printf "media wall %.3f user %.3f sys %.3f maxrss_kib %.0f", w/NR,u/NR,s/NR,r/NR}')"
done
load

# ---- 7. the solver: job start (1 expansion, 64 MiB table) and classification
echo "== risolutore"
FEN="B:W9,17,23,24,26,31:B1,6,7,8,11"
for rep in 1 2 3; do
  for v in prima dopo dopo_indice; do
    S="$BS"; I=(); [ $v != prima ] && S="$NS"; [ $v = dopo_indice ] && I=(--indice-db "$IMG")
    rm -rf "$SCRATCH/s"
    $T -f "risolvi_1 $v wall %e user %U sys %S maxrss_kib %M" "$S" risolvi --obiettivo W --fen "$FEN" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 1 --mib-tabella 64 --uscita "$SCRATCH/s" > /dev/null || true
    grep -E "^database_indice_byte" "$SCRATCH/s/statistiche.txt" || true
    echo "$FEN" | $T -f "classifica $v wall %e user %U sys %S maxrss_kib %M" "$S" classifica --db kingsrow2 "$FULL" "${I[@]}" > /dev/null
  done
done
for v in prima dopo_indice; do
  S="$BS"; I=(); [ $v != prima ] && S="$NS" && I=(--indice-db "$IMG")
  rm -rf "$SCRATCH"/p* "$SCRATCH"/tp*
  t0=$(date +%s.%N)
  for i in $(seq 1 28); do ( $T -f "%e %U %S %M" -o "$SCRATCH/tp$i" "$S" risolvi --obiettivo W --fen "$FEN" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 1 --mib-tabella 64 --uscita "$SCRATCH/p$i" > /dev/null || true ) & done
  wait
  t1=$(date +%s.%N)
  echo "28 avvii simultanei ($v): gruppo $(python3 -c "print(round($t1 - $t0, 3))") s; $(cat "$SCRATCH"/tp* | awk '{w+=$1;u+=$2;s+=$3;r+=$4} END {printf "media wall %.3f user %.3f sys %.3f maxrss_kib %.0f", w/NR,u/NR,s/NR,r/NR}')"
done
load

# ---- 8. lookup speed must not get worse
echo "== egdb_tool velocita (1 000 000 posizioni, un thread)"
for rep in 1 2; do
  for d in "$DB28" "$FULL"; do
    echo "-- $d prima"; "$BE" velocita "$d" 1000000 | tail -1
    echo "-- $d dopo"; "$NE" velocita "$d" 1000000 | tail -1
    echo "-- $d dopo --pigra"; "$NE" --pigra velocita "$d" 1000000 | tail -1
  done
done
load
echo "== egdb_bench_native (random, search), prima / dopo / dopo con immagine, alternati"
IMG28="$SCRATCH/indice-2-8"
for rep in 1 2 3; do
  for v in prima dopo dopo_immagine; do
    case $v in prima) B=("$BB");; dopo) B=("$NB");; dopo_immagine) B=("$NB" --index-image "$IMG28");; esac
    "${B[@]}" --db "$DB28" --n 1000000 --raw-n 200000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/bench28_${v}_$rep.tsv"
  done
done
for rep in 1 2; do
  for v in prima dopo dopo_immagine; do
    case $v in prima) B=("$BB");; dopo) B=("$NB");; dopo_immagine) B=("$NB" --index-image "$IMG");; esac
    "${B[@]}" --db "$FULL" --n 1000000 --raw-n 200000 --reps 3 --pieces 9-10 --workloads random,search > "$OUT/bench910_${v}_$rep.tsv"
  done
done
for f in "$OUT"/bench*_1.tsv; do echo "-- $(basename "$f")"; { grep -E "^#|median" "$f" || true; } | head -30; done
load
ls -la "$IMG" "$IMG28" 2>/dev/null || true

# ---- 9. solver equivalence: the same binary with and without the index image
echo "== risolvi: stesso binario, senza / con immagine (costruita) / con immagine (mappata)"
rm -f "$SCRATCH/img_eq" "$SCRATCH/img_eq.lock"
for v in senza img img2; do
  I=(); [ $v != senza ] && I=(--indice-db "$SCRATCH/img_eq")
  "$NS" risolvi --obiettivo B --fen "B:W19,22,25,29,32:B1,2,3,4,6,12" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 10000000 --mib-tabella 4096 --uscita "$SCRATCH/e_$v/p" > /dev/null || true
  "$NS" risolvi --obiettivo B --fen "W:W22,24,25,28,30,31:B1,2,3,4,8,14" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 10000000 --mib-tabella 4096 --iniz mobilita --uscita "$SCRATCH/e_$v/g" > /dev/null || true
done
for v in img img2; do
  for g in p g; do
    if diff -r -x statistiche.txt -x configurazione.txt "$SCRATCH/e_senza/$g" "$SCRATCH/e_$v/$g" > /dev/null; then echo "ESITO risolvi_${v}_$g UGUALE"; else echo "ESITO risolvi_${v}_$g DIVERSO"; fi
  done
done
echo "-- righe diverse fra il certificato del risolutore di prima (job 1, \$BUILD/cert) e quello di ora, senza immagine"
diff "$BUILD/cert/piccolo.txt" "$SCRATCH/e_senza/p/certificato.txt" | head -8 || true
diff <(grep -v -E "^(generatore|nome) " "$BUILD/cert/grande.txt") <(grep -v -E "^(generatore|nome) " "$SCRATCH/e_senza/g/certificato.txt") > /dev/null && echo "grande: uguale salvo righe generatore/nome" || echo "grande: diverso anche nel resto"
grep -E "^(database_indice_byte|tempo_totale)" "$SCRATCH"/e_*/g/statistiche.txt
load
