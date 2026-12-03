"""Measure the clocks Phase 2 can actually time.

Hardware round-trip needs a sound card and a loopback, which this probe
does not invent. It reports:

* null-backend callback spacing (always)
* in-process bus publish time (always)
* miniaudio's own NULL device, when the extra is installed
* sounddevice's reported latency, when that library and a device open

Run ``python -m nordlys_engine.audio.latency_probe``.
"""

from __future__ import annotations

import argparse
import array
import importlib.util
import json
import statistics
import time
from dataclasses import asdict, dataclass

from nordlys_engine.audio.backend import NullBackend
from nordlys_engine.timeline.bus import EventBus
from nordlys_engine.timeline.events import make_event


@dataclass(frozen=True)
class ProbeResult:
    """One measurement. Times are milliseconds. Missing values stay ``None``."""

    name: str
    available: bool
    note: str
    callbacks: int | None = None
    frames: int | None = None
    requested_ms: float | None = None
    median_ms: float | None = None
    p95_ms: float | None = None
    max_ms: float | None = None
    reported_latency_ms: float | None = None
    mean_us: float | None = None


def measure_null_backend(*, block_ms: int = 10, seconds: float = 0.4) -> ProbeResult:
    """Space callbacks with the pure-Python null backend."""
    stamps: list[float] = []
    frames_seen: list[int] = []

    def callback(frames: int) -> array.array[float]:
        stamps.append(time.perf_counter())
        frames_seen.append(frames)
        return array.array("f", [0.0] * (frames * 2))

    backend = NullBackend(48_000, block_ms=block_ms)
    backend.start(callback)
    time.sleep(seconds)
    backend.stop()
    return _intervals(
        "null-backend",
        requested_ms=float(block_ms),
        stamps=stamps,
        frames=frames_seen[0] if frames_seen else None,
        reported_ms=backend.reported_latency_ms(),
        note="Pure Python sleeper. CI uses this output. Not a hardware round-trip.",
    )


def measure_bus(*, iterations: int = 2_000) -> ProbeResult:
    """Mean time to publish one event to a single in-process subscriber."""
    bus = EventBus()
    seen: list[object] = []
    bus.subscribe(seen.append)
    event = make_event(
        "beat",
        t_ms=0,
        plan_version=1,
        track_id="synthetic:probe",
        horizon_ms=32_000,
        data={"bpm": 120.0, "beat_in_bar": 1, "bar": 1, "phrase_bar": 1},
    )
    start = time.perf_counter()
    for _ in range(iterations):
        bus.publish(event)
    elapsed_us = (time.perf_counter() - start) * 1_000_000 / iterations
    return ProbeResult(
        name="event-bus",
        available=True,
        note="In-process publish to one subscriber. Not audio-to-light.",
        mean_us=elapsed_us,
    )


def measure_miniaudio_null(*, buffer_ms: int = 10, seconds: float = 0.4) -> ProbeResult:
    """Callback spacing on miniaudio's NULL backend, which is clocked."""
    if importlib.util.find_spec("miniaudio") is None:
        return ProbeResult("miniaudio-null", False, "miniaudio is not installed")
    from nordlys_engine.platform.miniaudio_output import MiniaudioBackend

    stamps: list[float] = []
    frames_seen: list[int] = []

    def callback(frames: int) -> array.array[float]:
        stamps.append(time.perf_counter())
        frames_seen.append(frames)
        return array.array("f", [0.0] * (frames * 2))

    backend = MiniaudioBackend(48_000, buffer_ms=buffer_ms, null_device=True)
    try:
        backend.start(callback)
        time.sleep(seconds)
    except Exception as exc:
        return ProbeResult("miniaudio-null", False, f"{type(exc).__name__}: {exc}")
    finally:
        backend.stop()
    return _intervals(
        "miniaudio-null",
        requested_ms=float(buffer_ms),
        stamps=stamps,
        frames=frames_seen[0] if frames_seen else None,
        reported_ms=backend.reported_latency_ms(),
        note=(
            "miniaudio Backend.NULL at 48 kHz stereo float32. "
            "The period is the software output latency of this device, not a speaker measurement."
        ),
    )


def measure_websocket() -> ProbeResult:
    """Localhost delay from an in-process publish to a WebSocket client read."""
    try:
        elapsed_ms = _websocket_once()
    except Exception as exc:
        return ProbeResult("websocket", False, f"{type(exc).__name__}: {exc}")
    return ProbeResult(
        name="websocket",
        available=True,
        note="One localhost hop from EventBus.publish to the client recv. Not DMX.",
        median_ms=elapsed_ms,
        reported_latency_ms=elapsed_ms,
    )


