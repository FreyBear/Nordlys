"""Local music library.

Phase 2 reads analysis that a later Phase 1 detector will write. The tables
live in :mod:`nordlys_engine.library.store`. Audio files are never copied
into the database.
"""

from nordlys_engine.library.model import Analysis, BeatMark, EnergyMark, SectionMark
from nordlys_engine.library.store import (
    AnalysisNotFoundError,
    LibraryError,
    LibraryStore,
)
from nordlys_engine.library.synthetic import SYNTHETIC_TRACK_ID, build_synthetic_analysis

__all__ = [
    "SYNTHETIC_TRACK_ID",
    "Analysis",
    "AnalysisNotFoundError",
    "BeatMark",
    "EnergyMark",
    "LibraryError",
    "LibraryStore",
    "SectionMark",
    "build_synthetic_analysis",
]
