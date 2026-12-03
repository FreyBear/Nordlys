"""SQLite patch: address, universe, fixture type and role.

The file is separate from the analysis library. Positions live on the MVR rig,
not in this database.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from nordlys_engine.fixtures.model import (
    FixtureLibrary,
    FixtureProfile,
    PatchedFixture,
    Role,
    limits_from_dict,
    limits_to_dict,
    profile_from_dict,
    profile_to_dict,
)
from nordlys_engine.platform.paths import user_data_dir

SCHEMA_VERSION = 1

_CREATE = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    key TEXT PRIMARY KEY,
    json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fixtures (
    id INTEGER PRIMARY KEY,
    profile_key TEXT NOT NULL,
    mode TEXT NOT NULL,
    universe INTEGER NOT NULL,
    address INTEGER NOT NULL,
    role TEXT NOT NULL,
    groups_json TEXT NOT NULL,
    label TEXT NOT NULL,
    limits_json TEXT NOT NULL
);
"""


class PatchError(ValueError):
    """The patch would overlap, leave the universe, or name an unknown profile."""


def default_patch_path() -> Path:
    """``patch.sqlite`` in the platform data directory. Does not create it."""
    return user_data_dir() / "patch.sqlite"


class PatchStore:
    """One SQLite file of profiles and patched fixtures."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> PatchStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def save_profile(self, profile: FixtureProfile) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO profiles (key, json) VALUES (?, ?)",
            (profile.key, json.dumps(profile_to_dict(profile))),
        )
        self._conn.commit()

    def profiles(self) -> tuple[FixtureProfile, ...]:
        rows = self._conn.execute("SELECT json FROM profiles ORDER BY key").fetchall()
        return tuple(profile_from_dict(json.loads(str(row["json"]))) for row in rows)

    def add(self, fixture: PatchedFixture, library: FixtureLibrary) -> None:
        """Insert one fixture after checking the universe and the other heads."""
        if fixture.profile_key not in library:
            raise PatchError(f"unknown fixture type {fixture.profile_key}")
        profile = library.get(fixture.profile_key)
        self._check_fit(fixture, profile.channel_count, exclude_id=None)
        self._conn.execute(
            """
            INSERT INTO fixtures (
                id, profile_key, mode, universe, address, role, groups_json, label, limits_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _fixture_row(fixture),
        )
        self._conn.commit()

    def remove(self, fixture_id: int) -> None:
        self._conn.execute("DELETE FROM fixtures WHERE id = ?", (fixture_id,))
        self._conn.commit()

    def fixtures(self) -> tuple[PatchedFixture, ...]:
        rows = self._conn.execute(
            "SELECT * FROM fixtures ORDER BY universe, address, id"
        ).fetchall()
        return tuple(_fixture_from_row(row) for row in rows)

    def load_into(self, library: FixtureLibrary) -> tuple[PatchedFixture, ...]:
        """Add stored profiles to ``library`` and return the patched fixtures."""
        for profile in self.profiles():
            library.add(profile)
        return self.fixtures()

    def _check_fit(self, fixture: PatchedFixture, count: int, exclude_id: int | None) -> None:
        if count < 1:
            raise PatchError(f"{fixture.profile_key} has no channels")
        end = fixture.address + count - 1
        if end > 512:
            raise PatchError(
                f"{fixture.label or fixture.profile_key} at address {fixture.address} "
                f"needs {count} channels and leaves universe {fixture.universe}"
            )
        for other in self.fixtures():
            if other.id == exclude_id or other.universe != fixture.universe:
                continue
            # Channel count of an already stored fixture comes from its saved profile.
            other_count = self._stored_count(other.profile_key)
            other_end = other.address + other_count - 1
            if fixture.address <= other_end and other.address <= end:
                raise PatchError(
                    f"address {fixture.address} overlaps {other.label or other.profile_key} "
                    f"at {other.address} on universe {fixture.universe}"
                )

    def _stored_count(self, key: str) -> int:
        row = self._conn.execute("SELECT json FROM profiles WHERE key = ?", (key,)).fetchone()
        if row is None:
            return 1
        profile = profile_from_dict(json.loads(str(row["json"])))
        return max(1, profile.channel_count)

    def _migrate(self) -> None:
        row = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_meta'"
        ).fetchone()
        if row is None:
            self._conn.executescript(_CREATE)
            self._conn.execute(
                "INSERT INTO schema_meta (key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            self._conn.commit()
            return
        current = self._conn.execute(
            "SELECT value FROM schema_meta WHERE key = 'schema_version'"
        ).fetchone()
        version = int(current["value"]) if current is not None else 0
        if version != SCHEMA_VERSION:
            raise PatchError(
                f"{self.path} has schema version {version}; this build expects {SCHEMA_VERSION}"
            )


def _fixture_row(fixture: PatchedFixture) -> tuple[object, ...]:
    return (
        fixture.id,
        fixture.profile_key,
        fixture.mode,
        fixture.universe,
        fixture.address,
        fixture.role.value,
        json.dumps(list(fixture.groups)),
        fixture.label,
        json.dumps(limits_to_dict(fixture.limits)),
    )


def _fixture_from_row(row: sqlite3.Row) -> PatchedFixture:
    groups = json.loads(str(row["groups_json"]))
    limits = json.loads(str(row["limits_json"]))
    return PatchedFixture(
        id=int(row["id"]),
        profile_key=str(row["profile_key"]),
        mode=str(row["mode"]),
        universe=int(row["universe"]),
        address=int(row["address"]),
        role=Role(str(row["role"])),
        groups=tuple(str(item) for item in groups) if isinstance(groups, list) else (),
        label=str(row["label"]),
        limits=limits_from_dict(limits if isinstance(limits, dict) else {}),
    )
