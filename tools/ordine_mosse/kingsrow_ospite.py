#!/usr/bin/env python3
"""The line protocol of the Kingsrow host (wine/kr_ospite.c), from the Linux (or Windows) side.

    MotoreOspite(comando)   starts the host command (for example `apptainer exec ... kr_avvia.sh ...
                            kr_ospite.exe Z:\\kr\\app`), waits for its "pronto" line, then offers
                            comando(testo) and mossa(board, colore, maxtime, info), the same methods
                            as kingsrow_guida.MotoreVero (ctypes).

    python -I -B kingsrow_ospite.py finto '<json>'
                            a FAKE host speaking the same protocol, around kingsrow_guida.MotoreFinto
                            (tests only; no DLL is ever loaded).

Protocol (one request per line, one answer per line; see the head of wine/kr_ospite.c):
    requests  PING | ENGINECOMMAND <testo> | GETMOVE <colore> <maxtime> <info> <moreinfo> <64 interi> | ESCI
    answers   "@kr " + one JSON object; lines without the prefix (Wine's own messages) are noise.
The protocol is the channel a later manager integration would use as well.  Standard library only.
"""

import json
import os
import subprocess
import sys

PREFISSO = "@kr "
VERSIONE = 1


class OspiteMorto(Exception):
    """The host is gone or the channel is unusable: the caller treats the current call as a crash."""

    def __init__(self, motivo, codice=None, dettaglio=None):
        Exception.__init__(self, motivo)
        self.motivo, self.codice, self.dettaglio = motivo, codice, dettaglio


def richiesta_mossa(board, colore, maxtime, info, moreinfo=0):
    celle = [int(board[i][j]) for i in range(8) for j in range(8)]
    return "GETMOVE %d %r %d %d %s" % (int(colore), float(maxtime), int(info), int(moreinfo),
                                       " ".join(str(c) for c in celle))


def leggi_richiesta_mossa(resto):
    """(colore, maxtime, info, moreinfo, board) from the text after 'GETMOVE '; ValueError if malformed."""
    t = resto.split()
    if len(t) != 4 + 64:
        raise ValueError("GETMOVE: servono colore, maxtime, info, moreinfo e 64 interi")
    celle = [int(x) for x in t[4:]]
    return int(t[0]), float(t[1]), int(t[2]), int(t[3]), [celle[8 * i:8 * i + 8] for i in range(8)]


class MotoreOspite:
    """Client of one host process.  Every failure of the host (exit, closed pipe, fatal line,
    malformed answer) raises OspiteMorto; the host is never left half-alive by chiudi()."""

    def __init__(self, comando, stderr=None, cwd=None):
        if isinstance(comando, str):
            raise TypeError("comando: a list of arguments")
        self.argv = list(comando)
        self.rumore = []
        self.p = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
                                  cwd=cwd, bufsize=0)
        self.pronto = None

    # ------------------------------------------------------------ channel
    def _morto(self, motivo, dettaglio=None):
        try:
            codice = self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:     # unusable but alive: never left half-alive
            self.p.kill()
            self.p.wait()
            codice = None
        self._chiudi_tubi()
        return OspiteMorto(motivo, codice, dettaglio)

    def _chiudi_tubi(self):
        for t in (self.p.stdin, self.p.stdout):
            try:
                t.close()
            except OSError:
                pass

    def _invia(self, riga):
        if "\n" in riga or "\r" in riga:
            raise ValueError("una richiesta non può contenere a capo")
        try:
            self.p.stdin.write(riga.encode("ascii") + b"\n")
            self.p.stdin.flush()
        except (OSError, ValueError) as e:      # broken pipe, or a channel already closed
            raise self._morto("canale chiuso in scrittura (%s)" % e.__class__.__name__)

    def _leggi(self):
        while True:
            try:
                riga = self.p.stdout.readline()
            except (OSError, ValueError):
                riga = b""
            if not riga:
                raise self._morto("l'ospite ha chiuso l'uscita")
            t = riga.decode("latin-1").rstrip("\r\n")
            if not t.startswith(PREFISSO):
                if len(self.rumore) < 200:
                    self.rumore.append(t[:300])
                continue
            try:
                d = json.loads(t[len(PREFISSO):])
            except ValueError:
                raise self._morto("risposta illeggibile", t[:300])
            if d.get("fatale"):
                raise self._morto("errore fatale dell'ospite: %s" % d.get("errore"), d)
            return d

    def _chiedi(self, riga):
        self._invia(riga)
        d = self._leggi()
        if not d.get("ok"):
            # a request the host did not understand: a bug of ours, never a reply of the engine
            raise self._morto("richiesta rifiutata dall'ospite: %s" % d.get("errore"), d)
        return d

    # ------------------------------------------------------------ the engine interface
    def avvia(self):
        """Wait for the first line: 'pronto' (returned) or a refusal (OspiteMorto)."""
        d = self._leggi()
        if d.get("stato") != "pronto":
            raise self._morto("l'ospite non è pronto: %s" % (d.get("motivo") or d), d)
        if d.get("versione") != VERSIONE:
            raise self._morto("versione del protocollo %r invece di %r" % (d.get("versione"), VERSIONE), d)
        self.pronto = d
        return d

    def ping(self):
        return self._chiedi("PING")

    def comando(self, testo):
        d = self._chiedi("ENGINECOMMAND " + testo)
        return d["ritorno"], d["risposta"]

    def mossa(self, board, colore, maxtime, info):
        d = self._chiedi(richiesta_mossa(board, colore, maxtime, info))
        return d["ritorno"], d["str"], d["board"], d.get("mossa")

    def chiudi(self, attesa=10.0):
        """ESCI, then wait; kill if it does not go."""
        if self.p.poll() is None:
            try:
                self._invia("ESCI")
                self.p.stdin.close()
            except (OspiteMorto, OSError):
                pass
            try:
                self.p.wait(timeout=attesa)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        self._chiudi_tubi()
        return self.p.returncode


