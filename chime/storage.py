"""SQLite persistence for field observations."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from collections.abc import Iterator


SCHEMA_VERSION = 1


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
            current_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if current_version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {current_version} is newer than supported version {SCHEMA_VERSION}."
                )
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
            connection.execute("CREATE INDEX IF NOT EXISTS idx_fields_risk_updated ON fields(risk_level, updated_at DESC)")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL CHECK (event_type IN ('field.created', 'field.deleted')),
                    resource_type TEXT NOT NULL CHECK (resource_type = 'field'),
                    resource_id TEXT NOT NULL,
                    actor TEXT NOT NULL CHECK (actor IN ('authenticated_client', 'local_client', 'system')),
                    request_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_audit_occurred ON audit_events(occurred_at DESC, event_id DESC)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_audit_resource ON audit_events(resource_id, occurred_at DESC)")
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def readiness(self) -> dict[str, int | str]:
        """Confirm that SQLite accepts a query and report the active schema version."""
        with self._connection() as connection:
            connection.execute("SELECT 1").fetchone()
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        return {"database": "ok", "schema_version": version}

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

    @staticmethod
    def _write_audit_event(
        connection: sqlite3.Connection,
        event_type: str,
        resource_id: str,
        actor: str,
        request_id: str | None,
        occurred_at: str,
    ) -> None:
        safe_actor = actor if actor in {"authenticated_client", "local_client", "system"} else "system"
        connection.execute(
            """INSERT INTO audit_events
               (event_id, event_type, resource_type, resource_id, actor, request_id, occurred_at)
               VALUES (?, ?, 'field', ?, ?, ?, ?)""",
            (str(uuid4()), event_type, resource_id, safe_actor, request_id or str(uuid4()), occurred_at),
        )

    def create(
        self,
        observation: dict[str, Any],
        analysis: dict[str, Any],
        *,
        actor: str = "system",
        request_id: str | None = None,
    ) -> dict[str, Any]:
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
            self._write_audit_event(connection, "field.created", identifier, actor, request_id, now)
        return self.get(identifier)  # type: ignore[return-value]

    def get(self, identifier: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM fields WHERE id = ?", (identifier,)).fetchone()
        return self._decode(row) if row else None

    def list_page(
        self,
        limit: int = 100,
        offset: int = 0,
        *,
        crop: str | None = None,
        risk_level: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if crop:
            clauses.append("crop = ?")
            parameters.append(crop)
        if risk_level:
            clauses.append("risk_level = ?")
            parameters.append(risk_level)
        if search:
            escaped = search.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
            pattern = f"%{escaped}%"
            clauses.append("(LOWER(name) LIKE ? ESCAPE '!' OR LOWER(location) LIKE ? ESCAPE '!')")
            parameters.extend((pattern, pattern))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connection() as connection:
            total = int(connection.execute(f"SELECT COUNT(*) FROM fields{where}", parameters).fetchone()[0])
            rows = connection.execute(
                f"SELECT * FROM fields{where} ORDER BY updated_at DESC, id ASC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
        items = [self._decode(row) for row in rows]
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.list_page(limit=limit)["items"]

    def delete(
        self,
        identifier: str,
        *,
        actor: str = "system",
        request_id: str | None = None,
    ) -> bool:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM fields WHERE id = ?", (identifier,))
            if cursor.rowcount:
                self._write_audit_event(connection, "field.deleted", identifier, actor, request_id, utc_now())
            return cursor.rowcount > 0

    def audit_page(
        self,
        limit: int = 100,
        offset: int = 0,
        *,
        event_type: str | None = None,
        resource_id: str | None = None,
    ) -> dict[str, Any]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if event_type:
            clauses.append("event_type = ?")
            parameters.append(event_type)
        if resource_id:
            clauses.append("resource_id = ?")
            parameters.append(resource_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connection() as connection:
            total = int(connection.execute(f"SELECT COUNT(*) FROM audit_events{where}", parameters).fetchone()[0])
            rows = connection.execute(
                f"""SELECT event_id, event_type, resource_type, resource_id, actor, request_id, occurred_at
                    FROM audit_events{where}
                    ORDER BY occurred_at DESC, event_id DESC LIMIT ? OFFSET ?""",
                (*parameters, limit, offset),
            ).fetchall()
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(rows) < total,
        }

    def analytics(self, days: int = 30) -> dict[str, Any]:
        if not 1 <= days <= 365:
            raise ValueError("days must be between 1 and 365")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds").replace("+00:00", "Z")
        with self._connection() as connection:
            totals = connection.execute(
                """SELECT COUNT(*) AS field_count,
                          COALESCE(AVG(health_score), 0) AS average_health,
                          COALESCE(SUM(json_extract(analysis_json, '$.estimated_total_yield_tonnes')), 0) AS expected_yield
                   FROM fields WHERE created_at >= ?""", (cutoff,),
            ).fetchone()
            risks = connection.execute(
                "SELECT risk_level, COUNT(*) AS count FROM fields WHERE created_at >= ? GROUP BY risk_level", (cutoff,),
            ).fetchall()
            daily = connection.execute(
                """SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS field_count,
                          AVG(health_score) AS average_health,
                          COALESCE(SUM(json_extract(analysis_json, '$.estimated_total_yield_tonnes')), 0) AS expected_yield
                   FROM fields WHERE created_at >= ?
                   GROUP BY substr(created_at, 1, 10) ORDER BY day ASC""", (cutoff,),
            ).fetchall()
            crops = connection.execute(
                """SELECT crop, COUNT(*) AS field_count, AVG(health_score) AS average_health,
                          COALESCE(SUM(json_extract(analysis_json, '$.estimated_total_yield_tonnes')), 0) AS expected_yield
                   FROM fields WHERE created_at >= ? GROUP BY crop ORDER BY field_count DESC, crop ASC""", (cutoff,),
            ).fetchall()
            stressors = connection.execute(
                """SELECT json_extract(signal.value, '$.key') AS signal_key,
                          json_extract(signal.value, '$.label') AS label, COUNT(*) AS occurrences
                   FROM fields, json_each(fields.analysis_json, '$.stress_indicators') AS signal
                   WHERE fields.created_at >= ?
                   GROUP BY signal_key, label ORDER BY occurrences DESC, label ASC LIMIT 10""", (cutoff,),
            ).fetchall()
        risk_counts = {"stable": 0, "watch": 0, "elevated": 0}
        risk_counts.update({item["risk_level"]: int(item["count"]) for item in risks})
        return {
            "window_days": days, "from": cutoff, "generated_at": utc_now(),
            "field_count": int(totals["field_count"]),
            "average_health": round(float(totals["average_health"]), 1),
            "expected_yield_tonnes": round(float(totals["expected_yield"]), 2),
            "risk_counts": risk_counts,
            "daily_trend": [
                {"date": item["day"], "field_count": int(item["field_count"]),
                 "average_health": round(float(item["average_health"]), 1),
                 "expected_yield_tonnes": round(float(item["expected_yield"]), 2)}
                for item in daily
            ],
            "crop_breakdown": [
                {"crop": item["crop"], "field_count": int(item["field_count"]),
                 "average_health": round(float(item["average_health"]), 1),
                 "expected_yield_tonnes": round(float(item["expected_yield"]), 2)}
                for item in crops
            ],
            "top_stressors": [
                {"key": item["signal_key"], "label": item["label"], "occurrences": int(item["occurrences"])}
                for item in stressors
            ],
            "interpretation": "Historical aggregates of saved operator observations; not a calibrated crop forecast.",
        }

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
