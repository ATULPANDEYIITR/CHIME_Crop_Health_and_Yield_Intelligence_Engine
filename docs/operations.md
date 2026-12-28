# Database operations

CHIME stores field observations and their assessment results in SQLite. A backup must include a consistent database snapshot, including committed data that may still reside in the WAL. Use the maintenance commands below rather than copying only the main database file while the service is running.

## Create a verified backup

Run from the repository root:

```bash
python -m chime backup --destination backups/chime-$(date -u +%Y%m%dT%H%M%SZ).sqlite3
```

The command uses SQLite's online backup API, writes to a temporary file in the destination directory, runs `PRAGMA integrity_check` against the completed backup, and only then installs the backup at the requested path. New backups do not overwrite existing files. Replacing one requires the explicit `--overwrite` option.

For Docker Compose, the database path inside the service is `/data/chime.sqlite3`. A backup destination should be on a persistent mounted path and copied off the host according to the deployment's retention policy. Do not treat a file kept only inside the same volume as disaster recovery.

## Verify a database

```bash
python -m chime integrity-check --database data/chime.sqlite3
python -m chime integrity-check --database backups/chime-latest.sqlite3
```

The check opens the database read-only and returns the SQLite integrity result. The command exits with status 2 when the database reports an integrity error or cannot be opened.

## Restore procedure

1. Stop CHIME so no process is writing to the database.
2. Preserve a copy of the current database and any relevant operational evidence.
3. Run the integrity-check command against the candidate backup.
4. Copy the verified backup to the configured `CHIME_DATABASE_PATH`.
5. Remove stale `-wal` and `-shm` sidecar files only while the service is stopped.
6. Start CHIME and verify `/api/v1/health`, the field register, the summary, and the audit history.
7. Keep the pre-restore database until the restored instance has been checked.

The maintenance utility intentionally does not perform an automatic in-place restore. This keeps destructive replacement outside a routine backup command and requires an operator to verify the target path and preserve the previous database.

## Schema version

CHIME records its SQLite schema level in `PRAGMA user_version`. Current schema version: `1`. Startup applies idempotent table/index creation and records the current version. Startup refuses to open a database marked with a newer schema version rather than silently downgrading it.

## Operational limits

- Backups contain farm and field records. Protect backup files as sensitive operational data.
- On POSIX systems CHIME creates backup files with owner-only permissions.
- The audit trail is application-level history, not tamper-proof or externally replicated.
- SQLite remains a single-node storage choice. For larger concurrent deployments, plan a reviewed migration to a managed relational database rather than sharing a SQLite file over network storage.
