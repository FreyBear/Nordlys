"""The label scorer. It does not decide a pass threshold."""

from __future__ import annotations

from pathlib import Path

from nordlys_engine.analysis.score import FileLabels, format_report, load_labels, score_documents


def test_drop_hit_and_miss() -> None:
    document = {
        "path": "/music/a.wav",
        "bpm": 126.0,
        "events": [{"time_s": 40.2, "label": "drop", "confidence": 0.8}],
        "sections": [
            {"start_s": 32.0, "end_s": 40.2, "label": "buildup", "confidence": 0.5},
            {"start_s": 40.2, "end_s": 48.0, "label": "drop", "confidence": 0.8},
        ],
    }
    labels = [
        FileLabels(
            file="a.wav",
            bpm=126.4,
            drops_s=(40.0, 80.0),
            buildups=((32.2, 40.0),),
            breakdowns=((10.0, 20.0),),
        )
    ]
    report = score_documents([document], labels, tolerance_s=0.5)
    assert report.bpm_within_1 == 1
    assert report.drop_hits == 1
    assert report.drop_labels == 2
    assert report.drop_detections == 1
    assert report.drop_recall == 0.5
    assert report.buildup_hits == 1
    assert report.breakdown_hits == 0
    text = format_report(report)
    assert "No accept/reject threshold" in text


def test_octave_bpm_is_counted_separately() -> None:
    document = {"path": "b.wav", "bpm": 140.0, "events": [], "sections": []}
    labels = [FileLabels("b.wav", 70.0, (), (), ())]
    report = score_documents([document], labels)
    assert report.bpm_octave == 1
    assert report.bpm_within_1 == 0


def test_load_labels_groups_rows(tmp_path: Path) -> None:
    path = tmp_path / "labels.csv"
    path.write_text(
        "file,bpm,drop_s,buildup_start_s,buildup_end_s,breakdown_start_s,breakdown_end_s\n"
        "a.wav,120,10.0,8.0,10.0,,\n"
        "a.wav,,20.5,,,,\n",
        encoding="utf-8",
    )
    labels = load_labels(path)
    assert len(labels) == 1
    assert labels[0].bpm == 120.0
    assert labels[0].drops_s == (10.0, 20.5)
    assert labels[0].buildups == ((8.0, 10.0),)
