"""Decide whether an ad is a match, needs a manual look, or is rejected."""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config
from .extract import AreaInfo, PriceInfo, extract_area, extract_price
from .models import RawAd
from .textnorm import find_terms, normalize

MATCH, UNKNOWN, REJECT = "match", "unknown", "reject"


@dataclass
class Evaluation:
    verdict: str
    reasons: list[str] = field(default_factory=list)
    area: AreaInfo | None = None
    price: PriceInfo | None = None


def _in(v: float, lo: float, hi: float) -> bool:
    return lo <= v <= hi


def evaluate(ad: RawAd, cfg: Config) -> Evaluation:
    c = cfg.criteria
    reasons: list[str] = []

    # Only the ad's own fields are inspected -- never related ads / page chrome.
    own_text = " \n".join(filter(None, [ad.title, ad.description, ad.address, ad.location]))

    if ad.location_slug and ad.location_slug.lower() in cfg.exclude_municipalities:
        return Evaluation(REJECT, [f"excluded municipality: {ad.location_slug}"])
    hits = find_terms(own_text, cfg.exclude_words)
    if hits:
        return Evaluation(REJECT, [f"excluded word: {', '.join(hits)}"])
    # Rental words only in the title: descriptions often say "good for renting out".
    hits = find_terms(ad.title, cfg.reject_words)
    if hits:
        return Evaluation(REJECT, [f"not a sale (rental?): {', '.join(hits)}"])

    area = extract_area(ad.area_text, ad.title, ad.description)
    price = extract_price(
        ad.listed_price, ad.listed_currency, ad.title, ad.description, area.value,
        mkd_per_eur=cfg.mkd_per_eur, per_m2_band=cfg.per_m2_band,
    )

    # Multi-unit developer ads: one listing, several flats.
    if area.multi_unit:
        fitting = [a for a in area.candidates if _in(a, c.min_area, c.max_area)]
        if not fitting:
            return Evaluation(REJECT, [f"multi-unit, no unit in area range ({_fmt(area.candidates)} m²)"], area, price)
        if price.total is not None and price.source != "per_m2 x area" and price.total > c.max_price * 1.5:
            return Evaluation(REJECT, [f"multi-unit, price {price.total:,.0f} € too high"], area, price)
        return Evaluation(UNKNOWN, [f"multiple units: {_fmt(area.candidates)} m² - check which fit"], area, price)

    if area.value is not None and not _in(area.value, c.min_area, c.max_area):
        return Evaluation(REJECT, [f"area {area.value:g} m² out of range"], area, price)
    if price.total is not None and not _in(price.total, c.min_price, c.max_price):
        return Evaluation(REJECT, [f"price {price.total:,.0f} € out of range"], area, price)
    if price.total is None and price.per_m2 is not None:
        # €/m² known but no area: reject only if no area in range could fit.
        if price.per_m2 * c.min_area > c.max_price or price.per_m2 * c.max_area < c.min_price:
            return Evaluation(REJECT, [f"{price.per_m2:,.0f} €/m² cannot fit price range"], area, price)

    if area.value is None:
        reasons.append("no area found")
    if price.total is None:
        reasons.append("no price found" + (f" ({price.note})" if price.note else ""))
    if reasons:
        return Evaluation(UNKNOWN, reasons, area, price)

    if price.source == "per_m2 x area":
        reasons.append(f"price derived: {price.note}")
    elif price.source == "description":
        reasons.append("price taken from description")
    if area.source != "tag":
        reasons.append(f"area taken from {area.source}")
    return Evaluation(MATCH, reasons, area, price)


def _fmt(vals: list[float]) -> str:
    return ", ".join(f"{v:g}" for v in sorted(vals))


def text_excluded(text: str, cfg: Config) -> list[str]:
    """Exclude-word hits for listing-card titles (cheap pre-filter)."""
    return find_terms(normalize(text), cfg.exclude_words + cfg.reject_words)
