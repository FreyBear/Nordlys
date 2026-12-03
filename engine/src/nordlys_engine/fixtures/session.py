"""The rig the planner edits, and the commands the shell sends for it."""

from __future__ import annotations

import base64
import json
import tempfile
from collections.abc import Callable
from pathlib import Path

from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.feedback import rig_warnings, warning_to_dict
from nordlys_engine.fixtures.gdtf import load_gdtf
from nordlys_engine.fixtures.model import FixtureLibrary, PatchedFixture, Role
from nordlys_engine.fixtures.mvr_io import export_mvr, import_mvr
from nordlys_engine.fixtures.ofl import load_ofl_document, load_ofl_path
from nordlys_engine.fixtures.rig import (
    Placement,
    Rig,
    RigFixture,
    Venue,
    empty_rig,
    new_uuid,
    rig_to_dict,
)
from nordlys_engine.fixtures.roles import assign_rig_roles, assign_role, user_role
from nordlys_engine.fixtures.samples import sample_profiles

Unsubscribe = Callable[[], None]
Listener = Callable[[dict[str, object]], None]


class RigSession:
    """One rig and the fixture library behind it. Not a process global."""

    def __init__(self, library: FixtureLibrary, rig: Rig) -> None:
        self.library = library
        self.rig = assign_rig_roles(rig, library)
        self._listeners: list[Listener] = []

    def subscribe(self, listener: Listener) -> Unsubscribe:
        self._listeners.append(listener)

        def unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return unsubscribe

    def patched(self) -> tuple[PatchedFixture, ...]:
        return tuple(fixture.patched() for fixture in self.rig.fixtures)

    def snapshot(self) -> dict[str, object]:
        document = rig_to_dict(self.rig, self.library)
        document["warnings"] = [
            warning_to_dict(item) for item in rig_warnings(self.rig, self.library)
        ]
        return {"schema": "rig/0.1", "type": "snapshot", "t_ms": 0, "data": document}

    def publish(self) -> dict[str, object]:
        message = self.snapshot()
        for listener in list(self._listeners):
            listener(message)
        return message

    def replace(self, rig: Rig) -> None:
        self.rig = assign_rig_roles(rig, self.library)
        self.publish()

    def apply(self, message: dict[str, object]) -> dict[str, object] | None:
        """Run one ``rig_*`` command. An export returns a message and does not republish."""
        command = message.get("command")
        if command == "rig_add":
            self._add(message)
        elif command == "rig_update":
            self._update(message)
        elif command == "rig_role":
            self._set_role(message, auto=False)
        elif command == "rig_role_auto":
            self._set_role(message, auto=True)
        elif command == "rig_remove":
            self._remove(message)
        elif command == "rig_venue":
            self._venue(message)
        elif command == "rig_import":
            self._import(message)
        elif command == "rig_load_profile":
            self._load_profile(message)
        elif command == "rig_export":
            return self._export()
        else:
            raise ValueError(f"unknown rig command: {command}")
        self.publish()
        return None

    def _add(self, message: dict[str, object]) -> None:
        key = message.get("profile_key")
        if not isinstance(key, str) or key not in self.library:
            raise ValueError("profile_key must name a fixture in the library")
        profile = self.library.get(key)
        hanging = message.get("hanging")
        placement = Placement(
            x=_number(message.get("x"), 0.0),
            y=_number(message.get("y"), 1.0),
            z=_number(message.get("z"), 3.2),
            rx=_number(message.get("rx"), 0.0),
            ry=_number(message.get("ry"), 0.0),
            rz=_number(message.get("rz"), 0.0),
            hanging=True if not isinstance(hanging, bool) else hanging,
        )
        universe = _int(message.get("universe"), 1)
        address = message.get("address")
        if isinstance(address, bool) or not isinstance(address, int):
            address = _next_address(self.rig, self.library, universe, profile.channel_count)
        role, code, params, reason = assign_role(profile, placement, self.rig.venue)
        fixture_id = _next_id(self.rig)
        label = message.get("label")
        self.rig = Rig(
            name=self.rig.name,
            venue=self.rig.venue,
            fixtures=(
                *self.rig.fixtures,
                RigFixture(
                    id=fixture_id,
                    uuid=new_uuid(),
                    profile_key=profile.key,
                    mode=profile.mode,
                    universe=universe,
                    address=address,
                    role=role,
                    role_source="auto",
                    role_code=code,
                    role_params=params,
                    role_reason=reason,
                    placement=placement,
                    aim=_aim(message.get("aim")),
                    groups=(),
                    label=str(label) if isinstance(label, str) and label else profile.name,
                ),
            ),
        )

    def _update(self, message: dict[str, object]) -> None:
        fixture = self._require(message)
        placement = fixture.placement
        hanging = message.get("hanging")
        placement = Placement(
            x=_number(message.get("x"), placement.x) if "x" in message else placement.x,
            y=_number(message.get("y"), placement.y) if "y" in message else placement.y,
            z=_number(message.get("z"), placement.z) if "z" in message else placement.z,
            rx=_number(message.get("rx"), placement.rx) if "rx" in message else placement.rx,
            ry=_number(message.get("ry"), placement.ry) if "ry" in message else placement.ry,
            rz=_number(message.get("rz"), placement.rz) if "rz" in message else placement.rz,
            hanging=hanging if isinstance(hanging, bool) else placement.hanging,
        )
        universe = (
            _int(message.get("universe"), fixture.universe)
            if "universe" in message
            else fixture.universe
        )
        address = (
            _int(message.get("address"), fixture.address)
            if "address" in message
            else fixture.address
        )
        label = str(message["label"]) if isinstance(message.get("label"), str) else fixture.label
        aim = _aim(message["aim"]) if "aim" in message else fixture.aim
        updated = RigFixture(
            id=fixture.id,
            uuid=fixture.uuid,
            profile_key=fixture.profile_key,
            mode=fixture.mode,
            universe=universe,
            address=address,
            role=fixture.role,
            role_source=fixture.role_source,
            role_code=fixture.role_code,
            role_params=fixture.role_params,
            role_reason=fixture.role_reason,
            placement=placement,
            aim=aim,
            groups=fixture.groups,
            label=label,
        )
        self.rig = assign_rig_roles(self._swap(updated), self.library)

    def _set_role(self, message: dict[str, object], *, auto: bool) -> None:
        fixture = self._require(message)
        if auto:
            updated = RigFixture(
                id=fixture.id,
                uuid=fixture.uuid,
                profile_key=fixture.profile_key,
                mode=fixture.mode,
                universe=fixture.universe,
                address=fixture.address,
                role=fixture.role,
                role_source="auto",
                role_code="",
                role_params={},
                role_reason="",
                placement=fixture.placement,
                aim=fixture.aim,
                groups=fixture.groups,
                label=fixture.label,
            )
            self.rig = assign_rig_roles(self._swap(updated), self.library)
            return
        role_name = message.get("role")
        if not isinstance(role_name, str):
            raise ValueError("role must be a string")
        try:
            role = Role(role_name)
        except ValueError as exc:
            raise ValueError(f"unknown role {role_name}") from exc
        self.rig = self._swap(user_role(fixture, role))

    def _remove(self, message: dict[str, object]) -> None:
        fixture = self._require(message)
        self.rig = Rig(
            name=self.rig.name,
            venue=self.rig.venue,
            fixtures=tuple(item for item in self.rig.fixtures if item.id != fixture.id),
        )

    def _venue(self, message: dict[str, object]) -> None:
        current = self.rig.venue
        self.rig = assign_rig_roles(
            Rig(
                name=str(message["name"])
                if isinstance(message.get("name"), str)
                else self.rig.name,
                venue=Venue(
                    name=str(message["venue_name"])
                    if isinstance(message.get("venue_name"), str)
                    else current.name,
                    width=_number(message.get("width"), current.width)
                    if "width" in message
                    else current.width,
                    depth=_number(message.get("depth"), current.depth)
                    if "depth" in message
                    else current.depth,
                    height=_number(message.get("height"), current.height)
                    if "height" in message
                    else current.height,
                    audience_depth=(
                        _number(message.get("audience_depth"), current.audience_depth)
                        if "audience_depth" in message
                        else current.audience_depth
                    ),
                ),
                fixtures=self.rig.fixtures,
            ),
            self.library,
        )

    def _import(self, message: dict[str, object]) -> None:
        raw = message.get("mvr_base64")
        if not isinstance(raw, str) or not raw:
            raise ValueError("mvr_base64 must be a base64 MVR file")
        try:
            blob = base64.b64decode(raw, validate=True)
        except ValueError as exc:
            raise ValueError("mvr_base64 is not valid base64") from exc
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "import.mvr"
            path.write_bytes(blob)
            self.rig = import_mvr(path, self.library)

    def _load_profile(self, message: dict[str, object]) -> None:
        filename = message.get("filename")
        raw = message.get("bytes_base64")
        if not isinstance(filename, str) or not filename:
            raise ValueError("filename must be a string")
        if not isinstance(raw, str) or not raw:
            raise ValueError("bytes_base64 must be the fixture file")
        try:
            blob = base64.b64decode(raw, validate=True)
        except ValueError as exc:
            raise ValueError("bytes_base64 is not valid base64") from exc
        suffix = Path(filename).suffix.lower()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / Path(filename).name
            path.write_bytes(blob)
            if suffix == ".json":
                document = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(document, dict):
                    raise ValueError("OFL fixture must be a JSON object")
                profiles = load_ofl_document(document, path.stem)
            elif suffix in {".gdtf", ".xml"}:
                profiles = load_gdtf(path)
            else:
                profiles = load_ofl_path(path)
        if not profiles:
            raise ValueError(f"no fixture modes in {filename}")
        for profile in profiles:
            self.library.add(profile)

    def _export(self) -> dict[str, object]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rig.mvr"
            export_mvr(self.rig, self.library, path)
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return {
            "schema": "rig/0.1",
            "type": "export",
            "t_ms": 0,
            "data": {"filename": _slug(self.rig.name) + ".mvr", "mvr_base64": encoded},
        }

    def _require(self, message: dict[str, object]) -> RigFixture:
        raw = message.get("id")
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError("id must be an integer")
        fixture = self.rig.fixture(raw)
        if fixture is None:
            raise ValueError(f"no fixture {raw}")
        return fixture

    def _swap(self, fixture: RigFixture) -> Rig:
        return Rig(
            name=self.rig.name,
            venue=self.rig.venue,
            fixtures=tuple(
                fixture if item.id == fixture.id else item for item in self.rig.fixtures
            ),
        )


