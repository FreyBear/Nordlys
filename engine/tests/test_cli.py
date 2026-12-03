"""CLI on a generated WAV. The heavy backends are forced off."""

from __future__ import annotations

import json
from pathlib import Path

from pytest import CaptureFixture

from nordlys_engine.analysis.cli import main
from tests.synthetic import synth_clicks, write_wav

SAMPLE_RATE = 22050


def _wav(tmp_path: Path, name: str = "click.wav", bpm: float = 120.0) -> Path:
    audio, _beats = synth_clicks(SAMPLE_RATE, bpm, seconds=8.0)
    path = tmp_path / name
    write_wav(path, audio, SAMPLE_RATE)
    return path


def test_cli_writes_json_and_stores(tmp_path: Path) -> None:
    wav_path = _wav(tmp_path)
    json_path = tmp_path / "click.json"
    db_path = tmp_path / "library.sqlite"
    status = main(
        [
            str(wav_path),
            "--db",
            str(db_path),
            "--json",
            str(json_path),
            "--feature-backend",
            "numpy",
            "--beat-backend",
            "autocorr",
            "--quiet",
        ]
    )
    assert status == 0
    document = json.loads(json_path.read_text(encoding="utf-8"))
    assert document["schema"] == "analysis/0.1"
    assert document["beat_source"] == "autocorr"
    assert document["feature_backend"] == "numpy"
    assert abs(document["bpm"] - 120.0) <= 1.0
    assert db_path.is_file()
    again = main(
        [
            str(wav_path),
            "--db",
            str(db_path),
            "--json",
            str(tmp_path / "second.json"),
            "--feature-backend",
            "numpy",
            "--beat-backend",
            "autocorr",
            "--quiet",
        ]
    )
    assert again == 0
    second = json.loads((tmp_path / "second.json").read_text(encoding="utf-8"))
    assert second["bpm"] == document["bpm"]


def test_cli_folder_export(tmp_path: Path, capsys: CaptureFixture[str]) -> None:
    folder = tmp_path / "music"
    folder.mkdir()
    _wav(folder, "a.wav", bpm=100.0)
    export = tmp_path / "out"
    status = main(
        [
            str(folder),
            "--db",
            str(tmp_path / "library.sqlite"),
            "--export",
            str(export),
            "--feature-backend",
            "numpy",
            "--beat-backend",
            "autocorr",
            "--quiet",
        ]
    )
    assert status == 0
    assert (export / "a.json").is_file()
    assert (export / "a.png").is_file()
    captured = capsys.readouterr()
    assert "OK" in captured.out
    assert "drops=" in captured.out


def test_missing_path_returns_2(tmp_path: Path) -> None:
    status = main([str(tmp_path / "missing.wav"), "--db", str(tmp_path / "library.sqlite")])
    assert status == 2
