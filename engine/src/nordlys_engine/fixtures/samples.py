"""Small fixture examples that ship with the engine.

They are original Nordlys documents in the OFL JSON shape and in GDTF.
The Open Fixture Library corpus is not included.
"""

from __future__ import annotations

import json
from importlib.resources import as_file, files

from nordlys_engine.fixtures.gdtf import load_gdtf
from nordlys_engine.fixtures.model import FixtureProfile
from nordlys_engine.fixtures.ofl import load_ofl_document


def sample_profiles() -> tuple[FixtureProfile, ...]:
    """The par, the strobe and the beam that the planner lists beside the built-ins."""
    root = files("nordlys_engine.fixtures").joinpath("samples")
    found: list[FixtureProfile] = []
    for name in ("nordlys-par.json", "nordlys-strobe.json"):
        document = json.loads(root.joinpath(name).read_text(encoding="utf-8"))
        slug = "nordlys/" + name.removesuffix(".json")
        found.extend(load_ofl_document(document, slug))
    beam = root.joinpath("nordlys-beam.xml")
    with as_file(beam) as path:
        found.extend(load_gdtf(path))
    return tuple(found)
