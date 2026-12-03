"""Read title, artist and ISRC. Audio bytes are not copied.

Mutagen is GPL-2.0-or-later, which is compatible with the project's
GPL-3.0-or-later. A missing or unreadable tag is an empty result, not an error:
one bad file must not stop a folder.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_ISRC = re.compile(r"^[A-Z]{2}[A-Z0-9]{3}\d{7}$")
_YEAR = re.compile(r"\d{4}")


@dataclass(frozen=True)
class TrackTags:
    """Tags we store beside the analysis. Empty strings are not used."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    genre: str | None = None
    year: str | None = None
    isrc: str | None = None


def read_tags(path: Path) -> TrackTags:
    """Read tags from a file. Returns empty tags when the file has none."""
    try:
        from mutagen import File, MutagenError
    except ImportError as exc:  # pragma: no cover - mutagen is a required dependency
        raise RuntimeError("mutagen is not installed") from exc
    try:
        audio = File(path)
    except MutagenError as exc:
        logger.warning("could not read tags from %s: %s", path, exc)
        return TrackTags()
    if audio is None or getattr(audio, "tags", None) is None:
        return TrackTags()
    tags = audio.tags
    if hasattr(tags, "getall"):
        return _from_id3(tags)
    if _looks_like_mp4(tags):
        return _from_mp4(tags)
    return _from_mapping(tags)


def normalize_isrc(value: str | None) -> str | None:
    """Return a 12-character ISRC, or None when the tag is not an ISRC."""
    if value is None:
        return None
    compact = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    if _ISRC.fullmatch(compact):
        return compact
    return None


def _from_id3(tags: object) -> TrackTags:
    return TrackTags(
        title=_frame_text(tags, "TIT2"),
        artist=_frame_text(tags, "TPE1"),
        album=_frame_text(tags, "TALB"),
        genre=_clean_genre(_frame_text(tags, "TCON")),
        year=_year(_frame_text(tags, "TDRC") or _frame_text(tags, "TYER")),
        isrc=normalize_isrc(_frame_text(tags, "TSRC")),
    )


def _from_mp4(tags: object) -> TrackTags:
    getter = getattr(tags, "get", None)
    if getter is None:
        return TrackTags()
    isrc_raw = getter("----:com.apple.iTunes:ISRC")
    return TrackTags(
        title=_as_text(getter("\xa9nam")),
        artist=_as_text(getter("\xa9ART")),
        album=_as_text(getter("\xa9alb")),
        genre=_clean_genre(_as_text(getter("\xa9gen"))),
        year=_year(_as_text(getter("\xa9day"))),
        isrc=normalize_isrc(_as_text(isrc_raw)),
    )


def _from_mapping(tags: object) -> TrackTags:
    return TrackTags(
        title=_mapping_text(tags, "title"),
        artist=_mapping_text(tags, "artist"),
        album=_mapping_text(tags, "album"),
        genre=_clean_genre(_mapping_text(tags, "genre")),
        year=_year(_mapping_text(tags, "date", "year")),
        isrc=normalize_isrc(_mapping_text(tags, "isrc")),
    )


def _frame_text(tags: object, frame_id: str) -> str | None:
    getter = getattr(tags, "get", None)
    if getter is None:
        return None
    return _as_text(getter(frame_id))


def _looks_like_mp4(tags: object) -> bool:
    getter = getattr(tags, "get", None)
    if getter is None:
        return False
    return getter("\xa9nam") is not None or getter("----:com.apple.iTunes:ISRC") is not None


def _mapping_text(tags: object, *names: str) -> str | None:
    keys = getattr(tags, "keys", None)
    getter = getattr(tags, "get", None)
    if keys is None or getter is None:
        return None
    lookup = {str(key).lower(): key for key in keys()}
    for name in names:
        key = lookup.get(name.lower())
        if key is not None:
            return _as_text(getter(key))
    return None


def _as_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="replace")
    elif isinstance(value, str):
        text = value
    elif isinstance(value, list | tuple):
        if not value:
            return None
        return _as_text(value[0])
    else:
        nested = getattr(value, "text", None)
        if nested is not None:
            return _as_text(nested)
        data = getattr(value, "data", None)
        if isinstance(data, bytes):
            return _as_text(data)
        text = str(value)
    stripped = text.strip().strip("\x00")
    return stripped or None


def _clean_genre(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"^\(\d+\)", "", value).strip()
    return cleaned or None


def _year(value: str | None) -> str | None:
    if value is None:
        return None
    match = _YEAR.search(value)
    if match is None:
        return None
    return match.group(0)
