"""Fixture model.

Profiles come from the built-in set, Open Fixture Library JSON or GDTF.
A manual patch (address, universe, type, role) is stored in SQLite.
"""

from nordlys_engine.fixtures.model import (
    Capability,
    FixtureClass,
    FixtureLibrary,
    FixtureProfile,
    PatchedFixture,
    Role,
)

__all__ = [
    "Capability",
    "FixtureClass",
    "FixtureLibrary",
    "FixtureProfile",
    "PatchedFixture",
    "Role",
]
