"""T1 live PROBE executor: Lighter x Polymarket BTC 15m arb, smallest clips, hard loss limits.

    python3 lp_arb/probe.py [--mode dry|live|check] [--out DIR] [--minutes N]

Triggers are the paper trader's (lp_arb/paper.py), not a copy: `Probe` subclasses `paper.Paper` and inherits
discovery, both sockets, `evaluate` (the frozen trigger), `lquote_there` and `check` (the +100/+300/+500 ms quote
checks and the cool-downs) unchanged. The probe only hooks the moment the paper's +500 ms check says the Lighter quote
is still displayed (the paper's own "Lighter fill"); from there it sizes a clip and, if every limit allows, executes:

  1. Lighter IOC limit at the trigger's Lighter price, size q (side a buys Up, side b sells Up = buys Down)
  2. on a confirmed Lighter fill of f shares: Polymarket FAK BUY of the complementary token, f shares,
     worst price min(0.99, best ask + 0.03)
  3. hedge short: retry at the fresh ask + 0.03, up to 3 more times within 2 s; still short: unwind the unhedged
     Lighter remainder with an IOC at the best available price and log `unhedged`
  4. one execution at a time: no new pair while a leg is unhedged

Persistence (before 1): +250 ms after each trigger the pair is re-priced from the current books with the trigger's own
after-fee formula; edge < 4c -> `skip` reason `not_persistent` (and a `persist` record for every trigger). A trigger
with no +250 ms verdict is skipped `persist_unchecked` (fail closed).
Staleness (same moments): at the trigger or at +250 ms, a PM book older than 300 ms by exchange timestamp or arriving
with > 300 ms lag -> `stale_pm`; Lighter, 100 ms -> `stale_lighter`. The ages and the reason are in every `persist`
record. STALE_GUARD = "log" (default) only logs them; "skip" also skips the trigger (checked before the edge).

Since 2026-12-18 (post-NEX venue and the reading of the 11-26/27 live run; docs/probe.md "2026-12-18"):
  - LEG ORDER IS REVERSED (LEG_ORDER = "pm_first"); the numbered steps above describe "lighter_first", kept but unused.
    At the trigger: Polymarket FAK BUY at the trigger's price (no wait, no chase, no retry). No fill: nothing happened.
    Fill: Lighter IOC for the filled shares, limit = the worst price that still locks >= 0 after fees, up to 3 attempts
    in 2 s. What Lighter does not fill is held to settlement (`unhedged`, venue pm; $10 of cost per UTC day).
    Stop rules fixed before the first order: `fill_rate`, `pairs_negative`, `unhedged_share` (STOP_* constants).
    `mark` records 1/5/30 s after every Polymarket attempt carry both books (the unhedged what-if).
    Under pm_first STALE_GUARD decides nothing (its ages are still in every `persist` record); what is enforced at the
    trigger is the /book confirmation and a live Lighter socket (`lighter_silent` after 5 s without any message).
    A `halt` also creates the STOP file, so it outlives the process; a held leg whose hedge was cut off by a stop is
    recorded as `unhedged` at the next start.
  - The Polymarket book is a GET /book snapshot about every 100 ms with the socket's newer events replayed on top. A
    trigger trades only if a snapshot requested <= 500 ms ago stands behind the book at the trigger, at +250 ms and at
    the send; otherwise `skip` reason `pm_unconfirmed`. Always enforced, independent of STALE_GUARD.
  - Hedge orders are signed per market protocol (Gamma `version`): Protocol V2 -> position_id -> Exchange V3. Unknown
    protocol -> the window is not traded. Each window's hedge order is built and signed (never sent) at its start.
  - A hedge order the venue refuses (not a lost race) is not retried: unwind, then `halt` reason `pm_rejected`.
  - The Polymarket wallet can come from env files (LPARB_PM_ENV_FILES) instead of SSM.

Modes:
  dry  (default) real market data, simulated fills against the live books, NO credentials loaded, never calls SSM
  live loads 6 parameters from SSM (ap-northeast-1, instance role) at start, keeps them in memory only, redacts them
       from every log line, exception and stderr write; reconciles both accounts before trading
  check loads SSM and builds both clients exactly as live (pins, redaction, authentication), then prints balances,
       positions, open orders, Lighter account type/tier, whether the BTC 15m market is tradable, the Polymarket client
       version, the market's protocol and the allowance of the exchange it is signed for, and what the live start-up
       reconcile would say. Places and cancels nothing; writes no log; exit 0 = ok, 1 = problems listed.
  pmtest places ONE post-only 1c bid (5 shares, $0.05) on the current BTC 15m Up token and cancels it: the only way to
       prove the wallet's order signature on this market before a hedge depends on it. Writes no log.

Records (OUT/YYYY-MM-DD.jsonl, UTC): the paper trader's kinds and ids unchanged (start, window, trigger, check,
hedge = the paper model's hedge, settle = the paper settle, health, error), plus: meta, skip, l_order, l_fill,
pm_order, pm_fill, unwind, unhedged, pair, fees, balance, probe_settle, lighter_settled, redeem_due, reconcile,
reconcile_fail, halt, loss_cap, persist. P&L-bearing records carry `realised_usd`; the ledger (open legs, open cost, today's
realised P&L) is rebuilt from these records at start, so limits survive a restart.

Facts behind the numbers (sources in docs/probe.md):
  Lighter binary: a BUY of Up locks P per share, a SELL (= Down) locks (1 - P) per share; fully collateralised, no
  leverage; settles to USDC automatically; reduceOnly must be 0; min_base_amount 5, size step 1e-4, price step 0.01.
  Polymarket: min_order_size from the book (5), $1 minimum for marketable orders, winners must be redeemed (no redeem
  implementation exists on this box: `redeem_due` is logged each window for the operator to claim in the UI).
"""

import argparse
import asyncio
import collections
import concurrent.futures
import hashlib
import http.client
import importlib.util
import json
import math
import os
import re
import sys
import time
import traceback
import urllib.request
from pathlib import Path

if __package__ in (None, ""):  # run as a script: make `lp_arb` importable
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lp_arb import paper as P  # noqa: E402  (the frozen trigger lives here; imported, not copied)
from lp_arb.paper import COOL_S, L_MATCH_MS, Log, Paper, fl  # noqa: E402

# ======================= hard risk limits (do not move to config) =======================
DAILY_LOSS_CAP_USD = 10.0  # realised loss per UTC day; reached -> open nothing until the next UTC day
MAX_OPEN_COST_PM_USD = 30.0  # unsettled Polymarket cost (price + fee)
MAX_OPEN_COST_LIGHTER_USD = 40.0  # unsettled Lighter locked collateral (+ fee)
MAX_LEG_COST_USD = 10.0  # either leg of one pair
MIN_CLIP = 5  # shares
PM_MIN_MARKETABLE_USD = 1.0  # Polymarket minimum for marketable orders
HEDGE_OVER_ASK = 0.03  # Polymarket FAK worst price = min(HEDGE_MAX_PX, ask + this)
HEDGE_MAX_PX = 0.99
HEDGE_RETRIES = 3  # after the first attempt
HEDGE_RETRY_WINDOW_S = 2.0
PERSIST_MS = 250  # persistence check: +250 ms after the trigger, re-price the pair from the current books
PERSIST_MIN_EDGE = 0.04  # edge after fees still < this at +250 ms -> skip `not_persistent` (brief 2026-11-26)
STALE_PM_MS = 300  # at the trigger or at +250 ms: PM book age (local now - exchange ts of its last update) or lag > this -> stale_pm
STALE_L_MS = 100  # same for the Lighter book -> stale_lighter
# Leg order (2026-12-18). The 11-26/27 live run went Lighter first and hedged on Polymarket 833 ms after the trigger:
# 109 Lighter fills, 84 pairs at -1.95 c/share, 25 unhedged; the Polymarket ask had moved a median 4c by the time the hedge
# left, while 83% of Lighter quotes were still there at +500 ms. Polymarket was the side that moved. "pm_first": at the
# trigger, Polymarket FAK at the trigger price (no wait, no chase; a no-fill costs nothing), then the Lighter IOC.
LEG_ORDER = "pm_first"  # "lighter_first" = the 11-26 flow (kept, tested, not used)
MIN_LOCK = 0.0  # pm_first: the Lighter leg is taken at any price that still locks at least this per share after fees
L_HEDGE_RETRIES = 2  # after the first Lighter attempt, same limit
L_HEDGE_WINDOW_S = 2.0
L_HEDGE_PAUSE_S = 0.2
PM_NOFILL_COOL_S = 2.0  # per window and side after a Polymarket no-fill
MAX_HELD_USD_PER_DAY = 10.0  # cost of Polymarket fills left unhedged (held to settlement) per UTC day; reached -> open nothing
MARK_S = (1, 5, 30)  # after every Polymarket attempt: both books this many seconds later (`mark`), for the unhedged what-if
L_SILENT_MAX_MS = 5000  # pm_first: no message of any kind on the Lighter socket for this long -> skip `lighter_silent`
PM_KEEPALIVE_S = 2.0  # live: one tiny GET keeps the HTTP/2 connection to the CLOB hot (a cold one costs several round trips)
# Stop rules of the pm_first test, fixed before the first order (2026-12-18); counted over the whole live log of --out
STOP_MIN_ATTEMPTS, STOP_MIN_FILL_RATE = 50, 0.10  # after 50 Polymarket attempts: fewer than 10% filled -> stop
STOP_MIN_PAIRS = 20  # after 20 pairs: pairs below 0 c/share -> stop
STOP_MIN_FILLS, STOP_MAX_UNHEDGED = 20, 0.10  # after 20 Polymarket fills: more than 10% of them left unhedged -> stop
# Polymarket book confirmation (2026-12-18). Since NEX (12-14) the public market socket runs hundreds of ms to seconds
# behind the engine when the market moves (R-D3 FINDINGS, Tokyo/Dublin lag probes), while GET /book stays fresh. So the
# probe also polls GET /book and only trades on a Polymarket book that a snapshot REQUESTED no more than PM_ASOF_MAX_MS
# ago has confirmed. The bound uses our own send time, not the venue's timestamp: no clock or field semantics involved.
PM_ASOF_MAX_MS = 500  # checked at the trigger, at +250 ms and when the Lighter order would be sent -> skip `pm_unconfirmed`
PM_REST_PERIOD_S = 0.2  # per connection
PM_REST_CONNS = 2  # staggered: a snapshot about every 100 ms (10 requests/s; the /book limit is 1,500 per 10 s)
PM_REST_TIMEOUT_S = 2.0
PM_REST_HOST = "clob.polymarket.com"
WS_BUF_S = 3.0  # socket events kept per window, replayed on top of each snapshot when newer than it
STALE_GUARD = "log"  # "log": compute and log the ages and the stale reason on every trigger, never skip for it (default)
#                      "skip": a stale trigger is skipped (`skip` reason stale_pm / stale_lighter)
assert STALE_GUARD in ("log", "skip"), STALE_GUARD
UNWIND_SLIP = 0.05  # unwind IOC worst price = best price -/+ this (fills at book prices, never worse than this)
L_FILL_TIMEOUT_S = 3.0  # Lighter IOC: wait this long for a terminal status, else the leg is ambiguous -> halt
L_POLL_S = 0.25  # status poll interval: <= 12 polls + 1 sendTx per order; standard tier = 60 requests / rolling minute
BALANCE_EVERY_S = 60
STOP_FILE = Path.home() / "lp-arb" / "probe" / "STOP"  # kill switch: open nothing new, finish a hedge in progress

# ======================= venue / environment =======================
OUT_LIVE = Path.home() / "lp-arb" / "probe"
OUT_DRY = Path.home() / "lp-arb" / "probe-dry"  # dry fills never share a ledger with live ones
SSM_REGION = os.environ.get("LPARB_SSM_REGION", "ap-northeast-1")
# Polymarket wallet from env files instead of SSM (2026-12-18: the Octopus wallet, whose key lives in Octopus's own env
# files on the box). Colon-separated paths, a later file overrides an earlier one (the order systemd applies them).
# Only the keys below are read; nothing else in those files enters this process. Unset -> SSM as before.
PM_ENV_FILES = [x for x in os.environ.get("LPARB_PM_ENV_FILES", "").split(":") if x]
PM_ENV_KEYS = ("POLY_PK", "PK", "POLY_FUNDER_ADDRESS", "POLY_SIG_TYPE", "CLOB_API_KEY", "CLOB_API_SECRET", "CLOB_API_PASSPHRASE")
PUSD_MAX_ONLY_FROM = 1798556400  # 2026-12-29 15:00 UTC: Polymarket rejects orders from wallets with a partial pUSD allowance
SSM = {
    "L_ACCOUNT_INDEX": "/lparb/probe/lighter/ACCOUNT_INDEX",
    "L_API_KEY_INDEX": "/lparb/probe/lighter/API_KEY_INDEX",
    "L_API_KEY_PRIVATE_KEY": "/lparb/probe/lighter/API_KEY_PRIVATE_KEY",
    "PM_PRIVATE_KEY": "/lparb/probe/polymarket/PRIVATE_KEY",
    "PM_FUNDER": "/lparb/probe/polymarket/FUNDER",
    "PM_SIGNATURE_TYPE": "/lparb/probe/polymarket/SIGNATURE_TYPE",
}
CLOB = "https://clob.polymarket.com"
DATA_API_V2 = "https://data-api.polymarket.com/v2/positions"  # v1 /positions retired 2026-11-02 (HTTP 410)
DATA_API_PAGE = 500  # v2 max 1000
DATA_API_MAX_PAGES = 20
BTC15M_SLUG = "btc-updown-15m-"  # reconcile scope: only these markets can block a start
BTC15M_EXEMPT_BEFORE = 1795219200  # 2026-11-21 00:00 UTC: foreign BTC 15m positions in windows ended by then don't block
# (the Octopus wallet's newest BTC 15m leftover window ended 2026-11-20 15:30 UTC; anything later still blocks)
BTC15M_FIRST = 1700000000  # 2023-11-14: no real BTC 15m window starts earlier (sanity floor for the slug's timestamp)
L_FEE_LOOKUP_S = (5, 10, 20)  # Lighter charged-fee lookups after a fill (seconds after the fill)
L_FEE_PLAUSIBLE_X = 5.0  # a charged fee > 5x the model (+1c) is not applied (unit check), only logged
L_BASE = "https://mainnet.zklighter.elliot.ai"
# Reused venue code, imported in live mode only and pinned by content hash (a changed file -> refuse to trade).
STATARB_DIR = Path(os.environ.get("LPARB_STATARB_DIR", str(Path.home() / "Stat_Arb")))
RD3_FILE = Path(os.environ.get("LPARB_RD3_FILE", str(Path.home() / "rd3-repo/research/rd3_live/rd3_live.py")))
PINNED = {  # Stat_Arb @b7ef8d3, rd3-repo @5c81bb8
    "statarb/exchange/lighter_client.py": "07116e547990264ccc17f29ae667769ec2185de7376fecaae6d1cf6ea7379c9b",
    "statarb/exchange/base.py": "6128bfb3e3eb0ab633ef29d8f0e4d34c048f7181bdf34271095e704a711c432b",
    "statarb/exchange/__init__.py": "8f03d1e953edd11ee0db0e9d2cccea52373c7b8ac5d1f2b3a58f1e1f1e1d090f",
    "statarb/exchange/paper_client.py": "5be5aa85e448108ec7a40981d5232f274daf781ed3f809ce9d2c813cd56a327e",
    "statarb/config.py": "ca9151d8b2c79925a821235763afb887263a062c60b747533e90425479f1df7f",
    "statarb/secrets.py": "a662ec2f25c2855cf9a53825fd69ce21f46471f4581f1cd2edd7c2e51ccebaa3",
    "rd3_live.py": "9d004f7b36b9b2360e57dcdaa59d28d9ea8932606e5c0a5051e9b9575b20d5a5",
}
PM_CLIENT_VERSION = "1.2.2"  # py_clob_client_v2; 1.2.0's exchange_v3 address is stale (see docs/probe.md)
LIGHTER_SDK_VERSION = "1.1.8"  # lighter-python v1.1.8 @56b3537; signer = lighter-go eb70ce6a (2026-10-19), int64 market index
LIGHTER_SDK_COMMIT = "56b3537cd311117a5a665d74db4c2cce7da155de"  # probe venv only; Stat_Arb/xsmom/ladder stay on 1.1.2 @fd4ee25
SIGN_CHECK_NONCE = 0  # nonce for sign-only checks: the tx is never submitted
# Rejections that come from local validation (the Go signer's txtypes/errors.go, Stat_Arb Market.validate_order) are
# deterministic: the same order is rejected the same way on every trigger -> halt at the first one.
LOCAL_REJECT_RE = re.compile(
    r"is not valid|is invalid|should not be (less|larger) than|should be (nil|larger|equal|either|0 or 1|unique)|should match|"
    r"must be the|is in invalid range|is out of range|must be positive|below market minimum|invalid (private|pub) key|"
    r"client is not created|failed to sign", re.I)


def is_local_reject(reason):
    return bool(reason) and bool(LOCAL_REJECT_RE.search(str(reason)))


def ioc_order_args(signer_cls, market_index, client_order_index, base_amount, price, is_ask):
    """CreateOrder fields for a limit IOC, as the probe sends them and as the sign-only checks sign them.
    order_expiry MUST be the nil expiry (DEFAULT_IOC_EXPIRY = 0): the signer rejects a limit IOC with any expiry
    (`OrderExpiry is invalid`, lighter-go txtypes/create_order.go). Stat_Arb's place_order passes the 28-day default."""
    return dict(market_index=int(market_index), client_order_index=int(client_order_index), base_amount=int(base_amount),
                price=int(price), is_ask=bool(is_ask), order_type=signer_cls.ORDER_TYPE_LIMIT,
                time_in_force=signer_cls.ORDER_TIME_IN_FORCE_IMMEDIATE_OR_CANCEL, reduce_only=False, trigger_price=0,
                order_expiry=signer_cls.DEFAULT_IOC_EXPIRY)

# dry-mode simulation
DRY_BAL = {"lighter": 50.0, "pm": 40.0}
SIM_L_SEND_S, SIM_L_CONFIRM_S = 0.15, 0.25  # IOC reaches the book after SEND, fill confirmed CONFIRM later
SIM_PM_SEND_S, SIM_PM_ACK_S = 0.10, 0.05

DROP_KEYS = {"signature", "sig", "tx_info", "signed", "signed_order", "private_key", "api_secret", "passphrase",
             "api_passphrase", "secret", "l2_signature"}
