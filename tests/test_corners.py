"""Unit tests for the 2026-12-15 corners code (synthetic data only: no recorder files, no network).
Run with pytest, or directly: python tests/test_corners.py
"""

import csv
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "corners"))

import dsim as d  # noqa: E402

DAY, T0 = "2026-11-20", 1795132800  # 2026-11-20 00:00 UTC


def _synthetic_day(root, jump_assets, jump_bp=10.0):
    """Hour 01 only. Binance: a small random walk for 61 minutes, then at 01:05:20 the jump assets move up by jump_bp.
    Books: every asset quotes UP 49 / 50 with 100 shares, refreshed every second, in the window starting 01:05:00."""
    rng = np.random.default_rng(1)
    (root / DAY).mkdir(parents=True)
    e = T0 + 3900
    bn = []
    for a in range(5):
        p = 100.0 * (a + 1)
        for s in range(0, 2 * 3600):
            if s <= 3840:  # flat from one minute before the window start, so the strike equals the price
                p *= 1 + rng.normal(0, 2e-5)
            if s == 3920 and a in jump_assets:
                p *= 1 + jump_bp / 1e4
            bn.append(((T0 + s) * 1_000_000 - 500_000, (T0 + s) * 1000 - 600, 1, a, p))
    bn = np.array(bn, dtype=d.BN_DT)
    for hh in (0, 1):
        m = (bn["l"] >= (T0 + hh * 3600) * 1_000_000) & (bn["l"] < (T0 + hh * 3600 + 3600) * 1_000_000)
        bn[m].tofile(root / DAY / f"bn-{hh:02d}.bin")
    pm = [((e + s) * 1_000_000 - 20_000, (e + s) * 1000 - 30, a, 5, e, 4900, 5000, 100.0, 100.0) for a in range(5) for s in range(0, 300)]
    np.array(pm, dtype=d.PM_DT).tofile(root / DAY / "pm-01.bin")
    return e


def test_x1_entry_and_pair_leg():
    import x1_catchup as x1

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        e = _synthetic_day(root, jump_assets=(1, 2, 3, 4))
        W = {f"{a}-updown-5m-{e}": ("UP" if a == "btc" else "DOWN") for a in d.ASSETS}
        rows = []

        class Wr:
            def writerow(self, r):
                rows.append(dict(zip(x1.COLS, r)))

        n = x1.run_day(DAY, root, W, Wr())
        assert n == len(rows) > 0
        btc = [r for r in rows if r["asset"] == "btc" and r["tw"] == "10-60"]
        assert {r["theta"] for r in btc} == {0.5, 1.0, 1.5}  # a 10 bp jump of the other four is far above every threshold
        for r in btc:
            assert r["side"] == "UP" and r["s"] > 1.5 and r["t"] in (20, 21)  # known one second after the jump is received
            assert r["seen"] == 5000 and r["fill"] == 1 and r["px"] == 5000 and r["win"] == 1
            assert r["o_asset"] != "btc" and r["o_fill"] == 1 and r["o_px"] == 5100 and r["o_win"] == 1  # DOWN of the other at 1 - 0.49
        # the assets that jumped get the opposite signal: their own z is above the mean of the others
        eth = [r for r in rows if r["asset"] == "eth" and r["tw"] == "10-60" and r["theta"] == 0.5]
        assert eth and eth[0]["side"] == "DOWN" and eth[0]["px"] == 5100 and eth[0]["o_asset"] == "btc"


def test_x1_band_and_one_entry_per_cell():
    import x1_catchup as x1

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        e = _synthetic_day(root, jump_assets=(1, 2, 3, 4))
        pm = np.fromfile(root / DAY / "pm-01.bin", d.PM_DT)
        pm["b"][pm["a"] == 0], pm["k"][pm["a"] == 0] = 6900, 7000  # BTC outside the 35-65c band
        pm.tofile(root / DAY / "pm-01.bin")
        rows = []

        class Wr:
            def writerow(self, r):
                rows.append(dict(zip(x1.COLS, r)))

        x1.run_day(DAY, root, {}, Wr())
        assert not [r for r in rows if r["asset"] == "btc"]
        keys = [(r["e"], r["asset"], r["theta"], r["tw"]) for r in rows]
        assert len(keys) == len(set(keys))
        assert all(r["win"] == "" for r in rows)  # no winners known


