"""Dump the figli.txt of every decided job of a state folder (docs/BLOCCO_DEL_GESTORE.md).

    python3 -I -B blocco_figli.py STATE OUT.txt.gz

One block per job in decision order: `== <id> <node> <mode> <budget> <attempt> <outcome>`,
then the job's figli.txt (RISOLUTORE 2.6), read from the job folder or its pack.  Read only;
the output is small and lets the logical state be rebuilt offline (blocco_diagnosi.py).
"""

import gzip
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, ".."))
from gestore import pacchi  # noqa: E402
from gestore.principale import carica_stato  # noqa: E402


def main(stato, uscita):
    st, _ = carica_stato(stato)
    pac = pacchi.Pacchi(stato, -1) if os.path.isdir(os.path.join(stato, "pacchi")) else None
    n = 0
    with gzip.open(uscita, "wt") as f:
        for i in st.ordine_lavori:
            l = st.lavori[i]
            p = os.path.join(stato, "lavori", i, "figli.txt")
            raw = None
            if os.path.isfile(p):
                with open(p, "rb") as g:
                    raw = g.read()
            elif pac is not None and pac.contiene(i):
                raw = (pac.leggi(i) or {}).get("figli.txt")
            f.write("== %s %s %s %d %d %s\n" % (i, l.nodo, l.modo, l.budget, l.tentativo,
                                                st.esiti.get(i, ("-",))[0]))
            if raw:
                f.write(raw.decode("ascii", "replace"))
                n += 1
    print("figli di %d lavori su %d in %s" % (n, len(st.ordine_lavori), uscita))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
