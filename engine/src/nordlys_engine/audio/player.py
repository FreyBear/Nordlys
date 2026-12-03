"""Single-deck player.

Play, pause and seek move one deck. The deck's frame counter is the master
clock. Timeline events are published after the player lock is released so
a subscriber can call back into the player.
"""

from __future__ import annotations

import array
import logging
import threading

from nordlys_engine.audio.backend import (
    OUTPUT_CHANNELS,
    AudioBackend,
    AudioOutputError,
    ManualBackend,
    NullBackend,
)
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.timeline.bus import EventBus
from nordlys_engine.timeline.events import Event, make_event
from nordlys_engine.timeline.from_analysis import analysis_from_document, load_document
from nordlys_engine.timeline.model import Analysis
from nordlys_engine.timeline.publisher import TimelinePublisher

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
            self._transport = "stopped"
            self._publisher.set_analysis(analysis)
            events = [self._state_event(), *self._publisher.collect(0)]
        self._emit(events)

    def load_track(self, track_id: str) -> None:
        """Load analysis from the store and play silence of that duration."""
        self.load(analysis_from_document(load_document(self._store, track_id)), None)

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
            events = [self._state_event(), *self._publisher.seek(self.position_ms)]
            restart = was_playing and not deck.exhausted
            if was_playing and deck.exhausted:
                self._transport = "paused"
                events[0] = self._state_event()
            elif restart:
                self._run_token += 1
        self._emit(events)
        if restart:
            self._start_output()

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
            return [self._state_event(), *musical]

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
            block = deck.render(frames)
            events = self._publisher.collect(deck.position_ms)
            if deck.exhausted:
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
