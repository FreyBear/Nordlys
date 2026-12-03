"""timeline/0.1 event objects.

The JSON Schema is ``docs/schemas/timeline-0.1.schema.json``. ``t_ms`` is the
master clock. ``horizon_ms`` is the look-ahead window that was in force when
the event was published, not the distance to the event.
"""

from __future__ import annotations

SCHEMA = "timeline/0.1"
DEFAULT_HORIZON_BARS = 16
MAX_ENERGY_HORIZON = 32

Event = dict[str, object]


def make_event(
    event_type: str,
    *,
    t_ms: int,
    plan_version: int,
    track_id: str,
    horizon_ms: int,
    data: dict[str, object],
    revises: int | None = None,
) -> Event:
    """Build one event dict. ``revises`` is omitted until a plan revision."""
    body: Event = {
        "schema": SCHEMA,
        "type": event_type,
        "t_ms": t_ms,
        "plan_version": plan_version,
        "track_id": track_id,
        "horizon_ms": horizon_ms,
        "data": data,
    }
    if revises is not None:
        body["revises"] = revises
    return body
