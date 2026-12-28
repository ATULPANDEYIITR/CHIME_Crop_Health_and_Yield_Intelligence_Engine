import sqlite3
import tempfile
import unittest
from pathlib import Path

from chime.domain import FieldObservation, analyse_observation
from chime.operations import backup_database, integrity_check
from chime.storage import FieldStore
from tests.test_domain import VALID


class DatabaseOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = self.root / "source.sqlite3"
        self.store = FieldStore(self.database)
        observation = FieldObservation.from_payload(VALID)
        self.store.create(observation.to_dict(), analyse_observation(observation))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_online_backup_preserves_field_and_audit_data(self):
        destination = self.root / "backups" / "snapshot.sqlite3"
        result = backup_database(self.database, destination)
        self.assertEqual(result["integrity"], "ok")
        self.assertGreater(result["size_bytes"], 0)

        backup_store = FieldStore(destination)
        self.assertEqual(backup_store.summary()["field_count"], 1)
        self.assertEqual(backup_store.audit_page()["total"], 1)
        self.assertTrue(integrity_check(destination)["ok"])

    def test_backup_refuses_to_replace_existing_file_by_default(self):
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"preserve me")
        with self.assertRaises(FileExistsError):
            backup_database(self.database, destination)
        self.assertEqual(destination.read_bytes(), b"preserve me")

    def test_backup_can_replace_existing_file_only_with_explicit_flag(self):
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"old backup")
        backup_database(self.database, destination, overwrite=True)
        self.assertTrue(integrity_check(destination)["ok"])

    def test_backup_rejects_same_source_and_destination(self):
        with self.assertRaises(ValueError):
            backup_database(self.database, self.database)

    def test_integrity_check_reports_missing_database(self):
        with self.assertRaises(FileNotFoundError):
            integrity_check(self.root / "missing.sqlite3")

    def test_integrity_check_does_not_modify_source(self):
        before = self.database.stat().st_mtime_ns
        result = integrity_check(self.database)
        after = self.database.stat().st_mtime_ns
        self.assertTrue(result["ok"])
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
