#!/usr/bin/env python3
"""Run the unchanged full worker book suite in audited, disjoint partitions.

The original main still enumerates all 12 positions, preserving the index used
for hint seeds. Only an unassigned position's first job returns None. All nine
jobs and case assertions for an assigned (position, goal) run unchanged. The
original aggregate assertion "at least one changed search" is checked over the
union, not required separately of every subset. Every partition runs B1 too.
An optional independent manager test runs alongside the parts. No budget is reduced.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


SUFFIXES = ('0', 'lontano', 'livelli0', 'misti_r0', 'misti_r1',
            'nero_r0', 'nero_r1', 'bianco_r0', 'bianco_r1')
UNCHANGED = 'B4: i suggerimenti non cambiano mai la ricerca'


def tags(part, parts):
    return {f'p{i}{goal}_{suffix}' for i in range(12) if i % parts == part
            for goal in 'WB' for suffix in SUFFIXES}


def partition(a):
    if os.environ.get('DAMA_SOLVER_SCALA', '1') != '1':
        raise ValueError('the full suite requires DAMA_SOLVER_SCALA=1')
    test_dir = Path(a.root) / 'solver' / 'tests'
    source_sha = hashlib.sha256((test_dir / 'test_libro.py').read_bytes()).hexdigest()
    sys.path.insert(0, str(test_dir))
    sys.argv = [str(test_dir / 'test_libro.py'), '--solver', a.solver,
                '--verify', a.verify, '--root', a.root]
    import test_libro as test
    original = test.job
    calls = collections.Counter()

    def job(w, tag, fen, goal, extra, budget):
        match = re.fullmatch(r'p(\d+)([WB])_(.+)', tag)
        if match is None:
            raise ValueError('unrecognised original case: ' + tag)
        if int(match[1]) % a.parts != a.part:
            return None
        if match[2] != goal or budget != 2000000:
            raise ValueError('changed original goal or expansion budget')
        calls[tag] += 1
        print('ASAN_LIBRO start', tag, flush=True)
        result = original(w, tag, fen, goal, extra, budget)
        print('ASAN_LIBRO end', tag, flush=True)
        return result

    test.job = job
    try:
        test.main()
        rc = 0
    except SystemExit as end:
        rc = int(end.code or 0)
    original_rc = rc
    changed = test.R.counts.get('B4 lavori con ricerca cambiata')
    failures = list(test.R.fail)
    # main's one global existential check belongs to the union of all parts.
    # Keep its original failure visible in the manifest; defer only this exact
    # failure, and only when the original measured count is zero. No case error
    # (including B1 or certificate verification) can take this path.
    if rc == 1 and changed == 0 and failures == [UNCHANGED]:
        rc = 0
    elif rc != 0 or failures or not isinstance(changed, int) or changed <= 0:
        rc = 1
    expected = tags(a.part, a.parts)
    if set(calls) != expected or any(n != 1 for n in calls.values()):
        print('COVERAGE ERROR', sorted(expected - calls.keys()), sorted(calls.keys() - expected), flush=True)
        rc = 1
    report = dict(part=a.part, parts=a.parts, rc=rc, source_sha256=source_sha,
                  budget=2000000, positions=12, tags=sorted(calls), changed=changed,
                  original_rc=original_rc, failures=failures)
    (Path(a.logs) / f'part{a.part}.json').write_text(json.dumps(report, indent=1))
    return rc


def supervise(a):
    children, streams = [], []
    Path(a.logs).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, DAMA_SOLVER_SCALA='1', DAMA_SOLVER_PROCESSI='2')
    try:
        for part in range(a.parts):
            stream = open(Path(a.logs) / f'part{part}.log', 'w')
            streams.append(stream)
            cmd = [sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                   '--root', a.root, '--solver', a.solver, '--verify', a.verify,
                   '--logs', a.logs, '--parts', str(a.parts), '--part', str(part)]
            children.append(subprocess.Popen(cmd, stdout=stream, stderr=subprocess.STDOUT,
                                             env=env, start_new_session=True))
        if a.sidecar:
            stream = open(a.sidecar_log, 'w')
            streams.append(stream)
            children.append(subprocess.Popen(['bash', a.sidecar], stdout=stream,
                                             stderr=subprocess.STDOUT, env=env,
                                             start_new_session=True))
        deadline = time.monotonic() + a.timeout
        statuses = {}
        # Leave completed leaders as zombies until cleanup. Their PIDs and group
        # IDs cannot be reused while we still need to kill a descendant group.
        while len(statuses) != len(children):
            for part, child in enumerate(children):
                if part not in statuses:
                    status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                    if status is not None and status.si_pid == child.pid:
                        statuses[part] = status
            if len(statuses) == len(children):
                break
            if time.monotonic() >= deadline:
                raise TimeoutError('full ASan book partitions exceeded the time limit')
            time.sleep(0.2)
        covered = set()
        changed_total = 0
        for part in range(a.parts):
            report = json.loads((Path(a.logs) / f'part{part}.json').read_text())
            expected = tags(part, a.parts)
            status = statuses[part]
            if status.si_code != os.CLD_EXITED or status.si_status != 0 or report['rc'] != 0 or set(report['tags']) != expected:
                raise ValueError(f'partition {part} failed; see its log')
            source_sha = hashlib.sha256((Path(a.root) / 'solver/tests/test_libro.py').read_bytes()).hexdigest()
            if report['source_sha256'] != source_sha or report['budget'] != 2000000 or report['positions'] != 12 \
                    or (report['part'], report['parts']) != (part, a.parts):
                raise ValueError('original source or coverage changed')
            changed = report['changed']
            if not isinstance(changed, int) or not 0 <= changed <= len(expected) // 3:
                raise ValueError('invalid changed-search count')
            if changed == 0:
                if report['original_rc'] != 1 or report['failures'] != [UNCHANGED]:
                    raise ValueError('invalid deferred aggregate assertion')
            elif report['original_rc'] != 0 or report['failures']:
                raise ValueError('an original case assertion failed')
            changed_total += changed
            if covered & expected:
                raise ValueError('overlapping partitions')
            covered |= expected
            print('ASAN_LIBRO part', part, 'passed, original jobs', len(expected), flush=True)
        if covered != tags(0, 1) or len(covered) != 216:
            raise ValueError('incomplete original suite')
        if changed_total == 0:
            raise ValueError(UNCHANGED)
        if a.sidecar:
            status = statuses[a.parts]
            if status.si_code != os.CLD_EXITED or status.si_status != 0:
                raise ValueError('independent manager tests failed; see their log')
            print('ASAN_LIBRO independent manager tests passed', flush=True)
        print('ASAN_LIBRO original aggregate B4 passed, changed searches', changed_total, flush=True)
        print('ASAN_LIBRO_VERDE: 216 original jobs, full scale, parser B1 in every partition', flush=True)
        return 0
    finally:
        for child in children:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        for child in children:
            child.wait()
        for stream in streams:
            stream.close()


def interrupted(signum, frame):
    raise KeyboardInterrupt('signal %d' % signum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True)
    parser.add_argument('--solver', required=True)
    parser.add_argument('--verify', required=True)
    parser.add_argument('--logs', required=True)
    parser.add_argument('--parts', type=int, default=12)
    parser.add_argument('--part', type=int)
    parser.add_argument('--timeout', type=int, default=2400)
    parser.add_argument('--sidecar', help='independent shell test, supervised in its own process group')
    parser.add_argument('--sidecar-log')
    a = parser.parse_args()
    if not 1 <= a.parts <= 12 or a.part is not None and not 0 <= a.part < a.parts:
        parser.error('invalid partition')
    if bool(a.sidecar) != bool(a.sidecar_log) or a.part is not None and a.sidecar:
        parser.error('sidecar and its log are only allowed together in the supervisor')
    a.root, a.logs = str(Path(a.root).resolve()), str(Path(a.logs).resolve())
    signal.signal(signal.SIGTERM, interrupted)
    try:
        return partition(a) if a.part is not None else supervise(a)
    except (KeyboardInterrupt, TimeoutError, ValueError, OSError) as error:
        print('ASAN_LIBRO_ROSSO:', type(error).__name__, str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