SIG_RE = re.compile(r"0x[0-9a-fA-F]{130,}")  # 65-byte ECDSA signatures and longer signed blobs


def today(t=None):
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() if t is None else t))


def l_symbol(e):
    return f"BTC-UPDOWN-15M-{e}"


# ======================= redaction =======================
class Redactor:
    """Replaces every registered secret (and its hex/case/0x variants) and any signature-length hex blob."""

    def __init__(self):
        self.pats = []

    def add(self, secret):
        s = str(secret or "").strip()
        if len(s) < 4:  # API_KEY_INDEX / SIGNATURE_TYPE are 1-3 digit selectors, not secrets; redacting "2" would wreck every number
            return
        vs = {s}
        h = s[2:] if s.lower().startswith("0x") else s
        if re.fullmatch(r"[0-9a-fA-F]{16,}", h):
            vs |= {h, "0x" + h}
        for v in vs:
            if len(v) >= 16:  # keys, addresses, API creds: anywhere, even glued to other text
                self.pats.append(re.compile(re.escape(v), re.I))
            else:  # short ids (account index): whole tokens only, so timestamps/ids that contain the digits survive
                self.pats.append(re.compile(r"(?<![0-9A-Za-z])" + re.escape(v) + r"(?![0-9A-Za-z])", re.I))
        self.pats.sort(key=lambda p: -len(p.pattern))  # 0x-variant before the bare hex

    def scrub(self, text):
        text = SIG_RE.sub("[SIG]", str(text))
        for p in self.pats:
            text = p.sub("[REDACTED]", text)
        return text

    def obj(self, o):
        if isinstance(o, dict):
            return {k: self.obj(v) for k, v in o.items() if str(k).lower() not in DROP_KEYS}
        if isinstance(o, (list, tuple)):
            return [self.obj(v) for v in o]
        if o is None or isinstance(o, bool):
            return o
        if isinstance(o, (int, float)):  # an account index logged as a number is still redacted
            t = str(o)
            return o if self.scrub(t) == t else "[REDACTED]"
        return self.scrub(o)


class ScrubStream:
    """stdout/stderr wrapper: nothing reaches the journal unscrubbed (tracebacks, SDK prints, logging)."""

    def __init__(self, inner, red):
        self.inner, self.red = inner, red

    def write(self, s):
        return self.inner.write(self.red.scrub(s))

    def flush(self):
        self.inner.flush()

    def __getattr__(self, k):
        return getattr(self.inner, k)


class ProbeLog(Log):
    """paper.Log (UTC day files, size cap, retention) + redaction + hooks (ledger, settle capture)."""

    def __init__(self, root, red):
        super().__init__(root)
        self.red, self.hooks = red, []

    # the inherited paper model's records: simulated, never trades. Renamed so they cannot be read as the probe's own.
    SIM_KINDS = {"hedge": "paper_hedge", "settle": "paper_settle"}

    def __call__(self, kind, **kw):
        kw = self.red.obj(kw)
        if kind in self.SIM_KINDS:
            kind, kw = self.SIM_KINDS[kind], dict(kw, sim=True)
        for h in self.hooks:
            try:
                h(kind, kw)
            except Exception as ex:  # noqa: BLE001
                super().__call__("error", where="log_hook", err=self.red.scrub(repr(ex))[:300])
        super().__call__(kind, **kw)


# ======================= pure sizing / limits =======================
def clip_size(hedge_px, l_min=5.0, pm_min=5.0):
    """q = max(5, Lighter min, PM min, ceil($1 / hedge price)), whole shares (fits Lighter's 1e-4 and PM's 0.01 size
    steps, and keeps PM BUY amounts at <= 2 decimals)."""
    need = PM_MIN_MARKETABLE_USD / hedge_px if hedge_px > 0 else float("inf")
    return float(math.ceil(max(MIN_CLIP, l_min, pm_min, need) - 1e-9))


def lighter_unit_cost(side, lpx):
    """USDC locked per share on Lighter: BUY Up locks P, SELL Up (= buy Down) locks 1 - P; plus the taker fee."""
    return (lpx if side == "a" else 1 - lpx) + fl(lpx)


def pm_worst(ask):
    return round(min(HEDGE_MAX_PX, ask + HEDGE_OVER_ASK), 2)


def pm_unit_cost(px, rate):
    return px + rate * px * (1 - px)


def lighter_limit(side, lpx, pm_unit):
    """pm_first: the worst Lighter price (0.01 steps from the trigger's price) at which the pair still locks >= MIN_LOCK
    per share after both fees, given what the Polymarket share cost (price + fee). The IOC fills at book prices, best
    first, so a limit beyond the quote costs nothing while the quote is there. None: nothing locks."""
    best = None
    for i in range(100):
        L = round(lpx + 0.01 * i, 2) if side == "a" else round(lpx - 0.01 * i, 2)
        if not 0 < L < 1:
            break
        if ((1 - L) if side == "a" else L) - pm_unit - fl(L) < MIN_LOCK - 1e-12:
            break
        best = L
    return best


AMOUNT_MAX_EXTRA_SHARES = 20  # pm_first: how far above the minimum clip to look for a 2-decimal USDC amount


def cents_clip(q0, px, extra=AMOUNT_MAX_EXTRA_SHARES):
    """The smallest whole-share size >= q0 whose USDC amount (size x price) has at most 2 decimals, or None within
    `extra` more shares. Polymarket refuses a BUY whose amount has more (the maker-amount precision rejection Octopus
    hit, #26); on a 0.01-tick price any whole size qualifies, on a 0.001 tick (prices < 0.04 or > 0.96) it may not."""
    p4 = round(px * 10000)  # the price in 1e-4 units (ticks are 0.01 or 0.001)
    for q in range(int(q0), int(q0) + extra + 1):
        if (q * p4) % 100 == 0:
            return float(q)
    return None


def size_pm_first(side, lpx, lsz, px, hsz, pm_rate, l_min, pm_min, open_l, open_pm, free_l, free_pm):
    """pm_first sizing -> (q, info, None) or (None, info, skip_reason). The Polymarket leg is priced at the trigger price
    (no chase); the Lighter leg at its break-even limit (worst case). q is the smallest size whose Polymarket amount has
    at most 2 decimals."""
    q0 = clip_size(px, l_min, pm_min)
    q = cents_clip(q0, px)
    lim = lighter_limit(side, lpx, pm_unit_cost(px, pm_rate))
    info = dict(q=q, q_min=q0, pm_px=px, pm_size=hsz, lighter_size=lsz, lighter_limit=lim)
    if q is None:
        return None, info, "pm_amount_precision"
    if lim is None:
        return None, info, "no_lock"
    l_cost, pm_cost = q * lighter_unit_cost(side, lim), q * pm_unit_cost(px, pm_rate)
    info.update(lighter_cost=round(l_cost, 4), pm_cost=round(pm_cost, 4))
    if hsz is None or q > hsz + 1e-9:
        return None, info, "pm_size"
    if lsz is None or q > lsz + 1e-9:
        return None, info, "lighter_size"
    if l_cost > MAX_LEG_COST_USD:
        return None, info, "lighter_leg_cost"
    if pm_cost > MAX_LEG_COST_USD:
        return None, info, "pm_leg_cost"
    if open_l + l_cost > MAX_OPEN_COST_LIGHTER_USD:
        return None, info, "lighter_open_cap"
    if open_pm + pm_cost > MAX_OPEN_COST_PM_USD:
        return None, info, "pm_open_cap"
    if free_l is None or free_l < l_cost:
        return None, info, "lighter_balance"
    if free_pm is None or free_pm < pm_cost:
        return None, info, "pm_balance"
    return q, info, None


def size_and_check(side, lpx, lsz, hedge_px, pm_rate, l_min, pm_min, open_l, open_pm, free_l, free_pm):
    """-> (q, info, None) or (None, info, skip_reason). Pure; tested."""
    q = clip_size(hedge_px, l_min, pm_min)
    l_cost = q * lighter_unit_cost(side, lpx)
    pm_cost = q * pm_unit_cost(pm_worst(hedge_px), pm_rate)
    info = dict(q=q, lighter_cost=round(l_cost, 4), pm_cost=round(pm_cost, 4), lighter_size=lsz, hedge_px=hedge_px)
    if lsz is None or q > lsz + 1e-9:
        return None, info, "lighter_size"
    if l_cost > MAX_LEG_COST_USD:
        return None, info, "lighter_leg_cost"
    if pm_cost > MAX_LEG_COST_USD:
        return None, info, "pm_leg_cost"
    if open_l + l_cost > MAX_OPEN_COST_LIGHTER_USD:
        return None, info, "lighter_open_cap"
    if open_pm + pm_cost > MAX_OPEN_COST_PM_USD:
        return None, info, "pm_open_cap"
    if free_l is None or free_l < l_cost:
        return None, info, "lighter_balance"
    if free_pm is None or free_pm < pm_cost:
        return None, info, "pm_balance"
    return q, info, None


# ======================= ledger (state = function of the probe's own log records) =======================
class Ledger:
    KINDS = ("l_fill", "pm_fill", "unwind", "pair", "unhedged", "probe_settle", "l_fee", "pm_order", "l_intent", "l_order", "l_resolved")

    def __init__(self, mode):
        self.mode = mode
        self.win = {}  # window -> {"l": {side: [qty, cost]}, "pm": {token: [shares, cost, side]}, "locked": usd}
        self.realised = collections.defaultdict(float)  # UTC day -> usd
        self.mids, self.tokens = set(), set()  # Lighter market ids / PM tokens this probe ever traded (reconcile)
        self.windows = set()  # every window any of the probe's own records names (reconcile: never exempt these)
        self.held = collections.defaultdict(float)  # UTC day -> cost of Polymarket fills left unhedged (pm_first)
        self.test = dict(attempts=0, fills=0, pairs=0, pair_usd=0.0, pair_sh=0.0, unhedged=0)  # pm_first stop rules
        self.intents = {}  # (id, attempt) -> Lighter hedge IOC logged before sending, with no known outcome yet

    def _w(self, e):
        return self.win.setdefault(int(e), {"l": {}, "pm": {}, "locked": 0.0})

    def apply(self, kind, r):
        if kind not in self.KINDS or r.get("mode") != self.mode:
            return
        day = today(r.get("t_local"))
        try:
            self.windows.add(int(r["window"]))
        except (KeyError, TypeError, ValueError):
            pass
        if kind == "l_intent":
            self.intents[(str(r.get("id")), int(r.get("attempt", 0)))] = {k: r.get(k) for k in (
                "id", "attempt", "window", "side", "market_id", "size", "limit", "symbol")}
            return
        if kind == "l_order":  # an outcome settles the intent, unless it is "ambiguous" (the order may or may not exist)
            if r.get("purpose") == "hedge" and r.get("status") != "ambiguous":
                self.intents.pop((str(r.get("id")), int(r.get("attempt", 0))), None)
            return
        if kind == "l_resolved":  # the operator's answer after checking Lighter by hand (--mode resolve)
            self.intents.pop((str(r.get("id")), int(r.get("attempt", 0))), None)
            return
        if kind == "pm_order":  # pm_first: the first leg's attempts that reached the venue
            if r.get("leg") == "first" and r.get("status") in ("filled", "nofill"):
                self.test["attempts"] += 1
                self.test["fills"] += r["status"] == "filled"
            return
        if kind == "unhedged" and r.get("venue") == "pm":
            if not r.get("excess"):  # shares beyond the checked clip are not a missed hedge
                self.test["unhedged"] += 1
            self.held[day] += r.get("held_cost_usd", 0.0)
            if r.get("window") is not None and int(r["window"]) in self.win:
                w = self.win[int(r["window"])]
                w["held"] = w.get("held", 0.0) + r.get("residual_held", 0.0)
            return
        if kind == "pair" and r.get("leg_order") == "pm_first":
            self.test["pairs"] += 1
            self.test["pair_usd"] += r.get("realised_usd", 0.0)
            self.test["pair_sh"] += r.get("qty", 0.0)
        if kind == "l_fill" and r.get("qty", 0) > 0:
            w = self._w(r["window"])
            leg = w["l"].setdefault(r["side"], [0.0, 0.0])
            leg[0] += r["qty"]
            leg[1] += r["qty"] * lighter_unit_cost(r["side"], r["px"])
            if r.get("market_id"):
                w["mid"] = int(r["market_id"])
                self.mids.add(int(r["market_id"]))
        elif kind == "pm_fill" and r.get("shares", 0) > 0:
            w = self._w(r["window"])
            leg = w["pm"].setdefault(r["token"], [0.0, 0.0, r["side"]])
            leg[0] += r["shares"]
            leg[1] += r["cost"] + r.get("fee_usd", 0.0)
            self.tokens.add(r["token"])
            if r.get("market_id") and "mid" not in w:  # pm_first: a window with only a Polymarket leg must still settle
                w["mid"] = int(r["market_id"])
        elif kind == "unwind" and r.get("qty", 0) > 0:
            w = self._w(r["window"])
            leg = w["l"].get(r["side"])
            if leg and leg[0] > 0:
                frac = min(1.0, r["qty"] / leg[0])
                leg[1] -= leg[1] * frac
                leg[0] -= min(leg[0], r["qty"])
            self.realised[day] += r.get("realised_usd", 0.0)
        elif kind == "pair":
            self._w(r["window"])["locked"] += r.get("realised_usd", 0.0)
            self.realised[day] += r.get("realised_usd", 0.0)
        elif kind == "probe_settle":
            self.win.pop(int(r["window"]), None)
            self.realised[day] += r.get("realised_usd", 0.0)
        elif kind == "l_fee" and r.get("realised_usd"):
            # charged-vs-model Lighter fee, realised when known. Settlement nets it out (cost += adj, locked -= adj) so
            # it is counted once.
            d = r["realised_usd"]
            self.realised[day] += d
            if int(r["window"]) in self.win:
                w = self.win[int(r["window"])]
                w["locked"] += d
                w["ladj"] = w.get("ladj", 0.0) - d

    def replay(self, root):
        for f in sorted(Path(root).glob("????-??-??.jsonl")):
            for line in f.open():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                self.apply(r.get("kind"), r)
        return self

    def open_cost(self, venue):
        k = "l" if venue == "lighter" else "pm"
        return sum(leg[1] for w in self.win.values() for leg in w[k].values() if leg[0] > 1e-9)

    def realised_today(self):
        return self.realised[today()]

    def held_today(self):
        return self.held[today()]

    def pending_windows(self):
        return {int(x["window"]) for x in self.intents.values() if x.get("window") is not None}

    def unresolved_intents(self):
        """Lighter hedge orders sent (or about to be) whose outcome the log does not know: a stop cut them off, or the
        answer was ambiguous. Until each is resolved by hand, nothing may trade and no gap may be recorded as held."""
        return sorted(self.intents.values(), key=lambda x: (str(x["id"]), x["attempt"]))

    def unrecorded_held(self, tol=1e-3):
        """Unsettled windows whose Polymarket shares exceed the Lighter shares by more than the `unhedged` records say:
        the process stopped between the Polymarket fill and the end of the hedge. -> [(window, shares, cost_usd)]."""
        out, pend = [], self.pending_windows()
        for e, w in self.win.items():
            if e in pend:  # its gap may be a Lighter fill the log does not know yet: decided by --mode resolve
                continue
            pm_sh = sum(leg[0] for leg in w["pm"].values())
            pm_cost = sum(leg[1] for leg in w["pm"].values())
            gap = pm_sh - sum(leg[0] for leg in w["l"].values()) - w.get("held", 0.0)
            if gap > tol and pm_sh > 0:
                out.append((e, round(gap, 4), round(gap * pm_cost / pm_sh, 6)))
        return out

    def stop_rule(self):
        """The pm_first test's stop rules -> reason or None."""
        t = self.test
        if t["attempts"] >= STOP_MIN_ATTEMPTS and t["fills"] < STOP_MIN_FILL_RATE * t["attempts"]:
            return "fill_rate"
        if t["pairs"] >= STOP_MIN_PAIRS and t["pair_usd"] < 0:
            return "pairs_negative"
        if t["fills"] >= STOP_MIN_FILLS and t["unhedged"] > STOP_MAX_UNHEDGED * t["fills"]:
            return "unhedged_share"
        return None

    def expected(self):
        """-> ({lighter market id: signed Up qty (+ Up, - Down)}, {pm token: shares}) for unsettled windows."""
        lpos, ppos = collections.defaultdict(float), collections.defaultdict(float)
        for e, w in self.win.items():
            for side, (q, _) in w["l"].items():
                lpos[w.get("mid", l_symbol(e))] += q if side == "a" else -q
            for tok, (s, _, _) in w["pm"].items():
                ppos[tok] += s
        return dict(lpos), dict(ppos)


def btc15m_window(slug):
    """Start ts of a slug that is exactly btc-updown-15m-<ts> (any case) with ts a plausible 15m boundary, else None."""
    m = re.fullmatch(re.escape(BTC15M_SLUG) + r"(\d{10})", str(slug or "").lower())
    ts = int(m.group(1)) if m else None
    return ts if ts is not None and ts % 900 == 0 and ts >= BTC15M_FIRST else None


def btc15m_legacy(slug):
    """True only for a real BTC 15m window that ended by the fixed cutoff BTC15M_EXEMPT_BEFORE (no clock involved)."""
    ts = btc15m_window(slug)
    return ts is not None and ts + 900 <= BTC15M_EXEMPT_BEFORE


