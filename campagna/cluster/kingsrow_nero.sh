# kingsrow_nero.sh -- docs/CAMPAIGN.md 31: Kingsrow for the Black campaign's hard exits, prepared once per PBS job.
# Sourced by campagna_nero.sh and aiutante_nero.sh (and the path test) on the node, after SRC, SCRATCH, OUT, NCPUS.
# The same steps as tools/gara/kr_job.sh (opus/gara-satura): check the engine's hashes, compile the host inside the
# image, make the Wine prefix, `valida` (conventions); then a wrapper K/punteggi.sh that campagna.py calls as
#   K/punteggi.sh <positions file> <seconds> <scores tsv> <engines>
# On success KR_COMANDO is the wrapper; on ANY failure KR_COMANDO is empty and the reason is in OUT/kingsrow.txt:
# the campaign then runs its Kingsrow attempts with the plain worker (logged per exit); it never stops for this.
# Everything Kingsrow writes stays in $SCRATCH/kingsrow (deleted at the end of the job) and OUT (git-ignored).
KR_COMANDO=""
prepara_kingsrow() {
  local K=$SCRATCH/kingsrow
  source "$SRC/tools/ordine_mosse/wine/cluster/comune.sh" || return 1
  mkdir -p "$K" "$LAVORO/lavoro" "$BIN" "$SCRATCH/kr-cwd" || return 1
  controlla_motore || { echo "impronte del motore sbagliate"; return 1; }
  apptainer exec --contain --no-home --cleanenv --bind "$WSRC:/s:ro" --bind "$BIN:/o" "$SIF" bash /s/compila.sh /s /o \
      > "$K/compila.txt" 2>&1 || { echo "compilazione dell'ospite fallita"; return 1; }
  apptainer_base
  "${APPT[@]}" bash /kr/script/kr_prefisso.sh /kr/lavoro/modello > "$K/prefisso.txt" 2>&1 || { echo "prefisso fallito"; return 1; }
  local LANCIO=("${APPT[@]}" /kr/script/kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi)
  local CMD
  CMD=$(come_json "${LANCIO[@]}" /kr/bin/kr_ospite.exe 'Z:\kr\app') || return 1
  timeout 900 python3 -I -B "$SRC/tools/ordine_mosse/kingsrow_guida.py" --eseguo-kingsrow valida --motore ospite \
      --comando "$CMD" --app "$KR_APP" --db 'Z:\kr\db' --cartella "$K" --cwd "$SCRATCH/kr-cwd" \
      --convenzioni "$K/convenzioni.json" --max-pezzi 8 > "$K/valida.txt" 2>&1
  grep -q "VERDETTO 3 segno: PASSA" "$K/valida.txt" || { echo "valida non passata"; tail -5 "$K/valida.txt"; return 1; }
  python3 -I -c 'import json, sys; json.dump(dict(comando=sys.argv[1], app=sys.argv[2], db=sys.argv[3], cartella=sys.argv[4],
      cwd=sys.argv[5], convenzioni=sys.argv[6], max_pezzi=8), open(sys.argv[7], "w"))' \
      "$CMD" "$KR_APP" 'Z:\kr\db' "$K" "$SCRATCH/kr-cwd" "$K/convenzioni.json" "$K/config.json" || return 1
  printf '#!/bin/bash\nexec python3 -I -B %q --config %q "$@"\n' "$SRC/campagna/strumenti/kr_punteggi.py" "$K/config.json" > "$K/punteggi.sh.nuovo"
  chmod +x "$K/punteggi.sh.nuovo"
  # one known position at 1 s through the wrapper: the whole path works before the campaign counts on it
  echo "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12" > "$K/prova.txt"
  timeout 300 "$K/punteggi.sh.nuovo" "$K/prova.txt" 1 "$K/prova.tsv" 1 > "$K/prova.log" 2>&1 \
      && awk -F'\t' 'NR==2 && $3 != "-" {ok=1} END {exit !ok}' "$K/prova.tsv" || { echo "prova del punteggio fallita"; return 1; }
  mv "$K/punteggi.sh.nuovo" "$K/punteggi.sh"       # the wrapper exists only once the whole path has worked
}
if [ "${KR_SPENTO:-0}" = 1 ]; then
  echo "Kingsrow spento (KR_SPENTO=1): i tentativi Kingsrow useranno il lavoratore semplice" > "$OUT/kingsrow.txt"
else
  KR_T0=$(date +%s)
  if (set +e; prepara_kingsrow) > "$OUT/kingsrow.txt" 2>&1 && [ -x "$SCRATCH/kingsrow/punteggi.sh" ]; then
    KR_COMANDO="$SCRATCH/kingsrow/punteggi.sh"
    echo "Kingsrow pronto in $(( $(date +%s) - KR_T0 )) s: $KR_COMANDO" | tee -a "$OUT/kingsrow.txt"
  else
    KR_COMANDO=""
    echo "Kingsrow NON pronto (vedere kingsrow.txt): i tentativi Kingsrow useranno il lavoratore semplice" | tee -a "$OUT/kingsrow.txt"
  fi
fi
