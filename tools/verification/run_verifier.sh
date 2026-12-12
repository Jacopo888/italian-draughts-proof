#!/bin/sh
# run_verifier.sh -- rung 1: run the project's checker (dama_verify cert).
#
#   KIT=<kit> BUILD=<build> DB=<database folder> sh run_verifier.sh white
#   KIT=<kit> BUILD=<build> DB=<database folder> sh run_verifier.sh black
#   KIT=<kit> BUILD=<build> [DB28=<2-8 piece folder>] sh run_verifier.sh example
#
# white / black: the final check of one closure, exactly as the project ran it (only the paths
#   differ). Single-threaded. Logged run times on the project's nodes: White 4 h 04 min (repeat)
#   and 16,045 s, peak 32.2 GB; Black 31,740.7 s, peak 37,359,624 kB. The output is also written
#   to verify_<side>.log in the current folder.
# example: every case of $KIT/example/EXPECTED.txt; the cases marked db28 need DB28, the folder
#   of the 90 database files of 2 to 8 pieces (skipped if DB28 is not set). Seconds.
# Last line: "RUN: PASS" (exit 0) or "RUN: FAIL" (exit 1); exit 2 = wrong usage.
set -u
[ $# -eq 1 ] || { sed -n 2,16p "$0"; exit 2; }
[ -n "${KIT:-}" ] && [ -d "$KIT" ] || { echo "set KIT to the kit folder" >&2; exit 2; }
[ -n "${BUILD:-}" ] || { echo "set BUILD to the build folder of build.sh" >&2; exit 2; }
V=$BUILD/verify/dama_verify
[ -x "$V" ] || { echo "not found: $V (run build.sh first)" >&2; exit 2; }
ROOT='W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'
MANIFEST=98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985

final() {  # <W|B> <folder> <principal digest>
  goal=$1; dir=$2; p=$3; log=verify_$(basename "$dir").log
  [ -n "${DB:-}" ] && [ -d "$DB" ] || { echo "set DB to the database folder" >&2; exit 2; }
  set -- "$V" cert --richiesta NON_PERDE "$goal" "$ROOT" --db kingsrow2 "$DB" --pacchetto "$dir" "$dir/$p.txt"
  echo "+ $*"
  if [ -x /usr/bin/time ]; then /usr/bin/time -v "$@" > "$log" 2> "$log.time"; code=$?
  else "$@" > "$log"; code=$?; fi
  cat "$log"; echo "exit code $code"
  [ -f "$log.time" ] && grep -E 'Elapsed|Maximum resident' "$log.time"
  first=$(head -1 "$log")
  if [ "$code" -eq 0 ] && [ "$first" = VALIDO ] && grep -qx "PREMESSA COERENZA kingsrow2 $MANIFEST obiettivo $goal" "$log"; then
    echo "MEANING: the closure is valid for the request NON_PERDE $goal from the initial position,"
    echo "         under the coherence premise of the database $MANIFEST for goal $goal."
    echo "RUN: PASS"; exit 0
  fi
  echo "MEANING: not the expected verdict (see VERIFICATION_GUIDE.md, 'Reading the output')."
  echo "RUN: FAIL"; exit 1
}

example() {
  E=$KIT/example
  pass=0; failn=0; skip=0
  TAB=$(printf '\t')
  while IFS=$TAB read -r id expect goal root inst db pkg princ; do
    case $id in ''|'#'*) continue ;; esac
    set -- "$V" cert --richiesta NON_PERDE "$goal" "$root"
    [ "$inst" != dama ] && set -- "$@" --grafo "$E/$inst"
    if [ "$db" = db28 ]; then
      if [ -z "${DB28:-}" ]; then echo "SKIP  $id (needs DB28)"; skip=$((skip + 1)); continue; fi
      set -- "$@" --db kingsrow2 "$DB28"
    fi
    [ "$pkg" != - ] && set -- "$@" --pacchetto "$E/$pkg"
    set -- "$@" "$E/$princ"
    out=$("$@" 2>&1); code=$?
    first=$(echo "$out" | head -1)
    got=$(echo "$first" | awk '{print $1 ($2 != "" && $1 == "NON_VALIDO" ? " " $2 : "")}')
    if [ "$got" = "$expect" ]; then echo "PASS  $id: $first (exit $code)"; pass=$((pass + 1))
    else echo "FAIL  $id: expected '$expect', got '$first' (exit $code)"; echo "      + $*"; failn=$((failn + 1)); fi
  done < "$E/EXPECTED.txt"
  echo "example: $pass as expected, $failn not, $skip skipped"
  [ "$failn" -eq 0 ] && { echo "RUN: PASS"; exit 0; }
  echo "RUN: FAIL"; exit 1
}

case $1 in
  white) final W "$KIT/white" ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139 ;;
  black) final B "$KIT/black" b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 ;;
  example) example ;;
  *) echo "unknown case: $1" >&2; exit 2 ;;
esac
