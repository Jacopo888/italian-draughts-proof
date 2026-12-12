#!/bin/sh
# dama-check -- entry point of the verifier image (docker/Dockerfile). See docker/README.md.
set -u
SRC=${DAMA_SRC:-/opt/dama/src}        # overridable only to test this script outside the image
BUILD=${DAMA_BUILD:-/opt/dama/build}
KIT=${DAMA_KIT:-/opt/dama/kit}
T=$SRC/tools/verification
export SRC BUILD KIT

usage() {
  cat <<'EOF'
Italian draughts weak solution: verifier image (no database, no certificates inside).

  docker run --rm [volumes] italian-draughts-proof <command>

Volumes (mount read-only with :ro; mount only what the command needs):
  /data/white    the folder "white" of the certificates (2,098 files, 134.8 GB)
  /data/black    the folder "black" of the certificates (3,913 files, 269.1 GB)
  /data/db       the endgame database folder (192 files of Ed Gilbert's Kingsrow Italian WLD db, ~118 GB)
  /data/db28     optional: a folder with only the 90 files of 2-8 pieces (for the db28 cases of the example)
  /data/quick    a folder of downloaded certificate files, for "quick"
  /work          logs are written here (current folder of the commands); mount a folder to keep them

Commands:
  selftest              rules digest, checker self-test, perft 6 of the initial position (seconds)
  example               the kit example with both checkers: valid and broken cases (seconds)
  quick [folder]        quick check of downloaded certificate files against certificates/MANIFEST.tsv
                        (default folder /data/quick; minutes; proves identity, not validity)
  integrity <part>...   rung 0, no build involved: white | black | database | example | all
  verify white|black    rung 1: the project's checker on a full closure (single-threaded; hours; ~36 GiB RAM)
  second white|black    rung 2: the independent second checker sc5 on a full closure (all cores)
  sums                  SHA-256 of the executables in this image
  shell                 a shell inside the image
EOF
}

have() { [ -d "$1" ] && [ -n "$(ls -A "$1" 2>/dev/null)" ]; }
need() { have "$1" || { echo "mount $2 at $1 (docker run -v <folder>:$1:ro ...)" >&2; exit 2; }; }
have /data/db28 && { DB28=/data/db28; export DB28; }

cmd=${1:-help}
[ $# -gt 0 ] && shift
case $cmd in
  help|-h|--help) usage ;;
  selftest)
    echo "rules digest embedded in dama_verify (must be 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f):"
    "$BUILD/verify/dama_verify" impronta-regole || exit 1
    printf 'rules digest of docs/REGOLE.md: '; sed 's/\r$//' "$SRC/docs/REGOLE.md" | sha256sum
    "$BUILD/verify/dama_verify" selftest || exit 1
    root='W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'
    a=$("$BUILD/verify/dama_verify" perft "$root" 6); b=$("$BUILD/sc5/sc5" perft "$root" 6)
    echo "perft 6 of the initial position: dama_verify $a, sc5 $b (must be 36473)"
    [ "$a" = 36473 ] && [ "$b" = 36473 ] && echo "SELFTEST: PASS" || { echo "SELFTEST: FAIL"; exit 1; } ;;
  example)
    sh "$T/check_integrity.sh" example || exit 1
    sh "$T/run_verifier.sh" example || exit 1
    sh "$T/run_second_checker.sh" example || exit 1 ;;
  quick)
    dir=${1:-/data/quick}
    need "$dir" "a folder of downloaded certificate files"
    exec python3 "$T/quick_check.py" "$dir" ;;
  integrity)
    [ $# -ge 1 ] || { echo "integrity needs a part: white | black | database | example | all" >&2; exit 2; }
    for p; do case $p in white) need /data/white "the white folder" ;; black) need /data/black "the black folder" ;;
      database) need /data/db "the database folder"; DB=/data/db; export DB ;;
      all) need /data/white "the white folder"; need /data/black "the black folder"; need /data/db "the database folder"
           DB=/data/db; export DB ;; esac; done
    exec sh "$T/check_integrity.sh" -j "${JOBS:-$(nproc)}" "$@" ;;
  verify|second)
    side=${1:-}
    case $side in white|black) ;; *) echo "$cmd needs white or black" >&2; exit 2 ;; esac
    need "/data/$side" "the $side folder"; need /data/db "the database folder"; DB=/data/db; export DB
    if [ "$cmd" = verify ]; then exec sh "$T/run_verifier.sh" "$side"; fi
    exec sh "$T/run_second_checker.sh" "$side" ;;
  sums) cat "$BUILD/SHA256SUMS" ;;
  shell) exec /bin/sh "$@" ;;
  *) usage >&2; exit 2 ;;
esac
