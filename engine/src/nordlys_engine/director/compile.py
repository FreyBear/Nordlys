"""Compile a scene and the DJ mix into one look per fixture."""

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
    looks: dict[int, FixtureLook] = {}
    total = max(1, len(fixtures))
    for index, fixture in enumerate(fixtures):
        profile = library.get(fixture.profile_key)
        palette = preset or scene.palette
        looks[fixture.id] = FixtureLook(
            _intensity(scene.pattern, music, index, total),
            _color(scene.pattern, palette, music, index),
            *_movement(scene.movement, scene.pattern, music, index, profile),
            _strobe(scene.pattern, music),
            0.0,
        )
    return looks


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


def _color(
    pattern: str,
    palette: tuple[tuple[float, float, float], ...],
    music: Music,
    index: int,
) -> tuple[float, float, float]:
    if pattern == "chase":
        return palette[(music.beat_index + index) % len(palette)]
    if pattern in {"bars", "sides"}:
        return palette[(music.bar + index) % len(palette)]
    return palette[index % len(palette)]


def _intensity(pattern: str, music: Music, index: int, total: int) -> float:
    phase = music.beat_phase
    if pattern == "steady":
        return 0.85
    if pattern == "pulse":
        return 0.2 + 0.8 * (1.0 - phase)
    if pattern == "ramp":
        return 0.05 + 0.95 * music.phrase_progress
    if pattern == "hit":
        return 1.0
    if pattern == "blackout":
        return 0.0
    if pattern == "twinkle":
        return 0.0 if (index * 13 + music.beat_index) % 3 == 0 else 0.95
    if pattern == "chase":
        return 1.0 if music.beat_index % total == index else 0.12
    if pattern == "sides":
        return 1.0 if (index % 2) == (music.bar % 2) else 0.08
    if pattern == "accent":
        return 1.0 if music.beat_in_bar == 1 and phase < 0.5 else 0.5
    return 0.7


def _strobe(pattern: str, music: Music) -> float:
    if pattern == "hit":
        # Above the ceiling on purpose. The safety gate clamps it.
        return 50.0
    if pattern == "accent" and music.beat_in_bar == 1 and music.beat_phase < 0.45:
        return 8.0
    return 0.0


def _movement(
    movement: str,
    pattern: str,
    music: Music,
    index: int,
    profile: FixtureProfile,
) -> tuple[float | None, float | None]:
    has_pan = (
        profile.channel(ChannelKind.PAN) is not None
        or profile.channel(ChannelKind.TILT) is not None
    )
    if not has_pan:
        return None, None
    if pattern == "blackout":
        return 0.5, 0.45
    if movement == "sweep":
        pan = 0.5 + 0.4 * math.sin(music.phrase_progress * math.tau + index * 0.4)
        tilt = 0.45 + 0.15 * math.sin(music.phrase_progress * math.pi)
        return _unit(pan), _unit(tilt)
    return 0.5, 0.45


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
