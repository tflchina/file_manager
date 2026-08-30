import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from file_manager.categories import categorize
from file_manager.database import SCHEMA, connect
from file_manager.queries import duplicate_groups, search_files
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
        with patch("file_manager.scanner._hash_stable_file") as hasher:
            result = scan(self.db, self.root)
        hasher.assert_not_called()
        self.assertEqual(result.unchanged, 1)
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

    def test_search_tracks_add_edit_and_delete(self) -> None:
        file = self.root / "meeting.md"
        file.write_text("Project lighthouse planning")
        scan(self.db, self.root)
        self.assertEqual(len(search_files(self.db, "lighthouse")), 1)
        self.assertEqual(len(search_files(self.db, "meeting")), 1)  # path search

        file.write_text("Project harbor planning")
        scan(self.db, self.root)
        self.assertEqual(search_files(self.db, "lighthouse"), [])
        self.assertEqual(len(search_files(self.db, "harbor")), 1)

        file.unlink()
        scan(self.db, self.root)
        self.assertEqual(search_files(self.db, "harbor"), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM file_fts").fetchone()[0], 0)

    def test_transient_hash_error_retains_last_good_record(self) -> None:
        file = self.root / "notes.txt"
        file.write_text("durable knowledge")
        scan(self.db, self.root)
        file.write_text("changed knowledge")
        with patch("file_manager.scanner._hash_stable_file", side_effect=OSError("busy")):
            result = scan(self.db, self.root)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        self.assertEqual(len(search_files(self.db, "durable")), 1)

    def test_binary_text_is_not_content_indexed_but_path_is_searchable(self) -> None:
        (self.root / "binary-notes.txt").write_bytes(b"secret\x00bytes")
        scan(self.db, self.root)
        self.assertEqual(search_files(self.db, "secret"), [])
        self.assertEqual(len(search_files(self.db, "binary")), 1)

    def test_search_validates_query_and_limit(self) -> None:
        with self.assertRaises(ValueError):
            search_files(self.db, "   ")
        with self.assertRaises(ValueError):
            search_files(self.db, "term", limit=0)

    def test_docx_text_is_extracted_and_invalid_documents_are_safe(self) -> None:
        document = self.root / "report.docx"
        xml = b'''<?xml version="1.0" encoding="UTF-8"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>Quarterly lighthouse report</w:t></w:r></w:p></w:body>
        </w:document>'''
        with zipfile.ZipFile(document, "w") as archive:
            archive.writestr("word/document.xml", xml)
        invalid = self.root / "broken.docx"
        invalid.write_text("not a zip file")
        result = scan(self.db, self.root)
        self.assertEqual(result.errors, ())
        self.assertEqual(len(search_files(self.db, "quarterly")), 1)
        status = self.db.execute(
            """SELECT status FROM text_content JOIN files ON files.id=text_content.file_id
               WHERE files.relative_path='broken.docx'"""
        ).fetchone()[0]
        self.assertEqual(status, "invalid_document")

    def test_png_dimensions_are_cataloged(self) -> None:
        png = self.root / "image.png"
        png.write_bytes(
            b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" +
            (640).to_bytes(4, "big") + (480).to_bytes(4, "big")
        )
        scan(self.db, self.root)
        image = self.db.execute("SELECT format, width, height FROM image_metadata").fetchone()
        self.assertEqual(tuple(image), ("png", 640, 480))

    def test_exclusions_are_persisted_and_remove_previously_indexed_files(self) -> None:
        (self.root / "keep.txt").write_text("keep")
        private = self.root / "private"
        private.mkdir()
        (private / "secret.txt").write_text("secret")
        scan(self.db, self.root)
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 2)

        scan(self.db, self.root, exclusions=("private",))
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        scan(self.db, self.root)  # omitted policy reuses the persisted exclusion
        self.assertEqual(self.db.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        self.assertEqual(
            self.db.execute("SELECT pattern FROM root_exclusions").fetchone()[0], "private"
        )

    def test_provider_identity_preserves_row_across_rename(self) -> None:
        original = self.root / "old-name.txt"
        original.write_text("rename-safe metadata")
        scan(self.db, self.root, provider_type="smb")
        before = self.db.execute(
            "SELECT id, provider_item_id FROM files"
        ).fetchone()

        renamed = original.with_name("new-name.txt")
        original.rename(renamed)
        result = scan(self.db, self.root, provider_type="smb")
        after = self.db.execute(
            "SELECT id, provider_item_id, relative_path, open_uri FROM files"
        ).fetchone()
        self.assertEqual(result.indexed, 1)
        self.assertEqual((after["id"], after["provider_item_id"]),
                         (before["id"], before["provider_item_id"]))
        self.assertEqual(after["relative_path"], "new-name.txt")
        self.assertTrue(after["open_uri"].endswith("new-name.txt"))
        self.assertEqual(len(search_files(self.db, "new")), 1)
        root = self.db.execute("SELECT provider_type, provider_key FROM roots").fetchone()
        self.assertEqual(root["provider_type"], "smb")
        self.assertEqual(root["provider_key"], str(self.root.resolve()))


class MigrationTests(unittest.TestCase):
    def test_phase_one_catalog_is_migrated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory, "catalog.db")
            legacy = sqlite3.connect(database_path)
            legacy.executescript("""
                CREATE TABLE roots (
                    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, scanned_at TEXT NOT NULL
                );
                CREATE TABLE files (
                    id INTEGER PRIMARY KEY,
                    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
                    relative_path TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
                    device INTEGER NOT NULL, inode INTEGER NOT NULL, extension TEXT NOT NULL,
                    mime_type TEXT, category TEXT NOT NULL, category_reason TEXT NOT NULL,
                    sha256 TEXT NOT NULL, scanned_at TEXT NOT NULL,
                    UNIQUE(root_id, relative_path)
                );
            """)
            legacy.close()

            migrated = connect(database_path)
            try:
                columns = {row["name"] for row in migrated.execute("PRAGMA table_info(files)")}
                self.assertIn("ctime_ns", columns)
                self.assertEqual(migrated.execute("PRAGMA user_version").fetchone()[0], 6)
                self.assertIsNotNone(migrated.execute(
                    "SELECT name FROM sqlite_master WHERE name='file_fts'"
                ).fetchone())
                root_columns = {
                    row["name"] for row in migrated.execute("PRAGMA table_info(roots)")
                }
                self.assertIn("provider_type", root_columns)
                self.assertIn("provider_key", root_columns)
            finally:
                migrated.close()


if __name__ == "__main__":
    unittest.main()
