"""Small fixture types that ship with the engine.

These are Nordlys definitions in the same shape as a loaded profile. They are
not copies of Open Fixture Library fixtures. A show can run with no download.
"""

from __future__ import annotations

from nordlys_engine.fixtures.model import (
    ChannelDef,
    ChannelKind,
    FixtureClass,
    FixtureLibrary,
    FixtureProfile,
    PatchedFixture,
    Role,
    StrobeSpan,
    WheelSlot,
)

# 1 Hz at DMX 10 through 20 Hz at DMX 249. The safety layer clamps this curve.
HEAD_STROBE_SPANS = (
    StrobeSpan(0, 9, "closed"),
    StrobeSpan(10, 249, "strobe", 1.0, 20.0),
    StrobeSpan(250, 255, "open"),
)

_WHEEL = (
    WheelSlot(0, (1.0, 0.0, 0.0)),
    WheelSlot(85, (0.0, 1.0, 0.0)),
    WheelSlot(170, (0.0, 0.0, 1.0)),
    WheelSlot(255, (1.0, 1.0, 1.0)),
)


def builtin_profiles() -> tuple[FixtureProfile, ...]:
    """Dimmer, RGB par, color wheel, moving head and a smoke machine."""
    return (
        FixtureProfile(
            key="nordlys/dimmer",
            name="Dimmer",
            manufacturer="Nordlys",
            fixture_class=FixtureClass.DIMMER,
            mode="1ch",
            channels=(ChannelDef(0, ChannelKind.INTENSITY),),
            source="builtin",
        ),
        FixtureProfile(
            key="nordlys/rgb",
            name="RGB par",
            manufacturer="Nordlys",
            fixture_class=FixtureClass.PAR,
            mode="4ch",
            channels=(
                ChannelDef(0, ChannelKind.INTENSITY),
                ChannelDef(1, ChannelKind.RED),
                ChannelDef(2, ChannelKind.GREEN),
                ChannelDef(3, ChannelKind.BLUE),
            ),
            source="builtin",
        ),
        FixtureProfile(
            key="nordlys/wheel",
            name="Color wheel wash",
            manufacturer="Nordlys",
            fixture_class=FixtureClass.WASH,
            mode="2ch",
            channels=(
                ChannelDef(0, ChannelKind.INTENSITY),
                ChannelDef(1, ChannelKind.COLOR_WHEEL, wheel=_WHEEL),
            ),
            source="builtin",
        ),
        FixtureProfile(
            key="nordlys/head",
            name="Moving head",
            manufacturer="Nordlys",
            fixture_class=FixtureClass.MOVING_HEAD,
            mode="7ch",
            channels=(
                ChannelDef(0, ChannelKind.INTENSITY),
                ChannelDef(1, ChannelKind.RED),
                ChannelDef(2, ChannelKind.GREEN),
                ChannelDef(3, ChannelKind.BLUE),
                ChannelDef(4, ChannelKind.STROBE, spans=HEAD_STROBE_SPANS),
                ChannelDef(5, ChannelKind.PAN),
                ChannelDef(6, ChannelKind.TILT),
            ),
            source="builtin",
        ),
        FixtureProfile(
            key="nordlys/smoke",
            name="Smoke",
            manufacturer="Nordlys",
            fixture_class=FixtureClass.SMOKE,
            mode="1ch",
            channels=(ChannelDef(0, ChannelKind.SMOKE),),
            source="builtin",
        ),
    )


def library_with_builtins() -> FixtureLibrary:
    """A library that already contains :func:`builtin_profiles`."""
    library = FixtureLibrary()
    for profile in builtin_profiles():
        library.add(profile)
    return library


def demo_patch() -> tuple[PatchedFixture, ...]:
    """A small rig for ``--demo``: color, movement, a dimmer and smoke.

    Addresses do not overlap. There is no 3D position yet.
    """
    return (
        PatchedFixture(1, "nordlys/rgb", "4ch", 1, 1, Role.FRONT, ("front",), "Front L"),
        PatchedFixture(2, "nordlys/rgb", "4ch", 1, 5, Role.FRONT, ("front",), "Front R"),
        PatchedFixture(3, "nordlys/rgb", "4ch", 1, 9, Role.SIDE, ("side",), "Side L"),
        PatchedFixture(4, "nordlys/rgb", "4ch", 1, 13, Role.SIDE, ("side",), "Side R"),
        PatchedFixture(5, "nordlys/head", "7ch", 1, 20, Role.EFFECT, ("effect",), "Head L"),
        PatchedFixture(6, "nordlys/head", "7ch", 1, 30, Role.EFFECT, ("effect",), "Head R"),
        PatchedFixture(7, "nordlys/dimmer", "1ch", 1, 50, Role.AUDIENCE, ("house",), "House"),
        PatchedFixture(8, "nordlys/smoke", "1ch", 1, 60, Role.EFFECT, ("smoke",), "Smoke"),
    )
