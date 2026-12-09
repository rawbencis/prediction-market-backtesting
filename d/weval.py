"""Evaluate frozen snapshot rules. usage: weval.py W1|W3 dev|val [cellkey]"""
import sys, glob, numpy as np, pandas as pd
rid, split = sys.argv[1], sys.argv[2]; only = sys.argv[3] if len(sys.argv) > 3 else None
d = pd.concat([pd.DataFrame(np.load(f)) for f in sorted(glob.glob('out/snap/snap-*.npy'))], ignore_index=True)
d['day'] = d.day.str.decode('ascii')
SPL = {'W1': {'dev': ('2026-11-14', '2026-11-22'), 'val': ('2026-11-23', '2026-11-29')},
       'W3': {'dev': ('2026-11-14', '2026-11-29'), 'val': ('2026-12-01', '2026-12-05')}}
SPL['W7'] = SPL['W1']
lo, hi = SPL[rid][split]; d = d[(d.day >= lo) & (d.day <= hi)]
rate = np.where(d.e < 1795219200, 0.07, np.where(d.a == 0, 0.05, 0.01))
d['rate'] = rate
rng = np.random.default_rng(1208)
def legs(d):
    """two rows per snapshot: side 0 (Up) and 1 (Down) with seen ask, ask/size at +1 s, ages, win."""
    out = []
    for tok in (0, 1):
        x = d[['day', 'a', 'tf', 'e', 'L', 'r_open', 'r_60', 'r_10', 'rate', 'age0', 'age1', 'win']].copy()
        if tok == 0:
            x['ask0'] = d.a0.where(d.a0 > 0); x['ask1'] = d.a1.where(d.a1 > 0); x['sz1'] = d.as1; x['bid0'] = d.b0.where(d.b0 > 0)
            x['w'] = d.win; x['r'] = d.r_open
        else:
            x['ask0'] = (1 - d.b0).where(d.b0 > 0); x['ask1'] = (1 - d.b1).where(d.b1 > 0); x['sz1'] = d.bs1; x['bid0'] = (1 - d.a0).where(d.a0 > 0)
            x['w'] = 1 - d.win; x['r'] = -d.r_open
        x['tok'] = tok; out.append(x)
    return pd.concat(out, ignore_index=True)
def stats(x, key):
    """x: signals with ask0, ask1, sz1, age0, age1, w, rate"""
    sig = x[(x.age0 <= 2) & x.ask0.notna()]
    n = len(sig)
    if n == 0: return None
    f = sig[(sig.age1 <= 2) & sig.ask1.notna() & (sig.ask1 <= sig.ask0 + 0.01 + 1e-9) & (sig.sz1 >= 5)].copy()
    f['net'] = f.w - f.ask1 - f.rate * f.ask1 * (1 - f.ask1)
    v0 = (sig.w - sig.ask0 - sig.rate * sig.ask0 * (1 - sig.ask0)).mean() * 100
    if len(f) < 5: return dict(cell=key, signals=n, fills=len(f))
    g = f.groupby(['a', 'tf', 'e']).net.agg(['sum', 'count']).values
    idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1) * 100
    dm = f.groupby('day').net.mean()
    m = f.net.mean() * 100; lo5, hi95 = np.percentile(bs, [5, 95])
    ok = m >= 1.0 and lo5 > 0 and len(f) >= 150 and (dm > 0).mean() >= .6
    return dict(cell=key, signals=n, fills=len(f), fill_rate=len(f) / n, at_seen_ask=v0, net=m, lo=lo5, hi=hi95, win=f.w.mean(), paid=f.ask1.mean(), days_pos=(dm > 0).mean(), ndays=len(dm), clears=ok)
def show(res):
    print('| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |\n|---|---|---|---|---|---|---|---|---|---|---|')
    for r in res:
        if r is None: continue
        if 'net' not in r: print(f"| {r['cell']} | {r['signals']} | {r['fills']} | – | – | – | – | – | – | – | no |"); continue
        print(f"| {r['cell']} | {r['signals']} | {r['fills']} | {r['fill_rate']:.0%} | {r['at_seen_ask']:+.2f} | {r['net']:+.2f} | [{r['lo']:+.2f}, {r['hi']:+.2f}] | {r['win']:.1%} | {r['paid']:.3f} | {r['days_pos']:.0%} of {r['ndays']} | {'YES' if r['clears'] else 'no'} |")
x = legs(d); res = []
if rid == 'W1':
    x = x[(x.a == 0) & (x.tf == 5) & (x.r > 0)]
    for L in (240, 180):
        for rl, rh in ((0, 3), (3, 10), (10, 1e9)):
            for al, ah in ((.45, .60), (.60, .75), (.75, .90)):
                key = f'L{L} r({rl},{rh if rh < 1e8 else "inf"}] ask[{al:.2f},{ah:.2f})'
                if only and only != key: continue
                res.append(stats(x[(x.L == L) & (x.r > rl) & (x.r <= rh) & (x.ask0 >= al) & (x.ask0 < ah)], key))
elif rid == 'W7':
    x = x[(x.a == 0) & (x.tf == 5) & (x.r > 0)]
    for L in (120, 60):
        for rl, rh in ((3, 10), (10, 1e9)):
            for al, ah in ((.60, .75), (.75, .90), (.90, .97)):
                key = f'L{L} r({rl},{rh if rh < 1e8 else "inf"}] ask[{al:.2f},{ah:.2f})'
                if only and only != key: continue
                res.append(stats(x[(x.L == L) & (x.r > rl) & (x.r <= rh) & (x.ask0 >= al) & (x.ask0 < ah)], key))
elif rid == 'W3':
    for tf, Ls in ((5, (240, 180, 120)), (15, (720, 480, 240))):
        for L in Ls:
            for al, ah in ((0, .10), (.10, .25)):
                for gname, aset in (('btc+eth', (0, 1)), ('alts', (2, 3, 4))):
                    key = f'{tf}m L{L} ask({al:.2f},{ah:.2f}] {gname}'
                    if only and only != key: continue
                    res.append(stats(x[(x.tf == tf) & (x.L == L) & (x.ask0 > al) & (x.ask0 <= ah) & x.a.isin(aset)], key))
show(res)
