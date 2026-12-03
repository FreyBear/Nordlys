"""Next-track selector.

Safe, Steered, Exploratory and Manual (ADR-031). The levels share one
feature set: BPM, Camelot distance, energy and section.
"""

from nordlys_engine.selector.choose import (
    LEVELS,
    Choice,
    SelectorError,
    TrackFacts,
    bpm_delta,
    camelot_distance,
    choose,
    facts_from_document,
)

__all__ = [
    "LEVELS",
    "Choice",
    "SelectorError",
    "TrackFacts",
    "bpm_delta",
    "camelot_distance",
    "choose",
    "facts_from_document",
]
