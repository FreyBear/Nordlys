"""SQLite storage for tracks and analysis.

The file hash is the primary identity. ISRC is a second index when the tags
contain one: the same ISRC with a different hash (a remaster, a different
edit) is a different row. Re-running the CLI skips a hash that already has
the current ``analysis_version``.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nordlys_engine.library.errors import LibrarySchemaError
from nordlys_engine.library.tags import TrackTags
from nordlys_engine.platform.paths import user_data_dir

SCHEMA_VERSION = 2

_CREATE = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY,
    content_sha256 TEXT NOT NULL UNIQUE,
    isrc TEXT,
    path TEXT NOT NULL,
    title TEXT,
    artist TEXT,
    album TEXT,
    genre TEXT,
    year TEXT,
    duration_s REAL NOT NULL,
    sample_rate INTEGER NOT NULL,
    channels INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tracks_isrc ON tracks(isrc);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY,
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    analysis_version TEXT NOT NULL,
    schema TEXT NOT NULL,
    created_at TEXT NOT NULL,
    bpm REAL,
    beat_source TEXT NOT NULL,
    beat_confidence REAL NOT NULL,
    downbeat_confidence REAL NOT NULL,
    key_name TEXT,
    key_scale TEXT,
    camelot TEXT,
    key_confidence REAL,
    phrase_bars INTEGER NOT NULL,
    feature_backend TEXT NOT NULL,
    device TEXT NOT NULL,
    stems_used INTEGER NOT NULL,
    UNIQUE(track_id, analysis_version)
);
CREATE TABLE IF NOT EXISTS beats (
    analysis_id INTEGER PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
    beat_times_json TEXT NOT NULL,
    downbeat_times_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS energy (
    analysis_id INTEGER PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
    hop_s REAL NOT NULL,
    times_json TEXT NOT NULL,
    energy_json TEXT NOT NULL,
    low_json TEXT NOT NULL,
    mid_json TEXT NOT NULL,
    high_json TEXT NOT NULL,
    onset_json TEXT NOT NULL,
    centroid_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY,
    analysis_id INTEGER NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    start_s REAL NOT NULL,
    end_s REAL NOT NULL,
    label TEXT NOT NULL,
    confidence REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS phrases (
    id INTEGER PRIMARY KEY,
    analysis_id INTEGER NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    start_s REAL NOT NULL,
    end_s REAL NOT NULL,
    bar_start INTEGER NOT NULL,
    bars INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transitions_log (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    plan_version INTEGER NOT NULL,
    kind TEXT NOT NULL,
    from_track TEXT NOT NULL,
    to_track TEXT NOT NULL,
    at_ms INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    tempo_ratio REAL NOT NULL
);
"""

_TRANSITIONS = """
CREATE TABLE IF NOT EXISTS transitions_log (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    plan_version INTEGER NOT NULL,
    kind TEXT NOT NULL,
    from_track TEXT NOT NULL,
    to_track TEXT NOT NULL,
    at_ms INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    tempo_ratio REAL NOT NULL
);
"""


def default_library_path() -> Path:
    """SQLite path in the platform data directory. Does not create it."""
    return user_data_dir() / "library.sqlite"


