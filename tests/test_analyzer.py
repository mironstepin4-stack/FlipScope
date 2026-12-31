from __future__ import annotations

import json
import unittest
from pathlib import Path

from phone_hunter.models import Listing
from phone_hunter.normalize import extract_flags, parse_phone
from phone_hunter.scoring import Settings, analyze_listings

ROOT = Path(__file__).resolve().parents[1]


class NormalizeTests(unittest.TestCase):
    def test_apple_models(self) -> None:
        self.assertEqual(parse_phone("iPhone 13 128GB").label, "Apple iPhone 13 128GB")
        self.assertEqual(parse_phone("Айфон 13 128 gb").label, "Apple iPhone 13 128GB")
        self.assertEqual(
            parse_phone("iPhone 14 Pro Max 256 ГБ").label,
            "Apple iPhone 14 Pro Max 256GB",
        )
        self.assertEqual(
            parse_phone("iPhone 15 Pro 1 ТБ").label,
            "Apple iPhone 15 Pro 1TB",
        )

    def test_samsung_models(self) -> None:
        self.assertEqual(
            parse_phone("Samsung Galaxy S23 Ultra 512 ГБ").label,
            "Samsung Galaxy S23 Ultra 512GB",
        )
        self.assertEqual(
            parse_phone("Samsung Galaxy S23 256GB").label,
            "Samsung Galaxy S23 256GB",
        )
        self.assertEqual(
            parse_phone("Samsung Galaxy A05 64GB").label,
            "Samsung Galaxy A05 64GB",
        )

    def test_flagships_and_subflagships(self) -> None:
        self.assertEqual(parse_phone("vivo X300 Pro 16/512 ГБ").label, "Vivo X300 Pro 512GB")
        self.assertEqual(parse_phone("vivo X200 Pro mini 12/256 ГБ").label, "Vivo X200 Pro Mini 256GB")
        self.assertEqual(parse_phone("vivo X200 Pro 16/512 ГБ").label, "Vivo X200 Pro 512GB")
        self.assertEqual(parse_phone("Samsung Galaxy S25 Plus 12/256 ГБ").label, "Samsung Galaxy S25 Plus 256GB")
        self.assertEqual(parse_phone("Samsung Galaxy S25+, 12/512 ГБ, 2 SIM").label, "Samsung Galaxy S25 Plus 512GB")
        self.assertEqual(parse_phone("Samsung Galaxy S26 Ultra, 12/256 ГБ").label, "Samsung Galaxy S26 Ultra 256GB")
        self.assertEqual(parse_phone("Galaxy S26+ 12/256 ГБ").label, "Samsung Galaxy S26 Plus 256GB")
        self.assertEqual(parse_phone("Xiaomi Redmi Note 13 Pro+ 12/512 ГБ").label, "Xiaomi Redmi Note 13 Pro+ 512GB")
        self.assertEqual(parse_phone("Galaxy S24 FE 8/256 ГБ").label, "Samsung Galaxy S24 FE 256GB")
        self.assertEqual(parse_phone("Galaxy Note 20 Ultra 12/256 ГБ").label, "Samsung Galaxy Note 20 Ultra 256GB")
        self.assertEqual(parse_phone("Xiaomi 15 Ultra 16/512 ГБ").label, "Xiaomi 15 Ultra 512GB")
        self.assertEqual(parse_phone("Xiaomi 14T Pro 12/512 ГБ").label, "Xiaomi 14T Pro 512GB")
        self.assertEqual(parse_phone("Redmi Note 14 Pro 8/256 ГБ").label, "Xiaomi Redmi Note 14 Pro 256GB")
        self.assertEqual(parse_phone("Redmi 14C 4/128 ГБ").label, "Xiaomi Redmi 14C 128GB")
        self.assertEqual(parse_phone("Poco F7 12/512 ГБ").label, "Xiaomi Poco F7 512GB")
        self.assertEqual(parse_phone("OnePlus 12R 16/256 ГБ").label, "OnePlus 12R 256GB")
        self.assertEqual(parse_phone("OnePlus Nord CE 4 8/256 ГБ").label, "OnePlus Nord CE 4 256GB")
        self.assertEqual(parse_phone("Realme GT 7 Pro 12/512 ГБ").label, "Realme GT 7 Pro 512GB")
        self.assertEqual(parse_phone("realme gt7 pro 12/256 ГБ").label, "Realme GT 7 Pro 256GB")
        self.assertEqual(parse_phone("realme GT6T 8/256 ГБ").label, "Realme GT 6T 256GB")
        self.assertEqual(parse_phone("Realme 13 Pro+ 12/512 ГБ").label, "Realme 13 Pro+ 512GB")
        self.assertEqual(parse_phone("Honor Magic 7 Pro 12/512 ГБ").label, "Honor Magic 7 Pro 512GB")
        self.assertEqual(parse_phone("Honor Magic V2 16/512 ГБ").label, "Honor Magic V2 512GB")
        self.assertEqual(parse_phone("Google Pixel 9 Pro XL 16/256 ГБ").label, "Google Pixel 9 Pro XL 256GB")
        self.assertEqual(parse_phone("Google Pixel 9a 8/128 ГБ").label, "Google Pixel 9A 128GB")
        self.assertEqual(parse_phone("Nothing Phone (2a) 8/128 ГБ").label, "Nothing Phone 2A 128GB")
        self.assertEqual(parse_phone("Huawei P60 Pro 8/256 ГБ").label, "Huawei P60 Pro 256GB")
        self.assertEqual(parse_phone("Huawei Mate 60 Pro 12/512 ГБ").label, "Huawei Mate 60 Pro 512GB")
        self.assertEqual(parse_phone("Huawei Pura 70 Ultra 16/512 ГБ").label, "Huawei Pura 70 Ultra 512GB")
        self.assertEqual(parse_phone("OPPO Find X8 Pro 16/512 ГБ").label, "OPPO Find X8 Pro 512GB")
        self.assertEqual(parse_phone("iPhone Air 256 ГБ").label, "Apple iPhone Air 256GB")
        self.assertEqual(parse_phone("iPhone 12 Pro Max 128 ГБ").label, "Apple iPhone 12 Pro Max 128GB")

    def test_more_brands_and_old_iphones(self) -> None:
        self.assertEqual(parse_phone("iPhone XR 64 ГБ").label, "Apple iPhone XR 64GB")
        self.assertEqual(parse_phone("iPhone XS Max 256GB").label, "Apple iPhone XS Max 256GB")
        self.assertEqual(parse_phone("iPhone X 64 ГБ").label, "Apple iPhone X 64GB")
        self.assertEqual(parse_phone("iPhone 8 Plus 64 ГБ").label, "Apple iPhone 8 Plus 64GB")
        self.assertEqual(parse_phone("Infinix Note 40 Pro 8/256 ГБ").label, "Infinix Note 40 Pro 256GB")
        self.assertEqual(parse_phone("Infinix Hot 50 Pro+ 8/256 ГБ").label, "Infinix Hot 50 Pro+ 256GB")
        self.assertEqual(parse_phone("Tecno Camon 30 Pro 12/256 ГБ").label, "Tecno Camon 30 Pro 256GB")
        self.assertEqual(parse_phone("Tecno Spark 20 8/256 ГБ").label, "Tecno Spark 20 256GB")
        self.assertEqual(parse_phone("Motorola Moto G84 12/256 ГБ").label, "Motorola Moto G84 256GB")
        self.assertEqual(parse_phone("Motorola Edge 50 Pro 12/512 ГБ").label, "Motorola Edge 50 Pro 512GB")
        self.assertEqual(parse_phone("Motorola Razr 50 Ultra 12/512 ГБ").label, "Motorola Razr 50 Ultra 512GB")
        self.assertEqual(parse_phone("vivo iQOO Z9 Turbo 12/256 ГБ").label, "iQOO Z9 Turbo 256GB")
        self.assertEqual(parse_phone("iQOO Neo 10 12/256 ГБ").label, "iQOO Neo 10 256GB")
        self.assertEqual(parse_phone("iQOO 13 16/512 ГБ").label, "iQOO 13 512GB")
        self.assertEqual(parse_phone("CMF Phone 1 8/128 ГБ").label, "Nothing Phone 1 128GB")
        self.assertEqual(parse_phone("Samsung Galaxy S9, 4/64 ГБ, 2 SIM").label, "Samsung Galaxy S9 64GB")
        self.assertEqual(parse_phone("Samsung Galaxy A05 4/64 ГБ").label, "Samsung Galaxy A05 64GB")
        self.assertEqual(parse_phone("TECNO Phantom X2, 8/256 ГБ, 2 SIM").label, "Tecno Phantom X2 256GB")

    def test_apple_16e_and_se(self) -> None:
        self.assertEqual(parse_phone("iPhone 16e 128 ГБ eSIM").label, "Apple iPhone 16e 128GB")
        self.assertEqual(parse_phone("Apple iPhone 16e 128GB").label, "Apple iPhone 16e 128GB")
        self.assertEqual(parse_phone("iPhone SE 2022 64 ГБ").label, "Apple iPhone SE 3 64GB")
        self.assertEqual(parse_phone("iPhone SE 2020 128 ГБ").label, "Apple iPhone SE 2 128GB")
        self.assertEqual(parse_phone("iPhone SE 64 ГБ").label, "Apple iPhone SE 64GB")
        self.assertEqual(parse_phone("iPhone 6s Plus 64 ГБ").label, "Apple iPhone 6s Plus 64GB")
        self.assertEqual(parse_phone("iPhone 6 Plus 128 ГБ").label, "Apple iPhone 6 Plus 128GB")
        self.assertEqual(parse_phone("iPhone 5c 16 ГБ").label, "Apple iPhone 5c 16GB")
        self.assertEqual(parse_phone("iPhone 4s 32 ГБ").label, "Apple iPhone 4s 32GB")
        self.assertEqual(parse_phone("iPhone 3GS 16GB").label, "Apple iPhone 3GS 16GB")

    def test_new_brands_and_models(self) -> None:
        self.assertEqual(parse_phone("Samsung Galaxy Fold 12/512 ГБ").label, "Samsung Galaxy Fold 512GB")
        self.assertEqual(parse_phone("vivo Nex 3 8/256 ГБ").label, "Vivo Nex 3 256GB")
        self.assertEqual(parse_phone("vivo X Fold5 12/256 ГБ").label, "Vivo X Fold 5 256GB")
        self.assertEqual(parse_phone("OnePlus Ace 2 Pro 24/1 ТБ").label, "OnePlus Ace 2 Pro 1TB")
        self.assertEqual(parse_phone("OPPO R11s 4/64 ГБ").label, "OPPO R11S 64GB")
        self.assertEqual(parse_phone("Google Pixel Fold 12/256 ГБ").label, "Google Pixel Fold 256GB")
        self.assertEqual(parse_phone("Sony Xperia 1 VI 12/256 ГБ").label, "Sony Xperia 1 VI 256GB")
        self.assertEqual(parse_phone("Sony Xperia 5 V 8/256 ГБ").label, "Sony Xperia 5 V 256GB")
        self.assertEqual(parse_phone("RedMagic 10 Pro 16/512 ГБ").label, "RedMagic 10 Pro 512GB")
        self.assertEqual(parse_phone("Black Shark 5 Pro 12/256 ГБ").label, "Black Shark 5 Pro 256GB")
        self.assertEqual(parse_phone("Nubia Z60 Ultra 16/512 ГБ").label, "Nubia Z60 Ultra 512GB")
        self.assertEqual(parse_phone("Meizu 21 Pro 12/512 ГБ").label, "Meizu 21 Pro 512GB")
        self.assertEqual(parse_phone("ZTE Axon 50 Ultra 12/512 ГБ").label, "ZTE Axon 50 Ultra 512GB")
        self.assertEqual(parse_phone("Asus ROG Phone 8 Pro 16/512 ГБ").label, "Asus ROG Phone 8 Pro 512GB")
        self.assertEqual(parse_phone("LG V60 ThinQ 8/128 ГБ").label, "LG V60 ThinQ 128GB")
        self.assertEqual(parse_phone("Lenovo Legion Y70 12/256 ГБ").label, "Lenovo Legion Y70 256GB")
        self.assertEqual(parse_phone("Poco F7 Ultra 12/512 ГБ").label, "Xiaomi Poco F7 Ultra 512GB")
        self.assertEqual(parse_phone("Redmi Turbo 4 12/256 ГБ").label, "Xiaomi Redmi Turbo 4 256GB")
        self.assertEqual(parse_phone("iPhone 16 Pro 256GB").label, "Apple iPhone 16 Pro 256GB")
        self.assertEqual(parse_phone("iPhone 6S, 16 ГБ, 1 SIM").label, "Apple iPhone 6s 16GB")
        self.assertEqual(parse_phone("iPhone SE, 16 ГБ").label, "Apple iPhone SE 16GB")
        self.assertEqual(parse_phone("iPhone 17 Pro Max, 2048 ГБ").label, "Apple iPhone 17 Pro Max 2048GB")

    def test_title_wins_over_description_mentions(self) -> None:
        self.assertEqual(
            parse_phone("vivo X300, 12/256 ГБ", "Обмен на iPhone 16 Pro 256 ГБ, рассматриваю варианты").label,
            "Vivo X300 256GB",
        )
        self.assertEqual(
            parse_phone("Samsung Galaxy S24, 8/256 ГБ", "Возможен обмен на iPhone 15 Pro Max 256 ГБ").label,
            "Samsung Galaxy S24 256GB",
        )

    def test_android_brands(self) -> None:
        self.assertEqual(parse_phone("Vivo V30 8/256 ГБ").label, "Vivo V30 256GB")
        self.assertEqual(parse_phone("vivo X100 Pro 16/512 ГБ").label, "Vivo X100 Pro 512GB")
        self.assertEqual(parse_phone("OPPO Reno 12 8/256 ГБ").label, "OPPO Reno 12 256GB")
        self.assertEqual(parse_phone("OPPO A78 8/128 ГБ").label, "OPPO A78 128GB")
        self.assertEqual(parse_phone("OnePlus 12 16/512 ГБ").label, "OnePlus 12 512GB")
        self.assertEqual(parse_phone("OnePlus Nord 3 16/256 ГБ").label, "OnePlus Nord 3 256GB")
        self.assertEqual(parse_phone("realme 12 Pro+ 512 ГБ").label, "Realme 12 Pro+ 512GB")
        self.assertEqual(parse_phone("Honor X9b 8/256 ГБ").label, "Honor X9B 256GB")
        self.assertEqual(parse_phone("Google Pixel 9 Pro XL 512 ГБ").label, "Google Pixel 9 Pro XL 512GB")
        self.assertEqual(parse_phone("Xiaomi 15 16/512 ГБ").label, "Xiaomi 15 512GB")

    def test_unknown_returns_none(self) -> None:
        self.assertIsNone(parse_phone("iPhone без указания памяти"))
        self.assertIsNone(parse_phone("Телефон Nokia 128GB"))

    def test_flags(self) -> None:
        self.assertTrue(extract_flags("Чехол для iPhone 13 128GB").is_accessory)
        self.assertFalse(extract_flags("iPhone 13 128GB + чехол в подарок").is_accessory)

        f = extract_flags("iPhone 13 128GB на запчасти", "Не включается")
        self.assertTrue(f.is_parts)
        f = extract_flags("Samsung Galaxy S25 Ultra 256GB", "После падения перестала работать камера, крышка разбилась")
        self.assertTrue(f.is_parts)
        f = extract_flags("iPhone 13 128GB", "Экран не разбит, трещин нет, всё работает")
        self.assertFalse(f.is_parts)

        f = extract_flags("iPhone 13 128GB", "Экран заменен на аналог")
        self.assertTrue(f.is_refurb)

        f = extract_flags("iPhone 15 Pro 256GB", "Только eSIM, США")
        self.assertTrue(f.is_esim_only)

        f = extract_flags("iPhone 13 128GB реплика", "Копия 1 в 1")
        self.assertTrue(f.is_fake)

        f = extract_flags("iPhone 13 128GB, аккумулятор 89%, комплект")
        self.assertEqual(f.battery_pct, 89)
        self.assertTrue(f.has_box)
        self.assertFalse(f.prepay_text)

        f = extract_flags("iPhone 13 128GB, срочно", "Отправлю после предоплаты")
        self.assertTrue(f.prepay_text)

    def test_exchange_only_flagged(self) -> None:
        cases = [
            ("Xiaomi 14 12/512 ГБ", "Только обмен. Продажа не интересует."),
            ("iPhone Xs Max 256 ГБ", "Только обмен, цена для привлечения внимания."),
            ("Nothing Phone 2 12/256 ГБ", "Интересен только обмен без продаж."),
            ("OPPO Find X7 12/256 ГБ", "Телефон для обмена, он не продаётся."),
            ("vivo X90 Pro 12/512 ГБ", "Обмен на флагманы, не продаю."),
            ("Samsung Galaxy S26 Ultra 256 ГБ", "Цена для привлечения! Не продаю! Только обмен!"),
            ("Nothing Phone 1 8/256 ГБ", "Обмен, желательно 256гб. Обменяю на айфон 13."),
            ("iPhone Xr 64 ГБ", "Обменяю свой iPhone Xr на модели выше, доплата с моей стороны."),
            ("Infinix Note 40 Pro 12/256 ГБ", "Меняю на айфон."),
        ]
        for title, description in cases:
            self.assertTrue(extract_flags(title, description).exchange_only, title)
        # Обычные объявления и «продам или обменяю» не должны считаться «только обмен».
        normal = [
            ("iPhone 13 128GB", "Продам или обменяю на 14 Pro."),
            ("iPhone 13 128GB", "Менялся только аккумулятор, всё работает."),
            ("iPhone 13 128GB", "Не только обмен, но и продажа за 45 000 ₽."),
            ("iPhone 13 128GB", "Возможен обмен на ваш телефон с доплатой."),
            ("OPPO A78 8/256 ГБ", "Торга нет. Обмен только на деньги."),
            ("OnePlus 13 16/512 ГБ", "Покупал для работы, состояние идеальное. Обмен нет!"),
            ("OnePlus 13 16/512 ГБ", "Обмен есть, с доплатой в обе стороны."),
            ("Google Pixel 7a 8/128 ГБ", "Рассмотрю также обмен, в приоритете айфон 13."),
            ("vivo X200 Pro mini 16/512 ГБ", "Не обмениваюсь ни на что, продажа за наличные."),
        ]
        for title, description in normal:
            self.assertFalse(extract_flags(title, description).exchange_only, title)

    def test_sold_and_price_bait_flags(self) -> None:
        for description in (
            "Продано! Продажа не интересует.",
            "Телефон продан, уйдёт Авито доставкой.",
            "Сам телефон продан.",
            "Объявление снято с продажи.",
        ):
            self.assertTrue(extract_flags("iPhone 13 128GB", description).is_sold, description)
        for description in ("Не продано, всё ещё актуально.", "Телефон не продан, жду покупателя."):
            self.assertFalse(extract_flags("iPhone 13 128GB", description).is_sold, description)

        for description in (
            "Цена для привлечения внимания. Только обмен.",
            "Цена Для Привлечиния. Торг уместен.",
            "Цена стоит исключительно для внимания.",
            "Цена за 1 шт, телефонов несколько.",
            "Цена условная, пишите в личку.",
        ):
            self.assertTrue(extract_flags("iPhone 13 128GB", description).price_bait, description)
        for description in (
            "Мы не используем заниженные цены для привлечения внимания.",
            "Цена договорная, небольшой торг.",
            "Цена 45 000 ₽, всё работает.",
        ):
            self.assertFalse(extract_flags("iPhone 13 128GB", description).price_bait, description)

    def test_locked_and_rental_flags(self) -> None:
        locked_cases = [
            ("iPhone 14 128GB", "Телефон заблокирован на iCloud."),
            ("iPhone 13 128GB", "На айклауде, продаю как есть."),
            ("iPhone 15 128GB", "Забыл пароль от Apple ID."),
            ("iPhone 12 128GB", "Заблокировали мошенники 3 месяца назад."),
            ("iPhone 16 128GB", "При активации ошибка, не могу выйти из аккаунта эпл айди."),
            ("iPhone X 64GB", "Требует ввода Apple ID."),
        ]
        for title, description in locked_cases:
            self.assertTrue(extract_flags(title, description).is_locked, description)
        unlocked_cases = [
            ("iPhone 13 128GB", "Телефон не заблокирован, iCloud отвязан, всё работает."),
            ("iPhone 14 128GB", "Без блокировки, не на icloud, чистый."),
            ("iPhone 13 128GB", "Разблокирован, полный комплект."),
            ("Xiaomi 14 16/512 ГБ", "Загрузчик заблокирован, прошивка стоковая."),
        ]
        for title, description in unlocked_cases:
            self.assertFalse(extract_flags(title, description).is_locked, description)

        for description in (
            "Samsung Galaxy A32 в аренду с возможностью выкупа.",
            "Аренда телефона на день.",
            "Прокат смартфонов, напрокат.",
        ):
            self.assertTrue(extract_flags("Samsung Galaxy A32 6/128 ГБ", description).is_rental, description)
        self.assertFalse(extract_flags("iPhone 13 128GB", "Продаю, возможен выкуп за 45 000 ₽.").is_rental)

    def test_condition_and_extra_defect_flags(self) -> None:
        # Состояние «Требуется ремонт» из карточки Авито — дефектный лот.
        self.assertTrue(extract_flags("iPhone 13 128GB", "", "Требуется ремонт").is_parts)
        self.assertFalse(extract_flags("iPhone 13 128GB", "", "Отличное").is_parts)

        parts_cases = [
            "Требуется ремонт, не включается.",
            "Телефон не рабочий.",
            "Перестал заряжаться после обновления.",
            "Разбит экран, сломан корпус.",
            "Отвал процессора, нужен ребол.",
            "Плата под замену.",
            "Не видит сим, нет сети.",
            "Битые пиксели и полосы на экране.",
            "Только корпус, без экрана и платы.",
            "Продам на запчасти от iPhone 13.",
            "Нужно поменять гнездо зарядки.",
            "Повреждена материнская плата.",
        ]
        for description in parts_cases:
            self.assertTrue(extract_flags("iPhone 13 128GB", description).is_parts, description)
        for description in (
            "Экран не разбит, трещин нет, всё работает.",
            "Всё работает, не ремонтировался, без трещин.",
            "Телефон не вскрывался, не был в ремонте.",
            "В комплект включает в себя чехол и кабель.",
        ):
            self.assertFalse(extract_flags("iPhone 13 128GB", description).is_parts, description)

        self.assertTrue(extract_flags("iPhone 13 128GB", "Экран не разбит, но не работает динамик.").is_parts)

    def test_new_bait_fake_and_accessory(self) -> None:
        for description in (
            "Цена носит рекламный характер.",
            "Цена указана только в рассрочку.",
            "Цена за месяц, звоните.",
            "Цена для охвата аудитории.",
        ):
            self.assertTrue(extract_flags("iPhone 13 128GB", description).price_bait, description)
        self.assertFalse(extract_flags("iPhone 13 128GB", "Цена не несет рекламный характер, всё честно.").price_bait)
        self.assertTrue(extract_flags("iPhone 14 Pro 256 ГБ", "Продам айфон 14про в корпусе 17про.").is_fake)
        self.assertFalse(extract_flags("iPhone 14 Pro 256 ГБ", "Корпус в идеальном состоянии.").is_fake)

        for title in (
            "Дисплей для iPhone 13 128GB",
            "Защитное стекло для iPhone 14",
            "Аккумулятор для iPhone 11",
            "Задняя крышка iPhone 12",
            "Набор отверток для iPhone",
            "Гидрогелевая пленка на iPhone 13",
        ):
            self.assertTrue(extract_flags(title).is_accessory, title)


class AnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        data = json.loads((ROOT / "data" / "sample_listings.json").read_text(encoding="utf-8"))
        listings = [Listing.from_dict(row) for row in data["listings"]]
        cls.deals = analyze_listings(listings, Settings())
        cls.by_id = {d.listing.id: d for d in cls.deals}

    def test_hot_deals_found(self) -> None:
        for lid in ("hot-iphone13", "hot-iphone14pro", "hot-iphone15pro", "hot-s23"):
            deal = self.by_id[lid]
            self.assertEqual(deal.tier, "HOT", f"{lid}: {deal.tier} {deal.warnings} {deal.skip_reason}")
            self.assertGreaterEqual(deal.profit, 5000)
            self.assertGreaterEqual(deal.roi, 0.12)
            self.assertLessEqual(deal.score, 100)

    def test_scam_is_risk_not_hot(self) -> None:
        deal = self.by_id["scam-iphone13"]
        self.assertEqual(deal.tier, "RISK")
        self.assertEqual(deal.risk_level, "high")
        self.assertTrue(any("предоплата" in w for w in deal.warnings))

    def test_esim_adjustment_kills_naive_profit(self) -> None:
        deal = self.by_id["esim-iphone15pro"]
        self.assertTrue(deal.flags.is_esim_only)
        self.assertLess(deal.adjusted_market, deal.market_base)
        self.assertEqual(deal.tier, "SKIP")
        self.assertLess(deal.profit, 0)

    def test_refurb_not_hot(self) -> None:
        deal = self.by_id["refurb-iphone13"]
        self.assertTrue(deal.flags.is_refurb)
        self.assertNotIn(deal.tier, ("HOT", "CHECK"))

    def test_hard_skips(self) -> None:
        self.assertEqual(self.by_id["parts-iphone13"].tier, "SKIP")
        self.assertIn("запчасти", self.by_id["parts-iphone13"].skip_reason)

        self.assertEqual(self.by_id["accessory-iphone13"].tier, "SKIP")
        self.assertIn("аксессуар", self.by_id["accessory-iphone13"].skip_reason)

        self.assertEqual(self.by_id["fake-iphone13"].tier, "SKIP")
        self.assertIn("реплика", self.by_id["fake-iphone13"].skip_reason)

        self.assertEqual(self.by_id["unknown-a05"].tier, "SKIP")
        self.assertIn("мало данных", self.by_id["unknown-a05"].skip_reason)

    def test_no_unexpected_hot(self) -> None:
        hot_ids = {d.listing.id for d in self.deals if d.tier == "HOT"}
        self.assertEqual(hot_ids, {"hot-iphone13", "hot-iphone14pro", "hot-iphone15pro", "hot-s23"})

    def test_sold_and_price_bait_are_skipped(self) -> None:
        base = [
            Listing(id=f"clean-{i}", title="iPhone 13 128GB", price=50000, description="Всё работает, комплект.")
            for i in range(4)
        ]
        listings = base + [
            Listing(id="sold-1", title="iPhone 13 128GB", price=20000, description="Телефон продан, уйдёт доставкой."),
            Listing(id="bait-1", title="iPhone 13 128GB", price=100, description="Цена для привлечения внимания."),
        ]
        deals = {d.listing.id: d for d in analyze_listings(listings, Settings())}
        self.assertEqual(deals["sold-1"].tier, "SKIP")
        self.assertIn("продано", deals["sold-1"].skip_reason)
        self.assertEqual(deals["bait-1"].tier, "SKIP")
        self.assertIn("приманка", deals["bait-1"].skip_reason)


if __name__ == "__main__":
    unittest.main()
