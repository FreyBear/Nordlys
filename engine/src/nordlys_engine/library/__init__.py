"""Local music library.

Indexes nothing by itself. Callers pass a folder to the analysis CLI, which
stores tags and analysis in SQLite. Audio files stay where the user put them.
"""

from nordlys_engine.library.hashing import sha256_file
from nordlys_engine.library.store import LibraryStore, default_library_path
from nordlys_engine.library.tags import TrackTags, read_tags

__all__ = [
    "LibraryStore",
    "TrackTags",
    "default_library_path",
    "read_tags",
    "sha256_file",
]
