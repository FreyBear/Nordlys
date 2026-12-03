"""Shared constants for the Phase 1 analysis pipeline.

Band edges, the FFT size and the algorithm version are part of the stored
result. Bump ``ANALYSIS_VERSION`` when the musical output changes so existing
SQLite rows are analysed again.
"""

ANALYSIS_SCHEMA = "analysis/0.1"
ANALYSIS_VERSION = "phase1-1"

TARGET_SAMPLE_RATE = 22050
FFT_SIZE = 2048
HOP_LENGTH = 512

# Kick/bass, body, and brightness. These are analysis bands, not a mixer EQ.
LOW_BAND_HZ = (20.0, 150.0)
MID_BAND_HZ = (150.0, 2000.0)
HIGH_BAND_HZ = (2000.0, 10000.0)

# Autocorrelation search range for the fallback beat tracker.
BPM_MIN = 70.0
BPM_MAX = 180.0

# Beat This! checkpoint. ``final0`` is the published main model (MIT weights
# downloaded on first use). DBN post-processing is never requested: it imports
# madmom, whose models are non-commercial.
BEAT_THIS_CHECKPOINT = "final0"

# Non-quantized Demucs model. Quantized names such as ``mdx_extra_q`` load
# diffq, which is CC BY-NC, and are not used.
DEMUCS_MODEL = "htdemucs"

AUDIO_SUFFIXES = frozenset(
    {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".aiff", ".aif", ".opus", ".wma"}
)
