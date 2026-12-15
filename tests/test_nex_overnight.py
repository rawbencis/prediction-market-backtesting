"""Unit tests for the 2026-12-14 overnight NEX research code under nex/ (pure logic only: no recorder files, no network).

Run with pytest, or directly: python tests/test_nex_overnight.py
"""

import glob
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nex import c15_deepmaker as dm  # noqa: E402
from nex.c1_report import boot, net  # noqa: E402
from nex.decay_all import signals  # noqa: E402


def test_signals_sign_and_debounce():
    T = np.arange(0, 6000, 100, dtype=np.int64)
    p = np.full(len(T), 100000.0)
    p[T >= 1000] *= 1 + 5e-4  # +5 bp at t = 1000, flat after
    p[T >= 4000] *= 1 - 5e-4  # -5 bp at t = 4000
    L = T + 120.0
    s = signals(T, p, L, 4)
    assert [(t, sg) for t, _, sg in s] == [(1000, 1), (4000, -1)]
    assert s[0][1] == 1120.0  # local receipt is carried through
    assert signals(T, p, L, 8) == []
    # a second crossing inside 2 s of the first is dropped
    q = np.full(len(T), 100000.0)
    q[T >= 1000] *= 1 + 5e-4
    q[T >= 2000] *= 1 + 5e-4
    assert [t for t, _, _ in signals(T, q, L, 4)] == [1000]


def test_net_fee_schedule():
    assert math.isclose(net(5000, 1, "btc"), 48.75)
    assert math.isclose(net(5000, 0, "btc"), -51.25)
    assert math.isclose(net(5000, 1, "eth"), 49.75)
    assert math.isclose(net(9000, 1, "sol"), 10 - 0.09)


def test_boot_needs_clusters_and_brackets_the_mean():
    lo, hi = boot(np.array([1.0, 2.0, 3.0]), np.array([1, 2, 3]))
    assert math.isnan(lo) and math.isnan(hi)
    v = np.tile([1.0, -1.0, 3.0, 0.0, 2.0, 1.0], 20)
    lo, hi = boot(v, np.arange(len(v)))
    assert lo < v.mean() < hi
    # one cluster per value pair: resampling whole clusters keeps the interval at least as wide as resampling rows
    lo2, hi2 = boot(v, np.arange(len(v)) // 6)
    assert math.isclose(lo2, v.mean()) and math.isclose(hi2, v.mean())  # every cluster has the same mean


def _win_with_bid(q):
    e = 1_797_000_000
    w = dm.Win(e)
    w.next = 10**18  # no grid orders in these tests
    w.b, w.a = [(50, q)], [(51, 100.0)]
    o = dict(D=0, ttl=30, side="b", px=50, cap=1, pb=0, X=0, K=0, dl=0, cx=10**18, pi=0, tl=0, tx=10**18, q=q, q0=q)
    w.live.append(o)
    return w, e * 1000 + 50_000


def test_queue_is_consumed_by_prints_at_our_price():
    w, x = _win_with_bid(100.0)
    w.trade(x, "up", "SELL", 0.50, 60.0)  # 60 of the 100 ahead of us trade
    assert not w.fills and math.isclose(w.live[0]["q"], 40.0)
    w.trade(x + 1, "up", "BUY", 0.51, 500.0)  # the other side of the book: nothing to do with a bid
    assert not w.fills and math.isclose(w.live[0]["q"], 40.0)
    w.trade(x + 2, "down", "BUY", 0.50, 40.0)  # taker buys DOWN at 50 = sells UP at 50; exactly the queue: not yet ours
    assert not w.fills and math.isclose(w.live[0]["q"], 0.0)
    w.trade(x + 3, "up", "SELL", 0.50, 1.0)
    assert len(w.fills) == 1 and w.fills[0]["x"] == x + 3 and not w.live


def test_print_through_our_price_fills_at_once():
    w, x = _win_with_bid(1000.0)
    w.trade(x, "up", "SELL", 0.49, 5.0)
    assert len(w.fills) == 1


def test_displayed_size_caps_the_queue():
    w, x = _win_with_bid(1000.0)
    w.book(x, [[0.50, 30.0]], [[0.51, 100.0]])  # cancels ahead of us: at most 30 shares can still be in front
    assert math.isclose(w.live[0]["q"], 30.0)
    w.book(x + 1, [[0.50, 500.0]], [[0.51, 100.0]])  # size added later joins behind us
    assert math.isclose(w.live[0]["q"], 30.0)


def test_order_expires_and_never_rests_in_the_last_30_s():
    w, x = _win_with_bid(10.0)
    w.live[0]["tx"] = x + 10
    w.trade(x + 11, "up", "SELL", 0.49, 5.0)
    assert not w.fills and not w.live
    w, x = _win_with_bid(10.0)
    w.trade(w.end - 29_000, "up", "SELL", 0.49, 5.0)
    assert not w.fills and not w.live


def test_markout_sign_convention():
    w, x = _win_with_bid(0.0)
    w.trade(x, "up", "SELL", 0.50, 5.0)
    w.b, w.a = [], []
    w.book(x + 500, [[0.47, 10.0]], [[0.48, 10.0]])  # mid 47.5 half a second later
    w.book(x + 40_000, [[0.47, 10.0]], [[0.48, 10.0]])
    r = w.rows("2026-12-14", "UP")[0]
    assert r["mo1"] == -2.5 and r["set"] == 50  # bought at 50, mid 47.5 a second later, settles at 100


def test_frozen_plans_parse_and_are_dated():
    files = sorted(glob.glob(str(ROOT / "frozen" / "*.json")))
    assert len(files) >= 30
    for f in files:
        j = json.load(open(f))
        assert isinstance(j, dict) and j.get("name"), f
        if Path(f).name[0] in "CR" and "registered" in j:
            assert "2026-12-1" in j["registered"], f


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("ok", fn.__name__)
    print(f"{len(fns)} passed")
