"""Beat and downbeat tracking.

Beat This! is used when the analysis extra is installed. ``dbn=False`` is
required: the DBN post-processor imports madmom. The autocorrelation tracker
is the fallback CI runs on synthetic clicks. It assumes 4/4 when it has to
invent downbeats from accents. Beat This! downbeats are kept as the model
emitted them.
"""

from __future__ import annotations

import importlib.util
import logging
from dataclasses import dataclass

import numpy as np

from nordlys_engine.analysis.constants import BEAT_THIS_CHECKPOINT, BPM_MAX, BPM_MIN
from nordlys_engine.analysis.errors import AnalysisError
from nordlys_engine.analysis.features import FeatureCurves

logger = logging.getLogger(__name__)

_BEAT_BACKENDS = frozenset({"auto", "autocorr", "beat_this"})


@dataclass(frozen=True)
class BeatGrid:
    """Beat times in seconds. ``bpm`` is None when the signal has no pulse."""

    bpm: float | None
    beats_s: tuple[float, ...]
    downbeats_s: tuple[float, ...]
    beat_confidence: float
    downbeat_confidence: float
    source: str


def beat_this_available() -> bool:
    """Return whether the Beat This! package is installed."""
    return importlib.util.find_spec("beat_this") is not None


def track_beats(
    samples: np.ndarray,
    sample_rate: int,
    curves: FeatureCurves,
    *,
    backend: str = "auto",
    device: str = "cpu",
    checkpoint: str = BEAT_THIS_CHECKPOINT,
) -> BeatGrid:
    """Track beats. ``samples`` must already be mono at ``curves.sample_rate``."""
    if backend not in _BEAT_BACKENDS:
        raise AnalysisError(f"unknown beat backend: {backend}")
    chosen = backend
    if chosen == "auto":
        chosen = "beat_this" if beat_this_available() else "autocorr"
    if chosen == "beat_this":
        if not beat_this_available():
            raise AnalysisError(
                "Beat This! is not installed. Install the analysis extra: "
                'pip install -e "./engine[analysis]"'
            )
        return _track_beat_this(samples, sample_rate, device=device, checkpoint=checkpoint)
    return _track_autocorr(curves)


def _track_beat_this(
    samples: np.ndarray,
    sample_rate: int,
    *,
    device: str,
    checkpoint: str,
) -> BeatGrid:
    from beat_this.inference import Audio2Beats

    tracker = Audio2Beats(checkpoint_path=checkpoint, device=device, dbn=False)
    beats, downbeats = tracker(np.asarray(samples, dtype=np.float32), sample_rate)
    beat_times = _positive_times(beats)
    downbeat_times = _positive_times(downbeats)
    bpm = _bpm_from_intervals(beat_times)
    return BeatGrid(
        bpm=bpm,
        beats_s=beat_times,
        downbeats_s=downbeat_times,
        beat_confidence=1.0 if len(beat_times) >= 4 else 0.0,
        downbeat_confidence=1.0 if len(downbeat_times) >= 2 else 0.0,
        source="beat_this",
    )


def _positive_times(values: object) -> tuple[float, ...]:
    array = np.atleast_1d(np.asarray(values, dtype=np.float64))
    array = array[np.isfinite(array)]
    array = array[array >= 0.0]
    array.sort()
    return tuple(float(item) for item in array)


def _track_autocorr(curves: FeatureCurves) -> BeatGrid:
    onset = curves.onset_strength
    hop_s = curves.hop_s
    duration = float(curves.times_s[-1] + hop_s) if curves.times_s.size else 0.0
    empty = BeatGrid(None, (), (), 0.0, 0.0, "autocorr")
    if onset.size < 8 or float(np.max(onset)) <= 1e-8 or duration < 4.0:
        return empty
    bpm, tempo_confidence = _estimate_bpm(onset, hop_s)
    if bpm is None:
        return empty
    period_s = 60.0 / bpm
    beats = _beat_times(onset, curves.times_s, hop_s, period_s, duration)
    if len(beats) < 4:
        return empty
    downbeats, down_confidence = _infer_downbeats(beats, onset, curves.times_s)
    return BeatGrid(
        bpm=round(bpm, 2),
        beats_s=beats,
        downbeats_s=downbeats,
        beat_confidence=round(tempo_confidence, 3),
        downbeat_confidence=round(down_confidence, 3),
        source="autocorr",
    )


