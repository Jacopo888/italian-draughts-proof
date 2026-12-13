#!/bin/bash
# 0_misura_download.sh -- from the PC (Git Bash): on the LOGIN node measures how much would be downloaded for
# the image, BEFORE building it.  To be launched only after the user's yes to this first step,
# which in turn downloads:
#   - the base image docker://ubuntu:24.04 (estimate ~30 MB compressed, ~80 MB extracted);
#   - the package indexes of Ubuntu 24.04 (estimate 30-50 MB: apt-get update).
# Installs no package: `apt-get install --print-uris` lists files, URLs and exact bytes.
#
#   tools/ordine_mosse/wine/cluster/0_misura_download.sh
#
# Output on the cluster: /work/<user>/dama/wine/misura/{uris.txt,riassunto.txt}; brought back here.
# Exit criterion: riassunto.txt with the number of packages, the bytes to download and the installed
# size; no package installed, temporary folder deleted.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
PACCHETTI="wine wine64 gcc-mingw-w64-x86-64-win32"

$SSH_CLUSTER "W=$W PACCHETTI='$PACCHETTI' bash -s" <<'EOF'
set -euo pipefail
mkdir -p "$W/misura" "$W/cache"
chmod 700 "$W"
# temporaries on the local disk of the login node if there is room (fakeroot on a network file system can fail)
T=/tmp/kr_misura_$USER
[ "$(df -Pk /tmp | awk 'NR==2 {print $4}')" -gt 4000000 ] || T=$W/tmp_misura
export APPTAINER_CACHEDIR=$W/cache
# cleanup: the files created by apt as user _apt belong to a sub-uid and only fakeroot removes them;
# the base image is used (already cached after the first launch) with the folder mounted on /mnt
pulisci() {
    [ -e "$T" ] || return 0
    rm -rf "$T" 2>/dev/null && return 0
    nice -n 19 apptainer exec --fakeroot --no-home --contain --bind "$T:/mnt" docker://ubuntu:24.04         sh -c 'rm -rf /mnt/* /mnt/.[!.]* 2>/dev/null; true' 2>&1 | tail -2 || true
    rm -rf "$T"
}
pulisci; mkdir -p "$T/tmp" "$T/ctmp"; chmod 1777 "$T/ctmp"   # ctmp: the container's /tmp (apt writes there as _apt)
export APPTAINER_TMPDIR=$T/tmp
echo "temporaries in $T; cache in $APPTAINER_CACHEDIR"
nice -n 19 apptainer build --fakeroot --sandbox "$T/base" docker://ubuntu:24.04
echo "cache after the base image: $(du -sh "$APPTAINER_CACHEDIR" | cut -f1)"
nice -n 19 apptainer exec --fakeroot --writable --no-home --contain --bind "$T/ctmp:/tmp" "$T/base" bash -c "
    export DEBIAN_FRONTEND=noninteractive
    grep -rh '^URIs:\|^Suites:\|^Components:' /etc/apt/sources.list.d/
    apt-get update 2>&1 | tail -3
    apt-get install -y --no-install-recommends --print-uris $PACCHETTI" > "$W/misura/uscita.txt" 2>&1
grep "^'" "$W/misura/uscita.txt" > "$W/misura/uris.txt" || true
{
    echo "packages requested: $PACCHETTI"
    grep -E '^(URIs|Suites|Components):|^Fetched|^Scaricati' "$W/misura/uscita.txt" || true
    grep -E 'Need to get|After this operation|newly installed' "$W/misura/uscita.txt" || true
    awk '{n++; s+=$3} END {printf ".deb files to download: %d, total %.1f MB (%d bytes)\n", n, s/1e6, s}' "$W/misura/uris.txt"
    echo "hosts other than archive/security.ubuntu.com:"
    sed "s/^'\([a-z]*:\/\/[^/]*\).*/\1/" "$W/misura/uris.txt" | sort | uniq -c
    echo "the 15 largest files:"
    sort -k3,3nr "$W/misura/uris.txt" | head -15 | awk '{printf "  %8.1f MB  %s\n", $3/1e6, $2}'
} | tee "$W/misura/riassunto.txt"
pulisci
EOF
mkdir -p _cluster/wine_misura
$SSH_CLUSTER "cat $W/misura/riassunto.txt" > _cluster/wine_misura/riassunto.txt
$SSH_CLUSTER "cat $W/misura/uris.txt" > _cluster/wine_misura/uris.txt
echo "summary in _cluster/wine_misura/riassunto.txt"
