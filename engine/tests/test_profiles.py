"""Profiles, patch and the three fallback rigs."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from nordlys_engine.dmx.output import NullOutput
from nordlys_engine.dmx.safety import (
    STROBE_CEILING_HZ,
    SafetyGate,
    ShowSafety,
    bindings,
    commanded_strobe_hz,
)
from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.gdtf import load_gdtf
from nordlys_engine.fixtures.model import (
    ChannelKind,
    FixtureLibrary,
    FixtureLimits,
    PatchedFixture,
    Role,
)
from nordlys_engine.fixtures.ofl import load_ofl_document
from nordlys_engine.fixtures.patch import PatchError, PatchStore
from nordlys_engine.fixtures.render import FixtureLook, render_frames

_OFL = {
    "name": "Synthetic Wash",
    "categories": ["Wash"],
    "availableChannels": {
        "Dimmer": {"capability": {"type": "Intensity"}},
        "Red": {"capability": {"type": "ColorIntensity", "color": "Red"}},
        "Macro": {"capability": {"type": "Effect", "effectName": "Unknown"}},
        "Shutter": {
            "capabilities": [
                {"dmxRange": [0, 9], "type": "ShutterStrobe", "shutterEffect": "Closed"},
                {
                    "dmxRange": [10, 249],
                    "type": "ShutterStrobe",
                    "shutterEffect": "Strobe",
                    "speedStart": "1Hz",
                    "speedEnd": "25Hz",
                },
                {"dmxRange": [250, 255], "type": "ShutterStrobe", "shutterEffect": "Open"},
            ]
        },
        "Wheel": {
            "capabilities": [
                {"dmxRange": [0, 10], "type": "WheelSlot", "slotNumber": 1, "wheel": "Color"},
                {"dmxRange": [20, 30], "type": "WheelSlot", "slotNumber": 2, "wheel": "Color"},
            ]
        },
    },
    "wheels": {
        "Color": {
            "slots": [
                {"type": "Color", "name": "Red", "colors": ["#ff0000"]},
                {"type": "Color", "name": "Blue", "colors": ["#0000ff"]},
            ]
        }
    },
    "modes": [
        {
            "name": "5ch",
            "channels": ["Dimmer", "Red", "Macro", "Shutter", "Wheel"],
        }
    ],
}


def test_ofl_ignores_unknown_channels_and_reads_strobe() -> None:
    profiles = load_ofl_document(_OFL, "acme/wash")
    assert len(profiles) == 1
    profile = profiles[0]
    assert any("unknown capability" in warning for warning in profile.warnings)
    shutter = next(channel for channel in profile.channels if channel.spans)
    assert commanded_strobe_hz(249, shutter.spans) == pytest.approx(25)
    wheel = next(channel for channel in profile.channels if channel.wheel)
    assert {slot.dmx for slot in wheel.wheel} == {5, 25}


def test_gdtf_mode_exposes_dimmer_strobe_and_pan(tmp_path: Path) -> None:
    path = tmp_path / "wash.gdtf"
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.2">
  <FixtureType Manufacturer="Nordlys" Name="Test Wash" ShortName="Wash" LongName="Test Wash"
    Description="synthetic" FixtureTypeID="8EAC5323-C63A-4C21-96CF-5DBF4AF049B6">
    <AttributeDefinitions>
      <Attributes>
        <Attribute Name="Dimmer"/>
        <Attribute Name="Shutter1"/>
        <Attribute Name="Pan"/>
        <Attribute Name="NoFeature"/>
      </Attributes>
    </AttributeDefinitions>
    <Geometries><Geometry Name="Base"/></Geometries>
    <DMXModes>
      <DMXMode Name="Standard" Geometry="Base">
        <DMXChannels>
          <DMXChannel DMXBreak="1" Offset="1" Geometry="Base">
            <LogicalChannel Attribute="Dimmer">
              <ChannelFunction Name="Dimmer" Attribute="Dimmer" DMXFrom="0/1"
                PhysicalFrom="0" PhysicalTo="1"/>
            </LogicalChannel>
          </DMXChannel>
          <DMXChannel DMXBreak="1" Offset="2" Geometry="Base">
            <LogicalChannel Attribute="Shutter1">
              <ChannelFunction Name="Shutter" Attribute="Shutter1" DMXFrom="0/1">
                <ChannelSet Name="Closed" DMXFrom="0/1" PhysicalFrom="0" PhysicalTo="0"/>
                <ChannelSet Name="Strobe" DMXFrom="10/1" PhysicalFrom="1" PhysicalTo="20"/>
                <ChannelSet Name="Open" DMXFrom="250/1" PhysicalFrom="0" PhysicalTo="0"/>
              </ChannelFunction>
            </LogicalChannel>
          </DMXChannel>
          <DMXChannel DMXBreak="1" Offset="3" Geometry="Base">
            <LogicalChannel Attribute="Pan">
              <ChannelFunction Name="Pan" Attribute="Pan" DMXFrom="0/1"
                PhysicalFrom="-270" PhysicalTo="270"/>
            </LogicalChannel>
          </DMXChannel>
        </DMXChannels>
      </DMXMode>
    </DMXModes>
  </FixtureType>
</GDTF>
"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("description.xml", xml)
    profiles = load_gdtf(path)
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile.channel_count == 3
    shutter = profile.channels[1]
    assert commanded_strobe_hz(249, shutter.spans) == pytest.approx(20)
    assert "position" in profile.capabilities


def test_16bit_pan_tilt_ofl_gdtf_render_and_safety_clamp(tmp_path: Path) -> None:
    ofl_16 = {
        "name": "Pro Mover 16",
        "categories": ["Moving Head"],
        "availableChannels": {
            "Dimmer": {"capability": {"type": "Intensity"}},
            "Pan": {
                "fineChannelAliases": ["Pan fine"],
                "capability": {"type": "Pan", "angleStart": "-270deg", "angleEnd": "270deg"},
            },
            "Tilt": {
                "fineChannelAliases": ["Tilt fine"],
                "capability": {"type": "Tilt", "angleStart": "-135deg", "angleEnd": "135deg"},
            },
        },
        "modes": [{"name": "5ch", "channels": ["Dimmer", "Pan", "Pan fine", "Tilt", "Tilt fine"]}],
    }
    profile = load_ofl_document(ofl_16, "nordlys/mover16")[0]
    kinds = [ch.kind for ch in profile.channels]
    assert kinds == [
        ChannelKind.INTENSITY,
        ChannelKind.PAN,
        ChannelKind.PAN_FINE,
        ChannelKind.TILT,
        ChannelKind.TILT_FINE,
    ]

    library = FixtureLibrary()
    library.add(profile)
    fixture = PatchedFixture(
        1,
        profile.key,
        profile.mode,
        1,
        1,
        Role.EFFECT,
        limits=FixtureLimits(pan_min=0.1, pan_max=0.6),
    )
    # Render a fractional pan (0.502) that produces a non-zero fine byte.
    look = FixtureLook(1.0, (1.0, 1.0, 1.0), 0.502, 0.251, 0.0, 0.0)
    frame = render_frames([fixture], library, {1: look}, 0, ShowSafety())[1]
    pan16 = (frame[1] << 8) | frame[2]
    tilt16 = (frame[3] << 8) | frame[4]
    assert abs(pan16 / 65_535 - 0.502) < 1e-4
    assert abs(tilt16 / 65_535 - 0.251) < 1e-4
    assert frame[2] > 0

    # SafetyGate preserves the fine byte inside limits, and zeroes it when pan is clamped.
    gate = SafetyGate(NullOutput(), ShowSafety(), bindings([fixture], library))
    safe_inside = gate.send_frame(1, frame)
    assert safe_inside[1] == frame[1] and safe_inside[2] == frame[2]

    over = render_frames(
        [fixture],
        library,
        {1: FixtureLook(1.0, (1.0, 1.0, 1.0), 0.902, 0.251, 0.0, 0.0)},
        0,
        ShowSafety(),
    )[1]
    safe_clamped = gate.send_frame(1, over)
    assert safe_clamped[1] <= int(round(0.6 * 255))
    assert safe_clamped[2] == 0

    # GDTF 16-bit Offset="1,2" also maps PAN_FINE.
    gdtf_path = tmp_path / "mover16.gdtf"
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.2">
  <FixtureType Manufacturer="Nordlys" Name="Mover16" ShortName="M16" LongName="Mover16"
    Description="synthetic" FixtureTypeID="8EAC5323-C63A-4C21-96CF-5DBF4AF049B7">
    <AttributeDefinitions>
      <Attributes><Attribute Name="Pan"/><Attribute Name="Tilt"/></Attributes>
    </AttributeDefinitions>
    <Geometries><Geometry Name="Base"/></Geometries>
    <DMXModes>
      <DMXMode Name="16bit" Geometry="Base">
        <DMXChannels>
          <DMXChannel DMXBreak="1" Offset="1,2" Geometry="Base">
            <LogicalChannel Attribute="Pan">
              <ChannelFunction Name="Pan" Attribute="Pan" DMXFrom="0/2"/>
            </LogicalChannel>
          </DMXChannel>
          <DMXChannel DMXBreak="1" Offset="3,4" Geometry="Base">
            <LogicalChannel Attribute="Tilt">
              <ChannelFunction Name="Tilt" Attribute="Tilt" DMXFrom="0/2"/>
            </LogicalChannel>
          </DMXChannel>
        </DMXChannels>
      </DMXMode>
    </DMXModes>
  </FixtureType>
</GDTF>
"""
    with zipfile.ZipFile(gdtf_path, "w") as archive:
        archive.writestr("description.xml", xml)
    gdtf_profile = load_gdtf(gdtf_path)[0]
    assert [ch.kind for ch in gdtf_profile.channels] == [
        ChannelKind.PAN,
        ChannelKind.PAN_FINE,
        ChannelKind.TILT,
        ChannelKind.TILT_FINE,
    ]


