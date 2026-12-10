from django.core.management.base import BaseCommand, CommandError

from apps.puzzles.services import approved_target_words
from apps.ranking.maintenance import find_stale_word_ids, rebuild_target_indexes
from apps.words.models import DictionaryVersion


class Command(BaseCommand):
    help = (
        "Rebuild the target index of every word used by an approved puzzle "
        "(daily or stage). Run it after activating a new dictionary."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--all", action="store_true", help="rebuild every target index")
        group.add_argument(
            "--stale",
            action="store_true",
            help="rebuild only missing or stale indexes (other dictionary or model)",
        )

    def handle(self, *args, **options):
        if not DictionaryVersion.objects.filter(is_active=True).exists():
            raise CommandError("no active dictionary: import and activate one first")
        words = approved_target_words()
        if not words:
            self.stdout.write("No approved puzzles found; nothing to rebuild.")
            return
        if options["stale"]:
            stale = find_stale_word_ids(word.pk for word in words)
            words = [word for word in words if word.pk in stale]
            if not words:
                self.stdout.write("Nothing to rebuild: every target index is up to date.")
                return

        self.stdout.write(f"Rebuilding {len(words)} target index(es)...")
        report = rebuild_target_indexes(words, on_progress=self._progress)
        self.stdout.write(f"Done: {len(report.built)} built, {len(report.failed)} failed.")
        if report.failed:
            raise CommandError(f"{len(report.failed)} target index(es) failed; see lines above")

    def _progress(self, position, total, word, build_ms, error):
        status = f"OK     {build_ms} ms" if error is None else f"FAILED {error}"
        self.stdout.write(f"[{position}/{total}] {word.text:<20} {status}")
