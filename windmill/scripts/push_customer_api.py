"""Windmill script: Push transformed customers to the mock API service.

Inputs (Windmill):
- prepared_rows: list[{row_number:int, payload:dict}]
- base_url: optional override, defaults to env MOCK_API_BASE_URL
- resource_path: optional (defaults to "/customers")
- api_token: optional bearer/API key token (falls back to env MOCK_API_TOKEN)

Outputs:
- api_results: per-row delivery status
- stats: aggregate counts such as sent, created, failed, retried
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any, Dict, List, Optional

import requests

DEFAULT_RESOURCE_PATH = "/customers"
RETRY_ATTEMPTS = 3
TIMEOUT_SECONDS = 10


def build_headers(token: Optional[str]) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def post_with_retry(session: requests.Session, url: str, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
    attempt = 0
    attempts_used = 0
    last_error: Optional[str] = None
    retry_delays = [1, 2, 4]

    while attempt < RETRY_ATTEMPTS:
        try:
            response = session.post(url, json=payload, headers=headers, timeout=TIMEOUT_SECONDS)
            status = response.status_code
            if status >= 500:
                last_error = f"Server error {status}: {response.text[:200]}"
            else:
                return {
                    "status": status,
                    "body": safe_json(response),
                    "text": response.text,
                    "attempts": attempt + 1,
                }
        except requests.RequestException as exc:  # pragma: no cover - network issue
            last_error = str(exc)
        time.sleep(retry_delays[min(attempt, len(retry_delays) - 1)])
        attempt += 1
        attempts_used = attempt

    return {"status": None, "error": last_error, "attempts": max(attempts_used, 1)}


def safe_json(response: requests.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def run(prepared_rows: List[Dict[str, Any]], base_url: Optional[str] = None, resource_path: str = DEFAULT_RESOURCE_PATH, api_token: Optional[str] = None) -> Dict[str, Any]:
    resolved_base = base_url or os.environ.get("MOCK_API_BASE_URL")
    if not resolved_base:
        raise ValueError("Mock API base URL is required. Provide base_url or set MOCK_API_BASE_URL.")

    resolved_token = api_token or os.environ.get("MOCK_API_TOKEN")
    endpoint = resolved_base.rstrip("/") + resource_path
    headers = build_headers(resolved_token)

    session = requests.Session()
    api_results: List[Dict[str, Any]] = []
    stats = {"sent": 0, "created": 0, "failed": 0, "retried": 0}

    for entry in prepared_rows:
        row_number = entry.get("row_number")
        payload = entry.get("payload") or {}
        result = post_with_retry(session, endpoint, payload, headers)
        status = result.get("status")
        body = result.get("body")
        row_status = "failed"
        message = ""
        external_id = None

        if status and 200 <= status < 300:
            row_status = "success"
            stats["created"] += 1
            external_id = body.get("id") if isinstance(body, dict) else None
            message = "Created"
        else:
            stats["failed"] += 1
            message = result.get("error") or f"HTTP {status}: {result.get('text', '')[:200]}"
            stats["retried"] += max(0, (result.get("attempts", 1) - 1))

        stats["sent"] += 1

        api_results.append(
            {
                "row_number": row_number,
                "status": row_status,
                "http_status": status,
                "message": message,
                "external_id": external_id,
                "payload": payload,
            }
        )

    session.close()

    return {
        "api_results": api_results,
        "stats": stats,
    }


def run_windmill(prepared_rows: List[Dict[str, Any]], base_url: Optional[str] = None, resource_path: str = DEFAULT_RESOURCE_PATH, api_token: Optional[str] = None) -> Dict[str, Any]:
    return run(prepared_rows=prepared_rows, base_url=base_url, resource_path=resource_path, api_token=api_token)


def main() -> None:
    parser = argparse.ArgumentParser(description="Push prepared customers to mock API")
    parser.add_argument("--input", help="Path to JSON array of prepared_rows")
    parser.add_argument("--base-url", help="Mock API base URL override")
    parser.add_argument("--resource-path", default=DEFAULT_RESOURCE_PATH, help="Resource path (default /customers)")
    parser.add_argument("--token", help="API token")

    args = parser.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as handle:
            prepared_rows = json.load(handle)
    else:
        prepared_rows = []

    result = run(prepared_rows=prepared_rows, base_url=args.base_url, resource_path=args.resource_path, api_token=args.token)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":  # pragma: no cover - manual execution entrypoint
    main()
