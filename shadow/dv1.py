"""Paper shadow DV1: Deribit-implied probability vs Polymarket daily strike markets. PAPER ONLY: no keys, no orders.

  python shadow/dv1.py [--dir ~/shadows/dv1] [--min-free-gb 12]

Plan: frozen/DV1_plan.json, cell theta=0.05, h=3 (the other horizons and thresholds are logged beside it).
With --mode touch the same service runs DT1 on the daily touch markets ('What price will Bitcoin hit on <date>?'):
plan frozen/DT1_plan.json, cell theta=0.05, h=20, horizons 20/16/12/8/4/2 h, model = touch probability.
Every minute, for each open 'bitcoin-above-on-<date>' / 'ethereum-above-on-<date>' market resolving within 30 h:
  "quote": Binance spot, model probability, Yes/No best bid and ask with sizes (the real spread the dev test assumed).
At each horizon mark (24, 12, 6, 3, 1 h before resolution), once per market:
  "decision", and if |p_model - mid| >= 0.03 a "signal" (hypothetical 5-share taker buy of Yes or No at the seen ask,
  limit seen ask + 1c), "check" at +250/+500/+1,000/+2,000 ms, "fill"/"nofill" at +1,000 ms, later "settle".
Differences from the dev test, on purpose: implied vol comes from Deribit mark IV (book summary, interpolated in strike)
instead of trade IVs, and the price paid is the real ask instead of mid + 1c.
"""
import argparse
import asyncio
import concurrent.futures
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

SIZE = 5.0
THETA_LOG = 0.03
MAX_SPREAD = 0.10   # a decision needs a real two-sided quote: Yes ask - Yes bid <= 10c (new markets open 40c wide)
# mode -> horizons (h before the end), frozen cell (theta, h), plan, look-ahead window for markets (h)
MODES = {
    "above": dict(hs=(24, 12, 6, 3, 1), cell=(0.05, 3), plan="frozen/DV1_plan.json", rule="dv1", ahead=30),
    "touch": dict(hs=(20, 16, 12, 8, 4, 2), cell=(0.05, 20), plan="frozen/DT1_plan.json + frozen/DT1_pick.json", rule="dt1", ahead=24.2),
}
FEE = 0.01
COINS = {"bitcoin": ("BTC", "BTCUSDT"), "ethereum": ("ETH", "ETHUSDT")}
MON = {m: i + 1 for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}
YEAR = 365.0 * 86400


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def expiry_ts(code):
    d, m, y = int(code[:-5]), MON[code[-5:-2]], 2000 + int(code[-2:])
    return int(dt.datetime(y, m, d, 8, tzinfo=dt.timezone.utc).timestamp())


def surface(summary):
    """Deribit book summary -> {expiry_ts: sorted [(strike, mark_iv as a fraction)]}, one IV per strike (mean of call and put)."""
    acc = {}
    for x in summary:
        try:
            _, code, k, _cp = x["instrument_name"].split("-")
            iv = float(x.get("mark_iv") or 0)
        except Exception:
            continue
        if not 5 < iv < 400:
            continue
        acc.setdefault(expiry_ts(code), {}).setdefault(float(k), []).append(iv / 100)
    return {e: sorted((k, sum(v) / len(v)) for k, v in ks.items()) for e, ks in acc.items()}


def iv_at(smile, K):
    if not smile:
        return None
    if K <= smile[0][0]:
        return smile[0][1]
    if K >= smile[-1][0]:
        return smile[-1][1]
    for (k1, s1), (k2, s2) in zip(smile, smile[1:]):
        if k1 <= K <= k2:
            return s1 + (s2 - s1) * (K - k1) / (k2 - k1) if k2 > k1 else s1
    return None


