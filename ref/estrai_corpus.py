#!/usr/bin/env python3
"""Extract the test corpus of docs/CERTIFICATI.md section 8 into
corpus/certificati/ (project root).

    python3 ref/estrai_corpus.py            (rewrite the corpus)
    python3 ref/estrai_corpus.py --controlla (exit 1 if the files on disk differ)

Everything that is written in section 8 as text is copied mechanically:
graphs, certificates and fake tables (code blocks), the tables of true values,
the 'atteso' line of every case and its PREMESSA lines.  What is written only
in prose (package, request when it is not the header of the certificate,
which fake table is loaded, derived files of R4-4 and R5-6) is given by hand
in CASI_SPECIALI below, each with the sentence of the specification it comes from.
Nothing is corrected: discrepancies are recorded in the manifest column
'discrepanza' and in ref/README.md.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SPEC = os.path.join(ROOT, "docs", "CERTIFICATI.md")
OUT = os.path.join(ROOT, "corpus", "certificati")

# case -> dict(main, pacchetto, richiesta, db, derived)
CASI_SPECIALI = {
    # "Pacchetto {g03x, g03y}, richiesta `NON_PERDE W a`, principale g03x"
    "G03-7": dict(main="g03x", pacchetto=["g03y"], richiesta=("NON_PERDE", "W", "a")),
    # "Pacchetto {g04x, g04y}, richiesta `PERDE W p`, principale g04x"
    "G04-6": dict(main="g04x", pacchetto=["g04y"], richiesta=("PERDE", "W", "p")),
    # "pacchetto {g07x, g07y}, richiesta `NON_PERDE W a`, principale g07x"
    "G07-1": dict(main="g07x", pacchetto=["g07y"], richiesta=("NON_PERDE", "W", "a")),
    # "pacchetto {g07x, g07y}, richiesta `NON_PERDE W c`, principale g07y"
    "G07-2": dict(main="g07y", pacchetto=["g07x"], richiesta=("NON_PERDE", "W", "c")),
    # "pacchetto {g07x}, richiesta `NON_PERDE W a`, principale g07x"
    "G07-3": dict(main="g07x", pacchetto=[], richiesta=("NON_PERDE", "W", "a")),
    # "pacchetto {g07z, g07w}, richiesta `NON_PERDE W c`, principale g07z"
    "G07-4": dict(main="g07z", pacchetto=["g07w"], richiesta=("NON_PERDE", "W", "c")),
    # "certificato g12c3, richiesta `NON_PERDE W r`"
    "G12-7": dict(main="g12c3", pacchetto=[], richiesta=("NON_PERDE", "W", "r")),
    # "certificato g12c1, richiesta `PERDE B r`"
    "G12-8": dict(main="g12c1", pacchetto=[], richiesta=("PERDE", "B", "r")),
    # "richiesta `NON_PERDE W r`"
    "G12-9": dict(richiesta=("NON_PERDE", "W", "r")),
    "G14-1": dict(pacchetto=["g14c"]),     # "pacchetto {g14t, g14c}"
    "G14-2": dict(pacchetto=["g14c"]),     # "pacchetto {g14n, g14c}"
    "G14-3": dict(pacchetto=["g14c"]),     # "pacchetto {g14m, g14c}"
    "G14-4": dict(pacchetto=["g14c"]),     # "pacchetto {g14u, g14c}"
    "G14-5": dict(pacchetto=["g14c"]),     # "pacchetto {g14v, g14c}"
    "G14-6": dict(pacchetto=["g14k"]),     # "pacchetto {g14w, g14k}"
    "G14-7": dict(pacchetto=["g14c"]),     # "pacchetto {g14z, g14c}"
    "G15-5": dict(pacchetto=["g15c1"]),    # "pacchetto {g15x, g15c1}"
    "R1-4": dict(db="T1"),                 # "con `--db finta T1`"
    "R4-1": dict(db="T1"),
    "R4-2": dict(db="T1"),
    "R4-3": dict(db="T1"),
    # "il file di R4-3 con `database finta @T2@`, eseguito con `--db finta T2`"
    "R4-4": dict(main="r4c3_t2", db="T2",
                 derived=("r4c3", "database finta @T1@", "database finta @T2@")),
    "R4-5": dict(pacchetto=["r3p"]),       # "pacchetto {r4c5, r3p}"
    "R4-6": dict(db="T1"),
    "R5-3": dict(db="T1"),
    # "il file di R5-1 con `regole` seguito da 64 zeri"
    "R5-6": dict(main="r5c1_regole0",
                 derived=("r5c1", "regole @REGOLE@", "regole " + "0" * 64)),
}

# Known discrepancies between a corpus entry and the normative definitions.
# Filled after analysis; see ref/README.md.  case -> short text.
DISCREPANZE = {}


def section8(text):
    start = text.index("## 8. Corpus di test")
    end = text.index("## 9. Decisioni")
    return text[start:end]


def parse(text):
    lines = section8(text).split("\n")
    graphs = {}       # 'g01' -> text
    certs = {}        # nome -> text
    tables = {}       # 'T1' -> text
    values = []       # (graph, node, tratto, valore, G_W, G_B)
    cases = []        # dict(id, graph, blocks, atteso, premesse, prose)
    cur_graph = None  # 'g01' or 'R1'
    cur_case = None
    last_label = None
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"#### (G\d\d|R\d) ", line)
        if m:
            cur_graph = m.group(1).lower() if m.group(1).startswith("G") else None
            cur_case = None
        m = re.match(r"\*\*((?:G\d\d|R\d)-\d+)\*\*(.*)", line)
        if m:
            prose = m.group(2)
            atteso = re.search(r"atteso `([^`]*)`", prose).group(1)
            premesse = re.findall(r"`(PREMESSA [^`]*)`", prose)
            cur_case = dict(id=m.group(1), graph=cur_graph, blocks=[], atteso=atteso,
                            premesse=premesse, prose=prose.strip())
            cases.append(cur_case)
        m = re.match(r"(T\d)( \(.*\))?:$", line)
        if m:
            last_label = m.group(1)
        if line.startswith("| ") and cur_graph and not line.startswith("| nodo") \
                and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) == 5:
                values.append((cur_graph,) + tuple(cells))
        if line == "```":
            j = i + 1
            while lines[j] != "```":
                j += 1
            block = "\n".join(lines[i + 1:j]) + "\n"
            first = lines[i + 1]
            if first == "GRAFO 1":
                graphs[cur_graph] = block
            elif first == "CERTIFICATO 1":
                nome = re.search(r"^nome (\S+)$", block, re.M).group(1)
                assert nome not in certs, nome
                certs[nome] = block
                if cur_case is not None:
                    cur_case["blocks"].append(nome)
            elif first == "TABELLA-FINTA 1":
                tables[last_label] = block
            i = j
        i += 1
    return graphs, certs, tables, values, cases


def build(text):
    """Return {relative path: content} of the whole corpus."""
    graphs, certs, tables, values, cases = parse(text)
    files = {}
    for g, t in graphs.items():
        files["grafi/%s.txt" % g] = t
    for n, t in certs.items():
        files["cert/%s.txt" % n] = t
    for n, t in tables.items():
        files["tabelle/%s.txt" % n.lower()] = t
    rows = ["grafo\tnodo\ttratto\tvalore\tG_W\tG_B"]
    for v in values:
        rows.append("\t".join(v))
    files["VALORI.tsv"] = "\n".join(rows) + "\n"

    head = ["caso", "grafo", "db", "tipo", "obiettivo", "radice", "principale",
            "pacchetto", "atteso", "codice", "certificato", "nodo", "premesse",
            "discrepanza", "testo"]
    rows = ["\t".join(head)]
    for c in cases:
        sp = CASI_SPECIALI.get(c["id"], {})
        if "derived" in sp:
            src, old, new = sp["derived"]
            body = certs[src]
            assert body.count(old) == 1
            files["cert/%s.txt" % sp["main"]] = body.replace(old, new)
        main = sp.get("main") or c["blocks"][0]
        pac = sp.get("pacchetto", [b for b in c["blocks"] if b != main])
        body = files["cert/%s.txt" % main]
        hdr = dict(re.findall(r"^(tipo|obiettivo|radice) (\S+)$", body, re.M))
        req = sp.get("richiesta", (hdr["tipo"], hdr["obiettivo"], hdr["radice"]))
        parts = c["atteso"].split()
        verdict = parts[0]
        code, cert, node = (parts[1], parts[2], parts[3]) if verdict == "NON_VALIDO" else ("-", "-", "-")
        db = sp.get("db")
        rows.append("\t".join([
            c["id"],
            "grafi/%s.txt" % c["graph"] if c["graph"] else "-",
            "finta tabelle/%s.txt" % db.lower() if db else "-",
            req[0], req[1], req[2],
            "cert/%s.txt" % main,
            ",".join("cert/%s.txt" % p for p in pac) if pac else "-",
            verdict, code, cert, node,
            ";".join(c["premesse"]) if c["premesse"] else "-",
            DISCREPANZE.get(c["id"], "-"),
            " ".join(c["prose"].replace("\t", " ").split()) or "-",
        ]))
    files["MANIFEST.tsv"] = "\n".join(rows) + "\n"
    files["LEGGIMI.txt"] = LEGGIMI
    return files


LEGGIMI = """Corpus of docs/CERTIFICATI.md section 8, extracted by ref/estrai_corpus.py.
Do not edit by hand: change the specification and run the script again.

