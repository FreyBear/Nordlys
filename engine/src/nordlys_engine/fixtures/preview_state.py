"""Turn a DMX frame back into the beams the 3D view draws.

The bytes are the ones ``PreviewOutput`` already published, after the safety
gate. Decoding them is how the simulator stays on the same data as the lamps.
"""

from __future__ import annotations

from dataclasses import dataclass

from nordlys_engine.dmx.safety import commanded_strobe_hz
from nordlys_engine.fixtures.model import (
    ChannelKind,
    FixtureLibrary,
    FixtureProfile,
    WheelSlot,
)
from nordlys_engine.fixtures.rig import RigFixture, beam_direction

DMX_CHANNELS = 512


@dataclass(frozen=True)
class BeamState:
    """One fixture, as the preview should draw it."""

    fixture_id: int
    intensity: float
    color: tuple[float, float, float]
    pan: float | None
    tilt: float | None
    strobe_hz: float
    origin: tuple[float, float, float]
    direction: tuple[float, float, float]


def beams_from_frames(
    fixtures: tuple[RigFixture, ...] | list[RigFixture],
    library: FixtureLibrary,
    frames: dict[int, bytes],
) -> tuple[BeamState, ...]:
    """One beam per fixture. A missing universe is a dark, still fixture."""
    beams: list[BeamState] = []
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        frame = frames.get(fixture.universe, b"")
        beams.append(_beam(fixture, profile, frame))
    return tuple(beams)


def beam_to_dict(beam: BeamState) -> dict[str, object]:
    return {
        "fixture_id": beam.fixture_id,
        "intensity": beam.intensity,
        "color": list(beam.color),
        "pan": beam.pan,
        "tilt": beam.tilt,
        "strobe_hz": beam.strobe_hz,
        "origin": list(beam.origin),
        "direction": list(beam.direction),
    }


def _beam(fixture: RigFixture, profile: FixtureProfile, frame: bytes) -> BeamState:
    def at(kind: ChannelKind) -> int | None:
        channel = profile.channel(kind)
        if channel is None:
            return None
        index = fixture.address - 1 + channel.offset
        if index < 0 or index >= len(frame) or index >= DMX_CHANNELS:
            return None
        return frame[index]

    dimmer = at(ChannelKind.INTENSITY)
    red = at(ChannelKind.RED)
    green = at(ChannelKind.GREEN)
    blue = at(ChannelKind.BLUE)
    wheel = profile.channel(ChannelKind.COLOR_WHEEL)
    pan_byte = at(ChannelKind.PAN)
    tilt_byte = at(ChannelKind.TILT)
    strobe = profile.channel(ChannelKind.STROBE)

    intensity = 0.0 if dimmer is None else dimmer / 255
    if red is None and green is None and blue is None and wheel is None:
        color = (1.0, 1.0, 1.0)
    elif red is not None or green is not None or blue is not None:
        color = (
            0.0 if red is None else red / 255,
            0.0 if green is None else green / 255,
            0.0 if blue is None else blue / 255,
        )
        if dimmer is None:
            intensity = max(color)
    else:
        slot_byte = at(ChannelKind.COLOR_WHEEL)
        color = _wheel_color(slot_byte, wheel.wheel if wheel is not None else ())

    pan = None if pan_byte is None else pan_byte / 255
    tilt = None if tilt_byte is None else tilt_byte / 255
    strobe_hz = 0.0
    if strobe is not None:
        value = at(ChannelKind.STROBE)
        if value is not None:
            hz = commanded_strobe_hz(value, strobe.spans)
            strobe_hz = 0.0 if hz is None else hz
    origin = (fixture.placement.x, fixture.placement.y, fixture.placement.z)
    return BeamState(
        fixture_id=fixture.id,
        intensity=intensity,
        color=color,
        pan=pan,
        tilt=tilt,
        strobe_hz=strobe_hz,
        origin=origin,
        direction=beam_direction(fixture.placement, pan, tilt),
    )


def _wheel_color(value: int | None, slots: tuple[WheelSlot, ...]) -> tuple[float, float, float]:
    if value is None or not slots:
        return (1.0, 1.0, 1.0)
    slot = min(slots, key=lambda item: abs(item.dmx - value))
    if slot.rgb is None:
        return (1.0, 1.0, 1.0)
    return slot.rgb