def test_x3_panel_book_and_fair_z():
    import x3_panel as x3

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        e = _synthetic_day(root, jump_assets=(1,), jump_bp=10.0)
        p = x3.day_panel(DAY, root)
        assert p["e"].tolist() == [e] and p["bid"].shape == (1, 5, 300)
        assert p["bid"][0, 0, 0] == 4900 and p["ask"][0, 3, 299] == 5000 and p["ks"][0, 2, 7] == 100.0  # each row is stamped 30 ms before its second
        d1 = p["d"][0, 1]
        assert abs(d1[10]) < 1e-6 and d1[30] > 1.0 and d1[200] > d1[30]  # flat until the jump, then a z that grows as time runs out
        assert np.allclose(p["d"][0, 0, 5:], 0, atol=1e-6)


def test_x3t_pair_sides_and_fills():
    import x3_describe as xd
    import x3_test as xt

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        e = _synthetic_day(root, jump_assets=(1,), jump_bp=10.0)
        coef = {(a, b, i): np.array([0.0, 1.0, -1.0]) for a, b in xd.PAIRS for i in range(3)}
        W = {f"{a}-updown-5m-{e}": "UP" for a in d.ASSETS}
        rows = []

        class Wr:
            def writerow(self, r):
                rows.append(dict(zip(xt.COLS, r)))

        xt.run_day(DAY, root, W, coef, Wr())
        assert {r["pair"] for r in rows} == {"btc-eth", "eth-sol"}  # only pairs with ETH, which moved while its book did not
        for r in rows:
            assert r["s"] in (20, 21) and r["a_fill"] == r["b_fill"] == 1 and r["x_s"] == ""
            if r["pair"] == "btc-eth":  # ETH UP is cheap: buy BTC DOWN (1 - 0.49) and ETH UP (0.50)
                assert r["dis"] > 0 and r["a_side"] == "DOWN" and (r["a_px"], r["b_px"]) == (5100, 5000) and (r["a_win"], r["b_win"]) == (0, 1)
            else:
                assert r["dis"] < 0 and r["a_side"] == "UP" and (r["a_px"], r["b_px"]) == (5000, 5100) and (r["a_win"], r["b_win"]) == (1, 0)
        assert len(rows) == 6


def test_x2_hedge_leg_sides_and_staleness():
    import x2_hedge as x2

    l = np.array([1000, 2000, 3000])  # local ms
    lb, lk = np.array([4800, 4900, 5000]), np.array([4900, 5000, 5100])
    x = np.array([990, 1990, 2990, 3100])  # exchange ms
    b, k = np.array([4800, 4900, 5000, 5200]), np.array([4900, 5000, 5100, 5300])
    bs, ks = np.array([10.0, 20.0, 30.0, 40.0]), np.array([11.0, 21.0, 31.0, 41.0])
    # entry bought UP at local 3000 -> hedge is BTC DOWN: seen 1 - bid(local) = 5000; match at 3153 sees the 3100 row
    seen, ask, sz, mid = x2.hedge_leg(l, lb, lk, x, b, k, bs, ks, 3000, True)
    assert (seen, ask, sz, mid) == (5000, 4800, 40.0, 4750.0)
    # entry bought DOWN -> hedge is BTC UP at the UP ask
    seen, ask, sz, mid = x2.hedge_leg(l, lb, lk, x, b, k, bs, ks, 3000, False)
    assert (seen, ask, sz, mid) == (5100, 5300, 41.0, 5250.0)
    # local book older than 2 s -> no hedge
    assert x2.hedge_leg(l, lb, lk, x, b, k, bs, ks, 5001, True)[0] == 0


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("ok", fn.__name__)
    print(f"{len(fns)} passed")
