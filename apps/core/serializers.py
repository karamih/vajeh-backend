from rest_framework import serializers


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    db = serializers.BooleanField()
    embedder = serializers.CharField()
    dictionary = serializers.CharField(allow_null=True)


class StarRuleSerializer(serializers.Serializer):
    max_guesses = serializers.IntegerField()
    max_hints = serializers.IntegerField()


class StarRulesSerializer(serializers.Serializer):
    three = StarRuleSerializer()
    two = StarRuleSerializer()


class ConfigSerializer(serializers.Serializer):
    guest_stage_limit = serializers.IntegerField()
    ads_enabled = serializers.BooleanField()
    oauth_providers = serializers.ListField(child=serializers.CharField())
    ref_word_count = serializers.IntegerField()
    daily_epoch = serializers.DateField()
    star_rules = StarRulesSerializer()
