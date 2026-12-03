"""Compare stored analyses with a hand-labelled CSV.

The hit rates are measurements, not a pass threshold. The threshold is still
an open decision. A drop counts as a hit when a detected drop is within
``tolerance_s`` and that detection has not already been used.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FileLabels:
    """Ground truth for one file name. Times are seconds."""

    file: str
    bpm: float | None
    drops_s: tuple[float, ...]
    buildups: tuple[tuple[float, float], ...]
    breakdowns: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class ScoreReport:
    """Counts only. Rates are None when the denominator is zero."""

    bpm_within_1: int
    bpm_within_2: int
    bpm_octave: int
    bpm_labeled: int
    drop_hits: int
    drop_labels: int
    drop_detections: int
    buildup_hits: int
    buildup_labels: int
    buildup_detections: int
    breakdown_hits: int
    breakdown_labels: int
    breakdown_detections: int

    @property
    def drop_recall(self) -> float | None:
        return _rate(self.drop_hits, self.drop_labels)

    @property
    def drop_precision(self) -> float | None:
        return _rate(self.drop_hits, self.drop_detections)


def score_documents(
    documents: list[dict[str, Any]],
    labels: list[FileLabels],
    *,
    tolerance_s: float = 0.5,
) -> ScoreReport:
    """Score documents against labels, matching on the file name."""
    by_name = {_file_name(document): document for document in documents}
    bpm_within_1 = bpm_within_2 = bpm_octave = bpm_labeled = 0
    drop_hits = drop_labels = drop_detections = 0
    buildup_hits = buildup_labels = buildup_detections = 0
    breakdown_hits = breakdown_labels = breakdown_detections = 0
    for label in labels:
        document = by_name.get(label.file)
        if document is None:
            drop_labels += len(label.drops_s)
            buildup_labels += len(label.buildups)
            breakdown_labels += len(label.breakdowns)
            if label.bpm is not None:
                bpm_labeled += 1
            continue
        if label.bpm is not None:
            bpm_labeled += 1
            band = _bpm_band(document.get("bpm"), label.bpm)
            bpm_within_1 += band == 1
            bpm_within_2 += band in (1, 2)
            bpm_octave += band == 3
        detected_drops = _event_times(document, "drop")
        drop_detections += len(detected_drops)
        drop_labels += len(label.drops_s)
        drop_hits += _match_points(label.drops_s, detected_drops, tolerance_s)
        detected_buildups = _spans(document, "buildup")
        buildup_detections += len(detected_buildups)
        buildup_labels += len(label.buildups)
        buildup_hits += _match_spans(label.buildups, detected_buildups, tolerance_s)
        detected_breakdowns = _spans(document, "breakdown")
        breakdown_detections += len(detected_breakdowns)
        breakdown_labels += len(label.breakdowns)
        breakdown_hits += _match_spans(label.breakdowns, detected_breakdowns, tolerance_s)
    return ScoreReport(
        bpm_within_1=bpm_within_1,
        bpm_within_2=bpm_within_2,
        bpm_octave=bpm_octave,
        bpm_labeled=bpm_labeled,
        drop_hits=drop_hits,
        drop_labels=drop_labels,
        drop_detections=drop_detections,
        buildup_hits=buildup_hits,
        buildup_labels=buildup_labels,
        buildup_detections=buildup_detections,
        breakdown_hits=breakdown_hits,
        breakdown_labels=breakdown_labels,
        breakdown_detections=breakdown_detections,
    )


def load_labels(path: Path) -> list[FileLabels]:
    """Read a CSV. Extra rows with the same file name add more events."""
    grouped: dict[str, dict[str, Any]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            name = (row.get("file") or "").strip()
            if not name:
                continue
            slot = grouped.setdefault(
                name,
                {"bpm": None, "drops": [], "buildups": [], "breakdowns": []},
            )
            bpm = _optional_float(row.get("bpm"))
            if bpm is not None and slot["bpm"] is None:
                slot["bpm"] = bpm
            slot["drops"].extend(_float_list(row.get("drop_s")))
            buildup = _pair(row.get("buildup_start_s"), row.get("buildup_end_s"))
            if buildup is not None:
                slot["buildups"].append(buildup)
            breakdown = _pair(row.get("breakdown_start_s"), row.get("breakdown_end_s"))
            if breakdown is not None:
                slot["breakdowns"].append(breakdown)
    return [
        FileLabels(
            file=name,
            bpm=slot["bpm"],
            drops_s=tuple(slot["drops"]),
            buildups=tuple(slot["buildups"]),
            breakdowns=tuple(slot["breakdowns"]),
        )
        for name, slot in grouped.items()
    ]


def format_report(report: ScoreReport) -> str:
    """One short text block suitable for the terminal."""
    lines = [
        f"BPM within 1: {report.bpm_within_1}/{report.bpm_labeled}",
        f"BPM within 2: {report.bpm_within_2}/{report.bpm_labeled}",
        f"BPM octave errors: {report.bpm_octave}/{report.bpm_labeled}",
        _count_line("drops", report.drop_hits, report.drop_labels, report.drop_detections),
        _count_line(
            "build-ups",
            report.buildup_hits,
            report.buildup_labels,
            report.buildup_detections,
        ),
        _count_line(
            "breakdowns",
            report.breakdown_hits,
            report.breakdown_labels,
            report.breakdown_detections,
        ),
        "No accept/reject threshold is set. That decision is still open.",
    ]
    return "\n".join(lines)


def _count_line(name: str, hits: int, labels: int, detections: int) -> str:
    recall = _rate(hits, labels)
    precision = _rate(hits, detections)
    recall_text = "-" if recall is None else f"{recall:.2f}"
    precision_text = "-" if precision is None else f"{precision:.2f}"
    return (
        f"{name}: hits={hits} labels={labels} detections={detections} "
        f"recall={recall_text} precision={precision_text}"
    )


def _file_name(document: dict[str, Any]) -> str:
    return Path(str(document.get("path") or "")).name


def _event_times(document: dict[str, Any], label: str) -> list[float]:
    return [
        float(event["time_s"])
        for event in document.get("events") or []
        if event.get("label") == label
    ]


def _spans(document: dict[str, Any], label: str) -> list[tuple[float, float]]:
    return [
        (float(section["start_s"]), float(section["end_s"]))
        for section in document.get("sections") or []
        if section.get("label") == label
    ]


def _match_points(labels: tuple[float, ...], detected: list[float], tolerance_s: float) -> int:
    unused = set(range(len(detected)))
    hits = 0
    for label in labels:
        best: int | None = None
        best_distance = tolerance_s
        for index in unused:
            distance = abs(detected[index] - label)
            if distance <= best_distance:
                best = index
                best_distance = distance
        if best is not None:
            unused.remove(best)
            hits += 1
    return hits


def _match_spans(
    labels: tuple[tuple[float, float], ...],
    detected: list[tuple[float, float]],
    tolerance_s: float,
) -> int:
    unused = set(range(len(detected)))
    hits = 0
    for start, end in labels:
        for index in list(unused):
            det_start, det_end = detected[index]
            overlap = min(end, det_end) - max(start, det_start)
            label_len = max(1e-6, end - start)
            endpoints = abs(det_start - start) <= tolerance_s and abs(det_end - end) <= tolerance_s
            if overlap / label_len >= 0.5 or endpoints:
                unused.remove(index)
                hits += 1
                break
    return hits


def _bpm_band(detected: object, label: float) -> int:
    """1 within 1 BPM, 2 within 2, 3 an octave error, 0 otherwise."""
    if not isinstance(detected, int | float):
        return 0
    value = float(detected)
    error = abs(value - label)
    if error <= 1.0:
        return 1
    if error <= 2.0:
        return 2
    ratio = value / label if label else 0.0
    if 1.9 <= ratio <= 2.1 or 0.45 <= ratio <= 0.55:
        return 3
    return 0


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def _optional_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    return float(text)


def _float_list(value: str | None) -> list[float]:
    if value is None or not value.strip():
        return []
    return [float(part) for part in value.split(";") if part.strip()]


def _pair(start: str | None, end: str | None) -> tuple[float, float] | None:
    left = _optional_float(start)
    right = _optional_float(end)
    if left is None or right is None:
        return None
    return (left, right)