def reconcile(ledger, l_positions, l_orders, pm_positions, pm_orders, tol=1e-3, l_symbols=None):
    """Pure. l_positions {market id: signed qty} (binary `bo_positions`; perps as "perp:SYMBOL");
    pm_positions [{token, size, slug, ...}] (pm_positions_v2 rows); l_symbols {market id: symbol}.
    Scope: a position the probe's log does not know is a PROBLEM (refuse to start) only in a BTC 15m up/down market;
    in any other market it is a WARNING. A market whose identity is unknown counts as BTC 15m (fail closed).
    A foreign Polymarket BTC 15m position in a window that ended by BTC15M_EXEMPT_BEFORE (a fixed date) is a WARNING,
    unless the probe's own log has any record for that window: settled leftovers (losers, unclaimed winners) stay
    listed as open and cannot clash with the probe; anything in a later window blocks as before. Open orders on either venue are problems (the probe only sends IOC/FAK). -> (problems, warnings)."""
    exp_l, exp_pm = ledger.expected()
    problems, warns = [], []
    l_symbols = l_symbols or {}
    for sym, q in l_positions.items():
        if abs(q) <= tol:
            continue
        if sym not in ledger.mids:
            name = sym if isinstance(sym, str) else l_symbols.get(sym)
            in_scope = not (isinstance(sym, str) and sym.startswith("perp:")) and (name is None or str(name).upper().startswith("BTC-UPDOWN-15M-"))
            msg = f"lighter position {sym}{f' ({name})' if name and name != sym else ''} {q:+} not created by the probe"
            (problems if in_scope else warns).append(msg if in_scope else msg + " (other market: not blocking)")
        elif abs(q - exp_l.get(sym, 0.0)) > tol:
            problems.append(f"lighter position {sym} {q:+} != probe ledger {exp_l.get(sym, 0.0):+}")
    for sym, q in exp_l.items():
        if abs(q) > tol and abs(l_positions.get(sym, 0.0)) <= tol:
            warns.append(f"probe ledger expects lighter {sym} {q:+} but the venue shows none (settled while down?)")
    if l_orders:
        problems.append(f"{len(l_orders)} open Lighter order(s); the probe only sends IOC")
    for p in pm_positions:
        tok, size = str(p.get("token")), float(p.get("size") or 0)
        if tok in exp_pm and size > exp_pm[tok] + tol:  # more than the log bought: e.g. an order that ended ambiguous and filled
            problems.append(f"polymarket position {p.get('slug') or tok[:12] + '..'} size {size} > probe ledger {exp_pm[tok]}")
        elif tok in exp_pm and size < exp_pm[tok] - tol:
            warns.append(f"polymarket position {p.get('slug') or tok[:12] + '..'} size {size} < probe ledger {exp_pm[tok]} (positions API behind?)")
        if size <= tol or tok in ledger.tokens:
            continue
        slug = str(p.get("slug") or "")
        msg = f"polymarket position {slug or str(p.get('token'))[:12] + '..'} {p.get('outcome') or ''} size {p.get('size')} not created by the probe"
        if btc15m_legacy(slug) and btc15m_window(slug) not in ledger.windows:
            warns.append(msg + " (window ended before 2026-11-21: not blocking)")
        elif not slug or slug.lower().startswith(BTC15M_SLUG):
            problems.append(msg)
        else:
            warns.append(msg + " (other market: not blocking)")
    if pm_orders:
        problems.append(f"{len(pm_orders)} open Polymarket order(s); the probe only sends FAK")
    return problems, warns


def pm_positions_v2(user, get_json=None):
    """All open Polymarket positions of `user` (the funder) from Data API v2, cursor-paginated.
    GET /v2/positions?user=&limit=&filter_type=TOKENS&filter_amount=0 (v2 replaced sizeThreshold with filter_type/
    filter_amount; the default floor is 0.1 shares, 0 keeps dust). status defaults to OPEN, which includes settled but
    unredeemed winners. If the API rejects filter_amount=0 (400), retries once without the filter (0.1 sh floor) and
    says so. -> (rows normalised to {token, condition, size, slug, title, outcome, redeemable, value, status}, notes)."""
    import urllib.error
    import urllib.parse

    get_json = get_json or _get_json
    notes = []
    base = dict(user=user, limit=DATA_API_PAGE, filter_type="TOKENS", filter_amount=0)
    for attempt in (0, 1):
        rows, cursor, seen = [], None, set()
        try:
            for _ in range(DATA_API_MAX_PAGES):
                q = dict(base, cursor=cursor) if cursor else base  # a cursor must keep the user anchor
                body = get_json(DATA_API_V2 + "?" + urllib.parse.urlencode(q))
                if not isinstance(body, dict) or not isinstance(body.get("data"), list):
                    raise RuntimeError("Data API v2 positions: response has no data list")
                rows += body["data"]
                pg = body.get("pagination") or {}
                if not pg.get("has_more"):
                    return [_pm_row(r) for r in rows], notes
                cursor = pg.get("next_cursor")
                if not cursor or cursor in seen:
                    raise RuntimeError("Data API v2 positions: has_more without a new next_cursor")
                seen.add(cursor)
            raise RuntimeError(f"Data API v2 positions: more than {DATA_API_MAX_PAGES} pages")
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read() or b"{}")
            except Exception:  # noqa: BLE001
                err = {}
            if e.code == 400 and attempt == 0 and str(err.get("parameter", "")).startswith("filter"):
                base = dict(user=user, limit=DATA_API_PAGE)
                notes.append("Data API rejected filter_amount=0; positions below 0.1 sh (dust) are not listed")
                continue
            raise RuntimeError(f"Data API v2 positions HTTP {e.code}: {err.get('error') or e.reason}"[:300]) from None
    raise RuntimeError("unreachable")


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "lp-arb-probe"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def _pm_row(r):
    return dict(token=str(r.get("token_id") or r.get("asset") or ""), condition=r.get("condition_id"),
                size=float(r.get("current_size") if r.get("current_size") is not None else r.get("size") or 0),
                slug=r.get("slug") or "", title=r.get("title"), outcome=r.get("outcome"), redeemable=bool(r.get("redeemable")),
                value=float(r.get("current_value") or 0), status=r.get("status"))


def lighter_fee_charged(trades, coid):
    """Our IOC's charged Lighter fee from its trades (recentTrades / account trades rows).
    `taker_fee`/`maker_fee` are the effective rate in fee ticks, 1e6 = 100% (docs.lighter.xyz, binary options trading and
    fees: fee = 0.01 x bo_fee_rate x size x P(1-P); example 4900 at 0.51 = $0.2499 on 100 sh), so fee = rate x usd_amount
    / 1e6. Public trades agree (the rate does not scale with size). The raw values are logged, and a result
    > L_FEE_PLAUSIBLE_X x the model is not applied. -> (usd or None, [per-trade detail])."""
    rows, usd = [], 0.0
    for t in trades:
        bid, ask = str(t.get("bid_client_id")), str(t.get("ask_client_id"))
        if str(coid) not in (bid, ask):
            continue
        we_bid = str(coid) == bid
        maker_ask = bool(t.get("is_maker_ask"))
        taker = we_bid == maker_ask  # we bid and the maker was the ask -> we took
        rate = t.get("taker_fee") if taker else t.get("maker_fee")
        n = float(t.get("usd_amount") or (float(t.get("size") or 0) * float(t.get("price") or 0)))
        f = (float(rate) * n / 1e6) if rate is not None else 0.0
        usd += f
        rows.append(dict(trade_id=t.get("trade_id"), price=t.get("price"), size=t.get("size"), usd_amount=n, role="taker" if taker else "maker",
                         fee_rate_raw=rate, fee_usd=round(f, 8)))
    return (round(usd, 8) if rows else None), rows


def account_positions(a):
    """/account -> {market_id: signed Up qty (+ Up, - Down), "perp:SYM": signed qty}. Binary positions are `bo_positions`
    [{market_id, sign (1 Up, -1 Down), size, ...}]: a model attribute on lighter-sdk >= 1.1.8, additional_properties on
    1.1.2 (read both: an SDK change must not make the reconcile blind)."""
    pos = {}
    bo = [x.to_dict() if hasattr(x, "to_dict") else x for x in (getattr(a, "bo_positions", None) or ())]
    bo = bo or list((getattr(a, "additional_properties", None) or {}).get("bo_positions") or ())
    for p in bo:
        q = float(p.get("size") or 0)
        if q:
            pos[int(p["market_id"])] = q if int(p.get("sign") or 1) == 1 else -q
    for p in getattr(a, "positions", None) or ():
        q = float(p.position)
        if q:
            pos[f"perp:{p.symbol}"] = q if int(p.sign) == 1 else -q
    return pos


def lighter_symbols(mids, http=None):
    """{market id: symbol} from the public orderBooks?market_id= (binary markets are not in the default listing)."""
    http = http or P.http_json
    out = {}
    for m in mids:
        try:
            out[m] = (http(P.L_REST + f"orderBooks?market_id={m}").get("order_books") or [{}])[0].get("symbol")
        except Exception:  # noqa: BLE001
            out[m] = None
    return out


# ======================= secrets / reused code (live only) =======================
def read_env_keys(paths, keys=PM_ENV_KEYS):
    """KEY=value lines of the given files, only the named keys, a later file overriding an earlier one. Values stay in
    memory; a missing file is an error (a wrong path must not silently fall back to another wallet)."""
    out = {}
    for path in paths:
        with open(path) as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                if k.startswith("export "):
                    k = k[7:].strip()
                v = v.split(" #", 1)[0].strip()  # an inline comment is not part of a key (and must not hide it from the redactor)
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                if k in keys:
                    out[k] = v
    return out


def load_secrets(client=None, pm_env_files=None):
    """SSM -> {logical name: value}. Values never leave memory; names only in errors. With PM env files (LPARB_PM_ENV_FILES)
    the three Polymarket values come from those files and only the Lighter parameters are read from SSM."""
    files = PM_ENV_FILES if pm_env_files is None else list(pm_env_files)
    names = {k: n for k, n in SSM.items() if not (files and k.startswith("PM_"))}
    if client is None:
        import boto3

        client = boto3.client("ssm", region_name=SSM_REGION)
    r = client.get_parameters(Names=list(names.values()), WithDecryption=True)
    if r.get("InvalidParameters"):
        raise RuntimeError(f"missing SSM parameters: {sorted(r['InvalidParameters'])}")
    by = {p["Name"]: p["Value"] for p in r["Parameters"]}
    sec = {k: by[n] for k, n in names.items()}
    if files:
        env = read_env_keys(files)
        pk, st = env.get("POLY_PK") or env.get("PK"), env.get("POLY_SIG_TYPE")
        if not pk or not st:
            raise RuntimeError("LPARB_PM_ENV_FILES: POLY_PK (or PK) and POLY_SIG_TYPE must both be set in those files")
        funder = env.get("POLY_FUNDER_ADDRESS", "")
        if str(st).strip() != "0" and not funder:  # a proxy / Safe / deposit wallet: positions and orders live at the funder
            raise RuntimeError("LPARB_PM_ENV_FILES: POLY_SIG_TYPE is not 0, so POLY_FUNDER_ADDRESS must be set in those files")
        sec.update(PM_PRIVATE_KEY=pk, PM_SIGNATURE_TYPE=st, PM_FUNDER=funder)
        if env.get("CLOB_API_KEY") and env.get("CLOB_API_SECRET") and env.get("CLOB_API_PASSPHRASE"):
            # the wallet's existing API key: use it as it is, derive or create nothing on that account
            sec.update(PM_API_KEY=env["CLOB_API_KEY"], PM_API_SECRET=env["CLOB_API_SECRET"], PM_API_PASSPHRASE=env["CLOB_API_PASSPHRASE"])
    return sec


def pm_protocol(m, toks):
    """Gamma market -> True on a Polymarket Protocol V2 market (crypto markets created from 2026-12-01 19:00 UTC), whose
    orders must be signed for Exchange V3; False on a CTF market. Unknown version, or V2 position ids that are not the
    CLOB token ids, raise: we would not know how to sign or which id to trade (rd3_live.window_info, same rule)."""
    ver = m.get("version") or "v1"
    if ver not in ("v1", "v2"):
        raise ValueError(f"unknown Polymarket market version {ver!r} for {m.get('slug')}")
    pids = m.get("positionIds")
    if ver == "v2" and pids:
        ids = [str(x) for x in (json.loads(pids) if isinstance(pids, str) else pids)]
        if sorted(ids) != sorted(str(t) for t in toks):
            raise ValueError(f"positionIds differ from clobTokenIds for {m.get('slug')}")
    return ver == "v2"


def pm_order_args(token, price, size, v2):
    """BUY order arguments. On a Protocol V2 market the id goes in position_id, which makes py_clob_client_v2 sign for
    Exchange V3; sent as token_id it is signed for the CTF exchange and the venue answers 'invalid POLY_1271 signature:
    signature does not match order hash' (R-D3 self-test, 2026-12-03)."""
    from py_clob_client_v2.clob_types import OrderArgs

    return OrderArgs(price=price, size=size, side="BUY", **({"position_id": token} if v2 else {"token_id": token}))


class PMRest:
    """GET /book over keep-alive HTTPS, one connection per key (a key is used by one request at a time). Standard library
    only, so dry mode needs no SDK. -> (book, t_send, t_recv), local clock."""

    def __init__(self, host=PM_REST_HOST, timeout=PM_REST_TIMEOUT_S, conn_cls=http.client.HTTPSConnection):
        self.host, self.timeout, self.conn_cls, self.conns = host, timeout, conn_cls, {}

    def fetch(self, key, token):
        c = self.conns.get(key)
        try:
            if c is None:
                c = self.conns[key] = self.conn_cls(self.host, timeout=self.timeout)
            t_send = time.time()
            c.request("GET", f"/book?token_id={token}", headers={"User-Agent": "lp-arb-probe", "Accept": "application/json"})
            r = c.getresponse()
            body = r.read()
            t_recv = time.time()
            if r.status != 200:
                raise RuntimeError(f"GET /book HTTP {r.status}")
            return json.loads(body), t_send, t_recv
        except Exception:
            self.close(key)
            raise

    def close(self, key=None):
        for k in [key] if key is not None else list(self.conns):
            c = self.conns.pop(k, None)
            if c is not None:
                try:
                    c.close()
                except Exception:  # noqa: BLE001
                    pass


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def verify_pins():
    bad = []
    for rel, want in PINNED.items():
        p = RD3_FILE if rel == "rd3_live.py" else STATARB_DIR / rel
        got = sha(p) if p.exists() else "missing"
        if got != want:
            bad.append(f"{p}: {got[:12]} != pinned {want[:12]}")
    from importlib.metadata import version

    v = version("py_clob_client_v2")
    if v != PM_CLIENT_VERSION:
        bad.append(f"py_clob_client_v2 {v} != {PM_CLIENT_VERSION}")
    lv_, lc = lighter_sdk_installed()
    if lv_ != LIGHTER_SDK_VERSION or lc != LIGHTER_SDK_COMMIT:
        bad.append(f"lighter-sdk {lv_} @{(lc or '?')[:10]} != {LIGHTER_SDK_VERSION} @{LIGHTER_SDK_COMMIT[:10]} "
                   "(older signers reject binary-option market ids: 'MarketIndex is not valid')")
    return bad


def lighter_sdk_installed():
    """(version, git commit) of the installed lighter-sdk (from its dist-info direct_url.json)."""
    from importlib.metadata import PackageNotFoundError, distribution

    try:
        d = distribution("lighter-sdk")
    except PackageNotFoundError:
        return None, None
    try:
        commit = json.loads(d.read_text("direct_url.json") or "{}").get("vcs_info", {}).get("commit_id")
    except ValueError:
        commit = None
    return d.version, commit


