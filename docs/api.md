# CHIME API reference

All API responses are JSON except static assets and empty `204` responses. Field and audit endpoints are protected when `CHIME_API_TOKEN` is configured. Liveness, readiness, and configuration remain public.

## Request correlation

Every response includes `X-Request-ID`. CHIME generates this identifier for each request and stores it with field mutation audit events. It is intended for correlating application-side records; it is not an authenticated user identity.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/health | Process liveness and version |
| GET | /api/v1/ready | Database readiness and active schema version |
| GET | /api/v1/config | Crop, stage and unit registry |
| GET | /api/v1/summary | Aggregate field summary |
| GET | /api/v1/fields | Searchable, filterable field page |
| POST | /api/v1/fields | Validate, assess and save a field |
| GET | /api/v1/fields/{id} | Retrieve one field |
| DELETE | /api/v1/fields/{id} | Delete one field |
| GET | /api/v1/audit | Field mutation audit page |

## Field list query parameters

- `limit`: integer from 1 to 200; default 100.
- `offset`: integer from 0 to 1,000,000; default 0.
- `crop`: an exact crop name from `/api/v1/config`.
- `risk_level`: `stable`, `watch`, or `elevated`.
- `search`: case-insensitive substring match against field name and location; up to 120 characters. Literal percent, underscore and exclamation characters are escaped.

Example:

```bash
curl -H "Authorization: Bearer $CHIME_API_TOKEN" \
  "http://127.0.0.1:8080/api/v1/fields?limit=25&offset=25&crop=Wheat&risk_level=watch&search=north"
```

A field page returns `items`, `total`, `limit`, `offset`, and `has_more`. The count reflects the active filters, not the unfiltered table.

## Audit events

The audit endpoint supports `limit`, `offset`, `event_type` (`field.created` or `field.deleted`), and `resource_id`. Entries record resource identifiers, event type, actor category, request ID and UTC time. They do not store field measurements or bearer tokens. Actor categories distinguish an authenticated API client from a local unauthenticated client; CHIME does not currently identify individual users.

Example:

```bash
curl -H "Authorization: Bearer $CHIME_API_TOKEN" \
  "http://127.0.0.1:8080/api/v1/audit?limit=50&event_type=field.created"
```

The audit log is append-only through the application API. Database administrators can still modify the SQLite file directly; it is not tamper-proof storage or a compliance certification.


## Historical analytics

`GET /api/v1/analytics?days=30` returns aggregates of field observations created within a trailing UTC window. `days` must be an integer from 1 to 365 (default 30).

The response includes the observation count, mean health score, indicative yield arithmetic, risk counts, daily aggregates, crop breakdown, and the ten most frequently occurring stress indicators. The trend includes dates with saved observations only; missing dates are not treated as zero-health days. The output describes the saved heuristic assessments and is not a forecast or a confirmed agronomic diagnosis.


## Liveness and readiness

`GET /api/v1/health` is a lightweight process liveness response. `GET /api/v1/ready` performs a small database query and reports the schema version; it returns a service-unavailable response when the store cannot be reached. Neither endpoint exposes database paths or credentials. The Docker health check uses readiness so a running process with an unavailable database is not treated as healthy.
