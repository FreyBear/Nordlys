"""Phrase-aligned transition plans.

Every start time is a stored phrase boundary of the outgoing track.
``go to next now`` uses the nearest of those boundaries and picks a type
from the section that boundary opens.
"""

from __future__ import annotations

from dataclasses import dataclass

from nordlys_engine.timeline.model import Analysis, SectionMark, bar_duration_ms

KINDS = ("crossfade", "bass_swap", "echo_out", "cut")
# Audio cuts ramp in this many milliseconds so the join does not click.
CUT_RAMP_MS = 8


class TransitionError(Exception):
    """The two tracks have no phrase boundary left to mix on."""


@dataclass(frozen=True)
class TransitionPlan:
    """One mix. ``start_ms`` is on the outgoing clock and on a phrase."""

    kind: str
    start_ms: int
    duration_ms: int
    incoming_start_ms: int
    tempo_ratio: float
    to_track: str
    to_energy: float

    @property
    def end_ms(self) -> int:
        return self.start_ms + self.duration_ms


def plan_transition(
    current: Analysis,
    incoming: Analysis,
    now_ms: int,
    *,
    kind: str | None = None,
    camelot_distance: int | None = None,
    tempo_ratio: float = 1.0,
) -> TransitionPlan:
    """Plan the next phrase boundary at or after ``now_ms``.

    A boundary exactly equal to ``now_ms`` is already the current phrase,
    so the planner takes the following one.
    """
    if kind is not None and kind not in KINDS:
        raise TransitionError(f"unknown transition {kind}")
    points = [phrase.time_ms for phrase in current.phrases if phrase.time_ms > now_ms]
    if not points:
        points = [time_ms for time_ms in current.downbeats_ms if time_ms > now_ms]
    if not points:
        raise TransitionError("no phrase boundary ahead")
    start_ms = min(points)
    if start_ms not in {phrase.time_ms for phrase in current.phrases} and current.phrases:
        # Downbeat fallback only when the analysis stored no future phrase.
        if any(phrase.time_ms > now_ms for phrase in current.phrases):
            raise TransitionError("transition missed the phrase grid")
    chosen = kind or _kind_for(current, start_ms, camelot_distance)
    duration = _duration(chosen, current, start_ms)
    return TransitionPlan(
        kind=chosen,
        start_ms=start_ms,
        duration_ms=duration,
        incoming_start_ms=_incoming_entry(incoming),
        tempo_ratio=tempo_ratio,
        to_track=incoming.track_id,
        to_energy=_mean_energy(incoming),
    )


def section_at(analysis: Analysis, time_ms: int) -> SectionMark | None:
    """The section that contains ``time_ms``. A boundary belongs to the new section."""
    for section in analysis.sections:
        if section.start_ms <= time_ms < section.end_ms:
            return section
    return None


def _kind_for(current: Analysis, start_ms: int, camelot_distance: int | None) -> str:
    section = section_at(current, start_ms)
    name = "" if section is None else section.name
    if name == "drop":
        return "cut"
    if name in {"outro", "breakdown", "break"}:
        return "echo_out"
    if camelot_distance is not None and camelot_distance <= 1:
        return "bass_swap"
    return "crossfade"


def _duration(kind: str, current: Analysis, start_ms: int) -> int:
    bar_ms = bar_duration_ms(current.bpm, current.beats_per_bar)
    if kind == "cut":
        duration = max(CUT_RAMP_MS, bar_ms // current.beats_per_bar)
    elif kind == "crossfade":
        duration = 8 * bar_ms
    else:
        duration = 4 * bar_ms
    remaining = current.duration_ms - start_ms
    if remaining > 0:
        duration = min(duration, remaining)
    return max(CUT_RAMP_MS, duration)


def _incoming_entry(incoming: Analysis) -> int:
    """First phrase of the incoming track. Time 0 is a phrase when the grid starts there."""
    if not incoming.phrases:
        return 0
    return incoming.phrases[0].time_ms


def _mean_energy(analysis: Analysis) -> float:
    if not analysis.energy:
        return 0.5
    total = sum(mark.level for mark in analysis.energy)
    return max(0.0, min(1.0, total / len(analysis.energy)))
