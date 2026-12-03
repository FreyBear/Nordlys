"""Next-track levels.

Safe, Steered and Exploratory read the same features and weight them
differently, so the same library yields different tracks. Manual returns
the requested track and does not score it. Weights are the ADR-031 defaults.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

LEVELS = ("safe", "steered", "exploratory", "manual")
DIRECTIONS = ("up", "down")

# Safe stays inside a tight musical window. The other levels open it up.
_SAFE_BPM = 0.03
_SAFE_CAMELOT = 1
_SAFE_ENERGY = 0.15
_STEERED_BPM = 0.08
_STEERED_CAMELOT = 2
_EXPLORE_BPM = 0.12
_EXPLORE_CAMELOT = 2
_EASY_SECTIONS = frozenset({"intro", "outro", "breakdown", "break"})


class SelectorError(Exception):
    """No track can be chosen for this request."""


@dataclass(frozen=True)
class TrackFacts:
    """Features the selector is allowed to see. No audio samples."""

    track_id: str
    bpm: float
    camelot: str | None
    energy: float
    section: str
    genre: str | None = None

    def __post_init__(self) -> None:
        if not self.track_id:
            raise ValueError("track_id is required")
        if self.bpm <= 0:
            raise ValueError("bpm must be positive")
        if not 0.0 <= self.energy <= 1.0:
            raise ValueError("energy must be between 0 and 1")


@dataclass(frozen=True)
class Choice:
    """The chosen track and the score that picked it.

    ``score`` is lower-is-better for Safe and Steered, and higher-is-better
    surprise for Exploratory. Manual is ``0``.
    """

    track_id: str
    level: str
    score: float
    bpm_delta: float
    camelot_distance: int | None
    energy_delta: float


def camelot_distance(left: str | None, right: str | None) -> int | None:
    """Steps on the Camelot wheel. Same code is 0. Missing codes are unknown."""
    parsed_left = _camelot(left)
    parsed_right = _camelot(right)
    if parsed_left is None or parsed_right is None:
        return None
    left_number, left_letter = parsed_left
    right_number, right_letter = parsed_right
    wheel = abs(left_number - right_number)
    wheel = min(wheel, 12 - wheel)
    return wheel + (0 if left_letter == right_letter else 1)


def bpm_delta(left: float, right: float) -> float:
    """Relative tempo distance after folding half-time and double-time into range."""
    return abs(_folded_ratio(left, right) - 1.0)


def choose(
    current: TrackFacts,
    candidates: tuple[TrackFacts, ...] | list[TrackFacts],
    level: str,
    *,
    direction: str = "up",
    genre: str | None = None,
    track_id: str | None = None,
) -> Choice:
    """Pick one track. Raises :class:`SelectorError` when nothing qualifies."""
    if level not in LEVELS:
        raise SelectorError(f"unknown level {level}")
    if direction not in DIRECTIONS:
        raise SelectorError("direction must be up or down")
    pool = [item for item in candidates if item.track_id != current.track_id]
    if level == "manual":
        return _manual(pool, track_id)
    if not pool:
        raise SelectorError("no other tracks")
    if level == "safe":
        return _safest(current, pool)
    if level == "steered":
        return _steered(current, pool, direction=direction, genre=genre)
    return _exploratory(current, pool)


def _manual(pool: list[TrackFacts], track_id: str | None) -> Choice:
    if track_id is None or not track_id:
        raise SelectorError("manual selection needs a track_id")
    chosen = next((item for item in pool if item.track_id == track_id), None)
    if chosen is None:
        raise SelectorError(f"track {track_id} is not in the library")
    return Choice(chosen.track_id, "manual", 0.0, 0.0, None, 0.0)


def _safest(current: TrackFacts, pool: list[TrackFacts]) -> Choice:
    gated = [item for item in pool if _safe_gate(current, item)]
    ranked = gated or pool
    return min((_scored_safe(current, item) for item in ranked), key=lambda item: item.score)


def _safe_gate(current: TrackFacts, item: TrackFacts) -> bool:
    if bpm_delta(current.bpm, item.bpm) > _SAFE_BPM:
        return False
    if abs(current.energy - item.energy) > _SAFE_ENERGY:
        return False
    distance = camelot_distance(current.camelot, item.camelot)
    return distance is None or distance <= _SAFE_CAMELOT


def _scored_safe(current: TrackFacts, item: TrackFacts) -> Choice:
    delta = bpm_delta(current.bpm, item.bpm)
    distance = camelot_distance(current.camelot, item.camelot)
    energy = abs(current.energy - item.energy)
    key_penalty = 1.5 if distance is None else float(distance)
    section_penalty = 0.0 if item.section in _EASY_SECTIONS else 0.35
    score = 4.0 * delta + 2.0 * key_penalty + 3.0 * energy + section_penalty
    return Choice(item.track_id, "safe", score, delta, distance, energy)


def _steered(
    current: TrackFacts,
    pool: list[TrackFacts],
    *,
    direction: str,
    genre: str | None,
) -> Choice:
    gated = [
        item
        for item in pool
        if bpm_delta(current.bpm, item.bpm) <= _STEERED_BPM
        and _key_within(current, item, _STEERED_CAMELOT)
    ]
    ranked = gated or pool
    sign = 1.0 if direction == "up" else -1.0

    def score_of(item: TrackFacts) -> Choice:
        delta = bpm_delta(current.bpm, item.bpm)
        distance = camelot_distance(current.camelot, item.camelot)
        energy_delta = item.energy - current.energy
        key_penalty = 1.5 if distance is None else float(distance)
        genre_penalty = 0.0
        if genre:
            genre_penalty = 0.0 if _same_genre(item.genre, genre) else 0.8
        section_penalty = 0.4 if item.section == "drop" else 0.2
        score = (
            2.0 * delta + key_penalty + genre_penalty + section_penalty - 6.0 * sign * energy_delta
        )
        return Choice(
            item.track_id,
            "steered",
            score,
            delta,
            distance,
            abs(energy_delta),
        )

    return min((score_of(item) for item in ranked), key=lambda item: (item.score, item.track_id))


def _exploratory(current: TrackFacts, pool: list[TrackFacts]) -> Choice:
    gated = [
        item
        for item in pool
        if bpm_delta(current.bpm, item.bpm) <= _EXPLORE_BPM
        and _key_within(current, item, _EXPLORE_CAMELOT)
    ]
    ranked = gated or pool

    def surprise(item: TrackFacts) -> Choice:
        delta = bpm_delta(current.bpm, item.bpm)
        distance = camelot_distance(current.camelot, item.camelot)
        energy = abs(current.energy - item.energy)
        key_part = 1.0 if distance is None else float(distance)
        section_part = 0.6 if item.section != current.section else 0.0
        score = 1.2 * energy + key_part + 2.0 * delta + section_part
        return Choice(item.track_id, "exploratory", score, delta, distance, energy)

    return max((surprise(item) for item in ranked), key=lambda item: (item.score, item.track_id))


def _key_within(current: TrackFacts, item: TrackFacts, limit: int) -> bool:
    distance = camelot_distance(current.camelot, item.camelot)
    return distance is None or distance <= limit


def _same_genre(left: str | None, right: str) -> bool:
    if left is None:
        return False
    return left.casefold() == right.casefold()


def _folded_ratio(left: float, right: float) -> float:
    if left <= 0 or right <= 0:
        return math.inf
    ratio = max(left, right) / min(left, right)
    if ratio >= 1.5:
        folded = ratio / 2.0
        if folded < 1.0:
            folded = 1.0 / folded
        if abs(folded - 1.0) < abs(ratio - 1.0):
            ratio = folded
    return ratio


def facts_from_document(document: Mapping[str, object]) -> TrackFacts:
    """Build selector features from one ``analysis/0.1`` document."""
    bpm = document.get("bpm")
    if isinstance(bpm, bool) or not isinstance(bpm, (int, float)) or float(bpm) <= 0:
        raise SelectorError("document has no bpm")
    energy = _mean_level(document.get("energy"))
    section = _entry_section(document.get("sections"))
    key = document.get("key")
    camelot = None
    if isinstance(key, Mapping):
        code = key.get("camelot")
        camelot = str(code) if isinstance(code, str) and code else None
    genre = document.get("genre")
    return TrackFacts(
        track_id=_document_track_id(document),
        bpm=float(bpm),
        camelot=camelot,
        energy=energy,
        section=section,
        genre=str(genre) if isinstance(genre, str) and genre else None,
    )


def _document_track_id(document: Mapping[str, object]) -> str:
    isrc = document.get("isrc")
    if isinstance(isrc, str) and isrc:
        return f"isrc:{isrc}"
    return f"hash:{document.get('content_sha256', '')}"


def _mean_level(energy: object) -> float:
    if not isinstance(energy, Mapping):
        return 0.5
    levels = energy.get("energy")
    if not isinstance(levels, list) or not levels:
        return 0.5
    numbers = [
        float(item)
        for item in levels
        if isinstance(item, (int, float)) and not isinstance(item, bool)
    ]
    if not numbers:
        return 0.5
    mean = sum(numbers) / len(numbers)
    return min(1.0, max(0.0, mean))


def _entry_section(sections: object) -> str:
    if not isinstance(sections, list) or not sections:
        return "intro"
    first = sections[0]
    if isinstance(first, Mapping) and isinstance(first.get("label"), str):
        return str(first["label"])
    return "intro"


def _camelot(code: str | None) -> tuple[int, str] | None:
    if code is None:
        return None
    text = code.strip().upper()
    if len(text) < 2 or text[-1] not in {"A", "B"}:
        return None
    number_text = text[:-1]
    if not number_text.isdigit():
        return None
    number = int(number_text)
    if not 1 <= number <= 12:
        return None
    return number, text[-1]
