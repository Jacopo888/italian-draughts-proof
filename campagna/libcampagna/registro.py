"""The campaign's ledger: one append-only log per state folder, one line per event, each line
fsynced, with its CRC-32.  The state of every exit is a function of the log alone (replay), so a
killed driver, a killed job or a lost connection never loses a fact and never repeats one.

Line: `<seq> <TIPO> <fields...> <crc32 hex of the text before it>`.

    SCHELETRO <sha> <gen>                       skeleton file scheletri/<sha>.txt becomes current
    VERIFICA <sha> <VALIDO|NON_VALIDO> <premises ; joined, spaces as _ | -> <checker sha>
    ESITO <exit> <fase 1|2> <esito> <cert sha|-> <expansions> <seconds> <where|->
        esito: NON_PERDE (always after its VERIFICA VALIDO), PERDE_INDIZIO, IGNOTO (stage 1
        stopped by its budget), APERTA (stage 2: budget over, still moving), FERMA (stage 2: not
        moving, or the manager has nothing left to try), ERRORE
    CERTIFICATO <sha> <bytes> <where>           a closure member stored in a pool
    VIETATA <exit> <reason>                     the exit is given up (fallback, docs/CAMPAIGN.md 4)
    COMPOSIZIONE <sha> <root> <skeleton sha> <VALIDO|NON_VALIDO|-> <bytes of the closure>

Threshold fallback (docs/CAMPAIGN.md 16, CONFIG ripiego = soglia):
    MOSSE <node> <n> <m1;m2;...>                the ordered moves of a fallback node, written once
                                                (`=`: a node where nothing can change, only the threshold)
    PROVA <node> <round> <index> <minutes>      from here move m[index] is tried at threshold minutes
    FINE_PROVA <node> <round> <index> <RIUSCITA|FALLITA|ESAURITO|ANNULLATA> <exit|->
                                                ANNULLATA (docs/CAMPAIGN.md 28): the record is void, as if never
                                                opened (its forced move no longer binds any rebuild)
    CORSA2 <exit> <threshold> <cumulative minutes> <advancing 0|1> <APERTA|FERMA>
                                                end of a manager run limited by a threshold
    PARCHEGGIO <exit> <host:path|-> <bytes>     where the manager state of an open exit waits (- = removed)

Explicit change of CONFIG (docs/CAMPAIGN.md 28, `campagna.py configura`):
    CONFIG <sha256 of the new CONFIG.json> <sha256 of the previous one>
                                                the previous file is kept as config_storia/<sha>.json

Second stage with the parallel worker (docs/CAMPAIGN.md 21, CONFIG stadio2 = parallelo):
    ESITO <exit> P <esito> ...                  fase P: a parallel job; NON_PERDE is only "closed, to be
                                                verified" until its VERIFICA VALIDO (verified in background)
    PARALLELO <exit> <attempt> <cores> <seconds> <package sha256> <reason|->
                                                the job's output folder, bound by the hash of its files

A torn last line (killed in the middle of a write) is dropped at replay; a bad line elsewhere is
an error (the log is damaged: stop).
"""

import fcntl
import os
import zlib
import math

from . import durevole

STATI = ("non_provata", "da_gestore", "risolta_singolo", "risolta_gestore", "aperta", "ferma", "persa",
         "errore", "vietata", "da_verificare", "risolta_parallelo")
MAX_EVENTI = 2000000
MAX_BYTE = 512 << 20


class RegistroDanneggiato(Exception):
    pass


def crc(s):
    return "%08x" % (zlib.crc32(s.encode()) & 0xFFFFFFFF)


