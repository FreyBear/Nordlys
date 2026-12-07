"""Compile a role-layered, spatially symmetric scene and DJ mix into one look per fixture."""

from __future__ import annotations

import math

from nordlys_engine.control.surface import ControlSurface
from nordlys_engine.director.director import Decision, Music
from nordlys_engine.director.scenes import COLOR_PRESETS, SCENES
from nordlys_engine.fixtures.model import (
    ChannelKind,
    FixtureClass,
    FixtureLibrary,
    FixtureProfile,
    PatchedFixture,
    Role,
)
from nordlys_engine.fixtures.render import FixtureLook


def compile_looks(
    decision: Decision,
    music: Music,
    fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture],
    library: FixtureLibrary,
    control: ControlSurface,
    now: float,
) -> dict[int, FixtureLook]:
    """One look per patched fixture. Buttons are applied after the scene."""
    looks = _scene_looks(decision.scene_id, music, fixtures, library, control)
    if decision.incoming_scene_id and decision.blend > 0 and decision.incoming_scene_id in SCENES:
        incoming = _scene_looks(decision.incoming_scene_id, music, fixtures, library, control)
        looks = {
            fixture_id: _lerp_look(looks[fixture_id], incoming[fixture_id], decision.blend)
            for fixture_id in looks
        }
    audience = _audience(fixtures, library)
    total_looks: dict[int, FixtureLook] = {}
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        look = looks[fixture.id]
        intensity, color, pan, tilt, strobe = (
            look.intensity,
            look.color,
            look.pan,
            look.tilt,
            look.strobe_hz,
        )
        if control.house:
            if _house_fixture(fixture, profile, audience):
                intensity, color, strobe = 1.0, (1.0, 1.0, 1.0), 0.0
                if pan is not None:
                    pan, tilt = 0.5, 0.45
            else:
                intensity, strobe = 0.0, 0.0
        if control.punch:
            intensity, strobe = 1.0, 0.0
        if control.blitz:
            intensity, strobe = 1.0, 50.0
        if control.black:
            intensity, color, strobe = 0.0, (0.0, 0.0, 0.0), 0.0
        if not control.black and not control.punch and not control.blitz:
            intensity *= control.master
        smoke = (
            1.0
            if control.smoke_active(now) and profile.channel(ChannelKind.SMOKE) is not None
            else 0.0
        )
        total_looks[fixture.id] = FixtureLook(intensity, color, pan, tilt, strobe, smoke)
    return total_looks


def _scene_looks(
    scene_id: str,
    music: Music,
    fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture],
    library: FixtureLibrary,
    control: ControlSurface,
) -> dict[int, FixtureLook]:
    scene = SCENES[scene_id]
    preset = COLOR_PRESETS.get(control.color_preset or "")
    palette = preset or scene.palette
    has_spatial_x = any(abs(fixture.x) > 1e-4 for fixture in fixtures)
    ordered = (
        sorted(fixtures, key=lambda item: (item.x, item.y, item.id))
        if has_spatial_x
        else list(fixtures)
    )
    rank_by_id = {fixture.id: rank for rank, fixture in enumerate(ordered)}
    has_dedicated_strobe = any(
        fixture.role in {Role.STROBE, Role.BLINDER, Role.EFFECT} for fixture in fixtures
    )

    looks: dict[int, FixtureLook] = {}
    total = max(1, len(fixtures))
    for index, fixture in enumerate(fixtures):
        profile = library.get(fixture.profile_key)
        rank = rank_by_id[fixture.id]
        right_side = _is_right_side(fixture, index, has_spatial_x)
        intensity = _role_intensity(fixture.role, scene.pattern, music, rank, total, right_side)
        color = _role_color(
            fixture.role, scene.pattern, palette, music, rank, right_side, preset is not None
        )
        pan, tilt = _movement(scene.movement, scene.pattern, music, rank, right_side, profile)
        strobe = _role_strobe(fixture.role, scene.pattern, music, has_dedicated_strobe)
        looks[fixture.id] = FixtureLook(intensity, color, pan, tilt, strobe, 0.0)
    return looks


def _is_right_side(fixture: PatchedFixture, index: int, has_spatial_x: bool) -> bool:
    if has_spatial_x and abs(fixture.x) > 1e-4:
        return fixture.x > 0.0
    return (index % 2) == 1