class LibraryStore:
    """One SQLite file. Callers pass the path; nothing here is a process global."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> LibraryStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def has_analysis(self, content_sha256: str, analysis_version: str) -> bool:
        row = self._conn.execute(
            """
            SELECT 1
            FROM tracks AS t
            JOIN analyses AS a ON a.track_id = t.id
            WHERE t.content_sha256 = ? AND a.analysis_version = ?
            """,
            (content_sha256, analysis_version),
        ).fetchone()
        return row is not None

    def save_document(self, document: Mapping[str, Any]) -> None:
        """Insert or replace the analysis for this hash and analysis version."""
        version = str(document["analysis_version"])
        now = _now()
        key = document.get("key")
        key_name = key_scale = camelot = None
        key_confidence = None
        if isinstance(key, Mapping):
            key_name = key.get("name")
            key_scale = key.get("scale")
            camelot = key.get("camelot")
            key_confidence = key.get("confidence")
        energy = document["energy"]
        with self._conn:
            track_id = self._upsert_track(document, now)
            self._conn.execute(
                "DELETE FROM analyses WHERE track_id = ? AND analysis_version = ?",
                (track_id, version),
            )
            cursor = self._conn.execute(
                """
                INSERT INTO analyses (
                    track_id, analysis_version, schema, created_at, bpm, beat_source,
                    beat_confidence, downbeat_confidence, key_name, key_scale, camelot,
                    key_confidence, phrase_bars, feature_backend, device, stems_used
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    track_id,
                    version,
                    str(document["schema"]),
                    now,
                    document.get("bpm"),
                    str(document["beat_source"]),
                    float(document["beat_confidence"]),
                    float(document["downbeat_confidence"]),
                    key_name,
                    key_scale,
                    camelot,
                    key_confidence,
                    int(document["phrase_bars"]),
                    str(document["feature_backend"]),
                    str(document["device"]),
                    1 if document["stems_used"] else 0,
                ),
            )
            analysis_id = int(cursor.lastrowid or 0)
            self._conn.execute(
                """
                INSERT INTO beats (analysis_id, beat_times_json, downbeat_times_json)
                VALUES (?, ?, ?)
                """,
                (
                    analysis_id,
                    _dump(document["beats_s"]),
                    _dump(document["downbeats_s"]),
                ),
            )
            self._conn.execute(
                """
                INSERT INTO energy (
                    analysis_id, hop_s, times_json, energy_json, low_json, mid_json,
                    high_json, onset_json, centroid_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    float(energy["hop_s"]),
                    _dump(energy["times_s"]),
                    _dump(energy["energy"]),
                    _dump(energy["low"]),
                    _dump(energy["mid"]),
                    _dump(energy["high"]),
                    _dump(energy["onset"]),
                    _dump(energy["centroid_hz"]),
                ),
            )
            self._conn.executemany(
                """
                INSERT INTO sections (analysis_id, start_s, end_s, label, confidence)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        analysis_id,
                        float(section["start_s"]),
                        float(section["end_s"]),
                        str(section["label"]),
                        float(section["confidence"]),
                    )
                    for section in document["sections"]
                ],
            )
            self._conn.executemany(
                """
                INSERT INTO phrases (analysis_id, start_s, end_s, bar_start, bars)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        analysis_id,
                        float(phrase["start_s"]),
                        float(phrase["end_s"]),
                        int(phrase["bar_start"]),
                        int(phrase["bars"]),
                    )
                    for phrase in document["phrases"]
                ],
            )

    def update_track_location(
        self,
        content_sha256: str,
        path: Path,
        tags: TrackTags,
    ) -> None:
        """Point an existing hash at a new path and refresh its tags."""
        with self._conn:
            self._conn.execute(
                """
                UPDATE tracks
                SET path = ?, title = ?, artist = ?, album = ?, genre = ?, year = ?,
                    isrc = ?, updated_at = ?
                WHERE content_sha256 = ?
                """,
                (
                    str(path),
                    tags.title,
                    tags.artist,
                    tags.album,
                    tags.genre,
                    tags.year,
                    tags.isrc,
                    _now(),
                    content_sha256,
                ),
            )

    def get_document(self, content_sha256: str, analysis_version: str) -> dict[str, Any] | None:
        """Rebuild the JSON document for one hash and analysis version."""
        row = self._conn.execute(
            """
            SELECT t.*, a.*
            FROM tracks AS t
            JOIN analyses AS a ON a.track_id = t.id
            WHERE t.content_sha256 = ? AND a.analysis_version = ?
            """,
            (content_sha256, analysis_version),
        ).fetchone()
        if row is None:
            return None
        analysis_id = int(row["id"])
        # The JOIN makes ``id`` the analysis id because analyses is listed second
        # only if SQLite keeps the last duplicate name. Select it explicitly.
        analysis_id = int(
            self._conn.execute(
                """
                SELECT a.id AS analysis_id
                FROM tracks AS t
                JOIN analyses AS a ON a.track_id = t.id
                WHERE t.content_sha256 = ? AND a.analysis_version = ?
                """,
                (content_sha256, analysis_version),
            ).fetchone()["analysis_id"]
        )
        beats = self._conn.execute(
            "SELECT beat_times_json, downbeat_times_json FROM beats WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
        energy = self._conn.execute(
            "SELECT * FROM energy WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
        sections = self._conn.execute(
            """
            SELECT start_s, end_s, label, confidence
            FROM sections WHERE analysis_id = ? ORDER BY start_s, id
            """,
            (analysis_id,),
        ).fetchall()
        phrases = self._conn.execute(
            """
            SELECT start_s, end_s, bar_start, bars
            FROM phrases WHERE analysis_id = ? ORDER BY start_s, id
            """,
            (analysis_id,),
        ).fetchall()
        key = None
        if row["key_name"] is not None:
            key = {
                "name": row["key_name"],
                "scale": row["key_scale"],
                "camelot": row["camelot"],
                "confidence": row["key_confidence"],
            }
        if beats is None or energy is None:
            return None
        return {
            "schema": row["schema"],
            "analysis_version": row["analysis_version"],
            "content_sha256": row["content_sha256"],
            "isrc": row["isrc"],
            "path": row["path"],
            "title": row["title"],
            "artist": row["artist"],
            "album": row["album"],
            "genre": row["genre"],
            "year": row["year"],
            "duration_s": row["duration_s"],
            "sample_rate": row["sample_rate"],
            "channels": row["channels"],
            "bpm": row["bpm"],
            "beat_source": row["beat_source"],
            "beat_confidence": row["beat_confidence"],
            "downbeat_confidence": row["downbeat_confidence"],
            "device": row["device"],
            "stems_used": bool(row["stems_used"]),
            "phrase_bars": row["phrase_bars"],
            "feature_backend": row["feature_backend"],
            "key": key,
            "beats_s": json.loads(beats["beat_times_json"]),
            "downbeats_s": json.loads(beats["downbeat_times_json"]),
            "phrases": [
                {
                    "start_s": phrase["start_s"],
                    "end_s": phrase["end_s"],
                    "bar_start": phrase["bar_start"],
                    "bars": phrase["bars"],
                }
                for phrase in phrases
            ],
            "energy": {
                "hop_s": energy["hop_s"],
                "times_s": json.loads(energy["times_json"]),
                "energy": json.loads(energy["energy_json"]),
                "low": json.loads(energy["low_json"]),
                "mid": json.loads(energy["mid_json"]),
                "high": json.loads(energy["high_json"]),
                "onset": json.loads(energy["onset_json"]),
                "centroid_hz": json.loads(energy["centroid_json"]),
            },
            "sections": [
                {
                    "start_s": section["start_s"],
                    "end_s": section["end_s"],
                    "label": section["label"],
                    "confidence": section["confidence"],
                }
                for section in sections
            ],
            "events": _events_from_sections(sections),
        }

    def find_by_isrc(self, isrc: str) -> list[dict[str, Any]]:
        """Return every stored document whose track tag has this ISRC."""
        rows = self._conn.execute(
            """
            SELECT t.content_sha256, a.analysis_version
            FROM tracks AS t
            JOIN analyses AS a ON a.track_id = t.id
            WHERE t.isrc = ?
            ORDER BY t.content_sha256, a.analysis_version
            """,
            (isrc,),
        ).fetchall()
        documents: list[dict[str, Any]] = []
        for row in rows:
            document = self.get_document(str(row["content_sha256"]), str(row["analysis_version"]))
            if document is not None:
                documents.append(document)
        return documents

    def list_documents(self, analysis_version: str) -> list[dict[str, Any]]:
        """Every stored document at one analysis version, ordered by hash."""
        rows = self._conn.execute(
            """
            SELECT t.content_sha256 AS content_sha256
            FROM tracks AS t
            JOIN analyses AS a ON a.track_id = t.id
            WHERE a.analysis_version = ?
            ORDER BY t.content_sha256
            """,
            (analysis_version,),
        ).fetchall()
        documents: list[dict[str, Any]] = []
        for row in rows:
            document = self.get_document(str(row["content_sha256"]), analysis_version)
            if document is not None:
                documents.append(document)
        return documents

    def log_transition(
        self,
        *,
        plan_version: int,
        kind: str,
        from_track: str,
        to_track: str,
        at_ms: int,
        duration_ms: int,
        tempo_ratio: float,
    ) -> None:
        """Append one planned transition. The player calls this on go-to-next."""
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO transitions_log (
                    created_at, plan_version, kind, from_track, to_track,
                    at_ms, duration_ms, tempo_ratio
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _now(),
                    plan_version,
                    kind,
                    from_track,
                    to_track,
                    at_ms,
                    duration_ms,
                    tempo_ratio,
                ),
            )

    def transition_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM transitions_log").fetchone()
        return int(row["n"]) if row is not None else 0

    def _upsert_track(self, document: Mapping[str, Any], now: str) -> int:
        digest = str(document["content_sha256"])
        existing = self._conn.execute(
            "SELECT id FROM tracks WHERE content_sha256 = ?",
            (digest,),
        ).fetchone()
        fields = (
            document.get("isrc"),
            str(document["path"]),
            document.get("title"),
            document.get("artist"),
            document.get("album"),
            document.get("genre"),
            document.get("year"),
            float(document["duration_s"]),
            int(document["sample_rate"]),
            int(document["channels"]),
            now,
            digest,
        )
        if existing is None:
            cursor = self._conn.execute(
                """
                INSERT INTO tracks (
                    isrc, path, title, artist, album, genre, year, duration_s,
                    sample_rate, channels, updated_at, content_sha256
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                fields,
            )
            return int(cursor.lastrowid or 0)
        track_id = int(existing["id"])
        self._conn.execute(
            """
            UPDATE tracks
            SET isrc = ?, path = ?, title = ?, artist = ?, album = ?, genre = ?,
                year = ?, duration_s = ?, sample_rate = ?, channels = ?, updated_at = ?
            WHERE content_sha256 = ?
            """,
            fields,
        )
        return track_id

    def _migrate(self) -> None:
        row = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_meta'"
        ).fetchone()
        if row is None:
            self._conn.executescript(_CREATE)
            self._conn.execute(
                "INSERT INTO schema_meta (key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            self._conn.commit()
            return
        current = self._conn.execute(
            "SELECT value FROM schema_meta WHERE key = 'schema_version'"
        ).fetchone()
        version = int(current["value"]) if current is not None else 0
        if version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION or version < 1:
            raise LibrarySchemaError(
                f"{self.path} has schema version {version}; this build expects {SCHEMA_VERSION}"
            )
        if version < 2:
            self._conn.executescript(_TRANSITIONS)
            self._conn.execute(
                "UPDATE schema_meta SET value = ? WHERE key = 'schema_version'",
                (str(SCHEMA_VERSION),),
            )
            self._conn.commit()


def _events_from_sections(sections: list[sqlite3.Row]) -> list[dict[str, Any]]:
    labels = {"drop": "drop", "buildup": "buildup_start", "breakdown": "breakdown"}
    events: list[dict[str, Any]] = []
    for section in sections:
        label = labels.get(str(section["label"]))
        if label is None:
            continue
        events.append(
            {
                "time_s": section["start_s"],
                "label": label,
                "confidence": section["confidence"],
            }
        )
    return events


def _dump(values: object) -> str:
    return json.dumps(values, separators=(",", ":"))


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()
