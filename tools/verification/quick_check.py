#!/usr/bin/env python3
"""quick_check.py -- check a downloaded SUBSET of the certificate files in minutes, without the endgame database.

    python3 tools/verification/quick_check.py [--manifest certificates/MANIFEST.tsv] <folder> [<folder> ...]
    python3 tools/verification/quick_check.py --suggest [N]

Needs only Python 3.8+ (standard library); runs on Linux, macOS and Windows; builds nothing.

<folder> holds any certificate files you downloaded (for example the two principals and a few binary files), flat,
with their published names. For every file it checks:

  * the name is <64 hex digits>.txt or .bin and is listed in certificates/MANIFEST.tsv; the size equals the manifest;
  * text file (a principal): its SHA-256 (after CR LF -> LF) equals its name; it is one of the two published
    principals; its header is exactly the claim (CERTIFICATO 1, istanza dama, tipo NON_PERDE, obiettivo W or B,
    radice = the initial position, regole = the rules digest, database kingsrow2 = the database identity); it has no
    comments; its `rif` lines are numbered 1, 2, ... and name exactly the binary files that the manifest lists for
    that side (so the manifest's file list is the one fixed by the principal's digest); one `uscita` per `rif`; the
    number of records equals the manifest;
  * binary file: magic DAMACERT; header fields (format 1, instance 1, type NON_PERDE, goal = the side the manifest
    gives, database kingsrow2 with the database identity, rules digest, Bk = 65,536, offsets and total length
    consistent with the file size, no references as in every binary file of the real proof); the SHA-256 of the
    header; the SHA-256 of every block of every section; the trailer FINECERT; the final 32 bytes equal the SHA-256
    of all the bytes before them and equal the name; the number of node records equals the manifest.

What a PASS means: the files you have are byte for byte the published ones, and they declare the claimed statement
(rules, database, goal, root). What it does NOT mean: that the closure is a valid proof. Validity (every move legal,
every reply of the opponent covered, every leaf agreeing with the database, no losing cycle) is established only by
running a checker on the whole closure with the database: VERIFICATION_GUIDE.md 3.4 (dama_verify) and 3.5 (sc5).

--suggest [N] prints the two principals and the N smallest binary files of each side (default 3), with sizes, as a
small download list.

Last line: "QUICK CHECK: PASS" (exit 0) or "QUICK CHECK: FAIL (<n> problems)" (exit 1); exit 2 = wrong usage.
"""
import argparse
import hashlib
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
DEFAULT_MANIFEST = os.path.normpath(os.path.join(HERE, '..', '..', 'certificates', 'MANIFEST.tsv'))
PRINCIPAL = {'white': 'ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139',
             'black': 'b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234'}
GOAL = {'white': 'W', 'black': 'B'}
RULES = '8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f'
DB_ID = '98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985'
ROOT = 'W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'
BK = 65536
EXAMPLE_PRINCIPAL = {'white': '2ff9f5baa3db83d169dd934114de66d7f0b8b0adf2b101815f30cf00dcd3af32',
                     'black': '77af7780a3ded492f8d01847931c9e363bab3ea5baf6380c35eda6f7c6c0152e'}
NAME = re.compile(r'^([0-9a-f]{64})\.(txt|bin)$')
CHUNK = 1 << 22


def read_manifest(path):
    rows = {}
    with open(path, encoding='ascii') as f:
        head = f.readline().rstrip('\n').split('\t')
        if head != ['side', 'file', 'bytes', 'records']:
            raise SystemExit('unexpected manifest header in %s' % path)
        for line in f:
            side, name, size, records = line.rstrip('\n').split('\t')
            rows[name] = (side, int(size), int(records))
    return rows


class Report:
    def __init__(self):
        self.problems = 0

    def ok(self, msg):
        print('PASS  ' + msg)

    def bad(self, msg):
        print('FAIL  ' + msg)
        self.problems += 1

    def check(self, cond, msg_ok, msg_bad):
        self.ok(msg_ok) if cond else self.bad(msg_bad)
        return cond


