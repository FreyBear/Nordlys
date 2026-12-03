"""Offline look-ahead music analysis.

Beat This!, librosa, Demucs and matplotlib are optional and are not imported
here. The NumPy pipeline (energy, onset, autocorrelation beats, drop rules)
runs without them.
"""

from nordlys_engine.analysis.constants import ANALYSIS_SCHEMA, ANALYSIS_VERSION
from nordlys_engine.analysis.pipeline import analyze_path, analyze_samples

__all__ = [
    "ANALYSIS_SCHEMA",
    "ANALYSIS_VERSION",
    "analyze_path",
    "analyze_samples",
]
