"""Probe tests: fakes only (no network, no SSM, no keys).  ../probe-venv/bin/python -m pytest lp_arb/tests -q"""

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lp_arb import paper as P
from lp_arb import probe as R

FIX = Path(__file__).parent / "fixtures" / "paper_2026-11-25.jsonl"
REPO = Path(__file__).resolve().parents[2]
FAKE_KEY = "0x" + "c0ffee" * 10 + "abcd"  # 64 hex, planted


# ---------------------------------------------------------------- helpers
def records(root, kind=None):
    out = []
    for f in sorted(Path(root).glob("*.jsonl")):
        for line in f.open():
            r = json.loads(line)
            if kind is None or r["kind"] == kind:
                out.append(r)
    return out


def set_book(book, bid, ask, bs=500.0, as_=500.0):
    book.clear()
    if bid:
        book.set(0, bid, bs)
    if ask:
        book.set(1, ask, as_)


class FakeL:
    def __init__(self, results=(), positions=None, orders=(), free=50.0, on_call=None):
        self.results, self.calls = list(results), []
        self.positions, self.orders, self.free, self.on_call = positions or {}, list(orders), free, on_call

    async def ioc(self, w, is_buy_up, price, size):
        self.calls.append(dict(is_buy_up=is_buy_up, price=price, size=size))
        if self.on_call:
            self.on_call()
        st, filled, px = self.results.pop(0)
        return dict(venue="lighter", status=st, filled=filled, avg_px=px, coid=len(self.calls), t_send=time.time(), t_ack=time.time(),
                    t_fill=time.time())

    async def balance(self):
        return dict(free=self.free, collateral=self.free, positions=self.positions)

    async def open_orders(self):
        return self.orders

    async def prepare(self, w):
        return dict(l_min=5.0)


class FakePM:
    def __init__(self, results=(), positions=(), orders=(), free=40.0):
        self.results, self.calls = list(results), []
        self.pos, self.orders, self.free = list(positions), list(orders), free

    async def fak_buy(self, token, price, size):
        self.calls.append(dict(token=token, price=price, size=size))
        st, sh, px = self.results.pop(0)
        return dict(venue="pm", status=st, shares=sh, cost=round(sh * px, 6), order_id=f"o{len(self.calls)}", t_send=time.time(),
                    t_ack=time.time())

    async def balance(self):
        return dict(free=self.free)

    async def open_orders(self):
        return self.orders

    async def positions(self):
        return self.pos

    async def prepare(self, w, cond, toks):
        return None

    async def fee_charged(self, oid):
        return []


def make_probe(tmp_path, lighter=None, pm=None, mode="live", red=None, stop_file=None):
    red = red or R.Redactor()
    pr = R.Probe(R.ProbeLog(tmp_path, red), mode, lighter=lighter or FakeL(), pm=pm or FakePM(),
                 stop_file=stop_file or (tmp_path / "STOP"))
    pr.free = {"lighter": 50.0, "pm": 40.0}
    pr.leg_order = "lighter_first"  # the 11-26 flow these tests were written for; the pm_first tests set it themselves
    pr.l_symbols_fn = lambda mids: {m: None for m in mids}  # no network in tests: unknown symbol (fail closed)
    return pr


def make_window(pr, e=1795606200, lbid=0.15, lask=0.19, pbid=0.25, pask=0.26):
    w = P.Window(e, 12572)
    w.up_token, w.down_token, w.slug, w.pm_rate = "UPTOK", "DOWNTOK", f"btc-updown-15m-{e}", 0.05
    set_book(w.lbook, lbid, lask)
    set_book(w.pbook, pbid, pask)
    pr.win[e], pr.by_mid[w.mid] = w, w
    pr.meta[e] = dict(symbol=R.l_symbol(e), l_min=5.0, pm_min_up=5.0, pm_min_down=5.0, pm_v2=True)
    w.pm_asof = pr.clock()  # a /book snapshot was just requested (tests of the confirmation gate set this themselves)
    pr.l_rx = pr.clock()  # and the Lighter socket just spoke
    return w


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- triggers identical to the paper trader
class FakeLoop:
    """Runs scheduled callbacks when the paper process actually ran them (a check record's t_local), else at now + d."""

    def __init__(self, ran_at=None):
        self.now, self.q, self.ran_at = 0.0, [], ran_at or {}

    def call_later(self, d, fn, *a):
        t = self.ran_at.get((a[1], a[5])) if fn.__name__ == "check" else None
        self.q.append((t or self.now + d, len(self.q), fn, a))


def test_replay_paper_log_fires_same_trigger_ids(tmp_path, monkeypatch):
    recs = [json.loads(line) for line in FIX.open()]
    wins = {r["e"]: r for r in recs if r["kind"] == "window"}
    trig = [r for r in recs if r["kind"] == "trigger"]
    checks = {(r["id"], r["at_ms"]): r for r in recs if r["kind"] == "check"}
    assert len(trig) > 100
    pr = make_probe(tmp_path, stop_file=tmp_path / "STOP")
    (tmp_path / "STOP").touch()  # kill switch on: the probe must still fire every trigger (and skip executing)
    loop = FakeLoop({k: c["t_local"] for k, c in checks.items()})
    monkeypatch.setattr(P.asyncio, "get_running_loop", lambda: loop)
    fired = []
    pr.log.hooks.append(lambda k, kw: fired.append(kw["id"]) if k == "trigger" else None)

    def drain(until):
        while loop.q:
            loop.q.sort()
            t, _, fn, a = loop.q[0]
            if t > until:
                return
            loop.q.pop(0)
            loop.now = t
            if fn.__name__ == "check":
                w, tid, side, lpx, t0, ms = a
                c = checks.get((tid, ms))
                if c is None or c["lighter_px"] is None:
                    w.lbook.clear()
                elif side == "a":
                    set_book(w.lbook, max(0.01, c["lighter_px"] - 0.05), c["lighter_px"], 100, c["lighter_size"])
                else:
                    set_book(w.lbook, c["lighter_px"], min(0.99, c["lighter_px"] + 0.05), c["lighter_size"], 100)
            fn(*a)

    for r in trig:
        ms = int(r["id"].rsplit("-", 1)[1])
        now = (ms + 0.5) / 1000
        drain(now)
        loop.now = now
        e = r["window"]
        if e not in pr.win:
            wr = wins[e]
            w = P.Window(e, wr["lighter_market"])
            w.up_token, w.down_token, w.slug = wr["up_token"], wr["down_token"], wr["slug"]
            pr.win[e] = w
            pr.meta[e] = dict(l_min=5.0, pm_min_up=5.0, pm_min_down=5.0, pm_v2=True)
        w = pr.win[e]
        w.pm_rate = r["pm_fee_rate"]
        lb, la, lbs, las = r["lighter_book"]
        pb, pa, pbs, pas = r["pm_book"]
        set_book(w.lbook, lb, la, lbs, las)
        set_book(w.pbook, pb, pa, pbs, pas)
        pr.evaluate(w, now, r["src"])
    drain(float("inf"))
    assert fired == [r["id"] for r in trig]
    # every displayed +500 ms check reached the probe's hook (here: skipped by the kill switch)
    disp = {k[0] for k, c in checks.items() if k[1] == 500 and c["displayed"]}
    skipped = {s["id"] for s in records(tmp_path, "skip")}
    assert skipped and skipped <= {r["id"] for r in trig}
    # a paper log carries no /book snapshots, so the confirmation gate refuses too (`pm_unconfirmed`); ids are unaffected
    assert {s["reason"] for s in records(tmp_path, "skip")} <= {"kill_switch", "not_persistent", "stale_pm", "stale_lighter", "pm_unconfirmed"}
    assert len(skipped) >= 0.9 * len(disp)


def test_probe_uses_paper_trigger_code_not_a_copy():
    assert R.Probe.evaluate is P.Paper.evaluate
    assert R.Probe.lquote_there is P.Paper.lquote_there
    assert R.Probe.discover is P.Paper.discover
    src = Path(R.__file__).read_text()
    assert "edge > TH" not in src and "def evaluate" not in src


# ---------------------------------------------------------------- sizing
@pytest.mark.parametrize("px,q", [(0.04, 25.0), (0.20, 5.0), (0.66, 5.0)])
def test_clip_size(px, q):
    assert R.clip_size(px, 5.0, 5.0) == q
    assert q * px >= R.PM_MIN_MARKETABLE_USD - 1e-9 or q == 5


def test_sizing_at_004_skips_on_leg_cost():
    # side a: PM Down at 0.04 means Lighter Up ~0.92 -> 25 x 0.92 = $23 > $10
    q, info, why = R.size_and_check("a", 0.92, 500, 0.04, 0.05, 5, 5, 0, 0, 50, 40)
    assert q is None and why == "lighter_leg_cost" and info["q"] == 25.0
    # side b: PM Up at 0.04, Lighter sells Up at 0.90 -> locks (1 - 0.90) x 25 = $2.5 + fee; PM 25 x 0.07 = $1.75
    q, info, why = R.size_and_check("b", 0.90, 500, 0.04, 0.05, 5, 5, 0, 0, 50, 40)
    assert why is None and q == 25.0 and info["lighter_cost"] == pytest.approx(25 * (0.10 + 0.01 * 0.9 * 0.1))
    assert info["pm_cost"] == pytest.approx(25 * R.pm_unit_cost(0.07, 0.05), abs=1e-4)


def test_sizing_at_020_and_066():
    q, info, why = R.size_and_check("a", 0.75, 500, 0.20, 0.05, 5, 5, 0, 0, 50, 40)
    assert (q, why) == (5.0, None)
    assert info["lighter_cost"] == pytest.approx(5 * (0.75 + 0.01 * 0.75 * 0.25), abs=1e-4)
    assert info["pm_cost"] == pytest.approx(5 * R.pm_unit_cost(0.23, 0.05), abs=1e-4)
    q, info, why = R.size_and_check("b", 0.71, 500, 0.66, 0.05, 5, 5, 0, 0, 50, 40)
    assert (q, why) == (5.0, None)
    assert info["lighter_cost"] == pytest.approx(5 * (0.29 + 0.01 * 0.71 * 0.29), abs=1e-4)  # a Lighter sell locks 1 - P


def test_sizing_skips():
    assert R.size_and_check("a", 0.5, 4.0, 0.4, 0.05, 5, 5, 0, 0, 50, 40)[2] == "lighter_size"
    assert R.size_and_check("a", 0.5, 500, 0.4, 0.05, 5, 5, 38.0, 0, 50, 40)[2] == "lighter_open_cap"
    assert R.size_and_check("a", 0.5, 500, 0.4, 0.05, 5, 5, 0, 28.5, 50, 40)[2] == "pm_open_cap"
    assert R.size_and_check("a", 0.5, 500, 0.4, 0.05, 5, 5, 0, 0, 2.0, 40)[2] == "lighter_balance"
    assert R.size_and_check("a", 0.5, 500, 0.4, 0.05, 5, 5, 0, 0, 50, 1.0)[2] == "pm_balance"
    assert R.size_and_check("a", 0.5, 500, 0.4, 0.05, 5, 5, 0, 0, None, 40)[2] == "lighter_balance"
    assert R.size_and_check("a", 0.5, 500, 0.4, 0.05, 7, 5, 0, 0, 50, 40)[0] == 7.0  # Lighter min binds


# ---------------------------------------------------------------- execution
def test_lighter_fill_then_hedge_success(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM)
    w = make_window(pr)
    run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert L.calls == [dict(is_buy_up=True, price=0.19, size=5.0)]
    assert PM.calls == [dict(token="DOWNTOK", price=0.78, size=5.0)]  # ask = 1 - 0.25, +3c
    pair = records(tmp_path, "pair")[0]
    exp = (1 - 0.19 - 0.76 - R.fl(0.19) - 0.05 * 0.76 * 0.24) * 5
    assert pair["pnl_usd"] == pytest.approx(exp, abs=1e-5) and pair["realised_usd"] == pair["pnl_usd"]
    assert not records(tmp_path, "unhedged") and pr.busy is None and pr.halted is None
    assert pr.ledger.open_cost("lighter") == pytest.approx(5 * R.lighter_unit_cost("a", 0.19))
    assert pr.ledger.expected() == ({w.mid: 5.0}, {"DOWNTOK": 5.0})


def test_lighter_no_fill_sends_no_hedge(tmp_path):
    L, PM = FakeL([("nofill", 0.0, None)]), FakePM()
    pr = make_probe(tmp_path, L, PM)
    pr.busy = "t1"
    run(pr.execute(make_window(pr), "t1", "b", 0.15, 5.0, "UPTOK", {}))
    assert PM.calls == [] and not records(tmp_path, "l_fill") and pr.busy is None


def test_lighter_partial_fill_hedges_the_fill(tmp_path):
    L, PM = FakeL([("filled", 7.0, 0.15)]), FakePM([("filled", 7.0, 0.27)])
    pr = make_probe(tmp_path, L, PM)
    run(pr.execute(make_window(pr), "t1", "b", 0.15, 10.0, "UPTOK", {}))
    assert L.calls[0]["is_buy_up"] is False and L.calls[0]["size"] == 10.0
    assert PM.calls == [dict(token="UPTOK", price=0.29, size=7.0)]
    assert records(tmp_path, "pair")[0]["qty"] == 7.0
    assert pr.ledger.expected()[0] == {12572: -7.0}  # sold Up = holds Down


def test_partial_fill_below_minimums_is_held_and_logged(tmp_path):
    L, PM = FakeL([("filled", 3.0, 0.19)]), FakePM()
    pr = make_probe(tmp_path, L, PM)
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert PM.calls == [] and len(L.calls) == 1  # 3 < PM min 5 and < Lighter min 5: neither hedge nor unwind possible
    u = records(tmp_path, "unhedged")[0]
    assert u["residual_held"] == 3.0 and u["why_residual"] == "below Lighter minimum"


def test_hedge_short_then_retry_completes(tmp_path):
    L = FakeL([("filled", 10.0, 0.19)])
    PM = FakePM([("filled", 4.0, 0.76), ("nofill", 0.0, 0), ("filled", 6.0, 0.77)])
    pr = make_probe(tmp_path, L, PM)
    w = make_window(pr)
    w.pbook.set(0, 0.25, 0)  # bid moved: fresh Down ask = 1 - 0.24 = 0.76
    w.pbook.set(0, 0.24, 300)
    run(pr.execute(w, "t1", "a", 0.19, 10.0, "DOWNTOK", {}))
    assert [c["size"] for c in PM.calls] == [10.0, 6.0, 6.0]
    assert all(c["price"] == 0.79 for c in PM.calls)
    assert records(tmp_path, "pair")[0]["qty"] == 10.0 and records(tmp_path, "pair")[0]["attempts"] == 3
    assert not records(tmp_path, "unhedged")


def test_hedge_fails_then_unwind(tmp_path):
    L = FakeL([("filled", 10.0, 0.19), ("filled", 10.0, 0.15)])
    PM = FakePM([("nofill", 0.0, 0)] * 4)
    pr = make_probe(tmp_path, L, PM)
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 10.0, "DOWNTOK", {}))
    assert len(PM.calls) == 1 + R.HEDGE_RETRIES
    assert L.calls[1] == dict(is_buy_up=False, price=0.10, size=10.0)  # sell Up back, bid 0.15 - 5c worst
    uw = records(tmp_path, "unwind")[0]
    assert uw["realised_usd"] == pytest.approx((0.15 - 0.19) * 10 - (R.fl(0.19) + R.fl(0.15)) * 10)
    u = records(tmp_path, "unhedged")[0]
    assert u["loss_usd"] == pytest.approx(-uw["realised_usd"]) and u["residual_held"] == 0
    assert pr.ledger.realised_today() == pytest.approx(uw["realised_usd"])
    assert pr.ledger.expected() == ({12572: 0.0}, {})
    assert pr.busy is None


def test_hedge_retries_stop_after_window(tmp_path, monkeypatch):
    L = FakeL([("filled", 10.0, 0.19), ("filled", 10.0, 0.15)])
    PM = FakePM([("nofill", 0.0, 0)] * 4)
    pr = make_probe(tmp_path, L, PM)
    clock = [1000.0]
    monkeypatch.setattr(R.time, "time", lambda: clock[0])
    orig = PM.fak_buy

    async def slow(*a):
        clock[0] += 1.5
        return await orig(*a)

    PM.fak_buy = slow
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 10.0, "DOWNTOK", {}))
    assert len(PM.calls) == 2  # 2nd attempt at +1.5 s, a 3rd would start at +3.0 s > 2 s


def test_pm_ambiguous_halts_and_blocks(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("ambiguous", 0.0, 0)])
    pr = make_probe(tmp_path, L, PM)
    pr.busy = "t1"
    w = make_window(pr)
    run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert pr.halted == "pm_ambiguous" and pr.busy == "t1" and len(L.calls) == 1  # no blind unwind
    pr.on_displayed(w, "t2", "a", 0.19)
    assert records(tmp_path, "skip")[-1]["reason"] == "halted"


def test_lighter_ambiguous_halts(tmp_path):
    pr = make_probe(tmp_path, FakeL([("ambiguous", 0.0, None)]), FakePM())
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert pr.halted == "lighter_ambiguous"


def test_one_execution_at_a_time(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr)
    pr.busy = "t0"
    pr.on_displayed(w, "t1", "a", 0.19)
    assert records(tmp_path, "skip")[0]["reason"] == "busy"


def test_on_displayed_starts_execution(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM)

    async def go():
        w = make_window(pr)
        pr.persist.update(t1=True, t2=True)
        pr.on_displayed(w, "t1", "a", 0.19)
        assert pr.busy == "t1"
        pr.on_displayed(w, "t2", "b", 0.15)  # second trigger while the first is open
        await asyncio.gather(*list(pr.tasks))

    run(go())
    assert [s["reason"] for s in records(tmp_path, "skip")] == ["busy"]
    assert len(records(tmp_path, "pair")) == 1 and pr.busy is None


# ---------------------------------------------------------------- limits
def test_loss_cap_stops_new_pairs_until_next_utc_day(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr)
    pr.log("unwind", id="x", window=w.e, side="a", mode="live", qty=0.0, realised_usd=-10.5)  # qty 0: P&L only
    pr.ledger.realised[R.today()] = -10.5
    pr.on_displayed(w, "t1", "a", 0.19)
    assert records(tmp_path, "skip")[0]["reason"] == "loss_cap"
    assert records(tmp_path, "loss_cap")[0]["realised_today"] == -10.5
    # survives a restart: rebuilt from the log
    pr.log("pair", id="y", window=w.e, side="a", mode="live", realised_usd=-10.5)
    pr2 = make_probe(tmp_path)
    pr2.ledger.replay(tmp_path)
    assert pr2.ledger.realised_today() == pytest.approx(-10.5)
    assert pr2.gate() == "loss_cap"
    # a new UTC day clears it
    pr2.ledger.realised = type(pr2.ledger.realised)(float, {"2000-01-01": -50.0})
    assert pr2.gate() is None


