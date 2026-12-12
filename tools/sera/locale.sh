#!/bin/bash
# Local check (WSL, graph instance, no database): dump at the end of the team, replay of the tail
# from the dump, both certificates accepted by the verifier and byte-identical.
# usage: locale.sh <measurement-build dama_solver_par> <dama_verify> <tmp dir> [threads]
set -euo pipefail
S=$1; V=$2; T=$3; N=${4:-7}
mkdir -p "$T"; rm -rf "$T"/run "$T"/rep
{
  echo "GRAFO 1"; echo "nodo root W -> stem0"
  for i in $(seq 0 11); do echo "nodo stem$i W -> stem$((i+1))"; done
  echo "nodo stem12 B -> lead0 donated"; echo "nodo donated W -> fork2"; echo "nodo fork2 B -> sub0 other0"
  for p in lead sub other; do for i in $(seq 0 599); do echo "nodo $p$i W -> $p$((i+1))"; done; echo "nodo ${p}600 W -> meet"; done
  echo "nodo meet B -> loop"; echo "nodo loop W -> meet"; echo "fine"
} > "$T/g.txt"
args=(risolvi --threads "$N" --grafo "$T/g.txt" --radice root --obiettivo W --modo certo --max-espansioni 100000 --mib-tabella 1 --mib-archivio 16)
DAMA_SERA_DUMP="$T/a.dump" "$S" "${args[@]}" --uscita "$T/run"
DAMA_SERA_REPLAY="$T/a.dump" "$S" "${args[@]}" --uscita "$T/rep"
for d in run rep; do
  c=$(awk '$1=="certificato"{print $2}' "$T/$d/esito.txt")
  "$V" cert --richiesta NON_PERDE W root --grafo "$T/g.txt" "$T/$d/$c" | head -1
  sha256sum "$T/$d/$c" | cut -c1-16
done
cat "$T/rep/tratto.tsv"
