"""Localhost WebSocket API.

Clients receive a ``status`` event, then a snapshot of the current window,
then live bus events. Commands are JSON objects: ``play``, ``pause``,
``seek`` (``position_ms``) and ``load`` (``track_id``).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from nordlys_engine import __version__
from nordlys_engine.audio.player import Player, PlayerError
from nordlys_engine.timeline.events import Event, make_event
from nordlys_engine.timeline.from_analysis import AnalysisNotFoundError
from nordlys_engine.timeline.osc import OscOutput

logger = logging.getLogger(__name__)

LOCALHOST = "127.0.0.1"


@dataclass
class RunningServer:
    """A server bound on localhost. ``close`` stops the accept loop and the clock tick."""

    host: str
    port: int
    _server: Server
    _task: asyncio.Task[None]
    _tick: asyncio.Task[None] | None
    _unsubscribe: object

    async def close(self) -> None:
        unsubscribe = self._unsubscribe
        if callable(unsubscribe):
            unsubscribe()
        self._server.close()
        await self._server.wait_closed()
        if self._tick is not None:
            self._tick.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._tick
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task


async def start_server(
    player: Player,
    *,
    host: str = LOCALHOST,
    port: int = 0,
    osc: OscOutput | None = None,
    tick_s: float | None = 0.1,
) -> RunningServer:
    """Bind a WebSocket server. ``port`` 0 asks the OS for a free port."""
    if host != LOCALHOST:
        raise ValueError("engine API listens on 127.0.0.1 only")

    def forward(event: Event) -> None:
        if osc is not None:
            osc.send(event)

    unsubscribe = player.bus.subscribe(forward)
    ready = asyncio.Event()
    holder: dict[str, Server] = {}

    async def run() -> None:
        async with serve(_handler(player), host, port) as server:
            holder["server"] = server
            ready.set()
            await server.serve_forever()

    task = asyncio.create_task(run(), name="nordlys-websocket")
    try:
        await ready.wait()
    except asyncio.CancelledError:
        task.cancel()
        unsubscribe()
        raise
    server = holder["server"]
    sockets = server.sockets
    if not sockets:
        unsubscribe()
        server.close()
        raise RuntimeError("WebSocket server has no socket")
    bound_port = int(sockets[0].getsockname()[1])
    tick: asyncio.Task[None] | None = None
    if tick_s is not None:
        tick = asyncio.create_task(_clock_ticks(player, tick_s), name="nordlys-clock-tick")
    return RunningServer(
        host=host,
        port=bound_port,
        _server=server,
        _task=task,
        _tick=tick,
        _unsubscribe=unsubscribe,
    )


def status_event(player: Player) -> Event:
    """Engine hello. This is the status the Phase 0 shell did not receive."""
    return make_event(
        "status",
        t_ms=player.position_ms,
        plan_version=player.plan_version,
        track_id=player.track_id,
        horizon_ms=player.horizon_ms,
        data={
            "engine": "nordlys-engine",
            "version": __version__,
            "transport": player.transport,
            "position_ms": player.position_ms,
            "ready": True,
            "duration_ms": player.duration_ms,
            "backend": player.backend_name,
            "sample_rate": player.sample_rate,
        },
    )


def _handler(player: Player) -> Callable[[ServerConnection], Awaitable[None]]:
    async def handler(websocket: ServerConnection) -> None:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Event] = asyncio.Queue()

        def on_event(event: Event) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        unsubscribe = player.bus.subscribe(on_event)
        sender: asyncio.Task[None] | None = None
        try:
            await websocket.send(_dumps(status_event(player)))
            for event in player.snapshot():
                await websocket.send(_dumps(event))
            sender = asyncio.create_task(_send_queued(websocket, queue))
            async for raw in websocket:
                text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                await _command(websocket, player, text)
        except ConnectionClosed:
            logger.debug("websocket client disconnected")
        finally:
            unsubscribe()
            if sender is not None:
                sender.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sender

    return handler


async def _send_queued(websocket: ServerConnection, queue: asyncio.Queue[Event]) -> None:
    try:
        while True:
            event = await queue.get()
            await websocket.send(_dumps(event))
    except ConnectionClosed:
        return


async def _command(websocket: ServerConnection, player: Player, text: str) -> None:
    try:
        message = json.loads(text)
    except json.JSONDecodeError:
        await websocket.send(_dumps(_error(player, "expected JSON")))
        return
    if not isinstance(message, dict) or not isinstance(message.get("command"), str):
        await websocket.send(_dumps(_error(player, "expected a command object")))
        return
    command = message["command"]
    try:
        if command == "play":
            player.play()
        elif command == "pause":
            player.pause()
        elif command == "seek":
            position = message.get("position_ms")
            if isinstance(position, bool) or not isinstance(position, int):
                raise PlayerError("position_ms must be an integer")
            player.seek(position)
        elif command == "load":
            track_id = message.get("track_id")
            if not isinstance(track_id, str) or not track_id:
                raise PlayerError("track_id must be a string")
            player.load_track(track_id)
        else:
            raise PlayerError(f"unknown command: {command}")
    except (PlayerError, AnalysisNotFoundError) as exc:
        await websocket.send(_dumps(_error(player, str(exc))))


def _error(player: Player, message: str) -> Event:
    return make_event(
        "error",
        t_ms=player.position_ms,
        plan_version=player.plan_version,
        track_id=player.track_id,
        horizon_ms=0,
        data={"message": message},
    )


def _dumps(event: Event) -> str:
    return json.dumps(event)


async def _clock_ticks(player: Player, tick_s: float) -> None:
    while True:
        await asyncio.sleep(tick_s)
        player.publish_clock()
