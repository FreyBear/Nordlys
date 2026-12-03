"""The rig ``--demo`` places in the room, using the same heads as the phase 3 patch."""

from __future__ import annotations

from nordlys_engine.fixtures.model import Role
from nordlys_engine.fixtures.rig import Placement, Rig, RigFixture, default_venue, new_uuid
from nordlys_engine.fixtures.roles import assign_rig_roles


def demo_rig() -> Rig:
    """A classroom rig: front truss, spots, sides, house light and smoke.

    The front truss carries two washes, the pars and a strobe. The moving
    heads hang on a pipe just upstage of that. Roles come from the planner.
    The shell copies these positions in ``app/src/planner/demoRig.ts``.
    """
    # Imported here so session can call demo_rig without a cycle at import time.
    from nordlys_engine.fixtures.session import planner_library

    library = planner_library()
    strobe_key = next(key for key in library.keys() if "nordlys-strobe" in key)
    specs = (
        ("Front L", "nordlys/rgb", 1, -3.2, 1.4, 3.7, True, None),
        ("Front R", "nordlys/rgb", 5, 3.2, 1.4, 3.7, True, None),
        ("Wash L", "nordlys/wheel", 40, -1.6, 1.4, 3.7, True, None),
        ("Wash R", "nordlys/wheel", 42, 1.6, 1.4, 3.7, True, None),
        ("Strobe", strobe_key, 70, 0.0, 1.4, 3.7, True, None),
        ("Head L", "nordlys/head", 20, -1.3, 2.8, 3.85, True, (-0.6, 2.2, 1.6)),
        ("Head R", "nordlys/head", 30, 1.3, 2.8, 3.85, True, (0.6, 2.2, 1.6)),
        ("Side L", "nordlys/rgb", 9, -4.6, 3.2, 3.2, True, None),
        ("Side R", "nordlys/rgb", 13, 4.6, 3.2, 3.2, True, None),
        ("House", "nordlys/dimmer", 50, 0.0, -3.0, 3.4, True, None),
        ("Smoke", "nordlys/smoke", 60, -4.2, 0.5, 0.25, False, None),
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
