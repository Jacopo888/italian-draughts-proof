#!/usr/bin/env python3
"""Small hand-made certificates for sc5 with the local 2-8 database (audit 5).

usage: local_tests.py <sc5> <REGOLE.md> <db dir> <db manifest hex> <work dir>
Each case: package folder with text (and binary, via binedit.py) certificates named by digest; prints
case, expected, sc5 verdict and error codes.
"""
import hashlib
import os
import shutil
import subprocess
import sys

sc5, rules, db, dbh, work = sys.argv[1:6]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import binedit  # noqa: E402

RUL = "8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f"
ROOT = "W:WK14:B13"


def text(body, root=ROOT, refs="", tipo="NON_PERDE", goal="W", database=None):
    database = database or f"kingsrow2 {dbh}"
    return (f"CERTIFICATO 1\nistanza dama\ntipo {tipo}\nobiettivo {goal}\nradice {root}\nregole {RUL}\n"
            f"database {database}\n{refs}{body}fine\n")


def save(d, txt):
    n = hashlib.sha256(txt.encode()).hexdigest()
    open(os.path.join(d, n + ".txt"), "w").write(txt)
    return n + ".txt"


def run(name, expect, files, principal, req=("NON_PERDE", "W", ROOT)):
    d = os.path.join(work, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    pname = None
    for i, f in enumerate(files):
        n = f(d) if callable(f) else save(d, f)
        if i == principal:
            pname = n
    out = subprocess.run([sc5, "check", "--rules", rules, "--pkg", d, "--principal", os.path.join(d, pname),
                          "--request", *req, "--db", db, "--maxp", "8", "--threads", "2"],
                         capture_output=True, text=True).stdout
    v = [l for l in out.splitlines() if l.startswith("VERDICT")]
    errs = [l.split()[1] for l in out.splitlines() if l.startswith("ERRORS")]
    got = "OK" if v and "NO_DISAGREEMENT" in v[0] else ",".join(errs)
    status = "PASS" if (got == expect or (expect != "OK" and expect in got.split(","))) else "FAIL"
    print(f"{status} {name}: expected {expect}, got {got}")
    if status == "FAIL":
        print(out)


ok = "scelta W:WK14:B13 B:WK19:B13\nfoglia B:WK19:B13\n"
run("ok_text", "OK", [text(ok)], 0)
run("leaf_capture_other", "E_FOGLIA_FUORI_DOMINIO", [text("scelta W:WK14:B13 B:WK18:B13\nfoglia B:WK18:B13\n")], 0)
run("witness_illegal", "E_TESTIMONE_ILLEGALE", [text("scelta W:WK14:B13 B:WK23:B13\nfoglia B:WK23:B13\n")], 0)
run("witness_not_covered", "E_TESTIMONE_FUORI", [text("scelta W:WK14:B13 B:WK19:B13\n")], 0)
run("tutte_on_choice", "E_TIPO_NODO", [text("tutte W:WK14:B13\n")], 0)
run("root_absent", "E_RADICE_ASSENTE", [text("foglia B:WK19:B13\n")], 0)
# Black to move after 14-19: tutte must cover every Black reply
bl = "scelta W:WK14:B13 B:WK19:B13\ntutte B:WK19:B13\n"
run("tutte_missing", "E_RISPOSTA_MANCANTE", [text(bl)], 0)
# leaf with the claimed side to move and a losing value: W:W30:BK22,K27? use a 3-piece loss for W
run("leaf_false", "E_FOGLIA_FALSA", [text("foglia W:W29:BK1,K2\n", root="W:W29:BK1,K2")], 0,
    req=("NON_PERDE", "W", "W:W29:BK1,K2"))
run("leaf_x_no_moves", "E_X_SENZA_MOSSE", [text("foglia W:W30:BK26,K27\n", root="W:W30:BK26,K27")], 0,
    req=("NON_PERDE", "W", "W:W30:BK26,K27"))
run("leaf_y_no_moves_ok", "OK", [text("foglia W:W30:BK26,K27\n", root="W:W30:BK26,K27", goal="B")], 0,
    req=("NON_PERDE", "B", "W:W30:BK26,K27"))
run("no_db_leaf", "E_FOGLIA_SENZA_DATABASE", [text(ok, database="nessuno")], 0)
run("wrong_goal_request", "E_FORMATO", [text(ok)], 0, req=("NON_PERDE", "B", ROOT))


# composition: principal text -> binary job certificate (made from text by binedit)
def jobbin(d):
    t = os.path.join(d, "_job.txt.src")
    open(t, "w").write(text("foglia B:WK19:B13\n", root="B:WK19:B13"))
    name = subprocess.run([sys.executable, os.path.join(HERE, "binedit.py"), "fromtext", t, d],
                          capture_output=True, text=True).stdout.strip()
    os.remove(t)
    return name


def principal_to(job_root, exit_node, d_body="scelta W:WK14:B13 B:WK19:B13\n"):
    def f(d):
        jn = [x for x in os.listdir(d) if x.endswith(".bin")][0]
        dig = jn[:-4]
        return save(d, text(d_body + f"uscita {exit_node} 1\n",
                            refs=f"rif 1 sha256:{dig} NON_PERDE W {job_root}\n"))
    return f


run("comp_ok", "OK", [jobbin, principal_to("B:WK19:B13", "B:WK19:B13")], 1)
run("comp_exit_not_covered", "E_USCITA_NON_COPERTA",
    [jobbin, principal_to("B:WK19:B13", "B:WK18:B13", "scelta W:WK14:B13 B:WK18:B13\n")], 1)
run("comp_wrong_root", "E_RIF_INCOMPATIBILE", [jobbin, principal_to("B:WK10:B13", "B:WK19:B13")], 1)
run("comp_missing", "E_RIF_MANCANTE",
    [lambda d: save(d, text("scelta W:WK14:B13 B:WK19:B13\nuscita B:WK19:B13 1\n",
                            refs="rif 1 sha256:" + "ab" * 32 + " NON_PERDE W B:WK19:B13\n"))], 0)


# binary mutants of the job certificate: corrupt one byte (checksum), and rename (name != digest)
def corrupt(d):
    n = jobbin(d)
    p = os.path.join(d, n)
    b = bytearray(open(p, "rb").read())
    b[-60] ^= 1  # inside the node block
    open(p, "wb").write(b)
    return n


run("bin_checksum", "E_CHECKSUM", [corrupt], 0, req=("NON_PERDE", "W", "B:WK19:B13"))
