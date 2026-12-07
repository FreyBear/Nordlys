"""Play, pause and seek stay on the rendered sample clock."""

from __future__ import annotations

import array
import time
from pathlib import Path

import pytest

from nordlys_engine.__main__ import _load_play_target
from nordlys_engine.analysis.demo_audio import write_demo_wav
from nordlys_engine.audio.backend import ManualBackend, NullBackend, open_backend
from nordlys_engine.audio.player import Player, PlayerError
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.timeline.from_analysis import analysis_from_document
from nordlys_engine.timeline.model import Analysis
from tests.documents import regular_document


def test_play_pause_seek_follow_rendered_frames(tmp_path: Path) -> None:
    analysis = analysis_from_document(regular_document(bars=4, drop_bar=3, phrase_bars=2))
    pcm = _clicks(analysis)
    with LibraryStore(tmp_path / "library.sqlite") as store:
        player = Player(store, ManualBackend(analysis.sample_rate), horizon_bars=2)
        player.load(analysis, pcm)
        assert player.transport == "stopped"
        assert player.position_ms == 0

        player.play()
        player.pump(analysis.sample_rate // 2)
        assert player.transport == "playing"
        assert player.position_ms == 500

        player.pause()
        player.pump(analysis.sample_rate)
        assert player.transport == "paused"
        assert player.position_ms == 500

        player.seek(1500)
        assert player.position_ms == 1500
        player.play()
        player.pump(analysis.sample_rate // 10)
        assert player.position_ms == 1600


def test_clock_reaches_the_end_and_pauses(tmp_path: Path) -> None:
    analysis = analysis_from_document(
        regular_document(bars=1, drop_bar=1, phrase_bars=1, bpm=120.0)
    )
    with LibraryStore(tmp_path / "library.sqlite") as store:
        player = Player(store, ManualBackend(), horizon_bars=1)
        player.load(analysis)
        player.play()
        player.pump(analysis.sample_rate * analysis.duration_ms // 1000)
        assert player.transport == "paused"
        assert player.position_ms == analysis.duration_ms
        with pytest.raises(PlayerError):
            player.play()


def test_click_samples_are_audible_only_on_beats() -> None:
    analysis = analysis_from_document(regular_document(bars=2, drop_bar=2, phrase_bars=1))
    pcm = _clicks(analysis)
    beat_frame = analysis.beats[1].time_ms * analysis.sample_rate // 1000
    assert pcm[beat_frame * 2] > 0.0
    quiet = (beat_frame + analysis.sample_rate // 10) * 2
    assert pcm[quiet] == 0.0
    assert isinstance(pcm, array.array)


def test_open_backend_null_and_manual() -> None:
    assert open_backend("null").name == "null"
    assert open_backend("manual").name == "manual"
    with pytest.raises(ValueError):
        open_backend("nope")


def _clicks(grid: Analysis) -> array.array[float]:
    frames = grid.duration_ms * grid.sample_rate // 1000
    samples: array.array[float] = array.array("f", [0.0] * (frames * 2))
    click = max(1, int(0.005 * grid.sample_rate))
    for beat in grid.beats:
        start = beat.time_ms * grid.sample_rate // 1000
        for offset in range(click):
            index = (start + offset) * 2
            if index + 1 >= len(samples):
                break
            value = 0.5 * (1.0 - offset / click)
            samples[index] = value
            samples[index + 1] = value
    return samples


def test_auto_backend_plays_when_miniaudio_has_no_device(tmp_path: Path) -> None:
    pytest.importorskip("miniaudio")
    analysis = analysis_from_document(regular_document(bars=2, drop_bar=2, phrase_bars=1))
    with LibraryStore(tmp_path / "library.sqlite") as store:
        player = Player(store, open_backend("miniaudio"), horizon_bars=1)
        player.load(analysis)
        player.play()
        try:
            time.sleep(0.25)
            assert player.transport == "playing"
            assert player.backend_name in {"miniaudio", "null"}
            assert player.position_ms > 50
        finally:
            player.pause()


def test_null_backend_is_clocked() -> None:
    backend = NullBackend(48_000, block_ms=10)
    seen: list[int] = []

    def callback(frames: int) -> array.array[float]:
        seen.append(frames)
        return array.array("f", [0.0] * (frames * 2))

    backend.start(callback)
    try:
        deadline = 0
        while len(seen) < 3 and deadline < 50:
            import time

            time.sleep(0.02)
            deadline += 1
    finally:
        backend.stop()
    assert seen
    assert seen[0] == 480


def test_load_play_target_and_load_track_decode_real_wav_pcm(tmp_path: Path) -> None:
    wav_path = tmp_path / "demo.wav"
    write_demo_wav(wav_path)
    with LibraryStore(tmp_path / "library.sqlite") as store:
        sha = _load_play_target(wav_path, store)
        backend = ManualBackend(48_000)
        player = Player(store, backend, horizon_bars=2)
        player.load_track(sha)
        assert player.duration_ms > 0
        player.play()
        rendered = player._deck.render(2048) if player._deck is not None else array.array("f")
        assert any(abs(sample) > 1e-4 for sample in rendered)
        player.close()
