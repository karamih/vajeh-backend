from datetime import date, timedelta

import pytest

from apps.core.exceptions import DailyUnavailable
from apps.puzzles import services
from apps.puzzles.models import PipelineStatus
from apps.puzzles.services import get_today_daily, playable_dailies, playable_stages
from apps.puzzles.tests.factories import DailyChallengeFactory, StageLevelFactory
from apps.puzzles.tests.helpers import make_playable_daily, make_playable_stages

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 5)


def day(offset: int) -> date:
    return TODAY + timedelta(days=offset)


def test_todays_challenge_is_returned():
    today = make_playable_daily(TODAY)
    make_playable_daily(day(-1))
    assert get_today_daily(TODAY) == (today, False)


def test_without_one_for_today_the_most_recent_earlier_one_is_repeated():
    make_playable_daily(day(-3))
    latest = make_playable_daily(day(-1))
    assert get_today_daily(TODAY) == (latest, True)


def test_an_unapproved_challenge_for_today_falls_back():
    DailyChallengeFactory(date=TODAY, is_approved=False, pipeline_status=PipelineStatus.READY)
    earlier = make_playable_daily(day(-2))
    assert get_today_daily(TODAY) == (earlier, True)


def test_an_approved_but_unbuilt_challenge_is_not_playable():
    DailyChallengeFactory(date=TODAY, is_approved=True, pipeline_status=PipelineStatus.PENDING)
    DailyChallengeFactory(date=day(-1), is_approved=True, pipeline_status=PipelineStatus.FAILED)
    earlier = make_playable_daily(day(-2))
    assert get_today_daily(TODAY) == (earlier, True)


def test_future_challenges_are_never_used():
    make_playable_daily(day(1))
    with pytest.raises(DailyUnavailable) as raised:
        get_today_daily(TODAY)
    assert raised.value.code == "daily_unavailable"
    assert raised.value.http_status == 404


def test_nothing_at_all_is_unavailable():
    with pytest.raises(DailyUnavailable):
        get_today_daily(TODAY)


def test_the_day_defaults_to_the_utc_date(monkeypatch):
    make_playable_daily(day(-1))
    today = make_playable_daily(TODAY)
    monkeypatch.setattr(services, "utc_today", lambda: TODAY)
    assert get_today_daily() == (today, False)


def test_playable_dailies_only_contains_approved_and_built_ones():
    ready = make_playable_daily(TODAY)
    DailyChallengeFactory(date=day(-1), is_approved=False, pipeline_status=PipelineStatus.READY)
    DailyChallengeFactory(date=day(-2), is_approved=True)
    assert list(playable_dailies()) == [ready]


def test_playable_stages_are_ordered_and_exclude_unready_ones():
    stages = make_playable_stages(3)
    StageLevelFactory(number=9, is_approved=True)  # approved, never built
    StageLevelFactory(number=10, is_approved=False, pipeline_status=PipelineStatus.READY)
    StageLevelFactory(number=None, is_approved=True, pipeline_status=PipelineStatus.READY)
    assert list(playable_stages()) == stages
