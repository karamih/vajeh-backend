from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.words.importing import ImportDataError, import_valid_words


class Command(BaseCommand):
    help = (
        "Add the valid-word list (word or word<TAB>zipf per line) as source='seed_valid'. "
        "Existing words are never changed. Idempotent."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", help="path of the word list, e.g. valid_200k.txt")
        parser.add_argument("--dry-run", action="store_true", help="report only, write nothing")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        try:
            result = import_valid_words(Path(options["file"]), dry_run=dry_run)
        except (OSError, ImportDataError) as exc:
            raise CommandError(str(exc)) from exc

        prefix = "[dry-run] " if dry_run else ""
        write = self.stdout.write
        write(
            f"{prefix}Read {result.total} words "
            f"(invalid lines: {result.invalid_count}, duplicates: {result.duplicate_count})"
        )
        if result.invalid_samples:
            write(f"{prefix}Invalid examples: {', '.join(result.invalid_samples)}")
        write(
            f"{prefix}Created: {result.created} | already present: {result.existing} | "
            f"zipf filled: {result.zipf_filled}"
        )
        if dry_run:
            write("No changes were made.")
