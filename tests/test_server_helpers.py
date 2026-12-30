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

    def test_journal_payload_and_summary(self) -> None:
        bought = server._journal_item_payload({"id": "a", "title": "Vivo X300", "buy_price": 40000, "extra_costs": 1500, "status": "selling"})
        self.assertEqual(bought["invested"], 41500)
        self.assertIsNone(bought["profit"])
        sold = server._journal_item_payload({"id": "b", "title": "iPhone 15", "buy_price": 30000, "extra_costs": 1000, "sell_price": 42000, "status": "sold"})
        self.assertEqual(sold["profit"], 11000)
        self.assertAlmostEqual(sold["roi"], 11000 / 31000)
        summary = server._journal_summary([bought, sold])
        self.assertEqual(summary["active"], 1)
        self.assertEqual(summary["sold"], 1)
        self.assertEqual(summary["profit_total"], 11000)
        self.assertEqual(summary["invested"], 41500)

    def test_user_items_store_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.json"
            store = server.UserItemsStore(path)
            store.upsert("acc1", {"id": "x1", "title": "Лот"})
            store.upsert("acc1", {"id": "x2", "title": "Лот 2"})
            store.upsert("acc1", {"id": "x1", "title": "Лот обновлён"})
            self.assertEqual([x["title"] for x in store.list("acc1")], ["Лот 2", "Лот обновлён"])
            reloaded = server.UserItemsStore(path)
            self.assertEqual(len(reloaded.list("acc1")), 2)
            self.assertTrue(reloaded.delete("acc1", "x2"))
            self.assertFalse(reloaded.delete("acc1", "missing"))
            self.assertEqual(len(reloaded.list("acc1")), 1)

    def test_watch_item_payload(self) -> None:
        item = server._watch_item_payload({"id": "w1", "query": "Vivo X300 Pro", "max_price": "40000", "city": "Москва"})
        self.assertEqual(item["max_price"], 40000)
        self.assertEqual(item["query"], "Vivo X300 Pro")


if __name__ == "__main__":
    unittest.main()