def import_rd3():
    spec = importlib.util.spec_from_file_location("rd3_live", RD3_FILE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ======================= venues =======================
def binary_client_class():
    """Stat_Arb's LighterClient (hash-pinned, imported from STATARB_DIR) + the binary-market bits it lacks. Module level so
    the IOC path and sign check can be tested without building a client (which needs the network and a key)."""
    sys.path.insert(0, str(STATARB_DIR))
    from statarb.exchange import base as B
    from statarb.exchange.lighter_client import LighterClient

    class BinaryLighterClient(LighterClient):
        def _refresh_markets(self):  # the default orderBooks listing has no binary markets: keep added ones
            keep = {s: m for s, m in getattr(self, "_markets", {}).items() if "UPDOWN" in s}
            super()._refresh_markets()
            with self._lock:
                self._markets.update(keep)

        def add_market(self, market_id):
            resp = self._with_retries(f"order_books({market_id})", lambda: self._order_api.order_books(market_id=market_id))
            for ob in resp.order_books:
                m = B.Market(symbol=ob.symbol, market_id=ob.market_id, price_decimals=ob.supported_price_decimals,
                             size_decimals=ob.supported_size_decimals, min_base_amount=float(ob.min_base_amount),
                             min_quote_amount=float(ob.min_quote_amount))
                with self._lock:
                    self._markets[ob.symbol] = m
                return m

        def _auth(self):
            return self._signer.create_auth_token_with_expiry(api_key_index=self._config.api_key_index)[0]

        def snapshot(self):
            """Binary positions are NOT in `positions`: /account returns them as `bo_positions`
            [{market_id, sign (1 Up, -1 Down), size, avg_entry_price, entry_quote}]: SDK 1.1.8 models it (`a.bo_positions`), 1.1.2 kept it
            (kept in additional_properties). -> positions {market_id: signed Up qty, "perp:SYM": signed qty}."""
            a = self._with_retries("account", lambda: self._account_api.account(by="index", value=str(self._config.account_index))).accounts[0]
            pos = account_positions(a)
            return dict(available=float(a.available_balance), collateral=float(a.collateral), positions=pos)

        def account_detail(self):
            """--mode check: account type/tier/status as the API reports them (raw codes; nothing interpreted)."""
            a = self._with_retries("account", lambda: self._account_api.account(by="index", value=str(self._config.account_index))).accounts[0]
            out = dict(account_type=a.account_type, account_trading_mode=a.account_trading_mode, status=a.status,
                       available=float(a.available_balance), collateral=float(a.collateral),
                       pending_order_count=a.pending_order_count, total_order_count=a.total_order_count)
            try:
                lim = self._with_retries("account_limits", lambda: self._account_api.account_limits(
                    account_index=self._config.account_index, authorization=self._auth()))
                out.update(user_tier=lim.user_tier, user_tier_name=lim.user_tier_name, taker_fee_tick=lim.current_taker_fee_tick,
                           maker_fee_tick=lim.current_maker_fee_tick)
            except Exception as ex:  # noqa: BLE001
                out["limits_error"] = repr(ex)[:200]
            return out

        def my_trades(self, market_id):
            """The account's latest trades in a market (authenticated), as dicts with fee fields."""
            r = self._with_retries("trades(account)", lambda: self._order_api.trades(
                sort_by="timestamp", limit=100, market_id=int(market_id), account_index=self._config.account_index,
                sort_dir="desc", authorization=self._auth()))
            return [t.to_dict() for t in (getattr(r, "trades", None) or ())]

        def place_order(self, request):
            """IOC: Stat_Arb's place_order, but with the nil order expiry a limit IOC requires (Stat_Arb passes the
            28-day default -> `OrderExpiry is invalid`). Other order types: unchanged."""
            if request.order_type is not B.OrderType.IOC:
                return super().place_order(request)
            market = self._market(request.symbol)
            signer = self._signer
            size, px_ = market.round_size(request.size), market.round_price(request.limit_price)
            reject = market.validate_order(size, px_)
            coid = request.client_order_id or self._id_gen.next()
            if reject is not None:
                return B.OrderResult(client_order_id=coid, symbol=request.symbol, side=request.side, status=B.OrderStatus.REJECTED,
                                     requested_size=size, reason=reject)
            args = ioc_order_args(signer, market.market_id, coid, self._to_base_int(market, size), self._to_price_int(market, px_),
                                  request.side is B.OrderSide.SELL)
            # sent ONCE: Stat_Arb's _with_retries would call create_order again after a timeout, i.e. possibly a second IOC
            # (review of 7bc00b3, finding 13). An exception here reaches LighterLive.ioc as an ambiguous leg -> halt.
            _, tx_hash, err = self._run(signer.create_order(**args))
            if err is not None:
                return B.OrderResult(client_order_id=coid, symbol=request.symbol, side=request.side, status=B.OrderStatus.REJECTED,
                                     requested_size=size, reason=str(err))
            with self._lock:
                self._submitted[coid] = (request.side, size)
            return B.OrderResult(client_order_id=coid, symbol=request.symbol, side=request.side, status=B.OrderStatus.NEW,
                                 requested_size=size, exchange_order_id=str(tx_hash))

        def sign_check(self, market_id, size, price, is_ask=False):
            """Sign (never submit) the exact IOC the probe would send on this market, with the real key.
            -> (ok, error). The signed tx is discarded (it carries a signature) and nothing is sent."""
            m = self.add_market(market_id)
            args = ioc_order_args(self._signer, market_id, 1, self._to_base_int(m, size), self._to_price_int(m, price), is_ask)
            _, tx_info, _, err = self._signer.sign_create_order(**args, nonce=SIGN_CHECK_NONCE, api_key_index=self._config.api_key_index)
            del tx_info
            return err is None, err

        def close(self):
            """Stat_Arb's close() closes its ApiClient only; the SignerClient holds a second aiohttp session."""
            try:
                self._run(self._signer.close())
            except Exception:  # noqa: BLE001
                pass
            super().close()

        def active_orders(self):
            r = self._with_retries("account_active_orders(all)", lambda: self._order_api.account_active_orders(
                account_index=self._config.account_index, authorization=self._auth()))
            return [o.to_dict() for o in (r.orders or ())]

        def order_raw(self, coid):
            r = self._with_retries("account_orders", lambda: self._order_api.account_orders(
                account_index=self._config.account_index, authorization=self._auth(), client_order_indexes=str(coid)))
            for o in getattr(r, "orders", None) or ():
                if int(o.client_order_index) == int(coid):
                    return o.to_dict()
            return None


    BinaryLighterClient.B = B
    return BinaryLighterClient


class LighterLive:
    """Stat_Arb's LighterClient + the binary-market bits it lacks, on lighter-sdk 1.1.8 (probe venv only)."""

    def __init__(self, sec):
        sys.path.insert(0, str(STATARB_DIR))
        from statarb.config import LighterConfig

        BinaryLighterClient = binary_client_class()
        self.B = BinaryLighterClient.B

        cfg = LighterConfig(base_url=L_BASE, api_key_private_key=sec["L_API_KEY_PRIVATE_KEY"], account_index=int(sec["L_ACCOUNT_INDEX"]),
                            api_key_index=int(sec["L_API_KEY_INDEX"]), request_timeout_s=5.0, max_retries=1, retry_backoff_s=0.1)
        self.c = BinaryLighterClient(cfg)

    async def prepare(self, w):
        m = await asyncio.to_thread(self.c.add_market, w.mid)
        return dict(l_min=m.min_base_amount, l_size_dec=m.size_decimals, l_px_dec=m.price_decimals) if m else None

    async def ioc(self, w, is_buy_up, price, size):
        B = self.B
        sym = l_symbol(w.e)
        req = B.OrderRequest(symbol=sym, side=B.OrderSide.BUY if is_buy_up else B.OrderSide.SELL, size=size,
                             order_type=B.OrderType.IOC, limit_price=price)
        out = dict(t_send=time.time(), venue="lighter", symbol=sym, is_buy_up=is_buy_up, limit=price, size=size)
        try:
            res = await asyncio.to_thread(self.c.place_order, req)
        except Exception as ex:  # noqa: BLE001  ExchangeError after retries: the order may or may not exist
            return dict(out, status="ambiguous", filled=0.0, reason=repr(ex)[:300], t_ack=time.time())
        out.update(t_ack=time.time(), coid=res.client_order_id, tx=res.exchange_order_id)
        if res.status is B.OrderStatus.REJECTED:
            local = not res.exchange_order_id and is_local_reject(res.reason)
            return dict(out, status="rejected", filled=0.0, reason=res.reason, local=local)
        end = time.time() + L_FILL_TIMEOUT_S
        while time.time() < end:  # IOC: poll the authoritative status (not-found right after send = still pending)
            try:
                st = await asyncio.to_thread(self.c._query_order_status, sym, res.client_order_id)
            except Exception as ex:  # noqa: BLE001
                st, out["poll_err"] = None, repr(ex)[:200]
            if st is not None and st.status in (B.OrderStatus.FILLED, B.OrderStatus.CANCELED):
                raw = None
                if st.filled_size > 0:
                    try:
                        raw = await asyncio.to_thread(self.c.order_raw, res.client_order_id)
                    except Exception:  # noqa: BLE001
                        raw = None
                return dict(out, status="filled" if st.filled_size > 0 else "nofill", filled=st.filled_size,
                            avg_px=st.avg_fill_price or None, order_index=st.exchange_order_id, t_fill=time.time(),
                            exch={k: (raw or {}).get(k) for k in ("timestamp", "transaction_time", "updated_at", "created_at", "status",
                                                                     "filled_base_amount", "filled_quote_amount")})
            await asyncio.sleep(L_POLL_S)
        return dict(out, status="ambiguous", filled=0.0, reason=f"no terminal status within {L_FILL_TIMEOUT_S}s")

    async def fee_charged(self, market_id, coid):
        """Off the hot path: the order's trades, from the account's own trades (authenticated), else the public
        recentTrades. -> raw trade dicts that carry our client order id."""
        rows = []
        try:
            rows = await asyncio.to_thread(self.c.my_trades, market_id)
        except Exception:  # noqa: BLE001
            rows = []
        mine = [t for t in rows if str(coid) in (str(t.get("ask_client_id")), str(t.get("bid_client_id")))]
        if not mine:
            d = await asyncio.to_thread(P.http_json, P.L_REST + f"recentTrades?market_id={market_id}&limit=100")
            mine = [t for t in d.get("trades") or () if str(coid) in (str(t.get("ask_client_id")), str(t.get("bid_client_id")))]
        return mine

    async def sign_check(self, mid, size=MIN_CLIP, price=0.5, is_ask=False):
        return await asyncio.to_thread(self.c.sign_check, mid, size, price, is_ask)

    def close(self):
        self.c.close()

    async def balance(self):
        s = await asyncio.to_thread(self.c.snapshot)
        return dict(free=s["available"], collateral=s["collateral"], positions=s["positions"])

    async def open_orders(self):
        return await asyncio.to_thread(self.c.active_orders)

    async def account_info(self):
        return await asyncio.to_thread(self.c.account_detail)

    async def market_info(self, mid):
        """The signer client registers the market exactly as live `prepare` does (Stat_Arb's market cache)."""
        m = await asyncio.to_thread(self.c.add_market, mid)
        return dict(symbol=m.symbol, l_min=m.min_base_amount, l_size_dec=m.size_decimals, l_px_dec=m.price_decimals) if m else None


class PMLive:
    """rd3_live's client set-up (HTTP/2 keep-alive, derived API creds, version resolve) and its response parsing."""

    def __init__(self, sec, red):
        self.rd3 = import_rd3()
        from py_clob_client_v2 import ClobClient

        cfg = {"POLY_PRIVATE_KEY": sec["PM_PRIVATE_KEY"], "POLY_SIGNATURE_TYPE": sec["PM_SIGNATURE_TYPE"], "POLY_FUNDER_ADDRESS": sec["PM_FUNDER"]}
        if sec.get("PM_API_KEY"):  # rd3.make_client then sets these and derives/creates nothing
            cfg.update(CLOB_API_KEY=sec["PM_API_KEY"], CLOB_API_SECRET=sec["PM_API_SECRET"], CLOB_API_PASSPHRASE=sec["PM_API_PASSPHRASE"])
        with derive_first(ClobClient):  # rd3.make_client calls create_or_derive_api_key: create first -> 400 logged each start
            self.c = self.rd3.make_client(cfg)
        self.creds_source = "provided" if sec.get("PM_API_KEY") else getattr(self.c, "_probe_creds_source", None)
        self.v2 = {}  # token -> True on a Protocol V2 market (set per window from Gamma); unknown token -> no order
        cr = self.c.creds
        for v in (cr.api_key, cr.api_secret, cr.api_passphrase):
            red.add(v)
        self.funder = (sec["PM_FUNDER"] or "").strip() or self.c.get_address()  # positions live at the funder (proxy) or the EOA
        self.server_version = self.c.get_version()

    async def prepare(self, w, cond, toks):
        def warm():
            for t in toks:
                self.c.get_tick_size(t)
                self.c.get_neg_risk(t)
            self.c.get_clob_market_info(cond)

        await asyncio.to_thread(warm)

    healthy = True  # False while the keep-alive GET fails: no new Polymarket order (it would end ambiguous)

    async def keepalive(self, stop):
        fails = 0
        while not stop.is_set():
            try:
                await asyncio.to_thread(self.c.get_ok)
                self.healthy, fails = True, 0
            except Exception:  # noqa: BLE001
                self.healthy, fails = False, fails + 1
                if fails >= 2:  # a kept-forever HTTP/2 connection can wedge (rd3_live.reset_http, Tokyo 2026-11-18)
                    try:
                        await asyncio.to_thread(self.rd3.reset_http)
                    except Exception:  # noqa: BLE001
                        pass
                    fails = 0
            try:
                await asyncio.wait_for(stop.wait(), PM_KEEPALIVE_S)
            except asyncio.TimeoutError:
                pass

    def set_protocol(self, toks, v2):
        for t in toks:
            self.v2[t] = bool(v2)
        while len(self.v2) > 64:
            self.v2.pop(next(iter(self.v2)))

    def order_args(self, token, price, size):
        if token not in self.v2:
            raise ValueError("Polymarket market protocol unknown for this token (no meta): refusing to sign")
        return pm_order_args(token, price, size, self.v2[token])

    async def sign_check(self, token, size=MIN_CLIP, price=0.5):
        """Build and sign (never send) the BUY this window would use. -> (ok, error)."""
        def go():
            self.c.create_order(self.order_args(token, price, float(size)))

        try:
            await asyncio.to_thread(go)
            return True, None
        except Exception as ex:  # noqa: BLE001
            return False, repr(ex)[:300]

    async def post_only_roundtrip(self, token, price=0.01, size=float(MIN_CLIP)):
        """--mode pmtest: one post-only BUY far below the market (5 sh @ 1c = $0.05 at most), seen among the open orders,
        then cancelled. Proves this wallet's signature, signature type and allowance on this market's exchange before any
        Lighter leg depends on a hedge. -> dict (never raises)."""
        from py_clob_client_v2.clob_types import OrderPayload, OrderType

        def go():
            out = dict(order=f"post-only GTC BUY {size:g} sh @ {price}", listed=None, cancelled=None)
            try:
                r = self.c.post_order(self.c.create_order(self.order_args(token, price, size)), OrderType.GTC, post_only=True)
            except Exception as ex:  # noqa: BLE001
                return dict(out, ok=False, error=str(getattr(ex, "error_msg", None) or repr(ex))[:300], code=getattr(ex, "status_code", None))
            r = r if isinstance(r, dict) else {}
            oid = r.get("orderID") or r.get("orderId")
            out["post"] = {k: r.get(k) for k in ("success", "status", "errorMsg")}
            if not oid:
                return dict(out, ok=False, error="no order id in the response")
            try:
                t0 = time.time()
                while time.time() - t0 < 3 and not out["listed"]:  # the listing lags the post by tens of ms
                    out["listed"] = any((o.get("id") or o.get("orderID")) == oid for o in self.c.get_open_orders())
                    if not out["listed"]:
                        time.sleep(0.1)
            except Exception as ex:  # noqa: BLE001
                out["list_error"] = repr(ex)[:200]
            try:
                self.c.cancel_order(OrderPayload(orderID=oid))
                time.sleep(1)
                st = str((self.c.get_order(oid) or {}).get("status", "")).upper()
                out["after_cancel"], out["cancelled"] = st, st in ("CANCELED", "CANCELLED")
                out["size_matched"] = float((self.c.get_order(oid) or {}).get("size_matched") or 0)
            except Exception as ex:  # noqa: BLE001
                out["cancel_error"] = repr(ex)[:200]
            out["ok"] = bool(out["cancelled"])
            return out

        return await asyncio.to_thread(go)

    async def fak_buy(self, token, price, size):
        from py_clob_client_v2.clob_types import OrderType
        from py_clob_client_v2.exceptions import PolyApiException

        rd3 = self.rd3
        out = dict(venue="pm", token=token, limit=price, size=size, t_sign=time.time())

        def go():
            try:
                signed = self.c.create_order(self.order_args(token, price, size))
            except Exception as ex:  # noqa: BLE001  built/signed locally, nothing sent: deterministic
                raise LocalReject(repr(ex)[:300]) from None
            out["t_send"] = time.time()
            return self.c.post_order(signed, OrderType.FAK)

        try:
            resp = await asyncio.to_thread(go)
        except LocalReject as e:
            return dict(out, t_ack=time.time(), status="rejected", local=True, shares=0.0, cost=0.0, reason=str(e))
        except PolyApiException as e:
            msg = getattr(e, "error_msg", None) or str(e)
            kind = rd3.classify_api_error(e.status_code, msg)
            return dict(out, t_ack=time.time(), status="nofill" if kind == "nofill" else kind, shares=0.0, cost=0.0,
                        code=e.status_code, reason=str(msg)[:300])
        except Exception as ex:  # noqa: BLE001
            return dict(out, t_ack=time.time(), status="ambiguous", shares=0.0, cost=0.0, reason=repr(ex)[:300])
        out["t_ack"] = time.time()
        kind, oid, sh, cost = rd3.parse_post(resp, size, price)
        out.update(order_id=oid, resp_status=(resp or {}).get("status") if isinstance(resp, dict) else None)
        if kind == "pending":
            if not oid:
                return dict(out, status="ambiguous", shares=0.0, cost=0.0, reason="no order id")
            r = await asyncio.to_thread(rd3.resolve_fill, self.c, oid, 3.0)
            if r is None:
                return dict(out, status="ambiguous", shares=0.0, cost=0.0, reason="fill unresolved in 3 s")
            sh, cost, est = r
            out["cost_est"] = est
            kind = "filled" if sh > 0 else "nofill"
        if kind == "rejected":
            return dict(out, status="rejected", shares=0.0, cost=0.0, reason=str(resp)[:300])
        if sh > 0 and not rd3.fill_within_order(sh, cost, size, price):
            return dict(out, status="ambiguous", shares=sh, cost=cost, reason="fill outside order bounds")
        return dict(out, status="filled" if sh > 0 else "nofill", shares=sh, cost=cost, t_fill=time.time())

    async def fee_charged(self, oid):
        """Best effort, off the hot path: fee_rate_bps on the order's trades."""
        from py_clob_client_v2.clob_types import TradeParams

        def go():
            o = self.c.get_order(oid) or {}
            rows = []
            for tid in o.get("associate_trades") or []:
                for t in self.c.get_trades(TradeParams(id=tid), only_first_page=True):
                    rows.append(dict(price=float(t["price"]), size=float(t["size"]), fee_rate_bps=float(t.get("fee_rate_bps") or 0),
                                     match_time=t.get("match_time")))
            return rows

        return await asyncio.to_thread(go)

    async def balance(self):
        return dict(free=await asyncio.to_thread(self.rd3.cash, self.c))

    async def allowance(self):
        """Raw COLLATERAL balance/allowances (L2-authenticated). The probe only BUYs, so only collateral is spent."""
        from py_clob_client_v2.clob_types import AssetType, BalanceAllowanceParams

        return await asyncio.to_thread(self.c.get_balance_allowance, BalanceAllowanceParams(asset_type=AssetType.COLLATERAL))

    async def closed_only(self):
        return await asyncio.to_thread(self.c.get_closed_only_mode)

    def spender(self, version, neg_risk=False):
        """The exchange contract a BUY is signed for (py_clob_client_v2 order_builder: v3 -> exchange_v3, v2 -> exchange_v2)."""
        from py_clob_client_v2.config import get_contract_config

        cc = get_contract_config(self.c.chain_id if hasattr(self.c, "chain_id") else 137)
        if int(version) == 3:
            return "exchange_v3", cc.exchange_v3
        return ("neg_risk_exchange_v2", cc.neg_risk_exchange_v2) if neg_risk else ("exchange_v2", cc.exchange_v2)

    async def open_orders(self):
        return await asyncio.to_thread(self.c.get_open_orders)

    async def positions(self):
        rows, notes = await asyncio.to_thread(pm_positions_v2, self.funder)
        self.positions_notes = notes
        return rows

    def close(self):
        try:
            import py_clob_client_v2.http_helpers.helpers as H

            hc = getattr(H, "_http_client", None)
            if hc is not None and hasattr(hc, "close"):
                hc.close()
        except Exception:  # noqa: BLE001
            pass


class LocalReject(Exception):
    """An order that failed before anything was sent (build / sign)."""


class derive_first:
    """Context manager: ClobClient.create_or_derive_api_key -> derive the existing key first, create only if that fails.
    The library's order (create, then derive) logs `Could not create api key` (400) on every start once a key exists."""

    def __init__(self, cls):
        self.cls = cls

    def __enter__(self):
        self.orig = self.cls.create_or_derive_api_key

        def derive_then_create(c, nonce=None):
            try:
                cr = c.derive_api_key(nonce=nonce)
                if cr and cr.api_key:
                    c._probe_creds_source = "derived"
                    return cr
            except Exception:  # noqa: BLE001
                pass
            c._probe_creds_source = "created"
            return c.create_api_key(nonce=nonce)

        self.cls.create_or_derive_api_key = derive_then_create
        return self

    def __exit__(self, *exc):
        self.cls.create_or_derive_api_key = self.orig
        return False


class LighterSim:
    """Dry mode: the IOC meets the live Lighter book SIM_L_SEND_S after sending; walks levels at or better than the limit."""

    def __init__(self, probe):
        self.p, self.n = probe, 0

    async def prepare(self, w):
        d = await asyncio.to_thread(P.http_json, P.L_REST + f"orderBooks?market_id={w.mid}")
        ob = d["order_books"][0]
        return dict(l_min=float(ob["min_base_amount"]), l_size_dec=ob["supported_size_decimals"], l_px_dec=ob["supported_price_decimals"])

    async def ioc(self, w, is_buy_up, price, size):
        self.n += 1
        out = dict(t_send=time.time(), venue="lighter", symbol=l_symbol(w.e), is_buy_up=is_buy_up, limit=price, size=size,
                   coid=f"sim-{self.n}")
        await asyncio.sleep(SIM_L_SEND_S)
        out["t_ack"] = time.time()
        book = w.lbook.a if is_buy_up else w.lbook.b
        lv = sorted((p, s) for p, s in book.items() if (p <= price + 1e-9 if is_buy_up else p >= price - 1e-9))
        if not is_buy_up:
            lv.reverse()
        filled = cost = 0.0
        for p, s in lv:
            t = min(s, size - filled)
            filled, cost = filled + t, cost + t * p
            if filled >= size - 1e-9:
                break
        await asyncio.sleep(SIM_L_CONFIRM_S)
        return dict(out, status="filled" if filled > 0 else "nofill", filled=round(filled, 4),
                    avg_px=round(cost / filled, 6) if filled else None, t_fill=time.time())

    async def balance(self):
        return dict(free=self.p.sim_bal["lighter"])


class PMSim:
    """Dry mode: the FAK meets the live PM book SIM_PM_SEND_S after sending. Up asks for Up; 1 - Up bids for Down."""

    def __init__(self, probe):
        self.p, self.n = probe, 0

    async def prepare(self, w, cond, toks):
        return None

    async def fak_buy(self, token, price, size):
        self.n += 1
        w = self.p.window_of_token(token)
        out = dict(venue="pm", token=token, limit=price, size=size, t_sign=time.time(), order_id=f"sim-{self.n}")
        await asyncio.sleep(SIM_PM_SEND_S)
        out["t_send"] = out["t_sign"]
        if w is None or not w.pbook.valid():
            return dict(out, t_ack=time.time(), status="nofill", shares=0.0, cost=0.0, reason="book unknown")
        if token == w.up_token:
            lv = sorted((p, s) for p, s in w.pbook.a.items() if p <= price + 1e-9)
        else:
            lv = sorted((round(1 - p, 4), s) for p, s in w.pbook.b.items() if 1 - p <= price + 1e-9)
        sh = cost = 0.0
        for p, s in lv:
            t = min(s, size - sh)
            sh, cost = sh + t, cost + t * p
            if sh >= size - 1e-9:
                break
        await asyncio.sleep(SIM_PM_ACK_S)
        return dict(out, t_ack=time.time(), status="filled" if sh > 0 else "nofill", shares=round(sh, 4), cost=round(cost, 6),
                    t_fill=time.time())

    async def balance(self):
        return dict(free=self.p.sim_bal["pm"])


# ======================= the probe =======================
class Probe(Paper):
    def __init__(self, log, mode="dry", stop_at=None, lighter=None, pm=None, stop_file=STOP_FILE):
        super().__init__(log, stop_at)
        self.mode, self.stop_file = mode, stop_file
        self.ledger = Ledger(mode)
        self.lv = lighter if lighter is not None else (LighterSim(self) if mode == "dry" else None)
        self.pv = pm if pm is not None else (PMSim(self) if mode == "dry" else None)
        self.sim_bal = dict(DRY_BAL)
        self.free = {"lighter": None, "pm": None}  # last balance snapshot minus local spend since
        self.busy = None  # trigger id of the execution in progress (at most one)
        self.halted = None  # reason; set on any ambiguous leg -> nothing new until restart + review
        self.reconcile_failed = None
        self.meta = {}  # window epoch -> dict
        self.settled = {}  # window epoch -> the paper settle record
        self.tasks = set()
        self.counts = collections.Counter()
        self.pm_local_reject = None
        self.pm_rejected = None  # a definitive venue rejection of a hedge order (signature, allowance, protocol) -> halt
        self.leg_order = LEG_ORDER
        self.l_rx = 0.0  # when the Lighter socket last delivered anything
        self.pm_cool = {}  # (window, side) -> no new Polymarket attempt before this time (after a no-fill)
        self.stop_rule_logged = None
        self.rest_client = PMRest()
        self.rest_fetch = self.rest_client.fetch  # tests replace it
        self.rest_pool = None  # threads for the /book polls only, so they never queue behind (or ahead of) an order
        self.rest = dict(ok=0, err=0, bad=0, old=0, ws_ahead=0, ws_dropped=0, rtt=[], lag=[])
        self.persist = {}  # trigger id -> True / False from the +250 ms check (popped at +500 ms)
        self.ages = {}  # trigger id -> book ages at the trigger (consumed at +250 ms)
        self.clock = time.time  # tests replace it with the fake loop's clock
        self.l_symbols_fn = lighter_symbols  # market id -> symbol for the reconcile scope (tests: a fake)
        if isinstance(log, ProbeLog):
            log.hooks.append(self.ledger.apply)
            log.hooks.append(self._capture)
            log.hooks.append(self._on_trigger)

    def _capture(self, kind, kw):
        if kind == "start":
            kw["mode"] = f"probe-{self.mode}"
        elif kind == "paper_settle":
            self.settled[kw["window"]] = kw

    def _on_trigger(self, kind, kw):
        """Each paper `trigger` record (logged inside the unchanged paper.evaluate) schedules the +250 ms check."""
        if kind == "trigger":
            w = self.win.get(kw["window"])
            if w is not None:
                self.ages[kw["id"]] = self.book_ages(w)
                while len(self.ages) > 2000:
                    self.ages.pop(next(iter(self.ages)))
                asyncio.get_running_loop().call_later(PERSIST_MS / 1000, self.persist_check, w, kw["id"], kw["side"])
                if self.leg_order == "pm_first":  # next loop turn: after the trigger record itself is written
                    asyncio.get_running_loop().call_later(0, self.on_trigger, w, dict(kw))

    def window_of_token(self, tok):
        for w in self.win.values():
            if tok in (w.up_token, w.down_token):
                return w
        return None

    def spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    # ---------- per window: venue metadata ----------
    async def pm_meta_and_socket(self, w):
        self.spawn(self.prepare_window(w))
        self.spawn(self.pm_rest_run(w))
        await super().pm_meta_and_socket(w)

    # ---------- Polymarket book: REST snapshots + the socket ----------
    async def pm_rest_run(self, w):
        for _ in range(120):
            if w.up_token or self.stop.is_set():
                break
            await self.sleep(0.5)
        if not w.up_token:
            return
        if self.rest_pool is None:
            self.rest_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2 * PM_REST_CONNS, thread_name_prefix="pmrest")
        await asyncio.gather(*(self.pm_rest_poll(w, i) for i in range(PM_REST_CONNS)))

    async def pm_rest_poll(self, w, slot):
        loop, key = asyncio.get_running_loop(), (w.e, slot)
        await self.sleep(slot * PM_REST_PERIOD_S / PM_REST_CONNS)
        try:
            while not self.stop.is_set() and time.time() < w.end:
                t0 = time.time()
                if t0 >= w.e - 2:
                    try:
                        book, t_send, t_recv = await loop.run_in_executor(self.rest_pool, self.rest_fetch, key, w.up_token)
                        self.on_pm_rest(w, book, t_send, t_recv)
                    except Exception as ex:  # noqa: BLE001  no snapshot -> the book ages -> `pm_unconfirmed` (fail closed)
                        self.rest["err"] += 1
                        if self.rest["err"] % 50 == 1:
                            self.err("pm_rest", ex)
                await self.sleep(max(0.01, PM_REST_PERIOD_S - (time.time() - t0)))
        finally:
            self.rest_client.close(key)

    def on_pm_rest(self, w, book, t_send, t_recv):
        """A /book snapshot of the Up token replaces the book; socket events newer than it are replayed on top (they are
        not in it), through the paper's own parser, which then evaluates the trigger as for any PM update."""
        x = int(book.get("timestamp") or 0) if isinstance(book, dict) else 0
        if not x or book.get("asset_id") not in (None, w.up_token) or not isinstance(book.get("bids"), list) or not isinstance(book.get("asks"), list):
            self.rest["bad"] += 1  # another token's book, no timestamp (cannot be ordered against the socket) or no levels
            return
        self.rest["rtt"].append((t_recv - t_send) * 1000)
        self.rest["lag"].append(t_recv * 1000 - x)
        if x < getattr(w, "rest_x", 0):  # the two connections answered out of order: the book already holds a newer snapshot
            self.rest["old"] += 1
            return
        self.rest["ok"] += 1
        if w.pbook.x > x:
            self.rest["ws_ahead"] += 1
        buf = getattr(w, "ws_buf", None) or ()
        evs = [dict(book, event_type="book", asset_id=w.up_token)] + [e for ts, e in buf if ts > x]
        w.rest_x, w.rest_lag = x, round(t_recv * 1000 - x, 1)
        n = len(self.stats["p_lag"])
        Paper.on_pm(self, w, json.dumps(evs))
        del self.stats["p_lag"][n:]  # health.p_lag_ms stays the socket's own lag; the snapshots' is in balance.pm_rest
        if t_send > getattr(w, "pm_asof", 0.0):
            w.pm_asof = t_send  # the book now holds everything the venue had when we asked

    def on_pm(self, w, raw):
        """Socket events. One older than the last snapshot is already in it and is dropped (a late delta must not undo a
        newer snapshot); the rest are kept WS_BUF_S for replay on top of the next snapshot."""
        ev = json.loads(raw)
        n_in = len(ev) if isinstance(ev, list) else 1
        evs = [e for e in (ev if isinstance(ev, list) else (ev,)) if isinstance(e, dict)]
        rx, keep = getattr(w, "rest_x", 0), []
        buf = getattr(w, "ws_buf", None)
        if buf is None:
            buf = w.ws_buf = collections.deque()
        for e in evs:
            ts = int(e.get("timestamp") or 0) if e.get("event_type") in ("book", "price_change") else 0
            if ts and ts < rx:
                self.rest["ws_dropped"] += 1
                continue
            keep.append(e)
            if ts:
                buf.append((ts, e))
        while buf and buf[0][0] < buf[-1][0] - WS_BUF_S * 1000:
            buf.popleft()
        if keep:
            super().on_pm(w, raw if len(keep) == n_in else json.dumps(keep))

    def on_lighter(self, raw):
        self.l_rx = self.clock()  # any message: the socket is alive (the book itself only speaks when it changes)
        super().on_lighter(raw)

    def l_rx_ms(self):
        return round((self.clock() - self.l_rx) * 1000, 1) if self.l_rx else None

    def pm_asof_ms(self, w):
        """ms since the request time of the newest /book snapshot in the PM book; None if there has been none."""
        a = getattr(w, "pm_asof", 0.0)
        return round((self.clock() - a) * 1000, 1) if a else None

    def pm_confirmed(self, w):
        a = self.pm_asof_ms(w)
        return a is not None and a <= PM_ASOF_MAX_MS

    async def prepare_window(self, w):
        for _ in range(120):
            if w.up_token or self.stop.is_set():
                break
            await self.sleep(0.5)
        if not w.up_token:
            return
        for attempt in range(5):
            try:
                m = dict(symbol=l_symbol(w.e))
                m.update(await self.lv.prepare(w) or {})
                for name, tok in (("up", w.up_token), ("down", w.down_token)):
                    b = await asyncio.to_thread(P.http_json, f"{CLOB}/book?token_id={tok}")
                    m[f"pm_min_{name}"] = float(b.get("min_order_size") or 5)
                    m[f"pm_tick_{name}"] = float(b.get("tick_size") or 0.01)
                    m["cond"], m["neg_risk"] = b.get("market"), b.get("neg_risk")
                g = await asyncio.to_thread(P.http_json, P.GAMMA + f"slug={w.slug}")
                m["pm_v2"] = pm_protocol(next(x for x in g if x.get("slug") == w.slug), (w.up_token, w.down_token))
                if hasattr(self.pv, "set_protocol"):
                    self.pv.set_protocol((w.up_token, w.down_token), m["pm_v2"])
                await self.pv.prepare(w, m["cond"], (w.up_token, w.down_token))
                if hasattr(self.pv, "sign_check"):  # live: build and sign (never send) this window's hedge order
                    ok, err = await self.pv.sign_check(w.up_token)
                    m["pm_sign_check"] = "ok" if ok else str(err)[:200]
                    if not ok and not self.halted:
                        self.halt("pm_sign_reject", window=w.e, error=str(err)[:300],
                                  note="the Polymarket hedge order cannot be built or signed: nothing can trade; nothing was sent")
                if hasattr(self.lv, "sign_check"):  # live: sign (never send) this market's IOC with the real key
                    ok, err = await self.lv.sign_check(w.mid)
                    m["sign_check"] = "ok" if ok else str(err)[:200]
                    if not ok and not self.halted:
                        self.halt("lighter_sign_reject", window=w.e, market_id=w.mid, error=str(err)[:300],
                                  note="the signer rejects this market's order: nothing can trade; nothing was sent")
                self.meta[w.e] = m
                self.log("meta", window=w.e, **m)
                return
            except Exception as ex:  # noqa: BLE001
                self.err("prepare_window", ex)
                await self.sleep(3 + 3 * attempt)

    # ---------- the hook: paper's +500 ms "quote still displayed" ----------
    def check(self, w, tid, side, lpx, t0, ms):
        before = w.nxt[side]
        super().check(w, tid, side, lpx, t0, ms)  # logs `check`, applies the paper cool-down, schedules the paper hedge
        if ms == 500 and w.nxt[side] != before and w.nxt[side] == t0 + L_MATCH_MS / 1000 + COOL_S:
            try:
                self.on_displayed(w, tid, side, lpx)
            except Exception as ex:  # noqa: BLE001
                self.err("on_displayed", ex)

    # ---------- +250 ms persistence ----------
    def pair_edge(self, w, side):
        """1 - pair cost after fees from the current best quotes, the trigger's own formula (paper.evaluate):
        a: buy Up on Lighter at the ask + buy Down on PM at 1 - Up bid;  b: sell Up on Lighter at the bid + buy Up on PM."""
        if not (w.lbook.valid() and w.pbook.valid()):
            return None, {}
        lb, la, lbs, las = w.lbook.best()
        pb, pa, pbs, pas = w.pbook.best()
        if side == "a":
            cost = la + (1 - pb) + fl(la) + self.fpm(w, 1 - pb)
        else:
            cost = (1 - lb) + pa + fl(lb) + self.fpm(w, pa)
        return 1 - cost, dict(lighter_book=[lb, la, lbs, las], pm_book=[pb, pa, pbs, pas])

    def book_ages(self, w):
        """Per venue: age_ms = local now - exchange timestamp of the book's last update; lag_ms = local receive time of
        that update - its exchange timestamp; since_recv_ms = local now - that receive time. None if no timestamp yet."""
        now = self.clock()

        def one(b):
            if not b.x:
                return dict(age_ms=None, lag_ms=None, since_recv_ms=None)
            return dict(age_ms=round(now * 1000 - b.x, 1), lag_ms=round(b.t * 1000 - b.x, 1), since_recv_ms=round((now - b.t) * 1000, 1))

        return dict(pm=dict(one(w.pbook), asof_ms=self.pm_asof_ms(w), snap_lag_ms=getattr(w, "rest_lag", None)), lighter=one(w.lbook))

    @staticmethod
    def stale_reason(ages):
        """'stale_pm' / 'stale_lighter' / None for one ages snapshot; a venue with no exchange timestamp is stale."""
        for venue, lim, why in (("pm", STALE_PM_MS, "stale_pm"), ("lighter", STALE_L_MS, "stale_lighter")):
            a = ages[venue]
            if a["age_ms"] is None or a["age_ms"] > lim or a["lag_ms"] > lim:
                return why
        return None

    def persist_check(self, w, tid, side):
        try:
            edge, books = self.pair_edge(w, side)
            ok = edge is not None and round(edge, 9) >= PERSIST_MIN_EDGE
            a0, a250 = self.ages.pop(tid, None), self.book_ages(w)
            stale = (self.stale_reason(a0) if a0 else "stale_pm") or self.stale_reason(a250)
            enforce = STALE_GUARD == "skip"
            unconf = next((at for at, a in (("trigger", a0), ("at_250", a250))
                           if a is None or a["pm"].get("asof_ms") is None or a["pm"]["asof_ms"] > PM_ASOF_MAX_MS), None)
            if self.leg_order == "pm_first":  # the decision was taken at the trigger; this is the measurement only
                self.log("persist", id=tid, window=w.e, side=side, at_ms=PERSIST_MS, edge=None if edge is None else round(edge, 5), ok=ok,
                         stale=stale, stale_guard=STALE_GUARD, pm_confirmed=not unconf, decides=False, ages=dict(trigger=a0, at_250=a250), **books)
                return
            self.persist[tid] = ok and not (stale and enforce) and not unconf
            while len(self.persist) > 2000:  # triggers whose +500 check never ran (window end, stop)
                self.persist.pop(next(iter(self.persist)))
            e = None if edge is None else round(edge, 5)
            self.log("persist", id=tid, window=w.e, side=side, at_ms=PERSIST_MS, edge=e, ok=ok, stale=stale,
                     stale_guard=STALE_GUARD, pm_confirmed=not unconf, ages=dict(trigger=a0, at_250=a250), **books)
            if stale and enforce:
                at = "trigger" if a0 is None or self.stale_reason(a0) else "at_250"
                self.skip(tid, w, side, stale, at=at, ages=dict(trigger=a0, at_250=a250),
                          limits_ms=dict(pm=STALE_PM_MS, lighter=STALE_L_MS))
            elif unconf:  # the edge was computed on a PM book no recent snapshot stands behind: not a trade
                self.skip(tid, w, side, "pm_unconfirmed", at=unconf, limit_ms=PM_ASOF_MAX_MS,
                          asof_ms=dict(trigger=a0 and a0["pm"].get("asof_ms"), at_250=a250["pm"].get("asof_ms")))
            elif not ok:
                self.skip(tid, w, side, "not_persistent", at_ms=PERSIST_MS, edge=e, min_edge=PERSIST_MIN_EDGE)
        except Exception as ex:  # noqa: BLE001
            self.persist[tid] = False
            self.err("persist_check", ex)

    def skip(self, tid, w, side, reason, **kw):
        self.counts[reason] += 1
        self.log("skip", id=tid, window=w.e, side=side, reason=reason, mode=self.mode, **kw)

    def gate(self):
        if self.halted:
            return "halted"
        if self.stop.is_set():  # shutting down: a pair started now could be cut off between its legs
            return "stopping"
        if self.reconcile_failed:
            return "reconcile_fail"
        if self.stop_file.exists():
            return "kill_switch"
        if self.ledger.realised_today() <= -DAILY_LOSS_CAP_USD:
            return "loss_cap"
        if self.leg_order == "pm_first":
            sr = self.ledger.stop_rule()
            if sr:
                if self.stop_rule_logged != sr:
                    self.stop_rule_logged = sr
                    self.log("stop_rule", reason=sr, mode=self.mode, **self.ledger.test,
                             note="the test's own stop rule: nothing new is opened; this does not clear on a restart")
                return "stop_rule"
            if self.ledger.held_today() >= MAX_HELD_USD_PER_DAY:
                return "held_cap"
        if self.busy:
            return "busy"
        return None

    def hedge_quote(self, w, side):
        """(token, best ask) of the complementary Polymarket token: side a buys Down (ask = 1 - Up bid), b buys Up."""
        if not w.pbook.valid():
            return None, None
        pb, pa, _, _ = w.pbook.best()
        return (w.down_token, round(1 - pb, 4)) if side == "a" else (w.up_token, pa)

    def on_displayed(self, w, tid, side, lpx):
        if self.leg_order == "pm_first":
            return  # the paper's +500 ms moment plays no part: the trade, if any, started at the trigger
        persistent = self.persist.pop(tid, None)
        if persistent is False:
            return  # already skipped (`stale_*` or `not_persistent`) at +250 ms
        g = self.gate()
        if g:
            if g == "loss_cap" and self.counts["loss_cap"] == 0:
                self.log("loss_cap", realised_today=round(self.ledger.realised_today(), 4), cap=DAILY_LOSS_CAP_USD)
            return self.skip(tid, w, side, g)
        if persistent is None:  # fail closed: no +250 ms verdict for this trigger
            return self.skip(tid, w, side, "persist_unchecked")
        m = self.meta.get(w.e)
        if not m or "pm_v2" not in m:
            return self.skip(tid, w, side, "meta_not_ready")
        if not self.pm_confirmed(w):
            return self.skip(tid, w, side, "pm_unconfirmed", at="send", limit_ms=PM_ASOF_MAX_MS, asof_ms=self.pm_asof_ms(w))
        ok, lp, ls = self.lquote_there(w, side, lpx)
        tok, ask = self.hedge_quote(w, side)
        if not ok or ask is None:
            return self.skip(tid, w, side, "quote_gone" if not ok else "pm_book_unknown")
        pm_min = m["pm_min_down" if side == "a" else "pm_min_up"]
        q, info, why = size_and_check(side, lpx, ls, ask, self.fpm_rate(w), m.get("l_min", 5.0), pm_min,
                                      self.ledger.open_cost("lighter"), self.ledger.open_cost("pm"), self.free["lighter"], self.free["pm"])
        if why:
            return self.skip(tid, w, side, why, **info)
        self.busy = tid
        self.counts["exec"] += 1
        self.spawn(self.execute(w, tid, side, lpx, q, tok, info))

    def fpm_rate(self, w):
        return w.pm_rate if w.pm_rate is not None else 0.05

    # ---------- pm_first: Polymarket at the trigger, then Lighter ----------
    def on_trigger(self, w, t):
        """Runs right after the paper's trigger record. Decides at once; every refusal is a `skip`."""
        try:
            self._on_trigger_pm_first(w, t)
        except Exception as ex:  # noqa: BLE001
            self.err("on_trigger", ex)

    def _on_trigger_pm_first(self, w, t):
        tid, side, lpx = t["id"], t["side"], t["lighter_px"]
        g = self.gate()
        if g:
            if g == "loss_cap" and self.counts["loss_cap"] == 0:
                self.log("loss_cap", realised_today=round(self.ledger.realised_today(), 4), cap=DAILY_LOSS_CAP_USD)
            return self.skip(tid, w, side, g)
        m = self.meta.get(w.e)
        if not m or "pm_v2" not in m:
            return self.skip(tid, w, side, "meta_not_ready")
        if not self.pm_confirmed(w):
            return self.skip(tid, w, side, "pm_unconfirmed", at="trigger", limit_ms=PM_ASOF_MAX_MS, asof_ms=self.pm_asof_ms(w))
        if not getattr(self.pv, "healthy", True):
            return self.skip(tid, w, side, "pm_http_down")
        lrx = self.l_rx_ms()
        if lrx is None or lrx > L_SILENT_MAX_MS:  # a stalled Lighter socket: the quote we would hedge on may be long gone
            return self.skip(tid, w, side, "lighter_silent", l_rx_ms=lrx, limit_ms=L_SILENT_MAX_MS)
        if self.clock() < self.pm_cool.get((w.e, side), 0.0):
            return self.skip(tid, w, side, "pm_cooldown")
        tok = w.down_token if side == "a" else w.up_token
        px = round(float(t["pm_px"]), 4)  # the book's own price (already on the market's tick, which is finer than 1c near 0 and 1)
        pm_min = m["pm_min_down" if side == "a" else "pm_min_up"]
        q, info, why = size_pm_first(side, lpx, t["lighter_size"], px, t["pm_size"], self.fpm_rate(w), m.get("l_min", 5.0), pm_min,
                                     self.ledger.open_cost("lighter"), self.ledger.open_cost("pm"), self.free["lighter"], self.free["pm"])
        if why:
            return self.skip(tid, w, side, why, **info)
        self.busy = tid
        self.counts["exec"] += 1
        self.spawn(self.execute_pm_first(w, tid, side, lpx, q, tok, px, info, self.clock()))

    async def execute_pm_first(self, w, tid, side, lpx, q, tok, px, info, t_trig):
        try:
            await self._execute_pm_first(w, tid, side, lpx, q, tok, px, info, t_trig)
        except Exception as ex:  # noqa: BLE001  an exception mid-pair: legs unknown -> stop opening
            self.err("execute", ex, traceback.format_exc()[-800:])
            self.halt("execute_crash", id=tid)
        finally:
            if not self.halted:
                self.busy = None

    async def _execute_pm_first(self, w, tid, side, lpx, q, tok, px, info, t_trig):
        base = dict(id=tid, window=w.e, side=side, mode=self.mode)
        rate = self.fpm_rate(w)
        asof = self.pm_asof_ms(w)
        r = await self.pv.fak_buy(tok, px, float(q))
        self.log("pm_order", **base, leg="first", attempt=0, ask=px, pm_asof_ms=asof, l_rx_ms=self.l_rx_ms(), sizing=info,
                 since_trigger_ms=round((r["t_send"] - t_trig) * 1000, 1) if r.get("t_send") else None,
                 **{k: v for k, v in r.items() if k != "venue"})
        filled = r["status"] == "filled" and r.get("shares", 0) > 0
        if r["status"] in ("filled", "nofill"):
            loop = asyncio.get_running_loop()
            for s_ in MARK_S:
                loop.call_later(s_, self.mark, w, tid, side, tok, px, filled, s_)
        if r["status"] == "ambiguous":
            return self.halt("pm_ambiguous", **base, hedged=0.0, note="the first leg may or may not exist: check the Polymarket account")
        if r["status"] == "rejected":  # nothing is open: the Lighter leg was never sent
            return self.halt("pm_local_reject" if r.get("local") else "pm_rejected", **base, error=str(r.get("reason"))[:300],
                             note="the Polymarket order was refused (not a lost race); nothing is open; fix, then restart")
        if not filled:
            self.pm_cool[(w.e, side)] = self.clock() + PM_NOFILL_COOL_S
            while len(self.pm_cool) > 64:
                self.pm_cool.pop(next(iter(self.pm_cool)))
            return
        sh, c = float(r["shares"]), float(r["cost"])
        reported = c
        if r.get("cost_est"):  # some of the fill's trades could not be read: their cost may be missing. The order cannot
            c = max(c, min(sh, float(q)) * px)  # have cost more than size x limit, so price the leg there: the Lighter limit stays
            # on the safe side and the ledger's cost is not too low. An overstatement is NOT corrected later: the realised
            # P&L of this leg stays understated by at most min(sh, q) x px minus the true cost (the loss cap trips earlier)
        hp = c / sh
        fee = sh * rate * hp * (1 - hp)
        self.spend("pm", c + fee)
        self.log("pm_fill", **base, leg="first", attempt=0, token=tok, market_id=w.mid, shares=sh, cost=round(c, 6), px=round(hp, 6),
                 fee_usd=round(fee, 6), fee_rate=rate, order_id=r.get("order_id"), t_send=r.get("t_send"), t_ack=r.get("t_ack"),
                 cost_est=bool(r.get("cost_est")), cost_reported=round(reported, 6))
        if self.mode == "live" and r.get("order_id"):
            self.spawn(self.log_fees(base, r["order_id"]))
        # ---- Lighter: lock the pair at any price that still locks >= MIN_LOCK, within what the limits were checked on
        l_min = self.meta[w.e].get("l_min", 5.0)
        lim = lighter_limit(side, lpx, hp + fee / sh)
        chk = info.get("lighter_limit")
        if lim is not None and chk is not None:  # a better Polymarket price would loosen the limit: keep the checked one
            lim = min(lim, chk) if side == "a" else max(lim, chk)
        hq = min(sh, float(q))  # Polymarket can fill more shares than ordered at a better price; the leg cost, open cost and
        excess = round(sh - hq, 4)  # balance were checked on q, so the Lighter hedge stops at q and the excess is held
        lf = lcost = 0.0
        attempts, t0, why = 0, time.time(), None
        while lim is not None:
            need = round(hq - lf, 4)
            if need < l_min or attempts >= 1 + L_HEDGE_RETRIES or (attempts and time.time() - t0 > L_HEDGE_WINDOW_S):
                break
            self.log("l_intent", **base, purpose="hedge", attempt=attempts, size=need, limit=lim, market_id=w.mid, symbol=l_symbol(w.e),
                     note="written before the Lighter IOC is sent; the l_order with the same id and attempt is its outcome")
            lr = await self.lv.ioc(w, side == "a", lim, need)
            attempts += 1
            self.log("l_order", **base, purpose="hedge", attempt=attempts - 1, trigger_px=lpx, **{k: v for k, v in lr.items() if k != "venue"})
            if lr["status"] == "ambiguous":
                return self.halt("lighter_ambiguous", **base, coid=lr.get("coid"), pm_shares=sh, lighter_filled=lf,
                                 note="the Polymarket leg is open; the Lighter hedge may or may not exist: check both accounts")
            f = float(lr.get("filled") or 0.0)
            if f > 0:
                fpx = float(lr.get("avg_px") or lim)
                lf, lcost = lf + f, lcost + f * fpx
                self.spend("lighter", f * lighter_unit_cost(side, fpx))
                self.log("l_fill", **base, symbol=l_symbol(w.e), market_id=w.mid, qty=f, px=fpx, fee_usd_model=round(fl(fpx) * f, 6),
                         coid=lr.get("coid"), t_send=lr.get("t_send"), t_ack=lr.get("t_ack"), t_fill=lr.get("t_fill"), exch=lr.get("exch"))
                if self.mode == "live" and lr.get("coid"):
                    self.spawn(self.lighter_fee_true_up(base, w.mid, lr["coid"], fl(fpx) * f, "hedge"))
            if lr["status"] == "rejected":
                why = "lighter_local_reject" if lr.get("local") else "lighter_rejected"
                self.lighter_reject = str(lr.get("reason"))[:300]
                break
            if round(hq - lf, 4) >= l_min:
                await asyncio.sleep(L_HEDGE_PAUSE_S)  # the quote may come back inside the limit
        pq = min(lf, sh)
        if pq > 0:
            lavg = lcost / lf
            locked = ((1 - lavg - hp) if side == "a" else (lavg - hp)) * pq - fl(lavg) * pq - fee * pq / sh
            self.log("pair", **base, leg_order="pm_first", qty=pq, lighter_px=round(lavg, 6), pm_px=round(hp, 6), lighter_fee_usd=round(fl(lavg) * pq, 6),
                     pm_fee_usd=round(fee * pq / sh, 6), attempts=attempts, lighter_limit=lim, pnl_usd=round(locked, 6),
                     realised_usd=round(locked, 6), pnl_per_share=round(locked / pq, 6), over_hedge=round(max(0.0, lf - sh), 4))
        rem = round(hq - lf, 4)
        if rem > 1e-9:
            self.log("unhedged", **base, venue="pm", token=tok, qty=rem, unwound=0.0, residual_held=rem, loss_usd=0.0,
                     held_cost_usd=round(rem * (hp + fee / sh), 6), lighter_limit=lim, lighter_attempts=attempts,
                     why_residual=why or ("below Lighter minimum" if rem < l_min else "Lighter quote gone inside the limit"),
                     note="the Polymarket shares are held to settlement (no sell path); counted against MAX_HELD_USD_PER_DAY")
        if excess > 1e-9:  # shares beyond the checked clip: held, counted against the held cap, not a hedge miss
            self.log("unhedged", **base, venue="pm", token=tok, qty=excess, unwound=0.0, residual_held=excess, loss_usd=0.0,
                     held_cost_usd=round(excess * (hp + fee / sh), 6), excess=True, checked_qty=float(q), pm_shares=sh,
                     why_residual="Polymarket filled more shares than ordered (better price); the hedge stops at the checked size",
                     note="held to settlement; counted against MAX_HELD_USD_PER_DAY, not against the unhedged-share rule")
        if why and not self.halted:  # a Lighter order refused outright would be refused again
            self.halt(why, **base, error=getattr(self, "lighter_reject", None), note="the Polymarket leg is open and logged; fix, then restart")

    def mark(self, w, tid, side, tok, px, filled, at_s):
        """Both books some seconds after a Polymarket attempt: what the leg alone was worth, filled or not."""
        try:
            if self.clock() >= w.end or not w.pbook.valid():
                return
            pb, pa, _, _ = w.pbook.best()
            tb, ta = (round(1 - pa, 4), round(1 - pb, 4)) if tok == w.down_token else (pb, pa)  # the bought token's bid / ask
            lb, la = w.lbook.best()[:2] if w.lbook.valid() else (None, None)
            self.log("mark", id=tid, window=w.e, side=side, mode=self.mode, at_s=at_s, filled=filled, px=px, token_bid=tb, token_ask=ta,
                     vs_mid_c=round(100 * ((tb + ta) / 2 - px), 2), lighter_book=[lb, la], pm_asof_ms=self.pm_asof_ms(w))
        except Exception as ex:  # noqa: BLE001
            self.err("mark", ex)

    # ---------- execution ----------
    def halt(self, reason, **kw):
        self.halted = reason
        kw.setdefault("mode", self.mode)
        try:  # a halt must outlive the process (an automatic restart would otherwise trade on): it sets the kill switch
            self.stop_file.parent.mkdir(parents=True, exist_ok=True)
            self.stop_file.touch()
            kw["kill_switch_set"] = str(self.stop_file)
        except OSError as ex:
            kw["kill_switch_set"] = f"FAILED: {ex!r}"[:200]
        self.log("halt", reason=reason, **kw)

    async def execute(self, w, tid, side, lpx, q, tok, info):
        try:
            await self._execute(w, tid, side, lpx, q, tok, info)
        except Exception as ex:  # noqa: BLE001  an exception mid-pair: legs unknown -> stop opening
            self.err("execute", ex, traceback.format_exc()[-800:])
            self.halt("execute_crash", id=tid)
        finally:
            if not self.halted:
                self.busy = None

    async def _execute(self, w, tid, side, lpx, q, tok, info):
        base = dict(id=tid, window=w.e, side=side, mode=self.mode)
        r = await self.lv.ioc(w, side == "a", lpx, q)
        self.log("l_order", **base, **{k: v for k, v in r.items() if k != "venue"}, sizing=info)
        if r["status"] == "ambiguous":
            return self.halt("lighter_ambiguous", **base, coid=r.get("coid"))
        if r["status"] == "rejected" and r.get("local"):  # deterministic: every later trigger would fail the same way
            return self.halt("lighter_local_reject", **base, error=r.get("reason"), note="nothing reached the exchange; fix, then restart")
        f = float(r.get("filled") or 0.0)
        if f <= 0:
            return
        lfill = float(r.get("avg_px") or lpx)
        lfee = fl(lfill) * f
        self.spend("lighter", f * lighter_unit_cost(side, lfill))
        self.log("l_fill", **base, symbol=l_symbol(w.e), market_id=w.mid, qty=f, px=lfill, fee_usd_model=round(lfee, 6), coid=r.get("coid"),
                 t_send=r.get("t_send"), t_ack=r.get("t_ack"), t_fill=r.get("t_fill"), exch=r.get("exch"))
        if self.mode == "live" and r.get("coid"):
            self.spawn(self.lighter_fee_true_up(base, w.mid, r["coid"], lfee, "entry"))
        hedged, pm_cost, pm_fee, attempts, ambiguous = await self.hedge_pm(w, tid, side, tok, f, base)
        if ambiguous:
            return self.halt("pm_ambiguous", **base, hedged=hedged)
        pq = min(hedged, f)
        if pq > 0:
            hp = pm_cost / hedged
            locked = (1 - lfill - hp if side == "a" else lfill - hp) * pq - fl(lfill) * pq - pm_fee * pq / hedged
            self.log("pair", **base, qty=pq, lighter_px=lfill, pm_px=round(hp, 6), lighter_fee_usd=round(fl(lfill) * pq, 6),
                     pm_fee_usd=round(pm_fee * pq / hedged, 6), attempts=attempts, pnl_usd=round(locked, 6), realised_usd=round(locked, 6),
                     pnl_per_share=round(locked / pq, 6), over_hedge=round(max(0.0, hedged - f), 4))
        rem = round(f - hedged, 4)
        if rem > 1e-9:
            await self.unwind(w, tid, side, lfill, rem, base)
        if self.pm_local_reject and not self.halted:
            self.halt("pm_local_reject", **base, error=self.pm_local_reject, note="Polymarket order failed before sending; fix, then restart")
        if self.pm_rejected and not self.halted:
            self.halt("pm_rejected", **base, error=self.pm_rejected,
                      note="Polymarket refused the hedge order (not a lost race): the next hedge would be refused too; fix, then restart")

    def spend(self, venue, usd):
        if self.mode == "dry":
            self.sim_bal[venue] -= usd
        if self.free[venue] is not None:
            self.free[venue] -= usd

    async def hedge_pm(self, w, tid, side, tok, f, base):
        hedged = cost = fee = 0.0
        m = self.meta[w.e]
        pm_min = m["pm_min_down" if side == "a" else "pm_min_up"]
        rate = self.fpm_rate(w)
        t_first = time.time()
        for attempt in range(1 + HEDGE_RETRIES):
            if attempt and time.time() - t_first > HEDGE_RETRY_WINDOW_S:
                break
            _, ask = self.hedge_quote(w, side)
            need = math.floor(f - hedged + 1e-9)  # whole shares: PM BUY amounts stay at <= 2 decimals
            if ask is None:
                self.log("pm_order", **base, attempt=attempt, status="skipped", reason="pm book unknown")
                await asyncio.sleep(0.1)
                continue
            px = pm_worst(ask)
            if need < pm_min or need * px < PM_MIN_MARKETABLE_USD:
                self.log("pm_order", **base, attempt=attempt, status="skipped", reason="remainder below PM minimum", need=need, limit=px)
                break
            r = await self.pv.fak_buy(tok, px, float(need))
            self.log("pm_order", **base, attempt=attempt, ask=ask, pm_asof_ms=self.pm_asof_ms(w), **{k: v for k, v in r.items() if k != "venue"})
            if r["status"] == "ambiguous":
                return hedged, cost, fee, attempt + 1, True
            if r["status"] == "rejected":  # no retry: the same order fails the same way; unwind what is unhedged, then halt
                if r.get("local"):
                    self.pm_local_reject = r.get("reason")
                else:  # a definitive 4xx that is not "nothing to match": signature, allowance, protocol, closed-only
                    self.pm_rejected = str(r.get("reason"))[:300]
                break
            if r["status"] == "filled" and r["shares"] > 0:
                sh, c = float(r["shares"]), float(r["cost"])
                fu = sh * rate * (c / sh) * (1 - c / sh)
                hedged, cost, fee = hedged + sh, cost + c, fee + fu
                self.spend("pm", c + fu)
                self.log("pm_fill", **base, attempt=attempt, token=tok, shares=sh, cost=round(c, 6), px=round(c / sh, 6),
                         fee_usd=round(fu, 6), fee_rate=rate, order_id=r.get("order_id"), t_send=r.get("t_send"), t_ack=r.get("t_ack"))
                if self.mode == "live" and r.get("order_id"):
                    self.spawn(self.log_fees(base, r["order_id"]))
            if hedged >= f - 1e-6 or math.floor(f - hedged + 1e-9) < 1:
                return hedged, cost, fee, attempt + 1, False
        return hedged, cost, fee, attempt + 1, False

    async def lighter_fee_true_up(self, base, mid, coid, model_usd, purpose):
        """P&L carries the model Lighter fee when the fill happens (no venue call on the hot path); 5-35 s later the fee
        Lighter charged is read from the order's trades and an `l_fee` record books the difference as realised:
        realised_usd = model - charged. Both fees are logged. Not found or implausible -> the model stays (logged)."""
        tried = 0.0
        for wait in L_FEE_LOOKUP_S:
            await asyncio.sleep(max(0.0, wait - tried))
            tried = wait
            try:
                trades = await self.lv.fee_charged(mid, coid)
            except Exception as ex:  # noqa: BLE001
                self.err("l_fee", ex)
                continue
            charged, detail = lighter_fee_charged(trades, coid)
            if charged is None:
                continue
            ok = charged <= L_FEE_PLAUSIBLE_X * model_usd + 0.01
            delta = round(model_usd - charged, 8) if ok else 0.0
            self.log("l_fee", **base, purpose=purpose, coid=coid, market_id=mid, fee_model_usd=round(model_usd, 8), fee_charged_usd=charged,
                     applied=ok, realised_usd=delta, trades=detail,
                     note=None if ok else "charged fee implausible vs model (unit?): not applied, P&L keeps the model")
            return
        self.log("l_fee", **base, purpose=purpose, coid=coid, market_id=mid, fee_model_usd=round(model_usd, 8), fee_charged_usd=None,
                 applied=False, realised_usd=0.0, note="order's trades not found; P&L keeps the model fee")

    async def log_fees(self, base, oid):
        await asyncio.sleep(5)
        try:
            self.log("fees", **base, venue="pm", order_id=oid, trades=await self.pv.fee_charged(oid))
        except Exception as ex:  # noqa: BLE001
            self.err("fees", ex)

    async def unwind(self, w, tid, side, lfill, rem, base):
        m = self.meta[w.e]
        lmin = m.get("l_min", 5.0)
        done = 0.0
        realised = 0.0
        if rem >= lmin and w.lbook.valid():
            lb, la, _, _ = w.lbook.best()
            # side a holds Up -> sell Up; side b holds Down (short Up) -> buy Up back
            px = round(max(0.01, lb - UNWIND_SLIP), 2) if side == "a" else round(min(0.99, la + UNWIND_SLIP), 2)
            r = await self.lv.ioc(w, side == "b", px, rem)
            self.log("l_order", **base, purpose="unwind", **{k: v for k, v in r.items() if k != "venue"})
            if r["status"] == "ambiguous":
                return self.halt("lighter_unwind_ambiguous", **base, coid=r.get("coid"))
            if r["status"] == "rejected" and r.get("local"):
                self.log("unhedged", **base, qty=rem, unwound=0.0, residual_held=rem, loss_usd=0.0, why_residual="unwind rejected locally",
                         note="residual is held to settlement")
                return self.halt("lighter_local_reject", **base, purpose="unwind", error=r.get("reason"))
            done = float(r.get("filled") or 0.0)
            if done > 0:
                upx = float(r.get("avg_px") or px)
                realised = ((upx - lfill) if side == "a" else (lfill - upx)) * done - (fl(lfill) + fl(upx)) * done
                # proceeds: side a sells Up at upx; side b buys Up back at upx = sells Down at 1 - upx (collateral released)
                self.spend("lighter", -(((upx if side == "a" else 1 - upx) - fl(upx)) * done))
                self.log("unwind", **base, qty=done, px=upx, entry_px=lfill, realised_usd=round(realised, 6), coid=r.get("coid"),
                         fee_usd_model=round(fl(upx) * done, 6))
                if self.mode == "live" and r.get("coid"):
                    self.spawn(self.lighter_fee_true_up(base, w.mid, r["coid"], fl(upx) * done, "unwind"))
        residual = round(rem - done, 4)
        self.log("unhedged", **base, qty=rem, unwound=done, residual_held=residual, loss_usd=round(-realised, 6),
                 note="residual is held to settlement" if residual > 0 else None,
                 why_residual=("below Lighter minimum" if rem < lmin else "unwind short") if residual > 0 else None)

    # ---------- settlement ----------
    async def settle(self, w):
        await super().settle(w)  # the paper's settle: waits for both outcomes, logs `settle`
        rec = self.settled.pop(w.e, None) or {}
        try:
            await self.probe_settle(w, rec)
        except Exception as ex:  # noqa: BLE001
            self.err("probe_settle", ex)

    async def probe_settle(self, w, rec):
        legs = self.ledger.win.get(w.e)
        if legs and w.e in self.ledger.pending_windows():
            # a Lighter order of this window has no known outcome: settling now would book the legs this process knows,
            # and a later --mode resolve would add a Lighter fill after the window was closed (lost from the P&L). The
            # legs stay open; settle_stale settles the window after the resolve and a restart.
            self.log("settle_deferred", window=w.e, mode=self.mode, pm_winner=rec.get("pm_winner"), lighter_outcome=rec.get("lighter_outcome"),
                     note="a Lighter hedge order of this window has no known outcome: resolve it (--mode resolve), then restart")
            return
        if legs:
            pm_w = rec.get("pm_winner")
            lo = (rec.get("lighter_outcome") or [None])[0]
            l_up = {"2": True, "1": False}.get(str(lo)) if lo is not None else None
            pm_up = {"UP": True, "DOWN": False}.get(pm_w)
            if l_up is None or pm_up is None:
                self.log("settle_unknown", window=w.e, mode=self.mode, pm_winner=pm_w, lighter_outcome=rec.get("lighter_outcome"),
                         note="legs stay open in the ledger (their cost stays reserved); check both venues by hand")
            else:
                pay = cost = 0.0
                redeem = []
                for s, (q, c) in legs["l"].items():
                    pay += q * (1.0 if (s == "a") == l_up else 0.0)
                    cost += c
                for tok, (sh, c, s) in legs["pm"].items():
                    won = (tok == w.up_token) == pm_up
                    pay += sh * (1.0 if won else 0.0)
                    cost += c
                    if won and sh > 0:
                        redeem.append(dict(token=tok, shares=sh, slug=w.slug))
                cost += legs.get("ladj", 0.0)  # Lighter fee charged above (+) or below (-) the model, already realised
                actual = pay - cost
                settle_realised = actual - legs["locked"]
                self.log("probe_settle", window=w.e, mode=self.mode, pm_winner=pm_w, lighter_up=l_up, venues_agree=l_up == pm_up,
                         payout_usd=round(pay, 6), cost_usd=round(cost, 6), pnl_usd=round(actual, 6), locked_usd=round(legs["locked"], 6),
                         realised_usd=round(settle_realised, 6))
                lpay = sum(q * (1.0 if (s == "a") == l_up else 0.0) for s, (q, _) in legs["l"].items())
                if self.mode == "dry":
                    self.sim_bal["lighter"] += lpay
                if redeem:
                    self.log("redeem_due", window=w.e, mode=self.mode, winners=redeem, usd=round(sum(r["shares"] for r in redeem), 4),
                             note="Polymarket winners are not auto-redeemed: claim in the Polymarket UI")
                if self.mode == "live":
                    self.spawn(self.confirm_lighter_settled(w, lpay))
        if self.mode == "live":
            self.spawn(self.redeem_sweep(w))

    async def confirm_lighter_settled(self, w, lpay):
        sym = l_symbol(w.e)
        for _ in range(20):
            try:
                b = await self.lv.balance()
                if abs(b["positions"].get(w.mid, 0.0)) < 1e-9:
                    return self.log("lighter_settled", window=w.e, symbol=sym, position_gone=True, expected_payout=round(lpay, 6),
                                    free=b["free"], collateral=b["collateral"])
            except Exception as ex:  # noqa: BLE001
                self.err("lighter_settled", ex)
            await self.sleep(30)
        self.log("lighter_settled", window=w.e, symbol=sym, position_gone=False, expected_payout=round(lpay, 6),
                 note="position still on the account 10 min after the paper settle")

    async def redeem_sweep(self, w):
        """Every window: all redeemable winners still on the Polymarket account (claim them in the UI)."""
        try:
            pos = await self.pv.positions()
            due = [dict(token=p["token"], shares=p["size"], value=p["value"], title=p.get("title"), slug=p.get("slug"))
                   for p in pos if p.get("redeemable") and float(p.get("value") or 0) > 0]
            if due:
                self.log("redeem_due", window=w.e, mode=self.mode, sweep=True, winners=due, usd=round(sum(float(d["value"] or 0) for d in due), 4),
                         note="claim in the Polymarket UI")
        except Exception as ex:  # noqa: BLE001
            self.err("redeem_sweep", ex)

    async def settle_stale(self):
        """Ledger windows that ended while the probe was down (or whose paper settle gave up): settle from Gamma and
        Lighter's REST outcome, every 5 min, so their open cost does not stay reserved forever."""
        while not self.stop.is_set():
            pend = self.ledger.pending_windows()
            for e in [e for e in list(self.ledger.win) if e + 900 + 600 < time.time() and e not in self.win and e not in pend]:
                try:
                    rec, w = await asyncio.to_thread(stale_outcome, e, self.ledger.win[e].get("mid"))
                    if rec:
                        self.log("stale_settle", window=e, mode=self.mode, **rec)
                        await self.probe_settle(w, rec)
                except Exception as ex:  # noqa: BLE001
                    self.err("settle_stale", ex)
            await self.sleep(300)

    # ---------- balances ----------
    async def balances(self):
        while not self.stop.is_set():
            try:
                lb, pb = await self.lv.balance(), await self.pv.balance()
                if not self.busy:  # a snapshot mid-pair would double-count the pair's spend
                    self.free = {"lighter": lb["free"], "pm": pb["free"]}
                self.log("balance", mode=self.mode, lighter=lb.get("free"), lighter_collateral=lb.get("collateral"), pm=pb.get("free"),
                         lighter_positions=lb.get("positions"),
                         open_cost_lighter=round(self.ledger.open_cost("lighter"), 4), open_cost_pm=round(self.ledger.open_cost("pm"), 4),
                         realised_today=round(self.ledger.realised_today(), 4), busy=self.busy, halted=self.halted,
                         reconcile_failed=bool(self.reconcile_failed), kill_switch=self.stop_file.exists(), skips=dict(self.counts),
                         pm_rest=self.rest_stats())
            except Exception as ex:  # noqa: BLE001
                self.err("balances", ex)
            await self.sleep(BALANCE_EVERY_S)

    def rest_stats(self):
        """/book snapshots since the last call: counts, round trip and (receive time - venue timestamp), p10/p50/p90 ms."""
        r = self.rest

        def pct(v):
            v = sorted(v)
            return [round(v[int(len(v) * q)], 1) for q in (0.1, 0.5, 0.9)] if v else None

        out = dict(ok=r["ok"], err=r["err"], bad=r["bad"], old=r["old"], ws_ahead=r["ws_ahead"], ws_dropped=r["ws_dropped"],
                   rtt_ms=pct(r["rtt"]), lag_ms=pct(r["lag"]))
        self.rest = dict(ok=0, err=0, bad=0, old=0, ws_ahead=0, ws_dropped=0, rtt=[], lag=[])
        return out

    # ---------- start / stop ----------
    def record_unrecorded_held(self):
        for e, sh, cost in self.ledger.unrecorded_held():
            self.log("unhedged", window=e, mode=self.mode, venue="pm", qty=sh, unwound=0.0, residual_held=sh, loss_usd=0.0, held_cost_usd=cost,
                     why_residual="found at start: the process stopped between the Polymarket fill and the end of the hedge",
                     note="held to settlement; counted against MAX_HELD_USD_PER_DAY and the unhedged-share rule")

    async def start_checks(self):
        """At start: unknown Lighter orders, held gaps, the live reconcile (or the dry balances)."""
        pending = self.ledger.unresolved_intents()
        self.record_unrecorded_held()  # windows with an order of unknown outcome are left out (their gap may be a Lighter fill)
        if self.mode == "live":
            try:
                await self.startup_reconcile()
            except Exception as ex:  # noqa: BLE001
                self.err("reconcile", ex)
                self.reconcile_failed = [f"reconcile could not run: {ex!r}"[:300]]
                self.log("reconcile_fail", problems=self.reconcile_failed)
        else:
            self.free = dict(self.sim_bal)
        if pending:
            msg = [f"Lighter hedge order with no known outcome: id {x['id']} attempt {x['attempt']} ({x['symbol']}, {x['size']} at "
                   f"{x['limit']}); check its trades on Lighter, then --mode resolve" for x in pending]
            self.reconcile_failed = list(self.reconcile_failed or []) + msg
            self.log("reconcile_fail", problems=msg, pending=pending,
                     note="refusing to trade: a stop or an ambiguous answer left these Lighter orders unknown. Resolve each "
                          "with --mode resolve --id ID --attempt N --filled Q [--px P] (docs/probe.md), then restart")

    async def startup_reconcile(self):
        lb = await self.lv.balance()
        lo = await self.lv.open_orders()
        pp = await self.pv.positions()
        po = await self.pv.open_orders()
        unknown = [m for m in lb["positions"] if not isinstance(m, str) and m not in self.ledger.mids]
        syms = await asyncio.to_thread(self.l_symbols_fn, unknown) if unknown else {}
        problems, warns = reconcile(self.ledger, lb["positions"], lo, pp, po, l_symbols=syms)
        warns += list(getattr(self.pv, "positions_notes", None) or ())
        self.log("reconcile", ok=not problems, problems=problems, warnings=warns, lighter_positions=lb["positions"],
                 pm_positions=len(pp), expected=self.ledger.expected())
        if problems:
            self.reconcile_failed = problems
            self.log("reconcile_fail", problems=problems, note="refusing to trade; fix the accounts by hand, then restart")

    async def run(self):
        pidf = Path(self.log.root) / PID_FILE
        try:
            pidf.write_text(str(os.getpid()))
        except OSError as ex:
            self.err("pid_file", ex)
        try:
            await self._run()
        finally:
            try:
                if pidf.read_text().strip() == str(os.getpid()):
                    pidf.unlink()
            except OSError:
                pass

    async def _run(self):
        self.ledger.replay(self.log.root)
        self.log("probe_start", mode=self.mode, realised_today=round(self.ledger.realised_today(), 4),
                 open_cost_lighter=round(self.ledger.open_cost("lighter"), 4), open_cost_pm=round(self.ledger.open_cost("pm"), 4),
                 limits=dict(daily_loss_cap=DAILY_LOSS_CAP_USD, open_pm=MAX_OPEN_COST_PM_USD, open_lighter=MAX_OPEN_COST_LIGHTER_USD,
                             leg=MAX_LEG_COST_USD), stop_file=str(self.stop_file),
                 pm_clob_version=getattr(self.pv, "server_version", None),
                 pm_book=dict(asof_max_ms=PM_ASOF_MAX_MS, rest_period_s=PM_REST_PERIOD_S, rest_conns=PM_REST_CONNS),
                 leg_order=self.leg_order, test=dict(self.ledger.test), stop_rule=self.ledger.stop_rule(),
                 held_today=round(self.ledger.held_today(), 4), held_cap=MAX_HELD_USD_PER_DAY,
                 pm_wallet_from="env_files" if PM_ENV_FILES else "ssm", pm_api_creds=getattr(self.pv, "creds_source", None))
        await self.start_checks()
        bt = asyncio.get_running_loop().create_task(self.balances())
        st = asyncio.get_running_loop().create_task(self.settle_stale())
        if hasattr(self.pv, "keepalive"):
            self.spawn(self.pv.keepalive(self.stop))
        await super().run()
        for _ in range(150):  # finish a hedge in progress (<= 15 s)
            if not self.busy or self.halted:
                break
            await asyncio.sleep(0.1)
        bt.cancel()
        st.cancel()
        if self.rest_pool is not None:
            self.rest_pool.shutdown(wait=False, cancel_futures=True)
        self.rest_client.close()
        self.log("probe_stop", busy=self.busy, halted=self.halted, counts=dict(self.counts))


