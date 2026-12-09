"""Bulk import of word lists and offline-built dictionaries (Phase 03).

Used by the management commands `import_valid_words` and `import_embeddings`.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from apps.words.models import DictionaryVersion, Word, WordEmbedding
from apps.words.normalization import is_valid_word_format, normalize_word

CHUNK = 5000
NORM_TOLERANCE = 1e-3
DICTIONARY_FILES = ("words.txt", "embeddings.f32.npy", "meta.json")
EMBEDDING_PROVIDER = WordEmbedding.Provider.IMPORT


class ImportDataError(Exception):
    """The input files are unusable (the commands print this message and exit non-zero)."""


def chunked(items: Sequence, size: int) -> Iterator[Sequence]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --- word lists (import_valid_words) ----------------------------------------------


@dataclass
class ParsedWordList:
    words: list[str] = field(default_factory=list)
    zipf: dict[str, float] = field(default_factory=dict)
    invalid_count: int = 0
    invalid_samples: list[str] = field(default_factory=list)
    duplicate_count: int = 0


@dataclass
class ValidImportResult:
    total: int
    created: int
    existing: int
    zipf_filled: int
    invalid_count: int
    invalid_samples: list[str]
    duplicate_count: int
    dry_run: bool


def parse_word_list(path: Path) -> ParsedWordList:
    """Lines are `word` or `word<TAB>zipf`; blanks and `#` comments are skipped."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportDataError(f"{path} is not valid UTF-8") from exc
    parsed = ParsedWordList()
    seen: set[str] = set()
    for line in text.splitlines():
        parts = line.split("\t")
        raw = parts[0].strip()
        if not raw or raw.startswith("#"):
            continue
        word = normalize_word(raw)
        if not is_valid_word_format(word):
            parsed.invalid_count += 1
            if len(parsed.invalid_samples) < 5:
                parsed.invalid_samples.append(raw[:40])
            continue
        if word in seen:
            parsed.duplicate_count += 1
            continue
        seen.add(word)
        parsed.words.append(word)
        if len(parts) > 1:
            try:
                zipf = float(parts[1])
            except ValueError:
                zipf = math.nan
            if math.isfinite(zipf):
                parsed.zipf[word] = zipf
    return parsed


def import_valid_words(path: Path, *, dry_run: bool = False) -> ValidImportResult:
    """Add words as source='seed_valid'. Existing words are never changed (except a missing
    zipf_freq being filled in). No embeddings, never is_reference. Idempotent."""
    parsed = parse_word_list(Path(path))
    if not parsed.words:
        raise ImportDataError(f"{path} contains no valid words")
    created = existing = zipf_filled = 0
    with transaction.atomic():
        for chunk in chunked(parsed.words, CHUNK):
            present = set(Word.objects.filter(text__in=chunk).values_list("text", flat=True))
            new = [text for text in chunk if text not in present]
            created += len(new)
            existing += len(chunk) - len(new)
            zipf_filled += _fill_zipf(present, parsed.zipf, dry_run)
            if new and not dry_run:
                Word.objects.bulk_create(
                    [
                        Word(text=t, source=Word.Source.SEED_VALID, zipf_freq=parsed.zipf.get(t))
                        for t in new
                    ],
                    ignore_conflicts=True,
                )
    return ValidImportResult(
        total=len(parsed.words),
        created=created,
        existing=existing,
        zipf_filled=zipf_filled,
        invalid_count=parsed.invalid_count,
        invalid_samples=parsed.invalid_samples,
        duplicate_count=parsed.duplicate_count,
        dry_run=dry_run,
    )


def _fill_zipf(present: set[str], zipf: dict[str, float], dry_run: bool) -> int:
    if not present or not zipf:
        return 0
    rows = Word.objects.filter(text__in=present, zipf_freq__isnull=True).only(
        "id", "text", "zipf_freq"
    )
    blank = [word for word in rows if word.text in zipf]
    if dry_run or not blank:
        return len(blank)
    for word in blank:
        word.zipf_freq = zipf[word.text]
    Word.objects.bulk_update(blank, ["zipf_freq"], batch_size=1000)
    return len(blank)


# --- dictionaries (import_embeddings) ---------------------------------------------


@dataclass
class LoadedDictionary:
    directory: Path
    meta: dict
    words: list[str]
    matrix: np.ndarray
    checksum: str  # sha256 of SHA256SUMS: identifies the whole content


@dataclass
class DictionaryImportResult:
    name: str
    words_total: int
    words_created: int
    words_promoted: int
    embeddings_inserted: int
    embeddings_existing: int
    version_created: bool
    activated: bool
    demoted: int
    dry_run: bool


