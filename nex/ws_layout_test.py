"""A2 live test (read-only, public data, no keys): where does the market-channel lag come from, and does another
subscription layout or the REST book remove it?

Re-opened together 8 s before every BTC 5m window:
  A  lean : WS, the coming BTC 5m window's UP token only (the recorder's layout: one token per socket)
  B  fat  : WS, 40 tokens (BTC 5m UP/DOWN + other assets' 5m, all 15m, the following windows)
  C  bba  : WS, BTC 5m UP/DOWN with custom_feature_enabled (best_bid_ask events, if the server sends them)
  R  rest : GET clob /book?token_id=<UP> every REST_GAP s (<= 2 requests/s on that host)
Binary log <out>.bin, one row per frame that carries the BTC UP token (dtype ROW):
  conn (0 A, 1 B, 2 C), kind (0 price_change, 1 book, 2 last_trade_price, 3 best_bid_ask, 9 error/reconnect),
  local_us, exchange timestamp ms, seq, best bid, best ask (1e-4 $), entries in frame
CSV <out>.rest.csv: send_us, recv_us, timestamp ms, bid, bid size, ask, ask size.
CSV <out>.sec.csv:  per connection and local second: frames, bytes (all tokens), process CPU seconds so far.
<out>.raw.jsonl: first RAW_N raw frames per connection and cycle 0 (message shape after NEX).

One process per role (a single Python loop cannot keep up with three sockets at 4,000 frames/s each):
Usage: for r in A B C R; do python nex/ws_layout_test.py --minutes 30 --roles $r --out cache/ws_layout/run1$r & done
"""

import argparse
import asyncio
import json
import struct
import time
import urllib.request
from pathlib import Path

import orjson
import websockets

PM_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA = "https://gamma-api.polymarket.com/markets?"
BOOK = "https://clob.polymarket.com/book?token_id="
ASSETS = ("btc", "eth", "sol", "xrp", "doge")
ROW = struct.Struct("<BBqqIHHH")
KIND = {"price_change": 0, "book": 1, "last_trade_price": 2, "best_bid_ask": 3}
RAW_N, LEAD_S, REST_GAP = 30, 8, 0.6


