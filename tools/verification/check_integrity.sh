#!/bin/sh
# check_integrity.sh -- rung 0 of the verification kit: are the files the published ones?
#
#   KIT=<kit folder> DB=<database folder> sh check_integrity.sh [-j <jobs>] <part>...
#
#   <part>  white      the closure "White does not lose"  ($KIT/white)
#           black      the closure "Black does not lose"  ($KIT/black)
#           database   the endgame database in $DB, against $KIT/SHA256SUMS.database and the
#                      manifest $KIT/tools/database.manifest
#           example    the small example ($KIT/example)
#           all        white black database example
#   -j <jobs>          files hashed in parallel (default 4)
#
# Needs only POSIX sh and GNU coreutils/findutils (sha256sum, head -c -32, stat, xargs -P): no build.
# Reads every byte of what it checks (white 134.8 GB, black 269.1 GB, database about 127 GB) and
# writes nothing. Each check prints PASS or FAIL; the last line is "INTEGRITY: PASS" (exit code 0)
# or "INTEGRITY: FAIL (<n> problems)" (exit code 1). Exit code 2: wrong usage.
#
# What is checked, and why (VERIFICATION_GUIDE.md, rung 0):
#  * closures: the number of files and of bytes; every file name is <64 hex digits>.txt|.bin; the
#    only .txt file is the published principal and its SHA-256 (after CR LF -> LF) is its name;
#    for every .bin file the last 32 bytes are the SHA-256 of all the bytes before them and equal
#    its name (the "content digest"); the principal's `rif` lines name exactly the .bin files.
#  * database: every file listed in SHA256SUMS.database is present, has the size written in the
#    manifest, and has the listed SHA-256; no other database file is in it; the manifest text hashes
#    to the identity 98caf23f... that the certificates declare.
set -u
JOBS=4
if [ "${1:-}" = "-j" ]; then JOBS=${2:?}; shift 2; fi
[ $# -ge 1 ] || { sed -n 2,18p "$0"; exit 2; }

WHITE_P=ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139
WHITE_N=2098
WHITE_BYTES=134805448012
BLACK_P=b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234
BLACK_N=3913
BLACK_BYTES=269136660700
DB_MANIFEST=98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985
DB_N=192

PROBLEMS=0
pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; PROBLEMS=$((PROBLEMS + 1)); }
need_kit() { [ -n "${KIT:-}" ] && [ -d "$KIT" ] || { echo "set KIT to the kit folder" >&2; exit 2; }; }

# Content digest of one binary certificate, checked: prints "<name> OK" or "<name> BAD <reason>".
# (Called by xargs; a separate sh so that it runs in parallel.)
BINCHECK='for f; do
  n=$(basename "$f" .bin)
  t=$(tail -c 32 "$f" | od -An -v -tx1 | tr -d " \n")
  h=$(head -c -32 "$f" | sha256sum | cut -c1-64)
  m=$(head -c 8 "$f")
  if [ "$m" != DAMACERT ]; then echo "$n BAD magic"
  elif [ "$t" != "$n" ]; then echo "$n BAD final-field-differs-from-name"
  elif [ "$h" != "$n" ]; then echo "$n BAD sha256-of-preceding-bytes-differs"
  else echo "$n OK"; fi
done'

