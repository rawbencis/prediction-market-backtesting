"""Shared pieces of the paper shadows (overnight 2026-12-08).

PAPER ONLY: public websockets and public REST, no keys, no signing, no orders.
Structure copied from poly-maker `research/rd3_live/rd3_live.py` (branch research/rd3-live): the Book class, the Gamma
lookups, the Polymarket market-channel loop and the Binance aggTrade loop. The order, account and secret code of that
file is not copied.

Fill model (brief 12-08, Part C step 4): a hypothetical taker order sent at the signal meets the book 1,000 ms later.
It fills at the ask shown then if that ask <= limit and the shown size >= the order size, and only if the market's
socket delivered a frame (data or PONG) in the last 2 s at both moments. "Still shown at +X ms" is logged for 250, 500,
1,000 and 2,000 ms so the read can compare delays; 1,000 ms is the one that counts.
"""
import asyncio
import collections
import datetime as dt
import json
import math
import os
import time
import urllib.request
from pathlib import Path

GAMMA = "https://gamma-api.polymarket.com/markets?slug="
PM_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
BN_WS = "wss://fstream.binance.com/market/ws/{sym}@aggTrade"
BN_SYMBOL = {"btc": "btcusdt", "eth": "ethusdt", "sol": "solusdt", "xrp": "xrpusdt", "doge": "dogeusdt"}
FRESH_MS = 2000
CHECKS_MS = (250, 500, 1000, 2000)
FILL_AT_MS = 1000


def now_ms():
    return time.time() * 1000


def fee_rate(asset):
    """Taker fee coefficient since 2026-11-21: 0.05 on BTC 5m/15m, 0.01 on other crypto up/down."""
    return 0.05 if asset == "btc" else 0.01


class Log:
    """One JSON line per event in DIR/YYYY-MM-DD.jsonl (UTC day, so the file rotates daily). Disk guard: below
    min_free_gb nothing is written until space returns."""

    def __init__(self, directory, min_free_gb=12.0):
        self.dir = Path(directory).expanduser()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.min_free = min_free_gb
        self.paused = False
        self._chk = 0.0
        self.rows = 0
        self.bytes = 0

    def free_gb(self):
        st = os.statvfs(self.dir)  # space available to this user (what df shows), not including root's reserve
        return st.f_bavail * st.f_frsize / 2**30  # GiB, as df -h

    def ok(self):
        if time.time() - self._chk > 30:
            self._chk = time.time()
            was, self.paused = self.paused, self.free_gb() < self.min_free
            if self.paused != was:
                print(json.dumps({"ev": "disk_pause" if self.paused else "disk_resume", "free_gb": round(self.free_gb(), 2)}), flush=True)
        return not self.paused

    def __call__(self, ev, **kw):
        kw.update(ev=ev, t=round(now_ms(), 1))
        line = json.dumps(kw, default=str) + "\n"
        if ev in ("start", "error", "stop"):
            print(line, end="", flush=True)
        if not self.ok():
            return
        day = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        with open(self.dir / f"{day}.jsonl", "a") as f:
            f.write(line)
        self.rows += 1
        self.bytes += len(line)


class Book:
    """Copied from rd3_live.Book."""

    def __init__(self):
        self.b, self.a, self.x, self.rx = {}, {}, 0, 0

    def apply(self, e, rx):
        et = e.get("event_type")
        if et == "book":
            self.b = {float(v["price"]): float(v["size"]) for v in e.get("bids") or [] if float(v["size"]) > 0}
            self.a = {float(v["price"]): float(v["size"]) for v in e.get("asks") or [] if float(v["size"]) > 0}
        elif et == "price_change":
            for c in e.get("price_changes") or []:
                side = self.b if c["side"] == "BUY" else self.a
                p, s = float(c["price"]), float(c["size"])
                if s > 0:
                    side[p] = s
                else:
                    side.pop(p, None)
        else:
            return False
        self.x, self.rx = int(e.get("timestamp") or 0), rx
        return True

    def best_ask(self):
        if not self.a:
            return None, 0.0
        p = min(self.a)
        return p, self.a[p]

    def best_bid(self):
        if not self.b:
            return None, 0.0
        p = max(self.b)
        return p, self.b[p]


def http_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def gamma(slug):
    """Gamma's /markets?slug= leaves out closed markets unless closed=true is asked, so try both (rd3_live.gamma)."""
    for q in ("", "&closed=true"):
        m = [x for x in http_json(GAMMA + slug + q) if x.get("slug") == slug]
        if m:
            return m[0]
    return None


def _ids(v):
    return [str(x) for x in (json.loads(v) if isinstance(v, str) else v or [])]


