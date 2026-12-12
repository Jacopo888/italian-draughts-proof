"""Laboratory 2: a model file (solver/lab2/README.md) evaluated exactly as the solver does
(search.cpp: Lab2Model::raw, Lab2Model::factors, lab2_tau, lab2_scale), with integers only."""

import numpy as np


def fdiv(a, b):
    return np.floor_divide(a, b)  # floor for b > 0, as fdiv in search.cpp


SMAX = 1 << 22
MANT = np.array([65536, 68438, 71468, 74632, 77936, 81386, 84990, 88752,
                 92682, 96785, 101070, 105545, 110218, 115098, 120194, 125515], dtype=object)


class Modello:
    def __init__(self, path):
        self.terms = {(o, u): [] for o in (0, 1) for u in "pdz"}
        self.bias = {(o, u): 0 for o in (0, 1) for u in "pdz"}
        self.lam, self.sig_lo, self.sig = 0, 0, None
        for line in open(path):
            t = line.split("#")[0].split()
            if not t or t[0] in ("LAB2-MODELLO", "nf", "fine"):
                continue
            if t[0] == "lambda":
                self.lam = int(t[1])
            elif t[0] == "sigmoide":
                self.sig_lo, hi = int(t[1]), int(t[2])
                self.sig = np.array([int(x) for x in t[3:]], dtype=np.int64)
                assert len(self.sig) == hi - self.sig_lo + 1
            elif t[0] == "bias":
                self.bias[int(t[1]), t[2]] = int(t[3])
            elif t[0] == "lineare":
                self.terms[int(t[1]), t[2]].append(("lin", int(t[3]), 0, 0, np.array([int(t[4])], np.int64)))
            elif t[0] == "tabella":
                lo, hi = int(t[4]), int(t[5])
                self.terms[int(t[1]), t[2]].append(("tab", int(t[3]), lo, hi, np.array([int(x) for x in t[6:]], np.int64)))
            else:
                raise ValueError("riga non gestita: " + t[0])

    def raw(self, orn, u, f):
        s = np.full(len(f), self.bias[orn, u], dtype=np.int64)
        for kind, a, lo, hi, w in self.terms[orn, u]:
            v = f[:, a].astype(np.int64)
            s += w[0] * v if kind == "lin" else w[np.clip(v, lo, hi) - lo]
        return np.clip(s, -SMAX, SMAX)

    def factors(self, f):
        """(sp, sd) in 1/256 log2, before tau (Lab2Model::factors)."""
        f = np.asarray(f)
        sp, sd = np.zeros(len(f), np.int64), np.zeros(len(f), np.int64)
        for orn in (0, 1):
            m = (f[:, 0] != 0) if orn else (f[:, 0] == 0)
            if not m.any():
                continue
            p, d = self.raw(orn, "p", f[m]), self.raw(orn, "d", f[m])
            if self.lam and self.sig is not None:
                z = self.raw(orn, "z", f[m])
                hi = self.sig_lo + len(self.sig) - 1

                def L(zz):
                    return self.sig[np.clip(fdiv(zz, 16), self.sig_lo, hi) - self.sig_lo]
                p = p + fdiv(self.lam * L(z), 16)
                d = d + fdiv(self.lam * L(-z), 16)
            sp[m], sd[m] = p, d
        return sp, sd


def tau(s, a, b):
    return fdiv(s * a, b)


def s16(s):
    return fdiv(s + 8, 16)


def scala(x, s):
    """lab2_scale for python ints (x * 2^(s/256) on the 1/16 grid, in [1, 2^62])."""
    MAXF = 1 << 62
    x = min(max(int(x), 1), MAXF)
    s = min(max(int(s), -SMAX), SMAX)
    q = (s + 8) // 16
    k, j = q // 16, q % 16
    v = x * int(MANT[j])
    sh = 16 - k
    if sh > 0:
        if sh >= 100:
            return 1
        v = (v + (1 << (sh - 1))) >> sh
    elif sh < 0:
        if -sh >= 60 or (v >> (127 + sh)) != 0:
            return MAXF
        v <<= -sh
    return min(max(v, 1), MAXF)
