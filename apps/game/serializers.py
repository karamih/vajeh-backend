from rest_framework import serializers

from apps.game.access import (
    REASON_LOGIN,
    REASON_PREVIOUS,
    STATE_COMPLETED,
    STATE_LOCKED,
    STATE_UNLOCKED,
)
from apps.game.constants import INT32_MAX
from apps.game.models import GameSession


class DailySessionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    guess_count = serializers.IntegerField()
    best_rank = serializers.IntegerField(allow_null=True)
    stars = serializers.IntegerField(allow_null=True)


class DailyTodaySerializer(serializers.Serializer):
    challenge_id = serializers.IntegerField()
    number = serializers.IntegerField()
    date = serializers.DateField()
    is_fallback = serializers.BooleanField()
    session = DailySessionSerializer(allow_null=True)


class StageProgressSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    completed = serializers.IntegerField()
    highest_unlocked = serializers.IntegerField()
    total_stars = serializers.IntegerField()
    guest_limit = serializers.IntegerField()
    is_guest = serializers.BooleanField()


class StageListItemSerializer(serializers.Serializer):
    number = serializers.IntegerField()
    state = serializers.ChoiceField(choices=[STATE_COMPLETED, STATE_UNLOCKED, STATE_LOCKED])
    locked_reason = serializers.ChoiceField(
        choices=[REASON_PREVIOUS, REASON_LOGIN], allow_null=True
    )
    stars = serializers.IntegerField(allow_null=True)
    best_guess_count = serializers.IntegerField(allow_null=True)


class SessionStartSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=GameSession.Mode.choices)
    stage_number = serializers.IntegerField(min_value=1, required=False)
    new_attempt = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if attrs["mode"] == GameSession.Mode.STAGE and "stage_number" not in attrs:
            raise serializers.ValidationError(
                {"stage_number": ["This field is required when mode is 'stage'."]}
            )
        if attrs["mode"] == GameSession.Mode.DAILY:
            if "stage_number" in attrs:
                raise serializers.ValidationError(
                    {"stage_number": ["Not allowed when mode is 'daily'."]}
                )
            if attrs.get("new_attempt"):
                raise serializers.ValidationError(
                    {"new_attempt": ["A daily challenge has a single attempt."]}
                )
        return attrs


class SessionGuessSerializer(serializers.Serializer):
    word = serializers.CharField()
    rank = serializers.IntegerField()
    proximity = serializers.FloatField()
    source = serializers.ChoiceField(choices=["guess", "hint"])
    index = serializers.IntegerField()
    is_win = serializers.BooleanField()


class SessionStateSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    mode = serializers.ChoiceField(choices=["daily", "stage"])
    stage_number = serializers.IntegerField(allow_null=True)
    status = serializers.ChoiceField(choices=["in_progress", "won", "gave_up", "abandoned"])
    started_at = serializers.DateTimeField()
    guess_count = serializers.IntegerField()
    hint_count = serializers.IntegerField()
    best_rank = serializers.IntegerField(allow_null=True)
    ref_count = serializers.IntegerField()
    guesses = SessionGuessSerializer(many=True)
    # Present only once the session was won or given up. Not allow_null: absent otherwise.
    target_word = serializers.CharField(required=False)


class GuessRequestSerializer(serializers.Serializer):
    word = serializers.CharField(max_length=100)  # blank or missing is a 400, never logged
    client_ms = serializers.IntegerField(
        min_value=0, max_value=INT32_MAX, required=False, allow_null=True
    )


class GuessResultSerializer(serializers.Serializer):
    word = serializers.CharField()
    rank = serializers.IntegerField()
    proximity = serializers.FloatField()
    source = serializers.ChoiceField(choices=["guess", "hint"])
    index = serializers.IntegerField()
    is_win = serializers.BooleanField()
    is_new_best = serializers.BooleanField()


class SessionSummarySerializer(serializers.Serializer):
    guess_count = serializers.IntegerField()
    hint_count = serializers.IntegerField()
    best_rank = serializers.IntegerField(allow_null=True)
    status = serializers.ChoiceField(choices=["in_progress", "won", "gave_up", "abandoned"])


# --- result -----------------------------------------------------------------------


class ResultStatsSerializer(serializers.Serializer):
    guess_count = serializers.IntegerField()
    hint_count = serializers.IntegerField()
    invalid_count = serializers.IntegerField()
    duration_ms = serializers.IntegerField()
    active_ms = serializers.IntegerField(allow_null=True)
    close_guesses = serializers.IntegerField()
    far_guesses = serializers.IntegerField()
    best_rank_timeline = serializers.ListField(child=serializers.IntegerField())


class ClosestGuessSerializer(serializers.Serializer):
    word = serializers.CharField()
    rank = serializers.IntegerField()


class StreakSerializer(serializers.Serializer):
    current = serializers.IntegerField()
    best = serializers.IntegerField()


class BadgeAwardSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    icon_key = serializers.CharField()


class GlobalComparisonSerializer(serializers.Serializer):
    avg_guesses = serializers.FloatField(allow_null=True)
    avg_duration_ms = serializers.IntegerField(allow_null=True)
    percentile_guesses = serializers.IntegerField(allow_null=True)


class NextStepSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=["stage", "daily"])
    stage_number = serializers.IntegerField(allow_null=True)
    requires_login = serializers.BooleanField()


class ResultBaseSerializer(serializers.Serializer):
    status = serializers.CharField()  # "won" or "gave_up"
    target_word = serializers.CharField()
    mode = serializers.ChoiceField(choices=["daily", "stage"])
    stage_number = serializers.IntegerField(allow_null=True)
    stats = ResultStatsSerializer()
    closest = ClosestGuessSerializer(many=True)
    neighbors = serializers.ListField(child=serializers.CharField())
    stars = serializers.IntegerField(allow_null=True)
    xp_awarded = serializers.IntegerField()
    # {"from": 2, "to": 3} after a level-up, otherwise null
    level_up = serializers.DictField(child=serializers.IntegerField(), allow_null=True)
    streak = StreakSerializer()
    new_badges = BadgeAwardSerializer(many=True)
    next = NextStepSerializer(allow_null=True)
    share_text = serializers.CharField(allow_null=True)


# "global" is a Python keyword, so that one field cannot be written as a class attribute.
ResultSerializer = type(
    "ResultSerializer", (ResultBaseSerializer,), {"global": GlobalComparisonSerializer()}
)


class GuessResponseSerializer(serializers.Serializer):
    guess = GuessResultSerializer()
    already_guessed = serializers.BooleanField()
    session = SessionSummarySerializer()
    # Only when this guess won the game: identical to GET .../result/
    result = ResultSerializer(required=False)


class HintResponseSerializer(serializers.Serializer):
    guess = GuessResultSerializer()
    session = SessionSummarySerializer()


class GiveUpResponseSerializer(serializers.Serializer):
    target_word = serializers.CharField()
    neighbors = serializers.ListField(child=serializers.CharField())
    session = SessionSummarySerializer()