grafi/       abstract graphs (5.2), one per G01..G15
cert/        certificates (5.3), one file per 'nome'; r4c3_t2.txt and
             r5c1_regole0.txt are the derived files of R4-4 and R5-6
tabelle/     fake tables T1, T2 (5.4)
VALORI.tsv   true values of section 8 (graph, node, side, value, G_W, G_B)
MANIFEST.tsv one line per case, tab separated:
  caso         case id of section 8
  grafo        graph file (abstract instance, --grafo) or '-' (draughts instance)
  db           'finta <table file>' to load with --db, or '-'
  tipo obiettivo radice   the request (--richiesta)
  principale   main certificate
  pacchetto    other certificates of the package, comma separated, or '-'
  atteso       VALIDO | NON_VALIDO
  codice certificato nodo   expected error ('-' when VALIDO)
  premesse     expected PREMESSA lines, ';' separated, or '-'
  discrepanza  '-' or a note: the entry disagrees with the normative
               definitions (kept as written; see ref/README.md)
  testo        the sentence of the specification (for humans)

Placeholders, to be replaced by the test harness before checking (8.1):
  @REGOLE@  SHA-256 of docs/REGOLE.md after CR LF -> LF
  @T1@ @T2@ SHA-256 of tabelle/t1.txt, tabelle/t2.txt after CR LF -> LF
The package of a case is exactly the listed files: build a fresh folder per case.
"""


def main(argv):
    with open(SPEC, "r", encoding="utf-8", newline="") as f:
        text = f.read().replace("\r\n", "\n")
    files = build(text)
    if argv == ["--controlla"]:
        bad = 0
        for rel, content in sorted(files.items()):
            path = os.path.join(OUT, rel)
            try:
                with open(path, "rb") as f:
                    disk = f.read()
            except OSError:
                disk = None
            if disk != content.encode("utf-8"):
                print("diverso: %s" % rel)
                bad += 1
        return 1 if bad else 0
    if argv:
        sys.stderr.write(__doc__)
        return 2
    for rel, content in sorted(files.items()):
        path = os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content.encode("utf-8"))
    print("%d files in %s" % (len(files), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
