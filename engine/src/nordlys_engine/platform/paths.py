"""Application directories from platformdirs.

Callers get ``pathlib.Path`` values. Nothing here creates directories or
hardcodes ``/`` or ``\\``. Windows and macOS use one folder for data and
config; the cache directory is separate on every supported OS.
"""

from pathlib import Path

from platformdirs import PlatformDirs

_APP_NAME = "Nordlys"


def directories() -> PlatformDirs:
    """Return Nordlys directories with no extra author folder."""
    return PlatformDirs(appname=_APP_NAME, appauthor=False)


def user_data_dir() -> Path:
    """Directory for library indexes and other user data."""
    return Path(directories().user_data_dir)


def user_config_dir() -> Path:
    """Directory for user configuration."""
    return Path(directories().user_config_dir)


def user_cache_dir() -> Path:
    """Directory for disposable cache data."""
    return Path(directories().user_cache_dir)
