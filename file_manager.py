"""
file_manager.py - A command-line file manager utility.

Supported operations:
  list    - List directory contents
  copy    - Copy a file or directory
  move    - Move/rename a file or directory
  delete  - Delete a file or directory
  mkdir   - Create a new directory
  search  - Search for files by name pattern
  info    - Show file/directory information
"""

import argparse
import fnmatch
import os
import shutil
import stat
import sys
from datetime import datetime


# ---------------------------------------------------------------------------
# Core operations
# ---------------------------------------------------------------------------

def list_dir(path: str = ".", show_hidden: bool = False) -> list[dict]:
    """Return a list of entries in *path*.

    Each entry is a dict with keys: name, type, size, modified.
    """
    if not os.path.isdir(path):
        raise NotADirectoryError(f"Not a directory: {path!r}")

    entries = []
    for name in sorted(os.listdir(path)):
        if not show_hidden and name.startswith("."):
            continue
        full = os.path.join(path, name)
        try:
            st = os.stat(full)
        except OSError:
            continue
        entries.append(
            {
                "name": name,
                "type": "dir" if os.path.isdir(full) else "file",
                "size": st.st_size,
                "modified": datetime.fromtimestamp(st.st_mtime).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            }
        )
    return entries


def copy(src: str, dst: str, overwrite: bool = False) -> str:
    """Copy *src* to *dst*.

    If *dst* is an existing directory, *src* is copied inside it.
    Returns the destination path.
    """
    if not os.path.exists(src):
        raise FileNotFoundError(f"Source not found: {src!r}")

    # If dst is a directory, place the copy inside it
    if os.path.isdir(dst):
        dst = os.path.join(dst, os.path.basename(src))

    if os.path.exists(dst) and not overwrite:
        raise FileExistsError(
            f"Destination already exists: {dst!r}. Use --overwrite to replace."
        )

    if os.path.isdir(src):
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)

    return dst


def move(src: str, dst: str, overwrite: bool = False) -> str:
    """Move/rename *src* to *dst*.

    Returns the destination path.
    """
    if not os.path.exists(src):
        raise FileNotFoundError(f"Source not found: {src!r}")

    if os.path.isdir(dst):
        dst = os.path.join(dst, os.path.basename(src))

    if os.path.exists(dst) and not overwrite:
        raise FileExistsError(
            f"Destination already exists: {dst!r}. Use --overwrite to replace."
        )

    shutil.move(src, dst)
    return dst


def delete(path: str, recursive: bool = False) -> None:
    """Delete *path*.

    Directories require *recursive=True*.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Path not found: {path!r}")

    if os.path.isdir(path):
        if not recursive:
            raise IsADirectoryError(
                f"{path!r} is a directory. Use --recursive to delete directories."
            )
        shutil.rmtree(path)
    else:
        os.remove(path)


def mkdir(path: str, parents: bool = False) -> None:
    """Create directory *path*.

    If *parents* is True, create intermediate directories as needed.
    """
    if os.path.exists(path):
        raise FileExistsError(f"Already exists: {path!r}")
    if parents:
        os.makedirs(path)
    else:
        os.mkdir(path)


def search(root: str, pattern: str, recursive: bool = True) -> list[str]:
    """Return paths under *root* whose filenames match *pattern* (glob-style).

    If *recursive* is False, only the top-level directory is searched.
    """
    if not os.path.isdir(root):
        raise NotADirectoryError(f"Not a directory: {root!r}")

    matches = []
    if recursive:
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                if fnmatch.fnmatch(name, pattern):
                    matches.append(os.path.join(dirpath, name))
    else:
        for name in os.listdir(root):
            full = os.path.join(root, name)
            if os.path.isfile(full) and fnmatch.fnmatch(name, pattern):
                matches.append(full)

    return sorted(matches)


def info(path: str) -> dict:
    """Return detailed information about *path*."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Path not found: {path!r}")

    st = os.stat(path)
    mode = stat.filemode(st.st_mode)
    return {
        "path": os.path.abspath(path),
        "type": "directory" if os.path.isdir(path) else "file",
        "size": st.st_size,
        "permissions": mode,
        "created": datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
        "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "accessed": datetime.fromtimestamp(st.st_atime).strftime("%Y-%m-%d %H:%M:%S"),
    }


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------

