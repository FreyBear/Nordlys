"""Publish timeline events from a real Phase 1 analysis of synthetic audio."""

from __future__ import annotations

from pathlib import Path

from nordlys_engine.analysis.constants import ANALYSIS_VERSION
from nordlys_engine.analysis.pipeline import analyze_path
from nordlys_engine.audio.backend import ManualBackend
from nordlys_engine.audio.player import Player
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.timeline.from_analysis import analysis_from_document
from nordlys_engine.timeline.publisher import TimelinePublisher
from tests.synthetic import synth_buildup_drop, write_wav

SAMPLE_RATE = 22_050


def _data(event: dict[str, object]) -> dict[str, object]:
    raw = event["data"]
    assert isinstance(raw, dict)
    return {str(key): value for key, value in raw.items()}


def test_phase1_analysis_publishes_timeline_events(tmp_path: Path) -> None:
    audio, fixture = synth_buildup_drop(SAMPLE_RATE)
    wav_path = tmp_path / "drop.wav"
    write_wav(wav_path, audio, SAMPLE_RATE)
    store = LibraryStore(tmp_path / "library.sqlite")
    try:
        outcome = analyze_path(
            wav_path,
            store,
            feature_backend="numpy",
            beat_backend="autocorr",
        )
        digest = str(outcome.document["content_sha256"])
        document = store.get_document(digest, ANALYSIS_VERSION)
        assert document is not None
        assert document["schema"] == "analysis/0.1"
        assert document["bpm"] is not None
        assert abs(float(document["bpm"]) - fixture.bpm) <= 1.0

        analysis = analysis_from_document(document)
        publisher = TimelinePublisher(horizon_bars=32)
        publisher.set_analysis(analysis)
        events = publisher.preview(0)
        horizon = publisher.horizon_ms()

        stored_beats = [round(float(time_s) * 1000) for time_s in document["beats_s"]]
        beats = [event for event in events if event["type"] == "beat"]
        assert beats
        assert [event["t_ms"] for event in beats] == [
            time_ms for time_ms in stored_beats if time_ms <= horizon
        ]
        beat_in_bar = _data(beats[0])["beat_in_bar"]
        assert isinstance(beat_in_bar, int)
        assert beat_in_bar >= 1

        stored_bars = [round(float(time_s) * 1000) for time_s in document["downbeats_s"]]
        bars = [event for event in events if event["type"] == "bar"]
        assert [event["t_ms"] for event in bars] == [
            time_ms for time_ms in stored_bars if time_ms <= horizon
        ]
        assert _data(bars[0])["bar"] == 1

        phrases = [event for event in events if event["type"] == "phrase"]
        assert phrases
        assert _data(phrases[0])["bar"] == document["phrases"][0]["bar_start"]
        assert _data(phrases[0])["bars"] == document["phrases"][0]["bars"]

        drop_sections = [section for section in document["sections"] if section["label"] == "drop"]
        assert drop_sections
        assert abs(float(drop_sections[0]["start_s"]) - fixture.drop_s) <= 0.25
        drops = [event for event in events if event["type"] == "drop_in"]
        assert drops
        assert _data(drops[0])["at_ms"] == round(float(drop_sections[0]["start_s"]) * 1000)
        drop_bars = _data(drops[0])["bars"]
        assert isinstance(drop_bars, int)
        assert drop_bars >= 1

        energy_events = [event for event in events if event["type"] == "energy"]
        assert energy_events
        times = [float(time_s) for time_s in document["energy"]["times_s"]]
        levels = [float(level) for level in document["energy"]["energy"]]
        downbeat = float(document["downbeats_s"][0])
        nearest = min(range(len(times)), key=lambda index: abs(times[index] - downbeat))
        assert energy_events[0]["t_ms"] == round(downbeat * 1000)
        assert _data(energy_events[0])["now"] == round(levels[nearest], 4)

        seen: list[dict[str, object]] = []
        player = Player(store, ManualBackend(analysis.sample_rate), horizon_bars=32)
        player.bus.subscribe(seen.append)
        player.load_track(f"hash:{digest}")
        assert any(event["type"] == "beat" for event in seen)
        assert any(event["type"] == "bar" for event in seen)
        assert any(event["type"] == "phrase" for event in seen)
        assert any(event["type"] == "drop_in" for event in seen)
        assert any(event["type"] == "energy" for event in seen)
    finally:
        store.close()
