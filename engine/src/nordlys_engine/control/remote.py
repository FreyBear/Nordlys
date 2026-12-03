"""Web remote for the twelve DJ controls.

The page and its WebSocket share one port. The engine API stays on
localhost; this server is off unless a PIN is set. The default bind is
``127.0.0.1``. A tablet needs ``--remote-host`` on the LAN.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from websockets.asyncio.server import Request, Response, Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from nordlys_engine.control.commands import COMMANDS, parse_control
from nordlys_engine.director.show import Show

logger = logging.getLogger(__name__)


@dataclass
class RunningRemote:
    """A remote bound on ``host:port``. ``close`` stops it."""

    host: str
    port: int
    _server: Server
    _task: asyncio.Task[None]

    async def close(self) -> None:
        self._server.close()
        await self._server.wait_closed()
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task


async def start_remote(show: Show, *, host: str, port: int, pin: str) -> RunningRemote:
    """Serve the remote page and a PIN-protected control socket."""
    if not pin:
        raise ValueError("the web remote needs a PIN")
    ready = asyncio.Event()
    holder: dict[str, Server] = {}

    async def run() -> None:
        async with serve(
            _handler(show, pin),
            host,
            port,
            process_request=_page_request,
        ) as server:
            holder["server"] = server
            ready.set()
            await server.serve_forever()

    task = asyncio.create_task(run(), name="nordlys-remote")
    await ready.wait()
    server = holder["server"]
    sockets = server.sockets
    if not sockets:
        server.close()
        raise RuntimeError("web remote has no socket")
    bound = sockets[0].getsockname()
    return RunningRemote(host=host, port=int(bound[1]), _server=server, _task=task)


def page_html() -> str:
    """The remote page. Every DJ command name appears as ``data-command``."""
    pads = "\n".join(
        (
            f'<button type="button" data-command="{name}" data-kind="{_kind(name)}">'
            f"{_label(name)}</button>"
        )
        for name in COMMANDS
        if name not in {"master", "energy", "color_preset"}
    )
    colors = "\n".join(
        (
            f'<button type="button" data-command="color_preset" data-preset="{preset}">'
            f"{preset}</button>"
        )
        for preset in ("birthday", "sponsor", "warm", "cool", "white", "theme")
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nordlys remote</title>
<style>
  :root {{ color-scheme: dark; font-family: sans-serif; }}
  body {{ margin: 0; background: #12141a; color: #f2f2f2; }}
  main {{ max-width: 40rem; margin: 0 auto; padding: 1rem; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; }}
  button, input {{ font: inherit; }}
  button {{
    padding: 0.8rem; border: 0; border-radius: 0.4rem;
    background: #2a3142; color: inherit;
  }}
  button[data-command="black"] {{ background: #5c1010; }}
  button.down {{ outline: 2px solid #f2f2f2; }}
  label {{ display: flex; flex-direction: column; gap: 0.25rem; margin: 0.5rem 0; }}
  #gate {{ display: flex; gap: 0.5rem; }}
  #show {{ display: none; }}
  .error {{ color: #ffb4a8; min-height: 1.2rem; }}
</style>
</head>
<body>
<main>
  <h1>Nordlys remote</h1>
  <form id="gate">
    <input id="pin" type="password" inputmode="numeric" autocomplete="off"
      aria-label="PIN" placeholder="PIN">
    <button type="submit">Unlock</button>
  </form>
  <p id="message" class="error" role="status"></p>
  <section id="show">
    <label>Master fade<input id="master" type="range" min="0" max="1" step="0.01" value="1"></label>
    <label>Energy<input id="energy" type="range" min="0" max="1" step="0.01" value="0.5"></label>
    <label>Strobe limit
      <select id="strobe">
        <option value="10">10 Hz</option>
        <option value="3">3 Hz sensitive</option>
      </select>
    </label>
    <div class="grid">
      {pads}
    </div>
    <div class="grid">
      {colors}
    </div>
  </section>
</main>
<script>
const message = document.getElementById("message");
const show = document.getElementById("show");
let socket = null;
const repeats = new Map();
function send(body) {{
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(body));
}}
function hold(name, active) {{
  const timer = repeats.get(name);
  if (timer) {{ clearInterval(timer); repeats.delete(name); }}
  send({{command: "control", name, active, hold_ms: active ? 800 : 0}});
  if (active) {{
    repeats.set(name, setInterval(() => send({{
      command: "control", name, active: true, hold_ms: 800
    }}), 250));
  }}
}}
document.getElementById("gate").addEventListener("submit", (event) => {{
  event.preventDefault();
  const pin = document.getElementById("pin").value;
  const url = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws";
  socket = new WebSocket(url);
  socket.onopen = () => send({{command: "auth", pin}});
  socket.onmessage = (event) => {{
    const body = JSON.parse(event.data);
    if (body.type === "auth" && body.data && body.data.ok) {{
      document.getElementById("gate").style.display = "none";
      show.style.display = "block";
      message.textContent = "";
    }} else if (body.type === "error") {{
      message.textContent = (body.data && body.data.message) || "Error";
    }}
  }};
  socket.onclose = () => {{
    for (const timer of repeats.values()) clearInterval(timer);
    repeats.clear();
    message.textContent = "Disconnected";
  }};
}});
for (const button of document.querySelectorAll("button[data-command]")) {{
  const name = button.dataset.command;
  const kind = button.dataset.kind;
  if (kind === "momentary") {{
    const down = (event) => {{
      event.preventDefault();
      button.classList.add("down");
      hold(name, true);
    }};
    const up = () => {{ button.classList.remove("down"); hold(name, false); }};
    button.addEventListener("pointerdown", down);
    button.addEventListener("pointerup", up);
    button.addEventListener("pointerleave", up);
    button.addEventListener("pointercancel", up);
  }} else if (name === "color_preset") {{
    button.addEventListener("click", () => send({{
      command: "control", name, preset: button.dataset.preset
    }}));
  }} else if (kind === "toggle") {{
    button.addEventListener("click", () => {{
      const on = !button.classList.contains("down");
      button.classList.toggle("down", on);
      send({{command: "control", name, active: on}});
    }});
  }} else {{
    button.addEventListener("click", () => send({{command: "control", name}}));
  }}
}}
for (const id of ["master", "energy"]) {{
  document.getElementById(id).addEventListener("input", (event) => {{
    send({{command: "control", name: id, value: Number(event.target.value)}});
  }});
}}
document.getElementById("strobe").addEventListener("change", (event) => {{
  send({{command: "control", name: "strobe_limit", value: Number(event.target.value)}});
}});
</script>
</body>
</html>
"""