def stale_outcome(e, mid):
    """-> (paper-style settle record, minimal window) once both venues have an outcome, else (None, None)."""
    slug = f"btc-updown-15m-{e}"
    ms = P.http_json(P.GAMMA + f"closed=true&slug={slug}")
    if not ms or mid is None:
        return None, None
    m = ms[0]
    names = [n.upper() for n in json.loads(m["outcomes"])]
    pr = [float(v) for v in json.loads(m["outcomePrices"])]
    if max(pr) < 0.99:
        return None, None
    ob = P.http_json(P.L_REST + f"orderBooks?market_id={mid}")["order_books"][0]
    if str(ob.get("outcome")) not in ("1", "2"):
        return None, None
    w = P.Window(e, mid)
    toks = json.loads(m["clobTokenIds"])
    w.up_token, w.down_token, w.slug = toks[names.index("UP")], toks[names.index("DOWN")], slug
    return dict(pm_winner=names[pr.index(max(pr))], lighter_outcome=[str(ob["outcome"]), str(ob.get("status"))]), w


# ======================= --mode check (operator, before go-live) =======================
def current_btc15m(http=None, now=None):
    """(window epoch, Lighter market id) of the BTC 15m window in progress, else the next one (Lighter events listing,
    the request paper.discover makes)."""
    http = http or P.http_json
    now = time.time() if now is None else now
    d = http(P.L_REST + f"events?active=true&sort=start_at&order=asc&limit=40&tag={P.TAG}")
    evs = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
    best = None
    for ev in evs:
        try:
            ob = ev["order_books"][0]
            m = re.match(r"BTC-UPDOWN-15M-(\d+)$", ob["symbol"], re.I)
            e, mid = int(m.group(1)), int(ob["market_id"])
        except (KeyError, IndexError, TypeError, AttributeError):
            continue
        if e + 900 > now and (best is None or e < best[0]):
            best = (e, mid)
    return best


