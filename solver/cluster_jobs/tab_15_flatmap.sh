# Small negative/positive reproducer, sourced before a manager measurement.
mkdir -p "$SCRATCH/flatmap-prima"
python3 - "$SCRATCH/flatmap-prima/flatmap.hpp" <<'PY'
import pathlib, sys
p = pathlib.Path('solver/src/flatmap.hpp').read_text()
fixed = '''        // The next power-of-two capacity can exceed 4*n/3 by almost 2x.
        if (n > SIZE_MAX / sizeof(value_type) / 4) throw std::bad_alloc();
        while (n > cap_ - cap_ / 4) grow();'''
assert p.count(fixed) == 1
# The exact reserve body in HEAD before this revision.
pathlib.Path(sys.argv[1]).write_text(p.replace(fixed, '        while (n * 4 > cap_ * 3) grow();'))
PY
g++ -std=c++20 -O2 -Wall -Wextra -I"$SCRATCH/flatmap-prima" -Isolver/src solver/tests/tab_flatmap.cpp -o "$SCRATCH/flatmap-prima/prova"
if "$SCRATCH/flatmap-prima/prova"; then echo "FlatMap: controllo negativo non fallisce"; exit 1; fi
g++ -std=c++20 -O2 -Wall -Wextra -Isolver/src solver/tests/tab_flatmap.cpp -o "$SCRATCH/flatmap-dopo"
"$SCRATCH/flatmap-dopo"
echo "FlatMap reserve: prima fallisce, dopo passa"
