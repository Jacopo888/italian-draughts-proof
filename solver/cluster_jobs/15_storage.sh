set -euo pipefail
export HOME="$BUILD/home"
echo 'Filesystem containing this worktree build'
df -h "$BUILD"
df -i "$BUILD"
ulimit -f
base=$(realpath "$BUILD/home/dama-build/solver/test_tmp")
build_root=$(realpath "$BUILD")
[ "$base" = "$build_root/home/dama-build/solver/test_tmp" ] || exit 2
du -sh "$base"
find "$base" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' > "$OUT/old_test_dirs.txt"
find "$base" -type f -printf . | wc -c
# The previous PBS jobs have ended. These are their disposable test directories,
# all strictly below this label's verified test_tmp, never another build/home.
find "$base" -mindepth 1 -maxdepth 1 -type d -exec rm -rf -- {} +
df -h "$BUILD"
df -i "$BUILD"
python3 - "$BUILD" <<'PY'
import os, sys
p = os.path.join(sys.argv[1], 'storage-probe.tmp')
try:
    with open(p, 'wb') as f:
        f.write(b'0' * 1048576)
        f.flush()
        os.fsync(f.fileno())
    print('1 MiB write/fsync: OK')
finally:
    if os.path.exists(p): os.unlink(p)
PY
