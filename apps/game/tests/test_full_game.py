from datetime import date

import pytest
from django.test import Client

from apps.game.models import GameSession, InvalidGuess
from apps.game.tests.helpers import add_daily, build_world, json_strings
from apps.players.tests.helpers import json_post
from apps.puzzles import services as puzzle_services

pytestmark = pytest.mark.django_db
TODAY = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def _freeze_today(monkeypatch):
    monkeypatch.setattr(puzzle_services, "utc_today", lambda: TODAY)


class Api:
    """A browser-like client: cookies are kept and CSRF is enforced."""

    def __init__(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/api/v1/auth/csrf/")
        self.headers = {"X-CSRFToken": self.client.cookies["csrftoken"].value}

    def post(self, path, data=None):
        return json_post(self.client, f"/api/v1{path}", data, headers=self.headers)

    def get(self, path, **params):
        return self.client.get(f"/api/v1{path}", params)


def assert_hidden(response, target):
    """An in-progress payload must never reveal the target word."""
    body = response.json()
    assert "target_word" not in body
    assert target not in json_strings(body)


def test_a_guest_plays_the_daily_and_three_stages_and_hits_the_gate():
    world = build_world(5)  # stage k's target is reference word k - 1
    daily = add_daily(world, TODAY, k=10)
    api = Api()

    me = api.post("/players/bootstrap/").json()
    assert me["is_guest"] is True

    # --- the daily ---
    target = daily.word.text
    today = api.get("/daily/today/")
    assert today.json()["session"] is None
    assert_hidden(today, target)

    created = api.post("/game/sessions/", {"mode": "daily"})
    assert created.status_code == 200
    assert_hidden(created, target)
    sid = created.json()["id"]

    miss = api.post(f"/game/sessions/{sid}/guesses/", {"word": world.ref.words[3].text})
    assert miss.status_code == 200
    assert "result" not in miss.json()
    assert_hidden(miss, target)
    assert_hidden(api.get(f"/game/sessions/{sid}/"), target)
    assert_hidden(api.get("/daily/today/"), target)

    won = api.post(f"/game/sessions/{sid}/guesses/", {"word": target}).json()
    assert won["session"]["status"] == "won"
    assert won["result"]["mode"] == "daily"
    assert won["result"]["target_word"] == target
    assert api.get(f"/game/sessions/{sid}/result/").json() == won["result"]
    assert api.get("/daily/today/").json()["session"]["status"] == "won"

    # --- stages 1-3 ---
    for number in (1, 2, 3):
        target = world.stages[number - 1].word.text
        created = api.post("/game/sessions/", {"mode": "stage", "stage_number": number})
        assert created.status_code == 200
        assert_hidden(created, target)
        sid = created.json()["id"]

        if number == 1:  # one invalid word and one hint, so stage 1 earns only 2 stars
            bad = api.post(f"/game/sessions/{sid}/guesses/", {"word": "zzzzqx"})
            assert (bad.status_code, bad.json()["error"]["code"]) == (422, "word_not_found")
            hint = api.post(f"/game/sessions/{sid}/hint/")
            assert hint.status_code == 200
            assert_hidden(hint, target)

        won = api.post(f"/game/sessions/{sid}/guesses/", {"word": target}).json()
        assert won["session"]["status"] == "won"
        assert won["result"]["stars"] == (2 if number == 1 else 3)
        assert won["result"]["next"] == {
            "type": "stage",
            "stage_number": number + 1,
            "requires_login": number + 1 > 3,
        }

    # --- the gate at stage 4 ---
    gate = api.post("/game/sessions/", {"mode": "stage", "stage_number": 4})
    assert gate.status_code == 403
    assert gate.json()["error"]["code"] == "login_required"

    assert api.get("/stages/progress/").json() == {
        "total": 5,
        "completed": 3,
        "highest_unlocked": 4,
        "total_stars": 8,
        "guest_limit": 3,
        "is_guest": True,
    }
    listing = api.get("/stages/").json()["results"]
    assert [(i["number"], i["state"], i["locked_reason"]) for i in listing] == [
        (1, "completed", None),
        (2, "completed", None),
        (3, "completed", None),
        (4, "locked", "login_required"),
        (5, "locked", "login_required"),
    ]

    assert GameSession.objects.filter(status=GameSession.Status.WON).count() == 4
    assert InvalidGuess.objects.count() == 1
