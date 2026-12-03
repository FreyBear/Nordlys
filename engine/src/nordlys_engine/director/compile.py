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
    scene = SCENES[decision.scene_id]
    preset = COLOR_PRESETS.get(control.color_preset or "")
    audience = _audience(fixtures, library)
    looks: dict[int, FixtureLook] = {}
    total = max(1, len(fixtures))
    for index, fixture in enumerate(fixtures):
        profile = library.get(fixture.profile_key)
        palette = preset or scene.palette
        color = _color(scene.pattern, palette, music, index)
        intensity = _intensity(scene.pattern, music, index, total)
        pan, tilt = _movement(scene.movement, scene.pattern, music, index, profile)
        strobe = _strobe(scene.pattern, music)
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
        looks[fixture.id] = FixtureLook(intensity, color, pan, tilt, strobe, smoke)
    return looks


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
