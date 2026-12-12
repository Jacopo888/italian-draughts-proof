# Audit 5 cluster job: build the independent checker sc5, cross-check its generator against ref/ on
# positions taken from the real certificates, run mutation tests, then check a whole closure.
# Parameters through the environment of this script (edited per side before submission):
#   SIDE=W|B
SIDE=${SIDE:-W}
if [ "$SIDE" = W ]; then
  PKG=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2/finale
  PRINC=ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
else
  PKG=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB/finale
  PRINC=b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt
fi
INIT="W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
SEED=${SEED:-20261123}
NSAMPLE=${NSAMPLE:-60}
DO_FULL=${DO_FULL:-1}
T_START=${T_START:-$(date +%s)}
E=$SRC/egdb_raw
A=$SRC/tools/audit/5
mkdir -p $BUILD/a5
echo "== build"
g++ -O3 -march=native -std=c++20 -I$E/include -I$E/src -o $BUILD/a5/sc5 $A/sc5.cpp $E/src/index.cpp $E/src/idx1.cpp \
  $E/src/decode.cpp $E/src/sha256.cpp $E/src/database.cpp $E/src/generated/tunstall_tables.cpp \
  $E/src/generated/crc_table.cpp -pthread || { echo BUILD FAILED; exit 1; }
SC5=$BUILD/a5/sc5
echo "DB=$DAMA_EGDB_FULL  PKG=$PKG"
ls $PKG | wc -l; du -sb $PKG
echo "== own sha vs sha256sum on the principal and one binary"
$SC5 sha $PKG/$PRINC; sha256sum $PKG/$PRINC
B1=$(ls $PKG | grep '\.bin$' | head -1); ls -l $PKG/$B1
$SC5 sha $PKG/$B1; head -c -32 $PKG/$B1 | sha256sum; head -c -40 $PKG/$B1 | sha256sum; tail -c 32 $PKG/$B1 | od -An -tx1 | tr -d ' \n'; echo

echo "== sample of $NSAMPLE files, seed $SEED"
ls $PKG | grep '\.bin$' | python3 -c "
import random,sys
n=[l.strip() for l in sys.stdin]
r=random.Random($SEED); s=r.sample(n,min($NSAMPLE,len(n)))
print('\n'.join(sorted(s)))" > $OUT/sample_$SIDE.txt
wc -l $OUT/sample_$SIDE.txt
/usr/bin/time -v $SC5 check --rules $SRC/docs/REGOLE.md --pkg $PKG --principal $PKG/$PRINC --request NON_PERDE $SIDE "$INIT" \
  --db $DAMA_EGDB_FULL --maxp 10 --dbhash 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 \
  --threads $NCPUS --only $OUT/sample_$SIDE.txt --files-out $OUT/sample_files_$SIDE.tsv --emit $SCRATCH/emit.txt 400 \
  > $OUT/sample_check_$SIDE.txt 2> $OUT/sample_check_$SIDE.err
echo "sample exit $?"; grep -v '^ERR ' $OUT/sample_check_$SIDE.txt | tail -30; grep -c '^ERR ' $OUT/sample_check_$SIDE.txt
tail -25 $OUT/sample_check_$SIDE.err

echo "== generator cross-check against ref/ on positions of the real certificates"
wc -l $SCRATCH/emit.txt
sort -u $SCRATCH/emit.txt | head -400000 | sed 's/^/succ /' > $SCRATCH/emit_succ.txt
wc -l $SCRATCH/emit_succ.txt
split -n l/$NCPUS -d -a 2 $SCRATCH/emit_succ.txt $SCRATCH/part_
for f in $SCRATCH/part_*; do
  ( $SC5 batch < $f > $f.mine; python3 -I -B $SRC/ref/dama_ref.py batch < $f > $f.ref ) &
