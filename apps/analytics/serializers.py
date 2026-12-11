import json

from rest_framework import serializers

from apps.analytics.events import CLIENT_EVENT_NAMES, MAX_EVENTS_PER_REQUEST, MAX_PROPS_BYTES


class EventSerializer(serializers.Serializer):
    name = serializers.ChoiceField(choices=CLIENT_EVENT_NAMES)
    props = serializers.DictField(required=False)
    ts = serializers.DateTimeField(required=False)  # accepted, ignored

    def validate_props(self, value: dict) -> dict:
        if len(json.dumps(value, separators=(",", ":"))) > MAX_PROPS_BYTES:
            raise serializers.ValidationError(f"At most {MAX_PROPS_BYTES} bytes of props.")
        return value


class EventBatchSerializer(serializers.Serializer):
    events = EventSerializer(many=True, allow_empty=False, max_length=MAX_EVENTS_PER_REQUEST)