def test_kill_switch_blocks_new_but_finishes_hedge(tmp_path):
    stop = tmp_path / "STOP"
    L = FakeL([("filled", 5.0, 0.19)], on_call=stop.touch)  # STOP appears while the Lighter leg is in flight
    PM = FakePM([("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM, stop_file=stop)
    w = make_window(pr)
    run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert len(PM.calls) == 1 and records(tmp_path, "pair")  # hedge finished
    pr.on_displayed(w, "t2", "a", 0.19)
    assert records(tmp_path, "skip")[0]["reason"] == "kill_switch"


def test_open_cost_cap_from_ledger(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr, lask=0.60, pbid=0.45, pask=0.46)
    for i in range(10):  # Lighter 10 x $3.0 = $30 (+$3 < $40); PM 10 x $2.92 = $29.2 (+ $2.96 > $30)
        pr.log("l_fill", id=f"f{i}", window=w.e, side="a", mode="live", symbol=R.l_symbol(w.e), qty=5.0, px=0.60)
        pr.log("pm_fill", id=f"f{i}", window=w.e, side="a", mode="live", token="DOWNTOK", shares=5.0, cost=2.85, fee_usd=0.07)
    assert pr.ledger.open_cost("pm") == pytest.approx(10 * 2.92)
    pr.persist["t1"] = True
    pr.on_displayed(w, "t1", "a", 0.60)
    assert records(tmp_path, "skip")[0]["reason"] == "pm_open_cap"


def test_dry_records_never_enter_the_live_ledger(tmp_path):
    pr = make_probe(tmp_path, mode="dry")
    pr.log("l_fill", id="d", window=1, side="a", mode="dry", symbol=R.l_symbol(1), market_id=7, qty=5.0, px=0.5)
    live = R.Ledger("live").replay(tmp_path)
    assert live.expected() == ({}, {}) and R.Ledger("dry").replay(tmp_path).expected()[0] == {7: 5.0}


# ---------------------------------------------------------------- restart / reconcile
def test_restart_with_foreign_position_refuses(tmp_path):
    L = FakeL(positions={12572: 12.0})
    pr = make_probe(tmp_path, L, FakePM())
    run(pr.startup_reconcile())
    assert pr.reconcile_failed and records(tmp_path, "reconcile_fail")
    pr.on_displayed(make_window(pr), "t1", "a", 0.19)
    assert records(tmp_path, "skip")[0]["reason"] == "reconcile_fail"


def test_restart_with_foreign_pm_position_or_order_refuses(tmp_path):
    pr = make_probe(tmp_path, FakeL(), FakePM(positions=[dict(token="999", size=3.0)]))
    run(pr.startup_reconcile())
    assert pr.reconcile_failed
    pr2 = make_probe(tmp_path / "b", FakeL(orders=[{"order_index": 1}]), FakePM())
    run(pr2.startup_reconcile())
    assert pr2.reconcile_failed


def test_restart_with_own_positions_passes(tmp_path):
    e = 1795606200
    first = make_probe(tmp_path)
    first.log("l_fill", id="i", window=e, side="b", mode="live", symbol=R.l_symbol(e), market_id=12572, qty=5.0, px=0.15)
    first.log("pm_fill", id="i", window=e, side="b", mode="live", token="UPTOK", shares=5.0, cost=1.35, fee_usd=0.05)
    # a settled earlier window whose PM winner is still unredeemed is also ours
    first.log("pm_fill", id="j", window=e - 900, side="a", mode="live", token="OLDTOK", shares=5.0, cost=3.0, fee_usd=0.05)
    first.log("probe_settle", window=e - 900, mode="live", realised_usd=0.0)
    L = FakeL(positions={12572: -5.0})
    PM = FakePM(positions=[dict(token="UPTOK", size=5.0), dict(token="OLDTOK", size=5.0, redeemable=True)])
    pr = make_probe(tmp_path, L, PM)
    pr.ledger.replay(tmp_path)
    run(pr.startup_reconcile())
    assert pr.reconcile_failed is None and records(tmp_path, "reconcile")[-1]["ok"] is True


def test_settlement_realises_and_logs_redeem_due(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM, mode="dry")
    w = make_window(pr)
    run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    locked = records(tmp_path, "pair")[0]["pnl_usd"]
    run(pr.probe_settle(w, {"pm_winner": "DOWN", "lighter_outcome": ["1", "settled"]}))
    s = records(tmp_path, "probe_settle")[0]
    assert s["pnl_usd"] == pytest.approx(locked, abs=1e-5) and abs(s["realised_usd"]) < 1e-5
    assert records(tmp_path, "redeem_due")[0]["winners"][0] == dict(token="DOWNTOK", shares=5.0, slug=w.slug)
    assert pr.ledger.expected() == ({}, {})


# ---------------------------------------------------------------- secrets
def test_dry_mode_never_touches_ssm(tmp_path):
    code = f"""
import sys, asyncio
sys.modules['boto3'] = None          # any `import boto3` now raises
import lp_arb.probe as R
def boom(*a, **k): raise AssertionError('SSM called in dry mode')
R.load_secrets = boom
R.build_live = boom
R.LighterLive = R.PMLive = boom
R.main(['--mode', 'dry', '--out', {str(tmp_path)!r}, '--minutes', '0.02'])
assert 'boto3' not in sys.modules or sys.modules['boto3'] is None
assert 'lighter' not in sys.modules and 'py_clob_client_v2' not in sys.modules
print('DRY_OK')
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=60)
    assert "DRY_OK" in r.stdout, r.stderr[-2000:]
    starts = records(tmp_path, "probe_start")
    assert starts and starts[0]["mode"] == "dry"


def test_live_secrets_loaded_by_name_only():
    class FakeSSM:
        def get_parameters(self, Names, WithDecryption):
            assert WithDecryption and set(Names) == set(R.SSM.values())
            return {"Parameters": [{"Name": n, "Value": f"v{i}"} for i, n in enumerate(Names)], "InvalidParameters": []}

    sec = R.load_secrets(FakeSSM())
    assert set(sec) == set(R.SSM)

    class Missing(FakeSSM):
        def get_parameters(self, Names, WithDecryption):
            return {"Parameters": [], "InvalidParameters": [Names[0]]}

    with pytest.raises(RuntimeError, match="missing SSM parameters"):
        R.load_secrets(Missing())


def test_redaction_planted_key_never_reaches_logs(tmp_path, capsys):
    red = R.Redactor()
    red.add(FAKE_KEY)
    red.add("761897")  # account index
    red.add("2")  # signature type: too short to redact safely, deliberately ignored
    L = FakeL([("filled", 5.0, 0.19)])

    class LeakyPM(FakePM):
        async def fak_buy(self, token, price, size):
            raise RuntimeError(f"signer blew up with key {FAKE_KEY} / {FAKE_KEY[2:].upper()}")

    pr = make_probe(tmp_path, L, LeakyPM(), red=red)
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))  # crash path -> error + halt records
    pr.log("error", where="t", err=f"x{FAKE_KEY}", nested={"a": [FAKE_KEY[2:]], "signature": "0x" + "ab" * 65},
           acct=761897, s="account 761897 ts 17958977618971", blob="0x" + "1f" * 65)
    pr.err("t2", ValueError(FAKE_KEY))
    sys.stderr = R.ScrubStream(sys.__stderr__, red)
    try:
        print("stderr leak " + FAKE_KEY, file=sys.stderr)
    finally:
        sys.stderr = sys.__stderr__
    text = "".join(f.read_text() for f in tmp_path.glob("*.jsonl"))
    h = FAKE_KEY[2:]
    assert h.lower() not in text.lower()
    assert "[REDACTED]" in text and "[SIG]" in text
    assert '"signature"' not in text
    assert "17958977618971" in text  # timestamps that contain the account index survive
    assert "761897" not in text.replace("17958977618971", "")  # the account index itself is gone (string and number)
    assert pr.halted == "execute_crash"


def test_redactor_scrub_stream(capsys):
    red = R.Redactor()
    red.add(FAKE_KEY)
    s = R.ScrubStream(sys.stdout, red)
    s.write(f"k={FAKE_KEY}\n")
    out = capsys.readouterr().out
    assert FAKE_KEY not in out and "[REDACTED]" in out


def test_live_refuses_when_reused_code_changed(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "STATARB_DIR", tmp_path)
    bad = R.verify_pins()
    assert any("missing" in b for b in bad)
    monkeypatch.setattr(R, "load_secrets", lambda: pytest.fail("secrets loaded before the pin check"))
    with pytest.raises(SystemExit, match="reused code changed"):
        R.build_live(R.Redactor())


def test_hedge_with_unknown_pm_book_first_then_retry(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM)
    w = make_window(pr)
    w.pbook.clear()
    orig = asyncio.sleep

    async def refill(d):  # the book comes back while the probe waits
        set_book(w.pbook, 0.25, 0.26)
        await orig(0)

    R.asyncio.sleep, saved = refill, R.asyncio.sleep
    try:
        run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    finally:
        R.asyncio.sleep = saved
    assert pr.halted is None and len(PM.calls) == 1 and records(tmp_path, "pair")
    assert records(tmp_path, "pm_order")[0]["status"] == "skipped"


def test_stale_window_settles_after_restart(tmp_path, monkeypatch):
    e = 1795606200
    first = make_probe(tmp_path)
    first.log("l_fill", id="i", window=e, side="a", mode="live", symbol=R.l_symbol(e), market_id=12572, qty=5.0, px=0.19)
    first.log("pm_fill", id="i", window=e, side="a", mode="live", token="DOWNTOK", shares=5.0, cost=3.8, fee_usd=0.05)
    first.log("pair", id="i", window=e, side="a", mode="live", realised_usd=0.1)
    pr = make_probe(tmp_path)
    pr.ledger.replay(tmp_path)
    assert pr.ledger.open_cost("pm") > 0

    def fake_outcome(ee, mid):
        assert (ee, mid) == (e, 12572)
        w = P.Window(ee, mid)
        w.up_token, w.down_token, w.slug = "UPTOK", "DOWNTOK", "s"
        return dict(pm_winner="DOWN", lighter_outcome=["1", "settled"]), w

    monkeypatch.setattr(R, "stale_outcome", fake_outcome)

    async def go():
        t = asyncio.get_running_loop().create_task(pr.settle_stale())
        await asyncio.sleep(0.05)
        pr.stop.set()
        await t

    run(go())
    assert pr.ledger.open_cost("pm") == 0 and pr.ledger.open_cost("lighter") == 0
    assert records(tmp_path, "probe_settle")[0]["window"] == e and records(tmp_path, "redeem_due")


def test_reconcile_size_mismatch_and_perp_scope(tmp_path):
    led = R.Ledger("live")
    led.apply("l_fill", dict(mode="live", window=1, side="a", symbol="S", market_id=5, qty=5.0, px=0.4, t_local=time.time()))
    assert R.reconcile(led, {5: 5.0}, [], [], [])[0] == []
    assert R.reconcile(led, {5: 9.0}, [], [], [])[0]  # more than the probe bought, in a probe market
    pr, wr = R.reconcile(led, {5: 5.0, "perp:BTC": 0.1}, [], [], [])  # a perp is another market: warning only
    assert pr == [] and "perp:BTC" in wr[0] and "not blocking" in wr[0]


def test_lighter_snapshot_reads_bo_positions():
    """/account bo_positions (2026-11-25 sample): lighter-sdk 1.1.8 models the field, 1.1.2 left it in
    additional_properties. The probe reads both, so an SDK upgrade cannot silently empty the reconcile."""
    import importlib.util
    import types

    if importlib.util.find_spec("lighter") is None:
        pytest.skip("lighter SDK not installed (probe-venv only)")
    from lighter.models.detailed_account import DetailedAccount

    raw = {"code": 200, "account_type": 0, "index": 1, "l1_address": "0x0", "cancel_all_time": 0, "total_order_count": 0,
           "total_isolated_order_count": 0, "pending_order_count": 0, "available_balance": "41.5", "status": 1, "collateral": "50.0",
           "account_index": 1, "name": "", "description": "", "can_invite": False, "referral_points_percentage": "0",
           "positions": [], "assets": [], "total_asset_value": "50", "cross_asset_value": "50", "pool_info": None, "shares": [],
           "bo_positions": [{"market_id": 12694, "entry_quote": "6.400000", "avg_entry_price": "0.64", "sign": -1, "size": "10.0000"},
                            {"market_id": 12695, "entry_quote": "2.0", "avg_entry_price": "0.40", "sign": 1, "size": "5.0000"}]}
    a = DetailedAccount.from_dict(raw)  # the installed SDK (1.1.8)
    assert a.bo_positions and not (a.additional_properties or {}).get("bo_positions")  # modelled now
    assert R.account_positions(a) == {12694: -10.0, 12695: 5.0}
    old = types.SimpleNamespace(positions=[], additional_properties={"bo_positions": raw["bo_positions"]})  # 1.1.2 shape
    assert R.account_positions(old) == {12694: -10.0, 12695: 5.0}
    perp = types.SimpleNamespace(position="0.1", sign=-1, symbol="BTC")
    assert R.account_positions(types.SimpleNamespace(positions=[perp], bo_positions=None)) == {"perp:BTC": -0.1}


# ---------------------------------------------------------------- +250 ms persistence
class StepLoop(FakeLoop):
    """FakeLoop that can also hold spawned executions (create_task) without running them."""

    def __init__(self):
        super().__init__()
        self.spawned = []

    def create_task(self, coro):
        self.spawned.append(coro)

        class T:
            def add_done_callback(self, fn):
                pass
        return T()

    def run_until(self, until, before=None):
        while self.q:
            self.q.sort(key=lambda z: z[0])
            t, _, fn, a = self.q[0]
            if t > until:
                return
            self.q.pop(0)
            self.now = t
            if before:
                before(t, fn)
            fn(*a)


def stamp(book, now, age_ms, lag_ms):
    """Book last updated age_ms before `now` (exchange time), received lag_ms after its exchange timestamp."""
    book.x = int(now * 1000 - age_ms)
    book.t = (book.x + lag_ms) / 1000


def fresh(w, now, pr=None):
    stamp(w.pbook, now, 120, 110)  # PM: ~110 ms feed lag (Tokyo), just updated
    stamp(w.lbook, now, 5, 3)
    w.pm_asof = now - 0.12  # and confirmed by a /book snapshot requested 120 ms ago
    if pr is not None:
        pr.l_rx = now - 0.005


def trigger_then(tmp_path, monkeypatch, at_250, at_0=fresh):
    """Side a trigger (edge 4.9c on make_window's books); `at_0(w, now)` stamps the books at the trigger, `at_250(w)`
    changes them just before the +250 ms check (default: both books updated again, fresh)."""
    pr = make_probe(tmp_path)
    w = make_window(pr)
    pr.win[w.e] = w
    loop = StepLoop()
    monkeypatch.setattr(P.asyncio, "get_running_loop", lambda: loop)
    pr.clock = lambda: loop.now
    t0 = w.e + 100.0
    loop.now = t0
    at_0(w, t0)
    pr.evaluate(w, t0, "lighter")
    trig = records(tmp_path, "trigger")
    assert len(trig) == 1 and trig[0]["side"] == "a" and trig[0]["edge"] > 0.04
    def before(t, fn):
        if fn.__name__ == "persist_check":
            fresh(w, t)
            at_250(w)
    loop.run_until(t0 + 2, before=before)
    for c in loop.spawned:
        c.close()
    return pr, w, trig[0]["id"], loop


def test_persistence_edge_gone_at_250ms_skips_not_persistent(tmp_path, monkeypatch):
    # PM Up bid drops 0.25 -> 0.24: the Down hedge costs 0.76, edge 1 - (0.19 + 0.76 + fees) = 3.9c < 4c.
    # The Lighter ask stays displayed, so the paper's +500 ms check still says "filled"; the probe must not trade.
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: set_book(w.pbook, 0.24, 0.26))
    (p,) = records(tmp_path, "persist")
    assert p["id"] == tid and p["at_ms"] == 250 and p["ok"] is False and p["edge"] < 0.04
    (s,) = records(tmp_path, "skip")
    assert s["id"] == tid and s["reason"] == "not_persistent" and s["edge"] == p["edge"] and s["min_edge"] == 0.04
    assert [c["displayed"] for c in records(tmp_path, "check") if c["at_ms"] == 500] == [True]  # paper path unchanged
    assert not loop.spawned and pr.busy is None and not pr.lv.calls and tid not in pr.persist


def test_persistence_edge_kept_at_250ms_executes(tmp_path, monkeypatch):
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: None)
    (p,) = records(tmp_path, "persist")
    assert p["ok"] is True and p["edge"] >= 0.04 and p["pm_book"][0] == 0.25
    assert not records(tmp_path, "skip")
    assert len(loop.spawned) == 1 and pr.busy == tid and pr.counts["exec"] == 1


def test_persistence_invalid_book_at_250ms_skips(tmp_path, monkeypatch):
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: w.pbook.clear())
    assert records(tmp_path, "persist")[0]["edge"] is None
    assert [s["reason"] for s in records(tmp_path, "skip")] == ["not_persistent"] and not loop.spawned


def test_persistence_edge_uses_trigger_formula(tmp_path):
    pr = make_probe(tmp_path)
    for lb, la, pb, pa in ((0.15, 0.19, 0.25, 0.26), (0.61, 0.63, 0.52, 0.55), (0.14, 0.16, 0.08, 0.09)):
        w = make_window(pr, lbid=lb, lask=la, pbid=pb, pask=pa)
        ea = 1 - (la + (1 - pb) + P.fl(la) + 0.05 * (1 - pb) * pb)
        eb = 1 - ((1 - lb) + pa + P.fl(lb) + 0.05 * pa * (1 - pa))
        assert pr.pair_edge(w, "a")[0] == pytest.approx(ea, abs=1e-12)
        assert pr.pair_edge(w, "b")[0] == pytest.approx(eb, abs=1e-12)


def test_no_persistence_verdict_fails_closed(tmp_path):
    pr = make_probe(tmp_path)
    pr.on_displayed(make_window(pr), "t9", "a", 0.19)
    assert [s["reason"] for s in records(tmp_path, "skip")] == ["persist_unchecked"] and pr.busy is None


# ---------------------------------------------------------------- --mode check
EXV2 = "0xE111180000d2663C0091e4f400237545B87B996B"
PM_SPENDER = R.PMLive.spender  # kept: one test replaces R.PMLive


class CheckL(FakeL):
    def __init__(self, status="active", **kw):
        super().__init__(**kw)
        self.status, self.registered = status, []

    async def ioc(self, *a, **k):
        raise AssertionError("check mode placed a Lighter order")

    async def account_info(self):
        return dict(account_type=0, account_trading_mode=0, status=1, user_tier="std", user_tier_name="Standard")

    async def sign_check(self, mid, size=5, price=0.5, is_ask=False):
        self.signed = getattr(self, "signed", []) + [mid]
        return getattr(self, "sign_result", (True, None))

    async def market_info(self, mid):
        self.registered.append(mid)
        return dict(symbol="BTC-UPDOWN-15M-1795700700", l_min=5.0, l_size_dec=4, l_px_dec=2)


class CheckPM(FakePM):
    server_version = 2

    def __init__(self, allowance="115792089237316195423570985008687907853269984665640564039457584007913129639935", closed=False, **kw):
        super().__init__(**kw)
        self.al, self.closed = allowance, closed

    async def fak_buy(self, *a, **k):
        raise AssertionError("check mode placed a Polymarket order")

    async def allowance(self):
        return dict(balance="40000000", allowances={EXV2: self.al, "0xC5d563A36AE78145C45a50134d48A1215220f80a": "0"})

    async def closed_only(self):
        return dict(closed_only=self.closed)

    def spender(self, version, neg_risk=False):
        return PM_SPENDER(types_ns(), version, neg_risk)


def types_ns():
    import types
    return types.SimpleNamespace(c=types.SimpleNamespace(chain_id=137))


def fake_http(status="active", version=None):
    def http(url):
        if "gamma-api" in url:  # the current window's Polymarket market; no `version` = a CTF (v1) market
            m = {"slug": "btc-updown-15m-1795700700", "outcomes": '["Up", "Down"]', "clobTokenIds": '["111", "222"]'}
            return [dict(m, version=version, positionIds=["111", "222"]) if version else m]
        if "events?" in url:
            return {"events": [{"order_books": [{"symbol": "BTC-UPDOWN-15M-1795700700", "market_id": 13001}]},
                               {"order_books": [{"symbol": "BTC-UPDOWN-15M-1795699800", "market_id": 12999}]},  # already ended
                               {"order_books": [{"symbol": "ETH-UPDOWN-15M-1795700700", "market_id": 13002}]}]}
        if "orderBooks?market_id=13001" in url:
            return {"order_books": [{"symbol": "BTC-UPDOWN-15M-1795700700", "market_id": 13001, "status": status,
                                     "market_type": "binary", "min_base_amount": "5.0000", "taker_fee": "0.0000"}]}
        raise AssertionError(url)
    return http


def test_pm_spender_follows_order_builder():
    assert R.PMLive.spender(types_ns(), 2) == ("exchange_v2", EXV2)
    assert R.PMLive.spender(types_ns(), 3)[0] == "exchange_v3"
    assert R.PMLive.spender(types_ns(), 2, neg_risk=True)[0] == "neg_risk_exchange_v2"


def test_check_mode_reads_everything_places_nothing(tmp_path):
    L, PM = CheckL(), CheckPM()
    res = run(R.account_check(L, PM, R.Ledger("live"), http=fake_http(), now=1795700700 + 100))
    assert res["ok"], res["problems"]
    t = res["lighter_btc15m"]
    assert (t["window"], t["market_id"], t["verdict"]) == (1795700700, 13001, "yes_by_api") and L.registered == [13001]
    assert all(t["checks"].values()) and "first live order" in t["note"]
    assert res["lighter"]["account"]["user_tier_name"] == "Standard" and res["lighter"]["balance"] == 50.0
    assert res["pm"]["allowance"] == dict(spender="exchange_v2", address=EXV2, allowance_usd=None, unlimited=True, ok=True)
    assert res["pm"]["balance"] == 40.0 and res["pm"]["closed_only"] is False
    assert res["pm_client"]["required"] == "1.2.2" and res["pm_client"]["clob_server_version"] == 2
    assert res["reconcile"]["ok"] and res["placed_orders"] == 0 == res["cancelled_orders"]
    assert not L.calls and not PM.calls


def test_check_mode_flags_every_problem(tmp_path):
    L = CheckL(positions={555: 5.0}, orders=[{"market_index": 555, "is_ask": True, "price": "0.5"}], free=3.0)
    PM = CheckPM(allowance="12000000", closed=True, orders=[{"market": "0xabc", "side": "BUY"}],
                 positions=[{"token": "999", "size": 7.0, "slug": "btc-updown-15m-1", "redeemable": False}])
    res = run(R.account_check(L, PM, R.Ledger("live"), http=fake_http(status="inactive"), now=1795700700 + 100))
    assert not res["ok"] and res["lighter_btc15m"]["verdict"] == "no"
    p = " | ".join(res["problems"])
    for want in ("market_active", "balance_for_one_clip", "allowance to exchange_v2 is $12.00", "closed-only", "reconcile:"):
        assert want in p, (want, p)
    assert res["pm"]["allowance"]["allowance_usd"] == 12.0 and res["reconcile"]["ok"] is False
    assert not L.calls and not PM.calls


def test_check_mode_survives_a_venue_error():
    class Broken(CheckPM):
        async def allowance(self):
            raise RuntimeError("503 from CLOB")

    res = run(R.account_check(CheckL(), Broken(), R.Ledger("live"), http=fake_http(), now=1795700700 + 100))
    assert not res["ok"] and any("pm allowance" in x for x in res["problems"]) and res["lighter"]["account"]


def test_check_mode_main_loads_like_live_and_never_prints_a_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdout", sys.stdout)  # build_live wraps stdout/stderr; restore after the test
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    loaded = []

    def secrets(client=None):
        loaded.append(1)
        return {k: (FAKE_KEY if "KEY" in k else f"secret-{k.lower()}-value") for k in R.SSM}

    class LeakyL(CheckL):
        async def account_info(self):  # a venue echoing the key back must still not reach stdout
            return dict(account_type=0, name=f"acct {FAKE_KEY}", user_tier_name="Standard")

    built = {}
    monkeypatch.setattr(R, "verify_pins", lambda: [])
    monkeypatch.setattr(R, "load_secrets", secrets)
    monkeypatch.setattr(R, "LighterLive", lambda sec: built.setdefault("l", (LeakyL(), dict(sec)))[0])
    monkeypatch.setattr(R, "PMLive", lambda sec, red: built.setdefault("p", (CheckPM(), dict(sec)))[0])
    monkeypatch.setattr(R, "OUT_LIVE", tmp_path)
    monkeypatch.setattr(P, "http_json", fake_http())
    monkeypatch.setattr(R.time, "time", lambda: 1795700700 + 100.0)
    rc = R.main(["--mode", "check"])
    out = capsys.readouterr()
    assert loaded == [1] and built["l"][1]["L_API_KEY_PRIVATE_KEY"] == FAKE_KEY  # the same SSM load as live
    res = json.loads(out.out)
    assert rc == 0 and res["ok"] and res["lighter"]["account"]["name"].startswith("acct ")
    for s in (FAKE_KEY, FAKE_KEY[2:], "secret-pm_funder-value"):
        assert s not in out.out and s not in out.err
    assert not list(tmp_path.glob("*.jsonl"))  # check writes no log


def test_check_mode_refuses_when_reused_code_changed(monkeypatch):
    monkeypatch.setattr(R, "verify_pins", lambda: ["rd3_live.py: aaaa != pinned bbbb"])
    monkeypatch.setattr(R, "load_secrets", lambda client=None: (_ for _ in ()).throw(AssertionError("secrets read")))
    with pytest.raises(SystemExit, match="reused code changed"):
        R.main(["--mode", "check"])


# ---------------------------------------------------------------- stale books
@pytest.mark.parametrize("when,venue,age,lag,reason", [
    ("trigger", "pm", 450, 110, "stale_pm"),      # PM book not updated for 450 ms (exchange time)
    ("trigger", "pm", 320, 310, "stale_pm"),      # PM message arrived 310 ms after its exchange timestamp
    ("trigger", "lighter", 150, 3, "stale_lighter"),
    ("trigger", "lighter", 120, 110, "stale_lighter"),
    ("at_250", "pm", 400, 110, "stale_pm"),
    ("at_250", "lighter", 101, 3, "stale_lighter"),
])
@pytest.mark.parametrize("guard", ["log", "skip"])
def test_stale_book(tmp_path, monkeypatch, when, venue, age, lag, reason, guard):
    """Ages and the stale reason are always logged; only STALE_GUARD = "skip" turns them into a skip."""
    monkeypatch.setattr(R, "STALE_GUARD", guard)
    book = (lambda w: w.pbook) if venue == "pm" else (lambda w: w.lbook)

    def at_0(w, now):
        fresh(w, now)
        if when == "trigger":
            stamp(book(w), now, age, lag)

    holder = {}

    def at_250(w):
        if when == "at_250":
            stamp(book(w), holder["loop"].now, age, lag)

    orig = StepLoop.__init__

    def init(self):
        orig(self)
        holder["loop"] = self
    monkeypatch.setattr(StepLoop, "__init__", init)
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, at_250, at_0)
    (p,) = records(tmp_path, "persist")
    assert p["stale"] == reason and p["ok"] is True and p["stale_guard"] == guard  # edge still >= 4c
    a = p["ages"]["trigger" if when == "trigger" else "at_250"][venue]
    assert a["age_ms"] == pytest.approx(age, abs=1.5) and a["lag_ms"] == pytest.approx(lag, abs=1.5)
    if guard == "skip":
        (s,) = records(tmp_path, "skip")
        assert s["reason"] == reason and s["at"] == when and s["limits_ms"] == {"pm": 300, "lighter": 100}
        assert not loop.spawned and pr.busy is None
    else:  # log only: the trigger goes on to execute
        assert not records(tmp_path, "skip") and len(loop.spawned) == 1 and pr.busy == tid


def test_fresh_books_at_the_limits_pass_and_ages_logged(tmp_path, monkeypatch):
    def at_0(w, now):
        stamp(w.pbook, now, 300, 300)
        stamp(w.lbook, now, 100, 100)
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: None, at_0)
    (p,) = records(tmp_path, "persist")
    assert p["stale"] is None and p["ok"] and set(p["ages"]) == {"trigger", "at_250"}
    assert p["ages"]["trigger"]["pm"]["age_ms"] == pytest.approx(300, abs=1.5)
    assert len(loop.spawned) == 1


def test_stale_guard_defaults_to_log():
    assert R.STALE_GUARD == "log"


def test_log_mode_keeps_the_persistence_filter(tmp_path, monkeypatch):
    def at_0(w, now):
        fresh(w, now)
        stamp(w.pbook, now, 900, 110)  # stale PM: logged, not enforced
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: set_book(w.pbook, 0.24, 0.26), at_0)  # edge 3.9c at +250
    (p,) = records(tmp_path, "persist")
    assert p["stale"] == "stale_pm" and p["ok"] is False
    assert [s["reason"] for s in records(tmp_path, "skip")] == ["not_persistent"] and not loop.spawned


def test_book_without_exchange_timestamp_is_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "STALE_GUARD", "skip")

    def at_0(w, now):
        fresh(w, now)
        w.pbook.x = 0
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: None, at_0)
    assert records(tmp_path, "skip")[0]["reason"] == "stale_pm" and not loop.spawned


# ---------------------------------------------------------------- reconcile scope (11-26 operator check)
def test_reconcile_scope_btc15m_blocks_other_markets_warn():
    led = R.Ledger("live")
    led.apply("pm_fill", dict(mode="live", window=1, side="a", token="OURS", shares=5.0, cost=2.0, t_local=time.time()))
    pm = [dict(token="OURS", size=5.0, slug="btc-updown-15m-1"),
          dict(token="T1", size=3.0, slug="btc-updown-15m-1797602400", outcome="Up"),  # foreign BTC 15m -> refuse
          dict(token="T2", size=40.0, slug="will-it-rain-in-tokyo", outcome="Yes"),  # other market -> warn
          dict(token="T3", size=2.0, slug="eth-updown-15m-1795700700"),  # ETH 15m is another market -> warn
          dict(token="T4", size=1.0, slug=""),  # unknown market -> refuse (fail closed)
          dict(token="T5", size=0.0, slug="btc-updown-15m-1")]  # zero size ignored
    lpos = {77: 5.0, 78: -5.0, 79: 1.0}
    syms = {77: "BTC-UPDOWN-15M-1795700700", 78: "ETH-UPDOWN-15M-1795700700", 79: None}
    probs, warns = R.reconcile(led, lpos, [], pm, [], l_symbols=syms)
    assert len(probs) == 4 and len(warns) == 3
    joined = " | ".join(probs)
    for x in ("btc-updown-15m-1797602400", "T4", "77", "79"):
        assert x in joined
    assert all("not blocking" in w for w in warns)
    assert any("will-it-rain" in w for w in warns) and any("ETH-UPDOWN" in w for w in warns)


def test_reconcile_btc15m_before_cutoff_warns_later_blocks():
    led = R.Ledger("live")
    cut = R.BTC15M_EXEMPT_BEFORE  # 2026-11-21 00:00 UTC
    assert cut == 1795219200 and cut % 900 == 0
    pm = [dict(token="OLD", size=5.0, slug="btc-updown-15m-1784142900", outcome="Up"),  # July: settled leftover -> warn
          dict(token="LAST", size=5.0, slug=f"btc-updown-15m-{cut - 900}"),  # last window ending at the cutoff -> warn
          dict(token="UPPER", size=5.0, slug="BTC-UPDOWN-15M-1784142000"),  # case ignored, before cutoff -> warn
          dict(token="FIRST", size=5.0, slug=f"btc-updown-15m-{cut}"),  # first window after the cutoff -> block
          dict(token="ACROSS", size=5.0, slug=f"btc-updown-15m-{cut - 450}"),  # not on a 15m boundary -> block
          dict(token="NOW", size=5.0, slug="btc-updown-15m-1797602400"),  # 2026-12-18 14:00 -> block
          dict(token="YDAY", size=5.0, slug="btc-updown-15m-1797465600"),  # 2026-12-17 00:00, yesterday -> block
          dict(token="UPNOW", size=5.0, slug="BTC-UPDOWN-15M-1797602400"),  # case ignored -> block (was: not blocking)
          dict(token="ZERO", size=5.0, slug="btc-updown-15m-0100000800"),  # implausible ts -> block
          dict(token="ODD", size=5.0, slug="btc-updown-15m-1784142900-x"),  # unparseable BTC 15m -> block
          dict(token="NOSLUG", size=5.0, slug="")]  # unknown -> block
    probs, warns = R.reconcile(led, {}, [], pm, [])
    assert len(probs) == 8 and len(warns) == 3, (probs, warns)
    assert all("ended before 2026-11-21: not blocking" in w for w in warns)
    joined = " | ".join(probs)
    for x in (str(cut), str(cut - 450), "btc-updown-15m-1797602400", "1797465600", "BTC-UPDOWN-15M-1797602400", "0100000800", "1784142900-x", "NOSLUG"):
        assert x in joined, x
    assert R.reconcile(led, {}, [], pm[:1], [dict(id="o")])[0]  # open orders still block
    assert R.btc15m_legacy("btc-updown-15m-1784142900") and not R.btc15m_legacy("eth-updown-15m-1784142900")
    assert not R.btc15m_legacy(None) and not R.btc15m_legacy("btc-updown-15m-abc")


def test_reconcile_probe_own_window_before_cutoff_still_blocks():
    """A first leg whose outcome was ambiguous never reaches ledger.tokens; its window must not be exempted."""
    led = R.Ledger("live")
    e = 1784142900
    led.apply("pm_order", dict(mode="live", id="t1", window=e, side="a", leg="first", attempt=0, status="ambiguous",
                               t_local=time.time()))
    pm = [dict(token="TOK", size=5.0, slug=f"btc-updown-15m-{e}", outcome="Down")]
    probs, warns = R.reconcile(led, {}, [], pm, [])
    assert len(probs) == 1 and f"btc-updown-15m-{e}" in probs[0] and not warns
    # a record of another mode (dry) does not mark the window as the live probe's
    led2 = R.Ledger("live")
    led2.apply("pm_order", dict(mode="dry", id="t1", window=e, status="ambiguous", t_local=time.time()))
    assert R.reconcile(led2, {}, [], pm, [])[0] == []


def test_startup_reconcile_btc15m_before_cutoff_does_not_block(tmp_path):
    pr = make_probe(tmp_path, FakeL(), FakePM(positions=[dict(token="X", size=9.0, slug="btc-updown-15m-1784142900")]))
    run(pr.startup_reconcile())
    rec = records(tmp_path, "reconcile")[-1]
    assert pr.reconcile_failed is None and rec["ok"] is True and any("not blocking" in w for w in rec["warnings"])


def test_startup_reconcile_other_market_positions_do_not_block(tmp_path):
    pr = make_probe(tmp_path, FakeL(positions={91: 2.0}), FakePM(positions=[dict(token="X", size=9.0, slug="us-election-2028")]))
    pr.l_symbols_fn = lambda mids: {m: "ETH-UPDOWN-15M-1" for m in mids}
    run(pr.startup_reconcile())
    rec = records(tmp_path, "reconcile")[-1]
    assert pr.reconcile_failed is None and rec["ok"] is True and len(rec["warnings"]) == 2


# ---------------------------------------------------------------- Data API v2 positions
def v2_pages(pages, reject_zero=False):
    calls = []

    def get(url):
        import urllib.error
        import urllib.parse
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        calls.append((url.split("?")[0], q))
        if reject_zero and q.get("filter_amount") == "0":
            import io
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(
                b'{"error":"filter_amount must be > 0","code":"invalid_request","parameter":"filter_amount"}'))
        if q.get("user") == "0xprotocol":
            import io
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(
                b'{"error":"user is a protocol contract address","code":"invalid_request","parameter":"user"}'))
        i = 0 if "cursor" not in q else int(q["cursor"][1:])
        return pages[i]
    return get, calls


def row(tok, size, slug="btc-updown-15m-1", redeemable=False):
    return dict(proxy_wallet="0xfunder", token_id=tok, condition_id="0xc", current_size=size, slug=slug, title="t", outcome="Up",
                status="OPEN", current_value=size * 0.5, redeemable=redeemable)


def test_pm_positions_v2_paginates_with_user_anchor_and_keeps_dust():
    pages = [dict(data=[row("a", 5.0), row("b", 0.04)], pagination=dict(has_more=True, next_cursor="c1")),
             dict(data=[row("c", 1.0, redeemable=True)], pagination=dict(has_more=True, next_cursor="c2")),
             dict(data=[], pagination=dict(has_more=False, next_cursor=None))]
    get, calls = v2_pages(pages)
    rows, notes = R.pm_positions_v2("0xfunder", get)
    assert [r["token"] for r in rows] == ["a", "b", "c"] and rows[1]["size"] == 0.04 and rows[2]["redeemable"] is True
    assert rows[0] == dict(token="a", condition="0xc", size=5.0, slug="btc-updown-15m-1", title="t", outcome="Up", redeemable=False,
                           value=2.5, status="OPEN")
    assert all(u == "https://data-api.polymarket.com/v2/positions" for u, _ in calls) and len(calls) == 3
    assert all(q["user"] == "0xfunder" and q["filter_type"] == "TOKENS" and q["filter_amount"] == "0" for _, q in calls)
    assert "cursor" not in calls[0][1] and calls[1][1]["cursor"] == "c1" and calls[2][1]["cursor"] == "c2"
    assert notes == []


def test_pm_positions_v2_falls_back_without_filter_and_says_so():
    get, calls = v2_pages([dict(data=[row("a", 5.0)], pagination=dict(has_more=False, next_cursor=None))], reject_zero=True)
    rows, notes = R.pm_positions_v2("0xfunder", get)
    assert len(rows) == 1 and "filter_amount" not in calls[-1][1] and "dust" in notes[0]


def test_pm_positions_v2_other_400_is_reported_not_retried():
    get, calls = v2_pages([])
    with pytest.raises(RuntimeError, match="HTTP 400: user is a protocol contract address"):
        R.pm_positions_v2("0xprotocol", get)
    assert len(calls) == 1


def test_pm_positions_v2_rejects_broken_pagination():
    get, _ = v2_pages([dict(data=[row("a", 1.0)], pagination=dict(has_more=True, next_cursor=None))])
    with pytest.raises(RuntimeError, match="next_cursor"):
        R.pm_positions_v2("0xfunder", get)
    loop_pages = [dict(data=[], pagination=dict(has_more=True, next_cursor="c0"))]
    get, _ = v2_pages(loop_pages)
    with pytest.raises(RuntimeError, match="next_cursor"):
        R.pm_positions_v2("0xfunder", get)


def test_redeem_sweep_uses_v2_rows(tmp_path):
    PM = FakePM(positions=[dict(token="W", size=5.0, value=5.0, redeemable=True, slug="btc-updown-15m-1", title="t"),
                           dict(token="L", size=5.0, value=0.0, redeemable=True, slug="btc-updown-15m-1")])
    pr = make_probe(tmp_path, pm=PM)
    run(pr.redeem_sweep(make_window(pr)))
    (r,) = records(tmp_path, "redeem_due")
    assert [w["token"] for w in r["winners"]] == ["W"] and r["usd"] == 5.0


# ---------------------------------------------------------------- Polymarket API creds: derive first
class FakeClob:
    def __init__(self, derive_ok=True):
        self.calls, self.derive_ok = [], derive_ok

    def derive_api_key(self, nonce=None):
        self.calls.append("derive")
        if not self.derive_ok:
            raise RuntimeError("400 no key")
        return types_ns_creds("k-derived")

    def create_api_key(self, nonce=None):
        self.calls.append("create")
        return types_ns_creds("k-created")

    def create_or_derive_api_key(self, nonce=None):  # the library's order
        self.calls.append("library")
        return self.create_api_key(nonce)


def types_ns_creds(k):
    import types
    return types.SimpleNamespace(api_key=k, api_secret="s", api_passphrase="p")


def test_derive_first_derives_and_never_creates_when_a_key_exists():
    c = FakeClob()
    with R.derive_first(FakeClob):
        cr = c.create_or_derive_api_key()
    assert cr.api_key == "k-derived" and c.calls == ["derive"] and c._probe_creds_source == "derived"
    assert FakeClob.create_or_derive_api_key.__name__ == "create_or_derive_api_key"  # restored


def test_derive_first_creates_only_if_derive_fails():
    c = FakeClob(derive_ok=False)
    with R.derive_first(FakeClob):
        cr = c.create_or_derive_api_key()
    assert cr.api_key == "k-created" and c.calls == ["derive", "create"] and c._probe_creds_source == "created"


def test_derive_first_wraps_the_real_client_class():
    from py_clob_client_v2 import ClobClient
    orig = ClobClient.create_or_derive_api_key
    with R.derive_first(ClobClient):
        assert ClobClient.create_or_derive_api_key is not orig
    assert ClobClient.create_or_derive_api_key is orig


# ---------------------------------------------------------------- sessions closed on exit
def test_main_closes_venues_on_exit_and_on_error(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    closed = []

    class C(CheckL):
        def close(self):
            closed.append("l")

    class D(CheckPM):
        def close(self):
            closed.append("p")

    monkeypatch.setattr(R, "build_live", lambda red: (C(), D()))
    monkeypatch.setattr(R, "OUT_LIVE", tmp_path)
    monkeypatch.setattr(P, "http_json", fake_http())
    monkeypatch.setattr(R.time, "time", lambda: 1795700700 + 100.0)
    R.main(["--mode", "check"])
    assert closed == ["l", "p"]

    async def boom(*a, **k):
        raise RuntimeError("venue down")
    monkeypatch.setattr(R, "account_check", boom)
    with pytest.raises(RuntimeError):
        R.main(["--mode", "check"])
    assert closed == ["l", "p", "l", "p"]


def test_build_live_closes_lighter_if_polymarket_setup_fails(monkeypatch):
    closed = []

    class L:
        def close(self):
            closed.append("l")

    def pm_fails(sec, red):
        raise RuntimeError("clob down")
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    monkeypatch.setattr(R, "verify_pins", lambda: [])
    monkeypatch.setattr(R, "load_secrets", lambda client=None: {k: "x" * 20 for k in R.SSM})
    monkeypatch.setattr(R, "LighterLive", lambda sec: L())
    monkeypatch.setattr(R, "PMLive", pm_fails)
    with pytest.raises(RuntimeError, match="clob down"):
        R.build_live(R.Redactor())
    assert closed == ["l"]


def test_lighter_sdk_api_client_close_leaves_no_unclosed_session():
    """The mechanism BinaryLighterClient.close relies on: the SDK ApiClient built on a loop thread (as Stat_Arb does)
    closes its aiohttp session; no 'Unclosed client session' at garbage collection. No network: no request is made."""
    import gc
    import threading
    import warnings

    import lighter

    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()

    async def build():
        a = lighter.ApiClient(configuration=lighter.Configuration(host="https://example.invalid"))
        lighter.OrderApi(a)
        return a

    a = asyncio.run_coroutine_threadsafe(build(), loop).result(5)
    asyncio.run_coroutine_threadsafe(a.close(), loop).result(5)
    loop.call_soon_threadsafe(loop.stop)
    t.join(5)
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always")
        del a
        gc.collect()
    assert not [w for w in ws if "Unclosed" in str(w.message)]


# ---------------------------------------------------------------- Lighter fee: charged on the fill, not the model
def ltrade(coid, rate, usd, we_bid=True, maker_ask=True, size=5.0, price=0.4):
    return dict(trade_id=1, price=str(price), size=str(size), usd_amount=str(usd), is_maker_ask=maker_ask,
                bid_client_id=coid if we_bid else 99, ask_client_id=99 if we_bid else coid, taker_fee=rate, maker_fee=None)


def test_lighter_fee_charged_reads_rate_times_notional():
    usd, rows = R.lighter_fee_charged([ltrade(7, 4800, 2.0), ltrade(7, 4800, 1.0), ltrade(8, 9999, 9.0)], 7)
    assert usd == pytest.approx(4800 * 3.0 / 1e6) and len(rows) == 2 and rows[0]["role"] == "taker"
    assert R.lighter_fee_charged([ltrade(8, 1, 1.0)], 7) == (None, [])
    # we sold (ask) and the maker was the bid -> we took; a resting maker fill would use maker_fee
    usd, rows = R.lighter_fee_charged([ltrade(7, 3000, 2.0, we_bid=False, maker_ask=False)], 7)
    assert usd == pytest.approx(0.006) and rows[0]["role"] == "taker"


class FeeL(FakeL):
    def __init__(self, trades, **kw):
        super().__init__(**kw)
        self.trades, self.fee_calls = trades, 0

    async def fee_charged(self, mid, coid):
        self.fee_calls += 1
        return self.trades


def test_fee_true_up_books_charged_minus_model_and_logs_both(tmp_path, monkeypatch):
    async def no_sleep(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_sleep)
    L = FeeL([ltrade(1, 4800, 0.95)], results=[("filled", 5.0, 0.19)])  # 5 sh @0.19 -> notional 0.95
    PM = FakePM([("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM)
    w = make_window(pr)

    async def go():
        await pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {})
        await asyncio.gather(*list(pr.tasks))
    run(go())
    (pair,) = records(tmp_path, "pair")
    (f,) = records(tmp_path, "l_fee")
    model = P.fl(0.19) * 5
    charged = 4800 * 0.95 / 1e6
    assert f["fee_model_usd"] == pytest.approx(model) and f["fee_charged_usd"] == pytest.approx(charged) and f["applied"] is True
    assert f["realised_usd"] == pytest.approx(model - charged, abs=1e-8) and f["purpose"] == "entry"
    # the day's realised P&L = the pair at the model fee + the true-up = the pair at the charged fee
    led = R.Ledger("live").replay(tmp_path)
    assert led.realised_today() == pytest.approx(pair["realised_usd"] + model - charged, abs=1e-6)


def test_fee_true_up_nets_out_at_settlement(tmp_path):
    """Pair at the model fee, true-up, settlement: total realised = payout - all costs with the CHARGED Lighter fee."""
    e = 1795606200
    pr = make_probe(tmp_path)
    w = make_window(pr, e=e)
    model, charged = P.fl(0.19) * 5, 0.0040  # the ledger books the model fee in the leg cost (lighter_unit_cost)
    pr.log("l_fill", id="t", window=e, side="a", mode="live", symbol=R.l_symbol(e), market_id=12572, qty=5.0, px=0.19,
           fee_usd_model=model)
    pr.log("pm_fill", id="t", window=e, side="a", mode="live", token="DOWNTOK", shares=5.0, cost=3.8, fee_usd=0.0912)
    locked = (1 - 0.19 - 0.76) * 5 - model - 0.0912
    pr.log("pair", id="t", window=e, side="a", mode="live", qty=5.0, realised_usd=locked)
    pr.log("l_fee", id="t", window=e, side="a", mode="live", realised_usd=model - charged)
    run(pr.probe_settle(w, dict(pm_winner="UP", lighter_outcome=["2", "x"])))
    led = R.Ledger("live").replay(tmp_path)
    total_cost = 5 * 0.19 + charged + 3.8 + 0.0912
    assert led.realised_today() == pytest.approx(5.0 - total_cost, abs=1e-6)
    s = records(tmp_path, "probe_settle")[0]
    assert s["realised_usd"] == pytest.approx(0.0, abs=1e-6)


def test_fee_true_up_not_found_or_implausible_keeps_model(tmp_path, monkeypatch):
    async def no_sleep(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_sleep)
    pr = make_probe(tmp_path, FeeL([]))
    base = dict(id="t", window=1, side="a", mode="live")
    run(pr.lighter_fee_true_up(base, 5, 1, 0.01, "entry"))
    pr2 = make_probe(tmp_path / "b", FeeL([ltrade(1, 4_800_000, 1.0)]))  # 4.8 USD on a 1 USD fill: unit wrong
    run(pr2.lighter_fee_true_up(base, 5, 1, 0.01, "entry"))
    a, = records(tmp_path, "l_fee")
    b, = records(tmp_path / "b", "l_fee")
    assert a["fee_charged_usd"] is None and a["realised_usd"] == 0.0 and pr.lv.fee_calls == 3
    assert b["applied"] is False and b["realised_usd"] == 0.0 and b["fee_charged_usd"] == pytest.approx(4.8)


def test_dry_mode_never_looks_up_lighter_fees(tmp_path):
    L = FeeL([], results=[("filled", 5.0, 0.19)])
    pr = make_probe(tmp_path, L, FakePM([("filled", 5.0, 0.76)]), mode="dry")
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert L.fee_calls == 0 and not records(tmp_path, "l_fee")


# ---------------------------------------------------------------- 11-26 live: "MarketIndex is not valid"
SIGN_PROOF = r"""
import json, sys
sys.path.insert(0, {repo!r})
from lighter.signer_client import SignerClient, get_signer, create_api_key, decode_and_free
from lp_arb import probe as R
priv, pub, err = create_api_key()                      # throwaway keypair, generated locally, never registered
assert err is None and priv and pub
s = SignerClient.__new__(SignerClient)                 # signing only: no ApiClient, no nonce manager, no network
s.signer, s.account_index = get_signer(), 100
assert decode_and_free(s.signer.CreateClient(b"http://127.0.0.1:1", priv.encode(), 304, 4, 100)) is None
out = {{}}
def sign(mid, **over):
    a = R.ioc_order_args(SignerClient, mid, 7, 50000, 45, False)
    a.update(over)
    _, tx, h, e = s.sign_create_order(**a, nonce=R.SIGN_CHECK_NONCE, api_key_index=4)
    return dict(ok=e is None and bool(tx), err=e)
for mid in (12572, 12808, 40000, 2 ** 40, 254, 255, 2 ** 48):
    out[str(mid)] = sign(mid)
out["12808_28day_expiry"] = sign(12808, order_expiry=SignerClient.DEFAULT_28_DAY_ORDER_EXPIRY)  # Stat_Arb's IOC args
# the probe's own sign_check path (BinaryLighterClient.sign_check) on the real signer
cls = R.binary_client_class()
c = cls.__new__(cls)
c._signer = s
c._config = type("C", (), dict(api_key_index=4))()
c.add_market = lambda mid: cls.B.Market(symbol="BTC-UPDOWN-15M-1", market_id=mid, price_decimals=2, size_decimals=4,
                                        min_base_amount=5.0, min_quote_amount=0.0)
out["sign_check_12808"] = c.sign_check(12808, 5.0, 0.5)
print("RESULT" + json.dumps(out))
"""


def test_signer_accepts_binary_market_ids_offline_with_throwaway_key():
    """Item 3: lighter-sdk 1.1.8's signer, a throwaway key, no network (API URL is a closed local port; signing never
    contacts it). Binary-option ids sign; the nil market 255 and > 2^48-1 do not; Stat_Arb's 28-day expiry on an IOC
    is rejected (the second defect behind the first)."""
    import importlib.util
    if importlib.util.find_spec("lighter") is None:
        pytest.skip("lighter SDK not installed (probe-venv only)")
    r = subprocess.run([sys.executable, "-c", SIGN_PROOF.format(repo=str(REPO))], capture_output=True, text=True, timeout=60)
    line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT")), None)
    assert line, r.stderr[-2000:]
    out = json.loads(line[6:])
    for mid in ("12572", "12808", "40000", str(2 ** 40), "254"):
        assert out[mid] == {"ok": True, "err": None}, (mid, out[mid])
    assert out["255"]["err"] == "MarketIndex is not valid" and out[str(2 ** 48)]["err"] == "MarketIndex is not valid"
    assert out["12808_28day_expiry"] == {"ok": False, "err": "OrderExpiry is invalid"}
    assert out["sign_check_12808"] == [True, None]


def test_pinned_lighter_sdk_is_the_binary_capable_one():
    v, commit = R.lighter_sdk_installed()
    if v is None:
        pytest.skip("lighter SDK not installed (probe-venv only)")
    assert (v, commit) == (R.LIGHTER_SDK_VERSION, R.LIGHTER_SDK_COMMIT) == ("1.1.8", "56b3537cd311117a5a665d74db4c2cce7da155de")


def test_live_refuses_an_older_lighter_sdk(monkeypatch):
    monkeypatch.setattr(R, "lighter_sdk_installed", lambda: ("1.1.2", "fd4ee2530f78940cbed3dd80131d0fa66f74ad2a"))
    bad = R.verify_pins()
    assert any("lighter-sdk 1.1.2" in b and "MarketIndex is not valid" in b for b in bad)


class RecSigner:
    """Signer stand-in with the SDK's constants; records create_order / sign_create_order kwargs."""
    ORDER_TYPE_LIMIT, ORDER_TYPE_MARKET = 0, 1
    ORDER_TIME_IN_FORCE_IMMEDIATE_OR_CANCEL, ORDER_TIME_IN_FORCE_GOOD_TILL_TIME, ORDER_TIME_IN_FORCE_POST_ONLY = 0, 1, 2
    DEFAULT_IOC_EXPIRY, DEFAULT_28_DAY_ORDER_EXPIRY = 0, -1

    def __init__(self, err=None):
        self.calls, self.err = [], err

    def create_order(self, **kw):
        self.calls.append(("create_order", kw))
        return (None, None, self.err) if self.err else (object(), "0xtxhash", None)

    def sign_create_order(self, **kw):
        self.calls.append(("sign_create_order", kw))
        return (None, None, None, self.err) if self.err else (14, "{signed}", "h", None)


def binary_client(signer):
    import threading
    cls = R.binary_client_class()
    B = cls.B
    c = cls.__new__(cls)
    mk = B.Market(symbol="BTC-UPDOWN-15M-1795700700", market_id=12808, price_decimals=2, size_decimals=4, min_base_amount=5.0,
                  min_quote_amount=0.0)
    c._signer, c._lock, c._submitted = signer, threading.Lock(), {}
    c._config = type("C", (), dict(api_key_index=4))()
    c.get_markets = lambda: {mk.symbol: mk}
    c.add_market = lambda mid: mk
    c._with_retries = lambda desc, f: f()
    c._run = lambda x: x  # the fake signer returns the result directly (the real one returns a coroutine)
    c._id_gen = type("G", (), dict(next=lambda self: 4242))()
    return c, B


def statarb_available():
    return (R.STATARB_DIR / "statarb" / "exchange" / "lighter_client.py").exists() and __import__("importlib").util.find_spec("lighter")


@pytest.mark.skipif(not statarb_available(), reason="Stat_Arb + lighter SDK not on this machine")
def test_ioc_is_sent_with_nil_expiry_on_the_binary_market():
    sig = RecSigner()
    c, B = binary_client(sig)
    res = c.place_order(B.OrderRequest(symbol="BTC-UPDOWN-15M-1795700700", side=B.OrderSide.SELL, size=5.0, order_type=B.OrderType.IOC,
                                       limit_price=0.45))
    (name, kw), = sig.calls
    assert name == "create_order" and kw == dict(market_index=12808, client_order_index=4242, base_amount=50000, price=45, is_ask=True,
                                                 order_type=0, time_in_force=0, reduce_only=False, trigger_price=0, order_expiry=0)
    assert res.status is B.OrderStatus.NEW and res.exchange_order_id == "0xtxhash"
    # the sign-only check signs exactly the same fields (plus an explicit nonce: no nonce fetch), never create_order
    sig2 = RecSigner()
    c2, _ = binary_client(sig2)
    assert c2.sign_check(12808, 5.0, 0.45, is_ask=True) == (True, None)
    (name2, kw2), = sig2.calls
    assert name2 == "sign_create_order" and kw2.pop("nonce") == R.SIGN_CHECK_NONCE and kw2.pop("api_key_index") == 4
    assert {k: v for k, v in kw2.items() if k != "client_order_index"} == {k: v for k, v in kw.items() if k != "client_order_index"}


@pytest.mark.skipif(not statarb_available(), reason="Stat_Arb + lighter SDK not on this machine")
def test_signer_rejection_is_marked_local():
    import types
    c, B = binary_client(RecSigner(err="MarketIndex is not valid"))
    lv = R.LighterLive.__new__(R.LighterLive)
    lv.c, lv.B = c, B
    w = types.SimpleNamespace(e=1795700700, mid=12808)
    r = run(lv.ioc(w, False, 0.45, 5.0))
    assert r["status"] == "rejected" and r["local"] is True and r["reason"] == "MarketIndex is not valid" and r.get("tx") in (None, "None")
    c2, _ = binary_client(RecSigner(err="21120: not enough margin"))  # a venue rejection: not deterministic-local
    lv.c = c2
    assert run(lv.ioc(w, False, 0.45, 5.0))["local"] is False


@pytest.mark.parametrize("reason,local", [
    ("MarketIndex is not valid", True), ("OrderExpiry is invalid", True), ("BaseAmount should not be less than 1", True),
    ("size 2.0 below market minimum base amount 5.0", True), ("ClientOrderIndex should be unique within the group", True),
    ("21120: not enough margin", False), ("HTTP 429 too many requests", False), (None, False), ("", False)])
def test_local_reject_classifier(reason, local):
    assert R.is_local_reject(reason) is local


# ---------------------------------------------------------------- item 4: deterministic local rejection -> halt once
def test_lighter_local_reject_halts_after_the_first_trigger(tmp_path):
    class Rej(FakeL):
        async def ioc(self, w, is_buy_up, price, size):
            self.calls.append(dict(price=price))
            return dict(venue="lighter", status="rejected", local=True, filled=0.0, reason="MarketIndex is not valid", coid=1,
                        t_send=time.time(), t_ack=time.time())
    L = Rej()
    pr = make_probe(tmp_path, L, FakePM())
    w = make_window(pr)
    run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert pr.halted == "lighter_local_reject"
    (h,) = records(tmp_path, "halt")
    assert h["reason"] == "lighter_local_reject" and h["id"] == "t1" and h["error"] == "MarketIndex is not valid"
    pr.persist.update(t2=True, t3=True)
    pr.on_displayed(w, "t2", "a", 0.19)
    pr.on_displayed(w, "t3", "a", 0.19)
    assert len(L.calls) == 1 and [s["reason"] for s in records(tmp_path, "skip")] == ["halted", "halted"]


def test_venue_rejection_does_not_halt(tmp_path):
    class Rej(FakeL):
        async def ioc(self, w, is_buy_up, price, size):
            self.calls.append(1)
            return dict(venue="lighter", status="rejected", local=False, filled=0.0, reason="21120: not enough margin", coid=1)
    pr = make_probe(tmp_path, Rej(), FakePM())
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert pr.halted is None and not records(tmp_path, "halt")


def test_pm_local_reject_unwinds_then_halts_without_retrying(tmp_path):
    class LocalPM(FakePM):
        async def fak_buy(self, token, price, size):
            self.calls.append(dict(price=price))
            return dict(venue="pm", status="rejected", local=True, shares=0.0, cost=0.0, reason="ValueError('invalid tick size')")
    L = FakeL([("filled", 5.0, 0.19), ("filled", 5.0, 0.17)])
    PM = LocalPM()
    pr = make_probe(tmp_path, L, PM)
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert len(PM.calls) == 1  # no retries
    assert records(tmp_path, "unwind")[0]["qty"] == 5.0 and records(tmp_path, "unhedged")
    assert pr.halted == "pm_local_reject" and records(tmp_path, "halt")[0]["reason"] == "pm_local_reject"


def prep_http(version="v2", ids=("UPTOK", "DOWNTOK")):
    """prepare_window's reads: the two /book metadata calls and the Gamma market (protocol version)."""
    def http(url):
        if "gamma-api" in url:
            return [{"slug": url.split("slug=")[1], "version": version, "positionIds": list(ids)}]
        return {"min_order_size": 5, "tick_size": 0.01, "market": "0xc", "neg_risk": False}
    return http


def test_window_sign_check_failure_halts_before_any_trade(tmp_path, monkeypatch):
    class SignFail(FakeL):
        async def sign_check(self, mid, size=5, price=0.5, is_ask=False):
            return False, "MarketIndex is not valid"
    pr = make_probe(tmp_path, SignFail(), FakePM())
    w = make_window(pr)
    monkeypatch.setattr(P, "http_json", prep_http())
    run(pr.prepare_window(w))
    assert pr.halted == "lighter_sign_reject"
    h = records(tmp_path, "halt")[0]
    assert h["market_id"] == w.mid and "MarketIndex" in h["error"] and records(tmp_path, "meta")[0]["sign_check"] == "MarketIndex is not valid"
    pr.persist["t1"] = True
    pr.on_displayed(w, "t1", "a", 0.19)
    assert not pr.lv.calls and records(tmp_path, "skip")[0]["reason"] == "halted"


def test_window_sign_check_ok_is_logged(tmp_path, monkeypatch):
    class SignOk(FakeL):
        async def sign_check(self, mid, size=5, price=0.5, is_ask=False):
            return True, None
    pr = make_probe(tmp_path, SignOk(), FakePM())
    monkeypatch.setattr(P, "http_json", prep_http())
    run(pr.prepare_window(make_window(pr)))
    assert pr.halted is None and records(tmp_path, "meta")[0]["sign_check"] == "ok"


def test_check_mode_sign_only_step(tmp_path):
    L = CheckL()
    res = run(R.account_check(L, CheckPM(), R.Ledger("live"), http=fake_http(), now=1795700700 + 100))
    sc = res["lighter_btc15m"]["sign_check"]
    assert sc["ok"] is True and sc["submitted"] is False and L.signed == [13001] and res["lighter_btc15m"]["checks"]["signs_ioc"]
    L2 = CheckL()
    L2.sign_result = (False, "MarketIndex is not valid")
    res2 = run(R.account_check(L2, CheckPM(), R.Ledger("live"), http=fake_http(), now=1795700700 + 100))
    assert not res2["ok"] and res2["lighter_btc15m"]["sign_check"]["error"] == "MarketIndex is not valid"
    assert "lighter btc15m not tradable: signs_ioc" in res2["problems"] and not L2.calls


# ---------------------------------------------------------------- item 5: paper simulation labelled in the probe log
def test_paper_records_are_labelled_simulated(tmp_path):
    pr = make_probe(tmp_path)
    pr.log("hedge", id="t", window=1, side="a", hedged=True, pm_px=0.5, qty=50.0, pnl_per_share=0.02)
    pr.log("settle", window=1, pm_winner="UP", paper_pnl_usd=1.0)
    assert not records(tmp_path, "hedge") and not records(tmp_path, "settle")
    (h,) = records(tmp_path, "paper_hedge")
    (s,) = records(tmp_path, "paper_settle")
    assert h["sim"] is True and s["sim"] is True and pr.settled[1]["paper_pnl_usd"] == 1.0  # still drives probe_settle
    led = R.Ledger("live").replay(tmp_path)
    assert led.realised_today() == 0.0  # simulated P&L never enters the probe's ledger


# ================================================================ 2026-12-18: live on the post-NEX venue
# ---------------------------------------------------------------- Protocol V2 signing
def test_pm_protocol_from_gamma():
    toks = ("111", "222")
    assert R.pm_protocol({"slug": "s"}, toks) is False and R.pm_protocol({"version": "v1"}, toks) is False
    assert R.pm_protocol({"version": "v2", "positionIds": ["222", "111"]}, toks) is True
    assert R.pm_protocol({"version": "v2", "positionIds": '["111", "222"]'}, toks) is True  # Gamma has served both shapes
    assert R.pm_protocol({"version": "v2"}, toks) is True
    with pytest.raises(ValueError, match="unknown Polymarket market version"):
        R.pm_protocol({"version": "v3", "slug": "s"}, toks)
    with pytest.raises(ValueError, match="positionIds differ"):
        R.pm_protocol({"version": "v2", "positionIds": ["111", "999"], "slug": "s"}, toks)


def test_v2_order_is_routed_to_exchange_v3_by_the_installed_client():
    from py_clob_client_v2.order_builder.helpers import _resolve_order_routing

    a = R.pm_order_args("111", 0.5, 5.0, True)
    assert a.position_id == "111" and a.token_id is None and a.side == "BUY"
    assert _resolve_order_routing(a, 2) == ("111", 3)  # Exchange V3 whatever the CLOB's /version says
    b = R.pm_order_args("111", 0.5, 5.0, False)
    assert b.token_id == "111" and b.position_id is None and _resolve_order_routing(b, 2) == ("111", 2)


def bare_pm_live(client=None):
    pv = object.__new__(R.PMLive)  # no network, no key: only the order-building path
    pv.v2, pv.c, pv.rd3 = {}, client, None
    return pv


def test_pm_live_signs_per_token_protocol_and_refuses_an_unknown_token():
    built = []

    class C:
        def create_order(self, args):
            built.append(args)
            return "signed"

    pv = bare_pm_live(C())
    pv.set_protocol(("UP", "DOWN"), True)
    assert run(pv.sign_check("UP")) == (True, None)
    assert built[0].position_id == "UP" and built[0].token_id is None and built[0].size == 5.0
    ok, err = run(pv.sign_check("OTHER"))
    assert ok is False and "protocol unknown" in err and len(built) == 1
    r = run(pv.fak_buy("OTHER", 0.5, 5.0))  # never reaches create_order or the venue
    assert r["status"] == "rejected" and r["local"] is True and "protocol unknown" in r["reason"] and len(built) == 1
    pv.set_protocol(("OLD",), False)
    run(pv.sign_check("OLD"))
    assert built[-1].token_id == "OLD" and built[-1].position_id is None


class ProtoPM(FakePM):
    def __init__(self, sign=(True, None), **kw):
        super().__init__(**kw)
        self.proto, self.sign, self.signed = [], sign, []

    def set_protocol(self, toks, v2):
        self.proto.append((tuple(toks), v2))

    async def sign_check(self, token, size=5, price=0.5):
        self.signed.append(token)
        return self.sign


def test_prepare_window_reads_the_protocol_and_sign_checks_the_hedge(tmp_path, monkeypatch):
    PM = ProtoPM()
    pr = make_probe(tmp_path, FakeL(), PM)
    w = make_window(pr)
    pr.meta.clear()
    monkeypatch.setattr(P, "http_json", prep_http("v2"))
    run(pr.prepare_window(w))
    m = records(tmp_path, "meta")[0]
    assert m["pm_v2"] is True and m["pm_sign_check"] == "ok" and pr.halted is None
    assert PM.proto == [(("UPTOK", "DOWNTOK"), True)] and PM.signed == ["UPTOK"]


def test_pm_sign_check_failure_halts_before_any_trade(tmp_path, monkeypatch):
    pr = make_probe(tmp_path, FakeL(), ProtoPM(sign=(False, "ValueError('no tick size')")))
    w = make_window(pr)
    monkeypatch.setattr(P, "http_json", prep_http("v2"))
    run(pr.prepare_window(w))
    assert pr.halted == "pm_sign_reject" and "tick size" in records(tmp_path, "halt")[0]["error"]
    pr.persist["t1"] = True
    pr.on_displayed(w, "t1", "a", 0.19)
    assert not pr.lv.calls and records(tmp_path, "skip")[0]["reason"] == "halted"


def test_unknown_market_version_leaves_the_window_untradable(tmp_path, monkeypatch):
    pr = make_probe(tmp_path, FakeL(), ProtoPM())
    w = make_window(pr)
    pr.meta.clear()
    monkeypatch.setattr(P, "http_json", prep_http("v9"))

    async def no_sleep(s):
        return None
    monkeypatch.setattr(pr, "sleep", no_sleep)
    run(pr.prepare_window(w))
    assert w.e not in pr.meta and not records(tmp_path, "meta")
    assert "unknown Polymarket market version" in records(tmp_path, "error")[0]["err"]
    pr.persist["t1"] = True
    pr.on_displayed(w, "t1", "a", 0.19)
    assert not pr.lv.calls and records(tmp_path, "skip")[0]["reason"] == "meta_not_ready"


def test_meta_without_protocol_is_not_ready(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr)
    del pr.meta[w.e]["pm_v2"]
    pr.persist["t1"] = True
    pr.on_displayed(w, "t1", "a", 0.19)
    assert not pr.lv.calls and records(tmp_path, "skip")[0]["reason"] == "meta_not_ready"


# ---------------------------------------------------------------- a refused hedge order halts
def test_pm_venue_rejection_unwinds_then_halts_without_retrying(tmp_path):
    class RejPM(FakePM):
        async def fak_buy(self, token, price, size):
            self.calls.append(dict(price=price))
            return dict(venue="pm", status="rejected", shares=0.0, cost=0.0, code=400,
                        reason="invalid POLY_1271 signature: signature does not match order hash")
    L = FakeL([("filled", 5.0, 0.19), ("filled", 5.0, 0.17)])
    PM = RejPM()
    pr = make_probe(tmp_path, L, PM)
    w = make_window(pr)
    run(pr.execute(w, "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert len(PM.calls) == 1  # no retries: the same order would be refused the same way
    assert records(tmp_path, "unwind")[0]["qty"] == 5.0 and records(tmp_path, "unhedged")
    h = records(tmp_path, "halt")[0]
    assert pr.halted == "pm_rejected" and h["reason"] == "pm_rejected" and "POLY_1271" in h["error"]
    pr.persist["t2"] = True
    pr.on_displayed(w, "t2", "a", 0.19)
    assert len(L.calls) == 2 and records(tmp_path, "skip")[0]["reason"] == "halted"  # entry + unwind only


def test_pm_lost_race_is_not_a_rejection(tmp_path):
    L = FakeL([("filled", 5.0, 0.19)])
    PM = FakePM([("nofill", 0.0, 0.0), ("filled", 5.0, 0.76)])
    pr = make_probe(tmp_path, L, PM)
    run(pr.execute(make_window(pr), "t1", "a", 0.19, 5.0, "DOWNTOK", {}))
    assert len(PM.calls) == 2 and pr.halted is None and records(tmp_path, "pair") and not records(tmp_path, "halt")


# ---------------------------------------------------------------- Polymarket book: /book snapshots + the socket
def snap(ts, bids, asks, asset="UPTOK"):
    return dict(market="0xc", asset_id=asset, timestamp=str(ts), hash="", bids=[dict(price=str(p), size=str(s)) for p, s in bids],
                asks=[dict(price=str(p), size=str(s)) for p, s in asks], min_order_size="5", tick_size="0.01", neg_risk=False)


def delta(ts, side, price, size, asset="UPTOK"):
    return dict(event_type="price_change", market="0xc", timestamp=str(ts),
                price_changes=[dict(asset_id=asset, side=side, price=str(price), size=str(size))])


def book_probe(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr)
    w.pbook.clear()
    w.pbook.x, w.pm_asof = 0, 0.0
    pr.evaluate = lambda *a: None  # these tests are about the book, not the trigger
    return pr, w


def test_snapshot_replaces_the_book_and_confirms_it_as_of_the_request(tmp_path):
    pr, w = book_probe(tmp_path)
    set_book(w.pbook, 0.40, 0.45)  # whatever the socket had built
    assert pr.pm_asof_ms(w) is None and not pr.pm_confirmed(w)
    pr.on_pm_rest(w, snap(1_000_000, [(0.25, 300), (0.24, 50)], [(0.26, 200)]), t_send=5000.0, t_recv=5000.03)
    assert w.pbook.best() == (0.25, 0.26, 300.0, 200.0) and w.pbook.x == 1_000_000 and w.rest_x == 1_000_000
    assert w.pm_asof == 5000.0  # the request time, not the receive time and not the venue's timestamp
    pr.clock = lambda: 5000.4
    assert pr.pm_asof_ms(w) == 400.0 and pr.pm_confirmed(w)
    pr.clock = lambda: 5000.501
    assert not pr.pm_confirmed(w)
    st = pr.rest_stats()
    assert st["ok"] == 1 and st["rtt_ms"][1] == pytest.approx(30, abs=0.5) and pr.rest["ok"] == 0  # reset after reading
    assert not pr.stats["p_lag"]  # the socket's own lag statistic is not mixed with the snapshots'


def test_late_socket_event_older_than_the_snapshot_is_dropped(tmp_path):
    pr, w = book_probe(tmp_path)
    pr.on_pm_rest(w, snap(2_000, [(0.25, 300)], [(0.26, 200)]), 10.0, 10.02)
    pr.on_pm(w, json.dumps([delta(1_500, "SELL", 0.26, 0)]))  # arrives late: the snapshot already shows the 0.26 ask
    assert w.pbook.best()[1] == 0.26 and pr.rest["ws_dropped"] == 1
    pr.on_pm(w, json.dumps([delta(2_100, "SELL", 0.26, 0), delta(2_100, "SELL", 0.27, 80)]))  # newer: applied
    assert w.pbook.best() == (0.25, 0.27, 300.0, 80.0) and w.pbook.x == 2_100


def test_socket_events_newer_than_a_snapshot_are_replayed_on_top_of_it(tmp_path):
    pr, w = book_probe(tmp_path)
    pr.on_pm(w, json.dumps([dict(snap(900, [(0.25, 300)], [(0.26, 200)]), event_type="book")]))
    pr.on_pm(w, json.dumps([delta(1_000, "BUY", 0.25, 0), delta(1_000, "BUY", 0.24, 70)]))  # bid 0.25 pulled at 1,000
    pr.on_pm(w, json.dumps([delta(1_200, "SELL", 0.26, 0), delta(1_200, "SELL", 0.27, 60)]))  # ask moves up at 1,200
    assert w.pbook.best() == (0.24, 0.27, 70.0, 60.0)
    # a snapshot taken at 1,100 arrives after both: it has the 1,000 change, not the 1,200 one
    pr.on_pm_rest(w, snap(1_100, [(0.24, 70)], [(0.26, 200)]), 20.0, 20.25)
    assert w.pbook.best() == (0.24, 0.27, 70.0, 60.0) and w.pbook.x == 1_200 and w.rest_x == 1_100
    assert pr.rest["ws_ahead"] == 1 and w.pm_asof == 20.0


def test_snapshot_heals_a_delta_the_socket_never_delivered(tmp_path):
    pr, w = book_probe(tmp_path)
    pr.on_pm(w, json.dumps([dict(snap(900, [(0.25, 300)], [(0.26, 200)]), event_type="book")]))
    # the venue pulled the 0.25 bid at 1,000 but that message never arrived; a later one did
    pr.on_pm(w, json.dumps([delta(1_050, "SELL", 0.26, 150)]))
    assert w.pbook.best()[0] == 0.25  # wrong, and the socket alone would never notice
    pr.on_pm_rest(w, snap(1_020, [(0.23, 40)], [(0.26, 200)]), 30.0, 30.02)
    assert w.pbook.best() == (0.23, 0.26, 40.0, 150.0)  # snapshot at 1,020 + the 1,050 delta on top


@pytest.mark.parametrize("bad", [
    dict(snap(1_000, [(0.25, 300)], [(0.26, 200)]), asset_id="DOWNTOK"),  # not the Up token's book
    dict(snap(1_000, [(0.25, 300)], [(0.26, 200)]), timestamp=None),  # cannot be ordered against the socket
    dict(snap(1_000, [(0.25, 300)], [(0.26, 200)]), bids=None),
    {"error": "market not found"}, [], None,
])
def test_unusable_snapshot_changes_nothing_and_confirms_nothing(tmp_path, bad):
    pr, w = book_probe(tmp_path)
    set_book(w.pbook, 0.40, 0.45)
    pr.on_pm_rest(w, bad, 40.0, 40.02)
    assert w.pbook.best()[:2] == (0.40, 0.45) and pr.pm_asof_ms(w) is None and pr.rest["bad"] == 1 and pr.rest["ok"] == 0


def test_snapshot_evaluates_the_paper_trigger(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr)
    seen = []
    pr.evaluate = lambda w_, now, src: seen.append(src)
    pr.on_pm_rest(w, snap(1_000, [(0.25, 300)], [(0.26, 200)]), 50.0, 50.02)
    assert seen == ["pm"]


def test_socket_buffer_is_bounded_in_time(tmp_path):
    pr, w = book_probe(tmp_path)
    for i in range(200):
        pr.on_pm(w, json.dumps([delta(1_000 + 100 * i, "BUY", 0.25, 100 + i)]))
    assert w.ws_buf[-1][0] - w.ws_buf[0][0] <= R.WS_BUF_S * 1000 and len(w.ws_buf) <= 31


# ---------------------------------------------------------------- the gate: no trade on an unconfirmed PM book
def test_trigger_on_a_book_never_confirmed_is_skipped(tmp_path, monkeypatch):
    def at_0(w, now):
        fresh(w, now)
        w.pm_asof = 0.0  # the socket built this book; no snapshot ever stood behind it

    def at_250(w):
        w.pm_asof = 0.0
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, at_250, at_0)
    (p,) = records(tmp_path, "persist")
    assert p["pm_confirmed"] is False and p["ok"] is True  # the edge is there on paper; that is the phantom
    (s,) = records(tmp_path, "skip")
    assert s["reason"] == "pm_unconfirmed" and s["at"] == "trigger" and s["limit_ms"] == 500
    assert not loop.spawned and pr.busy is None and not pr.lv.calls


@pytest.mark.parametrize("when", ["trigger", "at_250"])
def test_snapshot_too_old_at_the_trigger_or_at_250ms_is_skipped(tmp_path, monkeypatch, when):
    holder = {}
    orig = StepLoop.__init__

    def init(self):
        orig(self)
        holder["loop"] = self
    monkeypatch.setattr(StepLoop, "__init__", init)

    def at_0(w, now):
        fresh(w, now)
        if when == "trigger":
            w.pm_asof = now - 0.501

    def at_250(w):
        if when == "at_250":
            w.pm_asof = holder["loop"].now - 0.501
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, at_250, at_0)
    (s,) = records(tmp_path, "skip")
    assert s["reason"] == "pm_unconfirmed" and s["at"] == when and s["asof_ms"][when] == pytest.approx(501, abs=0.2)
    assert not loop.spawned and not pr.lv.calls


def test_snapshot_at_the_limit_passes_and_asof_is_logged(tmp_path, monkeypatch):
    def at_0(w, now):
        fresh(w, now)
        w.pm_asof = now - 0.5
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: None, at_0)
    (p,) = records(tmp_path, "persist")
    assert p["pm_confirmed"] is True and p["ages"]["trigger"]["pm"]["asof_ms"] == pytest.approx(500, abs=0.2)
    assert p["ages"]["at_250"]["pm"]["asof_ms"] == pytest.approx(120, abs=0.2)
    assert not records(tmp_path, "skip") and len(loop.spawned) == 1


def test_snapshot_gone_stale_by_the_send_moment_is_skipped(tmp_path):
    pr = make_probe(tmp_path)
    w = make_window(pr)
    t = [1000.0]
    pr.clock = lambda: t[0]
    w.pm_asof = 999.9
    pr.persist.update(t1=True, t2=True)
    t[0] = 1000.6  # the polls stopped answering between +250 ms and the send
    pr.on_displayed(w, "t1", "a", 0.19)
    (s,) = records(tmp_path, "skip")
    assert s["reason"] == "pm_unconfirmed" and s["at"] == "send" and s["asof_ms"] == pytest.approx(700, abs=0.2)
    assert not pr.lv.calls and pr.busy is None


def test_stale_guard_and_confirmation_are_independent(tmp_path, monkeypatch):
    """STALE_GUARD stays log-only (venue-timestamp ages); the confirmation gate does not depend on it."""
    def at_0(w, now):
        fresh(w, now)
        stamp(w.pbook, now, 900, 110)  # old by the venue's timestamp, but a snapshot was requested 120 ms ago
    pr, w, tid, loop = trigger_then(tmp_path, monkeypatch, lambda w: None, at_0)
    (p,) = records(tmp_path, "persist")
    assert p["stale"] == "stale_pm" and p["pm_confirmed"] is True and not records(tmp_path, "skip") and len(loop.spawned) == 1


# ---------------------------------------------------------------- the poller
def test_poller_feeds_snapshots_survives_errors_and_closes_its_connection(tmp_path):
    pr, w = book_probe(tmp_path)
    w.e, w.end = time.time() - 10, time.time() + 0.45
    calls, closed = [], []

    def fetch(key, token):
        calls.append((key, token))
        if len(calls) == 2:
            raise RuntimeError("GET /book HTTP 502")
        t = time.time()
        return snap(int(t * 1000), [(0.25, 300)], [(0.26, 200)]), t - 0.01, t
    pr.rest_fetch = fetch
    pr.rest_client.close = lambda key=None: closed.append(key)

    async def go():
        await pr.pm_rest_run(w)
    run(go())
    assert len(calls) >= 3 and {k for k, _ in calls} == {(w.e, 0), (w.e, 1)} and {t for _, t in calls} == {"UPTOK"}
    assert pr.rest["err"] == 1 and pr.rest["ok"] == len(calls) - 1 and records(tmp_path, "error")[0]["where"] == "pm_rest"
    assert w.pbook.best()[:2] == (0.25, 0.26) and pr.pm_confirmed(w)
    assert sorted(closed) == [(w.e, 0), (w.e, 1)]
    pr.rest_pool.shutdown(wait=True)


def test_poller_waits_for_the_window_and_stops_with_the_probe(tmp_path):
    pr, w = book_probe(tmp_path)
    w.e, w.end = time.time() + 60, time.time() + 960  # not started: nothing is asked yet
    calls = []
    pr.rest_fetch = lambda key, token: calls.append(key)

    async def go():
        t = asyncio.get_running_loop().create_task(pr.pm_rest_run(w))
        await asyncio.sleep(0.3)
        pr.stop.set()
        await asyncio.wait_for(t, 2)
    run(go())
    assert calls == []


def test_rest_client_keeps_one_connection_per_key_and_drops_it_on_error():
    import http.client
    import http.server
    import threading

    hits = []

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            hits.append((self.client_address[1], self.path, self.headers.get("User-Agent")))
            ok = "token_id=UPTOK" in self.path
            body = json.dumps(snap(123, [(0.25, 300)], [(0.26, 200)]) if ok else {"error": "x"}).encode()
            self.send_response(200 if ok else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = R.PMRest(host=f"127.0.0.1:{srv.server_address[1]}", conn_cls=http.client.HTTPConnection)
        b1, s1, r1 = c.fetch("k", "UPTOK")
        b2, s2, r2 = c.fetch("k", "UPTOK")
        assert b1["asset_id"] == "UPTOK" and s1 <= r1 <= s2 <= r2
        assert hits[0][0] == hits[1][0] and hits[0][1] == "/book?token_id=UPTOK" and hits[0][2] == "lp-arb-probe"  # kept alive
        with pytest.raises(RuntimeError, match="HTTP 404"):
            c.fetch("k", "NOPE")
        assert "k" not in c.conns
        c.fetch("k", "UPTOK")
        assert hits[-1][0] != hits[0][0]  # a new connection after the error
        c.close()
        assert not c.conns
    finally:
        srv.shutdown()


def test_balance_record_carries_the_snapshot_statistics(tmp_path):
    pr, w = book_probe(tmp_path)
    pr.on_pm_rest(w, snap(1_000, [(0.25, 300)], [(0.26, 200)]), 60.0, 60.04)

    async def go():
        t = asyncio.get_running_loop().create_task(pr.balances())
        await asyncio.sleep(0.05)
        pr.stop.set()
        await asyncio.wait_for(t, 2)
    run(go())
    b = records(tmp_path, "balance")[0]["pm_rest"]
    assert b["ok"] == 1 and b["err"] == 0 and b["rtt_ms"] == [40.0, 40.0, 40.0]


# ---------------------------------------------------------------- the Polymarket wallet from env files
def write_env(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


class LighterOnlySSM:
    def __init__(self):
        self.asked = None

    def get_parameters(self, Names, WithDecryption):
        self.asked = sorted(Names)
        return {"Parameters": [{"Name": n, "Value": f"ssm-{n.rsplit('/', 1)[1]}"} for n in Names], "InvalidParameters": []}


def test_pm_wallet_from_env_files_reads_only_named_keys_later_file_wins(tmp_path):
    a = write_env(tmp_path, "a.env", f"# octopus\nPOLY_PK={FAKE_KEY}\nPOLY_SIG_TYPE=1\nALCHEMY_KEY=nope\nPOLY_FUNDER_ADDRESS=0xold\n\nBROKEN LINE\n")
    b = write_env(tmp_path, "b.env", "export POLY_FUNDER_ADDRESS = '0xFunder'\nTELEGRAM_TOKEN=nope\nPOLY_SIG_TYPE=2\n")
    ssm = LighterOnlySSM()
    sec = R.load_secrets(ssm, pm_env_files=[a, b])
    assert ssm.asked == sorted(v for k, v in R.SSM.items() if k.startswith("L_"))  # no Polymarket parameter is read from SSM
    assert sec["PM_PRIVATE_KEY"] == FAKE_KEY and sec["PM_SIGNATURE_TYPE"] == "2" and sec["PM_FUNDER"] == "0xFunder"
    assert sec["L_ACCOUNT_INDEX"] == "ssm-ACCOUNT_INDEX" and "nope" not in sec.values() and "PM_API_KEY" not in sec
    assert set(sec) == set(R.SSM)


def test_pm_wallet_env_files_pass_an_existing_api_key_through(tmp_path):
    a = write_env(tmp_path, "a.env", f"PK={FAKE_KEY}\nPOLY_SIG_TYPE=0\nCLOB_API_KEY=k-1234\nCLOB_API_SECRET=s-1234\nCLOB_API_PASSPHRASE=p-1234\n")
    sec = R.load_secrets(LighterOnlySSM(), pm_env_files=[a])
    assert (sec["PM_API_KEY"], sec["PM_API_SECRET"], sec["PM_API_PASSPHRASE"]) == ("k-1234", "s-1234", "p-1234")
    assert sec["PM_PRIVATE_KEY"] == FAKE_KEY and sec["PM_FUNDER"] == ""  # signature type 0: the key's own address trades


def test_pm_wallet_env_files_fail_closed_without_naming_values(tmp_path):
    a = write_env(tmp_path, "a.env", f"POLY_PK={FAKE_KEY}\n")  # no signature type
    with pytest.raises(RuntimeError) as e:
        R.load_secrets(LighterOnlySSM(), pm_env_files=[a])
    assert "POLY_SIG_TYPE" in str(e.value) and FAKE_KEY not in str(e.value)
    with pytest.raises(FileNotFoundError):  # a wrong path must not fall back to the SSM wallet
        R.load_secrets(LighterOnlySSM(), pm_env_files=[str(tmp_path / "missing.env")])


def test_without_env_files_all_six_parameters_still_come_from_ssm():
    ssm = LighterOnlySSM()
    sec = R.load_secrets(ssm, pm_env_files=[])
    assert ssm.asked == sorted(R.SSM.values()) and set(sec) == set(R.SSM)


def test_pm_live_uses_a_provided_api_key_and_registers_it_for_redaction(monkeypatch):
    import types

    got = {}

    def make_client(cfg):
        got.update(cfg)
        cr = types.SimpleNamespace(api_key=cfg.get("CLOB_API_KEY", "derived-key"), api_secret="s-1234", api_passphrase="p-1234")
        return types.SimpleNamespace(creds=cr, get_address=lambda: "0xEOA", get_version=lambda: 2)
    monkeypatch.setattr(R, "import_rd3", lambda: types.SimpleNamespace(make_client=make_client))
    red = R.Redactor()
    sec = dict(PM_PRIVATE_KEY=FAKE_KEY, PM_SIGNATURE_TYPE="1", PM_FUNDER="0xFunder", PM_API_KEY="k-1234", PM_API_SECRET="s-1234",
               PM_API_PASSPHRASE="p-1234")
    pv = R.PMLive(sec, red)
    assert got["CLOB_API_KEY"] == "k-1234" and got["POLY_PRIVATE_KEY"] == FAKE_KEY and pv.creds_source == "provided"
    assert pv.funder == "0xFunder" and pv.v2 == {} and "k-1234" not in red.scrub("key k-1234 here")
    got.clear()
    pv2 = R.PMLive(dict(PM_PRIVATE_KEY=FAKE_KEY, PM_SIGNATURE_TYPE="1", PM_FUNDER=""), R.Redactor())
    assert "CLOB_API_KEY" not in got and pv2.creds_source is None and pv2.funder == "0xEOA"


# ---------------------------------------------------------------- --mode check on a Protocol V2 market
EXV3 = "0xe3333700cA9d93003F00f0F71f8515005F6c00Aa"


class CheckPMv2(CheckPM):
    def __init__(self, v3_allowance, sign=(True, None), **kw):
        super().__init__(**kw)
        self.v3_allowance, self.sign, self.proto, self.signed = v3_allowance, sign, [], []

    async def allowance(self):
        return dict(balance="40000000", allowances={EXV2: self.al, EXV3: self.v3_allowance})

    def set_protocol(self, toks, v2):
        self.proto.append((tuple(toks), v2))

    async def sign_check(self, token, size=5, price=0.5):
        self.signed.append(token)
        return self.sign


MAXU = str(2**256 - 1)
T_CHECK = 1795700700 + 100  # 2026-11-26, before the maximum-allowance rule


def test_check_mode_v2_market_needs_the_exchange_v3_allowance():
    PM = CheckPMv2(MAXU)
    res = run(R.account_check(CheckL(), PM, R.Ledger("live"), http=fake_http(version="v2"), now=T_CHECK))
    assert res["ok"], res["problems"]
    assert res["pm"]["allowance"] == dict(spender="exchange_v3", address=EXV3, allowance_usd=None, unlimited=True, ok=True)
    assert res["pm_btc15m"]["protocol"].startswith("v2") and res["pm_btc15m"]["sign_check"]["ok"] is True
    assert PM.proto == [(("111", "222"), True)] and PM.signed == ["111"] and not PM.calls  # the Up token; nothing placed
    # unlimited on the CTF exchange only: the hedge order would be refused for allowance
    res0 = run(R.account_check(CheckL(), CheckPMv2("0"), R.Ledger("live"), http=fake_http(version="v2"), now=T_CHECK))
    assert not res0["ok"] and any("allowance to exchange_v3 is $0.00" in p for p in res0["problems"])


def test_check_mode_partial_allowance_is_a_note_until_the_maximum_only_date(monkeypatch):
    PM = CheckPMv2("250000000")  # $250: covers the probe, but not the maximum
    res = run(R.account_check(CheckL(), PM, R.Ledger("live"), http=fake_http(version="v2"), now=T_CHECK))
    assert res["ok"] and any("partial ($250.00)" in n and "2026-12-29" in n for n in res["notes"])
    assert time.gmtime(R.PUSD_MAX_ONLY_FROM)[:4] == (2026, 12, 29, 15)
    monkeypatch.setattr(R, "PUSD_MAX_ONLY_FROM", T_CHECK)  # the same check on the day the rule starts
    late = run(R.account_check(CheckL(), CheckPMv2("250000000"), R.Ledger("live"), http=fake_http(version="v2"), now=T_CHECK))
    assert not late["ok"] and any("partial ($250.00)" in p for p in late["problems"])


def test_check_mode_reports_a_hedge_order_that_cannot_be_signed():
    PM = CheckPMv2(MAXU, sign=(False, "ValueError('bad tick')"))
    res = run(R.account_check(CheckL(), PM, R.Ledger("live"), http=fake_http(version="v2"), now=T_CHECK))
    assert not res["ok"] and any("pm hedge order cannot be signed" in p for p in res["problems"])
    assert res["pm_btc15m"]["sign_check"]["submitted"] is False


def test_check_mode_unknown_protocol_is_a_problem():
    res = run(R.account_check(CheckL(), CheckPMv2(MAXU), R.Ledger("live"), http=fake_http(version="v7"), now=T_CHECK))
    assert not res["ok"] and any("pm market protocol unknown" in p for p in res["problems"]) and res["pm"]["allowance"] is None


def test_snapshot_without_asset_id_is_taken_as_the_requested_token(tmp_path):
    pr, w = book_probe(tmp_path)
    b = snap(1_000, [(0.25, 300)], [(0.26, 200)])
    del b["asset_id"]
    pr.on_pm_rest(w, b, 70.0, 70.03)
    assert w.pbook.best()[:2] == (0.25, 0.26) and w.pm_asof == 70.0 and w.rest_lag == pytest.approx(70_030 - 1_000)
    assert pr.book_ages(w)["pm"]["snap_lag_ms"] == w.rest_lag


# ---------------------------------------------------------------- --mode pmtest
class SelfTestClient:
    def __init__(self, post=None, listed=True, status="CANCELED", matched=0, post_exc=None):
        self.post, self.listed, self.status, self.matched, self.post_exc = post, listed, status, matched, post_exc
        self.posted, self.cancelled = [], []

    def create_order(self, args):
        return args

    def post_order(self, order, order_type, post_only=False):
        self.posted.append((order, str(order_type), post_only))
        if self.post_exc:
            raise self.post_exc
        return self.post if self.post is not None else {"success": True, "status": "live", "orderID": "0xoid"}

    def get_open_orders(self):
        return [{"id": "0xoid"}] if self.listed and self.posted and not self.cancelled else []

    def cancel_order(self, payload):
        self.cancelled.append(payload.orderID)

    def get_order(self, oid):
        return {"status": self.status, "size_matched": str(self.matched)}


def selftest_pv(client, monkeypatch):
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    pv = bare_pm_live(client)

    async def open_orders():
        return client.get_open_orders()
    pv.open_orders = open_orders
    return pv


def test_pmtest_posts_one_post_only_bid_sees_it_and_cancels_it(monkeypatch):
    c = SelfTestClient()
    res = run(R.pm_selftest(selftest_pv(c, monkeypatch), http=fake_http(version="v2"), now=T_CHECK))
    assert res["ok"] and res["placed_orders"] == 1 and res["open_orders_after"] == 0 and res["protocol"].startswith("v2")
    (order, typ, post_only), = c.posted
    assert order.position_id == "111" and order.price == 0.01 and order.size == 5.0 and order.side == "BUY"  # the Up token, V3 routing
    assert post_only is True and "GTC" in typ and c.cancelled == ["0xoid"]
    assert res["roundtrip"]["listed"] is True and res["roundtrip"]["cancelled"] is True


def test_pmtest_reports_a_signature_rejection_and_places_nothing_more(monkeypatch):
    class Rej(Exception):
        status_code, error_msg = 400, "invalid POLY_1271 signature: signature does not match order hash"
    c = SelfTestClient(post_exc=Rej())
    res = run(R.pm_selftest(selftest_pv(c, monkeypatch), http=fake_http(version="v2"), now=T_CHECK))
    assert not res["ok"] and res["placed_orders"] == 0 and "POLY_1271" in res["roundtrip"]["error"] and not c.cancelled


def test_pmtest_fails_if_the_order_stays_open_or_was_hit(monkeypatch):
    c = SelfTestClient(status="LIVE")
    res = run(R.pm_selftest(selftest_pv(c, monkeypatch), http=fake_http(version="v2"), now=T_CHECK))
    assert not res["ok"] and res["roundtrip"]["cancelled"] is False
    c2 = SelfTestClient(matched=5)
    res2 = run(R.pm_selftest(selftest_pv(c2, monkeypatch), http=fake_http(version="v2"), now=T_CHECK))
    assert not res2["ok"] and "was hit" in res2["note"]


def test_pmtest_refuses_when_the_wallet_already_has_open_orders(monkeypatch):
    c = SelfTestClient()
    pv = selftest_pv(c, monkeypatch)

    async def open_orders():
        return [{"id": "someone-elses"}]
    pv.open_orders = open_orders
    res = run(R.pm_selftest(pv, http=fake_http(version="v2"), now=T_CHECK))
    assert not res["ok"] and res["placed_orders"] == 0 and not c.posted and "open order" in res["error"]


def test_pmtest_main_loads_like_live_and_writes_no_log(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    c = SelfTestClient()
    pv = selftest_pv(c, monkeypatch)
    monkeypatch.setattr(R, "build_live", lambda red: (None, pv))
    monkeypatch.setattr(R, "OUT_LIVE", tmp_path)
    monkeypatch.setattr(P, "http_json", fake_http(version="v2"))
    monkeypatch.setattr(R.time, "time", lambda: float(T_CHECK))
    rc = R.main(["--mode", "pmtest"])
    res = json.loads(capsys.readouterr().out)
    assert rc == 0 and res["ok"] and len(c.posted) == 1 and not list(tmp_path.glob("*.jsonl"))


def test_snapshot_older_than_the_one_applied_is_ignored(tmp_path):
    """Two connections can answer out of order; the later-arriving older snapshot must not take the book back."""
    pr, w = book_probe(tmp_path)
    pr.on_pm_rest(w, snap(1_100, [(0.20, 300)], [(0.21, 200)]), 80.10, 80.13)  # requested second, answered first
    pr.on_pm_rest(w, snap(1_000, [(0.25, 300)], [(0.26, 200)]), 80.00, 80.20)  # requested first, answered late
    assert w.pbook.best()[:2] == (0.20, 0.21) and w.rest_x == 1_100 and w.pm_asof == 80.10
    assert pr.rest["old"] == 1 and pr.rest["ok"] == 1
    pr.on_pm_rest(w, snap(1_100, [(0.20, 310)], [(0.21, 200)]), 80.30, 80.33)  # same venue timestamp: applied, confirms
    assert w.pbook.best()[2] == 310.0 and w.pm_asof == 80.30 and pr.rest_stats()["old"] == 1


# ================================================================ pm_first: Polymarket at the trigger, then Lighter
def pm_first_probe(tmp_path, L=None, PM=None, **kw):
    pr = make_probe(tmp_path, L, PM, **kw)
    pr.leg_order = "pm_first"
    return pr


def trig(w, side="a", tid=None, **kw):
    """The paper's trigger record for make_window's books: a = buy Up on Lighter 0.19 / Down on PM 0.75; b = sell Up
    on Lighter 0.15 / buy Up on PM 0.26 (b has no edge on those books; tests of b pass their own prices)."""
    d = dict(id=tid or f"{w.e}-{side}-1", side=side, window=w.e, lighter_px=0.19 if side == "a" else 0.15, lighter_size=500.0,
             pm_px=0.75 if side == "a" else 0.26, pm_size=500.0)
    d.update(kw)
    return d


def fire(pr, w, *trigs):
    async def go():
        for t in trigs:
            pr.on_trigger(w, t)
            await asyncio.gather(*list(pr.tasks))
    run(go())


def test_lighter_limit_is_the_last_price_that_still_locks():
    pm_unit = 0.75 + 0.05 * 0.75 * 0.25
    assert R.lighter_limit("a", 0.19, pm_unit) == 0.23  # 1 - 0.23 - 0.759375 - fee 0.0018 = +0.9c; at 0.24 it is -0.1c
    up_unit = 0.09 + 0.05 * 0.09 * 0.91
    assert R.lighter_limit("b", 0.15, up_unit) == 0.10  # sell Up down to 0.10: 0.10 - 0.0941 - fee 0.0009 = +0.5c
    assert R.lighter_limit("a", 0.30, pm_unit) is None  # nothing locks: 1 - 0.30 - 0.759 < 0
    for side, lpx, unit in (("a", 0.19, pm_unit), ("b", 0.15, up_unit)):
        lim = R.lighter_limit(side, lpx, unit)
        lock = lambda L: ((1 - L) if side == "a" else L) - unit - R.fl(L)  # noqa: E731
        worse = round(lim + 0.01, 2) if side == "a" else round(lim - 0.01, 2)
        assert lock(lim) >= 0 > lock(worse)


def test_pm_first_sizing_and_skip_reasons():
    ok = dict(side="a", lpx=0.19, lsz=500.0, px=0.75, hsz=500.0, pm_rate=0.05, l_min=5.0, pm_min=5.0, open_l=0.0, open_pm=0.0,
              free_l=50.0, free_pm=40.0)
    q, info, why = R.size_pm_first(**ok)
    assert (q, why) == (5.0, None) and info["lighter_limit"] == 0.23 and info["pm_cost"] == pytest.approx(5 * 0.759375, abs=1e-4)
    assert info["lighter_cost"] == pytest.approx(5 * (0.23 + R.fl(0.23)), abs=1e-4)  # reserved at the limit, not the quote
    for change, reason in ((dict(hsz=4.0), "pm_size"), (dict(lsz=4.0), "lighter_size"), (dict(open_pm=27.0), "pm_open_cap"),
                           (dict(open_l=39.5), "lighter_open_cap"), (dict(free_pm=3.0), "pm_balance"), (dict(free_l=1.0), "lighter_balance"),
                           (dict(free_pm=None), "pm_balance"), (dict(lpx=0.30), "no_lock")):
        assert R.size_pm_first(**dict(ok, **change))[2] == reason, change
    # a 4c Polymarket leg needs 25 shares ($1 minimum); the other leg then costs about $24: over the $10 leg cap
    q, info, why = R.size_pm_first(**dict(ok, px=0.04, lpx=0.90))
    assert (q, why, info["q"], info["lighter_limit"]) == (None, "lighter_leg_cost", 25.0, 0.95)


def test_pm_first_buys_polymarket_at_the_trigger_price_then_locks_on_lighter(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    fire(pr, w, trig(w))
    assert PM.calls == [dict(token="DOWNTOK", price=0.75, size=5.0)]  # the trigger's price: no +3c, no wait
    assert L.calls == [dict(is_buy_up=True, price=0.23, size=5.0)]  # limit = break-even; it fills at the quote, 0.19
    (po,) = records(tmp_path, "pm_order")
    assert po["leg"] == "first" and po["status"] == "filled" and po["since_trigger_ms"] < 200 and po["ask"] == 0.75
    (pair,) = records(tmp_path, "pair")
    exp = (1 - 0.19 - 0.75 - R.fl(0.19) - 0.05 * 0.75 * 0.25) * 5
    assert pair["leg_order"] == "pm_first" and pair["pnl_usd"] == pytest.approx(exp, abs=1e-5) and pair["qty"] == 5.0
    assert not records(tmp_path, "unhedged") and not records(tmp_path, "skip") and pr.busy is None and pr.halted is None
    assert pr.ledger.expected() == ({w.mid: 5.0}, {"DOWNTOK": 5.0}) and pr.ledger.test["pairs"] == 1
    assert pr.free["pm"] == pytest.approx(40 - 5 * 0.759375) and pr.free["lighter"] == pytest.approx(50 - 5 * (0.19 + R.fl(0.19)))


def test_pm_first_side_b_sells_up_on_lighter(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.61)]), FakePM([("filled", 5.0, 0.55)])
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr, lbid=0.61, lask=0.63, pbid=0.54, pask=0.55)
    fire(pr, w, trig(w, "b", lighter_px=0.61, pm_px=0.55))
    assert PM.calls == [dict(token="UPTOK", price=0.55, size=5.0)]  # buys Up on Polymarket at its ask
    assert L.calls == [dict(is_buy_up=False, price=0.57, size=5.0)]  # sells Up on Lighter, down to break-even
    pair = records(tmp_path, "pair")[0]
    assert pair["pnl_per_share"] == pytest.approx(0.61 - 0.55 - R.fl(0.61) - 0.05 * 0.55 * 0.45, abs=1e-6) and pair["pnl_per_share"] > 0.04
    assert pr.ledger.expected() == ({w.mid: -5.0}, {"UPTOK": 5.0})


def test_pm_first_no_fill_costs_nothing_and_cools_down(tmp_path):
    L, PM = FakeL(), FakePM([("nofill", 0.0, 0.0), ("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    t = [1000.0]
    pr.clock = lambda: t[0]
    w.pm_asof = 1000.0
    fire(pr, w, trig(w, tid="t1"))
    assert len(PM.calls) == 1 and not L.calls and pr.busy is None and pr.halted is None
    assert pr.free == {"lighter": 50.0, "pm": 40.0} and pr.ledger.open_cost("pm") == 0 and pr.ledger.test == dict(
        attempts=1, fills=0, pairs=0, pair_usd=0.0, pair_sh=0.0, unhedged=0)
    t[0], w.pm_asof = 1001.0, 1001.0
    fire(pr, w, trig(w, tid="t2"))  # 1 s later: still cooling down on this side
    assert len(PM.calls) == 1 and records(tmp_path, "skip")[-1]["reason"] == "pm_cooldown"
    fire(pr, w, trig(w, "b", tid="t3", pm_px=0.26, lighter_px=0.35))  # the other side is not affected (it just needs a lock)
    assert len(PM.calls) == 2
    t[0], w.pm_asof = 1002.1, 1002.1
    L.results.append(("filled", 5.0, 0.19))
    PM.results.append(("filled", 5.0, 0.75))
    fire(pr, w, trig(w, tid="t4"))
    assert len(PM.calls) == 3


def test_pm_first_lighter_quote_gone_holds_the_polymarket_shares(tmp_path, monkeypatch):
    async def no_pause(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_pause)
    L, PM = FakeL([("nofill", 0.0, None)] * 3), FakePM([("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    fire(pr, w, trig(w))
    assert len(L.calls) == 3 and all(c["price"] == 0.23 for c in L.calls)  # 1 + 2 retries, never beyond break-even
    (u,) = records(tmp_path, "unhedged")
    assert u["venue"] == "pm" and u["residual_held"] == 5.0 and u["held_cost_usd"] == pytest.approx(5 * 0.759375, abs=1e-5)
    assert not records(tmp_path, "pair") and not records(tmp_path, "unwind") and pr.halted is None and pr.busy is None
    assert pr.ledger.held_today() == pytest.approx(3.796875) and pr.ledger.test["unhedged"] == 1
    assert pr.ledger.expected() == ({}, {"DOWNTOK": 5.0})


def test_pm_first_partial_lighter_fill_pairs_the_fill_and_holds_the_rest(tmp_path):
    L, PM = FakeL([("filled", 3.0, 0.19)]), FakePM([("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    fire(pr, make_window(pr), trig(make_window(pr)))
    assert len(L.calls) == 1  # 2 shares left: below Lighter's 5-share minimum, nothing more can be sent
    assert records(tmp_path, "pair")[0]["qty"] == 3.0
    u = records(tmp_path, "unhedged")[0]
    assert u["residual_held"] == 2.0 and u["why_residual"] == "below Lighter minimum"


def test_pm_first_held_cap_stops_new_trades_for_the_day(tmp_path, monkeypatch):
    async def no_pause(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_pause)
    L = FakeL([("nofill", 0.0, None)] * 9)
    PM = FakePM([("filled", 5.0, 0.75)] * 4)
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    for i in range(4):
        fire(pr, w, trig(w, tid=f"t{i}"))
    assert len(PM.calls) == 3 and pr.ledger.held_today() == pytest.approx(3 * 3.796875)  # $11.39 >= $10
    assert records(tmp_path, "skip")[-1]["reason"] == "held_cap"
    pr2 = pm_first_probe(tmp_path)  # a restart rebuilds it from the log
    pr2.ledger.replay(tmp_path)
    assert pr2.gate() == "held_cap"


@pytest.mark.parametrize("status,local,reason", [("rejected", False, "pm_rejected"), ("rejected", True, "pm_local_reject"),
                                                 ("ambiguous", False, "pm_ambiguous")])
def test_pm_first_refused_or_ambiguous_first_leg_halts_with_nothing_sent_to_lighter(tmp_path, status, local, reason):
    class BadPM(FakePM):
        async def fak_buy(self, token, price, size):
            self.calls.append(1)
            return dict(venue="pm", status=status, local=local, shares=0.0, cost=0.0, reason="invalid POLY_1271 signature", t_send=time.time())
    L = FakeL()
    pr = pm_first_probe(tmp_path, L, BadPM())
    w = make_window(pr)
    fire(pr, w, trig(w, tid="t1"), trig(w, tid="t2"))
    assert pr.halted == reason and not L.calls and len(pr.pv.calls) == 1
    assert records(tmp_path, "skip")[-1]["reason"] == "halted" and pr.ledger.test["attempts"] == 0


def test_pm_first_lighter_ambiguous_after_a_polymarket_fill_halts(tmp_path):
    L, PM = FakeL([("ambiguous", 0.0, None)]), FakePM([("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    fire(pr, make_window(pr), trig(make_window(pr)))
    h = records(tmp_path, "halt")[0]
    assert pr.halted == "lighter_ambiguous" and h["pm_shares"] == 5.0 and pr.busy is not None
    assert pr.ledger.expected()[1] == {"DOWNTOK": 5.0}  # the open Polymarket leg is in the ledger for the next reconcile


def test_pm_first_lighter_refusal_holds_then_halts(tmp_path):
    class Rej(FakeL):
        async def ioc(self, w, is_buy_up, price, size):
            self.calls.append(1)
            return dict(venue="lighter", status="rejected", local=False, filled=0.0, reason="21120: not enough margin", coid=1)
    pr = pm_first_probe(tmp_path, Rej(), FakePM([("filled", 5.0, 0.75)]))
    fire(pr, make_window(pr), trig(make_window(pr)))
    assert len(pr.lv.calls) == 1 and records(tmp_path, "unhedged")[0]["why_residual"] == "lighter_rejected"
    assert pr.halted == "lighter_rejected" and "margin" in records(tmp_path, "halt")[0]["error"]


@pytest.mark.parametrize("setup,reason", [
    (lambda pr, w: setattr(w, "pm_asof", pr.clock() - 0.6), "pm_unconfirmed"),
    (lambda pr, w: setattr(w, "pm_asof", 0.0), "pm_unconfirmed"),
    (lambda pr, w: pr.meta[w.e].pop("pm_v2"), "meta_not_ready"),
    (lambda pr, w: pr.stop_file.touch(), "kill_switch"),
    (lambda pr, w: setattr(pr.pv, "healthy", False), "pm_http_down"),
    (lambda pr, w: setattr(pr, "busy", "other"), "busy"),
    (lambda pr, w: setattr(pr, "reconcile_failed", ["x"]), "reconcile_fail"),
])
def test_pm_first_refusals_at_the_trigger_send_nothing(tmp_path, setup, reason):
    L, PM = FakeL(), FakePM()
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    setup(pr, w)
    fire(pr, w, trig(w))
    assert not PM.calls and not L.calls and records(tmp_path, "skip")[0]["reason"] == reason


def test_pm_first_needs_the_size_displayed_on_polymarket_at_the_trigger_price(tmp_path):
    pr = pm_first_probe(tmp_path)
    w = make_window(pr)
    fire(pr, w, trig(w, pm_size=4.0))
    assert not pr.pv.calls and records(tmp_path, "skip")[0]["reason"] == "pm_size"


def test_pm_first_trigger_record_starts_the_trade_without_the_500ms_wait(tmp_path, monkeypatch):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    loop = StepLoop()
    monkeypatch.setattr(P.asyncio, "get_running_loop", lambda: loop)
    pr.clock = lambda: loop.now
    t0 = w.e + 100.0
    loop.now = t0
    fresh(w, t0)
    pr.evaluate(w, t0, "lighter")
    (tr,) = records(tmp_path, "trigger")
    loop.run_until(t0 + 0.001)
    assert len(loop.spawned) == 1 and pr.busy == tr["id"]  # decided in the same instant as the trigger
    loop.run_until(t0 + 2, before=lambda t, fn: fresh(w, t))
    (p,) = records(tmp_path, "persist")
    assert p["decides"] is False and p["ok"] is True and not records(tmp_path, "skip")  # +250 ms: measurement only
    assert [c["displayed"] for c in records(tmp_path, "check") if c["at_ms"] == 500] == [True]
    assert len(loop.spawned) == 1  # the paper's +500 ms "fill" starts nothing under pm_first
    kinds = [r["kind"] for r in records(tmp_path)]
    assert kinds.index("trigger") < kinds.index("persist")
    for c in loop.spawned:
        c.close()


def test_pm_first_skip_is_written_after_its_trigger(tmp_path, monkeypatch):
    pr = pm_first_probe(tmp_path)
    w = make_window(pr)
    loop = StepLoop()
    monkeypatch.setattr(P.asyncio, "get_running_loop", lambda: loop)
    pr.clock = lambda: loop.now
    loop.now = w.e + 100.0
    fresh(w, loop.now)
    w.pm_asof = 0.0
    pr.evaluate(w, loop.now, "lighter")
    loop.run_until(loop.now + 0.001)
    kinds = [r["kind"] for r in records(tmp_path)]
    assert kinds == ["trigger", "skip"] and records(tmp_path, "skip")[0]["reason"] == "pm_unconfirmed" and not loop.spawned


# ---------------------------------------------------------------- the test's stop rules
def led(*recs):
    g = R.Ledger("live")
    for kind, r in recs:
        g.apply(kind, dict(r, mode="live", t_local=time.time()))
    return g


def attempts(n, filled):
    return [("pm_order", dict(leg="first", status="filled" if i < filled else "nofill")) for i in range(n)]


def pairs(n, usd):
    return [("pair", dict(leg_order="pm_first", window=1, realised_usd=usd, qty=5.0)) for _ in range(n)]


def test_stop_rule_fill_rate_after_50_attempts():
    assert led(*attempts(49, 0)).stop_rule() is None  # not judged before 50
    assert led(*attempts(50, 4)).stop_rule() == "fill_rate"  # 8%
    assert led(*attempts(50, 5)).stop_rule() is None  # 10%
    assert led(*attempts(200, 19)).stop_rule() == "fill_rate"


def test_stop_rule_pairs_negative_after_20_pairs():
    assert led(*pairs(19, -0.1)).stop_rule() is None
    assert led(*pairs(20, -0.01)).stop_rule() == "pairs_negative"
    assert led(*pairs(19, -0.1), *pairs(1, 2.0)).stop_rule() is None


def test_stop_rule_unhedged_share_after_20_fills():
    un = lambda n: [("unhedged", dict(venue="pm", held_cost_usd=3.8))] * n  # noqa: E731
    assert led(*attempts(19, 19), *un(5)).stop_rule() is None
    assert led(*attempts(20, 20), *un(2)).stop_rule() is None  # exactly 10%
    assert led(*attempts(20, 20), *un(3)).stop_rule() == "unhedged_share"


def test_stop_rules_ignore_the_november_flow_and_other_modes():
    g = led(("pair", dict(window=1, realised_usd=-5.0, qty=5.0)), ("unhedged", dict(qty=5.0, loss_usd=0.3)),
            ("pm_order", dict(attempt=0, status="nofill")))  # no leg / leg_order / venue markers: the 11-26 records
    assert g.test == dict(attempts=0, fills=0, pairs=0, pair_usd=0.0, pair_sh=0.0, unhedged=0)
    d = R.Ledger("live")
    for kind, r in attempts(60, 0):
        d.apply(kind, dict(r, mode="dry", t_local=time.time()))
    assert d.stop_rule() is None


def test_stop_rule_blocks_new_trades_logs_once_and_survives_a_restart(tmp_path):
    PM = FakePM([("nofill", 0.0, 0.0)] * 60)
    pr = pm_first_probe(tmp_path, FakeL(), PM)
    w = make_window(pr)
    t = [1000.0]
    pr.clock = lambda: t[0]
    for i in range(55):
        t[0] += 3.0
        w.pm_asof = t[0]
        fire(pr, w, trig(w, tid=f"t{i}"))
    assert len(PM.calls) == 50 and [s["reason"] for s in records(tmp_path, "skip")] == ["stop_rule"] * 5
    (sr,) = records(tmp_path, "stop_rule")
    assert sr["reason"] == "fill_rate" and sr["attempts"] == 50 and sr["fills"] == 0
    pr2 = pm_first_probe(tmp_path)
    pr2.ledger.replay(tmp_path)
    assert pr2.gate() == "stop_rule"


def test_held_polymarket_shares_are_realised_at_settlement(tmp_path, monkeypatch):
    async def no_pause(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_pause)
    pr = pm_first_probe(tmp_path, FakeL([("nofill", 0.0, None)] * 3), FakePM([("filled", 5.0, 0.75)]))
    w = make_window(pr)
    fire(pr, w, trig(w))
    run(pr.probe_settle(w, dict(window=w.e, pm_winner="DOWN", lighter_outcome=["1", "settled"])))
    s = records(tmp_path, "probe_settle")[0]
    assert s["payout_usd"] == 5.0 and s["realised_usd"] == pytest.approx(5 - 5 * 0.759375, abs=1e-5)  # the Down shares won
    assert pr.ledger.realised_today() == pytest.approx(1.203125, abs=1e-5) and pr.ledger.open_cost("pm") == 0


def test_mark_records_the_bought_token_against_the_later_book(tmp_path):
    pr = pm_first_probe(tmp_path)
    w = make_window(pr, pbid=0.30, pask=0.31)  # Up 0.30 / 0.31 -> Down 0.69 / 0.70
    pr.clock = lambda: w.e + 100.0
    pr.mark(w, "t1", "a", "DOWNTOK", 0.75, True, 5)
    pr.mark(w, "t1", "b", "UPTOK", 0.26, False, 5)
    m1, m2 = records(tmp_path, "mark")
    assert (m1["token_bid"], m1["token_ask"], m1["vs_mid_c"], m1["filled"]) == (0.69, 0.70, -5.5, True)
    assert (m2["token_bid"], m2["token_ask"], m2["vs_mid_c"], m2["filled"]) == (0.30, 0.31, 4.5, False)
    w.pbook.clear()
    pr.mark(w, "t1", "a", "DOWNTOK", 0.75, True, 30)
    assert len(records(tmp_path, "mark")) == 2


def test_pm_keepalive_marks_unhealthy_and_rebuilds_the_connection(monkeypatch):
    import types

    monkeypatch.setattr(R, "PM_KEEPALIVE_S", 0.01)
    seq, resets = iter([None, RuntimeError("timeout"), RuntimeError("timeout"), None]), []
    seen = []

    def get_ok():
        try:
            v = next(seq)
        except StopIteration:
            stop.set()
            return
        if v:
            raise v

    pv = bare_pm_live(types.SimpleNamespace(get_ok=get_ok))
    pv.rd3 = types.SimpleNamespace(reset_http=lambda: resets.append(1))
    stop = None

    async def go():
        nonlocal stop
        stop = asyncio.Event()
        t = asyncio.get_running_loop().create_task(pv.keepalive(stop))
        while not stop.is_set():
            seen.append(pv.healthy)
            await asyncio.sleep(0.002)
        await t
    run(go())
    assert False in seen and pv.healthy is True and resets == [1]  # two failures in a row -> one new connection pool


def test_main_puts_the_kill_switch_in_the_output_folder(tmp_path, monkeypatch):
    made = {}

    class StubProbe:
        def __init__(self, log, mode, stop_at, lighter=None, pm=None, stop_file=None):
            made.update(mode=mode, stop_file=stop_file)

        async def run(self):
            return None
    monkeypatch.setattr(R, "Probe", StubProbe)
    R.main(["--mode", "dry", "--out", str(tmp_path / "live")])
    assert made == dict(mode="dry", stop_file=tmp_path / "live" / "STOP")


def test_default_leg_order_is_pm_first_and_limits_are_the_agreed_ones(tmp_path):
    assert R.LEG_ORDER == "pm_first" and R.Probe(R.ProbeLog(tmp_path, R.Redactor()), "dry").leg_order == "pm_first"
    assert (R.STOP_MIN_ATTEMPTS, R.STOP_MIN_FILL_RATE, R.STOP_MIN_PAIRS, R.STOP_MIN_FILLS, R.STOP_MAX_UNHEDGED) == (50, 0.10, 20, 20, 0.10)
    assert (R.MIN_LOCK, R.MAX_HELD_USD_PER_DAY, R.DAILY_LOSS_CAP_USD, R.MAX_LEG_COST_USD) == (0.0, 10.0, 10.0, 10.0)


# ================================================================ fixes from the independent review of 7bc00b3
def test_window_with_only_a_polymarket_leg_settles_after_a_restart(tmp_path, monkeypatch):
    """Finding 1: the ledger learns the Lighter market id from the pm_fill, so settle_stale can settle a held leg."""
    async def no_pause(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_pause)
    pr = pm_first_probe(tmp_path, FakeL([("nofill", 0.0, None)] * 3), FakePM([("filled", 5.0, 0.75)]))
    w = make_window(pr)
    fire(pr, w, trig(w))
    assert records(tmp_path, "pm_fill")[0]["market_id"] == w.mid and not records(tmp_path, "l_fill")
    pr2 = pm_first_probe(tmp_path)  # the restart: the window is long over and not in pr2.win
    pr2.ledger.replay(tmp_path)
    assert pr2.ledger.win[w.e]["mid"] == w.mid and pr2.ledger.open_cost("pm") == pytest.approx(3.796875)
    asked = []

    def http(url):
        asked.append(url)
        if "gamma" in url:
            return [{"outcomes": '["Up", "Down"]', "outcomePrices": '["0", "1"]', "clobTokenIds": '["UPTOK", "DOWNTOK"]'}]
        return {"order_books": [{"outcome": "1", "status": "settled"}]}
    monkeypatch.setattr(P, "http_json", http)

    async def once(s):
        pr2.stop.set()
    pr2.sleep = once
    run(pr2.settle_stale())
    assert any(f"market_id={w.mid}" in u for u in asked)
    s = records(tmp_path, "probe_settle")[0]
    assert s["pm_winner"] == "DOWN" and s["payout_usd"] == 5.0 and pr2.ledger.open_cost("pm") == 0
    assert pr2.ledger.realised_today() == pytest.approx(5 - 3.796875, abs=1e-5)  # the daily loss cap now sees the result


def test_nothing_is_opened_once_the_probe_is_stopping(tmp_path):
    """Finding 2."""
    L, PM = FakeL(), FakePM()
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)

    async def go():
        pr.stop.set()
        assert pr.gate() == "stopping"
        pr.on_trigger(w, trig(w))
        await asyncio.gather(*list(pr.tasks))
    run(go())
    assert not PM.calls and not L.calls and records(tmp_path, "skip")[0]["reason"] == "stopping"


def test_silent_lighter_socket_blocks_the_polymarket_leg(tmp_path):
    """Finding 4: a stalled Lighter socket must not let a Polymarket fill through that Lighter could never hedge."""
    L, PM = FakeL(), FakePM()
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    t = [5000.0]
    pr.clock = lambda: t[0]
    w.pm_asof = 5000.0
    pr.l_rx = 4994.9  # 5.1 s of silence
    fire(pr, w, trig(w, tid="t1"))
    pr.l_rx = 0.0  # never spoke
    fire(pr, w, trig(w, tid="t2"))
    sk = records(tmp_path, "skip")
    assert [s["reason"] for s in sk] == ["lighter_silent"] * 2 and sk[0]["l_rx_ms"] == pytest.approx(5100, abs=1) and sk[1]["l_rx_ms"] is None
    assert not PM.calls and not L.calls
    pr.on_lighter(json.dumps({"type": "pong"}))  # any message proves the socket is alive
    assert pr.l_rx == 5000.0 and pr.l_rx_ms() == 0.0
    PM.results.append(("nofill", 0.0, 0.0))
    fire(pr, w, trig(w, tid="t3"))
    assert len(PM.calls) == 1 and records(tmp_path, "pm_order")[0]["l_rx_ms"] == 0.0


def test_a_halt_sets_the_kill_switch_so_it_outlives_the_process(tmp_path):
    """Finding 5: after an ambiguous leg an automatic restart must not trade on."""
    class Amb(FakePM):
        async def fak_buy(self, token, price, size):
            return dict(venue="pm", status="ambiguous", shares=0.0, cost=0.0, reason="ReadTimeout", t_send=time.time())
    pr = pm_first_probe(tmp_path, FakeL(), Amb())
    w = make_window(pr)
    assert not pr.stop_file.exists()
    fire(pr, w, trig(w))
    h = records(tmp_path, "halt")[0]
    assert pr.halted == "pm_ambiguous" and pr.stop_file.exists() and h["kill_switch_set"] == str(pr.stop_file)
    pr2 = pm_first_probe(tmp_path, FakeL(), FakePM())  # the restart
    pr2.ledger.replay(tmp_path)
    w2 = make_window(pr2)
    fire(pr2, w2, trig(w2, tid="t2"))
    assert pr2.halted is None and not pr2.pv.calls and records(tmp_path, "skip")[-1]["reason"] == "kill_switch"


def test_reconcile_flags_more_polymarket_shares_than_the_log_bought():
    """Finding 5: an order that ended ambiguous and filled shows up as extra shares on a token the log already knows."""
    g = R.Ledger("live")
    g.apply("pm_fill", dict(mode="live", window=1, side="a", token="DOWNTOK", shares=5.0, cost=3.75, fee_usd=0.05, t_local=time.time()))
    pos = lambda size: [dict(token="DOWNTOK", size=size, slug="btc-updown-15m-1")]  # noqa: E731
    assert R.reconcile(g, {}, [], pos(5.0), []) == ([], [])
    pr, wr = R.reconcile(g, {}, [], pos(10.0), [])
    assert len(pr) == 1 and "size 10.0 > probe ledger 5.0" in pr[0] and not wr
    pr, wr = R.reconcile(g, {}, [], pos(3.0), [])
    assert not pr and "size 3.0 < probe ledger 5.0" in wr[0]


def test_a_hedge_cut_off_by_a_stop_is_recorded_as_held_at_the_next_start(tmp_path):
    """Finding 5 (related): a pm_fill with no pair and no unhedged record after it."""
    pr = pm_first_probe(tmp_path)
    w = make_window(pr)
    pr.log("pm_order", id="t1", window=w.e, side="a", mode="live", leg="first", status="filled")
    pr.log("pm_fill", id="t1", window=w.e, side="a", mode="live", leg="first", token="DOWNTOK", market_id=w.mid, shares=5.0, cost=3.75, fee_usd=0.046875)
    pr2 = pm_first_probe(tmp_path)
    pr2.ledger.replay(tmp_path)
    assert pr2.ledger.unrecorded_held() == [(w.e, 5.0, pytest.approx(3.796875))] and pr2.ledger.held_today() == 0
    pr2.record_unrecorded_held()
    u = records(tmp_path, "unhedged")[0]
    assert u["venue"] == "pm" and u["residual_held"] == 5.0 and "found at start" in u["why_residual"]
    assert pr2.ledger.held_today() == pytest.approx(3.796875) and pr2.ledger.test["unhedged"] == 1
    assert pr2.ledger.unrecorded_held() == []  # recorded once: a second start does not count it again
    pr3 = pm_first_probe(tmp_path)
    pr3.ledger.replay(tmp_path)
    assert pr3.ledger.unrecorded_held() == [] and pr3.ledger.test["unhedged"] == 1


def test_partly_paired_window_counts_only_the_unpaired_shares_as_unrecorded():
    g = R.Ledger("live")
    now = time.time()
    g.apply("pm_fill", dict(mode="live", window=1, side="a", token="D", shares=10.0, cost=7.5, fee_usd=0.0, t_local=now))
    g.apply("l_fill", dict(mode="live", window=1, side="a", qty=6.0, px=0.19, market_id=7, t_local=now))
    assert g.unrecorded_held() == [(1, 4.0, pytest.approx(3.0))]
    g.apply("unhedged", dict(mode="live", window=1, venue="pm", residual_held=4.0, held_cost_usd=3.0, t_local=now))
    assert g.unrecorded_held() == []


def test_check_mode_replays_the_ledger_of_the_out_folder(tmp_path, monkeypatch, capsys):
    """Finding 6."""
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    seen = {}

    async def fake_check(lv, pv, ledger, http=None, now=None):
        seen["tokens"] = set(ledger.tokens)
        return dict(ok=True)
    live = tmp_path / "live"
    live.mkdir()
    (live / "2026-12-18.jsonl").write_text(json.dumps(dict(kind="pm_fill", mode="live", window=1, side="a", token="MYTOK", shares=5.0, cost=3.75,
                                                             t_local=time.time())) + "\n")
    monkeypatch.setattr(R, "build_live", lambda red: (None, None))
    monkeypatch.setattr(R, "account_check", fake_check)
    monkeypatch.setattr(R, "OUT_LIVE", tmp_path / "old-probe-folder")
    assert R.main(["--mode", "check", "--out", str(live)]) == 0 and seen["tokens"] == {"MYTOK"}
    R.main(["--mode", "check"])
    assert seen["tokens"] == set()


def test_polymarket_price_is_the_books_own_not_rounded_to_cents(tmp_path):
    """Finding 10: above 0.96 the tick is finer than 1c."""
    PM = FakePM([("nofill", 0.0, 0.0)])
    pr = pm_first_probe(tmp_path, FakeL(), PM)
    w = make_window(pr, lbid=0.01, lask=0.02, pbid=0.035, pask=0.036)
    fire(pr, w, trig(w, lighter_px=0.02, pm_px=0.965))
    assert PM.calls == [dict(token="DOWNTOK", price=0.965, size=6.0)]  # 6 x 0.965 = 5.79 (5 shares would be 4.825)


def test_env_value_with_an_inline_comment_is_the_bare_key(tmp_path):
    """Finding 11: the redactor must be given the key itself."""
    a = write_env(tmp_path, "a.env", f"POLY_PK={FAKE_KEY} # octopus wallet\nPOLY_SIG_TYPE=1 # proxy\nPOLY_FUNDER_ADDRESS=0xF # funder\n")
    sec = R.load_secrets(LighterOnlySSM(), pm_env_files=[a])
    assert sec["PM_PRIVATE_KEY"] == FAKE_KEY and sec["PM_SIGNATURE_TYPE"] == "1" and sec["PM_FUNDER"] == "0xF"


@pytest.mark.skipif(not statarb_available(), reason="Stat_Arb + lighter SDK not on this machine")
def test_lighter_ioc_is_sent_once_even_when_the_send_times_out():
    """Finding 13: a retry after a timeout could put a second IOC on the book."""
    import types

    class TimeoutSigner(RecSigner):
        def create_order(self, **kw):
            self.calls.append(("create_order", kw))
            raise TimeoutError("read timed out")
    sig = TimeoutSigner()
    c, B = binary_client(sig)
    c._with_retries = lambda desc, f: (_ for _ in ()).throw(AssertionError("the IOC went through the retry helper"))
    lv = R.LighterLive.__new__(R.LighterLive)
    lv.c, lv.B = c, B
    r = run(lv.ioc(types.SimpleNamespace(e=1795700700, mid=12808), True, 0.45, 5.0))
    assert len(sig.calls) == 1 and r["status"] == "ambiguous" and "timed out" in r["reason"]


# ================================================================ fixes from the independent review of 529cc18
@pytest.mark.parametrize("px,q0,q", [
    (0.75, 5, 5), (0.26, 5, 5), (0.99, 5, 5),  # 0.01 tick: any whole size
    (0.975, 5, 6), (0.035, 29, 30), (0.965, 5, 6), (0.97, 5, 5), (0.001, 1000, 1000),  # 0.001 tick: next size with a cent amount
    (0.961, 5, 10), (0.9655, 5, 20),  # 961/1000: multiples of 10 shares; a 1e-4 price: multiples of 20
])
def test_cents_clip_gives_a_two_decimal_usdc_amount(px, q0, q):
    """Finding 1 of the review of 529cc18."""
    got = R.cents_clip(q0, px, extra=200)
    assert got == q and round(got * px * 100, 9) == round(got * px * 100) and got >= q0


def test_cents_clip_gives_up_beyond_the_extra_shares():
    assert R.cents_clip(5, 0.961, extra=4) is None  # 10 shares would be needed
    assert R.cents_clip(5, 0.961) == 10.0


def test_pm_first_sizing_on_a_fine_tick():
    ok = dict(side="a", lpx=0.01, lsz=500.0, px=0.975, hsz=500.0, pm_rate=0.05, l_min=5.0, pm_min=5.0, open_l=0.0, open_pm=0.0,
              free_l=50.0, free_pm=40.0)
    q, info, why = R.size_pm_first(**ok)
    assert (q, info["q_min"], why) == (6.0, 5.0, None)  # 6 x 0.975 = 5.85
    assert R.size_pm_first(**dict(ok, hsz=5.0))[2] == "pm_size"  # the bigger clip must be displayed too
    q, info, why = R.size_pm_first(**dict(ok, px=0.9655))  # 20 shares: over the $10 leg cap
    assert (q, info["q"], why) == (None, 20.0, "pm_leg_cost")
    q, info, why = R.size_pm_first(**dict(ok, px=0.0137, lpx=0.95, side="b"))  # 137/10000: 100 shares, beyond 20 extra
    assert (q, why) == (None, "pm_amount_precision")


def test_pm_first_order_on_a_fine_tick_is_sent_with_a_cent_amount(tmp_path):
    PM = FakePM([("nofill", 0.0, 0.0)])
    pr = pm_first_probe(tmp_path, FakeL(), PM)
    w = make_window(pr, lbid=0.005, lask=0.01, pbid=0.025, pask=0.03)
    fire(pr, w, trig(w, lighter_px=0.01, pm_px=0.975))
    (c,) = PM.calls
    assert c["price"] == 0.975 and c["size"] == 6.0 and round(c["price"] * c["size"], 2) == 5.85


def test_estimated_polymarket_cost_is_priced_at_the_limit(tmp_path):
    """Finding 2 of the review of 529cc18: a partly read fill cost must not loosen the Lighter limit."""
    class EstPM(FakePM):
        async def fak_buy(self, token, price, size):
            self.calls.append(dict(price=price, size=size))
            return dict(venue="pm", status="filled", shares=5.0, cost=2.0, cost_est=True, order_id="o1", t_send=time.time(), t_ack=time.time())
    L = FakeL([("filled", 5.0, 0.19)])
    pr = pm_first_probe(tmp_path, L, EstPM())
    w = make_window(pr)
    fire(pr, w, trig(w))  # the order's limit is 0.75; only $2.00 of trades could be read (0.40 a share)
    f = records(tmp_path, "pm_fill")[0]
    assert f["cost_est"] is True and f["cost_reported"] == 2.0 and f["cost"] == pytest.approx(3.75) and f["px"] == pytest.approx(0.75)
    assert L.calls[0]["price"] == R.lighter_limit("a", 0.19, 0.75 + 0.05 * 0.75 * 0.25) == 0.23  # not the 0.40-based 0.58
    assert R.lighter_limit("a", 0.19, 0.40 + 0.05 * 0.40 * 0.60) > 0.5
    assert records(tmp_path, "pair")[0]["pm_px"] == pytest.approx(0.75)
    assert pr.ledger.open_cost("pm") == pytest.approx(3.75 + 5 * 0.05 * 0.75 * 0.25)


def test_exact_polymarket_cost_is_kept_as_reported(tmp_path):
    L, PM = FakeL([("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.74)])  # filled 1c better than the limit
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    fire(pr, w, trig(w))
    f = records(tmp_path, "pm_fill")[0]
    assert f["cost_est"] is False and f["px"] == pytest.approx(0.74)
    # the better fill would allow 0.24; the limit stays at the 0.23 the leg cost was checked on (review of 9f5a195)
    assert R.lighter_limit("a", 0.19, 0.74 + 0.05 * 0.74 * 0.26) == 0.24 and L.calls[0]["price"] == 0.23


@pytest.mark.parametrize("sig,funder,ok", [("1", "", False), ("2", "", False), ("3", "", False), ("1", "0xF", True), ("0", "", True)])
def test_env_wallet_needs_a_funder_unless_signature_type_is_0(tmp_path, sig, funder, ok):
    """Note 8 of the review of 529cc18."""
    a = write_env(tmp_path, "a.env", f"POLY_PK={FAKE_KEY}\nPOLY_SIG_TYPE={sig}\n" + (f"POLY_FUNDER_ADDRESS={funder}\n" if funder else ""))
    if ok:
        assert R.load_secrets(LighterOnlySSM(), pm_env_files=[a])["PM_FUNDER"] == funder
    else:
        with pytest.raises(RuntimeError, match="POLY_FUNDER_ADDRESS must be set") as e:
            R.load_secrets(LighterOnlySSM(), pm_env_files=[a])
        assert FAKE_KEY not in str(e.value)


# ================================================================ fixes from the independent review of 9f5a195
class OverfillPM(FakePM):
    """Polymarket fills more shares than ordered at a better price (cost <= size x limit, as fill_within_order allows)."""

    def __init__(self, shares, cost):
        super().__init__()
        self.sh, self.c = shares, cost

    async def fak_buy(self, token, price, size):
        self.calls.append(dict(token=token, price=price, size=size))
        return dict(venue="pm", status="filled", shares=self.sh, cost=self.c, order_id="o1", t_send=time.time(), t_ack=time.time())


def test_overfill_is_hedged_only_up_to_the_checked_clip_at_the_checked_limit(tmp_path):
    """Finding 1 of the review of 9f5a195: 5.35 shares for $3.745 (0.70 each) on a 5-share order at 0.75."""
    L = FakeL([("filled", 5.0, 0.19)])
    pr = pm_first_probe(tmp_path, L, OverfillPM(5.35, 3.745))
    w = make_window(pr)
    fire(pr, w, trig(w))
    assert L.calls == [dict(is_buy_up=True, price=0.23, size=5.0)]  # not 5.35 at the looser 0.28
    assert R.lighter_limit("a", 0.19, 0.70 + 0.05 * 0.70 * 0.30) == 0.28  # what the unguarded code would have sent
    (pair,) = records(tmp_path, "pair")
    assert pair["qty"] == 5.0 and pair["pnl_usd"] >= 0
    (u,) = records(tmp_path, "unhedged")
    assert u["excess"] is True and u["qty"] == 0.35 and u["checked_qty"] == 5.0 and u["pm_shares"] == 5.35
    assert pr.ledger.test["unhedged"] == 0 and u["held_cost_usd"] > 0 and pr.ledger.held_today() == pytest.approx(u["held_cost_usd"])
    assert pr.ledger.unrecorded_held() == []  # the excess is recorded, so a restart does not record it again
    pr2 = pm_first_probe(tmp_path)
    pr2.ledger.replay(tmp_path)
    assert pr2.ledger.test["unhedged"] == 0 and pr2.ledger.held_today() == pytest.approx(u["held_cost_usd"])


def test_large_overfill_cannot_push_the_lighter_leg_past_its_checked_cost(tmp_path):
    """px 0.10 filled at 0.05 would be 20 shares and up to ~$19 on Lighter; the hedge stays at the checked 10 shares."""
    L = FakeL([("filled", 10.0, 0.85)])
    pr = pm_first_probe(tmp_path, L, OverfillPM(20.0, 1.0))
    w = make_window(pr, lbid=0.84, lask=0.85, pbid=0.89, pask=0.90)
    fire(pr, w, trig(w, lighter_px=0.85, pm_px=0.10))
    (po,) = records(tmp_path, "pm_order")
    q, chk = po["sizing"]["q"], po["sizing"]["lighter_limit"]
    assert q == 10.0 and L.calls == [dict(is_buy_up=True, price=chk, size=10.0)]
    assert 10.0 * R.lighter_unit_cost("a", chk) == pytest.approx(po["sizing"]["lighter_cost"], abs=1e-4)
    assert po["sizing"]["lighter_cost"] <= R.MAX_LEG_COST_USD
    u = records(tmp_path, "unhedged")
    assert [x.get("excess") for x in u] == [True] and u[0]["qty"] == 10.0 and pr.ledger.test["unhedged"] == 0


def test_missed_hedge_and_excess_are_recorded_separately(tmp_path, monkeypatch):
    async def no_pause(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_pause)
    L = FakeL([("nofill", 0.0, None)] * 3)
    pr = pm_first_probe(tmp_path, L, OverfillPM(5.35, 3.745))
    w = make_window(pr)
    fire(pr, w, trig(w))
    assert all(c["size"] == 5.0 for c in L.calls) and len(L.calls) == 3
    miss, ex = records(tmp_path, "unhedged")
    assert (miss.get("excess"), miss["qty"], ex["excess"], ex["qty"]) == (None, 5.0, True, 0.35)
    assert pr.ledger.test["unhedged"] == 1 and pr.ledger.held_today() == pytest.approx(miss["held_cost_usd"] + ex["held_cost_usd"])
    assert pr.ledger.unrecorded_held() == []


# ================================================================ fixes from the independent review of 175604c
def test_each_lighter_hedge_order_is_announced_before_it_is_sent(tmp_path, monkeypatch):
    async def no_pause(s):
        return None
    monkeypatch.setattr(R.asyncio, "sleep", no_pause)
    L, PM = FakeL([("nofill", 0.0, None), ("filled", 5.0, 0.19)]), FakePM([("filled", 5.0, 0.75)])
    pr = pm_first_probe(tmp_path, L, PM)
    w = make_window(pr)
    fire(pr, w, trig(w))
    seq = [(r["kind"], r.get("attempt")) for r in records(tmp_path) if r["kind"] in ("l_intent", "l_order")]
    assert seq == [("l_intent", 0), ("l_order", 0), ("l_intent", 1), ("l_order", 1)]
    i0 = records(tmp_path, "l_intent")[0]
    assert (i0["size"], i0["limit"], i0["market_id"], i0["symbol"]) == (5.0, 0.23, w.mid, R.l_symbol(w.e))
    assert pr.ledger.unresolved_intents() == [] and R.Ledger("live").replay(tmp_path).unresolved_intents() == []


def cut_off_log(tmp_path, pr, w, ambiguous=False):
    """A Polymarket fill, then a Lighter hedge order announced and never answered (a stop), or answered ambiguous."""
    pr.log("pm_order", id="t1", window=w.e, side="a", mode="live", leg="first", status="filled")
    pr.log("pm_fill", id="t1", window=w.e, side="a", mode="live", leg="first", token="DOWNTOK", market_id=w.mid, shares=5.0,
           cost=3.75, fee_usd=0.046875)
    pr.log("l_intent", id="t1", window=w.e, side="a", mode="live", purpose="hedge", attempt=0, size=5.0, limit=0.23,
           market_id=w.mid, symbol=R.l_symbol(w.e))
    if ambiguous:
        pr.log("l_order", id="t1", window=w.e, side="a", mode="live", purpose="hedge", attempt=0, status="ambiguous", coid=7)


def restarted(tmp_path, mode="dry"):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = mode
    pr.ledger.replay(tmp_path)
    run(pr.start_checks())
    return pr


@pytest.mark.parametrize("ambiguous", [False, True])
def test_a_lighter_order_of_unknown_outcome_blocks_the_next_start(tmp_path, ambiguous):
    """Finding 1 of the review of 175604c: the gap must not be booked as a held Polymarket leg."""
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    w = make_window(pr)
    cut_off_log(tmp_path, pr, w, ambiguous)
    pr2 = restarted(tmp_path, "dry")  # dry: no venue reconcile, only the log
    pr2.ledger = R.Ledger("live").replay(tmp_path)
    pr2.mode = "live"
    pr2.reconcile_failed = None
    pr2.startup_reconcile = lambda: asyncio.sleep(0)  # the venue shows nothing: the Lighter market has settled
    run(pr2.start_checks())
    assert pr2.reconcile_failed and "id t1 attempt 0" in pr2.reconcile_failed[-1] and pr2.gate() == "reconcile_fail"
    assert not records(tmp_path, "unhedged") and pr2.ledger.held_today() == 0  # no gap booked as held
    rf = records(tmp_path, "reconcile_fail")[-1]
    assert rf["pending"][0]["limit"] == 0.23 and "--mode resolve" in rf["note"]


def test_resolve_a_filled_order_then_the_start_is_clean_and_pnl_is_right(tmp_path):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    w = make_window(pr)
    cut_off_log(tmp_path, pr, w)
    res = R.resolve_intent(tmp_path, "t1", 0, 5.0, 0.19)
    assert res["ok"] and res["still_unresolved"] == []
    f = records(tmp_path, "l_fill")[-1]
    assert (f["qty"], f["px"], f["market_id"], f["resolved_by_operator"]) == (5.0, 0.19, w.mid, True)
    led = R.Ledger("live").replay(tmp_path)
    assert led.unresolved_intents() == [] and led.unrecorded_held() == [] and led.expected() == ({w.mid: 5.0}, {"DOWNTOK": 5.0})
    pr2 = pm_first_probe(tmp_path)
    pr2.mode, pr2.ledger = "live", led
    pr2.startup_reconcile = lambda: asyncio.sleep(0)
    run(pr2.start_checks())
    assert not pr2.reconcile_failed and not records(tmp_path, "unhedged")
    # settled with both legs: Down wins -> the true result, not the Polymarket leg alone
    run(pr2.probe_settle(w, dict(window=w.e, pm_winner="DOWN", lighter_outcome=["1", "settled"])))  # "1" = Down on Lighter
    s = records(tmp_path, "probe_settle")[-1]
    assert s["realised_usd"] == pytest.approx(5 - 3.796875 - 5 * R.lighter_unit_cost("a", 0.19), abs=1e-5)


def test_resolve_an_unfilled_order_then_the_gap_is_held(tmp_path):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    w = make_window(pr)
    cut_off_log(tmp_path, pr, w, ambiguous=True)
    assert R.resolve_intent(tmp_path, "t1", 0, 0.0)["ok"]
    assert not [r for r in records(tmp_path, "l_fill")]
    led = R.Ledger("live").replay(tmp_path)
    assert led.unresolved_intents() == [] and led.unrecorded_held() == [(w.e, 5.0, pytest.approx(3.796875))]
    pr2 = pm_first_probe(tmp_path)
    pr2.mode, pr2.ledger = "live", led
    pr2.startup_reconcile = lambda: asyncio.sleep(0)
    run(pr2.start_checks())
    assert not pr2.reconcile_failed and records(tmp_path, "unhedged")[0]["residual_held"] == 5.0


@pytest.mark.parametrize("args,err", [
    (("t9", 0, 0.0, None), "no unresolved Lighter order"),
    (("t1", 1, 0.0, None), "no unresolved Lighter order"),
    (("t1", 0, 6.0, 0.19), "between 0 and the order's size"),
    (("t1", 0, 5.0, None), "--px"),
    (("t1", 0, 5.0, 1.2), "--px"),
])
def test_resolve_refuses_wrong_answers_and_writes_nothing(tmp_path, args, err):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    cut_off_log(tmp_path, pr, make_window(pr))
    n = len(records(tmp_path))
    res = R.resolve_intent(tmp_path, *args)
    assert not res["ok"] and err in res["error"] and len(records(tmp_path)) == n


def test_resolve_twice_is_refused(tmp_path):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    cut_off_log(tmp_path, pr, make_window(pr))
    assert R.resolve_intent(tmp_path, "t1", 0, 0.0)["ok"]
    assert not R.resolve_intent(tmp_path, "t1", 0, 5.0, 0.19)["ok"]


def test_resolve_mode_needs_no_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    cut_off_log(tmp_path, pr, make_window(pr))
    monkeypatch.setattr(R, "build_live", lambda red: (_ for _ in ()).throw(AssertionError("resolve must not load secrets")))
    assert R.main(["--mode", "resolve", "--out", str(tmp_path), "--id", "t1", "--attempt", "0", "--filled", "0"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    with pytest.raises(SystemExit):
        R.main(["--mode", "resolve", "--out", str(tmp_path), "--id", "t1"])


def test_dry_records_never_block_a_live_start(tmp_path):
    pr = pm_first_probe(tmp_path)  # dry mode
    cut_off_log(tmp_path, pr, make_window(pr))  # these records say mode live; rewrite as dry
    for f in tmp_path.glob("*.jsonl"):
        rows = [json.loads(x) for x in f.read_text().splitlines() if x]
        f.write_text("".join(json.dumps(dict(r, mode="dry") if r.get("mode") == "live" else r) + "\n" for r in rows))
    assert R.Ledger("live").replay(tmp_path).unresolved_intents() == []
    assert R.Ledger("dry").replay(tmp_path).unresolved_intents() != []


def test_side_b_overfill_is_clamped_to_the_checked_limit(tmp_path):
    """Note 3 of the review of 175604c: sell Up on Lighter at 0.60, buy Up on Polymarket at 0.50, 5.5 shares for $2.50."""
    L = FakeL([("filled", 5.0, 0.60)])
    pr = pm_first_probe(tmp_path, L, OverfillPM(5.5, 2.50))
    w = make_window(pr, lbid=0.60, lask=0.62, pbid=0.49, pask=0.50)
    fire(pr, w, trig(w, "b", lighter_px=0.60, pm_px=0.50))
    chk = records(tmp_path, "pm_order")[0]["sizing"]["lighter_limit"]
    assert chk == 0.52 and R.lighter_limit("b", 0.60, 2.50 / 5.5 * (1 + 0.05 * (1 - 2.50 / 5.5))) < chk
    assert L.calls == [dict(is_buy_up=False, price=0.52, size=5.0)]
    (u,) = records(tmp_path, "unhedged")
    assert u["excess"] is True and u["qty"] == 0.5 and pr.halted is None


def test_estimated_cost_on_an_overfill_is_bounded_by_what_the_order_could_spend(tmp_path):
    """Note 2 of the review of 175604c: at most q x limit, not shares x limit."""
    class EstOver(FakePM):
        async def fak_buy(self, token, price, size):
            self.calls.append(dict(price=price, size=size))
            return dict(venue="pm", status="filled", shares=5.35, cost=3.00, cost_est=True, order_id="o1", t_send=time.time(), t_ack=time.time())
    pr = pm_first_probe(tmp_path, FakeL([("filled", 5.0, 0.19)]), EstOver())
    w = make_window(pr)
    fire(pr, w, trig(w))
    f = records(tmp_path, "pm_fill")[0]
    assert f["cost"] == pytest.approx(3.75) and f["cost_reported"] == 3.0  # not 5.35 x 0.75 = 4.0125


# ================================================================ fixes from the independent review of 5d5a7e1
def test_a_refusing_process_does_not_settle_a_window_with_an_unknown_lighter_order(tmp_path):
    """Finding 1: settle, then resolve, then replay must not lose the Lighter leg. The settle is deferred instead."""
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    w = make_window(pr)
    cut_off_log(tmp_path, pr, w)
    pr2 = pm_first_probe(tmp_path)  # the restarted process that refuses
    pr2.mode, pr2.ledger = "live", R.Ledger("live").replay(tmp_path)
    pr2.startup_reconcile = lambda: asyncio.sleep(0)
    run(pr2.start_checks())
    assert pr2.reconcile_failed
    run(pr2.probe_settle(w, dict(window=w.e, pm_winner="DOWN", lighter_outcome=["1", "settled"])))
    assert not records(tmp_path, "probe_settle") and records(tmp_path, "settle_deferred")[0]["window"] == w.e
    assert w.e in pr2.ledger.win  # legs stay open
    # the operator resolves (with the service stopped), the next start settles with both legs
    pr2_pid = tmp_path / R.PID_FILE
    assert not pr2_pid.exists()
    assert R.resolve_intent(tmp_path, "t1", 0, 5.0, 0.19)["ok"]
    pr3 = pm_first_probe(tmp_path)
    pr3.mode, pr3.ledger = "live", R.Ledger("live").replay(tmp_path)
    pr3.startup_reconcile = lambda: asyncio.sleep(0)
    run(pr3.start_checks())
    assert not pr3.reconcile_failed
    run(pr3.probe_settle(w, dict(window=w.e, pm_winner="DOWN", lighter_outcome=["1", "settled"])))
    s = records(tmp_path, "probe_settle")[-1]
    true = 5 - 3.796875 - 5 * R.lighter_unit_cost("a", 0.19)
    assert s["realised_usd"] == pytest.approx(true, abs=1e-5)
    assert R.Ledger("live").replay(tmp_path).realised_today() == pytest.approx(true, abs=1e-5)


def test_settle_stale_skips_windows_with_an_unknown_lighter_order(tmp_path, monkeypatch):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    w = make_window(pr)
    cut_off_log(tmp_path, pr, w)
    pr2 = pm_first_probe(tmp_path)
    pr2.mode, pr2.ledger = "live", R.Ledger("live").replay(tmp_path)
    asked = []
    monkeypatch.setattr(R, "stale_outcome", lambda e, mid: asked.append(e) or (None, None))

    async def once(s):
        pr2.stop.set()
    pr2.sleep = once
    run(pr2.settle_stale())
    assert asked == []


def test_held_gaps_of_other_windows_are_recorded_while_an_order_is_unknown(tmp_path):
    """Note 4: only the window with the unknown order is left out."""
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    w = make_window(pr)
    cut_off_log(tmp_path, pr, w)
    other = w.e - 900
    pr.log("pm_fill", id="t0", window=other, side="a", mode="live", leg="first", token="OLDTOK", market_id=1, shares=5.0, cost=3.0,
           fee_usd=0.0)
    led = R.Ledger("live").replay(tmp_path)
    assert led.pending_windows() == {w.e} and led.unrecorded_held() == [(other, 5.0, pytest.approx(3.0))]
    pr2 = pm_first_probe(tmp_path)
    pr2.mode, pr2.ledger = "live", led
    pr2.startup_reconcile = lambda: asyncio.sleep(0)
    run(pr2.start_checks())
    (u,) = records(tmp_path, "unhedged")
    assert u["window"] == other and pr2.reconcile_failed  # still refuses for the unknown order


def test_resolve_is_refused_while_a_probe_runs_on_the_folder(tmp_path):
    pr = pm_first_probe(tmp_path)
    pr.mode = pr.ledger.mode = "live"
    cut_off_log(tmp_path, pr, make_window(pr))
    (tmp_path / R.PID_FILE).write_text(str(os.getpid()))  # this test process stands in for the running probe
    n = len(records(tmp_path))
    res = R.resolve_intent(tmp_path, "t1", 0, 0.0)
    assert not res["ok"] and "stop the service first" in res["error"] and len(records(tmp_path)) == n
    (tmp_path / R.PID_FILE).write_text("999999999")  # a stale file after a crash: no such process
    assert R.probe_running(tmp_path) is None and R.resolve_intent(tmp_path, "t1", 0, 0.0)["ok"]


def test_the_probe_writes_its_pid_while_running_and_removes_it(tmp_path):
    pr = pm_first_probe(tmp_path)
    seen = {}

    async def body():
        seen["pid"] = (tmp_path / R.PID_FILE).read_text()
        seen["running"] = R.probe_running(tmp_path)
    pr._run = body
    run(pr.run())
    assert seen == dict(pid=str(os.getpid()), running=os.getpid()) and not (tmp_path / R.PID_FILE).exists()


def test_check_mode_reports_an_unknown_lighter_order():
    """Finding 2."""
    g = R.Ledger("live")
    g.apply("l_intent", dict(mode="live", id="t1", attempt=0, window=1, side="a", market_id=7, size=5.0, limit=0.23, symbol="S",
                             t_local=time.time()))
    res = run(R.account_check(CheckL(), CheckPMv2(MAXU), g, http=fake_http(version="v2"), now=T_CHECK))
    assert not res["ok"] and res["unresolved_lighter_orders"][0]["id"] == "t1"
    assert any("no known outcome" in p and "--mode resolve" in p for p in res["problems"])


def test_dry_records_can_be_resolved_from_the_command_line(tmp_path, monkeypatch, capsys):
    """Note 3."""
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    pr = pm_first_probe(tmp_path)  # dry
    cut_off_log(tmp_path, pr, make_window(pr))
    for f in tmp_path.glob("*.jsonl"):
        rows = [json.loads(x) for x in f.read_text().splitlines() if x]
        f.write_text("".join(json.dumps(dict(r, mode="dry") if r.get("mode") == "live" else r) + "\n" for r in rows))
    assert R.main(["--mode", "resolve", "--out", str(tmp_path), "--id", "t1", "--attempt", "0", "--filled", "0"]) == 1
    capsys.readouterr()
    assert R.main(["--mode", "resolve", "--dry-records", "--out", str(tmp_path), "--id", "t1", "--attempt", "0", "--filled", "0"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] and R.Ledger("dry").replay(tmp_path).unresolved_intents() == []
