"""Compact wallet profile from out/w/<w8>.npy. usage: wprofile.py W8 [W8...]"""
import sys, csv, numpy as np, pandas as pd
AS = ("btc", "eth", "sol", "xrp", "doge")
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-'); win[(AS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
def q(x, w=None):
    return '/'.join(f'{v:.3g}' for v in np.percentile(x, [10, 50, 90]))
def tab(d, col, edges, lab):
    d = d.copy(); d['b'] = pd.cut(d[col], edges, right=False)
    g = d.groupby('b', observed=True).agg(n=('pnl', 'size'), usd=('usd', 'sum'), pnl=('pnl', 'sum'))
    return f'  {lab}: ' + ' | '.join(f"{str(i)} n={r.n:.0f} ${r.usd:,.0f} {100*r.pnl/max(r.usd,1):+.1f}¢/$" for i, r in g.iterrows())
for w8 in sys.argv[1:]:
    a = np.load(f'out/w/{w8}.npy')
    d = pd.DataFrame({k: a[k] for k in ('l', 'x', 'ts', 'a', 'tf', 'e', 'tok', 'sd')})
    d['p'] = a['p'].astype('f8'); d['sz'] = a['sz'].astype('f8'); d['fee'] = np.where(a['fee'] > 0, a['fee'], 0).astype('f8'); d['tk'] = a['fee'] > 0
    won = np.array([win.get(k, -1) for k in zip(d.a.tolist(), d.tf.tolist(), d.e.tolist())])
    d = d[won >= 0].copy(); won = won[won >= 0]
    w1 = (won == d.tok.values).astype(float)
    d['pnl'] = np.where(d.sd == 0, w1 - d.p, d.p - w1) * d.sz - d.fee; d['usd'] = d.p * d.sz
    d['left'] = d.e.astype('i8') + d.tf.astype('i8') * 60 - d.ts.astype('i8'); d['day'] = pd.to_datetime(d.ts, unit='s').dt.strftime('%m-%d'); d['hr'] = (d.ts // 3600) % 24
    d['seg'] = [f'{AS[x]}{t}' for x, t in zip(d.a, d.tf)]
    print(f"\n=== 0x{w8}  rows {len(d)}  $ {d.usd.sum():,.0f}  P&L {d.pnl.sum():+,.0f}  ({100*d.pnl.sum()/d.usd.sum():+.2f}¢/$)  fees {d.fee.sum():,.0f}")
    g = d.groupby('seg').agg(n=('pnl', 'size'), usd=('usd', 'sum'), pnl=('pnl', 'sum')).sort_values('usd', ascending=False)
    print('  segments: ' + ' | '.join(f"{i} n={r.n:.0f} ${r.usd:,.0f} {r.pnl:+,.0f}" for i, r in g.iterrows()))
    for nm, m in (('taker', d.tk), ('maker', ~d.tk)):
        x = d[m]
        if len(x): print(f"  {nm}: n={len(x)} ({len(x)/len(d):.0%}) ${x.usd.sum():,.0f} P&L {x.pnl.sum():+,.0f} ({100*x.pnl.sum()/x.usd.sum():+.2f}¢/$) buy share {(x.sd==0).mean():.0%} price p10/50/90 {q(x.p)} size {q(x.sz)} left s {q(x.left)}")
    mk = d.groupby(['a', 'tf', 'e'])
    per = mk.agg(n=('pnl', 'size'), usd=('usd', 'sum'), pnl=('pnl', 'sum'))
    b = d[d.sd == 0].groupby(['a', 'tf', 'e', 'tok']).sz.sum().unstack(fill_value=0)
    sl = d[d.sd == 1].groupby(['a', 'tf', 'e', 'tok']).sz.sum().unstack(fill_value=0)
    sold_share = d[d.sd == 1].sz.sum() / max(d[d.sd == 0].sz.sum(), 1)
    for t_ in (0, 1):
        if t_ not in b.columns: b[t_] = 0.0
        if t_ not in sl.columns: sl[t_] = 0.0
    nb = b.reindex(per.index, fill_value=0); ns = sl.reindex(per.index, fill_value=0)
    both = ((nb[0] > 0) & (nb[1] > 0)).mean(); sboth = ((ns[0] > 0) & (ns[1] > 0)).mean()
    paired = np.minimum(nb[0], nb[1]).sum() / max((nb[0] + nb[1]).sum() / 2, 1); spaired = np.minimum(ns[0], ns[1]).sum() / max((ns[0] + ns[1]).sum() / 2, 1)
    print(f"  markets {len(per)} ({len(per)/d.day.nunique():.0f}/day), rows/market {q(per.n)}, $/market {q(per.usd)}, market win rate {(per.pnl>0).mean():.0%}, bought both sides in {both:.0%} of markets, paired share of bought shares {paired:.0%}, sold/bought shares {sold_share:.0%}, sold both sides in {sboth:.0%}, paired share of sold shares {spaired:.0%}")
    print(tab(d, 'left', [-1e9, 0, 10, 30, 60, 120, 300, 600, 1e9], 'time left s'))
    print(tab(d, 'p', [0, .1, .25, .4, .6, .75, .9, .97, 1.01], 'price'))
    dd = d.groupby('day').pnl.sum()
    print('  by day $: ' + ' '.join(f'{k}:{v:+.0f}' for k, v in dd.items()))
    hh = d.groupby('hr').usd.sum(); print('  $ by UTC hour (% of total): ' + ' '.join(f'{k}:{100*v/hh.sum():.0f}' for k, v in hh.items()))
