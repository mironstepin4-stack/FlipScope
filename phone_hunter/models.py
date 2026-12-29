from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Listing:
    """Сырое объявление — то, что отдаёт коллектор (Авито/другой источник)."""

    id: str
    title: str
    price: int
    description: str = ""
    url: str = ""
    city: str = ""
    posted_minutes_ago: float | None = None
    seller_rating: float | None = None
    seller_reviews: int | None = None
    source: str = "demo"
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Listing":
        known = {
            "id",
            "title",
            "price",
            "description",
            "url",
            "city",
            "posted_minutes_ago",
            "seller_rating",
            "seller_reviews",
            "source",
        }
        extra = {k: v for k, v in data.items() if k not in known}
        return cls(
            id=str(data["id"]),
            title=str(data.get("title", "")),
            price=int(data.get("price") or 0),
            description=str(data.get("description", "")),
            url=str(data.get("url", "")),
            city=str(data.get("city", "")),
            posted_minutes_ago=data.get("posted_minutes_ago"),
            seller_rating=data.get("seller_rating"),
            seller_reviews=data.get("seller_reviews"),
            source=str(data.get("source", "demo")),
            extra=extra,
        )
