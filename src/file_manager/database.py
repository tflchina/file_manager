import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS roots (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, scanned_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY,
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    relative_path TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
    device INTEGER NOT NULL, inode INTEGER NOT NULL, extension TEXT NOT NULL,
    mime_type TEXT, category TEXT NOT NULL, category_reason TEXT NOT NULL,
    sha256 TEXT NOT NULL, scanned_at TEXT NOT NULL,
    UNIQUE(root_id, relative_path)
);
CREATE INDEX IF NOT EXISTS files_hash_idx ON files(sha256, size);
CREATE INDEX IF NOT EXISTS files_category_idx ON files(category);
"""


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection
