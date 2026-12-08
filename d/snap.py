"""Snapshot sampler: per market and time-left L, Binance state and the UP book at t and t+1/2 s.
usage: snap.py DAY [DAY...] -> out/snap/snap-<DAY>.npy   (hour files streamed; BTC 5m is NOT sampled after 2026-11-29: rule 4)"""
import sys, os, glob, csv, numpy as np
sys.path.insert(0, 'd'); import ctx
L5 = [285, 270, 240, 210, 180, 150, 120, 90, 60, 45, 30, 20, 10, 5]
L15 = [870, 840, 780, 720, 600, 480, 360, 300, 240, 180, 120, 90, 60, 45, 30, 20, 10, 5]
OUT_DT = np.dtype([('day', 'S10'), ('a', 'u1'), ('tf', 'u1'), ('e', '<u4'), ('L', '<u2'), ('r_open', 'f4'), ('r_60', 'f4'), ('r_10', 'f4'), ('r_2', 'f4'),
                   ('b0', 'f4'), ('a0', 'f4'), ('bs0', 'f4'), ('as0', 'f4'), ('age0', 'f4'),
                   ('b1', 'f4'), ('a1', 'f4'), ('bs1', 'f4'), ('as1', 'f4'), ('age1', 'f4'),
                   ('b2', 'f4'), ('a2', 'f4'), ('age2', 'f4'), ('win', 'i1')])
win = {}
for r in csv.reader(open('cache/gamma/winners.csv')):
    s = r[0].split('-'); win[(ctx.AS.index(s[0]), int(s[2][:-1]), int(s[3]))] = 0 if r[1] == 'UP' else 1
os.makedirs('out/snap', exist_ok=True)
def bk(l, b, a, bs, as_, t):
    j = np.searchsorted(l, t, side='right') - 1
    if j < 0 or (b[j] == 0 and a[j] == 0): return (np.nan,) * 5
    return b[j] / 1e4, a[j] / 1e4, bs[j], as_[j], (t - l[j]) / 1e6
for day in sys.argv[1:]:
    bn = {a: ctx.load_bn(day, a, 1) for a in range(5)}
    files = sorted(glob.glob(f'{ctx.REC}/{day}/pm-*.bin')); rows = []; prev = np.zeros(0, ctx.PM_DT); done = set()
    for fi, f in enumerate(files):
        cur = ctx._read(f, ctx.PM_DT)
        if not len(cur): continue
        x = np.concatenate([prev, cur]); t_lo = cur['l'][0]; t_hi = cur['l'][-1] - 2_500_000 if fi < len(files) - 1 else cur['l'][-1]
        prev = cur[cur['l'] >= cur['l'][-1] - 1_200_000_000]  # last 20 min
        o = np.lexsort((x['l'], x['e'], x['tf'], x['a'])); x = x[o]
        key = x['a'].astype('i8') * 10**12 + x['tf'].astype('i8') * 10**10 + x['e'].astype('i8')
        ks, idx = np.unique(key, return_index=True); idx = list(idx) + [len(x)]
        for k in range(len(ks)):
            s = x[idx[k]:idx[k + 1]]; a, tf, e = int(s['a'][0]), int(s['tf'][0]), int(s['e'][0])
            if (a, tf, e) not in win: continue
            if a == 0 and tf == 5 and e >= 1795996800: continue  # BTC 5m from 2026-11-30 00:00 UTC: closed (rule 4)
            bts, bpx = bn[a]
            if len(bts) < 100: continue
            p0 = ctx.px_at(bts, bpx, e * 1_000_000)
            for L in (L5 if tf == 5 else L15):
                t = (e + tf * 60 - L) * 1_000_000
                if not (t_lo <= t < t_hi) or (a, tf, e, L) in done: continue
                done.add((a, tf, e, L))
                l = s['l']; q0 = bk(l, s['bid'], s['ask'], s['bs'], s['as_'], t); q1 = bk(l, s['bid'], s['ask'], s['bs'], s['as_'], t + 1_000_000); q2 = bk(l, s['bid'], s['ask'], s['bs'], s['as_'], t + 2_000_000)
                pt = ctx.px_at(bts, bpx, t); r = lambda dt: 1e4 * np.log(pt / ctx.px_at(bts, bpx, t - dt))
                rows.append((day, a, tf, e, L, 1e4 * np.log(pt / p0), r(60_000_000), r(10_000_000), r(2_000_000)) + q0 + q1 + (q2[0], q2[1], q2[4]) + (1 if win[(a, tf, e)] == 0 else 0,))
    out = np.array(rows, dtype=OUT_DT); np.save(f'out/snap/snap-{day}.npy', out)
    print(day, len(out), 'bn rows', [len(bn[a][0]) for a in range(5)], flush=True)
