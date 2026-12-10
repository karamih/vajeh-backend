from django.core.management.base import BaseCommand, CommandError

from apps.core.exceptions import DomainError, InvalidWordFormat
from apps.core.utils import describe_exception
from apps.ranking.builder import build_target_index
from apps.ranking.exceptions import IndexBuildError
from apps.ranking.service import get_loaded_index, neighbor_word_ids
from apps.words.models import Word
from apps.words.normalization import normalize_and_validate


class Command(BaseCommand):
    help = "Build (or rebuild) the target index of one word and print its closest words."

    def add_arguments(self, parser):
        parser.add_argument("word", help="an existing word, e.g. ocean")
        parser.add_argument("--neighbors", type=int, default=10, help="how many to print")

    def handle(self, *args, **options):
        raw = options["word"]
        try:
            text = normalize_and_validate(raw)
        except InvalidWordFormat as exc:
            raise CommandError(f"{raw!r} is not a valid word: 2-30 letters, a-z only") from exc
        word = Word.objects.filter(text=text).first()
        if word is None:
            raise CommandError(
                f"unknown word {text!r}: add it with import_valid_words or in the admin"
            )
        if word.is_blocked:
            raise CommandError(f"{text!r} is blocked")
        try:
            index = build_target_index(word, context="rebuild")
        except (IndexBuildError, DomainError) as exc:
            raise CommandError(describe_exception(exc)) from exc

        self.stdout.write(
            f"Built index for {text!r}: {index.ref_count} entries, {index.build_ms} ms"
        )
        loaded = get_loaded_index(word.pk)
        ids = neighbor_word_ids(loaded, max(0, options["neighbors"]))
        if not ids:
            return
        texts = dict(Word.objects.filter(pk__in=ids).values_list("pk", "text"))
        self.stdout.write("Closest words:")
        for position, word_id in enumerate(ids, start=1):  # array position; rank = position + 1
            self.stdout.write(
                f"  #{position + 1:<4} {texts[word_id]:<20} {loaded.sims[position]:.3f}"
            )