def _kind(name: str) -> str:
    if name in {"black", "punch", "blitz", "buildup"}:
        return "momentary"
    if name in {"hold", "house_light"}:
        return "toggle"
    return "trigger"


def _label(name: str) -> str:
    labels = {
        "black": "Blackout",
        "punch": "Punch",
        "blitz": "Blitz",
        "energy": "Energy",
        "hold": "Hold",
        "next_scene": "Next scene",
        "buildup": "Build-up",
        "tap_tempo": "Tap tempo",
        "color_preset": "Color",
        "smoke": "Smoke",
        "house_light": "House light",
        "master": "Master fade",
    }
    return labels.get(name, name)


def _page_request(connection: ServerConnection, request: Request) -> Response | None:
    """Serve the page for ordinary GETs and let WebSocket upgrades through."""
    upgrade = request.headers.get("Upgrade", "")
    if upgrade.lower() == "websocket":
        return None
    if request.path in {"/", "/remote"}:
        return connection.respond(200, page_html())
    return connection.respond(404, "Not found")


def _handler(show: Show, pin: str) -> Callable[[ServerConnection], Awaitable[None]]:
    async def handler(websocket: ServerConnection) -> None:
        owner = f"remote-{id(websocket)}"
        authed = False
        try:
            async for raw in websocket:
                text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                try:
                    message = json.loads(text)
                except json.JSONDecodeError:
                    await websocket.send(_dump("error", {"message": "expected JSON"}))
                    continue
                if not isinstance(message, dict):
                    await websocket.send(_dump("error", {"message": "expected an object"}))
                    continue
                if not authed:
                    supplied = message.get("pin")
                    if (
                        message.get("command") == "auth"
                        and isinstance(supplied, str)
                        and _pin_matches(pin, supplied)
                    ):
                        authed = True
                        await websocket.send(_dump("auth", {"ok": True}))
                        await websocket.send(_dump("state", show.control.snapshot(_now())))
                    else:
                        await websocket.send(_dump("error", {"message": "PIN rejected"}))
                        return
                    continue
                if message.get("command") != "control":
                    await websocket.send(_dump("error", {"message": "expected a control command"}))
                    continue
                try:
                    command = parse_control(message)
                except ValueError as exc:
                    await websocket.send(_dump("error", {"message": str(exc)}))
                    continue
                error = show.apply_command(command, owner, _now(), show.position_ms)
                if error is not None:
                    await websocket.send(_dump("error", {"message": error}))
                    continue
                show.render(show.position_ms, _now())
                await websocket.send(_dump("state", show.control.snapshot(_now())))
        except ConnectionClosed:
            logger.debug("remote disconnected")
        finally:
            show.release_owner(owner, _now())

    return handler


def _pin_matches(expected: str, supplied: str) -> bool:
    left = hashlib.sha256(expected.encode("utf-8")).digest()
    right = hashlib.sha256(supplied.encode("utf-8")).digest()
    return hmac.compare_digest(left, right)


def _dump(kind: str, data: dict[str, object]) -> str:
    return json.dumps({"schema": "control/0.1", "type": kind, "data": data})


def _now() -> float:
    import time

    return time.monotonic()
