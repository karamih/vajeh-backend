import math

import pytest

from apps.ranking.preview import (
    ERROR_BLOCKED,
    ERROR_FORMAT,
    ERROR_NO_DICTIONARY,
    ERROR_UNKNOWN,
    neighbor_preview,
)
from apps.ranking.tests.helpers import make_reference_set, make_word
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def ref():
    return make_reference_set(40)


def test_neighbors_of_a_reference_word(ref):
    preview = neighbor_preview(ref.words[0].text, n=30)
    assert preview.error is None
    assert preview.word == ref.words[0].text
    assert [word for _, word, _ in preview.neighbors] == [w.text for w in ref.words[1:31]]
    assert [rank for rank, _, _ in preview.neighbors] == list(range(2, 32))
    sims = [similarity for _, _, similarity in preview.neighbors]
    assert sims == sorted(sims, reverse=True)
    assert sims[0] == pytest.approx(math.cos(ref.step), abs=1e-6)


def test_the_target_itself_is_never_listed(ref):
    preview = neighbor_preview(ref.words[5].text)
    assert ref.words[5].text not in [word for _, word, _ in preview.neighbors]


def test_a_word_outside_the_reference_set_gets_the_same_rank_scale(ref):
    make_word("outsider", 0.3 * ref.step)
    preview = neighbor_preview("outsider", n=30)
    assert preview.error is None
    assert len(preview.neighbors) == 30
    rank, word, _ = preview.neighbors[0]
    assert (rank, word) == (2, ref.words[0].text)  # the closest reference word


def test_n_limits_the_list(ref):
    assert len(neighbor_preview(ref.words[0].text, n=5).neighbors) == 5


def test_a_small_dictionary_gives_fewer_neighbors():
    small = make_reference_set(10)
    assert len(neighbor_preview(small.words[0].text, n=30).neighbors) == 9


def test_the_input_is_normalized(ref):
    preview = neighbor_preview(f"  {ref.words[0].text.upper()} ")
    assert preview.error is None
    assert preview.word == ref.words[0].text


def test_a_known_word_without_a_vector_is_embedded_once(ref, fake_embedder):
    WordFactory(text="plainword")
    first = neighbor_preview("plainword")
    second = neighbor_preview("plainword")
    assert first.error is None and len(first.neighbors) == 30
    assert second.neighbors == first.neighbors
    assert fake_embedder.calls == [["plainword"]]


@pytest.mark.parametrize("raw", ["two words", "ab1", "", "a"])
def test_a_malformed_word_is_an_error(ref, raw):
    assert neighbor_preview(raw).error == ERROR_FORMAT


def test_an_unknown_word_is_an_error_and_is_not_created(ref, fake_embedder):
    preview = neighbor_preview("zzzzzz")
    assert preview.error == ERROR_UNKNOWN
    assert fake_embedder.calls == []


def test_a_blocked_word_is_an_error(ref, fake_embedder):
    WordFactory(text="rude", is_blocked=True)
    assert neighbor_preview("rude").error == ERROR_BLOCKED
    assert fake_embedder.calls == []


def test_no_active_dictionary_is_an_error():
    inactive = make_reference_set(10, active=False)
    assert neighbor_preview(inactive.words[0].text).error == ERROR_NO_DICTIONARY


def test_an_embedding_failure_is_an_error_not_a_crash(ref, fake_embedder, monkeypatch):
    def boom(texts):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(fake_embedder, "embed", boom)
    WordFactory(text="plainword")
    preview = neighbor_preview("plainword")
    assert preview.error is not None and "unavailable" in preview.error
    assert preview.neighbors == []


def test_as_dict_shape(ref):
    data = neighbor_preview(ref.words[0].text, n=2).as_dict()
    assert data["error"] is None
    assert data["word"] == ref.words[0].text
    assert [item["rank"] for item in data["neighbors"]] == [2, 3]
    assert set(data["neighbors"][0]) == {"rank", "word", "similarity"}
