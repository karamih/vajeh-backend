from django.db import migrations

# (code, name, description, icon_key) in display order.
BADGES = [
    ("first_win", "First Win", "Win your first puzzle.", "trophy"),
    ("wins_10", "Ten Wins", "Win 10 puzzles.", "medal"),
    ("wins_50", "Fifty Wins", "Win 50 puzzles.", "crown"),
    ("streak_3", "3-Day Streak", "Win the daily challenge 3 days in a row.", "flame"),
    ("streak_7", "Week Streak", "Win the daily challenge 7 days in a row.", "flame"),
    ("streak_30", "Month Streak", "Win the daily challenge 30 days in a row.", "flame"),
    ("no_hint_win", "Pure Mind", "Win a puzzle without using a hint.", "brain"),
    ("sniper", "Sniper", "Win a puzzle in 10 guesses or fewer.", "target"),
    ("stage_10", "Stage 10", "Complete 10 stages.", "flag"),
    ("stage_50", "Stage 50", "Complete 50 stages.", "flag"),
    ("stage_100", "Stage 100", "Complete 100 stages.", "flag"),
    ("daily_5", "Daily Regular", "Win 5 daily challenges.", "calendar"),
]


def seed_badges(apps, schema_editor):
    Badge = apps.get_model("players", "Badge")
    for order, (code, name, description, icon_key) in enumerate(BADGES, start=1):
        Badge.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "description": description,
                "icon_key": icon_key,
                "sort_order": order * 10,
            },
        )


def unseed_badges(apps, schema_editor):
    Badge = apps.get_model("players", "Badge")
    Badge.objects.filter(code__in=[b[0] for b in BADGES]).delete()


class Migration(migrations.Migration):
    dependencies = [("players", "0001_initial")]

    operations = [migrations.RunPython(seed_badges, unseed_badges)]