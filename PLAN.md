# CHIME delivery plan

## Definition of done

- [x] Preserve and inspect the starter files and record the original commit SHA.
- [x] Define the project as a crop observation, crop-health monitoring, and indicative yield-planning tool.
- [x] Implement a validated and explainable assessment engine with explicit limitations.
- [x] Persist observations and assessments safely in SQLite.
- [x] Provide a responsive and accessible dashboard for field operations.
- [x] Expose a versioned API with clear status codes, bounded request bodies, and optional bearer-token protection.
- [x] Preserve and expand the C++17 entry point into a tested diagnostic utility.
- [x] Add Python and C++ automated tests for core behavior and error paths.
- [x] Add CI for supported Python versions, C++ build/tests, and container build.
- [x] Add Docker and Compose deployment with persistence and safer container defaults.
- [x] Document setup, configuration, API, model assumptions, security, and operations.
- [ ] Confirm remote CI after the changes are pushed.
- [ ] Perform a fresh Git clone and clone-based verification (network access was unavailable in the execution environment).
- [ ] Create the `backup-before-agent` Git tag (tag creation is not exposed by the connected GitHub actions).
- [ ] Tag a published release after remote CI and deployment review.

## Prioritized milestones

1. **M1 — Core domain and persistence:** input contract, transparent scoring, data store, and API.
2. **M2 — Operator experience:** responsive dashboard, field register, crop/risk summaries, and CSV export.
3. **M3 — Quality and portability:** Python tests, C++ diagnostic and tests, API edge cases.
4. **M4 — Operations:** CI, Docker, Compose, health checks, environment template, security and architecture docs.
5. **M5 — Remote verification:** remote CI, fresh clone, backup tag, and release only after checks pass.

## Decisions

- Use the Python standard library for the API, scoring, and persistence to minimize runtime dependencies; use Waitress in the container for WSGI serving.
- Keep SQLite as the single-node persistence layer because the starter repository has no external database configuration and a no-cost local deployment is preferred.
- Do not invent a sensor feed, satellite integration, ML model, farm dataset, or fabricated demo records.
- Keep the yield output explicitly indicative until local crop/region calibration and independent evaluation exist.
- Preserve the existing C++17 deliverable as a standalone diagnostic rather than making it an undeclared runtime dependency of the Python app.

## Verification status

Local validation is recorded in `PROGRESS.md`. Remote CI, clean-clone validation, backup tagging, and release tagging remain environment/connector dependent.
