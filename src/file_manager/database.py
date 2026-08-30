import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS roots (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, scanned_at TEXT NOT NULL,
    provider_type TEXT NOT NULL DEFAULT 'filesystem', provider_key TEXT
);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY,
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    relative_path TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
    ctime_ns INTEGER NOT NULL DEFAULT 0,
    device INTEGER NOT NULL, inode INTEGER NOT NULL, extension TEXT NOT NULL,
    mime_type TEXT, category TEXT NOT NULL, category_reason TEXT NOT NULL,
    sha256 TEXT NOT NULL, scanned_at TEXT NOT NULL,
    provider_item_id TEXT, open_uri TEXT,
    UNIQUE(root_id, relative_path)
);
CREATE INDEX IF NOT EXISTS files_hash_idx ON files(sha256, size);
CREATE INDEX IF NOT EXISTS files_category_idx ON files(category);
CREATE TABLE IF NOT EXISTS text_content (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    status TEXT NOT NULL, content TEXT NOT NULL, error TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS file_fts USING fts5(
    file_id UNINDEXED, relative_path, content, tokenize='unicode61'
);
CREATE TABLE IF NOT EXISTS root_exclusions (
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    pattern TEXT NOT NULL, position INTEGER NOT NULL,
    PRIMARY KEY(root_id, pattern)
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    dedupe_key TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued', 'running', 'succeeded', 'failed')),
    priority INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    available_at TEXT NOT NULL,
    lease_owner TEXT,
    leased_until TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS jobs_claim_idx
    ON jobs(state, available_at, priority DESC, id);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_active_dedupe_idx
    ON jobs(dedupe_key) WHERE state IN ('queued', 'running');
CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS file_tags (
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY(file_id, tag_id)
);
CREATE INDEX IF NOT EXISTS file_tags_tag_idx ON file_tags(tag_id, file_id);
CREATE TABLE IF NOT EXISTS saved_searches (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    query TEXT NOT NULL,
    category TEXT,
    tag TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS image_metadata (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    format TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    error TEXT
);
"""


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    # Compatibility migration for catalogs created by the Phase 1 schema.
    connection.executescript(SCHEMA)
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(files)")}
    if "ctime_ns" not in columns:
        connection.execute("ALTER TABLE files ADD COLUMN ctime_ns INTEGER NOT NULL DEFAULT 0")
    root_columns = {row["name"] for row in connection.execute("PRAGMA table_info(roots)")}
    if "provider_type" not in root_columns:
        connection.execute("ALTER TABLE roots ADD COLUMN provider_type TEXT NOT NULL DEFAULT 'filesystem'")
    if "provider_key" not in root_columns:
        connection.execute("ALTER TABLE roots ADD COLUMN provider_key TEXT")
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(files)")}
    if "provider_item_id" not in columns:
        connection.execute("ALTER TABLE files ADD COLUMN provider_item_id TEXT")
    if "open_uri" not in columns:
        connection.execute("ALTER TABLE files ADD COLUMN open_uri TEXT")
    connection.execute("UPDATE roots SET provider_key=path WHERE provider_key IS NULL")
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS roots_provider_idx ON roots(provider_type, provider_key)"
    )
    connection.execute(
        """CREATE UNIQUE INDEX IF NOT EXISTS files_provider_item_idx
           ON files(root_id, provider_item_id) WHERE provider_item_id IS NOT NULL"""
    )
    connection.execute(
        """CREATE UNIQUE INDEX IF NOT EXISTS jobs_active_dedupe_idx
           ON jobs(dedupe_key) WHERE state IN ('queued', 'running')"""
    )
    connection.execute("PRAGMA user_version = 6")
    connection.commit()
    return connection
