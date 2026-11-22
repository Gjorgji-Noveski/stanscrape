"""Script-agnostic text normalisation.

Everything that is matched with regexes (areas, prices, exclude words) is first
passed through `normalize`, so Cyrillic and Latin spellings collapse to one form:
    "55м2" -> "55m2", "52 м²" -> "52 m2", "ЕУР" -> "eur", "евра" -> "evra",
    "Ченто" / "Čento" / "Chento" -> "chento".
"""

from __future__ import annotations

import re
import unicodedata

# Macedonian Cyrillic -> Latin (ASCII-only, digraph style used in ad slugs/Latin ads).
_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ѓ": "gj", "е": "e", "ж": "zh",
    "з": "z", "ѕ": "dz", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj", "м": "m",
    "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "ќ": "kj",
    "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "ch", "џ": "dzh", "ш": "sh",
    # Serbian / Bulgarian / Russian letters that occasionally appear
    "ђ": "gj", "ћ": "kj", "й": "j", "щ": "sht", "ъ": "", "ь": "", "ю": "ju", "я": "ja",
    "ы": "i", "э": "e", "ё": "jo",
}
# Latin letters with diacritics -> same digraphs as above.
_LAT = {"č": "ch", "ć": "kj", "š": "sh", "ž": "zh", "đ": "gj", "ǵ": "gj", "ḱ": "kj", "ѐ": "e", "ѝ": "i"}
# Symbols that matter for units.
_SYM = {"²": "2", " ": " ", " ": " ", " ": " ", "–": "-", "—": "-"}

_TABLE = {**_CYR, **_LAT, **_SYM}


def normalize(text: str | None) -> str:
    """Lower-case, transliterate to Latin, unify unit symbols, collapse whitespace."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text).lower()
    out = "".join(_TABLE.get(ch, ch) for ch in text)
    # Strip any remaining combining marks (e.g. "é" -> "e").
    out = "".join(c for c in unicodedata.normalize("NFKD", out) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", out).strip()


def word_prefix_pattern(term: str) -> re.Pattern[str]:
    """Regex matching `term` at the start of a word (so Macedonian inflections match).

    Multi-word terms allow any whitespace/hyphen between words: "gazi baba" matches
    "gazi-baba" and "gazi  baba".
    """
    words = [re.escape(w) for w in normalize(term).split()]
    body = r"[\s\-]+".join(words)
    return re.compile(rf"(?<![a-z0-9]){body}")


def find_terms(text: str, terms: list[str]) -> list[str]:
    """Return the configured terms that occur in `text` (either script)."""
    norm = normalize(text)
    return [t for t in terms if t.strip() and word_prefix_pattern(t).search(norm)]
