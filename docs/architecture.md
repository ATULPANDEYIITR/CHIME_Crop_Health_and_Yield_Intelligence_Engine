# Architecture

CHIME is a dependency-light crop observation and decision-support application.

```text
Browser (HTML / CSS / JavaScript)
              |
              | same-origin HTTP + JSON
              v
        Python WSGI application
          |             |
          |             +--> Rule-based assessment engine
          |
          +--> SQLite field store (WAL, indexed lookups)

C++17 CLI --> standalone field-condition diagnostic library
```

## Runtime components

- `chime/domain.py` owns the input contract, crop reference bands, health score, stress indicators, recommendations, and indicative yield calculation.
- `chime/storage.py` owns versioned SQLite schema creation, parameterized statements, field persistence, mutation audit events, readiness checks, and aggregate queries. `chime/operations.py` provides consistent online backups and read-only integrity checks.
- `chime/app.py` exposes the same-origin dashboard and `/api/v1` JSON API through WSGI. It applies request-size limits, token checks when configured, request correlation, safe error responses, server-side failure logging, and baseline browser security headers.
- `web/` contains the responsive, dependency-free dashboard, including server-side field filters, page navigation, historical analytics, recent audit events, and filtered CSV export. It renders user-provided observations and never fabricates sample fields.
- `include/`, `src/`, `main.cpp`, and `cpp-tests/` provide a standalone C++17 diagnostic score and test target. It is intentionally documented as a generic diagnostic, not a byte-for-byte duplicate of the crop-specific Python model.

## Persistence and operations

SQLite stores each observation and its analysis together. The default path is `data/chime.sqlite3`; deployments should mount a persistent volume and back it up consistently. SQLite WAL mode supports concurrent readers and a single serialized writer. This single-node design is intended for a local or small trusted deployment, not a horizontally scaled multi-writer service.

The default Python entry point binds to `127.0.0.1`. The Docker image runs Waitress as a non-root user, stores data under `/data`, and publishes no host port by itself. Compose binds the published port to loopback. For remote access, place the service behind a TLS-terminating reverse proxy, restrict network access, and set `CHIME_API_TOKEN`.

## Security boundaries

The optional bearer token protects field, summary, analytics, and audit API endpoints. Liveness, readiness, configuration, and static application assets remain available for service probes and page loading. The browser keeps an entered token in `sessionStorage` only. Do not share tokens or expose an unprotected instance to an untrusted network. CHIME does not currently provide individual user accounts, role-based access, or multi-tenant isolation. Field mutation audit events identify the request and broad client category but do not identify a named person.
