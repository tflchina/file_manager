import hashlib
import mimetypes
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .categories import categorize
from .extractors import TextExtraction, extract_image_info, extract_text
from .providers import FileSystemProvider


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


def _sync_image_metadata(connection: sqlite3.Connection, file_id: int, path: Path) -> None:
    info = extract_image_info(path)
    connection.execute("DELETE FROM image_metadata WHERE file_id=?", (file_id,))
    if info:
        connection.execute(
            "INSERT INTO image_metadata(file_id, format, width, height) VALUES(?, ?, ?, ?)",
            (file_id, info.format, info.width, info.height),
        )


def scan(
    connection: sqlite3.Connection,
    root: Path,
    *,
    provider_type: str = "filesystem",
    exclusions: tuple[str, ...] | None = None,
) -> ScanResult:
    resolved_root = root.expanduser().resolve(strict=True)
    if exclusions is None:
        existing_root = connection.execute(
            "SELECT id FROM roots WHERE path=?", (str(resolved_root),)
        ).fetchone()
        exclusions = tuple(
            row[0] for row in connection.execute(
                "SELECT pattern FROM root_exclusions WHERE root_id=? ORDER BY position",
                (existing_root[0],),
            )
        ) if existing_root else ()
    provider = FileSystemProvider(
        resolved_root, provider_type=provider_type, exclusions=exclusions
    )
    root = provider.location
    now = datetime.now(UTC).isoformat()
    scan_token = f"{now}:{uuid.uuid4().hex}"
    with connection:
        connection.execute(
            """INSERT INTO roots(path, scanned_at, provider_type, provider_key) VALUES(?, ?, ?, ?)
               ON CONFLICT(path) DO UPDATE SET scanned_at=excluded.scanned_at,
               provider_type=excluded.provider_type, provider_key=excluded.provider_key""",
            (str(root), now, provider.provider_type, provider.provider_key),
        )
        root_id = connection.execute("SELECT id FROM roots WHERE path=?", (str(root),)).fetchone()[0]
        connection.execute("DELETE FROM root_exclusions WHERE root_id=?", (root_id,))
        connection.executemany(
            "INSERT INTO root_exclusions(root_id, pattern, position) VALUES(?, ?, ?)",
            [(root_id, pattern, position) for position, pattern in enumerate(provider.exclusions)],
        )

    indexed = unchanged = skipped = 0
    errors: list[str] = []
    database_files = {
        Path(row[2]).resolve() for row in connection.execute("PRAGMA database_list") if row[2]
    }
    database_files |= {
        Path(f"{database}{suffix}")
        for database in database_files
        for suffix in ("-wal", "-shm", "-journal")
    }

    for path, relative in provider.iter_files():
            if path.resolve() in database_files:
                skipped += 1
                continue
            try:
                initial = path.stat(follow_symlinks=False)
                existing = connection.execute(
                    "SELECT * FROM files WHERE root_id=? AND relative_path=?", (root_id, relative)
                ).fetchone()
                fingerprint = (initial.st_dev, initial.st_ino, initial.st_size,
                               initial.st_mtime_ns, initial.st_ctime_ns)
                provider_item_id = provider.item_id(initial)
                if not existing:
                    renamed = connection.execute(
                        "SELECT * FROM files WHERE root_id=? AND provider_item_id=?",
                        (root_id, provider_item_id),
                    ).fetchone()
                    if renamed:
                        with connection:
                            connection.execute(
                                "UPDATE files SET relative_path=?, open_uri=? WHERE id=?",
                                (relative, provider.open_uri(path), renamed["id"]),
                            )
                            connection.execute(
                                "UPDATE file_fts SET relative_path=? WHERE file_id=?",
                                (relative, renamed["id"]),
                            )
                        existing = connection.execute(
                            "SELECT * FROM files WHERE id=?", (renamed["id"],)
                        ).fetchone()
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
                            extension, mime_type, category, category_reason, sha256, scanned_at,
                            provider_item_id, open_uri
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(root_id, relative_path) DO UPDATE SET
                            size=excluded.size, mtime_ns=excluded.mtime_ns,
                            ctime_ns=excluded.ctime_ns,
                            device=excluded.device, inode=excluded.inode,
                            extension=excluded.extension, mime_type=excluded.mime_type,
                            category=excluded.category, category_reason=excluded.category_reason,
                            sha256=excluded.sha256, scanned_at=excluded.scanned_at,
                            provider_item_id=excluded.provider_item_id, open_uri=excluded.open_uri""",
                        (root_id, relative, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
                         stat.st_dev, stat.st_ino, path.suffix.lower(),
                         mimetypes.guess_type(path.name)[0], category, reason, digest, scan_token,
                         provider.item_id(stat), provider.open_uri(path)),
                    )
                    file_id = connection.execute(
                        "SELECT id FROM files WHERE root_id=? AND relative_path=?", (root_id, relative)
                    ).fetchone()[0]
                    _sync_text_index(connection, file_id, relative, extraction)
                    _sync_image_metadata(connection, file_id, path)
                indexed += 1
            except (OSError, RuntimeError) as error:
                errors.append(f"{relative}: {error}")
                with connection:
                    connection.execute(
                        "UPDATE files SET scanned_at=? WHERE root_id=? AND relative_path=?",
                        (scan_token, root_id, relative),
                    )
    errors.extend(provider.errors)
    skipped += provider.skipped
    with connection:
        if not provider.errors:
            stale_ids = [row[0] for row in connection.execute(
                "SELECT id FROM files WHERE root_id=? AND scanned_at<>?", (root_id, scan_token)
            )]
            for file_id in stale_ids:
                connection.execute("DELETE FROM file_fts WHERE file_id=?", (file_id,))
            connection.execute(
                "DELETE FROM files WHERE root_id=? AND scanned_at<>?", (root_id, scan_token)
            )
    return ScanResult(indexed, unchanged, skipped, tuple(errors))
