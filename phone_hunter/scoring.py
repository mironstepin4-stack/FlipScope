from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

from .models import Listing
from .normalize import Flags, PhoneConfig, extract_flags, parse_phone

TIER_ORDER = {"HOT": 0, "CHECK": 1, "RISK": 2, "WATCH": 3, "SKIP": 4}


@dataclass
class Settings:
    # Порог «горячего» предложения
    min_roi: float = 0.12          # чистый доход / цена покупки
    min_profit: float = 5000.0     # чистая прибыль в рублях
    min_samples: int = 4           # минимум чистых объявлений для оценки рынка

    # Экономика перекупа
    resale_discount: float = 0.93  # продаём дешевле медианы рынка (торг)
    sale_fee_rate: float = 0.05    # расходы на продажу/доставку/торг
    base_costs: float = 1500.0     # диагностика, дорога, мелкий ремонт

    # Поправки к рынку за состояние
    refurb_mult: float = 0.82      # реф/замена экрана/корпуса
    esim_only_mult: float = 0.85   # только eSIM (без физической SIM)
    new_sealed_mult: float = 1.12  # новый запечатанный (база — б/у рынок)
    box_mult: float = 1.02         # есть коробка/чек/комплект
    battery_replace_cost: float = 2500.0  # АКБ < 80%
    battery_mid_cost: float = 1000.0      # АКБ 80–85%
    battery_mid_threshold: int = 86

    # Скоринг
    target_roi_for_score: float = 0.25
    target_profit_for_score: float = 12000.0


@dataclass
class MarketStats:
    config: PhoneConfig
    prices: list[tuple[str, int]]  # (listing_id, price)

    def median_excluding(self, listing_id: str | None = None) -> float | None:
        values = sorted(p for lid, p in self.prices if lid != listing_id)
        if not values:
            return None
        return _percentile(values, 0.5)

    def quantile_excluding(self, q: float, listing_id: str | None = None) -> float | None:
        values = sorted(p for lid, p in self.prices if lid != listing_id)
        if not values:
            return None
        return _percentile(values, q)


@dataclass
class Deal:
    listing: Listing
    config: PhoneConfig | None
    flags: Flags
    tier: str
    score: float = 0.0
    market_base: float | None = None
    adjusted_market: float | None = None
    resale: float | None = None
    costs: float | None = None
    profit: float | None = None
    roi: float | None = None
    risk_points: float = 0.0
    risk_level: str = "low"
    seller_trust: float = 0.5
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skip_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["config"] = self.config.label if self.config else None
        return d


def _percentile(sorted_values: list[int], q: float) -> float:
    if not sorted_values:
        raise ValueError("empty values")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_values[lo])
    return sorted_values[lo] * (hi - pos) + sorted_values[hi] * (pos - lo)


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _is_clean_for_market(flags: Flags) -> bool:
    """Годится ли объявление как ориентир рыночной цены (чистый б/у телефон)."""
    return not (
        flags.is_accessory
        or flags.is_fake
        or flags.is_parts
        or flags.is_locked
        or flags.is_rental
        or flags.is_refurb
        or flags.is_esim_only
        or flags.is_new_sealed
        or flags.prepay_text
        or flags.exchange_only
        or flags.is_sold
        or flags.price_bait
    )


# Насколько цена должна отстоять от медианы, чтобы считать её выбросом.
# Сверху ограничение мягкое (новые/комплект дороже), снизу жёсткое: «цена в тысячах»,
# приманки, аренда и битые лоты не должны утаскивать медиану рынка вниз.
_MARKET_LOW_FACTOR = 0.35
_MARKET_HIGH_FACTOR = 2.5
# Реальный рабочий смартфон на Авито не может стоить меньше 1000 ₽:
# такие цены — «в тысячах», аренда за день, приманка или запчасть.
MIN_REAL_PRICE = 1000


def trim_price_outliers(prices: list[int]) -> list[int]:
    """Устойчивая выборка цен: несколько проходов отсечения явных выбросов от медианы."""
    kept = sorted(p for p in prices if p > 0)
    for _ in range(4):
        if len(kept) < 4:
            break
        median = _percentile(kept, 0.5)
        trimmed = [p for p in kept if median * _MARKET_LOW_FACTOR <= p <= median * _MARKET_HIGH_FACTOR]
        if not trimmed or len(trimmed) == len(kept):
            break
        kept = trimmed
    return kept


def _seller_trust(rating: float | None, reviews: int | None) -> tuple[float, str]:
    if rating is None and reviews is None:
        return 0.5, "продавец не проверен (нет данных)"
    reviews_n = reviews or 0
    if reviews_n >= 20 and (rating or 0) >= 4.5:
        return 1.0, f"продавец надёжный: {rating} ★, {reviews_n} отз."
    if reviews_n >= 5 and (rating or 0) >= 4.3:
        return 0.8, f"продавец хороший: {rating} ★, {reviews_n} отз."
    if reviews_n >= 1 and (rating or 0) >= 4.0:
        return 0.6, f"продавец: {rating} ★, {reviews_n} отз."
    if reviews_n == 0:
        return 0.2, "у продавца нет отзывов"
    return 0.3, f"продавец: {rating} ★, {reviews_n} отз."


