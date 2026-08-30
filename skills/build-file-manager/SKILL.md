---
name: build-file-manager
description: Plan and implement this repository's local-first, multi-storage file catalog, search, classification, deduplication, and safe organization features.
---

# Build File Manager

Build a local-first metadata and search layer over user-approved storage without
importing originals into an application repository. Preserve the safety contract
in [docs/safety.md](../../docs/safety.md) and use [docs/roadmap.md](../../docs/roadmap.md)
for architecture, technology thresholds, and staged scope.

## Current architecture

The current core is a Python 3.11+ CLI with SQLite/FTS5. Keep provider, indexing,
extraction, classification, search, job, and operation logic UI-agnostic. Add
services such as PostgreSQL, Redis, OpenSearch, or vector search only when a
roadmap threshold and observable workload justify their operational cost.

## Development rules

- Deliver one end-to-end, testable slice at a time.
- Put local files, mounted SMB shares, and cloud sources behind provider adapters.
  Paths are mutable locations; prefer provider IDs or filesystem identity plus
  fingerprints, and retain provider change tokens and open-original links.
- Separate discovery, hashing, extraction, OCR, thumbnails, and AI classification
  into resumable jobs. Large-source discovery must not wait for full hashing.
- Support per-root exclusions before adding NAS-scale or high-churn sources.
- Keep scans and suggestions read-only; classification and physical organization are separate.
- Store AI suggestions separately from confirmed tags, including confidence,
  explanation, model/version, and review state.
- Stream hashes and reject files whose identity, size, or mtime changes while hashing.
- Do not follow symlinks by default or count hard links as reclaimable duplicates.
- Keep extracted text and thumbnails local; do not duplicate full source content.
- Treat access, offline state, permissions, and incremental synchronization as
  provider-specific behavior with provider-neutral downstream records.
- Never add automatic overwrite or permanent deletion.
- Filesystem mutation requires a preview plan, precondition validation, per-item
  journaling, verification, and conflict-aware undo.
- Add tests for idempotency, changed files, hard links, symlinks, conflicts,
  crash recovery, and apply/undo invariants as those features appear.

## Verification

Run `python3 -m unittest discover -s tests`. Exercise the CLI against a temporary
fixture directory. Update the roadmap only when behavior is complete.
