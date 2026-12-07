"""A rig is a venue plus placed fixtures.

Positions are metres in the MVR axes: +X to the right, +Y upstage (away from
the audience), +Z up. The audience sits at negative Y. Rotation is degrees,
applied as yaw (Z), then pitch (Y), then roll (X).
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Literal

from nordlys_engine.fixtures.model import (
    FixtureLibrary,
    PatchedFixture,
    Role,
)

RoleSource = Literal["auto", "user"]

# A fixture this close to the floor, and not hung, is a floor fixture.
FLOOR_Z_M = 1.2
# An intensity-only fixture at least this high, over the audience, is house light.
HOUSE_Z_M = 2.0


@dataclass(frozen=True)
class Venue:
    """A rectangular room. The stage is y = 0..depth. The audience is y < 0."""

    name: str
    width: float
    depth: float
    height: float
    audience_depth: float

    def __post_init__(self) -> None:
        for name in ("width", "depth", "height", "audience_depth"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"venue {name} must be a positive number")


@dataclass(frozen=True)
class Placement:
    """One fixture in the room. ``hanging`` is a bar mount; otherwise it stands."""

    x: float
    y: float
    z: float
    rx: float = 0.0
    ry: float = 0.0
    rz: float = 0.0
    hanging: bool = True

    def __post_init__(self) -> None:
        for name in ("x", "y", "z", "rx", "ry", "rz"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"placement {name} must be a number")
            if not math.isfinite(float(value)):
                raise ValueError(f"placement {name} must be finite")


@dataclass(frozen=True)
class RigFixture:
    """A patched head with a place in the room."""

    id: int
    uuid: str
    profile_key: str
    mode: str
    universe: int
    address: int
    role: Role
    role_source: RoleSource
    role_code: str
    role_params: dict[str, float | str]
    role_reason: str
    placement: Placement
    aim: tuple[float, float, float] | None
    groups: tuple[str, ...]
    label: str

    def patched(self) -> PatchedFixture:
        """The phase 3 patch row, carrying spatial coordinates for the director."""
        return PatchedFixture(
            id=self.id,
            profile_key=self.profile_key,
            mode=self.mode,
            universe=self.universe,
            address=self.address,
            role=self.role,
            groups=self.groups,
            label=self.label,
            x=self.placement.x,
            y=self.placement.y,
            z=self.placement.z,
        )


@dataclass(frozen=True)
class Rig:
    """One room of fixtures. Saved as an MVR file, not in the analysis database."""

    name: str
    venue: Venue
    fixtures: tuple[RigFixture, ...]

    def fixture(self, fixture_id: int) -> RigFixture | None:
        for item in self.fixtures:
            if item.id == fixture_id:
                return item
        return None


def default_venue() -> Venue:
    """A classroom-sized room: 10 m wide, 6 m of stage, 8 m of audience, 4 m high."""
    return Venue(name="Room", width=10.0, depth=6.0, height=4.0, audience_depth=8.0)


def new_uuid() -> str:
    return str(uuid.uuid4())


def rotation_matrix(rx_deg: float, ry_deg: float, rz_deg: float) -> tuple[tuple[float, ...], ...]:
    """3×3 row-major rotation. Z, then Y, then X."""
    rx, ry, rz = (math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg))
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
        (-sy, cy * sx, cy * cx),
    )


def euler_from_matrix(matrix: tuple[tuple[float, ...], ...]) -> tuple[float, float, float]:
    """Inverse of :func:`rotation_matrix`, in degrees."""
    r20 = float(matrix[2][0])
    r00 = float(matrix[0][0])
    r10 = float(matrix[1][0])
    r21 = float(matrix[2][1])
    r22 = float(matrix[2][2])
    r11 = float(matrix[1][1])
    r12 = float(matrix[1][2])
    clamped = max(-1.0, min(1.0, -r20))
    ry = math.asin(clamped)
    if abs(r20) < 0.999:
        rz = math.atan2(r10, r00)
        rx = math.atan2(r21, r22)
    else:
        rz = 0.0
        rx = math.atan2(-r12, r11)
    return (math.degrees(rx), math.degrees(ry), math.degrees(rz))


def mvr_matrix(placement: Placement) -> list[list[float]]:
    """4×4 rows for pymvr. Translation is the fourth row. The homogeneous column is 0."""
    rotation = rotation_matrix(placement.rx, placement.ry, placement.rz)
    return [
        [rotation[0][0], rotation[0][1], rotation[0][2], 0.0],
        [rotation[1][0], rotation[1][1], rotation[1][2], 0.0],
        [rotation[2][0], rotation[2][1], rotation[2][2], 0.0],
        [placement.x, placement.y, placement.z, 0.0],
    ]


def placement_from_mvr_matrix(rows: list[list[float]], *, hanging: bool) -> Placement:
    """Read translation and Euler angles out of a pymvr matrix."""
    rotation = (
        (float(rows[0][0]), float(rows[0][1]), float(rows[0][2])),
        (float(rows[1][0]), float(rows[1][1]), float(rows[1][2])),
        (float(rows[2][0]), float(rows[2][1]), float(rows[2][2])),
    )
    rx, ry, rz = euler_from_matrix(rotation)
    return Placement(
        x=float(rows[3][0]),
        y=float(rows[3][1]),
        z=float(rows[3][2]),
        rx=rx,
        ry=ry,
        rz=rz,
        hanging=hanging,
    )


def apply_matrix(
    matrix: tuple[tuple[float, ...], ...], vector: tuple[float, float, float]
) -> tuple[float, float, float]:
    """Rotate one vector by a 3×3 row-major matrix."""
    x, y, z = vector
    return (
        matrix[0][0] * x + matrix[0][1] * y + matrix[0][2] * z,
        matrix[1][0] * x + matrix[1][1] * y + matrix[1][2] * z,
        matrix[2][0] * x + matrix[2][1] * y + matrix[2][2] * z,
    )


def beam_direction(
    placement: Placement, pan: float | None, tilt: float | None
) -> tuple[float, float, float]:
    """Unit vector of the preview beam, in MVR axes.

    A hung fixture points down until pan and tilt move it. A standing fixture
    points toward the audience (−Y). Pan 0.5 and tilt 0.5 keep that rest
    direction. Pan runs ±180° around Z. Tilt runs ±90° and lifts the beam.
    This is the simulator's convention, not a measured lamp range.
    """
    local = (0.0, 0.0, -1.0) if placement.hanging else (0.0, -1.0, 0.0)
    direction = apply_matrix(rotation_matrix(placement.rx, placement.ry, placement.rz), local)
    pan_rad = ((0.5 if pan is None else pan) - 0.5) * math.tau
    tilt_rad = ((0.5 if tilt is None else tilt) - 0.5) * math.pi
    direction = _rotate_z(direction, pan_rad)
    direction = _tilt(direction, tilt_rad)
    return _unit(direction)


def _rotate_z(vector: tuple[float, float, float], radians: float) -> tuple[float, float, float]:
    x, y, z = vector
    c, s = math.cos(radians), math.sin(radians)
    return (c * x - s * y, s * x + c * y, z)


def _tilt(vector: tuple[float, float, float], radians: float) -> tuple[float, float, float]:
    """Rotate around the horizontal axis that is perpendicular to ``vector``."""
    up = (0.0, 0.0, 1.0)
    right = _cross(up, vector)
    if _length(right) < 1e-8:
        right = (1.0, 0.0, 0.0)
    else:
        right = _unit(right)
    # Rodrigues' rotation formula.
    c, s = math.cos(radians), math.sin(radians)
    term_c = _scale(vector, c)
    term_s = _scale(_cross(right, vector), s)
    term_d = _scale(right, _dot(right, vector) * (1.0 - c))
    return (
        term_c[0] + term_s[0] + term_d[0],
        term_c[1] + term_s[1] + term_d[1],
        term_c[2] + term_s[2] + term_d[2],
    )


def _cross(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _scale(vector: tuple[float, float, float], factor: float) -> tuple[float, float, float]:
    return (vector[0] * factor, vector[1] * factor, vector[2] * factor)


def _length(vector: tuple[float, float, float]) -> float:
    return math.sqrt(_dot(vector, vector))


def _unit(vector: tuple[float, float, float]) -> tuple[float, float, float]:
    length = _length(vector)
    if length < 1e-8:
        return (0.0, 0.0, -1.0)
    return _scale(vector, 1.0 / length)


def rig_to_dict(rig: Rig, library: FixtureLibrary) -> dict[str, object]:
    """JSON document ``rig/0.1`` for the shell. Profiles are the ones in use plus the library."""
    from nordlys_engine.fixtures.model import profile_to_dict

    return {
        "schema": "rig/0.1",
        "name": rig.name,
        "venue": {
            "name": rig.venue.name,
            "width": rig.venue.width,
            "depth": rig.venue.depth,
            "height": rig.venue.height,
            "audience_depth": rig.venue.audience_depth,
        },
        "fixtures": [_fixture_dict(item) for item in rig.fixtures],
        "library": [profile_to_dict(library.get(key)) for key in library.keys()],
    }


def _fixture_dict(item: RigFixture) -> dict[str, object]:
    aim = list(item.aim) if item.aim is not None else None
    return {
        "id": item.id,
        "uuid": item.uuid,
        "profile_key": item.profile_key,
        "mode": item.mode,
        "universe": item.universe,
        "address": item.address,
        "role": item.role.value,
        "role_source": item.role_source,
        "role_code": item.role_code,
        "role_params": dict(item.role_params),
        "role_reason": item.role_reason,
        "placement": {
            "x": item.placement.x,
            "y": item.placement.y,
            "z": item.placement.z,
            "rx": item.placement.rx,
            "ry": item.placement.ry,
            "rz": item.placement.rz,
            "hanging": item.placement.hanging,
        },
        "aim": aim,
        "groups": list(item.groups),
        "label": item.label,
    }


def empty_rig(name: str = "Rig") -> Rig:
    return Rig(name=name, venue=default_venue(), fixtures=())
