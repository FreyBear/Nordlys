"""Director planning, anti-repetition and a show on the preview output."""

from __future__ import annotations

from pathlib import Path

from nordlys_engine.audio.backend import ManualBackend
from nordlys_engine.audio.player import Player
from nordlys_engine.control.surface import ControlSurface
from nordlys_engine.director.compile import compile_looks
from nordlys_engine.director.director import Decision, Music
from nordlys_engine.director.scenes import AUTOMATIC_SCENES, MOVEMENTS
from nordlys_engine.director.show import Show
from nordlys_engine.dmx.output import PreviewOutput
from nordlys_engine.dmx.safety import STROBE_CEILING_HZ, ShowSafety, commanded_strobe_hz
from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.model import PatchedFixture, Role
from nordlys_engine.timeline.events import make_event
from tests.documents import stored_analysis


def test_catalog_has_about_ten_scenes() -> None:
    assert len(AUTOMATIC_SCENES) >= 10
    assert len({scene.id for scene in AUTOMATIC_SCENES}) == len(AUTOMATIC_SCENES)


def test_phrases_do_not_repeat_a_recent_scene() -> None:
    show = _show()
    for index in range(8):
        show.ingest(
            _event(
                "phrase",
                index * 1_000,
                {"phrase": index + 1, "bar": index + 1, "bars": 4, "bpm": 120},
            )
        )
        show.ingest(_event("energy", index * 1_000, {"now": 0.5, "horizon": []}))
    chosen = [
        show.render(index * 1_000, now=float(index)).get(1) and show.last.scene_id
        for index in range(8)
    ]
    assert all(left != right for left, right in zip(chosen, chosen[1:], strict=False))
    assert chosen[0] not in chosen[1:4]
    assert all(scene_id in {scene.id for scene in AUTOMATIC_SCENES} for scene_id in chosen)


def test_drop_is_a_planned_build_blackout_and_hit() -> None:
    show = _show()
    show.ingest(
        _event("drop_in", 0, {"bars": 16, "at_ms": 32_000, "confidence": 1.0}),
    )
    show.ingest(_event("beat", 0, {"bpm": 120.0, "beat_in_bar": 1, "bar": 1, "phrase_bar": 1}))
    assert show.render(0, now=0.0) and show.last.reason == "phrase"
    assert show.render(16_000, now=1.0) and show.last.scene_id == "build_ramp"
    assert show.last.reason == "buildup"
    assert show.render(31_600, now=2.0) and show.last.scene_id == "blackout"
    hit = show.render(32_000, now=3.0)
    assert show.last.scene_id == "drop_hit"
    assert show.last.reason == "hit"
    hz = commanded_strobe_hz(hit[1][4], show.library.get("nordlys/head").channels[4].spans)
    assert hz is not None and hz <= STROBE_CEILING_HZ
    assert show.render(34_000, now=4.0) and show.last.scene_id != "drop_hit"


def test_show_follows_the_player_into_preview(tmp_path: Path) -> None:
    store, analysis = stored_analysis(
        tmp_path / "library.sqlite",
        bars=32,
        drop_bar=17,
        phrase_bars=8,
    )
    player = Player(store, ManualBackend(analysis.sample_rate))
    preview = PreviewOutput()
    show = Show(library_with_builtins(), [_head()], preview)
    try:
        show.attach(player.bus)
        player.load(analysis)
        drop_ms = 16 * 2_000
        show.render(0, now=0.0)
        assert show.last.reason == "phrase"
        assert preview.latest[1]
        show.render(drop_ms - 8 * 2_000, now=1.0)
        assert show.last.scene_id == "build_ramp"
        show.render(drop_ms, now=2.0)
        assert show.last.reason == "hit"
        assert preview.scene == "drop_hit"
        hz = commanded_strobe_hz(
            preview.latest[1][4], show.library.get("nordlys/head").channels[4].spans
        )
        assert hz is not None and hz <= STROBE_CEILING_HZ
    finally:
        show.close()
        player.close()
        store.close()


