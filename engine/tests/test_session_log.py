"""Readable Markdown session log and operator mark bookmarks."""

from __future__ import annotations

from pathlib import Path

from nordlys_engine.api.session_log import SessionLogger, format_ms
from nordlys_engine.director.director import Decision, Music
from nordlys_engine.fixtures.model import PatchedFixture, Role
from nordlys_engine.timeline.events import make_event


def test_session_logger_writes_concise_markdown_and_deduplicates_holds(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "session.md"
    log = SessionLogger(log_path)
    try:
        log.write_header(
            version="0.1.0",
            backend="miniaudio",
            output="preview",
            strobe_hz=10.0,
            fixtures=[PatchedFixture(1, "nordlys/head", "7ch", 1, 1, Role.EFFECT)],
        )
        log.log_track(
            {
                "duration_s": 180.0,
                "bpm": 128.0,
                "beat_source": "autocorr",
                "key": {"camelot": "8A"},
                "sections": [
                    {"label": "buildup", "start_s": 30.0},
                    {"label": "drop", "start_s": 45.0},
                ],
            },
            "club_test.mp3",
        )
        log.start_timeline()
        # Repeated state/beat ticks and 250ms hold heartbeats should not spam the log.
        for _ in range(5):
            log.on_timeline_event(
                make_event(
                    "state",
                    t_ms=1000,
                    plan_version=1,
                    track_id="t1",
                    horizon_ms=32000,
                    data={"transport": "playing"},
                )
            )
            log.on_timeline_event(
                make_event(
                    "beat",
                    t_ms=1000,
                    plan_version=1,
                    track_id="t1",
                    horizon_ms=32000,
                    data={"bpm": 128},
                )
            )
            log.log_control(1000, "punch", "active=True", active=True)
        log.log_control(1500, "punch", "active=False", active=False)

        log.on_scene(2000, Decision("aurora_wave", "phrase"))
        log.on_scene(2025, Decision("aurora_wave", "phrase"))
        num = log.mark(
            45_200,
            "drop hit felt 1 beat early",
            transport="playing",
            track_id="t1",
            music=Music(45_200, 128.0, 469, 1875, 1, 25, 4, 0.0, 0.0, 96, 0.85),
            decision=Decision("drop_hit", "hit"),
            strobe_hz=10.0,
        )
        assert num == 1
    finally:
        log.close()

    text = log_path.read_text(encoding="utf-8")
    assert "club_test.mp3" in text
    assert "drops @ 00:45.0" in text
    assert text.count("**TRANSPORT**") == 1
    assert text.count("`punch` active=True") == 1
    assert text.count("`punch` active=False") == 1
    assert text.count("**SCENE**") == 1
    assert "MARK #1 @ `00:45.2`" in text
    assert "drop hit felt 1 beat early" in text
    assert format_ms(62_350) == "01:02.3"
