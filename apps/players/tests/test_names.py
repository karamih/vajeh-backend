import random
import re

from apps.players.names import ADJECTIVES, ANIMALS, AVATAR_KEYS, generate_identity


def test_name_format_and_matching_avatar():
    identity = generate_identity(random.Random(1))
    assert re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+ \d{3}", identity.display_name)
    adjective, animal, _ = identity.display_name.split(" ")
    assert adjective in ADJECTIVES
    assert identity.avatar_key == animal.lower()
    assert identity.avatar_key in AVATAR_KEYS


def test_same_seed_same_identity():
    assert generate_identity(random.Random(7)) == generate_identity(random.Random(7))


def test_every_generated_name_fits_the_field():
    rng = random.Random(3)
    for _ in range(500):
        identity = generate_identity(rng)
        assert len(identity.display_name) <= 40
        assert identity.avatar_key in ANIMALS


def test_there_are_enough_combinations():
    assert len(ADJECTIVES) * len(ANIMALS) * 900 > 300_000
