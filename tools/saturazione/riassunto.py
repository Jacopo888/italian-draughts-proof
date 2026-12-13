"""Reader and summary of saturazione.tsv (the saturation registry, docs/worklog/TABLE_SATURATION.md).

usage: riassunto.py FILE [FILE ...]      one line per run (and per 0.5 G stretch with --tratti)

Shares are of the sampled expansions:
  redo   expansions of a key expanded before whose table entry had been evicted while open (or whose last
         write-back found the slot gone): the work redone because of an eviction;
  kept   re-expansions with the entry still in the table; first: never expanded before; other: the rest.
"""
import sys


def read(path):
    s = {"total": {}, "bins": {}, "hist": {}, "redo_per_key": {}, "top": []}
    cols = None
    for line in open(path):
        w = line.rstrip("\n").split("\t")
        if w[0] in ("bits", "width", "keys"):
            s[w[0]] = int(w[1])
        elif w[0] == "total":
            s["total"][w[1]] = int(w[2])
        elif w[0] == "columns":
            cols = w[2:]
        elif w[0] == "bin":
            s["bins"][int(w[1])] = dict(zip(cols, map(int, w[2:])))
        elif w[0] == "lost_work_log2":
            s["hist"][int(w[1])] = int(w[2])
        elif w[0] == "redo_per_key":
            s["redo_per_key"][int(w[1])] = tuple(map(int, w[2:]))
        elif w[0] == "top":
            s["top"].append(w[1:])
    s["cols"] = cols
    s["sum"] = {c: sum(b[c] for b in s["bins"].values()) for c in cols}
    return s


def shares(c):
    e = max(1, c["exp"])
    return dict(exp=c["exp"], first=c["first"] / e, kept=c["kept"] / e, redo=c["redo_evict"] / e,
                other=c["redo_other"] / e, evict_per_exp=c["evict_open_exp"] / e,
                lost_per_evict=c["lost_work"] / max(1, c["evict_open_exp"]),
                active_share=c["evict_active"] / max(1, c["evict_open_exp"]),
                exit_lost=c["exit_lost"] / e, proved=c["proved"] / e)


def median_log2(hist):
    n = sum(hist.values())
    acc = 0
    for k in sorted(hist):
        acc += hist[k]
        if 2 * acc >= n:
            return k
    return None


def main():
    tratti = "--tratti" in sys.argv
    for path in [a for a in sys.argv[1:] if not a.startswith("--")]:
        s = read(path)
        sh = shares(s["sum"])
        rk = s["redo_per_key"]
        redone_keys = sum(v[0] for k, v in rk.items() if k > 0)
        print(f"{path}: sampled exp {sh['exp']} (bits {s['bits']}, keys {s.get('keys')}), first {sh['first']:.3f} "
              f"kept {sh['kept']:.3f} REDO {sh['redo']:.3f} other {sh['other']:.3f}; open evictions of expanded keys "
              f"{sh['evict_per_exp']:.2f}/exp, stored work at eviction mean {sh['lost_per_evict']:.1f} median 2^"
              f"{median_log2(s['hist'])}; keys redone {redone_keys} of {s.get('keys')}")
        if tratti:
            for i in sorted(s["bins"]):
                b = shares(s["bins"][i])
                print(f"   {i * s['width'] / 1e9:4.1f} G: exp {b['exp']:8d} first {b['first']:.3f} kept {b['kept']:.3f} "
                      f"redo {b['redo']:.3f} other {b['other']:.3f} evict/exp {b['evict_per_exp']:.2f} "
                      f"lost/evict {b['lost_per_evict']:.1f} active {b['active_share']:.3f}")


if __name__ == "__main__":
    main()
