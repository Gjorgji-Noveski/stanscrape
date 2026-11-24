"""Collects evaluated ads during a run (shared by all site spiders) + the item pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field

from .criteria import Evaluation
from .models import RawAd


@dataclass
class ResultRow:
    raw: RawAd
    ev: Evaluation
    new: bool = True
    first_seen: str | None = None


@dataclass
class Results:
    rows: list[ResultRow] = field(default_factory=list)
    stats: dict[str, dict] = field(default_factory=dict)  # per site scrapy stats


class CollectPipeline:
    """Persists every evaluated ad to the seen-store and adds it to the run results."""

    def __init__(self, crawler):
        self.crawler = crawler

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    def process_item(self, item):
        spider = self.crawler.spider
        spider.store.add(item["raw"], item["ev"].verdict)
        spider.results.rows.append(ResultRow(item["raw"], item["ev"]))
        return item

    def close_spider(self):
        spider = self.crawler.spider
        stats = dict(spider.crawler.stats.get_stats())
        spider.results.stats[spider.adapter.name] = stats
        pages = sum(v for k, v in stats.items() if k.startswith("stanscrape/") and k.endswith("/pages"))
        failed = len(spider.failures)
        if pages == 0:
            status, reason = "failed", spider.failures[0] if failed else "no search-result page could be loaded"
        elif failed:
            status, reason = "partial", f"{failed} request(s) failed; first: {spider.failures[0]}"
        else:
            status, reason = "ok", None
        spider.store.add_site_run(spider.run_dir.name, spider.adapter.name, status, reason,
                                  pages, stats.get("stanscrape/ads_opened", 0), failed)
