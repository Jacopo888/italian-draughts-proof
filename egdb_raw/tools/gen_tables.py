#!/usr/bin/env python3
"""Generates the embedded tables of egdb_raw from the analysis files.

Usage (from the repository root, Python 3.8+, standard library only):

    python3 -I egdb_raw/tools/gen_tables.py

Inputs (read only, never modified; third_party/ is not in the git repository):

    third_party/kingsrow_italian/analisi/kr_tun_tables.py        Tunstall catalog extracted from
                                                                 egdb64.dll (VA 0x18005b2b0, 0x18004a3d0)
    third_party/kingsrow_italian/analisi/crc_italian_wld_tun.txt CRC table of type 10 (VA 0x18006a900)
    third_party/kingsrow_italian/analisi/crc_tables.txt          raw dump of all CRC tables (cross-check)
    third_party/kingsrow_italian/analisi/fette_e_file.tsv        slices, files, sizes (prototype)
    third_party/kingsrow_italian/analisi/vettori_italiani.tsv    377 test vectors (prototype columns)
    third_party/egdb_library/estratto/egdb_example/egdb_example.cpp
                                                                 the same vectors with Gilbert's bitboards

Outputs (commit-ready):

    egdb_raw/src/generated/tables.hpp
    egdb_raw/src/generated/tunstall_tables.cpp
    egdb_raw/src/generated/crc_table.cpp
    egdb_raw/tests/data/slices.tsv
    egdb_raw/tests/data/vectors.tsv

Every output records the SHA-256 of the inputs it was made from. The data are only
re-formatted: numbers are copied, never recomputed. The script parses the Python
table file as data (ast.literal_eval and a hex string), it does not execute it.
"""
import ast
import hashlib
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANA = os.path.join(ROOT, 'third_party', 'kingsrow_italian', 'analisi')
EXAMPLE = os.path.join(ROOT, 'third_party', 'egdb_library', 'estratto', 'egdb_example', 'egdb_example.cpp')
OUT_SRC = os.path.join(ROOT, 'egdb_raw', 'src', 'generated')
OUT_DATA = os.path.join(ROOT, 'egdb_raw', 'tests', 'data')


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def fail(msg):
    sys.stderr.write('gen_tables: ' + msg + '\n')
    sys.exit(1)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', newline='\n') as f:
        f.write(text)
    print('wrote', rel(path))


# ---------------------------------------------------------------- Tunstall tables
def load_tunstall():
    path = os.path.join(ANA, 'kr_tun_tables.py')
    text = open(path, encoding='ascii').read()
    m_rl = re.search(r'^RUNLENGTH = (\[.*\])$', text, re.M)
    m_vo = re.search(r'^VALUE_RUNS_OFF = (\[.*\])$', text, re.M)
    m_vr = re.search(r"^VALUE_RUNS = bytes\.fromhex\('([0-9a-f]*)'\)$", text, re.M)
    if not (m_rl and m_vo and m_vr):
        fail('unexpected layout of ' + rel(path))
    rl = ast.literal_eval(m_rl.group(1))
    vo = ast.literal_eval(m_vo.group(1))
    vr = bytes.fromhex(m_vr.group(1))
    if len(rl) != 30 or len(vo) != 30 or any(len(x) != 256 for x in rl + vo):
        fail('catalog must be 30 x 256')
    for t in range(30):
        for c in range(256):
            if not (1 <= rl[t][c] <= 0xFFFF) or not (0 <= vo[t][c] <= 0xFFFF):
                fail('value out of uint16 range at %d,%d' % (t, c))
            off, tot = vo[t][c], 0
            while tot < rl[t][c]:
                if off + 2 >= len(vr):
                    fail('run list leaves VALUE_RUNS at %d,%d' % (t, c))
                ln = vr[off + 1] | (vr[off + 2] << 8)
                if ln == 0 or vr[off] > 2:
                    fail('bad run at %d,%d' % (t, c))
                tot += ln
                off += 3
            if tot != rl[t][c]:
                fail('run lengths do not sum to RUNLENGTH at %d,%d' % (t, c))
    return path, rl, vo, vr


def fmt_rows(values, per_line, width):
    lines = []
    for i in range(0, len(values), per_line):
        lines.append('        ' + ', '.join(('%' + str(width) + 'd') % v for v in values[i:i + per_line]) + ',')
    return '\n'.join(lines)


