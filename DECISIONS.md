# Architectural Decisions

## 1. Single-threaded execution for v1
Decision:
Single-threaded execution for v1.

Reason:
Reduces complexity.
Multi-threading will be introduced in v2.

## 2. Local Collection Persistence Outside Repository (Phase 1.1)
Decision:
Persist imported Postman Collection v2.1 files and their metadata index under
`%LOCALAPPDATA%\BriskRun\collections` using atomic sibling-temp-file writes
(`os.replace`) and SHA-256 content hashing for duplicate detection.

Reason:
- Keeps user collection data separate from the source repository and updates.
- Prevents partial/corrupted writes if the application closes unexpectedly.
- Supports offline restoration on startup without cloud accounts or internet access.
- Isolates missing or corrupted files so valid collections still load.

## 3. Contextual Light-Theme Desktop Layout (Phase 1.1)
Decision:
Use a light-only theme with a resizable collection explorer and request inspector,
opening CSV input, execution setup, execution monitor, and settings in contextual
dialogs rather than permanent dashboards.

Reason:
Keeps the primary workspace focused, familiar, and uncluttered while leaving clear
UI extension points for Phases 2 and 3.

## 4. Lossless Raw JSON Patching for Collection Editing (Phase 2.1)
Decision:
Keep the full imported Postman Collection v2.1 JSON document as the persisted
source of truth inside `%LOCALAPPDATA%\BriskRun\collections\<id>.json`. When
editing collection variables or exporting, patch only the `variable` array on a
deep copy while preserving every unrelated field (including unknown Postman keys,
scripts/events, authentication blocks, and `protocolProfileBehavior`). Track each
variable's original `source_index` so unknown per-variable metadata survives edits
and renames. Never overwrite the original imported source file.

Reason:
Guarantees Postman Collection v2.1 round-trip compatibility without requiring
BriskRun to model every optional or future Postman specification property.

## 5. Two-Copy Collection Configuration Model (Phase 2.2.1)
Decision:
Maintain exactly two local copies of every imported collection under
`%LOCALAPPDATA%\BriskRun\collections\`:
1. **Original collection** (`<id>.original.json`) — immutable baseline created
   once on import and never modified by BriskRun edits (foundation for future
   Restore Original).
2. **Working collection** (`<id>.json`) — editable copy where all collection,
   variable, request, and authentication changes are persisted across restarts.

Do **not** introduce a third configuration or execution-override layer.

Reason:
Keeps configuration predictable, simple, and auditable while guaranteeing users
can always recover the untouched imported baseline.

## 6. Postman v2.1 Authentication Inheritance & Lossless Auth Model (Phase 2.2.1)
Decision:
Resolve effective request authentication strictly in Postman Collection v2.1 order:
`request → nearest parent folder → outer parent folder(s) → collection → noauth`.
Explicit `noauth` at any level stops inheritance immediately. Store actual
credentials and unknown/unsupported properties losslessly in `AuthConfig` while
masking values in `to_safe_summary()`, `repr()`, and non-sensitive warnings.

Reason:
Matches Postman semantics, avoids discarding unsupported properties (such as
OAuth metadata), keeps credentials editable for upcoming UI milestones, and
prevents secret leakage in logs or test failure output.
