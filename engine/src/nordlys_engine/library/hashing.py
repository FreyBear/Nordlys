"""Content identity of an audio file.

The hash is SHA-256 of the file bytes, tags included. Two rips of the same
recording with different tags are different rows. Hashing the decoded PCM
would depend on the decoder and is not used.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_file(path: Path, *, chunk_bytes: int = 1024 * 1024) -> str:
    """Return the lowercase hex SHA-256 of ``path``."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_bytes)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()
