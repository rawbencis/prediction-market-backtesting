"""Open-time sampler for W6. usage: snap_open.py DAY [DAY...] -> out/snapo/snapo-<DAY>.npy
BTC 5m is NOT sampled from 2026-11-30 (rule 4)."""
import sys, os, glob, csv, numpy as np
sys.path.insert(0, 'd'); import ctx
DS = [-30, -10, 5, 15]
OUT_DT = np.dtype([('day', 'S10'), ('a', 'u1'), ('tf', 'u1'), ('e', '<u4'), ('d', 'i2'), ('h', 'f4'), ('r_60', 'f4'),
                   ('b0', 'f4'), ('a0', 'f4'), ('bs0', 'f4'), ('as0', 'f4'), ('age0', 'f4'),
                   ('b1', 'f4'), ('a1', 'f4'), ('bs1', 'f4'), ('as1', 'f4'), ('age1', 'f4'), ('win', 'i1')])
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-'); win[(ctx.AS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
os.makedirs('out/snapo', exist_ok=True)
def bk(l, b, a, bs, as_, t):
    j = np.searchsorted(l, t, side='right') - 1
    if j < 0 or (b[j] == 0 and a[j] == 0): return (np.nan,) * 5
    return b[j] / 1e4, a[j] / 1e4, bs[j], as_[j], (t - l[j]) / 1e6
for day in sys.argv[1:]:
    import pandas as pd
    d0 = int(pd.Timestamp(day).timestamp())
    sec = {}
    for a in range(5):
        ts, px = ctx.load_bn(day, a, 1)
        if len(ts) < 100: continue
        grid = (d0 + np.arange(-5, 86400 + 5)) * 1_000_000
        j = np.searchsorted(ts, grid, side='right') - 1
        v = np.where(j >= 0, px[np.clip(j, 0, None)], np.nan)
        sec[a] = v  # v[k] = last price at second d0 - 5 + k
    files = sorted(glob.glob(f'{ctx.REC}/{day}/pm-*.bin')); rows = []; prev = np.zeros(0, ctx.PM_DT); done = set()
    for fi, f in enumerate(files):
        cur = ctx._read(f, ctx.PM_DT)
        if not len(cur): continue
        x = np.concatenate([prev, cur]); t_lo = cur['l'][0]; t_hi = cur['l'][-1] - 1_500_000 if fi < len(files) - 1 else cur['l'][-1]
        prev = cur[cur['l'] >= cur['l'][-1] - 120_000_000]
        o = np.lexsort((x['l'], x['e'], x['tf'], x['a'])); x = x[o]
        key = x['a'].astype('i8') * 10**12 + x['tf'].astype('i8') * 10**10 + x['e'].astype('i8')
        ks, idx = np.unique(key, return_index=True); idx = list(idx) + [len(x)]
        for k in range(len(ks)):
            s = x[idx[k]:idx[k + 1]]; a, tf, e = int(s['a'][0]), int(s['tf'][0]), int(s['e'][0])
            if (a, tf, e) not in win or a not in sec: continue
            if a == 0 and tf == 5 and e >= 1795996800: continue
            v = sec[a]; k0 = e - d0 + 5
            if k0 - 61 < 0 or k0 + 20 >= len(v): continue
            for d in DS:
                t = (e + d) * 1_000_000
                if not (t_lo <= t < t_hi) or (a, tf, e, d) in done: continue
                done.add((a, tf, e, d))
                S = v[k0 + d]
                w = v[k0 - 59:k0 + 1].copy()          # seconds start-59 .. start
                if d < 0: w[60 + d:] = S              # not yet known: fill with the current price
                K = np.nanmean(w)
                q0 = bk(s['l'], s['bid'], s['ask'], s['bs'], s['as_'], t); q1 = bk(s['l'], s['bid'], s['ask'], s['bs'], s['as_'], t + 1_000_000)
                rows.append((day, a, tf, e, d, 1e4 * np.log(S / K), 1e4 * np.log(S / v[k0 + d - 60])) + q0 + q1 + (1 if win[(a, tf, e)] == 0 else 0,))
    out = np.array(rows, dtype=OUT_DT); np.save(f'out/snapo/snapo-{day}.npy', out); print(day, len(out), flush=True)
