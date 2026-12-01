"""Descriptive: how often a Pascal quote is still stale after a Polymarket move (dev cache only).

Event: the Polymarket long mid (exchange time) moves >= 2c from its value 250 ms earlier (one event per market per
1 s, first crossing). Old mid = PM mid 250 ms before the event, new mid = PM mid at the event.
Stale at +d: the Pascal mid (state_time; as published, both venues in exchange time) at event + d has moved less than
1c toward the new mid from the Pascal mid at the event (or its book is one-sided/missing). Also reported: Pascal's
touch on the side the move favours (bid for an up move, ask for a down move) is still on the old side of the new PM mid
by >= 1c, i.e. a taker could still trade the stale price (before fees).
Clean subset: Polymarket spread <= 3c at the event and the Polymarket mid at +d still >= 2c from the old mid.

usage: python pascal/px_stale.py DAY [DAY ...]   (reads ~/pascal-data/cache/DAY/*.npz)
"""

import json
import sys
from pathlib import Path

import numpy as np

CACHE = Path.home() / "pascal-data" / "cache"
DELAYS = (200, 500, 1000, 5000)


def mid(a):
    return (a[:, 1] + a[:, 7]) / 2


def at_idx(t_arr, t):
    return np.searchsorted(t_arr, t, side="right") - 1


def events(M, thr=0.02, look=250.0, gap=1000.0):
    if len(M) < 2:
        return []
    t, m = M[:, 0], mid(M)
    ok = np.isfinite(m)
    t, m = t[ok], m[ok]
    out, last = [], -1e18
    j0 = 0
    for i in range(len(t)):
        while t[j0] < t[i] - look:
            j0 += 1
        # mid as of t - look: the last row at or before that time
        k = j0 - 1 if j0 > 0 else None
        if k is None:
            continue
        d = m[i] - m[k]
        if abs(d) >= thr - 1e-9 and t[i] - last >= gap:
            out.append((t[i], m[k], m[i]))
            last = t[i]
    return out


def main(days):
    tot = {d: [0, 0] for d in DELAYS}
    tch = {d: [0, 0] for d in DELAYS}
    cln = {d: [0, 0, 0] for d in DELAYS}  # clean subset: PM spread <= 3c at the event and the move still >= 2c at +d
    per_day = {}
    nmk = set()
    for day in days:
        cd = CACHE / day
        meta = json.loads((cd / "meta.json").read_text())
        ne = 0
        for f in sorted(cd.glob("*.npz")):
            z = np.load(f)
            P, M = z["P"], z["M"]
            if len(P) < 2 or len(M) < 2:
                continue
            pt, pm_ = P[:, 0], mid(P)
            mt, mm_ = M[:, 0], mid(M)
            for t0, old, new in events(M):
                i0 = at_idx(pt, t0)
                if i0 < 0 or not np.isfinite(pm_[i0]):
                    continue
                ne += 1
                nmk.add(f.stem)
                sgn = 1.0 if new > old else -1.0
                p0 = pm_[i0]
                for d in DELAYS:
                    i = at_idx(pt, t0 + d)
                    pd = pm_[i]
                    stale = (not np.isfinite(pd)) or sgn * (pd - p0) < 0.01 - 1e-9
                    tot[d][0] += int(stale)
                    tot[d][1] += 1
                    touch = P[i, 7] if sgn > 0 else P[i, 1]  # ask after an up move, bid after a down move
                    tradeable = np.isfinite(touch) and sgn * (new - touch) >= 0.01 - 1e-9
                    tch[d][0] += int(tradeable)
                    tch[d][1] += 1
                    j0, j = at_idx(mt, t0), at_idx(mt, t0 + d)
                    if M[j0, 7] - M[j0, 1] <= 0.03 + 1e-9 and np.isfinite(mm_[j]) and sgn * (mm_[j] - old) >= 0.02 - 1e-9:
                        cln[d][0] += int(stale)
                        cln[d][1] += 1
                        cln[d][2] += int(tradeable)
        per_day[day] = ne
        print(day, meta.get("lag_pas_ms"), "events", ne, flush=True)
    res = {"events_per_day": per_day, "markets": len(nmk),
           "stale_mid": {d: (tot[d][0], tot[d][1]) for d in DELAYS},
           "stale_touch_tradeable": {d: (tch[d][0], tch[d][1]) for d in DELAYS},
           "clean_stale_n_tradeable": {d: tuple(cln[d]) for d in DELAYS}}
    print(json.dumps(res))
    return res


if __name__ == "__main__":
    main(sys.argv[1:])
