#!/usr/bin/env python3
"""Differential test: egdb_tool batch (C++) against the Python prototype
third_party/kingsrow_italian/analisi/kr_egdb_proto.py on random positions.

    python3 -I diff_prototype.py --tool <egdb_tool> --proto <analisi dir> --db <database dir>
                                 [--n 2000000] [--seed 1] [--workers 4] [--pigra]

Positions: valid placements (no overlap, no black man on 29..32, no white man on
1..4), both sides to move, spread over every material with 1..5 pieces per side
and at most 8 pieces in total (both orientations of every slice, so every
normalised slice and the colour swap of 3.3 are exercised), plus about 8% of
materials the database does not cover or answers without data (a side without
pieces, more than 5 pieces per side, 9 and 10 pieces).

Only the prototype's file reading is replaced (Database._read_block): it reads
the same 4096 bytes through mmap instead of open/seek/read per call. Index
function, parser, normalisation and decoding are the prototype's own code.

The prototype returns EGDB codes; they are mapped to egdb_tool's words:
-2 -> NOT_COVERED; 1/2/3 -> WIN/LOSS/DRAW; 0 -> NOT_STORED if the normalised
(slice, colour) has no BASE line (FORMATO 6), else UNKNOWN.
Exit code 0 only if every answer agrees.
"""
import argparse
import mmap
import multiprocessing as mp
import os
import random
import subprocess
import sys
import threading
import time

# Never write __pycache__ next to the prototype (third_party/ is read-only for us).
sys.dont_write_bytecode = True

NAMES = {1: 'WIN', 2: 'LOSS', 3: 'DRAW'}


def materials():
    covered, other = [], []
    for bm in range(8):
        for bk in range(8):
            for wm in range(8):
                for wk in range(8):
                    nb, nw = bm + bk, wm + wk
                    if bm > 7 or wm > 7:
                        continue
                    m = (bm, bk, wm, wk)
                    if 1 <= nb <= 5 and 1 <= nw <= 5 and nb + nw <= 8:
                        covered.append(m)
                    elif nb + nw <= 10 and (nb == 0 or nw == 0 or nb > 5 or nw > 5 or nb + nw > 8):
                        other.append(m)
    return covered, other


def random_position(rng, m, color):
    bm, bk, wm, wk = m
    used = set()
    black = white = king = 0

    def place(count, allowed):
        nonlocal used
        out = 0
        for _ in range(count):
            while True:
                b = rng.randrange(32)
                if b not in used and b in allowed:
                    break
            used.add(b)
            out |= 1 << b
        return out
    bmb = place(bm, range(0, 28))
    wmb = place(wm, range(4, 32))
    bkb = place(bk, range(32))
    wkb = place(wk, range(32))
    return bmb | bkb, wmb | wkb, bkb | wkb, color


def worker(job):
    wid, n, seed, proto, dbdir, tool, lazy = job
    sys.path.insert(0, proto)
    import kr_egdb_proto as k
    maps = {}

    def read_block(self, fname, blocknum):
        mm = maps.get(fname)
        if mm is None:
            with open(self.files[fname], 'rb') as f:
                mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            maps[fname] = mm
        return mm[blocknum * k.BLOCK:(blocknum + 1) * k.BLOCK]
    k.Database._read_block = read_block
    db = k.Database(dbdir, 10, log=lambda m: None)

    rng = random.Random(seed * 1000003 + wid)
    covered, other = materials()
    positions = []
    for _ in range(n):
        m = rng.choice(other) if rng.random() < 0.08 else rng.choice(covered)
        positions.append(random_position(rng, m, rng.randrange(2)))

    proc = subprocess.Popen([tool] + (['--pigra'] if lazy else []) + ['batch', dbdir], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, bufsize=1 << 20)

    def feed():
        for (b, w, kk, col) in positions:
            proc.stdin.write(k.to_fen(b, w, kk, col) + '\n')
        proc.stdin.close()
    th = threading.Thread(target=feed)
    th.start()

    counts, slices, mism = {}, set(), []
    done = 0
    for (b, w, kk, col) in positions:
        got = proc.stdout.readline().strip()
        r = db.lookup(b, w, kk, col)
        if r == -2:
            exp = 'NOT_COVERED'
        elif r == 0:
            key, _ = k.normalized_key(b, w, kk, col)
            exp = 'UNKNOWN' if key in db.subdbs else 'NOT_STORED'
        else:
            exp = NAMES[r]
        counts[exp] = counts.get(exp, 0) + 1
        nb = k.popcount(b)
        nw = k.popcount(w)
        if 1 <= nb <= 5 and 1 <= nw <= 5 and nb + nw <= 8:
            key, _ = k.normalized_key(b, w, kk, col)
            slices.add(key)
        if got != exp:
            mism.append((k.to_fen(b, w, kk, col), exp, got))
        done += 1
        if done % 100000 == 0:
            sys.stderr.write('worker %d: %d/%d\n' % (wid, done, n))
    rest = proc.stdout.read()
    th.join()
    err = proc.stderr.read()
    rc = proc.wait()
    return dict(n=done, counts=counts, slices=slices, mism=mism, rc=rc, rest=rest, err=err)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tool', required=True)
    ap.add_argument('--proto', required=True)
    ap.add_argument('--db', required=True)
    ap.add_argument('--n', type=int, default=2000000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--pigra', action='store_true', help='egdb_tool --pigra: open the database on first use')
    a = ap.parse_args()
    t0 = time.time()
    per = [a.n // a.workers + (1 if i < a.n % a.workers else 0) for i in range(a.workers)]
    jobs = [(i, per[i], a.seed, os.path.abspath(a.proto), a.db, os.path.abspath(a.tool), a.pigra) for i in range(a.workers)]
    with mp.Pool(a.workers) as pool:
        results = pool.map(worker, jobs)
    total, counts, slices, mism, ok = 0, {}, set(), [], True
    for r in results:
        total += r['n']
        for kk, v in r['counts'].items():
            counts[kk] = counts.get(kk, 0) + v
        slices |= r['slices']
        mism += r['mism']
        if r['rc'] != 0 or r['rest'].strip():
            ok = False
            print('egdb_tool exit code %d, extra output %r, stderr %r' % (r['rc'], r['rest'][:200], r['err'][:500]))
    print('positions compared: %d (seed %d, %d workers, %.0f s)' % (total, a.seed, a.workers, time.time() - t0))
    print('values (prototype): ' + ', '.join('%s %d' % (kk, counts[kk]) for kk in sorted(counts)))
    nb_stored = len(slices)
    print('normalised (slice, side to move) pairs with <= 8 pieces reached: %d' % nb_stored)
    print('mismatches: %d' % len(mism))
    for fen, exp, got in mism[:30]:
        print('  MISMATCH %s prototype %s egdb_tool %s' % (fen, exp, got))
    if mism or total != a.n:
        ok = False
    print('DIFF OK' if ok else 'DIFF FAILED')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
