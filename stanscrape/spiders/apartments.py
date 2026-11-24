"""One generic spider; all site specifics come from the SiteAdapter."""

from __future__ import annotations

from pathlib import Path

import scrapy
from scrapy.spidermiddlewares.httperror import HttpError
from scrapy.downloadermiddlewares.retry import get_retry_request

from ..config import Config
from ..criteria import evaluate, text_excluded
from ..extract import extract_area
from ..models import ListingCard
from ..results import Results
from ..seen_store import SeenStore
from ..sites.base import SiteAdapter


class ApartmentSpider(scrapy.Spider):
    name = "apartments"

    def __init__(self, adapter: SiteAdapter, cfg: Config, store: SeenStore, results: Results,
                 run_dir: Path, full: bool = False, **kwargs):
        super().__init__(name=f"apartments-{adapter.name}", **kwargs)
        self.adapter, self.cfg, self.store, self.results = adapter, cfg, store, results
        self.run_dir, self.full = run_dir, full
        self.seen = set() if full else store.seen_ids(adapter.name)
        self.queued: set[str] = set()
        self.failures: list[str] = []  # reasons of requests given up on in this run
        self.stop_after_seen_pages = int(adapter.cfg.get("stop_after_seen_pages", 3))

    # ------------------------------------------------------------ listing ----
    async def start(self):
        for pass_name, first_url, max_pages in self.adapter.search_passes(self.cfg.criteria):
            yield scrapy.Request(
                first_url, callback=self.parse_listing, errback=self.request_failed, priority=-10,
                meta={"pass": pass_name, "first": first_url, "page": 1, "max_pages": max_pages, "streak": 0},
            )

    def parse_listing(self, response):
        if self.adapter.is_challenge(response):
            yield from self._retry(response, "listing challenge")
            return
        m = response.meta
        stats = self.crawler.stats
        stats.inc_value(f"stanscrape/{m['pass']}/pages")
        cards = self.adapter.parse_listing(response)
        unseen = 0
        for card in cards:
            if card.ad_id not in self.seen:
                unseen += 1
            if card.ad_id in self.queued or card.ad_id in self.seen:
                continue
            reason = self._prefilter(card)
            if reason:
                stats.inc_value(f"stanscrape/skipped_on_listing/{reason}")
                continue
            self.queued.add(card.ad_id)
            stats.inc_value("stanscrape/ads_opened")
            yield scrapy.Request(card.url, callback=self.parse_ad, errback=self.request_failed,
                                 meta={"card": card, "page": m["page"], "pass": m["pass"]})

        streak = 0 if unseen else m["streak"] + 1
        if not self.full and streak >= self.stop_after_seen_pages:
            self.logger.info("%s: %d pages in a row with only already-seen ads, stopping this pass", m["pass"], streak)
            return
        page, max_pages = m["page"], m["max_pages"]
        if self.adapter.has_next_page(response, page) and (max_pages is None or page < int(max_pages)):
            yield scrapy.Request(
                self.adapter.page_url(m["first"], page + 1), callback=self.parse_listing,
                errback=self.request_failed, priority=-10,
                meta={**{k: m[k] for k in ("pass", "first", "max_pages")}, "page": page + 1, "streak": streak},
            )

    def _prefilter(self, card: ListingCard) -> str | None:
        """Cheap checks on the search-results card. Returns a skip reason or None (= open the ad)."""
        c, (lo, hi) = self.cfg.criteria, self.cfg.per_m2_band
        if card.municipality and card.municipality in self.cfg.exclude_municipalities:
            return "municipality"
        if text_excluded(card.title, self.cfg):
            return "title_word"
        title_area = extract_area(None, card.title, "")
        if (title_area.value and not title_area.multi_unit and len(title_area.candidates) == 1
                and not c.min_area <= title_area.value <= c.max_area):
            return "title_area"
        if card.list_price is None:
            return None  # no price shown: must look inside
        eur = card.list_price / self.cfg.mkd_per_eur if card.list_currency == "MKD" else card.list_price
        if eur < lo:
            return None  # placeholder (1 EUR / 1 MKD) -> real price is in the description
        if eur < hi:  # looks like €/m²
            fits = eur * c.min_area <= c.max_price and eur * c.max_area >= c.min_price
            return None if fits else "price_per_m2"
        return None if c.min_price <= eur <= c.max_price else "price"

    # ----------------------------------------------------------------- ads ----
    def parse_ad(self, response):
        if self.adapter.is_challenge(response):
            yield from self._retry(response, "ad challenge")
            return
        raw = self.adapter.parse_ad(response)
        raw.page, raw.search_pass = response.meta.get("page"), response.meta.get("pass")
        ev = evaluate(raw, self.cfg)
        self.crawler.stats.inc_value(f"stanscrape/verdict/{ev.verdict}")
        yield {"raw": raw, "ev": ev}

    def _retry(self, response, reason):
        req = get_retry_request(response.request, spider=self, reason=reason, max_retry_times=5)
        if req is not None:
            yield req
        else:
            self.logger.error("Gave up on %s (%s)", response.url, reason)
            self._record_failure(response.request, f"{reason}: gave up after 5 retries (HTTP {response.status})")

    def request_failed(self, failure):
        """Errback: network errors, timeouts, non-retryable HTTP errors (403, 404, ...)."""
        if failure.check(HttpError):
            reason = f"HTTP {failure.value.response.status}"
        else:
            reason = f"{failure.type.__name__}: {failure.getErrorMessage()}"[:300]
        self.logger.error("Request failed %s (%s)", failure.request.url, reason)
        self._record_failure(failure.request, reason)

    def _record_failure(self, request, reason: str) -> None:
        kind = "ad" if request.callback == self.parse_ad else "listing"
        self.failures.append(f"{kind} {request.url}: {reason}")
        self.store.add_failure(self.run_dir.name, self.adapter.name, request.url, kind, reason)
