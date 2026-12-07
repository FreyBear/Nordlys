"""Decode an audio file to mono float samples.

PCM WAV is read with the standard library so CI does not need a native codec.
Every other format needs librosa from the analysis extra. That choice is only
the analysis decoder. The playback backend is still undecided.
"""

from __future__ import annotations

import array
import importlib.util
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nordlys_engine.analysis.errors import AudioDecodeError
from nordlys_engine.analysis.features import librosa_available, resample_linear

AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"})


def miniaudio_available() -> bool:
    """Return whether the optional miniaudio package is installed."""
    return importlib.util.find_spec("miniaudio") is not None


@dataclass(frozen=True)
class LoadedAudio:
    """Mono audio at the file's sample rate, plus the original channel count."""

    samples: np.ndarray
    sample_rate: int
    channels: int


def load_audio(path: Path) -> LoadedAudio:
    """Load ``path`` to mono float64 samples for analysis.

    PCM WAV uses the standard library first. MP3, FLAC and OGG decode natively
    via miniaudio when installed, falling back to librosa for other formats.
    """
    suffix = path.suffix.lower()
    if suffix == ".wav":
        try:
            return _load_wav(path)
        except AudioDecodeError:
            if not miniaudio_available() and not librosa_available():
                raise
    if miniaudio_available():
        try:
            return _load_miniaudio_mono(path)
        except AudioDecodeError:
            if not librosa_available():
                raise
    if librosa_available():
        return _load_librosa(path)
    raise AudioDecodeError(
        f"{path.name}: only PCM WAV is supported without the audio or analysis extra. "
        'Install with: python -m pip install -e "./engine[audio]" '
        'or "./engine[analysis]".'
    )


def load_stereo_pcm(path: Path, sample_rate: int, total_frames: int) -> array.array[float]:
    """Decode ``path`` into interleaved stereo float32 PCM for Deck playback."""
    expected = max(0, total_frames) * 2
    if expected == 0:
        return array.array("f")
    if miniaudio_available():
        try:
            return _load_miniaudio_stereo(path, sample_rate, total_frames)
        except AudioDecodeError:
            if path.suffix.lower() != ".wav" and not librosa_available():
                raise
    if path.suffix.lower() == ".wav":
        return _load_wav_stereo(path, sample_rate, total_frames)
    if librosa_available():
        return _load_librosa_stereo(path, sample_rate, total_frames)
    raise AudioDecodeError(
        f"{path.name}: cannot decode stereo playback PCM without miniaudio or librosa"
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


def _load_miniaudio_mono(path: Path) -> LoadedAudio:
    import miniaudio

    try:
        info = miniaudio.get_file_info(str(path))
        decoded = miniaudio.decode_file(str(path), output_format=miniaudio.SampleFormat.FLOAT32)
    except Exception as exc:
        raise AudioDecodeError(f"{path.name}: miniaudio decode failed ({exc})") from exc
    data = np.asarray(decoded.samples, dtype=np.float64)
    channels = max(1, int(decoded.nchannels))
    sample_rate = int(decoded.sample_rate)
    if data.size == 0 or sample_rate < 1:
        raise AudioDecodeError(f"{path.name}: empty audio")
    frames = data.size // channels
    shaped = data[: frames * channels].reshape(frames, channels)
    mono = shaped.mean(axis=1) if channels > 1 else shaped[:, 0]
    original_channels = max(1, int(getattr(info, "num_channels", channels)))
    return LoadedAudio(mono, sample_rate, original_channels)


def _load_miniaudio_stereo(path: Path, sample_rate: int, total_frames: int) -> array.array[float]:
    import miniaudio

    try:
        decoded = miniaudio.decode_file(
            str(path),
            output_format=miniaudio.SampleFormat.FLOAT32,
            nchannels=2,
            sample_rate=sample_rate,
        )
    except Exception as exc:
        raise AudioDecodeError(f"{path.name}: miniaudio stereo decode failed ({exc})") from exc
    samples = array.array("f", decoded.samples)
    return _fit_stereo(samples, total_frames)


def _load_wav_stereo(path: Path, sample_rate: int, total_frames: int) -> array.array[float]:
    try:
        handle = wave.open(str(path), "rb")
    except wave.Error as exc:
        raise AudioDecodeError(f"{path.name}: {exc}") from exc
    with handle:
        channels = handle.getnchannels()
        source_rate = handle.getframerate()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if channels < 1 or source_rate < 1:
        raise AudioDecodeError(f"{path.name}: invalid WAV header")
    interleaved = _pcm_to_float(frames, width)
    count = interleaved.size // channels
    shaped = interleaved[: count * channels].reshape(count, channels)
    left = shaped[:, 0]
    right = shaped[:, 1] if channels >= 2 else left
    if source_rate != sample_rate:
        left = resample_linear(left, source_rate, sample_rate)
        right = resample_linear(right, source_rate, sample_rate)
    stereo = np.empty(left.size * 2, dtype=np.float32)
    stereo[0::2] = left.astype(np.float32)
    stereo[1::2] = right.astype(np.float32)
    return _fit_stereo(array.array("f", stereo.tolist()), total_frames)


def _load_librosa_stereo(path: Path, sample_rate: int, total_frames: int) -> array.array[float]:
    import librosa

    try:
        audio, _sr = librosa.load(path, sr=sample_rate, mono=False)
    except Exception as exc:
        raise AudioDecodeError(f"{path.name}: librosa stereo decode failed ({exc})") from exc
    data = np.asarray(audio, dtype=np.float32)
    if data.ndim == 1:
        left = data
        right = data
    else:
        left = data[0]
        right = data[1] if data.shape[0] >= 2 else data[0]
    stereo = np.empty(left.size * 2, dtype=np.float32)
    stereo[0::2] = left
    stereo[1::2] = right
    return _fit_stereo(array.array("f", stereo.tolist()), total_frames)


def _fit_stereo(samples: array.array[float], total_frames: int) -> array.array[float]:
    expected = total_frames * 2
    if len(samples) > expected:
        return samples[:expected]
    if len(samples) < expected:
        samples.extend([0.0] * (expected - len(samples)))
    return samples
