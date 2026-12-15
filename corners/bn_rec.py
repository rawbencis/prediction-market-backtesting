"""Part 4 recorder (brief-1215-corners): Binance USD-M bookTicker, aggTrade and trade for BTCUSDT / ETHUSDT.

Public streams only, no keys. One socket per stream kind. Compact binary, one file per UTC hour:
  cache/rec/bn/bn-YYYYMMDD-HH.bin, rows of ROW:
    kind  u8   0 bookTicker, 1 aggTrade, 2 trade, 9 reconnect marker
    sym   u8   0 BTCUSDT, 1 ETHUSDT
    l     i64  local receipt, microseconds (time.time_ns() // 1000, taken right after recv)
    E     i64  event time ms
    T     i64  transaction / trade time ms
    a     i32  bookTicker: bid; trades: price          (price x 100)
    b     i32  bookTicker: ask; trades: 1 if the buyer is the maker (taker SELL), else 0
    sa    f32  bid size / trade size
    sb    f32  ask size / 0
bookTicker rows are written when the bid or ask PRICE changed, plus every KEEP-th unchanged message (so the delay
distribution of the stream is sampled without storing every size change). cache/rec/bn/stats.csv has one line a
minute: messages per kind, rows written, process CPU seconds, cgroup throttle counters.
Usage: python corners/bn_rec.py --until 2026-12-15T20:00 --min-free-gb 12
"""

import argparse
import asyncio
import datetime as dt
import os
import shutil
import struct
import time
from pathlib import Path

import orjson
import websockets

ROW = struct.Struct("<BBqqqiiff")
SYMS = {"BTCUSDT": 0, "ETHUSDT": 1}
# Since the endpoint split, bookTicker and trade are served under /public, aggTrade under /market (probed 08:45 UTC).
WS = "wss://fstream.binance.com/%s/stream?streams="
PATH = {"bookTicker": "public", "aggTrade": "market", "trade": "public"}
KINDS = {"bookTicker": 0, "aggTrade": 1, "trade": 2}
KEEP = 25
OUT = Path("cache/rec/bn")


class Sink:
    def __init__(self):
        OUT.mkdir(parents=True, exist_ok=True)
        self.hour, self.f = None, None
        self.n = [0, 0, 0]
        self.rows = 0

    def write(self, b):
        h = time.strftime("%Y%m%d-%H", time.gmtime())
        if h != self.hour:
            if self.f:
                self.f.close()
            self.f = open(OUT / f"bn-{h}.bin", "ab")
            self.hour = h
        self.f.write(b)
        self.rows += 1


async def run(kind, sink, stop):
    url = WS % PATH[kind] + "/".join(f"{s.lower()}@{kind}" for s in SYMS)
    k = KINDS[kind]
    last = {0: (0, 0), 1: (0, 0)}
    skip = {0: 0, 1: 0}
    lastkey = {0: None, 1: None}
    while time.time() < stop:
        try:
            async with websockets.connect(url, max_queue=4096, ping_interval=None) as ws:
                sink.write(ROW.pack(9, k, time.time_ns() // 1000, 0, 0, 0, 0, 0.0, 0.0))
                while time.time() < stop:
                    raw = await asyncio.wait_for(ws.recv(), 30)
                    l = time.time_ns() // 1000
                    if k == 0:
                        # fast path: most bookTicker messages change sizes only; compare the price substrings unparsed
                        i = raw.find('"b":"')
                        j = raw.find('"a":"', i)
                        key = (raw[i + 5 : raw.find('"', i + 5)], raw[j + 5 : raw.find('"', j + 5)])
                        s = 1 if '"s":"ETH' in raw else 0
                        if key == lastkey[s]:
                            sink.n[0] += 1
                            skip[s] += 1
                            if skip[s] < KEEP:
                                continue
                        lastkey[s] = key
                    d = orjson.loads(raw)["data"]
                    s = SYMS.get(d.get("s"))
                    if s is None:
                        continue
                    if k == 0:
                        if skip[s] < KEEP:
                            sink.n[0] += 1
                        a, b = round(float(d["b"]) * 100), round(float(d["a"]) * 100)
                        if (a, b) == last[s]:
                            skip[s] += 1
                            if skip[s] < KEEP:
                                continue
                        skip[s] = 0
                        last[s] = (a, b)
                        sink.write(ROW.pack(0, s, l, d["E"], d["T"], a, b, float(d["B"]), float(d["A"])))
                    else:
                        sink.n[k] += 1
                        sink.write(ROW.pack(k, s, l, d["E"], d["T"], round(float(d["p"]) * 100), 1 if d["m"] else 0, float(d["q"]), 0.0))
        except Exception as e:  # noqa: BLE001
            with open(OUT / "errors.log", "a") as f:
                f.write(f"{time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())} {kind} {type(e).__name__} {str(e)[:120]}\n")
            await asyncio.sleep(1)


def throttle():
    try:
        cg = Path("/proc/self/cgroup").read_text().strip().split("::")[-1]
        st = dict(x.split() for x in Path(f"/sys/fs/cgroup{cg}/cpu.stat").read_text().splitlines())
        return st.get("nr_periods", ""), st.get("nr_throttled", ""), st.get("throttled_usec", "")
    except Exception:  # noqa: BLE001
        return "", "", ""


async def stats(sink, stop, min_free):
    p = OUT / "stats.csv"
    if not p.exists():
        p.write_text("utc,bookTicker,aggTrade,trade,rows,cpu_s,nr_periods,nr_throttled,throttled_usec,free_gb\n")
    while time.time() < stop:
        await asyncio.sleep(60 - time.time() % 60)
        free = shutil.disk_usage(Path.home()).free / 2**30
        t = os.times()
        with open(p, "a") as f:
            f.write(",".join(map(str, [time.strftime("%Y-%m-%dT%H:%M", time.gmtime()), *sink.n, sink.rows, round(t.user + t.system, 1), *throttle(), round(free, 1)])) + "\n")
        sink.n = [0, 0, 0]
        if sink.f:
            sink.f.flush()
        if free < min_free:
            raise SystemExit(f"free space {free:.1f} GB below {min_free}")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", required=True)
    ap.add_argument("--min-free-gb", type=float, default=12)
    a = ap.parse_args()
    stop = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc).timestamp()
    sink = Sink()
    await asyncio.gather(*(run(k, sink, stop) for k in KINDS), stats(sink, stop, a.min_free_gb))


if __name__ == "__main__":
    asyncio.run(main())
