import uuid

import factory

from apps.accounts.tests.factories import UserFactory
from apps.players.models import Badge, Player, PlayerBadge


class PlayerFactory(factory.django.DjangoModelFactory):
    """A guest player."""

    class Meta:
        model = Player

    display_name = factory.Sequence(lambda n: f"Player {n}")
    guest_token = factory.LazyFunction(uuid.uuid4)


class UserPlayerFactory(PlayerFactory):
    """A player linked to a user account."""

    user = factory.SubFactory(UserFactory)
    guest_token = None


class BadgeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Badge
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"test_badge_{n}")
    name = factory.Sequence(lambda n: f"Test Badge {n}")
    description = "A test badge."
    icon_key = "star"


class PlayerBadgeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PlayerBadge

    player = factory.SubFactory(PlayerFactory)
    badge = factory.SubFactory(BadgeFactory)
