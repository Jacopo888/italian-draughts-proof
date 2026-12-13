#!/usr/bin/env python3
"""Table of the slow-exit measurement (docs/worklog/PARALLEL_SEARCH_BRIEF.md, section 7).

    python3 -I -B tools/parallela/riassumi.py DIR [DIR ...] [--md OUT.md] [--tsv OUT.tsv] [--json OUT.json]

Each DIR is searched recursively for `riassunto.json` (written by manager/bench/minipilota.py),
so it reads the output of tools/parallela/misura_lente.sh and also older minipilota runs
(e.g. 37061, 37073, 37096). Next to each riassunto.json it reads `spreco.json` (present only
with DAMA_GESTORE_CONTABILITA=1) and, one level up, `misura.json` (written by misura_lente.sh:
phase, lanes running at the same time, node load, extra options).

One row per run. Core-time C = P x wall, P = worker slots given to the manager (`esegui --processi`).
The quotas are fractions of C and add up to 1:

  ferma      1 - (CPU of workers + CPU of checks) / C. CPU = user+sys of every trace `fine`
             events (rusage, so it already sums threads) plus the checker. The manager's own CPU
             is not traced and lands here (small).
  verifica   CPU of the certificate checks / C.
  prova      share of the worker CPU spent on the final proof: lavoro_sprecato categories
             prova_finale + ignoto_prova_superato (by execution segment, not by position).
  scartata   anticipo_scartato + prima_divisione (work thrown away by the mechanism).
  resto      alternative_x + chiuso_da_altro_lavoro + altro (useful search not in the proof).
  duplicata  NOT MEASURABLE TODAY (no per-position record across jobs). Shown as "n.m."; the
             column `rifatte` gives the only proxy (continuazione.espansioni_rifatte, the replayed
             prefix of restarted chains, valid only because jobs are deterministic).

Worker CPU is split among prova/scartata/resto in proportion to physical expansions
(assumption: same CPU per expansion in every category). Without accounting (no spreco.json)
only ferma and verifica are given; the others are "-".
Wall times are meaningful only for runs alone on an empty node (`soli` = 1 in misura.json).

Untrusted measurement tool: reads JSON files only, writes only the given outputs.
"""

import argparse
import json
import os
import shlex
import sys

COLONNE = ["corsa", "bersaglio", "P", "larghezza", "soli", "esito", "certificato", "parete_s", "core_s",
           "cpu_s", "cpu_stimata_s", "espansioni_M", "ferma", "verifica", "prova", "scartata", "resto", "duplicata",
           "rifatte", "slot_liberi", "carico0", "opzioni_extra"]


def leggi(p):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def larghezza(meta):
    """Logical width: the last --processi of crea (minipilota passes P first, extra options after)."""
    w = meta.get("P")
    t = shlex.split(meta.get("crea_opzioni") or "")
    for i, x in enumerate(t[:-1]):
        if x == "--processi":
            w = int(t[i + 1])
    return w


def num(d, *chiavi, default=0.0):
    for k in chiavi:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d if isinstance(d, (int, float)) else default


def cpu_traccia(cartella):
    """Worker CPU from the trace: user+sys of EVERY `fine` event (decided and run-ahead jobs; the
    `lavori` block of riassunto.json leaves run-ahead jobs out), plus an estimate for jobs killed
    without a `fine` (run end, stopped run-ahead): their physical expansions (`espansioni_fisiche`,
    accounting on) times the CPU per expansion of the jobs that did finish.
    Returns (measured, estimated) or None without a trace."""
    import gzip
    p = os.path.join(cartella, "traccia.tsv.gz")
    if not os.path.exists(p):
        return None
    cpu, esp = {}, {}
    try:
        with gzip.open(p, "rt") as f:
            for r in f:
                c = r.rstrip("\n").split("\t")
                if len(c) > 5 and c[1] == "fine":
                    try:
                        cpu[c[2]] = cpu.get(c[2], 0.0) + float(c[4]) + float(c[5])
                    except ValueError:
                        pass
                elif len(c) > 3 and c[1] == "espansioni_fisiche":
                    try:
                        esp[c[2]] = esp.get(c[2], 0) + int(c[3])
                    except ValueError:
                        pass
    except (OSError, EOFError):
        return None
    misurata = sum(cpu.values())
    e_fin = sum(v for k, v in esp.items() if k in cpu)
    e_kill = sum(v for k, v in esp.items() if k not in cpu)
    c_fin = sum(v for k, v in cpu.items() if k in esp)
    stimata = c_fin / e_fin * e_kill if e_fin and c_fin else 0.0
    return misurata, stimata


