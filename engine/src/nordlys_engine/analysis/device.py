"""Choose CPU or an optional GPU for Beat This! and Demucs.

The default is CPU. ``auto`` picks CUDA, then Apple MPS, then CPU. Importing
this module does not import torch.
"""

from __future__ import annotations

import importlib.util
import os
import re

from nordlys_engine.analysis.errors import AnalysisError
from nordlys_engine.platform.paths import user_cache_dir

_DEVICE = re.compile(r"^(cpu|mps|cuda(?::\d+)?)$")


def resolve_device(choice: str) -> str:
    """Return a torch device string. ``auto`` is CPU when torch is missing."""
    if choice == "auto":
        return _auto_device()
    if _DEVICE.fullmatch(choice) is None:
        raise AnalysisError(f"unknown device {choice!r}; use cpu, cuda, mps or auto")
    return choice


def prepare_model_cache() -> None:
    """Put first-run model downloads under the Nordlys cache directory.

    Existing ``TORCH_HOME`` and ``HF_HOME`` values are left alone. Call this
    before importing Beat This! or Demucs.
    """
    cache = user_cache_dir()
    os.environ.setdefault("TORCH_HOME", str(cache / "torch"))
    os.environ.setdefault("HF_HOME", str(cache / "huggingface"))


def _auto_device() -> str:
    if importlib.util.find_spec("torch") is None:
        return "cpu"
    import torch

    if bool(torch.cuda.is_available()):
        return "cuda"
    mps = getattr(torch.backends, "mps", None)
    is_available = getattr(mps, "is_available", None)
    if callable(is_available) and bool(is_available()):
        return "mps"
    return "cpu"
