"""Software-path latency stays inside the Phase 2 measurement budget.

The numbers recorded in docs/LATENS.md come from ``latency_probe``. These
tests only guard against a busy loop or a multi-millisecond bus.
"""

from __future__ import annotations

from nordlys_engine.audio.latency_probe import (
    measure_bus,
    measure_miniaudio_null,
    measure_null_backend,
    measure_sounddevice,
    measure_websocket,
)


def test_bus_publish_is_well_under_10ms() -> None:
    result = measure_bus()
    assert result.mean_us is not None
    assert result.mean_us < 10_000


def test_null_backend_block_tracks_the_requested_period() -> None:
    result = measure_null_backend(block_ms=10, seconds=0.3)
    assert result.available
    assert result.frames == 480
    assert result.callbacks is not None
    # 0.3 s at 10 ms is about 30 callbacks. A scheduler can bunch them
    # (macOS median was about 1 ms while p95 stayed tens of ms) and then
    # catch up. A tight busy loop would be thousands of callbacks.
    assert 5 <= result.callbacks <= 400


def test_websocket_hop_is_under_30ms() -> None:
    result = measure_websocket()
    assert result.available
    assert result.median_ms is not None
    assert result.median_ms < 30.0


def test_optional_backends_report_a_result() -> None:
    miniaudio = measure_miniaudio_null(buffer_ms=10, seconds=0.3)
    sounddevice = measure_sounddevice()
    assert miniaudio.name == "miniaudio-null"
    assert sounddevice.name == "sounddevice"
    if miniaudio.available:
        assert miniaudio.frames == 480
        assert miniaudio.median_ms is not None
        assert 5.0 < miniaudio.median_ms < 30.0
