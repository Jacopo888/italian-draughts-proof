"""Static objdump counts, excluding padding. These are not dynamic counters."""
import re
import sys
from pathlib import Path
for name in sys.argv[1:]:
    functions=[]
    current=None
    for line in Path(name).read_text().splitlines():
        m=re.match(r'^([0-9a-f]+) <(.*)>:$',line)
        if m:
            current=[m[2],[]]; functions.append(current)
        m=re.match(r'^\s*([0-9a-f]+):\s+(?:[0-9a-f]{2}\s+)+\s*([a-z].*)$',line)
        if m and current:
            ins=m[2]
            if not any(x in ins for x in ['nop','xchg   ax,ax','data16','cs nop']):
                current[1].append((int(m[1],16),ins))
    print(Path(name).name)
    for symbol,insns in functions:
        if 'CaptureGen' not in symbol or 'complete(' not in symbol or '.cold' in symbol:
            continue
        if 'SolverCaptureSink' in symbol:
            continue
        loops=[]
        for addr,ins in insns:
            m=re.match(r'j\S*\s+([0-9a-f]+)\s',ins)
            if m and int(m[1],16)<addr:
                start=int(m[1],16)
                loops.append((hex(start),hex(addr),sum(start<=a<=addr for a,_ in insns)))
        print(symbol,'instructions',len(insns),'back_edges',loops)
