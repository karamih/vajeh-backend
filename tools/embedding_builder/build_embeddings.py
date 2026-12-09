"""Embed a word list with sentence-transformers and write the dictionary files (offline).

    uv run python build_embeddings.py --words data/reference_50k.txt --out out/dict-v1

Output directory:
    words.txt             one word per line, same order as the matrix rows
    embeddings.f32.npy    N x dim float32, L2-normalized
    meta.json             model_key, model_id, dim, count, normalized, created_at, ...
    SHA256SUMS            sha256 of the three files above (sha256sum format)

The bare lowercase word is embedded with no prompt template (D-017).
Work is checkpointed in OUT/.chunks, so an interrupted run resumes where it stopped.
Use --restart to discard the checkpoints.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SCRIPT_VERSION = "1.0.0"
WORD_RE = re.compile(r"[a-z]{2,30}")
Encoder = Callable[[list[str]], np.ndarray]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_words(path: Path) -> list[str]:
    """Words of a list file:
    blanks and '#' lines skipped, text after a TAB ignored, deduplicated."""
    words: list[str] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        text = line.split("\t")[0].strip().lower()
        if not text or text.startswith("#"):
            continue
        if not WORD_RE.fullmatch(text):
            raise ValueError(f"{path}:{number}: invalid word {text!r}")
        if text not in seen:
            seen.add(text)
            words.append(text)
    if not words:
        raise ValueError(f"{path}: no words found")
    return words


def _chunk_ok(path: Path, rows: int, dim: int) -> bool:
    try:
        array = np.load(path)
    except Exception:
        return False
    return array.dtype == np.float32 and array.shape == (rows, dim)


def _save_atomic(path: Path, array: np.ndarray) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as handle:
        np.save(handle, array)
    tmp.replace(path)


def build_embeddings(
    words: Sequence[str],
    out_dir: Path,
    encode: Encoder,
    *,
    model_key: str,
    model_id: str,
    dim: int,
    source_sha256: str,
    batch_size: int = 256,
    chunk_size: int = 5000,
    restart: bool = False,
    keep_chunks: bool = False,
    progress: Callable[[int], None] | None = None,
) -> dict:
    """Embed `words` and write the dictionary files into `out_dir`. Returns the meta dict."""
    started = time.perf_counter()
    report = progress or (lambda count: None)
    out_dir.mkdir(parents=True, exist_ok=True)
    chunk_dir = out_dir / ".chunks"
    state = {
        "source_sha256": source_sha256,
        "model_id": model_id,
        "model_key": model_key,
        "dim": dim,
        "chunk_size": chunk_size,
        "count": len(words),
    }
    state_path = chunk_dir / "state.json"
    if restart and chunk_dir.exists():
        shutil.rmtree(chunk_dir)
    if chunk_dir.exists():
        saved = json.loads(state_path.read_text()) if state_path.exists() else None
        if saved != state:
            raise RuntimeError(
                f"{chunk_dir} belongs to a different run (other words, model or chunk size); "
                "use --restart to discard it"
            )
    else:
        chunk_dir.mkdir()
        state_path.write_text(json.dumps(state, indent=2))

    chunk_paths: list[Path] = []
    for index in range(math.ceil(len(words) / chunk_size)):
        chunk_words = list(words[index * chunk_size : (index + 1) * chunk_size])
        path = chunk_dir / f"chunk_{index:05d}.npy"
        chunk_paths.append(path)
        if path.exists() and _chunk_ok(path, len(chunk_words), dim):
            report(len(chunk_words))
            continue
        parts: list[np.ndarray] = []
        for start in range(0, len(chunk_words), batch_size):
            batch = chunk_words[start : start + batch_size]
            vectors = np.asarray(encode(batch), dtype=np.float32)
            if vectors.shape != (len(batch), dim):
                raise ValueError(f"encoder returned {vectors.shape}, expected {(len(batch), dim)}")
            parts.append(vectors)
            report(len(batch))
        _save_atomic(path, np.concatenate(parts))

    matrix = np.concatenate([np.load(path) for path in chunk_paths])
    norms = np.linalg.norm(matrix, axis=1)
    if not np.all(np.isfinite(matrix)) or float(np.max(np.abs(norms - 1.0))) > 1e-3:
        raise ValueError("vectors are not L2-normalized (encode with normalize_embeddings=True)")

    words_path = out_dir / "words.txt"
    matrix_path = out_dir / "embeddings.f32.npy"
    meta_path = out_dir / "meta.json"
    words_path.write_text("\n".join(words) + "\n", encoding="utf-8")
    np.save(matrix_path, matrix)
    meta = {
        "model_key": model_key,
        "model_id": model_id,
        "dim": dim,
        "count": len(words),
        "normalized": True,
        "created_at": datetime.now(UTC).isoformat(),
        "script_version": SCRIPT_VERSION,
        "source_file_sha256": source_sha256,
        "build_seconds": round(time.perf_counter() - started, 1),
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    sums = "".join(f"{sha256_file(p)}  {p.name}\n" for p in (words_path, matrix_path, meta_path))
    (out_dir / "SHA256SUMS").write_text(sums, encoding="utf-8")
    if not keep_chunks:
        shutil.rmtree(chunk_dir)
    return meta


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--words", required=True, help="word list file (one word per line)")
    parser.add_argument("--out", required=True, help="output directory, e.g. out/dict-v1")
    parser.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2")
    parser.add_argument("--model-key", default="minilm-l6-v2", help="stored with every vector")
    parser.add_argument("--dim", type=int, default=384)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--chunk-size", type=int, default=5000, help="checkpoint size in words")
    parser.add_argument("--device", default="auto", help="auto | cpu | cuda | mps")
    parser.add_argument("--restart", action="store_true", help="discard checkpoints and start over")
    parser.add_argument("--keep-chunks", action="store_true")
    args = parser.parse_args(argv)

    import torch
    from sentence_transformers import SentenceTransformer
    from tqdm import tqdm

    words_file = Path(args.words)
    words = read_words(words_file)
    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"{len(words)} words | model {args.model} | device {device}")

    model = SentenceTransformer(args.model, device=device)
    actual_dim = model.get_sentence_embedding_dimension()
    if actual_dim != args.dim:
        raise SystemExit(f"model produces {actual_dim}-dim vectors, expected --dim {args.dim}")

    def encode(batch: list[str]) -> np.ndarray:
        return model.encode(
            batch,
            batch_size=args.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

    with tqdm(total=len(words), unit="word") as bar:
        meta = build_embeddings(
            words,
            Path(args.out),
            encode,
            model_key=args.model_key,
            model_id=args.model,
            dim=args.dim,
            source_sha256=sha256_file(words_file),
            batch_size=args.batch_size,
            chunk_size=args.chunk_size,
            restart=args.restart,
            keep_chunks=args.keep_chunks,
            progress=bar.update,
        )
    print(f"done: {meta['count']} vectors in {meta['build_seconds']} s -> {args.out}")


if __name__ == "__main__":
    main()
