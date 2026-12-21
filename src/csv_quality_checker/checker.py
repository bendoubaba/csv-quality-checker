"""Inspect a CSV file and return a JSON-serializable report."""

from __future__ import annotations

import codecs
import csv
import io
import math
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Union

DEFAULT_MISSING = ("", "na", "n/a", "nan", "null", "none")
MAX_LISTED = 100


class CsvReadError(ValueError):
    """The file cannot be interpreted as CSV with the given options."""


def check_csv(
    path: Union[str, Path],
    delimiter: Optional[str] = None,
    encoding: str = "utf-8",
    missing: Iterable[str] = DEFAULT_MISSING,
) -> Dict[str, Any]:
    """Inspect ``path`` and return the report.

    ``delimiter=None`` detects comma, semicolon, tab or pipe from the header.
    ``missing`` tokens are compared after trimming, ignoring case.
    Undecodable bytes are reported and replaced, so the other checks still run.
    """
    if delimiter is not None and (len(delimiter) != 1 or delimiter in '"\r\n'):
        raise ValueError("delimiter must be one character other than a quote or newline")
    raw = Path(path).read_bytes()
    text, encoding_errors = _decode(raw, encoding)
    delimiter = delimiter or _detect_delimiter(text)
    tokens = {token.strip().casefold() for token in missing} | {""}

    records = _records(text, delimiter)
    header_record = next(records, None)
    header = [name.strip() for name in header_record[1]] if header_record else []
    width = len(header)

    values: List[List[str]] = [[] for _ in header]
    missing_counts = [0] * width
    first_seen: Dict[tuple, int] = {}
    duplicates, ragged = [], []
    rows = 0
    for line, row in records:
        rows += 1
        if len(row) != width:
            ragged.append({"line": line, "expected": width, "found": len(row)})
        key = tuple(row)
        if key in first_seen:
            duplicates.append({"line": line, "first_line": first_seen[key]})
        else:
            first_seen[key] = line
        for i in range(width):
            value = row[i].strip() if i < len(row) else ""
            if value.casefold() in tokens:
                missing_counts[i] += 1
            else:
                values[i].append(value)

    columns = [
        _column(name, i, rows, missing_counts[i], values[i])
        for i, name in enumerate(header)
    ]
    counts = Counter(header)
    problems = {
        "missing_values": sum(missing_counts),
        "duplicate_rows": len(duplicates),
        "empty_columns": sum(c["empty"] for c in columns),
        "inconsistent_rows": len(ragged),
        "encoding_errors": len(encoding_errors),
        "duplicate_column_names": sum(1 for n in counts.values() if n > 1),
    }
    return {
        "file": str(path),
        "encoding": encoding,
        "delimiter": delimiter,
        "rows": rows,
        "column_count": width,
        "ok": not any(problems.values()),
        "summary": problems,
        "columns": columns,
        "empty_columns": [c["name"] for c in columns if c["empty"]],
        "duplicate_column_names": [name for name, n in counts.items() if n > 1],
        # Lists are capped; the summary always holds the full counts.
        "duplicate_rows": duplicates[:MAX_LISTED],
        "inconsistent_rows": ragged[:MAX_LISTED],
        "encoding_errors": encoding_errors[:MAX_LISTED],
    }


def _decode(raw: bytes, encoding: str):
    if encoding.lower().replace("_", "-") in ("utf-8", "utf8") and raw.startswith(
        b"\xef\xbb\xbf"
    ):
        raw = raw[3:]
        shift = 3
    else:
        shift = 0
    try:
        return raw.decode(encoding), []
    except LookupError as exc:
        raise ValueError(str(exc)) from exc
    except UnicodeDecodeError:
        pass
    # Decode in one pass, recording each bad sequence as it is replaced.
    errors: List[Dict[str, Any]] = []
    position = [0, 1]  # byte offset already counted, line at that offset

    def record(exc: UnicodeError):
        if not isinstance(exc, UnicodeDecodeError):
            raise exc
        position[1] += raw.count(b"\n", position[0], exc.start)
        position[0] = exc.start
        errors.append(
            {
                "line": position[1],
                "byte_offset": exc.start + shift,
                "bytes": exc.object[exc.start : exc.end].hex(),
            }
        )
        return "\ufffd", exc.end

    codecs.register_error("csv_quality_checker.record", record)
    return raw.decode(encoding, "csv_quality_checker.record"), errors


def _detect_delimiter(text: str) -> str:
    """Pick the candidate that splits the header into the most fields."""
    best, best_fields = ",", 1
    for candidate in ",;\t|":
        first = next(_records(text, candidate), None)
        if first and len(first[1]) > best_fields:
            best, best_fields = candidate, len(first[1])
    return best


def _records(text: str, delimiter: str):
    """Yield ``(first_line_number, fields)``, skipping blank lines."""
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    start = 1
    while True:
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error as exc:
            raise CsvReadError(f"line {reader.line_num}: {exc}") from exc
        if row:
            yield start, row
        start = reader.line_num + 1


def _number(value: str) -> Optional[float]:
    if "_" in value:  # float() accepts 1_000, CSV data should not
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _column(name: str, index: int, rows: int, missing: int, values: List[str]):
    counts = Counter(values)
    column: Dict[str, Any] = {
        "name": name,
        "position": index + 1,
        "type": "empty",
        "empty": not values,
        "missing": missing,
        "missing_percent": round(100 * missing / rows, 2) if rows else 0.0,
        "unique": len(counts),
    }
    if not values:
        return column
    numbers = [_number(value) for value in values]
    if all(number is not None for number in numbers):
        mean = math.fsum(numbers) / len(numbers)
        variance = math.fsum((n - mean) ** 2 for n in numbers) / len(numbers)
        column.update(
            type="number",
            min=min(numbers),
            max=max(numbers),
            mean=round(mean, 6),
            std=round(math.sqrt(variance), 6),
        )
    else:
        lengths = [len(value) for value in values]
        value, count = counts.most_common(1)[0]
        column.update(
            type="text",
            min_length=min(lengths),
            max_length=max(lengths),
            most_common={"value": value, "count": count},
        )
    return column
