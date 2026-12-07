"""Open Fixture Library JSON loader.

OFL publishes one JSON document per fixture. This reads the subset the show
needs (intensity, color, pan/tilt, shutter, color wheel, zoom, fog) and
ignores other channel types with a warning. The OFL corpus is not bundled.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from nordlys_engine.fixtures.model import (
    COLOR_KINDS,
    ChannelDef,
    ChannelKind,
    FixtureClass,
    FixtureProfile,
    StrobeSpan,
    WheelSlot,
)

_COLOR = {
    "red": ChannelKind.RED,
    "green": ChannelKind.GREEN,
    "blue": ChannelKind.BLUE,
    "white": ChannelKind.WHITE,
    "amber": ChannelKind.AMBER,
    "uv": ChannelKind.WHITE,
}


def load_ofl_path(path: Path) -> tuple[FixtureProfile, ...]:
    """Load one fixture file or every ``*.json`` fixture in a directory."""
    if path.is_dir():
        profiles: list[FixtureProfile] = []
        for child in sorted(path.glob("*.json")):
            if child.name in {"manufacturers.json", "fixture-schema.json"}:
                continue
            profiles.extend(
                load_ofl_document(json.loads(child.read_text(encoding="utf-8")), child.stem)
            )
        return tuple(profiles)
    return load_ofl_document(json.loads(path.read_text(encoding="utf-8")), path.stem)


def load_ofl_document(document: Mapping[str, object], slug: str) -> tuple[FixtureProfile, ...]:
    """Turn one OFL fixture document into one profile per mode."""
    name = str(document.get("name") or slug)
    categories = document.get("categories")
    category_names = tuple(str(item) for item in categories) if isinstance(categories, list) else ()
    wheels = _wheels(document.get("wheels"))
    available = document.get("availableChannels")
    channels = available if isinstance(available, dict) else {}
    modes = document.get("modes")
    if not isinstance(modes, list) or not modes:
        return ()
    profiles: list[FixtureProfile] = []
    for mode in modes:
        if not isinstance(mode, dict):
            continue
        mode_name = str(mode.get("name") or "default")
        order = mode.get("channels")
        if not isinstance(order, list):
            continue
        warnings: list[str] = []
        defs = _mode_channels(order, channels, wheels, warnings)
        fixture_class = _class_from(category_names, defs)
        key = _key(slug, mode_name)
        profiles.append(
            FixtureProfile(
                key=key,
                name=name,
                manufacturer=_manufacturer(slug),
                fixture_class=fixture_class,
                mode=mode_name,
                channels=tuple(defs),
                source="ofl",
                warnings=tuple(warnings),
            )
        )
    return tuple(profiles)


def _mode_channels(
    order: list[object],
    channels: dict[str, object],
    wheels: dict[str, tuple[WheelSlot, ...]],
    warnings: list[str],
) -> list[ChannelDef]:
    fine_kinds: dict[str, ChannelKind | None] = {}
    for ch_name, spec in channels.items():
        if not isinstance(spec, dict):
            continue
        aliases = spec.get("fineChannelAliases")
        if not isinstance(aliases, list) or not aliases:
            continue
        coarse_kind, _, _, _ = _interpret(ch_name, spec, wheels)
        mapped: ChannelKind | None = None
        if coarse_kind is ChannelKind.PAN:
            mapped = ChannelKind.PAN_FINE
        elif coarse_kind is ChannelKind.TILT:
            mapped = ChannelKind.TILT_FINE
        for alias in aliases:
            fine_kinds[str(alias)] = mapped
    parsed: list[ChannelDef] = []
    for index, raw_name in enumerate(order):
        name = str(raw_name)
        if name in fine_kinds:
            mapped_fine = fine_kinds[name]
            if mapped_fine is not None:
                parsed.append(ChannelDef(index, mapped_fine))
            else:
                warnings.append(f"ignored fine channel {name}; only 16-bit pan/tilt is mapped")
            continue
        spec = channels.get(name)
        if not isinstance(spec, dict):
            warnings.append(f"ignored channel {name}: missing availableChannels entry")
            continue
        kind, spans, wheel, warning = _interpret(name, spec, wheels)
        if warning is not None:
            warnings.append(warning)
        if kind is ChannelKind.OTHER:
            continue
        parsed.append(ChannelDef(index, kind, spans=spans, wheel=wheel))
    return parsed


def _interpret(
    name: str,
    spec: dict[str, object],
    wheels: dict[str, tuple[WheelSlot, ...]],
) -> tuple[ChannelKind, tuple[StrobeSpan, ...], tuple[WheelSlot, ...], str | None]:
    blocks = _capability_blocks(spec)
    if not blocks:
        return ChannelKind.OTHER, (), (), f"ignored channel {name}: no capability"
    kinds: list[ChannelKind] = []
    spans: list[StrobeSpan] = []
    wheel_slots: list[WheelSlot] = []
    unknown: str | None = None
    for block in blocks:
        cap_type = str(block.get("type") or "")
        kind = _kind(cap_type, block)
        if kind is ChannelKind.OTHER:
            unknown = f"ignored channel {name}: unknown capability {cap_type or 'empty'}"
            continue
        kinds.append(kind)
        if kind is ChannelKind.STROBE:
            span = _span(block)
            if span is not None:
                spans.append(span)
        if kind is ChannelKind.COLOR_WHEEL:
            wheel_slots.extend(_wheel_for(block, wheels))
    if not kinds:
        return ChannelKind.OTHER, (), (), unknown
    # A shutter channel wins over a stray intensity on the same channel.
    kind = ChannelKind.STROBE if ChannelKind.STROBE in kinds else kinds[0]
    if kind is not ChannelKind.STROBE:
        spans = []
    wheel = tuple(wheel_slots) if kind is ChannelKind.COLOR_WHEEL else ()
    return kind, tuple(spans), wheel, None


def _capability_blocks(spec: dict[str, object]) -> list[dict[str, object]]:
    many = spec.get("capabilities")
    if isinstance(many, list):
        return [block for block in many if isinstance(block, dict)]
    one = spec.get("capability")
    if isinstance(one, dict):
        block = dict(one)
        block.setdefault("dmxRange", [0, 255])
        return [block]
    return []


def _kind(cap_type: str, block: dict[str, object]) -> ChannelKind:
    if cap_type == "Intensity":
        return ChannelKind.INTENSITY
    if cap_type == "ColorIntensity":
        color = str(block.get("color") or "").lower()
        return _COLOR.get(color, ChannelKind.OTHER)
    if cap_type == "Pan":
        return ChannelKind.PAN
    if cap_type == "Tilt":
        return ChannelKind.TILT
    if cap_type in {"ShutterStrobe", "StrobeSpeed"}:
        return ChannelKind.STROBE
    if cap_type in {"WheelSlot", "WheelShake", "WheelSlotRotation"}:
        return ChannelKind.COLOR_WHEEL if cap_type == "WheelSlot" else ChannelKind.OTHER
    if cap_type == "Zoom":
        return ChannelKind.ZOOM
    if cap_type in {"Fog", "FogType"}:
        return ChannelKind.SMOKE
    return ChannelKind.OTHER


def _span(block: dict[str, object]) -> StrobeSpan | None:
    dmx_range = block.get("dmxRange")
    if not isinstance(dmx_range, list) or len(dmx_range) != 2:
        return None
    start, end = int(dmx_range[0]), int(dmx_range[1])
    effect_name = str(block.get("shutterEffect") or block.get("effectName") or "")
    effect = _effect(effect_name, block)
    hz_from = _hz(block.get("speedStart")) if effect == "strobe" else None
    hz_to = _hz(block.get("speedEnd")) if effect == "strobe" else None
    if effect == "strobe" and hz_from is None and hz_to is None:
        effect = "other"
    if start > end:
        start, end = end, start
    return StrobeSpan(max(0, start), min(255, end), effect, hz_from, hz_to)


def _effect(name: str, block: dict[str, object]) -> str:
    text = name.lower()
    if "strobe" in text or "pulse" in text or "flash" in text or "ramp" in text:
        return "strobe"
    if "open" in text:
        return "open"
    if "close" in text or "black" in text:
        return "closed"
    if _hz(block.get("speedStart")) is not None or _hz(block.get("speedEnd")) is not None:
        return "strobe"
    return "other"


def _hz(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower().replace(" ", "")
    if text.endswith("hz"):
        text = text[:-2]
    try:
        return float(text)
    except ValueError:
        return None


def _wheels(raw: object) -> dict[str, tuple[WheelSlot, ...]]:
    if not isinstance(raw, dict):
        return {}
    found: dict[str, tuple[WheelSlot, ...]] = {}
    for name, spec in raw.items():
        if not isinstance(spec, dict):
            continue
        slots = spec.get("slots")
        if not isinstance(slots, list):
            continue
        parsed: list[WheelSlot] = []
        # Slot DMX is filled from the channel's WheelSlot ranges. Here we only
        # keep the color in slot order; ``_wheel_for`` assigns the DMX value.
        for slot in slots:
            if isinstance(slot, dict):
                parsed.append(WheelSlot(0, _slot_color(slot)))
        found[str(name)] = tuple(parsed)
    return found


def _slot_color(slot: dict[str, object]) -> tuple[float, float, float] | None:
    if str(slot.get("type") or "").lower() == "open":
        return (1.0, 1.0, 1.0)
    colors = slot.get("colors")
    if isinstance(colors, list) and colors:
        return _hex_color(str(colors[0]))
    return None


def _hex_color(text: str) -> tuple[float, float, float] | None:
    value = text.removeprefix("#")
    if len(value) != 6:
        return None
    try:
        red = int(value[0:2], 16) / 255
        green = int(value[2:4], 16) / 255
        blue = int(value[4:6], 16) / 255
    except ValueError:
        return None
    return (red, green, blue)


def _wheel_for(
    block: dict[str, object], wheels: dict[str, tuple[WheelSlot, ...]]
) -> tuple[WheelSlot, ...]:
    """One slot, using the middle of ``dmxRange`` and the wheel's slot color."""
    names = block.get("wheels") or block.get("wheel")
    wheel_name = ""
    if isinstance(names, list) and names:
        wheel_name = str(names[0])
    elif isinstance(names, str):
        wheel_name = names
    slots = wheels.get(wheel_name) or (next(iter(wheels.values())) if wheels else ())
    number = block.get("slotNumber")
    if isinstance(number, bool) or not isinstance(number, int) or not slots:
        return ()
    index = number - 1
    if index < 0 or index >= len(slots):
        return ()
    dmx_range = block.get("dmxRange")
    if not isinstance(dmx_range, list) or len(dmx_range) != 2:
        return ()
    dmx = int(round((int(dmx_range[0]) + int(dmx_range[1])) / 2))
    return (WheelSlot(dmx, slots[index].rgb),)


