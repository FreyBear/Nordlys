"""Single-deck player.

Play, pause and seek move one deck. The deck's frame counter is the master
clock. Timeline events are published after the player lock is released so
a subscriber can call back into the player.
"""

from __future__ import annotations

import array
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nordlys_engine.analysis.audio_io import load_stereo_pcm
from nordlys_engine.analysis.constants import ANALYSIS_VERSION
from nordlys_engine.analysis.errors import AudioDecodeError
from nordlys_engine.audio.backend import (
    OUTPUT_CHANNELS,
    AudioBackend,
    AudioOutputError,
    ManualBackend,
    NullBackend,
)
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.selector.choose import (
    LEVELS,
    SelectorError,
    TrackFacts,
    camelot_distance,
    choose,
    facts_from_document,
)
from nordlys_engine.timeline.bus import EventBus
from nordlys_engine.timeline.events import Event, make_event
from nordlys_engine.timeline.from_analysis import analysis_from_document, load_document
from nordlys_engine.timeline.model import Analysis
from nordlys_engine.timeline.publisher import TimelinePublisher
from nordlys_engine.transitions.mix import MixState, mix_block
from nordlys_engine.transitions.planner import TransitionError, TransitionPlan, plan_transition
from nordlys_engine.transitions.stretch import (
    playback_rate,
    resample_stereo,
    retime,
    stretch_stereo,
)

logger = logging.getLogger(__name__)

Transport = str


class PlayerError(Exception):
    """The player cannot perform the request."""


