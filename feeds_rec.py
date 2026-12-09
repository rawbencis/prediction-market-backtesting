"""Extra feed recorder (Dublin): Chainlink spot + 60 s TWAP (legacy RTDS), Coinbase, Deribit, Polymarket BTC 5m/15m depth.
Hourly gzip JSONL under OUT/YYYY-MM-DD/<feed>-HH.jsonl.gz. Row: {"r": local ns, "x": venue ms, ...}. Read-only, no keys.
Usage: python feeds_rec.py --out ~/feeds-rec [--keep-days 30] [--no-coinbase] [--no-deribit] [--no-pmbook] [--polybolt-creds FILE]
  --polybolt-creds FILE  JSON {"apiKey","secret","passphrase","chainlink_api_key"} (CLOB L2 API creds + Chainlink API key,
      never a private key, chmod 600). provider=chainlink is set on both channels, as PolyBolt requires.
      Without chainlink_api_key (Chainlink Data Streams is paid, from $150/month per feed): Pyth spot only, written as
      feed "pyth" (pyth-HH.jsonl.gz); no twap60. Settlement values come from Gamma after resolution.
      Legacy RTDS crypto_prices_chainlink / twap_sixty stopped delivering on 2026-11-30; reference prices now come from
      PolyBolt (wss://ws-live-v2.polymarket.com/ws, auth required). With the file, chainlink/twap60 rows come from PolyBolt
      (same row format, plus "src":"pb"); without it the legacy RTDS job runs as before.
  --probe  connect to PolyBolt with the creds, print the first frames for 30 s (secrets never printed), write nothing, exit
  --keep-days N  delete OUT/YYYY-MM-DD folders older than N days (checked at start and hourly; 0 = never)
  --no-coinbase / --no-deribit / --no-pmbook  do not open that stream (Chainlink and TWAP60 are always on)
"""
import argparse, asyncio, gzip, json, shutil, time, urllib.request
from datetime import timedelta, timezone
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

import orjson
import websockets

RTDS = "wss://ws-live-data.polymarket.com"
POLYBOLT = "wss://ws-live-v2.polymarket.com/ws"
CB = "wss://ws-feed.exchange.coinbase.com"
DB = "wss://www.deribit.com/ws/api/v2"
PM_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA = "https://gamma-api.polymarket.com/markets?slug="
SYMS = {"btc/usd", "eth/usd", "sol/usd", "xrp/usd", "doge/usd"}
CB_PRODUCTS = ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "DOGE-USD"]
DEPTH, LEAD_S = 5, 45
STATS = {}


class Out:
    def __init__(self, root):
        self.root, self.files, self.n = Path(root), {}, {}

    def add(self, feed, row):
        h = time.strftime("%Y-%m-%d/%H", time.gmtime())
        f = self.files.get(feed)
        if f is None or f[0] != h:
            if f:
                f[1].close()
            d, hh = h.split("/")
            (self.root / d).mkdir(parents=True, exist_ok=True)
            f = self.files[feed] = (h, gzip.open(self.root / d / f"{feed}-{hh}.jsonl.gz", "ab", compresslevel=5))
        f[1].write(orjson.dumps(row) + b"\n")
        self.n[feed] = self.n.get(feed, 0) + 1

    def flush(self):
        for _, g in self.files.values():
            g.flush()


def log(*a):
    print(time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()), *a, flush=True)


async def keep(name, fn, out):
    """Run fn(out) forever; reconnect with exponential backoff (1 s .. 60 s), log every reconnect."""
    wait = 1
    while True:
        t0 = time.time()
        try:
            await fn(out)
        except Exception as e:  # noqa: BLE001
            log("reconnect", name, repr(e)[:200])
        STATS[name + "_reconnects"] = STATS.get(name + "_reconnects", 0) + 1
        wait = 1 if time.time() - t0 > 60 else min(wait * 2, 60)
        await asyncio.sleep(wait)


