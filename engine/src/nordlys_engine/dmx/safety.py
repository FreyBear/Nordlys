"""Last word before a DMX frame leaves the engine.

Scenes, buttons and fixture profiles all pass through here. The strobe
ceiling is 10 Hz. A show can lower it, including to the 3 Hz setting for a
sensitive audience, and cannot raise it.
"""

from __future__ import annotations

from dataclasses import dataclass

from nordlys_engine.dmx.output import DMX_CHANNELS, DmxOutput
from nordlys_engine.fixtures.model import (
    ChannelKind,
    FixtureLibrary,
    FixtureProfile,
    ForbiddenZone,
    PatchedFixture,
    StrobeSpan,
)

STROBE_CEILING_HZ = 10.0
STROBE_SENSITIVE_HZ = 3.0
# A flash is a rise from near-off to clearly on. Musical pulses that never
# reach black are not flashes.
OFF_LEVEL = 16
ON_LEVEL = 200


class ShowSafety:
    """Limits that apply to every frame. One instance is shared with the buttons."""

    def __init__(
        self,
        max_strobe_hz: float = STROBE_CEILING_HZ,
        max_intensity: float = 1.0,
        smoke_max_s: float = 5.0,
        smoke_cooldown_s: float = 20.0,
    ) -> None:
        if isinstance(max_intensity, bool) or not isinstance(max_intensity, (int, float)):
            raise ValueError("max intensity must be a number")
        if not 0.0 <= float(max_intensity) <= 1.0:
            raise ValueError("max intensity must be between 0 and 1")
        if smoke_max_s <= 0 or smoke_cooldown_s < 0:
            raise ValueError("smoke timing must be positive")
        self.max_intensity = float(max_intensity)
        # Starting values, not a measured machine limit. Configurable.
        self.smoke_max_s = float(smoke_max_s)
        self.smoke_cooldown_s = float(smoke_cooldown_s)
        self.max_strobe_hz = STROBE_CEILING_HZ
        self.set_max_strobe_hz(max_strobe_hz)

    def set_max_strobe_hz(self, hz: float) -> None:
        """Set the ceiling. Values above 10 Hz are rejected. 3 Hz is the sensitive setting."""
        if isinstance(hz, bool) or not isinstance(hz, (int, float)):
            raise ValueError("strobe limit must be a number")
        if float(hz) <= 0 or float(hz) > STROBE_CEILING_HZ:
            raise ValueError(f"strobe limit must be above 0 and at most {STROBE_CEILING_HZ:g} Hz")
        self.max_strobe_hz = float(hz)


@dataclass(frozen=True)
class BoundChannel:
    """A patched channel the gate knows how to limit."""

    universe: int
    index: int
    kind: ChannelKind
    fixture_id: int
    spans: tuple[StrobeSpan, ...]
    max_intensity: float
    pan_min: float
    pan_max: float
    tilt_min: float
    tilt_max: float
    max_pan_per_s: float | None
    max_tilt_per_s: float | None
    max_dimmer_per_s: float | None
    forbidden: tuple[ForbiddenZone, ...]
    blink_limited: bool


def bindings(
    fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture], library: FixtureLibrary
) -> tuple[BoundChannel, ...]:
    """Expand a patch into absolute DMX indexes."""
    found: list[BoundChannel] = []
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        found.extend(_bind_fixture(fixture, profile))
    return tuple(found)


def commanded_strobe_hz(value: int, spans: tuple[StrobeSpan, ...]) -> float | None:
    """Hertz encoded by ``value``, or None when the value is not a rate."""
    for span in spans:
        if span.effect != "strobe" or span.hz_from is None or span.hz_to is None:
            continue
        if span.dmx_from <= value <= span.dmx_to:
            if span.dmx_to == span.dmx_from:
                return max(span.hz_from, span.hz_to)
            span_width = span.dmx_to - span.dmx_from
            fraction = (value - span.dmx_from) / span_width
            return span.hz_from + fraction * (span.hz_to - span.hz_from)
    return None


def encode_strobe(hz: float, spans: tuple[StrobeSpan, ...]) -> int:
    """DMX value for ``hz``, or an open shutter when ``hz`` is 0 or impossible."""
    if hz <= 0:
        return _static_shutter(spans, "open")
    best: tuple[float, int] | None = None
    for span in spans:
        if span.effect != "strobe" or span.hz_from is None or span.hz_to is None:
            continue
        low = min(span.hz_from, span.hz_to)
        high = max(span.hz_from, span.hz_to)
        if low > hz:
            continue
        target = min(hz, high)
        dmx = _dmx_for_target(span, target)
        achieved = commanded_strobe_hz(dmx, (span,))
        if achieved is None:
            continue
        step = -1 if span.hz_to >= span.hz_from else 1
        while achieved > hz + 1e-6:
            nxt = dmx + step
            if nxt < span.dmx_from or nxt > span.dmx_to:
                break
            dmx = nxt
            achieved = commanded_strobe_hz(dmx, (span,)) or 0.0
        if achieved <= hz + 1e-9 and (best is None or achieved > best[0]):
            best = (achieved, dmx)
    if best is None:
        return _static_shutter(spans, "open")
    return best[1]


