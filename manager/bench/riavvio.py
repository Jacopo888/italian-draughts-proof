"""Restart cost on a large log (docs/worklog/MANAGER_FOR_THE_PILOT.md, restart).

Builds a synthetic state folder of a given size without running any worker --
an abstract upper graph (tree), J jobs with their LAVORO / ESITO / VERIFICA /
FATTO lines, one text certificate of about S bytes for every solved job, and a
solved root (a COMPOSIZIONE and its FATTO, so that `esegui` closes at once by
C13) -- then times `dama_gestore esegui` from start to exit:

  1. full replay, every certificate re-hashed (the minimal manager);
  2. the same run with --istantanea: it writes a snapshot at exit;
  3. the restart from that snapshot (no replay; M2 by file signatures);
  4. the restart from the snapshot with --controllo-completo (M2 re-hashes).

    python3 -I -B riavvio.py --verify V --solver S --tmp DIR [--lavori 200000] [--byte 5000]
                             [--politica onde|pn]

Only the manager's own work is measured (the abstract instance has no
database).  Untrusted measurement tool.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time
import zlib

QUI = os.path.dirname(os.path.abspath(__file__))
GESTORE = os.path.join(QUI, "..", "dama_gestore.py")
sys.path.insert(0, os.path.join(QUI, ".."))
from gestore import durevole  # noqa: E402
from gestore.registro import crc  # noqa: E402


class Scrittore:
    """The log of a synthetic state, written in one go (same format as registro.Registro,
    without one fsync per group: this is only a benchmark input)."""

    def __init__(self, percorso, g):
        self.f = open(percorso, "w")
        self.g = g
        self.seq = 1

    def scrivi(self, righe):
        for tipo, campi in righe:
            corpo = "%d %d %s %s" % (self.seq, self.g, tipo, " ".join(campi))
            self.f.write(corpo + " " + crc(corpo) + "\n")
            self.seq += 1

    def gruppo_onda(self, k, righe):
        self.scrivi([("ONDA", [str(k), str(len(righe))])] + list(righe))

    def gruppo_passo(self, k, c, righe):
        self.scrivi([("PASSO", [str(k), str(c), str(len(righe))])] + list(righe))

    def chiudi(self):
        self.f.close()


def grafo(n, k=7):
    """A tree with n nodes, k children per internal node, alternating sides."""
    righe = ["GRAFO 1"]
    figli = {i: [] for i in range(n)}
    for i in range(1, n):
        figli[(i - 1) // k].append(i)
    prof = {0: 0}
    for i in range(1, n):
        prof[i] = prof[(i - 1) // k] + 1
    for i in range(n):
        lato = "W" if prof[i] % 2 == 0 else "B"
        succ = " ".join("n%d" % c for c in figli[i]) or "n%d" % i   # a leaf loops on itself
        righe.append("nodo n%d %s -> %s" % (i, lato, succ))
    righe.append("fine")
    return "\n".join(righe) + "\n", figli


def certificato(nodo, byte):
    testa = "CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\nradice %s\ndatabase nessuno\n" % nodo
    corpo = "scelta %s %s\n" % (nodo, nodo)
    pad = "# " + "x" * 70 + "\n"
    n = max(0, (byte - len(testa) - len(corpo) - 5) // len(pad))
    return testa + pad * n + corpo + "fine\n"


def costruisci(a, stato):
    n_nodi = max(8, a.lavori // 2)
    testo, figli = grafo(n_nodi)
    os.makedirs(a.tmp, exist_ok=True)
    gf = os.path.join(a.tmp, "grafo_riavvio.txt")
    open(gf, "w").write(testo)
    opz = ["--politica", a.politica] + (["--finestra", "56"] if a.politica == "pn" else [])
    subprocess.run([sys.executable, "-I", "-B", GESTORE, "crea", stato, "--grafo", gf, "--radice", "n0",
                    "--obiettivo", "W", "--profondita", "0", "--verificatore", a.verify, "--risolutore", a.solver]
                   + opz, check=True, capture_output=True)
    durevole.scrivi_durevole(os.path.join(stato, "GENERAZIONE"), "1\n")
    reg = Scrittore(os.path.join(stato, "registro", "registro.1.log"), 1)
    reg.scrivi([("AVVIO", ["1", "1"])])
    interni = [i for i in range(n_nodi) if figli[i]]
    # the upper graph: every internal node expanded (NODO lines in groups)
    gruppo = [("NODO", ["n0", "-"])]
    for i in interni:
        gruppo += [("NODO", ["n%d" % c, "n%d" % i]) for c in figli[i]]
    passo = 0
    for k in range(0, len(gruppo), 5000):
        if a.politica == "pn":
            reg.gruppo_passo(passo, 0, gruppo[k:k + 5000])
            passo += 1
        else:
            reg.gruppo_onda(passo, gruppo[k:k + 5000])
            passo += 1
    foglie = [i for i in range(n_nodi) if not figli[i]]
    vsha = "0" * 64
    blocco = []
    certi = 0
    byte_cert = 0
    pacco = None
    if a.politica == "pn":
        os.makedirs(os.path.join(stato, "pacchi"), exist_ok=True)
        pacco = open(os.path.join(stato, "pacchi", "pacco.1.0.dat"), "wb")
    for j in range(a.lavori):
        nodo = "n%d" % foglie[j % len(foglie)]
        t = j // len(foglie) + 1
        b = 1000 << (t - 1)
        id_ = hashlib.sha256(("%s\nW\nindizi\n%d\n%d\n" % (nodo, b, t)).encode()).hexdigest()
        lav = ("LAVORO", [id_, nodo, "indizi", str(b), str(t), "-"] if a.politica == "pn"
               else [id_, nodo, "indizi", str(b), str(t)])
        if a.politica == "pn":
            reg.gruppo_passo(passo, j, [lav])
            passo += 1
        else:
            blocco.append(lav)
        risolto = j % 2 == 1
        if risolto:
            c = certificato(nodo, a.byte) + ("# %d\n" % j)
            sha = hashlib.sha256(c.encode()).hexdigest()
            with open(os.path.join(stato, "certificati", sha + ".txt"), "w") as f:
                f.write(c)
            certi += 1
            byte_cert += len(c)
            righe = [("ESITO", [id_, "NON_PERDE", sha, vsha]), ("VERIFICA", [sha, "VALIDO", vsha, "-"]),
                     ("FATTO", [nodo, "NON_PERDE", sha])]
        else:
            righe = [("ESITO", [id_, "IGNOTO", "-", vsha])]
        if pacco is not None:
            figli_txt = "radice %s pn 3 dn 5 espansioni %d\n" % (nodo, b) + "".join(
                "nodo %s profondita 1 classe NON_FOGLIA_altro stato APERTO certificato - pn 2 dn 3 md 1 "
                "espansioni %d visite 2 ripetizione_radice 0\n" % (nodo, b // 7) for _ in range(7))
            corpo = b"figli.txt %d\n%s" % (len(figli_txt), figli_txt.encode())
            z = zlib.compress(corpo)
            pacco.write(b"PACCO 1 %s %d %s\n" % (id_.encode(), len(z), hashlib.sha256(z).hexdigest().encode()) + z)
        if a.politica == "pn":
            reg.scrivi(righe)
        else:
            blocco.extend(righe)
            if len(blocco) > 4000:
                # ESITO and the rest outside the ONDA group (a wave holds only NODO / LAVORO)
                lavs = [r for r in blocco if r[0] == "LAVORO"]
                altri = [r for r in blocco if r[0] != "LAVORO"]
                reg.gruppo_onda(passo, lavs)
                passo += 1
                reg.scrivi(altri)
                blocco = []
    if blocco:
        reg.gruppo_onda(passo, [r for r in blocco if r[0] == "LAVORO"])
        reg.scrivi([r for r in blocco if r[0] != "LAVORO"])
    if pacco is not None:
        pacco.close()
    # the solved root: a composition (accepted as is: VERIFICA written here)
    c = certificato("n0", 200)
    sha = hashlib.sha256(c.encode()).hexdigest()
    for d in ("certificati", "composizione"):
        open(os.path.join(stato, d, sha + ".txt"), "w").write(c)
    reg.scrivi([("VERIFICA", [sha, "VALIDO", vsha, "-"]), ("COMPOSIZIONE", [sha, "n0"]),
                ("FATTO", ["n0", "NON_PERDE", sha])])
    reg.chiudi()
    righe_log = reg.seq - 1
    return {"lavori": a.lavori, "nodi": n_nodi, "righe_registro": righe_log, "certificati": certi,
            "byte_certificati": byte_cert,
            "byte_registro": sum(os.path.getsize(os.path.join(stato, "registro", f))
                                 for f in os.listdir(os.path.join(stato, "registro")))}


def esegui(stato, *opz):
    t = time.monotonic()
    tr = stato + ".traccia"
    if os.path.exists(tr):
        os.unlink(tr)
    p = subprocess.run([sys.executable, "-I", "-B", GESTORE, "esegui", stato, "--traccia", tr] + list(opz),
                       capture_output=True, text=True)
    wall = time.monotonic() - t
    fasi = {}
    for r in open(tr):
        c = r.rstrip("\n").split("\t")
        if c[1] == "fase":
            fasi[c[2]] = fasi.get(c[2], 0.0) + float(c[3])
    return {"codice": p.returncode, "s": round(wall, 2), "fasi": {k: round(v, 2) for k, v in fasi.items()},
            "errore": p.stderr.strip()[-300:] if p.returncode != 0 else ""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", required=True)
    ap.add_argument("--solver", required=True)
    ap.add_argument("--tmp", required=True)
    ap.add_argument("--lavori", type=int, default=200000)
    ap.add_argument("--byte", type=int, default=5000)
    ap.add_argument("--politica", default="onde", choices=("onde", "pn"))
    a = ap.parse_args()
    stato = os.path.join(a.tmp, "riavvio_%s_%d" % (a.politica, a.lavori))
    shutil.rmtree(stato, ignore_errors=True)
    t = time.monotonic()
    info = costruisci(a, stato)
    info["costruzione_s"] = round(time.monotonic() - t, 1)
    print("stato sintetico:", info, flush=True)
    for nome, opz in (("completo, senza istantanea", ()), ("con --istantanea (scrive alla fine)", ("--istantanea", "1000000")),
                      ("dall'istantanea", ("--istantanea", "1000000")),
                      ("dall'istantanea, --controllo-completo", ("--istantanea", "1000000", "--controllo-completo"))):
        r = esegui(stato, *opz)
        print("%-42s %s" % (nome, r), flush=True)
    shutil.rmtree(stato, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
