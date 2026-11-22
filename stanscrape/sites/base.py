"""Interface every site adapter implements. Add a site = add one adapter module."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from scrapy.http import Response

from ..config import Criteria
from ..models import ListingCard, RawAd


class SiteAdapter(ABC):
    name: str = ""
    # CSS selector that exists on a real (non-challenge) ad page; used for screenshots.
    ad_ready_selector: str = "body"

    def __init__(self, site_cfg: dict[str, Any]):
        self.cfg = site_cfg

    @abstractmethod
    def search_passes(self, criteria: Criteria) -> list[tuple[str, str, int | None]]:
        """[(pass_name, first_page_url, max_pages)]. pass_name is 'filtered' or 'safety_net'."""

    @abstractmethod
    def page_url(self, first_page_url: str, page: int) -> str: ...

    @abstractmethod
    def has_next_page(self, response: Response, page: int) -> bool: ...

    @abstractmethod
    def parse_listing(self, response: Response) -> list[ListingCard]: ...

    @abstractmethod
    def parse_ad(self, response: Response) -> RawAd: ...

    def is_challenge(self, response: Response) -> bool:
        """True when the site served an anti-bot / loading page instead of content."""
        return response.status in (429, 503)

    def screenshot_cleanup_js(self) -> str | None:
        """Optional JS run before the screenshot (e.g. hide cookie banners)."""
        return None
