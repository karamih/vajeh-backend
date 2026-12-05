import factory

from apps.embeddings.models import EmbeddingCallLog


class EmbeddingCallLogFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EmbeddingCallLog

    provider = "fake"
    model_key = "fake-v1"
    batch_size = 1
    latency_ms = 12
    success = True
    context = EmbeddingCallLog.Context.GUESS
