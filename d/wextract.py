"""Extract all census rows of the queued wallets (scout/queue.csv) into out/w/<wallet8>.npy, one pass, a day at a time."""
import os, glob, csv, numpy as np
ACT_DT = np.dtype([("l", "<i8"), ("x", "<i8"), ("ts", "<u4"), ("a", "u1"), ("tf", "u1"), ("e", "<u4"), ("tok", "u1"),
                   ("sd", "u1"), ("p", "<f4"), ("sz", "<f4"), ("fee", "<f4"), ("w", "S20"), ("tx", "S32")])
REC = os.path.expanduser('~/shadow-rec')
import sys
ws = [r['wallet'][2:] for r in csv.DictReader(open('scout/queue.csv'))] if len(sys.argv) < 2 else sys.argv[1:]
keys = {bytes.fromhex(w): w for w in ws}
kv = np.array([np.void(k) for k in keys], dtype='V20')
out = {w: [] for w in ws}
for d in sorted(glob.glob(f'{REC}/2026-*')):
    for f in sorted(glob.glob(f'{d}/act-*.bin')):
        n = os.path.getsize(f) // 92
        if not n: continue
        a = np.fromfile(f, dtype=ACT_DT, count=n)
        wv = np.frombuffer(a['w'].tobytes(), dtype='V20')
        m = np.isin(wv, kv)
        if m.any():
            sel = a[m]; wsel = wv[m]
            for k, w in keys.items():
                mm = wsel == np.void(k)
                if mm.any(): out[w].append(sel[mm].copy())
    print(os.path.basename(d), flush=True)
os.makedirs('out/w', exist_ok=True)
for w, parts in out.items():
    if parts:
        x = np.concatenate(parts); np.save(f'out/w/{w[:8]}.npy', x); print(w[:8], len(x))
