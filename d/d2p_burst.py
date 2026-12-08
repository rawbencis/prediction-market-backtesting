"""D2P: perp continuation after a Binance USD-M burst. Plan: frozen/D2P_plan.json.
usage: d2p_burst.py DAY [DAY...]  -> appends per-signal rows to out/d2p/sig-<asset>.csv
"""
import sys, os, glob
import numpy as np
BN_DT = np.dtype([('local_us', '<i8'), ('trade_ms', '<i8'), ('src', 'u1'), ('asset', 'u1'), ('price', '<f8')])
assert BN_DT.itemsize == 26
REC = os.path.expanduser('~/shadow-rec')
OUT = 'out/d2p'
MS = [4, 8, 16]
HS = [5, 30, 60, 300]
W_US, STALE_US, DEB_US, DELAY_US = 500_000, 1_500_000, 2_000_000, 1_000_000

def load_day(day, asset):
    ts, px = [], []
    for f in sorted(glob.glob(f'{REC}/{day}/bn-*.bin')):
        n = os.path.getsize(f) // 26
        if n == 0:
            continue
        a = np.fromfile(f, dtype=BN_DT, count=n)
        m = (a['src'] == 1) & (a['asset'] == asset) & (a['price'] > 0)
        ts.append(a['local_us'][m].copy()); px.append(a['price'][m].copy())
        del a
    if not ts:
        return np.zeros(0, 'i8'), np.zeros(0)
    ts = np.concatenate(ts); px = np.concatenate(px)
    o = np.argsort(ts, kind='stable')
    return ts[o], px[o]

def signals(ts, px, M):
    i_ref = np.searchsorted(ts, ts - W_US, side='right') - 1
    ok = i_ref >= 0
    ir = np.clip(i_ref, 0, None)
    ok &= (ts - W_US - ts[ir]) <= STALE_US
    ret = np.zeros(len(ts)); ret[ok] = 1e4 * np.log(px[ok] / px[ir[ok]])
    cand = np.nonzero(ok & (np.abs(ret) >= M))[0]
    out = []; last = -10**18
    for i in cand:
        if ts[i] - last >= DEB_US:
            out.append(i); last = ts[i]
    return np.array(out, dtype='i8'), ret

def at(ts, px, t):
    j = np.searchsorted(ts, t, side='right') - 1
    return px[j], ts[j]

def main():
    os.makedirs(OUT, exist_ok=True)
    for day in sys.argv[1:]:
        for asset, name in ((0, 'btc'), (1, 'eth')):
            ts, px = load_day(day, asset)
            if len(ts) < 1000:
                print(day, name, 'no data', len(ts)); continue
            rows = []
            for M in MS:
                idx, ret = signals(ts, px, M)
                if len(idx) == 0: continue
                t0 = ts[idx]; sgn = np.sign(ret[idx])
                pe, te = at(ts, px, t0 + DELAY_US)
                good = (t0 + DELAY_US - te) <= 5_000_000  # entry price no older than 5 s
                cols = [np.full(len(idx), M), t0, sgn, ret[idx], px[idx], pe]
                for H in HS:
                    tx = t0 + DELAY_US + H * 1_000_000
                    pxh, txh = at(ts, px, tx)
                    g = sgn * 1e4 * np.log(pxh / pe)
                    g[(tx > ts[-1]) | ((tx - txh) > 10_000_000) | ~good] = np.nan
                    cols.append(g)
                rows.append(np.column_stack(cols))
            if rows:
                r = np.vstack(rows)
                with open(f'{OUT}/sig-{name}.csv', 'a') as fh:
                    for x in r:
                        fh.write(f"{day},{int(x[0])},{int(x[1])},{int(x[2])},{x[3]:.3f},{x[4]:.6g},{x[5]:.6g}," + ','.join(f'{v:.3f}' for v in x[6:]) + '\n')
            print(day, name, 'trades', len(ts), 'signals', {M: int((np.vstack(rows)[:, 0] == M).sum()) if rows else 0 for M in MS}, flush=True)

if __name__ == '__main__':
    main()
