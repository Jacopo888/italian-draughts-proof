"""Timing trace of the manager (docs/worklog/CHAIN_PROFILE.md): measurement only.

`esegui --traccia FILE` appends one tab-separated line per event:

    <seconds since this manager started> <event> <fields...>

The file is not part of the state folder's contract: it is never fsynced,
never read back by the manager, and it does not change any decision. Without
--traccia every call is a no-op. Events (fields):

    inizio      epoch pid generation processes executor
    fase        name seconds [fields]       a phase of the main loop
    lancio      job node mode budget attempt active_after
    fine        job wall user sys maxrss_kib code signal active_after
    verifica    sha kind type bytes wall user sys maxrss_kib verdict
    registro    lines bytes seconds         one log group (write + fsync)
    durevole    kind bytes seconds          one durable file write (tmp, fsync, rename, fsync dir)
    onda        k jobs                      start of the execution of a wave
    radice      pn dn open relevant_open proved disproved split consumed decided
                                            the root's numbers, on every new logical state (pn)
    nessun_passo consumed decided window_full head_id head_node head_budget head_attempt
                head_has_result results_waiting counts   the policy has no step and waits (pn)
    diag_foglia node pn dn why jobs         per relevant open node (DAMA_GESTORE_DIAGNOSI=1)
    motivo_oltre node budget converges open_children states open(id:pn:dn:exp) root(pn:dn:exp)
                                            why a node at the cap is not split (pn)
    linea_forzata node child grandchildren  CONFIG linea dividi: two-level split (pn)
    allarga_mossa parent move budget pn dn replies  CONFIG alternative_x fronte: cold AND split
    tetto       workers memory_gb busy      physical admission limits just applied
"""

import os
import time

_f = None
_t0 = time.monotonic()


def apri(percorso):
    global _f, _t0
    _t0 = time.monotonic()
    _f = open(percorso, "a", buffering=1)


def attiva():
    return _f is not None


def evento(nome, *campi):
    if _f is None:
        return
    _f.write("%.6f\t%s\t%s\n" % (time.monotonic() - _t0, nome, "\t".join(str(c) for c in campi)))


class fase:
    """with traccia.fase("valuta"): ...  -> one `fase` line with the seconds spent."""

    __slots__ = ("nome", "campi", "t")

    def __init__(self, nome, *campi):
        self.nome, self.campi = nome, campi

    def __enter__(self):
        self.t = time.monotonic()
        return self

    def __exit__(self, *exc):
        if _f is not None:
            evento("fase", self.nome, "%.6f" % (time.monotonic() - self.t), *self.campi)
        return False


def chiudi():
    global _f
    if _f is not None:
        _f.close()
        _f = None


def esegui_misurato(argv, **kw):
    """Run argv to the end; returns (code, stdout text, stderr text, wall, rusage).

    Like subprocess.run(capture_output=True, text=True) but reaps the child with
    os.wait4 so that its own CPU time and peak RSS are known."""
    import subprocess
    import tempfile
    with tempfile.TemporaryFile() as err:
        t = time.monotonic()
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=err, stdin=subprocess.DEVNULL, **kw)
        out = p.stdout.read()
        p.stdout.close()
        _, status, ru = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - t
        err.seek(0)
        e = err.read()
    return p.returncode, out.decode("utf-8", "replace"), e.decode("utf-8", "replace"), wall, ru
