"""Selector levels pick different tracks from the same features."""

from __future__ import annotations

import pytest

from nordlys_engine.selector import (
    Choice,
    SelectorError,
    TrackFacts,
    camelot_distance,
    choose,
)


def _library() -> tuple[TrackFacts, TrackFacts, list[TrackFacts]]:
    current = TrackFacts("current", 120.0, "8A", 0.50, "drop", "house")
    twin = TrackFacts("twin", 121.0, "8A", 0.52, "outro", "house")
    lift = TrackFacts("lift", 122.0, "9A", 0.78, "drop", "house")
    calm = TrackFacts("calm", 118.0, "8B", 0.30, "breakdown", "house")
    odd = TrackFacts("odd", 112.0, "10A", 0.22, "break", "techno")
    clash = TrackFacts("clash", 95.0, "1B", 0.10, "intro", "metal")
    return current, clash, [twin, lift, calm, odd, clash]


def test_camelot_wheel_wraps_and_counts_relative_keys() -> None:
    assert camelot_distance("8A", "8A") == 0
    assert camelot_distance("8A", "9A") == 1
    assert camelot_distance("8A", "8B") == 1
    assert camelot_distance("8A", "10A") == 2
    assert camelot_distance("12A", "1A") == 1
    assert camelot_distance("8A", "1B") == 6
    assert camelot_distance("8A", None) is None


def test_levels_choose_measurably_different_tracks() -> None:
    current, clash, pool = _library()
    by_id = {item.track_id: item for item in pool}
    safe = choose(current, pool, "safe")
    steered_up = choose(current, pool, "steered", direction="up", genre="house")
    steered_down = choose(current, pool, "steered", direction="down", genre="house")
    exploratory = choose(current, pool, "exploratory")
    manual = choose(current, pool, "manual", track_id="clash")

    assert {safe.track_id, steered_up.track_id, exploratory.track_id} == {"twin", "lift", "odd"}
    assert steered_down.track_id == "calm"
    assert manual.track_id == "clash"
    assert by_id[safe.track_id].energy < by_id[steered_up.track_id].energy
    safe_key = camelot_distance(current.camelot, by_id[safe.track_id].camelot)
    odd_key = camelot_distance(current.camelot, by_id[exploratory.track_id].camelot)
    assert safe_key is not None and odd_key is not None
    assert odd_key > safe_key
    assert _gap(safe, steered_up, exploratory) > 0
    assert clash.track_id != safe.track_id
    assert clash.track_id != exploratory.track_id


def test_manual_requires_a_known_track() -> None:
    current, _clash, pool = _library()
    with pytest.raises(SelectorError):
        choose(current, pool, "manual")
    with pytest.raises(SelectorError):
        choose(current, pool, "manual", track_id="missing")


def _gap(safe: Choice, steered: Choice, exploratory: Choice) -> int:
    return len({safe.track_id, steered.track_id, exploratory.track_id})
