import numpy as np
from django.core.management.base import BaseCommand, CommandError

from apps.ranking.parity import ParityError, run_parity

MAX_FAILURE_LINES = 10


class Command(BaseCommand):
    help = (
        "Check the ranking engine against numpy brute force on the real dictionary: "
        "ranks, hints, index build time and guess latency. Rebuilds the targets' indexes."
    )

    def add_arguments(self, parser):
        parser.add_argument("--targets", nargs="+", default=["ocean", "king", "happy"])
        parser.add_argument("--reference-samples", type=int, default=200)
        parser.add_argument(
            "--other-samples",
            type=int,
            default=50,
            help="guesses outside the reference set (needs the embedder; 0 to skip)",
        )
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument(
            "--keep-indexes", action="store_true", help="check the stored indexes, do not rebuild"
        )
        parser.add_argument("--max-build-ms", type=int, default=3000, help="warn above this")

    def handle(self, *args, **options):
        write = self.stdout.write
        write(f"Checking {', '.join(options['targets'])} (loading reference vectors first)...")
        try:
            report = run_parity(
                options["targets"],
                reference_samples=options["reference_samples"],
                other_samples=options["other_samples"],
                seed=options["seed"],
                rebuild=not options["keep_indexes"],
            )
        except ParityError as exc:
            raise CommandError(str(exc)) from exc

        write(f"Reference vectors: {report.reference_words}")
        for t in report.targets:
            slow = "  SLOW" if t.build_ms > options["max_build_ms"] else ""
            write(f"\n== {t.word}: {t.ref_count} entries, index build {t.build_ms} ms{slow}")
            write(
                f"   reference guesses : {t.index_exact}/{t.reference_checked} match the index, "
                f"{t.brute_in_band}/{t.reference_checked} within the brute-force band "
                f"(exactly equal: {t.brute_exact})"
            )
            write(f"   other words       : {t.other_in_band}/{t.other_checked} within the band")
            write(
                f"   hints             : {t.hints_checked} checked, "
                f"{t.hints_unavailable} unavailable"
            )
            if t.rank_ms:
                p50, p95 = np.percentile(t.rank_ms, [50, 95])
                write(
                    f"   rank_guess        : p50 {p50:.1f} ms, p95 {p95:.1f} ms, "
                    f"max {max(t.rank_ms):.1f} ms ({len(t.rank_ms)} calls)"
                )
        for note in report.notes:
            write(f"\nNote: {note}")
        if report.ok:
            write("\nPASS")
            return
        failures = report.failures
        write(f"\nFAIL: {len(failures)} problem(s)")
        for failure in failures[:MAX_FAILURE_LINES]:
            write(f"  {failure}")
        raise CommandError(f"{len(failures)} parity check(s) failed")
