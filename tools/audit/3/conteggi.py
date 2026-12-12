# Independent count of slices and valid positions per piece count (audit 3).
# Valid: no white man on 1..4, no black man on 29..32; kings anywhere; both sides to move.
from math import comb
def slices(n):
    out=[]
    for w in range(1,6):
        b=n-w
        if not 1<=b<=5: continue
        for wk in range(w+1):
            for bk in range(b+1):
                out.append((w-wk,wk,b-bk,bk))
    return out
def valid(wm,wk,bm,bk):
    t=0
    for i in range(min(4,wm)+1):        # white men on 29..32
        for j in range(min(4,bm)+1):    # black men on 1..4
            mid=comb(24,wm-i)*comb(24-(wm-i),bm-j) if wm-i<=24 and bm-j<=24 else 0
            t+=comb(4,i)*comb(4,j)*mid
    m=wm+bm
    return t*comb(32-m,wk)*comb(32-m-wk,bk)
def placements(wm,wk,bm,bk):
    n=wm+wk+bm+bk
    from math import factorial as f
    return comb(32,n)*f(n)//(f(wm)*f(wk)*f(bm)*f(bk))
tot=0
for n in range(2,9):
    s=slices(n); tot+=len(s)
    print(n,len(s),sum(2*valid(*m) for m in s),sum(placements(*m) for m in s))
print("total slices",tot)
