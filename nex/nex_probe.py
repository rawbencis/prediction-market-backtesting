"""NEX latency probe (Dublin). Places a post-only GTC BUY 5 @ 1c on the current BTC 5m Up token, then cancels it,
N times. Never marketable: max exposure 5 x $0.01 per order. LIVE ORDERS: run only with the operator's go-ahead.
Per order: send->HTTP ack, send->user-feed PLACEMENT, send->market-feed visible (+5 at 1c),
           cancel->HTTP ack, cancel->user-feed CANCELLATION, cancel->market-feed gone.
--signal BP: fire each order on a Binance USD-M BTCUSDT move >= BP bp in 500 ms (engine under load) instead of every 3 s.
Env: PM_PK (private key), PM_FUNDER, PM_SIG_TYPE (default 2); L2 creds derived from the key.
Usage: python nex/nex_probe.py --n 20 [--signal 8] [--out ~/nex-probe.csv] [--dry]
"""

import argparse
import asyncio
import csv
import json
import os
import time
from pathlib import Path

import requests
import websockets
from py_clob_client_v2 import ClobClient, OrderArgs, OrderType
from py_clob_client_v2.clob_types import OrderPayload

HOST, CHAIN = "https://clob.polymarket.com", 137
WS_MKT = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
WS_USR = "wss://ws-subscriptions-clob.polymarket.com/ws/user"
BN = "wss://fstream.binance.com/ws/btcusdt@aggTrade"
PX, SZ = 0.01, 5.0
now = lambda: time.time() * 1000


def market():
    e = int(time.time()) // 300 * 300
    if e + 300 - time.time() < 120:
        e += 300
    m = requests.get(
        "https://gamma-api.polymarket.com/markets", params={"slug": f"btc-updown-5m-{e}"}, timeout=5
    ).json()[0]
    names = [n.upper() for n in json.loads(m["outcomes"])]
    return m["conditionId"], json.loads(m["clobTokenIds"])[names.index("UP")], e


class Probe:
    def __init__(self, cl, cond, tok):
        self.cl, self.cond, self.tok = cl, cond, tok
        self.lvl, self.ev, self.cur = None, {}, None  # size at 1c; order_id -> {event: local ms}

    def mark(self, oid, k):
        self.ev.setdefault(oid, {}).setdefault(k, now())

    async def mkt(self):
        async with websockets.connect(WS_MKT, ping_interval=10) as ws:
            await ws.send(json.dumps({"assets_ids": [self.tok], "type": "market"}))
            async for raw in ws:
                t = now()
                msg = json.loads(raw) if raw != "PONG" else []
                for e in msg if isinstance(msg, list) else [msg]:
                    if e.get("event_type") == "book" and e.get("asset_id") == self.tok:
                        self.lvl = sum(
                            float(v["size"]) for v in e.get("bids", []) if float(v["price"]) == PX
                        )
                    for c in e.get("price_changes") or []:
                        if (
                            c.get("asset_id") != self.tok
                            or c.get("side") != "BUY"
                            or float(c["price"]) != PX
                        ):
                            continue
                        s, d = float(c["size"]), float(c["size"]) - (self.lvl or 0)
                        self.lvl = s
                        if self.cur and abs(d - SZ) < 1e-6:
                            self.ev.setdefault(self.cur, {}).setdefault("mkt_vis", t)
                        elif self.cur and abs(d + SZ) < 1e-6:
                            self.ev.setdefault(self.cur, {}).setdefault("mkt_gone", t)

    async def usr(self):
        c = self.cl.creds
        async with websockets.connect(WS_USR, ping_interval=10) as ws:
            auth = {"apiKey": c.api_key, "secret": c.api_secret, "passphrase": c.api_passphrase}
            await ws.send(json.dumps({"auth": auth, "markets": [self.cond], "type": "user"}))
            async for raw in ws:
                t = now()
                msg = json.loads(raw) if raw != "PONG" else []
                for e in msg if isinstance(msg, list) else [msg]:
                    if e.get("event_type") == "order" and e.get("id"):
                        k = {"PLACEMENT": "usr_place", "CANCELLATION": "usr_cancel"}.get(
                            e.get("type"), "usr_" + str(e.get("type"))
                        )
                        self.ev.setdefault(e["id"], {}).setdefault(k, t)

    async def once(self, tag):
        o = await asyncio.to_thread(
            self.cl.create_order, OrderArgs(token_id=self.tok, price=PX, size=SZ, side="BUY")
        )
        t0 = now()
        r = await asyncio.to_thread(self.cl.post_order, o, OrderType.GTC, True)
        t1 = now()
        oid = (r or {}).get("orderID") or (r or {}).get("orderId")
        if not oid:
            return dict(tag=tag, t_send=int(t0), err=json.dumps(r)[:200])
        self.cur = oid
        self.ev.setdefault(oid, {})
        await asyncio.sleep(1.0)
        t2 = now()
        await asyncio.to_thread(self.cl.cancel_order, OrderPayload(orderID=oid))
        t3 = now()
        await asyncio.sleep(1.0)
        self.cur, e = None, self.ev.get(oid, {})
        rel = lambda k, b: round(e[k] - b, 1) if k in e else ""
        return dict(tag=tag, t_send=int(t0), oid=oid, send_ack=round(t1 - t0, 1), send_usr=rel("usr_place", t0),
                    send_mkt=rel("mkt_vis", t0), cxl_ack=round(t3 - t2, 1), cxl_usr=rel("usr_cancel", t2),
                    cxl_mkt=rel("mkt_gone", t2), err="")  # fmt: skip


