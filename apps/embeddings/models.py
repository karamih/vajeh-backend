from django.db import models


class EmbeddingCallLog(models.Model):
    class Context(models.TextChoices):
        ADMIN_SAVE = "admin_save", "Admin save"
        GUESS = "guess", "Guess"
        IMPORT = "import", "Import"
        REBUILD = "rebuild", "Rebuild"

    provider = models.CharField(max_length=30)
    model_key = models.CharField(max_length=40)
    batch_size = models.PositiveIntegerField()
    latency_ms = models.PositiveIntegerField()
    success = models.BooleanField()
    error = models.TextField(blank=True)
    context = models.CharField(max_length=20, choices=Context.choices)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self) -> str:
        status = "ok" if self.success else "failed"
        return f"{self.provider} x{self.batch_size} {status}"