# ---------------------------------------------------------------- CRC table
def load_crc():
    path = os.path.join(ANA, 'crc_italian_wld_tun.txt')
    entries = []
    for line in open(path, encoding='ascii'):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2 or not re.fullmatch(r'db\d+(-\d{4})?\.(cpr1|idx1)', parts[0]) \
                or not re.fullmatch(r'[0-9a-f]{8}', parts[1]):
            fail('bad line in %s: %r' % (rel(path), line))
        entries.append((parts[0], int(parts[1], 16)))
    if len(entries) != 192:
        fail('expected 192 CRC entries, found %d' % len(entries))
    # cross-check against the raw dump: the 192 entries that follow "TABLE at 18006a900"
    raw = os.path.join(ANA, 'crc_tables.txt')
    lines = open(raw, encoding='ascii').read().splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith('TABLE at 18006a900'))
    except StopIteration:
        fail('table 18006a900 not found in ' + rel(raw))
    dump = []
    for l in lines[start + 1:start + 1 + 192]:
        p = l.split()
        dump.append((p[0], int(p[1], 16)))
    if dump != entries:
        fail('crc_italian_wld_tun.txt differs from crc_tables.txt at 18006a900')
    if len(set(n for n, _ in entries)) != 192:
        fail('duplicate file names in the CRC table')
    return path, raw, entries


# ---------------------------------------------------------------- test data
def load_vectors():
    tsv = os.path.join(ANA, 'vettori_italiani.tsv')
    rows = [l.rstrip('\n').split('\t') for l in open(tsv, encoding='ascii')]
    header, rows = rows[0], rows[1:]
    if header[:2] != ['n', 'fen_canonica'] or len(header) != 9 or len(rows) != 377:
        fail('unexpected layout of ' + rel(tsv))
    src = open(EXAMPLE, encoding='latin-1').read()
    a = src.index('#ifdef ITALIAN_RULES', src.index('TEST_POSITION positions[]'))
    b = src.index('#endif', a)
    rx = re.compile(r'"([^"]+)",\s*(\d+),\s*(EGDB_BLACK|EGDB_WHITE),\s*(EGDB_\w+),\s*'
                    r'\{(0x[0-9a-fA-F]{8}),\s*(0x[0-9a-fA-F]{8}),\s*(0x[0-9a-fA-F]{8})\}')
    ex = rx.findall(src[a:b])
    if len(ex) != 377:
        fail('expected 377 Italian vectors in egdb_example.cpp, found %d' % len(ex))
    out = ['# Generated by egdb_raw/tools/gen_tables.py from',
           '#   %s (sha256 %s)' % (rel(tsv), sha(tsv)),
           '#   %s (sha256 %s)' % (rel(EXAMPLE), sha(EXAMPLE)),
           '# Test positions of egdb_example.cpp (#ifdef ITALIAN_RULES) with known values.',
           '# black/white/king: Gilbert\'s EGDB_NORMAL bitboards, copied from egdb_example.cpp.',
           '# slice/file/subslice/index: computed by the Python prototype (vettori_italiani.tsv).',
           '# n\tfen_canonical\tfen_original\tpieces\tto_move\tvalue\tblack\twhite\tking\tslice\tfile\tsubslice\tindex']
    for row, e in zip(rows, ex):
        n, fen_c, fen_o, pieces, value, sl, fname, sub, idx = row
        fen, npc, color, val, bl, wh, kg = e
        if fen != fen_o or int(npc) != int(pieces) or val != 'EGDB_' + value:
            fail('vector %s differs between the two sources' % n)
        out.append('\t'.join([n, fen_c, fen_o, pieces, 'B' if color == 'EGDB_BLACK' else 'W', value,
                              bl.lower(), wh.lower(), kg.lower(), sl, fname, sub, idx]))
    return tsv, '\n'.join(out) + '\n'


def load_slices():
    tsv = os.path.join(ANA, 'fette_e_file.tsv')
    rows = [l.rstrip('\n').split('\t') for l in open(tsv, encoding='ascii')]
    if rows[0] != ['pezzi', 'file', 'bm', 'bk', 'wm', 'wk', 'posizioni_per_colore', 'sottofette'] or len(rows) != 211:
        fail('unexpected layout of ' + rel(tsv))
    out = ['# Generated by egdb_raw/tools/gen_tables.py from %s (sha256 %s)' % (rel(tsv), sha(tsv)),
           '# Normalised slices 2..10 pieces with file, size and number of 2^31 subslices (prototype).',
           '# pieces\tfile\tbm\tbk\twm\twk\tpositions\tsubslices']
    out += ['\t'.join(r) for r in rows[1:]]
    return tsv, '\n'.join(out) + '\n'


