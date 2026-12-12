# Laboratory 1, job 1 (label lab1): builds (checker, solver cascadelake lto,
# no PGO so that every option runs the same compiled code), mechanical checks
# (selftest, contatori_benchmark = options off identical to the reference),
# diagnosis of the dives on the 4 GiB lines of benchmark_realistico_3.txt,
# candidate positions of the evaluation set (campiona-gioco), exploration and
# selection (tests/lab1_scegli.py), then a first screening of the devices on
# the tuning half. 28 pinned processes; outputs in $OUT.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
lscpu | grep -E "Model name|Socket|NUMA node\(s\)" || true
free -g | head -2

# ---- 1. builds
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/verify_cmake.log" 2>&1
cmake --build "$SCRATCH/b-verify" --target dama_verify > "$OUT/verify_build.log" 2>&1
cp "$SCRATCH/b-verify/dama_verify" "$BUILD/bin/dama_verify"
V="$BUILD/bin/dama_verify"
VERIFY_EXE="$V" sh solver/tools/build_ottimizzato.sh "$SCRATCH/b-lab" cascadelake lto > "$OUT/build_lab.log" 2>&1
cp "$SCRATCH/b-lab/dama_solver" "$BUILD/bin/lab1"
X="$BUILD/bin/lab1"
echo "costruito lab1 $(sha256sum "$X" | cut -c1-16)"

# ---- 2. options off = reference
"$X" selftest egdb_raw/tests/data/vectors.tsv | tail -1
set +e
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$X" --verify "$V" --root "$SRC" > "$OUT/contatori.txt" 2>&1
echo "contatori_benchmark rc=$?"; tail -3 "$OUT/contatori.txt"
set -e

# ---- 3. candidates of the evaluation set (deterministic)
"$X" campiona-gioco 30 6 12 101 20 24 4 0 > "$OUT/cand_A.txt" & a=$!
"$X" campiona-gioco 30 20 60 202 16 20 4 0 > "$OUT/cand_M.txt" & m=$!
"$X" campiona-gioco 40 30 140 303 9 12 4 1 > "$OUT/cand_V.txt" & v=$!
"$X" campiona-gioco 30 40 160 404 7 9 4 1 > "$OUT/cand_X.txt" & x=$!
set +e; wait $a; wait $m; wait $v; wait $x; set -e
wc -l "$OUT"/cand_*.txt

B=solver/tests/lab1_banco.py
R3=solver/tests/benchmark_realistico_3.txt
P=28
set +e
# ---- 4. diagnosis of the dives (4 GiB lines of round 3, budget 10^8)
python3 -I -B $B --lista $R3 --gruppi apertura4g,vicino4g,ablazione4g --verify "$V" --diagnosi \
  --variante "base=$X;--diagnosi si" \
  --variante "mobilita=$X;--iniz mobilita --diagnosi si" \
  --variante "tcano=$X;--tca no --diagnosi si" \
  --variante "tcalim4=$X;--lab-tca-limite 4 --diagnosi si" \
  --variante "parita=$X;--lab-parita progresso --diagnosi si" \
  --paralleli $P --json "$OUT/diagnosi.json" --tmp "$SCRATCH" > "$OUT/diagnosi.log" 2>&1
echo "diagnosi rc=$? $(date)"
python3 -I -B $B --riassunto "$OUT/diagnosi.json" --riferimento base > "$OUT/diagnosi.tsv" 2>&1
head -40 "$OUT/diagnosi.tsv"

# ---- 5. exploration of the candidates and selection
S=solver/tests/lab1_scegli.py
C="A=$OUT/cand_A.txt M=$OUT/cand_M.txt V=$OUT/cand_V.txt X=$OUT/cand_X.txt"
python3 -I -B $S --candidati $C --esplorazione-lista "$OUT/esplorazione.txt"
python3 -I -B $B --lista "$OUT/esplorazione.txt" --verify "$V" \
  --variante "base=$X" --variante "mobilita=$X;--iniz mobilita" \
  --paralleli $P --json "$OUT/esplorazione.json" --tmp "$SCRATCH" > "$OUT/esplorazione.log" 2>&1
echo "esplorazione rc=$? $(date)"
python3 -I -B $S --candidati $C --esplorazione "$OUT/esplorazione.json" --vecchio $R3 --uscita "$OUT/lab1_insieme.txt"
wc -l "$OUT/lab1_insieme.txt"
python3 -I -B $B --riassunto "$OUT/esplorazione.json" --riferimento base > "$OUT/esplorazione.tsv" 2>&1
head -20 "$OUT/esplorazione.tsv"

# ---- 6. first screening on the tuning half (budget 10^8)
L="$OUT/lab1_insieme.txt"
M="--lab-mobilita entrambi"
python3 -I -B $B --lista "$L" --parti T --verify "$V" \
  --variante "base=$X" \
  --variante "mobilita=$X;--iniz mobilita" \
  --variante "parita=$X;--lab-parita progresso" \
  --variante "tcano=$X;--tca no" \
  --variante "tcalim4=$X;--lab-tca-limite 4" \
  --variante "mob_tcalim4=$X;--iniz mobilita --lab-tca-limite 4" \
  --variante "mob_parita=$X;--iniz mobilita --lab-parita progresso" \
  --variante "quiete=$X;$M --lab-valutazione quiete --lab-val-a 8 --lab-val-b 2" \
  --paralleli $P --json "$OUT/vaglio1.json" --tmp "$SCRATCH" > "$OUT/vaglio1.log" 2>&1
echo "vaglio1 rc=$? $(date)"
python3 -I -B $B --riassunto "$OUT/vaglio1.json" --riferimento base > "$OUT/vaglio1.tsv" 2>&1
head -60 "$OUT/vaglio1.tsv"
set -e
ls -la "$BUILD/bin"; du -sh "$BUILD"
