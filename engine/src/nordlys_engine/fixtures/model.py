"""Fixture capabilities, classes, roles and safety limits.

The director talks about capabilities. Channel numbers appear only when a
profile is rendered to DMX.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Capability(StrEnum):
    """What a scene may ask a fixture to do."""

    INTENSITY = "intensity"
    COLOR = "color"
    POSITION = "position"
    BEAM = "beam"
    STROBE = "strobe"
    PIXELS = "pixels"
    SMOKE = "smoke"


class FixtureClass(StrEnum):
    """Coarse kind of fixture. Used for fallbacks and house light."""

    PAR = "par"
    WASH = "wash"
    MOVING_HEAD = "moving_head"
    STROBE = "strobe"
    BAR = "bar"
    PIXEL_BAR = "pixel_bar"
    DIMMER = "dimmer"
    SMOKE = "smoke"
    HOUSE = "house"


class Role(StrEnum):
    """Where the fixture sits in the show.

    The planner assigns these from placement and capabilities. ``strobe`` and
    ``blinder`` extend the SPEC list; the user can overwrite any of them.
    """

    FRONT = "front"
    BACK = "back"
    SIDE = "side"
    EFFECT = "effect"
    WASH = "wash"
    AUDIENCE = "audience"
    FLOOR = "floor"
    STROBE = "strobe"
    BLINDER = "blinder"


class ChannelKind(StrEnum):
    """One DMX channel, after a profile has been normalised."""

    INTENSITY = "intensity"
    RED = "red"
    GREEN = "green"
    BLUE = "blue"
    WHITE = "white"
    AMBER = "amber"
    PAN = "pan"
    PAN_FINE = "pan_fine"
    TILT = "tilt"
    TILT_FINE = "tilt_fine"
    STROBE = "strobe"
    COLOR_WHEEL = "color_wheel"
    ZOOM = "zoom"
    SMOKE = "smoke"
    OTHER = "other"


COLOR_KINDS = frozenset(
    {
        ChannelKind.RED,
        ChannelKind.GREEN,
        ChannelKind.BLUE,
        ChannelKind.WHITE,
        ChannelKind.AMBER,
        ChannelKind.COLOR_WHEEL,
    }
)


@dataclass(frozen=True)
class StrobeSpan:
    """A DMX range on a shutter channel.

    ``effect`` is ``strobe``, ``open``, ``closed`` or ``other``. Rates are
    hertz. ``hz_from`` and ``hz_to`` are set only for a strobe effect.
    """

    dmx_from: int
    dmx_to: int
    effect: str
    hz_from: float | None = None
    hz_to: float | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.dmx_from <= self.dmx_to <= 255:
            raise ValueError("strobe span is outside 0..255")
        if self.effect not in {"strobe", "open", "closed", "other"}:
            raise ValueError(f"unknown strobe effect {self.effect}")


@dataclass(frozen=True)
class WheelSlot:
    """One color-wheel position. ``rgb`` is None for an open slot."""

    dmx: int
    rgb: tuple[float, float, float] | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.dmx <= 255:
            raise ValueError("wheel slot is outside 0..255")


@dataclass(frozen=True)
class ChannelDef:
    """A channel inside one fixture mode. ``offset`` is 0-based."""

    offset: int
    kind: ChannelKind
    spans: tuple[StrobeSpan, ...] = ()
    wheel: tuple[WheelSlot, ...] = ()

    def __post_init__(self) -> None:
        if self.offset < 0 or self.offset > 511:
            raise ValueError("channel offset is outside the DMX frame")


@dataclass(frozen=True)
class ForbiddenZone:
    """Pan/tilt box, as fractions of the channel, that the output will not enter."""

    pan_min: float
    pan_max: float
    tilt_min: float
    tilt_max: float


@dataclass(frozen=True)
class FixtureLimits:
    """Per-fixture caps. Fractions are 0..1 of that channel.

    Speed limits are fractions of the full channel per second. ``None`` means
    the limit is not set: the number has not been chosen, and the strobe
    limiter is what stops a blink.
    """

    max_intensity: float = 1.0
    pan_min: float = 0.0
    pan_max: float = 1.0
    tilt_min: float = 0.0
    tilt_max: float = 1.0
    max_pan_per_s: float | None = None
    max_tilt_per_s: float | None = None
    max_dimmer_per_s: float | None = None
    forbidden: tuple[ForbiddenZone, ...] = ()

    def __post_init__(self) -> None:
        for name in ("max_intensity", "pan_min", "pan_max", "tilt_min", "tilt_max"):
            _unit(getattr(self, name), name)
        if self.pan_min > self.pan_max or self.tilt_min > self.tilt_max:
            raise ValueError("pan/tilt minimum is above the maximum")
        for name in ("max_pan_per_s", "max_tilt_per_s", "max_dimmer_per_s"):
            speed = getattr(self, name)
            if speed is not None and (
                isinstance(speed, bool) or not isinstance(speed, (int, float)) or speed < 0
            ):
                raise ValueError(f"{name} must be a non-negative number")


@dataclass(frozen=True)
class FixtureProfile:
    """One mode of one fixture type, from OFL, GDTF or the built-in set."""

    key: str
    name: str
    manufacturer: str
    fixture_class: FixtureClass
    mode: str
    channels: tuple[ChannelDef, ...]
    source: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        offsets = [channel.offset for channel in self.channels]
        if len(offsets) != len(set(offsets)):
            raise ValueError(f"{self.key} has two channels on the same offset")

    @property
    def channel_count(self) -> int:
        if not self.channels:
            return 0
        return max(channel.offset for channel in self.channels) + 1

    @property
    def capabilities(self) -> frozenset[Capability]:
        kinds = {channel.kind for channel in self.channels}
        found: set[Capability] = set()
        if ChannelKind.INTENSITY in kinds or kinds & COLOR_KINDS:
            found.add(Capability.INTENSITY)
        if kinds & COLOR_KINDS:
            found.add(Capability.COLOR)
        if ChannelKind.PAN in kinds or ChannelKind.TILT in kinds:
            found.add(Capability.POSITION)
        if ChannelKind.ZOOM in kinds:
            found.add(Capability.BEAM)
        if ChannelKind.STROBE in kinds:
            found.add(Capability.STROBE)
        if ChannelKind.SMOKE in kinds:
            found.add(Capability.SMOKE)
        return frozenset(found)

    def channel(self, kind: ChannelKind) -> ChannelDef | None:
        for item in self.channels:
            if item.kind is kind:
                return item
        return None


@dataclass(frozen=True)
class PatchedFixture:
    """One head on a universe. ``address`` is the 1-based DMX start address."""

    id: int
    profile_key: str
    mode: str
    universe: int
    address: int
    role: Role
    groups: tuple[str, ...] = ()
    label: str = ""
    limits: FixtureLimits = field(default_factory=FixtureLimits)
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __post_init__(self) -> None:
        if self.universe < 1 or self.universe > 63999:
            raise ValueError("universe must be 1..63999")
        if self.address < 1 or self.address > 512:
            raise ValueError("DMX address must be 1..512")


class FixtureLibrary:
    """Profiles keyed by ``FixtureProfile.key``. Not a process global."""

    def __init__(self) -> None:
        self._items: dict[str, FixtureProfile] = {}

    def add(self, profile: FixtureProfile) -> None:
        self._items[profile.key] = profile

    def get(self, key: str) -> FixtureProfile:
        try:
            return self._items[key]
        except KeyError:
            raise KeyError(key) from None

    def __contains__(self, key: object) -> bool:
        return key in self._items

    def __len__(self) -> int:
        return len(self._items)

    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._items))


def profile_to_dict(profile: FixtureProfile) -> dict[str, object]:
    """JSON-ready profile. Enums are stored as their values."""
    return {
        "key": profile.key,
        "name": profile.name,
        "manufacturer": profile.manufacturer,
        "fixture_class": profile.fixture_class.value,
        "mode": profile.mode,
        "source": profile.source,
        "warnings": list(profile.warnings),
        "channels": [
            {
                "offset": channel.offset,
                "kind": channel.kind.value,
                "spans": [
                    {
                        "dmx_from": span.dmx_from,
                        "dmx_to": span.dmx_to,
                        "effect": span.effect,
                        "hz_from": span.hz_from,
                        "hz_to": span.hz_to,
                    }
                    for span in channel.spans
                ],
                "wheel": [
                    {"dmx": slot.dmx, "rgb": list(slot.rgb) if slot.rgb is not None else None}
                    for slot in channel.wheel
                ],
            }
            for channel in profile.channels
        ],
    }


def profile_from_dict(raw: dict[str, object]) -> FixtureProfile:
    """Inverse of :func:`profile_to_dict`."""
    channels: list[ChannelDef] = []
    stored = raw.get("channels")
    if isinstance(stored, list):
        for item in stored:
            if not isinstance(item, dict):
                continue
            channels.append(_channel_from_dict(item))
    warnings = raw.get("warnings")
    warning_text = tuple(str(item) for item in warnings) if isinstance(warnings, list) else ()
    return FixtureProfile(
        key=str(raw["key"]),
        name=str(raw["name"]),
        manufacturer=str(raw.get("manufacturer") or ""),
        fixture_class=FixtureClass(str(raw["fixture_class"])),
        mode=str(raw.get("mode") or ""),
        channels=tuple(channels),
        source=str(raw.get("source") or "stored"),
        warnings=warning_text,
    )


def limits_to_dict(limits: FixtureLimits) -> dict[str, object]:
    return {
        "max_intensity": limits.max_intensity,
        "pan_min": limits.pan_min,
        "pan_max": limits.pan_max,
        "tilt_min": limits.tilt_min,
        "tilt_max": limits.tilt_max,
        "max_pan_per_s": limits.max_pan_per_s,
        "max_tilt_per_s": limits.max_tilt_per_s,
        "max_dimmer_per_s": limits.max_dimmer_per_s,
        "forbidden": [
            {
                "pan_min": zone.pan_min,
                "pan_max": zone.pan_max,
                "tilt_min": zone.tilt_min,
                "tilt_max": zone.tilt_max,
            }
            for zone in limits.forbidden
        ],
    }


def limits_from_dict(raw: dict[str, object]) -> FixtureLimits:
    zones: list[ForbiddenZone] = []
    stored = raw.get("forbidden")
    if isinstance(stored, list):
        for item in stored:
            if isinstance(item, dict):
                zones.append(
                    ForbiddenZone(
                        pan_min=float(item["pan_min"]),
                        pan_max=float(item["pan_max"]),
                        tilt_min=float(item["tilt_min"]),
                        tilt_max=float(item["tilt_max"]),
                    )
                )
    return FixtureLimits(
        max_intensity=_as_float(raw.get("max_intensity"), 1.0),
        pan_min=_as_float(raw.get("pan_min"), 0.0),
        pan_max=_as_float(raw.get("pan_max"), 1.0),
        tilt_min=_as_float(raw.get("tilt_min"), 0.0),
        tilt_max=_as_float(raw.get("tilt_max"), 1.0),
        max_pan_per_s=_optional_float(raw.get("max_pan_per_s")),
        max_tilt_per_s=_optional_float(raw.get("max_tilt_per_s")),
        max_dimmer_per_s=_optional_float(raw.get("max_dimmer_per_s")),
        forbidden=tuple(zones),
    )


def _channel_from_dict(item: dict[str, object]) -> ChannelDef:
    spans: list[StrobeSpan] = []
    stored_spans = item.get("spans")
    if isinstance(stored_spans, list):
        for span in stored_spans:
            if isinstance(span, dict):
                spans.append(
                    StrobeSpan(
                        dmx_from=int(span["dmx_from"]),
                        dmx_to=int(span["dmx_to"]),
                        effect=str(span["effect"]),
                        hz_from=_optional_float(span.get("hz_from")),
                        hz_to=_optional_float(span.get("hz_to")),
                    )
                )
    wheel: list[WheelSlot] = []
    stored_wheel = item.get("wheel")
    if isinstance(stored_wheel, list):
        for slot in stored_wheel:
            if isinstance(slot, dict):
                rgb = slot.get("rgb")
                color: tuple[float, float, float] | None = None
                if isinstance(rgb, list) and len(rgb) == 3:
                    numbers = [
                        float(part)
                        for part in rgb
                        if isinstance(part, (int, float)) and not isinstance(part, bool)
                    ]
                    if len(numbers) == 3:
                        color = (numbers[0], numbers[1], numbers[2])
                wheel.append(WheelSlot(dmx=_as_int(slot["dmx"]), rgb=color))
    return ChannelDef(
        offset=_as_int(item["offset"]),
        kind=ChannelKind(str(item["kind"])),
        spans=tuple(spans),
        wheel=tuple(wheel),
    )


def _as_float(value: object, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


def _as_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("expected a number")
    return int(value)


def _optional_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _unit(value: float, name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 0.0 <= float(value) <= 1.0
    ):
        raise ValueError(f"{name} must be between 0 and 1")
    return float(value)
