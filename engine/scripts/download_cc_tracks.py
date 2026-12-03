"""Download the Creative Commons evaluation tracks listed in cc_tracks.json.

Audio is written under ``eval-audio/`` (gitignored). Attribution is copied
next to the files. Nothing here is committed.
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import urllib.request
from pathlib import Path

# ccMixter sometimes sends a header line longer than the stdlib default.
http.client._MAXLINE = 1024 * 1024

MANIFEST = Path(__file__).resolve().parent / "cc_tracks.json"
_USER_AGENT = "Nordlys/0.1 (evaluation download; attribution recorded)"
_REQUIRED = (
    "title",
    "artist",
    "license_name",
    "license_url",
    "page_url",
    "download_url",
    "filename",
    "expected_bytes",
    "attribution",
)


def load_manifest(path: Path) -> list[dict[str, object]]:
    """Load and check the committed track list."""
    document = json.loads(path.read_text(encoding="utf-8"))
    tracks = document.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise SystemExit(f"{path} has no tracks")
    for track in tracks:
        if not isinstance(track, dict):
            raise SystemExit(f"{path} has a track that is not an object")
        missing = [key for key in _REQUIRED if key not in track]
        if missing:
            raise SystemExit(f"{track.get('title')} is missing {', '.join(missing)}")
        license_name = str(track["license_name"]).lower()
        license_url = str(track["license_url"])
        if "noncommercial" in license_name or "/by-nc" in license_url:
            raise SystemExit(f"{track['title']} is not Attribution-only")
        if not license_url.startswith("http://creativecommons.org/licenses/by/"):
            raise SystemExit(f"{track['title']} has an unexpected license URL")
        filename = str(track["filename"])
        if filename != Path(filename).name or not filename.endswith(".mp3"):
            raise SystemExit(f"unsafe filename: {filename}")
    return tracks


def download(url: str, dest: Path, *, referer: str, expected_bytes: int) -> None:
    """Download one file and reject HTML error pages and the wrong length."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": _USER_AGENT, "Referer": referer},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = response.read()
    if payload.lstrip().lower().startswith((b"<!doctype", b"<html", b"<htm")):
        raise RuntimeError(f"{url} returned HTML, not audio")
    if len(payload) != expected_bytes:
        raise RuntimeError(f"{dest.name}: expected {expected_bytes} bytes, got {len(payload)}")
    dest.write_bytes(payload)


def main(argv: list[str] | None = None) -> int:
    """Download every track that is not already present with the expected size."""
    parser = argparse.ArgumentParser(description="Download CC BY evaluation tracks.")
    parser.add_argument("--dest", type=Path, default=Path("eval-audio"))
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args(argv)
    tracks = load_manifest(args.manifest)
    audio_dir = args.dest / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for track in tracks:
        filename = str(track["filename"])
        target = audio_dir / filename
        expected_raw = track["expected_bytes"]
        if isinstance(expected_raw, bool) or not isinstance(expected_raw, int):
            raise SystemExit(f"{filename} has no integer expected_bytes")
        expected = expected_raw
        if target.is_file() and target.stat().st_size == expected:
            print(f"skip {filename}")
            continue
        print(f"get {filename}")
        download(
            str(track["download_url"]),
            target,
            referer=str(track["page_url"]),
            expected_bytes=expected,
        )
    attribution = {
        "tracks": [
            {
                "filename": track["filename"],
                "title": track["title"],
                "artist": track["artist"],
                "featuring": track.get("featuring"),
                "license_name": track["license_name"],
                "license_url": track["license_url"],
                "page_url": track["page_url"],
                "publisher_bpm": track.get("publisher_bpm"),
                "attribution": track["attribution"],
            }
            for track in tracks
        ]
    }
    (args.dest / "ATTRIBUTION.json").write_text(
        json.dumps(attribution, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.dest / 'ATTRIBUTION.json'}")
    print("These files stay outside the git repo. Quote the attribution if you share results.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
