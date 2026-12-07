"""Readable Markdown session logger for live testing and troubleshooting.

Records meaningful state transitions (track analysis, scene changes, DJ
controls, errors, and operator ``mark`` bookmarks) while filtering out 40 Hz
DMX frame noise and repeated hold heartbeats.
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from nordlys_engine.director.director import Decision, Music
from nordlys_engine.fixtures.model import PatchedFixture
from nordlys_engine.timeline.events import Event


def default_log_path(log_dir: Path, now: datetime | None = None) -> Path:
    """Timestamped Markdown session log path inside ``log_dir``."""
    stamp = (now or datetime.now()).strftime("%Y-%m-%d_%H%M%S")
    return log_dir / f"session-{stamp}.md"


def format_ms(ms: int) -> str:
    """Format milliseconds as ``MM:SS.d``."""
    safe = max(0, int(ms))
    minutes = safe // 60_000
    seconds = (safe % 60_000) // 1000
    tenths = (safe % 1000) // 100
    return f"{minutes:02d}:{seconds:02d}.{tenths}"


class SessionLogger:
    """Thread-safe Markdown flight recorder for one ``--serve`` run."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._file = self.path.open("w", encoding="utf-8", newline="\n")
        self._last_transport: str | None = None
        self._last_scene: tuple[str, str] | None = None
        self._seen_drops: set[tuple[int, int]] = set()
        self._active_holds: set[str] = set()
        self._mark_count = 0

    def write_header(
        self,
        *,
        version: str,
        backend: str,
        output: str,
        strobe_hz: float,
        fixtures: tuple[PatchedFixture, ...] | list[PatchedFixture],
    ) -> None:
        roles: dict[str, int] = {}
        for fixture in fixtures:
            key = fixture.role.value
            roles[key] = roles.get(key, 0) + 1
        role_summary = (
            ", ".join(f"{count}x {role}" for role, count in sorted(roles.items()))
            if roles
            else "none"
        )
        started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            f"# Nordlys Test Session — {started}",
            "",
            f"- **Engine:** `nordlys-engine {version}`",
            f"- **Audio backend:** `{backend}`",
            f"- **DMX output:** `{output}` (strobe limit: `<= {strobe_hz:g} Hz`)",
            f"- **Rig:** {len(fixtures)} fixtures ({role_summary})",
            "",
            "## Tracks & Analysis",
            "",
        ]
        self._write_lines(lines)

    def log_track(self, document: dict[str, Any], source_name: str = "") -> None:
        name = source_name or str(document.get("path") or document.get("content_sha256") or "track")
        bpm = document.get("bpm")
        beat_source = document.get("beat_source") or "unknown"
        key = document.get("key")
        camelot = key.get("camelot") if isinstance(key, dict) else "-"
        duration_s = float(document.get("duration_s") or 0.0)
        sections = document.get("sections")
        drops: list[str] = []
        buildups = 0
        breakdowns = 0
        if isinstance(sections, list):
            for section in sections:
                if not isinstance(section, dict):
                    continue
                label = section.get("label")
                start_s = float(section.get("start_s") or 0.0)
                if label == "drop":
                    drops.append(format_ms(int(start_s * 1000)))
                elif label == "buildup":
                    buildups += 1
                elif label == "breakdown":
                    breakdowns += 1
        drop_text = ", ".join(drops) if drops else "none detected"
        bpm_text = f"{bpm:.1f}" if isinstance(bpm, (int, float)) else "?"
        self._write_lines(
            [
                f"- **{name}** — `{format_ms(int(duration_s * 1000))}`, BPM `{bpm_text}` "
                f"(`{beat_source}`), key `{camelot}`",
                f"  - Structure: {buildups} build-ups, {breakdowns} breakdowns, "
                f"drops @ {drop_text}",
            ]
        )

    def start_timeline(self) -> None:
        self._write_lines(["", "## Live Timeline & Actions", ""])

    def on_timeline_event(self, event: Event) -> None:
        kind = event.get("type")
        raw_t = event.get("t_ms")
        t_ms = raw_t if isinstance(raw_t, int) and not isinstance(raw_t, bool) else 0
        data = event.get("data")
        if not isinstance(data, dict):
            return
        if kind == "state":
            transport = str(data.get("transport") or "")
            if transport and transport != self._last_transport:
                self._last_transport = transport
                self._entry(t_ms, "TRANSPORT", transport)
        elif kind == "phrase":
            phrase = data.get("phrase")
            bar = data.get("bar")
            self._entry(t_ms, "PHRASE", f"phrase {phrase} (bar {bar})")
        elif kind == "drop_in":
            at_ms = int(data.get("at_ms") or 0)
            bars = int(data.get("bars") or 0)
            key = (at_ms, bars)
            if key not in self._seen_drops:
                self._seen_drops.add(key)
                self._entry(t_ms, "DROP_IN", f"{bars} bars ahead -> drop @ {format_ms(at_ms)}")
        elif kind == "transition_in":
            self._entry(
                t_ms,
                "TRANSITION",
                f"{data.get('kind')} to `{data.get('to_track')}` in {data.get('seconds')}s",
            )
        elif kind == "track_change":
            self._seen_drops.clear()
            self._entry(t_ms, "TRACK", f"switched to `{data.get('to_track')}`")
        elif kind == "error":
            self._entry(t_ms, "ERROR", str(data.get("message") or "unknown error"))

    def on_scene(self, position_ms: int, decision: Decision) -> None:
        current = (decision.scene_id, decision.reason)
        if current == self._last_scene:
            return
        self._last_scene = current
        extra = f" -> blending `{decision.incoming_scene_id}`" if decision.incoming_scene_id else ""
        self._entry(position_ms, "SCENE", f"`{decision.scene_id}` ({decision.reason}){extra}")

    def log_control(
        self, position_ms: int, name: str, detail: str, *, active: bool | None = None
    ) -> None:
        # Deduplicate 250 ms momentary hold heartbeats; log press and release only.
        if name in {"black", "punch", "blitz", "buildup"} and active is not None:
            if active and name in self._active_holds:
                return
            if not active and name not in self._active_holds:
                return
            if active:
                self._active_holds.add(name)
            else:
                self._active_holds.discard(name)
        self._entry(position_ms, "CONTROL", f"`{name}` {detail}".strip())

    def log_action(self, position_ms: int, tag: str, detail: str) -> None:
        self._entry(position_ms, tag, detail)

    def mark(
        self,
        position_ms: int,
        note: str,
        *,
        transport: str,
        track_id: str,
        music: Music | None,
        decision: Decision | None,
        strobe_hz: float,
    ) -> int:
        """Write a prominent operator bookmark with full musical & lighting context."""
        with self._lock:
            self._mark_count += 1
            num = self._mark_count
            scene_text = (
                f"`{decision.scene_id}` ({decision.reason})" if decision is not None else "none"
            )
            music_text = (
                f"BPM `{music.bpm:.1f}`, bar `{music.bar}` beat `{music.beat_in_bar}`, "
                f"phrase `{music.phrase}`, energy `{music.energy:.2f}`"
                if music is not None
                else "no music state"
            )
            clean_note = note.strip() or "(no comment)"
            block = [
                "",
                f"> **MARK #{num} @ `{format_ms(position_ms)}`** — {clean_note}",
                f"> - Track: `{track_id or 'none'}` ({transport}) · {music_text}",
                f"> - Light: scene {scene_text} · strobe limit `<= {strobe_hz:g} Hz`",
                "",
            ]
            self._file.write("\n".join(block) + "\n")
            self._file.flush()
            return num

    def close(self) -> None:
        with self._lock:
            if not self._file.closed:
                self._file.flush()
                self._file.close()

    def _entry(self, position_ms: int, tag: str, detail: str) -> None:
        self._write_lines([f"- `{format_ms(position_ms)}` **{tag}** — {detail}"])

    def _write_lines(self, lines: list[str]) -> None:
        with self._lock:
            if self._file.closed:
                return
            self._file.write("\n".join(lines) + "\n")
            self._file.flush()
