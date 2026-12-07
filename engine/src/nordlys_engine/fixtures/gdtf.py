"""GDTF loader.

Uses ``pygdtf`` (MIT) to read ``description.xml``. Attribute names follow the
GDTF attribute definitions. Unknown attributes are skipped with a warning.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nordlys_engine.fixtures.model import (
    ChannelDef,
    ChannelKind,
    FixtureClass,
    FixtureProfile,
    StrobeSpan,
)

_EXACT = {
    "Dimmer": ChannelKind.INTENSITY,
    "Pan": ChannelKind.PAN,
    "Tilt": ChannelKind.TILT,
    "Zoom": ChannelKind.ZOOM,
    "Fog": ChannelKind.SMOKE,
    "Color1": ChannelKind.COLOR_WHEEL,
    "ColorWheelSelect": ChannelKind.COLOR_WHEEL,
    "Shutter1": ChannelKind.STROBE,
    "Shutter1Strobe": ChannelKind.STROBE,
    "StrobeFrequency": ChannelKind.STROBE,
    "StrobeDuration": ChannelKind.STROBE,
    "ColorAdd_R": ChannelKind.RED,
    "ColorAdd_G": ChannelKind.GREEN,
    "ColorAdd_B": ChannelKind.BLUE,
    "ColorAdd_W": ChannelKind.WHITE,
    "ColorAdd_A": ChannelKind.AMBER,
    "ColorRGB_Red": ChannelKind.RED,
    "ColorRGB_Green": ChannelKind.GREEN,
    "ColorRGB_Blue": ChannelKind.BLUE,
    "ColorRGB_White": ChannelKind.WHITE,
}


def load_gdtf(path: Path) -> tuple[FixtureProfile, ...]:
    """Load every DMX mode in a ``.gdtf`` zip or a bare ``description.xml``."""
    from pygdtf import FixtureType

    if path.suffix.lower() == ".xml":
        fixture = FixtureType(dsc_file=str(path))
    else:
        fixture = FixtureType(str(path))
    manufacturer = str(getattr(fixture, "manufacturer", "") or "")
    name = str(getattr(fixture, "name", "") or path.stem)
    profiles: list[FixtureProfile] = []
    for mode in list(getattr(fixture, "dmx_modes", []) or []):
        mode_name = str(getattr(mode, "name", "") or "default")
        warnings: list[str] = []
        channels = _channels(mode, warnings)
        key = f"gdtf:{_slug(manufacturer)}/{_slug(name)}/{_slug(mode_name)}"
        profiles.append(
            FixtureProfile(
                key=key,
                name=name,
                manufacturer=manufacturer,
                fixture_class=_class_from(channels),
                mode=mode_name,
                channels=tuple(channels),
                source="gdtf",
                warnings=tuple(warnings),
            )
        )
    return tuple(profiles)


def _channels(mode: Any, warnings: list[str]) -> list[ChannelDef]:
    found: list[ChannelDef] = []
    for channel in list(getattr(mode, "dmx_channels", []) or []):
        offset = getattr(channel, "offset", None)
        if not isinstance(offset, list) or not offset:
            continue
        start = int(offset[0]) - 1
        if start < 0:
            continue
        attribute = _attribute_name(channel)
        kind = _EXACT.get(attribute)
        if kind is None and "strobe" in attribute.lower():
            kind = ChannelKind.STROBE
        if kind is None:
            warnings.append(f"ignored GDTF attribute {attribute or 'empty'}")
            continue
        spans: tuple[StrobeSpan, ...] = ()
        if kind is ChannelKind.STROBE:
            spans = _strobe_spans(channel)
        found.append(ChannelDef(start, kind, spans=spans))
        if len(offset) >= 2 and kind in {ChannelKind.PAN, ChannelKind.TILT}:
            fine_start = int(offset[1]) - 1
            if fine_start >= 0 and fine_start != start:
                fine_kind = (
                    ChannelKind.PAN_FINE if kind is ChannelKind.PAN else ChannelKind.TILT_FINE
                )
                found.append(ChannelDef(fine_start, fine_kind))
    # Map consecutive 16-bit pan/tilt fine bytes; skip other duplicate fine bytes.
    coarse: dict[ChannelKind, ChannelDef] = {}
    ordered: list[ChannelDef] = []
    for channel in sorted(found, key=lambda item: item.offset):
        previous = coarse.get(channel.kind)
        if (
            previous is not None
            and channel.offset == previous.offset + 1
            and channel.kind in {ChannelKind.PAN, ChannelKind.TILT}
        ):
            fine_kind = (
                ChannelKind.PAN_FINE if channel.kind is ChannelKind.PAN else ChannelKind.TILT_FINE
            )
            if fine_kind not in coarse:
                fine_def = ChannelDef(channel.offset, fine_kind)
                coarse[fine_kind] = fine_def
                ordered.append(fine_def)
            continue
        if (
            previous is not None
            and channel.offset == previous.offset + 1
            and channel.kind is ChannelKind.INTENSITY
        ):
            warnings.append(f"ignored fine {channel.kind.value} byte at offset {channel.offset}")
            continue
        if channel.kind in coarse and channel.kind is not ChannelKind.STROBE:
            warnings.append(f"ignored extra {channel.kind.value} at offset {channel.offset}")
            continue
        coarse[channel.kind] = channel
        ordered.append(channel)
    return ordered


def _attribute_name(channel: Any) -> str:
    direct = getattr(channel, "attribute", None)
    if direct is not None and not isinstance(direct, list):
        text = getattr(direct, "str_link", None) or str(direct)
        if text and text != "None":
            return text.split(".")[-1]
    for logical in list(getattr(channel, "logical_channels", []) or []):
        attribute = getattr(logical, "attribute", None)
        text = getattr(attribute, "str_link", None) if attribute is not None else None
        if text:
            return str(text).split(".")[-1]
    return ""


def _strobe_spans(channel: Any) -> tuple[StrobeSpan, ...]:
    sets: list[tuple[int, str, float | None, float | None]] = []
    for logical in list(getattr(channel, "logical_channels", []) or []):
        for function in list(getattr(logical, "channel_functions", []) or []):
            for channel_set in list(getattr(function, "channel_sets", []) or []):
                dmx_from = _dmx_byte(getattr(channel_set, "dmx_from", None))
                if dmx_from is None:
                    continue
                name = str(getattr(channel_set, "name", "") or "")
                hz_from = _physical(getattr(channel_set, "physical_from", None))
                hz_to = _physical(getattr(channel_set, "physical_to", None))
                sets.append((dmx_from, name, hz_from, hz_to))
    if not sets:
        return ()
    sets.sort(key=lambda item: item[0])
    spans: list[StrobeSpan] = []
    for index, (start, name, hz_from, hz_to) in enumerate(sets):
        end = sets[index + 1][0] - 1 if index + 1 < len(sets) else 255
        if end < start:
            end = start
        effect = _effect(name, hz_from, hz_to)
        spans.append(
            StrobeSpan(
                start,
                end,
                effect,
                hz_from if effect == "strobe" else None,
                hz_to if effect == "strobe" else None,
            )
        )
    return tuple(spans)


def _effect(name: str, hz_from: float | None, hz_to: float | None) -> str:
    text = name.lower()
    if any(word in text for word in ("strobe", "pulse", "flash", "ramp")):
        return "strobe"
    if "open" in text:
        return "open"
    if "close" in text or "black" in text:
        return "closed"
    hi = max(hz_from or 0.0, hz_to or 0.0)
    lo = min(hz_from or 0.0, hz_to or 0.0)
    if hi > lo and hi > 1.0:
        return "strobe"
    return "other"


def _dmx_byte(value: Any) -> int | None:
    if value is None:
        return None
    number = getattr(value, "value", None)
    if isinstance(number, bool) or not isinstance(number, int):
        return None
    return max(0, min(255, number))


def _physical(value: Any) -> float | None:
    if value is None:
        return None
    number = getattr(value, "value", value)
    if isinstance(number, bool) or not isinstance(number, (int, float)):
        return None
    return float(number)


def _class_from(channels: list[ChannelDef]) -> FixtureClass:
    kinds = {channel.kind for channel in channels}
    if ChannelKind.SMOKE in kinds and ChannelKind.INTENSITY not in kinds:
        return FixtureClass.SMOKE
    if ChannelKind.PAN in kinds or ChannelKind.TILT in kinds:
        return FixtureClass.MOVING_HEAD
    if ChannelKind.STROBE in kinds and ChannelKind.RED not in kinds:
        return FixtureClass.STROBE
    if (
        ChannelKind.INTENSITY in kinds
        and ChannelKind.RED not in kinds
        and ChannelKind.COLOR_WHEEL not in kinds
    ):
        return FixtureClass.DIMMER
    return FixtureClass.WASH


def _slug(text: str) -> str:
    cleaned = text.strip().lower().replace(" ", "-")
    return cleaned or "unknown"