def model_prob(S, K, T, now, surf):
    """N(d2) with total variance interpolated linearly in calendar time between the two expiries bracketing T
    (flat from the nearest one otherwise). Same formula as d/dv1_eval.py."""
    exps = sorted(e for e in surf if e > now)
    e1 = [e for e in exps if e <= T]
    e2 = [e for e in exps if e >= T]
    s1 = iv_at(surf[e1[-1]], K) if e1 else None
    s2 = iv_at(surf[e2[0]], K) if e2 else None
    if s1 and s2:
        E1, E2 = e1[-1], e2[0]
        w1, w2 = s1 * s1 * (E1 - now) / YEAR, s2 * s2 * (E2 - now) / YEAR
        v = w1 + (w2 - w1) * (T - E1) / (E2 - E1) if E2 > E1 else w2
    elif s2:
        v = s2 * s2 * (T - now) / YEAR
    elif s1:
        v = s1 * s1 * (T - now) / YEAR
    else:
        return None, None
    if not v > 0:
        return None, None
    return ncdf((math.log(S / K) - 0.5 * v) / math.sqrt(v)), math.sqrt(v / ((T - now) / YEAR))


def touch_prob(S, K, sig, tau_s):
    """P(a log-normal path with zero rate touches K before the end). Same formula as d/dt1_eval.py."""
    if K == S:
        return 1.0
    up = K > S
    b = abs(math.log(K / S))
    v = sig * math.sqrt(tau_s / YEAR)
    if v <= 0:
        return 0.0
    m = -0.5 * v * v if up else 0.5 * v * v
    return min(1.0, ncdf((-b + m) / v) + math.exp(2 * m * b / (v * v)) * ncdf((-b - m) / v))


def touch_markets(coin, day):
    """'What price will <coin> hit on <day>?': reach (up arrow) and dip (down arrow) strikes; the ET day ends at endDate."""
    slug = f"what-price-will-{coin}-hit-on-{day.strftime('%B').lower()}-{day.day}-{day.year}"
    out = []
    for e in C.http_json(f"https://gamma-api.polymarket.com/events?slug={slug}", timeout=15):
        for m in e.get("markets", []):
            try:
                toks, outs = C._ids(m["clobTokenIds"]), [o.lower() for o in C._ids(m["outcomes"])]
                title = str(m.get("groupItemTitle"))
                K = float("".join(ch for ch in title if ch.isdigit() or ch == "."))
                T = int(dt.datetime.fromisoformat(m["endDate"].replace("Z", "+00:00")).timestamp())
            except Exception:
                continue
            if m.get("closed") or len(toks) != 2 or ("\u2191" not in title and "\u2193" not in title):
                continue
            out.append(dict(coin=coin, slug=m["slug"], K=K, T=T, kind="reach" if "\u2191" in title else "dip", yes=toks[outs.index("yes")], no=toks[outs.index("no")]))
    return out


def event_markets(coin, day):
    slug = f"{coin}-above-on-{day.strftime('%B').lower()}-{day.day}-{day.year}"
    out = []
    for e in C.http_json(f"https://gamma-api.polymarket.com/events?slug={slug}", timeout=15):
        for m in e.get("markets", []):
            try:
                toks, outs = C._ids(m["clobTokenIds"]), [o.lower() for o in C._ids(m["outcomes"])]
                K = float(str(m.get("groupItemTitle")).replace(",", "").replace("$", ""))
                T = int(dt.datetime.fromisoformat(m["endDate"].replace("Z", "+00:00")).timestamp())
            except Exception:
                continue
            if m.get("closed") or len(toks) != 2:
                continue
            out.append(dict(coin=coin, slug=m["slug"], K=K, T=T, yes=toks[outs.index("yes")], no=toks[outs.index("no")]))
    return out


