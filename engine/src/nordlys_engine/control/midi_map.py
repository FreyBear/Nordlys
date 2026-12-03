"""MIDI notes and control changes, mapped onto the same DJ commands.

``mido`` parses the messages. Opening a hardware port is optional and lives
in :mod:`nordlys_engine.platform.midi`.
"""

from __future__ import annotations

from dataclasses import dataclass

from nordlys_engine.control.commands import ControlCommand


@dataclass(frozen=True)
class MidiBinding:
    """One note or CC. ``kind`` is ``note`` or ``control``."""

    kind: str
    number: int
    command: str
    preset: str | None = None


# A small default for a pad controller. Any MIDI channel matches.
DEFAULT_BINDINGS: tuple[MidiBinding, ...] = (
    MidiBinding("note", 36, "black"),
    MidiBinding("note", 37, "punch"),
    MidiBinding("note", 38, "blitz"),
    MidiBinding("note", 39, "hold"),
    MidiBinding("note", 40, "next_scene"),
    MidiBinding("note", 41, "buildup"),
    MidiBinding("note", 42, "tap_tempo"),
    MidiBinding("note", 43, "smoke"),
    MidiBinding("note", 44, "house_light"),
    MidiBinding("note", 45, "color_preset", "birthday"),
    MidiBinding("note", 46, "color_preset", "sponsor"),
    MidiBinding("note", 47, "color_preset", "warm"),
    MidiBinding("note", 48, "color_preset", "cool"),
    MidiBinding("note", 49, "color_preset", "white"),
    MidiBinding("control", 1, "master"),
    MidiBinding("control", 2, "energy"),
    MidiBinding("control", 3, "strobe_limit"),
)


def commands_from_message(
    message: object,
    bindings: tuple[MidiBinding, ...] = DEFAULT_BINDINGS,
) -> list[ControlCommand]:
    """Map one mido message. An empty list means the message is not bound."""
    kind = getattr(message, "type", None)
    if kind not in {"note_on", "note_off", "control_change"}:
        return []
    if kind in {"note_on", "note_off"}:
        number = getattr(message, "note", None)
        velocity = getattr(message, "velocity", 0)
        if isinstance(velocity, bool) or not isinstance(velocity, int):
            velocity = 0
        if not isinstance(number, int):
            return []
        active = kind == "note_on" and velocity > 0
        found: list[ControlCommand] = []
        for binding in bindings:
            if binding.kind != "note" or binding.number != number:
                continue
            if binding.command == "color_preset":
                if active:
                    found.append(ControlCommand("color_preset", preset=binding.preset))
                continue
            if binding.command in {"next_scene", "tap_tempo", "smoke"}:
                if active:
                    found.append(ControlCommand(binding.command))
                continue
            if binding.command in {"hold", "house_light"}:
                if active:
                    found.append(ControlCommand(binding.command, active=True))
                continue
            found.append(
                ControlCommand(binding.command, active=active, hold_ms=800 if active else 0)
            )
        return found
    number = getattr(message, "control", None)
    value = getattr(message, "value", None)
    if not isinstance(number, int) or isinstance(value, bool) or not isinstance(value, int):
        return []
    found = []
    for binding in bindings:
        if binding.kind != "control" or binding.number != number:
            continue
        if binding.command == "strobe_limit":
            found.append(ControlCommand("strobe_limit", value=3 if value < 64 else 10))
        else:
            found.append(ControlCommand(binding.command, value=value / 127))
    return found
