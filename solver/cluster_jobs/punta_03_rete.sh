# docs/worklog/ENGINE_DIAGNOSIS.md: the whole test net on the working copy (label puntab or punta,
# SOL_FULLDB=1, 16-28 cores; no timing here).
#   - builds checker, egdb_tool and solver (Release, -Wall -Wextra) from the copied sources;
#   - solver suite (ctest; ablazione_A is allowed to fail only in the k = 5 PERDE strata, with
#     the counts checked below), with the candidates list and the 2-10 database for the two
#     continuation tests (`continuazione`, `resoconto_leggero`);
#   - manager suite in the seven modes of docs/worklog/WORKER_REVIEW.md plus two with the options
#     of this pass (light reports; light reports, inherited archives and splits only when
#     useful), with the new test `punta`;
#   - ASan+UBSan on the quick solver tests (selftest, lavoratore, raccomandate, continuazione,
#     resoconto_leggero).
# PUNTA_SALTA_SAN=1 skips the sanitizers.
set -uo pipefail
export HOME="$SCRATCH/home_rete" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_verify.log" 2>&1 &&
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/build_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
cp "$SCRATCH/b-verify/dama_verify" "$BUILD/bin/rete-verify"
V="$BUILD/bin/rete-verify"
cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_egdb.log" 2>&1 &&
cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/build_egdb.log" 2>&1 || { echo "build egdb_tool fallita"; exit 1; }
cp "$SCRATCH/b-egdb/egdb_tool" "$BUILD/bin/rete-egdb_tool"
cmake -S solver -B "$SCRATCH/suite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build.log" 2>&1 &&
cmake --build "$SCRATCH/suite" >> "$OUT/build.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/build.log"; exit 1; }
S="$SCRATCH/suite/dama_solver"
cp "$S" "$BUILD/bin/rete-solver"
sha256sum "$S" "$V" | tee "$OUT/binari.sha256"
echo "avvisi del compilatore: $(grep -cE 'warning:' "$OUT"/build*.log | tr '\n' ' ')"
grep -nE 'warning:|error:' "$OUT"/build*.log | head -10

# ---- manager suite, nine modes in the background (each at most 2 workers)
export DAMA_SOLVER="$S" DAMA_VERIFY="$V" DAMA_EGDB_TOOL="$BUILD/bin/rete-egdb_tool"
modo() {
  local nome=$1 crea=$2 esegui=$3; shift 3
  (
    export HOME="$SCRATCH/home_$nome" DAMA_GESTORE_CREA="$crea" DAMA_GESTORE_ESEGUI="$esegui" DAMA_GESTORE_TMP="$SCRATCH/g_$nome"
    mkdir -p "$HOME"
    bash manager/tests/run_all.sh "$@" > "$OUT/gestore_$nome.log" 2>&1
    echo "run_all $nome rc=$?" >> "$OUT/gestore_$nome.log"
  ) &
}
modo onde "" "" grafi reali iniezioni invarianti interruzioni continuo continuazione punta revisione protocollo_gestore
modo onde_servizio "" "--esecutore servizio" grafi reali invarianti interruzioni
modo pn "--politica pn --finestra 4" "" grafi reali iniezioni invarianti interruzioni punta
modo pn_servizio "--politica pn --finestra 4" "--esecutore servizio" grafi reali invarianti interruzioni
modo pn_libera "--politica pn --sequenza libera --finestra 3" "" grafi reali iniezioni punta
modo pn_istantanee "--politica pn --finestra 4" "--istantanea 25 --compatta si" grafi reali iniezioni interruzioni
modo pn_continua "--politica pn --finestra 4 --continuazione si" "--esecutore servizio --sessioni 20" grafi reali invarianti interruzioni punta
modo pn_leggero "--politica pn --finestra 4 --continuazione si --resoconto leggero" "--esecutore servizio --sessioni 20" grafi reali invarianti interruzioni continuazione punta
modo pn_eredita "--politica pn --finestra 4 --continuazione si --resoconto leggero --eredita si --dividi utile" "--esecutore servizio --sessioni 20" grafi reali invarianti interruzioni continuazione punta

