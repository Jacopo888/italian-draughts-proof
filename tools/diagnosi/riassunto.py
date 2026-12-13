"""Tables of docs/worklog/LAST_EXIT_DIAGNOSIS.md from the digests of tools/diagnosi/digest.py.

python3 tools/diagnosi/riassunto.py <statistiche dir or -> <digest.json>...
Prints, per attempt: time accounting of the threads, rate and repeat share over time, expansions by root move and
line, cancelled work, piece counts, the most re-expanded sampled positions, the biggest tasks.
"""
import json
import sys
from collections import Counter

P = 256  # sample_period (checked against the trace)


def physical(workers):
    out, seen = [], set()
    for w in workers:
        if w["index"] in seen:
            break
        seen.add(w["index"])
        out.append(w)
    return out, workers[len(out):]


def acct(d):
    wall = int(d["head"]["team_ns"][0])
    phys, relief = physical(d["workers"])
    rel_cpu = Counter()
    for r in relief:
        rel_cpu[r["index"]] += r["cpu_ns"]
    n = len(phys)
    cpu = sum(w["cpu_ns"] for w in phys) + sum(rel_cpu.values())
    claim = sum(w.get("claim_sleep_ns", 0) for w in phys)
    noin = sum(w.get("no_inbox_ns", 0) for w in phys)
    lock = {}
    for kind in ("table_lock", "scheduler_lock"):
        est = 0
        for w in phys + relief:
            c, s, b, ns = w.get(kind, [0, 0, 0, 0])
            est += ns * (c / s) if s else 0
        lock[kind] = est
    print(f"  threads {n} (+{len(relief)} relief contexts), team wall {wall / 1e9:.0f} s, thread-time {n * wall / 1e9:.0f} s")
    tot = n * wall
    # The sample's CPU column is not exclusive: a parked expansion's meter also runs while the thread executes
    # relief tasks in await_owner (sums exceed the threads' CPU), so it is not used as a share here.
    print(f"  CPU in tasks (incl. relief) {cpu / tot:.1%}")
    print(f"  claim sleep {claim / tot:.2%}  empty-inbox wait {noin / tot:.2%}  table-lock wait (est) "
          f"{lock['table_lock'] / tot:.2%}  scheduler-lock wait (est) {lock['scheduler_lock'] / tot:.2%}")
    print(f"  unaccounted (off-CPU, not in the above) {(tot - cpu - claim - noin) / tot:.2%}")
    print("  per thread: idx esp(G) cpu_s relief_cpu_s claim_s noinbox_s samples_last_t max_depth max_gen completed donations")
    for w in phys:
        print(f"    {w['index']:2d} {w['esp'] / 1e9:6.3f} {w['cpu_ns'] / 1e9:7.0f} {rel_cpu[w['index']] / 1e9:6.0f} "
              f"{w.get('claim_sleep_ns', 0) / 1e9:6.0f} {w.get('no_inbox_ns', 0) / 1e9:6.0f} "
              f"{(w['tmax'] or 0):6.0f} {w['max_depth']:5d} {w['max_generation']:3d} {w['completed']:6d} {w['donations']:6d}")
    relief_esp = sum(r["esp"] for r in relief)
    print(f"  relief contexts: {relief_esp / 1e9:.3f} G expansions, cpu {sum(rel_cpu.values()) / 1e9:.0f} s")


