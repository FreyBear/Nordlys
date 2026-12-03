"""Publish look-ahead events from a stored analysis.

The window is ``[position_ms, position_ms + horizon_ms]``. Each musical
event is emitted once per plan version until the playhead seeks or the
plan is revised. ``drop_in`` is emitted again each time the whole-bar
countdown changes.
"""

from __future__ import annotations

from nordlys_engine.timeline.events import (
    DEFAULT_HORIZON_BARS,
    MAX_ENERGY_HORIZON,
    Event,
    make_event,
)
from nordlys_engine.timeline.model import Analysis, bar_duration_ms


class TimelinePublisher:
    """Turn an :class:`Analysis` and a playhead into timeline events."""

    def __init__(self, *, horizon_bars: int = DEFAULT_HORIZON_BARS) -> None:
        if horizon_bars < 1:
            raise ValueError("horizon_bars must be positive")
        self._horizon_bars = horizon_bars
        self._analysis: Analysis | None = None
        self._plan_version = 1
        self._revises: int | None = None
        self._sent: set[tuple[object, ...]] = set()

    @property
    def plan_version(self) -> int:
        return self._plan_version

    @property
    def horizon_bars(self) -> int:
        return self._horizon_bars

    def horizon_ms(self) -> int:
        analysis = self._analysis
        if analysis is None:
            return 0
        return self._horizon_bars * bar_duration_ms(analysis.bpm, analysis.beats_per_bar)

    def set_analysis(self, analysis: Analysis) -> None:
        self._analysis = analysis
        self._sent.clear()

    def collect(self, position_ms: int) -> list[Event]:
        """Return events that entered the window and remember them."""
        fresh: list[Event] = []
        for event in self.preview(position_ms):
            key = _key(event)
            if key in self._sent:
                continue
            self._sent.add(key)
            fresh.append(event)
        return fresh

    def seek(self, position_ms: int) -> list[Event]:
        """Forget what was sent and publish the window at the new position."""
        self._sent.clear()
        return self.collect(position_ms)

    def revise(self) -> int:
        """Bump ``plan_version`` and allow the window to be published again."""
        self._revises = self._plan_version
        self._plan_version += 1
        self._sent.clear()
        return self._plan_version

    def preview(self, position_ms: int) -> list[Event]:
        """Current window, without changing what :meth:`collect` will emit."""
        analysis = self._analysis
        if analysis is None:
            return []
        horizon_ms = self.horizon_ms()
        end = position_ms + horizon_ms
        events: list[Event] = []
        events.extend(self._beats(analysis, position_ms, end, horizon_ms))
        events.extend(self._bars(analysis, position_ms, end, horizon_ms))
        events.extend(self._phrases(analysis, position_ms, end, horizon_ms))
        events.extend(self._sections(analysis, position_ms, end, horizon_ms))
        events.extend(self._drops(analysis, position_ms, horizon_ms))
        events.extend(self._energy(analysis, position_ms, end, horizon_ms))
        return events

    def _emit(
        self,
        analysis: Analysis,
        event_type: str,
        t_ms: int,
        horizon_ms: int,
        data: dict[str, object],
    ) -> Event:
        return make_event(
            event_type,
            t_ms=t_ms,
            plan_version=self._plan_version,
            track_id=analysis.track_id,
            horizon_ms=horizon_ms,
            data=data,
            revises=self._revises,
        )

    def _beats(self, analysis: Analysis, start: int, end: int, horizon_ms: int) -> list[Event]:
        events: list[Event] = []
        for beat in analysis.beats:
            if beat.time_ms < start:
                continue
            if beat.time_ms > end:
                break
            events.append(
                self._emit(
                    analysis,
                    "beat",
                    beat.time_ms,
                    horizon_ms,
                    {
                        "bpm": analysis.bpm,
                        "beat_in_bar": beat.beat_in_bar,
                        "bar": beat.bar,
                        "phrase_bar": beat.phrase_bar,
                    },
                )
            )
        return events

    def _bars(self, analysis: Analysis, start: int, end: int, horizon_ms: int) -> list[Event]:
        events: list[Event] = []
        for index, time_ms in enumerate(analysis.downbeats_ms, start=1):
            if time_ms < start or time_ms > end:
                continue
            events.append(
                self._emit(
                    analysis,
                    "bar",
                    time_ms,
                    horizon_ms,
                    {
                        "bar": index,
                        "bpm": analysis.bpm,
                        "beats_per_bar": analysis.beats_per_bar,
                    },
                )
            )
        return events

    def _phrases(self, analysis: Analysis, start: int, end: int, horizon_ms: int) -> list[Event]:
        events: list[Event] = []
        for phrase in analysis.phrases:
            if phrase.time_ms < start or phrase.time_ms > end:
                continue
            events.append(
                self._emit(
                    analysis,
                    "phrase",
                    phrase.time_ms,
                    horizon_ms,
                    {
                        "phrase": phrase.phrase,
                        "bar": phrase.bar,
                        "bars": phrase.bars,
                        "bpm": analysis.bpm,
                    },
                )
            )
        return events

    def _sections(self, analysis: Analysis, start: int, end: int, horizon_ms: int) -> list[Event]:
        events: list[Event] = []
        for section in analysis.sections:
            if section.start_ms < start or section.start_ms > end:
                continue
            events.append(
                self._emit(
                    analysis,
                    "section",
                    section.start_ms,
                    horizon_ms,
                    {
                        "name": section.name,
                        "end_ms": section.end_ms,
                        "confidence": section.confidence,
                    },
                )
            )
        return events

    def _drops(self, analysis: Analysis, position_ms: int, horizon_ms: int) -> list[Event]:
        events: list[Event] = []
        for section in analysis.sections:
            if section.name != "drop":
                continue
            at_ms = section.start_ms
            if at_ms <= position_ms or at_ms > position_ms + horizon_ms:
                continue
            upcoming = [
                time_ms for time_ms in analysis.downbeats_ms if position_ms < time_ms <= at_ms
            ]
            bars = len(upcoming)
            if bars < 1:
                continue
            started = [time_ms for time_ms in analysis.downbeats_ms if time_ms <= position_ms]
            step_start = started[-1] if started else 0
            events.append(
                self._emit(
                    analysis,
                    "drop_in",
                    step_start,
                    horizon_ms,
                    {"bars": bars, "at_ms": at_ms, "confidence": section.confidence},
                )
            )
        return events

    def _energy(self, analysis: Analysis, start: int, end: int, horizon_ms: int) -> list[Event]:
        samples = analysis.energy
        events: list[Event] = []
        for index, sample in enumerate(samples):
            if sample.time_ms < start:
                continue
            if sample.time_ms > end:
                break
            horizon: list[dict[str, object]] = []
            for later in samples[index + 1 :]:
                delta = later.time_ms - sample.time_ms
                if delta <= 0 or delta > horizon_ms:
                    continue
                horizon.append({"in_ms": delta, "level": round(later.level, 4)})
                if len(horizon) >= MAX_ENERGY_HORIZON:
                    break
            events.append(
                self._emit(
                    analysis,
                    "energy",
                    sample.time_ms,
                    horizon_ms,
                    {"now": round(sample.level, 4), "horizon": horizon},
                )
            )
        return events


def _key(event: Event) -> tuple[object, ...]:
    data = event["data"]
    extra: object = None
    if event["type"] == "drop_in" and isinstance(data, dict):
        extra = data.get("bars")
    return (event["plan_version"], event["type"], event["t_ms"], extra)
