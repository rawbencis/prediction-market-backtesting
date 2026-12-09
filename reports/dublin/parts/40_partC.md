## 4. Part C: wallet scout

**Census.** Local `updown-act` rows 11-14 09:22 → 12-01 19:59 UTC (the recorder stopped there): 28.3M participant rows, 36,684 wallets, 5m and 15m up/down on BTC, ETH, SOL, XRP, DOGE. Winners for all 39,865 recorded markets from Gamma. P&L per row = (win − price)·size for buys, (price − win)·size for sells, minus the fee the stream reports for the taker. All wallets together: −$2.27M, equal to the $2.28M of fees. 1h/4h, daily and weekly markets are not in the local census; the public v2 leaderboard (`/v2/leaderboard?category=crypto`) ranks equity change and is led by low-volume directional accounts, so it was cached but not used for the queue.

**Filter:** ≥ 300 trades, ≥ 10 active days, ≥ 60% of days positive, P&L > 0, largest single market ≤ 20% of P&L. 543 wallets qualify. Already dissected wallets removed (OhioAI, `0x239e726f`, `0xc387c2a4`, `13c621`, the D1 list). Queue: `scout/queue.csv`.

@@table c_top30

**What the top wallets are.** Of the 147 wallets extracted (queue ranks 1–110, 22 from the taker-led list, three that fail only the 10-day rule, 14 from an ETH/alt-only ranking), about 70 are two-sided makers or maker-led pair builders, almost all on BTC 5m: they trade both sides of the same market, and their taker fills, where they have any, earn less than their maker fills or lose. Twenty are directional takers (all small), eleven are pair or final-seconds takers, the rest one-sided makers or mixed. Footprint of each:

@@table c_class

Per wallet or group, with the hypothesis and the verdict:

@@table c_wallets

**Rule tests so far** (fills valued at the book 1,000 ms after the signal, both books ≤ 2 s old, limit = seen ask + 1¢, ≥ 5 shares shown; bootstrap by window):

### W1: leader continuation, BTC 5m (from `0x7d211801`, `0x409add9d`): fails at dev, 0 of 18 cells
Dev 11-14..22. The one cell with a lower bound above zero has 44 fills.

@@table w1_dev

### W3: buy the cheap side, all assets (from `0x0dbd0e1d`): fails at dev, 0 of 24 cells
Dev 11-14..29. The cheap side is overpriced by 1–3¢ at every time and on every asset group; 83–93% of the quotes are still there after a second, because nobody wants them.

@@table w3_dev

### W5 / W5b: static two-sided ladder (from the maker group): fails at dev, 0 of 48 cells
Strict fills (a print strictly through the level) and the queue-front upper bound (a print at the level) are both negative, with or without cancelling before the end. BTC 5m trades beyond 20¢ / 80¢ with more than 120 s left in 92% of windows, so a resting level is almost always reached, and it is reached when it is wrong. The makers' edge is therefore in when they cancel and re-quote, not in where they rest: a speed and queue edge.

@@table w5_dev

@@table w5b_dev

### W6: head start against the TWAP strike at the open (from `0x4343e9a7`, `0x630f2f2f`, `0x22b36065`): passes dev in one cell, fails validation
Taker-led list: the same filter with taker share ≥ 80% gives 191 wallets; their P&L is small ($1–6k after the first two), which is what selection from 36,684 wallets produces by chance.

@@table w6_dev

Validation, read once for the cell with the highest dev lower bound:

@@table w6_val

### Public leaderboard (Data API v2): not usable for ranking, and why
`/v2/leaderboard?category=crypto&time_period=month&sort_by=PNL` was fetched (top 200), and the trades of its top 40 wallets with ≥ $50k volume for 11-14..12-07 (`/v2/trades?user=…&taker_only=false`, up to 15,000 rows each).
- **About 18 of the top 44 are one fleet of sell-only accounts on BTC 5m** (0% buys, 8–13k fills each, $110–190k sold each, active every day). The leaderboard credits each with a profit about equal to what it sold ($110–197k), because selling minted pairs shows up as proceeds with no cost. In the local census the same wallets made −$3.8k to +$4.5k each over 11-14..12-01, +0.9¢/$ on $2.2M together. They are the two-sided maker type of the table above.
- **The other leaders trade touch markets** ("what price will Bitcoin hit"), 50–100% of their dollars, plus the daily above-K markets (7–34%). Few trade 5m/15m at all. That is the same place DV1 points to: slower markets priced off the options surface.
- **Excluded by the brief's filter but large in the census:** `0x82aad706` made +$73.6k (+27¢/$, 90% maker, 3,763 fills) in 9 days, 11-14..11-23, then stopped; 8 of 9 days positive. It fails only the 10-day rule. Looked at next.

@@table c_lb

### W7: late leader continuation, BTC 5m (from `0x82aad706`, `0x6630185d`): fails at dev, 0 of 12 cells
@@table w7_dev

### M1 (descriptive): what the makers' fills are worth a second later
Every maker fill on BTC 5m on two days (11-19 and 11-26; 1.24M fills with ≥ 35 s left and a price of 5–95¢), turned into "bought a token at q", and marked to the book mid 1 s, 5 s and 30 s after the print, share-weighted. No rule, no selection of days by result.

@@table m1_markout

- **The average maker is not picked off:** +0.13¢/share after one second, +0.26¢ at settlement, before rebates. A maker buys about half a cent under the mid, and about 0.4¢ of that is gone a second later.
- **The pair builders keep a full cent** (+1.0¢ at 1 s, +1.9¢ at settlement); the other two groups are at the average and earn their money at settlement on the cheap levels.
- **Our own resting orders lost 1.1–1.4¢ in the first second** (ledger §2.2, live `f7i` / `bid` arms). So we were about 1.3¢ worse than the average maker and 2.3¢ worse than the best ones on the same book. That gap is queue position and cancel timing, which is exactly what a faster engine changes: it is the number to re-measure after 12-14 (re-test list rows 9 and 10) before any maker replay is believed.

### What the leaderboard's touch traders did on the daily touch markets
@@table c_touch_wallets

- They are mostly **short** touch (73% of their dollars buy No), the opposite side from DT1's trades, and on the daily BTC/ETH markets they made about +$25k on $2.8M: nothing special. Their leaderboard profits come from elsewhere (weekly, monthly and "before 2027" touch markets) and from the accounting.
- By position, the same tide as in DT1: long dips +54¢/$, short dips −23¢/$, long reaches −33¢/$, short reaches +12¢/$. In those weeks the direction decided everything.

### M2 (descriptive): do makers earn the spread before the window opens?
@@table m2_preopen

No. Fills below 49.5¢ lose about a cent on every market type, fills at 50¢ are within noise of zero, and the flow is concentrated (the five largest wallets take 25–68% of it).
