"""HP1 live probe: the hour-end pair on Lighter (BTC, ETH), hard pairs only, 5-share clips, hard limits below.

    python hp1/probe.py [--mode dry|live] [--out DIR] [--minutes N]

Pair (frozen, lf1/pair.py): in [T+45m, T+60m) the 1h market (epoch T) and the hour's last 15m market (epoch T+2700)
settle on the same price. lo = lower strike, hi = higher. Up(lo) + Down(hi) pays >= $1, $2 between the strikes.
Trigger: ask(Up, lo) + ask(Down, hi) + both taker fees <= MAX_COST and both top sizes >= QMIN (= pair.py hard_X0).
lo/hi (`legs`), the fee and QMIN are imported from lf1/pair.py; `pair_cost` is pair.py's expression, and a test feeds
the same books to pair.simulate_hour and to this file and asserts identical triggers.

dry  (default) live market data, simulated IOCs against the live book 160 ms after sending; no credentials, no SSM
live loads 3 SSM parameters at start, memory only, redacted from every log line, exception and std stream
"""
import argparse, asyncio, collections, json, re, shutil, signal, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "lf1")]
from pair import legs, QMIN  # noqa: E402  frozen HP1 pair definition
from common import fee  # noqa: E402  frozen fee 0.01 p (1 - p) (tl1/sim.fee, the one pair.py uses)
from lp_arb.paper import Book, http_json, L_REST, L_WS, px  # noqa: E402
from lp_arb import probe as lp  # noqa: E402  Lighter client, signing, redaction, positions (research/lp-arb-probe)

# ======================= hard limits (do not move to config) =======================
MAX_COST = 1.00          # trigger: pair cost after both fees <= this
NEAR_COST = 1.02         # log-only: `near` episodes
QTY = 5.0                # shares per leg
OPEN_COST_CAP = 15.0     # unsettled cost (price + fee) of all legs
DAY_LOSS_CAP = 5.0       # realised, per UTC day -> STOP
TOTAL_LOSS_CAP = 10.0    # realised, all time -> STOP
MAX_ATTEMPTS = 20
MAX_DAYS = 14
LAST_GUARD_S = 3.0       # no sends in the last 3 s of the hour
RETRY_WINDOW_S = 1.0     # lone leg: one retry of the missing leg within 1 s
COOL_S = 1.0             # re-trigger only >= 1 s later and on a changed quote (pair.py COOL_US)
MIN_FREE_GB = 10.0
LOG_CAP = 5 * 1024 * 1024
EVERY_S = 60             # balance + health
STRIKE_POLL_S = 10
SETTLE_POLL_S = 30
SETTLE_MAX_S = 3600
L_FILL_TIMEOUT_S, L_POLL_S = 3.0, 0.3
SIM_MATCH_S = 0.16       # dry: IOC meets the book 160 ms after sending (arb probe measured 153-167 ms)
DRY_FREE = 17.0          # dry: the operator-reported balance
ASSETS = ("btc", "eth")
OUT_LIVE = Path.home() / "hp1-probe"
OUT_DRY = Path.home() / "hp1-probe-dry"
STOP_NAME = "STOP"
SSM_NAMES = {k: lp.SSM[k] for k in ("L_ACCOUNT_INDEX", "L_API_KEY_INDEX", "L_API_KEY_PRIVATE_KEY")}


def pair_cost(pa, pb):
    return pa + pb + fee(pa) + fee(pb)  # lf1/pair.py simulate_hour: cost = pa + pb_ + fee(pa) + fee(pb_)


def quote(books, lo, hi):
    """-> (ask Up on lo, its size, ask Down on hi = 1 - Up bid, its size); 0 where missing."""
    _, a, _, za = books[lo].best()
    b, _, zb, _ = books[hi].best()
    return (a, za, round(1 - b, 4), zb) if b > 0 else (a, za, 0.0, 0.0)


def is_hard(q):
    pa, za, pb, zb = q
    return pa > 0 and pb > 0 and za >= QMIN and zb >= QMIN and pair_cost(pa, pb) <= MAX_COST + 1e-9


def today(t=None):
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() if t is None else t))


class Log:
    """UTC day files, redacted, 5 MB/day cap, never deletes (the ledger is rebuilt from these)."""

    def __init__(self, root, red, mode):
        self.root, self.red, self.mode, self.day, self.f, self.n, self.capped = Path(root), red, mode, None, None, 0, False
        self.root.mkdir(parents=True, exist_ok=True)
        self.hooks = []

    def __call__(self, kind, **kw):
        now = time.time()
        kw = self.red.obj(kw)
        rec = dict(kind=kind, t=round(now, 6), mode=self.mode, **kw)
        for h in self.hooks:
            h(rec)
        d = today(now)
        if d != self.day:
            if self.f:
                self.f.close()
            p = self.root / f"{d}.jsonl"
            self.day, self.f = d, p.open("a", buffering=1)
            self.n, self.capped = p.stat().st_size, False
        if self.capped:
            return
        line = json.dumps(rec, separators=(",", ":"), default=str) + "\n"
        if self.n + len(line) > LOG_CAP:
            self.f.write(json.dumps(dict(kind="cap", t=now, msg="5 MB/day reached")) + "\n")
            self.capped = True
            return
        self.f.write(line)
        self.n += len(line)


