"""D3F report. usage: d3f_report.py dev|val"""
import sys, numpy as np, pandas as pd
split = sys.argv[1]
T0, TS, T1 = 1785542400, 1793491200, 1796688000  # 08-01, 11-01, 12-08
lo, hi = (T0, TS) if split == 'dev' else (TS, T1)
COST = {'lt': 1.0e-4, 'hl': 5.0e-4, 'bn': 5.5e-4}
rng = np.random.default_rng(1208)
def load(v, a):
    d = pd.read_csv(f'cache/funding/{v}_{a}.csv', header=None, usecols=[0, 1, 3], names=['ts', 'r', 'ih'])
    d['h'] = (d.ts + 1800) // 3600 * 3600
    if v == 'bn':  # spread each payment back over its interval, hourly
        rows = [(h - k * 3600, r) for h, r, ih in zip(d.h, d.r, d.ih) for k in range(int(ih))]
        d = pd.DataFrame(rows, columns=['h', 'r'])
    return d.groupby('h').r.mean()
print('levels (mean APR over the split):')
for a in ('BTC', 'ETH', 'SOL'):
    s = {v: load(v, a) for v in ('lt', 'hl', 'bn')}
    print(' ', a, {v: f"{x[(x.index>=lo)&(x.index<hi)].mean()*8760:+.1%}" for v, x in s.items()}, 'hours', {v: int(((x.index>=lo)&(x.index<hi)).sum()) for v, x in s.items()})
print('\n| asset | pair | L h | T APR | days in position | flips | gross APR per leg-$ | net APR per leg-$ | net APR on $2 gross | daily 90% CI lower (bp/day) | days+ | clears |\n|---|---|---|---|---|---|---|---|---|---|---|---|')
for a in ('BTC', 'ETH', 'SOL'):
    s = {v: load(v, a) for v in ('lt', 'hl', 'bn')}
    for x in ('hl', 'bn'):
        df = pd.concat([s['lt'].rename('a'), s[x].rename('b')], axis=1).dropna().sort_index()
        df['d'] = df.a - df.b
        for L in (24, 168):
            tr = df.d.rolling(L).mean().shift(1)  # known at the start of the hour
            for T in (0.0, 0.10):
                dec = df.index % 28800 == 0
                sig = np.where(tr * 8760 >= max(T, 1e-12), 1, np.where(tr * 8760 <= -max(T, 1e-12), -1, 0)).astype(float)
                sig[tr.isna().values] = 0
                pos = pd.Series(np.where(dec, sig, np.nan), index=df.index).ffill().fillna(0)
                # pos=+1: short Lighter (receive f_lt), long X (pay f_x)
                pnl = pos * df.d
                turn = pos.diff().abs().fillna(0)
                cost = turn * (COST['lt'] + COST[x])
                m = (df.index >= lo) & (df.index < hi)
                net = (pnl - cost)[m]; gro = pnl[m]; p = pos[m]
                day = net.index // 86400
                dn = net.groupby(day).sum(); inpos = (p != 0).groupby(day).any()
                dn_in = dn[inpos.values]
                n_days = int(inpos.sum()); hrs = int((p != 0).sum())
                if hrs == 0:
                    print(f'| {a} | Lighter-{x} | {L} | {T:.0%} | 0 | 0 | – | – | – | – | – | no |'); continue
                apr_g = gro.sum() / hrs * 8760; apr_n = net.sum() / hrs * 8760
                bs = rng.choice(dn_in.values, size=(2000, len(dn_in))).mean(1) if len(dn_in) else np.array([0])
                lo5 = np.percentile(bs, 5) * 1e4
                dp = (dn_in > 0).mean()
                ok = apr_n / 2 >= 0.10 and lo5 > 0 and dp >= .6 and n_days >= 30
                print(f"| {a} | Lighter-{x} | {L} | {T:.0%} | {n_days} | {int(turn[m].sum())} | {apr_g:+.1%} | {apr_n:+.1%} | {apr_n/2:+.1%} | {lo5:+.2f} | {dp:.0%} | {'yes' if ok else 'no'} |")
