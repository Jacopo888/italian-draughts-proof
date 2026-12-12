set -euo pipefail
export HOME="$BUILD/home"
previous="$(dirname "$BUILD")/out/36527"
if [ -d "$previous" ]; then cp -a "$previous" "$OUT/previous-full"; fi
source "$SRC/solver/cluster_jobs/11_control.sh"
