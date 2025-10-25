"""Windmill script: Parse uploaded CSV files into normalized row dicts.

Usage inside Windmill:
- Inputs: file_path (string path provided by Windmill), encoding (optional), delimiter (optional)
- Output: dict with keys rows, columns, errors, metadata

The script tolerates malformed rows by collecting row-level errors while
continuing to parse the remaining data.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

DEFAULT_ENCODING = "utf-8"


@dataclass
class ParseResult:
    rows: List[Dict[str, str]]
    columns: List[str]
    errors: List[Dict[str, str]]
    metadata: Dict[str, str]


def load_csv_content(file_path: str, encoding: str) -> str:
    """Read file content with fallback encodings."""
    candidates = [encoding, "utf-8", "utf-8-sig", "latin-1"]
    last_error: Optional[Exception] = None
    for enc in dict.fromkeys(candidates):
        try:
            with open(file_path, "r", encoding=enc) as handle:
                return handle.read()
        except Exception as exc:  # pragma: no cover - defensive
            last_error = exc
    raise RuntimeError(f"Unable to read CSV file with available encodings: {last_error}")


def detect_delimiter(sample: str, override_delimiter: Optional[str] = None) -> str:
    if override_delimiter:
        return override_delimiter
    sniffer = csv.Sniffer()
    try:
        dialect = sniffer.sniff(sample)
        return getattr(dialect, "delimiter", ",")
    except csv.Error:
        return ","


def parse_rows(content: str, delimiter: str) -> Tuple[List[Dict[str, str]], List[str], List[Dict[str, str]]]:
    rows: List[Dict[str, str]] = []
    errors: List[Dict[str, str]] = []

    stream = io.StringIO(content)
    reader = csv.DictReader(stream, delimiter=delimiter)
    columns = reader.fieldnames or []

    for index, row in enumerate(reader, start=2):  # account for header row
        if row is None:
            errors.append({"row_number": index, "message": "Malformed row (None)"})
            continue
        stripped = {key: (value.strip() if value is not None else "") for key, value in row.items()}
        if len(stripped) != len(columns):
            errors.append({"row_number": index, "message": "Column count mismatch"})
            continue
        rows.append(stripped)

    return rows, columns, errors


def run(file_path: str, encoding: str = DEFAULT_ENCODING, delimiter: Optional[str] = None) -> ParseResult:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"CSV file not found: {file_path}")

    content = load_csv_content(file_path, encoding)
    sample = content[:1024]
    resolved_delimiter = detect_delimiter(sample, override_delimiter=delimiter)
    rows, columns, errors = parse_rows(content, resolved_delimiter)

    metadata = {
        "encoding": encoding,
        "delimiter": resolved_delimiter,
        "row_count": str(len(rows)),
    }

    return ParseResult(rows=rows, columns=columns, errors=errors, metadata=metadata)


def run_windmill(file_path: str, encoding: str = DEFAULT_ENCODING, delimiter: Optional[str] = None) -> Dict[str, object]:
    result = run(file_path=file_path, encoding=encoding, delimiter=delimiter)
    return {
        "rows": result.rows,
        "columns": result.columns,
        "errors": result.errors,
        "metadata": result.metadata,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse a CSV file into JSON rows")
    parser.add_argument("--file", required=True, help="Path to the CSV file")
    parser.add_argument("--encoding", default=DEFAULT_ENCODING, help="File encoding override")
    parser.add_argument("--delimiter", help="Explicit delimiter override")
    parser.add_argument("--show", action="store_true", help="Print parsed rows to stdout")

    args = parser.parse_args()
    parsed = run(file_path=args.file, encoding=args.encoding, delimiter=args.delimiter)

    output = {
        "columns": parsed.columns,
        "row_count": len(parsed.rows),
        "errors": parsed.errors,
    }

    print(json.dumps(output, indent=2))

    if args.show:
        print(json.dumps(parsed.rows, indent=2))


if __name__ == "__main__":  # pragma: no cover - manual execution entrypoint
    main()
