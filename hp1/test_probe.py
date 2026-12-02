"""hp1/probe.py tests, fakes only (no network, no SSM).
/home/ubuntu/hp1-probe-venv/bin/python -m pytest hp1/test_probe.py -q -p no:cacheprovider"""
import asyncio, json, sys, types
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe as P  # noqa: E402
from lp_arb import probe as lp  # noqa: E402
import pair  # noqa: E402  frozen lf1/pair.py (on sys.path via probe)
from common import Chainlink, LT_DT  # noqa: E402

T = 1_796_166_000
KEY = "deadbeef" * 8 + "c0ffee11" * 2      # fake 80-hex "private key", built so it never sits in a diff as one literal


class FakeEx:
    def __init__(self, results=(), acc=None, oo=(), on_send=None):
        self.results, self.calls = list(results), []
        self.acc = acc or dict(free=17.0, collateral=17.0, positions={})
        self.oo, self.on_send = list(oo), on_send

    async def prepare(self, mid):
        return 5.0

    async def send(self, orders):
        self.calls.append(orders)
        if self.on_send:
            self.on_send(len(self.calls))
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return [dict(x, t_send=1.0, t_ack=1.05) for x in r]

    async def trades(self, mid, coid):
        return []

    async def account(self):
        return self.acc

    async def open_orders(self):
        return self.oo

    def close(self):
        pass


def fill(q, up):
    return dict(coid=7, status="filled" if q else "nofill", filled=q, avg_up=up if q else None)


def records(out):
    return [json.loads(x) for f in sorted(Path(out).glob("*.jsonl")) for x in f.read_text().splitlines()]


def kinds(out, k):
    return [r for r in records(out) if r["kind"] == k]


def setup(tmp_path, ex=None, mode="live", K=(100.0, 101.0), lo_ask=0.40, hi_bid=0.62, now=T + 3000.0):
    red = lp.Redactor()
    red.add(KEY)
    log = P.Log(tmp_path, red, mode)
    clock = [now]
    p = P.Probe(log, mode, tmp_path, ex=ex or FakeEx(), clock=lambda: clock[0], http=None)
    m = {"1h": dict(mid=1, sym="BTC-UPDOWN-1H-x", min=5.0, k=None, eid=1), "15m": dict(mid=2, sym="BTC-UPDOWN-15M-x", min=5.0, k=None, eid=2)}
    h = P.AH("btc", T, m)
    h.K = {"1h": K[0], "15m": K[1]}
    h.lo, h.hi = P.legs(*K)
    p.hours[("btc", T)] = h
    p.by_mid = {1: (h, "1h"), 2: (h, "15m")}
    h.books[h.lo].set(1, lo_ask, 10.0)
    h.books[h.hi].set(0, hi_bid, 10.0)
    p.free = 17.0
    spawned = []
    p.spawn = lambda c: spawned.append(c)
    return p, h, clock, spawned


def run_attempts(spawned):
    async def go():
        while spawned:
            c = spawned.pop(0)
            if c.cr_code.co_name == "attempt":
                await c
            else:
                c.close()       # match_times (exchange trade lookups 10/30 s later) is not run here
    asyncio.run(go())


