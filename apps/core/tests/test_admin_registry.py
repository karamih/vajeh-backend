import pytest
from django.apps import apps
from django.contrib import admin
from django.urls import reverse

PROJECT_APPS = [
    "accounts",
    "words",
    "embeddings",
    "puzzles",
    "ranking",
    "players",
    "game",
    "analytics",
]
MODELS = [model for label in PROJECT_APPS for model in apps.get_app_config(label).get_models()]
MODEL_IDS = [model._meta.label for model in MODELS]


def changelist_url(model) -> str:
    return reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_changelist")


def test_all_project_models_were_found():
    assert len(MODELS) >= 18


@pytest.mark.parametrize("model", MODELS, ids=MODEL_IDS)
def test_model_is_registered(model):
    assert admin.site.is_registered(model)


@pytest.mark.parametrize("model", MODELS, ids=MODEL_IDS)
def test_changelist_loads_when_empty(staff_client, model):
    assert staff_client.get(changelist_url(model)).status_code == 200
