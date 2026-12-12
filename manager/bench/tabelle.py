"""Markdown tables of the chain profile from the mini-pilot summaries.

    python3 -I -B tabelle.py <dir of minipilota --uscita> [<dir> ...]

Each dir holds <target>/riassunto.json (minipilota.py). Prints, per
configuration (label) and in total: outcome and wall time per target, where
the worker-seconds go, the checks, the idle slots, the manager, disk and memory.
Untrusted measurement tool.
"""

import json
import os
import sys


def carica(dirs):
    out = []
    for d in dirs:
        for t in sorted(os.listdir(d)):
            p = os.path.join(d, t, "riassunto.json")
            if os.path.exists(p):
                out.append(json.load(open(p)))
    return out


def f1(x):
    return ("%.1f" % x).replace(".", ",")


def f0(x):
    return "{:,}".format(int(round(x))).replace(",", ".")


def pc(a, b):
    return ("%.0f%%" % (100.0 * a / b)) if b else "-"


def per_obiettivo(rs):
    print("| Obiettivo | Config. | Esito | Tempo (s) | Lavori | Espansioni | Esp./s del nodo | Onde | Fatti | Slot liberi |")
    print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in rs:
        m = r["meta"]
        s = r["lavori"]["somma"]
        esito = m["rapporto"].get("esito", "-")
        if m.get("scaduto"):
            esito = "limite %g min" % m["minuti"]
        fl = r["programmazione"]["frazione_libera"]
        print("| %s %s %s B0=%s R=%s D=%s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            m["nome"], m["obiettivo"], m["iniz"][:4], f0(m["B0"]), m["R"], m["D"], m.get("etichetta", ""), esito,
            f0(m["wall"]), f0(r["lavori"]["n"]), f0(s["espansioni"]), f0(s["espansioni"] / max(1e-9, m["wall"])),
            r["programmazione"]["onde"], r["fatti"], "-" if fl is None else pc(fl, 1)))


def somma(rs, chiave):
    return sum(r["lavori"]["somma"][chiave] for r in rs)