def _format_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def _cmd_list(args: argparse.Namespace) -> int:
    try:
        entries = list_dir(args.path, show_hidden=args.all)
    except NotADirectoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not entries:
        print("(empty)")
        return 0

    # Header
    print(f"{'Name':<40} {'Type':<6} {'Size':>10}  {'Modified'}")
    print("-" * 75)
    for e in entries:
        size_str = _format_size(e["size"]) if e["type"] == "file" else "-"
        print(f"{e['name']:<40} {e['type']:<6} {size_str:>10}  {e['modified']}")
    return 0


def _cmd_copy(args: argparse.Namespace) -> int:
    try:
        dst = copy(args.src, args.dst, overwrite=args.overwrite)
        print(f"Copied {args.src!r} -> {dst!r}")
    except (FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_move(args: argparse.Namespace) -> int:
    try:
        dst = move(args.src, args.dst, overwrite=args.overwrite)
        print(f"Moved {args.src!r} -> {dst!r}")
    except (FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_delete(args: argparse.Namespace) -> int:
    try:
        delete(args.path, recursive=args.recursive)
        print(f"Deleted {args.path!r}")
    except (FileNotFoundError, IsADirectoryError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_mkdir(args: argparse.Namespace) -> int:
    try:
        mkdir(args.path, parents=args.parents)
        print(f"Created directory {args.path!r}")
    except (FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    try:
        results = search(args.root, args.pattern, recursive=not args.no_recursive)
    except NotADirectoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not results:
        print("No files found.")
        return 0

    for path in results:
        print(path)
    print(f"\n{len(results)} file(s) found.")
    return 0


def _cmd_info(args: argparse.Namespace) -> int:
    try:
        details = info(args.path)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    for key, value in details.items():
        if key == "size":
            print(f"  {key:<12}: {value} bytes ({_format_size(value)})")
        else:
            print(f"  {key:<12}: {value}")
    return 0


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="file_manager",
        description="A simple command-line file manager.",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    # list
    p_list = sub.add_parser("list", help="List directory contents")
    p_list.add_argument("path", nargs="?", default=".", help="Directory to list (default: current)")
    p_list.add_argument("-a", "--all", action="store_true", help="Show hidden files")
    p_list.set_defaults(func=_cmd_list)

    # copy
    p_copy = sub.add_parser("copy", help="Copy a file or directory")
    p_copy.add_argument("src", help="Source path")
    p_copy.add_argument("dst", help="Destination path")
    p_copy.add_argument("--overwrite", action="store_true", help="Overwrite destination if it exists")
    p_copy.set_defaults(func=_cmd_copy)

    # move
    p_move = sub.add_parser("move", help="Move or rename a file or directory")
    p_move.add_argument("src", help="Source path")
    p_move.add_argument("dst", help="Destination path")
    p_move.add_argument("--overwrite", action="store_true", help="Overwrite destination if it exists")
    p_move.set_defaults(func=_cmd_move)

    # delete
    p_del = sub.add_parser("delete", help="Delete a file or directory")
    p_del.add_argument("path", help="Path to delete")
    p_del.add_argument("-r", "--recursive", action="store_true", help="Delete directories recursively")
    p_del.set_defaults(func=_cmd_delete)

    # mkdir
    p_mkdir = sub.add_parser("mkdir", help="Create a directory")
    p_mkdir.add_argument("path", help="Directory path to create")
    p_mkdir.add_argument("-p", "--parents", action="store_true", help="Create parent directories as needed")
    p_mkdir.set_defaults(func=_cmd_mkdir)

    # search
    p_search = sub.add_parser("search", help="Search for files by name pattern")
    p_search.add_argument("pattern", help="Glob pattern to match filenames (e.g. '*.py')")
    p_search.add_argument("root", nargs="?", default=".", help="Root directory to search (default: current)")
    p_search.add_argument("--no-recursive", action="store_true", help="Only search top-level directory")
    p_search.set_defaults(func=_cmd_search)

    # info
    p_info = sub.add_parser("info", help="Show file or directory information")
    p_info.add_argument("path", help="Path to inspect")
    p_info.set_defaults(func=_cmd_info)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
