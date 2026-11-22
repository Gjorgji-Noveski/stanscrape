"""Area and price extraction from free text (works on Cyrillic and Latin ads)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textnorm import normalize

AREA_MIN, AREA_MAX = 15, 500

# ---------------------------------------------------------------- area ----

# Unit after the number. Text is already normalised (м->m, ²->2, кв->kv).
_AREA_UNIT = r"(?:m\s?-?2(?![0-9])|m\s?kv\b|kv\.?\s?m\b\.?|kvm\b|kvadrat[a-z]*|sq\.?\s?m\b|sqm\b)"
_NUM_AREA = r"(?<![\d.,])(\d{2,3}(?:[.,]\d{1,2})?)"
_AREA_RE = re.compile(_NUM_AREA + r"\s*" + _AREA_UNIT)
_AREA_LABEL_RE = re.compile(r"(?:kvadratura|povrshina|area|size)\s*:?\s*(?:od\s*)?" + _NUM_AREA)
_AREA_BARE_M_RE = re.compile(_NUM_AREA + r"\s*m(?![a-z0-9])")
_AREA_RANGE_RE = re.compile(
    r"\bod\s+(\d{2,3})\s*(?:" + _AREA_UNIT + r")?\s*(?:do|-)\s*(\d{2,3})\s*" + _AREA_UNIT
)

# Words that mark a number as NOT the living area (basement, garage, yard, ...).
_AUX = (
    "podrum", "vizba", "garazh", "garaz", "parking", "teras", "balkon", "dvor", "ruftop",
    "rooftop", "magacin", "ostav", "lodzh", "plac", "basement", "storage", "garage",
    "terrace", "balcon", "yard", "garden", "gradina",
)
_AUX_RE = re.compile(r"(?<![a-z])(?:" + "|".join(_AUX) + r")")


@dataclass
class AreaInfo:
    value: float | None
    source: str  # "tag" | "title" | "description" | "none"
    candidates: list[float] = field(default_factory=list)
    multi_unit: bool = False


def _to_float(s: str) -> float:
    return float(s.replace(",", "."))


def area_candidates(text: str) -> list[float]:
    """All plausible living-area values mentioned in `text` (order preserved, deduped)."""
    norm = normalize(text)
    vals: list[float] = []
    matches = list(_AREA_RE.finditer(norm)) + list(_AREA_LABEL_RE.finditer(norm))
    if not matches:
        matches = list(_AREA_BARE_M_RE.finditer(norm))
    for m in sorted(matches, key=lambda m: m.start()):
        v = _to_float(m.group(1))
        if not (AREA_MIN <= v <= AREA_MAX):
            continue
        # Auxiliary word right before the number ("podrum 15m2", "vizba od 3m2") ...
        before = norm[max(0, m.start() - 18): m.start()]
        before = re.split(r"\d", before)[-1]  # only text since the previous number
        # ... or as the first word right after it ("3 m2 podrum", "90 m2 ruftop").
        after = norm[m.end(): m.end() + 25]
        first_word = re.match(r"[\s(\-]*([a-z]+)", after)
        if _AUX_RE.search(before) or (first_word and _AUX_RE.match(first_word.group(1))):
            continue
        if v not in vals:
            vals.append(v)
    return vals


def extract_area(tag_value: str | None, title: str, description: str) -> AreaInfo:
    title_c = area_candidates(title)
    desc_c = area_candidates(description)
    norm_all = normalize(f"{title} {description}")
    multi = bool(_AREA_RANGE_RE.search(norm_all)) or len(title_c) >= 2
    all_c = list(dict.fromkeys(title_c + desc_c))

    if tag_value:
        tag_c = area_candidates(tag_value) or [
            _to_float(x) for x in re.findall(r"\d{2,3}(?:[.,]\d+)?", normalize(tag_value))
        ]
        tag_c = [v for v in tag_c if AREA_MIN <= v <= AREA_MAX]
        if tag_c:
            return AreaInfo(tag_c[0], "tag", list(dict.fromkeys(tag_c + all_c)), multi)
    if title_c:
        return AreaInfo(title_c[0], "title", all_c, multi)
    if desc_c:
        return AreaInfo(max(desc_c), "description", all_c, multi or len(desc_c) >= 3)
    return AreaInfo(None, "none", [], multi)


# --------------------------------------------------------------- price ----

_NUM = r"(?<![\d.,])(\d{1,3}(?:[.,\s]\d{3})+|\d+)(?![.,]?\d)(?:[.,]\d{1,2}(?!\d))?"
_MULT = r"(?:\s*(k(?![a-z])|iljadi|iljada|ilj\.|hiljadi))?"
_EUR = r"(?:€|eur[a-z]*|evr[a-z]*|e(?=[\s/.,;!)]|$))"
_MKD = r"(?:mkd|denari|den\b|den\.)"
_PER_M2_AFTER = re.compile(r"^\s*(?:/|po|za|na|per|x)?\s*(?:m\s?-?2(?![0-9])|kvadrat[a-z]*|kv\.?\s?m\b|sq\.?\s?m)")
_PER_M2_BEFORE = re.compile(r"(?:po|za|na|per|/)\s*(?:m\s?2|kvadrat[a-z]*|kv\.?\s?m|sq\.?\s?m)\s*:?\s*$")
_CUE = re.compile(r"(?:cen[a-z]*|price|prodazhna|vrednost|kosht[a-z]*|iznos)\W*$")

_PRICE_AFTER_RE = re.compile(_NUM + _MULT + r"\s*(?:(" + _EUR + r")|(" + _MKD + r"))")
_PRICE_BEFORE_RE = re.compile(r"(?:(€|eur\b)|(mkd\b))\s*:?\s*" + _NUM + _MULT)


@dataclass
class PriceMention:
    value: float  # in EUR
    per_m2: bool
    cue: bool
    pos: int


@dataclass
class PriceInfo:
    total: float | None
    per_m2: float | None
    source: str  # "listing" | "description" | "per_m2 x area" | "none"
    note: str = ""


def _parse_number(num: str, mult: str | None) -> float:
    s = num.strip()
    if re.fullmatch(r"\d{1,3}(?:[.,\s]\d{3})+", s):
        groups = re.split(r"[.,\s]", s)
        # "na 3 kat 120 000 evra" -> don't glue the "3" onto the price
        if " " in s and len(groups) > 2 and float("".join(groups)) > 2_000_000:
            groups = groups[1:]
        s = "".join(groups)
    v = float(s)
    if mult:
        v *= 1000
    return v


def price_mentions(text: str, mkd_per_eur: float) -> list[PriceMention]:
    norm = normalize(text)
    out: list[PriceMention] = []
    for rx, after in ((_PRICE_AFTER_RE, True), (_PRICE_BEFORE_RE, False)):
        for m in rx.finditer(norm):
            if after:
                num, mult, eur, mkd = m.group(1), m.group(2), m.group(3), m.group(4)
            else:
                eur, mkd, num, mult = m.group(1), m.group(2), m.group(3), m.group(4)
            # "1950e" ok, but a bare "e" separated by space is ambiguous ("3 e ...") -> require attachment or cue
            if eur == "e" and after and re.search(r"\s$", norm[m.start(): m.end() - 1]):
                if not _CUE.search(norm[max(0, m.start() - 20): m.start()]):
                    continue
            digits = re.sub(r"\D", "", num)
            if digits.startswith("0") and len(digits) >= 6:  # phone numbers
                continue
            try:
                v = _parse_number(num, mult)
            except ValueError:
                continue
            if mkd:
                v = v / mkd_per_eur
            pre = norm[max(0, m.start() - 25): m.start()]
            per = bool(_PER_M2_AFTER.match(norm[m.end(): m.end() + 15]) or _PER_M2_BEFORE.search(pre))
            out.append(PriceMention(v, per, bool(_CUE.search(pre)), m.start()))
    out.sort(key=lambda p: p.pos)
    return out


def extract_price(
    listed_value: float | None,
    listed_currency: str | None,
    title: str,
    description: str,
    area: float | None,
    mkd_per_eur: float = 61.5,
    per_m2_band: tuple[float, float] = (500, 6000),
) -> PriceInfo:
    lo, hi = per_m2_band
    listed_eur: float | None = None
    if listed_value:
        cur = normalize(listed_currency or "eur")
        listed_eur = listed_value / mkd_per_eur if cur.startswith(("mkd", "den")) else listed_value

    mentions = price_mentions(f"{title}\n{description}", mkd_per_eur)
    totals = [m for m in mentions if not m.per_m2 and m.value >= hi]
    per_m2s = [m for m in mentions if m.per_m2 and lo <= m.value <= hi]
    # A bare number in the per-m² band near a currency ("cena 1950e") is per-m² too.
    per_m2s += [m for m in mentions if not m.per_m2 and lo <= m.value < hi]

    # 1) structured listing price, when it is a real total
    if listed_eur and listed_eur >= hi:
        return PriceInfo(listed_eur, round(listed_eur / area) if area else None, "listing")
    # 2) total stated in the text (prefer a "cena ..." mention)
    if totals:
        cued = [m for m in totals if m.cue]
        best = cued[0] if cued else max(totals, key=lambda m: m.value)
        return PriceInfo(best.value, round(best.value / area) if area else None, "description")
    # 3) €/m² (from listing band or text) × area
    per = None
    if per_m2s:
        per = per_m2s[0].value
    elif listed_eur and lo <= listed_eur <= hi:
        per = listed_eur
    if per:
        if area:
            return PriceInfo(per * area, per, "per_m2 x area", f"{per:,.0f} €/m² × {area:g} m²")
        return PriceInfo(None, per, "none", f"{per:,.0f} €/m² but no area")
    note = f"listed price {listed_eur:g} € looks like a placeholder" if listed_eur else ""
    return PriceInfo(None, None, "none", note)
