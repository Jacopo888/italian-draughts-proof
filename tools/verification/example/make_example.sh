#!/bin/sh
# make_example.sh -- how the files of example/ were produced (kept for transparency; a verifier does
# not need to run it). It uses only the project's own programs: the solver (dama_solver, untrusted,
# it only proposes certificates), the checker's converter and digest tool (dama_verify converti,
# dama_verify impronta) and a few lines of Python for one binary variant.
#
#   make_example.sh <dama_solver> <dama_verify> <2-8 piece database folder> <output folder>
#
# The output folder must not exist. Layout produced:
#   miniature/        abstract 4-node graph and two certificates (checked with --grafo)
#   nodb/white/       closure "White does not lose" from W:WK29:BK4, no database
#   nodb/black/       closure "Black does not lose" from the same position, no database
#   db28/white/       closure "White does not lose" from W:W7,9,10,28:B5,12,20,24, leaves on the
#   db28/black/       2-8 piece Kingsrow database; and the same for Black
#   broken/           deliberately wrong variants (see EXPECTED.txt)
set -eu
[ $# -eq 4 ] || { sed -n 2,16p "$0"; exit 2; }
SOLVER=$1; V=$2; DB28=$3; OUT=$4
[ ! -e "$OUT" ] || { echo "output folder exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
TMP=$OUT/.tmp
mkdir -p "$TMP" "$OUT/miniature" "$OUT/broken"
ln -s "$DB28" "$TMP/db28"     # a path without spaces, so that it can be passed unquoted below
DB28=$TMP/db28
R=$("$V" impronta-regole)
run() { echo "+ $*" >&2; "$@"; }

# ------------------------------------------------------------------ miniature (abstract graph)
cat > "$OUT/miniature/graph.txt" <<'EOF'
GRAFO 1
# node <id> <side to move> -> <successors>
nodo a W -> b
nodo b B -> a c
nodo c W -> b d
nodo d B ->
fine
EOF
cat > "$OUT/miniature/white.txt" <<'EOF'
CERTIFICATO 1
nome white
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
tutte b
scelta c d
tutte d
fine
EOF
cat > "$OUT/miniature/black.txt" <<'EOF'
CERTIFICATO 1
nome black
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
scelta b a
fine
EOF
cat > "$OUT/miniature/black_wrong.txt" <<'EOF'
CERTIFICATO 1
nome black_wrong
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
scelta b c
tutte c
fine
EOF

# ------------------------------------------------------------------ helpers
# solve <goal> <fen> <dbopt...>: runs the solver, prints the path of the binary certificate.
solve() {
  goal=$1; fen=$2; shift 2
  d=$TMP/job$(printf '%s%s' "$goal" "$fen" | sha256sum | cut -c1-12)
  rm -rf "$d"
  run "$SOLVER" risolvi --obiettivo "$goal" --fen "$fen" "$@" --formato binario --max-secondi 60 --uscita "$d" > "$d.log" 2>&1
  grep -q '^esito NON_PERDE' "$d/esito.txt" || { echo "solver did not prove $goal from $fen" >&2; exit 1; }
  echo "$d/certificato.bin"
}
# witness <goal> <fen> <dbopt...>: the solver's chosen move at <fen> (X to move), from a text run.
witness() {
  goal=$1; fen=$2; shift 2
  d=$TMP/w$(printf '%s%s' "$goal" "$fen" | sha256sum | cut -c1-12)
  rm -rf "$d"
  run "$SOLVER" risolvi --obiettivo "$goal" --fen "$fen" "$@" --formato testo --max-secondi 60 --uscita "$d" > "$d.log" 2>&1
  grep -q '^esito NON_PERDE' "$d/esito.txt" || { echo "solver did not prove $goal from $fen" >&2; exit 1; }
  awk -v f="$fen" '$1 == "scelta" && $2 == f {print $3}' "$d/certificato.txt"
}
# compose <goal> <root> <dbline> <folder> <records file> <exit fen>... : writes the principal text
# certificate (records given in a file, one per line) with one reference and one exit per exit
# position; the exit certificates are produced by the solver and named by their content digest.
compose() {
  goal=$1; root=$2; dbline=$3; dir=$4; recs=$5; shift 5
  mkdir -p "$dir"
  {
    printf 'CERTIFICATO 1\nistanza dama\ntipo NON_PERDE\nobiettivo %s\nradice %s\nregole %s\ndatabase %s\n' \
      "$goal" "$root" "$R" "$dbline"
  } > "$TMP/head.txt"
  : > "$TMP/rif.txt"; : > "$TMP/usc.txt"
  i=0
  for e in "$@"; do
    i=$((i + 1))
    b=$(solve "$goal" "$e" $DBOPT)
    h=$("$V" impronta "$b")
    cp "$b" "$dir/$h.bin"
    printf 'rif %d sha256:%s NON_PERDE %s %s\n' "$i" "$h" "$goal" "$e" >> "$TMP/rif.txt"
    printf 'uscita %s %d\n' "$e" "$i" >> "$TMP/usc.txt"
  done
  cat "$TMP/head.txt" "$TMP/rif.txt" "$TMP/usc.txt" "$recs" > "$TMP/p.txt"
  printf 'fine\n' >> "$TMP/p.txt"
  p=$("$V" impronta "$TMP/p.txt")
  mv "$TMP/p.txt" "$dir/$p.txt"
  echo "$p"
}

# ------------------------------------------------------------------ nodb: king against king
ROOT=W:WK29:BK4
DBOPT=""
w=$(witness W "$ROOT")
printf 'scelta %s %s\ntutte %s\n' "$ROOT" "$w" "$w" > "$TMP/recs.txt"
PW=$(compose W "$ROOT" nessuno "$OUT/nodb/white" "$TMP/recs.txt" $("$V" succ "$w"))
printf 'tutte %s\n' "$ROOT" > "$TMP/recs.txt"
PB=$(compose B "$ROOT" nessuno "$OUT/nodb/black" "$TMP/recs.txt" $("$V" succ "$ROOT"))

# ------------------------------------------------------------------ db28: eight pieces, 2-8 database
ROOT8=W:W7,9,10,28:B5,12,20,24
DBOPT="--db kingsrow2 $DB28"
M=$("$SOLVER" risolvi --obiettivo W --fen "$ROOT8" --db kingsrow2 "$DB28" --formato testo --max-secondi 60 --uscita "$TMP/m" > /dev/null 2>&1; awk '$1 == "database" {print $3}' "$TMP/m/certificato.txt")
w8=$(witness W "$ROOT8" $DBOPT)
printf 'scelta %s %s\ntutte %s\n' "$ROOT8" "$w8" "$w8" > "$TMP/recs.txt"
QW=$(compose W "$ROOT8" "kingsrow2 $M" "$OUT/db28/white" "$TMP/recs.txt" $("$V" succ "$w8"))
printf 'tutte %s\n' "$ROOT8" > "$TMP/recs.txt"
QB=$(compose B "$ROOT8" "kingsrow2 $M" "$OUT/db28/black" "$TMP/recs.txt" $("$V" succ "$ROOT8"))

# ------------------------------------------------------------------ broken variants
P=$OUT/nodb/white/$PW.txt
# 1. a reply of Black is not covered: drop the last exit line
awk '/^uscita/ {last = NR} {line[NR] = $0} END {for (i = 1; i <= NR; i++) if (i != last) print line[i]}' "$P" \
  > "$OUT/broken/1_missing_reply.txt"
# 2. the witness of the root is not a legal move (the king jumps two squares)
sed "s|^scelta $ROOT .*|scelta $ROOT B:WK22:BK4|" "$P" > "$OUT/broken/2_illegal_witness.txt"
# 3. 'tutte' (all moves) written on the root of the Black certificate, where White is to move and it is
#    Black's certificate: correct.  Swap it into 'scelta' with a witness: wrong kind for that node.
s1=$("$V" succ "$ROOT" | head -1)
sed "s|^tutte $ROOT\$|scelta $ROOT $s1|" "$OUT/nodb/black/$PB.txt" > "$OUT/broken/3_wrong_kind.txt"
# 4. an exit that points to the wrong referenced certificate (indices of the first two exits swapped)
awk '/^uscita/ {n++; if (n == 1) {$3 = 2} else if (n == 2) {$3 = 1}} {print}' "$P" > "$OUT/broken/4_exit_wrong_reference.txt"
# 5. one byte of one binary certificate changed (the package is a copy of nodb/white)
mkdir -p "$OUT/broken/5_corrupted_byte"
cp "$OUT/nodb/white/"* "$OUT/broken/5_corrupted_byte/"
B5=$(ls "$OUT/broken/5_corrupted_byte/" | grep '\.bin$' | head -1)
printf '\001' | dd of="$OUT/broken/5_corrupted_byte/$B5" bs=1 seek=300 conv=notrunc status=none
# 6. two node records of a binary certificate swapped, every hash recomputed (a well-formed file
#    whose only defect is the order of its records)
B6=$(ls "$OUT/nodb/white/" | grep '\.bin$' | head -1)
python3 -I - "$OUT/nodb/white/$B6" "$TMP/b6.bin" <<'PY'
import hashlib, struct, sys
b = bytearray(open(sys.argv[1], "rb").read())
R, U, M = struct.unpack(">QQQ", b[128:152])
off_nodes = struct.unpack(">Q", b[176:184])[0]
assert M >= 2 and M <= 65536
n0 = off_nodes
b[n0:n0 + 32], b[n0 + 32:n0 + 64] = b[n0 + 32:n0 + 64], b[n0:n0 + 32]   # swap records 0 and 1
blk = n0 + 32 * M
b[blk:blk + 32] = hashlib.sha256(bytes(b[n0:blk])).digest()            # block hash
b[-32:] = hashlib.sha256(bytes(b[:-32])).digest()                      # file hash (trailer)
open(sys.argv[2], "wb").write(bytes(b))
PY
H6=$("$V" impronta "$TMP/b6.bin")
mv "$TMP/b6.bin" "$OUT/broken/6_records_out_of_order_$H6.bin"
# 7. the root of the db28 White principal written as a database leaf, but White has a capture there
P8=$OUT/db28/white/$QW.txt
sed "s|^scelta $ROOT8 .*|foglia $ROOT8|" "$P8" > "$OUT/broken/7_leaf_with_capture.txt"
# 8. an extra record (not reachable from the root) claiming as a leaf a position that the database
#    labels as lost for White: every record is checked, reachable or not
sed "s|^fine\$|foglia W:W30:BK4\nfine|" "$P8" > "$OUT/broken/8_false_leaf.txt"

rm -rf "$TMP"
echo "nodb  white $PW  black $PB"
echo "db28  white $QW  black $QB  database $M"
