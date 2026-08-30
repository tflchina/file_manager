import hashlib
import mimetypes
import os
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .categories import categorize


@dataclass(frozen=True)
class ScanResult:
    indexed: int
    skipped: int
    errors: tuple[str, ...]


def _hash_stable_file(path: Path) -> tuple[str, os.stat_result]:
    before = path.stat(follow_symlinks=False)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat(follow_symlinks=False)
    expected = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    observed = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    if expected != observed:
        raise RuntimeError("file changed while hashing")
    return digest.hexdigest(), after


def scan(connection: sqlite3.Connection, root: Path) -> ScanResult:
    root = root.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"scan root is not a directory: {root}")
    now = datetime.now(UTC).isoformat()
    with connection:
        connection.execute(
            "INSERT INTO roots(path, scanned_at) VALUES(?, ?) "
            "ON CONFLICT(path) DO UPDATE SET scanned_at=excluded.scanned_at", (str(root), now)
        )
        root_id = connection.execute("SELECT id FROM roots WHERE path=?", (str(root),)).fetchone()[0]

    indexed = skipped = 0
    errors: list[str] = []
    seen: set[str] = set()
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(name for name in dirnames if not Path(directory, name).is_symlink())
        for filename in sorted(filenames):
            path = Path(directory, filename)
            relative = str(path.relative_to(root))
            if path.is_symlink() or not path.is_file():
                skipped += 1
                continue
            try:
                digest, stat = _hash_stable_file(path)
                category, reason = categorize(path)
                with connection:
                    connection.execute(
                        """INSERT INTO files(
                            root_id, relative_path, size, mtime_ns, device, inode,
                            extension, mime_type, category, category_reason, sha256, scanned_at
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(root_id, relative_path) DO UPDATE SET
                            size=excluded.size, mtime_ns=excluded.mtime_ns,
                            device=excluded.device, inode=excluded.inode,
                            extension=excluded.extension, mime_type=excluded.mime_type,
                            category=excluded.category, category_reason=excluded.category_reason,
                            sha256=excluded.sha256, scanned_at=excluded.scanned_at""",
                        (root_id, relative, stat.st_size, stat.st_mtime_ns, stat.st_dev,
                         stat.st_ino, path.suffix.lower(), mimetypes.guess_type(path.name)[0],
                         category, reason, digest, now),
                    )
                seen.add(relative)
                indexed += 1
            except (OSError, RuntimeError) as error:
                errors.append(f"{relative}: {error}")
    with connection:
        if seen:
            placeholders = ",".join("?" for _ in seen)
            connection.execute(
                f"DELETE FROM files WHERE root_id=? AND relative_path NOT IN ({placeholders})",
                (root_id, *sorted(seen)),
            )
        else:
            connection.execute("DELETE FROM files WHERE root_id=?", (root_id,))
    return ScanResult(indexed, skipped, tuple(errors))
