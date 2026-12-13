#!/bin/bash
# Audit 2: hand-made adversarial certificates on real positions (text and binary).
# usage: attacchi.sh <dama_verify> <workdir>
# Each case prints: <name> <expected> <got first line>. A case whose expected is NON_VALIDO and got
# VALIDO would be a finding.
set -u
V=$1; W=$2
rm -rf "$W"; mkdir -p "$W"; cd "$W"
R=$("$V" impronta-regole)
H() { printf 'CERTIFICATO 1\nistanza dama\ntipo %s\nobiettivo %s\nradice %s\nregole %s\ndatabase %s\n' "$1" "$2" "$3" "$R" "$4"; }
run() {  # name expected args...
  local n=$1 e=$2; shift 2
  local out; out=$("$V" cert "$@" 2>&1 | head -1)
  local got=${out%% *}
  local flag=""; [ "$e" = NON_VALIDO ] && [ "$got" = VALIDO ] && flag="   <<<<< ACCEPTED"
  printf '%-34s %-10s %s%s\n' "$n" "$e" "$out" "$flag"
}
ROOT=W:WK14:B13
# the valid base (CERTIFICATE_SPEC R3): White wins with quiet moves
{ H NON_PERDE W $ROOT nessuno; printf 'scelta W:WK14:B13 B:WK18:B13\ntutte B:WK18:B13\nscelta W:WK18:B17 B:WK21:B17\ntutte B:WK21:B17\nfine\n'; } > base.txt
run base VALIDO --richiesta NON_PERDE W $ROOT base.txt
# 1. the opponent's only reply removed
grep -v '^tutte B:WK18:B13' base.txt > a1.txt; run drop_reply NON_VALIDO --richiesta NON_PERDE W $ROOT a1.txt
# 2. side to move of the root flipped in the request / goal swapped
run flip_side_request NON_VALIDO --richiesta NON_PERDE W B:WK14:B13 base.txt
run swap_goal_request NON_VALIDO --richiesta NON_PERDE B $ROOT base.txt
sed 's/^obiettivo W/obiettivo B/' base.txt > a2.txt; run swap_goal_both NON_VALIDO --richiesta NON_PERDE B $ROOT a2.txt
# 3. non-canonical request FEN (spaces/order) -> canonicalised, same certificate
run noncanonical_request VALIDO --richiesta NON_PERDE W "W:WK14:B13." base.txt
# 4. binary: convert, then forge: change one record byte and keep the old trailer (claims the old digest)
"$V" converti base.txt base.bin > /dev/null
HB=$("$V" impronta base.bin)
run base_bin VALIDO --richiesta NON_PERDE W $ROOT base.bin
python3 - <<'EOF'
b = bytearray(open("base.bin", "rb").read())
# flip the genre of the last node record (nodes section ends 40 + 32 bytes before the end)
b[-40 - 32 - 4 * 32 + 13] ^= 0x03
open("forged.bin", "wb").write(b)
open("trailing.bin", "wb").write(bytes(open("base.bin", "rb").read()) + b"\0")
EOF
run forged_trailer_principal NON_VALIDO --richiesta NON_PERDE W $ROOT forged.bin
run trailing_garbage NON_VALIDO --richiesta NON_PERDE W $ROOT trailing.bin
# 5. a principal that exits to the binary by hash, with a FORGED file claiming that digest in the package
mkdir -p pk1; cp forged.bin pk1/a_forged.bin; cp base.bin pk1/z_real.bin
{ H NON_PERDE W $ROOT nessuno; printf 'rif 1 sha256:%s NON_PERDE W %s\nuscita B:WK18:B13 1\nscelta W:WK14:B13 B:WK18:B13\nfine\n' "$HB" $ROOT; } > p1.txt
run forged_file_in_package NON_VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk1 p1.txt
mkdir -p pk2; cp base.bin pk2/
run real_file_in_package VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk2 p1.txt
# 6. exit into a certificate of the wrong type (PERDE for the same goal) / wrong declared root
sed 's/NON_PERDE W W:WK14:B13$/PERDE W W:WK14:B13/' p1.txt > p2.txt; run ref_wrong_type NON_VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk2 p2.txt
sed "s/NON_PERDE W W:WK14:B13\$/NON_PERDE W W:WK18:B17/" p1.txt > p3.txt; run ref_wrong_root NON_VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk2 p3.txt
# 7. exit to a node that is in the referred certificate only as an exit, not a record
{ H NON_PERDE W W:WK18:B17 nessuno; printf 'rif 1 sha256:%s NON_PERDE W %s\nuscita B:WK21:B17 1\nscelta W:WK18:B17 B:WK21:B17\nfine\n' "$HB" $ROOT; } > mid.txt
HM=$("$V" impronta mid.txt); mkdir -p pk3; cp base.bin mid.txt pk3/
{ H NON_PERDE W $ROOT nessuno; printf 'rif 1 sha256:%s NON_PERDE W W:WK18:B17\nuscita W:WK18:B17 1\nscelta W:WK14:B13 B:WK18:B13\ntutte B:WK18:B13\nfine\n' "$HM"; } > p4.txt
run chain_two_levels VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk3 p4.txt
sed 's/^uscita W:WK18:B17 1/uscita B:WK21:B17 1/; s/^tutte B:WK18:B13/tutte B:WK18:B13\nscelta W:WK18:B17 B:WK21:B17/' p4.txt > p5.txt
# p5: B:WK21:B17 is only an EXIT of mid.txt (and a record of base.bin): E_USCITA_NON_COPERTA expected
run exit_to_an_exit NON_VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk3 p5.txt
# 8. mutual NON_PERDE references without ground: A exits to B's root, B exits to A's root, no records that win
{ H NON_PERDE W $ROOT nessuno; printf 'nome cy_a\n' >/dev/null; } > /dev/null
{ printf 'CERTIFICATO 1\nnome cya\n'; H NON_PERDE W $ROOT nessuno | tail -n +2; printf 'rif 1 nome:cyb NON_PERDE W B:WK18:B13\nuscita B:WK18:B13 1\nscelta W:WK14:B13 B:WK18:B13\nfine\n'; } > cya.txt
{ printf 'CERTIFICATO 1\nnome cyb\n'; H NON_PERDE W B:WK18:B13 nessuno | tail -n +2; printf 'rif 1 nome:cya NON_PERDE W W:WK14:B13\nuscita W:WK18:B17 1\ntutte B:WK18:B13\nfine\n'; } > cyb.txt
mkdir -p pk4; cp cya.txt cyb.txt pk4/
run mutual_exits_without_ground NON_VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk4 cya.txt
# 9. a false claim: Black does not lose from B:WK18:B13? (White wins) attempted with a cycle through exits
{ printf 'CERTIFICATO 1\nnome fa\n'; H NON_PERDE B B:WK18:B13 nessuno | tail -n +2; printf 'rif 1 nome:fb NON_PERDE B W:WK18:B17\nuscita W:WK18:B17 1\nscelta B:WK18:B13 W:WK18:B17\nfine\n'; } > fa.txt
{ printf 'CERTIFICATO 1\nnome fb\n'; H NON_PERDE B W:WK18:B17 nessuno | tail -n +2; printf 'rif 1 nome:fa NON_PERDE B B:WK18:B13\nuscita B:WK21:B17 1\ntutte W:WK18:B17\nfine\n'; } > fb.txt
mkdir -p pk5; cp fa.txt fb.txt pk5/
run false_claim_cycle NON_VALIDO --richiesta NON_PERDE B B:WK18:B13 --pacchetto pk5 fa.txt
# 10. database leaves: a fake table that lies; the premise must be printed; a non-leaf (capture pending) refused
printf 'TABELLA-FINTA 1\ncopertura 2\nB:WK18:B13 P\nW:WK14:B10 P\nB:WK14:B10 P\nfine\n' > t.txt
HT=$("$V" impronta t.txt)
{ H NON_PERDE B B:WK18:B13 "finta $HT"; printf 'foglia B:WK18:B13\nfine\n'; } > l1.txt
"$V" cert --richiesta NON_PERDE B B:WK18:B13 --db finta t.txt l1.txt | sed 's/^/    lying table: /' | head -2
{ H NON_PERDE B B:WK14:B10 "finta $HT"; printf 'foglia B:WK14:B10\nfine\n'; } > l2.txt
run leaf_other_side_capture NON_VALIDO --richiesta NON_PERDE B B:WK14:B10 --db finta t.txt l2.txt
{ H NON_PERDE B B:WK18:B13 "finta $HT"; printf 'foglia B:WK18:B13\nfine\n'; } > l3.txt
run leaf_without_db_loaded NON_VALIDO --richiesta NON_PERDE B B:WK18:B13 l3.txt
# 11. duplicates in text: same node twice (record + exit)
{ H NON_PERDE W $ROOT nessuno; printf 'rif 1 sha256:%s NON_PERDE W %s\nuscita B:WK18:B13 1\ntutte B:WK18:B13\nscelta W:WK14:B13 B:WK18:B13\nfine\n' "$HB" $ROOT; } > d1.txt
run record_and_exit_same_node NON_VALIDO --richiesta NON_PERDE W $ROOT --pacchetto pk2 d1.txt
# 12. empty / truncated
: > e.txt; run empty_file NON_VALIDO --richiesta NON_PERDE W $ROOT e.txt
head -c 300 base.bin > tr.bin; run truncated_binary NON_VALIDO --richiesta NON_PERDE W $ROOT tr.bin
head -n 9 base.txt > tr.txt; run truncated_text NON_VALIDO --richiesta NON_PERDE W $ROOT tr.txt
# 13. --memoria 1 (smallest cache) must not change the verdict
run memoria_1 VALIDO --memoria 1 --richiesta NON_PERDE W $ROOT --pacchetto pk3 p4.txt
