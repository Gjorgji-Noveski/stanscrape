"""Render the Markdown shortlist."""

from __future__ import annotations

import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from .config import Config
from .criteria import MATCH, REJECT, UNKNOWN
from .results import ResultRow


def _md(s: str | None) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def _price(r: ResultRow) -> str:
    p = r.ev.price
    return f"{p.total:,.0f} €" if p and p.total else "?"


def _area(r: ResultRow) -> str:
    a = r.ev.area
    return f"{a.value:g}" if a and a.value else "?"


def _per_m2(r: ResultRow) -> str:
    p = r.ev.price
    return f"{p.per_m2:,.0f}" if p and p.per_m2 else "?"


def _found(r: ResultRow) -> str:
    """Where the ad was found: 'filtered p3' = page 3 of the price-filtered search."""
    if r.raw.page is None:
        return "?"
    return f"{r.raw.search_pass or 'search'} p{r.raw.page}"


def _snippet(text: str, n: int = 350) -> str:
    t = " ".join(text.split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"


def _table(rows: list[ResultRow], run_dir: Path, with_reason: bool) -> list[str]:
    head = "| # | Ad | Price | m² | €/m² | Location | Published | Found on |" + (" Why |" if with_reason else "")
    sep = "|---|---|---|---|---|---|---|---|" + ("---|" if with_reason else "")
    out = [head, sep]
    for i, r in enumerate(rows, 1):
        line = (f"| {i} | [{_md(r.raw.title)}]({r.raw.url}) | {_price(r)} | {_area(r)} | {_per_m2(r)} "
                f"| {_md(r.raw.location)} | {_md(r.raw.published)} | {_found(r)} |")
        if with_reason:
            line += f" {_md('; '.join(r.ev.reasons))} |"
        out.append(line)
    return out


def _details(rows: list[ResultRow], run_dir: Path) -> list[str]:
    out = []
    for i, r in enumerate(rows, 1):
        out += [f"### {i}. {r.raw.title}", ""]
        out.append(f"- **Link:** {r.raw.url}")
        out.append(f"- **Found on:** {_found(r)}")
        out.append(f"- **Price:** {_price(r)} · **Area:** {_area(r)} m² · **€/m²:** {_per_m2(r)}")
        out.append(f"- **Location:** {r.raw.location or '?'}" + (f" · **Address:** {r.raw.address}" if r.raw.address else ""))
        extra = {k: v for k, v in r.raw.tags.items() if k not in ("Локација", "Адреса", "Површина", "Вид на оглас")}
        if extra:
            out.append("- " + " · ".join(f"**{k}:** {v}" for k, v in extra.items()))
        if r.ev.reasons:
            out.append(f"- **Check:** {'; '.join(r.ev.reasons)}")
        out += ["", f"> {_snippet(r.raw.description)}", ""]
    return out


def write_report(run_dir: Path, rows: list[ResultRow], cfg: Config, stats: dict[str, dict],
                 previous: list[ResultRow] | None = None) -> Path:
    c = cfg.criteria
    matches = sorted([r for r in rows if r.ev.verdict == MATCH], key=lambda r: r.ev.price.total or 0)
    unknown = [r for r in rows if r.ev.verdict == UNKNOWN]
    rejects = [r for r in rows if r.ev.verdict == REJECT]

    lines = [
        f"# Apartment shortlist — {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"**Criteria:** {c.min_area:g}–{c.max_area:g} m² · {c.min_price:,.0f}–{c.max_price:,.0f} €  ",
        f"**Excluded municipalities:** {', '.join(cfg.exclude_municipalities) or '—'}  ",
        f"**Excluded words:** {', '.join(cfg.exclude_words) or '—'}",
        "",
        f"New ads opened this run: **{len(rows)}** → **{len(matches)} matches**, "
        f"{len(unknown)} need a look, {len(rejects)} rejected.",
        "",
    ]
    for site, st in stats.items():
        pages = sum(v for k, v in st.items() if k.startswith("stanscrape/") and k.endswith("/pages"))
        skipped = sum(v for k, v in st.items() if k.startswith("stanscrape/skipped_on_listing/"))
        lines.append(f"- `{site}`: {pages} result pages scanned, {skipped} ads skipped from the result list, "
                     f"{st.get('stanscrape/ads_opened', 0)} ads opened.")
    lines.append("")

    lines += ["## Matches", ""]
    lines += (_table(matches, run_dir, False) + [""] + _details(matches, run_dir)) if matches else ["_No new matches._", ""]

    if cfg.include_unknown:
        lines += ["## Needs a look", "",
                  "Area or price could not be read with confidence, or the ad lists several units.", ""]
        lines += _table(unknown, run_dir, True) if unknown else ["_None._"]
        lines.append("")

    if previous:
        prev = sorted([r for r in previous if r.ev.verdict == MATCH], key=lambda r: r.ev.price.total or 0)
        lines += ["## Previously seen ads that match the current criteria", "",
                  "Opened in earlier runs; they may already be sold or removed.", ""]
        lines += _table(prev, run_dir, False) if prev else ["_None._"]
        lines.append("")

    if rejects:
        def cat(r):
            reason = r.ev.reasons[0] if r.ev.reasons else "other"
            return re.sub(r"[\d.,]+.*$", "", reason.split(":")[0]).strip(" ,") or reason
        cats = Counter(cat(r) for r in rejects)
        lines += ["## Rejected after opening", ""]
        lines += [f"- {k}: {v}" for k, v in cats.most_common()]
        lines.append("")

    path = run_dir / "shortlist.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
