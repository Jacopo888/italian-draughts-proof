#!/bin/bash
# docs/worklog/VERIFICATION_AND_STARTUP.md, cluster job: certificates of the test targets (kept on the node's local disk,
# never in git), then verifier, pieces, profile, start/end measurements. One node, 28 cores, 200 GB.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 ]]
P=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/sol/serb_dati   # persistent node-local data: certificates of the test targets
mkdir -p "$P"
PRIV=$SRC/tools/par/_privati
STEPS=${SERB_STEPS:-tocco avvio s117 s061 aw35}
cmake -S "$SRC/solver" -B "$BUILD/solver" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/solver" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
cmake -S "$SRC/tools/serb" -B "$BUILD/serb" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/serb" -j28 --target dama_verify serb_spezza serb_profilo serb_tocco >> "$OUT/build.log" 2>&1
cmake -S "$SRC/verify" -B "$BUILD/verify-native" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_ARCH=native >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify-native" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
S=$BUILD/solver/dama_solver_par; V=$BUILD/verify/dama_verify; VN=$BUILD/verify-native/dama_verify
B=$BUILD/serb
sha256sum "$S" "$V" "$B/verify/dama_verify" "$VN"
cmp "$V" "$B/verify/dama_verify" && echo "verifier: same bytes from verify/ and from tools/serb"
grep -E 'AnonHugePages|HugePages_Total|MemFree|^Cached' /proc/meminfo
cat /sys/kernel/mm/transparent_hugepage/enabled /sys/kernel/mm/transparent_hugepage/defrag
numactl -H 2>/dev/null | head -4 || true
M="python3 -IB tools/serb/misura.py"
D=$DAMA_EGDB_FULL

suite() {  # target json-file dir-name
    local t=$1 j=$2 d=$P/$1
    if [[ ! -s $d/esito.txt ]] || ! grep -q '^certificato ' "$d/esito.txt"; then
        echo "== produce $t $(date)"
        $M produci "$OUT" "$S" "$D" "$PRIV/$j" "$d" 28 --sovrapponi "$V"
    fi
    grep -q '^certificato ' "$d/esito.txt" || { echo "no certificate for $t"; return 0; }
    local c=$d/$(awk '$1=="certificato"{print $2}' "$d/esito.txt")
    ls -l "$c"
    echo "== verify $t $(date)"
    $M verifica "$OUT" "$V" "$D" "$c" default 3
    $M verifica "$OUT" "$V" "$D" "$c" memoria4096 3 --memoria 4096
    $M verifica "$OUT" "$VN" "$D" "$c" native_memoria4096 3 --memoria 4096
    echo "== profile $t $(date)"
    $M profilo "$OUT" "$B/serb_profilo" "$D" "$c" 256
    $M profilo "$OUT" "$B/serb_profilo" "$D" "$c" 4096
    echo "== pieces $t $(date)"
    for n in 7 14; do $M pezzi "$OUT" "$V" "$B/serb_spezza" "$D" "$c" $n "$SCRATCH/pezzi" 3; done
    $M pezzi "$OUT" "$V" "$B/serb_spezza" "$D" "$c" 28 "$SCRATCH/pezzi" 3 glue
}

for step in $STEPS; do
    case $step in
    tocco)
        echo "== first touch / release $(date)"
        for mode in thp 4k; do
            for th in 1 28; do $M tocco "$OUT" "$B/serb_tocco" 48 $th $mode munmap; done
            $M tocco "$OUT" "$B/serb_tocco" 48 28 $mode exit
        done ;;
    avvio)
        echo "== start/end, 2 M expansions, 48 GiB table $(date)"
        $M avvio "$OUT" "$S" "$D" "$PRIV/whole_061.json" "$SCRATCH/avvio" 28 3 base
        $M avvio "$OUT" "$S" "$D" "$PRIV/whole_061.json" "$SCRATCH/avvio" 28 3 indice --indice-db "$P/egdb_indice.img" ;;
    s117) suite SAB_21_22_117 whole.json ;;
    s061) suite SAB_21_22_061 whole_061.json ;;
    aw35) suite AW_23_24_35 whole_aw35.json ;;
    esac
done
ls -la "$P" "$P"/* | head -40
