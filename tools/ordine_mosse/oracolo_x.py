"""Build a frozen SUGGERIMENTI 1 input for the manager, or list positions to score."""

import argparse
import collections
import csv
import gzip
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "manager"))
from gestore import libro_guida
from gestore.config import Config


def nodi_e_obiettivo(percorso):
    estratto = percorso / "registro.log.gz"
    if not estratto.exists():
        from gestore.principale import carica_stato
        cfg = Config.leggi(percorso / "CONFIG")
        if cfg.istanza != "dama":
            raise ValueError(f"{percorso}: serve una corsa di dama")
        return carica_stato(percorso)[0].nodi, cfg.obiettivo
    # minipilota archives can contain CONFIG fields from experimental branches.
    with (percorso / "riassunto.json").open(encoding="utf-8") as f:
        meta = json.load(f)["meta"]
    if not libro_guida.fen_valida(meta["fen"]):
        raise ValueError(f"{percorso}: serve una corsa di dama")
    archi = []
    with gzip.open(estratto, "rt", encoding="ascii") as f:
        for riga in f:
            if riga.startswith("ISTANTANEA "):
                archi.extend(json.loads(next(f))["stato"]["nodi"])
                next(f)  # hash
                continue
            t = riga.split()
            if len(t) == 6 and t[2] == "NODO":
                archi.append((t[3], t[4]))
    return archi, meta["obiettivo"]


def posizioni(percorso):
    archi, x = nodi_e_obiettivo(percorso)
    mosse = collections.defaultdict(set)
    for figlio, padre in archi:
        if padre and padre.startswith(x + ":"):
            mosse[padre].add(figlio)
    return {c for figli in mosse.values() if len(figli) > 1 for c in figli}


def scrivi(percorso, punteggi, fonte):
    righe = ["SUGGERIMENTI 1", f"fonte {fonte}", "valore positivo_nero"]
    for fen, v in sorted(punteggi.items()):
        if not libro_guida.fen_valida(fen) or not -100000 <= v <= 100000:
            raise ValueError(f"punteggio non valido per {fen}: {v}")
        righe.append(f"pos {fen} {v}")
    percorso = Path(percorso)
    with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", newline="\n", delete=False,
                                     dir=percorso.parent) as f:
        tmp = f.name
        try:
            f.write("\n".join([*righe, "fine", ""]))
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            os.unlink(tmp)
            raise
    try:
        os.replace(tmp, percorso)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def importa_tabella(percorso, selezione):
    punteggi = {}
    with percorso.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            fen = r["mossa"]
            if selezione is not None and fen not in selezione:
                continue
            try:
                valore = int(r["k1s"])
            except ValueError:
                continue
            valore = valore if r["x"] == "B" else -valore
            if punteggi.setdefault(fen, valore) != valore:
                raise ValueError(f"punteggi in conflitto per {fen}")
    return punteggi


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("posizioni").add_argument("corse", type=Path, nargs="+")
    imp = sub.add_parser("importa-tsv")
    imp.add_argument("tabella", type=Path)
    imp.add_argument("uscita", type=Path)
    imp.add_argument("--posizioni", type=Path, help="only positions from this list")
    a = p.parse_args()
    if a.comando == "posizioni":
        for fen in sorted(set().union(*(posizioni(c) for c in a.corse))):
            print(fen)
    else:
        selezione = set(a.posizioni.read_text(encoding="ascii").split()) if a.posizioni else None
        scrivi(a.uscita, importa_tabella(a.tabella, selezione), "kingsrow_1s_37065")


if __name__ == "__main__":
    main()
