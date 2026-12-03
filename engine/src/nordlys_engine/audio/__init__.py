"""Audio engine.

Phase 2 is one deck with play, pause and seek. Phase 4 adds more decks
on the same player. The output sits behind
:class:`~nordlys_engine.audio.backend.AudioBackend`. The measured choice
is miniaudio (ADR-023); the null backend needs no native library.
Time-stretch lives in ``nordlys_engine.transitions`` (ADR-030).
"""

from nordlys_engine.audio.backend import (
    AudioBackend,
    AudioOutputError,
    ManualBackend,
    NullBackend,
    open_backend,
)
from nordlys_engine.audio.player import Player, PlayerError

__all__ = [
    "AudioBackend",
    "AudioOutputError",
    "ManualBackend",
    "NullBackend",
    "Player",
    "PlayerError",
    "open_backend",
]
