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


def files(
    connection: sqlite3.Connection, category: str | None = None, tag: str | None = None
) -> list[sqlite3.Row]:
    query = "SELECT roots.path AS root_path, files.* FROM files JOIN roots ON roots.id=files.root_id"
    parameters: tuple[str, ...] = ()
    if category:
        query += " WHERE category=?"
        parameters = (category,)
    if tag:
        query += " AND" if parameters else " WHERE"
        query += " EXISTS (SELECT 1 FROM file_tags JOIN tags ON tags.id=file_tags.tag_id WHERE file_tags.file_id=files.id AND tags.name=?)"
        parameters += (tag,)
    return connection.execute(query + " ORDER BY root_path, relative_path", parameters).fetchall()


def search_files(
    connection: sqlite3.Connection,
    query: str,
    category: str | None = None,
    limit: int = 50,
    *,
    tag: str | None = None,
) -> list[sqlite3.Row]:
    terms = query.split()
    if not terms:
        raise ValueError("search query cannot be empty")
    if not 1 <= limit <= 500:
        raise ValueError("search limit must be between 1 and 500")
    match_query = " AND ".join(f'"{term.replace(chr(34), chr(34) * 2)}"' for term in terms)
    sql = """SELECT roots.path AS root_path, files.relative_path, files.size,
                    files.category,
                    snippet(file_fts, 2, '[', ']', '…', 12) AS snippet,
                    bm25(file_fts) AS rank
             FROM file_fts JOIN files ON files.id=file_fts.file_id
             JOIN roots ON roots.id=files.root_id
             WHERE file_fts MATCH ?"""
    parameters: list[object] = [match_query]
    if category:
        sql += " AND files.category=?"
        parameters.append(category)
    if tag:
        sql += " AND EXISTS (SELECT 1 FROM file_tags JOIN tags ON tags.id=file_tags.tag_id WHERE file_tags.file_id=files.id AND tags.name=?)"
        parameters.append(tag)
    sql += " ORDER BY rank, root_path, files.relative_path LIMIT ?"
    parameters.append(limit)
    return connection.execute(sql, parameters).fetchall()
