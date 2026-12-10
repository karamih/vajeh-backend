from apps.game.models import GameSession


def add_sessions(
    player,
    stages,
    *,
    status: str = GameSession.Status.WON,
    stars: int | None = 3,
    guess_count: int = 10,
    attempt_number: int = 1,
) -> list[GameSession]:
    """One stage session per stage for `player`, in one query."""
    won = status == GameSession.Status.WON
    return GameSession.objects.bulk_create(
        [
            GameSession(
                player=player,
                mode=GameSession.Mode.STAGE,
                stage=stage,
                word_id=stage.word_id,
                status=status,
                stars=stars if won else None,
                guess_count=guess_count,
                attempt_number=attempt_number,
                was_guest=player.is_guest,
            )
            for stage in stages
        ]
    )