async def rtds(out):
    async with websockets.connect(RTDS, open_timeout=10, ping_interval=None, max_size=None) as ws:
        subs = [{"topic": t, "type": "*", "filters": ""} for t in ("crypto_prices_chainlink", "crypto_prices_twap_sixty")]
        await ws.send(json.dumps({"action": "subscribe", "subscriptions": subs}))
        nxt, last_upd = time.time() + 5, time.time()
        while True:
            try:
                raw = await asyncio.wait_for(ws.recv(), 5)
            except asyncio.TimeoutError:
                raw = None
            r = time.time_ns()
            if r / 1e9 - last_upd > 10:  # socket open but silent (2026-11-15: gaps up to 100 min): reconnect
                raise RuntimeError("rtds silent > 10 s")
            if r / 1e9 > nxt:
                await ws.send("PING")
                nxt = r / 1e9 + 5
            if not raw or raw in ("PONG", b"PONG"):
                continue
            try:
                m = orjson.loads(raw)
            except orjson.JSONDecodeError:
                continue
            p, t = m.get("payload") or {}, m.get("topic")
            feed = "chainlink" if t == "crypto_prices_chainlink" else "twap60" if t == "crypto_prices_twap_sixty" else None
            if feed and m.get("type") == "update" and p.get("symbol") in SYMS:
                last_upd = r / 1e9
                out.add(feed, {"r": r, "x": p.get("timestamp"), "s": p["symbol"].split("/")[0], "v": p.get("value"),
                               "fa": p.get("full_accuracy_value"), "ts": m.get("timestamp")})
            elif feed and m.get("type") == "subscribe":  # 2-min snapshot after (re)connect: keep, flagged
                for d in p.get("data") or ():
                    if p.get("symbol") in SYMS:
                        out.add(feed, {"r": r, "x": d.get("timestamp"), "s": p["symbol"].split("/")[0], "v": d.get("value"),
                                       "fa": d.get("full_accuracy_value"), "snap": 1})


def pb_sym(s):
    """PolyBolt symbol 'btcusd' -> recorder symbol 'btc' (None if not recorded)."""
    s = (s or "").lower()
    return s[:-3] if s.endswith("usd") and s[:-3] + "/usd" in SYMS else None


def pb_rows(m, r, spot="chainlink"):
    """PolyBolt frame -> [(feed, row)]. Accepts the v1 envelope (channel/snapshot/payload) and the SDK form (topic/type)."""
    ch = m.get("channel") or m.get("topic") or ""
    feed = "twap60" if ch.endswith("twap") else spot if ch in ("price.crypto", "prices.crypto") else None
    p = m.get("payload")
    if not feed or not isinstance(p, dict):
        return []
    s = pb_sym(p.get("symbol"))
    if not s:
        return []
    if m.get("snapshot") or m.get("type") == "subscribe" or "data" in p:
        return [(feed, {"r": r, "x": d.get("timestamp"), "s": s, "v": d.get("value"), "fa": d.get("full_accuracy_value"),
                        "snap": 1, "src": "pb"}) for d in p.get("data") or ()]
    return [(feed, {"r": r, "x": p.get("timestamp"), "s": s, "v": p.get("value"), "fa": p.get("full_accuracy_value"),
                    "ts": m.get("ts") or m.get("timestamp"), "seq": m.get("seq"), "src": "pb"})]


def pb_subs(chainlink=True):
    """With a Chainlink key: Chainlink spot + 60 s TWAP. Without: Pyth spot only (CLOB creds suffice; TWAP is Chainlink-only)."""
    out = []
    for sym in sorted(SYMS):
        s = sym.replace("/", "")
        out.append({"channel": "price.crypto", "filter": {"symbol": s, "provider": "chainlink" if chainlink else "pyth"}})
        if chainlink:
            out.append({"channel": "price.crypto.twap", "filter": {"symbol": s, "window_seconds": 60, "provider": "chainlink"}})
    return out