def _lerp_look(outgoing: FixtureLook, incoming: FixtureLook, blend: float) -> FixtureLook:
    """Crossfade two looks. Movement eases across; strobe eases out."""
    amount = min(1.0, max(0.0, blend))
    color = (
        (1.0 - amount) * outgoing.color[0] + amount * incoming.color[0],
        (1.0 - amount) * outgoing.color[1] + amount * incoming.color[1],
        (1.0 - amount) * outgoing.color[2] + amount * incoming.color[2],
    )
    pan = _lerp_optional(outgoing.pan, incoming.pan, amount)
    tilt = _lerp_optional(outgoing.tilt, incoming.tilt, amount)
    return FixtureLook(
        (1.0 - amount) * outgoing.intensity + amount * incoming.intensity,
        color,
        pan,
        tilt,
        outgoing.strobe_hz * (1.0 - amount),
        0.0,
    )


def _lerp_optional(left: float | None, right: float | None, amount: float) -> float | None:
    if left is None and right is None:
        return None
    start = 0.5 if left is None else left
    end = 0.5 if right is None else right
    return (1.0 - amount) * start + amount * end


def _role_color(
    role: Role,
    pattern: str,
    palette: tuple[tuple[float, float, float], ...],
    music: Music,
    rank: int,
    right_side: bool,
    preset_override: bool,
) -> tuple[float, float, float]:
    if pattern == "blackout":
        return (0.0, 0.0, 0.0)
    if role in {Role.STROBE, Role.BLINDER} and not preset_override:
        return (1.0, 1.0, 1.0)
    if role is Role.AUDIENCE and not preset_override:
        return (1.0, 0.76, 0.45)

    primary = palette[0]
    secondary = palette[1 % len(palette)]
    side_bit = 1 if right_side else 0

    if role is Role.FRONT:
        if preset_override:
            return primary
        # Slightly warmed primary keeps performers and DJ naturally lit.
        return (
            _unit(primary[0] * 0.72 + 0.28),
            _unit(primary[1] * 0.72 + 0.22),
            _unit(primary[2] * 0.72 + 0.14),
        )
    if role in {Role.WASH, Role.FLOOR}:
        if pattern in {"bars", "sides"}:
            return palette[(music.bar + side_bit) % len(palette)]
        return primary if role is Role.WASH else secondary
    if role in {Role.SIDE, Role.BACK}:
        if pattern == "chase":
            return palette[(music.beat_index + rank) % len(palette)]
        return palette[(music.bar + side_bit + 1) % len(palette)]
    # Effect / moving heads: rich contrast against the main wash.
    if pattern == "chase":
        return palette[(music.beat_index + rank) % len(palette)]
    return secondary if not right_side else primary


def _role_intensity(
    role: Role,
    pattern: str,
    music: Music,
    rank: int,
    total: int,
    right_side: bool,
) -> float:
    if pattern == "blackout":
        return 0.0
    if pattern == "hit":
        return 0.35 if role is Role.AUDIENCE else 1.0
    if pattern == "ramp":
        prog = _unit(music.phrase_progress)
        if role in {Role.STROBE, Role.BLINDER}:
            return _unit((prog - 0.45) / 0.55) if prog > 0.45 else 0.0
        if role is Role.AUDIENCE:
            return 0.15 * (1.0 - prog)
        if role is Role.FRONT:
            return 0.45 + 0.35 * prog
        return 0.08 + 0.92 * prog

    base = _base_intensity(pattern, music, rank, total, right_side)

    if role is Role.AUDIENCE:
        return 0.72 if pattern == "audience" else 0.12
    if role in {Role.STROBE, Role.BLINDER}:
        if pattern == "accent":
            return 1.0 if music.beat_in_bar == 1 and music.beat_phase < 0.45 else 0.0
        if pattern == "twinkle" and music.energy >= 0.75:
            return 0.85 if music.beat_in_bar == 1 and music.beat_phase < 0.25 else 0.0
        return 0.0
    if role is Role.FRONT:
        # Keep the front calm and reliable — gentle breath instead of harsh blinking.
        return _unit(0.58 + 0.22 * base)
    if role in {Role.WASH, Role.FLOOR}:
        # Smooth, rich room/floor coverage.
        return _unit(0.38 + 0.56 * base)
    return base


