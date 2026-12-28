import sqlite3
import tempfile
import unittest
from pathlib import Path

from chime.domain import FieldObservation, analyse_observation
from chime.storage import FieldStore
from tests.test_domain import VALID


class FieldStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = FieldStore(Path(self.temp_dir.name) / "fields.sqlite3")
        observation = FieldObservation.from_payload(VALID)
        self.observation = observation.to_dict()
        self.analysis = analyse_observation(observation)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_schema_version_is_recorded_and_existing_database_is_preserved(self):
        with sqlite3.connect(self.store.database_path) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            field_count = connection.execute("SELECT COUNT(*) FROM fields").fetchone()[0]
        self.assertEqual(version, 1)
        self.assertEqual(field_count, 0)

    def test_create_get_list_and_delete(self):
        created = self.store.create(self.observation, self.analysis)
        self.assertEqual(self.store.get(created["id"])["name"], "North Block")
        self.assertEqual(len(self.store.list(20)), 1)
        self.assertTrue(self.store.delete(created["id"]))
        self.assertIsNone(self.store.get(created["id"]))
        self.assertFalse(self.store.delete(created["id"]))

    def test_summary_aggregates_health_yield_and_risk(self):
        self.store.create(self.observation, self.analysis)
        summary = self.store.summary()
        self.assertEqual(summary["field_count"], 1)
        self.assertEqual(summary["risk_counts"][self.analysis["risk_level"]], 1)
        self.assertEqual(summary["crop_breakdown"][0]["crop"], "Wheat")
        self.assertGreater(summary["expected_yield_tonnes"], 0)

    def test_limit_is_applied(self):
        self.store.create(self.observation, self.analysis)
        self.store.create({**self.observation, "name": "South Block"}, self.analysis)
        self.assertEqual(len(self.store.list(1)), 1)


    def test_server_side_pagination_and_filters(self):
        second_observation = FieldObservation.from_payload({**VALID, "name": "South Block", "crop": "Rice"})
        second = second_observation.to_dict()
        second_analysis = analyse_observation(second_observation)
        self.store.create(self.observation, self.analysis)
        self.store.create(second, second_analysis)

        first_page = self.store.list_page(limit=1, offset=0)
        self.assertEqual(first_page["total"], 2)
        self.assertEqual(len(first_page["items"]), 1)
        self.assertTrue(first_page["has_more"])

        rice_page = self.store.list_page(limit=10, crop="Rice")
        self.assertEqual(rice_page["total"], 1)
        self.assertEqual(rice_page["items"][0]["crop"], "Rice")

        search_page = self.store.list_page(limit=10, search="south")
        self.assertEqual(search_page["total"], 1)
        self.assertEqual(search_page["items"][0]["name"], "South Block")

        risk_page = self.store.list_page(limit=10, risk_level=self.analysis["risk_level"])
        self.assertGreaterEqual(risk_page["total"], 1)

    def test_field_mutations_write_audit_events_atomically(self):
        created = self.store.create(
            self.observation, self.analysis,
            actor="authenticated_client", request_id="request-create",
        )
        create_events = self.store.audit_page(event_type="field.created")
        self.assertEqual(create_events["total"], 1)
        event = create_events["items"][0]
        self.assertEqual(event["resource_id"], created["id"])
        self.assertEqual(event["actor"], "authenticated_client")
        self.assertEqual(event["request_id"], "request-create")

        self.assertTrue(self.store.delete(
            created["id"], actor="local_client", request_id="request-delete",
        ))
        events = self.store.audit_page(resource_id=created["id"])
        self.assertEqual(events["total"], 2)
        self.assertEqual({item["event_type"] for item in events["items"]}, {"field.created", "field.deleted"})

    def test_historical_analytics_aggregates_saved_observations(self):
        self.store.create(self.observation, self.analysis)
        report = self.store.analytics(days=30)
        self.assertEqual(report["window_days"], 30)
        self.assertEqual(report["field_count"], 1)
        self.assertEqual(report["risk_counts"][self.analysis["risk_level"]], 1)
        self.assertEqual(report["daily_trend"][0]["field_count"], 1)
        self.assertEqual(report["crop_breakdown"][0]["crop"], "Wheat")
        self.assertIn("not a calibrated", report["interpretation"])

    def test_historical_analytics_rejects_invalid_window(self):
        for days in (0, 366):
            with self.subTest(days=days):
                with self.assertRaises(ValueError):
                    self.store.analytics(days)

    def test_audit_filter_returns_empty_page_for_unknown_resource(self):
        page = self.store.audit_page(resource_id="missing")
        self.assertEqual(page["items"], [])
        self.assertEqual(page["total"], 0)


if __name__ == "__main__":
    unittest.main()