def load_dictionary(directory: Path) -> LoadedDictionary:
    """Read and fully verify a dictionary directory. Raises ImportDataError."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ImportDataError(f"{directory} is not a directory")
    for name in (*DICTIONARY_FILES, "SHA256SUMS"):
        if not (directory / name).is_file():
            raise ImportDataError(f"missing file: {directory / name}")

    expected = _parse_sums((directory / "SHA256SUMS").read_text(encoding="utf-8"))
    for name in DICTIONARY_FILES:
        if name not in expected:
            raise ImportDataError(f"SHA256SUMS has no entry for {name}")
        if sha256_file(directory / name) != expected[name]:
            raise ImportDataError(f"checksum mismatch for {name}: it changed after the build")

    try:
        meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ImportDataError("meta.json is not valid JSON") from exc
    if not isinstance(meta, dict):
        raise ImportDataError("meta.json must contain a JSON object")
    _check_meta(meta)

    words = _read_dictionary_words(directory / "words.txt")
    matrix = _load_matrix(directory / "embeddings.f32.npy", len(words))
    if meta.get("count") != len(words):
        raise ImportDataError(
            f"meta.json count {meta.get('count')!r} does not match {len(words)} words"
        )
    return LoadedDictionary(
        directory=directory,
        meta=meta,
        words=words,
        matrix=matrix,
        checksum=sha256_file(directory / "SHA256SUMS"),
    )


def _parse_sums(text: str) -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            sums[parts[1].strip().lstrip("*")] = parts[0].lower()
    return sums


def _check_meta(meta: dict) -> None:
    if meta.get("dim") != settings.EMBEDDING_DIM:
        raise ImportDataError(
            f"dictionary dim {meta.get('dim')!r} does not match "
            f"EMBEDDING_DIM={settings.EMBEDDING_DIM}"
        )
    if meta.get("model_key") != settings.EMBEDDING_MODEL_KEY:
        raise ImportDataError(
            f"dictionary model_key {meta.get('model_key')!r} does not match "
            f"EMBEDDING_MODEL_KEY={settings.EMBEDDING_MODEL_KEY!r}"
        )
    if meta.get("normalized") is not True:
        raise ImportDataError("meta.json does not declare normalized vectors")


def _read_dictionary_words(path: Path) -> list[str]:
    words: list[str] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line != normalize_word(line) or not is_valid_word_format(line):
            raise ImportDataError(f"words.txt line {number}: invalid word {line[:40]!r}")
        if line in seen:
            raise ImportDataError(f"words.txt line {number}: duplicate word {line!r}")
        seen.add(line)
        words.append(line)
    if not words:
        raise ImportDataError("words.txt is empty")
    return words


def _load_matrix(path: Path, count: int) -> np.ndarray:
    try:
        matrix = np.load(path, allow_pickle=False)
    except (ValueError, OSError) as exc:
        raise ImportDataError("embeddings.f32.npy is not a valid .npy file") from exc
    expected_shape = (count, settings.EMBEDDING_DIM)
    if matrix.dtype != np.float32 or matrix.shape != expected_shape:
        raise ImportDataError(
            f"embeddings.f32.npy is {matrix.dtype}{matrix.shape}, expected float32{expected_shape}"
        )
    if not np.all(np.isfinite(matrix)):
        raise ImportDataError("embeddings.f32.npy contains NaN or infinite values")
    norms = np.linalg.norm(matrix, axis=1)
    if float(np.max(np.abs(norms - 1.0))) > NORM_TOLERANCE:
        raise ImportDataError("vectors are not L2-normalized")
    return matrix


def import_reference_dictionary(
    directory: Path,
    *,
    name: str | None = None,
    activate: bool = False,
    dry_run: bool = False,
) -> DictionaryImportResult:
    """Import a verified dictionary: words (is_reference), vectors (COPY), DictionaryVersion.

    Atomic and idempotent. Existing vectors for the same word and model are kept.
    With `activate`, the version becomes the single active one and reference words that are
    not part of it lose is_reference (so the reference set always equals the active dictionary).
    """
    loaded = load_dictionary(Path(directory))
    name = name or Path(directory).resolve().name
    if not name or len(name) > 60:
        raise ImportDataError("dictionary name must be 1-60 characters (use --name)")
    version = DictionaryVersion.objects.filter(name=name).first()
    if version is not None and version.checksum != loaded.checksum:
        raise ImportDataError(
            f"dictionary version {name!r} already exists with different content; "
            "choose another --name"
        )
    if dry_run:
        return _plan(loaded, name, version, activate)

    now = timezone.now()
    with transaction.atomic():
        ids, created, promoted = _upsert_reference_words(loaded.words)
        inserted, already = _insert_embeddings(ids, loaded.matrix, now)
        version_created = version is None
        if version is None:
            version = DictionaryVersion.objects.create(
                name=name,
                model_key=settings.EMBEDDING_MODEL_KEY,
                ref_word_count=len(loaded.words),
                checksum=loaded.checksum,
                source_meta=loaded.meta,
                imported_at=now,
            )
        demoted = _activate(version, ids, now) if activate else 0
    return DictionaryImportResult(
        name=name,
        words_total=len(loaded.words),
        words_created=created,
        words_promoted=promoted,
        embeddings_inserted=inserted,
        embeddings_existing=already,
        version_created=version_created,
        activated=activate,
        demoted=demoted,
        dry_run=False,
    )


def _upsert_reference_words(words: list[str]) -> tuple[list[int], int, int]:
    """Returns (word ids in dictionary order, words created, existing words promoted)."""
    ids: list[int] = []
    created = promoted = 0
    for chunk in chunked(words, CHUNK):
        rows = {
            word.text: word
            for word in Word.objects.filter(text__in=chunk).only(
                "id", "text", "is_reference", "source"
            )
        }
        to_promote = [word.pk for word in rows.values() if not word.is_reference]
        new_texts = [text for text in chunk if text not in rows]
        if new_texts:
            made = Word.objects.bulk_create(
                [
                    Word(text=text, source=Word.Source.SEED_REFERENCE, is_reference=True)
                    for text in new_texts
                ]
            )
            for word in made:
                rows[word.text] = word
            created += len(new_texts)
        if to_promote:
            Word.objects.filter(pk__in=to_promote).update(is_reference=True)
            Word.objects.filter(pk__in=to_promote, source=Word.Source.SEED_VALID).update(
                source=Word.Source.SEED_REFERENCE
            )
            promoted += len(to_promote)
        ids.extend(rows[text].pk for text in chunk)
    return ids, created, promoted


def vector_literal(row: np.ndarray) -> str:
    """pgvector text form. %.9g round-trips float32 exactly."""
    return "[" + ",".join(f"{value:.9g}" for value in row.tolist()) + "]"


def _insert_embeddings(ids: list[int], matrix: np.ndarray, now) -> tuple[int, int]:
    """COPY vectors for words that have none under the active model key.
    Returns (inserted, already present)."""
    key = settings.EMBEDDING_MODEL_KEY
    table = connection.ops.quote_name(WordEmbedding._meta.db_table)
    sql = f"COPY {table} (word_id, model_key, vector, provider, created_at, updated_at) FROM STDIN"
    inserted = already = 0
    for start in range(0, len(ids), CHUNK):
        chunk_ids = ids[start : start + CHUNK]
        have = set(
            WordEmbedding.objects.filter(word_id__in=chunk_ids, model_key=key).values_list(
                "word_id", flat=True
            )
        )
        already += len(have)
        todo = [index for index, word_id in enumerate(chunk_ids) if word_id not in have]
        if not todo:
            continue
        with connection.cursor() as cursor, cursor.cursor.copy(sql) as copy:
            for index in todo:
                copy.write_row(
                    (
                        chunk_ids[index],
                        key,
                        vector_literal(matrix[start + index]),
                        EMBEDDING_PROVIDER,
                        now,
                        now,
                    )
                )
        inserted += len(todo)
    return inserted, already


def _activate(version: DictionaryVersion, ids: list[int], now) -> int:
    """Make `version` the only active one and demote reference words outside it."""
    DictionaryVersion.objects.filter(is_active=True).exclude(pk=version.pk).update(is_active=False)
    if not version.is_active:
        version.is_active = True
        version.save(update_fields=["is_active", "updated_at"])
    table = connection.ops.quote_name(Word._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {table} SET is_reference = false, updated_at = %s "
            "WHERE is_reference AND NOT (id = ANY(%s::bigint[]))",
            [now, ids],
        )
        return cursor.rowcount


def _plan(
    loaded: LoadedDictionary, name: str, version: DictionaryVersion | None, activate: bool
) -> DictionaryImportResult:
    """Dry run: the counts a real import would produce, with no writes."""
    key = settings.EMBEDDING_MODEL_KEY
    created = promoted = embedded = already_reference = 0
    for chunk in chunked(loaded.words, CHUNK):
        rows = list(Word.objects.filter(text__in=chunk).values_list("id", "is_reference"))
        created += len(chunk) - len(rows)
        promoted += sum(1 for _, is_reference in rows if not is_reference)
        already_reference += sum(1 for _, is_reference in rows if is_reference)
        embedded += WordEmbedding.objects.filter(
            word_id__in=[pk for pk, _ in rows], model_key=key
        ).count()
    demoted = 0
    if activate:
        demoted = Word.objects.filter(is_reference=True).count() - already_reference
    total = len(loaded.words)
    return DictionaryImportResult(
        name=name,
        words_total=total,
        words_created=created,
        words_promoted=promoted,
        embeddings_inserted=total - embedded,
        embeddings_existing=embedded,
        version_created=version is None,
        activated=activate,
        demoted=demoted,
        dry_run=True,
    )
