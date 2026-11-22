"""pazar3.mk adapter: all pazar3-specific URLs and selectors live here."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from scrapy.http import Response
from w3lib.url import add_or_replace_parameter

from ..config import Criteria
from ..models import ListingCard, RawAd
from .base import SiteAdapter

DEFAULT_START = "https://www.pazar3.mk/oglasi/zivealista/stanovi/prodazba/skopje"


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _parse_list_price(text: str) -> tuple[float | None, str | None]:
    """'112 000 ЕУР' -> (112000, 'EUR'); '1 МКД' -> (1, 'MKD'); '' -> (None, None)."""
    t = _clean(text)
    m = re.match(r"([\d\s.,]+)\s*(\S+)?", t)
    if not m or not re.search(r"\d", m.group(1)):
        return None, None
    value = float(re.sub(r"[^\d]", "", m.group(1)))
    cur = (m.group(2) or "").upper()
    currency = "MKD" if cur.startswith(("МКД", "MKD", "ДЕН")) else "EUR"
    return value, currency


def _municipality_from_ad_path(path: str) -> str | None:
    # /oglas/zivealista/stanovi/prodazba/skopje/<municipality>/<slug>/<id>
    parts = [p for p in urlparse(path).path.split("/") if p]
    return parts[-3].lower() if len(parts) >= 4 else None


class Pazar3Adapter(SiteAdapter):
    name = "pazar3"
    ad_ready_selector = "div.description-area"

    def search_passes(self, criteria: Criteria):
        start = self.cfg.get("start_url", DEFAULT_START)
        margin = float(self.cfg.get("price_margin", 0.10))
        filtered = add_or_replace_parameter(start, "PriceFrom", str(int(criteria.min_price * (1 - margin))))
        filtered = add_or_replace_parameter(filtered, "PriceTo", str(int(criteria.max_price * (1 + margin))))
        passes = [("filtered", filtered, self.cfg.get("max_pages"))]
        safety = int(self.cfg.get("safety_net_pages", 30))
        if safety > 0:
            passes.append(("safety_net", start, safety))
        return passes

    def page_url(self, first_page_url: str, page: int) -> str:
        return first_page_url if page == 1 else add_or_replace_parameter(first_page_url, "Page", str(page))

    def has_next_page(self, response: Response, page: int) -> bool:
        return bool(response.css(f'a[href*="Page={page + 1}"]'))

    def parse_listing(self, response: Response) -> list[ListingCard]:
        cards: dict[str, ListingCard] = {}
        for row in response.css("div.row-listing[data-product-id]"):
            ad_id = row.attrib["data-product-id"]
            link = row.css("h2 a.Link_vis")
            href = link.attrib.get("href") if link else None
            if not href or ad_id in cards:
                continue
            price, cur = _parse_list_price(row.css("p.list-price::text").get(""))
            cards[ad_id] = ListingCard(
                ad_id=ad_id,
                url=response.urljoin(href),
                title=_clean(link.attrib.get("title") or link.css("::text").get()),
                list_price=price,
                list_currency=cur,
                municipality=_municipality_from_ad_path(href),
            )
        return list(cards.values())

    def parse_ad(self, response: Response) -> RawAd:
        tags: dict[str, str] = {}
        loc_slug = None
        for a in response.css("div.tags-area a.tag-item"):
            label = _clean(a.css("span::text").get()).rstrip(":")
            value = _clean("".join(a.css("bdi ::text, b ::text").getall()))
            if not label:
                continue
            tags[label] = value
            if label == "Локација":
                loc_slug = urlparse(a.attrib.get("href", "")).path.rstrip("/").rsplit("/", 1)[-1].lower() or None

        # Description: only the ad's own description block (not related ads further down).
        desc_parts = response.xpath('(//div[contains(@class,"description-area")])[1]/span[1]//text()').getall()
        description = "\n".join(p.strip() for p in desc_parts if p.strip())

        price = response.css("span.new-price bdi.format-money-int::attr(value)").get()
        currency = response.css("span.new-price > span::text").get()
        ad_id = urlparse(response.url).path.rstrip("/").rsplit("/", 1)[-1]

        return RawAd(
            site=self.name,
            ad_id=ad_id,
            url=response.url,
            title=_clean(response.css("h1.ci-text-base ::text").get()),
            description=description,
            tags=tags,
            area_text=tags.get("Површина"),
            listed_price=float(price) if price else None,
            listed_currency=("MKD" if _clean(currency).upper().startswith(("МКД", "MKD")) else "EUR") if price else None,
            location=tags.get("Локација"),
            location_slug=loc_slug or _municipality_from_ad_path(response.url),
            address=tags.get("Адреса"),
            published=_clean(response.css("bdi.published-date::text").get()) or None,
        )

    def is_challenge(self, response: Response) -> bool:
        if response.status in (429, 503):
            return True
        # 200 "loading" interstitial: meta refresh, no content
        return b'http-equiv="refresh"' in response.body[:3000] and not response.css(
            "h1.ci-text-base, div.row-listing"
        )

    def screenshot_cleanup_js(self) -> str:
        # Hide sticky headers, cookie/app banners and modals so the full-page shot is clean.
        return """() => {
            for (const sel of ['.modal', '.modal-backdrop', '#onetrust-banner-sdk', '.fc-consent-root',
                               '.cookie', '[id*="cookie"]', '.app-banner', '.smartbanner']) {
                document.querySelectorAll(sel).forEach(e => e.style.display = 'none');
            }
            document.querySelectorAll('img.lazyload[data-src]').forEach(i => { i.src = i.dataset.src; });
        }"""
