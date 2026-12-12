"""Adversarial input and continuation identity, third worker review."""
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run

A = parse_args()
R = Report("tabella_review")
LAB = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete"]


def archive(path, records=(), hints=()):
    with open(path, "wb") as f:
        f.write(b"ARCHPUNTA1\n\0" + struct.pack("<QQ", len(records), len(hints)))
        for k, choice, witness in records:
            f.write(k + bytes([choice]) + witness)
        for k in hints:
            f.write(k)


def main():
    from test_continuazione import Server, wait_for
    with Workdir("tab_review") as w:
        n = 0

        def job(extra, expected=2):
            nonlocal n
            n += 1
            try:
                rc, _, err = run([A.solver, "risolvi", "--fen", "W:W21,22:B10", "--obiettivo", "W",
                                  "--max-espansioni", "10", "--uscita", os.path.join(w, "o%d" % n)] + LAB + extra,
                                 timeout=5)
            except subprocess.TimeoutExpired:
                R.error("lettura bloccata: %s" % extra)
                return
            if rc == expected:
                R.count("input rifiutati")
            else:
                R.error("rc=%d atteso=%d: %s %s" % (rc, expected, extra, err[-150:]))

        for tau in ("9223372036854775808/1", "18446744073709551615/1", "1/18446744073709551615"):
            job(["--lab2-tau", tau])
        p = os.path.join(w, "a.bin")
        key = bytes([0]) + struct.pack(">III", 1 << 20, 1 << 9, 0)
        archive(p, [(key, 0, bytes(13))])
        job(["--archivio-leggi", p, "--mib-archivio", "0"])
        for b in (b"", b"ARCHPUNTA1\n", b"ARCHPUNTA1\n\0" + b"\xff" * 16):
            open(p, "wb").write(b)
            job(["--archivio-leggi", p])
        # Invalid key / choice bytes must fail before reaching the instance.
        for bad in (bytes([2]) + key[1:], bytes([0]) + struct.pack(">III", 1, 1, 0),
                    bytes([0]) + struct.pack(">III", 1, 0, 2)):
            archive(p, [(bad, 1, key)])
            job(["--archivio-leggi", p])
        archive(p, [(key, 2, key)])
        job(["--archivio-leggi", p])
        with open(p, "wb") as f:
            f.truncate(1 << 20)  # sparse, larger than the admissible input at 1 MiB of archive RAM
        job(["--archivio-leggi", p, "--mib-archivio", "1"])
        fifo = os.path.join(w, "fifo")
        os.mkfifo(fifo)
        job(["--archivio-leggi", fifo])
        # Same basename, different bytes. A continuation must reject it, even
        # though this graph does not happen to use the inherited hint.
        gp = os.path.join(w, "g.txt")
        open(gp, "w").write("GRAFO 1\nnodo a W -> b c\nnodo b B -> a c\nnodo c W -> d\nnodo d B -> a\nfine\n")
        q = os.path.join(w, "other")
        os.mkdir(q)
        q = os.path.join(q, "a.bin")
        archive(p)
        archive(q, hints=[bytes(13)])
        # A forged, structurally valid closed record is still untrusted: it
        # must go through certificate self-check, never become an accepted fact.
        evil = os.path.join(w, "evil.bin")
        archive(evil, [(bytes(13), 1, bytes(13))])
        rc, _, _ = run([A.solver, "risolvi", "--grafo", gp, "--radice", "a", "--obiettivo", "W",
                        "--max-espansioni", "1", "--archivio-leggi", evil, "--uscita", os.path.join(w, "evil")], timeout=20)
        if rc == 3 and "autoverifica_fallita" in open(os.path.join(w, "evil", "esito.txt")).read():
            R.count("archivio falso rifiutato dall'autoverifica")
        else:
            R.error("archivio falso non passa dall'autoverifica: rc=%d" % rc)
        base = ["--radice", "a", "--obiettivo", "W", "--voci-tabella", "64", "--resoconto", "leggero"]
        for changed in (q, p):
            archive(p)
            s = Server(["--grafo", gp])
            try:
                out = os.path.join(w, "s%d" % n)
                n += 1
                s.send("sessione", "s", out + ".so", out + ".se", *base, "--archivio-leggi", p,
                       "--max-espansioni", "1", "--uscita", out)
                wait_for(s, ("avviato",), "s")
                wait_for(s, ("sospeso",), "s")
                if changed == p:
                    archive(p, hints=[bytes(13)])
                s.send("continua", "c", "s", out + "2.so", out + "2.se", *base, "--archivio-leggi", changed,
                       "--max-espansioni", "2", "--uscita", out + "2")
                reply = wait_for(s, ("rifiutato", "sospeso", "fine"), "c")
                if reply and reply[0] == "rifiutato":
                    R.count("archivi diversi rifiutati alla continuazione")
                else:
                    R.error("archivio diverso accettato: %s" % reply)
            finally:
                s.close()
        # Imported hints consume the same archive limit during a discharge.
        # The two-node component must be refused before USCITA removes PEND.
        gp = os.path.join(w, "room.txt")
        limit = (1 << 20) // 96
        open(gp, "w").write("GRAFO 1\nnodo a W -> b\nnodo b B -> a\n" +
                            "".join("nodo h%d W ->\n" % i for i in range(limit)) + "fine\n")
        archive(p, hints=[bytes([0]) + struct.pack(">III", i + 2, 0, 0) for i in range(limit - 1)])
        dest = os.path.join(w, "room")
        rc, _, _ = run([A.solver, "risolvi", "--grafo", gp, "--radice", "a", "--obiettivo", "W",
                        "--max-espansioni", "1000", "--archivio-leggi", p, "--mib-archivio", "1",
                        "--chiusura-finale", "no", "--controlli-interni", "--uscita", dest], timeout=20)
        if rc == 4 and "archivio_pieno" in open(os.path.join(dest, "esito.txt")).read():
            R.count("limite cumulativo degli indizi rispettato prima dello scarico")
        else:
            R.error("scarico oltre il limite degli indizi: rc=%d" % rc)
        # Every new search option has content identity; report destinations may change.
        model = os.path.join(w, "model")
        open(model, "w").write("LAB2-MODELLO 1\nbias 1 p 1\nfine\n")
        fen = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
        for index, (before, after) in enumerate((
                ([], ["--lab-pezzi", "3/2"]),
                ([], ["--lab-pezzi-dn", "3/2"]),
                (["--lab-pezzi", "3/2"], ["--lab-pezzi", "3/2", "--lab-pezzi-soglia", "8"]),
                ([], ["--tabella-crescente", "1"]),
                (["--lab2-modello", model], ["--lab2-modello", model, "--lab2-tau", "3/8"]))):
            s = Server([])
            base = ["--fen", fen, "--obiettivo", "W", "--mib-tabella", "16", "--espansioni-tabella", "10",
                    "--resoconto", "leggero"] + LAB
            out = os.path.join(w, "identity%d" % index)
            try:
                s.send("sessione", "s", out + ".so", out + ".se", *base, *before, "--max-espansioni", "1", "--uscita", out)
                wait_for(s, ("avviato",), "s")
                wait_for(s, ("sospeso",), "s")
                s.send("continua", "c", "s", out + "2.so", out + "2.se", *base, *after, "--max-espansioni", "2", "--uscita", out + "2")
                reply = wait_for(s, ("rifiutato", "sospeso", "fine"), "c")
                R.count("opzioni di ricerca diverse rifiutate") if reply and reply[0] == "rifiutato" else R.error("opzioni diverse accettate: %s" % after)
            finally:
                s.close()
        first_dump, next_dump, fresh_dump = (os.path.join(w, x + ".dump") for x in ("first", "next", "fresh"))
        base = ["--fen", fen, "--obiettivo", "W", "--mib-tabella", "16", "--espansioni-tabella", "10"] + LAB
        s = Server([])
        out = os.path.join(w, "dump_session")
        try:
            s.send("sessione", "s", out + ".so", out + ".se", *base, "--max-espansioni", "1", "--uscita", out,
                   "--resoconto", "leggero", "--lab2-dump", first_dump)
            wait_for(s, ("avviato",), "s")
            wait_for(s, ("sospeso",), "s")
            s.send("continua", "c", "s", out + "2.so", out + "2.se", *base, "--max-espansioni", "2", "--uscita", out + "2",
                   "--resoconto", "finale", "--lab2-dump", next_dump, "--lab2-dump-gruppi", "7")
            wait_for(s, ("fine",), "c")
            rc, _, _ = run([A.solver, "risolvi"] + base + ["--max-espansioni", "2", "--uscita", out + "_fresh",
                              "--resoconto", "finale", "--lab2-dump", fresh_dump, "--lab2-dump-gruppi", "7"], timeout=20)
            if rc in (0, 4) and os.path.isfile(next_dump) and not os.path.exists(first_dump) and \
                    open(next_dump, "rb").read() == open(fresh_dump, "rb").read():
                R.count("destinazione e campione del dump aggiornati, byte identici da capo")
            else:
                R.error("destinazione/campione del dump della continuazione diversi dal lavoro da capo")
        finally:
            s.close()
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