check_closure() {  # <label> <folder> <principal digest> <files> <bytes>
  label=$1; dir=$2; p=$3; n=$4; bytes=$5
  echo "== $label: $dir"
  [ -d "$dir" ] || { fail "$label: folder $dir not found"; return; }
  dir=$(cd "$dir" && pwd -P)   # resolve a symbolic link to the folder, so that find enters it
  others=$(find "$dir" -mindepth 1 ! -type f | wc -l)
  [ "$others" -eq 0 ] && pass "$label: only regular files" || fail "$label: $others entries that are not regular files"
  count=$(find "$dir" -maxdepth 1 -type f | wc -l)
  sum=$(find "$dir" -maxdepth 1 -type f -exec stat -L -c %s {} + | awk '{s += $1} END {printf "%.0f", s}')
  [ "$count" -eq "$n" ] && pass "$label: $count files" || fail "$label: $count files, expected $n"
  [ "$sum" = "$bytes" ] && pass "$label: $sum bytes" || fail "$label: $sum bytes, expected $bytes"
  bad=$(find "$dir" -maxdepth 1 -type f | sed 's|.*/||' | grep -Ev '^[0-9a-f]{64}\.(txt|bin)$' | wc -l)
  [ "$bad" -eq 0 ] && pass "$label: every name is <64 hex digits>.txt or .bin" || fail "$label: $bad file names of another form"
  txts=$(find "$dir" -maxdepth 1 -type f -name '*.txt' | sed 's|.*/||')
  if [ "$txts" = "$p.txt" ]; then
    pass "$label: the only text file is the principal $p.txt"
    d=$(sed 's/\r$//' "$dir/$p.txt" | sha256sum | cut -c1-64)
    [ "$d" = "$p" ] && pass "$label: SHA-256 of the principal (CR LF -> LF) equals its name" \
                    || fail "$label: SHA-256 of the principal is $d, not $p"
    grep '^rif ' "$dir/$p.txt" | awk '{print $3}' | sed 's/^sha256://' | sort > "$TMPD/rif"
    find "$dir" -maxdepth 1 -type f -name '*.bin' | sed 's|.*/||; s|\.bin$||' | sort > "$TMPD/bin"
    if cmp -s "$TMPD/rif" "$TMPD/bin"; then
      pass "$label: the principal's $(wc -l < "$TMPD/rif") references name exactly the .bin files"
    else
      fail "$label: references and .bin files differ ($(comm -23 "$TMPD/rif" "$TMPD/bin" | wc -l) referenced but missing, $(comm -13 "$TMPD/rif" "$TMPD/bin" | wc -l) present but not referenced)"
    fi
  else
    fail "$label: text files found: $(echo $txts) (expected only $p.txt)"
  fi
  echo "   hashing every binary certificate ($JOBS in parallel) ..."
  find "$dir" -maxdepth 1 -type f -name '*.bin' -print0 | xargs -0 -r -n 8 -P "$JOBS" sh -c "$BINCHECK" sh > "$TMPD/res"
  nok=$(grep -c ' OK$' "$TMPD/res")
  nbad=$(grep -vc ' OK$' "$TMPD/res")
  if [ "$nbad" -eq 0 ]; then
    pass "$label: $nok binary certificates, each named by its content digest (final field = SHA-256 of the bytes before it)"
  else
    grep -v ' OK$' "$TMPD/res" | head -20 | sed 's/^/      /'
    fail "$label: $nbad binary certificates whose name is not their content digest"
  fi
}

