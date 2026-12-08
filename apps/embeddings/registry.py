import threading

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from apps.embeddings.base import Embedder

_lock = threading.Lock()
_instance: Embedder | None = None
_instance_path: str | None = None


def get_embedder() -> Embedder:
    """Cached singleton of the class named by settings.EMBEDDER_CLASS."""
    global _instance, _instance_path
    path = settings.EMBEDDER_CLASS
    with _lock:
        if _instance is None or _instance_path != path:
            _instance = _build(path)
            _instance_path = path
        return _instance


def reset_embedder() -> None:
    global _instance, _instance_path
    with _lock:
        _instance = None
        _instance_path = None


def _build(path: str) -> Embedder:
    try:
        cls = import_string(path)
    except ImportError as exc:
        raise ImproperlyConfigured(f"EMBEDDER_CLASS {path!r} cannot be imported") from exc
    instance = cls()
    if not isinstance(instance, Embedder):
        raise ImproperlyConfigured(f"{path!r} does not implement the Embedder interface")
    return instance
