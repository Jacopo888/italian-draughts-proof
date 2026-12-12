# Chain profile, job 1 (label catena): builds (checker, egdb_tool, solver of
# commit 512337a in the production build cascadelake+lto+pgo), micro
# measurements of start-up costs with the full 2-10 database (solver open,
# table, classifica, checker open), exploration of the candidate roots
# (manager/bench/candidati.txt) as single jobs, every certificate checked.
# Run with SOL_FULLDB=1. Builds in $SCRATCH, binaries in $BUILD/bin.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
echo "== macchina"
lscpu | grep -E "Model name|Socket|NUMA node\(s\)" || true
free -g | head -2
cat /sys/kernel/mm/transparent_hugepage/enabled
df -h "$SCRATCH" | tail -1
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
echo "FULL=$FULL DB28=$DAMA_EGDB_DIR"
X="$BUILD/bin"
T=/usr/bin/time

# ---- 1. builds (once; reused by later jobs)
if [ ! -x "$X/catena-solver" ] || [ ! -x "$X/catena-verify" ] || [ ! -x "$X/catena-egdb_tool" ]; then
  H="$SCRATCH/head"; mkdir -p "$H"; tar -xf manager/bench/cluster/head.tar -C "$H"
  cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1
  cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1
  cp "$SCRATCH/b-verify/dama_verify" "$X/catena-verify"
  cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_egdb.log" 2>&1
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/b_egdb.log" 2>&1
  cp "$SCRATCH/b-egdb/egdb_tool" "$X/catena-egdb_tool"
  VERIFY_EXE="$X/catena-verify" sh "$H/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-solver" cascadelake lto pgo > "$OUT/b_solver.log" 2>&1
  cp "$SCRATCH/b-solver/dama_solver" "$X/catena-solver"
fi
S="$X/catena-solver"; V="$X/catena-verify"; E="$X/catena-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
"$S" selftest egdb_raw/tests/data/vectors.tsv | tail -1

# ---- 2. micro measurements (one process at a time unless stated)
echo "== manifesto"
$T -f "manifesto wall %e user %U sys %S rss_kib %M" "$E" manifesto "$FULL" | grep sha256 || true
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
M="$SCRATCH/micro"; mkdir -p "$M"
FEN=$(awk '$1=="p010"{print $2}' manager/bench/candidati.txt)
echo "== apertura del risolutore (budget 1 espansione), FEN $FEN"
for db in full db28 nessuno; do
  case $db in full) D=(--db kingsrow2 "$FULL");; db28) D=(--db kingsrow2 "$DAMA_EGDB_DIR");; nessuno) D=();; esac
  for mib in 64 4096; do
    for rep in 1 2 3; do
      rm -rf "$M/s"
      $T -f "%e %U %S %M" -o "$M/t" "$S" risolvi --obiettivo W --fen "$FEN" "${D[@]}" --max-espansioni 1 --mib-tabella $mib --certificati-figli --uscita "$M/s" > /dev/null || true
      echo "risolutore db $db mib $mib rep $rep wall_user_sys_rsskib $(cat "$M/t") tempo_totale_us $(awk '$1=="tempo_totale"{print $2}' "$M/s/statistiche.txt") indice_byte $(awk '$1=="database_indice_byte"{print $2}' "$M/s/statistiche.txt")"
    done
  done
done
echo "== 28 aperture simultanee (budget 1), db full"
t0=$(date +%s.%N)
for i in $(seq 1 28); do
  ( rm -rf "$M/p$i"; $T -f "%e %U %S %M" -o "$M/tp$i" "$S" risolvi --obiettivo W --fen "$FEN" --db kingsrow2 "$FULL" --max-espansioni 1 --mib-tabella 4096 --uscita "$M/p$i" > /dev/null || true ) &
done
wait
t1=$(date +%s.%N)
echo "gruppo di 28: $(python3 -c "print(round($t1 - $t0, 2))") s; per processo wall/user/sys/rss:"; cat "$M"/tp* | sort -n | awk '{w+=$1;u+=$2;s+=$3;r+=$4} END {printf "media wall %.2f user %.2f sys %.2f rss_kib %.0f\n", w/NR,u/NR,s/NR,r/NR}'
echo "== classifica (1 posizione)"
for db in full db28; do
  case $db in full) D=(--db kingsrow2 "$FULL");; db28) D=(--db kingsrow2 "$DAMA_EGDB_DIR");; esac
  for rep in 1 2 3; do
    echo "$FEN" | $T -f "classifica $db wall %e user %U sys %S rss_kib %M" "$S" classifica "${D[@]}" > /dev/null
  done
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"

