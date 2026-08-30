# Product roadmap

This is a local-first intelligence layer over user-approved folders. File
content stays local. Classification is separate from physical layout, and
probabilistic suggestions never trigger automatic mutations.

## Phase 1 — Read-only catalog (implemented)

- Repeatable folder scan with SQLite persistence
- MIME, extension, size, timestamp, filesystem identity, and SHA-256 metadata
- Deterministic, explainable categories
- Exact duplicate reporting excluding hard-linked paths
- Symlinks skipped and changed-during-hash files rejected

## Phase 2 — Search and richer metadata

- Incremental hashing, reconciliation, and file watching
- SQLite FTS5 and sandboxed/time-limited text and image extractors
- Tags, virtual collections, and saved searches

## Phase 3 — Safe duplicate review

- Staged size/partial/full hashing and byte verification
- Keeper suggestions with explicit review
- App-managed quarantine, immutable operation journal, and restore

## Phase 4 — Safe organization

- Rules produce a previewable plan with conflict reporting
- Apply only after identity/hash preconditions are revalidated
- Same-volume atomic moves, per-item audit log, crash recovery, and undo

## Phase 5 — Desktop and intelligence

- Tauri/React UI over the proven core command boundary
- Optional local OCR, embeddings, semantic search, and model suggestions
- Plugin protocol and optional encrypted metadata sync

Near-duplicate detection, cloud mutation, unattended model-driven moves,
cross-volume organization, and permanent deletion remain out of scope until the
operation safety model has adversarial test coverage.