class Ledger:
    """Open legs, realised P&L and attempt count, rebuilt from the probe's own records (same mode only)."""

    def __init__(self):
        self.pos = {}           # mid -> dict(up=signed Up qty, cost=usd incl fee, end=epoch s, sym)
        self.realised = []      # (t, usd)
        self.attempts = 0
        self.t_first = None

    def apply(self, r):
        k = r["kind"]
        if k == "start" and self.t_first is None:
            self.t_first = r["t"]
        elif k == "trigger":
            self.attempts += 1
        elif k == "order" and float(r.get("filled") or 0) > 0:
            p = self.pos.setdefault(int(r["mid"]), dict(up=0.0, cost=0.0, end=r["end"], sym=r["sym"]))
            q = float(r["filled"])
            p["up"] += -q if r["is_ask"] else q
            p["cost"] += float(r["cost"])
        elif k == "settle":
            self.pos.pop(int(r["mid"]), None)
            self.realised.append((r["t"], float(r["pnl"])))
        elif k == "release":  # dry only: hour over, simulated legs dropped without P&L
            self.pos.pop(int(r["mid"]), None)

    def replay(self, root, mode):
        for f in sorted(Path(root).glob("????-??-??.jsonl")):
            for line in f.read_text().splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("mode") == mode:
                    self.apply(r)

    def open_cost(self):
        return sum(p["cost"] for p in self.pos.values())

    def realised_day(self, t):
        return sum(x for tt, x in self.realised if today(tt) == today(t))

    def realised_total(self):
        return sum(x for _, x in self.realised)


class AH:
    """One asset-hour: both markets, strikes, books, trigger state."""

    def __init__(self, a, T, m):
        self.a, self.T, self.end = a, T, T + 3600
        self.m = m                                # {"1h": {mid, sym, min, k}, "15m": {...}}
        self.K = {"1h": None, "15m": None}
        self.src = {}
        self.lo = self.hi = None
        self.books = {"1h": Book(), "15m": Book()}
        self.last_t, self.last_q = -1e18, None
        self.lone = False
        self.near = None
        self.best = {}                             # per hour, log only: lowest cost seen with / without >= 5 shares both sides
        self.n = collections.Counter()
        self.skip_t = {}
        self.dead = None                           # hour-level skip reason
        self.closed = False


# ======================= venues =======================
def ssm_load(client=None):
    if client is None:
        import boto3
        client = boto3.client("ssm", region_name=lp.SSM_REGION)
    r = client.get_parameters(Names=list(SSM_NAMES.values()), WithDecryption=True)
    if r.get("InvalidParameters"):
        raise RuntimeError(f"missing SSM parameters: {sorted(r['InvalidParameters'])}")
    by = {p["Name"]: p["Value"] for p in r["Parameters"]}
    return {k: by[n] for k, n in SSM_NAMES.items()}


def verify_pins():
    bad = []
    for rel, want in lp.PINNED.items():
        if rel == "rd3_live.py":
            continue
        p = lp.STATARB_DIR / rel
        got = lp.sha(p) if p.exists() else "missing"
        if got != want:
            bad.append(f"{p}: {got[:12]} != pinned {want[:12]}")
    v, c = lp.lighter_sdk_installed()
    if v != lp.LIGHTER_SDK_VERSION or c != lp.LIGHTER_SDK_COMMIT:
        bad.append(f"lighter-sdk {v} @{(c or '?')[:10]} != {lp.LIGHTER_SDK_VERSION} @{lp.LIGHTER_SDK_COMMIT[:10]}")
    return bad


def leg_px(is_ask, up_px):
    """venue prices are Up prices; a sell of Up is a Down buy at 1 - P."""
    return round(1 - up_px, 6) if is_ask else up_px