def _base_intensity(pattern: str, music: Music, rank: int, total: int, right_side: bool) -> float:
    phase = music.beat_phase
    side_bit = 1 if right_side else 0
    if pattern in {"steady", "audience"}:
        return 0.85
    if pattern == "pulse":
        return 0.22 + 0.78 * (1.0 - phase)
    if pattern == "twinkle":
        return 0.08 if (rank * 13 + music.beat_index) % 3 == 0 else 0.95
    if pattern == "chase":
        return 1.0 if music.beat_index % total == rank else 0.14
    if pattern == "wave":
        angle = music.phrase_progress * math.tau + (rank / max(1, total)) * math.tau
        return 0.2 + 0.8 * (0.5 + 0.5 * math.sin(angle))
    if pattern in {"sides", "bars"}:
        return 1.0 if side_bit == (music.bar % 2) else 0.1
    if pattern == "accent":
        return 1.0 if music.beat_in_bar == 1 and phase < 0.5 else 0.48
    return 0.7


def _role_strobe(role: Role, pattern: str, music: Music, has_dedicated_strobe: bool) -> float:
    is_strobe_role = role in {Role.STROBE, Role.BLINDER, Role.EFFECT}
    if pattern == "hit":
        # Above the ceiling on purpose. The safety gate clamps it.
        if is_strobe_role or not has_dedicated_strobe:
            return 50.0
        return 0.0
    if pattern == "ramp" and role in {Role.STROBE, Role.BLINDER}:
        if music.phrase_progress > 0.72:
            return 2.0 + 6.0 * _unit((music.phrase_progress - 0.72) / 0.28)
        return 0.0
    if pattern == "accent" and music.beat_in_bar == 1 and music.beat_phase < 0.45:
        if is_strobe_role or not has_dedicated_strobe:
            return 8.0
    return 0.0


def _movement(
    movement: str,
    pattern: str,
    music: Music,
    rank: int,
    right_side: bool,
    profile: FixtureProfile,
) -> tuple[float | None, float | None]:
    has_position = (
        profile.channel(ChannelKind.PAN) is not None
        or profile.channel(ChannelKind.TILT) is not None
    )
    if not has_position:
        return None, None
    if pattern == "blackout":
        return 0.5, 0.45

    phase = music.phrase_progress * math.tau
    if movement == "sweep":
        pan = 0.5 + 0.36 * math.sin(phase)
        tilt = 0.45 + 0.14 * math.sin(music.phrase_progress * math.pi)
    elif movement == "figure8":
        pan = 0.5 + 0.34 * math.sin(phase)
        tilt = 0.46 + 0.18 * math.sin(2.0 * phase)
    elif movement == "circle":
        pan = 0.5 + 0.30 * math.cos(phase)
        tilt = 0.46 + 0.18 * math.sin(phase)
    elif movement == "fan":
        pan = 0.30 + 0.18 * (1.0 - music.beat_phase)
        tilt = 0.40 + 0.18 * math.sin(phase * 0.5)
    elif movement == "tilt_wave":
        pan = 0.42
        tilt = 0.36 + 0.24 * math.sin(phase + rank * 0.65)
    else:
        pan, tilt = 0.5, 0.45

    # Mirror pan across the centre line for balanced left/right club symmetry.
    if right_side and movement != "still":
        pan = 1.0 - pan
    return _unit(pan), _unit(tilt)


def _audience(
    fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture], library: FixtureLibrary
) -> set[int]:
    found: set[int] = set()
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        if fixture.role is Role.AUDIENCE or profile.fixture_class is FixtureClass.HOUSE:
            found.add(fixture.id)
    return found


def _house_fixture(fixture: PatchedFixture, profile: FixtureProfile, audience: set[int]) -> bool:
    if audience:
        return fixture.id in audience
    return profile.fixture_class not in {
        FixtureClass.STROBE,
        FixtureClass.SMOKE,
        FixtureClass.MOVING_HEAD,
    }


def _unit(value: float) -> float:
    return min(1.0, max(0.0, value))
