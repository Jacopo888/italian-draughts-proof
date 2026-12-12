#!/usr/bin/env python3
"""Read existing cluster outputs, never certificate bytes or book positions. No local timings."""
import argparse
import ast
import json
import pathlib
import re
import statistics


def main():
    p = argparse.ArgumentParser()
    p.add_argument("uscite")
    p.add_argument("campagna")
    p.add_argument("--uscita", required=True)
    a = p.parse_args()
    out = {"chiusure": [], "singoli": [], "disco": [], "carichi": []}
    for base in (pathlib.Path(a.uscite), pathlib.Path(a.campagna)):
        for log in sorted(base.glob("*/job.log")):
            for line in log.read_text(errors="replace").splitlines():
                if "carico" in line and len(out["carichi"]) < 80:
                    out["carichi"].append([str(log), line])
        for log in sorted(base.glob("*/*.log")):
            for line in log.read_text(errors="replace").splitlines():
                if "sola chiusura: {" in line:
                    try:
                        obj = ast.literal_eval("{" + line.split("sola chiusura: {", 1)[1])
                        obj.update(file=str(log), bersaglio=line.split(":", 1)[0])
                        out["chiusure"].append(obj)
                    except (ValueError, SyntaxError):
                        pass
        for log in sorted(base.glob("*/*/registro.log")):
            sizes = {}
            for line in log.read_text().splitlines():
                t = line.split()
                if len(t) > 4 and t[1] == "CERTIFICATO":
                    sizes[t[2]] = int(t[3])
                elif len(t) > 8 and t[1] == "ESITO" and t[3:5] == ["1", "NON_PERDE"]:
                    out["singoli"].append(dict(file=str(log), byte=sizes.get(t[5]), esp=int(t[6]), sec=float(t[7])))
        for log in sorted(base.glob("*/*/*.disco.txt")):
            out["disco"].append(dict(file=str(log), testo=log.read_text()))
    # The same closure is mentioned in both job.log and target.log: count once per job/target.
    unique = {(str(pathlib.Path(r["file"]).parent), r["bersaglio"], r.get("byte")): r for r in out["chiusure"]}
    out["chiusure"] = list(unique.values())
    val = [r for r in out["chiusure"] if r.get("verdetto") == "VALIDO"]
    ratios = [r["byte"] / r["esp"] for r in out["singoli"] if r.get("byte") and r["esp"]]
    out["sintesi"] = dict(chiusure_valide=len(val),
        byte_chiusura_min_med_max=[f([r["byte"] for r in val]) for f in (min, statistics.median, max)] if val else [],
        MB_s_min_med_max=[f([r["byte"] / r["s"] / 1e6 for r in val if r.get("s")]) for f in (min, statistics.median, max)] if val else [],
        singoli=len(out["singoli"]), byte_esp_min_med_max=[f(ratios) for f in (min, statistics.median, max)] if ratios else [])
    pathlib.Path(a.uscita).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.uscita).write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out["sintesi"], indent=2))


if __name__ == "__main__":
    main()