class LiveLighter:
    """Stat_Arb's LighterClient + the arb probe's binary additions (lp_arb.probe.binary_client_class, hash-pinned).
    send(): both IOCs signed with consecutive nonces taken under the nonce lock, then ONE sendTxBatch request."""

    def __init__(self, sec):
        sys.path.insert(0, str(lp.STATARB_DIR))
        from statarb.config import LighterConfig
        cls = lp.binary_client_class()
        self.B = cls.B
        cfg = LighterConfig(base_url=lp.L_BASE, api_key_private_key=sec["L_API_KEY_PRIVATE_KEY"],
                            account_index=int(sec["L_ACCOUNT_INDEX"]), api_key_index=int(sec["L_API_KEY_INDEX"]),
                            request_timeout_s=5.0, max_retries=1, retry_backoff_s=0.1)
        self.c = cls(cfg)
        self.mk = {}

    async def prepare(self, mid):
        m = await asyncio.to_thread(self.c.add_market, mid)
        self.mk[mid] = m
        return m.min_base_amount

    def _send(self, orders):
        c, s = self.c, self.c._signer
        k = c._config.api_key_index

        async def go():
            async with s.nonce_manager.lock(k):
                types, infos, out = [], [], []
                for o in orders:
                    m = self.mk[o["mid"]]
                    _, n = await s.nonce_manager.async_next_nonce(k)
                    coid = c._id_gen.next()
                    args = lp.ioc_order_args(s, m.market_id, coid, c._to_base_int(m, o["size"]), c._to_price_int(m, o["limit_up"]), o["is_ask"])
                    tt, info, _, err = s.sign_create_order(**args, nonce=n, api_key_index=k)
                    out.append(dict(coid=coid, nonce=n, sign_err=err))
                    types.append(tt)
                    infos.append(info)
                if any(x["sign_err"] for x in out):
                    await s.nonce_manager.async_hard_refresh_nonce(k)
                    return [dict(x, status="rejected", local=True, reason=str(x["sign_err"] or "batch sign failed")) for x in out]
                t_send = time.time()
                try:
                    r = await s.send_tx_batch(types, infos)
                except Exception as ex:  # noqa: BLE001  transport error: may or may not have reached the sequencer
                    await s.nonce_manager.async_hard_refresh_nonce(k)
                    return [dict(x, status="sent?", t_send=t_send, t_ack=time.time(), reason=repr(ex)[:300]) for x in out]
                finally:
                    infos.clear()
                t_ack = time.time()
                if r.code != 200:  # lighter.signer_client.CODE_OK
                    await s.nonce_manager.async_hard_refresh_nonce(k)
                    return [dict(x, status="rejected", local=False, t_send=t_send, t_ack=t_ack, reason=f"{r.code} {r.message}") for x in out]
                hs = list(r.tx_hash or [])
                return [dict(x, status="sent", t_send=t_send, t_ack=t_ack, tx=hs[i] if i < len(hs) else None) for i, x in enumerate(out)]
        return c._run(go())

    def _poll(self, o, r):
        B, end = self.B, time.time() + L_FILL_TIMEOUT_S
        while time.time() < end:
            try:
                st = self.c._query_order_status(o["sym"], r["coid"])
            except Exception as ex:  # noqa: BLE001
                st, r["poll_err"] = None, repr(ex)[:200]
            if st is not None and st.status in (B.OrderStatus.FILLED, B.OrderStatus.CANCELED):
                raw = None
                if st.filled_size > 0:
                    try:
                        raw = self.c.order_raw(r["coid"])
                    except Exception:  # noqa: BLE001
                        raw = None
                return dict(r, status="filled" if st.filled_size > 0 else "nofill", filled=st.filled_size,
                            avg_up=st.avg_fill_price or None, t_done=time.time(),
                            exch={k: (raw or {}).get(k) for k in ("timestamp", "transaction_time", "updated_at", "created_at", "status")})
            time.sleep(L_POLL_S)
        return dict(r, status="ambiguous", filled=0.0, reason=f"no terminal status within {L_FILL_TIMEOUT_S}s")

    async def send(self, orders):
        rs = await asyncio.to_thread(self._send, orders)
        out = []
        for o, r in zip(orders, rs):
            r = dict(r)
            if r["status"] == "rejected":
                out.append(dict(r, filled=0.0))
            else:  # "sent" or "sent?": the authoritative status decides
                out.append(r)
        polled = await asyncio.gather(*[asyncio.to_thread(self._poll, o, r) for o, r in zip(orders, out) if r["status"] != "rejected"])
        it = iter(polled)
        return [r if r["status"] == "rejected" else next(it) for r in out]

    async def trades(self, mid, coid):
        rows = await asyncio.to_thread(self.c.my_trades, mid)
        return [t for t in rows if str(coid) in (str(t.get("ask_client_id")), str(t.get("bid_client_id")))]

    async def account(self):
        s = await asyncio.to_thread(self.c.snapshot)
        return dict(free=s["available"], collateral=s["collateral"], positions=s["positions"])

    async def open_orders(self):
        return await asyncio.to_thread(self.c.active_orders)

    def close(self):
        self.c.close()


class SimLighter:
    """dry: the IOC walks the live book SIM_MATCH_S after sending. Same result shape as LiveLighter.send."""

    def __init__(self, probe):
        self.p = probe
        self.coid = int(time.time() * 1000)

    async def prepare(self, mid):
        return None

    async def send(self, orders):
        t_send = time.time()
        await asyncio.sleep(SIM_MATCH_S)
        out = []
        for o in orders:
            self.coid += 1
            b = self.p.book_of(o["mid"])
            lv = sorted(b.b.items(), reverse=True) if o["is_ask"] else sorted(b.a.items())
            q = n = 0.0
            for p_, s_ in lv:
                if (p_ < o["limit_up"] - 1e-9) if o["is_ask"] else (p_ > o["limit_up"] + 1e-9):
                    break
                x = min(s_, o["size"] - q)
                q, n = q + x, n + x * p_
                if q >= o["size"] - 1e-9:
                    break
            out.append(dict(coid=self.coid, status="filled" if q > 0 else "nofill", filled=q, avg_up=(n / q) if q else None,
                            t_send=t_send, t_ack=t_send, t_done=time.time(), sim=True))
        return out

    async def trades(self, mid, coid):
        return []

    async def account(self):
        return dict(free=DRY_FREE - self.p.led.open_cost(), positions={}, sim=True)

    async def open_orders(self):
        return []

    def close(self):
        pass


# ======================= market metadata =======================
def events(tag, active=True, cursor=None, limit=20, http=http_json):
    q = f"events?active={'true' if active else 'false'}&sort=start_at&order=asc&limit={limit}&tag={tag}"
    d = http(L_REST + q + (f"&cursor={cursor}" if cursor else ""))
    return d.get("events") or []


def market_of(e):
    ob = e["order_books"][0]
    md = e.get("metadata") or {}
    return dict(mid=int(ob["market_id"]), sym=ob["symbol"], min=float(ob.get("min_base_amount") or 0), eid=int(e["event_id"]),
                k=float(md["start_price"]) if md.get("start_price") else None)


def find_hour(a, T, http=http_json):
    m = {}
    for tf, start in (("1h", T), ("15m", T + 2700)):
        for e in events(f"{a}-updown-{tf}", http=http):
            if int(e["start_at"]) // 1000 == start:
                m[tf] = market_of(e)
    return m


