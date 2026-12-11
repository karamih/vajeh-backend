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


class GuessResponseSerializer(serializers.Serializer):
    guess = GuessResultSerializer()
    already_guessed = serializers.BooleanField()
    session = SessionSummarySerializer()


class HintResponseSerializer(serializers.Serializer):
    guess = GuessResultSerializer()
    session = SessionSummarySerializer()


class GiveUpResponseSerializer(serializers.Serializer):
    target_word = serializers.CharField()
    neighbors = serializers.ListField(child=serializers.CharField())
    session = SessionSummarySerializer()
