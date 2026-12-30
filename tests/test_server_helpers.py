from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import server
from phone_hunter.models import Listing


class ServerHelperTests(unittest.TestCase):
    def test_price_drop_info(self) -> None:
        listing = Listing(id="1", title="iPhone 13 128GB", price=50000, extra={"price_before": 55000})
        self.assertEqual(server._price_drop_info(listing), (55000, 5000))

        no_drop = Listing(id="2", title="iPhone 13 128GB", price=50000, extra={"price_before": 45000})
        self.assertEqual(server._price_drop_info(no_drop), (None, None))

        fresh = Listing(id="3", title="iPhone 13 128GB", price=50000)
        self.assertEqual(server._price_drop_info(fresh), (None, None))

    def test_short_deal_contains_price_drop(self) -> None:
        listing = Listing(id="4", title="iPhone 13 128GB", price=50000, extra={"price_before": 55000})
        deal = server.analyze_listings([listing], server.Settings())[0]
        short = server._short_deal(deal)
        self.assertEqual(short["price_before"], 55000)
        self.assertEqual(short["price_drop"], 5000)

    def test_accounts_has_login(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = server.AccountsStore(Path(tmp) / "accounts.json")
            self.assertFalse(store.has_login("NewUser"))
            account_id, error = store.ensure_account("NewUser", "secret1")
            self.assertIsNone(error)
            self.assertTrue(account_id)
            self.assertTrue(store.has_login("newuser"))
            self.assertTrue(store.has_login("  NEWUSER  "))


if __name__ == "__main__":
    unittest.main()