def build_market(
    prepared: list[tuple[Listing, PhoneConfig | None, Flags]],
    min_samples: int,
) -> dict[str, MarketStats]:
    groups: dict[str, list[tuple[str, int]]] = {}
    configs: dict[str, PhoneConfig] = {}
    for listing, config, flags in prepared:
        if config is None or listing.price < MIN_REAL_PRICE or not _is_clean_for_market(flags):
            continue
        groups.setdefault(config.key, []).append((listing.id, listing.price))
        configs[config.key] = config

    market: dict[str, MarketStats] = {}
    for key, rows in groups.items():
        kept_prices = set(trim_price_outliers([price for _, price in rows]))
        kept_rows = [(lid, price) for lid, price in rows if price in kept_prices]
        if len(kept_rows) >= min_samples:
            market[key] = MarketStats(config=configs[key], prices=kept_rows)
    return market


def analyze_listings(
    listings: Iterable[Listing],
    settings: Settings | None = None,
) -> list[Deal]:
    settings = settings or Settings()
    listings = list(listings)

    prepared: list[tuple[Listing, PhoneConfig | None, Flags]] = []
    for listing in listings:
        config = parse_phone(listing.title, listing.description)
        extra = listing.extra if isinstance(listing.extra, dict) else {}
        flags = extract_flags(listing.title, listing.description, str(extra.get("condition") or ""))
        prepared.append((listing, config, flags))

    market = build_market(prepared, settings.min_samples)
    deals = [_evaluate(listing, config, flags, market, settings) for listing, config, flags in prepared]
    deals.sort(key=lambda d: (TIER_ORDER.get(d.tier, 9), -d.score, d.listing.id))
    return deals


