#!/bin/sh
# check_corpus.sh: checks that corpus/certificati/ is exactly what ref/estrai_corpus.py extracts from section 8 of
# the Italian specification.  ref/ is frozen and reads docs/CERTIFICATI.md, which now is docs/italian/CERTIFICATI.md:
# the check runs on a temporary copy with the file at the earlier place.  Nothing is changed in the repository.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir "$T/docs" "$T/corpus"
cp -R "$ROOT/ref" "$T/ref"
cp -R "$ROOT/corpus/certificati" "$T/corpus/certificati"
cp "$ROOT/docs/REGOLE.md" "$ROOT/docs/italian/CERTIFICATI.md" "$T/docs/"
if python3 -I -B "$T/ref/estrai_corpus.py" --controlla; then echo "CORPUS CHECK: PASS"
else echo "CORPUS CHECK: FAIL"; exit 1; fi
