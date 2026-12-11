from apps.core.throttles import PlayerRateThrottle


class GuessThrottle(PlayerRateThrottle):
    scope = "guess"  # 90/min per player


class HintThrottle(PlayerRateThrottle):
    scope = "hint"  # 30/min per player
