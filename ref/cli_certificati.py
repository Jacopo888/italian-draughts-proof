"""Subcommands of dama_ref.py for certificates (docs/CERTIFICATI.md 6.6, 7.3).

  oracolo <grafo> [--certificato <NON_PERDE|PERDE> <W|B> <radice>]
  cert --richiesta <NON_PERDE|PERDE> <W|B> <radice> [--grafo <file>]
       [--db finta <file>] [--pacchetto <cartella o file>]... <certificato>
  corpus [<cartella del corpus>]
  genera <cartella> [--seme <n>] [--grafi <n>]

cert: the output convention of 7.3 (first line VALIDO or
'NON_VALIDO <codice> <certificato> <nodo> [dettaglio]', then PREMESSA lines);
exit 0 valid, 1 not valid, 2 usage / unreadable file / E_GRAFO_MALFORMATO.
--memoria and --fusione are accepted and ignored (they only concern the
binary format); --registro and --aperti are not implemented (exit 2).
The placeholders @REGOLE@, @T1@, @T2@ are NOT replaced: the checker does
not accept them (8.1).  `corpus` replaces them in memory.
"""

import os
import random
import sys

import oracolo
from certificati import (IstanzaAstratta, IstanzaDama, TabellaFinta, UsoErrato, impronta_regole,
                         verifica)
from grafo import GrafoMalformato, leggi_grafo

USO = __doc__


def _leggi(path):
    with open(path, "rb") as f:
        return f.read()


def cmd_cert(args, out, err):
    richiesta = grafo = db = None
    pacchetto = []
    cert = None
    i = 0
    try:
        while i < len(args):
            a = args[i]
            if a == "--richiesta":
                richiesta = tuple(args[i + 1:i + 4])
                if len(richiesta) != 3:
                    raise IndexError
                i += 4
            elif a == "--grafo":
                grafo = args[i + 1]
                i += 2
            elif a == "--db":
                db = (args[i + 1], args[i + 2])
                i += 3
            elif a == "--pacchetto":
                pacchetto.append(args[i + 1])
                i += 2
            elif a == "--memoria":
                i += 2
            elif a == "--fusione":
                i += 1
            elif a in ("--registro", "--aperti"):
                err.write("errore: %s non implementato nel controllore di riferimento\n" % a)
                return 2
            elif a.startswith("--") or cert is not None:
                raise IndexError
            else:
                cert = a
                i += 1
    except IndexError:
        err.write(USO)
        return 2
    if richiesta is None or cert is None or richiesta[0] not in ("NON_PERDE", "PERDE") \
            or richiesta[1] not in ("W", "B"):
        err.write(USO)
        return 2
    try:
        main = _leggi(cert)
        files = []
        for p in pacchetto:
            if os.path.isdir(p):
                for name in sorted(os.listdir(p)):
                    full = os.path.join(p, name)
                    if os.path.isfile(full):
                        files.append(_leggi(full))
            else:
                files.append(_leggi(p))
        if grafo is not None:
            if db is not None:
                err.write("errore: --db non si usa con --grafo\n")
                return 2
            try:
                istanza = IstanzaAstratta(leggi_grafo(_leggi(grafo)))
            except GrafoMalformato as e:
                out.write("NON_VALIDO E_GRAFO_MALFORMATO - - %s\n" % e)
                return 2
            if richiesta[2] not in istanza.g.tratto:
                err.write("errore: la radice richiesta non e' un nodo del grafo\n")
                return 2
        else:
            tab = None
            if db is not None:
                if db[0] != "finta":
                    err.write("errore: solo --db finta e' supportato\n")
                    return 2
                try:
                    tab = TabellaFinta(_leggi(db[1]))
                except ValueError as e:
                    err.write("errore: %s\n" % e)
                    return 2
            istanza = IstanzaDama(impronta_regole(), tab)
            from fen import FenError, parse_fen, to_fen
            try:
                richiesta = (richiesta[0], richiesta[1], to_fen(parse_fen(richiesta[2])))
            except FenError:
                err.write("errore: radice richiesta non valida\n")
                return 2
    except OSError as e:
        err.write("errore: %s\n" % e)
        return 2
    try:
        esito = verifica(istanza, richiesta, main, files)
    except UsoErrato as e:
        err.write("errore: %s\n" % e)
        return 2
    for line in esito.righe():
        out.write(line + "\n")
    return 0 if esito.valido else 1