def series(d):
    s = d["series"]
    b = d["bin_s"]
    print("  t_s  rate(M/s)  sample_cpu_us  repeat%(subset)  mean_pieces  <=10pc%  kings/pos  top classes")
    step = max(1, len(s) // 16)
    for i in range(0, len(s), step):
        chunk = s[i:i + step]
        n = sum(r.get("n", 0) for r in chunk)
        if not n:
            continue
        cpu = sum(r.get("cpu", 0) for r in chunk)
        sub = sum(r.get("sub", 0) for r in chunk)
        rep = sum(r.get("rep", 0) for r in chunk)
        pc = sum(r.get("pc", 0) for r in chunk)
        k = sum(r.get("k", 0) for r in chunk)
        le = sum(r.get("le10", 0) for r in chunk)
        cls = Counter()
        for r in chunk:
            for key, v in r.items():
                if key.startswith("c:"):
                    cls[key[2:]] += v
        top = " ".join(f"{c}={v / n:.0%}" for c, v in cls.most_common(3))
        born = sum(v for r in chunk for key, v in r.items() if key.startswith("t:"))
        top += f"  tasks_born={born}" if born else ""
        print(f"  {chunk[0]['t']:5.0f} {n * P / (len(chunk) * b) / 1e6:8.2f} {cpu / n / 1e3:9.2f} "
              f"{(rep / sub if sub else 0):10.1%} {pc / n:10.1f} {le / n:8.1%} {k / n:8.2f}  {top}")


def main():
    for path in sys.argv[1:]:
        d = json.load(open(path))
        print(f"== {path}")
        assert d["head"]["sample_period"][0] == str(P)
        print(f"  root {d['root']}")
        for c, v in sorted(d["children"].items(), key=lambda x: x[1]["rank"]):
            print(f"    KR{v['rank']} {c.split(':')[2]} pn {v['pn']} dn {v['dn']} leader-esp {v['espansioni']} visits {v['visite']}")
        print(f"  samples {d['samples']} (x{P} = {d['samples'] * P / 1e9:.2f} G)")
        for k, l in sorted(d["lines"].items(), key=lambda x: int(x[0])):
            print(f"  line {k} KR{l['rank']}{'(inferred)' if l['move_inferred'] else ''} {l['child'].split(':')[2]} "
                  f"tickets {int(l['started']) / 1e9:.3f}-{int(l['ended']) / 1e9:.3f} G {l['end']}")
        acct(d)
        n = d["samples"]
        print("  expansions by class (share, G est., repeat% in subset, tasks):")
        for c, v in sorted(d["n_by_cls"].items(), key=lambda x: -x[1]):
            sub = d["sub_by_cls"].get(c, 0)
            rep = d["rep_by_cls"].get(c, 0)
            print(f"    {c:10s} {v / n:6.1%} {v * P / 1e9:7.2f} G  "
                  f"repeat {(rep / sub if sub else 0):6.1%}  tasks {d['tasks_by_cls'].get(c, 0)}")
        print(f"  cancelled tasks {d['cancelled_ids']}: {d['cancelled_samples'] / n:.1%} of expansions; by class "
              + " ".join(f"{c}={v / n:.1%}" for c, v in sorted(d["cancelled_by_cls"].items(), key=lambda x: -x[1])))
        mult = {int(k): v for k, v in d["sub_mult"].items()}
        tot_exp = sum(k * v for k, v in mult.items())
        dist = sum(mult.values())
        hist = Counter()
        for k, v in mult.items():
            b = 1 if k == 1 else 2 if k == 2 else 4 if k <= 4 else 16 if k <= 16 else 64 if k <= 64 else 256 if k <= 256 else 10**9
            hist[b] += k * v
        print(f"  subset 1/{d['sub']}: {dist} distinct, {tot_exp} expansions, mean {tot_exp / dist:.2f} per position; "
              "share of expansions on positions expanded n times: "
              + " ".join(f"<={b if b < 10**9 else 'inf'}:{v / tot_exp:.1%}" for b, v in sorted(hist.items())))
        pcs = {int(k): v for k, v in d["pieces"].items()}
        if "sides" in d:
            sd = sorted(d["sides"].items(), key=lambda x: -x[1])[:8]
            print("  men+kings White/Black: " + " ".join(f"{k}:{v / n:.1%}" for k, v in sd))
            kd = sorted(d["king_sides"].items(), key=lambda x: -x[1])[:8]
            print("  kings White/Black: " + " ".join(f"{k}:{v / n:.1%}" for k, v in kd))
        print("  pieces: " + " ".join(f"{k}:{v / n:.1%}" for k, v in sorted(pcs.items()) if v / n >= 0.005))
        ks = {int(k): v for k, v in d["kings"].items()}
        print("  kings:  " + " ".join(f"{k}:{v / n:.1%}" for k, v in sorted(ks.items()) if v / n >= 0.005))
        print("  hottest sampled positions (expansions in this trace, class of the last task):")
        for h in d["hot"][:12]:
            print(f"    {h['n']:7d} {h['cls']:9s} {h['pos']}")
        print("  biggest tasks: id samples(share) first_s last_s cancelled class edges")
        for t in d["top_tasks"][:12]:
            print(f"    {t['id']:>6s} {t['samples'] / n:6.1%} {t['t_first']:6.0f} {t['t_last']:6.0f} {int(t['cancelled'])} "
                  f"{t.get('cls', '?'):9s} {t.get('edges', '-')}")
        dead = dead_lines(d)
        print(f"  expansions in tasks of root lines after the line ended disproved (sampled bins after the bin where "
              f"cumulative sampled expansions pass the line's end ticket): {dead:.1%}")
        series(d)
        ROWS.append(row(d, path, dead))
    print("== one row per attempt: G, median rate M/s, repeat% first/last tenth, mean exp per position (subset), "
          "kings/pos, kingless%, cancelled%, dead-line%, leader own expansions until s / team s")
    for r in ROWS:
        print("  " + " ".join(str(x) for x in r))


ROWS = []


def dead_lines(d):
    """Share of all sampled expansions done by tasks of a root line (first edge = the root edge to the line's child)
    after that line ended disproved. Ticket -> time through cumulative sampled expansions (x sample_period)."""
    s = d["series"]
    cum, at = 0, []
    for r in s:
        cum += r.get("n", 0) * P
        at.append(cum)
    dead = 0
    for k, l in d["lines"].items():
        if l["end"] != "disproved" or l["child"] not in d["children"]:  # root lines only, not second-level ones
            continue
        end = int(l["ended"])
        first = next((i for i, c in enumerate(at) if c >= end), len(at))
        for r in s[first + 1:]:
            for key, v in r.items():
                if key.startswith(f"c:line{k}:"):
                    dead += v
    return dead / d["samples"]


def row(d, path, dead):
    import statistics
    s = d["series"]
    b = d["bin_s"]
    rates = [r["n"] * P / b / 1e6 for r in s[1:-1]] or [0]
    tenth = max(1, len(s) // 10)
    def rep(chunk):
        sub = sum(r.get("sub", 0) for r in chunk)
        return sum(r.get("rep", 0) for r in chunk) / sub if sub else 0
    mult = {int(k): v for k, v in d["sub_mult"].items()}
    n = d["samples"]
    ks = {int(k): v for k, v in d["kings"].items()}
    lead = d["workers"][0]
    wall = int(d["head"]["team_ns"][0]) / 1e9
    name = path.replace("\\", "/").split("/")[-1].split(".")[0]
    return [name, f"{n * P / 1e9:.2f}", f"{statistics.median(rates):.2f}", f"{rep(s[:tenth]):.0%}/{rep(s[-tenth:]):.0%}",
            f"{sum(k * v for k, v in mult.items()) / sum(mult.values()):.2f}",
            f"{sum(k * v for k, v in ks.items()) / n:.2f}", f"{ks.get(0, 0) / n:.0%}",
            f"{d['cancelled_samples'] / n:.1%}", f"{dead:.1%}", f"{lead['tmax'] or 0:.0f}/{wall:.0f}"]


main()
