"""Windmill script: Consolidate parsing, transformation, and API results into a run report.

Inputs:
- parse_errors: list[dict] from parse_csv (optional)
- transform_row_results: list[dict]
- api_results: list[dict] (optional)
- output_csv_path: optional filesystem path to persist the row report

Outputs:
- summary: dict with aggregate metrics and stage breakdown
- row_report_csv: string CSV containing row level statuses
- row_records: list[dict] joined view used to build the CSV
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
from typing import Dict, List, Optional


def index_by_row_number(items: List[Dict]) -> Dict[int, Dict]:
    indexed: Dict[int, Dict] = {}
    for item in items:
        try:
            row_number = int(item.get("row_number"))
        except (TypeError, ValueError):
            continue
        indexed[row_number] = item
    return indexed


def assemble_row_records(parse_errors: Optional[List[Dict]], transform_results: List[Dict], api_results: Optional[List[Dict]]) -> List[Dict]:
    records: Dict[int, Dict] = {}

    if parse_errors:
        for err in parse_errors:
            try:
                row_number = int(err.get("row_number"))
            except (TypeError, ValueError):
                continue
            entry = records.setdefault(
                row_number,
                {
                    "row_number": row_number,
                    "status": "failed",
                    "messages": [],
                    "warnings": [],
                    "stage": "parse",
                    "external_id": None,
                },
            )
            entry["messages"].append(err.get("message", "Parse error"))

    for transformed in transform_results:
        row_number = int(transformed.get("row_number"))
        entry = records.setdefault(
            row_number,
            {
                "row_number": row_number,
                "status": transformed.get("status", "unknown"),
                "messages": [],
                "warnings": [],
                "stage": "transform",
                "external_id": None,
            },
        )
        entry["status"] = transformed.get("status", entry["status"])
        entry["warnings"].extend(transformed.get("warnings", []))
        entry["messages"].extend(transformed.get("errors", []))
        entry["payload"] = transformed.get("customer")
        if entry["status"] == "failed":
            entry.setdefault("stage", "transform")

    if api_results:
        for api_item in api_results:
            row_number = int(api_item.get("row_number"))
            entry = records.setdefault(
                row_number,
                {
                    "row_number": row_number,
                    "status": api_item.get("status", "failed"),
                    "messages": [],
                    "warnings": [],
                    "stage": "api",
                    "external_id": None,
                },
            )
            if api_item.get("status") == "success":
                entry["status"] = "success" if entry.get("status") != "failed" else entry["status"]
            else:
                entry["status"] = "failed"
            entry.setdefault("messages", [])
            entry["messages"].append(api_item.get("message"))
            entry["external_id"] = api_item.get("external_id")
            entry["http_status"] = api_item.get("http_status")
            entry.setdefault("stage", "api")

    ordered = [records[key] for key in sorted(records.keys())]
    for record in ordered:
        messages = [msg for msg in record.get("messages", []) if msg]
        warnings = [msg for msg in record.get("warnings", []) if msg]
        record["messages"] = "; ".join(messages) if messages else ""
        record["warnings"] = "; ".join(warnings) if warnings else ""
    return ordered


def build_summary(row_records: List[Dict], parse_errors: Optional[List[Dict]], api_stats: Optional[Dict]) -> Dict[str, object]:
    total_rows = len(row_records)
    summary = {
        "total_rows": total_rows,
        "success_count": sum(1 for r in row_records if r.get("status") == "success"),
        "warning_count": sum(1 for r in row_records if r.get("status") == "warning"),
        "failed_count": sum(1 for r in row_records if r.get("status") == "failed"),
        "parse_error_count": len(parse_errors or []),
    }
    if api_stats:
        summary["api_stats"] = api_stats
    return summary


def to_csv(records: List[Dict]) -> str:
    buffer = io.StringIO()
    fieldnames = ["row_number", "status", "stage", "external_id", "messages", "warnings"]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for record in records:
        writer.writerow({key: record.get(key, "") for key in fieldnames})
    return buffer.getvalue()


def run(parse_errors: Optional[List[Dict]] = None, transform_row_results: Optional[List[Dict]] = None, api_results: Optional[List[Dict]] = None, api_stats: Optional[Dict] = None, output_csv_path: Optional[str] = None) -> Dict[str, object]:
    transform_row_results = transform_row_results or []
    row_records = assemble_row_records(parse_errors, transform_row_results, api_results)
    summary = build_summary(row_records, parse_errors, api_stats)
    csv_content = to_csv(row_records)

    if output_csv_path:
        os.makedirs(os.path.dirname(output_csv_path), exist_ok=True)
        with open(output_csv_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(csv_content)

    return {
        "summary": summary,
        "row_report_csv": csv_content,
        "row_records": row_records,
    }


def run_windmill(parse_errors: Optional[List[Dict]] = None, transform_row_results: Optional[List[Dict]] = None, api_results: Optional[List[Dict]] = None, api_stats: Optional[Dict] = None, output_csv_path: Optional[str] = None) -> Dict[str, object]:
    return run(parse_errors=parse_errors, transform_row_results=transform_row_results, api_results=api_results, api_stats=api_stats, output_csv_path=output_csv_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate consolidated processing report")
    parser.add_argument("--parse-errors", help="Path to JSON parse errors")
    parser.add_argument("--transform-results", help="Path to JSON transform row results", required=True)
    parser.add_argument("--api-results", help="Path to JSON API results")
    parser.add_argument("--api-stats", help="Path to JSON API stats")
    parser.add_argument("--output", help="Optional file path for row report CSV")

    args = parser.parse_args()

    def load_optional(path: Optional[str]) -> Optional[List[Dict]]:
        if not path:
            return None
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    parse_errors = load_optional(args.parse_errors)
    transform = load_optional(args.transform_results) or []
    api_results = load_optional(args.api_results)
    api_stats = None
    if args.api_stats:
        with open(args.api_stats, "r", encoding="utf-8") as handle:
            api_stats = json.load(handle)

    result = run(parse_errors=parse_errors, transform_row_results=transform, api_results=api_results, api_stats=api_stats, output_csv_path=args.output)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":  # pragma: no cover - manual execution entrypoint
    main()