def riga(percorso):
    r = leggi(percorso)
    if not r or "meta" not in r:
        return None
    cartella = os.path.dirname(percorso)
    meta = r["meta"]
    misura = leggi(os.path.join(os.path.dirname(cartella), "misura.json")) or {}
    spreco = leggi(os.path.join(cartella, "spreco.json"))
    P = meta.get("P") or 0
    wall = float(meta.get("wall") or 0.0)
    C = P * wall
    tr = cpu_traccia(cartella)
    cpu_stimata = 0.0
    if tr:
        cpu_lav, cpu_stimata = tr
        cpu_lav += cpu_stimata
    else:
        cpu_lav = num(r, "lavori", "somma", "user") + num(r, "lavori", "somma", "sys")
    cpu_ver = sum(num(r, "verifiche", k, "user") + num(r, "verifiche", k, "sys")
                  for k in (r.get("verifiche") or {}))
    rap = meta.get("rapporto") or {}
    esito = rap.get("esito") or "-"
    if meta.get("scaduto") and esito not in ("NON_PERDE", "PERDE"):
        esito = "aperto (tetto %s min)" % meta.get("minuti")
    ver = (r.get("verifica_isolata") or {}).get("verdetto")
    out = {"corsa": os.path.relpath(cartella), "bersaglio": meta.get("nome"), "P": P,
           "larghezza": larghezza(meta), "soli": misura.get("soli", "?"), "esito": esito,
           "certificato": ver or "-", "parete_s": round(wall, 1), "core_s": round(C), "cpu_s": round(cpu_lav + cpu_ver),
           "cpu_stimata_s": round(cpu_stimata),
           "carico0": misura.get("carico_iniziale", "?"), "opzioni_extra": misura.get("opzioni_extra", "")}
    rifatte = num(r, "continuazione", "espansioni_rifatte")
    fatte = num(r, "continuazione", "espansioni_fatte") or num(r, "lavori", "somma", "espansioni")
    out["slot_liberi"] = num(r, "programmazione", "frazione_libera", default=None)
    if not C:
        return out
    out["ferma"] = max(0.0, 1.0 - (cpu_lav + cpu_ver) / C)
    out["verifica"] = cpu_ver / C
    out["duplicata"] = "n.m."
    out["rifatte"] = rifatte / fatte if fatte else None
    if spreco and spreco.get("espansioni_fisiche"):
        cat = spreco.get("categorie") or {}
        fis = float(spreco["espansioni_fisiche"])
        quota = cpu_lav / C / fis
        out["prova"] = (cat.get("prova_finale", 0) + cat.get("ignoto_prova_superato", 0)) * quota
        out["scartata"] = (cat.get("anticipo_scartato", 0) + cat.get("prima_divisione", 0)) * quota
        out["resto"] = (cat.get("alternative_x", 0) + cat.get("chiuso_da_altro_lavoro", 0) + cat.get("altro", 0)) * quota
        out["espansioni_M"] = round(fis / 1e6)
        if not spreco.get("contabilita_completa", False):
            out["esito"] += " (contabilita' incompleta)"
    else:
        out["espansioni_M"] = round(fatte / 1e6) if fatte else "-"
    return out


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return "%.1f%%" % (100 * v) if v <= 1.0 else "%.1f" % v
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cartelle", nargs="+")
    ap.add_argument("--md")
    ap.add_argument("--tsv")
    ap.add_argument("--json")
    a = ap.parse_args()
    righe = []
    for c in a.cartelle:
        for d, _, fs in sorted(os.walk(c)):
            if "riassunto.json" in fs:
                x = riga(os.path.join(d, "riassunto.json"))
                if x:
                    righe.append(x)
    righe.sort(key=lambda x: (str(x["bersaglio"]), x["P"], x["corsa"]))
    pct = {"ferma", "verifica", "prova", "scartata", "resto", "rifatte", "slot_liberi"}
    md = ["| " + " | ".join(COLONNE) + " |", "|" + "---|" * len(COLONNE)]
    for x in righe:
        md.append("| " + " | ".join(fmt(x.get(k)) if k in pct else str(x.get(k, "-")) for k in COLONNE) + " |")
    md.append("")
    md.append("ferma+verifica+prova+scartata+resto = 100% of P x wall when accounting is on; "
              "duplicata is not measurable today (rifatte = only proxy). Wall times are valid only where soli = 1.")
    testo = "\n".join(md) + "\n"
    sys.stdout.write(testo)
    if a.md:
        with open(a.md, "w") as f:
            f.write(testo)
    if a.tsv:
        with open(a.tsv, "w") as f:
            f.write("\t".join(COLONNE) + "\n")
            for x in righe:
                f.write("\t".join(str(x.get(k, "")) for k in COLONNE) + "\n")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(righe, f, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
