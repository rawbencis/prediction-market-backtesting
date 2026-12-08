"""Wallet census on the local updown-act recording (5m/15m crypto up/down, 5 assets).
Per day -> out/census/day-<DAY>.pkl : per-wallet aggregates and per-(wallet, asset, tf) aggregates.
usage: census.py DAY [DAY...]   (one day in memory at a time)"""
import sys, os, csv, glob
import numpy as np, pandas as pd
ACT_DT = np.dtype([("l", "<i8"), ("x", "<i8"), ("ts", "<u4"), ("a", "u1"), ("tf", "u1"), ("e", "<u4"), ("tok", "u1"),
                   ("sd", "u1"), ("p", "<f4"), ("sz", "<f4"), ("fee", "<f4"), ("w", "S20"), ("tx", "S32")])
assert ACT_DT.itemsize == 106
REC = os.path.expanduser('~/shadow-rec'); OUT = 'out/census'
ASSETS = ("btc", "eth", "sol", "xrp", "doge")
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    if len(r) >= 2 and r[1] in ('UP', 'DOWN'):
        s = r[0].split('-'); win[(ASSETS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
os.makedirs(OUT, exist_ok=True)
for day in sys.argv[1:]:
    parts = []
    for f in sorted(glob.glob(f'{REC}/{day}/act-*.bin')):
        n = os.path.getsize(f) // 106
        if not n: continue
        a = np.fromfile(f, dtype=ACT_DT, count=n)
        d = pd.DataFrame({'a': a['a'], 'tf': a['tf'], 'e': a['e'], 'tok': a['tok'],
                          'sd': a['sd'], 'p': a['p'].astype('f8'), 'sz': a['sz'].astype('f8'), 'fee': a['fee'].astype('f8')})
        d['w'] = [bytes(x).hex() for x in np.frombuffer(a['w'].tobytes(), dtype='V20')]
        parts.append(d); del a
    if not parts:
        print(day, 'no act'); continue
    d = pd.concat(parts, ignore_index=True); del parts
    key = list(zip(d.a.tolist(), d.tf.tolist(), d.e.tolist()))
    won = np.array([win.get(k, -1) for k in key])
    d = d[won >= 0].copy(); won = won[won >= 0]
    w1 = (won == d.tok.values).astype(float)
    taker = d.fee.values > 0
    fee = np.where(taker, d.fee.values, 0.0)
    d['pnl'] = np.where(d.sd.values == 0, w1 - d.p.values, d.p.values - w1) * d.sz.values - fee
    d['usd'] = d.p.values * d.sz.values; d['tk'] = taker; d['feep'] = fee
    d['mk'] = d.a.astype('i8') * 10**12 + d.tf.astype('i8') * 10**10 + d.e.astype('i8')
    wm = d.groupby(['w', 'mk']).pnl.sum().reset_index()
    g = d.groupby('w').agg(pnl=('pnl', 'sum'), n=('pnl', 'size'), usd=('usd', 'sum'), ntk=('tk', 'sum'), fee=('feep', 'sum'), nmk=('mk', 'nunique'))
    g['maxmk'] = wm.groupby('w').pnl.max()
    g['pnl_tk'] = d[d.tk].groupby('w').pnl.sum(); g['pnl_tk'] = g.pnl_tk.fillna(0)
    seg = d.groupby(['w', 'a', 'tf']).agg(pnl=('pnl', 'sum'), n=('pnl', 'size'), usd=('usd', 'sum')).reset_index()
    g['day'] = day; seg['day'] = day
    pd.to_pickle((g.reset_index(), seg), f'{OUT}/day-{day}.pkl')
    print(day, 'rows', len(d), 'wallets', len(g), 'unsettled share', f'{(len(key)-len(d))/max(len(key),1):.3%}', flush=True)
