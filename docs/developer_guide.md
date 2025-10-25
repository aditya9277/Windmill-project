# Developer Guide: Extending the Transformation Pipeline

This document explains how the Windmill CSV onboarding solution is organized, how the transformation layer works, and how to adapt the system for new business requirements without rewriting the flow.

## 1. Architecture Overview

The pipeline is broken down into modular Windmill scripts:

1. `parse_csv.py` – Reads the uploaded CSV, applies structural validation, and normalizes raw rows.
2. `transform_customer.py` – Applies declarative mapping and rule-based transformations defined in `config/transformation_rules.json`.
3. `push_customer_api.py` – Pushes transformed customers to the mock API with retries and error capture.
4. `generate_report.py` – Aggregates per-row status into a summary artefact for operators.

The flow orchestrates these scripts in sequence, passing context data between steps through Windmill's flow variables.

## 2. Transformation Rules File

`config/transformation_rules.json` encapsulates field mappings, value normalization, and validation logic. It has three main sections:

- `field_map`: Maps CSV columns (`source`) to customer object paths (`target`). Supports dot notation for nested fields.
- `value_rules`: Defines standard cleaners (e.g., `trim`, `lowercase`) and custom Python expressions executed safely via a sandboxed environment.
- `validators`: Row-level checks that raise explicit errors with actionable messages.

### Example Snippet

```json
{
  "field_map": {
    "company_name": "name",
    "contact_email": "primaryContact.email",
    "contact_first_name": "primaryContact.firstName"
  },
  "value_rules": {
    "primaryContact.phone": ["strip_non_digits", {"truncate": 15}]
  },
  "validators": [
    {
      "condition": "not row['contact_email'] or '@' not in row['contact_email']",
      "message": "Missing or invalid email address"
    }
  ]
}
```

## 3. Adding New Field Mappings

1. Update `config/transformation_rules.json` and add an entry under `field_map`. Use dot notation (`metadata.tags[0]`) to populate nested structures.
2. If the CSV column name changes, update the key accordingly.
3. Run the sample flow with `sample_data/customers_sample.csv` (or a copy) to confirm the mapping behaves correctly.

## 4. Creating Custom Cleaners or Transformers

The script exposes reusable helper functions inside `transform_customer.py`. To add a new cleaner:

1. Implement a function within the `CLEANERS` dictionary, e.g., `"to_title_case": lambda value, _: value.title()`.
2. Reference it in `value_rules` sequence for any target field.
3. For logic that needs access to the full row, add a callable in `ROW_TRANSFORMS`. These receive `(row, context)` and must return an updated row dict.

## 5. Adding Business Validations

1. Append a new validator object to the `validators` list in the configuration file.
2. Use Python expressions referencing `row` and `customer` to describe the failure condition.
3. Provide a concise `message` that will surface in the processing report.
4. Optional: add `severity` (info, warning, error) to control whether the record fails or proceeds with warnings.

## 6. Extending API Integrations

To target a different downstream system:

1. Copy `push_customer_api.py` and adjust the HTTP logic (endpoint URL, headers, payload schema).
2. Update the Windmill flow to call the new script or toggle via a flow parameter.
3. Keep the `SAFE_KEYS` list and retry policy consistent to preserve error handling semantics.

## 7. Testing Changes Locally

- **Unit-style testing**: Run the scripts locally using Python 3.11+ (Windmill runtime). Example:
  ```powershell
  python windmill/scripts/transform_customer.py --input sample_data/customers_sample.csv --rules config/transformation_rules.json
  ```
- **Flow validation**: Trigger the Windmill flow with the updated configuration and inspect the per-row results in the execution log.

## 8. Version Control Strategy

- Commit updates to `config/transformation_rules.json` separately from script changes to make diffs easy to review.
- Document major rule additions in `docs/developer_guide.md` under a "Changelog" section if needed.

By adhering to the modular pattern above, you can onboard new customers by editing configuration and adding small helper functions instead of restructuring the flow.