def _estimate_bpm(onset: np.ndarray, hop_s: float) -> tuple[float | None, float]:
    """Pick a tempo whose lag also explains the integer multiples of that lag."""
    centered = onset - float(np.mean(onset))
    corr = np.correlate(centered, centered, mode="full")
    corr = corr[corr.size // 2 :]
    min_lag = max(1, int(round((60.0 / BPM_MAX) / hop_s)))
    max_lag = min(corr.size - 1, int(round((60.0 / BPM_MIN) / hop_s)))
    if max_lag <= min_lag + 1:
        return None, 0.0
    best_lag = min_lag
    best_score = -1.0
    for lag in range(min_lag, max_lag + 1):
        score = _tempo_score(corr, lag)
        if score > best_score:
            best_score = score
            best_lag = lag
    # A bar-length lag can outscore the beat lag. Prefer the beat when its
    # peak is still strong, so 140 BPM is not reported as 70.
    best_lag = _prefer_shorter_period(corr, best_lag, hop_s)
    lag_fraction = _parabolic_peak(corr, best_lag)
    if lag_fraction <= 0.0:
        return None, 0.0
    bpm = 60.0 / (lag_fraction * hop_s)
    local = corr[min_lag : max_lag + 1]
    peak = float(corr[best_lag])
    baseline = float(np.median(local))
    confidence = 0.0 if peak <= 0.0 else float(np.clip((peak - baseline) / peak, 0.0, 1.0))
    return bpm, confidence


def _prefer_shorter_period(corr: np.ndarray, lag: int, hop_s: float) -> int:
    chosen = lag
    for _step in range(3):
        moved = False
        for divisor in (2, 3):
            shorter = int(round(chosen / divisor))
            if shorter < 2 or shorter >= chosen:
                continue
            bpm = 60.0 / (shorter * hop_s)
            if bpm < BPM_MIN or bpm > BPM_MAX:
                continue
            if not _local_peak(corr, shorter):
                continue
            if float(corr[shorter]) < 0.8 * float(corr[chosen]):
                continue
            chosen = shorter
            moved = True
            break
        if not moved:
            break
    return chosen


def _local_peak(corr: np.ndarray, index: int) -> bool:
    if index <= 0 or index >= corr.size - 1:
        return False
    return bool(corr[index] > corr[index - 1] and corr[index] >= corr[index + 1])


def _tempo_score(corr: np.ndarray, lag: int) -> float:
    score = float(corr[lag])
    for multiple, weight in ((2, 0.5), (3, 0.25), (4, 0.15)):
        index = lag * multiple
        if index < corr.size:
            score += weight * float(corr[index])
    return score


def _parabolic_peak(values: np.ndarray, index: int) -> float:
    if index <= 0 or index >= values.size - 1:
        return float(index)
    left = float(values[index - 1])
    center = float(values[index])
    right = float(values[index + 1])
    denominator = left - 2.0 * center + right
    if abs(denominator) < 1e-12:
        return float(index)
    return index + 0.5 * (left - right) / denominator


def _beat_times(
    onset: np.ndarray,
    times_s: np.ndarray,
    hop_s: float,
    period_s: float,
    duration_s: float,
) -> tuple[float, ...]:
    if period_s <= 0.0 or times_s.size == 0:
        return ()
    steps = max(1, int(round(period_s / hop_s)))
    best_phase = 0.0
    best_score = -1.0
    for step in range(steps):
        phase = step * hop_s
        score = 0.0
        count = 0
        cursor = phase
        while cursor < duration_s:
            score += _sample_at(onset, times_s, cursor)
            cursor += period_s
            count += 1
        if count >= 4 and score > best_score:
            best_score = score
            best_phase = phase
    beats: list[float] = []
    cursor = best_phase
    while cursor < duration_s - hop_s * 0.25:
        snapped = _snap_onset(onset, times_s, cursor, window_s=min(0.05, period_s * 0.25))
        if not beats or snapped - beats[-1] > period_s * 0.5:
            beats.append(snapped)
        cursor += period_s
    return tuple(beats)


def _sample_at(values: np.ndarray, times_s: np.ndarray, time_s: float) -> float:
    index = int(np.argmin(np.abs(times_s - time_s)))
    return float(values[index])


def _snap_onset(
    onset: np.ndarray,
    times_s: np.ndarray,
    time_s: float,
    *,
    window_s: float,
) -> float:
    mask = (times_s >= time_s - window_s) & (times_s <= time_s + window_s)
    if not np.any(mask):
        return float(time_s)
    local_times = times_s[mask]
    local_onset = onset[mask]
    return float(local_times[int(np.argmax(local_onset))])


def _infer_downbeats(
    beats_s: tuple[float, ...],
    onset: np.ndarray,
    times_s: np.ndarray,
) -> tuple[tuple[float, ...], float]:
    """Choose the 4/4 phase whose beats have the strongest onsets."""
    if len(beats_s) < 4 or times_s.size == 0:
        return (), 0.0
    accents = np.array([_sample_at(onset, times_s, beat) for beat in beats_s], dtype=np.float64)
    scores = [float(np.mean(accents[offset::4])) for offset in range(4)]
    best = int(np.argmax(scores))
    ordered = sorted(scores, reverse=True)
    confidence = 0.0
    if ordered[0] > 1e-8:
        confidence = float(np.clip((ordered[0] - ordered[1]) / ordered[0], 0.0, 1.0))
    downbeats = tuple(beats_s[offset] for offset in range(best, len(beats_s), 4))
    return downbeats, confidence


def _bpm_from_intervals(beats_s: tuple[float, ...]) -> float | None:
    if len(beats_s) < 4:
        return None
    intervals = np.diff(np.asarray(beats_s, dtype=np.float64))
    intervals = intervals[intervals > 1e-3]
    if intervals.size == 0:
        return None
    median = float(np.median(intervals))
    if median <= 0.0:
        return None
    return round(60.0 / median, 2)
