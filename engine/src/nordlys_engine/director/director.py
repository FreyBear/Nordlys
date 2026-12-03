"""Choose a scene from the timeline.

Phrase boundaries rotate the performance scenes. A known ``drop_in`` schedules
a build-up, a one-beat blackout and a hit on the drop. Recent scenes are
skipped so the same look does not repeat immediately.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from nordlys_engine.director.scenes import AUTOMATIC_SCENES, SceneSpec
from nordlys_engine.timeline.events import SCHEMA, Event

MEMORY = 3
BUILD_BARS = 8


@dataclass(frozen=True)
class Decision:
    """The scene in force at one playhead position, and why.

    During a song transition ``blend`` moves from 0 to 1 and
    ``incoming_scene_id`` is the look being mixed in.
    """

    scene_id: str
    reason: str
    blend: float = 0.0
    incoming_scene_id: str | None = None


@dataclass(frozen=True)
class Music:
    """Musical position used to compile a scene. All times are milliseconds."""

    position_ms: int
    bpm: float
    beat_ms: int
    bar_ms: int
    beat_in_bar: int
    bar: int
    phrase: int
    phrase_progress: float
    beat_phase: float
    beat_index: int
    energy: float


@dataclass
class _Beat:
    time_ms: int
    beat_in_bar: int
    bar: int


@dataclass
class _Phrase:
    time_ms: int
    phrase: int
    bars: int


@dataclass
class _Transition:
    at_ms: int
    duration_ms: int
    to_energy: float
    incoming_scene: str | None = None


class Director:
    """Holds the look-ahead it has seen and picks a scene for a playhead."""

    def __init__(self, *, memory: int = MEMORY) -> None:
        if memory < 1:
            raise ValueError("memory must be positive")
        self._memory = memory
        self._bpm = 120.0
        self._beats_per_bar = 4
        self._beats: dict[int, _Beat] = {}
        self._phrases: dict[int, _Phrase] = {}
        self._energy: dict[int, float] = {}
        self._drops: set[int] = set()
        self._scene_id: str | None = None
        self._transition: _Transition | None = None
        self._phrase = -1
        self._locked_phrase: int | None = None
        self._recent: tuple[str, ...] = ()
        self.music = Music(0, 120.0, 500, 2000, 1, 1, 0, 0.0, 0.0, 0, 0.5)

    @property
    def scene_id(self) -> str | None:
        return self._scene_id

    @property
    def recent(self) -> tuple[str, ...]:
        return self._recent

    def ingest(self, event: Event) -> None:
        """Remember one timeline event. Future events are stored, not acted on."""
        if event.get("schema") != SCHEMA:
            return
        data = event.get("data")
        happened = event.get("t_ms")
        kind = event.get("type")
        if (
            not isinstance(data, dict)
            or isinstance(happened, bool)
            or not isinstance(happened, int)
        ):
            return
        if not isinstance(kind, str):
            return
        if kind == "beat":
            self._bpm = _number(data.get("bpm"), self._bpm)
            self._beats[happened] = _Beat(
                happened,
                _int(data.get("beat_in_bar"), 1),
                _int(data.get("bar"), 1),
            )
        elif kind == "bar":
            self._bpm = _number(data.get("bpm"), self._bpm)
            self._beats_per_bar = max(1, _int(data.get("beats_per_bar"), self._beats_per_bar))
        elif kind == "phrase":
            self._phrases[happened] = _Phrase(
                happened,
                _int(data.get("phrase"), 0),
                max(1, _int(data.get("bars"), 8)),
            )
        elif kind == "drop_in":
            at_ms = data.get("at_ms")
            if not isinstance(at_ms, bool) and isinstance(at_ms, int):
                self._drops.add(at_ms)
        elif kind == "section" and data.get("name") == "drop":
            self._drops.add(happened)
        elif kind == "energy":
            self._energy[happened] = min(1.0, max(0.0, _number(data.get("now"), 0.5)))
        elif kind == "transition_in":
            at_ms = data.get("at_ms")
            duration_ms = data.get("duration_ms")
            if (
                not isinstance(at_ms, bool)
                and isinstance(at_ms, int)
                and not isinstance(duration_ms, bool)
                and isinstance(duration_ms, int)
                and duration_ms > 0
            ):
                self._transition = _Transition(
                    at_ms,
                    duration_ms,
                    min(1.0, max(0.0, _number(data.get("to_energy"), 0.5))),
                )
        elif kind == "track_change":
            self._transition = None
            self._beats.clear()
            self._phrases.clear()
            self._energy.clear()
            self._drops.clear()
            self._phrase = -1
            self._locked_phrase = None

    def bar_ms_at(self, position_ms: int, tap_bpm: float | None, tap_anchor_ms: int | None) -> int:
        """Bar length at this playhead, including a tap-tempo override."""
        return self._music_at(position_ms, tap_bpm, tap_anchor_ms).bar_ms

    def decide(
        self,
        position_ms: int,
        *,
        energy_fader: float,
        hold: bool,
        buildup: bool,
        next_scene: bool,
        tap_bpm: float | None,
        tap_anchor_ms: int | None,
        button_hit_until: int | None,
    ) -> Decision:
        """Scene for ``position_ms``. ``next_scene`` is consumed by the caller."""
        self.music = self._music_at(position_ms, tap_bpm, tap_anchor_ms)
        if buildup:
            return Decision("build_ramp", "button_build")
        if button_hit_until is not None and position_ms < button_hit_until:
            return Decision("drop_hit", "button_hit")
        blending = self._blending(position_ms)
        if blending is not None:
            if hold and self._scene_id is not None:
                return Decision(self._scene_id, "hold")
            return blending
        drop = self._covering_drop(position_ms)
        if drop is not None:
            if drop <= position_ms < drop + self.music.bar_ms:
                return Decision("drop_hit", "hit")
            if drop - self.music.beat_ms <= position_ms < drop:
                return Decision("blackout", "blackout")
            if drop - BUILD_BARS * self.music.bar_ms <= position_ms < drop:
                return Decision("build_ramp", "buildup")
        if hold and self._scene_id is not None:
            return Decision(self._scene_id, "hold")
        phrase = self.music.phrase
        if next_scene:
            chosen = self._choose(energy_fader, avoid=self._scene_id)
            self._adopt(chosen, phrase, lock=True)
            return Decision(chosen, "next")
        if self._locked_phrase == phrase and self._scene_id is not None:
            return Decision(self._scene_id, "next")
        if self._scene_id is None or phrase != self._phrase:
            chosen = self._choose(energy_fader, avoid=None)
            self._adopt(chosen, phrase, lock=False)
            return Decision(chosen, "phrase")
        return Decision(self._scene_id, "phrase")

    def _blending(self, position_ms: int) -> Decision | None:
        window = self._transition
        if window is None:
            return None
        if position_ms >= window.at_ms + window.duration_ms:
            if window.incoming_scene is not None:
                self._scene_id = window.incoming_scene
                self._phrase = self.music.phrase
            self._transition = None
            return None
        if position_ms < window.at_ms:
            return None
        if self._scene_id is None:
            self._scene_id = self._choose(0.5, avoid=None)
        if window.incoming_scene is None:
            window.incoming_scene = self._scene_for_energy(window.to_energy)
        blend = (position_ms - window.at_ms) / window.duration_ms
        return Decision(
            self._scene_id,
            "transition",
            blend=min(1.0, max(0.0, blend)),
            incoming_scene_id=window.incoming_scene,
        )

    def _scene_for_energy(self, energy: float) -> str:
        saved = self.music
        self.music = replace(saved, energy=energy)
        try:
            return self._choose(0.5, avoid=self._scene_id)
        finally:
            self.music = saved

    def _adopt(self, scene_id: str, phrase: int, *, lock: bool) -> None:
        if scene_id != self._scene_id:
            self._recent = (scene_id, *[item for item in self._recent if item != scene_id])[:8]
        self._scene_id = scene_id
        self._phrase = phrase
        self._locked_phrase = phrase if lock else None

    def _choose(self, energy_fader: float, *, avoid: str | None) -> str:
        target = min(1.0, max(0.0, self.music.energy + (energy_fader - 0.5)))
        blocked = set(self._recent[: self._memory])
        if avoid is not None:
            blocked.add(avoid)
        pool = [scene for scene in AUTOMATIC_SCENES if scene.id not in blocked]
        if not pool:
            pool = [scene for scene in AUTOMATIC_SCENES if scene.id != avoid] or list(
                AUTOMATIC_SCENES
            )
        pool.sort(key=lambda scene: (-_fit(scene, target), scene.id))
        return pool[0].id

    def _covering_drop(self, position_ms: int) -> int | None:
        bar_ms = self.music.bar_ms
        window = BUILD_BARS * bar_ms
        hits = [drop for drop in self._drops if drop - window <= position_ms < drop + bar_ms]
        if not hits:
            return None
        return min(
            hits, key=lambda drop: (0 if drop >= position_ms else 1, abs(drop - position_ms))
        )

    def _music_at(
        self, position_ms: int, tap_bpm: float | None, tap_anchor_ms: int | None
    ) -> Music:
        bpm = tap_bpm if tap_bpm is not None and tap_bpm > 0 else self._bpm
        beat_ms = max(1, round(60_000 / bpm))
        bar_ms = beat_ms * self._beats_per_bar
        if tap_bpm is not None and tap_anchor_ms is not None and tap_bpm > 0:
            elapsed = position_ms - tap_anchor_ms
            beat_index = elapsed // beat_ms
            beat_phase = (elapsed % beat_ms) / beat_ms if elapsed >= 0 else 0.0
            beat_in_bar = (abs(beat_index) % self._beats_per_bar) + 1
            bar = (abs(beat_index) // self._beats_per_bar) + 1
        else:
            beat = self._latest(self._beats, position_ms)
            if beat is None:
                beat_index = position_ms // beat_ms
                beat_phase = (position_ms % beat_ms) / beat_ms
                beat_in_bar = (beat_index % self._beats_per_bar) + 1
                bar = beat_index // self._beats_per_bar + 1
            else:
                delta = max(0, int((position_ms - beat.time_ms) / beat_ms))
                beat_in_bar = ((beat.beat_in_bar - 1 + delta) % self._beats_per_bar) + 1
                bar = beat.bar + (beat.beat_in_bar - 1 + delta) // self._beats_per_bar
                beat_index = max(0, position_ms // beat_ms)
                into = position_ms - beat.time_ms - delta * beat_ms
                beat_phase = min(0.999, max(0.0, into / beat_ms))
        phrase, progress = self._phrase_at(position_ms, bar_ms)
        return Music(
            position_ms=position_ms,
            bpm=bpm,
            beat_ms=beat_ms,
            bar_ms=bar_ms,
            beat_in_bar=beat_in_bar,
            bar=bar,
            phrase=phrase,
            phrase_progress=progress,
            beat_phase=beat_phase,
            beat_index=int(beat_index),
            energy=self._energy_at(position_ms),
        )

    def _phrase_at(self, position_ms: int, bar_ms: int) -> tuple[int, float]:
        phrase = self._latest(self._phrases, position_ms)
        if phrase is None:
            return 0, 0.0
        later = [item.time_ms for item in self._phrases.values() if item.time_ms > phrase.time_ms]
        end = min(later) if later else phrase.time_ms + phrase.bars * bar_ms
        span = max(1, end - phrase.time_ms)
        progress = min(1.0, max(0.0, (position_ms - phrase.time_ms) / span))
        return phrase.phrase, progress

    def _energy_at(self, position_ms: int) -> float:
        if not self._energy:
            return 0.5
        known = [time_ms for time_ms in self._energy if time_ms <= position_ms]
        if not known:
            return 0.5
        return self._energy[max(known)]

    def _latest[T](self, items: dict[int, T], position_ms: int) -> T | None:
        known = [time_ms for time_ms in items if time_ms <= position_ms]
        if not known:
            return None
        return items[max(known)]


def _fit(scene: SceneSpec, target: float) -> float:
    if scene.energy_min <= target <= scene.energy_max:
        middle = (scene.energy_min + scene.energy_max) / 2
        return 1.0 - abs(middle - target)
    edge = scene.energy_min if target < scene.energy_min else scene.energy_max
    return -abs(target - edge)


def _number(value: object, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


def _int(value: object, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value
