"""Dry-mode probe against local stand-ins for both venues (no outside network): discovery, both sockets, the /book
polls on real connections and threads, the paper trigger, the simulated pair, and the confirmation gate.

Three phases, timed from the start of the run:
  A  0.0 - 3.5 s  /book and the socket agree: Up 0.25 / 0.26 against a Lighter ask of 0.19 -> one trigger; at once a
                  Polymarket BUY of Down at 0.75 (simulated fill), then the Lighter IOC -> one pair
  B  3.5 - 8.0 s  the venue moved (/book: 0.20 / 0.21, no edge) but the socket keeps delivering OLD events that say 0.25
                  (the post-NEX lagging feed) -> those are dropped, so no trigger at all
  C  8.0 - 12 s   /book stops answering; from 8.8 s the socket delivers NEW events that say 0.25 -> the trigger fires on
                  a book no snapshot stands behind -> `pm_unconfirmed`, no order
"""

import asyncio
import http.client
import http.server
import json
import threading
import time

import websockets

from lp_arb import paper as P
from lp_arb import probe as R

MID, UP, DOWN = 13555, "UPTOK", "DOWNTOK"
A_END, B_END, C_WS, RUN_S = 3.5, 8.0, 8.8, 12.0


def records(root, kind):
    out = []
    for f in sorted(root.glob("*.jsonl")):
        out += [r for r in map(json.loads, f.open()) if r["kind"] == kind]
    return out


