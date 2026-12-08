import glob, pandas as pd, numpy as np
G = []; S = []
for f in sorted(glob.glob('out/census/day-*.pkl')):
    g, s = pd.read_pickle(f); G.append(g); S.append(s)
g = pd.concat(G); s = pd.concat(S)
skip = [x.strip()[2:] for x in open('out/census/skip_d1.txt')] + ['129246be', '239e726f', 'c387c2a4', '13c621']
A = g.groupby('w').agg(pnl=('pnl', 'sum'), n=('n', 'sum'), usd=('usd', 'sum'), ntk=('ntk', 'sum'), fee=('fee', 'sum'), days=('day', 'nunique'),
                       dpos=('pnl', lambda x: (x > 0).mean()), maxmk=('maxmk', 'max'), pnl_tk=('pnl_tk', 'sum'), nmk=('nmk', 'sum'), worst=('pnl', 'min'), best=('pnl', 'max'))
A['tk_share'] = A.ntk / A.n; A['c_per_usd'] = 100 * A.pnl / A.usd; A['mk_share'] = A.maxmk / A.pnl; A['bestday'] = A.best / A.pnl
print('wallets', len(A), 'with pnl>0', (A.pnl > 0).sum(), 'total pnl all wallets', round(A.pnl.sum()), 'fees', round(A.fee.sum()))
Q = A[(A.n >= 300) & (A.days >= 10) & (A.dpos >= .6) & (A.pnl > 0) & (A.mk_share <= .2)].copy()
print('qualify', len(Q))
Q['skip'] = [any(w.startswith(k) for k in skip) for w in Q.index]
Q = Q.sort_values('pnl', ascending=False)
seg = s.groupby(['w', 'a', 'tf']).agg(pnl=('pnl', 'sum'), usd=('usd', 'sum')).reset_index()
AS = ['btc', 'eth', 'sol', 'xrp', 'doge']
def segs(w):
    x = seg[seg.w == w].sort_values('usd', ascending=False)
    tot = x.usd.sum()
    return ' '.join(f"{AS[a]}{tf}:{u/tot:.0%}/{p:+.0f}" for a, tf, p, u in zip(x.a, x.tf, x.pnl, x.usd) if u / tot >= .08)
top = Q[~Q.skip].head(30)
Q.head(60).to_csv('out/census/qualify_top60.csv')
print('| rank | wallet | P&L $ | trades | $ traded | ¢/$ | taker share | taker P&L $ | days | days + | top market share | best day share | segments (share of $ / P&L) |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for i, (w, r) in enumerate(top.iterrows(), 1):
    print(f"| {i} | 0x{w[:10]}… | {r.pnl:,.0f} | {r.n:,.0f} | {r.usd:,.0f} | {r.c_per_usd:+.2f} | {r.tk_share:.0%} | {r.pnl_tk:,.0f} | {r.days} | {r.dpos:.0%} | {r.mk_share:.0%} | {r.bestday:.0%} | {segs(w)} |")
print('\nskipped (already dissected) in the top 60:', [w[:8] for w in Q.head(60).index[Q.head(60).skip]])
import csv
with open('scout/queue.csv', 'w') as fh:
    fh.write('wallet,rank,pnl_usd,trades,taker_share,status,verdict\n')
    for i, (w, r) in enumerate(top.iterrows(), 1):
        fh.write(f'0x{w},{i},{r.pnl:.0f},{r.n:.0f},{r.tk_share:.2f},queued,\n')
