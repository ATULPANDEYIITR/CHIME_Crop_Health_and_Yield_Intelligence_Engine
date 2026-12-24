# Changelog

All notable changes to CHIME are recorded here.

## [1.0.0] - 2026-12-24

### Added
- Responsive crop-intelligence dashboard with field registration, crop and risk summaries, search, and CSV export.
- Versioned Python WSGI JSON API with validation, bounded request bodies, optional bearer-token protection, and browser security headers.
- SQLite persistence for observation inputs and transparent heuristic assessments.
- Crop health scoring, stress indicators, follow-up suggestions, and indicative yield arithmetic with explicit model limitations.
- Standalone C++17 diagnostic utility and CTest coverage.
- Python unit and WSGI integration tests, GitHub Actions CI, Docker image, Compose deployment, and operations/security documentation.

### Changed
- Replaced the initialization-only Python and C++ entry points with functional crop-observation tooling.
- Expanded the CMake configuration to build and test the reusable C++ diagnostic library.