def http(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ws-layout-test"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.read()


def gamma(slugs):
    out = {}
    for m in json.loads(http(GAMMA + "&".join(f"slug={s}" for s in slugs))):
        try:
            names = [n.upper() for n in json.loads(m["outcomes"])]
            toks = json.loads(m["clobTokenIds"])
            out[m["slug"]] = (toks[names.index("UP")], toks[names.index("DOWN")])
        except (KeyError, ValueError, TypeError):
            continue
    return out


def plan(epoch):
    e15 = epoch // 900 * 900
    s = [f"btc-updown-5m-{epoch}"]
    s += [f"{a}-updown-5m-{epoch}" for a in ASSETS[1:]]
    s += [f"{a}-updown-15m-{e15}" for a in ASSETS]
    s += [f"{a}-updown-5m-{epoch + 300}" for a in ASSETS]
    s += [f"{a}-updown-15m-{e15 + 900}" for a in ASSETS]
    return s


def c4(v):
    try:
        return int(round(float(v) * 10000))
    except (TypeError, ValueError):
        return 0


async def conn(ci, sub, up, end, bw, raw, sec, keep_raw):
    nraw = 0
    while time.time() < end:
        try:
            async with websockets.connect(PM_WS, open_timeout=10, ping_interval=None, max_size=None) as ws:
                await ws.send(json.dumps(sub))
                nxt = time.time() + 10
                while time.time() < end:
                    try:
                        m = await asyncio.wait_for(ws.recv(), 2)
                    except asyncio.TimeoutError:
                        m = None
                    lus = time.time_ns() // 1000
                    if lus / 1e6 >= nxt:
                        await ws.send("PING")
                        nxt = lus / 1e6 + 10
                    if not m or m in ("PONG", b"PONG"):
                        continue
                    k = (ci, lus // 1000000)
                    s = sec.get(k)
                    if s is None:
                        s = sec[k] = [0, 0]
                    s[0] += 1
                    s[1] += len(m)
                    if keep_raw and nraw < RAW_N:
                        nraw += 1
                        raw.write(json.dumps({"c": ci, "l": lus, "m": m if isinstance(m, str) else m.decode()}) + "\n")
                    if not isinstance(m, str):
                        m = m.decode()
                    i = m.find(up)
                    if i < 0:
                        continue
                    if m.startswith('{"market"') and '"price_changes"' in m[:120]:  # fast path, no JSON parse
                        j = m.find('"best_bid":"', i)
                        k2 = m.find('"best_ask":"', i)
                        q = m.find('"seq":', i)
                        t = m.rfind('"timestamp":"')
                        try:
                            bw.write(ROW.pack(ci, 0, lus, int(m[t + 13:m.index('"', t + 13)]),
                                              int(m[q + 6:min(x for x in (m.find(",", q), m.find("}", q)) if x > 0)]) & 0xFFFFFFFF,
                                              c4(m[j + 12:m.index('"', j + 12)]), c4(m[k2 + 12:m.index('"', k2 + 12)]),
                                              min(m.count('"asset_id"'), 65535)))  # fmt: skip
                            continue
                        except (ValueError, struct.error):
                            pass
                    ev = orjson.loads(m)
                    for e in ev if isinstance(ev, list) else (ev,):
                        et = e.get("event_type")
                        kd = KIND.get(et)
                        if kd is None:
                            continue
                        ts = int(e.get("timestamp") or 0)
                        if kd == 0:
                            ch = e.get("price_changes") or ()
                            for c in ch:
                                if c.get("asset_id") == up:
                                    bw.write(ROW.pack(ci, 0, lus, ts, int(c.get("seq") or 0) & 0xFFFFFFFF, c4(c.get("best_bid")),
                                                      c4(c.get("best_ask")), min(len(ch), 65535)))  # fmt: skip
                                    break
                        elif e.get("asset_id") == up:
                            if kd == 1:
                                b, a = e.get("bids") or (), e.get("asks") or ()
                                bb = max((c4(v["price"]) for v in b), default=0)
                                ba = min((c4(v["price"]) for v in a), default=0)
                                bw.write(ROW.pack(ci, 1, lus, ts, int(e.get("seq") or 0) & 0xFFFFFFFF, bb, ba, min(len(b) + len(a), 65535)))
                            elif kd == 2:
                                bw.write(ROW.pack(ci, 2, lus, ts, 0, c4(e.get("price")), 0, 1))
                            else:
                                bw.write(ROW.pack(ci, 3, lus, ts, 0, c4(e.get("best_bid")), c4(e.get("best_ask")), 1))
        except Exception as e:  # noqa: BLE001
            bw.write(ROW.pack(ci, 9, time.time_ns() // 1000, 0, 0, 0, 0, 0))
            print("conn", ci, "error", repr(e)[:120], flush=True)
            await asyncio.sleep(0.5)


async def rest(up, end, rw):
    while time.time() < end:
        t0 = time.time_ns() // 1000
        try:
            j = orjson.loads(await asyncio.to_thread(http, BOOK + up))
            t1 = time.time_ns() // 1000
            b, a = j.get("bids") or (), j.get("asks") or ()
            bb = max(b, key=lambda v: float(v["price"]), default=None)
            ba = min(a, key=lambda v: float(v["price"]), default=None)
            rw.write(f"{t0},{t1},{j.get('timestamp', 0)},{c4(bb['price']) if bb else 0},{bb['size'] if bb else 0},"
                     f"{c4(ba['price']) if ba else 0},{ba['size'] if ba else 0}\n")  # fmt: skip
        except Exception as e:  # noqa: BLE001
            rw.write(f"{t0},{time.time_ns() // 1000},0,0,0,0,0\n")
            print("rest error", repr(e)[:100], flush=True)
        await asyncio.sleep(max(REST_GAP - (time.time_ns() // 1000 - t0) / 1e6, 0.05))


async def main(a):
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stop, sec, cyc = time.time() + a.minutes * 60, {}, 0
    with open(f"{out}.bin", "ab") as bw, open(f"{out}.raw.jsonl", "a") as raw, open(f"{out}.rest.csv", "a") as rw, \
            open(f"{out}.sec.csv", "a") as sw, open(f"{out}.cycles.csv", "a") as cw:  # fmt: skip
        while time.time() < stop:
            now = time.time()
            epoch = int((now + LEAD_S + 2) // 300) * 300
            end = min(epoch + 300 - LEAD_S, stop)
            if end - now < 12:
                await asyncio.sleep(max(end - now, 0) + 0.5)
                continue
            try:
                mk = await asyncio.to_thread(gamma, plan(epoch))
            except Exception as e:  # noqa: BLE001
                print("gamma", repr(e)[:120], flush=True)
                await asyncio.sleep(2)
                continue
            b = mk.get(f"btc-updown-5m-{epoch}")
            if not b:
                await asyncio.sleep(2)
                continue
            fat = [t for s in plan(epoch) if s in mk for t in mk[s]][:40]
            cw.write(f"{time.time_ns() // 1000},{epoch},{len(fat)},{b[0]}\n")
            print(f"cycle {epoch}: fat {len(fat)} tokens, {end - time.time():.0f} s", flush=True)
            jobs = {
                "A": lambda: conn(0, {"assets_ids": [b[0]], "type": "market"}, b[0], end, bw, raw, sec, cyc == 0),
                "B": lambda: conn(1, {"assets_ids": fat, "type": "market"}, b[0], end, bw, raw, sec, cyc == 0),
                "C": lambda: conn(2, {"assets_ids": list(b), "type": "market", "custom_feature_enabled": True}, b[0], end, bw, raw, sec, cyc == 0),
                "R": lambda: rest(b[0], end, rw),
            }  # fmt: skip
            await asyncio.gather(*(jobs[r]() for r in a.roles))
            cyc += 1
            cpu = time.process_time()
            for (ci, s), (n, by) in sorted(sec.items()):
                sw.write(f"{ci},{s},{n},{by},{cpu:.1f}\n")
            sec.clear()
            for f in (bw, rw, sw, cw, raw):
                f.flush()
    print("done", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--minutes", type=float, default=30)
    p.add_argument("--out", default="cache/ws_layout/run1")
    p.add_argument("--roles", default="ABCR", help="one process per role keeps the client out of the measurement: --roles A, B, C, R")
    asyncio.run(main(p.parse_args()))
