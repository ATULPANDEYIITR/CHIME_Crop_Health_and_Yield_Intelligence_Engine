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


if __name__ == "__main__":
    unittest.main()
