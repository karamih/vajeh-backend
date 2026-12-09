from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.words.models import DictionaryVersion, Word, WordEmbedding
from apps.words.tests.dictionary_fixture import make_dictionary

pytestmark = pytest.mark.django_db


@pytest.fixture
def directory(tmp_path):
    path = tmp_path / "dict-cmd"
    make_dictionary(path)
    return path


def run(*args):
    out = StringIO()
    call_command("import_embeddings", *args, stdout=out)
    return out.getvalue()


def test_import_output_and_reminder(directory):
    text = run(str(directory))
    assert "Imported dictionary 'dict-cmd': 50 words" in text
    assert "Words: created 50, promoted to reference 0" in text
    assert "Embeddings: inserted 50, already present 0" in text
    assert "Not activated" in text
    assert "rebuild_target_indexes --all" in text
    assert WordEmbedding.objects.count() == 50


def test_activate_output(directory):
    text = run(str(directory), "--activate")
    assert "Activated (reference words demoted: 0)" in text
    assert DictionaryVersion.objects.get().is_active is True


def test_name_option(directory):
    text = run(str(directory), "--name", "v1")
    assert "dictionary 'v1'" in text
    assert DictionaryVersion.objects.get().name == "v1"


def test_dry_run_output_and_no_writes(directory):
    text = run(str(directory), "--dry-run", "--activate")
    assert "[dry-run] Would import dictionary 'dict-cmd': 50 words" in text
    assert "[dry-run] Embeddings: inserted 50" in text
    assert "No changes were made." in text
    assert "rebuild_target_indexes" not in text
    assert not Word.objects.exists()


def test_bad_directory_is_a_command_error(tmp_path):
    with pytest.raises(CommandError, match="not a directory"):
        run(str(tmp_path / "nope"))


def test_verification_failure_is_a_command_error(tmp_path):
    bad = tmp_path / "bad"
    make_dictionary(bad, model_key="other-model")
    with pytest.raises(CommandError, match="EMBEDDING_MODEL_KEY"):
        run(str(bad))
    assert not Word.objects.exists()