def planner_library() -> FixtureLibrary:
    """Built-in profiles plus the small OFL and GDTF examples."""
    library = library_with_builtins()
    for profile in sample_profiles():
        library.add(profile)
    return library


def open_planner(demo: bool) -> RigSession:
    """A session with the demo rig, or an empty room."""
    from nordlys_engine.fixtures.demo import demo_rig

    library = planner_library()
    return RigSession(library, demo_rig() if demo else empty_rig())


def _next_id(rig: Rig) -> int:
    if not rig.fixtures:
        return 1
    return max(fixture.id for fixture in rig.fixtures) + 1


def _next_address(rig: Rig, library: FixtureLibrary, universe: int, count: int) -> int:
    spans = []
    for fixture in rig.fixtures:
        if fixture.universe != universe:
            continue
        width = max(1, library.get(fixture.profile_key).channel_count)
        spans.append((fixture.address, fixture.address + width - 1))
    candidate = 1
    need = max(1, count)
    while candidate + need - 1 <= 512:
        end = candidate + need - 1
        if all(end < start or candidate > stop for start, stop in spans):
            return candidate
        candidate = max(stop for _, stop in spans if stop >= candidate) + 1
    return 1


def _number(value: object, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


def _int(value: object, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value


def _aim(value: object) -> tuple[float, float, float] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("aim must be three numbers or null")
    numbers = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError("aim must be three numbers or null")
        numbers.append(float(item))
    return (numbers[0], numbers[1], numbers[2])


def _slug(name: str) -> str:
    cleaned = "".join(
        character if character.isalnum() else "-" for character in name.strip().lower()
    )
    return cleaned.strip("-") or "rig"
