from django.apps import AppConfig


class PlayersConfig(AppConfig):
    name = "apps.players"

    def ready(self) -> None:
        from apps.players import schema  # noqa: F401  (registers the OpenAPI auth extension)
