"""Parametric scenes. A scene is palette, movement, pattern and where it fits in energy.

The automatic performance scenes are chosen on phrase boundaries. ``build_ramp``,
``drop_hit`` and ``blackout`` are planned around a drop and are not part of
the rotation.
"""

from __future__ import annotations

from dataclasses import dataclass

MOVEMENTS = frozenset({"still", "sweep", "figure8", "circle", "fan", "tilt_wave"})


@dataclass(frozen=True)
class SceneSpec:
    """One look, written against roles and capabilities rather than a lamp model."""

    id: str
    name: str
    palette: tuple[tuple[float, float, float], ...]
    movement: str
    pattern: str
    energy_min: float
    energy_max: float

    def __post_init__(self) -> None:
        if not self.palette:
            raise ValueError(f"{self.id} needs a palette")
        if self.movement not in MOVEMENTS:
            raise ValueError(f"{self.id} has unknown movement {self.movement}")


def _scene(
    scene_id: str,
    name: str,
    palette: tuple[tuple[float, float, float], ...],
    movement: str,
    pattern: str,
    energy_min: float,
    energy_max: float,
) -> SceneSpec:
    return SceneSpec(scene_id, name, palette, movement, pattern, energy_min, energy_max)


AUTOMATIC_SCENES: tuple[SceneSpec, ...] = (
    _scene(
        "steady_wash",
        "Steady wash",
        ((1.0, 0.45, 0.15), (0.95, 0.72, 0.35)),
        "still",
        "steady",
        0.0,
        0.4,
    ),
    _scene(
        "soft_pulse",
        "Soft pulse",
        ((0.95, 0.45, 0.75), (0.45, 0.2, 0.75)),
        "tilt_wave",
        "pulse",
        0.15,
        0.55,
    ),
    _scene(
        "beat_pulse", "Beat pulse", ((0.1, 0.82, 1.0), (0.55, 0.25, 1.0)), "fan", "pulse", 0.4, 0.85
    ),
    _scene(
        "color_chase",
        "Color chase",
        ((1.0, 0.1, 0.2), (0.1, 0.35, 1.0), (0.1, 0.95, 0.5)),
        "figure8",
        "chase",
        0.35,
        0.95,
    ),
    _scene(
        "odd_even",
        "Odd and even",
        ((1.0, 0.35, 0.05), (0.12, 0.45, 1.0)),
        "fan",
        "bars",
        0.25,
        0.75,
    ),
    _scene("sweep", "Sweep", ((0.6, 0.12, 1.0), (0.1, 0.9, 0.95)), "sweep", "steady", 0.3, 0.85),
    _scene(
        "sparkle", "Sparkle", ((1.0, 0.85, 0.4), (0.25, 0.65, 1.0)), "circle", "twinkle", 0.45, 1.0
    ),
    _scene(
        "side_chase",
        "Side chase",
        ((1.0, 0.05, 0.5), (0.05, 0.85, 1.0)),
        "figure8",
        "sides",
        0.35,
        0.85,
    ),
    _scene(
        "strobe_accent",
        "Strobe accent",
        ((0.95, 0.98, 1.0), (0.15, 0.85, 1.0)),
        "tilt_wave",
        "accent",
        0.7,
        1.0,
    ),
    _scene(
        "audience_glow",
        "Audience glow",
        ((1.0, 0.7, 0.42), (0.95, 0.55, 0.25)),
        "still",
        "audience",
        0.0,
        0.35,
    ),
    _scene(
        "aurora_wave",
        "Aurora wave",
        ((0.15, 0.85, 0.78), (0.65, 0.32, 0.98)),
        "figure8",
        "wave",
        0.3,
        0.8,
    ),
    _scene(
        "club_fan",
        "Club fan",
        ((0.12, 0.55, 1.0), (1.0, 0.28, 0.42)),
        "fan",
        "pulse",
        0.5,
        0.95,
    ),
)

_SPECIAL: tuple[SceneSpec, ...] = (
    _scene(
        "build_ramp",
        "Build-up",
        ((1.0, 0.42, 0.05), (1.0, 0.9, 0.2)),
        "tilt_wave",
        "ramp",
        0.0,
        1.0,
    ),
    _scene("drop_hit", "Drop hit", ((1.0, 1.0, 1.0), (0.2, 0.85, 1.0)), "fan", "hit", 0.0, 1.0),
    _scene("blackout", "Blackout", ((0.0, 0.0, 0.0),), "still", "blackout", 0.0, 1.0),
)

SCENES: dict[str, SceneSpec] = {scene.id: scene for scene in (*AUTOMATIC_SCENES, *_SPECIAL)}

COLOR_PRESETS: dict[str, tuple[tuple[float, float, float], ...]] = {
    "birthday": ((1.0, 0.35, 0.7), (1.0, 0.8, 0.2)),
    "sponsor": ((0.1, 0.3, 1.0), (1.0, 1.0, 1.0)),
    "warm": ((1.0, 0.45, 0.15),),
    "cool": ((0.15, 0.55, 1.0),),
    "white": ((1.0, 1.0, 1.0),),
}
