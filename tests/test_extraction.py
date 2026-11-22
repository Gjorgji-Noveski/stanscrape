from pathlib import Path

import pytest
from scrapy.http import HtmlResponse

from stanscrape.config import Config, Criteria
from stanscrape.criteria import MATCH, REJECT, UNKNOWN, evaluate
from stanscrape.extract import area_candidates, extract_area, extract_price
from stanscrape.sites.pazar3 import Pazar3Adapter
from stanscrape.textnorm import find_terms, normalize

FIX = Path(__file__).parent / "fixtures"
ADAPTER = Pazar3Adapter({})


def ad(ad_id: str):
    body = (FIX / f"pazar3_ad_{ad_id}.html").read_bytes()
    url = f"https://www.pazar3.mk/oglas/zivealista/stanovi/prodazba/skopje/x/slug/{ad_id}"
    return ADAPTER.parse_ad(HtmlResponse(url=url, body=body, encoding="utf-8"))


def cfg(**crit) -> Config:
    c = dict(min_area=30, max_area=200, min_price=10_000, max_price=1_000_000) | crit
    return Config(
        criteria=Criteria(**c),
        exclude_municipalities=["cair", "butel", "gazi-baba"],
        exclude_words=["ченто", "чаир", "бутел", "гази баба", "halkidiki"],
        reject_words=["se izdava", "izdavam", "iznajmuva", "kratok prestoj", "pod kirija", "for rent"],
    )


# ---------------------------------------------------------------- normalisation


@pytest.mark.parametrize("raw,expected", [
    ("55м2", "55m2"), ("52 м²", "52 m2"), ("83 М2", "83 m2"), ("93 m²", "93 m2"),
    ("130.000 ЕУР", "130.000 eur"), ("178.000 евра", "178.000 evra"), ("Ченто", "chento"),
    ("Čento", "chento"), ("Ѓорче Петров", "gjorche petrov"), ("Кисела Вода", "kisela voda"),
])
def test_normalize(raw, expected):
    assert normalize(raw) == expected


@pytest.mark.parametrize("text", ["стан во Ченто", "stan vo Chento", "stan vo Čento", "CHENTO"])
def test_exclude_word_any_script(text):
    assert find_terms(text, ["ченто"]) == ["ченто"]
    assert find_terms(text, ["chento"]) == ["chento"]


def test_exclude_word_prefix_and_multiword():
    assert find_terms("во Чаирска населба", ["чаир"])
    assert find_terms("blisku do Gazi-Baba", ["гази баба"])
    assert not find_terms("Centar, blisku do plostad", ["чаир"])


# ---------------------------------------------------------------- area


@pytest.mark.parametrize("text,expected", [
    ("стан од 55м2 со визба од 3м2", [55]),
    ("стан од 58 м² + 3 м² подрум", [58]),
    ("Prodavame stan 44 m2, podrum 8 m2", [44]),
    ("93m² | 2 Balconies", [93]),
    ("83 М2 до 144 М2 + 90 М2 руфтоп тераса", [83, 144]),
    ("површина 72 кв.м", [72]),
    ("стан од 65 квадрати", [65]),
])
def test_area_candidates(text, expected):
    assert area_candidates(text) == expected


def test_area_bare_m_fallback():
    assert extract_area(None, "Идеален стан – 58м", "").value == 58


def test_multi_unit():
    a = extract_area("144 m2", "5 станови", "ИМАМЕ 5 СТАНОВИ ОД 83 М2 ДО 144 М2")
    assert a.multi_unit and {83, 144} <= set(a.candidates)


# ---------------------------------------------------------------- price


@pytest.mark.parametrize("desc,expected", [
    ("Cena 118.000 evra", 118000), ("Цената е 130.000 евра.", 130000), ("Price: €245,000", 245000),
    ("цена 99 000 EUR", 99000), ("cena 95000€", 95000), ("Цена: 120.000 ЕУР", 120000),
    ("cena 120k eur", 120000), ("на 3 кат, 120 000 евра", 120000),
])
def test_price_from_description(desc, expected):
    assert extract_price(1, "EUR", "", desc, 50).total == expected


