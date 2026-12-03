"""Profiles, patch and the three fallback rigs."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from nordlys_engine.dmx.safety import STROBE_CEILING_HZ, ShowSafety, commanded_strobe_hz
from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.gdtf import load_gdtf
from nordlys_engine.fixtures.model import PatchedFixture, Role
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
