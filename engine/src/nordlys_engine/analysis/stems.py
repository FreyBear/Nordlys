"""Optional Demucs separation.

Used only when the caller passes ``use_stems=True``. The default model is the
non-quantized ``htdemucs`` checkpoint. Quantized Demucs models import diffq
(CC BY-NC) and are not loaded. ``shifts=0`` keeps the separation deterministic.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass

import numpy as np

from nordlys_engine.analysis.constants import DEMUCS_MODEL
from nordlys_engine.analysis.errors import StemsUnavailable
from nordlys_engine.analysis.features import resample_linear


@dataclass(frozen=True)
class Stems:
    """Mono stems at the same rate and length as the mixture that was passed in."""

    drums: np.ndarray
    bass: np.ndarray
    other: np.ndarray
    vocals: np.ndarray


def demucs_available() -> bool:
    """Return whether the Demucs package is installed."""
    return importlib.util.find_spec("demucs") is not None


def require_demucs() -> None:
    """Raise a clear error when ``--stems`` cannot run."""
    if not demucs_available():
        raise StemsUnavailable(
            "Demucs is not installed. Re-run with the analysis extra: "
            'python -m pip install -e "./engine[analysis]"'
        )


class StemSeparator:
    """One loaded Demucs model, reused across files in a folder."""

    def __init__(self, device: str, model: str = DEMUCS_MODEL) -> None:
        require_demucs()
        from demucs.api import Separator

        # shifts=0 disables the random time-shift ensemble.
        self._separator = Separator(model=model, device=device, shifts=0, progress=False)

    def separate(self, samples: np.ndarray, sample_rate: int) -> Stems:
        """Separate mono or stereo-ready audio and return mono stems."""
        import torch
        from demucs.audio import convert_audio

        mono = np.asarray(samples, dtype=np.float32)
        if mono.ndim != 1:
            raise ValueError("stems expect a mono mixture")
        waveform = torch.from_numpy(mono).unsqueeze(0)
        converted = convert_audio(
            waveform,
            sample_rate,
            int(self._separator.samplerate),
            int(self._separator.audio_channels),
        )
        _reference, separated = self._separator.separate_tensor(
            converted,
            sr=int(self._separator.samplerate),
        )
        target_length = mono.size
        stems = {
            name: _fit(
                tensor.detach().cpu().numpy(),
                int(self._separator.samplerate),
                sample_rate,
                target_length,
            )
            for name, tensor in separated.items()
        }
        return Stems(
            drums=stems["drums"],
            bass=stems["bass"],
            other=stems["other"],
            vocals=stems["vocals"],
        )


def _fit(audio: np.ndarray, source_rate: int, target_rate: int, length: int) -> np.ndarray:
    data = np.asarray(audio, dtype=np.float64)
    if data.ndim == 2:
        data = data.mean(axis=0)
    if source_rate != target_rate:
        data = resample_linear(data, source_rate, target_rate)
    if data.size > length:
        return data[:length]
    if data.size < length:
        return np.pad(data, (0, length - data.size))
    return data