def valida(t):
    """CRC detects torn bytes; the event schema detects mistakes with a correct CRC."""
    arita = {"SCHELETRO": 3, "VERIFICA": 5, "ESITO": 8, "CERTIFICATO": 4,
             "VIETATA": 3, "COMPOSIZIONE": 6, "MOSSE": 4, "PROVA": 5, "FINE_PROVA": 6, "CORSA2": 6,
             "PARCHEGGIO": 4, "PARALLELO": 7, "CONFIG": 3}
    if not t or len(t) != arita.get(t[0]):
        raise ValueError("evento sconosciuto o malformato")
    k = t[0]
    if k == "SCHELETRO" and int(t[2]) < 1:
        raise ValueError("generazione")
    if k == "VERIFICA" and t[2] not in ("VALIDO", "NON_VALIDO"):
        raise ValueError("verdetto")
    if k == "ESITO":
        if t[2] not in ("1", "2", "P") or t[3] not in ("NON_PERDE", "PERDE_INDIZIO", "IGNOTO", "APERTA", "FERMA", "ERRORE"):
            raise ValueError("esito")
        if int(t[5]) < 0 or not math.isfinite(float(t[6])) or float(t[6]) < 0:
            raise ValueError("costo")
    if k == "CERTIFICATO" and int(t[2]) < 0:
        raise ValueError("dimensione")
    if k == "COMPOSIZIONE" and (t[4] not in ("VALIDO", "NON_VALIDO", "-") or int(t[5]) < 0):
        raise ValueError("composizione")
    if k == "MOSSE":
        m = t[3].split(";")
        if int(t[2]) != len(m) or int(t[2]) < 1 or len(set(m)) != len(m) or not all(m):
            raise ValueError("mosse")
    if k == "PROVA" and (int(t[2]) < 0 or int(t[3]) < 0 or not _minuti(t[4]) or float(t[4]) <= 0):
        raise ValueError("prova")
    if k == "FINE_PROVA" and (int(t[2]) < 0 or int(t[3]) < 0 or t[4] not in ("RIUSCITA", "FALLITA", "ESAURITO", "ANNULLATA")):
        raise ValueError("fine prova")
    if k == "CORSA2" and (not _minuti(t[2]) or not _minuti(t[3]) or t[4] not in ("0", "1") or t[5] not in ("APERTA", "FERMA")):
        raise ValueError("corsa")
    if k == "PARCHEGGIO" and int(t[3]) < 0:
        raise ValueError("parcheggio")
    if k == "PARALLELO" and (int(t[2]) < 1 or int(t[3]) < 1 or not _minuti(t[4]) or len(t[5]) != 64
                             or any(ch not in "0123456789abcdef" for ch in t[5])):
        raise ValueError("parallelo")
    if k == "CONFIG" and any(len(x) != 64 or any(ch not in "0123456789abcdef" for ch in x) for x in t[1:3]):
        raise ValueError("config")


def _minuti(v):
    x = float(v)
    return math.isfinite(x) and x >= 0


