import numpy as np
import pytest
from pgvector.django import CosineDistance

from apps.words import importing
from apps.words.importing import ImportDataError, import_reference_dictionary
from apps.words.models import DictionaryVersion, Word, WordEmbedding
from apps.words.tests.dictionary_fixture import make_dictionary
from apps.words.tests.factories import (
    DictionaryVersionFactory,
    WordEmbeddingFactory,
    WordFactory,
    unit_vector,
)

pytestmark = pytest.mark.django_db

MODEL_KEY = "fake-v1"  # config.settings.test


@pytest.fixture
def dictionary(tmp_path):
    directory = tmp_path / "dict-test"
    return directory, make_dictionary(directory)


def stored(word_text: str) -> np.ndarray:
    row = WordEmbedding.objects.get(word__text=word_text, model_key=MODEL_KEY)
    return np.asarray(row.vector, dtype=np.float32)


# --- happy path -------------------------------------------------------------------


def test_imports_words_embeddings_and_a_version(dictionary):
    directory, words = dictionary
    result = import_reference_dictionary(directory)

    assert (result.words_total, result.words_created, result.words_promoted) == (50, 50, 0)
    assert (result.embeddings_inserted, result.embeddings_existing) == (50, 0)
    assert result.version_created is True
    assert result.activated is False
    assert result.dry_run is False

    assert Word.objects.filter(is_reference=True, source=Word.Source.SEED_REFERENCE).count() == 50
    embeddings = WordEmbedding.objects.filter(model_key=MODEL_KEY, provider="import")
    assert embeddings.count() == 50

    version = DictionaryVersion.objects.get()
    assert version.name == "dict-test"
    assert version.model_key == MODEL_KEY
    assert version.ref_word_count == 50
    assert len(version.checksum) == 64
    assert version.source_meta["dim"] == 384
    assert version.is_active is False


def test_stored_vectors_match_the_file(dictionary):
    directory, words = dictionary
    import_reference_dictionary(directory)
    matrix = np.load(directory / "embeddings.f32.npy")
    for index in (0, 17, 49):
        np.testing.assert_allclose(stored(words[index]), matrix[index], atol=1e-6)


def test_stored_vectors_are_usable_for_similarity_queries(dictionary):
    directory, words = dictionary
    import_reference_dictionary(directory)
    matrix = np.load(directory / "embeddings.f32.npy")
    row = WordEmbedding.objects.annotate(dist=CosineDistance("vector", matrix[0].tolist())).get(
        word__text=words[1]
    )
    assert row.dist == pytest.approx(1 - float(matrix[0] @ matrix[1]), abs=1e-5)


def test_name_option_overrides_the_directory_name(dictionary):
    directory, _ = dictionary
    import_reference_dictionary(directory, name="v1")
    assert DictionaryVersion.objects.get().name == "v1"


def test_works_across_chunk_boundaries(dictionary, monkeypatch):
    directory, words = dictionary
    monkeypatch.setattr(importing, "CHUNK", 7)
    WordFactory(text=words[8], source=Word.Source.SEED_VALID)
    result = import_reference_dictionary(directory)
    assert (result.words_created, result.words_promoted) == (49, 1)
    assert WordEmbedding.objects.count() == 50
    np.testing.assert_allclose(
        stored(words[30]), np.load(directory / "embeddings.f32.npy")[30], atol=1e-6
    )


# --- activation -------------------------------------------------------------------


def test_activate_switches_the_active_version_and_demotes_old_reference_words(dictionary):
    directory, _ = dictionary
    legacy = WordFactory(text="legacy", is_reference=True)
    plain = WordFactory(text="plainword")
    old_version = DictionaryVersionFactory(name="old", is_active=True)

    result = import_reference_dictionary(directory, activate=True)

    assert result.activated is True
    assert result.demoted == 1
    legacy.refresh_from_db()
    plain.refresh_from_db()
    old_version.refresh_from_db()
    assert legacy.is_reference is False
    assert plain.is_reference is False
    assert old_version.is_active is False
    assert DictionaryVersion.objects.get(name="dict-test").is_active is True
    assert Word.objects.filter(is_reference=True).count() == 50


