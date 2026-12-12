"""Run one function of a manager test module on its own (the review's reproducers).

    python3 gestore3_riproduttore.py test_punta:perdite_trasferite

The manager under test is the one of comune.py: DAMA_RADICE selects another tree (for
example the initial manager, to show that the reproducer fails there).  Exit 0 if the
function recorded no error."""

import importlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    modulo, funzione = sys.argv[1].split(":")
    m = importlib.import_module(modulo)
    import comune
    with comune.Cartella("riproduttore") as base:
        getattr(m, funzione)(base)
    m.R.fine()
    return 1 if m.R.errori else 0


if __name__ == "__main__":
    sys.exit(main())
