#!/usr/bin/env python3
"""Builds the small test package of tools/foglie_db (docs/FOGLIE_9_10.md 2.3).

Uso: python3 -I genera.py <dama_verify> <cartella>

Writes, with positions found by a seeded search over the trusted generator
(`dama_verify batch`: succ, maschere):

  tabella.txt   fake table (copertura 5) with the labels of every leaf
  p.txt         principal, text, NON_PERDE W, root r (10 pieces, White to move):
                  scelta r s ; uscita s -> Q ; foglia u (10 pieces, not reachable) ;
                  scelta t1 w ; foglia w   (t1 is also a leaf of Q: "expanded elsewhere")
  pacchetto/q.bin   binary, root s (Black to move, Black must capture):
                  tutte s ; foglia t_i for every t_i in succ(s) (9 pieces) ;
                  foglia u (duplicate of P) ; foglia c (6 pieces) ;
                  foglia B:W29,30:B25 (Black to move without moves: the rule)
  pacchetto/z.bin   binary, NOT referenced: foglia z (9 pieces) -- must not be counted
  atteso.txt    the lines of conta.txt that the tool must print
"""
import os
import random
import subprocess
import sys

V = sys.argv[1]
D = sys.argv[2]
rng = random.Random(20261122)


def batch(lines):
    out = subprocess.run([V, "batch"], input="".join(l + "\n" for l in lines), capture_output=True, text=True,
                         check=True).stdout
    blocks, cur = [], []
    for line in out.splitlines():
        if line == ".":
            blocks.append(cur)
            cur = []
        else:
            cur.append(line)
    return blocks


def masks(fen):
    b = batch(["maschere " + fen])[0]
    return int(b[0].split()[1]), int(b[1].split()[1]), int(b[2].split()[1])


def succ(fen):
    return batch(["succ " + fen])[0]


def quiet(fen):
    a, b, m = masks(fen)
    return a == 0 and b == 0 and len(succ(fen)) > 0


def random_fen(side, nw, nb):
    sq = rng.sample(range(1, 33), nw + nb)
    w = [s for s in sq[:nw]]
    b = [s for s in sq[nw:]]
    if any(s <= 4 for s in w) or any(s >= 29 for s in b):
        return None
    return "%s:W%s:B%s" % (side, ",".join(map(str, sorted(w))), ",".join(map(str, sorted(b))))


def pieces(fen):
    _, w, b = fen.split(":")
    return len([x for x in w[1:].split(",") if x]) + len([x for x in b[1:].split(",") if x])


def canon(fen):  # the generator prints canonical FENs; parse a hand FEN through it
    return fen


def find(pred, side, nw, nb, tries=200000):
    for _ in range(tries):
        f = random_fen(side, nw, nb)
        if f and pred(f):
            return f
    raise SystemExit("nessuna posizione trovata")


def root_ok(r):
    if not quiet(r):
        return False
    for s in succ(r):
        a, _, _ = masks(s)
        if a != 1:
            continue
        ts = succ(s)
        if len(ts) >= 2 and all(pieces(t) == 9 and quiet(t) for t in ts):
            # t1 must have a quiet successor w (Black to move, 9 pieces)
            for w in succ(ts[0]):
                if pieces(w) == 9 and quiet(w):
                    root_ok.found = (s, ts, w)
                    return True
    return False


r = find(root_ok, "W", 5, 5)
s, ts, w = root_ok.found
u = find(lambda f: quiet(f) and f != r, "W", 5, 5)
c = find(quiet, "B", 3, 3)
z = find(lambda f: quiet(f) and f not in ts and f != w, "W", 5, 4)
rule = "B:W29,30:B25"
assert succ(rule) == []

os.makedirs(os.path.join(D, "pacchetto"), exist_ok=True)
tab = ["TABELLA-FINTA 1", "copertura 5"]
labels = {}
for t in ts:
    labels[t] = rng.choice("VP")  # White to move: V or P = "White does not lose"
labels[u] = "P"
labels[w] = rng.choice("PS")      # Black to move: P or S
labels[c] = rng.choice("PS")
labels[z] = "V"
for f, v in sorted(labels.items()):
    tab.append("%s %s" % (f, v))
tab.append("fine")
open(os.path.join(D, "tabella.txt"), "w").write("\n".join(tab) + "\n")


def run(*a):
    return subprocess.run([V] + list(a), capture_output=True, text=True, check=True).stdout.strip()


rules = run("impronta-regole")
th = run("impronta", os.path.join(D, "tabella.txt"))
head = "CERTIFICATO 1\n%sistanza dama\ntipo NON_PERDE\nobiettivo W\nradice %s\nregole %s\ndatabase finta %s\n"


def binary(name, root, body):
    txt = os.path.join(D, name + ".txt")
    open(txt, "w").write(head % ("", root, rules, th) + body + "fine\n")
    out = os.path.join(D, "pacchetto", name + ".bin")
    run("converti", txt, out)
    os.remove(txt)
    return run("impronta", out)


hq = binary("q", s, "tutte %s\n" % s + "".join("foglia %s\n" % t for t in ts) +
            "foglia %s\nfoglia %s\nfoglia %s\n" % (u, c, rule))
binary("z", z, "foglia %s\n" % z)
open(os.path.join(D, "p.txt"), "w").write(
    head % ("nome p\n", r, rules, th) + "rif 1 sha256:%s NON_PERDE W %s\n" % (hq, s) +
    "scelta %s %s\nuscita %s 1\nfoglia %s\nscelta %s %s\nfoglia %s\nfine\n" % (r, s, s, u, ts[0], w, w))

k = len(ts)
atteso = [
    "file_nel_pacchetto 3 nella_chiusura 2 letti 2 errori 0 fuori_dalla_chiusura 1",
    "riferimenti_non_risolti 0",
    "TOTALE certificati 2 record %d uscite 1 riferimenti 1" % (4 + k + 4),
    "TOTALE record_per_genere scelta 2 tutte 1 foglia %d" % (k + 5),
    "TOTALE foglie_regola X_al_tratto 0 Y_al_tratto 1",
    "TOTALE foglie_database_record %d" % (k + 4),
    "TOTALE anomalie fuori_dominio 0 etichetta_che_non_sostiene 0 sconfitta_non_certificata 0 database_diverso 0 regole_diverse 0",
    "foglie_database pezzi 6 record 1 distinte 1",
    "foglie_database pezzi 9 record %d distinte %d" % (k + 1, k + 1),
    "foglie_database pezzi 10 record 2 distinte 1",
    "foglie_database pezzi 2-8 record 1 distinte 1",
    "pezzi 9 distinte_anche_espanse_altrove 1 distinte_anche_foglia_di_regola 0 solo_espanse 0 solo_foglia_di_regola 0",
    "pezzi 10 distinte_anche_espanse_altrove 0 distinte_anche_foglia_di_regola 0 solo_espanse 2 solo_foglia_di_regola 0",
    "molteplicita 9 record 1 posizioni %d" % (k + 1),
    "molteplicita 10 record 2 posizioni 1",
    "distinte_conflitti_di_valore 0",
]
open(os.path.join(D, "atteso.txt"), "w").write("\n".join(atteso) + "\n")
open(os.path.join(D, "radice.txt"), "w").write(r + "\n")
print("radice", r, "successori di s", k)
