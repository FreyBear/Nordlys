"""Transitions land on phrase boundaries and do not click."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from nordlys_engine.audio.backend import ManualBackend
from nordlys_engine.audio.player import Player
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.timeline.from_analysis import analysis_from_document
from nordlys_engine.timeline.model import Analysis, PhraseMark, SectionMark
from nordlys_engine.transitions import (
    MixState,
    mix_block,
    plan_transition,
    playback_rate,
    stretch_stereo,
)
from tests.documents import regular_document

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "docs" / "schemas" / "timeline-0.1.schema.json"
RATE = 48_000


def test_plans_use_the_next_phrase_and_a_drop_is_a_cut() -> None:
    current = analysis_from_document(regular_document())
    other = analysis_from_document(regular_document(drop_bar=9))
    phrases = {phrase.time_ms for phrase in current.phrases}
    upcoming = plan_transition(current, other, 1_000)
    assert upcoming.start_ms in phrases
    assert upcoming.start_ms == 16_000
    assert upcoming.kind == "crossfade"
    assert upcoming.start_ms > 1_000

    on_drop = plan_transition(current, other, 31_000)
    assert on_drop.kind == "cut"
    assert on_drop.start_ms == 32_000
    assert on_drop.start_ms in phrases

    outro = _phrase_track("outro")
    echo = plan_transition(outro, outro, 1_000)
    assert echo.kind == "echo_out"
    assert echo.start_ms == 16_000

    swapped = plan_transition(
        _phrase_track("buildup"), _phrase_track("intro"), 1_000, camelot_distance=1
    )
    assert swapped.kind == "bass_swap"
    assert swapped.start_ms == 16_000


def test_go_to_next_revises_the_timeline_on_a_phrase(tmp_path: Path) -> None:
    current = analysis_from_document(regular_document())
    nxt = analysis_from_document(regular_document(drop_bar=9))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    seen: list[dict[str, object]] = []
    with LibraryStore(tmp_path / "library.sqlite") as store:
        player = Player(store, ManualBackend(current.sample_rate))
        player.bus.subscribe(seen.append)
        player.load(current, None)
        player.arm_next(nxt, None)
        assert player.deck_count == 2
        player.arm_next(analysis_from_document(regular_document(drop_bar=25)), None)
        assert player.deck_count == 3
        player.seek(1_000)
        plan = player.go_to_next_now()
        transitions = [event for event in seen if event["type"] == "transition_in"]
        assert transitions
        event = transitions[-1]
        validator.validate(event)
        assert event["plan_version"] == 2
        assert event["revises"] == 1
        data = event["data"]
        assert isinstance(data, dict)
        assert data["at_ms"] == plan.start_ms
        assert plan.start_ms in {phrase.time_ms for phrase in current.phrases}
        assert data["seconds"] == (plan.start_ms - 1_000) / 1000
        assert store.transition_count() == 1
        player.close()


def test_transition_audio_has_no_click() -> None:
    left = _tone(440.0, 0.25)
    right = _tone(554.0, 0.25)
    same = _tone(440.0, 0.25)
    for kind in ("crossfade", "bass_swap", "echo_out", "cut"):
        mixed = _render(kind, left, right)
        assert np.isfinite(mixed).all()
        assert float(np.max(np.abs(mixed))) < 1.0
        limit = float(np.max(np.abs(np.diff(left, axis=0)))) + float(
            np.max(np.abs(np.diff(right, axis=0)))
        )
        assert float(np.max(np.abs(np.diff(mixed, axis=0)))) <= limit + 0.08
    # Equal-power of one tone is that tone times cos+sin, which peaks at sqrt(2).
    identical = _render("crossfade", same, same.copy())
    assert abs(float(identical[0, 0]) - float(same[0, 0])) < 1e-4
    assert abs(float(identical[-1, 0]) - float(same[-1, 0])) < 1e-3
    assert float(np.max(np.abs(identical))) <= 0.4 * 2**0.5 + 0.02
    cut = _render("cut", left, right)
    ramp = int(RATE * 0.008)
    assert float(np.max(np.abs(cut[0] - left[0]))) < 1e-4
    assert float(np.max(np.abs(cut[ramp + 8] - right[ramp + 8]))) < 0.05


def test_library_v1_grows_a_transition_log(tmp_path: Path) -> None:
    path = tmp_path / "library.sqlite"
    store = LibraryStore(path)
    store.close()
    connection = sqlite3.connect(path)
    connection.execute("DROP TABLE transitions_log")
    connection.execute("UPDATE schema_meta SET value = '1' WHERE key = 'schema_version'")
    connection.commit()
    connection.close()
    reopened = LibraryStore(path)
    reopened.log_transition(
        plan_version=2,
        kind="crossfade",
        from_track="hash:a",
        to_track="hash:b",
        at_ms=16_000,
        duration_ms=8_000,
        tempo_ratio=1.0,
    )
    assert reopened.transition_count() == 1
    reopened.close()


def test_time_stretch_changes_length_and_keeps_pitch() -> None:
    assert abs(playback_rate(124.0, 120.0) - (120.0 / 124.0)) < 1e-9
    assert playback_rate(140.0, 120.0) == 1.0
    tone = _tone(440.0, 1.0)
    slower = stretch_stereo(tone, RATE, 0.95)
    ratio = slower.shape[0] / tone.shape[0]
    assert abs(ratio - (1.0 / 0.95)) < 0.05
    assert abs(_crossing_rate(slower[:, 0]) - _crossing_rate(tone[:, 0])) < 80.0


def _phrase_track(name: str) -> Analysis:
    return Analysis(
        track_id=f"hash:{name}",
        title="",
        duration_ms=32_000,
        sample_rate=RATE,
        channels=2,
        analysis_version="phase1-1",
        bpm=120.0,
        beats_per_bar=4,
        phrase_bars=8,
        beats=(),
        downbeats_ms=(),
        phrases=(PhraseMark(0, 1, 1, 8), PhraseMark(16_000, 2, 9, 8)),
        sections=(SectionMark(16_000, 32_000, name, 1.0),),
        energy=(),
    )


def _tone(frequency: float, seconds: float) -> np.ndarray:
    frames = int(seconds * RATE)
    time = np.arange(frames, dtype=np.float32) / RATE
    wave = (0.4 * np.sin(2.0 * np.pi * frequency * time)).astype(np.float32)
    return np.column_stack((wave, wave))


def _render(kind: str, left: np.ndarray, right: np.ndarray) -> np.ndarray:
    state = MixState.create(RATE, 120.0, kind)
    parts: list[np.ndarray] = []
    cursor = 0
    block = RATE // 100
    while cursor < left.shape[0]:
        take = min(block, left.shape[0] - cursor)
        parts.append(
            mix_block(
                left[cursor : cursor + take],
                right[cursor : cursor + take],
                kind=kind,
                into_sample=cursor,
                total_samples=left.shape[0],
                state=state,
            )
        )
        cursor += take
    return np.concatenate(parts)


def _crossing_rate(channel: np.ndarray) -> float:
    signs = np.sign(channel)
    signs[signs == 0] = 1
    flips = int(np.count_nonzero(np.diff(signs)))
    return flips / (channel.size / RATE)
