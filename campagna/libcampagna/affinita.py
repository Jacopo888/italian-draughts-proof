"""CPU sets of one campaign job on a node that it shares (docs/CAMPAIGN.md 21.6).

The PBS job sees all the CPUs of the node (112 threads, 56 physical cores, 2 sockets), so the guide
keeps everything inside its own cores: physical cores only (one thread per core, never the twin), the
same number from each socket.  Each parallel job is bound to the cores of ONE socket (a team spread on
two sockets loses ~33% of its rate, measured); its memory follows by first touch.  The rest of the
job's cores (stage 1, the manager, the background checks) stay inside the job's set.

    topologia()               {cpu: (socket, core)} of the CPUs this process may use
    insieme(n, topo)          n physical cores, balanced over the sockets, in a fixed order
    corsie(insieme, k, c)     k lanes of c cores, lane i on socket i mod sockets; and the cores left
"""
import os


def topologia(cpus=None):
    out = {}
    for c in sorted(cpus if cpus is not None else os.sched_getaffinity(0)):
        d = "/sys/devices/system/cpu/cpu%d/topology" % c
        try:
            out[c] = (int(open(d + "/physical_package_id").read()), int(open(d + "/core_id").read()))
        except (OSError, ValueError):
            return {}
    return out


def fisici(topo):
    """{socket: [first CPU of each physical core, in core order]}"""
    primo = {}
    for c in sorted(topo):
        primo.setdefault(topo[c], c)
    per = {}
    for (s, core), c in sorted(primo.items()):
        per.setdefault(s, []).append(c)
    return per


def insieme(n, topo, salta=0):
    """n physical cores, n / sockets from each socket (the first ones after `salta` per socket)."""
    per = fisici(topo)
    if not per:
        return []
    socket = sorted(per)
    quota = [n // len(socket) + (1 if i < n % len(socket) else 0) for i in range(len(socket))]
    out = []
    for s, q in zip(socket, quota):
        scelti = per[s][salta:salta + q]
        if len(scelti) < q:
            raise ValueError("socket %d: %d core fisici liberi, ne servono %d" % (s, len(scelti), q))
        out += scelti
    return out


def corsie(cpus, k, c, topo):
    """k lanes of c cores taken from `cpus`, lane i on one socket; returns (lanes, cores left)."""
    per = {}
    for x in cpus:
        per.setdefault(topo[x][0], []).append(x)
    socket = sorted(per)
    lanes, usati = [], set()
    for i in range(k):
        s = socket[i % len(socket)]
        liberi = [x for x in per[s] if x not in usati]
        if len(liberi) < c:
            raise ValueError("corsia %d: %d core sul socket %d, ne servono %d" % (i, len(liberi), s, c))
        lanes.append(liberi[:c])
        usati.update(liberi[:c])
    return lanes, [x for x in cpus if x not in usati]


def permessi(pid):
    """Cpus_allowed_list of a live process, as the kernel says (or '?')."""
    try:
        for l in open("/proc/%d/status" % pid):
            if l.startswith("Cpus_allowed_list"):
                return l.split(":", 1)[1].strip()
    except OSError:
        pass
    return "?"


def insieme_socket(n, topo, socket, salta=0):
    """docs/CAMPAIGN.md 29: n physical cores of ONE socket (the job owns that socket: guide on one, helper on
    the other, so they never share a socket and a team can take the whole socket)."""
    per = fisici(topo)
    if socket not in per:
        raise ValueError("socket %d assente (socket: %s)" % (socket, sorted(per)))
    scelti = per[socket][salta:salta + n]
    if len(scelti) < n:
        raise ValueError("socket %d: %d core fisici liberi, ne servono %d" % (socket, len(scelti), n))
    return scelti


def corsie_per_taglia(cpus, cores, topo):
    """docs/CAMPAIGN.md 29: lanes for EVERY team size, each lane inside one socket.

    Reserve for the background checks: one core per socket (the last one), two when the job holds a single
    socket.  For each size c in `cores` the remaining cores of each socket are cut in consecutive lanes of c
    cores; lanes of different sizes overlap (a 26-core lane is the union of two 13-core lanes): the admission
    starts a team only on a lane disjoint from every live team, so no core is ever given twice.
    Returns ([(c, lane)] in order of size then socket, reserve); ValueError if a size has no lane."""
    per = {}
    for x in cpus:
        per.setdefault(topo[x][0], []).append(x)
    socket = sorted(per)
    r = 2 if len(socket) == 1 else 1
    riserva, liberi = [], {}
    for s in socket:
        k = min(r, max(0, len(per[s]) - 1))
        liberi[s] = per[s][:len(per[s]) - k]
        riserva += per[s][len(per[s]) - k:]
    out = []
    for c in sorted(set(cores)):
        n = 0
        for s in socket:
            for i in range(len(liberi[s]) // c):
                out.append((c, liberi[s][i * c:(i + 1) * c]))
                n += 1
        if not n:
            raise ValueError("nessuna corsia da %d core in un socket (core per socket: %s): una squadra non "
                             "si divide fra due socket; con taglie a socket intero il lavoro va su un socket "
                             "(--socket)" % (c, {s: len(liberi[s]) for s in socket}))
    return out, riserva


def gemelli(cpus, topo):
    """docs/CAMPAIGN.md 34 (CONFIG gemelli2p 1): the CPUs of `cpus` plus every other hardware thread of the same
    physical cores (the hyperthread twins), sorted."""
    nuclei = {topo[x] for x in cpus if x in topo}
    return sorted(set(cpus) | {c for c, t in topo.items() if t in nuclei})
