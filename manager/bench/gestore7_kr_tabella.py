"""Table of the Kingsrow measure (docs/worklog/ALTERNATIVES_OF_X.md, "Kingsrow on the hard exits").

    python3 manager/bench/gestore7_kr_tabella.py --larghezza 7 _cluster/gestore7/37096 \
        --larghezza 28 _cluster/gestore7b/37073 [--oracolo FILE]

For every target and variant (B, A, O, K; other tags are listed too): outcome, certificate verdict,
core-seconds occupied (CPU received by the workers) and allotted, physical expansions, wall minutes,
idle slots. Per target and width it applies the declared reading rule to O and K against A and B.
With --oracolo, it counts the positions of the O and K runs that have no score in that file.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "ordine_mosse"))


def corse(radice):
    out = {}
    for d in sorted(Path(radice).iterdir()):
        if not d.is_dir() or "-" not in d.name:
            continue
        t, v = d.name.rsplit("-", 1)
        r = d / t / "riassunto.json"
        if not r.exists():
            out[(t, v)] = None
            continue
        j = json.loads(r.read_text())
        p = j.get("programmazione", {})
        s = json.loads((d / t / "spreco.json").read_text()) if (d / t / "spreco.json").exists() else {}
        rap = j["meta"]["rapporto"]
        out[(t, v)] = dict(
            esito=rap.get("esito", "-"), verifica=(j.get("verifica_isolata") or {}).get("verdetto", "-"),
            occupati=p.get("occupati_s", 0.0), assegnati=p.get("slot_s", 0.0), minuti=p.get("durata_s", 0.0) / 60,
            liberi=p.get("frazione_libera", 0.0), fisiche=s.get("espansioni_fisiche", 0) / 1e9,
            lavori=j.get("lavori", {}).get("n"), P=j["meta"].get("P"), cartella=d / t)
    return out


def regola(base, altre):
    """Declared rule: real if >= 10% in the same direction on every target, none if < 5% or mixed."""
    d = [(a - b) / b for a, b in zip(altre, base) if a and b]
    if not d:
        return "-"
    if all(x <= -0.10 for x in d):
        return "risparmio reale"
    if all(x >= 0.10 for x in d):
        return "costo reale"
    if all(abs(x) < 0.05 for x in d) or min(d) < 0 < max(d):
        return "nessun effetto"
    return "indeciso"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--larghezza", action="append", nargs=2, metavar=("L", "CARTELLA"), required=True)
    ap.add_argument("--oracolo", type=Path)
    a = ap.parse_args()
    print("| larghezza | bersaglio | variante | esito | verifica | core-s occupati | core-s assegnati | "
          "esp. fisiche G | minuti | slot liberi |")
    print("|---|---|---|---|---|---:|---:|---:|---:|---|")
    tutte = {}
    for larg, cart in a.larghezza:
        for (t, v), r in corse(cart).items():
            tutte[(larg, t, v)] = r
            if r is None:
                print(f"| {larg} | {t} | {v} | senza riassunto | | | | | | |")
                continue
            print(f"| {larg} | {t} | {v} | {r['esito']} | {r['verifica']} | {r['occupati']:.0f} | "
                  f"{r['assegnati']:.0f} | {r['fisiche']:.2f} | {r['minuti']:.1f} | {r['liberi']:.0%} |")
    print()
    chiusa = lambda r: r is not None and r["esito"] in ("NON_PERDE", "PERDE") and r["verifica"] == "VALIDO"
    for larg in sorted({k[0] for k in tutte}):
        bersagli = sorted({k[1] for k in tutte if k[0] == larg})
        for v in ("O", "K"):
            for rif in ("A", "B"):
                coppie = [(tutte.get((larg, t, rif)), tutte.get((larg, t, v))) for t in bersagli]
                coppie = [(x, y) for x, y in coppie if x and y]
                if not coppie:
                    continue
                meno = sum(chiusa(x) and not chiusa(y) for x, y in coppie)
                base = [x["occupati"] for x, y in coppie if chiusa(x) and chiusa(y)]
                alt = [y["occupati"] for x, y in coppie if chiusa(x) and chiusa(y)]
                print(f"larghezza {larg}: {v} contro {rif}, core-s occupati su {len(base)} bersagli chiusi da "
                      f"entrambi: {regola(base, alt)}" + (f"; {meno} chiuse in meno" if meno else ""))
    if a.oracolo:
        import oracolo_x
        punti = {r.split()[1] for r in a.oracolo.read_text().splitlines() if r.startswith("pos ")}
        for (larg, t, v), r in sorted(tutte.items()):
            if r and v in ("O", "K"):
                p = oracolo_x.posizioni(r["cartella"])
                print(f"larghezza {larg} {t} {v}: posizioni di X divise {len(p)}, senza punteggio "
                      f"{len(p - punti)}")


if __name__ == "__main__":
    main()
