import pytest

from apps.puzzles.services import stage_number_gaps
from apps.puzzles.tests.factories import StageLevelFactory

pytestmark = pytest.mark.django_db


def test_no_gaps_when_there_are_no_numbers():
    StageLevelFactory(number=None)
    assert stage_number_gaps() == []


def test_no_gaps_when_contiguous():
    for number in (1, 2, 3):
        StageLevelFactory(number=number)
    assert stage_number_gaps() == []


def test_reports_missing_numbers():
    for number in (1, 4, 6):
        StageLevelFactory(number=number)
    assert stage_number_gaps() == [2, 3, 5]


def test_numbering_must_start_at_one():
    StageLevelFactory(number=3)
    assert stage_number_gaps() == [1, 2]
