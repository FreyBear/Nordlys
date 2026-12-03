"""Event timeline.

Publishes look-ahead ``timeline/0.1`` events on an in-process bus. OSC and
WebSocket bridges live in :mod:`nordlys_engine.timeline.osc` and
:mod:`nordlys_engine.api`.
"""

from nordlys_engine.timeline.bus import EventBus
from nordlys_engine.timeline.events import SCHEMA, Event, make_event
from nordlys_engine.timeline.publisher import TimelinePublisher

__all__ = [
    "SCHEMA",
    "Event",
    "EventBus",
    "TimelinePublisher",
    "make_event",
]
