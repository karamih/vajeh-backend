import re
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.ranking.builder import build_target_index
from apps.ranking.models import TargetIndex
from apps.ranking.tests.helpers import make_reference_set
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def ref():
    return make_reference_set(20)


def run(*args):
    out = StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


def boom(texts):
    raise RuntimeError("model exploded")


# --- rebuild_target_indexes -------------------------------------------------------


def test_rebuild_all_builds_every_approved_target(ref):
    StageLevelFactory(word=ref.words[0], is_approved=True)
    DailyChallengeFactory(word=ref.words[1], is_approved=True)
    StageLevelFactory(word=ref.words[2], is_approved=False)

    text = run("rebuild_target_indexes", "--all")

    assert "Rebuilding 2 target index(es)" in text
    assert "[1/2]" in text
    assert "Done: 2 built, 0 failed." in text
    built = set(TargetIndex.objects.values_list("word_id", flat=True))
    assert built == {ref.words[0].pk, ref.words[1].pk}


def test_rebuild_all_rebuilds_existing_indexes_too(ref):
    StageLevelFactory(word=ref.words[0], is_approved=True)
    build_target_index(ref.words[0])
    before = TargetIndex.objects.get().built_at
    run("rebuild_target_indexes", "--all")
    assert TargetIndex.objects.get().built_at > before


def test_rebuild_stale_skips_fresh_indexes(ref):
    StageLevelFactory(word=ref.words[0], is_approved=True)
    StageLevelFactory(word=ref.words[1], is_approved=True)
    build_target_index(ref.words[0])
    before = TargetIndex.objects.get(word=ref.words[0]).built_at

    text = run("rebuild_target_indexes", "--stale")

    assert "Rebuilding 1 target index(es)" in text
    assert TargetIndex.objects.get(word=ref.words[0]).built_at == before
    assert TargetIndex.objects.filter(word=ref.words[1]).exists()


def test_rebuild_stale_with_everything_fresh(ref):
    StageLevelFactory(word=ref.words[0], is_approved=True)
    build_target_index(ref.words[0])
    assert "Nothing to rebuild" in run("rebuild_target_indexes", "--stale")


def test_rebuild_without_approved_puzzles(ref):
    StageLevelFactory(word=ref.words[0], is_approved=False)
    assert "No approved puzzles" in run("rebuild_target_indexes", "--all")
    assert not TargetIndex.objects.exists()


def test_one_of_all_or_stale_is_required(ref):
    with pytest.raises(CommandError):
        call_command("rebuild_target_indexes")


def test_all_and_stale_are_mutually_exclusive(ref):
    with pytest.raises(CommandError):
        call_command("rebuild_target_indexes", "--all", "--stale")


def test_an_active_dictionary_is_required():
    StageLevelFactory(is_approved=True)
    with pytest.raises(CommandError, match="no active dictionary"):
        run("rebuild_target_indexes", "--all")


def test_failures_are_reported_and_fail_the_command(ref, fake_embedder, monkeypatch):
    bad = WordFactory(text="plainword")
    StageLevelFactory(word=ref.words[0], is_approved=True)
    StageLevelFactory(word=bad, is_approved=True)
    monkeypatch.setattr(fake_embedder, "embed", boom)

    out = StringIO()
    with pytest.raises(CommandError, match="1 target index"):
        call_command("rebuild_target_indexes", "--all", stdout=out)

    assert "FAILED" in out.getvalue()
    assert "Done: 1 built, 1 failed." in out.getvalue()
    assert TargetIndex.objects.filter(word=ref.words[0]).exists()  # the good one was still built


# --- build_target_index -----------------------------------------------------------


def test_build_prints_stats_and_neighbors(ref):
    text = run("build_target_index", ref.words[0].text, "--neighbors", "3")
    assert f"Built index for '{ref.words[0].text}': 20 entries" in text
    assert re.findall(r"#(\d+)\s+(\w+)", text) == [
        ("2", ref.words[1].text),
        ("3", ref.words[2].text),
        ("4", ref.words[3].text),
    ]
    assert TargetIndex.objects.get().word == ref.words[0]


def test_build_normalizes_the_argument(ref):
    text = run("build_target_index", f"  {ref.words[0].text.upper()} ")
    assert f"Built index for '{ref.words[0].text}'" in text


def test_build_with_zero_neighbors_prints_no_list(ref):
    assert "Closest words" not in run("build_target_index", ref.words[0].text, "--neighbors", "0")


def test_build_unknown_word(ref):
    with pytest.raises(CommandError, match="unknown word"):
        run("build_target_index", "zzzzzz")


def test_build_invalid_word(ref):
    with pytest.raises(CommandError, match="not a valid word"):
        run("build_target_index", "two words")


def test_build_blocked_word(ref):
    WordFactory(text="rude", is_blocked=True)
    with pytest.raises(CommandError, match="blocked"):
        run("build_target_index", "rude")


def test_build_without_an_active_dictionary():
    WordFactory(text="plainword")
    with pytest.raises(CommandError, match="no active dictionary"):
        run("build_target_index", "plainword")
