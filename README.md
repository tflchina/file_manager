# file_manager

A simple command-line file manager written in Python.

## Features

- **list** – List directory contents (with optional hidden-file display)
- **copy** – Copy files or directories
- **move** – Move or rename files and directories
- **delete** – Delete files or directories (recursive flag for directories)
- **mkdir** – Create directories (with optional parent creation)
- **search** – Search for files by glob pattern
- **info** – Display detailed metadata for a file or directory

## Usage

```
python file_manager.py <command> [options]
```

### Commands

```
list    [path] [-a]                     List directory contents
copy    <src> <dst> [--overwrite]       Copy a file or directory
move    <src> <dst> [--overwrite]       Move or rename a file or directory
delete  <path> [-r]                     Delete a file or directory
mkdir   <path> [-p]                     Create a directory
search  <pattern> [root] [--no-recursive]  Search for files by name pattern
info    <path>                          Show file/directory information
```

### Examples

```bash
# List current directory (including hidden files)
python file_manager.py list -a

# Copy a file
python file_manager.py copy report.txt report_backup.txt

# Move/rename a file
python file_manager.py move old_name.txt new_name.txt

# Delete a directory recursively
python file_manager.py delete old_project -r

# Create nested directories
python file_manager.py mkdir a/b/c -p

# Search for all Python files under src/
python file_manager.py search "*.py" src/

# Show info about a file
python file_manager.py info file_manager.py
```

## Running Tests

```bash
python -m unittest discover tests/
```