"""Nordlys engine.

Phase 1 analyses audio offline (``nordlys-analyze``). Playback, the timeline
and DMX are not implemented yet.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("nordlys-engine")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
