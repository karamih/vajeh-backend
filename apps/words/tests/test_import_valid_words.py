from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.words import importing
from apps.words.importing import ImportDataError, import_valid_words
from apps.words.models import Word, WordEmbedding
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db

LIST = "ocean\t5.20\nriver\t4.80\nsea\t5.50\n"


def write(tmp_path, text, name="valid.txt"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_creates_valid_words_without_embeddings_or_reference_flag(tmp_path):
    result = import_valid_words(write(tmp_path, LIST))
    assert (result.total, result.created, result.existing) == (3, 3, 0)
    ocean = Word.objects.get(text="ocean")
    assert ocean.source == Word.Source.SEED_VALID
    assert ocean.is_reference is False
    assert ocean.is_blocked is False
    assert ocean.zipf_freq == pytest.approx(5.2, abs=1e-4)
    assert not WordEmbedding.objects.exists()


def test_is_idempotent(tmp_path):
    path = write(tmp_path, LIST)
    import_valid_words(path)
    again = import_valid_words(path)
    assert (again.created, again.existing) == (0, 3)
    assert Word.objects.count() == 3


def test_existing_words_are_left_alone(tmp_path):
    WordFactory(text="ocean", source=Word.Source.SEED_REFERENCE, is_reference=True)
    import_valid_words(write(tmp_path, LIST))
    ocean = Word.objects.get(text="ocean")
    assert ocean.source == Word.Source.SEED_REFERENCE
    assert ocean.is_reference is True


def test_missing_zipf_is_filled_but_existing_zipf_is_kept(tmp_path):
    WordFactory(text="ocean", zipf_freq=None)
    WordFactory(text="river", zipf_freq=3.0)
    result = import_valid_words(write(tmp_path, LIST))
    assert result.zipf_filled == 1
    assert Word.objects.get(text="ocean").zipf_freq == pytest.approx(5.2, abs=1e-4)
    assert Word.objects.get(text="river").zipf_freq == pytest.approx(3.0)


def test_dry_run_writes_nothing_but_reports(tmp_path):
    WordFactory(text="sea", zipf_freq=None)
    result = import_valid_words(write(tmp_path, LIST), dry_run=True)
    assert (result.created, result.existing, result.zipf_filled) == (2, 1, 1)
    assert result.dry_run is True
    assert Word.objects.count() == 1
    assert Word.objects.get(text="sea").zipf_freq is None


def test_parsing_rules(tmp_path):
    text = "\ufeff# header\nOcean\n\nbad word\n12ab\nsea\nocean\nriver\tnot-a-number\n"
    result = import_valid_words(write(tmp_path, text))
    assert result.total == 3
    assert (result.invalid_count, result.duplicate_count) == (2, 1)
    assert result.invalid_samples == ["bad word", "12ab"]
    assert set(Word.objects.values_list("text", flat=True)) == {"ocean", "sea", "river"}
    assert Word.objects.get(text="river").zipf_freq is None


def test_works_across_chunk_boundaries(tmp_path, monkeypatch):
    monkeypatch.setattr(importing, "CHUNK", 2)
    words = ["aa", "ab", "ac", "ad", "ae"]
    WordFactory(text="ac")
    result = import_valid_words(write(tmp_path, "\n".join(words)))
    assert (result.created, result.existing) == (4, 1)
    assert Word.objects.count() == 5


@pytest.mark.parametrize("text", ["", "# only a comment\n", "bad word\n12\n"])
def test_a_file_without_valid_words_is_rejected(tmp_path, text):
    with pytest.raises(ImportDataError, match="no valid words"):
        import_valid_words(write(tmp_path, text))


def test_non_utf8_file_is_rejected(tmp_path):
    path = tmp_path / "valid.txt"
    path.write_bytes(b"ocean\n\xff\xfe\x00bad\n")
    with pytest.raises(ImportDataError, match="UTF-8"):
        import_valid_words(path)


def test_command_output(tmp_path):
    out = StringIO()
    call_command("import_valid_words", str(write(tmp_path, LIST)), stdout=out)
    text = out.getvalue()
    assert "Read 3 words" in text
    assert "Created: 3" in text
    assert "[dry-run]" not in text


def test_command_dry_run_output(tmp_path):
    out = StringIO()
    call_command("import_valid_words", str(write(tmp_path, LIST)), "--dry-run", stdout=out)
    text = out.getvalue()
    assert "[dry-run] Created: 3" in text
    assert "No changes were made." in text
    assert not Word.objects.exists()


def test_command_reports_a_missing_file(tmp_path):
    with pytest.raises(CommandError):
        call_command("import_valid_words", str(tmp_path / "nope.txt"))