class DV1:
    def __init__(self, a):
        self.a = a
        self.cfg = MODES[a.mode]
        self.finder = touch_markets if a.mode == "touch" else event_markets
        self.log = C.Log(a.dir, a.min_free_gb)
        self.mk = {}          # slug -> market dict
        self.books = {}       # token -> Book
        self.last_frame = 0.0
        self.sub_version = 0
        self.done = set()     # (slug, h)
        self.pending = []
        self.gx = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        self.n = dict(quotes=0, decisions=0, signals=0, fills=0, settled=0, errors=0)
        self.pm_connects = 0

    def fresh(self):
        return C.now_ms() - self.last_frame <= C.FRESH_MS

    def quote(self, tok):
        bk = self.books.get(tok)
        if bk is None:
            return None, 0.0, None, 0.0
        a, asz = bk.best_ask()
        b, bsz = bk.best_bid()
        return a, asz, b, bsz

    def recover(self):
        """After a restart: signals logged in the last 3 daily files that have no settle row go back to pending,
        and horizon marks already decided are not decided again."""
        sig, paid, settled = {}, {}, set()
        for f in sorted(self.log.dir.glob("*.jsonl"))[-3:]:
            for line in open(f):
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                k = (e.get("slug"), e.get("h"))
                ev = e.get("ev")
                if ev == "decision":
                    self.done.add(k)
                elif ev == "signal":
                    sig[k] = e
                elif ev == "fill":
                    paid[k] = e.get("paid")
                elif ev in ("settle", "unsettled"):
                    settled.add(k)
        for k, e in sig.items():
            if k in settled or "T" not in e:
                continue
            e = dict(e)
            e["paid"] = paid.get(k)
            self.pending.append(e)
        return len(self.pending)

    async def refresh(self):
        loop = asyncio.get_running_loop()
        while True:
            now = time.time()
            found = {}
            for coin in COINS:
                for k in range(-1, 3):
                    day = dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=k)
                    try:
                        for m in await loop.run_in_executor(self.gx, self.finder, coin, day):
                            if now < m["T"] <= now + self.cfg["ahead"] * 3600:
                                found[m["slug"]] = m
                    except Exception as e:
                        self.n["errors"] += 1
                        self.log("error", where="gamma_events", coin=coin, day=str(day), err=repr(e)[:200])
                    await asyncio.sleep(0.6)
            if found and set(found) != set(self.mk):
                self.mk = found
                for m in found.values():
                    for t in (m["yes"], m["no"]):
                        self.books.setdefault(t, C.Book())
                live = {t for m in found.values() for t in (m["yes"], m["no"])}
                for t in [t for t in self.books if t not in live]:
                    self.books.pop(t)
                self.sub_version += 1
                self.log("markets", n=len(found), slugs=sorted(found))
            await asyncio.sleep(600)

    async def pm(self):
        import websockets
        back = 1
        while True:
            if not self.mk:
                await asyncio.sleep(2)
                continue
            ver = self.sub_version
            toks = sorted(self.books)
            try:
                async with websockets.connect(C.PM_WS, max_size=2**23, ping_interval=None, compression=None) as ws:
                    self.pm_connects += 1
                    await ws.send(json.dumps({"assets_ids": toks, "type": "market"}))
                    last_ping, back = 0.0, 1
                    while ver == self.sub_version:
                        if time.time() - last_ping >= 1.0:
                            await ws.send("PING")
                            last_ping = time.time()
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        except asyncio.TimeoutError:
                            continue
                        rx = C.now_ms()
                        self.last_frame = rx
                        if not raw or raw == "PONG":
                            continue
                        ev = json.loads(raw)
                        for e in ev if isinstance(ev, list) else [ev]:
                            et = e.get("event_type")
                            if et == "price_change":
                                for c in e.get("price_changes") or []:
                                    bk = self.books.get(c.get("asset_id"))
                                    if bk is not None:
                                        bk.apply({"event_type": "price_change", "timestamp": e.get("timestamp"), "price_changes": [c]}, rx)
                            elif et == "book":
                                bk = self.books.get(e.get("asset_id"))
                                if bk is not None:
                                    bk.apply(e, rx)
            except Exception as e:
                self.n["errors"] += 1
                self.log("error", where="pm_ws", err=repr(e)[:200])
                await asyncio.sleep(back)
                back = min(back * 2, 30)

    async def cycle(self):
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(60 - time.time() % 60)
            if not self.mk:
                continue
            ref = {}
            for coin, (cur, sym) in COINS.items():
                try:
                    summ = await loop.run_in_executor(self.gx, C.http_json, f"https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency={cur}&kind=option", 15)
                    spot = await loop.run_in_executor(self.gx, C.http_json, f"https://api.binance.com/api/v3/ticker/price?symbol={sym}", 8)
                    ref[coin] = (float(spot["price"]), surface(summ["result"]))
                except Exception as e:
                    self.n["errors"] += 1
                    self.log("error", where="reference", coin=coin, err=repr(e)[:200])
            now = time.time()
            fresh = self.fresh()
            for m in list(self.mk.values()):
                if m["coin"] not in ref or now >= m["T"]:
                    continue
                S, surf = ref[m["coin"]]
                p, sig = model_prob(S, m["K"], m["T"], now, surf)
                if p is None:
                    continue
                if self.a.mode == "touch":
                    if (m["kind"] == "reach" and S >= m["K"]) or (m["kind"] == "dip" and S <= m["K"]):
                        continue  # at or through the strike: the market is resolving
                    p = touch_prob(S, m["K"], sig, m["T"] - now)
                ya, yas, yb, ybs = self.quote(m["yes"])
                na, nas, nb, nbs = self.quote(m["no"])
                hrs = (m["T"] - now) / 3600
                self.n["quotes"] += 1
                self.log("quote", slug=m["slug"], K=m["K"], hrs=round(hrs, 3), S=S, sig=round(sig, 4), p_model=round(p, 4),
                         yes_bid=yb, yes_ask=ya, yes_bid_sz=ybs, yes_ask_sz=yas, no_bid=nb, no_ask=na, no_bid_sz=nbs, no_ask_sz=nas, fresh=fresh)
                if self.a.selftest and (m["slug"], 0) not in self.done:   # test only: one forced decision per market, labelled h=0
                    self.done.add((m["slug"], 0))
                    asyncio.create_task(self.decide(m, 0, p, S, sig, fresh))
                for h in self.cfg["hs"]:
                    if (m["slug"], h) in self.done or not (h - 2 / 60 <= hrs <= h):
                        continue
                    self.done.add((m["slug"], h))
                    asyncio.create_task(self.decide(m, h, p, S, sig, fresh))

    async def decide(self, m, h, p, S, sig, fresh):
        t0 = C.now_ms()
        ya, yas, yb, _ = self.quote(m["yes"])
        na, nas, nb, _ = self.quote(m["no"])
        mid = (ya + yb) / 2 if ya is not None and yb is not None else None
        self.n["decisions"] += 1
        spread = None if mid is None else round(ya - yb, 4)
        ok = fresh and mid is not None and 0.05 <= mid <= 0.95 and spread <= MAX_SPREAD + 1e-9
        gap = None if mid is None else p - mid
        self.log("decision", slug=m["slug"], h=h, p_model=round(p, 4), mid=mid, spread=spread, gap=None if gap is None else round(gap, 4), fresh=fresh, eligible=ok)
        if not ok or abs(gap) < THETA_LOG:
            return
        side = "yes" if gap > 0 else "no"
        ask, sz = (ya, yas) if side == "yes" else (na, nas)
        if ask is None:
            return
        self.n["signals"] += 1
        s = dict(slug=m["slug"], coin=m["coin"], K=m["K"], h=h, side=side, tok=m[side], seen_ask=ask, seen_sz=sz, limit=round(ask + 0.01, 4), gap=round(gap, 4),
                 p_model=round(p, 4), mid=mid, S=S, sig=round(sig, 4), in_cell=bool(abs(gap) >= self.cfg["cell"][0] and h == self.cfg["cell"][1]), t_sig=t0, T=m["T"])
        self.log("signal", **s)
        fill = None
        for ms in C.CHECKS_MS:
            await asyncio.sleep(max(0, (t0 + ms - C.now_ms()) / 1000))
            a, asz, b, _ = self.quote(m[side])
            fr = self.fresh()
            hit = C.hittable(fr, a, asz, s["limit"], SIZE)
            self.log("check", slug=m["slug"], h=h, ms=ms, at_ms=round(C.now_ms() - t0, 1), ask=a, sz=asz, bid=b, fresh=fr, hittable=hit)
            if ms == C.FILL_AT_MS:
                fill = a if hit else None
        s["paid"] = fill
        if fill is None:
            self.log("nofill", slug=m["slug"], h=h)
        else:
            self.n["fills"] += 1
            self.log("fill", slug=m["slug"], h=h, side=side, paid=fill, size=SIZE)
        self.pending.append(s)

    async def settle(self):
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(120)
            keep = []
            for s in self.pending:
                if time.time() < s["T"] + 300:
                    keep.append(s)
                    continue
                try:
                    g = await loop.run_in_executor(self.gx, C.gamma, s["slug"])
                    r = None
                    if g and g.get("closed"):
                        outs, px = [o.lower() for o in C._ids(g["outcomes"])], [float(x) for x in C._ids(g["outcomePrices"])]
                        r = dict(zip(outs, px))
                except Exception as e:
                    self.log("error", where="settle", slug=s["slug"], err=repr(e)[:200])
                    r = None
                if r is None:
                    if time.time() < s["T"] + 6 * 3600:
                        keep.append(s)
                    else:
                        self.log("unsettled", slug=s["slug"], h=s["h"])
                    continue
                win = r[s["side"]]
                f = lambda paid: round(win - paid - FEE * paid * (1 - paid), 5)
                self.n["settled"] += 1
                self.log("settle", slug=s["slug"], h=s["h"], side=s["side"], in_cell=s["in_cell"], win=win, seen_ask=s["seen_ask"], paid=s["paid"],
                         net_at_seen_ask=f(s["seen_ask"]), net=None if s["paid"] is None else f(s["paid"]), gap=s["gap"])
                await asyncio.sleep(0.6)
            self.pending = keep

    async def heartbeat(self):
        t0, r0 = time.time(), 0
        while True:
            await asyncio.sleep(60)
            self.log("hb", rule=self.cfg["rule"], markets=len(self.mk), fresh=self.fresh(), pm_connects=self.pm_connects, pending=len(self.pending), free_gb=round(self.log.free_gb(), 1),
                     rows_per_min=self.log.rows - r0, mb_per_hour=round(self.log.bytes / 1e6 / max((time.time() - t0) / 3600, 1e-9), 3), **self.n)
            r0 = self.log.rows

    async def run(self):
        recovered = self.recover()
        self.log("start", rule=self.cfg["rule"], mode=self.a.mode, recovered_pending=recovered, max_spread=MAX_SPREAD, plan=self.cfg["plan"], cell=f"theta={self.cfg['cell'][0]} h={self.cfg['cell'][1]}", size=SIZE, fill_at_ms=C.FILL_AT_MS, fresh_ms=C.FRESH_MS,
                 min_free_gb=self.a.min_free_gb, paper=True)
        await asyncio.gather(*[asyncio.create_task(x) for x in (self.refresh(), self.pm(), self.cycle(), self.settle(), self.heartbeat())])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=sorted(MODES), default="above", help="above = DV1 daily above-K markets; touch = DT1 daily touch markets")
    ap.add_argument("--dir", default=str(Path.home() / "shadows" / "dv1"))
    ap.add_argument("--min-free-gb", type=float, default=12.0)
    ap.add_argument("--selftest", action="store_true", help="force one decision per market at the first cycle (h=0); for testing the signal path only")
    asyncio.run(DV1(ap.parse_args()).run())


if __name__ == "__main__":
    main()
