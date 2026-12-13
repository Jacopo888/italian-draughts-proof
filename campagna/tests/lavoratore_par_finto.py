#!/usr/bin/env python3
"""A fake `dama_solver_par risolvi` for the parallel-stage tests (docs/CAMPAIGN.md 21): same command
line and same output files.  Behaviour per exit and attempt from the JSON file named by $DAMA_PAR_FINTO
({"<exit>": ["chiude" | "ignoto" | "archivio" | "perde" | "corrotto" | "tempo", ...]}, default "chiude"):

- chiude: the REAL serial worker ($DAMA_PAR_VERO) solves into a temporary folder; the files are then
  moved into --uscita, esito.txt last (as the real worker: esito.txt is written last);
- corrotto: the same, then one `scelta` line of the text certificate is broken (the checker must refuse);
- ignoto / archivio / perde / tempo: esito IGNOTO budget_espansioni / IGNOTO archivio_pieno /
  PERDE_INDIZIO / IGNOTO after sleeping --max-secondi.
- lento: sleeps $DAMA_PAR_LENTO seconds (default 3), then as chiude.
A key "*" gives the behaviour of every exit not named.  With $DAMA_PAR_PADRE set, every log line also
names the parent process (`p<pid>`: guide or helper, docs/CAMPAIGN.md 26).
Every job writes u/parallel.tsv (a few hundred lines, as the real worker's samples) before esito.txt.
After esito.txt the process lingers $DAMA_PAR_CODA seconds (the guide must not wait for the exit).
Every start, esito and exit goes to $DAMA_PAR_FINTO.log with a timestamp.
With $DAMA_GARA_TRACCIA set, one comment line is written to that file (the real worker's root trace).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time


def campioni(d):
    with open(os.path.join(d, "parallel.tsv"), "w") as f:
        f.write("team_ns\t1000\n")
        for i in range(500):
            f.write("sample\t0\tB:W1:B2\t%d\t%d\n" % (i * 1000, i))


def scrivi_esito(d, radice, obiettivo, esito, motivo=None):
    campioni(d)
    corpo = "ESITO-RISOLUTORE 1\nradice %s\nobiettivo %s\nmodo indizi\nesito %s\n" % (radice, obiettivo, esito)
    if motivo:
        corpo += "motivo %s\n" % motivo
    open(os.path.join(d, "statistiche.txt"), "w").write("espansioni 0\n")
    tmp = os.path.join(d, "esito.txt.tmp")
    open(tmp, "w").write(corpo + "impronta " + hashlib.sha256(corpo.encode()).hexdigest() + "\n")
    os.replace(tmp, os.path.join(d, "esito.txt"))


def main():
    argv = sys.argv[1:]
    val = lambda k: argv[argv.index(k) + 1] if k in argv else None
    radice = val("--radice") or val("--fen")
    obiettivo, uscita = val("--obiettivo"), val("--uscita")
    ctl = os.environ.get("DAMA_PAR_FINTO", "")
    log = open(ctl + ".log", "a") if ctl else None
    padre = (" p%d" % os.getppid()) if os.environ.get("DAMA_PAR_PADRE") else ""
    note = lambda ev: log and (log.write("%s %s%s %.3f\n" % (radice, ev, padre, time.time())), log.flush())
    note("avvio %s %s" % (val("--threads"), val("--max-secondi")))
    if ctl:
        # docs/CAMPAIGN.md 31: the environment the guide gave this worker (lever, Kingsrow split) and the list it named
        amb = {k: v for k, v in os.environ.items() if k.startswith("DAMA_GARA_") or k in ("DAMA_SATURA_RIMPIAZZO", "DAMA_TT_BUCKET_GATE")}
        el = amb.get("DAMA_GARA_ELENCO")
        lista = [r.strip() for r in open(el) if r.strip() and not r.startswith("#")] if el else None
        with open(ctl + ".amb", "a") as f:
            f.write(json.dumps(dict(radice=radice, threads=val("--threads"), env=amb, lista=lista)) + "\n")
    piano = json.load(open(ctl)) if ctl and os.path.exists(ctl) else {}
    conto = ctl + ".conto"
    n = json.load(open(conto)) if ctl and os.path.exists(conto) else {}
    k = n.get(radice, 0)
    n[radice] = k + 1
    if ctl:
        json.dump(n, open(conto, "w"))
    seq = piano.get(radice, piano.get("*", []))
    modo = seq[k] if k < len(seq) else (seq[-1] if seq else "chiude")
    os.makedirs(uscita, exist_ok=True)
    if os.environ.get("DAMA_GARA_TRACCIA"):
        # docs/CAMPAIGN.md 42: the root trace's file, where the real worker would write it
        with open(os.environ["DAMA_GARA_TRACCIA"], "w") as f:
            f.write("# trace of the fake worker, step %s\n" % os.environ.get("DAMA_GARA_PASSO"))
    if modo == "lento":
        time.sleep(float(os.environ.get("DAMA_PAR_LENTO", "3")))
        modo = "chiude"
    if modo in ("chiude", "corrotto"):
        tmp = tempfile.mkdtemp(prefix="parfinto_", dir=os.path.dirname(uscita))
        vero = [os.environ["DAMA_PAR_VERO"]]
        salta = {"--threads": 1, "--indice-db": 1, "--max-secondi-totali": 1}
        i = 0
        while i < len(argv):
            if argv[i] in salta:
                i += 2
                continue
            vero.append(os.path.join(tmp, "u") if argv[i - 1] == "--uscita" else argv[i])
            i += 1
        subprocess.run(vero, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        src = os.path.join(tmp, "u")
        if modo == "corrotto":
            for f in os.listdir(src):
                p = os.path.join(src, f)
                if f.endswith(".txt") and f not in ("esito.txt", "statistiche.txt", "configurazione.txt"):
                    righe = open(p).read().split("\n")
                    for j, r in enumerate(righe):
                        t = r.split()
                        if len(t) == 3 and t[0] == "scelta":
                            righe[j] = "scelta %s %s" % (t[1], t[1])      # an illegal move
                            break
                    open(p, "w").write("\n".join(righe))
        for f in sorted(os.listdir(src)):
            if f != "esito.txt":
                shutil.move(os.path.join(src, f), os.path.join(uscita, f))
        campioni(uscita)
        shutil.move(os.path.join(src, "esito.txt"), os.path.join(uscita, "esito.txt"))
        shutil.rmtree(tmp, ignore_errors=True)
    elif modo == "tempo":
        time.sleep(float(val("--max-secondi") or 1))
        scrivi_esito(uscita, radice, obiettivo, "IGNOTO", "tempo")
    else:
        scrivi_esito(uscita, radice, obiettivo, *{"ignoto": ("IGNOTO", "budget_espansioni"),
                                                  "archivio": ("IGNOTO", "archivio_pieno"),
                                                  "perde": ("PERDE_INDIZIO", None)}[modo])
    note("esito")
    time.sleep(float(os.environ.get("DAMA_PAR_CODA", "0")))
    note("uscita")
    return 0 if modo in ("chiude", "corrotto") else 4


if __name__ == "__main__":
    sys.exit(main())
