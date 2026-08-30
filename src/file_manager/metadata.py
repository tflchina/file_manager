import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from .queries import search_files


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _validate_name(value: str, label: str, max_length: int = 64) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label} cannot be empty")
    if len(normalized) > max_length:
        raise ValueError(f"{label} cannot exceed {max_length} characters")
    if any(ord(character) < 32 for character in normalized):
        raise ValueError(f"{label} cannot contain control characters")
    return normalized


def resolve_file(connection: sqlite3.Connection, path: Path) -> sqlite3.Row:
    requested = path.expanduser().resolve(strict=False)
    matches = [row for row in connection.execute(
        """SELECT roots.path AS root_path, files.* FROM files
           JOIN roots ON roots.id=files.root_id"""
    ) if Path(row["root_path"], row["relative_path"]).resolve(strict=False) == requested]
    if not matches:
        raise ValueError(f"file is not indexed: {requested}")
    if len(matches) > 1:
        raise ValueError(f"file path is ambiguous: {requested}")
    return matches[0]


def add_tag(connection: sqlite3.Connection, path: Path, tag: str) -> bool:
    name = _validate_name(tag, "tag")
    file = resolve_file(connection, path)
    now = _now()
    with connection:
        connection.execute(
            "INSERT INTO tags(name, created_at) VALUES(?, ?) ON CONFLICT(name) DO NOTHING",
            (name, now),
        )
        tag_id = connection.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()[0]
        cursor = connection.execute(
            "INSERT OR IGNORE INTO file_tags(file_id, tag_id, created_at) VALUES(?, ?, ?)",
            (file["id"], tag_id, now),
        )
    return cursor.rowcount > 0


def remove_tag(connection: sqlite3.Connection, path: Path, tag: str) -> bool:
    name = _validate_name(tag, "tag")
    file = resolve_file(connection, path)
    with connection:
        cursor = connection.execute(
            """DELETE FROM file_tags WHERE file_id=? AND tag_id=(
                   SELECT id FROM tags WHERE name=?
               )""",
            (file["id"], name),
        )
    return cursor.rowcount > 0


def tags_for_file(connection: sqlite3.Connection, path: Path) -> list[str]:
    file = resolve_file(connection, path)
    return [row[0] for row in connection.execute(
        """SELECT tags.name FROM tags JOIN file_tags ON file_tags.tag_id=tags.id
           WHERE file_tags.file_id=? ORDER BY tags.name COLLATE NOCASE""", (file["id"],)
    )]


def list_tags(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        """SELECT tags.name, count(file_tags.file_id) AS file_count FROM tags
           LEFT JOIN file_tags ON file_tags.tag_id=tags.id
           GROUP BY tags.id ORDER BY tags.name COLLATE NOCASE"""
    ).fetchall()


def file_details(connection: sqlite3.Connection, path: Path) -> dict[str, object]:
    file = resolve_file(connection, path)
    extraction = connection.execute(
        "SELECT status, error FROM text_content WHERE file_id=?", (file["id"],)
    ).fetchone()
    image = connection.execute(
        "SELECT format, width, height FROM image_metadata WHERE file_id=?", (file["id"],)
    ).fetchone()
    return {
        "id": file["id"],
        "path": str(Path(file["root_path"], file["relative_path"])),
        "provider": connection.execute(
            "SELECT provider_type FROM roots WHERE id=?", (file["root_id"],)
        ).fetchone()[0],
        "provider_item_id": file["provider_item_id"],
        "open_uri": file["open_uri"],
        "size": file["size"],
        "mime_type": file["mime_type"],
        "category": file["category"],
        "category_reason": file["category_reason"],
        "sha256": file["sha256"],
        "text_status": extraction["status"] if extraction else None,
        "text_error": extraction["error"] if extraction else None,
        "image": dict(image) if image else None,
        "tags": tags_for_file(connection, path),
    }


def save_search(
    connection: sqlite3.Connection, name: str, query: str,
    category: str | None = None, tag: str | None = None,
) -> sqlite3.Row:
    normalized_name = _validate_name(name, "saved search name")
    if not query.strip():
        raise ValueError("search query cannot be empty")
    normalized_tag = _validate_name(tag, "tag") if tag is not None else None
    now = _now()
    try:
        with connection:
            cursor = connection.execute(
                """INSERT INTO saved_searches(name, query, category, tag, created_at, updated_at)
                   VALUES(?, ?, ?, ?, ?, ?)""",
                (normalized_name, query.strip(), category, normalized_tag, now, now),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"saved search already exists: {normalized_name}") from error
    return connection.execute("SELECT * FROM saved_searches WHERE id=?", (cursor.lastrowid,)).fetchone()


def list_saved_searches(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT * FROM saved_searches ORDER BY name COLLATE NOCASE"
    ).fetchall()


def run_saved_search(
    connection: sqlite3.Connection, name: str, limit: int = 50
) -> list[sqlite3.Row]:
    row = connection.execute("SELECT * FROM saved_searches WHERE name=?", (name.strip(),)).fetchone()
    if row is None:
        raise ValueError(f"saved search not found: {name.strip()}")
    return search_files(connection, row["query"], row["category"], limit, tag=row["tag"])


def delete_saved_search(connection: sqlite3.Connection, name: str) -> bool:
    with connection:
        cursor = connection.execute("DELETE FROM saved_searches WHERE name=?", (name.strip(),))
    return cursor.rowcount > 0
