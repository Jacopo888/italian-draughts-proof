#!/bin/bash
# 1_costruisci_immagine.sh -- from the PC (Git Bash): builds kingsrow_wine.sif on the LOGIN node.
# To be launched only after the user's yes to the list of downloads (0_misura_download.sh).
#
#   tools/ordine_mosse/wine/cluster/1_costruisci_immagine.sh
#
# Why on the login node: it is the only node known to reach Docker Hub and archive.ubuntu.com.
# Not to load it: nice 19, ionice idle, mksquashfs on 2 processors when apptainer allows it;
# the build takes a few minutes and downloads ~300 MB (estimate, see the document).
# If the compute nodes could reach the network, the same command could run in a job.
#
# Output: /work/<user>/dama/wine/kingsrow_wine.sif (+ pacchetti.tsv, costruzione.log, digest).
# Exit criterion: image present, %test section passed (apptainer runs it at the end of the
# build), versions of Wine and of the compiler printed.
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
echo "apptainer $(apptainer --version); temporaries in $T; options ${OPZ[*]:-none}"
T0=$(date +%s)
nice -n 19 ionice -c 3 apptainer build --fakeroot "${OPZ[@]}" "$SIF.nuovo" "$W/def/kingsrow_wine.def" 2>&1 | tee "$W/costruzione.log"
mv -f "$SIF.nuovo" "$SIF"
echo "build: $(( $(date +%s) - T0 )) s"
ls -la "$SIF"
sha256sum "$SIF" | tee "$W/kingsrow_wine.sif.sha256"
apptainer exec "$SIF" cat /opt/pacchetti.tsv > "$W/pacchetti.tsv"
echo "packages installed: $(wc -l < "$W/pacchetti.tsv"), $(awk -F'\t' '{s+=$3} END {printf "%.0f MB", s/1024}' "$W/pacchetti.tsv") installed"
grep -E '^(wine|wine64|libwine|gcc-mingw-w64-x86-64-win32)\b' "$W/pacchetti.tsv"
apptainer exec "$SIF" bash -c '(wine64 --version || wine --version); x86_64-w64-mingw32-gcc --version | head -1'
rm -rf "$T"
apptainer cache clean -f >/dev/null 2>&1 || true
echo "space used in $W: $(du -sh "$W" | cut -f1)"
EOF
