"""Kingsrow lists at 1 s for the out-of-sample exits (docs/worklog/X_MOVE_RACE.md section 7).

python3 kr_ordina.py <kr_punteggi.tsv> <fuori_figli.txt> <outdir>
Writes <outdir>/kr_ordine_<name>_1s.txt: the root's children by Kingsrow's 1 s score for the side to move at the
root (best first; ties keep the generator's order). A child without a score goes last.
"""
import sys
from pathlib import Path


def main():
    scores = {}
    for line in Path(sys.argv[1]).read_text().splitlines()[1:]:
        r = line.split("\t")
        if len(r) > 2 and r[1] == "1" and r[2] not in ("-", ""):
            scores[r[0]] = int(r[2])  # for White
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    exits, cur = {}, None
    for line in Path(sys.argv[2]).read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        if line.startswith("exit "):
            _, name, root = line.split()
            cur = exits.setdefault(name, (root, []))
        else:
            cur[1].append(line.strip())
    for name, (root, kids) in exits.items():
        sign = 1 if root[0] == "W" else -1
        ranked = sorted(range(len(kids)), key=lambda i: (kids[i] not in scores, -sign * scores.get(kids[i], 0), i))
        with open(out / f"kr_ordine_{name}_1s.txt", "w", newline="\n") as f:
            f.write(f"# {name} {root}: root moves by Kingsrow at 1 s\n")
            for i in ranked:
                f.write(kids[i] + "\n")
        print(name, [(kids[i], scores.get(kids[i])) for i in ranked[:3]])


if __name__ == "__main__":
    main()
