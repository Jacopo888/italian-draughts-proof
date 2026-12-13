#!/bin/bash
# Slow-exit measurement for intra-job parallel search (docs/worklog/PARALLEL_SEARCH_BRIEF.md, section 7).
#
# Runs today's manager (docs/worklog/SINGLE_CHAIN.md section 5 + `crea --consumo stima --linea dividi`,
# DAMA_GESTORE_CONTABILITA=1) on targets x core counts, with a declared time cap per run, and writes
# $OUT/tabella.md (tools/parallela/riassumi.py): outcome, certificate VALIDO or not, wall seconds,
# core-seconds, expansions, and the quotas idle / duplicated / discarded / final proof.
#
# Cluster (Git Bash, repository root; the job script must be LF):
#   SOL_FULLDB=1 scripts/cluster/sol_lungo.sh parallela 28 <minutes> 190 tools/parallela/misura_lente.sh \
#       solver manager core egdb egdb_raw verify docs tools
# To pass parameters, write a 3-line wrapper and submit that instead (sol_lungo.sh pastes the file):
#   PARALLELA_PIANO=tools/parallela/piano_x.txt
#   PARALLELA_LAVORATORE_EXTRA="--thread 4"
#   source tools/parallela/misura_lente.sh
# Locally (WSL), with prebuilt binaries and the 2-8 database:
#   OUT=/tmp/x PARALLELA_BIN=~/dama-build/astra-bin DAMA_EGDB_FULL=<db dir> NCPUS=4 \
#   PARALLELA_PIANO=tools/parallela/piano_locale.txt bash tools/parallela/misura_lente.sh
#
# Parameters (environment; defaults in brackets):
#   PARALLELA_PIANO     plan file [tools/parallela/piano_riferimenti.txt]. Lines:
#                         <phase> <lane> <target> <cores> <cap minutes>
#                       Phases run one after the other. Inside a phase, lanes run at the same time
#                       and the runs of one lane run in sequence. Sum over lanes of the largest
#                       <cores> of each lane must be <= NCPUS. A run is "alone" (soli = 1, wall time
#                       valid) when its phase has a single lane.
#   PARALLELA_LISTA     target list in minipilota format [tools/parallela/_privati/bersagli.txt]
#   PARALLELA_LARGHEZZA logica (crea --processi N --finestra 6N, like gestore7 "7 logici") or
#                       fisica (crea with P=28, finestra 168; esegui --processi N) [logica]
#   PARALLELA_CREA_EXTRA, PARALLELA_ESEGUI_EXTRA, PARALLELA_LAVORATORE_EXTRA
#                       extra options for crea / esegui / the worker: the hook for the new code.
#                       Empty = today's behaviour.
#   PARALLELA_MINUTI_LAVORO  job walltime in minutes, to stop every run before PBS kills the job
#                       [read from qstat, else no deadline]; PARALLELA_MARGINE_MIN [15]
#   PARALLELA_GB_PER_CORE    --memoria-gb per worker slot [5.7, i.e. 160 GB at 28]; minimum 12 per run
#   PARALLELA_BIN       folder with dama_solver, dama_verify, egdb_tool (skips the build)
#
# Output: $OUT/corse/<target>-c<cores>/ (minipilota output + misura.json), $OUT/tabella.{md,tsv,json}.
# Untrusted measurement tool. Never writes outside $OUT, $SCRATCH and $BUILD.
set -euo pipefail

SRC=${SRC:-$(pwd)}
cd "$SRC"
: "${OUT:?OUT must be set}"
NCPUS=${NCPUS:-$(nproc)}
SCRATCH=${SCRATCH:-$OUT/scratch}
BUILD=${BUILD:-$HOME/dama-build/astra-cluster}
DB=${DAMA_EGDB_FULL:-${DAMA_EGDB_DIR:-}}
[ -n "$DB" ] || { echo "manca il database: DAMA_EGDB_FULL o DAMA_EGDB_DIR"; exit 2; }
PIANO=${PARALLELA_PIANO:-tools/parallela/piano_riferimenti.txt}
LISTA=${PARALLELA_LISTA:-tools/parallela/_privati/bersagli.txt}
LARGHEZZA=${PARALLELA_LARGHEZZA:-logica}
CREA_EXTRA=${PARALLELA_CREA_EXTRA:-}
ESEGUI_EXTRA=${PARALLELA_ESEGUI_EXTRA:-}
LAVORATORE_EXTRA=${PARALLELA_LAVORATORE_EXTRA:-}
GB_PER_CORE=${PARALLELA_GB_PER_CORE:-5.7}
MARGINE=${PARALLELA_MARGINE_MIN:-15}
mkdir -p "$OUT/corse" "$SCRATCH"
if [ -n "${PBS_JOBID:-}" ]; then export HOME="$SCRATCH/home"; mkdir -p "$HOME"; fi   # nothing in /home
export DAMA_GESTORE_CONTABILITA=1
[ -f "$PIANO" ] || { echo "piano non trovato: $PIANO"; exit 2; }
[ -f "$LISTA" ] || { echo "lista non trovata: $LISTA"; exit 2; }

