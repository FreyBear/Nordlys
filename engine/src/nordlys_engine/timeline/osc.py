"""OSC mirror of timeline events.

Addresses are ``/timeline/<type>``. ``drop_in`` keeps the draft argument
order ``bars``, ``at_ms`` and then adds ``t_ms`` and ``confidence``.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from pythonosc.udp_client import SimpleUDPClient

from nordlys_engine.timeline.events import Event

logger = logging.getLogger(__name__)

OscArg = int | float | str


class OscOutput:
    """Send events as UDP OSC messages. Failures are logged, not raised."""

    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self._client = SimpleUDPClient(host, port)

    def send(self, event: Event) -> None:
        try:
            address, args = osc_message(event)
            self._client.send_message(address, args)
        except OSError:
            logger.warning("OSC send to %s:%s failed", self.host, self.port, exc_info=True)


def osc_message(event: Event) -> tuple[str, list[OscArg]]:
    """Map one event to an OSC address and typed arguments."""
    event_type = str(event["type"])
    data = event["data"]
    if not isinstance(data, dict):
        raise TypeError("event data must be an object")
    t_ms = _int(event["t_ms"])
    fields = _fields(event_type, t_ms, data)
    return f"/timeline/{event_type}", fields


def _fields(event_type: str, t_ms: int, data: dict[str, Any]) -> list[OscArg]:
    if event_type == "beat":
        return [
            t_ms,
            _float(data["bpm"]),
            _int(data["beat_in_bar"]),
            _int(data["bar"]),
            _int(data["phrase_bar"]),
        ]
    if event_type == "bar":
        return [t_ms, _int(data["bar"]), _float(data["bpm"]), _int(data["beats_per_bar"])]
    if event_type == "phrase":
        return [
            t_ms,
            _int(data["phrase"]),
            _int(data["bar"]),
            _int(data["bars"]),
            _float(data["bpm"]),
        ]
    if event_type == "drop_in":
        return [_int(data["bars"]), _int(data["at_ms"]), t_ms, _float(data["confidence"])]
    if event_type == "section":
        return [t_ms, str(data["name"]), _int(data["end_ms"]), _float(data["confidence"])]
    if event_type == "energy":
        return [t_ms, _float(data["now"]), json.dumps(data["horizon"], separators=(",", ":"))]
    if event_type == "state":
        return [t_ms, str(data["transport"]), _int(data["position_ms"])]
    if event_type == "status":
        return [str(data["version"]), str(data["transport"]), _int(data["position_ms"])]
    if event_type == "error":
        return [str(data["message"])]
    if event_type == "transition_in":
        return [
            t_ms,
            str(data["kind"]),
            _float(data["seconds"]),
            _int(data["at_ms"]),
            _int(data["duration_ms"]),
            str(data["to_track"]),
        ]
    if event_type == "track_change":
        return [t_ms, str(data["from_track"]), str(data["to_track"])]
    return [t_ms, json.dumps(data, separators=(",", ":"))]


def _int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"expected int, got {type(value).__name__}")
    return value


def _float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"expected float, got {type(value).__name__}")
    return float(value)