# ---- 3. exploration: every candidate, both goals, both initialisations, 10^7 expansions, 4 GiB table
echo "== esplorazione $(date)"
python3 -I -B manager/bench/esplora.py --solver "$S" --verify "$V" --db "$FULL" --lista manager/bench/candidati.txt \
  --obiettivi W,B --variante costante= --variante "mobilita=--iniz mobilita" --budget 10000000 --mib-tabella 4096 \
  --paralleli "$NCPUS" --tmp "$SCRATCH/esplora" --tsv "$OUT/esplora_lavori.tsv" --verifica "$OUT/esplora_verifiche.tsv" \
  --tieni > "$OUT/esplora.log" 2>&1 || echo "esplora rc=$?"
tail -5 "$OUT/esplora.log"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date)"

# ---- 4. checker micro measurements on certificates of the exploration
echo "== verificatore"
python3 - "$OUT/esplora_verifiche.tsv" "$SCRATCH/esplora" > "$M/scelti.txt" <<'EOF'
import sys, os
righe = [r.rstrip("\n").split("\t") for r in open(sys.argv[1])][1:]
def cerca(f):
    for d, _, fs in os.walk(sys.argv[2]):
        if f in fs:
            return os.path.join(d, f)
db = []; nessuno = []
for r in righe:
    if r[7] != "VALIDO" or r[3] != "principale":
        continue
    p = os.path.join(sys.argv[2], "%s_%s_%s" % (r[0], r[1], r[2]), r[4])
    testo = open(p).read(4000)
    tipo = [l.split()[1] for l in testo.splitlines() if l.startswith("tipo ")][0]
    rad = [l.split()[1] for l in testo.splitlines() if l.startswith("radice ")][0]
    x = [l.split()[1] for l in testo.splitlines() if l.startswith("obiettivo ")][0]
    (nessuno if "database nessuno" in testo else db).append((int(r[5]), p, tipo, x, rad))
for nome, l in (("db", db), ("nessuno", nessuno)):
    l.sort()
    for k in (0, len(l) // 2, len(l) - 1):
        if l:
            b, p, t, x, rad = l[k]
            print(nome, b, t, x, rad, p)
EOF
cat "$M/scelti.txt" | cut -d' ' -f1-5
while read -r g b t x rad p; do
  for rep in 1 2 3; do
    $T -f "cert $g byte $b con_full wall %e user %U sys %S rss_kib %M" "$V" cert --richiesta "$t" "$x" "$rad" --db kingsrow2 "$FULL" "$p" | head -1 || true
  done
  if [ "$g" = nessuno ]; then
    for rep in 1 2 3; do
      $T -f "cert $g byte $b senza_db wall %e user %U sys %S rss_kib %M" "$V" cert --richiesta "$t" "$x" "$rad" "$p" | head -1 || true
    done
  fi
  $T -f "converti $g byte $b wall %e user %U sys %S rss_kib %M" "$V" converti "$p" "$M/c.bin" > /dev/null || true
done < "$M/scelti.txt"
if read -r g b t x rad p < <(grep '^db' "$M/scelti.txt" | head -1); then
echo "== 28 verifiche simultanee (certificato piu' piccolo con database)"
t0=$(date +%s.%N)
for i in $(seq 1 28); do ( $T -f "%e %U %S %M" -o "$M/tv$i" "$V" cert --richiesta "$t" "$x" "$rad" --db kingsrow2 "$FULL" "$p" > /dev/null ) & done
wait
t1=$(date +%s.%N)
echo "gruppo di 28: $(python3 -c "print(round($t1 - $t0, 2))") s"; cat "$M"/tv* | awk '{w+=$1;u+=$2;s+=$3;r+=$4} END {printf "media wall %.2f user %.2f sys %.2f rss_kib %.0f\n", w/NR,u/NR,s/NR,r/NR}'
fi
du -sh "$SCRATCH/esplora"; find "$SCRATCH/esplora" -type f | wc -l
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
ls -la "$X"; du -sh "$BUILD"
