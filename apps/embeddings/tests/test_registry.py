import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.embeddings import registry
from apps.embeddings.providers.fake import FakeEmbedder
from apps.embeddings.providers.hf_inference import HfInferenceEmbedder

FAKE_PATH = "apps.embeddings.providers.fake.FakeEmbedder"
HF_PATH = "apps.embeddings.providers.hf_inference.HfInferenceEmbedder"


def test_returns_the_configured_provider():
    assert isinstance(registry.get_embedder(), FakeEmbedder)


def test_is_a_cached_singleton():
    assert registry.get_embedder() is registry.get_embedder()


def test_reset_builds_a_new_instance():
    first = registry.get_embedder()
    registry.reset_embedder()
    assert registry.get_embedder() is not first


def test_changing_the_setting_swaps_the_provider(settings):
    first = registry.get_embedder()
    settings.EMBEDDER_CLASS = HF_PATH
    assert isinstance(registry.get_embedder(), HfInferenceEmbedder)
    settings.EMBEDDER_CLASS = FAKE_PATH
    second = registry.get_embedder()
    assert isinstance(second, FakeEmbedder)
    assert second is not first


def test_unknown_class_path_is_a_configuration_error(settings):
    settings.EMBEDDER_CLASS = "apps.embeddings.providers.nope.Missing"
    with pytest.raises(ImproperlyConfigured):
        registry.get_embedder()


def test_class_without_the_embedder_interface_is_rejected(settings):
    settings.EMBEDDER_CLASS = "collections.OrderedDict"
    with pytest.raises(ImproperlyConfigured):
        registry.get_embedder()