class Registro:
    def __init__(self, cartella):
        self.cartella = cartella
        self.percorso = os.path.join(cartella, "registro.log")
        self.righe = []
        self._fd = None

    def blocca(self):
        """One writer per state folder (flock on LOCK); False if another driver holds it."""
        self._fd = os.open(os.path.join(self.cartella, "LOCK"), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self._fd)
            self._fd = None
            return False
        return True

    def rileggi(self, ripara=False):
        self.righe = []
        if not os.path.exists(self.percorso):
            return self.righe
        if os.path.getsize(self.percorso) > MAX_BYTE:
            raise RegistroDanneggiato("registro troppo grande: %s" % self.percorso)
        # every element but the last ended with LF: complete, it must be valid; the last one is
        # empty, or a line torn by a kill in the middle of its write (dropped)
        buone = 0
        with open(self.percorso, "rb") as f:
          for k, b in enumerate(iter(lambda: f.readline(65537), b"")):
            if k >= MAX_EVENTI:
                raise RegistroDanneggiato("troppi eventi nel registro %s" % self.percorso)
            if len(b) > 65536:
                raise RegistroDanneggiato("riga troppo lunga nel registro %s" % self.percorso)
            if not b.endswith(b"\n"):
                break
            try:
                b = b[:-1]
                corpo, c = b.decode().rsplit(" ", 1)
                if crc(corpo) != c:
                    raise ValueError
                t = corpo.split(" ")
                if int(t[0]) != len(self.righe):
                    raise ValueError
                valida(t[1:])
            except (ValueError, UnicodeDecodeError):
                raise RegistroDanneggiato("riga %d del registro %s" % (k + 1, self.percorso))
            self.righe.append(t[1:])
            buone += len(b) + 1
        if ripara and buone != os.path.getsize(self.percorso):
            with open(self.percorso, "rb+") as f:
                f.truncate(buone)
                os.fsync(f.fileno())
        return self.righe

    def scrivi(self, *campi):
        """One event, durable before returning.  The torn tail of a killed writer is cut first."""
        if len(self.righe) >= MAX_EVENTI:
            raise RegistroDanneggiato("limite di eventi del registro")
        if os.path.exists(self.percorso):
            n = os.path.getsize(self.percorso)
            if n:
                with open(self.percorso, "rb") as f:
                    f.seek(n - 1)
                    rotta = f.read(1) != b"\n"
                if rotta:
                    self.rileggi(ripara=True)
        campi = [str(c) for c in campi]
        valida(campi)
        for c in campi:
            if not c or any(ch.isspace() for ch in c):
                raise ValueError("campo non ammesso nel registro: %r" % c)
        corpo = " ".join([str(len(self.righe))] + campi)
        riga = corpo + " " + crc(corpo) + "\n"
        if (os.path.getsize(self.percorso) if os.path.exists(self.percorso) else 0) + len(riga.encode()) > MAX_BYTE:
            raise RegistroDanneggiato("limite di bytes del registro")
        with open(self.percorso, "a") as f:
            f.write(riga)
            f.flush()
            os.fsync(f.fileno())
        self.righe.append(campi)
        durevole.fsync_cartella(self.cartella)


