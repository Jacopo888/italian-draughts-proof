#!/bin/sh
# run_second_checker.sh -- rung 2: run the independent second checker sc5 (audit 5).
#
#   KIT=<kit> SRC=<source> BUILD=<build> DB=<database folder> [THREADS=n] sh run_second_checker.sh white
#   KIT=<kit> SRC=<source> BUILD=<build> DB=<database folder> [THREADS=n] sh run_second_checker.sh black
#   KIT=<kit> SRC=<source> BUILD=<build> [DB28=<2-8 folder>] sh run_second_checker.sh example
#
# sc5 shares with dama_verify only the database reader egdb_raw/ and the documents (see
# VERIFICATION_GUIDE.md, rung 2). It computes the rules digest itself from $SRC/docs/REGOLE.md,
# checks every file of the closure and every record, uses all THREADS (default: all cores), and
# reports every error it finds (not only the first). Logged run times of audit 5 on 28 cores:
# White 3 min 11 s, Black 6 min 53 s. The output is also written to sc5_<case>.log.
# Last line: "RUN: PASS" (exit 0) when sc5 prints "VERDICT NO_DISAGREEMENT" and found the expected
# closure; "RUN: FAIL" (exit 1) otherwise; exit 2 = wrong usage.
set -u
[ $# -eq 1 ] || { sed -n 2,15p "$0"; exit 2; }
[ -n "${KIT:-}" ] && [ -d "$KIT" ] || { echo "set KIT to the kit folder" >&2; exit 2; }
[ -n "${SRC:-}" ] && [ -f "$SRC/docs/REGOLE.md" ] || { echo "set SRC to the unpacked source folder" >&2; exit 2; }
[ -n "${BUILD:-}" ] || { echo "set BUILD to the build folder of build.sh" >&2; exit 2; }
S=$BUILD/sc5/sc5
[ -x "$S" ] || { echo "not found: $S (run build.sh first)" >&2; exit 2; }
THREADS=${THREADS:-$(nproc)}
ROOT='W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'
MANIFEST=98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985

sc5() {  # <log> <expected "CLOSURE_SIZE" text or -> <sc5 arguments...>
  log=$1; want=$2; shift 2
  set -- "$S" check --rules "$SRC/docs/REGOLE.md" "$@" --threads "$THREADS"
  echo "+ $*"
  "$@" > "$log" 2> "$log.err"; code=$?
  grep -v '^PROGRESS' "$log" | grep -v '^ERR ' ; grep -c '^ERR ' "$log" | sed 's/^/ERR lines: /'
  echo "exit code $code"
  ok=1
  grep -q '^VERDICT NO_DISAGREEMENT' "$log" || ok=0
  [ "$want" = - ] || grep -q "^CLOSURE_SIZE $want" "$log" || { echo "closure size differs from: $want"; ok=0; }
  grep -q '^WARNING' "$log" && ok=0
  [ "$ok" -eq 1 ]
}

final() {  # <W|B> <folder> <principal> <closure size text>
  [ -n "${DB:-}" ] && [ -d "$DB" ] || { echo "set DB to the database folder" >&2; exit 2; }
  if sc5 "sc5_$(basename "$2").log" "$4" --pkg "$2" --principal "$2/$3.txt" --request NON_PERDE "$1" "$ROOT" \
         --db "$DB" --maxp 10 --dbhash "$MANIFEST"; then echo "RUN: PASS"; exit 0; fi
  echo "RUN: FAIL"; exit 1
}

case $1 in
  white) final W "$KIT/white" ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139 \
               "files 2098 bytes 134805448012 records 4212569887" ;;
  black) final B "$KIT/black" b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 \
               "files 3913 bytes 269136660700 records 8410324036" ;;
  example)
    E=$KIT/example; bad=0
    for c in nodb/white:W nodb/black:B; do
      d=${c%:*}; g=${c#*:}
      sc5 "sc5_example_$(echo "$d" | tr / _).log" - --pkg "$E/$d" --principal "$(ls "$E/$d"/*.txt)" \
          --request NON_PERDE "$g" W:WK29:BK4 || bad=1
    done
    if [ -n "${DB28:-}" ]; then
      for c in db28/white:W db28/black:B; do
        d=${c%:*}; g=${c#*:}
        sc5 "sc5_example_$(echo "$d" | tr / _).log" - --pkg "$E/$d" --principal "$(ls "$E/$d"/*.txt)" \
            --request NON_PERDE "$g" W:W7,9,10,28:B5,12,20,24 --db "$DB28" --maxp 8 || bad=1
      done
    else echo "SKIP  db28 cases (set DB28 to the folder of the 2-8 piece files)"; fi
    if [ "$bad" -eq 0 ]; then echo "RUN: PASS"; exit 0; fi
    echo "RUN: FAIL"; exit 1 ;;
  *) echo "unknown case: $1" >&2; exit 2 ;;
esac
