import re
import unicodedata

ARTICLE_REFERENCE = re.compile(r"\b(?:articles?|المادة|مادة)\s*[\(\[]?\s*(\d+)", re.IGNORECASE)
ARTICLE_HEADING = re.compile(r"^[ \t]*(?:article|المادة|مادة)\s*[\(\[]?\s*(\d+)", re.IGNORECASE | re.MULTILINE)


def normalize_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)


def article_references(text: str) -> set[str]:
    return {normalize_digits(match.group(1)) for match in ARTICLE_REFERENCE.finditer(text)}