async def signals(bp, q):
    hist = []
    async with websockets.connect(BN, ping_interval=10) as ws:
        last = 0
        async for raw in ws:
            d = json.loads(raw)
            T, p = int(d["T"]), float(d["p"])
            hist.append((T, p))
            while hist and hist[0][0] < T - 500:
                hist.pop(0)
            if abs(p / hist[0][1] - 1) * 1e4 >= bp and T - last >= 2000:
                last = T
                q.put_nowait(T)


async def main(a):
    cl = ClobClient(HOST, CHAIN, key=os.environ["PM_PK"], signature_type=int(os.environ.get("PM_SIG_TYPE", 2)),
                    funder=os.environ.get("PM_FUNDER"))  # fmt: skip
    cl.set_api_creds(cl.create_or_derive_api_key())
    cond, tok, e = market()
    print("market", e, cond, tok[:12], "server ok", cl.get_ok(), flush=True)
    if a.dry:
        return
    p, q = Probe(cl, cond, tok), asyncio.Queue()
    bg = [asyncio.create_task(p.mkt()), asyncio.create_task(p.usr())]
    if a.signal:
        bg.append(asyncio.create_task(signals(a.signal, q)))
    await asyncio.sleep(3)
    new = not a.out.exists()
    with a.out.open("a", newline="") as f:
        w = None
        for i in range(a.n):
            if time.time() > e + 280:  # market about to close: stop rather than chase the next one
                print("window ending, stop", flush=True)
                break
            tag = "idle"
            if a.signal:
                T = await q.get()
                tag = f"sig{int(now() - T)}"
            row = await p.once(tag)
            w = w or csv.DictWriter(
                f,
                fieldnames=list(row)
                + [
                    k
                    for k in (
                        "oid",
                        "send_ack",
                        "send_usr",
                        "send_mkt",
                        "cxl_ack",
                        "cxl_usr",
                        "cxl_mkt",
                    )
                    if k not in row
                ],
            )
            if new:
                w.writeheader()
                new = False
            w.writerow(row)
            f.flush()
            print(row, flush=True)
            if not a.signal:
                await asyncio.sleep(3)
    await asyncio.to_thread(cl.cancel_all)
    for t in bg:
        t.cancel()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--signal", type=float, default=0)
    ap.add_argument("--out", type=Path, default=Path.home() / "nex-probe.csv")
    ap.add_argument("--dry", action="store_true", help="auth + market lookup only, no orders")
    asyncio.run(main(ap.parse_args()))