def _brief_lighter_order(o):
    return {k: o.get(k) for k in ("market_index", "is_ask", "price", "remaining_base_amount", "initial_base_amount", "type",
                                  "time_in_force", "status", "client_order_index")}


def _brief_pm_order(o):
    return {k: o.get(k) for k in ("market", "asset_id", "side", "price", "original_size", "size_matched", "order_type", "status")}


def _brief_pm_position(p):
    return {k: p.get(k) for k in ("slug", "title", "outcome", "size", "value", "redeemable", "status", "condition")}


async def account_check(lv, pv, ledger, http=None, now=None):
    """Everything the operator needs before go-live, read-only: authenticates (the client constructors), reads balances,
    positions, open orders, account type, market tradability, client versions and allowance. Places and cancels nothing
    (lv/pv order methods are never called). -> dict with `ok` and `problems`."""
    from importlib.metadata import version

    http = http or P.http_json
    out, problems, notes = {}, [], []

    async def part(name, coro):
        try:
            return await coro
        except Exception as ex:  # noqa: BLE001
            problems.append(f"{name}: {ex!r}"[:300])
            return None

    # ---- Lighter
    acct = await part("lighter account", lv.account_info())
    bal = await part("lighter balance", lv.balance())
    lo = await part("lighter open orders", lv.open_orders())
    out["lighter"] = dict(account=acct, balance=None if bal is None else bal.get("free"),
                          collateral=None if bal is None else bal.get("collateral"),
                          positions=None if bal is None else bal.get("positions"),
                          open_orders=None if lo is None else [_brief_lighter_order(o) for o in lo])
    cur = None
    try:
        cur = current_btc15m(http, now)
    except Exception as ex:  # noqa: BLE001
        problems.append(f"lighter events: {ex!r}"[:300])
    trad = dict(window=None, verdict="no")
    if cur:
        e, mid = cur
        trad.update(window=e, market_id=mid, symbol=l_symbol(e))
        ob = None
        try:
            ob = (http(P.L_REST + f"orderBooks?market_id={mid}").get("order_books") or [None])[0]
        except Exception as ex:  # noqa: BLE001
            problems.append(f"lighter orderBooks: {ex!r}"[:300])
        if ob:
            trad.update(status=ob.get("status"), market_type=ob.get("market_type"), min_base_amount=ob.get("min_base_amount"),
                        taker_fee=ob.get("taker_fee"), is_taker_fee_enabled=ob.get("is_taker_fee_enabled"))
        mi = await part("lighter market registration", lv.market_info(mid))
        trad["signer_market"] = mi
        sc = await part("lighter sign-only", lv.sign_check(mid)) if hasattr(lv, "sign_check") else None
        trad["sign_check"] = None if sc is None else dict(ok=sc[0], error=sc[1], submitted=False,
                                                          order="limit IOC buy 5 sh @0.50, nil expiry, nonce 0, signed and discarded")
        checks = dict(market_active=bool(ob) and str(ob.get("status")).lower() == "active", signer_registered=bool(mi),
                      account_read=acct is not None, auth_read=lo is not None, signs_ioc=bool(sc and sc[0]),
                      balance_for_one_clip=bal is not None and (bal.get("free") or 0) >= MAX_LEG_COST_USD)
        trad["checks"] = checks
        trad["verdict"] = "yes_by_api" if all(checks.values()) else "no"
        for k, v in checks.items():
            if not v:
                problems.append(f"lighter btc15m not tradable: {k}")
    else:
        problems.append("lighter: no active BTC 15m window found")
    trad["note"] = ("Lighter exposes no per-account permission for binary markets; 'yes_by_api' means every API-side check "
                    "passed. Only the first live order proves the account may trade it (a rejection reason is logged).")
    out["lighter_btc15m"] = trad

    # ---- Polymarket
    inst = None
    try:
        inst = version("py_clob_client_v2")
    except Exception:  # noqa: BLE001
        pass
    sv = getattr(pv, "server_version", None)
    out["pm_client"] = dict(py_clob_client_v2=inst, required=PM_CLIENT_VERSION, clob_server_version=sv,
                            api_creds=getattr(pv, "creds_source", None))
    if inst != PM_CLIENT_VERSION:
        problems.append(f"py_clob_client_v2 {inst} != {PM_CLIENT_VERSION}")
    pbal = await part("pm balance", pv.balance())
    al = await part("pm allowance", pv.allowance())
    co = await part("pm closed-only", pv.closed_only())
    po = await part("pm open orders", pv.open_orders())
    pp = await part("pm positions", pv.positions())
    alw = dict((al or {}).get("allowances") or {})
    if al and "allowance" in al and not alw:
        alw = {"(single)": al["allowance"]}
    # the current window's Polymarket market: its protocol decides how orders are signed and which exchange spends
    pmm = dict(window=None, protocol=None)
    v2 = None
    if cur:
        slug = f"{BTC15M_SLUG}{cur[0]}"
        pmm.update(window=cur[0], slug=slug)
        try:
            gm = next(x for x in http(P.GAMMA + f"slug={slug}") if x.get("slug") == slug)
            names = [n.upper() for n in json.loads(gm["outcomes"])]
            toks = json.loads(gm["clobTokenIds"])
            v2 = pm_protocol(gm, toks)
            pmm.update(protocol="v2 (orders signed for Exchange V3)" if v2 else "v1 (CTF exchange)")
            if hasattr(pv, "set_protocol") and hasattr(pv, "sign_check"):
                pv.set_protocol(toks, v2)
                sc = await part("pm sign-only", pv.sign_check(toks[names.index("UP")]))
                pmm["sign_check"] = None if sc is None else dict(ok=sc[0], error=sc[1], submitted=False,
                                                                 order="limit BUY 5 sh @0.50 of the Up token, signed and discarded")
                if sc is not None and not sc[0]:
                    problems.append(f"pm hedge order cannot be signed: {sc[1]}"[:300])
        except Exception as ex:  # noqa: BLE001
            problems.append(f"pm market protocol unknown (Gamma): {ex!r}"[:300])
    out["pm_btc15m"] = pmm
    need = None
    if sv is not None and v2 is not None:
        name, addr = pv.spender(3 if v2 else sv)
        have = next((v for k, v in alw.items() if str(k).lower() == str(addr).lower()), None)
        if have is None and "(single)" in alw:
            have = alw["(single)"]
        try:
            have_usd = float(have) / 1e6 if have is not None else 0.0
        except ValueError:
            have_usd = 0.0
        need = dict(spender=name, address=addr, allowance_usd=None if have_usd > 1e12 else round(have_usd, 2),
                    unlimited=have_usd > 1e12, ok=have_usd >= MAX_OPEN_COST_PM_USD)
        if not need["ok"]:
            problems.append(f"pm allowance to {name} is ${have_usd:.2f} < ${MAX_OPEN_COST_PM_USD:.0f} (approve the collateral for that exchange)")
        elif not need["unlimited"]:
            msg = (f"pm allowance to {name} is partial (${have_usd:.2f}): from 2026-12-29 15:00 UTC Polymarket rejects orders from "
                   "wallets without the maximum pUSD allowance")
            (problems if (now or time.time()) >= PUSD_MAX_ONLY_FROM else notes).append(msg)
    closed = co.get("closed_only") if isinstance(co, dict) else co
    if closed:
        problems.append("pm account is in closed-only mode")
    out["pm"] = dict(balance=None if pbal is None else pbal.get("free"), allowance=need,
                     allowances_raw={k: ("unlimited" if _big(v) else v) for k, v in alw.items()}, closed_only=closed,
                     open_orders=None if po is None else [_brief_pm_order(o) for o in po],
                     positions=None if pp is None else [_brief_pm_position(p) for p in pp])

    # ---- would a live start refuse?
    pend = ledger.unresolved_intents()
    if pend:
        out["unresolved_lighter_orders"] = pend
        problems += [f"Lighter hedge order with no known outcome: id {x['id']} attempt {x['attempt']} ({x['symbol']}, {x['size']} "
                     f"at {x['limit']}); a live start would refuse until --mode resolve" for x in pend]
    if bal is not None and lo is not None and pp is not None and po is not None:
        unknown = [m for m in (bal.get("positions") or {}) if not isinstance(m, str) and m not in ledger.mids]
        rp, rw = reconcile(ledger, bal.get("positions") or {}, lo, pp, po, l_symbols=lighter_symbols(unknown, http) if unknown else {})
        rw = rw + list(getattr(pv, "positions_notes", None) or ())
        out["reconcile"] = dict(ok=not rp, problems=rp, warnings=rw, expected=ledger.expected())
        problems += [f"reconcile: {x}" for x in rp]
        if rw:
            notes += rw
    out["limits"] = dict(daily_loss_cap=DAILY_LOSS_CAP_USD, open_pm=MAX_OPEN_COST_PM_USD, open_lighter=MAX_OPEN_COST_LIGHTER_USD,
                         leg=MAX_LEG_COST_USD, persist_min_edge=PERSIST_MIN_EDGE)
    out.update(ok=not problems, problems=problems, notes=notes, placed_orders=0, cancelled_orders=0)
    return out


