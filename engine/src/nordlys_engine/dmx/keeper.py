"""DMX keeper process.

The engine sends frames here over localhost UDP. This process owns the
sACN or Art-Net socket, so a dead engine does not take the stream with it.
``--output null`` records frames and does not open a network sender.
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

from nordlys_engine.dmx.failsafe import (
    ALIVE_MS,
    FADE_MS,
    HOLD_MS,
    FailsafeKeeper,
    plan_from_json,
)
from nordlys_engine.dmx.output import TARGET_FRAME_HZ, DmxOutput, NullOutput
from nordlys_engine.platform.paths import user_data_dir
from nordlys_engine.platform.process import pid_exists, spawn_detached

MAGIC = b"NLK1"
TYPE_CONFIG = 1
TYPE_FRAME = 2
_HEADER = struct.Struct("<4sB")


def encode_config(payload: dict[str, object]) -> bytes:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return MAGIC + bytes([TYPE_CONFIG]) + struct.pack("<I", len(body)) + body


def encode_frame(universe: int, data: bytes) -> bytes:
    payload = bytes(data[:512])
    return MAGIC + bytes([TYPE_FRAME]) + struct.pack("<HH", universe, len(payload)) + payload


class KeeperClient:
    """UDP sender. A missing keeper does not raise into the show loop."""

    def __init__(self, port: int, host: str = "127.0.0.1") -> None:
        if port <= 0 or port > 65535:
            raise ValueError("keeper port is invalid")
        self.host = host
        self.port = port
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send_config(self, payload: dict[str, object]) -> None:
        self._send(encode_config(payload))

    def send_frame(self, universe: int, data: bytes) -> None:
        self._send(encode_frame(universe, data))

    def close(self) -> None:
        self._socket.close()

    def _send(self, packet: bytes) -> None:
        try:
            self._socket.sendto(packet, (self.host, self.port))
        except OSError:
            return


def main(argv: list[str] | None = None) -> None:
    """Run until the process is killed. Prints ``LISTENING <port>`` and flushes."""
    parser = argparse.ArgumentParser(prog="nordlys-dmx-keeper")
    parser.add_argument("--output", default="null", choices=("null", "sacn", "artnet"))
    parser.add_argument("--destination", default="127.0.0.1")
    parser.add_argument("--multicast", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--hold-ms", type=int, default=HOLD_MS)
    parser.add_argument("--fade-ms", type=int, default=FADE_MS)
    parser.add_argument("--alive-ms", type=int, default=ALIVE_MS)
    parser.add_argument("--hz", type=float, default=TARGET_FRAME_HZ)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--state", type=Path)
    args = parser.parse_args(argv)
    if args.hz <= 0:
        parser.error("--hz must be positive")
    try:
        _serve(args)
    except KeyboardInterrupt:
        return


def _serve(args: argparse.Namespace) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", args.port))
    sock.setblocking(False)
    port = int(sock.getsockname()[1])
    _write_state(args.state, port, args.output, args.destination)
    print(f"LISTENING {port}", flush=True)
    keeper = FailsafeKeeper(hold_ms=args.hold_ms, fade_ms=args.fade_ms, alive_ms=args.alive_ms)
    output = _open_output(args)
    record = args.record.open("w", encoding="utf-8") if args.record is not None else None
    period = 1.0 / args.hz
    next_tick = time.monotonic()
    try:
        while True:
            _drain(sock, keeper)
            now = time.monotonic()
            for frame in keeper.frames_at(now):
                output.send_frame(frame.universe, frame.data)
                if record is not None:
                    record.write(_record_line(frame.phase, frame.universe, frame.data))
                    record.flush()
            next_tick += period
            delay = next_tick - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            elif next_tick < time.monotonic() - period:
                next_tick = time.monotonic()
    finally:
        if record is not None:
            record.close()
        output.close()
        sock.close()


def _drain(sock: socket.socket, keeper: FailsafeKeeper) -> None:
    while True:
        try:
            packet, _addr = sock.recvfrom(65535)
        except BlockingIOError:
            return
        _apply(packet, keeper)


def _apply(packet: bytes, keeper: FailsafeKeeper) -> None:
    if len(packet) < _HEADER.size or packet[:4] != MAGIC:
        return
    kind = packet[4]
    body = packet[5:]
    now = time.monotonic()
    if kind == TYPE_CONFIG and len(body) >= 4:
        length = struct.unpack_from("<I", body)[0]
        raw = body[4 : 4 + length]
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            return
        if isinstance(payload, dict):
            try:
                keeper.set_plan(plan_from_json(payload))
            except (ValueError, json.JSONDecodeError):
                return
        return
    if kind == TYPE_FRAME and len(body) >= 4:
        universe, length = struct.unpack_from("<HH", body)
        data = body[4 : 4 + length]
        if len(data) == length:
            keeper.note_frame(universe, data, now)


def _record_line(phase: str, universe: int, data: bytes) -> str:
    return (
        json.dumps(
            {"phase": phase, "universe": universe, "data": data.hex()},
            separators=(",", ":"),
        )
        + "\n"
    )


def _open_output(args: argparse.Namespace) -> DmxOutput:
    if args.output == "null":
        return NullOutput()
    if args.output == "sacn":
        from nordlys_engine.dmx.sacn_output import SacnOutput

        return SacnOutput(args.destination, multicast=args.multicast)
    if args.output == "artnet":
        from nordlys_engine.dmx.artnet_output import ArtNetOutput

        return ArtNetOutput(args.destination)
    raise ValueError(f"unknown keeper output {args.output}")


def _write_state(path: Path | None, port: int, output: str = "null", destination: str = "") -> None:
    target = path if path is not None else user_data_dir() / "dmx-keeper.json"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {"pid": _pid(), "port": port, "output": output, "destination": destination},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    except OSError:
        return


def _pid() -> int:
    import os

    return os.getpid()


def ensure_keeper(
    *,
    output: str,
    destination: str,
    multicast: bool = False,
    state_path: Path | None = None,
) -> KeeperClient:
    """Return a client for a keeper that owns ``output``. Start one if needed.

    The keeper is in its own session, so it keeps sending after this process dies.
    """
    path = state_path if state_path is not None else user_data_dir() / "dmx-keeper.json"
    existing = load_state(path)
    if (
        existing is not None
        and pid_exists(existing[0])
        and existing[2] == output
        and existing[3] == destination
    ):
        return KeeperClient(existing[1])
    if existing is not None and pid_exists(existing[0]):
        _stop_pid(existing[0])
    command = [
        sys.executable,
        "-m",
        "nordlys_engine.dmx.keeper",
        "--output",
        output,
        "--destination",
        destination,
        "--state",
        str(path),
    ]
    if multicast:
        command.append("--multicast")
    process = spawn_detached(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    line = ""
    if process.stdout is not None:
        line = process.stdout.readline()
    if not line.startswith("LISTENING "):
        raise RuntimeError("dmx keeper did not start")
    port = int(line.split()[1])
    return KeeperClient(port)


def _stop_pid(pid: int) -> None:
    import os
    import signal

    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return


def load_state(path: Path) -> tuple[int, int, str, str] | None:
    """``(pid, port)`` from a keeper state file, or None when it is unreadable."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None
    if not isinstance(payload, dict):
        return None
    pid = payload.get("pid")
    port = payload.get("port")
    output = payload.get("output")
    destination = payload.get("destination")
    if isinstance(pid, bool) or isinstance(port, bool):
        return None
    if not isinstance(pid, int) or not isinstance(port, int):
        return None
    if not isinstance(output, str) or not isinstance(destination, str):
        return None
    return pid, port, output, destination


if __name__ == "__main__":
    main(sys.argv[1:])
