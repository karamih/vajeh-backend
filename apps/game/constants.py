# Star rules (01-PRODUCT-SPEC §3.2). 3 stars: no hints and <= 25 guesses;
# 2 stars: <= 2 hints and <= 60 guesses; otherwise 1 star.
STAR_THREE_MAX_GUESSES = 25
STAR_THREE_MAX_HINTS = 0
STAR_TWO_MAX_GUESSES = 60
STAR_TWO_MAX_HINTS = 2

STAR_RULES = {
    "three": {"max_guesses": STAR_THREE_MAX_GUESSES, "max_hints": STAR_THREE_MAX_HINTS},
    "two": {"max_guesses": STAR_TWO_MAX_GUESSES, "max_hints": STAR_TWO_MAX_HINTS},
}

INT32_MAX = 2_147_483_647  # PostgreSQL integer limit: ms fields are clamped to it

CLOSE_GUESS_MAX_RANK = 1000  # a guess at this rank or better counts as "close" in the result
RESULT_CLOSEST_COUNT = 5
RESULT_NEIGHBOR_COUNT = 10
SHARE_SQUARES_MAX = 15
