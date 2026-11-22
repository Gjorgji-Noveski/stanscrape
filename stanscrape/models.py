"""Site-agnostic data passed between site adapters, the spider and the report."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ListingCard:
    """One ad as seen on a search-results page (cheap pre-filter data)."""

    ad_id: str
    url: str
    title: str
    list_price: float | None  # numeric value shown on the card, None if empty
    list_currency: str | None  # "EUR" / "MKD" / None
    municipality: str | None  # site slug, e.g. "kisela-voda"


@dataclass
class RawAd:
    """Everything a site adapter extracts from one ad page."""

    site: str
    ad_id: str
    url: str
    title: str
    description: str
    tags: dict[str, str] = field(default_factory=dict)
    area_text: str | None = None  # structured area field, e.g. "40 m2"
    listed_price: float | None = None
    listed_currency: str | None = None
    location: str | None = None  # human readable, e.g. "Кисела Вода, Скопjе"
    location_slug: str | None = None  # e.g. "kisela-voda"
    address: str | None = None
    published: str | None = None
    page: int | None = None  # search-results page number the ad was found on
    search_pass: str | None = None  # "filtered" or "safety_net"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "RawAd":
        return cls(**d)
