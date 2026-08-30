# Safety contract

The application does not overwrite or permanently delete user content. A file
may be mutated only after its identity and content match a reviewed plan, and
every successful mutation must have a journaled, conflict-aware recovery path.

- Only scan user-approved roots; never upload content by default.
- Indexing, classification, and duplicate discovery are read-only.
- Do not follow directory symlinks or escape an approved root.
- Physical organization is opt-in: plan, preview, apply, verify, audit, undo.
- Revalidate identity, size, mtime, and hash immediately before mutation.
- Never overwrite a destination or permanently delete in the MVP.
- Quarantine duplicates and record their original path and metadata.
- Collapse hard links when estimating duplicate space savings.
- Keep catalog state disposable and recoverable by rescanning.
