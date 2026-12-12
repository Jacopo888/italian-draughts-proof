#!/usr/bin/env python3
"""A misbehaving worker for the manager tests: runs the real dama_solver, then
damages its output.

    DAMA_SOLVER_VERO     the real dama_solver
    DAMA_INIEZIONE       certificato_corrotto | troncato | esito_errato |
                         esito_troncato | codice3 | muori | file_parziali
    DAMA_INIEZIONE_NODO  only jobs whose root (--fen / --radice) is this node

certificato_corrotto  a record line removed, hashes in esito.txt recomputed
                      (well-formed outputs, the checker must refuse: M1)
troncato              the certificate cut in half, esito.txt unchanged
esito_errato          NON_PERDE <-> PERDE in esito.txt, hash recomputed
esito_troncato        esito.txt cut in half
codice3               exit code 3 (internal error)
muori                 SIGKILL before doing anything (crashed worker)
file_parziali         figli.txt and esito.txt removed, a .tmp file left (killed while writing)
"""

import hashlib
import os
import signal
import shutil
import subprocess
import sys


def argomento(argv, nome):
    return argv[argv.index(nome) + 1] if nome in argv else None


def riscrivi_esito(d, sostituzioni):
    p = os.path.join(d, "esito.txt")
    righe = open(p).read().splitlines()[:-1]
    righe = [sostituzioni(r) for r in righe]
    corpo = "\n".join(righe) + "\n"
    open(p, "w").write(corpo + "impronta %s\n" % hashlib.sha256(corpo.encode()).hexdigest())


def main():
    argv = sys.argv[1:]
    vero = os.environ["DAMA_SOLVER_VERO"]
    modo = os.environ.get("DAMA_INIEZIONE", "")
    nodo = os.environ.get("DAMA_INIEZIONE_NODO")
    radice = argomento(argv, "--fen") or argomento(argv, "--radice")
    if not argv or argv[0] != "risolvi" or not modo or (nodo and radice != nodo):
        os.execv(vero, [vero] + argv)
    if modo == "muori":
        os.kill(os.getpid(), signal.SIGKILL)
    rc = subprocess.run([vero] + argv).returncode
    d = argomento(argv, "--uscita")
    esito = dict(r.split(" ", 1) for r in open(os.path.join(d, "esito.txt")).read().splitlines() if " " in r)
    cert = esito.get("certificato", "").split()
    if modo == "codice3":
        sys.exit(3)
    if modo == "esito_troncato":
        p = os.path.join(d, "esito.txt")
        dati = open(p, "rb").read()
        open(p, "wb").write(dati[:len(dati) // 2])
    elif modo == "file_parziali":
        os.unlink(os.path.join(d, "esito.txt"))
        os.unlink(os.path.join(d, "figli.txt"))
        open(os.path.join(d, "esito.txt.tmp"), "w").write("ESITO-RISOLUTORE 1\nradice")
    elif cert and modo == "troncato":
        p = os.path.join(d, cert[0])
        dati = open(p, "rb").read()
        open(p, "wb").write(dati[:len(dati) // 2])
    elif cert and modo == "certificato_corrotto" and cert[0].endswith(".txt"):
        p = os.path.join(d, cert[0])
        righe = open(p).read().splitlines()
        corpo = [i for i, r in enumerate(righe) if r.split()[0] in ("scelta", "tutte", "foglia")]
        # remove the last record that is not the root (the root is always listed first)
        if len(corpo) > 1:
            del righe[corpo[-1]]
        else:
            righe[corpo[0]] = righe[corpo[0]].replace("tutte", "scelta", 1) + " " + esito["radice"]
        testo = "\n".join(righe) + "\n"
        open(p, "w").write(testo)
        nuovo = hashlib.sha256(testo.encode()).hexdigest()
        riscrivi_esito(d, lambda r: r.replace(cert[2], nuovo))
    elif cert and modo == "esito_errato":
        altro = {"NON_PERDE": "PERDE", "PERDE": "NON_PERDE"}
        riscrivi_esito(d, lambda r: "esito " + altro[r.split()[1]] if r.startswith("esito ") else r)
    elif modo == "certificato_riusato":
        src = os.environ["DAMA_INIEZIONE_CERTIFICATO"]
        dst = os.path.join(d, "certificato.txt")
        shutil.copyfile(src, dst)
        sha = hashlib.sha256(open(dst, "rb").read()).hexdigest()
        riscrivi_esito(d, lambda r: "esito NON_PERDE" if r.startswith("esito ") else
                      "certificato certificato.txt sha256 " + sha if r.startswith("certificato ") else r)
        open(os.path.join(d, "figli.txt"), "w").close()
        rc = 0
    sys.exit(rc)


if __name__ == "__main__":
    main()
