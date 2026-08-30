---
name: build-file-manager
description: Plan and implement this repository's local-first DEVONthink-like file catalog, classification, deduplication, search, and safe organization features.
---

# Build File Manager

Build a local-first file intelligence layer over user-approved folders. Preserve
the safety contract in [docs/safety.md](../../docs/safety.md) and follow the
staged scope in [docs/roadmap.md](../../docs/roadmap.md).

## Current architecture

The initial core is a dependency-free Python 3.11+ CLI with SQLite. Keep scanner,
classification, query, and future operation logic UI-agnostic. A later desktop UI
should call the same core boundary rather than duplicate filesystem logic.

## Development rules

- Deliver one end-to-end, testable slice at a time.
- Keep scans and suggestions read-only; classification and physical organization are separate.
- Store an explanation/source with every classification.
- Stream hashes and reject files whose identity, size, or mtime changes while hashing.
- Do not follow symlinks by default or count hard links as reclaimable duplicates.
- Never add automatic overwrite or permanent deletion.
- Filesystem mutation requires a preview plan, precondition validation, per-item
  journaling, verification, and conflict-aware undo.
- Add tests for idempotency, changed files, hard links, symlinks, conflicts,
  crash recovery, and apply/undo invariants as those features appear.

## Verification

Run `python3 -m unittest discover -s tests`. Exercise the CLI against a temporary
fixture directory. Update the roadmap only when behavior is complete.