def measure_sounddevice() -> ProbeResult:
    """Ask sounddevice for a low-latency stream. Record the failure when it cannot open."""
    if importlib.util.find_spec("sounddevice") is None:
        return ProbeResult("sounddevice", False, "sounddevice is not installed")
    try:
        sounddevice = importlib.import_module("sounddevice")
    except Exception as exc:
        return ProbeResult("sounddevice", False, f"{type(exc).__name__}: {exc}")
    try:
        stream = sounddevice.OutputStream(
            samplerate=48_000,
            channels=2,
            dtype="float32",
            latency="low",
            blocksize=480,
            callback=lambda *args: None,
        )
        stream.start()
        reported = float(stream.latency) * 1000.0
        stream.stop()
        stream.close()
    except Exception as exc:
        return ProbeResult("sounddevice", False, f"{type(exc).__name__}: {exc}")
    return ProbeResult(
        name="sounddevice",
        available=True,
        note="PortAudio reported latency for latency='low' and blocksize 480. Not a loopback.",
        requested_ms=10.0,
        frames=480,
        reported_latency_ms=reported,
    )


def _intervals(
    name: str,
    *,
    requested_ms: float,
    stamps: list[float],
    frames: int | None,
    reported_ms: float,
    note: str,
) -> ProbeResult:
    if len(stamps) < 3:
        return ProbeResult(name, False, f"only {len(stamps)} callbacks", callbacks=len(stamps))
    deltas = [(stamps[index + 1] - stamps[index]) * 1000 for index in range(len(stamps) - 1)]
    body = deltas[1:] if len(deltas) > 4 else deltas
    ordered = sorted(body)
    p95_index = max(0, int(len(ordered) * 0.95) - 1)
    return ProbeResult(
        name=name,
        available=True,
        note=note,
        callbacks=len(stamps),
        frames=frames,
        requested_ms=requested_ms,
        median_ms=statistics.median(body),
        p95_ms=ordered[p95_index],
        max_ms=max(body),
        reported_latency_ms=reported_ms,
    )


def run_probe() -> list[ProbeResult]:
    """Run every probe that does not require a human."""
    return [
        measure_bus(),
        measure_null_backend(),
        measure_miniaudio_null(),
        measure_websocket(),
        measure_sounddevice(),
    ]


def _websocket_once() -> float:
    import asyncio
    import json

    from websockets.asyncio.client import connect

    from nordlys_engine.api.server import start_server
    from nordlys_engine.audio.backend import ManualBackend
    from nordlys_engine.audio.player import Player
    from nordlys_engine.library.store import LibraryStore
    from nordlys_engine.timeline.from_analysis import analysis_from_document

    async def run() -> float:
        import tempfile
        from pathlib import Path

        analysis = analysis_from_document(
            {
                "schema": "analysis/0.1",
                "analysis_version": "phase1-1",
                "content_sha256": "probe",
                "duration_s": 8.0,
                "sample_rate": 48_000,
                "channels": 2,
                "bpm": 120.0,
                "phrase_bars": 4,
                "beats_s": [0.0, 0.5, 1.0, 1.5, 2.0],
                "downbeats_s": [0.0, 2.0],
                "phrases": [{"start_s": 0.0, "end_s": 8.0, "bar_start": 1, "bars": 4}],
                "sections": [],
                "energy": {"times_s": [0.0, 2.0], "energy": [0.2, 0.4]},
            }
        )
        store = LibraryStore(Path(tempfile.mkdtemp()) / "library.sqlite")
        player = Player(store, ManualBackend(), horizon_bars=2)
        player.load(analysis)
        server = await start_server(player, tick_s=None)
        try:
            async with connect(f"ws://127.0.0.1:{server.port}") as websocket:
                await websocket.recv()
                for _ in player.snapshot():
                    await websocket.recv()
                event = make_event(
                    "state",
                    t_ms=1,
                    plan_version=1,
                    track_id=analysis.track_id,
                    horizon_ms=player.horizon_ms,
                    data={"transport": "playing", "position_ms": 1},
                )
                samples: list[float] = []
                for _ in range(21):
                    started = time.perf_counter()
                    player.bus.publish(event)
                    raw = await asyncio.wait_for(websocket.recv(), timeout=2)
                    samples.append((time.perf_counter() - started) * 1000)
                    if json.loads(raw)["type"] != "state":
                        raise RuntimeError("websocket probe received the wrong event")
                ordered = sorted(samples[1:])
                return ordered[len(ordered) // 2]
        finally:
            await server.close()
            player.close()
            store.close()

    return asyncio.run(run())


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure Nordlys Phase 2 clocks")
    parser.parse_args()
    print(json.dumps([asdict(item) for item in run_probe()], indent=2))


if __name__ == "__main__":
    main()
