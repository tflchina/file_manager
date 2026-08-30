import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from file_manager.database import SCHEMA
from file_manager.jobs import claim_job, enqueue_scan, list_jobs, run_one


class JobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def test_active_scan_jobs_are_deduplicated(self) -> None:
        first = enqueue_scan(self.db, self.root)
        second = enqueue_scan(self.db, self.root)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(list_jobs(self.db)), 1)

    def test_scan_job_indexes_files_and_can_be_requeued_after_success(self) -> None:
        (self.root / "notes.txt").write_text("queued indexing")
        first = enqueue_scan(self.db, self.root)
        completed = run_one(self.db, "test-worker", retry_delay_seconds=0)
        self.assertEqual(completed["id"], first["id"])
        self.assertEqual(completed["state"], "succeeded")
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        second = enqueue_scan(self.db, self.root)
        self.assertNotEqual(second["id"], first["id"])

    def test_failed_job_stops_after_max_attempts(self) -> None:
        job = enqueue_scan(self.db, self.root, max_attempts=1)
        self.root.rmdir()
        failed = run_one(self.db, "test-worker", retry_delay_seconds=0)
        self.assertEqual(failed["id"], job["id"])
        self.assertEqual(failed["state"], "failed")
        self.assertIn("No such file", failed["last_error"])

    def test_expired_lease_is_reclaimed_but_active_lease_is_not(self) -> None:
        enqueue_scan(self.db, self.root)
        now = datetime.now(UTC)
        claimed = claim_job(self.db, "worker-one", now=now, lease_seconds=60)
        self.assertIsNotNone(claimed)
        self.assertIsNone(claim_job(self.db, "worker-two", now=now + timedelta(seconds=30)))
        reclaimed = claim_job(self.db, "worker-two", now=now + timedelta(seconds=61))
        self.assertEqual(reclaimed["id"], claimed["id"])
        self.assertEqual(reclaimed["attempts"], 2)

    def test_job_validation(self) -> None:
        with self.assertRaises(ValueError):
            enqueue_scan(self.db, self.root, max_attempts=0)
        with self.assertRaises(ValueError):
            list_jobs(self.db, "unknown")


if __name__ == "__main__":
    unittest.main()
