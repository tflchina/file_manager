import argparse
import json
from pathlib import Path

from .database import connect
from .queries import duplicate_groups, files, search_files
from .scanner import scan


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="file-manager")
    parser.add_argument("--database", type=Path, default=Path("file-manager.db"))
    parser.add_argument("--json", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    scan_parser = commands.add_parser("scan", help="index a folder without changing it")
    scan_parser.add_argument("path", type=Path)
    scan_parser.add_argument("--provider", choices=("filesystem", "smb"), default="filesystem")
    scan_parser.add_argument("--exclude", action="append", default=None, metavar="GLOB")
    commands.add_parser("duplicates", help="report exact duplicate files")
    files_parser = commands.add_parser("files", help="list indexed files")
    files_parser.add_argument("--category")
    search_parser = commands.add_parser("search", help="search paths and extracted text")
    search_parser.add_argument("query")
    search_parser.add_argument("--category")
    search_parser.add_argument("--limit", type=int, default=50)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    connection = connect(args.database)
    try:
        if args.command == "scan":
            result = scan(
                connection, args.path, provider_type=args.provider,
                exclusions=tuple(args.exclude) if args.exclude is not None else None,
            )
            payload = {"indexed": result.indexed, "unchanged": result.unchanged,
                       "skipped": result.skipped, "errors": list(result.errors)}
            print(json.dumps(payload) if args.json else
                  f"Indexed {result.indexed}; unchanged {result.unchanged}; "
                  f"skipped {result.skipped}; errors {len(result.errors)}")
            if not args.json:
                for error in result.errors:
                    print(f"warning: {error}")
            return 0 if not result.errors else 2
        if args.command == "duplicates":
            groups = duplicate_groups(connection)
            payload = [[str(Path(row["root_path"], row["relative_path"])) for row in group] for group in groups]
            if args.json:
                print(json.dumps(payload, indent=2))
            elif not groups:
                print("No exact duplicates found.")
            else:
                for index, group in enumerate(payload, 1):
                    print(f"Group {index} ({len(group)} files):")
                    for path in group:
                        print(f"  {path}")
            return 0
        if args.command == "search":
            try:
                rows = search_files(connection, args.query, args.category, args.limit)
            except ValueError as error:
                print(f"error: {error}")
                return 2
            payload = [{"path": str(Path(row["root_path"], row["relative_path"])),
                        "size": row["size"], "category": row["category"],
                        "snippet": row["snippet"]} for row in rows]
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                for row in payload:
                    print(f"{row['category']:<14} {row['path']}\n  {row['snippet']}")
            return 0
        rows = files(connection, args.category)
        payload = [{"path": str(Path(row["root_path"], row["relative_path"])), "size": row["size"], "category": row["category"], "reason": row["category_reason"]} for row in rows]
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for row in payload:
                print(f"{row['category']:<14} {row['size']:>10}  {row['path']}")
        return 0
    finally:
        connection.close()
