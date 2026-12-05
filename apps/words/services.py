from apps.words.models import Word


def get_or_create_admin_word(text: str) -> Word:
    """Word row for an already-normalized text; created with source='admin' if missing."""
    word, _ = Word.objects.get_or_create(text=text, defaults={"source": Word.Source.ADMIN})
    return word


def is_word_blocked(text: str) -> bool:
    return Word.objects.filter(text=text, is_blocked=True).exists()
