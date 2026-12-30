"""EUR/m² per Skopje municipality from data/seen.sqlite. Run: uv run python municipality_prices.py

Prints two tables: the €/m² spread per municipality (min, quartiles, max), and the
median €/m² of new vs used apartments per municipality.
"""
import json, re, sqlite3, statistics as st
from collections import defaultdict

MKD_PER_EUR = 61.5
BAND = (500, 6000)  # same €/m² sanity band as config; drops placeholder prices (1 €) and per-m² values entered as totals
rows = defaultdict(list)       # slug -> [€/m²]
by_cond = defaultdict(list)    # (slug, "new" | "used") -> [€/m²]
for (raw,) in sqlite3.connect("data/seen.sqlite").execute("select raw_json from ads"):
    ad = json.loads(raw)
    price, cur = ad.get("listed_price"), ad.get("listed_currency")
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*m2\s*", ad.get("area_text") or "")  # skip multi-area ads
    if not (price and m and cur in ("EUR", "MKD")):
        continue
    eur = price / MKD_PER_EUR if cur == "MKD" else price
    per_m2 = eur / float(m[1].replace(",", "."))
    if not BAND[0] <= per_m2 <= BAND[1]:
        continue
    slug = ad["location_slug"]
    rows[slug].append(per_m2)
    cond = (ad.get("tags") or {}).get("Состојба") or ""
    if cond == "Ново":
        by_cond[slug, "new"].append(per_m2)
    elif cond.startswith("Користено"):
        by_cond[slug, "used"].append(per_m2)


def quartiles(v):
    """(p25, median, p75); with one value all three are that value."""
    return tuple(st.quantiles(v, n=4, method="inclusive")) if len(v) > 1 else (v[0],) * 3


order = sorted(rows, key=lambda s: -len(rows[s]))

print("€/m² spread — half of the ads fall between p25 and p75")
print(f"{'municipality':<18}{'ads':>5}{'min':>8}{'p25':>8}{'median':>8}{'p75':>8}{'max':>8}{'avg':>8}")
for slug in order:
    v = rows[slug]
    p25, med, p75 = quartiles(v)
    print(f"{slug:<18}{len(v):>5}{min(v):>8,.0f}{p25:>8,.0f}{med:>8,.0f}{p75:>8,.0f}{max(v):>8,.0f}{st.mean(v):>8,.0f}")

print("\nMedian €/m² by condition (ads without a condition tag are left out)")
print(f"{'municipality':<18}{'new ads':>8}{'new':>8}{'used ads':>9}{'used':>8}")
for slug in order:
    new, used = by_cond[slug, "new"], by_cond[slug, "used"]
    fmt = lambda v: f"{st.median(v):>8,.0f}" if v else f"{'-':>8}"
    print(f"{slug:<18}{len(new):>8}{fmt(new)}{len(used):>9}{fmt(used)}")
