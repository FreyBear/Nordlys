"""Audio output adapters.

The master clock advances only when a backend asks for frames, so the
timeline stays on the same sample count as the audio. CI and headless
runs use :class:`NullBackend`. Tests step :class:`ManualBackend`.
"""

from __future__ import annotations

import array
import threading
import time
from collections.abc import Callable
from typing import Protocol

AudioCallback = Callable[[int], array.array[float]]
OUTPUT_CHANNELS = 2


class AudioOutputError(Exception):
    """The output device could not be opened or started."""


class AudioBackend(Protocol):
    """Render callback. ``start`` may raise :class:`AudioOutputError`."""

    name: str
    sample_rate: int

    def start(self, callback: AudioCallback) -> None:
        """Start calling ``callback(frames)`` with stereo float32 blocks."""

    def stop(self) -> None:
        """Stop calling the callback. Safe to call more than once."""

    def reported_latency_ms(self) -> float:
        """Buffer latency the backend can account for, in milliseconds."""


class NullBackend:
    """Clocked silence. One block is rendered, then the thread waits out the block."""

    name = "null"

    def __init__(self, sample_rate: int = 48_000, *, block_ms: int = 10) -> None:
        if sample_rate <= 0 or block_ms <= 0:
            raise ValueError("sample_rate and block_ms must be positive")
        self.sample_rate = sample_rate
        self.block_ms = block_ms
        self._callback: AudioCallback | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def reported_latency_ms(self) -> float:
        return float(self.block_ms)

    def start(self, callback: AudioCallback) -> None:
        self.stop()
        self._callback = callback
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="nordlys-audio", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._callback = None

    def _loop(self) -> None:
        frames = max(1, self.sample_rate * self.block_ms // 1000)
        period = frames / self.sample_rate
        next_tick = time.perf_counter()
        while not self._stop.is_set():
            next_tick += period
            callback = self._callback
            if callback is not None:
                callback(frames)
            delay = next_tick - time.perf_counter()
            if delay > 0 and self._stop.wait(delay):
                break


class ManualBackend:
    """Does not move until :meth:`pump` is called."""

    name = "manual"

    def __init__(self, sample_rate: int = 48_000) -> None:
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        self.sample_rate = sample_rate
        self._callback: AudioCallback | None = None

    def reported_latency_ms(self) -> float:
        return 0.0

    def start(self, callback: AudioCallback) -> None:
        self._callback = callback

    def stop(self) -> None:
        self._callback = None

    def pump(self, frames: int) -> None:
        if frames < 0:
            raise ValueError("frames must be >= 0")
        callback = self._callback
        if callback is not None and frames > 0:
            callback(frames)


def open_backend(kind: str, sample_rate: int = 48_000) -> AudioBackend:
    """Open ``null``, ``manual``, ``miniaudio`` or ``auto``.

    ``auto`` uses miniaudio when that extra is installed and otherwise
    the null backend. A device that fails later still falls back at play.
    """
    if kind == "null":
        return NullBackend(sample_rate)
    if kind == "manual":
        return ManualBackend(sample_rate)
    if kind == "miniaudio":
        from nordlys_engine.platform.miniaudio_output import MiniaudioBackend

        return MiniaudioBackend(sample_rate)
    if kind == "auto":
        try:
            from nordlys_engine.platform.miniaudio_output import MiniaudioBackend
        except ImportError:
            return NullBackend(sample_rate)
        return MiniaudioBackend(sample_rate)
    raise ValueError(f"unknown audio backend: {kind}")
