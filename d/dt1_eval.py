"""DT1: build samples (out/dt1_samples.csv) and evaluate. usage: dt1_eval.py build | dev | val [theta h]"""
import sys, os, json, glob, math, re, datetime as dt, numpy as np, pandas as pd
C = 'cache/d1'; HS = [20, 16, 12, 8, 4, 2]
SYNC = os.environ.get('DT1_SYNC') == '1'   # post-hoc check: model evaluated at the time of the Polymarket price point
SAMPLES = 'out/dt1_samples_sync.csv' if SYNC else 'out/dt1_samples.csv'
MON = {m: i + 1 for i, m in enumerate(['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'])}
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
YR = 365.0 * 86400
def touch_prob(S, K, sig, tau_s):
    """P(the path touches K before the end), log-normal, zero rate. Reach if K > S, dip if K < S."""
    if (K - S) == 0: return 1.0
    up = K > S; b = abs(math.log(K / S)); v = sig * math.sqrt(tau_s / YR)
    if v <= 0: return 0.0
    mu_tau = (-0.5 if up else 0.5) * v * v            # drift of ln S toward (reach) / of -ln S (dip): -(sigma^2/2) for ln S
    # work in X = +/- ln(S_t/S) so that the barrier is at b > 0; drift of X is m = -v^2/2 for reach, +v^2/2 for dip
    m = -0.5 * v * v if up else 0.5 * v * v
    return min(1.0, N((-b + m) / v) + math.exp(2 * m * b / (v * v)) * N((-b - m) / v))
def build(sfx='', evdir=C, out=None):
    rows = []
    for coin, cur, sym in (('bitcoin', 'BTC', 'BTCUSDT'), ('ethereum', 'ETH', 'ETHUSDT')):
        kl = pd.read_csv(f'{C}/klhl_{sym}{sfx}.csv', header=None, names=['t', 'h', 'l', 'c']); kts = kl.t.values; kc = kl.c.values; kh = kl.h.values; klo = kl.l.values
        db = pd.read_csv(f'{C}/dbt_{cur}{sfx}.csv', header=None, names=['ts', 'inst', 'iv', 'idx', 'px', 'amt'])
        sp = db.inst.str.split('-', expand=True)
        def exp_ts(s):
            return int(dt.datetime(2000 + int(s[-2:]), MON[s[-5:-2]], int(s[:-5]), 8, tzinfo=dt.timezone.utc).timestamp())
        emap = {s: exp_ts(s) for s in sp[1].unique()}
        db['E'] = sp[1].map(emap); db['K'] = sp[2].astype(float); db['t'] = db.ts // 1000
        db = db[(db.iv > 5) & (db.iv < 400)].sort_values('t'); dts = db.t.values
        for f in sorted(glob.glob(f'{evdir}/evt_what-price-will-{coin}-hit-on-*.json')):
            for m in json.load(open(f)):
                if not m['tok'] or not m['end'] or not m['closed'] or not m['title']: continue
                try: op = json.loads(m['op']); y = 1 if op[0] == '1' else 0 if op[1] == '1' else None
                except Exception: y = None
                if y is None: continue
                up = '↑' in m['title']; K = float(re.sub(r'[^0-9.]', '', m['title']))
                T = int(dt.datetime.fromisoformat(m['end'].replace('Z', '+00:00')).timestamp()); T0 = T - 86400
                pf = f"{evdir}/pht_{m['slug']}.json"
                if not os.path.exists(pf): continue
                ph = json.load(open(pf))
                if not ph: continue
                pt = np.array([x['t'] for x in ph]); pp = np.array([x['p'] for x in ph])
                for h in HS:
                    t = T - h * 3600
                    j = np.searchsorted(pt, t, side='right') - 1
                    if j < 0 or t - pt[j] > 1200: continue
                    p_pm = pp[j]
                    if not (0.05 <= p_pm <= 0.95): continue
                    age = t - pt[j]
                    if SYNC: t = int(pt[j])
                    k0, k1 = np.searchsorted(kts, T0), np.searchsorted(kts, t - 60, side='right')
                    if k1 <= k0 or t - 60 - kts[k1 - 1] > 300: continue
                    if (up and kh[k0:k1].max() >= K) or ((not up) and klo[k0:k1].min() <= K): continue   # already touched
                    S = kc[k1 - 1]
                    if (up and S >= K) or ((not up) and S <= K): continue
                    lo, hi = np.searchsorted(dts, t - 6 * 3600), np.searchsorted(dts, t, side='right')
                    x = db.iloc[lo:hi]; x = x[x.E > t]
                    if not len(x): continue
                    w = np.exp(-np.abs(np.log(x.K.values / K)) / 0.01) * np.exp(-(t - x.t.values) / 7200.0)
                    x = x.assign(w=w, wiv=w * x.iv.values / 100)
                    g = x.groupby('E').agg(n=('w', 'size'), w=('w', 'sum'), wiv=('wiv', 'sum')); g = g[(g.n >= 3) & (g.w > 1e-12)]
                    if not len(g): continue
                    g['sig'] = g.wiv / g.w; e1 = g[g.index <= T]; e2 = g[g.index >= T]
                    if len(e1) and len(e2):
                        E1, s1 = e1.index[-1], e1.sig.iloc[-1]; E2, s2 = e2.index[0], e2.sig.iloc[0]
                        w1 = s1 * s1 * (E1 - t) / YR; w2 = s2 * s2 * (E2 - t) / YR
                        v = w1 + (w2 - w1) * (T - E1) / (E2 - E1) if E2 > E1 else w2
                    elif len(e2): v = e2.sig.iloc[0] ** 2 * (T - t) / YR
                    else: v = e1.sig.iloc[-1] ** 2 * (T - t) / YR
                    if not v > 0: continue
                    sig = math.sqrt(v / ((T - t) / YR))
                    rows.append((coin, m['end'][:10], m['slug'], 'reach' if up else 'dip', K, h, round(p_pm, 4), S, round(sig, 4), round(touch_prob(S, K, sig, T - t), 4), y, age))
    df = pd.DataFrame(rows, columns=['coin', 'date', 'slug', 'kind', 'K', 'h', 'p_pm', 'S', 'sig', 'p_model', 'y', 'age'])
    df.to_csv(out or SAMPLES, index=False); print(len(df)); print(df.groupby(['coin', 'kind', 'h']).size().unstack().to_string())
