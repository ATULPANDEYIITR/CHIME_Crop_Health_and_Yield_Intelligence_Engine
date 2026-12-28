# CHIME — Crop Health and Yield Intelligence Engine

CHIME is a field-observation dashboard and decision-support API. It turns operator-supplied vegetation, soil, and recent-weather readings into a transparent crop-health index, stress signals, and an **indicative** yield-planning estimate. It includes a responsive browser interface, SQLite persistence, a Python assessment engine, a small C++17 diagnostic CLI, and automated tests.

> **Important model limitation:** CHIME uses an explainable heuristic with illustrative crop reference bands and baseline yields. It has not been calibrated or validated against local farm outcomes. Yield values are planning indicators, not harvest forecasts. Do not use the score alone to make irrigation, fertilizer, pesticide, insurance, procurement, financial, or harvest decisions. Read [the assessment model notes](docs/assessment-model.md) before operational use.

## What is included

- **Field register:** create, view, search, filter by crop/risk, paginate, and delete field observations. Records retain the exact submitted measurements and generated assessment.
- **Historical analytics:** daily health trends, crop breakdown, risk distribution, and recurring stress-signal counts for configurable windows up to 365 days.
- **Audit history:** request-correlated field creation/deletion events, exposed through a protected API and a recent-activity dashboard feed.
- **Crop health index:** weighted vegetation (35%), soil moisture (25%), pH (15%), temperature (15%), and seven-day rainfall (10%) components.
- **Stress signals:** interpretable indicators and conservative follow-up suggestions linked to out-of-band readings.
- **Indicative yield arithmetic:** crop baseline × health factor × field area, shown in metric tonnes with the assumptions disclosed.
- **Dashboard:** responsive overview, historical trends, stress indicators, recent audit activity, and filtered full-register CSV export.
- **API:** same-origin JSON endpoints under `/api/v1`, with request validation, request-size limits, and optional bearer-token protection.
- **Persistence:** SQLite with WAL mode, indexed field lookups, and a versioned schema marker.
- **Database operations:** verified online backups, read-only integrity checks, and documented restore steps.
- **C++17 utility:** a standalone field-condition diagnostic score, separate from the crop-specific Python model.
- **Operations:** Docker image, loopback-only Compose exposure, health check, non-root runtime, and GitHub Actions CI.

## Architecture

```text
Browser UI (web/)
      │ same-origin JSON
      ▼
Python WSGI API ────── Rule-based assessment (chime/domain.py)
      │
      ▼
SQLite field store (chime/storage.py)

C++17 diagnostic CLI (main.cpp + src/ + include/)
```

See [architecture notes](docs/architecture.md) for component boundaries, persistence, and deployment assumptions.

## Requirements

- Python 3.11 or later.
- C++17 compiler and CMake 3.20 or later for the optional C++ tool.
- Docker Engine with the Compose plugin for container deployment.

The Python assessment and API use the Python standard library. `requirements.txt` installs Waitress, the production WSGI server used by the Docker image.

## Run locally

From the repository root:

```bash
python -m venv .venv
```

Activate the virtual environment, then install the WSGI server:

```bash
# Linux / macOS
source .venv/bin/activate
python -m pip install -r requirements.txt

# Windows PowerShell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the application:

```bash
python -m chime
# or: python main.py
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The local entry point binds to loopback by default. If Waitress is installed, `python -m chime` uses it with eight worker threads; otherwise it falls back to a threaded development server. For an explicit Waitress command, use `waitress-serve --listen=127.0.0.1:8080 --threads=8 chime.app:application`.

The first launch creates `data/chime.sqlite3`. No sample fields are inserted. Add a field from the dashboard to begin.

## Configuration

Configuration is read from process environment variables:

| Variable | Default | Description |
|---|---|---|
| `CHIME_HOST` | `127.0.0.1` | Bind address for `python -m chime` |
| `CHIME_PORT` | `8080` | HTTP port for `python -m chime` |
| `CHIME_DATABASE_PATH` | `data/chime.sqlite3` | SQLite database path; parent directory is created |
| `CHIME_API_TOKEN` | empty | Optional bearer token required for field, summary, and crop-data API routes |

`.env.example` documents the variables. Python does not automatically load `.env`; export values in your shell. Docker Compose automatically reads a project `.env` file. When a token is configured, the dashboard asks for it and keeps it in browser `sessionStorage` for that session only.

For a local Windows PowerShell session, for example:

```powershell
$env:CHIME_HOST = "127.0.0.1"
$env:CHIME_PORT = "8080"
$env:CHIME_DATABASE_PATH = "data/chime.sqlite3"
python -m chime
```

