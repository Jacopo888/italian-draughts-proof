"""Crash before publication, exact replay after publication, damaged bundle rejection."""
import os
import math
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        scratch = pilot.directory(root / "scratch")
        job = dict(root="synthetic", goal="W", mode="certo", budget=1, table_budget=1, options=[],
                   db_hash="synthetic", rules="rules")
        def trial():
            return pilot.trial(job, "legacy", 1, sys.executable, sys.executable, "db", root, scratch)
        pid = os.fork()
        if pid == 0:
            with patch.object(pilot.subprocess, "run", side_effect=lambda *a, **kw: os.kill(os.getpid(), signal.SIGKILL)):
                trial()
            os._exit(1)
        assert os.waitpid(pid, 0)[1] == signal.SIGKILL
        lane = root / "legacy"
        assert len(list(lane.glob("*.start"))) == 1 and not (lane / "COMMIT").exists()

        def candidate(argv, **kwargs):
            dest = Path(argv[-1])
            (dest / "esito.txt").write_text("radice synthetic\nobiettivo W\nesito IGNOTO\n")
            (dest / "configurazione.txt").write_text("database kingsrow2 synthetic\nregole rules\n")
            (dest / "figli.txt").write_text("original children\n")
            (dest / "statistiche.txt").write_text("figli_autoverifica_fallita 0\nespansioni 1\ntt_byte 160\nmemoria_picco_rss 1\n")
            return subprocess.CompletedProcess(argv, 4, "IGNOTO", "")
        with patch.object(pilot.subprocess, "run", side_effect=candidate):
            first = trial()
        assert len(list(lane.glob("*.start"))) == 2
        with patch.object(pilot.subprocess, "run", side_effect=AssertionError("committed job recomputed")):
            assert trial() == first
            blob = root / "objects" / (pilot.digest(b"original children\n") + ".gz")
            blob.unlink()
            try:
                trial()
            except FileNotFoundError:
                pass
            else:
                raise AssertionError("lost decision input was accepted")
        print("bundle recovery passed")
        sample = root / "parallel.tsv"
        sample.write_text("task\t0\ntask\t1\tparent\tabandoned\n"
                          "sample\t0\tparent\t1\t10\nsample\t1\tjoin\t2\t20\n"
                          "sample\t1\toffline\t3\t30\nsample\t1\toffline\t4\t40\ncancelled\t1\n")
        cert = root / "proof.txt"
        cert.write_text("scelta parent join\ntutte join\n")
        result = pilot.attribution(sample, cert, 256e-9)
        expected = dict(duplicated=40, discarded=30, final_proof=30, other_search=0)
        for category, ns in expected.items():
            assert math.isclose(result["shares"][category], ns), result
        assert result["raw_sampled_cpu_ns"]["discarded"] == 70
        print("sample attribution passed")


if __name__ == "__main__":
    main()
