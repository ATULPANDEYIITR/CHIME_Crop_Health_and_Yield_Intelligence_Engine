"""SQLite persistence for field observations."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4
from datetime import datetime, timezone
from contextlib import contextmanager
from collections.abc import Iterator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class FieldStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._initialize()
        if self.database_path != ":memory:" and os.name == "posix":
            os.chmod(Path(self.database_path).expanduser().resolve(), 0o600)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS fields (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    location TEXT NOT NULL,
                    crop TEXT NOT NULL,
                    area_ha REAL NOT NULL CHECK (area_ha > 0),
                    observation_json TEXT NOT NULL,
                    analysis_json TEXT NOT NULL,
                    health_score REAL NOT NULL CHECK (health_score >= 0 AND health_score <= 100),
                    risk_level TEXT NOT NULL CHECK (risk_level IN ('stable', 'watch', 'elevated')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_fields_updated ON fields(updated_at DESC)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_fields_crop ON fields(crop)")

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "location": row["location"],
            "crop": row["crop"],
            "area_ha": row["area_ha"],
            "observation": json.loads(row["observation_json"]),
            "analysis": json.loads(row["analysis_json"]),
            "health_score": row["health_score"],
            "risk_level": row["risk_level"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create(self, observation: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
        identifier = str(uuid4())
        now = utc_now()
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO fields
                   (id, name, location, crop, area_ha, observation_json, analysis_json,
                    health_score, risk_level, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    identifier, observation["name"], observation["location"], observation["crop"],
                    observation["area_ha"], json.dumps(observation, allow_nan=False, separators=(",", ":")),
                    json.dumps(analysis, allow_nan=False, separators=(",", ":")), analysis["health_score"],
                    analysis["risk_level"], now, now,
                ),
            )
        return self.get(identifier)  # type: ignore[return-value]

    def get(self, identifier: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM fields WHERE id = ?", (identifier,)).fetchone()
        return self._decode(row) if row else None

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM fields ORDER BY updated_at DESC, id ASC LIMIT ?", (limit,)).fetchall()
        return [self._decode(row) for row in rows]

    def delete(self, identifier: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM fields WHERE id = ?", (identifier,))
            return cursor.rowcount > 0

    def summary(self) -> dict[str, Any]:
        with self._connection() as connection:
            row = connection.execute("""
                SELECT COUNT(*) AS field_count,
                       COALESCE(AVG(health_score), 0) AS average_health,
                       COALESCE(SUM(json_extract(analysis_json, '$.estimated_total_yield_tonnes')), 0) AS expected_yield
                FROM fields
            """).fetchone()
            risks = connection.execute("SELECT risk_level, COUNT(*) AS count FROM fields GROUP BY risk_level").fetchall()
            crops = connection.execute("""
                SELECT crop, COUNT(*) AS field_count,
                       COALESCE(AVG(health_score), 0) AS average_health,
                       COALESCE(SUM(json_extract(analysis_json, '$.estimated_total_yield_tonnes')), 0) AS expected_yield
                FROM fields GROUP BY crop ORDER BY field_count DESC, crop ASC
            """).fetchall()
        risk_counts = {"stable": 0, "watch": 0, "elevated": 0}
        risk_counts.update({item["risk_level"]: item["count"] for item in risks})
        return {
            "field_count": row["field_count"],
            "average_health": round(row["average_health"], 1),
            "expected_yield_tonnes": round(row["expected_yield"], 2),
            "risk_counts": risk_counts,
            "crop_breakdown": [
                {"crop": item["crop"], "field_count": item["field_count"],
                 "average_health": round(item["average_health"], 1),
                 "expected_yield_tonnes": round(item["expected_yield"], 2)}
                for item in crops
            ],
        }
