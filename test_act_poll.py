import unittest
import tempfile
from pathlib import Path
from act_poll import _b, commit, group, journal, load, missing, rows, windows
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

    def test_identity(self):
        self.assertIsNone(_b("", 20))
        self.assertIsNone(_b("0x" + "00" * 20, 20))
        self.assertEqual(rows("btc", 5, 0, [dict(T, proxy_wallet="")], [], 0), [])

    def test_journal_rollback(self):
        root = Path(tempfile.mkdtemp())
        by = group(rows("btc", 5, 1796841600, [T], [T], 0))
        commit(root, "btc-5-1796841600", by)
        f = root / next(iter(by))
        n = f.stat().st_size
        self.assertEqual(load(root), {"btc-5-1796841600"})
        # simulate a crash: P written, data appended, no D
        with (root / ".act_poll_done").open("a") as j:
            j.write(f"P eth-5-1 {next(iter(by))}:{n}\n")
        with f.open("ab") as h:
            h.write(b"x" * 10)
        self.assertEqual(load(root), {"btc-5-1796841600"})
        self.assertEqual(f.stat().st_size, n)

    def test_missing(self):
        root = Path(tempfile.mkdtemp())
        journal(root, "M btc-5-1")
        journal(root, "M eth-15-2")
        journal(root, "D eth-15-2")
        self.assertEqual(missing(root), {"btc-5-1"})
        self.assertEqual(load(root), {"eth-15-2"})


if __name__ == "__main__":
    unittest.main()
