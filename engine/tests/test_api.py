"""WebSocket status and OSC carry the same timeline."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from websockets.asyncio.client import ClientConnection, connect

from nordlys_engine import __version__
from nordlys_engine.api.server import start_server
from nordlys_engine.audio.backend import ManualBackend
from nordlys_engine.audio.player import Player
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.library.synthetic import build_synthetic_analysis
from nordlys_engine.timeline.events import make_event
from nordlys_engine.timeline.osc import OscOutput, osc_message


def payload(event: dict[str, object]) -> dict[str, object]:
    data = event["data"]
    assert isinstance(data, dict)
    return {str(key): value for key, value in data.items()}


def test_osc_drop_in_and_beat_arguments() -> None:
    received: list[tuple[str, tuple[object, ...]]] = []
    dispatcher = Dispatcher()
    dispatcher.set_default_handler(
        lambda address, *args: received.append((str(address), tuple(args)))
    )
    server = ThreadingOSCUDPServer(("127.0.0.1", 0), dispatcher)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        output = OscOutput("127.0.0.1", port)
        beat = make_event(
            "beat",
            t_ms=1_500,
            plan_version=1,
            track_id="synthetic:grid",
            horizon_ms=8_000,
            data={"bpm": 120.0, "beat_in_bar": 4, "bar": 1, "phrase_bar": 1},
        )
        drop = make_event(
            "drop_in",
            t_ms=16_000,
            plan_version=1,
            track_id="synthetic:grid",
            horizon_ms=16_000,
            data={"bars": 8, "at_ms": 32_000, "confidence": 1.0},
        )
        assert osc_message(drop)[0] == "/timeline/drop_in"
        output.send(beat)
        output.send(drop)
        deadline = 0
        while len(received) < 2 and deadline < 100:
            import time

            time.sleep(0.02)
            deadline += 1
    finally:
        server.shutdown()
        thread.join(timeout=2)
    by_address = {address: args for address, args in received}
    assert by_address["/timeline/beat"] == (1500, 120.0, 4, 1, 1)
    assert by_address["/timeline/drop_in"] == (8, 32_000, 16_000, 1.0)


def test_websocket_status_snapshot_and_play(tmp_path: Path) -> None:
    analysis = build_synthetic_analysis(bars=8, drop_bar=5, phrase_bars=4)
    asyncio.run(_websocket_status(tmp_path, analysis.track_id))


async def _websocket_status(tmp_path: Path, track_id: str) -> None:
    analysis = build_synthetic_analysis(bars=8, drop_bar=5, phrase_bars=4)
    assert analysis.track_id == track_id
    store = LibraryStore(tmp_path / "library.sqlite")
    store.save_analysis(analysis)
    player = Player(store, ManualBackend(), horizon_bars=4)
    player.load(analysis)
    server = await start_server(player, tick_s=None, osc=None)
    try:
        async with connect(f"ws://127.0.0.1:{server.port}") as websocket:
            status = json.loads(await websocket.recv())
            assert status["type"] == "status"
            assert status["schema"] == "timeline/0.1"
            assert status["data"]["engine"] == "nordlys-engine"
            assert status["data"]["version"] == __version__
            assert status["data"]["ready"] is True
            assert status["data"]["transport"] == "stopped"
            assert status["data"]["backend"] == "manual"

            snapshot = player.snapshot()
            messages = [json.loads(await websocket.recv()) for _ in snapshot]
            beats = [event for event in messages if event["type"] == "beat"]
            assert beats[0]["t_ms"] == 0
            assert payload(beats[0])["beat_in_bar"] == 1
            assert any(event["type"] == "drop_in" for event in messages)
            assert any(
                event["type"] == "energy" and payload(event)["now"] == 0.2 for event in messages
            )

            await websocket.send(json.dumps({"command": "play"}))
            playing = await _until(websocket, "state", "playing")
            assert payload(playing)["transport"] == "playing"

            await websocket.send(json.dumps({"command": "seek", "position_ms": 1000}))
            sought = await _until_position(websocket, 1000)
            assert payload(sought)["position_ms"] == 1000

            await websocket.send(json.dumps({"command": "nope"}))
            error = await _next_type(websocket, "error")
            assert "unknown command" in str(payload(error)["message"])
    finally:
        await server.close()
        player.close()
        store.close()


async def _until(websocket: ClientConnection, event_type: str, transport: str) -> dict[str, object]:
    for _ in range(400):
        event = await _recv(websocket)
        data = event["data"]
        if (
            event["type"] == event_type
            and isinstance(data, dict)
            and data.get("transport") == transport
        ):
            return event
    raise AssertionError(transport)


async def _until_position(websocket: ClientConnection, position_ms: int) -> dict[str, object]:
    for _ in range(400):
        event = await _recv(websocket)
        data = event["data"]
        if (
            event["type"] == "state"
            and isinstance(data, dict)
            and data.get("position_ms") == position_ms
        ):
            return event
    raise AssertionError(position_ms)


async def _next_type(websocket: ClientConnection, event_type: str) -> dict[str, object]:
    for _ in range(400):
        event = await _recv(websocket)
        if event["type"] == event_type:
            return event
    raise AssertionError(event_type)


async def _recv(websocket: ClientConnection) -> dict[str, object]:
    raw = await websocket.recv()
    parsed = json.loads(raw)
    assert isinstance(parsed, dict)
    return {str(key): value for key, value in parsed.items()}
