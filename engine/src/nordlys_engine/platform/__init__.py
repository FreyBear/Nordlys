"""Operating-system adapters.

All OS-specific code belongs in this package. Phase 0 only resolves application
directories through :mod:`nordlys_engine.platform.paths`.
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