def clamp_strobe_dmx(value: int, spans: tuple[StrobeSpan, ...], limit_hz: float) -> int:
    """Lower a rate command to ``limit_hz``. Non-rate values are unchanged."""
    hz = commanded_strobe_hz(value, spans)
    if hz is None or hz <= limit_hz:
        return value
    return encode_strobe(limit_hz, spans)


def rising_edges(levels: list[int], *, on: int = ON_LEVEL, off: int = OFF_LEVEL) -> list[int]:
    """Indexes where the level crosses from below ``off`` to at least ``on``."""
    found: list[int] = []
    previous = 0
    for index, level in enumerate(levels):
        if previous < off and level >= on:
            found.append(index)
        previous = level
    return found


class SafetyGate:
    """Clamp every frame, then forward it. This is the only path to an output."""

    def __init__(
        self,
        output: DmxOutput,
        safety: ShowSafety,
        channels: tuple[BoundChannel, ...] | list[BoundChannel],
    ) -> None:
        self._output = output
        self.safety = safety
        self._channels = tuple(channels)
        self._by_universe: dict[int, tuple[BoundChannel, ...]] = {}
        for channel in self._channels:
            self._by_universe.setdefault(channel.universe, ())
            self._by_universe[channel.universe] = (*self._by_universe[channel.universe], channel)
        self._time_ms = 0
        self._applied_ms: int | None = None
        self._frame_ms: int | None = None
        self._dt = 0.0
        self._level: dict[tuple[int, int], int] = {}
        self._rise_ms: dict[tuple[int, int], float] = {}

    def replace_channels(self, channels: tuple[BoundChannel, ...] | list[BoundChannel]) -> None:
        """Point the gate at a new patch without closing the output."""
        self._channels = tuple(channels)
        self._by_universe = {}
        for channel in self._channels:
            self._by_universe.setdefault(channel.universe, ())
            self._by_universe[channel.universe] = (*self._by_universe[channel.universe], channel)

    def set_time_ms(self, time_ms: int) -> None:
        """Clock for slew and for the strobe edge limiter. Call once per frame."""
        self._time_ms = time_ms

    def send_frame(self, universe: int, data: bytes) -> bytes:
        """Clamp ``data`` and forward the safe bytes. Returns the safe frame."""
        self._roll_clock()
        safe = self._clamp(universe, data)
        self._output.send_frame(universe, safe)
        return safe

    def close(self) -> None:
        self._output.close()

    def _roll_clock(self) -> None:
        if self._applied_ms == self._time_ms:
            return
        previous = self._frame_ms
        if previous is None or self._time_ms < previous:
            self._dt = 0.0
            if previous is not None and self._time_ms < previous:
                self._level.clear()
                self._rise_ms.clear()
        else:
            self._dt = (self._time_ms - previous) / 1000
        self._frame_ms = self._time_ms
        self._applied_ms = self._time_ms

    def _clamp(self, universe: int, data: bytes) -> bytes:
        buffer = bytearray(DMX_CHANNELS)
        buffer[: min(len(data), DMX_CHANNELS)] = data[:DMX_CHANNELS]
        channels = self._by_universe.get(universe, ())
        clamped_pan: set[int] = set()
        clamped_tilt: set[int] = set()
        for channel in channels:
            raw = buffer[channel.index]
            if channel.kind is ChannelKind.STROBE:
                buffer[channel.index] = self._strobe(channel, raw)
            elif channel.kind is ChannelKind.PAN:
                clamped = self._axis(
                    channel, raw, channel.pan_min, channel.pan_max, channel.max_pan_per_s
                )
                buffer[channel.index] = clamped
                if clamped != raw:
                    clamped_pan.add(channel.fixture_id)
            elif channel.kind is ChannelKind.TILT:
                clamped = self._axis(
                    channel, raw, channel.tilt_min, channel.tilt_max, channel.max_tilt_per_s
                )
                buffer[channel.index] = clamped
                if clamped != raw:
                    clamped_tilt.add(channel.fixture_id)
            elif channel.kind is ChannelKind.INTENSITY or channel.blink_limited:
                capped = int(round(raw * min(self.safety.max_intensity, channel.max_intensity)))
                limited = self._slew(channel, capped, channel.max_dimmer_per_s)
                buffer[channel.index] = self._edges(channel, limited)
            else:
                buffer[channel.index] = raw
        zoned_pan = self._apply_zones(buffer, channels)
        clamped_pan.update(zoned_pan)
        for channel in channels:
            if channel.kind is ChannelKind.PAN_FINE and channel.fixture_id in clamped_pan:
                buffer[channel.index] = 0
            elif channel.kind is ChannelKind.TILT_FINE and channel.fixture_id in clamped_tilt:
                buffer[channel.index] = 0
        return bytes(buffer)

    def _strobe(self, channel: BoundChannel, raw: int) -> int:
        hz = commanded_strobe_hz(raw, channel.spans)
        if hz is not None:
            value = clamp_strobe_dmx(raw, channel.spans, self.safety.max_strobe_hz)
            self._level[(channel.universe, channel.index)] = value
            return value
        return self._edges(channel, raw)

    def _axis(
        self,
        channel: BoundChannel,
        raw: int,
        low: float,
        high: float,
        speed: float | None,
    ) -> int:
        fraction = min(high, max(low, raw / 255))
        target = int(round(fraction * 255))
        key = (channel.universe, channel.index)
        if speed is not None and self._dt > 0 and key in self._level:
            previous = self._level[key]
            max_delta = speed * self._dt * 255
            delta = min(max(target - previous, -max_delta), max_delta)
            target = int(round(previous + delta))
        self._level[key] = target
        return target

    def _slew(self, channel: BoundChannel, target: int, speed: float | None) -> int:
        key = (channel.universe, channel.index)
        if speed is None or self._dt <= 0 or key not in self._level:
            return target
        previous = self._level[key]
        max_delta = speed * self._dt * 255
        delta = min(max(target - previous, -max_delta), max_delta)
        return int(round(previous + delta))

    def _edges(self, channel: BoundChannel, value: int) -> int:
        if not channel.blink_limited and channel.kind is not ChannelKind.STROBE:
            self._level[(channel.universe, channel.index)] = value
            return value
        key = (channel.universe, channel.index)
        previous = self._level.get(key, 0)
        if previous < OFF_LEVEL and value >= ON_LEVEL:
            last = self._rise_ms.get(key)
            minimum = 1000.0 / self.safety.max_strobe_hz
            if last is not None and (self._time_ms - last) < minimum - 1e-6:
                value = 0
            else:
                self._rise_ms[key] = float(self._time_ms)
        self._level[key] = value
        return value

    def _apply_zones(self, buffer: bytearray, channels: tuple[BoundChannel, ...]) -> set[int]:
        adjusted: set[int] = set()
        pans = {
            channel.fixture_id: channel for channel in channels if channel.kind is ChannelKind.PAN
        }
        tilts = {
            channel.fixture_id: channel for channel in channels if channel.kind is ChannelKind.TILT
        }
        for fixture_id, pan in pans.items():
            tilt = tilts.get(fixture_id)
            if tilt is None or not pan.forbidden:
                continue
            pan_fraction = buffer[pan.index] / 255
            tilt_fraction = buffer[tilt.index] / 255
            for zone in pan.forbidden:
                inside = (
                    zone.pan_min <= pan_fraction <= zone.pan_max
                    and zone.tilt_min <= tilt_fraction <= zone.tilt_max
                )
                if not inside:
                    continue
                if abs(pan_fraction - zone.pan_min) <= abs(pan_fraction - zone.pan_max):
                    pan_fraction = zone.pan_min
                else:
                    pan_fraction = zone.pan_max
                buffer[pan.index] = int(round(pan_fraction * 255))
                self._level[(pan.universe, pan.index)] = buffer[pan.index]
                adjusted.add(fixture_id)
        return adjusted


