"""Physical expansion measurements, never used for scheduling or proof decisions.

Opt-in benchmark hook DAMA_GESTORE_CONTABILITA=1. The worker publishes the address
of its existing u64 counter once, outside search. Before killing a job we stop its
process tree and read that counter through /proc. No sampling or per-expansion I/O.
Missing data is explicit; an old worker remains usable and never pretends to count.
"""
import os
import signal
import struct
import time

from . import traccia


def attiva():
    return os.environ.get('DAMA_GESTORE_CONTABILITA') == '1'


def descrittore(cartella):
    try:
        with open(os.path.join(cartella, 'contatore.txt')) as f:
            pid, addr, base = map(int, f.read().split())
        return pid, addr, base
    except (OSError, ValueError):
        return None


def esp_file(cartella):
    try:
        with open(os.path.join(cartella, 'statistiche.txt')) as f:
            for line in f:
                t = line.split()
                if len(t) == 2 and t[0] == 'espansioni':
                    return int(t[1])
    except (OSError, ValueError):
        pass
    return None


def completa(g, id_, fine):
    if not attiva():
        return
    folder = g.p('lavori', id_)
    desc = descrittore(folder)
    esp = esp_file(folder)
    if desc is None or esp is None:
        traccia.evento('espansioni_assenti', id_[:16], 'completo')
        return
    s = getattr(fine, 'sessione', None)
    pausa = int(s.dati[0]) if s is not None else esp
    traccia.evento('espansioni_fisiche', id_[:16], esp - desc[2], esp, desc[2], pausa, 'completo')


def figli(pid):
    try:
        with open('/proc/%d/task/%d/children' % (pid, pid)) as f:
            return [int(p) for p in f.read().split()]
    except OSError:
        return []


def identita(pid):
    try:
        with open('/proc/%d/stat' % pid) as f:
            t = f.read().rsplit(')', 1)[1].split()
        return int(t[1]), int(t[19])  # parent pid and kernel start-time cookie
    except (OSError, ValueError, IndexError):
        return None


def ferma(g, id_, h, motivo):
    """Stop, measure, kill. Every stopped process is killed even on a measurement error."""
    if not attiva():
        g.esec.annulla(h)
        return
    folder = g.cartella_tmp(id_)
    desc = descrittore(folder)
    pid = getattr(g.esec, 'pid', lambda _: None)(h)
    # An immediate cancellation can precede the child's acknowledgement or Session
    # construction. Wait for the published address before stopping it; absence is
    # never interpreted as zero (an older worker has no publication at all).
    end = time.monotonic() + 2
    while desc is None and time.monotonic() < end:
        fine = g.esec.controlla(h)
        desc = descrittore(folder)
        pid = getattr(g.esec, 'pid', lambda _: None)(h) or (desc[0] if desc else None)
        if desc is not None or fine is not None:
            break
        g.esec.attendi(0.001)
    stopped = []
    try:
        server = getattr(h, 'servizio', None)
        parent = server.pid if server is not None else os.getpid()
        todo = [(pid, parent)] if pid else []
        while todo:
            p, parent = todo.pop()
            who = identita(p)
            if who is None or who[0] != parent:
                continue
            fd = None
            if hasattr(os, 'pidfd_open') and hasattr(signal, 'pidfd_send_signal'):
                try:
                    fd = os.pidfd_open(p)
                except OSError:
                    pass
            if identita(p) != who:
                if fd is not None:
                    os.close(fd)
                continue
            try:
                if fd is not None:
                    signal.pidfd_send_signal(fd, signal.SIGSTOP)
                else:
                    os.kill(p, signal.SIGSTOP)
            except ProcessLookupError:
                if fd is not None:
                    os.close(fd)
                continue
            stopped.append((p, who[1], fd))
            # SIGSTOP delivery is asynchronous. Inspect only after the kernel stops it.
            end = time.monotonic() + 1
            while time.monotonic() < end:
                try:
                    with open('/proc/%d/status' % p) as f:
                        state = next(s for s in f if s.startswith('State:'))
                except (OSError, StopIteration):
                    break
                if 'T' in state or 'Z' in state:
                    break
                time.sleep(0.001)
            else:
                raise OSError('worker did not stop')
            todo.extend((c, p) for c in figli(p) if c not in {v[0] for v in stopped})
        desc = descrittore(folder) or desc
        if desc is None:
            # The descriptor is published before the very first expansion. A continuation
            # publishes its own descriptor before resuming search as well.
            traccia.evento('espansioni_assenti', id_[:16], 'descrittore', motivo)
        else:
            vals = []
            file_esp = esp_file(folder)
            if file_esp is not None:
                # This atomic file is written after every search/extraction expansion.
                # Prefer it if the reporter has already exited and become a zombie.
                total = file_esp - desc[2]
            else:
                for p, _, _ in stopped:
                    with open('/proc/%d/mem' % p, 'rb', buffering=0) as f:
                        b = os.pread(f.fileno(), 8, desc[1])
                    vals.append(struct.unpack('=Q', b)[0])
                if not vals:
                    raise OSError('no live counter or completed output')
                parent = vals[0]
                # A full reporter has the same address and starts at the parent's count.
                # It can be alive, or already have written its complete statistics file.
                extra = sum(max(0, v - parent) for v in vals[1:])
                total = parent - desc[2] + extra
            traccia.evento('espansioni_fisiche', id_[:16], total, -1, desc[2], -1, motivo)
    except (OSError, ValueError, OverflowError, struct.error) as e:
        traccia.evento('espansioni_assenti', id_[:16], type(e).__name__, motivo)
    finally:
        g.esec.annulla(h)
        fine = getattr(h, 'fine', None)
        if fine is not None and getattr(fine, 'sessione', None) is not None:
            g.esec.abbandona(fine.sessione)
        for p, start, fd in stopped:
            try:
                if fd is not None:
                    signal.pidfd_send_signal(fd, signal.SIGKILL)
                elif (identita(p) or (None, None))[1] == start:
                    os.kill(p, signal.SIGKILL)
            except ProcessLookupError:
                pass
            finally:
                if fd is not None:
                    os.close(fd)
        traccia.evento('fermata_fisica', id_[:16], motivo)
