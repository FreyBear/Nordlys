"""In-process pub/sub for timeline events.

Subscribers are called inline on the publishing thread and must not block.
A subscriber that raises is logged and skipped so playback continues.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from nordlys_engine.timeline.events import Event

logger = logging.getLogger(__name__)

Subscriber = Callable[[Event], None]
Unsubscribe = Callable[[], None]


class EventBus:
    """Fan out events to current subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[Subscriber] = []

    def subscribe(self, subscriber: Subscriber) -> Unsubscribe:
        with self._lock:
            self._subscribers.append(subscriber)

        def unsubscribe() -> None:
            with self._lock:
                if subscriber in self._subscribers:
                    self._subscribers.remove(subscriber)

        return unsubscribe

    def publish(self, event: Event) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber(event)
            except Exception:
                logger.exception("timeline subscriber failed")
