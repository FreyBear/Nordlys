"""Decode an audio file to mono float samples.

PCM WAV is read with the standard library so CI does not need a native codec.
Every other format needs librosa from the analysis extra. That choice is only
the analysis decoder. The playback backend is still undecided.
"""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nordlys_engine.analysis.errors import AudioDecodeError
from nordlys_engine.analysis.features import librosa_available


@dataclass(frozen=True)
class LoadedAudio:
    """Mono audio at the file's sample rate, plus the original channel count."""

    samples: np.ndarray
    sample_rate: int
    channels: int


def load_audio(path: Path) -> LoadedAudio:
    """Load ``path``. WAV is always attempted with the standard library first."""
    suffix = path.suffix.lower()
    if suffix == ".wav":
        try:
            return _load_wav(path)
        except AudioDecodeError:
            if not librosa_available():
                raise
    if librosa_available():
        return _load_librosa(path)
    raise AudioDecodeError(
        f"{path.name}: only PCM WAV is supported without the analysis extra. "
        'Install it with: python -m pip install -e "./engine[analysis]". '
        "MP3 and M4A may also need ffmpeg on PATH."
    )


def _load_wav(path: Path) -> LoadedAudio:
    try:
        handle = wave.open(str(path), "rb")
    except wave.Error as exc:
        raise AudioDecodeError(f"{path.name}: {exc}") from exc
    with handle:
        channels = handle.getnchannels()
        sample_rate = handle.getframerate()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if channels < 1 or sample_rate < 1:
        raise AudioDecodeError(f"{path.name}: invalid WAV header")
    try:
        interleaved = _pcm_to_float(frames, width)
    except AudioDecodeError as exc:
        raise AudioDecodeError(f"{path.name}: {exc}") from exc
    if interleaved.size % channels != 0:
        raise AudioDecodeError(f"{path.name}: incomplete WAV frame")
    shaped = interleaved.reshape(-1, channels)
    mono = shaped.mean(axis=1) if channels > 1 else shaped[:, 0]
    return LoadedAudio(mono.astype(np.float64), int(sample_rate), int(channels))


def _pcm_to_float(frames: bytes, width: int) -> np.ndarray:
    if width == 1:
        return (np.frombuffer(frames, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    if width == 2:
        return np.frombuffer(frames, dtype="<i2").astype(np.float64) / 32768.0
    if width == 3:
        return _pcm24_to_float(frames)
    if width == 4:
        return np.frombuffer(frames, dtype="<i4").astype(np.float64) / 2147483648.0
    raise AudioDecodeError(f"unsupported PCM width {width}")


def _pcm24_to_float(frames: bytes) -> np.ndarray:
    raw = np.frombuffer(frames, dtype=np.uint8)
    if raw.size % 3 != 0:
        raise AudioDecodeError("truncated 24-bit PCM")
    triples = raw.reshape(-1, 3).astype(np.int32)
    values = triples[:, 0] | (triples[:, 1] << 8) | (triples[:, 2] << 16)
    values = np.where(values >= 0x800000, values - 0x1000000, values)
    return values.astype(np.float64) / float(0x800000)


def _load_librosa(path: Path) -> LoadedAudio:
    import librosa

    try:
        audio, sample_rate = librosa.load(path, sr=None, mono=False)
    except Exception as exc:
        raise AudioDecodeError(
            f"{path.name}: librosa could not decode this file ({exc}). "
            "MP3 and M4A often need ffmpeg on PATH."
        ) from exc
    data = np.asarray(audio, dtype=np.float64)
    if data.ndim == 1:
        channels = 1
        mono = data
    elif data.ndim == 2:
        channels = int(data.shape[0])
        mono = data.mean(axis=0)
    else:
        raise AudioDecodeError(f"{path.name}: unexpected audio shape {data.shape}")
    if mono.size == 0 or int(sample_rate) < 1:
        raise AudioDecodeError(f"{path.name}: empty audio")
    return LoadedAudio(mono, int(sample_rate), channels)