async def polybolt(out, creds, probe=False):
    c = json.loads(Path(creds).expanduser().read_text())
    auth = {"apiKey": c["apiKey"], "secret": c["secret"], "passphrase": c["passphrase"]}
    async with websockets.connect(POLYBOLT, open_timeout=10, ping_interval=20, max_size=None) as ws:
        frame = {"op": "auth", "rid": "a1", "auth": auth}
        if c.get("chainlink_api_key"):  # required for Chainlink-served channels (spot and TWAP); set once per connection
            frame["chainlink_api_key"] = c["chainlink_api_key"]
        await ws.send(json.dumps(frame))
        t_end = time.time() + 10
        while True:  # wait for the auth ack
            m = orjson.loads(await asyncio.wait_for(ws.recv(), max(0.1, t_end - time.time())))
            if probe:
                print("auth reply:", str(m)[:300], flush=True)
            if m.get("op") == "authed" or m.get("type") == "authed" or m.get("status") == "authed":
                break
            if m.get("op") == "error" or m.get("error"):
                raise RuntimeError("polybolt auth failed: " + str(m.get("error") or m)[:200])
        cl = bool(c.get("chainlink_api_key"))
        spot = "chainlink" if cl else "pyth"
        await ws.send(json.dumps({"op": "subscribe", "rid": "s1", "subscriptions": pb_subs(cl)}))
        last, stop = time.time(), time.time() + 30
        while True:
            try:
                raw = await asyncio.wait_for(ws.recv(), 5)
            except asyncio.TimeoutError:
                raw = None
            r = time.time_ns()
            if probe:
                if raw:
                    print(str(raw)[:300], flush=True)
                if time.time() > stop:
                    return
                continue
            if r / 1e9 - last > 10:
                raise RuntimeError("polybolt silent > 10 s")
            if not raw:
                continue
            try:
                m = orjson.loads(raw)
            except orjson.JSONDecodeError:
                continue
            if m.get("dropped"):
                STATS["pb_dropped"] = STATS.get("pb_dropped", 0) + int(m["dropped"])
            if m.get("op") == "error" or m.get("error"):  # e.g. chainlink_key_required 4010, provider_required 4011
                log("polybolt error", str(m)[:200])
                STATS["pb_errors"] = STATS.get("pb_errors", 0) + 1
            for feed, row in pb_rows(m, r, spot):
                last = r / 1e9
                out.add(feed, row)


def iso_ms(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000) if s else None


async def coinbase(out):
    async with websockets.connect(CB, open_timeout=10, max_size=None) as ws:
        await ws.send(json.dumps({"type": "subscribe", "product_ids": CB_PRODUCTS, "channels": ["matches", "ticker", "heartbeat"]}))
        while True:
            raw = await asyncio.wait_for(ws.recv(), 30)
            r = time.time_ns()
            m = orjson.loads(raw)
            ty = m.get("type")
            if ty in ("match", "last_match", "ticker"):
                m["r"], m["x"] = r, iso_ms(m.get("time"))
                out.add("coinbase", m)
            elif ty == "error":
                raise RuntimeError(m)


async def deribit(out):
    async with websockets.connect(DB, open_timeout=10, max_size=None) as ws:
        chans = [f"{k}.{i}-PERPETUAL.{iv}" for i in ("BTC", "ETH") for k, iv in (("trades", "raw"), ("ticker", "100ms"))]
        await ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "public/subscribe", "params": {"channels": chans}}))
        await ws.send(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "public/set_heartbeat", "params": {"interval": 30}}))
        while True:
            raw = await asyncio.wait_for(ws.recv(), 60)
            r = time.time_ns()
            m = orjson.loads(raw)
            if m.get("id") == 1:
                got = m.get("result")
                log("deribit subscribed", got, m.get("error"))
                if not got or len(got) < len(chans):  # raw trades need auth on some accounts: fall back to 100ms
                    alt = [c.replace(".raw", ".100ms") for c in chans if c not in (got or [])]
                    await ws.send(json.dumps({"jsonrpc": "2.0", "id": 3, "method": "public/subscribe", "params": {"channels": alt}}))
            elif m.get("id") == 3:
                log("deribit fallback subscribed", m.get("result"), m.get("error"))
            elif m.get("method") == "heartbeat":
                if (m.get("params") or {}).get("type") == "test_request":
                    await ws.send(json.dumps({"jsonrpc": "2.0", "id": 9, "method": "public/test", "params": {}}))
            elif m.get("method") == "subscription":
                pr = m["params"]
                data, ch = pr["data"], pr["channel"]
                if ch.startswith("trades"):
                    for t in data:
                        out.add("deribit", {"r": r, "x": t.get("timestamp"), "ch": ch, "p": t.get("price"),
                                            "a": t.get("amount"), "side": t.get("direction"), "id": t.get("trade_id")})
                else:
                    out.add("deribit", {"r": r, "x": data.get("timestamp"), "ch": ch, "bid": data.get("best_bid_price"),
                                        "bq": data.get("best_bid_amount"), "ask": data.get("best_ask_price"),
                                        "aq": data.get("best_ask_amount"), "mark": data.get("mark_price"),
                                        "idx": data.get("index_price"), "last": data.get("last_price")})


