"""Breakdown of one mini-pilot run (docs/worklog/CHAIN_PROFILE.md, section 2).

    analizza(stato, traccia, campioni, meta) -> dict    (used by minipilota.py)
    python3 -I -B analizza.py <riassunti.json | riassunto.json> ...   -> table

Inputs: the state folder (lavori/*/statistiche.txt, esito.txt, the final
certificate, sizes), the manager's trace (`esegui --traccia`, gestore/traccia.py)
and the samples of minipilota.py. Times in seconds, memory in MiB, disk in
bytes. Untrusted measurement tool.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gestore import durevole, foglie, pacchi  # noqa: E402


def _kv(percorso):
    out = {}
    try:
        for r in open(percorso).read().splitlines():
            k, _, v = r.partition(" ")
            out[k] = v
    except OSError:
        pass
    return out


def _kv_testo(testo):
    out = {}
    for r in (testo or "").splitlines():
        k, _, v = r.partition(" ")
        out[k] = v
    return out


class FileLavori:
    """Files of finished jobs: lavori/<id>/ or, once packed, the packs (gestore/pacchi.py)."""

    def __init__(self, stato):
        self.stato = stato
        self.pac = pacchi.Pacchi(stato, -1) if os.path.isdir(os.path.join(stato, "pacchi")) else None
        self.cache = {}

    def kv(self, lid, nome):
        p = os.path.join(self.stato, "lavori", lid, nome)
        if os.path.exists(p):
            return _kv(p)
        if self.pac is None or not self.pac.contiene(lid):
            return {}
        if lid not in self.cache:
            self.cache = {lid: self.pac.leggi(lid) or {}}
        return _kv_testo(self.cache[lid].get(nome, b"").decode("ascii", "replace"))


def _num(d, k):
    try:
        return float(d.get(k, 0))
    except ValueError:
        return 0.0


def leggi_traccia(percorso):
    ev = []
    try:
        for r in open(percorso):
            t = r.rstrip("\n").split("\t")
            if len(t) >= 2:
                ev.append((float(t[0]), t[1], t[2:]))
    except OSError:
        pass
    return ev


def certificati_citati(stato, sha):
    """sha256 of the certificates of the closure of the final certificate (references
    followed through text and binary certificates), itself included."""
    out = {sha}
    for p in foglie.chiusura(sha, lambda s: durevole.trova_certificato(os.path.join(stato, "certificati"), s)):
        out.add(os.path.splitext(os.path.basename(p))[0])
    return out


def dimensioni(stato):
    per = {}
    for d, _, fs in os.walk(stato):
        rel = os.path.relpath(d, stato).split(os.sep)[0]
        if rel == ".":
            rel = "radice"
        for f in fs:
            try:
                b = os.lstat(os.path.join(d, f)).st_size
            except OSError:
                continue
            k = per.setdefault(rel, [0, 0])
            k[0] += b
            k[1] += 1
    return per


def analizza(stato, traccia, campioni, meta):
    ev = leggi_traccia(traccia)
    P = meta.get("P", 1)
    out = {"meta": meta}
    # ---------------------------------------------------------------- jobs
    lanci, fini = {}, {}
    for t, e, c in ev:
        if e == "lancio":
            lanci.setdefault(c[0], []).append((t, c))
        elif e == "fine":
            fini.setdefault(c[0], []).append((t, c))
    lavori_dir = os.path.join(stato, "lavori")
    per_id = {}
    try:
        for d in os.listdir(lavori_dir):
            if not d.endswith(".tmp") and os.path.isdir(os.path.join(lavori_dir, d)):
                per_id[d[:16]] = d
    except OSError:
        pass
    # log: ESITO, LAVORO
    from gestore.principale import carica_stato
    logico, _ = carica_stato(stato)
    lav_log = {i: (logico.lavori[i].nodo, logico.lavori[i].modo, logico.lavori[i].budget,
                   logico.lavori[i].tentativo) for i in logico.ordine_lavori}
    esiti = logico.esiti
    radice_sha = None
    rap = meta.get("rapporto", {})
    if rap.get("certificato"):
        radice_sha = os.path.splitext(os.path.basename(rap["certificato"]))[0]
    citati = certificati_citati(stato, radice_sha) if radice_sha else set()
    somma = {k: 0.0 for k in ("wall", "user", "sys", "ricerca", "estrazione", "scrittura", "autoverifica",
                              "resto_interno", "fuori_processo", "espansioni")}
    gruppi = {}
    ultimo_tentativo = {}
    for lid, (nodo, modo, budget, tent) in lav_log.items():
        k = (nodo, modo)
        ultimo_tentativo[k] = max(ultimo_tentativo.get(k, 0), tent)
    lavori = []
    righe_lavori = []
    esp16 = {}
    rss_max = 0
    fl = FileLavori(stato)
    for lid, (nodo, modo, budget, tent) in lav_log.items():
        i16 = lid[:16]
        f = fini.get(i16, [])
        if not f:
            continue
        wall = sum(float(c[1]) for _, c in f)
        user = sum(float(c[2]) for _, c in f)
        sys_ = sum(float(c[3]) for _, c in f)
        rss = max(int(c[4]) for _, c in f)
        rss_max = max(rss_max, rss)
        s = fl.kv(lid, "statistiche.txt")
        tot = _num(s, "tempo_totale") / 1e6
        ric = _num(s, "tempo_ricerca") / 1e6
        est = _num(s, "tempo_estrazione") / 1e6
        scr = _num(s, "tempo_scrittura") / 1e6
        aut = _num(s, "tempo_autoverifica") / 1e6
        esito = esiti.get(lid, ("?", "-"))[0]
        cert = esiti.get(lid, ("?", "-"))[1]
        if esito in ("NON_PERDE", "PERDE"):
            uso = "citato" if cert in citati else "risolto_non_citato"
        elif tent < ultimo_tentativo[(nodo, modo)]:
            uso = "ripetuto"         # IGNOTO followed by a larger attempt on the same node
        else:
            uso = "ignoto_finale"    # IGNOTO at the last attempt (node split, hint, or run ended)
        r = {"wall": wall, "user": user, "sys": sys_, "ricerca": ric, "estrazione": est, "scrittura": scr,
             "autoverifica": aut, "resto_interno": max(0.0, tot - ric - est - scr - aut),
             "fuori_processo": max(0.0, wall - tot), "espansioni": _num(s, "espansioni")}
        for k in somma:
            somma[k] += r[k]
        g = gruppi.setdefault(uso, {"n": 0, "wall": 0.0, "cpu": 0.0, "espansioni": 0.0})
        g["n"] += 1
        g["wall"] += wall
        g["cpu"] += user + sys_
        g["espansioni"] += r["espansioni"]
        lavori.append((wall, esito, budget, tent, r["espansioni"], tot, rss,
                       _num(s, "figli_certificati"), _num(s, "certificato_byte") + _num(s, "figli_byte")))
        righe_lavori.append([lid[:16], nodo, modo, budget, tent, esito, uso, "%.4f" % wall, "%.4f" % user,
                             "%.4f" % sys_, rss, "%.4f" % ric, "%.4f" % est, "%.4f" % scr, "%.4f" % aut,
                             "%.4f" % tot, int(r["espansioni"]), int(_num(s, "figli_certificati")),
                             int(_num(s, "certificato_byte")), int(_num(s, "figli_byte")),
                             int(_num(s, "memoria_picco_rss")),
                             fl.kv(lid, "esito.txt").get("motivo", "-")])
        esp16[i16] = r["espansioni"]
    # ---------------------------------------------------------------- continuation (docs/worklog/JOB_CONTINUATION.md)
    # A job whose last run continued a paused session did only its budget minus the expansions
    # of the attempt it continued; a job run from the start after an unsolved attempt of the
    # same node and mode redid the expansions of that attempt (at most its own).
    continuati = {}
    for t, e, c in ev:
        if e == "esito_sessione" and len(c) >= 2:
            continuati[c[0]] = c[1] == "1"
    per_tent = {(nodo, modo, tent): lid for lid, (nodo, modo, budget, tent) in lav_log.items()}
    fatte = rifatte = 0.0
    n_cont = 0
    for lid, (nodo, modo, budget, tent) in lav_log.items():
        i16 = lid[:16]
        if i16 not in esp16:
            continue
        prev = per_tent.get((nodo, modo, tent - 1))
        e_prev = esp16.get(prev[:16], 0.0) if prev and esiti.get(prev, ("?",))[0] == "IGNOTO" else 0.0
        if continuati.get(i16):
            n_cont += 1
            fatte += max(0.0, esp16[i16] - e_prev)
        else:
            fatte += esp16[i16]
            rifatte += min(e_prev, esp16[i16])
    # Run-ahead results which never became logical jobs still cost CPU and expansions.
    # Charge them explicitly; unfinished speculative searches get a conservative bound.
    definizioni = {c[0]: (c[1], c[2], int(c[4])) for _, e, c in ev if e == "anticipo_definizione"}
    misure = {c[0]: c for _, e, c in ev if e == "anticipo_misura"}
    logici16 = {i[:16] for i in lav_log}
    tutte_esp = {(n, m, t): esp16.get(i[:16], 0) for i, (n, m, _, t) in lav_log.items()}
    tutte_esp.update({definizioni[i]: float(c[1]) for i, c in misure.items() if i in definizioni})
    scartate = cpu_scartata = 0.0
    for i, c in misure.items():
        if i in logici16 or i not in definizioni:
            continue
        n, m, t = definizioni[i]
        prev = tutte_esp.get((n, m, t - 1), 0)
        esp = float(c[1])
        delta = max(0, esp - prev) if c[2] == "1" else esp
        scartate += delta
        fatte += delta
        if c[2] != "1":
            rifatte += min(prev, esp)
        somma["user"] += float(c[3])
        somma["sys"] += float(c[4])
        cpu_scartata += float(c[3]) + float(c[4])
    limite_incompleti = sum(int(c[1]) for _, e, c in ev if e == "anticipo_incompleto")
    ses = {"continuati": n_cont, "sospesi": 0, "tenuti": 0, "abbandoni": {}, "persi": 0, "max_n": 0,
           "max_gib": 0.0, "media_n": 0.0, "media_gib": 0.0}
    t_prec, v_prec, area_n, area_g = None, (0, 0), 0.0, 0.0
    for t, e, c in ev:
        if e == "sospeso":
            ses["sospesi"] += 1
            ses["tenuti"] += 1 if c[-1] == "1" else 0
        elif e == "abbandono":
            ses["abbandoni"][c[1]] = ses["abbandoni"].get(c[1], 0) + 1
        elif e == "sessione_persa":
            ses["persi"] += 1
        elif e == "sessioni":
            if t_prec is not None:
                area_n += (t - t_prec) * v_prec[0]
                area_g += (t - t_prec) * v_prec[1] / 1048576.0
            t_prec, v_prec = t, (int(c[0]), int(c[1]))
            ses["max_n"] = max(ses["max_n"], v_prec[0])
            ses["max_gib"] = max(ses["max_gib"], round(v_prec[1] / 1048576.0, 2))
    durata = max((t for t, _, _ in ev), default=0.0)
    if t_prec is not None and durata > 0:
        area_n += (durata - t_prec) * v_prec[0]
        area_g += (durata - t_prec) * v_prec[1] / 1048576.0
        ses["media_n"] = round(area_n / durata, 2)
        ses["media_gib"] = round(area_g / durata, 2)
    out["continuazione"] = {"espansioni_fatte": fatte, "espansioni_rifatte": rifatte, "sessioni": ses,
                            "anticipo_scartate": scartate, "anticipo_cpu_scartata": cpu_scartata,
                            "anticipo_incompleti_limite": limite_incompleti}
    n = len(lavori)
    out["righe_lavori"] = righe_lavori
    out["lavori"] = {"n": n, "somma": {k: round(v, 3) for k, v in somma.items()},
                     "per_uso": {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in gruppi.items()},
                     "rss_max_mib": round(rss_max / 1024, 1),
                     "per_esito": {}, "lanci_ripetuti": sum(max(0, len(v) - 1) for v in lanci.values())}
    for l in lavori:
        out["lavori"]["per_esito"][l[1]] = out["lavori"]["per_esito"].get(l[1], 0) + 1
    if n:
        ws = sorted(l[0] for l in lavori)
        out["lavori"]["wall_mediana"] = round(ws[n // 2], 3)
        out["lavori"]["wall_p90"] = round(ws[min(n - 1, int(n * 0.9))], 3)
        out["lavori"]["wall_max"] = round(ws[-1], 3)
        out["lavori"]["fuori_processo_mediana"] = round(sorted(max(0.0, l[0] - l[5]) for l in lavori)[n // 2], 3)
        out["lavori"]["figli_certificati"] = sum(l[7] for l in lavori)
    # ---------------------------------------------------------------- checker
    ver = {}
    for t, e, c in ev:
        if e == "verifica":
            g = ver.setdefault(c[1], {"n": 0, "wall": 0.0, "user": 0.0, "sys": 0.0, "byte": 0, "rss_max_kib": 0,
                                      "non_validi": 0})
            g["n"] += 1
            g["byte"] += int(c[3])
            g["wall"] += float(c[4])
            g["user"] += float(c[5])
            g["sys"] += float(c[6])
            g["rss_max_kib"] = max(g["rss_max_kib"], int(c[7]))
            if c[8] != "VALIDO":
                g["non_validi"] += 1
    out["verifiche"] = {k: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()}
                        for k, v in ver.items()}
    # ---------------------------------------------------------------- manager
    fasi = {}
    for t, e, c in ev:
        if e == "fase":
            f = fasi.setdefault(c[0], [0, 0.0])
            f[0] += 1
            f[1] += float(c[1])
    reg = [0, 0, 0.0]
    dur = {}
    for t, e, c in ev:
        if e == "registro":
            reg[0] += 1
            reg[1] += int(c[1])
            reg[2] += float(c[2])
        elif e == "durevole":
            d = dur.setdefault(c[0], [0, 0, 0.0])
            d[0] += 1
            d[1] += int(c[1])
            d[2] += float(c[2])
    out["gestore"] = {"fasi": {k: {"n": v[0], "s": round(v[1], 3)} for k, v in fasi.items()},
                      "registro": {"gruppi": reg[0], "byte": reg[1], "s": round(reg[2], 3)},
                      "durevole": {k: {"n": v[0], "byte": v[1], "s": round(v[2], 3)} for k, v in dur.items()}}
    # ---------------------------------------------------------------- schedule: idle worker-seconds
    # Checks take slots of the pool only with --verifica parallela; with the
    # serial checks they run in the manager, outside the P worker slots.
    in_pool = "seriale" not in meta.get("esegui_opzioni", "")
    sequenza = []
    for i, (t, e, c) in enumerate(ev):
        if e == "verifica" and in_pool:
            sequenza.append((t - float(c[4]), i - 0.5, "v_inizio", c))
        sequenza.append((t, i, e, c))
    sequenza.sort()
    attivi = set()
    verifiche_attive = 0
    rimanenti = 0
    lanciati_onda = set()
    t_prec = None
    idle = {"coda_piena": 0.0, "coda_onda": 0.0, "tra_onde": 0.0}
    occupato = occ_verifiche = 0.0
    anticipi = adottati = anticipi_fermati = 0
    t_inizio = t_fine = None
    for t, _, e, c in sequenza:
        if e == "inizio" and t_inizio is None:
            t_inizio = t
        if t_inizio is None:
            continue
        if t_prec is not None:
            dt = t - t_prec
            usati = min(P, len(attivi) + verifiche_attive)
            libero = max(0, P - usati)
            occupato += dt * usati
            occ_verifiche += dt * min(verifiche_attive, P)
            if not attivi:
                idle["tra_onde"] += dt * libero
            elif rimanenti > 0:
                idle["coda_piena"] += dt * libero
            else:
                idle["coda_onda"] += dt * libero
        t_prec = t
        t_fine = t
        if e == "v_inizio":
            verifiche_attive += 1
        elif e == "verifica" and in_pool:
            verifiche_attive = max(0, verifiche_attive - 1)
        elif e == "onda":
            rimanenti = int(c[1])
            lanciati_onda = set()
        elif e == "lancio":
            attivi.add(c[0])
            if len(c) > 6 and c[6] == "anticipo":
                anticipi += 1     # launched before being planned (--anticipa si): not in a wave yet
            elif c[0] not in lanciati_onda:
                lanciati_onda.add(c[0])
                rimanenti = max(0, rimanenti - 1)
        elif e == "adozione":
            if c[0] not in lanciati_onda:
                lanciati_onda.add(c[0])
                rimanenti = max(0, rimanenti - 1)
            adottati += 1
        elif e == "fine":
            attivi.discard(c[0])
            if c[-1] == "anticipo" or c[6] == "anticipo_inutile":
                if c[6] == "anticipo_inutile":
                    anticipi_fermati += 1
            elif c[5] in ("None", "") and c[6] not in ("None", ""):
                rimanenti += 1  # interrupted: run again in the same wave
                lanciati_onda.discard(c[0])
        elif e in ("fermata_fisica", "anticipo_incompleto", "anticipo_annullato"):
            attivi.discard(c[0])
            if e == "anticipo_annullato":
                anticipi_fermati += 1
        elif e == "chiusura":
            break
    totale = (t_fine - t_inizio) * P if t_inizio is not None and t_fine is not None else 0.0
    out["programmazione"] = {"durata_s": round((t_fine - t_inizio) if t_inizio is not None else 0.0, 3),
                             "slot_s": round(totale, 1), "occupati_s": round(occupato, 1),
                             "occupati_da_verifiche_s": round(occ_verifiche, 1),
                             "liberi_s": {k: round(v, 1) for k, v in idle.items()},
                             "frazione_libera": round(sum(idle.values()) / totale, 4) if totale else None,
                             "onde": sum(1 for _, e, _ in ev if e == "onda"),
                             "anticipati": anticipi, "anticipati_adottati": adottati,
                             "anticipati_fermati": anticipi_fermati}
    # ---------------------------------------------------------------- disk
    per = dimensioni(stato)
    out["disco"] = {k: {"byte": v[0], "file": v[1]} for k, v in per.items()}
    tot_b = sum(v[0] for v in per.values())
    tot_f = sum(v[1] for v in per.values())
    out["disco_totale"] = {"byte": tot_b, "file": tot_f}
    cert_dir = os.path.join(stato, "certificati")
    cb = cc = 0
    nb = 0
    try:
        for f in os.listdir(cert_dir):
            b = os.path.getsize(os.path.join(cert_dir, f))
            nb += b
            if os.path.splitext(f)[0] in citati:
                cb += b
                cc += 1
    except OSError:
        pass
    out["certificati"] = {"file": len(os.listdir(cert_dir)) if os.path.isdir(cert_dir) else 0, "byte": nb,
                          "citati_dalla_radice": cc, "byte_citati": cb}
    out["fatti"] = len(logico.fatti)
    # ---------------------------------------------------------------- memory samples
    mem = {"picco_rss_mib": 0, "picco_pss_mib": 0, "picco_privato_mib": 0, "min_disponibile_gib": None,
           "picco_processi": 0, "cpu_media": None, "carico_max": 0.0, "per_comm_picco_rss_mib": {}}
    occ = []
    try:
        for r in open(campioni):
            c = json.loads(r)
            k = c["kib"]
            mem["picco_rss_mib"] = max(mem["picco_rss_mib"], round(k["Rss"] / 1024))
            mem["picco_pss_mib"] = max(mem["picco_pss_mib"], round(k["Pss"] / 1024))
            mem["picco_privato_mib"] = max(mem["picco_privato_mib"],
                                           round((k["Private_Dirty"] + k["Private_Clean"]) / 1024))
            d = c["mem_disponibile_kib"] / 1048576
            mem["min_disponibile_gib"] = d if mem["min_disponibile_gib"] is None else min(mem["min_disponibile_gib"], d)
            mem["picco_processi"] = max(mem["picco_processi"], c["processi"])
            mem["carico_max"] = max(mem["carico_max"], c["carico"])
            occ.append(c["cpu_occupata"])
            for comm, v in c.get("per_comm", {}).items():
                mem["per_comm_picco_rss_mib"][comm] = max(mem["per_comm_picco_rss_mib"].get(comm, 0),
                                                          round(v[1] / 1024))
            if "disco" in c:
                mem.setdefault("disco_serie", []).append((c["t"], c["disco"]["byte"], c["disco"]["file"]))
                mem["disco_picco_byte"] = max(mem.get("disco_picco_byte", 0), c["disco"]["byte"])
                mem["disco_picco_file"] = max(mem.get("disco_picco_file", 0), c["disco"]["file"])
    except (OSError, ValueError, KeyError):
        pass
    if occ:
        mem["cpu_media"] = round(sum(occ) / len(occ), 4)
    if mem["min_disponibile_gib"] is not None:
        mem["min_disponibile_gib"] = round(mem["min_disponibile_gib"], 1)
    out["memoria"] = mem
    return out


def riga(r):
    m = r["meta"]
    lav = r["lavori"]
    s = lav["somma"]
    ver = r["verifiche"]
    vw = sum(v["wall"] for v in ver.values())
    vn = sum(v["n"] for v in ver.values())
    pr = r["programmazione"]
    wall = max(1e-9, s["wall"])
    return ("%-14s %-9s %s %-8s B0=%-8d R=%d D=%d  %-9s %7.0fs  lav %5d  sec/lav %6.2f  fuori %4.0f%%  ricerca %4.0f%%"
            "  verif %5d %7.0fs  libero %5s  disco %6.1f MB %6d file" % (
                m["nome"], m.get("etichetta", ""), m["obiettivo"], m["iniz"], m["B0"], m["R"], m["D"],
                m["rapporto"].get("esito", "-"), m["wall"], lav["n"], s["wall"] / max(1, lav["n"]),
                100 * s["fuori_processo"] / wall, 100 * s["ricerca"] / wall, vn, vw,
                "%.0f%%" % (100 * pr["frazione_libera"]) if pr["frazione_libera"] is not None else "-",
                r["disco_totale"]["byte"] / 1e6, r["disco_totale"]["file"]))


def tabella(rs):
    return "\n".join(riga(r) for r in rs)


if __name__ == "__main__":
    tutti = []
    for p in sys.argv[1:]:
        d = json.load(open(p))
        tutti.extend(d if isinstance(d, list) else [d])
    print(tabella(tutti))
