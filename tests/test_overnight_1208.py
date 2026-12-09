"""Tests for the overnight 2026-12-08 tools: shadow/common.py, shadow/updown.py, shadow/dv1.py, d/d2p_burst.py.
Run: ~/shadow-venv/bin/python -m pytest tests/test_overnight_1208.py   (or run the file directly)."""
import collections
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shadow"))
sys.path.insert(0, str(ROOT / "d"))
import common as C  # noqa: E402
import dv1  # noqa: E402
import updown  # noqa: E402


def test_book_snapshot_and_changes():
    b = C.Book()
    assert b.apply({"event_type": "book", "timestamp": "5", "bids": [{"price": "0.40", "size": "10"}], "asks": [{"price": "0.43", "size": "7"}, {"price": "0.45", "size": "0"}]}, 1.0)
    assert b.best_ask() == (0.43, 7.0) and b.best_bid() == (0.40, 10.0)
    b.apply({"event_type": "price_change", "price_changes": [{"side": "SELL", "price": "0.42", "size": "3"}, {"side": "BUY", "price": "0.40", "size": "0"}]}, 2.0)
    assert b.best_ask() == (0.42, 3.0) and b.best_bid() == (None, 0.0)
    assert not b.apply({"event_type": "last_trade_price"}, 3.0) and b.rx == 2.0


def test_fill_rule():
    assert C.hittable(True, 0.50, 5, 0.51, 5)
    assert C.hittable(True, 0.51, 5, 0.51, 5)
    assert not C.hittable(True, 0.52, 50, 0.51, 5)      # ask moved through the limit
    assert not C.hittable(True, 0.50, 4.9, 0.51, 5)     # not enough size shown
    assert not C.hittable(False, 0.50, 50, 0.51, 5)     # stale feed never fills
    assert not C.hittable(True, None, 0, 0.51, 5)


def test_fee_and_net():
    assert C.fee_rate("btc") == 0.05 and C.fee_rate("eth") == 0.01
    assert abs(C.net_per_share(1.0, 0.5, "btc") - (0.5 - 0.0125)) < 1e-12
    assert abs(C.net_per_share(0.0, 0.5, "sol") - (-0.5 - 0.0025)) < 1e-12


class FakeBn:
    def __init__(self, sec, px):
        self.sec, self.px = {"btc": collections.OrderedDict(sec)}, {"btc": px}

    at = C.Binance.at


def test_head_start_uses_only_known_seconds():
    e = 1_000_000
    flat = {s: 100.0 for s in range(e - 80, e + 1)}
    assert abs(C.head_start_bp(FakeBn(flat, 100.0), "btc", e, e)) < 1e-9
    # price jumps to 101 for the last 30 s before the open: K = mean of 30 x 100 and 30 x 101
    jump = {s: (101.0 if s > e - 30 else 100.0) for s in range(e - 80, e + 1)}
    h = C.head_start_bp(FakeBn(jump, 101.0), "btc", e, e)
    assert abs(h - 1e4 * math.log(101.0 / 100.5)) < 1e-6
    # 10 s before the open the last 10 s are unknown and filled with the current price: same K here
    known = {s: v for s, v in jump.items() if s <= e - 10}
    assert abs(C.head_start_bp(FakeBn(known, 101.0), "btc", e, e - 10) - h) < 1e-6
    assert C.head_start_bp(FakeBn({}, 101.0), "btc", e, e) is None


class FakeMarket:
    def __init__(self, up, down):
        self.w = dict(asset="btc", tf=15, epoch=1_000_000, up="U", down="D", slug="x")
        self.q = {"up": up, "down": down}

    def quote(self, side):
        return self.q[side]


def test_rule_w3_cheap_side():
    d = updown.rule_w3(FakeMarket((0.93, 50, 0.92), (0.08, 20, 0.07)), None, 660, 0)
    assert d["go"] and d["side"] == "down" and d["limit"] == 0.09
    assert not updown.rule_w3(FakeMarket((0.60, 50, 0.59), (0.41, 20, 0.40)), None, 660, 0).get("go")