# ---- Polymarket depth ----
def apply_msg(books, ev):
    """Apply one market-channel event to books {token: (bids{px: size}, asks{px: size})}.
    -> set of tokens touched. Prices kept as strings' float values."""
    et = ev.get("event_type")
    if et == "book":
        a = ev.get("asset_id")
        if a not in books:
            return set()
        books[a] = tuple({float(v["price"]): float(v["size"]) for v in ev.get(s) or () if float(v["size"]) > 0}
                         for s in ("bids", "asks"))
        return {a}
    if et == "price_change":
        ch = ev.get("price_changes")
        if ch is None:
            ch = [dict(c, asset_id=ev.get("asset_id")) for c in ev.get("changes") or ()]
        touched = set()
        for c in ch:
            a = c.get("asset_id")
            if a not in books:
                continue
            side = books[a][0 if c["side"] == "BUY" else 1]
            p, s = float(c["price"]), float(c["size"])
            if s > 0:
                side[p] = s
            else:
                side.pop(p, None)
            touched.add(a)
        return touched
    return set()


def top(book, n=DEPTH):
    b, a = book
    return [[p, b[p]] for p in sorted(b, reverse=True)[:n]], [[p, a[p]] for p in sorted(a)[:n]]


async def pm_window(tf, epoch, out, sl=None, feed="pmbook"):
    sl = sl or f"btc-updown-{tf}m-{epoch}"
    toks = None
    for _ in range(20):
        try:
            m = (await asyncio.to_thread(lambda: json.load(urllib.request.urlopen(GAMMA + sl, timeout=10))))
            if m:
                ids, names = json.loads(m[0]["clobTokenIds"]), [n.lower() for n in json.loads(m[0]["outcomes"])]
                toks = dict(zip(ids, names))
                break
        except Exception as e:  # noqa: BLE001
            log("gamma", sl, repr(e)[:120])
        await asyncio.sleep(3)
    if not toks:
        log("no market", sl)
        return
    end = epoch + tf * 60 + 3
    while time.time() < end:
        books, last = {t: ({}, {}) for t in toks}, {}
        try:
            async with websockets.connect(PM_WS, open_timeout=10, ping_interval=None, max_size=None) as ws:
                await ws.send(json.dumps({"assets_ids": list(toks), "type": "market"}))
                nxt = time.time() + 10
                while time.time() < end:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), 5)
                    except asyncio.TimeoutError:
                        raw = None
                    r = time.time_ns()
                    if r / 1e9 > nxt:
                        await ws.send("PING")
                        nxt = r / 1e9 + 10
                    if not raw or raw in ("PONG", b"PONG"):
                        continue
                    ev = orjson.loads(raw)
                    for e in ev if isinstance(ev, list) else (ev,):
                        x = int(e.get("timestamp") or 0)
                        if e.get("event_type") == "last_trade_price" and e.get("asset_id") in toks:
                            out.add(feed, {"r": r, "x": x, "slug": sl, "tok": toks[e["asset_id"]], "ev": "trade",
                                               "p": e.get("price"), "sz": e.get("size"), "side": e.get("side"),
                                               "fee": e.get("fee_rate_bps"), "tx": e.get("transaction_hash")})
                            continue
                        for a in apply_msg(books, e):
                            bb, aa = top(books[a])
                            if (bb, aa) != last.get(a):
                                last[a] = (bb, aa)
                                out.add(feed, {"r": r, "x": x, "slug": sl, "tok": toks[a], "b": bb, "a": aa})
        except Exception as e:  # noqa: BLE001
            log("reconnect pm", sl, repr(e)[:160])
            STATS["pm_reconnects"] = STATS.get("pm_reconnects", 0) + 1
            if time.time() < end:
                out.add(feed, {"r": time.time_ns(), "x": 0, "slug": sl, "ev": "drop"})
                await asyncio.sleep(1)


