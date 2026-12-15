"""Unit tests for the 2026-12-15 corners code (synthetic data only: no recorder files, no network).
Run with pytest, or directly: python tests/test_corners.py
"""

import csv
import sys
import datetime as dt
import math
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


def test_h1_evaluator_on_synthetic_recorder_files():
    import gzip
    import json

    import h1_eval as h1

    with tempfile.TemporaryDirectory() as tmp:
        hourly, feeds, day = Path(tmp) / "hourly", Path(tmp) / "feeds", "2026-11-25"
        t0 = int(dt.datetime(2026, 11, 25, tzinfo=dt.timezone.utc).timestamp())
        n = 5 * 3600
        px = np.full(n, 100.0)  # flat, so the fair value is exactly 50% until the jump
        px[2 * 3600 + 600 :] *= 1.003  # 30 bp jump at 02:10:00
        tw = np.array([px[max(0, i - 59) : i + 1].mean() for i in range(n)])
        (feeds / day).mkdir(parents=True)
        for kind, v in (("chainlink", px), ("twap60", tw)):
            for hh in range(5):
                with gzip.open(feeds / day / f"{kind}-{hh:02d}.jsonl.gz", "wt") as g:
                    for i in range(hh * 3600, hh * 3600 + 3600):
                        g.write(json.dumps({"r": int((t0 + i + 1.5) * 1e9), "x": (t0 + i) * 1000, "s": "btc", "v": float(v[i])}) + "\n")
        (hourly / day).mkdir(parents=True)
        e1, e2 = t0 + 2 * 3600, t0 + 3 * 3600
        rows = [((e + i) * 1_000_000 - 50_000, (e + i) * 1000 - 60, 0, 60, e, 4900, 5000, 100.0, 100.0) for e in (e1, e2) for i in range(-600, 3600)]
        pm = np.array(rows, dtype=h1.PM_DT)
        pm["b"][(pm["e"] == e2) & (pm["l"] // 1_000_000 == e2 + 1200)] = 0  # a recorder drop in the second window
        pm["k"][(pm["e"] == e2) & (pm["l"] // 1_000_000 == e2 + 1200)] = 0
        for hh in range(1, 5):
            m = pm[(pm["l"] // 1_000_000 >= t0 + hh * 3600 - (600 if hh == 1 else 0)) & (pm["l"] // 1_000_000 < t0 + hh * 3600 + 3600)]
            m.tofile(hourly / day / f"pm-{hh:02d}.bin")
        with open(hourly / day / "resolutions.jsonl", "w") as f:
            for e in (e1, e2):
                s0, s1 = e - t0, e - t0 + 3600
                f.write(json.dumps({"slug": f"btc-updown-1h-{e}", "asset": "btc", "tf": 60, "epoch": e, "priceToBeat": float(tw[s0]), "finalPrice": float(tw[s1]),
                                    "outcomePrices": json.dumps(["1", "0"] if tw[s1] >= tw[s0] else ["0", "1"])}) + "\n")  # fmt: skip
        msgs = []
        ev = h1.evaluate(hourly, feeds, [day], log=msgs.append)
        assert len(ev["wins"]) == 2 and ev["excl"]["strike_mismatch"] == 0 and ev["excl"]["final_mismatch"] == 0
        best = h1.fit(ev, log=msgs.append)
        assert best is not None and best[1] in h1.HS and 0.5 <= best[2] <= 2.0
        rows = h1.entries(ev, 15, 1.0)
        assert ev["excl"].get("book_drop") == 1  # the second window is excluded and counted
        assert len(rows) == 12 and all(r["e"] == e1 and r["tok"] == "up" and r["filled"] == 1 and r["px"] == 0.5 for r in rows)  # 4 thetas x 3 tau bands
        assert all(abs(r["edge"] - (50 - 0.25)) < 1e-9 for r in rows)  # won at 50c, fee 0.01 * 0.5 * 0.5
        taus = sorted({r["tau"] for r in rows})
        assert taus == [599.0, 1799.0, 2998.0]  # jump stamped 02:10:00 is known 1.5 s later, at second 02:10:02
        sel = h1.table(rows, log=msgs.append)
        assert sel == []  # one window: no standard error, nothing can be selected
        # the closed form: at the money, one hour left, v = sigma^2 * (3600 - 60 + 20)
        from statistics import NormalDist

        assert abs(h1.fv_up([100.0], 100.0, [1e-8], [3600.0], 1.0)[0] - NormalDist().cdf(-((1e-8 * 3560) ** 0.5) / 2)) < 1e-7
        assert h1.fv_up([100.0], 100.5, [1e-8], [30.0], 1.0, known_mean=[100.5])[0] < 1e-6  # the known half of the average already decides


def test_h1_feed_file_cut_by_a_recorder_stop_and_feed_outage():
    import gzip
    import zlib

    import h1_eval as h1
    import orjson
    import pytest

    with tempfile.TemporaryDirectory() as tmp:
        feeds, day = Path(tmp) / "feeds", "2026-11-25"
        t0 = int(dt.datetime(2026, 11, 25, tzinfo=dt.timezone.utc).timestamp())
        n = 2 * 86400
        px = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 1e-4, n)))  # 1 bp a second: sigma^2 = 1e-8
        row = lambda i: orjson.dumps({"r": int((t0 + i + 1.5) * 1e9), "x": (t0 + i) * 1000, "s": "btc", "v": float(px[i])}) + b"\n"  # noqa: E731
        (feeds / day).mkdir(parents=True)
        (feeds / "2026-11-26").mkdir()
        for hh in list(range(8)) + list(range(32, 48)):  # outage from 08:00 on the first day to 08:00 on the second
            f = feeds / ("2026-11-26" if hh >= 24 else day) / f"chainlink-{hh % 24:02d}.jsonl.gz"
            g = gzip.open(f, "ab", compresslevel=5)  # as feeds_rec.Out
            if hh != 3:
                g.writelines(row(i) for i in range(hh * 3600, hh * 3600 + 3600))
                g.close()
                continue
            g.writelines(row(i) for i in range(hh * 3600, hh * 3600 + 1000))
            g.flush()
            g.writelines(row(i) for i in range(hh * 3600 + 1000, hh * 3600 + 1300))  # after the last flush: lost when the process is killed
            cut = f.read_bytes()
            g.close()
            f.write_bytes(cut)
            with gzip.open(f, "ab", compresslevel=5) as g:  # the restart appends a new member
                g.writelines(row(i) for i in range(hh * 3600 + 1400, hh * 3600 + 3600))
            with pytest.raises(zlib.error, match="invalid block type"), gzip.open(f) as g:  # what the box hit on 2026-12-15
                for _ in g:
                    pass
        bad = {}
        _, cv, cr = h1.feed_seconds(feeds, "chainlink", day, 2, bad)
        v = cv["btc"]
        assert bad.get("cut") == 1 and not bad.get("broken")
        assert np.isfinite(v[3 * 3600 : 3 * 3600 + 1000]).all() and np.isfinite(v[3 * 3600 + 1400 : 4 * 3600]).all()  # both members are read
        assert np.isnan(v[3 * 3600 + 1300 : 3 * 3600 + 1400]).all() and np.isnan(v[8 * 3600 : 32 * 3600]).all() and np.isfinite(v[32 * 3600 :n]).all()
        ev = h1.evaluate(Path(tmp) / "hourly", feeds, [day, "2026-11-26"], log=lambda m: None)
        P = ev["P"]["btc"]
        last = 8 * 3600 - 1  # the last stamp before the outage; a price is used until it is STALE_S old, and again 2 s after the first new stamp
        assert np.isfinite(P[last : last + h1.STALE_S + 1]).all() and np.isnan(P[last + h1.STALE_S + 1 : 32 * 3600 + 2]).all() and np.isfinite(P[32 * 3600 + 2])
        for H in h1.HS:
            s2 = ev["sig2"][("btc", H)]
            assert np.isnan(s2[9 * 3600 : 32 * 3600]).all()  # no sigma from a dead feed
            assert 0.5e-8 < ev["floor"][("btc", H)] < 1e-8  # the 5% floor is not dragged to zero by the outage
            assert 0.5e-8 < s2[32 * 3600 + 300] < 2e-8  # and the return across the outage is not in sigma


def test_d1_surface_digital_and_time_interpolation():
    import d1_gap as g
    from statistics import NormalDist

    t = dt.datetime(2026, 12, 15, 9, tzinfo=dt.timezone.utc).timestamp()
    opts = []
    for code, iv in (("16DEC26", 60.0), ("17DEC26", 60.0)):
        for k in range(30000, 60001, 1000):
            for cp in ("C", "P"):
                opts.append({"instrument_name": f"BTC-{code}-{k}-{cp}", "mark_iv": iv, "underlying_price": 44000.0})
    s = g.Surface(t, 44000.0, opts)
    T1, T2 = g.expiry_ts("16DEC26"), g.expiry_ts("17DEC26")
    assert T1 == dt.datetime(2026, 12, 16, 8, tzinfo=dt.timezone.utc).timestamp()
    for T in (t + 8 * 3600, T1, (T1 + T2) / 2 + 3600, T2 + 9 * 3600):  # before the first expiry, on it, between two, beyond the last
        w = 0.36 * (T - t) / g.YEAR  # a flat 60% surface must give flat 60% at every horizon
        assert abs(s.w(T, 0.05) - w) < 1e-12
        for K in (42000.0, 44000.0, 47000.0):
            d2 = (math.log(44000.0 / K) - w / 2) / math.sqrt(w)
            assert abs(s.p_above(T, K) - NormalDist().cdf(d2)) < 3e-4  # flat smile: the call-spread digital is N(d2), to 0.03c
    T = t + 8 * 3600
    assert abs(s.p(T, 42000.0, 46000.0) - (s.p_above(T, 42000.0) - s.p_above(T, 46000.0))) < 1e-12
    assert abs(s.p(T, 0.0, 44000.0) + s.p_above(T, 44000.0) - 1) < 1e-12 and s.beyond(T2 + 1) and not s.beyond(T2)
    assert s.p_above(T, 44000.0, adj=1.001) > s.p_above(T, 44000.0)  # Binance above the Deribit index lifts the probability
    assert g.parse_title("range", "38,000-40,000") == (38000.0, 40000.0) and g.parse_title("range", "<1,000") == (0.0, 1000.0)
    assert g.parse_title("range", ">56,000")[0] == 56000.0 and g.parse_title("above", "36,000") == (36000.0, math.inf)


def test_p5_level_life_and_print_times():
    import p5_fills as p5

    # depth: bids 50/49/48/47/46 until t=1000; at t=1000 a new best bid 51 appears with 40 shares, grows to 400 at t=1100
    X = np.array([0, 1000, 1100, 2000], dtype=np.int64)
    bp = np.array([[50, 49, 48, 47, 46], [51, 50, 49, 48, 47], [51, 50, 49, 48, 47], [51, 50, 49, 48, 47]], dtype=float)
    bs = np.array([[100, 100, 100, 100, 100], [40, 100, 100, 100, 100], [400, 100, 100, 100, 100], [300, 100, 100, 100, 100]], dtype=float)
    ap, asz = np.full((4, 5), 0.0), np.full((4, 5), 0.0)
    x = np.array([1500, 2500, 2600, 500], dtype=np.int64)
    upc, dr, sz = np.array([51.0, 51.0, 45.0, 50.0]), np.ones(4), np.array([10.0, 20.0, 5.0, 7.0])
    age, born, traded, first = p5.level_life((X, bp, bs, ap, asz), x, upc, dr, sz)
    assert age[0] == 500 and born[0] == 40 and traded[0] == 0 and first[0] == 1  # first fill of a level born 500 ms earlier with 40 shares
    assert age[1] == 1500 and traded[1] == 10 and first[1] == 0
    assert np.isnan(age[2]) and np.isnan(age[3])  # 45 is beyond the fifth level; 50 was never seen absent
    assert p5.level((X, bp, bs, ap, asz), 1500, 51, 1.0) == (0.0, 400.0, 0.0) and p5.level((X, bp, bs, ap, asz), 1500, 50, 1.0) == (1.0, 100.0, 400.0)
    # census rows are stamped with the settlement second; the print of the same price and size 1.2 s earlier gives the millisecond
    import pandas as pd

    tr = np.zeros(3, dtype=d.TR_DT)
    tr["e"], tr["tok"], tr["p"], tr["sz"] = 1000, [0, 1, 0], [5100, 4900, 5100], [10.0, 20.0, 10.0]
    tr["x"] = [1_203_800, 1_204_100, 1_190_000]
    f = pd.DataFrame(dict(e=[1000, 1000, 1000], upx=[0.51, 0.51, 0.40], sz=[10.0, 20.0, 3.0], ts=[1205, 1205, 1205]))
    xx, exact = p5.print_times(f, tr)
    assert list(xx) == [1_203_800, 1_204_100, 1_203_500] and list(exact) == [True, True, False]


def test_p5r_queue_fill_and_cancels():
    import p5_replay as pr

    # best bid 50 until t=1000, then a new best bid 51 is born with 40 shares; asks at 53
    X = np.array([0, 1000, 1005, 1400, 3000, 9000], dtype=np.int64)
    bp = np.array([[50, 49, 48, 47, 46]] + [[51, 50, 49, 48, 47]] * 5, dtype=float)
    bs = np.array([[100] * 5, [40, 100, 100, 100, 100], [60, 100, 100, 100, 100], [25, 100, 100, 100, 100], [25, 100, 100, 100, 100], [25, 100, 100, 100, 100]], dtype=float)
    ap = np.tile(np.array([53, 54, 55, 56, 57], dtype=float), (6, 1))
    asz = np.full((6, 5), 100.0)
    dep = (X, bp, bs, ap, asz)
    assert pr.size_at(bp, bs, 51, True).tolist() == [0.0, 40.0, 60.0, 25.0, 25.0, 25.0] and np.isinf(pr.size_at(bp, bs, 45, True)).all()

    def prints(rows):  # (UP cents, hits bids, size, ms)
        return tuple(np.array(v) for v in zip(*rows))

    # live at 1010 behind 60; a 25-share print leaves 35, the update at 1400 caps the queue at 25, the 30-share print at 1500 runs through it and reaches us
    p1 = prints([(51.0, True, 25.0, 1200), (51.0, True, 30.0, 1500), (51.0, True, 5.0, 1600), (53.0, False, 5.0, 1700)])
    assert pr.sim(dep, p1, None, True, 51.0, 1000, 10, 5, "ttl") == (60.0, False, 1500)
    assert pr.sim(dep, p1, None, True, 51.0, 1000, 10, 1, "ttl") == (60.0, False, 1500)  # 1 s TTL ends at 2010 + 10
    assert pr.sim(dep, p1, None, True, 51.0, 1000, 10, 5, "thin")[2] is None  # 25 < half of 60 at t=1400: cancelled at 1410, before the fill
    assert pr.sim(dep, p1, None, True, 51.0, 1000, 150, 5, "thin")[2] == 1500  # at C=150 the same cancel lands at 1550, after the fill
    p2 = prints([(50.0, True, 5.0, 1300)])  # a print through our price fills at once
    assert pr.sim(dep, p2, None, True, 51.0, 1000, 10, 5, "ttl")[2] == 1300
    assert pr.sim(dep, p2, None, False, 52.0, 1000, 10, 5, "ttl")[1] is False and pr.sim(dep, p2, None, False, 51.0, 1000, 10, 5, "ttl")[1] is True and pr.sim(dep, p2, None, True, 53.0, 1000, 10, 5, "ttl")[1] is True  # a bid at the ask is rejected
    bn = (np.array([900, 1100, 1250], dtype=np.int64), np.log(np.array([100.0, 100.0, 99.99])))  # Binance falls 1 bp at 1250 (receipt): pull lands at 1260
    assert pr.sim(dep, p2, bn, True, 51.0, 1000, 10, 5, "thin+bn")[2] is None
    trg = pr.triggers((X + 1_000_000 * 1000 + 10_000, bp, bs, ap, asz), 1_000_000)
    assert trg == [(1_000_000 * 1000 + 11_000, True, 51.0)]


def test_u1_events_alive_pulled_and_marks():
    import ud_report as ur

    e = 1797330300  # a 5m window start
    T = (e + 100) * 1000
    R = lambda kind, l_ms, x, b=0, a=0, s1=0.0: (0, kind, l_ms * 1000, x, e, b, a, s1, 0.0)  # noqa: E731
    rows = [R(5, T - 900 + 105, T - 900, s1=100.0), R(5, T + 105, T, s1=100.05)]  # +5 bp in 500 ms window? (900 ms apart: no signal)
    rows += [R(5, T - 400 + 105, T - 400, s1=100.0)]  # 400 ms before: +5 bp over 500 ms -> one UP signal at T, received at T + 105
    rows += [R(0, T - 5000 + 40, T - 5000, 4900, 5100)]  # the quote seen at the receipt: UP ask 51c
    rows += [R(0, T + 200 + 40, T + 200, 5000, 5200)]  # +1c at T+200: still alive (within 1c)
    rows += [R(0, T + 1300, T + 1258 + 0, 5300, 5500)]  # the book 1 s after the match (M = T + 105 + 153 = T + 258)
    r = np.array(rows, dtype=ur.ROW)
    ev = [x for x in ur.events(r, [["bnb", "5m", "BNBUSDT"]]) if x["bp"] == 4]
    assert len(ev) == 1 and ev[0]["up"] and ev[0]["seen"] == 5100 and ev[0]["M"] == T + 258
    assert ev[0]["a0"] and ev[0]["a500"] and ev[0]["own"] and ev[0]["ask_m"] == 5200  # pays the ask at the match, not the seen one
    assert ev[0]["mid_m1000"] == 5400 and not ev[0]["taken"]
    # the same with the ask pulled to 53c at T+200: dead at our match, alive at T+100
    r2 = r.copy()
    r2["a"][r2["x"] == T + 200] = 5300
    ev = [x for x in ur.events(r2, [["bnb", "5m", "BNBUSDT"]]) if x["bp"] == 4]
    assert ev[0]["a100"] and not ev[0]["own"] and ev[0]["pull_ms"] == 200.0
    # a down move favours the DOWN token: its ask is 1 - UP bid
    r3 = r.copy()
    m = r3["kind"] == 5
    r3["s1"][m] = np.where(r3["x"][m] == T, 99.95, 100.0)
    ev = [x for x in ur.events(r3, [["bnb", "5m", "BNBUSDT"]]) if x["bp"] == 4]
    assert len(ev) == 1 and not ev[0]["up"] and ev[0]["seen"] == 5100 and ev[0]["ask_m"] == 5000 and ev[0]["mid_m1000"] == 4600
    assert ur.window_of("1d", 61200, 1797330300) == (1797267600, 1797354000)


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
