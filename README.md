# Windmill CSV Customer Onboarding Pipeline

This repository contains a Windmill-based data ingestion flow that ingests customer CSV files, applies configurable transformation rules, and persists customer records to a mock CRM API. The project is structured to make it easy to adjust transformation logic, validations, and downstream integrations without reworking the entire pipeline.

## Repository Layout

- `windmill/flows/` – Exported Windmill flow definitions (JSON) ready to import.
- `windmill/scripts/` – Python scripts referenced by the flow (parsing, transformation, API integration, reporting).
- `config/transformation_rules.json` – Declarative configuration that drives the transformation layer.
- `sample_data/` – Example CSV files and expected artefacts.
- `reports/` – Example processing reports for documentation/demo purposes.
- `docs/` – Setup, developer, and user documentation.

## Quick Start

1. Follow `docs/setup.md` to install Windmill locally and configure dependencies (Docker + Windmill CLI).
2. Import the flow in `windmill/flows/csv_customer_onboarding.flow.json` into your Windmill instance.
3. Upload the sample CSV in `sample_data/customers_sample.csv` via the Windmill UI or trigger API.
4. Review the run results and generated report artefacts.

## Key Features

- Strong separation between CSV parsing, validation, transformation, API delivery, and reporting.
- Configurable transformation pipeline powered by `config/transformation_rules.json`.
- Mock API integration using MockAPI.io, including retry + error handling and row-level reporting.
- Documentation covering environment setup, developer customization, and operator usage.

## Next Steps

- Watch the demo (see `docs/user_guide.md`) to understand the full workflow.
- Modify `config/transformation_rules.json` to adapt the pipeline for a new customer.
- Extend the transformation scripts under `windmill/scripts/` if you need advanced business logic.