# ---------------- execution outcomes ----------------
def test_both_fill(tmp_path):
    ex = FakeEx([[fill(5, 0.40), fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    o = ex.calls[0]
    assert [x["leg"] for x in o] == ["lo", "hi"] and o[0]["is_ask"] is False and o[1]["is_ask"] is True
    assert o[0]["limit_up"] == 0.40 and o[1]["limit_up"] == 0.62 and o[1]["limit"] == 0.38
    pr = kinds(tmp_path, "pair")
    assert len(pr) == 1 and pr[0]["qty"] == 5 and abs(pr[0]["px_hi"] - 0.38) < 1e-9
    assert not kinds(tmp_path, "lone_leg") and not h.lone
    assert abs(p.led.open_cost() - (5 * (0.40 + P.fee(0.40)) + 5 * (0.38 + P.fee(0.38)))) < 1e-6
    assert p.led.attempts == 1 and not p.inflight


def test_lone_leg_retry_success(tmp_path):
    ex = FakeEx([[fill(5, 0.40), fill(0, 0)], [fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    assert len(ex.calls) == 2 and ex.calls[1][0]["leg"] == "hi" and ex.calls[1][0]["size"] == 5
    rt = kinds(tmp_path, "retry")
    assert rt[0]["sent"] is True and rt[0]["leg"] == "hi"
    assert len(kinds(tmp_path, "pair")) == 1 and not kinds(tmp_path, "lone_leg") and not h.lone


def test_lone_leg_retry_refused_on_cost(tmp_path):
    def move(n):
        if n == 1:   # the hi book moves away before the retry: Down ask 0.70 -> pair cost > $1
            h.books[h.hi].b.clear()
            h.books[h.hi].set(0, 0.30, 10.0)
    ex = FakeEx([[fill(5, 0.40), fill(0, 0)]], on_send=move)
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    assert len(ex.calls) == 1
    assert kinds(tmp_path, "retry")[0]["why"] == "cost"
    ll = kinds(tmp_path, "lone_leg")
    assert len(ll) == 1 and ll[0]["leg"] == "lo" and ll[0]["qty"] == 5 and h.lone
    # no new attempt in this asset-hour, never a sell
    h.books[h.hi].b.clear()
    h.books[h.hi].set(0, 0.63, 10.0)
    p.evaluate(h, clock[0] + 2)
    assert not sp and kinds(tmp_path, "skip")[-1]["reason"] == "after_lone_leg"
    assert all(not o["is_ask"] or o["leg"] == "hi" for c in ex.calls for o in c)


def test_lone_leg_retry_too_late(tmp_path):
    ex = FakeEx([[fill(0, 0), fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    real = p.clock
    calls = [0]

    def late():   # outcome known at t, retry decision 1.5 s later
        calls[0] += 1
        return real() + (1.5 if calls[0] > 1 else 0)
    p.clock = late
    p.evaluate(h, clock[0])
    run_attempts(sp)
    assert kinds(tmp_path, "retry")[0]["why"] == "late" and kinds(tmp_path, "lone_leg")[0]["leg"] == "hi"


def test_neither_fills(tmp_path):
    ex = FakeEx([[fill(0, 0), fill(0, 0)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    assert len(kinds(tmp_path, "nofill")) == 1 and not kinds(tmp_path, "pair") and not h.lone
    assert p.led.open_cost() == 0 and len(ex.calls) == 1


def test_partial_fill(tmp_path):
    ex = FakeEx([[fill(5, 0.40), fill(3, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    assert kinds(tmp_path, "pair")[0]["qty"] == 3
    assert kinds(tmp_path, "retry")[0]["why"] == "below_min_size"     # 2 sh < Lighter's 5-share minimum
    ll = kinds(tmp_path, "lone_leg")[0]
    assert ll["leg"] == "lo" and abs(ll["qty"] - 2) < 1e-9 and h.lone


def test_ambiguous_halts(tmp_path):
    ex = FakeEx([[dict(coid=1, status="ambiguous", filled=0.0), fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    assert p.blocked == "halted" and kinds(tmp_path, "halt")[0]["reason"] == "ambiguous_order"


def test_retrigger_rule(tmp_path):
    ex = FakeEx([[fill(5, 0.40), fill(5, 0.62)], [fill(5, 0.40), fill(5, 0.61)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    p.evaluate(h, clock[0] + 0.5)            # same quote, < 1 s
    p.evaluate(h, clock[0] + 2)              # same quote, >= 1 s: still no
    assert not sp
    h.books[h.hi].set(0, 0.62, 12.0)         # changed quote, >= 1 s
    p.evaluate(h, clock[0] + 2.1)
    assert len(sp) == 1
    run_attempts(sp)


# ---------------- limits ----------------
def test_day_loss_cap_writes_stop(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    p.led.realised = [(clock[0] - 10, -5.0)]
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "day_loss_cap"
    p.check_caps(clock[0])
    assert (tmp_path / "STOP").exists() and kinds(tmp_path, "stop_written")[0]["reason"] == "day_loss_cap"


def test_total_loss_cap(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    p.led.realised = [(clock[0] - 3 * 86400, -4.5), (clock[0] - 2 * 86400, -4.5), (clock[0] - 86400, -1.0)]
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "total_loss_cap"
    p.check_caps(clock[0])
    assert (tmp_path / "STOP").exists()


def test_attempt_cap(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    p.led.attempts = 20
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "attempt_cap"


def test_day_cap(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    p.led.t_first = clock[0] - 14 * 86400 - 1
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "day_cap"


def test_kill_switch(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    (tmp_path / "STOP").write_text("x")
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "stop_file"


def test_open_cost_and_balance(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    p.led.pos = {9: dict(up=5, cost=12.0, end=T, sym="x")}
    p.evaluate(h, clock[0])
    assert kinds(tmp_path, "skip")[-1]["reason"] == "open_cost_cap"
    p.led.pos, p.free = {}, 3.0
    h.books[h.lo].set(1, 0.40, 11.0)
    p.evaluate(h, clock[0] + 2)
    assert not sp and kinds(tmp_path, "skip")[-1]["reason"] == "free_balance"


def test_last_3_seconds(tmp_path):
    p, h, clock, sp = setup(tmp_path, now=T + 3600 - 2.5)
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "last_3s"
    p2, h2, c2, sp2 = setup(tmp_path / "b", now=T + 3600 - 3.5)
    p2.evaluate(h2, c2[0])
    assert len(sp2) == 1
    sp2[0].close()


def test_one_in_flight(tmp_path):
    p, h, clock, sp = setup(tmp_path)
    p.evaluate(h, clock[0])
    assert p.inflight and len(sp) == 1
    h.books[h.lo].set(1, 0.40, 12.0)
    p.evaluate(h, clock[0] + 2)
    assert len(sp) == 1 and kinds(tmp_path, "skip")[0]["reason"] == "in_flight"
    sp[0].close()


def test_near_logged_not_traded(tmp_path):
    p, h, clock, sp = setup(tmp_path, lo_ask=0.50, hi_bid=0.495)   # cost 0.505 + 0.505 + fees = 1.015
    p.evaluate(h, clock[0])
    p.evaluate(h, clock[0] + 0.7)
    h.books[h.lo].set(1, 0.50, 0)
    h.books[h.lo].set(1, 0.60, 10.0)
    p.evaluate(h, clock[0] + 1.0)
    assert not sp
    n = kinds(tmp_path, "near")
    assert len(n) == 1 and abs(n[0]["dur_s"] - 0.7) < 1e-6 and n[0]["hard"] is False and 1.0 < n[0]["min_cost"] <= 1.02
    p.close_hour(h)
    b = kinds(tmp_path, "hour_end")[0]["best"]
    assert b["min5"]["cost"] == n[0]["min_cost"] and b["any"]["cost"] <= b["min5"]["cost"]


# ---------------- strikes ----------------
def ev(start, tag_tf, mid, eid, status="active", sp=None, st=None):
    md = {"duration": tag_tf}
    if sp:
        md["settlement_price"] = sp
    if st:
        md["start_price"] = st
    return dict(event_id=eid, start_at=start * 1000, end_at=(start + 900) * 1000, metadata=md,
                order_books=[dict(market_id=mid, symbol=f"BTC-{mid}", status=status, min_base_amount="5.0000")])


def fake_http(settled_15m):
    def http(url):
        if "active=true" in url and "1h" in url:
            return dict(events=[ev(T, "1h", 11, 50)])
        if "active=true" in url:
            return dict(events=[ev(T + 2700, "15m", 12, 51)])
        return dict(events=settled_15m)
    return http


def test_strikes_from_settlements():
    http = fake_http([ev(T - 900, "15m", 3, 40, "settled", "100.5"), ev(T + 1800, "15m", 4, 45, "in-settlement", "99.25")])
    m = P.find_hour("btc", T, http)
    assert m["1h"]["mid"] == 11 and m["15m"]["mid"] == 12
    K, src = P.strikes("btc", T, m, http)
    assert K == {"1h": 100.5, "15m": 99.25} and src["15m"].endswith("in-settlement")
    assert P.legs(K["1h"], K["15m"]) == ("15m", "1h")


def test_strike_not_published_no_trade(tmp_path):
    http = fake_http([ev(T - 900, "15m", 3, 40, "settled", "100.5"), ev(T + 1800, "15m", 4, 45, "waiting-for-settlement")])
    m = P.find_hour("btc", T, http)
    K, _ = P.strikes("btc", T, m, http)
    assert K["15m"] is None
    p, h, clock, sp = setup(tmp_path)
    h.lo = h.hi = None
    p.http = http
    clock[0] = T + 3600 - 2              # out of time while still unpublished
    asyncio.run(p.resolve_strikes(h))
    assert h.dead == "strike_missing" and h.lo is None
    p.evaluate(h, T + 3000)
    assert not sp


def test_equal_strikes_no_trade(tmp_path, monkeypatch):
    p, h, clock, sp = setup(tmp_path)
    h.lo = h.hi = None
    monkeypatch.setattr(P, "strikes", lambda a, T_, m, http: ({"1h": 100.0, "15m": 100.0}, {}))
    asyncio.run(p.resolve_strikes(h))
    assert h.dead == "strikes_equal" and h.lo is None
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "strikes_equal"


def test_missing_strike_value(tmp_path, monkeypatch):
    p, h, clock, sp = setup(tmp_path)
    h.lo = h.hi = None
    clock[0] = h.end - 2
    monkeypatch.setattr(P, "strikes", lambda a, T_, m, http: ({"1h": None, "15m": 100.0}, {}))
    asyncio.run(p.resolve_strikes(h))
    assert h.dead == "strike_missing"


# ---------------- restart / reconcile ----------------
def test_restart_foreign_position_refuses(tmp_path):
    ex = FakeEx(acc=dict(free=17.0, collateral=17.0, positions={999: 5.0}))
    p, h, clock, sp = setup(tmp_path, ex)
    asyncio.run(p.reconcile())
    assert p.blocked == "reconcile_fail" and kinds(tmp_path, "reconcile_fail")[0]["problems"][0]["market"] == 999
    p.evaluate(h, clock[0])
    assert not sp and kinds(tmp_path, "skip")[0]["reason"] == "reconcile_fail"


def test_restart_open_orders_refuses(tmp_path):
    p, h, clock, sp = setup(tmp_path, FakeEx(oo=[{"order_index": 1}]))
    asyncio.run(p.reconcile())
    assert p.blocked == "reconcile_fail"


def test_restart_own_position_ok(tmp_path):
    ex = FakeEx([[fill(5, 0.40), fill(0, 0)]], on_send=lambda n: (h.books[h.hi].b.clear(), h.books[h.hi].set(0, 0.30, 10.0)))
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)                          # lone Up leg of 5 on market 1 (lo = 1h)
    ex2 = FakeEx(acc=dict(free=15.0, collateral=17.0, positions={1: 5.0}))
    p2, h2, c2, sp2 = setup(tmp_path, ex2)
    assert p2.led.pos[1]["up"] == 5 and p2.led.attempts == 1
    asyncio.run(p2.reconcile())
    assert p2.blocked is None and kinds(tmp_path, "reconcile")[0]["ok"] is True
    for c in sp2:
        c.close()


def test_dry_and_live_ledgers_separate(tmp_path):
    ex = FakeEx([[fill(5, 0.40), fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex, mode="dry")
    p.evaluate(h, clock[0])
    run_attempts(sp)
    p2, *_ = setup(tmp_path, FakeEx(), mode="live")
    assert p2.led.pos == {} and p2.led.attempts == 0


# ---------------- settlement ----------------
def test_settle_pair_and_identity(tmp_path, monkeypatch):
    ex = FakeEx([[fill(5, 0.40), fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    monkeypatch.setattr(P, "settled", lambda mid, http: ("settled", 2 if mid == 1 else 1))   # lo Up wins, hi Down wins -> $2
    asyncio.run(p.settle(h, {tf: h.m[tf] for tf in h.m}))
    sh = kinds(tmp_path, "settle_hour")[0]
    assert sh["pair_qty"] == 5 and sh["payoff_per_pair_share"] == 2
    assert p.led.pos == {} and abs(p.led.realised_total() - (10 - 5 * (0.40 + P.fee(0.40)) - 5 * (0.38 + P.fee(0.38)))) < 1e-6
    assert not (tmp_path / "STOP").exists()


def test_identity_fail_stops(tmp_path, monkeypatch):
    ex = FakeEx([[fill(5, 0.40), fill(5, 0.62)]])
    p, h, clock, sp = setup(tmp_path, ex)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    monkeypatch.setattr(P, "settled", lambda mid, http: ("settled", 1 if mid == 1 else 2))   # impossible: both lose
    asyncio.run(p.settle(h, {tf: h.m[tf] for tf in h.m}))
    assert kinds(tmp_path, "identity_fail") and (tmp_path / "STOP").exists() and p.blocked == "identity_fail"


# ---------------- secrets ----------------
def test_redaction(tmp_path, capsys):
    ex = FakeEx([RuntimeError(f"signer said {KEY} and 0x{KEY}")])
    p, h, clock, sp = setup(tmp_path, ex)
    p.log("error", err=f"x {KEY.upper()}", nested={"a": [KEY]}, private_key=KEY)
    p.evaluate(h, clock[0])
    run_attempts(sp)
    text = "".join(f.read_text() for f in tmp_path.glob("*.jsonl"))
    assert KEY not in text.lower() and "[REDACTED]" in text and kinds(tmp_path, "halt")[0]["reason"] == "attempt_error"
    s = lp.ScrubStream(sys.__stdout__, p.log.red)
    assert KEY not in p.log.red.scrub(f"traceback {KEY}")
    assert s.red is p.log.red


def test_dry_never_touches_ssm(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("SSM touched in dry mode")
    monkeypatch.setattr(P, "ssm_load", boom)
    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=boom))
    monkeypatch.setattr(P, "LiveLighter", boom)
    monkeypatch.setattr(P, "find_hour", lambda *a, **k: {})

    async def no_socket(self):
        await self.stop.wait()
    monkeypatch.setattr(P.Probe, "socket", no_socket)
    saved = sys.stdout, sys.stderr, sys.excepthook
    try:
        P.main(["--mode", "dry", "--out", str(tmp_path), "--minutes", "0.02"])
    finally:
        sys.stdout, sys.stderr, sys.excepthook = saved
    ks = [r["kind"] for r in records(tmp_path)]
    assert ks[0] == "start" and ks[-1] == "stop" and all(r["mode"] == "dry" for r in records(tmp_path))


# ---------------- identical hard triggers to the frozen pair.py ----------------
def replay_probe_triggers(p, h, B1, B15, cl_l, t0, t1):
    """the probe evaluated at pair.py's event times: book rows of either market and candle receipts (the live probe's
    0.5 s tick plays the candle events' role: a quote held through the 1 s cool-down is re-evaluated without a new book)."""
    rows = {"1h": B1[np.argsort(B1["l"], kind="stable")], "15m": B15[np.argsort(B15["l"], kind="stable")]}
    ev = np.unique(np.concatenate([rows["1h"]["l"][rows["1h"]["l"] >= t0], rows["15m"]["l"], cl_l]))
    ev = ev[(ev >= t0) & (ev < t1)]
    got = []
    p.gate = lambda h_, now, need: None
    p.spawn = lambda c: (got.append(round(now_[0] * 1e6)), c.close(), setattr(p, "inflight", False))
    now_ = [0]
    for t in ev:
        ok = True
        for tf in ("1h", "15m"):
            R = rows[tf]
            j = int(np.searchsorted(R["l"], t, "right")) - 1
            if j < 0:
                ok = False
                break
            b = h.books[tf]
            b.clear()
            for k in (1, 2, 3):
                if R[f"b{k}"][j] > 0:
                    b.set(0, round(int(R[f"b{k}"][j]) / 1e4, 4), float(R[f"b{k}s"][j]))
                if R[f"k{k}"][j] > 0:
                    b.set(1, round(int(R[f"k{k}"][j]) / 1e4, 4), float(R[f"k{k}s"][j]))
        if not ok:
            continue
        now_[0] = int(t) / 1e6
        p.evaluate(h, int(t) / 1e6)
    return got


@pytest.mark.parametrize("lag,near,N", [(3.0, True, 30), (3.0, False, 30), (0.0, True, 10)])
def test_identical_triggers_to_pair_py(tmp_path, lag, near, N):
    rng = np.random.default_rng(20261202)
    n_trig = 0
    for i in range(N):
        Th = 1_700_000_000 + i * 7200
        B1, B15, C, K1, K2, u1, u15, pt, sg = pair.synth_hour(rng, Th, lag, near=near)
        if K1 == K2:
            continue
        ref = pair.simulate_hour(B1, B15, np.zeros(0, LT_DT), np.zeros(0, LT_DT), Chainlink(C), 0, Th, K1, K2, u1, u15)
        want = sorted(r["t"] for r in ref if r["cell"] == "hard_X0")
        red = lp.Redactor()
        log = P.Log(tmp_path / str(i), red, "dry")
        p = P.Probe(log, "dry", tmp_path / str(i), ex=FakeEx(), clock=lambda: 0.0, http=None)
        m = {"1h": dict(mid=1, sym="a", min=5.0, k=None, eid=1), "15m": dict(mid=2, sym="b", min=5.0, k=None, eid=2)}
        h = P.AH("btc", Th, m)
        h.K = {"1h": K1, "15m": K2}
        h.lo, h.hi = P.legs(K1, K2)
        t0, t1 = (Th + 2700) * 10**6, (Th + 3600) * 10**6
        got = replay_probe_triggers(p, h, B1[(B1["l"] >= Th * 10**6) & (B1["l"] < t1)], B15[(B15["l"] >= t0) & (B15["l"] < t1)],
                                    C["l"][C["a"] == 0].astype(np.int64), t0, t1)
        assert got == want, (i, len(got), len(want))
        n_trig += len(want)
    if lag:
        assert n_trig > 0


# ---------------- live batch path (fake signer; no network, no key) ----------------
class FakeNM:
    def __init__(self):
        self.n, self.refreshed = 41, 0

    def lock(self, k):
        return asyncio.Lock()

    async def async_next_nonce(self, k):
        self.n += 1
        return k, self.n

    async def async_hard_refresh_nonce(self, k):
        self.refreshed += 1


class FakeSigner:
    ORDER_TYPE_LIMIT, ORDER_TIME_IN_FORCE_IMMEDIATE_OR_CANCEL, DEFAULT_IOC_EXPIRY = 0, 0, 0

    def __init__(self, batch=None):
        self.nonce_manager, self.signed, self.batches, self.batch = FakeNM(), [], [], batch

    def sign_create_order(self, **kw):
        self.signed.append(kw)
        return 14, json.dumps({"n": kw["nonce"]}), "h", None

    async def send_tx_batch(self, types, infos):
        self.batches.append((list(types), list(infos)))
        if isinstance(self.batch, Exception):
            raise self.batch
        return self.batch or types_ns(code=200, message=None, tx_hash=["ha", "hb"])


def types_ns(**kw):
    return types.SimpleNamespace(**kw)


def live_ex(signer, status):
    ll = object.__new__(P.LiveLighter)
    St = types_ns(FILLED="F", CANCELED="C")
    ll.B = types_ns(OrderStatus=St)
    ids = iter(range(1000, 2000))
    ll.c = types_ns(_signer=signer, _config=types_ns(api_key_index=3), _id_gen=types_ns(next=lambda: next(ids)),
                    _to_base_int=lambda m, s: int(round(s * 1e4)), _to_price_int=lambda m, p: int(round(p * 100)),
                    _run=lambda coro: asyncio.run(coro), _query_order_status=lambda sym, coid: status(coid),
                    order_raw=lambda coid: {"transaction_time": 1796168700123, "status": "filled"})
    ll.mk = {1: types_ns(market_id=1), 2: types_ns(market_id=2)}
    return ll


ORDERS = [dict(leg="lo", mid=1, sym="a", is_ask=False, limit_up=0.40, size=5.0), dict(leg="hi", mid=2, sym="b", is_ask=True, limit_up=0.62, size=5.0)]


def test_live_batch_consecutive_nonces_one_request():
    sg = FakeSigner()
    st = lambda coid: types_ns(status="F", filled_size=5.0, avg_fill_price=0.40 if coid == 1000 else 0.62)
    rs = asyncio.run(live_ex(sg, st).send(ORDERS))
    assert [k["nonce"] for k in sg.signed] == [42, 43] and len(sg.batches) == 1 and len(sg.batches[0][1]) == 2
    assert [k["is_ask"] for k in sg.signed] == [False, True] and [k["price"] for k in sg.signed] == [40, 62]
    assert all(k["order_expiry"] == 0 and k["time_in_force"] == 0 for k in sg.signed)       # IOC, nil expiry
    assert [r["status"] for r in rs] == ["filled", "filled"] and rs[0]["t_send"] == rs[1]["t_send"]
    assert rs[0]["tx"] == "ha" and rs[0]["exch"]["transaction_time"] == 1796168700123
    assert all("tx_info" not in r and "info" not in r for r in rs)       # signed payloads never returned


def test_live_batch_rejected_refreshes_nonce():
    sg = FakeSigner(batch=types_ns(code=21120, message="not enough margin", tx_hash=[]))
    rs = asyncio.run(live_ex(sg, lambda c: None).send(ORDERS))
    assert [r["status"] for r in rs] == ["rejected", "rejected"] and sg.nonce_manager.refreshed == 1
    assert all(r["filled"] == 0 and not r["local"] for r in rs)


def test_live_batch_transport_error_is_ambiguous(monkeypatch):
    monkeypatch.setattr(P, "L_FILL_TIMEOUT_S", 0.5)
    monkeypatch.setattr(P, "L_POLL_S", 0.1)
    sg = FakeSigner(batch=TimeoutError("read timeout"))
    rs = asyncio.run(live_ex(sg, lambda c: None).send(ORDERS))     # never found -> ambiguous -> the probe halts
    assert [r["status"] for r in rs] == ["ambiguous", "ambiguous"] and sg.nonce_manager.refreshed == 1


def test_live_batch_transport_error_but_found():
    sg = FakeSigner(batch=TimeoutError("read timeout"))
    st = lambda coid: types_ns(status="C", filled_size=0.0, avg_fill_price=0.0)
    rs = asyncio.run(live_ex(sg, st).send(ORDERS))
    assert [r["status"] for r in rs] == ["nofill", "nofill"]
