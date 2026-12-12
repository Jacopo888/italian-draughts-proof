"""Small PBS driver for the elastic-cap benchmark. All state is in SCRATCH."""

from __future__ import annotations

import argparse
from contextlib import suppress
from dataclasses import dataclass
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import minipilota
import lavoro_sprecato
from gestore import principale, tetto


CORE, MEMORIA = 28, 160
MINIMO = 2


@dataclass
class Corsa:
    nome: str
    cartella: Path
    proc: subprocess.Popen
    avvio: float
    concessi: tuple[int, int]
    firma: tetto.Domanda | None = None
    codice: int | None = None
    tempo: float = 0
    cpu: float = 0

    @property
    def limite(self):
        return self.cartella / "tetto.txt"

    @property
    def traccia(self):
        return self.cartella / "traccia.tsv"

    def trattenuti(self):
        p, m = self.concessi
        if self.firma is None:
            return p, m
        d = self.firma
        return max(p, d.processi, d.occupati), max(m, d.memoria_gb, math.ceil(d.riservata_gb))

    def confermato(self):
        d = self.firma
        return d is not None and (d.processi, d.memoria_gb) == self.concessi


def scrivi_tetto(percorso, p, m):
    tmp = percorso.with_suffix(".tmp")
    tmp.write_text(f"TETTO 1\nprocessi {p}\nmemoria_gb {m}\n", encoding="ascii")
    os.replace(tmp, percorso)


def ripartisci(attive, misure, avvio, avanzo="fermi"):
    """Lower grants first, then reassign only released capacity using acknowledged limits.

    avanzo: the cores no target asks for decided work stay idle ("fermi", job 37084) or go
    to the oldest target still running ("vecchio"), where run-ahead can use them."""
    domanda = {}
    for c in attive:
        d = tetto.leggi_domanda(c.limite)
        if d is not None and d.pid == c.proc.pid:
            c.firma = d
        domanda[c.nome] = min(CORE, max(MINIMO, c.firma.domanda if c.firma else c.concessi[0]))
    cpu = dict.fromkeys(domanda, MINIMO)
    for _ in range(CORE - MINIMO * len(attive)):
        candidati = [k for k in cpu if cpu[k] < domanda[k]]
        if not candidati:
            break
        cpu[min(candidati, key=cpu.get)] += 1
    if avanzo == "vecchio" and attive:
        cpu[attive[0].nome] += CORE - sum(cpu.values())
    voluti = {}
    for c in attive:
        p = cpu[c.nome]
        m = math.floor(MEMORIA * p / CORE)
        if c.firma is not None and c.firma.domanda > 0:
            m = max(m, math.ceil(c.firma.prossima_gb))
        voluti[c.nome] = p, min(m, MEMORIA)

    def assegna(c, p, m):
        if (p, m) != c.concessi:
            trattenuti = c.trattenuti()
            scrivi_tetto(c.limite, p, m)
            c.concessi = p, m
            d = c.firma
            print(f"{time.monotonic() - avvio:.3f}\t{c.nome}\t{p}\t{m}\t"
                  f"{trattenuti[0]}\t{trattenuti[1]}\t{d.occupati if d else '-'}\t"
                  f"{d.domanda if d else '-'}", file=misure, flush=True)

    for c in attive:
        if c.confermato():
            p, m = voluti[c.nome]
            assegna(c, min(p, c.concessi[0]), min(m, c.concessi[1]))
    held = [c.trattenuti() for c in attive]
    liberi = CORE - sum(p for p, _ in held)
    memoria = MEMORIA - sum(m for _, m in held)
    for c in attive:
        if not c.confermato():
            continue
        p, m = voluti[c.nome]
        tiene_p, tiene_m = c.trattenuti()
        # A reduction can be reversed within the capacity still held.
        p = max(c.concessi[0], min(p, tiene_p + max(0, liberi)))
        m = max(c.concessi[1], min(m, tiene_m + max(0, memoria)))
        assegna(c, p, m)
        liberi -= max(0, p - tiene_p)
        memoria -= max(0, m - tiene_m)


