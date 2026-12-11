from collections.abc import Iterable

from apps.analytics.models import AnalyticsEvent
from apps.players.models import Player

# Events the BROWSER may send. The others in 03-DATABASE (signup, login, level_up, badge_earned,
# hint_used, give_up) are written by the server in Phase 06 and must not be forgeable.
CLIENT_EVENT_NAMES = (
    "ad_slot_view",
    "guest_limit_hit",
    "pwa_installed",
    "session_start",
    "share_click",
)
MAX_EVENTS_PER_REQUEST = 20
MAX_PROPS_BYTES = 2000


def record_client_events(player: Player, events: Iterable[dict]) -> int:
    """Store a validated batch. The client timestamp is ignored: only the server clock counts."""
    rows = [
        AnalyticsEvent(
            player=player,
            name=event["name"],
            props=event.get("props") or {},
            platform=player.first_platform,
        )
        for event in events
    ]
    AnalyticsEvent.objects.bulk_create(rows)
    return len(rows)
