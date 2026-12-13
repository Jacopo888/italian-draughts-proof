#!/usr/bin/env python3
"""Audit 2: differential fuzzer of `dama_verify cert` on random abstract graphs.

Random small game graphs (cycles, self-loops, nodes without moves) with
database lines; random packages of 1-4 text certificates (NON_PERDE / PERDE,
both goals, references by name and by hash, exits, ranks), biased towards
being locally valid. Ground truth is computed here, independently of ref/:

    NP_X = greatest fixed point of F, PE_X = least fixed point of H
    (infinite play = draw, side to move without moves loses).

Database lines are either truthful (value = true value of the node) or lying.
Soundness checked on every VALIDO:
  * no PREMESSA printed            -> the claim must be true in the real game;
  * truthful database              -> the claim must be true;
  * lying database, premise printed -> the claim must hold in the
    "certifiable" semantics (NPc / PEc of CERTIFICATE_SPEC 6.5), i.e. it is
    implied by the database labels (premise).
Any violation is printed with the files and saved under the output folder.

usage: fuzz_abstract.py <dama_verify> <workdir> <iterations> [seed]
"""
import hashlib
import os
import random
import shutil
import subprocess
import sys


def other(x):
    return "B" if x == "W" else "W"


def np_set(nodes, side, succ, x, leaf_np=None):
    Z = set(nodes)
    while True:
        nz = set()
        for q in Z:
            s = succ[q]
            ok = any(t in Z for t in s) if side[q] == x else all(t in Z for t in s)
            if ok or (leaf_np and q in leaf_np):
                nz.add(q)
        if nz == Z:
            return Z
        Z = nz


def pe_set(nodes, side, succ, x, leaf_pe=None):
    Z = set()
    while True:
        nz = set(Z)
        for q in nodes:
            s = succ[q]
            ok = all(t in Z for t in s) if side[q] == x else any(t in Z for t in s)
            if ok or (leaf_pe and q in leaf_pe):
                nz.add(q)
        if nz == Z:
            return Z
        Z = nz


def true_value(q, side, npw, npb, pew, peb):
    """Value for the side to move: V / P / S."""
    x = side[q]
    if q in (peb if x == "W" else pew):
        return "V"
    if q in (pew if x == "W" else peb):
        return "S"
    return "P"


def make_graph(rng):
    n = rng.randint(1, 7)
    nodes = ["n%d" % i for i in range(n)]
    side = {q: rng.choice("WB") for q in nodes}
    succ = {}
    for q in nodes:
        k = rng.choice([0, 1, 1, 2, 2, 3])
        succ[q] = rng.sample(nodes, min(k, n))
    npw = np_set(nodes, side, succ, "W")
    npb = np_set(nodes, side, succ, "B")
    pew = pe_set(nodes, side, succ, "W")
    peb = pe_set(nodes, side, succ, "B")
    assert npw == set(nodes) - pew and npb == set(nodes) - peb
    lying = rng.random() < 0.4
    db = {}
    for q in nodes:
        if rng.random() < 0.35:
            if rng.random() < 0.15:
                db[q] = ("fuori", False)
                continue
            v = true_value(q, side, npw, npb, pew, peb)
            if lying and rng.random() < 0.5:
                v = rng.choice("VPS")
            db[q] = (v, rng.random() < 0.5)
    text = "GRAFO 1\n"
    for q in nodes:
        text += "nodo %s %s -> %s\n" % (q, side[q], " ".join(succ[q]))
    for q, (v, c) in db.items():
        text += "db %s %s%s\n" % (q, v, " cert" if c else "")
    text += "fine\n"
    return dict(nodes=nodes, side=side, succ=succ, db=db, text=text,
                np={"W": npw, "B": npb}, pe={"W": pew, "B": peb})


def certifiable(g, kind, x):
    def lnp(q):
        d = g["db"].get(q)
        if not g["succ"][q] or not d or d[0] == "fuori":
            return False
        v, s = d[0], g["side"][q]
        return (s == x and v in "VP") or (s != x and v in "PS")

    def lpe(q):
        d = g["db"].get(q)
        if not g["succ"][q] or not d or d[0] == "fuori" or not d[1]:
            return False
        v, s = d[0], g["side"][q]
        return (s == x and v == "S") or (s != x and v == "V")

    if kind == "NON_PERDE":
        return np_set(g["nodes"], g["side"], g["succ"], x, {q for q in g["nodes"] if lnp(q)})
    return pe_set(g["nodes"], g["side"], g["succ"], x, {q for q in g["nodes"] if lpe(q)})


