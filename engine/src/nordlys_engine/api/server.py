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
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from nordlys_engine import __version__
from nordlys_engine.api.session_log import SessionLogger
from nordlys_engine.audio.player import Player, PlayerError
from nordlys_engine.control.commands import parse_control
from nordlys_engine.director.show import Show
from nordlys_engine.dmx.output import TARGET_FRAME_HZ, PreviewFrame
from nordlys_engine.fixtures.session import RigSession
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
    _frames: asyncio.Task[None] | None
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
        if self._frames is not None:
            self._frames.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._frames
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
    show: Show | None = None,
    frame_hz: float | None = None,
    rig: RigSession | None = None,
    session_log: SessionLogger | None = None,
) -> RunningServer:
    """Bind a WebSocket server. ``port`` 0 asks the OS for a free port."""
    if host != LOCALHOST:
        raise ValueError("engine API listens on 127.0.0.1 only")

    def forward(event: Event) -> None:
        if osc is not None:
            osc.send(event)
        if session_log is not None:
            session_log.on_timeline_event(event)

    unsubscribe = player.bus.subscribe(forward)
    ready = asyncio.Event()
    holder: dict[str, Server] = {}

    async def run() -> None:
        async with serve(_handler(player, show, rig, session_log), host, port) as server:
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
    frames: asyncio.Task[None] | None = None
    if show is not None:
        rate = TARGET_FRAME_HZ if frame_hz is None else frame_hz
        if rate <= 0:
            raise ValueError("frame_hz must be positive")
        frames = asyncio.create_task(
            _show_frames(show, player, 1 / rate, session_log), name="nordlys-dmx-frame"
        )
    return RunningServer(
        host=host,
        port=bound_port,
        _server=server,
        _task=task,
        _tick=tick,
        _frames=frames,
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


def _handler(
    player: Player,
    show: Show | None,
    rig: RigSession | None = None,
    session_log: SessionLogger | None = None,
) -> Callable[[ServerConnection], Awaitable[None]]:
    async def handler(websocket: ServerConnection) -> None:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Event] = asyncio.Queue()
        owner = f"ws-{id(websocket)}"

        def on_event(event: Event) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        def on_preview(frame: PreviewFrame) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, _preview_event(frame))

        def on_rig(message: dict[str, object]) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, message)

        unsubscribe = player.bus.subscribe(on_event)
        preview_off: Callable[[], None] | None = None
        if show is not None:
            preview_off = show.preview.subscribe(on_preview)
        rig_off: Callable[[], None] | None = None
        if rig is not None:
            rig_off = rig.subscribe(on_rig)
        sender: asyncio.Task[None] | None = None
        try:
            await websocket.send(_dumps(status_event(player)))
            for event in player.snapshot():
                await websocket.send(_dumps(event))
            if show is not None:
                await websocket.send(_dumps(_control_event(player, show)))
            if rig is not None:
                await websocket.send(_dumps(rig.snapshot()))
            sender = asyncio.create_task(_send_queued(websocket, queue))
            async for raw in websocket:
                text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                await _command(websocket, player, show, rig, session_log, owner, text)
        except ConnectionClosed:
            logger.debug("websocket client disconnected")
        finally:
            unsubscribe()
            if preview_off is not None:
                preview_off()
            if rig_off is not None:
                rig_off()
            if show is not None:
                show.release_owner(owner)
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


