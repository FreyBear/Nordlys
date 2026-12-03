"""Guards for optional packages that CI does not install."""

from __future__ import annotations

import importlib.util

import pytest

from nordlys_engine.analysis.errors import StemsUnavailable
from nordlys_engine.analysis.stems import require_demucs


def test_stems_flag_explains_the_missing_extra() -> None:
    if importlib.util.find_spec("demucs") is not None:
        pytest.skip("demucs is installed")
    with pytest.raises(StemsUnavailable, match="analysis"):
        require_demucs()