def test_same_drop_renders_on_each_synthetic_rig() -> None:
    library = library_with_builtins()
    for key, role in (
        ("nordlys/head", Role.EFFECT),
        ("nordlys/dimmer", Role.WASH),
        ("nordlys/wheel", Role.WASH),
    ):
        show = Show(library, [PatchedFixture(1, key, "mode", 1, 1, role)], PreviewOutput())
        show.ingest(_event("drop_in", 0, {"bars": 8, "at_ms": 16_000, "confidence": 1.0}))
        show.ingest(_event("beat", 0, {"bpm": 120.0, "beat_in_bar": 1, "bar": 1, "phrase_bar": 1}))
        show.render(8_000, now=0.0)
        assert show.last.scene_id == "build_ramp"
        frame = show.render(16_000, now=1.0)[1]
        assert show.last.reason == "hit"
        assert any(frame)
        show.close()


def test_role_layers_differentiate_front_side_strobe_and_audience() -> None:
    library = library_with_builtins()
    fixtures = (
        PatchedFixture(1, "nordlys/rgb", "4ch", 1, 1, Role.FRONT, label="Front", x=0.0, y=1.0),
        PatchedFixture(2, "nordlys/rgb", "4ch", 1, 5, Role.SIDE, label="Side L", x=-4.0, y=3.0),
        PatchedFixture(3, "nordlys/rgb", "4ch", 1, 9, Role.SIDE, label="Side R", x=4.0, y=3.0),
        PatchedFixture(4, "nordlys/head", "7ch", 1, 20, Role.STROBE, label="Strobe", x=0.0, y=2.0),
        PatchedFixture(
            5, "nordlys/dimmer", "1ch", 1, 40, Role.AUDIENCE, label="House", x=0.0, y=-3.0
        ),
    )
    control = ControlSurface(ShowSafety())
    music = Music(0, 128.0, 469, 1875, 1, 2, 1, 0.25, 0.1, 4, 0.65)
    looks = compile_looks(Decision("side_chase", "phrase"), music, fixtures, library, control, 0.0)

    # Strobe stays dark during a normal mid-energy scene; audience stays dimmed.
    assert looks[4].intensity == 0.0
    assert looks[4].strobe_hz == 0.0
    assert looks[5].intensity <= 0.2
    # Front stays reliably lit; left/right sides alternate based on spatial x.
    assert looks[1].intensity >= 0.55
    assert looks[2].intensity != looks[3].intensity


def test_moving_heads_mirror_pan_across_centre_line() -> None:
    library = library_with_builtins()
    fixtures = (
        PatchedFixture(1, "nordlys/head", "7ch", 1, 1, Role.EFFECT, label="Head L", x=-2.0, y=2.5),
        PatchedFixture(2, "nordlys/head", "7ch", 1, 10, Role.EFFECT, label="Head R", x=2.0, y=2.5),
    )
    control = ControlSurface(ShowSafety())
    music = Music(1000, 128.0, 469, 1875, 2, 1, 1, 0.2, 0.3, 1, 0.7)
    assert {"still", "sweep", "figure8", "circle", "fan", "tilt_wave"} <= MOVEMENTS
    for scene_id in ("sweep", "aurora_wave", "sparkle", "club_fan"):
        looks = compile_looks(Decision(scene_id, "phrase"), music, fixtures, library, control, 0.0)
        pan_l = looks[1].pan
        pan_r = looks[2].pan
        assert pan_l is not None and pan_r is not None
        assert pan_l + pan_r == 1.0 or abs((pan_l + pan_r) - 1.0) < 1e-6


def _show() -> Show:
    return Show(library_with_builtins(), [_head()], PreviewOutput())


def _head() -> PatchedFixture:
    return PatchedFixture(1, "nordlys/head", "7ch", 1, 1, Role.EFFECT, label="Head")


def _event(kind: str, t_ms: int, data: dict[str, object]) -> dict[str, object]:
    return make_event(
        kind, t_ms=t_ms, plan_version=1, track_id="test", horizon_ms=32_000, data=data
    )
