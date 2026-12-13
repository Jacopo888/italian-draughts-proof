#!/bin/bash
# Digests of the attempts' traces (docs/worklog/LAST_EXIT_DIAGNOSIS.md), one at a time (zstd + python3), niced, read-only on the state.
# bash run_all.sh <out dir> <attempt folder>...   (run on the login node with nohup)
S=/scratch_cpu05/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB/B
OUT=$1; shift
cd "$OUT" || exit 1
one() {
    d=$S/parallelo/$1
    lista=$(grep -o 'kingsrow/[0-9a-f]*\.lista' "$d/ambiente.txt" | head -1)
    [ -z "$lista" ] && lista=kingsrow/499c14b718823754b63a4a46.lista
    l2=$(grep -o 'kingsrow/[0-9a-f]*\.livello2-n[0-9]*[-s0-9]*' "$d/ambiente.txt" | head -1)
    [ -s "$1.json" ] && return
    zstd -dc "$d/u/parallel.tsv.zst" | nice -n 19 python3 -I -B "$OUT/digest.py" "$d/u/figli.txt" "$S/$lista" ${l2:+"$S/$l2"} > "$1.json.part" 2> "$1.err" \
        && mv "$1.json.part" "$1.json"
    echo "$(date +%T) done $1 rc=$?"
}
export -f one
export S OUT
printf '%s\n' "$@" | nice -n 19 xargs -P 1 -I{} bash -c 'one {}'
echo "$(date +%T) all done"
