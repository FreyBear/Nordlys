"""Read and write a rig as MVR, using pymvr.

The file is a normal MVR: fixtures carry a matrix, a GDTF spec, a mode and a
DMX address. Nordlys also stores the profile key, the role and the hanging
flag in a custom command so a round trip keeps them. Another tool can ignore
that command and still see the rig.
"""

from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from nordlys_engine.fixtures.gdtf import load_gdtf
from nordlys_engine.fixtures.gdtf_write import gdtf_filename, write_profile_gdtf
from nordlys_engine.fixtures.model import FixtureLibrary, FixtureProfile, Role
from nordlys_engine.fixtures.rig import (
    Placement,
    Rig,
    RigFixture,
    Venue,
    default_venue,
    mvr_matrix,
    new_uuid,
    placement_from_mvr_matrix,
)
from nordlys_engine.fixtures.roles import assign_rig_roles

_PREFIX = "nordlys "
_HANG_Z = 2.0


def export_mvr(rig: Rig, library: FixtureLibrary, path: Path) -> None:
    """Write ``rig`` to an ``.mvr`` zip. GDTF files for the used profiles are packed in."""
    import pymvr

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        packed: dict[str, str] = {}
        fixtures: list[object] = []
        focuses: list[object] = []
        for item in rig.fixtures:
            profile = library.get(item.profile_key)
            filename = packed.get(profile.key)
            if filename is None:
                filename = gdtf_filename(profile)
                write_profile_gdtf(profile, folder / filename)
                packed[profile.key] = filename
            focus_uuid = None
            if item.aim is not None:
                focus_uuid = new_uuid()
                focuses.append(
                    pymvr.FocusPoint(
                        name=f"aim-{item.id}",
                        uuid=focus_uuid,
                        matrix=pymvr.Matrix(
                            [
                                [1.0, 0.0, 0.0, 0.0],
                                [0.0, 1.0, 0.0, 0.0],
                                [0.0, 0.0, 1.0, 0.0],
                                [item.aim[0], item.aim[1], item.aim[2], 0.0],
                            ]
                        ),
                    )
                )
            meta = {
                "v": 1,
                "id": item.id,
                "profile_key": item.profile_key,
                "role": item.role.value,
                "role_source": item.role_source,
                "hanging": item.placement.hanging,
                "aim": list(item.aim) if item.aim is not None else None,
                "groups": list(item.groups),
            }
            fixtures.append(
                pymvr.Fixture(
                    name=item.label or profile.name,
                    uuid=item.uuid,
                    gdtf_spec=filename,
                    gdtf_mode=profile.mode,
                    matrix=pymvr.Matrix(mvr_matrix(item.placement)),
                    addresses=pymvr.Addresses(
                        addresses=[
                            pymvr.Address(dmx_break=1, universe=item.universe, address=item.address)
                        ]
                    ),
                    custom_commands=pymvr.CustomCommands(
                        children=[pymvr.CustomCommand(custom_command=_PREFIX + json.dumps(meta))]
                    ),
                    focus=focus_uuid,
                )
            )
        layer = pymvr.Layer(
            name="Nordlys",
            child_list=pymvr.ChildList(fixtures=fixtures, focus_points=focuses),
        )
        scene = pymvr.Scene(layers=pymvr.Layers(layers=[layer]))
        venue_data = pymvr.Data(provider="nordlys", ver="1")
        venue_data.text = json.dumps(
            {
                "name": rig.name,
                "venue": {
                    "name": rig.venue.name,
                    "width": rig.venue.width,
                    "depth": rig.venue.depth,
                    "height": rig.venue.height,
                    "audience_depth": rig.venue.audience_depth,
                },
            }
        )
        writer = pymvr.GeneralSceneDescriptionWriter()
        writer.provider = "Nordlys"
        writer.provider_version = "0.1.0"
        writer.serialize_scene(scene)
        writer.serialize_user_data(pymvr.UserData(data=[venue_data]))
        writer.files_list = [(str(folder / name), name) for name in packed.values()]
        writer.write_mvr(str(path))


def import_mvr(path: Path, library: FixtureLibrary) -> Rig:
    """Read an MVR file. Packed GDTF profiles are added to ``library`` when the key is new."""
    import pymvr

    with pymvr.GeneralSceneDescription(str(path)) as description:
        focuses = _focuses(description)
        raw: list[RigFixture] = []
        for layer in description.scene.layers:
            child_list = layer.child_list
            if child_list is None:
                continue
            for fixture in child_list.fixtures:
                built = _fixture(fixture, focuses, library, path)
                if built is not None:
                    raw.append(built)
        venue, name = _venue(description)
    rig = Rig(name=name, venue=venue, fixtures=tuple(_unique_ids(raw)))
    return assign_rig_roles(rig, library)


def _focuses(description: object) -> dict[str, tuple[float, float, float]]:
    found: dict[str, tuple[float, float, float]] = {}
    scene = getattr(description, "scene", None)
    if scene is None:
        return found
    for layer in scene.layers:
        child_list = layer.child_list
        if child_list is None:
            continue
        for point in child_list.focus_points:
            matrix = getattr(getattr(point, "matrix", None), "matrix", None)
            if not isinstance(matrix, list) or len(matrix) < 4:
                continue
            row = matrix[3]
            found[str(point.uuid)] = (float(row[0]), float(row[1]), float(row[2]))
    return found


