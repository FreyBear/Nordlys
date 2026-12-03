"""Cheap musical key and Camelot code.

Krumhansl-Kessler profiles on a chromagram. This is a provisional Phase 1
method: it is deterministic and has no model download. It is not a claim that
the key is reliable on mixed music. Essentia stays unused.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from nordlys_engine.analysis.features import _magnitude_numpy

# Probe-tone ratings from Krumhansl & Kessler (1982), C at index 0.
MAJOR_PROFILE = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    dtype=np.float64,
)
MINOR_PROFILE = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
    dtype=np.float64,
)

PITCH_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# Mixed In Key wheel. Sharp spellings only; F# major is 2B (same as Gb).
_MAJOR_CAMELOT = {
    "B": "1B",
    "F#": "2B",
    "C#": "3B",
    "G#": "4B",
    "D#": "5B",
    "A#": "6B",
    "F": "7B",
    "C": "8B",
    "G": "9B",
    "D": "10B",
    "A": "11B",
    "E": "12B",
}
_MINOR_CAMELOT = {
    "G#": "1A",
    "D#": "2A",
    "A#": "3A",
    "F": "4A",
    "C": "5A",
    "G": "6A",
    "D": "7A",
    "A": "8A",
    "E": "9A",
    "B": "10A",
    "F#": "11A",
    "C#": "12A",
}


@dataclass(frozen=True)
class KeyResult:
    """A key estimate. ``confidence`` is an uncalibrated correlation score."""

    name: str
    scale: str
    camelot: str
    confidence: float


def detect_key(samples: np.ndarray, sample_rate: int) -> KeyResult | None:
    """Estimate the key of mono audio. Returns None when the chroma is flat."""
    y = np.asarray(samples, dtype=np.float64)
    if y.size < sample_rate:
        return None
    magnitude = _magnitude_numpy(y, sample_rate)
    if magnitude.size == 0:
        return None
    chroma = _chroma(magnitude, sample_rate)
    return match_key(chroma)


def match_key(chroma: np.ndarray) -> KeyResult | None:
    """Match a 12-bin chroma vector against the major and minor profiles."""
    vector = np.asarray(chroma, dtype=np.float64)
    if vector.shape != (12,) or float(vector.sum()) <= 1e-8:
        return None
    best_name = "C"
    best_scale = "major"
    best_score = -1.0
    second = -1.0
    for scale, profile in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
        for shift, name in enumerate(PITCH_NAMES):
            score = _pearson(vector, np.roll(profile, shift))
            if score > best_score:
                second = best_score
                best_score = score
                best_name = name
                best_scale = scale
            elif score > second:
                second = score
    # Flat spectra correlate weakly with every profile. Don't invent a key.
    if best_score < 0.3:
        return None
    table = _MAJOR_CAMELOT if best_scale == "major" else _MINOR_CAMELOT
    margin = max(0.0, best_score - max(second, 0.0))
    confidence = float(np.clip(0.5 * best_score + 0.5 * margin, 0.0, 1.0))
    return KeyResult(
        name=best_name,
        scale=best_scale,
        camelot=table[best_name],
        confidence=round(confidence, 3),
    )


def _chroma(magnitude: np.ndarray, sample_rate: int) -> np.ndarray:
    from nordlys_engine.analysis.constants import FFT_SIZE

    freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / sample_rate)
    bins = np.zeros(freqs.shape, dtype=np.int16)
    valid = (freqs >= 40.0) & (freqs <= 5000.0)
    midi = np.zeros_like(freqs)
    midi[valid] = 69.0 + 12.0 * np.log2(freqs[valid] / 440.0)
    bins[valid] = np.mod(np.rint(midi[valid]).astype(np.int16), 12)
    peaks = _spectral_peaks(magnitude)
    frames = np.zeros((peaks.shape[0], 12), dtype=np.float64)
    for pitch in range(12):
        mask = valid & (bins == pitch)
        if np.any(mask):
            frames[:, pitch] = peaks[:, mask].sum(axis=1)
    weights = magnitude.sum(axis=1)
    floor = float(np.percentile(weights, 20)) if weights.size else 0.0
    weights = np.maximum(weights - floor, 0.0)
    chroma = frames.T @ weights
    total = float(chroma.sum())
    if total <= 1e-12:
        return chroma
    return chroma / total


def _spectral_peaks(magnitude: np.ndarray) -> np.ndarray:
    """Keep local maxima so a partial leaks less into the next pitch class."""
    peaks = np.zeros_like(magnitude)
    if magnitude.shape[1] < 3:
        return magnitude
    middle = magnitude[:, 1:-1]
    is_peak = (middle > magnitude[:, :-2]) & (middle >= magnitude[:, 2:])
    peaks[:, 1:-1] = np.where(is_peak, middle, 0.0)
    return peaks


def _pearson(left: np.ndarray, right: np.ndarray) -> float:
    a = left - float(np.mean(left))
    b = right - float(np.mean(right))
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator <= 1e-12:
        return 0.0
    return float(np.dot(a, b) / denominator)