async def _command(
    websocket: ServerConnection,
    player: Player,
    show: Show | None,
    rig: RigSession | None,
    session_log: SessionLogger | None,
    owner: str,
    text: str,
) -> None:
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
            if session_log is not None:
                session_log.log_action(position, "SEEK", f"to `{position}` ms")
        elif command == "load":
            track_id = message.get("track_id")
            if not isinstance(track_id, str) or not track_id:
                raise PlayerError("track_id must be a string")
            player.load_track(track_id)
        elif command == "go_next":
            player.go_to_next_now()
            if session_log is not None:
                session_log.log_action(player.position_ms, "GO_NEXT", "requested next track")
        elif command == "mark":
            note = message.get("note")
            if note is not None and not isinstance(note, str):
                raise PlayerError("note must be a string")
            clean_note = (note or "").strip()
            mark_num = 0
            if session_log is not None:
                mark_num = session_log.mark(
                    player.position_ms,
                    clean_note,
                    transport=player.transport,
                    track_id=player.track_id,
                    music=show.director.music if show is not None else None,
                    decision=show.last if show is not None else None,
                    strobe_hz=show.safety.max_strobe_hz if show is not None else 10.0,
                )
            await websocket.send(
                _dumps(
                    make_event(
                        "mark",
                        t_ms=player.position_ms,
                        plan_version=player.plan_version,
                        track_id=player.track_id,
                        horizon_ms=0,
                        data={"number": mark_num, "note": clean_note},
                    )
                )
            )
        elif command == "level":
            level = message.get("level")
            if not isinstance(level, str):
                raise PlayerError("level must be a string")
            direction = message.get("direction")
            genre = message.get("genre")
            track_id = message.get("track_id")
            if direction is not None and not isinstance(direction, str):
                raise PlayerError("direction must be a string")
            if genre is not None and not isinstance(genre, str):
                raise PlayerError("genre must be a string")
            if track_id is not None and not isinstance(track_id, str):
                raise PlayerError("track_id must be a string")
            player.set_level(
                level,
                direction=direction if isinstance(direction, str) else None,
                genre=genre if isinstance(genre, str) else None,
                track_id=track_id if isinstance(track_id, str) else None,
            )
            if session_log is not None:
                session_log.log_action(player.position_ms, "LEVEL", f"selector `{level}`")
        elif command == "control":
            if show is None:
                raise PlayerError("no show is running")
            try:
                control = parse_control(message)
            except ValueError as exc:
                raise PlayerError(str(exc)) from exc
            try:
                error = show.apply_command(control, owner, position_ms=player.position_ms)
            except ValueError as exc:
                raise PlayerError(str(exc)) from exc
            show.render(player.position_ms)
            if session_log is not None and error is None:
                detail = (
                    f"active={control.active}"
                    if control.active is not None
                    else f"value={control.value}"
                    if control.value is not None
                    else f"preset={control.preset}"
                    if control.preset is not None
                    else "triggered"
                )
                session_log.log_control(
                    player.position_ms, control.name, detail, active=control.active
                )
            if error is not None:
                raise PlayerError(error)
            await websocket.send(_dumps(_control_event(player, show)))
        elif isinstance(command, str) and command.startswith("rig_"):
            if rig is None:
                raise PlayerError("no rig")
            try:
                extra = rig.apply(message)
            except (ValueError, OSError, KeyError) as exc:
                raise PlayerError(str(exc)) from exc
            if show is not None and command != "rig_export":
                show.replace_patch(rig.patched())
            if session_log is not None:
                session_log.log_action(player.position_ms, "RIG", f"`{command}`")
            if extra is not None:
                await websocket.send(_dumps(extra))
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


async def _show_frames(
    show: Show,
    player: Player,
    frame_s: float,
    session_log: SessionLogger | None = None,
) -> None:
    while True:
        await asyncio.sleep(frame_s)
        pos = player.position_ms
        show.render(pos)
        if session_log is not None:
            session_log.on_scene(pos, show.last)


def _preview_event(frame: PreviewFrame) -> Event:
    return {
        "schema": "preview/0.1",
        "type": "dmx",
        "t_ms": frame.t_ms,
        "universe": frame.universe,
        "scene": frame.scene,
        "data": list(frame.data),
    }


def _control_event(player: Player, show: Show) -> Event:
    return {
        "schema": "control/0.1",
        "type": "state",
        "t_ms": player.position_ms,
        "data": show.control.snapshot(time.monotonic()),
    }