def ll(p, y):
    p = np.clip(p, 1e-4, 1 - 1e-4); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4); return np.log(p / (1 - p))
def fit(X, y, it=50):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); W = p * (1 - p) + 1e-9
        b = b + np.linalg.solve(X.T @ (X * W[:, None]) + 1e-6 * np.eye(X.shape[1]), X.T @ (y - p))
    return b
def rule(x, rng):
    yes = x.p_model > x.p_pm; paid = np.where(yes, x.p_pm, 1 - x.p_pm) + 0.01; w = np.where(yes, x.y, 1 - x.y)
    x = x.assign(net=w - paid - 0.01 * paid * (1 - paid), yes=yes, w=w, paid=paid)
    g = x.groupby('ev').net.agg(['sum', 'count']).values
    idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1) * 100
    return x, np.percentile(bs, [5, 95])
def main():
    if sys.argv[1] == 'build': return build()
    df = pd.read_csv(SAMPLES); df['ev'] = df.coin + df.date
    dev = df[df.date <= '2026-11-25']; val = df[df.date >= '2026-11-26']   # end dates: the ET day D ends on D+1 05:00 UTC
    X = lambda d: np.column_stack([np.ones(len(d)), logit(d.p_pm.values), logit(d.p_model.values) - logit(d.p_pm.values)])
    b = fit(X(dev), dev.y.values.astype(float)); rng = np.random.default_rng(1208)
    d = (dev if sys.argv[1] == 'dev' else val).copy(); d['q'] = 1 / (1 + np.exp(-X(d) @ b))
    print(f"{sys.argv[1]}: samples {len(d)}, event-days {d.ev.nunique()}, blend fitted on dev a={b[0]:+.3f} b={b[1]:+.3f} c={b[2]:+.3f}")
    print(f"mean |p_model - p_pm| = {np.abs(d.p_model - d.p_pm).mean():.3f}; corr = {np.corrcoef(d.p_model, d.p_pm)[0,1]:.3f}; mean (p_model - p_pm) = {(d.p_model - d.p_pm).mean():+.3f}; mean (y - p_pm) = {(d.y - d.p_pm).mean():+.3f}; reach share {(d.kind=='reach').mean():.0%}")
    paidn = 1 - d.p_pm + 0.01; print(f"benchmark, always buy No at mid + 1c: {100*((1-d.y) - paidn - 0.01*paidn*(1-paidn)).mean():+.2f} c/share on {len(d)} samples")
    print('\n| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |\n|---|---|---|---|---|---|---|')
    for h in ['all'] + HS:
        x = d if h == 'all' else d[d.h == h]
        if len(x) < 20: continue
        x = x.assign(lpm=ll(x.p_pm.values, x.y.values), lmo=ll(x.p_model.values, x.y.values), lq=ll(x.q.values, x.y.values))
        g = x.groupby('ev').agg(n=('lpm', 'size'), dq=('lq', 'sum'), dp=('lpm', 'sum')); gv = np.column_stack([(g.dq - g.dp).values, g.n.values])
        idx = rng.integers(0, len(gv), size=(2000, len(gv))); bs = gv[idx, 0].sum(1) / gv[idx, 1].sum(1); lo, hi = np.percentile(bs, [5, 95])
        print(f"| {h} | {len(x)} | {x.lpm.mean():.4f} | {x.lmo.mean():.4f} | {x.lq.mean():.4f} | {x.lq.mean()-x.lpm.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] |")
    print('\n| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears |\n|---|---|---|---|---|---|---|---|---|---|---|')
    for th in (0.03, 0.05, 0.08):
        for h in HS:
            if len(sys.argv) > 3 and (float(sys.argv[2]) != th or int(sys.argv[3]) != h): continue
            x = d[(d.h == h) & (np.abs(d.p_model - d.p_pm) >= th)]
            if len(x) < 5: print(f'| {th} | {h} | {len(x)} | – | – | – | – | – | – | – | no |'); continue
            x, (lo, hi) = rule(x, rng); m = x.net.mean() * 100; dp = (x.groupby('ev').net.sum() > 0).mean()
            ok = m >= 1 and lo > 0 and len(x) >= 150 and dp >= .6
            ys, ns = x[x.yes], x[~x.yes]; f = lambda z: f"{len(z)}, {100*z.net.mean():+.1f}" if len(z) else '0, –'
            print(f"| {th} | {h} | {len(x)} | {m:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {x.w.mean():.1%} | {x.paid.mean():.3f} | {dp:.0%} of {x.ev.nunique()} | {f(ys)} | {f(ns)} | {'YES' if ok else 'no'} |")
if __name__ == '__main__': main()
