"""Sample ONLY one process tree. PSS is sampled, not a certified maximum or a memory bound."""
import os


def albero(root):
    parents = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            data = open("/proc/%s/stat" % name).read()
            parents[int(name)] = int(data[data.rfind(")")+2:].split()[1])
        except (OSError, ValueError, IndexError):
            pass
    own = {root}
    while True:
        new = {pid for pid, parent in parents.items() if parent in own} - own
        if not new:
            break
        own |= new
    rss = pss = 0
    for pid in own:
        try:
            for line in open("/proc/%d/smaps_rollup" % pid):
                t = line.split()
                if t[0] == "Rss:":
                    rss += int(t[1]) * 1024
                elif t[0] == "Pss:":
                    pss += int(t[1]) * 1024
        except OSError:
            pass
    return dict(processi=len(own), rss_somma=rss, pss=pss, carico=list(os.getloadavg()))
