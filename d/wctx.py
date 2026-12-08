"""Fill context for one wallet on one asset/tf: usage wctx.py W8 ASSET TF DAY [DAY...] -> out/wctx/<w8>-<asset><tf>.csv
Per market-side entry burst (fills of the wallet in the same market and token within 2 s are one burst)."""
import sys, os, csv, numpy as np, pandas as pd
sys.path.insert(0, 'd'); import ctx
w8, asset, tf = sys.argv[1], ctx.AS.index(sys.argv[2]), int(sys.argv[3]); days = sys.argv[4:]
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-')
    if s[0] == ctx.AS[asset] and int(s[2][:-1]) == tf: win[int(s[3])] = 0 if r[1] == 'UP' else 1
a = np.load(f'out/w/{w8}.npy'); a = a[(a['a'] == asset) & (a['tf'] == tf)]
os.makedirs('out/wctx', exist_ok=True)
rows = []
for day in days:
    lo = pd.Timestamp(day).value // 1000; hi = lo + 86400_000_000
    f = a[(a['l'] >= lo) & (a['l'] < hi)]
    if not len(f): continue
    tr = ctx.load_tr(day, asset, tf); txmap = {}
    for l, tx in zip(tr['l'].tolist(), tr['tx'].tolist()): txmap.setdefault(tx, l)
    bts, bpx = ctx.load_bn(day, asset, 1); pm = ctx.load_pm(day, asset, tf)
    d = pd.DataFrame({'e': f['e'], 'tok': f['tok'], 'sd': f['sd'], 'p': f['p'].astype('f8'), 'sz': f['sz'].astype('f8'), 'tk': f['fee'] > 0,
                      't': [txmap.get(tx, 0) for tx in f['tx'].tolist()], 'ts': f['ts'].astype('i8')})
    d['matched'] = d.t > 0
    d.loc[~d.matched, 't'] = d.ts * 1_000_000 + 500_000
    d = d.sort_values('t')
    for (e, tok), g in d.groupby(['e', 'tok']):
        if e not in pm or e not in win: continue
        g = g.copy(); g['burst'] = (g.t.diff().fillna(1e12) > 2_000_000).cumsum()
        for _, b in g.groupby('burst'):
            t = int(b.t.iloc[0]); sgn = 1 if tok == 0 else -1
            p0 = ctx.px_at(bts, bpx, e * 1_000_000); pt = ctx.px_at(bts, bpx, t)
            r = lambda dt: sgn * 1e4 * np.log(pt / ctx.px_at(bts, bpx, t - dt))
            def q(dt):
                bk = ctx.book_at(pm[e], t + dt, 5_000_000)
                return ctx.side_quote(bk, tok) if bk else (np.nan, np.nan, np.nan)
            qm, q1, q5 = q(-1_000_000), q(1_000_000), q(5_000_000)
            usd = (b.p * b.sz).sum(); vw = usd / b.sz.sum()
            rows.append((day, e, tok, int(b.sd.iloc[0]), round(b.tk.mean(), 2), int(b.matched.iloc[0]), len(b), round(b.sz.sum(), 1), round(vw, 4), e + tf * 60 - t / 1e6,
                         sgn * 1e4 * np.log(pt / p0), r(500_000), r(2_000_000), r(10_000_000), r(60_000_000),
                         qm[0], qm[1], q1[0], q1[1], q1[2], q5[0], q5[1], int(win[e] == tok)))
    print(day, len(f), flush=True)
cols = 'day,e,tok,sd,tk,matched,n,sz,p,left,r_open,r_05,r_2,r_10,r_60,bid_m1,ask_m1,bid_p1,ask_p1,asz_p1,bid_p5,ask_p5,win'.split(',')
pd.DataFrame(rows, columns=cols).to_csv(f'out/wctx/{w8}-{ctx.AS[asset]}{tf}.csv', index=False)
