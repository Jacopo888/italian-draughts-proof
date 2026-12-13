"""Small digest of one attempt's parallel.tsv (docs/worklog/LAST_EXIT_DIAGNOSIS.md), streamed from stdin.

zstd -dc <u>/parallel.tsv.zst | python3 -I -B digest.py <u>/figli.txt <lista> [<livello2-n2 file>] > digest.json

Row meanings (solver/src/parallel.cpp write_samples): a 'sample' is one expansion of a position whose hash is
0 mod sample_period (every expansion of such a position is sampled): task, position, CLOCK_MONOTONIC start ns,
thread CPU ns of the expansion body (paused while its child search runs). A 'task' row lists the task's X choice
edges (parent, chosen child); a split line's seed starts with the edge (root, line child) and its tasks inherit it;
a task donated under the leader holds the edge (root, leader's move) later in the list. Rows after the 'worker'
rows of the physical threads are relief contexts (finish() appends them).

Classes of a task: 'lead:<rank>' (holds the root edge, not as a line seed's first edge), 'line<k>:<rank>'
(first edge is (root, child of line k)), 'own' (the leader's own task: no edge), '?' otherwise.
<rank> is Kingsrow's rank of the root move (1..7); for a second-level line the root move is read from the level-2
file when given, else inferred from the black men of its child (closest root child: flagged in the output).
Re-expansion trend: positions with hash(text) % SUB == 0 are counted exactly (every expansion of a sampled
position is sampled); a repeat is a later expansion of a position already seen in this trace.
"""
import json
import sys
from collections import Counter, defaultdict

BIN = 30e9
SUB = 32


def side_sets(text):
    side, w, b = text.split(":")
    return side, w[1:].split(",") if len(w) > 1 else [], b[1:].split(",") if len(b) > 1 else []


def black_set(text):
    return set(side_sets(text)[2])