async def pm_selftest(pv, http=None, now=None):
    """--mode pmtest: places ONE post-only 1c bid (5 shares, $0.05) on the current BTC 15m Up token and cancels it."""
    http = http or P.http_json
    out = dict(placed_orders=0, ok=False)
    cur = current_btc15m(http, now)
    if not cur:
        return dict(out, error="no active BTC 15m window found")
    slug = f"{BTC15M_SLUG}{cur[0]}"
    gm = next((x for x in http(P.GAMMA + f"slug={slug}") if x.get("slug") == slug), None)
    if gm is None:
        return dict(out, error=f"Gamma has no market {slug}")
    names, toks = [n.upper() for n in json.loads(gm["outcomes"])], json.loads(gm["clobTokenIds"])
    v2 = pm_protocol(gm, toks)
    pv.set_protocol(toks, v2)
    before = await pv.open_orders()
    if before:
        return dict(out, error=f"{len(before)} open order(s) on the wallet already: not adding one", slug=slug)
    rt = await pv.post_only_roundtrip(toks[names.index("UP")])
    after = await pv.open_orders()
    placed = 1 if rt.get("post") else 0 if rt.get("code") else "unknown (the request failed without an answer: look at open_orders_after)"
    out.update(slug=slug, protocol="v2 (Exchange V3)" if v2 else "v1 (CTF)", roundtrip=rt, placed_orders=placed,
               open_orders_after=len(after), ok=bool(rt.get("ok")) and not after)
    if rt.get("size_matched"):
        out["note"] = f"the 1c bid was hit for {rt['size_matched']} share(s) before the cancel: a position the probe did not log"
        out["ok"] = False
    return out


