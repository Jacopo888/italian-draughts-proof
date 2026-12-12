#!/bin/sh
# make_kit.sh -- assemble a verification-kit folder from this repository, for the kit scripts.
#
#   sh tools/verification/make_kit.sh <kit folder> [<white folder> [<black folder>]]
#
# The kit scripts (check_integrity.sh, run_verifier.sh, run_second_checker.sh) expect the layout of the data
# folder (docs/verification/README.md):
#   $KIT/white/  $KIT/black/  $KIT/example/  $KIT/SHA256SUMS.database  $KIT/tools/database.manifest
# This script creates <kit folder> with symbolic links to the files of this repository (example/, the database
# list tools/audit/3/results/db_2_10.SHA256SUMS, tools/verification/*) and, if given, to your folders of
# downloaded certificates. It copies nothing and never touches the certificate or database files.
# Then: KIT=<kit folder> DB=<database folder> sh <kit folder>/tools/check_integrity.sh all, and so on.
set -eu
[ $# -ge 1 ] && [ $# -le 3 ] || { sed -n 2,13p "$0"; exit 2; }
REPO=$(cd "$(dirname "$0")/../.." && pwd -P)
KIT=$1
mkdir -p "$KIT/tools"
KIT=$(cd "$KIT" && pwd -P)
ln -sfn "$REPO/tools/verification/example" "$KIT/example"
ln -sfn "$REPO/tools/audit/3/results/db_2_10.SHA256SUMS" "$KIT/SHA256SUMS.database"
for f in build.sh check_integrity.sh run_verifier.sh run_second_checker.sh database.manifest quick_check.py; do
  ln -sfn "$REPO/tools/verification/$f" "$KIT/tools/$f"
done
if [ $# -ge 2 ]; then ln -sfn "$(cd "$2" && pwd -P)" "$KIT/white"; fi
if [ $# -ge 3 ]; then ln -sfn "$(cd "$3" && pwd -P)" "$KIT/black"; fi
echo "kit folder: $KIT"
ls -l "$KIT" "$KIT/tools"
