"""Profile-ready benchmark: the fixed list tests/benchmark_posizioni.txt, run serially,
one `dama_solver risolvi` process per position (fresh session), fixed expansion
budgets, reference configuration otherwise. Prints one line per position:
expansions, seconds of search, expansions/s, and the main counters; then totals.
The kingsrow2 lines need DAMA_EGDB_DIR (otherwise they are listed as SALTATO).

  python3 -I -B solver/tests/benchmark.py --solver ~/dama-build/solver/dama_solver [--tsv out.tsv] [--prefisso "perf record -g --"]
"""

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ["espansioni", "riespansioni", "attivazioni", "iterazioni_mid", "classificazioni", "letture_database",
        "condizionali_scartati", "stalli", "chiusure", "profondita_max", "tt_sostituzioni_aperte", "archivio_np",
        "archivio_pe", "tempo_ricerca", "tempo_chiusure", "tempo_estrazione", "tempo_totale", "memoria_picco_rss"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", required=True)
    ap.add_argument("--lista", default=os.path.join(HERE, "benchmark_posizioni.txt"))
    ap.add_argument("--tsv")
    ap.add_argument("--prefisso", default="", help="command prefix, e.g. a profiler")
    a = ap.parse_args()
    db = os.environ.get("DAMA_EGDB_DIR")
    rows = []
    hdr = ["id", "esito", "espansioni", "secondi_ricerca", "espansioni_al_s"] + KEYS
    print("\t".join(hdr))
    for line in open(a.lista):
        t = line.split("#")[0].split()
        if not t:
            continue
        pid, fen, goal, mode, dbk, abl, budget = t
        if dbk == "kingsrow2" and not db:
            print("%s\tSALTATO (DAMA_EGDB_DIR non impostata)" % pid)
            continue
        out = tempfile.mkdtemp(prefix="bench_")
        cmd = shlex.split(a.prefisso) + [a.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode,
                                         "--max-espansioni", budget, "--uscita", out]
        if dbk == "kingsrow2":
            cmd += ["--db", "kingsrow2", db, "--ablazione", abl]
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        st = {}
        try:
            for l in open(os.path.join(out, "statistiche.txt")):
                kv = l.split()
                if len(kv) == 2:
                    st[kv[0]] = kv[1]
        except OSError:
            print("%s\tERRORE rc=%d %s" % (pid, p.returncode, p.stderr.decode()[:200]))
            continue
        finally:
            shutil.rmtree(out, ignore_errors=True)
        esito = p.stdout.decode().split()[0] if p.stdout else "?"
        exp = int(st["espansioni"])
        sec = int(st["tempo_ricerca"]) / 1e6
        r = [pid, esito, str(exp), "%.3f" % sec, "%.0f" % (exp / sec if sec > 0 else 0)] + [st.get(k, "-") for k in KEYS]
        rows.append(r)
        print("\t".join(r), flush=True)
    te = sum(int(r[2]) for r in rows)
    ts = sum(float(r[3]) for r in rows)
    print("TOTALE\t-\t%d\t%.3f\t%.0f" % (te, ts, te / ts if ts else 0))
    if a.tsv:
        with open(a.tsv, "w") as f:
            f.write("\t".join(hdr) + "\n" + "\n".join("\t".join(r) for r in rows) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
