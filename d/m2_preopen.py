"""M2 (descriptive): maker fills before the window opens, all wallets. usage: m2_preopen.py DAY... -> table"""
import sys, os, csv, glob, numpy as np, pandas as pd
ACT_DT = np.dtype([("l", "<i8"), ("x", "<i8"), ("ts", "<u4"), ("a", "u1"), ("tf", "u1"), ("e", "<u4"), ("tok", "u1"), ("sd", "u1"), ("p", "<f4"), ("sz", "<f4"), ("fee", "<f4"), ("w", "S20"), ("tx", "S32")])
AS = ("btc", "eth", "sol", "xrp", "doge"); REC = os.path.expanduser('~/shadow-rec')
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-'); win[(AS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
parts = []
for day in sys.argv[1:]:
    for f in sorted(glob.glob(f'{REC}/{day}/act-*.bin')):
        a = np.fromfile(f, dtype=ACT_DT, count=os.path.getsize(f) // 92)
        lead = a['e'].astype('i8') - a['ts'].astype('i8')          # seconds before the open
        a = a[(lead >= 5) & ~(a['fee'] > 0)]
        if not len(a): continue
        d = pd.DataFrame({k: a[k] for k in ('a', 'tf', 'e', 'tok', 'sd')}); d['p'] = a['p'].astype('f8'); d['sz'] = a['sz'].astype('f8'); d['lead'] = (a['e'].astype('i8') - a['ts'].astype('i8'))
        d['w'] = [bytes(x).hex()[:8] for x in np.frombuffer(a['w'].tobytes(), dtype='V20')]; d['day'] = day
        parts.append(d)
    print(day, flush=True, file=sys.stderr)
d = pd.concat(parts, ignore_index=True)
won = np.array([win.get(k, -1) for k in zip(d.a.tolist(), d.tf.tolist(), d.e.tolist())]); d = d[won >= 0].copy(); won = won[won >= 0]
# every maker fill as a BUY of a token at q
btok = np.where(d.sd == 0, d.tok, 1 - d.tok); d['q'] = np.where(d.sd == 0, d.p, 1 - d.p); d['net'] = (won == btok).astype(float) - d.q; d['pnl'] = d.net * d.sz
d.to_pickle('out/m2.pkl'); rng = np.random.default_rng(1208)
print('Maker fills at least 5 s before the window opens, each turned into "bought a token at q" and held to settlement (no fee; census 11-14..12-01):\n')
print('| market | price q | fills | shares | shares/day | ¢/share to settlement | 90% CI (window bootstrap) | days + | share of the 5 largest wallets |\n|---|---|---|---|---|---|---|---|---|')
nd = d.day.nunique()
for name, m in (('BTC 5m', (d.a == 0) & (d.tf == 5)), ('BTC 15m', (d.a == 0) & (d.tf == 15)), ('ETH 5m+15m', d.a == 1), ('alts 5m+15m', d.a >= 2)):
    for lo, hi in ((0.47, 0.495), (0.495, 0.505), (0.505, 0.53)):
        x = d[m & (d.q >= lo) & (d.q < hi)]
        if len(x) < 200: continue
        g = x.groupby(['a', 'tf', 'e']).agg(p=('pnl', 'sum'), s=('sz', 'sum')).values
        idx = rng.integers(0, len(g), size=(1000, len(g))); bs = 100 * g[idx, 0].sum(1) / g[idx, 1].sum(1); lo5, hi95 = np.percentile(bs, [5, 95])
        dd = x.groupby('day').pnl.sum(); top = x.groupby('w').sz.sum().nlargest(5).sum() / x.sz.sum()
        print(f"| {name} | [{lo:.3f}, {hi:.3f}) | {len(x):,} | {x.sz.sum():,.0f} | {x.sz.sum()/nd:,.0f} | {100*x.pnl.sum()/x.sz.sum():+.2f} | [{lo5:+.2f}, {hi95:+.2f}] | {(dd>0).mean():.0%} of {len(dd)} | {top:.0%} |")
x = d[(d.q >= 0.47) & (d.q < 0.53)]
print(f"\nLead time of these fills (s before the open), p10/p50/p90: {np.percentile(x.lead,[10,50,90]).round(0).tolist()}; all assets, q in [0.47, 0.53): {len(x):,} fills, {x.sz.sum()/nd:,.0f} shares/day, {100*x.pnl.sum()/x.sz.sum():+.2f}¢/share.")
