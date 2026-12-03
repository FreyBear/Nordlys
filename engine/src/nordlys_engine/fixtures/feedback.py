"""Readable warnings about a rig.

Each warning has a severity, a code the shell translates, and an English
sentence. The codes are stable; the sentences are the fallback.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from nordlys_engine.fixtures.model import Capability, FixtureLibrary, Role
from nordlys_engine.fixtures.rig import Rig, RigFixture

Severity = Literal["info", "warning", "error"]

# Colour fixtures inside this many metres of x = 0 do not count for symmetry.
CENTER_M = 0.25
AIM_OVERLAP_M = 0.4
POSITION_OVERLAP_M = 0.2

_AREAS = ("front_left", "front_right", "back_left", "back_right")


@dataclass(frozen=True)
class RigWarning:
    """One finding. ``params`` are numbers and short tokens, safe to interpolate."""

    code: str
    severity: Severity
    action: str
    params: dict[str, float | str | int]
    fixture_ids: tuple[int, ...]
    message: str


def rig_warnings(rig: Rig, library: FixtureLibrary) -> tuple[RigWarning, ...]:
    """Every finding for ``rig``, in a stable order."""
    found: list[RigWarning] = []
    found.extend(_symmetry(rig, library))
    found.extend(_coverage(rig, library))
    found.extend(_front(rig))
    found.extend(_capabilities(rig, library))
    found.extend(_addresses(rig, library))
    found.extend(_aims(rig, library))
    found.extend(_stacked(rig))
    return tuple(found)


def warning_to_dict(warning: RigWarning) -> dict[str, object]:
    return {
        "code": warning.code,
        "severity": warning.severity,
        "action": warning.action,
        "params": dict(warning.params),
        "fixture_ids": list(warning.fixture_ids),
        "message": warning.message,
    }


def _lights(rig: Rig, library: FixtureLibrary) -> list[tuple[RigFixture, frozenset[Capability]]]:
    rows: list[tuple[RigFixture, frozenset[Capability]]] = []
    for fixture in rig.fixtures:
        profile = library.get(fixture.profile_key)
        if profile.fixture_class.value == "smoke" or (
            Capability.SMOKE in profile.capabilities
            and Capability.INTENSITY not in profile.capabilities
        ):
            continue
        rows.append((fixture, profile.capabilities))
    return rows


def _symmetry(rig: Rig, library: FixtureLibrary) -> list[RigWarning]:
    left = 0
    right = 0
    ids: list[int] = []
    for fixture, caps in _lights(rig, library):
        if Capability.COLOR not in caps:
            continue
        ids.append(fixture.id)
        if fixture.placement.x < -CENTER_M:
            left += 1
        elif fixture.placement.x > CENTER_M:
            right += 1
    if left >= 2 and right == 0:
        return [
            RigWarning(
                code="symmetry_left",
                severity="warning",
                action="mirror",
                params={"count": left},
                fixture_ids=tuple(ids),
                message=(
                    "all the color fixtures are on the left, so symmetric effects will be weak"
                ),
            )
        ]
    if right >= 2 and left == 0:
        return [
            RigWarning(
                code="symmetry_right",
                severity="warning",
                action="mirror",
                params={"count": right},
                fixture_ids=tuple(ids),
                message=(
                    "all the color fixtures are on the right, so symmetric effects will be weak"
                ),
            )
        ]
    return []


def _coverage(rig: Rig, library: FixtureLibrary) -> list[RigWarning]:
    covered = {name: False for name in _AREAS}
    half_depth = rig.venue.depth / 2
    for fixture, caps in _lights(rig, library):
        if Capability.INTENSITY not in caps and Capability.COLOR not in caps:
            continue
        point = (
            fixture.aim
            if fixture.aim is not None
            else (fixture.placement.x, fixture.placement.y, fixture.placement.z)
        )
        if point[1] < 0 or point[1] > rig.venue.depth:
            point = (fixture.placement.x, fixture.placement.y, fixture.placement.z)
        if point[1] < 0 or point[1] > rig.venue.depth:
            continue
        side = "left" if point[0] < 0 else "right"
        depth = "front" if point[1] < half_depth else "back"
        covered[f"{depth}_{side}"] = True
    warnings: list[RigWarning] = []
    for name in _AREAS:
        if covered[name]:
            continue
        warnings.append(
            RigWarning(
                code="coverage",
                severity="warning",
                action="cover_area",
                params={"area": name},
                fixture_ids=(),
                message=f"no light covers the {name.replace('_', ' ')} of the stage",
            )
        )
    return warnings


def _front(rig: Rig) -> list[RigWarning]:
    if any(fixture.role in {Role.FRONT, Role.WASH} for fixture in rig.fixtures):
        return []
    return [
        RigWarning(
            code="front_missing",
            severity="error",
            action="add_front",
            params={},
            fixture_ids=(),
            message="no front light, so the audience cannot see the performer",
        )
    ]


def _capabilities(rig: Rig, library: FixtureLibrary) -> list[RigWarning]:
    present: set[Capability] = set()
    for fixture in rig.fixtures:
        present |= library.get(fixture.profile_key).capabilities
    warnings: list[RigWarning] = []
    if Capability.COLOR not in present:
        warnings.append(
            RigWarning(
                code="missing_color",
                severity="warning",
                action="add_color",
                params={},
                fixture_ids=(),
                message="no color fixtures, so scenes that need a palette fall back to intensity",
            )
        )
    if Capability.STROBE not in present:
        warnings.append(
            RigWarning(
                code="missing_strobe",
                severity="warning",
                action="add_strobe",
                params={},
                fixture_ids=(),
                message="add a strobe to get the full effect of drops",
            )
        )
    if Capability.POSITION not in present:
        warnings.append(
            RigWarning(
                code="missing_position",
                severity="warning",
                action="add_mover",
                params={},
                fixture_ids=(),
                message="no moving fixtures, so sweeps will not run",
            )
        )
    return warnings


def _addresses(rig: Rig, library: FixtureLibrary) -> list[RigWarning]:
    spans: list[tuple[RigFixture, int]] = []
    warnings: list[RigWarning] = []
    for fixture in rig.fixtures:
        count = library.get(fixture.profile_key).channel_count
        end = fixture.address + max(count, 1) - 1
        if fixture.address < 1 or end > 512:
            warnings.append(
                RigWarning(
                    code="address_past_end",
                    severity="error",
                    action="fix_address",
                    params={
                        "label": fixture.label or fixture.profile_key,
                        "address": fixture.address,
                        "channels": count,
                        "universe": fixture.universe,
                    },
                    fixture_ids=(fixture.id,),
                    message=(
                        f"{fixture.label or fixture.profile_key} at address {fixture.address} "
                        f"needs {count} channels and leaves universe {fixture.universe}"
                    ),
                )
            )
        spans.append((fixture, end))
    spans.sort(key=lambda item: (item[0].universe, item[0].address, item[0].id))
    reported: set[tuple[int, int]] = set()
    for index, (fixture, end) in enumerate(spans):
        for other, other_end in spans[index + 1 :]:
            if other.universe != fixture.universe:
                break
            if fixture.address <= other_end and other.address <= end:
                pair = (fixture.id, other.id)
                if pair in reported:
                    continue
                reported.add(pair)
                warnings.append(
                    RigWarning(
                        code="address_overlap",
                        severity="error",
                        action="fix_address",
                        params={
                            "address": fixture.address,
                            "other": other.address,
                            "universe": fixture.universe,
                            "label": fixture.label or fixture.profile_key,
                            "other_label": other.label or other.profile_key,
                        },
                        fixture_ids=pair,
                        message=(
                            f"{fixture.label or fixture.profile_key} at {fixture.address} overlaps "
                            f"{other.label or other.profile_key} at {other.address} "
                            f"on universe {fixture.universe}"
                        ),
                    )
                )
    return warnings


def _aims(rig: Rig, library: FixtureLibrary) -> list[RigWarning]:
    movers = [
        fixture
        for fixture in rig.fixtures
        if fixture.aim is not None
        and Capability.POSITION in library.get(fixture.profile_key).capabilities
    ]
    warnings: list[RigWarning] = []
    for index, fixture in enumerate(movers):
        for other in movers[index + 1 :]:
            assert fixture.aim is not None and other.aim is not None
            if _distance(fixture.aim, other.aim) <= AIM_OVERLAP_M:
                warnings.append(
                    RigWarning(
                        code="aim_overlap",
                        severity="warning",
                        action="separate_aims",
                        params={
                            "label": fixture.label or fixture.profile_key,
                            "other_label": other.label or other.profile_key,
                        },
                        fixture_ids=(fixture.id, other.id),
                        message=(
                            f"{fixture.label or fixture.profile_key} and "
                            f"{other.label or other.profile_key} point at the same spot"
                        ),
                    )
                )
    return warnings


def _stacked(rig: Rig) -> list[RigWarning]:
    warnings: list[RigWarning] = []
    fixtures = rig.fixtures
    for index, fixture in enumerate(fixtures):
        for other in fixtures[index + 1 :]:
            origin = (fixture.placement.x, fixture.placement.y, fixture.placement.z)
            their = (other.placement.x, other.placement.y, other.placement.z)
            if _distance(origin, their) <= POSITION_OVERLAP_M:
                warnings.append(
                    RigWarning(
                        code="position_overlap",
                        severity="warning",
                        action="separate_fixtures",
                        params={
                            "label": fixture.label or fixture.profile_key,
                            "other_label": other.label or other.profile_key,
                        },
                        fixture_ids=(fixture.id, other.id),
                        message=(
                            f"{fixture.label or fixture.profile_key} and "
                            f"{other.label or other.profile_key} occupy the same point"
                        ),
                    )
                )
    return warnings


def _distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