def main():
    tun_path, rl, vo, vr = load_tunstall()
    crc_path, crc_raw, crc = load_crc()

    origin = ('// Origin: extracted by static reading of egdb64.dll (Kingsrow Italian 1.19e, SHA-256\n'
              '// eb3dadda930cd421...) with third_party/kingsrow_italian/analisi/*.py; see\n'
              '// docs/FORMATO_EGDB.md 5.4 (Tunstall catalog) and 2.3 / A10 (CRC table).\n')

    write(os.path.join(OUT_SRC, 'tables.hpp'), '''// GENERATED by egdb_raw/tools/gen_tables.py -- do not edit.
%s// Declarations of the tables compiled into egdb_raw (they are not in the database files).
#pragma once

#include <cstddef>
#include <cstdint>

namespace egdb_raw::tables {

inline constexpr int kNumCatalogs = 30;

// RUNLENGTH[cat][code]: number of positions represented by the code byte (FORMATO_EGDB.md 5.2).
extern const std::uint16_t kRunLength[kNumCatalogs][256];
// VALUE_RUNS_OFF[cat][code]: offset of the code's run list in kValueRuns (5.3).
extern const std::uint16_t kValueRunsOff[kNumCatalogs][256];
// VALUE_RUNS: triples (virtual value, length low byte, length high byte) (5.3, 5.4).
extern const std::uint8_t kValueRuns[];
extern const std::size_t kValueRunsSize;

// CRC-32 table of the type-10 files (VA 0x18006a900): name and CRC of the whole file.
struct CrcEntry {
    const char* name;
    std::uint32_t crc;
};
inline constexpr std::size_t kNumCrcEntries = 192;
extern const CrcEntry kCrcTable[kNumCrcEntries];

}  // namespace egdb_raw::tables
''' % origin)

    body = ['// GENERATED by egdb_raw/tools/gen_tables.py -- do not edit.', origin.rstrip('\n'),
            '// Source: %s' % rel(tun_path), '//   sha256 %s' % sha(tun_path),
            '// Checked by the generator: 30 x 256 entries; for every code the run lengths of its run list',
            '// sum to RUNLENGTH; every virtual value is 0, 1 or 2.',
            '#include "tables.hpp"', '', 'namespace egdb_raw::tables {', '',
            'const std::uint16_t kRunLength[kNumCatalogs][256] = {']
    for t in range(30):
        body.append('    {  // catalog %d' % t)
        body.append(fmt_rows(rl[t], 16, 5))
        body.append('    },')
    body.append('};')
    body.append('')
    body.append('const std::uint16_t kValueRunsOff[kNumCatalogs][256] = {')
    for t in range(30):
        body.append('    {  // catalog %d' % t)
        body.append(fmt_rows(vo[t], 16, 5))
        body.append('    },')
    body.append('};')
    body.append('')
    body.append('const std::uint8_t kValueRuns[] = {')
    body.append(fmt_rows(list(vr), 24, 3))
    body.append('};')
    body.append('const std::size_t kValueRunsSize = sizeof(kValueRuns);')
    body.append('static_assert(sizeof(kValueRuns) == %d);' % len(vr))
    body.append('')
    body.append('}  // namespace egdb_raw::tables')
    write(os.path.join(OUT_SRC, 'tunstall_tables.cpp'), '\n'.join(body) + '\n')

    body = ['// GENERATED by egdb_raw/tools/gen_tables.py -- do not edit.', origin.rstrip('\n'),
            '// Source: %s' % rel(crc_path), '//   sha256 %s' % sha(crc_path),
            '// Cross-checked against the raw dump %s (TABLE at 18006a900, first 192 entries)' % rel(crc_raw),
            '//   sha256 %s' % sha(crc_raw),
            '// CRC = standard CRC-32 (IEEE, as zlib.crc32) of the whole file, in the order of the DLL table.',
            '#include "tables.hpp"', '', 'namespace egdb_raw::tables {', '',
            'const CrcEntry kCrcTable[kNumCrcEntries] = {']
    for name, c in crc:
        body.append('    {"%s", 0x%08xu},' % (name, c))
    body.append('};')
    body.append('')
    body.append('}  // namespace egdb_raw::tables')
    write(os.path.join(OUT_SRC, 'crc_table.cpp'), '\n'.join(body) + '\n')

    _, text = load_slices()
    write(os.path.join(OUT_DATA, 'slices.tsv'), text)
    _, text = load_vectors()
    write(os.path.join(OUT_DATA, 'vectors.tsv'), text)


if __name__ == '__main__':
    main()
