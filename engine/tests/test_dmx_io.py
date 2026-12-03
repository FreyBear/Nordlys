"""Loopback checks for sACN and Art-Net. Nothing here is addressed to a venue."""

from __future__ import annotations

import socket

import pytest

from nordlys_engine.dmx.artnet_output import ArtNetOutput
from nordlys_engine.dmx.output import NullOutput, PreviewOutput
from nordlys_engine.dmx.sacn_output import SacnOutput


def test_null_discards_and_preview_keeps_the_frame() -> None:
    sink = NullOutput()
    sink.send_frame(1, bytes([7]))
    sink.close()
    preview = PreviewOutput()
    seen: list[int] = []
    preview.subscribe(lambda frame: seen.append(frame.data[0]))
    preview.set_context(10, "steady_wash")
    preview.send_frame(1, bytes([9, 8]))
    assert preview.latest[1][0] == 9
    assert preview.scene == "steady_wash"
    assert seen == [9]
    preview.close()


def test_artnet_loopback_stays_on_localhost() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(2)
    port = int(sock.getsockname()[1])
    output = ArtNetOutput("127.0.0.1", port=port)
    try:
        output.send_frame(1, bytes([200]) + bytes(511))
        packet, address = sock.recvfrom(1024)
    finally:
        output.close()
        sock.close()
    assert address[0] == "127.0.0.1"
    assert packet.startswith(b"Art-Net\x00")
    assert packet[18] == 200


def test_sacn_loopback_stays_on_localhost() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("127.0.0.1", 5568))
    except OSError:
        sock.close()
        pytest.skip("UDP port 5568 is already in use")
    sock.settimeout(2)
    output = SacnOutput("127.0.0.1", multicast=False, bind_address="127.0.0.1")
    try:
        output.send_frame(1, bytes([180]) + bytes(511))
        packet, address = sock.recvfrom(2048)
    finally:
        output.close()
        sock.close()
    assert address[0] == "127.0.0.1"
    assert packet[-512] == 180
