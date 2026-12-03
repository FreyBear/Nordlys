"""Energy, band energy and onset curves.

The musical rules in :mod:`nordlys_engine.analysis.structure` read these curves
and do not care which spectrogram produced them. Librosa supplies the STFT when
it is installed. Otherwise a centered NumPy STFT is used, which is what CI runs.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass

import numpy as np

from nordlys_engine.analysis.constants import (
    FFT_SIZE,
    HIGH_BAND_HZ,
    HOP_LENGTH,
    LOW_BAND_HZ,
    MID_BAND_HZ,
    TARGET_SAMPLE_RATE,
)

_FEATURE_BACKENDS = frozenset({"auto", "numpy", "librosa"})


@dataclass(frozen=True)
class FeatureCurves:
    """Per-frame curves. ``onset`` is onset density in peaks per second."""

    times_s: np.ndarray
    energy: np.ndarray
    low: np.ndarray
    mid: np.ndarray
    high: np.ndarray
    onset_strength: np.ndarray
    onset_density: np.ndarray
    centroid_hz: np.ndarray
    hop_s: float
    sample_rate: int
    backend: str

    def __post_init__(self) -> None:
        length = self.times_s.size
        for name in (
            "energy",
            "low",
            "mid",
            "high",
            "onset_strength",
            "onset_density",
            "centroid_hz",
        ):
            values = getattr(self, name)
            if values.shape != (length,):
                raise ValueError(f"{name} length {values.size} != {length}")


def librosa_available() -> bool:
    """Return whether librosa can be imported."""
    return importlib.util.find_spec("librosa") is not None


def extract_features(
    samples: np.ndarray,
    sample_rate: int,
    *,
    backend: str = "auto",
) -> FeatureCurves:
    """Extract relative energy curves from mono audio."""
    if backend not in _FEATURE_BACKENDS:
        raise ValueError(f"unknown feature backend: {backend}")
    chosen = backend
    if chosen == "auto":
        chosen = "librosa" if librosa_available() else "numpy"
    y = np.asarray(samples, dtype=np.float64)
    if y.ndim != 1:
        raise ValueError("features expect a mono array")
    if chosen == "librosa":
        magnitude = _magnitude_librosa(y, sample_rate)
        used = "librosa"
    else:
        magnitude = _magnitude_numpy(y, sample_rate)
        used = "numpy"
    return _curves_from_magnitude(magnitude, sample_rate, backend=used)


def _magnitude_numpy(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    """Centered magnitude STFT with a Hann window. Shape ``(frames, bins)``."""
    if samples.size == 0:
        return np.zeros((0, FFT_SIZE // 2 + 1), dtype=np.float64)
    hop = HOP_LENGTH
    pad = FFT_SIZE // 2
    padded = np.pad(samples, (pad, pad), mode="constant")
    n_frames = int(np.ceil(samples.size / hop))
    window = np.hanning(FFT_SIZE).astype(np.float64)
    magnitude = np.empty((n_frames, FFT_SIZE // 2 + 1), dtype=np.float64)
    # Chunked so a long track does not materialise every window at once.
    chunk = 256
    for start in range(0, n_frames, chunk):
        end = min(start + chunk, n_frames)
        frames = np.empty((end - start, FFT_SIZE), dtype=np.float64)
        for offset, index in enumerate(range(start, end)):
            begin = index * hop
            frames[offset] = padded[begin : begin + FFT_SIZE]
        spectrum = np.fft.rfft(frames * window, axis=1)
        magnitude[start:end] = np.abs(spectrum)
    return magnitude


def _magnitude_librosa(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    import librosa

    spectrum = librosa.stft(
        samples,
        n_fft=FFT_SIZE,
        hop_length=HOP_LENGTH,
        win_length=FFT_SIZE,
        window="hann",
        center=True,
        pad_mode="constant",
    )
    return np.abs(spectrum).T


def _curves_from_magnitude(
    magnitude: np.ndarray,
    sample_rate: int,
    *,
    backend: str,
) -> FeatureCurves:
    hop_s = HOP_LENGTH / float(sample_rate)
    n_frames = magnitude.shape[0]
    times = np.arange(n_frames, dtype=np.float64) * hop_s
    if n_frames == 0:
        empty = np.zeros(0, dtype=np.float64)
        return FeatureCurves(
            times_s=empty,
            energy=empty,
            low=empty,
            mid=empty,
            high=empty,
            onset_strength=empty,
            onset_density=empty,
            centroid_hz=empty,
            hop_s=hop_s,
            sample_rate=sample_rate,
            backend=backend,
        )
    freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / sample_rate)
    power = magnitude**2
    energy = power.sum(axis=1)
    low = _band_power(power, freqs, LOW_BAND_HZ)
    mid = _band_power(power, freqs, MID_BAND_HZ)
    high = _band_power(power, freqs, HIGH_BAND_HZ)
    onset = _spectral_flux(magnitude)
    density = _onset_density(onset, hop_s)
    centroid = _spectral_centroid(magnitude, freqs)
    return FeatureCurves(
        times_s=times,
        energy=_normalize(energy),
        low=_normalize(low),
        mid=_normalize(mid),
        high=_normalize(high),
        onset_strength=_normalize(onset),
        onset_density=density,
        centroid_hz=centroid,
        hop_s=hop_s,
        sample_rate=sample_rate,
        backend=backend,
    )


def _band_power(
    power: np.ndarray,
    freqs: np.ndarray,
    band: tuple[float, float],
) -> np.ndarray:
    lo, hi = band
    mask = (freqs >= lo) & (freqs < hi)
    if not np.any(mask):
        return np.zeros(power.shape[0], dtype=np.float64)
    return power[:, mask].sum(axis=1)


def _spectral_flux(magnitude: np.ndarray) -> np.ndarray:
    flux = np.zeros(magnitude.shape[0], dtype=np.float64)
    if magnitude.shape[0] < 2:
        return flux
    delta = np.maximum(magnitude[1:] - magnitude[:-1], 0.0)
    flux[1:] = delta.sum(axis=1)
    return flux


def _spectral_centroid(magnitude: np.ndarray, freqs: np.ndarray) -> np.ndarray:
    weight = magnitude.sum(axis=1)
    centroid = np.zeros(magnitude.shape[0], dtype=np.float64)
    usable = weight > 1e-12
    if np.any(usable):
        centroid[usable] = (magnitude[usable] * freqs).sum(axis=1) / weight[usable]
    return centroid


def _onset_density(onset_strength: np.ndarray, hop_s: float, window_s: float = 1.0) -> np.ndarray:
    """Count spectral-flux peaks per second inside a sliding window."""
    length = onset_strength.size
    density = np.zeros(length, dtype=np.float64)
    if length < 3:
        return density
    scale = float(np.percentile(onset_strength, 90))
    if scale <= 1e-12:
        return density
    threshold = 0.3 * scale
    peaks = np.zeros(length, dtype=np.float64)
    middle = onset_strength[1:-1]
    is_peak = (middle > onset_strength[:-2]) & (middle >= onset_strength[2:]) & (middle > threshold)
    peaks[1:-1] = is_peak.astype(np.float64)
    width = max(1, int(round(window_s / hop_s)))
    kernel = np.ones(width, dtype=np.float64)
    counts = np.convolve(peaks, kernel, mode="same")
    return counts / window_s


def _normalize(values: np.ndarray) -> np.ndarray:
    """Scale by the 95th percentile so a louder file does not change the shape."""
    scale = float(np.percentile(values, 95)) if values.size else 0.0
    if scale <= 1e-12:
        return np.zeros_like(values)
    return np.clip(values / scale, 0.0, 1.5)


def resample_linear(samples: np.ndarray, sample_rate: int, target_rate: int) -> np.ndarray:
    """Resample with linear interpolation. Used when librosa is not installed."""
    y = np.asarray(samples, dtype=np.float64)
    if sample_rate == target_rate or y.size == 0:
        return y
    duration = y.size / float(sample_rate)
    target_length = max(1, int(round(duration * target_rate)))
    source_x = np.linspace(0.0, 1.0, y.size, endpoint=False)
    target_x = np.linspace(0.0, 1.0, target_length, endpoint=False)
    return np.interp(target_x, source_x, y)


def resample_audio(samples: np.ndarray, sample_rate: int, target_rate: int) -> np.ndarray:
    """Resample. Librosa's resampler is used when it is installed."""
    if sample_rate == target_rate:
        return np.asarray(samples, dtype=np.float64)
    if librosa_available():
        import librosa

        resampled = librosa.resample(
            np.asarray(samples, dtype=np.float32),
            orig_sr=sample_rate,
            target_sr=target_rate,
        )
        return np.asarray(resampled, dtype=np.float64)
    return resample_linear(samples, sample_rate, target_rate)


def prepare_mono(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    """Remove DC and resample to the analysis rate."""
    y = np.asarray(samples, dtype=np.float64)
    if y.size:
        y = y - float(np.mean(y))
    if sample_rate != TARGET_SAMPLE_RATE:
        y = resample_audio(y, sample_rate, TARGET_SAMPLE_RATE)
    return y
