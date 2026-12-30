from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .models import Listing
from .scoring import Deal, Settings, analyze_listings

TIER_TITLES = {
    "HOT": "🔥 ГОРЯЧИЕ — можно брать (низкий риск)",
    "CHECK": "🟡 ПРОВЕРИТЬ ВРУЧНУЮ — потенциал есть, но есть риск",
    "RISK": "⛔ РИСК/СКАМ — не отправлять подписчикам без проверки",
    "WATCH": "👀 НАБЛЮДАТЬ — доход ниже порога",
}


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.0f}".replace(",", " ") + " ₽"


def load_listings(path: Path) -> list[Listing]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["listings"] if isinstance(data, dict) else data
    return [Listing.from_dict(row) for row in rows]


def print_deal(deal: Deal, show_skipped: bool) -> None:
    listing = deal.listing
    if deal.tier == "SKIP":
        if show_skipped:
            print(f"  [пропуск] {listing.id}: {listing.title} — {deal.skip_reason}")
        return

    print(f"\n[{deal.tier}] {listing.id} — {deal.config.label if deal.config else '?'}")
    print(f"  {listing.title}")
    print(
        f"  Цена: {_money(listing.price)} | рынок (база): {_money(deal.market_base)} | "
        f"с поправками: {_money(deal.adjusted_market)}"
    )
    print(
        f"  Реалистичная продажа: {_money(deal.resale)} | расходы: {_money(deal.costs)} | "
        f"доход: {_money(deal.profit)} | ROI: {deal.roi:.1%} | скоринг: {deal.score:.0f}/100"
    )
    print(f"  Риск: {deal.risk_level} ({deal.risk_points:.2f} б.)")
    if deal.reasons:
        print("  + " + "; ".join(deal.reasons))
    if deal.warnings:
        print("  ! " + "; ".join(deal.warnings))
    if listing.url:
        print(f"  {listing.url}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Анализ объявлений о телефонах")
    parser.add_argument("input", type=Path, help="JSON-файл с объявлениями")
    parser.add_argument("--all", action="store_true", help="показывать и пропущенные тоже")
    parser.add_argument("--json", action="store_true", help="вывести результат в JSON")
    parser.add_argument("--min-roi", type=float, default=Settings.min_roi)
    parser.add_argument("--min-profit", type=float, default=Settings.min_profit)
    args = parser.parse_args(argv)

    listings = load_listings(args.input)
    settings = Settings(min_roi=args.min_roi, min_profit=args.min_profit)
    deals = analyze_listings(listings, settings)

    if args.json:
        print(json.dumps([d.to_dict() for d in deals], ensure_ascii=False, indent=2))
        return 0

    counts: dict[str, int] = {}
    for deal in deals:
        counts[deal.tier] = counts.get(deal.tier, 0) + 1

    print(f"Проанализировано объявлений: {len(deals)}")
    print("Итог: " + ", ".join(f"{k}={v}" for k, v in counts.items()))

    for tier in ("HOT", "CHECK", "RISK", "WATCH"):
        tier_deals = [d for d in deals if d.tier == tier]
        if not tier_deals:
            continue
        print("\n" + "=" * 78)
        print(TIER_TITLES[tier])
        print("=" * 78)
        for deal in tier_deals:
            print_deal(deal, show_skipped=False)

    skipped = [d for d in deals if d.tier == "SKIP"]
    if skipped:
        print("\n" + "=" * 78)
        print(f"ПРОПУЩЕНО: {len(skipped)}")
        print("=" * 78)
        if args.all:
            for deal in skipped:
                print_deal(deal, show_skipped=True)
        else:
            for deal in skipped:
                print(f"  {deal.listing.id}: {deal.skip_reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
