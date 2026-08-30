# Product roadmap

The product is a local-first metadata and search layer over existing storage,
not a repository that imports or rearranges every source file. Users approve
storage roots and connections; originals remain on QNAP/Synology SMB shares,
local disks, or cloud providers such as Google Drive.

Classification is virtual metadata. Suggested tags and categories remain
separate from user-confirmed metadata, and probabilistic output never triggers
automatic file mutations.

## Target architecture

```text
Storage adapters
├── Local filesystem and mounted SMB shares
└── Google Drive API
        ↓
Discovery and incremental reconciliation
        ↓
Persisted background jobs
├── Metadata and thumbnails
├── Staged content hashing
├── Text and document extraction
├── OCR
└── AI classification suggestions
        ↓
Unified catalog and search API
        ↓
Web or desktop interface
```

Every indexed item has a provider type, provider-scoped stable ID when one is
available, current path/name, source timestamps, MIME type, extraction state,
and optional content fingerprints. Paths are locations, not permanent identity.
Provider adapters own discovery, change tokens, original-file links, and access
semantics; downstream indexing operates on a common item model.

## Technology evolution

The single-user MVP remains Python 3.11+ and SQLite/FTS5 with no required
services. Introduce infrastructure only when the corresponding capability needs
it:

- FastAPI when a web/desktop client needs a stable service boundary.
- A persisted in-process job table before adopting Redis and Celery/Dramatiq.
- PostgreSQL when multi-user access, remote deployment, or workload concurrency
  exceeds SQLite's operating model.
- `pgvector` only after semantic-search value is demonstrated; OpenSearch only
  after PostgreSQL/FTS search scale is insufficient.
- Isolated local extractors first; Tika, OCR, and local-model services remain
  optional deployment profiles rather than baseline dependencies.

## Phase 1 — Read-only local catalog (implemented)

- Repeatable local/mounted-folder scan with SQLite persistence
- MIME, extension, size, timestamps, filesystem identity, and SHA-256 metadata
- Deterministic, explainable categories
- Exact duplicate reporting excluding hard-linked paths
- Symlinks skipped and changed-during-hash files rejected

## Phase 2 — Incremental search foundation (implemented)

- Incremental hashing and safe reconciliation (implemented)
- SQLite FTS5 and bounded plain-text extraction (implemented)
- Provider-neutral item identity and local/mounted-SMB adapter interface (implemented)
- Persisted, resumable whole-root scan jobs with leases and retry state (implemented)
- Persisted root exclusion policies for surveillance, backup, cache, and high-churn folders (implemented)
- Manual tags and saved searches as virtual collections (implemented)
- Provider-aware file details and “open original” URIs (implemented)

## Phase 3 — Multi-storage and document extraction

- Local filesystem adapter reused for read-only SMB mounts
- Google Drive adapter using persistent file IDs and change tokens
- Bounded DOCX text extraction (implemented)
- PDF and remaining Office extraction in time- and resource-limited workers
- PNG/GIF/JPEG dimensions (implemented); EXIF and locally stored thumbnails remain
- OCR for scanned PDFs/images as an optional worker
- Reconciliation, offline-source, permission, and partial-failure tests

## Phase 4 — Scalable duplicate review

- Background staged hashing: size, partial fingerprint, then full cryptographic hash
- Hash prioritization so initial NAS discovery does not block browsing/search
- Byte verification and deterministic keeper suggestions with explicit review
- Cross-provider duplicate groups without assuming every provider is writable
- App-managed quarantine, immutable operation journal, and restore for writable sources

## Phase 5 — API, UI, and safe organization

- FastAPI service boundary over provider, catalog, search, and job modules
- React/Next.js web UI or a thin desktop shell using the same API
- Rules produce previewable plans with conflict reporting
- Apply only on explicitly writable sources after identity/hash preconditions are revalidated
- Same-volume atomic moves, per-item audit log, crash recovery, and undo

## Phase 6 — Optional intelligence

- AI suggestions stored separately with category, tags, entities, confidence,
  explanation, model/version, and review state
- Optional local OCR/model runtime such as Tesseract/PaddleOCR and Ollama
- Natural-language and semantic search after evaluation against real collections
- Similar-document detection, filename/folder recommendations, and plugin protocol

Near-duplicate mutation, unattended model-driven moves, cross-volume organization,
cloud write operations, and permanent deletion remain out of scope until the
operation safety model has adversarial test coverage. Back up the catalog because
it contains user classifications even though source files remain recoverable.
