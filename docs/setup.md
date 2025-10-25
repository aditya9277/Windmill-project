# Windmill Local Setup Guide

This guide walks you through installing Windmill locally on Windows using Docker Desktop and the Windmill CLI. It also documents common issues encountered during setup and how to resolve them.

## 1. Prerequisites

- Windows 10/11 with WSL 2 enabled
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (ensure the "Use WSL 2 based engine" option is enabled)
- [Node.js 18+](https://nodejs.org/en/download/) (required for the Windmill CLI)
- [Yarn](https://classic.yarnpkg.com/lang/en/docs/install)` (optional but recommended)

Ensure Docker Desktop is running before continuing.

## 2. Install the Windmill CLI

```powershell
yarn global add windmill-cli
# If yarn is unavailable, use: npm install -g windmill-cli
```

Verify the installation:

```powershell
wmill --version
```

## 3. Launch Windmill via Docker Compose

1. Clone the official Windmill repository (for Docker assets):

    ```powershell
    git clone https://github.com/windmill-labs/windmill.git "$env:USERPROFILE\windmill"
    cd "$env:USERPROFILE\windmill"
    ```

2. Start the Windmill stack using the provided compose file:

    ```powershell
    docker compose -f docker/docker-compose.yml up -d
    ```

3. Once containers are running, open <http://localhost:8000> to access the Windmill UI. The default credentials are `test@windmill.dev` / `windmill`.

### Troubleshooting

- **Docker Desktop fails to start containers**: Ensure WSL integration is enabled for your default distro. Restart Docker Desktop and retry.
- **Port 8000 already in use**: Edit `docker/docker-compose.yml` and change the exposed port for the `windmill` service (e.g., `8001:8000`).
- **PostgreSQL permission errors**: Delete the `docker/.data` directory created by compose and rerun `docker compose up`.

## 4. Seed Environment Variables

Windmill jobs can leverage secrets for API keys and tokens. Define the following secrets in the Windmill UI (Settings → Secrets):

- `MOCK_API_BASE_URL` – Base URL from MockAPI.io (e.g., `https://mockapi.io/api/v1`)
- `MOCK_API_TOKEN` – API key or bearer token (optional; use `None` if the endpoint is public)

## 5. Import Repository Scripts

From this repository root:

```powershell
wmill push script windmill/scripts/parse_csv.py --workspace default
wmill push script windmill/scripts/transform_customer.py --workspace default
wmill push script windmill/scripts/push_customer_api.py --workspace default
wmill push script windmill/scripts/generate_report.py --workspace default
wmill push flow windmill/flows/csv_customer_onboarding.flow.json --workspace default
```

Confirm in the Windmill UI that the scripts and the flow appear under the `default` workspace.

## 6. Verify the Setup

1. Open the `CSV Customer Onboarding` flow in the UI.
2. Trigger a manual run and upload `sample_data/customers_sample.csv`.
3. Inspect the run log to confirm the pipeline executes the parsing, transformation, API integration, and reporting steps.

## 7. Shutdown Instructions

To stop the local Windmill environment:

```powershell
cd "$env:USERPROFILE\windmill"
docker compose -f docker/docker-compose.yml down
```

## Challenges Encountered

- **Networking between host and containerized Postgres**: Resolved by using the provided compose network.
- **SSL issues when using MockAPI via HTTP**: MockAPI requires HTTPS. Ensure the base URL starts with `https://`.
- **Yarn not found**: Installed Yarn via `npm install -g yarn`.

Document any additional hiccups you observe in `docs/setup.md` for future team members.