def check_text(path, name, digest, side, records, manifest, rep):
    with open(path, 'rb') as f:
        data = f.read().replace(b'\r\n', b'\n')
    d = hashlib.sha256(data).hexdigest()
    if not rep.check(d == digest, '%s: SHA-256 (CR LF -> LF) equals its name' % name,
                     '%s: SHA-256 is %s, not its name' % (name, d)):
        return
    if not rep.check(digest == PRINCIPAL.get(side), '%s: it is the published principal of %s' % (name, side),
                     '%s: not the published principal of %s' % (name, side)):
        return
    try:
        text = data.decode('ascii')
    except UnicodeDecodeError:
        rep.bad('%s: bytes outside ASCII' % name)
        return
    rep.check('#' not in text, '%s: no comments' % name, '%s: contains # comments (not expected)' % name)
    lines = [l.split() for l in text.split('\n')]
    lines = [l for l in lines if l]
    hdr = []
    i = 0
    while i < len(lines) and lines[i][0] not in ('rif', 'uscita', 'scelta', 'tutte', 'foglia', 'fine'):
        hdr.append(lines[i])
        i += 1
    hdr = [h for h in hdr if h[0] not in ('nome', 'generatore')]
    want = [['CERTIFICATO', '1'], ['istanza', 'dama'], ['tipo', 'NON_PERDE'], ['obiettivo', GOAL[side]],
            ['radice', ROOT], ['regole', RULES], ['database', 'kingsrow2', DB_ID] if DB_ID else ['database', 'nessuno']]
    rep.check(hdr == want, '%s: header = NON_PERDE %s from %s, rules %s..., database %s'
              % (name, GOAL[side], ROOT, RULES[:8], DB_ID[:8] + '...' if DB_ID else 'none'),
              '%s: header differs from the claim: %s' % (name, hdr))
    rifs, kinds = [], {'uscita': 0, 'scelta': 0, 'tutte': 0, 'foglia': 0}
    seq_ok = True
    for l in lines[i:]:
        if l[0] == 'rif':
            if len(l) != 6 or l[1] != str(len(rifs) + 1) or not l[2].startswith('sha256:') or l[3] != 'NON_PERDE' \
                    or l[4] != GOAL[side]:
                seq_ok = False
            rifs.append(l[2][len('sha256:'):])
        elif l[0] in kinds:
            kinds[l[0]] += 1
    rep.check(seq_ok, '%s: %d rif lines numbered 1..%d, all NON_PERDE %s' % (name, len(rifs), len(rifs), GOAL[side]),
              '%s: malformed or misnumbered rif lines' % name)
    want_bins = sorted(n[:-4] for n, (s, _, _) in manifest.items() if s == side and n.endswith('.bin'))
    rep.check(sorted(rifs) == want_bins,
              '%s: its references name exactly the %d binary files the manifest lists for %s' % (name, len(want_bins), side),
              '%s: references and manifest differ (%d referenced, %d listed)' % (name, len(rifs), len(want_bins)))
    rep.check(kinds['uscita'] == len(rifs), '%s: one uscita per reference' % name,
              '%s: %d uscita lines for %d references' % (name, kinds['uscita'], len(rifs)))
    n = kinds['scelta'] + kinds['tutte'] + kinds['foglia']
    rep.check(n == records, '%s: %d records, as in the manifest' % (name, n),
              '%s: %d records, the manifest says %d' % (name, n, records))


