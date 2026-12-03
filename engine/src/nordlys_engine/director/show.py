"""Run one show: timeline in, safe DMX frames out."""

from __future__ import annotations

import threading
import time

from nordlys_engine.control.commands import ControlCommand
from nordlys_engine.control.surface import ControlSurface
from nordlys_engine.director.compile import compile_looks
from nordlys_engine.director.director import Decision, Director
from nordlys_engine.dmx.output import DmxOutput, FanoutOutput, PreviewOutput
from nordlys_engine.dmx.safety import SafetyGate, ShowSafety, bindings
from nordlys_engine.fixtures.model import ChannelKind, FixtureLibrary, PatchedFixture
from nordlys_engine.fixtures.render import render_frames
from nordlys_engine.timeline.bus import EventBus, Unsubscribe
from nordlys_engine.timeline.events import Event


class Show:
    """Director, fixture patch and safety gate around one output.

    A :class:`PreviewOutput` is always on the far side of the gate, so the
    future simulator and the WebSocket see the same bytes as the lamps.
    """

    def __init__(
        self,
        library: FixtureLibrary,
        fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture],
        output: DmxOutput,
        *,
        safety: ShowSafety | None = None,
    ) -> None:
        self.library = library
        self.fixtures = tuple(fixtures)
        self.safety = safety or ShowSafety()
        self.control = ControlSurface(self.safety)
        self.director = Director()
        self.preview = output if isinstance(output, PreviewOutput) else PreviewOutput()
        sink: DmxOutput = (
            output if isinstance(output, PreviewOutput) else FanoutOutput((output, self.preview))
        )
        self.gate = SafetyGate(sink, self.safety, bindings(self.fixtures, library))
        self.last = Decision("steady_wash", "phrase")
        self._button_hit_wall: float | None = None
        self._position_ms = 0
        self._lock = threading.Lock()
        self._unsubscribe: Unsubscribe | None = None
        self._has_smoke = any(
            library.get(fixture.profile_key).channel(ChannelKind.SMOKE) is not None
            for fixture in self.fixtures
        )

    @property
    def position_ms(self) -> int:
        return self._position_ms

    def attach(self, bus: EventBus) -> Unsubscribe:
        """Subscribe to timeline events. Returns the bus unsubscribe."""
        if self._unsubscribe is not None:
            self._unsubscribe()
        self._unsubscribe = bus.subscribe(self.ingest)
        return self._unsubscribe

    def ingest(self, event: Event) -> None:
        with self._lock:
            self.director.ingest(event)

    def apply_command(
        self, command: ControlCommand, owner: str, now: float | None = None, position_ms: int = 0
    ) -> str | None:
        """Apply a DJ command. ``strobe_limit`` is the safety setting, not a scene."""
        wall = time.monotonic() if now is None else now
        with self._lock:
            if command.name == "strobe_limit":
                if command.value is None:
                    return "strobe_limit needs a value"
                self.safety.set_max_strobe_hz(command.value)
                return None
            if command.name == "smoke" and not self._has_smoke:
                return "no smoke fixture"
            return self.control.apply(command, owner, wall, position_ms or self._position_ms)

    def release_owner(self, owner: str, now: float | None = None) -> None:
        """Drop momentary buttons owned by a client that went away."""
        wall = time.monotonic() if now is None else now
        with self._lock:
            self.control.release_owner(owner, wall)

    def render(self, position_ms: int, now: float | None = None) -> dict[int, bytes]:
        """Compile the current scene and send one safe frame per universe."""
        wall = time.monotonic() if now is None else now
        with self._lock:
            self._position_ms = position_ms
            self.control.expire(wall)
            if self.control.consume_build_release():
                bar_ms = self.director.bar_ms_at(
                    position_ms, self.control.tap_bpm, self.control.tap_anchor_ms
                )
                self._button_hit_wall = wall + bar_ms / 1000
            if self._button_hit_wall is not None and wall >= self._button_hit_wall:
                self._button_hit_wall = None
            # The hit follows the wall clock so a paused playhead cannot leave it on.
            hit_until = position_ms + 1 if self._button_hit_wall is not None else None
            requested_next = self.control.next_requested
            decision = self.director.decide(
                position_ms,
                energy_fader=self.control.energy,
                hold=self.control.hold,
                buildup=self.control.buildup,
                next_scene=requested_next,
                tap_bpm=self.control.tap_bpm,
                tap_anchor_ms=self.control.tap_anchor_ms,
                button_hit_until=hit_until,
            )
            if decision.reason == "next" and requested_next:
                self.control.next_requested = False
            self.last = decision
            looks = compile_looks(
                decision, self.director.music, self.fixtures, self.library, self.control, wall
            )
            frames = render_frames(self.fixtures, self.library, looks, position_ms, self.safety)
        self.preview.set_context(position_ms, decision.scene_id)
        self.gate.set_time_ms(position_ms)
        sent: dict[int, bytes] = {}
        for universe, data in frames.items():
            sent[universe] = self.gate.send_frame(universe, data)
        return sent

    def replace_patch(self, fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture]) -> None:
        """Use a new patch on the next frame. The output stays open."""
        with self._lock:
            self.fixtures = tuple(fixtures)
            self.gate.replace_channels(bindings(self.fixtures, self.library))
            self._has_smoke = any(
                self.library.get(fixture.profile_key).channel(ChannelKind.SMOKE) is not None
                for fixture in self.fixtures
            )

    def close(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        self.gate.close()
