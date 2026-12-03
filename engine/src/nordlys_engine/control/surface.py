"""DJ control state.

Black, punch, blitz and build-up are momentary: they stay on only while a
client refreshes them, and a disconnect clears them. Hold and house light
are modes and stay until they are turned off.
"""

from __future__ import annotations

from dataclasses import dataclass

from nordlys_engine.control.commands import (
    COLOR_PRESET_NAMES,
    FADERS,
    MAX_HOLD_MS,
    MOMENTARY,
    TOGGLES,
    ControlCommand,
)
from nordlys_engine.dmx.safety import ShowSafety


@dataclass
class _Hold:
    owner: str
    until: float


class ControlSurface:
    """The twelve controls, plus the strobe setting's smoke timer."""

    def __init__(self, safety: ShowSafety) -> None:
        self.safety = safety
        self.master = 1.0
        self.energy = 0.5
        self.hold = False
        self.house = False
        self.color_preset: str | None = None
        self.next_requested = False
        self.tap_bpm: float | None = None
        self.tap_anchor_ms: int | None = None
        self._tap_positions: list[int] = []
        self.smoke_until = 0.0
        self.smoke_ready_at = 0.0
        self._holds: dict[str, _Hold] = {}
        self._build_release = False

    @property
    def black(self) -> bool:
        return "black" in self._holds

    @property
    def punch(self) -> bool:
        return "punch" in self._holds

    @property
    def blitz(self) -> bool:
        return "blitz" in self._holds

    @property
    def buildup(self) -> bool:
        return "buildup" in self._holds

    def apply(
        self, command: ControlCommand, owner: str, now: float, position_ms: int = 0
    ) -> str | None:
        """Apply one command. The return value is an error for the client."""
        name = command.name
        if name in FADERS:
            if command.value is None:
                return f"{name} needs a value"
            if not 0.0 <= command.value <= 1.0:
                return f"{name} must be between 0 and 1"
            if name == "master":
                self.master = command.value
            else:
                self.energy = command.value
            return None
        if name in MOMENTARY:
            return self._momentary(command, owner, now)
        if name in TOGGLES:
            if command.active is None:
                return f"{name} needs active"
            if name == "hold":
                self.hold = command.active
            else:
                self.house = command.active
            return None
        if name == "next_scene":
            self.next_requested = True
            return None
        if name == "tap_tempo":
            self._tap(position_ms)
            return None
        if name == "color_preset":
            preset = command.preset or ""
            if preset not in COLOR_PRESET_NAMES:
                return "unknown color preset"
            self.color_preset = None if preset in {"theme", "clear"} else preset
            return None
        if name == "smoke":
            return self._smoke(now)
        return f"unknown command: {name}"

    def release_owner(self, owner: str, now: float) -> None:
        """Clear momentary controls from one client. Does not fire a build-up hit."""
        del now
        for name, hold in list(self._holds.items()):
            if hold.owner == owner:
                self._holds.pop(name, None)

    def expire(self, now: float) -> None:
        """Drop holds whose refresh lease has run out."""
        for name, hold in list(self._holds.items()):
            if now >= hold.until:
                self._holds.pop(name, None)

    def consume_build_release(self) -> bool:
        """True once when build-up was released on purpose, not when it expired."""
        released = self._build_release
        self._build_release = False
        return released

    def consume_next(self) -> bool:
        requested = self.next_requested
        self.next_requested = False
        return requested

    def smoke_active(self, now: float) -> bool:
        return now < self.smoke_until

    def snapshot(self, now: float) -> dict[str, object]:
        """State the UI and the remote can draw."""
        return {
            "master": self.master,
            "energy": self.energy,
            "black": self.black,
            "punch": self.punch,
            "blitz": self.blitz,
            "hold": self.hold,
            "house_light": self.house,
            "buildup": self.buildup,
            "smoke": self.smoke_active(now),
            "color_preset": self.color_preset or "",
            "tap_bpm": self.tap_bpm,
            "strobe_hz": self.safety.max_strobe_hz,
            "next_scene": self.next_requested,
        }

    def _momentary(self, command: ControlCommand, owner: str, now: float) -> str | None:
        name = command.name
        if command.active:
            hold_ms = command.hold_ms if command.hold_ms is not None else 400
            if hold_ms < 0:
                return "hold_ms must be >= 0"
            until = now + min(hold_ms, MAX_HOLD_MS) / 1000
            self._holds[name] = _Hold(owner, until)
            return None
        if name == "buildup" and name in self._holds:
            self._build_release = True
        self._holds.pop(name, None)
        return None

    def _tap(self, position_ms: int) -> None:
        self._tap_positions = [item for item in self._tap_positions if position_ms - item <= 8_000]
        self._tap_positions.append(position_ms)
        intervals = [
            later - earlier
            for earlier, later in zip(self._tap_positions, self._tap_positions[1:], strict=False)
            if 200 <= later - earlier <= 2_000
        ]
        if not intervals:
            return
        average = sum(intervals) / len(intervals)
        self.tap_bpm = 60_000 / average
        self.tap_anchor_ms = position_ms

    def _smoke(self, now: float) -> str | None:
        if self.smoke_until <= now < self.smoke_ready_at:
            return "smoke is cooling down"
        if now < self.smoke_until:
            return None
        self.smoke_until = now + self.safety.smoke_max_s
        self.smoke_ready_at = self.smoke_until + self.safety.smoke_cooldown_s
        return None
