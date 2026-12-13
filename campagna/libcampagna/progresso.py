"""Read-only watchdog for docs/worklog/MANAGER_STALL.md §4; absent radice means disabled.

Only complete lines count. A new manager run (inizio) resets the observation.
No inference is made from worker CPU, pending results or an old trace's timestamps.
"""
import math
import os
import time


class TracciaRadice:
    def __init__(self, percorso):
        self.percorso = percorso
        self.offset = 0
        self.identita = None
        self.epoch = None
        self.ultimo = None
        self.stato = None
        self.cambi = []          # (epoch seconds, root pn) at every new logical state (docs/CAMPAIGN.md 16)

    def aggiorna(self):
        try:
            st = os.stat(self.percorso)
            identita = st.st_dev, st.st_ino
            if identita != self.identita or st.st_size < self.offset:
                self.offset = 0
                self.epoch = self.ultimo = self.stato = None
                self.cambi = []
                self.identita = identita
            with open(self.percorso, "rb") as f:
                f.seek(self.offset)
                # Bound work per poll. A large trace is consumed over several polls.
                for _ in range(100000):
                    r = f.readline(65537)
                    if not r or not r.endswith(b"\n"):
                        break
                    self.offset = f.tell()
                    if len(r) > 65536:
                        continue
                    t = r.decode("ascii", "replace").split()
                    try:
                        sec = float(t[0])
                        if sec < 0 or not math.isfinite(sec):
                            continue
                        if t[1] == "inizio":
                            epoch = float(t[2])
                            if epoch > 0 and math.isfinite(epoch):
                                self.epoch, self.ultimo, self.stato = epoch, None, None
                                self.cambi = []
                        elif t[1] == "radice" and len(t) == 11 and self.epoch is not None:
                            if any(v != "inf" and (not v.isdigit()) for v in t[2:4]):
                                continue
                            numeri = list(map(int, t[4:]))
                            if min(numeri) < 0 or numeri[-2] > numeri[-1]:
                                continue
                            stato = tuple(t[2:])
                            if stato != self.stato:
                                self.stato = stato
                                self.ultimo = self.epoch + sec
                                pn = float("inf") if t[2] == "inf" else float(t[2])
                                if len(self.cambi) < 100000:
                                    self.cambi.append((self.ultimo, pn))
                    except (ValueError, IndexError):
                        continue
        except FileNotFoundError:
            return

    def avanza(self, minuti, adesso=None):
        """The root's proof number went down in the last `minuti` minutes (a new logical state
        with a smaller pn than the one holding at the start of that window)."""
        self.aggiorna()
        adesso = time.time() if adesso is None else adesso
        inizio = adesso - minuti * 60
        prima = [pn for s, pn in self.cambi if s < inizio]
        dentro = [pn for s, pn in self.cambi if s >= inizio]
        if not dentro:
            return False
        base = prima[-1] if prima else dentro[0]
        return min(dentro) < base

    def ferma(self, minuti, adesso=None):
        self.aggiorna()
        adesso = time.time() if adesso is None else adesso
        return minuti > 0 and self.ultimo is not None and adesso - self.ultimo >= minuti * 60
