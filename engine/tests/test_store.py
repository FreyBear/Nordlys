"""SQLite identity: file hash, ISRC index, and skipping a current analysis."""

from __future__ import annotations

from pathlib import Path

import pytest
from mutagen.id3 import TIT2, TPE1, TSRC
from mutagen.wave import WAVE

from nordlys_engine.analysis.constants import ANALYSIS_VERSION
from nordlys_engine.analysis.pipeline import analyze_path
from nordlys_engine.library.hashing import sha256_file
from nordlys_engine.library.store import LibraryStore, default_library_path
from nordlys_engine.library.tags import read_tags
from nordlys_engine.platform.paths import user_data_dir
from tests.synthetic import synth_clicks, write_wav

SAMPLE_RATE = 22050


def test_default_library_path_uses_platformdirs() -> None:
    path = default_library_path()
    assert path == user_data_dir() / "library.sqlite"
    assert path.is_absolute()
    assert not path.exists()


def test_hash_changes_when_tags_change(tmp_path: Path) -> None:
    audio, _beats = synth_clicks(SAMPLE_RATE, 120.0, seconds=8.0)
    path = tmp_path / "track.wav"
    write_wav(path, audio, SAMPLE_RATE)
    before = sha256_file(path)
    tagged = WAVE(path)
    tagged.add_tags()
    assert tagged.tags is not None
    tagged.tags.add(TSRC(encoding=3, text="USAAA0000001"))
    tagged.save()
    assert sha256_file(path) != before


def test_isrc_roundtrip_and_lookup(tmp_path: Path) -> None:
    audio, _beats = synth_clicks(SAMPLE_RATE, 100.0, seconds=8.0)
    path = tmp_path / "tagged.wav"
    write_wav(path, audio, SAMPLE_RATE)
    tagged = WAVE(path)
    tagged.add_tags()
    assert tagged.tags is not None
    tagged.tags.add(TIT2(encoding=3, text="Klikk"))
    tagged.tags.add(TPE1(encoding=3, text="Test"))
    tagged.tags.add(TSRC(encoding=3, text="US-AAA-00-00001"))
    tagged.save()
    tags = read_tags(path)
    assert tags.title == "Klikk"
    assert tags.artist == "Test"
    assert tags.isrc == "USAAA0000001"
    store = LibraryStore(tmp_path / "library.sqlite")
    outcome = analyze_path(path, store, feature_backend="numpy", beat_backend="autocorr")
    assert outcome.document["isrc"] == "USAAA0000001"
    found = store.find_by_isrc("USAAA0000001")
    assert len(found) == 1
    assert found[0]["content_sha256"] == outcome.document["content_sha256"]
    store.close()


def test_resume_skips_and_force_replaces(tmp_path: Path) -> None:
    audio, _beats = synth_clicks(SAMPLE_RATE, 120.0, seconds=8.0)
    path = tmp_path / "loop.wav"
    write_wav(path, audio, SAMPLE_RATE)
    store = LibraryStore(tmp_path / "library.sqlite")
    first = analyze_path(path, store, feature_backend="numpy", beat_backend="autocorr")
    assert first.skipped is False
    store._conn.execute(
        "UPDATE analyses SET bpm = 1.0 WHERE analysis_version = ?",
        (ANALYSIS_VERSION,),
    )
    store._conn.commit()
    second = analyze_path(path, store, feature_backend="numpy", beat_backend="autocorr")
    assert second.skipped is True
    assert second.document["bpm"] == 1.0
    third = analyze_path(
        path,
        store,
        force=True,
        feature_backend="numpy",
        beat_backend="autocorr",
    )
    assert third.skipped is False
    assert third.document["bpm"] == pytest.approx(120.0, abs=1.0)
    store.close()


def test_same_bytes_are_reproducible(tmp_path: Path) -> None:
    audio, _beats = synth_clicks(SAMPLE_RATE, 128.0, seconds=8.0)
    path = tmp_path / "same.wav"
    write_wav(path, audio, SAMPLE_RATE)
    store = LibraryStore(tmp_path / "library.sqlite")
    first = analyze_path(path, store, force=True, feature_backend="numpy", beat_backend="autocorr")
    second = analyze_path(path, store, force=True, feature_backend="numpy", beat_backend="autocorr")
    assert _musical(first.document) == _musical(second.document)
    store.close()


def _musical(document: dict) -> dict:
    ignored = {"path"}
    return {key: value for key, value in document.items() if key not in ignored}
