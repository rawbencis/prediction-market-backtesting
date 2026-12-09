"""Paper shadow for a frozen up/down taker rule (W1, W3 or W6). PAPER ONLY: no keys, no orders.

  python shadow/updown.py --rule w6 [--dir ~/shadows/w6-btc15-open] [--min-free-gb 12]

Each rule is a frozen cell of frozen/W*_plan.json; see docs/shadows.md. Every decision time is logged ("decision"),
every signal with the hypothetical order ("signal"), the book at +250/+500/+1,000/+2,000 ms ("check"), the fill verdict
at +1,000 ms ("fill" / "nofill"), the settlement ("settle") and one heartbeat a minute ("hb").
"""
import argparse
import asyncio
import concurrent.futures
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

SIZE = 5.0


def rule_w6(mk, bn, off, now_s):
    """W6 cell 'btc 15m d=-10s theta=2bp': head start vs the 60 s TWAP strike, ask <= 0.60."""
    w = mk.w
    h = C.head_start_bp(bn, w["asset"], w["epoch"], now_s)
    if h is None or abs(h) < 2.0:
        return dict(h=h)
    side = "up" if h > 0 else "down"
    ask, sz, _ = mk.quote(side)
    if ask is None or ask > 0.60:
        return dict(h=h, side=side, ask=ask, skip="ask")
    return dict(h=h, side=side, ask=ask, sz=sz, limit=round(ask + 0.01, 4), go=True)


def rule_w1(mk, bn, off, now_s):
    """W1 cell 'L180 r(10,inf] ask[0.60,0.75)': BTC 5m, 180 s before the end, Binance move since the open > 10 bp."""
    w = mk.w
    S, S0 = bn.px[w["asset"]], bn.at(w["asset"], w["epoch"])
    if S is None or S0 is None:
        return dict(r=None)
    r = 1e4 * math.log(S / S0)
    if abs(r) <= 10.0:
        return dict(r=r)
    side = "up" if r > 0 else "down"
    ask, sz, _ = mk.quote(side)
    if ask is None or not (0.60 <= ask < 0.75):
        return dict(r=r, side=side, ask=ask, skip="ask")
    return dict(r=r, side=side, ask=ask, sz=sz, limit=round(ask + 0.01, 4), go=True)


def rule_w3(mk, bn, off, now_s):
    """W3 cell '15m L240 ask(0.00,0.10] btc+eth': buy any side offered at <= 10c, 240 s before the end.
    Returns the first such side (both sides at <= 10c cannot happen in a sane book)."""
    for side in ("up", "down"):
        ask, sz, _ = mk.quote(side)
        if ask is not None and 0 < ask <= 0.10:
            return dict(side=side, ask=ask, sz=sz, limit=round(ask + 0.01, 4), go=True)
    return dict()


RULES = {
    # id: (markets [(asset, tf)], decision offsets in s from the window start, function, frozen plan, cell)
    "w6": ([("btc", 15)], [-10], rule_w6, "frozen/W6_plan.json", "btc 15m d=-10s theta=2bp"),
    "w1": ([("btc", 5)], [120], rule_w1, "frozen/W1_plan.json", "L180 r(10,inf] ask[0.60,0.75)"),
    "w3": ([("btc", 15), ("eth", 15)], [660], rule_w3, "frozen/W3_plan.json", "15m L240 ask(0.00,0.10] btc+eth"),
}