def strikes(a, T, m, http=http_json):
    """-> ({"1h": K1, "15m": K2}, sources). The markets' own start_price is published only at settlement, so live
    strikes come from the 15m markets that ended at T (K1) and at T+2700 (K2): their settlement_price is the next
    market's start_price (history 2026-10-27..11-27: 1,502/1,502 for both). Own start_price, if present, wins."""
    K, src = {"1h": m["1h"]["k"], "15m": m["15m"]["k"]}, {}
    for tf in K:
        if K[tf] is not None:
            src[tf] = "own_start_price"
    if None in K.values():
        evs = events(f"{a}-updown-15m", active=False, cursor=m["15m"]["eid"] - 60, limit=60, http=http)
        by = {int(e["start_at"]) // 1000: ((e.get("metadata") or {}).get("settlement_price"), e["order_books"][0].get("status")) for e in evs}
        for tf, s in (("1h", T - 900), ("15m", T + 1800)):
            if K[tf] is None and (by.get(s) or (None,))[0]:
                K[tf], src[tf] = float(by[s][0]), f"settlement_15m_{s}:{by[s][1]}"
    return K, src


def settled(mid, http=http_json):
    """-> (status, outcome) of a market; outcome 2 = Up, 1 = Down, 0 = none (both settle 0.50)."""
    ob = (http(L_REST + f"orderBooks?market_id={mid}").get("order_books") or [{}])[0]
    return ob.get("status"), int(ob.get("outcome") or 0)


def payout(up_qty, outcome):
    if outcome == 2:
        return max(up_qty, 0.0)
    if outcome == 1:
        return max(-up_qty, 0.0)
    return abs(up_qty) * 0.5


# ======================= the probe =======================
class Probe:
    def __init__(self, log, mode, out, ex=None, clock=time.time, http=http_json):
        self.log, self.mode, self.out, self.clock, self.http = log, mode, Path(out), clock, http
        self.stop_file = self.out / STOP_NAME
        self.ex = ex or SimLighter(self)
        self.led = Ledger()
        self.led.replay(self.out, mode)
        log.hooks.append(self.led.apply)
        self.hours = {}            # (a, T) -> AH
        self.by_mid = {}           # mid -> (AH, tf)
        self.inflight = False
        self.blocked = None        # reconcile_fail / halt reason
        self.free = None           # tracked free balance
        self.spent = 0.0           # cost of fills since the last balance read
        self.tasks = set()
        self.stat = collections.Counter()
        self.stop = None

    def spawn(self, coro):
        t = asyncio.get_event_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    def book_of(self, mid):
        h, tf = self.by_mid[mid]
        return h.books[tf]

    # ---------- gates ----------
    def gate(self, h, now, need):
        if self.stop_file.exists():
            return "stop_file"
        if self.stop is not None and self.stop.is_set():
            return "stopping"
        if self.blocked:
            return self.blocked
        if -self.led.realised_day(now) >= DAY_LOSS_CAP - 1e-9:
            return "day_loss_cap"
        if -self.led.realised_total() >= TOTAL_LOSS_CAP - 1e-9:
            return "total_loss_cap"
        if self.led.attempts >= MAX_ATTEMPTS:
            return "attempt_cap"
        if self.led.t_first is not None and now > self.led.t_first + MAX_DAYS * 86400:
            return "day_cap"
        if self.inflight:
            return "in_flight"
        if now >= h.end - LAST_GUARD_S:
            return "last_3s"
        if h.lone:
            return "after_lone_leg"
        if max(h.m["1h"]["min"], h.m["15m"]["min"]) > QTY:
            return "min_size"
        if self.led.open_cost() + need > OPEN_COST_CAP + 1e-9:
            return "open_cost_cap"
        if self.free is None or self.free - self.spent < need:
            return "free_balance"
        return None

    def skip(self, h, reason, now, **kw):
        h.n[f"skip_{reason}"] += 1
        if now - h.skip_t.get(reason, -1e18) >= 5:      # at most one record per reason per 5 s; counts in hour_end
            h.skip_t[reason] = now
            self.log("skip", asset=h.a, T=h.T, reason=reason, n=h.n[f"skip_{reason}"], **kw)

    def check_caps(self, now):
        why = None
        if -self.led.realised_day(now) >= DAY_LOSS_CAP - 1e-9:
            why = "day_loss_cap"
        elif -self.led.realised_total() >= TOTAL_LOSS_CAP - 1e-9:
            why = "total_loss_cap"
        if why and not self.stop_file.exists():
            self.write_stop(why)

    def write_stop(self, why):
        self.stop_file.write_text(f"{why} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        self.log("stop_written", reason=why, realised_day=self.led.realised_day(self.clock()), realised_total=self.led.realised_total())

    # ---------- trigger ----------
    def evaluate(self, h, now):
        if h.lo is None or h.dead or not (h.end - 900 <= now < h.end):
            return
        q = quote(h.books, h.lo, h.hi)
        pa, za, pb, zb = q
        c = pair_cost(pa, pb) if pa > 0 and pb > 0 else None
        if c is not None:
            for k, ok in (("any", True), ("min5", za >= QMIN and zb >= QMIN)):
                if ok and c < h.best.get(k, {}).get("cost", 9):
                    h.best[k] = dict(cost=round(c, 6), q=q, sec_left=round(h.end - now, 1))
        # near episodes (log only)
        if c is not None and c <= NEAR_COST + 1e-9 and za >= QMIN and zb >= QMIN:
            if h.near is None:
                h.near = dict(t0=now, q0=q, cost0=c, min_cost=c, n=0)
            h.near["n"] += 1
            h.near["min_cost"] = min(h.near["min_cost"], c)
            h.near["t1"] = now
        elif h.near is not None:
            self.end_near(h, now)
        if not is_hard(q):
            return
        if now < h.last_t + COOL_S or q == h.last_q:
            return
        need = QTY * c
        why = self.gate(h, now, need)
        if why:
            self.skip(h, why, now, q=q, cost=round(c, 6))
            if why not in ("in_flight",):
                h.last_t, h.last_q = now, q     # same re-trigger rule as pair.py for every would-be attempt
            return
        h.last_t, h.last_q = now, q
        self.inflight = True
        self.spawn(self.attempt(h, q, now))

    def end_near(self, h, now):
        n = h.near
        h.near = None
        h.n["near"] += 1
        self.log("near", asset=h.a, T=h.T, t0=n["t0"], dur_s=round(n.get("t1", n["t0"]) - n["t0"], 3), ended=now,
                 sec_left=round(h.end - n["t0"], 3), cost0=round(n["cost0"], 6), min_cost=round(n["min_cost"], 6), updates=n["n"],
                 q0=n["q0"], hard=n["min_cost"] <= MAX_COST + 1e-9)

    def order_rec(self, h, aid, leg, o, r):
        q = float(r.get("filled") or 0)
        p = leg_px(o["is_ask"], r["avg_up"]) if q and r.get("avg_up") else None
        cost = q * (p + fee(p)) if q else 0.0
        if q:
            self.spent += cost
        exch = r.get("exch") or {}
        ts = next((exch[k] for k in ("transaction_time", "timestamp", "updated_at") if exch.get(k)), None)
        self.log("order", id=aid, asset=h.a, T=h.T, leg=leg, tf=o["tf"], mid=o["mid"], sym=o["sym"], end=h.end, is_ask=o["is_ask"],
                 side="down" if o["is_ask"] else "up", limit_up=o["limit_up"], limit=o["limit"], size=o["size"],
                 status=r["status"], filled=q, px=p, fee=round(fee(p) * q, 8) if q else 0.0, cost=round(cost, 8),
                 coid=r.get("coid"), nonce=r.get("nonce"), tx=r.get("tx"), t_send=r.get("t_send"), t_ack=r.get("t_ack"),
                 t_done=r.get("t_done"), exch=exch, exch_ts=ts, reason=r.get("reason"), local=r.get("local"), sim=r.get("sim", False))
        if q and self.mode == "live":
            self.spawn(self.match_times(h, aid, leg, o, r))
        return q, p

    async def match_times(self, h, aid, leg, o, r):
        """trades of our order (account trades): exchange match time and the fee as charged."""
        for wait in (10, 30):
            await asyncio.sleep(wait)
            try:
                rows = await self.ex.trades(o["mid"], r["coid"])
            except Exception as ex:  # noqa: BLE001
                rows, err = [], repr(ex)[:200]
            else:
                err = None
            if rows:
                fc, det = lp.lighter_fee_charged(rows, r["coid"])
                tms = [int(t.get("timestamp") or 0) for t in rows]
                self.log("match", id=aid, leg=leg, mid=o["mid"], coid=r["coid"], t_send=r.get("t_send"), trade_ts=tms,
                         send_to_match_ms=[round(x - r["t_send"] * 1000, 1) if x > 1e12 else None for x in tms],
                         fee_charged=fc, trades=det)
                return
        self.log("match", id=aid, leg=leg, mid=o["mid"], coid=r["coid"], found=False, err=err)

    def orders_for(self, h, q, which=("lo", "hi"), size=QTY):
        pa, _, pb, _ = q
        out = []
        for leg in which:
            tf = h.lo if leg == "lo" else h.hi
            m = h.m[tf]
            if leg == "lo":
                out.append(dict(leg="lo", tf=tf, mid=m["mid"], sym=m["sym"], is_ask=False, limit=pa, limit_up=pa, size=size))
            else:
                out.append(dict(leg="hi", tf=tf, mid=m["mid"], sym=m["sym"], is_ask=True, limit=pb, limit_up=round(1 - pb, 4), size=size))
        return out

    async def attempt(self, h, q, now):
        aid = f"{h.a}-{h.T}-{int(now * 1000)}"
        try:
            pa, za, pb, zb = q
            orders = self.orders_for(h, q)
            self.log("trigger", id=aid, asset=h.a, T=h.T, sec_left=round(h.end - now, 3), lo=h.lo, K=h.K, ask_lo=pa, size_lo=za,
                     ask_hi=pb, size_hi=zb, cost=round(pair_cost(pa, pb), 6), qty=QTY, send="batch" if self.mode == "live" else "sim_batch")
            h.n["trigger"] += 1
            rs = await self.ex.send(orders)
            fill = {}
            for o, r in zip(orders, rs):
                fill[o["leg"]] = self.order_rec(h, aid, o["leg"], o, r)
            sends = [r.get("t_send") for r in rs if r.get("t_send")]
            if any(r["status"] in ("ambiguous", "sent?") for r in rs):
                h.lone = True
                return self.halt("ambiguous_order", id=aid)
            if any(r.get("local") for r in rs):
                return self.halt("lighter_local_reject", id=aid, error=[r.get("reason") for r in rs])
            t_known = self.clock()
            (qlo, plo), (qhi, phi) = fill["lo"], fill["hi"]
            retry = None
            if (qlo > 0) != (qhi > 0) or abs(qlo - qhi) > 1e-9:
                retry = await self.maybe_retry(h, aid, fill, t_known)
                (qlo, plo), (qhi, phi) = fill["lo"], fill["hi"]
            m = min(qlo, qhi)
            if m > 0:
                self.log("pair", id=aid, asset=h.a, T=h.T, qty=m, px_lo=plo, px_hi=phi, cost=round(pair_cost(plo, phi), 6),
                         send_gap_ms=round((max(sends) - min(sends)) * 1000, 3) if len(sends) == 2 else None, retry=retry)
                h.n["pair"] += 1
            if abs(qlo - qhi) > 1e-9:
                leg = "lo" if qlo > qhi else "hi"
                h.lone = True
                h.n["lone_leg"] += 1
                self.log("lone_leg", id=aid, asset=h.a, T=h.T, leg=leg, qty=abs(qlo - qhi), px=fill[leg][1], retry=retry)
            if qlo == 0 and qhi == 0:
                h.n["nofill"] += 1
                self.log("nofill", id=aid, asset=h.a, T=h.T, status=[r["status"] for r in rs], reason=[r.get("reason") for r in rs])
        except Exception:  # noqa: BLE001
            h.lone = True
            self.halt("attempt_error", id=aid, err=self.log.red.scrub(traceback.format_exc())[-800:])
        finally:
            self.inflight = False

    async def maybe_retry(self, h, aid, fill, t_known):
        """one retry of the missing leg at its fresh ask, within 1 s, only if the pair's cost stays <= MAX_COST."""
        short = "lo" if fill["lo"][0] < fill["hi"][0] else "hi"
        other = "hi" if short == "lo" else "lo"
        miss = fill[other][0] - fill[short][0]
        now = self.clock()
        q = quote(h.books, h.lo, h.hi)
        ask, sz = (q[0], q[1]) if short == "lo" else (q[2], q[3])
        mmin = h.m[h.lo if short == "lo" else h.hi]["min"]
        po = fill[other][1]
        c = pair_cost(ask, po) if ask > 0 else None
        why = None
        if now - t_known > RETRY_WINDOW_S:
            why = "late"
        elif now >= h.end - LAST_GUARD_S:
            why = "last_3s"
        elif miss < max(mmin, 1e-9) - 1e-9:
            why = "below_min_size"
        elif c is None or c > MAX_COST + 1e-9:
            why = "cost"
        elif sz < miss:
            why = "size"
        elif self.stop_file.exists():
            why = "stop_file"
        rec = dict(id=aid, asset=h.a, T=h.T, leg=short, qty=miss, ask=ask, size=sz, cost=None if c is None else round(c, 6),
                   since_known_ms=round((now - t_known) * 1000, 1))
        if why:
            self.log("retry", sent=False, why=why, **rec)
            return dict(sent=False, why=why)
        self.log("retry", sent=True, **rec)
        qq = (ask, sz, q[2], q[3]) if short == "lo" else (q[0], q[1], ask, sz)
        o = self.orders_for(h, qq, which=(short,), size=miss)[0]
        r = (await self.ex.send([o]))[0]
        qn, pn = self.order_rec(h, f"{aid}-r", short, o, r)
        if r["status"] in ("ambiguous", "sent?"):
            self.halt("ambiguous_order", id=aid)
        if qn > 0:
            q0, p0 = fill[short]
            tot = q0 + qn
            fill[short] = (tot, (q0 * (p0 or 0) + qn * pn) / tot)
        return dict(sent=True, filled=qn, px=pn)

    def halt(self, reason, **kw):
        self.blocked = "halted"
        self.log("halt", reason=reason, **kw)

    # ---------- hours ----------
    async def open_hour(self, a, T):
        try:
            m = await asyncio.to_thread(find_hour, a, T, self.http)
        except Exception as ex:  # noqa: BLE001
            self.log("error", where="find_hour", asset=a, T=T, err=repr(ex)[:300])
            await asyncio.sleep(10)
            self.hours.pop((a, T), None)     # the next tick tries again
            return
        if set(m) != {"1h", "15m"}:
            self.log("skip", asset=a, T=T, reason="markets_missing", have=sorted(m))
            self.hours[(a, T)] = h = AH(a, T, m)
            h.dead = "markets_missing"
            return
        h = AH(a, T, m)
        self.hours[(a, T)] = h
        for tf in ("1h", "15m"):
            self.by_mid[m[tf]["mid"]] = (h, tf)
            try:
                mn = await self.ex.prepare(m[tf]["mid"])
                if mn is not None:
                    m[tf]["min"] = float(mn)
            except Exception as ex:  # noqa: BLE001
                h.dead = "prepare_failed"
                self.log("error", where="prepare", mid=m[tf]["mid"], err=repr(ex)[:300])
        self.spawn(self.resolve_strikes(h))

    async def resolve_strikes(self, h):
        t_pub = None
        while self.clock() < h.end - LAST_GUARD_S and not h.dead:
            try:
                K, src = await asyncio.to_thread(strikes, h.a, h.T, h.m, self.http)
            except Exception as ex:  # noqa: BLE001
                K, src = {"1h": None, "15m": None}, {}
                self.log("error", where="strikes", asset=h.a, T=h.T, err=repr(ex)[:200])
            if None not in K.values():
                t_pub = self.clock()
                break
            await asyncio.sleep(STRIKE_POLL_S)
        else:
            if not h.dead:
                h.dead = "strike_missing"
                self.log("skip", asset=h.a, T=h.T, reason="strike_missing")
            return
        h.K, h.src = K, src
        if K["1h"] == K["15m"]:
            h.dead = "strikes_equal"
            self.log("skip", asset=h.a, T=h.T, reason="strikes_equal", K=K)
            return
        h.lo, h.hi = legs(K["1h"], K["15m"])
        self.log("hour", asset=h.a, T=h.T, K=K, src=src, lo=h.lo, hi=h.hi, K_lo=min(K.values()), K_hi=max(K.values()),
                 markets={tf: {k: h.m[tf][k] for k in ("mid", "sym", "min")} for tf in h.m}, strikes_at=round(t_pub - (h.T + 2700), 1))

    def close_hour(self, h):
        if h.near is not None:
            self.end_near(h, h.end)
        self.log("hour_end", asset=h.a, T=h.T, lo=h.lo, dead=h.dead, counts=dict(h.n), best=h.best)
        for tf, m in h.m.items():
            self.by_mid.pop(m["mid"], None)
        if self.mode == "dry":
            for tf, m in h.m.items():
                if m["mid"] in self.led.pos:
                    self.log("release", mid=m["mid"], note="dry: simulated legs dropped at hour end, no P&L")
        else:
            held = {tf: m for tf, m in h.m.items() if m["mid"] in self.led.pos}
            if held:
                self.spawn(self.settle(h, held))

    async def settle(self, h, held):
        """live: wait for both markets' outcomes, book P&L per market, check the pair identity."""
        oc = {}
        while len(oc) < len(held) and self.clock() < h.end + SETTLE_MAX_S:
            for tf, m in held.items():
                if tf in oc:
                    continue
                try:
                    st, o = await asyncio.to_thread(settled, m["mid"], self.http)
                except Exception:  # noqa: BLE001
                    continue
                if st == "settled":
                    oc[tf] = o
            if len(oc) < len(held):
                await asyncio.sleep(SETTLE_POLL_S)
        if len(oc) < len(held):
            self.log("settle_unknown", asset=h.a, T=h.T, have=oc)
            return
        try:
            bal = await self.ex.account()
        except Exception:  # noqa: BLE001
            bal = {}
        res = {}
        for tf, m in held.items():
            p = self.led.pos.get(m["mid"])
            if not p:
                continue
            pay = payout(p["up"], oc[tf])
            res[tf] = dict(up=p["up"], pay=pay)
            self.log("settle", asset=h.a, T=h.T, tf=tf, mid=m["mid"], outcome=oc[tf], up_qty=p["up"], payout=round(pay, 8),
                     cost=round(p["cost"], 8), pnl=round(pay - p["cost"], 8))
        # pair identity: matched pair-shares pay >= $1 each
        lo_up = res.get(h.lo, {}).get("up", 0.0) if h.lo else 0.0
        hi_dn = -res.get(h.hi, {}).get("up", 0.0) if h.hi else 0.0
        m = min(max(lo_up, 0.0), max(hi_dn, 0.0))
        per = None
        if m > 0:
            per = payout(1.0, oc[h.lo]) + payout(-1.0, oc[h.hi])
        self.log("settle_hour", asset=h.a, T=h.T, outcomes=oc, lo=h.lo, pair_qty=m, payoff_per_pair_share=per,
                 lone_qty=abs(lo_up - hi_dn), free_after=bal.get("free"), free_before=self.free)
        if m > 0 and per < 1 - 1e-9:
            self.blocked = "identity_fail"
            self.log("identity_fail", asset=h.a, T=h.T, outcomes=oc, K=h.K, lo=h.lo)
            self.write_stop("identity_fail")
        self.check_caps(self.clock())

    # ---------- socket ----------
    def on_msg(self, raw, now):
        m = json.loads(raw)
        typ, ch = str(m.get("type", "")), str(m.get("channel", ""))
        if "order_book" in m and ch.startswith("order_book"):
            x = self.by_mid.get(int(re.split("[:/]", ch)[1]))
            if x is None:
                return
            h, tf = x
            b = h.books[tf]
            if typ.startswith("subscribed"):
                b.clear()
            for side, key in ((0, "bids"), (1, "asks")):
                for lv in m["order_book"].get(key) or ():
                    b.set(side, px(lv["price"]), float(lv["size"]))
            b.x, b.t = int(m.get("timestamp") or 0), now
            self.stat["msgs"] += 1
            if b.x:
                self.stat["lag_ms_sum"] += now * 1000 - b.x
            self.evaluate(h, now)

    async def socket(self):
        import websockets
        backoff = 1.0
        while not self.stop.is_set():
            try:
                async with websockets.connect(L_WS, open_timeout=10, ping_interval=None, max_size=None) as ws:
                    subbed, ping, backoff = set(), time.time(), 1.0
                    while not self.stop.is_set():
                        want = {f"order_book/{mid}" for mid in self.by_mid}
                        for c in sorted(want - subbed):
                            await ws.send(json.dumps({"type": "subscribe", "channel": c}))
                        for c in sorted(subbed - want):
                            await ws.send(json.dumps({"type": "unsubscribe", "channel": c}))
                        subbed = want
                        try:
                            raw = await asyncio.wait_for(ws.recv(), 1)
                        except asyncio.TimeoutError:
                            raw = None
                        if time.time() - ping > 30:
                            await ws.send('{"type":"ping"}')
                            ping = time.time()
                        if raw:
                            try:
                                self.on_msg(raw, time.time())
                            except Exception as ex:  # noqa: BLE001
                                self.log("error", where="msg", err=repr(ex)[:200])
            except Exception as ex:  # noqa: BLE001
                self.log("error", where="ws", err=repr(ex)[:200])
            self.stat["reconnects"] += 1
            for h, tf in list(self.by_mid.values()):
                h.books[tf].clear()
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)

    # ---------- start-up, ticks ----------
    async def reconcile(self):
        """live: every venue position must match the log; any open order is foreign (the probe only sends IOCs)."""
        try:
            acc = await self.ex.account()
            oo = await self.ex.open_orders()
        except Exception as ex:  # noqa: BLE001
            self.blocked = "reconcile_fail"
            return self.log("reconcile_fail", problems=[f"account read failed: {ex!r}"[:300]])
        exp = {mid: p["up"] for mid, p in self.led.pos.items()}
        probs, gone = [], []
        for k, qv in acc["positions"].items():
            if k not in exp:
                probs.append(dict(market=k, qty=qv, why="not created by the probe"))
            elif abs(qv - exp[k]) > 1e-3:
                probs.append(dict(market=k, qty=qv, logged=exp[k], why="size differs from log"))
        for k in exp:
            if k not in acc["positions"]:
                gone.append(k)
        if oo:
            probs.append(dict(open_orders=len(oo), why="open orders present"))
        self.free = acc.get("free")
        if probs:
            self.blocked = "reconcile_fail"
            self.log("reconcile_fail", problems=probs)
        else:
            self.log("reconcile", ok=True, positions=acc["positions"], logged_open=exp, gone_since_log=gone, free=self.free)
        for mid, p in list(self.led.pos.items()):   # legs logged before this start: settle them after their hour
            self.spawn(self.settle_restart(mid, p))

    async def ticks(self, stop_at):
        last_every = self.clock()
        while not self.stop.is_set():
            now = self.clock()
            if stop_at and now >= stop_at:
                self.stop.set()
                break
            T = int(now // 3600) * 3600
            if now >= T + 2700 - 20:
                for a in ASSETS:
                    if (a, T) not in self.hours:
                        self.hours[(a, T)] = None
                        self.spawn(self.open_hour(a, T))
            for k, h in list(self.hours.items()):
                if h is not None and not h.closed and now < h.end:
                    self.evaluate(h, now)        # re-check held quotes (cool-down expiry) without a new book message
                if h is not None and now >= h.end and not h.closed:
                    h.closed = True
                    self.close_hour(h)
            for k in [k for k, h in self.hours.items() if h is not None and now > h.end + 7200]:
                self.hours.pop(k)
            if now - last_every >= EVERY_S:
                last_every = now
                await self.every(now)
            await asyncio.sleep(0.5)

    async def every(self, now):
        try:
            acc = await self.ex.account()
            self.free, self.spent = acc.get("free"), 0.0
        except Exception as ex:  # noqa: BLE001
            acc = dict(err=repr(ex)[:200])
        self.log("balance", free=self.free, collateral=acc.get("collateral"), positions=acc.get("positions"),
                 open_cost=round(self.led.open_cost(), 6), realised_day=round(self.led.realised_day(now), 6),
                 realised_total=round(self.led.realised_total(), 6), attempts=self.led.attempts, blocked=self.blocked,
                 stop_file=self.stop_file.exists())
        free_gb = shutil.disk_usage(self.out).free / 1e9
        n = self.stat["msgs"]
        self.log("health", msgs=n, lag_ms_avg=round(self.stat["lag_ms_sum"] / n, 1) if n else None, reconnects=self.stat["reconnects"],
                 watching=sorted(f"{h.a}-{tf}-{h.T}" for h, tf in self.by_mid.values()), disk_free_gb=round(free_gb, 1), log_bytes=self.log.n)
        self.stat.clear()
        if free_gb < MIN_FREE_GB:
            self.log("error", where="disk", msg=f"free disk {free_gb:.1f} GB < {MIN_FREE_GB}: exit")
            self.stop.set()

    async def run(self, stop_at=None):
        self.stop = asyncio.Event()
        try:   # systemctl stop: open nothing new, let an attempt in flight finish and log (<= 15 s)
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, self.stop.set)
        except (NotImplementedError, RuntimeError, ValueError):
            pass
        self.log("start", limits=dict(MAX_COST=MAX_COST, NEAR_COST=NEAR_COST, QTY=QTY, OPEN_COST_CAP=OPEN_COST_CAP, DAY_LOSS_CAP=DAY_LOSS_CAP,
                                      TOTAL_LOSS_CAP=TOTAL_LOSS_CAP, MAX_ATTEMPTS=MAX_ATTEMPTS, MAX_DAYS=MAX_DAYS, LAST_GUARD_S=LAST_GUARD_S),
                 ledger=dict(open=self.led.pos, attempts=self.led.attempts, realised_total=self.led.realised_total(), t_first=self.led.t_first),
                 stop_file=self.stop_file.exists())
        if self.mode == "live":
            await self.reconcile()
        await self.every(self.clock())
        try:
            await asyncio.gather(self.socket(), self.ticks(stop_at))
        finally:
            t_end = time.time() + 15
            while self.inflight and time.time() < t_end:
                await asyncio.sleep(0.1)
            for h in self.hours.values():
                if h is not None and not h.closed:
                    if h.near is not None:
                        self.end_near(h, self.clock())
                    self.log("hour_end", asset=h.a, T=h.T, lo=h.lo, dead=h.dead, counts=dict(h.n), partial=True)
            self.log("stop")

    async def settle_restart(self, mid, p):
        while self.clock() < p["end"] + 60:
            await asyncio.sleep(min(30, max(1, p["end"] + 60 - self.clock())))
        while mid in self.led.pos and self.clock() < p["end"] + SETTLE_MAX_S:
            try:
                st, o = await asyncio.to_thread(settled, mid, self.http)
            except Exception:  # noqa: BLE001
                st = None
            if st == "settled" and mid in self.led.pos:     # the hour's own settle may have booked it meanwhile
                pay = payout(p["up"], o)
                self.log("settle", mid=mid, outcome=o, up_qty=p["up"], payout=pay, cost=p["cost"], pnl=round(pay - p["cost"], 8), restart=True)
                self.check_caps(self.clock())
                return
            await asyncio.sleep(SETTLE_POLL_S)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["dry", "live"], default="dry")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--minutes", type=float, help="stop after N minutes")
    A = ap.parse_args(argv)
    red = lp.Redactor()
    sys.stdout, sys.stderr = lp.ScrubStream(sys.stdout, red), lp.ScrubStream(sys.stderr, red)
    sys.excepthook = lambda t, v, tb: sys.__stderr__.write(red.scrub("".join(traceback.format_exception(t, v, tb))))
    out = A.out or (OUT_LIVE if A.mode == "live" else OUT_DRY)
    out.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(out).free / 1e9 < MIN_FREE_GB:
        raise SystemExit(f"free disk < {MIN_FREE_GB} GB")
    log = Log(out, red, A.mode)
    ex = None
    if A.mode == "live":
        bad = verify_pins()
        if bad:
            log("error", where="pins", bad=bad)
            raise SystemExit("pinned reused code changed: " + "; ".join(bad))
        sec = ssm_load()
        for k in ("L_API_KEY_PRIVATE_KEY", "L_ACCOUNT_INDEX"):
            red.add(sec[k])
        ex = LiveLighter(sec)
        sec.clear()
    p = Probe(log, A.mode, out, ex=ex)
    try:
        asyncio.run(p.run(time.time() + A.minutes * 60 if A.minutes else None))
    finally:
        p.ex.close()


if __name__ == "__main__":
    main()
