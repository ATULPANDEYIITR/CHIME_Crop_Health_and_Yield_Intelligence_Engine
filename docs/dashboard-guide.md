# Dashboard operator guide

## Field register

Use search for field name or location. Crop and risk selectors are applied by the API, and page navigation requests only the active 50-row page. The record count reflects the complete active filter, not just the visible page.

## CSV export

The export button downloads all fields matching the current search, crop, and risk filters. It requests records in batches rather than exporting only the visible page. CSV text cells that begin with spreadsheet formula markers are neutralized; numeric values remain numeric.

The export represents a read-through across multiple HTTP pages. Concurrent writes during the export can change pagination between requests, so schedule large exports during a quiet period when a consistent point-in-time snapshot is required.

## Historical analytics

Choose a 7, 30, 90, or 365-day window. The trend, mean health, crop aggregates, risk counts, and top stress signals are computed from saved operator observations. CHIME's underlying crop model remains heuristic and is not a locally calibrated agronomic forecast.

## Recent field activity

The activity feed shows the latest field creation and deletion events with client category, a shortened resource identifier, a shortened request identifier, and event time. It is useful for tracing changes across application responses and audit records. It does not identify named users, and database administrators can still alter the underlying SQLite file directly.
