#!/usr/bin/env python3
"""A silent or malformed service must not block the manager's event loop."""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.environ.get("DAMA_REVISIONE_MANAGER", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def servizio(modo):
    print("pronto 1", flush=True)
    if modo == "non_legge":
        signal.pause()
        return
    for line in sys.stdin:
        fields = line.split("\t")
        tag = fields[1]
        if modo == "malformato":
            print("fine %s garbage 0 0 0 0" % tag, flush=True)
        elif modo == "risposta_persa":
            pid = os.fork()
            if pid == 0:
                os._exit(0)
            print("avviato %s %s" % (tag, pid), flush=True)
            os.waitpid(pid, 0)
        elif modo == "riga_enorme":
            sys.stdout.write("x" * (2 << 20))
            sys.stdout.flush()
        elif modo == "nessun_avvio":
            pass
        elif modo == "stdout_chiuso":
            os.close(sys.stdout.fileno())
            signal.pause()


def probe(modo, cartella):
    from gestore.esecutore import EsecutoreServizio
    helper = os.path.join(cartella, "fake_service.py")
    shutil.copyfile(__file__, helper)
    os.chmod(helper, 0o700)
    e = EsecutoreServizio(helper, [modo], cartella)
    e.tempo_protocollo = 0.2
    try:
        args = [helper, "risolvi"]
        if modo == "non_legge":
            args += ["--padding", "a" * (256 << 10)]
        h = e.avvia(args, cartella, cartella)
        if modo == "non_legge":
            return 0  # queuing a request must not wait for the peer to read it
        end = time.monotonic() + 2
        while time.monotonic() < end:
            f = e.controlla(h)
            if f is not None:
                if modo == "stdout_chiuso" and e.p.poll() is None:
                    return 1
                return 0 if f.codice is None else 1
            e.attendi(0.01)
        return 1
    finally:
        if e.p is not None:
            e.p.kill()
        e._chiudi_servizio()


class Protocollo(unittest.TestCase):
    def test_service_faults(self):
        base = os.environ.get("DAMA_GESTORE_TMP")
        if base:
            os.makedirs(base, exist_ok=True)
        for modo in ("non_legge", "malformato", "risposta_persa", "riga_enorme", "nessun_avvio", "stdout_chiuso"):
            with self.subTest(modo=modo), tempfile.TemporaryDirectory(dir=base) as d:
                try:
                    p = subprocess.run([sys.executable, "-I", "-B", __file__, "--probe", modo, d],
                                       capture_output=True, text=True, timeout=4)
                    self.assertEqual(p.returncode, 0, p.stderr[-1000:])
                except subprocess.TimeoutExpired:
                    self.fail("the service blocked the manager: " + modo)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "servizio":
        servizio(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "--probe":
        sys.exit(probe(sys.argv[2], sys.argv[3]))
    else:
        unittest.main()
