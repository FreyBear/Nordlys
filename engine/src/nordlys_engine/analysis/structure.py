"""Phrases, sections, build-ups, drops and breakdowns.

Nothing in Beat This! or Demucs labels a drop. The rules below are Nordlys
code. They look for a sustained low-end jump that was prepared by a rise in
brightness or onset density, or by a stretch with the bass and onsets removed.

Limits, on purpose:

- Tuned on a synthetic filter-sweep and bass jump, not on a labelled corpus.
- A drop that is only a louder snare, with no low-end jump, is missed.
- Verse and chorus are not labelled. Energy does not tell them apart.
- The fallback beat tracker assumes 4/4. Phrase length defaults to 8 bars.
- Scores are uncalibrated. The accept/reject threshold is still open.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from nordlys_engine.analysis.features import FeatureCurves

LABEL_DROP = "drop"
LABEL_BUILDUP = "buildup"
LABEL_BREAKDOWN = "breakdown"
LABEL_INTRO = "intro"
LABEL_OUTRO = "outro"
LABEL_SECTION = "section"


@dataclass(frozen=True)
class Section:
    """A labelled span. ``confidence`` is not a probability."""

    start_s: float
    end_s: float
    label: str
    confidence: float


@dataclass(frozen=True)
class StructureEvent:
    """A point event. Drops use the jump time, which is the section start."""

    time_s: float
    label: str
    confidence: float


@dataclass(frozen=True)
class Phrase:
    """A run of bars, usually 8 or 16."""

    start_s: float
    end_s: float
    bar_start: int
    bars: int


@dataclass(frozen=True)
class Structure:
    """Sections tile the track. Events repeat the structural boundaries."""

    phrase_bars: int
    phrases: tuple[Phrase, ...]
    sections: tuple[Section, ...]
    events: tuple[StructureEvent, ...]


@dataclass(frozen=True)
class StructureConfig:
    """Thresholds on percentile-normalised curves. See the module docstring."""

    jump_s: float = 0.35
    min_low_jump: float = 0.38
    min_energy_jump: float = 0.12
    post_low_min: float = 0.50
    pre_low_max: float = 0.42
    post_hold_s: float = 1.0
    min_context_s: float = 1.5
    min_drop_gap_s: float = 2.0
    buildup_lookback_s: float = 8.0
    buildup_min_s: float = 1.5
    buildup_rise: float = 0.15
    centroid_rise_hz: float = 400.0
    breakdown_min_s: float = 1.5
    breakdown_low_max: float = 0.32
    breakdown_onset_max: float = 1.5
    median_s: float = 0.12


def detect_structure(
    curves: FeatureCurves,
    *,
    downbeats_s: tuple[float, ...] = (),
    beat_period_s: float | None = None,
    config: StructureConfig | None = None,
) -> Structure:
    """Find phrases and structural sections for one track."""
    settings = config or StructureConfig()
    duration = _duration(curves)
    low = _median_filter(curves.low, _frames(settings.median_s, curves.hop_s))
    energy = _median_filter(curves.energy, _frames(settings.median_s, curves.hop_s))
    drops = _find_drops(curves, low, energy, settings)
    specials: list[Section] = []
    for drop_time, confidence in drops:
        buildup = _buildup_before(curves, drop_time, settings)
        if buildup is not None:
            specials.append(buildup)
        specials.append(_drop_section(drop_time, confidence, duration, beat_period_s))
    breakdowns = _find_breakdowns(curves, low, specials, duration, settings)
    specials.extend(breakdowns)
    sections = _tile(specials, duration)
    phrases, phrase_bars = _phrases(curves, downbeats_s, beat_period_s, duration)
    events = _events(sections)
    return Structure(
        phrase_bars=phrase_bars,
        phrases=tuple(phrases),
        sections=tuple(sections),
        events=tuple(events),
    )


def choose_phrase_bars(bar_energy: np.ndarray) -> int:
    """Prefer 16 bars only when that lag repeats more clearly than 8."""
    count = int(bar_energy.size)
    if count < 8:
        return 4 if count >= 4 else max(1, count)
    score_8 = _bar_corr(bar_energy, 8)
    score_16 = _bar_corr(bar_energy, 16) if count >= 16 else -1.0
    if count >= 16 and score_16 > score_8 + 0.05 and score_16 > 0.2:
        return 16
    return 8


def _bar_corr(bar_energy: np.ndarray, lag: int) -> float:
    if bar_energy.size <= lag:
        return 0.0
    left = bar_energy[:-lag]
    right = bar_energy[lag:]
    left = left - float(np.mean(left))
    right = right - float(np.mean(right))
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    if denominator <= 1e-8:
        return 0.0
    return float(np.dot(left, right) / denominator)


def _duration(curves: FeatureCurves) -> float:
    if curves.times_s.size == 0:
        return 0.0
    return float(curves.times_s[-1] + curves.hop_s)


def _frames(seconds: float, hop_s: float) -> int:
    if hop_s <= 0.0:
        return 1
    return max(1, int(round(seconds / hop_s)))


def _median_filter(values: np.ndarray, width: int) -> np.ndarray:
    if values.size == 0 or width <= 1:
        return values.copy()
    if width % 2 == 0:
        width += 1
    if width > values.size:
        return np.full(values.shape, float(np.median(values)))
    pad = width // 2
    padded = np.pad(values, (pad, pad), mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, width)
    return np.median(windows, axis=1)


def _find_drops(
    curves: FeatureCurves,
    low: np.ndarray,
    energy: np.ndarray,
    config: StructureConfig,
) -> list[tuple[float, float]]:
    hop = curves.hop_s
    times = curves.times_s
    if times.size == 0 or hop <= 0.0:
        return []
    jump = _frames(config.jump_s, hop)
    hold = _frames(config.post_hold_s, hop)
    context = _frames(config.min_context_s, hop)
    if low.size <= jump + hold + 1:
        return []
    candidates: list[tuple[float, float, float]] = []
    for end in range(jump + context, low.size - hold):
        low_jump = float(low[end] - low[end - jump])
        energy_jump = float(energy[end] - energy[end - jump])
        if low_jump < config.min_low_jump or energy_jump < config.min_energy_jump:
            continue
        if float(low[end]) < config.post_low_min:
            continue
        post = float(np.median(low[end : end + hold]))
        pre = float(np.median(low[end - jump - context : end - jump]))
        if post < config.post_low_min or pre > config.pre_low_max:
            continue
        if not _has_preparation(curves, end, pre, config):
            continue
        start = _step_time(low, times, end, jump)
        confidence = float(np.clip(0.7 * low_jump + 0.3 * energy_jump, 0.0, 1.0))
        candidates.append((start, confidence, low_jump))
    candidates.sort(key=lambda item: item[2], reverse=True)
    kept: list[tuple[float, float]] = []
    for start, confidence, _jump in candidates:
        if all(abs(start - previous) >= config.min_drop_gap_s for previous, _ in kept):
            kept.append((start, confidence))
    kept.sort(key=lambda item: item[0])
    return kept


def _has_preparation(
    curves: FeatureCurves,
    end: int,
    pre_low: float,
    config: StructureConfig,
) -> bool:
    """A jump counts when the previous bars rose, or the bass had dropped out."""
    if pre_low <= 0.22:
        return True
    lookback = _frames(config.buildup_lookback_s, curves.hop_s)
    start = max(0, end - lookback)
    return (
        _rose(curves.high, start, end, config.buildup_rise)
        or _rose(curves.onset_density, start, end, config.buildup_rise)
        or _rose(curves.centroid_hz, start, end, config.centroid_rise_hz)
    )


def _rose(values: np.ndarray, start: int, end: int, amount: float) -> bool:
    segment = values[start:end]
    if segment.size < 4:
        return False
    head = float(np.min(segment[: max(1, segment.size // 2)]))
    tail = float(np.mean(segment[-max(1, segment.size // 5) :]))
    return tail - head >= amount


def _step_time(low: np.ndarray, times: np.ndarray, end: int, jump: int) -> float:
    """Place the drop where the low end crosses the midpoint of the step."""
    pre = float(np.median(low[max(0, end - jump - jump) : end - jump + 1]))
    post = float(low[end])
    midpoint = 0.5 * (pre + post)
    window = low[end - jump : end + 1]
    above = np.where(window >= midpoint)[0]
    if above.size == 0:
        return float(times[end])
    return float(times[end - jump + int(above[0])])


def _buildup_before(
    curves: FeatureCurves,
    drop_s: float,
    config: StructureConfig,
) -> Section | None:
    starts: list[float] = []
    rises: list[float] = []
    # High band and onset density carry the sweep and the snare roll.
    # Centroid confirms a drop in ``_has_preparation`` but is a poor start
    # time: it jumps as soon as the bass leaves, which is the breakdown.
    for values, amount in (
        (curves.high, config.buildup_rise),
        (curves.onset_density, config.buildup_rise),
    ):
        found = _rise_start(
            curves.times_s,
            values,
            drop_s,
            lookback_s=config.buildup_lookback_s,
            min_s=config.buildup_min_s,
            rise=amount,
            hop_s=curves.hop_s,
        )
        if found is not None:
            start, rise = found
            starts.append(start)
            rises.append(rise / amount if amount else 0.0)
    if not starts:
        return None
    start = max(starts)
    if drop_s - start < config.buildup_min_s:
        return None
    confidence = float(np.clip(max(rises) / 2.0, 0.0, 1.0))
    return Section(start, drop_s, LABEL_BUILDUP, round(confidence, 3))


def _rise_start(
    times: np.ndarray,
    values: np.ndarray,
    end_s: float,
    *,
    lookback_s: float,
    min_s: float,
    rise: float,
    hop_s: float,
) -> tuple[float, float] | None:
    if times.size == 0:
        return None
    end = int(np.searchsorted(times, end_s, side="left"))
    start = int(np.searchsorted(times, max(0.0, end_s - lookback_s), side="left"))
    end = min(end, values.size)
    if end - start < 4:
        return None
    segment = values[start:end]
    tail = float(np.mean(segment[-max(1, segment.size // 5) :]))
    floor = float(np.min(segment))
    if tail - floor < rise:
        return None
    margin = max(1, int(round(min_s / hop_s))) if hop_s > 0.0 else 1
    near_level = floor + max(0.05 * abs(rise) if rise > 1.0 else 0.05, 0.25 * rise)
    # Centroid is in Hz, so the "near the floor" band has to scale with it.
    if rise >= 50.0:
        near_level = floor + 0.25 * rise
    near = np.where(segment <= near_level)[0]
    near = near[near < segment.size - margin]
    if near.size == 0:
        return None
    index = start + int(near[-1])
    return float(times[index]), tail - floor


def _drop_section(
    drop_s: float,
    confidence: float,
    duration_s: float,
    beat_period_s: float | None,
) -> Section:
    bar = 4.0 * beat_period_s if beat_period_s and beat_period_s > 0.0 else 2.0
    length = max(2.0, 2.0 * bar)
    end = min(duration_s, drop_s + length)
    if end <= drop_s:
        end = min(duration_s, drop_s + 0.5)
    return Section(drop_s, end, LABEL_DROP, round(confidence, 3))


def _find_breakdowns(
    curves: FeatureCurves,
    low: np.ndarray,
    specials: list[Section],
    duration: float,
    config: StructureConfig,
) -> list[Section]:
    if low.size == 0:
        return []
    quiet = (low < config.breakdown_low_max) & (curves.onset_density < config.breakdown_onset_max)
    found: list[Section] = []
    for run_start, run_end in _true_runs(quiet, curves.times_s, config.breakdown_min_s):
        pieces = _subtract_spans(run_start, run_end, specials)
        for start, end in pieces:
            if end - start < config.breakdown_min_s:
                continue
            if start <= 0.3 or end >= duration - 0.3:
                continue
            region = _slice_mean(low, curves.times_s, start, end)
            outside = _outside_mean(low, curves.times_s, start, end)
            if outside < region + 0.12:
                continue
            confidence = float(
                np.clip((config.breakdown_low_max - region) / config.breakdown_low_max, 0.0, 1.0)
            )
            found.append(Section(start, end, LABEL_BREAKDOWN, round(confidence, 3)))
    return found


def _true_runs(mask: np.ndarray, times: np.ndarray, min_s: float) -> list[tuple[float, float]]:
    runs: list[tuple[float, float]] = []
    index = 0
    size = mask.size
    while index < size:
        if not bool(mask[index]):
            index += 1
            continue
        end = index + 1
        while end < size and bool(mask[end]):
            end += 1
        start_s = float(times[index])
        end_s = float(times[end - 1])
        if end_s - start_s >= min_s:
            runs.append((start_s, end_s))
        index = end
    return runs


def _subtract_spans(
    start: float,
    end: float,
    sections: list[Section],
) -> list[tuple[float, float]]:
    pieces = [(start, end)]
    for section in sections:
        updated: list[tuple[float, float]] = []
        for left, right in pieces:
            if section.end_s <= left or section.start_s >= right:
                updated.append((left, right))
                continue
            if section.start_s > left:
                updated.append((left, section.start_s))
            if section.end_s < right:
                updated.append((section.end_s, right))
        pieces = updated
    return pieces


def _slice_mean(values: np.ndarray, times: np.ndarray, start: float, end: float) -> float:
    mask = (times >= start) & (times < end)
    if not np.any(mask):
        return 0.0
    return float(np.mean(values[mask]))


def _outside_mean(values: np.ndarray, times: np.ndarray, start: float, end: float) -> float:
    mask = (times < start) | (times >= end)
    if not np.any(mask):
        return 0.0
    return float(np.mean(values[mask]))


def _tile(specials: list[Section], duration: float) -> list[Section]:
    ordered = sorted(specials, key=lambda section: (section.start_s, section.end_s))
    clipped: list[Section] = []
    cursor = 0.0
    for section in ordered:
        start = max(section.start_s, cursor)
        end = min(section.end_s, duration)
        if end - start < 0.05:
            continue
        clipped.append(Section(start, end, section.label, section.confidence))
        cursor = end
    tiled: list[Section] = []
    cursor = 0.0
    for section in clipped:
        if section.start_s > cursor + 0.05:
            tiled.append(Section(cursor, section.start_s, LABEL_SECTION, 0.2))
        tiled.append(section)
        cursor = section.end_s
    if duration > cursor + 0.05:
        tiled.append(Section(cursor, duration, LABEL_SECTION, 0.2))
    return tiled


def _phrases(
    curves: FeatureCurves,
    downbeats_s: tuple[float, ...],
    beat_period_s: float | None,
    duration: float,
) -> tuple[list[Phrase], int]:
    bars = _bars(downbeats_s, beat_period_s, duration)
    if not bars:
        return [], 0
    energies = np.array(
        [_slice_mean(curves.energy, curves.times_s, start, end) for start, end in bars],
        dtype=np.float64,
    )
    phrase_bars = choose_phrase_bars(energies)
    phrases: list[Phrase] = []
    for index in range(0, len(bars), phrase_bars):
        chunk = bars[index : index + phrase_bars]
        phrases.append(Phrase(chunk[0][0], chunk[-1][1], index + 1, len(chunk)))
    return phrases, phrase_bars


def _bars(
    downbeats_s: tuple[float, ...],
    beat_period_s: float | None,
    duration: float,
) -> list[tuple[float, float]]:
    starts = [beat for beat in downbeats_s if 0.0 <= beat < duration]
    if not starts:
        return []
    if len(starts) >= 2:
        bar_len = float(np.median(np.diff(starts)))
    elif beat_period_s and beat_period_s > 0.0:
        bar_len = 4.0 * beat_period_s
    else:
        bar_len = max(0.0, duration - starts[0])
    bars: list[tuple[float, float]] = []
    for index, start in enumerate(starts):
        if index + 1 < len(starts):
            end = starts[index + 1]
        else:
            end = min(duration, start + bar_len) if bar_len > 0.0 else duration
        if end > start:
            bars.append((start, end))
    return bars


def _events(sections: list[Section]) -> list[StructureEvent]:
    labels = {
        LABEL_DROP: LABEL_DROP,
        LABEL_BUILDUP: "buildup_start",
        LABEL_BREAKDOWN: LABEL_BREAKDOWN,
    }
    events: list[StructureEvent] = []
    for section in sections:
        label = labels.get(section.label)
        if label is not None:
            events.append(StructureEvent(section.start_s, label, section.confidence))
    return events
