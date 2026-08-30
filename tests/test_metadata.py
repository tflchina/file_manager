import sqlite3
import tempfile
import unittest
from pathlib import Path

from file_manager.database import SCHEMA
from file_manager.metadata import (
    add_tag, delete_saved_search, file_details, list_tags, remove_tag, run_saved_search,
    save_search, tags_for_file,
)
from file_manager.queries import files, search_files
from file_manager.scanner import scan


class MetadataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "project-notes.md"
        self.path.write_text("lighthouse project priorities")
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        scan(self.db, self.root)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def test_tag_round_trip_is_idempotent_and_case_insensitive(self) -> None:
        self.assertTrue(add_tag(self.db, self.path, " Important "))
        self.assertFalse(add_tag(self.db, self.path, "important"))
        self.assertEqual(tags_for_file(self.db, self.path), ["Important"])
        self.assertEqual(list_tags(self.db)[0]["file_count"], 1)
        self.assertTrue(remove_tag(self.db, self.path, "IMPORTANT"))
        self.assertFalse(remove_tag(self.db, self.path, "important"))

    def test_tags_survive_rename_and_filter_files_and_search(self) -> None:
        add_tag(self.db, self.path, "work")
        renamed = self.path.with_name("renamed.md")
        self.path.rename(renamed)
        scan(self.db, self.root)
        self.assertEqual(tags_for_file(self.db, renamed), ["work"])
        self.assertEqual(len(files(self.db, tag="WORK")), 1)
        self.assertEqual(len(search_files(self.db, "lighthouse", tag="work")), 1)
        self.assertEqual(search_files(self.db, "lighthouse", tag="personal"), [])

    def test_saved_search_reflects_current_catalog(self) -> None:
        add_tag(self.db, self.path, "work")
        save_search(self.db, "Priorities", "priorities", tag="work")
        self.assertEqual(len(run_saved_search(self.db, "priorities")), 1)
        self.path.write_text("completed items")
        scan(self.db, self.root)
        self.assertEqual(run_saved_search(self.db, "PRIORITIES"), [])
        self.assertTrue(delete_saved_search(self.db, "priorities"))
        with self.assertRaises(ValueError):
            run_saved_search(self.db, "priorities")

    def test_metadata_validation(self) -> None:
        with self.assertRaises(ValueError):
            add_tag(self.db, self.path, "   ")
        with self.assertRaises(ValueError):
            save_search(self.db, "empty", " ")
        save_search(self.db, "unique", "project")
        with self.assertRaises(ValueError):
            save_search(self.db, "UNIQUE", "project")

    def test_file_details_include_provider_uri_extraction_and_tags(self) -> None:
        add_tag(self.db, self.path, "work")
        details = file_details(self.db, self.path)
        self.assertEqual(details["provider"], "filesystem")
        self.assertEqual(details["text_status"], "extracted")
        self.assertEqual(details["tags"], ["work"])
        self.assertTrue(str(details["open_uri"]).startswith("file://"))


if __name__ == "__main__":
    unittest.main()
