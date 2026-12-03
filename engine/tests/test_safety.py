"""Strobe ceiling, intensity cap and pan/tilt limits."""

from __future__ import annotations

import pytest

from nordlys_engine.dmx.output import NullOutput
from nordlys_engine.dmx.safety import (
    STROBE_CEILING_HZ,
    STROBE_SENSITIVE_HZ,
    SafetyGate,
    ShowSafety,
    bindings,
    commanded_strobe_hz,
    rising_edges,
)
from nordlys_engine.fixtures.builtin import HEAD_STROBE_SPANS, library_with_builtins
from nordlys_engine.fixtures.model import (
    ChannelDef,
    ChannelKind,
    FixtureClass,
    FixtureLibrary,
    FixtureLimits,
    FixtureProfile,
    ForbiddenZone,
    PatchedFixture,
    Role,
)


def _head(limits: FixtureLimits | None = None) -> tuple[FixtureLibrary, PatchedFixture]:
    library = library_with_builtins()
    fixture = PatchedFixture(
        1, "nordlys/head", "7ch", 1, 1, Role.EFFECT, limits=limits or FixtureLimits()
    )
    return library, fixture


def _gate(
    limits: FixtureLimits | None = None, hz: float = STROBE_CEILING_HZ
) -> tuple[SafetyGate, PatchedFixture]:
    library, fixture = _head(limits)
    gate = SafetyGate(NullOutput(), ShowSafety(max_strobe_hz=hz), bindings([fixture], library))
    return gate, fixture


def test_strobe_limit_cannot_exceed_ten_hertz() -> None:
    safety = ShowSafety()
    assert safety.max_strobe_hz == STROBE_CEILING_HZ
    safety.set_max_strobe_hz(STROBE_SENSITIVE_HZ)
    assert safety.max_strobe_hz == 3
    with pytest.raises(ValueError):
        safety.set_max_strobe_hz(11)
    with pytest.raises(ValueError):
        ShowSafety(max_strobe_hz=0)


def test_rate_channel_is_clamped_to_the_ceiling() -> None:
    gate, _fixture = _gate()
    # DMX 249 on the built-in head is the top of a 1–20 Hz strobe curve.
    frame = bytearray(512)
    frame[4] = 249
    gate.set_time_ms(0)
    safe = gate.send_frame(1, bytes(frame))
    hz = commanded_strobe_hz(safe[4], HEAD_STROBE_SPANS)
    assert hz is not None
    assert hz <= STROBE_CEILING_HZ


def test_sensitive_setting_lowers_the_rate_channel_to_three_hertz() -> None:
    gate, _fixture = _gate(hz=STROBE_SENSITIVE_HZ)
    frame = bytearray(512)
    frame[4] = 249
    gate.set_time_ms(0)
    safe = gate.send_frame(1, bytes(frame))
    hz = commanded_strobe_hz(safe[4], HEAD_STROBE_SPANS)
    assert hz is not None
    assert hz <= STROBE_SENSITIVE_HZ


def test_intensity_blink_cannot_exceed_the_ceiling() -> None:
    library = FixtureLibrary()
    library.add(
        FixtureProfile(
            key="blink",
            name="Blink",
            manufacturer="Nordlys",
            fixture_class=FixtureClass.DIMMER,
            mode="1ch",
            channels=(ChannelDef(0, ChannelKind.INTENSITY),),
            source="test",
        )
    )
    fixture = PatchedFixture(1, "blink", "1ch", 1, 1, Role.WASH)
    for limit in (STROBE_CEILING_HZ, STROBE_SENSITIVE_HZ):
        gate = SafetyGate(
            NullOutput(), ShowSafety(max_strobe_hz=limit), bindings([fixture], library)
        )
        levels: list[int] = []
        # 25 ms frames, on/off every frame: a 20 Hz blink if the gate did nothing.
        for step in range(80):
            gate.set_time_ms(step * 25)
            raw = bytes([255 if step % 2 == 0 else 0]) + bytes(511)
            levels.append(gate.send_frame(1, raw)[0])
        edges = rising_edges(levels)
        assert edges
        intervals = [edges[index + 1] - edges[index] for index in range(len(edges) - 1)]
        fastest = min(intervals) * 0.025
        assert 1 / fastest <= limit + 1e-6


def test_intensity_cap_and_pan_limit() -> None:
    limits = FixtureLimits(max_intensity=0.5, pan_max=0.25, tilt_max=0.25)
    gate, _fixture = _gate(limits)
    frame = bytearray(512)
    frame[0] = 255
    frame[1] = 255
    frame[5] = 255
    frame[6] = 255
    gate.set_time_ms(0)
    safe = gate.send_frame(1, bytes(frame))
    assert safe[0] <= 128
    assert safe[5] <= int(round(0.25 * 255))
    assert safe[6] <= int(round(0.25 * 255))
    # Color is not scaled again when a dimmer carries the cap.
    assert safe[1] == 255


def test_forbidden_pan_zone_is_pushed_out() -> None:
    limits = FixtureLimits(forbidden=(ForbiddenZone(0.4, 0.6, 0.4, 0.6),))
    gate, _fixture = _gate(limits)
    frame = bytearray(512)
    frame[5] = 128  # pan 0.5
    frame[6] = 128  # tilt 0.5
    gate.set_time_ms(0)
    safe = gate.send_frame(1, bytes(frame))
    pan = safe[5] / 255
    assert pan <= 0.4 or pan >= 0.6
