"""``nordlys-analyze`` command line.

One file prints JSON to stdout, or writes ``--json`` and an optional ``--plot``.
A folder prints one summary line per file. Full documents go to SQLite and,
with ``--export``, to one JSON and one PNG per file. Files that already have
the current analysis version are skipped unless ``--force`` is set.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from nordlys_engine.analysis.constants import ANALYSIS_VERSION, AUDIO_SUFFIXES, BEAT_THIS_CHECKPOINT
from nordlys_engine.analysis.device import prepare_model_cache, resolve_device
from nordlys_engine.analysis.errors import AnalysisError, PlotUnavailable
from nordlys_engine.analysis.pipeline import AnalyzeOutcome, analyze_path
from nordlys_engine.analysis.plot import write_timeline_plot
from nordlys_engine.analysis.stems import StemSeparator, require_demucs
from nordlys_engine.library.store import LibraryStore, default_library_path

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process status code."""
    parser = _parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )
    if not args.path.exists():
        print(f"error: not found: {args.path}", file=sys.stderr)
        return 2
    try:
        device = resolve_device(args.device)
    except AnalysisError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.stems or device != "cpu":
        prepare_model_cache()
    separator = None
    if args.stems:
        try:
            require_demucs()
            separator = StemSeparator(device)
        except AnalysisError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    wants_plot = args.plot is not None or args.export is not None
    if wants_plot:
        try:
            _require_matplotlib()
        except PlotUnavailable as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    db_path = args.db if args.db is not None else default_library_path()
    files = _audio_files(args.path, recursive=not args.no_recursive)
    if not files:
        print(f"error: no audio files in {args.path}", file=sys.stderr)
        return 1
    failures = 0
    with LibraryStore(db_path) as store:
        for index, audio_path in enumerate(files, start=1):
            logger.info("file %s/%s %s", index, len(files), audio_path)
            try:
                outcome = analyze_path(
                    audio_path,
                    store,
                    force=args.force,
                    feature_backend=args.feature_backend,
                    beat_backend=args.beat_backend,
                    device=device,
                    use_stems=args.stems,
                    stem_separator=separator,
                    checkpoint=args.checkpoint,
                )
            except AnalysisError as exc:
                failures += 1
                print(f"FAIL\t{audio_path}\t{exc}", file=sys.stderr)
                continue
            except Exception as exc:
                failures += 1
                logger.exception("failed on %s", audio_path)
                print(f"FAIL\t{audio_path}\t{exc}", file=sys.stderr)
                continue
            _emit(args, audio_path, outcome)
    return 1 if failures else 0


def _emit(args: argparse.Namespace, audio_path: Path, outcome: AnalyzeOutcome) -> None:
    document = outcome.document
    if args.export is not None:
        relative = _export_relative(args.path, audio_path)
        json_path = args.export / relative.with_suffix(".json")
        png_path = args.export / relative.with_suffix(".png")
        _write_json(json_path, document)
        write_timeline_plot(document, png_path)
    if args.json is not None and args.path.is_file():
        _write_json(args.json, document)
    if args.plot is not None and args.path.is_file():
        write_timeline_plot(document, args.plot)
    if args.path.is_file() and args.json is None and args.export is None:
        json.dump(document, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return
    print(_summary(document, skipped=outcome.skipped))


def _summary(document: dict[str, Any], *, skipped: bool) -> str:
    key = document.get("key")
    camelot = "-"
    if isinstance(key, dict) and key.get("camelot"):
        camelot = str(key["camelot"])
    bpm = document.get("bpm")
    bpm_text = f"{float(bpm):.2f}" if isinstance(bpm, int | float) else "-"
    drops = [event for event in document.get("events") or [] if event.get("label") == "drop"]
    flag = "SKIP" if skipped else "OK"
    return f"{flag}\t{bpm_text} BPM\t{camelot}\tdrops={len(drops)}\t{document.get('path')}"


def _audio_files(path: Path, *, recursive: bool) -> list[Path]:
    if path.is_file():
        return [path]
    pattern = "**/*" if recursive else "*"
    files = [
        item
        for item in path.glob(pattern)
        if item.is_file()
        and item.suffix.lower() in AUDIO_SUFFIXES
        and not item.name.startswith(".")
    ]
    return sorted(files)


def _export_relative(root: Path, audio_path: Path) -> Path:
    if root.is_file():
        return Path(audio_path.name)
    try:
        return audio_path.resolve().relative_to(root.resolve())
    except ValueError:
        return Path(audio_path.name)


def _write_json(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _require_matplotlib() -> None:
    import importlib.util

    if importlib.util.find_spec("matplotlib") is None:
        raise PlotUnavailable(
            "matplotlib is not installed, so the PNG timeline cannot be written. "
            'Install the analysis extra: python -m pip install -e "./engine[analysis]"'
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nordlys-analyze",
        description=(
            "Analyse audio offline (BPM, beats, phrases, energy, drops) and store "
            f"the result in SQLite. Analysis version {ANALYSIS_VERSION}."
        ),
    )
    parser.add_argument("path", type=Path, help="audio file or folder")
    parser.add_argument("--db", type=Path, help="SQLite file (default: Nordlys user data dir)")
    parser.add_argument("--json", type=Path, help="write the JSON document for a single file")
    parser.add_argument("--plot", type=Path, help="write a PNG timeline for a single file")
    parser.add_argument(
        "--export",
        type=Path,
        help="write one JSON and one PNG per file into this folder",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="analyse again even if this version is stored",
    )
    parser.add_argument(
        "--stems",
        action="store_true",
        help="run Demucs and use bass energy and drum onsets (downloads weights on first use)",
    )
    parser.add_argument(
        "--device",
        default="cpu",
        help="cpu (default), cuda, mps, or auto",
    )
    parser.add_argument(
        "--checkpoint",
        default=BEAT_THIS_CHECKPOINT,
        help="Beat This! checkpoint name",
    )
    parser.add_argument(
        "--feature-backend",
        default="auto",
        choices=("auto", "numpy", "librosa"),
        help="auto uses librosa when it is installed, otherwise numpy",
    )
    parser.add_argument(
        "--beat-backend",
        default="auto",
        choices=("auto", "autocorr", "beat_this"),
        help="auto uses Beat This! when it is installed, otherwise autocorrelation",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="do not descend into subfolders",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="only print the summary lines and errors",
    )
    return parser