# ---- deadline: every run is capped so that the job ends before its walltime
T0=$(date +%s)
MIN_LAVORO=${PARALLELA_MINUTI_LAVORO:-}
if [ -z "$MIN_LAVORO" ] && [ -n "${PBS_JOBID:-}" ] && command -v qstat >/dev/null 2>&1; then
    w=$(qstat -f "$PBS_JOBID" 2>/dev/null | awk -F' = ' '/Resource_List.walltime/ {print $2}') || true
    [[ ${w:-} =~ ^([0-9]+):([0-9]+):([0-9]+)$ ]] && MIN_LAVORO=$((10#${BASH_REMATCH[1]} * 60 + 10#${BASH_REMATCH[2]}))
fi
if [ -n "$MIN_LAVORO" ]; then SCADENZA=$((T0 + (MIN_LAVORO - MARGINE) * 60)); else SCADENZA=0; fi
echo "parallela: inizio $(date)  nodo $(hostname -s)  NCPUS $NCPUS  carico $(cut -d' ' -f1-3 /proc/loadavg)"
echo "parallela: piano $PIANO  lista $LISTA  larghezza $LARGHEZZA  lavoro ${MIN_LAVORO:-?} min  database $DB"
echo "parallela: extra crea [$CREA_EXTRA] esegui [$ESEGUI_EXTRA] lavoratore [$LAVORATORE_EXTRA]"

# ---- binaries, built once per source hash (same scheme as manager/bench/cluster/gestore6_comune.sh)
if [ -n "${PARALLELA_BIN:-}" ]; then
    BIN=$PARALLELA_BIN
else
    h=$(find solver verify egdb_raw core egdb -type f \( -name '*.cpp' -o -name '*.c' -o -name '*.h' -o -name '*.hpp' \
            -o -name 'CMakeLists.txt' -o -name '*.cmake' \) 2>/dev/null | LC_ALL=C sort | xargs cat | sha256sum | cut -c1-16)
    BIN="$BUILD/bin-parallela/$h"
    if [ ! -x "$BIN/dama_solver" ] || [ ! -x "$BIN/dama_verify" ] || [ ! -x "$BIN/egdb_tool" ]; then
        mkdir -p "$BIN"
        for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
            d=${p%%:*}; t=${p##*:}
            { cmake -S "$SRC/$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1 &&
              CMAKE_BUILD_PARALLEL_LEVEL=$NCPUS cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1 &&
              cp "$SCRATCH/b-$d/$t" "$BIN/$t"; } ||
                { echo "parallela: COMPILAZIONE FALLITA ($d; servono anche docs/REGOLE.md e core/): vedi build.log"
                  tail -n 5 "$OUT/build.log"; rm -rf "$BIN"; exit 3; }
        done
    fi
fi
echo "parallela: binari $BIN"
sha256sum manager/gestore/*.py tools/parallela/* "$BIN"/dama_solver "$BIN"/dama_verify "$BIN"/egdb_tool \
    "$PIANO" "$LISTA" > "$OUT/sorgenti.sha256" 2>/dev/null || true

CREA_RACC="--politica pn --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile --consumo stima --linea dividi"
ESEGUI_RACC="--esecutore servizio --istantanea 20000 --sessioni 400 --anticipa si --gestione-sessioni costo"
LAVORATORE_RACC="--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"

# corsa <phase> <lanes in phase> <target> <cores> <cap minutes>
corsa() {
    local fase=$1 corsie=$2 t=$3 n=$4 tetto=$5
    local nome="$t-c$n" out="$OUT/corse/$t-c$n" tmp="$SCRATCH/mp-$t-c$n" minuti=$tetto adesso gb larg
    adesso=$(date +%s)
    if [ "$SCADENZA" -gt 0 ]; then
        local resto=$(( (SCADENZA - adesso) / 60 ))
        [ "$resto" -lt "$minuti" ] && minuti=$resto
        if [ "$minuti" -lt 2 ]; then echo "== $nome SALTATA: tempo del lavoro finito"; return 0; fi
    fi
    gb=$(awk -v n="$n" -v g="$GB_PER_CORE" 'BEGIN {x = int(n * g + 0.5); print (x < 12 ? 12 : x)}')
    if [ "$LARGHEZZA" = logica ]; then larg="--processi $n --finestra $((6 * n))"; else larg="--processi 28 --finestra 168"; fi
    mkdir -p "$out" "$tmp"
    awk -v m="$minuti" -v t="$t" 'NF && $1 !~ /^#/ && $1 == t {$8 = m; print; exit}' "$LISTA" > "$tmp/lista.txt"
    [ -s "$tmp/lista.txt" ] || { echo "== $nome: bersaglio sconosciuto in $LISTA"; return 1; }
    local carico; carico=$(cut -d' ' -f1 /proc/loadavg)
    python3 -I -B - "$out/misura.json" <<PY
import json, sys
json.dump({"bersaglio": "$t", "core": $n, "tetto_min": $tetto, "minuti_dati": $minuti, "fase": "$fase",
           "corsie_nella_fase": $corsie, "soli": 1 if $corsie == 1 else 0, "larghezza": "$LARGHEZZA",
           "memoria_gb": $gb, "carico_iniziale": float("$carico"), "inizio_epoch": $adesso, "nodo": "$(hostname -s)",
           "opzioni_extra": "crea[$CREA_EXTRA] esegui[$ESEGUI_EXTRA] lavoratore[$LAVORATORE_EXTRA]"},
          open(sys.argv[1], "w"), indent=1)
PY
    echo "== $nome fase $fase ($corsie corsie) $(date +%T) carico $carico: $n core, tetto $minuti min, $gb GB"
    python3 -I -B manager/bench/minipilota.py --lista "$tmp/lista.txt" \
        --solver "$BIN/dama_solver" --verify "$BIN/dama_verify" --egdb-tool "$BIN/egdb_tool" --db "$DB" \
        --processi "$n" --mib-tabella 0 --tmp "$tmp" --uscita "$out" --budget-max-fattore 256 --etichetta "c$n" \
        --opzioni-lavoratore "$LAVORATORE_RACC $LAVORATORE_EXTRA" \
        --crea-opzioni "$CREA_RACC $larg $CREA_EXTRA" \
        --esegui-opzioni "$ESEGUI_RACC --memoria-gb $gb $ESEGUI_EXTRA" < /dev/null > "$out/minipilota.log" 2>&1 \
        || echo "== $nome: minipilota codice $?"
    tail -n 3 "$out/minipilota.log" | sed "s/^/   $nome: /"
    rm -rf -- "$tmp"
    echo "== fine $nome $(date +%T) ($(( $(date +%s) - adesso )) s)"
}

# corsia <phase> <lanes> <lane>: the runs of one lane, in plan order
corsia() {
    local fase=$1 corsie=$2 c=$3 t n m
    while read -r t n m; do
        corsa "$fase" "$corsie" "$t" "$n" "$m"
    done < <(awk -v f="$fase" -v c="$c" 'NF && $1 !~ /^#/ && $1 == f && $2 == c {print $3, $4, $5}' "$PIANO")
}

# ---- check the plan, then run it phase by phase
for f in $(awk 'NF && $1 !~ /^#/ {print $1}' "$PIANO" | awk '!v[$0]++'); do
    usati=$(awk -v f="$f" 'NF && $1 !~ /^#/ && $1 == f {if ($4 > m[$2]) m[$2] = $4} END {s = 0; for (k in m) s += m[k]; print s}' "$PIANO")
    [ "$usati" -le "$NCPUS" ] || { echo "piano: la fase $f usa $usati core > $NCPUS"; exit 2; }
done
for f in $(awk 'NF && $1 !~ /^#/ {print $1}' "$PIANO" | awk '!v[$0]++'); do
    corsie=$(awk -v f="$f" 'NF && $1 !~ /^#/ && $1 == f {print $2}' "$PIANO" | sort -u)
    nc=$(echo "$corsie" | wc -l)
    echo "parallela: fase $f, corsie $(echo $corsie)"
    pids=()
    for c in $corsie; do
        corsia "$f" "$nc" "$c" > "$OUT/fase$f.$c.log" 2>&1 &
        pids+=($!)
    done
    for p in "${pids[@]}"; do wait "$p" || echo "parallela: una corsia della fase $f e' uscita con errore"; done
    cat "$OUT"/fase"$f".*.log
    python3 -I -B tools/parallela/riassumi.py "$OUT/corse" --md "$OUT/tabella.md" --tsv "$OUT/tabella.tsv" \
        --json "$OUT/tabella.json" > /dev/null || true
done
cat "$OUT/tabella.md"
echo "parallela: fine $(date)"
