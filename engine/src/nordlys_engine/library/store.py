"""SQLite store for track analysis.

Beats, sections and energy are rows, not blobs (ADR-018). The connection
may be used from the thread that opens it and from the player thread;
statements take a lock. Audio callbacks do not touch the database: the
player keeps the loaded :class:`Analysis` in memory.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from nordlys_engine.library.model import Analysis, BeatMark, EnergyMark, SectionMark

LIBRARY_SCHEMA_VERSION = "1"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('version', '1');

CREATE TABLE IF NOT EXISTS tracks (
    track_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    sample_rate INTEGER NOT NULL,
    channels INTEGER NOT NULL,
    content_hash TEXT
);

CREATE TABLE IF NOT EXISTS analysis (
    track_id TEXT PRIMARY KEY REFERENCES tracks(track_id) ON DELETE CASCADE,
    analysis_version TEXT NOT NULL,
    bpm REAL NOT NULL,
    beats_per_bar INTEGER NOT NULL,
    phrase_bars INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS beats (
    track_id TEXT NOT NULL REFERENCES tracks(track_id) ON DELETE CASCADE,
    time_ms INTEGER NOT NULL,
    beat_in_bar INTEGER NOT NULL,
    bar INTEGER NOT NULL,
    PRIMARY KEY (track_id, time_ms)
);

CREATE TABLE IF NOT EXISTS sections (
    track_id TEXT NOT NULL REFERENCES tracks(track_id) ON DELETE CASCADE,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL,
    name TEXT NOT NULL,
    confidence REAL NOT NULL,
    PRIMARY KEY (track_id, start_ms)
);

CREATE TABLE IF NOT EXISTS energy (
    track_id TEXT NOT NULL REFERENCES tracks(track_id) ON DELETE CASCADE,
    time_ms INTEGER NOT NULL,
    level REAL NOT NULL,
    low REAL,
    mid REAL,
    high REAL,
    PRIMARY KEY (track_id, time_ms)
);
"""


class LibraryError(Exception):
    """The library file cannot be used."""


class AnalysisNotFoundError(Exception):
    """No analysis row exists for the requested track."""

    def __init__(self, track_id: str) -> None:
        super().__init__(f"no analysis stored for {track_id}")
        self.track_id = track_id