done
wait
cat $SCRATCH/part_??.mine > $SCRATCH/all.mine; cat $SCRATCH/part_??.ref > $SCRATCH/all.ref
cmp $SCRATCH/all.mine $SCRATCH/all.ref && echo "GENCHECK SAME on $(wc -l < $SCRATCH/emit_succ.txt) positions"
grep -c '^\.$' $SCRATCH/all.mine
python3 - $SCRATCH/emit_succ.txt $SCRATCH/all.mine $SCRATCH/all.ref <<'EOF' > $OUT/gencheck_$SIDE.txt
import sys
pos=[l.split(' ',1)[1].strip() for l in open(sys.argv[1])]
a=open(sys.argv[2]).read().split('.\n'); b=open(sys.argv[3]).read().split('.\n')
def cnt(f): return sum(len([x for x in q[1:].split(',') if x]) for q in f.split(':')[1:])
caps=diff=0; pieces={}
for p,x,y in zip(pos,a,b):
    pieces[cnt(p)]=pieces.get(cnt(p),0)+1
    s=[t for t in x.split('\n') if t]
    if s and cnt(s[0])<cnt(p): caps+=1
    if x!=y: diff+=1; print('DIFF',p)
print('positions',len(pos),'with captures',caps,'differences',diff)
print('pieces histogram',sorted(pieces.items()))
EOF
tail -3 $OUT/gencheck_$SIDE.txt

echo "== mutation tests on the smallest binary file of the sample"
for MSEL in smallest median; do
if [ $MSEL = smallest ]; then SMALL=$(for f in $(cat $OUT/sample_$SIDE.txt); do echo "$(stat -c %s $PKG/$f) $f"; done | sort -n | head -1 | cut -d' ' -f2)
else SMALL=$(for f in $(cat $OUT/sample_$SIDE.txt); do echo "$(stat -c %s $PKG/$f) $f"; done | sort -n | awk 'NR==30' | cut -d' ' -f2); fi
echo "$MSEL $SMALL"
rm -rf $SCRATCH/mut; mkdir -p $SCRATCH/mut
python3 $A/binedit.py info $PKG/$SMALL
python3 $A/binedit.py mutate $PKG/$SMALL $SCRATCH/mut 5 > $SCRATCH/mut/list.txt
cat $SCRATCH/mut/list.txt
while read tag exp name; do
  root=$(python3 -c "
import sys; sys.path.insert(0,'$A'); import binedit
h=binedit.read('$SCRATCH/mut/$name'); k=h['root']
stm='W' if k[0]==0 else 'B'
import struct; w,b,kk=struct.unpack('>III',k[1:])
def l(m): return ','.join(('K' if kk>>(s-1)&1 else '')+str(s) for s in range(1,33) if m>>(s-1)&1)
g='W' if h['goal']==0 else 'B'
print(g, f'{stm}:W{l(w)}:B{l(b)}')")
  set -- $root
  [ $# -eq 2 ] || { echo "MUTANT $tag could not read root"; continue; }
  $SC5 check --rules $SRC/docs/REGOLE.md --pkg $SCRATCH/mut --principal $SCRATCH/mut/$name --request NON_PERDE $1 "$2" \
     --db $DAMA_EGDB_FULL --maxp 10 --threads 4 > $SCRATCH/mut/$tag.out 2>&1
  echo "MUTANT $tag expected [$exp] -> $(grep '^VERDICT' $SCRATCH/mut/$tag.out) $(grep '^ERRORS' $SCRATCH/mut/$tag.out | tr '\n' ' ')"
done < $SCRATCH/mut/list.txt
mkdir -p $OUT/mut_$MSEL; cp $SCRATCH/mut/*.out $OUT/mut_$MSEL/ 2>/dev/null
done

if [ "$DO_FULL" = 1 ]; then
FULL_MIN=$(( 113 - ($(date +%s) - T_START) / 60 ))
echo "== full closure, $FULL_MIN minutes at most"
timeout ${FULL_MIN}m /usr/bin/time -v $SC5 check --rules $SRC/docs/REGOLE.md --pkg $PKG --principal $PKG/$PRINC --request NON_PERDE $SIDE "$INIT" \
  --db $DAMA_EGDB_FULL --maxp 10 --dbhash 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 \
  --threads $NCPUS --files-out $OUT/full_files_$SIDE.tsv > $OUT/full_check_$SIDE.txt 2> $OUT/full_check_$SIDE.err
echo "full exit $?"; grep -v '^ERR ' $OUT/full_check_$SIDE.txt | tail -40; grep -c '^ERR ' $OUT/full_check_$SIDE.txt; tail -25 $OUT/full_check_$SIDE.err
fi
