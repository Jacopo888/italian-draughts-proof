#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home_finale"
mkdir -p "$HOME"
mkdir -p "$OUT/rete" "$OUT/misure"
(export OUT="$OUT/rete"; bash solver/cluster_jobs/lav2_05_rete.sh)
# Do not spend the measurement allocation on a candidate with unexpected
# failures. The sole exception is the user's existing timed ablazione_A cap.
python3 - "$OUT/rete" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
s = (p / 'ctest.log').read_text()
failed = re.findall(r'^\s+\d+ - (\S+) \(Failed\)', s, re.M)
assert failed in ([], ['ablazione_A']), failed
for m, goal, minimum in ((1, 'B', 16), (1, 'W', 13), (2, 'W', 13)):
    found = re.search(r'm=%d %s perde\s+k=5:\s+(\d+)\s+/' % (m, goal), s)
    assert found and int(found[1]) >= minimum, (m, goal, found)
for m in (1, 2):
    found = re.search(r'risolti m=%d:\s+(\d+)' % m, s)
    assert found and int(found[1]) >= 229, (m, found)
assert '100% tests passed, 0 tests failed out of 4' in (p / 'asan_ubsan.log').read_text()
logs = list(p.glob('gestore_*.log'))
assert len(logs) == 7
for f in logs:
    assert re.search(r'run_all .* rc=0', f.read_text()), f.name
PY
V="$BUILD/bin/lav2-verify"
DAMA_CONTINUA_SOLO_LUNGO=1 DAMA_CONTINUA_DB="$DAMA_EGDB_FULL" DAMA_SOLVER_PROCESSI=2 \
  python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-final" \
  --verify "$V" --root "$SRC" > "$OUT/cento_milioni.log" 2>&1
tail -24 "$OUT/cento_milioni.log"
(export OUT="$OUT/misure"; bash solver/cluster_jobs/lav2_12_misure_stack.sh)
echo FINITO
