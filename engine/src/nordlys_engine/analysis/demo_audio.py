"""Synthetic audio for the engine demo. Nothing here is a recording.

The shape matches the Phase 1 fixture: kicks, a quiet middle, a rising
noise burst, then a bass step. ``nordlys-analyze`` is what decides the
sections. This module only makes the samples.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


def write_demo_wav(path: Path, sample_rate: int = 22_050) -> None:
    """Write a mono PCM WAV the analysis pipeline can open without librosa."""
    samples = demo_buildup_drop(sample_rate)
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


def demo_buildup_drop(sample_rate: int = 22_050) -> np.ndarray:
    """Eighteen seconds: groove, breakdown, filter rise, bass jump at 13 s."""
    seconds = 18.0
    total = int(sample_rate * seconds)
    audio = np.zeros(total, dtype=np.float64)
    rng = np.random.default_rng(1)
    beat = 0.5

    def add_kick(at: float, amplitude: float) -> None:
        start = int(at * sample_rate)
        length = min(int(0.12 * sample_rate), total - start)
        if start < 0 or length <= 0:
            return
        times = np.arange(length) / sample_rate
        envelope = np.exp(-times * 28.0)
        audio[start : start + length] += amplitude * envelope * np.sin(2 * np.pi * 55.0 * times)

    def add_hat(at: float, amplitude: float) -> None:
        start = int(at * sample_rate)
        length = min(int(0.02 * sample_rate), total - start)
        if start < 0 or length <= 0:
            return
        envelope = np.linspace(1.0, 0.0, length)
        audio[start : start + length] += amplitude * rng.standard_normal(length) * envelope

    for index in range(12):
        add_kick(index * beat, 0.55)
        add_hat(index * beat + 0.25, 0.08)

    pad_start, pad_end = int(6.0 * sample_rate), int(9.0 * sample_rate)
    pad_times = np.arange(pad_end - pad_start) / sample_rate
    audio[pad_start:pad_end] += 0.03 * np.sin(2 * np.pi * 880.0 * pad_times)

    rise_start, rise_end = 9.0, 13.0
    rise_i0, rise_i1 = int(rise_start * sample_rate), int(rise_end * sample_rate)
    rise_n = rise_i1 - rise_i0
    noise = rng.standard_normal(rise_n)
    filtered = np.zeros(rise_n)
    low_state = 0.0
    for index in range(rise_n):
        position = index / rise_n
        coeff = 0.95 - 0.8 * position
        low_state = coeff * low_state + (1.0 - coeff) * noise[index]
        filtered[index] = (0.02 + 0.22 * position) * (noise[index] - low_state)
    audio[rise_i0:rise_i1] += filtered

    hat_time = rise_start
    interval = 0.45
    while hat_time < rise_end - 0.05:
        position = (hat_time - rise_start) / (rise_end - rise_start)
        add_hat(hat_time, 0.04 + 0.2 * position)
        hat_time += interval
        interval = max(0.08, interval * 0.9)

    for index in range(10):
        add_kick(13.0 + index * beat, 1.0)
        add_hat(13.0 + index * beat + 0.25, 0.15)
    drop_i = int(13.0 * sample_rate)
    drop_times = np.arange(total - drop_i) / sample_rate
    audio[drop_i:] += 0.35 * np.sin(2 * np.pi * 50.0 * drop_times)
    peak = float(np.max(np.abs(audio)))
    if peak <= 1e-12:
        return audio.astype(np.float32)
    return (0.9 * audio / peak).astype(np.float32)