def make_cert(rng, g, name, kind, x, root, refs, use_db):
    """refs: list of (target_text, kind, goal, root). Returns text."""
    nodes = g["nodes"]
    choice_side = x if kind == "NON_PERDE" else other(x)
    recs = set([root]) | set(rng.sample(nodes, rng.randint(0, len(nodes))))
    exits = {}
    if refs:
        for q in nodes:
            if q not in recs and rng.random() < 0.5:
                exits[q] = rng.randint(1, len(refs))
    lines = ["CERTIFICATO 1", "nome " + name, "istanza astratta", "tipo " + kind,
             "obiettivo " + x, "radice " + root,
             "database " + ("grafo" if use_db else "nessuno")]
    for i, (t, k, gl, r) in enumerate(refs):
        lines.append("rif %d %s %s %s %s" % (i + 1, t, k, gl, r))
    body = []
    for q, i in exits.items():
        body.append("uscita %s %d" % (q, i))
    for q in recs:
        s = g["side"][q]
        genre = "scelta" if s == choice_side else "tutte"
        if use_db and rng.random() < 0.3:
            genre = "foglia"
        if rng.random() < 0.05:
            genre = rng.choice(["scelta", "tutte", "foglia"])
        rank = ""
        if kind == "PERDE":
            rank = " rango %d" % rng.randint(0, 4)
        if genre == "scelta":
            cands = g["succ"][q] or nodes
            w = rng.choice(cands)
            body.append("scelta %s %s%s" % (q, w, rank))
        else:
            body.append("%s %s%s" % (genre, q, rank))
    rng.shuffle(body)
    return "\n".join(lines + body + ["fine"]) + "\n"


def run_one(rng, exe, work, it):
    g = make_graph(rng)
    d = os.path.join(work, "it")
    if os.path.exists(d):
        shutil.rmtree(d)
    pk = os.path.join(d, "pk")
    os.makedirs(pk)
    with open(os.path.join(d, "g.txt"), "w") as f:
        f.write(g["text"])
    ncert = rng.randint(1, 4)
    specs = []
    for i in range(ncert):
        kind = rng.choice(["NON_PERDE", "PERDE"])
        x = rng.choice("WB")
        if i > 0 and rng.random() < 0.6:
            # compatible with the principal's typical needs
            k0, x0 = specs[0][0], specs[0][1]
            kind, x = (k0, x0) if rng.random() < 0.5 else ("PERDE", other(x0) if k0 == "NON_PERDE" else x0)
        specs.append((kind, x, rng.choice(g["nodes"])))
    texts = [None] * ncert
    # build from the last to the first, so that hash references point backwards;
    # name references may point anywhere (cycles).
    for i in reversed(range(ncert)):
        kind, x, root = specs[i]
        refs = []
        for j in range(ncert):
            if j == i and rng.random() < 0.8:
                continue
            if rng.random() < 0.6:
                k, xx, r = specs[j]
                if rng.random() < 0.1:
                    k = rng.choice(["NON_PERDE", "PERDE"])
                if texts[j] is not None and rng.random() < 0.5:
                    t = "sha256:" + hashlib.sha256(texts[j].encode()).hexdigest()
                else:
                    t = "nome:c%d" % j
                refs.append((t, k, xx, r))
        texts[i] = make_cert(rng, g, "c%d" % i, kind, x, root, refs, rng.random() < 0.6)
    for i in range(ncert):
        with open(os.path.join(pk if i else d, "c%d.txt" % i), "w") as f:
            f.write(texts[i])
    kind, x, root = specs[0]
    cmd = [exe, "cert", "--richiesta", kind, x, root, "--grafo", os.path.join(d, "g.txt"),
           "--pacchetto", pk, os.path.join(d, "c0.txt")]
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = p.stdout
    valid = out.startswith("VALIDO")
    if valid != (p.returncode == 0):
        return "exit code %d with output %r" % (p.returncode, out), d, valid
    if not valid:
        return None, d, False
    premises = [l for l in out.splitlines() if l.startswith("PREMESSA")]
    truth = (root in g["np"][x]) if kind == "NON_PERDE" else (root in g["pe"][x])
    if truth:
        return None, d, True
    if not premises:
        return "FALSE claim accepted without premise", d, True
    lying = any(v != "fuori" and v != true_value(q, g["side"], g["np"]["W"], g["np"]["B"], g["pe"]["W"], g["pe"]["B"])
                for q, (v, c) in g["db"].items())
    if not lying:
        return "FALSE claim accepted with truthful database", d, True
    if root not in certifiable(g, kind, x):
        return "claim accepted that the database labels do not imply", d, True
    return None, d, True


def main():
    exe, work, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
    seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    rng = random.Random(seed)
    os.makedirs(work, exist_ok=True)
    nvalid = nbad = 0
    for it in range(n):
        bad, d, valid = run_one(rng, exe, work, it)
        nvalid += valid
        if bad:
            nbad += 1
            keep = os.path.join(work, "bad%d" % nbad)
            shutil.copytree(d, keep)
            print("iteration", it, ":", bad, "->", keep)
            if nbad >= 5:
                break
    print("iterations %d, VALIDO %d, unsound %d" % (n, nvalid, nbad))


if __name__ == "__main__":
    main()
