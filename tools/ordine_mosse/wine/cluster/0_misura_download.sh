#!/bin/bash
# 0_misura_download.sh -- dal PC (Git Bash): sul nodo di LOGIN misura quanto si scaricherebbe per
# l'immagine, PRIMA di costruirla.  Da lanciare solo dopo il si' dell'utente a questo primo passo,
# che a sua volta scarica:
#   - l'immagine base docker://ubuntu:24.04 (stima ~30 MB compressi, ~80 MB estratti);
#   - gli indici dei pacchetti di Ubuntu 24.04 (stima 30-50 MB: apt-get update).
# Non installa nessun pacchetto: `apt-get install --print-uris` elenca file, URL e byte esatti.
#
#   tools/ordine_mosse/wine/cluster/0_misura_download.sh
#
# Uscita sul cluster: /work/<user>/dama/wine/misura/{uris.txt,riassunto.txt}; riportata qui.
# Criterio di uscita: riassunto.txt con il numero dei pacchetti, i byte da scaricare e lo spazio
# installato; nessun pacchetto installato, cartella temporanea cancellata.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
PACCHETTI="wine wine64 gcc-mingw-w64-x86-64-win32"

$SSH_CLUSTER "W=$W PACCHETTI='$PACCHETTI' bash -s" <<'EOF'
set -euo pipefail
mkdir -p "$W/misura" "$W/cache"
chmod 700 "$W"
# temporanei sul disco locale del login se c'e' posto (fakeroot su file system di rete puo' fallire)
T=/tmp/kr_misura_$USER
[ "$(df -Pk /tmp | awk 'NR==2 {print $4}')" -gt 4000000 ] || T=$W/tmp_misura
export APPTAINER_CACHEDIR=$W/cache
# pulizia: i file creati da apt come utente _apt appartengono a un sotto-uid e li toglie solo fakeroot;
# si usa l'immagine base (gia' in cache dopo il primo lancio) con la cartella montata in /mnt
pulisci() {
    [ -e "$T" ] || return 0
    rm -rf "$T" 2>/dev/null && return 0
    nice -n 19 apptainer exec --fakeroot --no-home --contain --bind "$T:/mnt" docker://ubuntu:24.04         sh -c 'rm -rf /mnt/* /mnt/.[!.]* 2>/dev/null; true' 2>&1 | tail -2 || true
    rm -rf "$T"
}
pulisci; mkdir -p "$T/tmp" "$T/ctmp"; chmod 1777 "$T/ctmp"   # ctmp: il /tmp del contenitore (apt vi scrive come _apt)
export APPTAINER_TMPDIR=$T/tmp
echo "temporanei in $T; cache in $APPTAINER_CACHEDIR"
nice -n 19 apptainer build --fakeroot --sandbox "$T/base" docker://ubuntu:24.04
echo "cache dopo l'immagine base: $(du -sh "$APPTAINER_CACHEDIR" | cut -f1)"
nice -n 19 apptainer exec --fakeroot --writable --no-home --contain --bind "$T/ctmp:/tmp" "$T/base" bash -c "
    export DEBIAN_FRONTEND=noninteractive
    grep -rh '^URIs:\|^Suites:\|^Components:' /etc/apt/sources.list.d/
    apt-get update 2>&1 | tail -3
    apt-get install -y --no-install-recommends --print-uris $PACCHETTI" > "$W/misura/uscita.txt" 2>&1
grep "^'" "$W/misura/uscita.txt" > "$W/misura/uris.txt" || true
{
    echo "pacchetti richiesti: $PACCHETTI"
    grep -E '^(URIs|Suites|Components):|^Fetched|^Scaricati' "$W/misura/uscita.txt" || true
    grep -E 'Need to get|After this operation|newly installed' "$W/misura/uscita.txt" || true
    awk '{n++; s+=$3} END {printf "file .deb da scaricare: %d, totale %.1f MB (%d byte)\n", n, s/1e6, s}' "$W/misura/uris.txt"
    echo "host diversi da archive/security.ubuntu.com:"
    sed "s/^'\([a-z]*:\/\/[^/]*\).*/\1/" "$W/misura/uris.txt" | sort | uniq -c
    echo "i 15 file piu' grandi:"
    sort -k3,3nr "$W/misura/uris.txt" | head -15 | awk '{printf "  %8.1f MB  %s\n", $3/1e6, $2}'
} | tee "$W/misura/riassunto.txt"
pulisci
EOF
mkdir -p _cluster/wine_misura
$SSH_CLUSTER "cat $W/misura/riassunto.txt" > _cluster/wine_misura/riassunto.txt
$SSH_CLUSTER "cat $W/misura/uris.txt" > _cluster/wine_misura/uris.txt
echo "riassunto in _cluster/wine_misura/riassunto.txt"
