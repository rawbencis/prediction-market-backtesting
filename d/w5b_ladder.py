"""W5 static two-sided ladder from prints. usage: w5_ladder.py dev|val"""
import sys, csv, numpy as np, pandas as pd
sys.path.insert(0, 'd'); import ctx
split = sys.argv[1]; CS = [120, 60]
days = [f'2026-11-{d:02d}' for d in range(14, 30)] if split == 'dev' else [f'2026-12-0{d}' for d in range(1, 6)]
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-'); win[(ctx.AS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
LV = [0.20, 0.30, 0.40]
rows = []
for day in days:
    tr = ctx.load_tr(day)
    if not len(tr): continue
    d = pd.DataFrame({'a': tr['a'], 'tf': tr['tf'], 'e': tr['e'], 'tok': tr['tok'], 'p': tr['p'] / 1e4, 'l': tr['l']})
    d = d[~((d.a == 0) & (d.tf == 5) & (d.e >= 1795996800))]
    d['up'] = np.where(d.tok == 0, d.p, 1 - d.p)   # Up-equivalent price
    d = d[d.a <= 1]
    for C in CS:
      g = d[d.l < (d.e.astype('i8') + d.tf.astype('i8') * 60 - C) * 1_000_000].groupby(['a', 'tf', 'e']).up.agg(['min', 'max'])
      for (a, tf, e), r in g.iterrows():
        if (a, tf, e) not in win: continue
        w = win[(a, tf, e)]
        for B_ in LV:
            B = B_ + C  # composite key B + C
            B = B_
            # Up bid at B: strict if min < B, touch if min <= B. Down bid at B <=> Up-equivalent >= 1-B.
            rows.append((day, a, tf, e, B + C * 10, int(r['min'] < B - 1e-9), int(r['min'] <= B + 1e-9), int(r['max'] > 1 - B + 1e-9), int(r['max'] >= 1 - B - 1e-9), w))
    print(day, len(g), flush=True)
x = pd.DataFrame(rows, columns=['day', 'a', 'tf', 'e', 'B', 'us', 'ut', 'ds', 'dt', 'w'])
x.to_pickle(f'out/w5b_{split}.pkl')
rng = np.random.default_rng(1208)
print('| cell | windows | strict fills | pairs completed (strict) | strict net ¢/share | 90% CI | days + | touch fills | touch net ¢/share | clears (before markout) |\n|---|---|---|---|---|---|---|---|---|---|')
for tf in (5, 15):
    for gn, aset in (('btc', (0,)), ('eth', (1,))):
      for C in CS:
        for B in LV:
            c = x[(x.tf == tf) & x.a.isin(aset) & (np.abs(x.B - (B + C * 10)) < 1e-6)]
            def val(u, dn):
                pnl = u * ((c.w == 0) - B) + dn * ((c.w == 1) - B); n = u + dn
                return pnl, n
            pnl, n = val(c.us, c.ds); pt, nt = val(c.ut, c.dt)
            if n.sum() < 5: continue
            g = np.column_stack([pnl.groupby([c.a, c.e]).sum().values, n.groupby([c.a, c.e]).sum().values])
            idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / np.maximum(g[idx, 1].sum(1), 1) * 100
            lo, hi = np.percentile(bs, [5, 95]); m = pnl.sum() / n.sum() * 100
            dd = pnl.groupby(c.day).sum(); dp = (dd > 0).mean()
            ok = m >= .5 and lo > 0 and n.sum() >= 150 and dp >= .6
            print(f"| {tf}m {gn} B={B:.2f} C={C} | {len(c)} | {n.sum()} | {int((c.us & c.ds).sum())} | {m:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {dp:.0%} | {nt.sum()} | {pt.sum()/max(nt.sum(),1)*100:+.2f} | {'YES' if ok else 'no'} |")