def _evaluate(
    listing: Listing,
    config: PhoneConfig | None,
    flags: Flags,
    market: dict[str, MarketStats],
    settings: Settings,
) -> Deal:
    deal = Deal(listing=listing, config=config, flags=flags, tier="SKIP")

    # --- Жёсткие отсевы -------------------------------------------------------
    if flags.is_accessory:
        deal.skip_reason = "не телефон: аксессуар/запчасть"
        return deal
    if flags.is_fake:
        deal.skip_reason = "реплика/копия — не оригинал"
        return deal
    if flags.is_locked:
        deal.skip_reason = "заблокирован (iCloud/Apple ID/активация) — цена не рыночная"
        return deal
    if flags.is_rental:
        deal.skip_reason = "аренда/прокат — в карточке цена за день, а не продажа"
        return deal
    if flags.is_sold:
        deal.skip_reason = "объявление уже продано"
        return deal
    if flags.exchange_only:
        deal.skip_reason = "только обмен — не продаётся (цена условная)"
        return deal
    if flags.price_bait:
        deal.skip_reason = "цена-приманка — цена в объявлении условная"
        return deal
    if listing.price < MIN_REAL_PRICE:
        deal.flags.price_bait = True
        deal.skip_reason = "цена ниже 1 000 ₽ — условная цена или приманка, не реальная продажа"
        return deal
    if flags.is_parts:
        deal.skip_reason = "дефект/на запчасти — нужна отдельная оценка ремонта"
        return deal
    if config is None:
        deal.skip_reason = "не удалось распознать модель и память"
        return deal
    stats = market.get(config.key)
    if stats is None:
        deal.skip_reason = (
            f"мало данных о рынке для {config.label} "
            f"(нужно ≥{settings.min_samples} чистых объявлений)"
        )
        return deal

    base = stats.median_excluding(listing.id if _is_clean_for_market(flags) else None)
    if base is None or base <= 0:
        deal.skip_reason = "не удалось оценить рынок"
        return deal
    # Цена в объявлении явно не рыночная (указана «в тысячах», ошибка, приманка):
    # такие лоты не показываем как выгодные — иначе в топ попадают «iPhone за 50 ₽».
    if listing.price < base * 0.2:
        deal.flags.price_bait = True
        deal.market_base = round(base, 2)
        deal.skip_reason = (
            f"цена {listing.price:,} ₽ ниже рынка в {base / max(listing.price, 1):.0f} раз — "
            "похоже на приманку или ошибку в цене"
        )
        return deal

    # --- Поправка рынка под состояние ----------------------------------------
    reasons: list[str] = []
    warnings: list[str] = []
    adj = base

    if flags.is_refurb:
        adj *= settings.refurb_mult
        warnings.append(
            f"реф/замена деталей → рынок снижен на {(1 - settings.refurb_mult):.0%}"
        )
    if flags.is_esim_only:
        adj *= settings.esim_only_mult
        warnings.append(
            f"только eSIM → рынок снижен на {(1 - settings.esim_only_mult):.0%}"
        )
    if flags.is_new_sealed:
        adj *= settings.new_sealed_mult
        reasons.append("новый запечатанный (к б/у рынку +12%)")
    if flags.has_box and not flags.is_new_sealed:
        adj *= settings.box_mult
        reasons.append("есть коробка/комплект")

    if flags.battery_pct is not None:
        if flags.battery_pct < 80:
            adj -= settings.battery_replace_cost
            warnings.append(
                f"АКБ {flags.battery_pct}% — заложена замена (−{settings.battery_replace_cost:,.0f} ₽)"
            )
        elif flags.battery_pct < settings.battery_mid_threshold:
            adj -= settings.battery_mid_cost
            warnings.append(
                f"АКБ {flags.battery_pct}% — заложен торг/замена (−{settings.battery_mid_cost:,.0f} ₽)"
            )
        else:
            reasons.append(f"АКБ {flags.battery_pct}%")

    adj = max(adj, 1.0)

    # --- Экономика сделки -----------------------------------------------------
    resale = adj * settings.resale_discount
    sale_fee = resale * settings.sale_fee_rate
    costs = settings.base_costs + sale_fee
    profit = resale - listing.price - costs
    roi = profit / listing.price if listing.price > 0 else 0.0

    deal.market_base = round(base, 2)
    deal.adjusted_market = round(adj, 2)
    deal.resale = round(resale, 2)
    deal.costs = round(costs, 2)
    deal.profit = round(profit, 2)
    deal.roi = round(roi, 4)

    # --- Риски ----------------------------------------------------------------
    risk = 0.0
    ratio = listing.price / adj

    if ratio < 0.45:
        risk += 3.5
        warnings.append(f"цена всего {ratio:.0%} рынка — почти наверняка скам/подвох")
    elif ratio < 0.55:
        risk += 2.5
        warnings.append(f"цена {ratio:.0%} рынка — подозрительно дёшево")
    elif ratio < 0.65:
        risk += 1.0
        warnings.append(f"цена {ratio:.0%} рынка — нужна проверка продавца")

    if flags.prepay_text:
        risk += 2.5
        warnings.append("в тексте предоплата/залог/перевод — типичный признак скама")
    if flags.offplatform_text:
        risk += 0.75
        warnings.append("общение/сделка вне Авито (WhatsApp/Telegram)")

    if listing.seller_reviews is not None:
        if listing.seller_reviews == 0:
            risk += 1.0
            warnings.append("у продавца нет отзывов")
        elif listing.seller_reviews < 3:
            risk += 0.5
            warnings.append(f"мало отзывов: {listing.seller_reviews}")
        if (
            listing.seller_rating is not None
            and listing.seller_reviews >= 3
            and listing.seller_rating < 4.0
        ):
            risk += 0.75
            warnings.append(f"низкий рейтинг продавца: {listing.seller_rating} ★")

    trust, seller_text = _seller_trust(listing.seller_rating, listing.seller_reviews)
    deal.seller_trust = trust
    if trust >= 0.6:
        reasons.append(seller_text)
    elif trust <= 0.3 and listing.seller_reviews != 0:
        warnings.append(seller_text)

    if flags.is_refurb:
        risk += 0.25
    if flags.is_esim_only:
        risk += 0.25

    deal.risk_points = round(risk, 2)
    if risk < 1.0:
        risk_level = "low"
    elif risk < 3.0:
        risk_level = "medium"
    else:
        risk_level = "high"
    deal.risk_level = risk_level

    # --- Причины и скоринг ----------------------------------------------------
    discount = 1.0 - listing.price / adj
    if discount > 0:
        reasons.insert(0, f"цена на {discount:.0%} ниже скорректированного рынка")
    else:
        warnings.append("цена выше скорректированного рынка")

    qualifies = roi >= settings.min_roi and profit >= settings.min_profit
    # Показываем и недорогие лоты с небольшим, но реальным доходом (бюджетные телефоны для перекупа).
    interesting = profit >= 1000 and roi >= 0.04

    if not interesting:
        deal.skip_reason = (
            f"доход ниже порога: прибыль {profit:,.0f} ₽, ROI {roi:.1%} "
            f"(нужно ≥{settings.min_profit:,.0f} ₽ и ≥{settings.min_roi:.0%})"
        )
        deal.tier = "SKIP"
        deal.reasons = reasons
        deal.warnings = warnings
        deal.score = 0.0
        return deal

    if risk_level == "high":
        deal.tier = "RISK"
    elif qualifies:
        deal.tier = "HOT" if risk_level == "low" else "CHECK"
    else:
        deal.tier = "WATCH" if risk_level == "low" else "CHECK"

    score = (
        45.0 * _clamp01(roi / settings.target_roi_for_score)
        + 30.0 * _clamp01(profit / settings.target_profit_for_score)
        + 15.0 * trust
    )
    if flags.has_box:
        score += 2.0
    if flags.battery_pct is not None and flags.battery_pct >= settings.battery_mid_threshold:
        score += 1.0
    if listing.posted_minutes_ago is not None:
        if listing.posted_minutes_ago <= 15:
            score += 5.0
        elif listing.posted_minutes_ago <= 60:
            score += 2.0
        elif listing.posted_minutes_ago > 1440:
            score -= 10.0
        elif listing.posted_minutes_ago > 360:
            score -= 5.0
    score -= 8.0 * risk
    deal.score = round(max(0.0, min(100.0, score)), 1)
    deal.reasons = reasons
    deal.warnings = warnings
    return deal
