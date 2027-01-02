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

    def test_norm_city_aliases(self) -> None:
        self.assertEqual(server._norm_city("  г. Санкт-Петербург "), "санкт-петербург")
        self.assertEqual(server._norm_city("СПб"), "санкт-петербург")
        self.assertEqual(server._norm_city("Питер"), "санкт-петербург")
        self.assertEqual(server._norm_city("Москва"), "москва")
        self.assertEqual(server._norm_city(None), "")

    def test_catalog_city_filter(self) -> None:
        base = {
            "total_listings": 4,
            "brands": [{"name": "Apple", "count": 4}],
            "models": [
                {
                    "label": "Apple iPhone 15 128GB", "brand": "Apple", "model": "iPhone 15", "storage_gb": 128,
                    "all_prices": [40000, 42000, 41000, 50000],
                    "by_city": {
                        "москва": {"name": "Москва", "prices": [40000, 42000, 41000], "photo": ""},
                        "казань": {"name": "Казань", "prices": [50000], "photo": ""},
                    },
                    "cities_total": 2, "sample_url": "", "photo": "", "model3d": "",
                },
            ],
        }
        old_base = server._catalog_base
        server._catalog_base = lambda: base
        try:
            all_cities = server._build_catalog({})
            moscow = server._build_catalog({"city": ["Москва"]})
            kazan = server._build_catalog({"city": ["Казань"]})
            samara = server._build_catalog({"city": ["Самара"]})
            spb = server._build_catalog({"city": ["СПб"]})
        finally:
            server._catalog_base = old_base
        self.assertEqual(all_cities["models"][0]["median_price"], 41500)
        self.assertEqual(all_cities["models"][0]["cities"], 2)
        self.assertEqual(moscow["city"], "Москва")
        self.assertEqual(moscow["models"][0]["count"], 3)
        self.assertEqual(moscow["models"][0]["median_price"], 41000)
        self.assertEqual(moscow["models"][0]["cities"], 1)
        self.assertFalse(moscow["models"][0]["low_confidence"])
        self.assertEqual(kazan["city"], "Казань")
        self.assertEqual(kazan["models"][0]["count"], 1)
        self.assertTrue(kazan["models"][0]["low_confidence"])
        self.assertEqual(samara["models"], [])
        self.assertEqual(spb["models"], [])

    def test_as_bool(self) -> None:
        self.assertTrue(server._as_bool("да"))
        self.assertTrue(server._as_bool("1"))
        self.assertTrue(server._as_bool("on"))
        self.assertFalse(server._as_bool("off", True))
        self.assertFalse(server._as_bool("0", True))
        self.assertTrue(server._as_bool(None, True))
        self.assertFalse(server._as_bool("", False))

    def test_city_priority(self) -> None:
        self.assertEqual(server._city_priority("Москва"), 3)
        self.assertEqual(server._city_priority("  мск "), 3)
        self.assertEqual(server._city_priority("Санкт-Петербург"), 2)
        self.assertEqual(server._city_priority("СПб"), 2)
        self.assertEqual(server._city_priority("Химки"), 2)
        self.assertEqual(server._city_priority("Урюпинск"), 1)
        self.assertEqual(server._city_priority(""), 0)

    def test_format_hot_post_teaser(self) -> None:
        listing = Listing(
            id="hot1",
            title="iPhone 13 128GB",
            price=40000,
            url="https://www.avito.ru/moskva/telefony/iphone_13_128gb_123",
            city="Москва",
            extra={"condition": "Отличное"},
        )
        deal = server.analyze_listings([listing], server.Settings())[0]
        deal.tier = "HOT"
        deal.market_base = 60000
        deal.adjusted_market = 60000
        deal.profit = 8000
        deal.roi = 0.2
        text = server._format_hot_post(deal)
        self.assertIn("Горячий лот FlipScope", text)
        self.assertIn("iPhone 13", text)
        self.assertIn("Москва", text)
        self.assertIn("Цена: 40 000 ₽", text)
        self.assertIn("Состояние: отличное", text)
        self.assertIn("на сайте", text)
        # Тизер: без рынка, дохода, ROI и прямой ссылки на Авито — всё это на сайте.
        self.assertNotIn("60 000", text)
        self.assertNotIn("Доход", text)
        self.assertNotIn("ROI", text)
        self.assertNotIn("avito.ru", text)
        self.assertLessEqual(len(text), 1024)
        link = server._telegram_site_link()
        self.assertTrue(link.startswith(server.PUBLIC_BASE_URL))
        self.assertIn("utm_source=telegram", link)

    def test_maybe_send_hot_digest_photo_and_dedup(self) -> None:
        from unittest import mock

        listing = Listing(
            id="hot2",
            title="iPhone 13 128GB",
            price=40000,
            url="https://www.avito.ru/moskva/telefony/iphone_13_128gb_456",
            city="Москва",
            extra={"photo": "https://40.img.avito.st/image/1/1.example_photo", "condition": "Отличное"},
        )
        deal = server.analyze_listings([listing], server.Settings())[0]
        deal.tier = "HOT"
        deal.market_base = 60000
        deal.adjusted_market = 60000
        deal.profit = 8000
        deal.roi = 0.2
        settings = dict(server.DEFAULT_SETTINGS)
        settings.update({"tg_digest_enabled": True, "tg_digest_minutes": 120, "tg_digest_limit": 3})
        photos: list[tuple] = []
        texts: list[str] = []

        def fake_photo(photo, caption, button_text, button_url):
            photos.append((photo, caption, button_text, button_url))
            return True, "ok"

        def fake_send(text, url="", chat_id=None, disable_preview=False, button_text=""):
            texts.append(text)
            return True, "ok"

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(server, "TG_DIGEST_STATE_FILE", Path(tmp) / "digest.json"), \
                mock.patch.object(server, "_load_settings", lambda: dict(settings)), \
                mock.patch.object(server, "_telegram_config", lambda: ("token", "@flipscope")), \
                mock.patch.object(server, "_telegram_send_photo", fake_photo), \
                mock.patch.object(server, "_send_telegram", fake_send), \
                mock.patch.object(server, "_live_deals", lambda: [deal]):
                first = server._maybe_send_hot_digest(force=True)
                second = server._maybe_send_hot_digest(force=True)
                deal.listing.price = 37000
                third = server._maybe_send_hot_digest(force=True)
                status = server._tg_digest_status()
        self.assertEqual(first["sent"], 1)
        self.assertEqual(first["photos"], 1)
        self.assertEqual(first["failed"], [])
        self.assertEqual(second["sent"], 0)
        self.assertEqual(third["sent"], 1)
        self.assertEqual(len(photos), 2)
        self.assertEqual(len(texts), 0)
        photo_url, caption, button_text, button_url = photos[0]
        self.assertEqual(photo_url, "https://40.img.avito.st/image/1/1.example_photo")
        self.assertIn("Горячий лот FlipScope", caption)
        self.assertNotIn("avito.ru", caption)
        self.assertEqual(button_text, "Смотреть на FlipScope")
        self.assertIn("utm_source=telegram", button_url)
        self.assertEqual(status["last_count"], 1)
        self.assertTrue(status["last_sent_at"])
        self.assertTrue(status["enabled"])
        self.assertEqual(status["minutes"], 120)
        self.assertEqual(status["limit"], 3)

    def test_maybe_send_hot_digest_photo_fallback(self) -> None:
        from unittest import mock

        listing = Listing(
            id="hot3",
            title="iPhone 14 128GB",
            price=45000,
            url="https://www.avito.ru/moskva/telefony/iphone_14_128gb_789",
            city="Москва",
            extra={"photo": "https://40.img.avito.st/image/1/1.broken", "condition": "Хорошее"},
        )
        deal = server.analyze_listings([listing], server.Settings())[0]
        deal.tier = "HOT"
        deal.market_base = 65000
        deal.adjusted_market = 65000
        deal.profit = 9000
        deal.roi = 0.2
        settings = dict(server.DEFAULT_SETTINGS)
        settings.update({"tg_digest_enabled": True, "tg_digest_minutes": 120, "tg_digest_limit": 3})
        texts: list[tuple] = []

        def fake_send(text, url="", chat_id=None, disable_preview=False, button_text=""):
            texts.append((text, url, button_text))
            return True, "ok"

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(server, "TG_DIGEST_STATE_FILE", Path(tmp) / "digest.json"), \
                mock.patch.object(server, "_load_settings", lambda: dict(settings)), \
                mock.patch.object(server, "_telegram_config", lambda: ("token", "@flipscope")), \
                mock.patch.object(server, "_telegram_send_photo", lambda *a, **k: (False, "wrong file identifier")), \
                mock.patch.object(server, "_send_telegram", fake_send), \
                mock.patch.object(server, "_live_deals", lambda: [deal]):
                result = server._maybe_send_hot_digest(force=True)
        self.assertEqual(result["sent"], 1)
        self.assertEqual(result["photos"], 0)
        self.assertEqual(len(texts), 1)
        text, url, button_text = texts[0]
        self.assertIn("Горячий лот FlipScope", text)
        self.assertIn("utm_source=telegram", url)
        self.assertEqual(button_text, "Смотреть на FlipScope")
        self.assertEqual(result.get("failed"), [])

    def test_condition_rank_and_resale_score(self) -> None:
        def make(condition: str = "", title: str = "iPhone 13 128GB", description: str = ""):
            listing = Listing(
                id="cond1",
                title=title,
                price=40000,
                description=description,
                city="Москва",
                extra={"condition": condition} if condition else {},
            )
            deal = server.analyze_listings([listing], server.Settings())[0]
            deal.profit = 5000
            return deal

        self.assertEqual(server._condition_rank(make("Отличное")), 4)
        self.assertEqual(server._condition_rank(make("Хорошее")), 3)
        self.assertEqual(server._condition_rank(make("Б/у")), 3)
        self.assertEqual(server._condition_rank(make("Б/у", title="iPhone 13 128GB, как новый")), 4)
        self.assertEqual(server._condition_rank(make("Б/у", description="Состояние отличное, без сколов")), 4)
        self.assertEqual(server._condition_rank(make("Удовлетворительное")), 2)
        self.assertEqual(server._condition_rank(make("Требуется ремонт")), 1)
        self.assertEqual(server._condition_rank(make("На запчасти")), 1)
        self.assertEqual(server._condition_rank(make("Новое")), 0)
        sealed = make("Отличное")
        sealed.flags.is_new_sealed = True
        self.assertEqual(server._condition_rank(sealed), 0)
        self.assertFalse(server._quality_deal(sealed))
        self.assertTrue(server._quality_deal(make("Отличное")))
        self.assertTrue(server._quality_deal(make("Б/у")))
        self.assertFalse(server._quality_deal(make("Требуется ремонт")))
        # Бонус к доходу: отличное состояние чуть выше хорошего, а удовлетворительное — ниже.
        self.assertAlmostEqual(server._resale_score(make("Отличное")), 9000.0)
        self.assertAlmostEqual(server._resale_score(make("Хорошее")), 7000.0)
        self.assertAlmostEqual(server._resale_score(make("Удовлетворительное")), 5000.0)
        # Удовлетворительный лот остаётся годным для сайта, но в уведомления (ранг >= 3) не идёт.
        self.assertTrue(server._quality_deal(make("Удовлетворительное")))
        self.assertLess(server._condition_rank(make("Удовлетворительное")), 3)

    def test_image_kind(self) -> None:
        self.assertEqual(server._image_kind(b"\xff\xd8\xff\xe0rest"), ("photo.jpg", "image/jpeg"))
        self.assertEqual(server._image_kind(b"\x89PNG\r\n\x1a\nrest"), ("photo.png", "image/png"))
        self.assertEqual(server._image_kind(b"RIFF1234WEBPrest"), ("photo.webp", "image/webp"))
        self.assertEqual(server._image_kind(b"unknown"), ("photo.jpg", "image/jpeg"))

    def test_telegram_send_photo_uploads_bytes(self) -> None:
        import json as _json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from unittest import mock

        captured: dict = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                captured["path"] = self.path
                captured["ctype"] = self.headers.get("Content-Type")
                captured["body"] = self.rfile.read(length)
                body = _json.dumps({"ok": True, "result": {"message_id": 1}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        fake_jpeg = b"\xff\xd8\xff\xe0" + b"x" * 256
        try:
            with mock.patch.object(server, "TELEGRAM_API_BASE", f"http://127.0.0.1:{srv.server_port}"), \
                mock.patch.object(server, "_telegram_config", lambda: ("123:ABC", "@flipscope")), \
                mock.patch.object(server, "_download_image", lambda url, limit=5 * 1024 * 1024: fake_jpeg):
                ok, status = server._telegram_send_photo(
                    "https://40.img.avito.st/image/1/1.example",
                    "Тест поста с фото",
                    "Смотреть на FlipScope",
                    "https://example.com/?utm_source=telegram",
                )
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertTrue(ok)
        self.assertEqual(status, "ok")
        self.assertEqual(captured["path"], "/bot123:ABC/sendPhoto")
        self.assertTrue(captured["ctype"].startswith("multipart/form-data; boundary="))
        body = captured["body"]
        self.assertIn(fake_jpeg, body)
        self.assertIn(b'name="photo"', body)
        self.assertIn(b'filename="photo.jpg"', body)
        text = body.decode("utf-8", "replace")
        self.assertIn("Тест поста с фото", text)
        self.assertIn("@flipscope", text)
        self.assertIn("Смотреть на FlipScope", text)
        self.assertIn("https://example.com/?utm_source=telegram", text)


if __name__ == "__main__":
    unittest.main()