class LibraryStore:
    """Open or create a library database at ``path``.

    ``":memory:"`` keeps the database in the connection. Any other path is
    a filesystem location; parent directories are created.
    """

    def __init__(self, path: Path | str) -> None:
        self._lock = threading.Lock()
        if str(path) == ":memory:":
            self.path: Path | None = None
            target = ":memory:"
        else:
            file_path = Path(path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            self.path = file_path
            target = str(file_path)
        self._conn = sqlite3.connect(target, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> LibraryStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def save_analysis(self, analysis: Analysis, *, content_hash: str | None = None) -> None:
        """Insert or replace one track's analysis."""
        _validate(analysis)
        created_at = datetime.now(UTC).isoformat()
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM tracks WHERE track_id = ?", (analysis.track_id,))
            self._conn.execute(
                """
                INSERT INTO tracks(
                    track_id, title, duration_ms, sample_rate, channels, content_hash
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis.track_id,
                    analysis.title,
                    analysis.duration_ms,
                    analysis.sample_rate,
                    analysis.channels,
                    content_hash,
                ),
            )
            self._conn.execute(
                """
                INSERT INTO analysis(
                    track_id, analysis_version, bpm, beats_per_bar, phrase_bars, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis.track_id,
                    analysis.analysis_version,
                    analysis.bpm,
                    analysis.beats_per_bar,
                    analysis.phrase_bars,
                    created_at,
                ),
            )
            self._conn.executemany(
                """
                INSERT INTO beats(track_id, time_ms, beat_in_bar, bar)
                VALUES (?, ?, ?, ?)
                """,
                (
                    (analysis.track_id, beat.time_ms, beat.beat_in_bar, beat.bar)
                    for beat in analysis.beats
                ),
            )
            self._conn.executemany(
                """
                INSERT INTO sections(track_id, start_ms, end_ms, name, confidence)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    (
                        analysis.track_id,
                        section.start_ms,
                        section.end_ms,
                        section.name,
                        section.confidence,
                    )
                    for section in analysis.sections
                ),
            )
            self._conn.executemany(
                """
                INSERT INTO energy(track_id, time_ms, level, low, mid, high)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    (
                        analysis.track_id,
                        sample.time_ms,
                        sample.level,
                        sample.low,
                        sample.mid,
                        sample.high,
                    )
                    for sample in analysis.energy
                ),
            )

    def load_analysis(self, track_id: str) -> Analysis:
        """Return the stored analysis or raise :class:`AnalysisNotFoundError`."""
        with self._lock:
            track = self._conn.execute(
                """
                SELECT tracks.title, tracks.duration_ms, tracks.sample_rate, tracks.channels,
                       analysis.analysis_version, analysis.bpm, analysis.beats_per_bar,
                       analysis.phrase_bars
                FROM tracks
                JOIN analysis ON analysis.track_id = tracks.track_id
                WHERE tracks.track_id = ?
                """,
                (track_id,),
            ).fetchone()
            if track is None:
                raise AnalysisNotFoundError(track_id)
            beats = tuple(
                BeatMark(int(row["time_ms"]), int(row["beat_in_bar"]), int(row["bar"]))
                for row in self._conn.execute(
                    """
                    SELECT time_ms, beat_in_bar, bar FROM beats
                    WHERE track_id = ? ORDER BY time_ms
                    """,
                    (track_id,),
                )
            )
            sections = tuple(
                SectionMark(
                    int(row["start_ms"]),
                    int(row["end_ms"]),
                    str(row["name"]),
                    float(row["confidence"]),
                )
                for row in self._conn.execute(
                    """
                    SELECT start_ms, end_ms, name, confidence FROM sections
                    WHERE track_id = ? ORDER BY start_ms
                    """,
                    (track_id,),
                )
            )
            energy = tuple(
                EnergyMark(
                    int(row["time_ms"]),
                    float(row["level"]),
                    None if row["low"] is None else float(row["low"]),
                    None if row["mid"] is None else float(row["mid"]),
                    None if row["high"] is None else float(row["high"]),
                )
                for row in self._conn.execute(
                    """
                    SELECT time_ms, level, low, mid, high FROM energy
                    WHERE track_id = ? ORDER BY time_ms
                    """,
                    (track_id,),
                )
            )
        return Analysis(
            track_id=track_id,
            title=str(track["title"]),
            duration_ms=int(track["duration_ms"]),
            sample_rate=int(track["sample_rate"]),
            channels=int(track["channels"]),
            analysis_version=str(track["analysis_version"]),
            bpm=float(track["bpm"]),
            beats_per_bar=int(track["beats_per_bar"]),
            phrase_bars=int(track["phrase_bars"]),
            beats=beats,
            sections=sections,
            energy=energy,
        )

    def _migrate(self) -> None:
        self._conn.executescript(_SCHEMA)
        row = self._conn.execute("SELECT value FROM schema_meta WHERE key = 'version'").fetchone()
        if row is None or str(row["value"]) != LIBRARY_SCHEMA_VERSION:
            found = None if row is None else row["value"]
            raise LibraryError(f"unsupported library schema version {found}")


def _validate(analysis: Analysis) -> None:
    if not analysis.track_id:
        raise ValueError("track_id is required")
    if analysis.duration_ms < 0 or analysis.sample_rate <= 0:
        raise ValueError("duration_ms and sample_rate are invalid")
    if analysis.channels not in (1, 2):
        raise ValueError("channels must be 1 or 2")
    if analysis.bpm <= 0 or analysis.beats_per_bar <= 0 or analysis.phrase_bars <= 0:
        raise ValueError("bpm, beats_per_bar and phrase_bars must be positive")
    last_beat = -1
    for beat in analysis.beats:
        if beat.time_ms < last_beat:
            raise ValueError("beats must be sorted by time")
        if beat.time_ms < 0 or beat.beat_in_bar < 1 or beat.bar < 1:
            raise ValueError("beat fields must be positive")
        last_beat = beat.time_ms
    last_section = -1
    for section in analysis.sections:
        if section.start_ms < last_section:
            raise ValueError("sections must be sorted by start")
        if section.end_ms <= section.start_ms or not section.name:
            raise ValueError("section span is invalid")
        if not 0.0 <= section.confidence <= 1.0:
            raise ValueError("section confidence must be between 0 and 1")
        last_section = section.start_ms
    last_energy = -1
    for sample in analysis.energy:
        if sample.time_ms < last_energy:
            raise ValueError("energy samples must be sorted by time")
        if sample.time_ms < 0:
            raise ValueError("energy time must be >= 0")
        last_energy = sample.time_ms
