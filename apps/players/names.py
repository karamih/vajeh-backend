import random
from typing import NamedTuple

ADJECTIVES = (
    "Bold",
    "Brave",
    "Calm",
    "Cheerful",
    "Clever",
    "Curious",
    "Daring",
    "Eager",
    "Gentle",
    "Happy",
    "Jolly",
    "Keen",
    "Lively",
    "Mighty",
    "Nimble",
    "Playful",
    "Quick",
    "Sunny",
    "Witty",
    "Zesty",
)
ANIMALS = (
    "badger",
    "dolphin",
    "falcon",
    "fox",
    "hedgehog",
    "heron",
    "koala",
    "llama",
    "lynx",
    "otter",
    "owl",
    "panda",
    "penguin",
    "rabbit",
    "raccoon",
    "seal",
    "tiger",
    "turtle",
    "whale",
    "wolf",
)
AVATAR_KEYS = ANIMALS  # preset avatars: one per animal


class Identity(NamedTuple):
    display_name: str
    avatar_key: str


def generate_identity(rng: random.Random | None = None) -> Identity:
    """A friendly random name like 'Curious Fox 482' and the matching avatar key 'fox'."""
    rng = rng or random.Random()
    adjective = rng.choice(ADJECTIVES)
    animal = rng.choice(ANIMALS)
    return Identity(f"{adjective} {animal.capitalize()} {rng.randint(100, 999)}", animal)
