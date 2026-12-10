from io import StringIO

import numpy as np
import pytest
from django.core.management import CommandError, call_command

from apps.ranking.builder import build_target_index
from apps.ranking.models import TargetIndex
from apps.ranking.parity import ParityError, brute_force_band, exact_brute_rank, run_parity
from apps.ranking.tests.helpers import make_reference_set, make_word
from apps.words.tests.factories import WordFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def ref():
    reference_set = make_reference_set(40)
    for text, theta in (("outone", 0.05), ("outtwo", 0.9), ("outthree", 2.0)):
        make_word(text, theta)
    return reference_set


def corrupt_index(ref):
    """Keep the index well-formed (sorted, finite) but wrong: every similarity halved."""
    sims = (np.cos(np.arange(40) * ref.step) * 0.5).astype("<f4")
    TargetIndex.objects.update(sims=sims.tobytes())


# --- band arithmetic --------------------------------------------------------------

SIMS = np.array([1.0, 0.9, 0.8, 0.8, 0.7], dtype=np.float32)


def test_band_is_a_single_rank_away_from_ties():
    assert brute_force_band(SIMS, 0.85) == (3, 3)


def test_band_widens_around_close_similarities():
    assert brute_force_band(SIMS, 0.8) == (3, 5)


def test_band_shifts_when_the_target_is_not_a_reference_word():
    assert brute_force_band(SIMS, 0.85, extra=1) == (4, 4)


def test_band_never_includes_rank_one():
    assert brute_force_band(SIMS, 1.5) == (2, 2)
    assert exact_brute_rank(SIMS, 1.5) == 2


def test_exact_rank_counts_strictly_greater_similarities():
    assert exact_brute_rank(SIMS, 0.8) == 3
    assert exact_brute_rank(SIMS, 0.1) == 6


# --- the check itself -------------------------------------------------------------


def test_passes_on_consistent_data(ref):
    report = run_parity([ref.words[0].text], reference_samples=100, other_samples=10, seed=3)

    assert report.ok, report.failures
    assert report.reference_words == 40
    target = report.targets[0]
    assert target.reference_checked == target.index_exact == 39
    assert target.brute_in_band == target.brute_exact == 39
    assert (target.other_checked, target.other_in_band) == (3, 3)
    assert target.hints_checked == 5
    assert len(target.rank_ms) == 42
    assert target.ref_count == 40


def test_the_samples_are_limited(ref):
    target = run_parity([ref.words[0].text], reference_samples=5, other_samples=1).targets[0]
    assert (target.reference_checked, target.other_checked) == (5, 1)


def test_the_same_seed_gives_the_same_sample(ref):
    first = run_parity([ref.words[0].text], reference_samples=7, other_samples=0, seed=11)
    second = run_parity([ref.words[0].text], reference_samples=7, other_samples=0, seed=11)
    assert first.targets[0].reference_checked == second.targets[0].reference_checked == 7


def test_several_targets_are_checked(ref):
    report = run_parity([ref.words[0].text, ref.words[9].text], other_samples=0)
    assert [t.word for t in report.targets] == [ref.words[0].text, ref.words[9].text]
    assert report.ok


def test_a_target_outside_the_reference_set_is_checked_too(ref):
    make_word("targetout", 0.3 * ref.step)
    report = run_parity(["targetout"], reference_samples=100, other_samples=0)
    assert report.ok, report.failures
    assert report.targets[0].ref_count == 41
    assert report.targets[0].brute_exact == report.targets[0].reference_checked == 40


def test_a_corrupted_index_is_detected(ref):
    build_target_index(ref.words[0])
    corrupt_index(ref)

    report = run_parity([ref.words[0].text], reference_samples=39, other_samples=0, rebuild=False)

    assert not report.ok
    assert any("index position" in failure for failure in report.failures)
    assert any("brute-force band" in failure for failure in report.failures)


def test_rebuilding_repairs_what_a_stale_index_would_get_wrong(ref):
    build_target_index(ref.words[0])
    corrupt_index(ref)
    report = run_parity([ref.words[0].text], reference_samples=39, other_samples=0)
    assert report.ok, report.failures


def test_unknown_target_cannot_run(ref):
    with pytest.raises(ParityError, match="unknown target"):
        run_parity(["zzzzzz"])


def test_an_empty_database_cannot_run():
    with pytest.raises(ParityError, match="import and activate"):
        run_parity(["ocean"])


def test_keeping_indexes_requires_an_existing_one(ref):
    with pytest.raises(ParityError, match="no target index"):
        run_parity([ref.words[0].text], rebuild=False)


def test_other_words_are_skipped_when_the_embedder_is_unavailable(ref, fake_embedder, monkeypatch):
    WordFactory(text="plainone")

    def boom(texts):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(fake_embedder, "embed", boom)
    report = run_parity(
        [ref.words[0].text, ref.words[1].text], reference_samples=5, other_samples=5
    )

    assert report.ok
    assert sum("other words skipped" in note for note in report.notes) == 1
    assert all(t.other_checked == 0 for t in report.targets)


# --- the command ------------------------------------------------------------------


def test_command_prints_a_passing_report(ref):
    out = StringIO()
    call_command(
        "check_rank_parity",
        "--targets",
        ref.words[0].text,
        "--reference-samples",
        "10",
        "--other-samples",
        "2",
        stdout=out,
    )
    text = out.getvalue()
    assert "Reference vectors: 40" in text
    assert f"== {ref.words[0].text}: 40 entries" in text
    assert "10/10 match the index" in text
    assert "rank_guess" in text
    assert text.rstrip().endswith("PASS")


def test_command_fails_on_a_bad_index(ref):
    build_target_index(ref.words[0])
    corrupt_index(ref)
    out = StringIO()
    with pytest.raises(CommandError, match="failed"):
        call_command(
            "check_rank_parity",
            "--targets",
            ref.words[0].text,
            "--reference-samples",
            "39",
            "--other-samples",
            "0",
            "--keep-indexes",
            stdout=out,
        )
    assert "FAIL" in out.getvalue()


def test_command_reports_setup_problems_as_command_errors():
    with pytest.raises(CommandError, match="import and activate"):
        call_command("check_rank_parity", stdout=StringIO())


def test_command_flags_slow_builds(ref):
    out = StringIO()
    call_command(
        "check_rank_parity",
        "--targets",
        ref.words[0].text,
        "--other-samples",
        "0",
        "--max-build-ms",
        "-1",
        stdout=out,
    )
    assert "SLOW" in out.getvalue()
