"""Scrapy settings. Polite by design: one request at a time, >= 2 s apart."""

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)


def abort_third_party(request) -> bool:
    """Screenshots: load only the site itself (and its image CDN), not ads/trackers/fonts."""
    from urllib.parse import urlparse

    host = urlparse(request.url).hostname or ""
    if request.resource_type in ("media", "font", "websocket"):
        return True
    return not any(host == d or host.endswith("." + d) for d in FIRST_PARTY_DOMAINS)


# Domains a screenshot may load from. Add a site's domains here when adding an adapter.
FIRST_PARTY_DOMAINS = ("pazar3.mk",)


def build_settings(download_delay: float = 2.0, log_level: str = "INFO") -> dict:
    return {
        "USER_AGENT": BROWSER_UA,
        "ROBOTSTXT_OBEY": False,
        "DEFAULT_REQUEST_HEADERS": {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "mk,en;q=0.8",
        },
        "COOKIES_ENABLED": True,
        "CONCURRENT_REQUESTS": 1,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "DOWNLOAD_DELAY": download_delay,
        "DOWNLOAD_DELAY_JITTER": 0,  # no randomisation: never go below the 2 s floor
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": download_delay,
        "AUTOTHROTTLE_MAX_DELAY": 30,
        "AUTOTHROTTLE_TARGET_CONCURRENCY": 1.0,
        "RETRY_ENABLED": True,
        "RETRY_TIMES": 5,
        "RETRY_HTTP_CODES": [429, 500, 502, 503, 504, 522, 524, 408],
        "HTTPERROR_ALLOWED_CODES": [503],  # let the spider see challenge pages and retry them itself
        "ITEM_PIPELINES": {"stanscrape.results.CollectPipeline": 100},
        "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
            "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
        },
        "PLAYWRIGHT_BROWSER_TYPE": "chromium",
        "PLAYWRIGHT_LAUNCH_OPTIONS": {"headless": True},
        "PLAYWRIGHT_CONTEXTS": {"default": {"viewport": {"width": 1280, "height": 900}, "user_agent": BROWSER_UA}},
        "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT": 45_000,
        "PLAYWRIGHT_ABORT_REQUEST": abort_third_party,
        "LOG_LEVEL": log_level,
        "TELNETCONSOLE_ENABLED": False,
    }
