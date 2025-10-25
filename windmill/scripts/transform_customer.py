"""Windmill script: Transform parsed CSV rows into customer payloads.

Inputs expected when executed inside Windmill:
- rows: list of dicts (output of parse_csv.run_windmill)
- rules_path: path to transformation_rules.json (default: config/transformation_rules.json)
- source_name: optional label used in metadata (defaults to uploaded file name)

Outputs:
- prepared_rows: list of dicts ready for API submission
- row_results: per-row status records (for reporting)
- stats: aggregate counts (total, ready, warnings, failed)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

RULES_DEFAULT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config", "transformation_rules.json")


def load_rules(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Transformation rules not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def set_nested(target: Dict[str, Any], dotted_path: str, value: Any) -> None:
    parts = dotted_path.split(".")
    cursor = target
    for part in parts[:-1]:
        if part.endswith("]"):
            base, index = part[:-1].split("[")
            cursor = cursor.setdefault(base, [])
            idx = int(index)
            while len(cursor) <= idx:
                cursor.append({})
            cursor = cursor[idx]
        else:
            cursor = cursor.setdefault(part, {})
    final = parts[-1]
    if final.endswith("]"):
        base, index = final[:-1].split("[")
        container = cursor.setdefault(base, [])
        idx = int(index)
        while len(container) <= idx:
            container.append(None)
        container[idx] = value
    else:
        cursor[final] = value


def get_nested(target: Dict[str, Any], dotted_path: str) -> Any:
    parts = dotted_path.split(".")
    cursor: Any = target
    for part in parts:
        if isinstance(cursor, dict):
            if part.endswith("]"):
                base, index = part[:-1].split("[")
                cursor = cursor.get(base, [])
                try:
                    cursor = cursor[int(index)]
                except (ValueError, IndexError):
                    return None
            else:
                cursor = cursor.get(part)
        else:
            return None
    return cursor


def ensure_defaults(customer: Dict[str, Any], defaults: Dict[str, Any]) -> None:
    for dotted_path, value in defaults.items():
        if get_nested(customer, dotted_path) is None:
            set_nested(customer, dotted_path, value)


def apply_cleaner(value: Any, cleaner: Any) -> Any:
    if value is None:
        value = ""
    if isinstance(cleaner, str):
        return CLEANERS.get(cleaner, lambda v, _: v)(value, None)
    if isinstance(cleaner, dict):
        name, params = next(iter(cleaner.items()))
        func = CLEANERS.get(name, lambda v, _: v)
        return func(value, params)
    return value


def apply_value_rules(customer: Dict[str, Any], rules: Dict[str, Any]) -> None:
    for dotted_path, cleaners in rules.items():
        current = get_nested(customer, dotted_path)
        updated = current
        for cleaner in cleaners:
            updated = apply_cleaner(updated, cleaner)
        set_nested(customer, dotted_path, updated)


def apply_row_transforms(row: Dict[str, Any], customer: Dict[str, Any], transforms: List[Dict[str, Any]]) -> None:
    safe_globals = {"__builtins__": {"len": len, "min": min, "max": max, "str": str}}
    context = {"row": row, "customer": customer}
    for item in transforms:
        expression = item.get("expression")
        if not expression:
            continue
        try:
            exec(expression, safe_globals, context)
        except Exception as exc:  # pragma: no cover - logged via row result
            raise RuntimeError(f"Row transform failed: {item.get('name', 'unknown')} - {exc}")


def evaluate_validators(row: Dict[str, Any], customer: Dict[str, Any], validators: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    safe_globals = {"__builtins__": {"len": len, "min": min, "max": max, "any": any, "all": all}}
    context = {"row": row, "customer": customer}
    for validator in validators:
        condition = validator.get("condition")
        message = validator.get("message", "Validation failed")
        severity = validator.get("severity", "error")
        if not condition:
            continue
        try:
            triggered = bool(eval(condition, safe_globals, context))
        except Exception as exc:  # pragma: no cover - configuration issue
            errors.append(f"Validator execution error: {message} ({exc})")
            continue
        if triggered:
            if severity == "warning":
                warnings.append(message)
            else:
                errors.append(message)
    return errors, warnings


def build_customer(row: Dict[str, Any], rules: Dict[str, Any], source_name: Optional[str]) -> Tuple[Dict[str, Any], List[str], List[str]]:
    customer: Dict[str, Any] = {}

    for source_field, target_path in rules.get("field_map", {}).items():
        value = row.get(source_field, "")
        set_nested(customer, target_path, value)

    ensure_defaults(customer, rules.get("defaults", {}))

    apply_value_rules(customer, rules.get("value_rules", {}))

    if source_name:
        set_nested(customer, "metadata.sourceFile", source_name)

    try:
        apply_row_transforms(row, customer, rules.get("row_transforms", []))
    except RuntimeError as exc:
        return customer, [str(exc)], []

    errors, warnings = evaluate_validators(row, customer, rules.get("validators", []))
    return customer, errors, warnings


def run(rows: List[Dict[str, Any]], rules_path: str, source_name: Optional[str] = None) -> Dict[str, Any]:
    rules = load_rules(rules_path)

    prepared_rows: List[Dict[str, Any]] = []
    row_results: List[Dict[str, Any]] = []

    for index, row in enumerate(rows, start=2):
        customer, errors, warnings = build_customer(row, rules, source_name)
        status = "ready"
        if errors:
            status = "failed"
        elif warnings:
            status = "warning"

        row_results.append(
            {
                "row_number": index,
                "status": status,
                "errors": errors,
                "warnings": warnings,
                "customer": customer,
            }
        )

        if status != "failed":
            prepared_rows.append({"row_number": index, "payload": customer})

    stats = {
        "total_rows": len(rows),
        "ready": sum(1 for r in row_results if r["status"] == "ready"),
        "warnings": sum(1 for r in row_results if r["status"] == "warning"),
        "failed": sum(1 for r in row_results if r["status"] == "failed"),
    }

    return {
        "prepared_rows": prepared_rows,
        "row_results": row_results,
        "stats": stats,
        "rules_version": rules.get("metadata", {}).get("version"),
    }


def run_windmill(rows: List[Dict[str, Any]], rules_path: Optional[str] = None, source_name: Optional[str] = None) -> Dict[str, Any]:
    resolved_rules = rules_path or RULES_DEFAULT_PATH
    return run(rows=rows, rules_path=resolved_rules, source_name=source_name)


# Robust JSON file reader to handle BOM / encoding issues ------------------
def _read_json_file(path: str) -> Any:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Rows file not found: {path}")
    raw = p.read_bytes()
    # try common codecs in order; utf-8-sig handles BOM automatically
    for enc in ("utf-8", "utf-8-sig", "utf-16", "latin-1"):
        try:
            text = raw.decode(enc)
            return json.loads(text)
        except Exception:
            continue
    # final attempt: replace undecodable bytes and parse
    text = raw.decode("utf-8", errors="replace")
    return json.loads(text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Transform CSV rows using mapping rules")
    parser.add_argument("--rows", help="Path to JSON array of rows (fallback if parse_csv not used)")
    parser.add_argument("--rules", default=RULES_DEFAULT_PATH, help="Path to transformation rules JSON")
    parser.add_argument("--source", help="Optional source name for metadata")
    args = parser.parse_args()

    if args.rows:
        try:
            rows = _read_json_file(args.rows)
        except Exception as exc:
            print(f"Failed to read rows file '{args.rows}': {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        print("--rows is required when running standalone", file=sys.stderr)
        sys.exit(1)

    # expect rows to be a list; if it's a dict containing rows, normalize
    if isinstance(rows, dict) and "rows" in rows:
        rows = rows["rows"]
    if not isinstance(rows, list):
        print("Input rows must be a JSON array of objects", file=sys.stderr)
        sys.exit(1)

    result = run(rows=rows, rules_path=args.rules, source_name=args.source)
    # Print full JSON result for downstream capture
    print(json.dumps(result, indent=2, ensure_ascii=False))


# Cleaner implementations --------------------------------------------------

def _trim(value: Any, _: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def _lowercase(value: Any, _: Any) -> Any:
    return value.lower() if isinstance(value, str) else value


def _titlecase(value: Any, _: Any) -> Any:
    return value.title() if isinstance(value, str) else value


def _strip_non_digits(value: Any, _: Any) -> Any:
    if not isinstance(value, str):
        return value
    return "".join(ch for ch in value if ch.isdigit())


def _prefix_if_missing(value: Any, params: Any) -> Any:
    if not isinstance(value, str) or not value:
        return value
    prefix = params.get("prefix", "") if isinstance(params, dict) else ""
    min_length = int(params.get("min_length", 0)) if isinstance(params, dict) else 0
    if prefix and not value.startswith(prefix):
        if min_length and len(value) < min_length:
            return value
        return f"{prefix}{value}"
    return value


def _map_values(value: Any, params: Any) -> Any:
    if not isinstance(params, dict):
        return value
    mapping = params
    return mapping.get(value, value)


CLEANERS = {
    "trim": _trim,
    "lowercase": _lowercase,
    "titlecase": _titlecase,
    "strip_non_digits": _strip_non_digits,
    "prefix_if_missing": _prefix_if_missing,
    "map_values": _map_values,
}


if __name__ == "__main__":  
    main()