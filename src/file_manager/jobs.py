import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .scanner import scan


def _timestamp(value: datetime | None = None) -> str:
    return (value or datetime.now(UTC)).isoformat()


def enqueue_scan(
    connection: sqlite3.Connection,
    path: Path,
    *,
    provider_type: str = "filesystem",
    exclusions: tuple[str, ...] | None = None,
    max_attempts: int = 3,
    priority: int = 0,
) -> sqlite3.Row:
    if max_attempts < 1:
        raise ValueError("max attempts must be at least 1")
    resolved = path.expanduser().resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError(f"scan root is not a directory: {resolved}")
    if provider_type not in {"filesystem", "smb"}:
        raise ValueError(f"unsupported provider: {provider_type}")
    payload = {"path": str(resolved), "provider": provider_type}
    if exclusions is not None:
        payload["exclusions"] = list(exclusions)
    payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    dedupe_key = f"scan:{provider_type}:{resolved}"
    now = _timestamp()
    try:
        with connection:
            cursor = connection.execute(
                """INSERT INTO jobs(
                    kind, payload_json, dedupe_key, state, priority, max_attempts,
                    available_at, created_at, updated_at
                ) VALUES('scan_root', ?, ?, 'queued', ?, ?, ?, ?, ?)""",
                (payload_json, dedupe_key, priority, max_attempts, now, now, now),
            )
            job_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        row = connection.execute(
            "SELECT * FROM jobs WHERE dedupe_key=? AND state IN ('queued','running')",
            (dedupe_key,),
        ).fetchone()
        if row is None:
            raise
        return row
    return connection.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()


def claim_job(
    connection: sqlite3.Connection,
    worker: str,
    *,
    now: datetime | None = None,
    lease_seconds: int = 300,
) -> sqlite3.Row | None:
    moment = now or datetime.now(UTC)
    current = _timestamp(moment)
    leased_until = _timestamp(moment + timedelta(seconds=lease_seconds))
    connection.execute("BEGIN IMMEDIATE")
    try:
        row = connection.execute(
            """SELECT * FROM jobs
               WHERE attempts < max_attempts AND (
                   (state='queued' AND available_at<=?) OR
                   (state='running' AND leased_until<?)
               )
               ORDER BY priority DESC, id LIMIT 1""",
            (current, current),
        ).fetchone()
        if row is None:
            connection.commit()
            return None
        connection.execute(
            """UPDATE jobs SET state='running', attempts=attempts+1,
               lease_owner=?, leased_until=?, started_at=COALESCE(started_at, ?),
               updated_at=? WHERE id=?""",
            (worker, leased_until, current, current, row["id"]),
        )
        connection.commit()
        return connection.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
    except Exception:
        connection.rollback()
        raise


def _finish(
    connection: sqlite3.Connection,
    job: sqlite3.Row,
    error: str | None,
    *,
    retry_delay_seconds: int,
) -> None:
    now = datetime.now(UTC)
    with connection:
        if error is None:
            connection.execute(
                """UPDATE jobs SET state='succeeded', lease_owner=NULL, leased_until=NULL,
                   last_error=NULL, updated_at=?, finished_at=? WHERE id=?""",
                (_timestamp(now), _timestamp(now), job["id"]),
            )
        elif job["attempts"] < job["max_attempts"]:
            available = now + timedelta(seconds=retry_delay_seconds * (2 ** (job["attempts"] - 1)))
            connection.execute(
                """UPDATE jobs SET state='queued', lease_owner=NULL, leased_until=NULL,
                   last_error=?, available_at=?, updated_at=? WHERE id=?""",
                (error, _timestamp(available), _timestamp(now), job["id"]),
            )
        else:
            connection.execute(
                """UPDATE jobs SET state='failed', lease_owner=NULL, leased_until=NULL,
                   last_error=?, updated_at=?, finished_at=? WHERE id=?""",
                (error, _timestamp(now), _timestamp(now), job["id"]),
            )


def run_one(
    connection: sqlite3.Connection,
    worker: str,
    *,
    retry_delay_seconds: int = 5,
) -> sqlite3.Row | None:
    job = claim_job(connection, worker)
    if job is None:
        return None
    try:
        if job["kind"] != "scan_root":
            raise ValueError(f"unsupported job kind: {job['kind']}")
        payload = json.loads(job["payload_json"])
        exclusions = payload.get("exclusions")
        result = scan(
            connection,
            Path(payload["path"]),
            provider_type=payload.get("provider", "filesystem"),
            exclusions=tuple(exclusions) if exclusions is not None else None,
        )
        if result.errors:
            raise RuntimeError("; ".join(result.errors))
        _finish(connection, job, None, retry_delay_seconds=retry_delay_seconds)
    except Exception as error:
        _finish(connection, job, str(error), retry_delay_seconds=retry_delay_seconds)
    return connection.execute("SELECT * FROM jobs WHERE id=?", (job["id"],)).fetchone()


def list_jobs(connection: sqlite3.Connection, state: str | None = None) -> list[sqlite3.Row]:
    if state and state not in {"queued", "running", "succeeded", "failed"}:
        raise ValueError(f"invalid job state: {state}")
    if state:
        return connection.execute(
            "SELECT * FROM jobs WHERE state=? ORDER BY id", (state,)
        ).fetchall()
    return connection.execute("SELECT * FROM jobs ORDER BY id").fetchall()
