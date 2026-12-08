"""D2P report: usage d2p_report.py dev|val"""
import sys, numpy as np, pandas as pd
split = sys.argv[1]
HS = [5, 30, 60, 300]; COST = {'HL': 10.0, 'LT': 2.0}
rng = np.random.default_rng(1208)
print('| asset | M bp | H s | n | sig/day | gross bp | 90% CI | win | net HL | net Lighter | days+ (Lighter) | clears HL / LT |\n|---|---|---|---|---|---|---|---|---|---|---|---|')
for a in ('btc', 'eth'):
    df = pd.read_csv(f'out/d2p/sig-{a}.csv', header=None, names=['day', 'M', 't', 'sgn', 'ret', 'p0', 'pe'] + [f'g{h}' for h in HS])
    df = df[(df.day <= '2026-11-29') if split == 'dev' else (df.day >= '2026-11-30')]
    df['blk'] = df.t // 3_600_000_000
    for M in (4, 8, 16):
        d = df[df.M == M]
        for h in HS:
            x = d[['day', 'blk', f'g{h}']].dropna()
            g = x[f'g{h}'].values
            if len(g) < 5: continue
            grp = x.groupby('blk')[f'g{h}'].agg(['sum', 'count']).values
            idx = rng.integers(0, len(grp), size=(2000, len(grp)))
            bs = grp[idx, 0].sum(1) / grp[idx, 1].sum(1)
            lo, hi = np.percentile(bs, [5, 95])
            dm = x.groupby('day')[f'g{h}'].mean()
            m = g.mean()
            cl = '/'.join('yes' if (m - c >= 1 and lo - c > 0 and len(g) >= 150 and (dm > c).mean() >= .6) else 'no' for c in COST.values())
            print(f"| {a} | {M} | {h} | {len(g)} | {len(g)/x.day.nunique():.0f} | {m:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {(g>0).mean():.1%} | {m-10:+.2f} | {m-2:+.2f} | {(dm>2).mean():.0%} | {cl} |")
