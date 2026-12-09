import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools" / "embedding_builder"
DIM = 8
WORDS = [chr(97 + i) + chr(97 + j) for i in range(5) for j in range(5)]  # 25 two-letter words


def load_tool(name: str):
    spec = importlib.util.spec_from_file_location(f"builder_{name}", TOOLS_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load_tool("build_embeddings")
prepare = load_tool("prepare_wordlist")
evaluate = load_tool("eval_neighbors")


def fake_encode(batch):
    rows = []
    for text in batch:
        seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")
        vector = np.random.default_rng(seed).standard_normal(DIM).astype(np.float32)
        rows.append(vector / np.linalg.norm(vector))
    return np.stack(rows)


def run(tmp_path, *, encode=fake_encode, name="out", **overrides):
    params = {
        "model_key": "test-model",
        "model_id": "org/test-model",
        "dim": DIM,
        "source_sha256": "abc",
        "batch_size": 4,
        "chunk_size": 10,
    }
    params.update(overrides)
    out = tmp_path / name
    return build.build_embeddings(WORDS, out, encode, **params), out


def interrupted_run(tmp_path):
    """First attempt dies in the middle of the second chunk; chunk 0 is already saved."""
    calls = []

    def flaky(batch):
        calls.append(len(batch))
        if len(calls) == 4:  # chunk 0 = three batches (4, 4, 2); chunk 1 starts at call 4
            raise RuntimeError("interrupted")
        return fake_encode(batch)

    with pytest.raises(RuntimeError, match="interrupted"):
        run(tmp_path, encode=flaky)
    return tmp_path / "out" / ".chunks"


# --- build_embeddings -------------------------------------------------------------


def test_writes_all_output_files(tmp_path):
    meta, out = run(tmp_path)
    assert out.joinpath("words.txt").read_text().split() == WORDS
    matrix = np.load(out / "embeddings.f32.npy")
    assert matrix.shape == (25, DIM)
    assert matrix.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-5)
    np.testing.assert_allclose(matrix, fake_encode(WORDS), atol=1e-6)
    assert meta == json.loads(out.joinpath("meta.json").read_text())
    assert (meta["model_key"], meta["model_id"], meta["dim"]) == (
        "test-model",
        "org/test-model",
        DIM,
    )
    assert (meta["count"], meta["normalized"], meta["source_file_sha256"]) == (25, True, "abc")
    assert {"created_at", "script_version"} <= set(meta)
    assert not (out / ".chunks").exists()


def test_checksums_match_the_files(tmp_path):
    _, out = run(tmp_path)
    lines = out.joinpath("SHA256SUMS").read_text().splitlines()
    assert sorted(line.split("  ")[1] for line in lines) == [
        "embeddings.f32.npy",
        "meta.json",
        "words.txt",
    ]
    for line in lines:
        digest, filename = line.split("  ")
        assert digest == build.sha256_file(out / filename)


def test_keep_chunks_flag(tmp_path):
    _, out = run(tmp_path, keep_chunks=True)
    assert len(list((out / ".chunks").glob("chunk_*.npy"))) == 3


def test_progress_reports_every_word(tmp_path):
    seen = []
    run(tmp_path, progress=seen.append)
    assert sum(seen) == 25


def test_resume_skips_finished_chunks_and_matches_a_clean_run(tmp_path):
    chunk_dir = interrupted_run(tmp_path)
    assert (chunk_dir / "chunk_00000.npy").exists()
    assert not (chunk_dir / "chunk_00001.npy").exists()

    encoded, progress = [], []

    def counting(batch):
        encoded.extend(batch)
        return fake_encode(batch)

    run(tmp_path, encode=counting, progress=progress.append)
    assert encoded == WORDS[10:]  # chunk 0 was not recomputed
    assert sum(progress) == 25  # but progress still counts it

    _, clean = run(tmp_path, name="clean")
    np.testing.assert_array_equal(
        np.load(tmp_path / "out" / "embeddings.f32.npy"), np.load(clean / "embeddings.f32.npy")
    )


def test_resume_is_refused_when_the_input_changed(tmp_path):
    interrupted_run(tmp_path)
    with pytest.raises(RuntimeError, match="--restart"):
        run(tmp_path, source_sha256="different")