def ripartizione(gruppi):
    """gruppi: [(label, [riassunti])]"""
    print("| Dove va il tempo dei lavoratori (s di slot) | " + " | ".join(g for g, _ in gruppi) + " |")
    print("|---|" + "---:|" * len(gruppi))
    righe = [("ricerca (`tempo_ricerca`)", "ricerca"), ("estrazione del certificato", "estrazione"),
             ("scrittura dei certificati", "scrittura"), ("autoverifica", "autoverifica"),
             ("chiusura finale, figli, altro nel lavoro", "resto_interno"),
             ("fuori dal lavoro: avvio del processo, apertura del database, uscita", "fuori_processo")]
    tot = {g: sum(somma(rs, "wall") for rs in [rs]) for g, rs in gruppi}
    for nome, k in righe:
        print("| %s | %s |" % (nome, " | ".join("%s (%s)" % (f0(somma(rs, k)), pc(somma(rs, k), tot[g]))
                                                 for g, rs in gruppi)))
    print("| **tempo dei lavori** | %s |" % " | ".join(f0(tot[g]) for g, _ in gruppi))
    print("| CPU dei lavori (utente + sistema) | %s |" % " | ".join(
        "%s (sistema %s)" % (f0(somma(rs, "user") + somma(rs, "sys")), pc(somma(rs, "sys"), somma(rs, "user") + somma(rs, "sys")))
        for _, rs in gruppi))
    # checks
    def ver(rs, k):
        return sum(v[k] for r in rs for v in r["verifiche"].values())
    print("| verifiche: numero | %s |" % " | ".join(f0(ver(rs, "n")) for _, rs in gruppi))
    print("| verifiche: tempo reale (s) | %s |" % " | ".join(f0(ver(rs, "wall")) for _, rs in gruppi))
    print("| verifiche: CPU (s) | %s |" % " | ".join(f0(ver(rs, "user") + ver(rs, "sys")) for _, rs in gruppi))
    print("| verifiche: CPU / CPU dei lavori | %s |" % " | ".join(
        pc(ver(rs, "user") + ver(rs, "sys"), somma(rs, "user") + somma(rs, "sys")) for _, rs in gruppi))
    # idle
    def pr(rs, k):
        return sum(r["programmazione"]["liberi_s"][k] for r in rs)
    slot = {g: sum(r["programmazione"]["slot_s"] for r in rs) for g, rs in gruppi}
    print("| slot-secondi totali (P × durata) | %s |" % " | ".join(f0(slot[g]) for g, _ in gruppi))
    print("| slot occupati da verifiche | %s |" % " | ".join(
        pc(sum(r["programmazione"].get("occupati_da_verifiche_s", 0) for r in rs), slot[g]) for g, rs in gruppi))
    for nome, k in (("liberi con lavori in coda (gestore occupato)", "coda_piena"),
                    ("liberi in coda d'onda (lavori finiti, altri in corso)", "coda_onda"),
                    ("liberi fra le onde (nessun lavoro in corso)", "tra_onde")):
        print("| %s | %s |" % (nome, " | ".join(pc(pr(rs, k), slot[g]) for g, rs in gruppi)))
    # manager
    def fase(rs, k):
        return sum(r["gestore"]["fasi"].get(k, {}).get("s", 0) for r in rs)
    for k in ("avvio", "onda_iniziale", "classifica", "pianifica", "valuta", "chiudi_radice", "costruisci_superiore"):
        print("| gestore: %s (s) | %s |" % (k, " | ".join(f1(fase(rs, k)) for _, rs in gruppi)))
    print("| gestore: gruppi del registro / fsync (s) | %s |" % " | ".join(
        "%s / %s" % (f0(sum(r["gestore"]["registro"]["gruppi"] for r in rs)), f1(sum(r["gestore"]["registro"]["s"] for r in rs)))
        for _, rs in gruppi))
    print("| gestore: scritture durevoli / s | %s |" % " | ".join(
        "%s / %s" % (f0(sum(v["n"] for r in rs for v in r["gestore"]["durevole"].values())),
                     f1(sum(v["s"] for r in rs for v in r["gestore"]["durevole"].values()))) for _, rs in gruppi))
    # work not used
    def uso(rs, k, campo):
        return sum(r["lavori"]["per_uso"].get(k, {}).get(campo, 0) for r in rs)
    for k, nome in (("citato", "lavori citati dal certificato della radice"), ("risolto_non_citato", "risolti, non citati"),
                    ("ripetuto", "IGNOTO poi ripetuti con budget doppio"), ("ignoto_finale", "IGNOTO all'ultimo tentativo")):
        print("| %s: lavori / espansioni | %s |" % (nome, " | ".join(
            "%s / %s" % (f0(uso(rs, k, "n")), f0(uso(rs, k, "espansioni"))) for _, rs in gruppi)))
    # disk and memory
    print("| disco: byte della cartella di stato | %s |" % " | ".join(
        f0(sum(r["disco_totale"]["byte"] for r in rs)) for _, rs in gruppi))
    print("| disco: file | %s |" % " | ".join(f0(sum(r["disco_totale"]["file"] for r in rs)) for _, rs in gruppi))
    print("| disco: certificati/ (byte, file) | %s |" % " | ".join(
        "%s, %s" % (f0(sum(r["certificati"]["byte"] for r in rs)), f0(sum(r["certificati"]["file"] for r in rs)))
        for _, rs in gruppi))
    print("| memoria: picco PSS dell'albero (MiB) | %s |" % " | ".join(
        f0(max(r["memoria"]["picco_pss_mib"] for r in rs)) for _, rs in gruppi))
    print("| memoria: picco RSS di un lavoratore (MiB) | %s |" % " | ".join(
        f0(max(r["lavori"]["rss_max_mib"] for r in rs)) for _, rs in gruppi))


def main():
    rs = carica(sys.argv[1:])
    per_obiettivo(rs)
    print()
    gruppi = {}
    for r in rs:
        gruppi.setdefault(r["meta"].get("etichetta", "-"), []).append(r)
    ripartizione(sorted(gruppi.items(), key=lambda kv: ["prima", "gestore", "dopo"].index(kv[0])
                        if kv[0] in ("prima", "gestore", "dopo") else 9))
    return 0


if __name__ == "__main__":
    sys.exit(main())
