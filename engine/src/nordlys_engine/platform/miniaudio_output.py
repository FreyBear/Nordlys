"""miniaudio playback device.

Imported only when the optional ``audio`` extra is installed. The library
chooses the operating-system backend (WASAPI, Core Audio or ALSA). This
module does not branch on the OS. miniaudio is loaded with importlib so
type-checking does not require the extra.
"""

from __future__ import annotations

import array
import importlib
from collections.abc import Generator
from typing import Any

from nordlys_engine.audio.backend import OUTPUT_CHANNELS, AudioCallback, AudioOutputError


class MiniaudioBackend:
    """Callback output through miniaudio. ``buffer_ms`` is the requested period."""

    name = "miniaudio"

    def __init__(
        self,
        sample_rate: int = 48_000,
        *,
        buffer_ms: int = 10,
        null_device: bool = False,
    ) -> None:
        if sample_rate <= 0 or buffer_ms <= 0:
            raise ValueError("sample_rate and buffer_ms must be positive")
        self.sample_rate = sample_rate
        self.buffer_ms = buffer_ms
        self._null_device = null_device
        self._callback: AudioCallback | None = None
        self._device: object | None = None
        self._miniaudio: Any = None

    def reported_latency_ms(self) -> float:
        return float(self.buffer_ms)

    def start(self, callback: AudioCallback) -> None:
        self.stop()
        module = _load_miniaudio()
        self._callback = callback
        self._miniaudio = module
        device: object | None = None
        try:
            device = _open_device(module, self)
            stream = _generator(self)
            next(stream)
            start = getattr(device, "start", None)
            if not callable(start):
                raise AudioOutputError("miniaudio device has no start")
            start(stream)
        except AudioOutputError:
            self._callback = None
            _close_device(device)
            raise
        except Exception as exc:
            self._callback = None
            _close_device(device)
            raise AudioOutputError("failed to start miniaudio") from exc
        self._device = device

    def stop(self) -> None:
        device = self._device
        self._device = None
        self._callback = None
        if device is None:
            return
        stop = getattr(device, "stop", None)
        close = getattr(device, "close", None)
        if callable(stop):
            stop()
        if callable(close):
            close()


def _load_miniaudio() -> Any:
    try:
        return importlib.import_module("miniaudio")
    except ImportError as exc:
        raise AudioOutputError("miniaudio is not installed") from exc


def _open_device(module: Any, backend: MiniaudioBackend) -> object:
    sample_format = module.SampleFormat
    playback = module.PlaybackDevice
    backends = None
    if backend._null_device:
        backends = [module.Backend.NULL]
    device: object = playback(
        output_format=sample_format.FLOAT32,
        nchannels=OUTPUT_CHANNELS,
        sample_rate=backend.sample_rate,
        buffersize_msec=backend.buffer_ms,
        backends=backends,
        app_name="Nordlys",
    )
    return device


def _close_device(device: object | None) -> None:
    if device is None:
        return
    close = getattr(device, "close", None)
    if callable(close):
        close()


def _generator(backend: MiniaudioBackend) -> Generator[array.array[float], int, None]:
    required = yield array.array("f")
    while True:
        frames = int(required)
        callback = backend._callback
        if callback is None or frames <= 0:
            block = array.array("f", [0.0] * max(frames, 0) * OUTPUT_CHANNELS)
        else:
            block = callback(frames)
            expected = frames * OUTPUT_CHANNELS
            if len(block) != expected:
                fitted: array.array[float] = array.array("f", [0.0] * expected)
                copy = min(len(block), expected)
                if copy:
                    fitted[:copy] = block[:copy]
                block = fitted
        required = yield block