def window_info(asset, tf, epoch):
    m = gamma(f"{asset}-updown-{tf}m-{epoch}")
    if not m:
        return None
    toks, outs = _ids(m["clobTokenIds"]), [o.lower() for o in _ids(m["outcomes"])]
    if len(toks) != 2:
        return None
    return dict(asset=asset, tf=tf, epoch=epoch, slug=m["slug"], up=toks[outs.index("up")], down=toks[outs.index("down")])


def resolution(slug):
    """-> {'up': price, 'down': price} once the market is closed, else None (rd3_live.resolution)."""
    m = gamma(slug)
    if not m or not m.get("closed"):
        return None
    outs, px = [o.lower() for o in _ids(m["outcomes"])], [float(x) for x in _ids(m["outcomePrices"])]
    if len(px) != 2 or abs(sum(px) - 1) > 1e-6:
        return None
    return dict(zip(outs, px))


class Binance:
    """Last USD-M price per asset and a per-second history (last price of each second, 20 min)."""

    def __init__(self, assets, log):
        self.assets, self.log = list(assets), log
        self.px = {a: None for a in self.assets}
        self.rx = {a: 0.0 for a in self.assets}
        self.lag = {a: collections.deque(maxlen=500) for a in self.assets}
        self.sec = {a: collections.OrderedDict() for a in self.assets}
        self.connects = 0

    def fresh(self, a):
        return now_ms() - self.rx[a] <= 5000

    def at(self, a, sec):
        """Last price at or before the end of second `sec` (searches back up to 10 s)."""
        h = self.sec[a]
        for s in range(sec, sec - 10, -1):
            if s in h:
                return h[s]
        return None

    async def run(self, a):
        import websockets
        back = 1
        while True:
            try:
                async with websockets.connect(BN_WS.format(sym=BN_SYMBOL[a]), max_size=2**20, compression=None) as ws:
                    self.connects += 1
                    back = 1
                    async for raw in ws:
                        m = json.loads(raw)
                        if m.get("e") != "aggTrade":
                            continue
                        rx = now_ms()
                        p = float(m["p"])
                        self.px[a], self.rx[a] = p, rx
                        self.lag[a].append(rx - int(m["T"]))
                        h = self.sec[a]
                        h[int(rx // 1000)] = p
                        while len(h) > 1300:
                            h.popitem(last=False)
            except Exception as e:  # reconnect with backoff
                self.log("error", where="binance", asset=a, err=repr(e)[:200])
                await asyncio.sleep(back)
                back = min(back * 2, 30)


class Market:
    """One up/down window: both books and the socket's liveness."""

    def __init__(self, w):
        self.w = w
        self.books = {w["up"]: Book(), w["down"]: Book()}
        self.last_frame = 0.0
        self.connects = 0

    def fresh(self):
        return now_ms() - self.last_frame <= FRESH_MS

    def quote(self, side):
        """(ask, ask size, bid) of 'up' or 'down'."""
        bk = self.books[self.w[side]]
        a, s = bk.best_ask()
        b, _ = bk.best_bid()
        return a, s, b

    async def run(self, log, open_before=60):
        import websockets
        w = self.w
        end = w["epoch"] + w["tf"] * 60 + 3
        back = 1
        while time.time() < end:
            try:
                async with websockets.connect(PM_WS, max_size=2**22, ping_interval=None, compression=None) as ws:
                    self.connects += 1
                    await ws.send(json.dumps({"assets_ids": [w["up"], w["down"]], "type": "market"}))
                    last_ping = 0.0
                    back = 1
                    while time.time() < end:
                        if time.time() - last_ping >= 1.0:
                            await ws.send("PING")
                            last_ping = time.time()
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        except asyncio.TimeoutError:
                            continue
                        rx = now_ms()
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
                log("error", where="pm_ws", slug=w["slug"], err=repr(e)[:200])
                await asyncio.sleep(back)
                back = min(back * 2, 10)


def hittable(fresh, ask, sz, limit, size):
    """The fill test: live feed, an ask at or under the limit, and at least the order size shown."""
    return bool(fresh and ask is not None and ask <= limit + 1e-9 and sz >= size)


def net_per_share(win, paid, asset):
    return win - paid - fee_rate(asset) * paid * (1 - paid)


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def head_start_bp(bn, asset, epoch, now_s):
    """W6: 1e4*ln(S / K_est); K_est = mean of the per-second last prices over [epoch-59, epoch], seconds not yet seen
    filled with the current price."""
    S = bn.px[asset]
    if S is None:
        return None
    vals = []
    for s in range(epoch - 59, epoch + 1):
        v = bn.at(asset, s) if s <= now_s else S
        if v is None:
            return None
        vals.append(v)
    return 1e4 * math.log(S / (sum(vals) / len(vals)))
