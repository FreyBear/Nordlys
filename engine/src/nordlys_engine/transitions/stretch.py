"""Tempo match.

Rubber Band runs through pedalboard when the optional ``mix`` extra is
installed (ADR-030). Pedalboard's ``stretch_factor`` is a playback rate:
``2`` halves the length and keeps the pitch. Without that extra, a
windowed overlap-add does the same job so CI can beatmatch with no
native library. Overlap-add is not Rubber Band's quality.
"""

from __future__ import annotations

import math

import numpy as np

from nordlys_engine.timeline.model import (
    Analysis,
    BeatMark,
    EnergyMark,
    PhraseMark,
    SectionMark,
)

# Incoming tempo may move this far toward the outgoing tempo. ADR-031.
MAX_STRETCH = 0.08


def playback_rate(
    source_bpm: float, target_bpm: float, *, max_deviation: float = MAX_STRETCH
) -> float:
    """Playback rate for the incoming track. ``1`` leaves its tempo alone.

    Half-time and double-time collapse to ``1`` when that is closer than
    stretching, and a ratio outside ``max_deviation`` is refused.
    """
    if source_bpm <= 0 or target_bpm <= 0 or max_deviation < 0:
        return 1.0
    rate = target_bpm / source_bpm
    candidates = [rate]
    if rate >= 1.5:
        candidates.append(rate / 2.0)
    if rate <= (2.0 / 3.0):
        candidates.append(rate * 2.0)
    best = min(candidates, key=lambda item: abs(math.log(item)))
    if abs(best - 1.0) > max_deviation:
        return 1.0
    return best


def stretch_stereo(stereo: np.ndarray, sample_rate: int, playback_rate_value: float) -> np.ndarray:
    """Return ``stereo`` at ``playback_rate_value``. Shape is ``(frames, channels)``."""
    audio = np.asarray(stereo, dtype=np.float32)
    if audio.ndim != 2 or audio.shape[1] < 1:
        raise ValueError("stereo audio must have shape (frames, channels)")
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if playback_rate_value <= 0:
        raise ValueError("playback rate must be positive")
    if abs(playback_rate_value - 1.0) < 1e-3 or audio.shape[0] == 0:
        return np.array(audio, dtype=np.float32, copy=True)
    native = _pedalboard_stretch(audio, sample_rate, playback_rate_value)
    if native is not None:
        return native
    length_factor = 1.0 / playback_rate_value
    channels = [_overlap_add(audio[:, index], length_factor) for index in range(audio.shape[1])]
    frames = max(channel.size for channel in channels)
    mixed = np.zeros((frames, audio.shape[1]), dtype=np.float32)
    for index, channel in enumerate(channels):
        mixed[: channel.size, index] = channel
    return mixed


def retime(analysis: Analysis, *, duration_ms: int, sample_rate: int) -> Analysis:
    """Scale musical times so they match audio whose length changed."""
    if duration_ms < 0 or sample_rate <= 0:
        raise ValueError("invalid retimed analysis")
    factor = 1.0 if analysis.duration_ms <= 0 else duration_ms / analysis.duration_ms
    bpm = analysis.bpm / factor if factor > 0 else analysis.bpm

    def at(time_ms: int) -> int:
        return int(round(time_ms * factor))

    return Analysis(
        track_id=analysis.track_id,
        title=analysis.title,
        duration_ms=duration_ms,
        sample_rate=sample_rate,
        channels=analysis.channels,
        analysis_version=analysis.analysis_version,
        bpm=bpm,
        beats_per_bar=analysis.beats_per_bar,
        phrase_bars=analysis.phrase_bars,
        beats=tuple(
            BeatMark(at(beat.time_ms), beat.beat_in_bar, beat.bar, beat.phrase_bar, beat.phrase)
            for beat in analysis.beats
        ),
        downbeats_ms=tuple(at(time_ms) for time_ms in analysis.downbeats_ms),
        phrases=tuple(
            PhraseMark(at(phrase.time_ms), phrase.phrase, phrase.bar, phrase.bars)
            for phrase in analysis.phrases
        ),
        sections=tuple(
            SectionMark(at(section.start_ms), at(section.end_ms), section.name, section.confidence)
            for section in analysis.sections
        ),
        energy=tuple(EnergyMark(at(mark.time_ms), mark.level) for mark in analysis.energy),
    )


def resample_stereo(stereo: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    """Linear rate conversion. Tempo matching is :func:`stretch_stereo`, not this."""
    audio = np.asarray(stereo, dtype=np.float32)
    if from_rate <= 0 or to_rate <= 0:
        raise ValueError("sample rates must be positive")
    if from_rate == to_rate or audio.shape[0] == 0:
        return np.array(audio, dtype=np.float32, copy=True)
    frames = int(round(audio.shape[0] * to_rate / from_rate))
    frames = max(1, frames)
    positions = np.linspace(0, audio.shape[0] - 1, frames)
    index = np.arange(audio.shape[0], dtype=np.float64)
    out = np.empty((frames, audio.shape[1]), dtype=np.float32)
    for channel in range(audio.shape[1]):
        out[:, channel] = np.interp(positions, index, audio[:, channel]).astype(np.float32)
    return out


def _pedalboard_stretch(
    audio: np.ndarray, sample_rate: int, playback_rate_value: float
) -> np.ndarray | None:
    try:
        from pedalboard import time_stretch
    except ImportError:
        return None
    planar = np.ascontiguousarray(audio.T, dtype=np.float32)
    stretched = time_stretch(planar, float(sample_rate), stretch_factor=float(playback_rate_value))
    return np.ascontiguousarray(np.asarray(stretched, dtype=np.float32).T, dtype=np.float32)


def _overlap_add(mono: np.ndarray, length_factor: float) -> np.ndarray:
    """Pitch-preserving stretch. ``length_factor`` > 1 makes the buffer longer."""
    source = np.asarray(mono, dtype=np.float32)
    if source.size == 0:
        return source.copy()
    window_size = 1024
    if source.size < window_size:
        target = max(1, int(round(source.size * length_factor)))
        positions = np.linspace(0, source.size - 1, target)
        return np.interp(positions, np.arange(source.size), source).astype(np.float32)
    hop_out = 256
    hop_in = max(1, int(round(hop_out / length_factor)))
    window = np.hanning(window_size).astype(np.float32)
    target = max(1, int(round(source.size * length_factor)))
    padded = np.pad(source, (0, window_size))
    output = np.zeros(target + window_size, dtype=np.float32)
    weight = np.zeros(target + window_size, dtype=np.float32)
    pos_in = 0
    pos_out = 0
    while pos_in + window_size <= padded.size and pos_out < target:
        frame = padded[pos_in : pos_in + window_size] * window
        output[pos_out : pos_out + window_size] += frame
        weight[pos_out : pos_out + window_size] += window
        pos_in += hop_in
        pos_out += hop_out
    mixed = output[:target] / np.maximum(weight[:target], 1e-6)
    return mixed.astype(np.float32)
