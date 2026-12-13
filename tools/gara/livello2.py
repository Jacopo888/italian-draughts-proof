"""Second-level lists for the split (docs/worklog/X_MOVE_RACE.md §6 and §5b), computed ahead of an attempt.

    python3 livello2.py posizioni <exits> <out.json> <positions.txt> [--mosse 2]
    python3 livello2.py ordina <kr_punteggi.tsv> <out.json> <dir>

<exits>: lines "<name> <root FEN> <root list file>" (the root list: child positions in Kingsrow's 1 s order, as
kr_ordine_*_1s.txt). For each of the first --mosse listed root moves m, the X node where Kingsrow expects the
game to go: from m, forced moves (a side with a single legal move, e.g. a forced capture) are played out; at the
opponent's first real choice every reply is followed through its own forced moves to the next X position with at
least two moves. `posizioni` writes the children of all those X positions (to be scored by Kingsrow at 1 s with
kr_job.sh, KR_POSIZIONI=<positions.txt> KR_TEMPI=1) and the structure (out.json). `ordina` reads the scores:
the opponent's reply is the one whose X position is worst for X (X's best child there, by score), and that X
node's children in X's order are written to <dir>/livello2_<name>.txt in the format of DAMA_GARA_LIVELLO2:
"node <X node> <root move>" then the moves, one child position per line. One node per root move: with K2 the
group sizes are 28 -> 14 -> 7.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ref"))
from dama_ref import succ_lines  # noqa: E402


def forced(pos):
    """Play out single legal moves; the first position with zero or several moves."""
    seen = 0
    while True:
        kids = list(succ_lines(pos))
        if len(kids) != 1 or seen > 200:
            return pos, kids
        pos, seen = kids[0], seen + 1


def posizioni(exits_file, out_json, out_pos, moves):
    data, positions = [], []
    for line in Path(exits_file).read_text().split("\n"):
        if not line.strip() or line.startswith("#"):
            continue
        name, root, lst = line.split()
        x = root[0]
        listed = [l.strip() for l in Path(lst).read_text().splitlines() if l.strip() and not l.startswith("#")]
        entry = dict(name=name, root=root, moves=[])
        for m in listed[:moves]:
            node, replies = forced(m)
            item = dict(move=m, replies=[])
            if node[0] == x:  # X to move again after forced replies: that is the node
                replies = [None]
            for r in replies:
                p, kids = forced(r) if r else (node, list(succ_lines(node)))
                if p[0] != x or len(kids) < 2:
                    continue
                item["replies"].append(dict(reply=r, node=p, children=kids))
                positions += kids
            entry["moves"].append(item)
        data.append(entry)
    Path(out_json).write_text(json.dumps(data, indent=1))
    Path(out_pos).write_text("\n".join(dict.fromkeys(positions)) + "\n")
    print(len(set(positions)), "positions")


def ordina(scores_file, out_json, out_dir):
    scores = {}
    for line in Path(scores_file).read_text().splitlines()[1:]:
        r = line.split("\t")
        if len(r) > 2 and r[1] == "1" and r[2] not in ("-", ""):
            scores[r[0]] = int(r[2])  # for White
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for entry in json.loads(Path(out_json).read_text()):
        sign = 1 if entry["root"][0] == "W" else -1
        text = []
        for item in entry["moves"]:
            best = None
            for rep in item["replies"]:
                vals = [sign * scores[c] for c in rep["children"] if c in scores]
                if not vals:
                    continue
                value = max(vals)  # X's best move at this node
                if best is None or value < best[0]:  # the opponent picks the reply worst for X
                    best = (value, rep)
            if best is None:
                continue
            rep = best[1]
            kids = sorted(rep["children"], key=lambda c: (c not in scores, -sign * scores.get(c, 0)))
            text.append(f"node {rep['node']} {item['move']}")
            text += kids
            print(entry["name"], "under", item["move"], "node", rep["node"], "first", kids[:2])
        (out / f"livello2_{entry['name']}.txt").write_text("\n".join(text) + "\n")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "posizioni":
        mv = int(a[a.index("--mosse") + 1]) if "--mosse" in a else 2
        posizioni(a[1], a[2], a[3], mv)
    elif a[0] == "ordina":
        ordina(a[1], a[2], a[3])
    else:
        sys.exit(__doc__)
