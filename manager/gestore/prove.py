"""Crash points for the kill tests (RISOLUTORE 11.5).

DAMA_GESTORE_UCCIDI="<punto>:<n>[,<punto>:<n>...]" makes the manager kill
itself with SIGKILL the n-th time (1-based) it reaches the named point in this
process.  Points:

  riga          a group of log lines: half of the bytes are written and
                fsynced, then the process dies (torn tail)
  certificato   a certificate copy is complete in <name>.tmp, not renamed
  esito         the job folder is in place, the ESITO line is not written
  verifica      after a VERIFICA line, before the FATTO line
  lavoro        right after a worker process is launched
  composizione  the composition certificate is written, not yet verified
  dopo_controllo a log group: the generation check passed, the bytes are not
                written yet (only for pauses: the M6 window)
  disco_pieno   not a kill: the n-th durable write (log group, pack record,
                atomic file) writes half of its bytes and fails with ENOSPC,
                as a full device does; the manager must stop, not go on

DAMA_GESTORE_PAUSA="<punto>:<n>" with DAMA_GESTORE_PAUSA_FILE=<file> makes the
manager stop the n-th time it reaches the point: it creates <file> (content:
its pid) and waits until somebody removes it, then goes on.  The tests use it
to force interleavings of two managers deterministically.

Without the variables nothing happens.  Never set in production.
"""

import os
import signal
import sys
import time

_conteggi = {}
_bersagli = None


def _leggi():
    global _bersagli
    if _bersagli is None:
        _bersagli = {}
        v = os.environ.get("DAMA_GESTORE_UCCIDI", "")
        for parte in v.split(","):
            parte = parte.strip()
            if not parte:
                continue
            nome, _, n = parte.partition(":")
            _bersagli[nome] = int(n or "1")
    return _bersagli


def attivo(nome):
    """True if reaching `nome` now must kill the process."""
    b = _leggi()
    if nome not in b:
        return False
    _conteggi[nome] = _conteggi.get(nome, 0) + 1
    if _conteggi[nome] == b[nome]:
        sys.stderr.write("PROVA uccisione al punto %s\n" % nome)
        sys.stderr.flush()
        return True
    return False


def muori():
    os.kill(os.getpid(), signal.SIGKILL)


_pause = {}


def pausa(nome):
    v = os.environ.get("DAMA_GESTORE_PAUSA", "")
    f = os.environ.get("DAMA_GESTORE_PAUSA_FILE")
    if not v or not f:
        return
    bersaglio, _, n = v.partition(":")
    if bersaglio != nome:
        return
    _pause[nome] = _pause.get(nome, 0) + 1
    if _pause[nome] != int(n or "1"):
        return
    with open(f + ".scrivendo", "w") as fh:
        fh.write("%d\n" % os.getpid())
    os.rename(f + ".scrivendo", f)
    limite = time.monotonic() + 900
    while os.path.exists(f) and time.monotonic() < limite:
        time.sleep(0.02)


def punto(nome):
    pausa(nome)
    if attivo(nome):
        muori()
