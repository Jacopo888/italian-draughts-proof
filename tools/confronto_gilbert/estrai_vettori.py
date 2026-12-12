#!/usr/bin/env python3
"""Vettori di prova italiani di egdb_example.c (sorgente di Gilbert) -> TSV.

Uso:  python3 -I estrai_vettori.py <egdb_8x8> <uscita.tsv>

Legge come DATI (non compila, non esegue):
  <egdb_8x8>/engine/board.h             -> corrispondenza bit -> casella (schema "Italian")
  <egdb_8x8>/egdb_example/egdb_example.c -> tabella positions[] sotto #ifdef ITALIAN_RULES

Controlla, per ogni vettore, che la FEN di Gilbert ricostruita con la
corrispondenza di board.h dia esattamente le sue bitboard (black, white, king),
che il colore della FEN sia quello del campo color e che npieces sia il numero
di pezzi. Scrive il TSV:
  n  fen  pezzi  colore(0=EGDB_BLACK,1=EGDB_WHITE)  valore(1 WIN,2 LOSS,3 DRAW)  black  white  king
"""
import re
import sys

COLORS = {"EGDB_BLACK": 0, "EGDB_WHITE": 1}
VALUES = {"EGDB_UNKNOWN": 0, "EGDB_WIN": 1, "EGDB_LOSS": 2, "EGDB_DRAW": 3}


def bit_to_square_from_board_h(path):
    """Legge lo schema 'Italian' di board.h: righe '*  b b b b      s s s s'."""
    with open(path, encoding="latin-1") as f:
        lines = f.read().splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == "*                Italian")
    mapping = {}
    for l in lines[start:start + 20]:
        nums = re.findall(r"\d+", l)
        if len(nums) == 8:
            bits, squares = [int(x) for x in nums[:4]], [int(x) for x in nums[4:]]
            for b, s in zip(bits, squares):
                mapping[b] = s
    if sorted(mapping) != list(range(32)) or sorted(mapping.values()) != list(range(1, 33)):
        raise SystemExit("schema di board.h non riconosciuto")
    return mapping


def parse_fen(fen, sq_to_bit):
    side, *lists = fen.split(":")
    masks = {"W": [0, 0], "B": [0, 0]}  # [pezzi, dame]
    for lst in lists:
        tag, body = lst[0], lst[1:]
        for tok in body.split(","):
            if not tok:
                continue
            king = tok.startswith("K")
            s = int(tok[1:] if king else tok)
            masks[tag][0] |= 1 << sq_to_bit[s]
            if king:
                masks[tag][1] |= 1 << sq_to_bit[s]
    return side, masks["B"][0], masks["W"][0], masks["B"][1] | masks["W"][1]


def main():
    root, out = sys.argv[1], sys.argv[2]
    b2s = bit_to_square_from_board_h(root + "/engine/board.h")
    s2b = {s: b for b, s in b2s.items()}
    # Formula di egdb_raw.hpp (square_to_bit): deve coincidere con lo schema di board.h.
    formula = {s: 4 * ((s - 1) // 4) + (3 - (s - 1) % 4) for s in range(1, 33)}
    if formula != s2b:
        raise SystemExit("board.h e square_to_bit di egdb_raw NON coincidono")
    print("board.h, schema Italian: bit -> casella = formula di egdb_raw (32/32 caselle)")

    with open(root + "/egdb_example/egdb_example.c", encoding="latin-1") as f:
        lines = f.read().splitlines()
    ifdefs = [i for i, l in enumerate(lines) if l.strip() == "#ifdef ITALIAN_RULES"]
    begin = ifdefs[-1]  # il primo #ifdef sceglie DB_PATH; l'ultimo apre la tabella italiana
    end = next(i for i in range(begin, len(lines)) if lines[i].strip() == "#endif")
    rx = re.compile(r'^\s*"([^"]+)",\s*(\d+),\s*(EGDB_\w+),\s*(EGDB_\w+),\s*'
                    r'\{\s*(0x[0-9a-fA-F]+),\s*(0x[0-9a-fA-F]+),\s*(0x[0-9a-fA-F]+)\s*\},\s*$')
    rows, bad = [], 0
    for i in range(begin + 1, end):
        m = rx.match(lines[i])
        if not m:
            if lines[i].strip():
                raise SystemExit(f"riga {i + 1} non riconosciuta: {lines[i]!r}")
            continue
        fen, n, col, val, b, w, k = m.groups()
        b, w, k = int(b, 16), int(w, 16), int(k, 16)
        side, fb, fw, fk = parse_fen(fen, s2b)
        ok = (fb, fw, fk) == (b, w, k) and COLORS[col] == (0 if side == "B" else 1) \
            and bin(b | w).count("1") == int(n) and (b & w) == 0 and (k & ~(b | w)) == 0
        if not ok:
            bad += 1
            print(f"DISCORDANZA riga {i + 1}: {fen}")
        rows.append((fen, int(n), COLORS[col], VALUES[val], b, w, k))
    with open(out, "w", newline="\n") as f:
        f.write("# vettori italiani di third_party/egdb_8x8/egdb_example/egdb_example.c (commit 263c5700)\n")
        f.write("# n\tfen\tpezzi\tcolore\tvalore\tblack\twhite\tking\n")
        for j, (fen, n, c, v, b, w, k) in enumerate(rows):
            f.write(f"{j}\t{fen}\t{n}\t{c}\t{v}\t{b:08x}\t{w:08x}\t{k:08x}\n")
    by_n = {}
    for r in rows:
        by_n[r[1]] = by_n.get(r[1], 0) + 1
    by_v = {}
    for r in rows:
        by_v[r[3]] = by_v.get(r[3], 0) + 1
    print(f"vettori: {len(rows)}; per pezzi {dict(sorted(by_n.items()))}; per valore {by_v} (1 WIN, 2 LOSS, 3 DRAW)")
    print(f"FEN -> bitboard con board.h: {len(rows) - bad} uguali, {bad} diverse")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
