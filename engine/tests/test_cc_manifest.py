"""The committed evaluation list records license and attribution, not audio."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "download_cc_tracks.py"


def _load_manifest() -> list[dict[str, object]]:
    spec = importlib.util.spec_from_file_location("download_cc_tracks", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.load_manifest(_SCRIPT.parent / "cc_tracks.json")


def test_manifest_is_attribution_only_and_names_the_files() -> None:
    tracks = _load_manifest()
    assert len(tracks) >= 5
    filenames = set()
    for track in tracks:
        assert str(track["download_url"]).startswith("https://ccmixter.org/")
        assert str(track["attribution"])
        size = track["expected_bytes"]
        assert isinstance(size, int) and not isinstance(size, bool)
        assert size > 100_000
        filenames.add(track["filename"])
    assert len(filenames) == len(tracks)
