"""Loaders for shadow-rec (one day, one hour file at a time) and helpers. Import with PYTHONPATH=d."""
import os, glob, numpy as np
REC = os.path.expanduser('~/shadow-rec')
PM_DT = np.dtype([('l', '<i8'), ('x', '<i8'), ('a', 'u1'), ('tf', 'u1'), ('e', '<u4'), ('bid', '<u2'), ('ask', '<u2'), ('bs', '<f4'), ('as_', '<f4')])
TR_DT = np.dtype([('l', '<i8'), ('x', '<i8'), ('a', 'u1'), ('tf', 'u1'), ('e', '<u4'), ('tok', 'u1'), ('sd', 'u1'), ('p', '<u2'), ('sz', '<f4'), ('fr', '<u2'), ('tx', 'S32')])
BN_DT = np.dtype([('l', '<i8'), ('x', '<i8'), ('src', 'u1'), ('a', 'u1'), ('p', '<f8')])
assert PM_DT.itemsize == 34 and TR_DT.itemsize == 64 and BN_DT.itemsize == 26
AS = ("btc", "eth", "sol", "xrp", "doge")

def _hours(day, kind):
    return sorted(glob.glob(f'{REC}/{day}/{kind}-*.bin'))

def _read(f, dt):
    n = os.path.getsize(f) // dt.itemsize
    return np.fromfile(f, dtype=dt, count=n) if n else np.zeros(0, dt)

def load_bn(day, asset, src=1):
    ts, px = [], []
    for f in _hours(day, 'bn'):
        a = _read(f, BN_DT); m = (a['src'] == src) & (a['a'] == asset) & (a['p'] > 0)
        ts.append(a['l'][m].copy()); px.append(a['p'][m].copy())
    if not ts: return np.zeros(0, 'i8'), np.zeros(0)
    ts = np.concatenate(ts); px = np.concatenate(px); o = np.argsort(ts, kind='stable')
    return ts[o], px[o]

def load_pm(day, asset, tf):
    """returns dict epoch -> (l, bid, ask, bs, as) arrays sorted by local time; prices in $; bid=ask=0 rows kept (book unknown)."""
    parts = []
    for f in _hours(day, 'pm'):
        a = _read(f, PM_DT); m = (a['a'] == asset) & (a['tf'] == tf)
        parts.append(a[m][['l', 'e', 'bid', 'ask', 'bs', 'as_']].copy())
    if not parts: return {}
    a = np.concatenate(parts); o = np.lexsort((a['l'], a['e'])); a = a[o]
    out = {}
    es, idx = np.unique(a['e'], return_index=True)
    idx = list(idx) + [len(a)]
    for k, e in enumerate(es):
        s = a[idx[k]:idx[k + 1]]
        out[int(e)] = (s['l'].copy(), s['bid'] / 1e4, s['ask'] / 1e4, s['bs'].copy(), s['as_'].copy())
    return out

def load_tr(day, asset=None, tf=None):
    parts = []
    for f in _hours(day, 'tr'):
        a = _read(f, TR_DT)
        if asset is not None: a = a[(a['a'] == asset) & (a['tf'] == tf)]
        parts.append(a)
    return np.concatenate(parts) if parts else np.zeros(0, TR_DT)

def book_at(bk, t, max_age_us=2_000_000):
    """UP book (bid, ask, bid size, ask size, age_us) at local time t; None if unknown or older than max_age."""
    l, b, a, bs, as_ = bk
    j = np.searchsorted(l, t, side='right') - 1
    if j < 0: return None
    if b[j] == 0 and a[j] == 0: return None
    return b[j], a[j], bs[j], as_[j], t - l[j]

def px_at(ts, px, t):
    j = np.searchsorted(ts, t, side='right') - 1
    return px[j] if j >= 0 else np.nan

def side_quote(bk, tok):
    """(bid, ask, ask size) of token tok (0 UP / 1 DOWN) from an UP book tuple (bid, ask, bs, as, age)."""
    b, a, bs, as_, age = bk
    return (b, a, as_) if tok == 0 else (1 - a if a > 0 else 0, 1 - b if b > 0 else 0, bs)
