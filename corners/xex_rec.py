"""Part 4 item 4 recorder (brief-1215-corners): BTC perps on Binance, OKX, Bybit and Hyperliquid as received on this box.
Public streams only, no keys. Rows (ROW) in cache/rec/xex/xex-YYYYMMDD-HH.bin:
  venue u8 (0 Binance USD-M BTCUSDT, 1 OKX BTC-USDT-SWAP, 2 Bybit linear BTCUSDT, 3 Hyperliquid BTC)
  kind  u8 (0 best bid/ask: a = bid, b = ask, written when a price changes; 1 trade: a = price, b = size, negative for a taker sell;
            2 Binance raw trade stream (venue 0 only; kind 1 is aggTrade there); 9 reconnect)
  l i64 local receipt us, x i64 the venue's own timestamp ms, a f64, b f64
Usage: python corners/xex_rec.py --until 2026-12-15T17:15 --min-free-gb 12
"""

import argparse
import asyncio
import datetime as dt
import json
import shutil
import struct
import time
from pathlib import Path

import orjson
import websockets

ROW = struct.Struct("<BBqqdd")
OUT = Path("cache/rec/xex")


class Sink:
    def __init__(self):
        OUT.mkdir(parents=True, exist_ok=True)
        self.hour, self.f, self.rows = None, None, 0

    def write(self, *v):
        h = time.strftime("%Y%m%d-%H", time.gmtime())
        if h != self.hour:
            if self.f:
                self.f.close()
            self.f, self.hour = open(OUT / f"xex-{h}.bin", "ab"), h
        self.f.write(ROW.pack(*v))
        self.rows += 1


def now():
    return time.time_ns() // 1000


async def loop(name, venue, url, subs, handle, sink, stop, ping=None):
    while time.time() < stop:
        try:
            async with websockets.connect(url, open_timeout=10, ping_interval=None, max_queue=4096) as ws:
                for s in subs:
                    await ws.send(json.dumps(s))
                sink.write(venue, 9, now(), 0, 0.0, 0.0)
                nxt = time.time() + 15
                st = {}
                while time.time() < stop:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), 5)
                    except asyncio.TimeoutError:
                        raw = None
                    l = now()
                    if ping and time.time() >= nxt:
                        await ws.send(ping)
                        nxt = time.time() + 15
                    if raw:
                        handle(raw, l, sink, st)
        except Exception as e:  # noqa: BLE001
            with open(OUT / "errors.log", "a") as f:
                f.write(f"{time.strftime('%H:%M:%S', time.gmtime())} {name} {type(e).__name__} {str(e)[:120]}\n")
            await asyncio.sleep(1)


def h_binance_bt(raw, l, sink, st):
    i = raw.find('"b":"')
    j = raw.find('"a":"', i)
    key = (raw[i + 5 : raw.find('"', i + 5)], raw[j + 5 : raw.find('"', j + 5)])
    if key == st.get("k"):
        return
    st["k"] = key
    d = orjson.loads(raw)["data"]
    sink.write(0, 0, l, d["E"], float(d["b"]), float(d["a"]))


def h_binance_tr(kind):
    def h(raw, l, sink, st):
        d = orjson.loads(raw)["data"]
        p = float(d["p"])
        if p > 0:
            sink.write(0, kind, l, d["T"], p, -float(d["q"]) if d["m"] else float(d["q"]))

    return h


def h_okx(raw, l, sink, st):
    if raw == "pong":
        return
    m = orjson.loads(raw)
    ch = (m.get("arg") or {}).get("channel")
    for d in m.get("data") or ():
        if ch == "trades":
            sink.write(1, 1, l, int(d["ts"]), float(d["px"]), -float(d["sz"]) if d["side"] == "sell" else float(d["sz"]))
        elif ch == "bbo-tbt" and d.get("bids") and d.get("asks"):
            k = (d["bids"][0][0], d["asks"][0][0])
            if k != st.get("k"):
                st["k"] = k
                sink.write(1, 0, l, int(d["ts"]), float(k[0]), float(k[1]))


def h_bybit(raw, l, sink, st):
    m = orjson.loads(raw)
    t = m.get("topic") or ""
    if t.startswith("publicTrade"):
        for d in m.get("data") or ():
            sink.write(2, 1, l, int(d["T"]), float(d["p"]), -float(d["v"]) if d["S"] == "Sell" else float(d["v"]))
    elif t.startswith("orderbook"):
        d = m.get("data") or {}
        if d.get("b"):
            st["b"] = d["b"][0][0]
        if d.get("a"):
            st["a"] = d["a"][0][0]
        k = (st.get("b"), st.get("a"))
        if k[0] and k[1] and k != st.get("k"):
            st["k"] = k
            sink.write(2, 0, l, int(m.get("ts") or 0), float(k[0]), float(k[1]))


def h_hl(raw, l, sink, st):
    m = orjson.loads(raw)
    ch, d = m.get("channel"), m.get("data")
    if ch == "trades":
        for x in d or ():
            sink.write(3, 1, l, int(x["time"]), float(x["px"]), -float(x["sz"]) if x["side"] == "A" else float(x["sz"]))
    elif ch == "bbo" and d and d.get("bbo") and d["bbo"][0] and d["bbo"][1]:
        k = (d["bbo"][0]["px"], d["bbo"][1]["px"])
        if k != st.get("k"):
            st["k"] = k
            sink.write(3, 0, l, int(d["time"]), float(k[0]), float(k[1]))


async def guard(sink, stop, min_free):
    while time.time() < stop:
        await asyncio.sleep(60)
        if sink.f:
            sink.f.flush()
        if shutil.disk_usage(Path.home()).free / 2**30 < min_free:
            raise SystemExit("free space below the limit")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", required=True)
    ap.add_argument("--min-free-gb", type=float, default=12)
    a = ap.parse_args()
    stop = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc).timestamp()
    sink = Sink()
    B = "wss://fstream.binance.com/%s/stream?streams=btcusdt@%s"
    tasks = [
        loop("bn-bookTicker", 0, B % ("public", "bookTicker"), [], h_binance_bt, sink, stop),
        loop("bn-aggTrade", 0, B % ("market", "aggTrade"), [], h_binance_tr(1), sink, stop),
        loop("bn-trade", 0, B % ("public", "trade"), [], h_binance_tr(2), sink, stop),
        loop("okx", 1, "wss://ws.okx.com/ws/v5/public", [{"op": "subscribe", "args": [{"channel": "trades", "instId": "BTC-USDT-SWAP"}, {"channel": "bbo-tbt", "instId": "BTC-USDT-SWAP"}]}], h_okx, sink, stop, ping="ping"),
        loop("bybit", 2, "wss://stream.bybit.com/v5/public/linear", [{"op": "subscribe", "args": ["publicTrade.BTCUSDT", "orderbook.1.BTCUSDT"]}], h_bybit, sink, stop, ping='{"op":"ping"}'),
        loop("hl", 3, "wss://api.hyperliquid.xyz/ws", [{"method": "subscribe", "subscription": {"type": "trades", "coin": "BTC"}}, {"method": "subscribe", "subscription": {"type": "bbo", "coin": "BTC"}}], h_hl, sink, stop, ping='{"method":"ping"}'),
        guard(sink, stop, a.min_free_gb),
    ]  # fmt: skip
    await asyncio.gather(*tasks)
    if sink.f:
        sink.f.close()


if __name__ == "__main__":
    asyncio.run(main())
