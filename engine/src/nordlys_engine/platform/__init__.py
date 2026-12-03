"""Operating-system adapters.

All OS-specific code belongs in this package. Paths come from
:mod:`nordlys_engine.platform.paths`. Playback through miniaudio is loaded
on demand from :mod:`nordlys_engine.platform.miniaudio_output`.
"""

from nordlys_engine.platform.paths import (
    directories,
    user_cache_dir,
    user_config_dir,
    user_data_dir,
)

__all__ = [
    "directories",
    "user_cache_dir",
    "user_config_dir",
    "user_data_dir",
]