def test_price_per_m2_from_text():
    p = extract_price(None, None, "", "Cenata e 2.250 evra m2", 44)
    assert p.per_m2 == 2250 and p.total == 99000


def test_price_per_m2_from_listing_band():
    p = extract_price(1950, "EUR", "", "cena 1950e tel 075427737", 108)
    assert p.per_m2 == 1950 and p.total == 210600


def test_price_mkd():
    assert extract_price(None, None, "", "Цена 6.150.000 ден", 50).total == pytest.approx(100000)


def test_phone_number_not_price():
    assert extract_price(None, None, "", "tel 075427737 eur", 50).total is None


# ---------------------------------------------------------------- real ads (fixtures)


@pytest.mark.parametrize("ad_id,area,price", [
    ("9259974", 40, 110000),
    ("9163389", 43, 118000),
    ("9166796", 82, 178000),     # listed 1 ЕУР, real price in description
    ("8980130", 55, 130000),     # listed 1 МКД, real price in description
    ("9257328", 108, 210600),    # 1950 €/m²
    ("9256477", 44, 99000),      # no price block, "2.250 evra m2"
    ("9182727", 58, 98020),      # 1690 €/m²
    ("9105184", 93, 245000),     # English ad
])
def test_fixture_ads(ad_id, area, price):
    ev = evaluate(ad(ad_id), cfg())
    assert ev.verdict == MATCH, ev.reasons
    assert ev.area.value == area
    assert ev.price.total == pytest.approx(price)


def test_fixture_multi_unit_needs_a_look():
    ev = evaluate(ad("9258751"), cfg(min_area=80, max_area=100))
    assert ev.verdict == UNKNOWN and "multiple units" in ev.reasons[0]


def test_fixture_chento_excluded():
    ev = evaluate(ad("9233158"), cfg())
    assert ev.verdict == REJECT


def test_chento_excluded_by_word_even_if_municipality_allowed():
    c = cfg()
    c.exclude_municipalities = []
    ev = evaluate(ad("9233158"), c)
    assert ev.verdict == REJECT and "ченто" in ev.reasons[0]


def test_out_of_range_rejected():
    assert evaluate(ad("9259974"), cfg(min_area=50)).verdict == REJECT
    assert evaluate(ad("9259974"), cfg(max_price=100000)).verdict == REJECT


def test_ad_parsing_ignores_related_ads():
    a = ad("9259974")
    assert a.location_slug == "kisela-voda"
    assert a.tags["Површина"] == "40 m2"
    assert "Astra" not in a.description and "Audi" not in a.description


# ---------------------------------------------------------------- listing


def test_listing_parse():
    body = (FIX / "pazar3_listing.html").read_bytes()
    r = HtmlResponse(url="https://www.pazar3.mk/oglasi/zivealista/stanovi/prodazba/skopje", body=body, encoding="utf-8")
    cards = ADAPTER.parse_listing(r)
    by_id = {c.ad_id: c for c in cards}
    assert len(cards) >= 45
    assert by_id["9166796"].list_price == 1 and by_id["9166796"].list_currency == "EUR"
    assert by_id["8980130"].list_currency == "MKD"
    assert by_id["9256477"].list_price is None
    assert by_id["9078009"].municipality == "cair"
    assert ADAPTER.has_next_page(r, 1)


def test_screenshot_blocks_third_party():
    from types import SimpleNamespace as R

    from stanscrape.settings import abort_third_party

    assert not abort_third_party(R(url="https://www.pazar3.mk/oglas/x/1", resource_type="document"))
    assert not abort_third_party(R(url="https://media.pazar3.mk/Image/a.jpeg", resource_type="image"))
    assert abort_third_party(R(url="https://securepubads.g.doubleclick.net/x.js", resource_type="script"))
    assert abort_third_party(R(url="https://www.pazar3.mk/font.woff2", resource_type="font"))