def test_dry_probe_end_to_end_on_local_venues(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    t0 = time.time()
    e = int(t0) - 100  # a window that started 100 s ago
    slug = f"btc-updown-15m-{e}"
    book_hits = []

    def phase():
        dt = time.time() - t0
        return "A" if dt < A_END else "B" if dt < B_END else "C"

    def pm_book():
        bid, ask = (0.25, 0.26) if phase() == "A" else (0.20, 0.21)
        return dict(market="0xcond", asset_id=UP, timestamp=str(int(time.time() * 1000)), hash="", min_order_size="5", tick_size="0.01",
                    neg_risk=False, bids=[dict(price=str(bid), size="500")], asks=[dict(price=str(ask), size="500")])

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            code = 200
            if self.path.startswith("/api/v1/events"):
                body = {"events": [{"order_books": [{"symbol": f"BTC-UPDOWN-15M-{e}", "market_id": MID}]}]}
            elif self.path.startswith("/api/v1/orderBooks"):
                body = {"order_books": [{"min_base_amount": "5.0000", "supported_size_decimals": 4, "supported_price_decimals": 2}]}
            elif self.path.startswith("/markets"):
                body = [{"slug": slug, "outcomes": '["Up", "Down"]', "clobTokenIds": json.dumps([UP, DOWN]), "feeSchedule": {"rate": 0.05},
                         "version": "v2", "positionIds": [UP, DOWN]}]
            elif self.path.startswith("/book"):
                book_hits.append((time.time() - t0, self.client_address[1]))
                body, code = (pm_book(), 200) if phase() != "C" or "token_id=" + DOWN in self.path else ({"error": "down"}, 503)
            else:
                body, code = {"error": self.path}, 404
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    async def lighter_ws(ws):
        book = {"bids": [{"price": "0.15", "size": "500"}], "asks": [{"price": "0.19", "size": "500"}]}
        async for raw in ws:
            m = json.loads(raw)
            if m.get("type") == "subscribe" and m["channel"] == f"order_book/{MID}":
                break
        await ws.send(json.dumps({"type": "subscribed/order_book", "channel": f"order_book:{MID}", "order_book": book,
                                  "timestamp": int(time.time() * 1000)}))
        while True:
            await asyncio.sleep(0.05)
            await ws.send(json.dumps({"type": "update/order_book", "channel": f"order_book:{MID}", "order_book": book,
                                      "timestamp": int(time.time() * 1000)}))

    async def pm_ws(ws):
        await ws.recv()  # the subscription
        old = int(time.time() * 1000)
        await ws.send(json.dumps([dict(pm_book(), event_type="book")]))
        while True:
            await asyncio.sleep(0.1)
            ph = phase()
            if ph == "A" or ph == "C" and time.time() - t0 < C_WS:
                continue
            ts = old if ph == "B" else int(time.time() * 1000)  # B: the feed is seconds behind; C: it is current
            ch = [("BUY", "0.25", "500"), ("SELL", "0.21", "0"), ("SELL", "0.26", "500")]  # "the book is 0.25 / 0.26"
            await ws.send(json.dumps([{"event_type": "price_change", "market": "0xcond", "timestamp": str(ts),
                                       "price_changes": [dict(asset_id=UP, side=sd, price=p, size=sz) for sd, p, sz in ch]}]))

    async def route(ws):
        try:
            await (lighter_ws(ws) if ws.request.path.startswith("/l") else pm_ws(ws))
        except websockets.ConnectionClosed:
            pass

    async def main():
        async with websockets.serve(route, "127.0.0.1", 0) as wss:
            port = wss.sockets[0].getsockname()[1]
            monkeypatch.setattr(P, "L_REST", base + "/api/v1/")
            monkeypatch.setattr(P, "GAMMA", base + "/markets?")
            monkeypatch.setattr(R, "CLOB", base)
            monkeypatch.setattr(P, "L_WS", f"ws://127.0.0.1:{port}/l")
            monkeypatch.setattr(P, "PM_WS", f"ws://127.0.0.1:{port}/pm")
            pr = R.Probe(R.ProbeLog(tmp_path, R.Redactor()), "dry", stop_at=t0 + RUN_S, stop_file=tmp_path / "STOP")
            pr.rest_client = R.PMRest(host=f"127.0.0.1:{srv.server_address[1]}", conn_cls=http.client.HTTPConnection)
            pr.rest_fetch = pr.rest_client.fetch
            await pr.run()
            return pr

    try:
        pr = asyncio.run(main())
    finally:
        srv.shutdown()

    stop = records(tmp_path, "stop")[0]["t_local"]  # after it the local servers go away and the sockets say so
    assert not [r for r in records(tmp_path, "error") if r["where"] != "pm_rest" and r["t_local"] < stop], records(tmp_path, "error")
    (meta,) = records(tmp_path, "meta")
    assert meta["pm_v2"] is True and meta["l_min"] == 5.0
    trig = records(tmp_path, "trigger")
    rel = lambda r: r["t_local"] - t0  # noqa: E731
    in_a = [r for r in trig if rel(r) < A_END]
    in_b = [r for r in trig if A_END + 0.3 <= rel(r) < B_END]
    in_c = [r for r in trig if rel(r) >= B_END]
    assert in_a and in_a[0]["side"] == "a" and in_a[0]["edge"] > 0.04

    # A: confirmed at the trigger; Polymarket first, at the trigger price, without the paper's 500 ms wait; then Lighter
    pa = next(p for p in records(tmp_path, "persist") if p["id"] == in_a[0]["id"])
    assert pa["pm_confirmed"] is True and pa["decides"] is False
    assert 0 <= pa["ages"]["trigger"]["pm"]["asof_ms"] <= 500
    (po,) = records(tmp_path, "pm_order")
    assert po["id"] == in_a[0]["id"] and po["leg"] == "first" and po["limit"] == 0.75 and po["status"] == "filled"
    assert po["since_trigger_ms"] < 500 and 0 <= po["pm_asof_ms"] <= 500
    (lo,) = records(tmp_path, "l_order")
    assert lo["purpose"] == "hedge" and lo["limit"] == 0.23 and lo["t_send"] > po["t_send"]  # break-even limit, sent second
    (pair,) = records(tmp_path, "pair")
    assert pair["id"] == in_a[0]["id"] and pair["mode"] == "dry" and pair["qty"] == 5.0 and pair["leg_order"] == "pm_first"
    assert pair["lighter_px"] == 0.19 and pair["pm_px"] == 0.75 and pair["pnl_per_share"] > 0.04
    marks = [m for m in records(tmp_path, "mark") if m["id"] == in_a[0]["id"]]
    assert [m["at_s"] for m in marks] == [1, 5] and marks[0]["filled"] is True and marks[0]["vs_mid_c"] == -0.5  # bought at the ask: Down 0.74 / 0.75
    assert marks[1]["vs_mid_c"] == 4.5  # by then the venue's book is Up 0.20 / 0.21 -> Down 0.79 / 0.80

    # B: the venue's book (0.20) is what the probe holds; the socket's old 0.25 never comes back -> no trigger
    assert not in_b, in_b
    # C: the socket alone rebuilds the edge; no snapshot stands behind it -> refused, nothing sent
    assert in_c, [round(rel(r), 2) for r in trig]
    skips = {s["id"]: s for s in records(tmp_path, "skip")}
    for r in in_c:
        assert skips[r["id"]]["reason"] == "pm_unconfirmed" and skips[r["id"]]["at"] == "trigger" and skips[r["id"]]["asof_ms"] > 500

    # the polls: two keep-alive connections, about ten snapshots a second while the venue answers; dropped late events
    live = [t for t, _ in book_hits if 0.5 < t < B_END]
    assert len(live) > 25, len(live)  # about 75 on an idle machine
    assert pr.rest["ws_dropped"] + sum(b["pm_rest"]["ws_dropped"] for b in records(tmp_path, "balance")) >= 10
    assert pr.rest["err"] >= 5 and any(r["where"] == "pm_rest" for r in records(tmp_path, "error"))
    assert records(tmp_path, "probe_stop")[0]["halted"] is None
