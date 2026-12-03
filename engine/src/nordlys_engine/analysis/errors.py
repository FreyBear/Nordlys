"""Errors the analysis pipeline raises on purpose."""


class AnalysisError(Exception):
    """Base class for expected analysis failures."""


class AudioDecodeError(AnalysisError):
    """The file could not be decoded as audio."""


class StemsUnavailable(AnalysisError):
    """Demucs was requested but the analysis extra is not installed."""


class PlotUnavailable(AnalysisError):
    """A PNG export was requested but matplotlib is not installed."""
