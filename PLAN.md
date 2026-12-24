# CHIME delivery plan

## Definition of done

- [x] Preserve and inspect the starter files and record the original commit SHA.
- [x] Define CHIME as a crop-observation, crop-health monitoring, and indicative yield-planning tool.
- [x] Implement a validated and explainable crop assessment engine with explicit model limitations.
- [x] Persist observations and assessments safely in SQLite.
- [x] Provide a responsive and keyboard-operable dashboard for field operations.
- [x] Expose a versioned API with bounded request bodies, validation, stable status codes, and optional bearer-token protection.
- [x] Preserve and expand the C++17 entry point into a tested diagnostic utility.
- [x] Add Python unit/integration tests and C++ tests for core behavior and error paths.
- [x] Add CI for Python 3.11–3.13, C++17 build/tests, JavaScript syntax, and container build.
- [x] Add Docker and Compose deployment configuration with persistent storage and safer container defaults.
- [x] Document setup, configuration, API usage, architecture, model assumptions, security, and operations.
- [x] Verify remote CI: all four jobs passed on run [51502724568](https://github.com/ATULPANDEYIITR/CHIME_Crop_Health_and_Yield_Intelligence_Engine/actions/runs/51502724568).
- [x] Verify a fresh GitHub Actions checkout, dependency installation, application tests, C++ build/tests, and Docker image build.
- [x] Create and verify `backup-before-agent` at the original commit `a299710536ec8d378daefc477c9d1a85521087d8`.
- [ ] Create a versioned `v1.0.0` release after the release workflow's CI gate passes.

## Prioritized milestones

1. **M1 — Core domain and persistence:** input contract, transparent scoring, store, and API. Complete.
2. **M2 — Operator experience:** responsive dashboard, field register, crop/risk summaries, and CSV export. Complete.
3. **M3 — Quality and portability:** Python tests, C++ diagnostic/tests, and API edge cases. Complete.
4. **M4 — Operations:** CI, Docker, Compose, health checks, environment template, security and architecture docs. Complete.
5. **M5 — Remote verification and release:** completed for CI and recovery tag; release tagging remains gated on the release workflow.

## Decisions

- Use the Python standard library for API, scoring, and persistence to minimize runtime dependencies; use Waitress in the container for WSGI serving.
- Keep SQLite as the single-node persistence layer because the starter repository has no external database configuration and a no-cost local deployment is preferred.
- Do not invent a sensor feed, satellite integration, ML model, farm dataset, or fabricated demo records.
- Keep yield outputs explicitly indicative until region/crop calibration and independent evaluation exist.
- Preserve the C++17 deliverable as a standalone diagnostic rather than making it an undeclared runtime dependency of the Python app.
- Do not deploy to an unconfigured host or introduce paid services.

## Verification status

- Local validation and the live HTTP smoke test are recorded in `PROGRESS.md`.
- Remote CI and clean-checkout verification passed on 2026-12-24; the container image build also passed.
- The backup tag points to the original starter commit.
- Direct local Git clone was unavailable because the execution environment could not resolve `github.com`; GitHub Actions successfully checked out the repository and ran the documented build/test stages.
- A public live deployment is not claimed because no existing deployment target or credentials were configured.
