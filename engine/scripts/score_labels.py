"""Score exported analysis JSON against a hand-labelled CSV.

Example, from the repo root, after ``nordlys-analyze`` --export::

    python engine/scripts/score_labels.py \\
        --json-dir "$HOME/nordlys-analyse" \\
        --labels engine/scripts/labels.example.csv

The report is a measurement. It does not apply a pass threshold.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from nordlys_engine.analysis.score import format_report, load_labels, score_documents


def main(argv: list[str] | None = None) -> int:
    """Read JSON documents and a label CSV, then print hit counts."""
    parser = argparse.ArgumentParser(description="Score analysis JSON against labels.")
    parser.add_argument("--json-dir", type=Path, required=True, help="folder of analysis JSON")
    parser.add_argument("--labels", type=Path, required=True, help="CSV from labels.example.csv")
    parser.add_argument("--tolerance", type=float, default=0.5, help="seconds for a drop hit")
    args = parser.parse_args(argv)
    documents = []
    for path in sorted(args.json_dir.glob("*.json")):
        documents.append(json.loads(path.read_text(encoding="utf-8")))
    if not documents:
        print(f"error: no JSON in {args.json_dir}", file=sys.stderr)
        return 1
    report = score_documents(documents, load_labels(args.labels), tolerance_s=args.tolerance)
    print(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
