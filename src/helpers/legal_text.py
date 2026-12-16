import re
import unicodedata

ARTICLE_NUMBER = r"\s*[\(\[]?\s*(\d+)([ \t]+مكرر[اً\u064b-\u0652]*|[ \t-]+bis\b)?"
ARTICLE_REFERENCE = re.compile(r"\b(?:articles?|المادة|مادة)" + ARTICLE_NUMBER, re.IGNORECASE)
ARTICLE_HEADING = re.compile(r"^[ \t]*(?:article|المادة|مادة)" + ARTICLE_NUMBER, re.IGNORECASE | re.MULTILINE)


def normalize_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)


def article_key(match: re.Match) -> str:
    number = normalize_digits(match.group(1))
    return f"{number}-bis" if match.group(2) else number


def article_references(text: str) -> set[str]:
    return {article_key(match) for match in ARTICLE_REFERENCE.finditer(text)}
