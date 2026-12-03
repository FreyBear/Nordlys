"""Write a small GDTF zip from a Nordlys profile.

The file is enough for another MVR tool to see the mode and the channels.
It is not a copy of a manufacturer's GDTF.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from nordlys_engine.fixtures.model import ChannelKind, FixtureProfile

_ATTR = {
    ChannelKind.INTENSITY: "Dimmer",
    ChannelKind.RED: "ColorAdd_R",
    ChannelKind.GREEN: "ColorAdd_G",
    ChannelKind.BLUE: "ColorAdd_B",
    ChannelKind.WHITE: "ColorAdd_W",
    ChannelKind.AMBER: "ColorAdd_A",
    ChannelKind.PAN: "Pan",
    ChannelKind.TILT: "Tilt",
    ChannelKind.ZOOM: "Zoom",
    ChannelKind.STROBE: "Shutter1",
    ChannelKind.COLOR_WHEEL: "Color1",
    ChannelKind.SMOKE: "Fog",
}


def write_profile_gdtf(profile: FixtureProfile, path: Path) -> None:
    """Pack ``description.xml`` for ``profile`` into ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    xml = profile_to_gdtf_xml(profile)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("description.xml", xml)


def profile_to_gdtf_xml(profile: FixtureProfile) -> str:
    """One DMX mode. Channel offsets match the Nordlys profile."""
    attributes = []
    channels = []
    seen: set[str] = set()
    for channel in sorted(profile.channels, key=lambda item: item.offset):
        attribute = _ATTR.get(channel.kind)
        if attribute is None or attribute in seen:
            continue
        seen.add(attribute)
        attributes.append(f'        <Attribute Name="{attribute}"/>')
        channels.append(_channel_xml(attribute, channel.offset + 1, channel.kind, profile))
    attribute_xml = "\n".join(attributes)
    channel_xml = "\n".join(channels)
    name = _xml(profile.name)
    manufacturer = _xml(profile.manufacturer or "Nordlys")
    mode = _xml(profile.mode or "default")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.2">
  <FixtureType Manufacturer="{manufacturer}" Name="{name}" ShortName="{name}" LongName="{name}"
    Description="Nordlys profile" FixtureTypeID="{_xml(profile.key)}">
    <AttributeDefinitions>
      <Attributes>
{attribute_xml}
      </Attributes>
    </AttributeDefinitions>
    <Geometries><Geometry Name="Base"/></Geometries>
    <DMXModes>
      <DMXMode Name="{mode}" Geometry="Base">
        <DMXChannels>
{channel_xml}
        </DMXChannels>
      </DMXMode>
    </DMXModes>
  </FixtureType>
</GDTF>
"""


def _channel_xml(attribute: str, offset: int, kind: ChannelKind, profile: FixtureProfile) -> str:
    del profile
    if kind is ChannelKind.STROBE:
        body = """
              <ChannelFunction Name="Shutter" Attribute="Shutter1" DMXFrom="0/1">
                <ChannelSet Name="Closed" DMXFrom="0/1" PhysicalFrom="0" PhysicalTo="0"/>
                <ChannelSet Name="Strobe" DMXFrom="10/1" PhysicalFrom="1" PhysicalTo="20"/>
                <ChannelSet Name="Open" DMXFrom="250/1" PhysicalFrom="0" PhysicalTo="0"/>
              </ChannelFunction>"""
    else:
        body = (
            f'\n              <ChannelFunction Name="{attribute}" Attribute="{attribute}" '
            f'DMXFrom="0/1" PhysicalFrom="0" PhysicalTo="1"/>'
        )
    return (
        f'          <DMXChannel DMXBreak="1" Offset="{offset}" Geometry="Base">'
        f'\n            <LogicalChannel Attribute="{attribute}">{body}'
        f"\n            </LogicalChannel>\n          </DMXChannel>"
    )


def gdtf_filename(profile: FixtureProfile) -> str:
    """Archive name inside an MVR. Spaces are not used."""
    slug = profile.key.replace("/", "-").replace(":", "-")
    return f"{slug}.gdtf"


def _xml(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