class Deck:
    """Stereo float32 frames. ``samples is None`` renders silence."""

    def __init__(
        self,
        *,
        duration_ms: int,
        sample_rate: int,
        samples: array.array[float] | None,
    ) -> None:
        if duration_ms < 0 or sample_rate <= 0:
            raise ValueError("invalid deck timing")
        self.sample_rate = sample_rate
        self._total_frames = duration_ms * sample_rate // 1000
        self.duration_ms = self._total_frames * 1000 // sample_rate
        expected = self._total_frames * OUTPUT_CHANNELS
        if samples is not None and len(samples) != expected:
            raise PlayerError(f"pcm length {len(samples)} does not match {expected} stereo samples")
        self._samples = samples
        self.frame = 0

    @property
    def position_ms(self) -> int:
        return self.frame * 1000 // self.sample_rate

    @property
    def exhausted(self) -> bool:
        return self.frame >= self._total_frames

    def seek_ms(self, position_ms: int) -> None:
        if position_ms < 0:
            position_ms = 0
        frame = min(self._total_frames, position_ms * self.sample_rate // 1000)
        self.frame = frame

    def render(self, frames: int) -> array.array[float]:
        if frames < 0:
            raise ValueError("frames must be >= 0")
        block: array.array[float] = array.array("f", [0.0] * (frames * OUTPUT_CHANNELS))
        take = min(frames, self._total_frames - self.frame)
        if take > 0 and self._samples is not None:
            start = self.frame * OUTPUT_CHANNELS
            end = start + take * OUTPUT_CHANNELS
            block[: take * OUTPUT_CHANNELS] = self._samples[start:end]
        self.frame += take
        return block


@dataclass
class _Armed:
    """A deck that is loaded but not the master clock yet."""

    analysis: Analysis
    deck: Deck
    tempo_ratio: float


class Player:
    """One deck, one analysis, one bus."""

    def __init__(
        self,
        store: LibraryStore,
        backend: AudioBackend,
        *,
        horizon_bars: int = 16,
    ) -> None:
        self._store = store
        self._backend = backend
        self.bus = EventBus()
        self._publisher = TimelinePublisher(horizon_bars=horizon_bars)
        self._lock = threading.RLock()
        self._deck: Deck | None = None
        self._analysis: Analysis | None = None
        self._incoming: _Armed | None = None
        self._extra: list[_Armed] = []
        self._plan: TransitionPlan | None = None
        self._mix: MixState | None = None
        self._level = "safe"
        self._direction = "up"
        self._genre: str | None = None
        self._manual_track: str | None = None
        self._announced: Event | None = None
        self._pending: list[Event] = []
        self._transport: Transport = "stopped"
        self._run_token = 0

    @property
    def transport(self) -> str:
        return self._transport

    @property
    def position_ms(self) -> int:
        deck = self._deck
        if deck is None:
            return 0
        return deck.position_ms

    @property
    def duration_ms(self) -> int:
        deck = self._deck
        if deck is None:
            return 0
        return deck.duration_ms

    @property
    def track_id(self) -> str:
        analysis = self._analysis
        if analysis is None:
            return ""
        return analysis.track_id

    @property
    def sample_rate(self) -> int:
        return self._backend.sample_rate

    @property
    def backend_name(self) -> str:
        return self._backend.name

    @property
    def plan_version(self) -> int:
        return self._publisher.plan_version

    @property
    def horizon_ms(self) -> int:
        return self._publisher.horizon_ms()

    @property
    def deck_count(self) -> int:
        """Loaded decks, including the one that is waiting and any queued after it."""
        return (
            (1 if self._deck is not None else 0)
            + (1 if self._incoming is not None else 0)
            + len(self._extra)
        )

    @property
    def level(self) -> str:
        return self._level

    @property
    def transition(self) -> TransitionPlan | None:
        return self._plan

    def load(self, analysis: Analysis, pcm: array.array[float] | None = None) -> None:
        """Stop, replace the deck and publish the window at position 0."""
        self._backend.stop()
        with self._lock:
            self._run_token += 1
            self._backend.sample_rate = analysis.sample_rate
            self._deck = Deck(
                duration_ms=analysis.duration_ms,
                sample_rate=analysis.sample_rate,
                samples=pcm,
            )
            self._analysis = analysis
            self._clear_queue()
            self._transport = "stopped"
            self._publisher.set_analysis(analysis)
            events = [self._state_event(), *self._publisher.collect(0)]
        self._emit(events)

    def load_track(self, track_id: str) -> None:
        """Load analysis from the store, plus stereo PCM when the audio file exists."""
        document = load_document(self._store, track_id)
        analysis = analysis_from_document(document)
        pcm = _pcm_for_document(document, analysis)
        self.load(analysis, pcm)

    def play(self) -> None:
        with self._lock:
            if self._deck is None:
                raise PlayerError("no track loaded")
            if self._transport == "playing":
                return
            if self._deck.exhausted:
                raise PlayerError("track has ended")
            self._run_token += 1
            self._transport = "playing"
            events = [self._state_event(), *self._publisher.collect(self.position_ms)]
        self._emit(events)
        self._start_output()

    def pause(self) -> None:
        with self._lock:
            if self._transport != "playing":
                return
            self._run_token += 1
            self._transport = "paused"
            event = self._state_event()
        self._backend.stop()
        self._emit([event])

    def seek(self, position_ms: int) -> None:
        if isinstance(position_ms, bool) or not isinstance(position_ms, int):
            raise PlayerError("position_ms must be an integer")
        if position_ms < 0:
            position_ms = 0
        was_playing = self._transport == "playing"
        restart = False
        if was_playing:
            with self._lock:
                self._run_token += 1
            self._backend.stop()
        with self._lock:
            deck = self._deck
            if deck is None:
                raise PlayerError("no track loaded")
            deck.seek_ms(position_ms)
            self._place_incoming()
            events = [self._state_event(), *self._pending, *self._publisher.seek(self.position_ms)]
            self._pending = []
            restart = was_playing and not deck.exhausted
            if was_playing and deck.exhausted:
                self._transport = "paused"
                events[0] = self._state_event()
            elif restart:
                self._run_token += 1
        self._emit(events)
        if restart:
            self._start_output()

    def set_level(
        self,
        level: str,
        *,
        direction: str | None = None,
        genre: str | None = None,
        track_id: str | None = None,
    ) -> None:
        """Remember how the next ``go_to_next_now`` should pick a track."""
        if level not in LEVELS:
            raise PlayerError(f"unknown level {level}")
        if direction is not None and direction not in {"up", "down"}:
            raise PlayerError("direction must be up or down")
        with self._lock:
            self._level = level
            if direction is not None:
                self._direction = direction
            self._genre = genre
            self._manual_track = track_id

    def arm_next(self, analysis: Analysis, pcm: array.array[float] | None = None) -> None:
        """Load another deck. The first one waits to mix; further decks queue behind it."""
        with self._lock:
            if self._analysis is None:
                raise PlayerError("no track loaded")
            armed = self._prepare(analysis, pcm)
            if self._incoming is None:
                self._incoming = armed
            else:
                self._extra.append(armed)

    def go_to_next_now(self) -> TransitionPlan:
        """Plan the next phrase boundary, revise the timeline, and arm the mix."""
        with self._lock:
            if self._analysis is None or self._deck is None:
                raise PlayerError("no track loaded")
            if self._plan is not None and self._deck.position_ms >= self._plan.start_ms:
                raise PlayerError("a transition is already running")
            if self._incoming is None:
                self._incoming = self._select_incoming()
            incoming = self._incoming
            distance = camelot_distance(
                self._camelot_of(self._analysis.track_id),
                self._camelot_of(incoming.analysis.track_id),
            )
            try:
                plan = plan_transition(
                    self._analysis,
                    incoming.analysis,
                    self.position_ms,
                    camelot_distance=distance,
                    tempo_ratio=incoming.tempo_ratio,
                )
            except TransitionError as exc:
                raise PlayerError(str(exc)) from exc
            self._plan = plan
            self._mix = MixState.create(self._deck.sample_rate, self._analysis.bpm, plan.kind)
            incoming.deck.seek_ms(plan.incoming_start_ms)
            version = self._publisher.revise()
            event = self._transition_event(plan, version)
            self._announced = event
            events = [event, *self._publisher.collect(self.position_ms)]
            logged = (
                version,
                plan.kind,
                self._analysis.track_id,
                plan.to_track,
                plan.start_ms,
                plan.duration_ms,
                plan.tempo_ratio,
            )
        self._emit(events)
        self._store.log_transition(
            plan_version=logged[0],
            kind=logged[1],
            from_track=logged[2],
            to_track=logged[3],
            at_ms=logged[4],
            duration_ms=logged[5],
            tempo_ratio=logged[6],
        )
        return plan

    def revise_plan(self) -> int:
        """Increase ``plan_version`` and publish the current window again."""
        with self._lock:
            version = self._publisher.revise()
            events = self._publisher.collect(self.position_ms) if self._analysis else []
        self._emit(events)
        return version

    def publish_clock(self) -> None:
        """Publish a transport snapshot. The server uses this as a UI tick."""
        if self._transport != "playing":
            return
        with self._lock:
            event = self._state_event()
        self._emit([event])

    def snapshot(self) -> list[Event]:
        """State plus the current look-ahead window, for a client that just connected."""
        with self._lock:
            musical = self._publisher.preview(self.position_ms) if self._analysis else []
            events = [self._state_event(), *musical]
            if self._announced is not None and self._plan is not None:
                events.append(self._announced)
            return events

    def pump(self, frames: int) -> None:
        """Step the manual backend. Tests use this instead of sleeping."""
        backend = self._backend
        if not isinstance(backend, ManualBackend):
            raise PlayerError("pump() is only available on the manual backend")
        backend.pump(frames)

    def close(self) -> None:
        with self._lock:
            self._run_token += 1
            self._transport = "stopped"
            self._clear_queue()
        self._backend.stop()

    def _start_output(self) -> None:
        try:
            self._backend.start(self._on_frames)
        except AudioOutputError:
            if self._backend.name == "null":
                raise
            logger.warning(
                "audio backend %s failed; using null output", self._backend.name, exc_info=True
            )
            rate = self._backend.sample_rate
            self._backend.stop()
            self._backend = NullBackend(rate)
            self._backend.start(self._on_frames)

    def _on_frames(self, frames: int) -> array.array[float]:
        stop_token: int | None = None
        with self._lock:
            deck = self._deck
            if deck is None or self._transport != "playing":
                return _silence(frames)
            block = self._render_locked(frames)
            deck = self._deck
            events = [*self._pending]
            self._pending = []
            if deck is not None:
                events.extend(self._publisher.collect(deck.position_ms))
            if deck is not None and deck.exhausted:
                self._transport = "paused"
                events.append(self._state_event())
                stop_token = self._run_token
        self._emit(events)
        if stop_token is not None:
            self._request_stop(stop_token)
        return block

    def _request_stop(self, token: int) -> None:
        def finish() -> None:
            if self._run_token != token:
                return
            self._backend.stop()

        threading.Thread(target=finish, name="nordlys-audio-stop", daemon=True).start()

    def _render_locked(self, frames: int) -> array.array[float]:
        deck = self._deck
        if deck is None:
            return _silence(frames)
        plan = self._plan
        incoming = self._incoming
        mix = self._mix
        if plan is None or incoming is None or mix is None:
            return deck.render(frames)
        rate = deck.sample_rate
        start = plan.start_ms * rate // 1000
        end = (plan.start_ms + plan.duration_ms) * rate // 1000
        if end <= start:
            end = start + 1
        parts: list[array.array[float]] = []
        left = frames
        while left > 0:
            deck = self._deck
            if deck is None:
                parts.append(_silence(left))
                break
            pos = deck.frame
            if pos >= end:
                self._complete_transition()
                follower = self._deck
                parts.append(follower.render(left) if follower is not None else _silence(left))
                break
            if pos + left <= start:
                parts.append(deck.render(left))
                break
            if pos < start:
                take = start - pos
                before = deck.frame
                parts.append(deck.render(take))
                left -= take
                if deck.frame == before:
                    break
                continue
            take = min(left, end - pos)
            before = deck.frame
            outgoing = deck.render(take)
            incoming_block = incoming.deck.render(take)
            if deck.frame == before:
                parts.append(outgoing)
                break
            advanced = deck.frame - before
            mixed = mix_block(
                _to_stereo(outgoing),
                _to_stereo(incoming_block),
                kind=plan.kind,
                into_sample=before - start,
                total_samples=max(1, end - start),
                state=mix,
            )
            parts.append(_to_block(mixed))
            left -= advanced
            if deck.frame >= end:
                self._complete_transition()
                if left > 0:
                    follower = self._deck
                    parts.append(follower.render(left) if follower is not None else _silence(left))
                break
        return _concat(parts)

    def _place_incoming(self) -> None:
        plan = self._plan
        incoming = self._incoming
        deck = self._deck
        if plan is None or incoming is None or deck is None:
            return
        elapsed = deck.position_ms - plan.start_ms
        if elapsed >= plan.duration_ms:
            self._complete_transition()
            return
        if elapsed > 0:
            incoming.deck.seek_ms(plan.incoming_start_ms + elapsed)
        else:
            incoming.deck.seek_ms(plan.incoming_start_ms)

    def _complete_transition(self) -> None:
        incoming = self._incoming
        if incoming is None or self._deck is None:
            self._plan = None
            self._mix = None
            return
        previous = self._analysis.track_id if self._analysis is not None else ""
        self._deck = incoming.deck
        self._analysis = incoming.analysis
        self._incoming = self._extra.pop(0) if self._extra else None
        self._plan = None
        self._mix = None
        self._announced = None
        self._publisher.set_analysis(incoming.analysis)
        version = self._publisher.revise()
        self._pending.append(
            make_event(
                "track_change",
                t_ms=self.position_ms,
                plan_version=version,
                track_id=incoming.analysis.track_id,
                horizon_ms=self._publisher.horizon_ms(),
                data={"from_track": previous, "to_track": incoming.analysis.track_id},
                revises=version - 1,
            )
        )
        self._pending.append(self._state_event())

    def _prepare(self, analysis: Analysis, pcm: array.array[float] | None) -> _Armed:
        current = self._analysis
        if current is None or self._deck is None:
            raise PlayerError("no track loaded")
        rate = self._deck.sample_rate
        ratio = playback_rate(analysis.bpm, current.bpm)
        block, duration_ms = _match_audio(analysis, pcm, rate, ratio)
        retimed = retime(analysis, duration_ms=duration_ms, sample_rate=rate)
        deck = Deck(duration_ms=retimed.duration_ms, sample_rate=rate, samples=block)
        return _Armed(retimed, deck, ratio)

    def _select_incoming(self) -> _Armed:
        current = self._analysis
        if current is None:
            raise PlayerError("no track loaded")
        documents = self._store.list_documents(ANALYSIS_VERSION)
        library = []
        current_facts = _facts(current)
        for document in documents:
            try:
                facts = facts_from_document(document)
            except SelectorError:
                continue
            if facts.track_id == current.track_id:
                current_facts = facts
            library.append((facts, document))
        try:
            choice = choose(
                current_facts,
                [facts for facts, _document in library],
                self._level,
                direction=self._direction,
                genre=self._genre,
                track_id=self._manual_track,
            )
        except SelectorError as exc:
            raise PlayerError(str(exc)) from exc
        document = next(doc for facts, doc in library if facts.track_id == choice.track_id)
        analysis = analysis_from_document(document)
        pcm = _pcm_for_document(document, analysis)
        return self._prepare(analysis, pcm)

    def _transition_event(self, plan: TransitionPlan, version: int) -> Event:
        remaining = max(0, plan.start_ms - self.position_ms)
        return make_event(
            "transition_in",
            t_ms=self.position_ms,
            plan_version=version,
            track_id=self.track_id,
            horizon_ms=self._publisher.horizon_ms(),
            data={
                "kind": plan.kind,
                "seconds": remaining / 1000,
                "at_ms": plan.start_ms,
                "duration_ms": plan.duration_ms,
                "to_track": plan.to_track,
                "to_energy": round(plan.to_energy, 4),
            },
            revises=version - 1,
        )

    def _camelot_of(self, track_id: str) -> str | None:
        if not track_id:
            return None
        for document in self._store.list_documents(ANALYSIS_VERSION):
            try:
                facts = facts_from_document(document)
            except SelectorError:
                continue
            if facts.track_id == track_id:
                return facts.camelot
        return None

    def _clear_queue(self) -> None:
        self._incoming = None
        self._extra = []
        self._plan = None
        self._mix = None
        self._announced = None

    def _state_event(self) -> Event:
        return make_event(
            "state",
            t_ms=self.position_ms,
            plan_version=self._publisher.plan_version,
            track_id=self.track_id,
            horizon_ms=self._publisher.horizon_ms(),
            data={"transport": self._transport, "position_ms": self.position_ms},
            revises=None if self._publisher.plan_version == 1 else self._publisher.plan_version - 1,
        )

    def _emit(self, events: list[Event]) -> None:
        for event in events:
            self.bus.publish(event)


def _silence(frames: int) -> array.array[float]:
    return array.array("f", [0.0] * (frames * OUTPUT_CHANNELS))


def _facts(analysis: Analysis) -> TrackFacts:
    if analysis.energy:
        level = sum(mark.level for mark in analysis.energy) / len(analysis.energy)
    else:
        level = 0.5
    section = analysis.sections[0].name if analysis.sections else "intro"
    return TrackFacts(
        track_id=analysis.track_id,
        bpm=analysis.bpm if analysis.bpm > 0 else 1.0,
        camelot=None,
        energy=min(1.0, max(0.0, level)),
        section=section,
    )


def _match_audio(
    analysis: Analysis,
    pcm: array.array[float] | None,
    rate: int,
    ratio: float,
) -> tuple[array.array[float] | None, int]:
    if pcm is None:
        duration_ms = (
            int(round(analysis.duration_ms / ratio)) if ratio > 0 else analysis.duration_ms
        )
        return None, max(0, duration_ms)
    stereo = _to_stereo(pcm)
    if analysis.sample_rate != rate:
        stereo = resample_stereo(stereo, analysis.sample_rate, rate)
    stereo = stretch_stereo(stereo, rate, ratio)
    frames = int(stereo.shape[0])
    duration_ms = frames * 1000 // rate
    keep = duration_ms * rate // 1000
    return _to_block(stereo[:keep]), duration_ms


def _to_stereo(block: array.array[float]) -> np.ndarray:
    if len(block) % OUTPUT_CHANNELS:
        raise PlayerError("audio block is not stereo")
    data = np.array(block, dtype=np.float32)
    return data.reshape(-1, OUTPUT_CHANNELS)


def _to_block(stereo: np.ndarray) -> array.array[float]:
    flat = np.ascontiguousarray(stereo, dtype=np.float32).reshape(-1)
    buf: array.array[float] = array.array("f")
    buf.frombytes(flat.tobytes())
    return buf


def _pcm_for_document(document: dict[str, object], analysis: Analysis) -> array.array[float] | None:
    raw_path = document.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        return None
    path = Path(raw_path)
    if not path.is_file():
        return None
    total_frames = analysis.duration_ms * analysis.sample_rate // 1000
    try:
        return load_stereo_pcm(path, analysis.sample_rate, total_frames)
    except AudioDecodeError:
        logger.warning("could not decode playback audio for %s; playing silence", path)
        return None


def _concat(parts: list[array.array[float]]) -> array.array[float]:
    out: array.array[float] = array.array("f")
    for part in parts:
        out.extend(part)
    return out
