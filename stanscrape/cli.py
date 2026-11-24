"""Command line entry point: `uv run stanscrape --min-area 45 --max-area 80 ...`."""

from __future__ import annotations

import argparse
from datetime import datetime

from scrapy.crawler import CrawlerProcess

from .config import load_config
from .criteria import evaluate
from .report import write_report
from .results import ResultRow, Results
from .seen_store import SeenStore
from .settings import build_settings
from .sites import SITES
from .spiders.apartments import ApartmentSpider


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Scrape apartment ads into a Markdown shortlist.")
    ap.add_argument("--min-area", type=float, help="minimum m² (overrides config.yaml)")
    ap.add_argument("--max-area", type=float, help="maximum m²")
    ap.add_argument("--min-price", type=float, help="minimum price in EUR")
    ap.add_argument("--max-price", type=float, help="maximum price in EUR")
    ap.add_argument("--config", default="config.yaml", help="path to config.yaml")
    ap.add_argument("--site", action="append", help=f"site(s) to scrape (default: all enabled). Known: {', '.join(SITES)}")
    ap.add_argument("--full", action="store_true", help="ignore the seen-store and re-open every candidate ad")
    ap.add_argument("--all-matches", action="store_true",
                    help="also list ads from earlier runs that match the current criteria")
    ap.add_argument("--reject", nargs=2, metavar=("AD_ID", "REASON"),
                    help="mark an already-seen ad as personally rejected, with your reason, then exit")
    ap.add_argument("--unreject", metavar="AD_ID", help="clear a personal rejection, then exit")
    ap.add_argument("--log-level", default="INFO")
    args = ap.parse_args(argv)

    cfg = load_config(args.config, {
        "min_area": args.min_area, "max_area": args.max_area,
        "min_price": args.min_price, "max_price": args.max_price,
    })

    if args.reject or args.unreject:
        store = SeenStore(cfg.data_dir / "seen.sqlite")
        ad_id, reason = args.reject if args.reject else (args.unreject, None)
        n = store.set_personal_reject(ad_id, reason)
        store.close()
        raise SystemExit(f"Ad {ad_id}: " + (("personal rejection " + ("saved." if reason else "cleared.")) if n
                                            else "not found in the database (it must have been opened in a run)."))

    sites = args.site or [n for n, sc in cfg.sites.items() if (sc or {}).get("enabled", True)]
    unknown = [s for s in sites if s not in SITES]
    if unknown:
        raise SystemExit(f"Unknown site(s): {', '.join(unknown)}. Known: {', '.join(SITES)}")

    run_dir = cfg.output_dir / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    store = SeenStore(cfg.data_dir / "seen.sqlite")
    results = Results()
    previously_seen = {s: store.seen_ids(s) for s in sites}

    process = CrawlerProcess(build_settings(cfg.download_delay, args.log_level))
    for name in sites:
        adapter = SITES[name](cfg.sites.get(name) or {})
        process.crawl(ApartmentSpider, adapter=adapter, cfg=cfg, store=store, results=results,
                      run_dir=run_dir, full=args.full)
    process.start()

    previous = None
    if args.all_matches:
        this_run = {(r.raw.site, r.raw.ad_id) for r in results.rows}
        previous = [
            ResultRow(raw, evaluate(raw, cfg), new=False, first_seen=first)
            for s in sites for raw, shot, first in store.all_ads(s)
            if raw.ad_id in previously_seen[s] and (s, raw.ad_id) not in this_run
        ]
    rejected = store.personal_rejects()
    hidden = [r for r in results.rows if (r.raw.site, r.raw.ad_id) in rejected]
    results.rows = [r for r in results.rows if (r.raw.site, r.raw.ad_id) not in rejected]
    if previous:
        previous = [r for r in previous if (r.raw.site, r.raw.ad_id) not in rejected]
    path = write_report(run_dir, results.rows, cfg, results.stats, previous)
    bad = store.conn.execute(
        "SELECT site, status, reason FROM site_runs WHERE run_id=? AND status!='ok'", (run_dir.name,)).fetchall()
    store.close()
    for site, status, reason in bad:
        print(f"WARNING: {site} {status}: {reason}")
    if hidden:
        print(f"{len(hidden)} re-opened ad(s) hidden because you rejected them personally.")
    print(f"\nShortlist written to: {path}")


if __name__ == "__main__":
    main()
