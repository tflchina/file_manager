import sqlite3


def duplicate_groups(connection: sqlite3.Connection) -> list[list[sqlite3.Row]]:
    hashes = connection.execute(
        """SELECT sha256, size FROM files GROUP BY sha256, size
           HAVING COUNT(DISTINCT device || ':' || inode) > 1 ORDER BY size DESC, sha256"""
    ).fetchall()
    return [connection.execute(
        """SELECT roots.path AS root_path, files.* FROM files
           JOIN roots ON roots.id=files.root_id WHERE sha256=? AND size=?
           ORDER BY root_path, relative_path""", (row["sha256"], row["size"])
    ).fetchall() for row in hashes]


def files(connection: sqlite3.Connection, category: str | None = None) -> list[sqlite3.Row]:
    query = "SELECT roots.path AS root_path, files.* FROM files JOIN roots ON roots.id=files.root_id"
    parameters: tuple[str, ...] = ()
    if category:
        query += " WHERE category=?"
        parameters = (category,)
    return connection.execute(query + " ORDER BY root_path, relative_path", parameters).fetchall()
