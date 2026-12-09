import unittest
from feeds_rec import apply_msg, pb_rows, pb_subs, slug_1h, top


class T(unittest.TestCase):
    def test_depth_rebuild(self):
        books = {"U": ({}, {}), "D": ({}, {})}
        snap = {"event_type": "book", "asset_id": "U", "bids": [{"price": f"0.{40+i}", "size": "10"} for i in range(7)],
                "asks": [{"price": "0.50", "size": "5"}, {"price": "0.51", "size": "0"}, {"price": "0.52", "size": "7"}]}
        self.assertEqual(apply_msg(books, snap), {"U"})
        b, a = top(books["U"])
        self.assertEqual([p for p, _ in b], [0.46, 0.45, 0.44, 0.43, 0.42])
        self.assertEqual(a, [[0.50, 5.0], [0.52, 7.0]])
        ch = {"event_type": "price_change", "price_changes": [
            {"asset_id": "U", "price": "0.46", "side": "BUY", "size": "0"},
            {"asset_id": "U", "price": "0.47", "side": "BUY", "size": "3"},
            {"asset_id": "U", "price": "0.50", "side": "SELL", "size": "2"},
            {"asset_id": "X", "price": "0.10", "side": "BUY", "size": "1"}]}
        self.assertEqual(apply_msg(books, ch), {"U"})
        b, a = top(books["U"])
        self.assertEqual(b[0], [0.47, 3.0])
        self.assertNotIn(0.46, [p for p, _ in b])
        self.assertEqual(len(b), 5)
        self.assertEqual(a[0], [0.50, 2.0])
        self.assertEqual(top(books["D"]), ([], []))
        # new snapshot replaces the book entirely
        apply_msg(books, {"event_type": "book", "asset_id": "U", "bids": [], "asks": [{"price": "0.6", "size": "1"}]})
        self.assertEqual(top(books["U"]), ([], [[0.6, 1.0]]))


    def test_slug_1h(self):
        self.assertEqual(slug_1h("bitcoin", 1794733200), "bitcoin-up-or-down-november-15-2026-4am-et")  # 09:00 UTC
        self.assertEqual(slug_1h("ethereum", 1794762000), "ethereum-up-or-down-november-15-2026-12pm-et")  # 17:00 UTC
        self.assertEqual(slug_1h("bitcoin", 1794718800), "bitcoin-up-or-down-november-15-2026-12am-et")  # 05:00 UTC

    def test_polybolt_rows(self):
        up = {"v": 1, "channel": "price.crypto", "seq": 7, "ts": 1765000000123,
              "payload": {"symbol": "btcusd", "timestamp": 1765000000000, "value": "91234.5", "full_accuracy_value": "91234.51"}}
        (f, row), = pb_rows(up, 5)
        self.assertEqual((f, row["s"], row["v"], row["x"], row["seq"], row["src"]), ("chainlink", "btc", "91234.5", 1765000000000, 7, "pb"))
        tw = {"channel": "price.crypto.twap", "payload": {"symbol": "ethusd", "timestamp": 1, "value": "3000", "window_seconds": 60}}
        self.assertEqual(pb_rows(tw, 5)[0][0], "twap60")
        snap = {"channel": "price.crypto", "snapshot": True, "payload": {"symbol": "solusd", "data": [{"timestamp": 1, "value": "1"}, {"timestamp": 2, "value": "2"}]}}
        rows = pb_rows(snap, 5)
        self.assertEqual([r["snap"] for _, r in rows], [1, 1])
        sdk = {"topic": "prices.crypto", "type": "update", "payload": {"symbol": "xrpusd", "timestamp": 1, "value": "2"}}
        self.assertEqual(pb_rows(sdk, 5)[0][1]["s"], "xrp")
        self.assertEqual(pb_rows({"channel": "price.crypto", "payload": {"symbol": "adausd", "value": "1"}}, 5), [])
        self.assertEqual(pb_rows({"channel": "price.equity", "payload": {"symbol": "btcusd"}}, 5), [])
        self.assertEqual(len(pb_subs()), 10)
        self.assertTrue(all(x["filter"].get("provider") == "chainlink" for x in pb_subs()))
        py = pb_subs(False)
        self.assertEqual((len(py), {x["channel"] for x in py}, {x["filter"]["provider"] for x in py}), (5, {"price.crypto"}, {"pyth"}))
        self.assertEqual(pb_rows(up, 5, "pyth")[0][0], "pyth")


if __name__ == "__main__":
    unittest.main()
