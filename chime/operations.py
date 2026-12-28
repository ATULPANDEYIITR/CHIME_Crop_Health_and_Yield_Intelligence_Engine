"""Safe SQLite backup and integrity utilities for CHIME."""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any


def _read_only_uri(path: Path) -> str:
    return f"{path.as_uri()}?mode=ro"


def integrity_check(database_path: str | Path) -> dict[str, Any]:
    """Run SQLite's integrity_check without modifying the database."""
    path = Path(database_path).expanduser().resolve(strict=True)
    if not path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {path}")
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(_read_only_uri(path), uri=True, timeout=30.0)
        rows = connection.execute("PRAGMA integrity_check").fetchall()
        messages = [str(row[0]) for row in rows]
    except sqlite3.Error as exc:
        messages = [f"{type(exc).__name__}: {exc}"]
    finally:
        if connection is not None:
            connection.close()
    return {"database": str(path), "ok": messages == ["ok"], "messages": messages}


def backup_database(
    source_path: str | Path,
    destination_path: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create and verify a consistent SQLite backup using the online backup API.

    The temporary file is created next to the destination to keep the final
    installation atomic on the same filesystem. Existing backups are not
    overwritten unless the caller explicitly opts in.
    """
    source = Path(source_path).expanduser().resolve(strict=True)
    if not source.is_file():
        raise FileNotFoundError(f"Source database is not a file: {source}")
    destination = Path(destination_path).expanduser().resolve()
    if source == destination:
        raise ValueError("Backup destination must be different from the source database.")
    if destination.exists() and not overwrite:
        raise FileExistsError(f"Backup already exists: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        source_connection = sqlite3.connect(_read_only_uri(source), uri=True, timeout=30.0)
        destination_connection = sqlite3.connect(str(temporary), timeout=30.0)
        try:
            source_connection.backup(destination_connection, pages=256, sleep=0.05)
            result = [str(row[0]) for row in destination_connection.execute("PRAGMA integrity_check").fetchall()]
            if result != ["ok"]:
                raise sqlite3.DatabaseError("Backup integrity check failed: " + "; ".join(result))
        finally:
            destination_connection.close()
            source_connection.close()

        if os.name == "posix":
            os.chmod(temporary, 0o600)
        if overwrite:
            os.replace(temporary, destination)
        else:
            # An atomic hard-link operation prevents clobbering a file created
            # by another process after the initial existence check.
            os.link(temporary, destination)
            temporary.unlink()

        return {
            "source": str(source),
            "destination": str(destination),
            "size_bytes": destination.stat().st_size,
            "integrity": "ok",
        }
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
