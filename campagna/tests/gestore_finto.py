#!/usr/bin/env python3
"""A fake `dama_gestore` for the stage-2 policy tests: it never closes its target.
    crea <stato> ...        writes CONFIG (the behaviour comes from DAMA_FINTO: muove | fermo)
    esegui <stato> ...      runs until SIGTERM; with `muove` the facts grow every second
    stato <stato>           the lines the driver reads (facts, decided jobs, expansions)
"""

import os
import signal
import sys
import time


def main():
    cmd, st = sys.argv[1], sys.argv[2]
    if cmd == "crea":
        os.makedirs(st, exist_ok=True)
        open(os.path.join(st, "CONFIG"), "w").write(os.environ.get("DAMA_FINTO", "fermo") + "\n")
        return 0
    modo = open(os.path.join(st, "CONFIG")).read().strip()
    cont = os.path.join(st, "contatore")
    if cmd == "stato":
        n = int(open(cont).read()) if os.path.exists(cont) else 0
        print("lavori %d" % n)
        print("fatti NON_PERDE %d PERDE 0" % n)
        print("espansioni budget_assegnato %d spese %d" % (n * 10, n * 10))
        print("in_volo 1 (decisi %d, con esito %d), sequenza fissa finestra 4" % (n + 1, n))
        print("radice_risolta no")
        return 0
    if cmd == "esegui":
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(4))
        tetto = sys.argv[sys.argv.index("--tetto") + 1] if "--tetto" in sys.argv else None
        visto = None
        while True:
            if tetto:
                # docs/CAMPAGNA.md 18.3: what a manager with --tetto would read at each admission
                try:
                    v = open(tetto).read().split("\n")[1:3]
                except OSError:
                    v = None
                if v and v != visto:
                    visto = v
                    with open(os.path.join(st, "tetti_visti"), "a") as f:
                        f.write(" ".join(x.split()[1] for x in v) + "\n")
            time.sleep(0.5)
            if modo == "muove":
                n = int(open(cont).read()) if os.path.exists(cont) else 0
                open(cont + ".tmp", "w").write("%d\n" % (n + 1))
                os.replace(cont + ".tmp", cont)
    return 2


if __name__ == "__main__":
    sys.exit(main())