def test_restart_discards_checkpoints(tmp_path):
    interrupted_run(tmp_path)
    encoded = []

    def counting(batch):
        encoded.extend(batch)
        return fake_encode(batch)

    run(tmp_path, encode=counting, restart=True)
    assert encoded == WORDS


def test_corrupt_chunk_is_recomputed(tmp_path):
    _, out = run(tmp_path, keep_chunks=True)
    expected = np.load(out / "embeddings.f32.npy")
    damaged = out / ".chunks" / "chunk_00001.npy"
    damaged.write_bytes(damaged.read_bytes()[:20])

    encoded = []

    def counting(batch):
        encoded.extend(batch)
        return fake_encode(batch)

    run(tmp_path, encode=counting, keep_chunks=True)
    assert encoded == WORDS[10:20]
    np.testing.assert_array_equal(np.load(out / "embeddings.f32.npy"), expected)


def test_wrong_shaped_encoder_output_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="expected"):
        run(tmp_path, encode=lambda batch: np.zeros((len(batch), 3), dtype=np.float32))


def test_unnormalized_vectors_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="normalized"):
        run(tmp_path, encode=lambda batch: 2 * fake_encode(batch))


# --- read_words -------------------------------------------------------------------


def test_read_words_skips_comments_blanks_and_duplicates(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("\ufeff# header\nOcean\n\nsea\t5.20\nocean\n  river  \n", encoding="utf-8")
    assert build.read_words(path) == ["ocean", "sea", "river"]


@pytest.mark.parametrize("bad", ["two words", "ab1", "a", "x" * 31, "café"])
def test_read_words_rejects_invalid_entries(tmp_path, bad):
    path = tmp_path / "words.txt"
    path.write_text(f"ocean\n{bad}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid word"):
        build.read_words(path)


def test_read_words_rejects_an_empty_file(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("# nothing\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no words"):
        build.read_words(path)


# --- prepare_wordlist -------------------------------------------------------------


def test_filter_candidates_applies_every_rule_in_order():
    candidates = [
        "the",
        "a",
        "don't",
        "naïve",
        "x1",
        "ll",
        "aaab",
        "blocked",
        "sea",
        "sea",
        "ocean",
    ]
    kept, dropped = prepare.filter_candidates(candidates, {"blocked"})
    assert kept == ["the", "sea", "ocean"]
    assert dict(dropped) == {
        "format": 4,
        "no_vowel": 1,
        "repeated_letter": 1,
        "blocklist": 1,
        "duplicate": 1,
    }


def test_vowel_rule_can_be_disabled():
    kept, _ = prepare.filter_candidates(["ll", "tv", "sea"], set(), require_vowel=False)
    assert kept == ["ll", "tv", "sea"]


def test_load_blocklist(tmp_path):
    path = tmp_path / "blocklist.txt"
    path.write_text("# comment\nRude\n  vile  # inline note\n\n", encoding="utf-8")
    assert prepare.load_blocklist(path) == {"rude", "vile"}
    assert prepare.load_blocklist(tmp_path / "missing.txt") == set()


def test_label():
    assert prepare.label(50_000) == "50k"
    assert prepare.label(200_000) == "200k"
    assert prepare.label(1_234) == "1234"


# --- eval_neighbors ---------------------------------------------------------------


def test_neighbors_are_sorted_and_exclude_the_word_itself():
    words = ["a", "b", "c"]
    matrix = np.array([[1.0, 0.0], [0.8, 0.6], [0.0, 1.0]], dtype=np.float32)
    result = evaluate.neighbors(words, matrix, "a", top=2)
    assert [word for word, _ in result] == ["b", "c"]
    assert result[0][1] == pytest.approx(0.8)
    assert result[1][1] == pytest.approx(0.0)


def test_neighbors_respects_top():
    words = ["a", "b", "c"]
    matrix = np.array([[1.0, 0.0], [0.8, 0.6], [0.0, 1.0]], dtype=np.float32)
    assert [w for w, _ in evaluate.neighbors(words, matrix, "a", top=1)] == ["b"]


def test_neighbors_of_a_unknown_word_raise():
    with pytest.raises(ValueError):
        evaluate.neighbors(["a", "b"], np.eye(2, dtype=np.float32), "zzz")
