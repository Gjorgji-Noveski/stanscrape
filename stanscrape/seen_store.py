"""SQLite store of ads already opened, so later runs only open new ads."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .models import RawAd


class SeenStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS ads (
                site TEXT, ad_id TEXT, url TEXT, verdict TEXT, first_seen TEXT,
                raw_json TEXT, screenshot TEXT, page INTEGER, search_pass TEXT, personal_reject_reason TEXT, PRIMARY KEY (site, ad_id))"""
        )
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(ads)")}
        for col, typ in (("page", "INTEGER"), ("search_pass", "TEXT"), ("personal_reject_reason", "TEXT")):  # migrate older databases
            if col not in cols:
                self.conn.execute(f"ALTER TABLE ads ADD COLUMN {col} {typ}")
        self.conn.commit()

    def seen_ids(self, site: str) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT ad_id FROM ads WHERE site=?", (site,))}

    def add(self, ad: RawAd, verdict: str, screenshot: str | None = None) -> None:
        self.conn.execute(
            """INSERT INTO ads (site, ad_id, url, verdict, first_seen, raw_json, screenshot, page, search_pass)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(site, ad_id) DO UPDATE SET verdict=excluded.verdict,
                 raw_json=excluded.raw_json, screenshot=COALESCE(excluded.screenshot, ads.screenshot),
                 page=excluded.page, search_pass=excluded.search_pass""",
            (ad.site, ad.ad_id, ad.url, verdict, datetime.now().isoformat(timespec="seconds"),
             json.dumps(ad.to_dict(), ensure_ascii=False), screenshot, ad.page, ad.search_pass),
        )
        self.conn.commit()

    def set_personal_reject(self, ad_id: str, reason: str | None) -> int:
        """Mark an ad as personally rejected (reason text) or clear it (None). Returns rows changed."""
        cur = self.conn.execute("UPDATE ads SET personal_reject_reason=? WHERE ad_id=?", (reason, ad_id))
        self.conn.commit()
        return cur.rowcount

    def personal_rejects(self) -> dict[tuple[str, str], str]:
        """{(site, ad_id): reason} for every ad you rejected by hand."""
        q = "SELECT site, ad_id, personal_reject_reason FROM ads WHERE personal_reject_reason IS NOT NULL"
        return {(s, a): r for s, a, r in self.conn.execute(q)}

    def all_ads(self, site: str | None = None) -> list[tuple[RawAd, str | None, str]]:
        q = "SELECT raw_json, screenshot, first_seen FROM ads" + (" WHERE site=?" if site else "")
        rows = self.conn.execute(q, (site,) if site else ())
        return [(RawAd.from_dict(json.loads(r[0])), r[1], r[2]) for r in rows]

    def close(self) -> None:
        self.conn.close()
