"""W6 evaluation. usage: w6_eval.py dev|val [cell]"""
import sys, glob, numpy as np, pandas as pd
split = sys.argv[1]; only = sys.argv[2] if len(sys.argv) > 2 else None
d = pd.concat([pd.DataFrame(np.load(f)) for f in sorted(glob.glob('out/snapo/snapo-*.npy'))], ignore_index=True)
d['day'] = d.day.str.decode('ascii')
btc5 = (d.a == 0) & (d.tf == 5)
if split == 'dev': m = np.where(btc5, d.day <= '2026-11-22', d.day <= '2026-11-29')
else: m = np.where(btc5, (d.day >= '2026-11-23') & (d.day <= '2026-11-29'), (d.day >= '2026-12-01') & (d.day <= '2026-12-05'))
d = d[m].copy()
d['rate'] = np.where(d.e < 1795219200, 0.07, np.where(d.a == 0, 0.05, 0.01))
up = d.h > 0
d['ask0'] = np.where(up, d.a0.where(d.a0 > 0), (1 - d.b0).where(d.b0 > 0)); d['ask1'] = np.where(up, d.a1.where(d.a1 > 0), (1 - d.b1).where(d.b1 > 0))
d['sz1'] = np.where(up, d.as1, d.bs1); d['w'] = np.where(up, d.win, 1 - d.win); d['ah'] = d.h.abs()
rng = np.random.default_rng(1208)
G = {'btc 5m': (d.a == 0) & (d.tf == 5), 'btc 15m': (d.a == 0) & (d.tf == 15), 'eth 5m+15m': d.a == 1, 'alts 5m+15m': d.a >= 2}
print('| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |\n|---|---|---|---|---|---|---|---|---|---|---|')
for gn, gm in G.items():
    for dd in (-10, 5):
        for th in (1, 2, 4):
            key = f'{gn} d={dd:+d}s theta={th}bp'
            if only and only != key: continue
            sig = d[gm & (d.d == dd) & (d.ah >= th) & (d.age0 <= 2) & (d.ask0 <= 0.60) & d.ask0.notna()]
            n = len(sig)
            if n < 5: print(f'| {key} | {n} | – | – | – | – | – | – | – | – | no |'); continue
            f = sig[(sig.age1 <= 2) & sig.ask1.notna() & (sig.ask1 <= sig.ask0 + 0.01 + 1e-9) & (sig.sz1 >= 5)].copy()
            f['net'] = f.w - f.ask1 - f.rate * f.ask1 * (1 - f.ask1)
            v0 = (sig.w - sig.ask0 - sig.rate * sig.ask0 * (1 - sig.ask0)).mean() * 100
            if len(f) < 5: print(f'| {key} | {n} | {len(f)} | – | {v0:+.2f} | – | – | – | – | – | no |'); continue
            g = f.groupby(['a', 'tf', 'e']).net.agg(['sum', 'count']).values
            idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1) * 100
            lo, hi = np.percentile(bs, [5, 95]); mm = f.net.mean() * 100; dm = f.groupby('day').net.mean()
            ok = mm >= 1 and lo > 0 and len(f) >= 150 and (dm > 0).mean() >= .6
            print(f"| {key} | {n} | {len(f)} | {len(f)/n:.0%} | {v0:+.2f} | {mm:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {f.w.mean():.1%} | {f.ask1.mean():.3f} | {(dm>0).mean():.0%} of {len(dm)} | {'YES' if ok else 'no'} |")