# ---- solver suite
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
export DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" DAMA_CONTINUA_DB="$FULL"
(cd "$SCRATCH/suite" && ctest -j4 --output-on-failure) > "$OUT/ctest.log" 2>&1
echo "ctest rc=$?"
grep -E 'tests passed|Failed|\*\*\*|ERRORI|strato|risolt' "$OUT/ctest.log" | tail -40
wait
for f in "$OUT"/gestore_*.log; do echo "$(basename "$f"): $(grep -E 'falliti:|run_all' "$f" | tr '\n' ' ')"; grep -E '^ERRORE|FALLITO' "$f" | head -8; done

# ---- sanitizers
if [ "${PUNTA_SALTA_SAN:-0}" != 1 ]; then
  RUN=()
  if command -v setarch >/dev/null && setarch "$(uname -m)" -R true 2>/dev/null; then RUN=(setarch "$(uname -m)" -R); fi
  cmake -S solver -B "$SCRATCH/asan" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" \
    -DCMAKE_CXX_FLAGS_RELEASE="-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie" \
    -DCMAKE_EXE_LINKER_FLAGS=-no-pie > "$OUT/build_asan.log" 2>&1 &&
  "${RUN[@]}" cmake --build "$SCRATCH/asan" --target dama_solver >> "$OUT/build_asan.log" 2>&1
  echo "build ASan+UBSan rc=$?"
  (cd "$SCRATCH/asan" && ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
    DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_SCALA=0.5 DAMA_CONTINUA_ELENCO= "${RUN[@]}" ctest -j2 -V -R '^(selftest|lavoratore|raccomandate|continuazione|resoconto_leggero)$') > "$OUT/asan_ubsan.log" 2>&1
  echo "ASan+UBSan rc=$?"
  grep -E 'tests passed|Failed|runtime error|ERROR: AddressSanitizer' "$OUT/asan_ubsan.log" | head -10
fi

# ---- verdict
python3 - "$OUT" <<'PY'
import pathlib, re, sys, os
p = pathlib.Path(sys.argv[1])
s = (p / 'ctest.log').read_text()
ok = True
def check(cond, msg):
    global ok
    print(("OK   " if cond else "NO   ") + msg)
    ok = ok and bool(cond)
failed = re.findall(r'^\s+\d+ - (\S+) \(Failed\)', s, re.M)
m = re.search(r'(\d+)% tests passed, (\d+) tests failed out of (\d+)', s)
check(m is not None, "ctest arrivato in fondo: %s" % (m.group(0) if m else "-"))
check(failed in ([], ['ablazione_A']), "ctest: falliti %s (ammesso solo ablazione_A)" % failed)
for mm, goal, minimum in ((1, 'B', 16), (1, 'W', 13), (2, 'W', 13)):
    found = re.search(r'm=%d %s perde\s+k=5:\s+(\d+)\s+/' % (mm, goal), s)
    check(found and int(found[1]) >= minimum, "ablazione m=%d %s perde k=5: %s (minimo %d)" % (mm, goal, found[1] if found else "-", minimum))
for mm in (1, 2):
    found = re.search(r'risolti m=%d:\s+(\d+)' % mm, s)
    check(found and int(found[1]) >= 229, "ablazione risolti m=%d: %s (minimo 229)" % (mm, found[1] if found else "-"))
logs = sorted(p.glob('gestore_*.log'))
check(len(logs) == 9, "gestore: %d modi" % len(logs))
for f in logs:
    check(re.search(r'run_all .* rc=0', f.read_text()), "gestore %s" % f.stem)
if os.environ.get("PUNTA_SALTA_SAN", "0") != "1":
    a = (p / 'asan_ubsan.log').read_text() if (p / 'asan_ubsan.log').exists() else ""
    check('100% tests passed, 0 tests failed out of 5' in a, "ASan+UBSan: 5 test su 5")
print("RETE " + ("VERDE" if ok else "ROSSA"))
PY
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