PID_FILE = "probe.pid"


def probe_running(out):
    """The pid in --out/probe.pid if that process is alive and is this probe, else None (a stale file after a crash)."""
    try:
        pid = int((Path(out) / PID_FILE).read_text().strip())
    except (OSError, ValueError):
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        return pid  # alive, another user
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
        if b"probe" not in cmd and b"pytest" not in cmd:
            return None  # the pid was reused by something else
    except OSError:
        pass
    return pid


def resolve_intent(out, ident, attempt, filled, px=None, red=None, mode="live"):
    """--mode resolve: the operator's answer for a Lighter hedge order whose outcome the log does not know, after
    checking its trades on Lighter. Writes `l_resolved` and, if it filled, the `l_fill` the probe never logged. -> dict.
    Refused while a probe runs on --out: its in-memory ledger would not see the answer and could settle the window
    without the Lighter leg."""
    pid = probe_running(out)
    if pid is not None:
        return dict(ok=False, error=f"a probe is running on {out} (pid {pid}): stop the service first, then resolve, then start")
    led = Ledger(mode).replay(out)
    key = (str(ident), int(attempt))
    x = led.intents.get(key)
    if x is None:
        return dict(ok=False, error=f"no unresolved Lighter order with id {ident} attempt {attempt} in {out}",
                    unresolved=[(i["id"], i["attempt"]) for i in led.unresolved_intents()])
    filled = float(filled)
    if not 0 <= filled <= float(x["size"]) + 1e-9:
        return dict(ok=False, error=f"--filled must be between 0 and the order's size {x['size']}")
    if filled > 0 and (px is None or not 0 < float(px) < 1):
        return dict(ok=False, error="--px (the average fill price, between 0 and 1) is required when --filled > 0")
    log = ProbeLog(Path(out), red or Redactor())
    base = dict(id=x["id"], window=x["window"], side=x["side"], mode=mode, purpose="hedge", attempt=x["attempt"])
    if filled > 0:
        log("l_fill", **base, symbol=x["symbol"], market_id=x["market_id"], qty=filled, px=float(px),
            fee_usd_model=round(fl(float(px)) * filled, 6), resolved_by_operator=True)
    log("l_resolved", **base, filled=filled, px=px, note="entered by the operator after checking Lighter by hand")
    return dict(ok=True, resolved=dict(base, filled=filled, px=px),
                still_unresolved=[(i["id"], i["attempt"]) for i in Ledger(mode).replay(out).unresolved_intents()])


def _big(v):
    try:
        return float(v) > 1e18
    except (TypeError, ValueError):
        return False


def build_live(red):
    bad = verify_pins()
    if bad:
        raise SystemExit("refusing live mode, reused code changed: " + "; ".join(bad))
    sec = load_secrets()
    for v in sec.values():
        red.add(v)
    sys.stdout, sys.stderr = ScrubStream(sys.stdout, red), ScrubStream(sys.stderr, red)
    lv = None
    try:
        lv = LighterLive(sec)
        pv = PMLive(sec, red)
    except BaseException:
        close_venues(lv)
        raise
    finally:
        sec.clear()
    return lv, pv


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--mode", choices=("dry", "live", "check", "pmtest", "resolve"), default="dry",
                    help="check: load secrets like live, authenticate, print accounts/markets/allowance; places nothing\n"
                         "pmtest: place ONE post-only 1c bid (5 sh, $0.05) on Polymarket and cancel it: proves order signing\n"
                         "resolve: record the outcome of a Lighter hedge order the log does not know (--id --attempt --filled [--px])")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--minutes", type=float, default=None)
    ap.add_argument("--id", default=None)
    ap.add_argument("--attempt", type=int, default=None)
    ap.add_argument("--filled", type=float, default=None)
    ap.add_argument("--px", type=float, default=None)
    ap.add_argument("--dry-records", action="store_true", help="resolve: answer for a dry-mode order (default: live records)")
    a = ap.parse_args(argv)
    if a.mode == "resolve":  # no credentials, no venue: it only appends the operator's answer to the log of --out
        if a.id is None or a.attempt is None or a.filled is None:
            ap.error("--mode resolve needs --id, --attempt and --filled (and --px when --filled > 0)")
        res = resolve_intent(a.out or (OUT_DRY if a.dry_records else OUT_LIVE), a.id, a.attempt, a.filled, a.px,
                             mode="dry" if a.dry_records else "live")
        print(json.dumps(res, indent=1, default=str))
        return 0 if res["ok"] else 1
    out = a.out or (OUT_LIVE if a.mode == "live" else OUT_DRY)
    red = Redactor()

    def hook(t, v, tb):
        sys.__stderr__.write(red.scrub("".join(traceback.format_exception(t, v, tb))))

    sys.excepthook = hook
    lv = pv = None
    try:
        if a.mode == "check":
            lv, pv = build_live(red)
            ledger = Ledger("live")
            ledger.replay(a.out or OUT_LIVE)  # the folder the live unit logs to, or the reconcile would not know its legs
            res = asyncio.run(account_check(lv, pv, ledger))
            print(json.dumps(red.obj(res), indent=1, default=str))
            return 0 if res["ok"] else 1
        if a.mode == "pmtest":
            lv, pv = build_live(red)
            res = asyncio.run(pm_selftest(pv))
            print(json.dumps(red.obj(res), indent=1, default=str))
            return 0 if res["ok"] else 1
        if a.mode == "live":
            lv, pv = build_live(red)
        probe = Probe(ProbeLog(out, red), a.mode, time.time() + a.minutes * 60 if a.minutes else None, lighter=lv, pm=pv,
                      stop_file=out / "STOP")
        asyncio.run(probe.run())
    finally:
        close_venues(lv, pv)


def close_venues(*venues):
    """Close the venues' HTTP sessions (Lighter: two aiohttp sessions + its IO loop; Polymarket: the httpx client)."""
    for v in venues:
        if v is not None and hasattr(v, "close"):
            try:
                v.close()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    sys.exit(main())
