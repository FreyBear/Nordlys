"""The rig ``--demo`` places in the room, using the same heads as the phase 3 patch."""

from __future__ import annotations

from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.model import Role
from nordlys_engine.fixtures.rig import Placement, Rig, RigFixture, default_venue, new_uuid
from nordlys_engine.fixtures.roles import assign_rig_roles


def demo_rig() -> Rig:
    """A symmetric classroom rig: front, sides, two beams, house light and smoke.

    Roles are assigned by the planner, not copied from the old patch.
    """
    specs = (
        ("Front L", "nordlys/rgb", 1, -2.0, 1.0, 3.2, True, None),
        ("Front R", "nordlys/rgb", 5, 2.0, 1.0, 3.2, True, None),
        ("Side L", "nordlys/rgb", 9, -4.0, 3.0, 3.0, True, None),
        ("Side R", "nordlys/rgb", 13, 4.0, 3.0, 3.0, True, None),
        ("Head L", "nordlys/head", 20, -1.5, 2.0, 3.6, True, (-1.0, 2.0, 1.5)),
        ("Head R", "nordlys/head", 30, 1.5, 2.0, 3.6, True, (1.0, 2.0, 1.5)),
        ("House", "nordlys/dimmer", 50, 0.0, -3.0, 3.2, True, None),
        ("Smoke", "nordlys/smoke", 60, 4.5, 0.4, 0.2, False, None),
    )
    fixtures: list[RigFixture] = []
    for index, (label, key, address, x, y, z, hanging, aim) in enumerate(specs, start=1):
        fixtures.append(
            RigFixture(
                id=index,
                uuid=new_uuid(),
                profile_key=key,
                mode="",
                universe=1,
                address=address,
                role=Role.FRONT,
                role_source="auto",
                role_code="",
                role_params={},
                role_reason="",
                placement=Placement(x, y, z, hanging=hanging),
                aim=aim,
                groups=(),
                label=label,
            )
        )
    library = library_with_builtins()
    placed = []
    for fixture in fixtures:
        profile = library.get(fixture.profile_key)
        placed.append(
            RigFixture(
                id=fixture.id,
                uuid=fixture.uuid,
                profile_key=fixture.profile_key,
                mode=profile.mode,
                universe=fixture.universe,
                address=fixture.address,
                role=fixture.role,
                role_source=fixture.role_source,
                role_code=fixture.role_code,
                role_params=fixture.role_params,
                role_reason=fixture.role_reason,
                placement=fixture.placement,
                aim=fixture.aim,
                groups=fixture.groups,
                label=fixture.label,
            )
        )
    return assign_rig_roles(Rig("Demo", default_venue(), tuple(placed)), library)
