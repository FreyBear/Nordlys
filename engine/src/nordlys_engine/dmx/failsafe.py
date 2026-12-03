"""Crash failsafe for the DMX stream.

The keeper lives in its own process. While frames arrive it forwards them.
When they stop, it holds the last look with strobe forced open and pan/tilt
frozen, then fades to a dim warm work light. It never drops the stream to
black and it never leaves a shutter in a strobe range. Defaults are ADR-029.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass

from nordlys_engine.dmx.output import DMX_CHANNELS
from nordlys_engine.dmx.safety import ShowSafety, encode_strobe
from nordlys_engine.fixtures.model import ChannelKind, FixtureLibrary, PatchedFixture
from nordlys_engine.fixtures.render import FixtureLook, render_frames

# A couple of seconds of the last look, then a few seconds of fade.
HOLD_MS = 2500
FADE_MS = 4000
# Jitter shorter than this is still the live show. Past it, the engine is gone.
ALIVE_MS = 100
# About 18% on the dimmer. Inside the 15–20% work-light range.
WORK_LEVEL = 0.18
# Full-scale warm white. Fixtures with a dimmer keep this color and dim it.
WORK_COLOR = (1.0, 0.69, 0.27)


@dataclass(frozen=True)
class UniversePlan:
    """What the keeper may change on one universe after the engine goes quiet."""

    strobe: tuple[int, ...]
    strobe_safe: tuple[int, ...]
    freeze: tuple[int, ...]
    work: bytes

    def __post_init__(self) -> None:
        if len(self.strobe) != len(self.strobe_safe):
            raise ValueError("strobe channels and safe values differ in length")
        if len(self.work) != DMX_CHANNELS:
            raise ValueError("work light must be one DMX universe")


@dataclass(frozen=True)
class KeptFrame:
    """One universe at one moment, and which phase produced it."""

    universe: int
    data: bytes
    phase: str


class FailsafeKeeper:
    """Pure timing. ``now`` is monotonic seconds, supplied by the caller."""

    def __init__(
        self,
        *,
        hold_ms: int = HOLD_MS,
        fade_ms: int = FADE_MS,
        alive_ms: int = ALIVE_MS,
    ) -> None:
        if hold_ms <= alive_ms or fade_ms <= 0 or alive_ms < 0:
            raise ValueError("failsafe timings must be positive and hold longer than the alive gap")
        self.hold_ms = hold_ms
        self.fade_ms = fade_ms
        self.alive_ms = alive_ms
        self._plans: dict[int, UniversePlan] = {}
        self._last: dict[int, bytes] = {}
        self._last_at: float | None = None

    def set_plan(self, plans: dict[int, UniversePlan]) -> None:
        self._plans = dict(plans)

    def note_frame(self, universe: int, data: bytes, now: float) -> None:
        payload = bytes(data[:DMX_CHANNELS])
        if len(payload) < DMX_CHANNELS:
            payload = payload.ljust(DMX_CHANNELS, b"\x00")
        self._last[universe] = payload
        self._last_at = now

    def frames_at(self, now: float) -> tuple[KeptFrame, ...]:
        """Frames that should be on the wire at ``now``."""
        if not self._last and not self._plans:
            return ()
        phase, progress = self._phase(now)
        universes = set(self._last) | set(self._plans)
        frames: list[KeptFrame] = []
        for universe in sorted(universes):
            frames.append(KeptFrame(universe, self._render(universe, phase, progress), phase))
        return tuple(frames)

    def _phase(self, now: float) -> tuple[str, float]:
        if self._last_at is None:
            return "work", 1.0
        age_ms = max(0.0, (now - self._last_at) * 1000.0)
        if age_ms < self.alive_ms:
            return "live", 0.0
        if age_ms < self.hold_ms:
            return "hold", 0.0
        if age_ms >= self.hold_ms + self.fade_ms:
            return "work", 1.0
        return "fade", (age_ms - self.hold_ms) / self.fade_ms

    def _render(self, universe: int, phase: str, progress: float) -> bytes:
        plan = self._plans.get(universe)
        last = self._last.get(universe)
        if phase == "live" and last is not None:
            return last
        if last is None:
            return plan.work if plan is not None else bytes(DMX_CHANNELS)
        held = _sanitize(last, plan)
        if phase == "hold" or plan is None and phase != "work":
            return held
        target = plan.work if plan is not None else _dim_fallback(held)
        if phase == "work":
            return _freeze_onto(target, held, plan)
        return _lerp(held, target, plan, progress)


def plans_from_patch(
    fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture],
    library: FixtureLibrary,
    *,
    level: float = WORK_LEVEL,
    color: tuple[float, float, float] = WORK_COLOR,
) -> dict[int, UniversePlan]:
    """Work-light frames and the channels the keeper must freeze or open."""
    looks = {fixture.id: FixtureLook(level, color, None, None, 0.0, 0.0) for fixture in fixtures}
    frames = render_frames(fixtures, library, looks, 0, ShowSafety())
    strobe: dict[int, list[tuple[int, int]]] = {}
    freeze: dict[int, list[int]] = {}
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        for channel in profile.channels:
            index = fixture.address - 1 + channel.offset
            if index < 0 or index >= DMX_CHANNELS:
                continue
            if channel.kind is ChannelKind.STROBE:
                strobe.setdefault(fixture.universe, []).append(
                    (index, encode_strobe(0.0, channel.spans))
                )
            elif channel.kind in {ChannelKind.PAN, ChannelKind.TILT}:
                freeze.setdefault(fixture.universe, []).append(index)
    plans: dict[int, UniversePlan] = {}
    for universe, frame in frames.items():
        pairs = strobe.get(universe, [])
        plans[universe] = UniversePlan(
            strobe=tuple(index for index, _safe in pairs),
            strobe_safe=tuple(safe for _index, safe in pairs),
            freeze=tuple(freeze.get(universe, ())),
            work=frame,
        )
    return plans


def plan_to_json(plans: dict[int, UniversePlan]) -> dict[str, object]:
    """JSON-ready config the keeper process stores."""
    universes: dict[str, object] = {}
    for universe, plan in plans.items():
        universes[str(universe)] = {
            "strobe": list(plan.strobe),
            "strobe_safe": list(plan.strobe_safe),
            "freeze": list(plan.freeze),
            "work": base64.b64encode(plan.work).decode("ascii"),
        }
    return {"universes": universes}


def plan_from_json(payload: dict[str, object]) -> dict[int, UniversePlan]:
    """Read :func:`plan_to_json`."""
    raw = payload.get("universes")
    if not isinstance(raw, dict):
        raise ValueError("keeper config needs universes")
    plans: dict[int, UniversePlan] = {}
    for key, value in raw.items():
        if not isinstance(value, dict):
            raise ValueError("universe plan must be an object")
        work = base64.b64decode(str(value.get("work", "")))
        strobe = _ints(value.get("strobe"))
        safe = _ints(value.get("strobe_safe"))
        plans[int(key)] = UniversePlan(
            strobe=tuple(strobe),
            strobe_safe=tuple(safe),
            freeze=tuple(_ints(value.get("freeze"))),
            work=work
            if len(work) == DMX_CHANNELS
            else work.ljust(DMX_CHANNELS, b"\x00")[:DMX_CHANNELS],
        )
    return plans


def _sanitize(data: bytes, plan: UniversePlan | None) -> bytes:
    frame = bytearray(data)
    if plan is None:
        return bytes(frame)
    for index, safe in zip(plan.strobe, plan.strobe_safe, strict=True):
        if 0 <= index < len(frame):
            frame[index] = safe
    return bytes(frame)


def _lerp(held: bytes, target: bytes, plan: UniversePlan | None, progress: float) -> bytes:
    frozen = set(plan.freeze) if plan is not None else set()
    strobes = set(plan.strobe) if plan is not None else set()
    amount = min(1.0, max(0.0, progress))
    out = bytearray(held)
    for index in range(DMX_CHANNELS):
        if index in frozen or index in strobes:
            continue
        start = held[index]
        end = target[index]
        out[index] = int(round(start + (end - start) * amount))
    if plan is not None:
        for index, safe in zip(plan.strobe, plan.strobe_safe, strict=True):
            if 0 <= index < DMX_CHANNELS:
                out[index] = safe
    return bytes(out)


def _freeze_onto(target: bytes, held: bytes, plan: UniversePlan | None) -> bytes:
    out = bytearray(target)
    if plan is None:
        return bytes(out)
    for index in plan.freeze:
        if 0 <= index < DMX_CHANNELS:
            out[index] = held[index]
    for index, safe in zip(plan.strobe, plan.strobe_safe, strict=True):
        if 0 <= index < DMX_CHANNELS:
            out[index] = safe
    return bytes(out)


def _dim_fallback(held: bytes) -> bytes:
    """No patch was sent. Fade toward a dim constant instead of black."""
    level = int(round(WORK_LEVEL * 255))
    return bytes(bytearray(level for _ in range(len(held))))


def _ints(value: object) -> list[int]:
    if not isinstance(value, list):
        return []
    found: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise ValueError("channel lists must be integers")
        found.append(item)
    return found
