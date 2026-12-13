"""Regression test of the optimisation work (docs/worklog/SOLVER_OPTIMISATION.md):
the 14 jobs of tests/benchmark_posizioni.txt must give, counter by counter, the
statistics of the baseline solver (git b9b90db), stored in
tests/benchmark_contatori_attesi.txt. Every counter except times and memory is
compared; so are the SHA-256 of the certificate without its `generatore` line
(the hash of the executable, different for every build) and of figli.txt: same
expansions, in the same order, same certificate byte for byte. The certificate
of every job is also checked by `dama_verify cert`.

The kingsrow2 jobs need DAMA_EGDB_DIR; without it they are skipped (and the test
exits 77 = skipped only if nothing at all could run).
To regenerate the reference (only from the baseline build!):
  python3 -I -B solver/tests/test_contatori_benchmark.py --solver <base>/dama_solver --verify X --root . --genera
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, verify_cmd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
A = parse_args(lambda ap: ap.add_argument("--genera", action="store_true"))
R = Report("contatori_benchmark")
REF = os.path.join(HERE, "benchmark_contatori_attesi.txt")


def volatile(k):
    # certificato_impronta covers the `generatore` line (hash of the executable):
    # replaced by certificato_sha256_senza_generatore below.
    return k.startswith("tempo_") or k.startswith("memoria_") or k in (
        "tt_byte", "database_indice_byte", "impronta", "certificato_impronta")


def jobs():
    for line in open(os.path.join(HERE, "benchmark_posizioni.txt")):
        t = line.split("#")[0].split()
        if t:
            yield t


def main():
    db = os.environ.get("DAMA_EGDB_DIR")
    expected = {}
    if not A.genera:
        for line in open(REF):
            t = line.split()
            if len(t) == 3 and not line.startswith("#"):
                expected.setdefault(t[0], {})[t[1]] = t[2]
    out_lines = []
    ran = 0
    for pid, fen, goal, mode, dbk, abl, budget in jobs():
        if dbk == "kingsrow2" and not db:
            print("SALTATO %s (DAMA_EGDB_DIR non impostata)" % pid)
            continue
        with Workdir("contatori") as w:
            out = os.path.join(w, "o")
            cmd = [A.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode, "--max-espansioni", budget,
                   "--uscita", out]
            if dbk == "kingsrow2":
                cmd += ["--db", "kingsrow2", db, "--ablazione", abl]
            rc, so, se = run(cmd)
            st = {}
            try:
                for l in open(os.path.join(out, "statistiche.txt")):
                    kv = l.split()
                    if len(kv) == 2 and not volatile(kv[0]):
                        st[kv[0]] = kv[1]
            except OSError:
                R.error("%s: statistiche.txt mancante (rc %d) %s" % (pid, rc, se[:200]))
                continue
            tok = so.split()
            st["esito"] = tok[0] if tok else "?"
            # The certificate names the generator executable by its SHA-256
            # (`generatore` line), which differs between builds by definition:
            # everything else must be identical, byte for byte.
            if len(tok) >= 2 and tok[0] in ("NON_PERDE", "PERDE") and tok[1] != "-":
                with open(os.path.join(out, tok[1]), "rb") as f:
                    body = f.read()
                if tok[1].endswith(".txt"):
                    body = b"\n".join(l for l in body.split(b"\n") if not l.startswith(b"generatore "))
                    st["certificato_sha256_senza_generatore"] = hashlib.sha256(body).hexdigest()
                else:
                    st["certificato_sha256_senza_generatore"] = "binario_non_confrontato"
            with open(os.path.join(out, "figli.txt"), "rb") as f:
                st["figli_sha256"] = hashlib.sha256(f.read()).hexdigest()
            if len(tok) >= 2 and tok[0] in ("NON_PERDE", "PERDE") and tok[1] != "-":
                vcmd = verify_cmd(A.verify, tok[0], goal, fen, os.path.join(out, tok[1]),
                                  db=("kingsrow2", db) if dbk == "kingsrow2" else None)
                vrc, vso, vse = run(vcmd)
                if vrc != 0:
                    R.error("%s: dama_verify cert rifiuta (%s)" % (pid, (vso + vse).strip()[:200]))
                else:
                    R.count("certificati accettati da dama_verify")
            ran += 1
            if A.genera:
                for k in st:
                    out_lines.append("%s %s %s" % (pid, k, st[k]))
                continue
            exp = expected.get(pid)
            if exp is None:
                R.error("%s: assente dal riferimento" % pid)
                continue
            diffs = [k for k in sorted(set(exp) | set(st)) if exp.get(k) != st.get(k)]
            if diffs:
                R.error("%s: contatori diversi dal riferimento: %s" % (
                    pid, ", ".join("%s %s!=%s" % (k, st.get(k), exp.get(k)) for k in diffs[:8])))
            else:
                R.count("lavori con contatori uguali al riferimento")
            print("%s %s espansioni %s: %s" % (pid, st["esito"], st.get("espansioni"), "uguali" if not diffs else "DIVERSI"),
                  flush=True)
    if A.genera:
        with open(REF, "w", newline="\n") as f:
            f.write("# Counters of the 14 benchmark jobs, baseline solver git b9b90db (test_contatori_benchmark.py).\n")
            f.write("# <id> <counter> <value>; times and memory excluded.\n")
            f.write("\n".join(out_lines) + "\n")
        print("scritto %s (%d lavori)" % (REF, ran))
        return 1 if R.fail else 0
    if ran == 0:
        return 77
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