class Stato:
    """Replay of the ledger."""

    def __init__(self, righe):
        self.scheletro = None
        self.gen = 0
        self.verifiche = {}          # sha -> (verdict, premises)
        self.esiti = {}              # exit -> list of (fase, esito, sha, esp, sec, dove)
        self.vietate = {}            # exit -> reason
        self.certificati = {}        # sha -> (bytes, where)
        self.composizioni = []       # (sha, root, skeleton sha, verdict, bytes)
        # threshold fallback (docs/CAMPAIGN.md 16)
        self.n = 0                   # events applied: the position of an event in the ledger
        self.mosse = {}              # node -> [moves] (in order)
        self.prove = {}              # node -> dict(giro, indice, soglia, seq, fine, colpevole)
        self.corse2 = {}             # exit -> [(seq, threshold, minutes, advancing, esito)]
        self.parcheggi = {}          # exit -> (where, bytes)
        self.seq_esiti = {}          # exit -> [seq of its ESITO lines]
        self.provate = {}            # node -> [(round, index)] of every test, in order
        self.parallelo = {}          # exit -> [(attempt, cores, seconds, package, reason)] (docs 21)
        self.annullate = []          # nodes whose fallback record was voided (docs 28)
        self.configurazioni = []     # (new sha, previous sha) of every explicit CONFIG change (docs 28)
        for t in righe:
            self.applica(t)

    def applica(self, t):
        k = t[0]
        self.n += 1
        if k == "MOSSE":
            self.mosse.setdefault(t[1], t[3].split(";"))
        elif k == "PROVA":
            self.provate.setdefault(t[1], []).append((int(t[2]), int(t[3])))
            self.prove[t[1]] = dict(giro=int(t[2]), indice=int(t[3]), soglia=float(t[4]), seq=self.n, fine=None,
                                    colpevole=None)
        elif k == "FINE_PROVA":
            p = self.prove.get(t[1])
            if p is not None and (p["giro"], p["indice"]) == (int(t[2]), int(t[3])):
                if t[4] == "ANNULLATA":
                    del self.prove[t[1]]
                    self.annullate.append(t[1])
                else:
                    p["fine"], p["colpevole"] = t[4], None if t[5] == "-" else t[5]
        elif k == "CORSA2":
            self.corse2.setdefault(t[1], []).append((self.n, float(t[2]), float(t[3]), t[4] == "1", t[5]))
        elif k == "PARALLELO":
            self.parallelo.setdefault(t[1], []).append((int(t[2]), int(t[3]), float(t[4]), t[5],
                                                        None if t[6] == "-" else t[6]))
        elif k == "CONFIG":
            self.configurazioni.append((t[1], t[2]))
        elif k == "PARCHEGGIO":
            if t[2] == "-":
                self.parcheggi.pop(t[1], None)
            else:
                self.parcheggi[t[1]] = (t[2], int(t[3]))
        if k == "SCHELETRO":
            self.scheletro, self.gen = t[1], int(t[2])
        elif k == "VERIFICA":
            self.verifiche[t[1]] = (t[2], t[3])
        elif k == "ESITO":
            self.esiti.setdefault(t[1], []).append((t[2] if t[2] == "P" else int(t[2]), t[3], t[4], int(t[5]),
                                                    float(t[6]), t[7]))
            self.seq_esiti.setdefault(t[1], []).append(self.n)
        elif k == "CERTIFICATO":
            self.certificati[t[1]] = (int(t[2]), t[3])
        elif k == "VIETATA":
            self.vietate[t[1]] = t[2]
        elif k == "COMPOSIZIONE":
            self.composizioni.append(tuple(t[1:6]))

    def prova(self, u):
        """(fase, sha, where) of the proof of exit u: a NON_PERDE whose certificate the checker accepted."""
        for fase, es, sha, _, _, dove in self.esiti.get(u, []):
            if es == "NON_PERDE" and self.verifiche.get(sha, ("?",))[0] == "VALIDO":
                return fase, sha, dove
        return None

    def stato(self, u, max_errori=2):
        if u in self.vietate:
            return "vietata"
        p = self.prova(u)
        if p:
            return {1: "risolta_singolo", 2: "risolta_gestore", "P": "risolta_parallelo"}[p[0]]
        ev = self.esiti.get(u, [])
        # a parallel PERDE_INDIZIO is a hint to be confirmed by the manager, not a lost exit (docs 21)
        if any(e[1] == "PERDE_INDIZIO" and e[0] != "P" for e in ev):
            return "persa"
        if self.da_verificare(u):
            return "da_verificare"
        f2 = [e for e in ev if e[0] == 2 and e[1] != "ERRORE"]
        if f2:
            return "ferma" if f2[-1][1] == "FERMA" else "aperta"
        if sum(1 for e in ev if e[1] == "ERRORE") >= max_errori:
            return "errore"
        if any(e[0] == 1 and e[1] == "IGNOTO" for e in ev):
            return "da_gestore"
        return "non_provata"

    def da_verificare(self, u):
        """Parallel NON_PERDE results whose certificate has no verdict yet (docs/CAMPAIGN.md 21):
        closed, to be verified in background; never relaunched while waiting."""
        return [e[2] for e in self.esiti.get(u, []) if e[0] == "P" and e[1] == "NON_PERDE"
                and e[2] not in self.verifiche]

    def tentativi_par(self, u):
        """Parallel attempts that ended without an accepted proof (IGNOTO, PERDE_INDIZIO, ERRORE, rejected)."""
        return sum(1 for e in self.esiti.get(u, []) if e[0] == "P" and not (
            e[1] == "NON_PERDE" and self.verifiche.get(e[2], ("?",))[0] in ("VALIDO", "?")))

    def ultimo_par(self, u):
        """(esito, reason) of the last parallel attempt, or None."""
        ev = [e for e in self.esiti.get(u, []) if e[0] == "P"]
        if not ev:
            return None
        par = self.parallelo.get(u, [])
        return ev[-1][1], (par[-1][4] if par else None)

    def corse_gestore(self, u):
        return sum(1 for e in self.esiti.get(u, []) if e[0] == 2 and e[1] in ("APERTA", "FERMA"))

    def costo(self, u):
        ev = self.esiti.get(u, [])
        return sum(e[3] for e in ev), sum(e[4] for e in ev)