def test_import_without_activate_keeps_the_active_version_and_legacy_words(dictionary):
    directory, _ = dictionary
    legacy = WordFactory(text="legacy", is_reference=True)
    old_version = DictionaryVersionFactory(name="old", is_active=True)

    result = import_reference_dictionary(directory)

    assert result.demoted == 0
    legacy.refresh_from_db()
    old_version.refresh_from_db()
    assert legacy.is_reference is True
    assert old_version.is_active is True
    assert DictionaryVersion.objects.get(name="dict-test").is_active is False


def test_rerun_is_idempotent(dictionary):
    directory, _ = dictionary
    import_reference_dictionary(directory)
    again = import_reference_dictionary(directory)
    assert (again.words_created, again.words_promoted, again.embeddings_inserted) == (0, 0, 0)
    assert again.embeddings_existing == 50
    assert again.version_created is False
    assert Word.objects.count() == 50
    assert WordEmbedding.objects.count() == 50
    assert DictionaryVersion.objects.count() == 1


def test_activating_on_a_rerun_activates_an_inactive_version(dictionary):
    directory, _ = dictionary
    import_reference_dictionary(directory)
    import_reference_dictionary(directory, activate=True)
    assert DictionaryVersion.objects.get().is_active is True


def test_activating_twice_is_a_noop(dictionary):
    directory, _ = dictionary
    import_reference_dictionary(directory, activate=True)
    again = import_reference_dictionary(directory, activate=True)
    assert again.demoted == 0
    assert DictionaryVersion.objects.filter(is_active=True).count() == 1


# --- existing data ----------------------------------------------------------------


def test_existing_words_are_promoted_to_reference(dictionary):
    directory, words = dictionary
    WordFactory(text=words[0], source=Word.Source.SEED_VALID)
    WordFactory(text=words[1], source=Word.Source.ADMIN)
    WordFactory(text=words[2], source=Word.Source.SEED_REFERENCE, is_reference=True)

    result = import_reference_dictionary(directory)

    assert (result.words_created, result.words_promoted) == (47, 2)
    first = Word.objects.get(text=words[0])
    second = Word.objects.get(text=words[1])
    assert (first.is_reference, first.source) == (True, Word.Source.SEED_REFERENCE)
    assert (second.is_reference, second.source) == (True, Word.Source.ADMIN)


def test_existing_vectors_are_never_overwritten(dictionary):
    directory, words = dictionary
    word = WordFactory(text=words[0])
    original = unit_vector(999)
    WordEmbeddingFactory(
        word=word, model_key=MODEL_KEY, vector=original, provider=WordEmbedding.Provider.LOCAL_SBERT
    )

    result = import_reference_dictionary(directory)

    assert (result.embeddings_existing, result.embeddings_inserted) == (1, 49)
    row = WordEmbedding.objects.get(word=word)
    assert row.provider == "local_sbert"
    np.testing.assert_allclose(np.asarray(row.vector), np.asarray(original), atol=1e-6)


def test_vectors_of_another_model_do_not_block_the_import(dictionary):
    directory, words = dictionary
    word = WordFactory(text=words[0])
    WordEmbeddingFactory(word=word, model_key="old-model")
    result = import_reference_dictionary(directory)
    assert result.embeddings_inserted == 50
    assert WordEmbedding.objects.filter(word=word).count() == 2


# --- dry run ----------------------------------------------------------------------


def test_dry_run_reports_without_writing(dictionary):
    directory, words = dictionary
    WordFactory(text=words[0], source=Word.Source.SEED_VALID)
    WordFactory(text="legacy", is_reference=True)

    result = import_reference_dictionary(directory, dry_run=True, activate=True)

    assert result.dry_run is True
    assert (result.words_created, result.words_promoted) == (49, 1)
    assert (result.embeddings_inserted, result.embeddings_existing) == (50, 0)
    assert result.version_created is True
    assert result.demoted == 1
    assert Word.objects.count() == 2
    assert Word.objects.get(text=words[0]).is_reference is False
    assert not WordEmbedding.objects.exists()
    assert not DictionaryVersion.objects.exists()


