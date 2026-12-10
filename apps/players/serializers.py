import unicodedata

from rest_framework import serializers

from apps.players.models import Player
from apps.players.names import AVATAR_KEYS


class PlayerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    is_guest = serializers.BooleanField()
    display_name = serializers.CharField()
    avatar_key = serializers.CharField()
    xp = serializers.IntegerField()
    level = serializers.IntegerField()
    xp_into_level = serializers.IntegerField()
    xp_for_next_level = serializers.IntegerField()
    streak = serializers.IntegerField()
    best_streak = serializers.IntegerField()
    total_stars = serializers.IntegerField()
    stages_completed = serializers.IntegerField()
    plan = serializers.CharField()
    email = serializers.EmailField(allow_null=True)


class BootstrapRequestSerializer(serializers.Serializer):
    platform = serializers.ChoiceField(choices=Player.Platform.choices, required=False)
    locale = serializers.CharField(max_length=20, required=False, allow_blank=True)
    tz_offset_min = serializers.IntegerField(
        min_value=-840, max_value=840, required=False, allow_null=True
    )


class PlayerUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=40, required=False)
    avatar_key = serializers.ChoiceField(choices=AVATAR_KEYS, required=False)

    def validate_display_name(self, value: str) -> str:
        if any(unicodedata.category(char).startswith("C") for char in value):
            raise serializers.ValidationError("Control characters are not allowed.")
        return value
