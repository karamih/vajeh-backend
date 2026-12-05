import pytest

from apps.core.exceptions import InvalidWordFormat
from apps.words.normalization import is_valid_word_format, normalize_and_validate, normalize_word


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Ocean", "ocean"),
        ("  sea  ", "sea"),
        ("ＯＣＥＡＮ", "ocean"),  # full-width letters -> NFKC
        ("ocean\n", "ocean"),
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_word(raw, expected):
    assert normalize_word(raw) == expected


@pytest.mark.parametrize("text", ["ab", "ocean", "a" * 30])
def test_valid_formats(text):
    assert is_valid_word_format(text)


@pytest.mark.parametrize(
    "text",
    ["a", "a" * 31, "two words", "well-known", "abc1", "café", "", "ocean\n"],
)
def test_invalid_formats(text):
    assert not is_valid_word_format(text)


def test_normalize_and_validate_returns_clean_word():
    assert normalize_and_validate("  Ocean ") == "ocean"


def test_normalize_and_validate_rejects_bad_format():
    with pytest.raises(InvalidWordFormat):
        normalize_and_validate("ocean!")
