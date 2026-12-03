"""Deterministic fixture roles from capabilities and where the fixture stands.

The reason is a short English sentence plus a code the shell can translate.
The user can overwrite the role; moving an automatic fixture assigns it again.
"""

from __future__ import annotations

from nordlys_engine.fixtures.model import (
    Capability,
    FixtureClass,
    FixtureLibrary,
    FixtureProfile,
    Role,
)
from nordlys_engine.fixtures.rig import FLOOR_Z_M, HOUSE_Z_M, Placement, Rig, RigFixture, Venue

# Upstage third is back/rim. The downstage third is front or wash.
UPSTAGE = 2.0 / 3.0
DOWNSTAGE = 1.0 / 3.0
# Far enough off the centre line, and not in the downstage third, to be a side light.
SIDE_X = 0.28


def assign_role(
    profile: FixtureProfile, placement: Placement, venue: Venue
) -> tuple[Role, str, dict[str, float | str], str]:
    """Return role, reason code, parameters and an English sentence."""
    caps = profile.capabilities
    y = placement.y
    upstage_at = venue.depth * UPSTAGE
    downstage_at = venue.depth * DOWNSTAGE
    side_at = venue.width * SIDE_X

    if profile.fixture_class is FixtureClass.SMOKE or (
        Capability.SMOKE in caps
        and Capability.INTENSITY not in caps
        and Capability.COLOR not in caps
    ):
        return (
            Role.EFFECT,
            "smoke",
            {},
            "smoke machine; no light role, kept as effect",
        )

    if (
        Capability.STROBE in caps
        and Capability.COLOR not in caps
        and Capability.POSITION not in caps
    ):
        return (
            Role.STROBE,
            "strobe_only",
            {},
            "strobe capability, and no color or pan/tilt, so strobe",
        )

    if Capability.POSITION in caps:
        if y >= upstage_at:
            return (
                Role.BACK,
                "moving_upstage",
                {"y": _round(y), "at": _round(upstage_at)},
                f"moving fixture with y={y:.2f} >= {upstage_at:.2f} (upstage third), so back/rim",
            )
        return (
            Role.EFFECT,
            "moving_beam",
            {"y": _round(y), "at": _round(upstage_at)},
            f"moving fixture with y={y:.2f} < {upstage_at:.2f}, so beam/effects",
        )

    if (
        Capability.INTENSITY in caps
        and Capability.COLOR not in caps
        and Capability.POSITION not in caps
        and Capability.STROBE not in caps
    ):
        return _intensity_only(placement, y)

    if y < 0:
        return (
            Role.AUDIENCE,
            "color_audience",
            {"y": _round(y)},
            f"color fixture in the audience (y={y:.2f} < 0)",
        )
    if y >= upstage_at:
        return (
            Role.BACK,
            "color_back",
            {"y": _round(y), "at": _round(upstage_at)},
            f"color fixture with y={y:.2f} >= {upstage_at:.2f} (upstage third), so back/rim",
        )
    if abs(placement.x) >= side_at and y > downstage_at:
        return (
            Role.SIDE,
            "color_side",
            {"x": _round(abs(placement.x)), "at": _round(side_at)},
            f"color fixture with |x|={abs(placement.x):.2f} >= {side_at:.2f}, "
            f"behind the downstage third, so side",
        )
    if profile.fixture_class is FixtureClass.WASH:
        return (
            Role.WASH,
            "color_wash",
            {"y": _round(y), "at": _round(downstage_at)},
            f"wash in the downstage or centre (y={y:.2f}), so wash",
        )
    return (
        Role.FRONT,
        "color_front",
        {"y": _round(y), "at": _round(downstage_at)},
        f"color fixture with y={y:.2f} in the downstage area, so front",
    )


def _intensity_only(
    placement: Placement, y: float
) -> tuple[Role, str, dict[str, float | str], str]:
    if y < 0 and placement.z >= HOUSE_Z_M:
        return (
            Role.AUDIENCE,
            "intensity_house",
            {"y": _round(y), "z": _round(placement.z), "at": HOUSE_Z_M},
            (
                f"intensity-only at y={y:.2f} and z={placement.z:.2f} >= {HOUSE_Z_M:.1f}, "
                "so house light"
            ),
        )
    if y < 0:
        return (
            Role.BLINDER,
            "intensity_blinder",
            {"y": _round(y), "z": _round(placement.z), "at": HOUSE_Z_M},
            f"intensity-only in the audience below {HOUSE_Z_M:.1f} m, so blinder",
        )
    if not placement.hanging and placement.z < FLOOR_Z_M:
        return (
            Role.FLOOR,
            "intensity_floor",
            {"z": _round(placement.z), "at": FLOOR_Z_M},
            f"intensity-only, not hanging, z={placement.z:.2f} < {FLOOR_Z_M:.1f}, so floor",
        )
    return (
        Role.AUDIENCE,
        "intensity_audience",
        {"z": _round(placement.z)},
        "intensity-only above the floor line, so audience/house light",
    )


def assign_rig_roles(rig: Rig, library: FixtureLibrary) -> Rig:
    """Fill automatic roles. A user role is left as the user set it."""
    updated: list[RigFixture] = []
    for fixture in rig.fixtures:
        if fixture.role_source == "user":
            updated.append(fixture)
            continue
        profile = library.get(fixture.profile_key)
        role, code, params, reason = assign_role(profile, fixture.placement, rig.venue)
        updated.append(
            RigFixture(
                id=fixture.id,
                uuid=fixture.uuid,
                profile_key=fixture.profile_key,
                mode=fixture.mode,
                universe=fixture.universe,
                address=fixture.address,
                role=role,
                role_source="auto",
                role_code=code,
                role_params=params,
                role_reason=reason,
                placement=fixture.placement,
                aim=fixture.aim,
                groups=fixture.groups,
                label=fixture.label,
            )
        )
    return Rig(name=rig.name, venue=rig.venue, fixtures=tuple(updated))


def user_role(fixture: RigFixture, role: Role) -> RigFixture:
    """Overwrite the automatic role. Moving the fixture does not clear this."""
    return RigFixture(
        id=fixture.id,
        uuid=fixture.uuid,
        profile_key=fixture.profile_key,
        mode=fixture.mode,
        universe=fixture.universe,
        address=fixture.address,
        role=role,
        role_source="user",
        role_code="user",
        role_params={"role": role.value},
        role_reason=f"set by the user to {role.value}",
        placement=fixture.placement,
        aim=fixture.aim,
        groups=fixture.groups,
        label=fixture.label,
    )


def _round(value: float) -> float:
    return round(float(value), 3)
