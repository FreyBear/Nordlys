"""Momentary buttons, MIDI and the web remote."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from pathlib import Path

from websockets.asyncio.client import ClientConnection, connect

from nordlys_engine.api.server import start_server
from nordlys_engine.audio.backend import ManualBackend
from nordlys_engine.audio.player import Player
from nordlys_engine.control.commands import COMMANDS, ControlCommand
from nordlys_engine.control.midi_map import commands_from_message
from nordlys_engine.control.remote import page_html, start_remote
from nordlys_engine.director.show import Show
from nordlys_engine.dmx.output import PreviewOutput
from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.model import PatchedFixture, Role
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.platform.midi import input_names


def test_twelve_commands_and_momentary_buttons_expire() -> None:
    assert len(COMMANDS) == 12
    show = _show()
    now = 10.0
    for name in ("black", "punch", "blitz"):
        error = show.apply_command(ControlCommand(name, active=True, hold_ms=80), "ui", now)
        assert error is None
        assert getattr(show.control, name)
    show.control.expire(now + 0.08)
    assert not show.control.black
    assert not show.control.punch
    assert not show.control.blitz
    show.apply_command(ControlCommand("hold", active=True), "ui", now)
    show.control.release_owner("ui", now)
    assert show.control.hold
    show.apply_command(ControlCommand("black", active=True, hold_ms=800), "ui", now)
    show.release_owner("ui", now + 0.1)
    assert not show.control.black
    assert show.control.hold


def test_smoke_has_a_duration_and_a_cooldown() -> None:
    show = _show(smoke=True)
    assert show.apply_command(ControlCommand("smoke"), "ui", 0.0) is None
    assert show.control.smoke_active(1.0)
    assert not show.control.smoke_active(5.0)
    assert show.apply_command(ControlCommand("smoke"), "ui", 6.0) == "smoke is cooling down"
    assert show.apply_command(ControlCommand("smoke"), "ui", 30.0) is None


def test_build_release_hits_then_stops() -> None:
    show = _show()
    show.apply_command(ControlCommand("buildup", active=True, hold_ms=500), "ui", 0.0)
    show.render(0, now=0.0)
    assert show.last.scene_id == "build_ramp"
    show.apply_command(ControlCommand("buildup", active=False), "ui", 0.2)
    show.render(1_000, now=0.2)
    assert show.last.reason == "button_hit"
    show.render(4_000, now=3.0)
    assert show.last.reason != "button_hit"


def test_midi_notes_are_momentary_and_faders_are_levels() -> None:
    import mido

    punch_on = commands_from_message(mido.Message("note_on", note=37, velocity=100))
    punch_off = commands_from_message(mido.Message("note_off", note=37, velocity=0))
    assert punch_on[0].name == "punch" and punch_on[0].active is True
    assert punch_off[0].active is False
    master = commands_from_message(mido.Message("control_change", control=1, value=127))
    assert master[0].name == "master" and master[0].value == 1
    limit = commands_from_message(mido.Message("control_change", control=3, value=10))
    assert limit[0].value == 3
    assert isinstance(input_names(), list)


def test_lost_websocket_releases_black_punch_and_blitz(tmp_path: Path) -> None:
    asyncio.run(_lost_socket(tmp_path))


def test_remote_requires_a_pin_and_lists_every_control() -> None:
    html = page_html()
    for name in COMMANDS:
        assert f'data-command="{name}"' in html or name in {"master", "energy"}
    assert 'id="master"' in html and 'id="energy"' in html
    asyncio.run(_remote_pin())


async def _lost_socket(tmp_path: Path) -> None:
    store = LibraryStore(tmp_path / "library.sqlite")
    player = Player(store, ManualBackend())
    show = _show()
    server = await start_server(player, show=show, tick_s=None, frame_hz=1)
    try:
        async with connect(f"ws://127.0.0.1:{server.port}") as websocket:
            await websocket.send(
                json.dumps({"command": "control", "name": "punch", "active": True, "hold_ms": 800})
            )
            await websocket.send(
                json.dumps({"command": "control", "name": "blitz", "active": True, "hold_ms": 800})
            )
            await websocket.send(
                json.dumps({"command": "control", "name": "black", "active": True, "hold_ms": 800})
            )
            await _read_until(
                websocket,
                lambda: show.control.punch and show.control.blitz and show.control.black,
            )
        await asyncio.sleep(0.05)
        assert not show.control.punch
        assert not show.control.blitz
        assert not show.control.black
    finally:
        await server.close()
        show.close()
        player.close()
        store.close()


async def _read_until(websocket: ClientConnection, ready: Callable[[], bool]) -> None:
    for _ in range(12):
        await websocket.recv()
        if ready():
            return
    raise AssertionError("control state was not applied")


async def _remote_pin() -> None:
    show = _show()
    remote = await start_remote(show, host="127.0.0.1", port=0, pin="4242")
    try:
        async with connect(f"ws://127.0.0.1:{remote.port}/ws") as websocket:
            await websocket.send(json.dumps({"command": "auth", "pin": "nope"}))
            rejected = json.loads(await websocket.recv())
            assert rejected["type"] == "error"
        async with connect(f"ws://127.0.0.1:{remote.port}/ws") as websocket:
            await websocket.send(json.dumps({"command": "auth", "pin": "4242"}))
            allowed = json.loads(await websocket.recv())
            assert allowed["data"]["ok"] is True
            await websocket.recv()
            await websocket.send(
                json.dumps({"command": "control", "name": "punch", "active": True, "hold_ms": 400})
            )
            state = json.loads(await websocket.recv())
            assert state["data"]["punch"] is True
    finally:
        await remote.close()
        show.close()


def _show(smoke: bool = False) -> Show:
    fixtures = [PatchedFixture(1, "nordlys/head", "7ch", 1, 1, Role.EFFECT)]
    if smoke:
        fixtures.append(
            PatchedFixture(2, "nordlys/smoke", "1ch", 1, 40, Role.EFFECT, label="Smoke")
        )
    return Show(library_with_builtins(), fixtures, PreviewOutput())
