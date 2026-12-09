import unittest
from act_poll import rows, windows
from act_rec import ACT_REC

T = {"transaction_hash": "0x" + "ab" * 32, "proxy_wallet": "0x" + "11" * 20, "side": "BUY", "token_id": "1",
     "size": 10, "price": 0.4, "timestamp": 1796841900, "outcome": "Up", "outcome_index": 0}


class T1(unittest.TestCase):
    def test_rows(self):
        mk = dict(T, proxy_wallet="0x" + "22" * 20, side="SELL")
        out = rows("btc", 5, 1796841600, [T, mk, dict(T)], [T], 7)
        self.assertEqual(len(out), 2)  # duplicate dropped
        a = ACT_REC.unpack(out[0][1])
        self.assertEqual((a[3], a[4], a[5], a[6], a[7]), (0, 5, 1796841600, 0, 0))
        self.assertAlmostEqual(a[10], 0.05 * 0.4 * 0.6 * 10, places=5)  # taker fee
        self.assertEqual(ACT_REC.unpack(out[1][1])[10], 0.0)  # maker
        self.assertEqual(rows("eth", 15, 0, [dict(T, outcome="Down")], [], 0)[0][1][26:27], b"\x01")

    def test_windows(self):
        w = windows(1796841600, 1796841600 + 900)
        self.assertEqual(sum(1 for x in w if x[1] == 5), 3 * 5)
        self.assertEqual(sum(1 for x in w if x[1] == 15), 5)
        self.assertEqual(w[0][2], 1796841600)


if __name__ == "__main__":
    unittest.main()