def prepara(a, cartella, bersaglio):
    nome, fen, x, iniz, b0, r, d = bersaglio
    stato = cartella / "stato"
    cartella.mkdir(parents=True)
    worker = minipilota.OPZIONI_RACCOMANDATE + " " + a.lavoratore
    cmd = [sys.executable, "-I", "-B", minipilota.GESTORE, "crea", str(stato), "--obiettivo", x, "--fen", fen,
           "--db", "kingsrow2", a.db, "--egdb-tool", a.egdb_tool, "--budget", b0, "--tentativi", r,
           "--profondita", d, "--processi", str(CORE), "--opzioni-lavoratore", worker,
           "--verificatore", a.verify, "--risolutore", a.solver, "--budget-max", str(256 * int(b0))]
    subprocess.run(cmd + shlex.split(a.crea), check=True)


def avvia(a, nome, cartella, elastico):
    comando = [sys.executable, "-I", "-B", minipilota.GESTORE, "esegui", str(cartella / "stato"),
               "--traccia", str(cartella / "traccia.tsv"), *shlex.split(a.esegui)]
    concessi = (7, 38) if elastico else (CORE, MEMORIA)
    if elastico:
        limite = cartella / "tetto.txt"
        scrivi_tetto(limite, *concessi)
        comando += ["--tetto", str(limite)]
    with (cartella / "gestore.log").open("w") as f:
        adesso = time.monotonic()
        proc = subprocess.Popen(comando, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    return Corsa(nome, cartella, proc, adesso, concessi)


def raccogli(c):
    pid, stato, ru = os.wait4(c.proc.pid, os.WNOHANG)
    if pid == 0:
        return False
    c.tempo = time.monotonic() - c.avvio
    c.proc.returncode = c.codice = os.waitstatus_to_exitcode(stato)
    c.cpu = ru.ru_utime + ru.ru_stime
    return True


def fase(a, etichetta, bersagli, elastico, avanzo="fermi"):
    scratch, out = a.tmp / etichetta, a.out / etichetta
    out.mkdir(parents=True)
    for b in bersagli:
        prepara(a, scratch / b[0], b)
    in_attesa = [b[0] for b in bersagli]
    attive, finite = [], []
    inizio = time.monotonic()
    try:
        with (out / "tetti.tsv").open("w") as misure:
            print("secondi\tbersaglio\tprocessi\tmemoria\tcore_trattenuti\tmemoria_trattenuta\toccupati\tdomanda",
                  file=misure, flush=True)
            while in_attesa or attive:
                while in_attesa and (elastico or not attive):
                    nome = in_attesa.pop(0)
                    attive.append(avvia(a, nome, scratch / nome, elastico))
                for c in attive[:]:
                    if raccogli(c):
                        finite.append(c)
                        attive.remove(c)
                        print(etichetta, c.nome, "codice", c.codice, "parete", round(c.tempo, 1),
                              "CPU", round(c.cpu, 1), flush=True)
                    elif time.monotonic() - c.avvio >= a.minuti * 60 and not (c.cartella / "timeout").exists():
                        (c.cartella / "timeout").touch()
                        # Keep wait4 as the only reaper so we retain the CPU accounting.
                        with suppress(ProcessLookupError):
                            os.kill(c.proc.pid, signal.SIGTERM)
                    elif time.monotonic() - c.avvio >= a.minuti * 60 + 120:
                        with suppress(ProcessLookupError):
                            os.killpg(c.proc.pid, signal.SIGKILL)
                if elastico and attive:
                    ripartisci(attive, misure, inizio, avanzo)
                # No artificial delay between two serial targets.
                if attive:
                    time.sleep(0.5)
        parete = time.monotonic() - inizio
    finally:
        for c in attive:
            try:
                os.killpg(c.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            c.proc.wait()

    righe = []
    for c in sorted(finite, key=lambda c: c.nome):
        stato = c.cartella / "stato"
        rap_path = stato / "rapporto.txt"
        rapporto = dict(r.split(" ", 1) for r in rap_path.read_text().splitlines() if " " in r) if rap_path.exists() else {}
        verifica = minipilota.verifica_isolata(a, str(stato), rapporto) if c.codice == 0 else None
        st, _ = principale.carica_stato(str(stato))
        decisioni = hashlib.sha256("\n".join(st.ordine_lavori).encode("ascii")).hexdigest()
        conti = lavoro_sprecato.analizza(str(stato), str(c.traccia))
        righe.append(dict(nome=c.nome, codice=c.codice, esito=rapporto.get("esito"), verifica=verifica,
                          certificato=rapporto.get("certificato"), decisioni=decisioni, lavori=len(st.lavori),
                          fisiche=conti["espansioni_fisiche"], completa=conti["contabilita_completa"],
                          categorie=conti["categorie"], secondi=round(c.tempo, 3), cpu=round(c.cpu, 3)))
        shutil.copy2(c.cartella / "gestore.log", out / (c.nome + ".log"))
        with c.traccia.open("rb") as f, gzip.open(out / (c.nome + ".traccia.gz"), "wb") as g:
            shutil.copyfileobj(f, g)
    cpu = sum(c.cpu for c in finite)
    chiuse = sum((r["verifica"] or {}).get("verdetto") == "VALIDO" for r in righe)
    risultato = dict(fase=etichetta, secondi=round(parete, 3), cpu=round(cpu, 3),
                     chiuse=chiuse, cpu_per_chiusura=round(cpu / chiuse, 3) if chiuse else None,
                     inattivi=round(1 - cpu / (parete * CORE), 4), corse=righe)
    (out / "risultato.json").write_text(json.dumps(risultato, indent=2) + "\n")
    print(etichetta, "chiuse", chiuse, "parete", round(parete, 1), "CPU", round(cpu, 1),
          "inattivi", risultato["inattivi"], flush=True)
    shutil.rmtree(scratch)
    return risultato


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for nome in ("lista", "tmp", "out"):
        p.add_argument("--" + nome, type=Path, required=True)
    for nome in ("db", "solver", "verify", "egdb-tool", "crea", "esegui", "lavoratore"):
        p.add_argument("--" + nome, required=True)
    p.add_argument("--minuti", type=int, default=12)
    p.add_argument("--fasi", default="B1,E1,E2,B2",
                   help="phases in order: B serial with 28 workers; E or F shared, the cores beyond the "
                        "decided demand idle (37081, 37084); V shared, those cores to the oldest target")
    a = p.parse_args()
    fasi = a.fasi.split(",")
    if len(set(fasi)) != len(fasi) or not all(f[:1] in "BEFV" and f[1:].isdigit() for f in fasi):
        p.error("--fasi: nomi distinti come B1,F1,V1")
    bersagli = [r.split()[:7] for r in a.lista.read_text().splitlines() if r.strip() and not r.startswith("#")]
    if len(bersagli) not in (2, 3):
        p.error("servono due o tre bersagli")
    risultati = {}
    for fase_id in fasi:
        risultati[fase_id] = fase(a, fase_id, bersagli, fase_id[0] != "B",
                                  "vecchio" if fase_id[0] == "V" else "fermi")
        (a.out / "tabella.json").write_text(json.dumps(risultati, indent=2) + "\n")
    corse = [{r["nome"]: (r["esito"], r["certificato"], r["decisioni"]) for r in s["corse"]}
             for s in risultati.values()]
    if any(s["chiuse"] != len(bersagli) for s in risultati.values()) or any(r != corse[0] for r in corse[1:]):
        raise SystemExit("Chiusure mancanti o sequenze diverse. Vedere tabella.json.")


if __name__ == "__main__":
    main()
