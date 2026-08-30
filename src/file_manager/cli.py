import argparse
import json
import uuid
from pathlib import Path

from .database import connect
from .jobs import enqueue_scan, list_jobs, run_one
from .metadata import (
    add_tag, delete_saved_search, file_details, list_saved_searches, list_tags, remove_tag,
    run_saved_search, save_search, tags_for_file,
)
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
    files_parser.add_argument("--tag")
    search_parser = commands.add_parser("search", help="search paths and extracted text")
    search_parser.add_argument("query")
    search_parser.add_argument("--category")
    search_parser.add_argument("--tag")
    search_parser.add_argument("--limit", type=int, default=50)
    jobs_parser = commands.add_parser("jobs", help="manage persisted background jobs")
    job_commands = jobs_parser.add_subparsers(dest="job_command", required=True)
    enqueue_parser = job_commands.add_parser("enqueue-scan", help="queue a root scan")
    enqueue_parser.add_argument("path", type=Path)
    enqueue_parser.add_argument("--provider", choices=("filesystem", "smb"), default="filesystem")
    enqueue_parser.add_argument("--exclude", action="append", default=None, metavar="GLOB")
    enqueue_parser.add_argument("--max-attempts", type=int, default=3)
    run_parser = job_commands.add_parser("run", help="run queued jobs")
    run_parser.add_argument("--max-jobs", type=int, default=1)
    list_parser = job_commands.add_parser("list", help="list jobs")
    list_parser.add_argument("--state", choices=("queued", "running", "succeeded", "failed"))
    tag_parser = commands.add_parser("tag", help="manage virtual file tags")
    tag_commands = tag_parser.add_subparsers(dest="tag_command", required=True)
    for action in ("add", "remove"):
        action_parser = tag_commands.add_parser(action)
        action_parser.add_argument("path", type=Path)
        action_parser.add_argument("tag")
    tag_list = tag_commands.add_parser("list")
    tag_list.add_argument("path", type=Path, nargs="?")
    saved_parser = commands.add_parser("saved-search", help="manage saved searches")
    saved_commands = saved_parser.add_subparsers(dest="saved_command", required=True)
    saved_add = saved_commands.add_parser("add")
    saved_add.add_argument("name")
    saved_add.add_argument("query")
    saved_add.add_argument("--category")
    saved_add.add_argument("--tag")
    saved_commands.add_parser("list")
    saved_run = saved_commands.add_parser("run")
    saved_run.add_argument("name")
    saved_run.add_argument("--limit", type=int, default=50)
    saved_remove = saved_commands.add_parser("remove")
    saved_remove.add_argument("name")
    info_parser = commands.add_parser("info", help="show provider-aware file details")
    info_parser.add_argument("path", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    connection = connect(args.database)
    try:
        if args.command == "info":
            try:
                payload = file_details(connection, args.path)
            except ValueError as error:
                print(f"error: {error}")
                return 2
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                for key, value in payload.items():
                    print(f"{key}: {value}")
            return 0
        if args.command == "tag":
            try:
                if args.tag_command == "add":
                    changed = add_tag(connection, args.path, args.tag)
                    payload = {"tag": args.tag.strip(), "added": changed}
                elif args.tag_command == "remove":
                    changed = remove_tag(connection, args.path, args.tag)
                    payload = {"tag": args.tag.strip(), "removed": changed}
                elif args.path:
                    payload = {"path": str(args.path), "tags": tags_for_file(connection, args.path)}
                else:
                    payload = [{"tag": row["name"], "file_count": row["file_count"]}
                               for row in list_tags(connection)]
            except ValueError as error:
                print(f"error: {error}")
                return 2
            print(json.dumps(payload, indent=2) if args.json else payload)
            return 0
        if args.command == "saved-search":
            try:
                if args.saved_command == "add":
                    row = save_search(connection, args.name, args.query, args.category, args.tag)
                    payload = {"name": row["name"], "query": row["query"],
                               "category": row["category"], "tag": row["tag"]}
                elif args.saved_command == "list":
                    payload = [{"name": row["name"], "query": row["query"],
                                "category": row["category"], "tag": row["tag"]}
                               for row in list_saved_searches(connection)]
                elif args.saved_command == "remove":
                    payload = {"name": args.name,
                               "removed": delete_saved_search(connection, args.name)}
                else:
                    rows = run_saved_search(connection, args.name, args.limit)
                    payload = [{"path": str(Path(row["root_path"], row["relative_path"])),
                                "size": row["size"], "category": row["category"],
                                "snippet": row["snippet"]} for row in rows]
            except ValueError as error:
                print(f"error: {error}")
                return 2
            print(json.dumps(payload, indent=2) if args.json else payload)
            return 0
        if args.command == "jobs":
            if args.job_command == "enqueue-scan":
                try:
                    row = enqueue_scan(
                        connection, args.path, provider_type=args.provider,
                        exclusions=tuple(args.exclude) if args.exclude is not None else None,
                        max_attempts=args.max_attempts,
                    )
                except (OSError, ValueError) as error:
                    print(f"error: {error}")
                    return 2
                payload = {"id": row["id"], "kind": row["kind"], "state": row["state"]}
                print(json.dumps(payload) if args.json else
                      f"Job {row['id']} {row['kind']} is {row['state']}")
                return 0
            if args.job_command == "run":
                if args.max_jobs < 1:
                    print("error: max jobs must be at least 1")
                    return 2
                completed = []
                worker = f"cli-{uuid.uuid4().hex}"
                for _ in range(args.max_jobs):
                    row = run_one(connection, worker)
                    if row is None:
                        break
                    completed.append({"id": row["id"], "state": row["state"],
                                      "attempts": row["attempts"], "error": row["last_error"]})
                if args.json:
                    print(json.dumps(completed, indent=2))
                else:
                    for row in completed:
                        print(f"Job {row['id']}: {row['state']} (attempt {row['attempts']})")
                    if not completed:
                        print("No jobs available.")
                return 0 if all(row["state"] != "failed" for row in completed) else 2
            rows = list_jobs(connection, args.state)
            payload = [{"id": row["id"], "kind": row["kind"], "state": row["state"],
                        "attempts": row["attempts"], "max_attempts": row["max_attempts"],
                        "error": row["last_error"]} for row in rows]
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                for row in payload:
                    print(f"{row['id']:>5} {row['state']:<9} {row['kind']} "
                          f"({row['attempts']}/{row['max_attempts']})")
            return 0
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
                rows = search_files(
                    connection, args.query, args.category, args.limit, tag=args.tag
                )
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
        rows = files(connection, args.category, args.tag)
        payload = [{"path": str(Path(row["root_path"], row["relative_path"])), "size": row["size"], "category": row["category"], "reason": row["category_reason"]} for row in rows]
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for row in payload:
                print(f"{row['category']:<14} {row['size']:>10}  {row['path']}")
        return 0
    finally:
        connection.close()
