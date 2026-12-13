"""Tables of docs/worklog/MANAGER_FOR_THE_PILOT.md: the minimal manager against the
continuous proof-number manager, from the mini-pilot summaries.

    python3 -I -B confronto.py <dir of minipilota --uscita> [<dir> ...]

Each dir holds <target>/riassunto.json (minipilota.py); the label of a run is
meta.etichetta.  Untrusted measurement tool.
"""

import json
import os
import sys


def carica(dirs):
    out = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for t in sorted(os.listdir(d)):
            p = os.path.join(d, t, "riassunto.json")
            if os.path.exists(p):
                out.append(json.load(open(p)))
    return out


def f0(x):
    return "{:,}".format(int(round(x))).replace(",", ".")


def pc(a, b):
    return ("%.0f%%" % (100.0 * a / b)) if b else "-"


def mb(x):
    return ("%.1f" % (x / 1e6)).replace(".", ",")


def riga(r):
    m = r["meta"]
    lav = r["lavori"]
    s = lav["somma"]
    uso = lav["per_uso"]
    esp = s["espansioni"]
    ign = sum(uso.get(k, {}).get("espansioni", 0) for k in ("ripetuto", "ignoto_finale"))
    esito = m["rapporto"].get("esito", "-")
    if m.get("scaduto"):
        esito = "limite %g min" % m["minuti"]
    pr = r["programmazione"]
    mem = r["memoria"]
    vi = r.get("verifica_isolata") or {}
    dc = r.get("dopo_compatta") or {}
    fo = m["rapporto"].get("foglie_9_10", "-")
    return ("| %s | %s | %s | %s | %s | %s | %s (%s) | %s | %s MB / %s | %s MB / %s | %s | %s | %s |" % (
        m["nome"], m.get("etichetta", ""), esito, f0(m["wall"]), f0(lav["n"]), f0(esp), f0(ign), pc(ign, esp),
        "-" if pr["frazione_libera"] is None else pc(pr["frazione_libera"], 1),
        mb(mem.get("disco_picco_byte", r["disco_totale"]["byte"])),
        f0(mem.get("disco_picco_file", r["disco_totale"]["file"])),
        mb(dc.get("byte", r["disco_totale"]["byte"])), f0(dc.get("file", r["disco_totale"]["file"])),
        "%s, %s KB" % (vi.get("certificati", "-"), f0(vi.get("byte", 0) / 1e3)) if vi else "-",
        vi.get("verdetto", "-"), " ".join(fo.split()[:2]) if fo != "-" else "-"))


def riga_continuazione(r):
    """docs/worklog/JOB_CONTINUATION.md: expansions actually done, redone, sessions, memory."""
    m = r["meta"]
    lav = r["lavori"]
    esp = lav["somma"]["espansioni"]
    uso = lav["per_uso"]
    ign = sum(uso.get(k, {}).get("espansioni", 0) for k in ("ripetuto", "ignoto_finale"))
    c = r.get("continuazione") or {}
    fatte = c.get("espansioni_fatte", esp)
    rif = c.get("espansioni_rifatte", 0)
    s = c.get("sessioni", {})
    ab = s.get("abbandoni", {})
    esito = m["rapporto"].get("esito", "-")
    if m.get("scaduto"):
        esito = "limite %g min" % m["minuti"]
    return "| %s | %s | %s | %s | %s | %s | %s (%s) | %s (%s) | %s | %s / %s | %s / %s | %s | %s |" % (
        m["nome"], m.get("etichetta", ""), esito, f0(m["wall"]), f0(lav["n"]), f0(esp), f0(fatte), pc(ign, esp),
        f0(rif), pc(rif, fatte), f0(s.get("continuati", 0)), s.get("max_n", 0), ("%.1f" % s.get("max_gib", 0)),
        s.get("media_n", 0), ("%.1f" % s.get("media_gib", 0)),
        " ".join("%s %d" % kv for kv in sorted(ab.items())) or "-",
        "%.0f" % (r["memoria"].get("picco_pss_mib", 0) / 1024.0))


def main():
    rs = carica(sys.argv[1:])
    if os.environ.get("CONFRONTO_CONTINUAZIONE") == "1":
        print("| Obiettivo | Gestore | Esito | Tempo (s) | Lavori | Espansioni dei lavori | Espansioni fatte "
              "(quota in lavori IGNOTO) | Rifatte (quota delle fatte) | Lavori continuati | Sessioni sospese, massimo "
              "(n / GiB) | Sessioni, media (n / GiB) | Abbandoni | Picco PSS (GiB) |")
        print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|")
        for r in sorted(rs, key=lambda r: (r["meta"]["nome"], r["meta"].get("etichetta", ""))):
            print(riga_continuazione(r))
        return 0
    print("| Obiettivo | Gestore | Esito | Tempo (s) | Lavori | Espansioni | di cui in lavori IGNOTO | Slot liberi "
          "| Disco, picco (byte / file) | Disco alla fine | Certificato della radice (file, byte) "
          "| Verifica isolata | Foglie 9 / 10 pezzi |")
    print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for r in sorted(rs, key=lambda r: (r["meta"]["nome"], r["meta"].get("etichetta", ""))):
        print(riga(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
