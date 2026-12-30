"""EUR/m² per Skopje municipality from data/seen.sqlite.

  uv run python municipality_prices.py                  # €/m² spread table for all municipalities
  uv run python municipality_prices.py gorce-petrov     # every ad there, cheapest €/m² first, with its quartile
  uv run python municipality_prices.py gorce-petrov -q 1  # only the cheapest quarter (Q1 = min..p25, Q4 = p75..max)
"""
import argparse, json, re, sqlite3, statistics as st
from collections import defaultdict

MKD_PER_EUR = 61.5
BAND = (500, 6000)  # same €/m² sanity band as config; drops placeholder prices (1 €) and per-m² values entered as totals

ads = defaultdict(list)  # slug -> [dict(per_m2, eur, area, cond, url, title)]
for (raw,) in sqlite3.connect("data/seen.sqlite").execute("select raw_json from ads"):
    ad = json.loads(raw)
    price, cur = ad.get("listed_price"), ad.get("listed_currency")
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*m2\s*", ad.get("area_text") or "")  # skip multi-area ads
    if not (price and m and cur in ("EUR", "MKD")):
        continue
    eur = price / MKD_PER_EUR if cur == "MKD" else price
    area = float(m[1].replace(",", "."))
    if not BAND[0] <= eur / area <= BAND[1]:
        continue
    cond = (ad.get("tags") or {}).get("Состојба") or ""
    cond = "new" if cond == "Ново" else "used" if cond.startswith("Користено") else "-"
    ads[ad["location_slug"]].append(dict(per_m2=eur / area, eur=eur, area=area, cond=cond,
                                         url=ad.get("url", ""), title=ad.get("title", "")))


def quartiles(v):
    """(p25, median, p75); with one value all three are that value."""
    return tuple(st.quantiles(v, n=4, method="inclusive")) if len(v) > 1 else (v[0],) * 3


def quartile_of(x, cuts):
    """1-4: which quarter x falls in, given (p25, median, p75). Boundary values go to the lower quarter."""
    return 1 + sum(x > c for c in cuts)


def summary():
    order = sorted(ads, key=lambda s: -len(ads[s]))
    print("€/m² spread — half of the ads fall between p25 and p75")
    print(f"{'municipality':<18}{'ads':>5}{'min':>8}{'p25':>8}{'median':>8}{'p75':>8}{'max':>8}{'avg':>8}")
    for slug in order:
        v = [a["per_m2"] for a in ads[slug]]
        p25, med, p75 = quartiles(v)
        print(f"{slug:<18}{len(v):>5}{min(v):>8,.0f}{p25:>8,.0f}{med:>8,.0f}{p75:>8,.0f}{max(v):>8,.0f}{st.mean(v):>8,.0f}")


def listing(slug, q):
    if slug not in ads:
        raise SystemExit(f"unknown municipality {slug!r}; known: {', '.join(sorted(ads))}")
    rows = sorted(ads[slug], key=lambda a: a["per_m2"])
    cuts = quartiles([a["per_m2"] for a in rows])
    print(f"{slug}: p25 {cuts[0]:,.0f}  median {cuts[1]:,.0f}  p75 {cuts[2]:,.0f} €/m²\n")
    print(f"{'Q':>2}{'€/m²':>7}{'price €':>10}{'m²':>6}  {'cond':<5} url")
    for a in rows:
        aq = quartile_of(a["per_m2"], cuts)
        if q and aq != q:
            continue
        print(f"{aq:>2}{a['per_m2']:>7,.0f}{a['eur']:>10,.0f}{a['area']:>6.0f}  {a['cond']:<5} {a['url']}")


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("municipality", nargs="?", help="location slug, e.g. gorce-petrov; omit for the summary tables")
p.add_argument("-q", "--quartile", type=int, choices=range(1, 5), help="only ads in this quarter: 1 = cheapest, 4 = priciest")
args = p.parse_args()
if args.municipality:
    listing(args.municipality, args.quartile)
elif args.quartile:
    p.error("--quartile needs a municipality")
else:
    summary()