def main():
    figli, lista = sys.argv[1], sys.argv[2]
    root = None
    children = []
    child_info = {}
    for ln in open(figli):
        p = ln.split()
        if p[0] == "radice":
            root = p[1]
        elif p[0] == "nodo":
            children.append(p[1])
            d = dict(zip(p[2::2], p[3::2]))
            child_info[p[1]] = {k: d.get(k) for k in ("pn", "dn", "espansioni", "visite", "classe")}
    order = [ln.strip() for ln in open(lista) if ln.strip() and not ln.startswith("#")]
    rank = {c: (order.index(c) + 1 if c in order else 0) for c in children}
    child_black = {c: black_set(c) for c in children}
    under = {}  # level-2 file: every listed move of a node -> the root move above the node
    if len(sys.argv) > 3:
        node_under = None
        for ln in open(sys.argv[3]):
            p = ln.split()
            if not p or p[0].startswith("#"):
                continue
            if p[0] == "node":
                node_under = p[2]
            elif node_under:
                under[p[0]] = node_under

    def nearest_move(text):
        b = black_set(text)
        d = sorted((len(b - child_black[c]) + len(child_black[c] - b), c) for c in children)
        return d[0][1], d[0][0], (len(d) > 1 and d[1][0] == d[0][0])

    rootb = root.encode()
    head = {}
    lines = {}
    line_by_child = {}
    workers = []  # dicts
    cur = None
    task_cls = {}
    task_meta = {}
    cancelled = set()
    tasks = defaultdict(lambda: [0, 0, None, None])  # samples, cpu, tmin, tmax
    bins = defaultdict(Counter)
    pieces = Counter()
    kings = Counter()
    sides = Counter()
    ksides = Counter()
    cls_pieces = defaultdict(Counter)
    sub_count = Counter()
    hot_text = {}
    sub_cls = {}
    total = 0
    cpu_total = 0
    cpu_by_cls = Counter()
    n_by_cls = Counter()
    rep_by_cls = Counter()
    sub_by_cls = Counter()
    rowtypes = Counter()
    for raw in sys.stdin.buffer:
        t = raw[:7]
        if t == b"sample	":
            _, tid, pos, tm, cpu = raw.rstrip(b"\n").split(b"\t")
            tm = int(tm)
            cpu = int(cpu)
            cls = task_cls.get(tid, "?")
            total += 1
            cpu_total += cpu
            n_by_cls[cls] += 1
            cpu_by_cls[cls] += cpu
            tk = tasks[tid]
            if not tk[0]:
                bins[int(tm // BIN)]["t:" + cls] += 1
            tk[0] += 1
            tk[1] += cpu
            if tk[2] is None or tm < tk[2]:
                tk[2] = tm
            if tk[3] is None or tm > tk[3]:
                tk[3] = tm
            cur["samples"] += 1
            cur["cpu"] += cpu
            if cur["tmin"] is None or tm < cur["tmin"]:
                cur["tmin"] = tm
            if cur["tmax"] is None or tm > cur["tmax"]:
                cur["tmax"] = tm
            b = bins[int(tm // BIN)]
            b["n"] += 1
            b["cpu"] += cpu
            b["c:" + cls] += 1
            _, wp, bp = pos.split(b":")
            nw = wp.count(b",") + (len(wp) > 1)
            nb = bp.count(b",") + (len(bp) > 1)
            kw = wp.count(b"K")
            kb = bp.count(b"K")
            np_ = nw + nb
            nk = kw + kb
            sides[(nw, nb)] += 1
            ksides[(kw, kb)] += 1
            pieces[np_] += 1
            kings[nk] += 1
            cls_pieces[cls][np_] += 1
            b["pc"] += np_
            b["k"] += nk
            if np_ <= 10:
                b["le10"] += 1
            h = hash(pos)
            if h % SUB == 0:
                c = sub_count[h] + 1
                sub_count[h] = c
                b["sub"] += 1
                sub_by_cls[cls] += 1
                if c > 1:
                    b["rep"] += 1
                    rep_by_cls[cls] += 1
                if c == 32:
                    hot_text[h] = pos.decode()
                    sub_cls[h] = cls
            continue
        typ = raw.split(b"\t", 1)[0].strip()
        rowtypes[typ.decode()] += 1
        f = raw.rstrip(b"\n").split(b"\t")
        if typ == b"task":
            tid = f[1]
            edges = f[2:]
            pairs = list(zip(edges[0::2], edges[1::2]))
            cls = "own"
            ri = None
            for i, (p, k) in enumerate(pairs):
                if p == rootb:
                    ri = i
                    break
            if ri is not None:
                kid = pairs[ri][1].decode()
                if ri == 0 and kid in line_by_child:
                    ln = line_by_child[kid]
                    mv = lines[ln]["move"]
                    cls = f"line{ln}:{rank.get(mv, 0)}"
                elif kid in rank:
                    cls = f"lead:{rank[kid]}"
                elif kid in under:
                    cls = f"lead?:{rank[under[kid]]}"
                else:
                    mv, dist, tie = nearest_move(kid)
                    cls = f"lead?:{rank[mv]}"
            elif pairs:
                cls = "?"
            task_cls[tid] = cls
            if tid not in task_meta:
                task_meta[tid] = {"edges": len(pairs), "root_edge_at": ri,
                                  "last_kid": pairs[-1][1].decode() if pairs else None, "cls": cls}
        elif typ == b"cancelled":
            cancelled.add(f[1])
        elif typ == b"line":
            k = int(f[1])
            child = f[2].decode()
            if child in rank:
                mv, inferred = child, False
            elif child in under:
                mv, inferred = under[child], False
            else:
                mv, dist, tie = nearest_move(child)
                inferred = True
            lines[k] = {"child": child, "started": int(f[3]), "ended": int(f[4]), "end": f[5].decode(),
                        "move": mv, "rank": rank.get(mv, 0), "move_inferred": inferred}
            line_by_child[child] = k
        elif typ == b"worker":
            cur = {"index": int(f[1]), "esp": int(f[2]), "donations": int(f[3]), "completed": int(f[4]),
                   "max_generation": int(f[5]), "max_depth": int(f[6]), "collisions": int(f[7]),
                   "cpu_ns": int(f[8]), "samples": 0, "cpu": 0, "tmin": None, "tmax": None}
            workers.append(cur)
        elif typ == b"wait":
            cur["claim_sleep_ns"], cur["no_inbox_ns"], cur["abandoned_inbox"] = map(int, f[1:4])
        elif typ in (b"table_lock", b"scheduler_lock"):
            cur[typ.decode()] = list(map(int, f[1:5]))
        else:
            head[typ.decode()] = [x.decode() for x in f[1:]]
    t0 = min(bins) if bins else 0
    series = []
    for k in sorted(bins):
        b = bins[k]
        row = {"t": (k - t0) * BIN / 1e9}
        row.update(b)
        series.append(row)
    for w in workers:
        if w["tmin"] is not None:
            w["tmin"] = (w["tmin"] - t0 * BIN) / 1e9
            w["tmax"] = (w["tmax"] - t0 * BIN) / 1e9
    mult = Counter()
    for c in sub_count.values():
        mult[c] += 1
    top_tasks = sorted(tasks.items(), key=lambda x: -x[1][0])[:40]
    canc_samples = sum(tasks[i][0] for i in cancelled if i in tasks)
    canc_cpu = sum(tasks[i][1] for i in cancelled if i in tasks)
    cls_cancel = Counter()
    for i in cancelled:
        if i in tasks:
            cls_cancel[task_cls.get(i, "?")] += tasks[i][0]
    hot = sorted(((sub_count[h], h) for h in hot_text), reverse=True)[:60]
    task_by_cls = Counter(task_cls.values())
    out = {
        "root": root, "children": {c: dict(child_info[c], rank=rank[c]) for c in children},
        "head": head, "lines": lines, "rowtypes": rowtypes, "samples": total, "cpu_ns_samples": cpu_total,
        "t0_bin": t0, "bin_s": BIN / 1e9, "sub": SUB,
        "n_by_cls": n_by_cls, "cpu_by_cls": cpu_by_cls, "sub_by_cls": sub_by_cls, "rep_by_cls": rep_by_cls,
        "tasks_by_cls": task_by_cls, "tasks_sampled": len(tasks), "task_rows": len(task_meta),
        "cancelled_ids": len(cancelled), "cancelled_samples": canc_samples, "cancelled_cpu_ns": canc_cpu,
        "cancelled_by_cls": cls_cancel,
        "sides": {f"{a}/{b}": v for (a, b), v in sorted(sides.items())},
        "king_sides": {f"{a}/{b}": v for (a, b), v in sorted(ksides.items())},
        "pieces": dict(sorted(pieces.items())), "kings": dict(sorted(kings.items())),
        "cls_pieces": {k: dict(sorted(v.items())) for k, v in cls_pieces.items()},
        "sub_distinct": len(sub_count), "sub_mult": dict(sorted(mult.items())),
        "hot": [{"n": n, "pos": hot_text[h], "cls": sub_cls[h]} for n, h in hot],
        "top_tasks": [{"id": i.decode(), "samples": v[0], "cpu_ns": v[1],
                       "t_first": (v[2] - t0 * BIN) / 1e9, "t_last": (v[3] - t0 * BIN) / 1e9,
                       "cancelled": i in cancelled, **task_meta.get(i, {})} for i, v in top_tasks],
        "workers": workers, "series": series,
    }
    json.dump(out, sys.stdout, default=lambda o: dict(o) if isinstance(o, Counter) else str(o))


main()
