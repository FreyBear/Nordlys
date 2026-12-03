"""Song transitions blend the look instead of cutting it."""

from __future__ import annotations

from nordlys_engine.director.show import Show
from nordlys_engine.dmx.output import PreviewOutput
from nordlys_engine.fixtures.builtin import library_with_builtins
from nordlys_engine.fixtures.model import PatchedFixture, Role
from nordlys_engine.timeline.events import make_event


def test_light_follows_the_song_transition() -> None:
    show = Show(
        library_with_builtins(),
        (PatchedFixture(1, "nordlys/rgb", "4ch", 1, 1, Role.FRONT, ("front",), "Front"),),
        PreviewOutput(),
    )
    show.ingest(_event("energy", 0, {"now": 0.2, "horizon": []}))
    show.ingest(_event("phrase", 0, {"phrase": 1, "bar": 1, "bars": 8, "bpm": 120}))
    before = show.render(0, now=0.0)
    assert show.last.reason != "transition"
    show.ingest(
        _event(
            "transition_in",
            1_000,
            {
                "kind": "crossfade",
                "seconds": 0.0,
                "at_ms": 1_000,
                "duration_ms": 2_000,
                "to_track": "hash:next",
                "to_energy": 0.95,
            },
        )
    )
    edge = show.render(1_000, now=1.0)
    mid = show.render(2_000, now=2.0)
    assert show.last.reason == "transition"
    assert show.last.blend == 0.5
    assert show.last.incoming_scene_id not in {None, show.last.scene_id}
    assert mid is not None and edge is not None and before is not None
    assert mid[1] != edge[1]
    assert mid[1][0] != 0
    assert edge[1] != bytes(512)
    show.ingest(_event("track_change", 3_000, {"from_track": "hash:a", "to_track": "hash:next"}))
    show.render(3_000, now=3.0)
    assert show.last.reason != "transition"
    show.close()


def _event(event_type: str, t_ms: int, data: dict[str, object]) -> dict[str, object]:
    return make_event(
        event_type,
        t_ms=t_ms,
        plan_version=1,
        track_id="hash:a",
        horizon_ms=8_000,
        data=data,
    )
