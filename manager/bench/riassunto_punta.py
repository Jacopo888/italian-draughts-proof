"""Tables of docs/worklog/ENGINE_DIAGNOSIS.md from the folders written by minipilota.py.

    python3 -I -B manager/bench/riassunto_punta.py <folder with riassunti.json> [...]

One line per (target, run): outcome, wall seconds, jobs, expansions done (a continued
job counts only what it added), expansions redone (jobs run again from the start after an
unsolved attempt), CPU of the workers (user + system, reporters included), CPU
microseconds per expansion done, idle share of the slots, paused sessions (maximum
number and GiB), peak PSS of the manager's process tree.  Reads only the JSON summaries:
never runs anything.
"""

import json
import os
import sys


def righe(cartelle):
    out = []
    for c in cartelle:
        f = os.path.join(c, "riassunti.json")
        if not os.path.exists(f):
            continue
        for r in json.load(open(f)):
            m = r["meta"]
            cont = r.get("continuazione", {})
            ses = cont.get("sessioni", {})
            som = r["lavori"]["somma"]
            fatte = cont.get("espansioni_fatte", som["espansioni"])
            cpu = som["user"] + som["sys"]
            out.append({
                "obiettivo": m["nome"], "corsa": m["etichetta"], "esito": m["rapporto"].get("esito", "-"),
                "scaduto": m["scaduto"], "wall": m["wall"], "lavori": r["lavori"]["n"],
                "fatte": fatte, "rifatte": cont.get("espansioni_rifatte", 0.0), "cpu": cpu, "sys": som["sys"],
                "us_per_esp": 1e6 * cpu / fatte if fatte else 0.0,
                "liberi": r.get("programmazione", {}).get("frazione_libera", 0.0),
                "sessioni_n": ses.get("max_n", 0), "sessioni_gib": ses.get("max_gib", 0.0),
                "abbandoni": ses.get("abbandoni", {}), "pss_gib": r["memoria"]["picco_pss_mib"] / 1024.0,
                "carico": r["memoria"].get("carico_max", 0.0),
                "per_esito": r["lavori"].get("per_esito", {}),
                "verifica": (r.get("verifica_isolata") or {}).get("verdetto", "-"),
            })
    return out


def tabella(rs):
    t = ["| Obiettivo | Corsa | Esito | Tempo (s) | Lavori | Espansioni fatte | Rifatte | CPU lavoratori (s) | "
         "µs CPU / espansione | Slot liberi | Sessioni max (n / GiB) | Abbandoni per memoria | Picco PSS (GiB) | "
         "Certificato altrove |",
         "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rs:
        esito = r["esito"] + (" (tempo scaduto)" if r["scaduto"] else "")
        t.append("| %s | %s | %s | %.0f | %d | %.3g | %.3g (%.0f%%) | %.0f | %.2f | %.0f%% | %d / %.1f | %d | %.0f | %s |" % (
            r["obiettivo"], r["corsa"], esito, r["wall"], r["lavori"], r["fatte"], r["rifatte"],
            100.0 * r["rifatte"] / r["fatte"] if r["fatte"] else 0.0, r["cpu"], r["us_per_esp"], 100.0 * r["liberi"],
            r["sessioni_n"], r["sessioni_gib"], r["abbandoni"].get("memoria", 0), r["pss_gib"], r["verifica"]))
    return "\n".join(t)


def main():
    rs = righe(sys.argv[1:])
    print(tabella(rs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