def test_patch_rejects_overlap_and_addresses_past_the_universe(tmp_path: Path) -> None:
    library = library_with_builtins()
    with PatchStore(tmp_path / "patch.sqlite") as store:
        for profile in (library.get(key) for key in library.keys()):
            store.save_profile(profile)
        store.add(PatchedFixture(1, "nordlys/rgb", "4ch", 1, 1, Role.FRONT, label="A"), library)
        with pytest.raises(PatchError):
            store.add(PatchedFixture(2, "nordlys/rgb", "4ch", 1, 3, Role.FRONT, label="B"), library)
        with pytest.raises(PatchError):
            store.add(
                PatchedFixture(3, "nordlys/head", "7ch", 1, 510, Role.EFFECT, label="C"), library
            )
        store.add(
            PatchedFixture(4, "nordlys/dimmer", "1ch", 1, 10, Role.AUDIENCE, label="D"), library
        )
        again = PatchStore(tmp_path / "patch.sqlite")
        loaded = again.load_into(library)
        again.close()
        assert [fixture.label for fixture in loaded] == ["A", "D"]


def test_three_rigs_fall_back_for_color_movement_and_strobe() -> None:
    library = library_with_builtins()
    safety = ShowSafety()
    look = FixtureLook(1.0, (0.0, 0.0, 1.0), 0.8, 0.3, 25.0, 0.0)
    rigs = {
        "head": "nordlys/head",
        "dimmer": "nordlys/dimmer",
        "wheel": "nordlys/wheel",
    }
    frames: dict[str, bytes] = {}
    for name, key in rigs.items():
        fixture = PatchedFixture(1, key, "mode", 1, 1, Role.WASH)
        frames[name] = render_frames([fixture], library, {1: look}, position_ms=0, safety=safety)[1]

    head = frames["head"]
    assert head[3] == 255  # blue
    assert head[5] == int(round(0.8 * 255))
    hz = commanded_strobe_hz(head[4], library.get("nordlys/head").channels[4].spans)
    assert hz is not None and hz <= STROBE_CEILING_HZ

    dimmer = frames["dimmer"]
    assert dimmer[0] > 200
    assert dimmer[1] == 0  # no color channel and no pan
    dark = render_frames(
        [PatchedFixture(1, "nordlys/dimmer", "1ch", 1, 1, Role.WASH)],
        library,
        {1: look},
        position_ms=50,
        safety=safety,
    )[1]
    assert dark[0] < 16  # fallback blink, inside the 10 Hz period

    wheel = frames["wheel"]
    assert wheel[1] == 170  # nearest slot to blue
    red = render_frames(
        [PatchedFixture(1, "nordlys/wheel", "2ch", 1, 1, Role.WASH)],
        library,
        {1: FixtureLook(1.0, (1.0, 0.0, 0.0), None, None, 0.0, 0.0)},
        position_ms=0,
        safety=safety,
    )[1]
    assert red[1] == 0
    assert red[1] != wheel[1]
