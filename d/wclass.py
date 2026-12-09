"""One line per extracted wallet: footprint class. usage: wclass.py"""
import glob, csv, numpy as np, pandas as pd
AS = ("btc", "eth", "sol", "xrp", "doge")
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-'); win[(AS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
rank = {r['wallet'][2:10]: r['rank'] for r in csv.DictReader(open('scout/queue.csv'))}
print('| wallet | rank | P&L $ | taker share | maker ¢/$ | taker ¢/$ | buys / sells | both sides in | paired | median time left s (5m) | class |\n|---|---|---|---|---|---|---|---|---|---|---|')
rows = []
for f in sorted(glob.glob('out/w/*.npy')):
    w8 = f.split('/')[-1][:8]; a = np.load(f)
    d = pd.DataFrame({k: a[k] for k in ('ts', 'a', 'tf', 'e', 'tok', 'sd')}); d['p'] = a['p'].astype('f8'); d['sz'] = a['sz'].astype('f8'); d['fee'] = np.where(a['fee'] > 0, a['fee'], 0).astype('f8'); d['tk'] = a['fee'] > 0
    won = np.array([win.get(k, -1) for k in zip(d.a.tolist(), d.tf.tolist(), d.e.tolist())]); d = d[won >= 0].copy(); won = won[won >= 0]
    w1 = (won == d.tok.values).astype(float); d['pnl'] = np.where(d.sd == 0, w1 - d.p, d.p - w1) * d.sz - d.fee; d['usd'] = d.p * d.sz
    d['left'] = d.e.astype('i8') + d.tf.astype('i8') * 60 - d.ts.astype('i8')
    tk, mk = d[d.tk], d[~d.tk]
    buy = (d.sd == 0).mean()
    x = d.groupby(['a', 'tf', 'e', 'tok']).sz.sum().unstack(fill_value=0)
    for t in (0, 1):
        if t not in x.columns: x[t] = 0.0
    both = ((x[0] > 0) & (x[1] > 0)).mean(); paired = np.minimum(x[0], x[1]).sum() / max((x[0] + x[1]).sum() / 2, 1)
    tks = len(tk) / len(d); l5 = d[d.tf == 5].left.median() if (d.tf == 5).any() else np.nan
    late = (d.usd[d.left < 30].sum() / d.usd.sum())
    if tks < .1 and both > .4: c = 'two-sided maker (queue edge)'
    elif tks < .6 and both > .6: c = 'pair builder, maker-led (queue edge)'
    elif tks >= .6 and both > .4: c = 'pair taker (speed edge)'
    elif tks >= .6 and late > .4: c = 'final-seconds taker (speed edge)'
    elif tks >= .6: c = 'directional taker'
    elif tks < .1: c = 'one-sided maker'
    else: c = 'mixed'
    cps = lambda z: f"{100*z.pnl.sum()/z.usd.sum():+.2f}" if len(z) and z.usd.sum() > 0 else '–'
    rows.append((d.pnl.sum(), f"| `0x{w8}` | {rank.get(w8, 'taker list')} | {d.pnl.sum():,.0f} | {tks:.0%} | {cps(mk)} | {cps(tk)} | {buy:.0%} / {1-buy:.0%} | {both:.0%} | {paired:.0%} | {l5:.0f} | {c} |"))
for _, r in sorted(rows, reverse=True): print(r)
