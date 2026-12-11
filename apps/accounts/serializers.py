from rest_framework import serializers


class ProviderSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    start_url = serializers.CharField()
