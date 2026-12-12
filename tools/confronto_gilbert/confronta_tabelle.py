#!/usr/bin/env python3
"""Confronto delle tabelle di Gilbert con le nostre (punti 2 e 3 di CONFRONTO_SORGENTI_GILBERT.md).

Uso:  python3 -I confronta_tabelle.py <egdb_8x8> <analisi> <egdb_raw/src/generated> [<egdb_intl>]

Tutti i file sono letti come DATI: niente viene compilato, importato o eseguito.
  Gilbert:  egdb/tunstall_decompress_v2.txt, egdb/wld_v2_crcs.h, egdb/egdb_identify.cpp
  nostri:   analisi/kr_tun_tables.py (estratto dalla DLL; letto con ast, non importato),
            analisi/crc_italian_wld_tun.txt,
            generated/tunstall_tables.cpp e crc_table.cpp (le tabelle compilate in egdb_raw)
Uscita 0 se tutto coincide (salvo le differenze dichiarate nel rapporto), 1 altrimenti.
"""
import ast
import re
import sys

problems = []


def say(msg):
    print(msg)


def fail(msg):
    problems.append(msg)
    print("DIFFERENZA: " + msg)


def strip_c_comments(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def c_arrays(text):
    """{nome: [interi]} per ogni 'static unsigned (short|char) nome[] = { ... };'."""
    out = {}
    for m in re.finditer(r"static\s+unsigned\s+(?:short|char)\s+(\w+)\s*\[\]\s*=\s*\{(.*?)\};", text, flags=re.S):
        out[m.group(1)] = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\d+", m.group(2))]
    return out


def gilbert_tunstall(path, expect=30):
    text = strip_c_comments(open(path, encoding="latin-1").read())
    arrs = c_arrays(text)
    cat = re.search(r"DECOMPRESS_CATALOG\s+decompress_catalog_v2\s*\[\s*(\d+)\s*\]\s*=\s*\{(.*?)\};", text, flags=re.S)
    pairs = re.findall(r"\{\s*(\w+)\s*,\s*(\w+)\s*\}", cat.group(2))
    if expect is not None and (int(cat.group(1)) != expect or len(pairs) != expect):
        fail(f"catalogo di Gilbert: {cat.group(1)} voci dichiarate, {len(pairs)} coppie")
    rl = [arrs[a] for a, _ in pairs]
    vo = [arrs[b] for _, b in pairs]
    return rl, vo, arrs["value_runs_v2"], pairs


def ours_from_py(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    vals = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if isinstance(node.value, ast.Call):  # bytes.fromhex('...'): si prende solo la stringa
                f = node.value.func
                if isinstance(f, ast.Attribute) and f.attr == "fromhex" and isinstance(node.value.args[0], ast.Constant):
                    vals[name] = list(bytes.fromhex(node.value.args[0].value))
            else:
                vals[name] = ast.literal_eval(node.value)
    return vals["RUNLENGTH"], vals["VALUE_RUNS_OFF"], vals["VALUE_RUNS"]


def ours_from_cpp(path):
    text = strip_c_comments(open(path, encoding="utf-8").read())

    def grab(name):
        m = re.search(name + r"\s*(?:\[[^\]]*\])*\s*=\s*\{(.*?)\};", text, flags=re.S)
        return [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", m.group(1))]

    rl, vo, vr = grab("kRunLength"), grab("kValueRunsOff"), grab("kValueRuns")
    return [rl[i * 256:(i + 1) * 256] for i in range(30)], [vo[i * 256:(i + 1) * 256] for i in range(30)], vr


def check_runs(name, rl, vo, vr):
    """Per ogni codice: la lista di run da vo sommi a rl; valori virtuali usati; byte raggiungibili."""
    maxv, last_used, bad = 0, 0, 0
    for c in range(30):
        for code in range(256):
            off, acc = vo[c][code], 0
            while acc < rl[c][code]:
                if off + 2 >= len(vr):
                    bad += 1
                    break
                maxv = max(maxv, vr[off])
                acc += vr[off + 1] | (vr[off + 2] << 8)
                last_used = max(last_used, off + 2)
                off += 3
            if acc != rl[c][code]:
                bad += 1
    say(f"  {name}: liste di run che sommano a RUNLENGTH: {30 * 256 - bad}/{30 * 256}; "
        f"valore virtuale massimo {maxv}; ultimo byte letto di VALUE_RUNS {last_used} (lunghezza {len(vr)})")
    if bad:
        fail(f"{name}: {bad} codici con liste di run incoerenti")
    return maxv, last_used


def compare_tables(label, a, b):
    rl1, vo1, vr1 = a
    rl2, vo2, vr2 = b
    d_rl = sum(1 for c in range(30) for k in range(256) if rl1[c][k] != rl2[c][k])
    d_vo = sum(1 for c in range(30) for k in range(256) if vo1[c][k] != vo2[c][k])
    n = min(len(vr1), len(vr2))
    d_vr = sum(1 for i in range(n) if vr1[i] != vr2[i])
    say(f"  {label}: RUNLENGTH diversi {d_rl}/7680, VALUE_RUNS_OFF diversi {d_vo}/7680, "
        f"VALUE_RUNS diversi {d_vr}/{n} (lunghezze {len(vr1)} e {len(vr2)})")
    if d_rl or d_vo or d_vr:
        fail(f"{label}: tabelle diverse")
    if len(vr1) != len(vr2):
        extra = vr1[n:] if len(vr1) > n else vr2[n:]
        say(f"    byte in piu' in coda alla tabella piu' lunga: {len(extra)}" + (f" ({extra})" if len(extra) <= 16 else ""))
    return d_rl, d_vo, d_vr


def crc_gilbert(path):
    text = open(path, encoding="latin-1").read()
    m = re.search(r"wld_v2_italian_crcs\[\]\s*=\s*\{(.*?)\};", text, flags=re.S)
    return [(n, int(c, 16)) for n, c in re.findall(r'\{\s*"([^"]+)"\s*,\s*0x([0-9a-fA-F]+)\s*\}', m.group(1))]


def main():
    g8, analisi, gen = sys.argv[1], sys.argv[2], sys.argv[3]
    intl = sys.argv[4] if len(sys.argv) > 4 else None

    say("== Punto 2: cataloghi Tunstall")
    grl, gvo, gvr, pairs = gilbert_tunstall(g8 + "/egdb/tunstall_decompress_v2.txt")
    order_ok = all(a == f"runlength_t{i}_v2" and b == f"runvalues_t{i}_v2" for i, (a, b) in enumerate(pairs))
    say(f"  Gilbert: {len(grl)} cataloghi x {set(len(x) for x in grl)} codici; catalogo i = (runlength_ti, runvalues_ti): {order_ok}")
    if not order_ok:
        fail("ordine del catalogo di Gilbert non e' t0..t29")
    py = ours_from_py(analisi + "/kr_tun_tables.py")
    cpp = ours_from_cpp(gen + "/tunstall_tables.cpp")
    gil = (grl, gvo, gvr)
    check_runs("Gilbert", *gil)
    check_runs("estratte dalla DLL (kr_tun_tables.py)", *py)
    check_runs("compilate in egdb_raw (tunstall_tables.cpp)", *cpp)
    compare_tables("Gilbert vs kr_tun_tables.py", gil, py)
    compare_tables("Gilbert vs egdb_raw/src/generated", gil, cpp)
    if intl:
        try:
            irl, ivo, ivr, ipairs = gilbert_tunstall(intl + "/egdb/tunstall_decompress_v2.txt", expect=None)
            say(f"  egdb_intl: {len(ipairs)} cataloghi; si confrontano i primi 30")
            d = compare_tables("(informativo) Gilbert 8x8 vs egdb_intl 10x10", gil, (irl, ivo, ivr))
            if any(d):
                problems.pop()  # informativo: non e' un errore
        except (OSError, AttributeError, KeyError) as e:
            say(f"  egdb_intl non confrontato: {e}")

    say("== Punto 3: tabella CRC")
    g = crc_gilbert(g8 + "/egdb/wld_v2_crcs.h")
    a = [(l.split()[0], int(l.split()[1], 16)) for l in open(analisi + "/crc_italian_wld_tun.txt") if l.strip()]
    t = open(gen + "/crc_table.cpp", encoding="utf-8").read()
    m = re.search(r"kCrcTable\[[^\]]*\]\s*=\s*\{(.*)\};", t, flags=re.S)
    e = [(n, int(c, 16)) for n, c in re.findall(r'\{\s*"([^"]+)"\s*,\s*0x([0-9a-fA-F]+)u?\s*\}', m.group(1))]
    say(f"  voci: Gilbert {len(g)}, crc_italian_wld_tun.txt {len(a)}, egdb_raw {len(e)}")
    for label, other in (("crc_italian_wld_tun.txt", a), ("egdb_raw crc_table.cpp", e)):
        same_order = g == other
        dg, do = dict(g), dict(other)
        diff = sorted(n for n in set(dg) | set(do) if dg.get(n) != do.get(n))
        same = sum(1 for n in dg if do.get(n) == dg[n])
        say(f"  Gilbert vs {label}: stessi nomi e CRC {same}/{len(dg)}; "
            f"stesso ordine: {same_order}; differenze: {diff[:10]}")
        if diff:
            fail(f"CRC: {label} diverso da Gilbert in {len(diff)} nomi")
    if len(set(n for n, _ in g)) != len(g):
        fail("nomi ripetuti nella tabella di Gilbert")
    # egdb_identify.cpp: le righe italiane di tipo 10 devono avere gli stessi CRC della tabella
    ident = open(g8 + "/egdb/egdb_identify.cpp", encoding="latin-1").read()
    rows = re.findall(r'\{EGDB_KINGSROW32_ITALIAN_WLD_TUN,\s*"([^"]+)",\s*(\d+),\s*0x([0-9a-fA-F]+)\}', ident)
    dg = dict(g)
    ok = sum(1 for n, _, c in rows if dg.get(n) == int(c, 16))
    say(f"  egdb_identify.cpp, righe ITALIAN_WLD_TUN: {len(rows)}, con lo stesso CRC della tabella: {ok}")
    if ok != len(rows):
        fail("egdb_identify.cpp e wld_v2_crcs.h discordano")

    say("== Esito: " + ("tutto coincide" if not problems else f"{len(problems)} differenze"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
