"""Canonical result snapshots for the worker regression and measurements."""
import hashlib
import os


def digest(b):
    return hashlib.sha256(b).hexdigest()


def snapshot(d):
    data = {}
    hashes = {}
    for base, _, names in os.walk(d):
        for n in names:
            p = os.path.join(base, n)
            b = open(p, "rb").read()
            data[os.path.relpath(p, d)] = b
            if b.startswith(b"CERTIFICATO "):
                hashes[digest(b)] = digest(b"\n".join(l for l in b.split(b"\n") if not l.startswith(b"generatore ")))
    out = {}
    for n, b in data.items():
        for old, new in hashes.items():
            b = b.replace(old.encode(), new.encode())
            n = n.replace(old, new)
        lines = []
        for l in b.split(b"\n"):
            k = l.split(b" ", 1)[0]
            if k in (b"generatore", b"impronta"):
                continue
            if n == "statistiche.txt" and (k.startswith((b"tempo_", b"memoria_")) or k == b"database_indice_byte"):
                continue
            if n == "configurazione.txt" and k in (b"data", b"riga_di_comando", b"macchina", b"compilazione",
                                                    b"eseguibile", b"database_cartella"):
                continue
            lines.append(l)
        out[n] = digest(b"\n".join(lines))
    return out


