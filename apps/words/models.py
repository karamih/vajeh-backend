from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q
from django.db.models.functions import Length
from django.utils import timezone
from pgvector.django import VectorField

from apps.core.models import TimeStampedModel
from apps.words.normalization import DB_WORD_REGEX


class Word(TimeStampedModel):
    class Source(models.TextChoices):
        SEED_REFERENCE = "seed_reference", "Seed (reference)"
        SEED_VALID = "seed_valid", "Seed (valid list)"
        ADMIN = "admin", "Admin"
        USER_GUESS = "user_guess", "User guess"

    text = models.CharField(max_length=30, unique=True)
    # Computed by the database, so bulk imports never need to set it.
    length = models.GeneratedField(
        expression=Length("text"),
        output_field=models.SmallIntegerField(),
        db_persist=True,
    )
    is_reference = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)
    source = models.CharField(max_length=20, choices=Source.choices)
    zipf_freq = models.FloatField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(text__regex=DB_WORD_REGEX),
                name="word_text_format",
            ),
        ]
        indexes = [
            models.Index(
                fields=["id"],
                condition=Q(is_reference=True),
                name="word_is_reference_idx",
            ),
            GinIndex(
                fields=["text"],
                opclasses=["gin_trgm_ops"],
                name="word_text_trgm_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.text


class WordEmbedding(TimeStampedModel):
    class Provider(models.TextChoices):
        IMPORT = "import", "Import"
        LOCAL_SBERT = "local_sbert", "Local SBERT"
        HF_INFERENCE = "hf_inference", "HF Inference API"
        FAKE = "fake", "Fake (tests)"

    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="embeddings")
    model_key = models.CharField(max_length=40)
    vector = VectorField(dimensions=settings.EMBEDDING_DIM)
    provider = models.CharField(max_length=30, choices=Provider.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["word", "model_key"], name="uniq_embedding_word_model"),
        ]

    def __str__(self) -> str:
        return f"{self.word_id}:{self.model_key}"


class DictionaryVersion(TimeStampedModel):
    name = models.CharField(max_length=60, unique=True)
    model_key = models.CharField(max_length=40)
    ref_word_count = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True)
    source_meta = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False)
    imported_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="uniq_single_active_dictionary",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({'active' if self.is_active else 'inactive'})"
