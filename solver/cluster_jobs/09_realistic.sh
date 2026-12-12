set -euo pipefail
export HOME="$BUILD/home"
cp "$BUILD/release-opt/Testing/Temporary/LastTest.log.tmp" "$OUT/validation_partial.log" 2>/dev/null || true
BIN="$BUILD/release-opt/dama_solver"
for variant in incremental mobility aging periodic; do
  case "$variant" in
    incremental) opt='--stati-incrementali si' ;;
    mobility) opt='--iniz mobilita' ;;
    aging) opt='--invecchiamento-tt si' ;;
    periodic) opt='--chiusura-periodica 1000' ;;
  esac
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s" "$cmd" %s "$@"\n' "$BIN" "$opt" > "$BUILD/final-$variant"
  chmod +x "$BUILD/final-$variant"
done
variants=(--variante "round1=$BUILD/round1/dama_solver" --variante "pure=$BIN"
          --variante "incremental=$BUILD/final-incremental" --variante "mobility=$BUILD/final-mobility"
          --variante "aging=$BUILD/final-aging" --variante "periodic=$BUILD/final-periodic")
python3 -I -B solver/tests/benchmark_varianti.py "${variants[@]}" --lista solver/tests/benchmark_posizioni.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/small.json" > "$OUT/small.txt"
python3 -I -B solver/tests/benchmark_varianti.py "${variants[@]}" --lista solver/tests/benchmark_campagna.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/campaign.json" > "$OUT/campaign.txt"
python3 -I -B solver/tests/benchmark_varianti.py "${variants[@]}" --lista solver/tests/benchmark_realistico.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/realistic.json" > "$OUT/realistic.txt"
