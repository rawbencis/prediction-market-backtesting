"""Shared statistics for R3T (frozen/R3T_plan.json 'common')."""
import numpy as np

SEED = 20261201
DRAWS = 4000


def cluster_stats(net, clus, paid_c=None, draws=DRAWS, seed=SEED):
    """net: c/share per fill; clus: window id per fill; paid_c: paid price in cents (for the binomial SE floor).
    -> dict(n, mean, lo, hi, se) ; lo/hi = 90% window-cluster percentile bootstrap of sum/n."""
    net = np.asarray(net, float)
    n = len(net)
    if n == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, se=np.nan)
    clus = np.asarray(clus)
    u, inv = np.unique(clus, return_inverse=True)
    s = np.bincount(inv, weights=net, minlength=len(u))
    c = np.bincount(inv, minlength=len(u)).astype(float)
    mean = float(net.sum() / n)
    rng = np.random.default_rng(seed)
    k = len(u)
    bs = np.empty(draws)
    for i0 in range(0, draws, 500):
        idx = rng.integers(0, k, size=(min(500, draws - i0), k))
        bs[i0:i0 + len(idx)] = s[idx].sum(1) / np.maximum(c[idx].sum(1), 1)
    # cluster (ratio-estimator) SE
    if k > 1:
        r = s - mean * c
        se_c = float(np.sqrt(k / (k - 1) * (r ** 2).sum()) / c.sum())
    else:
        se_c = np.nan
    se = se_c
    if paid_c is not None:
        p = np.asarray(paid_c, float) / 100.0
        se_b = 100.0 * float(np.sqrt(np.mean(p * (1 - p)) / n))
        se = np.nanmax([se_c, se_b])
    return dict(n=n, mean=mean, lo=float(np.percentile(bs, 5)), hi=float(np.percentile(bs, 95)), se=float(se))


def day_boot(net, days, draws=10000, seed=SEED):
    """Day-bootstrap 90% CI of sum/n (the R-D3 aggregator's method)."""
    return cluster_stats(net, days, None, draws, seed)


def bucket(x, edges):
    """edges: [[lo, hi], ...]; lo <= x < hi, last bucket includes hi. -> index array (-1 = none)."""
    x = np.asarray(x, float)
    out = np.full(len(x), -1)
    for i, (lo, hi) in enumerate(edges):
        last = i == len(edges) - 1
        m = (x >= lo) & ((x <= hi) if last else (x < hi))
        out[m & (out < 0)] = i
    return out


def fmt(v, nd=2, sign=True):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return ""
    return f"{v:+.{nd}f}" if sign else f"{v:.{nd}f}"