def _class_from(categories: tuple[str, ...], channels: list[ChannelDef]) -> FixtureClass:
    text = " ".join(categories).lower()
    kinds = {channel.kind for channel in channels}
    if "smoke" in text or "fog" in text or "haze" in text or ChannelKind.SMOKE in kinds:
        if ChannelKind.INTENSITY not in kinds and not (kinds & COLOR_KINDS):
            return FixtureClass.SMOKE
    if "strobe" in text and ChannelKind.PAN not in kinds:
        return FixtureClass.STROBE
    if ChannelKind.PAN in kinds or ChannelKind.TILT in kinds or "moving head" in text:
        return FixtureClass.MOVING_HEAD
    if "pixel" in text:
        return FixtureClass.PIXEL_BAR
    if "bar" in text:
        return FixtureClass.BAR
    if ChannelKind.INTENSITY in kinds and not (kinds & COLOR_KINDS):
        return FixtureClass.DIMMER
    if "wash" in text:
        return FixtureClass.WASH
    return FixtureClass.PAR


def _manufacturer(slug: str) -> str:
    if "/" in slug:
        return slug.split("/", 1)[0]
    return ""


def _key(slug: str, mode: str) -> str:
    safe_mode = mode.strip().lower().replace(" ", "-")
    return f"ofl:{slug.strip().lower()}/{safe_mode}"
