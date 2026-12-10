from dataclasses import dataclass, field

from apps.core.exceptions import DomainError
from apps.embeddings.service import embed_words
from apps.ranking.similarity import reference_similarities
from apps.words.models import DictionaryVersion, Word
from apps.words.normalization import is_valid_word_format, normalize_word

ERROR_FORMAT = "Enter a single English word: 2-30 letters, a-z only."
ERROR_UNKNOWN = (
    "This word is not in the dictionary yet. Save the puzzle (unapproved) first, then preview it."
)
ERROR_BLOCKED = "This word is blocked and cannot be a puzzle target."
ERROR_NO_DICTIONARY = "No active dictionary: import and activate one first."
ERROR_NO_NEIGHBORS = "No reference words to compare with."


@dataclass
class NeighborPreview:
    word: str
    neighbors: list[tuple[int, str, float]] = field(default_factory=list)  # (rank, word, sim)
    error: str | None = None

    def as_dict(self) -> dict:
        return {
            "word": self.word,
            "error": self.error,
            "neighbors": [
                {"rank": rank, "word": text, "similarity": similarity}
                for rank, text, similarity in self.neighbors
            ],
        }


def neighbor_preview(raw: str, n: int = 30) -> NeighborPreview:
    """The n reference words closest to `raw`, with the ranks they would have (target = 1).

    A known word without a vector is embedded first (and logged). An unknown word is not
    created here: the admin saves the puzzle unapproved first, which creates the word.
    """
    text = normalize_word(raw)
    if not is_valid_word_format(text):
        return NeighborPreview(word=text or (raw or "")[:40], error=ERROR_FORMAT)
    word = Word.objects.filter(text=text).first()
    if word is None:
        return NeighborPreview(word=text, error=ERROR_UNKNOWN)
    if word.is_blocked:
        return NeighborPreview(word=text, error=ERROR_BLOCKED)
    if not DictionaryVersion.objects.filter(is_active=True).exists():
        return NeighborPreview(word=text, error=ERROR_NO_DICTIONARY)
    try:
        embed_words([word], "admin_save")
        rows = reference_similarities(word.pk, limit=n + 1)
    except DomainError as exc:
        return NeighborPreview(word=text, error=exc.message)

    rows = [(word_id, similarity) for word_id, similarity in rows if word_id != word.pk][:n]
    if not rows:
        return NeighborPreview(word=text, error=ERROR_NO_NEIGHBORS)
    texts = dict(
        Word.objects.filter(pk__in=[word_id for word_id, _ in rows]).values_list("pk", "text")
    )
    neighbors = [
        (position, texts[word_id], similarity)
        for position, (word_id, similarity) in enumerate(rows, start=2)
    ]
    return NeighborPreview(word=text, neighbors=neighbors)