class Shadow:
    def __init__(self, a):
        self.a = a
        self.markets, self.offsets, self.fn, self.plan, self.cell = RULES[a.rule]
        self.log = C.Log(a.dir, a.min_free_gb)
        self.bn = C.Binance(sorted({m[0] for m in self.markets}), self.log)
        self.mk = {}       # (asset, tf, epoch) -> Market
        self.pending = []  # signals waiting for settlement
        self.gx = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        self.n = dict(decisions=0, signals=0, fills=0, settled=0, stale=0)
        self.pm_connects = 0

    async def window(self, asset, tf, epoch):
        loop = asyncio.get_running_loop()
        w = None
        for _ in range(6):
            try:
                w = await loop.run_in_executor(self.gx, C.window_info, asset, tf, epoch)
            except Exception as e:
                self.log("error", where="gamma", slug=f"{asset}-updown-{tf}m-{epoch}", err=repr(e)[:200])
            if w:
                break
            await asyncio.sleep(5)
        if not w:
            return
        mk = C.Market(w)
        self.mk[(asset, tf, epoch)] = mk
        feed = asyncio.create_task(mk.run(self.log))
        for off in sorted(self.offsets):
            await asyncio.sleep(max(0, epoch + off - time.time()))
            if time.time() - (epoch + off) < 0.5:
                asyncio.create_task(self.decide(mk, off))
        await feed
        self.pm_connects += mk.connects
        self.mk.pop((asset, tf, epoch), None)

    async def decide(self, mk, off):
        w = mk.w
        t0 = C.now_ms()
        fresh = mk.fresh() and self.bn.fresh(w["asset"])
        self.n["decisions"] += 1
        d = self.fn(mk, self.bn, off, int(t0 // 1000)) if fresh else dict(skip="stale")
        if not fresh:
            self.n["stale"] += 1
        ua, us, ub = mk.quote("up")
        da, ds, db = mk.quote("down")
        self.log("decision", slug=w["slug"], off=off, fresh=fresh, pm_age_ms=round(t0 - mk.last_frame, 1), up_bid=ub, up_ask=ua, up_ask_sz=us,
                 down_bid=db, down_ask=da, down_ask_sz=ds, bn=self.bn.px[w["asset"]], **{k: v for k, v in d.items() if k != "go"})
        if not d.get("go"):
            return
        self.n["signals"] += 1
        sig = dict(slug=w["slug"], asset=w["asset"], tf=w["tf"], epoch=w["epoch"], off=off, side=d["side"], seen_ask=d["ask"], seen_sz=d["sz"], limit=d["limit"], t_sig=t0)
        self.log("signal", **sig)
        fill = None
        for ms in C.CHECKS_MS:
            await asyncio.sleep(max(0, (t0 + ms - C.now_ms()) / 1000))
            ask, sz, bid = mk.quote(d["side"])
            fr = mk.fresh()
            hit = C.hittable(fr, ask, sz, d["limit"], SIZE)
            self.log("check", slug=w["slug"], off=off, ms=ms, at_ms=round(C.now_ms() - t0, 1), ask=ask, sz=sz, bid=bid, fresh=fr, hittable=hit)
            if ms == C.FILL_AT_MS:
                fill = ask if hit else None
        sig["paid"] = fill
        if fill is None:
            self.log("nofill", slug=w["slug"], off=off)
        else:
            self.n["fills"] += 1
            self.log("fill", slug=w["slug"], off=off, side=d["side"], paid=fill, size=SIZE)
        self.pending.append(sig)

    async def windows(self):
        started = set()
        lead = 75
        while True:
            now = time.time()
            for asset, tf in self.markets:
                step = tf * 60
                e0 = int(now // step * step)
                for e in (e0 + step,):
                    if (asset, tf, e) in started or e - now > lead:
                        continue
                    started.add((asset, tf, e))
                    asyncio.create_task(self.window(asset, tf, e))
            await asyncio.sleep(1)

    async def settle(self):
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(30)
            keep = []
            for s in self.pending:
                end = s["epoch"] + s["tf"] * 60
                if time.time() < end + 60:
                    keep.append(s)
                    continue
                try:
                    r = await loop.run_in_executor(self.gx, C.resolution, s["slug"])
                except Exception as e:
                    self.log("error", where="settle", slug=s["slug"], err=repr(e)[:200])
                    r = None
                if r is None:
                    if time.time() < end + 3600:
                        keep.append(s)
                    else:
                        self.log("unsettled", slug=s["slug"])
                    continue
                win = r[s["side"]]
                paper = C.net_per_share(win, s["seen_ask"], s["asset"])
                net = C.net_per_share(win, s["paid"], s["asset"]) if s["paid"] is not None else None
                self.n["settled"] += 1
                self.log("settle", slug=s["slug"], off=s["off"], side=s["side"], win=win, seen_ask=s["seen_ask"], paid=s["paid"],
                         net_at_seen_ask=round(paper, 5), net=None if net is None else round(net, 5))
            self.pending = keep

    async def heartbeat(self):
        t0, r0 = time.time(), 0
        while True:
            await asyncio.sleep(60)
            lag = {a: [round(v) if (v := C.pct(self.bn.lag[a], q)) is not None else None for q in (0.1, 0.5, 0.9)] for a in self.bn.assets}
            self.log("hb", rule=self.a.rule, open_markets=len(self.mk), fresh_markets=sum(m.fresh() for m in self.mk.values()), bn_lag_ms=lag,
                     bn_connects=self.bn.connects, pm_connects=self.pm_connects + sum(m.connects for m in self.mk.values()), pending=len(self.pending),
                     free_gb=round(self.log.free_gb(), 1), rows_per_min=self.log.rows - r0, mb_per_hour=round(self.log.bytes / 1e6 / max((time.time() - t0) / 3600, 1e-9), 3), **self.n)
            r0 = self.log.rows

    async def run(self):
        self.log("start", rule=self.a.rule, plan=self.plan, cell=self.cell, markets=self.markets, offsets=self.offsets, size=SIZE,
                 fill_at_ms=C.FILL_AT_MS, fresh_ms=C.FRESH_MS, min_free_gb=self.a.min_free_gb, paper=True)
        tasks = [asyncio.create_task(self.bn.run(a)) for a in self.bn.assets]
        tasks += [asyncio.create_task(x) for x in (self.windows(), self.settle(), self.heartbeat())]
        await asyncio.gather(*tasks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rule", required=True, choices=sorted(RULES))
    ap.add_argument("--dir")
    ap.add_argument("--min-free-gb", type=float, default=12.0)
    a = ap.parse_args()
    a.dir = a.dir or str(Path.home() / "shadows" / a.rule)
    asyncio.run(Shadow(a).run())


if __name__ == "__main__":
    main()