def test_dry_run_still_verifies_the_files(dictionary):
    directory, _ = dictionary
    (directory / "words.txt").write_text("tampered\n")
    with pytest.raises(ImportDataError, match="checksum mismatch"):
        import_reference_dictionary(directory, dry_run=True)


# --- verification failures --------------------------------------------------------


def test_not_a_directory_is_rejected(tmp_path):
    with pytest.raises(ImportDataError, match="not a directory"):
        import_reference_dictionary(tmp_path / "nope")


def test_missing_file_is_rejected(dictionary):
    directory, _ = dictionary
    (directory / "meta.json").unlink()
    with pytest.raises(ImportDataError, match="missing file"):
        import_reference_dictionary(directory)


def test_checksum_mismatch_is_rejected(dictionary):
    directory, _ = dictionary
    with (directory / "words.txt").open("a") as handle:
        handle.write("zz\n")
    with pytest.raises(ImportDataError, match="checksum mismatch for words.txt"):
        import_reference_dictionary(directory)
    assert not Word.objects.exists()


def test_tampered_meta_is_rejected(dictionary):
    directory, _ = dictionary
    path = directory / "meta.json"
    path.write_text(path.read_text().replace('"count": 50', '"count": 51'))
    with pytest.raises(ImportDataError, match="checksum mismatch for meta.json"):
        import_reference_dictionary(directory)


def test_missing_checksum_entry_is_rejected(dictionary):
    directory, _ = dictionary
    sums = directory / "SHA256SUMS"
    kept = [line for line in sums.read_text().splitlines() if "words.txt" not in line]
    sums.write_text("\n".join(kept) + "\n")
    with pytest.raises(ImportDataError, match="no entry for words.txt"):
        import_reference_dictionary(directory)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"dim": 8}, "EMBEDDING_DIM"),
        ({"model_key": "other-model"}, "EMBEDDING_MODEL_KEY"),
        ({"scale": 2.0}, "L2-normalized"),
        ({"meta_overrides": {"normalized": False}}, "normalized"),
        ({"meta_overrides": {"count": 49}}, "count"),
        ({"words": ["ocean", "Bad1"]}, "invalid word"),
        ({"words": ["ocean", "sea", "ocean"]}, "duplicate word"),
    ],
    ids=["dim", "model_key", "not_normalized", "meta_flag", "count", "bad_word", "duplicate"],
)
def test_invalid_dictionaries_are_rejected_before_any_write(tmp_path, overrides, message):
    directory = tmp_path / "bad-dict"
    make_dictionary(directory, **overrides)
    with pytest.raises(ImportDataError, match=message):
        import_reference_dictionary(directory)
    assert not Word.objects.exists()
    assert not WordEmbedding.objects.exists()
    assert not DictionaryVersion.objects.exists()


def test_reusing_a_version_name_for_different_content_is_rejected(dictionary, tmp_path):
    directory, _ = dictionary
    import_reference_dictionary(directory)
    other = tmp_path / "other"
    make_dictionary(other, prefix="q")
    with pytest.raises(ImportDataError, match="already exists with different content"):
        import_reference_dictionary(other, name="dict-test")


def test_overlong_name_is_rejected(dictionary):
    directory, _ = dictionary
    with pytest.raises(ImportDataError, match="1-60"):
        import_reference_dictionary(directory, name="x" * 61)


def test_a_failure_rolls_everything_back(dictionary, monkeypatch):
    directory, _ = dictionary

    def explode(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(importing, "_insert_embeddings", explode)
    with pytest.raises(RuntimeError, match="disk full"):
        import_reference_dictionary(directory, activate=True)
    assert not Word.objects.exists()
    assert not DictionaryVersion.objects.exists()
