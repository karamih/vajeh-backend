"""The single similarity expression used for ranking (D-011).

Similarity is always computed by PostgreSQL as `1 - (candidate.vector <=> target.vector)`.
The target-index builder and the runtime guess path both go through this module, and numpy is
never used to compute a similarity: mixing SQL and numpy values causes float drift, which
shows up as off-by-one ranks.
"""

from django.conf import settings
from django.db import connection

from apps.ranking.exceptions import MissingEmbedding
from apps.words.models import Word, WordEmbedding


def similarity_sql(candidate: str, target: str) -> str:
    """The expression itself, for table aliases `candidate` and `target`."""
    return f"1 - ({candidate}.vector <=> {target}.vector)"


def _tables() -> tuple[str, str]:
    quote = connection.ops.quote_name
    return quote(WordEmbedding._meta.db_table), quote(Word._meta.db_table)


def similarity_to_target(target_word_id: int, guess_word_id: int) -> float:
    """Similarity of one guess to the target. Raises MissingEmbedding if either has no vector."""
    embeddings, _ = _tables()
    sql = (
        f"SELECT {similarity_sql('g', 't')} "
        f"FROM {embeddings} g, {embeddings} t "
        "WHERE g.word_id = %s AND g.model_key = %s AND t.word_id = %s AND t.model_key = %s"
    )
    key = settings.EMBEDDING_MODEL_KEY
    with connection.cursor() as cursor:
        cursor.execute(sql, [guess_word_id, key, target_word_id, key])
        row = cursor.fetchone()
    if row is None or row[0] is None:
        raise MissingEmbedding(
            f"no vector for target {target_word_id} or guess {guess_word_id} under {key!r}"
        )
    return float(row[0])


def reference_similarities(
    target_word_id: int, *, limit: int | None = None
) -> list[tuple[int, float]]:
    """(word_id, similarity) for reference words with a vector, best first.

    Ties are broken by word id so the order is deterministic. Includes the target itself when
    it is a reference word. Empty when the target has no vector.
    """
    embeddings, words = _tables()
    key = settings.EMBEDDING_MODEL_KEY
    sql = (
        f"SELECT e.word_id, {similarity_sql('e', 't')} AS sim "
        f"FROM {embeddings} e "
        f"JOIN {words} w ON w.id = e.word_id "
        f"CROSS JOIN (SELECT vector FROM {embeddings} WHERE word_id = %s AND model_key = %s) t "
        "WHERE w.is_reference AND e.model_key = %s "
        "ORDER BY sim DESC, e.word_id ASC"
    )
    params: list = [target_word_id, key, key]
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return [(int(word_id), float(sim)) for word_id, sim in cursor.fetchall()]
