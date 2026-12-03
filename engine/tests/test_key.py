"""Key and Camelot checks. The chord is synthesized, not recorded."""

from __future__ import annotations

import numpy as np
from tests.synthetic import synth_chord

from nordlys_engine.analysis.key import MAJOR_PROFILE, detect_key, match_key

SAMPLE_RATE = 22050


def test_profile_rotation_finds_d_major() -> None:
    chroma = np.roll(MAJOR_PROFILE, 2)
    key = match_key(chroma)
    assert key is not None
    assert key.name == "D"
    assert key.scale == "major"
    assert key.camelot == "10B"


def test_c_major_chord() -> None:
    audio = synth_chord(SAMPLE_RATE, 261.63, (0, 4, 7), seconds=4.0)
    key = detect_key(audio, SAMPLE_RATE)
    assert key is not None
    assert key.name == "C"
    assert key.scale == "major"
    assert key.camelot == "8B"
    assert key.confidence > 0.3


def test_a_minor_chord() -> None:
    audio = synth_chord(SAMPLE_RATE, 220.0, (0, 3, 7), seconds=4.0)
    key = detect_key(audio, SAMPLE_RATE)
    assert key is not None
    assert key.name == "A"
    assert key.scale == "minor"
    assert key.camelot == "8A"


def test_silence_has_no_key() -> None:
    assert detect_key(np.zeros(SAMPLE_RATE * 2, dtype=np.float32), SAMPLE_RATE) is None
