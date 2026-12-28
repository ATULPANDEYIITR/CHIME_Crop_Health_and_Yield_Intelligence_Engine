# Security policy

## Supported deployment

Use CHIME on a trusted host or behind a TLS-terminating reverse proxy with network access controls. The built-in local server binds to loopback by default. Docker Compose also binds its host port to loopback.

Set a high-entropy `CHIME_API_TOKEN` before exposing the API to a shared network. The token is checked with constant-time comparison and is required for field, summary, and crop-data API routes. Health probes and static assets are intentionally public. The browser holds a submitted token in session storage only.

CHIME does not yet implement user identities, per-user authorization, tenant isolation, audit logs, or encrypted field-level storage. Do not deploy it as a public multi-tenant service or store regulated personal data without adding those controls.

## Automated dependency checks

GitHub Actions runs `pip-audit` against the declared Python runtime dependencies on pushes to the main and feature branches, pull requests targeting main, and a weekly schedule. Dependabot checks the Python package ecosystem and GitHub Actions for available updates. Review update pull requests and CI results before merging; automated dependency checks do not replace application security review, secret handling, or deployment hardening.

## Reporting a vulnerability

Do not publish credentials, API tokens, private farm records, or exploit details in a public issue. Use GitHub private vulnerability reporting if it is enabled for this repository; otherwise contact the repository maintainer through a private channel. Include the affected version, impact, and a minimal reproduction.

## Data protection

- Keep `.env`, database files, backups, and runtime logs out of version control.
- Restrict permissions on the SQLite volume and protect backups.
- Rotate a token immediately if it is exposed.
- Back up the database before upgrades and test restoration periodically.
