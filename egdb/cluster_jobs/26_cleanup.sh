set -euo pipefail
root=$(realpath "$BUILD")
test "$root" = /work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/egdb2/build
for name in resume-full-128 resume-small-32 resume-small-128; do
 for suffix in '' .manifest; do
  path="$root/$name$suffix"
  if [ -f "$path" ]; then stat -c 'remove %n %s' "$path"; rm -f -- "$path"; fi
 done
done
echo 'Only this label own obsolete derived files were removed; sources and binaries retained.'
