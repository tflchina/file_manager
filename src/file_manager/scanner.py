import hashlib
import mimetypes
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .categories import categorize
from .extractors import TextExtraction, extract_text


@dataclass(frozen=True)
class ScanResult:
    indexed: int
    unchanged: int
    skipped: int
    errors: tuple[str, ...]


def _hash_stable_file(path: Path) -> tuple[str, os.stat_result]:
    before = path.stat(follow_symlinks=False)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat(follow_symlinks=False)
    expected = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
    observed = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
    if expected != observed:
        raise RuntimeError("file changed while hashing")
    return digest.hexdigest(), after


def _sync_text_index(
    connection: sqlite3.Connection, file_id: int, relative: str, extraction: TextExtraction
) -> None:
    connection.execute(
        """INSERT INTO text_content(file_id, status, content, error) VALUES(?, ?, ?, ?)
           ON CONFLICT(file_id) DO UPDATE SET status=excluded.status,
           content=excluded.content, error=excluded.error""",
        (file_id, extraction.status, extraction.content, extraction.error),
    )
    connection.execute("DELETE FROM file_fts WHERE file_id=?", (file_id,))
    connection.execute(
        "INSERT INTO file_fts(file_id, relative_path, content) VALUES(?, ?, ?)",
        (file_id, relative, extraction.content),
    )


def scan(connection: sqlite3.Connection, root: Path) -> ScanResult:
    root = root.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"scan root is not a directory: {root}")
    now = datetime.now(UTC).isoformat()
    scan_token = f"{now}:{uuid.uuid4().hex}"
    with connection:
        connection.execute(
            "INSERT INTO roots(path, scanned_at) VALUES(?, ?) "
            "ON CONFLICT(path) DO UPDATE SET scanned_at=excluded.scanned_at", (str(root), now)
        )
        root_id = connection.execute("SELECT id FROM roots WHERE path=?", (str(root),)).fetchone()[0]

    indexed = unchanged = skipped = 0
    errors: list[str] = []
    traversal_complete = True
    database_files = {
        Path(row[2]).resolve() for row in connection.execute("PRAGMA database_list") if row[2]
    }
    database_files |= {
        Path(f"{database}{suffix}")
        for database in database_files
        for suffix in ("-wal", "-shm", "-journal")
    }

    def walk_error(error: OSError) -> None:
        nonlocal traversal_complete
        traversal_complete = False
        errors.append(f"directory: {error}")

    for directory, dirnames, filenames in os.walk(root, followlinks=False, onerror=walk_error):
        dirnames[:] = sorted(name for name in dirnames if not Path(directory, name).is_symlink())
        for filename in sorted(filenames):
            path = Path(directory, filename)
            relative = str(path.relative_to(root))
            if path.is_symlink() or not path.is_file() or path.resolve() in database_files:
                skipped += 1
                continue
            try:
                initial = path.stat(follow_symlinks=False)
                existing = connection.execute(
                    "SELECT * FROM files WHERE root_id=? AND relative_path=?", (root_id, relative)
                ).fetchone()
                fingerprint = (initial.st_dev, initial.st_ino, initial.st_size,
                               initial.st_mtime_ns, initial.st_ctime_ns)
                if existing and fingerprint == (
                    existing["device"], existing["inode"], existing["size"],
                    existing["mtime_ns"], existing["ctime_ns"],
                ) and connection.execute(
                    "SELECT 1 FROM text_content WHERE file_id=?", (existing["id"],)
                ).fetchone():
                    with connection:
                        connection.execute(
                            "UPDATE files SET scanned_at=? WHERE id=?", (scan_token, existing["id"])
                        )
                    unchanged += 1
                    continue
                digest, stat = _hash_stable_file(path)
                extraction = extract_text(path, stat.st_size)
                after_extraction = path.stat(follow_symlinks=False)
                if (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns) != (
                    after_extraction.st_dev, after_extraction.st_ino, after_extraction.st_size,
                    after_extraction.st_mtime_ns, after_extraction.st_ctime_ns,
                ):
                    raise RuntimeError("file changed while extracting text")
                category, reason = categorize(path)
                with connection:
                    connection.execute(
                        """INSERT INTO files(
                            root_id, relative_path, size, mtime_ns, ctime_ns, device, inode,
                            extension, mime_type, category, category_reason, sha256, scanned_at
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(root_id, relative_path) DO UPDATE SET
                            size=excluded.size, mtime_ns=excluded.mtime_ns,
                            ctime_ns=excluded.ctime_ns,
                            device=excluded.device, inode=excluded.inode,
                            extension=excluded.extension, mime_type=excluded.mime_type,
                            category=excluded.category, category_reason=excluded.category_reason,
                            sha256=excluded.sha256, scanned_at=excluded.scanned_at""",
                        (root_id, relative, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
                         stat.st_dev, stat.st_ino, path.suffix.lower(),
                         mimetypes.guess_type(path.name)[0], category, reason, digest, scan_token),
                    )
                    file_id = connection.execute(
                        "SELECT id FROM files WHERE root_id=? AND relative_path=?", (root_id, relative)
                    ).fetchone()[0]
                    _sync_text_index(connection, file_id, relative, extraction)
                indexed += 1
            except (OSError, RuntimeError) as error:
                errors.append(f"{relative}: {error}")
                with connection:
                    connection.execute(
                        "UPDATE files SET scanned_at=? WHERE root_id=? AND relative_path=?",
                        (scan_token, root_id, relative),
                    )
    with connection:
        if traversal_complete:
            stale_ids = [row[0] for row in connection.execute(
                "SELECT id FROM files WHERE root_id=? AND scanned_at<>?", (root_id, scan_token)
            )]
            for file_id in stale_ids:
                connection.execute("DELETE FROM file_fts WHERE file_id=?", (file_id,))
            connection.execute(
                "DELETE FROM files WHERE root_id=? AND scanned_at<>?", (root_id, scan_token)
            )
    return ScanResult(indexed, unchanged, skipped, tuple(errors))
