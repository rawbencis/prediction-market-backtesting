"""M1 (descriptive): markout of maker BUY fills on BTC 5m for the top maker wallets vs all maker fills.
usage: m1_markout.py DAY [DAY...] -> out/m1.csv rows (group, n, shares, markout at +1/+5/+30 s in c/share, settle c/share)"""
import sys, os, csv, glob, numpy as np, pandas as pd
sys.path.insert(0, 'd'); import ctx
ACT_DT = np.dtype([("l", "<i8"), ("x", "<i8"), ("ts", "<u4"), ("a", "u1"), ("tf", "u1"), ("e", "<u4"), ("tok", "u1"), ("sd", "u1"), ("p", "<f4"), ("sz", "<f4"), ("fee", "<f4"), ("w", "S20"), ("tx", "S32")])
TOP = {'3725d52f': 'pair-buy makers (0x3725, 0x32ed, 0xc2ad)', '32ed2e54': 'pair-buy makers (0x3725, 0x32ed, 0xc2ad)', 'c2ad03f7': 'pair-buy makers (0x3725, 0x32ed, 0xc2ad)',
       'c53375ff': 'pair builders (0xc533, 0x0ca4, 0xd844)', '0ca4e9d2': 'pair builders (0xc533, 0x0ca4, 0xd844)', 'd84403ef': 'pair builders (0xc533, 0x0ca4, 0xd844)',
       'a7349eac': 'sell-side makers (0xa734, 0x949f, 0x484e)', '949ff46e': 'sell-side makers (0xa734, 0x949f, 0x484e)', '484e5213': 'sell-side makers (0xa734, 0x949f, 0x484e)'}
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-')
    if s[0] == 'btc' and s[2] == '5m': win[int(s[3])] = 0 if r[1] == 'UP' else 1
out = []
for day in sys.argv[1:]:
    parts = []
    for f in sorted(glob.glob(f'{ctx.REC}/{day}/act-*.bin')):
        a = np.fromfile(f, dtype=ACT_DT, count=os.path.getsize(f) // 92)
        a = a[(a['a'] == 0) & (a['tf'] == 5) & ~(a['fee'] > 0)]
        parts.append(a)
    a = np.concatenate(parts)
    tr = ctx.load_tr(day, 0, 5); txl = {}
    for l, tx in zip(tr['l'].tolist(), tr['tx'].tolist()): txl.setdefault(tx, l)
    pm = ctx.load_pm(day, 0, 5)
    w8 = [bytes(x).hex()[:8] for x in np.frombuffer(a['w'].tobytes(), dtype='V20')]
    t = np.array([txl.get(tx, 0) for tx in a['tx'].tolist()])
    for i in range(len(a)):
        e = int(a['e'][i])
        if t[i] == 0 or e not in pm or e not in win: continue
        tok, sd, p, sz = int(a['tok'][i]), int(a['sd'][i]), float(a['p'][i]), float(a['sz'][i])
        # express every maker fill as a BUY of some token at price q: a SELL of tok at p is a BUY of the other token at 1-p
        btok, q = (tok, p) if sd == 0 else (1 - tok, 1 - p)
        if not (0.05 <= q <= 0.95): continue
        ms = []
        for dt in (1_000_000, 5_000_000, 30_000_000):
            bk = ctx.book_at(pm[e], t[i] + dt, 5_000_000)
            if bk is None or bk[0] == 0 or bk[1] == 0: ms.append(np.nan); continue
            mid = (bk[0] + bk[1]) / 2; ms.append((mid if btok == 0 else 1 - mid) - q)
        left = e + 300 - t[i] / 1e6
        out.append((day, TOP.get(w8[i], 'all other makers'), sz, q, left, ms[0], ms[1], ms[2], (1.0 if win[e] == btok else 0.0) - q))
    print(day, len(a), flush=True)
d = pd.DataFrame(out, columns=['day', 'grp', 'sz', 'q', 'left', 'm1', 'm5', 'm30', 'settle'])
d.to_pickle('out/m1.pkl')
print('| maker group | fills | shares | markout +1 s (¢/share) | +5 s | +30 s | to settlement | share with ≥ 30 s left |\n|---|---|---|---|---|---|---|---|')
wm = lambda g, c: 100 * np.nansum(g[c] * g.sz) / g.sz[g[c].notna()].sum()
for grp, g in sorted(d.groupby('grp'), key=lambda kv: kv[0]):
    g2 = g[g.left >= 35]
    print(f"| {grp} | {len(g2):,} | {g2.sz.sum():,.0f} | {wm(g2,'m1'):+.2f} | {wm(g2,'m5'):+.2f} | {wm(g2,'m30'):+.2f} | {wm(g2,'settle'):+.2f} | {len(g2)/len(g):.0%} |")
