"""Forced root move (DAMA_GARA_RADICE) and root trace (DAMA_GARA_TRACCIA) on small graphs (docs/worklog/X_MOVE_RACE.md).

python3 -IB tools/gara/test_gara.py <dama_solver_par> <dama_verify>
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run(solver, verify, tmp, name, rows, expected, env=None, threads=4, cap=200000):
    graph = tmp / (name + ".txt")
    graph.write_text("GRAFO 1\n" + "\n".join(rows) + "\nfine\n")
    dest = tmp / name
    trace = tmp / (name + ".trace")
    cmd = [solver, "risolvi", "--threads", str(threads), "--grafo", graph, "--radice", "root", "--obiettivo", "W",
           "--modo", "certo", "--max-espansioni", str(cap), "--mib-tabella", "1", "--mib-archivio", "16",
           "--uscita", dest]
    e = dict(os.environ, DAMA_GARA_TRACCIA=str(trace), DAMA_GARA_PASSO="0.1", **(env or {}))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=e)
    words = r.stdout.split()
    got = " ".join(words[:2]) if words[:1] == ["IGNOTO"] else words[0] if words else ""
    if r.returncode not in (0, 4) or got != expected:
        raise AssertionError((name, r.returncode, r.stdout, r.stderr))
    if words[0] in ("NON_PERDE", "PERDE"):
        check = subprocess.run([verify, "cert", "--richiesta", words[0], "W", "root", "--grafo", graph, dest / words[1]],
                               capture_output=True, text=True, timeout=60)
        if check.returncode or check.stdout.splitlines()[0] != "VALIDO":
            raise AssertionError(("rejected", name, check.stdout, check.stderr))
    lines = trace.read_text().splitlines()
    assert any(l.startswith("row\t") for l in lines), (name, lines)
    print(name, got, flush=True)
    return dest


def main():
    solver, verify = sys.argv[1:3]
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # Root W -> a (loses: W has no move after B's only reply) | b (wins after a long forced line).
        rows = ["nodo root W -> a b", "nodo a B -> x", "nodo x W ->", "nodo b B -> b0"]
        rows += [f"nodo b{i} W -> b{i+1}" if i % 2 == 0 else f"nodo b{i} B -> b{i+1}" for i in range(40)]
        rows += ["nodo b40 W -> end", "nodo end B ->"]
        run(solver, verify, tmp, "free", rows, "NON_PERDE")
        run(solver, verify, tmp, "forced_good", rows, "NON_PERDE", {"DAMA_GARA_RADICE": "b"})
        run(solver, verify, tmp, "forced_bad", rows, "IGNOTO mossa_forzata_confutata", {"DAMA_GARA_RADICE": "a"})
        try:
            run(solver, verify, tmp, "forced_missing", rows, "X", {"DAMA_GARA_RADICE": "zz"})
        except AssertionError as e:
            assert "not a move of the root" in str(e), e
            print("forced_missing refused", flush=True)
        else:
            raise AssertionError("a missing move was accepted")
        # Conditional split (DAMA_GARA_DIVISA): the leader takes a, a long line that loses; once the signal
        # fires, b (a shorter win) and c get a line each; b's proof brings the leader back to its root.
        def chain(name, length, last):
            out = [f"nodo {name} B -> {name}0"]
            out += [f"nodo {name}{i} {'W' if i % 2 == 0 else 'B'} -> {name}{i + 1}" for i in range(length)]
            return out + [f"nodo {name}{length} {last} ->"]
        rows = ["nodo root W -> a b c"] + chain("a", 3000, "W") + chain("b", 401, "B") + chain("c", 2001, "B")
        split = {"DAMA_GARA_DIVISA": "1", "DAMA_GARA_SEGNALE": "100", "DAMA_GARA_RIESAME": "50"}
        run(solver, verify, tmp, "split_off", rows, "NON_PERDE", threads=8)
        dest = run(solver, verify, tmp, "split_on", rows, "NON_PERDE", split, threads=8)
        lines = [l.split("\t") for l in (dest / "parallel.tsv").read_text().splitlines() if l.startswith("line\t")]
        assert any(l[2] == "b" and l[5] == "proved" for l in lines), lines
        print("split lines", [(l[2], l[5]) for l in lines], flush=True)
        # External order (DAMA_GARA_ELENCO): only the listed move gets a line.
        order = tmp / "order.txt"
        order.write_text("b\n")
        dest = run(solver, verify, tmp, "split_order", rows, "NON_PERDE", dict(split, DAMA_GARA_ELENCO=str(order)), threads=8)
        lines = [l.split("\t") for l in (dest / "parallel.tsv").read_text().splitlines() if l.startswith("line\t")]
        assert [(l[2], l[5]) for l in lines] == [("b", "proved")], lines
        print("split_order lines", [(l[2], l[5]) for l in lines], flush=True)
        # Decision from the list from the start (DAMA_GARA_KR=2): the leader on the first listed move, one line
        # on the second. First "a" (lost after a long line: the leader's root opens again) then "b".
        for name, listed in (("kr2_lost_first", "a" + chr(10) + "b" + chr(10)), ("kr2_good_first", "b" + chr(10) + "c" + chr(10)),
                             ("kr2_one_listed", "b" + chr(10))):
            order.write_text(listed)
            kr = {"DAMA_GARA_DIVISA": "1", "DAMA_GARA_ELENCO": str(order), "DAMA_GARA_KR": "2", "DAMA_GARA_RIESAME": "20"}
            dest = run(solver, verify, tmp, name, rows, "NON_PERDE", kr, threads=8)
            lines = [l.split(chr(9)) for l in (dest / "parallel.tsv").read_text().splitlines() if l.startswith("line" + chr(9))]
            print(name, "lines", [(l[2], l[5]) for l in lines], flush=True)
        # Second level (DAMA_GARA_LIVELLO2): root -> m (the list's first) | o (a long loss, the line); m's only reply
        # leads to the X node p, whose first listed move c1 loses after a long line and whose second c2 wins:
        # the second-level line proves c2, the leader (inside c1) goes back to p and the root closes.
        rows2 = ["nodo root W -> m o", "nodo m B -> p", "nodo p W -> c1 c2"]
        rows2 += chain("o", 3000, "W")[0:0] + [f"nodo o B -> o0"] + [f"nodo o{i} {'W' if i % 2 == 0 else 'B'} -> o{i + 1}" for i in range(3000)] + ["nodo o3000 W ->"]
        rows2 += ["nodo c1 B -> c10"] + [f"nodo c1{i} {'W' if i % 2 == 0 else 'B'} -> c1{i + 1}" for i in range(4000)][0:0]
        rows2 = ["nodo root W -> m o", "nodo m B -> p", "nodo p W -> q1 q2"] + chain("o", 3000, "W") + chain("q1", 4000, "W") + chain("q2", 601, "B")
        order.write_text("m" + chr(10) + "o" + chr(10))
        level = tmp / "level2.txt"
        level.write_text("node p m" + chr(10) + "q1" + chr(10) + "q2" + chr(10))
        kr = {"DAMA_GARA_DIVISA": "1", "DAMA_GARA_ELENCO": str(order), "DAMA_GARA_KR": "2", "DAMA_GARA_RIESAME": "20"}
        run(solver, verify, tmp, "level2_off", rows2, "NON_PERDE", kr, threads=8)
        dest = run(solver, verify, tmp, "level2_on", rows2, "NON_PERDE", dict(kr, DAMA_GARA_LIVELLO2=str(level)), threads=8)
        lines = [l.split(chr(9)) for l in (dest / "parallel.tsv").read_text().splitlines() if l.startswith("line" + chr(9))]
        print("level2_on lines", [(l[2], l[5]) for l in lines], flush=True)
        assert any(l[2] == "q2" and l[5] == "proved" for l in lines), lines
        watch(solver, verify, tmp, chain)


def watch(solver, verify, tmp, chain):
    """docs/worklog/X_MOVE_RACE.md §5c: DAMA_GARA_KR=1 (one listed move, the whole team under it, no line) and the trace's
    watch rows. root -> m | o; m: two single moves to n0 (B, the opponent, three replies r1..r3); each r_i (W) has a
    long win s_i1 and a short loss s_i2. o: a long loss. List "m": closes on m. List "o m": o is refuted, the root
    opens to every move (still no line) and closes on m; the watch is rebuilt for the new move."""
    rows = ["nodo root W -> m o", "nodo m B -> m1", "nodo m1 W -> n0", "nodo n0 B -> r1 r2 r3"] + chain("o", 3000, "W")
    for i in (1, 2, 3):
        rows += [f"nodo r{i} W -> s{i}1 s{i}2"] + chain(f"s{i}1", 200 + 40 * i, "B") + chain(f"s{i}2", 30, "W")
    order = tmp / "order_watch.txt"
    for name, listed in (("kr1_watch", "m\n"), ("kr1_reopens", "o\nm\n")):
        order.write_text(listed)
        kr = {"DAMA_GARA_DIVISA": "1", "DAMA_GARA_ELENCO": str(order), "DAMA_GARA_KR": "1", "DAMA_GARA_RIESAME": "20"}
        dest = run(solver, verify, tmp, name, rows, "NON_PERDE", kr, threads=8)
        assert not [l for l in (dest / "parallel.tsv").read_text().splitlines() if l.startswith("line\t")], name
        trace = [l.split("\t") for l in (tmp / (name + ".trace")).read_text().splitlines()]
        kids = [l for l in trace if l[0] == "children"][0][1:]
        row = [l for l in trace if l[0] == "row"][-1]
        assert kids[int(row[6])] == "m", (kids, row)              # the root closed on m
        if name == "kr1_reopens":
            assert row[7 + 14 + kids.index("o")][0] in "CI", row  # the listed o refuted: the root opened, no line
        heads = [l for l in trace if l[0] == "watch_nodes"]
        assert heads and heads[-1][2] == "m", (name, heads)    # (a sample may fall before or after o's refutation)
        m = heads[-1]
        assert m[3:] == ["n0", "Y", "r1", "r2", "r3"], m
        last = [l for l in trace if l[0] == "watch"][-1]
        assert len(last) == 7 + 3, last                        # watch t chosen n0 live l1 l2, then one field per r_i
        assert last[3].startswith("P/"), last                  # n0 proved (archive)
        assert last[5] == "3/3/0/0/0/0", last                  # r1..r3 proved
        assert last[6].split("/")[0] == "6", last              # six level-2 nodes
        for f in last[7:]:
            k, pn, dn, n, p, r, i, a, none = f.split("/")
            assert k == "P" and n == "2" and int(p) >= 1, last  # each r_i proved, by one of its two moves
        print(name, "watch", last[3:7], flush=True)
    # A trace that cannot be written (full device, missing folder) ends the trace, never the search.
    graph = tmp / "kr1_watch.txt"
    order.write_text("m\n")
    for where in ("/dev/full", str(tmp / "missing" / "trace.tsv")):
        dest = tmp / ("broken" + str(len(where)))
        e = dict(os.environ, DAMA_GARA_TRACCIA=where, DAMA_GARA_PASSO="0.1", DAMA_GARA_DIVISA="1",
                 DAMA_GARA_ELENCO=str(order), DAMA_GARA_KR="1", DAMA_GARA_RIESAME="20")
        r = subprocess.run([solver, "risolvi", "--threads", "8", "--grafo", graph, "--radice", "root", "--obiettivo", "W",
                            "--modo", "certo", "--max-espansioni", "200000", "--mib-tabella", "1", "--mib-archivio", "16",
                            "--uscita", dest], capture_output=True, text=True, timeout=120, env=e)
        assert r.returncode == 0 and r.stdout.startswith("NON_PERDE"), (where, r.returncode, r.stdout, r.stderr)
        print("trace to", where, "->", r.stdout.split()[0], flush=True)


if __name__ == "__main__":
    main()
