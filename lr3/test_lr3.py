import collections
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lr3  # noqa: E402


class Mover:  # verbatim logic of rd3_live.Mover
    def __init__(self, bp=2.0, win=500, ref_max=1500, deb=2000):
        self.bp, self.win, self.ref_max, self.deb = bp, win, ref_max, deb
        self.q, self.last = collections.deque(), -10 ** 15

    def on_trade(self, T, p):
        q = self.q
        q.append((T, p))
        while len(q) > 1 and q[1][0] <= T - self.win:
            q.popleft()
        age = T - q[0][0]
        if age < self.win or age > self.ref_max:
            return None
        r = 1e4 * math.log(p / q[0][1])
        if abs(r) >= self.bp and T - self.last >= self.deb:
            self.last = T
            return (1 if r > 0 else -1), r, age
        return None


@pytest.mark.parametrize("M,W", [(2, 500), (2, 250), (4, 500)])
def test_moves_match_live_mover(M, W):
    rng = np.random.default_rng(M * 1000 + W)
    T = np.cumsum(rng.exponential(120, 20000)).astype(np.int64)
    T[rng.random(len(T)) < 0.01] += 0  # keep sorted
    T = np.sort(T + (rng.random(len(T)) < 0.002) * 3000)  # gaps
    P = 60000 * np.exp(np.cumsum(rng.normal(0, 1.5e-4, len(T))))
    m = Mover(M, W)
    ref = [i for i, (t, p) in enumerate(zip(T, P)) if m.on_trade(int(t), float(p))]
    idx, sg, _ = lr3.moves(T, P, M, W)
    assert list(idx) == ref and len(ref) > 20


def test_walk_limit_and_partial():
    q, c, f = lr3.walk(np.array([5000, 5100, 5200]), np.array([3.0, 4.0, 10.0]), 5, 5100)
    assert q == 5 and abs(c - (3 * 0.5 + 2 * 0.51)) < 1e-12
    q, _, _ = lr3.walk(np.array([5000, 5200, 0]), np.array([3.0, 4.0, 0]), 5, 5100)
    assert q == 3


def _win(trades):
    B = np.zeros(1, lr3.LB_DT)
    B["x"], B["k1"], B["k1s"], B["b1"], B["b1s"] = 0, 5000, 10, 4900, 10
    T = np.zeros(len(trades), lr3.LT_DT)
    for i, (t, p, buy) in enumerate(trades):
        T[i]["T"], T[i]["p"], T[i]["buy"], T[i]["s"] = t, p, buy, 5
    return lr3.Win(0, B, T, True)


def test_taker_first_sides():
    w = _win([(150, 5000, 1), (150, 4900, 0)])
    assert lr3.taker_first(w, 1, 100, 200, 5100)          # Up buy at 50c <= 51c
    assert lr3.taker_first(w, -1, 100, 200, 5200)         # Down at 1 - 49 = 51c <= 52c
    assert not lr3.taker_first(w, -1, 100, 200, 5000)
    assert not lr3.taker_first(w, 1, 150, 200, 5100)      # (send, match]: a trade at send does not count


def test_down_asks_from_up_bids():
    w = _win([])
    px, sz = w.asks(0, -1)
    assert px[0] == 5100 and sz[0] == 10 and px[1] == 0


def test_gate():
    with pytest.raises(SystemExit):
        lr3.gate("2026-11-28")
    if not lr3.PICK.exists():
        with pytest.raises(SystemExit):
            lr3.gate("2026-11-21")
    lr3.gate("2026-11-20")
