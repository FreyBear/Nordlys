"""Render capability looks to DMX, with the fallbacks from SPEC M2.3.

Missing color becomes intensity. A missing strobe channel blinks the dimmer.
Missing pan and tilt are left alone. The safety gate, not this module, is
what enforces the strobe ceiling.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from nordlys_engine.dmx.safety import ShowSafety, encode_strobe
from nordlys_engine.fixtures.model import (
    ChannelKind,
    FixtureLibrary,
    FixtureProfile,
    PatchedFixture,
    WheelSlot,
)

DMX_CHANNELS = 512


@dataclass(frozen=True)
class FixtureLook:
    """What one fixture should do, before channel mapping."""

    intensity: float
    color: tuple[float, float, float]
    pan: float | None
    tilt: float | None
    strobe_hz: float
    smoke: float


def render_frames(
    fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture],
    library: FixtureLibrary,
    looks: dict[int, FixtureLook],
    position_ms: int,
    safety: ShowSafety,
) -> dict[int, bytes]:
    """One 512-byte frame per universe that has a fixture."""
    frames: dict[int, bytearray] = {}
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        look = looks.get(fixture.id, FixtureLook(0.0, (0.0, 0.0, 0.0), None, None, 0.0, 0.0))
        frame = frames.setdefault(fixture.universe, bytearray(DMX_CHANNELS))
        _render_fixture(frame, fixture, profile, look, position_ms, safety)
    return {universe: bytes(frame) for universe, frame in frames.items()}


def _render_fixture(
    frame: bytearray,
    fixture: PatchedFixture,
    profile: FixtureProfile,
    look: FixtureLook,
    position_ms: int,
    safety: ShowSafety,
) -> None:
    has_dimmer = profile.channel(ChannelKind.INTENSITY) is not None
    has_color = any(
        profile.channel(kind) is not None
        for kind in (ChannelKind.RED, ChannelKind.GREEN, ChannelKind.BLUE, ChannelKind.COLOR_WHEEL)
    )
    has_strobe = profile.channel(ChannelKind.STROBE) is not None
    intensity = _clamp01(look.intensity)
    # Dimmer-only fixtures express color as brightness. That is the fallback.
    if not has_color:
        intensity *= _brightness(look.color)
    strobe_hz = max(0.0, look.strobe_hz)
    if not has_strobe and strobe_hz > 0:
        limited = min(strobe_hz, safety.max_strobe_hz)
        if not _blink_on(position_ms, limited):
            intensity = 0.0
    has_pan_fine = profile.channel(ChannelKind.PAN_FINE) is not None
    has_tilt_fine = profile.channel(ChannelKind.TILT_FINE) is not None
    pan_coarse, pan_fine = (
        _split16(look.pan)
        if (look.pan is not None and has_pan_fine)
        else (_byte(look.pan or 0.0), 0)
    )
    tilt_coarse, tilt_fine = (
        _split16(look.tilt)
        if (look.tilt is not None and has_tilt_fine)
        else (_byte(look.tilt or 0.0), 0)
    )
    color = look.color
    for channel in profile.channels:
        index = fixture.address - 1 + channel.offset
        if index < 0 or index >= DMX_CHANNELS:
            continue
        if channel.kind is ChannelKind.INTENSITY:
            frame[index] = _byte(intensity)
        elif channel.kind is ChannelKind.RED:
            frame[index] = _byte(color[0] if has_dimmer else color[0] * intensity)
        elif channel.kind is ChannelKind.GREEN:
            frame[index] = _byte(color[1] if has_dimmer else color[1] * intensity)
        elif channel.kind is ChannelKind.BLUE:
            frame[index] = _byte(color[2] if has_dimmer else color[2] * intensity)
        elif channel.kind is ChannelKind.WHITE:
            frame[index] = _byte(max(color) if has_dimmer else max(color) * intensity)
        elif channel.kind is ChannelKind.AMBER:
            frame[index] = _byte((color[0] * 0.6 + color[1] * 0.3) if has_dimmer else 0.0)
        elif channel.kind is ChannelKind.COLOR_WHEEL:
            frame[index] = _nearest_slot(color, channel.wheel)
        elif channel.kind is ChannelKind.STROBE:
            frame[index] = encode_strobe(min(strobe_hz, safety.max_strobe_hz), channel.spans)
        elif channel.kind is ChannelKind.PAN and look.pan is not None:
            frame[index] = pan_coarse
        elif channel.kind is ChannelKind.PAN_FINE and look.pan is not None:
            frame[index] = pan_fine
        elif channel.kind is ChannelKind.TILT and look.tilt is not None:
            frame[index] = tilt_coarse
        elif channel.kind is ChannelKind.TILT_FINE and look.tilt is not None:
            frame[index] = tilt_fine
        elif channel.kind is ChannelKind.SMOKE:
            frame[index] = 255 if look.smoke > 0 else 0
        elif channel.kind is ChannelKind.ZOOM:
            frame[index] = 127


def _blink_on(position_ms: int, hz: float) -> bool:
    """Square wave that is never faster than ``hz``. The period is rounded up."""
    if hz <= 0:
        return True
    period = max(1, math.ceil(1000.0 / hz))
    return (position_ms % period) < (period / 2)


def _nearest_slot(color: tuple[float, float, float], wheel: tuple[WheelSlot, ...]) -> int:
    if not wheel:
        return 0

    def distance(slot: WheelSlot) -> float:
        rgb = slot.rgb if slot.rgb is not None else (1.0, 1.0, 1.0)
        return sum((left - right) ** 2 for left, right in zip(color, rgb, strict=True))

    return min(wheel, key=distance).dmx


def _brightness(color: tuple[float, float, float]) -> float:
    return max(color) if any(color) else 1.0


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


def _byte(value: float) -> int:
    return int(round(_clamp01(value) * 255))


def _split16(value: float) -> tuple[int, int]:
    """Encode a 0..1 fraction as big-endian 16-bit DMX (coarse, fine)."""
    raw = int(round(_clamp01(value) * 65_535))
    return (raw >> 8) & 0xFF, raw & 0xFF
