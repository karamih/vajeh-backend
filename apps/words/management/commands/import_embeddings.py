from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.words.importing import ImportDataError, import_reference_dictionary


class Command(BaseCommand):
    help = (
        "Import an offline-built dictionary directory (words.txt, embeddings.f32.npy, "
        "meta.json, SHA256SUMS). Verifies checksums and the model before writing anything."
    )

    def add_arguments(self, parser):
        parser.add_argument("directory", help="dictionary directory, e.g. /imports/dict-v1")
        parser.add_argument("--name", help="DictionaryVersion name (default: directory name)")
        parser.add_argument(
            "--activate",
            action="store_true",
            help="make this the active dictionary (reference words outside it are demoted)",
        )
        parser.add_argument("--dry-run", action="store_true", help="verify and report only")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        try:
            result = import_reference_dictionary(
                Path(options["directory"]),
                name=options["name"],
                activate=options["activate"],
                dry_run=dry_run,
            )
        except (OSError, ImportDataError) as exc:
            raise CommandError(str(exc)) from exc

        prefix = "[dry-run] " if dry_run else ""
        write = self.stdout.write
        verb = "Would import" if dry_run else "Imported"
        write(f"{prefix}{verb} dictionary {result.name!r}: {result.words_total} words")
        write(
            f"{prefix}Words: created {result.words_created}, "
            f"promoted to reference {result.words_promoted}"
        )
        write(
            f"{prefix}Embeddings: inserted {result.embeddings_inserted}, "
            f"already present {result.embeddings_existing}"
        )
        write(f"{prefix}Version: {'created' if result.version_created else 'already existed'}")
        if result.activated:
            write(f"{prefix}Activated (reference words demoted: {result.demoted})")
        else:
            write(f"{prefix}Not activated (add --activate to make it the active dictionary)")
        if dry_run:
            write("No changes were made.")
        else:
            write("Next: run `python manage.py rebuild_target_indexes --all` (Phase 04).")
