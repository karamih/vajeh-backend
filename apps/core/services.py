import logging

from django.apps import apps
from django.conf import settings
from django.db import connection

logger = logging.getLogger(__name__)


def database_ok() -> bool:
    """Cheap DB ping used by the health endpoint."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        logger.warning("database ping failed", exc_info=True)
        return False
    return True


def get_active_dictionary():
    """Active DictionaryVersion or None. The model arrives in Phase 02; until then: None."""
    try:
        model = apps.get_model("words", "DictionaryVersion")
    except LookupError:
        return None
    return model.objects.filter(is_active=True).first()


def enabled_oauth_provider_ids() -> list[str]:
    """Providers whose credentials exist in the environment (see settings.OAUTH_PROVIDERS)."""
    return list(settings.OAUTH_PROVIDERS)
