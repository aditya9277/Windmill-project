# User Guide: CSV Customer Upload Flow

This guide explains how operators can run the CSV customer onboarding flow in Windmill, interpret results, and access error reports.

## 1. Launch the Flow

1. Log in to Windmill at `http://localhost:8000`.
2. Navigate to **Flows → CSV Customer Onboarding**.
3. Click **Run flow**.
4. In the modal:
   - Upload the CSV file (use `sample_data/customers_sample.csv` to test).
   - Optionally override the default transformation rules path or mock API URL.
5. Press **Run**.

## 2. Monitor Execution

- The run details page shows each step:
  - `Parse CSV` – validates columns, delimiter, row counts.
  - `Transform Rows` – applies rules and highlights validation failures.
  - `Post to Mock API` – pushes valid customers and records API responses.
  - `Generate Report` – produces a JSON summary and CSV export.
- Status badges indicate success, partial success, or failure. Click a step to expand its logs.

## 3. Review Output Artefacts

The flow returns two artefacts in the final step:

1. `run_summary.json` – Contains high-level metrics (total rows, success count, failure count, warnings).
2. `row_report.csv` – Row-level detail with columns: `row_number`, `status`, `messages`, `external_id`.

Download both via the run output panel or the Windmill file browser under `/tmp/windmill_runs/<run_id>/`.

## 4. Handling Errors

- Rows flagged with `status = failed` remain in the report but are not posted to the API.
- Recommended remediation workflow:
  1. Sort `row_report.csv` by `status`.
  2. For each failed row, read the `messages` column to understand the validation error or API rejection.
  3. Correct the input data and rerun the flow. Only erroneous rows need to be re-uploaded.
- Repeated API failures automatically trigger up to 3 retries with exponential backoff (1s, 2s, 4s). Persistent failures are logged with the final HTTP status code and response body.

## 5. Demo Video Checklist

When recording the required 5–10 minute demo:

1. Start with an overview of the flow pipeline (show the Windmill UI graph).
2. Upload the sample CSV and run the flow.
3. Highlight transformation results and row-level error handling.
4. Demonstrate editing `config/transformation_rules.json` (e.g., add a new mapping) and rerun.
5. Show the generated report files and how to interpret them.

## 6. Frequently Asked Questions

- **Can I run multiple flows simultaneously?** Yes, each run is isolated. Ensure the mock API quota allows the volume.
- **How do I switch mock API environments?** Update the `MOCK_API_BASE_URL` secret or pass a different URL as an override parameter at runtime.
- **What happens to warnings?** Rows with warnings are still sent to the API. Warnings surface in the report for manual follow-up.
