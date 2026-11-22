"""Collects evaluated ads during a run (shared by all site spiders) + the item pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .criteria import Evaluation
from .models import RawAd


@dataclass
class ResultRow:
    raw: RawAd
    ev: Evaluation
    screenshot: Path | None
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
        spider.store.add(item["raw"], item["ev"].verdict, str(item["screenshot"]) if item["screenshot"] else None)
        spider.results.rows.append(ResultRow(item["raw"], item["ev"], item["screenshot"]))
        return item

    def close_spider(self):
        spider = self.crawler.spider
        spider.results.stats[spider.adapter.name] = dict(spider.crawler.stats.get_stats())
