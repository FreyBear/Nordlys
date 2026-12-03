"""DJ commands shared by the UI, the web remote and MIDI."""

from __future__ import annotations

from dataclasses import dataclass

COMMANDS = (
    "master",
    "black",
    "punch",
    "blitz",
    "energy",
    "hold",
    "next_scene",
    "buildup",
    "tap_tempo",
    "color_preset",
    "smoke",
    "house_light",
)

MOMENTARY = frozenset({"black", "punch", "blitz", "buildup"})
FADERS = frozenset({"master", "energy"})
TOGGLES = frozenset({"hold", "house_light"})
# A held button must be refreshed. This cap is what stops a lost client leaving it on.
MAX_HOLD_MS = 1000

COLOR_PRESET_NAMES = frozenset({"birthday", "sponsor", "warm", "cool", "white", "theme", "clear"})


@dataclass(frozen=True)
class ControlCommand:
    """One button, fader or preset. ``active`` is None for triggers."""

    name: str
    active: bool | None = None
    value: float | None = None
    hold_ms: int | None = None
    preset: str | None = None


def parse_control(message: dict[str, object]) -> ControlCommand:
    """Read a ``control`` object. Raises ``ValueError`` when it is not one."""
    name = message.get("name")
    if not isinstance(name, str) or name not in COMMANDS and name != "strobe_limit":
        raise ValueError("unknown control")
    active = message.get("active")
    if active is not None and not isinstance(active, bool):
        raise ValueError("active must be a boolean")
    value = message.get("value")
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise ValueError("value must be a number")
    hold_ms = message.get("hold_ms")
    if hold_ms is not None and (isinstance(hold_ms, bool) or not isinstance(hold_ms, int)):
        raise ValueError("hold_ms must be an integer")
    preset = message.get("preset")
    if preset is not None and not isinstance(preset, str):
        raise ValueError("preset must be a string")
    if name == "color_preset" and isinstance(value, str):
        preset = value
    return ControlCommand(
        name=name,
        active=active if isinstance(active, bool) else None,
        value=float(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else None,
        hold_ms=hold_ms if isinstance(hold_ms, int) else None,
        preset=preset if isinstance(preset, str) else None,
    )