def check_binary(path, name, digest, side, size, records, rep):
    total = os.path.getsize(path)
    with open(path, 'rb') as f:
        h = f.read(256)
        if len(h) < 256 or h[:8] != b'DAMACERT':
            rep.bad('%s: no DAMACERT header' % name)
            return
        allhash = hashlib.sha256(h)
        ver, inst, typ, goal, canon, dbt = struct.unpack('>HBBBBB', h[8:15])
        R, U, M = struct.unpack('>QQQ', h[128:152])
        bk, = struct.unpack('>I', h[152:156])
        o_ref, o_exit, o_node, length = struct.unpack('>QQQQ', h[160:192])
        fields = (ver == 1 and inst == 1 and typ == 1 and goal == (0 if side == 'white' else 1) and canon == 0
                  and dbt == (1 if DB_ID else 0) and h[32:64].hex() == RULES
                  and h[96:128].hex() == (DB_ID or '00' * 32) and bk == BK and R == 0)
        rep.check(fields, '%s: header: format 1, NON_PERDE %s, rules %s..., database %s, no references'
                  % (name, GOAL[side], RULES[:8], 'kingsrow2 ' + DB_ID[:8] + '...' if DB_ID else 'none'),
                  '%s: header fields differ (version %d instance %d type %d goal %d db type %d R %d Bk %d)'
                  % (name, ver, inst, typ, goal, dbt, R, bk))
        rep.check(hashlib.sha256(h[:224]).digest() == h[224:256], '%s: header hash' % name, '%s: header hash differs' % name)

        def sect(n, L):
            return n * L + -(-n // BK) * 32
        layout = (o_ref == 256 and o_exit == o_ref + sect(R, 64) and o_node == o_exit + sect(U, 20)
                  and length == o_node + sect(M, 32) + 40 and length == total)
        if not rep.check(layout, '%s: section offsets and length consistent with the file size (%d bytes)' % (name, total),
                         '%s: inconsistent offsets or length' % name):
            return
        rep.check(M == records, '%s: %d node records, as in the manifest' % (name, M),
                  '%s: %d node records, the manifest says %d' % (name, M, records))
        badblocks = 0
        for n, L in ((R, 64), (U, 20), (M, 32)):
            left = n
            while left > 0:
                k = min(left, BK)
                remaining = k * L
                bh = hashlib.sha256()
                while remaining:
                    b = f.read(min(CHUNK, remaining))
                    if not b:
                        rep.bad('%s: file ends early' % name)
                        return
                    bh.update(b)
                    allhash.update(b)
                    remaining -= len(b)
                stored = f.read(32)
                allhash.update(stored)
                if bh.digest() != stored:
                    badblocks += 1
                left -= k
        rep.check(badblocks == 0, '%s: every block hash' % name, '%s: %d blocks with a wrong hash' % (name, badblocks))
        tr = f.read(40)
        allhash.update(tr[:8])
        rep.check(tr[:8] == b'FINECERT' and tr[8:].hex() == digest and allhash.hexdigest() == digest,
                  '%s: trailer FINECERT; final field = SHA-256 of all bytes before it = its name' % name,
                  '%s: trailer or content digest differs from the name' % name)


def suggest(manifest, n):
    print('# Download list for a quick check (file, bytes). Principals first.')
    tot = 0
    for side in ('white', 'black'):
        p = PRINCIPAL[side] + '.txt'
        print('%s/%s\t%d' % (side, p, manifest[p][1]))
        tot += manifest[p][1]
        bins = sorted((sz, nm) for nm, (s, sz, _) in manifest.items() if s == side and nm.endswith('.bin'))
        for sz, nm in bins[:n]:
            print('%s/%s\t%d' % (side, nm, sz))
            tot += sz
    print('# total %d bytes' % tot)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--manifest', default=DEFAULT_MANIFEST)
    ap.add_argument('--suggest', nargs='?', const=3, type=int, metavar='N')
    ap.add_argument('--example', action='store_true',
                    help='test mode: expect the claim of the kit example example/nodb (root W:WK29:BK4, no database) '
                         'instead of the real one; used by CI with tests/quick_check/MANIFEST.example.tsv')
    ap.add_argument('folders', nargs='*')
    a = ap.parse_args()
    if a.example:
        global ROOT, DB_ID
        PRINCIPAL.update(EXAMPLE_PRINCIPAL)
        ROOT, DB_ID = 'W:WK29:BK4', None
    manifest = read_manifest(a.manifest)
    if a.suggest is not None:
        suggest(manifest, a.suggest)
        return 0
    if not a.folders:
        ap.print_usage()
        return 2
    rep = Report()
    seen = 0
    for folder in a.folders:
        if not os.path.isdir(folder):
            print('not a folder: %s' % folder, file=sys.stderr)
            return 2
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            m = NAME.match(name)
            if not m:
                print('NOTE  %s: not a certificate file name, ignored' % name)
                continue
            seen += 1
            digest, ext = m.groups()
            if name not in manifest:
                rep.bad('%s: not in the manifest' % name)
                continue
            side, size, records = manifest[name]
            actual = os.path.getsize(path)
            if not rep.check(actual == size, '%s (%s): %d bytes, as in the manifest' % (name, side, size),
                             '%s (%s): %d bytes, the manifest says %d' % (name, side, actual, size)):
                continue
            if ext == 'txt':
                check_text(path, name, digest, side, records, manifest, rep)
            else:
                check_binary(path, name, digest, side, size, records, rep)
    if seen == 0:
        rep.bad('no certificate file found in %s' % ' '.join(a.folders))
    print('checked %d certificate files' % seen)
    if rep.problems == 0:
        print('QUICK CHECK: PASS')
        return 0
    print('QUICK CHECK: FAIL (%d problems)' % rep.problems)
    return 1


if __name__ == '__main__':
    sys.exit(main())
