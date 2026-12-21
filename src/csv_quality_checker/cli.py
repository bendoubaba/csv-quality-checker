"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .checker import DEFAULT_MISSING, check_csv


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="csv-quality-checker",
        description="Report quality problems in a CSV file.",
        epilog="Exit status: 0 no problems, 1 problems found, 2 file could not be checked.",
    )
    p.add_argument("file")
    p.add_argument("-d", "--delimiter", help=r"field delimiter; use '\t' for tab (default: detect)")
    p.add_argument("-e", "--encoding", default="utf-8")
    p.add_argument(
        "--missing",
        action="append",
        metavar="TOKEN",
        help="extra value to treat as missing (repeatable)",
    )
    p.add_argument("--json", metavar="PATH", help="write the JSON report to PATH, or - for stdout")
    p.add_argument("--version", action="version", version=__version__)
    return p


def format_report(report: Dict[str, Any]) -> str:
    lines = [
        f"File: {report['file']}",
        f"Rows: {report['rows']}   Columns: {report['column_count']}   "
        f"Delimiter: {report['delimiter']!r}   Encoding: {report['encoding']}",
        "",
    ]
    for key, count in report["summary"].items():
        lines.append(f"  {key.replace('_', ' ').capitalize():<24}{count}")
    lines += ["", "Columns:"]
    for c in report["columns"]:
        detail = ""
        if c["type"] == "number":
            detail = f"  min={c['min']:g} max={c['max']:g} mean={c['mean']:g}"
        lines.append(
            f"  {c['position']}. {c['name'] or '(unnamed)'} [{c['type']}] "
            f"missing={c['missing']} ({c['missing_percent']:g}%) unique={c['unique']}{detail}"
        )
    for key, title in (
        ("duplicate_rows", "Duplicate rows"),
        ("inconsistent_rows", "Rows with a wrong number of fields"),
        ("encoding_errors", "Encoding errors"),
    ):
        if report[key]:
            shown = ", ".join(str(item["line"]) for item in report[key][:10])
            more = ", ..." if report["summary"][key] > 10 else ""
            lines += ["", f"{title} at line: {shown}{more}"]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    delimiter = "\t" if args.delimiter == r"\t" else args.delimiter
    try:
        report = check_csv(
            args.file,
            delimiter=delimiter,
            encoding=args.encoding,
            missing=list(DEFAULT_MISSING) + (args.missing or []),
        )
        payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.json == "-":
            output = payload
        else:
            output = format_report(report) + "\n"
            if args.json:
                with open(args.json, "w", encoding="utf-8") as handle:
                    handle.write(payload)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(output.encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0 if report["ok"] else 1
