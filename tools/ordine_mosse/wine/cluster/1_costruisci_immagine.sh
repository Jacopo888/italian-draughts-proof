#!/bin/bash
# 1_costruisci_immagine.sh -- dal PC (Git Bash): costruisce kingsrow_wine.sif sul nodo di LOGIN.
# Da lanciare solo dopo il si' dell'utente sull'elenco dei download (0_misura_download.sh).
#
#   tools/ordine_mosse/wine/cluster/1_costruisci_immagine.sh
#
# Perche' sul login: e' l'unico nodo di cui si sa che raggiunge Docker Hub e archive.ubuntu.com.
# Per non caricarlo: nice 19, ionice idle, mksquashfs su 2 processori quando apptainer lo permette;
# la costruzione dura pochi minuti e scarica ~300 MB (stima, vedi il documento).
# Se i nodi di calcolo raggiungessero la rete, lo stesso comando potrebbe girare in un lavoro.
#
# Uscita: /work/<user>/dama/wine/kingsrow_wine.sif (+ pacchetti.tsv, costruzione.log, impronta).
# Criterio di uscita: immagine presente, sezione %test superata (apptainer la esegue a fine
# costruzione), versione di Wine e del compilatore stampate.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
$SSH_CLUSTER "mkdir -p $W/def && chmod 700 $W && cat > $W/def/kingsrow_wine.def" < "$QUI/../kingsrow_wine.def"
$SSH_CLUSTER "W=$W SIF=$SIF bash -s" <<'EOF'
set -euo pipefail
T=/tmp/kr_costruzione_$USER
[ "$(df -Pk /tmp | awk 'NR==2 {print $4}')" -gt 6000000 ] || T=$W/tmp_costruzione
rm -rf "$T"; mkdir -p "$T"
export APPTAINER_CACHEDIR=$W/cache APPTAINER_TMPDIR=$T
OPZ=()
apptainer build --help 2>/dev/null | grep -q -- '--mksquashfs-args' && OPZ+=(--mksquashfs-args "-processors 2")
echo "apptainer $(apptainer --version); temporanei in $T; opzioni ${OPZ[*]:-nessuna}"
T0=$(date +%s)
nice -n 19 ionice -c 3 apptainer build --fakeroot "${OPZ[@]}" "$SIF.nuovo" "$W/def/kingsrow_wine.def" 2>&1 | tee "$W/costruzione.log"
mv -f "$SIF.nuovo" "$SIF"
echo "costruzione: $(( $(date +%s) - T0 )) s"
ls -la "$SIF"
sha256sum "$SIF" | tee "$W/kingsrow_wine.sif.sha256"
apptainer exec "$SIF" cat /opt/pacchetti.tsv > "$W/pacchetti.tsv"
echo "pacchetti installati: $(wc -l < "$W/pacchetti.tsv"), $(awk -F'\t' '{s+=$3} END {printf "%.0f MB", s/1024}' "$W/pacchetti.tsv") installati"
grep -E '^(wine|wine64|libwine|gcc-mingw-w64-x86-64-win32)\b' "$W/pacchetti.tsv"
apptainer exec "$SIF" bash -c '(wine64 --version || wine --version); x86_64-w64-mingw32-gcc --version | head -1'
rm -rf "$T"
apptainer cache clean -f >/dev/null 2>&1 || true
echo "spazio usato in $W: $(du -sh "$W" | cut -f1)"
EOF