def cmd_corpus(args, out, err):
    import corpus
    base = args[0] if args else corpus.CORPUS
    sub = corpus.sostituzioni(base)
    bad = known = 0
    for row in corpus.manifesto(base):
        e = corpus.esegui(row, base, sub)
        got = (e.riga(), e.premesse)
        exp = corpus.atteso(row, sub)
        if got == exp:
            status = "OK"
        elif row.get("discrepanza", "-") != "-":
            status = "DISCREPANZA_NOTA"
            known += 1
        else:
            status = "DIVERSO"
            bad += 1
        out.write("%s %s %s\n" % (row["caso"], status, e.riga()))
    out.write("totale diversi %d, discrepanze note %d\n" % (bad, known))
    return 1 if bad else 0


def cmd_genera(args, out, err):
    import generatore as gen
    if not args:
        err.write(USO)
        return 2
    folder, seed, n = args[0], 1, 20
    rest = args[1:]
    try:
        while rest:
            if rest[0] == "--seme":
                seed = int(rest[1])
            elif rest[0] == "--grafi":
                n = int(rest[1])
            else:
                raise ValueError
            rest = rest[2:]
    except (ValueError, IndexError):
        err.write(USO)
        return 2
    rng = random.Random(seed)
    for sub in ("grafi", "cert"):
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
    head = ["caso", "grafo", "db", "tipo", "obiettivo", "radice", "principale",
            "pacchetto", "atteso", "codice", "certificato", "nodo", "premesse",
            "discrepanza", "testo"]
    rows = ["\t".join(head)]
    graphs = {}

    def graph_file(g):
        t = g.testo()
        if t not in graphs:
            graphs[t] = "grafi/g%04d.txt" % len(graphs)
            with open(os.path.join(folder, graphs[t]), "w", newline="\n") as f:
                f.write(t)
        return graphs[t]

    ncase = 0
    for gi in range(n):
        g = gen.grafo_casuale(rng)
        for tipo in ("NON_PERDE", "PERDE"):
            for x in "WB":
                q = rng.choice(g.ordine)
                c = gen.genera(g, tipo, x, q, rng, modo="caso", nome="c")
                if c is None:
                    continue
                cases = [gen.Caso("corretto", g, c, [], (tipo, x, q), "VALIDO")]
                cases += gen.mutazioni(g, c, rng)
                for k in cases:
                    ncase += 1
                    tag = "k%05d" % ncase
                    names = {}
                    for cert in [k.principale] + k.pacchetto:
                        names[cert.nome] = "cert/%s_%s.txt" % (tag, cert.nome)
                        with open(os.path.join(folder, names[cert.nome]), "w",
                                  newline="\n") as f:
                            f.write(cert.testo())
                    if k.atteso == "VALIDO":
                        verdict, code, cn, node = "VALIDO", "-", "-", "-"
                    else:
                        verdict, code, cn, node = k.atteso.split()
                    prem = ";".join(gen.premesse_attese(k)) if k.atteso == "VALIDO" else ""
                    prem = prem or "-"
                    rows.append("\t".join([
                        tag, graph_file(k.grafo), "-", k.richiesta[0], k.richiesta[1],
                        k.richiesta[2], names[k.principale.nome],
                        ",".join(names[p.nome] for p in k.pacchetto) or "-",
                        verdict, code, cn, node, prem, "-", k.nome]))
    with open(os.path.join(folder, "MANIFEST.tsv"), "w", newline="\n") as f:
        f.write("\n".join(rows) + "\n")
    out.write("%d casi, %d grafi in %s\n" % (ncase, len(graphs), folder))
    return 0


def main(cmd, args, out=None, err=None):
    out = out or sys.stdout
    err = err or sys.stderr
    if cmd == "oracolo":
        return oracolo.main(args)
    if cmd == "cert":
        return cmd_cert(args, out, err)
    if cmd == "corpus":
        return cmd_corpus(args, out, err)
    if cmd == "genera":
        return cmd_genera(args, out, err)
    err.write(USO)
    return 2