def slug_1h(name, epoch):
    """BTC/ETH 1h up/down slug (Binance 1H candle markets), keyed by the ET start hour."""
    t = datetime.fromtimestamp(epoch, ZoneInfo("America/New_York"))
    return f"{name}-up-or-down-{t.strftime('%B').lower()}-{t.day}-{t.year}-{t.hour % 12 or 12}{'am' if t.hour < 12 else 'pm'}-et"


async def pm_sched(out):
    seen, tasks = set(), set()
    while True:
        now = time.time()
        jobs = [(tf, None) for tf in (5, 15)] + [(60, nm) for nm in ("bitcoin", "ethereum")]
        for tf, nm in jobs:
            w = tf * 60
            for e in (int(now // w) * w, int(now // w) * w + w):
                if (tf, e, nm) not in seen and now >= e - LEAD_S and now < e + w:
                    seen.add((tf, e, nm))
                    job = pm_window(tf, e, out) if nm is None else pm_window(tf, e, out, slug_1h(nm, e), "pmbook1h")
                    t = asyncio.create_task(job)
                    tasks.add(t)
                    t.add_done_callback(tasks.discard)
        seen = {k for k in seen if k[1] > now - 7200}
        await asyncio.sleep(1)


def prune(root, keep):
    if keep <= 0:
        return
    cut = (datetime.now(timezone.utc) - timedelta(days=keep)).date().isoformat()
    for d in Path(root).glob("????-??-??"):
        if d.is_dir() and d.name < cut:
            shutil.rmtree(d)
            log("pruned", d.name)


async def housekeeping(out, keep=0):
    k = 0
    prune(out.root, keep)
    while True:
        await asyncio.sleep(5)
        out.flush()
        k += 1
        if k % 60 == 0:
            log("rows", dict(out.n), "stats", dict(STATS))
        if k % 720 == 360:  # hourly
            prune(out.root, keep)


async def run(a):
    out = Out(a.out)
    if a.polybolt_creds:
        jobs = [keep("polybolt", lambda o: polybolt(o, a.polybolt_creds), out), housekeeping(out, a.keep_days)]
    else:
        jobs = [keep("rtds", rtds, out), housekeeping(out, a.keep_days)]
    if not a.no_coinbase:
        jobs.append(keep("coinbase", coinbase, out))
    if not a.no_deribit:
        jobs.append(keep("deribit", deribit, out))
    if not a.no_pmbook:
        jobs.append(pm_sched(out))
    log("start", {"out": a.out, "keep_days": a.keep_days, "coinbase": not a.no_coinbase, "deribit": not a.no_deribit,
                  "pmbook": not a.no_pmbook, "prices": "polybolt" if a.polybolt_creds else "rtds"})
    await asyncio.gather(*jobs)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path.home() / "feeds-rec"))
    ap.add_argument("--keep-days", type=int, default=30, help="delete day folders older than this (0 = never)")
    ap.add_argument("--no-coinbase", action="store_true")
    ap.add_argument("--no-deribit", action="store_true")
    ap.add_argument("--no-pmbook", action="store_true", help="also drops the BTC/ETH 1h pmbook1h stream")
    ap.add_argument("--polybolt-creds", default="", help="CLOB L2 API creds JSON for PolyBolt reference prices")
    ap.add_argument("--probe", action="store_true", help="print PolyBolt frames for 30 s and exit (needs --polybolt-creds)")
    a = ap.parse_args()
    asyncio.run(polybolt(None, a.polybolt_creds, probe=True) if a.probe else run(a))
