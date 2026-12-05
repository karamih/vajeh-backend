import re
import unicodedata

from apps.core.exceptions import InvalidWordFormat

WORD_PATTERN = r"[a-z]{2,30}"
DB_WORD_REGEX = rf"^{WORD_PATTERN}$"  # used by the Word.text CHECK constraint
_WORD_RE = re.compile(WORD_PATTERN)


def normalize_word(raw: str | None) -> str:
    """NFKC, trim, lowercase (01-PRODUCT-SPEC §2.1). Never raises."""
    return unicodedata.normalize("NFKC", raw or "").strip().lower()


def is_valid_word_format(text: str) -> bool:
    """True for exactly 2-30 lowercase a-z characters (no spaces, digits, hyphens)."""
    return _WORD_RE.fullmatch(text) is not None


def normalize_and_validate(raw: str | None) -> str:
    """Normalize, then enforce the format. Raises InvalidWordFormat."""
    text = normalize_word(raw)
    if not is_valid_word_format(text):
        raise InvalidWordFormat()
    return text
