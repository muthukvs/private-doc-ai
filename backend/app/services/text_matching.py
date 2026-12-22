"""Whitespace-insensitive text comparison. Never alters the text shown to users."""
import re
import unicodedata
from decimal import Decimal

_AMOUNT_RE = re.compile(r"\s*(?:[$€£₹]|[A-Z]{3}|Rs\.?)?\s*(-?\d[\d,]*(?:\.\d+)?)\s*")
_NUMBER_RE = re.compile(r"(?<![\w.,-])-?\d[\d,]*(?:\.\d+)?(?![\w-])")


def normalize(text: str) -> str:
    """Unify unicode forms, case and whitespace; drop comma separators."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r",(?=\s)", " ", text)
    return " ".join(text.split()).casefold()


def contains(haystack: str, needle: str) -> bool:
    """True if needle occurs in haystack without cutting a word or number in half."""
    needle = normalize(needle)
    if not needle:
        return False
    pattern = re.escape(needle)
    if needle[0].isalnum():
        pattern = r"(?<!\w)(?<!\d[.,])" + pattern
    if needle[-1].isalnum():
        pattern += r"(?!\w)(?![.,]\d)"
    return re.search(pattern, normalize(haystack)) is not None


def supports(text: str, value) -> bool:
    """True if the value appears in the text, literally or as the same amount."""
    if contains(text, str(value)):
        return True
    amount = _AMOUNT_RE.fullmatch(str(value))
    if not amount:
        return False
    expected = Decimal(amount.group(1).replace(",", ""))
    return any(Decimal(n.replace(",", "")) == expected for n in _NUMBER_RE.findall(text))
