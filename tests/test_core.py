import sqlite3
import tempfile
import unittest
from pathlib import Path

from file_manager.categories import categorize
from file_manager.database import SCHEMA
from file_manager.queries import duplicate_groups
from file_manager.scanner import scan


class CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def test_category_is_explainable(self) -> None:
        self.assertEqual(categorize(Path("notes.md")), ("documents", "extension:.md"))
        self.assertEqual(categorize(Path("unknown.zzz"))[0], "other")

    def test_scan_is_idempotent_and_removes_stale_rows(self) -> None:
        file = self.root / "hello.txt"
        file.write_text("hello")
        self.assertEqual(scan(self.db, self.root).indexed, 1)
        self.assertEqual(scan(self.db, self.root).indexed, 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        file.unlink()
        scan(self.db, self.root)
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 0)

    def test_exact_duplicates_ignore_hardlinks(self) -> None:
        first = self.root / "first.txt"
        second = self.root / "second.txt"
        first.write_text("same bytes")
        second.write_text("same bytes")
        scan(self.db, self.root)
        self.assertEqual(len(duplicate_groups(self.db)), 1)
        second.unlink()
        second.hardlink_to(first)
        scan(self.db, self.root)
        self.assertEqual(duplicate_groups(self.db), [])

    def test_symlinks_are_not_followed(self) -> None:
        target = self.root / "target.txt"
        target.write_text("content")
        (self.root / "alias.txt").symlink_to(target)
        result = scan(self.db, self.root)
        self.assertEqual(result.indexed, 1)
        self.assertEqual(result.skipped, 1)


if __name__ == "__main__":
    unittest.main()
