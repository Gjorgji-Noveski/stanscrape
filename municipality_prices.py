"""EUR/m² per Skopje municipality from data/seen.sqlite. Run: uv run python municipality_prices.py"""
import json, re, sqlite3, statistics as st
from collections import defaultdict

MKD_PER_EUR = 61.5
BAND = (500, 6000)  # same €/m² sanity band as config; drops placeholder prices (1 €) and per-m² values entered as totals
rows = defaultdict(list)
for (raw,) in sqlite3.connect("data/seen.sqlite").execute("select raw_json from ads"):
    ad = json.loads(raw)
    price, cur = ad.get("listed_price"), ad.get("listed_currency")
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*m2\s*", ad.get("area_text") or "")  # skip multi-area ads
    if not (price and m and cur in ("EUR", "MKD")):
        continue
    eur = price / MKD_PER_EUR if cur == "MKD" else price
    area = float(m[1].replace(",", "."))
    if BAND[0] <= eur / area <= BAND[1]:
        rows[ad["location_slug"]].append(eur / area)

print(f"{'municipality':<18}{'ads':>5}{'avg €/m²':>10}{'median €/m²':>13}")
for slug, v in sorted(rows.items(), key=lambda kv: -len(kv[1])):
    print(f"{slug:<18}{len(v):>5}{st.mean(v):>10,.0f}{st.median(v):>13,.0f}")
