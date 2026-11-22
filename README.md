# stanscrape

Scrapes apartment-for-sale ads (pazar3.mk for now) and writes a Markdown shortlist.

## Setup
```bash
uv sync
uv run playwright install chromium
```

## Run
```bash
uv run stanscrape --min-area 45 --max-area 80 --min-price 60000 --max-price 130000
```
Output: `output/<timestamp>/shortlist.md`.

Flags: `--full` (ignore ads seen in earlier runs), `--all-matches` (also list earlier matches that fit the
current criteria), `--site pazar3`, `--config path.yaml`.

Personal rejections: `uv run stanscrape --reject 9166796 "too noisy, main road"` stores your reason in the
`personal_reject_reason` column of `data/seen.sqlite` (`--unreject 9166796` clears it). Rejected ads are left out of
the shortlist, including with `--full` and `--all-matches`. The reason survives re-runs. You can also edit the
column directly in any SQLite tool.

Exclusions (municipalities, words such as `ченто`) and other settings live in `config.yaml`.

## How it works
1. **Filtered pass:** walks the site's own search with a price filter (±10%).
2. **Safety-net pass:** walks the newest unfiltered pages, opening only ads the price filter would hide:
   no price, `1 ЕУР`/`1 МКД` placeholders, or prices per m².
3. Before opening an ad, cards are skipped if they are in an excluded municipality, have an excluded word or a
   clearly out-of-range area in the title, or have a price outside the range.
4. Each opened ad's own title/description/tags (never the "similar ads" at the bottom) are normalised to
   Latin (м→m, ЕУР→eur, Ченто→chento) and area/price are extracted. That covers €/m² pricing, prices only in
   the description, and multi-unit ads (these go under *Needs a look*).
5. Ads already opened are stored in `data/seen.sqlite`, so the next run only opens new ones.

The crawler sends one request at a time, at least 2 s apart.

## Adding a site
Write `stanscrape/sites/<name>.py` implementing `SiteAdapter` (`sites/base.py`), register it in
`sites/__init__.py`, add its domain to `FIRST_PARTY_DOMAINS` in `settings.py` and a `sites:` entry in
`config.yaml`. Extraction, criteria, the spider and the report are shared.

## Tests
`uv run pytest`. The fixtures in `tests/fixtures/` are real pazar3 pages covering each layout quirk found.
