#!/usr/bin/env python3
"""Check kr_ospite.exe against the FAKE DLLs of this folder, wherever it runs (Windows natively, or
under Wine in the container on the cluster).  The real engine is never involved.

    python3 -I -B verifica_ospite.py --lancio '<JSON list before the exe>' \\
        --exe-prova <kr_ospite_prova.exe> --exe-vero <kr_ospite.exe> --app-finta 'Z:\\...\\app'

--exe-prova is compiled with -DKR_ATTESO_KR/-DKR_ATTESO_EGDB = the hashes of the fake DLLs;
--exe-vero is the production build (real hashes): it must refuse the fake DLLs.  Prints one line
per check and "VERIFICA OSPITE: PASSA" or "NON PASSA"; exit code 0 or 1.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
import kingsrow_ospite as O  # noqa: E402


def controlli(avvia, exe_prova, exe_vero, app):
    """[(name, passed, detail)]; avvia(exe, app) -> an unstarted MotoreOspite."""
    out = []

    def prova(nome, f):
        try:
            ok, det = f()
        except Exception as e:      # any failure is a failed check, reported
            ok, det = False, "%s: %s" % (e.__class__.__name__, e)
        out.append((nome, bool(ok), det))

    m = avvia(exe_prova, app)

    def pronto():
        d = m.avvia()
        return d["cwd"].lower().endswith("engines"), d
    prova("pronto, cartella di lavoro = engines", pronto)
    prova("enginecommand", lambda: (m.comando("get gametype") == (1, "22"), None))
    prova("stringhe con virgolette, a capo, byte alti",
          lambda: (m.comando("strano") == (1, 'a"b\\c\nd\te\xe8f'), None))
    prova("comando troncato a 255 byte", lambda: (m.comando("eco " + "x" * 300) == (255, "x" * 251), None))

    def mossa():
        b = [[0] * 8 for _ in range(8)]
        b[0][1], b[2][3], b[7][7] = 6, 5, 10
        ret, s, dopo, mv = m.mossa(b, 2, 1.25, 0)
        atteso = "value=%d, maxtime=1.250, color=2, info=0, moreinfo=0, playnow=0, egdb=42" % (6 * 2 + 5 * 20 + 10 * 64)
        return (ret == 3 and s == atteso and dopo[7][7] == 11 and mv["from"] == [1, 2] and mv["to"] == [3, 4]
                and mv["delpiece"][11] == 9), s
    prova("getmove: parametri, damiera, CBmove, import di egdb64.dll", mossa)

    def malformata():
        m._invia("GETMOVE 1 2")
        return m._leggi()["ok"] is False and m.ping()["pong"], None
    prova("richiesta malformata: riga di errore, l'ospite resta", malformata)

    def eccezione():
        try:
            m.comando("crash")
        except O.OspiteMorto as e:
            return (e.dettaglio or {}).get("codice") == "0xc0000005" and e.codice == 3, (e.motivo, e.codice)
        return False, "nessuna eccezione"
    prova("eccezione nella DLL: riga fatale, codice 3", eccezione)

    def fine_ingresso():
        q = avvia(exe_prova, app)
        q.avvia()
        q.p.stdin.close()
        codice = q.p.wait(timeout=120)
        q._chiudi_tubi()
        return codice == 0, codice
    prova("fine dell'ingresso: uscita pulita", fine_ingresso)

    def impronte():
        q = avvia(exe_vero, app)
        try:
            q.avvia()
        except O.OspiteMorto as e:
            return "impronta diversa" in e.motivo and e.codice == 2, e.motivo[:120]
        q.chiudi()
        return False, "l'eseguibile vero ha accettato le DLL finte"
    prova("eseguibile vero: rifiuta DLL con impronte diverse", impronte)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lancio", default="[]", help="JSON list of arguments before the exe (e.g. apptainer ... kr_avvia.sh ...)")
    ap.add_argument("--exe-prova", required=True)
    ap.add_argument("--exe-vero", required=True)
    ap.add_argument("--app-finta", required=True)
    a = ap.parse_args()
    lancio = json.loads(a.lancio)
    err = open(os.devnull, "w") if os.environ.get("KR_SILENZIO") else None
    r = controlli(lambda exe, app: O.MotoreOspite(lancio + [exe, app], stderr=err), a.exe_prova, a.exe_vero, a.app_finta)
    for nome, ok, det in r:
        print("%-55s %s  %s" % (nome, "ok" if ok else "NON PASSA", "" if det is None else det))
    passa = all(ok for _, ok, _ in r)
    print("VERIFICA OSPITE: %s" % ("PASSA" if passa else "NON PASSA"))
    return 0 if passa else 1


if __name__ == "__main__":
    sys.exit(main())