def _fixture(
    fixture: object,
    focuses: dict[str, tuple[float, float, float]],
    library: FixtureLibrary,
    path: Path,
) -> RigFixture | None:
    meta = _meta(fixture)
    profile = _profile(fixture, meta, library, path)
    if profile is None:
        return None
    rows = getattr(getattr(fixture, "matrix", None), "matrix", None)
    hanging = meta.get("hanging")
    if not isinstance(rows, list) or len(rows) < 4:
        placement = Placement(0.0, 0.0, 0.0, hanging=hanging is not False)
    else:
        if not isinstance(hanging, bool):
            hanging = float(rows[3][2]) >= _HANG_Z
        placement = placement_from_mvr_matrix(rows, hanging=hanging)
    universe, address = _address(fixture)
    aim = _aim(meta, fixture, focuses)
    source = meta.get("role_source")
    role_text = meta.get("role")
    if source == "user" and isinstance(role_text, str):
        role = Role(role_text)
        role_source = "user"
        role_code = "user"
        role_reason = f"set by the user to {role.value}"
        role_params: dict[str, float | str] = {"role": role.value}
    else:
        role = Role.FRONT
        role_source = "auto"
        role_code = ""
        role_reason = ""
        role_params = {}
    groups = meta.get("groups")
    group_names = tuple(str(item) for item in groups) if isinstance(groups, list) else ()
    raw_id = meta.get("id")
    fixture_id = int(raw_id) if isinstance(raw_id, int) and not isinstance(raw_id, bool) else 0
    label = str(getattr(fixture, "name", "") or profile.name)
    uuid = str(getattr(fixture, "uuid", "") or new_uuid())
    return RigFixture(
        id=fixture_id,
        uuid=uuid,
        profile_key=profile.key,
        mode=profile.mode,
        universe=universe,
        address=address,
        role=role,
        role_source=role_source,  # type: ignore[arg-type]
        role_code=role_code,
        role_params=role_params,
        role_reason=role_reason,
        placement=placement,
        aim=aim,
        groups=group_names,
        label=label,
    )


def _profile(
    fixture: object, meta: dict[str, object], library: FixtureLibrary, path: Path
) -> FixtureProfile | None:
    key = meta.get("profile_key")
    if isinstance(key, str) and key in library:
        return library.get(key)
    spec = getattr(fixture, "gdtf_spec", None)
    mode = str(getattr(fixture, "gdtf_mode", "") or "")
    if not isinstance(spec, str) or not spec:
        return None
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        match = (
            spec if spec in names else next((name for name in names if name.endswith(spec)), None)
        )
        if match is None:
            return None
        payload = archive.read(match)
        archive_name = Path(match).name
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / archive_name
        target.write_bytes(payload)
        loaded = load_gdtf(target)
    chosen: FixtureProfile | None = None
    for profile in loaded:
        if profile.key not in library:
            library.add(profile)
        if mode and profile.mode == mode:
            chosen = profile
    if chosen is not None:
        return chosen
    return loaded[0] if loaded else None


def _meta(fixture: object) -> dict[str, object]:
    commands = getattr(fixture, "custom_commands", None)
    if commands is None:
        return {}
    for command in commands:
        text = getattr(command, "custom_command", None)
        if not isinstance(text, str) or not text.startswith(_PREFIX):
            continue
        try:
            parsed = json.loads(text[len(_PREFIX) :])
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _address(fixture: object) -> tuple[int, int]:
    addresses = getattr(getattr(fixture, "addresses", None), "addresses", None)
    if not isinstance(addresses, list) or not addresses:
        return (1, 1)
    first = addresses[0]
    universe = int(getattr(first, "universe", 1) or 1)
    address = int(getattr(first, "address", 1) or 1)
    return (max(1, universe), max(1, address))


def _aim(
    meta: dict[str, object],
    fixture: object,
    focuses: dict[str, tuple[float, float, float]],
) -> tuple[float, float, float] | None:
    raw = meta.get("aim")
    if (
        isinstance(raw, list)
        and len(raw) == 3
        and all(isinstance(item, (int, float)) for item in raw)
    ):
        return (float(raw[0]), float(raw[1]), float(raw[2]))
    focus = getattr(fixture, "focus", None)
    if isinstance(focus, str) and focus in focuses:
        return focuses[focus]
    return None


def _venue(description: object) -> tuple[Venue, str]:
    user_data = getattr(description, "user_data", None)
    rows = getattr(user_data, "data", None)
    if isinstance(rows, list):
        for row in rows:
            if getattr(row, "provider", "") != "nordlys":
                continue
            text = getattr(row, "text", None)
            if not isinstance(text, str) or not text.strip():
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if not isinstance(parsed, dict):
                continue
            venue_raw = parsed.get("venue")
            name = str(parsed.get("name") or "Rig")
            if isinstance(venue_raw, dict):
                return (
                    Venue(
                        name=str(venue_raw.get("name") or "Room"),
                        width=float(venue_raw.get("width") or 10),
                        depth=float(venue_raw.get("depth") or 6),
                        height=float(venue_raw.get("height") or 4),
                        audience_depth=float(venue_raw.get("audience_depth") or 8),
                    ),
                    name,
                )
            return (default_venue(), name)
    return (default_venue(), "Rig")


def _unique_ids(fixtures: list[RigFixture]) -> list[RigFixture]:
    used: set[int] = set()
    next_id = 1
    ordered: list[RigFixture] = []
    for fixture in fixtures:
        fixture_id = fixture.id
        if fixture_id < 1 or fixture_id in used:
            while next_id in used:
                next_id += 1
            fixture_id = next_id
        used.add(fixture_id)
        next_id = max(next_id, fixture_id + 1)
        if fixture_id == fixture.id:
            ordered.append(fixture)
            continue
        ordered.append(
            RigFixture(
                id=fixture_id,
                uuid=fixture.uuid,
                profile_key=fixture.profile_key,
                mode=fixture.mode,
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
    return ordered
