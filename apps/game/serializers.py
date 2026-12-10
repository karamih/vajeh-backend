from rest_framework import serializers

from apps.game.access import (
    REASON_LOGIN,
    REASON_PREVIOUS,
    STATE_COMPLETED,
    STATE_LOCKED,
    STATE_UNLOCKED,
)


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