def test_rule_w6_threshold_and_cap():
    e = 1_000_000
    jump = {s: (100.05 if s > e - 30 else 100.0) for s in range(e - 80, e + 1)}   # head start about +2.5 bp
    bn = FakeBn(jump, 100.05)
    d = updown.rule_w6(FakeMarket((0.55, 30, 0.53), (0.47, 30, 0.45)), bn, -10, e)
    assert d["go"] and d["side"] == "up" and d["limit"] == 0.56
    assert updown.rule_w6(FakeMarket((0.62, 30, 0.60), (0.40, 30, 0.38)), bn, -10, e).get("skip") == "ask"
    flat = FakeBn({s: 100.0 for s in range(e - 80, e + 1)}, 100.0)
    assert not updown.rule_w6(FakeMarket((0.51, 30, 0.50), (0.50, 30, 0.49)), flat, -10, e).get("go")


def test_dv1_model():
    now = time.time()
    T = int(now) + 6 * 3600
    surf = {T - 3600: [(90.0, 0.8), (110.0, 0.8)], T + 3600: [(90.0, 0.8), (110.0, 0.8)]}
    p, sig = dv1.model_prob(100.0, 100.0, T, now, surf)
    v = 0.8 ** 2 * (T - now) / dv1.YEAR
    assert abs(sig - 0.8) < 1e-6 and abs(p - dv1.ncdf(-0.5 * math.sqrt(v))) < 1e-9
    lo, _ = dv1.model_prob(100.0, 105.0, T, now, surf)
    hi, _ = dv1.model_prob(100.0, 95.0, T, now, surf)
    assert lo < p < hi
    assert dv1.model_prob(100.0, 100.0, T, now, {}) == (None, None)


def test_dv1_surface_and_interpolation():
    rows = [{"instrument_name": "BTC-10DEC26-46000-C", "mark_iv": 80.0}, {"instrument_name": "BTC-10DEC26-46000-P", "mark_iv": 82.0},
            {"instrument_name": "BTC-10DEC26-48000-C", "mark_iv": 70.0}, {"instrument_name": "BTC-10DEC26-50000-C", "mark_iv": 0.0}]
    s = dv1.surface(rows)
    (e, smile), = s.items()
    assert e == dv1.expiry_ts("10DEC26") and smile == [(46000.0, 0.81), (48000.0, 0.70)]
    assert abs(dv1.iv_at(smile, 47000) - 0.755) < 1e-9 and dv1.iv_at(smile, 40000) == 0.81 and dv1.iv_at(smile, 60000) == 0.70


def test_dv1_recover_pending_after_restart(tmp_path=None):
    import argparse, json, tempfile
    d = tempfile.mkdtemp()
    rows = [dict(ev="decision", slug="a", h=3), dict(ev="signal", slug="a", h=3, side="yes", seen_ask=0.4, T=1, gap=0.06, in_cell=True),
            dict(ev="fill", slug="a", h=3, paid=0.41), dict(ev="signal", slug="b", h=3, side="no", seen_ask=0.3, T=1, gap=-0.05, in_cell=True),
            dict(ev="nofill", slug="b", h=3), dict(ev="signal", slug="c", h=6, side="yes", seen_ask=0.2, T=1, gap=0.04, in_cell=False),
            dict(ev="fill", slug="c", h=6, paid=0.2), dict(ev="settle", slug="c", h=6, win=1.0)]
    with open(f"{d}/2026-12-09.jsonl", "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows) + "not json\n")
    x = dv1.DV1(argparse.Namespace(mode="above", dir=d, min_free_gb=0.0, selftest=False))
    assert x.recover() == 2
    assert {(p["slug"], p["paid"]) for p in x.pending} == {("a", 0.41), ("b", None)}
    assert ("a", 3) in x.done and ("c", 6) not in x.done   # decisions are not repeated; c had no decision row


def test_d2p_signal_and_debounce():
    import d2p_burst as B
    ts = np.arange(0, 6_000_000, 100_000, dtype="i8")          # one trade every 100 ms for 6 s
    px = np.full(len(ts), 100.0)
    px[ts >= 2_000_000] = 100.10                                  # +10 bp step at t = 2 s
    idx, ret = B.signals(ts, px, 8)
    assert list(ts[idx]) == [2_000_000] and abs(ret[idx[0]] - 1e4 * math.log(100.10 / 100.0)) < 1e-9
    assert len(B.signals(ts, px, 16)[0]) == 0


if __name__ == "__main__":
    for k, f in sorted(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