# ================================================================== fake host (tests only)

def _emetti(d):
    sys.stdout.buffer.write((PREFISSO + json.dumps(d) + "\n").encode("ascii"))
    sys.stdout.buffer.flush()


def ospite_finto(conf):
    """Serve the protocol around kingsrow_guida.MotoreFinto.  Extra keys of conf:
    muori_all_avvio (exit before 'pronto'), rifiuta (refusal line), rumore (noise lines before
    every answer), muori_su_comando (exit 7 on that ENGINECOMMAND), fatale_su_comando (the line
    the C host writes on an exception, then exit 3), traccia (a file where the host appends its pid)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kingsrow_guida as G
    if conf.get("traccia"):
        with open(conf["traccia"], "a") as f:
            f.write("%d\n" % os.getpid())
    if conf.get("muori_all_avvio"):
        os._exit(5)
    if conf.get("rifiuta"):
        _emetti({"stato": "errore", "motivo": conf["rifiuta"]})
        return 2
    m = G.MotoreFinto(conf)
    _emetti({"stato": "pronto", "versione": VERSIONE, "pid": os.getpid(), "cwd": os.getcwd(), "finto": True})
    for grezza in sys.stdin.buffer:
        riga = grezza.decode("ascii", "replace").rstrip("\r\n")
        if conf.get("rumore"):
            sys.stdout.buffer.write(b"wine: messaggio di prova senza prefisso\n")
        if riga.startswith("ENGINECOMMAND "):
            testo = riga[14:]
            if testo == conf.get("muori_su_comando"):
                os._exit(7)
            if testo == conf.get("fatale_su_comando"):
                _emetti({"ok": False, "fatale": True, "errore": "eccezione", "codice": "0xc0000005",
                         "indirizzo": "0x0"})
                os._exit(3)
            r, s = m.comando(testo)
            _emetti({"ok": True, "ritorno": r, "risposta": s})
        elif riga.startswith("GETMOVE "):
            try:
                colore, maxtime, info, _, board = leggi_richiesta_mossa(riga[8:])
            except ValueError as e:
                _emetti({"ok": False, "errore": str(e)})
                continue
            r, s, dopo, mossa = m.mossa(board, colore, maxtime, info)
            _emetti({"ok": True, "ritorno": r, "str": s, "board": dopo, "mossa": mossa, "secondi_ospite": 0.0})
        elif riga == "PING":
            _emetti({"ok": True, "pong": True, "versione": VERSIONE})
        elif riga == "ESCI":
            _emetti({"ok": True, "addio": True})
            return 0
        else:
            _emetti({"ok": False, "errore": "richiesta sconosciuta"})
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "finto":
        sys.exit(ospite_finto(json.loads(sys.argv[2])))
    print(__doc__)
    sys.exit(2)
