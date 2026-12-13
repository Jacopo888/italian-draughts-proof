#!/usr/bin/env python3
"""Reading of the .idx1 files with the grammar of parseindexfile (egdb_tunstall.h, text branch).

Usage:  python3 -I analizza_idx1.py <database_folder> <colours.txt>

Standard library only; reads the .idx1 files as text and the sizes of the .cpr1 files.
Reports:
  - single-value lines per character (+ - = .);
  - colours present for every slice, as Gilbert's dblookup sees them: a slice
    (bm,bk,wm,wk,c) is "present" if it has at least one BASE line with that colour;
    for the symmetric slices White to move is flipped onto Black
    (needs_reversal), so what counts is the presence of Black. Writes <colours.txt> in the
    format of `confronto_gilbert colori` for the comparison with egdb_raw;
  - slices with a single stored colour (not symmetric);
  - for every file the last compressed sub-database: if it occupies a single
    64-byte sub-block of a single block, the DLL before 14 November 2026 did not
    set single_subidx_block for it (point 5 of the comparison);
  - catalogues and vmaps used.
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
