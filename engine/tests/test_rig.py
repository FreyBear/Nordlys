"""Phase 5: roles, rig warnings, MVR round trip and preview beams."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from nordlys_engine.dmx.output import PreviewOutput
from nordlys_engine.dmx.safety import ShowSafety, commanded_strobe_hz
from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.demo import demo_rig
from nordlys_engine.fixtures.feedback import rig_warnings
from nordlys_engine.fixtures.gdtf import load_gdtf
from nordlys_engine.fixtures.model import ChannelKind, Role
from nordlys_engine.fixtures.mvr_io import export_mvr, import_mvr
from nordlys_engine.fixtures.preview_state import beams_from_frames
from nordlys_engine.fixtures.render import FixtureLook, render_frames
from nordlys_engine.fixtures.rig import (
    Placement,
    Rig,
    RigFixture,
    beam_direction,
    default_venue,
    new_uuid,
)
from nordlys_engine.fixtures.roles import assign_rig_roles
from nordlys_engine.fixtures.samples import sample_profiles
from nordlys_engine.fixtures.session import planner_library


def _fixture(
    fixture_id: int,
    key: str,
    *,
    x: float,
    y: float,
    z: float = 3.2,
    hanging: bool = True,
    address: int = 1,
    universe: int = 1,
    aim: tuple[float, float, float] | None = None,
    label: str = "",
    mode: str = "",
) -> RigFixture:
    return RigFixture(
        id=fixture_id,
        uuid=new_uuid(),
        profile_key=key,
        mode=mode,
        universe=universe,
        address=address,
        role=Role.FRONT,
        role_source="auto",
        role_code="",
        role_params={},
        role_reason="",
        placement=Placement(x, y, z, hanging=hanging),
        aim=aim,
        groups=(),
        label=label or key,
    )


def _rig(*fixtures: RigFixture) -> Rig:
    library = library_with_builtins()
    for profile in sample_profiles():
        library.add(profile)
    return assign_rig_roles(Rig("Test", default_venue(), fixtures), library)


def _codes(rig: Rig) -> set[str]:
    library = planner_library()
    return {warning.code for warning in rig_warnings(rig, library)}


def test_sample_fixtures_load_from_ofl_and_gdtf() -> None:
    profiles = {profile.key: profile for profile in sample_profiles()}
    par = next(
        profile for key, profile in profiles.items() if key.startswith("ofl:nordlys/nordlys-par")
    )
    strobe = next(profile for key, profile in profiles.items() if "strobe" in key)
    beam = next(profile for key, profile in profiles.items() if profile.source == "gdtf")
    assert "color" in par.capabilities
    assert strobe.fixture_class.value == "strobe"
    assert "position" in beam.capabilities
    assert beam.manufacturer == "Nordlys"


def test_roles_follow_placement_and_capabilities() -> None:
    library = planner_library()
    par = next(key for key in library.keys() if key.startswith("ofl:nordlys/nordlys-par"))
    strobe = next(key for key in library.keys() if "nordlys-strobe" in key)
    wash = "nordlys/wheel"
    rig = _rig(
        _fixture(1, par, x=0, y=1, label="Front"),
        _fixture(2, wash, x=0, y=1.2, address=10, label="Wash"),
        _fixture(3, par, x=0, y=5, address=20, label="Back"),
        _fixture(4, par, x=-4, y=3, address=30, label="Side"),
        _fixture(5, "nordlys/head", x=0, y=2, address=40, label="Beam"),
        _fixture(6, "nordlys/head", x=0, y=5, address=50, label="Rim"),
        _fixture(7, strobe, x=1, y=1, address=60, label="Strobe"),
        _fixture(8, "nordlys/dimmer", x=0, y=-1, z=0.4, address=70, label="Blinder"),
        _fixture(9, "nordlys/dimmer", x=0, y=-2, z=3.0, address=80, label="House"),
        _fixture(10, "nordlys/dimmer", x=1, y=1, z=0.2, hanging=False, address=90, label="Floor"),
        _fixture(11, "nordlys/smoke", x=2, y=0, z=0.2, hanging=False, address=100, label="Smoke"),
    )
    by_label = {fixture.label: fixture for fixture in rig.fixtures}
    assert by_label["Front"].role is Role.FRONT
    assert "downstage" in by_label["Front"].role_reason
    assert by_label["Wash"].role is Role.WASH
    assert by_label["Back"].role is Role.BACK
    assert "upstage" in by_label["Back"].role_reason
    assert by_label["Side"].role is Role.SIDE
    assert by_label["Beam"].role is Role.EFFECT
    assert "beam/effects" in by_label["Beam"].role_reason
    assert by_label["Rim"].role is Role.BACK
    assert by_label["Strobe"].role is Role.STROBE
    assert by_label["Blinder"].role is Role.BLINDER
    assert by_label["House"].role is Role.AUDIENCE
    assert by_label["Floor"].role is Role.FLOOR
    assert by_label["Smoke"].role is Role.EFFECT
    assert by_label["Smoke"].role_code == "smoke"


def test_user_role_survives_a_move() -> None:
    from nordlys_engine.fixtures.roles import user_role
    from nordlys_engine.fixtures.session import RigSession

    session = RigSession(library_with_builtins(), Rig("Room", default_venue(), ()))
    session.apply({"command": "rig_add", "profile_key": "nordlys/rgb", "x": 0, "y": 1, "z": 3})
    fixture_id = session.rig.fixtures[0].id
    assert session.rig.fixtures[0].role is Role.FRONT
    session.apply({"command": "rig_role", "id": fixture_id, "role": "back"})
    assert session.rig.fixtures[0].role is Role.BACK
    assert session.rig.fixtures[0].role_source == "user"
    session.apply({"command": "rig_update", "id": fixture_id, "y": 0.5})
    assert session.rig.fixtures[0].role is Role.BACK
    session.apply({"command": "rig_role_auto", "id": fixture_id})
    assert session.rig.fixtures[0].role_source == "auto"
    assert session.rig.fixtures[0].role is Role.FRONT
    assert user_role(session.rig.fixtures[0], Role.SIDE).role_reason.startswith("set by the user")


def test_known_rigs_report_the_expected_warnings() -> None:
    library = planner_library()
    par = next(key for key in library.keys() if key.startswith("ofl:nordlys/nordlys-par"))
    strobe = next(key for key in library.keys() if "nordlys-strobe" in key)

    balanced = _rig(
        _fixture(1, par, x=-2, y=1, address=1, label="FL"),
        _fixture(2, par, x=2, y=1, address=10, label="FR"),
        _fixture(3, par, x=-2, y=4, address=20, label="BL"),
        _fixture(4, par, x=2, y=4, address=30, label="BR"),
        _fixture(5, "nordlys/head", x=-1, y=2, address=40, aim=(-0.5, 2, 1.5), label="HL"),
        _fixture(6, "nordlys/head", x=1, y=2, address=50, aim=(0.5, 2, 1.5), label="HR"),
        _fixture(7, strobe, x=0.1, y=4.5, address=60, label="Strobe"),
    )
    assert _codes(balanced) == set()

    all_left = _rig(
        _fixture(1, par, x=-2, y=1, address=1, label="A"),
        _fixture(2, par, x=-2.5, y=2, address=10, label="B"),
        _fixture(3, par, x=-3, y=4, address=20, label="C"),
    )
    assert {"symmetry_left", "coverage", "missing_strobe", "missing_position"} <= _codes(all_left)

    no_front = _rig(
        _fixture(1, par, x=-2, y=5, address=1, label="L"),
        _fixture(2, par, x=2, y=5, address=10, label="R"),
        _fixture(3, strobe, x=0, y=5, address=20, label="S"),
        _fixture(4, "nordlys/head", x=0, y=5.2, address=30, label="H"),
    )
    assert "front_missing" in _codes(no_front)
    assert any(
        item.severity == "error" and item.code == "front_missing"
        for item in rig_warnings(no_front, library)
    )

    overlap = _rig(
        _fixture(1, par, x=-2, y=1, address=1, label="A"),
        _fixture(2, par, x=2, y=1, address=3, label="B"),
    )
    assert "address_overlap" in _codes(overlap)

    past_end = _rig(_fixture(1, "nordlys/head", x=0, y=1, address=510, label="Far"))
    assert "address_past_end" in _codes(past_end)

    same_aim = _rig(
        _fixture(1, "nordlys/head", x=-2, y=2, address=1, aim=(0.0, 2.0, 1.5), label="A"),
        _fixture(2, "nordlys/head", x=2, y=2, address=20, aim=(0.1, 2.0, 1.5), label="B"),
        _fixture(3, par, x=-1, y=1, address=40, label="FL"),
        _fixture(4, par, x=1, y=1, address=50, label="FR"),
        _fixture(5, par, x=-1, y=4, address=60, label="BL"),
        _fixture(6, par, x=1, y=4, address=70, label="BR"),
    )
    assert "aim_overlap" in _codes(same_aim)

    stacked = _rig(
        _fixture(1, par, x=0, y=1, z=3, address=1, label="A"),
        _fixture(2, par, x=0.05, y=1.0, z=3, address=10, label="B"),
    )
    assert "position_overlap" in _codes(stacked)

    dimmers = _rig(
        _fixture(1, "nordlys/dimmer", x=-2, y=1, address=1, label="L"),
        _fixture(2, "nordlys/dimmer", x=2, y=1, address=10, label="R"),
        _fixture(3, "nordlys/dimmer", x=-2, y=4, address=20, label="BL"),
        _fixture(4, "nordlys/dimmer", x=2, y=4, address=30, label="BR"),
    )
    assert {"missing_color", "missing_strobe", "missing_position", "front_missing"} <= _codes(
        dimmers
    )


def test_demo_rig_has_front_light_and_no_errors() -> None:
    rig = demo_rig()
    warnings = rig_warnings(rig, planner_library())
    assert warnings == ()
    labels = {fixture.label for fixture in rig.fixtures}
    assert {"Wash L", "Wash R", "Strobe", "Head L", "Front L"} <= labels
    assert any(fixture.role is Role.FRONT for fixture in rig.fixtures)
    assert any(fixture.role is Role.WASH for fixture in rig.fixtures)
    assert any(fixture.role is Role.EFFECT for fixture in rig.fixtures)
    assert any(fixture.role is Role.STROBE for fixture in rig.fixtures)


def test_mvr_round_trip_is_readable_by_pymvr(tmp_path: Path) -> None:
    import pymvr

    library = planner_library()
    rig = demo_rig()
    moved = rig.fixtures[0]
    tilted = RigFixture(
        id=moved.id,
        uuid=moved.uuid,
        profile_key=moved.profile_key,
        mode=moved.mode,
        universe=moved.universe,
        address=moved.address,
        role=moved.role,
        role_source="user",
        role_code="user",
        role_params={"role": "wash"},
        role_reason="set by the user to wash",
        placement=Placement(moved.placement.x, moved.placement.y, moved.placement.z, rz=20),
        aim=moved.aim,
        groups=("front",),
        label=moved.label,
    )
    rig = Rig(
        rig.name,
        rig.venue,
        tuple(tilted if item.id == tilted.id else item for item in rig.fixtures),
    )
    # The first head was front by placement. The user override must survive the file.
    tilted = RigFixture(
        id=tilted.id,
        uuid=tilted.uuid,
        profile_key=tilted.profile_key,
        mode=tilted.mode,
        universe=tilted.universe,
        address=tilted.address,
        role=Role.WASH,
        role_source="user",
        role_code="user",
        role_params={"role": "wash"},
        role_reason="set by the user to wash",
        placement=tilted.placement,
        aim=tilted.aim,
        groups=tilted.groups,
        label=tilted.label,
    )
    rig = Rig(
        rig.name,
        rig.venue,
        tuple(tilted if item.id == tilted.id else item for item in rig.fixtures),
    )
    path = tmp_path / "classroom.mvr"
    export_mvr(rig, library, path)

    description = pymvr.GeneralSceneDescription(str(path))
    try:
        layers = list(description.scene.layers)
        assert len(layers) == 1
        stored = list(layers[0].child_list.fixtures)
        assert len(stored) == len(rig.fixtures)
        assert str(stored[0].gdtf_spec).endswith(".gdtf")
        assert stored[0].gdtf_mode
        assert stored[0].addresses.addresses[0].universe >= 1
        assert stored[0].matrix.matrix[3][0] == pytest.approx(rig.fixtures[0].placement.x)
    finally:
        description._package.close()

    with zipfile.ZipFile(path) as archive:
        gdtf_name = next(name for name in archive.namelist() if name.endswith(".gdtf"))
        gdtf_path = tmp_path / gdtf_name
        gdtf_path.write_bytes(archive.read(gdtf_name))
    assert any(profile.channel(ChannelKind.INTENSITY) for profile in load_gdtf(gdtf_path))

    again = import_mvr(path, library)
    assert again.name == rig.name
    assert again.venue.width == pytest.approx(rig.venue.width)
    by_id = {fixture.id: fixture for fixture in again.fixtures}
    for original in rig.fixtures:
        loaded = by_id[original.id]
        assert loaded.profile_key == original.profile_key
        assert loaded.role is original.role
        assert loaded.role_source == original.role_source
        assert loaded.address == original.address
        assert loaded.universe == original.universe
        assert loaded.placement.hanging is original.placement.hanging
        assert loaded.placement.x == pytest.approx(original.placement.x)
        assert loaded.placement.y == pytest.approx(original.placement.y)
        assert loaded.placement.z == pytest.approx(original.placement.z)
        assert loaded.placement.rz == pytest.approx(original.placement.rz, abs=1e-4)
        if original.aim is None:
            assert loaded.aim is None
        else:
            assert loaded.aim is not None
            assert loaded.aim == pytest.approx(original.aim)


def test_preview_beams_match_the_dmx_frame() -> None:
    library = library_with_builtins()
    rig = _rig(
        _fixture(1, "nordlys/rgb", x=-2, y=1, address=1, label="Par"),
        _fixture(2, "nordlys/head", x=0, y=2, address=20, label="Head"),
    )
    looks = {
        1: FixtureLook(1.0, (0.0, 1.0, 0.0), None, None, 0.0, 0.0),
        2: FixtureLook(0.5, (1.0, 0.0, 0.2), 0.25, 0.8, 4.0, 0.0),
    }
    frames = render_frames(
        [item.patched() for item in rig.fixtures], library, looks, 0, ShowSafety()
    )
    preview = PreviewOutput()
    for universe, data in frames.items():
        preview.send_frame(universe, data)
    assert preview.latest[1] == frames[1]

    beams = {
        beam.fixture_id: beam for beam in beams_from_frames(rig.fixtures, library, preview.latest)
    }
    data = preview.latest[1]
    par = beams[1]
    assert data[0] / 255 == pytest.approx(par.intensity)
    assert data[2] / 255 == pytest.approx(par.color[1])
    assert par.color[0] == 0
    assert par.pan is None and par.tilt is None
    assert par.strobe_hz == 0

    head = beams[2]
    head_profile = library.get("nordlys/head")
    shutter = head_profile.channel(ChannelKind.STROBE)
    assert shutter is not None
    assert data[19] / 255 == pytest.approx(head.intensity)
    assert data[20] / 255 == pytest.approx(head.color[0])
    assert data[21] / 255 == pytest.approx(head.color[1])
    assert data[22] / 255 == pytest.approx(head.color[2])
    assert commanded_strobe_hz(data[23], shutter.spans) == pytest.approx(head.strobe_hz)
    assert head.strobe_hz == pytest.approx(4.0, abs=0.15)
    assert data[24] / 255 == pytest.approx(head.pan)
    assert data[25] / 255 == pytest.approx(head.tilt)
    assert head.pan == pytest.approx(round(0.25 * 255) / 255)
    assert head.direction[1] > 0.5
    assert head.direction[2] < -0.4

    neutral = beam_direction(Placement(0, 0, 3, hanging=True), 0.5, 0.5)
    assert neutral == pytest.approx((0.0, 0.0, -1.0))
    lifted = beam_direction(Placement(0, 0, 3, hanging=True), 0.5, 1.0)
    assert lifted == pytest.approx((0.0, 1.0, 0.0), abs=1e-6)