def _bind_fixture(fixture: PatchedFixture, profile: FixtureProfile) -> list[BoundChannel]:
    kinds = {channel.kind for channel in profile.channels}
    has_dimmer = ChannelKind.INTENSITY in kinds
    bound: list[BoundChannel] = []
    for channel in profile.channels:
        index = fixture.address - 1 + channel.offset
        if index < 0 or index >= DMX_CHANNELS:
            continue
        blink = channel.kind is ChannelKind.INTENSITY or (
            channel.kind
            in {ChannelKind.RED, ChannelKind.GREEN, ChannelKind.BLUE, ChannelKind.WHITE}
            and not has_dimmer
        )
        if channel.kind is ChannelKind.STROBE:
            blink = True
        limits = fixture.limits
        bound.append(
            BoundChannel(
                universe=fixture.universe,
                index=index,
                kind=channel.kind,
                fixture_id=fixture.id,
                spans=channel.spans,
                max_intensity=limits.max_intensity,
                pan_min=limits.pan_min,
                pan_max=limits.pan_max,
                tilt_min=limits.tilt_min,
                tilt_max=limits.tilt_max,
                max_pan_per_s=limits.max_pan_per_s,
                max_tilt_per_s=limits.max_tilt_per_s,
                max_dimmer_per_s=limits.max_dimmer_per_s,
                forbidden=limits.forbidden,
                blink_limited=blink,
            )
        )
    return bound


def _dmx_for_target(span: StrobeSpan, target: float) -> int:
    assert span.hz_from is not None and span.hz_to is not None
    if span.hz_to == span.hz_from or span.dmx_to == span.dmx_from:
        return span.dmx_from
    fraction = (target - span.hz_from) / (span.hz_to - span.hz_from)
    fraction = min(1.0, max(0.0, fraction))
    dmx = int(round(span.dmx_from + fraction * (span.dmx_to - span.dmx_from)))
    return min(span.dmx_to, max(span.dmx_from, dmx))


def _static_shutter(spans: tuple[StrobeSpan, ...], prefer: str) -> int:
    order = (prefer, "closed" if prefer == "open" else "open")
    for effect in order:
        for span in spans:
            if span.effect == effect:
                return span.dmx_to if effect == "open" else span.dmx_from
    return 0