check_database() {
  echo "== database: ${DB:-} against $KIT/SHA256SUMS.database"
  [ -n "${DB:-}" ] && [ -d "$DB" ] || { fail "database: set DB to the folder of the database files"; return; }
  DB=$(cd "$DB" && pwd -P)
  sums=$KIT/SHA256SUMS.database
  man=$KIT/tools/database.manifest
  [ -f "$sums" ] || { fail "database: $sums not found"; return; }
  [ -f "$man" ] || { fail "database: $man not found"; return; }
  l=$(grep -c . "$sums")
  [ "$l" -eq "$DB_N" ] && pass "database: SHA256SUMS.database lists $l files" || fail "database: SHA256SUMS.database lists $l files, expected $DB_N"
  mh=$(sha256sum < "$man" | cut -c1-64)
  [ "$mh" = "$DB_MANIFEST" ] && pass "database: the manifest text hashes to the declared identity $DB_MANIFEST" \
                             || fail "database: the manifest text hashes to $mh, not $DB_MANIFEST"
  # presence and sizes (manifest lines 4..: <name> <size> <expected CRC-32>)
  missing=0; wrongsize=0
  tail -n +4 "$man" | while read -r name size crc; do
    if [ ! -f "$DB/$name" ]; then echo "      missing: $name"
    else s=$(stat -L -c %s "$DB/$name"); [ "$s" = "$size" ] || echo "      size differs: $name has $s bytes, the manifest says $size"; fi
  done > "$TMPD/dbsize"
  missing=$(grep -c 'missing:' "$TMPD/dbsize"); wrongsize=$(grep -c 'size differs' "$TMPD/dbsize")
  head -20 "$TMPD/dbsize"
  [ "$missing" -eq 0 ] && pass "database: all $DB_N files present" || fail "database: $missing files missing"
  [ "$wrongsize" -eq 0 ] && pass "database: every size equals the manifest" || fail "database: $wrongsize files with a different size"
  tail -n +4 "$man" | awk '{print $1}' | sort > "$TMPD/want"
  awk '{print $2}' "$sums" | sed 's/^\*//' | sort > "$TMPD/listed"
  cmp -s "$TMPD/want" "$TMPD/listed" && pass "database: SHA256SUMS.database and the manifest name the same files" \
                                     || fail "database: SHA256SUMS.database and the manifest name different files"
  find "$DB" -mindepth 1 -maxdepth 1 | sed 's|.*/||' | sort > "$TMPD/have"
  # other files: a db*.cpr1 / db*.idx1 that is not in the list would be opened by the reader (or make it refuse
  # the folder), so it is a failure; anything else (a readme, a marker file) is only reported.
  comm -13 "$TMPD/want" "$TMPD/have" > "$TMPD/extra"
  dbextra=$(grep -Ec '^db.*\.(cpr1|idx1)$' "$TMPD/extra")
  other=$(grep -Evc '^db.*\.(cpr1|idx1)$' "$TMPD/extra")
  if [ "$dbextra" -eq 0 ]; then pass "database: no database file outside the list"
  else grep -E '^db.*\.(cpr1|idx1)$' "$TMPD/extra" | head -10 | sed 's/^/      extra: /'; fail "database: $dbextra database files not in the list (move them out of the folder)"; fi
  [ "$other" -eq 0 ] || echo "NOTE  database: $other other entries in the folder, ignored by the reader: $(grep -Ev '^db.*\.(cpr1|idx1)$' "$TMPD/extra" | head -5 | tr '\n' ' ')"
  if [ "$missing" -eq 0 ]; then
    echo "   computing SHA-256 of the $DB_N files ($JOBS in parallel) ..."
    ( cd "$DB" && awk '{print $2}' "$sums" | sed 's/^\*//' | xargs -r -n 4 -P "$JOBS" sha256sum ) | sort -k2 > "$TMPD/got"
    sed 's/ \*/  /' "$sums" | sort -k2 > "$TMPD/exp"
    if cmp -s "$TMPD/got" "$TMPD/exp"; then
      pass "database: all $DB_N SHA-256 digests equal SHA256SUMS.database"
    else
      join -1 2 -2 2 "$TMPD/exp" "$TMPD/got" | awk '$2 != $3 {print "      differs: " $1}' | head -20
      fail "database: some files differ from SHA256SUMS.database (see VERIFICATION_GUIDE.md, rung 0: the proofs are tied to these exact files)"
    fi
  fi
}

check_example() {
  echo "== example: $KIT/example"
  e=$KIT/example
  for c in nodb/white nodb/black db28/white db28/black; do
    for f in "$e/$c"/*.txt; do
      n=$(basename "$f" .txt); d=$(sed 's/\r$//' "$f" | sha256sum | cut -c1-64)
      [ "$d" = "$n" ] && pass "example $c: principal named by its digest" || fail "example $c: $n.txt has digest $d"
    done
    find "$e/$c" -maxdepth 1 -type f -name '*.bin' -print0 | xargs -0 -r sh -c "$BINCHECK" sh > "$TMPD/res"
    nbad=$(grep -vc ' OK$' "$TMPD/res")
    [ "$nbad" -eq 0 ] && pass "example $c: $(grep -c ' OK$' "$TMPD/res") binary certificates named by their content digest" \
                      || fail "example $c: $nbad binary certificates not named by their content digest"
  done
}

TMPD=$(mktemp -d) || exit 2
trap 'rm -rf "$TMPD"' EXIT
for part; do
  case $part in
    white) need_kit; check_closure white "$KIT/white" $WHITE_P $WHITE_N $WHITE_BYTES ;;
    black) need_kit; check_closure black "$KIT/black" $BLACK_P $BLACK_N $BLACK_BYTES ;;
    database) need_kit; check_database ;;
    example) need_kit; check_example ;;
    all) need_kit
         check_closure white "$KIT/white" $WHITE_P $WHITE_N $WHITE_BYTES
         check_closure black "$KIT/black" $BLACK_P $BLACK_N $BLACK_BYTES
         check_database; check_example ;;
    *) echo "unknown part: $part" >&2; exit 2 ;;
  esac
done
if [ "$PROBLEMS" -eq 0 ]; then echo "INTEGRITY: PASS"; exit 0; fi
echo "INTEGRITY: FAIL ($PROBLEMS problems)"; exit 1