## Use the API

Health and configuration endpoints are public. Field and aggregate endpoints require `Authorization: Bearer <token>` when `CHIME_API_TOKEN` is non-empty.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Process liveness and version |
| `GET` | `/api/v1/ready` | Database readiness and active schema version |
| `GET` | `/api/v1/config` | Crop and growth-stage choices, units |
| `GET` | `/api/v1/summary` | Aggregate health, risk, and indicative yield |
| `GET` | `/api/v1/analytics?days=30` | Historical health trends, crop performance, and stress signals |
| `GET` | `/api/v1/audit?limit=100` | Protected field mutation audit history |
| `GET` | `/api/v1/fields?limit=50&offset=0&crop=Wheat&risk_level=watch&search=north` | Search, filter, and paginate field records |
| `POST` | `/api/v1/fields` | Validate, assess, and save a field observation |
| `GET` | `/api/v1/fields/{id}` | Retrieve one field |
| `DELETE` | `/api/v1/fields/{id}` | Delete one field |

Example request (with no API token configured):

```bash
curl -X POST http://127.0.0.1:8080/api/v1/fields \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "North Block",
    "location": "Lucknow, Uttar Pradesh",
    "crop": "Wheat",
    "growth_stage": "Vegetative",
    "area_ha": 2.5,
    "ndvi": 0.72,
    "soil_moisture_pct": 42,
    "soil_ph": 6.5,
    "temperature_c": 24,
    "rainfall_7d_mm": 24,
    "days_after_sowing": 45
  }'
```

Supported crops: Wheat, Rice, Maize, Cotton, Soybean, Sugarcane, and Pulses. Supported growth stages: Establishment, Vegetative, Flowering, Grain filling, and Maturity. The API returns `422` for invalid observations, `413` for bodies larger than 64 KiB, and stable JSON error objects for other expected failures.

## C++17 diagnostic utility

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
./build/chime-cpp 0.70 45 6.5 24 25
```

Arguments are NDVI, soil moisture percent, soil pH, temperature in Celsius, and rainfall over seven days in millimetres. This standalone generic diagnostic is intended for cross-language tooling and does not currently use the crop-specific Python profiles or calculate yield.

## Tests and quality checks

Run the complete local test suite:

```bash
python -m compileall -q chime tests
python -m unittest discover -s tests -v
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

GitHub Actions runs the Python suite on Python 3.11, 3.12, and 3.13, builds and tests the C++17 target, runs the CLI smoke test, and builds the Docker image.

## Database backup and integrity

Create a verified online backup and check a database without modifying it:

```bash
python -m chime backup --destination backups/chime-latest.sqlite3
python -m chime integrity-check --database backups/chime-latest.sqlite3
```

Existing backup files are protected from accidental replacement; use `--overwrite` only after checking the destination. See [database operations](docs/operations.md) for Docker, retention, and restore guidance.

## Container deployment

Build and start with Compose:

```bash
docker compose build
docker compose up -d
```

The host port is bound to `127.0.0.1:8080`; the named `chime-data` volume persists the SQLite database. To configure an API token, copy `.env.example` to `.env`, set `CHIME_API_TOKEN` to a high-entropy secret, and restart the service. Do not commit `.env`.

For remote access, put CHIME behind a TLS reverse proxy, restrict inbound network access, set a strong API token, and back up the persistent volume. The container runs as a non-root user, drops Linux capabilities, uses a read-only root filesystem, and exposes a database-readiness health check. Do not publish an unprotected instance to the public internet.

## Data, privacy, and troubleshooting

- Field observations are stored locally in SQLite. The application does not send data to external services.
- Back up the database while the application is stopped, or use SQLite's online backup mechanism. Restore into the configured `CHIME_DATABASE_PATH` and verify `/api/v1/health`, `/api/v1/ready`, and the field register.
- `401 Unauthorized`: the API token is missing or invalid. Open the key control in the header and enter the configured token.
- `503 Service Unavailable`: check database path permissions, available disk space, and whether the volume is mounted read/write.
- Port already in use: change `CHIME_PORT` for a local run or `CHIME_PUBLISHED_PORT` for Compose.
- Empty dashboard: this is expected until you enter real observations; CHIME intentionally does not seed fabricated data.
- Unexpected assessment: check units, sensor calibration, measurement time, and the crop reference bands in `chime/domain.py`.

See the [API reference](docs/api.md) for filter, pagination, audit, and analytics contracts. See [database operations](docs/operations.md) for verified backup, integrity, and restore guidance. See [SECURITY.md](SECURITY.md) for deployment boundaries and vulnerability reporting. The project currently has no repository license file; no license is implied by this README.
