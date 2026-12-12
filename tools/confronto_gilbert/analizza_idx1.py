#!/usr/bin/env python3
"""Lettura dei .idx1 con la grammatica di parseindexfile (egdb_tunstall.h, ramo testuale).

Uso:  python3 -I analizza_idx1.py <cartella_database> <colori.txt>

Solo libreria standard; legge i .idx1 come testo e le dimensioni dei .cpr1.
Riporta:
  - righe a valore unico per carattere (+ - = .);
  - colori presenti per ogni fetta, come li vede dblookup di Gilbert: una fetta
    (bm,bk,wm,wk,c) e' "presente" se ha almeno una riga BASE con quel colore;
    per le fette simmetriche il Bianco al tratto viene ribaltato sul Nero
    (needs_reversal), quindi conta la presenza del Nero. Scrive <colori.txt> nel
    formato di `confronto_gilbert colori` per il confronto con egdb_raw;
  - fette con un solo colore memorizzato (non simmetriche);
  - per ogni file l'ultimo sotto-database compresso: se occupa un solo
    sotto-blocco da 64 byte di un solo blocco, la DLL prima del 14/11/2026 non
    impostava single_subidx_block per lui (punto 5 del confronto);
  - cataloghi e vmap usati.
"""
import os
import re
import sys

BASE = re.compile(r"^BASE(\d+),(\d+),(\d+),(\d+),(\d+),(.):(.*)$")


def parse(path):
    entries = []
    with open(path, "r", encoding="ascii", newline=None) as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            m = BASE.match(line)
            if m:
                bm, bk, wm, wk, sub = (int(x) for x in m.groups()[:5])
                col, rest = m.group(6), m.group(7)
                e = {"m": (bm, bk, wm, wk), "c": col, "sub": sub}
                if rest and rest[0].isdigit():
                    a, b = rest.split("/")
                    sb, cat, vm = (int(x) for x in b.split(","))
                    e.update(single=None, first=int(a), start=sb, blocks=[(0, cat, vm)])
                else:
                    e.update(single=rest)
                entries.append(e)
            else:
                idx, cat, vm = (int(x) for x in line.split(","))
                entries[-1]["blocks"].append((idx, cat, vm))
    return entries


def main():
    d, out = sys.argv[1], sys.argv[2]
    singles = {}
    present = {}  # (prefix, m) -> set of colours
    cats, vmaps = set(), set()
    exposed, files, ncompr = [], 0, 0
    for name in sorted(os.listdir(d)):
        if not name.endswith(".idx1"):
            continue
        files += 1
        prefix = name[:-5]
        size = os.stat(os.path.join(d, prefix + ".cpr1")).st_size
        entries = parse(os.path.join(d, name))
        last = None
        for e in entries:
            present.setdefault((prefix, e["m"]), set()).add(e["c"])
            if e["single"] is not None:
                singles[e["single"]] = singles.get(e["single"], 0) + 1
                continue
            ncompr += 1
            for _, c, v in e["blocks"]:
                cats.add(c)
                vmaps.add(v)
            last = e
        if last is not None:
            first_sub = last["start"] // 64
            last_sub = ((size - 1) % 4096) // 64
            if len(last["blocks"]) == 1 and first_sub == last_sub:
                exposed.append(f"{prefix}: BASE{','.join(map(str, last['m']))},{last['sub']},{last['c']} "
                               f"blocco {last['first']} byte {last['start']}..{(size - 1) % 4096}")
    print(f"file .idx1: {files}; sotto-database compressi: {ncompr}; righe a valore unico: {singles}")
    print(f"cataloghi usati: {sorted(cats)}")
    print(f"vmap usati: {sorted(vmaps)}")
    one = {}
    with open(out, "w", newline="\n") as f:
        for (prefix, m), cs in sorted(present.items(), key=lambda kv: (int(kv[0][0][2:].split('-')[0]), kv[0][0], kv[0][1])):
            sym = m[0] == m[2] and m[1] == m[3]
            b = "b" in cs
            w = ("w" in cs) or (sym and b)
            f.write(f"{prefix} {''.join(map(str, m))} b={int(b)} w={int(w)}\n")
            if not sym and (b != w):
                n = sum(m)
                one.setdefault(n, []).append(f"{''.join(map(str, m))}:{'b' if b else 'w'}")
    for n in sorted(one):
        print(f"fette non simmetriche con un solo colore, {n} pezzi: {len(one[n])}: {' '.join(one[n])}")
    if not one:
        print("fette non simmetriche con un solo colore: nessuna")
    print(f"ultimo sotto-database del file in un solo sotto-blocco (single_subidx_block non impostato "
          f"dalla DLL prima del 14/11): {len(exposed)} file")
    for x in exposed:
        print("  " + x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
