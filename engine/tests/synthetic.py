"""Synthetic audio for the analysis tests. No recorded music."""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class DropFixture:
    """Times used to build :func:`synth_buildup_drop`."""

    drop_s: float
    buildup: tuple[float, float]
    breakdown: tuple[float, float]
    bpm: float


def synth_clicks(
    sample_rate: int,
    bpm: float,
    seconds: float,
    *,
    accent_every: int = 0,
    accent_gain: float = 4.0,
) -> tuple[np.ndarray, list[float]]:
    """Clicks on a grid. Accented clicks are louder so a 4/4 phase can be found."""
    total = int(sample_rate * seconds)
    audio = np.zeros(total, dtype=np.float64)
    period = 60.0 / bpm
    click_n = int(0.04 * sample_rate)
    click = np.hanning(click_n)
    times: list[float] = []
    index = 0
    while True:
        time_s = index * period
        if time_s >= seconds - 0.05:
            break
        start = int(round(time_s * sample_rate))
        gain = accent_gain if accent_every and index % accent_every == 0 else 1.0
        end = min(total, start + click_n)
        audio[start:end] += gain * click[: end - start]
        times.append(time_s)
        index += 1
    return _normalize(audio), times


def synth_buildup_drop(sample_rate: int = 22050) -> tuple[np.ndarray, DropFixture]:
    """Groove, a quiet breakdown, a rising filter, then a bass jump.

    The drop is the low-end step at ``drop_s``. It is not labelled by a model.
    """
    seconds = 18.0
    total = int(sample_rate * seconds)
    audio = np.zeros(total, dtype=np.float64)
    rng = np.random.default_rng(1)
    beat = 0.5

    def add_kick(at: float, amplitude: float) -> None:
        start = int(at * sample_rate)
        length = int(0.12 * sample_rate)
        if start < 0 or start >= total:
            return
        length = min(length, total - start)
        times = np.arange(length) / sample_rate
        envelope = np.exp(-times * 28.0)
        audio[start : start + length] += amplitude * envelope * np.sin(2 * np.pi * 55.0 * times)

    def add_hat(at: float, amplitude: float) -> None:
        start = int(at * sample_rate)
        length = int(0.02 * sample_rate)
        if start < 0 or start >= total:
            return
        length = min(length, total - start)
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
        amplitude = 0.02 + 0.22 * position
        filtered[index] = amplitude * (noise[index] - low_state)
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
    fixture = DropFixture(drop_s=13.0, buildup=(9.0, 13.0), breakdown=(6.0, 9.0), bpm=120.0)
    return _normalize(audio), fixture


def synth_chord(
    sample_rate: int,
    root_hz: float,
    intervals: tuple[int, ...],
    seconds: float = 4.0,
    harmonics: int = 1,
) -> np.ndarray:
    """A sustained chord. ``harmonics`` includes the fundamental."""
    total = int(sample_rate * seconds)
    times = np.arange(total) / sample_rate
    audio = np.zeros(total, dtype=np.float64)
    for interval in intervals:
        frequency = root_hz * (2.0 ** (interval / 12.0))
        for harmonic in range(1, harmonics + 1):
            audio += (1.0 / harmonic) * np.sin(2.0 * np.pi * frequency * harmonic * times)
    return _normalize(audio)


def write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    """Write mono 16-bit PCM. Tests use this instead of committing audio."""
    clipped = np.clip(np.asarray(samples, dtype=np.float64), -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


def _normalize(audio: np.ndarray) -> np.ndarray:
    peak = float(np.max(np.abs(audio)))
    if peak <= 1e-12:
        return audio.astype(np.float32)
    return (0.9 * audio / peak).astype(np.float32)
