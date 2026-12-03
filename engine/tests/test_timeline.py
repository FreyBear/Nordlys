"""Timeline events match a synthetic analysis and the JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from nordlys_engine.audio.backend import ManualBackend
from nordlys_engine.audio.player import Player
from nordlys_engine.library.model import bar_duration_ms
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.library.synthetic import build_synthetic_analysis
from nordlys_engine.timeline.bus import EventBus
from nordlys_engine.timeline.events import SCHEMA
from nordlys_engine.timeline.publisher import TimelinePublisher

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "docs" / "schemas" / "timeline-0.1.schema.json"


def payload(event: dict[str, object]) -> dict[str, object]:
    data = event["data"]
    assert isinstance(data, dict)
    return {str(key): value for key, value in data.items()}


def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def test_schema_document_is_timeline_0_1() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$id"] == "timeline/0.1"
    assert schema["properties"]["schema"]["const"] == SCHEMA


def test_store_round_trip(tmp_path: Path) -> None:
    analysis = build_synthetic_analysis(bpm=126.0, bars=8, drop_bar=5, phrase_bars=4)
    with LibraryStore(tmp_path / "library.sqlite") as store:
        store.save_analysis(analysis, content_hash="abc")
        loaded = store.load_analysis(analysis.track_id)
    assert loaded == analysis


def test_integer_grid_stays_within_half_a_millisecond() -> None:
    analysis = build_synthetic_analysis(bpm=126.0, bars=8, drop_bar=5, phrase_bars=4)
    for index, beat in enumerate(analysis.beats):
        ideal = index * 60_000 / 126.0
        assert beat.time_ms == round(ideal)
        assert abs(beat.time_ms - ideal) <= 0.5


def test_events_match_analysis_and_schema(tmp_path: Path) -> None:
    analysis = build_synthetic_analysis()
    validator = _validator()
    with LibraryStore(tmp_path / "library.sqlite") as store:
        store.save_analysis(analysis)
        player = Player(store, ManualBackend(), horizon_bars=16)
        seen: list[dict[str, object]] = []
        player.bus.subscribe(seen.append)
        player.load_track(analysis.track_id)

    by_type: dict[str, list[dict[str, object]]] = {}
    for event in seen:
        validator.validate(event)
        assert event["schema"] == "timeline/0.1"
        assert event["plan_version"] == 1
        assert event["track_id"] == analysis.track_id
        assert event["horizon_ms"] == 16 * bar_duration_ms(120.0, 4)
        by_type.setdefault(str(event["type"]), []).append(event)

    horizon = 32_000
    expected_beats = [beat for beat in analysis.beats if beat.time_ms <= horizon]
    beats = by_type["beat"]
    assert [event["t_ms"] for event in beats] == [beat.time_ms for beat in expected_beats]
    first = beats[0]["data"]
    assert first == {"bpm": 120.0, "beat_in_bar": 1, "bar": 1, "phrase_bar": 1}
    beat_at_1500 = next(event for event in beats if event["t_ms"] == 1500)
    assert beat_at_1500["data"] == {"bpm": 120.0, "beat_in_bar": 4, "bar": 1, "phrase_bar": 1}
    beat_at_2000 = next(event for event in beats if event["t_ms"] == 2000)
    assert beat_at_2000["data"] == {"bpm": 120.0, "beat_in_bar": 1, "bar": 2, "phrase_bar": 2}

    bars = by_type["bar"]
    assert [event["t_ms"] for event in bars] == [
        beat.time_ms for beat in expected_beats if beat.beat_in_bar == 1
    ]
    assert bars[1]["data"] == {"bar": 2, "bpm": 120.0, "beats_per_bar": 4}

    phrases = by_type["phrase"]
    assert [event["t_ms"] for event in phrases] == [0, 16_000, 32_000]
    assert phrases[1]["data"] == {"phrase": 2, "bar": 9, "bars": 8, "bpm": 120.0}

    sections = {str(payload(event)["name"]): event for event in by_type["section"]}
    assert sections["intro"]["t_ms"] == 0
    assert sections["buildup"]["t_ms"] == 16_000
    assert sections["drop"]["t_ms"] == 32_000
    assert "outro" not in sections

    drops = by_type["drop_in"]
    assert len(drops) == 1
    assert drops[0]["t_ms"] == 0
    assert drops[0]["data"] == {"bars": 16, "at_ms": 32_000, "confidence": 1.0}

    energy = by_type["energy"]
    assert energy[0]["t_ms"] == 0
    assert payload(energy[0])["now"] == 0.2
    horizon_points = payload(energy[0])["horizon"]
    assert isinstance(horizon_points, list)
    assert {"in_ms": 16_000, "level": 0.2} in horizon_points
    drop_energy = next(event for event in energy if event["t_ms"] == 32_000)
    assert payload(drop_energy)["now"] == 1.0


def test_drop_in_counts_down_and_stays_inside_the_horizon(tmp_path: Path) -> None:
    analysis = build_synthetic_analysis()
    with LibraryStore(tmp_path / "library.sqlite") as store:
        store.save_analysis(analysis)
        player = Player(store, ManualBackend(), horizon_bars=8)
        seen: list[dict[str, object]] = []
        player.bus.subscribe(seen.append)
        player.load(analysis)
        assert [event for event in seen if event["type"] == "drop_in"] == []

        seen.clear()
        player.seek(16_000)
        drops = [event for event in seen if event["type"] == "drop_in"]
        assert len(drops) == 1
        assert drops[0]["data"] == {"bars": 8, "at_ms": 32_000, "confidence": 1.0}
        assert drops[0]["t_ms"] == 16_000

        seen.clear()
        player.play()
        player.pump(48_000 * 2)
        later = [event for event in seen if event["type"] == "drop_in"]
        assert len(later) == 1
        assert payload(later[0])["bars"] == 7
        assert payload(later[0])["at_ms"] == 32_000
        assert later[0]["t_ms"] == 18_000


def test_seek_republishes_and_revision_marks_replaces(tmp_path: Path) -> None:
    analysis = build_synthetic_analysis(bars=8, drop_bar=5, phrase_bars=4)
    with LibraryStore(tmp_path / "library.sqlite") as store:
        store.save_analysis(analysis)
        player = Player(store, ManualBackend(), horizon_bars=4)
        seen: list[dict[str, object]] = []
        player.bus.subscribe(seen.append)
        player.load(analysis)
        first = [event["t_ms"] for event in seen if event["type"] == "beat"]
        seen.clear()
        player.seek(0)
        second = [event["t_ms"] for event in seen if event["type"] == "beat"]
        assert second == first

        seen.clear()
        version = player.revise_plan()
        assert version == 2
        revised = [event for event in seen if event["type"] == "beat"]
        assert revised
        assert all(event["plan_version"] == 2 and event["revises"] == 1 for event in revised)
        assert [event["t_ms"] for event in revised] == first


def test_subscriber_error_does_not_stop_the_bus() -> None:
    bus = EventBus()
    seen: list[str] = []

    def fail(_event: dict[str, object]) -> None:
        raise RuntimeError("subscriber failed")

    bus.subscribe(fail)
    bus.subscribe(lambda event: seen.append(str(event["type"])))
    publisher = TimelinePublisher(horizon_bars=1)
    publisher.set_analysis(build_synthetic_analysis(bars=2, drop_bar=2, phrase_bars=1))
    for event in publisher.collect(0):
        bus.publish(event)
    assert "beat" in seen


def test_pause_and_play_publish_transport(tmp_path: Path) -> None:
    analysis = build_synthetic_analysis(bars=4, drop_bar=3, phrase_bars=2)
    with LibraryStore(tmp_path / "library.sqlite") as store:
        store.save_analysis(analysis)
        player = Player(store, ManualBackend(), horizon_bars=2)
        seen: list[dict[str, object]] = []
        player.bus.subscribe(seen.append)
        player.load(analysis)
        seen.clear()
        player.play()
        player.pause()
        transports = [payload(event)["transport"] for event in seen if event["type"] == "state"]
        assert transports == ["playing", "paused"]
        assert player.transport == "paused"
        assert player.position_ms == 0
