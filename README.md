# file_manager

An open-source, local-first file intelligence tool inspired by DEVONthink.

The current milestone is a safe, read-only CLI that catalogs a folder, extracts
filesystem metadata, assigns explainable categories, and reports exact duplicate
files. It never moves, overwrites, uploads, or deletes user files.

Searchable content currently includes bounded UTF-8 text formats and DOCX files.

## Quick start

Requires Python 3.11 or newer.

```bash
file-manager --database catalog.db scan ~/Documents
file-manager --database catalog.db duplicates
file-manager --database catalog.db files --category documents
file-manager --database catalog.db search "project notes"
file-manager --database catalog.db scan /Volumes/QNAP --provider smb --exclude 'Reolink'
file-manager --database catalog.db jobs enqueue-scan /Volumes/QNAP --provider smb
file-manager --database catalog.db jobs run --max-jobs 1
file-manager --database catalog.db tag add ~/Documents/plan.md important
file-manager --database catalog.db saved-search add priorities important --tag important
file-manager --database catalog.db info ~/Documents/plan.md
```

For development:

```bash
python3 -m pip install -e .
python3 -m unittest discover -s tests
```

See [docs/roadmap.md](docs/roadmap.md) for the staged product plan and
[docs/safety.md](docs/safety.md) for invariants that future filesystem-changing
features must preserve.
